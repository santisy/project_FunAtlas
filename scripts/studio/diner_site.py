"""Assemble Midnight Noodle Club only after verifying inputs, handoff and game behavior."""

import argparse
from pathlib import Path

from funatlas.studio.depth import current_pack

from . import diner_audit as audit
from .arena_exchange import activity
from .arena_feedback import metadata, pair_id
from .arena_site import FILES, SLOTS, UI, build_record, read, render, sha, web_art
from .diner_run import INPUT, QUICK, Maker
from .host import digest, verify
from .isolation import ROOT
from .portable import b64
from .quick_qa import checked as short_checks
from .quick_review import checked as decision_check

TRIAL = INPUT / "trial"
RECORDS = ROOT / "docs/v03/diner"
EXPERIMENT = "FunAtlas Midnight Noodle Club"
QUICK_RECORDS = ROOT / "docs/v03/quick"


def qa(folder, game, first, last):
    test = read(folder / "verification.json")
    verify(
        test["files"] == {key: sha((game / key).read_bytes()) for key in FILES},
        "Stale test results",
    )
    verify(
        not test["errors"] and test["node_exit"] == 0 and len(test["viewports"]) >= 6,
        "Browser errors",
    )
    for screen in test["viewports"]:
        verify(
            screen["overflowX"] <= 2
            and not screen["brokenImages"]
            and len(screen["controls"]) >= 2
            and all(c["inView"] and c["topmost"] for c in screen["controls"]),
            "Unreachable opening control",
        )
    verify(
        test["walks"]["seeds"] >= 128 and test["walks"]["longest"] < 100, "Incomplete seed sweep"
    )
    required = {(i, o) for i in ["mouse", "touch", "keyboard"] for o in ["win", "loss"]}
    verify(
        required == {(r["input"], r["outcome"]) for r in test["routes"] if r["seed"] == 733},
        "Incomplete input tests",
    )
    controls = read(folder / "controls.json")
    verify(
        controls["sha256"] == last
        and not controls["problems"]
        and controls["displayStyle"] == sha((UI / "handheld.css").read_bytes())
        and len(controls["scenarios"]) >= 9
        and all(r["states"] > 0 for r in controls["scenarios"]),
        "Unverified interface",
    )
    probe = read(folder / "probe.json")
    verify(
        probe["draft"] == first and probe["final"] == last and probe["seed"] == 733,
        "Wrong revision probe",
    )
    verify(probe["before"] != probe["after"] and probe["description"], "No demonstrated change")
    routes = read(folder / "witnesses.json")
    proof = routes["replayed"]
    verify(
        routes["sha256"] == last
        and routes["seeds"] >= 128
        and routes["solved"] == routes["seeds"] == proof["seeds"]["wins"]
        and proof["openings"]["wins"] == len(routes["options"]) >= 2,
        "Incomplete win witnesses",
    )
    return dict(
        routes=test["routes"],
        walks=test["walks"],
        controls=controls["scenarios"],
        probe=probe,
        witnesses=proof,
        options=routes["options"],
    )


