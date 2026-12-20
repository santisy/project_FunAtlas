# What the paragraph parser hid

The [three-source audit](../triads/README.md) located a formatting failure on a real Steam announcement. To measure it separately, we kept all matched developer updates and changed only how their markup was read. No source was downloaded or sent to a provider in this follow-up. The original [plan](plan.md) and all counts remain separate from the earlier extraction experiment.

## Existing sources only

Of 2,346 update records, 2,345 matched archived bytes from 2,259 documents in 1,263 games. A **core** is the passage cited by the original note. A **window** adds up to 280 Unicode characters on each side. A pass means the text cleared the screening rules for inspection. A blocked neighbor disqualifies the window even if the core passes. Byte ranges and source checksums refer to unmodified text.

| Presentation and screen | Core passes | Full window passes | Documents with a full window | Games with a full window |
|---|---:|---:|---:|---:|
| Whitespace only | 1,950 | 416 | 409 | 292 |
| Existing presentation rules | 1,992 | 1,142 | 1,117 | 724 |
| Also accept bare paragraph tags | 2,225 | 1,274 | 1,245 | 813 |
| Also test joined text for disguised matches | 2,225 | 1,274 | 1,245 | 813 |

Recognizing bare paragraph tags let us inspect 233 more cited passages and 132 more complete windows. The new windows span 128 source documents in 105 games. Some games already had another passing window, so the net number of games rose by 89. No window was lost in this comparison. The original preselection admitted 1,999 records under a different policy that could shorten an adjacent region. It is a separate baseline. These counts concern access to context around records that already exist in the edition.

## Did the extra context help?

The reader saw the released summary, the core and up to two adjacent regions, without the markup, rank, game metadata or assigned group. We chose one record per game outside the preceding source samples. There were 38 eligible games in the recovered group. We compared them with 40 games whose passages were already readable. A single Codex reading is a diagnostic. End cuts and wording can give clues.

| Source window | Games | Explicit extra motive | Material scope | Prior value | Uncertain or held | None |
|---|---:|---:|---:|---:|---:|---:|
| Recovered | 38 | 4 | 6 | 0 | 6 | 22 |
| Already readable | 40 | 2 | 5 | 0 | 4 | 29 |

After a developer signature appeared in the first local display, a [conservative signature screen](privacy.md) held seven positions, three in the first group and four in the second. They stay in the uncertain count. The original display in `audit.py` describes the frozen method. Use the separately guarded `privacy.py` for any authorized private inspection. The public packet can reproduce the counts without reading source text.

A different [scope check](review.md) withheld seven of the 17 potential positives. It inspected headings and markers for demos, branches or previews. [Ten illustrations](../evidence/format-examples.json) survived, five from each group. Two examples illustrate the distinction.

* [Cropdeck 1.2](https://store.steampowered.com/news/app/3500680/view/1845383656381642) reduced the energy cost of a common card from one to zero. The section heading names *Fig*. The announced change applies to that card alone.
* A [demo announcement for Friend and foe](https://store.steampowered.com/news/app/4564930/view/1836506165569277) describes nine action points and one draw becoming ten points with an automatic draw on an empty hand. The draw still costs one point. Reducing manual clicks was a stated intention. Actual input counts remain unknown.

None of these ten examples went into the earlier 24 reviewed additions, the deployed index or the maker comparisons. [All assignments and labels](reading.tsv), the [scope decisions](review.tsv) and [numeric summaries](../evidence/format-counts.json) are retained.

## A separate data handling finding

In the **earlier** 367-title extraction and verification study, a public Steam acknowledgment used the abbreviation “Thx” followed by a nickname. The previous screen missed the abbreviation. The same credit was included in **two** DeepSeek extraction requests for one update, the short and wider views. No verification request followed for that pair. The exported packet omits the nickname. This change cannot recall a prior transmission.

We added credit, Unicode and signature checks before any new raw source request can be reserved or sent. The optional live reader separately checks explicitly public questions and every released candidate before inference. These filters can flag game terms or miss other identifiers. The [offline retrospective](../evidence/retrospective.json) covered all 734 historical extraction and 161 verification requests, checking the request fingerprints against recorded inputs. Under the newer policy, 23 of 367 records would raise at least one indicator, affecting 25 extraction and six verification calls. These are flags. Only the specific acknowledgment above was identified here as a nickname. The local signature finding in the 78-row review is separate.

The [public reconstruction](tally.py) verifies the assignment, holds, presentation counts and hashes of the curated examples. Replaying provider input screens or reconstructing exact original bytes requires the private archive and receipts. The presentation policy is experimental and unsuitable as a guarantee of anonymity.
