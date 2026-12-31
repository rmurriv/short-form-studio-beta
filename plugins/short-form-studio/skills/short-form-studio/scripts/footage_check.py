#!/usr/bin/env python3
"""Short-Form Studio — problems in the footage that spoil a short, found before any editing. Reads only; originals are
never changed (a fix is a new file or a setting).

  footage_check.py scan <video> [<video> …]         # every new source, before transcribing
      sound      the two channels cancel each other when played as one (phones, speech-to-text): "cancels": true
      black      black at the very start or end, and the seconds that are really picture: "use": [from, to]
      duplicates the same recording uploaded twice (picture and sound compared)
  footage_check.py fix-sound <video> --out <new file>
      A copy whose sound no longer cancels: the picture is copied untouched. Use the copy from then on.
  footage_check.py words <video> <words.json> [--fix]
      Long stretches of speech with no words: speech-to-text sometimes skips half a minute. --fix listens to those
      stretches again in short pieces and adds the missing words (the first version is kept as <words>.before.json).
  footage_check.py levels <clip project> [--apply]
      Sentences much quieter than the rest, such as a question asked off camera. --apply brings each up to the
      speaker's level (stages.mix.lift). Run it after words_cut.json is final and the clip is cut.

Prints JSON. Exit 0 = nothing to do (or fixed), 1 = something needs a decision or a fix, 2 = could not check.
"""
import argparse, json, re, shutil, subprocess, sys, tempfile
from pathlib import Path

import numpy as np

SR = 16000
CANCEL_DB = 9.0          # mixed to mono, the sound drops at least this much more than the channels themselves
BLACK_MAX_S = 5.0        # only the ends are looked at
SKIP_S = 3.0             # speech this long without a word is missing words
PIECE_S = 20.0
QUIET_DB, LIFT_MAX = 8.0, 18.0
PAUSE_S = 0.35


def db(x):
    return float(20 * np.log10(np.sqrt(np.mean(np.square(x, dtype=np.float64))) + 1e-9)) if len(x) else -180.0


def sound(video, channels, sr=SR, start=None, dur=None):
    pre = ["-ss", f"{start:.3f}"] if start is not None else []
    cut = ["-t", f"{dur:.3f}"] if dur is not None else []
    raw = subprocess.run(["ffmpeg", "-v", "error", *pre, "-i", str(video), *cut, "-vn", "-ac", str(channels), "-ar", str(sr),
                          "-f", "f32le", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, channels)


def probe(video):
    d = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,channels,width,height",
                                   "-of", "json", str(video)], capture_output=True, text=True, check=True).stdout)
    a = next((s for s in d["streams"] if s["codec_type"] == "audio"), None)
    return float(d["format"]["duration"]), int(a["channels"]) if a else 0


# ---------- sound that cancels ----------

def cancels(lr):
    """(dB of the channels, dB when mixed to one, cancels?)"""
    each, mono = max(db(lr[:, 0]), db(lr[:, 1])), db(lr.mean(axis=1))
    return round(each, 1), round(mono, 1), bool(each > -60 and each - mono >= CANCEL_DB and min(db(lr[:, 0]), db(lr[:, 1])) > each - 12)


def fix_sound(video, out):
    if Path(out).resolve() == Path(video).resolve():
        sys.exit("--out must be a new file: the original is never changed.")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-map", "0:v?", "-map", "0:a:0", "-c:v", "copy",
                    "-af", "pan=stereo|c0=0.5*c0-0.5*c1|c1=0.5*c0-0.5*c1", "-c:a", "aac", "-b:a", "256k", str(out)], check=True)
    return cancels(sound(out, 2))


# ---------- black ends ----------

def black_ends(video, dur):
    """(seconds of black at the start, at the end). Black = nearly nothing above 6% brightness in the whole frame."""
    def run(start):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{BLACK_MAX_S}", "-i", str(video), "-an", "-vf",
                              "scale=64:114,format=gray", "-fps_mode", "passthrough", "-f", "rawvideo", "-"], capture_output=True).stdout
        f = np.frombuffer(raw, np.uint8)
        f = f[:len(f) // (64 * 114) * 64 * 114].reshape(-1, 114, 64)
        # limited-range video puts black at 16
        return (np.percentile(f, 98, axis=(1, 2)) <= 24) if len(f) else np.zeros(0, bool)
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=avg_frame_rate", "-of",
                        "csv=p=0", str(video)], capture_output=True, text=True).stdout.strip().strip(",").split("/")
    fps = float(r[0]) / float(r[1]) if len(r) == 2 and float(r[1]) else 30.0
    first, last = run(0), run(max(0.0, dur - BLACK_MAX_S))
    lead = int(np.argmin(first)) if len(first) and not first.all() else len(first)
    tail = int(np.argmin(last[::-1])) if len(last) and not last.all() else len(last)
    return round(lead / fps, 3), round(tail / fps, 3)


