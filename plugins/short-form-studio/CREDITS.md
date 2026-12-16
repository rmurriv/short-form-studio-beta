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
  The two technical conversions in `assets/luts/technical/` (Apple Log and S-Log3 to Rec.709) are made by
  this project from Apple's and Sony's published curves (`make_technical_luts.py`).
- **Face detection model**: OpenCV YuNet (Apache 2.0).
- Helvetica Neue is NOT included. It is used only if the user's Mac already has it.
