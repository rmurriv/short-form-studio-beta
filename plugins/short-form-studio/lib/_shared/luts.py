"""Short-Form Studio LUT library: camera profile + look -> one ffmpeg filter chain.

The catalog lives in <plugin>/assets/luts/catalog.json. Every LUT declares the footage it expects:
  rec709  — normal video (phones in their default mode, most cameras' standard profiles)
  slog3   — Sony S-Log3
  applelog — iPhone Apple Log / Apple Log 2
How a look is applied depends on the footage (`profile`):
  footage rec709  + rec709 look  -> look
  footage log     + rec709 look  -> technical log->Rec.709 conversion, then the look
  footage log     + same-log look -> look straight on the log footage (it already converts)
  footage rec709  + log look     -> refused (would crush and over-saturate normal video)
  no look, log footage           -> technical conversion only (a clean, neutral starting point)
`strength` (0-1) mixes the graded picture with the un-looked picture (the conversion stays full).
"""
from __future__ import annotations

import json
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2]
LUT_DIR = PLUGIN / "assets" / "luts"
PROFILES = {
    "rec709": "Normal video (Rec.709)",
    "applelog": "iPhone Apple Log / Apple Log 2",
    "slog3": "Sony S-Log3",
}
TECHNICAL = {
    "applelog": LUT_DIR / "technical" / "applelog_to_rec709.cube",
    "slog3": LUT_DIR / "technical" / "slog3_to_rec709.cube",
}
ALIASES = {"709": "rec709", "rec.709": "rec709", "standard": "rec709", "normal": "rec709",
           "apple log": "applelog", "apple log 2": "applelog", "applelog2": "applelog", "apple-log": "applelog",
           "s-log3": "slog3", "slog-3": "slog3", "sony": "slog3"}


def norm_profile(p) -> str:
    p = (str(p or "rec709")).strip().lower()
    p = ALIASES.get(p, p)
    if p not in PROFILES:
        raise ValueError(f"Unknown camera profile '{p}'. Use one of: {', '.join(PROFILES)}")
    return p


def catalog() -> list[dict]:
    return json.loads((LUT_DIR / "catalog.json").read_text())["luts"]


def find(lut_id: str) -> dict:
    for e in catalog():
        if e["id"] == lut_id:
            return {**e, "path": str(LUT_DIR / e["file"])}
    p = Path(lut_id).expanduser()
    if p.suffix.lower() == ".cube" and p.exists():   # the user's own LUT file (assumed Rec.709 look)
        return {"id": p.stem, "name": p.stem, "own_file": True, "input": "rec709", "path": str(p.resolve())}
    raise ValueError(f"No LUT called '{lut_id}'. Run luts.py list to see the names.")


def usable(profile: str) -> list[dict]:
    """Looks that work on this footage: all Rec.709 looks, plus looks built for this exact log."""
    profile = norm_profile(profile)
    return [e for e in catalog() if e["input"] in ("rec709", profile)]


def _q(path: str) -> str:
    # forward slashes (Windows too) and an escaped drive colon: 'C\:/…' is what ffmpeg's filter parser accepts
    return "'" + str(path).replace("\\", "/").replace("'", r"'\''").replace(":", r"\:") + "'"


LIFT_MAX = 1.0


def lift_curve(amount):
    """(in, out) points of the brightening curve, 0-1. A gamma curve, eased near black so shadow noise isn't pulled up."""
    k = max(0.0, min(LIFT_MAX, float(amount or 0)))
    xs = (0, .03, .06, .09, .12, .18, .25, .4, .55, .7, .85, 1)
    return xs, [x + (x ** (1 / (1 + k)) - x) * min(1.0, x / 0.12) if x else 0.0 for x in xs]


def lift_filter(amount) -> str:
    """Brighter midtones for a dark clip: black stays black and highlights are kept. amount 0-1; "" for none."""
    if float(amount or 0) < 0.02:
        return ""
    return "curves=all='" + " ".join(f"{x:g}/{y:.4f}" for x, y in zip(*lift_curve(amount))) + "'"


def filter_chain(profile="rec709", lut=None, strength=1.0) -> str | None:
    """ffmpeg -vf chain for this footage + look, or None when nothing needs doing."""
    profile = norm_profile(profile)
    strength = max(0.0, min(1.0, float(1.0 if strength is None else strength)))
    base, look = [], None
    if lut:
        e = find(lut)
        if e["input"] == profile:
            look = e["path"]                      # look made for this footage
        elif e["input"] == "rec709":
            if profile in TECHNICAL:
                base.append(f"lut3d=file={_q(TECHNICAL[profile])}")
            look = e["path"]
        else:
            raise ValueError(f"'{e['name']}' is made for {PROFILES[e['input']]} footage, but this footage is "
                             f"{PROFILES[profile]}. It would ruin the picture — pick another look.")
    elif profile in TECHNICAL:
        base.append(f"lut3d=file={_q(TECHNICAL[profile])}")
    if look is None or strength <= 0:
        return ",".join(base) or None
    lut_f = f"lut3d=file={_q(look)}"
    if strength >= 0.999:
        return ",".join(base + [lut_f])
    pre = ",".join(base + ["format=gbrp"])
    return f"{pre},split[sfs_a][sfs_b];[sfs_b]{lut_f}[sfs_g];[sfs_g][sfs_a]blend=all_mode=normal:all_opacity={strength:.3f},format=yuv420p"
