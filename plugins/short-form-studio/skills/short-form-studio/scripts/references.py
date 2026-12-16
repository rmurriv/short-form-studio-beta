#!/usr/bin/env python3
"""Short-Form Studio v2 — the client's reference library: screenshots and videos of styles they like, kept with
tags and their own words, and offered again on every new video (owner, Nov 17: "add videos and screenshots of
different styles and references for future videos").

  references.py add    <client> <file or link> [<file or link> …] --tags "lower-third,dark,list" --note "<their words>"
  references.py list   <client> [--tags list,dark] [--kind image|video]
  references.py sheet  <client> --out <sheet.jpg> [--tags …]       # one numbered picture of the references
  references.py pick   <client> --tags graphics,lower-third [--limit 5]   # paths for Part 2's reference step
  references.py use    <client> <id> [<id> …] --video "<episode>"       # record that these guided a video
  references.py remove <client> <id>

Lives in ~/.short-form-studio/library/references/<client-slug>/ (override with SFS_LIBRARY): each reference's file,
a still (for videos: three stills from 25/50/75 %), and index.json. Files on this computer are copied in; a link
(YouTube, TikTok, Instagram…) is downloaded with yt-dlp, kept for this client's own reference only.
Tags say what the reference is FOR, so they come back at the right moment, e.g.
  graphics, lower-third, top-band, list, label, numbers, dark, light, brand-colours,
  captions, word-by-word, pacing, transition, b-roll, hook, framing.
When Part 2 asks for 3-5 reference images: `pick` first; show the client the `sheet` and ask "Use these again, or
add new ones?" (new ones get `add`ed). When a graphics style is approved, `taste.py style-save … --refs <ids>` links
the references that shaped it to the client's style kit.
"""
import argparse, hashlib, json, os, re, shutil, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path

IMAGES = {".png", ".jpg", ".jpeg", ".webp", ".heic", ".gif"}
VIDEOS = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}


def root() -> Path:
    return Path(os.environ.get("SFS_LIBRARY") or Path.home() / ".short-form-studio" / "library") / "references"


def slug(client):
    s = re.sub(r"[^a-z0-9]+", "-", client.lower()).strip("-")
    if not s:
        sys.exit("The client name needs at least one letter or number.")
    return s


def folder(client) -> Path:
    return root() / slug(client)


def load(client) -> dict:
    p = folder(client) / "index.json"
    return json.loads(p.read_text()) if p.exists() else {"client": client, "refs": {}}


def save(client, idx):
    d = folder(client); d.mkdir(parents=True, exist_ok=True)
    (d / "index.json.tmp").write_text(json.dumps(idx, indent=1))
    (d / "index.json.tmp").replace(d / "index.json")


