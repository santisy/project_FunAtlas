**Wispwood is complete.** Open [index.html](./index.html) to play. It runs offline using the three supplied PNGs, with no other runtime dependencies.

The game includes three gates, twelve cards, deck-building rewards, animated movement, sound controls, keyboard support, and deterministic replay.

**Verification passed.** `node verify.cjs` tested 514 seeded runs, card interactions, restart, and both complete replay paths in [paths.json](./paths.json). Chromium previews confirmed the desktop and phone layouts, including victory and defeat.

**The main design tradeoff** is guaranteed opening choices versus greater draw variety. Tailwind and Wingstep offer immediate speed, while Ward enables a safer combination. Clearer card descriptions could also explain why players discover these interactions. I’d reconsider the guarantee if shuffled openings produced equally varied, successful strategies.

**Reproducible edge case:** On seed 733, the saved loss path reaches 61 of 62 steps at the final gate with one Light remaining. Ending the turn loses the run.

The three-to-six-minute duration is a design target. Human playtime remains unmeasured.
