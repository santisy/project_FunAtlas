"""Public replay, model-reading failures and the scope boundary. No private caches or API calls."""

import json
from collections import Counter
from dataclasses import replace
from types import SimpleNamespace

import pytest

from research.data_recovery import (
    audit_table,
    breadth_report,
    bulk,
    entailment,
    public_audit,
    public_edition,
    release_sample,
    supplement,
)
from research.data_recovery.receipts import digest

FIRST = "breadth-a"
ID = "a" * 16
YES = (1, 1, 1, 1, 1)
FIELD_ERROR = (1, 1, 0, 1, 0)
UNSUPPORTED = (0, 1, 1, 0, 0)
POSITIVE = {k: "yes" for k in entailment.CRITERIA}


def candidate():
    record = dict(
        key="item",
        screen="route",
        outcome="supported",
        checked={"x": 42},
        proposal={"x": 42},
        reread={"decision": "ok"},
    )
    scope = dict(key="item", request="check", checks=POSITIVE.copy(), verdict="ok")
    return supplement.Candidate(
        dict(item="item", request="route", route="prioritize"), record, scope, FIRST, ID, (YES, YES)
    )


@pytest.mark.parametrize("criterion", entailment.CRITERIA)
@pytest.mark.parametrize("judgment", ["no", "unclear"])
def test_one_doubt_holds_the_whole_claim(criterion, judgment):
    c = candidate()
    c.scope["checks"][criterion] = judgment
    rating = entailment.parse(json.dumps(c.scope["checks"]))
    assert rating["verdict"] == criterion
    assert not supplement.reviewed(c, individual=False)
    with pytest.raises(ValueError, match="incomplete"):
        release_sample.adjudicate([c.result], {"item": c.scope})
    c.scope["verdict"] = criterion
    revised = release_sample.adjudicate([c.result], {"item": c.scope})[0]
    assert revised["outcome"] == "scope-" + criterion and "checked" not in revised
    assert "checked" in c.result and "proposal" in revised


@pytest.mark.parametrize(
    "invalid",
    [
        None,
        "no",
        "[]",
        "{}",
        '{"speaker":"yes","speaker":"yes"}',
        json.dumps(dict(POSITIVE, source="yes")),
        json.dumps(dict(POSITIVE, meaning=True)),
    ],
)
def test_malformed_scope_is_never_a_vote(invalid):
    assert entailment.parse(invalid) == {"verdict": "schema"}


def test_all_checked_results_require_exactly_one_scope_reading():
    c = candidate()
    assert release_sample.adjudicate([c.result], {"item": c.scope}) == [c.result]
    with pytest.raises(ValueError, match="Incomplete"):
        release_sample.adjudicate([c.result], {})
    with pytest.raises(ValueError, match="Wrong scope source"):
        release_sample.adjudicate([c.result], {"item": dict(c.scope, key="another")})
    with pytest.raises(ValueError, match="incomplete"):
        release_sample.adjudicate([c.result], {"item": dict(c.scope, hold=True)})


@pytest.mark.parametrize("individual", [True, False])
def test_known_disagreement_hold_and_tampering_never_admitted(individual):
    c = candidate()
    assert supplement.reviewed(c, individual=individual)
    for invalid in (
        replace(c, votes=(FIELD_ERROR, YES)),
        replace(c, votes=(YES, UNSUPPORTED)),
        replace(c, votes=(YES,)),
        replace(c, mask="unsampled"),
        replace(c, votes=None),
        replace(c, scope=dict(c.scope, key="other")),
        replace(c, scope=dict(c.scope, hold={})),
        replace(c, result=dict(c.result, hold={})),
        replace(c, result=dict(c.result, proposal={})),
        replace(c, result=dict(c.result, reread=dict(decision="vague"))),
        replace(c, ref=dict(c.ref, request="other")),
    ):
        assert not supplement.reviewed(invalid, individual=individual)


