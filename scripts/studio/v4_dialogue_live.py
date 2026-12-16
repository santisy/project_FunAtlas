"""Replay public synthesis probes against a real stdio MCP server, or verify saved turns offline."""

import argparse
import asyncio
import json
import os
import sys
from collections import Counter
from pathlib import Path

from mcp import Client, StdioServerParameters

from funatlas.config import Settings
from funatlas.flash import Flash, payload, request_digest
from funatlas.studio import design_dialogue as dialog
from funatlas.studio.billing import SCALE
from funatlas.studio.design_evidence import (
    channels_for,
    provenance,
    validate_pins,
)
from funatlas.studio.design_model import DesignModel
from funatlas.studio.discovery import Inspection, describe
from funatlas.studio.draws import odds
from funatlas.studio.engine import (
    RETRY,
    RETRY_RECORD,
    Advice,
    Request,
    encode,
    generate,
    pair_budget,
    transfer_question,
)
from funatlas.studio.fieldwork import expanded_pack
from funatlas.studio.perspectives import ViewPage, ViewQuery, compare_views

from .diner_audit import answer, receipts
from .host import digest, verify
from .v4_dialogue_blind import check_mask, mask
from .v4_dialogue_cases import CONTRASTS, cases, probes

PROJECT_TOOLS = {"submit_feedback", "feedback_status"}


def validate_receipts(rows, stage, data, *, factual=False, alternate=False):
    receipts(rows)
    verify(1 <= len(rows) <= 2, "Unexpected number of attempts")
    if alternate:
        from funatlas.studio.source_answer import DISCOVER

        verify(stage == "understand", "Alternate prompt outside planning")
        initial, repair, limit = DISCOVER, dialog.PLAN_REPAIR, 650
    elif stage == "understand":
        initial, repair, limit = dialog.PLAN, dialog.PLAN_REPAIR, 650
    elif stage == "refine":
        from funatlas.studio.source_review import LOOK_AGAIN

        initial, repair, limit = LOOK_AGAIN, "", 180
    elif stage == "feasibility":
        initial, repair, limit = dialog.CHECK, dialog.CHECK_REPAIR, 160
    elif factual:
        from funatlas.studio.source_answer import SOURCE, SOURCE_REPAIR

        verify(stage == "answer" and data["intent"] == "source", "Wrong source stage")
        initial, repair, limit = SOURCE, RETRY_RECORD + SOURCE_REPAIR, 1700
    else:
        verify(stage == "answer", "Unknown stage")
        initial, repair, limit = (
            dialog.writer_prompt(data),
            RETRY_RECORD + dialog.WRITE_REPAIR,
            1700,
        )
    for index, row in enumerate(rows):
        prompt = initial + (RETRY + repair if index else "")
        body = payload(prompt, encode(data), output="json_object", limit=limit)
        verify(row["stage"] == stage, "Unexpected model stage")
        verify(row["input_sha256"] == request_digest(body), "Consultation input mismatch")
        verify(
            not row.get("discarded") or (stage == "feasibility" and index == len(rows) - 1),
            "Discarded draft outside final feasibility receipt",
        )


def validate_writing(records, initial_data, final_decision):
    """Rebuild every writer and review input. Planner validation is separate."""
    verify("rejected_condition" not in initial_data, "Use the original writer context")
    remaining = list(records)

    def take(stage):
        group = []
        while remaining and remaining[0]["stage"] == stage:
            group.append(remaining.pop(0))
        return group

    verify(not any(r.get("discarded") for r in take("understand")), "Invalid planner receipt")
    data = initial_data
    for attempt in range(2):
        validate_receipts(take("answer"), "answer", data)
        checks = take("feasibility")
        if not checks:
            verify(
                not remaining
                and not dialog.needs_check(data, final_decision)
                and final_decision != dialog.abstention(),
                "Missing or unexpected feasibility check",
            )
            return False
        item = checks[-1].get("discarded")
        rejected = dialog.Discarded.model_validate(item) if item else None
        draft = rejected.draft if rejected else dialog.proposal_view(data, final_decision)
        verify(dialog.needs_check(data, draft), "Unexpected check")
        validate_receipts(checks, "feasibility", dialog.check_input(data, draft))
        if not rejected:
            verify(not remaining and final_decision != dialog.abstention(), "Invalid approval")
            return False
        if rejected.problem == dialog.UNCHECKED:
            verify(len(checks) == 2, "Missing reviewer retry")
        if attempt or rejected.problem == dialog.UNCHECKED:
            verify(
                not remaining and final_decision == dialog.abstention(), "Rejected advice escaped"
            )
            return True
        data = {**initial_data, "rejected_condition": rejected.problem}
    raise AssertionError("Unreachable")


