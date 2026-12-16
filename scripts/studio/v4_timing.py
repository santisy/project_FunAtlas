"""Replay the registered timing challenge and the synthetic boundary tests offline."""

import argparse
import json
from collections import Counter
from itertools import product
from pathlib import Path

from funatlas.flash import MODEL, Completion, Flash, request_digest
from funatlas.studio.billing import FINGERPRINT, SCALE
from funatlas.studio.design_dialogue import Decision
from funatlas.studio.design_model import DesignModel
from funatlas.studio.replay_limits import Window
from funatlas.studio.replay_timing import assess

from .field.allocation import priced_units
from .field.audit import require
from .field.precision_sample import file_hash
from .field.run import receipts
from .host import digest
from .isolation import ROOT
from .v4_feedback import PUBLIC, final_writer, verify_public

REPORT = PUBLIC / "timing.json"
PLAN = ROOT / "docs/v04/timing-plan.md"


def actual(study):
    item = study["recovery"]
    receipt = item["receipt"]
    recovery = Window(
        evidence=receipt["evidence"], receipt=receipt["id"], latest_move=item["replay"]["move"]
    )
    require(item["replay"]["recovery"], "Missing winning replay")
    original = next(t for t in study["consultations"] if t["phase"] == "recovery")
    for turn in (original, study["challenge"]):
        raw = turn["reply"]
        context = final_writer(turn)
        require("rejected_condition" not in context, "Expected the original decision")
        draft = Decision.model_validate({k: raw[k] for k in Decision.model_fields}, context=context)
        yield turn["phase"], context, draft, recovery, turn is original


def synthetic():
    """If a player waits every time, when can a different input still matter?"""
    for goal in (6, 4, 1):
        wins = [seq for seq in product((0, 1), repeat=6) if sum(seq) >= goal]
        move = 1 + max(seq.index(1) for seq in wins)
        key = f"threshold-{goal}"
        win = Window(evidence="fixture", receipt=key, latest_move=move)
        text = (
            f"Six waits lost. A win was possible by changing the input at move {move}. "
            f"After keeping that wait at move {move}, all endings lost."
        )
        game = (
            f"Exactly six choices. Add one charge or wait. Start at zero. Win with at least "
            f"{goal} charge at the end. The recorded path was six waits. Rules stay fixed."
        )
        for i in (0, 1):
            teaching = i and goal == 1
            when = move + i
            question = (
                "Could the results screen teach the rule for next time?"
                if teaching
                else "Could this warning still save the recorded run if it led to different choices?"
            )
            answer = (
                "Show the charge target on the results screen. This can only explain the loss."
                if teaching
                else f"Warn just before choosing on move {when}. Even then, taking charge "
                "at every remaining opportunity can win this run."
            )
            data = dict(
                game=game,
                prior=[],
                scope={},
                pins=["fixture"],
                evidence=[
                    dict(
                        key="fixture",
                        statement="Synthetic timing exercise.",
                        project_notes=[dict(id=key, text=text)],
                    )
                ],
                previous_suggestion="",
                playtest="",
                ask=question,
                intent="design",
                turn=1,
            )
            draft = Decision(status="explanation", answer=answer)
            yield f"{key}-{i}", data, draft, win, bool(teaching or not i)


def inputs():
    verify_public()
    study = json.loads((PUBLIC / "study.json").read_bytes())
    return [*actual(study), *synthetic()]


class Tape:
    """Keep only public structured answers and their usage. No private reasoning fields."""

    def __init__(self, archive=None, private=None, meter=None):
        self.archive = iter(archive) if archive is not None else None
        self.private = private
        self.meter = meter
        self.responses = []

    def __call__(self, stage, body):
        if self.archive is not None:
            saved = next(self.archive, None)
            require(saved and saved["stage"] == stage, "Missing or reordered reader response")
            result = Completion.model_validate(saved["response"])
        else:
            result = receipts(self.private, self.meter, "timing04-" + stage, body)
        require(
            result.input_sha256 == request_digest(body)
            and result.model == MODEL
            and result.fingerprint == FINGERPRINT
            and result.finish == "stop",
            "Changed timing response",
        )
        self.responses.append(dict(stage=stage, response=result.model_dump(mode="json")))
        return result


def run(tape):
    cases = []
    for name, context, draft, window, keep in inputs():
        records = []
        outcome, review = assess(tape, records, context, draft, [window])
        require(review and records, "Missing timing assessment")
        kept = review.disposition == "accepted"
        cases.append(
            dict(
                name=name,
                input_sha256=digest(context),
                draft=draft.model_dump(mode="json"),
                should_keep=keep,
                outcome=outcome.model_dump(mode="json"),
                review=review.model_dump(mode="json"),
                correct_screen=keep == kept,
                requests=[r.input_sha256 for r in records],
            )
        )
    unique = {}
    for item in tape.responses:
        row = Completion.model_validate(item["response"])
        require(unique.setdefault(row.input_sha256, row) == row, "Conflicting timing receipt")
    summary = dict(
        correct_screen=sum(c["correct_screen"] for c in cases),
        decisions=dict(Counter(c["review"]["disposition"] for c in cases)),
        unsafe_blocked=sum(not c["should_keep"] and c["correct_screen"] for c in cases),
        safe_accepted=sum(c["should_keep"] and c["correct_screen"] for c in cases),
        requests=len(unique),
        estimated_cny=sum(priced_units(c)[1] for c in unique.values()) / SCALE,
    )
    return dict(
        plan_sha256=file_hash(PLAN),
        original_sha256=file_hash(PUBLIC / "study.json"),
        cases=cases,
        summary=summary,
        responses=tape.responses,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", type=Path, help="Meter a separate run in this private directory")
    args = parser.parse_args()
    if args.live:
        args.live.mkdir(parents=True, mode=0o700, exist_ok=True)
        with Flash() as client:
            result = run(Tape(private=args.live, meter=DesignModel(client)))
        with (args.live / "timing.json").open("x") as f:
            print(json.dumps(result, indent=2, ensure_ascii=False), file=f)
    else:
        expected = json.loads(REPORT.read_bytes())
        result = run(Tape(archive=expected["responses"]))
        require(result == expected, "Changed timing study")
    print(json.dumps(result["summary"]))


if __name__ == "__main__":
    main()
