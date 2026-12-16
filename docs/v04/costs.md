# Inspect the cost of a run

The local design meter reports how much work reached DeepSeek, which stages account for the estimate and how much remains uncertain. It reads an existing SQLite file in read-only mode. It requires no model key, service, database server or web request. Running it in an empty account creates no meter.

```sh
uv run --offline --frozen funatlas-studio usage
uv run --offline --frozen funatlas-studio usage --day 2026-12-15
uv run --offline --frozen funatlas-studio usage \
  --since 2026-12-15T13:21:00Z --until 2026-12-15T17:00:00Z
```

A day is a UTC calendar date. The time window includes the start and excludes the end. A timestamp needs an offset or a trailing Z. Omit the end to use the present. Request start time is recorded by the client. A request spanning a price change can be billed differently.

## A development window

From 13:21 UTC on December 15 through 00:00 UTC on December 16, 2026 (end excluded), the local client logged **182,685 returned calls** and an estimated **CNY 402.15**. The meter priced all returned calls. The 41 outstanding reservations had a combined ceiling of CNY 1.05. Their actual charges are unknown. The private ledger covers the development machine during that interval, including experiments and service checks. These aggregates cannot be replayed from the public data archive.

| Meter reading | Volume | Estimated CNY |
| --- | ---: | ---: |
| Uncached input | 83,419,367 tokens | 83.42 |
| Cached input | 84,568,205 tokens | 1.69 |
| Output | 79,260,494 tokens | 317.04 |
| Incomplete responses, included above | 1,882 calls | 29.41 |

The main passage entailment and precision checks accounted for CNY 204.65 and 70.76. A 50.34% input cache hit rate saved an estimated CNY 82.88 compared with pricing the same input as uncached. The largest charge was for output. The [first update](backfill.md) and [second update](depth-round.md) together cost about CNY 22.18. The published pipeline and update receipts overlap this window. Do not add their costs to the local total.

The local meter includes incomplete calls. The separate writer replay also prices every verified provider response, including a truncated attempt for which the writer never created a complete answer receipt. All 165 responses in the two archived writer comparisons ended normally.

## Read the numbers

| Field | Interpretation |
| --- | --- |
| `returned` | Provider responses received, including truncated responses, retries and any unpriced model versions. |
| `estimated_cny` | Cost of priced responses using their recorded input, cache-hit and output tokens. Includes the non-stop subset. |
| `non_stop`, `non_stop_cny` | Priced calls that ended before a normal stop and their estimated cost. An incomplete response cannot validate an observation. |
| `unresolved` | Reservations still awaiting a response, including interrupted calls. Their actual billing is unknown. |
| `unresolved_reservation_cny` | A local upper bound for those calls. Never add this to an invoice as a known expense. |
| `unpriced_returns` | Returned calls with a different model or fingerprint. Excluded from the token and cost estimates. |
| `cached_share` | Provider-reported cached input tokens divided by all priced input tokens. A value of 0.47 means 47%. |

The local report and the public pipeline audit both include `token_costs`. Add `input_miss_cny`, `input_hit_cny` and `output_cny` to reproduce `estimated_cny`. The calculation applies each request's tariff before aggregation, so two runs with the same cache-hit rate can have different bills. `uncached_equivalent_cny` prices the same requests with every input token charged as a miss. `cache_savings_cny` gives the difference between that scenario and the estimate. These last two numbers describe a comparison and should never be added to the bill.

The 2026-12-14 [DeepSeek Flash tariff](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/) charges CNY 1 per million uncached input tokens, CNY 0.02 for cached input and CNY 4 for output at off-peak times. Rates double from 09:00 to 12:00 and 14:00 to 18:00 China time on weekdays outside Chinese public holidays. The tool does not download a holiday calendar. Add `--holiday YYYY-MM-DD` once per affected Chinese date. Estimates use the tariff frozen for this version. Check the provider's own records for invoices, discounts, holiday dates and later price changes.

An early entailment check can split an incomplete group and try smaller groups. The last independent record check withholds incomplete items. A retry can be useful while still costing money. Compare priced returns with published notes and audit failures before increasing the budget.

The local meter covers processes using [DesignModel](../../src/funatlas/studio/design_model.py) on this OS account. It does not include unrelated API clients, an agent maker's own subscription, GPU time, hosting, private ledgers on other machines or historical benchmark commands that keep a different ledger. A public release's pipeline receipts cover a narrower set of requests needed to replay the final decisions. Development experiments, abandoned proposals and repeated collection attempts can make a local account total larger. A replay that reuses a saved response incurs no new provider charge.

