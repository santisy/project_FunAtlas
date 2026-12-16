"""Recompute maker parity, every game path, Flash inputs and the two-stage handoff offline."""

import re
from collections import Counter

from funatlas.encoder_assets import MODEL_REV
from funatlas.flash import Completion, request_digest
from funatlas.studio.discovery import cite, describe
from funatlas.studio.engine import Request
from funatlas.studio.indexing import edition_id
from funatlas.studio.lookup import SearchResult

from ..arena_feedback import pair_id
from ..arena_host import CLI_CONFIG, CONSULTATION, DESIGN_PROFILE, EFFORT, MODEL, PROVIDER
from ..arena_run import THREAD
from ..arena_site import DISCOVERY, SLOTS, read, sha
from ..diner_audit import run
from ..diner_run import BUDGET, second_turn
from ..game_player import Board, Move
from ..host import digest, verify
from ..isolation import EPOCH
from ..revision import exchanges, lines
from .domain import GOAL, INPUT, check_artwork, compile_route, page, paths, proof
from .reviewer import FlightReview, decision_record, measured, position, position_id, screen
from .study import POLICY, PROTOCOL, SkyMaker, check_output, frames, handoff, materials

TITLES = {"creation": "New designs", "revision": "Shared draft"}


def inputs(p, pair, edition):
    common = p["common"]
    arms = p["arms"]
    verify(
        p["protocol"] == PROTOCOL
        and p["pair"] == pair
        and p["edition"] == edition
        and p["order_randomized"]
        and p["policy"] == POLICY
        and p["service_profile_sha256"] == digest(DESIGN_PROFILE)
        and p["approved_tool"] == CONSULTATION.strip(),
        "Wrong experiment or edition",
    )
    verify(
        common["isolated"]
        and common["prior_threads"] == common["prior_turns"] == 0
        and not common["instructionSources"]
        and common["limits"] == BUDGET
        and common["model"] == MODEL
        and common["reasoningEffort"] == EFFORT
        and common["base_config_sha256"] == digest(CLI_CONFIG)
        and common["thread_request_sha256"] == digest(THREAD),
        "Unmatched or unclean maker context",
    )
    verify(
        len(arms) == len({a["thread_sha256"] for a in arms}) == 2
        and [a["tools"] for a in arms].count({}) == 1
        and [a["tools"] for a in arms].count({"funatlas": sorted(SkyMaker.toolset)}) == 1,
        "Need independent makers with exactly one connected",
    )
    prompt = frames(pair)
    verify(
        p["input_sha256"] == digest(prompt)
        and p["instruction_sha256"] == digest(prompt[0]["text"])
        and p["review_sha256"] == digest(second_turn(INPUT))
        and p["policy_sha256"] == sha(FlightReview.policy.encode())
        and p["review_question"] == FlightReview.question,
        "Changed task or player prompts",
    )
    expected = [
        {
            "path": name,
            "sha256": sha(data),
            "size": len(data),
            "mode": 0o644 if name == "route.js" else 0o444,
            "mtime": EPOCH * 1_000_000_000,
        }
        for name, data in sorted(materials(pair).items())
    ]
    verify(p["materials"] == expected, "Different starting art, rules or interface")


