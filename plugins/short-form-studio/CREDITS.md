# Credits

- **Editing engine** (render engine, face-tracking reframe, spice captions, footage fetch, source
  inspection, editorial playbooks) is adapted from the **vibe-editing** Claude Code plugin by
  Vibe Editing, used under the MIT License. Changes in this package: local Whisper is the default
  transcription; a portable video-encoder fallback; caption presets built from plain answers;
  white-label export names; delivery integrations, cloud keys, team document access, LUT packs
  and non-solo formats removed.
- **Fonts**: Montserrat (c) The Montserrat Project Authors and Inter (c) The Inter Project Authors,
  both under the SIL Open Font License 1.1. Other bundled caption fonts are OFL as listed in
  `skills/caption-clips/fonts/FONTS.md`.
- **Colour looks** (`assets/luts/`): the 30 looks in `assets/luts/rec709/` and `assets/luts/slog3/` are
  third-party colour looks, renamed for this plugin, and remain the property of their creators. They are
  bundled at the plugin owner's direction;
  the owner is responsible for holding redistribution rights for them. Do not re-share them separately.
  The four technical conversions in `assets/luts/technical/` (Apple Log, S-Log3, HLG and PQ to Rec.709) are made by
  this project from published curves: Apple's, Sony's and ITU-R BT.2100 (`make_technical_luts.py`).
- **Remotion** (optional, not included): a separate tool by another company, downloaded from remotion.dev only when the user
  says yes. It has its own licence: free for people and companies of up to 3, paid for larger companies
  (remotion.dev/license). Each user is responsible for checking that they may use it and for following its terms.
  Short-Form Studio is not affiliated with or endorsed by Remotion and accepts no responsibility for it or its use.
- **Face detection model**: OpenCV YuNet (Apache 2.0).
- Helvetica Neue is NOT included. It is used only if the user's Mac already has it.


## Fonts (Editorial Light preset)

Playfair Display italic (skills/short-form-studio/motion/fonts/) — Copyright 2017 The Playfair Display Project Authors, SIL Open Font License 1.1 (licence text alongside the files).

## Matting model (Editorial Light, text behind the head)

Robust Video Matting (Lin, Yang, Saleemi, Sengupta, 2021), MIT licence: https://github.com/PeterL1n/RobustVideoMatting. Downloaded on first use by motion/matte.py; not bundled.
