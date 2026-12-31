#!/usr/bin/env python3
"""Short-Form Studio — optional: graphics made with Remotion (animated UI, diagrams, charts, 3D), built into the short.

  remotion.py setup                          once per computer: installs Remotion and Remotion's own Claude skills, both
                                             straight from Remotion (free download, needs Node 18+)
  remotion.py decline                        the user doesn't want it: set-up stops offering it (`setup` undoes this)
  remotion.py new <clip project> [--client "<client>"] [--accent "#2F6BFF"] [--fresh]
      Run after `engine.py <project> --to zoom` and `speakers.py caption-height --apply`. Makes 10_WORK/remotion/ with
      Scene.tsx (write the graphics here), Kit.tsx (the house motion, word timing, the free area) and data.json (words,
      length, colours, and the area clear of the head, captions and app buttons). Again: refreshes data.json and
      Kit.tsx, keeps Scene.tsx (--fresh starts it over, the old one is kept as Scene.old.tsx).
  remotion.py still <clip project> <seconds> [<seconds> ...]    pictures over the video, to check before rendering
  remotion.py render <clip project>          draws it with transparency and sets stages.mograph.overlay; then engine.py

cards.py stays the default for simple cards: faster, nothing to install. Both can be in one short.
Remotion is not part of Short-Form Studio and has its own licence: free for people and companies of up to 3, paid for
larger companies (remotion.dev/license). setup_check.py offers it with the other tools and says so.
"""
import argparse, importlib.util, json, os, shutil, subprocess, sys
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
STARTER = HERE / "remotion_starter"
HOME = Path(os.environ.get("SFS_REMOTION") or Path.home() / ".short-form-studio" / "remotion")
MIN_ROOM = 170          # px: less than this holds no readable graphic


# Remotion's skills are installed from Remotion's own repository, never shipped here (they carry no licence to share).
SKILLS = ["skills@1.12.2", "add", "remotion-dev/skills", "--global", "--yes", "--agent", "claude-code", "--skill", "*"]


def skills_ready():
    base = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    return (base / "skills" / "remotion-markup" / "SKILL.md").exists()


def load(p):
    s = importlib.util.spec_from_file_location("sfs_" + p.stem, p)
    m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
    return m


def ready():
    return (HOME / "node_modules" / "@remotion" / "cli" / "remotion-cli.js").exists()


def cmd_setup(a):
    node, npm = shutil.which("node"), shutil.which("npm")
    if not node or not npm:
        print(json.dumps({"ready": False, "error": "Node.js 18 or newer is needed (nodejs.org)"})); return 1
    HOME.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(STARTER / "package.json", HOME / "package.json")
    r = subprocess.run([npm, "install", "--ignore-scripts", "--no-audit", "--no-fund"], cwd=HOME, capture_output=True, text=True)
    ok = r.returncode == 0 and ready()
    out = {"ready": ok, "folder": str(HOME), **({} if ok else {"error": r.stderr[-800:]})}
    if not skills_ready():
        s = subprocess.run([shutil.which("npx") or "npx", "--yes", *SKILLS], capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, env={**os.environ, "DISABLE_TELEMETRY": "1"})
        if not skills_ready():
            out["skills_error"] = (s.stderr or s.stdout)[-800:]
    out["skills"] = skills_ready()
    (HOME / "declined").unlink(missing_ok=True)
    print(json.dumps(out))
    return 0 if ok and out["skills"] else 1


def cmd_decline(a):
    HOME.mkdir(parents=True, exist_ok=True)
    (HOME / "declined").write_text("The user chose not to install Remotion.\n")
    print(json.dumps({"declined": True}))
    return 0


def free_area(S, seen, caps):
    """The bigger free band of the picture, or None: {"left", "top", "width", "height", "band"}."""
    tops, chins = [h[1] for h in seen], [h[2] for h in seen]
    best = None
    for band in ("lower", "top"):
        h = 640
        while h >= MIN_ROOM and S.bands(tops, chins, h, caps)[band] is None:
            h -= 2
        if h >= MIN_ROOM and (best is None or h > best["height"]):
            low = band == "lower"
            best = {"band": band, "top": S.bands(tops, chins, h, caps)[band], "height": h,
                    "left": 196 if low else 130, "width": 688 if low else 820}
    return best


