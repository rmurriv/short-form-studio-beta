#!/usr/bin/env python3
"""Short-Form Studio v2 — two-person podcasts: where the speaker changes, and whether graphics cover a face.

  speakers.py changes <clip project> --source-words <episode>/10_WORK/source_words.json
      Speaker switches inside this short, on its final timeline, from OpusClip's speaker labels (mapped through the
      OpusClip range and the tightening cuts). Writes <clip project>/10_WORK/speakers.json:
      {"changes": [{"t": 4.21, "from": "speaker_1", "to": "speaker_0"}],      real turns
       "interjections": [{"start", "end", "speaker"}],                       "Mm-hmm" under 0.6 s; ignored by B-roll
       "spans": [{"start", "end", "speaker"}]}
      broll_plan.py reads it so no cutaway runs across a switch (viewers should see who answers).

  speakers.py safe-zone <clip project> [--card-height 300]
      Where graphic cards fit in this short, clear of every head (hair included), the captions and the apps' own
      buttons: the lower third (default), else the top band above the head, else none — make the card smaller.
      cards.py does this by itself for every card; use this command for graphics built another way.
      --during 17.4-23.7,36.5-40.4 checks only when the cards are on screen (cards.py prints its windows).

  speakers.py caption-height <clip project> [--apply]
      How low the captions must sit to stay off the chin in this short. Run it after `engine.py <clip project> --to zoom`
      (it needs the framed, zoomed picture) and before the full render. --apply writes the height into
      10_WORK/caption_preset.json when the one there covers a face. It only ever moves captions down, and never below
      the area the platforms keep clear. Cloud test, Dec 19: 66% sat on the chin of a selfie filmed from below.

  speakers.py check-graphics <clip project> [--fps 2]
      Uses the transparent graphics layer (10_WORK/motion/MOGRAPH_alpha.mov) and the faces in the short (YuNet, the
      reframe detector): lists every moment a graphic covers a face or the hair above it. Exit code 1 if any.

OpusClip's labels can swap names mid-episode (speaker_0 <-> speaker_1); only the switches are used, never the names.
Its word timing is rough (0.1-0.3 s), which is fine for this.
"""
import os
os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")   # quiet the per-call setPreferableTarget warnings
import argparse, json, subprocess, sys
from pathlib import Path

import numpy as np

MODEL = Path(__file__).resolve().parents[2] / "horizontal-to-vertical" / "scripts" / "yunet.onnx"
MIN_SPAN = 0.6   # the other person saying something shorter than this between the same speaker's words ("Mm-hmm",
                 #   "Right") is an interjection, not a turn: listed separately, and doesn't block B-roll


def short_time(src_t, src_in, segments):
    """Source seconds -> seconds in the finished short, or None if that moment was cut out."""
    clip_t = src_t - src_in
    acc = 0.0
    for a, b in segments:
        if clip_t < a:
            return None
        if clip_t <= b:
            return acc + (clip_t - a)
        acc += b - a
    return None


def speaker_changes(src_words, src_in, segments, short_dur):
    """[(t, from, to)] and spans [(start, end, speaker)] on the short's timeline."""
    seq = []
    for w in src_words:
        spk = w.get("speaker")
        if not spk:
            continue
        t = short_time(float(w["start"]), src_in, segments)
        if t is None or t >= short_dur:
            continue
        seq.append((t, spk))
    seq.sort()
    changes, spans = [], []
    for t, spk in seq:
        if not spans or spans[-1][2] != spk:
            if spans:
                changes.append((round(t, 3), spans[-1][2], spk))
                spans[-1][1] = t
            spans.append([t, t, spk])
        spans[-1][1] = t
    if spans:
        spans[-1][1] = short_dur
        spans[0][0] = 0.0
    return changes, [tuple(s) for s in spans]


