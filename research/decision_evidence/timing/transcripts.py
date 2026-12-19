"""Reconcile two public stdio examples without importing the runtime, SDK or model clients."""

from __future__ import annotations

from ..secondary import digest, require
from .inputs import keys, submit


def brief(arguments, result, previous):
    request = arguments["request"]
    proposal = request["brief"]
    rules = [
        {"event": None, "expect": None, "required": [], "when": [], **row}
        for row in proposal["rules"]
    ]
    observed = dict(proposal, rules=rules)
    version = digest(["design-brief-v1", previous, observed])
    require(
        request.get("previous") == previous
        and observed == result["brief"]
        and version == result["revision"],
        "Mismatched design revision",
    )
    return version, observed["build"]


def tree(arguments, result, revision, game):
    request = dict(arguments["tree"])
    positions = request["positions"]
    if isinstance(positions, dict):
        # A deliberate missing-win example is the only shortened timing submission.
        expected = submit(game, revision)
        if request["origin"] == "maker_report":
            reduced = [v for v in expected["positions"] if v["path"] != keys("22441")]
            expected.update(origin="maker_report", artifact=None, positions=reduced)
        packed = dict(
            expected,
            positions=dict(count=len(expected["positions"]), sha256=digest(expected["positions"])),
        )
        require(request == packed, "Changed browser export")
        request = expected
    canonical = {"signal": None, "focus": [], "artifact": None, **request}
    positions = sorted(request["positions"], key=lambda row: (len(row["path"]), row["path"]))
    canonical["positions"] = [dict(row, actions=sorted(row["actions"])) for row in positions]
    receipt = digest(["design-paths-v1", canonical])
    require(
        result["observed"] == len(positions)
        and result["revision"] == revision
        and request["revision"] == revision
        and result["receipt"] == receipt
        and all(result[k] == canonical[k] for k in ("artifact", "signal", "origin", "goal")),
        "Unbound tree receipt",
    )
    return receipt


def validate(load):
    count = 0
    for tag, expected_calls, rejected, tools in (
        ("outcomes", 40, [8, 11, 12, 19, 20, 28, 29, 30, 31, 34, 35], 12),
        ("timing", 23, [10, 11, 12, 13, 15, 20, 21], 13),
    ):
        archive = load("mcp-" + tag)
        calls = archive["calls"]
        require(
            len(archive["tools"]) == len(set(archive["tools"])) == tools
            and len(calls) == expected_calls
            and [i for i, r in enumerate(calls, 1) if r["result"].get("error")] == rejected,
            "Unexpected tool coverage",
        )
        sessions = {}
        for call in calls:
            who = call["client"]
            op, args, out = call["tool"], call["arguments"], call["result"]
            require(op in archive["tools"] and who in (1, 2), "Unknown caller or tool")
            if out.get("error"):
                require(out == {"error": True}, "Unexpected error payload")
                continue
            if op == "set_design_brief":
                previous = sessions[who][0] if who in sessions else None
                version, game = brief(args, out, previous)
                sessions[who] = (version, game, {})
                continue
            version, game, stored = sessions[who]
            if op == "analyze_decision_paths":
                stored[tree(args, out, version, game)] = out
                continue
            if op == "clarify_playtest_decision":
                require(tag == "outcomes" and out["status"] == "preserve", "Question trace")
                continue
            if tag == "timing":
                require(op == "diagnose_playtest_loss", "Unexpected timing tool")
                item = {"horizon": 1, "requirements": [], **args["attempt"]}
                key, kind = "attempt", "timing-v1"
            else:
                require(op == "compare_plan_outcomes", "Unexpected comparison tool")
                item = dict(args["comparison"])
                item["objectives"] = [{"target": None, **o} for o in item["objectives"]]
                key, kind = "request", "consequences-v1"
            origin = stored.get(item["tree"])
            content = {k: v for k, v in out.items() if k not in ("guidance", "receipt")}
            require(
                origin
                and item["revision"] == version
                and item == out[key]
                and all(out[k] == origin[k] for k in ("artifact", "origin", "goal"))
                and digest([kind, content]) == out["receipt"],
                "Mismatched playtest response",
            )
            count += 1
        require(set(sessions) == {1, 2} and not sessions[2][2], "Cross-client data")
    return count
