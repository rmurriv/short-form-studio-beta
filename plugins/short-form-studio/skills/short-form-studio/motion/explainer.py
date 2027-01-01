#!/usr/bin/env python3
"""Short-Form Studio — the Explainer style: full-screen pictures and diagrams that build as an idea is spoken.

  explainer.py <clip project> <scenes.json> [--client "<client>"] [--accent "#2F6BFF"] [--flat]
  explainer.py icons                                    # the built-in drawings

For idea-heavy talks, chosen per video (references/preset_explainer.md). Run it after engine.py --to zoom and
speakers.py caption-height --apply. It writes 10_WORK/motion/anim.html and events.json (sounds: ui_sounds.py place),
holds the captions under each scene, sets stages.mograph, and lists where the picture stands still too long.

scenes.json: {"scenes": [...], "headline": {"text", "from"}, "curved": [{"text", "start", "end": "+2"}]}  (or just the list)
A scene: {"draw": "flow", "ground": "accent", "start": "<phrase>", "end": "<phrase>" | "+4" | "end",
          "items": [{"text": "Write it down", "on": "<phrase>", "icon": "pen"}, ...]}
"start"/"on" are phrases said in the short: each item lands on its word. An item may be ["text", "phrase", "icon"].

  draw       items                                                   what it shows
  words      1-3 (short lead-ins, then the key words last)           a nearly empty screen before a big point
  picture    1: icon or image, text optional                         one simple picture of the idea
  flow       2-4                                                     steps or cause and effect, joined by arrows
  timeline   2-4                                                     moments in order, on one line
  overlap    2-3 (third = what the two share)                        two circles that slide together
  triangle   3                                                       three ideas that depend on each other
  balance    2, "heavy": 1 or 2                                      a scale that tips to the one that wins
  photos     2-5 images, text optional                               a stack that grows
  page       1-2: image, "focus": [x, y, w, h] in fractions          push in on a page and highlight that part
  {"cta": true}                                                      last: the client's saved call to action, last 3 s
  screen, detail, compare, number, deck, gather                      see the top of explainer_more.py
ground: accent (default) | ink (near black) | paper (a sheet above the captions). Scenes that touch (the next starts as
one ends) hand their last shape to the next one. Images must be original, licensed or the client's own; a picture takes
the accent colour ("tint": false keeps its own; photos and pages keep theirs unless "tint": true).

Extras, each only where it fits what is being said (references/preset_explainer.md says when):
  item   "mark": circle | highlight | strike, "word": "job"   a pen mark on one key word as it is said
         "act": bounce glitch flip fill stretch shake grow drop spin   the word does what it says (2 per short)
         "object": "o" (words scene)      a ball stands in for that letter and travels on; "icon" draws inside it; i, l, 1 = a pencil
         "form": "dots" (words scene)     the key words form out of dots (1 per short)
  scene  "finish": "film"                 flicker, grain and glow on an old picture or a flashback
         "enter": "light"                 a slow band of light changes the scene before into this one (they must touch)
         "backdrop": "WORD"               rows of one word drifting quietly behind the scene
  top    "progress": {"style": "dots" | "count" | "bar", "steps": ["<phrase>", ...], "end": "end"}   where we are in a list
         "cards": [...]                   ordinary cards (motion/cards.py format) over the talker, between the scenes
"""
import argparse, base64, io, json, math, sys
from types import SimpleNamespace
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent / "scripts"))
import cards            # noqa: E402
import explainer_more as more   # noqa: E402
import onscreen_copy    # noqa: E402

TEMPLATE = HERE / "explainer.html"
FONT_DIR = HERE.parents[1] / "caption-clips" / "fonts" / "studio"
COUNT = {"words": (1, 3), "picture": (1, 1), "flow": (2, 4), "timeline": (2, 4), "overlap": (2, 3), "triangle": (3, 3),
         "balance": (2, 2), "photos": (2, 5), "page": (1, 2), **more.DRAWS}
GROUNDS = ("accent", "ink", "paper")
TOP, GAP, LOW = 236, 44, 1560          # px: first clear line under the apps' tabs, air above the captions, last clear line
HOLD_Y = 70                            # caption height (%) while a scene fills the screen; lower if they already sit lower
MIN_PX = {"key": 84, "": 46, "lead": 46}
TOUCH = 1.0                            # scenes this close hand over: the talker back for under a second is a flash
STILL_S = 2.6                          # longer than this with nothing new to see is reported
AWAY = 0.6                             # share of the short the talker may be off screen before it is reported
DARK, WHITE = [14, 15, 20], [255, 255, 255]

