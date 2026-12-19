# Try FunAtlas without installing it

Start with [eight design prompts](decisions.md) you can paste into your coding agent. Each includes player feedback and a test you can try in your game.

To try a demo, download a ZIP, extract it and open the HTML file in a current browser. Each page works offline. The first two files include English text and controls. The game includes its own typeface, artwork and font notice. All three pages work without an API key or a model.

| Download | What to try |
| --- | --- |
| [Honey Hop](FunAtlas-Honey-Hop.zip?raw=1) | Practice one visit. Finish one round of each version. Vote to see the makers’ two conversations. Votes in this file stay on your device. |
| [Experiments](FunAtlas-Experiments.zip?raw=1) | Inspect 480 assignments in four studies. In **Player accounts**, search for `puzzle-13`. Compare the model alone and the run with the matching document removed. In **Design advice**, look at both judging orders. |
| [Playtest report](FunAtlas-Playtest.zip?raw=1) | **Spoilers.** Compare one losing route with a winning alternative. This archive also contains the structured [browser report](playtest.json). |

For server-side voting on a private machine, use [the loopback server](../../scripts/companion/demo/README.md). To playtest a different build, use the [browser adapter](../../scripts/companion/README.md#playtest-a-build). A mechanical replay checks controls and consequences. The player supplies the opinion.

## Read the data graphic

The first column counts the original material in scope for the 15 December collection. A source may contribute no notes, one note or several notes. The bars compare the number of usable notes across sources. They do not measure the percentage of records kept.

| Source | Documents in scope | Reference notes |
| --- | ---: | ---: |
| Steam reviews | 545,678 | 16,355 |
| Steam announcements | 100,022 | 2,307 |
| Public discussions | 2,740 | 205 |
| Wikipedia | 266 | 462 |

[Source counts and screening](../v05/overview.md) · [Which notes can be cited](../../research/companion/quality.md) · [Counts by game group](../../research/companion/census.json)

## Verify local copies

The first command rebuilds every page in memory, opens the downloaded archives and verifies all file names and contents. The second checks both widths of the chart against the source counts and release edition. These commands make no model requests.

```sh
uv run --frozen python -m scripts.publication.downloads
uv run --frozen python -m scripts.publication.figure
```

To regenerate the ZIP files or charts, add `--write` to the corresponding command. Compressed bytes can depend on the local zlib version. To repeat the original browser observation, follow the [example run](../../scripts/companion/README.md#playtest-a-build) and compare the generated `report.json` to the archived file. The [verification record](../../research/companion/validation.md) describes the browser distribution, limits and results.
