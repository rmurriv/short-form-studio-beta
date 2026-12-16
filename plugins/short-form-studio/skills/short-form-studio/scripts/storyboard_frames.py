#!/usr/bin/env python3
"""Short-Form Studio v2 — one vertical screenshot per short for the storyboard, before anything is cut.

  storyboard_frames.py storyboard.json --source <video file | YouTube link> [--offset 1.5]

For each short with "src_in" (source seconds where the pick starts) it grabs the frame at src_in + offset,
crops it 9:16 around the largest face (YuNet, the same detector the reframe stage uses; centre crop if no
face), saves <storyboard dir>/storyboard_frames/short_<n>.jpg and writes its path into the short's "thumb".
YouTube: yt-dlp (in the plugin's requirements) gives a streaming address for a 720p-or-lower version and
ffmpeg reads just that one frame from it — a few MB, never the whole video.
"""
import argparse, json, subprocess, sys
from pathlib import Path

import cv2
import numpy as np

MODEL = Path(__file__).resolve().parents[2] / "horizontal-to-vertical" / "scripts" / "yunet.onnx"
W, H = 360, 640


def stream(source: str):
    """(input address, extra ffmpeg args) for a file or a YouTube link."""
    if not source.startswith(("http://", "https://")):
        return source, []
    import yt_dlp
    opts = {"quiet": True, "no_warnings": True, "skip_download": True,
            "format": "bv*[height<=720][vcodec^=avc1]/bv*[height<=720][ext=mp4]/b[height<=720]/b"}
    with yt_dlp.YoutubeDL(opts) as y:
        info = y.extract_info(source, download=False)
    f = info if info.get("url") else info["requested_formats"][0]
    hdr = "".join(f"{k}: {v}\r\n" for k, v in (f.get("http_headers") or {}).items())
    return f["url"], (["-headers", hdr] if hdr else [])


def grab(src: str, extra: list, t: float, out: Path):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *extra, "-ss", f"{t:.2f}", "-i", src, "-frames:v", "1",
                    "-q:v", "2", str(out)], check=True, timeout=120)


def face_crop(img: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    cw = min(w, int(round(h * 9 / 16)))
    cx = w / 2
    if MODEL.exists():
        scale = 640 / max(w, h)
        small = cv2.resize(img, (int(w * scale), int(h * scale)))
        det = cv2.FaceDetectorYN.create(str(MODEL), "", (small.shape[1], small.shape[0]), 0.6, 0.3, 5000)
        _, faces = det.detect(small)
        if faces is not None and len(faces):
            x, y, fw, fh = max(faces, key=lambda f: f[2] * f[3])[:4]
            cx = (x + fw / 2) / scale
    x0 = int(min(max(0, cx - cw / 2), w - cw))
    return cv2.resize(img[:, x0:x0 + cw], (W, H), interpolation=cv2.INTER_AREA)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("storyboard")
    ap.add_argument("--source", required=True, help="the long video: a file on this computer or a YouTube link")
    ap.add_argument("--offset", type=float, default=1.5, help="seconds after the pick's start (speaker mid-line)")
    a = ap.parse_args()
    sp = Path(a.storyboard).resolve()
    sb = json.loads(sp.read_text())
    outdir = sp.parent / "storyboard_frames"
    outdir.mkdir(exist_ok=True)
    src, extra = stream(a.source)
    done = []
    for s in sb["shorts"]:
        if s.get("src_in") is None:
            print(f"Short {s['n']}: no src_in, skipped", file=sys.stderr)
            continue
        raw = outdir / f".raw_{s['n']}.jpg"          # in the project, not the system temp folder
        grab(src, extra, float(s["src_in"]) + a.offset, raw)
        img = cv2.imread(str(raw))
        raw.unlink(missing_ok=True)
        if img is None:
            print(f"Short {s['n']}: couldn't read a frame", file=sys.stderr)
            continue
        out = outdir / f"short_{s['n']}.jpg"
        cv2.imwrite(str(out), face_crop(img), [cv2.IMWRITE_JPEG_QUALITY, 88])
        s["thumb"] = str(out)
        done.append(s["n"])
    sp.write_text(json.dumps(sb, indent=1))
    print(json.dumps({"frames": done, "dir": str(outdir)}))


if __name__ == "__main__":
    main()
