# Where FunAtlas fits

Imagine a maker asking whether a short animation should consume the player's turn. A library can locate timed games. A review can suggest what to inspect. A simulation can measure time lost. A person can tell us whether the wait felt tense, confusing or tedious. Those answers have different sources and different failure modes.

FunAtlas connects those steps for an **external game-making agent**. The caller supplies the game and controls its rules. It can ask a question, inspect a precedent, dispute a proposed transfer and authorize a limited playtest. The interesting test is whether new information changes a concrete design decision in a defensible way.

## What existing work already does

These are selected comparisons, checked on 15 December 2026. The figures describe different units and sampling policies. The linked resources document their own results. We have no matched comparison of their effectiveness against FunAtlas.

| Resource | Reported unit and method | Implication for this project |
| --- | --- | --- |
| [GameNet and GameSage](https://dl.digra.org/index.php/dl/article/download/760/760/757) | A latent semantic model of Wikipedia articles for 11,829 games supports browsing and game-idea search. | Finding precedents from a description has a long history. Preserve the article version and the exact scope of a rule used in an answer. |
| [Steam Reviews](https://huggingface.co/datasets/adde023/steam-reviews) | About 113 million Steam reviews in Parquet, derived from a Kaggle collection. | A raw corpus can support broad sampling. Our coverage tables track which games still have evidence after selection. |
| [Game Review Claims](https://huggingface.co/datasets/Aureliolo/game-review-claims) | Three Claude models produced 48,923 claim labels for 25,242 reviews across 69 games. A separate file has 200 human labels from one person. | Distinguish a local reaction from a whole-game vote. A second model check still needs independent evaluation. |
| [SteamLens](https://github.com/arda-basarici/steam-lens) | The project describes model labeling of 135,259 reviews out of 135,260 across 49 games, with human adjudication for its evaluation set. | Separate survey estimates from examples selected for relevance. Our review sample does not measure prevalence. |
| [Open Game Mechanics](https://github.com/Thaelith/open-game-mechanics-dataset) | The v0.2 collection describes 223 mechanics with structured examples. | A shared vocabulary helps search. A cited instance still needs a game, source, condition and limitation. |
| [Game Oracle](https://www.game-oracle.com/help/mcp-server) | Its hosted MCP service documents similarity search, feature lookup, market segments and game reports. | MCP access and similarity alone make weak claims of novelty. We evaluate how an agent handles objections, constraints and observable outcomes. |

The v0.4 field observations come from the [FunAtlas pipeline](collection.md). It does not import the labels, judgments or embeddings from these projects. The [Wikipedia adaptations](wiki.md) have a separate attribution and revision trail. Compare the unit of evidence before comparing totals. A single discussion thread can have several posts, a post can describe multiple actions, and a catalog title can have zero retained observations.

## Close precedents for a maker that takes feedback

The [MDA framework](https://aaai.org/papers/ws04-04-001-mda-a-formal-approach-to-game-design-and-game-research/) distinguishes mechanics, behavior during play and aesthetic experience. For the timer question, the written rule can be precise while the reaction is still unknown. Even an exhaustive enumeration of legal endings cannot tell us how a person experienced the wait.

[CoBG](https://arxiv.org/abs/2606.01976) already uses player reviews to critique and revise board game rulebooks. The authors describe learning from about 2,200 rulebooks and 180,000 reviews, a study with 30 participants and paper playtests. This is a close precedent for review-informed design. FunAtlas studies a different handoff. An external maker sees individual sources and can reject advice after inspecting its own playable build. Our paired runs lack a comparable participant study.

[PlaytestArena and Play2Code](https://aclanthology.org/2026.findings-emnlp.1100/) use GUI agents to evaluate and refine browser games. Their benchmark includes 200 tasks across eight genres. [GameDevBench](https://proceedings.mlr.press/v306/chi26a.html) evaluates agents on 333 development tasks. The two Sky Post comparisons are much smaller. Their purpose is to expose a complete decision record, from shared art and prompts through real tool calls to reachable outcomes. Even a preference in both pairs could reflect the maker's choices, presentation order or chance.

## What to test when the maker disagrees

[LongMemEval](https://arxiv.org/abs/2410.10813) treats updating facts and abstaining as distinct memory abilities. In a design conversation, a correction can invalidate a recommendation while leaving its original citation intact. [RARR](https://aclanthology.org/2023.acl-long.910/) studies revision with attribution. [FActScore](https://aclanthology.org/2023.emnlp-main.741/) checks factual support at the level of individual claims. We use these distinctions to ask narrower questions.

| A maker says | Check | A failure worth preserving |
| --- | --- | --- |
| “The entire turn has to end at 30 seconds.” | [Keep the hard limit](constraints.md) and verify arithmetic on both predicted outcomes. | A plausible suggestion grants extra time or confuses time available with time lost. |
| “That review describes a wish.” | [Inspect the original evidence](quality.md) and separate requested behavior from observed behavior. | A valid source link points to a statement the source never made. |
| “Our prototype behaves differently.” | [Review a project observation](feedback.md) separately from the common [evidence edition](updates.md). | One local game silently changes what other makers see. |
| “Your proposed warning comes too late.” | [Replay the earlier choices](../v03/quick/report.md#check-the-third-decision) and find the last point where the player could still change the outcome. | A correct explanation arrives after every winning route has closed. |

These checks measure evidence handling and executable constraints. A claim about enjoyment needs a separate, adequately designed human study.