def side(folder, report, protocol, arm, pack, *, single=False):
    connected = bool(arm["tools"])
    verify(
        not connected or arm["tools"] == {"funatlas": sorted(Maker.toolset)},
        "Unexpected service list",
    )
    draft, prompt, initial, first = audit.snapshot(folder / "draft", protocol, arm, 1)
    events, revision, summary, last = audit.snapshot(folder / "final", protocol, arm, 2)
    verify(
        draft == events[: len(draft)] and first != last, "Missing first version or changed events"
    )
    game = folder / "final/game"
    assets = {row["path"]: row["sha256"] for row in protocol["assets"]}
    original = final = None
    if connected:
        original = audit.run(folder / "draft/player", first, pack, assets)
        final = audit.run(folder / "final/player", last, pack, assets)
    calls = audit.research(folder, events, connected, revision["time"], pack, original)
    alternative = None
    if final and final["outcome"] == "lost":
        alternative = read(report / "alternative.json")
        audit.alternative(final, alternative)
    successes = [r["tool"] for r in calls if r["success"]]
    build = build_record(game, successes)
    if connected:
        build["draft"] = (folder / "draft/game/index.html").read_text()
    description = read(report / "description.json")
    verify(description["sha256"] == last and description["draft"] == first, "Wrong decision report")
    if connected:
        verify(
            description["decision"]["step"] == original["branch"]["step"], "Missing draft decision"
        )
        verify(
            description["evidence"]
            and set(description["evidence"])
            <= {
                k
                for row in calls
                if row["tool"] == "inspect_evidence" and row["success"]
                for k in row["arguments"]["keys"]
            },
            "Uninspected example",
        )
    previews = [
        {k: e[k] for k in ("time", "arguments", "status")}
        for e in events
        if e["kind"] == "dynamicToolCall" and e["tool"] == "preview_game"
    ]
    verify(
        any(p["time"] < revision["time"] and p["status"] == "completed" for p in previews)
        and any(p["time"] >= revision["time"] and p["status"] == "completed" for p in previews),
        "Missing visual inspection",
    )
    record = dict(
        **description,
        authorSummary=summary,
        draftSummary=initial,
        discovery=activity(events),
        completion="completed",
        commandCount=sum(e["kind"] == "commandExecution" for e in events),
        messageHash=prompt["content_sha256"],
        reviewMessageHash=revision["content_sha256"],
        started=prompt["time"],
        revisionAt=revision["time"],
        calls=calls,
        previews=previews,
        draftRun=original,
        playthrough=final,
        alternative=alternative,
        nonzeroCommands=sum(
            bool(e["exit_code"]) for e in events if e["kind"] == "commandExecution"
        ),
        **(short_checks if single else qa)(report, game, first, last),
    )
    if single and connected:
        result = decision_check(folder, final, report / "decision-check.json")
        record["decisionCheck"] = result
        record["correction"] = result["summary"] + " " + result["correction"]
    return build, record


def pair(*, online=False, trial=TRIAL, records=RECORDS, single=False):
    prompts = QUICK if single else INPUT
    protocol = read(trial / "protocol.json")
    audit.inputs(protocol, prompts=prompts)
    pack = current_pack()
    builds, sides = [], []
    for name, arm in zip(SLOTS, protocol["arms"], strict=True):
        build, info = side(trial / name, records / name, protocol, arm, pack, single=single)
        builds.append(build)
        sides.append(info)
    verify(
        all(sides[0][key] == sides[1][key] for key in ("messageHash", "reviewMessageHash")),
        "Different author instructions",
    )
    verify(builds[0]["sha256"] != builds[1]["sha256"], "Duplicate games")
    experiment = EXPERIMENT + (" · One Round" if single else "")
    games = [dict(g, experiment=experiment) for g in metadata(builds)]
    key = pair_id(games)
    prompt = (prompts / "brief.txt").read_text()
    review = (prompts / "review.txt").read_text()
    shared = {row["path"]: row["sha256"] for row in protocol["assets"]}
    data = dict(
        diner=True,
        online=online,
        studio=online,
        original=games,
        originalId=key,
        model=protocol["common"]["model"],
        assets=shared,
        prompt=prompt,
        promptHash=protocol["instruction_sha256"],
        inputHash=protocol["input_sha256"],
        reviewPrompt=review,
        reviewHash=digest(review),
        sides=sides,
        protocol=protocol,
        displayCSS="" if single else (UI / "handheld.css").read_text(),
    )
    if single:
        data["single"] = True
    art = {name: "data:image/webp;base64," + b64(data) for name, _, data in web_art(diner=True)}
    return render(art, builds, review=data), {key: games}


def quick_pair(*, online=False):
    return pair(online=online, trial=QUICK / "trial", records=QUICK_RECORDS, single=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()
    html, _ = quick_pair() if args.quick else pair()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html)
    print(args.out.name, sha(args.out.read_bytes()))
