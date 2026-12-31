#!/usr/bin/env python3
"""Short-Form Studio v2 — one storyboard page per video, approved before any OpusClip cut or Higgsfield spend.

  storyboard.py storyboard.json --out <project>/10_WORK/storyboard     # writes storyboard.html/.pdf/.png
  storyboard.py storyboard.json --check                                # only validate + print the totals

storyboard.json:
  {"client": "Acme", "title": "Example Client ep. 12",
   "source": "YouTube, 57 min",
   "opusclip": {"read_minutes": 0, "balance": 3356},              # 0 when the read is reused
   "higgsfield": <hf_estimate.py plan.json --json>,               # optional: lines carry "short"
   "shorts": [{"n": 1, "title": "The $359M deal",       # a beat may carry "speaker": "Host" on two-person shows
               "start": "It was a $359 million deal.", "end": "…being good at marketing.", "length_s": 33,
               "beats": [{"n": 1, "t": 0.0, "text": "The deal and the commission",
                          "broll": "hands signing a contract", "mograph": "$359M counter", "sfx": "whoosh"}]}]}
   A short may carry "taste": ["Usually — B-roll (position:open): no B-roll over the opening line", …]: lines from
   taste.py suggest for that short, shown under its opening/ending lines so the client sees why it's planned so.
   A short may carry "hook_b": {"start": "<the other opening line>", "src_in": <source seconds>} — hook A/B: a second
   version with a different opening (one more OpusClip cut, added to the short's minutes). Only once
   `profile.py unlocked` says so.
   Batch mode: one storyboard per video, then `storyboard.py first.json --combine second.json …` for one total.
   A short that needs a written headline (weak spoken opening, or missing context; references/onscreen_copy.md) carries
   "headline": {"why": "the opening line needs context", "options": [{"text": "He paid $359M for a logo", "angle":
   "number", "from": "it was a $359 million deal"}, …3 options, different angles, recommended first], "pick": 1}
   ("from" = the clip's words that prove it, checked against source_words.json next to the storyboard; "pick" once the
   client has chosen). "cta": true shows the client's saved call to action over the last seconds.
   A beat filled from the B-roll library also has "broll_library": "<clip id>" (shown as free; leave it out of the
   Higgsfield plan).

Beats are numbered within each short and shorts across the page, so the client can say "short 3, beat 2: no
B-roll". OpusClip credit per short = max(10, its length in minutes): each cut costs at least 10 minutes; Higgsfield credit per short comes from the
hf_estimate lines (a quote, or labelled an estimate).
"""
import argparse, html, json, math, sys
from pathlib import Path
from string import Template

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import onscreen_copy   # noqa: E402
FONTS = HERE.parents[1] / "caption-clips" / "fonts" / "studio"
MIN_GRAPHIC_S = 3.0     # a beat with a graphic needs at least this long before the next beat (owner, Nov 17: a card
                        # that gets ~1 s "will be too quick" — viewers need time to read it)
OPUS_MIN_PER_CUT = 10   # OpusClip charges at least 10 minutes per submitted cut (measured Nov 17: 3 cuts of 14-40 s
                        # took exactly 30 minutes; a 61-min read + one 40 s cut took 71)
MARKS = (("broll", "var(--broll)", "B-roll"), ("mograph", "var(--mograph)", "Motion graphics"),
         ("sfx", "var(--sfx)", "Sound effect"))


def mmss(t):
    s = int(round(max(0.0, float(t))))
    return f"{s // 60}:{s % 60:02d}"


def spans_of(b, beats, j, L):
    """On-screen time of each extra on beat j (1-based), in seconds within the short. Set explicitly with
    "broll_span" / "mograph_span": [start, end] and "sfx_at": t; otherwise: B-roll 4 s from the beat (or to the next
    beat), a graphic from the beat to the next beat, a sound effect at the beat's start."""
    t = float(b.get("t", 0))
    nxt = float(beats[j]["t"]) if j < len(beats) else L
    out = {}
    if b.get("broll"):
        out["broll"] = tuple(map(float, b.get("broll_span") or (t, min(t + 4.0, nxt))))
    if b.get("mograph"):
        out["mograph"] = tuple(map(float, b.get("mograph_span") or (t, nxt)))
    if b.get("sfx"):
        at = float(b.get("sfx_at", t))
        out["sfx"] = (at, at)
    return out


