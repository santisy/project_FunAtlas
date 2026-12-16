"""Run the registered player-evidence comparison with a sealed, operator-reviewed edition."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from funatlas.flash import Flash
from funatlas.studio.account_terms import decompose

from .compare_accounts import run
from .discover import INDEX, survey
from .editions import FILES, archive, parent, stage, write_or_verify
from .holdout import PRIVATE, REPORT, RUN, sample, validate
from .meter import StudyMeter, Tape, read
from .panels import factual
from .propose import file_hash, prepare, same, selected

INPUT = RUN / "accounts"


def collect(live):
    lock = validate()
    if file_hash(INDEX / "manifest.json") != lock["index"]:
        raise ValueError("Frozen private index changed")
    rows = sample("maker")
    state = parent()

    def process(row):
        path = INPUT / row["id"]
        tap = Tape(path / "terms", "survey", live)
        terms = decompose(tap, [], row["question"])
        tap.complete()
        same(path / "terms.json", terms.model_dump(), live)
        survey(state.pack, path, "survey", live, row, terms)

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(process, rows))
    candidates = selected(state.pack, INPUT, rows)
    prepare(candidates, INPUT, "survey", live)
    if live:
        REPORT.mkdir(parents=True, exist_ok=True)
    check_packet(live)


def check_packet(live=None):
    same(REPORT / "packet.json", {n: file_hash(INPUT / n) for n in FILES[:3]}, live)


def compare(live):
    rows = sample("maker")
    run(INPUT, REPORT, rows, "questions", live, terms_prefix="survey")
    # Check completeness before reading author criteria.
    for r in rows:
        for arm in ("standard", "fixed", "expanded"):
            read(INPUT / r["id"] / (arm + "-judged.json"))
    factual(sample("maker", evaluation=True), INPUT, REPORT, bool(live))
    write_or_verify(REPORT / "maker.tsv", (PRIVATE / "maker.tsv").read_bytes(), bool(live))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=["collect", "stage", "approve", "compare"])
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--expected")
    args = parser.parse_args()
    validate()
    if args.step in {"stage", "approve"}:
        if args.live:
            raise ValueError("No provider permitted for this step")
        check_packet()
        stage(INPUT, REPORT, record=args.record and args.step == "stage")
        if args.step == "approve":
            if not args.expected:
                raise ValueError("Supply the inspected digest")
            archive(Path(".cache/v05/history"), REPORT, args.expected)
    else:
        op = collect if args.step == "collect" else compare
        op(StudyMeter(Flash()) if args.live else None)


if __name__ == "__main__":
    main()
