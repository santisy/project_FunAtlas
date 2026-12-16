"""Explain what a player did and what the general-purpose writer kept."""

import argparse
from collections import Counter
from pathlib import Path

from research.label_recovery.panel import check

from . import index_report, player_action, player_action_audit

REPORT = Path("docs/v05/data/player-actions.md")
SOURCE = "../../../research/data_recovery"


def render():
    audit = player_action_audit.public()
    sizes = index_report.read_json(player_action.SEAL)["sizes"]
    coverage = audit["bindings"]
    drafts = coverage["drafts"]
    rows = []
    for pool in player_action.POOLS:
        section = audit["groups"][pool]
        for cell in player_action.STRATA:
            stats = section["cells"][cell]
            linked = stats["linked"]
            low, high = linked["both_interval95"]
            rows.append(
                f"| {pool.title()} | {cell} | {sizes[pool][cell]:,} | {stats['action']['both_yes']} | "
                f"{linked['both_yes']} | {stats['feeling']['both_yes']} | {linked['agree']}/{linked['n']} | "
                f"{low:.1%}–{high:.1%} |"
            )
    counts = Counter()
    for cell in audit["groups"]["priority"]["cells"].values():
        counts.update(cell["linked_draft"])
    valid = {k: v for k, v in counts.items() if not k.startswith("no-")}
    total = sum(counts.values())
    unresolved = total - sum(valid.values())
    fractions = [audit["groups"][k]["weighted"]["linked"] for k in player_action.POOLS]
    return f"""# Do we retain what players actually did?

**{total} priority passages contained a concrete, linked player action
according to both AI readers. The general writer labeled {counts["played"]} of these
as personal actions.** It proposed {counts["rule"]} descriptions of how the game
worked, {counts["opinion"]} evaluations and {counts["wish"]} wishes. The other
{unresolved} produced no valid draft. A valid feature description can still
leave a maker's question about player behavior unanswered.

The [registered diagnostic]({SOURCE}/player-action-plan.md) began after
an exploratory count in the first 82 blocks. In the full 85 blocks,
{sum(drafts.values()):,} priority passages produced {drafts["played"]} drafts
labeled `played`, {drafts["rule"]:,} labeled `rule`, {drafts["opinion"]:,}
opinions and {drafts["wish"]:,} wishes. {drafts["none"]:,} had no valid draft.
{coverage["supported"]["played"]} personal-action drafts passed the initial
machine checks before sentence-level review. These are proposal counts.
They do not measure player behavior or publication.

## Read the passage before looking at the label

Each row represents **72** passages selected by a salted hash within the
cell. A first-person expression plus a time, condition, reason or contrast
marker places a passage in `linked-cue`. The `person` group has just the
first-person expression. The `other` group includes implicit speakers.
Readers saw only the original passage and an opaque ID. A linked action
requires an actual gameplay action clearly related to a particular event,
choice or constraint. Feeling includes explicit evaluations of a specific
interaction. The dimensions can overlap.

| Queue | Cue | Population | Action | Linked action | Feeling | Linked agreement | 95% interval for joint linked action |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
{chr(10).join(rows)}

Counts require both readers to say yes. Agreement includes joint negatives.
Intervals use the Wilson method on each cell. Weighting the cells by their
population sizes gives estimated joint recognition of linked actions in
**{fractions[0]:.1%} of the priority frame** and **{fractions[1]:.1%} of the retained
frame**. Different pool composition and ranking prevent interpreting
the difference as a causal effect of the screen. The retained group
excludes historical recovery and every original writer assignment,
including controls. Neither group is representative of Steam users.

## What a follow-up should test

The writer chose one detail per passage. We need to test whether a
separate instruction can preserve the actor and the action, while
rejecting generic recommendations, possible moves and inferred intent.
[GRaSP](https://aclanthology.org/L16-1187/) separates perspectives and
event commitments. [Generative event factuality research](https://aclanthology.org/2023.findings-acl.44/)
tests how output structure affects the identification of events and
their sources. Our counts motivate a new trial with disjoint reviews.
We reserve all 432 diagnostic passages. No record gains eligibility here.

[Selection]({SOURCE}/audits/player-action-draw.json) · [Masked paired votes]({SOURCE}/audits/player-action-votes.tsv) · [Counts and split votes]({SOURCE}/audits/player-action-results.json)

Recompute the public tables with `python -m research.data_recovery.player_action_report`.
With permission to use the original data, run `python -m research.data_recovery.player_action_audit`
to verify the draw, passage receipts and original decisions. Neither command calls a provider.
"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    body = render()
    if args.write:
        REPORT.write_text(body)
    check(REPORT.read_bytes() == body.encode(), "Stale action study")
    print(REPORT)