ICONS = {                              # original line drawings on a 100 x 100 field
    "person": '<circle cx="50" cy="30" r="17"/><path d="M17 88c2-24 15-34 33-34s31 10 33 34"/>',
    "people": '<circle cx="35" cy="34" r="14"/><path d="M8 84c2-20 12-28 27-28s25 8 27 28"/><circle cx="70" cy="30" r="11"/><path d="M68 52c14 0 23 9 24 26"/>',
    "house": '<path d="M12 50 50 16l38 34M22 44v42h56V44M42 86V62h16v24"/>',
    "shop": '<path d="M16 42v44h68V42M10 40l10-24h60l10 24c0 12-20 12-20 0 0 12-20 12-20 0 0 12-20 12-20 0 0 12-20 12-20 0M40 86V62h20v24"/>',
    "clock": '<circle cx="50" cy="50" r="38"/><path d="M50 26v26l17 11"/>',
    "calendar": '<rect x="14" y="20" width="72" height="66" rx="8"/><path d="M14 40h72M32 10v18M68 10v18M34 62l11 11 22-22"/>',
    "coin": '<circle cx="50" cy="50" r="38"/><path d="M63 37c-3-6-24-9-25 3 0 13 26 7 26 20 0 12-24 10-28 2M50 24v52"/>',
    "key": '<circle cx="32" cy="50" r="20"/><path d="M52 50h38M76 50v16M90 50v12"/>',
    "lock": '<rect x="20" y="44" width="60" height="42" rx="8"/><path d="M32 44V32c0-24 36-24 36 0v12M50 60v12"/>',
    "door": '<path d="M24 88V12h52v76M12 88h76"/><circle cx="63" cy="52" r="3"/>',
    "box": '<path d="M50 10 88 29v42L50 90 12 71V29zM12 29l38 19 38-19M50 48v42"/>',
    "bulb": '<path d="M37 68c0-10-14-15-14-32 0-34 54-34 54 0 0 17-14 22-14 32zM38 80h24M43 91h14"/>',
    "heart": '<path d="M50 84C-10 46 24 0 50 30c26-30 60 16 0 54z"/>',
    "chart": '<path d="M12 12v76h76M26 70l18-20 14 10 26-34M68 26h16v16"/>',
    "drop": '<path d="M12 12v76h76M26 28l18 20 14-10 26 32M84 54v16H68"/>',
    "phone": '<rect x="28" y="8" width="44" height="84" rx="9"/><path d="M44 80h12"/>',
    "page": '<path d="M22 8h38l20 20v64H22zM60 8v20h20M36 46h30M36 60h30M36 74h18"/>',
    "pen": '<path d="M14 86l5-22L68 15l17 17-49 49zM58 25l17 17"/>',
    "chat": '<path d="M12 18h76v52H46L28 88V70H12zM30 38h40M30 52h24"/>',
    "plant": '<path d="M50 90V44M50 62C24 62 18 46 18 32c22 0 32 10 32 30zM50 48c0-22 12-32 32-32 0 20-10 32-32 32zM30 90h40"/>',
    "target": '<circle cx="50" cy="50" r="38"/><circle cx="50" cy="50" r="21"/><circle cx="50" cy="50" r="4"/>',
    "shield": '<path d="M50 10 84 22v26c0 22-14 34-34 42-20-8-34-20-34-42V22zM35 50l11 11 20-22"/>',
    "umbrella": '<path d="M10 52c4-50 76-50 80 0zM50 14V8M50 52v28c0 14 18 14 18 0"/>',
    "gear": '<circle cx="50" cy="50" r="13"/><path d="M50 10v14M50 76v14M10 50h14M76 50h14M22 22l10 10M68 68l10 10M78 22 68 32M32 68 22 78"/><circle cx="50" cy="50" r="27"/>',
    "mountain": '<path d="M8 84 38 30l16 26 10-14 28 42zM38 30V10l16 7-16 7"/>',
    "check": '<path d="M16 54l24 24 46-52"/>',
    "cross": '<path d="M22 22l56 56M78 22 22 78"/>',
    "car": more.CAR,
    "question": '<path d="M32 34c0-28 40-26 38 0-2 14-20 14-20 32M50 82v2"/>',
}


# ---------- small helpers ----------
def rgb(c):
    v = cards._rgb(c)
    if v is None:
        raise ValueError(f"the accent must be a colour like #2F6BFF (got {c})")
    return v


def ground_colour(accent):
    """The accent, darkened until white captions read on it."""
    out = cards.readable(accent, "#FFFFFF")
    return accent if out.startswith("var") else out


def grain():
    """A small tile of paper grain, the same every time."""
    import numpy as np
    from PIL import Image, ImageFilter
    a = np.random.default_rng(7).normal(0, 1, (360, 360))
    grey = Image.fromarray(np.clip(a * 40 + 128, 0, 255).astype("uint8"))
    soft = (np.asarray(grey.filter(ImageFilter.GaussianBlur(1.1))).astype(float) - 128) / 40
    v = a * .5 + soft * 2.4
    alpha = np.clip(np.abs(v) * 70, 0, 190).astype("uint8")
    tile = np.dstack([np.where(v > 0, 255, 0).astype("uint8")] * 3 + [alpha])
    return data_uri(Image.fromarray(tile, "RGBA"), "PNG")


def data_uri(im, kind="JPEG"):
    b = io.BytesIO()
    im.save(b, kind, **({"quality": 90} if kind == "JPEG" else {}))
    return f"data:image/{kind.lower()};base64," + base64.b64encode(b.getvalue()).decode()


def picture(path, size, accent=None):
    """An image cropped to size; with an accent, its greys run from near black through the accent to white."""
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    im = ImageOps.fit(im, (round(size[0] * 1.5), round(size[1] * 1.5)), Image.LANCZOS)
    if accent:
        im = ImageOps.colorize(ImageOps.autocontrast(im.convert("L"), 1), DARK, WHITE, mid=accent, midpoint=120)
    return data_uri(im)


# ---------- the scene list ----------
def read(spec):
    spec = {"scenes": spec} if isinstance(spec, list) else dict(spec)
    out = []
    for s in spec.get("scenes") or []:
        items = [dict(zip(("text", "on", "icon"), i)) if isinstance(i, list) else dict(i) for i in s.get("items", [])]
        out.append({**s, "items": items})
    return {**spec, "scenes": out}


def problems(spec, folder):
    """What is wrong with the list itself, before any timing."""
    out = []
    if not spec["scenes"]:
        return ["the list has no scenes"]
    for n, s in enumerate(spec["scenes"], 1):
        say = lambda t: out.append(f"scene {n}: {t}")
        if s.get("cta"):
            if n < len(spec["scenes"]):
                say("the call to action goes last")
            continue
        d, items = s.get("draw"), s["items"]
        if d not in COUNT:
            say(f'"draw" is one of {", ".join(COUNT)}'); continue
        lo, hi = COUNT[d]
        if not lo <= len(items) <= hi:
            say(f"{d} takes {lo if lo == hi else f'{lo} to {hi}'} items (there are {len(items)})")
        if not s.get("start") or not s.get("end"):
            say('needs "start" and "end"')
        if s.get("ground", "accent") not in GROUNDS:
            say(f'"ground" is one of {", ".join(GROUNDS)}')
        if d == "balance" and s.get("heavy") not in (1, 2):
            say('say which side wins: "heavy": 1 or 2')
        for i in items:
            if not i.get("on"):
                say(f'"{i.get("text", "an item")}" needs "on": the words it lands on')
            if i.get("icon") and i["icon"] not in ICONS:
                say(f'no drawing called {i["icon"]!r}: {", ".join(ICONS)}')
            if i.get("image") and not (folder / i["image"]).is_file():
                say(f'image not found: {i["image"]}')
            if d in ("photos", "page") and not i.get("image") and not (d == "page" and i is not items[0]):
                say(f'{d} needs an "image" (the client\'s own, licensed or original)')
            if d == "picture" and not (i.get("image") or i.get("icon")):
                say('picture needs an "icon" or an "image"')
            if d not in ("photos", "page", "picture", "detail") and not i.get("text") and not (d == "gather" and i.get("image")):
                say("every item needs its words")
            if d == "page" and i.get("focus") and not (len(i["focus"]) == 4 and all(0 <= x <= 1 for x in i["focus"])
                                                       and i["focus"][2] and i["focus"][3]):
                say('"focus" is [left, top, width, height] as fractions of the page')
        more.problems(s, say)
        if d == "gather":
            if len(pictures(spec["scenes"][:n - 1])) < 2:
                say("gather brings back pictures shown before: there are fewer than 2")
            if any(not x.get("cta") for x in spec["scenes"][n:]):
                say("gather is the ending: only the call to action may follow it")
    every = [i for s in spec["scenes"] for i in s["items"]]
    if sum(bool(i.get("act")) for i in every) > 2:
        out.append('at most 2 words per short may act out what they say ("act")')
    if sum(bool(i.get("form")) for i in every) > 1:
        out.append('words form out of dots once per short at most ("form")')
    p = spec.get("progress")
    if p and (p.get("style", "dots") not in ("dots", "count", "bar") or not 2 <= len(p.get("steps") or []) <= 7):
        out.append('"progress" needs a "style" (dots, count, bar) and 2 to 7 "steps": the phrase each one starts on')
    return out


