"""Offline protocol and flight checks. No model, native CLI, browser or database is invoked."""

import asyncio
import json
from copy import deepcopy
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from funatlas.flash import MODEL, Completion, Usage, request_digest
from scripts.studio.arena_host import CLI_CONFIG, EFFORT
from scripts.studio.arena_host import MODEL as AUTHOR
from scripts.studio.arena_run import THREAD
from scripts.studio.diner_run import BUDGET
from scripts.studio.game_player import Board
from scripts.studio.host import digest
from scripts.studio.isolation import manifest
from scripts.studio.trial4 import audit, domain, reviewer, study
from scripts.studio.trial4.choice import compare_draft


@pytest.mark.parametrize("state", ["ready", "failed", None])
def test_inventory_waits_for_the_native_thread_and_fails_closed(monkeypatch, tmp_path, state):
    events = []
    client = study.SkyMaker(None, tmp_path)

    async def check(self, treatment):
        return await self.send("mcpServerStatus/list", {})

    async def read(self):
        events.append(state)
        return {
            "method": "mcpServer/startupStatus/updated",
            "params": {"name": "funatlas", "status": state},
        }

    async def send(self, method, params, notify=False):
        events.append(method)

    monkeypatch.setattr(study.Maker, "check", check)
    monkeypatch.setattr(study.Maker, "read", read)
    monkeypatch.setattr(study.Maker, "send", send)
    if state == "failed":
        with pytest.raises(ValueError, match="did not start"):
            asyncio.run(client.check(True))
        assert events == ["failed"]
    else:
        asyncio.run(client.check(state is not None))
        assert events == (["ready"] if state else []) + ["mcpServerStatus/list"]


@pytest.fixture(scope="module")
def book():
    """A test-only flight graph with an upgrade that changes one final move."""
    cards = [
        dict(name=name, art=index, note="Short flight")
        for index, name in enumerate(("Glide", "Lift", "Rush", "Wind", "Air"))
    ]
    graph = {"cards": cards, "tips": ["Use a card."], "skies": {}}
    for seed in domain.SEEDS:
        nodes = {}
        for path in domain.paths():
            plays = path[:2] + path[3:]
            km = 4 * len(plays) + plays.count("2")
            km += int(seed == 1991 and plays.startswith("1"))
            km += int(len(path) == 6 and path[2] == "1" and plays.endswith("2"))
            fuel = min(9, 4 + plays.count("0"))
            choices = (
                []
                if len(path) == 6
                else [3, 4]
                if len(path) == 2
                else [0, 1, 2 if len(path) < 3 else 3 + int(path[2])]
            )
            nodes[path] = dict(km=km, fuel=fuel, cards=choices, tip=0)
        graph["skies"][str(seed)] = nodes
    return graph


def test_draft_match_uses_the_card_even_after_a_reorder(book):
    changed = deepcopy(book)
    slots = changed["skies"]["733"]
    for path, state in slots.items():
        if len(path) == 5 and path[2] == "1":
            state["cards"].reverse()
    domain.validate(changed)
    matched = compare_draft(changed, 733)
    assert matched.summary["matched"] == 243
    assert len(matched.alternatives) == 486
    assert matched.alternatives["000002"] == "001000"
    assert matched.alternatives["001000"] == "000002"
    assert matched.alternatives["000000"] == "001002"
    assert all(matched.alternatives[b] == a for a, b in matched.alternatives.items())


def test_draft_match_counts_plans_that_cannot_be_replayed(book):
    changed = deepcopy(book)
    # One ordinary card is only in the second hand for the final three flights.
    for path, state in changed["skies"]["733"].items():
        if 3 <= len(path) < 6 and path[2] == "1":
            state["cards"][0] = 2
    domain.validate(changed)
    matched = compare_draft(changed, 733)
    assert matched.summary["matched"] == 9 * 2**3
    assert matched.summary["unmatchedPerCard"] == 243 - 9 * 2**3
    assert "000000" not in matched.alternatives and "001000" not in matched.alternatives
    assert len(matched.alternatives) == 2 * matched.summary["matched"]
    assert compare_draft(changed, 1991).summary["matched"] == 243