def turns(changes, spans):
    """Split switches into real turns and brief interjections (MIN_SPAN) inside one speaker's run."""
    inter = []
    keep = list(spans)
    i = 1
    while i < len(keep) - 1:
        s, e, k = keep[i]
        if e - s < MIN_SPAN and keep[i - 1][2] == keep[i + 1][2]:
            inter.append((round(s, 3), round(e, 3), k))
            keep[i - 1] = (keep[i - 1][0], keep[i + 1][1], keep[i - 1][2])
            del keep[i:i + 2]
        else:
            i += 1
    real = [(round(keep[j][0], 3), keep[j - 1][2], keep[j][2]) for j in range(1, len(keep))]
    return real, inter, keep


def overlaps(alpha_box, faces, pad=0):
    """True if the graphic's box (x0, y0, x1, y1) overlaps any face box (padded by `pad` px)."""
    if alpha_box is None:
        return False
    ax0, ay0, ax1, ay1 = alpha_box
    for fx0, fy0, fx1, fy1 in faces:
        if ax0 < fx1 + pad and ax1 > fx0 - pad and ay0 < fy1 + pad and ay1 > fy0 - pad:
            return True
    return False


def alpha_box(rgba):
    a = rgba[:, :, 3]
    ys, xs = np.nonzero(a > 110)       # the card itself, not its soft shadow or a card still fading in
    if not len(xs):
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())


def frames(video, fps, pix="rgb24", ch=3, size=(1080, 1920)):
    w, h = size
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"fps={fps},scale={w}:{h}",
                          "-f", "rawvideo", "-pix_fmt", pix, "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    n = w * h * ch
    try:
        while True:
            buf = p.stdout.read(n)
            if len(buf) < n:
                break
            yield np.frombuffer(buf, np.uint8).reshape(h, w, ch)
    finally:
        p.kill(); p.wait()


def face_boxes(rgb):
    import cv2
    try:
        cv2.setLogLevel(0)            # silence "setPreferableTarget" warnings on every call
    except Exception:
        pass
    small = cv2.resize(rgb[:, :, ::-1], (360, 640))
    det = cv2.FaceDetectorYN.create(str(MODEL), "", (360, 640), 0.6, 0.3, 5000)
    _, f = det.detect(small)
    if f is None:
        return []
    return [(int(x * 3), int(y * 3), int((x + w) * 3), int((y + h) * 3)) for x, y, w, h in f[:, :4]]


# px at 1080x1920. TOP_BAND starts under the apps' top tabs (y 138-220); UI_BOTTOM is the lowest line they keep clear.
LOWER_TOP, TOP_BAND, UI_BOTTOM, GAP = 1225, 228, 1567, 40
HAIR_GAP = 24   # air between a card and the hair under it
HAIR = 0.22     # the detector's box starts at the forehead: hair adds about this much of the face height above it


def main_faces(faces):
    """The people in the shot, not someone small in the background."""
    big = max((f[2] - f[0] for f in faces), default=0)
    return [f for f in faces if f[2] - f[0] >= 0.4 * big]


def head_box(face):
    """The face box grown upwards to take in the hair."""
    x0, y0, x1, y1 = face
    return x0, int(y0 - HAIR * (y1 - y0)), x1, y1


def caption_band(proj):
    """(top, bottom) px the captions can use, two lines included, from 10_WORK/caption_preset.json; None if not set yet."""
    f = proj / "10_WORK" / "caption_preset.json"
    try:
        P = json.loads(f.read_text())
        size = P["font_size_px"] * 1080 / P["video"]["width"]
        mid = float(P["layout"]["y_percent_from_top"]) * 19.2
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return int(mid - size), int(mid + size)


