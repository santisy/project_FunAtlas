**Midnight Noodle Club is ready to play.** Open `index.html` to begin at the counter.

The game includes three shifts, four expressive customers, illustrated ingredient cards, deck upgrades, undo, hand refresh, optional sound and keyboard controls.

**Verified**
- Desktop and phone layouts, including 320×585.
- Seed 733 wins in 20 decisions and loses in 19.
- All checks in `node verify.cjs` passed, including 100 repeated seeds.

**Design decision:** The shared ladle carries the previous ingredient into the next bowl. Your opening card also determines an upgrade offer. I chose this interaction to reward planning across customers. I’d reconsider it if players consistently overlooked the handoff or found one upgrade overwhelmingly preferable.

No research service was connected. I drew on familiar card-chaining mechanics, whose applicability to this ramen-serving puzzle remains untested with human players. Automated testing suggests Quick upgrades are particularly strong.

The workspace contains only `index.html`, `verify.cjs`, `paths.json` and the three supplied assets.
