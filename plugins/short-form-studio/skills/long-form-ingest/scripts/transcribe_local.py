#!/usr/bin/env python3
"""Local, key-free transcription via faster-whisper — the no-Groq-key fallback.

This is the canonical offline transcriber for the pipeline. It produces word-level
JSON in the same shape the Groq path emits, so mining/cutting/captions all consume it
unchanged:
    {"source","start","end","duration","language","text",
     "words":[{"word","start","end","prob"}, ...]}

Whole file:        transcribe_local.py audio.wav --out words.json
A [start,end] clip: transcribe_local.py source.mp4 --out clip.json --start 0 --end 47.2
                    (word timestamps are rebased to the clip — i.e. start at 0)

Model size defaults to 'small' (good speed/quality on CPU). Override with --model or
the VIBE_WHISPER_MODEL env var (e.g. 'large-v3' for max quality, slower on CPU).
"""
from __future__ import annotations
import argparse, json, os, subprocess, sys, tempfile
from pathlib import Path

# Use the model already installed for this kit, including when invoked directly.
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from vibe_credentials import load_local_settings
load_local_settings()


def _extract_segment(src: str, start: float, end: float) -> str:
    """ffmpeg-extract [start,end] to a temp 16k mono wav; words then rebase to 0."""
    tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False).name
    subprocess.run(
        ["ffmpeg", "-y", "-ss", f"{start}", "-to", f"{end}", "-i", src,
         "-ac", "1", "-ar", "16000", "-vn", tmp],
        check=True, capture_output=True,
    )
    return tmp



def _use_mlx() -> bool:
    """Apple Silicon + mlx-whisper installed, unless SFS_WHISPER=cpu forces the CPU path."""
    import platform
    if os.environ.get("SFS_WHISPER", "").lower() == "cpu":
        return False
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        return False
    try:
        import mlx_whisper  # noqa: F401
        return True
    except Exception:
        return False


def _probe_duration(path) -> float:
    import subprocess
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                              "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout
        return round(float(out.strip()), 3)
    except Exception:
        return 0.0

_NUM_TAIL = __import__("re").compile(r"^[,.]\d")


def merge_number_pieces(words):
    """Short-Form Studio: Whisper sometimes splits a number into tokens ("24", ",000" / "3", ".5").
    Join a piece that starts with ',digit' or '.digit' onto a previous word ending in a digit, so captions
    show "24,000" as one word (spike T6 split the punchline "24,000 CDs" across two captions)."""
    out = []
    for w in words:
        if out and _NUM_TAIL.match(w["word"]) and out[-1]["word"][-1:].isdigit():
            prev = out[-1]
            prev["word"] += w["word"]
            prev["end"] = w["end"]
            prev["prob"] = round(min(prev.get("prob", 1.0), w.get("prob", 1.0)), 3)
        else:
            out.append(dict(w))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Local key-free transcription (faster-whisper).")
    ap.add_argument("input")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--start", type=float, default=None)
    ap.add_argument("--end", type=float, default=None)
    ap.add_argument("--model", default=os.environ.get("VIBE_WHISPER_MODEL", "small"),
                    help="faster-whisper model size (small|medium|large-v3|...). Env: VIBE_WHISPER_MODEL")
    ap.add_argument("--device", default=os.environ.get("VIBE_WHISPER_DEVICE", "cpu"))
    ap.add_argument("--compute-type", default=os.environ.get("VIBE_WHISPER_COMPUTE", "int8"))
    a = ap.parse_args()

    try:
        from faster_whisper import WhisperModel
    except ImportError:
        sys.exit("faster-whisper not installed. Run: pip install faster-whisper  "
                 "(or set GROQ_API_KEY to use the cloud path).")

    src, tmp = a.input, None
    seg = a.start is not None and a.end is not None
    if seg:
        src = _extract_segment(a.input, a.start, a.end)

    print(f"[transcribe_local] model={a.model} device={a.device} → transcribing"
          f"{' segment' if seg else ''}…", file=sys.stderr)
    words, texts = [], []
    info = None
    if _use_mlx():
        # Short-Form Studio: Apple Silicon fast path — Whisper on the Mac's GPU via MLX.
        import mlx_whisper
        repo = os.environ.get("SFS_MLX_MODEL", "mlx-community/whisper-large-v3-turbo")
        print(f"[transcribe_local] Apple Silicon GPU (mlx) model={repo}", file=sys.stderr)
        res = mlx_whisper.transcribe(src, path_or_hf_repo=repo, word_timestamps=True)
        for s in res.get("segments", []):
            texts.append(s.get("text", ""))
            for w in (s.get("words") or []):
                words.append({"word": str(w["word"]).strip(), "start": round(float(w["start"]), 3),
                              "end": round(float(w["end"]), 3),
                              "prob": round(float(w.get("probability", 0.0) or 0.0), 3)})
        dur = _probe_duration(src)
        info = type("I", (), {"duration": dur, "language": res.get("language")})()
    else:
        from faster_whisper import WhisperModel
        model = WhisperModel(a.model, device=a.device, compute_type=a.compute_type)
        segments, info = model.transcribe(
            src, word_timestamps=True, vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 300},
        )
        for s in segments:
            texts.append(s.text)
            for w in (s.words or []):
                words.append({
                    "word": w.word.strip(),
                    "start": round(float(w.start), 3),
                    "end": round(float(w.end), 3),
                    "prob": round(float(w.probability or 0.0), 3),
                })

    words = merge_number_pieces(words)
    out = {
        "source": a.input,
        "start": a.start if seg else 0.0,
        "end": a.end if seg else round(float(getattr(info, "duration", 0.0) or 0.0), 3),
        "duration": round(float(getattr(info, "duration", 0.0) or 0.0), 3),
        "language": getattr(info, "language", None),
        "text": "".join(texts).strip(),
        "words": words,
    }
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, indent=2))
    if tmp:
        try: os.unlink(tmp)
        except OSError: pass
    print(f"[transcribe_local] {len(words)} words → {a.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