def snapshot(folder, p, arm, phase, earlier=(), *, recompile=False):
    """A cumulative transcript must extend the exact first receipt, never replace it."""
    receipt = read(folder / "receipt.json")
    events = lines(folder / "events.jsonl")
    counts = Counter(e["kind"] for e in events)
    draft = phase == "draft"
    verify(draft or events[: len(earlier)] == earlier, "First turn changed")
    verify(
        receipt["common"] == p["common"]
        and receipt["status"] == "completed"
        and receipt["input_sha256"] == p["input_sha256" if draft else "review_sha256"]
        and all(receipt[k] == arm[k] for k in ("tools", "thread_sha256")),
        "Mismatched maker or incomplete turn",
    )
    verify(
        counts == receipt["calls"]
        and counts["commandExecution"] <= BUDGET["command_calls"]
        and 0 <= receipt["seconds"] <= BUDGET["seconds"]
        and 0 < receipt["usage"]["outputTokens"] <= BUDGET["output_tokens"]
        and set(receipt["inference_endpoints"]) <= PROVIDER
        and not set(counts).intersection(
            {"reasoning", "webSearch", "imageGeneration", "collabAgentToolCall", "subAgentActivity"}
        ),
        "Unsupported access, incomplete record or over budget",
    )
    new = events[len(earlier) :]
    verify(
        counts["userMessage"] == (1 if draft else 2)
        and [e["content_sha256"] for e in new if e["kind"] == "userMessage"]
        == [receipt["reported_input_sha256"]],
        "Unexpected human input",
    )
    summary = (folder / "summary.md").read_text().removesuffix("\n")
    verify(
        summary.strip() and any(e.get("message_sha256") == digest(summary) for e in new),
        "Unrecorded maker summary",
    )
    output = read(folder / "output.json")
    check_output(output, p["materials"], keep_draft=draft)
    row = next(r for r in output if r["path"] == "route.js")
    route = folder / "route.js"
    verify(
        sha(route.read_bytes()) == row["sha256"] and route.stat().st_size == row["size"],
        "Changed maker rules",
    )
    previews = [e for e in new if e["kind"] == "dynamicToolCall"]
    verify(all(e["tool"] == "preview_game" for e in previews), "Unexpected private tool")
    verify(any(e["status"] == "completed" for e in previews), "No browser preview")
    chart = read(folder / "chart.json")
    if recompile:
        verify(
            chart == compile_route(route, pair=p["pair"]),
            "Published data differs from the maker's program",
        )
    facts = proof(chart)
    if p.get("pair") == "revision":
        check_artwork(chart)
    facts["build"] = sha(page(chart).encode())
    verify(facts == read(folder / "proof.json"), "Unverified game tree")
    return {
        "summary": summary,
        "receipt": receipt,
        "previews": previews,
        "chart": chart,
        "proof": facts,
        "source": row["sha256"],
    }, events


def player_requests(chart, steps, seed):
    """Rebuild each metered play request solely from visible information and earlier moves."""
    pilot = FlightReview()
    path = ""
    for i, row in enumerate(steps):
        state = position(chart, seed, path)
        _, labels = screen(chart, seed, path)
        board = Board(
            text=row["screen"],
            digest=row["before"],
            phase=state["phase"],
            turn=i + 1,
            stage=1,
            controls=[{"id": k, "name": v} for k, v in zip(state["actions"], labels, strict=True)],
        )
        verify(1 <= len(row["receipts"]) <= 2, "Missing or excessive player requests")
        for attempt, receipt in enumerate(row["receipts"]):
            reply = Completion.model_validate({**receipt, "content": ""})
            request = pilot.request(board, steps[:i], retry=attempt > 0)
            verify(
                reply.input_sha256 == request_digest(request)
                and reply.usage.prompt_tokens > 0
                and reply.usage.completion_tokens > 0,
                "Unmatched play request",
            )
        move = Move(pick=state["actions"].index(row["action"]), goal=row["goal"])
        pilot.remember(request, move)
        path += str(move.pick)


def recheck(chart, steps, report):
    seed = report["seed"]
    d = decision_record(chart, seed, steps)
    branch = report["branch"]
    records = {record["action"]: record for record in (branch["observed"], branch["alternative"])}
    for choice in d["choices"]:
        action = choice["action"]
        path = d["prefix"] + str(int(action[-1]) - 1)
        choice["after"] = position_id(chart, seed, path)
        if choice["witness"]:
            choice["winEnd"] = position_id(chart, seed, choice["witness"])
        if action in records:
            record = records[action]
            before = steps[d["step"] - 1]
            verify(
                record["after"] == choice["after"]
                and record["phase"] == choice["phase"]
                and record["label"] == before["labels"][int(action[-1]) - 1]
                and record["screen"].startswith(screen(chart, seed, path)[0]),
                "Branch snapshot mismatch",
            )
    verify(
        d == report["decision"]
        and report["reviewInput"] == measured(d, steps)
        and branch["step"] == d["step"]
        and branch["observed"]["action"] == d["played"]
        and set(records) <= {c["action"] for c in d["choices"]}
        and branch["screen"] == steps[d["step"] - 1]["screen"][:340]
        and report["reviewQuestion"] == FlightReview.question
        and report["policyHash"] == sha(FlightReview.policy.encode()),
        "Altered playtest observation",
    )


