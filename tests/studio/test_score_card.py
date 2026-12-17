"""Synthetic fixtures only. No release, real packet, grade, secret or network required."""

import csv
import random
from collections import Counter
from itertools import product

import pytest

from research.maker_workflows.architecture import outcomes
from research.maker_workflows.score_card import verify


def row(**changes):
    fields = dict.fromkeys(verify.COLUMNS, "")
    fields.update(
        item="Q001",
        group="open",
        kind="personal",
        genre="arcade",
        block="B01",
        arm="C",
        refs="1",
        support1="C",
        support2="C",
        error1="0",
        error2="0",
    )
    fields.update(changes)
    return fields


def test_minimum_sources_and_override():
    assert verify.decode(row())["complete"]
    assert not verify.decode(row(kind="contrast"))["complete"]
    assert verify.decode(row(kind="contrast"))["useful"]
    assert not verify.decode(row(support1="P"))["complete"]
    assert not verify.decode(row(error2="1"))["useful"]
    assert not verify.decode(row(refs="0"))["useful"]
    assert verify.decode(row(group="stress", kind="cause", refs="0"))["complete"]
    for arguments in ({"refs": "3"}, {"rank2": "1"}, {"arm": "U"}, {"error2": "?"}):
        with pytest.raises(ValueError):
            verify.decode(row(**arguments))
    with pytest.raises(ValueError):
        verify.decode(row(group="pairs", kind="pair", first4="1", both="0", one="0", cited="0"))


def test_two_sided_sign_and_correction():
    for a, b in product(range(20), repeat=2):
        assert verify.sign_test(a, b) == outcomes.sign(a, b)
    assert verify.sign_test(0, 0) == 1
    assert verify.sign_test(1, 1) == 1
    assert verify.sign_test(0, 8) == 1 / 128
    assert verify.correct(dict(c=0.04, b=0.021, a=0.01)) == {"a": 0.03, "b": 0.042, "c": 0.042}
    rng = random.Random(711)
    blocks = {i: rng.choices([-1, 0, 1], k=12) for i in range(25)}
    assert verify.author_interval({k: sum(b) for k, b in blocks.items()}) == outcomes.bootstrap(
        blocks
    )


def test_rank_direction_uses_agreement():
    for a, b, c, d in product(range(1, 7), repeat=4):
        v = verify.difference("practical", {"ranks": [a, b]}, {"ranks": [c, d]})
        assert v == outcomes.compare_practical([a, b], [c, d])


def synthetic():
    i = 0
    for group in ("open", "practical", "pairs", "stress"):
        for genre in verify.GENRES:
            count = verify.EXPECTED[group] // 6
            for z in range(count):
                i += 1
                block = z // 2 if count != 24 else z // 4
                kind = verify.KINDS[group][z % len(verify.KINDS[group])]
                for a in verify.arms(group):
                    record = row(
                        group=group,
                        item=f"Q{i:03d}",
                        genre=genre,
                        block=f"B{block:02d}",
                        kind=kind,
                        arm=a,
                    )
                    if group == "practical":
                        rank = "1" if a == "D" else "2"
                        record.update(
                            rank1=rank, rank2=rank, legal1="1", legal2="1", test1="1", test2="1"
                        )
                        if a == "U":
                            record.update(refs="0", support1="N", support2="N")
                    if group == "open" and a == "D":
                        record.update(refs="2")
                    if group == "pairs":
                        record.update(first4="0", both="0", one="1", cited="0")
                    yield record


def test_full_size_fixture(tmp_path):
    file = tmp_path / "fixture.csv"
    data = list(synthetic())
    assert Counter(r["group"] for r in data) == {
        "open": 1500,
        "practical": 1800,
        "pairs": 720,
        "stress": 300,
    }

    def write(rows):
        with file.open("w", encoding="utf-8", newline="") as f:
            c = csv.DictWriter(f, fieldnames=verify.COLUMNS)
            c.writeheader()
            c.writerows(rows)

    write(data)
    complete = verify.analyze(verify.load_votes(file))
    assert complete["recommend"]
    assert complete["comparisons"]["practical/UD"]["wins"] == 300
    assert complete["comparisons"]["open/AD"]["wins"] == 150
    assert len(complete["comparisons"]) == 29
    assert len(complete["secondary"]) == 12
    write(data[1:])
    with pytest.raises(ValueError, match="Missing method"):
        verify.load_votes(file)
    write(data + data[:1])
    with pytest.raises(ValueError, match="Conflicting assignment"):
        verify.load_votes(file)
