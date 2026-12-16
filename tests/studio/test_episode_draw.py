import pytest

from research.data_recovery import episode_draw as draw


def test_separate_titles_no_prior_readings_or_historical_recoveries(monkeypatch):
    monkeypatch.setattr(draw, "SIZES", dict(development=2, confirmation=1))

    def row(app, doc, passage="I tried one route", pool="extension"):
        return dict(
            route="prioritize",
            cohort="candidate",
            app=app,
            document=doc,
            passage=passage,
            pool=pool,
        )

    rows = [
        row(1, "a"),
        row(1, "b"),
        row(2, "c"),
        row(3, "d"),
        row(4, "e"),
        row(5, "f", pool="recover"),
        row(6, "g", "Try either route"),
    ]
    prior = {"mask": ("priority", "person", rows[4])}
    cohorts, counts = draw.choose(rows, prior, dict)
    assert draw.choose(list(reversed(rows)), prior, dict) == (cohorts, counts)
    assert counts == {"games": 3, "rows": {"person": 4}}
    assert len(cohorts["development"]) == 2
    assert len(cohorts["confirmation"]) == 1
    assert {r["app"] for c in cohorts.values() for r, _ in c} == {1, 2, 3}
    with pytest.raises(ValueError, match="Too few"):
        draw.choose(rows[:3], prior, dict)


def test_no_holdout_or_unverified_input():
    with pytest.raises(ValueError, match="Nonpriority"):
        draw.choose([dict(route="retain", cohort="candidate")], {}, dict)