def pictures(scenes):
    """The different drawings and images shown in these scenes, in order."""
    out = []
    for i in (i for s in scenes for i in s["items"]):
        key = i.get("image") or i.get("icon")
        if key and key not in [o.get("image") or o.get("icon") for o in out]:
            out.append({k: i[k] for k in ("image", "icon") if i.get(k)})
    return out


def timed(words, spec, cta=None):
    """The scenes with their seconds: a, b, each item's "said", and carry. Raises ValueError."""
    end, out = float(words[-1]["end"]) + 0.3, []
    for n, s in enumerate(spec["scenes"], 1):
        if s.get("cta"):
            a = max(0.0, end - 3.0)
            s = {**s, "draw": "words", "items": [{"text": cta or s["cta"], "said": a + 0.45}]}
            b = end
        else:
            (a, b), = cards.windows(words, [{"start": s["start"], "end": s["end"]}])
            a = max(0.0, a)
            items = [{**i, "said": cards.time_of(words, i["on"], a)} for i in s["items"]]
            if [i["said"] for i in items] != sorted(i["said"] for i in items):
                raise ValueError(f"scene {n}: put the items in the order they are said")
            s = {**s, "items": items}
            if s.get("fade"):
                s["fade_at"] = round(cards.time_of(words, s["fade"], items[-1]["said"]), 3)
        out.append({**s, "n": n, "a": round(a, 3), "b": round(b, 3), "ground": s.get("ground", "accent"),
                    "stays": b >= end - 0.01})
    for p, s in zip(out, out[1:]):
        if s["a"] < p["a"] + 0.5 or p["items"][-1]["said"] > s["a"] + 0.1:
            raise ValueError(f"scene {s['n']} starts before scene {p['n']} has finished")
        if p["b"] > s["a"] - TOUCH:                      # they touch: one hands over to the next
            p["b"], p["stays"], s["carry"] = s["a"], False, True
    for s in out:
        if s.get("enter") and (s["enter"] != "light" or not s.get("carry")):
            raise ValueError(f'scene {s["n"]}: "enter": "light" needs a scene right before it: the light never crosses the talker')
        last = s["items"][-1]["said"]
        if s["draw"] == "deck" and not s["stays"]:
            last += more.CLOSE_S
        if s["draw"] == "detail":
            last += 0.3                                  # the note lands a moment after the lens
        if s.get("fade_at"):
            last = max(last, s["fade_at"])
        if s["b"] - s["a"] < cards.MIN_ON_SCREEN - 0.01:
            raise ValueError(f"scene {s['n']} is on screen {s['b'] - s['a']:.2f} s: {cards.MIN_ON_SCREEN:g} s at least. "
                             "End it later, or join it with the scene next to it")
        if last > s["b"]:
            raise ValueError(f"scene {s['n']}: an item is said after the scene has ended")
        if not s["stays"] and s["b"] - cards.exit_seconds() - last < cards.LAST_LINE_S - 0.005:
            raise ValueError(f"scene {s['n']}: its last words need {cards.LAST_LINE_S:g} s after they land: end it at "
                             f"{last + cards.LAST_LINE_S + cards.exit_seconds():.2f} s or later")
    return out


