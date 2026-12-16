"""Exercise cost attribution with synthetic local receipts and replay the public news report."""

import json
import sqlite3
from contextlib import closing
from datetime import datetime
from types import SimpleNamespace

import pytest

from funatlas.flash import Completion, Usage, request_digest
from funatlas.studio import billing
from research.data_recovery import expenses, news_changes, news_draw, news_screen, receipts
from research.data_recovery import news_report as report
from research.data_recovery.receipts import canonical, digest
from scripts.studio.field import decision_ledger as decision


def execute(path, statement, args=()):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(statement, args)
    path.chmod(0o600)


def screen(key, status):
    usage = dict(total_input_tokens=7, total_output_tokens=0, total_tokens=7)
    data = canonical(dict(usage=usage)) if status == "ok" else None
    units = 7 if data else decision.MAX_INPUT
    execute(
        decision.LEDGER,
        "INSERT INTO calls VALUES(NULL,?,'news-screen',1,?,?,4,?,?)",
        (key, status, units, data, digest(data) if data else None),
    )


def flash(key, stage, body, hold=False):
    amount = billing.reserved(body)
    meter = ("2026-12-16T00:59:59Z", receipts.STAGES + stage, key)
    if hold:
        execute(
            receipts.DB,
            "INSERT INTO calls VALUES(?,?,?,'unsettled',NULL,NULL,0,?)",
            (key, stage, key, amount),
        )
        execute(
            expenses.METER,
            "INSERT INTO requests(utc,stage,digest,amount) VALUES(?,?,?,?)",
            (*meter, amount),
        )
        return
    start = "2026-12-16T01:00:00Z" if stage == report.DRAFT else "2026-12-16T04:00:00Z"
    reply = Completion(
        input_sha256=key,
        requested_at=datetime.fromisoformat(start),
        model=receipts.MODEL,
        fingerprint=billing.FINGERPRINT,
        ms=4,
        finish="stop",
        usage=Usage(prompt_tokens=20, prompt_cache_hit_tokens=5, completion_tokens=3),
        content="synthetic response",
    )
    raw = reply.model_dump_json()
    execute(
        receipts.DB,
        "INSERT INTO calls VALUES(?,?,?,'complete',?,?,?,?)",
        (key, stage, key, raw, digest(raw.encode()), receipts.priced(reply), amount),
    )
    execute(
        expenses.METER,
        "INSERT INTO requests VALUES(?,?,?,?,?,?,20,5,3,4,'stop')",
        (*meter, billing.charged(reply), receipts.MODEL, billing.FINGERPRINT),
    )


