#!/usr/bin/env python3
"""Short-Form Studio — does this short really move? Run on every short after the final render, before showing it.

  motion_check.py <clip project> [--no-graphics "<why>"]

Looks at what was actually rendered, not at the settings:
  captions  each caption comes into focus as it arrives (10_WORK/captions_work/subs_text.ass)
  graphics  the page the render used blurs and eases every card in (opened in the graphics renderer)
  zooms     the zoom stage made at least one move (its saved render notes)
  ending    the graphics cover every frame, so the last card doesn't blink off at the end
  sound     the finished sound has no gap and ends with the picture (within a frame)
  opening   something moves in the first 2 seconds, and the voice starts straight away (within 0.15 s)
Prints JSON; exit 0 = it moves, 1 = something is static: fix what `problems` says and render again. A choice the
client made (a simple caption entrance, zooms off, no graphics) is reported as "off on purpose", never as a fault.
"""
import argparse, json, re, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def seconds(v):
    h, m, s = v.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def captions(text):
    """(captions, how many come into focus, first start) from a *_text.ass."""
    cues = {}
    for i, line in enumerate(text.splitlines()):
        if line.startswith("Dialogue: 1,"):
            f = line.split(",", 9)
            c = cues.setdefault(f[4] or f"line{i}", {"start": seconds(f[1]), "moves": False})
            c["moves"] |= bool(re.search(r"\\blur(?!0(?:\.0)?\b)[\d.]+\\t\(", f[9]))
    return len(cues), sum(c["moves"] for c in cues.values()), min((c["start"] for c in cues.values()), default=None)


# Runs in the page: for each card, how many of the frames just after it starts are part-way through a move
# (blurred and not yet solid), and whether it moved.
PROBE = """(end) => {
  const seen = {}, els = [...document.querySelectorAll('[id]')].filter(e => !['bg','cap','fx'].includes(e.id) && !e.classList.contains('grow'));
  for (let t = 0; t < end; t += 1/30) {
    setTime(t);
    for (const e of els) {
      const c = getComputedStyle(e), o = +c.opacity, shown = c.display !== 'none' && o > .01;
      const s = seen[e.id] = seen[e.id] || {from: null, blur: 0, spots: new Set(), card: e.classList.contains('card')};
      if (!shown) continue;
      if (s.from === null) s.from = t;
      if (t - s.from < .8) { const m = /blur\\(([\\d.]+)px/.exec(c.filter); if (m && +m[1] > .5) s.blur++; s.spots.add(c.transform); }
    }
  }
  return Object.entries(seen).filter(([, s]) => s.from !== null)
    .map(([id, s]) => ({id, card: s.card, start: s.from, blurred: s.blur, spots: s.spots.size}));
}"""


def page(html, end):
    from playwright.sync_api import sync_playwright
    sys.path.insert(0, str(HERE))
    import browser
    with sync_playwright() as p:
        b = browser.launch(p, args=["--allow-file-access-from-files"])
        pg = b.new_page(viewport={"width": 1080, "height": 1920})
        pg.goto(Path(html).resolve().as_uri())
        out = pg.evaluate(PROBE, end)
        b.close()
    return out


def overlay(mov, fps=15, size=(108, 192)):
    """(seconds something is on screen, seconds it is changing, first second it shows) in a transparent movie."""
    import numpy as np
    w, h = size
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(mov), "-vf", f"fps={fps},scale={w}:{h}", "-f", "rawvideo",
                          "-pix_fmt", "rgba", "-"], capture_output=True, check=True).stdout
    f = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 4).astype(np.int16)
    on = (f[..., 3] > 24).any(axis=(1, 2))
    moved = (np.abs(np.diff(f, axis=0)).max(axis=3) > 12).sum(axis=(1, 2)) > 4
    return round(float(on.sum() / fps), 1), round(float(moved.sum() / fps), 1), float(on.argmax() / fps) if on.any() else None


def latest(folder, pattern):
    fs = sorted(folder.glob(pattern), key=lambda f: f.stat().st_mtime) if folder.is_dir() else []
    return fs[-1] if fs else None


def count(f):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
                        "stream=nb_read_packets", "-of", "csv=p=0", str(f)], capture_output=True, text=True).stdout.split()
    return int(r[0].strip(",")) if r else 0


def frames_covered(work):
    """{"graphics": frames drawn, "video": frames in the video they were laid over}, or None before the render."""
    clip = latest(work / "stages" / "mograph", "*.mp4")
    mov = work / "motion" / "MOGRAPH_alpha.mov"
    return {"graphics": count(mov), "video": count(clip)} if clip and mov.exists() else None