def test_both_draft_cards_can_win_different_plans_at_the_same_opening(book):
    changed = deepcopy(book)
    nodes = changed["skies"]["733"]
    for path in ("000001", "001000"):
        nodes[path]["km"] = 22
    domain.validate(changed)
    summary = compare_draft(changed, 733).summary
    assert summary["openingsWithBothDirections"] == 1
    assert sum(summary[k] for k in ("firstOnly", "secondOnly", "both", "neither")) == 243
    opening = summary["openings"]["00"]
    assert opening["choices"] == ["Wind", "Air"]
    for result, outcome in (("firstOnly", [True, False]), ("secondOnly", [False, True])):
        flights = opening["witnesses"][result]
        assert [x["km"] >= 22 for x in flights] == outcome
        for row in flights:
            assert row["km"] == nodes[row["path"]]["km"]
            assert row["fuel"] == nodes[row["path"]]["fuel"]


def test_each_seed_enumerates_every_action_and_the_upgrade_changes_results(book):
    expected = domain.proof(book)
    assert expected["routes"]["733"] != expected["routes"]["1991"]
    for seed, proof in expected["routes"].items():
        assert proof["states"] == 733
        assert proof["terminal"] == 486 == proof["won"] + proof["lost"]
        assert sum(proof["firstIrreversible"].values()) == proof["lost"]
        assert proof["firstIrreversible"]["1"] == 0
        assert proof["upgradePositionsWithChangedEnding"] > 0
        assert len(proof["winningOpenings"]) == 3
        assert sum(proof["winningOpenings"]) == proof["won"]
        for key in ("win", "loss"):
            state = reviewer.position(book, int(seed), proof[key])
            assert state["phase"] == ("won" if key == "win" else "lost")
            assert not state["actions"] and state["left"] == 0


@pytest.mark.parametrize(
    "fault", ["unreachable", "free", "swap", "markup", "finish", "bool", "weather", "cosmetic"]
)
def test_reject_wrong_transition_and_hidden_choice(book, fault):
    chart = deepcopy(book)
    nodes = chart["skies"]["733"]
    if fault == "unreachable":
        del nodes["000"]
    elif fault == "free":
        nodes["000"]["fuel"] += 1
    elif fault == "swap":
        nodes["000"]["cards"][-1] = 4
    elif fault == "markup":
        chart["tips"][0] = "</script>"
    elif fault == "finish":
        nodes["22022"]["km"] = 22
    elif fault == "bool":
        nodes["00"]["km"] = True
    elif fault == "weather":
        chart["skies"]["1991"] = nodes
    else:
        for path in nodes:
            if len(path) == 6 and path[2] == "1":
                nodes[path]["km"] = nodes[path[:2] + "0" + path[3:]]["km"]
    with pytest.raises(ValueError):
        domain.validate(chart)


def test_replay_discloses_first_numerical_change_without_requiring_one(book):
    different = deepcopy(book)
    different["skies"]["733"]["000000"]["km"] = 22
    delta = audit.compare(book, different)
    assert delta["changedEndings"] == 1 and delta["path"] == "000000"
    assert delta["firstDifference"] == 6
    assert delta["left"]["km"] == 20 and delta["right"]["km"] == 22
    assert audit.compare(different, book)["path"] == delta["path"]
    same = audit.compare(book, {**book, "tips": ["New words"] * len(book["tips"])})
    assert same["changed"] == same["changedEndings"] == 0
    assert same["path"] == "000000" and same["firstDifference"] is None
    assert same["left"] == same["right"]
    convergent = deepcopy(book)
    convergent["skies"]["733"]["12"]["fuel"] += 1
    replay = audit.compare(book, convergent)
    assert replay["path"] == "120000" and replay["firstDifference"] == 2
    assert replay["changed"] == 1 and replay["changedEndings"] == 0
    assert replay["left"] == replay["right"]