@pytest.fixture
def sample(tmp_path, monkeypatch):
    monkeypatch.setattr(report, "OUTPUT", tmp_path / "costs")
    monkeypatch.setattr(report.expansion, "PUBLIC", tmp_path)
    monkeypatch.setattr(decision, "LEDGER", tmp_path / "ledger" / "screen.db")
    monkeypatch.setattr(receipts, "DB", tmp_path / "cache.db")
    monkeypatch.setattr(expenses, "METER", tmp_path / "meter.db")
    decision.initialize(decision.LEDGER)
    execute(receipts.DB, receipts.SCHEMA)
    execute(
        expenses.METER,
        """CREATE TABLE requests(utc TEXT, stage TEXT, digest TEXT, amount INTEGER,
        model TEXT, fingerprint TEXT, prompt INTEGER, cached INTEGER, generated INTEGER,
        ms REAL, finish TEXT)""",
    )
    # Same-stage calls from another run and extra trials must never enter this cohort.
    screen("1" * 64, "ok")
    flash("2" * 64, report.DRAFT, {"max_tokens": 100})
    flash("3" * 64, "format-news", {"max_tokens": 100})
    rows, inputs, fragments, results = {}, [], [], []
    card = news_changes.Change(
        statement="The update expanded the vessel's cargo capacity during night crossings.",
        topic="economy",
        phase="play",
        operator="cap",
    )
    cases = (
        ("prioritize", "transport", True),
        ("retain", "transport", False),
        ("defer", "skip", False),
        ("transport", "screen-hold", False),
        ("prioritize", "review-schema", True),
        ("retain", "context-hold", False),
    )
    for index, (route, outcome, proposal) in enumerate(cases):
        x = SimpleNamespace(
            key=f"synthetic-{index}",
            game="Ferry Service",
            text=f"The cargo capacity was increased to {index + 2} during night crossings.",
            stratum="patch",
            source=SimpleNamespace(channel="announcement"),
            heading="Update",
        )
        uid = news_draw.identifier("pilot", x.key)
        rows[uid] = dict(route=route, outcome=outcome, proposal=str(int(proposal)))
        key = digest(news_screen.request(x.text))
        if not index:
            screen(key, "http-429")
        screen(key, "unsettled" if route == "transport" else "ok")
        record = dict(key=x.key, route=route, outcome=outcome, screen=key)
        inputs.append(dict(key=x.key))
        fragments.append(x)
        results.append(record)
        if outcome.endswith("-hold"):
            continue
        if proposal:
            record["proposal"] = card.model_dump()
        for stage in (report.DRAFT, report.REVIEW) if proposal else (report.DRAFT,):
            body = news_changes.request(x, card if stage == report.REVIEW else None)
            key = request_digest(body)
            hold = outcome == "transport" and (stage == report.REVIEW) == proposal
            flash(key, stage, body, hold)
            if hold:
                record["hold"] = dict(stage=stage, request=key, status="unsettled")
            else:
                record["final_request" if stage == report.REVIEW else "request"] = key

    def frozen(part, *, live, workers):
        assert part == "pilot" and live is False and workers == 1
        print("synthetic private input")
        return inputs, fragments, results

    (tmp_path / "news-screen-pilot.json").write_bytes(canonical(dict(tokens=35)))
    monkeypatch.setattr(
        report, "parent", lambda: SimpleNamespace(pack=SimpleNamespace(revision=report.PARENT))
    )
    monkeypatch.setattr(report.news_edition, "load", lambda base, part: base)
    monkeypatch.setattr(report.news_census, "audit", lambda part: ({}, rows, {}))
    monkeypatch.setattr(news_changes, "run", frozen)
    return rows, results


def test_reconcile_exact_routes_holds_retries_and_prices(sample, capsys):
    rows, results = sample
    assert report.main(["--cost", "pilot"]) == 0
    raw = capsys.readouterr().out
    assert not report.OUTPUT.exists()
    for private in (
        "synthetic",
        "night crossings",
        results[0]["screen"],
        results[0]["hold"]["request"],
    ):
        assert private not in raw
    data = json.loads(raw)
    google = data["stages"][report.SCREEN]
    assert google["status"] == {"ok": 5, "unsettled": 1, "http-429": 1}
    assert google["distinct_requests"] == 6 and google["retry_attempts"] == 1
    assert google["confirmed_usd"] == "0.0000035" and google["reserved_usd"] == "0.0524288"
    assert data["flash"]["status"] == {"complete": 4, "unsettled": 2}
    assert data["flash"]["peak_calls"] == 3 and data["flash"]["off_peak_calls"] == 1
    assert data["flash"]["confirmed_cny"] == "0.00018970"
    assert data["flash"]["reserved_cny"] != "0.00000000"
    assert data["by_route"]["retain"][report.DRAFT]["requests"] == 1
    assert data["by_route"]["prioritize"][report.REVIEW]["status/unsettled"] == 1
    assert report.cost("pilot", write=True) == raw.encode() == report.cost("pilot", write=True)
    assert report.public_cost("pilot", rows) == data
    execute(decision.LEDGER, "UPDATE calls SET ts=ts+1")
    with pytest.raises(ValueError):
        report.cost("pilot", write=True)
    assert report.cost_path("pilot").read_bytes() == raw.encode()