def cmd_new(a):
    proj = a.project.resolve()
    S, C = load(HERE.parent / "scripts" / "speakers.py"), load(HERE / "cards.py")
    video = S.framed_video(proj)
    if not video.exists():
        print(json.dumps({"error": "no framed picture yet: run engine.py <project> --to zoom first"})); return 2
    st = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                    "stream=r_frame_rate,nb_read_packets:format=duration", "-count_packets", "-of", "json", str(video)],
                                   capture_output=True, text=True, check=True).stdout)
    fps = Fraction(st["streams"][0]["r_frame_rate"])
    area = free_area(S, S.heads(proj) or [], S.caption_band(proj))
    if not area:
        print(json.dumps({"error": "no free space clear of the head and the captions",
                          "fix": "frame the shot wider (stages.reframe.zoom nearer 1.0) or make the captions smaller"}))
        return 2
    theme = dict((C.saved_style(a.client) if a.client else {}).get("theme") or {})
    if a.accent:
        theme["--accent"] = a.accent
    accent, card = theme.get("--accent", "#FF4D6D"), theme.get("--card-bg", "#FFFFFF")
    label = C.readable(accent, card)
    data = {"fps": float(fps), "frames": int(st["streams"][0].get("nb_read_packets") or round(float(st["format"]["duration"]) * float(fps))), "area": area,
            "words": [{k: w[k] for k in ("word", "start", "end")}
                      for w in json.loads((proj / "10_WORK" / "words_cut.json").read_text())["words"]],
            "theme": {"accent": accent, "label": accent if label.startswith("var") else label, "card": card,
                      "ink": theme.get("--ink", "#0B0B0F"), "muted": theme.get("--muted", "#8A8A94"),
                      "font": theme.get("--font", 'Inter, "Helvetica Neue", Arial, sans-serif')}}
    out = proj / "10_WORK" / "remotion"
    out.mkdir(parents=True, exist_ok=True)
    (out / "data.json").write_text(json.dumps(data, indent=1))
    for f in ("Kit.tsx", "index.tsx"):
        shutil.copyfile(STARTER / f, out / f)
    scene = out / "Scene.tsx"
    if a.fresh and scene.exists():
        scene.replace(out / "Scene.old.tsx")
    if not scene.exists():
        shutil.copyfile(STARTER / "Scene.tsx", scene)
    print(json.dumps({"scene": str(scene), "area": area, "seconds": round(data["frames"] / data["fps"], 2)}))
    return 0


def chrome():
    """Reuse the graphics renderer the cards use, so Remotion doesn't download its own."""
    from playwright.sync_api import sync_playwright
    if os.environ.get("SFS_CHROME"):
        return os.environ["SFS_CHROME"]
    with sync_playwright() as p:
        exe = Path(p.chromium.executable_path)
    shells = sorted(exe.parents[0].glob("chrome-headless-shell*")) or \
        sorted(q for d in exe.parents if d.name.startswith("chromium-") for q in d.parent.glob("chromium_headless_shell-*/*/*headless*shell*")
               if q.is_file() and os.access(q, os.X_OK))
    return str(shells[-1]) if shells else (str(exe) if exe.exists() else None)


def remotion(proj, *args):
    if not ready():
        sys.exit("Remotion is not installed yet: remotion.py setup")
    src = proj / "10_WORK" / "remotion"
    if not (src / "Scene.tsx").exists():
        sys.exit("No scene yet: remotion.py new <clip project>")
    link = src / "node_modules"
    if not link.exists():
        link.symlink_to(HOME / "node_modules", target_is_directory=True)
    exe = chrome()
    cmd = ["node", str(HOME / "node_modules" / "@remotion" / "cli" / "remotion-cli.js"), args[0], str(src / "index.tsx"), "Scene",
           *args[1:], "--log", "error", *(["--browser-executable", exe] if exe else [])]
    r = subprocess.run(cmd, cwd=src, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"Remotion failed:\n{(r.stdout + r.stderr)[-2500:]}")


def cmd_still(a):
    proj = a.project.resolve()
    video = load(HERE.parent / "scripts" / "speakers.py").framed_video(proj)
    d = json.loads((proj / "10_WORK" / "remotion" / "data.json").read_text())
    out = []
    for t in a.times:
        png, jpg = (proj / "10_WORK" / "remotion" / f"still_{t:05.2f}.{x}" for x in ("png", "jpg"))
        remotion(proj, "still", str(png), "--frame", str(min(d["frames"] - 1, round(t * d["fps"]))), "--image-format", "png")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", str(video), "-i", str(png), "-filter_complex",
                        "[0:v]scale=1080:1920[b];[b][1:v]overlay", "-frames:v", "1", str(jpg)], check=True)
        png.unlink(); out.append(str(jpg))
    print(json.dumps({"stills": out}))
    return 0


def cmd_render(a):
    proj = a.project.resolve()
    mov = proj / "10_WORK" / "remotion" / "overlay.mov"
    remotion(proj, "render", str(mov), "--image-format", "png", "--pixel-format", "yuva444p10le", "--codec", "prores",
             "--prores-profile", "4444", "--muted")
    mp = proj / "manifest.json"
    m = json.loads(mp.read_text())
    m.setdefault("stages", {}).setdefault("mograph", {})["overlay"] = str(mov)
    mp.write_text(json.dumps(m, indent=2))
    print(json.dumps({"overlay": str(mov), "next": "engine.py <clip project>"}))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("setup"); sub.add_parser("decline")
    n = sub.add_parser("new"); n.add_argument("project", type=Path); n.add_argument("--client"); n.add_argument("--accent")
    n.add_argument("--fresh", action="store_true")
    s = sub.add_parser("still"); s.add_argument("project", type=Path); s.add_argument("times", type=float, nargs="+")
    r = sub.add_parser("render"); r.add_argument("project", type=Path)
    a = ap.parse_args()
    return {"setup": cmd_setup, "decline": cmd_decline, "new": cmd_new, "still": cmd_still, "render": cmd_render}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
