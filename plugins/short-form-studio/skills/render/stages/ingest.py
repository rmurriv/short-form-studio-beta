"""ingest — Short-Form Studio v2 cloud route: start the engine from a clip OpusClip already cut and reframed.

Replaces cut + reframe in pipelines/opus.json. The OpusClip export (00_SOURCE/clip.mp4, 1080x1920, written by
scripts/fetch_clip.py) is handed on as if it were the cut stage's output, with cut-style meta so
remap_words.py / captions / leadfix work unchanged.

Config:
  { "clip": "00_SOURCE/clip.mp4",          # the verified OpusClip export
    "clip_meta": "00_SOURCE/clip.json",    # src_in / src_out of the range sent to OpusClip
    "keep_to": 33.64,                      # optional, preferred: end the clip exactly here (seconds). Set by
                                           #   scripts/end_point.py from the short's own word timings — the quietest
                                           #   point between the last kept word and the next one.
    "end_after": 41.9,                     # optional fallback: clip-time START of the last word Claude wants kept.
                                           #   OpusClip ranges are requested ~0.5 s long (its word timings bunch
                                           #   up at sentence ends — spike T1 lost "months"); ingest then ends the
                                           #   clip at the first real pause after this point, measured on the audio.
    "segments": [[0.0, 4.21], [4.36, 9.0]] }  # optional, wins over the two above: the pieces to keep (clip
                                           #   seconds, frame-aligned), written by scripts/tighten.py. Joined in
                                           #   one encode with 8/12 ms audio fades (cuts sit inside pauses).
Meta out: { fps, segments:[{in_frame, out_frame, duration_s, src_in, src_out}], end_trim: {...} }
"""
from __future__ import annotations

import json, shutil, subprocess, sys
from pathlib import Path

import numpy as np

from _util import ffprobe_duration, ffprobe_fps, resolve_path, run as ff

_SHARED = str(Path(__file__).resolve().parents[3] / "lib" / "_shared")
if _SHARED not in sys.path:
    sys.path.insert(0, _SHARED)

VERSION = "1.3.0"  # 1.3.0: black frames at the end of the clip are left out. 1.2.1: joins cut picture and sound on the same frame numbers (no drift). 1.2.0: segments (snappy pacing, from scripts/tighten.py). 1.1.0: keep_to (exact end from the short's own word timings)


def _mono(src, t_lo, dur, sr=16000):
    p = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0.0, t_lo):.3f}", "-i", str(src), "-t", f"{dur:.3f}",
                        "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"], capture_output=True, check=True)
    return np.frombuffer(p.stdout, dtype=np.float32)


def first_pause(src, t_from, t_to, min_gap=0.08, sr=16000, win=0.01):
    """Start time of the first stretch >= min_gap seconds that is clearly quieter than the speech around it
    (25 dB under the loudest 10 ms in the window, and under -38 dBFS). None if the window has no such pause."""
    y = _mono(src, t_from, max(0.05, t_to - t_from), sr)
    n = int(win * sr)
    if len(y) < n * 3:
        return None
    rms = np.array([np.sqrt(np.mean(y[k:k + n] ** 2)) for k in range(0, len(y) - n, n)])
    db = 20 * np.log10(rms + 1e-9)
    quiet = db < min(db.max() - 25, -38)
    need = max(1, int(round(min_gap / win)))
    run_len = 0
    for i, q in enumerate(quiet):
        run_len = run_len + 1 if q else 0
        if run_len >= need:
            return t_from + (i - need + 1) * win
    return None


def black_tail(clip, dur):
    """Seconds of black at the very end of the clip (some exports finish on a black frame)."""
    import importlib.util
    f = Path(__file__).resolve().parents[2] / "short-form-studio" / "scripts" / "footage_check.py"
    sp = importlib.util.spec_from_file_location("sfs_footage", f)
    F = importlib.util.module_from_spec(sp); sp.loader.exec_module(F)
    return F.black_ends(clip, dur)[1]


