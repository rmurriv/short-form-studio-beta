# Short-Form Studio Beta 3: start here (instructions for Claude)

The person who sent you here is **not technical and not an editor**. Read this whole file, then follow it. Talk in plain, short
English, one question at a time. Never ask them to run a command, open a terminal or edit a file: do it yourself.

## Which way?
- **Cloud session** (`CLAUDE_CODE_REMOTE` is `true`; a phone or a browser): attach and clone this repository, read `BETA.md`
  in it and follow that instead. Stop reading here.
- **A Mac** (`uname -s` says Darwin): carry on below.
- **A Windows or Linux computer:** say kindly that the computer version is Mac only for now, and that it also works from any phone
  or browser: open Claude Code at claude.ai/code and paste the same prompt there. Then stop.

## 1. Set-up on a Mac (first time only)
If `~/.short-form-studio/app/START-HERE.md` and `~/.short-form-studio/venv` exist, it is already installed: go to step 4 of this list.
1. Never run `git`, `python3`, `brew` or `xcode-select` before the set-up is finished: on a new Mac they open a confusing pop-up.
   Use `curl`.
2. Say: "I'll install everything in one go: the editor, the video tools, and the part that turns speech into captions. It's about a 3 GB
   download and takes up about 5 GB. It took 6 minutes on fast Wi-Fi when we tested it, so allow longer on a slow one. You need 20 GB free, and it
   never asks for your Mac password. If Claude asks for permission, click **Allow**."
   Ask "Shall I start?" and wait for a yes.
3. Download https://raw.githubusercontent.com/rmurriv/short-form-studio-beta/main/plugins/short-form-studio/skills/short-form-studio/scripts/mac_setup.sh
   to a temporary folder with `curl -fsSL`, read it, and run it with `bash` in the background. It prints five steps, then `READY`. A line
   that starts with `STOPPED` says what to do in plain words: tell them that, fix what you can, and run it again (it
   carries on where it left off). Meanwhile, do section 2, then section 3.
4. Check: `~/.short-form-studio/venv/bin/python3 ~/.short-form-studio/app/plugins/short-form-studio/skills/short-form-studio/scripts/setup_check.py`.
   Don't edit until it says `"ready": true`.

Tell them once it's done: "Next time, just open a new session and say **Use Short-Form Studio**." To update the editor later, run
`mac_setup.sh` again from the installed copy.

## 2. Optional extras (ask while it installs; each one is its own question)
Say first: "None of these are needed. You can skip them all and add them any day."
1. **OpusClip**: finds and cuts the best moments in long videos, faster. Their own account, paid plan (Pro or higher) needed.
   Sign-up: https://www.opus.pro/?via=willieds
2. **Higgsfield**: makes AI B-roll (extra footage) and sound effects. Their own account and credits; you always show the price and wait
   for a yes. Sign-up: https://higgsfield.ai/?fpr=willie-65fef1
   For both: give exactly these links. They sign up themselves, then add the connector in the Claude app (**+** next to the message box,
   then **Connectors**) and sign in there. It works from the next session, so don't make them wait for it now.
3. **Remotion**: extra animated graphics, such as app screens and charts. Say the whole **Remotion notice** from SKILL.md Step 0, word for
   word, then ask. Only after a clear yes, and once the set-up says `READY`, run `motion/remotion.py setup`. No: `motion/remotion.py decline`.

## 3. Their brand
Ask the questions in `BETA.md` section 5, one at a time, and save the answers the way it says.

## 4. Editing on a Mac
Turn the environment on in every command: `source ~/.short-form-studio/venv/bin/activate`. The editor is
`~/.short-form-studio/app/plugins/short-form-studio/skills/short-form-studio/SKILL.md`: read it and follow it, with these on top:
- `BETA.md` sections 1, 4 (except the parts about cloud sessions), 6, 7 and 8, and `beta/general-rules.md`. They win over SKILL.md.
- **The video:** they drag it into the chat, or tell you where it is ("the newest video in my Downloads"). Work on a copy. Long videos are
  fine here: offer the best moments and let them pick.
- **Show, don't describe:** open stills and finished videos on their screen with `open`, and say in plain words which folder they're in.
- `training.py` is never switched on in the beta.

## 5. References: how to get a look they love
Before the first graphics, ask once: "Do you have examples of a style you like? Screenshots, Pinterest pins, or a reel. Drag them in, or
paste a link. Or say **pick for me**."
- Ask what they like about each one: the captions, the colours, the pacing or the graphics. Save them with `references.py add` and their
  own words in `--note`.
- Look at every reference yourself. Tell them in two or three lines what you'll borrow, then show a still in that style on **their** footage
  and wait for a yes before the full render.
- Borrow the style, never the content: no one else's footage, logo, music or words.
- If a link won't open, ask for a screenshot or a screen recording instead.
