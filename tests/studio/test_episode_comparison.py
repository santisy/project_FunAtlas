import pytest

from research.data_recovery import episode_comparison as study


def test_distinct_account_variants_never_share_a_panel():
    rows = {str(i): {"document": f"doc-{i // 2}"} for i in range(402)}
    packets = study.panels("development", rows, ())
    assert len(packets) == 2
    assert set(rows) == {i for panel in packets.values() for i in panel}
    assert all(len({rows[i]["document"] for i in p}) == len(p) for p in packets.values())


def test_ties_prefer_existing_writer_and_missing_votes_fail():
    rows = {str(i): dict(short="supported", roles="supported", baseline="rule") for i in range(18)}
    votes = {k: ((1, 1, 1, 1, 1),) * 2 for k in rows}
    scores, winner = study.summarize("development", rows, votes, ("short", "roles"))
    assert winner == "short" and scores[winner]["full"] == 18
    del votes["3"]
    with pytest.raises(ValueError):
        study.summarize("development", rows, votes, ("short", "roles"))
