#!/usr/bin/env python3
"""Short-Form Studio — build an "Editorial Light" graphics page (10_WORK/motion/anim.html) from a beat list.

  editorial_light.py <clip project> <editorial.json> [--client "<client>"] [--no-captions] [--words <words.json>]

Editorial Light is a whole-frame preset (motion/editorial_light.html): the page moves the speaker between three
layouts and draws its own captions, so the short it goes on must be rendered WITHOUT captions (the "plate").
  full   = talking head fills the frame; graphics over the chest, or a top-third slam word
  split  = speaker in a rounded box on the bottom half; graphics on a white grid canvas on top
  canvas = full-screen graphic statement; speaker hidden

editorial.json:
  {"face_y": 0.33,                         # where the eyes are, as a fraction of frame height (look at a frame)
   "captions": true,                       # pill captions, spoken word in the accent colour (default on)
   "hook": {"top": "SALES", "bottom": "can hurt.", "until": "+2.2"},   # on screen from frame 1 (the thumbnail);
                                           # the top word sits BEHIND the speaker's head ("behind": false to turn off)
   "beats": [                              # in order; start/end are the short's own words (or seconds)
     {"type": "card", "start": "<phrase>", "end": "<phrase>|+N|end", "eyebrow": "THE BIG ISSUE",
      "title": "optional", "lines": [["Your foundation isn't *strong enough.*", "foundation"]]},
     {"type": "stack", "start": "...", "end": "...", "items": [["$10K A MONTH", "ten"], ["✓ 1-2 clients a month", "clients"]],
      "footer": ["ENOUGH EFFORT • PROCESSES • TOOLS", "effort"]},
     {"type": "statement", "start": "...", "end": "...", "text": "But an extra *20 people?*",
      "pill": ["IT CAN DESTROY YOUR BUSINESS", "destroy"]},
     {"type": "slam", "start": "bottleneck", "end": "+1.4", "text": "BOTTLENECK"}]}
  Optional per beat: "layout": "full" | "split" | "canvas" (defaults: card→full, slam→full, stack→split,
  statement→split; use canvas for the one closing statement), "y": <px> to move it, "behind": true to
  draw it behind the speaker (a cutout of the speaker is laid over it; best for a slam word in the top third).
  Text markup: *words* = serif italic accent · __words__ = accent underline. Only the speaker's own words, UI
  labels, or numbers the speaker says: never invented statistics.

Rules it enforces: cards, stacks and statements stay on screen ≥ 3 s (owner's rule), a slam ≥ 1 s; beats don't
overlap. Writes anim.html, editorial.json (this list) and events.json (for ui_sounds.py place), and sets
stages.editorial.html in manifest.json.
"""
import argparse, json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / "editorial_light.html"
FONT_DIR = HERE.parents[1] / "caption-clips" / "fonts" / "studio"
SERIF_DIR = HERE / "fonts"
sys.path.insert(0, str(HERE))
from cards import time_of, saved_style, apply_theme   # noqa: E402  (same phrase matching as cards.py)

LEAD = 0.0            # a beat moves in this early so it has settled when its word lands
SLAM_LEAD = 0.0       # a slam snaps in right on its word
LAYOUT_LEAD = 0.25     # the split starts opening this early; its text still waits for the voice
OUTD = 0.34            # exit length (matches OUTD in the template)
MIN_ON = {"poster": 0.8, "glass": 2.2, "bubbles": 2.2, "emoji": 1.0, "card": 3.0, "stack": 3.0, "statement": 3.0, "slam": 1.0}
DEFAULT_LAYOUT = {"poster": "full", "glass": "full", "bubbles": "full", "emoji": "full", "card": "full", "slam": "full", "stack": "split", "statement": "split"}
ZONES = {"full": 440, "split": 570, "canvas": 900, "slam_full_offset": -850, "hook_top": 200, "hook_top_behind": 300,
         "hook_bottom": 1110}
SPLIT_BOX = {"x": 40, "y": 930, "w": 1000, "h": 930, "r": 40}
CAPTION_Y = {"full": 1205, "split": 1470}
# Safe area shared by TikTok / Reels / Shorts (the owner's guide, scaled to 1080x1920). Keep everything that must be
# read inside SAFE; below RAIL_Y the like/comment/share buttons take the right side, so stop at RAIL_X there.
SAFE = {"x0": 54, "x1": 1026, "y0": 230, "y1": 1560}
RAIL_X, RAIL_Y = 875, 955
CAP_MAX_WORDS, CAP_MAX_CHARS, CAP_GAP = 4, 22, 0.30
_PUNCT_END = re.compile(r"[.,!?;:]$")


