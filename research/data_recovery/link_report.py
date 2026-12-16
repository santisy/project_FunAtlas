"""Rebuild the interaction index report from the pinned release and public audits."""

import argparse
from collections import Counter
from decimal import Decimal
from pathlib import Path

from funatlas.studio import interactions, snapshot
from research.label_recovery.panel import check

from . import (
    edition,
    index_report,
    interaction_audit,
    link_audit,
    link_bundle,
    link_stage,
)
from .receipts import canonical, digest
from .snapshot import review_grades

REPORT = Path("docs/v05/data/interaction-index.md")


def rate(count, total):
    return f"{count:,}/{total:,} ({count / total:.1%})" if total else "—"


def evidence(label, path):
    relative = path.absolute().relative_to(Path.cwd()).as_posix()
    return f"[{label}](../../../{relative})"


def charges(stages):
    """Count each run once, including failed calls. Keep the previous study separate."""
    runs = [(part, interaction_audit.paths(part)[0]) for part in ("development", "confirmation")]
    runs.extend((stage, link_stage.paths(stage)[1]) for stage in stages)
    seen, rows, total = set(), [], Counter()

    def line(label, values):
        return (
            f"| {label} | {values['first']:,} | {values['second']:,} | {values['calls']:,} | "
            f"{values['non_stop']:,} | {values['held']:,} | {values['confirmed']:.8f} | "
            f"{values['reserved']:.8f} |"
        )

    for name, path in runs:
        run = index_report.read_json(path)
        cost = run["cost"]
        check(cost["receipts"] not in seen, "Repeated interaction receipt set")
        seen.add(cost["receipts"])
        estimate = cost["estimate"]
        values = dict(
            first=cost["stages"]["interaction-highlight"],
            second=cost["stages"].get("interaction-review", 0),
            calls=estimate["attempts"],
            non_stop=estimate["non_stop"],
            held=run["outcomes"].get("transport", 0),
            confirmed=Decimal(estimate["confirmed_cny"]),
            reserved=Decimal(estimate["reserved_cny"]),
        )
        total.update(values)
        rows.append(line(evidence(name, path), values))
    rows.append(line("Full study", total))
    return "\n".join(rows), total["confirmed"] + total["reserved"]


