"""Synthetic, network-free runs over a temporary alternate draw and provider ledgers."""

import json
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from research.data_recovery import alternate_pass as trial
from research.data_recovery import alternate_windows as windows
from research.data_recovery import expenses, receipts, single_stage
from research.data_recovery.receipts import canonical, digest
from scripts.studio.field import decision_ledger as decision
from scripts.studio.field.decision_cloud import CloudError
from tests.studio import test_alternate_windows as draw
from tests.studio import test_cohort_expenses as samples


def source(i):
    text = f"At dock {i} when I rent the green boat, I pay an extra coin for every late return."
    if i == 3:
        text = draw.THIRD
    candidate, mask = draw.fixture_row(draw.FIRST + "\n" + text)
    row = windows._record(candidate, draw.GAME, "g17", windows._choose(candidate, mask)[1])
    return dict(row, priority=i, rank=i)


def response(label):
    result = json.loads(samples.reply(True))
    answer = result["answers"]["screen"]
    if label == "blocked":
        result["prompt_feedback"] = {"blocked": True}
    elif label == "invalid":
        del answer["confidence"]
    elif label == "transport":
        raise CloudError(0, "TRANSPORT_UNRESOLVED")
    else:
        answer["choice"] = label
        answer["probabilities"] = {k: int(k == label) for k in answer["probabilities"]}
    return canonical(result)


@pytest.fixture
def setup(tmp_path, monkeypatch):
    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    inputs = {}
    for name in ("decisions.tsv", "receipts.jsonl"):
        path = tmp_path / name
        path.write_bytes(name.encode())
        inputs[path.stem] = digest(path.read_bytes())
    seal = canonical(dict(inputs_sha256=inputs))
    (tmp_path / "seal.json").write_bytes(seal)
    monkeypatch.setattr(windows, "FIELD", tmp_path)
    monkeypatch.setattr(windows, "panel", SimpleNamespace(HERE=tmp_path))
    monkeypatch.setattr(windows, "SELECTION", digest(seal))
    monkeypatch.setattr(windows, "OUTPUT", private / "alternate.jsonl")
    monkeypatch.setattr(windows, "PUBLIC", tmp_path / "draw.json")
    monkeypatch.setattr(trial, "DIRECTORY", private / "pass")
    monkeypatch.setattr(trial, "OUTPUT", tmp_path / "costs.json")
    monkeypatch.setattr(decision, "LEDGER", private / "decision.sqlite")
    monkeypatch.setattr(receipts, "DB", private / "cache.sqlite")
    monkeypatch.setattr(expenses, "METER", private / "meter.sqlite")
    decision.initialize(decision.LEDGER)
    samples.execute(receipts.DB, receipts.SCHEMA)
    samples.execute(
        expenses.METER,
        """CREATE TABLE requests(utc TEXT,stage TEXT,digest TEXT,amount INTEGER,
        model TEXT,fingerprint TEXT,prompt INTEGER,cached INTEGER,generated INTEGER,
        ms REAL,finish TEXT)""",
    )
    labels = ["useful", "uncertain", "useful", "noise", "blocked", "invalid", "transport", "useful"]
    rows = [source(i) for i in range(1, len(labels) + 1)]
    data = b"".join(canonical(row) + b"\n" for row in rows)
    info = dict(
        format="funatlas-alternate-windows-1",
        through=windows.older.TOTAL,
        parent=trial.PARENT,
        complete=True,
        bound_batches=16008,
        sample_sha256=windows.LOCATORS,
        inputs_sha256=windows.SELECTION,
        inventory_sha256=windows.older.INVENTORY_SHA256,
        eligible=len(rows),
        bytes=len(data),
        queue=digest(data),
    )
    windows._seal_outputs(info, data, True)
    progress = SimpleNamespace(screens=[], verified=False, rows=rows, flash=samples.Synthetic(None))

    def verify(*, verify):
        progress.verified = verify
        return info

    def decide(body):
        assert progress.verified
        passage = json.loads(body)["input"]
        progress.screens.append(passage)
        return response(dict(zip((r["passage"] for r in rows), labels, strict=True))[passage])

    # Confine all storage to this fixture. Both providers are in-process fakes.
    ledger = decision.Ledger
    monkeypatch.setattr(decision, "Ledger", lambda: ledger(decision.LEDGER))
    monkeypatch.setattr(ledger, "_wait", lambda *args: None)
    monkeypatch.setattr(windows, "build", verify)
    monkeypatch.setattr(trial, "Decisions", lambda _: nullcontext(SimpleNamespace(decide=decide)))
    monkeypatch.setattr(receipts, "session", lambda live: nullcontext(progress.flash))
    monkeypatch.setattr(trial.single_screen, "method", lambda: {"policy": digest(b"fixture")})
    return progress


