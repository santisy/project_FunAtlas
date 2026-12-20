<p>
<picture>
  <source media="(max-width: 600px)" srcset="brand/cover-small.png">
  <img src="brand/cover.png" width="1060" alt="FunAtlas — Game design references for AI agents. A player points at the enemy die to choose its attack.">
</picture>
</p>

**What happened when another game tried your idea?** FunAtlas lets your coding agent search **19,329 notes from 4,912 games** for player feedback, rules and design changes.

## What an agent might ask FunAtlas

> **“Should I let players control both sides of a fight?”**

In *Dicefolk*, players choose how both teams use their dice. [Two Steam reviews](docs/demo/decisions.md#enemy-turns) describe opposite reactions. One player enjoyed planning both turns. Another quit when they realized they had to order attacks against their own team.

<details>
<summary><strong>A playtest idea for your game</strong></summary>

Give an enemy two attacks, a bite and a sting. In one version, the player picks which attack the enemy uses. In the other, the player blocks one attack and takes the other. The possible hits stay the same.

Ask players to predict which hit they’ll take, then offer another fight. If they understand both versions but prefer one, ask what felt different.

This is a proposed experiment inspired by the reviews.

</details>

**[Try one of eight prompts →](docs/demo/decisions.md)** Each includes feedback from a real game. Paste it into your coding agent without installing FunAtlas.

## Connect a local agent

Connect your agent to the full library through the Model Context Protocol (MCP). Local search needs no API key. Your agent can inspect sources and challenge a comparison. Enable [project history](scripts/companion/README.md#remember-a-private-design-decision) to revisit decisions after a playtest.

<details>
<summary><strong>Set up Codex CLI on Linux</strong></summary>

With [uv](https://docs.astral.sh/uv/) and Python 3.13, run these commands once. They register the local FunAtlas server with Codex.

```sh
git clone --depth 1 https://github.com/santisy/project_FunAtlas.git
cd project_FunAtlas
uv sync --frozen
codex mcp add funatlas -- uv --directory "$PWD" \
  run --offline --frozen python -m scripts.companion
```

Keep the checkout in place. Start a new Codex session in your game project. To remove the registration, run `codex mcp remove funatlas`.

</details>

<details>
<summary><strong>Use another MCP client</strong></summary>

After cloning, run `uv sync --frozen`. Use the [project configuration](.mcp.json) from this checkout or [set an absolute path](scripts/companion/README.md#configure-mcp-over-stdio) to call FunAtlas from a different folder.

</details>

<details>
<summary><strong>Search from a terminal without an agent</strong></summary>

From the checkout, run `make try` to compare two reactions to automatic planting in *Rusty's Retirement*. To look up the opening example, run this command.

```sh
uv run --frozen python -m scripts.companion.ask \
  "Should I let players control both sides of a fight?" \
  --app 1996430 --terms "controlling enemy turns dice"
```

The client returns dated notes with their limitations and a suggested test for the broader topic. The bite and sting example above is our own proposal.

</details>

**Try this prompt with your connected agent**

> Use FunAtlas to review the first choice in my game. Find a similar choice in another game and cite a player’s experience. Where does the comparison break down? Suggest one small playtest. Leave the code untouched.

<details>
<summary><strong>What happens when a source doesn’t fit your game?</strong></summary>

In a [recorded demonstration](research/companion/example.json), DeepSeek Flash suggested a crop rotation. It cited a *Rusty's Retirement* player who used automatic planting to focus on planning. We [scripted this objection](research/companion/example.py) for a farm with just one field.

> “This reference does not specify a single field or simultaneous crop completion.”

FunAtlas set the report aside for that session. We restated both constraints in the next question. Flash then suggested picking the next crop once per harvest. It cited none of the remaining notes, so the new idea still needs testing. [See how the follow-up worked.](research/companion/engine.md#a-real-two-turn-check)

</details>

## Play the demo

**Can you tell which agent used FunAtlas?** Two agents built *Honey Hop* from the same brief and art. Only one had access to FunAtlas. Fill the jar in three visits. Play both versions, then vote to reveal their prompts, decisions and tool calls.

[![In one version of Honey Hop, Poppy offers two drops, Daisy three and Bluebell four.](docs/demo/honey-hop.png)](docs/demo/FunAtlas-Honey-Hop.zip?raw=1)

[Download Honey Hop](docs/demo/FunAtlas-Honey-Hop.zip?raw=1) and open the extracted HTML file, or [run it locally](scripts/companion/demo/README.md) with `make demo`.

**Automatic playtesting** works with browser games that wait for each move and replay consistently from the same starting conditions. [See a losing path and a winning alternative](docs/demo/FunAtlas-Playtest.zip?raw=1) or [connect your own build](scripts/companion/README.md#playtest-a-build).

<details>
<summary><strong>What did the agent actually ask FunAtlas? (Spoilers)</strong></summary>

After revising *Honey Hop*, the agent asked this [follow-up question](research/companion/maker/README.md#what-did-the-maker-ask).

> “In Honey Hop the same six browser routes had unchanged outcomes after adding a remaining amount and naming missed last flowers. How should I assess the difference between a clear hint and giving away the puzzle, given that the routes cannot measure comprehension?”

The replay verified the outcomes of six sequences. Finding out whether the hints helped would require players.

</details>

## What's in the data

[Export the dataset](scripts/publication/README.md) with `make dataset` for Parquet or `make reference-data` for JSON Lines. The library distinguishes player reports, developer announcements and rules.

<details>
<summary><strong>How many games have Steam review notes?</strong></summary>

The catalog lists 7,300 games across six groups. The library has notes on 4,912 of them. Of 981,295 Steam reviews archived after deduplication within each game, 545,678 were in scope for this edition. A document can contribute zero, one or several notes.

<picture>
  <source media="(max-width: 600px)" srcset="docs/demo/sources-small.svg">
  <img src="docs/demo/sources.svg" alt="The library contains 16,355 Steam review notes, 2,307 announced changes, 205 discussion notes and 462 rules from Wikipedia.">
</picture>

The 4,573 games with Steam review notes have a median of two such notes each. Of those games, 1,836 have just one. [Check coverage and source limits.](research/companion/quality.md)

</details>

<details>
<summary><strong>What did the model get wrong without a reference?</strong></summary>

We gave DeepSeek Flash the title, mechanic and situation from a Steam review. We asked it to recover the player’s reaction. In *Colorful Recolor*, Flash got a key detail backwards.

**[Flash’s answer without the review](research/companion/findings.md#when-a-specific-players-experience-matters)**

> “The player used the undo function to step back and correct the wrong input instead of restarting the long puzzle.”

**[FunAtlas’s summary of the review](docs/demo/decisions.md#undo)**

> “One player considered the lack of undo a serious problem when a wrong input required restarting a long puzzle.”

We repeated the comparison across 120 games, one question per game. Two automated grading prompts had to agree that the answer matched the recorded reaction. Flash had no web access.

| What Flash received | Matching answers |
| --- | ---: |
| The question alone | 16 / 120 |
| The question and results from keyword search (BM25) | 120 / 120 |
| The question and results from FunAtlas | 120 / 120 |
| The question and FunAtlas results after removing the original review | 8 / 120 |

Both search methods retrieved the matching record on every question. This measured how well Flash recovered a known reaction. A [separate test of design advice](research/companion/findings.md#b-recommend-a-change-to-a-new-design) found no reliable improvement.

[Read the comparison](research/companion/findings.md#when-a-specific-players-experience-matters) · [Check the scores](research/companion/player-results.json) · [Browse 480 cases offline](docs/demo/FunAtlas-Experiments.zip?raw=1) · [Verify the results](research/companion/validation.md)

</details>

[Earlier studies](STUDIO.md) · [Wikipedia credits](docs/v04/wiki-notice.md) · [The teapot](brand/README.md)

No project license has been selected. Third-party materials retain their own terms.
