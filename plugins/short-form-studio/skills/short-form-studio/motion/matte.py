#!/usr/bin/env python3
"""Short-Form Studio — cut the speaker out of the video (rotoscope), for text that sits BEHIND the head.

  matte.py frames <video> --out <dir> --frames <first> <last> [--step 2]   # m_<frame>.png cutouts
  matte.py setup                                                            # get the model now (asks nothing)

Used by render_frames.py for Editorial Light pages: the hook word (and any beat marked "behind": true) is drawn
behind a cutout of the speaker, so the head sits in front of the word, like a magazine cover.

How: Robust Video Matting (MobileNetV3, ONNX, MIT licence, Lin et al. 2021) on this computer's CPU through
onnxruntime. It is a video model: it carries memory from frame to frame, so hair and edges stay steady instead
of flickering. Each cutout is the video frame with the matte as its transparency (1080x1920 PNG).

The model (15 MB) downloads once from GitHub into ~/.short-form-studio/models/ (SFS_LIBRARY's parent if set).
Ask the user before the first download. Needs `pip install onnxruntime` in the Studio's environment.
Only the frames that need it are processed (a 2.5 s hook = ~75 frames, a few seconds of work).
"""
import argparse, json, os, subprocess, sys
from pathlib import Path

MODEL_URL = ("https://github.com/PeterL1n/RobustVideoMatting/releases/download/v1.0.0/"
             "rvm_mobilenetv3_fp32.onnx")
WARMUP = 12          # frames run before the first one kept, so the model's memory has settled


def model_path() -> Path:
    lib = os.environ.get("SFS_LIBRARY")
    base = Path(lib).parent if lib else Path.home() / ".short-form-studio"
    return base / "models" / "rvm_mobilenetv3_fp32.onnx"


def available():
    """(ok, reason) — whether cutouts can be made right now, without downloading anything."""
    try:
        import onnxruntime  # noqa: F401
    except Exception:
        return False, "onnxruntime is not installed (pip install onnxruntime)"
    if not model_path().exists():
        return False, f"the matting model isn't downloaded yet (matte.py setup → {model_path()})"
    return True, ""


def setup():
    p = model_path()
    if p.exists():
        return p
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".part")
    subprocess.run(["curl", "-fL", "--retry", "3", "-o", str(tmp), MODEL_URL], check=True)
    if tmp.stat().st_size < 10_000_000:
        tmp.unlink(missing_ok=True)
        sys.exit("The matting model download looks incomplete. Try again.")
    tmp.replace(p)
    return p


def _fps(video):
    from fractions import Fraction
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=r_frame_rate", "-of", "default=nw=1:nk=1", str(video)],
                         capture_output=True, text=True, check=True).stdout.strip()
    return Fraction(out.split()[0])


def cutouts(video, out, first, last, step=1, keep=None):
    """Write m_<n>.png (RGBA) for source frames first..last (every <step>th, plus any in <keep>).
    Returns the list of frame numbers written. Frames already on disk are skipped."""
    import numpy as np, onnxruntime as ort
    from PIL import Image
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    want = set(range(first, last + 1, step)) | set(keep or [])
    todo = sorted(n for n in want if not (out / f"m_{n:05d}.png").exists())
    if not todo:
        return sorted(want)
    fps = _fps(video)
    start = max(0, todo[0] - WARMUP)
    end = todo[-1]
    n_read = end - start + 1
    W, H = 1080, 1920
    proc = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{float(start / fps):.6f}", "-i", str(video),
                             "-frames:v", str(n_read), "-vf", f"scale={W}:{H}:in_range=tv:in_color_matrix=bt709:out_range=pc:flags=lanczos+accurate_rnd+full_chroma_int+full_chroma_inp", "-f", "rawvideo",
                             "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    sess = ort.InferenceSession(str(model_path()), providers=["CPUExecutionProvider"])
    rec = [np.zeros((1, 1, 1, 1), dtype=np.float32)] * 4
    dsr = np.array([0.25], dtype=np.float32)
    todo_set = set(todo)
    for i in range(n_read):
        buf = proc.stdout.read(W * H * 3)
        if len(buf) < W * H * 3:
            break
        rgb = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
        src = (rgb.astype(np.float32) / 255.0).transpose(2, 0, 1)[None]
        fgr, pha, *rec = sess.run(None, {"src": src, "r1i": rec[0], "r2i": rec[1], "r3i": rec[2], "r4i": rec[3],
                                         "downsample_ratio": dsr})
        n = start + i
        if n in todo_set:
            a = np.clip(pha[0, 0] * 255.0, 0, 255).astype(np.uint8)
            Image.fromarray(np.dstack([rgb, a]), "RGBA").save(out / f"m_{n:05d}.png", compress_level=1)
    proc.stdout.close(); proc.wait()
    return sorted(want)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("setup")
    f = sub.add_parser("frames"); f.add_argument("video"); f.add_argument("--out", required=True)
    f.add_argument("--frames", nargs=2, type=int, required=True); f.add_argument("--step", type=int, default=1)
    a = ap.parse_args()
    if a.cmd == "setup":
        print(json.dumps({"model": str(setup())})); return 0
    ok, why = available()
    if not ok:
        print(json.dumps({"error": why})); return 2
    done = cutouts(a.video, a.out, a.frames[0], a.frames[1], a.step)
    print(json.dumps({"cutouts": len(done), "out": a.out}))


if __name__ == "__main__":
    sys.exit(main())
