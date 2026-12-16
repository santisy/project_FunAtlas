"""Reconstruct the development comparison or verify its redacted, offline scorecard."""

import argparse
import json
import sqlite3
from collections import Counter
from contextlib import closing
from itertools import batched
from pathlib import Path
from typing import get_args

from funatlas.flash import MODEL, Completion, Usage, request_digest
from funatlas.studio.billing import FINGERPRINT
from funatlas.studio.depth import current_pack
from funatlas.studio.design_model import METER
from funatlas.studio.fieldwork import Observation
from funatlas.studio.pack import rows

from .audit import PUBLIC, require, tsv
from .entailment import EFFORT, ISSUES, decisions, prompt
from .replay import Candidate, read
from .selection import FORMATTING, Fragment


def inputs(capture: Path, preview: Path, truth: dict):
    pack = current_pack()
    data = {}
    for row in rows(preview / "observations.jsonl", Observation):
        note = row.note
        if note.key not in truth:
            continue
        stream = (
            row.sample.split("-recent-")[0] + "-recent" if "-recent-" in row.sample else row.sample
        )
        page = read(capture / str(row.app) / f"{stream}.json")
        original = next(x["text"] for x in page["records"] if x["sha256"] == note.digest)
        require(note.span.check(original.encode()), "Changed development source")
        text = original.encode()[note.span.start : note.span.end].decode()
        excerpt = Fragment(
            row.source,
            note.span,
            FORMATTING.sub("", text) if row.transition else text,
            row.sample,
            0,
            pack.catalog[row.app].title,
            original.partition("\n")[0][:140] if row.transition else "",
        )
        data[note.key] = Candidate(excerpt, row)
    return [data[key] for key in truth]


def recover(db: sqlite3.Connection, private: Path, group, setting):
    message = prompt(list(group), setting)
    key = request_digest(message)
    matches = db.execute(
        """SELECT model, fingerprint, prompt, cached, generated, finish, ms FROM requests
        WHERE stage = ? AND digest = ?""",
        (f"field04-probe-{setting}", key),
    ).fetchall()
    require(len(matches) == 1, "Missing or repeated development request")
    model, fingerprint, incoming, cached, generated, finish, ms = matches[0]
    require(model == MODEL and fingerprint == FINGERPRINT, "Unrecognized development model")
    usage = Usage(
        prompt_tokens=incoming, prompt_cache_hit_tokens=cached, completion_tokens=generated
    )
    if finish == "stop":
        response = Completion.model_validate_json(
            (private / "receipts" / f"{key}.json").read_bytes()
        )
        require(
            response.model == model
            and response.input_sha256 == key
            and response.fingerprint == fingerprint
            and response.finish == finish
            and response.usage == usage,
            "Mismatched study receipt",
        )
        results = decisions(response.content, len(group))
    elif finish == "length":
        results = ["incomplete"] * len(group)
    else:
        raise ValueError("Unknown completion status")
    return {
        "input_sha256": key,
        "finish": finish,
        "usage": usage.model_dump(),
        "ms": ms,
        "judgments": [[i.row.note.key, r] for i, r in zip(group, results, strict=True)],
    }


def batch_size(setting):
    return 6 if setting in ("off", "low", "high") else 3


def rebuild(data: list, private: Path, ledger: Path):
    with closing(sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        return {
            s: [recover(db, private, batch, s) for batch in batched(data, batch_size(s))]
            for s in get_args(EFFORT)
        }


def score(truth: dict, settings: dict):
    require(set(settings) == set(get_args(EFFORT)), "Missing approach")
    scores = {}
    seen = set()
    for setting, calls in settings.items():
        n = batch_size(setting)
        totals = Counter()
        for expected, c in zip(batched(truth, n), calls, strict=True):
            digest = c["input_sha256"]
            require(len(digest) == 64 and digest not in seen, "Repeated call")
            seen.add(digest)
            finished = c["finish"] == "stop"
            require(finished or c["finish"] == "length", "Unknown status")
            cost = Usage.model_validate(c["usage"])
            totals["prompt"] += cost.prompt_tokens
            totals["cached"] += cost.prompt_cache_hit_tokens
            totals["generated"] += cost.completion_tokens
            totals["truncated_batches"] += int(not finished)
            for reference, (key, judgment) in zip(expected, c["judgments"], strict=True):
                require(key == reference, "Unpaired development observation")
                require(
                    judgment in ISSUES | {"invalid"} if finished else judgment == "incomplete",
                    "Invalid decision or use of incomplete output",
                )
                if judgment in {"incomplete", "invalid"}:
                    totals[truth[key] + "_unresolved"] += 1
                else:
                    totals[truth[key] + ("_accepted" if judgment == "yes" else "_rejected")] += 1
        scores[setting] = {"batch_size": n, "requests": len(calls), **totals}
    return scores


def verify(path: Path = PUBLIC):
    truth = {r["key"]: r["decision"] for r in tsv(path / "steam-spot.tsv")}
    require(Counter(truth.values()) == {"pass": 18, "hold": 18}, "Wrong diagnostic sample")
    study = read(path / "gate-study.json")
    require(study["model"] == MODEL and study["fingerprint"] == FINGERPRINT, "Wrong deployment")
    require(study["scores"] == score(truth, study["runs"]), "Changed scores")
    return study["scores"]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--preview", type=Path)
    cli.add_argument("--capture", type=Path)
    cli.add_argument("--private", type=Path)
    cli.add_argument("--ledger", type=Path, default=METER)
    cli.add_argument("--root", type=Path, default=PUBLIC)
    opts = cli.parse_args()
    paths = (opts.preview, opts.capture, opts.private)
    if any(paths):
        if not all(paths):
            cli.error("Reconstruction needs a private preview, capture and receipt directory.")
        truth = {r["key"]: r["decision"] for r in tsv(opts.root / "steam-spot.tsv")}
        data = inputs(opts.capture, opts.preview, truth)
        runs = rebuild(data, opts.private, opts.ledger)
        study = {
            "model": MODEL,
            "fingerprint": FINGERPRINT,
            "runs": runs,
            "scores": score(truth, runs),
        }
        (opts.root / "gate-study.json").write_text(json.dumps(study, indent=2) + "\n")
    print(json.dumps(verify(opts.root), indent=2))


if __name__ == "__main__":
    main()
