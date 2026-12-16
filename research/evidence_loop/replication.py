"""Repeat the first-turn design comparison on another pair of sealed author files."""

import argparse
import csv
import io
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from funatlas.config import Settings
from funatlas.flash import Flash
from funatlas.studio import choice_design
from funatlas.studio import design_dialogue as dialog
from funatlas.studio.service import open_library

from .compare_accounts import INVALID
from .design_trial import context, request
from .editions import HERE, write_or_verify
from .holdout import validate
from .meter import StudyMeter, Tape, exclusive, read
from .panels import DESIGN, mask, visible
from .propose import file_hash, same

LOCAL = Path(".cache/v05/replication")
REPORT = HERE / "replication"
GENRES = ("deckbuilder", "puzzle", "management", "idle", "arcade", "tabletop")
FILES = ("first.tsv", "second.tsv")
COMMIT = REPORT / "sample.json"
METHODS = REPORT / "methods.json"
FIELDS = ("id", "genre", "scope", "brief", "question", "criterion")


def sealed(folder):
    return {name: file_hash(folder / name) for name in FILES}


def register():
    REPORT.mkdir(exist_ok=True, parents=True)
    hashes = sealed(LOCAL / "blind")
    exclusive(
        COMMIT,
        {
            "utc": datetime.now(UTC).isoformat(),
            "registered": file_hash(HERE / "replication.md"),
            "files": hashes,
            "cases": 24,
        },
    )
    print(hashes)


def methods():
    validate()
    files = [Path("src/funatlas/studio") / (f + ".py") for f in ("choice_table", "choice_design")]
    files.extend([Path(__file__), COMMIT, HERE / "replication.md", HERE / "methods.json"])
    result = {p.name: file_hash(p) for p in files}
    if read(COMMIT)["registered"] != result["replication.md"]:
        raise ValueError("Study plan drift")
    return result


def lock():
    if sealed(LOCAL / "blind") != read(COMMIT)["files"]:
        raise ValueError("Author packet changed")
    exclusive(
        METHODS,
        {"utc": datetime.now(UTC).isoformat(), "files": methods(), "seed": secrets.token_hex(32)},
    )
    print(file_hash(METHODS))


def sample(*, public=False, evaluation=False):
    folder = REPORT if public else LOCAL / "blind"
    if read(METHODS)["files"] != methods() or sealed(folder) != read(COMMIT)["files"]:
        raise ValueError("Design experiment is not frozen")
    output = []
    for i, name in enumerate(FILES):
        rows = csv.DictReader(
            io.StringIO((folder / name).read_text(encoding="utf-8")), delimiter="\t"
        )
        if rows.fieldnames != list(FIELDS):
            raise ValueError("Author schema drift")
        for j, row in enumerate(rows):
            if (
                j >= 12
                or row["id"] != f"k{1 + 12 * i + j:02}"
                or row["genre"] != GENRES[j // 2]
                or row["scope"] != ("numeric", "qualitative")[j % 2]
                or None in row
                or not all(row.values())
            ):
                raise ValueError("Unexpected study case")
            output.append(
                row if evaluation else {k: row[k] for k in ("id", "brief", "question", "genre")}
            )
    if len(output) != 24 or len({r["brief"] for r in output}) != 24:
        raise ValueError("Incomplete author files")
    return output


def writer(data, folder, arm, prefix, live):
    tap = Tape(folder / arm, prefix, live)
    out = {"status": "unrouted"}
    if data and data["intent"] == "design" and not data["scope"].get("conflict"):
        operation = choice_design.propose if arm == "controlled" else dialog.write_decision
        try:
            result = operation(tap, [], {**data, "evidence": []} if arm == "empty" else data)
            out = result.model_dump(mode="json")
        except RuntimeError as err:
            if str(err) not in INVALID:
                raise
            out = {"status": "invalid"}
    tap.complete()
    return out


def pilot(live):
    """Reuse all the previous design prompts and unchanged retrieval, never author criteria."""
    from .holdout import RUN
    from .holdout import sample as prior

    def run(row):
        key = row["id"]
        data = read(RUN / "rules" / key / "context.json")
        folder = LOCAL / "revision" / key
        result = writer(data, folder, "controlled", "table-revise", live)
        same(folder / "result.json", result, live)
        print(key, result["status"])

    with ThreadPoolExecutor(max_workers=2) as workers:
        list(workers.map(run, prior("rules")))


def one(lib, seed, row, live):
    key = row["id"]
    folder = LOCAL / "rules" / key
    tap = Tape(folder / "plan", "replica", live)
    try:
        data = context(tap, lib, request(row))
    except RuntimeError as err:
        if str(err) not in INVALID:
            raise
        data = None
    tap.complete()
    same(folder / "context.json", data, live)
    arms = sorted(DESIGN, key=lambda a: sha256(f"{seed}/{key}/{a}".encode()).digest())
    answers = {arm: writer(data, folder, arm, "replica-" + arm, live) for arm in arms}
    same(folder / "answers.json", answers, live)
    print(key, "complete")


def packet(record=False):
    cases = {}
    for row in sample(evaluation=True):
        key = row["id"]
        answers = read(LOCAL / "rules" / key / "answers.json")
        cases[key] = {
            "request": request(row).model_dump(exclude_defaults=True),
            "criterion": row["criterion"],
            "answers": {a: visible(answers[a]) for a in DESIGN},
        }
    mask(REPORT, cases, DESIGN, "design", record)
    for name in FILES:
        write_or_verify(REPORT / name, (LOCAL / "blind" / name).read_bytes(), record)


def run(live):
    rows = sample()
    seed = read(METHODS)["seed"]
    with open_library(Settings(), expanded=True) as lib:
        if lib.pack.revision != read(HERE / "registration.json")["edition"]:
            raise ValueError("Design requires the frozen parent")
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(one, lib, seed, row, live) for row in rows]
            for future in futures:
                future.result()
    packet(bool(live))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("register", "pilot", "lock", "run"))
    cli.add_argument("--live", action="store_true")
    args = cli.parse_args()
    if args.action in ("register", "lock"):
        if args.live:
            raise ValueError("No model permitted at registration")
        (register if args.action == "register" else lock)()
    else:
        (pilot if args.action == "pilot" else run)(StudyMeter(Flash()) if args.live else None)