def out_next(beats, bt):
    """Layout of the beat after this one (a split always closes over its own graphics before a full-screen beat)."""
    i = beats.index(bt)
    return beats[i + 1]["layout"] if i + 1 < len(beats) else None


def resolve_end(words, said, a, e, end_of_short):
    if e == "end":
        return end_of_short, True
    if isinstance(e, str) and e.startswith("+"):
        return min(said + float(e[1:]), end_of_short), False
    # ends just as the next beat (usually keyed on the same phrase) moves in: ~0.1 s overlap
    return min(time_of(words, e, a) - LEAD + 0.1, end_of_short), False


def caption_groups(words, lines):
    """lines: the captions in order, e.g. "if you think" · "*word*" = accent colour · "! LINE ONE | line two" = key phrase
    that glides in, in capitals. Every spoken word must appear once, in order (checked)."""
    norm = lambda x: re.sub(r"[^a-z0-9]", "", x.lower().replace("\u2019", "'"))
    out, k = [], 0
    for i, raw in enumerate(lines):
        pos = {}
        if isinstance(raw, dict):           # {"t": "...", "x","y","align","size","w","hide","until"}
            pos = dict(raw); raw = pos.pop("t")
        em = raw.startswith("!")
        rows = []
        for part in raw.lstrip("! ").split("|"):
            row, on = [], False
            for tok in part.split():
                start = tok.startswith("*"); end = tok.endswith("*"); on = on or start
                txt = tok.strip("*")
                if k >= len(words) or norm(txt) != norm(words[k]["word"]):
                    raise ValueError(f"caption {i + 1} {raw!r}: {txt!r} but the speaker says "
                                     f"{words[k]['word'] if k < len(words) else 'nothing'!r}")
                row.append({"text": re.sub(r"[.,;:]+$", "", txt).replace("<", "&lt;"), "a": round(float(words[k]["start"]), 3), "k": on})
                on = on and not end; k += 1
            rows.append(row)
        out.append({"i": i, "em": em, "lines": rows, "a": rows[0][0]["a"], **pos,
                    "end": float(words[k - 1]["end"])})
    if k != len(words):
        raise ValueError(f"captions stop at word {k} of {len(words)} ({words[k]['word']!r})")
    for g, n in zip(out, out[1:] + [None]):
        g["b"] = round(n["a"] if n and n["a"] - g["end"] < 0.4 else g["end"] + 0.35, 3)
        if g.get("until"):                  # stays up while the next ones build around it
            g["b"] = round(time_of(words, g["until"], g["a"]), 3)
    return out


