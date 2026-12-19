"""sfx — Short-Form Studio v2: sound effects (whooshes, pops, hits) under the voice, after the mix stage.

Runs after `mix` (which sets the voice to -16 LUFS), so the voice level is not changed: each cue is measured and
set to `level_lufs` (default -24 LUFS, about 8 LU under the voice), delayed to its time and added; then the same
limiter as the mix stage keeps peaks safe. Picture is copied.

Config:
  { "cues": [ { "file": "/abs/00_SOURCE/sfx/s1.mp3", "t": 4.83,   # seconds in this short (cue onset)
                "gain_db": 0,                                      # optional fine-tune on top of the level
                "level": "fixed" } ],                              # optional: file is pre-levelled (graphics kit
                                                                   # sounds): apply gain_db only, don't measure
    "level_lufs": -24,
    "limiter": 0.79 }                                              # default: the ceiling the mix stage used
No cues (or every file missing) = the input is passed through unchanged.
"""
from __future__ import annotations

import re, shutil, subprocess, sys
from pathlib import Path

from _util import ffprobe_duration, resolve_path, run as ff

_SHARED = str(Path(__file__).resolve().parents[3] / "lib" / "_shared")
if _SHARED not in sys.path:
    sys.path.insert(0, _SHARED)

VERSION = "1.2.0"  # 1.2.0: the mix stage's measured ceiling, limited on true peaks


def loudness(f) -> float | None:
    """Integrated loudness (LUFS) of a cue file; None if it can't be measured (silent or too short)."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(f), "-af", "ebur128=peak=none", "-f", "null", "-"],
                       capture_output=True, text=True)
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    v = float(m[-1]) if m else None
    return v if v is not None and v > -70 else None


def run(work_dir, config, inputs, inputs_meta, project, manifest, out_path):
    prior = inputs[list(inputs.keys())[-1]]
    upstream = inputs_meta.get(list(inputs_meta.keys())[-1], {}) if inputs_meta else {}
    dur = ffprobe_duration(prior)
    level = float(config.get("level_lufs", -24))
    limiter = (config.get("limiter") or (manifest or {}).get("stages", {}).get("mix", {}).get("limiter")
               or upstream.get("limiter") or 0.79)
    used, skipped = [], []
    for c in config.get("cues", []):
        f = resolve_path(c["file"], project)
        t = float(c["t"])
        if not Path(f).exists():
            skipped.append({"file": str(c["file"]), "reason": "file missing"}); continue
        if not 0 <= t < dur:
            skipped.append({"file": str(c["file"]), "reason": f"time {t:.2f} s is outside the short"}); continue
        # clicks a fraction of a second long have no usable average loudness; kit sounds come pre-levelled
        lu = None if c.get("level") == "fixed" else loudness(f)
        gain = (level - lu if lu is not None else 0.0) + float(c.get("gain_db", 0))
        used.append({"file": str(f), "t": t, "gain_db": round(gain, 2), "measured_lufs": lu})
    meta = {**upstream, "sfx": {"cues": used, "skipped": skipped, "level_lufs": level}}
    if not used:
        shutil.copyfile(prior, out_path)
        return {"out": str(out_path), "meta": meta}

    # keep the voice's own channel layout (forcing stereo on a mono voice reads ~3 LU louder) and match cues to it
    layout = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=channel_layout,channels",
                             "-of", "csv=p=0", str(prior)], capture_output=True, text=True).stdout.split()[0].split(",")
    layout = layout[1] if len(layout) > 1 and layout[1] else ("mono" if layout[0] == "1" else "stereo")
    args = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(prior)]
    chains, labels = [], "[0:a]"
    for i, u in enumerate(used, 1):
        args += ["-i", u["file"]]
        ms = int(round(u["t"] * 1000))
        chains.append(f"[{i}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts={layout},"
                      f"volume={u['gain_db']}dB,adelay={ms}|{ms}[c{i}];")
        labels += f"[c{i}]"
    fc = (f"[0:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts={layout}[v0];" + "".join(chains)
          + labels.replace("[0:a]", "[v0]", 1)
          + f"amix=inputs={len(used) + 1}:duration=first:normalize=0,"
          f"aresample=192000,alimiter=limit={limiter}:level=disabled:attack=2:release=60,aresample=48000[a]")
    ff([*args, "-filter_complex", fc, "-map", "0:v:0", "-map", "[a]", "-c:v", "copy",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out_path)])
    return {"out": str(out_path), "meta": meta}
