"""cut — read cuts.json (list of {in, out}), cut each segment from source video + source audio,
concat with re-encode. Output: one 16:9 mp4 with segments back-to-back, no reframe, no captions.

Cuts.json format:
    {
      "segments": [{"in": 390.32, "out": 392.64}, ...]
    }
    (Extra keys like "text"/"label"/"n"/"cat" are preserved as meta but not used here.)

Config (manifest.stages.cut):
    {
      "source_video": "00_SOURCE/CAMA/master.mp4",
      "source_audio": "10_WORK/proxy_lav_720.mp4",
      "spec":         "10_WORK/cuts.json"
    }
"""
from __future__ import annotations

# ── vibe-editing portable path bootstrap (auto-inserted) ──
import os as _os, sys as _sys
def _acq_root():
    r = _os.environ.get("VIBE_PIPELINE_ROOT") or _os.environ.get("CLAUDE_PLUGIN_ROOT")
    if r and _os.path.isdir(_os.path.join(r, ".claude-plugin")):
        return r
    d = _os.path.dirname(_os.path.abspath(__file__))
    while d != _os.path.dirname(d):
        if _os.path.isdir(_os.path.join(d, ".claude-plugin")):
            return d
        d = _os.path.dirname(d)
    return _os.path.dirname(_os.path.abspath(__file__))
VIBE_ROOT = _acq_root()
VIBE_SHARED = _os.path.join(VIBE_ROOT, "lib", "_shared")
VIBE_SKILLS = _os.path.join(VIBE_ROOT, "skills")
VIBE_VAULT  = _os.path.join(VIBE_ROOT, "vault")
VIBE_ASSETS = _os.environ.get("VIBE_ASSETS") or _os.path.join(VIBE_ROOT, "assets")
def _acq(p):
    parts = [x for x in str(p).strip("/").split("/") if x]
    if parts and parts[0] == "_shared":
        return _pl.Path(_os.path.join(VIBE_ROOT, "lib", *parts))
    return _pl.Path(_os.path.join(VIBE_SKILLS, *parts))
def _acqv(p):
    return _pl.Path(_os.path.join(VIBE_VAULT, *[x for x in str(p).strip("/").split("/") if x]))
if VIBE_SHARED not in _sys.path:
    _sys.path.insert(0, VIBE_SHARED)
# ── end bootstrap ──
import json
import subprocess
import hdr
from fractions import Fraction
from pathlib import Path

from _util import run as ff, resolve_path, ffprobe_fps, count_frames
import shutil

import os as _os, sys as _sys
try:
    _SHARED = VIBE_SHARED  # was _VIBE_SHARED (NameError) — snap silently never ran
    if _SHARED not in _sys.path:
        _sys.path.insert(0, _SHARED)
    import snap_silence as _snap
except Exception:
    _snap = None

VERSION = "1.8.2"  # 1.8.2: HDR colour tuned on real iPhone clips. 1.8.1: raw iPhone Dolby Vision clips no longer stop the cut (extra comma in the frame rate).
                   # 1.8.0: HDR footage (the iPhone default) is turned into normal colour here (_shared/hdr.py).
                   # 1.7.0: the sound of neighbouring pieces overlaps by 20 ms at each join. Each piece's sound used to
                   #        end a little before its picture, so a noisy room dropped to silence at every cut.
                   # 1.6.0: "max_pause" shortens the pauses inside every segment, measured on the sound; "words"
                   #        (the source transcript) protects softly spoken words.
                   # 1.5.0: the opening is trimmed to the voice (transcripts often time the first word too
                   #        early, which left dead air before it); "keep_lead": true keeps a planned silent opening.
                   # 1.4.1: frame rate read correctly from camera .mov files with timecode tracks.
                   # 1.4.0: parallel segment encodes, no re-encode for 1 segment, fast frame count,
                   #        and silence-snap actually loads now (a _VIBE_SHARED typo disabled it).
                   # 1.3.3: map first video/audio track only (iPhone APAC spatial audio broke the cut).
                   # 1.3.0: SNAP each segment in/out to inter-word silence (acoustic, _shared/snap_silence)
                   #        + 12ms fade-out per seam = clean splices BY DEFAULT (no mid-word cut/pop), not
                   #        just gated by audit-audio. Falls back to the raw boundary if snap fails/degenerate;
                   #        disable via config "snap_silence": false. (Guest159 → make the cutter safe, not just caught.)
# 1.2.0: per-segment source_video/source_audio override (multi-source supercut).
# 1.1.0: segment boundaries MEASURED per segment file (round(cum_t*fps) drifted
                   # vs ffmpeg's pts<t frame semantics — off-by-1 per seam, so reframe's tracker
                   # reset / split-section extraction landed a frame early; found 2026-06-12)


