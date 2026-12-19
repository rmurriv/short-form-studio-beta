#!/usr/bin/env python3
"""Short-Form Studio v2 — build a short's graphics page (10_WORK/motion/anim.html) from a simple card list,
timed on the short's own words (10_WORK/words_cut.json), and point stages.mograph.html at it.

  cards.py <clip project> <cards.json> [--card-top 1225] [--line-px 50] [--client "<client>"]

cards.json is a list, one entry per card, in order:
  [{"start": "<phrase>" | seconds,              # the card slides in 0.35 s before this phrase is spoken
    "end":   "<phrase>" | seconds | "+N" | "end",  # "+N" = N seconds after start; "end" = end of the short
    "eyebrow": "THE MATH",                       # small label with the accent dot
    "title": "...",                              # optional big line, shown with the card
    "lines": [["$5K to buy", "five thousand"],   # optional lines, each pops on as its phrase is spoken
              ["$40K to fix", "forty"]]}]
Phrases are matched on spelling only (case and punctuation ignored); a line's phrase is searched from its card's
start on. --client uses the client's saved graphics style kit (colours, font, card shape, line size; taste.py
style-save) so every video looks the same. --card-top comes from `speakers.py safe-zone` (1225 = lower third; 110 = top band for close-ups).
Every card stays on screen at least 3 s (owner's rule); a shorter window is reported and refused.
Also writes 10_WORK/motion/cards.json (this card list) and 10_WORK/motion/events.json (every card in / line in / card out) for ui_sounds.py place.
Then preview with render_frames.py and render with engine.py, as cloud_route.md says.
"""
import argparse, html, json, re, sys
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parent / "template.html"
MIN_ON_SCREEN = 3.0
LEAD = 0.35             # card moves in this early, so it has settled when the word lands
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
        if b < end_of_short - 0.01:                    # a card that stays to the end never animates out
            ev.append({"kind": "card_out", "t": round(b - ex, 3), "card": k})
    return sorted(ev, key=lambda e: e["t"])


def apply_theme(page, theme):
    """Set the template's THEME variables from a saved graphics style kit (card position excluded: that comes
    from speakers.py safe-zone for each short)."""
    for k, v in (theme or {}).items():
        if k != "--card-top":
            page = re.sub(rf"({re.escape(k)}\s*:\s*)[^;]+;", lambda m: m.group(1) + v + ";", page, count=1)
    return page


def saved_style(client):
    import importlib.util
    sp = importlib.util.spec_from_file_location("sfs_profile", Path(__file__).resolve().parents[1] / "scripts" / "profile.py")
    prof = importlib.util.module_from_spec(sp); sp.loader.exec_module(prof)
    return ((prof.load(client) or {}).get("graphics") or {}).get("style") or {}


def build_html(words, spec, card_top=1225, line_px=50, theme=None):
    W, cards, pops = [], [], []
    for k, (c, (a, b)) in enumerate(zip(spec, windows(words, spec)), 1):
        W.append(f"c{k}:[{a:.2f},{b:.2f}]")
        body = f'<div class="eyebrow" id="c{k}e"><span class="dot"></span>{html.escape(c["eyebrow"])}</div>'
        pops.append(f"pop($('c{k}e'),t,{a + 0.12:.2f});")          # the card builds: label, title, then each line
        if c.get("title"):
            pops.append(f"pop($('c{k}t'),t,{a + 0.22:.2f});")
            body += (f'<div class="title" id="c{k}t" style="font-size:62px;font-weight:700;margin-top:10px;line-height:1.08">'
                     f'{html.escape(c["title"])}</div>')
        for j, (text, on) in enumerate(c.get("lines", [])):
            pid = f"c{k}l{j}"
            body += (f'<div class="grow" id="{pid}w"><div class="title" id="{pid}" style="font-size:{line_px}px;font-weight:700;margin-top:10px;'
                     f'opacity:0;line-height:1.1">{html.escape(text)}</div></div>')
            pops.append(f"grow($('{pid}w'),t,{time_of(words, on, a) - 0.4:.2f});")
            pops.append(f"pop($('{pid}'),t,{time_of(words, on, a) - 0.3:.2f});")
        cards.append(f'<div class="card" id="c{k}">{body}</div>')
    s = apply_theme(TEMPLATE.read_text(), theme).replace("--card-top: 1225px;", f"--card-top: {card_top}px;")
    i, j = s.index("<!-- EXAMPLE CARD 1"), s.index("<script>")
    s = s[:i] + "\n".join(cards) + "\n" + s[j:]
    s = re.sub(r"const W = \{[^}]*\};", "const W = { " + ", ".join(W) + " };", s)
    i, j = s.index("function setTime(t){"), s.index("window.setTime")
    return s[:i] + "function setTime(t){\n  for(const id in W) card(id,t);\n  " + "\n  ".join(pops) + "\n}\n" + s[j:]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    ap.add_argument("cards", type=Path)
    ap.add_argument("--card-top", type=int, default=1225)
    ap.add_argument("--line-px", type=int, default=None, help="default: the client's style kit, else 50")
    ap.add_argument("--client", help="build in this client's saved graphics style kit (taste.py style-save)")
    a = ap.parse_args()
    style = saved_style(a.client) if a.client else {}
    line_px = a.line_px or style.get("line_px") or 50
    proj = a.project.resolve()
    words = json.loads((proj / "10_WORK" / "words_cut.json").read_text())["words"]
    spec = json.loads(a.cards.read_text())
    try:
        wins = windows(words, spec)
        page = build_html(words, spec, a.card_top, line_px, style.get("theme"))
    except ValueError as e:
        print(json.dumps({"error": str(e)})); return 2
    short = [{"card": k, "eyebrow": c["eyebrow"], "seconds": round(b - a_, 2)}
             for k, (c, (a_, b)) in enumerate(zip(spec, wins), 1) if b - a_ < MIN_ON_SCREEN]
    if short:
        print(json.dumps({"error": f"cards must stay on screen at least {MIN_ON_SCREEN:g} s", "too_short": short}))
        return 2
    out = proj / "10_WORK" / "motion" / "anim.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    (out.parent / "cards.json").write_text(json.dumps(spec, indent=1))     # hook_variant.py rebuilds B from it
    (out.parent / "events.json").write_text(json.dumps({"events": events(words, spec)}, indent=1))
    mp = proj / "manifest.json"
    m = json.loads(mp.read_text())
    m.setdefault("stages", {})["mograph"] = {"html": str(out)}
    mp.write_text(json.dumps(m, indent=2))
    print(json.dumps({"html": str(out), "windows": [[round(x, 2), round(y, 2)] for x, y in wins]}))


if __name__ == "__main__":
    sys.exit(main())
