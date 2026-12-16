#!/usr/bin/env python3
"""Short-Form Studio v2 — optional posting schedule through OpusClip (only after an explicit yes).

  post_plan.py plan <client> <short.mp4> [<short.mp4> …] --start 2026-12-01 [--time 17:00] [--tz America/New_York]
                    [--platforms youtube,tiktok,instagram] [--every-days 1] --out <posting_plan.json>
  post_plan.py compare <our short.mp4> <OpusClip's export.mp4>          # is the re-upload unchanged?

OpusClip can only post its own clips, so each finished short is uploaded back (Spike T3, tested Nov 18):
  create_upload_link → PUT → submit_project {videoUrl: upload_id, skipCurate: true, enableCaption: false,
  aspectRatio: "portrait"} → list_clips until COMPLETE (about 2 min) → export_clip → `compare`.
  Costs 10 OpusClip minutes per short (say so before the yes). Upload and schedule in the same session.
  Checked Nov 18: no re-crop, no captions or emoji burned in (SSIM ≥ 0.985 every frame; `compare` counts strongly changed pixels); OpusClip makes the sound
  about 2 dB quieter (its own normalising) — tell the user, it's normal.
Then one schedule_publish per short and platform at the planned times; OpusClip never posts by itself: each
returns an approval link. Combine all the tokens into ONE link (https://clip.opus.pro/agent-approvals#<t1>,<t2>,…)
and hand it over at once: links are short-lived (the first one in the test expired). After the user approves,
list_scheduled_posts and read the schedule back (date, time, platform). Offer unschedule_publish (also approved
in the app).

plan reads the profile's posting.times / posting.cadence / posting.accounts when the flags aren't given, and
spreads the shorts one per day (or every N days) at the same local time, in the order given (best first).
"""
import argparse, importlib.util, json, re, subprocess, sys
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("sfs_profile", HERE / "profile.py")
profile = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(profile)
PLATFORMS = {"youtube": "YOUTUBE", "tiktok": "TIKTOK_BUSINESS", "instagram": "INSTAGRAM_BUSINESS"}
SHOWN = {"YOUTUBE": "YouTube", "TIKTOK_BUSINESS": "TikTok", "INSTAGRAM_BUSINESS": "Instagram"}
CHANGED = 0.001          # a frame "changed" when more than 0.1 % of its pixels moved a lot (a small emoji is ~0.3 %)
MIN_RUN = 24             # ...for at least 1 s in a row: added captions / emoji stay up that long. A moving graphic
                         # landing one frame apart in OpusClip's re-encode gave a 10-frame run (house-math, Nov 18)
OPUS_MIN_PER_SHORT = 10


def schedule(n, start, at, tz, every_days=1):
    """n posting slots: start date, then every `every_days` days, at the same local time -> [(local, utc)]."""
    zone = ZoneInfo(tz)
    out = []
    for k in range(n):
        local = datetime.combine(start + timedelta(days=k * every_days), at, tzinfo=zone)
        out.append((local, local.astimezone(ZoneInfo("UTC"))))
    return out


