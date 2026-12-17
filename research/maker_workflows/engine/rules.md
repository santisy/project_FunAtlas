# A first proposal from the maker's rules

The [candidate writer](../../../src/funatlas/studio/rule_writer.py) accepts a first
design question with a nonempty brief and no history, pins, evidence, conflicting
scope or draw calculation. Only the brief, playtest observation and question reach
the writer. The caller supplies the same `Call`, receipts and writer context used by
the existing consultation. The result is a standard `Decision`.

The writer gets 1,700 output tokens with thinking disabled. The server records
each returned completion. A response that fails decoding or validation may use
one more call with the same maker text and a fixed repair instruction. A second
failure ends the attempt. A provider error propagates immediately. There is no
separate model review. If the writer identifies a blocking rule, it can give the
reason alone or ask one specific question. Neither response includes an experiment.

## What the server checks

* A quoted rule must occur in the brief or question. A quoted player action may
  also come from the observation. For a baseline expressed with standalone
  integer digits, the writer checks that each number appears in the brief or
  question, accepting the project's supported number words.
* A new standalone integer in the proposed setting must appear in a submitted
  arithmetic comparison. The server evaluates up to six comparisons with
  [exact arithmetic](../../../src/funatlas/studio/arithmetic.py) and displays
  the results separately from the writer's feasibility statement.
* The server uses one before-and-after change in the answer, mechanism and
  experiment. It requires distinct choices, reasons and predicted directions.
  It uses the same voluntary action in both predictions, the count per matched
  opportunity and the observation that would reverse the recommendation.
  A rival predicting stability makes a failure to move in the expected direction
  grounds to reconsider.

## What the comparison still needs to test

A literal phrase can describe the wrong decision. A number can refer to a
different resource. Correct arithmetic can omit a cost. Reviewers still need
to check that the change respects every limit, that both options remain reachable
in both versions, and that each proposed motive actually predicts its assigned
direction. The templates cannot establish those facts or player preferences.

The [offline checks](../../../tests/studio/test_engine_rule_writer.py) use scripted
completions. They exercise the writer contract, including failed calls and repairs.
Only an independent reading of generated answers can show whether the candidate
helps makers.

```sh
.venv/bin/pytest -q tests/studio/test_engine_rule_writer.py
.venv/bin/mypy --strict src/funatlas/studio/rule_writer.py tests/studio/test_engine_rule_writer.py
.venv/bin/ruff check src/funatlas/studio/rule_writer.py tests/studio/test_engine_rule_writer.py
```