def plan(words, spec):
    end_of_short = float(words[-1]["end"]) + 0.3
    data_beats, events, problems = [], [], []
    hook = None
    if spec.get("hook"):
        h = spec["hook"]
        until = h.get("until", "+2.2")
        b, _ = resolve_end(words, 0.0, 0.0, until, end_of_short)
        hook = {"top": h["top"], "bottom": h.get("bottom", ""), "a": 0.0, "b": round(b, 3),
                "behind": bool(h.get("behind", True))}
        events.append({"kind": "card_in", "t": 0.0, "card": "hook"})
        events.append({"kind": "card_out", "t": round(b - OUTD, 3), "card": "hook"})
    prev_b = hook["b"] if hook else 0.0
    for k, d in enumerate(spec.get("beats", []), 1):
        typ = d["type"]
        if typ not in MIN_ON:
            raise ValueError(f"beat {k}: unknown type {typ!r} (card, stack, statement, slam)")
        said = time_of(words, d["start"])
        a = max(0.0, said - (SLAM_LEAD if typ == "slam" else LEAD))
        b, to_end = resolve_end(words, said, a, d.get("end", "+3.5"), end_of_short)
        if b - a < MIN_ON[typ]:
            problems.append({"beat": k, "type": typ, "seconds": round(b - a, 2), "min": MIN_ON[typ]})
        if a < prev_b - 0.12:
            problems.append({"beat": k, "type": typ, "overlaps_previous_by": round(prev_b - a, 2)})
        prev_b = b
        out = {"type": typ, "layout": d.get("layout", DEFAULT_LAYOUT[typ]), "a": round(a, 3), "b": round(b, 3),
               "to_end": to_end}
        if "y" in d:
            out["y"] = d["y"]
        if d.get("behind"):
            if out["layout"] == "canvas":
                raise ValueError(f"beat {k}: 'behind' needs the speaker on screen (layout full or split)")
            out["behind"] = True
        events.append({"kind": "card_in", "t": round(a, 3), "card": k})

        def at(item, lead=0.0):
            text, phrase = item
            t = time_of(words, phrase, a) - lead
            events.append({"kind": "line_in", "t": round(t, 3), "card": k})
            return {"text": text, "at": round(t, 3)}
        if typ == "poster":                 # big words placed freely, each one arriving as it is said
            out["items"] = []
            if d.get("lines"):              # auto layout: stacked lines, set tight, sized by the page
                out["lines"], out["base"] = d["lines"], d.get("base", 745)
                events[:] = [e for e in events if not (e["kind"] == "card_in" and e["card"] == k)]
                events += [{"kind": "line_in", "t": ln["items"][0]["at"], "card": k} for ln in d["lines"]]
            for it in d.get("items", []):
                o = {k2: v for k2, v in it.items() if k2 != "word"}
                # owner's default (Dec 2026): a big keyword sits BEHIND the speaker; "behind": false opts out
                o.setdefault("behind", float(it.get("size", 0)) >= 160 or bool(it.get("diff")))
                o["at"] = at([it["text"], it["word"]])["at"]
                out["items"].append(o)
            events[:] = [e for e in events if not (e["kind"] == "card_in" and e["card"] == k)]
        elif typ in ("glass", "bubbles"):
            out["title"] = d.get("title", "")
            out["rows"] = [{**at(x[:2]), "cls": x[2] if len(x) > 2 else ""} for x in d["rows"]]
        elif typ == "card":
            out.update({"eyebrow": d.get("eyebrow", ""), "title": d.get("title", ""),
                        "lines": [at(x) for x in d.get("lines", [])]})
        elif typ == "stack":
            out["items"] = [at(x[:2]) for x in d.get("items", [])]
            for o, x in zip(out["items"], d.get("items", [])):     # 3rd value = an emoji inside the pill
                if len(x) > 2:
                    o["icon"] = Path(x[2]).expanduser().resolve().as_uri()
            if "hero" in d:
                out["hero_i"] = d["hero"]
            if d.get("hero") is False:
                out["hero"] = False
            if d.get("emoji"):
                e = at(d["emoji"])
                out["emoji"] = {"src": Path(e["text"]).expanduser().resolve().as_uri(), "at": e["at"]}
            if d.get("footer"):
                out["footer"] = at(d["footer"])
        elif typ == "emoji":
            out["src"] = Path(d["src"]).expanduser().resolve().as_uri()
        elif typ == "statement":
            out["text"] = d["text"]
            if d.get("pill"):
                out["pill"] = at(d["pill"])
        else:
            out["text"] = d.get("text") or str(d["start"]).upper()
        if not to_end:
            events.append({"kind": "card_out", "t": round(b - OUTD, 3), "card": k})
        data_beats.append(out)

    # layout timeline: full by default; each beat brings its layout; back to full in the gaps
    lay = [{"t": 0.0, "mode": "full"}]

    def push(t, mode):
        if lay[-1]["mode"] != mode:
            lay.append({"t": round(max(t, lay[-1]["t"] + 0.01), 3), "mode": mode})
    for i, bt in enumerate(data_beats):
        push(max(0, bt["a"] - (LAYOUT_LEAD if bt["layout"] != "full" else 0)), bt["layout"])
        nxt = data_beats[i + 1]["a"] if i + 1 < len(data_beats) else None
        if not bt["to_end"] and (nxt is None or nxt - bt["b"] > 0.6
                                 or (bt["layout"] == "split" and out_next(data_beats, bt) != "split")):
            push(bt["b"] - OUTD, "full")
    return hook, data_beats, lay, sorted(events, key=lambda e: e["t"]), problems


LAST_LINE_S = 0.95      # a graphic's last line stays at least this long after it lands (owner, Dec 13)


