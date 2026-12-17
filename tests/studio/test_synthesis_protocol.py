"""Small deterministic checks on the research gates. No credentials, model or player data."""

import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from funatlas.studio.billing import peak_units
from research.maker_workflows.synthesis import (
    cohort,
    contrast_search,
    judging,
    ledger,
    meter,
    paired_clients,
    paired_plan,
    paired_search,
    transfer_clients,
    transfer_scores,
)
from scripts.studio.field.passage_index import _hit


def test_paired_losses_and_ties_count_questions_once():
    earlier = {"first": dict(hit=True), "second": dict(hit=False), "both": dict(hit=True)}
    later = {"first": dict(hit=False), "second": dict(hit=True), "both": dict(hit=True)}
    assert judging.pairs(earlier, later, earlier, "hit") == dict(
        wins=["second"], losses=["first"], p=1.0
    )
    assert judging.exact(0, 0) == 1
    assert judging.exact(5, 0) == 0.0625
    assert judging.exact(0, 6) == 0.03125
    assert judging.exact(14, 2) == pytest.approx(0.004180908203125)


def test_judges_share_visibility_not_scores(tmp_path):
    tasks = {"q": dict(question="What happened?", criterion="One participant acted.")}
    arms = {"A": {"q": {"sample": True}}, "B": {"q": {"sample": True}}, "C": {"q": None}}
    judging.issue(tmp_path, tasks, arms)
    for name, code in (("one0", "C\t0"), ("two0", "P\t1")):
        directory = tmp_path / name
        assert len(cohort.read(directory / "panel.json")[0]["answers"]) == 1
        (directory / "grades.tsv").write_text(
            f"id\tgrade\tflag\treason\nt001\t{code}\tSupport checked for each condition\n"
        )
    scores = judging.align(tmp_path, tasks, arms)
    assert scores["A"] == scores["B"]
    assert scores["A"]["q"]["flag"]
    assert not scores["A"]["q"]["useful"] and not scores["C"]["q"]["complete"]
    assert not scores["C"]["q"]["flag"]


def test_source_seal_detects_content_change(tmp_path):
    dest = tmp_path / "identity.json"
    cohort.immutable(dest, {"a": 1, "b": 2})
    cohort.immutable(dest, {"b": 2, "a": 1})
    with pytest.raises(ValueError, match="Changed artifact"):
        cohort.immutable(dest, {"a": 2, "b": 1})


@pytest.mark.parametrize(
    "cite,link",
    [
        ("0", "test"),
        ("1,1", "test"),
        ("1,2,3", "test"),
        ("4", "test"),
        ("-", "orphan"),
        ("2", "-"),
        ("2", "word " * 61),
    ],
)
def test_no_cross_source_or_unverified_link(cite, link):
    with pytest.raises(ValueError):
        transfer_clients.parse(
            dict(proposal="Try it", test="Observe effects", cite=cite, link=link), 3
        )


def test_empty_source_does_not_imply_bad_advice():
    r = dict(legal=1, behavior=1, test=1, contributions=0, flag=0)
    result = transfer_scores.agree([r, r])
    assert result["advice"] and not result["grounded"] and not result["flag"]
    yes = dict(r, contributions=2)
    assert transfer_scores.agree([yes, yes])["grounded"]
    assert not transfer_scores.agree([yes, dict(yes, legal=0)])["advice"]
    assert not transfer_scores.agree([yes, dict(yes, contributions=1)])["two"]
    flagged = transfer_scores.agree([yes, dict(yes, flag=1)])
    assert flagged["flag"] and not flagged["grounded"] and not flagged["one"]


def test_score_table_will_not_accept_duplicate_ids(tmp_path):
    dest = tmp_path / "answer.tsv"
    dest.write_text("id\tgrade\nq1\tA\nq1\tB\n")
    with pytest.raises(ValueError):
        transfer_clients.read_table(dest, ["id", "grade"], ["q1", "q2"])


def test_ledger_rechecks_charge_and_limit():
    row = dict(stage="pick", prompt=1000, cached=20, generated=50, amount=peak_units(1000, 20, 50))
    assert ledger.summarize([row, row])["total"]["amount"] == row["amount"] * 2
    with pytest.raises(ValueError, match="Wrong tariff"):
        ledger.summarize([dict(row, amount=1)])
    with pytest.raises(ValueError, match="cap"):
        ledger.summarize([dict(row, prompt=4_000_000, amount=peak_units(4_000_000, 20, 50))])