@pytest.mark.parametrize(
    ("target", "statement"),
    [
        ("meter", "UPDATE requests SET amount=1"),
        ("meter", "INSERT INTO requests SELECT * FROM requests"),
        ("meter", "DELETE FROM requests WHERE model IS NULL"),
        ("cache", "UPDATE calls SET stage='format-news'"),
        ("cache", "UPDATE calls SET reservation=reservation+1"),
        ("screen", "UPDATE calls SET units=5 WHERE status='http-429'"),
        ("screen", "UPDATE calls SET stage='other'"),
    ],
)
def test_corruption_fails_without_echoing_private_errors(sample, target, statement, capsys):
    paths = dict(meter=expenses.METER, cache=receipts.DB, screen=decision.LEDGER)
    execute(paths[target], statement)
    assert report.main(["--cost", "pilot", "--write"]) == 1
    captured = capsys.readouterr()
    assert not captured.out and captured.err == "Historical change verification failed.\n"
    assert not report.OUTPUT.exists()


def test_changed_key_or_audit_cannot_be_billed(sample):
    rows, results = sample
    hold = results[0]["hold"]
    hold["request"] = results[0]["request"]
    with pytest.raises(ValueError, match="held request"):
        report.cost("pilot")
    next(iter(rows.values()))["route"] = "retain"
    with pytest.raises(ValueError, match="request path"):
        report.cost("pilot")


@pytest.mark.parametrize("attack", ["summary", "stage", "peak", "holds", "unknown", "manifest"])
def test_public_arithmetic_rejects_changed_aggregates(sample, attack):
    rows, _ = sample
    data = json.loads(report.cost("pilot", write=True))
    group = data["by_route"]["prioritize"]
    if attack == "summary":
        data["flash"]["upper_cny"] = "0.00000000"
    elif attack == "stage":
        group["other"] = group.pop(report.DRAFT)
    elif attack == "peak":
        group[report.DRAFT]["peak_cached"] -= 1
    elif attack == "holds":
        group[report.REVIEW]["status/unsettled"] += 1
    elif attack == "unknown":
        group[report.REVIEW]["extra"] = 0
    else:
        data["manifest"] = "0" * 64
    report.cost_path("pilot").write_bytes(canonical(data) + b"\n")
    with pytest.raises(ValueError):
        report.public_cost("pilot", rows)


def test_unknown_modes_and_private_exceptions_are_redacted(monkeypatch, capsys):
    def fail(*args, **kwargs):
        raise ValueError("private input")

    monkeypatch.setattr(report, "cost", fail)
    for args in (
        ["--cost", "pilot"],
        ["--through", "private input"],
        ["--through", "pilot", "--write"],
    ):
        assert report.main(args) == 1
        captured = capsys.readouterr()
        assert not captured.out and "private input" not in captured.err


def test_screening_deduplicates_games_and_separates_first_records():
    rows = {
        k: dict(route=r, proposal="1", outcome="supported")
        for k, r in enumerate(("prioritize", "retain", "retain", "defer", "retain"))
    }
    group = dict(
        rows=rows,
        eligible=rows,
        published={k: row["route"] for k, row in rows.items()},
        costs=dict(by_route={}),
    )
    pack = SimpleNamespace(apps={0: 1, 1: 1, 2: 2, 3: 2, 4: 3})
    text = "\n".join(report.screening({"pilot": group}, pack, {3}))
    assert (
        "4/5 (80.0%)" in text and "lose 2 games" in text and "including 1 with no earlier" in text
    )


def test_linked_output_is_never_followed(sample, tmp_path):
    report.OUTPUT.mkdir()
    path = report.cost_path("pilot")
    target = tmp_path / "unexpected.json"
    path.symlink_to(target)
    with pytest.raises(ValueError, match="Linked"):
        report.cost("pilot", write=True)
    assert not target.exists()


