"""grade — colour grade. Default = the light house grade.

Config:
    { "filter": "eq=contrast=1.06:..." }      # house grade (default) / "null" = no grade (pass-through)
    Short-Form Studio LUT library (assets/luts, see lib/_shared/luts.py):
    { "profile": "rec709" | "applelog" | "slog3",   # how the footage was shot (default rec709)
      "lut": "<catalog id or /abs/path/own.cube>",   # optional look
      "strength": 0.0-1.0 }                          # look strength (default 1.0)
    { "lift": 0.0-1.0 }                        # brighter midtones for a dark clip, on top of any of the above
                                              # (footage_check.py picture says how much)
    When "lut" is set, or the footage is log, the LUT chain replaces the house grade.
"""
from __future__ import annotations

from _util import run as ff

VERSION = "1.3.0"  # 1.3.0: "lift" brightens a dark clip. 1.2.0: LUT library (profile/lut/strength). 1.1.0: filter "null"/"" passes through

import os as _os, sys as _sys
_SH = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "..", "..", "lib", "_shared")
if _os.path.abspath(_SH) not in _sys.path:
    _sys.path.insert(0, _os.path.abspath(_SH))

DEFAULT_GRADE = "eq=contrast=1.06:saturation=1.08:gamma=0.98,colorbalance=rm=0.015:gm=-0.022:bm=-0.035"


def run(work_dir, config, inputs, inputs_meta, project, manifest, out_path):
    prior = inputs[list(inputs.keys())[-1]]  # last upstream output
    filt = config.get("filter", DEFAULT_GRADE)
    if config.get("lut") or str(config.get("profile") or "rec709").strip().lower() not in ("rec709", "709", "rec.709", "standard", "normal"):
        import luts
        filt = luts.filter_chain(config.get("profile"), config.get("lut"), config.get("strength", 1.0)) or "null"
    if config.get("lift"):
        import luts
        plain = str(filt).strip().lower() in ("", "null", "none", "copy")
        filt = ",".join(x for x in ("" if plain else filt, luts.lift_filter(config["lift"])) if x) or "null"
    if str(filt).strip().lower() in ("", "null", "none", "copy"):
        # Short-Form Studio speed patch: "no grade" used to run a full re-encode through the null
        # filter (same picture, one more generation of compression). Pass the file through instead.
        import shutil
        shutil.copyfile(prior, out_path)
        filt = "null"
    else:
      ff(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", prior,
          "-vf", filt,
          *__import__("venc").vt_args("20M"), "-pix_fmt", "yuv420p",
          "-c:a", "copy", "-movflags", "+faststart", str(out_path)])

    upstream_meta = inputs_meta.get(list(inputs_meta.keys())[-1], {}) if inputs_meta else {}
    return {"out": str(out_path), "meta": {
        "filter": filt,
        "profile": config.get("profile", "rec709"), "lut": config.get("lut"), "strength": config.get("strength", 1.0), "lift": config.get("lift", 0),
        "fps": upstream_meta.get("fps"),
        "total_duration_s": upstream_meta.get("total_duration_s"),
        "segments": upstream_meta.get("segments"),
    }}
