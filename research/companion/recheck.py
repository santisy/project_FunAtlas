"""Keep the original graded cases and account separately for a diagnostic retrieval replay."""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
from pathlib import Path

from funatlas.config import Settings
from funatlas.embedding import Encoder
from funatlas.flash import MODEL, Completion, request_digest
from funatlas.studio.billing import FINGERPRINT, charged, reserved
from research.decision_evidence.transfer.search import fuse
from scripts.companion.knowledge import load
from scripts.companion.search import Query, Scope, Search
from scripts.companion.semantic import Semantic

from . import examples as ex
from .meter import HERE, WORK, digest, read, save
from .protocol import identities, require
from .run import mix, pack, store_gzip
from .score import costs

FOLDER = WORK / "diagnostic"
LANES = ("plain-terms", "companion-terms", "hybrid-terms", "across")


def replies(packet):
    return {
        (r["stage"], r["id"]): Completion.model_validate(r["reply"]) if r["reply"] else None
        for r in packet["receipts"]
    }


def across(s, case, phrase):
    pool = set(s.public)
    prompts = [case["text"], phrase]
    lexical = [list(s._lexical(t, pool, 80)) for t in prompts]
    if case["memory"]:
        prompts.append(case["memory"]["statement"])
    lists = [s.vectors.rank(t, pool) for t in prompts]
    keys = []
    seen = set()
    for key in fuse(*lexical, *lists):
        tag = s.k.pack.notes[key].digest
        if tag not in seen:
            seen.add(tag)
            keys.append(key)
        if len(keys) == 8:
            break
    return tuple(keys)


def project(path, original):
    previous = replies(original)
    k = load()
    out = []
    with (
        closing(Search(k)) as local,
        closing(Search(k, Semantic(k, Encoder(Settings().cache), path))) as dense,
    ):
        for case in original["inputs"]["rows"]:
            i = case["id"]
            phrase = None
            notes = {}
            if case["text"]:
                phrase = ex.output(previous["ex-terms", i])["terms"]
                require(ex.safe(phrase, 2, 1200), "Invalid phrase")
                query = Query(text=phrase, scope=Scope(genre=case["genre"]), limit=8)
                for mode in LANES:
                    s = dense if mode in ("hybrid-terms", "across") else local
                    if mode == "across":
                        keys = across(s, case, phrase)
                    else:
                        plain = mode == "plain-terms"
                        keys = s.run(
                            query, public=True, auto=not plain, plain=plain, subject=case["text"]
                        ).keys
                    notes[mode] = dict(keys=list(keys), rows=s.model_rows(keys))
                    if case["terms"] and mode in case["lists"]:
                        require(
                            phrase == case["terms"]
                            and notes[mode]["rows"] == case["lists"][mode]["rows"],
                            "Retained list changed.",
                        )
            else:
                notes = {k: dict(keys=[], rows=[]) for k in LANES}
            out.append(dict(id=i, text=case["text"], terms=phrase, lists=notes))
    return dict(prior=digest(original), edition=k.revision, rows=out)


def by_arm(case, answers):
    for method, bucket in case["lists"].items():
        notes = bucket["rows"]
        selection = None
        status = "missing"
        if notes:
            choice = ex.output(answers["ex-read", ex.list_id(case, notes)])
            if set(choice) == {"id"}:
                selection = next((i for i, x in enumerate(notes) if x["id"] == choice["id"]), None)
            status = "declined" if choice == {"id": None} else "invalid"
        for label, pos in (("first", 0 if notes else None), ("reader", selection)):
            arm = method + "-" + label
            if pos is None:
                yield arm, dict(key=None, status=status), None
            else:
                yield arm, dict(key=bucket["keys"][pos], status="supplied"), notes[pos]["text"]


def judges(data, answers):
    for case in data["rows"]:
        terms = {text for _, _, text in by_arm(case, answers) if text}
        for text in sorted(terms):
            for j, rubric in enumerate(ex.RUBRICS):
                yield (
                    f"ex-fit-{j}",
                    ex.grade_id(case, text),
                    ex.ask(rubric, dict(question=case["text"], example=text), 40),
                )


def tally(data, answers):
    totals = {}
    items = []
    for case in data["rows"]:
        ratings = {}
        for arm, entry, text in by_arm(case, answers):
            votes = (
                [ex.grade(answers[f"ex-fit-{j}", ex.grade_id(case, text)]) for j in range(2)]
                if text
                else []
            )
            status = (
                "direct"
                if votes == ["direct", "direct"]
                else ("mixed" if len(set(votes)) > 1 else votes[0])
                if votes
                else entry["status"]
            )
            totals.setdefault(arm, Counter())[status] += 1
            ratings[arm] = dict(**entry, votes=votes)
        items.append(dict(id=case["id"], ratings=ratings))
    return dict(totals=totals, items=items)