# ---------- drawing: every scene becomes shapes, drawings and labels at fixed places ----------
def draw(s, area, accent, folder, words=(), earlier=()):
    """The page's data for one scene. area = (top, bottom, left, right) px clear of the captions and the apps."""
    y0, y1, x0, x1 = area
    if s["ground"] == "paper":                                            # a margin inside the sheet
        x0, x1 = x0 + 34, x1 - 34
    H, W, cx, cy = y1 - y0, x1 - x0, (x0 + x1) / 2, (y0 + y1) / 2
    d, items = s["draw"], s["items"]
    on_accent = s["ground"] == "accent"
    fill = WHITE if on_accent else accent                                 # the shapes, and what is drawn on them
    pale = cards.contrast(WHITE, accent) < 2.2
    mark = "#%02X%02X%02X" % tuple(rgb(ground_colour("#%02X%02X%02X" % tuple(accent)))) if on_accent else ("#0E0F14" if pale else "#FFFFFF")
    at = [round(max(s["a"] + 0.05, i["said"] - 0.3), 3) for i in items]
    out, links, extra = [], [], {}

    def shape(x, y, w, h, r, **k):
        return {"x": round(x, 1), "y": round(y, 1), "w": round(w, 1), "h": round(h, 1), "r": r, "fill": fill, **k}

    def label(text, x, y, w, h, px, cls="", **k):
        kind = "key" if "key" in cls else "lead" if "lead" in cls else ""
        return {"text": text, "x": round(x, 1), "y": round(y, 1), "w": round(w, 1), "h": round(h, 1), "px": int(px),
                "min": min(int(px), MIN_PX[kind]), "cls": cls, **k}

    def icon(i, j, x, y, w):
        """The drawing on a node: its icon, else its number in the order."""
        body = f'<svg viewBox="0 0 100 100">{ICONS[i["icon"]]}</svg>' if i.get("icon") else \
            f'<span style="font-weight:900;font-size:{round(w * .42)}px;letter-spacing:-.04em">{j + 1}</span>'
        return {"x": round(x, 1), "y": round(y, 1), "w": round(w, 1), "h": round(w, 1), "color": mark, "html": body}

    if d == "words":
        big = min(230, H * .3)
        leads = items[:-1]
        lines = 1 if len(items[-1]["text"]) * big * .56 <= W else 2
        deep = big * (.96 * lines + .06)
        tall = deep + len(leads) * 88
        y = cy - tall / 2
        for i, t in zip(leads, at):
            out.append({"at": t, "label": label(i["text"], x0, y, W, 84, 70, "c lead")}); y += 88
        k = label(items[-1]["text"], x0, y, W, deep, big, "c key")
        # a short bar under the key words: the shape this scene hands on
        out.append({"at": at[-1], "label": k, "shape": shape(cx - 70, min(y1 - 14, y + deep + 34), 140, 12, 6)})
    elif d == "picture":
        i, text = items[0], items[0].get("text")
        size = min(W * .82, H - (210 if text else 20))
        y = cy - (size + (190 if text else 0)) / 2
        x = cx - size / 2
        it = {"at": at[0]}
        if i.get("image"):
            src = picture(folder / i["image"], (size, size), accent if i.get("tint", True) else None)
            it.update(photo=True, shape=shape(x, y, size, size, 40),
                      art={"x": x, "y": y, "w": size, "h": size, "r": 40, "color": mark, "html": f'<img src="{src}">'})
        else:
            it.update(shape=shape(x, y, size, size, round(size / 2)), art=icon(i, 0, x, y, size))
        if text:
            it["label"] = label(text, x0, y + size + 34, W, 156, 92, "c key")
        out.append(it)
    elif d in ("flow", "timeline"):
        n, step = len(items), min(H / len(items), 330)
        r = min(step * .34, 100) if d == "flow" else 26
        lane = x0 + (r if d == "flow" else 60)
        top = cy - step * n / 2 + step / 2
        for j, (i, t) in enumerate(zip(items, at)):
            y = top + j * step
            it = {"at": t, "shape": shape(lane - r, y - r, 2 * r, 2 * r, round(r))}
            if d == "flow":
                it["art"] = icon(i, j, lane - r, y - r, 2 * r)
            tx = lane + r + 44
            it["label"] = label(i["text"], tx, y - step * .42, x1 - tx, step * .84, min(88, step * .34), "")
            out.append(it)
            if j:
                a, b = y - step + r + 16, y - r - 16
                head = f" M {lane - 17} {b - 19} L {lane} {b} L {lane + 17} {b - 19}" if d == "flow" else ""
                links.append({"d": f"M {lane} {a:.1f} L {lane} {b:.1f}{head}", "at": round(t - 0.12, 3)})
    elif d == "overlap":
        r = min(W / 4.1, H * .3)
        y = cy - (90 if len(items) > 2 else 0)
        for j, (i, t) in enumerate(zip(items[:2], at)):
            side = -1 if j == 0 else 1
            x = cx + side * r * .62
            slide = {"dx": round(side * r * .4, 1), "at": at[2] if len(items) > 2 else round(at[1] + 0.45, 3)}
            out.append({"at": t, "slide": slide, "shape": shape(x - r, y - r, 2 * r, 2 * r, round(r), ring=True),
                        "label": label(i["text"], x - r * .42 + side * r * .4 - r * .2, y - r * .5, r * 1.14, r, 58, "c")})
        if len(items) > 2:
            ly = y + r + 90
            links.append({"d": f"M {cx} {y + 6} L {cx} {ly - 10}", "at": round(at[2] + 0.35, 3)})
            out.append({"at": at[2], "shape": shape(cx - 17, y - 17, 34, 34, 17),
                        "label": label(items[2]["text"], x0, ly, W, 150, 96, "c key", at=round(at[2] + 0.1, 3))})
    elif d == "triangle":
        r = min(100, H * .12)
        spots = [(cx, y0 + r + 10), (x0 + W * .82, y1 - r - 150), (x0 + W * .18, y1 - r - 150)]
        for j, (i, t, (x, y)) in enumerate(zip(items, at, spots)):
            w = W * .46 if j else W
            out.append({"at": t, "shape": shape(x - r, y - r, 2 * r, 2 * r, round(r)), "art": icon(i, j, x - r, y - r, 2 * r),
                        "label": label(i["text"], min(max(x - w / 2, x0), x1 - w), y + r + 14, w, 130, 62, "c")})
        def line(p, q, t):
            (ax, ay), (bx, by) = p, q
            ln = ((bx - ax) ** 2 + (by - ay) ** 2) ** .5
            ux, uy, g = (bx - ax) / ln, (by - ay) / ln, r + 20
            g1 = g + (150 if ay < by and ay == spots[0][1] else 0)           # start below the top label
            g2 = g + (150 if by < ay and by == spots[0][1] else 0)
            links.append({"d": f"M {ax + ux * g1:.1f} {ay + uy * g1:.1f} L {bx - ux * g2:.1f} {by - uy * g2:.1f}", "at": round(t, 3)})
        line(spots[0], spots[1], at[1] - .12); line(spots[1], spots[2], at[2] - .12); line(spots[2], spots[0], at[2] + .2)
    elif d == "balance":
        r, beam = min(115, H * .13), cy + 90
        xs = (x0 + W * .24, x0 + W * .76)
        for j, (i, t) in enumerate(zip(items, at)):
            out.append({"at": t, "onbeam": True, "shape": shape(xs[j] - r, beam - 2 * r - 12, 2 * r, 2 * r, round(r)),
                        "art": icon(i, j, xs[j] - r, beam - 2 * r - 12, 2 * r),
                        "label": label(i["text"], xs[j] - W * .23, beam - 2 * r - 172, W * .46, 140, 66, "c")})
        extra["beam"] = {"y": beam, "moves": [{"at": max(at[0], round(s["a"] + .55, 3)) if s.get("carry") else at[0], "deg": -5}, {"at": at[1], "deg": 5 if s["heavy"] == 2 else -9}] +
                         ([{"at": round(at[1] + .5, 3), "deg": 9}] if s["heavy"] == 2 else [])}
        links += [{"d": f"M {x0 + 30} {beam} L {x1 - 30} {beam}", "at": s["a"] + .1, "beam": True},
                  {"d": f"M {cx} {beam + 14} L {cx - 80} {beam + 190} L {cx + 80} {beam + 190} Z", "at": s["a"] + .15}]
    elif d == "photos":
        said = any(i.get("text") for i in items)
        h = min(H - (170 if said else 30), 900) * .94
        w = min(h * .8, W * .8)
        h = w / .8
        y = cy - (h + (150 if said else 0)) / 2
        for j, (i, t) in enumerate(zip(items, at)):
            dx, dy, tilt = [(0, 0, -3), (34, 14, 4), (-30, 22, -6), (22, -12, 2.5), (-12, 8, -1.5)][j]
            x = cx - w / 2 + dx
            src = picture(folder / i["image"], (w - 28, h - 28), accent if i.get("tint") else None)
            it = {"at": t, "tilt": tilt, "photo": True, "shape": {**shape(x, y + dy, w, h, 14), "fill": WHITE},
                  "art": {"x": x, "y": y + dy, "w": w, "h": h, "r": 14, "color": mark,
                          "html": f'<img src="{src}" style="padding:14px;border-radius:20px">'}}
            if i.get("text"):
                nxt = [a for a, q in zip(at[j + 1:], items[j + 1:]) if q.get("text")]
                it["label"] = label(i["text"], x0, y + h + 48, W, 110, 66, "c", **({"until": nxt[0]} if nxt else {}))
            out.append(it)
    elif d == "page":
        from PIL import Image
        with Image.open(folder / items[0]["image"]) as im:
            ratio = im.width / im.height
        w = min(W, H * ratio); h = w / ratio
        x, y = cx - w / 2, cy - h / 2
        src = picture(folder / items[0]["image"], (w, h), accent if items[0].get("tint") else None)
        it = {"at": at[0], "photo": True, "shape": {**shape(x, y, w, h, 10), "fill": WHITE},
              "art": {"x": x, "y": y, "w": w, "h": h, "r": 10, "color": mark}}
        f = items[-1].get("focus")
        body = f'<img src="{src}">'
        if f:
            when = round(at[-1] + (0 if len(items) > 1 else .7), 3)
            z = min(2.6, max(1.15, .86 / f[2]))
            mx, my = (f[0] + f[2] / 2) * w, (f[1] + f[3] / 2) * h
            keep = lambda v, size: min(0, max(size - size * z, v))           # the page always fills its frame
            it["zoom"] = {"at": when, "z": round(z, 3), "dx": round(keep(w / 2 - mx * z, w), 1), "dy": round(keep(h / 2 - my * z, h), 1)}
            body += (f'<div class="mk" style="position:absolute;left:{f[0] * 100:.2f}%;top:{f[1] * 100:.2f}%;width:{f[2] * 100:.2f}%;'
                     f'height:{f[3] * 100:.2f}%;"></div>')
            it["sweep"] = round(when + .55, 3)
        it["art"]["html"] = f'<div class="pg" style="position:absolute;inset:0;transform-origin:0 0">{body}</div>'
        out.append(it)
    else:
        hexa = "#%02X%02X%02X" % tuple(accent)
        o, l, extra = more.draw(s, SimpleNamespace(
            y0=y0, y1=y1, x0=x0, x1=x1, W=W, H=H, cx=cx, cy=cy, at=at, shape=shape, label=label, icon=icon, icons=ICONS, mark=mark,
            accent=hexa, rgb=accent, on_accent="#0E0F14" if pale else "#FFFFFF", folder=folder, picture=picture, keep=whole,
            words=words, earlier=list(earlier)))
        out += o; links += l
    dress(s, out, x0, W)
    last = extra.pop("hand_shape", None) or (out[extra["hand"]]["shape"] if "hand" in extra else next(i["shape"] for i in reversed(out) if i.get("shape")))
    tilt = next(i.get("tilt", 0) for i in reversed(out) if i.get("shape"))
    if d == "balance":                                    # the scale has tipped: hand the shape on from where it ended up
        tilt = extra["beam"]["moves"][-1]["deg"]
        t, px, py = math.radians(tilt), last["x"] + last["w"] / 2 - 540, last["y"] + last["h"] / 2 - extra["beam"]["y"]
        last = {**last, "x": round(540 + px * math.cos(t) - py * math.sin(t) - last["w"] / 2, 1),
                "y": round(extra["beam"]["y"] + px * math.sin(t) + py * math.cos(t) - last["h"] / 2, 1)}
    data = {"n": s["n"], "a": s["a"], "b": s["b"], "stays": s["stays"], "carry": bool(s.get("carry")), "ground": s["ground"],
            "cy": round(cy, 1), "items": out, "links": links, "out": {**last, "tilt": tilt},
            "film": s.get("finish") == "film", "light": s.get("enter") == "light", "backdrop": s.get("backdrop"), **extra}
    if s["ground"] == "paper":
        data["sheet"] = [y0 - 60, y1 + 26]
    return data


