# Cloud route (v2): OpusClip + Claude (+ Higgsfield later)

Use this route when the user chose it in Step 0b. The settings questions, Part 1's clip-selection rules and the
finishing quality bar are **the same as the local route**. What changes is who does the heavy video work:

| Job | Local route | Cloud route |
|---|---|---|
| Get the long video | download / copy it | YouTube: nothing, OpusClip reads the link. Drive / this computer: upload it to OpusClip |
| Transcript of the long video | Whisper on this computer | OpusClip (per-word timing, speakers) |
| Pick the moments | Claude, Part 1 rules | **Claude, Part 1 rules** (unchanged) |
| Cut + 9:16 face tracking | engine `cut` + `reframe` | OpusClip, exact range per pick |
| Colour, captions, sound, final trim, pause tightening | engine | engine (`opus` pipeline, `tighten.py`) |

All OpusClip calls are MCP tools (`opusclip_*`). Python scripts never call the network, except
`fetch_clip.py`, which downloads an export link OpusClip gave you.

## Costs: say them before spending

- OpusClip charges about **1 minute of credit per minute of video read** for the full read (skipped when the
  account already has a project of the same video), and **at least 10 minutes for every cut** (measured Nov 17:
  three cuts of 14–40 s took exactly 30). 5 shorts = about 50 minutes on top of the read. Say this before cutting.
- Checked Nov 17: reading an uploaded 61-minute video cost the normal ~61 minutes (an extra drop that day was a
  project the owner ran in OpusClip itself). Still read `opusclip_get_usage` after big jobs and report the change.
- Before the full read, call `opusclip_get_usage` and say it plainly: "Reading your 57-minute video uses about
  57 of your 3,463 OpusClip minutes. Each short then uses at least 10 more. OK?" Wait for a yes.
- Never submit anything else to OpusClip without saying what it costs.

## C1. The long video → transcript

1. Get the video.
   - **YouTube** (`youtube.com/watch?v=…`, `youtu.be/…`): drop tracking extras (`?si=…`) and use the link as `videoUrl`.
   - **Google Drive:** OpusClip does NOT accept Drive links here ("Unsupported video link"; its Drive import is only
     on its website). Download it first with `gdrive_pull.sh <client> <link> <slug>`, then upload it as below.
     Say the wait plainly first: a 1-hour camera original (6 GB) took 79 min to download and 30 min to upload
     (Nov 16). For big files offer: a smaller H.264 MP4 export, an unlisted YouTube upload, or the local route.
   - **A file on this computer:** upload it.
   - **Upload (free; only the read costs credit):** `opusclip_create_upload_link` with `extension` (mp4/mov/mkv),
     `fileName` and `sizeMb`. Start a resumable session:
     `curl -s -i -X POST "<upload_url>" -H "x-goog-resumable: start" -H "Content-Length: 0"`, take the `Location:`
     header, then `curl -s -o /dev/null -w "%{http_code}" -X PUT -T "<file>" "<location>"` in the background
     (expect 200). Then submit (step 3) with `videoUrl: "<upload_id>"`. Uploads can't be reused by YouTube id, so
     keep the OpusClip project id in `_project.md`.
     **Cut all of an upload's shorts in the same session.** Pilot (Nov 17): cuts made from a 1-day-old upload came
     back with a silent sound track (OpusClip's own preview too), although the same upload cut 11 minutes after
     uploading had normal sound. `fetch_clip.py` now refuses silent clips; if it does, upload the video again.
2. **Reuse first:** `opusclip_list_projects`. If a COMPLETE project has the same `source_video_id` (YouTube id),
   use it: no wait, no credit.
3. Otherwise, confirm the cost (above), then `opusclip_submit_project` with `videoUrl`, `enableCaption: false`,
   `aspectRatio: "portrait"`, and `title: "<client> <project> source"`. Tell the user: "OpusClip is reading the
   video. This usually takes 10–15 minutes." Check `opusclip_list_clips` every few minutes (use a background
   `sleep`, never a tight loop) until `stage` is `COMPLETE`.