def plan(sb: dict, wording=None, heard=None) -> dict:
    """Validate and work out every number the page shows. Returns {"shorts": [...], "totals": {...}, "problems": [...]}.
    wording = the client's saved copy.* fields; heard = every word of the source video, when known."""
    problems, shorts = [], []
    hf = sb.get("higgsfield") or {}
    hf_lines = hf.get("lines", [])
    for k, s in enumerate(sb.get("shorts", []), 1):
        if s.get("n") != k:
            problems.append(f"Short {k} is numbered {s.get('n')}: shorts must be numbered 1, 2, 3… in order.")
        L = float(s.get("length_s") or 0)
        if L <= 0:
            problems.append(f"Short {k} has no length.")
        beats = s.get("beats", [])
        if not beats:
            problems.append(f"Short {k} has no beats.")
        for j, b in enumerate(beats, 1):
            if b.get("n") != j:
                problems.append(f"Short {k}, beat {j} is numbered {b.get('n')}: beats restart at 1 in each short.")
            if L and float(b.get("t", 0)) > L:
                problems.append(f"Short {k}, beat {j} starts at {b.get('t')} s, after the short ends ({L:g} s).")
            for key, (a_, e_) in spans_of(b, beats, j, L).items():
                if key == "sfx":
                    continue
                if a_ < 0 or (L and e_ > L + 0.05) or e_ <= a_:
                    problems.append(f"Short {k}, beat {j}: the {key} time {mmss(a_)}–{mmss(e_)} is outside the short.")
                elif key == "mograph" and e_ - a_ < MIN_GRAPHIC_S:
                    problems.append(f"Short {k}, beat {j}: its graphic would only be on screen {e_ - a_:.1f} s — give it "
                                    f"at least {MIN_GRAPHIC_S:g} s (\"mograph_span\": [start, end]) so viewers can read it.")
            for key, _, label in MARKS:
                if key in b and not str(b[key] or "").strip():
                    problems.append(f"Short {k}, beat {j}: the {label} marker needs a few words on what it shows.")
        if s.get("headline"):
            problems += [f"Short {k}: {x}." for x in onscreen_copy.options_problems(s["headline"], heard)]
        if s.get("cta"):
            saved = (wording or {}).get("cta")
            bad = onscreen_copy.cta_problem(s["cta"], saved, sb.get("client") or "this client")
            if bad:
                problems.append(f"Short {k}: {bad}")
            else:
                s = {**s, "cta": saved}
        hf_cost = round(sum(l["subtotal"] for l in hf_lines if l.get("short") == k), 2)
        counts = {key: sum(1 for b in beats if b.get(key)) for key, _, _ in MARKS}
        counts["broll_library"] = sum(1 for b in beats if b.get("broll") and b.get("broll_library"))
        # OpusClip minutes for this short: its length rounded UP to 0.1, but never under the per-cut minimum
        layer = [(key, a_, e_, j, b.get(key)) for j, b in enumerate(beats, 1)
                 for key, (a_, e_) in spans_of(b, beats, j, L).items()]
        opus_min = max(OPUS_MIN_PER_CUT, math.ceil(round(L / 6, 6)) / 10)
        if s.get("hook_b"):          # hook A/B: the second opening is one more OpusClip cut
            if not str(s["hook_b"].get("start", "")).strip():
                problems.append(f"Short {k}: hook B needs its opening line (\"hook_b\": {{\"start\": \"…\"}}).")
            opus_min += OPUS_MIN_PER_CUT
        shorts.append({**s, "opus_min": opus_min,
                       "hf_cost": hf_cost, "counts": counts, "layer": layer})
    unassigned = round(sum(l["subtotal"] for l in hf_lines if not l.get("short")), 2)
    op = sb.get("opusclip") or {}
    opus_total = round(float(op.get("read_minutes", 0)) + sum(s["opus_min"] for s in shorts), 1)
    totals = {"shorts": len(shorts), "seconds": round(sum(float(s.get("length_s") or 0) for s in shorts)),
              "opus_minutes": opus_total, "opus_balance": op.get("balance"),
              "hf_credits": round(sum(s["hf_cost"] for s in shorts) + unassigned, 2),
              "hf_balance": hf.get("balance"), "hf_exact": hf.get("exact", True) if hf_lines else True}
    totals["hf_fits"] = totals["hf_balance"] is None or totals["hf_credits"] <= totals["hf_balance"] + 1e-9
    totals["opus_fits"] = totals["opus_balance"] is None or totals["opus_minutes"] <= totals["opus_balance"]
    return {"shorts": shorts, "totals": totals, "problems": problems}