def whole(path, size):
    """A logo or drawing kept whole, transparency included."""
    from PIL import Image
    im = Image.open(path).convert("RGBA")
    im.thumbnail((size[0] * 2, size[1] * 2), Image.LANCZOS)
    return data_uri(im, "PNG")


def dress(s, out, x0, W):
    """Pen marks, acting words, a letter made of an object, words out of dots: added to the labels they belong to."""
    for i in s["items"]:
        lab = next((o for o in out if o.get("label") and o["label"]["text"] == i.get("text")), None)
        if not lab:
            continue
        L, said = lab["label"], i["said"]
        if i.get("mark"):
            L["mark"] = {"kind": i["mark"], "word": i.get("word") or i["text"], "at": round(said + .3, 3)}
            before = s["items"].index(i) - 1
            above = next((o for o in out if before >= 0 and o.get("label") and o["label"]["text"] == s["items"][before].get("text")), None)
            if i["mark"] == "circle" and s["draw"] == "words" and above:
                above["label"]["y"] -= 34                         # room for the pen
        if i.get("act"):
            L["act"] = {"kind": i["act"], "at": round(said + .15, 3)}
        if i.get("form"):
            L["form"] = {"from": round(max(s["a"], said - .9), 3), "land": round(said + .25, 3)}
        if i.get("object"):
            tall = i["object"].lower() in "il1"
            L["object"] = {"char": i["object"], "tall": tall, "at": round(said + .1, 3), "html": f'<svg viewBox="0 0 100 100">{ICONS[i["icon"]]}</svg>' if i.get("icon") else ""}
            if not tall:                                          # the ball itself is the shape that travels on
                lab["at"] = L["at"] = round(max(s["a"] + .05, said - .3), 3)
                lab["shape"]["ball"] = True


