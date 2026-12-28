#!/usr/bin/env python3
"""Short-Form Studio — transcribe once, reuse everywhere.

Turns the FULL-SOURCE word transcript into word timings for a clip, using the exact
silence-snapped segment boundaries the cut stage used. No second Whisper run.

  remap_words.py <project> --source-words 10_WORK/source_words.json --target cut       --out 10_WORK/words_cut.json
  remap_words.py <project> --source-words 10_WORK/source_words.json --target delivered --out 10_WORK/motion/words.json

--target cut        timeline of the cut (what captions are timed to)
--target delivered  timeline of the delivered short (cut timeline minus the lead-in trim) — for Part 2

Run AFTER the engine has built the cut stage (it reads the cut's .meta.json). A word is kept when
its midpoint falls inside a kept segment; its start/end are clamped to that segment.
Speech-to-text often stretches a word over the silence beside it, so word edges are first moved onto the voice, using
the source's own sound around each segment. The source words file itself is not changed.
"""
import argparse, json, sys
from pathlib import Path


def latest_meta(project: Path, stage: str):
    metas = sorted((project / "10_WORK" / "stages" / stage).glob("*.meta.json"),
                   key=lambda p: p.stat().st_mtime)
    return json.loads(metas[-1].read_text()) if metas else None


def onto_voice(proj, segs, words):
    """Move word edges out of silence, measured on the source around each kept segment."""
    here = Path(__file__).resolve()
    sys.path[:0] = [str(here.parent), str(here.parents[3] / "lib" / "_shared")]
    m = proj / "manifest.json"
    cfg = (json.loads(m.read_text()).get("stages") or {}).get("cut") or {} if m.exists() else {}
    spec = Path(cfg.get("spec") or "10_WORK/cuts.json")
    spec = spec if spec.is_absolute() else proj / spec
    if not cfg.get("source_audio") or not spec.exists() or \
            any(s.get("source_audio") or s.get("source_video") for s in json.loads(spec.read_text())["segments"]):
        return                                       # no source sound to measure, or several sources in one clip
    src = Path(cfg["source_audio"])
    src = src if src.is_absolute() else proj / src
    from snap_silence import _read_window, loudness, quiet_level
    from tighten import fix_word_timing, silences
    for s in segs:
        lo, hi = max(0.0, float(s["src_in"]) - 10), float(s["src_out"]) + 10
        y = _read_window(src, lo, hi - lo)
        db = loudness(y) if y is not None and len(y) > 1600 else None
        level = quiet_level(db) if db is not None else None
        if level:                                    # 0.2 s: shorter dips are inside words
            fix_word_timing([w for w in words if w["end"] > s["src_in"] and w["start"] < s["src_out"]],
                            [(a + lo, b + lo) for a, b in silences(db, 0.2, level=level[0])])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project", type=Path)
    ap.add_argument("--source-words", required=True, type=Path)
    ap.add_argument("--target", choices=["cut", "delivered"], default="cut")
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    proj = a.project.resolve()
    sw = a.source_words if a.source_words.is_absolute() else proj / a.source_words
    out = a.out if a.out.is_absolute() else proj / a.out

    cut = latest_meta(proj, "cut") or latest_meta(proj, "ingest")   # v2 cloud route: ingest = the OpusClip clip
    if not cut:
        sys.exit("No cut stage yet — run engine.py first (it stops at captions; that's fine).")
    segs = cut["meta"]["segments"]
    if any("src_in" not in s for s in segs):
        sys.exit("This cut was built by an older engine without source spans. Re-run: engine.py <project> --from cut")
    fps = float(cut["meta"]["fps"])

    shift = 0.0
    if a.target == "delivered":
        lf = latest_meta(proj, "leadfix")
        shift = float((lf or {}).get("meta", {}).get("head_trim", 0.0) or 0.0)

    words = json.loads(sw.read_text())["words"]
    if latest_meta(proj, "cut"):
        onto_voice(proj, segs, words)
    res = []
    kept_ids = set()
    for s in segs:
        si, so = float(s["src_in"]), float(s["src_out"])
        t0 = s["in_frame"] / fps            # where this segment starts in the cut timeline
        for w in words:
            mid = (w["start"] + w["end"]) / 2
            if si <= mid < so:
                kept_ids.add(id(w))
                st = max(w["start"], si) - si + t0 - shift
                en = min(w["end"], so) - si + t0 - shift
                if en > 0:
                    res.append({"word": w["word"], "start": round(max(0.0, st), 3),
                                "end": round(en, 3), "prob": w.get("prob", 1.0)})
    # Short-Form Studio: a word is kept when its MIDPOINT is inside a kept span (stops cut-out words
    # leaking in). But Whisper sometimes stretches a word over a pause ("I" timed 0.00-1.06 when it is
    # spoken at 0.96), so a word that IS in the cut can be dropped with no trace. List every word that
    # overlaps a kept span but was dropped, so the caller checks it against the audio.
    check = []
    for w in words:
        if id(w) in kept_ids:
            continue
        for s in segs:
            si, so = float(s["src_in"]), float(s["src_out"])
            ov = min(w["end"], so) - max(w["start"], si)
            if ov > 0.02:
                check.append({"word": w["word"], "src_start": w["start"], "src_end": w["end"],
                              "overlap_s": round(ov, 3)})
                break
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"source": str(sw), "target": a.target, "head_trim": shift,
                               "words": res}, indent=1))
    report = {"words": len(res), "out": str(out), "target": a.target}
    if check:
        report["CHECK_THESE_WORDS"] = check
        report["why"] = ("These words overlap the cut but their Whisper timing puts most of them outside it, so "
                         "they were left out. Listen at those times (silencedetect/RMS); if a word is really "
                         "spoken inside the cut, fix its start/end in the source words file and run this again.")
        print("WARNING: possibly-dropped words: " + ", ".join(c["word"] for c in check), file=sys.stderr)
    print(json.dumps(report))


if __name__ == "__main__":
    sys.exit(main())
