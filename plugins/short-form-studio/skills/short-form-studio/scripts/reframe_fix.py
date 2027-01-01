#!/usr/bin/env python3
"""Short-Form Studio v2 — fix OpusClip's framing on chosen stretches of a short, from the original video.

  reframe_fix.py <clip project> --find-splits          # where OpusClip used a split screen (check every short)
  reframe_fix.py <clip project> --source <section.mp4> --spans "0-4.35:right,11.6-12.77:left" [--offset 1.031]

OpusClip's active-speaker framing can switch too early, or go to a split screen nobody needs (Checkpoint E,
Nov 18: the Monaco short split the screen while the host talked to camera, cut to the friend a second before he
spoke, and split again at the end). Its edit tools can't change framing, so this replaces those stretches with our
own vertical crop of the person who is talking (owner's rule: full screen on whoever is talking; switch when the
next person starts speaking; no split screens), tracked on their face, from the original (landscape) video.
The sound is untouched; only the picture of the given spans changes.

  --source   the original video, or just a section of it around the short (yt-dlp -g + ffmpeg -ss … -t …); it
             must be the same recording OpusClip cut from.
  --spans    "<from>-<to>:<who>" in the SHORT's seconds (00_SOURCE/clip.mp4, before the engine), comma-separated.
             who = left | right | middle (the face on that side of the original frame), or a number 0–1 (a face
             nearest that fraction of the width).
  --offset   source seconds at the short's 0 s. Found by matching the two soundtracks when not given.
The original OpusClip file is kept as 00_SOURCE/clip.opus.mp4; clip.mp4 is replaced; re-run the engine from
ingest. Look at the result: a crop can't show someone who isn't in the original frame.
"""
import argparse, json, os, shutil, subprocess, sys
os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib" / "_shared"))
import colour_tags

MODEL = Path(__file__).resolve().parents[2] / "horizontal-to-vertical" / "scripts" / "yunet.onnx"
OUT_W, OUT_H = 1080, 1920


def probe(f):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height,r_frame_rate", "-of", "json", str(f)], capture_output=True, text=True)
    s = json.loads(r.stdout)["streams"][0]
    n, d = s["r_frame_rate"].split("/")
    return int(s["width"]), int(s["height"]), int(n) / int(d)


def audio(f, dur, sr=8000):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(f), "-t", str(dur), "-ac", "1", "-ar", str(sr),
                        "-f", "f32le", "-"], capture_output=True).stdout
    return np.frombuffer(r, np.float32)


def find_offset(clip, source, sr=8000):
    """Source seconds at the clip's 0 s, by cross-correlating the soundtracks."""
    c, s = audio(clip, 20, sr), audio(source, 3600, sr)
    if not len(c) or not len(s):
        sys.exit("Couldn't read the sound of the clip or the source.")
    n = 1 << int(np.ceil(np.log2(len(s) + len(c))))
    x = np.fft.irfft(np.fft.rfft(s, n) * np.conj(np.fft.rfft(c, n)), n)[: len(s)]
    return float(np.argmax(x)) / sr


def parse_spans(text):
    out = []
    for part in text.split(","):
        rng, who = part.strip().rsplit(":", 1)
        a, b = map(float, rng.split("-"))
        if b <= a:
            sys.exit(f"Span {part!r} ends before it starts.")
        out.append((a, b, who.strip()))
    return out


def pick(faces, who, width):
    """The face (x, y, w, h) on the requested side of the frame."""
    if not len(faces):
        return None
    cx = [f[0] + f[2] / 2 for f in faces]
    if who == "left":
        k = int(np.argmin(cx))
    elif who == "right":
        k = int(np.argmax(cx))
    else:
        target = 0.5 * width if who == "middle" else float(who) * width
        k = int(np.argmin([abs(c - target) for c in cx]))
    return faces[k]


def track(frames_rgb, who, width, height):
    """Smoothed crop centre (x) per frame for the chosen face; frames without a face are filled in."""
    import cv2
    det = cv2.FaceDetectorYN.create(str(MODEL), "", (640, int(640 * height / width)), 0.6, 0.3, 5000)
    xs = []
    for rgb in frames_rgb:
        small = cv2.resize(rgb[:, :, ::-1], (640, int(640 * height / width)))
        _, f = det.detect(small)
        faces = [] if f is None else [tuple(r[:4] * width / 640) for r in f if r[2] * width / 640 > width * 0.015]
        p = pick(faces, who, width)
        xs.append((np.nan, np.nan) if p is None else (p[0] + p[2] / 2, p[1] + p[3] / 2))
    xs = np.array(xs, float)
    if np.all(np.isnan(xs[:, 0])):
        return None
    idx = np.arange(len(xs))
    good = ~np.isnan(xs[:, 0])
    k = max(1, min(9, len(xs)))                            # ~0.4 s moving average: steady, still follows
    out = []
    for c in (0, 1):
        v = np.interp(idx, idx[good], xs[good, c])
        pad = np.pad(v, (k // 2, k - 1 - k // 2), mode="edge")
        out.append(np.convolve(pad, np.ones(k) / k, mode="valid"))
    return np.stack(out, axis=1)


def render_span(source, offset, a, b, who, fps_out, out_path, zoom=1.0):
    import cv2
    W, H, fps_src = probe(source)
    ch = int(round(H / zoom)) // 2 * 2                      # zoom 1 = full height; 2 = half (people far away)
    cw = int(round(ch * OUT_W / OUT_H)) // 2 * 2
    n_out = int(round((b - a) * fps_out))
    times = [offset + a + i / fps_out for i in range(n_out)]
    t0 = times[0] - 0.05
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, t0):.4f}", "-i", str(source), "-t",
                          f"{(b - a) + 0.2:.4f}", "-vf", colour_tags.READ, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True).stdout
    src = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)
    if not len(src):
        sys.exit(f"No source frames for {a}-{b} s: is --offset right, and does --source cover it?")
    pick_i = [min(len(src) - 1, max(0, int(round((t - max(0, t0)) * fps_src)))) for t in times]
    frames = [src[i] for i in pick_i]
    cx = track(frames, who, W, H)
    if cx is None:
        sys.exit(f"No face found for '{who}' between {a} and {b} s.")
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s",
                            f"{OUT_W}x{OUT_H}", "-r", f"{fps_out}", "-i", "-", "-c:v", "libx264", "-preset",
                            "veryfast", "-crf", "14", *colour_tags.write_args(source), "-pix_fmt", "yuv420p", str(out_path)], stdin=subprocess.PIPE)
    for fr, (x, y) in zip(frames, cx):
        x0 = int(np.clip(round(x - cw / 2), 0, W - cw))
        y0 = int(np.clip(round(y - ch * 0.38), 0, H - ch))   # eyes a little above the middle, like a portrait
        enc.stdin.write(cv2.resize(fr[y0:y0 + ch, x0:x0 + cw], (OUT_W, OUT_H),
                                   interpolation=cv2.INTER_LANCZOS4).tobytes())
    enc.stdin.close(); enc.wait()
    return {"from": a, "to": b, "who": who, "zoom": zoom, "frames": len(frames),
            "crop_x_range": [int(cx[:, 0].min() - cw / 2), int(cx[:, 0].max() - cw / 2)]}