def areas(scenes, band, top=None):
    """Where each scene may draw: the bigger space above or below its captions."""
    out = []
    for s in scenes:
        c = band((s["a"], s["b"]))
        above = (top or TOP, min(c[0] - GAP, LOW) if c else 1200, 90, 990)
        below = (c[1] + GAP, LOW, 90, 870) if c else (0, 0, 90, 870)       # the apps' buttons run down the right there
        best = max((above, below), key=lambda a: (a[1] - a[0]) * (a[3] - a[2]))
        if best[1] - best[0] < 560:
            raise ValueError(f"scene {s['n']}: the captions leave no room for a picture here. This client's captions are fixed "
                             "mid-screen: use cards for this short, or ask to move the captions")
        out.append(best)
    return out


def hold_captions(proj, scenes, write=True):
    """During a scene the captions sit at one height low on the screen, so the picture gets the space above. Kept as a
    layer on the heights speakers.py chose (saved in the file as "talker"), so building again never adds up."""
    f, mp, lay = proj / "10_WORK" / "caption_preset.json", proj / "manifest.json", proj / "10_WORK" / "caption_layout.json"
    if not f.exists():
        return None
    L = json.loads(f.read_text())["layout"]
    if L.get("fixed"):
        return None
    m = json.loads(mp.read_text())
    cap = m.setdefault("stages", {}).setdefault("captions", {})
    now = json.loads(Path(cap["layout"]).read_text()) if cap.get("layout") and Path(cap["layout"]).exists() else {}
    if now:
        fps = now["meta"]["fps"]
    else:
        fps = rate(proj)
    base = now.get("talker") or now.get("segments") or [{"start_i": 0, "end_i": 10 ** 7, "safe_y_pct": L["y_percent_from_top"] / 100}]
    cuts = [(round(s["a"] * fps), round(s["b"] * fps) - 1 if not s["stays"] else 10 ** 7) for s in scenes]
    segs = []
    for g in base:
        i = g["start_i"]
        for a, b in cuts:
            if a > g["end_i"] or b < i:
                continue
            if a > i:
                segs.append({**g, "start_i": i, "end_i": a - 1})
            i = b + 1
        if i <= g["end_i"]:
            segs.append({**g, "start_i": i})
    near = lambda a, b: max([HOLD_Y / 100] + [g["safe_y_pct"] for g in base if g["start_i"] <= b + 1 and g["end_i"] >= a - 1])
    held = [near(a, b) for a, b in cuts]
    segs = sorted(segs + [{"start_i": a, "end_i": b, "safe_y_pct": y, "hold": True} for (a, b), y in zip(cuts, held)], key=lambda x: x["start_i"])
    lay.write_text(json.dumps({"meta": {"fps": fps}, "segments": segs, "talker": base}, indent=1))
    cap["layout"] = str(lay)
    mp.write_text(json.dumps(m, indent=2))
    return round(100 * max(held, default=HOLD_Y / 100), 1)


def speakers():
    import importlib.util
    sp = importlib.util.spec_from_file_location("sfs_speakers", HERE.parent / "scripts" / "speakers.py")
    m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
    return m


def rate(proj):
    import subprocess
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate", "-of",
                        "csv=p=0", str(speakers().framed_video(proj))], capture_output=True, text=True).stdout.strip().strip(",")
    n, d = (r or "30/1").split("/")
    return int(n) / int(d)


# ---------- over the talker: the headline and curved words ----------
def curve(c, heads):
    """An arc of words over the head. heads = [(x0, y0, x1, y1)] seen while it is up."""
    if not heads:
        raise ValueError(f'curved words "{c["text"]}": nobody is seen on screen there')
    hx0, hy0, hx1, hy1 = (f(h[i] for h in heads) for f, i in ((min, 0), (min, 1), (max, 2), (max, 3)))
    cx = (hx0 + hx1) / 2
    half = max(hx1 - cx, (hy1 - hy0) / 2)
    cy = hy0 + half
    for px in (104, 92, 80, 70):
        r = half + 36
        angle = len(c["text"]) * px * .6 / r / 2                              # half the arc the words take
        reach = (r + px) * (1 if angle > 1.57 else math.sin(angle))
        if angle <= 1.35 and cx - reach >= 54 and cx + reach <= 1026 and cy - r - px >= 224:
            return {"cx": round(cx, 1), "cy": round(cy, 1), "r": round(r, 1), "px": px}
    raise ValueError(f'curved words "{c["text"]}" don\'t fit around the head in this framing: use fewer letters, a wider '
                     "shot, or a card")


def heads_during(S, video, spans, fps=4):
    out = {k: [] for k in range(len(spans))}
    for i, img in enumerate(S.frames(video, fps)):
        hit = [k for k, (a, b) in enumerate(spans) if a <= i / fps <= b]
        if hit:
            found = [S.head_box(f) for f in S.main_faces(S.face_boxes(img))]
            for k in hit:
                out[k] += found
    return out


# ---------- rhythm ----------
def still_too_long(changes, end, limit=STILL_S):
    """[[from, to]] stretches with nothing new to see."""
    t = [0.0] + sorted(x for x in changes if 0 < x < end) + [end]
    return [[round(a, 2), round(b, 2)] for a, b in zip(t, t[1:]) if b - a > limit]


def changes(proj, scenes, curved, S):
    """Every moment the picture changes: cuts, zooms and B-roll while the talker shows, then scenes and their items."""
    out, m = [], json.loads((proj / "manifest.json").read_text())["stages"]
    under = S.shot_starts(S.framed_video(proj))
    for f in sorted((proj / "10_WORK" / "stages" / "zoom").glob("*.meta.json"), key=lambda p: p.stat().st_mtime)[-1:]:
        under += [z["start"] for z in ((json.loads(f.read_text()).get("meta") or {}).get("zoom") or {}).get("moves") or []]
    under += [t for c in (m.get("broll") or {}).get("clips", []) for t in (c["start"], c["end"])]
    out += [t for t in under if not any(s["a"] <= t < s["b"] for s in scenes)]
    for s in scenes:
        out += [s["a"], s["b"]] + [i["said"] for i in s["items"]]
    out += [t for s in scenes for t in moments(s)]
    return out + [t for c in curved for t in (c["a"], c["b"])]


