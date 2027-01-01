#!/usr/bin/env python3
"""Short-Form Studio — download one Google Drive file shared as "Anyone with the link", with no account or extra tools.

  drive_file.py <link or file id> --out <folder>

Prints JSON: {"file": ..., "bytes": ...}, or {"error": ..., "tell_the_user": ...} with exit code
  3  Google's download limit for this file is reached (it can last up to a day): ask for the video itself, don't wait
  4  the link is not shared with "Anyone with the link", or it is not a file
  5  the download stopped or the site could not be reached
"""
import argparse, json, re, ssl, sys, urllib.error, urllib.request
from pathlib import Path

URL = "https://drive.usercontent.google.com/download?id={}&export=download&confirm=t"
ATTACH = "Please attach the video to your message instead: it is quicker than waiting for Google."


def file_id(link):
    m = re.search(r"/file/d/([\w-]+)", link) or re.search(r"[?&]id=([\w-]+)", link) or re.fullmatch(r"([\w-]{20,})", link.strip())
    return m.group(1) if m else None


def refusal(page):
    """(exit code, what to tell the user) for the web page Google sends in place of the file."""
    if re.search(r"quota exceeded|too many users have viewed or downloaded", page, re.I):
        return 3, "Google has paused downloads of this video because it was opened too often. " + ATTACH
    return 4, 'The link doesn\'t open for everyone. In Google Drive tap Share, then set it to "Anyone with the link". Or attach the video.'


def name_of(header, fid):
    m = re.search(r"filename\*=UTF-8''([^;]+)", header or "") or re.search(r'filename="([^"]+)"', header or "")
    name = urllib.request.unquote(m.group(1)) if m else f"{fid}.mp4"
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", name).lstrip(".") or f"{fid}.mp4"


def open_url(req, timeout):
    """Python from python.org on a Mac comes without certificates: add the usual ones, next to any the computer has."""
    ctx = ssl.create_default_context()
    if not ctx.cert_store_stats()["x509_ca"]:
        try:
            import certifi
            ctx.load_verify_locations(certifi.where())
        except ImportError:
            if Path("/etc/ssl/cert.pem").exists():
                ctx.load_verify_locations("/etc/ssl/cert.pem")
    return urllib.request.urlopen(req, timeout=timeout, context=ctx)


def fetch(fid, out, opener=open_url):
    """(exit code, result)"""
    part = None
    try:
        with opener(urllib.request.Request(URL.format(fid), headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
            if "text/html" in (r.headers.get("Content-Type") or ""):
                code, say = refusal(r.read(200_000).decode("utf-8", "replace"))
                return code, {"error": "no file came back", "tell_the_user": say}
            out.mkdir(parents=True, exist_ok=True)
            f = out / name_of(r.headers.get("Content-Disposition"), fid)
            part, size, n = f.with_name(f.name + ".part"), int(r.headers.get("Content-Length") or 0), 0
            with part.open("wb") as w:
                while chunk := r.read(1 << 20):
                    w.write(chunk); n += len(chunk)
        if size and n != size:
            raise OSError(f"{n} of {size} bytes arrived")
        part.replace(f)
        return 0, {"file": str(f), "bytes": n}
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 404):
            code, say = refusal(e.read(200_000).decode("utf-8", "replace"))
            return code, {"error": f"Google answered {e.code}", "tell_the_user": say}
        err = e
    except OSError as e:
        err = e
    if part:
        part.unlink(missing_ok=True)
    return 5, {"error": str(err), "tell_the_user": "The download from Google Drive didn't finish. " + ATTACH}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("link"); ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    fid = None if "/folders/" in a.link else file_id(a.link)
    code, r = fetch(fid, a.out) if fid else (4, {"error": "not a link to one file", "tell_the_user": "Please send the link to the video itself, not to a folder."})
    print(json.dumps(r, indent=1))
    return code


if __name__ == "__main__":
    sys.exit(main())
