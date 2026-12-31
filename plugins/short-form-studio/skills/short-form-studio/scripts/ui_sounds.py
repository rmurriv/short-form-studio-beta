#!/usr/bin/env python3
"""Short-Form Studio v2 — graphics sounds: a sound on every motion-graphic animation (box in, each line in, box out).

  ui_sounds.py add   <kit> <sound file> --role card_in|line_in|card_out [--set clean] [--prompt "<prompt>"]
                     [--credits 0.25] [--max-seconds 0.35]
  ui_sounds.py list  <kit>
  ui_sounds.py sets  <kit>                       # the kit's sound sets and how many of each kind they hold
  ui_sounds.py default <kit> <set>               # the set used when place gets no --set
  ui_sounds.py place <clip project> --client "<client>" [--set tech] [--when entrances-only] [--gain-db -14]
  ui_sounds.py clear <clip project>

Owner's rule (Nov 17, 2026): every time a graphic animates, a sound plays: the box pops up (sound), each line
appears (sound), the box leaves (sound). "The sounds sell the motion graphic."

The kit lives in ~/.short-form-studio/library/sfx/<kit-slug>/ (override with SFS_LIBRARY): the sound files plus
index.json. Each sound's onset (where it starts being heard) is measured when it's added, so the sound lands
exactly on the animation, not on the file's leading silence.
Which kit: the client's own kit. While the build is being tested (SHARED_KIT_DURING_BUILD) a client without a kit
uses the owner's shared kit "_shared"; at release this becomes one kit per client (owner, Nov 17).

Which animations: the client's profile decides (sfx.when, default + kit). "entrances-only" = one sound as each box
comes in, none for its lines or for leaving; "every-animation" = all three. sfx.gain_db sets how loud. --when and
--gain-db override both for one short.

place reads 10_WORK/motion/events.json (written by motion/cards.py) and adds one cue per animation to
stages.sfx.cues, tagged "source": "graphics", replacing any earlier graphics cues and keeping the other sound
effects. Sounds of the same kind take turns, so repeats never sound identical back to back. Two animations
closer than MERGE_S get one sound (the box sound wins). 
Sound sets (owner, Nov 18: clicks for lists, futuristic UI/tech sounds, whooshes): every sound belongs to a set
(e.g. clean, tech, organic, generated) and one short draws all its sounds from ONE set, so a list never mixes a
cartoon blip with a foley click. A set missing a kind borrows that kind from the default set.
Sounds are trimmed when added: from where they're first heard, at most MAX_SECONDS for their kind, with a short
fade out (long loops and whooshes become one quick hit).
Clicks a fraction of a second long have no usable average loudness, so each kit sound is stored levelled by its
loudest moment (KIT_MAX_M) and placed with a fixed gain: subtle, never competing with speech.
"""
import argparse, hashlib, json, os, re, subprocess, sys
from pathlib import Path

ROLES = ("card_in", "line_in", "card_out")
PRIORITY = {"card_in": 0, "card_out": 1, "line_in": 2}
MERGE_S = 0.12
NEAR_S = 0.25            # another sound effect this close to a graphics sound is reported
KIT_MAX_M = -20.0       # every kit sound is stored with its loudest 400 ms at this (LUFS, momentary)
DEFAULT_GAIN_DB = -6.0  # placed at -26: the voice is -16 LUFS, so about 10 dB under the voice's own loudest moments
SHARED_KIT = "_shared"
MAX_SECONDS = {"line_in": 0.35, "card_in": 0.8, "card_out": 0.9}
SHARED_KIT_DURING_BUILD = False      # v2.0.0 (owner, Nov 17): one kit per client; a client without a kit makes one


def root() -> Path:
    return Path(os.environ.get("SFS_LIBRARY") or Path.home() / ".short-form-studio" / "library") / "sfx"


