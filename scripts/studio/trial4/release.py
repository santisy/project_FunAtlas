"""Bind the two browser acceptance records to the exact release and tally verified usage."""

import argparse
from collections import Counter
from pathlib import Path

from funatlas.flash import Usage

from ..arena_run import save
from ..arena_site import read, sha
from ..host import verify
from ..workbench import sky_files
from .audit import compare
from .choice import compare_draft
from .domain import GOAL, REPORTS, SEEDS, TOTAL, artwork, paths
from .qa import state_proofs
from .site import render, verified_studies

VIEWS = {
    (320, 585),
    (360, 640),
    (375, 667),
    (390, 790),
    (768, 1024),
    (844, 340),
    (1366, 710),
    (1440, 900),
}
ENGINES = ("chromium", "webkit")
# Three guide steps, four decks across six actions, eight finished views, one
# incomplete ballot and four journal chapters in offline and online comparisons.
LAYOUT_CHECKS = (3 + 4 * 6 + 8 + 1) * len(VIEWS) + 4 * 4 * 4


def validate_browser(record, engine, builds, expected):
    verify(all(record[key] == value for key, value in expected.items()), "Stale browser record")
    verify(
        record["engine"] == engine
        and not record["errors"]
        and {tuple(size) for size in record["viewports"]} == VIEWS
        and record["checks"] == LAYOUT_CHECKS
        and record["states"] == 733 * 8,
        "Incomplete game and viewport checks",
    )
    verify(
        record["successfulPosts"] == 3
        and record["privateInboxRows"] == 2
        and record["droppedReceipt"]
        and record["retryMatched"],
        "Unverified private vote retry",
    )
    expected_paths = {
        (pair, build, connected, seed, method, outcome, proof["routes"][str(seed)][outcome])
        for (pair, build, connected), proof in builds.items()
        for seed in SEEDS
        for method in ("touch", "mouse", "keyboard")
        for outcome in ("win", "loss")
    }
    observed = {
        (r["pair"], r["build"], r["connected"], r["seed"], r["method"], r["outcome"], r["path"])
        for r in record["routes"]
    }
    verify(
        observed == expected_paths and len(observed) == len(record["routes"]) == 48,
        "Missing or stale end-to-end replay",
    )


def usage(rows):
    """Count recorded completions only. No inference about unreturned or billed requests."""
    items = [
        Usage.model_validate(r["usage"])
        if "usage" in r
        else Usage(
            prompt_tokens=r["prompt_tokens"],
            completion_tokens=r["completion_tokens"],
            prompt_cache_hit_tokens=r["cache_hits"],
        )
        for r in rows
    ]
    return {
        "completions": len(items),
        "input": sum(r.prompt_tokens for r in items),
        "cacheHits": sum(r.prompt_cache_hit_tokens for r in items),
        "output": sum(r.completion_tokens for r in items),
    }


def art_comparison(study):
    first, second = [s["final"]["chart"] for s in study["sides"]]
    hands = [path for path in paths() if len(path) < 6]
    result = {}
    for seed in SEEDS:
        changed = [
            p
            for p in hands
            if [i for _, i in artwork(first, seed, p)] != [i for _, i in artwork(second, seed, p)]
        ]
        result[str(seed)] = {
            "handsCompared": len(hands),
            "differentIllustrationPositions": len(changed),
            "openingCards": [
                [list(c) for c in artwork(chart, seed, "")] for chart in (first, second)
            ],
        }
    return result


def consultation_results(successes):
    """A delivered clarification and a rejected draft are different from a failed MCP call."""
    inspected = {
        item["key"]
        for call in successes
        if call["tool"] == "inspect_evidence"
        for item in call["reply"]["structuredContent"]["records"]
    }
    turns = []
    for call in successes:
        if call["tool"] != "consult_design":
            continue
        body = call["reply"]["structuredContent"]
        sources = {item["key"] for item in body["references"]}
        turns.append(
            {
                "turn": body["turn"],
                "pass": call["pass"],
                "response": body["status"],
                "grounding": body["grounding"]["status"],
                "cited": sorted(sources),
                "alsoInspected": sorted(sources & inspected),
                "discardedDrafts": sum(
                    bool(r.get("discarded"))
                    for r in body["receipts"]
                    if r["stage"] == "feasibility"
                ),
            }
        )
    return turns


def outcomes_by_weather(left, right):
    """Cross-tabulate deliveries at identical button positions, independently of arm labels."""
    results = {}
    for seed in SEEDS:
        key = str(seed)
        wins = []
        for version in (left, right):
            nodes = version["chart"]["skies"][key]
            delivered = {p for p, row in nodes.items() if len(p) == 6 and row["km"] >= GOAL}
            routes = version["proof"]["routes"][key]
            verify(
                len(delivered) == routes["won"] and routes["terminal"] == TOTAL,
                "Delivery totals disagree with the verified flight tree",
            )
            wins.append(delivered)
        a, b = wins
        deliveries = {
            "both": len(a & b),
            "leftOnly": len(a - b),
            "rightOnly": len(b - a),
            "neither": TOTAL - len(a | b),
        }
        replay = compare(left["chart"], right["chart"], seed)
        verify(
            deliveries["leftOnly"] + deliveries["rightOnly"] == replay["changedEndings"],
            "Joint deliveries disagree with the replay",
        )
        results[key] = {"deliveries": deliveries, "replay": replay}
    return results


