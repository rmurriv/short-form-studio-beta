#!/usr/bin/env python3
"""Short-Form Studio: write a caption preset from plain answers.

Starts from the bundled 'spice' look (two-layer soft shadow, word-timed captions) and
applies the user's choices. Sizes are given the way people think about them — at 1080x1920 —
and scaled to the engine's 4K canvas automatically.

  make_caption_preset.py --out project/10_WORK/caption_preset.json \
      --font auto --size 93 --y 56 --max-words 3 --max-chars 14

--font: auto (Helvetica Neue Black if installed, else Inter Black — the owner's choice, Nov 17) |
        helvetica-black | helvetica (Neue Bold) | inter-black | inter (Bold) | montserrat |
        any font family name installed on the computer.
Helvetica Neue Black is NOT part of macOS (only Condensed Black is) and can't be bundled (licensed font); Inter
Black ships with the plugin (OFL) and is the stand-in.
"""
import argparse, json, os, subprocess, sys, shutil
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
BASE = SKILL / "presets" / "spice_speaker58.json"

FAMILIES = {
    "helvetica": dict(fonts_dir="fonts/studio", **{k: "Helvetica Neue Bold" for k in
                      ("mute", "base", "soft", "strong", "emphasis", "payoff")}),
    "helvetica-black": dict(fonts_dir="fonts/studio", **{k: "Helvetica Neue Black" for k in
                            ("mute", "base", "soft", "strong", "emphasis", "payoff")}),
    "inter-black": dict(fonts_dir="fonts/studio", **{k: "Inter Black" for k in
                        ("mute", "base", "soft", "strong", "emphasis", "payoff")}),
    "inter": dict(fonts_dir="fonts/studio", mute="Inter Bold", base="Inter Bold", soft="Inter Bold",
                  strong="Inter Bold", emphasis="Inter ExtraBold", payoff="Inter Black"),
    "montserrat": dict(fonts_dir="fonts/free_font", mute="Montserrat Medium", base="Montserrat Medium",
                       soft="Montserrat Medium", strong="Montserrat Bold",
                       emphasis="Montserrat Extrabold", payoff="Montserrat Black"),
}


FOUND_FILES = {}   # PostScript name -> font file, for fonts found by scanning folders (Windows)


def windows_font_dirs():
    return [Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts",
            Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "Microsoft" / "Windows" / "Fonts"]


def scan_fonts(name: str, dirs):
    """(PostScript name, file) of an installed font whose full name or PostScript name is `name`, by reading the
    font files themselves (Windows has no fc-list). None if not found."""
    from fontTools.ttLib import TTCollection, TTFont
    want = name.lower()
    for d in dirs:
        if not Path(d).is_dir():
            continue
        for f in sorted(Path(d).iterdir()):
            if f.suffix.lower() not in (".ttf", ".otf", ".ttc"):
                continue
            try:
                faces = TTCollection(str(f), lazy=True).fonts if f.suffix.lower() == ".ttc" else [TTFont(str(f), lazy=True)]
            except Exception:
                continue
            for face in faces:
                try:
                    full, ps = face["name"].getDebugName(4), face["name"].getDebugName(6)
                except Exception:
                    continue
                if want in {str(full or "").lower(), str(ps or "").lower()} and ps:
                    return ps, f
    return None


