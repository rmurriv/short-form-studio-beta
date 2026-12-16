"""Which Chromium draws the storyboard and the motion graphics.

Playwright's own copy, as always on Mac and Windows. SFS_CHROME=<path> forces another one. On Linux only, when
Playwright's copy isn't there, an installed Chrome / Chromium is used (Claude cloud machines come with one).
"""
import os, platform, shutil
from pathlib import Path

NAMES = ("google-chrome", "google-chrome-stable", "chrome", "chromium", "chromium-browser", "chrome-headless-shell")


def installed():
    """An installed Chrome on Linux, or None. Ubuntu's `chromium-browser` is only a pointer to a snap: skipped."""
    for n in NAMES:
        p = shutil.which(n)
        if p and not Path(os.path.realpath(p)).name == "snap" and not _is_snap_stub(p):
            return p
    return None


def _is_snap_stub(p):
    try:
        with open(p, "rb") as f:
            head = f.read(2048)
        return head[:2] == b"#!" and b"/snap/bin" in head
    except OSError:
        return True


def launch(pw, **kw):
    exe = os.environ.get("SFS_CHROME")
    if exe:
        return pw.chromium.launch(executable_path=exe, **kw)
    try:
        return pw.chromium.launch(**kw)
    except Exception:
        exe = installed() if platform.system() == "Linux" else None
        if not exe:
            raise
        return pw.chromium.launch(executable_path=exe, **kw)
