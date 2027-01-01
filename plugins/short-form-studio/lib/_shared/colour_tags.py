"""Keep a video's colour label when its frames pass through OpenCV or raw RGB (Short-Form Studio).

OpenCV always turns video into RGB with the BT.601 numbers, whatever the file says, and ffmpeg turns raw RGB back with
the same numbers, so the picture itself comes back unchanged. Only the label (BT.709 and so on) is lost, and then each
app guesses the colours. So: write with those same numbers, then put the original label back on. Never "correct" the
numbers on one side only: that really does shift the colours.
"""
import json, subprocess

_KNOWN = {"bt709", "smpte170m", "bt470bg", "bt470m", "smpte240m", "gamma22", "gamma28", "iec61966-2-1",
          "bt2020nc", "bt2020", "bt2020-10", "bt2020-12"}
READ = "scale=in_color_matrix=bt601:in_range=tv:out_range=pc"          # for ffmpeg → RGB; OpenCV already does this


def tags(path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=color_space,color_transfer,color_primaries", "-of", "json", str(path)],
                       capture_output=True, text=True).stdout
    s = (json.loads(r or "{}").get("streams") or [{}])[0]
    return {k: s[k] for k in ("color_space", "color_transfer", "color_primaries") if s.get(k) in _KNOWN}


def write_args(path) -> list:
    """Output options for frames of `path` going back from raw RGB to video: same picture, same label."""
    t = tags(path)
    names = {"color_space": ("colorspace", "-colorspace"), "color_transfer": ("color_trc", "-color_trc"),
             "color_primaries": ("color_primaries", "-color_primaries")}
    label = "".join(f":{names[k][0]}={v}" for k, v in t.items())
    out = ["-vf", f"scale=out_color_matrix=bt601:out_range=tv,format=yuv420p,setparams=range=tv{label}", "-color_range", "tv"]
    for k, v in t.items():
        out += [names[k][1], v]
    return out
