"""Match explicit wording without claiming anything about its meaning."""

import asyncio
import itertools
import random
from dataclasses import replace

import pytest
from mcp import Client

from funatlas.studio import player_filters as pf
from funatlas.studio.investigation_mcp import server
from funatlas.studio.revision_types import ReviewState
from tests.studio import test_evidence_brief as source

setup = source.setup
dataset = source.dataset


def test_same_statement_and_word_order():
    index = pf.Concordance(
        [
            "Undo? I had spotted an enemy's move.",
            "Only upgraded my enemy.",
            "Enemy moves. I can take back my turn.",
            "I hoped to take the back door after they moved.",
            "Took my enemy BACK. Not a take-back.",
            "After an enemy movement, I can take some back.",
            "Enemies undo my move.",
            "I took it back after an enemy move.",
        ]
    )
    spec = pf.Scan(conditions=[["enemy mov*"], ["undo", "take back"]])
    t = index.examine(spec, range(8))
    assert t.per_group == [{2, 5, 7}, {0, 2, 4, 6}]
    assert t.included == [2]
    assert index.examine(spec, [0, 1, 3]).included == []
    assert index.examine(spec.model_copy(update={"minimum": 1}), range(8)).included == [
        0,
        2,
        4,
        5,
        6,
        7,
    ]
    assert index.examine(pf.Scan(conditions=[["ｅｎｅｍｙ move"]]), range(8)).included == [7]
    assert index.examine(pf.Scan(conditions=[["enemy MOVE*"]]), []).included == []
    with pytest.raises(ValueError):
        index.examine(spec, [-1])


@pytest.mark.parametrize(
    "bad",
    [
        [],
        [[]],
        [["*"]],
        [["hi*"]],
        [["six whole words in one phrase"]],
        [["*hello"]],
        [["two* words"]],
        [["moved *"]],
        [["..."]],
        [["exit", "Exit"]],
        [["EXIT"], ["exit!"]],
        [["left"]] * 7,
        [["abc*def*", "exit"]],
        [["ab\nc"]],
        [["word\u0000"]],
    ],
)
def test_refuse_ambiguous_filter(bad):
    with pytest.raises(ValueError):
        pf.Scan(conditions=bad)


def test_exact_equality_to_direct_scan():
    rng = random.Random(41271)
    vocab = ["run", "running", "moves", "move", "moved", "down", "under", "over", "go", "turn"]
    texts = [" ".join(rng.choices(vocab, k=rng.randint(1, 18))) for _ in range(100)]
    index = pf.Concordance(texts)
    pool = [*vocab, "run*", "mov*", "nope", "go run*", "run turn", "over over mov*", "turn go"]
    for _ in range(300):
        count = rng.randint(1, 5)
        groups = [list(pair) for pair in itertools.batched(rng.sample(pool, k=2 * count), 2)]
        minimum = rng.randint(1, count)
        spec = pf.Scan(conditions=groups, minimum=minimum)
        ids = sorted(rng.sample(range(100), rng.randint(1, 100)))

        def match(s, phrase):
            q = " " + (phrase[:-1] if phrase.endswith("*") else phrase + " ")
            return q in " " + s + " "

        expected = [
            i for i in ids if sum(any(match(texts[i], p) for p in g) for g in groups) >= minimum
        ]
        assert index.examine(spec, ids).included == expected


def test_scope_pages_and_changed_exclusions(setup):
    finder, _ = setup
    params = dict(conditions=[["bought upgrade"], ["offline"]], genre="idle", channel="review")
    service = pf.PlayerFilter(finder)
    chosen = set()
    count = sum(g == "idle" and c == "review" for a, g, c in finder.entries)
    spec = pf.Scan(**params)
    while True:
        output = service.scan(spec)
        keys = [r.key for r in output.reports]
        assert (
            output.matches_per_group == [count, count]
            and output.together == output.matching == count
        )
        assert output.inspect_evidence.keys == keys
        assert len(keys) <= 8 and set(keys).isdisjoint(chosen)
        chosen.update(keys)
        if output.next_page is None:
            break
        spec = pf.Scan(**params, after=output.next_page)
    assert len(chosen) == count and count > 8
    with pytest.raises(ValueError, match="changed"):
        service.scan(spec.model_copy(update={"order_by": "Do upgrades matter?"}))
    blocked = min(chosen)
    review = replace(finder.lib, reviews=lambda: ReviewState(excluded=[blocked]))
    masked = pf.PlayerFilter(pf.Finder(review, finder.matrix))
    with pytest.raises(ValueError, match="changed"):
        masked.scan(spec)
    result = masked.scan(pf.Scan(**params, order_by="What happens after returning?"))
    assert result.eligible == result.matching == result.together == count - 1
    assert blocked not in result.inspect_evidence.keys
    with pytest.raises(ValueError):
        service.scan(pf.Scan(**params, app=9876543))
    with pytest.raises(ValueError):
        service.scan(pf.Scan(**params, minimum=3))


def test_revalidate_after_scan(setup):
    finder, _ = setup
    calls = iter([ReviewState(), ReviewState(revision="changed")])
    session = replace(finder.lib, reviews=lambda: next(calls))
    search = pf.PlayerFilter(pf.Finder(session, finder.matrix))
    with pytest.raises(ValueError, match="review changed"):
        search.scan(pf.Scan(conditions=[["offline"]]))


def test_mcp_inventory(setup):
    finder, path = setup

    async def probe():
        async with Client(server(finder.lib, path)) as client:
            message = {"request": {"conditions": [["one player"], ["savings"]], "genre": "idle"}}
            result = await client.call_tool("scan_player_reports", message)
            assert not result.is_error
            data = pf.Inventory.model_validate(result.structured_content)
            assert data.eligible > 0 and data.matching > 0
            assert all(r.groups == [1, 2] for r in data.reports)
            for payload in [dict(message, extra=1), {"request": {"conditions": [["*"]]}}]:
                assert (await client.call_tool("scan_player_reports", payload)).is_error

    asyncio.run(probe())