def statistics(studies):
    counts = {}
    receipts = {"design": [], "play": [], "critique": []}
    for s in studies:
        sides = []
        for side in s["sides"]:
            calls = side["calls"]
            successes = [row for row in calls if row["success"]]
            talks = [
                r["reply"]["structuredContent"] for r in successes if r["tool"] == "consult_design"
            ]
            design = [r for talk in talks for r in talk["receipts"]]
            receipts["design"].extend(design)
            metadata = side["meta"]
            record = {
                "connected": metadata["funatlas"],
                "build": metadata["sha256"],
                "calls": dict(Counter(r["tool"] for r in successes)),
                "unsuccessful": dict(Counter(r["tool"] for r in calls if not r["success"])),
                "consultationUsage": usage(design),
                "consultationTurns": [r["turn"] for r in talks],
                "consultationResults": consultation_results(successes),
                "cited": sorted({ref["key"] for r in talks for ref in r["references"]}),
                "changedEndings": side["delta"]["changedEndings"],
                "firstToFinal": side["delta"],
                "firstToFinalByWeather": outcomes_by_weather(side["draft"], side["final"]),
                "makerOutputTokens": side["final"]["receipt"]["usage"]["outputTokens"],
                "makerCommands": side["final"]["receipt"]["calls"].get("commandExecution", 0),
            }
            for phase in ("draft", "final"):
                version = side[phase]
                data = {
                    "seconds": version["receipt"]["seconds"],
                    "previews": len(version["previews"]),
                    "rules": version["proof"]["routes"]["733"],
                    "rulesByWeather": version["proof"]["routes"],
                    "draftChoice": {
                        str(seed): compare_draft(version["chart"], seed).summary for seed in SEEDS
                    },
                }
                if pilot := version.get("pilot"):
                    report = pilot["report"]
                    receipts["play"].extend(pilot["usage"])
                    receipts["critique"].extend(report["critique"]["receipts"])
                    d = report["decision"]
                    data["playtest"] = {
                        "outcome": report["outcome"],
                        "replayed": report["replayed"],
                        "checkedStep": d["step"],
                        "reason": d["reason"],
                        "legalChoicesChecked": len(d["choices"]),
                        "winsReplayed": sum(bool(c["witness"]) for c in d["choices"]),
                        "trace": report["traceHash"],
                    }
                record[phase] = data
            sides.append(record)
        counts[s["key"]] = {
            "pair": s["id"],
            "edition": s["protocol"]["edition"],
            "finalEndingsChangedAtSamePositions": s["comparison"]["changedEndings"],
            "pairedReplay": s["comparison"],
            "pairedByWeather": outcomes_by_weather(s["sides"][0]["final"], s["sides"][1]["final"]),
            "illustrations": art_comparison(s),
            "makers": sides,
        }
    return {"studies": counts, "recordedFlash": {k: usage(rows) for k, rows in receipts.items()}}


def verify_release(records: Path = REPORTS, *, write=False):
    studies = verified_studies()
    offline, catalog = render(studies, False)
    online, _ = render(studies, True)
    served, assets = sky_files(online)
    expected = {
        "onlineSHA": sha(served),
        "onlineBundleSHA": sha(online.encode()),
        "offlineSHA": sha(offline.encode()),
        "artwork": {name.decode(): sha(data) for name, data in assets.values()},
        "stateHashes": state_proofs(offline),
        "pairIDs": list(catalog),
    }
    builds = {
        (s["id"], side["meta"]["sha256"], side["meta"]["funatlas"]): side["final"]["proof"]
        for s in studies
        for side in s["sides"]
    }
    overview = statistics(studies)
    overview["browsers"] = {}
    for engine in ENGINES:
        result = read(records / f"{engine}.json")
        validate_browser(result, engine, builds, expected)
        overview["browsers"][engine] = {
            k: result[k] for k in ("version", "states", "checks", "onlineSHA", "offlineSHA")
        }
    path = records / "summary.json"
    if write:
        save(path, overview)
    verify(read(path) == overview, "Different release summary")
    return overview


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--write-summary", action="store_true", help="Generate totals after both complete checks"
    )
    cli.add_argument("--records", type=Path, default=REPORTS)
    args = cli.parse_args()
    results = verify_release(args.records, write=args.write_summary)
    print("Verified Sky Post", results["recordedFlash"])
