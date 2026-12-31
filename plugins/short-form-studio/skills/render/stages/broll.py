"""broll — Short-Form Studio v2: cut generated B-roll (Higgsfield) over the talking clip on chosen spans.

The picture is replaced for each span (with quick fades); the speaker's sound is copied untouched (same samples).
Spans are written by scripts/broll_plan.py on the short's own timeline (after tightening), frame-aligned.

Config:
  { "clips": [ { "file": "/abs/00_SOURCE/broll/b1.mp4",   # a 9:16 (or any) clip; scaled to fill 1080x1920
                 "start": 4.588, "end": 7.591,            # seconds in this short
                 "in": 0.0,                               # where to start inside the B-roll clip (default 0)
                 "fade": 0.12 } ] }                       # cross-fade in/out (default 0.12 s)
A clip whose file is missing is skipped (reported in meta); no clips = the input is passed through unchanged.
"""
from __future__ import annotations

import shutil, subprocess, sys
from pathlib import Path

from _util import ffprobe_duration, resolve_path, run as ff

_SHARED = str(Path(__file__).resolve().parents[3] / "lib" / "_shared")
if _SHARED not in sys.path:
    sys.path.insert(0, _SHARED)

import hdr  # noqa: E402

VERSION = "1.1.1"  # 1.1.1: raw iPhone clips, tuned HDR colour. 1.1.0: HDR clips are turned into normal colour
W, H = 1080, 1920


def _rate(video):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate",
                        "-of", "csv=p=0", str(video)], capture_output=True, text=True, check=True).stdout.split()[0].strip(",")
    n, d = r.split("/")
    return r, int(n) / int(d)


def run(work_dir, config, inputs, inputs_meta, project, manifest, out_path):
    prior = inputs[list(inputs.keys())[-1]]
    upstream = inputs_meta.get(list(inputs_meta.keys())[-1], {}) if inputs_meta else {}
    rate_txt, rate = _rate(prior)
    dur = ffprobe_duration(prior)
    used, skipped = [], []
    for c in config.get("clips", []):
        f = resolve_path(c["file"], project)
        if not Path(f).exists():
            skipped.append({"file": str(c["file"]), "reason": "file missing"})
            continue
        s, e = max(0.0, float(c["start"])), min(dur, float(c["end"]))
        if e - s < 2 / rate:
            skipped.append({"file": str(c["file"]), "reason": "span too short"})
            continue
        used.append({**c, "file": str(f), "start": s, "end": e})

    meta = {**upstream, "broll": {"used": [{k: u[k] for k in ("file", "start", "end")} for u in used],
                                  "skipped": skipped}}
    if not used:
        shutil.copyfile(prior, out_path)
        return {"out": str(out_path), "meta": meta}

    args = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(prior)]
    chains, last = [], "[0:v]"
    for i, u in enumerate(used, 1):
        args += ["-i", u["file"]]
        s, e = u["start"], u["end"]
        d = e - s
        fd = min(float(u.get("fade", 0.12)), d / 3)
        chains.append(
            f"[{i}:v]trim=start={float(u.get('in', 0)):.4f}:duration={d + 1 / rate:.4f},setpts=PTS-STARTPTS,"
            + (hdr.vf(u["file"]) + "," if hdr.vf(u["file"]) else "")      # phone clips are often HDR
            + f"fps={rate_txt},scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},"
            f"setsar=1,format=yuva420p,"
            + (f"fade=t=in:st=0:d={fd:.3f}:alpha=1,fade=t=out:st={d - fd:.3f}:d={fd:.3f}:alpha=1,"
               if fd >= 1 / rate else "")      # a zero-length fade makes the clip fully transparent
            + f"setpts=PTS+{s:.4f}/TB[b{i}];"
            f"{last}[b{i}]overlay=eof_action=pass:enable='between(t,{s:.4f},{e:.4f})'[v{i}];")
        last = f"[v{i}]"
    fc = "".join(chains).rstrip(";")
    ff([*args, "-filter_complex", fc, "-map", last, "-map", "0:a:0", "-r", rate_txt, "-fps_mode", "cfr",
        *__import__("venc").vt_args("20M"), "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart",
        str(out_path)])
    return {"out": str(out_path), "meta": meta}
