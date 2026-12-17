"""One frozen, end-to-end comparison of anonymous player-account consultation."""

import argparse
import asyncio
import csv
import io
from collections import Counter
from contextlib import ExitStack

from funatlas.encoder_assets import MODEL_REV
from funatlas.flash import Flash
from funatlas.studio import advisor, indexing, snapshot
from funatlas.studio.engine import Request
from research.evidence_loop.meter import exclusive

from . import confirm_hosted as first
from . import confirmation, replication, sessions
from .bench import HERE, ROOT, read
from .bridge_draw import NEW, draw
from .meter import EngineMeter
from .prompt_seal import ORDER, digest

AUTHORS = {
    "control": "9fdc2a78840e4f1043a4d0f139eaac69bcebbcdb49ebcd9a9d7880357b4ff693",
    "free": "1dd74b401b2519558d8de1e16f43a928074b799140278ee7f0e5588c47361b69",
}
PLANS = {
    "bridge-plan": "f96441a7f9ddd776e7e46e8448a8b424fd53cd219ab85a03584e265c7e880aa9",
    "claim-amendment": "64a1ab3bb433d4b756600998c67efa6302d5339d25d7fea4178f086ee6be6c6a",
    "reader-choice": "b9c43f30ebb56544f85c66a89db4fbb3a35119efc601ad4d5cbbc0a8814d9204",
}
POLICY = advisor.Policy(accounts="passages")
NAME = "bridge"
LOCK = HERE / "bridge-lock.json"


def signature():
    confirmation.verify()
    if {a: digest((NEW / a / "cases.tsv").read_bytes()) for a in AUTHORS} != AUTHORS:
        raise ValueError("Unrecognized prompt input")
    if {p: digest((HERE / (p + ".md")).read_bytes()) for p in PLANS} != PLANS:
        raise ValueError("Different decision plan")
    pack = snapshot.load().pack
    if indexing.edition_id(pack, MODEL_REV) != first.EDITION or draw(pack) != read(
        NEW / "targets.json"
    ):
        raise ValueError("Different edition or target")
    return dict(
        authors=AUTHORS,
        plans=PLANS,
        targets=digest((NEW / "targets.json").read_bytes()),
        policy=POLICY.model_dump(),
        edition=first.EDITION,
        public=pack.revision,
        encoder=MODEL_REV,
        flash=first.FINGERPRINT,
        source={
            k: digest((first.BASE / (k + ".py")).read_bytes())
            for k in (*replication.SOURCE, "passage_answer")
        },
        drivers={
            k: digest((HERE / (k + ".py")).read_bytes())
            for k in (*replication.DRIVERS, "bridge", "bridge_draw")
        },
    )


def rows(author, fields):
    raw = (NEW / author / "cases.tsv").read_bytes()
    if digest(raw) != AUTHORS[author]:
        raise ValueError("Prompt changed")
    data = csv.DictReader(io.StringIO(raw.decode("utf8")), delimiter="\t", strict=True)
    values = list(data)
    if data.fieldnames != fields or any(
        None in row or not all(v and v.strip() for v in row.values()) for row in values
    ):
        raise ValueError("Unexpected author schema")
    return values


def tasks():
    if signature() != read(LOCK):
        raise ValueError("Frozen method or data changed")
    items = {}
    for target, row in zip(
        read(NEW / "targets.json"), rows("control", replication.CONTROL_FIELDS), strict=True
    ):
        if target["id"] != row["id"]:
            raise ValueError("Wrong target sequence")
        for code, question, criterion, kind in [
            ("t", "question", "criterion", "target"),
            ("x", "altered", "changed_criterion", "change"),
        ]:
            items[code + row["id"][1:]] = dict(
                question=row[question], criterion=row[criterion], kind=kind, genre=target["genre"]
            )
    for i, (genre, row) in enumerate(
        zip(ORDER, rows("free", ["genre", "question", "criterion"]), strict=True), 1
    ):
        if row["genre"] != genre:
            raise ValueError("Incorrect genre")
        items[f"f{i:02}"] = dict(row, kind="source")
    if len({v["question"].casefold().strip() for v in items.values()}) != 30:
        raise ValueError("Invalid question count")
    for item in items.values():
        (request,) = sessions.requests(item)
        if set(request) != {"genre", "new_project", "question", "channel"}:
            raise ValueError("Unexpected fields for hosted calls")
        Request.model_validate({k: v for k, v in request.items() if k != "new_project"})
    return items


async def run(lib, items, meter):
    dest = ROOT / NAME
    dest.mkdir(exist_ok=True)
    replication.save(dest / "tasks.json", items)
    limit = asyncio.Semaphore(3)
    offsets = Counter()

    async def pair(q, index):
        async with limit:
            arms = {}
            params = sessions.requests(items[q])
            order = sessions.ARMS if index % 2 == 0 else sessions.ARMS[::-1]
            for arm in order:
                tape = replication.PairTape(NAME, q, arm, meter, start=arm == order[0])
                row = await sessions.run_client(lib, tape, arm, params, POLICY)
                row.update(
                    shared_calls=len(tape.shared.calls),
                    shared_cost=tape.shared.cost,
                    first=arm == order[0],
                )
                replication.save(dest / f"{q}-{arm}.json", row)
                arms[arm] = row
            a, b = arms.values()
            n = a["shared_calls"]
            if (
                n != b["shared_calls"]
                or a["turns"][0]["digests"][:n] != b["turns"][0]["digests"][:n]
            ):
                raise ValueError("Unmatched plans")
            print(q, round((a["cost"] + b["cost"] - a["shared_cost"]) / 1e8, 6), flush=True)
            return q, arms

    work = []
    for q, t in items.items():
        kind = t["kind"]
        work.append(pair(q, offsets[kind]))
        offsets[kind] += 1
    results = dict(await asyncio.gather(*work))
    replication.save(dest / "results.json", results)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["lock", "verify", "run", "panel", "score"])
    ap.add_argument("--hosted", action="store_true")
    args = ap.parse_args()
    if args.command == "lock":
        exclusive(LOCK, signature())
        print("Sealed", digest(LOCK.read_bytes()))
    else:
        cases = tasks()
        print("Verified", Counter(r["kind"] for r in cases.values()), flush=True)
        if args.command == "run":
            with sessions.temporary() as lib, ExitStack() as stack:
                if lib.edition != first.EDITION:
                    raise ValueError("Unexpected edition")
                _ = lib.statements
                meter = EngineMeter(stack.enter_context(Flash())) if args.hosted else None
                asyncio.run(run(lib, cases, meter))
        elif args.command in ("panel", "score"):
            first.panels(NAME, cases, scoring=args.command == "score")
