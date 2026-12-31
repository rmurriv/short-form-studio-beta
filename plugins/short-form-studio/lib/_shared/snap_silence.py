#!/usr/bin/env python3
"""snap_silence.py — purely-acoustic cut-boundary snapping (no transcript needed).

Given a source file + an apmontserratte cut time, returns the nearest inter-word SILENCE so a splice
lands clean (no mid-word chop, no pop). Used by the render cut stage so the snap-to-silence rule is
the DEFAULT, not just something `audit-audio` catches after the fact.

Transcript-free cousin of faded_trim_cut.py's quietest()/snap_end()/snap_start(): the render cut
stage only has in/out timestamps (cuts.json), not word indices, so it snaps acoustically around the
given boundary. Reads audio via ffmpeg's FAST seek (`-ss` before `-i`) — a small window at any offset,
even in a 2-hour source — instead of librosa/audioread (which decodes from the start = slow on long
sources). numpy-only; no librosa dependency.
"""
import subprocess
import numpy as np


def _read_window(src, t_lo, dur, sr=16000):
    """Decode a small mono PCM window [t_lo, t_lo+dur] of `src` via ffmpeg fast-seek. None on failure."""
    try:
        p = subprocess.run(
            ["ffmpeg", "-v", "error", "-ss", f"{max(0.0, t_lo):.3f}", "-i", str(src),
             "-t", f"{max(0.02, dur):.3f}", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
            capture_output=True, check=True)
        return np.frombuffer(p.stdout, dtype=np.float32)
    except Exception:
        return None


def quietest(src, t_lo, t_hi, sr=16000, win=0.01):
    """Time of the quietest ~`win`s window in [t_lo, t_hi] of `src`'s audio. None if unavailable."""
    t_lo = max(0.0, float(t_lo))
    if t_hi - t_lo < 0.02:
        return t_lo
    y = _read_window(src, t_lo, t_hi - t_lo, sr)
    if y is None or len(y) == 0:
        return None
    fl = int(win * sr)
    best_db, best_t = 1e9, (t_lo + t_hi) / 2
    for k in range(0, max(1, len(y) - fl), max(1, fl // 2)):
        seg = y[k:k + fl]
        db = 20 * np.log10(float(np.sqrt(np.mean(seg ** 2)) + 1e-9))
        if db < best_db:
            best_db, best_t = db, t_lo + (k + fl / 2) / sr
    return best_t


def loudness(y, sr=16000, win=0.01):
    """dB of every 10 ms, smoothed over 50 ms so a click or a dip inside a word doesn't count."""
    n = int(win * sr)
    f = len(y) // n
    pw = np.mean(y[:f * n].reshape(f, n) ** 2, axis=1)
    return 10 * np.log10(np.convolve(np.pad(pw, 2, mode="edge"), np.ones(5) / 5, "valid") + 1e-18)


def quiet_level(db):
    """(level under which there is no speech, room level), or None when the voice barely stands out from the room.
    A quiet recording: 12 dB over its floor. A phone clip in a noisy room (voice less than 32 dB over the floor) has
    no such gap, so the level goes between the room and the voice."""
    loud, floor = np.percentile(db, 95), np.percentile(db, 5)
    if loud - floor >= 32:
        return min(loud - 20, max(floor + 12, -45)), floor
    if loud - floor < 10:
        return None
    return floor + 0.5 * (loud - floor), floor


def voice_start(src, t_in, t_out=None, look=6.0, win=0.01):
    """Seconds after t_in at which the voice begins, or None if it can't be told. The room is measured on up to 10 s
    of sound either side; a soft first consonant before the voice is kept."""
    lo = max(0.0, t_in - 10)
    y = _read_window(src, lo, t_in - lo + look + 10)
    if y is None or len(y) < 1600:
        return None
    db = loudness(y)
    level = quiet_level(db)
    if level is None:
        return None
    first, last = int((t_in - lo) / win), int((min(t_out, t_in + look) if t_out else t_in + look) / win - lo / win)
    on = db >= level[0]
    for i in range(first, min(last, len(on) - 2)):
        if on[i:i + 3].all():
            soft = level[1] + 0.35 * (level[0] - level[1]) + 3
            back = max(first, i - 12)                    # at most 0.12 s
            while i > back and db[i - 1] > soft:
                i -= 1
            return round(max(0.0, i * win - (t_in - lo)), 3)
    return None


KEEP_AFTER, KEEP_BEFORE = 0.12, 0.08   # sound always kept after a word and before the next one
LINE_AFTER, LINE_BEFORE = 0.30, 0.12   # at a join between two lines: a little more, so the cuts don't feel rushed


def pieces(src, t_in, t_out, max_pause, words=(), win=0.01, head=True, tail=True):
    """[(in, out)] that keep [t_in, t_out] of src but shorten every pause inside it to about max_pause, measured on the
    sound (a transcript often hides a pause inside a word), and trim longer quiet at its two ends to LINE_BEFORE and
    LINE_AFTER (head / tail False = leave that end). Left alone: a pause that would lose under 0.1 s, a stretch that holds a whole transcribed word (it may be spoken softly), and everything in a recording where the
    voice can't be told from the room; in a noisy room nothing is cut without words to check against."""
    lo = max(0.0, t_in - 10)
    y = _read_window(src, lo, t_out - lo + 10)
    if y is None or len(y) < 1600:
        return [(t_in, t_out)]
    db = loudness(y)
    q = quiet_level(db)
    if q is None:
        return [(t_in, t_out)]
    noisy = np.percentile(db, 95) - q[1] < 32
    if noisy and not words:
        return [(t_in, t_out)]
    level = q[1] + 0.35 * (np.percentile(db, 95) - q[1]) if noisy else q[0]      # lower than for timing: be careful
    after, before = max(max_pause / 2, KEEP_AFTER), max(max_pause / 2, KEEP_BEFORE)
    worth = 0.15 if noisy else 0.1      # a smaller saving isn't worth a visible jump (often just the stop in "can't buy")
    out, start, i = [], t_in, 0
    while i < len(db):
        j = i
        while j < len(db) and db[j] < level:
            j += 1
        a, b = lo + i * win, lo + j * win
        if j > i and b > t_in and a < t_out and not any(w["start"] >= a - 0.02 and w["end"] <= b + 0.02 for w in words):
            if a <= t_in + 0.02 and b < t_out - 0.15:                  # quiet before the first word
                if head and b - t_in > LINE_BEFORE + 0.06:
                    start = b - LINE_BEFORE
            elif b >= t_out - 0.02 and a > t_in + 0.15:                # quiet after the last word
                if tail and t_out - a > LINE_AFTER + 0.06:
                    t_out = round(a + LINE_AFTER, 3)
            elif b - a > after + before + worth and a > t_in + 0.15 and b < t_out - 0.15:
                out.append((round(start, 3), round(a + after, 3)))
                start = b - before
        i = max(j, i + 1)
    return out + [(round(start, 3), t_out)]


OPEN_LEAD, OPEN_MAX = 0.05, 0.10   # a short opens this long before the voice; more than OPEN_MAX is trimmed


def snap_in(src, t, back=0.10, fwd=0.05):
    """Snap a segment START into the leading silence just before the word (quiet first sample,
    no previous-word tail dragged in). Returns the snapped time, or the original t if unavailable."""
    q = quietest(src, t - back, t + fwd)
    return q if q is not None else t


def snap_out(src, t, back=0.06, fwd=0.20):
    """Snap a segment END into the trailing silence after the word's TRUE acoustic end (so the word's
    full decay is kept and the cut lands in silence). Returns the snapped time, or the original t."""
    q = quietest(src, t - back, t + fwd)
    return q if q is not None else t


if __name__ == "__main__":   # self-test: snap a few times on a clip, print snapped Δ + dB at each
    import sys
    src = sys.argv[1]
    for t in [float(x) for x in sys.argv[2:]]:
        si, so = snap_in(src, t), snap_out(src, t)
        def db(tt):
            y = _read_window(src, tt - 0.015, 0.03)
            return 20 * np.log10(float(np.sqrt(np.mean(y ** 2)) + 1e-9)) if y is not None and len(y) else -99
        print(f"  t={t:.3f} ({db(t):6.1f}dB) -> in {si:.3f} ({db(si):6.1f}dB)  out {so:.3f} ({db(so):6.1f}dB)")