## What a reader can verify

Run `uv run --offline --frozen python -m scripts.studio.field.audit` at the repository root. The [public audit](../../eval/v04/field/audit.json) includes `pipeline_receipts.by_stage`. Each input digest may count toward only one stage. Repeated uses of the same cached receipt count once. The cost estimate uses the request start time. The two alternative totals price the same tokens entirely at peak or off-peak rates. The estimates assume no holiday override.

The public total covers extraction and initial critique, alignment, entailment, the independent topic and field checks, admission, final precision checks and the two kinds of linked evidence. It includes the failed branches that prompted smaller retries. The listing study and Wikipedia pipeline have their own accounting. This subtotal excludes them, development studies, refresh examples, live consultations, game creation and playtesting. A per-record cost needs the same scope in both numerator and denominator.

The [repeatability study](repeatability-plan.md) illustrates why the local total can be larger. Two new rounds of 120 calls used the original request digests but paid for fresh responses, at an estimated CNY 0.737 for both rounds. The [study ledger](../../eval/v04/field/repeatability.json) counts them separately. The production pipeline uses the original decisions alone.

### What happened after a failed batch?

The [entailment checker](../../scripts/studio/field/challenge.py) reviews up to three passages at a time. If every verdict is missing or invalid, it divides the group in two and checks the left part first. An incomplete single-item reply never earns approval. The [replay](../../scripts/studio/field/splits.py) follows that order through each game's receipt block and checks that each final response owns exactly the corresponding decisions. A [worked example](data.md#trace-the-checks) includes two failed ancestors.

Read `split_recovery` in the audit. The sum of `initial_cny` and `retry_only_cny` covers the entailment stage. A receipt that also served an initial request stays in the initial amount. `published_after_retry` counts observations in the released field sample whose final entailment verdict required at least one split. They passed the later screens too. Those downstream charges are outside the retry subtotal. An incomplete reply can be an initial or a retry request. Adding incomplete costs to these two amounts would count them twice.

The number of recovered observations describes this saved execution. It cannot predict how many would pass a fresh run with a different group size, output budget, duplicate elimination order or screening policy.

### Which sampling decisions incurred those costs?

In the offline explorer, open **How it works** and find **What did more sampling add?**. Each row compares the candidate count with the number of retained notes and estimated spending on requests exclusive to that sample. Select a row to explore the exact records counted. Open **What is included?** to see costs shared between samples and the cost of linking records. Those amounts contribute to the total separately. Only the public fieldwork receipts enter this view. A private account ledger can also include experiments, new sessions and retries outside the released work.

`pipeline_receipts.by_sample` partitions the same charges a second way. The [allocation code](../../scripts/studio/field/allocation.py) uses `receipt_rows` in the ordered sampling plans to follow each block in `receipts.jsonl`. It checks batch IDs and decision pointers, then joins admission and precision requests to candidate keys. An unsuccessful parent request that triggered a split still belongs to the sample. Each request digest has one charge in each breakdown.

| Entry | Scope | Matching count in the audit |
| --- | --- | --- |
| `steam` | The first draw on the original 1,244 games | `sample_yield.samples.steam` |
| `supplement` | Additional windows from the same pages | `sample_yield.supplement_over_original` |
| `depth`, `light` | The five additional groups, separated by sampling budget | `sample_yield.samples.depth` and `light` |
| `forum` | Public discussions, including the cases withheld after independent assessment | `sample_yield.discussions_over_all_steam` |
| `shared` | One request spans more than one sample, for example a joint admission batch | Count once in the total. A single-sample subtotal omits this charge. |
| `comparisons`, `chronology` | Pair selection and support checks across retained items | `views` and `change_links` |

The [group calculation](../../scripts/studio/field/costs.py) follows the same receipt pointers to the discovery group of each participating game. The `pipeline_receipts.by_genre` totals include the comparison and chronology requests for those games. The `shared` row covers requests involving multiple groups. A single joint request for two games can be shared between samples while still belonging entirely to one group.

Adding any two breakdowns together would double the bill. The counts for the supplement and discussions compare sets of records from the same run. They describe what was absent from an earlier sample. They do not predict the cost or yield of collecting another thousand records.

The [field audit](../../eval/v04/field/audit.json) reconciles **162,060 distinct requests** with 151,396,516 input tokens and 72,925,741 generated tokens. The provider counted 77,216,201 input tokens as cache hits. The estimated charge was **CNY 367.43**. The pipeline retained 14,056 observations. This includes CNY 26.39 for 1,693 truncated responses, some of which triggered smaller follow-ups. Failed requests with no usage response remain outside the figure.