ICONS = {   # small illustrations of what is on screen (inline SVG, dark ink on the bar colour)
    "broll": '<svg viewBox="0 0 16 12" width="16" height="12"><rect x=".5" y=".5" width="15" height="11" rx="1.5" fill="none" stroke="currentColor"/><rect x="4" y="2.5" width="8" height="7" fill="currentColor" opacity=".35"/><g fill="currentColor"><rect x="1.5" y="2" width="1.3" height="1.3"/><rect x="1.5" y="5.3" width="1.3" height="1.3"/><rect x="1.5" y="8.6" width="1.3" height="1.3"/><rect x="13.2" y="2" width="1.3" height="1.3"/><rect x="13.2" y="5.3" width="1.3" height="1.3"/><rect x="13.2" y="8.6" width="1.3" height="1.3"/></g></svg>',
    "mograph": '<svg viewBox="0 0 16 12" width="16" height="12"><rect x=".5" y="1.5" width="15" height="9" rx="2.5" fill="currentColor" opacity=".25" stroke="currentColor"/><rect x="2.5" y="4" width="8" height="1.6" rx=".8" fill="currentColor"/><rect x="2.5" y="7" width="5" height="1.6" rx=".8" fill="currentColor" opacity=".6"/></svg>',
    "sfx": '<svg viewBox="0 0 16 12" width="14" height="11"><path d="M1 4h3l4-3v10L4 8H1z" fill="currentColor"/><path d="M10.5 3.5a3.5 3.5 0 0 1 0 5M12.5 1.5a6 6 0 0 1 0 9" fill="none" stroke="currentColor" stroke-width="1.2"/></svg>',
}
LANE_NAME = {"broll": "B-roll", "mograph": "Graphics", "sfx": "Sound"}
LANE_COLOR = {"broll": "var(--broll)", "mograph": "var(--mograph)", "sfx": "var(--sfx)"}


def layer_html(layer, L):
    """Exact-time lanes under the beats: when each extra is on screen, with its times and a small illustration."""
    if not layer or not L:
        return f'<div class="ruler"><span>0:00</span><span>{mmss(L)}</span></div>'
    pct = lambda t: f"{100 * max(0.0, min(L, t)) / L:.3f}%"
    rows = []
    for key in ("broll", "mograph", "sfx"):
        items = [x for x in layer if x[0] == key]
        if not items:
            continue
        marks = []
        for _, a, e, j, what in items:
            tip = html.escape(f"beat {j}: {what}")
            if key == "sfx":
                marks.append(f'<div class="cue" style="left:{pct(a)}" title="{tip}">{ICONS[key]}<span>{mmss(a)}</span></div>')
            else:
                label = f'{ICONS[key]}<span>{mmss(a)}–{mmss(e)}</span>'
                if (e - a) / L < 0.16:      # too narrow for its label: show the times just after the bar
                    marks.append(f'<div class="bar" style="left:{pct(a)};width:{pct(e - a)};background:{LANE_COLOR[key]}" '
                                 f'title="{tip}"></div><div class="bar-out" style="left:calc({pct(e)} + 6px);'
                                 f'color:{LANE_COLOR[key]}">{label}</div>')
                else:
                    marks.append(f'<div class="bar" style="left:{pct(a)};width:{pct(e - a)};background:{LANE_COLOR[key]}" '
                                 f'title="{tip}">{label}</div>')
        rows.append(f'<div class="lane"><div class="lane-name">{LANE_NAME[key]}</div><div class="lane-track">{"".join(marks)}</div></div>')
    ticks = "".join(f'<span class="tick" style="left:{pct(t)}">{mmss(t)}</span>' for t in range(0, int(L) + 1, 5)
                    if L - t > max(2.0, 0.06 * L))           # leave room for the end time
    return (f'<div class="layer">{"".join(rows)}<div class="lane"><div class="lane-name"></div>'
            f'<div class="lane-track scale">{ticks}<span class="tick end" style="left:100%">{mmss(L)}</span></div></div></div>')


def headline_html(h):
    """The headline options, recommended (or chosen) one marked."""
    if not h:
        return ""
    e, pick = html.escape, h.get("pick")
    rows = "".join(
        f'<div class="opt{" best" if i == (pick or 1) else ""}"><span class="optn">{"ABC"[i - 1]}</span><div><b>{e(o["text"])}</b>'
        f'<span>{e(o["angle"])}{" · chosen" if pick == i else " · recommended" if i == 1 and not pick else ""} · '
        f'from “{e(o["from"])}”</span></div></div>' for i, o in enumerate(h["options"], 1))
    return f'<div class="heads"><em>Headline on screen, first 3 s</em><span class="why">{e(h["why"])}</span>{rows}</div>'


