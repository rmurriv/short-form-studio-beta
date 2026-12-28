# Remotion graphics (optional)

For beats that need more than a card of text: an app or phone screen, a switch or slider, a chart that draws itself, a
process, a map, 3D. Simple label-and-lines cards stay with `motion/cards.py`: faster, nothing to install. One short can use
both, as long as they are never on screen together.

**It is installed with the other tools at set-up** (SKILL.md Step 0), together with Remotion's own Claude skills. If it is
missing, tell the user: "Remotion is a separate free tool (about 240 MB). It's free for people and companies of up to 3;
larger companies need their own licence from remotion.dev." Install only after a yes.

1. `remotion.py setup` (once per computer; needs Node 18+; does nothing to skills that are already there).
2. The framing and caption height must be final: `engine.py <project> --to zoom`, `speakers.py caption-height --apply`.
3. `remotion.py new <project> --client "<client>"`. It writes `10_WORK/remotion/data.json` with this short's words, the
   client's colours and the **free area**: clear of the head, captions and app buttons for the whole short.
4. Write `10_WORK/remotion/Scene.tsx`, one `<Panel>` per beat inside `<Area>`. Kit.tsx has the pieces: `said("phrase")`
   (when it is spoken), `Panel`, `Line`, `Label`, `Rise`, `Switch`, `Check`, `Draw`, `useProgress`.
   Never edit Kit.tsx in the project: `new` replaces it.
5. `remotion.py still <project> <seconds …>`: look at every beat, settled. Nothing may be taller than the free area.
6. `remotion.py render <project>`, `engine.py <project>`, then `motion_check.py` and `speakers.py check-graphics`.

**Rules:** the house motion on every piece (`Rise`, `Panel`, `Line`); each beat at least 3 s on screen; every move lands on its
word; one accent colour; no invented numbers (a chart without figures shows direction only); drive everything from the frame
(`useProgress`), never CSS animations or timers, which don't render.

**More techniques:** before writing a scene, read Remotion's `remotion-markup` skill, plus the one for the effect you need
(`remotion-maps`, `remotion-elements`…). They are in `~/.claude/skills/`. Update them with `npx skills update -g`.
Never copy those files into this plugin: they come without a licence to share them. Extra packages
(`@remotion/three`, `@remotion/lottie`…) go into `~/.short-form-studio/remotion` at the same version as `remotion`.
Skip their caption, transcription and full-video advice: captions, cutting, sound and the final render are this engine's job.
