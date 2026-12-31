"""Short-Form Studio — the picture scenes of explainer.py that need more than shapes and arrows. Not run by itself.

  screen   a spoken line inside a familiar thing: "as": search | comment | message | newspaper. Original artwork, no logos
  detail   a picture, then one spot of it: item 2 has "spot": [x, y] (fractions) and a short note. "look": lens | push
  compare  the same thing twice, one difference; the worse side ("worse": 1 | 2) fades at "fade" (a phrase; default soon after)
  number   a spoken figure counts up: text "1,300", "unit": "cars"; "crowd": true shows it as that many drawings
  deck     a spoken list dealt from one stack of cards, which closes again at the end
  gather   last: the pictures shown before come back together over one last word (or the client's own logo as "image")
"""
import math, re

DRAWS = {"screen": (1, 1), "detail": (2, 2), "compare": (2, 2), "number": (1, 1), "deck": (2, 5), "gather": (1, 1)}
SCREENS = ("search", "comment", "message", "newspaper")
ACTS = ("bounce", "glitch", "flip", "fill", "stretch", "shake", "grow", "drop", "spin")
MARKS = ("circle", "highlight", "strike")
CLOSE_S = 0.55                          # a deck needs this long to close
CROWD_MAX = 80                          # drawings on screen at most; above that one stands for several
WHITE, INK, GREY = [255, 255, 255], "#0E0F14", "#C9CBD3"
CAR = '<path d="M10 66V50l12-4 10-18h34l12 18 12 4v16zM22 46h56"/><circle cx="29" cy="68" r="8"/><circle cx="71" cy="68" r="8"/>'


def problems(s, say):
    """What is wrong with the extras of one scene."""
    d, items = s.get("draw"), s["items"]
    for i in items:
        if i.get("mark") and i["mark"] not in MARKS:
            say(f'"mark" is one of {", ".join(MARKS)}')
        if i.get("mark") and i.get("word") and i["word"].lower() not in str(i.get("text", "")).lower():
            say(f'"{i["word"]}" isn\'t in "{i.get("text")}"')
        if i.get("act") and i["act"] not in ACTS:
            say(f'"act" is one of {", ".join(ACTS)}')
        if i.get("object") and (d != "words" or i is not items[-1] or not re.search("[o0il1]", i["object"], re.I) or len(i["object"]) != 1
                                or i["object"].lower() not in str(i.get("text", "")).lower()):
            say('"object" replaces one o, 0, i, l or 1 of the key words of a words scene')
        if i.get("form") and (d != "words" or i is not items[-1]):
            say('"form": "dots" is for the key words of a words scene')
        if sum(bool(i.get(k)) for k in ("act", "form", "object")) > 1:
            say('one of "act", "form" and "object" at a time')
    if sum(bool(i.get("mark")) for i in items) > 1:
        say("one pen mark per scene: the key word")
    if s.get("finish") and (s["finish"] != "film" or d not in ("picture", "photos", "page", "detail") or not any(i.get("image") for i in items)):
        say('"finish": "film" is for old pictures only (picture, photos, page, detail with an image)')
    if s.get("backdrop") and len(str(s["backdrop"])) > 14:
        say('"backdrop" is one short word')
    if d == "screen" and s.get("as") not in SCREENS:
        say(f'"as" is one of {", ".join(SCREENS)}')
    if d == "detail":
        spot = items[-1].get("spot") if items else None
        if not (items and items[0].get("image")):
            say('detail needs an "image"')
        if not (isinstance(spot, list) and len(spot) == 2 and all(0 <= x <= 1 for x in spot)) or not items[-1].get("text"):
            say('its second item needs "spot": [x, y] as fractions of the picture, and a short note')
    if d == "compare":
        if s.get("worse") not in (1, 2):
            say('say which side is worse: "worse": 1 or 2')
        if not all(i.get("icon") or i.get("image") for i in items):
            say('compare shows the same thing twice: an "icon" or "image" on both sides')
    if d == "number" and items and not re.search(r"\d", str(items[0].get("text", ""))):
        say("number needs a figure")
    if d == "number" and s.get("crowd") and not (items and items[0].get("icon")):
        say('a crowd needs an "icon": what is being counted')


