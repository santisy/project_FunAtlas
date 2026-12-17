"""The evidence screen assigns every in-scope pair and no out-of-scope pair."""

from collections import Counter
from itertools import product

from research.maker_workflows.witness_audit import screen


def test_complete_crossing_and_old_questions(monkeypatch):
    monkeypatch.setattr(screen, "GENRES", ("idle", "arcade"))
    monkeypatch.setattr(screen, "CAP", 88)
    reports = {f"{g}-{i}": dict(genre=g) for g in screen.GENRES for i in range(310)}
    work = {
        f"{g}-{kind}-{j}": dict(genre=g, kind=kind)
        for g, kind, j in product(screen.GENRES, ("personal", "contrast"), range(25))
    }
    checks = {
        f"old-{g}-{j}": dict(genre=g, key=f"{g}-{3 * j}")
        for g, j in product(screen.GENRES, range(16))
    }
    expected = Counter(
        (q, k) for q, t in work.items() for k, row in reports.items() if t["genre"] == row["genre"]
    )
    previous = None
    for seed in ["first", "second", "third"]:
        sequence = list(screen.schedule(seed, reports, work, checks))
        assert sequence != previous
        previous = sequence
        seen = Counter()
        embedded = Counter()
        for section in sequence:
            keys = section["panel"]
            assert len(set(keys)) == len(keys) <= 88
            kinds = Counter()
            for q in section["queries"].values():
                if q in work:
                    kinds[work[q]["kind"]] += 1
                    seen.update((q, k) for k in keys)
                else:
                    assert checks[q]["key"] in keys
                    embedded[q] += 1
            assert kinds == {"personal": 5, "contrast": 5}
        assert seen == expected and embedded == {q: 1 for q in checks}


def test_labels_are_local_and_bad_codes_survive_as_errors(monkeypatch):
    monkeypatch.setattr(screen, "SIZE", 2)
    notes = {f"s{i}": dict(statement=f"Example {i}", internal="private") for i in range(5)}
    tasks = {"q": dict(question="My question?", grade="unseen", key="never shown")}
    entry = dict(queries={"a": "q"}, panel=list(notes), tag=["idle", 1, 2])
    rows, brief = screen.render("fixture", entry, tasks, notes)
    assert "unseen" not in brief and "never shown" not in brief and "My question?" in brief
    assert "private" not in str(rows)
    responses = {
        r["id"]: dict(end=r["z_end"], hits=h)
        for r, h in zip(rows, ["a02 a02 a03", "a01 x01", "a02 a00"], strict=True)
    }
    responses[rows[0]["id"]]["end"] = "1234567"
    values, stats = screen.decode(rows, entry, responses)
    assert values == {"q": ["s1", "s2"]}
    assert stats == {"end_mismatch": 1, "duplicate": 1, "invalid": 4}


def test_require_same_set_and_conservative_confirmations():
    from research.maker_workflows.witness_audit.results import account, total
    from research.maker_workflows.witness_audit.sources import stage

    # Two disjoint valid pairs. Never mix the left of one with the right of the other.
    routes = {
        "lost": stage(["A", "D"], ["A"], ["A"], True),
        "filtered": stage(["A", "B", "D"], ["A", "D"], ["A", "D"], False),
        "omitted": stage(["A", "C", "D"], ["C", "D"], [], False),
        "later": stage(["C", "D"], ["C", "D"], ["C", "D"], False),
        "credited": stage(["C", "D"], ["C", "D"], ["C", "D"], True),
    }
    pairs = [("A", "B"), ("C", "D")]
    observation = account(pairs, routes, ["A", "D"])
    missing = account([("A", "E")], routes, ["A", "E"])
    partial = account([("B", "C")], routes, ["B"])
    unknown = account([], routes, ["A"])
    assert not observation["independent"] and observation["any_pool"]
    assert missing["missing_everywhere"] and missing["first_seen_in_survey"]
    assert partial["all_pools_combined"] and not partial["any_pool"]
    assert not unknown["missing_everywhere"] and not unknown["verified"]
    combined = total([observation, missing, partial, unknown])
    assert combined["verified"] == 3 and combined["missing_everywhere"] == 1
    groups = combined["stages"]
    assert groups["lost"]["other_credit"] == 4 and groups["lost"]["unavailable"] == 3
    for name, stage_name in zip(
        ("filtered", "omitted", "later", "credited"),
        ("filtered", "omitted", "later_loss", "full_match"),
        strict=True,
    ):
        assert groups[name][stage_name] == 1


def test_forbid_duplicate_records_and_accidental_credit():
    from research.maker_workflows.witness_audit.verification import permissible

    notes = {
        1: dict(document=8, span=1, statement="A short pause."),
        2: dict(document=9, span=4, statement="The other decision."),
        3: dict(document=8, span=5, statement="Something else."),
        4: dict(document=7, span=1, statement="Still different."),
        5: dict(document=5, span=3, statement="a short pause!"),
    }
    assert permissible([1], notes, "personal")
    assert not permissible([1], notes, "contrast")
    assert permissible([1, 2], notes, "contrast")
    assert all(not permissible([1, i], notes, "contrast") for i in (1, 3, 4, 5))
