#!/usr/bin/env python3
"""Short-Form Studio v3 — follow a point on something in the shot (a painting's corner, a product) through camera
pans, so a graphic can stay pinned to it (motion/tags.py).

  track.py <clip project> --anchor name:t:x:y [--anchor name:t:x:y:t0:t1 ...] --from t0 --to t1
           [--video short.mp4] [--min-inliers 12]

  --anchor  name, the moment you picked the point (seconds on the short's timeline) and where it is then, in
            1080x1920 pixels (measure it on a preview still). Optional :t0:t1 gives that anchor its own range.
  --from/--to  the range to follow every anchor over (seconds). Keep it to the shots the camera shows the thing.

Tracks the newest 10_WORK/stages/broll/*.mp4 (the short before graphics) unless --video is given, and writes
10_WORK/motion/tracks.json (other names already in it are kept):
  {"video", "fps", "tracks": {name: {"anchor": [t, x, y], "points": [[t, x, y], ...],
                                     "lost": [[t0, t1], ...], "off_screen": [[t0, t1], ...],
                                     "cut_at": [t, ...], "across_cuts": [t, ...]}}}

How: the camera's own motion between neighbouring frames, from optical flow (goodFeaturesToTrack ->
calcOpticalFlowPyrLK -> estimateAffinePartial2D with RANSAC) at half resolution, applied to the point forward
and backward from the anchor. It follows the background, so it suits pans and handheld moves, not an object that
moves by itself.
A cut in the short (the joins between the kept segments in manifest.json, or a frame that looks nothing like the
one before): a jump cut inside the same shot is followed like any other frame step ("across_cuts"); a cut the
camera motion can't be measured across ends the track there ("cut_at") instead of guessing.
Lost tracking is reported, never hidden: a frame step with too few features or RANSAC inliers (whip pans, motion
blur, a cut, a blank wall) holds the point still and is listed under "lost". Exit code 1 if any anchor lost
tracking inside its range — re-anchor after the bad stretch, or shorten the range. "off_screen" lists when the
point itself is outside the frame (a tag can't point at it then).
"""
import argparse, json, sys
from pathlib import Path

import numpy as np

WORK_W, WORK_H = 540, 960          # tracking resolution (half of 1080x1920)
OUT_W, OUT_H = 1080, 1920          # coordinates in and out
MIN_INLIERS = 12
MIN_INLIER_RATIO = 0.35
CUT_HIST_CORR = 0.6                # neighbouring frames whose grey histograms correlate less than this: a cut


def _cv2():
    import os
    os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
    import cv2
    return cv2