def g(n):
    return f"{n:g}"


def render_html(sb: dict, p: dict) -> str:
    e = html.escape
    t = p["totals"]
    tot = [f'<div class="tot"><b>{t["shorts"]}</b><span>shorts · {mmss(t["seconds"])} total</span></div>',
           f'<div class="tot{"" if t["opus_fits"] else " over"}"><b>{g(t["opus_minutes"])} min</b>'
           f'<span>OpusClip{" of " + g(t["opus_balance"]) if t["opus_balance"] is not None else ""}</span></div>']
    if sb.get("higgsfield"):
        lab = "Higgsfield" + ("" if t["hf_exact"] else " (estimate)")
        tot.append(f'<div class="tot{"" if t["hf_fits"] else " over"}"><b>{g(t["hf_credits"])}</b>'
                   f'<span>{lab}{" of " + g(t["hf_balance"]) if t["hf_balance"] is not None else ""}</span></div>')
    cards = []
    for s in p["shorts"]:
        L = float(s.get("length_s") or 0)
        bs = s.get("beats", [])
        beats = []
        for j, b in enumerate(bs):
            end = float(bs[j + 1]["t"]) if j + 1 < len(bs) else L
            dur = max(0.5, end - float(b.get("t", 0)))
            cols = [c for k, c, _ in MARKS if b.get(k)]
            if not cols:
                bg = ""
            elif len(cols) == 1:
                bg = f"background:{cols[0]};"
            else:   # several markers: equal diagonal bands of each colour
                n = len(cols)
                stops = ",".join(f"{c} {100 * i / n:.0f}% {100 * (i + 1) / n:.0f}%" for i, c in enumerate(cols))
                bg = f"background:linear-gradient(135deg,{stops});"
            lib = lambda k: " · from library, 0 credits" if k == "broll" and b.get("broll_library") else ""
            labels = "".join(f'<div class="bl">{label}{lib(k)}</div><div class="bd">{e(str(b[k]))}</div>'
                             for k, _, label in MARKS if b.get(k))
            beats.append(f'<div class="beat{" marked" if cols else ""}" style="flex:{dur:.2f} 1 0;{bg}">'
                         f'<div class="bh"><span class="bn">{b["n"]}</span><span class="bt">{mmss(b.get("t", 0))}</span></div>'
                         + (f'<div class="bs">{e(str(b["speaker"]))}</div>' if b.get("speaker") else "")
                         + f'<div class="bx">{e(b.get("text", ""))}</div>{labels}</div>')
        thumb = s.get("thumb")
        thumb_html = (f'<div class="thumb"><img src="{Path(thumb).resolve().as_uri()}" alt=""><span class="num">{s["n"]}</span></div>'
                      if thumb and Path(thumb).exists() else f'<div class="thumb empty"><span class="num">{s["n"]}</span></div>')
        c = s["counts"]
        side = [f'<div><b>{mmss(L)}</b> long</div>', f'<div>OpusClip <b>{g(s["opus_min"])} min</b></div>']
        if sb.get("higgsfield"):
            side.append(f'<div>Higgsfield <b>{g(s["hf_cost"])}</b></div>')
        side.append(f'<div>{c["broll"]} B-roll · {c["mograph"]} graphics · {c["sfx"]} SFX</div>'
                    + (f'<div>{c["broll_library"]} B-roll from your library (free)</div>' if c["broll_library"] else ""))
        cards.append(f'''<section class="short">{thumb_html}<div class="main">
<div class="title">Short {s["n"]} · {e(s.get("title", ""))}</div>
<div class="lines"><div class="line"><em>Opens on</em>“{e(s.get("start", ""))}”</div>
<div class="line"><em>Ends on</em>“{e(s.get("end", ""))}”</div></div>
{"".join(f'<div class="taste">{e(x)}</div>' for x in s.get("taste", []))}
{f'<div class="taste hook">Hook B opens on “{e(s["hook_b"]["start"])}” — a second version of this short, named _B</div>' if s.get("hook_b") else ""}
{headline_html(s.get("headline"))}{f'<div class="taste cta">Last seconds, on screen: “{e(s["cta"])}”</div>' if s.get("cta") else ""}
<div class="track">{"".join(beats)}</div>{layer_html(s["layer"], L)}</div>
<div class="side">{"".join(side)}</div></section>''')
    notes = []
    if read := (sb.get("opusclip") or {}).get("read_minutes"):
        notes.append(f"OpusClip total includes reading the full video ({g(read)} min).")
    else:
        notes.append("OpusClip already has this video: no read cost.")
    if sb.get("higgsfield") and not t["hf_exact"]:
        notes.append("Higgsfield figures are estimates from its price list, not live quotes.")
    if not t["hf_fits"] or not t["opus_fits"]:
        notes.append('<span class="warn">More than the current balance: see the options before approving.</span>')
    return Template((HERE / "storyboard_template.html").read_text()).substitute(
        title=e(sb.get("title", "Storyboard")), subtitle=e(" · ".join(x for x in (sb.get("client"), sb.get("source")) if x)),
        fonts=FONTS.as_uri(), totals="".join(tot), shorts="\n".join(cards), footnote=" ".join(notes))