def bands(head_tops, chins, card_h, captions=None):
    """{"lower": top px or None, "top": top px or None}: where a card of this height is clear of the heads, the
    captions, the apps' top tabs and the bottom area. Percentiles, so one odd detection doesn't decide it."""
    clear = lambda t: captions is None or t + card_h + GAP / 2 <= captions[0] or t >= captions[1] + GAP / 2
    chin = float(np.percentile(chins, 95)) if len(chins) else 0
    head = float(np.percentile(head_tops, 5)) if len(head_tops) else 1e9
    lower = max(LOWER_TOP, int(chin + GAP))
    if not clear(lower):
        lower = int(captions[1] + GAP / 2)
    return {"lower": lower if lower + card_h <= UI_BOTTOM else None,
            "top": TOP_BAND if TOP_BAND + card_h + HAIR_GAP <= head and clear(TOP_BAND) else None}


def safe_zone(head_tops, chins, card_h, captions=None):
    """Where a graphic card of height card_h fits for the whole short: the lower third (default), else the top band
    above the head, else None."""
    b = bands(head_tops, chins, card_h, captions)
    for band in ("lower", "top"):
        if b[band] is not None:
            room = UI_BOTTOM - b["lower"] if band == "lower" else \
                int((np.percentile(head_tops, 5) if len(head_tops) else UI_BOTTOM) - HAIR_GAP - TOP_BAND)
            return {"band": band, "card_top": b[band], "room": room}
    return {"band": None, "card_top": None,
            "room": max(0, int(np.percentile(head_tops, 5) - HAIR_GAP - TOP_BAND)) if len(head_tops) else 0,
            "note": "no band fits this card height: make the card smaller (fewer lines) or frame the shot wider "
                    "(lower stages.reframe.zoom)"}


def heads(proj, spans=None, fps=4):
    """[(t, head top, chin)] in the framed picture, only inside spans [(start, end)] when given. None if there is no
    picture to look at yet."""
    video = framed_video(proj)
    if not video.exists():
        return None
    out = []
    for k, rgb in enumerate(frames(video, fps)):
        t = k / fps
        if spans and not any(a <= t <= b for a, b in spans):
            continue
        f = [head_box(x) for x in main_faces(face_boxes(rgb))]
        if f:
            out.append((t, min(b[1] for b in f), max(b[3] for b in f)))
    return out


def framed_video(proj):
    """The newest framed picture without captions or graphics: after B-roll, else after the zooms, else the reframe."""
    for stage in ("broll", "zoom", "grade", "reframe"):
        v = sorted((proj / "10_WORK" / "stages" / stage).glob("*.mp4"), key=lambda p: p.stat().st_mtime)
        if v:
            return v[-1]
    return proj / "00_SOURCE" / "clip.mp4"


CAPTION_FLOOR, CHIN_GAP = 1567, 24     # px at 1080x1920: the lowest clear line, and the air left under the chin


def caption_height(face_bottoms, size, y_now):
    """Caption centre (% of height) that clears the chin: y_now when it already does. size: font px at 1080 wide."""
    half = 0.55 * size
    now = y_now * 19.2
    if not face_bottoms:
        return {"y": y_now, "ok": True, "note": "no face found: look at the frames yourself"}
    chin = float(np.percentile(face_bottoms, 95))
    need = chin + CHIN_GAP + half
    r = {"chin_px": int(chin), "y_before": y_now}
    if now >= need:
        return {"y": y_now, "ok": True, **r}
    lowest = CAPTION_FLOOR - half
    y = float(int(np.ceil(need / 19.2)))
    if y * 19.2 <= lowest:
        return {"y": y, "ok": True, **r}
    return {"y": float(int(lowest / 19.2)), "ok": False, **r,
            "note": "the chin is too low for captions under it at this size: use a smaller size or frame the shot wider"}


