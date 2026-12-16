"""Exercise the supplemental search comparison with no database or inference."""

from collections import Counter
from hashlib import sha256
from types import SimpleNamespace

import pytest

from funatlas.studio.names import Names
from funatlas.studio.retrieval import Matches, Ranking
from scripts.studio.field import depth_questions as prompts
from scripts.studio.field import depth_search as search


@pytest.fixture(scope="module")
def published():
    return prompts.questions()


def test_public_questions_follow_the_independent_sample(published):
    assert [q["id"] for q in published] == [f"d{i:02d}" for i in range(1, 26)]
    assert len({q["app"] for q in published}) == 25
    assert Counter(q["genre"] for q in published) == dict.fromkeys(prompts.GENRES, 5)
    for genre in prompts.GENRES:
        group = [q for q in published if q["genre"] == genre]
        assert [q["batch"] for q in group] == [1, 2, 1, 2, 2]
        assert [q["style"] for q in group] == ["named", "anonymous", "anonymous", "named", "named"]
        for row in group:
            assert (row["title"].casefold() in row["question"].casefold()) == (
                row["style"] == "named"
            )
            assert row["key"].casefold() not in row["question"].casefold()


@pytest.mark.parametrize(
    "fault",
    [
        "column",
        "order",
        "missing",
        "title",
        "lowercase",
        "anonymous",
        "copied",
        "key",
        "control",
        "long",
    ],
)
def test_author_cannot_supply_answers_or_bypass_style(monkeypatch, published, fault):
    targets = [{k: v for k, v in q.items() if k != "question"} for q in published]
    rows = [dict(id=q["id"], question=q["question"]) for q in published]
    named, anonymous = targets[:2]
    if fault == "column":
        rows[0]["target"] = named["key"]
    elif fault == "order":
        rows[0], rows[1] = rows[1], rows[0]
    elif fault == "missing":
        rows.pop()
    elif fault == "title":
        rows[0]["question"] = "How did the player feel about the clock?"
    elif fault == "lowercase":
        rows[0]["question"] = f"What happened in {named['title'].lower()}?"
    elif fault == "anonymous":
        rows[1]["question"] = f'What did the player learn in "{anonymous["title"].lower()}"?'
    elif fault == "copied":
        named["statement"] = "One player noticed several missing cards in the shop."
        rows[0]["question"] = f"In {named['title']}, why were SEVERAL missing cards, in the bag?"
    elif fault == "key":
        rows[0]["question"] += " " + named["key"].upper()
    elif fault == "control":
        rows[0]["question"] += "\nSecond line"
    else:
        rows[0]["question"] += "x" * 361
    monkeypatch.setattr(prompts, "targets", lambda: iter(targets))
    monkeypatch.setattr(prompts, "tsv", lambda _: iter(rows))
    with pytest.raises(ValueError):
        prompts.questions()


def edition(*, updated=False):
    catalog = {1: SimpleNamespace(title="Pebble Fair"), 2: SimpleNamespace(title="Night Loom")}
    ids = "abcdefg" + ("xyz" if updated else "")
    apps = {**dict.fromkeys(ids, 1), "foreign": 2, "patch": 1, "listing": 1}
    return SimpleNamespace(
        revision="child" if updated else "base",
        catalog=catalog,
        names=Names(catalog, {}, broad=True),
        apps=apps,
        notes={
            key: SimpleNamespace(
                statement=f"Player account {number}.",
                digest=key,
                kind="report",
                source="news" if key == "patch" else "review",
                experience=None,
            )
            for number, key in enumerate(apps)
            if key != "listing"
        },
        sources={
            "news": SimpleNamespace(channel="announcement"),
            "review": SimpleNamespace(channel="review"),
        },
        proposals={"listing": SimpleNamespace(source="store")},
    )


def test_only_question_text_and_permitted_scope_reach_search(monkeypatch):
    pack = edition(updated=True)
    text = "How does the market work in Pebble Fair?"
    controls = [dict(id="r01", history="Night Loom", question="What changed?", key="foreign")]
    hidden = dict(
        id="d01",
        question=text,
        style="named",
        key="x",
        title="Night Loom",
        app=2,
        genre="puzzle",
        statement="Hidden target answer.",
    )
    monkeypatch.setattr(search, "questions", lambda: [hidden])
    monkeypatch.setattr(search, "controls", lambda _: controls)
    cases = search.cases(pack)
    assert cases == [
        dict(id="d01", text=text, style="named", key="x"),
        dict(id="r01", text="Night Loom What changed?", style="control", key="foreign"),
    ]
    calls = []

    def fake_rank(conn, lib, query, **scope):
        calls.append((query, scope))
        return Ranking([], [], Matches({}, {}, False), {})

    monkeypatch.setattr(search, "rank", fake_rank)
    for case in cases:
        assert search.results(pack, case, live=(object(), object()))["top"] == []
    assert calls == [
        (text, dict(apps=[1], channels=["review"], study=False)),
        ("Night Loom What changed?", dict(apps=[2], channels=None, study=False)),
    ]


