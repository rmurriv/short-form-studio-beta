#!/usr/bin/env python3
"""Short-Form Studio v2 — snappy pacing + accurate caption timing for a cloud-route short.

  tighten.py <clip project> [--max-pause 0.15]      # shorten every pause to 0.15 s
  tighten.py <clip project> --max-pause 0           # timing fix only, keep the natural pauses

Run it after transcribe_local.py + end_point.py (words_cut.json in the raw clip's time), before the caption steps.
It measures the clip's own audio (00_SOURCE/clip.mp4, up to stages.ingest.keep_to) — not Whisper's timings,
which miss silences — and:
  1. Fixes word timing: Whisper often stretches a word across the silence before or after it (guided run Nov 16:
     "off" started 0.5 s early, so its caption showed before it was said). A word that starts in silence is moved
     to where the voice starts; one that ends in silence is moved to where it stops.
  2. Shortens every silence longer than --max-pause to --max-pause (half kept on each side, cuts on frame
     boundaries). Writes manifest stages.ingest.segments (the ingest stage cuts and joins them, with tiny audio
     fades) and moves the caption words onto the new, shorter timeline.
The untouched transcript is kept as 10_WORK/words_cut.raw.json and is always the input, so re-running with a
different --max-pause is safe. Re-run end_point.py only on a fresh transcription (it expects raw-clip times).
"""
import argparse, json, shutil, subprocess, sys
from pathlib import Path

import numpy as np

SR, WIN = 16000, 0.01


def audio_db(clip, dur):
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", str(clip), "-t", f"{dur:.3f}", "-ac", "1", "-ar", str(SR),
                        "-f", "f32le", "-"], capture_output=True, check=True)
    y = np.frombuffer(p.stdout, dtype=np.float32)
    n = int(WIN * SR)
    frames = len(y) // n
    rms = np.sqrt(np.mean(y[:frames * n].reshape(frames, n) ** 2, axis=1))
    return 20 * np.log10(rms + 1e-9)


def silences(db, min_len=0.08, under_voice=None, level=None):
    """[(start, end)] seconds of pause, at least min_len long. "Pause" follows the recording's own noise floor:
    within 12 dB of its quietest 5% (but at least down to -45 dBFS in a dead-quiet room), and always 20 dB under
    the voice. A fixed level failed on YouTube podcast audio (Nov 17): compressed room tone and breaths sit at
    -31..-39 dB there, so no pause was found, while a studio recording's pauses are at -65."""
    if not len(db):
        return []
    loud, floor = np.percentile(db, 95), np.percentile(db, 5)
    if level is not None:         # measured elsewhere (snap_silence.quiet_level)
        quiet = db < level
    elif under_voice is not None:   # breaths: anything this far under the voice counts as a gap
        quiet = db < loud - under_voice
    else:
        quiet = db < min(loud - 20, max(floor + 12, -45))
    out, i = [], 0
    while i < len(quiet):
        if quiet[i]:
            j = i
            while j < len(quiet) and quiet[j]:
                j += 1
            if (j - i) * WIN >= min_len:
                out.append((i * WIN, j * WIN))
            i = j
        else:
            i += 1
    return out


BREATH_UNDER_VOICE = 18   # dB under the voice (its loudest 5%) that a breath sits; speech is louder
WORD_GUARD = 0.04         # seconds kept around every word when cutting breaths


def breath_gaps(db, words, min_len=0.08):
    """Stretches between words that are a pause OR a breath (owner, Nov 17: "you can take the breaths too").
    Breaths are as loud as soft word endings, so the level alone isn't safe: only the parts that fall BETWEEN the
    short's words (each word kept with WORD_GUARD either side) can be cut. Merged with the ordinary pauses."""
    spans = sorted((max(0.0, float(w["start"]) - WORD_GUARD), float(w["end"]) + WORD_GUARD) for w in words)
    out = []
    for a, b in silences(db, min_len, under_voice=BREATH_UNDER_VOICE):
        pieces = [(a, b)]
        for ws, we in spans:
            nxt = []
            for x, y in pieces:
                if we <= x or ws >= y:
                    nxt.append((x, y))
                    continue
                if ws > x:
                    nxt.append((x, ws))
                if we < y:
                    nxt.append((we, y))
            pieces = nxt
        out += [(x, y) for x, y in pieces if y - x >= min_len]
    merged = []
    for a, b in sorted(out + silences(db, min_len)):
        if merged and a <= merged[-1][1] + 1e-6:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return merged


EDGE = 0.15   # a word "starts in silence" if at most this much sound comes before the silence inside it


def fix_word_timing(words, sil):
    """Move word edges out of silence. A start inside (or just before, within EDGE: the previous word's tail) a
    silence goes to the silence's end; an end inside (or within EDGE after) one goes to its start."""
    for w in words:
        s, e = float(w["start"]), float(w["end"])
        for a, b in sil:
            if s - 1e-6 <= b < e and a - s <= EDGE and b > s:
                s = b
            if s < a < e and e - b <= EDGE and a < e:
                e = a
        w["start"], w["end"] = round(s, 3), round(e, 3)
    return words


