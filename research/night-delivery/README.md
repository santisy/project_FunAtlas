[FunAtlas](../../README.md) / [Research](../README.md) / Night Delivery

# Three games from the same brief

**Giving an agent a role changes what it gets to see.** One producer tested a shot after learning the solution. One visual designer never saw the game. Both cases show how a team can playtest repeatedly and still miss information a designer needs.

[**Play in random order**](https://funatlas-night.savoryminnow64.chatgpt.site/play/) · [See all nine builds and the production logs](https://funatlas-night.savoryminnow64.chatgpt.site/#records)

Select **Start playing**. Drag back and release to throw. Use **Next** to switch games. To judge without knowing who made each game, play before reading on.

The playable builds, recordings and production notes are in English. We translated the interface after the experiment and replayed the same gestures. The rules, scores and physics are unchanged.

## Six deliveries with the same throw

In [B · Balcony Toss](https://funatlas-night.savoryminnow64.chatgpt.site/games/b3), a programmer worked with an agent acting as a producer. The producer sent six parcels to six balconies without changing its aim. Why look at the next balcony if the same throw always works?

The producer asked for a shop sign above the fifth balcony. The coding agent added it. We replayed the same six gestures on both builds.

| Build | Throws 1–4 | Throw 5 | Throw 6 |
| --- | --- | --- | --- |
| [Before](https://funatlas-night.savoryminnow64.chatgpt.site/games/b2) | All in | In | In |
| [After](https://funatlas-night.savoryminnow64.chatgpt.site/games/b3) | All in | Hit sign | Hit sign |

Both misses happened at balcony five. In a separate run, a lower throw reached it. The sign forced a change of aim while keeping the delivery possible.

[Inspect the change](https://funatlas-night.savoryminnow64.chatgpt.site/#case-b) · [Check the recorded states](replays.csv)

## What the other teams noticed

**[A · Rooftop Rush · One agent](https://funatlas-night.savoryminnow64.chatgpt.site/games/a3)** — A risky bounce off the wall earned the same 100 points as a direct hit. After the agent changed the scoring, the same bank shot earned 150. A rooftop cat now jumps on delivery. The end screen replays a throw in slow motion. [See the scoring change](https://funatlas-night.savoryminnow64.chatgpt.site/#case-a).

**[C · Moonlit Mail · Four roles](https://funatlas-night.savoryminnow64.chatgpt.site/games/c3)** — The playtester released a parcel just before time ran out. The game counted the throw but ended before the parcel landed. The programmer blocked further throws at zero and let the last parcel settle. Replaying the two throws now scored one delivery instead of zero. [See the timing change](https://funatlas-night.savoryminnow64.chatgpt.site/#case-c).

## What a producer can miss

In [Balcony Toss](https://funatlas-night.savoryminnow64.chatgpt.site/#case-b), the programmer passed the producer the coordinates for a successful bounce. The producer released one pixel away on each axis, reproduced the shot and judged the visual cue clear. That test established that the bounce worked. A first-time player would have to discover the shot without those instructions.

## The visual designer never saw the game

Team C ran 41 browser playtests. Across the three rounds, the programmer [received 65 screenshots](roles.csv). The visual designer received **zero**. That agent checked the source five times and never opened the game.

The playtester praised the moment when a parcel nearly missed, clipped the rim and bounced in. The handoff preserved a request to show the path of a failed throw but omitted what the playtester had enjoyed. The designer later chose to reserve the bank shot message for deliberate rebounds. We know the observation was lost. We cannot tell whether including it would have changed that decision.

Our workflow scheduled art direction before coding. Roles passed text summaries between sessions, and no one asked the designer to review the finished build. In A and B the agent making visual decisions had already seen the game in the same session.

We would add a visual review after each build. Whether that would improve the game is still open. [Inspect the handoffs](https://funatlas-night.savoryminnow64.chatgpt.site/#case-c).

## Did a producer make the game more fun?

One player preferred A for its changing targets, impact feedback and cat. They found B easy and missed a feature we could reproduce in the browser. At balcony four, a low throw could bounce off an awning and still reach the door.

That gap led to [a second experiment](vision/README.md). Could an agent watching a successful throw tell **how** the parcel got there?

A single player and one game per team cannot establish a winner. B also changed two things at once. It added a supervisor and gave that agent a named producer persona. We cannot separate their effects.

<details>
<summary><strong>The brief, roles and budgets</strong></summary>

Each team received the same brief. Here is our English translation.

> I want a physics game about making deliveries at night, something I can play one-handed while waiting for the bus. A round should take about a minute. I want to understand how to play just by watching things move and collide. At the end I want to think, “What if I'd done that one thing differently?” and try again. You decide what I deliver, where it goes and how it gets there.

Every role used GPT-6.3 Astra at medium reasoning effort. The teams started separately, with no access to each other's work. Only the lead agent edited code.

| Game | Roles | Browser calls that returned results |
| --- | --- | ---: |
| A | One agent handled everything | 24 |
| B | Lead agent and an independent producer | 39 |
| C | Game designer, visual designer, programmer and playtester | 41 |

The [role log](roles.csv) counts completed browser calls, returned screenshots and source views per round. The programmer is the lead agent in all three teams. In A, that agent also handled design and testing.

The supervisor was prompted to act as Raine Mäki, a producer on *Angry Birds*. We supplied no interviews or design examples. The person named in the prompt did not participate.

Each team made a prototype, a revision and a final build. Each round allowed 30 minutes and 72 tool calls shared across roles, including up to 22 browser calls. Playtesting was required. In round three, one browser call each for B and C was interrupted. Both teams resumed from saved code and handoff notes. The homepage clips are silent highlights with playback speeds adjusted to line up the three games.

</details>

<details>
<summary><strong>Replay inputs and how to read the CSV</strong></summary>

We used a 390 × 780 touch viewport and seed 17. Coordinates are pixels from the top left. The [CSV](replays.csv) has one row per recorded state. Counts accumulate within a build. A blank cell means the game did not report the field at that point.

- **A-bank** — Drag from (246, 594) to (158, 694) over 280 ms. Check the score after 2.1 seconds.
- **B-sign** — Drag from (103, 580) to (82, 699) over 300 ms. Wait 3.5 seconds. Repeat six times in total. The separate lower throw ended at (75, 683).
- **B-low** — From the same start, release at (73, 686), (77, 693), (74, 680) and (88, 664). Each drag takes 300 ms. Wait 3.3 seconds between throws. Check the fourth throw after 1.35 seconds and again 2.3 seconds later. The first build misses. Both later builds bounce and score.
- **C-buzzer** — Drag from (200, 500) to (200, 530), wait 59.2 seconds, then drag from the same start to (222, 594). Each drag takes 180 ms. Compare the second-round draft (`candidate2`) with the corrected build (`v2`) and final build (`v3`).

</details>

[Next · What the agent could see](vision/README.md) · [Back to the experiments](../README.md)
