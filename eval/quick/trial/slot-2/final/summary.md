**Revised the extra-topping previews.** Previously, cards showed who received each ingredient. Now they also flag extras and warn when a cat exceeds its one-extra allowance.

The automated trial suggested improving the fifth play. I challenged that recommendation because the losing route became unavoidable on play three. The trial establishes actions, not human enjoyment.

**Reproduce:** Seed `733`, play `egg → greens`. Egg now shows “Extra for Nori,” while Fish cake shows “Extra for both” and still offers two winning continuations.

Both previews and `verify.cjs` passed. All 1,365 prefixes were checked, every opening remains recoverable, and `paths.json` contains updated winning and losing examples.
