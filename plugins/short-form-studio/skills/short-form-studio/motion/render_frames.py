#!/usr/bin/env python3
"""Short-Form Studio — render the motion graphics page.

  Preview stills over the real footage (check before a full render):
    render_frames.py preview --html anim.html --video short.mp4 --out previews/ --times 0.5 3.0 7.4

  Full transparent frame sequence at the video's own frame rate and length:
    render_frames.py frames --html anim.html --video short.mp4 --out seq/

  DRAFT for approval (half size, every other frame, composited automatically — fast):
    render_frames.py draft --html anim.html --video short.mp4 --out draft/      -> draft/MOGRAPH_draft.mp4

  FINAL (full frames + composited MP4 + transparent ProRes MOV, in one go):
    render_frames.py final --html anim.html --video short.mp4 --out 20_DELIVER/v1/ --name <name>

  Then encode (see SKILL.md, Part 2 Step 6):
    graphics-only layer:  ffmpeg -framerate <fps> -i seq/f_%05d.png -c:v prores_ks -profile:v 4 \
                          -pix_fmt yuva444p10le -vendor apl0 MOGRAPH_alpha.mov
    composite:            ffmpeg -i short.mp4 -framerate <fps> -i seq/f_%05d.png -filter_complex \
                          "[0:v][1:v]overlay=0:0:eof_action=pass:format=auto,format=yuv420p[v]" \
                          -map "[v]" -map 0:a -c:v libx264 -preset veryfast -crf 16 -c:a copy \
                          -movflags +faststart MOGRAPH.mp4

The page must be 1080x1920 and expose window.setTime(seconds). If the video is 4K (2160x3840),
frames are rendered at 2x device scale so the graphics stay sharp.
"""
import argparse, json, subprocess, sys, tempfile
from fractions import Fraction
from pathlib import Path


def probe(video):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,r_frame_rate:format=duration", "-of", "json", str(video)],
                         capture_output=True, text=True, check=True).stdout
    d = json.loads(out); s = d["streams"][0]
    return int(s["width"]), int(s["height"]), Fraction(s["r_frame_rate"]), float(d["format"]["duration"])


def frame_count(video, fps, dur):
    """How many frames the video really has. Working it out from its length can come out one short (316.99999), and
    then the last card is missing from the final frame."""
    n = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
                        "stream=nb_read_packets", "-of", "csv=p=0", str(video)], capture_output=True, text=True).stdout.split()
    n = n[0].strip(",") if n else ""
    return int(n) if n.isdigit() and int(n) else round(dur * float(fps))


def _venc():
    """Apple hardware encoder when available (fast), else x264."""
    try:
        enc = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
    except Exception:
        enc = ""
    if "h264_videotoolbox" in enc:
        return ["-c:v", "h264_videotoolbox", "-b:v", "16M", "-tag:v", "avc1"]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "16"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["preview", "frames", "draft", "final"])
    ap.add_argument("--name", default="MOGRAPH", help="final: base name for <name>_MOGRAPH.mp4 / _alpha.mov")
    ap.add_argument("--html", required=True)
    ap.add_argument("--video", required=True, help="the delivered short the graphics go on")
    ap.add_argument("--out", required=True)
    ap.add_argument("--times", nargs="*", type=float, default=[])
    a = ap.parse_args()

    from playwright.sync_api import sync_playwright
    W, H, fps, dur = probe(a.video)
    scale = W / 1080
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    html = Path(a.html).resolve()

    with sync_playwright() as p:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
        import browser                      # SFS_CHROME: use an installed Chrome instead of Playwright's
        b = browser.launch(p, args=["--allow-file-access-from-files"])
        pg = b.new_page(viewport={"width": 1080, "height": 1920}, device_scale_factor=scale)
        pg.goto(html.as_uri()); pg.wait_for_timeout(400)
        if a.mode == "preview":
            for t in a.times:
                bg = Path(tempfile.gettempdir()) / f"sfs_bg_{t:.3f}.png"
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", str(a.video),
                                "-frames:v", "1", "-vf", "scale=1080:1920", str(bg)], check=True)
                pg.evaluate("(src)=>{const i=document.getElementById('bg'); if(i){i.src=src; i.style.display='block';}}",
                            bg.as_uri())
                pg.wait_for_timeout(150)
                pg.evaluate(f"setTime({t})")
                pg.screenshot(path=str(out / f"preview_{t:06.3f}.png"))
            print(f"previews -> {out}")
        else:
            draft = a.mode == "draft"
            step = 2 if draft else 1
            if draft:
                pg.set_viewport_size({"width": 1080, "height": 1920})
                pg.close(); pg = b.new_page(viewport={"width": 1080, "height": 1920}, device_scale_factor=0.5)
                pg.goto(html.as_uri()); pg.wait_for_timeout(400)
            if a.mode == "draft":
                seq = out / "seq_draft"
            elif a.mode == "final":
                seq = html.parent / "seq_final"   # keep frames in the work folder, not the delivery folder
            else:
                seq = out
            seq.mkdir(parents=True, exist_ok=True)
            n = frame_count(a.video, fps, dur)
            k = 0
            for i in range(0, n, step):
                pg.evaluate(f"setTime({float(i / fps)})")
                pg.screenshot(path=str(seq / f"f_{k:05d}.png"), omit_background=True); k += 1
            print(json.dumps({"frames": k, "fps": f"{fps.numerator}/{fps.denominator}",
                              "size": f"{W}x{H}", "out": str(seq), "mode": a.mode}))
            b.close()
            rate = fps / step
            rate_s = f"{rate.numerator}/{rate.denominator}"
            vt = _venc()
            if draft:
                dst = out / "MOGRAPH_draft.mp4"
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(a.video), "-framerate", rate_s,
                                "-i", str(seq / "f_%05d.png"), "-filter_complex",
                                f"[0:v]fps={rate_s},scale=540:960[b];[b][1:v]overlay=0:0:eof_action=pass:format=auto,format=yuv420p[v]",
                                "-map", "[v]", "-map", "0:a", *vt, "-c:a", "aac", "-b:a", "128k",
                                "-movflags", "+faststart", str(dst)], check=True)
                print(json.dumps({"draft": str(dst)}))
            elif a.mode == "final":
                mp4 = out / f"{a.name}_MOGRAPH.mp4"; mov = out / f"{a.name}_MOGRAPH_alpha.mov"
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(a.video), "-framerate", rate_s,
                                "-i", str(seq / "f_%05d.png"), "-filter_complex",
                                "[0:v][1:v]overlay=0:0:eof_action=pass:format=auto,format=yuv420p[v]",
                                "-map", "[v]", "-map", "0:a", *vt, "-c:a", "copy",
                                "-movflags", "+faststart", str(mp4)], check=True)
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", rate_s, "-i", str(seq / "f_%05d.png"),
                                "-c:v", "prores_ks", "-profile:v", "4", "-pix_fmt", "yuva444p10le",
                                "-vendor", "apl0", str(mov)], check=True)
                print(json.dumps({"mp4": str(mp4), "mov": str(mov)}))
            return 0
        b.close()


if __name__ == "__main__":
    sys.exit(main())