def test_outstanding_reservations_survive_midnight(tmp_path, monkeypatch):
    monkeypatch.delenv("FUNATLAS_DAILY_CNY", raising=False)
    path = tmp_path / "usage.db"
    gate = meter.Meter(None, path, ceiling=100)
    with closing(sqlite3.connect(path)) as connection, connection:
        for i, stage in enumerate(("unrelated", meter.PREFIX + "pending")):
            connection.execute(
                "INSERT INTO requests(id,utc,stage,digest,amount) VALUES(?,?,?,?,?)",
                (str(i), "2020-03-15T00:00:00", stage, "d", 60),
            )
        now = datetime.now(UTC)
        gate.check_reservation(connection, now, 40)
        with pytest.raises(ValueError, match="ceiling reached"):
            gate.check_reservation(connection, now, 41)
    assert meter.usage(path)[meter.PREFIX + "pending"]["pending"] == 1
    with pytest.raises(ValueError):
        meter.Meter(None, path, ceiling=meter.CAP + 1)


def test_runtime_respects_explicit_lower_limit(tmp_path, monkeypatch):
    monkeypatch.setenv("FUNATLAS_DAILY_CNY", "0.00")
    gate = meter.Meter(None, tmp_path / "test.db")
    with closing(sqlite3.connect(gate.path)) as db, pytest.raises(RuntimeError, match="Daily"):
        gate.check_reservation(db, datetime.now(UTC), 1)


def segment(i):
    return _hit(2, "english", f"One player took a route {i}.", f"{i:014x}" + "f" * 50, 100)


def test_selection_fills_preserved_slots_before_expansion():
    original = [segment(i) for i in range(32)]
    translated = [segment(i) for i in range(50, 74)]
    english = [segment(i) for i in range(90, 116)]
    revised = paired_search.variant(original, english, translated)
    assert revised == original[:8] + translated[:10] + english[:14]
    assert paired_search.variant(original, [], []) == original
    original[12] = replace(original[12], sha256=original[10].sha256)
    original[15] = replace(original[15], span=original[2].span)
    assert len(paired_search.variant(original, [], [])) == 30


def test_context_never_crosses_an_account_or_unseen_gap(monkeypatch):
    monkeypatch.setattr(contrast_search, "masked", lambda: set())
    first = segment(1)

    def following(offset):
        return _hit(2, "english", "It led to another turn.", first.sha256, first.end + offset)

    right = following(1)
    assert contrast_search.context(first, [right, first]) == [first, right]
    assert contrast_search.context(
        first,
        [
            first,
            following(9),
            replace(right, app=5),
            replace(right, sha256="b" * 64),
            replace(right, language="schinese"),
        ],
    ) == [first]
    monkeypatch.setattr(contrast_search, "masked", lambda: {first.sha256})
    with pytest.raises(ValueError):
        contrast_search.context(first, [first, right])


def test_no_raw_fts_syntax_and_no_unsupported_tables():
    assert contrast_search.phrase(["save slot"], "english") == '("save slot")'
    with pytest.raises(ValueError):
        contrast_search.phrase(["test"], "other")
    fields = ("topic", "detail", "left", "right")
    plan = dict(
        english={k: ["calm", "pace", "action", "tension"] for k in fields},
        schinese={
            k: ["\u8282\u594f", "\u65f6\u95f4", "\u884c\u52a8", "\u538b\u529b"] for k in fields
        },
        probes=["One player ran out of time", "Another finished on their first attempt"],
    )
    paired_plan.validate(plan)
    plan["english"]["topic"][0] = '") OR card'
    with pytest.raises(ValueError):
        paired_plan.validate(plan)


def test_crossover_and_single_account_limit():
    for kind, arms in paired_clients.ARMS.items():
        groups = paired_clients.schedule(list(range(36)), kind)
        for deck in groups.values():
            assert len(set(q for q, _ in deck)) == len(deck)
            assert set(a for _, a in deck) == set(arms)
        assert sum(len(rows) for rows in groups.values()) == 72
    row = dict(cite="1,2", missing="-", hypothesis="-", test="-")
    assert paired_clients.parse(row, 2, False)[0] == [1, 2]
    for invalid in (
        row,
        dict(row, cite="-", missing="A claim"),
        dict(row, cite="1", test="Do this"),
    ):
        with pytest.raises(ValueError):
            paired_clients.parse(invalid, 2, True)
