#!/usr/bin/env python3
"""init_manifest — scaffold a manifest.json + empty source files for a project.

Looks at the project's 00_SOURCE/ and 10_WORK/ to guess defaults, writes a manifest.json + an
empty cuts.json template, and (optionally) a captions.ass placeholder. Idempotent: refuses to
overwrite an existing manifest.json unless --force.

Usage:
    python3 init_manifest.py <project_dir> --pipeline listicle [--title slug] [--force]
"""
from __future__ import annotations

import argparse, json, subprocess, sys
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parent.parent
PIPELINES_DIR = SKILL_DIR / "pipelines"


def find_master(source_dir: Path) -> Path | None:
    """Find the biggest .mp4 / .mov under 00_SOURCE/, preferring CAMA/UHD-named files."""
    cands = []
    for p in source_dir.rglob("*"):
        if p.suffix.lower() not in (".mp4", ".mov", ".mxf"): continue
        score = p.stat().st_size
        name = p.name.upper()
        if "UHD" in name or "4K" in name or "CAMA" in name: score *= 10
        cands.append((score, p))
    if not cands: return None
    return sorted(cands)[-1][1]


def find_proxy(work_dir: Path) -> Path | None:
    for name in ("proxy_lav_720.mp4", "proxy.mp4", "proxy_1080.mp4"):
        p = work_dir / name
        if p.exists(): return p
    return None


def is_vertical(video: Path | None) -> bool:
    """True for a clip already filmed (or exported) upright, rotation flag included."""
    if not video:
        return False
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height:stream_side_data=rotation", "-of", "json", str(video)],
                           capture_output=True, text=True, timeout=60)
        s = json.loads(r.stdout)["streams"][0]
        w, h = int(s["width"]), int(s["height"])
    except (OSError, ValueError, KeyError, IndexError, subprocess.TimeoutExpired):
        return False
    turned = any(abs(int(d.get("rotation", 0))) % 180 == 90 for d in s.get("side_data_list", []))
    return (h / w if turned else w / h) <= 0.6


def relpath(p: Path, base: Path) -> str:
    try: return str(p.relative_to(base))
    except ValueError: return str(p)


