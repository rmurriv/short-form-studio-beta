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
  footage_check.py picture <video> [--profile applelog|slog3] [--out <compare.jpg>]
      flat   a flat, grey recording mode (Log): it must be converted, or the short comes out grey. "try" = the setting
      dark   the face is too dark for a phone screen; "lift" = the stages.grade.lift that fixes it (after any conversion)
      --out saves a picture of the same moment as filmed and as it would be fixed: look at it, and show the user.
  footage_check.py shots <video> [--words <words.json>] [--out <sheet.jpg>]
      Every stretch where the picture changes to another view (often another person), with the words said there, and one
      picture per view. Run it before planning: a second person belongs in the plan, not in a surprise at the end.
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


# Log never reaches black or white and washes colour out. Normal video has some real black in it (hair, eyes, a shadow), even
# against a white wall. All 0-255: the darkest and brightest 0.3 % of the picture, and the mean colour strength.
FLAT_BLACK, FLAT_WHITE, FLAT_COLOUR = 26, 222, 30
FACE_DARK, FACE_GOAL = 82, 105      # mean brightness of the face
LIFT_ASK = 0.6                      # the most it asks for by itself: more looks harsh in a room that is meant to be dark


def shared(name):
    """A module of lib/_shared, by its file: scripts/ has a luts.py of its own."""
    import importlib.util
    f = Path(__file__).resolve().parents[3] / "lib" / "_shared" / f"{name}.py"
    if f"sfs_shared_{name}" not in sys.modules:
        sp = importlib.util.spec_from_file_location(f"sfs_shared_{name}", f)
        m = sys.modules[f"sfs_shared_{name}"] = importlib.util.module_from_spec(sp)
        own, sys.modules["luts"] = sys.modules.get("luts"), sys.modules.get("sfs_shared_luts")      # hdr.py says "import luts"
        try:
            sp.loader.exec_module(m)
        finally:
            sys.modules.pop("luts")
            if own is not None:
                sys.modules["luts"] = own
    return sys.modules[f"sfs_shared_{name}"]


def probe_duration(video):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                                capture_output=True, text=True).stdout.strip().strip(",") or 0)


def stills(video, vf="", n=8, width=540):
    """n pictures spread over the video, as RGB arrays."""
    import cv2
    from concurrent.futures import ThreadPoolExecutor
    dur = probe_duration(video)

    def one(i):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{dur * (i + .5) / n:.3f}", "-i", str(video), "-frames:v", "1", "-vf",
                              ",".join(x for x in (vf, f"scale={width}:-2") if x), "-f", "image2pipe", "-c:v", "png", "-"],
                             capture_output=True).stdout
        im = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR) if raw else None
        return None if im is None else im[:, :, ::-1].copy()
    with ThreadPoolExecutor(4) as ex:
        return [x for x in ex.map(one, range(n)) if x is not None]


def luma(rgb):
    return rgb @ np.array([.2126, .7152, .0722])


def looks_flat(pics):
    """(flat, {black, white, colour}) from pictures as filmed."""
    y = [luma(p.astype(float)) for p in pics]
    m = {"black": float(np.median([np.percentile(v, .3) for v in y])), "white": float(np.median([np.percentile(v, 99.7) for v in y])),
         "colour": float(np.median([(p.max(2).astype(float) - p.min(2)).mean() for p in pics]))}
    flat = m["black"] >= FLAT_BLACK and m["white"] <= FLAT_WHITE and m["colour"] <= FLAT_COLOUR
    return flat, {k: round(v) for k, v in m.items()}


def faces(pics):
    """The middle of the biggest face in each picture (no hat, hair or background), as RGB arrays."""
    import cv2
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import speakers
    try:
        cv2.setLogLevel(0)
    except Exception:
        pass
    out = []
    for im in pics:
        h, w = im.shape[:2]
        found = cv2.FaceDetectorYN.create(str(speakers.MODEL), "", (w, h), 0.6, 0.3, 5000).detect(im[:, :, ::-1].copy())[1]
        if found is None:
            continue
        x, y, fw, fh = max(found[:, :4], key=lambda b: b[2] * b[3])
        cut = im[max(0, int(y + fh * .2)):int(y + fh * .8), max(0, int(x + fw * .2)):int(x + fw * .8)]
        if cut.size:
            out.append(cut.astype(float))
    return out


def lift_for(crops):
    """(face brightness or None, the smallest lift that brings a dark face up, 0 when it is bright enough)."""
    luts = shared("luts")
    if not crops:
        return None, 0.0
    light = lambda k: float(np.median([luma(np.interp(c / 255, *luts.lift_curve(k)) * 255).mean() for c in crops]))
    now = light(0)
    if now >= FACE_DARK:
        return now, 0.0
    return now, next((k for k in [x / 20 for x in range(2, 13)] if light(k) >= FACE_GOAL), LIFT_ASK)


