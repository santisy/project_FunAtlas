"""Hold the maker questions and final search terms fixed across a temporary review update."""

import argparse
from pathlib import Path

from funatlas.config import Settings
from funatlas.db import database
from funatlas.embedding import Encoder
from funatlas.encoder_assets import MODEL_REV
from funatlas.studio.design_dialogue import offer, writer_input
from funatlas.studio.design_evidence import Pool
from funatlas.studio.engine import Advice, Request
from funatlas.studio.indexing import publish
from funatlas.studio.retrieval import rank
from funatlas.studio.service import Library, pin
from funatlas.studio.updates import apply, decode, digest
from scripts.studio.field.audit import lines, require
from scripts.studio.field.backfill import save
from scripts.studio.field.depth_audit import audit
from scripts.studio.field.replay import read

from .recover import DEST
from .run import HERE, questions


def query(conn, lib, row):
    answer = Advice.model_validate(row["response"])
    g = answer.grounding
    scope = g.scope
    params = dict(row["request"])
    require(
        params.pop("new_project")
        and not scope.apps
        and not scope.conflict
        and not scope.revisited
        and not scope.unresolved,
        "Only anonymous, fresh requests",
    )
    req = Request(**params)
    require(
        scope.genres == [req.genre] and scope.channels == ["discussion", "review"],
        "Changed source filters",
    )
    ranks = [
        rank(
            conn,
            lib,
            phrase,
            channels=scope.channels,
            genres=scope.genres,
            balanced=scope.balanced,
            study=False,
        )
        for phrase in answer.searches
    ]
    pool = Pool(scope, answer.searches, ranks, [])
    context = writer_input(req, [], g.intent, answer.context, scope, answer.calculation)
    return [e.key for e in offer(lib.pack, pool.candidates(lib), context)]


def compare(parent, child, requests):
    cfg = Settings()
    encoder = Encoder(cfg.cache)
    with database(cfg, max_size=1) as db, db.connection() as conn:
        old = pin(conn, parent)
        require(old[1] == MODEL_REV, "Use the installed two-update vector index")

        def search(pack):
            edition, model = pin(conn, pack)
            require(model == MODEL_REV, "Wrong search encoder")
            lib = Library(pack, edition, encoder, db)
            return {r["id"]: query(conn, lib, r) for r in requests}

        before = search(parent)
        require(
            all(before[r["id"]] == r["response"]["retrieved"] for r in requests),
            "Cannot reproduce the original evidence windows",
        )
        with conn.transaction(force_rollback=True):
            result = publish(conn, child, encoder)
            require(not result["existing"], "Unexpected child index")
            after = search(child)
        require(
            pin(conn, parent) == old
            and not conn.execute(
                "SELECT 1 FROM atlas_edition WHERE dataset=%s", (child.revision,)
            ).fetchone(),
            "Parent not restored",
        )
    return dict(
        parent=parent.revision,
        child=child.revision,
        new_vectors=result["new_vectors"],
        parent_restored=True,
        after=after,
    )


def check(parent, child, requests, study):
    new = set(child.notes) - set(parent.notes)
    require(
        study["parent"] == parent.revision
        and study["child"] == child.revision
        and study["parent_restored"] is True
        and study["new_vectors"] == len(new)
        and list(study["after"]) == [q["id"] for q in questions()],
        "Invalid index report",
    )
    hits = {}
    changed = []
    for row in requests:
        label = row["id"]
        keys = study["after"][label]
        require(
            len(keys) == len(set(keys)) <= 10
            and all(
                k in child.notes
                and child.genres[child.apps[k]] == row["request"]["genre"]
                and child.sources[child.notes[k].source].channel in {"review", "discussion"}
                for k in keys
            ),
            "Invalid search scope",
        )
        if keys != row["response"]["retrieved"]:
            changed.append(label)
        if set(keys) & new:
            hits[label] = {k: i for i, k in enumerate(keys, 1) if k in new}
    return dict(changed=changed, entered=hits)


def inputs():
    base, one, two, _ = audit()
    state = apply(apply(base, one), two)
    delta = decode((DEST / "update.json").read_bytes())
    require(digest(delta) == read(DEST / "summary.json")["update"], "Changed child archive")
    child = apply(state, delta).pack
    requests = [r for r in lines(HERE / "turns.jsonl") if r.get("arm") == "update"]
    require(
        [(r["id"], r["request"]["question"]) for r in requests]
        == [(q["id"], q["question"]) for q in questions()],
        "Different questions",
    )
    return state.pack, child, requests


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--database",
        type=Path,
        help="Rebuild inside a rolled back transaction and write a fresh report",
    )
    args = cli.parse_args()
    before, after, requests = inputs()
    if args.database:
        study = compare(before, after, requests)
        result = check(before, after, requests, study)
        save(args.database, dict(**study, **result))
    else:
        study = read(DEST / "retrieval.json")
        result = check(before, after, requests, study)
        require(all(study[k] == v for k, v in result.items()), "Unexpected positions")
    print(result)


if __name__ == "__main__":
    main()
