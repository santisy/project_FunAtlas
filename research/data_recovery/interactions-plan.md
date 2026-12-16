# Can a review supply both an interaction and its consequence?

The reach edition adds 1,059 Steam review observations. All have a
mechanic. None populates the optional condition or response field.
A missing field can mean an unrecorded relation or a passage with no
such relation. Never fill both fields by assumption.

The proposed extra index uses two nonoverlapping, verbatim highlights
in a published English paraphrase. Preserve the complete note, its
private source linkage and its original screening status. Distinguish
a reported game response, the author's actual behavior and an explicit
subjective experience. Do not treat a player's description as an
implemented rule, a temporal sequence as a cause, or a request as a
personal experience. Exclude wishes, ungrounded predictions, global
approval and isolated features.

The [QA-SRL study](https://aclanthology.org/D15-1076/) pairs questions
with arguments in the sentence. [Structured sentiment analysis](https://aclanthology.org/2022.semeval-1.180/)
distinguishes the opinion holder, target and expression. We restrict
the two highlights to contiguous spans and test them jointly. The
[mechanics, dynamics and aesthetics framework](https://users.cs.northwestern.edu/~hunicke/pubs/MDA.pdf)
motivates the distinction between system behavior, player action and
experience. Our proposed labels are operational choices for this study.

## Development and confirmation

Use every v0.5 review addition through reach. Sort by SHA-256 of
FunAtlas/interactions/v1/ followed by the public key. Use the first
256 for development and seal the remaining 803 as a separate
confirmation cohort. No engine question participates in selection.
DeepSeek Flash proposes both highlights and the type from the published
note alone. Check literal bounds, uniqueness, distinct roles and
negation-sensitive scope. A second Flash call reads the note, proposed
relation and original English or Chinese passage. Any error, abstention,
lost qualifier, unsupported actor, direction or type withholds the link.
Count both stages and retain every failure and unresolved receipt.

Freeze an audit of up to 160 passing proposals and 60 proposals vetoed
by the second reading, selected separately by SHA-256 on masked IDs.
Shuffle the two groups together before review. Two isolated AI readers
each see only the passage, full note and proposed highlights with their
type. They separately judge support in the passage, usefulness for a
design decision, and both highlight boundaries and type. Record split
votes. Report observed joint proportions and descriptive Wilson intervals.
The rejected group diagnoses the cost of extra checking. Never include
it in the passing denominator.

Run confirmation only if development yields at least 40 checked links.
Freeze any prompt revisions before starting it. Require at least 120
graded passing records in confirmation, 90% joint support and design
utility and 85% joint endorsement on all dimensions. A failed test
permits no deployment of this index. A positive result authorizes a
separate prospective application study on later releases. The current
study neither modifies existing observations nor adds search hits.
Source checking and reader agreement cannot establish causal effects,
the prevalence of a reported response or its effect on enjoyment.
