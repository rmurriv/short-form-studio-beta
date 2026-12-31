"""glide.py — the "blur-glide" caption entrance, the default way captions arrive.

  word    rises ~26 px into its final place while it fades in and comes into focus (~0.3 s)
  phrase  (a caption holding a payoff word) glides in from the right or from above, heavily blurred, and settles
          slowly (~0.6 s). Never from the left: each new word would close the gap to the one before it
Captions leave on a hard cut. The moves are eased: libass can only move text at a constant speed, so each entrance
is written as a run of 30 ms steps along the easing curve, then one still event for the rest of the caption.

Every word gets its own events holding the WHOLE line with only that word visible, so the line never re-flows.
"""
STEP = 0.03
WORD = {"dur": 0.30, "fade": 0.14, "dx": 0, "dy": 26, "blur": 0.5, "ease": (.2, .75, .25, 1)}
PHRASE = {"dur": 0.60, "fade": 0.16, "dx": 110, "dy": -70, "blur": 1.0, "ease": (.16, .84, .28, 1)}


def bezier(x1, y1, x2, y2):
    """CSS cubic-bezier(x1,y1,x2,y2) as a function 0..1 -> 0..1."""
    def at(a, b, t):
        return 3 * a * t * (1 - t) ** 2 + 3 * b * t * t * (1 - t) + t ** 3

    def f(x):
        if x <= 0 or x >= 1:
            return float(min(1, max(0, x)))
        lo, hi = 0.0, 1.0
        for _ in range(30):
            m = (lo + hi) / 2
            lo, hi = (m, hi) if at(x1, x2, m) < x else (lo, m)
        return at(y1, y2, (lo + hi) / 2)
    return f


def steps(onset, end, kind, scale, blur_px, slide=0):
    """[(t0, t1, dx0, dy0, dx1, dy1, blur0, blur1, opacity0, opacity1)] from `onset` to `end`: the entrance in short
    steps, then one still step. Offsets are from the resting place; `slide`: a phrase
    comes from this far to the right (px at 1080 wide); 0 = from above."""
    m = PHRASE if kind == "phrase" else WORD
    ease, blur = bezier(*m["ease"]), blur_px * m["blur"]
    dx, dy = (min(slide, m["dx"]), 0) if kind == "phrase" and slide else (0, m["dy"])

    def state(t):
        q = 1 - ease((t - onset) / m["dur"])              # 1 = just starting, 0 = settled
        return dx * q * scale, dy * q * scale, blur * q ** .8 * scale, min(1.0, max(0.0, (t - onset) / m["fade"]))
    out, t, stop = [], onset, min(end, onset + m["dur"])
    while t < stop - 0.005:
        u = min(stop, round(t + STEP, 2))
        (x0, y0, b0, o0), (x1, y1, b1, o1) = state(t), state(u)
        out.append((t, u, x0, y0, x1, y1, b0, b1, o0, o1))
        t = u
    if end > t + 0.005:
        out.append((t, end, 0, 0, 0, 0, 0, 0, 1.0, 1.0))
    return out
