#!/usr/bin/env python3
"""Short-Form Studio v2 — hook A/B: a second version of an approved short with a different opening.

  hook_variant.py make  <A clip project> --hook-clip <hook.mp4> --hook-src-in S --hook-src-out E --body-from-src B
  hook_variant.py remap <B clip project>          # after B's words exist: B-roll, sound effects, graphics

Only offered once `profile.py unlocked <client>` says so (spec criterion 11). The storyboard marks the short with
"hook_b" and its cost (one more OpusClip cut: just the new opening's range). Steps for Claude:
  1. OpusClip cuts ONLY the new opening (rangeStart/rangeEnd = the hook's source seconds); fetch_clip.py it into
     any folder (e.g. <A>/10_WORK/hook_b/), as for any cut.
  2. `make`: builds the B project next to A (<A folder>_B): its clip = the new opening + A's own clip from the
     body onward (--body-from-src: the SOURCE second where A's body starts, i.e. the first word after A's opening).
     Same framing, same settings, same caption preset; output named <name>_B. A's delivered short is copied as
     <name>_A next to it, so the pair is easy to compare.
  3. In B: the usual steps — engine.py --to ingest, transcribe, restore_punctuation, tighten, end_point —
     exactly as for A (same profile).
  4. `remap`: puts A's B-roll and storyboard sound effects at the same WORDS in B (so they stay in sync even
     though the opening's length changed and pauses were re-cut), rebuilds A's graphics cards from A's card list
     (cards.py, phrase-timed) and the graphics sounds. Anything that sat in A's old opening is dropped and listed.
  5. engine.py <B> → <name>_B.mp4. Check it like any short: only the opening differs.
"""
import argparse, json, re, shutil, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CARDS = HERE.parent / "motion" / "cards.py"
UI = HERE / "ui_sounds.py"
_n = lambda w: re.sub(r"[^a-z0-9$%']", "", str(w).lower())
SKIP = {"stages", "20_DELIVER", "clip.mp4", "words_cut.json", "words_cut.raw.json", "spice_norm.json",
        "director_stream.json", "hook_b", "anim.html", "events.json", "MOGRAPH_alpha.mov", "seq", "previews"}


def probe(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=r_frame_rate:format=duration", "-of", "json", str(p)], capture_output=True, text=True)
    d = json.loads(r.stdout)
    num, den = d["streams"][0]["r_frame_rate"].split("/")
    return int(num) / int(den), float(d["format"]["duration"])


def join(hook, a_clip, body_off, out):
    """hook (whole) + a_clip from body_off to its end, cut on frames at A's frame rate, one encode."""
    fps, _ = probe(a_clip)
    f0 = round(body_off * fps)
    fc = (f"[0:v]fps={fps},scale=1080:1920,setsar=1,setpts=PTS-STARTPTS[hv];[0:a]aresample=48000,asetpts=PTS-STARTPTS[ha];"
          f"[1:v]trim=start_frame={f0},setpts=PTS-STARTPTS[bv];[1:a]atrim=start={f0 / fps:.6f},aresample=48000,"
          f"asetpts=PTS-STARTPTS[ba];[hv][ha][bv][ba]concat=n=2:v=1:a=1[v][a]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(hook), "-i", str(a_clip), "-filter_complex", fc,
                    "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "14",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", str(out)], check=True)


def anchor(words, t, n=3):
    """The phrase (n words) at time t in a short, and t's offset from its first word."""
    i = next((k for k, w in enumerate(words) if float(w["end"]) > t), len(words) - 1)
    return [_n(w["word"]) for w in words[i:i + n] if _n(w["word"])], t - float(words[i]["start"])


def find(words, phrase):
    keys = [_n(w["word"]) for w in words]
    hits = [i for i in range(len(keys) - len(phrase) + 1) if keys[i:i + len(phrase)] == phrase]
    return float(words[hits[0]]["start"]) if hits else None


def move(t, a_words, b_words):
    phrase, off = anchor(a_words, t)
    s = find(b_words, phrase) if phrase else None
    return None if s is None else round(s + off, 3)


def card_in_b(card, a_words, b_words):
    """A's card for B: phrases must still be spoken in B; times in seconds are moved by their words. None = the
    card belonged to A's old opening."""
    def ref(r):
        if isinstance(r, (int, float)):
            return move(float(r), a_words, b_words)
        if r == "end" or str(r).startswith("+"):
            return r
        return r if find(b_words, [_n(x) for x in str(r).split() if _n(x)]) is not None else None
    if card.get("headline"):                    # written for A's opening
        return None
    if "start" not in card:                     # a call to action of its own: always the last seconds
        return card
    start, end = ref(card["start"]), ref(card["end"])
    lines = [[text, ref(on)] for text, on in card.get("lines", [])]
    beats = [{**b, "on": ref(b["on"])} for b in card.get("beats", [])]
    if start is None or end is None or any(on is None for _, on in lines) or any(b["on"] is None for b in beats):
        return None
    return {**card, "start": start, "end": end, **({"lines": lines} if lines else {}), **({"beats": beats} if beats else {})}


