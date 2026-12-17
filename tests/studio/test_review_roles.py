"""No attribution from withheld sources or accidental duplication of the same exposure."""

from copy import deepcopy

from research.maker_workflows.review_roles import roles, verdict


def make():
    return dict(
        kind="revision",
        author=1,
        genre="deckbuilder",
        draft="Offer a smaller shield.",
        question="Keep a real choice.",
        examples={"key-a": "One player saved a shield.", "key-b": "A timer hid a trade."},
    )


def test_direct_and_indirect_examples_keep_distinct_fields():
    task = {"q": make()}
    rows = roles.boards("seed", task)["q"]
    assert len(rows) == 2
    assert sorted(tuple(v["arms"]) for v in rows.values()) == [("C", "B"), ("N", "W")]
    reviews = {
        "q": {
            a: dict(response="Try " + str(show), basis="hidden detail")
            for a, (show, _) in roles.ARMS.items()
        }
    }
    editors = roles.boards("seed", task, reviews=reviews)["q"]
    assert len(editors) == 4
    for view in editors.values():
        (a,) = view["arms"]
        critic, editor = roles.ARMS[a]
        assert bool(view["public"]["reports"]) == editor
        assert view["public"]["question"] == dict(
            original_brief=task["q"]["question"],
            proposal=task["q"]["draft"],
            review_note="Try " + str(critic),
        )
        assert "hidden detail" not in str(view["public"])
    empty = make()
    empty["examples"] = {}
    assert len(roles.boards("seed", {"q": empty})["q"]) == 1


def test_combination_flags_and_keep_detection():
    scores = {
        a: dict(
            ratings=dict(rank=1 if a == "C" else 2, legal=1, test=1),
            review=dict(support="P", error=0),
            edit=dict(support="N", error=0),
        )
        for a in "UNCWB"
    }
    control = deepcopy(scores)
    scores["B"]["edit"] = dict(support="N", error=1)
    scores["N"]["ratings"]["test"] = 0
    replies = {
        "q": {
            a: dict(response=make()["draft"], refs={"a": "key-a"} if a in "BC" else {})
            for a in "NCWB"
        }
    }
    result = verdict.assess([{"q": control}, {"q": scores}], replies, replies, {"q": make()})["q"]
    assert result["C"]["useful"] and result["C"]["kept"]
    assert result["B"]["flagged"] and not result["B"]["useful"]
    assert not result["N"]["useful"] and not result["N"]["test"]


def test_direction_effect_size_and_leave_one_author_out():
    tasks = {i: dict(**{**make(), "author": i % 25}) for i in range(300)}
    rows = {i: {a: dict(ranks=[1, 1] if a == "C" else [2, 2]) for a in "NCWBU"} for i in tasks}
    contrasts = verdict.paired(tasks, rows)
    counts = {a: dict(legal=285, flagged=0) for a in "CWN"}
    assert all(verdict.qualifies(counts, contrasts).values())
    assert contrasts["C_N"]["wins"] == 300
    assert contrasts["N_B"]["unresolved"] == 300
    assert contrasts["C_W"]["omit_author"] == [1, 1]
    counts["W"]["legal"] = 292
    assert not verdict.qualifies(counts, contrasts)["legal"]
