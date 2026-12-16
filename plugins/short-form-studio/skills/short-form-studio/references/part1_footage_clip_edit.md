

1. FOOTAGE AND TRANSCRIPTION

The prescribed process:
1) Identify the source video or Google Drive link. Check that the file is accessible,
   find its size, and check available disk space before downloading.
2) Give each separate download its own project. Store original footage in 00_SOURCE,
   temporary work in 10_WORK, and finished exports in 20_DELIVER. 
3) For Google Drive downloads, the original footage-fetch instructions prefer rclone,
   with resumable/parallel transfers and a file-integrity comparison after downloading.
4) Inspect the source: duration, resolution, frame rate, camera changes, face locations,
   speaker movement and audio quality. Choose framing from the actual footage.
5) Create word-level transcription: every word gets a start and end time, plus confidence
   and speaker information when the chosen provider supplies it. Preserve the original
   order and source clock. Also collect scene boundaries and technical metadata.
6) Reuse a usable existing transcript. Check important or unclear words against the source.
   Transcription timestamps locate speech approximately; verify the actual audio at cut
   boundaries so complete words survive.


2. CLIP SELECTION


The prescribed process:
1) Read the source in context. The active editing agent chooses the moment and exact
   spoken lines; scripts perform the mechanical work.
2) Require a self-contained story or argument that a new viewer can follow without
   having watched the preceding conversation. Include essential context for an answer.
3) Reach the hook in about the first 1.5 seconds. For the solo-talk selector, prefer the
   strongest payoff, a striking specific number, an already-clean source opening, or a
   direct statement aimed at the viewer. That selector discourages literal question
   openings. Q&A has a separate selection workflow.
4) Keep the concrete example, story, demonstration or number that makes the point useful.
   Remove greetings, detours, repeated explanations, false starts and empty name-drops.
5) Prefer one naturally clean passage. If a better line is moved to the beginning, preserve
   the speaker's meaning and a coherent progression. Do not invent spoken lines or join
   unrelated quotes into a misleading story.
6) Finish on the full payoff: a complete strong sentence, emotional peak, or resolving
   command. Do not end immediately before the promised explanation or mid-thought.
7) Inspect the actual camera shot before committing. Anchor the chosen lines to indexed
   words, then verify the true acoustic boundaries. Record the proposed opening, ending,
   source span, structure, material to remove, and why the moment works.

Aim for 10–45 seconds, with a complete opening-to-payoff arc.

3. EDITING AND RENDERING


The prescribed process:
1) Save an editable recipe for each clip. manifest.json points to the footage, cut list,
   framing settings, caption settings, sound settings and export name.
2) Make content cuts at sentence or clause boundaries. Remove false starts and genuine
   filler while retaining the example and complete point. Preserve the original frame rate.
3) Place splices in quiet audio and preserve full word endings. Inspect acoustic evidence;
   automatic speech recognition can reconstruct a word even when its sound is clipped.
   Short audio fades at joins prevent clicks. End the picture on the payoff without a
   fade-to-black or frozen frame.
4) The stock docs caution that cutting a pause can create an awkward visual jump. Your
   saved preference specifically asks for tight sentence pauses, while preserving words.
5) Reframe from the best available source into 9:16. Select zoom and the face-search area
   from the shot; exclude audience members, preserve headroom and follow the speaker.
   Tracking must reset at actual edits/camera switches rather than pan between them.
6) Generate captions from the corrected, timed words. Apply text normalization and a fresh
   word-indexed style plan. Burn captions after framing so the text matches the final image.
   The stock Spice look uses short phrases, Montserrat and a two-layer soft shadow.
7) Apply the configured image treatment, level the voice, and add music only when enabled.
8) Build through the render engine in this order:
   cut -> reframe -> grade -> captions -> mix -> leadfix -> deliver
9) Reuse stages that have not changed. A caption revision rebuilds captions and the stages
   after them rather than repeating transcription, cutting and tracking unnecessarily.
   Keep the recipe and versioned deliverables for later revisions.
10) Inspect the actual delivered video: opening speech, complete final words, correct person
    in frame, captions, sound, playback, dimensions and audio/video timing. Extra audit
    workflows are separate options; the source files contain their detailed rules.

SAVED SETTINGS

Your installed, customized copy uses:
- 10–45 second clips; quick, punchy pacing and shortened sentence pauses.
- Active tracking that keeps the speaker centered with headroom.
- White Helvetica Neue Bold captions, size 93 at 1080 portrait,  tight spacing and soft shadow, at 56% of frame height.
- Up to three words and 14 characters per caption phrase.
- No added music, corner logo, opening headline box or ending follow/subscribe box.
- A strong immediate spoken opening and a complete spoken ending.
- A local caption-timing repair and overlap check added after your clip 2 feedback.