def test_only_inspected_player_and_developer_sources_count_as_observations():
    channels = ("review", "discussion", "announcement", "wiki", "listing")
    pack = SimpleNamespace(
        notes={c: SimpleNamespace(source=c) for c in channels},
        sources={c: SimpleNamespace(channel=c) for c in channels},
    )
    all_keys = set(channels) | {"missing"}
    assert audit.checked_observations(pack, all_keys, all_keys) == set(channels[:3])
    assert not audit.checked_observations(pack, {"review", "wiki"}, {"discussion", "wiki"})


def test_json_never_breaks_out_of_the_viewer_and_game_code_is_absent(book):
    injection = "</script><script>window.unsafe=true</script> & <"
    body = domain.embedded({"text": injection})
    assert "<" not in body and json.loads(body)["text"] == injection
    sealed = domain.page(book)
    assert '<script src="route.js">' not in sealed
    assert 'id="data" type="application/json">' in sealed
    assert '<script src="route.js">' in domain.page()


@pytest.mark.parametrize("pair", domain.PAIRS)
def test_inputs_are_fresh_matched_and_attributed(tmp_path, pair):
    games = [tmp_path / n for n in ("first", "other")]
    prompts = [study.prepare(folder, pair) for folder in games]
    files = [manifest(folder) for folder in games]
    assert len(files[0]) == (6 if pair == "revision" else 5)
    common = {
        "isolated": True,
        "prior_threads": 0,
        "prior_turns": 0,
        "instructionSources": [],
        "limits": BUDGET,
        "model": AUTHOR,
        "reasoningEffort": EFFORT,
        "base_config_sha256": digest(CLI_CONFIG),
        "thread_request_sha256": digest(THREAD),
    }
    checks = [
        {"common": common, "tools": tools, "thread_sha256": digest(i)}
        for i, tools in enumerate([{}, {"funatlas": sorted(study.SkyMaker.toolset)}])
    ]
    edition = digest("test")
    protocol = study.protocol(pair, checks, prompts, files, edition)
    audit.inputs(protocol, pair, edition)
    with pytest.raises(ValueError, match="experiment"):
        audit.inputs({**protocol, "service_profile_sha256": "1" * 64}, pair, edition)
    bad = deepcopy(protocol)
    bad["materials"][0]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="art"):
        audit.inputs(bad, pair, edition)
    with pytest.raises(ValueError, match="Reused"):
        study.protocol(pair, [checks[0], checks[0]], prompts, files, edition)
    if pair == "revision":
        out = deepcopy(files[1])
        next(row for row in out if row["path"] == "route.js")["sha256"] = "0" * 64
        with pytest.raises(ValueError, match=r"route\.js"):
            study.check_output(out, files[0], keep_draft=True)
        study.check_output(out, files[0], keep_draft=False)


def scripted_flight(chart, path):
    """Use typed test actions and capture each input. This is not a playtest result."""
    steps = []
    requests = []
    pilot = reviewer.FlightReview()
    for i, digit in enumerate(path):
        before, after = path[:i], path[: i + 1]
        state = reviewer.position(chart, 733, before)
        following = reviewer.position(chart, 733, after)
        text, labels = reviewer.screen(chart, 733, before)
        controls = [dict(id=k, name=v) for k, v in zip(state["actions"], labels, strict=True)]
        board = Board(
            text=text + " | text outside policy",
            digest=reviewer.position_id(chart, 733, before),
            controls=controls,
            turn=i + 1,
            phase=state["phase"],
            stage=1,
        )

        def transport(stage, body, digit=digit):
            assert stage == "play"
            requests.append(body)
            return Completion(
                input_sha256=request_digest(body),
                requested_at=datetime.now(UTC),
                model=MODEL,
                fingerprint=None,
                finish="stop",
                ms=1,
                usage=Usage(prompt_tokens=1, completion_tokens=1),
                content=json.dumps(
                    {"pick": 8 if len(requests) == 1 else int(digit), "goal": "Test flight."}
                ),
            )

        move, receipts = pilot.choose(transport, board, steps)
        steps.append(
            dict(
                step=i + 1,
                turn=i + 1,
                stage=1,
                phase=state["phase"],
                legal=len(controls),
                screen=board.text,
                labels=labels,
                label=labels[move.pick],
                action=state["actions"][move.pick],
                before=board.digest,
                after=reviewer.position_id(chart, 733, after),
                goal=move.goal,
                receipts=receipts,
                result={k: following[k] for k in ("turn", "phase", "stage")},
            )
        )
    return steps, requests


