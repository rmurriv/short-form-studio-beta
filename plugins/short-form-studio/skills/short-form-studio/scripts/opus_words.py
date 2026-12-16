#!/usr/bin/env python3
"""Short-Form Studio v2 — OpusClip transcript -> source_words.json (the v1.2 word format).

  opus_words.py <opus_transcript.json> --out 10_WORK/source_words.json [--text 10_WORK/transcript.txt]

Input: the JSON returned by OpusClip's get_transcript (whole source video):
  {"project_id", "paragraphs": [{"start_ms", "end_ms", "text", "speaker", "words": [{"word", "start_ms", "end_ms"}]}]}
Output: {"source": "opusclip", "project_id", "duration", "speakers", "words": [{"word", "start", "end", "prob", "speaker"}]}
  — seconds, punctuation kept (director_template.py --words relies on it), same shape as transcribe_local.py,
  so remap_words.py, spice_format.py and the caption director work unchanged. No Whisper run.
--text writes a compact, timestamped reading copy (one line per paragraph) for Claude to pick moments from.
"""
import argparse, json, sys
from pathlib import Path


def opus_to_words(transcript: dict) -> list[dict]:
    paras = transcript.get("paragraphs")
    if not paras:
        raise ValueError("This OpusClip transcript has no paragraphs yet: the project may still be processing.")
    words = []
    for p in paras:
        spk = p.get("speaker")
        for w in p.get("words") or []:
            text = str(w.get("word", "")).strip()
            if not text or text.startswith("__"):   # OpusClip marks pauses as "__silence" words
                continue
            start, end = float(w["start_ms"]) / 1000, float(w["end_ms"]) / 1000
            words.append({"word": text, "start": round(start, 3), "end": round(max(end, start), 3),
                          "prob": 1.0, "speaker": spk})
    if not words:
        raise ValueError("This OpusClip transcript has paragraphs but no timed words.")
    words.sort(key=lambda w: w["start"])
    return words


def reading_copy(transcript: dict) -> str:
    def ts(ms):
        s = int(ms) // 1000
        return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}"
    return "\n".join(f"[{ts(p['start_ms'])}-{ts(p['end_ms'])}] {p.get('speaker', '?')}: {p.get('text', '').strip()}"
                     for p in transcript.get("paragraphs") or [])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("transcript", type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--text", type=Path)
    a = ap.parse_args()
    t = json.loads(a.transcript.read_text())
    try:
        words = opus_to_words(t)
    except ValueError as e:
        sys.exit(str(e))
    speakers = sorted({w["speaker"] for w in words if w["speaker"]})
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps({"source": "opusclip", "project_id": t.get("project_id"),
                                 "duration": words[-1]["end"], "speakers": speakers, "words": words}, indent=1))
    if a.text:
        a.text.write_text(reading_copy(t) + "\n")
    print(json.dumps({"words": len(words), "duration_s": words[-1]["end"], "speakers": speakers,
                      "out": str(a.out), "text": str(a.text) if a.text else None}))


if __name__ == "__main__":
    main()