4. `opusclip_get_transcript` for that project. The result is large (about 1.8 MB for an hour). It usually comes
   back saved to a file: use that file. If it arrives inline, write it to a file first. Never paste it into the
   chat.
5. Convert it, and make the reading copy you pick from:
   `python3 "$SFS/scripts/opus_words.py" <transcript.json> --out <project>/10_WORK/source_words.json --text <project>/10_WORK/transcript.txt`
6. Save the OpusClip project id in `<project>/_project.md`.
7. **A file (not a YouTube link): `footage_check.py scan` it before uploading** (SKILL.md §1). Upload the sound-fixed copy
   when the sound cancels, and only one of two duplicates: every upload is read with paid minutes.

## C2. Pick the moments (Part 1 §2, unchanged)

Read `transcript.txt` (timestamped, one line per paragraph, with speakers) with the clip-selection playbooks,
and propose candidates exactly as on the local route: opening line, ending line, length, one line on why.
After the user picks, anchor each pick to words in `source_words.json`:
- `first` = the first word's `start`; `last_start` = the last kept word's `start`; `last_end` = its `end`.
- **OpusClip's timings bunch up at sentence ends** (spike T1 lost "months" this way), so pad:
  `rangeStart = max(0, first − 0.15)` and `rangeEnd = last_end + 0.5`. The engine trims the extra off at the
  first real pause after the last word.
- Two speakers: note who is speaking in each pick. A pick that is mostly back-and-forth is fine (OpusClip
  tracks the active speaker), but say so when you describe it.

## C2b. Storyboard: approve the whole plan before anything is cut

No pick goes to OpusClip and nothing is generated on Higgsfield until the client approves the storyboard.
1. Split each pick into beats (one idea each, numbered from 1 within each short). Mark the beats that get
   B-roll, motion graphics or a sound effect, following the profile (B-roll per short, graphics route,
   frequency, SFX), with a few words on what each one shows.
   **Past choices first:** tag each short with its situation (`taste.py --help` lists the tags: where in the short,
   guest-led / emotional / numbers-heavy, off-camera speaker, vlog or podcast footage) and run
   `taste.py suggest "<client>" --tags <the short's tags>`. Plan "default" rules that way without asking; plan
   "ask" and "mixed" rules as the recommended choice. Put each suggestion's `line` in the short's `"taste"` list
   so the storyboard shows why (e.g. "Last time — B-roll (at the opening): No B-roll over the opening line").
   **On-screen words** (`references/onscreen_copy.md`): read it before writing any card text. Decide for each short whether
   it needs a written headline: only when the spoken opening is weak or a stranger would miss the context. If so, write 10
   and put the best 3 on the short as `"headline"` (different angles, recommended first, each with the clip's words that
   prove it). When the client has a saved `copy.cta`, set `"cta": true`. `storyboard.py` refuses a headline the
   video doesn't back up and a call to action the client hasn't saved.
   **Graphics:** read "Techniques worth borrowing" in `references/preset_explainer.md` first. If a short mostly explains an
   idea, offer the Explainer style for it here, in one line with the reason.
2. **B-roll library first (free):** for each B-roll beat,
   `broll_library.py search "<client>" "<what the beat shows>" --video <episode folder name>`. It only looks in this
   client's own library (they reuse only what they paid for) and never offers a clip used in this video or the
   client's last 3 videos, or one they rejected. `Read` the candidates' stills: use one only if it truly fits the
   moment. A good match goes on the beat as `"broll_library": "<id>"` and is left out of the Higgsfield plan.
   Tell the client which beats come from their library.
3. Price the Higgsfield part (SKILL.md "Higgsfield credits"): `hf_estimate.py hf_plan.json --json > hf_report.json`.
   Graphics made on this computer and the local route cost no Higgsfield credits.
4. Write `10_WORK/storyboard.json` (`storyboard.py --help`), with each short's `src_in` (source seconds), and `"higgsfield"` = the report and `"opusclip"` =
   the read minutes (0 if the project was reused) and the balance. Then
   `storyboard_frames.py 10_WORK/storyboard.json --source "<YouTube link or the video file>"` (one face-cropped
   vertical screenshot per short; for YouTube it reads single frames, about 4 s per short, never the whole video),
   then `storyboard.py 10_WORK/storyboard.json --out 10_WORK/storyboard` and `open` the PNG.
