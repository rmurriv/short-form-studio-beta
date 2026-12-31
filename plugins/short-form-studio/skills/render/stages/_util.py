"""Shared helpers for render stages."""
from __future__ import annotations

import json, subprocess
from pathlib import Path


def run(cmd, **kw):
    cmd = [str(c) for c in cmd]
    print("  $", " ".join(cmd[:8]) + (" ..." if len(cmd) > 8 else ""), flush=True)
    return subprocess.run(cmd, check=True, **kw)


def resolve_path(p: str | Path, project: Path) -> Path:
    """Resolve a config path. Absolute -> as-is. Relative -> under project root."""
    p = Path(p)
    return p if p.is_absolute() else (project / p)


def ffprobe_duration(p: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(p)], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def ffprobe_fps(p: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                          "-show_entries", "stream=r_frame_rate", "-of", "csv=p=0", str(p)],
                         capture_output=True, text=True, check=True)
    num, den = out.stdout.split()[0].strip(",").split("/")   # first line: ffmpeg 8 can list the track twice (stream groups)
    return float(num) / float(den)


def count_frames(p) -> int:
    """Frame count of a video file. Short-Form Studio speed patch: -count_packets reads the container
    (~0.1 s) instead of decoding every frame (-count_frames, ~5 s per 10 s of 4K). For the H.264 files
    this engine writes, one packet = one frame, so the result is identical. Falls back to a full
    decode count if the packet count is unavailable."""
    def _probe(flag, field):
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", flag,
                              "-show_entries", f"stream={field}", "-of", "csv=p=0", str(p)],
                             capture_output=True, text=True, check=True).stdout.split()
        out = out[0].strip(",") if out else ""      # iPhone Dolby Vision clips print "166,"
        return int(out) if out.isdigit() else 0
    return _probe("-count_packets", "nb_read_packets") or _probe("-count_frames", "nb_read_frames")
