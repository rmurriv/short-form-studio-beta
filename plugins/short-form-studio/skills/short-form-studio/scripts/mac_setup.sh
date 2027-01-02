#!/bin/bash
# Short-Form Studio: one-go set-up for a Mac with an Apple chip (M1 or newer). No password, no Homebrew, no git.
# Everything goes in ~/.short-form-studio (the speech model in ~/.cache/huggingface, the graphics browser in
# ~/Library/Caches/ms-playwright). Safe to run again: it skips what is there, and it updates the editor.
#   SFS_APP_TAR=<file>  use this copy of the editor instead of the public GitHub page (for tests)
# Sources: conda-forge (video engine, Python, Node, Drive downloads), PyPI, Playwright, Hugging Face, GitHub.
# Remotion is never installed here: it needs its own question and a yes (SKILL.md, Step 0).
set -u
SFS="$HOME/.short-form-studio"; T="$SFS/tools"; PY="$SFS/venv/bin/python3"; LOG="$SFS/setup.log"
MM_URL="https://github.com/mamba-org/micromamba-releases/releases/download/2.10.0-1/micromamba-osx-arm64"
MM_SHA="488515013ecdeb3756bb81439a58d612866abecd0b3f3bbbc69de5e31a04efff"
APP_URL="https://codeload.github.com/rmurriv/short-form-studio-beta/tar.gz/refs/heads/main"
t0=$(date +%s); step() { echo "[$(( $(date +%s) - t0 ))s] $*"; }
stop() { echo "STOPPED: $*"; exit 1; }
tries() { for n in 1 2 3; do "$@" >>"$LOG" 2>&1 && return 0; sleep $((n * 3)); done; return 1; }
get() { curl -fsSL --retry 3 --connect-timeout 20 -o "$2" "$1"; }

[ "$(uname -s)" = Darwin ] || stop "this set-up is for a Mac. Use the phone or browser version instead."
[ "$(sysctl -n hw.optional.arm64 2>/dev/null)" = 1 ] || stop "this Mac has an Intel chip. Use the phone or browser version instead."
[ "$(sw_vers -productVersion | cut -d. -f1)" -ge 14 ] || stop "this Mac needs macOS 14 or newer: Apple menu, System Settings, General, Software Update."
free=$(df -g "$HOME" | awk 'NR==2{print $4}')
[ "$free" -ge 20 ] || stop "only $free GB is free on this Mac. Free up some space until at least 20 GB is free, then try again."
mkdir -p "$SFS" && : > "$LOG" || stop "could not write in the home folder."
W="$(mktemp -d "$SFS/.setup.XXXXXX")"; trap 'rm -rf "$W"' EXIT

step "1 of 5: the editor"
if [ -n "${SFS_APP_TAR:-}" ]; then cp "$SFS_APP_TAR" "$W/app.tgz"; else get "$APP_URL" "$W/app.tgz" 2>>"$LOG"; fi
mkdir "$W/app" && tar -xzf "$W/app.tgz" -C "$W/app" --strip-components 1 2>>"$LOG"
R=plugins/short-form-studio
if [ -f "$W/app/$R/skills/short-form-studio/SKILL.md" ]; then
  rm -rf "$SFS/app.old"; [ -d "$SFS/app" ] && mv "$SFS/app" "$SFS/app.old"
  mv "$W/app" "$SFS/app" && rm -rf "$SFS/app.old"
elif [ -d "$SFS/app" ]; then step "could not fetch a newer editor; keeping the one already here"
else stop "could not download the editor. Check the internet connection and try again."; fi

step "2 of 5: video tools"
if [ ! -x "$T/bin/ffmpeg" ] || [ ! -x "$T/bin/node" ] || [ ! -x "$T/bin/python3.12" ]; then
  # Keep the name "micromamba": some packages call it again by name while they install.
  # Its own HOME, so it leaves no .conda or .mamba folder in theirs.
  get "$MM_URL" "$W/micromamba" 2>>"$LOG" || stop "could not download the video tools. Check the internet connection and try again."
  [ "$(shasum -a 256 "$W/micromamba" | cut -d' ' -f1)" = "$MM_SHA" ] || stop "the tool download did not arrive intact. Try again."
  chmod +x "$W/micromamba"
  tries env HOME="$W" MAMBA_ROOT_PREFIX="$W/mamba" "$W/micromamba" create -y -q --no-rc -p "$T" --override-channels -c conda-forge \
    python=3.12 "ffmpeg=9.*=gpl_*" nodejs=24 rclone || stop "the video tools did not install (details: $LOG)."
fi

step "3 of 5: editing libraries"
if [ -d "$SFS/venv" ] && ! "$PY" -c "" 2>/dev/null; then rm -rf "$SFS/venv"; fi   # left over from a removed Python
[ -x "$PY" ] || "$T/bin/python3.12" -m venv "$SFS/venv" >>"$LOG" 2>&1 || stop "the editing libraries did not install (details: $LOG)."
# Turning the environment on (venv/bin/activate) is then enough to find every tool.
for b in ffmpeg ffprobe node npm npx rclone; do [ -e "$SFS/venv/bin/$b" ] || ln -sf "$T/bin/$b" "$SFS/venv/bin/$b"; done
tries "$PY" -m pip install -q --disable-pip-version-check -r "$SFS/app/$R/requirements.txt" || stop "the editing libraries did not install (details: $LOG)."

step "4 of 5: graphics renderer and speech-to-text model (the big one, about 1.6 GB)"
tries "$PY" -m playwright install chromium & a=$!
tries "$PY" -c "from huggingface_hub import snapshot_download as s; s('mlx-community/whisper-large-v3-turbo')" & b=$!
wait $a || stop "the graphics renderer did not download (details: $LOG)."
wait $b || stop "the speech-to-text model did not download (details: $LOG)."

step "5 of 5: teaching Claude where it is"
SK="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills/short-form-studio"
if [ ! -e "$SK/SKILL.md" ] || grep -q "short-form-studio/app/START-HERE.md" "$SK/SKILL.md"; then
  mkdir -p "$SK" && cat > "$SK/SKILL.md" <<'SKILL'
---
name: short-form-studio
description: Turns a video of someone talking into a finished vertical short with captions, graphics and clean sound. Use when someone says "use Short-Form Studio", make a short, make clips, edit this video, cut this into reels, TikToks or Shorts, or add captions or motion graphics.
---
Short-Form Studio is installed on this Mac. Read `~/.short-form-studio/app/START-HERE.md` in full, then follow it.
SKILL
fi
"$PY" "$SFS/app/$R/skills/short-form-studio/scripts/setup_check.py" > "$SFS/setup_check.json" 2>>"$LOG"
"$PY" - "$SFS/setup_check.json" <<'P' || stop "one part is still missing (details: $SFS/setup_check.json)."
import json, sys
r = json.load(open(sys.argv[1]))
for c in r["checks"]:
    if not c["ok"] and not c.get("optional"): print("MISSING:", c["what"])
sys.exit(0 if r["ready"] else 1)
P
step "READY"
