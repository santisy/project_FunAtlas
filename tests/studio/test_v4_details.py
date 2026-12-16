import json
from types import SimpleNamespace

import pytest

from scripts.studio.field import details as d

TEXT = "On the last turn, two players lost their lead."


def test_two_forms_share_statement_and_parse_reversed_roles():
    notes = {key: SimpleNamespace(statement=key + " " + TEXT) for key in ("x", "y")}
    jobs = list(d.jobs(notes))
    assert [(key, form) for key, form, _ in jobs] == [
        ("x", "copy"),
        ("x", "positions"),
        ("y", "positions"),
        ("y", "copy"),
    ]
    a, b = [item[2] for item in jobs[:2]]
    assert a["messages"][1] == b["messages"][1]
    assert json.loads(a["messages"][1]["content"])["words"][-1] == [10, "lead."]
    assert a["messages"][0] != b["messages"][0]
    pair = "emitted", ("On the last turn", "two players lost their lead")
    assert d.extract(TEXT, '{"response":[5,9],"condition":[1,4]}', "positions") == pair
    assert (
        d.extract(
            TEXT,
            '{"response":"two players lost their lead","condition":"On the last turn,"}',
            "copy",
        )
        == pair
    )
    assert d.extract(
        "Lost the lead on turn two.", '{"response":[1,3],"condition":[4,6]}', "positions"
    ) == ("emitted", ("on turn two", "Lost the lead"))
    assert d.extract(TEXT, "{}", "positions") == ("abstained", None)


@pytest.mark.parametrize(
    "bad",
    [
        '{"condition":[1,2]}',
        '{"response":[5,8],"condition":[1,4],"response":[5,9]}',
        '{"condition":[1,4],"response":[4,9]}',
        '{"condition":[1,4],"response":[5,10]}',
        '{"condition":[0,4],"response":[5,9]}',
        '{"condition":[true,4],"response":[5,9]}',
        '{"condition":[1,1],"response":[5,9]}',
        '{"condition":[4,1],"response":[5,9]}',
        '{"condition":"On the","response":"two players"}',
        "[]",
        "{",
    ],
)
def test_invalid_positions_are_not_abstentions(bad):
    assert d.extract(TEXT, bad, "positions") == ("invalid", None)


def test_copy_needs_one_exact_match_in_range():
    for statement, value in [
        ("no way no way", "no way"),
        (TEXT, "last phase"),
        (TEXT, "their"),
        (TEXT, "  "),
        (TEXT, "the last turn two"),
        ("too " + "x" * 140, "too " + "x" * 140),
        (" ".join(map(str, range(16))), " ".join(map(str, range(16)))),
    ]:
        with pytest.raises(ValueError):
            d.span(statement, value, "copy")


def test_mask_shared_only_for_the_same_account_and_exact_pair():
    value = "emitted", ("condition one", "reaction one")
    results = {"one": {"x": value, "y": value}, "two": {"x": value, "y": ("abstained", None)}}
    ids, display = d.panels(results, "deadbeef")
    assert len(ids) == 2
    rows = [json.loads(line) for line in display.splitlines()]
    assert [row["id"] for row in rows] == sorted(ids.values())
    assert all(row.keys() == {"key", "condition", "response", "id"} for row in rows)
    assert d.panels(results, "deadbeef") == (ids, display)
    assert d.panels(results, "abcd")[0] != ids


def test_assessment_rejects_repetitions(tmp_path):
    path = tmp_path / "answers.tsv"
    path.write_text("id\tdecision\treason\n" + "abc\tpass\tThese are related.\n" * 2)
    with pytest.raises(ValueError, match="assessment"):
        d.assessment(path, "id", "decision", {"pass", "hold"})


