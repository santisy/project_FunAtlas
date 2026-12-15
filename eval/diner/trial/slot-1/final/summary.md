Revised **Midnight Noodle Club** and verified the updated game.

### Design report

**What I observed**  
The original buttons showed total matches. On seed 733, “Dot +3” actually gave Dot two ingredients and Yuki one. That distinction determines who can receive the next card.

**What changed**
- Shared cards now show each cat’s gain separately. Tapping the illustration previews the affected requests and next customer.
- The game warns when every card in hand would lose, while recovery is still possible.
- Lucky cards now grant an immediate wild scoop when played first, alongside their existing next-play benefit.

**What I kept**  
I retained Quick’s free-play effect. Across 300 seeded runs, an immediate-match strategy won 259 times with Quick and 250 with Shared. Lucky improved from 79 to 208. I declined a broader Lucky bonus that made timing less important.

**Reproduce the decision**  
Use seed `733` and follow the first 17 actions of the loss route in `paths.json`. Choose `l3`, then `l1`, to win. Choosing `l1` first exposes the recovery warning.

### Verification

- Six additional browser previews, including 320×585.
- `node verify.cjs --balance` passed.
- Both recorded routes remain valid.
- All three supplied assets are unchanged.

No external playtest service was connected. The automated comparisons establish rule behavior and balance risks, but cannot measure human enjoyment.
