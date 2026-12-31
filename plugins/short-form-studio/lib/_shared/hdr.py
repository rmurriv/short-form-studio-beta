"""HDR footage (the iPhone default: HLG / Dolby Vision 8.4; also HDR10 "PQ") -> normal Rec.709 colour.

A short is delivered as normal video. HDR brightness values read as if they were normal video look grey and dull, so
every step that reads the user's own footage puts `vf(file)` first in its filter chain. It returns "" for normal and log
footage (nothing changes there) and otherwise a chain ending in 8-bit, correctly labelled Rec.709.
It uses our own tables (assets/luts/technical, make_technical_luts.py) and only filters every ffmpeg build has.
"""
from __future__ import annotations

import subprocess
from functools import lru_cache
from pathlib import Path

import luts

TABLES = {"arib-std-b67": "hlg_to_rec709.cube", "smpte2084": "pq_to_rec709.cube"}


@lru_cache(maxsize=None)
def kind(path: str) -> str:
    """"arib-std-b67" (HLG), "smpte2084" (PQ), or "" for footage that isn't HDR."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=color_transfer",
                        "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout.split()
    t = r[0].strip(",") if r else ""       # first line: ffmpeg 8 can list the track twice
    return t if t in TABLES else ""


def vf(path) -> str:
    k = kind(str(path))
    if not k:
        return ""
    table = luts._q(luts.LUT_DIR / "technical" / TABLES[k])
    return (f"scale=in_color_matrix=bt2020:out_range=pc,format=gbrp10le,lut3d=file={table},"
            "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,"
            "setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709")
