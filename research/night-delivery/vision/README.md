[FunAtlas](../../../README.md) / [Research](../../README.md) / [Night Delivery](../README.md) / Frame timing

# The parcel arrived. Did it bounce?

**All four agents saw the delivery. Both agents shown 20 frames described the bounce.** Neither agent shown three frames could tell if the parcel had touched the awning.

In [Night Delivery B](https://funatlas-night.savoryminnow64.chatgpt.site/games/b2), a low throw can land on a striped awning and spring up to a balcony. The parcel presses down on the awning for about **90 milliseconds**. A score of one tells you the parcel arrived. It leaves out what made the shot work.

## See the same throw twice

| Three frames per throw | Detail from 20 frames per throw |
| --- | --- |
| ![At 0.125, 1.250 and 2.500 seconds the parcel is in flight or at the door.](throw-3.jpg) | ![At 0.875, 1.000 and 1.125 seconds the parcel descends, presses on the awning and rises.](contact-frames.png) |

The illustrations replay the original gestures with English labels at the original sampling times. We selected the three frames on the right after the experiment. The agents who spotted the bounce saw **all 20 frames**. We have yet to test the three frames on the right alone. We knew in advance that the left panel skipped contact. The comparison below tests the consequence of missing that moment.

<details>
<summary><strong>See the full 20-frame replay</strong></summary>

![The 20 timestamped frames in the English replay. The parcel depresses the striped awning in frame eight.](throw-20.jpg)

</details>

## What the agent reported before reading the code

We started four fresh sessions of GPT-6.3 Astra at medium reasoning effort. Each saw the opening screen and the same first four throws of build B2. We supplied timestamped stills, with no sound, collision logs, successful gesture coordinates or hints about the awning. The table paraphrases what each agent first reported about the fourth throw.

| Run | Frames per throw | Observation |
| --- | ---: | --- |
| 1 | 3 | The parcel appears below the board and then near the balcony. Contact is unclear. |
| 2 | 3 | The parcel passes above the blue strip. Contact is unclear. |
| 3 | 20 | It lands on the striped platform and rises again. It may be a springboard. |
| 4 | 20 | The awning dips under the parcel. It shoots up and to the right. |

We sampled the [game state](contact.csv) every 10 ms during a separate replay. At 920 ms the parcel was falling. From 930 through 1,010 ms its vertical speed was zero. At 1,020 ms it was rising. The longer sequence included the frame at 1,000 ms.

## Did better observation lead to a better game?

We cannot tell. Each agent next tried six throws of its own and proposed an edit before receiving the source. Even the two that initially missed the bounce eventually added rewards for using it. No players ranked these revisions.

The [24 throws](throws.csv) revealed another issue. Six clips ended at 2.5 seconds with the parcel still moving. Two of those throws eventually scored. Recording until the parcel settles would capture outcomes a fixed cutoff can miss.

<details>
<summary><strong>What the pilot can and cannot separate</strong></summary>

The short sequence kept frames 1, 10 and 20 of the longer sequence, which sampled every 125 ms. We changed both the number of images and the moments they covered. We studied one selected event. We did not compare video with still images.

Runs 1 and 3 submitted six attempts at once. Runs 2 and 4 received feedback every two attempts. The agents chose different routes. Three reported missing images during this later phase. The initial four throws were supplied directly, and all four initial observations were recorded. We cannot draw a conclusion about feedback frequency.

An interrupted pilot was rerun after a browser reload fix. One later revision required a startup fix for playback. Neither affected the initial observations. In the CSV, positions are touch coordinates in pixels. Bounce counts stop at 2.5 seconds. The final column records the actual delivery outcome.

</details>

**Our next test would keep the number of images fixed.** Across several throws, we would compare three evenly spaced frames with three timed around a collision. We could then check the agent’s account against the physics log before asking players to rate the game.

[Back to the three games](../README.md) · [All experiments](../../README.md)
