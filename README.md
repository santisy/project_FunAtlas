<p>
<picture>
  <source media="(max-width: 600px)" srcset="brand/cover-small.png">
  <img src="brand/cover.png" width="1060" alt="FunAtlas — Game design references for AI agents. A player points at the enemy die to choose its attack.">
</picture>
</p>

**What happened when another game tried your idea?** FunAtlas lets your coding agent look up player feedback and design changes across **4,912 games**, then [playtest your turn-based prototype](#play-the-demo).

## Should players choose the enemy’s attack?

In [*Dicefolk*](docs/demo/decisions.md#enemy-turns), one player enjoyed planning both sides of a fight. Another quit immediately when they realized they had to order an attack on their own team.

<details>
<summary><strong>What if you chose which attack to block?</strong></summary>

An enemy can bite or sting. In one version, you pick which attack hits you. In the other, you pick which attack to block. The possible hits are identical.

Ask players to predict the hit, then offer another fight. If they understand both versions but prefer one, ask what felt different.

This is a proposed playtest. [Check the two player reports and try the prompt.](docs/demo/decisions.md#enemy-turns)

</details>

**[Pick a prompt for your game →](docs/demo/decisions.md)** Try hints, undo, deck variety or five more examples. No setup needed.

## Connect a local agent

With the FunAtlas MCP server, your agent can search **19,329 notes**, challenge a weak comparison and [revisit a decision](scripts/companion/README.md#remember-a-private-design-decision) after a playtest. Local search needs no API key.

<details>
<summary><strong>Set up Codex CLI on Linux</strong></summary>

With [uv](https://docs.astral.sh/uv/) and Python 3.13, run these commands once. They register FunAtlas for your Codex sessions.

```sh
git clone --depth 1 https://github.com/santisy/project_FunAtlas.git
cd project_FunAtlas
uv sync --frozen
codex mcp add funatlas -- uv --directory "$PWD" \
  run --offline --frozen python -m scripts.companion
```

Start a new Codex session in your game project. To remove the registration, run `codex mcp remove funatlas`.

</details>

<details>
<summary><strong>Use another MCP client</strong></summary>

After cloning, run `uv sync --frozen`. Use the [project configuration](.mcp.json) from this checkout or [set an absolute path](scripts/companion/README.md#configure-mcp-over-stdio) to call FunAtlas from a different folder.

</details>

<details>
<summary><strong>Search from a terminal without an agent</strong></summary>

From the checkout, run `make try` to compare two reactions to automatic planting in *Rusty's Retirement*. To look up the opening example, run the following command.

```sh
uv run --frozen python -m scripts.companion.ask \
  "Should the player control both sides in battle?" \
  --app 1996430 --terms "controlling enemy turns dice"
```

The client returns dated notes, their limits and a general test for the topic. Your agent decides whether the test fits.

</details>

Once connected, try this in your game project.

> Use FunAtlas to review the first choice in my game. Find a similar choice in another game and cite a player’s experience. Where does the comparison break down? Suggest one small playtest. Leave the code untouched.

<details>
<summary><strong>See what changed when a maker challenged a reference</strong></summary>

A *Rusty's Retirement* player used automatic planting to focus on planning. The first draft suggested a crop rotation. The maker pointed out that their game had one field and every crop ripened together. The review said nothing about those conditions.

FunAtlas set that review aside. With the constraint restated, the second draft suggested choosing the next crop once per harvest. It cited none of the remaining notes. That idea still needs testing. [Read the exchange and its limits.](research/companion/engine.md#a-real-two-turn-check)

</details>

## Play the demo

**Can you tell which agent used FunAtlas?** Two agents built *Honey Hop* from the same brief and art. Fill the jar in three visits. Play both versions, then vote to see their prompts, decisions and tool calls side by side.

[![Honey Hop offers a choice of three flowers.](docs/demo/honey-hop.png)](docs/demo/FunAtlas-Honey-Hop.zip?raw=1)

[Download Honey Hop](docs/demo/FunAtlas-Honey-Hop.zip?raw=1) and open the HTML file inside, or [run it locally](scripts/companion/demo/README.md) with `make demo`.

After playing, [replay a loss](docs/demo/FunAtlas-Playtest.zip?raw=1) to see the last move that could still win. To check your own deterministic turn-based game, [add a browser adapter](scripts/companion/README.md#playtest-a-build).

## What's in the data

[Export the dataset](scripts/publication/README.md) with `make dataset` for Parquet or `make reference-data` for JSON Lines. Player reports, patch notes and rules stay separate.

<details>
<summary><strong>How many notes does each game have?</strong></summary>

The catalog covers 7,300 games in six groups. Of 981,295 Steam reviews archived after deduplication within each game, 545,678 were in scope. Documents can contribute zero, one or several notes.

<picture>
  <source media="(max-width: 600px)" srcset="docs/demo/sources-small.svg">
  <img src="docs/demo/sources.svg" alt="The library contains 16,355 Steam review notes, 2,307 announced changes, 205 discussion notes and 462 rules from Wikipedia.">
</picture>

The 4,573 games with Steam review notes have a median of two each. Of those games, 1,836 have just one. [Check coverage and source limits.](research/companion/quality.md)

</details>

<details>
<summary><strong>What did a model miss without the library?</strong></summary>

DeepSeek Flash said a *Colorful Recolor* player used undo. The player had complained that undo was missing. [Inspect the case.](docs/demo/decisions.md#undo)

Given a game and a situation, Flash matched 16 of 120 recorded reactions alone and 120 with either plain search or FunAtlas. These questions had known answers. The broader test found no reliable improvement in design advice.

[Read the study](research/companion/findings.md) · [Browse 480 cases offline](docs/demo/FunAtlas-Experiments.zip?raw=1) · [Verify the results](research/companion/validation.md)

</details>

[Earlier studies](STUDIO.md) · [Wikipedia credits](docs/v04/wiki-notice.md) · [The teapot](brand/README.md)

No project license has been selected. Third-party materials retain their own terms.
