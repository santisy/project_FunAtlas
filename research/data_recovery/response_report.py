"""Show why an accurate personal account can fail the gameplay response test."""

import argparse
from collections import Counter
from pathlib import Path

from funatlas.studio import snapshot
from research.label_recovery.panel import check

from . import audit_table, edition, personal_stage, personal_trial, response_review

REPORT = Path("docs/v05/data/response-review.md")
FIXTURES = (
    (2621420, "The Elision Effect"),
    (3194840, "Spring Tales"),
    (4017520, "Netoo"),
    (1297210, "Tandis"),
)
CATEGORIES = ("response", "progress", "technical", "context", "unclear")


def row(label, group):
    same = group["both"]
    count = group["n"]
    check(
        set(same) == set(CATEGORIES)
        and sum(same.values()) + group["split"] == count
        and group["split_response"] <= group["split"],
        "Inconsistent paired response grades",
    )
    rate = "—"
    if count:
        p = same["response"] / count
        lo, hi = audit_table.interval(same["response"], count)
        rate = f"{p:.1%} ({lo:.1%}–{hi:.1%})"
    return (
        "| "
        + " | ".join(
            [
                label,
                f"{count:,}",
                *(f"{same[k]:,}" for k in CATEGORIES),
                f"{group['split']:,}",
                rate,
            ]
        )
        + " |"
    )


def examples(entries):
    selected = {e.observation.app: e.observation.note for e in entries}
    out = []
    for app, title in FIXTURES:
        note = selected[app]
        check(
            note.experience.condition in note.statement
            and note.experience.response in note.statement,
            "Missing response example",
        )
        out.append(
            f"| [{title}](https://store.steampowered.com/app/{app}/) | "
            f"{note.experience.condition} | {note.experience.response} | `{note.key}` |"
        )
    return "\n".join(out)


def render(waves):
    waves = tuple(waves)
    check(
        waves and waves == personal_trial.WAVES[: len(waves)], "Use an ordered prefix of the study"
    )
    installed = snapshot.manifest().reviews
    _, stages = edition.read(installed)
    included = [s.removeprefix("personal-") for s in stages if s.startswith("personal-")]
    check(tuple(included) == waves[: len(included)], "Report omits an installed review batch")
    indexed = 0
    tables = []
    n = Counter()
    games = set()
    seen = set()
    for wave in waves:
        batch, meta, records = personal_stage.public(wave)
        audit, _ = response_review.public(wave)
        check(
            audit["eligible"]
            == audit["candidates"]["both"]["response"]
            == meta["published"]
            == len(batch)
            and not seen.intersection(records),
            "Publication differs from paired judgments",
        )
        if wave in included:
            indexed += len(batch)
        seen.update(records)
        games.update(e.observation.app for e in batch)
        if wave == waves[0]:
            demo = examples(batch)
        for group in ("candidates", "controls"):
            item = audit[group]
            n[group] += item["n"]
            n[group + "-yes"] += item["both"]["response"]
            source = (
                f"../../../eval/v05/reviews/personal-{wave}/manifest.json"
                if group == "candidates"
                else f"../../../research/data_recovery/audits/response-{wave}-votes.tsv"
            )
            tables.append(row(f"[{wave} {group}]({source})", item))
    return f"""# What did a player do in response to a game situation?

**{len(seen):,} accounts across {len(games):,} games** passed all checks, from {n["candidates"]:,}
[candidates](personal-actions.md) that two readers previously endorsed.
A statement about reaching a milestone can be entirely accurate without
explaining what the player chose to do. Two further AI readers checked
that distinction for every candidate.

The [bundled review edition](../../../eval/v05/editions/{installed}.json)
includes **{indexed:,} of these accounts**. The other **{len(seen) - indexed:,}** are available
as a research supplement. The candidate rows below link to each batch.
Only batches in the edition manifest contribute to search or the engine study.

## A question a game maker might ask

*My puzzle has a difficult middle section. What should I watch for when a player gets stuck?*

These four examples were selected after review to illustrate different
responses. Each row points to one paraphrased [review note](../../../eval/v05/reviews/personal-coverage/observations.jsonl).
The two phrases occur in the same statement. To check its scope, pass
the key to [inspect_evidence](../snapshot.md#connect-a-maker-over-mcp)
with the installed edition ID from `dataset_status`.

| Game | Reported situation | Reported response | Evidence key |
| --- | --- | --- | --- |
{demo}

A maker could test an optional hint after a repeated unsuccessful attempt
and record requests for help, unaided completions and returns after a break.
A break for the day and abandoning a game have different meanings.
The accounts concern different games and different players. They cannot
establish that a hint prevents quitting or reveal the best time to show one.

## What did the two additional readers agree on?

| Sample | Cases | Gameplay response | Progress | Technical | Context | Unclear | Split | Response rate (95% interval) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
{chr(10).join(tables)}

The [decision procedure](../../../research/data_recovery/response-plan.md)
and [rubric](../../../research/data_recovery/rubrics/response.md) distinguish a
choice, change of strategy or explicit decision to stop under a gameplay
constraint from a completion milestone, software failure, play habit or
ambiguous account. A split means the two readers chose different categories.
Only agreement on **gameplay response** can qualify a candidate. All
{n["controls"]:,} controls stayed out, including the {n["controls-yes"]:,} that received
two response votes. Earlier doubts remain binding.

The coverage results are exploratory. We designed this check after
inspecting the first 80 candidate paraphrases. Additional ranges use the
same rubric without adjustments. Descriptive Wilson intervals refer to
the selected sample. The readers can make correlated errors. No count
estimates how common these responses are among players.

Run `python -m research.data_recovery.response_report {" ".join(waves)} --check`
to verify the public votes, approved notes and this report offline. Original
passages and reader comments remain private. The audit added no provider
calls to the extraction ledger.
"""


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("waves", choices=personal_trial.WAVES, nargs="+")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    args = cli.parse_args(argv)
    text = render(args.waves).encode()
    check(REPORT.resolve() == REPORT.absolute(), "Linked response report")
    if args.write:
        REPORT.write_bytes(text)
    check(REPORT.read_bytes() == text, "Different response report")
    print(REPORT)


if __name__ == "__main__":
    main()