@pytest.fixture
def completed(setup):
    setup.summary = trial.screen("synthetic", workers=1)
    setup.outcomes = trial.extract(live=True, workers=1)
    return setup


def test_all_routes_single_pass_and_unfiltered_replay(completed, capsys):
    assert completed.screens == [r["passage"] for r in completed.rows]
    assert trial.screen("synthetic") == trial.screen() == completed.summary
    assert len(completed.screens) == 8
    assert completed.summary["routes"]["hold"] == 3
    assert completed.summary["actions"]["transport"] == 1
    assert completed.summary["routes"]["retain"] == 1
    assert trial.extract() == completed.outcomes == {"supported": 2, "witness": 1}
    with pytest.raises(ValueError, match="Unsealed"):
        trial.replay()
    triples, report = trial.replay(write=True)
    assert (triples, report) == trial.replay()
    assert [ref["ordinal"] for ref, _, _ in triples] == [1, 3, 8]
    assert [r["outcome"] for _, r, _ in triples] == ["supported", "witness", "supported"]
    assert all(ref["pool"] == "alternate" and "independent" not in r for ref, r, _ in triples)
    ref, result, row = triples[0]
    note, _, fields = single_stage.convert("alternate", ref, result, True, row)
    assert note.note.key == row["key"] and fields[1:3] == ("alternate", "prioritize")
    assert report["rows"] == 8 and report["priority"]["rows"] == 3
    assert report["priority"]["proposed"] == 2
    assert report["decision"]["attributable"]["status"] == {"ok": 7, "unsettled": 1}
    assert report["decision"]["attributable"]["reserved_usd"] == "0.0262144"
    assert report["decision"]["additional_after_screening"]["attempts"] == 0
    assert report["flash"]["attributable"]["attempts"] == 9
    assert report["files"].keys() == {"screen.jsonl", "result-00000.jsonl"}
    capsys.readouterr()
    assert trial.main(["replay"]) == 0
    public = capsys.readouterr().out
    assert public.encode() == trial.OUTPUT.read_bytes() == canonical(report) + b"\n"
    assert not any(v in public for v in ("green boat", row["key"], ref["request"]))


def test_previous_retry_cost_counted_once_on_resume(completed):
    key = digest(trial.decision_screen.message(completed.rows[0]["passage"]))
    samples.execute(
        decision.LEDGER,
        "INSERT INTO calls VALUES(0,?,'alternate',1,'http-429',?,1,NULL,NULL)",
        (key, decision.MAX_INPUT),
    )
    samples.execute(decision.LEDGER, "UPDATE account SET used=(SELECT sum(units) FROM calls)")
    (trial.DIRECTORY / "screen.jsonl").unlink()
    assert trial.screen("synthetic") == completed.summary
    assert len(completed.screens) == 8
    _, report = trial.replay(write=True)
    bill = report["decision"]["attributable"]
    assert bill["attempts"] == 9 and bill["distinct_requests"] == 8
    assert bill["retry_attempts"] == 1 and bill["reserved_usd"] == "0.0524288"