def verify_turn(pack, request, history, body, *, source_policy=False):
    """Reconstruct prompt digests and provenance with the packaged records, no model or DB."""
    validate_pins(pack, request.pins, request.app, request.channel, request.genre)
    cited = answer(body, pack)
    result = Advice.model_validate(body)
    g = result.grounding
    verify(
        g and result.citation_mode == "record" and result.transfer_questions,
        "Wrong edition protocol",
    )
    verify(result.turn == len(history) + 1 and (result.turn == 1 or result.revision), "Turn drift")
    data, original = dialog.planner_input(request, history, pack)
    verify(all(line in original for line in result.context), "Invented designer memory")
    earlier = dialog.previous_keys(request, history, pack)
    verify(
        set(g.scope.revisited) <= set(earlier) and not set(g.scope.revisited) & set(request.pins),
        "Reopened a source not present in the previous answer",
    )
    supplied = describe(pack, result.edition, result.retrieved).records
    verify(len(supplied) == len(set(result.retrieved)) <= 10, "Bad evidence window")
    verify(set(g.scope.excluded_pins) <= set(request.pins), "Unexpected excluded key")
    verify(g.scope.apps or not g.scope.unresolved or not supplied, "Widened unresolved title")
    verify(not g.scope.conflict or not supplied, "Retrieved across an incompatible filter")
    verify(g.project is None, "Private project reviews in a controlled run")
    verify(
        g.status != "rules_only" or (g.intent == "rules" and not result.searches),
        "Unexpected rules-only search",
    )
    if request.app:
        verify(g.scope.apps == [request.app], "Explicit game constraint lost")
    if request.genre:
        verify(g.scope.genres == [request.genre], "Explicit genre constraint lost")
    if request.channel:
        verify(
            g.scope.channels == channels_for([request.channel]),
            "Explicit source constraint lost",
        )
    for row in supplied:
        verify(not g.scope.apps or row.app in g.scope.apps, "Wrong evidence game")
        verify(
            not g.scope.genres or pack.genres.get(row.app) in g.scope.genres, "Wrong evidence genre"
        )
        verify(not g.scope.channels or row.source in g.scope.channels, "Wrong evidence channel")
    keys = [r.key for r in result.references]
    verify(set(keys) == cited and len(cited) == len(keys), "Duplicate transfer")
    verify(all(transfer_question(r.connection) for r in result.references), "Unbound transfer")
    verify(g == provenance(pack, g.scope, supplied, keys, g.intent), "Altered source link")
    if result.calculation:
        verify(result.calculation == odds(result.calculation.spec), "Changed hand count")
        verify(result.payment == pair_budget(result.calculation), "Changed payment trace")
    else:
        verify(result.payment is None, "Unexpected payment without a draw model")
    content = dialog.writer_input(
        request, history, g.intent, result.context, g.scope, result.calculation
    )
    if (
        source_policy == "serving"
        and history
        and (content["game"] or any(getattr(line, "brief", "") for line in history))
    ):
        from funatlas.studio.continuity import restore

        restore(content, request, history)
    verify(dialog.offer(pack, supplied, content) == supplied, "Evidence exceeded input budget")
    decision = result.model_dump(include=set(dialog.Decision.model_fields))
    draft = dialog.Decision.model_validate(decision, context=content)
    if result.status == "proposal":
        verify(result.mechanism and result.experiment, "Missing design comparison")
    if result.status == "clarify":
        verify(result.question, "Missing clarification")
    records = body["receipts"]
    split = sum(r["stage"] == "understand" for r in records)
    if (
        source_policy in {"same_game", "serving"}
        and g.intent == "source"
        and not supplied
        and result.status == "insufficient"
    ):
        from funatlas.studio.consultation import empty_source
        from funatlas.studio.gaps import missing

        expected = missing(pack, content) if source_policy == "serving" else empty_source(content)
        verify(draft == expected, "Unsupported statement about an empty window")
    if split > 2 and source_policy:
        validate_receipts(records[:2], "understand", data)
        validate_receipts(records[2:split], "understand", data, alternate=True)
    else:
        validate_receipts(records[:split], "understand", data)
    if result.source_review:
        from .reference_proof import verify_review

        verify(source_policy and g.intent == "source", "Unexpected supplementary search")
        verify_review(
            pack,
            request,
            history,
            result,
            records[split:],
            validate_receipts,
            same_game=source_policy in {"same_game", "serving"},
        )
    elif source_policy and g.intent == "source" and supplied:
        validate_receipts(records[split:], "answer", content, factual=True)
    else:
        validate_writing(records, content, draft)
    return result, content