def test_unsampled_requires_qualified_priority_and_no_votes():
    c = replace(candidate(), mask="unsampled", votes=None)
    assert supplement.reviewed(c, individual=False)
    assert not supplement.reviewed(c, individual=True)
    assert not supplement.reviewed(replace(c, ref=dict(c.ref, route="retain")), individual=False)
    for first in (False, True):
        for followup in (False, True):
            status = bulk.eligibility({"qualified": first}, {"qualified": followup})
            assert (status == "audited") == bool(first and followup)


def test_retry_cannot_turn_earlier_disagreement_into_unsampled():
    key = "note"
    row = dict(panel=FIRST, route="prioritize", pool="fresh", mask="unsampled")
    row.update({k: digest(k.encode()) for k in supplement.FIELDS[6:]})
    public_edition.binding(FIRST, key, row, None, individual=False)
    with pytest.raises(ValueError, match="Missing review"):
        public_edition.binding(FIRST, key, row, None, individual=True)
    with pytest.raises(ValueError, match="disagreement"):
        public_edition.binding(FIRST, key, row, (YES, YES), individual=False)
    row["mask"] = digest(f"FunAtlas/audit/{FIRST}/blind/{key}".encode())[:16]
    public_edition.binding(FIRST, key, row, (YES, YES), individual=True)
    with pytest.raises(ValueError, match="disagreement"):
        public_edition.binding(FIRST, key, row, (UNSUPPORTED, YES), individual=False)
    row["classification"] = row["limits_check"]
    with pytest.raises(ValueError, match="receipts"):
        public_edition.binding(FIRST, key, row, (YES, YES), individual=True)


def test_published_votes_recompute_joint_endpoints_before_threshold():
    pairs = {
        i: (YES, YES if i < 85 else FIELD_ERROR if i < 90 else UNSUPPORTED) for i in range(100)
    }
    assert audit_table.test_rule(audit_table.by_group(pairs, pairs))
    assert not audit_table.test_rule(audit_table.by_group(range(79), pairs))
    pairs[89] = (UNSUPPORTED, YES)
    assert not audit_table.test_rule(audit_table.by_group(pairs, pairs))
    pairs[89] = (FIELD_ERROR, YES)
    pairs[80] = (YES, FIELD_ERROR)
    assert not audit_table.test_rule(audit_table.by_group(pairs, pairs))


def test_panel_must_account_for_passes_and_unfavorable_cases():
    rows = {ID: dict(origin="fresh", mode="wish", group="passed")}
    votes = {ID: (YES, FIELD_ERROR)}
    entry = dict(
        pool="fresh",
        mode="wish",
        route="audit",
        scope="ok",
        core_both="1",
        fields_both="0",
        all_both="0",
    )
    breadth_report.reconcile(rows, votes, {ID: entry}, control=True)
    for data in ({}, {ID: dict(entry, all_both="1")}, {ID: dict(entry, scope="omitted")}):
        with pytest.raises(ValueError):
            breadth_report.reconcile(rows, votes, data, control=True)
    with pytest.raises(ValueError):
        breadth_report.reconcile(rows, votes, {ID: entry}, control=False)


def test_rejects_duplicate_missing_or_modified_table_rows(tmp_path):
    path = tmp_path / "votes.tsv"
    for invalid in ("id\tfoo\n1\t2\n1\t3\n", "id\tfoo\n1\n", "id\tfoo\n1\t2\t3\n"):
        path.write_text(invalid)
        with pytest.raises(ValueError):
            public_audit.table(path, digest(path.read_bytes()), ("id", "foo"))
    with pytest.raises(ValueError, match="Changed"):
        public_audit.table(path, digest(b"same"), ("id", "foo"))


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("group", "held"),
        ("origin", "older"),
        ("mode", "opinion"),
        ("topic", "agency"),
        ("language", "schinese"),
        ("genre", "idle"),
    ],
)
def test_grade_cannot_transfer_to_another_field_or_source(key, value):
    grade = dict(
        group="passed",
        origin="fresh",
        mode="rule",
        topic="puzzle",
        language="english",
        genre="puzzle",
    )
    item = SimpleNamespace(
        app=3, note=SimpleNamespace(topics=["puzzle"]), source=SimpleNamespace(language="english")
    )
    row = dict(pool="fresh", mode="rule")
    public_edition.sampled_fields(grade, row, item, {3: "puzzle"})
    with pytest.raises(ValueError, match="eligibility"):
        public_edition.sampled_fields({**grade, key: value}, row, item, {3: "puzzle"})


