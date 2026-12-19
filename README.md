<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="brand/funatlas-wordmark-dark.svg">
    <img src="brand/funatlas-wordmark.svg" width="345" alt="FunAtlas">
  </picture>
</p>

**FunAtlas helps AI game makers check a design idea against real games and try it in a playable build.** Ask over MCP, inspect the player accounts behind a suggestion, challenge an assumption and replay the move that led to a loss.

[Play Honey Hop](#play-the-demo) · [Connect an agent](#connect-a-local-agent) · [Explore the data](#whats-in-the-data) · [Read the experiments](research/companion/README.md)

## Try it

Use Linux, [uv](https://docs.astral.sh/uv/), Python 3.13 and Make. The first run installs the locked dependencies. Local search needs no API key, GPU or database service.

```sh
git clone https://github.com/santisy/project_FunAtlas.git
cd project_FunAtlas
make try
```

**What is left to do after planting becomes automatic?** In *Rusty's Retirement*, one player had time to plan. Another could leave the game running until it finished. The example opens a real MCP session and shows both accounts. [See what changed when the maker challenged one.](research/companion/engine.md#a-real-two-turn-check)

## Play the demo

Run `make demo` and open [127.0.0.1:8867](http://127.0.0.1:8867/). Fill the honey jar in three visits. Play both versions and vote to reveal the original prompts, decisions, tool exchanges and replay reports side by side. [How the comparison works](scripts/companion/demo/README.md)

## Connect a local agent

After `uv sync --frozen`, use [the included MCP configuration](.mcp.json) or launch `make mcp` over stdio from this folder. [Codex and other clients](scripts/companion/README.md#configure-mcp-over-stdio) can use an absolute path.

- [Challenge a reference](scripts/companion/README.md#remember-a-private-design-decision) and revisit a decision after a build changes. Project feedback stays private. A shared update needs a source and explicit approval.
- [Playtest a build](scripts/companion/README.md#playtest-a-build) with a small browser adapter for turn-based games. Replay a loss and check whether another move could still win.

## What's in the data

**19,329 reference notes cover 4,912 games across six groups.** The catalog lists 7,300 games. The archive holds 981,295 distinct Steam review texts counted within each game. This edition draws on the first 545,678.

Run `make reference-data` to export JSON Lines, schemas and checksums. The [data guide](research/companion/quality.md) explains the 10 design questions, 176 links, source filters and missing detail. Raw reviews stay out of the export.

## Why keep a library?

A model recalled a *Colorful Recolor* player using undo. The player had complained that undo was missing. On 120 questions about particular player reactions, the model alone matched 16 accounts. Both plain search and FunAtlas supplied evidence for 120 matches. The questions named the game and situation. **Open design advice showed no reliable improvement.** [Read the controls and failures.](research/companion/findings.md)

[Verification](research/companion/validation.md) · [PostgreSQL and earlier studies](STUDIO.md) · [Wikipedia credits](docs/v04/wiki-notice.md) · [The teapot](brand/README.md)

No project license has been selected. Third-party materials retain their own terms.
