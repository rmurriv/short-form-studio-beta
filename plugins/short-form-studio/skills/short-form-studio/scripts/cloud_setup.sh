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
  requests httpx num2words wordfreq pyspellchecker yt-dlp faster-whisper playwright "av>=11,<19" || step "pip had a problem"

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
# The model download stops part-way when a Hugging Face host is blocked; say which one.
MLOG="$SFS/speech-model.log"; : > "$MLOG"
model() {
  HF_HUB_DISABLE_XET=1 "$PY" -c "from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8')" \
    >>"$MLOG" 2>&1 && return 0
  host=$(grep -oE '[a-z0-9.-]+\.(hf\.co|huggingface\.co)' "$MLOG" | tail -1)
  step "SPEECH-TO-TEXT MODEL NOT INSTALLED${host:+ (last host tried: $host)}: $(grep -iE 'error|forbidden|denied|403|getaddrinfo|incomplete' "$MLOG" | tail -1 | cut -c1-200)"
  step "  it downloads from huggingface.co, cdn-lfs.hf.co, cdn-lfs-us-1.hf.co, us.aws.cdn.hf.co and cas-bridge.xethub.hf.co: allow the one named above, then run this again (full log: $MLOG)"
  return 1
}
model &
wait
step "done"
exit 0