def test_changed_stage_rejected_before_decoding(tmp_path):
    source = supplement.DEST / FIRST
    manifest = json.loads((source / "manifest.json").read_bytes())
    folder = tmp_path / FIRST
    folder.mkdir()
    for p in source.iterdir():
        (folder / p.name).write_bytes(p.read_bytes())
    state = SimpleNamespace(pack=SimpleNamespace(revision=manifest["parent"]))
    public_edition.files(folder, state)
    (folder / "reviews.tsv").write_bytes(b"changed\n")
    with pytest.raises(ValueError, match="hash mismatch"):
        public_edition.files(folder, state)


@pytest.mark.parametrize("names", [(), ("breadth-b",), ("breadth-a", "breadth-a")])
def test_panels_require_explicit_ancestry(names):
    with pytest.raises(ValueError, match="order"):
        public_edition.load(names)


def test_first_edition_is_reproducible_offline():
    state, deltas, readings = public_edition.load(public_edition.PANELS)
    assert readings == Counter({True: 415})
    assert len(deltas) == 4 and state.high_water == {}
    assert state.pack.revision == "263ce35b4e874a269acb632f4daf5788493d759fdc5d8137a7416796a611dbc6"
    assert len(state.pack.notes) == 15922


def test_identity_and_fingerprint_of_followup_entries():
    c = candidate()
    card = dict(topics=["agency"], mode="rule")
    extended = replace(
        c,
        ref=dict(c.ref, pool="extension", genre="idle", language="english"),
        result=dict(c.result, checked=card, proposal=card),
    )
    data = bulk.eligibility_table("reach", [extended])
    table = bulk.population("reach", data, {}, 1)
    mask, fields = next(iter(table.items()))
    assert fields["card"] == digest(public_edition.canonical(card))
    assert mask == digest(b"FunAtlas/audit/reach/blind/item")[:16]
    assert bulk.population("reach", data, table, 1) == table
    for bad in (dict(fields, group="held"), dict(fields, mode="wish"), dict(fields, topic="tempo")):
        with pytest.raises(ValueError):
            bulk.population("reach", data, {mask: bad}, 1)
    with pytest.raises(ValueError, match="scope pass"):
        bulk.population("reach", data, {}, 2)
    with pytest.raises(ValueError, match="origin"):
        bulk.population("earlier", data, {}, 1)
    with pytest.raises(ValueError, match="origin"):
        bulk.population("reach", data.replace(b"extension", b"older"), {}, 1)


def test_public_replay_rejects_a_sensitive_field_before_output():
    stage = supplement.DEST / FIRST
    delta = public_edition.decode((stage / "update-001.json").read_bytes())
    item = delta.observations[0]
    row = (stage / "reviews.tsv").read_text().splitlines()[1].split("\t")
    facts = dict(zip(supplement.FIELDS, row, strict=True))
    check = delta.screening[item.note.key]
    assert public_edition.observation(item, check, facts)
    altered = item.note.model_copy(
        update={"statement": "One player says that their address is x@example.invalid"}
    )
    with pytest.raises(ValueError, match="Sensitive"):
        public_edition.observation(item.model_copy(update={"note": altered}), check, facts)


def test_complete_breadth_rule_uses_every_panel_except_low_score_controls():
    results = breadth_report.verify()
    assert results["qualified"]
    assert results["counts"]["drawn"] == 6966
    primary = results["priority"]
    assert primary["drawn"] == 5632
    assert primary["before"]["all_three"]["n"] == 632
    assert primary["after"]["all_three"]["n"] == 459
    assert primary["after"]["supported_and_useful"]["both_yes"] == 427
    assert primary["after"]["all_three"]["both_yes"] == 414
    assert primary["held"]["all_three"]["both_yes"] == 126
    assert results["control"]["after"]["all_three"]["both_yes"] == 1
