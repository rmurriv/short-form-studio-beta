"""mograph — Short-Form Studio v2: the local motion graphics (Part 2) as a pipeline stage, before captions.

The approved graphics page (10_WORK/motion/anim.html, built from motion/template.html; keyframes on the short's
own word times from 10_WORK/words_cut.json) is rendered frame by frame with transparency and laid over the
video. Captions come after this stage, so they always sit on top of the graphics. The sound is copied.

Config:
  { "html": "/abs/10_WORK/motion/anim.html",   # no html (or "") = pass-through
    "overlay": "/abs/10_WORK/remotion/overlay.mov",  # optional: a transparent movie (motion/remotion.py), on top of the page
    "alpha": true }                            # also keep a transparent graphics-only ProRes 4444 MOV next to the
                                               #   html (for Resolve / Premiere), default true
Meta: frames rendered, alpha MOV path.
"""
from __future__ import annotations

import json, shutil, subprocess, sys
from pathlib import Path

from _util import resolve_path, run as ff

_SHARED = str(Path(__file__).resolve().parents[3] / "lib" / "_shared")
if _SHARED not in sys.path:
    sys.path.insert(0, _SHARED)

VERSION = "1.1.0"
RENDER = Path(__file__).resolve().parents[2] / "short-form-studio" / "motion" / "render_frames.py"


def run(work_dir, config, inputs, inputs_meta, project, manifest, out_path):
    """The page first, then the overlay movie on top of it."""
    over = config.get("overlay")
    if not over:
        return page(config, inputs, inputs_meta, project, out_path)
    over = resolve_path(over, project)
    if not Path(over).exists():
        raise FileNotFoundError(f"mograph: overlay not found: {over}")
    base = Path(out_path).with_name(Path(out_path).stem + "_page.mp4")
    res = page(config, inputs, inputs_meta, project, base)
    ff(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(base), "-i", str(over), "-filter_complex",
        "[1:v][0:v]scale2ref[o][b];[b][o]overlay=0:0:eof_action=pass:format=auto,format=yuv420p[v]",
        "-map", "[v]", "-map", "0:a:0", *__import__("venc").vt_args("20M"), "-c:a", "copy", "-movflags", "+faststart", str(out_path)])
    base.unlink()
    alpha = Path(project) / "10_WORK" / "motion" / "MOGRAPH_alpha.mov"      # what check-graphics and the editor's handover read
    alpha.parent.mkdir(parents=True, exist_ok=True)
    m = res["meta"].get("mograph")
    if m and m.get("alpha_mov"):
        tmp = alpha.with_name("_both.mov")
        ff(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", m["alpha_mov"], "-i", str(over), "-filter_complex",
            "[0:v][1:v]overlay=0:0:eof_action=pass:format=yuv444p10[v]", "-map", "[v]", "-c:v", "prores_ks", "-profile:v", "4",
            "-pix_fmt", "yuva444p10le", "-vendor", "apl0", str(tmp)])
        tmp.replace(alpha)
    else:
        shutil.copyfile(over, alpha)
    return {"out": str(out_path), "meta": {**res["meta"], "mograph": {**(m or {}), "overlay": str(over), "alpha_mov": str(alpha)}}}


def page(config, inputs, inputs_meta, project, out_path):
    prior = inputs[list(inputs.keys())[-1]]
    upstream = inputs_meta.get(list(inputs_meta.keys())[-1], {}) if inputs_meta else {}
    html = config.get("html")
    if not html:
        shutil.copyfile(prior, out_path)
        return {"out": str(out_path), "meta": {**upstream, "mograph": None}}
    html = resolve_path(html, project)
    if not Path(html).exists():
        raise FileNotFoundError(f"mograph: graphics page not found: {html}")

    seq = Path(out_path).with_suffix("").parent / (Path(out_path).stem + "_seq")
    if seq.exists():
        shutil.rmtree(seq)
    r = subprocess.run([sys.executable, str(RENDER), "frames", "--html", str(html), "--video", str(prior),
                        "--out", str(seq)], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"mograph: rendering the graphics failed:\n{r.stderr[-2000:]}")
    info = json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1])
    rate = info["fps"]

    ff(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(prior), "-framerate", rate,
        "-i", str(seq / "f_%05d.png"), "-filter_complex",
        "[0:v][1:v]overlay=0:0:eof_action=pass:format=auto,format=yuv420p[v]",
        "-map", "[v]", "-map", "0:a:0", "-r", rate, "-fps_mode", "cfr", *__import__("venc").vt_args("20M"),
        "-c:a", "copy", "-movflags", "+faststart", str(out_path)])

    alpha = None
    if config.get("alpha", True):
        alpha = Path(html).parent / "MOGRAPH_alpha.mov"
        ff(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-framerate", rate, "-i", str(seq / "f_%05d.png"),
            "-c:v", "prores_ks", "-profile:v", "4", "-pix_fmt", "yuva444p10le", "-vendor", "apl0", str(alpha)])
    shutil.rmtree(seq, ignore_errors=True)
    return {"out": str(out_path), "meta": {**upstream, "mograph": {
        "html": str(html), "frames": info["frames"], "fps": rate, "alpha_mov": str(alpha) if alpha else None}}}