def sound_timing(work):
    """{"sound_s", "picture_s", "gaps": [[second, seconds missing]]} of the finished short, or None before the render.
    A gap is a jump in the sound's own clock: loudness and speech checks read straight past it, players may not."""
    clip = latest(work / "stages" / "leadfix", "*.mp4")
    if not clip:
        return None

    def times(stream):
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", stream, "-show_entries", "packet=pts_time",
                            "-of", "csv=p=0", str(clip)], capture_output=True, text=True).stdout.split()
        t = sorted(float(x.strip(",")) for x in r if x.strip(",") not in ("", "N/A"))
        steps = sorted(b - a for a, b in zip(t, t[1:]))
        return t, (steps[len(steps) // 2] if steps else 0.0)
    (a, a_step), (v, v_step) = times("a:0"), times("v:0")
    if not a or not v:
        return None
    gaps = [[round(x + a_step, 3), round(y - x - a_step, 3)] for x, y in zip(a, a[1:]) if y - x - a_step > 0.01]
    sound, picture = a[-1] + a_step, v[-1] + v_step
    # sound is saved in blocks of about 0.02 s, so one block on top of one frame is still in step
    return {"sound_s": round(sound, 3), "picture_s": round(picture, 3), "gaps": gaps,
            "in_step": abs(sound - picture) <= v_step + a_step}


VOICE_BY = 0.15


def voice_at(project, stages):
    """Seconds before sound starts in the edited clip, before any music goes on. None = nothing to measure."""
    sys.path.insert(0, str(HERE.parents[2] / "lib" / "_shared"))
    from snap_silence import voice_start
    base = project / "10_WORK" / "stages"
    clip = latest(base / "cut", "*.mp4") if "cut" in stages else latest(base / "ingest", "*.mp4")
    return voice_start(str(clip), 0.0) if clip else None


def check(project, no_graphics=None, probe=page):
    m = json.loads((project / "manifest.json").read_text())["stages"]
    work, out, problems, firsts = project / "10_WORK", {}, [], []

    ass = next((f for f in (work / "captions_work" / "subs_text.ass", latest(work, "**/subs_text.ass")) if f and f.exists()), None)
    preset = Path((m.get("captions") or {}).get("preset") or "/none")
    motion = (json.loads(preset.read_text()).get("animation") or {}).get("motion") if preset.is_file() else None
    n, moving, first = captions(ass.read_text()) if ass else (0, 0, None)
    out["captions"] = {"captions": n, "come_into_focus": moving}
    if first is not None:
        firsts.append(first)
    if motion == "none":
        out["captions"]["off_on_purpose"] = True
    elif not n or moving < n:
        problems.append("Captions are static: build the preset with make_caption_preset.py $(profile.py caption-args "
                        "\"<client>\") (blur-glide is the default) and render again.")

    html = (m.get("mograph") or {}).get("html")
    if html:
        html = Path(html) if Path(html).is_absolute() else project / html
        end = 60.0
        wf = work / "words_cut.json"
        if wf.exists():
            end = float(json.loads(wf.read_text())["words"][-1]["end"]) + 0.5
        seen = probe(html, end)
        still = [s["id"] for s in seen if s["blurred"] < 3 or s["spots"] < 4]
        out["graphics"] = {"pieces": len(seen), "static": still}
        firsts += [s["start"] for s in seen]
        if not seen:
            problems.append("The graphics page never shows anything.")
        if still:
            problems.append(f"These graphics do not blur and ease in: {', '.join(still)}. Use card() and pop() from "
                            "motion/template.html.")
    over = (m.get("mograph") or {}).get("overlay")
    if over:
        shown, moving, start = overlay(over)
        out["overlay"] = {"seconds_on_screen": shown, "seconds_moving": moving}
        if start is not None:
            firsts.append(start)
        if not shown:
            problems.append("The Remotion overlay never shows anything.")
        elif moving < 0.5:
            problems.append("The Remotion graphics barely move: bring every piece in with Rise or Panel from Kit.tsx.")
    if html or over:
        out["graphics_frames"] = cover = frames_covered(work)
        if cover and cover["graphics"] < cover["video"]:
            problems.append(f"The graphics stop {cover['video'] - cover['graphics']} frame(s) before the video does, so the "
                            "last card blinks off at the end: render again with engine.py --from mograph.")
    elif no_graphics:
        out["graphics"] = {"off_on_purpose": no_graphics}
    else:
        problems.append("No graphics page was rendered. Build the cards with motion/cards.py (never as still images laid "
                        "over the video), or pass --no-graphics \"<why>\" when the plan has none.")

    z = m.get("zoom") or {}
    meta = latest(work / "stages" / "zoom", "*.meta.json")
    moves = (((json.loads(meta.read_text()).get("meta") or {}).get("zoom") or {}).get("moves") or []) if meta else []
    out["zooms"] = {"moves": len(moves)}
    if z.get("off_on_purpose"):
        out["zooms"] = {"off_on_purpose": True}
    elif not moves:
        problems.append("No zooms: run zoom_plan.py, then render again.")
    firsts += [mv["start"] for mv in moves]

    out["first_movement_s"] = round(min(firsts), 2) if firsts else None
    if not firsts or min(firsts) > 2.0:
        problems.append("Nothing moves in the first 2 seconds.")
    out["voice_starts_s"] = voice = voice_at(project, m)
    if voice is not None and voice > VOICE_BY and not (m.get("cut") or {}).get("keep_lead"):
        problems.append(f"The voice starts {voice:.2f} s in: dead air at the opening. Correct the first word's time in "
                        "the words file, start the first cut there and render again (a planned silent opening: "
                        "stages.cut.keep_lead = true).")
    out["sound"] = snd = sound_timing(work)
    if snd and snd["gaps"]:
        problems.append("The finished sound has a gap at " + ", ".join(f"{t:.2f} s ({g:.2f} s)" for t, g in snd["gaps"]) +
                        ": everything after it plays late. Render again with engine.py --from mix.")
    elif snd and not snd["in_step"]:
        problems.append(f"The sound ({snd['sound_s']} s) and the picture ({snd['picture_s']} s) end at different times: "
                        "render again with engine.py --from cut.")
    return {"moves": not problems, **out, "problems": problems}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    ap.add_argument("--no-graphics", metavar="WHY")
    a = ap.parse_args()
    r = check(a.project.resolve(), a.no_graphics)
    print(json.dumps(r, indent=2))
    return 0 if r["moves"] else 1


if __name__ == "__main__":
    sys.exit(main())
