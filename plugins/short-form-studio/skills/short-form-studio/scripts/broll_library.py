#!/usr/bin/env python3
"""Short-Form Studio v2 — the local B-roll library: every generated cutaway is kept, tagged and reused for free.

  broll_library.py add    <client> <clip.mp4> --prompt "<prompt>" --tags "whiteboard,hands,planning"
                          [--res 480p] [--model seedance-2.5] [--source-url <higgsfield result url>] [--video <episode>]
  broll_library.py search <client> "<what the beat needs>" --video <episode> [--limit 5]
  broll_library.py use    <client> <id> --project <clip project> --video <episode>
  broll_library.py status <client> <id> approved|rejected
  broll_library.py list   <client>

Lives in ~/.short-form-studio/library/broll/<client-slug>/ (override with SFS_LIBRARY): <id>.mp4, <id>.jpg (a still
from the middle) and index.json. Owner's rules (Nov 17, 2026):
  1. A client only reuses B-roll THEY paid for: every client has their own folder, and search/use only ever look in
     the client's own folder. (Clients pay with their own Higgsfield accounts; the account id from the result URL is
     recorded as provenance.)
  2. No visible repeats: a clip is never used twice in the same video, and not again within the client's last
     RECENT_VIDEOS videos. Rejected clips are never offered.
search ranks by tag and prompt words and prints each candidate's still: LOOK at the stills before choosing — the
words only find candidates.
"""
import argparse, hashlib, json, os, re, shutil, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path

RECENT_VIDEOS = 3
STOP = set("a an and the of to in on at for with from into over under by is are was be this that it its their his her "
           "vertical 9:16 no not text logos faces face documentary b-roll broll shot close-up closeup natural light "
           "shallow depth field camera handheld slight quick quickly then".split())


def root() -> Path:
    return Path(os.environ.get("SFS_LIBRARY") or Path.home() / ".short-form-studio" / "library") / "broll"


def slug(client):
    s = re.sub(r"[^a-z0-9]+", "-", client.lower()).strip("-")
    if not s:
        sys.exit("The client name needs at least one letter or number.")
    return s


def folder(client) -> Path:
    return root() / slug(client)


def load(client) -> dict:
    p = folder(client) / "index.json"
    return json.loads(p.read_text()) if p.exists() else {"client": client, "clips": {}}


def save(client, idx):
    d = folder(client)
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / "index.json.tmp"
    tmp.write_text(json.dumps(idx, indent=1))
    tmp.replace(d / "index.json")


def words(text):
    return {w for w in re.findall(r"[a-z][a-z'-]+", (text or "").lower()) if len(w) > 2 and w not in STOP}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def probe(f):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height:format=duration", "-of", "json", str(f)], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"{f} isn't a readable video.")
    d = json.loads(r.stdout)
    s = d["streams"][0]
    return int(s["width"]), int(s["height"]), round(float(d["format"]["duration"]), 2)


def recent_videos(idx, exclude=None):
    """The client's videos, newest first, by the first time any clip was used in them."""
    first = {}
    for c in idx["clips"].values():
        for u in c.get("uses", []):
            v, k = u["video"], (u.get("seq", 0), u["date"])   # seq: exact order even within one second
            if v != exclude and (v not in first or k < first[v]):
                first[v] = k
    return [v for v, _ in sorted(first.items(), key=lambda kv: kv[1], reverse=True)]


def blocked(clip, video, recent):
    """Why this clip can't be used in `video` now (None = it can)."""
    if clip.get("status") == "rejected":
        return "rejected by the client"
    used_in = {u["video"] for u in clip.get("uses", [])}
    if video in used_in:
        return "already used in this video"
    hit = [v for v in recent[:RECENT_VIDEOS] if v in used_in]
    if hit:
        return f"used in a recent video ({hit[0]})"
    return None


def search(idx, query, video, limit=5):
    q = words(query)
    recent = recent_videos(idx, exclude=video)
    out, skipped = [], []
    for cid, c in idx["clips"].items():
        tw, pw = set(c.get("tags", [])), words(c.get("prompt", ""))
        score = 3 * len(q & tw) + len(q & pw)
        if score == 0:
            continue
        why = blocked(c, video, recent)
        if why:
            skipped.append({"id": cid, "reason": why})
            continue
        score += 1 if c.get("status") == "approved" else 0
        out.append({"id": cid, "score": score, "tags": c.get("tags", []), "prompt": c.get("prompt", ""),
                    "seconds": c.get("seconds"), "res": c.get("res"), "status": c.get("status"),
                    "uses": len(c.get("uses", [])), "still": str(folder(idx["client"]) / c["still"])})
    out.sort(key=lambda r: (-r["score"], r["uses"]))
    return out[:limit], skipped


