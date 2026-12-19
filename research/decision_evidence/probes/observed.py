"""Check a recorded live exchange against held-back browser histories and an independent solver."""

from __future__ import annotations

from ..secondary import digest, file_hash, require
from ..timing.capture import PIN
from ..timing.study import table
from ..timing.transcripts import brief
from .assay import HERE, PLAN, cases
from .explore import Walk
from .oracle import inspect

EXTENSION = "60d3da0d31edf41fcdda0995e9906d821fccbbebff7c666e671906f5e037b8f9"


def games():
    def key(path):
        return tuple("slot" + s for s in path)

    out = {}
    for rule in ("neighbors", "spoon"):
        raw, _ = cases(table(rule)[0])
        out[rule] = {
            key(p): Walk(key(p), tuple(key(k) for k in w.menus), w.won) for p, w in raw.items()
        }
    return out


def binding(request, out):
    supplied = {"setup": None, "previous": None, **request}
    # The browser examples always have artifact digests, complete observations and a bound.
    returned = {
        k: v for k, v in out.items() if k not in ("receipt", "guidance", "issue_at", "reason")
    }
    require(
        out["receipt"] == digest(["replay-query-v1", supplied, returned]), "Replay receipt changed"
    )


def validate(load):
    data = load("probe-browser")
    known = games()
    costs = load("probe-costs")
    require(
        len(data["runs"]) == 8
        and data["protocol"] == PLAN
        and data["selection"] == file_hash(HERE / "extension.md") == EXTENSION,
        "Changed experiment",
    )
    expected = []
    for suite in ("main", "extra"):
        for mechanic in ("neighbors", "spoon"):
            rows = costs["tables"][mechanic]["rows"]
            first = (
                "22111"
                if suite == "main"
                else min(p for p, r in rows.items() if r[0][1] == 1 and r[0][2] > 1)
            )
            expected.extend((suite, mechanic, first, k) for k in ("latest", "fewest"))
    games_run = 0
    for entry, (suite, mechanic, first, priority) in zip(data["runs"], expected, strict=True):
        header = entry["header"]
        require(
            header["build"] == PIN
            and header["mechanic"] == mechanic
            and (entry["suite"], entry["start"], entry["priority"]) == (suite, first, priority),
            "Run identity",
        )
        original = tuple("slot" + v for v in first)
        truth = known[mechanic]
        calls = entry["calls"]
        require(calls[0]["tool"] == "set_design_brief", "No brief")
        rev, reset = brief(calls[0]["arguments"], calls[0]["result"], None)
        require(reset == "fixed-" + digest(header)[:16], "Reset drift")
        prior = None
        seen = {}
        target = original
        for i, (sample, call) in enumerate(zip(entry["observations"], calls[1:], strict=True)):
            request = call["arguments"]["request"]
            result = call["result"]
            run = request["run"]
            require(
                call["tool"] == "plan_playtest_replay"
                and request["revision"] == result["revision"] == rev
                and request["case"] == result["case"] == "trial-run"
                and request["priority"] == result["priority"] == priority
                and request.get("previous") == prior
                and result["setup"] == calls[1]["arguments"]["request"]["setup"]
                and result["extra_used"] == i
                and result["remaining"] == 32 - i,
                "Broken interaction chain",
            )
            binding(request, result)
            path = tuple(sample["path"])
            walk = truth[path]
            require(
                path == target
                and path not in seen
                and sample["end"] == ("Two happy cats!" if walk.won else "Order incomplete")
                and tuple(tuple(m) for m in sample["menus"]) == walk.menus,
                "Different browser run",
            )
            require(
                run
                == dict(
                    reset=reset,
                    control="player",
                    deterministic=True,
                    complete_menus=True,
                    ended=True,
                    path=list(path),
                    menus=sample["menus"],
                    terminal=dict(won=walk.won),
                    artifact=digest([header, sample]),
                ),
                "Wrong MCP observation",
            )
            seen[path] = walk
            inspect(original, seen, result, truth)
            plan = result["next_run"]
            target = tuple(plan["prefix"] + plan["try_suffix"]) if plan else None
            prior = result["receipt"]
            games_run += 1
        row = costs["tables"][mechanic]["rows"][first]
        idx = 1 if priority == "latest" else 2
        needed = row[idx][idx]
        require(
            result["next_run"] is None
            and result["extra_used"] == min(32, needed)
            and (result["status"] == "confirmed") == (needed <= 32),
            "Unscheduled stop",
        )
    return games_run