def ps_name(name: str):
    """PostScript name of an installed font given its full name ("Helvetica Neue Black") or PostScript name
    ("HelveticaNeue-Black"); None if it isn't installed. The caption renderer (libass, macOS font lookup) finds
    fonts by PostScript name only: given "Helvetica Neue Bold" or "Helvetica Neue Black" it silently used plain
    Helvetica Regular instead (Nov 17 — every Helvetica caption until then was Regular)."""
    if os.name == "nt" or not shutil.which("fc-list"):
        if os.name != "nt":
            return name if "-" in name and " " not in name else None
        hit = scan_fonts(name, windows_font_dirs())
        if not hit:
            return None
        FOUND_FILES[hit[0]] = hit[1]
        return hit[0]
    for key in ("postscriptname", "fullname"):
        out = subprocess.run(["fc-list", f":{key}={name}", "postscriptname"], capture_output=True, text=True).stdout
        names = sorted({l.split("=", 1)[-1].strip() for l in out.splitlines() if "=" in l})
        if names:
            return names[0]
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--font", default="auto")
    ap.add_argument("--size", type=float, default=93, help="font size at 1080x1920")
    ap.add_argument("--key-size", type=float, default=0, help="size of a key phrase at 1080x1920 (default: 1.3 x --size)")
    ap.add_argument("--y", type=float, default=56, help="caption centre, %% of frame height from top")
    ap.add_argument("--max-words", type=int, default=3)
    ap.add_argument("--max-chars", type=int, default=14)
    ap.add_argument("--color", default="FFFFFF", help="main caption colour, hex RRGGBB")
    ap.add_argument("--motion", default=None, choices=["blur-glide", "none"],
                    help="blur-glide (default): every word rises into place while it comes into focus, easy ease; key "
                         "phrases glide in slowly. none: the simple entrance chosen with --entry")
    ap.add_argument("--entry-blur", type=float, default=18, help="blur-glide: starting blur of a key phrase, px")
    ap.add_argument("--letter-spacing", type=float, default=0.0, help="in em; -0.04 = slightly tight")
    ap.add_argument("--case", default="normal", choices=["normal", "lower", "upper"],
                    help="normal: sentence case as written, with commas and question marks; lower: the old "
                         "all-lower-case look; upper: capitals")
    ap.add_argument("--max-lines", type=int, default=0,
                    help="1: a caption is always one line; longer ones become two captions. 0: a long line may wrap")
    ap.add_argument("--max-width", type=int, default=0,
                    help="widest a one-line caption may be, px at 1080 wide (0: the area the apps keep clear)")
    ap.add_argument("--placement", default="",
                    help='where captions sit; one starting with "fixed" is never moved off its height')
    ap.add_argument("--keyword-glow", default="true", choices=["true", "false"],
                    help="blur-glide: a soft glow on key phrases")
    ap.add_argument("--entry", default=None, choices=["up", "down", "none"],
                    help="the simple entrance (turns blur-glide off unless --motion says otherwise): how each caption arrives: a small push up into place (owner's choice, Nov 17), the "
                         "original drop down from above, or no movement")
    ap.add_argument("--reveal", default="word", choices=["cue", "word"],
                    help="cue: the whole caption appears at once; word: the caption's words appear one at a time as "
                         "each is spoken, left to right, in place (owner's new style, Nov 18)")
    ap.add_argument("--canvas", default="1080", choices=["4k", "1080"],
                    help="must match the reframe output resolution (manifest reframe.res)")
    a = ap.parse_args()
    a.motion = a.motion or ("none" if a.entry else "blur-glide")
    a.entry = a.entry or "up"
    a.color = {"white": "FFFFFF", "black": "000000", "yellow": "FECB00"}.get(a.color.lower(), a.color)

    P = json.loads(BASE.read_text())
    font = a.font.lower()
    if font == "auto":
        font = "helvetica-black"
    fallback = {"helvetica-black": "inter-black", "helvetica": "inter"}
    if font in FAMILIES:
        fam = dict(FAMILIES[font])
    else:  # any installed font the user named, by its full name (e.g. "Futura Bold")
        fam = dict(fonts_dir="fonts/studio", **{k: a.font for k in
                   ("mute", "base", "soft", "strong", "emphasis", "payoff")})
    bundled = {f.stem.replace("-", " ") for f in (SKILL / fam["fonts_dir"]).glob("*.[ot]tf")}
    wanted = sorted({v for k, v in fam.items() if k != "fonts_dir"} - bundled)
    if wanted:
        found = {n: ps_name(n) for n in wanted}
        if all(found.values()):
            fam = {k: (found.get(v, v) if k != "fonts_dir" else v) for k, v in fam.items()}
        else:
            missing = [n for n, f in found.items() if not f]
            alt = fallback.get(font, "inter")
            print(f"{', '.join(missing)} isn't installed on this computer; using {FAMILIES[alt]['base']} "
                  f"(bundled).", file=sys.stderr)
            font, fam = alt, dict(FAMILIES[alt])
    if FOUND_FILES:
        # Windows: the caption renderer is given one fonts folder. Put the bundled fonts and the user's installed
        # font side by side in a private folder (the font stays on this computer; nothing is shipped).
        cache = Path.home() / ".short-form-studio" / "fonts" / "captions"
        cache.mkdir(parents=True, exist_ok=True)
        for f in (SKILL / fam["fonts_dir"]).glob("*.[ot]tf"):
            shutil.copyfile(f, cache / f.name)
        for f in FOUND_FILES.values():
            shutil.copyfile(f, cache / Path(f).name)
        fam["fonts_dir"] = str(cache)
    P["fonts_dir"] = fam.pop("fonts_dir")
    P["weights"] = fam
    scale = 2 if a.canvas == "4k" else 1
    P["video"] = {"width": 1080 * scale, "height": 1920 * scale}
    P["font_size_px"] = round(a.size * scale)      # sizes are given at 1080x1920
    P["sizes"] = {**P.get("sizes", {}), "key": round(100 * (a.key_size or a.size * 1.3) / a.size)}
    P["layout"]["y_percent_from_top"] = a.y
    P["layout"]["max_words_per_screen"] = a.max_words
    P["layout"]["max_chars_per_line"] = a.max_chars
    P["colors"]["speaker"] = a.color.upper().lstrip("#")
    drop = abs(P["animation"].get("position_drop_px", 16))
    P["animation"]["position_drop_px"] = {"up": -drop, "down": drop, "none": 0}[a.entry]
    P["animation"]["reveal"] = a.reveal
    P["animation"].update({"motion": a.motion, "entry_blur_px": a.entry_blur, "keyword_glow": a.keyword_glow == "true"})
    P["layout"]["case"] = a.case
    if a.max_lines:
        P["layout"]["max_lines"] = a.max_lines
    if a.max_width:
        P["layout"]["max_width_px"] = a.max_width
    if a.placement:
        P["layout"]["fixed"] = a.placement.lower().startswith("fixed")
    if a.letter_spacing:
        P["letter_spacing_em"] = a.letter_spacing
    P["name"] = "studio"
    P["_studio"] = {"font": font, "size_at_1080": a.size, "y": a.y,
                    "max_words": a.max_words, "max_chars": a.max_chars, "entry": a.entry, "motion": a.motion,
                    "reveal": a.reveal}
    for k in [k for k in P if k.startswith("_") and k != "_studio"]:
        P.pop(k)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(P, indent=2))
    print(json.dumps({"preset": a.out, "font": font, "weights": P["weights"]["base"]}))


if __name__ == "__main__":
    sys.exit(main())
