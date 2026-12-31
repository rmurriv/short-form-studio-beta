#!/usr/bin/env python3
"""Short-Form Studio: start a caption 'director' (per-word styling) bound to a normalized transcript.

  director_template.py <spice_norm.json> --out director_stream.json [--strong 3,12] [--emphasis 29] [--payoff 43,44]
                       [--words words_cut.json] [--break-after 7,19] [--key 21,22,23]

Every word starts at the base weight. List word indexes (from spice_norm.json) to emphasise:
  --strong   = a little heavier (stressed words)
  --emphasis = heavier still (key words, numbers)
  --payoff   = the heaviest (the one punch word / the payoff)
  --key      = a key phrase: its words in a row stand alone, heaviest and bigger (the preset's key size:
               make_caption_preset.py --key-size). 2-4 per short.
--words (recommended): the timed, PUNCTUATED words the captions came from (words_cut.json). spice_format
  drops full stops, so the caption engine could only see sentence ends as pauses — and tight pacing cuts
  those pauses below its 0.35 s threshold, merging the end of one sentence with the start of the next
  ("studio transcribing"). With --words, every word that ended a sentence or clause (. ? ! ,) gets break_after, so
  a caption never runs across a sentence end. --break-after adds manual breaks by index.
The file is fingerprinted to that exact spice_norm.json; if the transcript changes, rebuild it.
"""
import argparse, hashlib, json
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("norm"); ap.add_argument("--out", required=True)
for k in ("strong", "emphasis", "payoff", "italic", "break-after", "key"):
    ap.add_argument(f"--{k}", default="")
ap.add_argument("--words", default="", help="punctuated timed words (words_cut.json) -> auto sentence breaks")
a = ap.parse_args()
norm = Path(a.norm)
words = json.loads(norm.read_text())["words"]
idx = lambda s: {int(x) for x in s.split(",") if x.strip()}
styles = {}
for k in ("strong", "emphasis", "payoff"):
    for i in idx(getattr(a, k)):
        styles.setdefault(str(i), {"c": "speaker"})["w"] = k
for i in idx(a.italic):
    styles.setdefault(str(i), {"c": "speaker"})["i"] = True
for i in range(len(words)):
    styles.setdefault(str(i), {"w": "base", "c": "speaker"})
breaks = idx(a.break_after)
key = idx(a.key)
for i in key:
    styles[str(i)] = {"c": "speaker", **styles[str(i)], "w": "payoff", "s": "key"}
    breaks |= {k for k, other in ((i - 1, i - 1), (i, i + 1)) if k >= 0 and other not in key}
if a.words:
    src = json.loads(Path(a.words).read_text())
    src = src["words"] if isinstance(src, dict) else src
    for i, w in enumerate(words):   # match by start time: spice_format keeps timestamps, may re-tokenise
        near = min(src, key=lambda x: abs(float(x["start"]) - float(w["start"])), default=None)
        if near and abs(float(near["start"]) - float(w["start"])) <= 0.08 and \
                str(near.get("word", near.get("text", ""))).rstrip().endswith((".", "?", "!", ",")):  # same set generate_spice breaks on
            breaks.add(i)
for i in breaks:
    if i < len(words) - 1:          # no break needed after the last word
        styles[str(i)]["break_after"] = True
out = {"words_sha256": hashlib.sha256(norm.read_bytes()).hexdigest(),
       "words": dict(sorted(styles.items(), key=lambda kv: int(kv[0]))), "voice_spans": []}
Path(a.out).write_text(json.dumps(out, indent=1))
print(f"{len(words)} words -> {a.out}" + (f" | sentence breaks after {sorted(i for i in breaks if i < len(words) - 1)}" if breaks else ""))
