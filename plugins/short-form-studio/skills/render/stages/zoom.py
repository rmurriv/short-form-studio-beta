"""zoom — Short-Form Studio: the gentle camera moves that keep a talking head from feeling static.

Runs after the grade and before graphics and captions, so only the picture moves; text and cards stay put.
  push   on each key phrase the picture eases in (easy ease, 1.0-1.5 s) and holds until the next cut, which resets
         it: a move never runs across a cut. With no cut soon after, it eases back out.
  step   on a jump cut the framing alternates by a small step (1.00 / 1.07), so the cut reads as a choice. Pieces
         under `min_piece` s keep the framing they were cut into.
  open   when nothing else moves in the first 2 s, a slow push starts on frame 1.
The picture grows from chin height, so the face rises away from the captions. Sub-pixel, no jitter; sound copied.

Config (written by scripts/zoom_plan.py; "enabled" missing or false = the picture passes through untouched):
  { "enabled": true, "phrases": [2.61, 8.4],      # seconds in this short: when each key phrase is spoken
    "push": 0.08, "step": 1.07, "max_scale": 1.13, "move_s": 1.2, "open": true,
    "anchor": [0.5, 0.44], "min_piece": 1.2 }
Meta: moves:[{kind, start, end, from, to}].
"""
from __future__ import annotations

import shutil, subprocess, sys
from pathlib import Path

from _util import count_frames

_SHARED = str(Path(__file__).resolve().parents[3] / "lib" / "_shared")
if _SHARED not in sys.path:
    sys.path.insert(0, _SHARED)

VERSION = "1.0.1"  # 1.0.1: labelled video keeps its exact colours
LEAD = 0.3              # a push starts this long before its phrase, so it is moving as the words land
HOLD = 2.2              # no cut within this long after a push has landed -> ease back out
MIN_MOVE = 0.6          # less room than this before the cut: no push


def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def plan(pieces, phrases, cfg):
    """[{kind, start, end, from, to}] in time order; scale is constant between moves. pieces: [(t0, t1)]."""
    push, step = float(cfg.get("push", .08)), float(cfg.get("step", 1.07))
    top, move = float(cfg.get("max_scale", 1.13)), float(cfg.get("move_s", 1.2))
    shortest = float(cfg.get("min_piece", 1.2))
    todo, moves, level = sorted(float(p) for p in phrases), [], 1.0
    for k, (a, b) in enumerate(pieces):
        if k and b - a >= shortest:
            new = 1.0 if level > 1.035 else step
            moves.append({"kind": "step", "start": a, "end": a, "from": level, "to": new})
            level = new
        here = [p for p in todo if a <= p < b]
        if k == 0 and cfg.get("open", True) and not any(p - LEAD < 2.0 for p in here) and \
                not (len(pieces) > 1 and b < 2.0 and pieces[1][1] - pieces[1][0] >= shortest):
            here = [a] + here
        free = a
        for p in here:
            s = max(a, free, p - LEAD)
            e = min(b, s + move)
            to = min(top, level + push)
            if e - s < MIN_MOVE or to - level < .02:
                continue
            moves.append({"kind": "push", "start": s, "end": e, "from": level, "to": to})
            free = e
            if b - e > HOLD + move:
                moves.append({"kind": "out", "start": e + HOLD, "end": e + HOLD + move, "from": to, "to": level})
                free = e + HOLD + move
            else:
                level = to
    return [{**m, **{k: round(m[k], 4) for k in ("start", "end", "from", "to")}} for m in moves]


def scale_at(moves, t):
    s = 1.0
    for m in moves:
        if t < m["start"] - 1e-6:
            break
        s = m["to"] if t >= m["end"] else m["from"] + (m["to"] - m["from"]) * \
            ease((t - m["start"]) / (m["end"] - m["start"]))
    return s