def run(work_dir, config, inputs, inputs_meta, project, manifest, out_path):
    src_v = resolve_path(config["source_video"], project)
    src_a = resolve_path(config["source_audio"], project)
    spec_path = resolve_path(config["spec"], project)
    spec = json.loads(spec_path.read_text())
    segments = spec["segments"]
    source_rate = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate", "-of", "csv=p=0", str(src_v)], text=True).split()[0].strip(",")
    # .strip(","): raw iPhone Dolby Vision clips end the line with an extra comma ("30/1,").
    # .split()[0]: ffmpeg 8 lists a camera .mov's video track twice (again under "stream_groups" when it has a
    # timecode track), which made the rate "24000/1001\n\n24000/1001" and every segment encode fail.

    seg_dir = out_path.parent / f"{out_path.stem}_segments"
    seg_dir.mkdir(exist_ok=True)
    seg_files = []
    durs = []

    do_snap = config.get("snap_silence", True) and _snap is not None
    seg_cmds = []   # Short-Form Studio speed patch: segment encodes run in parallel below
    src_spans = []  # Short-Form Studio: snapped SOURCE in/out per segment (lets one transcript be reused)
    max_pause = float(config.get("max_pause") or 0)
    words = []
    if max_pause and config.get("words"):
        wp = resolve_path(config["words"], project)
        words = json.loads(wp.read_text())["words"] if wp.is_file() else []
    shortened = 0
    todo = []
    for i, s in enumerate(segments):
        in_t = float(s["in"]); out_t = float(s["out"])
        # Per-segment source override: a segment may name its OWN source_video/source_audio
        # (a different file) so one clip can assemble moments from several source files — e.g. a
        # supercut pulling moments from far-apart points of the same talk, each downloaded separately.
        # in/out are relative to THAT segment's source. Falls back to the stage-level source.
        seg_v = resolve_path(s["source_video"], project) if s.get("source_video") else src_v
        seg_a = resolve_path(s["source_audio"], project) if s.get("source_audio") else src_a
        # SNAP each boundary to inter-word SILENCE so splices land clean BY DEFAULT (no mid-word chop,
        # no pop) — not just caught by audit-audio after the fact. Acoustic-only (no transcript), fast
        # ffmpeg-seek. GUARDED: any failure or a degenerate (<0.1s) result keeps the raw boundary, so
        # this can never break a render — worst case it behaves exactly like before.
        if do_snap:
            try:
                a = str(seg_a)
                si, so = _snap.snap_in(a, in_t), _snap.snap_out(a, out_t)
                if so - si > 0.1:
                    in_t, out_t = si, so
            except Exception:
                pass
        if i == 0 and _snap is not None and not config.get("keep_lead"):
            lead = _snap.voice_start(str(seg_a), in_t, out_t)
            if lead is not None and lead > _snap.OPEN_MAX and out_t - in_t - lead > 0.3:
                in_t += lead - _snap.OPEN_LEAD
        own = s.get("source_audio") or s.get("source_video")      # its words aren't in this transcript
        parts = _snap.pieces(str(seg_a), in_t, out_t, max_pause, [] if own else words, head=i > 0,
                             tail=i < len(segments) - 1) if max_pause and _snap else [(in_t, out_t)]
        shortened += len(parts) - 1
        todo += [(seg_v, seg_a, a, b) for a, b in parts]
    rate = float(Fraction(source_rate))
    for i, (seg_v, seg_a, in_t, out_t) in enumerate(todo):
        dur = round(out_t - in_t, 3)
        if len(todo) > 1:      # a whole number of frames, so sound and picture end together
            dur = max(1, round(dur * rate)) / rate - 0.002
        # Fade IN at the seam + (post-snap) fade OUT in the trailing silence — kills clicks/pops at joins.
        # The fade-out is safe ONLY because the cut now lands in silence; a blind fade-out on a mid-word
        # boundary clips the word (the documented trap), which is why it pairs with the snap above.
        fade = "afade=t=in:d=0.008"
        if dur > 0.05:
            fade += f",afade=t=out:st={max(0.0, dur - 0.012):.3f}:d=0.012"
        seg = seg_dir / f"seg_{i:02d}.mp4"
        seg_cmds.append(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-ss", f"{in_t:.3f}", "-i", str(seg_v),
            "-ss", f"{in_t:.3f}", "-i", str(seg_a),
            "-t", f"{dur:.3f}",
            "-map", "0:v:0", "-map", "1:a:0",  # first tracks only: iPhone spatial-audio (APAC) tracks have no ffmpeg decoder
            *(["-vf", hdr.vf(seg_v)] if hdr.vf(seg_v) else []),
            "-r", source_rate, "-fps_mode", "cfr",
            *__import__("venc").vt_args("25M"), "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k",
            "-af", fade,
            "-movflags", "+faststart", str(seg)])
        seg_files.append(seg)
        durs.append(dur)
        src_spans.append((round(in_t, 3), round(in_t + dur, 3) if len(todo) > 1 else round(out_t, 3)))

    # Short-Form Studio speed patch: encode segments in parallel (independent files; Apple Silicon
    # runs several VideoToolbox sessions at once). Same commands, same outputs, less wall time.
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=max(1, min(3, len(seg_cmds)))) as _pool:
        list(_pool.map(ff, seg_cmds))  # list() re-raises any ffmpeg failure

    if len(seg_files) == 1:
        # One segment: it already IS the cut (same -r/cfr/pix_fmt/aac). Skip the 4K concat re-encode
        # (a full extra decode+encode, and one less quality generation).
        shutil.copyfile(seg_files[0], out_path)
    else:
        _concat(seg_files, source_rate, out_path, [(a, t) for _, a, t, _ in todo])

    fps = ffprobe_fps(out_path)
    # Boundaries from MEASURED per-segment frame counts, not round(cum_t*fps): ffmpeg's -t keeps
    # frames with pts < t (effectively ceil), so the arithmetic boundary drifts 1 frame per seam
    # and downstream consumers (reframe --cut-frames resets, split-section extraction) cut a frame
    # early. Counting each segment file is exact by construction.
    boundaries = []
    cum_f = 0
    for d, f in zip(durs, seg_files):
        n = count_frames(f)
        boundaries.append({"in_frame": cum_f, "out_frame": cum_f + n, "duration_s": d,
                           "src_in": src_spans[len(boundaries)][0], "src_out": src_spans[len(boundaries)][1]})
        cum_f += n

    return {"out": str(out_path), "meta": {
        "fps": fps,
        "total_duration_s": round(sum(durs), 3),
        "segments": boundaries,
        "pauses_shortened": shortened,
        "segments_dir": str(seg_dir),
        "segment_files": [str(f) for f in seg_files],
    }}


