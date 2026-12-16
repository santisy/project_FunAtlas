# Public single-turn development cases

These 44 previously published cases support development checks. Report each
group separately from the [two-turn evaluation](protocol.md). The loader
checks the original file bytes against the registered SHA-256 digests
before parsing them. It reads only the two public case files.

* `maker_questions` keeps [20 questions](../maker_questions/briefs.tsv),
  four per genre, with their original IDs `m01` through `m20`. Each request
  preserves the question, genre and `channel="players"`. The
  [original study](../maker_questions/protocol.md) also paired editions,
  inspected citations and ran separate local searches. A consultation
  alone covers only the question.
* `first_turn` uses [24 designs](../../eval/v04/first-turn/cases.json),
  four per genre. IDs `f01` through `f24` follow one-based file order.
  Each request preserves the genre, brief, fictional observation and
  question including the [registered common ending](../../docs/v04/first-turn-plan.md).
  The channel remains unrestricted. A normal consultation cannot reproduce
  the shared retrieval, evidence removal or separate audit and repair arms
  of that experiment.

Import `cases` and `criteria` from `research.maker_workflows.development_cases`.
Iterate over `cases()` and pass only `case.parameters()` as arguments to
`consult_design`. Each call sets `new_project=True` for empty history.
Join `criteria()[case.id]` only when scoring. Keep IDs, group labels and
scoring notes out of the request. The [offline tests](../../tests/studio/test_workflow_development_cases.py)
rebuild both historical request digests, excluding the MCP history flag
when reconstructing the design study's engine requests.
