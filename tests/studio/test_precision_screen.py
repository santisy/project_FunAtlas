"""Keep held-out games outside calibration and enforce the same decision path on replay."""

import json
from collections import Counter
from dataclasses import replace
from itertools import product
from types import SimpleNamespace

import pytest

from scripts.studio.field import precision_sample, precision_study, qualified, scrutiny
from scripts.studio.field.annotation import compact
from scripts.studio.field.capture import digest
from scripts.studio.field.questions import GROUPS
from tests.studio.test_v4_field import candidate, reply


def test_all_registered_resources_and_two_quotas():
    plan = precision_study.read(precision_study.PUBLIC / "precision-calibration.json")
    precision_study.check_code(plan)
    expected = Counter(
        {
            (g, role): n
            for g in GROUPS
            for role, n in precision_sample.quota("calibration", g).items()
        }
    )
    assert Counter((r["genre"], r["stratum"]) for r in plan["items"]) == expected
    assert len({r["key"] for r in plan["items"]}) == 120
    assert sum(sum(precision_sample.quota("test", g).values()) for g in GROUPS) == 180
    with pytest.raises(ValueError, match="Changed precision"):
        precision_study.check_code({**plan, "code": {}})


def test_source_first_request_does_not_reveal_a_proposal_or_a_vote():
    item = candidate()
    request = scrutiny.body(item, "record")
    raw = json.loads(request["messages"][-1]["content"])
    assert raw == {"source": "review", "passage": item.fragment.text}
    assert item.row.note.statement not in str(request)
    assert "recommended" not in str(request)
    with pytest.raises(ValueError, match="source-first"):
        scrutiny.body(item, "reconstruction")


def test_selection_rejects_exposed_source_even_for_a_different_fragment():
    item = candidate()
    x = item.row
    exclusions = {k: set() for k in precision_sample.exposure(x)}
    assert len(list(precision_sample.draw([x], {}, exclusions, "test"))) == 1
    exclusions["source_prefixes"].add(x.source.sha256[:14])
    assert not list(precision_sample.draw([x], {}, exclusions, "test"))
    with pytest.raises(ValueError, match="Repeated"):
        list(precision_sample.draw([x, x], {}, exclusions, "calibration"))


@pytest.mark.parametrize(
    "kind,body",
    [
        ("record", '{"observable":0}'),
        ("countercheck", '{"issue":"none","verdict":"pass","operation":"coins","effect":"coins"}'),
        (
            "countercheck",
            '{"issue":"none","verdict":"pass","operation":"coins","effect":"missing"}',
        ),
        ("deliberation", '{"verdict":"pass","verdict":"scope"}'),
        ("deliberation", '{"verdict":"pass","secret":true}'),
        ("deliberation", '[{"verdict":"pass"}]'),
    ],
)
def test_malformed_outputs_and_fabricated_evidence_do_not_pass(kind, body):
    assert scrutiny.parse(body, kind, "Spend coins to enter the store.")[0] == "invalid"


def test_short_circuit_reconstruction_and_conflicting_trace(tmp_path):
    calls = []

    def fail_first(stage, body):
        calls.append(stage)
        return reply(body, '{"observable":false}')

    (tmp_path / "receipts").mkdir()
    item = candidate()
    checks = ["reconstruction", "deliberation"]
    row = qualified.qualify(item, checks, tmp_path, SimpleNamespace(measure=fail_first))
    assert calls == ["field04-precision-record"]
    assert row == qualified.qualify(item, checks, tmp_path, None)
    assert item.fragment.text not in str(row)
    path = tmp_path / "decisions.jsonl"
    path.write_text(compact(row))
    result, fees = qualified.verify_ledger(path, checks)
    assert result[item.fragment.key] == "no-operation" and len(fees) == 1
    row["checks"][0]["verdict"] = "pass"
    path.write_text(compact(row))
    with pytest.raises(ValueError, match="Incomplete"):
        qualified.verify_ledger(path, checks)


def test_late_rejection_and_truncation_do_not_disclose_original_words(tmp_path):
    item = candidate()
    entry = dict(
        observable=True,
        anchor="reroll",
        operation="Pay to refresh",
        outcome="No funds",
        qualifications="last coin",
        appraisal="none",
    )
    (tmp_path / "receipts").mkdir()

    def editor(stage, body):
        if stage.endswith("-record"):
            return reply(body, compact(entry))
        assert entry["outcome"] in body["messages"][-1]["content"]
        return reply(body, "sensitive fragment", finish="length")

    review = scrutiny.inspect_one(item, "reconstruction", tmp_path, SimpleNamespace(measure=editor))
    assert len(scrutiny.validate(review)) == 2
    assert review["verdict"] == "incomplete"
    assert "sensitive fragment" not in str(review)
    assert all("sensitive fragment" not in f.read_text() for f in (tmp_path / "receipts").iterdir())
    review["calls"][-1]["content"] = "unexpected private text"
    with pytest.raises(ValueError, match="receipt"):
        scrutiny.validate(review)


