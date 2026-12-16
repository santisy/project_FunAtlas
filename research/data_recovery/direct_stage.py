"""Issue only individually endorsed additions, downstream of every original sample decision."""

import argparse
from collections import Counter
from itertools import batched
from pathlib import Path

from funatlas.studio.updates import MAX_ROWS
from research.label_recovery.panel import check
from scripts.studio.field.selection import clean_key

from . import edition, public_edition, single_audit, single_stage, supplement
from .queue import PARENT, file_hash
from .receipts import digest
from .source_validation import verify_sources

FORMAT = "funatlas-unanimous-supplement-1"


def workflow(name):
    check(name in public_edition.INDIVIDUAL, "Unknown individual supplement")
    if name == "alternate":
        from . import alternate_audit as method
    else:
        from . import review_census as method

    return method, public_edition.panel_name(name)


def proof(name):
    method, wave = workflow(name)
    return dict(output=file_hash(Path(__file__)), audit=file_hash(method.paths(wave)[3]))


def unanimous(votes):
    return {
        uid
        for uid, pair in votes.items()
        if len(pair) == 2 and all(tuple(row) == (1, 1, 1, 1, 1) for row in pair)
    }


def public(name, meta):
    method, wave = workflow(name)
    report, candidates, votes = method.public(wave)
    passing = unanimous(votes)
    omitted = meta["repeated"]
    used = passing - set(omitted)
    counts = meta["counts"]
    check(
        meta["format"] == FORMAT
        and meta["stage"] == name
        and meta["individual"] is True
        and meta["proof"] == proof(name)
        and candidates.keys() == votes.keys()
        and report["counts"]["paired"] == len(passing)
        and omitted == sorted(set(omitted))
        and set(omitted) <= passing
        and counts["passed"] == len(used)
        and counts["repeated_claim"] == len(omitted)
        and counts["held"] == len(votes) - len(passing),
        "Individual release changed eligibility or omitted a decision",
    )
    # Public replay consumes exactly this set. A valid grade is required for every key.
    return {uid: candidates[uid] for uid in used}, {uid: votes[uid] for uid in used}


def select(wave, triples, candidates, votes, seen):
    check(candidates.keys() == votes.keys(), "Incomplete census")
    expected = unanimous(votes)
    used, repeated = set(), set()
    entries, sources = [], []
    for ref, result, source in triples:
        uid = single_audit.mask(wave, ref["item"])
        check(uid in candidates and uid not in used, "Unexpected census record")
        used.add(uid)
        if uid not in expected:
            continue
        check(
            ref["route"] == "prioritize" and result["key"] == source["key"] == ref["item"],
            "Control or displaced source",
        )
        if wave == "remainder":
            proposal = supplement.Candidate(ref, result, result["scope"], wave, uid, votes[uid])
            check(supplement.reviewed(proposal, individual=True), "Ineligible earlier review")
            entry = supplement.convert(proposal, source)
        else:
            entry = single_stage.convert(wave, ref, result, True, source)
        text = clean_key(entry[0].note.statement)
        if text in seen:
            repeated.add(uid)
            continue
        seen.add(text)
        entries.append(entry)
        sources.append(source)
    check(
        used == candidates.keys() and len(entries) + len(repeated) == len(expected),
        "Lost or repeated record",
    )
    return entries, sources, sorted(repeated)


def stage(name, previous, *, write=False):
    method, wave = workflow(name)
    info, chain = edition.read(previous)
    check(
        name not in chain and (wave == "alternate" or wave in chain),
        "Missing original wave or repeated supplement",
    )
    state = edition.load(previous)
    triples, counts = method.run(wave, write=write)
    audit, candidates, votes = method.public(wave)
    check(counts == audit["counts"], "Altered paired readings")
    seen = {clean_key(n.statement) for n in state.pack.notes.values()}
    entries, sources, repeated = select(wave, triples, candidates, votes, seen)
    check(entries, "No new individually endorsed observations")
    verify_sources(sources)
    columns = supplement.FIELDS if wave == "remainder" else single_stage.FIELDS
    lines = ["\t".join(columns), *["\t".join(row) for _, _, row in entries]]
    files = {"reviews.tsv": ("\n".join(lines) + "\n").encode("ascii")}
    child = state
    for index, group in enumerate(batched(entries, MAX_ROWS), 1):
        child, files[f"update-{index:03d}.json"] = supplement.supplement(child, group)
    meta = dict(
        format=FORMAT,
        stage=name,
        parent=info["revision"],
        baseline=PARENT,
        child=child.pack.revision,
        proof=proof(name),
        individual=True,
        repeated=repeated,
        files={key: digest(raw) for key, raw in files.items()},
        counts=dict(
            passed=len(entries),
            held=counts["withheld"],
            repeated_claim=len(repeated),
            games=len({item.app for item, _, _ in entries}),
        ),
    )
    eligible, _ = public(name, meta)
    check(eligible.keys() == {row[5] for _, _, row in entries}, "Omitted endorsed entry")
    supplement.store(supplement.DEST / name, files, meta, write=write)
    replayed, _, totals = public_edition.replay(state, name)
    check(
        replayed.pack.revision == child.pack.revision
        and not replayed.high_water
        and totals == Counter({True: len(entries)}),
        "Individual supplement did not replay exactly",
    )
    print(name, meta["counts"], child.pack.revision)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("name", choices=public_edition.INDIVIDUAL)
    cli.add_argument("--previous", required=True)
    cli.add_argument("--write", action="store_true")
    stage(**vars(cli.parse_args()))