def test_policy_prefix_and_replay_come_only_from_the_visible_past(book):
    steps, requests = scripted_flight(book, "001202")
    assert len(requests) == 7 and len(steps) == 6
    for i, body in enumerate(requests[1:]):
        messages = body["messages"]
        assert len(messages) == 2 * i + 2
        assert "text outside policy" not in str(messages)
        assert all(term not in str(messages) for term in ("witness", "winningOpenings", "receipts"))
        if i:
            assert messages[:-2] == requests[i]["messages"]
    audit.player_requests(book, steps, 733)
    steps[0]["goal"] = "Forged earlier observation"
    with pytest.raises(ValueError, match="play request"):
        audit.player_requests(book, steps, 733)


@pytest.mark.parametrize("path", ["000000", "221222"])
def test_check_all_forks_and_reject_unverified_screen_hashes(book, path):
    steps, _ = scripted_flight(book, path)
    decision = reviewer.decision_record(book, 733, steps)
    assert bool(decision["reason"] == "first_lost_chance") == bool(path == "000000")
    assert any(choice["witness"] for choice in decision["choices"])
    assert len(decision["choices"]) == steps[decision["step"] - 1]["legal"]
    for choice in decision["choices"]:
        if choice["witness"]:
            assert choice["witness"].startswith(decision["prefix"])
            assert reviewer.position(book, 733, choice["witness"])["phase"] == "won"
    steps[-1]["after"] = "0" * 64
    with pytest.raises(ValueError, match="transition"):
        reviewer.decision_record(book, 733, steps)


def test_player_cannot_inspect_an_unsealed_build(tmp_path, book):
    (tmp_path / "index.html").write_text(domain.page(book) + "\n<!-- changed -->")
    with pytest.raises(ValueError, match="renderer"):
        reviewer.FlightReview.inspect(tmp_path, 733, [], SimpleNamespace(phase="won"))


def test_unexpected_service_call_fails_even_without_success(tmp_path):
    event = {"kind": "mcpToolCall", "server": "funatlas", "tool": "consult_design", "error": True}
    with pytest.raises(ValueError, match="Unexpected MCP"):
        audit.research(tmp_path, [event], False, None, None, None)


def test_alternative_clicks_and_their_outcomes_must_replay(book, monkeypatch):
    from contextlib import contextmanager

    broken = False

    @contextmanager
    def independent_driver(_game, seed):
        path = ""

        def click(action):
            nonlocal path
            if action:
                path += str(int(action[-1]) - 1)
            state = reviewer.position(book, seed, path)
            text, labels = reviewer.screen(book, seed, path)
            return Board(
                text=text,
                digest="0" * 64 if broken and action else reviewer.position_id(book, seed, path),
                phase=state["phase"],
                stage=1,
                turn=state["turn"],
                controls=[
                    dict(id=k, name=v) for k, v in zip(state["actions"], labels, strict=True)
                ],
            )

        yield click

    monkeypatch.setattr(reviewer, "driver", independent_driver)
    steps, _ = scripted_flight(book, "000000")
    decision = reviewer.decision_record(book, 733, steps)
    branch = reviewer.checked_clicks(None, 733, book, steps, decision)
    assert len({choice["after"] for choice in decision["choices"]}) == len(decision["choices"])
    assert all(
        bool(choice.get("winEnd")) == bool(choice["winning"]) for choice in decision["choices"]
    )
    report = {
        "decision": decision,
        "seed": 733,
        "branch": branch,
        "reviewInput": reviewer.measured(decision, steps),
        "reviewQuestion": reviewer.FlightReview.question,
        "policyHash": reviewer.sha(reviewer.FlightReview.policy.encode()),
        "moves": steps,
        "outcome": "lost",
        "replayed": 6,
        "clicks": 6,
        "traceHash": digest(steps),
        "files": {"index.html": "0" * 64},
        "critique": {"answer": "It was the only legal choice."},
    }
    audit.recheck(book, steps, report)
    delivery = study.handoff(report)
    assert delivery["feedback"]["status"] == "withheld"
    assert "only legal choice" not in str(delivery)
    assert "controls" in delivery["observations"] and delivery["decision"] == decision
    altered = deepcopy(report)
    altered["decision"]["choices"][0]["winning"] += 1
    with pytest.raises(ValueError, match="Altered"):
        audit.recheck(book, steps, altered)
    broken = True
    with pytest.raises(ValueError, match=r"Replay changed|advertised state"):
        reviewer.checked_clicks(None, 733, book, steps, decision)


