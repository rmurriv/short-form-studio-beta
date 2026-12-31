#!/usr/bin/env python3
"""Short-Form Studio v2 — the creator profile: every settings answer, saved per client, so the next video can be
"Same as last time?" and come out in the same style.

  profile.py list
  profile.py show  <client>                     # plain-English summary for the user
  profile.py load  <client> [--raw]             # the settings to use: universal default + the client's kit on top
                                                # (exit 3 if the client has no kit yet; --raw: the kit alone)
  profile.py load  default                      # the universal default alone (the answers for a new client)
  profile.py save  <client> --set captions.font=auto --set pacing.max_pause=0.15 [--json answers.json]
  profile.py diff  <client> --json answers.json  # which saved answers would change
  profile.py caption-args <client>              # make_caption_preset.py arguments from the profile
  profile.py approved <client> <n>              # add n shorts the client approved (after each review)
  profile.py unlocked <client>                  # exit 0 when batch mode and hook A/B may be offered

Universal default + kits: every client profile is a brand or style KIT that sits on top of one universal default.
The default is the plugin's references/default-profile.json, then this computer's own `default` profile on top of
that (`profile.py save default --set …` changes it for every client). A kit stores only what it does differently;
`load`, `show`, `caption-args` and `diff` always see default + kit merged, field by field (the kit wins). A kit turns a
default off by saving its own value for that field (e.g. `--set sfx.enabled=false`).

Batch mode and hook A/B variants are offered only after the client's style is proven: a saved profile AND at least
UNLOCK_AFTER approved shorts (spec success criterion 11). `approved` keeps the count in the profile.

Saved in ~/.short-form-studio/profiles/<client-slug>.json (override the folder with SFS_PROFILES), outside the
project folders so moving or deleting projects never loses it. `save` changes only the fields given and keeps
everything else, including fields this version doesn't know (written by a newer or older version).
Never stores credentials: keys that look like passwords, tokens or API keys are refused.

Fields (all optional; dotted paths for --set; values are JSON when they parse, else text):
  route                      cloud | local
  shorts_per_video           5
  platforms                  ["tiktok","reels","shorts"]
  clip_length                "10-45"
  pacing.max_pause           0.15 (quick and punchy) | 0.3 (natural)
  pacing.cut_breaths         true | false (tighten.py --cut-breaths)
  framing                    tracking | fixed
  captions.font|size|y|max_words|max_chars|entry|color|reveal (cue | word)
  captions.entry_motion      blur-glide | none   captions.entry_blur_px, letter_spacing_em, case (normal|lower|upper)
  graphics.key_phrases.size  a key phrase's size, px at 1080 (director_template.py --key); left out = 1.3 x captions.size
  captions.max_lines|max_width_px   1 = one line on screen at a time, no wider than this (px at 1080)
  captions.placement         "fixed: …" = never moved, whatever the framing; anything else follows the framing
  grade.profile|look|strength
  music                      "" or an absolute path
  graphics.route             local | higgsfield | none          graphics.frequency  key-beats | every-beat
  graphics.flat_backgrounds  true = plain colour behind Explainer scenes (their style is flat)
  broll.moments_per_short    "1-2"   broll.model  seedance-2.5   broll.resolution  480p | 720p | 1080p
  sfx.enabled                true | false     sfx.when  every-animation | entrances-only     sfx.gain_db  -6 | -14
  speakers                   {"<label>": "<name>"}, brand_person: "<name>"
  posting.cadence|times|accounts
  copy.audience|offer|goal|cta   the client's wording: who watches, what they sell, engage | lead, the exact call to action
                             (references/onscreen_copy.md). One client's own: refused in `default`. A kit holding only
                             these is not a saved style yet, and `show` says so.
"""
import argparse, json, os, re, sys
from datetime import datetime, timezone
from pathlib import Path

