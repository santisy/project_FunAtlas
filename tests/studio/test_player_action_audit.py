import pytest

from research.data_recovery import player_action_audit as audit

HEADER = b"id\taction\tlinked\tfeeling\treason\n"


def test_action_does_not_require_feeling_and_reason_stays_private():
    raw = HEADER + b"a\t1\t1\t0\tprivate reason here\nb\t0\t0\t1\tanother private reason\n"
    assert audit.grade(raw, ["a", "b"]) == {"a": (1, 1, 0), "b": (0, 0, 1)}


@pytest.mark.parametrize(
    "line",
    [
        b"a\t0\t1\t0\tno author action\n",
        b"a\t1\t1\t2\tnonbinary value here\n",
        b"a\t1\t0\t0\t\n",
        b"b\t0\t0\t1\tunexpected passage here\n",
        b"a\t1\t0\t1\tfirst reason here\na\t1\t1\t1\tsecond reason here\n",
    ],
)
def test_malformed_action_labels_are_rejected(line):
    with pytest.raises(ValueError):
        audit.grade(HEADER + line, ["a"])


def test_joint_link_requires_both_readers_and_tracks_original_mode():
    def item(agreement, draft):
        return dict(
            a_action="1",
            a_linked="1",
            a_feeling="0",
            b_action="1",
            b_linked=agreement,
            b_feeling="1",
            draft=draft,
            decision="supported",
        )

    outcome = audit.statistics([item("1", "rule"), item("0", "played")])
    assert outcome["linked"]["primary_only"] == 1
    assert outcome["feeling"]["both_yes"] == 0
    assert outcome["action"]["both_yes"] == 2
    assert outcome["linked_draft"] == {"rule": 1}
    assert outcome["linked_decision"] == {"supported": 1}
