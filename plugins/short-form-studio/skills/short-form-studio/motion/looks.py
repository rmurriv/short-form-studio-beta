"""Short-Form Studio — the three card looks. cards.py builds them from a card's "beats" (one shown at a time):

  number   {"number": "2", "text": "Save your money", "on": "save"}        a step or a figure: huge, straight on the picture
  picture  {"picture": "coins", "text": "Save", "small": "Step 2", "on": "save"}   something you can picture: a moving drawing
  term     {"term": "Net worth", "means": "What you own minus what you owe", "on": "net worth"}   a word to explain: glass card

White text with a dark shadow and one accent colour, so they read on dark and bright footage alike.
"""
import html
import re

KINDS = ("number", "picture", "term")
NUMBER_CHARS, TEXT_CHARS, SMALL_CHARS, TERM_CHARS, MEANS_CHARS = 7, 24, 16, 26, 64
BEAT_S = 0.95            # the shortest a beat may stay before the next one takes its place
TERM_S = 3.0             # a definition has to be read

A, D, L, W = "var(--pop)", "var(--pop-deep)", "var(--pop-pale)", "#fff"


def _coin(x, y):
    return (f'<path d="M{x - 40} {y}v11a40 13 0 0 0 80 0v-11z" fill="{D}"/><ellipse cx="{x}" cy="{y}" rx="40" ry="13" fill="{A}"/>'
            f'<ellipse cx="{x}" cy="{y}" rx="28" ry="8" fill="none" stroke="{L}" stroke-width="3"/>')


def _bar(x, h, fill):
    return f'<rect x="{x}" y="{206 - h}" width="52" height="{h}" rx="10" fill="{fill}"/>'


# Original drawings on a 300 x 220 field, as parts that arrive one after another.
PICTURES = {
    "coins": [_coin(x, 196 - i * 20) for x, n in ((50, 2), (150, 4), (250, 7)) for i in range(n)],
    "job": [f'<rect x="50" y="66" width="200" height="136" rx="22" fill="{A}"/>',
            f'<path d="M116 66V48a16 16 0 0 1 16-16h36a16 16 0 0 1 16 16v18" fill="none" stroke="{W}" stroke-width="14"/>',
            f'<path d="M50 116h200v14c-60 26-140 26-200 0z" fill="{D}"/>',
            f'<rect x="132" y="118" width="36" height="34" rx="9" fill="{W}"/>'],
    "growth": [_bar(24, 52, D), _bar(92, 88, D), _bar(160, 128, A), _bar(228, 176, A),
               f'<path d="M20 116 96 80l56 8 92-72M206 12h42v42" fill="none" stroke="{W}" stroke-width="12" stroke-linecap="round" stroke-linejoin="round"/>'],
    "decline": [_bar(24, 176, A), _bar(92, 128, A), _bar(160, 88, D), _bar(228, 46, D),
                f'<path d="M34 12l80 60 56-6 82 76M252 100v42h-42" fill="none" stroke="{W}" stroke-width="12" stroke-linecap="round" stroke-linejoin="round"/>'],
    "calendar": [f'<rect x="54" y="30" width="192" height="176" rx="24" fill="{W}"/>',
                 f'<path d="M54 82V54a24 24 0 0 1 24-24h144a24 24 0 0 1 24 24v28z" fill="{A}"/>',
                 f'<path d="M100 16v32M200 16v32" stroke="{D}" stroke-width="14" stroke-linecap="round"/>',
                 f'<path d="M108 144l30 30 56-58" fill="none" stroke="{A}" stroke-width="18" stroke-linecap="round" stroke-linejoin="round"/>'],
    "house": [f'<path d="M74 100h152v106H74z" fill="{W}"/>', f'<path d="M150 14 40 112h220z" fill="{A}" stroke="{A}" stroke-width="12" stroke-linejoin="round"/>',
              f'<path d="M128 206v-52a10 10 0 0 1 10-10h24a10 10 0 0 1 10 10v52z" fill="{D}"/>'],
    "phone": [f'<rect x="98" y="8" width="104" height="204" rx="24" fill="{W}"/>', f'<rect x="108" y="20" width="84" height="180" rx="15" fill="{D}"/>',
              f'<rect x="60" y="54" width="180" height="46" rx="18" fill="{A}"/>', f'<rect x="60" y="112" width="180" height="46" rx="18" fill="{A}"/>',
              f'<path d="M84 77h92M84 135h66" stroke="{W}" stroke-width="10" stroke-linecap="round"/>'],
    "check": [f'<circle cx="150" cy="110" r="98" fill="{A}"/>',
              f'<path d="M100 114l36 36 66-74" fill="none" stroke="{W}" stroke-width="24" stroke-linecap="round" stroke-linejoin="round"/>'],
}