def test_public_report_matches_published_document_without_local_ledgers(monkeypatch, capsys):
    from pathlib import Path

    def private(*args, **kwargs):
        pytest.fail("Public report requested a private resource")

    monkeypatch.setattr(news_changes, "run", private)
    monkeypatch.setattr(report.news_inventory, "candidates", private)
    monkeypatch.setattr(report.cohort_expenses, "reader", private)
    monkeypatch.setattr(report.cohort_expenses, "meter_rows", private)
    document = Path("docs/v05/data/news-changes.md").read_text(encoding="utf-8")
    through = "confirmation" if "--through confirmation" in document else "pilot"
    assert report.main(["--through", through]) == 0
    observed = capsys.readouterr()
    assert not observed.err and observed.out == document
    assert "126/142 (88.7%)" in document and "116/142 (81.7%)" in document
    assert "19/32 (59.4%)" in document and "2.09720280" in document
    if through == "pilot":
        assert "9/114 (7.9%)" in document and "0.53598912" in document
        assert (
            "26 additions predate" in document and "80 with no previous change record" in document
        )


def test_confirmation_requires_remaining_votes_and_counts_exclusions_once(monkeypatch, tmp_path):
    """Exercise both cohorts before a private confirmation run is available."""
    base = SimpleNamespace(
        pack=SimpleNamespace(changes={}, revision=report.PARENT), original_cutoff=1
    )
    pack = SimpleNamespace(changes=dict.fromkeys(["pilot", "initial", "extra"]), catalog={1: None})
    loaded = SimpleNamespace(pack=pack, high_water={}, original_cutoff=1)
    inventory = tmp_path / "inventory.json"
    inventory.write_bytes(
        canonical(
            dict(
                parent=report.PARENT,
                seals=dict(queue_sha256=report.news_inventory.QUEUE_SHA),
                catalog=1,
                games_without_parent_changes=1,
            )
        )
    )
    monkeypatch.setattr(report, "parent", lambda: base)
    monkeypatch.setattr(report.news_inventory, "PUBLIC", inventory)
    monkeypatch.setattr(report.news_edition, "load", lambda state, through: loaded)
    monkeypatch.setattr(report.news_edition, "raw_files", lambda part: (None, tmp_path / part))
    monkeypatch.setattr(report, "public_cost", lambda part, rows: {})

    def grades(n):
        return dict(by_group=dict(candidate=dict(all_three=dict(n=n, both_yes=n))))

    audits = {}
    for part, keys in (("pilot", ["pilot"]), ("confirmation", ["initial", "extra", "excluded"])):
        ids = [news_draw.identifier(part, key) for key in keys]
        rows = {uid: dict(outcome="supported", route="retain") for uid in ids}
        audits[part] = grades(1), rows, dict.fromkeys(ids, "paired")
        excluded = {ids[-1]: "unclear-subject"} if part == "confirmation" else {}
        n = len(keys) - len(excluded)
        (tmp_path / part).write_bytes(
            canonical(
                dict(
                    excluded=excluded,
                    additions=n,
                    by_route=dict(retain=n),
                )
            )
        )
    monkeypatch.setattr(report.news_census, "audit", audits.__getitem__)
    extra = tmp_path / "extra.json"
    monkeypatch.setattr(report.news_census, "SUMMARY", extra)
    extra.write_bytes(canonical(grades(2)))
    groups = report.verify("confirmation")[-1]
    assert groups["pilot"]["published"] == {"pilot": "retain"}
    assert groups["confirmation"]["published"] == {"initial": "retain", "extra": "retain"}
    assert len(groups["confirmation"]["eligible"]) == 3
    extra.write_bytes(canonical(grades(1)))
    with pytest.raises(ValueError, match="Missing reading"):
        report.verify("confirmation")
