"""Retrospectively replay a real follow-up. Results never enter the original build timeline."""

import argparse
from pathlib import Path

from funatlas.config import Settings
from funatlas.flash import Flash
from funatlas.studio.design_model import DesignModel
from funatlas.studio.design_search import contextual_sources, patch_request
from funatlas.studio.engine import Advice, Request, advise
from funatlas.studio.service import open_library

from .arena_run import save
from .host import verify
from .revision import exchanges, lines


def recheck(slot: Path, out: Path, live: bool):
    events = slot / "final/events.jsonl"
    rows = exchanges(slot, lines(events if events.exists() else slot / "events.jsonl"))
    calls = [r for r in rows if r["success"] and r["tool"] == "consult_design"]
    first, second = calls[:2]
    initial = Advice.model_validate(first["reply"]["structuredContent"])
    baseline = Advice.model_validate(second["reply"]["structuredContent"])
    previous = initial.prior(first["arguments"]["question"])
    args = dict(second["arguments"])
    verify(not args.pop("new_project", False), "Requires the same conversation")
    request = Request.model_validate(args)
    changes = patch_request(request.question)
    verify(bool(changes), "No explicit source request")
    with open_library(Settings(), current=True) as lib:
        verify(lib.edition == baseline.edition, "Mismatched edition")
        record = dict(
            edition=lib.edition,
            call=second["reply_sha256"],
            question=request.question,
            focus=changes,
            locked_expansions=baseline.searches[1:],
            original=baseline.retrieved,
        )
        for name, flag in [("historical", False), ("revised", True)]:
            _, items = contextual_sources(
                lib,
                request.question,
                previous.memory,
                baseline.searches[1:],
                request.pins,
                separate_patches=flag,
            )
            record[name] = [i.key for i in items]
        verify(
            record["historical"][: len(baseline.retrieved)] == baseline.retrieved,
            "Baseline replay mismatch",
        )
        print(record["historical"], record["revised"], flush=True)
        if live:
            with Flash() as api:
                followup = advise(lib, DesignModel(api), request, [previous])
            record["new_answer"] = followup.model_dump(mode="json")
            print(followup.answer, [(s.key, s.kind) for s in followup.sources])
        save(out, record)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--slot", required=True, type=Path)
    cli.add_argument("--out", required=True, type=Path)
    cli.add_argument("--live", action="store_true")
    opts = cli.parse_args()
    recheck(opts.slot, opts.out, opts.live)