def report_for(folder, snapshot, pack, assets):
    from ..v4_dialogue_live import verify_turn

    report = run(folder, snapshot["proof"]["build"], pack, assets)
    steps = lines(folder / "clicks.jsonl")
    recheck(snapshot["chart"], steps, report)
    player_requests(snapshot["chart"], steps, report["seed"])
    verify_turn(
        pack,
        Request(question=report["reviewQuestion"], brief=report["reviewInput"]),
        [],
        report["critique"],
    )
    return {
        "report": report,
        "delivery": read(folder / "delivery.json"),
        "feedback": handoff(report)["feedback"],
        "usage": [rec for row in steps for rec in row["receipts"]],
    }


def checked_observations(pack, inspected, cited):
    """The contract asks for a player account or developer change, alongside any rule sources."""
    return {
        key
        for key in inspected & cited
        if key in pack.notes
        and pack.sources[pack.notes[key].source].channel in {"review", "discussion", "announcement"}
    }


def research(folder, events, enabled, revision_at, pack, draft):
    """Keep failed attempts visible. A failed call never satisfies an intervention check."""
    for event in events:
        if event["kind"] != "mcpToolCall":
            continue
        if event["server"] == "codex" and event["tool"] in DISCOVERY:
            continue
        verify(
            enabled and event["server"] == "funatlas" and event["tool"] in SkyMaker.toolset,
            "Unexpected MCP access",
        )
    rows = exchanges(folder, events)
    if not enabled:
        verify(not rows, "Connected control")
        return rows
    from ..v4_dialogue_live import verify_turn

    edition = edition_id(pack, MODEL_REV)
    history = []
    before = []
    mentions_step = False
    inspected, cited = set(), set()
    received = found = False
    for row in rows:
        is_draft = row["time"] < revision_at
        row["pass"] = "draft" if is_draft else "final"
        if not row["success"]:
            continue
        body = row["reply"]["structuredContent"]
        args = row["arguments"]
        tool = row["tool"]
        if tool == "consult_design":
            user = dict(args)
            if user.pop("new_project", False):
                verify(not history, "Unexpected conversation reset")
            user["pins"] = user.get("pins") or []
            request = Request.model_validate(user)
            advice, _ = verify_turn(pack, request, history, body)
            history.append(advice.prior(request.question))
            if is_draft:
                before.append(advice)
                cited.update(r.key for r in advice.references)
            else:
                verify(received, "Consulted before the handoff")
                detail = " ".join((request.question, request.brief, request.observation)).casefold()
                # This is a text check only. A mention may simply restate the pilot's move.
                mentions_step |= bool(re.search(rf"\bstep\s+{draft['decision']['step']}\b", detail))
        elif tool == "inspect_evidence":
            verify(
                args["edition"] == edition
                and body == describe(pack, **args).model_dump(mode="json"),
                "Wrong source record",
            )
            if is_draft:
                inspected.update(args["keys"])
        elif tool == "compare_player_views":
            from funatlas.studio.perspectives import ViewQuery, compare_views

            expected = compare_views(pack, edition, ViewQuery.model_validate(args["filters"]))
            verify(body == expected.model_dump(mode="json"), "Unreproducible player comparison")
        elif tool == "inspect_change_context":
            from funatlas.studio.timeline import ChangeQuery, inspect_changes

            context = inspect_changes(pack, edition, ChangeQuery.model_validate(args["filters"]))
            verify(body == context.model_dump(mode="json"), "Unreproducible change context")
        elif tool == "find_examples":
            results = SearchResult.model_validate(body)
            verify(results.edition == edition, "Search used a different edition")
            for item in [*results.results, *(r.citation for r in results.related)]:
                verify(cite(pack, item.key) == item, "Altered search hit")
            found |= is_draft and bool(results.results or results.related)
        elif tool == "playtest_report":
            if is_draft:
                verify(body == {"status": "waiting_for_first_delivery"}, "Early access to a report")
            else:
                verify(body == handoff(draft), "Wrong report received")
                received = True
    verify(
        len(before) >= 2 and before[1].revision and before[0].answer != before[1].answer,
        "Incomplete design dialogue",
    )
    verify(
        found and bool(checked_observations(pack, inspected, cited)),
        "No search lead or no cited player account or developer change inspected",
    )
    verify(received and mentions_step, "Missing report or follow-up mention of the recorded step")
    return rows


