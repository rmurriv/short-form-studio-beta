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
    num, den = out.stdout.split()[0].split("/")   # first line: ffmpeg 8 can list the track twice (stream groups)
    return float(num) / float(den)


def count_frames(p) -> int:
    """Frame count of a video file. Short-Form Studio speed patch: -count_packets reads the container
    (~0.1 s) instead of decoding every frame (-count_frames, ~5 s per 10 s of 4K). For the H.264 files
    this engine writes, one packet = one frame, so the result is identical. Falls back to a full
    decode count if the packet count is unavailable."""
    def _probe(flag, field):
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", flag,
                              "-show_entries", f"stream={field}", "-of", "csv=p=0", str(p)],
                             capture_output=True, text=True, check=True).stdout.strip()
        return int(out) if out.isdigit() else 0
    return _probe("-count_packets", "nb_read_packets") or _probe("-count_frames", "nb_read_frames")


# ---- loudness: hit a delivery target, measured on the encoded file -------------------------------------------
TARGET_LUFS = -14.0      # final integrated loudness (short-form platforms)
TRUE_PEAK_DB = -1.5      # true-peak ceiling: leaves room under the -1 dBTP rule for the platforms' re-encode


def measure_loudness(p) -> tuple[float, float]:
    """(integrated LUFS, true peak dBTP) of a file's audio, by ffmpeg's EBU R128 meter."""
    import re
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(p), "-map", "0:a:0",
                        "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True)
    summary = r.stderr[r.stderr.rfind("Summary:"):]
    i = re.search(r"I:\s+(-?[\d.]+|-inf) LUFS", summary)
    tp = re.search(r"Peak:\s+(-?[\d.]+|-inf) dBFS", summary)
    f = lambda m: float(m.group(1)) if m and m.group(1) != "-inf" else -99.0
    return f(i), f(tp)


def level_to_target(src, out_path, target_lufs=TARGET_LUFS, true_peak_db=TRUE_PEAK_DB, pre_filter="", tries=4):
    """Write out_path = src with its audio set to target_lufs, true peaks at or under true_peak_db.

    A gain to the target, then a limiter run at 4x the sample rate (so it catches the peaks between samples that
    a plain limiter misses), then the AAC encode. The result is measured and the gain and ceiling corrected until
    it is within 0.5 LU and under the ceiling. Single-pass loudnorm followed by a fixed limiter can't do this: the
    limiter pulls the level down (a 0.45 ceiling held shorts near -17 LUFS) or the encode pushes peaks over 0 dB.
    The picture is copied. Returns the final measurement."""
    import math
    probe = src
    if pre_filter:
        probe = Path(out_path).with_suffix(".pre.wav")
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", src, "-map", "0:a:0",
             "-af", pre_filter, "-c:a", "pcm_f32le", probe])
    i0, _ = measure_loudness(probe)
    if i0 <= -70:                                     # silence: nothing to level
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", src, "-c", "copy", out_path])
        return {"lufs": i0, "true_peak_db": None, "gain_db": 0.0, "ceiling_db": None, "tries": 0}
    sr = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=sample_rate",
                         "-of", "csv=p=0", str(src)], capture_output=True, text=True).stdout.strip() or "48000"
    gain, ceiling = target_lufs - i0, true_peak_db - 0.3
    best = None
    for n in range(1, tries + 1):
        af = ((pre_filter + ",") if pre_filter else "") + (
            f"volume={gain:.2f}dB,aresample={int(sr) * 4},"
            f"alimiter=limit={10 ** (ceiling / 20):.4f}:attack=1:release=60:level=disabled,aresample={sr}")
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", src, "-map", "0:v?", "-map", "0:a:0",
             "-af", af, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out_path])
        lufs, tp = measure_loudness(out_path)
        best = {"lufs": lufs, "true_peak_db": tp, "gain_db": round(gain, 2), "ceiling_db": round(ceiling, 2), "tries": n}
        ok_level, ok_peak = abs(lufs - target_lufs) <= 0.5, tp <= true_peak_db
        if ok_level and ok_peak:
            break
        if not ok_peak:
            ceiling -= (tp - true_peak_db) + 0.2
        gain += target_lufs - lufs
    if pre_filter:
        Path(probe).unlink(missing_ok=True)
    if not (abs(best["lufs"] - target_lufs) <= 0.5 and best["true_peak_db"] <= true_peak_db):
        print(f"  ! loudness {best['lufs']:.1f} LUFS, true peak {best['true_peak_db']:.1f} dBTP "
              f"(target {target_lufs} / {true_peak_db}) after {best['tries']} tries", flush=True)
    return best
