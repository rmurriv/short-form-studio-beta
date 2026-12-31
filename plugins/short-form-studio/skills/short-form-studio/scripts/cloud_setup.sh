#!/usr/bin/env bash
# Short-Form Studio — setup script for a Claude cloud environment (Ubuntu 24.04).
# Paste this whole file into the cloud environment's "Setup script" box. It runs once, as root, and the result is
# cached for later sessions. It installs only free, public tools; it holds no personal data and no keys.
# The allowed-domains list is in references/cloud_session.md. It always finishes with exit 0: whatever could not
# be installed is reported (and fixed) by setup_check.py at the start of the session.
set -u
export DEBIAN_FRONTEND=noninteractive
S=""; [ "$(id -u)" = 0 ] || S="sudo"
SFS="$HOME/.short-form-studio"; PY="$SFS/venv/bin/python3"
t0=$(date +%s); step() { echo "[$(( $(date +%s) - t0 ))s] $*"; }

step "video tools"
$S apt-get update -qq
$S env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends ffmpeg fontconfig \
  fonts-noto-color-emoji python3 python3-venv python3-pip libgl1 libglib2.0-0 libatomic1 curl >/dev/null 2>&1 || step "apt had a problem"

step "editing libraries"
mkdir -p "$SFS"
[ -x "$PY" ] || python3 -m venv "$SFS/venv"
# Same list as the plugin's requirements.txt (tests/test_cloud_setup.py keeps them equal).
"$PY" -m pip install -q --disable-pip-version-check numpy opencv-python Pillow scipy librosa soundfile matplotlib \
  requests httpx num2words wordfreq pyspellchecker yt-dlp faster-whisper playwright onnxruntime "av>=11,<19" || step "pip had a problem"

# The plugin's own fonts, when this runs from a copy of the plugin (setup_check.py adds them otherwise).
FONTS="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd)/../../caption-clips/fonts"
if [ -f "$FONTS/Inter.ttf" ]; then
  mkdir -p "$HOME/.local/share/fonts/short-form-studio"
  cp "$FONTS/Inter.ttf" "$FONTS"/studio/*.ttf "$HOME/.local/share/fonts/short-form-studio/" && fc-cache -f >/dev/null 2>&1
fi

step "graphics renderer and speech-to-text model"
# The renderer draws every card and its motion, so it gets three tries, and a failure says why.
RLOG="$SFS/graphics-renderer.log"; : > "$RLOG"
renderer() {
  for n in 1 2 3; do
    "$PY" -m playwright install --with-deps chromium chromium-headless-shell >>"$RLOG" 2>&1 && return 0
    sleep $((n * 3))
  done
  step "GRAPHICS RENDERER NOT INSTALLED: $(grep -iE 'error|failed|denied|403|getaddrinfo' "$RLOG" | tail -1 | cut -c1-200)"
  step "  it downloads from cdn.playwright.dev and playwright.download.prss.microsoft.com: allow both, then run this again (full log: $RLOG)"
  return 1
}
renderer &
SLOG="$SFS/speech-model.log"; : > "$SLOG"
speech() {
  for n in 1 2 3; do
    HF_HUB_DISABLE_XET=1 "$PY" -c "from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8')" \
      >>"$SLOG" 2>&1 && return 0
    sleep $((n * 3))
  done
  step "SPEECH-TO-TEXT MODEL NOT INSTALLED: $(grep -iE 'error|failed|denied|403|getaddrinfo' "$SLOG" | tail -1 | cut -c1-240)"
  step "  it downloads from huggingface.co, cdn-lfs.hf.co, cdn-lfs-us-1.hf.co, us.aws.cdn.hf.co and cas-bridge.xethub.hf.co: allow them all, then run this again (full log: $SLOG)"
  return 1
}
speech &
# Remotion (richer graphics) and Remotion's own Claude skills, both straight from Remotion. Optional: everything else works
# without them. Free for people and companies of up to 3 (remotion.dev/license). SFS_NO_REMOTION=1 leaves them out.
MLOG="$SFS/remotion.log"; : > "$MLOG"
remotion() {
  command -v npm >/dev/null || $S env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends nodejs npm >>"$MLOG" 2>&1
  mkdir -p "$SFS/remotion" && cd "$SFS/remotion" || return 1
  npm install --ignore-scripts --no-audit --no-fund --save-exact @remotion/cli@4.0.552 remotion@4.0.552 react@19.2.0 react-dom@19.2.0 \
    >>"$MLOG" 2>&1 || step "Remotion had a problem (optional; log: $MLOG)"
  DISABLE_TELEMETRY=1 npx --yes skills@1.12.2 add remotion-dev/skills --global --yes --agent claude-code --skill '*' \
    >>"$MLOG" 2>&1 </dev/null || step "Remotion's skills had a problem (optional; log: $MLOG)"
}
wait
[ "${SFS_NO_REMOTION:-}" = 1 ] || { step "richer graphics (Remotion)"; ( remotion ); }
step "done"
exit 0