def cmd_plan(a):
    prof = profile.load(a.client) or {}
    post = prof.get("posting") or {}
    at = time.fromisoformat(a.time or (post.get("times") or ["17:00"])[0])
    tz = a.tz or post.get("tz") or "America/New_York"
    every = a.every_days or {"daily": 1, "every-other-day": 2, "weekly": 7}.get(post.get("cadence"), 1)
    plats = [p.strip().lower() for p in (a.platforms or ",".join(post.get("accounts") or ["youtube"])).split(",") if p.strip()]
    bad = [p for p in plats if p not in PLATFORMS]
    if bad:
        sys.exit(f"Unknown platform(s): {', '.join(bad)} (use {', '.join(PLATFORMS)}).")
    start = date.fromisoformat(a.start)
    if start <= date.today():
        sys.exit("Start the schedule tomorrow or later.")
    slots = schedule(len(a.shorts), start, at, tz, every)
    rows = [{"n": k, "file": str(Path(f).resolve()), "title": Path(f).stem,
             "local": loc.strftime("%a %b %d, %I:%M %p %Z"), "publish_at": utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
             "platforms": [PLATFORMS[p] for p in plats], "opus_project": None, "opus_clip": None, "schedule_ids": []}
            for k, (f, (loc, utc)) in enumerate(zip(a.shorts, slots), 1)]
    for r in rows:
        if not Path(r["file"]).exists():
            sys.exit(f"Not found: {r['file']}")
    plan = {"client": a.client, "tz": tz, "posts": rows, "opus_minutes": OPUS_MIN_PER_SHORT * len(rows),
            "schedules": len(rows) * len(plats)}
    Path(a.out).write_text(json.dumps(plan, indent=1))
    print(json.dumps({"out": a.out, "opus_minutes": plan["opus_minutes"], "schedules": plan["schedules"],
                      "table": [f"{r['local']} · {', '.join(SHOWN[p] for p in r['platforms'])} · {r['title']}"
                                for r in rows]}, indent=1))


def changed_per_frame(a, b, w=270, h=480, level=48):
    """Per frame: the share of pixels whose brightness differs by more than `level` (of 255). Re-encoding moves
    pixels a little; burned-in captions, emoji or a re-crop move a whole patch a lot. (A whole-frame SSIM hardly
    notices a caption-sized box: 0.98 in the test.)"""
    import numpy as np
    size = w * h
    cmd = lambda f: subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(f), "-vf", f"scale={w}:{h}", "-f", "rawvideo",
                                      "-pix_fmt", "gray", "-"], stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL)
    pa, pb = cmd(a), cmd(b)          # frame by frame: two whole shorts in memory at once failed once (Nov 18)
    out = []
    try:
        while True:
            x, y = pa.stdout.read(size), pb.stdout.read(size)
            if len(x) < size or len(y) < size:
                break
            d = np.abs(np.frombuffer(x, np.uint8).astype(np.int16) - np.frombuffer(y, np.uint8).astype(np.int16))
            out.append(float((d > level).mean()))
    finally:
        for p_ in (pa, pb):
            p_.kill(); p_.wait()
    return out


def lufs(f):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(f), "-af", "ebur128", "-f", "null", "-"],
                       capture_output=True, text=True)
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    return float(m[-1]) if m else None


def longest_run(changed, level=CHANGED):
    """(length, first frame) of the longest stretch of consecutive changed frames."""
    best, cur, start, best_start = 0, 0, 0, 0
    for i, v in enumerate(changed):
        if v > level:
            if cur == 0:
                start = i
            cur += 1
            if cur > best:
                best, best_start = cur, start
        else:
            cur = 0
    return best, best_start


def cmd_compare(a):
    missing = [f for f in (a.ours, a.theirs) if not Path(f).exists()]
    if missing:
        print(json.dumps({"ok": False, "note": f"file not found: {missing[0]}"})); return 2
    c = changed_per_frame(a.ours, a.theirs)
    if not c:
        print(json.dumps({"ok": False, "note": "couldn't compare the two files"})); return 2
    lo, la = lufs(a.ours), lufs(a.theirs)
    run, at = longest_run(c)
    ok = run < MIN_RUN
    print(json.dumps({"ok": ok, "longest_change_frames": run, "from_frame": at, "frames": len(c),
                      "loudness_ours": lo, "loudness_opusclip": la,
                      "note": "unchanged apart from re-encoding" if ok else
                              "OpusClip changed the picture for 1 s or more (captions, emoji or a re-crop?): look at "
                              "that frame, don't post"}))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan"); p.add_argument("client"); p.add_argument("shorts", nargs="+")
    p.add_argument("--start", required=True); p.add_argument("--time"); p.add_argument("--tz")
    p.add_argument("--platforms"); p.add_argument("--every-days", type=int); p.add_argument("--out", required=True)
    p = sub.add_parser("compare"); p.add_argument("ours"); p.add_argument("theirs")
    a = ap.parse_args()
    return {"plan": cmd_plan, "compare": cmd_compare}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
