"""leadfix — trim a small amount off the head of the clip to remove the leading frame stall.
company.com SOP: ~3-5 frame lead, so trim ~0.063s (≈2 frames at 30fps) by default.

Config:
    { "head_trim": 0.063605 }   # seconds to trim from head (also re-encode at delivery bitrate)
    { "head_pad":  0.05 }       # OR: ADD this many sec of silent lead (held first frame + silent
                                #     audio) when the cut opens RIGHT on the first word (0 lead).
                                #     trim removes lead the source HAS; pad synthesizes it when there
                                #     is none. The SOP wants ~1.5-frame lead so the platform swipe
                                #     doesn't pop the first phoneme (sf #16). ~0.05s ≈ clip-1's
                                #     natural lead — passes sf #16 AND reqc's <=50ms head gate.
                                #     Mutually exclusive with head_trim (pad wins if both >0).
"""
from __future__ import annotations

from pathlib import Path

from _util import run as ff

VERSION = "1.2.0"  # 1.2.0: the sound is copied when nothing is trimmed, and re-checked when it is: a second save raised
                   #        the peaks by up to 1 dB after the mix stage had measured them.
                   # 1.1.0: head_pad — synthesize a small silent lead when the cut has none (sf #16)


PEAK_MAX = -1.0


def keep_peaks(out_path):
    """The sound was saved again after the mix stage measured it: turn it down a touch if a peak went over the limit."""
    from mix import measure
    lufs, peak = measure(out_path)
    if peak > PEAK_MAX and lufs > -60:
        tmp = Path(out_path).with_suffix(".peak.mp4")
        for extra in (0.3, 0.8):
            ff(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(out_path), "-map", "0:v", "-map", "0:a",
                "-af", f"volume={PEAK_MAX - extra - peak:.2f}dB", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                "-movflags", "+faststart", str(tmp)])
            now = measure(tmp)
            if now[1] <= PEAK_MAX:
                break
        tmp.replace(out_path)
        lufs, peak = now
    print(f"    delivered sound: {lufs:.1f} LUFS, true peak {peak:.1f} dB" + ("" if peak <= PEAK_MAX else "  <-- CHECK THIS"), flush=True)
    return {"measured_lufs": lufs, "true_peak_db": peak}


def run(work_dir, config, inputs, inputs_meta, project, manifest, out_path):
    prior = inputs[list(inputs.keys())[-1]]
    trim = float(config.get("head_trim", 0.063605))
    pad = float(config.get("head_pad", 0.0))

    if pad > 0:
        # Synthesize a short silent lead: hold the first frame for `pad` sec (tpad clone) and delay
        # the audio by the same so the first phoneme isn't on frame 0 (prevents the swipe-pop).
        ms = int(round(pad * 1000))
        fc = (f"[0:v]tpad=start_duration={pad:.3f}:start_mode=clone[v];"
              f"[0:a]adelay={ms}|{ms}[a]")
        ff(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", prior,
            "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
            *__import__("venc").vt_args("12M"), "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-map_metadata", "-1", "-movflags", "+faststart", str(out_path)])
    elif trim <= 0:
        # No trim — re-encode the picture at delivery bitrate, keep the sound exactly as the mix stage measured it
        ff(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", prior,
            *__import__("venc").vt_args("12M"), "-pix_fmt", "yuv420p",
            "-c:a", "copy", "-map_metadata", "-1", "-movflags", "+faststart", str(out_path)])
    else:
        fc = (f"[0:v]trim=start={trim},setpts=PTS-STARTPTS[v];"
              f"[0:a]atrim=start={trim},asetpts=PTS-STARTPTS[a]")
        ff(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", prior,
            "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
            *__import__("venc").vt_args("12M"), "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-map_metadata", "-1", "-movflags", "+faststart", str(out_path)])

    return {"out": str(out_path), "meta": {"head_trim": trim, "sound": keep_peaks(out_path)}}