def rushed(beats):
    """[{beat, readable_s}]: graphics whose last line leaves before it can be read."""
    out = []
    for k, b in enumerate(beats, 1):
        ats = [x["at"] for key in ("rows", "lines", "items") for x in b.get(key, []) if isinstance(x, dict) and "at" in x]
        if ats and not b["to_end"] and b["b"] - OUTD - max(ats) < LAST_LINE_S - 0.005:
            out.append({"beat": k, "type": b["type"], "readable_s": round(b["b"] - OUTD - max(ats), 2)})
    return out


def build(words, spec, theme=None, captions=True):
    hook, beats, lay, events, problems = plan(words, spec)
    data = {"face_y": float(spec.get("face_y", 0.33)), "head_y": spec.get("head_y", 690), "split_box": {**SPLIT_BOX, **spec.get("split_box", {})},
            # the behind-the-head word sits across the top of the head: its centre ~0.1 of the frame above the eyes
            "zones": {**ZONES, "hook_top_behind": round((float(spec.get("face_y", 0.33)) - 0.10) * 1920 - 105),
                      "hook_bottom": round(float(spec.get("face_y", 0.33)) * 1920 + 470),   # chest
                      **spec.get("zones", {})}, "caption_y": {**CAPTION_Y, **spec.get("caption_y", {})},
            "caption_on": bool(spec.get("captions", True)) and captions,
            "captions": caption_groups(words, spec["caption_lines"]), "hook": hook, "beats": beats, "layouts": lay,
            # seconds where the speaker is cut out (matte.py) so text can sit behind the head
            "matte": ([[0.0, hook["b"]]] if hook and hook["behind"] else []) +
                     [[b["a"], b["b"]] for b in beats if b.get("behind") or any(i.get("behind") for i in b.get("items", []) + b.get("lines", []) if isinstance(i, dict))]}
    page = (TEMPLATE.read_text().replace("{{FONT_DIR}}", FONT_DIR.as_uri()).replace("{{SERIF_DIR}}", SERIF_DIR.as_uri())
            .replace("{{DATA}}", json.dumps(data, ensure_ascii=False)))
    return apply_theme(page, theme), data, events, problems


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    ap.add_argument("spec", type=Path)
    ap.add_argument("--client", help="use this client's saved Editorial Light colours (taste.py style-save)")
    ap.add_argument("--no-captions", action="store_true", help="draw no captions (the plate already has them)")
    ap.add_argument("--words", type=Path, help="default: <project>/10_WORK/words_cut.json")
    a = ap.parse_args()
    proj = a.project.resolve()
    words = json.loads((a.words or proj / "10_WORK" / "words_cut.json").read_text())
    words = words["words"] if isinstance(words, dict) else words
    spec = json.loads(a.spec.read_text())
    style = saved_style(a.client) if a.client else {}
    theme = style.get("theme") if style.get("preset") == "editorial-light" else None
    try:
        page, data, events, problems = build(words, spec, theme, not a.no_captions)
    except ValueError as e:
        print(json.dumps({"error": str(e)})); return 2
    if problems:
        print(json.dumps({"error": "some beats are too short or overlap", "problems": problems}, indent=1)); return 2
    out = proj / "10_WORK" / "motion" / "anim.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    (out.parent / "editorial.json").write_text(json.dumps(spec, indent=1, ensure_ascii=False))
    (out.parent / "events.json").write_text(json.dumps({"events": events}, indent=1))
    mp = proj / "manifest.json"
    note = None
    if mp.exists():
        m = json.loads(mp.read_text())
        m.setdefault("stages", {})["editorial"] = {"html": str(out)}
        mp.write_text(json.dumps(m, indent=2))
        if "editorial" not in str(m.get("pipeline", "")):
            note = ("this project's pipeline has no editorial stage: render with render_frames.py final, "
                    "or start the clip with --pipeline editorial / opus-editorial")
    print(json.dumps({"html": str(out), "layouts": data["layouts"],
                      "beats": [[b["type"], b["layout"], b["a"], b["b"]] for b in data["beats"]],
                      "caption_groups": len(data["captions"]), **({"note": note} if note else {}),
                      **({"last_line_too_quick": rushed(data["beats"]), "fix": "end these graphics later, or give them one line less"}
                         if rushed(data["beats"]) else {})}))


if __name__ == "__main__":
    sys.exit(main())