def _line_drawings():
    import explainer                       # its drawings are shared: a white line on a disc of the accent
    return explainer.ICONS


def pictures():
    return sorted(set(PICTURES) | set(_line_drawings()))


def parts(name):
    if name in PICTURES:
        return PICTURES[name]
    return [f'<circle cx="150" cy="110" r="104" fill="{A}"/>',
            f'<g transform="translate(88 48) scale(1.24)" fill="none" stroke="{W}" stroke-width="7" stroke-linecap="round" stroke-linejoin="round">'
            f'{_line_drawings()[name]}</g>']


def kind(beat):
    return next((k for k in KINDS if beat.get(k)), None)


def words_of(beat):
    return beat["term"] if kind(beat) == "term" else beat["text"]


def check(card):
    """Raises ValueError when a card's beats can't be drawn; else the same card with the "lines" cards.py times it by."""
    beats = card["beats"]
    if not isinstance(beats, list) or not beats:
        raise ValueError('"beats" is a list with at least one beat')
    for clash in ("lines", "title", "eyebrow", "mark"):
        if card.get(clash):
            raise ValueError(f'a card with "beats" has no "{clash}": the beats are the whole card')
    for i, b in enumerate(beats, 1):
        k = kind(b) if isinstance(b, dict) else None
        if not k or not b.get("on"):
            raise ValueError(f'beat {i} needs "on" (its spoken phrase) and one of {", ".join(KINDS)}')
        for key, most in {"number": (("number", NUMBER_CHARS), ("text", TEXT_CHARS)), "picture": (("text", TEXT_CHARS), ("small", SMALL_CHARS)),
                          "term": (("term", TERM_CHARS), ("means", MEANS_CHARS))}[k]:
            if key != "small" and not str(b.get(key) or "").strip():
                raise ValueError(f'beat {i} ({k}) needs "{key}"')
            if len(str(b.get(key) or "")) > most:
                raise ValueError(f'beat {i}: "{b[key]}" is too long, {most} characters at most')
        if k == "picture" and b["picture"] not in pictures():
            raise ValueError(f'beat {i}: no drawing called "{b["picture"]}". There are: {", ".join(pictures())}. '
                             'If none shows the idea, use "number" or "term"')
    return {**card, "lines": [[words_of(b), b["on"]] for b in beats]}


def too_quick(card, times, end):
    """A beat replaced before it can be read, as a sentence, or None. times = when each beat's phrase is said."""
    for i, (b, t, nxt) in enumerate(zip(card["beats"], times, times[1:] + [None]), 1):
        need = TERM_S if kind(b) == "term" else BEAT_S if nxt is not None else 0
        held = (end if nxt is None else nxt - .5) - t + (.35 if kind(b) == "term" else 0)
        if held < need - .005:
            return f'beat {i} ("{words_of(b)}") is only up for {held:.2f} s, {need:g} s at least: ' + \
                   ("give the definition a card of its own and end it later" if kind(b) == "term" else "leave out a beat, or join two")
    return None


def _accented(text, key=None):
    """The text on one or two even lines, its key word (default: the last word) in the accent."""
    w = text.split()
    key = (key or (w[-1] if len(w) > 1 else "")).lower()
    cut = min(range(1, len(w)), key=lambda i: abs(len(" ".join(w[:i])) - len(" ".join(w[i:])))) if len(text) > 11 and len(w) > 1 else len(w)
    out = "<br>".join(html.escape(" ".join(x)) for x in (w[:cut], w[cut:]) if x)
    k = html.escape(key).replace(" ", r"(?: |<br>)")
    return re.sub(rf"(?i)(?<![\w&]){k}(?!\w)", lambda m: f"<b>{m.group(0)}</b>", out, count=1) if key else out


