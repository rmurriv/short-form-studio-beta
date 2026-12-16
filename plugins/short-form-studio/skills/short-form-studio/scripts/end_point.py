#!/usr/bin/env python3
"""Short-Form Studio v2 — end a cloud-route short exactly after its last kept word.

  end_point.py <clip project> --last-word "spend."

Uses the short's OWN word timings (10_WORK/words_cut.json from transcribe_local.py on the ingest output — accurate
to the clip, unlike OpusClip's) to find the last kept word, then picks the quietest moment between that word's end
and the next word's start (the next speaker often comes in within 0.1–0.3 s, and the other mic keeps the "gap"
too loud for a silence detector). It then:
  - sets manifest stages.ingest.keep_to to that time (the ingest stage cuts the clip there), and
  - removes every later word from words_cut.json (so no stray "Right." caption).
Re-run spice_format.py / director_template.py afterwards, then engine.py (ingest onward rebuilds).
"""
import argparse, json, re, subprocess, sys
from pathlib import Path

TAIL_OK = 0.25   # seconds of audio allowed after the last word before we look for a cut point

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib" / "_shared"))
import snap_silence  # noqa: E402

norm = lambda w: re.sub(r"[^a-z0-9$%]", "", w.lower())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    ap.add_argument("--last-word", required=True, help="the last word to keep, as spoken (punctuation ignored)")
    a = ap.parse_args()
    proj = a.project.resolve()
    wpath = proj / "10_WORK" / "words_cut.json"
    data = json.loads(wpath.read_text())
    words = data["words"]
    target = norm(a.last_word)
    hits = [i for i, w in enumerate(words) if norm(w["word"]) == target]
    if not hits:
        sys.exit(f"'{a.last_word}' isn't in this short's transcript. Check the spelling against words_cut.json.")
    i = hits[-1]
    clip = proj / "00_SOURCE" / "clip.mp4"
    w_end = float(words[i]["end"])
    nxt = float(words[i + 1]["start"]) if i + 1 < len(words) else None
    if nxt is None:
        # Whisper often skips a word the clip only half contains (guided run: a clipped "The" after "marketing."),
        # so the last transcribed word is not proof the clip ends cleanly: look at the audio left after it.
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                    str(clip)], capture_output=True, text=True, check=True).stdout.strip())
        if dur - w_end < TAIL_OK:
            print(json.dumps({"keep_to": None, "note": "that is already the last word; the clip ends cleanly"}))
            return                                  # not an error: nothing to trim
        # Cut in the FIRST pause after the word: the quietest point up to the clip end can sit after a whole
        # unheard word (Nov 17: the host's "Wait." stayed in because the clip's last frames were quieter).
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from tighten import audio_db, silences
        first = next(((s, e) for s, e in silences(audio_db(clip, dur)) if e > w_end + 0.02), None)
        nxt = min(dur, first[1]) if first else dur
        lo = max(w_end, first[0]) if first else w_end
    else:
        lo = w_end
    hi = max(lo + 0.03, nxt)
    q = snap_silence.quietest(str(clip), lo, hi)
    keep_to = round(q if q is not None else (lo + hi) / 2, 3)
    mpath = proj / "manifest.json"
    m = json.loads(mpath.read_text())
    m["stages"]["ingest"]["keep_to"] = keep_to
    m["stages"]["ingest"].pop("end_after", None)
    mpath.write_text(json.dumps(m, indent=2))
    dropped = [w["word"] for w in words[i + 1:]]
    data["words"] = words[:i + 1]
    wpath.write_text(json.dumps(data, indent=2))
    print(json.dumps({"last_word": words[i]["word"], "word_end": w_end, "next_word_start": nxt,
                      "keep_to": keep_to, "dropped_words": dropped}))


if __name__ == "__main__":
    main()