def read_frames(video, i_last):
    """Grey frames 0..i_last at the tracking resolution, and the video's frame rate."""
    cv2 = _cv2()
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise SystemExit(f"Can't open the video: {video}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    frames = []
    while len(frames) <= i_last:
        ok, f = cap.read()
        if not ok:
            break
        frames.append(cv2.cvtColor(cv2.resize(f, (WORK_W, WORK_H), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY))
    cap.release()
    return frames, fps


def is_cut(a, b):
    cv2 = _cv2()
    ha, hb = (cv2.calcHist([f], [0], None, [32], [0, 256]) for f in (a, b))
    return cv2.compareHist(ha, hb, cv2.HISTCMP_CORREL) < CUT_HIST_CORR


def cut_times(manifest):
    """Joins between the kept segments, in seconds on the short's timeline (from stages.ingest.segments)."""
    segs = ((manifest or {}).get("stages", {}).get("ingest", {}) or {}).get("segments") or []
    out, acc = [], 0.0
    for a, b in segs[:-1]:
        acc += float(b) - float(a)
        out.append(round(acc, 3))
    return out


def step(a, b, min_inliers=MIN_INLIERS):
    """Affine (2x3) mapping points of grey frame a to frame b, or (None, reason) when it can't be trusted."""
    cv2 = _cv2()
    pa = cv2.goodFeaturesToTrack(a, 400, 0.01, 8)
    if pa is None or len(pa) < min_inliers:
        return None, "too few features"
    pb, st, _ = cv2.calcOpticalFlowPyrLK(a, b, pa, None, winSize=(31, 31), maxLevel=4)
    ok = st.ravel() == 1
    if ok.sum() < min_inliers:
        return None, "flow lost"
    M, inl = cv2.estimateAffinePartial2D(pa[ok], pb[ok], method=cv2.RANSAC, ransacReprojThreshold=3)
    n = int(inl.sum()) if inl is not None else 0
    if M is None or n < min_inliers or n < MIN_INLIER_RATIO * ok.sum():
        return None, f"few inliers ({n})"
    return M, None


def _inverse(M):
    A, t = M[:, :2], M[:, 2]
    Ai = np.linalg.inv(A)
    return np.hstack([Ai, (-Ai @ t)[:, None]])


def spans(times, flags, gap):
    """[[t0, t1], ...] runs of flagged samples."""
    out = []
    for t, f in zip(times, flags):
        if f:
            if out and t - out[-1][1] <= gap * 1.5:
                out[-1][1] = t
            else:
                out.append([t, t])
    return [[round(a, 3), round(b, 3)] for a, b in out]


def follow(frames, fps, anchor, t0, t1, min_inliers=MIN_INLIERS, cache=None, cuts=()):
    """One anchor (t, x, y in 1080x1920) followed from t0 to t1, stopping at cuts (seconds; a cut at c falls
    between the frames either side of c). Returns the track dict."""
    cv2 = _cv2()
    cache = {} if cache is None else cache
    sx, sy = WORK_W / OUT_W, WORK_H / OUT_H
    n = len(frames)
    ta, x, y = anchor
    ia = min(n - 1, max(0, round(ta * fps)))
    i0, i1 = max(0, round(t0 * fps)), min(n - 1, round(t1 * fps))
    i0, i1 = min(i0, ia), max(i1, ia)

    def fwd(i):                       # frame i -> i+1, computed once per pair
        if i not in cache:
            cache[i] = step(frames[i], frames[i + 1], min_inliers)
        return cache[i]

    cut_pairs = set()                 # a listed cut lands between two frames; the segment times are rounded, so of
    for c in cuts:                    # the two frame pairs around it, take the one that changes most
        k = int(np.floor(c * fps))
        pair = [i for i in (k - 1, k) if 0 <= i < n - 1]
        if pair:
            cut_pairs.add(max(pair, key=lambda i: float(np.mean(cv2.absdiff(frames[i], frames[i + 1])))))

    def cut(i):                       # is there a cut between frame i and i+1?
        return i in cut_pairs or is_cut(frames[i], frames[i + 1])

    stops, crossed = [], []
    pos, lost = {ia: np.array([x * sx, y * sy])}, {ia: False}
    p = pos[ia].copy()
    for i in range(ia, i1):
        M, why = fwd(i)
        if cut(i):
            if M is None:
                stops.append(round((i + 1) / fps, 3)); break
            crossed.append(round((i + 1) / fps, 3))
        if M is not None:
            p = M[:, :2] @ p + M[:, 2]
        pos[i + 1], lost[i + 1] = p.copy(), M is None
    p = pos[ia].copy()
    for i in range(ia, i0, -1):
        M, why = fwd(i - 1)
        if cut(i - 1):
            if M is None:
                stops.append(round(i / fps, 3)); break
            crossed.append(round(i / fps, 3))
        if M is not None:
            Mi = _inverse(M)
            p = Mi[:, :2] @ p + Mi[:, 2]
        pos[i - 1], lost[i - 1] = p.copy(), M is None
    idx = sorted(pos)
    times = [i / fps for i in idx]
    pts = [[round(i / fps, 3), round(float(pos[i][0] / sx), 1), round(float(pos[i][1] / sy), 1)] for i in idx]
    off = [not (0 <= px <= OUT_W and 0 <= py <= OUT_H) for _, px, py in pts]
    return {"anchor": [round(ta, 3), x, y], "points": pts,
            "lost": spans(times, [lost[i] for i in idx], 1 / fps), "off_screen": spans(times, off, 1 / fps),
            "cut_at": sorted(stops), "across_cuts": sorted(crossed)}


def parse_anchor(s, t0, t1):
    parts = s.split(":")
    if len(parts) not in (4, 6):
        raise SystemExit(f"--anchor wants name:t:x:y or name:t:x:y:t0:t1, got {s!r}")
    name, nums = parts[0], [float(v) for v in parts[1:]]
    a0, a1 = (nums[3], nums[4]) if len(nums) == 5 else (t0, t1)
    if a0 is None or a1 is None:
        raise SystemExit(f"{name}: give --from and --to (or :t0:t1 on the anchor)")
    return name, (nums[0], nums[1], nums[2]), a0, a1


def newest_broll(proj):
    v = sorted((proj / "10_WORK" / "stages" / "broll").glob("*.mp4"), key=lambda p: p.stat().st_mtime)
    return v[-1] if v else proj / "00_SOURCE" / "clip.mp4"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    ap.add_argument("--anchor", action="append", required=True)
    ap.add_argument("--from", dest="t0", type=float)
    ap.add_argument("--to", dest="t1", type=float)
    ap.add_argument("--video", type=Path)
    ap.add_argument("--min-inliers", type=int, default=MIN_INLIERS)
    a = ap.parse_args(argv)
    proj = a.project.resolve()
    video = (a.video or newest_broll(proj)).resolve()
    anchors = [parse_anchor(s, a.t0, a.t1) for s in a.anchor]
    cv2 = _cv2()
    cap = cv2.VideoCapture(str(video)); fps0 = cap.get(cv2.CAP_PROP_FPS) or 30.0; cap.release()
    frames, fps = read_frames(video, int(max(max(t1, an[0]) for _, an, _, t1 in anchors) * fps0) + 1)
    if not frames:
        raise SystemExit(f"No frames read from {video}")
    out_p = proj / "10_WORK" / "motion" / "tracks.json"
    out_p.parent.mkdir(parents=True, exist_ok=True)
    doc = json.loads(out_p.read_text()) if out_p.exists() else {}
    if doc.get("video") and doc["video"] != str(video):
        doc["tracks"] = {}                               # tracks from another cut of the short don't apply
    doc.update({"video": str(video), "fps": fps, "size": [OUT_W, OUT_H]})
    mp = proj / "manifest.json"
    cuts = cut_times(json.loads(mp.read_text())) if mp.exists() and not a.video else []
    cache, report = {}, {}
    for name, anchor, t0, t1 in anchors:
        tr = follow(frames, fps, anchor, t0, t1, a.min_inliers, cache, cuts)
        doc.setdefault("tracks", {})[name] = tr
        report[name] = {"from": tr["points"][0][0], "to": tr["points"][-1][0], "lost": tr["lost"],
                        "off_screen": tr["off_screen"], "cut_at": tr["cut_at"],
                        "across_cuts": tr["across_cuts"]}
    out_p.write_text(json.dumps(doc, indent=1))
    bad = {k: v["lost"] for k, v in report.items() if v["lost"]}
    print(json.dumps({"tracks": str(out_p), "video": str(video), "report": report,
                      **({"warning": "tracking lost (whip pan, blur, cut or a blank wall?) — the point is held "
                                     "still there; re-anchor after it or shorten the range", "lost": bad} if bad else {})},
                     indent=1))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
