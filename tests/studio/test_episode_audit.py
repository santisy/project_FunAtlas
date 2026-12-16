import pytest

from research.data_recovery import episode_audit, episode_trial


def test_approval_requires_sufficient_yield_on_unseen_actions():
    rule = episode_audit.decision
    assert not rule("development", 15, 15, 15, 15)
    assert not rule("development", 16, 11, 16, 11)
    assert rule("development", 16, 12, 14, 12)
    assert rule("confirmation", 60, 51, 54, 48)
    for case in [(59, 51, 54, 48), (60, 50, 54, 48), (60, 51, 53, 48), (60, 51, 54, 47)]:
        assert not rule("confirmation", *case)
    with pytest.raises(ValueError):
        rule("development", 12, 9, 7, 9)


def test_all_approvals_and_only_a_sample_of_controls_are_drawn():
    population = {f"r{i}": "approved" if i < 483 else "rejected" for i in range(660)}
    batches = episode_trial.split("confirmation", population)
    assert all(len(batch) <= 240 for batch in batches.values())
    ids = [k for batch in batches.values() for k in batch]
    assert len(set(ids)) == len(ids) == 483 + 120
    assert set(ids) >= {k for k, v in population.items() if v == "approved"}
    assert batches == episode_trial.split("confirmation", dict(reversed(population.items())))
    assert episode_trial.split("development", {"a": "rejected"}) == {}