def cmd_picture(a):
    luts, hdr = shared("luts"), shared("hdr")
    base = hdr.vf(str(a.video))                                # HDR looks grey too, and the cut already converts it
    pics = stills(a.video, base)
    if not pics:
        print(json.dumps({"error": "no picture could be read"})); return 2
    flat, seen = (False, {}) if base else looks_flat(pics)
    profile = a.profile or ("applelog" if flat else "rec709")
    chain = ",".join(x for x in (base, luts.filter_chain(profile) or "") if x)
    fixed = stills(a.video, chain) if chain != base else pics
    face, lift = lift_for(faces(fixed))
    out = {"flat": flat, **({"try": {"profile": profile}} if flat else {}), **seen,
           "face_brightness": None if face is None else round(face), "dark": lift > 0, "lift": lift}
    if flat:
        out["note"] = ("Fog or an old camera can look like this too: look at the comparison before you keep the conversion. "
                       "Filmed on a phone = applelog; a Sony camera = slog3 (--profile slog3).")
    if a.out:
        import cv2
        k = len(pics) // 2
        up = np.interp(fixed[k] / 255, *luts.lift_curve(lift)) * 255
        cv2.imwrite(str(a.out), np.hstack([pics[k], fixed[k], up.astype(np.uint8)])[:, :, ::-1])
        out["compare"] = f"{a.out}: as filmed | converted | brightened"
    print(json.dumps(out, indent=1))
    return 1 if flat or lift else 0


def views(hists, same=.6):
    """A number per shot: shots filmed the same way (same person, same background) share one. hists: unit colour histograms."""
    import cv2
    kinds, out = [], []
    for h in hists:
        near = [cv2.compareHist(h, k, cv2.HISTCMP_CORREL) for k in kinds]
        if near and max(near) >= same:
            out.append(near.index(max(near)) + 1)
        else:
            kinds.append(h); out.append(len(kinds))
    return out


def cmd_shots(a):
    import cv2
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import speakers
    dur = probe_duration(a.video)
    starts = speakers.shot_starts(a.video)
    shared("luts")                                             # hdr.py needs it loaded
    base = shared("hdr").vf(str(a.video))

    def still(t):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", str(a.video), "-frames:v", "1", "-vf",
                              ",".join(x for x in (base, "scale=-2:480") if x), "-f", "image2pipe", "-c:v", "png", "-"], capture_output=True).stdout
        return cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR) if raw else None
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(4) as ex:
        got = [(s, e, im) for (s, e), im in zip(zip(starts, starts[1:] + [dur]), ex.map(still, [(s + e) / 2 for s, e in zip(starts, starts[1:] + [dur])])) if im is not None]
    if not got:
        print(json.dumps({"error": "no picture could be read"})); return 2
    hist = lambda im: cv2.normalize(cv2.calcHist([cv2.cvtColor(im, cv2.COLOR_BGR2HSV)], [0, 1, 2], None, [12, 4, 4], [0, 180, 0, 256, 0, 256]), None).flatten()
    words = json.loads(a.words.read_text()) if a.words else []
    words = words["words"] if isinstance(words, dict) else words
    runs, pics = [], {}
    for (s, e, im), v in zip(got, views([hist(x[2]) for x in got])):
        pics.setdefault(v, im)
        if runs and runs[-1]["view"] == v:
            runs[-1]["to"] = round(e, 2)
        else:
            runs.append({"view": v, "from": round(s, 2), "to": round(e, 2)})
    for r in runs if words else []:
        r["said"] = " ".join(w["word"] for w in words if r["from"] <= (w["start"] + w["end"]) / 2 < r["to"])
    out = {"views": len(pics), "stretches": runs}
    if len(pics) > 1:
        out["note"] = ("The picture changes to a different view. Look at the sheet: is it another person, and do they say the words there? "
                       "Tell the user who appears in the plan, before the cuts are agreed.")
    if a.out:
        for v, im in pics.items():
            cv2.putText(im, str(v), (12, 52), cv2.FONT_HERSHEY_SIMPLEX, 1.8, (0, 255, 255), 5)
        cv2.imwrite(str(a.out), np.hstack(list(pics.values())[:12]))
        out["sheet"] = f"{a.out}: one picture per view, numbered"
    print(json.dumps(out, indent=1))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("scan"); p.add_argument("videos", nargs="+", type=Path)
    p = sub.add_parser("fix-sound"); p.add_argument("video", type=Path); p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("words"); p.add_argument("video", type=Path); p.add_argument("words", type=Path); p.add_argument("--fix", action="store_true")
    p = sub.add_parser("levels"); p.add_argument("project", type=Path); p.add_argument("--apply", action="store_true")
    p = sub.add_parser("picture"); p.add_argument("video", type=Path); p.add_argument("--profile", choices=("rec709", "applelog", "slog3")); p.add_argument("--out", type=Path)
    p = sub.add_parser("shots"); p.add_argument("video", type=Path); p.add_argument("--words", type=Path); p.add_argument("--out", type=Path)
    a = ap.parse_args()
    if a.cmd == "fix-sound":
        each, mono, c = fix_sound(a.video, a.out)
        print(json.dumps({"fixed": str(a.out), "channels_db": each, "as_one_db": mono, "cancels": c})); return 1 if c else 0
    return {"scan": cmd_scan, "words": cmd_words, "levels": cmd_levels, "picture": cmd_picture, "shots": cmd_shots}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
