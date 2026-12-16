"""Reconcile provider spending for one frozen expansion cohort without sending requests."""

import argparse
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing, contextmanager
from hashlib import sha256
from pathlib import Path

from funatlas.flash import request_digest
from funatlas.studio import billing, usage
from funatlas.studio.billing import SCALE, reserved
from scripts.studio.field import decision_ledger as decision

from . import (
    breadth,
    entailment,
    expansion,
    expenses,
    inventory,
    public_audit,
    receipts,
    release_sample,
    transport,
    work,
)
from .cards import Card
from .claim_report import AUDITS
from .expenses import require
from .queue import PARENT, file_hash
from .reading import Item
from .receipts import canonical, digest
from .run import read_lines

VERSION = "funatlas-cohort-provider-costs-1"
OUTPUT = Path(__file__).with_name("costs")
PANELS = (*("breadth-" + k for k in breadth.PANEL), *release_sample.GROUPS)
FLASH = ("literal-claim", "clause-review", "reread", "scope-reader")
DECISION = ("screen", "blind-index")


@contextmanager
def reader(path):
    """Use statement snapshots. Finish each indexed read before validating a reply."""
    decision.check_path(path)
    with closing(sqlite3.connect(expenses.uri(path), uri=True, timeout=15)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        yield db


def meter_rows(keys):
    """The meter has no digest index. Release its read lock every few thousand rows."""
    with reader(expenses.METER) as db:
        end = db.execute("SELECT max(rowid) FROM requests").fetchone()[0]
        start = db.execute("SELECT min(rowid) FROM requests").fetchone()[0]
        if end is None:
            return
        for lo in range(start, end + 1, 4096):
            rows = db.execute(
                """SELECT digest,stage,utc,amount,model,fingerprint,prompt,cached,generated,ms,finish
                FROM requests WHERE rowid BETWEEN ? AND ? AND stage GLOB ?""",
                (lo, min(end, lo + 4095), receipts.STAGES + "*"),
            ).fetchall()
            yield from (r for r in rows if r["digest"] in keys)


def decision_charges(rows, stage):
    """Include every retained HTTP reservation even when a later retry succeeded."""
    require(rows, "Missing Decision request")
    amounts = Counter(requests=1)
    previous = None
    for row in rows:
        status, units, ms = row["status"], row["units"], row["elapsed_ms"]
        expenses.identity(row["digest"], row["stage"], 36)
        require(
            row["stage"] == stage
            and (previous is None or previous.startswith("http-"))
            and type(units) is int
            and type(row["ts"]) is int
            and row["ts"] > 0
            and (ms is None if status == "pending" else type(ms) is int and ms >= 0),
            "Decision stage, retry or metadata mismatch",
        )
        previous = status
        amounts["status/" + status] += 1
        if status == "ok":
            decision.receipt(row)
            amounts["confirmed"] += units
        else:
            raw = row["content"]
            require(
                (status in ("pending", "invalid") or expenses.failure(status))
                and units == decision.MAX_INPUT
                and (status == "invalid" or raw is None)
                and row["checksum"] == (digest(raw) if raw else None),
                "Invalid Decision reservation",
            )
            amounts["reserved"] += units
    return amounts


def flash_charges(row, meter):
    status = row["status"]
    amounts = Counter(requests=1)
    amounts["status/" + status] += 1
    if meter is not None:
        require(meter["stage"] == receipts.STAGES + row["stage"], "Flash stage mismatch")
    if status == "complete":
        period, charges = expenses.flash_charge(row, meter)
        amounts[period] += 1
        amounts["confirmed"] += charges["estimated"]
        for field in ("prompt", "cached", "generated", "non_stop"):
            amounts[field] += charges[field]
    else:
        expenses.flash_hold(row, meter)
        amounts["reserved"] += row["reservation"]
    return amounts


def cny(units):
    return f"{units // SCALE}.{units % SCALE:08d}"


def summary(values, google):
    statuses = {k[7:]: n for k, n in values.items() if k.startswith("status/")}
    currency, price = ("usd", decision.usd) if google else ("cny", cny)
    result = {
        "distinct_requests": values["requests"],
        "attempts": sum(statuses.values()),
        "status": statuses,
        "confirmed_" + currency: price(values["confirmed"]),
        "reserved_" + currency: price(values["reserved"]),
        "upper_" + currency: price(values["confirmed"] + values["reserved"]),
    }
    if google:
        result.update(
            retry_attempts=result["attempts"] - values["requests"],
            confirmed_input_tokens=values["confirmed"],
        )
    else:
        result.update(
            peak_calls=values["peak"],
            off_peak_calls=values["off_peak"],
            non_stop=values["non_stop"],
            prompt_tokens=values["prompt"],
            cached_tokens=values["cached"],
            generated_tokens=values["generated"],
        )
    return result


class Replay:
    """Offline adapters for transport.assess and entailment.check. No provider clients."""

    def __init__(self, ledger, cache, baseline):
        self.ledger, self.cache, self.baseline = ledger, cache, baseline
        self.seen = {}
        self.flash = {}
        self.amounts = defaultdict(Counter)
        self.pool = None

    def record(self, provider, stage, key, proof, amounts):
        identity = provider, key
        seal = digest(canonical([stage, proof]))
        if identity in self.seen:
            require(self.seen[identity] == seal, "Changed request during replay")
            return
        self.seen[identity] = seal
        self.amounts[stage].update(amounts)
        self.amounts[provider, "attributable"].update(amounts)
        if identity in self.baseline:
            require(self.baseline[identity] == seal, "Changed shared request")
            self.amounts[provider, "shared_with_prior"].update(amounts)
        elif stage != "screen":
            self.amounts[provider, "additional_after_screening"].update(amounts)

    def call(self, stage, body, client=None):
        require(client is None and stage in ("replay", "blind-index"), "Unexpected Decision call")
        key = digest(body)
        rows = self.ledger.execute(
            "SELECT * FROM calls WHERE digest=? ORDER BY id", (key,)
        ).fetchall()
        expected = self.pool if stage == "replay" else stage
        if expected == "older" and rows and rows[0]["stage"].startswith("older-"):
            from .older_queue import queue_path

            expected = queue_path(int(rows[0]["stage"][6:])).stem
        amounts = decision_charges(rows, expected)
        proof = [
            [r[k] for k in ("stage", "status", "units", "ts", "elapsed_ms", "checksum")]
            for r in rows
        ]
        self.record("decision", "screen" if stage == "replay" else stage, key, proof, amounts)
        if rows[-1]["status"] != "ok":
            raise transport.Unresolved(stage, key, rows[-1]["status"])
        return rows[-1]["content"]

    def cached(self, key):
        row = self.cache.execute("SELECT * FROM calls WHERE key=?", (key,)).fetchone()
        require(row is not None and row["body"] == key, "Missing or unbound Flash request")
        proof = [row[k] for k in ("stage", "status", "reservation", "units", "response_hash")]
        return row, proof

    def get(self, stage, body):
        key = request_digest(body)
        row, proof = self.cached(key)
        require(
            stage in FLASH
            and row["stage"] == stage
            and row["reservation"] == reserved(body)
            and self.flash.setdefault(key, proof) == proof,
            "Flash stage, reservation or replay mismatch",
        )
        if row["status"] != "complete":
            raise transport.Unresolved(stage, key, row["status"])
        return receipts.unpack(row)

    def reconcile_flash(self):
        def charge(key, meter):
            row, proof = self.cached(key)
            require(proof == self.flash[key], "Flash receipt changed during replay")
            amounts = flash_charges(row, meter)
            proof = [proof, list(meter) if meter else None]
            self.record("flash", row["stage"], key, proof, amounts)

        missing = set(self.flash)
        for meter in meter_rows(self.flash):
            key = meter["digest"]
            require(key in missing, "Duplicate Flash meter entry")
            missing.remove(key)
            charge(key, meter)
        for key in missing:
            charge(key, None)

    def report(self):
        seal = sha256()
        for identity, signature in sorted(self.seen.items()):
            seal.update(canonical([identity, signature]))
        result = dict(receipts_sha256=seal.hexdigest(), ready=True)
        for provider, stages in (("flash", FLASH), ("decision", DECISION)):
            google = provider == "decision"
            result[provider] = {
                k: summary(self.amounts[provider, k], google)
                for k in ("attributable", "shared_with_prior", "additional_after_screening")
            }
            result[provider]["stages"] = {s: summary(self.amounts[s], google) for s in stages}
            if {"pending", "invalid"} & result[provider]["attributable"]["status"].keys():
                result["ready"] = False
        return result


def panel(name):
    """Bind the exact range, method, masked audit and complete scope file without seal writers."""
    require(name in PANELS, "Unknown cohort")
    source, audit, _, _ = public_audit.audit(name)
    scope = breadth.scope_file(name)
    decision.check_path(scope)
    result_hash = file_hash(AUDITS / (name + "-results.json"))
    if name.startswith("breadth-"):
        wave, sections = "coverage", breadth.PANEL[name[8:]]
        protocol = {
            "sections": [list(s) for s in sections],
            "workflow": file_hash(Path(breadth.__file__)),
            "protocol": file_hash(Path(breadth.__file__).with_name("breadth-plan.md")),
            "evaluation": file_hash(Path(entailment.__file__)),
        }
        subset = decision.decode((AUDITS / (name + "-scope.json")).read_bytes())
        require(subset["input"] == result_hash, "Changed scope study")
        scope_hash, outcome = subset["scope"], source["outcome"]
    else:
        wave, sections = release_sample.selection(name)
        protocol = release_sample.protocol(name)
        scope_hash, outcome = source["scope"], source["final"]
    batch = expansion.PUBLIC / (wave + ".json")
    plan = decision.decode(batch.read_bytes())
    require(
        all(source[k] == v for k, v in protocol.items())
        and source["method"] == work.method()
        and source["wave"] == wave
        and source["batch"] == file_hash(batch)
        and plan["parent"] == PARENT
        and plan["width"] == expansion.WIDTH
        and plan["method"] == file_hash(Path(expansion.__file__))
        and plan["inventory"]
        == file_hash(inventory.OLDER_MANIFEST if wave == "earlier" else inventory.MANIFEST)
        and outcome == audit["outcome"]
        and file_hash(scope) == scope_hash,
        "Changed panel or scope",
    )
    binding = dict(
        sources_sha256=file_hash(AUDITS / (name + "-sources.json")),
        audit_sha256=result_hash,
        scope_sha256=scope_hash,
    )
    return source, sections, plan, binding


def records(source, sections, plan):
    """Use the public block hashes and digests of the frozen batch as the membership proof."""
    files = {}
    for kind, start, take in sections:
        folder = expansion.LOCAL / (source["wave"] + "-" + kind)
        seal = folder / "method.json"
        decision.check_path(seal)
        group = plan["groups"][kind]
        require(
            decision.decode(seal.read_bytes()) == {**source["method"], "batch": group["sha256"]},
            "Extraction method changed",
        )
        for number, batch in work.blocks(range(group["count"]), start, take):
            path = work.output(folder, number, False)
            decision.check_path(path)
            label = kind + "/" + path.name
            require(label not in files, "Repeated block")
            files[label] = file_hash(path)
            require(files[label] == source["files"][label], "Changed block")
            for _, record in zip(batch, read_lines(path), strict=True):
                yield kind, record
    require(files == source["files"], "Incomplete block coverage")


def replay_panel(name, replay):
    source, sections, plan, binding = panel(name)
    older = source["wave"] == "earlier"
    documents, items, outcomes, scopes, final = set(), set(), Counter(), Counter(), Counter()
    manifest = inventory.OLDER_MANIFEST if older else inventory.MANIFEST
    queues = decision.decode(manifest.read_bytes())["queues"]
    for pool in expansion.SEGMENTS[source["wave"]]:
        path = inventory.data_path(pool)
        decision.check_path(path)
        require(
            queues[pool]["parent"] == PARENT and queues[pool]["queue"] == file_hash(path),
            "Input queue changed",
        )
    decision.check_path(inventory.OLDER_DB if older else inventory.DB)
    with (
        inventory.inventory(older=older) as db,
        closing(read_lines(breadth.scope_file(name))) as checks,
    ):
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        for kind, row in records(source, sections, plan):
            ref = db.execute("SELECT * FROM inputs WHERE item=?", (row["key"],)).fetchone()
            require(ref is not None, "Unknown source")
            first, last = expansion.SEGMENTS[source["wave"]][ref["pool"]]
            require(
                ref["document"] not in documents
                and ref["item"] not in items
                and first <= ref["ordinal"]
                and (last is None or ref["ordinal"] <= last)
                and ref["route"]
                in (("prioritize",) if kind == "priority" else ("retain", "audit")),
                "Repeated source or changed route",
            )
            documents.add(ref["document"])
            items.add(ref["item"])
            work.validate(ref, row, False)
            replay.pool = ref["pool"]
            actual = transport.assess(replay, None, replay, ref)
            require(canonical(actual) == canonical(row), "Extraction replay mismatch")
            outcomes[row["outcome"]] += 1
            outcome = row["outcome"]
            if "checked" in row:
                item = Item(row["key"], inventory.resolve(ref)["passage"])
                result = entailment.check(replay, item, Card.model_validate(row["checked"]))
                check = dict(key=item.key, **result)
                require(canonical(next(checks)) == canonical(check), "Scope replay mismatch")
                scopes[check["verdict"]] += 1
                if name in release_sample.GROUPS:
                    outcome = release_sample.adjudicate([row], {item.key: check})[0]["outcome"]
            final[outcome] += 1
        require(next(checks, ...) is ..., "Orphan scope request")
    require(
        len(items) == source["rows"] > 0
        and dict(outcomes) == source["outcome"]
        and (
            name not in release_sample.GROUPS
            or (dict(final) == source["final"] and dict(scopes) == source["dispositions"])
        ),
        "Incomplete panel",
    )
    replay.reconcile_flash()
    return dict(
        name=name, rows=len(items), scope_verdicts=dict(scopes), **binding, **replay.report()
    )


def build(name, *, after=()):
    require(len(set((*after, name))) == len(after) + 1, "Repeated panel")
    baseline, prior = {}, []
    with reader(decision.LEDGER) as ledger, reader(receipts.DB) as cache:
        # Check the balance in one statement snapshot without copying the call history.
        account = ledger.execute(
            """SELECT version,cap,used,stopped FROM account WHERE id=1
            AND used=(SELECT coalesce(sum(units),0) FROM calls)"""
        ).fetchone()
        require(
            account
            and account["version"] == decision.VERSION
            and 0 <= account["used"] <= account["cap"] == decision.LIMIT == 100 * decision.UNITS
            and account["stopped"] in (0, 1),
            "Unexpected Decision account or tariff",
        )
        for cohort in (*after, name):
            replay = Replay(ledger, cache, baseline)
            result = replay_panel(cohort, replay)
            if cohort != name:
                require(result["ready"], "Unfinished comparison panel")
                baseline.update(replay.seen)
                prior.append(dict(name=cohort, sha256=digest(canonical(result))))
    return dict(
        schema=VERSION,
        coverage="provider_requests_only",
        decision_tariff=decision.VERSION,
        flash_tariff="2026-12-14 at request start, no holiday overrides",
        workflow_sha256=file_hash(Path(__file__)),
        pricing_sha256=digest(
            canonical(
                [
                    file_hash(Path(m.__file__))
                    for m in (expenses, receipts, billing, usage, decision)
                ]
            )
        ),
        prior=prior,
        **result,
    )


def record(result, data):
    parts = [result["name"], *(r["name"] for r in result["prior"])]
    require(
        result["ready"] and set(parts) <= set(PANELS) and OUTPUT.resolve() == OUTPUT.absolute(),
        "Unsafe report destination",
    )
    OUTPUT.mkdir(exist_ok=True)
    target = OUTPUT / ("-after-".join(parts) + ".json")
    require(not target.is_symlink(), "Refusing linked report")
    if target.exists():
        require(target.is_file() and target.read_bytes() == data, "Different report already sealed")
    else:
        with target.open("xb") as stream:
            stream.write(data)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError("Invalid cohort arguments")


def main(argv=None):
    cli = Parser(description=__doc__, allow_abbrev=False)
    cli.add_argument("name", choices=PANELS)
    cli.add_argument("--after", action="append", default=[], choices=PANELS, help="prior panel")
    cli.add_argument("--write", action="store_true", help="seal a verified aggregate")
    try:
        args = cli.parse_args(argv)
        result = build(args.name, after=args.after)
        data = canonical(result) + b"\n"
        if args.write and result["ready"]:
            record(result, data)
    except Exception:
        # Provider, SQLite and file parser errors can contain source text or private paths.
        print(canonical(dict(schema=VERSION, ready=False, error="Reconciliation failed")).decode())
        return 1
    print(data.decode(), end="")
    return int(not result["ready"])


if __name__ == "__main__":
    raise SystemExit(main())
