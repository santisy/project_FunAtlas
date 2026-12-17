"""Rebuild each candidate list from typed, public question plans in a clean checkout."""

import argparse
import os
from pathlib import Path

from funatlas.config import Settings
from funatlas.db import database, migrate
from funatlas.studio.account_terms import Facets
from funatlas.studio.consultation import DirectPlan
from funatlas.studio.design_context import carry
from funatlas.studio.design_dialogue import planner_input
from funatlas.studio.engine import Request
from funatlas.studio.indexing import publish
from funatlas.studio.service import Library, pin
from research.evidence_loop.holdout import sample
from research.evidence_loop.meter import read

from . import cold, supply
from .edition_replay import disposable, results
from .known import compare, facet_keys
from .transfer_check import editions


def restore(pack, row, entry):
    req = Request(question=row["question"], genre=row["genre"], channel="players")
    info, lines = planner_input(req, [], pack)
    idea = DirectPlan.model_validate(entry["plan"], context=info)
    retained = carry(lines, idea.keep)
    if (
        [s.model_dump(mode="json") for s in retained] != entry["retained"]
        or idea.intent != "source"
        or idea.revisit
        or idea.draw
    ):
        raise ValueError("Invalid public first-turn input")
    return req, idea, retained, Facets.model_validate(entry["facets"])


def verify(folder: Path):
    if any(
        os.getenv(k)
        for k in ("FUNATLAS_PROJECT", "FUNATLAS_UPDATE", "DEEPSEEK_API_KEY", "FUNATLAS_DB")
    ):
        raise ValueError("Unset provider, project and external database settings for replay")
    published = read(folder / "editions.json") | read(folder / "transfer-lists.json")
    plans = read(folder / "plans.json")
    db = editions()
    questions = sample("maker", public=True)
    if plans.keys() != {r["id"] for r in questions} or db.keys() != published.keys():
        raise ValueError("Mismatched input set")
    steps = {r["id"]: restore(db["v04"], r, plans[r["id"]]) for r in questions}
    with disposable() as dsn:
        for arm, pack in db.items():
            cfg = Settings(dsn=dsn, schema="review_" + arm)
            with database(cfg, max_size=1) as pool:
                with pool.connection() as conn:
                    if conn.execute("SHOW listen_addresses").fetchone()["listen_addresses"] != "":
                        raise ValueError("Expected a Unix socket")
                    migrate(conn, cfg.schema)
                    publish(conn, pack, None)
                    edition, mode = pin(conn, pack)
                if (
                    mode != "lexical"
                    or edition != published[arm]["edition"]
                    or pack.revision != published[arm]["revision"]
                ):
                    raise ValueError("Index mismatch")
                lib = Library(pack, edition, None, pool)
                lists = {k: results(lib, v) for k, v in steps.items()}
                if lists != published[arm]["cases"]:
                    raise ValueError("Ranked candidates differ")
                print(
                    arm,
                    edition,
                    len(lists),
                    "matched questions",
                    sum(len(seq) for m in lists.values() for seq in m.values()),
                    "positions",
                )
    # Historical grades are read only after every ranking is fixed.
    alternative = cold.run(folder, db["v05"])
    if alternative != read(folder / "cold.json"):
        raise ValueError("Exploratory alternatives changed")
    history = supply.diagnose(folder, db)
    if history != read(folder.parent / "supply.json"):
        raise ValueError("The release does not contain the same observations")
    scores = compare(
        read(folder.parent / "cases.json"),
        published["v05"]["cases"],
        history["cases"],
        read(folder / "response-prospective.json"),
        facet_keys(read(folder / "map-a.json")),
        alternative,
    )
    if scores != read(folder.parent / "cold-score.json"):
        raise ValueError("Known-match results changed")
    print("Reproduced historical locations and both exploratory alternatives")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    verify(parser.parse_args().inputs)
