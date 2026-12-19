#!/usr/bin/env python3
"""Short-Form Studio — plan the gentle zooms for a short (stages.zoom in its manifest). On by default for every short.

  zoom_plan.py <clip project> [--client "<client>"] [--phrase "bought a job" …] [--clear]

Key phrases are the captions marked `payoff` (then `emphasis`) in 10_WORK/director_stream.json, at most one every
4 s; --phrase names them yourself (words as in 10_WORK/words_cut.json). How far, how long and where from come
from the profile's `zooms`. The render stage (render/stages/zoom.py) keeps every move inside one shot. Run it
after the caption style stream is written; then engine.py.
"""
import argparse, importlib.util, json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAP = 4.0
_n = lambda w: re.sub(r"[^a-z0-9$%']", "", str(w).lower())


def profile():
    sp = importlib.util.spec_from_file_location("sfs_profile", HERE / "profile.py")
    m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
    return m


def find(words, phrase):
    want, keys = [_n(x) for x in phrase.split() if _n(x)], [_n(w["word"]) for w in words]
    for i in range(len(keys) - len(want) + 1):
        if want and keys[i:i + len(want)] == want:
            return float(words[i]["start"])
    sys.exit(f"Not found in the short's words: {phrase!r}")


def from_captions(stream, norm):
    """Times of the key words in the caption style stream: payoff first, emphasis to fill, spaced out."""
    picked = []
    for tier in ("payoff", "emphasis"):
        for i, s in sorted(stream.get("words", {}).items(), key=lambda kv: int(kv[0])):
            if s.get("w") == tier and int(i) < len(norm):
                t = float(norm[int(i)]["start"])
                if all(abs(t - p) >= GAP for p in picked):
                    picked.append(t)
    return sorted(round(t, 3) for t in picked)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    ap.add_argument("--client", default="default")
    ap.add_argument("--phrase", action="append", default=[])
    ap.add_argument("--clear", action="store_true", help="no zooms in this short (the client asked for none)")
    a = ap.parse_args()
    mp = a.project / "manifest.json"
    m = json.loads(mp.read_text())
    prof = profile()
    z = (prof.effective(a.client) or prof.defaults()).get("zooms") or {}
    if a.clear or z.get("when") == "none":
        m["stages"]["zoom"] = {"enabled": False, "off_on_purpose": True}
    else:
        work = a.project / "10_WORK"
        if a.phrase:
            words = json.loads((work / "words_cut.json").read_text())["words"]
            phrases = sorted(find(words, p) for p in a.phrase)
        else:
            files = work / "director_stream.json", work / "spice_norm.json"
            phrases = from_captions(*(json.loads(f.read_text()) for f in files[:1]),
                                    json.loads(files[1].read_text())["words"]) if all(f.exists() for f in files) else []
        lo, hi = z.get("move_seconds") or (1.0, 1.5)
        m["stages"]["zoom"] = {"enabled": True, "phrases": phrases, "step": z.get("jump_cut_step", 1.07),
                               "max_scale": z.get("max_scale", 1.13), "move_s": round((lo + hi) / 2, 2)}
    mp.write_text(json.dumps(m, indent=2))
    print(json.dumps({"zoom": m["stages"]["zoom"]}))


if __name__ == "__main__":
    main()
