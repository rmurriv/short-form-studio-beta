# Graphics preset: Editorial Light

A named preset, approved by the owner on seven shorts (Dec 2026). The Studio default stays the default. Offer this
one in Round 2; use it when the client picks it or their saved style kit says `"preset": "editorial-light"`.
Ask for the accent colour: the orange in the theme is only an example, not every client's colour.

## The look

- **Full screen on the talker** most of the time. Split screens only for lists and explanations.
- **Split screen**: white grid canvas on top, speaker in a rounded box below. The canvas and graphics sit UNDER the
  video box and stay solid; when the video grows back to full screen it covers them. Never fade them out first.
- **Big keywords**: serif italic in the accent, BEHIND the speaker (cutout). One "difference" word per short, also behind.
- **Boxes over the video**: liquid glass, above the head, text centred. The title is a small white chip on the top edge.
  Vary the layouts (glass, two bubbles, split).
- **Captions**: no pill. Words rise and fade in as spoken; a few key phrases in capitals glide in blurred. They move
  between above the head, beside it and the chest. This motion is for captions only, not graphics.
- **Tight type**: letter spacing about -0.045 em, stacked lines about 8 px apart.
- **Icons**: 2-3 per short, small, inside a pill. None ship with the plugin; use the client's own licensed PNGs.
- **Sound** on every graphic (`ui_sounds.py place`).

## Rules

- Nothing on screen before it is said, the hook included. First frame is clean. So this look takes no written headline:
  leave headline options off its storyboards.
- Words: `references/onscreen_copy.md`. A saved `copy.cta` goes in as the last graphic, worded exactly as saved:
  `["g", {"type": "card", "title": "<copy.cta>"}, "end"]`, over the last 3 s.
- Keep text inside x 54-1041, y 112-1567 (1080x1920), clear of x 310-765 / y 138-220 and x 884-1025 / y 960-1538.
  Never render a safe-zone guide image.
- Never state a misconception as fact: show it as wrong. Only the speaker's words or plain labels; no invented numbers.
- A graphic's last line stays up about 0.95 s or more after it lands. `editorial_light.py` lists the ones that don't
  (`last_line_too_quick`): end those later, or give them a line less.
- Stutters and fillers may be left out of captions (`["h", "words"]`); the audio keeps them.

## Steps

1. Start with `init_manifest.py <clip> --pipeline editorial` (cloud route or a ready-made vertical clip in
   `00_SOURCE/clip.mp4`: `opus-editorial`). There is no captions stage; the short is clean until step 4.
2. Word timings in `10_WORK/words_cut.json` as usual, wording corrected by ear. On Apple Silicon run
   `scripts/retime.py <clip> <the cut .mp4>` so no word comes in early.
3. Look at a frame for `face_y` (eyes, fraction of height) and `head_y` (top of the hair, px). Write a spec with every
   spoken word once, in order (format: `motion/editorial_light_spec.py --help`), then run it.
4. `motion/editorial_light.py <clip> <clip>/10_WORK/motion/editorial.json` builds the page and sets the manifest.
   First use on a computer: ask before `matte.py setup` downloads the 15 MB cutout model.
5. `render_frames.py preview` at every caption and graphic. Check the safe area, keywords readable around the head,
   captions readable on the clothes, and raised arms.
6. `ui_sounds.py place <clip> --client "<client>"`, then `engine.py <clip>` and `motion_check.py <clip>` (it knows this preset; there are no
   zooms and no captions stage here, so skip `zoom_plan.py`). Look at frames where each split closes and at
   the very last frame, and listen.
7. There is no transparent MOV: the page moves the speaker, so give the clean short and the finished MP4.
8. After approval: `taste.py style-save "<client>" <clip>/10_WORK/motion/anim.html`.

Colours and fonts are the `:root` THEME variables in `motion/editorial_light.html`.
