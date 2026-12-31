"""mix — background music (optional) and the short's final loudness.

Config:
    {
      "music":     "/abs/path/to/track.mp3",   # null/"" = NO music bed (voice only)
      "voice_lufs": -16,                       # how loud the finished short is (LUFS)
      "lift": [[0.0, 2.4, 12.5]],              # optional: [from, to, dB] a quieter second voice brought up to the
                                               #   speaker's level (scripts/footage_check.py levels --apply)
      "music_lufs": -30,                       # music loudnorm target (under voice)
      "fade_in":    1.0,                       # music fade-in seconds
      "fade_out":   1.5,                       # music fade-out seconds
      "limiter":    0.45                       # optional: a fixed ceiling, no measuring (older projects have it)
    }
Without "limiter" the stage measures what it made and adjusts until the loudness is within TOLERANCE of voice_lufs
with true peaks under PEAK_MAX. A fixed ceiling of 0.45 held every short near -17 LUFS whatever was asked for
(cloud test, Dec 19).
"""
from __future__ import annotations

import re, subprocess
from pathlib import Path

from _util import run as ff, resolve_path

VERSION = "1.4.1"  # 1.4.1: lift, and no timing jump after loudnorm. 1.3.0: measured loudness. 1.2.0: video stream-copied. 1.1.0: music=null/"" → voice-only (no bed)
TOLERANCE, PEAK_MAX, CEILING, TRIES = 0.3, -1.2, 0.79, 6      # LU, dBTP, limiter ceiling (-2 dB), renders at most
LIMIT = "aresample=192000,alimiter=limit={c}:level=disabled:attack=2:release=60,aresample=48000"  # 192k: true peaks


# Some ffmpeg versions (6.1, the one on cloud machines) let loudnorm's timestamps jump: the file then holds a gap and the
# sound after it plays late. Counting the samples instead keeps it continuous.
STEADY = "asetpts=N/SR/TB"


def measure(f) -> tuple[float, float]:
    """(integrated loudness in LUFS, true peak in dB) of a file."""
    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(f), "-map", "0:a:0", "-af", "ebur128=peak=true",
                          "-f", "null", "-"], capture_output=True, text=True).stderr.split("Summary:")[-1]
    i, p = re.search(r"I:\s+(-?[\d.]+) LUFS", err), re.search(r"Peak:\s+(-?[\d.]+|-?inf) dBFS", err)
    return (float(i.group(1)) if i else -70.0), (float(p.group(1)) if p else -70.0)


def lifted(spans):
    """Filter text raising each [from, to, dB] span, with 60 ms ramps so the change isn't heard. "" for none."""
    return "".join(f"volume='pow(10,{float(g) / 20:.4f}*clip((t-{float(a):.3f})/0.06,0,1)*clip(({float(b):.3f}-t)/0.06,0,1))'"
                   ":eval=frame," for a, b, g in spans or [])


def run(work_dir, config, inputs, inputs_meta, project, manifest, out_path):
    prior = inputs[list(inputs.keys())[-1]]
    upstream_meta = inputs_meta.get(list(inputs_meta.keys())[-1], {}) if inputs_meta else {}
    cum = float(upstream_meta.get("total_duration_s", 0) or 0)
    voice_lufs = float(config.get("voice_lufs", -16))
    fixed = config.get("limiter")
    music_cfg = config.get("music")
    meta = {"music": None, "voice_lufs": voice_lufs, "fps": upstream_meta.get("fps"), "total_duration_s": cum}

    sources, lift = ["-i", str(prior)], lifted(config.get("lift"))
    if music_cfg:
        music = resolve_path(music_cfg, project) if not Path(music_cfg).is_absolute() else Path(music_cfg)
        music_lufs = config.get("music_lufs", -30)
        fade_in, fade_out = float(config.get("fade_in", 1.0)), float(config.get("fade_out", 1.5))
        out_at = max(0.0, round(cum - fade_out, 2))
        sources += ["-i", str(music)]
        pre = (f"[0:a]{lift}highpass=f=80,loudnorm=I={voice_lufs}:LRA=11:TP={-7 if fixed else -1.5},{STEADY}[v];"
               f"[1:a]loudnorm=I={music_lufs}:LRA=11:TP=-9,{STEADY},"
               f"afade=t=in:st=0:d={fade_in},afade=t=out:st={out_at}:d={fade_out}[m];"
               f"[v][m]amix=inputs=2:duration=first:normalize=0")
        meta.update(music=str(music), music_lufs=music_lufs, fade_in=fade_in, fade_out=fade_out)
    else:
        pre = f"[0:a]{lift}highpass=f=80,loudnorm=I={voice_lufs}:LRA=11:TP=-1.5,{STEADY}"

    def render(tail):
        ff(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *sources,
            "-filter_complex", f"{pre},{tail}[a]", "-map", "0:v", "-map", "[a]",
            "-c:v", "copy",  # Short-Form Studio speed patch: audio-only stage — copy the picture, don't re-encode
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out_path)])

    if fixed:
        render(f"alimiter=limit={fixed}:level=disabled")
        return {"out": str(out_path), "meta": {**meta, "limiter": fixed}}

    gain, ceiling, best = 0.0, CEILING, None
    for n in range(TRIES):
        render(f"volume={gain:.2f}dB," + LIMIT.format(c=round(ceiling, 3)))
        lufs, peak = measure(out_path)
        if lufs < -60:          # silent: nothing to level
            break
        off = voice_lufs - lufs
        score = (max(0.0, peak - PEAK_MAX) * 10 + abs(off), gain, ceiling)
        best = min(best, score) if best else score
        if abs(off) <= TOLERANCE and peak <= PEAK_MAX:
            break
        if n == TRIES - 2:      # last render: the best of what was tried
            _, gain, ceiling = best
            continue
        gain = max(-20.0, min(20.0, gain + off * (1.0 if off < 0 else 1.2)))
        if peak > PEAK_MAX:
            ceiling *= 10 ** ((PEAK_MAX - 0.3 - peak) / 20)
    ok = lufs < -60 or (abs(voice_lufs - lufs) <= 1.0 and peak <= -1.0)
    print(f"    sound: {lufs:.1f} LUFS (wanted {voice_lufs:g}), true peak {peak:.1f} dB" + ("" if ok else "  <-- CHECK THIS"),
          flush=True)
    return {"out": str(out_path), "meta": {**meta, "limiter": round(ceiling, 3), "gain_db": round(gain, 2),
                                           "measured_lufs": lufs, "true_peak_db": peak}}
