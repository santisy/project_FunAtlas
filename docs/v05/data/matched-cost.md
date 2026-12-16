# Does screening lower the cost of a usable record?

**On this sample, sending the priority group to Flash first saved 8.2% of
off-peak charges and 13.6% of peak charges.** It kept 151 of 154 records
endorsed by two masked AI readers. The savings per endorsed record were
6.4% and 11.9%. There is no lasting saving from order alone if all
remaining passages eventually go through the same full procedure.

## Hold the writer and verifier constant

Both readers independently checked **all 237** candidates from the
Flash-only procedure against their passages. Neither saw the routing
decision. We require both to endorse source support, usefulness to a
designer and every supplied field. The weaker *Core* column counts only
joint support and usefulness. An endorsement measures agreement on what
one player says. No reader observed anyone playing the game.

Each pair of cost columns shows off-peak and peak estimates in CNY for
the same 1,080 inputs. The last column prices **1,000 endorsed records**
at the observed yield, including charges for dropped inputs. It is a
ratio, not a forecast of how many will be available.

| Strategy | Written | Verified | Candidates | Core | Endorsed | CNY per batch | CNY per 1,000 endorsed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Flash alone | 1,080 | 407 | 237 | 185 | 154 | 1.32 / 2.64 | 8.56 / 17.12 |
| Defer clear noise, audit a tenth | 1,002 | 407 | 237 | 185 | 154 | 1.44 / 2.73 | 9.34 / 17.75 |
| Priority at 0.50 | 605 | 358 | 223 | 179 | 151 | 1.21 / 2.28 | 8.01 / 15.08 |
| Priority at 0.70 | 399 | 271 | 179 | 145 | 129 | 0.94 / 1.74 | 7.32 / 13.52 |
| Independent labels only | 1,080 | 81 | 65 | 55 | 53 | 0.83 / 1.40 | 15.60 / 26.39 |
| Defer noise and check labels | 1,002 | 81 | 65 | 55 | 53 | 0.95 / 1.50 | 17.87 / 28.22 |
| Priority at 0.50 and check labels | 605 | 77 | 65 | 55 | 53 | 0.78 / 1.20 | 14.75 / 22.57 |
| Priority at 0.70 and check labels | 399 | 65 | 56 | 49 | 48 | 0.62 / 0.92 | 12.88 / 19.23 |

The second Decision step classified each draft without seeing the
writer's labels. At the 0.50 cutoff it raised the share with two full
endorsements from 151/223 to 53/65. It also lost **98 endorsed records**
from that group. At the same time, 179 of 223 records had joint support
and usefulness. This is why a disagreement over a topic merits a separate
review queue and cannot justify erasing a source. A strict label rule
saves money per batch while increasing the price per endorsed record.

### Where did the savings come from?

Each of six cohorts contributed 60 English and 30 Simplified Chinese
reviews from each of two [sampling frames](decision-screen.md).
In the previously ranked half, priority routing recovered 113/116
endorsements and cost CNY 0.7944 versus 0.8192 off peak. In the
unselected half it recovered 38/38 and cost CNY 0.4157 versus 0.4990.
The three missed endorsements were in the ranked half. The mix matters.
The trial omits the historical recovery pool and the older Steam pages.

We used actual token counts and cache hits, with [Flash list prices](https://api-docs.deepseek.com/quick_start/pricing/)
and [global Decision rates](https://cloud.google.com/model-garden/pricing).
For illustration only, one USD buys seven CNY. Screening cost USD 0.0205062
for all 1,080 inputs. The first two Flash stages for the priority group
cost CNY 1.06659256 off peak. Their sum at the assumed conversion gives
CNY 1.21013596. Prices exclude collection, infrastructure, blinded AI
readings, unresolved requests, humans and taxes. See the [operator
guide](operations.md) for the separate conservative budget ledger.

### Reproduce the comparison

The [protocol](../../../research/data_recovery/cost-plan.md) was a
retrospective comparison. It reuses responses across strategies. Running
the comparison once does not incur the sum of these hypothetical bills.
The full Flash control used the same prompt and verification requests on
every eligible passage. Its candidates do not exhaust useful evidence in
the original reviews. Replay uses fixed cache hits, which might change
under a different request order. The isolated AI readers can share biases
and the outcomes do not measure design success.

* [Request costs and outcomes](../../../research/data_recovery/prefilter/matched-cost.tsv)
  and [currency totals](../../../research/data_recovery/prefilter/matched-cost.json)
* [Masked reader votes](../../../research/data_recovery/prefilter/matched-votes.tsv)
  and [agreement, strata and costs](../../../research/data_recovery/prefilter/matched-quality.json)

```sh
.venv/bin/python -m research.data_recovery.cost_ablation
.venv/bin/python -m research.data_recovery.cost_quality
.venv/bin/python -m pytest -q tests/studio/test_cost_ablation.py
```

The public tables suffice for these checks. Rebuilding them with
`--private` also requires the original private receipts, source mapping,
packets and reader files. The [earlier paired trial](paired-cost.md)
used a different editor and a smaller set of comparison arms.
