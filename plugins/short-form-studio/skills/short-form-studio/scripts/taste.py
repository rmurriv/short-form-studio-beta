#!/usr/bin/env python3
"""Short-Form Studio v2 — the client's taste: every keep / remove / change the client decides is recorded with
their reason, and comes back as a suggestion on the next storyboard. Not model training: plain records and rules.

  taste.py record  <client> --element broll --verdict remove --tags position:open,clip:guest-led
                   --note "Remove B-roll from short 4 at the open" [--rule "No B-roll over the opening line"]
                   [--video "Imad interview"] [--short 4]
  taste.py suggest <client> --tags position:open,clip:guest-led [--element broll]   # JSON, for the storyboard
  taste.py rules   <client>                                                       # every rule, JSON
  taste.py show    <client>                                                       # plain English, for the user
  taste.py forget  <client> <decision id>                                         # a wrongly recorded decision
  taste.py style-save <client> <approved anim.html> [--sounds-kit _shared] [--refs id1,id2]  # graphics style kit
  taste.py style-show <client>

Saved beside the profile: ~/.short-form-studio/profiles/<client-slug>.taste.json (SFS_PROFILES moves both).

When to record (owner, Nov 17, 2026): every time the client approves, removes, adds or changes something at the
storyboard, the test short or the review — B-roll, graphics, captions, pacing, sound, endings, picks. Use the
client's own words as the note. Tag the situation, not the content, so the rule applies to later videos:
  position:open | position:middle | position:end        where in the short
  clip:guest-led | clip:host-led | clip:emotional | clip:data | clip:story | clip:how-to
  speaker:off-camera | speaker:two-person               footage:vlog | footage:podcast | footage:street
A decision with no tags is a general rule for this client.

Each decision has a topic (--topic, else taken from the --rule words). Recording the same choice again: reuse the
topic shown by `taste.py rules`, so it counts as a repeat (or a contradiction) of that rule.

How decisions become suggestions (rules):
  decided once                      -> "ask"     : offer it as the recommended answer and ask
  decided 2+ times the same way     -> "default" : plan it that way and say so on the storyboard
  decided both ways                 -> "mixed"   : ask, and show both past decisions
A rule applies to a short (or beat) when all of its tags are among the short's tags.

The graphics style kit (style-save) copies the approved graphics page's look — the THEME colours, font, card
shape, card position and line size — into the profile (graphics.style), so motion/cards.py --client builds the
next video's cards in the same look. graphics.style.references lists the references.py ids that shaped it (--refs).
"""
import argparse, hashlib, importlib.util, json, re, sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("sfs_profile", HERE / "profile.py")
profile = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(profile)

ELEMENTS = ("broll", "graphics", "captions", "pacing", "sfx", "ending", "framing", "picks", "label", "other")
VERDICTS = {"keep": 1, "add": 1, "like": 1, "remove": -1, "dislike": -1, "change": 0}
WORDS = {"broll": "B-roll", "graphics": "motion graphics", "captions": "captions", "pacing": "pacing",
         "sfx": "sound effects", "ending": "the ending", "framing": "framing", "picks": "clip picks",
         "label": "labels", "other": "other"}
THEME_VARS = ("--font", "--card-bg", "--card-radius", "--card-border", "--card-shadow", "--ink", "--muted",
              "--accent", "--accent-soft", "--label", "--good", "--good-soft", "--card-top",
              # Editorial Light (motion/editorial_light.html)
              "--serif", "--canvas", "--grid", "--accent-glow", "--glass", "--glass-line", "--cap-bg", "--radius")


def path(client) -> Path:
    return profile.home() / f"{profile.slug(client)}.taste.json"


def load(client) -> dict:
    p = path(client)
    return json.loads(p.read_text()) if p.exists() else {"client": client, "decisions": []}


def save(client, d):
    p = path(client); p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp"); tmp.write_text(json.dumps(d, indent=1)); tmp.replace(p)


def topic_of(d):
    """What a decision is about, so only repeats of the same choice count together: --topic, else the rule's words."""
    return re.sub(r"[^a-z0-9]+", "-", (d.get("rule") or d.get("note") or "").lower()).strip("-")[:48]


