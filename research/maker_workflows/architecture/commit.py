"""Commit the retrieval code, handbook and evaluation before the independent authors start."""

import argparse
import os
from pathlib import Path

from .common import BASE, HERE, INDEX, check, digest, fingerprint, read, save
from .requests import FAMILIES, HOME, authors, gather, lock_plans, plan, prior_sources
from .roles import answer, judge, ratings, write

ED = BASE / "edition"
SRC = Path("src/funatlas")
CODE = (
    "__init__",
    "accounting",
    "bind",
    "common",
    "compile",
    "envelopes",
    "outcomes",
    "overlap",
    "packet",
    "packet_reader",
    "requests",
    "roles",
    "trial",
    "commit",
    "prospective",
    "handbook_audit",
)


def commitment():
    material = [HERE / (k + ".py") for k in CODE]
    material.extend(
        [
            HERE / "protocol.md",
            INDEX,
            ED / "book.json",
            ED / "index.json",
            ED / "book.f32",
            ED / "bindings.json",
            ED / "clusters.json",
            ED / "public.json",
            ED / "legacy-trigrams.json",
            Path("research/evidence_loop/meter.py"),
        ]
    )
    for name, expected in read(ED / "bindings.json").items():
        path = ED / "edit" / name / "pages.psv"
        check(fingerprint(path) == expected, "Handbook edits changed")
        material.append(path)
    # Pin every production Python file present at lock. A new report cannot replace those files.
    if (HOME / "lock.json").exists():
        old = read(HOME / "lock.json")["material"]
        material.extend(Path(p) for p in old if p.startswith(str(SRC) + "/"))
    else:
        material.extend(SRC.rglob("*.py"))
    return dict(
        material={str(p): fingerprint(p) for p in sorted(material)},
        excluded=digest(sorted(prior_sources())),
    )


def seal():
    if (HOME / "lock.json").exists():
        return verify()
    # The study has no questions yet. No author activity was used to choose this seed.
    check(not HOME.exists(), "A prospective release already exists")
    manifest = commitment()
    manifest["salt"] = os.urandom(24).hex()
    save(HOME / "lock.json", manifest)
    print("Local commitment", digest(manifest), len(manifest["material"]), flush=True)
    return verify()


def verify():
    lock = read(HOME / "lock.json")
    if dict(commitment(), salt=lock["salt"]) != lock:
        raise ValueError("Protocol, engine or edition changed")
    return digest(lock)


def run(stage):
    seed = seal() if stage == "seal" else verify()
    if stage == "authors":
        for kind in FAMILIES:
            authors(seed, kind)
    elif stage == "plan":
        for kind in FAMILIES:
            gather(seed, kind)
        plan(seed)
    elif stage == "ready":
        lock_plans()
        files = {
            f"{k}/{f}": fingerprint(HOME / k / f)
            for k in FAMILIES
            for f in ("inputs.json", "membership.json", "targets.json", "focus.json", "author.json")
        }
        save(HOME / "requests.json", files)
        print("Sealed search requests", digest(files))
    elif stage == "writers":
        for family in FAMILIES:
            t = read(HOME / family / "verification.json")
            check(
                t["requests"] == digest(read(HOME / "requests.json")) and t["verified"],
                "No source replay",
            )
            check(
                t["result"] == fingerprint(HOME / family / "result/sources.json"),
                "Source rows changed",
            )
        write(seed)
    elif stage == "judges":
        answer(seed)
        judge(seed)
    elif stage == "marks":
        ratings()
    elif stage == "audit":
        from .handbook_audit import issue_audit

        issue_audit(seed)
    elif stage == "check":
        print("Verified", seed)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "action",
        choices=[
            "seal",
            "authors",
            "plan",
            "ready",
            "writers",
            "judges",
            "marks",
            "check",
            "audit",
        ],
    )
    run(ap.parse_args().action)