SECRET = re.compile(r"(pass(word)?|token|secret|api[_-]?key|cookie|credential|auth)", re.I)
UNLOCK_AFTER = 5
DEFAULT = "default"
WORDING = ("audience", "offer", "goal", "cta")
SHIPPED_DEFAULT = Path(__file__).resolve().parents[1] / "references" / "default-profile.json"
CAPTION_ARGS = [("font", "--font"), ("size", "--size"), ("key_size", "--key-size"), ("y", "--y"), ("max_words", "--max-words"),
                ("max_chars", "--max-chars"), ("entry", "--entry"), ("color", "--color"), ("reveal", "--reveal"),
                ("entry_motion", "--motion"), ("entry_blur_px", "--entry-blur"), ("letter_spacing_em", "--letter-spacing"),
                ("case", "--case"), ("keyword_glow", "--keyword-glow"), ("max_lines", "--max-lines"),
                ("max_width_px", "--max-width")]


def home() -> Path:
    return Path(os.environ.get("SFS_PROFILES") or Path.home() / ".short-form-studio" / "profiles")


def slug(client: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", client.lower()).strip("-")
    if not s:
        sys.exit("The client name needs at least one letter or number.")
    return s


def path(client: str) -> Path:
    return home() / f"{slug(client)}.json"


def load(client: str):
    """The client's own saved file (the kit alone), or None."""
    p = path(client)
    return json.loads(p.read_text()) if p.exists() else None


def defaults() -> dict:
    """The universal default: the plugin's shipped file, then this computer's own `default` profile on top."""
    base = json.loads(SHIPPED_DEFAULT.read_text()) if SHIPPED_DEFAULT.exists() else {}
    return merge(base, load(DEFAULT) or {})


def has_style(kit) -> bool:
    """A kit with only the client's wording or the speakers' names says nothing about how their shorts look."""
    return any(not k.startswith("_") and k not in ("copy", "speakers") for k in kit or {})


def wording(client: str) -> dict:
    """The client's own audience, offer, goal and call to action. Never the default's: they belong to one client."""
    return {} if is_default(client) else dict((load(client) or {}).get("copy") or {})


def is_default(client: str) -> bool:
    return slug(client) == DEFAULT


def effective(client: str):
    """The settings to use for a client: universal default + their kit on top. None when they have no kit yet."""
    if is_default(client):
        return {**defaults(), "_client": DEFAULT}
    kit = load(client)
    if kit is None:
        return None
    return {**merge({k: v for k, v in defaults().items() if k != "copy"}, kit), "_based_on": DEFAULT}


def parse_value(v: str):
    try:
        return json.loads(v)
    except json.JSONDecodeError:
        return v


def check_no_secrets(d, where=""):
    for k, v in d.items():
        if SECRET.search(k):
            sys.exit(f"Refusing to save '{where}{k}': the profile never stores passwords, tokens or keys.")
        if isinstance(v, dict):
            check_no_secrets(v, f"{where}{k}.")


def set_path(d: dict, dotted: str, value):
    keys = dotted.split(".")
    for k in keys[:-1]:
        if not isinstance(d.get(k), dict):
            d[k] = {}
        d = d[k]
    d[keys[-1]] = value


def merge(base: dict, new: dict) -> dict:
    """Deep merge: `new` wins for each field it has; every other field of `base` is kept."""
    out = dict(base)
    for k, v in new.items():
        out[k] = merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def flatten(d: dict, pre=""):
    for k, v in d.items():
        if isinstance(v, dict) and v:
            yield from flatten(v, f"{pre}{k}.")
        else:
            yield f"{pre}{k}", v


def changes(old: dict, new: dict):
    """[(field, old, new)] for every field in `new` whose value differs from `old` (meta fields ignored)."""
    o = dict(flatten(old or {}))
    return [(k, o.get(k), v) for k, v in flatten(new) if not k.startswith("_") and o.get(k) != v]


def answers_from(a) -> dict:
    new = json.loads(Path(a.json).read_text()) if a.json else {}
    for item in a.set or []:
        if "=" not in item:
            sys.exit(f"--set needs field=value, got '{item}'.")
        k, v = item.split("=", 1)
        set_path(new, k.strip(), parse_value(v.strip()))
    check_no_secrets(new)
    return new


def describe(p: dict) -> str:
    c, g = p.get("captions", {}), p.get("grade", {})
    who = p.get("_client", "?")
    lines = [f"Universal default (applies under every client's kit)" if who == DEFAULT else
             f"Profile for {who} (saved {p.get('_updated', '?')[:10]})"]
    pairs = [
        ("Route", {"cloud": "OpusClip (cloud)", "local": "this computer"}.get(p.get("route"), p.get("route"))),
        ("Shorts per video", p.get("shorts_per_video")),
        ("Clip length", p.get("clip_length") and f"{p['clip_length']} seconds"
                        + (f", never over {p['clip_length_cap']}" if p.get("clip_length_cap") else "")),
        ("Pacing", "pacing" in p and ("quick and punchy" if p["pacing"].get("max_pause", 1) <= 0.2 else "natural")
                   + (", breaths cut" if p["pacing"].get("cut_breaths") else "")),
        ("Captions", c and f"{c.get('font', 'auto')} {c.get('size', 93)}, at {c.get('y', 56)}%, up to "
                           f"{c.get('max_words', 3)} words, "
                           + ("blurring into focus" if c.get("entry_motion") == "blur-glide" else f"entry {c.get('entry', 'up')}")
                           + (", words appear as spoken" if c.get("reveal") == "word" else "")
                           + (f", {c['case']} case" if c.get("case") else "")
                           + (", moving around the frame" if str(c.get("placement", "")).startswith("moving") else "")),
        ("Colour", g and (g.get("look") or "none") + (f" ({g.get('strength')})" if g.get("look") else "")),
        ("Music", "music" in p and (Path(p["music"]).name if p["music"] else "none")),
        ("Motion graphics", p.get("graphics") and ", ".join(str(v) for v in (p["graphics"].get("route"),
                                                                             p["graphics"].get("frequency")) if v)),
        ("B-roll", p.get("broll", {}).get("moments_per_short") and f"{p['broll']['moments_per_short']} per short, "
                                      f"{p['broll'].get('model')} {p['broll'].get('resolution')}"),
        ("Sound effects", p.get("sfx") and ("on" if p["sfx"].get("enabled") else "off")
                          + (f", {p['sfx']['when'].replace('-', ' ')}" if p["sfx"].get("enabled") and p["sfx"].get("when") else "")),
        ("Posting", p.get("posting") and p["posting"].get("cadence")),
        ("Approved shorts", p.get("_approved_shorts")),
    ]
    copy = p.get("copy") or {}
    words = [("Audience", copy.get("audience")), ("Offer", copy.get("offer")), ("Goal", copy.get("goal")),
             ("Call to action", copy.get("cta") or ("none on screen" if copy else None))]
    lines += [f"  {k}: {v}" for k, v in pairs if v] + [f"  {k}: {v}" for k, v in words if v]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["list", "show", "load", "save", "diff", "caption-args", "approved", "unlocked"])
    ap.add_argument("client", nargs="?")
    ap.add_argument("n", nargs="?", type=int)
    ap.add_argument("--set", action="append", metavar="FIELD=VALUE")
    ap.add_argument("--json", help="a JSON file of answers (merged like --set)")
    ap.add_argument("--raw", action="store_true", help="load: the client's kit alone, without the universal default")
    a = ap.parse_args()

    if a.cmd == "list":
        for f in sorted(home().glob("*.json")):
            d = json.loads(f.read_text())
            label = "(universal default, under every kit)" if f.stem == DEFAULT else ""
            print(f"{d.get('_client', f.stem)}\t{d.get('_updated', '')[:10]}\t{label}".rstrip())
        return
    if not a.client:
        sys.exit("Give the client name.")
    cur = load(a.client)                          # the kit alone: what save/approved write to
    eff = effective(a.client)                     # default + kit: what every read uses

    if a.cmd == "unlocked":
        n = (cur or {}).get("_approved_shorts", 0)
        ok = has_style(cur) and n >= UNLOCK_AFTER
        print(json.dumps({"unlocked": ok, "approved_shorts": n, "needed": UNLOCK_AFTER,
                          "why": "" if ok else ("no saved profile yet" if not has_style(cur) else
                                                f"{UNLOCK_AFTER - n} more approved short(s) first")}))
        sys.exit(0 if ok else 1)
    if a.cmd in ("load", "show", "caption-args") and eff is None or a.cmd == "approved" and cur is None:
        print(f"No profile saved for {a.client} yet.", file=sys.stderr)
        sys.exit(3)
    if a.cmd == "load":
        print(json.dumps(cur if a.raw and not is_default(a.client) else eff, indent=2))
    elif a.cmd == "show" and not is_default(a.client) and not has_style(cur):
        print(f"NO SAVED STYLE YET for {cur.get('_client', a.client)}: only their wording is saved. Ask the style settings and make a "
              "test short, as for a new client (never \"Same as last time?\").")
        print("\n".join(x for x in describe({**cur, "_client": cur.get("_client", a.client)}).splitlines()[1:]))
    elif a.cmd == "show":
        print(describe(eff))
        if not is_default(a.client):
            own = [k for k, _ in flatten(cur) if not k.startswith("_")]
            print(f"  (Built on the universal default; this kit sets {len(own)} field(s) of its own.)")
    elif a.cmd == "caption-args":
        c = dict(eff.get("captions", {}))
        own = (cur or {}).get("captions", {}) if not is_default(a.client) else {}
        if "entry" in own and "entry_motion" not in own:     # a kit that chose its own entrance keeps it
            c["entry_motion"] = "none"
        key = (eff.get("graphics", {}).get("key_phrases") or {})
        if isinstance(key, dict) and key.get("size"):
            c.setdefault("key_size", key["size"])
        fmt = lambda v: json.dumps(v) if isinstance(v, bool) or isinstance(v, str) and " " in v else v
        print(" ".join(f"{flag} {fmt(c[k])}"
                       for k, flag in CAPTION_ARGS if k in c)
              + (" --placement fixed" if str(c.get("placement", "")).lower().startswith("fixed") else ""))
    elif a.cmd == "approved":
        if not a.n or a.n < 1:
            sys.exit("Give how many shorts were approved, e.g. `profile.py approved Acme 4`.")
        cur["_approved_shorts"] = cur.get("_approved_shorts", 0) + a.n
        tmp = path(a.client).with_suffix(".tmp"); tmp.write_text(json.dumps(cur, indent=2)); tmp.replace(path(a.client))
        print(json.dumps({"approved_shorts": cur["_approved_shorts"], "unlocked": cur["_approved_shorts"] >= UNLOCK_AFTER}))
    elif a.cmd == "diff":
        diff = changes(eff or defaults(), answers_from(a))
        print(json.dumps([{"field": k, "saved": o, "new": n} for k, o, n in diff], indent=2))
    elif a.cmd == "save":
        new = answers_from(a)
        if is_default(a.client) and any((new.get("copy") or {}).get(k) for k in WORDING):
            sys.exit("An audience, offer, goal or call to action belongs to one client: save it in their profile, not in the default.")
        diff = changes(eff or defaults(), new)    # what actually changes for this client
        out = merge(cur or {}, new)               # only the kit is written; the default stays shared
        out.update({"_client": a.client, "_version": 1,
                    "_updated": datetime.now(timezone.utc).isoformat(timespec="seconds")})
        home().mkdir(parents=True, exist_ok=True)
        tmp = path(a.client).with_suffix(".tmp")
        tmp.write_text(json.dumps(out, indent=2))
        tmp.replace(path(a.client))
        print(json.dumps({"saved": str(path(a.client)), "changed": [k for k, _, _ in diff]}))


if __name__ == "__main__":
    main()