def test_saved_fusion_prefers_shared_result_without_pinning_the_target():
    pack = edition(updated=True)
    q = dict(id="d01", style="named", text="In Pebble Fair, what happens?", key="x")
    ranks = dict(lexical=["a", "b"], vector=["c", "b"])
    hit = search.results(pack, q, saved=ranks)
    assert hit == dict(id="d01", apps=[1], top=["b", "c", "a"], **ranks)
    assert search.results(pack, dict(q, key="a"), saved=ranks) == hit
    broad = dict(q, text="Compare Pebble Fair and Night Loom.")
    assert search.results(pack, broad, saved=dict(lexical=["foreign"], vector=[]))["apps"] is None
    # A close third place from a second game moves ahead of the repeated title.
    keys = ["a", "b", "foreign"]
    mixed = search.results(pack, broad, saved=dict(lexical=keys, vector=keys))
    assert mixed["top"] == ["a", "foreign", "b"]
    control = dict(q, style="control")
    assert search.results(pack, control, saved=dict(lexical=[], vector=["patch"]))["top"] == [
        "patch"
    ]


@pytest.mark.parametrize("side", ["lexical", "vector"])
@pytest.mark.parametrize("key", ["foreign", "patch", "listing", "x"])
def test_each_component_enforces_edition_app_and_channel(side, key):
    query = dict(id="d01", style="named", text="Which cards are in Pebble Fair?", key="x")
    saved = dict(lexical=[], vector=[])
    saved[side] = [key]
    with pytest.raises(ValueError, match="Unexpected evidence scope"):
        search.results(edition(), query, saved=saved)


@pytest.mark.parametrize("side", ["lexical", "vector"])
def test_forty_distinct_candidates_yield_ten_without_injecting_a_lower_target(side):
    pack = edition()
    keys = [f"r{i}" for i in range(41)]
    for k in keys:
        pack.apps[k] = 1
        pack.notes[k] = SimpleNamespace(digest=k, source="review", kind="report", experience=None)
    query = dict(id="d01", style="anonymous", text="How did the trade work?", key=keys[10])
    saved = dict(lexical=[], vector=[])
    saved[side] = keys[:40]
    assert search.results(pack, query, saved=saved)["top"] == keys[:10]
    for invalid in (keys, keys[:2] * 2):
        saved[side] = invalid
        with pytest.raises(ValueError, match="Unexpected search depth"):
            search.results(pack, query, saved=saved)


@pytest.fixture
def study():
    """Equal component ranks make the fused order explicit. All keys refer to one game."""
    inputs = [
        dict(id="d01", style="named", text="What happens in Pebble Fair?", key="x"),
        dict(id="d02", style="anonymous", text="What led to a lost turn?", key="y"),
        dict(id="d03", style="anonymous", text="How were gifts awarded?", key="z"),
        dict(id="r01", style="control", text="What were the fees?", key="e"),
        dict(id="r02", style="control", text="How was the shop changed?", key="f"),
    ]

    def ranked(orders):
        return [
            dict(
                id=q["id"],
                apps=[1] if q["style"] == "named" else None,
                lexical=list(order),
                vector=list(order),
                top=list(order),
            )
            for q, order in zip(inputs, orders, strict=True)
        ]

    raw = dict(
        base="base",
        update="child",
        inputs=search.digest(inputs),
        model=search.MODEL_REV,
        parent_restored=True,
        before=ranked(["abcd", "efga", "", "abcdef", "abcdef"]),
        after=ranked(["xdba", "gfdaby", "", "abcdxe", "abcdfe"]),
    )
    return inputs, raw


def validate(inputs, raw):
    return search.validate(edition(), edition(updated=True), inputs, raw)


@pytest.mark.parametrize(
    "fault",
    [
        "parent",
        "edition",
        "encoder",
        "input",
        "extra",
        "apps",
        "ranking",
        "identity",
        "injected",
        "truncated",
    ],
)
def test_validation_recomputes_scopes_and_selected_rows(study, fault):
    inputs, raw = study
    if fault == "parent":
        raw["parent_restored"] = False
    elif fault == "edition":
        raw["update"] = raw["base"]
    elif fault == "encoder":
        raw["model"] = "other"
    elif fault == "input":
        inputs[0]["text"] += " Edited"
    elif fault == "extra":
        raw["pins"] = ["x"]
    elif fault == "apps":
        raw["after"][1]["apps"] = [1]
    elif fault == "ranking":
        raw["before"][0]["top"].reverse()
    elif fault == "identity":
        raw["before"][0]["id"] = "d02"
    elif fault == "injected":
        raw["after"][2]["top"] = ["z"]
    else:
        raw["after"].pop()
    with pytest.raises(ValueError):
        validate(inputs, raw)