def usage(rows):
    prompt = sum(r["prompt_tokens"] for r in rows)
    hits = sum(r["cache_hits"] for r in rows)
    generated = sum(r["completion_tokens"] for r in rows)
    return {
        "requests": len(rows),
        "prompt_tokens": prompt,
        "cache_hits": hits,
        "completion_tokens": generated,
        "estimated_peak_cny": (200 * (prompt - hits) + 4 * hits + 800 * generated) / SCALE,
    }


def sessions(scenarios):
    ordered = list(scenarios)
    boundary = ordered.index("fresh")
    return [ordered[:boundary], ordered[boundary:]]


def validate(pack, records, transport):
    expected = cases(pack)
    verify(list(records) == list(expected), "Missing scenario")
    starts = set()
    for run, labels in zip(transport, sessions(expected), strict=True):
        verify(
            run["name"] == "FunAtlas"
            and run["version"] == "0.4.0"
            and run["transport"] == "stdio"
            and run["scenarios"] == labels
            and {"consult_design", "inspect_evidence", "compare_player_views"} <= set(run["tools"])
            and not PROJECT_TOOLS.intersection(run["tools"]),
            "Wrong MCP session",
        )
        starts.add(labels[0])
    tokens, controls, queries = [], [], []
    counts = Counter()
    inspections = 0
    for label, turns in records.items():
        history = []
        for i, (row, args) in enumerate(zip(turns, expected[label], strict=True)):
            verify(
                row["request"] == args and row["reset"] == (not i and label not in starts),
                "Changed designer message or session reset",
            )
            request = Request(**args)
            result, content = verify_turn(pack, request, history, row["response"])
            history.append(result.prior(request.question))
            tokens.extend(row["response"]["receipts"])
            counts[result.status] += 1
            keys = [r.key for r in result.references]
            if keys:
                expected_body = describe(pack, result.edition, keys)
                verify(
                    row["inspection"] == digest(expected_body.model_dump(mode="json")),
                    "Changed evidence inspection",
                )
                inspections += 1
            if label == "stances" and not i:
                view = compare_views(pack, result.edition, ViewQuery(limit=1))
                verify(
                    row["comparison"] == digest(view.model_dump(mode="json")),
                    "Changed perspective comparison",
                )
            eligible = label in CONTRASTS and not i and bool(content["evidence"])
            verify(("withheld" in row) == eligible, "Missing or unpaired writer condition")
            if eligible:
                verify(not request.pins, "Invalid writer ablation")
                control = row["withheld"]
                empty = dict(content, evidence=[])
                dialog.Decision.model_validate(control["decision"], context=empty)
                verify(not control["decision"]["references"], "Invented withheld source")
                validate_receipts(control["receipts"], "answer", empty)
                controls.extend(control["receipts"])
            query = probes(label, i + 1, request, result)
            if result.receipts[-1].discarded:
                query["checks"]["feasible_answer"] = False
            queries.append(query)
    return {
        "turns": sum(counts.values()),
        "status": dict(counts),
        "sessions": len(transport),
        "inspections": inspections,
        "unavailable": sorted(
            {"discussion", "gap", "stances", "article", "metadata", "scope"} - records.keys()
        ),
        "probes": queries,
        "abstentions": [q["id"] for q in queries if "feasible_answer" in q["checks"]],
        "consultations": usage(tokens),
        "withheld": usage(controls),
    }


def save(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2) + "\n")
    temp.replace(path)


async def invoke(client, tool, arguments):
    response = await client.call_tool(tool, arguments)
    verify(not response.is_error and response.structured_content is not None, f"Failed {tool}")
    return response.structured_content


