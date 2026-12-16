#!/usr/bin/env python3
"""Short-Form Studio v2 — place B-roll cutaways on a short's own words, then write them into the manifest.

  broll_plan.py <clip project> --cut "same mistake" 3.0 00_SOURCE/broll/b1.mp4 [--cut "<words>" <secs> <file> ...]
  broll_plan.py <clip project> --clear          # remove all cutaways (back to the plain talking clip)

Each --cut starts on the first word of the phrase (found in 10_WORK/words_cut.json, the short's final timeline,
after tighten.py) and lasts <secs>. The plan is checked and adjusted so that:
  - nothing covers the first HOOK_KEEP seconds (the hook stays on the speaker's face),
  - nothing runs into the last TAIL_KEEP seconds,
  - cutaways don't overlap and keep GAP seconds between them,
  - a cutaway is no longer than its clip (minus `in`), and at least MIN_LEN long,
  - start and end land on frame boundaries,
  - two-person shows: no cutaway runs across a speaker switch (10_WORK/speakers.json from speakers.py changes).
Prints what was placed (and anything moved or dropped, with the reason) and writes manifest stages.broll.clips.
Higgsfield motion-graphics moments are placed exactly the same way (they are full-frame clips too).
"""
import argparse, json, re, subprocess, sys
from pathlib import Path

HOOK_KEEP, TAIL_KEEP, GAP, MIN_LEN, LEAD = 1.0, 0.5, 0.5, 1.2, 0.05
SWITCH_MARGIN = 0.25   # a speaker switch closer than this to a cutaway's edge is left alone

norm = lambda w: re.sub(r"[^a-z0-9$%']", "", w.lower())


def find_phrase(words, phrase):
    want = [norm(x) for x in phrase.split() if norm(x)]
    keys = [norm(w["word"]) for w in words]
    hits = [i for i in range(len(keys) - len(want) + 1) if keys[i:i + len(want)] == want]
    return hits


def clip_seconds(f):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                       capture_output=True, text=True)
    return float(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else None


def plan(words, cuts, short_dur, fps, changes=()):
    """cuts: [{"phrase", "secs", "file", "in", "clip_secs"}] -> (placed, notes). `changes`: speaker-switch times
    (speakers.py): a cutaway never runs across one — viewers should see who answers."""
    snap = lambda t: round(round(t * fps) / fps, 3)
    placed, notes = [], []
    for c in cuts:
        hits = find_phrase(words, c["phrase"])
        if not hits:
            notes.append(f"'{c['phrase']}' isn't in this short's words: skipped.")
            continue
        if len(hits) > 1:
            notes.append(f"'{c['phrase']}' appears {len(hits)} times: used the first.")
        start = float(words[hits[0]]["start"]) - LEAD
        length = float(c["secs"])
        if c.get("clip_secs") is not None:
            length = min(length, c["clip_secs"] - float(c.get("in", 0)))
        if start < HOOK_KEEP:
            notes.append(f"'{c['phrase']}': moved to {HOOK_KEEP:g} s so the hook stays on the face.")
            start = HOOK_KEEP
        end = min(start + length, short_dur - TAIL_KEEP)
        placed.append({"phrase": c["phrase"], "file": c["file"], "in": float(c.get("in", 0)),
                       "start": start, "end": end})
    placed.sort(key=lambda p: p["start"])
    out = []
    for p in placed:
        if out and p["start"] < out[-1]["end"] + GAP:
            p["start"] = out[-1]["end"] + GAP
            notes.append(f"'{p['phrase']}': pushed back to {p['start']:.2f} s to leave a gap after the one before.")
        for c in sorted(changes):
            if p["start"] + SWITCH_MARGIN < c < p["end"] - SWITCH_MARGIN:
                p["end"] = c - 0.1
                notes.append(f"'{p['phrase']}': ends at {p['end']:.2f} s, before the other person starts talking.")
                break
        if p["end"] - p["start"] < MIN_LEN:
            notes.append(f"'{p['phrase']}': only {max(0, p['end'] - p['start']):.2f} s would be left: dropped.")
            continue
        p["start"], p["end"] = snap(p["start"]), snap(p["end"])
        out.append(p)
    return out, notes


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    ap.add_argument("--cut", nargs=3, action="append", metavar=("WORDS", "SECS", "FILE"), default=[])
    ap.add_argument("--in", dest="in_points", type=float, action="append", default=[],
                    help="start inside each B-roll clip, in --cut order (default 0)")
    ap.add_argument("--clear", action="store_true")
    a = ap.parse_args()
    proj = a.project.resolve()
    mpath = proj / "manifest.json"
    m = json.loads(mpath.read_text())
    if a.clear:
        m["stages"].setdefault("broll", {})["clips"] = []
        mpath.write_text(json.dumps(m, indent=2))
        print(json.dumps({"clips": []}))
        return
    words = json.loads((proj / "10_WORK" / "words_cut.json").read_text())["words"]
    clip = json.loads((proj / "00_SOURCE" / "clip.json").read_text())
    ing = m["stages"].get("ingest", {})
    segs = ing.get("segments")
    short_dur = sum(b - a for a, b in segs) if segs else float(ing.get("keep_to") or clip["duration"])
    cuts = []
    for k, (phrase, secs, f) in enumerate(a.cut):
        fp = Path(f) if Path(f).is_absolute() else proj / f
        cuts.append({"phrase": phrase, "secs": float(secs), "file": str(fp),
                     "in": a.in_points[k] if k < len(a.in_points) else 0.0,
                     "clip_secs": clip_seconds(fp) if fp.exists() else None})
    sp = proj / "10_WORK" / "speakers.json"
    changes = [c["t"] for c in json.loads(sp.read_text())["changes"]] if sp.exists() else []
    placed, notes = plan(words, cuts, short_dur, float(clip.get("fps") or 30), changes)
    m["stages"].setdefault("broll", {})["clips"] = [{k: p[k] for k in ("file", "start", "end", "in")} for p in placed]
    mpath.write_text(json.dumps(m, indent=2))
    print(json.dumps({"clips": placed, "notes": notes}, indent=1))


if __name__ == "__main__":
    sys.exit(main())