def render():
    state = snapshot.load()
    pack = state.pack
    all_hints = interactions.load(pack)
    _, order = edition.read(state.manifest.reviews)
    # Projection replays link_audit.public for every eligible stage, including empty ones.
    bundle = link_bundle.projection(pack, order)
    check(
        digest(snapshot.encode(bundle)) == interactions.BUNDLE_SHA256,
        "Public audits do not reproduce the pinned interaction bundle",
    )

    def games(keys):
        return {pack.apps[key] for key in keys}

    studied = {k: v for k, v in bundle.audits.items() if k in link_stage.STAGES}
    personal = {
        k
        for stage in bundle.audits
        if stage.startswith("personal-")
        for k in review_grades([stage])
    }
    check(
        all(
            k in all_hints and all_hints[k].type == "behavior" and state.grades[k] == "paired"
            for k in personal
        ),
        "Unlinked or ungraded personal account",
    )
    hints = {k: v for k, v in all_hints.items() if k not in personal}
    intro = ""
    if personal:
        intro = (
            f"The installed edition contains **{len(all_hints):,} highlighted notes**. "
            f"Of these, {len(personal):,} across {len(games(personal)):,} games come from a "
            "[separate reading of first-person passages](personal-actions.md). "
            "Those writers describe an action they took. The rest of this page measures "
            "how often we could identify two related phrases in notes already published. "
            "The two procedures have different denominators.\n\n"
        )
    flows, grades, results = [], [], []
    below_both = []
    population = set()
    totals = Counter()
    for stage, pin in studied.items():
        _, run, proposals, _, votes, summary = link_stage.paths(stage)
        audit = index_report.read_json(summary)
        counts = audit["counts"]
        outcomes = Counter(index_report.read_json(run)["outcomes"])
        members = review_grades([stage])
        selected = hints.keys() & members.keys()
        check(
            digest(canonical(audit) + b"\n") == pin
            and population.isdisjoint(members)
            and all(state.grades.get(k) == grade for k, grade in members.items())
            and len(members) == counts["notes"]
            and len(selected) == counts["published"],
            "Interaction audit or review membership changed",
        )
        population.update(members)
        totals.update(counts)
        invalid = outcomes["bounds"] + outcomes["schema"] + outcomes["incomplete"]
        flows.append(
            f"| {evidence(stage, proposals)} | {counts['notes']:,} | {outcomes['skipped']:,} | "
            f"{invalid:,} | {outcomes['invalid-review']:,} | {outcomes['transport']:,} | "
            f"{rate(counts['pass'], counts['notes'])} | {rate(counts['veto'], counts['notes'])} |"
        )
        for label, title in (("pass", "Approved"), ("veto", "Veto control")):
            group = audit["groups"].get(label, {})
            full = Counter(group.get("all_three", {}))
            n = full["n"]
            core = group.get("supported_and_useful", {}).get("both_yes", 0)
            split = full["primary_only"] + full["secondary_only"]
            if label == "veto":
                totals["endorsed_controls"] += full["both_yes"]
            elif 100 * core < 90 * n and 100 * full["both_yes"] < 85 * n:
                below_both.append(f"`{stage}`")
            grades.append(
                f"| {evidence(stage, votes)} | {evidence(title, summary)} | "
                f"{rate(n, counts[label])} | {rate(core, n)} | {rate(full['both_yes'], n)} | "
                f"{rate(split, n)} | {rate(full['both_no'], n)} |"
            )
        types = audit["types"]
        results.append(
            f"| {evidence(stage, link_audit.path(stage))} | "
            f"{rate(len(selected), len(members))} | {rate(counts['withheld'], counts['pass'])} | "
            f"{types['system']:,} | {types['behavior']:,} | {types['feeling']:,} | "
            f"{rate(len(games(selected)), len(games(members)))} |"
        )

    check(
        hints.keys() <= population and not personal.intersection(population),
        "Overlapping highlight studies",
    )
    comparison = ""
    if below_both:
        comparison = f" Both rates fell below those marks in {', '.join(below_both)}."
    types = Counter(hint.type for hint in hints.values())
    costs, upper = charges(studied)
    return f"""# What do the interaction highlights show?

{intro}**{len(hints):,} of {len(population):,} review notes have paired highlights. They cover
{len(games(hints)):,} of {len(games(population)):,} games in the study.** Of these links, {types["system"]:,} describe a
reported game effect, {types["feeling"]:,} capture a feeling or evaluation and **{types["behavior"]:,} describe
what the player actually did in response**. A rule can permit a move without
the writer ever making it. See the [study of player actions in summaries](player-actions.md).

Each link marks a cue and a response in one existing note. Read the full
statement and its limits alongside the highlights. The evidence grade
and search eligibility stay unchanged. A link adds no new source, player
or observation.

| Stage | Linked notes | Approvals withheld | Game effect | Player action | Feeling | Games with links |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
{chr(10).join(results)}

## Which proposals reached the audit?

Under the [registered plan](../../../research/data_recovery/interaction-index-plan.md),
DeepSeek Flash proposed at most one pair per note. A second call checked
the pair against the original passage. Any negative or uncertain answer
vetoed the pair. Invalid pairs include incomplete output and errors in
format or phrase boundaries. Holds cover unresolved requests. Pass and
veto rates use all notes in the stage.

| Stage | Notes | Skipped | Invalid pair | Invalid check | Holds | Passed | Vetoed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
{chr(10).join(flows)}

The audit covered **{totals["graded"]:,} proposals**. It included every approval and used
a hash to select up to one veto per four approvals as controls. Two AI
readers independently graded each packet of up to 240 proposals without
seeing the verdicts.

Core requires both readers to endorse source support and design relevance.
Full also requires accurate phrases and type. Split means exactly one reader
gave full endorsement. The last four columns use graded proposals only.
A dash means no denominator.

| Stage | Verdict | Graded | Core | Full | Split | Neither full |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
{chr(10).join(grades)}

The [earlier study](interactions.md) required 90% core and 85% full endorsement
on approvals for confirmation.{comparison}
Here each approved link needed both readers' full endorsement. The audit
withheld {totals["withheld"]:,} approvals. All vetoes stayed out, including the
{totals["endorsed_controls"]:,} controls both readers fully endorsed.

Readers can share errors. The controls cannot measure missed links among
skipped notes. The study cannot establish how common a response is, what
caused it or whether the highlights help designers.

## What did the readings cost?

Development and confirmation qualified the method and contributed zero
links. Each release stage shows only its additional cost. The total counts
each run once, including unfinished replies and unresolved calls. Estimated
Flash charges plus reserves total **{upper:.8f} CNY**. The estimates exclude
collection, writing the original notes and the separate AI audits.

| Run | First calls | Checks | All calls | Unfinished | Holds | Estimated CNY | Reserved CNY |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
{costs}

## Reproduce this release

The pinned [review edition](../../../eval/v05/editions/{state.manifest.reviews}.json)
and `{state.manifest.news}` news edition share the
[packaged snapshot](../../../src/funatlas/data/v05/manifest.json).
Run `python -m research.data_recovery.link_report --check` from the checkout
to replay masked votes, check the public receipt summaries and rebuild
the [pinned index](../../../src/funatlas/data/v05_links/links.json) offline.
Use `--write` to regenerate this page. Public files omit the raw passages,
reader explanations and individual billing records.

Index SHA-256 `{interactions.BUNDLE_SHA256}`.
"""


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Check the published report (default)")
    mode.add_argument(
        "--write", action="store_true", help="Regenerate the report after verification"
    )
    args = parser.parse_args(argv)
    body = render().encode()
    if args.write:
        REPORT.write_bytes(body)
    check(REPORT.read_bytes() == body, "Stale interaction index report")
    print(REPORT)


if __name__ == "__main__":
    main()