# ---------- duplicates ----------

def fingerprint(video, dur):
    """Loudness every 0.1 s, and 12 tiny pictures spread over the video."""
    y = sound(video, 2, 8000)
    m = np.sqrt((y.astype(np.float64) ** 2).mean(axis=1)[:len(y) // 800 * 800].reshape(-1, 800).mean(axis=1)) if len(y) else np.zeros(0)
    pics = []
    for t in np.linspace(0.05, 0.95, 12) * dur:
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1", "-vf",
                              "scale=16:28,format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
        pics.append(np.frombuffer(raw, np.uint8).astype(float) if len(raw) == 448 else np.zeros(448))
    return m, np.array(pics)


def same(a, b, da, db_):
    if abs(da - db_) > max(0.5, 0.01 * max(da, db_)):
        return False
    n = min(len(a[0]), len(b[0]))
    if n >= 20 and a[0][:n].std() > 1e-6 and b[0][:n].std() > 1e-6 and np.corrcoef(a[0][:n], b[0][:n])[0, 1] < 0.98:
        return False
    return float(np.abs(a[1] - b[1]).mean()) < 6.0


def cmd_scan(a):
    out, prints, bad = [], [], False
    for v in a.videos:
        dur, ch = probe(v)
        r = {"video": str(v), "seconds": round(dur, 2)}
        if not ch:
            r["sound"] = {"error": "no sound"}; bad = True
        elif ch == 2:
            each, mono, c = cancels(sound(v, 2))
            r["sound"] = {"channels_db": each, "as_one_db": mono, "cancels": c}
            if c:
                bad = True
                r["fix_sound"] = f'footage_check.py fix-sound "{v}" --out "{v.with_name(v.stem + "_sound-fixed.mp4")}"'
        lead, tail = black_ends(v, dur)
        r["black"] = {"start_s": lead, "end_s": tail, "use": [lead, round(dur - tail, 3)]}
        out.append(r)
        prints.append((v, dur, fingerprint(v, dur) if len(a.videos) > 1 else None))
    dup = [[str(x[0]), str(y[0])] for i, x in enumerate(prints) for y in prints[i + 1:] if same(x[2], y[2], x[1], y[1])]
    print(json.dumps({"videos": out, "duplicates": dup}, indent=1))
    return 1 if bad or dup else 0


# ---------- words speech-to-text skipped ----------

def speech(y):
    """[(start, end)] where someone is talking, from the speech detector that comes with faster-whisper."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    return [(s["start"] / SR, s["end"] / SR) for s in get_speech_timestamps(y, VadOptions(min_silence_duration_ms=300, speech_pad_ms=0))]


def missing(spans, words):
    """[(start, end)] of speech with no words: at least SKIP_S of talking between two words. A word stretched over a
    long gap covers only its first 1.5 s."""
    said = sorted((float(w["start"]), min(float(w["end"]), float(w["start"]) + 1.5)) for w in words)
    edges = [(0.0, 0.0)] + said + [(1e9, 1e9)]
    out = []
    for (_, a), (b, _) in zip(edges, edges[1:]):
        inside = [(max(a, s), min(b, e)) for s, e in spans if min(b, e) - max(a, s) > 0.2]
        if sum(e - s for s, e in inside) >= SKIP_S:
            out.append((round(max(a, inside[0][0] - 0.2), 2), round(min(b, inside[-1][1] + 0.2), 2)))
    return out


def pieces(a, b, spans):
    """Short windows over a..b that start and end in pauses where they can."""
    out, t = [], a
    while b - t > PIECE_S:
        ends = [e for _, e in spans if t + PIECE_S / 2 < e < t + PIECE_S]
        cut = ends[-1] + 0.1 if ends else t + PIECE_S
        out.append((t, cut)); t = cut
    return out + [(t, b)]


def cmd_words(a):
    data = json.loads(a.words.read_text())
    words = data["words"]
    y = sound(a.video, 1)[:, 0]
    if db(y) < -45:
        print(json.dumps({"error": "the sound is almost silent as one channel: run scan (and fix-sound) first"})); return 2
    spans = speech(y)
    gaps = missing(spans, words)
    r = {"speech_without_words": gaps}
    if gaps and a.fix:
        tool = Path(__file__).resolve().parents[2] / "long-form-ingest" / "scripts" / "transcribe_local.py"
        new = []
        with tempfile.TemporaryDirectory() as d:
            for i, (s, e) in enumerate(p for g in gaps for p in pieces(*g, spans)):
                f = Path(d) / f"{i}.json"
                subprocess.run([sys.executable, str(tool), str(a.video), "--out", str(f), "--start", f"{s:.3f}", "--end", f"{e:.3f}"],
                               check=True, capture_output=True)
                new += [{**w, "start": round(w["start"] + s, 3), "end": round(w["end"] + s, 3)} for w in json.loads(f.read_text())["words"]]
        new = [w for w in new if any(s - 0.05 <= (w["start"] + w["end"]) / 2 <= e + 0.05 for s, e in gaps)]
        if new:
            keep = a.words.with_suffix(".before.json")
            if not keep.exists():
                shutil.copyfile(a.words, keep)
            for w in words:                       # a word stretched over the hole ends where the found words begin
                nxt = min((n["start"] for n in new if n["start"] > w["start"]), default=None)
                if nxt is not None and w["end"] > nxt:
                    w["end"] = round(max(w["start"] + 0.05, nxt), 3)
            data["words"] = sorted(words + new, key=lambda w: w["start"])
            data["text"] = " ".join(w["word"] for w in data["words"])
            a.words.write_text(json.dumps(data, indent=2))
        r.update(words_added=len(new), added=" ".join(w["word"] for w in new)[:400], still_without_words=missing(spans, data["words"]))
        r["read_it"] = "Read the added words in context: they were heard in pieces."
        gaps = r["still_without_words"]
    print(json.dumps(r, indent=1))
    return 1 if gaps else 0


# ---------- a quieter second voice ----------

def sentences(words):
    out = []
    for w in words:
        if out and float(w["start"]) - float(out[-1][-1]["end"]) <= PAUSE_S and not re.search(r"[.?!]$", out[-1][-1]["word"].strip()):
            out[-1].append(w)
        else:
            out.append([w])
    return out


def lifts(y, words, sr=SR):
    """[[start, end, dB]] for each run of sentences at least QUIET_DB under the short's main voice."""
    rows = []
    for s in sentences(words):
        a, b = float(s[0]["start"]), float(s[-1]["end"])
        x = np.concatenate([y[int(float(w["start"]) * sr):int(float(w["end"]) * sr)] for w in s])
        if len(x) >= 0.25 * sr:
            rows.append([a, b, db(x), " ".join(w["word"] for w in s)])
    if len(rows) < 2:
        return []
    order = sorted(rows, key=lambda r: r[2])      # the main voice: the level half of the talking time sits under
    half, acc, main = sum(r[1] - r[0] for r in rows) / 2, 0.0, order[-1][2]
    for r in order:
        acc += r[1] - r[0]
        if acc >= half:
            main = r[2]; break
    out = []
    for i, (a, b, level, text) in enumerate(rows):
        if main - level < QUIET_DB:
            continue
        lo = (rows[i - 1][1] + a) / 2 if i else 0.0
        hi = (b + rows[i + 1][0]) / 2 if i + 1 < len(rows) else b + 0.2
        g = round(min(LIFT_MAX, main - level), 1)
        if out and out[-1]["to"] >= lo - 0.02 and abs(out[-1]["db"] - g) < 3:
            out[-1].update(to=round(hi, 3), db=round((out[-1]["db"] + g) / 2, 1), words=out[-1]["words"] + " " + text)
        else:
            out.append({"from": round(max(0.0, lo), 3), "to": round(hi, 3), "db": g, "words": text})
    return out


def cmd_levels(a):
    proj = a.project.resolve()
    clips = [f for s in ("cut", "ingest") for f in sorted((proj / "10_WORK" / "stages" / s).glob("*.mp4"), key=lambda f: f.stat().st_mtime)[-1:]]
    wf, mp = proj / "10_WORK" / "words_cut.json", proj / "manifest.json"
    if not clips or not wf.exists():
        print(json.dumps({"error": "cut the clip and make 10_WORK/words_cut.json first"})); return 2
    d = json.loads(wf.read_text())
    found = lifts(sound(clips[0], 1)[:, 0], d["words"] if isinstance(d, dict) else d)
    if a.apply:
        m = json.loads(mp.read_text())
        mix = m.setdefault("stages", {}).setdefault("mix", {})
        mix.pop("lift", None)
        if found:
            mix["lift"] = [[x["from"], x["to"], x["db"]] for x in found]
        mp.write_text(json.dumps(m, indent=2))
    print(json.dumps({"quiet_sentences": found, "applied": bool(a.apply)}, indent=1))
    return 1 if found and not a.apply else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("scan"); p.add_argument("videos", nargs="+", type=Path)
    p = sub.add_parser("fix-sound"); p.add_argument("video", type=Path); p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("words"); p.add_argument("video", type=Path); p.add_argument("words", type=Path); p.add_argument("--fix", action="store_true")
    p = sub.add_parser("levels"); p.add_argument("project", type=Path); p.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    if a.cmd == "fix-sound":
        each, mono, c = fix_sound(a.video, a.out)
        print(json.dumps({"fixed": str(a.out), "channels_db": each, "as_one_db": mono, "cancels": c})); return 1 if c else 0
    return {"scan": cmd_scan, "words": cmd_words, "levels": cmd_levels}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