def _rate(clip):
    """The clip's exact frame rate as (text, float), e.g. ("24000/1001", 23.976023...)."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate",
                        "-of", "csv=p=0", str(clip)], capture_output=True, text=True, check=True).stdout.split()[0].strip(",")
    num, den = r.split("/")
    return r, int(num) / int(den)


def _join(clip, segs, fps, meta, out_path):
    """Cut the kept pieces (clip seconds, frame-aligned by tighten.py) and join them in one encode. Each piece
    gets an 8 ms fade in and 12 ms fade out — the cuts sit inside pauses, so this only removes clicks.

    Picture and sound are cut on the SAME frame numbers: trimming the picture by time could take one extra frame
    per piece, and the join then padded the sound to match, so the voice drifted later after every cut (Nov 17:
    +0.21 s over 18 pieces, captions up to 0.2 s early by the end)."""
    import venc
    rate_txt, rate = _rate(clip)
    frames = [(int(round(a * rate)), int(round(b * rate))) for a, b in segs]
    frames = [(f0, f1) for f0, f1 in frames if f1 > f0]
    parts, labels = [], ""
    for i, (f0, f1) in enumerate(frames):
        t0, t1 = f0 / rate, f1 / rate
        d = t1 - t0
        parts.append(f"[0:v:0]trim=start_frame={f0}:end_frame={f1},setpts=PTS-STARTPTS[v{i}];"
                     f"[0:a:0]atrim=start={t0:.6f}:end={t1:.6f},asetpts=PTS-STARTPTS,"
                     f"afade=t=in:d=0.008,afade=t=out:st={max(0.0, d - 0.012):.6f}:d=0.012[a{i}];")
        labels += f"[v{i}][a{i}]"
    fc = "".join(parts) + f"{labels}concat=n={len(frames)}:v=1:a=1[v][a]"
    ff(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(clip), "-filter_complex", fc,
        "-map", "[v]", "-map", "[a]", "-r", rate_txt, "-fps_mode", "cfr", *venc.vt_args("20M"),
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out_path)])
    src_in = float(meta["src_in"])
    out_segs, n0 = [], 0
    for f0, f1 in frames:
        out_segs.append({"in_frame": n0, "out_frame": n0 + f1 - f0, "duration_s": round((f1 - f0) / rate, 3),
                         "src_in": round(src_in + f0 / rate, 3), "src_out": round(src_in + f1 / rate, 3)})
        n0 += f1 - f0
    return {"out": str(out_path), "meta": {
        "fps": fps, "segments": out_segs, "source": "opusclip", "opus_project": meta.get("opus_project"),
        "opus_clip": meta.get("opus_clip"),
        "end_trim": {"applied": True, "by": "segments", "pieces": len(frames)},
    }}


def run(work_dir, config, inputs, inputs_meta, project, manifest, out_path):
    clip = resolve_path(config["clip"], project)
    meta = json.loads(resolve_path(config.get("clip_meta", "00_SOURCE/clip.json"), project).read_text())
    dur = ffprobe_duration(clip)
    fps = ffprobe_fps(clip)
    end_info = {"applied": False}

    end_after = config.get("end_after")
    keep_to = dur
    if config.get("keep_to") is not None:
        keep_to = min(dur, float(config["keep_to"]))
        end_info = {"applied": keep_to < dur - 0.02, "kept_to": round(keep_to, 3), "by": "keep_to"}
    elif end_after is not None:
        t0 = float(end_after) + 0.12            # into the last word, past its onset
        pause = first_pause(clip, t0, dur)
        if pause is not None:
            keep_to = min(dur, pause + 0.06)     # keep a hair of the word's decay
            end_info = {"applied": True, "pause_at": round(pause, 3), "kept_to": round(keep_to, 3)}
        else:
            end_info = {"applied": False, "reason": "no pause found after the last word; kept the full clip"}

    black = black_tail(clip, dur)
    limit = dur - black
    if black and keep_to > limit:
        keep_to = limit
        end_info = {**end_info, "applied": True, "kept_to": round(keep_to, 3), "black_left_out_s": black}
    segs = config.get("segments")
    if segs and black:
        segs = [[a, min(b, limit)] for a, b in segs if a < limit]
    elif black and keep_to == limit:           # a copied stream can keep a few frames past the end: cut this one exactly
        segs = [[0.0, limit]]
    if segs:
        return _join(clip, segs, fps, meta, out_path)

    if keep_to < dur - 0.02:
        # end trim only: stream copy is frame-accurate enough at the tail (no keyframe needed to END a clip)
        ff(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(clip), "-t", f"{keep_to:.3f}",
            "-map", "0:v:0", "-map", "0:a:0", "-c", "copy", "-movflags", "+faststart", str(out_path)])
        dur = ffprobe_duration(out_path)
    else:
        shutil.copyfile(clip, out_path)

    frames = int(round(dur * fps))
    src_in = float(meta["src_in"])
    return {"out": str(out_path), "meta": {
        "fps": fps,
        "segments": [{"in_frame": 0, "out_frame": frames, "duration_s": round(dur, 3),
                      "src_in": src_in, "src_out": round(src_in + dur, 3)}],
        "source": "opusclip", "opus_project": meta.get("opus_project"), "opus_clip": meta.get("opus_clip"),
        "end_trim": end_info,
    }}
