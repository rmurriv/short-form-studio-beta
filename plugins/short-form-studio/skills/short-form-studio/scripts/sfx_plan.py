#!/usr/bin/env python3
"""Short-Form Studio v2 — place sound-effect cues on a short and write them into the manifest.

  sfx_plan.py <clip project> --word "same mistake" 00_SOURCE/sfx/pop.mp3 [--offset -0.05]
                             --broll 1 00_SOURCE/sfx/whoosh.mp3 [--offset -0.25]
                             --at 9.5 00_SOURCE/sfx/tick.mp3
  sfx_plan.py <clip project> --clear

Cue kinds (repeat any of them; each may be followed by its own --offset, default 0):
  --word "<words>" FILE   on the first word of the phrase (10_WORK/words_cut.json, the short's final timeline)
  --broll N FILE          on the start of cutaway N (1 = first) from manifest stages.broll.clips — a whoosh usually
                          wants --offset -0.25 so its swell lands on the cut
  --at SECONDS FILE       at an exact time
Graphics sounds (ui_sounds.py, "source": "graphics") are kept. A cue that would start before 0 or after the short ends is dropped with a note. Writes stages.sfx.cues.
"""
import argparse, json, re, sys
from pathlib import Path

norm = lambda w: re.sub(r"[^a-z0-9$%']", "", w.lower())


def find_phrase(words, phrase):
    want = [norm(x) for x in phrase.split() if norm(x)]
    keys = [norm(w["word"]) for w in words]
    return [i for i in range(len(keys) - len(want) + 1) if keys[i:i + len(want)] == want]


def plan(cues, words, brolls, short_dur):
    """cues: [{"kind": word|broll|at, "ref", "file", "offset"}] -> (placed [{file, t, trigger}], notes)."""
    placed, notes = [], []
    for c in cues:
        if c["kind"] == "word":
            hits = find_phrase(words, c["ref"])
            if not hits:
                notes.append(f"'{c['ref']}' isn't in this short's words: cue skipped."); continue
            trig = float(words[hits[0]]["start"])
        elif c["kind"] == "broll":
            k = int(c["ref"]) - 1
            if not 0 <= k < len(brolls):
                notes.append(f"There is no cutaway {c['ref']}: cue skipped."); continue
            trig = float(brolls[k]["start"])
        else:
            trig = float(c["ref"])
        t = round(trig + float(c.get("offset", 0)), 3)
        if t < 0 or t >= short_dur:
            notes.append(f"Cue at {t:.2f} s is outside the short (0–{short_dur:.2f} s): dropped."); continue
        placed.append({"file": c["file"], "t": t, "trigger": round(trig, 3)})
    return sorted(placed, key=lambda p: p["t"]), notes


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    ap.add_argument("--clear", action="store_true")
    a, rest = ap.parse_known_args()
    proj = a.project.resolve()
    mpath = proj / "manifest.json"
    m = json.loads(mpath.read_text())
    if a.clear:
        sfx = m["stages"].setdefault("sfx", {})
        sfx["cues"] = [c for c in sfx.get("cues", []) if c.get("source") == "graphics"]   # ui_sounds.py owns those
        mpath.write_text(json.dumps(m, indent=2)); print(json.dumps({"cues": []})); return
    cues, i = [], 0
    while i < len(rest):
        flag = rest[i]
        if flag in ("--word", "--broll", "--at") and i + 2 < len(rest) + 1:
            ref, f = rest[i + 1], rest[i + 2]
            fp = Path(f) if Path(f).is_absolute() else proj / f
            cues.append({"kind": flag[2:], "ref": ref, "file": str(fp), "offset": 0.0}); i += 3
        elif flag == "--offset" and cues:
            cues[-1]["offset"] = float(rest[i + 1]); i += 2
        else:
            sys.exit(f"Didn't understand '{flag}'. See --help.")
    words = json.loads((proj / "10_WORK" / "words_cut.json").read_text())["words"]
    clip = json.loads((proj / "00_SOURCE" / "clip.json").read_text())
    ing = m["stages"].get("ingest", {})
    segs = ing.get("segments")
    short_dur = sum(b - a for a, b in segs) if segs else float(ing.get("keep_to") or clip["duration"])
    placed, notes = plan(cues, words, m["stages"].get("broll", {}).get("clips", []), short_dur)
    sfx = m["stages"].setdefault("sfx", {})
    keep = [c for c in sfx.get("cues", []) if c.get("source") == "graphics"]   # graphics sounds: ui_sounds.py
    sfx["cues"] = sorted(keep + [{"file": p["file"], "t": p["t"]} for p in placed], key=lambda c: c["t"])
    mpath.write_text(json.dumps(m, indent=2))
    print(json.dumps({"cues": placed, "notes": notes}, indent=1))


if __name__ == "__main__":
    sys.exit(main())
