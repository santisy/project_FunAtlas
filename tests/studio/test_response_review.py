"""A progress milestone or workaround cannot become a verified gameplay response."""

import pytest

from funatlas.studio import snapshot
from research.data_recovery import edition, response_report
from research.data_recovery import response_review as rr


def test_response_report_matches_the_installed_edition():
    _, stages = edition.read(snapshot.manifest().reviews)
    waves = [s.removeprefix("personal-") for s in stages if s.startswith("personal-")]
    assert waves == ["coverage"]
    text = response_report.render([*waves, "depth"])
    assert response_report.REPORT.read_bytes() == text.encode()
    assert "consulted a guide" in text and "friend's help" in text
    assert "exploratory" in text
    assert "15 of these accounts" in text and "other **12**" in text


def test_supplement_is_disjoint_from_the_installed_snapshot():
    installed = snapshot.load().pack.notes
    coverage, _, _ = response_report.personal_stage.public("coverage")
    depth, _, _ = response_report.personal_stage.public("depth")
    assert len(coverage) == 15 and len(depth) == 12
    for entry in coverage:
        note = entry.observation.note
        assert installed[note.key] == note
    assert not {e.observation.note.key for e in depth}.intersection(installed)


def test_an_all_positive_second_pair_cannot_reverse_a_prior_doubt(monkeypatch):
    judgments = {f"{i:016x}": {"id": f"{i:016x}"} for i in range(18)}
    positive = dict(list(judgments.items())[:12])
    masks, panels = rr.deal("coverage", set(judgments), set(positive))
    assert len(masks) == 15
    monkeypatch.setattr(rr, "frame", lambda w: ({}, None, positive, masks, panels))
    monkeypatch.setattr(
        rr.index_report,
        "read_json",
        lambda _: {
            "packets": {k: {"count": len(v), "sha256": "a" * 64} for k, v in panels.items()}
        },
    )
    monkeypatch.setattr(rr, "file_hash", lambda p: "f" * 64)
    hashes = {k + "-" + s: ("a" if s == "a" else "b") * 64 for k in panels for s in ("a", "b")}
    votes = {k: ("response", "response") for k in masks}
    report, allowed = rr.assess("coverage", rr.encode(votes), hashes)
    assert allowed == positive and report["controls"]["both"]["response"] == 3
    key = next(k for k, u in masks.items() if u in positive)
    for name in rr.CLASSES - {"response"}:
        votes[key] = ("response", name)
        summary, accepted = rr.assess("coverage", rr.encode(votes), hashes)
        assert masks[key] not in accepted and len(accepted) == 11
        assert summary["candidates"]["split_response"] == 1
    del votes[key]
    with pytest.raises(ValueError, match="Incomplete"):
        rr.assess("coverage", rr.encode(votes), hashes)


def test_response_packets_are_bounded_and_deterministic():
    ids = set(map(str, range(803)))
    accepted = set(map(str, range(501)))
    codes, groups = rr.deal("depth", ids, accepted)
    assert len(codes) == 626 and set(codes).isdisjoint(ids)
    assert max(map(len, groups.values())) <= 200 and len(groups) == 4
    assert rr.deal("depth", ids, accepted) == (codes, groups)
    assert rr.deal("tail", ids, accepted) != (codes, groups)
    with pytest.raises(ValueError):
        rr.deal("coverage", set(), accepted)


@pytest.mark.parametrize(
    "invalid",
    [
        "id\\tclass\\treason\\n",
        "x\\tother\\tWrong keyword here",
        "x\\tresponse\\t",
        "y\\tresponse\\tStrong sufficient evidence",
        "x\\tcontext\\tPlayer in transit\\nx\\ttechnical\\tTool failed again",
    ],
)
def test_malformed_or_unpaired_grades_fail(invalid):
    row = invalid.replace("\\t", "\t").replace("\\n", "\n")
    with pytest.raises(ValueError):
        rr.grades(("id\tclass\treason\n" + row).encode(), ["x"])


def test_disagreements_are_distinct_from_two_negative_votes():
    votes = {
        "a": ("unclear", "unclear"),
        "b": ("progress", "technical"),
        "c": ("response", "technical"),
        "d": ("response", "response"),
    }
    stats = rr.compare(votes.keys(), votes)
    assert stats["both"]["response"] == 1 and stats["both"]["unclear"] == 1
    assert stats["split"] == 2 and stats["split_response"] == 1
    assert rr.compare([], votes)["interval"] is None
