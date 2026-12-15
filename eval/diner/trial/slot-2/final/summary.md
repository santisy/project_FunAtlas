**Revision complete.** The game, QA API and four deliverables are preserved.

### Design report

The original design labeled every card with no immediate match “Ladle only.” Testing revealed that this concealed an important strategic difference.

On seed 733, before action 19, Egg + Noodles can prepare a winning combination. Plain Noodles leaves no winning continuation without undo.

I adopted the consultation’s recommendation to explain earlier planning. I retained the existing final-choice warnings because the reported Chili win and Fish cake loss were already clearly distinguished.

**What changed**
- Blue Prep cards identify useful ladle combinations.
- Contextual hints explain the follow-up ingredient.
- Customers explain when they need to wait.
- Loss messages identify missed shared ingredients.

**Reproduce:** Follow the first 18 actions in `paths.json`, then play `cook2`, `cook1`, `cook5` to win. Alternatively, play `cook0` and use Undo to recover.

**Verification:** All 128 sampled runs passed, including 1,316 ladle setup checks. Desktop and 320 × 585 phone previews were checked.

The automated evidence establishes rule behavior and visible feedback. Whether these changes improve human enjoyment remains untested.
