"""Registered pairs on fresh prompts with a shared, digest-verified first plan."""

import argparse
import asyncio
import csv
import io
from collections import Counter
from contextlib import ExitStack
from itertools import product

from funatlas.encoder_assets import MODEL_REV
from funatlas.flash import Flash
from funatlas.studio import advisor, indexing, interactions, snapshot
from funatlas.studio.engine import Request
from research.evidence_loop.meter import Tape, exclusive

from . import confirm_hosted as first
from . import confirmation, sessions
from .bench import HERE, ROOT, read
from .bounded import BoundedTape
from .draw_controls import NEW, draw
from .meter import CAP, EngineMeter
from .prompt_seal import ORDER, digest

AUTHORS = {
    "control": "3e5e1376abd036d961b86265171d005553d4750d7741711919a78ad00dc8b6c2",
    "east": "c45879b79d65e588d4ab3c75328449575f838c77ef60f608779a4160f426de6a",
    "west": "bd0384b61fda847eeadb3ef2f040b56d31c0934d6a178e9c3cb87f804d9563f9",
}
PROTOCOL = "9c04d58696508d1bcd8461bf3def22bcdab961056aaa707a4b4df6601096d392"
POLICY = advisor.Policy(accounts="verified", design="experiment")
LOCK = HERE / "replication-lock.json"
NAME = "replicate"
SOURCE = [*first.CORE, "analysis_request", "support_check", "change_checks", "experiment_writer"]
DRIVERS = (*first.DRIVERS, "replication", "draw_controls", "bounded")
CONTROL_FIELDS = ["id", "question", "criterion", "altered", "changed_criterion"]


def signature():
    confirmation.verify()
    if digest((HERE / "second-plan.md").read_bytes()) != PROTOCOL:
        raise ValueError("Study plan mismatch")
    if {a: digest((NEW / a / "cases.tsv").read_bytes()) for a in AUTHORS} != AUTHORS:
        raise ValueError("Different authorship")
    pack = snapshot.load().pack
    if indexing.edition_id(pack, MODEL_REV) != first.EDITION:
        raise ValueError("Different snapshot")
    if draw(pack) != read(NEW / "targets.json"):
        raise ValueError("Control draw changed")
    if not interactions.load(pack):
        raise ValueError("Missing release highlights")
    return dict(
        protocol=PROTOCOL,
        method=digest((HERE / "method-replication.md").read_bytes()),
        targets=digest((NEW / "targets.json").read_bytes()),
        authors=AUTHORS,
        policy=POLICY.model_dump(),
        edition=first.EDITION,
        public=pack.revision,
        encoder=MODEL_REV,
        flash=first.FINGERPRINT,
        source={k: digest((first.BASE / (k + ".py")).read_bytes()) for k in SOURCE},
        drivers={k: digest((HERE / (k + ".py")).read_bytes()) for k in DRIVERS},
    )


def table(author, header):
    raw = (NEW / author / "cases.tsv").read_bytes()
    if digest(raw) != AUTHORS[author]:
        raise ValueError("Prompt mismatch")
    table = csv.DictReader(io.StringIO(raw.decode("utf8")), delimiter="\t", strict=True)
    rows = list(table)
    if table.fieldnames != header or any(None in r or None in r.values() for r in rows):
        raise ValueError(f"Invalid {author} table")
    return rows


def tasks():
    if signature() != read(LOCK):
        raise ValueError("Registered methods changed")
    result = {}
    sources = read(NEW / "targets.json")
    questions = table("control", CONTROL_FIELDS)
    for source, case in zip(sources, questions, strict=True):
        if source["id"] != case["id"]:
            raise ValueError("Mismatched control IDs")
        for code, key, criterion, kind in (
            ("t", "question", "criterion", "target"),
            ("x", "altered", "changed_criterion", "change"),
        ):
            result[code + case["id"][1:]] = dict(
                question=case[key], criterion=case[criterion], genre=source["genre"], kind=kind
            )
    for author in ("east", "west"):
        rows = table(author, first.FIELDS)
        if [(r["genre"], r["kind"]) for r in rows] != list(product(ORDER, ("source", "design"))):
            raise ValueError(f"Wrong sequence from {author}")
        for i, r in enumerate(rows, 1):
            lengths = [bool(r[k].strip()) for k in ("brief", "observation", "followup")]
            if lengths != [r["kind"] == "design"] * 3:
                raise ValueError("Incorrect fields")
            result[f"{author[0]}{i:02}"] = r
    for item in result.values():
        if not item["criterion"].strip():
            raise ValueError("Missing criterion")
        for request in sessions.requests(item):
            if set(request) - {
                "new_project",
                "genre",
                "brief",
                "channel",
                "observation",
                "question",
            }:
                raise ValueError("Non-task field in model input")
            Request.model_validate({k: v for k, v in request.items() if k != "new_project"})
    if len({r["question"].casefold().strip() for r in result.values()}) != 72:
        raise ValueError("Unexpected number of distinct prompts")
    return result


