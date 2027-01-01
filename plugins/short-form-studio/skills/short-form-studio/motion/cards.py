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
A card or the headline can have one pen mark on a key word, drawn as it is said: "mark": ["circle", "job"]
(circle, highlight, or strike for a wrong idea; a third value is the phrase to land on when that isn't the word itself).
Two entries need no start:
  {"headline": "He paid $359M for a logo", "from": "359 million"}   # first entry: the approved headline, plain text with no
                                                 # box, from the first frame for 3 s ("end": "+N" for longer). "from" =
                                                 # words in the short that prove it (references/onscreen_copy.md)
  {"cta": true}                                  # last entry: the call to action alone over the last 3 s, when no card
                                                 # is up at the end. true = the client's saved copy.cta (also on a card)
With --client a call to action must be the client's own saved wording; without a saved one it is refused.
The three looks (motion/looks.py) — use these rather than a plain box with lines. A card has "beats" instead of a title
and lines, shown one at a time, each on its phrase:
  {"start": "one", "end": "end", "cta": true, "beats": [
    {"number": "1", "text": "Get a job", "on": "get a job"},                    # numbers: steps and figures
    {"picture": "coins", "text": "Save", "small": "Step 2", "on": "save"},      # something you can picture
    {"term": "Net worth", "means": "What you own minus what you owe", "on": "net worth"}]}   # a key term to explain
"key" on a beat = the word that takes the accent (default: a number beat's last word). --pictures lists the drawings.
A definition stays up 3 s at least and is never said by the speaker, so check it is right and show it to the user.
Phrases are matched on spelling only (case and punctuation ignored); a line's phrase is searched from its card's
start on. --client uses the client's saved graphics style kit (colours, font, card shape, line size; taste.py
style-save) so every video looks the same; --accent sets the accent colour for this short only.
Where the cards go: leave --card-top out. It looks at the framed picture (run `engine.py <project> --to zoom` first)
while each card is on screen and puts the cards clear of the head (hair included), the captions and the apps' own
buttons: the lower third when it is free, else the band above the head. When the captions are what is in the way, it moves them
up under the chin, off any print on the shirt ("captions_y" in its output; render after it). If they don't fit it makes the lines a
little smaller, then tries across the chest above the captions, and if that isn't enough it stops and says what to change. --card-top places them by hand.
Every card stays on screen at least 3 s (owner's rule), and its last line at least 0.95 s after it lands; a shorter
window is reported and refused.
Also writes 10_WORK/motion/cards.json (this card list) and 10_WORK/motion/events.json (every card in / line in / card out) for ui_sounds.py place.
Then preview with render_frames.py and render with engine.py, as cloud_route.md says.
"""
import argparse, html, json, re, sys
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parent / "template.html"
MIN_ON_SCREEN = 3.0
LAST_LINE_S = 0.95      # a card's last line stays at least this long after it has landed (owner, Dec 13)
MIN_LINE_PX = 40        # smaller than this is hard to read on a phone
BUTTONS = 960           # below this line the apps' buttons sit on the right: cards there are narrower (x 196-884)
OLD_SOFT = "rgba(255,77,109,.12)"   # the soft accent of kits saved before it followed the accent
LEAD = 0.35             # card moves in this early, so it has settled when the word lands
CTA_SECONDS, CTA_MIN, CTA_CHARS = 2.0, 1.0, 26
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(1, str(Path(__file__).resolve().parent))
import onscreen_copy   # noqa: E402
import looks           # noqa: E402
HEAD_SCALE = 1.68        # headline size against the card lines (84 px at the usual 50)
CLOSING_CHARS = 40
_n = lambda w: re.sub(r"[^a-z0-9$%']", "", str(w).lower())


def time_of(words, ref, after=0.0):
    if isinstance(ref, (int, float)):
        return float(ref)
    want = [_n(x) for x in ref.split() if _n(x)]
    keys = [_n(w["word"]) for w in words]
    for i in range(len(keys) - len(want) + 1):
        if keys[i:i + len(want)] == want and float(words[i]["start"]) >= after - 0.01:
            return float(words[i]["start"])
    if any("$" in k for k in keys) and "$" not in ref:                       # "200,000" finds "$200,000"
        return time_of([{**w, "word": w["word"].replace("$", "")} for w in words], ref, after)
    raise ValueError(f"phrase not found in the short's words: {ref!r}")


def expand(words, spec):
    """The card list with the headline and a call to action of its own given their times. Raises ValueError."""
    out, last = [], float(words[-1]["end"]) + 0.3
    for k, c in enumerate(spec, 1):
        if c.get("headline"):
            bad = "the headline goes first in the list" if k > 1 else onscreen_copy.headline_problem(c["headline"], c.get("from", ""))
            if bad:
                raise ValueError(bad)
            time_of(words, c["from"])                   # the proof must be said in this short
            c = {**c, "start": 0.0, "end": c.get("end", "+3")}
        elif c.get("cta") and "start" not in c:
            if k < len(spec):
                raise ValueError("a call to action of its own goes last in the list")
            c = {"start": max(0.0, last - 3.0), "end": "end", "title": c["cta"], "closing": True}
            if len(c["title"]) > CLOSING_CHARS:
                raise ValueError(f"the call to action is too long to read: {CLOSING_CHARS} characters at most")
        if c.get("beats") is not None:
            try:
                c = looks.check(c)
            except ValueError as e:
                raise ValueError(f"card {k}: {e}")
        if c.get("mark"):
            m = c["mark"]
            if not isinstance(m, list) or len(m) not in (2, 3) or m[0] not in MARKS:
                raise ValueError(f'card {k}: "mark" is ["{" | ".join(MARKS)}", "<word on the card>"]')
            if not any(str(m[1]).lower() in t.lower() for t in texts(c)):
                raise ValueError(f'card {k}: "{m[1]}" isn\'t in the card\'s text')
        out.append(c)
    wins = windows(words, out)
    for k, (c, (a, b)) in enumerate(zip(out, wins), 1):
        if c.get("beats"):
            times, stays = beat_times(words, c, a), b >= last - 0.01
            quick = looks.too_quick(c, times, b if stays else b - exit_seconds())
            if quick:
                raise ValueError(f"card {k}: {quick}")
    for k, (c, n) in enumerate(zip(out, out[1:])):
        if (c.get("headline") or n.get("closing")) and wins[k][1] > wins[k + 1][0] + 0.12:
            raise ValueError(f"the headline is still up when the next card comes in at {wins[k + 1][0]:.2f} s: start that card later"
                             if c.get("headline") else f"card {k + 1} is still up when the call to action comes in at "
                             f"{wins[k + 1][0]:.2f} s: end it earlier, or put \"cta\" on that card and end it at \"end\"")
    return out


def beat_times(words, c, a):
    """When each beat's phrase is said. The same phrase twice means its next time."""
    out = []
    for b in c["beats"]:
        try:
            out.append(time_of(words, b["on"], out[-1] + 0.02 if out else a))
        except ValueError:
            if out and time_of(words, b["on"], a) <= out[-1]:
                raise ValueError(f'put the beats in the order they are said ("{b["on"]}" comes earlier)')
            raise
    return out


MARKS = ("circle", "highlight", "strike")


def texts(c):
    return [t for t in [c.get("headline"), c.get("title")] + [x[0] for x in c.get("lines", [])] if t]


def mark_time(words, c, window):
    """When a card's pen mark is drawn: as its word is said, once the text it sits on has landed."""
    (a, b), word = window, c["mark"][1].lower()
    line = next((x for x in c.get("lines", []) if word in x[0].lower()), None)
    top = any(word in (c.get(k) or "").lower() for k in ("headline", "title"))
    landed = a + .7 if top or not line else time_of(words, line[1], a) + .2
    try:
        said = time_of(words, c["mark"][-1], a)
    except ValueError:
        said = 0
    return round(max(landed, min(said, b - .9)) if said < b else landed, 3)      # late in the card: as late as still reads


def name(c):
    return c.get("headline") or c.get("eyebrow") or c.get("title") or (c["lines"][0][0] if c.get("beats") else "")


def wording_notes(words, spec):
    """Card text worth a second look: too long, padding, or a figure nobody says. Never a refusal."""
    heard, out = " ".join(w["word"] for w in words), []
    for k, c in enumerate(spec, 1):
        for b in c.get("beats") or []:
            if b.get("means"):
                out.append({"card": k, "text": b["means"], "look_again": ["a definition nobody says: check it is right, and show it to the user"]})
            odd = onscreen_copy.unheard(b["number"], heard) if len(str(b.get("number") or "")) > 1 else []
            out += [{"card": k, "text": str(b["number"]), "look_again": [f"{x:g} isn't said in the short"]} for x in odd]
        for t in [c.get("title")] * (not c.get("closing")) + [x[0] for x in c.get("lines", [])] + [c.get("headline")]:
            if t:
                more = [f"{x:g} isn't said in the short" for x in onscreen_copy.unheard(t, heard)]
                out += [{"card": k, "text": t, "look_again": x} for x in onscreen_copy.notes(t, 8 if c.get("headline") else 7) + more]
    return out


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


def rushed(words, spec):
    """Cards whose last line leaves before it can be read. A card that stays to the end of the short never leaves: its
    last line only has the seconds the speaker gives it, so it isn't held to this."""
    out, end_of_short = [], float(words[-1]["end"]) + 0.3
    for k, (c, (a, b)) in enumerate(zip(spec, windows(words, spec)), 1):
        if not c.get("lines") or b >= end_of_short - 0.01:
            continue
        held = b - exit_seconds() - time_of(words, c["lines"][-1][1], a)      # it lands on its word
        if held < LAST_LINE_S - 0.005:
            out.append({"card": k, "last_line": c["lines"][-1][0], "readable_s": round(held, 2),
                        "end_at_least": round(b + LAST_LINE_S - held, 2)})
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
        if c.get("mark"):
            ev.append({"kind": "line_in", "t": mark_time(words, c, (a, b)), "card": k, "line": "mark"})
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
    if "--label" not in theme and re.search(r"--label\s*:", page):      # (the Editorial Light page has none)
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


def profile_module():
    import importlib.util
    sp = importlib.util.spec_from_file_location("sfs_profile", Path(__file__).resolve().parents[1] / "scripts" / "profile.py")
    prof = importlib.util.module_from_spec(sp); sp.loader.exec_module(prof)
    return prof


def saved_style(client):
    return ((profile_module().load(client) or {}).get("graphics") or {}).get("style") or {}


def text_html(text):
    """A line's text; a list number at its start ("1. ") takes the accent."""
    m = re.match(r"(\d+[.)])(\s.*)", text)
    return f'<span class="num">{m.group(1)}</span>{html.escape(m.group(2))}' if m else html.escape(text)


def build_html(words, spec, card_top=1225, line_px=50, theme=None, tops=None):
    """tops: one top edge per card (auto placement); without it every card sits at card_top."""
    W, cards, pops = [], [], []
    accent = _rgb((theme or {}).get("--accent") or re.search(r"--accent\s*:\s*([^;]+);", TEMPLATE.read_text()).group(1))
    pop = readable((theme or {}).get("--accent") or "", "#1B1B20") if (theme or {}).get("--accent") else "var(--accent)"   # on the picture
    ink = "#0B0B0F" if accent and contrast([255, 255, 255], accent) < 3 else "#FFFFFF"      # text on the accent pill
    for k, (c, (a, b)) in enumerate(zip(spec, windows(words, spec)), 1):
        stays = b + 5 if c.get("cta") or c.get("closing") else b                       # a call to action is still there on the last frame
        W.append(f"c{k}:[{a:.2f},{stays:.2f}]")
        left = [c["mark"]] if c.get("mark") else []                 # the first text holding the word gets the mark
        def text(raw):
            i = raw.lower().find(left[0][1].lower()) if left else -1
            if i < 0:
                return text_html(raw)
            kind, word = left.pop()[:2]
            pops.append(f"pen($('c{k}').querySelector('.penned'),t,{mark_time(words, c, (a, b)):.2f},'{kind}');")
            cut = lambda s: html.escape(s)
            return (text_html(raw[:i]) if i else "") + f'<span class="penned{" circle" * (kind == "circle")}">{cut(raw[i:i + len(word)])}</span>' + cut(raw[i + len(word):])
        if c.get("headline"):                                      # text on the picture, no box
            top = tops[k - 1] if tops else HEAD_TOP
            box = "--card-left:196px;--card-width:688px;" if narrow(top) else "--card-left:80px;--card-width:920px;"
            cards.append(f'<div class="card headline" id="c{k}" style="--card-top:{top}px;{box}font-size:{round(line_px * HEAD_SCALE)}px">'
                         f'{text(c["headline"])}</div>')
            continue
        if c.get("beats"):                                         # the three looks: no box, one beat at a time
            body, js = looks.build(f"c{k}", c, beat_times(words, c, a))
            pops += js
            if c.get("cta"):
                body += f'<div class="cta" id="c{k}cta" style="color:{ink}">{html.escape(c["cta"])}</div>'
                pops.append(f"pop($('c{k}cta'),t,{cta_time(words, c, (a, b)):.2f});")
            top = tops[k - 1] if tops else card_top
            box = "--card-left:196px;--card-width:688px;" if narrow(top) else "--card-left:80px;--card-width:920px;"
            cards.append(f'<div class="card free" id="c{k}" style="--card-top:{top}px;{box}--pop:{pop};font-size:{line_px}px">{body}</div>')
            continue
        body = ""
        if c.get("eyebrow"):
            body = f'<div class="eyebrow" id="c{k}e"><span class="dot"></span>{html.escape(c["eyebrow"])}</div>'
            pops.append(f"pop($('c{k}e'),t,{a + 0.12:.2f});")      # the card builds: label, title, then each line
        if c.get("title"):
            pops.append(f"pop($('c{k}t'),t,{a + 0.22:.2f});")
            body += (f'<div class="title" id="c{k}t" style="font-size:62px;font-weight:700;margin-top:{10 if c.get("eyebrow") else 0}px;line-height:1.08">'
                     f'{text(c["title"])}</div>')
        numbered = any(re.match(r"\d+[.)]\s", l[0]) for l in c.get("lines", []))
        body += '<div class="list">' if numbered else ""
        for j, (line, on) in enumerate(c.get("lines", [])):
            pid = f"c{k}l{j}"
            body += (f'<div class="grow" id="{pid}w"><div class="title" id="{pid}" style="font-size:{line_px}px;font-weight:700;margin-top:10px;'
                     f'opacity:0;line-height:1.1">{text(line)}</div></div>')
            pops.append(f"grow($('{pid}w'),t,{time_of(words, on, a) - 0.4:.2f});")
            pops.append(f"pop($('{pid}'),t,{time_of(words, on, a) - 0.3:.2f});")
        body += "</div>" if numbered else ""
        if c.get("cta"):
            at = cta_time(words, c, (a, b))
            body += f'<div class="cta" id="c{k}cta" style="color:{ink}">{html.escape(c["cta"])}</div>'
            pops += ([f"leave($('c{k}e'),t,{at - 0.1:.2f});"] if c.get("eyebrow") else []) + [f"pop($('c{k}cta'),t,{at:.2f});"]
        top = tops[k - 1] if tops else card_top
        own = f"--card-top:{top}px;" if tops else ""
        own += "--card-left:196px;--card-width:688px;" if narrow(top) else ""
        cards.append(f'<div class="card{" has-cta" * bool(c.get("cta"))}" id="c{k}"' + (f' style="{own}"' if own else "") + f'>{body}</div>')
    s = apply_theme(TEMPLATE.read_text(), theme).replace("--card-top: 1225px;", f"--card-top: {card_top}px;")
    i, j = s.index("<!-- EXAMPLE CARD 1"), s.index("<script>")
    s = s[:i] + "\n".join(cards) + "\n" + s[j:]
    s = re.sub(r"const W = \{[^}]*\};", "const W = { " + ", ".join(W) + " };", s)
    if any(c.get("beats") for c in spec):
        s = s.replace("</style>", looks.CSS, 1).replace("function setTime(t){", looks.JS + "\nfunction setTime(t){", 1)
    i, j = s.index("function setTime(t){"), s.index("window.setTime")
    return s[:i] + "function setTime(t){\n  for(const id in W) card(id,t);\n  " + "\n  ".join(pops) + "\n}\n" + s[j:]


HEAD_TOP = 228           # under the apps' top tabs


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


def caption_size(proj):
    """Caption size in px at 1080 wide."""
    P = json.loads((proj / "10_WORK" / "caption_preset.json").read_text())
    return P["font_size_px"] * 1080 / P["video"]["width"]


def higher_captions(S, proj):
    """A caption height (%) that leaves the lower third to the graphics, or None: no captions set yet, a height per shot,
    a client whose captions are fixed, or no room under the chin."""
    try:
        P = json.loads((proj / "10_WORK" / "caption_preset.json").read_text())
        if P["layout"].get("fixed") or json.loads((proj / "manifest.json").read_text())["stages"]["captions"].get("layout"):
            return None
    except (OSError, ValueError, KeyError):
        return None
    y = S.raised([h[2] for h in S.heads(proj) or []], caption_size(proj), S.detail(proj))
    return y if y is not None and y < float(P["layout"]["y_percent_from_top"]) else None


def place(proj, words, spec, wins, line_px, theme):
    """{"tops": [px per card], "line_px"} clear of heads, captions and app buttons ("captions_y": the captions must move there); {"error"} when nothing fits;
    {"note"} when there is no picture to look at yet."""
    import importlib.util
    f = Path(__file__).resolve().parents[1] / "scripts" / "speakers.py"
    sp = importlib.util.spec_from_file_location("sfs_speakers", f)
    S = importlib.util.module_from_spec(sp); sp.loader.exec_module(S)
    seen = S.heads(proj, wins)
    if seen is None:
        return {"note": "not checked against the picture: run engine.py <project> --to zoom, then this again"}
    caps = [S.caption_band(proj, w) for w in wins]
    sizes = [line_px] + [x for x in range(line_px - 6, MIN_LINE_PX, -6)] + ([MIN_LINE_PX] if line_px > MIN_LINE_PX else [])
    low, high = S.LOWER_TOP, S.TOP_BAND
    tall = measure([build_html(words, spec, t, px, theme) for px in sizes for t in (low, high)], wins)
    def fit(caps, most=None):
        """The usual places at the first `most` sizes: (result or None, what fitted at the last size)."""
        for i, px in list(enumerate(sizes))[:most]:
            fits = []
            for k, (a, b) in enumerate(wins):
                mine = [h for h in seen if a <= h[0] <= b]
                at = lambda h: S.bands([x[1] for x in mine], [x[2] for x in mine], h, caps[k])
                fits.append({"lower": at(tall[2 * i][k])["lower"], "top": at(tall[2 * i + 1][k])["top"]})
            rest = [k for k in range(len(fits)) if not spec[k].get("headline")]
            head = {k: f["top"] if f["top"] is not None else f["lower"] for k, f in enumerate(fits) if spec[k].get("headline")}
            put = lambda t: [head[k] if k in head else t[k] for k in range(len(fits))]      # a headline sits high when it can
            for band in ("lower", "top") if all(t is not None for t in head.values()) else ():
                if all(fits[k][band] is not None for k in rest):                 # one place for the whole short when it can be
                    far = max([fits[k][band] for k in rest], default=0)
                    one = band == "top" or all(far + tall[2 * i][k] <= S.UI_BOTTOM for k in rest)
                    return {"tops": put([far if one else f[band] for f in fits]), "line_px": px,
                            "band": band if rest else "top" if fits[0]["top"] is not None else "lower"}, fits
            if all(f["lower"] is not None or f["top"] is not None for f in fits):
                return {"tops": put([f["lower"] if f["lower"] is not None else f["top"] for f in fits]), "line_px": px, "band": "mixed"}, fits
        return None, fits

    done, fits = fit(caps, 1)
    if not done and (y := higher_captions(S, proj)) is not None:             # captions under the chin free the lower third
        size = caption_size(proj)
        done, _ = fit([(int(y * 19.2 - size), int(y * 19.2 + size))] * len(wins))
        done = done and {**done, "captions_y": y}
    if not done:
        done, fits = fit(caps)
    if done:
        return done
    for i, px in enumerate(sizes):                                           # last resort: across the chest, above the captions
        room = []
        for k, (a, b) in enumerate(wins):
            mine = [h[2] for h in seen if a <= h[0] <= b]
            room.append(S.chest(mine, max(tall[2 * i][k], tall[2 * i + 1][k]), caps[k]))
        if all(room):
            lo, hi = max(r[0] for r in room), min(r[1] for r in room)        # one place for the whole short when it can be
            return {"tops": [(lo + hi) // 2 if lo <= hi else sum(r) // 2 for r in room], "line_px": px, "band": "chest"}
    try:
        zoom = float(json.loads((proj / "manifest.json").read_text())["stages"]["reframe"]["zoom"])
    except (OSError, KeyError, TypeError, ValueError):
        zoom = 1.0
    wider = f", or frame the shot wider (stages.reframe.zoom is {zoom:g}: bring it nearer 1.0), render --to zoom" if zoom > 1.01 else ""
    bad = [{"card": k + 1, "eyebrow": name(spec[k]), "height": tall[-1][k]}
           for k, f in enumerate(fits) if f["lower"] is None and f["top"] is None]
    if all(spec[x["card"] - 1].get("headline") or spec[x["card"] - 1].get("closing") for x in bad):
        return {"error": "there is no free space for the headline or the call to action in this framing", "cards": bad,
                "fix": f"leave it off this short, or shorten it{wider}. Never place it over the head or the captions."}
    return {"error": "these cards would cover the head or the captions wherever they go", "cards": bad,
            "fix": "give the card fewer or shorter lines (two short lines is best; a call to action goes in the last "
                   f"card's \"cta\", which takes no room){wider}, or end it before a cut where the captions move, then run this again. Never place it over the head."}


def main():
    if sys.argv[1:] == ["--pictures"]:
        print("\n".join(looks.pictures())); return 0
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    ap.add_argument("cards", type=Path)
    ap.add_argument("--card-top", type=int, help="place every card here by hand; leave out to place them automatically")
    ap.add_argument("--accent", help="accent colour for this short, e.g. #2F6BFF (default: the client's, else the template's)")
    ap.add_argument("--line-px", type=int, default=None, help="default: the client's style kit, else 50")
    ap.add_argument("--client", help="build in this client's saved graphics style kit (taste.py style-save)")
    a = ap.parse_args()
    style = saved_style(a.client) if a.client else {}
    if style.get("preset") == "editorial-light":     # that kit is for motion/editorial_light.py, not these cards
        style = {}
    line_px = a.line_px or style.get("line_px") or 50
    theme = dict(style.get("theme") or {})
    if a.accent:
        theme["--accent"] = a.accent
    proj = a.project.resolve()
    words = json.loads((proj / "10_WORK" / "words_cut.json").read_text())["words"]
    listed = json.loads(a.cards.read_text())
    if a.client:
        saved = profile_module().wording(a.client).get("cta")
        bad = next((x for x in (onscreen_copy.cta_problem(c["cta"], saved, a.client) for c in listed if c.get("cta")) if x), None)
        if bad:
            print(json.dumps({"error": bad})); return 2
        listed = [{**c, "cta": saved} if c.get("cta") else c for c in listed]
    elif any(c.get("cta") is True for c in listed):
        print(json.dumps({"error": '"cta": true uses the client\'s saved call to action: add --client'})); return 2
    try:
        spec = expand(words, listed)
        wins = windows(words, spec)
        build_html(words, spec, theme=theme)       # every phrase must be found before anything is measured
    except ValueError as e:
        print(json.dumps({"error": str(e)})); return 2
    if cta_problem(words, spec):
        print(json.dumps({"error": cta_problem(words, spec)})); return 2
    short = [{"card": k, "eyebrow": name(c), "seconds": round(b - a_, 2)}
             for k, (c, (a_, b)) in enumerate(zip(spec, wins), 1) if b - a_ < MIN_ON_SCREEN]
    if short:
        print(json.dumps({"error": f"cards must stay on screen at least {MIN_ON_SCREEN:g} s", "too_short": short}))
        return 2
    late = rushed(words, spec)
    if late:
        print(json.dumps({"error": f"a card's last line must stay {LAST_LINE_S:g} s after it lands: end the card later",
                          "too_quick": late}))
        return 2
    where = {"band": "by hand"} if a.card_top is not None else place(proj, words, spec, wins, line_px, theme)
    if where.get("error"):
        print(json.dumps(where)); return 2
    line_px = where.get("line_px", line_px)
    if where.get("captions_y") is not None:
        f = proj / "10_WORK" / "caption_preset.json"
        P = json.loads(f.read_text())
        P["layout"]["y_percent_from_top"] = P.setdefault("_studio", {})["y"] = where["captions_y"]
        f.write_text(json.dumps(P, indent=2))
    page = build_html(words, spec, a.card_top if a.card_top is not None else (where.get("tops") or [1225])[0],
                      line_px, theme, where.get("tops"))
    out = proj / "10_WORK" / "motion" / "anim.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    (out.parent / "cards.json").write_text(json.dumps(listed, indent=1))     # hook_variant.py rebuilds B from it
    (out.parent / "events.json").write_text(json.dumps({"events": events(words, spec)}, indent=1))
    mp = proj / "manifest.json"
    m = json.loads(mp.read_text())
    m.setdefault("stages", {})["mograph"] = {"html": str(out)}
    mp.write_text(json.dumps(m, indent=2))
    print(json.dumps({"html": str(out), "windows": [[round(x, 2), round(y, 2)] for x, y in wins],
                      "placed": where, "line_px": line_px, **({"wording": look} if (look := wording_notes(words, spec)) else {})}))


if __name__ == "__main__":
    sys.exit(main())
