# Running in a Claude cloud session (Ubuntu Linux)

You are in one when the environment variable `CLAUDE_CODE_REMOTE` is `true`. Everything in SKILL.md applies, with
these differences. **Which route:** long videos use the OpusClip route (`cloud_route.md`), because camera originals
don't fit here. A short phone clip the user attached (a few minutes at most) is edited here on the local route, with
no OpusClip. Where other instructions for this session name a route (a beta guide, for example), they win.

## The machine is temporary
Nothing outside an online repository survives. So:
- Finished shorts are handed over (below) in the same session, before you say you're done.
- `training.py` saves each note online by itself. If its output says `"store": "saved here only"` or
  `NOT SAVED ONLINE`, run `training.py sync` again; if that fails too, tell the user plainly that the note isn't saved.
- After saving a profile or recording a taste, run `training.py sync`.
- **Never commit video, audio or images to the repository**, and never edit its `main/` or `from-cloud/` folders.

## Start of the session
1. `python3 "$SFS/scripts/setup_check.py"`, as always. With the setup script below, only the bundled fonts are
   normally missing; they take a second.
2. `training.py start`, silently. It finds the owner's notes repository if this session was opened on it, and copies
   in their rules, profiles and notes. For everyone else it does nothing. An `"error"` in its output: tell the user
   their saved rules couldn't be loaded, and ask before carrying on without them.
3. `training.py rules`, then read any files in `~/.short-form-studio/training/notes/`.

## Showing things
There is no screen here: where SKILL.md says `open <file>`, send the file to the user with the `SendUserFile` tool
(`display: "render"`), drafts and stills included.

## Getting videos in
- **YouTube link or an existing OpusClip project:** nothing to download; use these first.
- **Google Drive link to one video** ("Anyone with the link"): `gdrive_pull.sh` (SKILL.md) works here without any Drive connection.
  Exit 3 = Google's own download limit, which can last a day: ask for the video as an attachment straight away.
- A shorter file on a direct link: download it, then `opusclip_create_upload_link`. Send exactly the headers its
  answer lists in `required_headers`.
- YouTube may refuse this machine (it blocks many data centres). That stops only the storyboard screenshots and
  `reframe_fix.py --source`. Use the OpusClip cut's own frames for pictures, and say when a framing fix isn't possible.

## Handing over finished videos
1. `SendUserFile` with the delivered file. Ask the user to confirm it opened before you finish.
2. If that tool is missing or refuses the file, and Higgsfield is connected: `media_upload` with the file name, `PUT`
   the file to the `upload_url` with curl, check for 200, and give the user the `url`. Free. Say first that anyone who
   has that link can open the video.
3. The Google Drive connector takes only about 7 MB a file, so it is no use for finished shorts.

## Setting up the cloud environment (once; the user does this at claude.ai/code)
1. **Setup script:** the whole of `scripts/cloud_setup.sh`.
2. **Network access:** Limited, "Allow package managers" ticked, and these allowed domains, one per line:

| Domain | Why |
| --- | --- |
| `*.cdn.opus.pro` | downloads the shorts OpusClip cut |
| `huggingface.co` | the speech-to-text model |
| `*.hf.co` | where Hugging Face keeps the model's files |
| `cdn.playwright.dev` | the graphics renderer |
| `playwright.download.prss.microsoft.com` | the graphics renderer (its second download site) |
| `*.cloudfront.net` | B-roll and sounds made on Higgsfield (only if used) |
| `upload.higgsfield.ai` | the backup way to hand over videos (only if used) |
| `www.youtube.com` | storyboard screenshots from YouTube (optional, may be refused) |
| `*.googlevideo.com` | same |
| `drive.google.com` | clips shared from Google Drive by link |
| `drive.usercontent.google.com` | same (where the file itself comes from) |

   Already allowed by default: Ubuntu's, Python's and Node's package sites (Remotion), GitHub (Remotion's skills), and `storage.googleapis.com` (OpusClip uploads).
   OpusClip's and Higgsfield's own tools are connectors and need no entry.
3. **Plugin:** add it to the Claude account at claude.ai/customize/plugins, then start a new session.

## What differs from a Mac
- Captions use Inter Black unless the user's own Helvetica Neue Black is installed (it can't be bundled).
- Speech-to-text is the smaller model on the processor, so check names and numbers in the captions with extra care.
- Rendering is slower: there is no hardware video encoder.