def test_maker_receipt_binds_public_note_and_route(tmp_path, book):
    from scripts.studio.arena_run import save
    from scripts.studio.arena_site import sha

    rules = b"// Test fixture only"
    (tmp_path / "route.js").write_bytes(rules)
    summary = "A public decision."
    (tmp_path / "summary.md").write_text(summary + "\n")
    save(tmp_path / "output.json", [{"path": "route.js", "size": len(rules), "sha256": sha(rules)}])
    save(tmp_path / "chart.json", book)
    save(tmp_path / "proof.json", {**domain.proof(book), "build": sha(domain.page(book).encode())})
    entry = [
        {"kind": "userMessage", "content_sha256": digest("same input")},
        {"kind": "dynamicToolCall", "tool": "preview_game", "status": "completed"},
        {"kind": "agentMessage", "message_sha256": digest(summary)},
    ]
    (tmp_path / "events.jsonl").write_text("".join(json.dumps(r) + "\n" for r in entry))
    actor = {"tools": {}, "thread_sha256": digest("ephemeral")}
    protocol = {"common": {}, "input_sha256": digest("prompt"), "materials": []}
    receipt = {
        **actor,
        "common": {},
        "status": "completed",
        "input_sha256": protocol["input_sha256"],
        "reported_input_sha256": entry[0]["content_sha256"],
        "calls": {r["kind"]: 1 for r in entry},
        "seconds": 3,
        "usage": {"outputTokens": 20},
        "inference_endpoints": {"chatgpt.com": 1},
    }
    save(tmp_path / "receipt.json", receipt)
    result, actual = audit.snapshot(tmp_path, protocol, actor, "draft")
    assert result["summary"] == summary and actual == entry
    (tmp_path / "route.js").write_bytes(rules + b"\n")
    with pytest.raises(ValueError, match="maker rules"):
        audit.snapshot(tmp_path, protocol, actor, "draft")
    (tmp_path / "route.js").write_bytes(rules)
    (tmp_path / "summary.md").write_text("Unsupported claim")
    with pytest.raises(ValueError, match="maker summary"):
        audit.snapshot(tmp_path, protocol, actor, "draft")


def test_browser_report_requires_real_coverage_and_retries(book):
    from scripts.studio.trial4 import release

    checks = domain.proof(book)
    # Different makers may deliver bit-identical games. Exercise both anyway.
    games = {
        (pair, "same", connected): checks for pair in domain.PAIRS for connected in (True, False)
    }
    routes = [
        dict(
            pair=pair,
            build=build,
            connected=connected,
            seed=seed,
            method=method,
            outcome=outcome,
            path=checks["routes"][str(seed)][outcome],
        )
        for pair, build, connected in games
        for seed in domain.SEEDS
        for method in ("keyboard", "mouse", "touch")
        for outcome in ("win", "loss")
    ]
    reference = {"onlineSHA": digest("version")}
    record = {
        **reference,
        "engine": "chromium",
        "viewports": list(release.VIEWS),
        "states": 733 * 8,
        "checks": 352,
        "droppedReceipt": True,
        "retryMatched": True,
        "successfulPosts": 3,
        "privateInboxRows": 2,
        "errors": [],
        "routes": routes,
    }
    release.validate_browser(record, "chromium", games, reference)
    for field, value in (
        ("onlineSHA", digest("another version")),
        ("routes", routes[1:]),
        ("retryMatched", False),
        ("privateInboxRows", 3),
        ("errors", ["browser exception"]),
        ("checks", 351),
        ("states", 733 * 8 - 1),
    ):
        with pytest.raises(ValueError):
            release.validate_browser({**record, field: value}, "chromium", games, reference)