def screen(tasks, previous):
    for label, key, body in tasks:
        if (label, key) in previous:
            prior = previous[label, key]
            require(
                prior is not None and request_digest(body) == prior.input_sha256, "Invalid reuse."
            )
        else:
            yield ("dc-" + label[3:], key, body)


def rename(extras):
    return {("ex-" + label[3:], k): v for (label, k), v in extras.items()}


def verify(original, doc):
    data = doc["inputs"]
    old = replies(original)
    more = replies(doc)
    require(
        data["prior"] == digest(original) and len(more) == len(doc["receipts"]),
        "Source archive mismatch.",
    )
    by_id = {r["id"]: r for r in original["inputs"]["rows"]}
    k = load()
    require(
        len(by_id) == len(data["rows"]) == 120 and data["edition"] == k.revision, "Invalid release."
    )
    with closing(Search(k)) as search:
        for i, c in zip(by_id, data["rows"], strict=True):
            require(i == c["id"] and c["text"] == by_id[i]["text"], "Changed brief.")
            if c["text"]:
                require(c["terms"] == ex.output(old["ex-terms", i])["terms"], "Changed words.")
            for v in c["lists"].values():
                require(v["rows"] == search.model_rows(tuple(v["keys"])), "Unexpected note.")
    answers = {**old, **rename(more)}
    readers = list(screen(ex.readers(data), old))
    grades = list(screen(judges(data, answers), old))
    require(
        identities(readers) == read(HERE / "recheck-reader.json")["requests"]
        and digest(data) == read(HERE / "recheck-reader.json")["data"],
        "Candidate seal changed.",
    )
    require(identities(grades) == read(HERE / "recheck-judge.json")["requests"], "Ratings changed.")
    tasks = readers + grades
    require(len(tasks) == len(more), "Unexpected number of calls.")
    for stage, i, body in tasks:
        r = more[stage, i]
        if r:
            require(
                r.input_sha256 == request_digest(body)
                and r.model == MODEL
                and r.fingerprint == FINGERPRINT
                and charged(r) <= reserved(body),
                "Invalid new receipt.",
            )
    return dict(
        **tally(data, answers), calls=costs(more), lost=sum(v is None for v in more.values())
    )


def run(phase, path):
    old = ex.unpack(HERE / "examples.json.gz")
    prev = replies(old)
    if phase == "verify":
        packet = ex.unpack(HERE / "recheck.json.gz")
        if path:
            require(project(path, old) == packet["inputs"], "Reranking changed.")
        require(
            verify(old, packet) == read(HERE / "recheck-results.json"),
            "Diagnostic results changed.",
        )
        print("Verified", len(packet["receipts"]), "additional receipts.")
        return
    if phase == "prepare":
        if not path or not path.is_file():
            raise ValueError("Choose the verified vector file.")
        save(FOLDER / "input.json", project(path, old))
    data = read(FOLDER / "input.json")
    reads = list(screen(ex.readers(data), prev))
    seal = dict(data=digest(data), requests=identities(reads), n=len(reads))
    if phase == "prepare":
        save(FOLDER / "reader.json", seal)
        print(seal)
        return
    require(read(HERE / "recheck-reader.json") == seal, "Invalid request seal.")
    extra = mix(reads, live=phase == "reader")
    grades = list(screen(judges(data, {**prev, **rename(extra)}), prev))
    seal = dict(requests=identities(grades), n=len(grades))
    if phase == "reader":
        save(FOLDER / "judge.json", seal)
        print(seal)
        return
    require(read(HERE / "recheck-judge.json") == seal, "Invalid grade seal.")
    extra.update(mix(grades, live=True))
    packet = pack(data, extra)
    result = verify(old, packet)
    save(FOLDER / "results.json", result)
    store_gzip(FOLDER / "recheck.json.gz", packet)
    print(result["totals"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "step", choices=("prepare", "reader", "judge", "verify"), nargs="?", default="verify"
    )
    p.add_argument("--live", action="store_true")
    p.add_argument("--vectors", type=Path)
    args = p.parse_args()
    if args.live != (args.step in {"reader", "judge"}):
        p.error("Only the two metered stages reader and judge require --live.")
    run(args.step, args.vectors)
