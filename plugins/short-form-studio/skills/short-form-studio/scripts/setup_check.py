#!/usr/bin/env python3
"""Short-Form Studio — setup check.

Run with the system Python (any python3): it checks every tool the workflow needs and prints
one JSON report. Each missing item carries a plain-English explanation and the exact command
that fixes it. Claude explains the report to the user and runs the fixes ONLY after a yes.

    python3 setup_check.py            # check only (safe, changes nothing)
    python3 setup_check.py --drive    # also check Google Drive download support (rclone)

Everything Python-side lives in ONE private environment: ~/.short-form-studio/venv
Mac: with Homebrew, tools install through it; without it, scripts/mac_setup.sh installs everything, no password needed
(Apple chips; an Intel Mac still needs Homebrew). Windows is not supported for now (Dec 31, 2026): its winget
commands below are kept for a later version.
Linux (Ubuntu / Debian: Claude cloud sessions) installs through apt; references/cloud_session.md has the rest.
On Windows, Claude Code runs commands in Git Bash, so the fix commands below are written for it.
"""
import json, os, platform, shutil, subprocess, sys
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parents[3]
HOME = Path.home() / ".short-form-studio"
VENV = HOME / "venv"
WIN = platform.system() == "Windows"
VPY = VENV / ("Scripts/python.exe" if WIN else "bin/python3")
REQ = PLUGIN_ROOT / "requirements.txt"
CAPTION_FONTS = PLUGIN_ROOT / "skills" / "caption-clips" / "fonts"
LINUX_FONTS = Path.home() / ".local" / "share" / "fonts" / "short-form-studio"
sys.dont_write_bytecode = True      # leave no __pycache__ in the plugin folder
sys.path.insert(0, str(Path(__file__).resolve().parent))
import browser


def run(cmd, timeout=60):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except Exception as e:
        return 1, str(e)


def find_brew():
    return shutil.which("brew") or next((p for p in ("/opt/homebrew/bin/brew", "/usr/local/bin/brew") if Path(p).exists()), None)


def item(key, ok, what, why, fix=None, needs_user=False, optional=False):
    return {"check": key, "ok": bool(ok), "what": what, "why_it_matters": why,
            "fix_command": None if ok else fix, "user_must_do_it": bool(needs_user and not ok),
            **({"optional": True} if optional else {})}


def model_ready(cache, folder, weights):
    """The model's weights file is really there. A blocked download leaves the folder behind without it."""
    return any(f.exists() and f.stat().st_size > 1_000_000 for f in cache.glob(f"{folder}/snapshots/*/{weights}"))


