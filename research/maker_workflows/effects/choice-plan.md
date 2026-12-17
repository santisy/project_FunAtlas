# Retrospective fallback for archived replies

We inspected the published results, including individual failures where
a second search found a missing account, an additional cited player
supplied the requested event, and added candidates displaced a useful
citation. Those cases motivated this change. The exercise is development
on previously scored answers. It is not a new blind evaluation of answers.
Keep it separate from the masked search comparison.

Simulate a checked response on the original edition. If it claims an
explanation with a citation, keep it. Otherwise, also inspect the original
standard strategy, which could do another search. Use its whole response
when it claims an explanation and cites at least one different record.
If neither qualifies, prefer the single checked partial before the standard
response with citations. Preserve an empty checked result when both fail.
Count a claim of explanation that does not pass the original grade separately.

As a separate diagnostic, permit a third branch with a previously targeted
research supplement only when neither of the first two alternatives has
resolved the question. Prefer a cited explanation with different evidence,
or retain its cited partial if the first checked response had none. This
hypothetical branch relies on a supplement created from these very queries.
It is neither v0.5 nor a transfer result. The additional cost of creating
that supplement is excluded from the answer-only token comparison.

No answer edits or extra generation. Use original paired ratings and criteria.
A branch status guides routing and is never a grade. Count all calls and
tokens of consulted paths, sharing only the original common plan and other
exactly reused input receipts within a question. Avoid projecting these
historical token totals to future bills. Compare complete, supported,
bounded partial, unsupported and cited responses. Report every failed
question. The only test that can establish transfer is a fresh independent
study after the method is fixed and further work is authorized.
