#!/usr/bin/env python3
"""Short-Form Studio colour looks (LUTs).

  luts.py list [--profile rec709|applelog|slog3]
      The looks that suit this footage, numbered, as JSON.
  luts.py preview <video> --profile <p> --out sheet.jpg [--time 3.0] [--looks id,id,...] [--strength 1.0]
      One frame of the user's own clip in every suitable look, labelled with numbers, so they can pick
      by eye. Uses exactly the same filter as the render (lib/_shared/luts.py), so what they see is
      what they get. Tile 0 = no look (log footage: the neutral conversion only).
"""
import argparse, json, subprocess, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib" / "_shared"))
import hdr, luts  # noqa: E402


def cmd_list(a):
    prof = luts.norm_profile(a.profile)
    rows = [{"n": i + 1, "id": e["id"], "name": e["name"], "made_for": e["input"]}
            for i, e in enumerate(luts.usable(prof))]
    print(json.dumps({"profile": prof, "profile_name": luts.PROFILES[prof], "looks": rows}, indent=1))


def cmd_preview(a):
    from PIL import Image, ImageDraw, ImageFont
    prof = luts.norm_profile(a.profile)
    looks = [x for x in a.looks.split(",") if x] if a.looks else [e["id"] for e in luts.usable(prof)]
    tmp = Path(tempfile.mkdtemp(prefix="sfs_luts_"))
    frame = tmp / "frame.png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(a.time), "-i", a.video, "-frames:v", "1",
                    "-vf", ",".join(x for x in (hdr.vf(a.video), "scale=360:-2") if x), str(frame)], check=True)
    tiles = [(f"0  {'Original' if prof == 'rec709' else 'Converted, no look'}", luts.filter_chain(prof, None))]
    for lid in looks:
        e = luts.find(lid)
        tiles.append((f"{len(tiles)}  {e['name']}", luts.filter_chain(prof, lid, a.strength)))
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 20)
    except Exception:
        font = ImageFont.load_default(20)
    ims = []
    for label, chain in tiles:
        o = tmp / f"t{len(ims)}.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(frame), *(["-vf", chain] if chain else []), str(o)],
                       check=True)
        im = Image.open(o).convert("RGB")
        d = ImageDraw.Draw(im)
        d.rectangle([0, 0, im.width, 30], fill=(0, 0, 0))
        d.text((8, 4), label, fill=(255, 255, 255), font=font)
        ims.append(im)
    w, h = ims[0].size
    cols = min(6, len(ims))
    rows = (len(ims) + cols - 1) // cols
    sheet = Image.new("RGB", (w * cols, h * rows), (0, 0, 0))
    for i, im in enumerate(ims):
        sheet.paste(im, ((i % cols) * w, (i // cols) * h))
    sheet.save(a.out, quality=88)
    print(json.dumps({"sheet": str(Path(a.out).resolve()), "profile": prof,
                      "tiles": [{"n": i, "label": t[0].split("  ", 1)[1], "id": (looks[i - 1] if i else None)}
                                for i, t in enumerate(tiles)]}, indent=1))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    l = sub.add_parser("list"); l.add_argument("--profile", default="rec709")
    p = sub.add_parser("preview"); p.add_argument("video"); p.add_argument("--profile", default="rec709")
    p.add_argument("--out", required=True); p.add_argument("--time", type=float, default=3.0)
    p.add_argument("--looks", default=""); p.add_argument("--strength", type=float, default=1.0)
    a = ap.parse_args()
    {"list": cmd_list, "preview": cmd_preview}[a.cmd](a)


if __name__ == "__main__":
    main()