def slug(name):
    s = SHARED_KIT if name == SHARED_KIT else re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    if not s:
        sys.exit("The kit name needs at least one letter or number.")
    return s


def load(kit) -> dict:
    p = root() / slug(kit) / "index.json"
    return json.loads(p.read_text()) if p.exists() else {"kit": kit, "sounds": []}


def save(kit, idx):
    d = root() / slug(kit)
    d.mkdir(parents=True, exist_ok=True)
    (d / "index.json.tmp").write_text(json.dumps(idx, indent=1))
    (d / "index.json.tmp").replace(d / "index.json")


def onset(path, rel_db=-20.0, win_ms=5):
    """Seconds from the file's start to where it's first heard: the first 5 ms window within 20 dB of the peak."""
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", "48000", "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    x = np.abs(np.frombuffer(raw, dtype=np.float32))
    if not x.size or x.max() <= 0:
        return 0.0
    n = int(48000 * win_ms / 1000)
    w = x[: len(x) // n * n].reshape(-1, n).max(axis=1)
    hit = np.nonzero(w >= x.max() * 10 ** (rel_db / 20))[0]
    return round(float(hit[0] * n / 48000), 3) if hit.size else 0.0


def max_momentary(path):
    # padded so a click right at the start still gets a full 400 ms window; per-frame values need -v verbose
    r = subprocess.run(["ffmpeg", "-hide_banner", "-v", "verbose", "-nostats", "-i", str(path), "-af",
                        "apad=pad_dur=0.5,ebur128", "-f", "null", "-"], capture_output=True, text=True)
    m = [float(v) for v in re.findall(r"\bM:\s*(-?[\d.]+)", r.stderr)]
    return max(m) if m else None


def levelled_copy(src, dst, max_seconds=None):
    """Write src to dst (48 kHz mono WAV): from just before where it's first heard, at most max_seconds long with a
    short fade out, its loudest moment at KIT_MAX_M, peaks kept under -1 dBFS."""
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        cut = Path(td) / "cut.wav"
        start = max(0.0, onset(src) - 0.01)
        trim = f"atrim=start={start:.3f}" + (f":duration={max_seconds:.3f}" if max_seconds else "")
        trim += ",asetpts=PTS-STARTPTS"            # restart the clock BEFORE the fade, or it fades the wrong part
        if max_seconds:
            fade = min(0.12, max_seconds / 3)
            trim += f",afade=t=out:st={max(0, max_seconds - fade):.3f}:d={fade:.3f}"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-af", trim,
                        "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(cut)], check=True)
        mm = max_momentary(cut)
        if mm is None or mm < -70:
            sys.exit(f"{src} is silent: nothing to add.")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(cut), "-af",
                        f"volume={KIT_MAX_M - mm:.2f}dB,alimiter=limit=0.89:level=false", "-ar", "48000", "-ac", "1",
                        "-c:a", "pcm_s16le", str(dst)], check=True)
    return round(KIT_MAX_M - mm, 2)


def kit_for(client):
    own = load(client)
    if own["sounds"]:
        return slug(client), own
    if SHARED_KIT_DURING_BUILD:
        shared = load(SHARED_KIT)
        if shared["sounds"]:
            return SHARED_KIT, shared
    return None, None


def sets_of(sounds):
    out = {}
    for x in sounds:
        out.setdefault(x.get("set", "default"), {r: 0 for r in ROLES})[x["role"]] += 1
    return out


def pick_set(idx, wanted=None):
    """The sounds of one set; a kind the set lacks is borrowed from the kit's default set."""
    sounds = idx["sounds"]
    names = sets_of(sounds)
    name = wanted or idx.get("default_set") or next(iter(names), None)
    if wanted and wanted not in names:
        sys.exit(f"The kit has no set {wanted!r}: it has {', '.join(names)}.")
    chosen = [x for x in sounds if x.get("set", "default") == name]
    fallback = idx.get("default_set")
    for r in ROLES:
        if not any(x["role"] == r for x in chosen) and fallback and fallback != name:
            chosen += [x for x in sounds if x.get("set", "default") == fallback and x["role"] == r]
    return name, chosen


