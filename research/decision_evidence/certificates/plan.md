# What actually justifies a replay answer?

Follow-up on the [sequential study](../memory/README.md). Both the aggregate gains and
loss of individual wins under changed rules are known. The two priorities and the
three orderings already exist. This test asks a new question about auditability.
It introduces no additional training examples, data acquisition or model use.

## Deliverable

Let the maker export a compact, inspectable proof of one claim on one recorded
deterministic game. A reader can check it offline from the supplied records alone,
without a language model, search planner, full game tree or other project data.
Show the losing route, a measured winning alternative, the claimed objective,
and which records exclude a better alternative. Preserve an identity for each
record and scope. Explicitly label the inference as historical. Retain the need
for a live check of availability, build, goal, source identity and dispute state
before acting. A digest is neither an attestation nor an independent observation.

## Fixed comparisons

Use every proved answer in both retained streams in order 1702, both new and
previously tried losses. Reconstruct the exact observations seen by that point.
Count all observed distinct endings, the number actually required by a proof with
the given original and witness, median, high tail, worst case and total reads.
Include the original plus the witness. Report both a proof with just these two
and a proof with further records, separating the two priorities. Also report a
per-scenario breakdown. Earlier selected browser examples stay separate.

For timing, an alternative that can improve the optimum must share one more
initial command. Rule out *all* endings there. For fewest edits, an unobserved
edge can beat the answer if it has already changed fewer buttons than the
witness. Do not assume a future move is unavailable unless its actual menu rules
it out. The optimality argument may use only the menus shown, the outcome and
stable positions. For an unknown continuation, assume every further completion
is possible. A shorter known ending also pays for missing original positions.
Treat each complete play as indivisible. Optimize the number of such plays for
the chosen witness, with no model of game internals, state equivalence or path
length. Explicitly test necessity by deleting records. Check variable-depth
trees against exhaustive subsets for small cases. Reject ambiguous evidence,
changed reset, scope mismatch, changed ending, changed token and missing runs.

## Reuse stress test

Both pairs of scenarios share input paths. Hypothetically repeat the **same
selected actions**, freshly observing their menus and outcomes under the paired
rule or build. Never reuse a terminal label as a fact across versions. An old
witness can fail. Even if the original still loses and the witness still wins,
a more favorable answer might exist. Report those cases as a separate group.
Check any re-proved statement against the exhaustive paired game. Keep both
directions. This is a negative control on evidence transfer with deliberately
different rules. It cannot estimate a real patch failure rate.

No retrieval score, recommendation quality, enjoyment, author intent or
autonomous agent benefit is measured. A complete role or action record can be
misleading if it leaves out a legal choice consistently. Keep that limit visible.