def test_different_labels_for_calibration_and_unseen_holds():
    rows = {"p": "pass", "x": "scope", "c": "pass", "t": "pass"}
    assert qualified.decisions(rows, {"c": "hold", "x": "hold"}, {"t": "hold"}) == {
        "c": "calibration",
        "x": "precision",
        "t": "validation",
    }
    with pytest.raises(ValueError, match="Overlapping"):
        qualified.decisions(rows, {"p": "pass"}, {"p": "hold"})
    with pytest.raises(ValueError, match="survive"):
        qualified.decisions(rows, {}, {"x": "pass"})


def test_registered_score_prefers_precision_but_rejects_a_missing_group(tmp_path):
    (tmp_path / "receipts").mkdir()
    records = []
    truth = []
    runs = {m: [] for m in scrutiny.METHODS}
    for group, i in product(GROUPS, range(5)):
        key = digest(group + str(i))
        records.append({"genre": group, "key": key})
        truth.append(
            {"key": key, "decision": "pass" if i < 4 else "hold", "statement": "ok", "useful": "ok"}
        )
        for method in scrutiny.METHODS:
            c = candidate()
            c = replace(c, fragment=replace(c.fragment, text=c.fragment.text + " " + key))

            def create(_stage, body):
                return reply(body, '{"verdict":"pass"}')

            r = scrutiny.inspect_one(c, method, tmp_path, SimpleNamespace(measure=create))
            r["key"] = key
            if method == "deliberation" and i == 4:
                r["calls"][0]["verdict"] = r["verdict"] = "label"
            runs[method].append(r)
    ranked = precision_study.score({"items": records}, truth, runs)
    assert len(ranked) == 8
    assert ranked[0]["methods"] == ["deliberation"]
    assert ranked[0]["precision"] == ranked[0]["recall"] == ranked[0]["f_half"] == 1
    assert ranked[1]["methods"] == []
    assert all(not row["eligible"] for row in ranked[2:])


def test_additional_discussions_are_independent_and_cannot_restore_rejected_notes():
    from scripts.studio.field.qualified import decisions

    results = {"a": "pass", "b": "pass", "c": "label"}
    assert decisions(results, {}, {"a": "hold"}, {"b": "hold"}) == {
        "a": "validation",
        "b": "discussion-review",
        "c": "precision",
    }
    assert decisions(results, {}, {"a": "pass"}, {"b": "pass"}) == {"c": "precision"}
    with pytest.raises(ValueError, match="Overlapping"):
        decisions(results, {}, {"a": "hold"}, {"a": "pass"})
    with pytest.raises(ValueError, match="survive"):
        decisions(results, {}, {}, {"c": "pass"})


def test_discussion_version_is_required_and_missing_appraisal_cannot_be_filled():
    from scripts.studio.field.discussion_audit import FIELDS, assess, counts

    sample = {
        "key": "g123-known",
        "app": 123,
        "genre": "idle",
        "build": "demo_or_prototype",
        "absent": ["stance"],
    }
    entry = {
        "key": sample["key"],
        **dict.fromkeys(FIELDS, "ok"),
        "decision": "pass",
        "reason": "The account specifies an upgrade delay in this prototype.",
    }
    with pytest.raises(ValueError, match="stance"):
        assess(sample, entry)
    entry["stance"] = "na"
    assert assess(sample, entry) == "pass"
    entry.update(version="fail")
    with pytest.raises(ValueError, match="Inconsistent"):
        assess(sample, entry)
    entry.update(decision="hold", reason="The proposal transfers a demo condition to a release.")
    assert assess(sample, entry) == "hold"
    results = counts({entry["key"]: "hold"}, [sample])
    assert results["genre"]["idle"] == results["build"]["demo_or_prototype"] == {"hold": 1}


def test_precision_audit_reconciles_roster_and_conditional_fields(tmp_path):
    import shutil

    for ext in ("json", "tsv"):
        shutil.copy(qualified.PUBLIC / ("precision-calibration." + ext), tmp_path)
    result = qualified.assessment_summary(tmp_path, "calibration")
    assert result["overall"]["selected"] == 120 and result["unfilled"] == {}
    assert result["overall"]["passes"] == 86
    assert result["overall"]["fields"]["condition"] == {"ok": 9, "available": 9}
    assert result["by_source"]["update"]["fields"]["mechanic"]["available"] == 0
    assert result["by_genre"]["idle"]["passes"] == 10
    path = tmp_path / "precision-calibration.tsv"
    header, *records = path.read_text().splitlines()
    for name, value in (
        ("genre", "idle"),
        ("app", "1"),
        ("rank", "8"),
        ("topic", "fail"),
        ("decision", "hold"),
    ):
        row = records[0].split("\t")
        row[header.split("\t").index(name)] = value
        path.write_text("\n".join([header, "\t".join(row), *records[1:]]) + "\n")
        with pytest.raises(ValueError):
            qualified.grades(tmp_path, "calibration")


def test_sensitivity_reuses_calibration_receipts_without_changing_the_policy():
    result = qualified.calibration_sensitivity(qualified.PUBLIC)
    assert result["omitted_titles"] == 108
    assert result["top_rank_counts"] == {"deliberation": 106, "countercheck+deliberation": 2}
    low, high = result["f_half_margin_range"]
    assert low < 0 < high
    assert result["selected_policy"] == precision_study.verify()[0]["methods"]
