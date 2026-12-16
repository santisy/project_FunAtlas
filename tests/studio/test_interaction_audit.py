"""Reader decisions remain attached to the exact population, roles and draw."""

import pytest

from research.data_recovery import format_audit
from research.data_recovery import interaction_audit as study
from research.data_recovery import interactions as draft
from research.data_recovery.receipts import canonical
from tests.studio.test_interactions import NOTE, PAIR, TASK

YES = (1, 1, 1, 1, 1)
FIELD = (1, 1, 0, 1, 0)
NO = (0, 1, 1, 0, 0)


def test_reader_packet_hides_checks_and_source_key():
    row = dict(
        key="k",
        outcome="supported",
        checks=dict.fromkeys(draft.CHECKS, "yes"),
        link=draft.parse(NOTE, canonical(PAIR).decode())["link"],
    )
    outcomes, packet = study.prepare("development", [TASK], [row])
    assert set(packet[0]) == {"id", "passage", "note", "cue", "result", "type"}
    assert outcomes == {packet[0]["id"]: "pass"}
    assert packet[0]["cue"] == PAIR["cue"]
    bad = dict(row, checks=dict(row["checks"], actor="no"))
    with pytest.raises(ValueError, match="verdict"):
        study.prepare("development", [TASK], [bad])
    with pytest.raises(ValueError, match="Repeated"):
        study.prepare("development", [TASK, TASK], [row, row])
    with pytest.raises(ValueError, match="Wrong source"):
        study.prepare("development", [TASK], [dict(row, key="other")])


def sample(tmp_path, monkeypatch, part):
    monkeypatch.setattr(study, "AUDITS", tmp_path)
    statuses = {format(i, "016x"): "pass" if i < 205 else "veto" for i in range(355)}
    order = study.select(part, statuses)
    assert order == study.select(part, dict(reversed(list(statuses.items()))))
    assert len(order) == 220 and sum(statuses[u] == "pass" for u in order) == 160
    run, draw, _, _ = study.paths(part)
    run.write_bytes(canonical(dict(notes=800, outcomes=dict(supported=205))) + b"\n")
    draw.write_bytes(canonical(study.proof(part, statuses, "e" * 64)) + b"\n")
    readers = {f"interactions-{part}-{k}": k * 64 for k in ("a", "b")}
    return statuses, order, readers


@pytest.mark.parametrize("part", ["development", "confirmation"])
def test_only_confirmation_can_qualify_and_no_veto_can_increase_the_score(
    tmp_path, monkeypatch, part
):
    statuses, order, readers = sample(tmp_path, monkeypatch, part)

    def assess(votes):
        return study.result(part, format_audit.encode(statuses, votes), readers)

    votes = {k: (YES, YES) for k in order}
    cohort = [k for k in order if statuses[k] == "pass"]
    for k in cohort[:16]:
        votes[k] = (YES, NO)
    for k in cohort[16:24]:
        votes[k] = (YES, FIELD)
    assert assess(votes)["qualified"] == (part == "confirmation")
    votes[cohort[24]] = (YES, FIELD)
    assert not assess(votes)["qualified"]
    assert assess(votes)["groups"]["veto"]["all_three"]["both_yes"] == 60
    votes.pop(order[-1])
    with pytest.raises(ValueError, match="grades"):
        assess(votes)


def test_replacing_held_outcome_invalidates_the_draw(tmp_path, monkeypatch):
    statuses, order, readers = sample(tmp_path, monkeypatch, "confirmation")
    statuses[order[0]] = "veto" if statuses[order[0]] == "pass" else "pass"
    with pytest.raises(ValueError, match="selection"):
        study.result(
            "confirmation", format_audit.encode(statuses, {k: (YES, YES) for k in order}), readers
        )
