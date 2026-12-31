"""editorial — Short-Form Studio: the "Editorial Light" preset as a pipeline stage (replaces mograph + captions).

The graphics page (10_WORK/motion/anim.html, built by short-form-studio/motion/editorial_light.py) draws the WHOLE
frame: it takes the upstream video (no captions on it) frame by frame, moves the speaker between the full,
split and canvas layouts, and draws the graphics and the pill captions itself. The output is the finished
picture with the upstream sound copied.

Config:
  { "html": "/abs/10_WORK/motion/anim.html" }   # no html (or "") = pass-through (a clean short, no captions)
Meta: frames rendered.
"""
from __future__ import annotations

import json, shutil, subprocess, sys
from pathlib import Path

from _util import resolve_path, run as ff

_SHARED = str(Path(__file__).resolve().parents[3] / "lib" / "_shared")
if _SHARED not in sys.path:
    sys.path.insert(0, _SHARED)

VERSION = "1.0.2"
RENDER = Path(__file__).resolve().parents[2] / "short-form-studio" / "motion" / "render_frames.py"


def run(work_dir, config, inputs, inputs_meta, project, manifest, out_path):
    prior = inputs[list(inputs.keys())[-1]]
    upstream = inputs_meta.get(list(inputs_meta.keys())[-1], {}) if inputs_meta else {}
    html = config.get("html")
    if not html:
        shutil.copyfile(prior, out_path)
        return {"out": str(out_path), "meta": {**upstream, "editorial": None}}
    html = resolve_path(html, project)
    if not Path(html).exists():
        raise FileNotFoundError(f"editorial: graphics page not found: {html}")

    seq = Path(out_path).with_suffix("").parent / (Path(out_path).stem + "_seq")
    if seq.exists():
        shutil.rmtree(seq)
    r = subprocess.run([sys.executable, str(RENDER), "frames", "--html", str(html), "--video", str(prior),
                        "--out", str(seq)], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"editorial: rendering the page failed:\n{r.stderr[-2000:]}")
    info = json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1])
    if not info.get("whole_frame"):
        raise RuntimeError("editorial: this page is a transparent overlay (template.html / cards.py) — "
                           "put it in stages.mograph, not stages.editorial")
    rate = info["fps"]
    ff(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-framerate", rate, "-i", str(seq / "f_%05d.jpg"),
        "-i", str(prior), "-map", "0:v", "-map", "1:a:0", "-vf", "scale=in_range=pc:in_color_matrix=bt601:out_range=tv:out_color_matrix=bt709:flags=lanczos+accurate_rnd+full_chroma_int+full_chroma_inp,format=yuv420p,"
        "setparams=range=tv:colorspace=bt709:color_primaries=bt709:color_trc=bt709", "-r", rate, "-fps_mode", "cfr",
        *__import__("venc").vt_args("20M"), "-color_range", "tv", "-colorspace", "bt709",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-c:a", "copy", "-shortest", "-movflags", "+faststart", str(out_path)])
    shutil.rmtree(seq, ignore_errors=True)
    shutil.rmtree(Path(html).parent / "plate_final", ignore_errors=True)
    return {"out": str(out_path), "meta": {**upstream, "editorial": {"html": str(html), "frames": info["frames"],
                                                                     "fps": rate}}}
