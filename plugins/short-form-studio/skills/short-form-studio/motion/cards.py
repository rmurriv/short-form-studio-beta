#!/usr/bin/env python3
"""Short-Form Studio v2 — build a short's graphics page (10_WORK/motion/anim.html) from a simple card list,
timed on the short's own words (10_WORK/words_cut.json), and point stages.mograph.html at it.

  cards.py <clip project> <cards.json> [--client "<client>"] [--accent "#2F6BFF"] [--line-px 50] [--card-top <px>]

cards.json is a list, one entry per card, in order:
  [{"start": "<phrase>" | seconds,              # the card slides in 0.35 s before this phrase is spoken
    "end":   "<phrase>" | seconds | "+N" | "end",  # "+N" = N seconds after start; "end" = end of the short
    "eyebrow": "THE MATH",                       # small label with the accent dot
    "title": "...",                              # optional big line, shown with the card
    "lines": [["$5K to buy", "five thousand"],   # optional lines, each pops on as its phrase is spoken
              ["$40K to fix", "forty"]],
    "cta": "Follow for more"}]                   # last card only, optional: the call to action. It takes the small
                                                 # label's place for the last 2 seconds, so it needs no extra room
Phrases are matched on spelling only (case and punctuation ignored); a line's phrase is searched from its card's
start on. --client uses the client's saved graphics style kit (colours, font, card shape, line size; taste.py
style-save) so every video looks the same; --accent sets the accent colour for this short only.
Where the cards go: leave --card-top out. It looks at the framed picture (run `engine.py <project> --to zoom` first)
while each card is on screen and puts the cards clear of the head (hair included), the captions and the apps' own
buttons: the lower third when it is free, else the band above the head. If they don't fit it makes the lines a
little smaller, and if that isn't enough it stops and says what to change. --card-top places them by hand.
Every card stays on screen at least 3 s (owner's rule); a shorter window is reported and refused.
Also writes 10_WORK/motion/cards.json (this card list) and 10_WORK/motion/events.json (every card in / line in / card out) for ui_sounds.py place.
Then preview with render_frames.py and render with engine.py, as cloud_route.md says.
"""
import argparse, html, json, re, sys
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parent / "template.html"
MIN_ON_SCREEN = 3.0
MIN_LINE_PX = 40        # smaller than this is hard to read on a phone
BUTTONS = 960           # below this line the apps' buttons sit on the right: cards there are narrower (x 196-884)
OLD_SOFT = "rgba(255,77,109,.12)"   # the soft accent of kits saved before it followed the accent
LEAD = 0.35             # card moves in this early, so it has settled when the word lands
CTA_SECONDS, CTA_MIN, CTA_CHARS = 2.0, 1.0, 26
_n = lambda w: re.sub(r"[^a-z0-9$%']", "", str(w).lower())


def time_of(words, ref, after=0.0):
    if isinstance(ref, (int, float)):
        return float(ref)
    want = [_n(x) for x in ref.split() if _n(x)]
    keys = [_n(w["word"]) for w in words]
    for i in range(len(keys) - len(want) + 1):
        if keys[i:i + len(want)] == want and float(words[i]["start"]) >= after - 0.01:
            return float(words[i]["start"])
    raise ValueError(f"phrase not found in the short's words: {ref!r}")


def windows(words, spec):
    """[(card_in, card_out)] for each card, in seconds on the short's timeline."""
    end_of_short = float(words[-1]["end"]) + 0.3
    out = []
    for c in spec:
        said = time_of(words, c["start"])
        a = said - LEAD if said > LEAD else -0.3      # an opening card is already on its way in on frame 1
        e = c["end"]
        if e == "end":
            b = end_of_short
        elif isinstance(e, str) and e.startswith("+"):
            b = said + float(e[1:])
        else:
            b = time_of(words, e, a)
        out.append((a, min(b, end_of_short)))
    return out


def cta_time(words, card, window):
    """When the call to action comes in: the last 2 s, after the card's last line has landed, never under 1 s."""
    a, b = window
    lines = [time_of(words, on, a) + 0.35 for _, on in card.get("lines", [])]
    return round(min(max([b - CTA_SECONDS, a + 1.0] + lines), b - CTA_MIN), 3)


def cta_problem(words, spec):
    for k, c in enumerate(spec, 1):
        if c.get("cta") and (k < len(spec) or c["end"] != "end"):
            return f'card {k}: "cta" belongs on the last card, and that card must have "end": "end"'
        if len(c.get("cta") or "") > CTA_CHARS:
            return f'the call to action is too long for its pill: {CTA_CHARS} characters at most, e.g. "Follow for more"'
    return None