def tags_of(s):
    return sorted({t.strip().lower() for t in (s or "").split(",") if t.strip()})


def rules(decisions):
    """Group decisions by (element, tags) into rules with a status: ask | default | mixed."""
    groups = {}
    for d in decisions:
        groups.setdefault((d["element"], tuple(d.get("tags", [])), d.get("topic") or topic_of(d)), []).append(d)
    out = []
    for (el, tags, topic), ds in groups.items():
        ds = sorted(ds, key=lambda d: d["date"])
        pol = [VERDICTS[d["verdict"]] for d in ds]
        pos, neg = pol.count(1), pol.count(-1)
        last = ds[-1]
        if pos and neg:
            status = "mixed"
        elif len(ds) >= 2:
            status = "default"
        else:
            status = "ask"
        out.append({"element": el, "tags": list(tags), "topic": topic, "verdict": last["verdict"], "status": status,
                    "times": len(ds), "say": last.get("rule") or last.get("note", ""),
                    "history": [{"id": d["id"], "date": d["date"][:10], "verdict": d["verdict"], "note": d.get("note", ""),
                                 "video": d.get("video"), "short": d.get("short")} for d in ds]})
    order = {"default": 0, "mixed": 1, "ask": 2}
    return sorted(out, key=lambda r: (order[r["status"]], r["element"], r["tags"]))


def suggest(decisions, tags, element=None):
    have = set(tags)
    return [r for r in rules(decisions) if set(r["tags"]) <= have and (element is None or r["element"] == element)]


PLAIN = {"position:open": "at the opening", "position:middle": "mid-short", "position:end": "at the end",
         "clip:guest-led": "guest-led", "clip:host-led": "host-led", "clip:emotional": "emotional",
         "clip:data": "numbers-heavy", "clip:story": "story", "clip:how-to": "how-to",
         "speaker:off-camera": "off-camera speaker", "speaker:two-person": "two people",
         "footage:vlog": "vlog footage", "footage:podcast": "podcast footage", "footage:street": "street footage"}


def plain(tags):
    return ", ".join(PLAIN.get(t, t.split(":")[-1].replace("-", " ")) for t in tags)


def sentence(r):
    where = f" ({plain(r['tags'])})" if r["tags"] else ""
    lead = {"default": "Usually", "mixed": "Mixed before", "ask": "Last time"}[r["status"]]
    return f"{lead} — {WORDS[r['element']]}{where}: {r['say']}" + (f" [{r['times']}×]" if r["times"] > 1 else "")


def theme_from(html_text):
    root = re.search(r":root\s*\{(.*?)\}", html_text, re.S)
    found = dict(re.findall(r"(--[a-z-]+)\s*:\s*([^;]+);", root.group(1))) if root else {}
    return {k: v.strip() for k, v in found.items() if k in THEME_VARS}


def cmd_record(a):
    if a.element not in ELEMENTS:
        sys.exit(f"--element must be one of: {', '.join(ELEMENTS)}")
    if a.verdict not in VERDICTS:
        sys.exit(f"--verdict must be one of: {', '.join(VERDICTS)}")
    if not (a.note or a.rule):
        sys.exit("Give the client's words with --note (and optionally a one-line --rule).")
    t = load(a.client)
    now = (f"{a.date}T12:00:00+00:00" if a.date else datetime.now(timezone.utc).isoformat(timespec="seconds"))
    d = {"id": hashlib.sha1(f"{now}{a.element}{a.note}{a.short}".encode()).hexdigest()[:8], "date": now,
         "element": a.element, "verdict": a.verdict, "tags": tags_of(a.tags), "note": a.note or "",
         "rule": a.rule or "", "topic": (a.topic or "").strip().lower() or None, "video": a.video, "short": a.short}
    if not d["topic"]:
        d["topic"] = topic_of(d)
    t["decisions"].append(d); save(a.client, t)
    print(json.dumps({"recorded": d["id"], "rule": next(sentence(r) for r in rules(t["decisions"])
                                                         if r["topic"] == d["topic"] and r["element"] == d["element"] and r["tags"] == d["tags"])}))


