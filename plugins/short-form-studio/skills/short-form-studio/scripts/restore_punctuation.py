#!/usr/bin/env python3
"""Short-Form Studio v2 — put punctuation and capitals back on a short's words from OpusClip's transcript.

  restore_punctuation.py <clip project> --source-words <episode>/10_WORK/source_words.json

Whisper sometimes returns a short's words with no punctuation or capitals (pilot, Nov 17: outdoor vlog audio with
wind and street noise — "its a three bed one bath if i were"). Captions break between sentences at . ? ! , so they'd
run sentences together. OpusClip's transcript of the same stretch is punctuated: this lines the two up word by word
(by spelling, ignoring case and punctuation) and copies OpusClip's spelling of each matching word onto Whisper's word,
keeping Whisper's timing. Words that don't match keep Whisper's text. Run it right after transcribe_local.py.
"""
import argparse, difflib, json, re, sys
from pathlib import Path

norm = lambda w: re.sub(r"[^a-z0-9$%]", "", w.lower())


def needs_it(words):
    """True if the words look unpunctuated (almost no . ? ! , and no capitals)."""
    if len(words) < 8:
        return False
    text = " ".join(w["word"] for w in words)
    return len(re.findall(r"[.?!,]", text)) < len(words) / 25 and not re.search(r"[A-Z]", text)


def restore(words, src_words):
    a = [norm(w["word"]) for w in words]
    b = [norm(w["word"]) for w in src_words]
    changed = 0
    for blk in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for k in range(blk.size):
            w, s = words[blk.a + k], src_words[blk.b + k]
            if w["word"] != s["word"] and norm(s["word"]) == norm(w["word"]):
                w["word"] = s["word"]
                changed += 1
    return changed


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    ap.add_argument("--source-words", required=True)
    ap.add_argument("--force", action="store_true", help="also when the words already look punctuated")
    a = ap.parse_args()
    proj = a.project.resolve()
    wp = proj / "10_WORK" / "words_cut.json"
    data = json.loads(wp.read_text())
    if not a.force and not needs_it(data["words"]):
        print(json.dumps({"changed": 0, "note": "already punctuated; nothing to do"}))
        return
    clip = json.loads((proj / "00_SOURCE" / "clip.json").read_text())
    src = json.loads(Path(a.source_words).read_text())
    src = src["words"] if isinstance(src, dict) else src
    lo, hi = float(clip["src_in"]) - 1.0, float(clip["src_out"]) + 1.0
    window = [w for w in src if lo <= float(w["start"]) <= hi and w.get("word")]
    raw = proj / "10_WORK" / "words_cut.raw.json"
    if raw.exists():                                   # tighten.py's untouched copy gets the same fix
        rd = json.loads(raw.read_text()); restore(rd["words"], window); raw.write_text(json.dumps(rd, indent=2))
    n = restore(data["words"], window)
    wp.write_text(json.dumps(data, indent=2))
    print(json.dumps({"changed": n, "words": len(data["words"]),
                      "preview": " ".join(w["word"] for w in data["words"][:16])}))


if __name__ == "__main__":
    sys.exit(main())