def test_masked_union_blinds_membership_rank_and_target(study):
    inputs, raw = study
    panels, labels = validate(inputs, raw)
    pack = edition(updated=True)
    assert [p["question"] for p in panels] == [q["text"] for q in inputs[:3]]
    assert panels[-1]["entries"] == []
    assert len(labels) == 9
    for panel, q, keys in zip(panels, inputs[:3], ["abcdx", "defg", ""], strict=True):
        assert set(panel) == {"question", "entries"}
        ordered = sorted(
            keys, key=lambda key: sha256(f"player-support-v1/{q['id']}/{key}".encode()).digest()
        )
        assert [labels[e["id"]] for e in panel["entries"]] == [(q["id"], k) for k in ordered]
        for index, key in enumerate(ordered):
            expected_id = q["id"] + chr(97 + index)
            assert panel["entries"][index] == dict(
                id=expected_id, game="Pebble Fair", statement=pack.notes[key].statement
            )
    swapped = dict(raw, before=raw["after"], after=raw["before"])
    assert search.panels(pack, inputs, swapped) == (panels, labels)


def judgments(labels):
    support = {("d01", "d"): "direct", ("d02", "e"): "direct", ("d02", "d"): "unrelated"}
    return [
        dict(
            id=label,
            support=support.get(pair, "related"),
            reason="Checked the requested choice and the player's situation.",
        )
        for label, pair in labels.items()
    ]


def test_direct_support_and_target_rank_are_separate_outcomes(study):
    inputs, raw = study
    panels, labels = validate(inputs, raw)
    marks = judgments(labels)
    score = search.assess(inputs, raw, panels, labels, marks)
    assert score["judged"] == 9
    assert score["all"] == dict(
        n=3,
        before=1,
        after=1,
        gains=["d01"],
        losses=["d02"],
        target={"1": 1, "3": 1, "5": 1, "10": 2},
    )
    assert score["named"]["after"] == 1 and score["anonymous"]["after"] == 0
    assert score["control"] == dict(n=2, before=1, after=1, gains=["r02"], losses=["r01"])
    assert score["cases"][2] == dict(
        id="d03", style="anonymous", before=None, after=None, old=False, new=False
    )
    assert score["search"] == search.digest(raw)
    assert score["panels"] == search.digest(panels)
    assert score["judgments"] == search.digest(marks)
    related = [dict(mark, support="related") for mark in marks]
    rescored = search.assess(inputs, raw, panels, labels, related)
    assert rescored["all"]["target"] == score["all"]["target"]
    assert rescored["all"]["before"] == rescored["all"]["after"] == 0


@pytest.mark.parametrize(
    "fault", ["missing", "reordered", "label", "empty", "private", "extra", "leaked"]
)
def test_bad_blind_judgments_and_baseline_leaks_are_rejected(study, fault):
    inputs, raw = study
    panels, labels = validate(inputs, raw)
    marks = judgments(labels)
    if fault == "missing":
        marks.pop()
    elif fault == "reordered":
        marks.reverse()
    elif fault == "label":
        marks[0]["support"] = "yes"
    elif fault == "empty":
        marks[0]["reason"] = ""
    elif fault == "private":
        marks[0]["reason"] = "Unprintable\tseparator"
    elif fault == "extra":
        marks[0]["rank"] = 1
    else:
        inputs[0]["key"] = "a"
    with pytest.raises(ValueError):
        search.assess(inputs, raw, panels, labels, marks)


def test_saved_score_detects_changed_components_even_if_the_top_ten_still_agree(monkeypatch, study):
    inputs, raw = study
    panels, labels = validate(inputs, raw)
    marks = judgments(labels)
    score = search.assess(inputs, raw, panels, labels, marks)
    records = {search.SEARCH: raw, search.SCORE: score}
    monkeypatch.setattr(search, "read", records.__getitem__)
    monkeypatch.setattr(search, "cases", lambda _: inputs)
    monkeypatch.setattr(search, "tsv", lambda _: iter(marks))
    pair = edition(), edition(updated=True)
    assert search.verify(pair) == score
    # The vector list still supplies the last record. Selected keys and judgments agree.
    raw["after"][0]["lexical"].pop()
    assert validate(inputs, raw) == (panels, labels)
    with pytest.raises(ValueError, match="Changed supplemental comparison"):
        search.verify(pair)
