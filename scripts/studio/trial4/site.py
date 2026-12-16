"""Check both matched trials and compile one offline, blind Sky Post comparison."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from funatlas.studio.fieldwork import expanded_pack

from ..arena_site import SLOTS, read, sha
from ..diner_freeze import copy
from ..host import verify
from .audit import inspect_pair
from .choice import compare_draft
from .domain import INPUT, PAIRS, SEEDS, page
from .reviewer import FlightReview
from .study import FILES, REVIEW


def archive(source, destination):
    """Keep only deliverables. No mutable workspace, CLI logs, credentials or human data."""
    copy(source, destination, "protocol.json")
    p = read(destination / "protocol.json")
    for name, arm in zip(SLOTS, p["arms"], strict=True):
        for phase in ("draft", "final"):
            for file in FILES:
                copy(source, destination, f"{name}/{phase}/{file}")
            if phase == "final" or arm["tools"]:
                for file in REVIEW:
                    copy(source, destination, f"{name}/{phase}/player/{file}")
        for file in (source / name / "responses").glob("[0-9][0-9][0-9].json"):
            copy(source, destination, f"{name}/responses/{file.name}")


def freeze(source, name):
    """Publish a whole matched pair atomically, never just a preferred arm."""
    destination = INPUT / name
    verify(name in PAIRS and not destination.exists(), "Archive already exists or unknown study")
    with TemporaryDirectory(dir=INPUT) as tmp:
        stage = Path(tmp) / name
        archive(source, stage)
        study = inspect_pair(stage, name, expanded_pack(), recompile=True)
        stage.rename(destination)
    return study["id"]


def replay_options(side):
    """Precompute both directions without receiving or saving any player's path."""
    return {str(seed): compare_draft(side["final"]["chart"], seed).alternatives for seed in SEEDS}


def render(studies, online):
    verify([s["key"] for s in studies] == list(PAIRS), "Incomplete comparison")
    catalog = {s["id"]: [arm["meta"] for arm in s["sides"]] for s in studies}
    verify(len(catalog) == len(studies), "Repeated study ID")
    # These editorial notes were written after the trials, keyed to specific
    # replies. Keep the immutable requests, responses and maker inputs separate.
    notes = read(INPUT / "annotations.json")
    observed = {
        call["reply_sha256"] for study in studies for arm in study["sides"] for call in arm["calls"]
    }
    verify(
        notes
        and notes.keys() <= observed
        and all(note["title"].strip() and note["note"].strip() for note in notes.values()),
        "Missing or unmatched post-run annotation",
    )

    def presentation(arm):
        ids = {call["reply_sha256"] for call in arm["calls"]}
        matched = {key: note for key, note in notes.items() if key in ids}
        return {**arm, "alternatives": replay_options(arm), "postRun": matched}

    comparisons = [{**s, "sides": [presentation(arm) for arm in s["sides"]]} for s in studies]
    return (
        page(
            {"studies": comparisons, "online": online, "policy": FlightReview.policy}, paired=True
        ),
        catalog,
    )


def verified_studies():
    pack = expanded_pack()
    studies = [inspect_pair(INPUT / name, name, pack) for name in PAIRS]
    threads = [arm["thread_sha256"] for s in studies for arm in s["protocol"]["arms"]]
    verify(len(set(threads)) == 4, "Reused maker identity between experiments")
    return studies


def pair(*, online=False):
    return render(verified_studies(), online)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    option = cli.add_mutually_exclusive_group(required=True)
    option.add_argument("--out", type=Path, help="Write a self-contained comparison")
    option.add_argument("--archive", choices=PAIRS, help="Check and freeze a complete matched run")
    cli.add_argument("--source", type=Path, help="Private run directory for --archive")
    args = cli.parse_args()
    if args.archive:
        if args.source is None:
            cli.error("--archive requires --source")
        print(freeze(args.source.resolve(), args.archive))
    else:
        html, catalog = pair()
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(html)
        print(args.out.name, sha(args.out.read_bytes()), list(catalog))


if __name__ == "__main__":
    main()
