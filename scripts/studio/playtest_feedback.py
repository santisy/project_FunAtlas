"""Let a maker nominate a measured event without writing or editing that observation."""

import json
from hashlib import sha256
from pathlib import Path

from pydantic import Field

from funatlas.studio.revisions import Project, Receipt, ReplayLink, Submission
from funatlas.studio.sources import Digest, Key, Record

from .host import digest


class Selection(Record):
    evidence: Key
    move: int = Field(strict=True, ge=1, le=160)
    trace: Digest
    include_recovery: bool = Field(default=False, strict=True)


class Nomination(Record):
    receipt: Receipt
    replay: ReplayLink
    report_sha256: Digest
    observation: str


def validate_replay(root: Path, report: dict, files: dict[str, str]) -> str:
    """Bind the browser process's result to the issued grant and its click log."""
    path = root / "report.json"
    raw = path.read_bytes()
    access = json.loads((root / "access.json").read_bytes())
    trace = [json.loads(s) for s in (root / "clicks.jsonl").read_bytes().splitlines()]
    if (
        json.loads(raw) != report
        or report["files"] != files
        or access["files"] != files
        or access["seed"] != report["seed"]
        or not 1 <= len(trace) <= access["limit"]
        or len(trace) != report["clicks"]
        or len(trace) != report["replayed"]
        or digest(trace) != report["traceHash"]
        or trace[-1]["after"] != report["terminal"]
    ):
        raise ValueError("Playtest receipt does not match the checked build and replay")
    for i, (row, move) in enumerate(zip(trace, report["moves"], strict=True)):
        if (
            row["step"] != i + 1
            or (i and trace[i - 1]["after"] != row["before"])
            or len(row["labels"]) != row["legal"]
            or row["label"] not in row["labels"]
            or any(row[k] != v for k, v in move.items())
        ):
            raise ValueError("Discontinuous playtest trace")
    return sha256(raw).hexdigest()


def validate_recovery(root: Path, report: dict, recovery: dict, move: int) -> str:
    """Require a completed search and a clicked win from the same decision, build and trace."""
    raw = (root / "recovery.json").read_bytes()
    if (
        json.loads(raw) != recovery
        or report["outcome"] != "lost"
        or recovery.get("status") != "found"
        or recovery.get("outcome") != "won"
        or recovery["sha256"] != report["files"]["index.html"]
        or recovery["traceHash"] != report["traceHash"]
        or recovery["seed"] != report["seed"]
        or recovery["step"] != move
        or not 1 <= move <= len(report["moves"])
    ):
        raise ValueError("Recovery does not match the observed loss and selected move")
    path = recovery["moves"]
    rows = recovery["rows"]
    if (
        not move <= len(path) <= 160
        or recovery["clicks"] != len(path)
        or [p["action"] for p in path] != recovery["solution"]
        or recovery["endDigest"] != path[-1]["after"]
        or path[move - 1]["action"] == report["moves"][move - 1]["action"]
        or [r["step"] for r in rows] != list(range(report["clicks"], move - 1, -1))
        or sum(r["checked"] for r in rows) != recovery["checked"]
        or not 1 <= recovery["checked"] <= 5000
    ):
        raise ValueError("Inconsistent recovery summary")
    for i, step in enumerate(path):
        if (
            step["step"] != i + 1
            or (i and step["before"] != path[i - 1]["after"])
            or (i < move and step["before"] != report["moves"][i]["before"])
            or (i < move - 1 and step["action"] != report["moves"][i]["action"])
        ):
            raise ValueError("Recovery prefix or replay is discontinuous")
    for row in rows:
        source = report["moves"][row["step"] - 1]
        choices = set(row["alternatives"])
        if (
            row["played"] != source["action"]
            or row["played"] in choices
            or len(choices) != len(row["alternatives"])
            or len(choices) + 1 != source["legal"]
            or not 0 <= row["losses"] <= row["checked"]
            or (row["step"] > move and row["losses"] < len(choices))
            or (row["step"] == move and path[move - 1]["action"] not in choices)
        ):
            raise ValueError("Invalid recovery alternatives")
    return sha256(raw).hexdigest()


