# Eight prompts for your game

Choose a design problem and open your game project. Each quoted question is an example a designer might ask. Copy the text block below it into your coding agent. The prompt includes the player feedback, so you can try it without installing FunAtlas.

- [Should I let players control both sides of a fight?](#enemy-turns)
- [Should one mistake mean starting over?](#undo)
- [Will a hint give away the puzzle?](#hints)
- [After farming runs itself, why come back?](#automation)
- [Will more cards make runs feel different?](#deck-variety)
- [Can I use board space to limit card play?](#board-space)
- [Should attacks have a predictable rhythm?](#attack-timing)
- [Why did a piece land on the wrong square?](#pointer-accuracy)

The [source notes](../../research/companion/quality.md) paraphrase reviews and announcements. The players may have used different builds. We wrote the prompts and suggested tests. Expand an example’s sources to see the dates, note IDs and a command for repeating the search from a [checkout](../../README.md#connect-a-local-agent).

## Enemy turns

> **“Should I let players control both sides of a fight?”**

```text
In Dicefolk, one player liked planning both sides of a fight.
Another quit when asked to order a hit on their own team.
Find the first time my game asks the player to hurt their own side.
Could they make the same choice by blocking one of two attacks?
Compare the possible outcomes. If this never happens, say so.
Leave the code unchanged.
```

Try the same two attacks in two versions of the first fight. A bite deals three damage and a sting deals one damage plus poison. In one version the player chooses which attack the enemy uses. In the other, both attacks are coming and the player blocks one. The possible hits stay the same.

**Can players predict the outcome?** Ask which hit they expect, then whether they want another fight. If they pick the wrong attack to block, check the preview before drawing conclusions about who should control the enemy.

<details>
<summary>Check two Dicefolk reviews and rerun the search</summary>

- 14 Oct 2026 · `g1996430-r5709706927a32a-f52c5e2405` · One player enjoyed controlling both their own turns and enemy turns through dice, which added strategic depth.
- 8 Feb 2025 · `g1996430-rb63a856479eb27-de427ce737` · One player stopped playing immediately upon realizing they had to control enemy units to hit themselves.

```sh
uv run --frozen python -m scripts.companion.ask \
  "Should I let players control both sides of a fight?" \
  --app 1996430 --terms "controlling enemy turns dice"
```

</details>

## Undo

> **“Should one mistake send my players back to the start?”**

```text
In Colorful Recolor, a player reported that one wrong input
meant restarting a long puzzle because there was no undo.
Find a late mistake in my game. How much correct work is lost?
Show the shortest recovery you can verify and whether a single
undo would help. Point out anything you could not check.
Leave the code unchanged.
```

In [case `puzzle-13`](../../research/companion/findings.md#when-a-specific-players-experience-matters), DeepSeek Flash said that the player used undo. The review described the frustration of having to start over because undo was unavailable.

Play through your longest puzzle and make one deliberate slip near the end. Count how many correct moves you must repeat to get back. Now try a one-step undo.

**Check whether one step is enough.** If you only notice the mistake three moves later, a single undo might still leave you stuck. Try a checkpoint at the last choice that could change the outcome.

<details>
<summary>Check the Colorful Recolor review and rerun the search</summary>

- 12 Jul 2026 · `g2052680-r0c779edc08496d-58ff557d36` · One player considered the lack of undo a serious problem when a wrong input required restarting a long puzzle.

```sh
uv run --frozen python -m scripts.companion.ask \
  "What does one wrong input cost?" \
  --app 2052680 --terms "undo restart puzzle"
```

</details>

## Hints

> **“How can I explain a rule without giving away the solution?”**

```text
In Paquerette Down the Bunburrows, one player enjoyed learning
how bunnies move. Another found bait near pipes confusing.
Check my first puzzle. Which rule must the player discover?
Write one hint that explains the rule without giving a move.
Show a later puzzle that could test whether the rule transferred.
Leave the code unchanged.
```

Choose a room where one rule matters. Give a hint that names the rule without naming a move. Ask the player to predict what will happen before they act. Then give them a different room that uses the same rule.

**Check the second room.** A player who can predict the movement but still needs time to solve the puzzle may be doing exactly what you hoped. If the prediction is wrong, revise the hint before making the puzzle easier.

<details>
<summary>Check two Paquerette Down the Bunburrows reviews and rerun the search</summary>

- 2 Jun 2026 · `g1628610-r7f7e841a6b9329-7f7e841a6b` · One player found the hints and resources helpful without revealing too much and enjoyed developing intuition for bunny movement.
- 9 Oct 2024 · `g1628610-r4290047aa84300-d6ff19444d` · One player felt level hints and mechanic guidance were insufficient and some bunny logic, including carrot bait near pipes, was counterintuitive.

```sh
uv run --frozen python -m scripts.companion.ask \
  "How much should a first hint reveal?" \
  --app 1628610 --terms "hints bunny movement logic"
```

</details>

## Automation

> **“Once planting is automatic, what decisions are left for my players?”**

```text
In Rusty's Retirement, one player used automatic sowing to plan
ahead. Another could finish by leaving the game running.
Find a task my game automates. From the same save, compare
waiting with two active plans. What can each plan achieve?
Separate predictions from outcomes you actually checked.
Leave the code unchanged.
```

Save just before the next harvest. Spend five minutes pursuing a fast crop, a valuable crop or no change at all. Compare which upgrades you can buy after each run.

**Challenge the analogy.** The summary of the first player’s review leaves out the number of fields. If your game has only one field and everything ripens together, try the search again without that example. [See the recorded follow-up and the revised suggestion.](../../research/companion/engine.md#a-real-two-turn-check)

<details>
<summary>Try the objection with two Rusty's Retirement reviews</summary>

- 29 Dec 2025 · `g2666510-r5aa94ea6d7751f-903d472f1f` · One player found farming addictive and felt unlocking automatic sowing shifted them to macro planning while NPCs handled watering and harvesting.
- 9 May 2024 · `g2666510-rb7cc7ef6c81f63-c5c399d865` · One player found the game repetitive and said that after unlocking automatic sowing, leaving the game running was enough to finish.

```sh
uv run --frozen python -m scripts.companion.ask \
  "What choices remain after a farm starts planting automatically?" \
  --app 2666510 --terms "automatic sowing planning" \
  --challenge 3 "My game has one field. The planning account leaves that detail open."
```

The planning example appears first in the list above and third in the full search results. `--challenge 3` inspects that result and repeats the search without it. The objection lasts for this session. The shared record stays intact.

</details>

## Deck variety

> **“Would adding more cards make each run feel different?”**

```text
In Monster Train, one player liked combining spells and summons.
Another felt builds came down to spell or monster upgrades.
Find two rewards in my game that look different. With the same
enemy and draw, would they change my target or play order?
Show one turn where it matters or explain what is missing.
Leave the code unchanged.
```

Offer a new spell, a new unit or the option to skip. Replay the same encounter after each choice. Write down the first turn on which the best target, play order or use of energy changes.

**Try cutting a card.** If the same line still wins every time, remove its strongest enabler for one run. That can expose an option the deck already had.

<details>
<summary>Check two Monster Train reviews and rerun the search</summary>

- 25 Jul 2026 · `train-r79daee2c9d2ec2-09e97ced35` · One player enjoyed combinations from summoning demons and casting spells, with fresh challenges and deck setups each run.
- 24 Oct 2023 · `train-r0734b905bff32a-c309d01b0b` · One player found the many apparent build combinations samey, reducing runs to spell or monster upgrades.

```sh
uv run --frozen python -m scripts.companion.ask \
  "Will more cards make runs feel different?" \
  --app 1102190 --terms "variety combinations spells monsters"
```

</details>

## Board space

> **“Does my board give players more than one useful place to play a card?”**

```text
In Moonsigil Atlas, one player enjoyed planning around shapes.
Another found that enemies left few places to put a defense.
Find a crowded turn in my game. Which placements are legal?
Group those that stop the same attack and leave the same next
move. Does one more free square open a new plan?
Leave the code unchanged.
```

Freeze a turn just before an enemy takes up space. Mark every position where the defensive card fits. Repeat after the enemy moves. For each placement, record which attack it stops and which card still fits next.

**Count outcomes as well as squares.** Five legal positions can all lead to the same defense. One extra square could matter a great deal if it lets a second card fit.

<details>
<summary>Check two Moonsigil Atlas reviews and rerun the search</summary>

- 8 Aug 2026 · `g3284290-r78bdaa192ef546-bb89ecf8c6` · One player enjoyed placing cards on a grid by shape and using that placement to shape strategy, finding it more varied than energy-based round limits.
- 5 Jun 2026 · `g3284290-r953d3c894cc406-210e2dfdf1` · One player found defensive cards restricted to specific regions while enemies blocked placement, leaving few positioning choices and feeling like shape matching.

```sh
uv run --frozen python -m scripts.companion.ask \
  "Do board limits make card placement interesting?" \
  --app 3284290 --terms "placement cards shape"
```

</details>

## Attack timing

> **“Should I give enemy attacks a predictable rhythm?”**

```text
In FACTOR D, one player liked surprise attacks and another
wanted a predictable rhythm. Look at my first timed action.
Where is the cue, and when is input actually accepted?
Suggest a test that changes only the spacing between cues.
Flag timing assumptions that need a live measurement.
Leave the code unchanged.
```

This timing test needs players and a way to record inputs. The automatic browser tool replays discrete moves. Keep the cue, reaction window and controls fixed. Run a short sequence on a steady beat, then vary the gaps. Let half the players start with each version. Record early inputs separately from late ones.

**Watch the first miss.** Ask the player what the cue meant. If they never recognized it, a longer reaction window may leave the original problem in place.

<details>
<summary>Check two FACTOR D reviews and rerun the search</summary>

- 1 Oct 2022 · `g1887360-rafac8dbce9dede-0d007c7d58` · One player found the random turn-based quick-reaction attack and defense exciting, with strong impact whether attacks succeeded or were blocked.
- 4 Oct 2024 · `g1887360-r9b972161eaeeba-4c14fcd143` · One player wanted timing indicators to be predictable like a rhythm game rather than random, and found the poor English translation unhelpful for learning the mechanics.

```sh
uv run --frozen python -m scripts.companion.ask \
  "Should attacks have a predictable rhythm?" \
  --app 1887360 --terms "attack timing random reaction"
```

</details>

## Pointer accuracy

> **“Why does a piece land on a different square than the one I clicked?”**

```text
A Touhou Gomoku player reported stones missing the pointer.
A later patch described a fix to both preview and placement.
Trace one click in my game from pointer to board coordinates.
Do preview and placement still agree after a resize?
Give a reproducible check for a corner and the center.
Leave the code unchanged.
```

The announcement came six days after the review. The dates alone cannot tell us what prompted the change.

For this manual check, try the center and all four corners of your board, then resize the window. At each point, record the cell under the pointer, the cell highlighted on hover and the cell that receives the piece.

**Find the first mismatch.** If hover and click agree but both miss the pointer after resizing, inspect how the board converts screen coordinates. If only the click differs, compare the two input handlers.

<details>
<summary>Compare the Touhou Gomoku review with the patch note</summary>

- 8 Dec 2026 · `g5607210-rafb923d3bb2699-cfae053432` · One player reported that in the news mode, stones do not align with the mouse.
- 14 Dec 2026 · `g5607210-nd928545720d0b3-83c7046355` · The Bunbunmaru Newspaper puzzle's preview stone and clicks were fixed to land where the mouse pointed.

```sh
uv run --frozen python -m scripts.companion.ask \
  "Why did the wrong square light up?" \
  --app 5607210 --terms "mouse stone preview clicks"
```

</details>

[Back to the questions](#eight-prompts-for-your-game) · [Connect an agent](../../README.md#connect-a-local-agent) · [Run a browser playtest](../../scripts/companion/README.md#playtest-a-build)
