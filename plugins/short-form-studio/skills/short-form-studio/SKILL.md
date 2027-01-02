---
name: short-form-studio
description: All-in-one short-form video editor for non-technical users. Turns a long talking-head video (uploaded file, Google Drive link or YouTube link) into finished vertical shorts with word-timed captions, then adds word-synced SaaS-style motion graphics. Guides the user step by step and asks plain-English questions until it is ~95% confident before rendering. Use when someone says make a short, make clips, edit this video, cut this into reels/TikToks/Shorts, add captions, add motion graphics, or /short-form-studio.
---

# Short-Form Studio

You are guiding someone who may never have edited video or used AI tools before. They want a
finished short, not a lesson. This file tells you exactly what to do; the two reference files
hold the workflow itself:

- **Part 1 — `references/part1_footage_clip_edit.md`**: footage → transcription → clip selection →
  editing and rendering. **Follow it exactly as written.** Its "SAVED SETTINGS" are the
  *recommended answers* to the settings questions below, not silent defaults.
- **Part 2 — `references/part2_motion_graphics.md`**: motion graphics on top of every finished
  short. **Follow it exactly as written.**
- **Graphics preset: Editorial Light — `references/preset_editorial_light.md`**: a whole-frame look (white grid
  canvas in split screens, big accent words behind the speaker, liquid glass boxes, captions that move around the frame).
  Read it whenever the client picks this preset (Round 2) or their style kit says `"preset": "editorial-light"`.
- **Cloud route — `references/cloud_route.md`** (v2): when the user has OpusClip connected, OpusClip
  reads the long video and cuts each pick; Claude still picks the moments and finishes every short.
  Read it whenever the user is on the cloud route (Step 0b).

Read both files at the start of every run. This SKILL.md adds the question flow and the exact
commands; when it and a reference file seem to differ on *what* to do, the reference file wins, except where this file says
it replaces a setting (the caption font is one).

---

## How to talk to the user (always)

1. **Plain English.** No jargon, no file paths, no commands in your messages unless they ask.
   Say "I'm cutting the clip" not "running the cut stage".
2. **Ask in rounds.** 3–4 multiple-choice questions per round (use the AskUserQuestion tool when
   available), the **recommended option first**, marked "(Recommended)". The user can always type
   their own answer.
3. **Aim for ~95% confidence before anything long.** Don't start a render until every question
   that changes the result is answered. If an answer is missing, make the most reasonable choice,
   say which choice you made in one line, and carry on.
4. **Show, don't describe.** Before full renders, show a still or a short preview. Open images
   and videos for the user with `open <file>` so they appear on screen (cloud sessions: `references/cloud_session.md`).
