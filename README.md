<p>
<picture>
  <source media="(max-width: 600px)" srcset="brand/cover-small.png">
  <img src="brand/cover.png" width="1060" alt="FunAtlas — Game design references for AI agents. A player points at the enemy die to choose its attack.">
</picture>
</p>

**Our agents could design and build playable games. The next challenge is judging those games from a player’s perspective.**

We built a search engine for **19,329 design notes from 4,912 games** and a browser playtester. Then we tested how AI agents find mechanics, build games and decide what to improve.

[**Play three one-minute games**](https://funatlas-night.savoryminnow64.chatgpt.site/play/) · [Explore the studies](research/README.md) · [Connect an agent](#connect-a-local-agent)

## What we learned

**Agents could invent workable mechanics on their own.** With web search available, adding specialized game databases [didn’t consistently improve design advice](research/agent-search/README.md). The clearest benefit of a library was [finding out how individual players reacted to a mechanic](research/companion/findings.md#when-a-specific-players-experience-matters).

**Dividing work among agents can create information bottlenecks.** [Written handoffs](research/night-delivery/README.md#the-visual-designer-never-saw-the-game) can lose the details that made an interaction satisfying. Even a reviewer with a [producer persona](research/night-delivery/README.md#what-a-producer-can-miss) can inherit the programmer’s assumptions about what a new player will understand.

**We’d prioritize better playtesting and evaluation.** Agents who saw [how the game responded to an input over time](research/night-delivery/vision/README.md) could explain an interaction others missed in sparse screenshots. Can that evidence also help agents predict what players will notice and want to try again?

## Play the demo

One brief, three ways to build a game. A solo agent, a programmer supervised by a producer persona and a four-agent team each made a physics game about night deliveries.

<a href="https://funatlas-night.savoryminnow64.chatgpt.site/play/">
<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="research/night-delivery/throws.png">
  <img width="900" src="research/night-delivery/throws.gif" alt="Three playable games. A parcel banks off a wall, another springs off an awning, and a third reaches a cat's window on a second attempt.">
</picture>
</a>

[**Play Night Delivery**](https://funatlas-night.savoryminnow64.chatgpt.site/play/) in random order. Drag back and release to throw. Then [compare the nine builds](https://funatlas-night.savoryminnow64.chatgpt.site/#records) to see what each team changed after playing.

<details>
<summary><strong>Play Honey Hop offline</strong></summary>

**Can you tell which agent used FunAtlas?** Two agents built *Honey Hop* from the same brief and art. Fill the jar in three visits, then vote to reveal their prompts, decisions and tool calls.

[![Honey Hop. Poppy offers two drops, Daisy three and Bluebell four.](docs/demo/honey-hop.png)](docs/demo/FunAtlas-Honey-Hop.zip?raw=1)

[Download Honey Hop](docs/demo/FunAtlas-Honey-Hop.zip?raw=1) · [Replay a loss and a win](docs/demo/FunAtlas-Playtest.zip?raw=1) · [Connect your own turn-based game](scripts/companion/README.md#playtest-a-build)

</details>

## Connect a local agent

Local search uses SQLite and needs no API key. [Try one of eight design questions](docs/demo/decisions.md) or [connect via MCP](scripts/companion/README.md).

> Use FunAtlas to find two players who disagree about controlling enemy turns in Dicefolk. Explain the trade-off and suggest a playtest for my game.

<details>
<summary><strong>See the two player reports and a possible playtest</strong></summary>

In *Dicefolk*, players choose how both teams use their dice. [Two Steam reviews](docs/demo/decisions.md#enemy-turns) describe opposite reactions. One player enjoyed planning both turns. Another quit when they realized they had to order attacks against their own team.

Give an enemy two attacks, a bite and a sting. In one version, the player picks which attack the enemy uses. In the other, the player blocks one attack and takes the other. The possible hits stay the same.

Ask players to predict which hit they’ll take, then offer another fight. If they understand both versions but prefer one, ask what felt different. This is our proposed test.

</details>

<details>
<summary><strong>Install with Codex CLI on Linux</strong></summary>

With [uv](https://docs.astral.sh/uv/) and Python 3.13, run the following commands.

```sh
git clone --depth 1 https://github.com/santisy/project_FunAtlas.git
cd project_FunAtlas
uv sync --frozen
codex mcp add funatlas -- uv --directory "$PWD" \
  run --offline --frozen python -m scripts.companion
```

Keep the checkout in place. Start a fresh Codex session in your game project and try the prompt above.

[Remember project decisions](scripts/companion/README.md#remember-a-private-design-decision) · [Configure another client](scripts/companion/README.md#configure-mcp-over-stdio) · [Try a terminal search](scripts/companion/README.md#try-a-question-in-a-terminal)

To remove the registration, run `codex mcp remove funatlas`.

</details>

## What's in the data

[Export the dataset](scripts/publication/README.md) · [Check source coverage](research/companion/quality.md) · [Reproduce the earlier studies](research/companion/validation.md)

<details>
<summary><strong>How many games have player reports?</strong></summary>

The catalog covers 7,300 games. The archive contains 981,295 Steam reviews after deduplication within each game. Of these, 545,678 were in scope for this edition. The public library includes 16,355 Steam review notes across 4,573 games, alongside announcements, discussions and rules.

<picture>
  <source media="(max-width: 600px)" srcset="docs/demo/sources-small.svg">
  <img src="docs/demo/sources.svg" alt="16,355 player review notes, 2,307 developer announcements, 205 discussion notes and 462 rules.">
</picture>

[Browse 480 earlier assignments](docs/demo/FunAtlas-Experiments.zip?raw=1) · [How the search works](research/companion/engine.md)

</details>

[Studio archive](STUDIO.md) · [Wikipedia credits](docs/v04/wiki-notice.md) · [The teapot](brand/README.md)

No project license has been selected. Third-party materials retain their own terms.
