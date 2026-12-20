# How to check the v0.5 engine decision

Two AI reviewers compared proposed edits on 300 game design tasks. They both preferred the most complex search method to the unaided writer on 87 tasks. They preferred the unaided writer on 39 and left 174 unresolved. Against simpler two-pass search, the same method won 37 times and lost 51 times. Only one of the three [primary tests](protocol.md#decision) passed. The [recorded decision](results.json) was to keep the existing default.

## Verify the calculations offline

From this directory in a checkout or an extracted archive, run the [verifier](verify.py) with Python 3.10 or newer.

```sh
python3 -I verify.py
```

It uses only the standard library and the supplied files. The [checksums](SHA256SUMS) cover every other file in this directory. They detect changes within this copy. A trusted third party did not sign them.

## Reading the records

Each row of [votes.csv](votes.csv) pairs one question with one method. **804 questions produced 4,320 rows.** Identical report sets can yield the same answer across methods. Reviewers judged that answer once. Compare methods on the same question and count each question once per comparison.

| Group | What the question asks for | Questions | Methods per question | Rows |
| --- | --- | ---: | ---: | ---: |
| `open` | One player experience or a comparison of two | 300 | 5 | 1,500 |
| `practical` | A proposed design change or a revision | 300 | 6 | 1,800 |
| `pairs` | Two specific player reports known to the question author | 144 | 5 | 720 |
| `stress` | A conclusion that anecdotes alone cannot establish | 60 | 5 | 300 |

The same 25 AI author sessions wrote both sets of 300 requests. Questions from one session can share assumptions. The analysis resamples whole sessions when estimating uncertainty.

## How to read the columns

* `item` identifies a question, `block` identifies an author session and `arm` identifies a [method](protocol.md#four-candidate-routes-and-two-controls). H uses literal search. A combines text and vector search with fixed queries. B adapts the next search to missing information. C adds a handbook. D also uses opinions about individual mechanics. U gives the writer no reports and appears only on design tasks.
* `support1` and `support2` are categorical votes. C means complete, P means useful partial support, N means no credit. `error1` and `error2` mark material unsupported claims or changed conditions. A flag from either review blocks both positive scores. Each response must meet the minimum number of distinct cited reports in `refs`. A safe explanation about overreach can stand alone. For design, evidence contribution is graded separately from rule compliance and preference.
* `rank1` and `rank2` are independently assigned tiers for design edits. Lower is better and ties are valid. `legal` records respect for explicit rules and feasibility. `test` records a voluntary choice with a concrete comparison. Each requires two votes for credit.
* For known pairs, `first4` means both target reports appeared in the first four results. Within the first eight results, `both` requires both reports and `one` requires at least one. `cited` means both were cited. The extraction uses the recorded order before independent display shuffling. These four binary flags already reflect the private document mapping.
* An empty field is inapplicable. An empty support field on a missing pair assignment yields no credit and remains in the denominator.

## Interpreting the file

The second letter names the method being evaluated. In `practical/UD`, both reviewers must prefer D to U for D to win. In `open/AD`, D wins if both reviewers award it complete credit and at least one withholds that credit from A. Keep neutral outcomes in the net margin. Each main estimate divides wins minus losses by 300. The paired sign test excludes neutral outcomes from its exact binomial tails. Both 95% interval endpoints use the deterministic 10,000 resamples of the 25 question authors specified by the study. The verifier recalculates all 29 contrasts and both Holm adjustments. The design has three primary tests. A secondary result cannot substitute for any of them.

The export was created after the grading protocol was fixed. Its independent score calculation is checked against the locked implementation on every row before export. It reproduces the decision conditional on the votes. It cannot prove the votes are correct, establish source identity independently, reproduce model sampling or estimate human enjoyment. Question text, citations, answers and free-text reasons stay outside this compact file. Reviewers were separate contexts in one model family. The included protocol predates question writing. The verification utility was developed while review was underway.