def exit_seconds():
    m = re.search(r"EXIT=([\d.]+)", TEMPLATE.read_text())
    return float(m.group(1)) if m else 0.38


def events(words, spec):
    """Every moment a card animates, for the graphics sounds (ui_sounds.py): the box moving in, each line popping
    on, the box moving out. Seconds on the short's timeline, sorted."""
    ev, end_of_short, ex = [], float(words[-1]["end"]) + 0.3, exit_seconds()
    for k, (c, (a, b)) in enumerate(zip(spec, windows(words, spec)), 1):
        ev.append({"kind": "card_in", "t": round(max(0.0, a), 3), "card": k})
        for j, (_, on) in enumerate(c.get("lines", [])):
            ev.append({"kind": "line_in", "t": round(time_of(words, on, a) - 0.3, 3), "card": k, "line": j + 1})
        if c.get("cta"):
            ev.append({"kind": "line_in", "t": cta_time(words, c, (a, b)), "card": k, "line": "cta"})
        if b < end_of_short - 0.01:                    # a card that stays to the end never animates out
            ev.append({"kind": "card_out", "t": round(b - ex, 3), "card": k})
    return sorted(ev, key=lambda e: e["t"])


def apply_theme(page, theme):
    """Set the template's THEME variables from a saved graphics style kit (card position excluded: that comes
    from speakers.py safe-zone for each short)."""
    theme = dict(theme or {})
    if theme.get("--accent-soft", "").replace(" ", "") == OLD_SOFT:
        theme.pop("--accent-soft")
    # The label takes the accent. A saved kit with its own grey label (every kit from before --label) keeps it.
    if "--label" not in theme:
        accent = theme.get("--accent") or re.search(r"--accent\s*:\s*([^;]+);", page).group(1)
        theme["--label"] = "var(--muted)" if "--muted" in theme else \
            readable(accent, theme.get("--card-bg") or re.search(r"--card-bg\s*:\s*([^;]+);", page).group(1))
    for k, v in theme.items():
        if k != "--card-top":
            page = re.sub(rf"({re.escape(k)}\s*:\s*)[^;]+;", lambda m: m.group(1) + v + ";", page, count=1)
    return page


def _rgb(c):
    m = re.fullmatch(r"#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})", c.strip())
    if not m:
        return None
    h = m.group(1) if len(m.group(1)) == 6 else "".join(x * 2 for x in m.group(1))
    return [int(h[i:i + 2], 16) for i in (0, 2, 4)]


def contrast(a, b):
    def lum(c):
        r, g, b_ = [(x / 255 / 12.92) if x / 255 <= .03928 else ((x / 255 + .055) / 1.055) ** 2.4 for x in c]
        return .2126 * r + .7152 * g + .0722 * b_
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + .05) / (lo + .05)


def readable(accent, bg):
    """The accent as text on the card: itself, or darker (lighter on a dark card) until it is easy to read (3:1)."""
    c, b = _rgb(accent), _rgb(bg)
    if not c or not b:
        return "var(--accent)"
    to = 0 if contrast([0, 0, 0], b) > contrast([255, 255, 255], b) else 255
    for i in range(21):
        x = [round(v + (to - v) * i / 20) for v in c]
        if contrast(x, b) >= 3:
            break
    return "var(--accent)" if i == 0 else "#%02X%02X%02X" % tuple(x)


def saved_style(client):
    import importlib.util
    sp = importlib.util.spec_from_file_location("sfs_profile", Path(__file__).resolve().parents[1] / "scripts" / "profile.py")
    prof = importlib.util.module_from_spec(sp); sp.loader.exec_module(prof)
    return ((prof.load(client) or {}).get("graphics") or {}).get("style") or {}


def text_html(text):
    """A line's text; a list number at its start ("1. ") takes the accent."""
    m = re.match(r"(\d+[.)])(\s.*)", text)
    return f'<span class="num">{m.group(1)}</span>{html.escape(m.group(2))}' if m else html.escape(text)