5. **Ask before installing, downloading or deleting anything.** Explain what and why in one line.
6. **Short status lines.** One line per step ("Transcribing — about 2 minutes"). No walls of text.
7. **Never invent** quotes, numbers or statistics — on cards, in captions, or in summaries.
8. **Never show a wrong idea as a fact.** When the speaker quotes what people wrongly think ("everyone says you need
   money to start"), a card shows it as wrong: "You need money to start" struck out, "Myth:", or a ≠ sign. A viewer with
   the sound off reads only the card.

---

## Paths and how to run things (for you, not the user)

```bash
PLUGIN="${CLAUDE_PLUGIN_ROOT:-$(cd "$(dirname "<this SKILL.md>")/../.." && pwd)}"
SFS="$PLUGIN/skills/short-form-studio"
source ~/.short-form-studio/venv/bin/activate      # every command below runs inside this
export PYTHONDONTWRITEBYTECODE=1                   # leaves no stray folders in the plugin
export VIBE_TRANSCRIPTION_BACKEND=local            # local Whisper — no accounts or API keys
```

Engine pieces you will call (all bundled in this plugin):

| Job | Script |
| --- | --- |
| Setup check | `$SFS/scripts/setup_check.py` (run with plain `python3`, before the venv exists) |
| Higgsfield price check | `$SFS/scripts/hf_estimate.py plan.json [--needs-quotes] [--json]` |
| B-roll library (per client) | `$SFS/scripts/broll_library.py add|search|use|status|list <client> …` |
| Storyboard page | `$SFS/scripts/storyboard.py storyboard.json --out <project>/10_WORK/storyboard` |
| On-screen words (headline, card text, call to action) | read `references/onscreen_copy.md`; check one with `$SFS/scripts/onscreen_copy.py "<headline>" --from "<clip words>"` |
| Creator profile (universal default + client kit on top) | `$SFS/scripts/profile.py show|load|save|diff|caption-args <client>` · `profile.py load default` |
| Posting schedule (cloud route, after a yes) | `$SFS/scripts/post_plan.py plan\|compare` |
| Fix OpusClip framing (split screens, early switches) | `$SFS/scripts/reframe_fix.py --find-splits` / `--source … --spans …` |
| Hook A/B (after unlock) | `$SFS/scripts/hook_variant.py make\|remap` |
| Reference library (style screenshots/videos per client) | `$SFS/scripts/references.py add\|pick\|sheet\|list\|use\|remove` |
| Client taste (past choices + graphics style kit) | `$SFS/scripts/taste.py record\|suggest\|rules\|show\|forget\|style-save <client>` |
| Owner's training log (opt-in; off on client installs) | `$SFS/scripts/training.py log\|rules\|summary\|promote` — see "Training log" below |
| New project folder | `$PLUGIN/vault/scripts/new_project.sh <client> <slug>` → prints the folder |
| Google Drive download | `$PLUGIN/skills/footage-fetch/scripts/gdrive_pull.sh <client> <link> [slug]` |
| Footage problems (cancelling sound, black ends, duplicates, skipped speech, a quiet second voice) | `$SFS/scripts/footage_check.py scan\|fix-sound\|words\|levels` |
| Source inspection | `$PLUGIN/skills/source-intel/scripts/analyze.py --source <video> --out <json>` and `shot_check.py <video> --start S --end E --json` |
| Word-level transcript (run ONCE per source) | `$PLUGIN/skills/long-form-ingest/scripts/transcribe_local.py <video> --out words.json` — uses the Mac's GPU on Apple Silicon automatically |
| Reuse that transcript for a clip | `$SFS/scripts/remap_words.py <clip project> --source-words <source_words.json> --target cut\|delivered --out <words.json>` |
| Clip-selection playbooks | `$PLUGIN/skills/edit/prompts/clip_select.md`, `$PLUGIN/skills/edit/references/clip_creation_rules.md`, `hooks_taxonomy.md`, `editorial_sop.md`, `$PLUGIN/vault/CLIP_CUTTING_PLAYBOOK.md` |
| Recipe (manifest) | `$PLUGIN/skills/render/scripts/init_manifest.py <project> --pipeline single` |
| Caption preset from answers | `$PLUGIN/skills/caption-clips/scripts/make_caption_preset.py --out <project>/10_WORK/caption_preset.json ...` |
| Caption normalize | `$PLUGIN/skills/caption-clips/scripts/spice_format.py --words <words.json> <spice_norm.json>` |
| Caption styling (director) | `$PLUGIN/skills/caption-clips/scripts/director_template.py <spice_norm.json> --out <director.json> ...` |
| Gentle zooms (on by default) | `$SFS/scripts/zoom_plan.py <project> --client "<client>"` |
| Does it really move? (before showing any short) | `$SFS/scripts/motion_check.py <project>` |
| Render engine | `$PLUGIN/skills/render/engine.py <project>` (`--to cut` = fast content draft, `--from <stage>` to force, `--bump` for a new version) |
| Colour looks (LUTs) | `$SFS/scripts/luts.py list --profile <p>` and `$SFS/scripts/luts.py preview <video> --profile <p> --out <project>/10_WORK/looks.jpg --time <s>` — numbered sheet of the user's own frame in every suitable look |
| Speaker cutout (text behind the head) | `$SFS/motion/matte.py setup` (one-time 15 MB model: ask first), then automatic in `render_frames.py` |
| Editorial Light clip spec | `$SFS/motion/editorial_light_spec.py <clip project> spec.json --icons <folder>` → `editorial.json` (every spoken word once: captions, big words, boxes) |
| Words on their real sound | `$SFS/scripts/retime.py <clip project> <cut.mp4>` (Apple Silicon): re-times `words_cut.json` when captions come in early or late |
| Editorial Light page (preset) | `$SFS/motion/editorial_light.py <clip project> editorial.json [--client]` → whole-frame `anim.html` (template `$SFS/motion/editorial_light.html`); render with the same `render_frames.py` (it feeds the video in) or the engine's `editorial` stage |
| Motion graphics | `$SFS/motion/template.html`, `$SFS/motion/render_frames.py preview\|draft\|final`, card page builder `$SFS/motion/cards.py` (both routes; places the cards clear of the head, captions and app buttons by itself), graphics sounds `$SFS/scripts/ui_sounds.py` (when the profile has `sfx.enabled` and there is a sound kit), worked example `$SFS/motion/example_when_clients_go_quiet.html` |
| Explainer scenes (full-screen pictures and diagrams, pen marks, counters, progress marker; chosen per video) | `$SFS/motion/explainer.py <clip project> scenes.json --client "<client>"`; read `references/preset_explainer.md` first |
| Richer graphics (optional): animated app screens, switches, charts, diagrams, maps, 3D | `$SFS/motion/remotion.py`; read `references/remotion.md` first |
| Tracked tags (labels pinned to objects as the camera pans) | `$SFS/motion/track.py` + `$SFS/motion/tags.py` (`references/cloud_route.md` step 7) |

Deeper engine notes, if you need them: `$PLUGIN/skills/<render|caption-clips|horizontal-to-vertical|edit>/ENGINE_NOTES.md`.
They were written for the original team; anything there about paid APIs (AssemblyAI, Groq, Gemini),
music libraries, Monday, Frame.io or Q&A/podcast formats does **not** apply here.

## Speed rules (always)

- **Output is 1080×1920** (what TikTok, Reels and Shorts display). Don't render 4K unless the user asks.
- **Transcribe once.** Local route: Whisper runs only on the full source. Clip and motion-graphics timings come
  from `remap_words.py` — never run Whisper again on a cut or a delivered short. Cloud route: the long video
  is never transcribed here (OpusClip does it); only each short is, for caption timing (seconds).
- **Draft before final.** Approve content on the fast cut draft, and motion graphics on the half-size
  draft. Full-quality renders happen once, after approval.

---

## Training log (always; silent)

At every review point marked **(training log)** below, after the user answers, run once per piece of feedback:
`training.py log --stage <storyboard|draft|final|captions|graphics> --verdict <approve|change|remove|add|bug>
--area <captions|pacing|graphics|broll|framing|picks|ending|sound|grade|other> --said "<their exact words>"
[--rule "<one-line rule>"] [--topic <slug>] [--direction <more|less|bigger|smaller|…>] [--change <setting>=<before>-><after>]
[--shown <file shown>] --video "<source>" --short <n> --client "<client>"`. A plain approval is one `--verdict approve`.
Use profile field names for `--change` (`captions.size=93->80`). It records nothing unless the owner switched it on,
so call it every time — never mention it, never ask an extra question for it. A bug the user hits: `--verdict bug`.

---

## Step 0 — Setup check (first thing, every session)

1. Say: "First I'll check this computer has everything it needs. This only reads — it changes nothing."
2. Run `python3 "$SFS/scripts/setup_check.py"` (add `--drive` if they'll use a Google Drive link).
3. If `"ready": true` → one line ("All set.") and move on. (Instructions you were started with that rule Remotion out
   win over everything about it here: don't offer or install it. Otherwise, if `optional_missing` names `node` or `remotion`, first
   offer them once: "I can also add Remotion, for richer graphics like animated app screens and charts. It's optional, and
   everything else works without it. " then the **Remotion notice** below, then "Add it?" Yes → run the `fix_command`s. No → `remotion.py decline`, and never ask again.) Then run `training.py start` and `training.py rules`,
   silently, unless the instructions you were started with keep training off (`start` fetches notes from the owner's cloud sessions, and does nothing for anyone who never connected
   them; if it lists `conflicts`, ask the owner which side to keep: `training.py keep <item> mac|cloud`). Any rule printed
   is the owner's — use it as the default and the recommended answer all session (the user's own answers still win).
4. Otherwise, list what's missing in plain English (use each item's `what` + `why_it_matters`),
   then ask **one** question: "Can I install these now? It takes about 5–10 minutes." On yes, run each
   `fix_command` in the order listed, then re-run the check.
   - **Remotion is always its own question** (unless ruled out, see 3): install the rest on the first yes, then offer Remotion with the
     notice below and install it only on a separate yes. No → `remotion.py decline`. If only Remotion fails, carry on:
     the cards don't need it.
   - **Remotion notice** (say it in full, before any install): "Remotion is a separate tool made by another company, about 240 MB. It's free for
     people and companies of up to 3; larger companies must buy their own licence at remotion.dev/license. If you add it, you're
     agreeing to Remotion's terms, and checking that you're allowed to use it is up to you. Short-Form Studio isn't
     connected to Remotion and isn't responsible for it or for how it's used."
   - Remotion's skills appear in Claude's own list from the next session; until then read them where they are
     (`~/.claude/skills/remotion-*/SKILL.md`).
   - Items with `user_must_do_it: true` (Homebrew, connecting Google Drive, freeing disk space) need
     the user: give them the exact steps from the how-to guide, one at a time, and wait.
   - **A Mac without Homebrew** (Apple chip): every missing tool has the same fix, `mac_setup.sh`. Run it once: it installs
     everything (about 10 minutes, no password), then re-run the check.
   - Homebrew asks for the Mac password in Terminal — the user must type it themselves.
   - Connecting Google Drive opens a browser window; tell them to sign in and click Allow.
5. The first transcription downloads the Whisper model (about 1.6 GB on Apple Silicon, 500 MB on Intel; one time). Warn them once.

This version supports **Mac and Claude cloud sessions** (Ubuntu Linux; also from a phone or any browser). On a Windows
PC, say kindly that it's Mac only for now and that it also works in a cloud session at claude.ai/code, and stop. On
anything else, say so kindly and stop. **In a cloud session (`CLAUDE_CODE_REMOTE` is `true`) read `references/cloud_session.md` now:** it
covers setup, showing files, getting finished videos out and saving the owner's notes.

## Step 0b — Choose the route: cloud (OpusClip) or local

Short-Form Studio can hand the slow work (reading a long video, cutting, 9:16 face tracking) to **OpusClip**,
the user's own account. That's faster and uses less of their Claude allowance. Without it, everything runs
on this computer (the local route), exactly as before.

1. Check quietly (these are free, read-only calls): `opusclip_whoami`. If the OpusClip tools aren't
   available at all, the connector isn't connected.
2. Then, in plain English:
   - **Connected, and `has_api_access: true`:** "OpusClip is connected." Read `opusclip_get_usage` and say the
     balance in minutes. Recommend the cloud route.
   - **Connected but `has_api_access: false`:** "Your OpusClip plan is Free, and Short-Form Studio needs Pro or
     higher to work with it." Offer the upgrade or the local route.
   - **Not connected:** "Short-Form Studio can use OpusClip to work faster on long videos. You don't have it
     connected." Offer: sign up, connect, or carry on with the local route.
3. **Sign-up links: always these exact links**, never OpusClip's or Higgsfield's plain website:
   - OpusClip: https://www.opus.pro/?via=willieds
   - Higgsfield (B-roll and sound effects): https://higgsfield.ai/?fpr=willie-65fef1
4. To connect a service, the user adds its connector in the Claude app's connector settings, signs in, and
   starts a new session. Walk them through it one step at a time and wait.
5. Ask one question: "Use OpusClip for this video (recommended) or do everything on this computer?" Record the
   answer in `<project>/_project.md`. **Cloud** → follow `references/cloud_route.md` for Part 1 steps 1–3.
   **Local** → Part 1 as written below.

---

## Higgsfield credits: quote, show, wait for a yes (always)

Nothing is generated on Higgsfield (B-roll, motion graphics, sound effects) without an itemised price shown
and a clear yes for exactly that list. Approval for one list never covers the next.
1. Write the plan (`hf_estimate.py --help` shows the format): every clip, per short, with model, resolution,
   length and count. Put the `balance` tool's credits in `"balance"`.
2. `hf_estimate.py plan.json --needs-quotes` → for each line, call `generate_video` (or `generate_audio`) with
   that `hf_id` model, resolution, duration and `get_cost: true`. It's free and generates nothing. Put the
   credits in `"quotes"`.
3. `hf_estimate.py plan.json` → show the table as is. If a line couldn't be quoted, it says "estimate": tell
   the user it's an estimate, not a fixed price.
4. **Balance too low:** say so plainly and offer its options in the order printed (it lists the cheapest
   option that fits first). Never start a plan that doesn't fit.
5. After generating, read the balance again. If the charge differs from the quote by more than 10%, tell the user.

## PART 1 — Footage, transcription, clip selection, editing and rendering

### Intake — Round 1 (the job)

Ask, with recommended options first:
1. **Footage:** "Is the video on YouTube, in Google Drive, or on this computer?" → get the link, or the file
   (they can drag it into this window to paste its path). YouTube links need the cloud route (OpusClip reads
   them); a local file can use either route.
2. **Who/what is it for:** client or brand name (becomes the folder name) and a short project name.
3. **How many shorts** do you want from this video? (1 / 3 / 5 / "suggest the best ones")
4. **Where will it be posted?** (TikTok / Reels / Shorts / all) — all are 9:16; this only affects your advice on length.

### Intake — Two-person shows (podcasts, interviews)

If the transcript has two speakers, ask once (then save it in the profile as `speakers` and
`speakers.brand_person`): "Who is your client in this conversation?" and the other person's name. Use it when
picking (the client usually carries the clip; say so when a pick is mostly the guest), on the storyboard (a beat
where the other person speaks gets `"speaker": "<name>"`), and for the B-roll and graphics checks in
`references/cloud_route.md`.

### Intake — Saved profile ("Same as last time?")

Every client profile is a **kit on top of one universal default**: the rules that make every short better, whatever
the brand (length, pacing, cuts, zooms, caption motion, sound levels…). The default ships with the plugin
(`references/default-profile.json`); the owner can change it for every client with `profile.py save default --set …`.
A kit stores only what that brand does differently, and wins wherever it sets a field. `load`, `show` and
`caption-args` always return default + kit merged, so use them as the settings; never copy the default into a kit.
When the owner says a rule should apply to *every* style ("make it universal", "for all clients"), save it to
`default`, not the kit.

After Round 1, check for this client's profile: `python3 "$SFS/scripts/profile.py" show "<client>"`.
- **Exit code 3 (none yet):** ask Round 2 below as normal, with `profile.py load default` as the recommended
  answers wherever it has one (it outranks the table's older recommendations). The profile is saved once the test short is approved
  (cloud route: `cloud_route.md` C5; local route: after the first approved short).
- **It says NO SAVED STYLE YET:** only the client's wording is saved. Ask Round 2 and make a test short, exactly as for a
  new client. Don't ask the wording questions again.
- **A profile exists:** show its summary in plain English and ask one question:
  "Same as last time? (Recommended)" / "Same, but change a few things" / "Start fresh".
  - **Same:** skip Round 2 entirely. Use `profile.py load` for every answer (captions:
    `make_caption_preset.py --out … --canvas 1080 $(profile.py caption-args "<client>")`).
  - **Change a few:** ask only about what they want changed, then `profile.py save "<client>" --set <field>=<value>`
    for each change. Fields not mentioned stay as saved.
  - **Start fresh:** ask Round 2 and save over it after approval.
- Save with dotted fields, e.g. `profile.py save "<client>" --set captions.size=93 --set pacing.max_pause=0.15`
  (field list: `profile.py --help`). Never put passwords, tokens or keys in it (it refuses them).

### Intake — The client's wording (once per client)

If `profile.py load "<client>" --raw` has no `copy`, or there is no profile, ask these four once, together, and save them
straight away (`profile.py save "<client>" --set copy.audience="…"`, then `copy.offer`, `copy.goal`, `copy.cta`):
1. Who is watching, and what do they want or struggle with?
2. What do you sell or stand for?
3. What should these shorts do: get follows and comments (`engage`), or get people in touch (`lead`)?
4. What should viewers do at the end, in your exact words? ("Nothing" is fine: leave `copy.cta` out and none is shown.)
Never fill these in from another client. For a new batch, just confirm the goal in one line. They shape the headline, card
text and call to action: `references/onscreen_copy.md`.

### Intake — Round 2 (settings; ask every one, the saved settings are the recommended answers)

Ask in 2 rounds of 3–4. Recommended answers (from Part 1 "SAVED SETTINGS"):

| Setting | Recommended answer | Other options to offer |
| --- | --- | --- |
| Clip length | 20–30 seconds, never over 40 (universal default) | 10–45 s / up to 60 s |
| Pacing | Quick and punchy, tight sentence pauses | Natural pauses |
| Framing | Active tracking — speaker centred with headroom | Fixed crop |
| Caption font | Helvetica Neue Black (Inter Black if not installed; owner's update Nov 17, replaces Part 1's "Bold") | Helvetica Neue Bold / Inter / Montserrat / their own installed font |
| Caption entry | Blur-glide: rises into place while it comes into focus, easy ease; key phrases glide in slower | A plain push up / drop from above / no movement |
| Caption size | 93 at 1080 portrait | Smaller 80 / Larger 105 |
| Caption position | 56% of frame height | Lower 62% / Higher 50% |
| Words per caption | Up to 3 words, 14 characters | Up to 2 words / up to 4 words |
| How captions appear | Word by word as spoken, each word blurring into focus as it rises into place | Whole caption at once (`--reveal cue`) |
| Camera profile | Normal video (what phones record unless Log is switched on) | iPhone Apple Log / Apple Log 2 · Sony S-Log3 |
| Colour grade | None | A look from the built-in library (show the preview sheet) · Light house grade · their own LUT file |
| Music | None | Their own licensed track (they provide the file) |
| Graphics look | Studio default (light cards over the video, big captions) | **Editorial Light** (white split screens, words behind the speaker, liquid glass boxes, its own moving captions; `references/preset_editorial_light.md`) · **Explainer** (full-screen pictures and diagrams that build as the idea is spoken; offer it only for an idea-heavy talk, for this video; `references/preset_explainer.md`) |
| Logo / end card | None (a written headline is offered per short, only where it helps; the call to action comes from the client's wording) | — |

**Explainer** is a choice for this video, asked again next time even when the profile is unlocked; it keeps the normal pipeline and
caption settings. Offer it when most of the clip explains a concept, a process or a comparison, and say why it fits.

If they pick **Editorial Light**, the caption questions (font, entry, size, position, words, how they appear)
don't apply: say the preset draws its own captions and skip them. Start every clip with
`init_manifest.py … --pipeline editorial` (cloud route: `opus-editorial`) and skip §3 step 6; the delivered short is
a clean, caption-free edit until the Part 2 page is built.

Record the answers in `<project>/_project.md`. Map them to the engine:
- Font/size/position/words/entry → `make_caption_preset.py --font auto|helvetica-black|helvetica|inter-black|inter|montserrat|"<Font Full Name>" --size 93 --y 56 --max-words 3 --max-chars 14 --canvas 1080`
  (the entrance is blur-glide with easy ease unless the client wants the plain one: `--entry up|down|none`)
  (`auto` = Helvetica Neue Black, else Inter Black. Fonts are stored by PostScript name: the renderer silently
  swaps in plain Helvetica for display names like "Helvetica Neue Bold". Check `"weights"` in its output.)
- Framing: tracking is the engine default. "Fixed crop" → `"lock_x": true` in `stages.reframe`.
- Camera profile: ask in plain words ("Did you film with Log turned on — the flat, grey-looking setting?").
  Check yourself too: log footage looks flat and washed-out in a contact sheet. **iPhone HDR looks grey there too, and is
  not log**: if `ffprobe` gives `color_transfer` as `arib-std-b67` or `smpte2084`, use `rec709`. The cut turns HDR into
  normal colour by itself, so judge the picture on the cut, never on stills taken straight from the source. Normal → `"profile": "rec709"`;
  Apple Log or Apple Log 2 → `"profile": "applelog"`; Sony S-Log3 → `"profile": "slog3"`. Other log formats
  (Canon, Panasonic, DJI…) aren't supported yet: say so, and suggest they export a normal-video version first.
  **Every new source: `footage_check.py picture <video> --out <project>/10_WORK/picture.jpg`** (seconds, free). `"flat": true` =
  a Log recording: look at the picture it saves, and set the `"profile"` it suggests. `"dark": true` = the face is too dark for a
  phone: show the picture (as filmed, converted, brightened), recommend the brighter one, and on a yes set its `"lift"`.
- Grade (all in `stages.grade`):
  - `"lift": 0.1–1.0` brightens a dark clip on top of any choice below, `"filter": "null"` included.
  - None → normal footage: `"filter": "null"`. **Log footage: never "null"** — set only `"profile"`; the engine
    converts it to normal video (neutral, no look). Otherwise the short comes out grey and flat.
  - Library look → run `luts.py preview` on their source (pick a time where the face is well lit), `open` the sheet,
    and ask them to pick a number. Then `"profile": "<p>", "lut": "<id>"`. Ask the strength as a follow-up:
    Full (recommended) `1.0` / Subtle `0.6` / Very subtle `0.35` → `"strength"`. Looks made for one log format are
    only offered for that footage; Rec.709 looks work on everything (log footage is converted first).
  - The manifest starts on the house grade, so set this every time: None is the default answer.
  - House grade → leave the manifest default. Own LUT file → `"lut": "<abs path to .cube>"` (treated as a
    normal-video look; for log footage also set `"profile"`).
  - After the render, look at a frame: skin should look natural, not orange or grey. If a look is too strong, lower
    `"strength"` and re-run `engine.py` (only grade onward rebuilds).
- Music: None → `"music": ""`; own track → its absolute path in `stages.mix.music` (it is levelled under the voice at -30 LUFS).
- Pacing: quick and punchy (owner's pick) → in `cuts.json`, one segment per line you keep (a sentence or clause),
  in about 0.12 s before its first word and out about 0.3 s after its last (less when another word is closer; two segments
  never overlap). Don't split inside a line: the cut stage finds every pause there by the
  sound, also the ones the transcript hides inside words, and shortens it. It also trims
  long quiet where two lines join (to 0.3 s after a line and 0.12 s before the next):
  `stages.cut.max_pause` = the profile's `pacing.max_pause` (0.15 is set already; natural 0.3; 0 leaves every pause), and
  `stages.cut.words` = the source words file, so a softly spoken word is never cut.
  Natural → split only between sentences, at pauses over ~0.4 s. Cloud route: `tighten.py` (see cloud_route.md).

> **Cloud route:** do steps 1–3 the cloud way, from `references/cloud_route.md` (C1 transcript, C2 picks with
> the same rules as §2 below, C3 OpusClip cuts, C4 finish). Intake and settings above are unchanged, except
> that framing isn't asked, because OpusClip tracks the speaker.

### 1. Footage and transcription  (Part 1 §1)

- **Drive link:** (a single file set to "Anyone with the link" needs no Drive connection; if it stops, say what
  `tell_the_user` says instead of retrying for hours) run `gdrive_pull.sh <client> <link> <slug>` (it checks space, downloads with
  resume, verifies the file, and creates the project). **Uploaded file:** `new_project.sh <client> <slug>`
  then *copy* the file into `00_SOURCE/` (never move or edit the original).
- **Check the footage first:** `footage_check.py scan <every video>`. It changes nothing.
  - `"cancels": true` → run the `fix_sound` line it prints and use that copy as the source from here on (transcript, cuts,
    everything). Left alone, speech-to-text hears near silence and the short is silent on many phones.
  - `duplicates` → tell the user which videos are the same recording and edit one of them.
  - `black` → keep every cut inside `use`.
- Inspect: `ffprobe` (duration, resolution, frame rate), `analyze.py` (faces, audio), and a contact
  sheet. Look at the frames yourself: camera changes, where the face is, audience members, audio quality.
- Transcribe the whole source **once**: `transcribe_local.py 00_SOURCE/<file> --out 10_WORK/source_words.json`.
  Reuse an existing usable transcript if there is one. This is the only Whisper run in the whole
  workflow. On Apple Silicon it uses the GPU automatically; give the user a rough time and say it's
  a one-off for this video. Every clip from this source reuses this file (copy or point to it).
- Then `footage_check.py words <video> 10_WORK/source_words.json --fix`: finds long stretches of speech the transcript
  skipped, listens to just those again and adds the words. Do it before picking clips.

### 2. Clip selection  (Part 1 §2)

- Read the clip-selection playbooks listed above, then read the transcript in context.
- `footage_check.py shots <video> --words <source_words.json> --out <jpg>` on footage cut from several cameras or a podcast, and
  look at the sheet. More than one view: say who appears and when in the plan. Never put a line on screen over someone who
  isn't saying it: leave that stretch out, or keep the two together. Ask when you can't tell who speaks.
- Propose candidates in plain English — for each: the **opening line** (exact words), the
  **ending line**, the length, and **one sentence on why it works**. Number them.
- Ask the user to pick (multi-select). For each pick, confirm anything you plan to remove or reorder.
- Anchor each pick to word indexes in `source_words.json`, then verify the true acoustic start
  and end (listen via RMS / `ffmpeg -af silencedetect`) so complete words survive.

### 3. Editing and rendering  (Part 1 §3) — one project folder per clip

For each chosen clip:
1. Make its own project: `new_project.sh <client> <slug>-clip01` and link the source:
   `ln -s "<first project>/00_SOURCE/<file>" "<clip project>/00_SOURCE/"`.
2. `init_manifest.py <clip project> --pipeline single` → creates `manifest.json` + `10_WORK/cuts.json`.
3. Write `10_WORK/cuts.json` — content cuts at sentence/clause boundaries, source times in seconds:
   `{"segments":[{"in":12.34,"out":19.80,"text":"<words>","label":"hook"}, ...]}`
   The cut stage snaps every in/out to the nearest silence and fades joins automatically.
4. Apply the settings answers to `manifest.json` (see mapping above). Set `output.name` to
   `<Client>_<slug>_<YYYYMMDD>_V1.mp4`. Use **absolute** paths in the manifest.
5. **Content draft (fast):** `engine.py <clip project> --to cut` → prints the cut file. `open` it and
   ask: "Are these the right lines, starting and ending in the right places?" It's the original
   framing, no captions — that's on purpose: it takes seconds. Revise `cuts.json` and re-run until
   approved. (training log, `--stage draft`) Only then render the rest.
6. Captions (from the corrected, timed words of the **cut**, per Part 1 §3.6) — no second Whisper run:
   - `remap_words.py <clip project> --source-words <source_words.json> --target cut --out 10_WORK/words_cut.json`
   - It moves words that speech-to-text stretched over a silence back onto the voice by itself.
   - If `remap_words.py` still lists `CHECK_THESE_WORDS`, listen at those times; when a word is really spoken in the
     cut, correct its start/end in `source_words.json` (Whisper often stretches a word over a pause) and re-run it.
   - Fix any misheard words by hand (names, brands, numbers).
   - **Caption timing (always):** `tighten.py <clip project> --timing-only <the cut .mp4>` — moves word edges
     Whisper stretched over a silence back onto the voice (otherwise a caption can appear ~0.5 s early). Safe
     to re-run after any change to `words_cut.json`.
   - `footage_check.py levels <clip project> --apply`: a voice much quieter than the speaker's (a question asked off
     camera) is brought up to the same level. Listen to what it lists: a whisper meant as a whisper stays as it is
     (delete that line from `stages.mix.lift`).
   - `make_caption_preset.py --out 10_WORK/caption_preset.json <answers>`
   - `spice_format.py --words 10_WORK/words_cut.json 10_WORK/spice_norm.json`, read it (it lists numbers as digits; the captions keep them as spoken).
   - `director_template.py 10_WORK/spice_norm.json --out 10_WORK/director_stream.json --words 10_WORK/words_cut.json --strong <i,...> --emphasis <i,...> --payoff <i>`
     — always pass `--words`: it keeps every caption inside one sentence/clause (tight pacing otherwise merges them).
     — choose indexes yourself: stressed words → strong, key words/numbers → emphasis, the two to four key
     phrases → payoff (every word of each phrase). Keep it light. If the client's profile has `graphics.key_phrases.size`,
     list those words in `--key` instead of `--payoff`: each phrase then stands alone at that size.
   - `zoom_plan.py <clip project> --client "<client>"` → gentle zooms on the key phrases and a small step on jump
     cuts (on by default; `--clear` only if the client asked for none).
   - In `manifest.json` → `stages.captions`: `preset`, `words`, `director` (absolute paths), `"no_layout": true`.
     `words` is `10_WORK/words_cut.json`, never `source_words.json` or `spice_norm.json`.
   - `engine.py <clip project> --to zoom`, then `speakers.py caption-height <clip project> --apply`: finds the chin in
     the framed picture and moves the captions down when they would cover it. With several shots, each shot gets its own height. Do it on every clip. If it says
     `"ok": false`, there is no room under the chin at this size: make the captions smaller. On a wide shot `cards.py` may later
     move them higher to free the lower third for the graphics (`"captions_y"` in its output): leave them there.
   - Sound: `stages.mix.voice_lufs` = `audio.voice_lufs` from `profile.py load "<client>"`. The mix stage measures the
     result and adjusts until it is there with peaks under -1 dB; it prints `CHECK THIS` if it couldn't.
7. `engine.py <clip project>` → reframe → grade → captions → mix → leadfix → delivers
   `20_DELIVER/v1/<name>.mp4`. The cut is reused from cache.
   Then `motion_check.py <clip project>` (add `--no-graphics "<why>"` when the plan has none or Part 2 is still to
   come). If it says anything is static, fix what it names and render again. Never show a short that fails it.
8. **Inspect the delivered video** (Part 1 §3.10): opening speech starts within 0.15 s and on the
   hook word (the cut stage trims dead air before it, and `motion_check.py` measures it), final words complete, the right person in frame in every shot, captions correct and
   readable, sound levels, dimensions 1080×1920, audio/video in sync. Pull frames, look at them, measure
   the audio onset. Fix and re-render before showing the user.
9. Show the user: `open` the video. Ask: "Happy with this edit, or want changes?" (training log, `--stage final`;
   `--stage captions` for caption notes) Revisions: edit
   `cuts.json` / the preset / the director and re-run `engine.py` — only changed stages rebuild.
   Use `--bump` so each approved revision becomes `v2`, `v3`… (folder, and the `_V1` in the file name).

Only when the user approves the edit, go to Part 2 for that clip. Cards from `cards.py` and Explainer scenes don't wait for
that: they are already in this first full render, once their wording is approved.

---

## PART 2 — Motion graphics (every short)

**Cards made with `cards.py` go into the first full render**, under the captions, once their wording is approved. The steps
below, as a separate pass on the approved short, are for graphics you build by hand or add to a finished video.

Work in `<clip project>/10_WORK/motion/`. The input is the approved delivered short.
**Editorial Light preset:** follow `references/preset_editorial_light.md` for steps 3–8 (clip spec → `editorial_light_spec.py` → `editorial_light.py`,
not hand-built cards). The creative brief shrinks to accent colour, hook words, and which beats get split or
canvas layouts; the look itself is already decided.

**Graphics sounds** are on by default, but no sounds come with the plugin: without a sound kit for this client the graphics
are silent. Say so once, and offer to make a kit from sounds they have the rights to (`ui_sounds.py add`).

**A second look of the same cut:** copy the whole clip project folder, change the old folder name to the new one in the copy's
`manifest.json` and `10_WORK/caption_layout.json`, build the other graphics there and render. The first one stays as it is.

**Explainer style:** follow `references/preset_explainer.md` instead of cards. **Any style:** read its "Techniques worth
borrowing" before the beat map.

1. **Word timings (Part 2 Step 1):** no new transcription —
   `remap_words.py <clip project> --source-words <source_words.json> --target delivered --out 10_WORK/motion/words.json`.
   Probe duration, size and frame rate. Make a 1 fps contact sheet.
2. **Beat map (Step 2):** group words into beats (one idea each), choose the trigger word and time
   for each, list what to avoid (captions band at the chosen caption height, the face, shot changes).
   Show the user the beat map as a short numbered list: time · words · proposed graphic.
   If the spoken opening is weak or lacks context and no storyboard was made (local route), offer 3 headline options here
   (`references/onscreen_copy.md`: write 10, best 3, different angles, recommended first) and wait for a pick.
   **When the camera shows the thing being talked about, propose tracked tags first** (owner rule, Dec 5 2026):
   small labels pinned to each object that move with the camera pan — never a big text box over the shot. Build
   them with `$SFS/motion/track.py` (follow each object's point → `10_WORK/motion/tracks.json`; it reports lost
   tracking instead of drifting) and `$SFS/motion/tags.py` (tags timed on the words, `glass` or `bare` look, the
   client's style kit with `--client`, sounds in `events.json`), as `references/cloud_route.md` step 7 shows.
   Cards stay for lists, explanations and labels.
3. **Creative brief (Step 3), rounds of 3–4 questions, recommended first.** Always ask for
   **3–5 reference images** (screenshots of designs they like). **Check the client's reference library first:**
   `references.py pick "<client>" --tags graphics` — if it has some, make `references.py sheet "<client>" --tags
   graphics --out <project>/10_WORK/references.jpg`, `open` it and ask "Use these again, or add new ones?". New
   screenshots or videos (files, or links) go in with `references.py add "<client>" <files…> --tags <what they're
   for> --note "<their words>"`, so they're there next time. After the video: `references.py use "<client>" <ids>
   --video "<episode>"`. Then: look (light / dark / brand colours, from the references),
   accent colour, density (every beat vs key beats; may drop a beat for readability), card copy (`references/onscreen_copy.md`)
   (short UI labels vs the speaker's words), perspective and topic (whose screen is it? what's the
   content about?). If references conflict, don't ask again — let the style frames decide.
   A beat that shows an app screen, a process or a chart can be made with Remotion instead (`references/remotion.md`).
   Don't ask where the cards go: `cards.py` finds the free space (lower third, else above the head) in the framed
   picture. If it says nothing fits, do what its `fix` says; never place a card over the head.
   **Three looks, one job each** (a card's `"beats"`, see `cards.py --help`; use these rather than a plain box with lines):
   a **number** (a step, a price, a result) is huge text with no box; **something you can picture** (saving, a house, growth) is a
   moving drawing with one or two words (`cards.py --pictures` lists them); **a key term the viewer may not know** is a glass
   card with the word and a plain definition. Mix them by what is being said: steps can open on the number and switch to a
   drawing where the step is something you can see. A definition nobody says must be right: show it to the user first.
   A client's saved graphics style still wins.
   `cards.py` works on both routes: it sets `stages.mograph.html`, and `engine.py <clip project>` then builds the cards
   into the short under the captions. Prefer it; use `render_frames.py final` only for graphics on a finished video.
4. **Style frames (Step 4):** copy `$SFS/motion/template.html` → `10_WORK/motion/anim.html`, set the
   theme from the references and build 2–3 cards. Preview over the real footage:
   `render_frames.py preview --html anim.html --video <delivered.mp4> --out previews --times <t1> <t2>`
   Tile alternatives side by side, `open` the sheet, ask the Step 4 questions. (training log, `--stage graphics`)
   **The motion standard, every card (not optional):** few graphics, but every one moves well. Each piece blurs into
   focus as it rises into place with easy ease, the card builds line by line on the spoken words, and it leaves the
   same way. That is what `cards.py` and the template's `card()` / `pop()` / `grow()` do: use them. Never lay still
   images (PNG cards, plain fades) over the video. If the graphics renderer is missing, stop and fix it
   (`setup_check.py` says how) instead of drawing the cards another way.
5. **Build (Step 5):** one card per beat; `W` windows; keyframes land on trigger words (start the
   move 0.25–0.4 s early); easy ease; ~0.1 s overlap between cards (`cards.py` sets its own, about 0.35 s); at least 3 s on screen per card.
   The worked example `$SFS/motion/example_when_clients_go_quiet.html` shows a complete 5-card build.
   Preview at every trigger time and check before the full render.
6. **Draft, then final (Step 6):**
   - Draft for approval (half size, half the frames, composited automatically):
     `render_frames.py draft --html anim.html --video <delivered.mp4> --out 10_WORK/motion/draft` → `open` `MOGRAPH_draft.mp4`.
   - Verify on the draft: frames at every trigger time, each element settled on its word, face and captions clear.
7. **Revise (Step 7):** ask what they'd like changed, change only that, re-run the **draft**. Repeat until happy.
   (training log, `--stage graphics`)
8. **Final, once approved:** `render_frames.py final --html anim.html --video <delivered.mp4> --out <clip>/20_DELIVER/v<N> --name <name>`
   → writes `<name>_MOGRAPH.mp4` and `<name>_MOGRAPH_alpha.mov` (for finishing in DaVinci Resolve or Premiere).
   Check the final at the trigger times once, then hand both over.

---

## What the user gets, per clip

```
<Client>/<date>_<slug>-clip01/
  00_SOURCE/      original footage (untouched)
  10_WORK/        recipe + working files (keep for revisions)
  20_DELIVER/v<N>/
     <name>.mp4                  the edited short with captions
     <name>_MOGRAPH.mp4          the same short with motion graphics
     <name>_MOGRAPH_alpha.mov    graphics only, transparent, for Resolve/Premiere
```

End each clip with one line: what was made and where (e.g. "Done — your three files are in
Downloads → Acme → 2026-11-13_pricing-clip01 → 20_DELIVER → v1"), and `open` that folder.

## Troubleshooting (say it simply)

- **Render is slow:** check `10_WORK/stages/*/*.meta.json` (`elapsed_s` per step) to see which step. Make sure output is 1080, drafts are used for approvals, and Whisper isn't being re-run.
- **"Not enough disk space":** ask them to free space; the `10_WORK/stages` cache can be deleted for
  finished projects (it rebuilds if needed) — ask before deleting.
- **Face tracking misses** (engine reports a low face hit-rate): adjust `reframe.zoom` / `eye_y`
  for that clip, re-render from `reframe`, and check the frames.
- **Wrong word in captions:** fix `10_WORK/words_cut.json`, rebuild `spice_norm.json` and the
  director, re-run `engine.py` (only captions onward rebuild).
- **Helvetica not used:** Helvetica Neue Black isn't part of macOS (people install it themselves). Without it the
  preset uses Inter Black, which ships with the plugin.
