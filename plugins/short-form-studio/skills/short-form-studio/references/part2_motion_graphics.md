# Motion Graphics Workflow: Speaker Clip → SaaS-Style Overlay

<!-- Source: the client-revised "Motion Graphics Workflow" doc, kept as written. Only the lines about
     sound effects and Higgsfield were removed, because the packaged workflow drops both. -->

## Overview

This workflow turns a short vertical speaker clip into a version with clean, SaaS-style UI cards that animate in sync with the spoken words. Follow the steps in order: lock the timing and the brief before you render anything, because every graphic is keyed to a word.

**What you need**

- A workspace that has ffmpeg, Python 3, Playwright and headless Chrome, plus the Inter font
- 3–5 visual reference images from the client

## Step 1: Get word-level timings

The goal is a list of every word or caption chunk with its on-screen start time, accurate to about ±0.06 s.

1. Probe the source for duration, resolution and frame rate
2. Make a 1 fps contact sheet to see the shots, framing and any burned-in captions
3. **If the clip has burned-in captions, use them as the transcript.**
4. **No captions?** Run Whisper (faster-whisper, `word_timestamps=True`). In our sandbox the model download from Hugging Face was blocked, which is why we read the captions instead.
5. Write out the full transcript and the timing table.

## Step 2: Build the beat map and find the constraints

Group the timed words into beats, one idea each, and pick the **trigger word** each graphic will land on. Then list everything on screen that the graphics must avoid.

## Step 3: Lock the creative brief

Share the beat map with the client, then get answers to the questions below before building, aiming for about 95% confidence. Ask in short rounds of 3–4 multiple-choice questions, with a recommended option first.

| Decision |
| --- |
| Placement |
| Build method |
| Look |
| Density |
| Accent colour |
| References |
| Card copy |
| Perspective and topic |

**Why hybrid and not AI video alone:** AI video models make 5–10 s clips from prompts. They can't land a keyframe on a specific word, they often warp on-screen text, and they don't output alpha. A word-synced UI piece is a keyframe job, so the cards are animated in code.

When the references conflict, as here (one dark, two light), don't ask another question. Go to Step 4 and let the style frames settle it.

## Step 4: Approve style frames on the real footage

Before animating, render 2–3 still frames of the cards over actual frames from the clip. It costs no credits, and it catches problems a brief can't.

1. Pull background frames at representative beats
2. Build each card as HTML/CSS at 1080×1920 over the frame, and screenshot it with Playwright and headless Chrome.
3. Show alternatives side by side on one comparison sheet.
4. Ask: placement OK? Which treatment? Is this card style the system for every beat?

**Rule:** never put invented statistics on a card. An early draft had "86%" on the fear card; it was replaced with "Not you".

## Step 5: Build the animation

Build the whole piece as one HTML page (`anim.html`) with a function `setTime(t)` that sets every element's opacity, transform and blur for a given second. No CSS transitions or timers: the same `t` always gives the same frame, so the render is frame-exact and repeatable.

Few graphics, but every one moves well. Every piece blurs into focus as it rises into place (easy ease), cards build line by line on the spoken words, and nothing on screen is ever a still image that fades in. Use the template's `card()`, `pop()` and `grow()`.

**Easing: easy ease on every keyframe**

**Card in and out (slowed for readability)**

- Overlap each exit with the next entrance by about 0.1 s, so the screen is never empty

**Keyframe placement:** the main move of each card *lands on* its trigger word. Start the move about 0.25–0.4 s before the word so it settles on it.

**Preview loop:** render single frames at the trigger times over the footage, tile them on one sheet, and check them before any full render.

## Step 6: Render, encode and verify

Render at the source frame rate.

**Verify against the word timings:** pull frames at every trigger time from the finished MP4, tile them with a timestamp label, and confirm that each element has *settled* on its word. Also confirm the face and captions stay clear in every shot.

## Step 7: Revise and deliver

Deliver a version, collect notes, change only what was asked, and re-render. Because everything is driven by `setTime(t)`, a copy change is a one-line text edit plus a 1–2 minute re-render.

At each version, send the composited MP4 for review,  ask the client what would like like changed. When the client is happy with result. Supply the alpha MOV so the client can finish in Resolve or Premiere

## Gotchas and lessons learned

- **Captions are a free transcript:** burned-in captions gave timings precise enough to key every graphic, with no speech-to-text needed.
- **Look before you commit:** style frames on real footage exposed the face-placement problem before any animation was built.
- **Readability over completeness:** a card on screen under about 2 s can't be read. Merging the shortest beat made the whole piece calmer.
- **No made-up data:** cards show only UI labels or the client's own words, never invented numbers.