def build(cid, card, times):
    """(html, js lines) for a card's beats. Every piece rises into focus on its word and makes way for the next."""
    body, js = "", []
    for i, (b, t) in enumerate(zip(card["beats"], times)):
        n, k = f"{cid}b{i}", kind(b)
        put = lambda pid, at: js.append(f"pop($('{pid}'),t,{at:.2f});")
        if k == "number":
            num = str(b["number"]).strip()
            stack = " stacked" * (len(num) > 2)
            inner = f'<div class="n-num" id="{n}n">{html.escape(num)}</div><div class="n-text" id="{n}t">{_accented(b["text"], b.get("key"))}</div>'
            put(n + "n", t - .4); put(n + "t", t - .3)
        elif k == "picture":
            ps, stack = parts(b["picture"]), ""
            step = min(.07, .5 / len(ps))
            svg = "".join(f'<g class="part" id="{n}p{j}">{p}</g>' for j, p in enumerate(ps))
            for j in range(len(ps)):
                put(f"{n}p{j}", t - .45 + j * step)
            small = f'<div class="p-small">{html.escape(b["small"])}</div>' if b.get("small") else ""
            inner = f'<svg class="p-draw" viewBox="0 0 300 220">{svg}</svg><div class="n-text" id="{n}t">{small}{_accented(b["text"], b.get("key") or chr(0))}</div>'
            put(n + "t", t - .3)
        else:
            stack = " glass"
            inner = f'<div class="t-term" id="{n}t">{html.escape(b["term"])}</div><div class="t-means" id="{n}m">{html.escape(b["means"])}</div>'
            put(n + "t", t - .3); put(n + "m", t)
        body += f'<div class="beat {k}{stack}" data-beat="{n}">{inner}</div>'
        out = times[i + 1] - .5 if i + 1 < len(times) else None
        js.append(f"beat('{n}',t,{t - .5:.2f},{'null' if out is None else f'{out:.2f}'});")
    return f'<div class="stage">{body}</div>', js


CSS = """
/* the three looks (motion/looks.py) */
.card.free { background:none; border:0; box-shadow:none; padding:0; color:#fff;
  --pop-deep:color-mix(in srgb, var(--pop) 62%, #000); --pop-pale:color-mix(in srgb, var(--pop) 30%, #fff); }
.stage { display:grid; justify-items:center; align-items:center; }
.beat { grid-area:1/1; width:max-content; display:flex; align-items:center; gap:.8em; opacity:0; }
.beat b { font-weight:inherit; color:var(--pop); }
.n-num { font-size:6.2em; font-weight:900; line-height:.76; letter-spacing:-.06em; color:var(--pop); text-shadow:0 .02em .1em rgba(0,0,0,.7); }
.n-text { font-size:2.4em; font-weight:900; line-height:.96; letter-spacing:-.05em; text-align:left; text-shadow:0 0 .05em rgba(0,0,0,.85), 0 .03em .14em rgba(0,0,0,.75), 0 .05em .42em rgba(0,0,0,.6); }
.beat.stacked { flex-direction:column; gap:.55em; } .beat.stacked .n-num { font-size:4.2em; } .beat.stacked .n-text { font-size:1.5em; text-align:center; }
.p-draw { width:7.2em; height:5.28em; overflow:visible; filter:drop-shadow(0 .14em .3em rgba(0,0,0,.6)); }
.part { transform-box:fill-box; transform-origin:50% 100%; }
.p-small { font-size:.38em; font-weight:800; letter-spacing:-.01em; color:var(--pop); margin-bottom:.35em; }
.beat.glass { width:15.6em; max-width:100%; flex-direction:column; gap:.3em; padding:.8em 1em .85em; border-radius:1.05em; text-align:center;
  border:2px solid rgba(255,255,255,.4); box-shadow:0 .5em 1.2em rgba(0,0,0,.4), inset 0 2px 0 rgba(255,255,255,.5);
  background:linear-gradient(160deg, rgba(255,255,255,.24), rgba(255,255,255,.05) 45%, rgba(255,255,255,.13)), rgba(14,14,18,.74); }
.t-term { font-size:1.55em; font-weight:800; line-height:1.05; letter-spacing:-.04em; color:var(--pop); }
.t-means { font-size:.98em; font-weight:600; line-height:1.18; letter-spacing:-.02em; text-wrap:balance; }
.card.free .cta { position:relative; top:0; margin-top:.5em; }
</style>"""

JS = """
// one beat of a card: shown from a, makes way at b (null = stays), and shrinks to fit the free width
function beat(n,t,a,b){ const el=document.querySelector(`[data-beat="${n}"]`), room=el.closest('.stage').parentElement.clientWidth;
  if(el.room!==room){ el.room=room; el.style.fontSize='1em'; const w=el.offsetWidth; if(w>room) el.style.fontSize=(room/w*.995).toFixed(4)+'em'; }
  const g=el.classList.contains('glass'), p=g?P(t,a,a+.6):(t>=a?1:0), q=b===null?0:P(t,b,b+.3);
  el.style.opacity=(Math.min(1,p*1.6)*(1-q)).toFixed(4); el.style.transform=`translateY(${((1-p)*60-q*34).toFixed(2)}px)`;
  el.style.filter=`blur(${((g?SOFT(p)*14:0)+q*10).toFixed(2)}px)`; }
"""