def cmd_suggest(a):
    out = suggest(load(a.client)["decisions"], tags_of(a.tags), a.element)
    print(json.dumps([{**{k: r[k] for k in ("element", "tags", "verdict", "status", "times", "say")},
                       "line": sentence(r)} for r in out], indent=1))


def cmd_rules(a):
    print(json.dumps(rules(load(a.client)["decisions"]), indent=1))


def cmd_show(a):
    rs = rules(load(a.client)["decisions"])
    if not rs:
        print(f"No past choices recorded for {a.client} yet."); return
    print(f"What {a.client} has decided before ({sum(r['times'] for r in rs)} choices):")
    for r in rs:
        print("  - " + sentence(r))
    st = (profile.load(a.client) or {}).get("graphics", {}).get("style")
    if st:
        print(f"  - Graphics style kit saved {st.get('_saved', '')[:10]} (accent {st.get('theme', {}).get('--accent', '?')}).")


def cmd_forget(a):
    t = load(a.client)
    n = len(t["decisions"])
    t["decisions"] = [d for d in t["decisions"] if d["id"] != a.id]
    if len(t["decisions"]) == n:
        sys.exit(f"No decision {a.id} for {a.client}.")
    save(a.client, t); print(json.dumps({"forgot": a.id}))


def cmd_style_save(a):
    page = Path(a.html).read_text()
    theme = theme_from(page)
    if not theme:
        sys.exit("No THEME block (:root { --… }) found in that page.")
    m = re.search(r'font-size:(\d+)px;font-weight:700;margin-top:10px;opacity:0', page)
    style = {"theme": theme, "line_px": int(m.group(1)) if m else None, "sounds_kit": a.sounds_kit,
             "preset": "editorial-light" if "window.NEEDS_PLATE" in page else "cards",
             "from": str(Path(a.html).resolve()), "_saved": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    cur = profile.load(a.client) or {}
    keep_refs = cur.get("graphics", {}).get("style", {}).get("references", [])
    new_refs = [r.strip() for r in (a.refs or "").split(",") if r.strip()]   # references.py ids that shaped it
    style["references"] = sorted(set(keep_refs) | set(new_refs))
    out = profile.merge(cur, {"graphics": {"style": style}})
    out.update({"_client": a.client, "_version": 1, "_updated": style["_saved"]})
    profile.home().mkdir(parents=True, exist_ok=True)
    tmp = profile.path(a.client).with_suffix(".tmp"); tmp.write_text(json.dumps(out, indent=2))
    tmp.replace(profile.path(a.client))
    print(json.dumps({"saved": str(profile.path(a.client)), "theme": theme, "line_px": style["line_px"]}))


def cmd_style_show(a):
    st = (profile.load(a.client) or {}).get("graphics", {}).get("style")
    print(json.dumps(st, indent=1) if st else f"No graphics style kit saved for {a.client} yet.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("record"); p.add_argument("client")
    p.add_argument("--element", required=True); p.add_argument("--verdict", required=True)
    p.add_argument("--tags", default=""); p.add_argument("--note", default=""); p.add_argument("--rule", default="")
    p.add_argument("--video"); p.add_argument("--short", type=int)
    p.add_argument("--topic", help="short key for this choice; reuse it (see `rules`) when the client decides the "
                                   "same thing again, so repeats count together")
    p.add_argument("--date", help="YYYY-MM-DD, when recording an earlier decision")
    p = sub.add_parser("suggest"); p.add_argument("client"); p.add_argument("--tags", default="")
    p.add_argument("--element")
    for name in ("rules", "show", "style-show"):
        sub.add_parser(name).add_argument("client")
    p = sub.add_parser("forget"); p.add_argument("client"); p.add_argument("id")
    p = sub.add_parser("style-save"); p.add_argument("client"); p.add_argument("html")
    p.add_argument("--sounds-kit", default="_shared")
    p.add_argument("--refs", help="ids from references.py that shaped this style (comma-separated)")
    a = ap.parse_args()
    return {"record": cmd_record, "suggest": cmd_suggest, "rules": cmd_rules, "show": cmd_show,
            "forget": cmd_forget, "style-save": cmd_style_save, "style-show": cmd_style_show}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
