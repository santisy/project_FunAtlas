"""Verify an optional supplement for changes endorsed by two pairs of readers."""

import argparse
import os
from pathlib import Path

from research.evidence_loop.editions import parent
from research.label_recovery.panel import check, same_or_new
from scripts.studio.field.decision_ledger import decode

from . import news_census, news_draw, news_edition, news_inventory
from . import news_recheck_draw as draw
from . import news_recheck_release as release
from .receipts import canonical, digest
from .restore import ROOT

DOCUMENT = Path("docs/v05/data/news-recheck.md")
MANIFEST_SHA = "08d7ae4e94906f351c88890a6472dee316da79bfec7586bbcaca1f67e88c3f3d"


def verify(state):
    """Verify the selection and the complete prior change history without any private inputs."""
    try:
        return release.verify(state, pin=MANIFEST_SHA)
    except Exception:
        raise ValueError("News recovery verification failed") from None


def summary(state):
    return verify(state)[0]


def replay(state):
    return verify(state)[1]


def render(info):
    counts = info["by_reason"]
    subjects = counts.get("unclear-subject", 0)
    repeats = counts.get("repeated-claim", 0)
    unfinished = counts.get("model-truncated", 0)
    failed = info["inputs"] - info["approved"] - unfinished
    duplicates = (
        f"The duplicate check removed {repeats:,} repeated claims."
        if repeats
        else "The duplicate check found no repeated claims."
    )
    groups = {k: info["cohorts"][k] for k in draw.COUNTS}
    groups["total"] = info
    lines = []
    for key, r in groups.items():
        values = (
            r[field] for field in ("inputs", "approved", "prior", "second", "eligible", "published")
        )
        lines.append("| " + key.title() + " | " + " | ".join(map(str, values)) + " |")
    table = "\n".join(lines)
    return f"""# A second reading of recovered announcements

The optional [supplement](../../../eval/v05/changes/recheck/manifest.json) adds **{info["published"]:,} dated changes across {info["games"]:,} games** to the [confirmation edition](news-changes.md).
It gives {info["first"]:,} games their first change record. The combined edition has {info["changes_after"]:,} changes across {info["games_after"]:,} games.

## Which claims qualified

In the original review, the model sometimes repeated a classification
label in a field that required a verdict. The [format study](format-recovery.md)
asked seven numbered questions about each unchanged proposal. It excluded
any proposal with an earlier reader judgment, a negative or uncertain answer,
or an unfinished request. Of the {info["inputs"]:,} new checklists, {failed:,} failed at least
one criterion and {unfinished:,} were incomplete.

All {info["inputs"]:,} passages came from the original 4,343 attempts. This publication
decision adds no new source captures, screens or provider charges.
The format study already accounts for the additional model calls.

| Cohort | Rechecked | Model approved | First pair | Second pair | All four readers | Published |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
{table}

Each pair counted a claim only when both readers endorsed its support,
design usefulness and every classification field. The second pair read all
{info["approved"]:,} model approvals, including {info["controls"]:,} controls that lacked full agreement from
the first pair. The second pair endorsed {info["controls_passed"]:,} controls. All controls remain
withheld.

Of the {info["prior"]:,} claims the first pair endorsed, {info["prior"] - info["eligible"]:,} lacked full agreement on the
second reading. That left {info["eligible"]:,} eligible for publication checks. Those checks
excluded {subjects:,} claims with unclear subjects. {duplicates}

Two isolated AI readers per packet judged the unchanged passages and proposals
under the [original rubric](../../../research/data_recovery/rubrics/news.md).
Three packets of 180 mixed both cohorts and previous outcomes. Readers saw
no game metadata, headlines, routes or earlier judgments. Wording in the text
itself could still identify a game. Readers can share mistakes. These selected
cases cannot estimate accuracy or recall for other announcements.

## Date and source limits

Of the additions, {info["before_release"]:,} predate the listed Steam release day.
The date marks publication of a developer announcement. The reported change
could concern another build. Each record keeps its announcement link,
passage digest and the byte ranges and digests of two literal anchors.
The previous state stays empty. An announcement cannot establish current
behavior or how players responded. The original cutoff and all live update
cursors stay fixed.

The [registered plan](../../../research/data_recovery/news-recheck-plan.md),
[masked frame](../../../research/data_recovery/audits/news-recheck-frame.tsv),
[draw](../../../research/data_recovery/audits/news-recheck-draw.json),
[new votes](../../../research/data_recovery/audits/news-recheck-ratings.tsv) and
[paired results](../../../research/data_recovery/audits/news-recheck-results.json)
trace the decision for each input, including withheld cases.
The [published records](../../../eval/v05/changes/recheck/observations.jsonl)
bind each claim to the original and repaired provider results and both readings.
Public replay verifies these commitments. Checking literal source bytes and
provider responses also requires the original private archive and receipts.

Run the public check from the repository root without credentials or network access.

```sh
.venv/bin/python -B -m research.data_recovery.news_recheck --public
```
""".encode()


def store(path, data, *, write):
    check(path.resolve() == path.absolute(), "Unexpected recovery path")
    if write:
        path.parent.mkdir(parents=True, exist_ok=True)
        same_or_new(path, data)
    check(path.read_bytes() == data, "Frozen recovery changed")


def stage(state, *, write=False):
    panels, records = draw.draw()
    for panel in panels:
        for reader in ("a", "b"):
            news_inventory._private(ROOT / "audit" / panel / f"{reader}.tsv")
    votes, hashes = news_draw.readings(panels)
    grades = news_census.table(votes)
    report = release.audit(grades, hashes)
    manifest, data, child = release.project(state, report, records)
    seal = canonical(manifest) + b"\n"
    check(digest(seal) == MANIFEST_SHA, "Different release")
    store(release.RATINGS, grades, write=write)
    store(release.RESULTS, canonical(report[0]) + b"\n", write=write)
    store(release.DATA, data, write=write)
    store(release.MANIFEST, seal, write=write)
    check(verify(state) == (manifest, child), "Private and public recovery differ")
    return manifest


def main():
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--draw", action="store_true", help="Only prepare the masked reading packets")
    mode.add_argument(
        "--public", action="store_true", help="Verify the release without the archive"
    )
    cli.add_argument(
        "--write", action="store_true", help="Create missing files without overwriting"
    )
    options = cli.parse_args()
    if options.public and options.write:
        cli.error("Public replay is read only")
    try:
        if options.draw:
            draw.draw(write=options.write)
            print(decode(draw.DRAW.read_bytes())["packets"])
            return
        state = news_edition.load(parent(), "confirmation")
        info = summary(state) if options.public else stage(state, write=options.write)
        store(DOCUMENT, render(info), write=options.write)
        print(
            {
                k: info[k]
                for k in ("approved", "prior", "second", "eligible", "published", "games", "first")
            }
        )
    except Exception:
        raise SystemExit("News recovery verification failed") from None


if __name__ == "__main__":
    main()