5. If any short has headline options, ask which one to use (A, B, C or none) and save it as `"pick"`.
   Ask: "Here's the plan for all the shorts. Happy with it, or anything to change?" Changes come back as
   "short 3, beat 2: …": edit the JSON, re-price, re-render, show it again. **Record every change the client makes**
   (here, on the test short and at the review): `taste.py record "<client>" --element <broll|graphics|captions|
   pacing|sfx|ending|framing|picks|label|other> --verdict <keep|add|like|remove|dislike|change> --tags <the
   short's situation> --note "<their own words>" --rule "<one-line rule>" --video "<episode>" --short <n>`. When it
   repeats a choice already in `taste.py rules "<client>"`, pass that rule's `--topic` so it counts as a repeat. Same moments: training log
   (SKILL.md; `--stage storyboard` here, `final` on the test short and at the review). If the page shows a total in red,
   it's more than the balance: offer `hf_estimate.py`'s options before asking for approval.

## C3. OpusClip cuts each pick

**Test short first.** On a client's first video (no profile yet, or "Start fresh"), cut and finish ONE short
first: the one the storyboard marks as the best. Show its OpusClip + Higgsfield cost, wait for a yes, build it
fully (C3–C4 and any B-roll, graphics, SFX), and revise until the client is happy with the style. Then:
1. Save the profile with every answer used: `profile.py save "<client>" --json <answers>` (C5).
2. Show the cost for the remaining shorts (OpusClip minutes + a fresh Higgsfield quote) and wait for a yes.
3. Build the rest with exactly the approved settings: the same caption preset, grade, pacing and caption-emphasis
   style. Don't ask the settings again.
With a saved profile and "Same as last time", skip the test short: after the storyboard, show the cost of all
shorts at once and build them.


For each pick (projects can run in parallel, up to 10 at once):
1. `opusclip_submit_project` with `videoUrl` (the same link, or the same `upload_id`: an upload is reused, never
   re-uploaded), `rangeStart`, `rangeEnd`, `skipCurate: true`,
   `enableCaption: false`, `aspectRatio: "portrait"`, `title: "<client> <slug>-clip01"`.
2. Wait for `opusclip_list_clips` `stage: COMPLETE` (usually under 5 minutes). There is exactly one clip.
3. **Always** switch off OpusClip's extras (it adds emoji, and can leave captions on, even when asked not to):
   `opusclip_edit_clip` with `ops: [{"op":"set_emoji","enabled":false},{"op":"set_captions","enabled":false}]`.
4. `opusclip_export_clip` `target: "hd"`. Keep calling it until `status` is `ready` (about 2 minutes after an
   edit). Links expire in about a day.