def withheld(model, content):
    bills = []
    control = generate(
        model,
        bills,
        "answer",
        dialog.writer_prompt(content),
        dict(content, evidence=[]),
        dialog.Decision,
        1700,
        require_questions=True,
        retry_extra=dialog.WRITE_REPAIR,
    )
    return {
        "decision": control.model_dump(),
        "receipts": [r.model_dump() for r in bills],
    }


async def run_case(client, model, pack, label, requests, rows, reset, *, source_policy=False):
    history = []
    for i, args in enumerate(requests):
        print(f"Running {label}/{i + 1}", flush=True)
        row = {"request": args, "reset": reset and i == 0}
        body = await invoke(client, "consult_design", dict(args, new_project=row["reset"]))
        row["response"] = body
        rows.append(row)
        result, content = verify_turn(
            pack, Request(**args), history, body, source_policy=source_policy
        )
        history.append(result.prior(args["question"]))
        if result.references:
            keys = [r.key for r in result.references]
            data = await invoke(
                client, "inspect_evidence", {"edition": result.edition, "keys": keys}
            )
            inspected = Inspection.model_validate(data)
            verify(
                inspected == describe(pack, result.edition, keys), "MCP returned different records"
            )
            row["inspection"] = digest(inspected.model_dump(mode="json"))
        if label == "stances" and i == 0:
            data = await invoke(client, "compare_player_views", {"filters": {"limit": 1}})
            row["comparison"] = digest(ViewPage.model_validate(data).model_dump(mode="json"))
        if label in CONTRASTS and i == 0 and content["evidence"]:
            row["withheld"] = withheld(model, content)


async def exercise(pack, out):
    settings = Settings()
    env = {
        "FUNATLAS_EDITION": "v04",
        "FUNATLAS_SCHEMA": settings.schema,
        "FUNATLAS_DB": settings.dsn,
        "FUNATLAS_CACHE": str(settings.cache),
        "DEEPSEEK_API_KEY": os.environ["DEEPSEEK_API_KEY"],
        "PATH": os.environ["PATH"],
        "HOME": str(Path.home()),
    }
    if "FUNATLAS_DAILY_CNY" in os.environ:
        env["FUNATLAS_DAILY_CNY"] = os.environ["FUNATLAS_DAILY_CNY"]
    params = StdioServerParameters(
        command=sys.executable, args=["-B", "-m", "funatlas.studio.design_mcp"], env=env
    )
    out.mkdir(parents=True, exist_ok=False)
    scenarios, records, transport = cases(pack), {}, []
    with Flash() as client:
        model = DesignModel(client)
        for group in sessions(scenarios):
            async with Client(params, read_timeout_seconds=360) as mcp:
                tools = sorted(tool.name for tool in (await mcp.list_tools()).tools)
                verify(
                    not PROJECT_TOOLS.intersection(tools),
                    "Disable the project in controlled trials",
                )
                transport.append(
                    {
                        "name": mcp.server_info.name,
                        "version": mcp.server_info.version,
                        "protocol": mcp.protocol_version,
                        "transport": "stdio",
                        "tools": tools,
                        "scenarios": group,
                    }
                )
                save(out / "transport.json", transport)
                for j, label in enumerate(group):
                    records[label] = []
                    try:
                        await run_case(
                            mcp, model, pack, label, scenarios[label], records[label], j > 0
                        )
                    finally:
                        save(out / "turns.json", records)
    report = validate(pack, records, transport)
    save(out / "summary.json", report)
    mask(out, records)
    print(f"Recorded {report['turns']} turns. Review panels.json before unmasking.")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", type=Path, help="Verify saved turns in this directory offline")
    mode.add_argument("--live", type=Path, help="Run metered public questions in a new directory")
    args = cli.parse_args()
    pack = expanded_pack()
    if args.check:
        records = json.loads((args.check / "turns.json").read_bytes())
        report = validate(pack, records, json.loads((args.check / "transport.json").read_bytes()))
        verify(report == json.loads((args.check / "summary.json").read_bytes()), "Summary drift")
        check_mask(args.check, records)
        print(json.dumps(report, indent=2))
    else:
        asyncio.run(exercise(pack, args.live))


if __name__ == "__main__":
    main()
