"""Screen the complete alternate draw, check priority passages and replay provider costs."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import batched
from pathlib import Path

from funatlas.studio import billing, usage
from research.label_recovery.panel import same_or_new
from scripts.studio.field import decision_ledger as decision
from scripts.studio.field import decision_screen
from scripts.studio.field.decision_cloud import Decisions
from scripts.studio.field.selection import clean_key

from . import alternate_windows as windows
from . import cohort_expenses as costs
from . import (
    constraints,
    decision_pass,
    entailment,
    expansion,
    expenses,
    inventory,
    receipts,
    reread,
    routing,
    single_screen,
    transport,
)
from .cards import Card
from .expenses import require
from .queue import PARENT, file_hash
from .reading import Item
from .receipts import canonical, digest

VERSION = "funatlas-alternate-pass-1"
STAGE = "alternate"
PLAN = Path(__file__).with_name("alternate-plan.md")
DIRECTORY = decision_pass.PRIVATE / "alternate-pass"
OUTPUT = costs.OUTPUT / "alternate.json"


def method():
    """Check the public registration without opening a private source or provider."""
    for name in ("policy.json", "thresholds.json"):
        require((routing.PUBLIC / name).is_file(), "Missing screen registration")
    routing.register()
    inventory_seal = decision.decode(inventory.MANIFEST.read_bytes())
    results = routing.PUBLIC / "confirm-results.json"
    confirmation = decision.decode(results.read_bytes())
    require(
        file_hash(inventory.MANIFEST) == windows.older.INVENTORY_SHA256
        and inventory_seal["routing"] == file_hash(routing.PUBLIC / "thresholds.json")
        and inventory_seal["policy_results"] == file_hash(results)
        and confirmation["can_defer"] is True
        and routing.passed(confirmation["results"]["all"]["strategies"]["revised"])
        and decision.LIMIT == 100 * decision.UNITS,
        "Unqualified screen or changed limit",
    )
    pricing = (decision, receipts, expenses, costs, billing, usage)
    return dict(
        policy=file_hash(PLAN),
        parent=PARENT,
        code=file_hash(Path(__file__)),
        draw=file_hash(windows.PUBLIC),
        selection=file_hash(Path(windows.__file__)),
        screening=file_hash(Path(decision_pass.__file__)),
        routing=inventory_seal["routing"],
        extraction=single_screen.method(),
        pricing=digest(canonical([file_hash(Path(m.__file__)) for m in pricing])),
    )


def _private(name, raw, write=False):
    path = DIRECTORY / name
    if write and not path.exists():
        decision.check_path(path, creating=True)
        same_or_new(path, raw)
    decision.check_path(path)
    require(path.read_bytes() == raw, "Changed alternate artifact")
    return digest(raw)


def _frame(*, register=False):
    protocol = method()
    draw = decision.decode(windows.PUBLIC.read_bytes())
    selection = windows.panel.HERE / "seal.json"
    inputs = decision.decode(selection.read_bytes())["inputs_sha256"]
    require(
        draw["format"] == "funatlas-alternate-windows-1"
        and draw["complete"] is True
        and draw["through"] == windows.older.TOTAL
        and draw["parent"] == PARENT
        and draw["inventory_sha256"] == windows.older.INVENTORY_SHA256
        and draw["inputs_sha256"] == windows.SELECTION == file_hash(selection)
        and inputs["receipts"] == file_hash(windows.FIELD / "receipts.jsonl")
        and inputs["decisions"] == file_hash(windows.FIELD / "decisions.tsv")
        and draw["sample_sha256"] == windows.LOCATORS
        and draw["bound_batches"] == 16008,
        "Incomplete or unbound alternate draw",
    )
    decision.check_path(windows.OUTPUT)
    data = windows.OUTPUT.read_bytes()
    windows._seal_outputs(draw, data, False)
    require(
        draw["queue"] == digest(data) and draw["bytes"] == len(data),
        "Changed alternate queue",
    )
    rows = [decision.decode(line) for line in data.splitlines()]
    keys, seen = set(), set()
    requests = {}
    for i, row in enumerate(rows, 1):
        passage = row["passage"]
        Item(row["key"], passage).public_safe()
        key = digest(decision_screen.message(passage))
        span = digest(passage.encode())
        tokens = (row["source"]["sha256"], span, digest(clean_key(passage).encode()))
        require(
            row["priority"] == i
            and row["span"]["sha256"] == span
            and row["key"] == f"{row['source']['key']}-{span[:10]}"
            and row["key"] not in keys
            and key not in requests
            and seen.isdisjoint(tokens),
            "Repeated or changed alternate input",
        )
        keys.add(row["key"])
        seen.update(tokens)
        requests[key] = row
    require(len(requests) == draw["eligible"] > 0, "Incomplete alternate queue")
    if register:
        # Reconstruct the old submissions and all exclusions before the first live request.
        require(
            windows.build(verify=True) == draw and method() == protocol,
            "Historical replay changed",
        )
        receipts.private_root(DIRECTORY)
        decision.check_path(DIRECTORY / "screen.jsonl", creating=True)
    _private("method.json", canonical(protocol) + b"\n", register)
    return protocol, requests


def _account(db, *, live=False):
    account = db.execute(
        """SELECT version,cap,used,stopped FROM account WHERE id=1
        AND used=(SELECT coalesce(sum(units),0) FROM calls)"""
    ).fetchone()
    require(
        account
        and account["version"] == decision.VERSION
        and 0 <= account["used"] <= account["cap"] == decision.LIMIT == 100 * decision.UNITS
        and account["stopped"] in (0, 1),
        "Unreconciled Decision account",
    )
    if live and account["stopped"]:
        raise decision.BudgetStop("Global Decision limit reached")


def _send(requests, project, workers):
    ledger = decision.Ledger()
    safe = transport.ReservedDecision(ledger)
    with ledger.db() as db:
        _account(db, live=True)
        pending = []
        for key, row in requests.items():
            prior = db.execute("SELECT * FROM calls WHERE digest=? ORDER BY id", (key,)).fetchall()
            if prior:
                costs.decision_charges(prior, STAGE)
                status = prior[-1]["status"]
                require(status == "ok" or expenses.failure(status), "Incomplete screen receipt")
            else:
                pending.append(row)
    if not pending:
        return
    with Decisions(project) as client, ThreadPoolExecutor(max_workers=workers) as pool:

        def send(row):
            try:
                decision_pass.classify(safe, client, STAGE, row)
            except transport.Unresolved:
                # Only a durable failed reservation in the subsequent replay can supply a hold.
                return

        sent = 0
        for block in batched(pending, 128):
            list(pool.map(send, block))
            sent += len(block)
            print("screen", sent, len(pending), flush=True)


def _screens(requests, proof, *, write=False):
    """Reconstruct every route from the original Decision receipt, including all holds."""
    proof.pool = STAGE
    routes, actions, records, priority = Counter(), Counter(), [], []
    for key, row in requests.items():
        try:
            result = decision_pass.classify(proof, None, "replay", row)
        except transport.Unresolved as error:
            status = error.info["status"]
            require(expenses.failure(status), "Unsettled screen accounting")
            result = dict(
                key=row["key"], request=key, action="transport", probabilities=None, hold=status
            )
        require(result["request"] == key and result["key"] == row["key"], "Unbound screen")
        route = routing.scheduling(result)
        routes[route] += 1
        actions[result["action"]] += 1
        records.append(canonical(dict(result, route=route)) + b"\n")
        if route == "prioritize":
            ref = dict(
                pool=STAGE,
                ordinal=row["priority"],
                item=row["key"],
                cohort="candidate",
                document=row["source"]["sha256"],
                language=row["source"]["language"],
                span=row["span"]["sha256"],
                app=row["app"],
                genre=row["genre"],
                sample=row["sample"],
                rank=row["rank"],
                depth=row["starting"],
                request=key,
                response=result["receipt"],
                tokens=result["tokens"],
                useful=result["probabilities"]["useful"],
                noise=result["probabilities"]["noise"],
                route=route,
            )
            priority.append((ref, row))
    attempts = proof.ledger.execute("SELECT count(*) FROM calls WHERE stage=?", (STAGE,)).fetchone()
    require(
        attempts[0] == costs.summary(proof.amounts["screen"], True)["attempts"],
        "Unaccounted alternate screen",
    )
    signature = _private("screen.jsonl", b"".join(records), write)
    return priority, dict(rows=len(records), routes=dict(routes), actions=dict(actions)), signature


def screen(project=None, *, workers=8):
    require(1 <= workers <= 48, "Invalid worker count")
    live = bool(project) and not (DIRECTORY / "screen.jsonl").exists()
    protocol, requests = _frame(register=live)
    if live:
        _send(requests, project, workers)
    with costs.reader(decision.LEDGER) as db:
        _account(db)
        _, summary, _ = _screens(requests, costs.Replay(db, None, {}), write=live)
    require(method() == protocol, "Changed registration")
    return summary


def _assess(cache, ref, source):
    """Adapt the sealed source to the same four checks without using inventory.resolve."""
    item = Item(source["key"], source["passage"])
    item.public_safe()
    require(
        ref["pool"] == STAGE
        and ref["route"] == "prioritize"
        and ref["cohort"] == "candidate"
        and ref["item"] == item.key
        and ref["document"] == source["source"]["sha256"]
        and ref["span"] == digest(item.passage.encode())
        and ref["request"] == digest(decision_screen.message(item.passage)),
        "Wrong extraction route or passage",
    )
    try:
        row = constraints.verify(cache, item)
        if row["outcome"] == "review":
            card = Card.model_validate(row["proposal"])
            row["reread"] = second = reread.read(cache, item, card)
            row["outcome"] = "reread-" + second["decision"]
            if second["decision"] == "ok":
                row["scope"] = scope = entailment.check(cache, item, card)
                if scope["verdict"] == "ok":
                    row.update(outcome="supported", checked=card.model_dump())
                elif scope["verdict"] == "transport":
                    row.update(outcome="transport", hold=scope["hold"])
                else:
                    row["outcome"] = "scope-" + scope["verdict"]
    except transport.Unresolved as error:
        stage = error.info["stage"]
        if stage == "literal-claim":
            row = dict(key=item.key, draft="transport", request=error.info["request"])
        elif stage == "clause-review":
            row = constraints.draft(cache, item)  # Recover the completed draft from the cache.
        elif stage != "reread":
            raise
        row.update(outcome="transport", hold=error.info)
    result = dict(screen=ref["request"], **row)
    single_screen.validate(ref, result, "priority")
    return result


def _results(priority, proof, *, live=False, workers=1):
    blocks = list(batched(priority, expansion.WIDTH))
    files, triples = {}, []
    paths = [DIRECTORY / f"result-{i:05d}.jsonl" for i in range(len(blocks))]
    existing = set(DIRECTORY.glob("result-*.jsonl"))
    require(
        existing == set(paths[: len(existing)])
        and (len(existing) == len(paths) or (live and not OUTPUT.exists())),
        "Missing, extra or unordered result blocks",
    )

    def block(i, records, write=False):
        raw = b"".join(canonical(r) + b"\n" for r in records)
        files[paths[i].name] = _private(paths[i].name, raw, write)
        triples.extend((ref, r, src) for (ref, src), r in zip(blocks[i], records, strict=True))

    for i in range(len(existing)):
        block(i, [_assess(proof, *pair) for pair in blocks[i]])
    if len(existing) < len(paths):
        with receipts.session(True) as engine, ThreadPoolExecutor(max_workers=workers) as pool:
            cache = transport.ReservedFlash(engine)
            for i in range(len(existing), len(paths)):
                _account(proof.ledger, live=True)
                block(i, list(pool.map(lambda pair: _assess(cache, *pair), blocks[i])), True)
                print("extract", len(triples), len(priority), flush=True)
    return triples, files


def extract(*, live=False, workers=12):
    require(1 <= workers <= 48, "Invalid worker count")
    protocol, requests = _frame()
    with costs.reader(decision.LEDGER) as db, costs.reader(receipts.DB) as cache:
        _account(db, live=live)
        proof = costs.Replay(db, cache, {})
        priority, _, _ = _screens(requests, proof)
        triples, _ = _results(priority, proof, live=live, workers=workers)
    require(method() == protocol, "Changed registration")
    return dict(Counter(r["outcome"] for _, r, _ in triples))


def _charges(triples, summary, proof):
    outcomes = Counter(supported=0)
    holds, expected = Counter(), Counter()
    for _, row, _ in triples:
        outcomes[row["outcome"]] += 1
        if "hold" in row:
            holds[row["hold"]["stage"]] += 1
        expected["literal-claim"] += 1
        expected["clause-review"] += "proposal" in row
        expected["reread"] += "reread" in row
        expected["scope-reader"] += "scope" in row
    expected["reread"] += holds["reread"]
    proof.reconcile_flash()
    charges = proof.report()
    google = charges["decision"]["stages"]
    require(
        charges["ready"]
        and not google.pop("blind-index")["attempts"]
        and google["screen"]["distinct_requests"] == summary["rows"]
        and len(triples) == summary["routes"].get("prioritize", 0)
        and holds.total() == outcomes["transport"],
        "Unsettled or unexpected calls",
    )
    for stage, bill in charges["flash"]["stages"].items():
        require(
            bill["attempts"] == expected[stage]
            and bill["status"].get("complete", 0) == expected[stage] - holds[stage],
            "Flash stage count changed",
        )
    charges["priority"] = dict(
        rows=len(triples),
        proposed=expected["clause-review"],
        outcomes=dict(outcomes),
        holds=dict(holds),
    )
    return charges


def replay(*, write=False):
    """Return every priority (reference, result, source) in draw order after cost verification."""
    protocol, requests = _frame()
    with costs.reader(decision.LEDGER) as db, costs.reader(receipts.DB) as cache:
        _account(db)
        proof = costs.Replay(db, cache, {})
        priority, summary, signature = _screens(requests, proof)
        triples, files = _results(priority, proof)
        files["screen.jsonl"] = signature
        report = dict(
            schema=VERSION,
            protocol=protocol,
            files=files,
            coverage="provider_requests_only",
            decision_tariff=decision.VERSION,
            decision_limit_usd=decision.usd(decision.LIMIT),
            flash_tariff="2026-12-14 at request start, no holiday overrides",
            **summary,
            **_charges(triples, summary, proof),
        )
    require(protocol == method(), "Changed registration")
    raw = canonical(report) + b"\n"
    windows.older._check_target(OUTPUT, private=False)
    if write:
        same_or_new(OUTPUT, raw)
    require(OUTPUT.is_file() and OUTPUT.read_bytes() == raw, "Unsealed or changed cost report")
    return triples, report


def main(argv=None):
    cli = costs.Parser(description=__doc__, allow_abbrev=False)
    modes = cli.add_subparsers(dest="mode", required=True)
    screen_cli = modes.add_parser("screen", allow_abbrev=False)
    screen_cli.add_argument("--live-project", dest="project")
    screen_cli.add_argument("--workers", type=int, default=8)
    extract_cli = modes.add_parser("extract", allow_abbrev=False)
    extract_cli.add_argument("--live", action="store_true")
    extract_cli.add_argument("--workers", type=int, default=12)
    modes.add_parser("replay", allow_abbrev=False).add_argument("--write", action="store_true")
    try:
        args = vars(cli.parse_args(argv))
        mode = args.pop("mode")
        if mode == "replay":
            _, result = replay(**args)
        else:
            result = (screen if mode == "screen" else extract)(**args)
    except Exception:
        # File, provider and parser exceptions may contain private data.
        print(canonical(dict(schema=VERSION, ready=False, error="Alternate pass failed")).decode())
        return 1
    print(canonical(result).decode())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