def plan(events, sounds, gain_db=DEFAULT_GAIN_DB, merge_s=MERGE_S):
    """events [{kind, t}] + kit sounds [{role, file, onset}] -> cues [{file, t, gain_db, source, kind}], notes."""
    by_role = {r: [s for s in sounds if s["role"] == r] for r in ROLES}
    kept, notes = [], []
    for e in sorted(events, key=lambda e: (e["t"], PRIORITY[e["kind"]])):
        if kept and e["t"] - kept[-1]["t"] < merge_s:
            if PRIORITY[e["kind"]] < PRIORITY[kept[-1]["kind"]]:
                notes.append(f"{kept[-1]['kind']} at {kept[-1]['t']:.2f} s shares a sound with {e['kind']}")
                kept[-1] = e
            else:
                notes.append(f"{e['kind']} at {e['t']:.2f} s shares a sound with {kept[-1]['kind']}")
            continue
        kept.append(e)
    turn, cues = {r: 0 for r in ROLES}, []
    for e in kept:
        pool = by_role[e["kind"]] or by_role["line_in"] or by_role["card_in"]
        if not pool:
            notes.append(f"the kit has no {e['kind']} sound"); continue
        s = pool[turn[e["kind"]] % len(pool)]
        turn[e["kind"]] += 1
        t = round(max(0.0, e["t"] - float(s.get("onset", 0))), 3)
        cues.append({"file": s["file"], "t": t, "gain_db": gain_db, "level": "fixed", "source": "graphics",
                     "kind": e["kind"]})
    return cues, notes


def cmd_add(a):
    src = Path(a.file).resolve()
    if a.role not in ROLES:
        sys.exit(f"--role must be one of {', '.join(ROLES)}")
    idx = load(a.kit)
    sid = hashlib.sha1(src.read_bytes()).hexdigest()[:12]
    if any(s["id"] == sid for s in idx["sounds"]):
        print(json.dumps({"id": sid, "note": "already in the kit"})); return
    d = root() / slug(a.kit); d.mkdir(parents=True, exist_ok=True)
    dst = d / f"{a.role}_{sid}.wav"
    lift = levelled_copy(src, dst, a.max_seconds or MAX_SECONDS[a.role])
    s = {"id": sid, "role": a.role, "set": a.set, "file": str(dst), "onset": onset(dst), "levelled_db": lift,
         "prompt": a.prompt, "credits": a.credits, "source_name": src.name}
    idx.setdefault("default_set", a.set)
    idx["sounds"].append(s); save(a.kit, idx)
    print(json.dumps(s))


def cmd_list(a):
    print(json.dumps(load(a.kit), indent=1))


def _manifest(proj):
    mp = proj / "manifest.json"
    return mp, json.loads(mp.read_text())


def sound_settings(client):
    """(when, gain_db) from the client's profile: universal default + kit."""
    import importlib.util
    sp = importlib.util.spec_from_file_location("sfs_profile", Path(__file__).resolve().parent / "profile.py")
    prof = importlib.util.module_from_spec(sp); sp.loader.exec_module(prof)
    x = (prof.effective(client) or prof.defaults()).get("sfx") or {}
    return x.get("when") or "every-animation", float(x.get("gain_db", DEFAULT_GAIN_DB))


def which(events, when):
    """The animations that get a sound. Big words with no box (Editorial Light) come in with their first line."""
    if when != "entrances-only":
        return events
    boxed, out = {e.get("card") for e in events if e["kind"] == "card_in"}, []
    for e in sorted(events, key=lambda e: e["t"]):
        if e["kind"] == "card_in" or e["kind"] == "line_in" and e.get("card") not in boxed:
            boxed.add(e.get("card")); out.append(e)
    return out