def find_splits(video):
    """[(from, to)] stretches where OpusClip stacked two shots (a split screen): the strongest horizontal edge sits
    exactly on the middle row (OpusClip's 960 px seam) and is far above the picture's normal row-to-row change; a
    horizon or a dark stage near the middle doesn't count. Checks EVERY frame: OpusClip also flashes a split for a
    few frames (owner, Nov 18: "makes the clip look like it was edited with AI or like a bad editor"). Also flags
    a collage that is in the original video: look at each stretch before fixing it."""
    _, _, fps = probe(video)
    size = 270 * 480
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(video), "-vf", "scale=270:480", "-f", "rawvideo",
                          "-pix_fmt", "gray", "-"], stdout=subprocess.PIPE)
    split = []
    while True:
        b = p.stdout.read(size)
        if len(b) < size:
            break
        fr = np.frombuffer(b, np.uint8).reshape(480, 270).astype(np.int16)
        d = np.abs(np.diff(fr[228:252], axis=0)).mean(axis=1)
        k = int(np.argmax(d))
        split.append(228 + k == 239 and d[k] > 4 * np.median(d) + 3)
    p.wait()
    out, start = [], None
    for i, sp in enumerate(split + [False]):
        if sp and start is None:
            start = i
        elif not sp and start is not None:
            out.append((round(start / fps, 3), round(i / fps, 3)))
            start = None
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    ap.add_argument("--source", type=Path)
    ap.add_argument("--spans")
    ap.add_argument("--find-splits", action="store_true", help="only list the split-screen stretches in the clip")
    ap.add_argument("--offset", type=float)
    ap.add_argument("--zoom", type=float, default=1.0, help="1 = full height of the original; 1.5-2 for people "
                    "standing far away in a wide shot (softer picture: it's enlarged more)")
    a = ap.parse_args()
    proj = a.project.resolve()
    clip = proj / "00_SOURCE" / "clip.mp4"
    if a.find_splits:
        print(json.dumps({"split_screens": find_splits(clip)}))
        return
    if not (a.source and a.spans):
        sys.exit("Give --source and --spans (or --find-splits).")
    orig = proj / "00_SOURCE" / "clip.opus.mp4"
    if not orig.exists():
        shutil.copyfile(clip, orig)                         # always start from OpusClip's own file
    _, _, fps = probe(orig)
    offset = a.offset if a.offset is not None else find_offset(orig, a.source)
    spans = parse_spans(a.spans)
    work = proj / "10_WORK" / "reframe_fix"
    work.mkdir(parents=True, exist_ok=True)
    done, inputs, chain, last = [], ["-i", str(orig)], [], "[0:v]"
    for k, (s, e, who) in enumerate(spans, 1):
        part = work / f"span{k}.mp4"
        done.append(render_span(a.source, offset, s, e, who, fps, part, a.zoom))
        inputs += ["-i", str(part)]
        tag = f"[v{k}]"
        chain.append(f"[{k}:v]setpts=PTS-STARTPTS+{s}/TB[p{k}];{last}[p{k}]overlay=0:0:eof_action=pass:"
                     f"enable='between(t,{s},{e - 0.5 / fps:.4f})'{tag}")
        last = tag
    tmp = work / "clip.fixed.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(chain), "-map", last,
                    "-map", "0:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p",
                    "-c:a", "copy", "-movflags", "+faststart", str(tmp)], check=True)
    shutil.move(str(tmp), clip)
    meta_p = proj / "00_SOURCE" / "clip.json"
    meta = json.loads(meta_p.read_text())
    meta["reframe_fix"] = {"source": str(a.source.resolve()), "offset": round(offset, 4), "spans": done,
                           "original": str(orig)}
    meta_p.write_text(json.dumps(meta, indent=1))
    print(json.dumps({"offset": round(offset, 4), "spans": done, "clip": str(clip),
                      "next": "engine.py <project> --from ingest (all stages rebuild on the new picture)"}, indent=1))


if __name__ == "__main__":
    sys.exit(main())
