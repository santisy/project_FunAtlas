<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="brand/funatlas-wordmark-dark.svg">
    <img src="brand/funatlas-wordmark.svg" width="345" alt="FunAtlas">
  </picture>
</p>

**FunAtlas gives AI game makers a library of real game examples and a browser playtester.** An agent can check a player’s account, challenge a suggestion and replay the move that lost a round.

[Download Honey Hop](docs/demo/FunAtlas-Honey-Hop.zip?raw=1) · [Browse 480 experiment cases](docs/demo/FunAtlas-Experiments.zip?raw=1) · [View a playtest report](docs/demo/FunAtlas-Playtest.zip?raw=1)

Unzip any [download](docs/demo/README.md) and open the HTML file offline.

## Try it

On Linux, use [uv](https://docs.astral.sh/uv/), Python 3.13 and Make. Local search needs no API key, GPU or database server.

```sh
git clone https://github.com/santisy/project_FunAtlas.git
cd project_FunAtlas
make try
```

**What choices remain after a farm starts planting automatically?** In *Rusty's Retirement*, one player had time to plan. Another could finish by leaving the game running. The command finds both accounts. [See how the maker challenged one.](research/companion/engine.md#a-real-two-turn-check)

## Play the demo

[![Honey Hop opening choices. Poppy gives two drops, Daisy gives three and Bluebell gives four.](docs/demo/honey-hop.png)](docs/demo/FunAtlas-Honey-Hop.zip?raw=1)

Run `make demo` and open [127.0.0.1:8867](http://127.0.0.1:8867/). Two agents got the same brief and artwork. One had FunAtlas. Fill the honey jar in three visits, then switch versions. Vote to see their [prompts, decisions, tool calls and replays](scripts/companion/demo/README.md) side by side.

## Connect a local agent

FunAtlas uses the Model Context Protocol (MCP). Run `uv sync --frozen` once. Use [the included configuration](.mcp.json) or launch `make mcp` over stdio from this folder. [Codex and other clients](scripts/companion/README.md#configure-mcp-over-stdio) can use an absolute path.

- [Challenge a reference](scripts/companion/README.md#remember-a-private-design-decision) and revisit a decision after a build changes. Project feedback stays private. A shared update needs a source and explicit approval.
- [Playtest a build](scripts/companion/README.md#playtest-a-build) with a small browser adapter for turn-based games. Replay a loss and check whether another move could still win.

## What's in the data

**19,329 reference notes cover 4,912 games across six groups.** The catalog lists 7,300 games. Of 981,295 Steam review texts archived after deduplication within each game, 545,678 were in scope for this edition.

<picture>
  <source media="(max-width: 600px)" srcset="docs/demo/sources-small.svg">
  <img src="docs/demo/sources.svg" alt="The library contains 16,355 Steam review notes, 2,307 announced changes, 205 discussion notes and 462 rules from Wikipedia.">
</picture>

Coverage varies. The 4,573 games with Steam review notes have a median of two notes each. Of those games, 1,836 have just one.

Run [`make dataset`](scripts/publication/README.md) for four local Parquet tables or `make reference-data` for the full JSON Lines export. The [data guide](research/companion/quality.md) covers 10 design questions, 176 links and the limits of each source.

## Why keep a library?

DeepSeek Flash said a *Colorful Recolor* player used undo. The player had complained that undo was missing. Given a game and a situation, Flash matched 16 of 120 recorded reactions alone and 120 with either plain search or FunAtlas. **Open design advice showed no reliable improvement.** [Read the controls and failures.](research/companion/findings.md)

[Verification](research/companion/validation.md) · [PostgreSQL and earlier studies](STUDIO.md) · [Wikipedia credits](docs/v04/wiki-notice.md) · [The teapot](brand/README.md)

No project license has been selected. Third-party materials retain their own terms.