def main():
    drive = "--drive" in sys.argv
    mac = platform.system() == "Darwin"
    linux = platform.system() == "Linux" and bool(shutil.which("apt-get"))
    report = []
    apt = ""

    if not (mac or WIN or linux):
        report.append(item("platform", False, "This version runs on a Mac or in a Claude cloud session.",
                           "Other systems aren't supported yet.", None, True))

    if WIN:
        wg = shutil.which("winget")
        report.append(item("winget", wg, "winget (Windows' built-in app installer)",
                           "Used to install the video tools below.",
                           "Install 'App Installer' from the Microsoft Store, then open a new terminal.", needs_user=True))
        inst = {"ffmpeg": "winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements",
                "python": "winget install --id Python.Python.3.12 -e --accept-source-agreements --accept-package-agreements",
                "node": "winget install --id OpenJS.NodeJS.LTS -e --accept-source-agreements --accept-package-agreements",
                "rclone": "winget install --id Rclone.Rclone -e --accept-source-agreements --accept-package-agreements"}
        after = " (then close and reopen Claude Code so it sees the new program)"
    elif not mac:
        sudo = "" if os.geteuid() == 0 else "sudo "
        apt = f"{sudo}apt-get update -qq && {sudo}env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "
        # libgl1 + glib: face tracking (OpenCV) needs them; noto emoji: emoji in captions and cards
        inst = {"ffmpeg": apt + "ffmpeg fontconfig fonts-noto-color-emoji", "rclone": apt + "rclone", "node": apt + "nodejs npm",
                "python": apt + "python3 python3-venv python3-pip libgl1 libglib2.0-0"}
        after = ""
    else:
        # mac_setup.sh links its tools into the private environment: find them there, whichever Python runs this check
        os.environ["PATH"] = os.pathsep.join([str(VENV / "bin"), os.environ.get("PATH", "")])
        brew = find_brew()
        if brew or platform.machine() != "arm64":
            report.append(item("homebrew", brew, "Homebrew (the Mac's free app installer)",
                               "Used to install the video tools below.",
                               '/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"',
                               needs_user=True))
            B = brew or "brew"
            inst = {"ffmpeg": f"{B} install ffmpeg", "python": f"{B} install python@3.12", "rclone": f"{B} install rclone",
                    "node": f"{B} install node"}
        else:
            one = f'bash "{Path(__file__).resolve().parent / "mac_setup.sh"}"'      # installs all of them in one go
            inst = {k: one for k in ("ffmpeg", "python", "rclone", "node")}
        after = ""

    ff = shutil.which("ffmpeg")
    libass = False
    if ff:
        _, out = run([ff, "-hide_banner", "-filters"])
        libass = " ass " in out or "subtitles" in out
    report.append(item("ffmpeg", ff and libass and shutil.which("ffprobe"),
                       "FFmpeg (the video engine) with caption support",
                       "Every cut, reframe, caption and export runs through it.",
                       inst["ffmpeg"] + after))

    py_ok = False
    cands = ("python3.12", "python3.11", "python3.10", "python3", "python", "py") if WIN else \
        ("python3.12", "python3.11", "python3.10", "python3")
    for cand in cands:
        p = shutil.which(cand) or (f"/opt/homebrew/bin/{cand}" if Path(f"/opt/homebrew/bin/{cand}").exists() else None)
        if p and WIN and "WindowsApps" in p:
            continue                       # the Microsoft Store placeholder, not a real Python
        if p:
            probe = "import sys;print(sys.version_info>=(3,10))"
            if linux and not VPY.exists():
                probe = "import ensurepip, venv;" + probe      # Ubuntu ships Python without them (python3-venv)
            code, out = run([p, "-c", probe])
            if code == 0 and "True" in out:
                py_ok = p; break
    report.append(item("python", py_ok, "Python 3.10 or newer",
                       "Runs the editing scripts." + ("" if linux else " (The Mac's built-in Python is too old.)"),
                       inst["python"] + after))
    base_py = py_ok or "python3.12"

    venv_ok = VPY.exists()
    report.append(item("environment", venv_ok, "Private Python environment for this workflow",
                       "Keeps the editing tools separate from anything else on the computer.",
                       f'"{base_py}" -m venv "{VENV}"'))

    pkgs_ok = False
    if venv_ok:
        code, _ = run([str(VPY), "-c", "import cv2, numpy, faster_whisper, playwright, librosa, PIL"])
        pkgs_ok = code == 0
    report.append(item("python_packages", pkgs_ok, "Editing libraries (face tracking, Whisper, graphics)",
                       "Face tracking, transcription and the motion-graphics renderer.",
                       f'"{VPY}" -m pip install --upgrade pip && "{VPY}" -m pip install -r "{REQ}" playwright'))

    chrome_ok = False
    if pkgs_ok:
        code, _ = run([str(VPY), "-c",
                       f"import sys; sys.dont_write_bytecode = True; sys.path.insert(0, {str(Path(__file__).resolve().parent)!r}); import browser\n"
                       "from playwright.sync_api import sync_playwright as s\n"
                       "with s() as p: b=browser.launch(p); b.close()"], timeout=120)
        chrome_ok = code == 0
    report.append(item("graphics_browser", chrome_ok, "Graphics renderer (a private copy of Chromium)",
                       "Draws the motion-graphics cards frame by frame. STOP if this is missing: fix it before editing, and never "
                       "replace it with still images or plain fades. In a cloud session the usual cause is that "
                       "cdn.playwright.dev and playwright.download.prss.microsoft.com are not on the allowed hosts.",
                       (apt + "libatomic1 && " if linux else "") + f'"{VPY}" -m playwright install '
                       + ("--with-deps " if linux else "") + "chromium"))

    apple_silicon = mac and platform.machine() == "arm64"
    cache = Path.home() / ".cache" / "huggingface" / "hub"
    if apple_silicon:
        mlx_ok = False
        if venv_ok:
            code, _ = run([str(VPY), "-c", "import mlx_whisper"])
            mlx_ok = code == 0
        report.append(item("fast_whisper", mlx_ok, "Fast Whisper for Apple Silicon (uses the Mac's GPU)",
                           "Transcribes several times faster than the standard version.",
                           f'"{VPY}" -m pip install mlx-whisper'))
        whisper_ok = model_ready(cache, "models--mlx-community--whisper-large-v3-turbo*", "weights.*")
        report.append(item("whisper_model", whisper_ok, "Whisper speech-to-text model (about 1.6 GB, one time)",
                           "Turns speech into word-by-word timings for cuts and captions. Runs on this computer.",
                           f'"{VPY}" -c "from huggingface_hub import snapshot_download as s; s(\'mlx-community/whisper-large-v3-turbo\')"'))
    else:
        whisper_ok = model_ready(cache, "models--Systran--faster-whisper-small*", "model.bin")
        report.append(item("whisper_model", whisper_ok, "Whisper speech-to-text model (about 500 MB, one time)",
                           "Turns speech into word-by-word timings for cuts and captions. Runs on this computer. If it stays "
                           "missing in a cloud session, the hosts huggingface.co, cdn-lfs.hf.co, cdn-lfs-us-1.hf.co, "
                           "us.aws.cdn.hf.co and cas-bridge.xethub.hf.co must all be allowed.",
                           f'"{VPY}" -c "from faster_whisper import WhisperModel; WhisperModel(\'small\', device=\'cpu\', compute_type=\'int8\')"'))

    if linux:
        fonts_ok = LINUX_FONTS.is_dir() and any(LINUX_FONTS.glob("*.ttf"))
        report.append(item("bundled_fonts", fonts_ok, "The plugin's own Inter fonts, made available to the graphics renderer",
                           "Without them the motion graphics fall back to a plain system font.",
                           f'mkdir -p "{LINUX_FONTS}" && cp "{CAPTION_FONTS}/Inter.ttf" "{CAPTION_FONTS}"/studio/*.ttf '
                           f'"{LINUX_FONTS}/" && fc-cache -f "{LINUX_FONTS}"'))

    if WIN:
        dirs = [Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts",
                Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts"]
        helv = any(f.name.lower().startswith("helveticaneue") for d in dirs if d.is_dir() for f in d.iterdir())
    else:
        helv = any(Path(p).exists() for p in ("/System/Library/Fonts/HelveticaNeue.ttc",
                                              "/System/Library/Fonts/Supplemental/HelveticaNeue.ttc"))
        if linux:
            helv = bool(shutil.which("fc-list")) and bool(run(["fc-list", ":fullname=Helvetica Neue Black"])[1].strip())
    report.append({"check": "caption_font", "ok": True,
                   "what": "Helvetica Neue" if helv else "Inter (Helvetica Neue not installed; Inter ships with the plugin)",
                   "why_it_matters": "Default caption font. Inter Bold ships with the workflow as the fallback.",
                   "fix_command": None, "user_must_do_it": False})

    # Remotion: richer graphics (animated app screens, charts). Offered as its own question,
    # with the notice in SKILL.md Step 0; every other part works without it.
    rem = HOME / "remotion"
    if not (rem / "declined").exists():
        node = False
        if shutil.which("node") and shutil.which("npx"):
            code, out = run(["node", "-p", "+process.versions.node.split('.')[0]>=18"])
            node = code == 0 and "true" in out
        report.append(item("node", node, "Node.js 18 or newer (free)", "Runs Remotion, which makes the richer graphics.",
                           inst["node"] + after, optional=True))
        skills = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "skills" / "remotion-markup" / "SKILL.md"
        cli = rem / "node_modules" / "@remotion" / "cli" / "remotion-cli.js"
        report.append(item("remotion", cli.exists() and skills.exists(),
                           "Remotion and its Claude skills (about 240 MB, from remotion.dev)",
                           "Animated app screens, switches, charts and diagrams on the spoken words. Remotion is a separate "
                           "tool from another company with its own licence: free for people and companies of up to 3, paid for larger "
                           "companies. Using it, and checking the licence fits, is the user's own responsibility.",
                           f'"{VPY}" "{PLUGIN_ROOT}/skills/short-form-studio/motion/remotion.py" setup', optional=True))

    if drive:
        rc = shutil.which("rclone")
        report.append(item("rclone", rc, "rclone (downloads from Google Drive)",
                           "Fetches footage from a Drive link, resumes if interrupted, checks the file arrived intact.",
                           inst["rclone"] + after))
        remotes = ""
        if rc:
            _, remotes = run([rc, "listremotes"])
        report.append(item("drive_connected", "gdrive:" in remotes, "Google Drive connected to rclone",
                           "rclone needs one-time permission to read your Drive.",
                           "rclone config create gdrive drive scope=drive.readonly", needs_user=True))

    free_gb = shutil.disk_usage(str(Path.home())).free / 1e9
    need_gb = 8 if linux else 20           # a cloud machine has ~30 GB in all and works at 1080 on short clips
    report.append(item("disk", free_gb >= need_gb, f"Free disk space: {free_gb:.0f} GB",
                       ("Work files are large." if linux else "4K work files are large.") + f" Keep at least {need_gb} GB free.",
                       "Free up space (empty the " + ("Recycle Bin" if WIN else "Trash") + ", move old projects to an external drive).", True))

    missing = [r for r in report if not r["ok"]]
    print(json.dumps({"ready": all(r.get("optional") for r in missing), "python": str(VPY), "plugin_root": str(PLUGIN_ROOT),
                      "missing": sum(not r.get("optional") for r in missing), "optional_missing": [r["check"] for r in missing if r.get("optional")], "checks": report}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
