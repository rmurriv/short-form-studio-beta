#!/usr/bin/env python3
"""Short-Form Studio — checks for the words shown on a short: headline options, card text, the call to action.
The writing guide is references/onscreen_copy.md. Used by storyboard.py and motion/cards.py; by hand:

  onscreen_copy.py "Your roof is older than you think" [--from "<the clip's words that prove it>"]
"""
import argparse, json, re, sys

ANGLES = ("pain", "benefit", "curiosity", "story", "number")
OPTIONS, MAX_WORDS, LINE_WORDS = 3, 8, 7
PADDING = {"really", "very", "just", "actually", "basically", "literally", "simply", "truly", "totally", "absolutely",
           "definitely", "incredibly", "extremely"}
SCALE = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6, "b": 1e9, "billion": 1e9, "hundred": 1e2}
FIGURE = r"(\d[\d,]*(?:\.\d+)?)\s*(k|m|b|thousand|million|billion|hundred)?(?![a-z\d])"
SPOKEN = set("one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen "
             "eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand million billion "
             "half dozen double triple".split())


def plain(text):
    return [w for w in (re.sub(r"[^a-z0-9$%']", "", x.lower().replace("\u2019", "'")) for x in str(text).split()) if w]


def said(phrase, heard):
    """The phrase is in the spoken words, in order and next to each other."""
    p, h = plain(phrase), plain(heard)
    return bool(p) and any(h[i:i + len(p)] == p for i in range(len(h) - len(p) + 1))


def figures(text):
    """The numbers written in a text, as values: "$5K" and "5,000" are the same."""
    out = set()
    for n, unit in re.findall(FIGURE, str(text).lower()):
        out.add(round(float(n.replace(",", "")) * SCALE.get(unit, 1), 4))
    return out


def unheard(text, heard):
    """Figures in the text that the speaker doesn't say. Numbers spoken as words ("five thousand") can't be compared, so
    when there are any the figure is left to the reader."""
    extra = figures(re.sub(r"^\s*\d+[.)]\s", "", str(text))) - figures(heard)      # "1. " is only a list number
    words = re.sub(FIGURE, " ", str(heard).lower())              # "$359 million" is a figure, not a number in words
    return [] if set(re.findall(r"[a-z]+", words)) & SPOKEN else sorted(extra)


def notes(text, limit=LINE_WORDS):
    """Things worth a second look. Never a refusal."""
    words = plain(text)
    out = [f"{len(words)} words: try {limit} or fewer"] if len(words) > limit else []
    pad = [w for w in words if w in PADDING]
    return out + ([f"padding: {', '.join(pad)}"] if pad else [])


def headline_problem(text, proof):
    """Why this headline can't be used, or None. proof = the clip's own words that back it up."""
    if not plain(text):
        return "the headline is empty"
    if len(plain(text)) > MAX_WORDS:
        return f'"{text}" has {len(plain(text))} words: {MAX_WORDS} at most'
    if not plain(proof):
        return f'"{text}" needs "from": the words in the clip that prove it'
    bad = unheard(text, proof)
    if bad:
        return f'"{text}" uses {", ".join(f"{x:g}" for x in bad)}, which isn\'t in the words that should prove it'
    return None


def options_problems(headline, heard=None):
    """Problems with a short's headline block on the storyboard: {"why", "options": [{"text","angle","from"} x3], "pick"}."""
    opts, out = headline.get("options") or [], []
    if not str(headline.get("why") or "").strip():
        out.append('say why it needs a headline ("why"): a weak spoken opening, or missing context')
    if len(opts) != OPTIONS:
        out.append(f"offer {OPTIONS} headline options, the recommended one first (there are {len(opts)})")
    angles = [o.get("angle") for o in opts]
    out += [f"unknown headline angle {x!r}: {', '.join(ANGLES)}" for x in angles if x not in ANGLES]
    if len(set(angles)) < len(angles):
        out.append("each headline option needs a different angle")
    for o in opts:
        p = headline_problem(o.get("text", ""), o.get("from", ""))
        if p:
            out.append(p)
        elif heard and not said(o["from"], heard):
            out.append(f'"{o["from"]}" isn\'t said in the video, so it can\'t back up "{o["text"]}"')
    if headline.get("pick") is not None and headline["pick"] not in range(1, len(opts) + 1):
        out.append("\"pick\" is the number of the chosen headline option")
    return out


def cta_problem(text, saved, client):
    """The call to action on screen is the client's own, worded as saved."""
    if not saved:
        return (f"{client} has no saved call to action, so none goes on screen. Ask them for one, then: "
                f'profile.py save "{client}" --set copy.cta="…"')
    if text is not True and text != saved:
        return f'the call to action must be worded as saved for {client}: "{saved}"'
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("text"); ap.add_argument("--from", dest="proof", default="")
    a = ap.parse_args()
    p = headline_problem(a.text, a.proof)
    print(json.dumps({"ok": not p, "problem": p, "look_again": notes(a.text, MAX_WORDS)}))
    return 1 if p else 0


if __name__ == "__main__":
    sys.exit(main())
