"""Independent checks on the two series examples, including earlier withdrawn answers."""

from __future__ import annotations

from ..probes.observed import binding, games
from ..probes.oracle import inspect
from ..secondary import digest, file_hash, require
from ..timing.capture import PIN
from ..timing.transcripts import brief
from .stream import HERE

SELECTION = "eaaa38ee13bcdc7e8b894076a26d8e61c27178e3ede2b37b594b221133ffda8e"
SETS = {"neighbors": ["11211", "12212", "14212"], "spoon": ["13124", "21114", "23121"]}
ARMS = ("isolated", "retained")
TOOL = "manage_playtest_series"


def reset(header):
    return dict(
        build_sha256=header["build"],
        reset_sha256=digest(header),
        reset="fixed",
        goal=dict(field="won", op="eq", value=True),
    )


def exchange(row, truth, rule, arm):
    calls = iter(row["calls"])
    revision = head = None
    additional = supplied = 0
    seen = {}
    answers = []
    costs = []
    header = row["header"]
    require(
        header["mechanic"] == rule and header["build"] == PIN and row["arm"] == arm,
        "Wrong browser setup",
    )
    scope = reset(header)

    def consume(tool=TOOL):
        call = next(calls)
        require(call["tool"] == tool, "Unexpected tool")
        return call["arguments"]["request"], call["result"]

    for first in SETS[rule]:
        if arm == "isolated" or revision is None:
            entry, opened = consume("set_design_brief")
            revision, _ = brief({"request": entry}, opened, revision)
            head = None
            seen = {}
            additional = supplied = 0
            answers = []
        supplied += 1
        original = target = tuple("slot" + x for x in first)
        reused = len(seen.keys() - {original})
        already = original in seen
        require(not truth[original].won, "Expected a loss")
        last = None
        for i in range(17):
            request, out = consume()
            if i:
                additional += 1
            require(
                request.get("previous") == head
                and request["revision"] == revision
                and request["scope"] == scope,
                "Stale request",
            )
            require(
                request["action"] == "observe"
                and request.get("start") == (None if i else dict(priority="fewest", extra_runs=16)),
                "Wrong budget or priority",
            )
            sample = request["run"]
            path = tuple(sample["path"])
            require(path == target and (not i or path not in seen), "Wrong next move")
            walk = truth[path]
            menus = [list(v) for v in walk.menus]
            raw = dict(
                path=list(path),
                menus=menus,
                end="Two happy cats!" if walk.won else "Order incomplete",
            )
            require(
                sample
                == dict(
                    path=list(path),
                    menus=menus,
                    ended=True,
                    terminal=dict(won=walk.won),
                    reset="fixed",
                    control="player",
                    complete_menus=True,
                    deterministic=True,
                    artifact=digest([header, raw]),
                ),
                "Changed observation",
            )
            seen[path] = walk
            report = out["report"]
            binding(
                dict(
                    revision=revision,
                    case=f"series-{supplied}",
                    priority="fewest",
                    previous=last,
                    run=sample,
                    setup=None if i else report["setup"],
                ),
                report,
            )
            last = report["receipt"]
            require(
                out["state"] == "active"
                and out["revision"] == revision
                and out["scope"] == scope
                and out["reused_at_start"] == reused
                and out["supplied"] == supplied == out["question"]
                and out["distinct"] == len(seen)
                and out["additional"] == additional,
                "Misreported usage",
            )
            require(
                report["revision"] == revision
                and report["setup"]
                == dict(reset="fixed", origin="replay_reference", goal=scope["goal"], extra_runs=16)
                and report["case"] == f"series-{supplied}"
                and tuple(report["original"]) == original
                and report["priority"] == "fewest"
                and report["extra_used"] == i
                and report["remaining"] == 16 - i,
                "Different task",
            )
            full = {"start": None, "previous": None, "question": None, "concern": None, **request}
            head = digest(["replay-series-v1", full, report["receipt"], supplied, reused])
            require(head == out["head"], "Wrong ledger head")
            inspect(original, seen, report, truth)
            if not report["next_run"]:
                break
            step = report["next_run"]
            target = tuple(step["prefix"] + step["try_suffix"])
        require(not report["next_run"], "Budget exceeded")
        answers.append(out)
        costs.append([first, i, already, reused, report["status"]])
    query, result = consume()
    require(
        query == dict(revision=revision, scope=scope, action="read") and result == answers[-1],
        "Changed last answer",
    )
    stop, removed = consume()
    require(
        stop
        == dict(
            revision=revision, scope=scope, action="withdraw", previous=head, concern="check-reset"
        )
        and removed["state"] == "withdrawn"
        and removed["head"]
        == digest(
            [
                "replay-series-stop-v1",
                dict(stop, run=None, start=None, question=None),
                "caller-check-reset",
                None,
            ]
        )
        and removed["reason"] == "caller-check-reset"
        and not removed["report"],
        "Withdrawal failed",
    )
    check, final = consume()
    require(
        check == dict(query, question=1) and final == removed and next(calls, None) is None,
        "Stale conclusion",
    )
    require(costs == row["costs"], "Changed costs")
    return sum(v[1] + 1 for v in costs)


def checks(data, records, guards):
    """Account for the handlers and the two intentional conflict recoveries."""
    require(
        records["study"] == digest(data) and set(records["streams"]) == set(data["series"]),
        "Unbound handler checks",
    )
    for key, group in data["series"].items():
        stamp = records["streams"][key]
        require(
            stamp["incoming"] == sum(v["incoming"] for v in group["games"].values())
            and stamp["additional"] == group["counts"]["all"]["retained"]["cost"]
            and stamp["blocks"] == sum(len(v["blocks"]) for v in group["games"].values())
            and len(bytes.fromhex(stamp["heads"])) == 32,
            "Inconsistent handler receipts",
        )
    calls = guards["calls"]
    require(
        len(set(guards["tools"])) == 15
        and TOOL in guards["tools"]
        and len(calls) == 32
        and sum(bool(c["reply"].get("error")) for c in calls) == 21,
        "Unexpected guard checks",
    )
    removed = [r["reply"] for r in calls if r["reply"].get("state") == "withdrawn"]
    require(
        len(removed) == 3
        and removed[0] == removed[1] == removed[2]
        and not removed[0]["report"]
        and removed[0]["reason"] == "outcome_changed",
        "Stale proof",
    )
    return sum(v["additional"] + v["incoming"] for v in records["streams"].values())


def validate(record):
    require(
        record["selection"] == file_hash(HERE / "integration.md") == SELECTION, "Selection drift"
    )
    known = games()
    expected = [(rule, arm) for rule in SETS for arm in ARMS]
    return sum(
        exchange(row, known[rule], rule, arm)
        for row, (rule, arm) in zip(record["runs"], expected, strict=True)
    )