def cmd_place(a):
    proj = a.project.resolve()
    ev = proj / "10_WORK" / "motion" / "events.json"
    if not ev.exists():
        sys.exit("No 10_WORK/motion/events.json: build the graphics page with motion/cards.py first.")
    kit, idx = kit_for(a.client)
    if not kit:
        print(json.dumps({"error": f"no graphics sound kit for {a.client!r} yet: make one (ui_sounds.py add)"}))
        return 2
    set_name, sounds = pick_set(idx, a.set)
    when, gain = sound_settings(a.client)
    when, gain = a.when or when, gain if a.gain_db is None else a.gain_db
    cues, notes = plan(which(json.loads(ev.read_text())["events"], when), sounds, gain)
    mp, m = _manifest(proj)
    sfx = m.setdefault("stages", {}).setdefault("sfx", {})
    others = [c for c in sfx.get("cues", []) if c.get("source") != "graphics"]
    for o in others:                     # a storyboard sound on a card's own entrance now doubles up: say so
        near = [c for c in cues if abs(c["t"] - float(o["t"])) < NEAR_S]
        if near:
            notes.append(f"the sound effect {Path(o['file']).name} at {float(o['t']):.2f} s overlaps the graphics "
                         f"sound at {near[0]['t']:.2f} s: keep one (sfx_plan.py to change the others)")
    sfx["cues"] = sorted(others + cues, key=lambda c: c["t"])
    mp.write_text(json.dumps(m, indent=2))
    print(json.dumps({"kit": kit, "set": set_name, "when": when, "gain_db": gain, "graphics_cues": len(cues), "notes": notes,
                      "cues": [[c["kind"], c["t"]] for c in cues]}))


def cmd_sets(a):
    idx = load(a.kit)
    print(json.dumps({"default_set": idx.get("default_set"), "sets": sets_of(idx["sounds"])}, indent=1))


def cmd_default(a):
    idx = load(a.kit)
    if a.set not in sets_of(idx["sounds"]):
        sys.exit(f"The kit has no set {a.set!r}.")
    idx["default_set"] = a.set; save(a.kit, idx)
    print(json.dumps({"default_set": a.set}))


def cmd_clear(a):
    mp, m = _manifest(a.project.resolve())
    sfx = m.setdefault("stages", {}).setdefault("sfx", {})
    sfx["cues"] = [c for c in sfx.get("cues", []) if c.get("source") != "graphics"]
    mp.write_text(json.dumps(m, indent=2)); print(json.dumps({"cues": len(sfx["cues"])}))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("add"); p.add_argument("kit"); p.add_argument("file")
    p.add_argument("--role", required=True); p.add_argument("--prompt", default=""); p.add_argument("--credits", type=float, default=0.0)
    p.add_argument("--set", default="default", help="the sound set this belongs to (clean, tech, organic…)")
    p.add_argument("--max-seconds", type=float, help="trim to this length (default by kind: line 0.35, box in 0.8, box out 0.9)")
    p = sub.add_parser("sets"); p.add_argument("kit")
    p = sub.add_parser("default"); p.add_argument("kit"); p.add_argument("set")
    p = sub.add_parser("list"); p.add_argument("kit")
    p = sub.add_parser("place"); p.add_argument("project", type=Path); p.add_argument("--client", required=True)
    p.add_argument("--gain-db", type=float, help="default: the profile's sfx.gain_db")
    p.add_argument("--when", choices=["every-animation", "entrances-only"], help="default: the profile's sfx.when")
    p.add_argument("--set", help="which sound set (default: the kit's default set)")
    p = sub.add_parser("clear"); p.add_argument("project", type=Path)
    a = ap.parse_args()
    return {"add": cmd_add, "list": cmd_list, "place": cmd_place, "clear": cmd_clear, "sets": cmd_sets,
            "default": cmd_default}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