JOIN, SR = 0.010, 48000     # sound kept either side of a join, where the two pieces fade into each other


def _sound(todo, frames, fps):
    """One continuous track, (samples, channels): every piece read from its own source for exactly as long as its
    picture lasts, plus JOIN either side, cross-faded at equal power (room noise keeps its level through the join)."""
    import numpy as np
    ch = []
    for f, _ in todo:
        n = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=channels", "-of",
                            "csv=p=0", str(f)], capture_output=True, text=True, check=True).stdout.split()
        ch.append(int(n[0].strip(",")))
    ch, h = min(2, max(ch)), int(JOIN * SR)
    edges = [round(sum(frames[:i]) / fps * SR) for i in range(len(frames) + 1)]
    out = np.zeros((edges[-1] + 2 * h, ch), np.float32)
    up = np.sin(np.linspace(0, np.pi / 2, 2 * h, dtype=np.float32))[:, None]
    for (f, t), a, b in zip(todo, edges, edges[1:]):
        pre = min(h, int(t * SR))                       # a piece at the very start of its source has nothing before it
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t - pre / SR:.6f}", "-i", str(f), "-t",
                              f"{(b - a + 3 * h) / SR:.6f}", "-map", "0:a:0", "-ac", str(ch), "-ar", str(SR), "-f", "f32le", "-"],
                             capture_output=True, check=True).stdout
        y = np.frombuffer(raw, np.float32).reshape(-1, ch)
        y = np.concatenate([np.zeros((h - pre, ch), np.float32), y])[:b - a + 2 * h]
        y = np.concatenate([y, np.zeros((b - a + 2 * h - len(y), ch), np.float32)])
        y[:2 * h] *= up
        y[-2 * h:] *= up[::-1]
        out[a:b + 2 * h] += y
    return out[h:-h]


def _concat(seg_files, source_rate, out_path, todo):
    # Concat with re-encode (never -c copy across segments — keyframe alignment differs)
    fc_inputs = []
    fc_streams = []
    for i, f in enumerate(seg_files):
        fc_inputs += ["-i", str(f)]
        fc_streams.append(f"[{i}:v:0]")
    fc = "".join(fc_streams) + f"concat=n={len(seg_files)}:v=1:a=0[v]"
    snd = _sound(todo, [count_frames(f) for f in seg_files], Fraction(source_rate))
    wav = out_path.with_suffix(".f32")
    wav.write_bytes(snd.tobytes())
    ff(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        *fc_inputs, "-f", "f32le", "-ar", str(SR), "-ac", str(snd.shape[1]), "-i", str(wav),
        "-filter_complex", fc, "-map", "[v]", "-map", f"{len(seg_files)}:a",
        "-r", source_rate, "-fps_mode", "cfr",
        *__import__("venc").vt_args("20M"), "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out_path)])
    wav.unlink()
