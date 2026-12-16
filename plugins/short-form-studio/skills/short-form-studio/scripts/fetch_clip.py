#!/usr/bin/env python3
"""Short-Form Studio v2 — download one OpusClip export into a clip project, verified.

  fetch_clip.py <export_url> --project <clip project> --src-in 620.7 --src-out 663.3
                [--opus-project P311… --opus-clip 89310bb031] [--name clip.mp4]

Downloads to <project>/00_SOURCE/<name> with resume + retries (OpusClip's CDN can drop mid-file), then checks it is
a 1080x1920 video with an audio stream. Writes <project>/00_SOURCE/clip.json:
  {"file", "src_in", "src_out", "duration", "fps", "width", "height", "opus_project", "opus_clip"}
src_in/src_out are the SOURCE-video seconds the clip was cut from (what was sent to OpusClip as rangeStart/rangeEnd);
the engine's ingest stage uses them so word timings can be remapped from the source transcript.
Re-running with a verified file already in place skips the download.
"""
import argparse, http.client, json, shutil, ssl, subprocess, sys, time, urllib.error, urllib.request
from pathlib import Path

WANT = (1080, 1920)


def probe(p: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "stream=codec_type,width,height,r_frame_rate:format=duration", "-of", "json", str(p)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise ValueError("The downloaded file isn't a readable video.")
    d = json.loads(r.stdout)
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), None)
    a = next((s for s in d.get("streams", []) if s.get("codec_type") == "audio"), None)
    if not v:
        raise ValueError("The downloaded file has no picture.")
    if not a:
        raise ValueError("The downloaded file has no sound.")
    num, den = (v.get("r_frame_rate") or "30/1").split("/")
    return {"width": int(v["width"]), "height": int(v["height"]), "fps": round(int(num) / int(den or 1), 3),
            "duration": round(float(d["format"]["duration"]), 3)}


SILENT_LUFS = -60   # a talking clip is around -14..-24 LUFS; -70 is digital silence


def loudness(p: Path):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(p), "-map", "0:a:0", "-af", "ebur128",
                        "-f", "null", "-"], capture_output=True, text=True)
    import re
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    return float(m[-1]) if m else None


def verify(p: Path) -> dict:
    info = probe(p)
    if (info["width"], info["height"]) != WANT:
        raise ValueError(f"OpusClip sent a {info['width']}x{info['height']} video; Short-Form Studio needs "
                         f"{WANT[0]}x{WANT[1]} (vertical 9:16). Re-export it as portrait.")
    lu = loudness(p)
    if lu is None or lu < SILENT_LUFS:
        # Pilot, Nov 17: cuts from a 1-day-old UPLOADED source came back with a silent audio track (-70 LUFS) while
        # the picture was fine; Whisper then invented "Thank you." for the whole clip.
        raise ValueError("OpusClip sent this clip with no sound (the audio track is silent). The video can't be "
                         "captioned. If the long video was uploaded, upload it again and re-cut; otherwise export again.")
    info["lufs"] = lu
    return info


def _ssl_context():
    """python.org's Mac Python ships without trusted root certificates until 'Install Certificates.command' is run
    (guided run Nov 16: every OpusClip download failed with CERTIFICATE_VERIFY_FAILED). Use certifi's bundle
    when it's installed (it is in the Short-Form Studio venv); otherwise the system default."""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def _curl(url: str, part: Path) -> bool:
    """Fallback: the operating system's own curl (trusts the system certificates), resuming the partial file."""
    if not shutil.which("curl"):
        return False
    r = subprocess.run(["curl", "-fsSL", "--retry", "5", "--retry-all-errors", "-C", "-", "-o", str(part), url])
    return r.returncode == 0


def download(url: str, dest: Path, tries: int = 6) -> None:
    """Resumable download: keeps the partial file and asks for the rest (HTTP Range) on every retry."""
    part = dest.with_suffix(dest.suffix + ".part")
    ctx = _ssl_context()
    for attempt in range(1, tries + 1):
        have = part.stat().st_size if part.exists() else 0
        req = urllib.request.Request(url, headers={"Range": f"bytes={have}-"} if have else {})
        try:
            with urllib.request.urlopen(req, timeout=60, context=ctx) as r:
                if have and r.status != 206:      # server ignored Range: start over
                    have = 0
                expected = int(r.headers.get("Content-Length") or -1)
                got = 0
                with part.open("ab" if have else "wb") as f:
                    while True:
                        try:
                            chunk = r.read(1 << 20)
                        except http.client.IncompleteRead as e:   # connection dropped mid-file
                            f.write(e.partial); got += len(e.partial)
                            break
                        if not chunk:
                            break
                        f.write(chunk); got += len(chunk)
            # A dropped connection can end the read quietly: only accept the file if every byte arrived.
            if expected >= 0 and got < expected:
                raise OSError(f"connection dropped after {have + got} bytes")
            part.replace(dest)
            return
        except urllib.error.HTTPError as e:
            if e.code == 416 and have:             # already complete
                part.replace(dest)
                return
            err = e
        except (urllib.error.URLError, OSError, TimeoutError) as e:
            err = e
            if isinstance(getattr(e, "reason", None), ssl.SSLError) or isinstance(e, ssl.SSLError):
                # a certificate problem won't fix itself by retrying: hand over to the system's curl
                if _curl(url, part):
                    part.replace(dest)
                    return
                break
        if attempt < tries:
            time.sleep(min(2 ** attempt, 20))
    raise ValueError(f"The download kept failing ({err}). Check the internet connection and try again; "
                     f"OpusClip download links also expire after about a day — export the clip again if so.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("url")
    ap.add_argument("--project", required=True, type=Path)
    ap.add_argument("--src-in", required=True, type=float)
    ap.add_argument("--src-out", required=True, type=float)
    ap.add_argument("--opus-project", default="")
    ap.add_argument("--opus-clip", default="")
    ap.add_argument("--name", default="clip.mp4")
    a = ap.parse_args()
    src_dir = a.project.resolve() / "00_SOURCE"
    src_dir.mkdir(parents=True, exist_ok=True)
    dest = src_dir / a.name
    try:
        skipped = False
        if dest.exists():
            try:
                info = verify(dest); skipped = True
            except ValueError:
                dest.unlink()
        if not skipped:
            download(a.url, dest)
            info = verify(dest)
    except ValueError as e:
        sys.exit(str(e))
    meta = {"file": str(dest), "src_in": a.src_in, "src_out": a.src_out, **info,
            "opus_project": a.opus_project, "opus_clip": a.opus_clip}
    (src_dir / "clip.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps({**meta, "downloaded": not skipped}))


if __name__ == "__main__":
    main()
