"""Review audit regressions using made-up passages and the masked worksheets."""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
from hashlib import sha256

import pytest

from funatlas.studio.sources import Span

from ..replay import load
from . import schedule, source, tally, verify


def entry(s, prefix=""):
    data = s.encode()
    left = len(prefix.encode())
    return Span(start=left, end=left + len(data), sha256=sha256(data).hexdigest())


def test_exact_utf8_ranges():
    text = "The weather is calm and the player can collect berries from a small orchard."
    earlier = (
        "A distant tree shakes each time the character deposits a stack of nuts into the barn."
    )
    before = "é🙂\n"
    after = "The broken bridges prevent a crossing until the player has collected enough rocks."
    ref = entry(text, before + earlier + " ")
    document = before + earlier + " " + text + " " + after
    pieces, why = source.eligible(document, [("a", ref)], set(), "english")
    assert why == "eligible"
    assert [p["text"] for p in pieces] == [text, earlier, after]
    assert pieces[1]["span"]["start"] == len(before.encode())
    assert pieces[2]["span"]["start"] == ref.end + 1
    for p in pieces:
        s = p["span"]
        assert document.encode()[s["start"] : s["end"]].decode() == p["text"]
        assert s["sha256"] == sha256(p["text"].encode()).hexdigest()
    with pytest.raises(ValueError, match="Original lost"):
        source.eligible(
            document, [("a", ref.model_copy(update={"sha256": "0" * 64}))], set(), "english"
        )


def test_disjoint_from_all_originals_and_deduplicated(monkeypatch):
    x = "My guide can stay on this map while the ship makes a second trip."
    y = "I counted ten units of grain after bringing a cart into the port."
    z = "The residents only ask for ingredients after the first winter."
    text = " ".join([x, y, z, z])
    both = [("x", entry(x)), ("y", entry(y, x + " "))]
    pieces, why = source.eligible(text, both, set(), "english")
    assert why == "eligible"
    assert [p["text"] for p in pieces[:2]] == [x, y]
    assert Counter(p["text"] for p in pieces[2:]) == {z: 1, z + " " + z: 1}
    assert pieces[2]["span"]["start"] == len((x + " " + y + " ").encode())
    assert source.eligible(
        text, both, {source.clean_key(z), source.clean_key(z + " " + z)}, "english"
    ) == ([], "no_other")
    monkeypatch.setattr(source, "visible", lambda _: False)
    assert source.eligible(text, both, set(), "english") == ([], "blocked_core")


@pytest.mark.parametrize(
    "part",
    [
        "Thx Sample",
        "ｔｈｘ Sample",
        "＃field",
        "tester",
        "profile",
        "follow me",
        "@dummy",
        "click here",
        "~ Example",
    ],
)
def test_hold_instead_of_truncate(part):
    assert not source.visible("A level reset reveals this pane. " + part + ".")


def test_fusion_and_ties():
    assert schedule.rerank([1, 4, 8], [4, 1, 3]) == [1, 4, 3, 8]
    assert schedule.rerank([], [9, 4, 5]) == [9, 4, 5]
    assert schedule.rerank([], []) == []


def test_reread_cannot_rescue():
    first = {("q", 0): "A", ("q", 1): "Q", ("q", 2): "H"}
    assert set(schedule.isolation(first)) == {("q", 0), ("q", 1)}
    marks = {i: "R" if k[1] == 0 else "A" for i, k in enumerate(schedule.isolation(first), 1)}
    assert schedule.joint(first, marks) == {("q", 0): "AR", ("q", 1): "QA"}
    for bad in [{}, {1: "A"}, {1: "A", 2: "X"}, {1: "A", 2: "N", 3: "H"}]:
        with pytest.raises(ValueError, match="Incomplete"):
            schedule.joint(first, bad)


@pytest.fixture(scope="module")
def inputs():
    return load("link-grades"), load("review-ranks")


def test_filter_first_then_fuse(inputs):
    rules, pack = inputs
    row = pack["candidates"]
    selection = schedule.panel(rules, pack)
    assert len(selection) == 222
    positions = {r["anchor"]: i for i, r in enumerate(row) if r["anchor"]}
    cleared = 0
    for q, parts in selection.items():
        methods = parts["arms"]
        assert set(parts["cells"]) == set(methods.values()) - {None}
        pool = pack["orders"][q]
        if not parts["documents"]:
            assert set(methods.values()) == {None}
            continue
        first = [positions[k] for k in rules[q]["order"]["hybrid"] if k in positions]
        assert methods["first"] == first[0]
        assert methods["second_core"] == (first[1] if len(first) > 1 else None)
        doc = row[first[0]]["document"]
        for role in ("sibling", "random"):
            assert not row[methods[role]]["anchor"] and row[methods[role]]["document"] == doc
        assert row[methods["wide"]]["document"] == row[methods["partner"]]["document"]
        # Independent sum with literal ranks, recomputed on the surviving document.
        scores = Counter()
        for lane in pool.values():
            k = 60
            for i in lane:
                if row[i]["document"] == doc:
                    k += 1
                    scores[i] += 1 / k
        assert methods["sibling"] == min(scores, key=lambda i: (-scores[i], i))
        cleared += 1
    assert cleared == 207


def test_broken_rank_or_overlap(inputs):
    rules, pack = inputs
    wrong = deepcopy(pack)
    key = next(q for q, r in wrong["orders"].items() if r["dense"])
    lane = wrong["orders"][key]["dense"]
    lane.append(lane[0])
    with pytest.raises(ValueError, match="same-title"):
        schedule.panel(rules, wrong)
    pieces = wrong["candidates"]
    origin = next(v for v in pieces if v["anchor"])
    other = next(v for v in pieces if not v["anchor"] and v["document"] == origin["document"])
    other["span"]["start"] = origin["span"]["start"]
    other["span"]["end"] = other["span"]["start"] + other["characters"]
    pieces.sort(key=schedule.locator)
    with pytest.raises(ValueError, match="overlap"):
        schedule.panel(rules, wrong)


@pytest.mark.parametrize("bad", [True, 1.0, -1, 999999999])
def test_foreign_index(bad, inputs):
    pack = inputs[1]
    key = next(iter(pack["orders"]))
    wrong = {**pack, "orders": {key: dict(lexical=[], dense=[bad])}}
    with pytest.raises(ValueError, match="passage index"):
        verify.public_inputs(lambda n: wrong if n == "review-ranks" else load(n))


def test_strength_and_withdrawal():
    item = dict(rule_check="S", scope="P", detail="N", matched_twice=True)
    assert verify.keep(item, "FP") and not verify.keep(item, "F")
    assert verify.keep(dict(item, scope="F"), "F")
    for error in [
        dict(rule_check="B"),
        dict(rule_check="H"),
        dict(scope="W"),
        dict(detail="H"),
        dict(matched_twice=False),
    ]:
        assert not verify.keep({**item, **error}, "FP")


def test_results_and_pair_counts():
    assert verify.check_all(load) == {
        "gap": {"part_or_focus": 28, "focus": 5},
        "reference": {"part_or_focus": 43, "focus": 13},
    }
    study = load("review-results")
    gap = study["results"]["gap"]
    assert (
        gap["comparisons"]["budget"]["gained"] == 16 and gap["comparisons"]["budget"]["lost"] == 3
    )
    assert gap["have_two"]["n"] == 97
    repeated = study["readings"]["isolated"]
    assert sum(repeated.values()) == 334 and repeated["AA"] == 160
    with pytest.raises(ValueError, match="Duplicate game"):
        tally.compare([{"app": 1}, {"app": 1}], "wide", "first")