def test_reject_extra_screen_before_flash(setup):
    trial.screen("synthetic", workers=1)
    samples.execute(
        decision.LEDGER,
        "INSERT INTO calls VALUES(NULL,?,'alternate',1,'unsettled',?,1,NULL,NULL)",
        (digest(b"outside"), decision.MAX_INPUT),
    )
    samples.execute(decision.LEDGER, "UPDATE account SET used=(SELECT sum(units) FROM calls)")
    with pytest.raises(ValueError, match="Unaccounted"):
        trial.extract(live=True)
    assert not setup.flash.cache


def test_no_live_or_partial_replay_options(capsys):
    for args in (["replay", "--live"], ["screen", "--take", "1"], ["extract", "--start", "1"]):
        assert trial.main(args) == 1
        assert not json.loads(capsys.readouterr().out)["ready"]


@pytest.mark.parametrize("stage", trial.costs.FLASH)
def test_transport_hold_stops_all_later_checks(setup, stage):
    setup.flash.failure = stage
    trial.screen("synthetic", workers=1)
    trial.extract(live=True, workers=1)
    triples, report = trial.replay(write=True)
    assert triples[0][1]["hold"]["stage"] == stage
    assert not any("checked" in r for _, r, _ in triples)
    assert report["priority"]["holds"] == {stage: 3 if stage == "literal-claim" else 2}
    bills = report["flash"]["stages"]
    assert all(
        not bills[s]["attempts"] for s in trial.costs.FLASH[trial.costs.FLASH.index(stage) + 1 :]
    )
    assert bills[stage]["reserved_cny"] == bills[stage]["upper_cny"] != "0.00000000"


@pytest.mark.parametrize(
    "damage", ["preview", "parent", "duplicate", "unbound", "receipt", "original", "stop"]
)
def test_invalid_input_before_spending(setup, damage):
    info = json.loads(windows.PUBLIC.read_bytes())
    if damage == "stop":
        samples.execute(decision.LEDGER, "UPDATE account SET stopped=1")
    elif damage == "receipt":
        windows.OUTPUT.with_suffix(".json").write_bytes(b"{}")
    elif damage == "original":
        (windows.FIELD / "receipts.jsonl").write_bytes(b"changed")
    else:
        if damage == "preview":
            info["through"] -= 1
        elif damage == "parent":
            info["parent"] = digest(b"other")
        else:
            if damage == "duplicate":
                setup.rows[1] = dict(setup.rows[0], priority=2)
            else:
                setup.rows[0]["passage"] += "!"
            data = b"".join(canonical(r) + b"\n" for r in setup.rows)
            info.update(bytes=len(data), queue=digest(data))
            windows.OUTPUT.write_bytes(data)
        windows.OUTPUT.with_suffix(".json").write_bytes(canonical(info) + b"\n")
        windows.PUBLIC.write_text(json.dumps(info, sort_keys=True, indent=2) + "\n")
    assert trial.main(["screen", "--live-project", "synthetic"]) == 1
    assert not setup.screens and not setup.flash.cache


@pytest.mark.parametrize(
    "damage", ["method", "screen", "extra", "result", "ledger", "meter", "cost"]
)
def test_damaged_replay_cannot_issue_or_echo(completed, damage, capsys):
    match damage:
        case "method" | "screen":
            name = "screen.jsonl" if damage == "screen" else "method.json"
            (trial.DIRECTORY / name).write_bytes(b"{}\n")
        case "extra":
            samples.write(trial.DIRECTORY / "result-00001.jsonl", b"")
        case "result":
            (trial.DIRECTORY / "result-00000.jsonl").write_bytes(b"green boat")
        case "ledger":
            samples.execute(decision.LEDGER, "UPDATE account SET used=0")
        case "meter":
            samples.execute(expenses.METER, "UPDATE requests SET amount=0")
        case "cost":
            trial.replay(write=True)
            samples.execute(decision.LEDGER, "UPDATE calls SET ts=ts+1")
    capsys.readouterr()
    assert trial.main(["replay", "--write"]) == 1
    captured = capsys.readouterr()
    assert not captured.err and "green boat" not in captured.out
    assert not json.loads(captured.out)["ready"]
    assert trial.OUTPUT.exists() == (damage == "cost")
