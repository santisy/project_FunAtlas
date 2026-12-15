"""Release checks for the matched two-turn study. Never infer use from tool availability."""

from collections import Counter
from pathlib import Path

from funatlas.encoder_assets import MODEL_REV
from funatlas.flash import MODEL
from funatlas.studio.billing import FINGERPRINT
from funatlas.studio.discovery import cite, describe
from funatlas.studio.engine import Advice
from funatlas.studio.indexing import edition_id
from funatlas.studio.lookup import SearchResult

from .arena_host import CONSULTATION
from .arena_site import DISCOVERY, FILES, read, sha, verified_assets
from .diner_run import BUDGET, INPUT, Maker, handoff, second_turn
from .host import digest, verify
from .revision import exchanges, lines, verified_run


def inputs(protocol, *, prompts=INPUT):
    common = protocol["common"]
    arms = protocol["arms"]
    verify(
        protocol["protocol"] == "two-pass-independent-makers/1" and protocol["order_randomized"],
        "Wrong study",
    )
    verify(
        common["limits"] == BUDGET
        and common["isolated"]
        and common["prior_threads"] == common["prior_turns"] == 0,
        "Different budget or history",
    )
    verify(protocol["approved_tool"] == CONSULTATION.strip(), "Wrong approval scope")
    verify(len(arms) == 2 and len({a["thread_sha256"] for a in arms}) == 2, "Reused context")
    verify(sum(bool(a["tools"]) for a in arms) == 1, "Require one connected maker")
    verify(protocol["review_sha256"] == digest(second_turn(prompts)), "Different revision prompt")
    verified_assets(protocol, INPUT, prompts=prompts)


def snapshot(folder, protocol, arm, turn):
    receipt = read(folder / "receipt.json")
    events = lines(folder / "events.jsonl")
    counts = Counter(e["kind"] for e in events)
    expected = protocol["input_sha256" if turn == 1 else "review_sha256"]
    verify(
        receipt["common"] == protocol["common"] and receipt["status"] == "completed",
        "Incomplete turn",
    )
    verify(receipt["input_sha256"] == expected, "Unexpected prompt")
    verify(
        receipt["tools"] == arm["tools"] and arm["thread_sha256"] == receipt["thread_sha256"],
        "Changed maker",
    )
    verify(
        receipt["seconds"] <= BUDGET["seconds"]
        and receipt["usage"]["outputTokens"] <= BUDGET["output_tokens"],
        "Over budget",
    )
    verify(
        counts == receipt["calls"] and counts["commandExecution"] <= BUDGET["command_calls"],
        "Incomplete event log",
    )
    messages = [e for e in events if e["kind"] == "userMessage"]
    verify(
        len(messages) == turn
        and messages[-1]["content_sha256"] == receipt["reported_input_sha256"],
        "Unmatched input",
    )
    summary = (folder / "summary.md").read_text().strip()
    verify(
        summary
        and any(
            e.get("message_sha256") == digest(summary) for e in events[events.index(messages[-1]) :]
        ),
        "Unrecorded maker summary",
    )
    output = {f["path"]: f for f in read(folder / "output.json")}
    verify(all(output[a["path"]] == a for a in protocol["assets"]), "Artwork changed")
    for name in FILES:
        verify(
            sha((folder / "game" / name).read_bytes()) == output[name]["sha256"],
            "Maker output changed",
        )
    return events, messages[-1], summary, output["index.html"]["sha256"]


def receipts(rows):
    verify(
        rows and all(r["model"] == MODEL and r["fingerprint"] == FINGERPRINT for r in rows),
        "Missing Flash receipt or provider changed",
    )
    verify(
        all(r["prompt_tokens"] > 0 and r["completion_tokens"] > 0 for r in rows),
        "Empty model response",
    )


def answer(body, pack):
    edition = edition_id(pack, MODEL_REV)
    reply = Advice.model_validate(body)
    verify(reply.edition == edition and reply.answer.strip(), "Missing advice for pinned edition")
    receipts(body["receipts"])
    verify({"understand", "answer"} <= {r.stage for r in reply.receipts}, "Incomplete consultation")
    cited = set()
    for ref, source in zip(reply.references, reply.sources, strict=True):
        verify(
            source == cite(pack, ref.key)
            and ref.key in reply.retrieved
            and (
                ref.excerpt == source.statement
                if reply.citation_mode == "record"
                else ref.excerpt in source.statement
            ),
            "Unsupported citation",
        )
        cited.add(ref.key)
    return cited