def moments(s):
    """What moves in a scene besides its items: pen marks, acting words, the worse side fading, a deck closing."""
    out = [i["said"] + .3 for i in s["items"] if i.get("mark")] + [i["said"] + .15 for i in s["items"] if i.get("act")]
    if s["draw"] == "compare":
        out.append(s.get("fade_at") or min(s["items"][1]["said"] + 1.2, s["b"] - 1.2))
    if s["draw"] == "deck" and not s["stays"]:
        out.append(s["b"] - .38 - more.CLOSE_S)
    return [round(t, 3) for t in out]


def events(scenes, curved, headline):
    """For ui_sounds.py: a sound as each scene opens, each item lands and the screen goes back to the talker."""
    ev, ex = [], cards.exit_seconds()
    if headline:
        ev += [{"kind": "card_in", "t": 0.0, "card": "headline"}, {"kind": "card_out", "t": round(headline["b"] - ex, 3), "card": "headline"}]
    for s in scenes:
        ev.append({"kind": "card_in", "t": s["a"], "card": s["n"]})
        ev += [{"kind": "line_in", "t": round(max(s["a"], i["said"] - .3), 3), "card": s["n"], "line": j} for j, i in enumerate(s["items"], 1)]
        ev += [{"kind": "line_in", "t": t, "card": s["n"], "line": "move"} for t in moments(s)]
        nxt = next((x for x in scenes if x["n"] == s["n"] + 1), None)
        if not s["stays"] and not (nxt and nxt.get("carry")):
            ev.append({"kind": "card_out", "t": round(s["b"] - ex, 3), "card": s["n"]})
    for k, c in enumerate(curved, 1):
        ev += [{"kind": "card_in", "t": c["a"], "card": f"curved {k}"}, {"kind": "card_out", "t": round(c["b"] - ex, 3), "card": f"curved {k}"}]
    return sorted(ev, key=lambda e: e["t"])


def wording(words, scenes):
    heard, out = " ".join(w["word"] for w in words), []
    for s in scenes:
        for i in s["items"] if not s.get("cta") else []:
            if i.get("text"):
                more = [f"{x:g} isn't said in the short" for x in onscreen_copy.unheard(i["text"], heard)]
                out += [{"scene": s["n"], "text": i["text"], "look_again": x} for x in onscreen_copy.notes(i["text"], 5) + more]
    return out


def marker(words, p):
    """The small "where are we" marker: seconds each step starts on, and when it goes."""
    at, t = [], 0.0
    for q in p["steps"]:
        t = cards.time_of(words, q, t); at.append(round(t, 3)); t += .01
    end = p.get("end", "end")
    stop = float(words[-1]["end"]) + .3
    b = stop if end == "end" else min(stop, at[-1] + float(end[1:]) if str(end).startswith("+") else cards.time_of(words, end, at[-1]))
    return {"style": p.get("style", "dots"), "at": at, "a": max(0.0, round(at[0] - .35, 3)), "b": round(b, 3), "stays": b >= stop - .01}


def with_cards(proj, words, listed, scenes, style, saved, client):
    """Ordinary cards over the talker, on the same page: (the cards page, windows, events)."""
    if any(c.get("cta") for c in listed):
        no = onscreen_copy.cta_problem(next(c["cta"] for c in listed if c.get("cta")), saved, client) if client else \
            ('"cta": true uses the client\'s saved call to action: add --client' if any(c.get("cta") is True for c in listed) else None)
        if no:
            raise ValueError(no)
        listed = [{**c, "cta": saved or c["cta"]} if c.get("cta") else c for c in listed]
    spec = cards.expand(words, listed)
    for c, (a, b) in zip(spec, cards.windows(words, spec)):      # "until" the phrase a scene opens on: the scene comes in a little early
        over = next((s["a"] for s in scenes if a < s["a"] < b <= s["a"] + .6), None)
        if over is not None:
            c["end"] = over
    wins = cards.windows(words, spec)
    no = cards.cta_problem(words, spec)
    if no:
        raise ValueError(no)
    for k, (a, b) in enumerate(wins, 1):
        if b - a < cards.MIN_ON_SCREEN:
            raise ValueError(f"card {k} is on screen {b - a:.2f} s: {cards.MIN_ON_SCREEN:g} s at least")
        if any(a < s["b"] - .05 and b > s["a"] + .05 for s in scenes):
            raise ValueError(f"card {k} is up during a full-screen scene: cards go between the scenes")
    if cards.rushed(words, spec):
        raise ValueError(f"a card's last line must stay {cards.LAST_LINE_S:g} s after it lands: {cards.rushed(words, spec)}")
    theme, px = dict(style.get("theme") or {}), style.get("line_px") or 50
    where = cards.place(proj, words, spec, wins, px, theme)
    if where.get("error"):
        raise ValueError(f'{where["error"]}: {where["fix"]}')
    page = cards.build_html(words, spec, (where.get("tops") or [1225])[0], where.get("line_px", px), theme, where.get("tops"))
    return page, wins, [{**e, "card": f"card {e['card']}"} for e in cards.events(words, spec)]


def build_html(data, accent, flat=False):
    body = json.dumps({**data, "flat": flat}).replace("</", "<\\/")
    page = TEMPLATE.read_text().replace("{{FONT_DIR}}", FONT_DIR.as_uri()).replace("{{SERIF_DIR}}", (HERE / "fonts").as_uri())
    page = page.replace("--accent: #2F6BFF;", f"--accent: {accent};").replace("--ground: #2F6BFF;", f"--ground: {ground_colour(accent)};")
    return page.replace("{{GRAIN}}", grain()).replace("{{DATA}}", body)


