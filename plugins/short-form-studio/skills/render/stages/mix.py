"""mix — add background music + audio leveling to a delivery target (loudness and true peak).

Config:
    {
      "music":        "/abs/path/to/track.mp3",   # null/"" = NO music bed (voice only)
      "target_lufs":  -14,                        # final integrated loudness of the short
      "true_peak_db": -1.5,                       # final true-peak ceiling (dBTP)
      "voice_lufs":   -16,                        # with music only: voice level before the bed goes under it
      "music_lufs":   -30,                        # music loudnorm target (under the voice)
      "fade_in":      1.0,                        # music fade-in seconds
      "fade_out":     1.5,                        # music fade-out seconds
    }
The final level is measured on the encoded file and corrected (_util.level_to_target), so the short leaves this
stage at target_lufs with peaks under true_peak_db. "limiter" (a fixed alimiter ceiling, default 0.45) is no longer
used: it held shorts near -17 LUFS, so an old manifest's value is ignored.
"""
from __future__ import annotations

from pathlib import Path

from _util import run as ff, resolve_path, level_to_target, TARGET_LUFS, TRUE_PEAK_DB

VERSION = "2.0.0"  # 2.0.0: measured two-step leveling to target_lufs / true_peak_db (replaces loudnorm + fixed limiter).
                   # 1.2.0: video stream-copied (audio-only stage). 1.1.0: music=null/"" → voice-only (no bed)


def run(work_dir, config, inputs, inputs_meta, project, manifest, out_path):
    prior = inputs[list(inputs.keys())[-1]]
    upstream_meta = inputs_meta.get(list(inputs_meta.keys())[-1], {}) if inputs_meta else {}
    target = float(config.get("target_lufs", TARGET_LUFS))
    tp = float(config.get("true_peak_db", TRUE_PEAK_DB))
    music_cfg = config.get("music")
    if not music_cfg:
        level = level_to_target(prior, out_path, target, tp, pre_filter="highpass=f=80")
        return {"out": str(out_path), "meta": {
            "music": None, "target_lufs": target, "true_peak_target_db": tp, "level": level,
            "fps": upstream_meta.get("fps"),
            "total_duration_s": float(upstream_meta.get("total_duration_s", 0) or 0),
        }}
    music = resolve_path(music_cfg, project) if not Path(music_cfg).is_absolute() else Path(music_cfg)
    voice_lufs = config.get("voice_lufs", -16)
    music_lufs = config.get("music_lufs", -30)
    fade_in = float(config.get("fade_in", 1.0))
    fade_out = float(config.get("fade_out", 1.5))

    cum = float(upstream_meta.get("total_duration_s", 0) or 0)
    afade_out_st = max(0.0, round(cum - fade_out, 2))

    # balance voice and bed first (no limiter here), then level the whole mix to the target
    fc = (f"[0:a]highpass=f=80,loudnorm=I={voice_lufs}:LRA=11:TP=-7[v];"
          f"[1:a]loudnorm=I={music_lufs}:LRA=11:TP=-9,"
          f"afade=t=in:st=0:d={fade_in},afade=t=out:st={afade_out_st}:d={fade_out}[m];"
          f"[v][m]amix=inputs=2:duration=first:normalize=0[a]")
    premix = Path(out_path).with_suffix(".premix.mkv")
    ff(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", prior, "-i", str(music),
        "-filter_complex", fc,
        "-map", "0:v", "-map", "[a]",
        "-c:v", "copy",  # Short-Form Studio speed patch: audio-only stage — copy the picture, don't re-encode
        "-c:a", "pcm_f32le", str(premix)])
    level = level_to_target(premix, out_path, target, tp)
    premix.unlink(missing_ok=True)

    return {"out": str(out_path), "meta": {
        "music": str(music), "target_lufs": target, "true_peak_target_db": tp, "level": level,
        "voice_lufs": voice_lufs, "music_lufs": music_lufs,
        "fade_in": fade_in, "fade_out": fade_out,
        "fps": upstream_meta.get("fps"),
        "total_duration_s": cum,
    }}
