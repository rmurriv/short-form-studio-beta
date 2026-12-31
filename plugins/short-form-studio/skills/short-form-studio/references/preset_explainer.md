# Graphics style: Explainer

Full-screen pictures and simple diagrams that build as an idea is spoken, between shots of the talker. For **idea-heavy
talks**: a concept, a process, a comparison, a study. Offered per video, never the default: the Studio default stays full
screen on the talker with cards for lists, explanations and labels. Don't offer it for stories, jokes, reactions or a clip
whose strength is the person's face.

## The rules

- **Rhythm:** something visual changes about every 1.5 to 2.5 s: a cut, a zoom, B-roll, a new scene, or an item landing
  inside one. Anything to read still stays 3 s or more. The speed comes from movement inside a scene, never from
  flashing words. `explainer.py` lists stretches that stand still (`still_too_long`).
- **One picture per idea.** Each scene shows the one thing being said, and builds on the words. If a drawing doesn't explain
  something, leave it out.
- **Carry one element on.** Scenes that touch hand their last shape to the next one (a dot becomes a step, a step becomes a
  photo). This is automatic when the next scene starts as one ends.
- **One accent colour** plus black, white and paper. Illustrations take the accent, so mixed sources look like one video.
- **Backgrounds have depth:** soft light, shadow and paper grain. Flat only when the client's own style is flat
  (`profile.py save "<client>" --set graphics.flat_backgrounds=true`, or `--flat`).
- **Come back to the talker.** Open on them, and return between ideas. The builder warns above 60% off screen.
- **Breathing space:** a `words` scene (small lead-in, one big key word) before the main point. One or two per short.
- **Original, licensed or client-supplied pictures only.** No other creator's footage, no film stills, no real logos, no
  photos of famous people. A study's page or a photo needs the client's OK that they may show it.
- Nothing shows before it is said, except the headline and the call to action. No invented numbers. A wrong idea is shown
  as wrong. Few words: `references/onscreen_copy.md`.

## Which drawing

| The speaker… | `draw` |
| --- | --- |
| names one thing you can picture | `picture` (a built-in drawing, or an image in the accent colour) |
| explains steps, or this leads to that | `flow` |
| tells what happened when | `timeline` |
| says two things have something in common | `overlap` |
| gives three parts that need each other | `triangle` |
| compares two and one wins | `balance` |
| mentions real people, places or moments | `photos` |
| cites a study, contract, review or article | `page` (push in on the line and highlight it) |
| is about to make the big point | `words` |
| says a line people would type, post or read | `screen` (search box, comment, message or newspaper front page) |
| talks about one detail of a picture or page | `detail` (round magnifier or a push in, with a short note and arrow) |
| says what changes when one thing is done differently | `compare` (the same thing twice; the worse side fades) |
| says a number worth feeling | `number` (it counts up; `"crowd": true` shows that many cars, people, boxes) |
| lists 2 to 5 things | `deck` (one stack, dealt out card by card, closed again at the end) |
| wraps up | `gather` (the earlier pictures come back together over one last word or the client's logo) |

Anything else (an app screen, a map, a real chart) can be made with Remotion (`references/remotion.md`) in a separate short:
one short uses one builder for its page. Remotion's layer can sit on top of an Explainer page when they are never on
screen together.

## Finishing touches

Options, not decoration: use one only when it says something the scene doesn't already say, and rarely two in one scene.
The format is at the top of `motion/explainer.py`.

| Option | Use it when | Limits |
| --- | --- | --- |
| Pen mark: `"mark"` | one key word deserves a circle, a highlighter sweep, or a strike-through because the idea is wrong | one per scene, drawn as the word is said. Works on ordinary cards too (`motion/cards.py`) |
| Acting word: `"act"` | the word is an action (bounce, flip, fill, drop, break) | twice per short at most |
| Object as a letter: `"object"` | an object from the story fits an o, 0, i, l or 1 of the key word; it travels on into the next scene | the word must stay easy to read |
| Words out of dots: `"form": "dots"` | the one title or key word everything leads to | once per short |
| Old film: `"finish": "film"` | an archive picture or a flashback | never on the talker, never on today's pictures |
| Light change: `"enter": "light"` | two scenes that touch, when the idea turns | never over the talker; once or twice per short |
| Word backdrop: `"backdrop"` | a full-screen scene feels bare | one short word, never something to read |
| Progress marker: `"progress"` | the speaker counts through steps or a list | small, top left, under the apps' own buttons. It may run over the talker |

`"cards"` in the same file puts ordinary cards over the talker between the scenes (same format and rules as `cards.py`).
Make sure a gather ending fits inside the last words: it never makes the short longer.

## Steps

1. Storyboard as usual. On each beat's `"mograph"`, name the drawing and its words, e.g. "Flow: You leave → It stops".
   Show the client that this short is in the Explainer style, and get a yes.
2. Final framing first: `engine.py <clip project> --to zoom`, then `speakers.py caption-height <clip project> --apply`.
3. Write `10_WORK/motion/scenes.json` (format and an example at the top of `motion/explainer.py`; `explainer.py icons` lists the drawings).
4. `explainer.py <clip project> 10_WORK/motion/scenes.json --client "<client>"`. During a scene the captions move low on the
   screen, so the picture has the space above. Do what an `error` says. Act on `still_too_long`, `look_again` and
   `wording`, or tell the client why not. If you run `caption-height --apply` again, run this again after it.
5. Look at every scene, settled: `render_frames.py preview --html 10_WORK/motion/anim.html --video <newest file in
   10_WORK/stages/broll or zoom> --out 10_WORK/motion/previews --times …`. Show the client 2 or 3 as style frames.
6. Sounds (`ui_sounds.py place`), `engine.py <clip project>`, `motion_check.py`, `speakers.py check-graphics`, as for cards.

**Extras in the same file:** `"headline": {"text", "from"}` (approved headline over the talker, first 3 s: the first scene starts after it);
`{"cta": true}` as the last scene (the client's saved call to action, last 3 s, on a clean screen); and
`"curved": [{"text": "runs on you", "start": "<phrase>", "end": "+2"}]`, a few words curved around the talker's head, at most once per short and only
as an option the client has seen. It says so when the framing leaves no room.

**Under about 15 s:** a headline (3 s), a scene (3 s at least) and a call to action (3 s) leave little of the talker. Leave out
the headline, or the scene.

**A second opening (A/B):** `hook_variant.py` can't carry these scenes over. Copy scenes.json, change the first scene, and
build it again in the B project.

## Techniques worth borrowing (any style)

Read before planning a storyboard or graphics, and use only what fits the clip:
- A small lead-in stacked tight on one big key word. One focus, with empty space around it.
- Words or objects partly behind the person. Labels pinned to real things as the camera moves (`motion/tags.py`).
- A diagram that arrives piece by piece with the words, not all at once.
- One object that travels from graphic to graphic and leads the eye.
- Evidence at the moment it is mentioned: the page, the photo, the receipt.
- A nearly empty screen as punctuation before the main point.

Borrow the technique, then make original artwork for it.