def cmd_make(a):
    A = a.project.resolve()
    B = A.parent / f"{A.name}_B"
    if B.exists():
        sys.exit(f"{B} already exists: delete it first to make a fresh B.")
    clipA = json.loads((A / "00_SOURCE" / "clip.json").read_text())
    body_off = a.body_from_src - float(clipA["src_in"])
    if not 0 < body_off < float(clipA["duration"]):
        sys.exit("--body-from-src must fall inside A's clip (a source second after A's opening).")
    shutil.copytree(A, B, ignore=lambda d, names: [x for x in names if x in SKIP or x.endswith(".contract.json")])
    (B / "00_SOURCE").mkdir(exist_ok=True)
    join(Path(a.hook_clip), Path(clipA["file"]), body_off, B / "00_SOURCE" / "clip.mp4")
    fps, dur = probe(B / "00_SOURCE" / "clip.mp4")
    clipB = {**clipA, "file": str(B / "00_SOURCE" / "clip.mp4"), "src_in": a.hook_src_in, "duration": round(dur, 3),
             "parts": [[a.hook_src_in, a.hook_src_out], [a.body_from_src, float(clipA["src_out"])]], "hook_of": str(A)}
    (B / "00_SOURCE" / "clip.json").write_text(json.dumps(clipB, indent=1))
    m = json.loads((A / "manifest.json").read_text().replace(str(A), str(B)))
    name = m["output"]["name"]
    stem, ext = name.rsplit(".", 1)
    m["output"]["name"] = re.sub(r"(_V\d+)$", r"_B\1", stem) + "." + ext if re.search(r"_V\d+$", stem) else f"{stem}_B.{ext}"
    m["stages"]["ingest"] = {k: v for k, v in m["stages"]["ingest"].items() if k not in ("segments", "keep_to", "end_after")}
    m["stages"]["broll"] = {"clips": []}
    m["stages"]["mograph"] = {"html": ""}
    m["stages"]["sfx"] = {**m["stages"].get("sfx", {}), "cues": []}
    (B / "manifest.json").write_text(json.dumps(m, indent=2))
    a_mf = json.loads((A / "manifest.json").read_text())
    remap = {"a_project": str(A), "a_words": str(A / "10_WORK" / "words_cut.json"),
             "a_broll": a_mf["stages"].get("broll", {}).get("clips", []),
             "a_sfx": [c for c in a_mf["stages"].get("sfx", {}).get("cues", []) if c.get("source") != "graphics"],
             "a_cards": str(A / "10_WORK" / "motion" / "cards.json")}      # B's cards are placed on B's own picture
    (B / "10_WORK").mkdir(exist_ok=True)
    (B / "10_WORK" / "hook_b.json").write_text(json.dumps(remap, indent=1))
    copied = None
    delivered = sorted((A / "20_DELIVER").glob("v*/*.mp4"), key=lambda p: p.stat().st_mtime)
    if delivered:
        d = delivered[-1]
        copied = d.with_name(re.sub(r"(_V\d+)?\.mp4$", lambda m_: "_A" + (m_.group(1) or "") + ".mp4", d.name))
        if not copied.exists():
            shutil.copyfile(d, copied)
    print(json.dumps({"b_project": str(B), "b_clip_seconds": round(dur, 2), "output": m["output"]["name"],
                      "a_copy": str(copied) if copied else None,
                      "next": "engine.py --to ingest, transcribe, restore_punctuation, tighten, end_point; then remap"}))


def cmd_remap(a):
    B = a.project.resolve()
    info = json.loads((B / "10_WORK" / "hook_b.json").read_text())
    a_words = json.loads(Path(info["a_words"]).read_text())["words"]
    b_words = json.loads((B / "10_WORK" / "words_cut.json").read_text())["words"]
    notes, mp = [], B / "manifest.json"
    m = json.loads(mp.read_text())
    clips = []
    for c in info["a_broll"]:
        s = move(float(c["start"]), a_words, b_words)
        if s is None:
            notes.append(f"B-roll {Path(c['file']).name} sat in A's old opening: dropped"); continue
        clips.append({**c, "start": s, "end": round(s + float(c["end"]) - float(c["start"]), 3)})
    cues = []
    for c in info["a_sfx"]:
        t = move(float(c["t"]), a_words, b_words)
        if t is None:
            notes.append(f"sound effect {Path(c['file']).name} sat in A's old opening: dropped"); continue
        cues.append({**c, "t": t})
    m["stages"]["broll"]["clips"] = clips
    m["stages"]["sfx"]["cues"] = sorted(cues, key=lambda c: c["t"])
    mp.write_text(json.dumps(m, indent=2))
    cards_out = None
    if Path(info["a_cards"]).exists():
        spec = json.loads(Path(info["a_cards"]).read_text())
        keep = []
        for c in spec:
            moved = card_in_b(c, a_words, b_words)
            if moved:
                keep.append(moved)
            else:
                notes.append(f"graphic '{c.get('headline') or c.get('eyebrow')}' was timed on A's old opening: dropped")
        (B / "10_WORK" / "motion").mkdir(parents=True, exist_ok=True)
        spec_p = B / "10_WORK" / "motion" / "cards_from_A.json"
        spec_p.write_text(json.dumps(keep, indent=1))
        if keep:
            args = [sys.executable, str(CARDS), str(B), str(spec_p)]
            if a.client:
                args += ["--client", a.client]
            r = subprocess.run(args, capture_output=True, text=True)
            cards_out = json.loads(r.stdout or "{}")
            if r.returncode == 0 and a.client:
                subprocess.run([sys.executable, str(UI), "place", str(B), "--client", a.client], capture_output=True)
    print(json.dumps({"broll": len(clips), "sfx": len(cues), "graphics": cards_out, "notes": notes}, indent=1))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("make"); p.add_argument("project", type=Path); p.add_argument("--hook-clip", required=True)
    p.add_argument("--hook-src-in", type=float, required=True); p.add_argument("--hook-src-out", type=float, required=True)
    p.add_argument("--body-from-src", type=float, required=True)
    p = sub.add_parser("remap"); p.add_argument("project", type=Path)
    p.add_argument("--client", help="for the graphics style kit and graphics sounds")
    a = ap.parse_args()
    return {"make": cmd_make, "remap": cmd_remap}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