def _probe(video):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height,r_frame_rate,color_range,color_space,color_transfer,color_primaries",
                        "-of", "default=nw=1", str(video)], capture_output=True, text=True, check=True).stdout
    return dict(l.split("=", 1) for l in r.splitlines() if "=" in l)


def run(work_dir, config, inputs, inputs_meta, project, manifest, out_path):
    prior = inputs[list(inputs.keys())[-1]]
    upstream = inputs_meta.get(list(inputs_meta.keys())[-1], {}) if inputs_meta else {}
    if not config.get("enabled"):
        shutil.copyfile(prior, out_path)
        return {"out": str(out_path), "meta": {**upstream, "zoom": None}}
    import cv2
    import numpy as np
    from venc import vt_args

    info = _probe(prior)
    W, H, rate = int(info["width"]), int(info["height"]), info["r_frame_rate"]
    fps = int(rate.split("/")[0]) / int(rate.split("/")[1])
    frames = count_frames(prior)
    cut = (inputs_meta or {}).get("cut") or (inputs_meta or {}).get("ingest") or {}
    pieces = [(s["in_frame"] / fps, min(frames, s["out_frame"]) / fps) for s in cut.get("segments") or []
              if s["in_frame"] < frames] or [(0.0, frames / fps)]
    pieces[-1] = (pieces[-1][0], max(pieces[-1][1], frames / fps))
    moves = plan(pieces, config.get("phrases") or [], config)
    ax, ay = config.get("anchor") or (0.5, 0.44)

    # Work on the video's own Y, U and V planes: no colour conversion, so the grade stays exactly as it is.
    size, cw, ch = W * H * 3 // 2, W // 2, H // 2
    tags = [x for k, f in (("color_range", "-color_range"), ("color_space", "-colorspace"),
                           ("color_transfer", "-color_trc"), ("color_primaries", "-color_primaries"))
            if info.get(k) not in (None, "", "unknown") for x in (f, info[k])]
    # The raw frames carry no label, so say what they are on the way in too: otherwise ffmpeg "converts" them to it.
    label = [f"{name}={info[k]}" for k, name in (("color_range", "range"), ("color_space", "colorspace"),
             ("color_transfer", "color_trc"), ("color_primaries", "color_primaries"))
             if info.get(k) not in (None, "", "unknown")]
    if label:
        tags = ["-vf", "setparams=" + ":".join(label), *tags]
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(prior), "-map", "0:v:0", "-f", "rawvideo",
                            "-pix_fmt", "yuv420p", "-"], stdout=subprocess.PIPE)
    enc = subprocess.Popen(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "yuv420p",
                            "-s", f"{W}x{H}", "-r", rate, "-i", "-", "-i", str(prior), "-map", "0:v", "-map", "1:a:0?",
                            *vt_args("20M"), "-pix_fmt", "yuv420p", *tags, "-c:a", "copy", "-movflags", "+faststart",
                            str(out_path)], stdin=subprocess.PIPE)

    def warp(plane, s):
        h, w = plane.shape
        # the anchor point stays still; pixel centres, so luma and chroma move together
        m = np.float32([[s, 0, (1 - s) * (ax * w - .5)], [0, s, (1 - s) * (ay * h - .5)]])
        return cv2.warpAffine(plane, m, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    n = 0
    while True:
        raw = dec.stdout.read(size)
        if len(raw) < size:
            break
        s = scale_at(moves, n / fps)
        if s > 1.0005:
            buf = np.frombuffer(raw, np.uint8)
            y = buf[:W * H].reshape(H, W)
            u = buf[W * H:W * H + cw * ch].reshape(ch, cw)
            v = buf[W * H + cw * ch:].reshape(ch, cw)
            raw = b"".join(warp(p, s).tobytes() for p in (y, u, v))
        enc.stdin.write(raw)
        n += 1
    enc.stdin.close()
    if enc.wait() or dec.wait() or not n:
        raise RuntimeError("zoom: the render failed")
    return {"out": str(out_path), "meta": {**upstream, "zoom": {"moves": moves, "frames": n}}}