def too_small(page):
    """Labels that only fit below a size people can read on a phone, measured in the graphics renderer."""
    from playwright.sync_api import sync_playwright
    import browser
    with sync_playwright() as p:
        b = browser.launch(p, args=["--allow-file-access-from-files"])
        pg = b.new_page(viewport={"width": 1080, "height": 1920})
        pg.goto(page.as_uri()); pg.wait_for_function("window.FONTS_READY===true", timeout=15000)
        out = pg.evaluate("window.SMALL"); b.close()
    return out


def make(proj, raw, folder, client=None, accent=None, flat=False):
    """Build everything. Returns the report; raises ValueError with what to change."""
    spec = read(raw)
    bad = problems(spec, folder)
    if bad:
        raise ValueError("; ".join(bad))
    prof = cards.profile_module()
    style = cards.saved_style(client) if client else {}
    accent = accent or (style.get("theme") or {}).get("--accent") or "#2F6BFF"
    col = rgb(accent)
    flat = flat or bool(client and ((prof.load(client) or {}).get("graphics") or {}).get("flat_backgrounds"))
    saved = prof.wording(client).get("cta") if client else None
    for s in spec["scenes"]:
        if s.get("cta"):
            if client:
                no = onscreen_copy.cta_problem(s["cta"], saved, client)
                if no:
                    raise ValueError(no)
            elif s["cta"] is True:
                raise ValueError('"cta": true uses the client\'s saved call to action: add --client')
    words = json.loads((proj / "10_WORK" / "words_cut.json").read_text())["words"]
    scenes = timed(words, spec, saved)
    S, end = speakers(), float(words[-1]["end"]) + 0.3
    head, curved = None, []
    prog = marker(words, spec["progress"]) if spec.get("progress") else None
    if spec.get("cards") and spec.get("headline"):
        raise ValueError("put the headline in the cards list or at the top, not both")
    if style.get("preset") == "editorial-light":
        style = {}
    if spec.get("headline"):
        h = spec["headline"]
        no = onscreen_copy.headline_problem(h.get("text", ""), h.get("from", ""))
        if no:
            raise ValueError(no)
        cards.time_of(words, h["from"])
        head = {"text": h["text"], "b": 3.0}
    for c in spec.get("curved") or []:
        (a, b), = cards.windows(words, [{"start": c["start"], "end": c.get("end", "+2")}])
        a = max(0.0, a)
        if any(a < s["b"] and b > s["a"] for s in scenes) or (head and a < head["b"]):
            raise ValueError(f'curved words "{c["text"]}" need the talker on screen by themselves: not during a scene or the headline')
        curved.append({"text": c["text"], "a": round(a, 3), "b": round(b, 3)})
    if head and scenes[0]["a"] < head["b"]:
        raise ValueError(f"the headline is up until {head['b']:g} s: start the first scene after it, or leave the headline off")
    if head or curved:
        video = S.framed_video(proj)
        if not video.exists():
            raise ValueError("render the picture first: engine.py <clip project> --to zoom")
        seen = heads_during(S, video, [(c["a"], c["b"]) for c in curved] + ([(0, 3.0)] if head else []))
        for k, c in enumerate(curved):
            c.update(curve(c, seen[k]))
        if head:
            top = min((h[1] for h in seen[len(curved)]), default=1920)
            if top < cards.HEAD_TOP + 190:
                raise ValueError("there is no free space above the head for the headline in this framing: leave it off")
            head["top"] = cards.HEAD_TOP
    held = hold_captions(proj, scenes)
    room = areas(scenes, lambda span: S.caption_band(proj, span), TOP + 70 if prog else None)
    over = with_cards(proj, words, spec["cards"], scenes, {**style, "theme": {**(style.get("theme") or {}), "--accent": accent}}, saved, client) \
        if spec.get("cards") else None
    data = {"scenes": [draw(s, a, col, folder, words, pictures(spec["scenes"][:k])) for k, (s, a) in enumerate(zip(scenes, room))],
            "headline": head, "curved": curved, "progress": prog, "cards": over[0] if over else None}
    out = proj / "10_WORK" / "motion"
    out.mkdir(parents=True, exist_ok=True)
    page = out / "anim.html"
    page.write_text(build_html(data, accent, flat))
    small = too_small(page)
    if small:
        raise ValueError("too long to read on a phone: " + ", ".join(f'"{x["text"]}" (scene {x["scene"]})' for x in small) + ". Use fewer words")
    old = out / "cards.json"                     # an earlier card list no longer matches this page
    if old.exists():
        old.replace(out / "cards_before_explainer.json")
    (out / "explainer.json").write_text(json.dumps(raw, indent=1))
    full = [[s["a"], s["b"] if not s["stays"] else 1e6] for s in scenes]
    (out / "events.json").write_text(json.dumps({"events": sorted(events(scenes, curved, head) + (over[2] if over else []), key=lambda e: e["t"]), "full_screen": full}, indent=1))
    mp = proj / "manifest.json"
    m = json.loads(mp.read_text())
    m["stages"]["mograph"] = {"html": str(page)}
    mp.write_text(json.dumps(m, indent=2))
    away = sum(min(s["b"], end) - s["a"] for s in scenes) / end
    r = {"html": str(page), "scenes": [[s["draw"], s["a"], s["b"]] for s in scenes], "captions_during_scenes": held,
         "talker_off_screen": f"{away:.0%}"}
    still = still_too_long(changes(proj, scenes, curved, S) + [e["t"] for e in (over[2] if over else [])], end)
    if still:
        r["still_too_long"] = still
        r["fix_still"] = "something should change about every 1.5 to 2.5 s: land an item there, add a zoom or B-roll, or start the scene earlier"
    if away > AWAY:
        r["look_again"] = "the talker is off screen for most of the short: give one scene back to them"
    look = wording(words, scenes)
    return {**r, **({"wording": look} if look else {})}


def main():
    if sys.argv[1:] == ["icons"]:
        print(" ".join(ICONS)); return 0
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path); ap.add_argument("scenes", type=Path)
    ap.add_argument("--client"); ap.add_argument("--accent")
    ap.add_argument("--flat", action="store_true", help="plain colour behind the scenes (default: the profile's graphics.flat_backgrounds)")
    a = ap.parse_args()
    try:
        print(json.dumps(make(a.project.resolve(), json.loads(a.scenes.read_text()), a.scenes.resolve().parent, a.client, a.accent, a.flat)))
    except ValueError as e:
        print(json.dumps({"error": str(e)})); return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