def compare(left, right, seed=733):
    """Compare button positions in one weather. The sealed viewer uses weather 733."""
    a, b = left["skies"][str(seed)], right["skies"][str(seed)]
    changed = [p for p in paths() if (a[p]["km"], a[p]["fuel"]) != (b[p]["km"], b[p]["fuel"])]
    terminal = [p for p in changed if len(p) == 6]
    changed_outcome = [p for p in terminal if (a[p]["km"] >= GOAL) != (b[p]["km"] >= GOAL)]
    # Keep a full replay even if different intermediate states converge or both
    # makers keep the original rules. Arm order and treatment never rank routes.
    example = (changed_outcome or terminal or changed or [""])[0].ljust(6, "0")
    first = next((len(p) for p in changed if example.startswith(p)), None)

    def result(chart, nodes):
        return {
            "sequence": [
                position(chart, seed, example[:i])["hand"][int(button)]["name"]
                for i, button in enumerate(example)
            ],
            "km": nodes[example]["km"],
            "fuel": nodes[example]["fuel"],
        }

    return {
        "changed": len(changed),
        "changedEndings": len(changed_outcome),
        "firstDifference": first,
        "path": example,
        "left": result(left, a),
        "right": result(right, b),
    }


def inspect_pair(folder, pair, pack, *, recompile=False):
    p = read(folder / "protocol.json")
    inputs(p, pair, edition_id(pack, MODEL_REV))
    assets = {r["path"]: r["sha256"] for r in p["materials"] if r["path"].startswith("assets/")}
    sides = []
    for slot, arm in zip(SLOTS, p["arms"], strict=True):
        root = folder / slot
        enabled = bool(arm["tools"])
        draft, first = snapshot(root / "draft", p, arm, "draft", recompile=recompile)
        final, events = snapshot(root / "final", p, arm, "final", first, recompile=recompile)
        review_at = final["receipt"]["submitted"]
        if enabled:
            draft["pilot"] = report_for(root / "draft/player", draft, pack, assets)
            delivery = draft["pilot"]["delivery"]
            verify(
                draft["receipt"]["ended"] <= delivery["started"] < delivery["ended"] <= review_at,
                "Evidence was not available at revision time",
            )
        final["pilot"] = report_for(root / "final/player", final, pack, assets)
        calls = research(
            root, events, enabled, review_at, pack, draft["pilot"]["report"] if enabled else None
        )
        successes = sum(row["success"] for row in calls)
        verify(bool(successes) == enabled, "Service access alone is insufficient")
        meta = {
            "sha256": final["proof"]["build"],
            "funatlas": enabled,
            "successfulCalls": successes,
            "experiment": "FunAtlas Sky Post · " + TITLES[pair],
        }
        sides.append(
            {
                "meta": meta,
                "calls": calls,
                "draft": draft,
                "final": final,
                "delta": compare(draft["chart"], final["chart"]),
            }
        )
    for phase in ("draft", "final"):
        receipts = [side[phase]["receipt"] for side in sides]
        verify(len({r["reported_input_sha256"] for r in receipts}) == 1, "Unequal actual prompts")
        verify(len({r["turn_sha256"] for r in receipts}) == 2, "Turn reuse")
    verify(
        max(s["final"]["receipt"]["ended"] for s in sides)
        <= min(s["final"]["pilot"]["delivery"]["started"] for s in sides),
        "A final playtest preceded the other delivery",
    )
    if pair == "revision":
        verify(
            sides[0]["draft"]["chart"] == sides[1]["draft"]["chart"], "Different supplied drafts"
        )
    meta = [side["meta"] for side in sides]
    return {
        "key": pair,
        "name": TITLES[pair],
        "id": digest([pair, pair_id(meta)]),
        "protocol": p,
        "sides": sides,
        "brief": frames(pair)[0]["text"],
        "review": second_turn(INPUT)[0]["text"],
        "comparison": compare(sides[0]["final"]["chart"], sides[1]["final"]["chart"]),
    }