def plan_segments(sil, dur, max_pause, fps):
    """Keep-segments [(in, out)] with every silence longer than max_pause shortened to max_pause."""
    snap = lambda t: round(round(t * fps) / fps, 3)
    half = max_pause / 2
    cuts = []
    for a, b in sil:
        if b - a <= max_pause:
            continue
        lo = 0.0 if a <= 0.0 else a + half          # leading silence: trim to `half`
        hi = b - half if b < dur - 1e-3 else dur    # trailing silence: trim to `half`
        if b >= dur - 1e-3:
            lo = a + half
        lo, hi = snap(lo), snap(hi)
        if hi - lo >= 1 / fps:
            cuts.append((lo, hi))
    segs, t = [], 0.0
    for lo, hi in cuts:
        if lo > t:
            segs.append((t, lo))
        t = hi
    if t < snap(dur):
        segs.append((t, snap(dur)))
    return segs


def remap(words, segs):
    """Move times onto the joined timeline; a time inside a removed stretch goes to the nearest join."""
    def m(t):
        acc = 0.0
        for a, b in segs:
            if t < a:
                return round(acc, 3)
            if t <= b:
                return round(acc + t - a, 3)
            acc += b - a
        return round(acc, 3)
    for w in words:
        w["start"], w["end"] = m(w["start"]), m(w["end"])
    return words


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    ap.add_argument("--max-pause", type=float, default=0.15,
                    help="longest pause to keep, in seconds (0 = keep pauses, fix word timing only)")
    ap.add_argument("--cut-breaths", action="store_true",
                    help="also shorten breaths between words (never inside a word); profile pacing.cut_breaths")
    ap.add_argument("--timing-only", type=Path, metavar="VIDEO",
                    help="local route: only fix word timing in 10_WORK/words_cut.json against this video (the cut "
                         "stage's output, already paced by cuts.json); changes nothing else")
    a = ap.parse_args()
    proj = a.project.resolve()
    work = proj / "10_WORK"
    raw = work / "words_cut.raw.json"
    cur = work / "words_cut.json"
    if a.timing_only:
        # works on the current words (idempotent): the local route rebuilds words_cut.json with remap_words.py
        data = json.loads(cur.read_text())
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                    str(a.timing_only)], capture_output=True, text=True, check=True).stdout)
        before = [(w["start"], w["end"]) for w in data["words"]]
        data["words"] = fix_word_timing(data["words"], silences(audio_db(a.timing_only, dur)))
        moved = sum(1 for (s, e), w in zip(before, data["words"]) if (s, e) != (w["start"], w["end"]))
        cur.write_text(json.dumps(data, indent=2))
        print(json.dumps({"words_retimed": moved, "words": len(before)}))
        return
    mpath = proj / "manifest.json"
    m = json.loads(mpath.read_text())
    ing = m["stages"]["ingest"]
    if ing.get("end_after") is not None and ing.get("keep_to") is None:
        # segments replace the ingest stage's end_after trim, which would silently bring the tail back
        # (Nov 17: a host's "Wait." reappeared after the last line).
        sys.exit("This short's ending is set with end_after. Run end_point.py <project> --last-word \"<word>\" "
                 "first (it sets keep_to), then tighten.py.")
    if not raw.exists():
        shutil.copyfile(cur, raw)
    data = json.loads(raw.read_text())
    meta = json.loads((proj / "00_SOURCE" / "clip.json").read_text())
    clip = proj / "00_SOURCE" / "clip.mp4"
    dur = float(ing.get("keep_to") or meta["duration"])
    fps = float(meta.get("fps") or 30)

    db = audio_db(clip, dur)
    sil = silences(db)
    words = fix_word_timing(data["words"], sil)
    if a.max_pause > 0:
        gaps = breath_gaps(db, words) if a.cut_breaths else sil
        segs = plan_segments(gaps, dur, a.max_pause, fps)
        words = remap(words, segs)
        ing["segments"] = [[s, e] for s, e in segs]
    else:
        segs = [(0.0, dur)]
        ing.pop("segments", None)
    data["words"] = words
    cur.write_text(json.dumps(data, indent=2))
    mpath.write_text(json.dumps(m, indent=2))
    new_dur = sum(e - s for s, e in segs)
    print(json.dumps({"pauses_shortened": max(0, len(segs) - 1), "seconds_removed": round(dur - new_dur, 2),
                      "duration_before": round(dur, 2), "duration_after": round(new_dur, 2),
                      "max_pause": a.max_pause, "cut_breaths": a.cut_breaths}))


if __name__ == "__main__":
    sys.exit(main())