| Purpose | Requests | Estimated CNY |
| --- | ---: | ---: |
| Extraction and critique | 44,748 | 47.33 |
| Source alignment and anchors | 27,205 | 22.04 |
| Entailment against the passage | 32,042 | 204.63 |
| Independent field check | 14,128 | 8.74 |
| Admission | 21,150 | 13.75 |
| Final individual check | 21,138 | 70.48 |
| Contrasts and chronology | 1,649 | 0.47 |

The largest expense was comparing proposed claims with the source. A rejected claim still consumes that budget. The estimate covers the released field pipeline, including earlier rejections and both link studies. It excludes catalog work, Wikipedia, development experiments, optional additions, live conversations, game creation and infrastructure. The local meter can include all of these model calls if they use the same meter. The provider statement is the authority for actual charges.

## How valuable was the next batch?

The [expansion replay](expansion-plan.md) holds candidate volume constant and changes the order in which games receive a supplemental pass. Outcomes and charges come from the existing ledger. One case can need more output tokens or another check. Equal numbers of passages therefore need not cost the same amount.

Run the following comparison from the repository. The standalone tool uses Python's standard library. `make studio-field` also reconstructs every input from the decisions, catalog, individual receipts and released records.

```sh
python -I scripts/studio/field/expansion.py --table eval/v04/field/expansion.tsv
```

Use the [column guide](data.md#how-should-a-second-pass-be-allocated) to inspect what each ranking knew. A cost covers all requests billed exclusively to a game's supplemental package, even for rejected candidates or announcements that earn no review credit. Shared requests and the initial sample have separate costs. Adding the full replay total to fieldwork would count the same calls twice.

Across all 770 packages, 56,934 passages cost an estimated CNY 146.42 and contributed 4,806 retained review observations and 194 developer updates. This pass brought 215 more titles to ten player observations. The stricter criterion below requires ten distinct Steam review documents and three mechanic topics. On that measure the complete pass added 214 titles.

| Order at 10,000 passages | Newly qualified | Of these, clear listing loop | First review | New game and topic pairs | Estimated CNY |
| --- | ---: | ---: | ---: | ---: | ---: |
| Smallest coverage gap | 44 | 22 | 0 | 119 | 27.39 |
| Highest first-pass yield | 41 | 11 | 0 | 194 | 24.53 |
| Most catalog reviews | 34 | 13 | 0 | 143 | 26.62 |
| Clear listing first | 32 | 32 | 0 | 127 | 27.13 |
| Mean of 100 shuffles | 36.75 | 16.87 | 16.12 | 230.34 | 25.64 |

The best shuffle also reached 44, with a range of 30 to 44. The gap order prioritized titles already near the target. A maker looking for an initial example in an uncovered game has a different objective. Shuffling found the widest range of new game and topic pairs on average. We registered [another test](backfill-plan.md) on five additional groups before submitting their remaining passages.

## Spending limits

The meter reserves an upper bound at peak prices before a request leaves the process. It replaces the reservation with a peak-price token cost after receiving a valid response. Accounting uses integer units of one hundredth of a micro-yuan. The limit uses this conservative amount, including unreturned reservations, even when the provider charges an off-peak price. Concurrent processes share the same daily total by UTC day. The limit can be reached before the estimated cost reaches it.

The default is CNY 1.30. Operators can set `FUNATLAS_DAILY_CNY` to a decimal amount in the environment of a trusted process. The value applies to the aggregate meter total each time that process requests a reservation. A high limit on a batch job does not grant a high limit to another client. The meter does not enforce an account-wide provider cap. A local caller can use a different ledger or another client. Never give an untrusted game or an agent-created process access to the provider key, a private meter or the ability to select a budget.

## Two forms of reuse

[DeepSeek prefix caching](https://api-docs.deepseek.com/guides/kv_cache/) is automatic. Stable instructions go first. During browser play the context grows by appending completed turns. A reported cache hit reduces the cost of those input tokens. It does not imply that two answers or two gameplay states were the same.

Separately, offline data processing can reuse an exact response from private storage. Its key covers the entire request including model, prompt, text, output limit and response mode. The replay checks the input hash, model identity and finish status. Search results, feedback permissions and a changed observation can all change the key. A successful private replay does not establish that a new call would return identical words.

The usage database stores stage, time, request digest, token counts, timing, finish status, model and metering fields. It stores no prompt body or answer. Private data-building caches can contain text, including original passages and responses. Keep those caches, browser profiles, human votes, project feedback and account-level usage out of shared archives.