def typed(text, words, said):
    """Seconds at which each word of a line appears: on the voice where it is said word for word, else evenly."""
    norm = lambda w: re.sub(r"[^a-z0-9$%']", "", w.lower())
    mine, i = text.split(), next((k for k, w in enumerate(words) if w["start"] >= said - .01), 0)
    out = []
    for w in mine:
        j = next((k for k in range(i, min(i + 3, len(words))) if norm(words[k]["word"]) == norm(w)), None)
        if j is None:
            return [round(said + .28 * n, 3) for n in range(len(mine))]
        out.append(round(float(words[j]["start"]), 3)); i = j + 1
    return out


def count(value):
    """(drawings, how many each stands for) for a crowd."""
    each = 1
    while value / each > CROWD_MAX:
        each *= 10 if str(each)[0] == "1" and value / (each * 10) >= 8 else 5 if str(each)[0] == "1" else 2
    return max(1, round(value / each)), each


def draw(s, c):
    """(items, links, extra) for one scene. c: the helpers and measures explainer.draw() uses."""
    d, items, at, W, H, cx, cy, x0, x1, y0, y1 = s["draw"], s["items"], c.at, c.W, c.H, c.cx, c.cy, c.x0, c.x1, c.y0, c.y1
    out, links, extra = [], [], {}
    white = lambda *a, **k: {**c.shape(*a, **k), "fill": WHITE}
    svg = lambda name, style: f'<svg viewBox="0 0 100 100" style="{style}">{c.icons[name]}</svg>'

    if d == "screen":
        i, kind, t, first = items[0], s["as"], items[0]["text"], round(s["a"] + .1, 3)
        bar = lambda x, y, w, h=16: f'<i style="position:absolute;left:{x}px;top:{y}px;width:{w}px;height:{h}px;border-radius:9px;background:{GREY}"></i>'
        rows = 1 if len(t) <= 22 else 2 if len(t) <= 46 else 3
        if kind == "search":
            h = 100 + 74 * rows
            y = cy - h / 2 - 60
            html = f'<div style="position:absolute;left:38px;top:{h / 2 - 34}px;width:68px;height:68px;color:{c.accent}">' + \
                   '<svg viewBox="0 0 100 100" style="width:68px;height:68px;stroke-width:9"><circle cx="42" cy="42" r="28"/><path d="M63 63l25 25"/></svg></div>'
            box, text = white(x0, y, W, h, 70), (x0 + 130, y + 16, W - 180, h - 32, 66, "")
            for k, w in enumerate((.62, .48, .7)):               # what a search box would suggest, left blank
                out.append({"at": round(first + .25 + k * .1, 3), "shape": {**c.shape(x0 + 60, y + h + 44 + k * 58, W * w, 20, 10), "ghost": True}})
        elif kind == "message":
            h = 80 + 82 * rows
            y = cy - h / 2
            html, box, text = "", white(x0, y, W - 70, h, 64), (x0 + 54, y + 20, W - 178, h - 40, 70, "")
        elif kind == "comment":
            h = 260 + 80 * rows
            y = cy - h / 2
            html = (f'<div style="position:absolute;left:44px;top:40px;width:96px;height:96px;border-radius:50%;background:{c.accent};color:#fff;'
                    f'display:grid;place-items:center">{svg("person", "width:60px;height:60px")}</div>' + bar(164, 62, 230, 20) + bar(164, 100, 130) +
                    f'<div style="position:absolute;left:46px;bottom:34px;color:{c.accent}">{svg("heart", "width:52px;height:52px;stroke-width:8")}</div>' + bar(116, h - 68, 90))
            box, text = white(x0, y, W, h, 44), (x0 + 48, y + 158, W - 96, 80 * rows, 68, "")
        else:
            h = min(H, 900)
            y = cy - h / 2
            cols = "".join(bar(44 + k * (W - 88 + 30) / 3, 40 + 150 + 118 * (rows + 1) + n * 34, (W - 88 - 60) / 3 * (1 if (n + k) % 5 else .6), 12)
                           for k in range(3) for n in range(max(3, int((h - 230 - 118 * (rows + 1)) / 34))))
            html = ('<div style="position:absolute;left:44px;right:44px;top:34px;text-align:center;font-family:var(--serif);font-style:italic;'
                    f'font-size:74px;line-height:1.1;color:{INK};border-bottom:6px double {INK};padding-bottom:18px">The Morning Page</div>' + cols)
            box = {**white(x0, y, W, h, 6), "fill": [246, 243, 235]}
            text = (x0 + 44, y + 160, W - 88, 118 * (rows + 1), 112, "c key")
        art = {"x": box["x"], "y": box["y"], "w": box["w"], "h": box["h"], "r": box["r"], "color": c.accent, "html": html}
        lab = c.label(t, *text, color=INK, typed=typed(t, c.words, i["said"]), caret=kind in ("search", "message"))
        out.insert(0, {"at": first, "photo": True, "shape": box, "art": art, "label": {**lab, "at": first, "min": min(lab["min"], 50)}})
    elif d == "detail":
        i, n = items
        from PIL import Image
        with Image.open(c.folder / i["image"]) as im:
            ratio = im.width / im.height
        room = H - 210
        w = min(W, room * ratio); h = w / ratio
        x, y = cx - w / 2, y0 + (room - h) / 2
        src = c.picture(c.folder / i["image"], (w, h), None)
        fx, fy = n["spot"]
        it = {"at": at[0], "photo": True, "shape": white(x, y, w, h, 14), "art": {"x": x, "y": y, "w": w, "h": h, "r": 14, "color": c.mark}}
        body, sx, sy, r = f'<img src="{src}">', x + fx * w, y + fy * h, min(185, h * .3, w * .34)
        if s.get("look", "lens") == "push":
            z = 2.2
            keep = lambda v, size: min(0, max(size - size * z, v))
            dx, dy = keep(w / 2 - fx * w * z, w), keep(h / 2 - fy * h * z, h)
            it["zoom"] = {"at": at[1], "z": z, "dx": round(dx, 1), "dy": round(dy, 1)}
            sx, sy, r = x + fx * w * z + dx, y + fy * h * z + dy, 70
        out.append(it)
        it["art"]["html"] = f'<div class="pg" style="position:absolute;inset:0;transform-origin:0 0">{body}</div>'
        if s.get("look", "lens") == "lens":
            z, lx, ly = 2.3, min(max(sx, x0 + r), x1 - r), min(max(sy, y0 + r), y + h - r * .5)
            out.append({"at": at[1], "photo": True, "shape": white(lx - r, ly - r, 2 * r, 2 * r, round(r)),
                        "art": {"x": lx - r, "y": ly - r, "w": 2 * r, "h": 2 * r, "r": round(r), "color": c.mark, "html":
                                f'<div style="position:absolute;inset:10px;border-radius:50%;overflow:hidden"><img src="{src}" style="position:absolute;'
                                f'width:{w * z:.0f}px;height:{h * z:.0f}px;max-width:none;object-fit:fill;left:{r - 10 - fx * w * z:.0f}px;top:{r - 10 - fy * h * z:.0f}px"></div>'}})
            sx, sy = lx, ly
        side = 1 if sx < cx else -1                                   # the note hangs under the picture, off to the open side
        ny, tip = y + h + 60, sy + r + 14
        bend = sx + side * min(150, W * .2)
        head = f"M {sx + side * 34:.0f} {tip + 12:.0f} L {sx:.0f} {tip:.0f} L {sx + 4 * side:.0f} {tip + 38:.0f}"
        links.append({"d": f"M {bend:.0f} {ny + 6:.0f} Q {bend + side * 10:.0f} {(ny + tip) / 2 + 20:.0f} {sx:.0f} {tip:.0f}", "at": round(at[1] + .4, 3), "top": True})
        links.append({"d": head, "at": round(at[1] + .75, 3), "top": True})
        out.append({"at": at[1], "tilt": -2, "label": c.label(n["text"], x0, ny, W, 140, 78, "c lead", at=round(at[1] + .3, 3), tilt=-2)})
    elif d == "compare":
        gap, w = 36, (W - 36) / 2
        h = min(H, w * 1.62)
        y = cy - h / 2
        fade = s.get("fade_at") or round(min(at[1] + 1.5, s["b"] - 1.2), 3)
        for j, (i, t) in enumerate(zip(items, at)):
            x = x0 + j * (w + gap)
            if i.get("image"):
                inner = f'<img src="{c.picture(c.folder / i["image"], (w - 32, h - 210), c.rgb if i.get("tint") else None)}" style="width:{w - 32:.0f}px;height:{h - 210:.0f}px;border-radius:22px">'
            else:
                inner = f'<div style="width:{w * .62:.0f}px;height:{w * .62:.0f}px;color:{c.accent}">{svg(i["icon"], "width:100%;height:100%")}</div>'
            it = {"at": t, "photo": True, "shape": white(x, y, w, h, 36),
                  "art": {"x": x, "y": y, "w": w, "h": h, "r": 36, "color": c.accent,
                          "html": f'<div style="position:absolute;left:16px;right:16px;top:16px;height:{h - 210:.0f}px;display:grid;place-items:center">{inner}</div>'},
                  "label": c.label(i["text"], x + 18, y + h - 180, w - 36, 160, 62, "c", color=INK)}
            if s["worse"] == j + 1:
                it["worse"] = fade
            out.append(it)
        extra["hand"] = 2 - s["worse"]                                # the better side is what the scene hands on
        extra["fade"] = fade
    elif d == "number":
        i = items[0]
        m = re.search(r"\d[\d,]*(?:\.\d+)?", i["text"])
        to = float(m.group().replace(",", ""))
        crowd = bool(s.get("crowd"))
        top = y0 + 10 if crowd else cy - 210
        big = 250 if not crowd else 200
        lab = c.label(i["text"], x0, top, W, big, big, "c key num", at=round(s["a"] + .05, 3), min=110)
        lab["count"] = {"to": to, "dec": len(m.group().split(".")[1]) if "." in m.group() else 0, "comma": "," in m.group(),
                        "pre": i["text"][:m.start()], "post": i["text"][m.end():], "from": round(s["a"] + .1, 3), "land": round(max(i["said"] + .45, s["a"] + 1.0), 3)}
        y = top + big + 12
        n, each = count(to)
        scale = re.match(r"\s*(k|m|b|thousand|million|billion)\b", i["text"][m.end():].lower())
        unit = i.get("unit") or s.get("unit") or ""
        out.append({"at": lab["at"], "label": lab, "shape": {**c.shape(cx - 70, y + (112 if unit else 8), 140, 12, 6)}})
        if unit:
            out.append({"at": at[0], "label": c.label(unit, x0, y, W, 96, 74, "c lead", at=round(i["said"] - .1, 3))})
        if crowd:
            gy = y + (150 if unit else 44)
            foot = 76 if each > 1 or scale else 0
            room = y1 - gy - foot
            cols = max(1, min(n, round(math.sqrt(n * W / room))))
            while W / cols * math.ceil(n / cols) > room:
                cols += 1
            size = min(W / cols, 170)
            rows = math.ceil(n / cols)
            gx = cx - cols * size / 2
            cells = "".join(f'<b style="position:absolute;opacity:0;left:{(k % cols) * size:.1f}px;top:{(k // cols) * size:.1f}px;width:{size:.1f}px;height:{size:.1f}px;'
                            f'display:grid;place-items:center">{svg(i["icon"], "width:80%;height:80%;stroke-width:7")}</b>' for k in range(n))
            out.append({"at": lab["at"], "crowd": {"n": n, "from": lab["count"]["from"], "land": lab["count"]["land"]},
                        "art": {"x": gx, "y": gy, "w": cols * size, "h": rows * size, "r": 0, "color": "#FFFFFF" if s["ground"] == "accent" else c.accent, "html": cells}})
            if foot:
                word = scale.group(1) if scale else ""
                word = {"k": "thousand", "m": "million", "b": "billion"}.get(word, word)
                out.append({"at": at[0], "label": c.label(f"each one = {each:,}{' ' + word if word else ''}", x0, gy + rows * size + 10, W, 60, 48, "c lead", at=round(i["said"] + .3, 3))})
    elif d == "deck":
        n = len(items)
        gap = 22
        h = min((H - gap * (n - 1)) / n, 210)
        y = cy - (h * n + gap * (n - 1)) / 2
        first, close = round(s["a"] + .05, 3), None if s["stays"] else round(s["b"] - .38 - CLOSE_S, 3)
        for j, i in enumerate(items):
            top = y + j * (h + gap)
            r = h * .3
            badge = svg(i["icon"], "width:64%;height:64%;stroke-width:7") if i.get("icon") else f'<span style="font-weight:900;font-size:{r:.0f}px;letter-spacing:-.04em">{j + 1}</span>'
            deal = {"dx": 0, "dy": round(cy - h / 2 - top + (n - 1 - j) * 9, 1), "rot": round((-1) ** j * (1.5 + j), 1), "at": at[j], "close": close}
            out.append({"at": first, "photo": True, "deal": deal, "z": n - j, "shape": white(x0, top, W, h, 34),
                        "art": {"x": x0, "y": top, "w": W, "h": h, "r": 34, "color": "#fff", "html":
                                f'<div style="position:absolute;left:34px;top:{h / 2 - r:.0f}px;width:{2 * r:.0f}px;height:{2 * r:.0f}px;border-radius:50%;background:{c.accent};'
                                f'color:{c.on_accent};display:grid;place-items:center">{badge}</div>'},
                        "label": c.label(i["text"], x0 + 34 + 2 * r + 34, top + 14, W - 2 * r - 110, h - 28, min(74, h * .4), "", color=INK, at=round(at[j] + .18, 3))})
        stack = {**white(x0, cy - h / 2, W, h, 34)}
        extra["inn"] = extra["hand_shape"] = stack
    elif d == "gather":
        got = c.earlier[-6:]
        i = items[0]
        cols = len(got) if len(got) <= 3 else math.ceil(len(got) / 2)
        rows = math.ceil(len(got) / cols)
        size = min(250, (W - 30 * (cols - 1)) / cols, (H - 300 - 30 * (rows - 1)) / rows)
        tall = rows * size + (rows - 1) * 30
        y = cy - (tall + 50 + 230) / 2
        for k, g in enumerate(got):
            row, col = divmod(k, cols)
            mine = cols if (row + 1) * cols <= len(got) else len(got) - row * cols
            x = cx - (mine * size + (mine - 1) * 30) / 2 + col * (size + 30)
            ty = y + row * (size + 30)
            ang = 2 * math.pi * (k + .5) / len(got) - math.pi / 2
            fly = {"dx": round(cx + math.cos(ang) * 620 - x - size / 2, 1), "dy": round(cy + math.sin(ang) * 760 - ty - size / 2, 1), "rot": (-1) ** k * 24}
            it = {"at": round(s["a"] + .05 + k * .07, 3), "fly": fly, "shape": c.shape(x, ty, size, size, round(size * .26))}
            if g.get("image"):
                it["photo"] = True
                it["art"] = {"x": x, "y": ty, "w": size, "h": size, "r": round(size * .26), "color": c.mark, "html": f'<img src="{c.picture(c.folder / g["image"], (size, size), None)}">'}
            else:
                it["art"] = c.icon(g, k, x, ty, size)
            out.append(it)
        ly = y + tall + 50
        if i.get("image"):
            out.append({"at": at[0], "photo": True, "art": {"x": cx - 330, "y": ly, "w": 660, "h": 230, "r": 0, "color": c.mark,
                                                          "html": f'<img src="{c.keep(c.folder / i["image"], (660, 230))}" style="object-fit:contain">'}})
        else:
            out.append({"at": at[0], "label": c.label(i["text"], x0, ly, W, 230, 170, "c key")})
    return out, links, extra
