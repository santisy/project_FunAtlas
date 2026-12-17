# Replaying the primary decision

Unzip this archive and run `python3 -I verify.py` with Python 3.10 or newer in this directory. The verifier has no dependencies outside Python. It uses no network, model, database, private review text or server configuration. The checks in `SHA256SUMS` cover every other file. They detect changes within this copy. A trusted third party did not sign the hashes.

## Reading the records

Each row of `votes.csv` is a question and method. There are 804 questions and 4,320 method assignments. Each question appears once per eligible method. Identical report sets can yield the same answer across methods. Reviewers judge that answer once. Keep the question as the paired unit. Never count the rows as independent observations.

* `item` groups a question across methods. `block` groups questions from the same author context. The letters H, A, B, C, D and U are defined in `protocol.md`.
* `open` covers one reported experience or a comparison of two experiences. `practical` covers a new edit or a revision. Each family contains 300 independent requests in the sense of separate prompts, written in blocks by the same 25 authors. `pairs` contains 144 additional prompts drafted from two reports. `stress` contains 60 additional requests for claims that anecdotes cannot establish.
* `support1` and `support2` are categorical votes. C means complete, P means useful partial support, N means no credit. `error1` and `error2` mark material unsupported claims or changed conditions. A flag from either review blocks both positive scores. Each response must meet the minimum number of distinct cited reports in `refs`. A safe explanation about overreach can stand alone. For design, evidence contribution is graded separately from rule compliance and preference.
* `rank1` and `rank2` are independently assigned tiers for design edits. Lower is better and ties are valid. `legal` records respect for explicit rules and feasibility. `test` records a voluntary choice with a concrete comparison. Each requires two votes for credit.
* For known pairs, `first4` means both target reports were present within four. `both` and `one` mean both or at least one appeared within eight, respectively. `cited` means both were cited. The extraction uses the recorded order before independent display shuffling. These four binary flags already reflect the private document mapping.
* An empty field is inapplicable. An empty support field on a missing pair assignment yields no credit and remains in the denominator.

## Interpreting the file

In a contrast such as `practical/UD`, D challenges U. A win requires both reviewers to rank D strictly higher. In `open/AD`, a win means D earned complete credit from both and A did not. Keep neutral outcomes in the net margin. Each main estimate divides wins minus losses by 300. The paired sign test excludes neutral outcomes from its exact binomial tails. Both 95% interval endpoints use the deterministic 10,000 resamples of the 25 question authors specified by the study. The verifier recalculates all 29 contrasts and both Holm adjustments. The design has three primary tests. A secondary result cannot substitute for any of them.

The export was created after the grading protocol was fixed. Its independent score calculation is checked against the locked implementation on every row before export. It reproduces the decision conditional on the votes. It cannot prove the votes are correct, establish source identity independently, reproduce model sampling or estimate human enjoyment. Question text, citations, answers and free-text reasons stay outside this compact file. Reviewers were separate contexts in one model family. The included protocol predates question writing. The verification utility was developed while review was underway.