def cmd_add(a):
    src = Path(a.file).resolve()
    if not src.exists():
        sys.exit(f"{src} doesn't exist.")
    w, h, secs = probe(src)
    cid = hashlib.sha1(src.read_bytes()).hexdigest()[:12]
    idx = load(a.client)
    d = folder(a.client)
    d.mkdir(parents=True, exist_ok=True)
    if cid in idx["clips"]:
        print(json.dumps({"id": cid, "note": "already in the library"}))
        return
    shutil.copyfile(src, d / f"{cid}.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{secs / 2:.2f}", "-i", str(src), "-frames:v", "1",
                    "-vf", "scale=270:-2", str(d / f"{cid}.jpg")], check=True)
    hf_user = (re.search(r"/(user_[A-Za-z0-9]+)/", a.source_url or "") or [None, None])[1]
    idx["clips"][cid] = {"file": f"{cid}.mp4", "still": f"{cid}.jpg", "prompt": a.prompt,
                         "tags": sorted({t.strip().lower() for t in (a.tags or "").split(",") if t.strip()} | set()),
                         "res": a.res, "model": a.model, "size": f"{w}x{h}", "seconds": secs,
                         "hf_user": hf_user, "added": now(), "status": "new", "uses": []}
    if a.video:
        idx["clips"][cid]["made_for"] = a.video
    save(a.client, idx)
    print(json.dumps({"id": cid, "file": str(d / f"{cid}.mp4"), "tags": idx["clips"][cid]["tags"]}))


def cmd_search(a):
    idx = load(a.client)
    found, skipped = search(idx, a.query, a.video, a.limit)
    print(json.dumps({"client": a.client, "candidates": found, "not_offered": skipped}, indent=1))


def cmd_use(a):
    idx = load(a.client)
    c = idx["clips"].get(a.id)
    if not c:
        sys.exit(f"Clip {a.id} isn't in {a.client}'s library (a client can only use B-roll from their own library).")
    why = blocked(c, a.video, recent_videos(idx, exclude=a.video))
    if why:
        sys.exit(f"Not reusing {a.id}: {why}.")
    proj = Path(a.project).resolve()
    dst = proj / "00_SOURCE" / "broll" / f"lib_{a.id}.mp4"
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(folder(a.client) / c["file"], dst)
    idx["seq"] = idx.get("seq", 0) + 1
    c.setdefault("uses", []).append({"video": a.video, "project": proj.name, "date": now(), "seq": idx["seq"]})
    save(a.client, idx)
    print(json.dumps({"id": a.id, "file": str(dst), "relative": f"00_SOURCE/broll/{dst.name}"}))


def cmd_status(a):
    idx = load(a.client)
    if a.id not in idx["clips"]:
        sys.exit(f"Clip {a.id} isn't in {a.client}'s library.")
    idx["clips"][a.id]["status"] = a.status
    save(a.client, idx)
    print(json.dumps({"id": a.id, "status": a.status}))


def cmd_list(a):
    idx = load(a.client)
    for cid, c in sorted(idx["clips"].items(), key=lambda kv: kv[1]["added"]):
        print(f"{cid}  {c['status']:9s} {c['seconds']:>5}s {c['res'] or '':6s} uses={len(c['uses'])}  "
              f"{', '.join(c['tags'])}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("add"); p.add_argument("client"); p.add_argument("file"); p.add_argument("--prompt", default="")
    p.add_argument("--tags", default=""); p.add_argument("--res", default="480p"); p.add_argument("--model", default="seedance-2.5")
    p.add_argument("--source-url"); p.add_argument("--video")
    p = sub.add_parser("search"); p.add_argument("client"); p.add_argument("query"); p.add_argument("--video", required=True)
    p.add_argument("--limit", type=int, default=5)
    p = sub.add_parser("use"); p.add_argument("client"); p.add_argument("id"); p.add_argument("--project", required=True)
    p.add_argument("--video", required=True)
    p = sub.add_parser("status"); p.add_argument("client"); p.add_argument("id"); p.add_argument("status", choices=["approved", "rejected", "new"])
    p = sub.add_parser("list"); p.add_argument("client")
    a = ap.parse_args()
    {"add": cmd_add, "search": cmd_search, "use": cmd_use, "status": cmd_status, "list": cmd_list}[a.cmd](a)


if __name__ == "__main__":
    main()