def losing_endings(recovery: dict) -> int | None:
    """Partition suffixes by first divergence. Include the played loss exactly once."""
    if recovery.get("status") != "found" or not recovery.get("rows"):
        return None
    # Only rows *after* the winning branch were exhausted by the reverse search.
    return 1 + sum(r["losses"] for r in recovery["rows"] if r["step"] > recovery["step"])


def measured(report: dict, move: int, runtime: str, recovery: dict | None = None) -> str:
    """Record browser state and tested alternatives. Never copy a model's critique or goal."""
    if type(move) is not int or not 1 <= move <= len(report["moves"]):
        raise ValueError("Choose a recorded one-based move")
    step = report["moves"][move - 1]
    label = " ".join(step["label"].split())[:82]
    result = step["result"]
    sentence = (
        f"Replay {runtime[:12]}, seed {report['seed']}, move {move}. "
        f"{step['legal']} legal controls. Clicking “{label}” led to phase {result['phase']}, "
        f"stage {result['stage']}, turn {result['turn']}."
    )
    decision = report.get("decision")
    if recovery is not None:
        other = " ".join(recovery["moves"][move - 1]["label"].split())[:82]
        endings = losing_endings(recovery)
        if endings is None:
            raise ValueError("Incomplete recovery search")
        remaining = recovery["clicks"] - move
        continuation = (
            f"One win took {remaining} more click{'s' if remaining != 1 else ''}. "
            "Other paths may differ."
            if remaining
            else "This alternative won immediately in the replay."
        )
        sentence += (
            f" Every ending after this click lost in replay ({endings} total). "
            f"The latest winning branch began at move {move} with “{other.rstrip('.')}”. {continuation}"
        )
    elif decision and decision["step"] == move:
        choices = {c["action"]: c for c in decision["choices"]}
        if (
            len(choices) != step["legal"]
            or len(choices) != len(decision["choices"])
            or decision["before"] != step["before"]
            or decision["played"] != step["action"]
            or step["action"] not in choices
            or any(not 0 <= c["winning"] <= c["endings"] for c in choices.values())
        ):
            raise ValueError("Playtest comparison does not match the selected action")
        counts = ", ".join(f"{k} {c['winning']}/{c['endings']}" for k, c in choices.items())
        details = f" Winning continuations by action, including the chosen {step['action']}, were {counts}. These are path counts."
        if len(sentence + details) > 500:
            c = choices[step["action"]]
            details = f" The chosen action had {c['winning']}/{c['endings']} winning continuations. These are path counts."
        sentence += details
    elif (branch := report.get("branch")) and branch["step"] == move:
        # Older sealed runs captured the screen but did not store either branch's phase.
        alternative_phase = branch["alternative"].get("phase")
        if (
            branch["before"] != step["before"]
            or branch["observed"]["action"] != step["action"]
            or branch["observed"].get("phase", result["phase"]) != result["phase"]
            or branch["observed"]["label"] != step["label"]
            or branch["observed"]["after"] != step["after"]
            or branch["alternative"]["action"] == step["action"]
            or branch["alternative"]["after"] == step["before"]
            or alternative_phase not in {None, "play", "reward", "won", "lost"}
        ):
            raise ValueError("Playtest branch does not match the selected move")
        other = " ".join(branch["alternative"]["label"].split())[:80]
        sentence += f" A second click, “{other}”, was also tried from that same state"
        sentence += f" and led to phase {alternative_phase}." if alternative_phase else "."
    return sentence


def nominate(
    project: Project,
    root: Path,
    report: dict,
    files: dict[str, str],
    evidence: str,
    move: int,
    trace: str,
    recovery: dict | None = None,
) -> Nomination:
    if report["traceHash"] != trace:
        raise ValueError("Select the trace hash from the current playtest report")
    checksum = validate_replay(root, report, files)
    verified = validate_recovery(root, report, recovery, move) if recovery is not None else None
    link = ReplayLink(runtime=digest(files), trace=trace, move=move, recovery=verified)
    item = Submission(
        evidence=evidence,
        category="playtest",
        observation=measured(report, move, link.runtime, recovery),
        build="build-" + link.runtime[:32],
        report_sha256=checksum,
    )
    return Nomination(
        receipt=project.submit(item, replay=link),
        replay=link,
        report_sha256=checksum,
        observation=item.observation,
    )
