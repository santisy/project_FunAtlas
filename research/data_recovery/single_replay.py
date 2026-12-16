"""Replay both cohorts of a complete primary-screen wave and reconcile their costs offline."""

from collections import Counter
from hashlib import sha256
from itertools import batched
from pathlib import Path

from funatlas.studio import billing, usage
from research.label_recovery.panel import same_or_new
from scripts.studio.field import decision_ledger as decision

from . import cohort_expenses as costs
from . import expansion, expenses, inventory, receipts, single_screen
from .expenses import require
from .queue import file_hash
from .receipts import canonical, digest

VERSION = "funatlas-primary-screen-costs-1"
OUTPUT = costs.OUTPUT


def blocks(wave, kind, manifest):
    """Verify the cohort contract and every expected block number before replay."""
    folder = single_screen.folder(wave, kind)
    seal = folder / "method.json"
    decision.check_path(seal)
    require(
        seal.read_bytes() == canonical(single_screen.contract(wave, kind, manifest)) + b"\n",
        "Changed primary-screen contract",
    )
    n = manifest["groups"][kind]["count"]
    paths = [
        single_screen.output(wave, kind, i)
        for i in range((n + expansion.WIDTH - 1) // expansion.WIDTH)
    ]
    require(set(folder.glob("result-*.jsonl")) == set(paths), "Incomplete or extra result blocks")
    return paths


def replay_block(path, refs, kind, replay):
    """Compare the canonical bytes that the registered extraction would have saved, in order."""
    decision.check_path(path)
    pairs = []
    seal = sha256()
    with path.open("rb") as stream:
        for ref, line in zip(refs, stream, strict=True):
            replay.pool = ref["pool"]
            result = single_screen.assess(replay, replay, ref)
            single_screen.validate(ref, result, kind)
            require(line == canonical(result) + b"\n", "Primary-screen replay mismatch")
            seal.update(line)
            pairs.append((ref, result))
    return pairs, seal.hexdigest()


def summarize(pairs, replay):
    """Reconcile stage counts with the actual stopping points, including transport holds."""
    outcomes = Counter(supported=0)
    holds = Counter()
    expected = Counter()
    for _, row in pairs:
        outcomes[row["outcome"]] += 1
        if "hold" in row:
            holds[row["hold"]["stage"]] += 1
        expected["literal-claim"] += 1
        expected["clause-review"] += "proposal" in row
        expected["reread"] += "reread" in row
        expected["scope-reader"] += "scope" in row
    # A failed reread has only a hold. A failed scope check also has a scope verdict.
    expected["reread"] += holds["reread"]
    replay.reconcile_flash()
    report = replay.report()
    google, flash = report["decision"], report["flash"]
    secondary = google["stages"].pop("blind-index")
    require(
        not secondary["attempts"]
        and google["attributable"]["distinct_requests"] == len(pairs)
        and not google["shared_with_prior"]["attempts"]
        and not flash["shared_with_prior"]["attempts"]
        and holds.total() == outcomes["transport"],
        "Repeated request or unexpected classifier",
    )
    for stage, charge in flash["stages"].items():
        require(
            charge["attempts"] == expected[stage]
            and charge["status"].get("complete", 0) == expected[stage] - holds[stage],
            "Flash receipts disagree with dispositions",
        )
    return dict(
        rows=len(pairs),
        proposed=expected["clause-review"],
        outcomes=dict(outcomes),
        holds=dict(holds),
        **report,
    )


def run(wave, *, write=False):
    """Return private source/result pairs in memory and a separately sealable aggregate."""
    require(wave in single_screen.WAVES, "Unknown primary-screen wave")
    target = OUTPUT / f"primary-{wave}.json"
    require(target.resolve() == target.absolute() and not target.is_symlink(), "Linked report")
    batch = expansion.PUBLIC / f"{wave}.json"
    require(batch.resolve() == batch.absolute() and batch.is_file(), "Missing or linked manifest")
    # Registration helpers may create absent public seals. Offline replay requires existing ones.
    for name in ("policy.json", "thresholds.json"):
        require((inventory.PUBLIC / name).is_file(), "Missing routing policy")
    decision.check_path(inventory.OLDER_DB if wave == "earlier" else inventory.DB)
    for pool in expansion.SEGMENTS[wave]:
        decision.check_path(inventory.data_path(pool))
    groups, manifest = expansion.prepare(wave)
    protocol = single_screen.method()
    paths = {kind: blocks(wave, kind, manifest) for kind in expansion.KINDS}
    pairs, by_kind, files = {}, {}, {}
    with costs.reader(decision.LEDGER) as ledger, costs.reader(receipts.DB) as cache:
        # Check the global balance once in a single statement snapshot, as in cohort_expenses.
        account = ledger.execute(
            """SELECT version,cap,used,stopped FROM account WHERE id=1
            AND used=(SELECT coalesce(sum(units),0) FROM calls)"""
        ).fetchone()
        require(
            account
            and account["version"] == decision.VERSION
            and 0 <= account["used"] <= account["cap"] == decision.LIMIT == 100 * decision.UNITS
            and account["stopped"] in (0, 1),
            "Unexpected Decision balance or tariff",
        )
        prior = {}
        for kind in expansion.KINDS:
            replay = costs.Replay(ledger, cache, prior)
            pairs[kind] = []
            batches = batched(groups[kind], expansion.WIDTH)
            for path, refs in zip(paths[kind], batches, strict=True):
                rows, signature = replay_block(path, refs, kind, replay)
                pairs[kind].extend(rows)
                files[f"{kind}/{path.name}"] = signature
            by_kind[kind] = summarize(pairs[kind], replay)
            prior = replay.seen

    batch_hash = file_hash(batch)
    require(
        batch_hash == digest(canonical(manifest) + b"\n") and single_screen.method() == protocol,
        "Registration changed during replay",
    )
    pricing = (costs, expenses, receipts, decision, billing, usage)
    report = dict(
        schema=VERSION,
        wave=wave,
        ready=all(group["ready"] for group in by_kind.values()),
        protocol=protocol,
        manifest=batch_hash,
        files=files,
        by_kind=by_kind,
        coverage="provider_requests_only",
        decision_tariff=decision.VERSION,
        flash_tariff="2026-12-14 at request start, no holiday overrides",
        workflow_sha256=file_hash(Path(__file__)),
        pricing_sha256=digest(canonical([file_hash(Path(m.__file__)) for m in pricing])),
    )
    raw = canonical(report) + b"\n"
    if target.exists():
        require(target.is_file() and target.read_bytes() == raw, "Changed primary-screen report")
    elif write and report["ready"]:
        OUTPUT.mkdir(exist_ok=True)
        same_or_new(target, raw)
    return pairs, report


def main(argv=None):
    cli = costs.Parser(description=__doc__, allow_abbrev=False)
    cli.add_argument("wave", choices=single_screen.WAVES)
    cli.add_argument("--write", action="store_true", help="seal a verified aggregate")
    try:
        _, report = run(**vars(cli.parse_args(argv)))
    except Exception:
        # Provider, source and file errors can contain private text or paths.
        print(canonical(dict(schema=VERSION, ready=False, error="Reconciliation failed")).decode())
        return 1
    print(canonical(report).decode())
    return int(not report["ready"])


if __name__ == "__main__":
    raise SystemExit(main())