def cmd_caption_height(a):
    proj = a.project.resolve()
    f = proj / "10_WORK" / "caption_preset.json"
    P = json.loads(f.read_text())
    video = framed_video(proj)
    bots = []
    for rgb in frames(video, a.fps):
        b = face_boxes(rgb)
        if b:
            bots.append(max(b, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))[3])
    r = caption_height(bots, P["font_size_px"] * 1080 / P["video"]["width"], float(P["layout"]["y_percent_from_top"]))
    r.update(faces_seen=len(bots), looked_at=f"{video.parent.name}/{video.name}")
    if a.apply and r["y"] != P["layout"]["y_percent_from_top"]:
        P["layout"]["y_percent_from_top"] = r["y"]
        P.setdefault("_studio", {})["y"] = r["y"]
        f.write_text(json.dumps(P, indent=2)); r["applied"] = True
    print(json.dumps(r))
    return 0 if r["ok"] else 1


def cmd_safe_zone(a):
    proj = a.project.resolve()
    spans = [tuple(map(float, w.split("-"))) for w in (a.during or "").split(",") if w.strip()]
    h = heads(proj, spans, a.fps) or []
    z = safe_zone([x[1] for x in h], [x[2] for x in h], a.card_height, caption_band(proj))
    z.update({"faces_seen": len(h)})
    print(json.dumps(z))


def cmd_changes(a):
    proj = a.project.resolve()
    m = json.loads((proj / "manifest.json").read_text())
    clip = json.loads((proj / "00_SOURCE" / "clip.json").read_text())
    ing = m["stages"].get("ingest", {})
    segs = ing.get("segments") or [[0.0, float(ing.get("keep_to") or clip["duration"])]]
    short_dur = sum(b - x for x, b in segs)
    src = json.loads(Path(a.source_words).read_text())
    src_words = src["words"] if isinstance(src, dict) else src
    changes, spans = speaker_changes(src_words, float(clip["src_in"]), segs, short_dur)
    real, inter, spans = turns(changes, spans)
    out = {"changes": [{"t": t, "from": f, "to": to} for t, f, to in real],
           "interjections": [{"start": a_, "end": b_, "speaker": k} for a_, b_, k in inter],
           "spans": [{"start": round(s_, 3), "end": round(e, 3), "speaker": k} for s_, e, k in spans]}
    (proj / "10_WORK" / "speakers.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


def cmd_check(a):
    proj = a.project.resolve()
    mov = proj / "10_WORK" / "motion" / "MOGRAPH_alpha.mov"
    if not mov.exists():
        print(json.dumps({"checked": False, "reason": "no graphics layer (10_WORK/motion/MOGRAPH_alpha.mov)"}))
        return 0
    m = json.loads((proj / "manifest.json").read_text())
    video = framed_video(proj)
    hits = []
    for k, (rgb, rgba) in enumerate(zip(frames(video, a.fps), frames(mov, a.fps, "rgba", 4))):
        box = alpha_box(rgba)
        faces = face_boxes(rgb) if box else []
        faces = [head_box(f) for f in main_faces(faces)]
        if overlaps(box, faces, pad=-12):   # a touch at the edge is the last of the card's entrance, not a cover
            hits.append({"t": round(k / a.fps, 2), "graphic": box, "faces": faces})
    print(json.dumps({"checked": True, "samples_per_second": a.fps, "graphics_over_faces": hits}, indent=1))
    return 1 if hits else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("changes"); c.add_argument("project", type=Path); c.add_argument("--source-words", required=True)
    g = sub.add_parser("check-graphics"); g.add_argument("project", type=Path); g.add_argument("--fps", type=float, default=2)
    z = sub.add_parser("safe-zone"); z.add_argument("project", type=Path); z.add_argument("--card-height", type=int, default=300)
    z.add_argument("--fps", type=float, default=1)
    y = sub.add_parser("caption-height"); y.add_argument("project", type=Path); y.add_argument("--apply", action="store_true")
    y.add_argument("--fps", type=float, default=4)
    z.add_argument("--during", help="only these on-screen spans, e.g. 17.4-23.7,36.5-40.4 (the cards' windows): faces "
                                   "elsewhere in the short don't matter")
    a = ap.parse_args()
    return {"changes": cmd_changes, "check-graphics": cmd_check, "safe-zone": cmd_safe_zone,
            "caption-height": cmd_caption_height}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
