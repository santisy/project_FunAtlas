# Try FunAtlas without installing it

Start with [eight example questions](decisions.md). You can paste each suggested prompt into your coding agent. The prompts include paraphrased player feedback. Live searches require a [local installation](../../README.md#connect-a-local-agent).

For an offline demo, download one ZIP, extract it and open its HTML file in a browser. Each page uses saved data. Playing the game or reading a report requires no agent or API key.

| Download | What to try |
| --- | --- |
| [Honey Hop](FunAtlas-Honey-Hop.zip?raw=1) | Collect the exact amount of honey in three visits. Play each version once, then vote to see which agent used FunAtlas and what it asked. Votes in this file stay on your device. |
| [Experiments](FunAtlas-Experiments.zip?raw=1) | Browse 480 assignments across four tasks. Under **Player accounts**, search for `puzzle-13`. Compare the model’s answer to the question alone with its answer after seeing a summary of the review. Under **Design advice**, see whether the judges changed their votes when the answers switched places. |
| [Playtest report](FunAtlas-Playtest.zip?raw=1) | **Spoilers.** This saved *Honey Hop* report shows a loss and a win that differ only on the third move. This archive also contains the structured [browser report](playtest.json). |

To save votes on the host, run the [local game server](../../scripts/companion/demo/README.md). For automatic tests of your own browser game, use the [browser adapter](../../scripts/companion/README.md#playtest-a-build). The game must wait for each move and replay the same way from the same seed. The report checks what the buttons do. Players tell you how the game feels.

## Read the data graphic

In the [data graphic](sources.svg), **Documents in scope** counts inputs to the 15 December 2026 edition. **Reference notes** counts the resulting searchable records. A source may contribute no notes, one note or several notes. The bars compare the number of usable notes across sources. They do not measure the percentage of records kept.

| Source | Documents in scope | Reference notes |
| --- | ---: | ---: |
| Steam reviews | 545,678 | 16,355 |
| Steam announcements | 100,022 | 2,307 |
| Public discussions | 2,740 | 205 |
| Wikipedia | 266 | 462 |

[Source counts and screening](../v05/overview.md) · [Which notes can be cited](../../research/companion/quality.md) · [Counts by game group](../../research/companion/census.json)

## Verify local copies

From the repository root, the first command rebuilds every page in memory and checks the names and contents of the three ZIPs in `docs/demo/`. The second checks both widths of the chart against the source counts and release edition. These commands make no model requests.

```sh
uv run --frozen python -m scripts.publication.downloads
uv run --frozen python -m scripts.publication.figure
```

To regenerate the ZIP files or charts, add `--write` to the corresponding command. Compressed bytes can depend on the local zlib version. To repeat the original browser observation, follow the [example run](../../scripts/companion/README.md#playtest-a-build) and compare the generated `report.json` to the archived file. The [verification record](../../research/companion/validation.md) describes the browser distribution, limits and results.