def research(folder, events, enabled, revision_at, pack, draft=None):
    for e in events:
        if e["kind"] != "mcpToolCall":
            continue
        if e["server"] == "codex" and e["tool"] in DISCOVERY:
            continue
        verify(
            enabled and e["server"] == "funatlas" and e["tool"] in Maker.toolset,
            "Unexpected service",
        )
    calls = exchanges(folder, events)
    if not enabled:
        verify(not calls, "Contaminated control")
        return calls
    before, after = [], []
    cited, checked = set(), set()
    received = False
    for row in calls:
        verify(row["success"], "Failed FunAtlas call")
        body = row["reply"]["structuredContent"]
        if row["tool"] == "consult_design":
            refs = answer(body, pack)
            if row["time"] < revision_at:
                cited.update(refs)
                before.append(body)
            else:
                verify(received, "Maker consulted before receiving the playtest")
                detail = " ".join(str(v) for v in row["arguments"].values()).lower()
                verify(
                    draft and f"step {draft['branch']['step']}" in detail,
                    "Missing challenge to observed branch",
                )
                after.append(body)
        elif row["tool"] == "inspect_evidence":
            args = row["arguments"]
            verify(
                args["edition"] == edition_id(pack, MODEL_REV)
                and body == describe(pack, **args).model_dump(mode="json"),
                "Wrong source record",
            )
            if row["time"] < revision_at:
                checked.update(args["keys"])
        elif row["tool"] == "find_examples":
            result = SearchResult.model_validate(body)
            verify(result.edition == edition_id(pack, MODEL_REV), "Unpinned evidence")
            verify(result.results or result.related, "Unresolved empty search")
            for item in result.results:
                verify(cite(pack, item.key) == item, "Changed search hit")
        elif row["tool"] == "playtest_report":
            verify(
                row["time"] >= revision_at and draft and body == handoff(draft),
                "Missing or wrong handoff",
            )
            received = True
    verify(
        len(before) >= 2 and [r["turn"] for r in before[:2]] == [1, 2],
        "Need a dialogue before authoring",
    )
    verify(before[1]["revision"] and before[1]["answer"] != before[0]["answer"], "Repeated answer")
    verify(
        any(k in pack.notes for k in cited & checked),
        "Missing inspected evidence beyond store leads",
    )
    verify(received and after, "Missing post-playtest consultation")
    return calls


def run(folder: Path, game_sha, pack, assets):
    result = verified_run(folder, game_sha)
    info = read(folder / "delivery.json")
    verify(
        info["report_sha256"] == digest(result)
        and info["request"]["build"] == game_sha
        and info["traceHash"] == result["traceHash"],
        "Changed delivery",
    )
    verify(
        result["outcome"] in {"won", "lost"}
        and result["moves"][-1]["result"]["phase"] == result["outcome"],
        "Run did not finish",
    )
    verify(info["returned_moves"] == info["replayed"] == result["clicks"], "Partial delivery")
    verify(result["files"] == {**assets, "index.html": game_sha}, "Different playtest materials")
    verify(
        result["branch"]
        and result["branch"]["alternative"]["after"] != result["branch"]["observed"]["after"],
        "Inconclusive alternative click",
    )
    answer(result["critique"], pack)
    for step in lines(folder / "clicks.jsonl"):
        for r in step["receipts"]:
            verify(
                r["model"] == MODEL and r["fingerprint"] == FINGERPRINT and r["finish"] == "stop",
                "Unverified action policy",
            )
    return result


def alternative(run, other):
    verify(
        other["status"] == "found"
        and other["sha256"] == run["files"]["index.html"]
        and other["traceHash"] == run["traceHash"]
        and other["seed"] == run["seed"],
        "Different branch source",
    )
    verify(
        other["outcome"] == "won"
        and other["clicks"] == len(other["moves"])
        and other["moves"][-1]["after"] == other["endDigest"],
        "Incomplete alternative",
    )
    rows = other["rows"]
    step = other["step"]
    verify(
        [row["step"] for row in rows] == list(range(run["clicks"], step - 1, -1)) and step >= 1,
        "Incomplete backwards search",
    )
    verify(other["checked"] == sum(row["checked"] for row in rows), "Incorrect count")
    for row in rows:
        source = run["moves"][row["step"] - 1]
        verify(
            row["played"] == source["action"]
            and len(set(row["alternatives"])) == source["legal"] - 1
            and row["played"] not in row["alternatives"],
            "Missing alternative",
        )
    verify([row["action"] for row in other["moves"]] == other["solution"], "Changed solution")
    verify(other["solution"][step - 1] in rows[-1]["alternatives"], "No divergence")
    previous = run["moves"][0]["before"]
    for i, row in enumerate(other["moves"], 1):
        verify(row["step"] == i and row["before"] == previous, "Broken replay")
        if i < step:
            source = run["moves"][i - 1]
            verify(
                row["action"] == source["action"] and row["after"] == source["after"],
                "Changed prefix",
            )
        previous = row["after"]
