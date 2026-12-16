# Can a design agent trust these discussion notes?

**131 of 195 notes passed every check (67.2%).** The review held 64 notes and kept every failure in the denominator. Of the original 65 titles, 53 have at least one passing note. No replacement posts were selected.

The reviewer found **193** statements specific enough for a design question and **144** that preserved the source's meaning. Of the **142** that met both criteria, **11** failed because of an attached field. Retrieval by a wrong mechanic, stance or type could therefore surface a misleading example even when the prose reads well.

[Registered plan](discussion-plan.md) · [Scoring rules](community.md#scoring-before-release) · [Frozen sample](../../eval/v04/field/discussion-sample.json) · [Decisions and reasons](../../eval/v04/field/discussion-review.tsv)

## Where information was lost

Each number below counts data rows from one, excluding the header. The examples summarize editorial decisions.

| Rows | Decision | Consequence for a designer |
| --- | --- | --- |
| 27 and 31 | Hold 27, pass 31 | Both describe a problem that stopped occurring. Only the second summary preserves the update. A designer investigating recurrence needs that distinction. |
| 35 | Hold | A cross-browser difference is useful for reproducing an input problem, but its reported demo context has disappeared. |
| 68 and 112 | Hold 68, pass 112 | A proposed allocation rule was filed as observed play. In the second case a real input barrier is reported and a keyboard alternative stays a request. |
| 137 | Hold | Slow recovery after buying everything does not establish that any purchase specifically affected recovery speed. Filtering by that inferred mechanic would mislead. |
| 152 and 187 | Hold | The players discussed possible outcomes. Their structured response fields presented the outcomes without preserving the hypothetical context. |

The most frequent problems were missing or altered scope (31) and lost nuance (25). A statement could fail both. Across the three main checks, 46 notes failed only fidelity, 11 only attachment support, one only usefulness and six more than one check.

## Complete screened set

The unit is one evidence window for one post. All 195 posts came from itch.io project discussions associated with a Steam AppID. The project link identifies the game. It cannot identify a particular playable build. Source timestamps range from 2016-10-21 to 2026-12-07 UTC. The earliest passing post is dated 2020-04-01.

The sample contains 195 distinct source digests across 193 project threads. Forty-three titles occur more than once, and the largest contributes 17 notes. The 131 passing notes span 129 threads. Of the 53 retained titles, 21 have a single passing note. The screening stages and earlier holds determined eligibility before this review. These numbers cannot measure the proportion of useful posts on the site.

The first table groups the same records by their catalog discovery group. The second uses the source project's version marker. Counts in the three middle outcome columns are independent checks. A pass requires all of them and the version and privacy checks.

| Discovery group | Titles before → after | Reviewed | Faithful | Useful | Attachments supported | Passed | Held |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Arcade | 3 → 2 | 7 | 6 | 6 | 6 | 4 | 3 |
| Idle | 54 → 44 | 162 | 114 | 162 | 149 | 106 | 56 |
| Management | 1 → 1 | 4 | 4 | 4 | 4 | 4 | 0 |
| Puzzle | 7 → 6 | 22 | 20 | 21 | 19 | 17 | 5 |
| Tabletop | 0 → 0 | 0 | — | — | — | — | — |
| **All** | **65 → 53** | **195** | **144** | **193** | **178** | **131** | **64** |

| Project marker | Titles before → after | Reviewed | Faithful | Useful | Attachments supported | Passed | Held |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Demo or prototype | 40 → 35 | 110 | 79 | 109 | 101 | 73 | 37 |
| Unverified | 25 → 18 | 85 | 65 | 84 | 77 | 58 | 27 |

A project marker alone cannot identify a player's build. Separately, 154 posts carry the caveat that they predate the listed Steam release, of which 102 passed. The reviewer counted a missing explicit demo restriction under statement scope. The separate version check looks for invented versions, claims of a fix or transfer to a released build. It found no such direct assertion. No published field exposed a personal identifier or solicitation in this review.

## Field checks

Each row received an independent decision on every applicable field. A faithful statement needs support for the described event or view, its scope and quantities, the right subject, and preserved uncertainty and qualifications. A useful statement identifies a specific rule, decision, behavior or constraint to investigate. A record with any failed field is held.

| Field | Assessed | Supported | Failed | Inapplicable |
| --- | ---: | ---: | ---: | ---: |
| Statement support | 195 | 190 | 5 | 0 |
| Scope and quantities | 195 | 164 | 31 | 0 |
| Subject | 195 | 194 | 1 | 0 |
| Nuance and uncertainty | 195 | 170 | 25 | 0 |
| Design usefulness | 195 | 193 | 2 | 0 |
| Mechanic | 195 | 192 | 3 | 0 |
| Condition | 5 | 5 | 0 | 190 |
| Response | 36 | 33 | 3 | 159 |
| Stance | 98 | 93 | 5 | 97 |
| Record type | 195 | 188 | 7 | 0 |
| Topic | 195 | 194 | 1 | 0 |
| Version | 195 | 195 | 0 | 0 |
| Privacy | 195 | 195 | 0 | 0 |

Only the supplied attachments count toward field-level support. An absent condition or response and an unassessed stance receive no credit. The statement still has to preserve material conditions even when the structured condition field is absent. A report needs an observed event, a reaction needs an evaluation and an attribution needs the writer's proposed explanation. An opinion about the project alone cannot establish a stance on an individual rule.

| Group | Supported / supplied conditions | Supported / supplied responses | Supported / assessed stances |
| --- | ---: | ---: | ---: |
| Arcade | — | — | 5 / 6 |
| Idle | 4 / 4 | 27 / 30 | 78 / 82 |
| Management | — | 1 / 1 | 4 / 4 |
| Puzzle | 1 / 1 | 5 / 5 | 6 / 6 |
| Tabletop | — | — | — |

## Procedure and reproducibility

On 2026-12-15, one assistant separate from the collector, hosted extractor and main precision assessor read all 195 original windows in evidence-key order. The assistant had previously assessed catalog descriptions. The first pass included the project identity, group, timestamp, build marker and text. It recorded the operation, consequence, appraisal and limits for each window. The first-reading digest was sent to the coordinator before opening the proposed annotations. The second pass compared each proposal with the corresponding window and first reading. No additional inference service, external search or generated scoring rules were used to assign grades. Scripts checked file integrity, applicability, ordering and counts.

The reviewer recomputed all 195 UTF-8 window digests and checked byte lengths, bounds, source references and metadata against the supplied records. For 69 windows covering the entire recorded source, the whole-source digest was also recomputed. For 126 partial windows the whole-source digest was matched across records. The reviewer did not retrieve the rest of those posts. Source text, first readings and proposed annotations stay private.

| Artifact | SHA-256 |
| --- | --- |
| Registered plan | `300a877d9fc5920d575525e8ba5b8c49a7dcd92a50e6db2b88e2d3c694e6f0fa` |
| Source windows, private | `2e2bbc0ee9766c6317ee10bd41381bf47cc9aa0604e46e2950fae66d27b3e886` |
| First reading, private | `9092f8dc54e44017333926681c26a69c6627f7aca7bcddaca9f4448516149e48` |
| Proposed observations, private | `06bc2ceb00b02cdb598dffe3c7f3e1b9f28c04ee7c0559611c131060d367dbd0` |
| Public sample | `2f9bb0f196f117fb34106c69f5765acc97cbe2a2320262d8e4c125a75228aa07` |
| Public decisions | `2d321298a14a41cd2357da0425e272fd07668b3879b9b5a377803dbd8078276f` |

The local candidate check exited successfully and returned 195 reviewed records, 131 passes and 64 holds. Repeating this comparison requires the matching private candidate. The public sample and decisions allow readers to recount all outcomes.

```sh
python -m scripts.studio.field.discussion_audit --candidate .cache/v04/wave2-screened
```

## Limits

The study measures one assistant's reading of screened project discussions with a publisher link. There was no human annotation, independent second grader or gameplay reproduction. Idle games contribute 83.1% of the records. One management title supplies all four of its observations, and no tabletop item reached this assessment. Repeated titles, occasional repeated threads and unavailable surrounding context limit generalization. A passing note can motivate a question or a playtest. It cannot establish how often a problem occurs, whether it persists in today's build, or whether a design change improves enjoyment.