def test_model_usage_totals_cover_each_play_and_advice_without_estimates():
    from scripts.studio.trial4.release import usage

    assert usage(
        [
            {"prompt_tokens": 201, "completion_tokens": 20, "cache_hits": 5},
            {
                "usage": {
                    "prompt_tokens": 350,
                    "completion_tokens": 10,
                    "prompt_cache_hit_tokens": 140,
                }
            },
        ]
    ) == {"completions": 2, "input": 551, "output": 30, "cacheHits": 145}
    with pytest.raises(ValueError, match="cache accounting"):
        usage([{"prompt_tokens": 11, "completion_tokens": 2, "cache_hits": 15}])


def test_clarifications_and_inspected_citations_remain_visible_in_totals():
    from scripts.studio.trial4.release import consultation_results

    def call(tool, **response):
        return {"tool": tool, "pass": "draft", "reply": {"structuredContent": response}}

    first = call(
        "consult_design",
        turn=1,
        status="proposal",
        grounding={"status": "cited"},
        references=[{"key": "one"}, {"key": "two"}],
        receipts=[{"stage": "answer"}],
    )
    follow_up = call(
        "consult_design",
        turn=2,
        status="clarify",
        grounding={"status": "uncited"},
        references=[],
        receipts=[
            {"stage": "feasibility", "discarded": {"problem": "Unspecified rule."}},
            {"stage": "feasibility"},
        ],
    )
    checked = call("inspect_evidence", records=[{"key": "one"}, {"key": "three"}])
    assert consultation_results([]) == []
    results = consultation_results([first, checked, follow_up])
    assert [r["response"] for r in results] == ["proposal", "clarify"]
    assert results[0]["cited"] == ["one", "two"] and results[0]["alsoInspected"] == ["one"]
    assert results[1]["alsoInspected"] == [] and results[1]["discardedDrafts"] == 1


def test_review_grant_is_bound_to_the_renderer_and_shared_assets(tmp_path, book):
    from scripts.studio.game_player import grant

    source = tmp_path / "sealed"
    source.mkdir()
    (source / "index.html").write_text(domain.page(book))
    game = tmp_path / "approved"
    files = grant(source, game, domain.INPUT / "assets")
    reviewer.FlightReview.approve(game, files, 733, 6)
    with pytest.raises(ValueError, match="configuration"):
        reviewer.FlightReview.approve(game, files, 733, 5)
    files["assets/sky.png"] = "0" * 64
    with pytest.raises(ValueError, match="flight materials"):
        reviewer.FlightReview.approve(game, files, 733, 6)


def test_shared_draft_preserves_every_icon_and_new_designs_measure_art_changes(book):
    from scripts.studio.trial4.release import art_comparison

    chart = deepcopy(book)
    for card, (name, art) in zip(chart["cards"], domain.ORIGINAL, strict=True):
        card.update(name=name, art=art)
    domain.check_artwork(chart)
    altered = deepcopy(chart)
    altered["cards"][2]["art"] = 3
    domain.validate(altered)
    with pytest.raises(ValueError, match="illustration"):
        domain.check_artwork(altered)
    report = art_comparison({"sides": [{"final": {"chart": s}} for s in (chart, altered)]})
    assert report["733"]["handsCompared"] == 247
    assert report["733"]["differentIllustrationPositions"] == 4
    assert domain.checker("revision") != domain.checker("creation")


def test_demo_uses_the_same_staged_sequence_regardless_of_treatment(book):
    from scripts.studio.trial4.promo import demonstration

    changed = deepcopy(book)
    changed["skies"]["733"]["000000"]["km"] = 22
    assert demonstration(book, changed) == demonstration(changed, book) == "000000"