def build_html(words, spec, card_top=1225, line_px=50, theme=None, tops=None):
    """tops: one top edge per card (auto placement); without it every card sits at card_top."""
    W, cards, pops = [], [], []
    accent = _rgb((theme or {}).get("--accent") or re.search(r"--accent\s*:\s*([^;]+);", TEMPLATE.read_text()).group(1))
    ink = "#0B0B0F" if accent and contrast([255, 255, 255], accent) < 3 else "#FFFFFF"      # text on the accent pill
    for k, (c, (a, b)) in enumerate(zip(spec, windows(words, spec)), 1):
        stays = b + 5 if c.get("cta") else b                       # a call to action is still there on the last frame
        W.append(f"c{k}:[{a:.2f},{stays:.2f}]")
        body = f'<div class="eyebrow" id="c{k}e"><span class="dot"></span>{html.escape(c["eyebrow"])}</div>'
        pops.append(f"pop($('c{k}e'),t,{a + 0.12:.2f});")          # the card builds: label, title, then each line
        if c.get("title"):
            pops.append(f"pop($('c{k}t'),t,{a + 0.22:.2f});")
            body += (f'<div class="title" id="c{k}t" style="font-size:62px;font-weight:700;margin-top:10px;line-height:1.08">'
                     f'{html.escape(c["title"])}</div>')
        for j, (text, on) in enumerate(c.get("lines", [])):
            pid = f"c{k}l{j}"
            body += (f'<div class="grow" id="{pid}w"><div class="title" id="{pid}" style="font-size:{line_px}px;font-weight:700;margin-top:10px;'
                     f'opacity:0;line-height:1.1">{text_html(text)}</div></div>')
            pops.append(f"grow($('{pid}w'),t,{time_of(words, on, a) - 0.4:.2f});")
            pops.append(f"pop($('{pid}'),t,{time_of(words, on, a) - 0.3:.2f});")
        if c.get("cta"):
            at = cta_time(words, c, (a, b))
            body += f'<div class="cta" id="c{k}cta" style="color:{ink}">{html.escape(c["cta"])}</div>'
            pops += [f"leave($('c{k}e'),t,{at - 0.1:.2f});", f"pop($('c{k}cta'),t,{at:.2f});"]
        top = tops[k - 1] if tops else card_top
        own = f"--card-top:{top}px;" if tops else ""
        own += "--card-left:196px;--card-width:688px;" if narrow(top) else ""
        cards.append(f'<div class="card" id="c{k}"' + (f' style="{own}"' if own else "") + f'>{body}</div>')
    s = apply_theme(TEMPLATE.read_text(), theme).replace("--card-top: 1225px;", f"--card-top: {card_top}px;")
    i, j = s.index("<!-- EXAMPLE CARD 1"), s.index("<script>")
    s = s[:i] + "\n".join(cards) + "\n" + s[j:]
    s = re.sub(r"const W = \{[^}]*\};", "const W = { " + ", ".join(W) + " };", s)
    i, j = s.index("function setTime(t){"), s.index("window.setTime")
    return s[:i] + "function setTime(t){\n  for(const id in W) card(id,t);\n  " + "\n  ".join(pops) + "\n}\n" + s[j:]


def narrow(top):
    """A card this low reaches the apps' button column on the right."""
    return top + 300 > BUTTONS


def measure(pages, wins):
    """[[height px of each card, complete]] for each page, in the graphics renderer."""
    from playwright.sync_api import sync_playwright
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import browser
    with sync_playwright() as p:
        b = browser.launch(p)
        pg = b.new_page(viewport={"width": 1080, "height": 1920})
        out = []
        for page in pages:
            pg.goto("about:blank")              # a clean page: scripts of the one before would stay loaded
            pg.set_content(page)
            out.append([pg.evaluate("([id,t]) => { setTime(t); return document.getElementById(id).offsetHeight; }",
                                    [f"c{k}", y - exit_seconds() - 0.02]) for k, (_, y) in enumerate(wins, 1)])
        b.close()
    return out


