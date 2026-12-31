[FunAtlas](../../README.md) / [Research](../README.md) / Agent search

# Does a game library improve design advice?

**We found no clear advantage over web search alone.** Even with full reviews available, the agent queried FunAtlas in just 6 of 48 design conversations. A model judge preferred the conversation with access to FunAtlas in 12 cases. In all 12, the agent had left the library unopened.

## One garden, two ideas

We adapted [a post from Reddit’s game design community](https://www.reddit.com/r/gamedesign/comments/10s1413/looking_for_inspiration_for_plantthemed_location/) into a brief. A platformer already had jumping, dashing and sword attacks. How could the player use plants and water to stay airborne in the garden?

- **Web available.** Wait for a lily pad to sink, then dash across the water under a branch.
- **Web and FunAtlas available.** Cut a flower bud loose, fall with it and spring up as it opens on the water.

The judge picked the bud both times. Neither agent ran a search. You can check the two votes and the tool counts in [D2, run 1](dialogues.csv). The agent came up with the idea on its own.

## We tested two kinds of requests

### A specific decision

We wrote 12 questions, such as whether players should be allowed to undo a word in a daily puzzle. The agent answered each twice per setup. Two independent model reviews checked the trade-off, conditions and proposed playtest. A third resolved disagreements. We checked factual claims separately. Answers had to pass both checks. The last column counts answers with at least one key claim supported by a library record.

| Tools | Passed | Queried library | Used evidence |
| --- | ---: | ---: | ---: |
| Web | 22/24 | — | — |
| Web + FunAtlas index | 23/24 | 10 | 2 |
| Web + GameGene | 21/24 | 6 | 0 |
| Web + Game Design Index | 22/24 | 0 | 0 |

We matched each answer to the web answer for the same question and run. **70 of 72 pairs had the same pass/fail result.** The web baseline left little room for improvement. [These 96 answers](decisions.csv) cover the four web-enabled setups in a larger study of 204 answers.

### An open-ended conversation

We rewrote 24 Reddit posts into Chinese briefs. A script played the creator for three turns. Each setup ran twice per brief, giving 48 conversations per setup and 336 in total. We explained the tools and let the agent decide whether to search. Web search excluded the original posts, specialist databases, encyclopedias and datasets.

For each brief and run, a model compared two conversations with library names, links and tool logs hidden. We reversed the order and asked again. A **win** means the judge chose the option on the left both times. A **loss** means it chose web alone twice. Two ties count as a tie. All other pairs are marked **split**.

| Option | Wins | Losses | Ties | Split |
| --- | ---: | ---: | ---: | ---: |
| Web + FunAtlas with full reviews | 12 | 11 | 2 | 23 |
| Web + FunAtlas index only | 11 | 10 | 5 | 22 |
| Web + GameGene | 9 | 15 | 5 | 19 |
| Web + Game Design Index | 10 | 13 | 5 | 20 |
| Web + SteamGauge | 13 | 11 | 8 | 16 |
| No search | 8 | 12 | 2 | 26 |

[All 288 pairs](dialogues.csv) reuse the same 48 web conversations. The primary comparison was FunAtlas with full reviews against web alone. Nearly half the judgments changed on a second reading. These results leave substantial uncertainty about both benefit and harm.

<details>
<summary><strong>How often did the agent use each library?</strong></summary>

Each row covers 48 conversations. A conversation could include several calls.

| Library | Conversations with a lookup | Calls |
| --- | ---: | ---: |
| FunAtlas with full reviews | 6 | 11 |
| FunAtlas index only | 5 | 8 |
| GameGene | 6 | 17 |
| Game Design Index | 2 | 5 |
| SteamGauge | 2 | 2 |

</details>

## What if we supply the material automatically?

We copied 48 conversation openings and supplied material before the second reply. We compared each continuation with one that received nothing extra.

| Supplied material | Material won | No material won | Tied | Split |
| --- | ---: | ---: | ---: | ---: |
| Three full reviews | 13 | 8 | 6 | 21 |
| Three review notes | 12 | 9 | 4 | 23 |
| Game titles alone | 13 | 6 | 5 | 24 |

The full reviews came from searching review text. The other two rows came from searching notes. The two searches returned completely different top-three lists in 42 of 48 cases. [These 144 comparisons](supplied.csv) cannot isolate the effect of reading the original wording.

<details>
<summary><strong>Model, access and data files</strong></summary>

We ran the studies in December 2026 with GPT-6.3 Astra at medium reasoning effort. Authors and judges used separate sessions of the same model. No human panel rated the proposals.

The decision test allowed 12 minutes per answer. The open-ended test allowed 500 seconds per turn. Both capped tool use at 24 calls and 48,000 returned characters per answer or conversation. The decision test exposed only the FunAtlas index. In the conversation study, we reran all setups after enabling full-text access to 11,302 authorized reviews from 3,716 games. We excluded the superseded run. We repeated 14 interrupted main conversations and six interrupted follow-ups under their original conditions.

Task IDs are local to each study. The vote files record each choice as `option`, `baseline` or `tie`, regardless of display order. Each row includes the first position in vote one. Vote two always swapped positions. Tool columns count calls. The usage tables count conversations or answers with at least one call separately from total calls.

</details>

[See what the agents built](../night-delivery/README.md) · [Earlier retrieval tests](../companion/findings.md)
