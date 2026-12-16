"""Video-encoder args with a portable fallback (Short-Form Studio patch).

On a Mac with VideoToolbox this returns exactly what the original engine hard-coded
(h264_videotoolbox at the given bitrate), so Mac output is unchanged. Anywhere else
(Linux, Windows, or an ffmpeg build without VideoToolbox) it falls back to libx264.
Force software encoding with VIBE_ENCODER=x264.
"""
import os, shutil, subprocess
from functools import lru_cache


@lru_cache(maxsize=1)
def _has_vt() -> bool:
    if os.environ.get("VIBE_ENCODER", "").lower() == "x264":
        return False
    ff = shutil.which("ffmpeg") or "ffmpeg"
    try:
        out = subprocess.run([ff, "-hide_banner", "-encoders"], capture_output=True,
                             text=True, timeout=15).stdout
        return "h264_videotoolbox" in out
    except Exception:
        return False


def vt_args(bitrate: str) -> list:
    if _has_vt():
        return ["-c:v", "h264_videotoolbox", "-b:v", bitrate, "-tag:v", "avc1"]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-tag:v", "avc1"]