5. Make the clip's project: `new_project.sh <client> <slug>-clip01`. Then download into it:
   `python3 "$SFS/scripts/fetch_clip.py" "<export_url>" --project <clip project> --src-in <rangeStart> --src-out <rangeEnd> --opus-project <id> --opus-clip <id>`
   (resumes on dropped connections; refuses anything that isn't 1080×1920 with sound).

## C4. Finish each short with the engine

1. `init_manifest.py <clip project> --pipeline opus` (stages: ingest → grade → captions → mix → leadfix).
2. In `manifest.json`:
   - Nothing to set for the ending yet: it's set from the short's own words in step 4.
   - Apply the settings answers exactly as on the local route (grade, captions, music, output name).
     Framing: OpusClip already tracked the speaker, so skip the framing question. Camera profile: YouTube and
     Drive uploads are almost always normal video.
3. **Content draft:** `engine.py <clip project> --to ingest` → `open` it. "Are these the right lines, starting
   and ending in the right places?" A wrong pick means a new OpusClip range (say the cost again); a slightly long
   ending means adjusting `end_after`.
4. **Captions are timed from the short itself.** OpusClip's word timing is too rough for word-by-word captions
   (often 0.1–0.3 s off, and it can list words that aren't in the clip):
   `transcribe_local.py <the ingest output .mp4> --out 10_WORK/words_cut.json` (seconds, not minutes: it's only
   the short).
   - **End exactly on the last kept word:** `end_point.py <clip project> --last-word "<word>"` (e.g. "spend."). It
     cuts at the quietest moment before the next word, where the other speaker often jumps in within 0.1–0.3 s,
     and removes later words from the captions. Then `engine.py <clip project> --to ingest` again.
   - **Framing (every short):** `reframe_fix.py <clip project> --find-splits` lists where OpusClip used a split
     screen. Owner's rule (Nov 18): full screen on whoever is talking, switch when the next person starts speaking,
     no split screens. Look at each stretch (a collage in the original video also shows up) and at speaker
     changes in a contact sheet; OpusClip often switches a second early. To fix: get the original stretch
     (`yt-dlp -g` for the video/audio URLs, then `ffmpeg -ss <src_in - 1> -t <length + 2>`), then
     `reframe_fix.py <clip project> --source <it> --spans "0-4.35:right,11.6-12.77:left" [--zoom 2 for a wide
     shot]` — our own face-tracked crop replaces those seconds, the sound is untouched — and run the engine
     `--from ingest`. OpusClip's file is kept as `clip.opus.mp4`.
   - **Two speakers:** if the other person's interjection lands inside the speaker's sentence (e.g. "Off of
     that? Bro."), remove those words from `words_cut.json` so the captions don't put them in the speaker's
     mouth. The audio stays as is.
   - Noisy audio (street, wind, car) can come back from Whisper without punctuation or capitals; captions then run
     sentences together. Always run `restore_punctuation.py <clip project> --source-words
     <episode>/10_WORK/source_words.json` right after transcribing: it copies OpusClip's punctuation and capitals
     onto matching words (Whisper's timing kept) and does nothing when the words are already punctuated.
   - Read the short's words against the same stretch of `transcript.txt` (OpusClip's): Whisper sometimes drops
     a few words (guided run: "So that's the biggest deal" became "The biggest deal"). Add missing words to
     `words_cut.json` inside the time span Whisper gave the next word.
   - **Pacing + caption timing (always):** `tighten.py <clip project> --max-pause 0.15` for "Quick and punchy"
     (the recommended pacing answer), `--max-pause 0.3` for natural pauses. Add `--cut-breaths` when the profile
     has `pacing.cut_breaths` (the owner's choice): breaths between words are shortened too, never inside a word. It shortens every pause to that
     length (measured on the audio, cuts in the silence, frame-aligned) and moves word edges Whisper stretched
     over a silence back onto the voice (otherwise a caption can show up to 0.5 s before the word is said).
     Pauses are found relative to the recording's own room noise, so compressed YouTube audio works too. On loud
     street/car vlogs it finds little or nothing to cut (pilot: 0.01–0.06 s per short): that's correct, not a fault. The
     other speaker's interjections are speech and stay. Measured: a studio podcast with long pauses lost 18%
     (40.4 → 32.9 s); already-tight YouTube podcast shorts lost 5–8% (1–2.3 s each). Run it AFTER
     `end_point.py` (it refuses a manifest that still ends with `end_after`). It keeps the untouched words in
     `words_cut.raw.json` and always starts from them: make word fixes THERE, then re-run `tighten.py`.
   - `footage_check.py words <the ingest output .mp4> <words file>` lists speech the transcript skipped (`--fix` adds it:
     do it before `tighten.py`), and after tightening `footage_check.py levels <clip project> --apply` brings a voice much
     quieter than the speaker's up to the same level (SKILL.md §3.6).
   - Then the same caption steps as the local route: fix misheard names, `make_caption_preset.py`,
     `spice_format.py`, `director_template.py … --words 10_WORK/words_cut.json`, set `stages.captions`, then
     `zoom_plan.py <clip project> --client "<client>"` (gentle zooms, on by default), then
     `engine.py <clip project> --to zoom`, then `speakers.py caption-height <clip project> --apply`: finds the chin in
     the framed picture and moves the captions down when they would cover it. With several shots, each shot gets its own height. Do it on every clip. If it says
     `"ok": false`, there is no room under the chin at this size: make the captions smaller.
     Set `stages.mix.voice_lufs` = `audio.voice_lufs` from the client's profile.
5. **B-roll (only the beats the approved storyboard marks, after the Higgsfield price was shown and approved):**
   - One prompt per cutaway, from the storyboard's few words: what is seen, documentary style, natural light,
     vertical 9:16, no text, no logos, no faces looking at the camera. `generate_video` with `seedance_2_5`,
     `duration: 4`, `resolution` from the profile (480p unless the client chose higher), `aspect_ratio: "9:16"`.
     Wait with `jobs_wait`, then download the result into `<clip project>/00_SOURCE/broll/b<n>.mp4`
     (`curl -fsSL -o …`). Read the balance after: tell the user if it moved more than 10% off the quote.
   - Show the clip (a still or `open` it). If it's wrong, a new one costs the same again: ask first.
   - Library beats: `broll_library.py use "<client>" <id> --project <clip project> --video <episode folder name>`
     copies the clip in (as `00_SOURCE/broll/lib_<id>.mp4`) and records the use; place it like any other.
   - Every NEW clip goes into the library once generated:
     `broll_library.py add "<client>" 00_SOURCE/broll/b1.mp4 --prompt "<the prompt>" --tags "<5-8 plain subject
     words: what is seen, setting, action>" --source-url "<Higgsfield result url>" --video <episode folder name>`.
     When the client approves the short, `broll_library.py status "<client>" <id> approved`; if they reject a clip,
     mark it `rejected` (it is kept, so it's never offered again).
   - Two-person shows: first `speakers.py changes <clip project> --source-words <episode>/10_WORK/source_words.json`
     (writes `10_WORK/speakers.json`). `broll_plan.py` then never lets a cutaway run across a real turn (viewers
     should see who answers); quick "Mm-hmm"/"Right" interjections under 0.6 s don't count. OpusClip labels
     speakers per paragraph, so very quick crosstalk inside a sentence isn't seen: listen to the content draft.
   - Place it on the short's own words: `broll_plan.py <clip project> --cut "<first words of the beat>" 3.0
     00_SOURCE/broll/b1.mp4` (repeat `--cut` per cutaway). It keeps the first second on the face, keeps the
     last half-second clear, never overlaps cutaways, and prints anything it moved. The speaker's sound is
     untouched under the B-roll; captions stay on top.
   - `broll_plan.py <clip project> --clear` removes them all.
5a. **Higgsfield motion graphics (only when the client chose them over graphics made on this computer, and only
   on the moments the storyboard marks — never the whole short):**
   - Each moment is a 4-second full-frame clip, priced and approved with the B-roll (`"kind": "mograph"` lines in
     `hf_plan.json`), generated with `seedance_2_5` like B-roll, and placed with `broll_plan.py` the same way.
   - Prompt for motion design, not footage: "clean animated infographic, <the idea>, bold shapes, smooth camera
     move, <brand colours from the profile/references>, vertical 9:16, plain background, no people". AI video often
     garbles words and numbers on screen: ask for icons, charts, arrows and shapes, NOT text. Anything that needs
     readable words or exact numbers belongs in the local graphics (step 7), which can run on the same short.
   - Show the result before placing it. A redo costs the same again: ask first.
5b. **Sound effects (only if the profile has them on; works with graphics made on this computer too, "SFX only"):**
   - One cue per storyboard SFX marker, priced and approved with the rest. Generate each with `generate_audio`,
     model `mirelo_text_to_audio`, a short plain prompt ("soft UI pop", "quick airy whoosh", "low cinematic
     hit"), `duration` 1 (2 for whooshes). Download into `<clip project>/00_SOURCE/sfx/<name>.mp3`. Reuse a
     cue file for repeats (the same pop on every card): generate it once.
   - Place them: `sfx_plan.py <clip project> --word "<first words>" 00_SOURCE/sfx/pop.mp3 --offset -0.05`
     for graphics and words, `--broll 1 00_SOURCE/sfx/whoosh.mp3 --offset -0.25` so a whoosh swells into the
     cutaway, `--at <seconds> FILE` for anything else. `--clear` removes them.
   - They're mixed after the voice is levelled: each cue is set to about 8 LU under the voice, so the voice
     level doesn't change. If a cue is too loud or too quiet, add `"gain_db"` to that cue in `stages.sfx.cues`.
6. `engine.py <clip project>` → delivers `20_DELIVER/v1/<name>.mp4`. Inspect it exactly as on the local route
   (Part 1 §3.10), after `motion_check.py <clip project>` passes (captions, cards and zooms really move; fix and
   render again if not): first and last words complete, right person in frame, captions correct, sound, 1080×1920,
   sync. Then show the user.
7. **Editorial Light preset?** Use `--pipeline opus-editorial` from the start and follow
   `references/preset_editorial_light.md` instead of this step (the page draws captions; no mograph or captions stage).
   Otherwise:
   **Explainer style chosen for this short?** Same pipeline: build the page with `motion/explainer.py` as
   `references/preset_explainer.md` says, instead of `cards.py`.
   **Motion graphics on this computer (Part 2), built INTO the short, under the captions.** Follow Part 2's
   creative steps as written (beat map from the storyboard, 3–5 reference images, style frames, approval), with
   these differences:
   - Reference images: offer the client's library first (`references.py pick` / `sheet`, as in SKILL.md Part 2
     step 3); add any new ones they send; link the ones that shaped an approved style with `taste.py style-save …
     --refs <ids>`.
   - Cards are for **lists, explanations and labels for speakers/locations** (owner, Nov 18) — not for opinion or
     commentary lines. A card that arrives as the topic is named reads well.
   - **Tracked tags first when the camera shows the thing being talked about** (owner, Dec 5 2026: "prioritize
     motion tracking graphics if the opportunity presents itself"): pin a small label to the object as the camera
     pans (a price on each painting, a name on each product) instead of a big text box. Measure each object's point
     on a preview still (1080x1920 px), then `$SFS/motion/track.py <clip project> --anchor <name>:<t>:<x>:<y> …
     --from <t0> --to <t1>` (follows it through pans on the newest `stages/broll` file → `10_WORK/motion/tracks.json`;
     exit code 1 = tracking lost: re-anchor after that moment or shorten the range; a cut it can't follow ends the
     track) and `$SFS/motion/tags.py <clip project> <tags.json> [--look glass|bare] [--client "<client>"]` (one
     entry per tag: `{"tag": "$750K", "at": "<phrase>", "until": "<phrase>|+N", "track": "<name>", "lead": 120}`,
     plus an optional running `"total"` the tags fly into). It times tags on `words_cut.json`, keeps them 40 px
     inside the frame and out of the caption band, writes `anim.html` + `events.json` (sounds) and sets
     `stages.mograph.html`. Preview it, then sounds, render and `check-graphics` exactly as for cards. Glass =
     tinted fill and bright rim; bare = no shape, white text with a soft shadow — show both as style frames.
   - Word timings: use `10_WORK/words_cut.json` directly. It is already on the short's final timeline (after
     tightening), so no transcription is needed.
   - Preview style frames over the video WITHOUT captions: the newest file in `10_WORK/stages/broll/`
     (`render_frames.py preview --html 10_WORK/motion/anim.html --video <that file> --times …`).
   - When approved, set `stages.mograph.html` to the absolute path of `10_WORK/motion/anim.html` and run
     `engine.py <clip project>`. The graphics render before the captions, so captions always sit on top. Keep
     cards off B-roll spans unless the storyboard says otherwise.
   - First `engine.py <clip project> --to zoom` and `speakers.py caption-height … --apply`, so the framing and the
     caption height are final. The chosen headline is the first entry: `{"headline": "…", "from": "<clip words>"}` (plain
     text for the first 3 s, no box). A call to action goes in the last card's `"cta": true`, not in its lines, or as its own
     last entry `{"cta": true}` when no card is up at the end; pass `--client` so it uses the saved wording. Look again at
     anything it lists under `"wording"`. Then build the page with `$SFS/motion/cards.py <clip project> <cards.json>`. It places
     the cards itself, clear of the head (hair included), the captions and the apps' buttons: the lower third when it
     is free, else the band above the head (close-ups, selfies). It makes the lines a little smaller when that is
     enough; when nothing fits it stops and its `fix` says what to change. Don't pass `--card-top` to get past that.
     Pick each card's look by what is said, with `"beats"` (SKILL.md Part 2, "Three looks"): number, picture or term.
     `--accent "#RRGGBB"` sets the accent when the client has no saved one. One entry per
     card (start/end phrase from the storyboard, eyebrow, title, lines that pop on their words). It times every card
     on `words_cut.json`, refuses any card under 3 s on screen, writes `10_WORK/motion/anim.html` and sets
     `stages.mograph.html`. Hand-edit the page afterwards only for looks the card list can't express.
   - **Graphics sounds, when the profile has `sfx.enabled` and there is a sound kit** (with neither a kit nor a yes to
     making one, leave them out and say so in one line; never hold up a short for it): every animation gets a sound: the box
     in, each line in, the box out. `ui_sounds.py place` follows the profile by itself: `entrances-only` = one sound as each box comes in, and `sfx.gain_db` for how loud. "The sounds sell the motion graphic." After cards.py,
     `ui_sounds.py place <clip project> --client "<client>"` puts one cue per animation into `stages.sfx.cues`
     (always well under the voice) from the client's graphics sound kit. If it reports an overlap with a
     storyboard sound effect on the same moment, keep one. No kit yet → it says so: make one (below).
     The kit holds **sound sets** (e.g. clean, tech, organic, generated): one short uses one set, so its sounds
     match. `ui_sounds.py sets "<client>"` lists them; on a client's first graphics, ask which set fits (play the
     `kit-<set>_audition` files or render the test short with `place --set <set>`), then `ui_sounds.py default
     "<client>" <set>`; a short can still take `--set` when its tone calls for another. The client's own licensed
     sounds go in with `ui_sounds.py add "<client>" <file> --set <set> --role card_in|line_in|card_out` (trimmed
     to one quick hit automatically).
   - Making a kit (once, then reused free): quote with Higgsfield (`mirelo_text_to_audio`, 1 s, 0.25 each; about 6
     sounds = 1.50) and get a yes. Generated UI sounds often have extra hits or a flat hiss: trim each to its first
     hit (or shape the hiss into a short swell) with ffmpeg, then `ui_sounds.py add <kit> <file> --role
     card_in|line_in|card_out --prompt "<prompt>" --credits 0.25` (it levels each sound and measures where it
     starts). Let the user audition the kit before using it.
   - After the render, `speakers.py check-graphics <clip project>`: it compares the graphics layer with every face
     in the short (2 checks a second) and lists any moment a graphic covers a face or the hair (exit code 1). Run
     `cards.py` again (the framing changed since), or shorten that card's window, and render again. Do this on every short, two people or one.
   - The transparent graphics-only layer is written to `10_WORK/motion/MOGRAPH_alpha.mov`: copy it into the
     delivery folder next to the short for finishing in Resolve or Premiere.

## C5. Save the profile

After the client approves the test short (or the first short on a new profile), save every answer used, so the
next video can be "Same as last time?": route, shorts per video, platforms, clip length, `pacing.max_pause`,
`captions.*` (the exact `make_caption_preset.py` arguments), `grade.*`, music, `graphics.*`, `broll.*`, `sfx.*`,
speakers, posting. `profile.py save "<client>" --set … ` prints which fields changed; tell the user in one line
("Saved your style: next time it's one question.").
Also save the approved graphics look as the client's **style kit**: `taste.py style-save "<client>"
<clip>/10_WORK/motion/anim.html --sounds-kit <kit>`. From then on build cards with `cards.py … --client "<client>"`,
and they come out in the same colours, font, card shape and line size (the position is still found for each short).
`taste.py show "<client>"` is the plain-English summary of everything this client has decided.

## C6. After approval: count it, then offer the extras

1. `profile.py approved "<client>" <number of shorts approved>` after every review. `profile.py unlocked "<client>"`
   says when batch mode and hook A/B may be offered: a saved profile and 5 approved shorts. Never offer them before.

## C7. Posting schedule (optional, only after an explicit yes)

Ask once, after the shorts are approved: "Want me to schedule these on your accounts?" (`opusclip_list_social_accounts`
shows which are connected). On yes:
1. `post_plan.py plan "<client>" <short1.mp4> <short2.mp4> … --start <tomorrow or later> [--time 17:00]
   [--platforms youtube,tiktok,instagram] --out <first short's project>/10_WORK/posting_plan.json` (defaults from the
   profile's `posting`). Show its table — date, time, platforms, short — and the cost: **10 OpusClip minutes per
   short** (each finished short is uploaded back; OpusClip can only post its own clips). Wait for a yes.
2. For each short, in this session: upload it (as in C1), `opusclip_submit_project` with `videoUrl: <upload_id>`,
   `skipCurate: true`, `enableCaption: false`, `aspectRatio: "portrait"`; `opusclip_list_clips` until COMPLETE
   (~2 min); `opusclip_export_clip`, download it, then `post_plan.py compare <ours.mp4> <theirs.mp4>`. Post only
   if `ok` (OpusClip added nothing and didn't re-crop). Tell the user once that OpusClip makes the sound about 2 dB
   quieter — that's its own levelling and is normal.
3. `opusclip_schedule_publish` per short and platform (`publishAt` from the plan, `title` = the post caption the
   user approved; YouTube `privacy` as they choose). Each returns an approval link; combine every token into ONE
   link (`https://clip.opus.pro/agent-approvals#<t1>,<t2>,…`) and give it to the user straight away: links expire
   (Nov 18: the first test link was already invalid; a fresh one worked).
4. After they approve: `opusclip_list_scheduled_posts` (`projectId` per short) and read the schedule back (date,
   time, platform, status). Record the schedule ids in posting_plan.json. Offer `opusclip_unschedule_publish` for
   any change (also approved in the app).

## C8. Batch mode (only when `profile.py unlocked`)

Several video links at once. Each video gets its own read, picks and storyboard (C1–C2b), then ONE combined
estimate: `storyboard.py <video1>/10_WORK/storyboard.json --combine <video2>/10_WORK/storyboard.json …` (use today's
balances). Ask once for the whole batch; if the total is over a balance, offer fewer shorts or extras first. Then
build video by video as usual ("Same as last time", no test short).

## C9. Hook A/B (only when `profile.py unlocked`)

For a short whose opening could be stronger, propose a second opening line (a different sentence from the same
episode that sets up the same body). On the storyboard: `"hook_b": {"start": "<line>", "src_in": <s>}` — it adds
one OpusClip cut. After the yes and A's approval:
1. OpusClip cuts only the new opening's range; fetch it (fetch_clip.py) into `<A>/10_WORK/hook_b/`.
2. `hook_variant.py make <A> --hook-clip <it> --hook-src-in <s> --hook-src-out <e> --body-from-src <first source
   second of A's body>` → the B project next to A, named `_B`; A's short is copied as `_A`.
3. In B: engine.py --to ingest, transcribe, restore_punctuation, tighten (same settings), end_point; then
   `hook_variant.py remap <B> --client "<client>"` (B-roll, sound effects, graphics and graphics sounds follow
   their words); engine.py. Check B like any short: only the opening differs.

## If something goes wrong (say it simply)

- **OpusClip says the plan doesn't include the API:** "Your OpusClip plan doesn't allow this. It needs Pro or
  higher." Offer the upgrade link (Step 0b) or the local route.
- **Stuck in QUEUED for over 20 minutes:** OpusClip is busy. Tell the user and keep waiting, or offer the local
  route.
- **The short starts or ends mid-word:** for the end, lower `end_after`, or raise it if the last word got cut. For
  the start, resubmit with an earlier `rangeStart` (costs the clip's length again: say so).
- **Download keeps failing:** export again for a fresh link, then re-run `fetch_clip.py`.