class PairTape:
    """Only the first planner has a common tape. All replies and follow-ups remain private."""

    def __init__(self, name, q, arm, live, *, start):
        folder = ROOT / "calls" / name / q
        self.shared = Tape(folder / "plan", f"{name}-{q}-plan", live if start else None)
        self.private = BoundedTape(folder / arm, f"{name}-{q}-{arm}", live)
        self.calls = []

    def __call__(self, stage, body):
        target = self.shared if stage == "understand" and not self.private.calls else self.private
        reply = target(stage, body)
        self.calls.append(target.calls[-1])
        return reply

    @property
    def cost(self):
        return self.shared.cost + self.private.cost

    def complete(self):
        self.private.complete()
        self.shared.complete()
        if not self.shared.calls or self.shared.calls + self.private.calls != self.calls:
            raise ValueError("Unaccounted call")


def save(path, value):
    if path.exists():
        if read(path) != value:
            raise ValueError("Replay changed a result")
    else:
        exclusive(path, value)


async def compare(lib, items, meter, workers):
    dest = ROOT / NAME
    dest.mkdir(exist_ok=True, parents=True)
    limit = asyncio.Semaphore(workers)
    offsets = Counter()

    async def pair(q, index):
        async with limit:
            rows = {}
            params = sessions.requests(items[q])
            order = sessions.ARMS if index % 2 == 0 else sessions.ARMS[::-1]
            for arm in order:
                tape = PairTape(NAME, q, arm, meter, start=arm == order[0])
                row = await sessions.run_client(lib, tape, arm, params, POLICY)
                row.update(
                    shared_calls=len(tape.shared.calls),
                    shared_cost=tape.shared.cost,
                    first=arm == order[0],
                )
                save(dest / (q + "-" + arm + ".json"), row)
                rows[arm] = row
            left, right = rows.values()
            n = left["shared_calls"]
            if left["turns"][0]["digests"][:n] != right["turns"][0]["digests"][:n]:
                raise ValueError("Divergent shared plan")
            print(
                q,
                sum(t["calls"] for t in rows.values()) - n,
                round((left["cost"] + right["cost"] - left["shared_cost"]) / 1e8, 6),
                sum(bool(t["error"]) for v in rows.values() for t in v["turns"]),
                flush=True,
            )
            return q, rows

    work = []
    for q, item in items.items():
        kind = item["kind"]
        work.append(pair(q, offsets[kind]))
        offsets[kind] += 1
    results = dict(await asyncio.gather(*work))
    save(dest / "results.json", results)


def run(items, hosted, workers):
    with sessions.temporary() as lib, ExitStack() as stack:
        if lib.edition != first.EDITION:
            raise ValueError("Unexpected edition")
        _ = lib.statements
        meter = EngineMeter(stack.enter_context(Flash()), ceiling=CAP) if hosted else None
        asyncio.run(compare(lib, items, meter, workers))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["lock", "verify", "run", "panel", "score"])
    parser.add_argument("--hosted", action="store_true")
    parser.add_argument("--workers", type=int, choices=[1, 2, 3], default=3)
    args = parser.parse_args()
    if args.command == "lock":
        exclusive(LOCK, signature())
        print("Sealed", digest(LOCK.read_bytes()))
    else:
        cases = tasks()
        print("Verified", Counter(r["kind"] for r in cases.values()), flush=True)
        if args.command == "run":
            run(cases, args.hosted, args.workers)
        elif args.command in ("panel", "score"):
            first.panels(NAME, cases, scoring=args.command == "score")
