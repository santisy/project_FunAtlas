# Which self-reports describe a response to a game mechanic?

The [personal action study](../../docs/v05/data/personal-actions.md) tested whether two AI
readers could support an account, its design value and its fields. In
coverage, they agreed on all three for 80 of 219 machine approvals.
Inspecting those **80 candidate paraphrases** before publication revealed a
gap. A player reaching a boss in a mode can be accurately attributed while
telling us nothing about their approach. Restarting a frozen client is an
action with a trigger, yet answers a different question about reliability.

This decision follows inspection of the first range. Its coverage results
are **exploratory**. Freeze this distinction before reading any additional
range. Preserve all previous votes and the earlier feasibility threshold.
These extra checks may only remove candidates. They cannot overturn a
disagreement. No personal accounts have entered an installed edition yet.

## Basis for the distinction

[Game design work on mechanics, dynamics and aesthetics](https://users.cs.northwestern.edu/~hunicke/pubs/MDA.pdf)
distinguishes a system's rules from how play unfolds and from the experience
of the player. [GRaSP](https://aclanthology.org/L16-1187/) distinguishes
source perspectives. [Event factuality research](https://aclanthology.org/2023.findings-acl.44/)
motivates checking whether an event happened according to its source.
These ideas inform the question. The categories below are a project
hypothesis. None of those studies validates this classifier.

## Decision procedure

1. Use the [same review passages](personal-plan.md) and the frozen
   previous assessments. Select every full endorsement. Include a
   deterministic sample of up to one held model approval per four full
   endorsements. Never include a private note from a different task.
2. Remove previous labels, identities, grouping and game metadata. Mix the
   cases in an independently salted hash order, with a new ID per candidate.
   Freeze the draw, rubric and hash of each packet before further reading.
3. Two further isolated AI readers each assign exactly one disposition under
   the [response rubric](rubrics/response.md) to every original passage,
   unchanged proposal and topic. Each sees the passage in the source
   language. Require complete votes and preserve split judgments. A
   disagreement or missing grade cannot become an implicit pass.
4. Keep a candidate solely when it already passed all preceding checks
   and both new readers identify a concrete response to gameplay. Recheck
   the original bytes, topic, attributed action, condition, edition,
   timestamps and duplicate sources as specified in the first plan. The
   full endorsement count of the earlier study remains a research result.
   The data release counts only the final subset, once, using the original
   note key. No category creates an extra claim.
5. Report results for all five dispositions and disagreements separately
   on candidates and controls. Compare the untouched ranges separately
   from coverage. Report the intake, paired pass rates and descriptive
   intervals. Never infer intent, popularity, causal effects, game quality
   or improved answers from a selected self-report.