def place(proj, words, spec, wins, line_px, theme):
    """{"tops": [px per card], "line_px"} clear of heads, captions and app buttons; {"error"} when nothing fits;
    {"note"} when there is no picture to look at yet."""
    import importlib.util
    f = Path(__file__).resolve().parents[1] / "scripts" / "speakers.py"
    sp = importlib.util.spec_from_file_location("sfs_speakers", f)
    S = importlib.util.module_from_spec(sp); sp.loader.exec_module(S)
    seen = S.heads(proj, wins)
    if seen is None:
        return {"note": "not checked against the picture: run engine.py <project> --to zoom, then this again"}
    caps = S.caption_band(proj)
    sizes = [line_px] + [x for x in range(line_px - 6, MIN_LINE_PX, -6)] + ([MIN_LINE_PX] if line_px > MIN_LINE_PX else [])
    low, high = S.LOWER_TOP, S.TOP_BAND
    tall = measure([build_html(words, spec, t, px, theme) for px in sizes for t in (low, high)], wins)
    for i, px in enumerate(sizes):
        fits = []
        for k, (a, b) in enumerate(wins):
            mine = [h for h in seen if a <= h[0] <= b]
            at = lambda h: S.bands([x[1] for x in mine], [x[2] for x in mine], h, caps)
            fits.append({"lower": at(tall[2 * i][k])["lower"], "top": at(tall[2 * i + 1][k])["top"]})
        for band in ("lower", "top"):                       # one place for the whole short when it can be
            if all(f[band] is not None for f in fits):
                return {"tops": [max(f[band] for f in fits)] * len(fits), "line_px": px, "band": band} \
                    if band == "top" or all(max(f[band] for f in fits) + h <= S.UI_BOTTOM for h in tall[2 * i]) \
                    else {"tops": [f[band] for f in fits], "line_px": px, "band": band}
        if all(f["lower"] is not None or f["top"] is not None for f in fits):
            return {"tops": [f["lower"] if f["lower"] is not None else f["top"] for f in fits], "line_px": px, "band": "mixed"}
    try:
        zoom = float(json.loads((proj / "manifest.json").read_text())["stages"]["reframe"]["zoom"])
    except (OSError, KeyError, TypeError, ValueError):
        zoom = 1.0
    wider = f", or frame the shot wider (stages.reframe.zoom is {zoom:g}: bring it nearer 1.0), render --to zoom" if zoom > 1.01 else ""
    bad = [{"card": k + 1, "eyebrow": spec[k]["eyebrow"], "height": tall[-1][k]}
           for k, f in enumerate(fits) if f["lower"] is None and f["top"] is None]
    return {"error": "these cards would cover the head or the captions wherever they go", "cards": bad,
            "fix": "give the card fewer or shorter lines (two short lines is best; a call to action goes in the last "
                   f"card's \"cta\", which takes no room){wider}, then run this again. Never place it over the head."}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    ap.add_argument("cards", type=Path)
    ap.add_argument("--card-top", type=int, help="place every card here by hand; leave out to place them automatically")
    ap.add_argument("--accent", help="accent colour for this short, e.g. #2F6BFF (default: the client's, else the template's)")
    ap.add_argument("--line-px", type=int, default=None, help="default: the client's style kit, else 50")
    ap.add_argument("--client", help="build in this client's saved graphics style kit (taste.py style-save)")
    a = ap.parse_args()
    style = saved_style(a.client) if a.client else {}
    line_px = a.line_px or style.get("line_px") or 50
    theme = dict(style.get("theme") or {})
    if a.accent:
        theme["--accent"] = a.accent
    proj = a.project.resolve()
    words = json.loads((proj / "10_WORK" / "words_cut.json").read_text())["words"]
    spec = json.loads(a.cards.read_text())
    try:
        wins = windows(words, spec)
        build_html(words, spec, theme=theme)       # every phrase must be found before anything is measured
    except ValueError as e:
        print(json.dumps({"error": str(e)})); return 2
    if cta_problem(words, spec):
        print(json.dumps({"error": cta_problem(words, spec)})); return 2
    short = [{"card": k, "eyebrow": c["eyebrow"], "seconds": round(b - a_, 2)}
             for k, (c, (a_, b)) in enumerate(zip(spec, wins), 1) if b - a_ < MIN_ON_SCREEN]
    if short:
        print(json.dumps({"error": f"cards must stay on screen at least {MIN_ON_SCREEN:g} s", "too_short": short}))
        return 2
    where = {"band": "by hand"} if a.card_top is not None else place(proj, words, spec, wins, line_px, theme)
    if where.get("error"):
        print(json.dumps(where)); return 2
    line_px = where.get("line_px", line_px)
    page = build_html(words, spec, a.card_top if a.card_top is not None else (where.get("tops") or [1225])[0],
                      line_px, theme, where.get("tops"))
    out = proj / "10_WORK" / "motion" / "anim.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    (out.parent / "cards.json").write_text(json.dumps(spec, indent=1))     # hook_variant.py rebuilds B from it
    (out.parent / "events.json").write_text(json.dumps({"events": events(words, spec)}, indent=1))
    mp = proj / "manifest.json"
    m = json.loads(mp.read_text())
    m.setdefault("stages", {})["mograph"] = {"html": str(out)}
    mp.write_text(json.dumps(m, indent=2))
    print(json.dumps({"html": str(out), "windows": [[round(x, 2), round(y, 2)] for x, y in wins],
                      "placed": where, "line_px": line_px}))


if __name__ == "__main__":
    sys.exit(main())