def export(html_path: Path, out: Path):
    from playwright.sync_api import sync_playwright
    sys.path.insert(0, str(HERE))
    import browser
    with sync_playwright() as pw:
        b = browser.launch(pw)
        pg = b.new_page(viewport={"width": 1056, "height": 816}, device_scale_factor=2)
        pg.goto(html_path.as_uri())
        pg.wait_for_load_state("networkidle")
        # one page per video: the PDF page is as tall as the storyboard (at least Letter landscape)
        h = max(816, pg.evaluate("document.querySelector('.page').scrollHeight"))
        pg.pdf(path=str(out.with_suffix(".pdf")), width="11in", height=f"{h / 96 + 0.02:.2f}in", print_background=True)
        pg.screenshot(path=str(out.with_suffix(".png")), full_page=True)
        b.close()


def combine(totals_list):
    """One estimate for a batch: the videos' storyboards added up, checked against one balance (the same accounts)."""
    t = {"videos": len(totals_list), "shorts": sum(x["shorts"] for x in totals_list),
         "seconds": sum(x["seconds"] for x in totals_list),
         "opus_minutes": round(sum(x["opus_minutes"] for x in totals_list), 1),
         "hf_credits": round(sum(x["hf_credits"] for x in totals_list), 2),
         "opus_balance": next((x["opus_balance"] for x in totals_list if x.get("opus_balance") is not None), None),
         "hf_balance": next((x["hf_balance"] for x in totals_list if x.get("hf_balance") is not None), None),
         "hf_exact": all(x["hf_exact"] for x in totals_list)}
    t["opus_fits"] = t["opus_balance"] is None or t["opus_minutes"] <= t["opus_balance"]
    t["hf_fits"] = t["hf_balance"] is None or t["hf_credits"] <= t["hf_balance"] + 1e-9
    return t


def context(sb, folder):
    """(the client's saved wording, every word of the source video or None)."""
    import importlib.util
    sp = importlib.util.spec_from_file_location("sfs_profile", HERE / "profile.py")
    prof = importlib.util.module_from_spec(sp); sp.loader.exec_module(prof)
    f = folder / "source_words.json"
    d = json.loads(f.read_text()) if f.exists() else None
    words = d.get("words") if isinstance(d, dict) else d
    return (prof.wording(sb["client"]) if sb.get("client") else {}), " ".join(w["word"] for w in words) if words else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("storyboard")
    ap.add_argument("--out", help="output path without extension (writes .html, .pdf, .png)")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--combine", nargs="+", metavar="STORYBOARD",
                    help="batch mode: print one combined estimate for this and these other storyboards")
    a = ap.parse_args()
    if a.combine:
        boards = [(json.loads(Path(f).read_text()), Path(f).resolve().parent) for f in [a.storyboard, *a.combine]]
        plans = [plan(sb, *context(sb, d)) for sb, d in boards]
        bad = [q for pl in plans for q in pl["problems"]]
        if bad:
            print("\n".join(bad), file=sys.stderr); sys.exit(2)
        print(json.dumps(combine([pl["totals"] for pl in plans]), indent=1))
        return
    sb = json.loads(Path(a.storyboard).read_text())
    p = plan(sb, *context(sb, Path(a.storyboard).resolve().parent))
    if p["problems"]:
        print("\n".join(p["problems"]), file=sys.stderr)
        sys.exit(2)
    if a.check or not a.out:
        print(json.dumps(p["totals"], indent=1))
        return
    out = Path(a.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".html").write_text(render_html(sb, p))
    export(out.with_suffix(".html"), out)
    print(json.dumps({"pdf": str(out.with_suffix(".pdf")), "png": str(out.with_suffix(".png")), **p["totals"]}))


if __name__ == "__main__":
    main()
