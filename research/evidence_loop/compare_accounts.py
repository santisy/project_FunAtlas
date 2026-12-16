"""Compare identical maker requests with shared planning and the real consultation entry point."""

import argparse
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

from funatlas.config import Settings
from funatlas.flash import Flash, request_digest
from funatlas.studio.engine import Request, advise
from funatlas.studio.service import open_library
from research.maker_questions.run import questions

from .editions import HERE
from .index_trial import schema
from .meter import StudyMeter, Tape, read
from .propose import same
from .terms_dev import ROOT

ARMS = ("standard", "fixed", "expanded")
INVALID = {
    "Flash returned an invalid answer. No turn was saved.",
    "Incomplete study reply",
}


@contextmanager
def libraries(dest, history: Path):
    """One read-only pool for each edition. The maker cannot select the database schema."""
    edition = read(dest / "admission.json")
    parent = history / (edition["parent"] + ".json")
    child = history / ((edition["update"] or edition["parent"]) + ".json")
    old = os.environ.get("FUNATLAS_UPDATE")
    try:
        os.environ["FUNATLAS_UPDATE"] = str(parent)
        with open_library(Settings(), expanded=True) as lib:
            if edition["update"] is None:
                if edition["observations"] or lib.pack.revision != edition["parent"]:
                    raise ValueError("Inconsistent empty supplement")
                yield {
                    "standard": lib,
                    "fixed": replace(lib, evidence_preview=True),
                    "expanded": replace(lib, evidence_preview=True),
                }
                return
            os.environ["FUNATLAS_UPDATE"] = str(child)
            alt = replace(Settings(), schema=schema(edition["update"]))
            with open_library(alt, expanded=True) as updated:
                if (
                    lib.pack.revision != edition["parent"]
                    or updated.pack.revision != edition["update"]
                ):
                    raise ValueError("Incorrect parent or addition")
                yield {
                    "standard": lib,
                    "fixed": replace(lib, evidence_preview=True),
                    "expanded": replace(updated, evidence_preview=True),
                }
    finally:
        if old is None:
            os.environ.pop("FUNATLAS_UPDATE", None)
        else:
            os.environ["FUNATLAS_UPDATE"] = old


class Calls:
    """Identical plans and query expansions are reused. Cache repeated account selections by digest."""

    def __init__(self, path, prefix, live, terms_prefix):
        self.folder = path
        self.prefix = prefix
        self.live = live
        self.terms_prefix = terms_prefix
        self.picks = {}

    def compare(self, lib, arm, req):
        plan = Tape(self.folder / "common-plan", self.prefix, self.live)
        terms = Tape(self.folder / "terms", self.terms_prefix)
        writer = Tape(self.folder / arm, self.prefix, self.live)
        action = Tape(self.folder / (arm + "-action"), self.prefix, self.live)
        contrast = Tape(self.folder / (arm + "-contrast"), self.prefix, self.live)
        check = Tape(self.folder / (arm + "-check"), self.prefix, self.live)

        def call(stage, body):
            digest = request_digest(body)
            if stage == "understand":
                tape = plan
            elif stage == "facets":
                tape = terms
            elif (
                stage in {"select-account", "match-links", "essential-action", "compare-action"}
                and digest in self.picks
            ):
                return self.picks[digest]
            elif stage == "compare-action":
                tape = contrast
            elif stage == "essential-action":
                tape = action
            elif stage == "match-links":
                tape = check
            else:
                tape = writer
            result = tape(stage, body)
            if stage in {"select-account", "match-links", "essential-action", "compare-action"}:
                self.picks[digest] = result
            return result

        try:
            answer = advise(lib, call, req)
            row = answer.model_dump(mode="json")
            if not set(s.key for s in answer.sources).issubset(answer.retrieved):
                raise ValueError("Unbound citation")
        except RuntimeError as err:
            if str(err) not in INVALID:
                raise
            row = {
                "status": "invalid",
                "answer": "",
                "sources": [],
                "retrieved": [],
                "receipts": [],
            }
        plan.complete()
        writer.complete()
        action.complete()
        contrast.complete()
        check.complete()
        if terms.calls:
            terms.complete()
        same(self.folder / (arm + "-judged.json"), row, self.live)
        return row


def run(folder, dest, rows, prefix, live, *, terms_prefix, history=Path(".cache/v05/history")):
    with libraries(dest, history) as libs:
        print("Verified both database projections.")

        def one(row):
            request = Request(question=row["question"], genre=row["genre"], channel="players")
            calls = Calls(folder / row["id"], prefix, live, terms_prefix)
            answers = [calls.compare(libs[arm], arm, request) for arm in ARMS]
            print(row["id"], *[a["status"] for a in answers])

        with ThreadPoolExecutor(max_workers=2) as workers:
            list(workers.map(one, rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    run(
        ROOT,
        HERE / "development",
        questions(),
        "dev-facts",
        StudyMeter(Flash()) if args.live else None,
        terms_prefix="dev",
    )
