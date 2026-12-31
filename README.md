<p>
<picture>
  <source media="(max-width: 600px)" srcset="brand/cover-small.png">
  <img src="brand/cover.png" width="1060" alt="FunAtlas — Game design references for AI agents. A player points at the enemy die to choose its attack.">
</picture>
</p>

We built a search engine for **19,329 notes from 4,912 games** and a browser playtester that lets AI agents replay the same moves after a design change.

**An agent found a shortcut by playing its own game.** In *Night Delivery*, it delivered parcels to six different balconies without changing its aim.

[**Play three one-minute games →**](https://funatlas-night.savoryminnow64.chatgpt.site/play/) · [Explore the research](research/README.md) · [Connect your agent](#connect-a-local-agent)

## Play the demo

We asked for a one-handed physics game about night deliveries. A solo agent, a pair and a team of four all chose the same way to play. Drag back and release to throw.

<a href="https://funatlas-night.savoryminnow64.chatgpt.site/play/">
<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="research/night-delivery/throws.png">
  <img width="900" src="research/night-delivery/throws.gif" alt="Three playable games. A parcel banks off a wall, another springs off an awning, and a third reaches a cat's window on a second attempt.">
</picture>
</a>

To close the shortcut in the middle game, the team hung a sign above the fifth balcony. We replayed the six throws. Four parcels arrived and two hit the sign. A lower throw still worked. [See the before and after](research/night-delivery/README.md#six-deliveries-with-the-same-throw).

[**Play Night Delivery →**](https://funatlas-night.savoryminnow64.chatgpt.site/play/) Select **开始盲玩** to start. The games are in Chinese.

<details>
<summary><strong>Play Honey Hop in English, offline</strong></summary>

**Can you tell which agent used FunAtlas?** Two agents built *Honey Hop* from the same brief and art. Fill the jar in three visits, then vote to reveal their prompts, decisions and tool calls.

[![Honey Hop. Poppy offers two drops, Daisy three and Bluebell four.](docs/demo/honey-hop.png)](docs/demo/FunAtlas-Honey-Hop.zip?raw=1)

[Download Honey Hop](docs/demo/FunAtlas-Honey-Hop.zip?raw=1) · [Replay a loss and a win](docs/demo/FunAtlas-Playtest.zip?raw=1) · [Connect your own turn-based game](scripts/companion/README.md#playtest-a-build)

</details>

## What we learned

**Feedback got lost between agents.** In the four-agent team, the programmer received 65 screenshots. The team passed only text between roles. The visual designer never opened the game. [Follow the handoffs](research/night-delivery/README.md#the-visual-designer-never-saw-the-game).

**A 90-millisecond bounce was easy to miss.** Every agent in our pilot saw the parcel arrive. Only the agents shown the moment of contact recognized that it bounced off an awning. [Compare the frames](research/night-delivery/vision/README.md).

**Search corrected a mistaken assumption.** A model guessed a player had used undo. [The player actually complained](research/companion/findings.md#which-claim-survives-the-comparisons) that undo was missing. For open-ended design advice, we found [no clear advantage over web search alone](research/agent-search/README.md).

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