def apply_local_brand_defaults(manifest: dict, single_cam: bool) -> None:
    """Apply the user's approved local style when creating a new project recipe."""
    checkout = SKILL_DIR.parents[3]
    defaults_path = checkout / "brand" / "defaults.json"
    if not defaults_path.is_file():
        return
    defaults = json.loads(defaults_path.read_text())
    if defaults.get("approval", {}).get("status") != "approved":
        return
    for stage, config in defaults.get("stages", {}).items():
        config = dict(config)
        if stage == "captions" and config.get("preset"):
            preset_path = Path(config["preset"])
            config["preset"] = str(preset_path if preset_path.is_absolute() else checkout / preset_path)
        manifest["stages"].setdefault(stage, {}).update(config)
    if single_cam and "reframe" in manifest["stages"]:   # the opus pipeline has no reframe stage
        manifest["stages"]["reframe"].update(defaults.get("single_camera_reframe", {}))
    prefix = defaults.get("output_prefix")
    if prefix:
        manifest["output"]["name"] = f"{prefix}_{manifest['title']}_<YYYYMMDD>_V1.mp4"
    manifest["brand_defaults"] = {
        "profile": str(checkout / defaults.get("profile", "brand/profile.json")),
        "style": str(defaults_path),
        "clip_length_seconds": defaults.get("clip_length_seconds", {}),
        "editorial": defaults.get("editorial", {}),
    }
    print(f"applied approved {defaults.get('brand', 'local')} style")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project", type=Path, help="Project root (must contain 00_SOURCE/)")
    ap.add_argument("--pipeline", default="listicle", help=f"Pipeline name from {PIPELINES_DIR.name}/")
    ap.add_argument("--title", default=None, help="Title slug (defaults to project folder name slug)")
    ap.add_argument("--force", action="store_true", help="Overwrite an existing manifest.json")
    a = ap.parse_args()

    project = a.project.resolve()
    if not project.exists() or not project.is_dir():
        sys.exit(f"ERROR: {project} is not a directory")

    manifest_path = project / "manifest.json"
    if manifest_path.exists() and not a.force:
        sys.exit(f"ERROR: manifest.json exists at {manifest_path} (use --force to overwrite)")

    pipeline_path = PIPELINES_DIR / f"{a.pipeline}.json"
    if not pipeline_path.exists():
        sys.exit(f"ERROR: no pipeline {a.pipeline} at {pipeline_path}")

    source_dir = project / "00_SOURCE"
    work_dir = project / "10_WORK"
    source_dir.mkdir(exist_ok=True)
    work_dir.mkdir(exist_ok=True)

    master = find_master(source_dir)
    proxy = find_proxy(work_dir)

    title = a.title or project.name.split("_", 1)[-1] if "_" in project.name else project.name

    # Per-pipeline manifest skeletons. Keep these minimal; user fills in specifics.
    if a.pipeline in ("listicle", "single", "branded-single", "editorial"):
        preset = "talking-head"
    elif a.pipeline == "qa":
        preset = "stage"
    else:
        preset = "talking-head"

    # LOCKED 2026-06-11 (StayInAGreatMood) — single-cam Speaker desk/talking-head defaults so a clip
    # comes out right the FIRST time. Q&A/multicam keeps the per-angle layout analyzer ON.
    SPEAKER_SPICE58 = str(SKILL_DIR.parent / "caption-clips" / "presets" / "spice_speaker58.json")
    single_cam = a.pipeline in ("listicle", "single", "branded-single", "opus", "editorial", "opus-editorial")
    if single_cam:
        reframe_cfg  = {"preset": preset, "zoom": 1.4, "eye_y": 0.30, "res": "1080"}
        if is_vertical(master):      # already 9:16: cropping in would push the head up into the cards' space
            reframe_cfg["zoom"] = 1.0
        captions_cfg = {"preset": SPEAKER_SPICE58, "no_layout": True}  # static y≈58 (tank-top/mic line); see edit/SKILL.md locked recipe
        leadfix_cfg  = {"head_trim": 0.0}   # cut starts on the word; bump ~0.08 only if a lead beat
    else:  # qa / multicam
        reframe_cfg  = {"preset": preset, "zoom": 1.6, "res": "1080"}
        captions_cfg = {"context": None}    # layout analyzer ON (per-angle height); set "context" for guest-color hint
        leadfix_cfg  = {"head_trim": 0.063605}

    manifest = {
        "title": title,
        "pipeline": a.pipeline,
        "stages": {
            "cut": {
                "source_video": relpath(master, project) if master else "00_SOURCE/<MASTER>.mp4",
                "source_audio": relpath(proxy, project) if proxy else (relpath(master, project) if master else "00_SOURCE/<MASTER>.mp4"),
                "spec":         "10_WORK/cuts.json",
            },
            "reframe": reframe_cfg,
            "grade": {"filter": "eq=contrast=1.06:saturation=1.08:gamma=0.98,colorbalance=rm=0.015:gm=-0.022:bm=-0.035"},
            "zoom": {"enabled": True},  # gentle camera moves; scripts/zoom_plan.py adds the key phrases
            "captions": captions_cfg,  # spice via spice_caption (re-transcribes cut audio); IGNORES any .ass — caption Y comes from the preset
            "mix": {
                "music":      "",  # empty = no music bed (mix stays silent-safe). Add a track path to enable music.
                "voice_lufs": -16, "music_lufs": -30,
                "fade_in":     1.0, "fade_out": 1.5,  # loudness is measured and adjusted; no fixed limiter
            },
            "leadfix": leadfix_cfg,
        },
        "output": {"name": f"{title}_{__import__('datetime').date.today():%Y%m%d}_V1.mp4", "dir": "20_DELIVER"},
    }
    if single_cam:       # pauses inside a segment are shortened by the sound; 0.3 for natural pacing, 0 = leave them
        manifest["stages"]["cut"].update(max_pause=0.15, words="10_WORK/source_words.json")
    if a.pipeline == "opus":
        # Short-Form Studio v2 cloud route: OpusClip already cut + reframed the clip (scripts/fetch_clip.py
        # put it in 00_SOURCE/ with clip.json). No cut list, no reframe; captions burn last.
        st = manifest["stages"]
        manifest["stages"] = {
            "ingest": {"clip": "00_SOURCE/clip.mp4", "clip_meta": "00_SOURCE/clip.json"},
            "grade": st["grade"], "zoom": st["zoom"], "broll": {"clips": []}, "mograph": {"html": ""},
            "captions": st["captions"], "mix": st["mix"], "sfx": {"cues": []}, "leadfix": st["leadfix"],
        }
    if a.pipeline == "opus-editorial":
        # Editorial Light on the cloud route: the page draws captions, so there is no captions stage.
        st = manifest["stages"]
        manifest["stages"] = {
            "ingest": {"clip": "00_SOURCE/clip.mp4", "clip_meta": "00_SOURCE/clip.json"},
            "grade": st["grade"], "broll": {"clips": []}, "editorial": {"html": ""},
            "mix": st["mix"], "sfx": {"cues": []}, "leadfix": st["leadfix"],
        }
    elif a.pipeline == "editorial":
        # Editorial Light, local route: no captions stage (the page draws them); empty html = clean short.
        manifest["stages"].pop("captions", None)
        manifest["stages"].pop("brand", None)
        manifest["stages"].pop("zoom", None)          # the page moves the speaker itself
        manifest["stages"]["editorial"] = {"html": ""}
        manifest["stages"]["sfx"] = {"cues": []}
    apply_local_brand_defaults(manifest, single_cam)
    if a.pipeline in ("editorial", "opus-editorial"):
        manifest["stages"].pop("captions", None)
    manifest_path.write_text(json.dumps(manifest, indent=2))
    print(f"wrote {manifest_path}")

    cuts_path = work_dir / "cuts.json"
    if a.pipeline not in ("opus", "opus-editorial") and not cuts_path.exists():
        cuts_path.write_text(json.dumps({"segments": [
            {"in": 0.0, "out": 0.0, "text": "fill me in", "label": "hook"}
        ]}, indent=2))
        print(f"wrote {cuts_path} (empty template — fill segments)")

    # NOTE: no captions.ass is scaffolded anymore. Captions are GENERATED from the cut clip's own
    # audio at render time by the captions stage (spice_caption.py -> generate_spice --burn: the locked
    # two-layer gblur spice shadow + per-word color). The old hand-styled placeholder .ass was the
    # source of the wrong, shadow-less captions in /edit — removed so it can't be burned by mistake.

    print()
    print("Next steps:")
    print(f"  1. Edit {cuts_path.name} — fill segments[] with hand-picked in/out times")
    print(f"  2. Captions: make 10_WORK/words_cut.json, the preset and the director file first (SKILL.md, Part 1 step 3.6), "
          f"then set them in stages.captions")
    print(f"  3. Set music path + output.name in manifest.json")
    _eng = Path(__file__).resolve().parents[1] / "engine.py"
    print(f"  4. Render:  python3 {_eng} {project}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
