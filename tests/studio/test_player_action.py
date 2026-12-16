from collections import Counter

import pytest

from research.data_recovery import player_action as pa


@pytest.mark.parametrize(
    ("sentence", "expected"),
    [
        ("I skipped it when the clock restarted.", "linked-cue"),
        ("我每次都会换一张卡。", "linked-cue"),
        ("This is my favorite.", "person"),
        ("本人没玩过这关。", "person"),
        ("You can move when it rains.", "other"),
        ("A minefield appears later.", "other"),
    ],
)
def test_lexical_cues_are_only_sampling_strata(sentence, expected):
    assert pa.stratum(sentence) == expected


def groups():
    texts = ("I stopped after the button disappeared.", "We quit.", "A light changes.")
    return {
        name: [
            dict(document=f"{name}-{i}-{j}", passage=t)
            for i, t in enumerate(texts)
            for j in range(3)
        ]
        for name in pa.POOLS
    }


def test_draw_is_stable_masked_and_stratified():
    src = groups()
    rows, totals = pa.choose(src, dict, size=2)
    assert list(rows.items()) == list(
        pa.choose({k: list(reversed(g)) for k, g in src.items()}, dict, size=2)[0].items()
    )
    assert all(len(k) == 16 for k in rows)
    assert Counter((k, s) for k, s, _ in rows.values()) == {
        (k, s): 2 for k in pa.POOLS for s in pa.STRATA
    }
    assert totals == {k: {s: 3 for s in pa.STRATA} for k in pa.POOLS}


def test_short_strata_and_duplicates_stop_draw():
    with pytest.raises(ValueError):
        pa.choose(groups(), dict, size=4)
    src = groups()
    src["retained"][1]["document"] = src["priority"][1]["document"]
    with pytest.raises(ValueError):
        pa.choose(src, dict, size=3)
