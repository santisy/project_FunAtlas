"""Materialize the public census and operator-only aggregate counts in disjoint fields."""

from funatlas.studio.snapshot import load
from funatlas.studio.statement_index import documents

from .census import BASE, parse
from .cohort import ROOT, fingerprint, immutable, read, require
from .coverage_scores import census, extra_checks, verify_inputs
from .paired_plan import BASE as MATCH
from .release_data import approved_note

OUT = ROOT / "supplement"


def inputs():
    evidence = read(ROOT / "published/evidence.json")
    pack = load().pack
    names = read(BASE / "assignments.json")
    study = dict(
        assignment=names,
        notes={k: approved_note(pack, k) for k, _ in documents(pack)},
        hits={name: parse(BASE / "scan" / name, packet) for name, packet in names.items()},
    )
    for field, path in (
        ("lock", "coverage-lock"),
        ("nominations", "nominations"),
        ("members", "members"),
    ):
        study[field] = read(BASE / (path + ".json"))
    require(
        fingerprint(study["lock"])
        == "05f9ac2cc9f265fe3ce90246dcb3f0264693c28fd254bd4db6cbed33082dbb19",
        "Changed diagnostic",
    )
    trials = verify_inputs(evidence, study)
    print(
        "Independent requests",
        len(trials),
        "nominations",
        sum(map(len, study["nominations"]["items"].values())),
    )
    return evidence, study


def emit():
    evidence, study = inputs()
    study["grades"] = read(BASE / "grades.json")
    study["pairs"] = read(BASE / "pair-ratings.json")
    paths = read(MATCH / "paths.json")
    # Only pre-defined route labels and counts may cross the archive boundary.
    for treatment in paths.values():
        for rows in treatment.values():
            for row in rows:
                require(
                    set(row)
                    == {"parts", "chinese", "path", "same_document", "queue_seen", "exact"},
                    "Unrecognized source attribution",
                )
    supplement = dict(
        study=study,
        sky=read(ROOT / "choices/sky-policy.json"),
        generator=read(ROOT / "choices/oracle.json"),
        paths=paths,
        stdio=read(ROOT / "acceptance/stdio.json"),
        replay=read(ROOT / "acceptance/replay.json"),
        timing=read(ROOT / "acceptance/times.json"),
    )
    totals = dict(scan=census(evidence, study), extra=extra_checks(evidence, supplement))
    immutable(OUT / "diagnostic.json", supplement)
    immutable(OUT / "results.json", totals)
    print(totals["scan"]["summary"])
    print(totals["extra"])


if __name__ == "__main__":
    emit()
