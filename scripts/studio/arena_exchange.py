"""Reconstruct the MCP exchange for a single build using its recorded response hashes."""

import json

from .arena_evidence import observed
from .arena_site import ART, BASE, RESULTS, SLOTS, read, sha
from .host import digest, verify

PILOT = BASE / "pilot"
ARCHIVES = {PILOT: "pilot", RESULTS: "repeat"}


def archive(pair):
    return BASE / "exchanges" / (ARCHIVES[pair] + ".json")


def transcript(pair):
    """Publish only calls to FunAtlas. Keep chat, shell commands and other projects out."""
    events = observed(pair)
    receipts = read(pair / "replay.json")["calls"]
    replies = read(archive(pair))
    rows = []
    for event, receipt, reply in zip(events, receipts, replies, strict=True):
        success = event["status"] == "completed" and not event["error"]
        verify(event["tool"] == receipt["tool"], "Mismatched tool")
        verify(success == receipt["success"], "Mismatched outcome")
        verify(digest(event["arguments"]) == receipt["args_sha256"], "Changed request")
        verify(
            digest(reply) == event["reply_sha256"] == receipt["reply_sha256"],
            "Changed response",
        )
        plan = (reply["structuredContent"] or {}).get("plan")
        same_plan = next(
            (
                i
                for i, row in enumerate(rows, 1)
                if plan and plan == (row["reply"]["structuredContent"] or {}).get("plan")
            ),
            None,
        )
        rows.append(
            dict(
                tool=event["tool"],
                time=event["time"],
                duration_ms=event["duration_ms"],
                success=success,
                arguments=event["arguments"],
                args_sha256=receipt["args_sha256"],
                reply=reply,
                reply_sha256=receipt["reply_sha256"],
                samePlanAs=same_plan,
            )
        )
    return rows


# These are observations from the retained games, separate from the MCP responses.
DESIGN = {
    "pilot": [
        (
            "Mossbell Grove",
            "Moon Echo doubles the next card. Pair it with Swiftpaw to sprint, or play Lightveil before Tailwind to move under protection.",
            "At a gate, trade a pair for two copies of a gift.",
            ["c3", "c4", "end"],
            "Moon Echo → Swiftpaw → End Turn. In the saved build, the sprint reaches 16 steps but loses four Light. The protected alternative reaches 14 with full Light.",
        ),
        (
            "Willow Hollow",
            "Moonveil grants Ward, so Wayfinder travels six steps. Land exactly on a wisp to recover one energy and up to two Light.",
            "Replace one card at a gate. The gift starts in your next hand.",
            ["c3", "c5"],
            "Moonveil → Wayfinder. At step six, the wisp repays the card cost. Two energy remain for Fox Dash, giving 13 steps with full Light.",
        ),
    ],
    "repeat": [
        (
            "Willow Pass",
            "Tailwind doubles the next move. Guard also increases Moonstep from two steps to five. The first hand offers both routes.",
            "Upgrade both copies of a card. One upgrade arrives in the next opening hand.",
            ["c0", "c1"],
            "Tailwind → Lantern. The next movement is doubled while guard protects the fox. Playing a non-movement card preserves the boost.",
        ),
        (
            "Briar Gate",
            "Tailwind adds three steps to the next move. Starbloom moves farther under Ward. New hands try to offer two movement options.",
            "At a gate, add two copies of the chosen gift.",
            ["p3"],
            "Moonveil adds five Ward. That protects the first night and doubles Starbloom’s movement from three steps to six.",
        ),
    ],
}


def activity(events):
    """Expose verifiable actions only. Omit private messages and shell contents."""
    return [
        {k: item[k] for k in ("time", "tool", "status")}
        for item in events
        if item["kind"] == "mcpToolCall" and item.get("category") == "discovery"
    ]


def review(pair, original, *, online):
    protocol = read(pair / "protocol.json")
    prompt = (BASE / "brief.txt").read_text()
    verify(digest(prompt) == protocol["instruction_sha256"], "Changed original prompt")
    calls = transcript(pair)
    sides = []
    for slot, game, design in zip(SLOTS, original, DESIGN[ARCHIVES[pair]], strict=True):
        root = pair / slot
        events = [json.loads(line) for line in (root / "events.jsonl").read_text().splitlines()]
        messages = [e for e in events if e["kind"] == "userMessage"]
        verify(len(messages) == 1, "Expected one task per game")
        previews = [
            {k: e[k] for k in ("time", "arguments", "status")}
            for e in events
            if e["kind"] == "dynamicToolCall" and e["tool"] == "preview_game"
        ]
        example = next(
            item
            for item in previews
            if item["status"] == "completed" and item["arguments"].get("actions") == design[3]
        )
        opening = read(root / "openings.json")
        checks = read(root / ("browser.json" if pair == PILOT else "verification.json"))
        files = read(pair / "verification.json")[slot] if pair == PILOT else checks["files"]
        verify(files["index.html"] == game["sha256"], "Stale browser evidence")
        own_calls = calls if game["funatlas"] else []
        verify(sum(c["success"] for c in own_calls) == game["successfulCalls"], "Wrong call count")
        sides.append(
            {
                "name": design[0],
                "discovery": activity(events),
                "commandCount": sum(e["kind"] == "commandExecution" for e in events),
                "completion": "interrupted" if pair == PILOT else "completed",
                "mechanic": design[1],
                "deck": design[2],
                "checkpoint": {"preview": example, "outcome": design[4]},
                "messageHash": messages[0]["content_sha256"],
                "started": messages[0]["time"],
                "calls": own_calls,
                "previews": previews,
                "opening": {
                    k: opening[k] for k in ("seed", "sequences", "outcomePairs", "frontier")
                },
                "routes": checks["routes"],
                "walks": checks["walks"],
            }
        )
    verify(sides[0]["messageHash"] == sides[1]["messageHash"], "Unequal tasks")
    assets = {a["path"]: a["sha256"] for a in protocol["assets"]}
    return {
        "online": online,
        "pilot": pair == PILOT,
        "original": original,
        "originalId": digest([g["sha256"] for g in original]),
        "model": protocol["common"]["model"],
        "prompt": prompt,
        "promptHash": sha(prompt.encode()),
        "inputHash": protocol["input_sha256"],
        "assets": {f"assets/{name}": assets[f"assets/{name}"] for name in ART},
        "sides": sides,
    }