def tags_of(s):
    return sorted({t.strip().lower() for t in (s or "").split(",") if t.strip()})


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def duration(f):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def fetch_link(url, dest_dir):
    """Download a reference video from a link (yt-dlp), smallest sensible quality; returns the file."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    out = dest_dir / "dl.%(ext)s"
    r = subprocess.run([sys.executable, "-m", "yt_dlp", "-q", "--no-warnings", "--no-playlist", "-f",
                        "b[height<=1080][ext=mp4]/bv*[height<=1080]+ba/b", "--merge-output-format", "mp4",
                        "-o", str(out), url], capture_output=True, text=True)
    files = sorted(dest_dir.glob("dl.*"))
    if r.returncode != 0 or not files:
        sys.exit(f"Couldn't download {url}: {(r.stderr or r.stdout).strip()[-300:]}")
    return files[0]


def stills(src, d, rid, kind):
    """Small preview image(s): the image itself, or 3 frames across a video."""
    if kind == "image":
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vf", "scale=360:-2", "-frames:v", "1",
                        str(d / f"{rid}.jpg")], check=True)
        return [f"{rid}.jpg"]
    dur, out = duration(src), []
    for k, frac in enumerate((0.25, 0.5, 0.75)):
        name = f"{rid}_{k}.jpg"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{dur * frac:.2f}", "-i", str(src), "-frames:v", "1",
                        "-vf", "scale=360:-2", str(d / name)], check=True)
        out.append(name)
    return out


def cmd_add(a):
    idx, d = load(a.client), folder(a.client)
    d.mkdir(parents=True, exist_ok=True)
    added = []
    for item in a.items:
        is_link = bool(re.match(r"https?://", item))
        src = fetch_link(item, d / "_incoming") if is_link else Path(item).expanduser().resolve()
        if not src.exists():
            sys.exit(f"{src} doesn't exist.")
        ext = src.suffix.lower()
        kind = "image" if ext in IMAGES else "video" if ext in VIDEOS else None
        if not kind:
            sys.exit(f"{src.name}: use a picture (png, jpg, webp, heic) or a video (mp4, mov, webm).")
        rid = hashlib.sha1(src.read_bytes()).hexdigest()[:10]
        if rid in idx["refs"]:
            added.append({"id": rid, "note": "already in the library"}); continue
        dst = d / f"{rid}{'.jpg' if ext == '.heic' else ext}"
        if ext == ".heic":                       # browsers and the graphics renderer can't show HEIC
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), str(dst)], check=True)
        else:
            shutil.copyfile(src, dst)
        idx["refs"][rid] = {"file": dst.name, "kind": kind, "stills": stills(dst, d, rid, kind),
                            "tags": tags_of(a.tags), "note": a.note or "", "source": item if is_link else src.name,
                            "seconds": round(duration(dst), 1) if kind == "video" else None,
                            "added": now(), "used_in": []}
        added.append({"id": rid, "kind": kind, "tags": idx["refs"][rid]["tags"]})
    shutil.rmtree(d / "_incoming", ignore_errors=True)
    save(a.client, idx)
    print(json.dumps({"added": added}, indent=1))


def matches(ref, tags, kind=None):
    return set(tags) <= set(ref["tags"]) and (kind is None or ref["kind"] == kind)


def ranked(idx, tags, kind=None):
    """Best first: references with ALL the tags; then those with the most of them; least recently used first."""
    out = []
    for rid, r in idx["refs"].items():
        hit = len(set(tags) & set(r["tags"])) if tags else 0
        if kind and r["kind"] != kind:
            continue
        if tags and not hit:
            continue
        out.append((-(hit == len(tags)), -hit, len(r["used_in"]), r["added"], rid))
    return [o[-1] for o in sorted(out)]


def cmd_list(a):
    idx = load(a.client)
    ids = ranked(idx, tags_of(a.tags), a.kind)
    d = folder(a.client)
    print(json.dumps([{"id": i, **{k: idx["refs"][i][k] for k in ("kind", "tags", "note", "seconds")},
                       "file": str(d / idx["refs"][i]["file"]), "stills": [str(d / s) for s in idx["refs"][i]["stills"]],
                       "used": len(idx["refs"][i]["used_in"])} for i in ids], indent=1))


def cmd_pick(a):
    idx = load(a.client)
    ids = ranked(idx, tags_of(a.tags))[: a.limit]
    d = folder(a.client)
    print(json.dumps({"refs": [{"id": i, "kind": idx["refs"][i]["kind"], "note": idx["refs"][i]["note"],
                                "look_at": [str(d / s) for s in idx["refs"][i]["stills"]]} for i in ids],
                      "note": "" if ids else f"no references for {a.client} with those tags yet: ask for 3-5"}, indent=1))


def cmd_sheet(a):
    from PIL import Image, ImageDraw, ImageFont
    idx = load(a.client)
    ids = ranked(idx, tags_of(a.tags))
    if not ids:
        sys.exit(f"No references for {a.client} yet.")
    d, tw, th, pad = folder(a.client), 360, 300, 16
    cols = min(4, len(ids)); rows = -(-len(ids) // cols)
    sheet = Image.new("RGB", (cols * (tw + pad) + pad, rows * (th + 64 + pad) + pad), (17, 17, 20))
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype(str(Path(__file__).resolve().parents[2] / "caption-clips" / "fonts" / "studio"
                                      / "Inter-Bold.ttf"), 18)
    except Exception:
        font = ImageFont.load_default()
    for n, rid in enumerate(ids):
        r = idx["refs"][rid]
        x, y = pad + (n % cols) * (tw + pad), pad + (n // cols) * (th + 64 + pad)
        stills_ = [Image.open(d / s).convert("RGB") for s in r["stills"]]
        if len(stills_) == 1:
            im = stills_[0]; im.thumbnail((tw, th)); sheet.paste(im, (x + (tw - im.width) // 2, y + (th - im.height) // 2))
        else:                                   # a video: its three stills side by side
            w3 = (tw - 8) // 3
            for k, im in enumerate(stills_):
                im.thumbnail((w3, th)); sheet.paste(im, (x + k * (w3 + 4), y + (th - im.height) // 2))
        label = f"{n + 1}. {'VIDEO ' if r['kind'] == 'video' else ''}{', '.join(r['tags'][:4])}"
        draw.text((x, y + th + 6), label, fill=(235, 235, 240), font=font)
        draw.text((x, y + th + 30), (r["note"] or "")[:44], fill=(150, 150, 160), font=font)
    out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=90)
    print(json.dumps({"sheet": str(out), "numbered": ids}))


def cmd_use(a):
    idx = load(a.client)
    for rid in a.ids:
        if rid not in idx["refs"]:
            sys.exit(f"No reference {rid} for {a.client}.")
        idx["refs"][rid]["used_in"].append({"video": a.video, "at": now()})
    save(a.client, idx)
    print(json.dumps({"used": a.ids, "video": a.video}))


def cmd_remove(a):
    idx, d = load(a.client), folder(a.client)
    r = idx["refs"].pop(a.id, None)
    if not r:
        sys.exit(f"No reference {a.id} for {a.client}.")
    for f in [r["file"], *r["stills"]]:
        (d / f).unlink(missing_ok=True)
    save(a.client, idx)
    print(json.dumps({"removed": a.id}))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("add"); p.add_argument("client"); p.add_argument("items", nargs="+")
    p.add_argument("--tags", default=""); p.add_argument("--note", default="")
    p = sub.add_parser("list"); p.add_argument("client"); p.add_argument("--tags", default="")
    p.add_argument("--kind", choices=["image", "video"])
    p = sub.add_parser("pick"); p.add_argument("client"); p.add_argument("--tags", default="")
    p.add_argument("--limit", type=int, default=5)
    p = sub.add_parser("sheet"); p.add_argument("client"); p.add_argument("--out", required=True)
    p.add_argument("--tags", default="")
    p = sub.add_parser("use"); p.add_argument("client"); p.add_argument("ids", nargs="+")
    p.add_argument("--video", required=True)
    p = sub.add_parser("remove"); p.add_argument("client"); p.add_argument("id")
    a = ap.parse_args()
    return {"add": cmd_add, "list": cmd_list, "pick": cmd_pick, "sheet": cmd_sheet, "use": cmd_use,
            "remove": cmd_remove}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
