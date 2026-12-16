"""No browser exports or ad-hoc study folders in the public source pack."""

import json

import pytest

from scripts.studio import package
from scripts.studio.host import digest


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value) + "\n")


@pytest.fixture
def staging(tmp_path, monkeypatch):
    """Use opposite assignments and keep a failed response in each transcript."""
    monkeypatch.setattr(package, "ROOT", tmp_path)
    trials = tmp_path / "eval/v04/trials"
    for variant, connected in (("creation", 2), ("revision", 1)):
        arms = []
        for slot in (1, 2):
            folder = trials / variant / f"slot-{slot}"
            arms.append({"tools": {"funatlas": ["consult_design"]} if connected == slot else {}})
            events = [{"kind": "userMessage"}, {"kind": "mcpToolCall", "server": "codex"}]
            if slot == connected:
                for number in (1, 2):
                    reply = {"isError": number == 1}
                    write(folder / f"responses/{number:03d}.json", reply)
                    events.append(
                        {
                            "kind": "mcpToolCall",
                            "server": "funatlas",
                            "reply_sha256": digest(reply),
                        }
                    )
            log = folder / "final/events.jsonl"
            log.parent.mkdir(parents=True)
            log.write_text("".join(json.dumps(event) + "\n" for event in events))
        write(trials / variant / "protocol.json", {"arms": arms})
    return tmp_path


def test_trial_paths_follow_assignment_and_recorded_replies(staging):
    trials = staging / "eval/v04/trials"
    extras = [
        "creation/slot-1/responses/001.json",
        "creation/slot-2/responses/003.json",
        "creation/slot-2/debug/events.jsonl",
        "creation/slot-3/final/summary.md",
        "creation/slot-1/draft/player/report.json",
        "revision/slot-private/draft/chart.json",
        "revision/slot-2/final/player/private.json",
        "revision/slot-1/draft/player/votes.json",
        "assets/unreviewed.png",
    ]
    for name in extras:
        write(trials / name, {})
    chosen = {
        p.relative_to(trials).as_posix() for p in package.selected() if p.is_relative_to(trials)
    }
    assert chosen.isdisjoint(extras)
    for variant, connected in (("creation", 2), ("revision", 1)):
        folder = f"{variant}/slot-{connected}"
        assert f"{folder}/draft/player/report.json" in chosen
        assert f"{folder}/responses/001.json" in chosen
        assert f"{folder}/responses/002.json" in chosen
        for slot in (1, 2):
            assert f"{variant}/slot-{slot}/final/player/report.json" in chosen
            for phase in ("draft", "final"):
                assert f"{variant}/slot-{slot}/{phase}/route.js" in chosen


def test_trial_reply_must_match_transcript(staging):
    reply = staging / "eval/v04/trials/creation/slot-2/responses/001.json"
    write(reply, {"isError": False})
    with pytest.raises(ValueError, match="differs from the event log"):
        list(package.selected())


def test_document_and_evaluation_paths_are_explicit(staging):
    public = {
        "docs/v04/latency.json",
        "docs/v04/trials/chromium.json",
        "docs/v04/trials/results.md",
        "docs/v04/studio/webkit-studio.json",
        "docs/v04/studio/chromium-report.json",
        "eval/v04/reference/diagnostic.jsonl",
        "eval/v04/dialogue/consult/panels.json",
        "eval/v04/validation-writer/review-b.json",
        "research/maker_questions/turns.jsonl",
        "research/maker_questions/followup/trace.json",
        "research/maker_questions/prospect.json",
    }
    stray = {
        "docs/v04/Sky-Post-creation.json",
        "docs/v04/notes.md",
        "docs/v04/trials/Sky-Post-revision.json",
        "docs/v04/studio/private.json",
        "eval/v04/reference/full-dump.jsonl",
        "eval/v04/dialogue/intermediate.tsv",
        "eval/v04/dialogue/consult/raw.json",
        "eval/v04/first-turn/debug.json",
        "eval/v04/deliberate/session.json",
        "eval/v04/validation-writer/participant.json",
        "research/maker_questions/private.tsv",
        "research/maker_questions/panels.json",
        "research/maker_questions/followup/panels.jsonl",
        "research/maker_questions/puzzle.sqlite",
    }
    for name in public | stray:
        write(staging / name, {})
    chosen = {
        p.relative_to(staging).as_posix() for p in package.selected() if p.is_relative_to(staging)
    }
    assert public <= chosen
    assert chosen.isdisjoint(stray)
    assert "docs/v04/serving.md" not in chosen


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("docs/v04/trials/summary.json", {"pair": "p", "choice": "Test A", "notes": ""}),
        ("docs/v04/latency.json", [{"pair": "p", "choice": "A", "notes": "queued"}]),
        ("eval/v04/reference/runs.jsonl", {"result": {"pair": "p", "choice": "tie", "note": "x"}}),
        ("research/maker_questions/turns.jsonl", {"pair": "p", "choice": "A", "notes": ""}),
    ],
)
def test_private_records_are_refused_even_under_a_known_name(staging, monkeypatch, name, content):
    path = staging / name
    monkeypatch.setattr(package, "selected", lambda: [path])
    write(path, {"pair": "p", "choices": 2})
    assert package.sources()[name] == path.read_bytes()
    write(path, content)
    with pytest.raises(ValueError, match="Private ballot"):
        package.sources()


def test_source_paths_cannot_traverse_a_link_to_a_private_folder(staging, monkeypatch):
    private = staging / "private"
    write(private / "summary.json", {"comment": "private"})
    path = staging / "docs/v04/trials/summary.json"
    path.parent.parent.mkdir(parents=True)
    path.parent.symlink_to(private, target_is_directory=True)
    monkeypatch.setattr(package, "selected", lambda: [path])
    with pytest.raises(ValueError, match="Indirect source"):
        package.sources()