def test_resume_only_accepts_a_prefix_of_planned_requests(tmp_path):
    path = tmp_path / "requests.jsonl"
    plan = ["a" * 64, "b" * 64]
    assert d.completed(path, plan) == 0
    reply = dict(
        input_sha256=plan[0],
        requested_at="2026-12-15T19:40:00Z",
        model=d.MODEL,
        fingerprint=d.FINGERPRINT,
        ms=1,
        finish="length",
        content="",
        usage=dict(prompt_tokens=500, completion_tokens=190),
    )
    path.write_text(json.dumps(reply) + "\n")
    assert d.completed(path, plan) == 1
    with pytest.raises(ValueError, match="previous"):
        d.completed(path, plan[::-1])


def test_second_read_accepts_only_an_explicit_complete_verdict():
    from scripts.studio.field.shortening import second_read, verdict

    body = second_read(TEXT, ("On the last turn", "two players lost their lead"))
    assert body["thinking"]["type"] == "disabled"
    assert json.loads(body["messages"][1]["content"]).keys() == {
        "statement",
        "condition",
        "response",
    }
    for value, expected in [
        ('{"decision":"keep"}', "keep"),
        ('{"decision":"hold"}', "hold"),
        ('{"decision":"hold","decision":"keep"}', "invalid"),
        ('{"decision":"keep","scope":"unknown"}', "invalid"),
        ('{"decision":true}', "invalid"),
        ("", "invalid"),
        ("[]", "invalid"),
    ]:
        assert verdict(SimpleNamespace(finish="stop", content=value)) == expected
        assert verdict(SimpleNamespace(finish="length", content=value)) == "incomplete"


def test_paired_comparison_counts_both_losses_and_caught_errors():
    from scripts.studio.field.shortening import paired

    checked = dict(a="keep", b="keep", c="hold", d="invalid", e="incomplete")
    mask = dict(a="i2", b="i1", c="i3", d="i4", e="i5")
    decisions = dict(i1="hold", i2="pass", i3="hold", i4="pass", i5="hold")
    refs = dict.fromkeys("abcdef", "yes")
    assert paired(checked, decisions, mask, refs) == {
        "accepted": {"pass": 1, "hold": 1},
        "withheld": {"pass": 1, "hold": 2},
    }
    with pytest.raises(ValueError, match="Missing verdict"):
        paired({"a": "keep"}, decisions, mask, refs)
    with pytest.raises(ValueError, match="unordered scores"):
        paired(checked, dict(reversed(decisions.items())), mask, refs)


@pytest.mark.parametrize(
    ("statement", "bad", "good"),
    [
        ("The output fell to 5%.", "fell to 5", "fell to 5%"),
        ("The pitch costs $25.", "25", "$25"),
        ("A reroll gives +5 coins.", "5 coins", "+5 coins"),
        ("It costs 2.5 points.", "5 points", "2.5 points"),
        ("Wins in 1/3 of runs.", "Wins in 1", "Wins in 1/3"),
        ("Saw 2,500 drops.", "500 drops", "2,500 drops"),
        ("The clock read 04:30.", "read 04", "read 04:30"),
        ("Temperature drops to −5°C.", "to −5", "to −5°C"),
        ("Repeat at 3–6 turns.", "6 turns", "3–6 turns"),
    ],
)
def test_attachment_keeps_adjacent_quantity_symbols(statement, bad, good):
    from scripts.studio.field.quantities import intact

    assert intact(statement, good)
    assert not intact(statement, bad)
    assert not intact(statement, "Nothing here")


def test_release_rejects_the_experimental_trimming_failure():
    from scripts.studio.field.quantities import check

    sentence = "When winter arrived, output dropped to 5%."
    fields = SimpleNamespace(condition="When winter arrived", response="output dropped to 5%")
    note = SimpleNamespace(statement=sentence, experience=fields, key="test")
    assert check([note]) == {"fields": 2, "with_digits": 1}
    # Preserve the registered result even when adding a separate release check.
    fields.response = d.trim(fields.response)
    assert fields.response.endswith("5")
    with pytest.raises(ValueError, match="truncated quantity"):
        check([note])
