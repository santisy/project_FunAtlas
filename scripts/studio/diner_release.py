"""Export a checked v0.3 study, source and dataset. No live model or browser needed at export."""

import argparse
from pathlib import Path

from funatlas.encoder_assets import MODEL_REV
from funatlas.studio.depth import current_pack
from funatlas.studio.engine import transfer_question
from funatlas.studio.indexing import edition_id

from .arena_site import read, sha
from .diner_audit import answer
from .diner_questions import validate as opening_questions
from .diner_rules import SESSIONS
from .diner_rules import validate as review_proposals
from .diner_site import INPUT, RECORDS, TRIAL, pair
from .host import verify
from .package import archive, dataset, manifest, sources
from .revision import lines

VERSION = "FunAtlas-v0.3"
OFFLINE = VERSION + "-Midnight-Noodle-Club.html"


def browser_proof(result, online, offline, study, *, trial=TRIAL, records=RECORDS):
    verify(
        result["online_sha256"] == sha(online.encode())
        and result["offline_sha256"] == sha(offline.encode()),
        "Browser results belong to a different viewer",
    )
    verify(
        result["database_rows"] == 2 and result["pair"] == study and not result["errors"],
        "Failed ballot",
    )
    screens = result["views"]
    verify(
        [(v["width"], v["offline"], v["posts"]) for v in screens]
        == [(1366, False, 2), (390, False, 1), (320, False, 0), (1280, True, 0)],
        "Unexpected ballot traffic",
    )
    verify(
        all(v["restored"] == ["opening-final", "studio-final"] for v in screens[:2]),
        "Missing Studio restoration",
    )
    linked = next(p for p in trial.glob("slot-*") if (p / "draft/player").exists())
    lengths = [read(linked / f"{v}/player/report.json")["clicks"] for v in ("draft", "final")]
    if read(linked / "final/player/report.json")["outcome"] == "lost":
        lengths.append(read(records / linked.name / "alternative.json")["clicks"])
    verify(screens[0]["replay"] == screens[3]["replay"] == lengths, "Missing viewer replays")
    verify(
        screens[-1]["images"] == 0 and all(v["bothReadyMs"] > 0 for v in screens),
        "Viewer resources",
    )


def check():
    offline, a = pair()
    online, b = pair(online=True)
    verify(a == b and len(a) == 1, "Different offline comparison")
    for name in ("chromium", "webkit"):
        result = read(RECORDS / "browser" / (name + ".json"))
        verify(result["engine"] == name, "Unexpected engine")
        browser_proof(result, online, offline, next(iter(a)))
    deployment = read(RECORDS / "verification.json")["loopback"]
    verify(
        deployment["root_sha256"] == sha(online.encode())
        and deployment["studio_js_sha256"]
        == sha((Path(__file__).with_name("workbench") / "app.js").read_bytes()),
        "Different loopback release",
    )
    pack = current_pack()
    edition = edition_id(pack, MODEL_REV)
    for name in ("retrieval", "search-replay", "recheck", "transfer"):
        verify(read(RECORDS / (name + ".json"))["edition"] == edition, "Wrong evidence edition")
    recheck = read(RECORDS / "recheck.json")
    verify(
        recheck["call"]
        in [
            event.get("reply_sha256")
            for file in TRIAL.glob("slot-*/final/events.jsonl")
            for event in lines(file)
        ],
        "Unlinked retrieval replay",
    )
    answer(recheck["new_answer"], pack)
    for tryout in ["dialogue", "record", "final"]:
        rows = read(RECORDS / f"opening-{tryout}.json")
        opening_questions(rows, pack)
        if tryout != "dialogue":
            verify(all(row["response"]["citation_mode"] == "record" for row in rows), "Wrong mode")
        if tryout == "final":
            verify(
                rows[1]["response"]["payment"]
                == {
                    "after_a": 2,
                    "after_b": 0,
                    "max_unrelated_spend": 0,
                    "first_blocking_spend": 1,
                },
                "Wrong payment sequence",
            )
    transfer = read(RECORDS / "transfer.json")
    verify(
        transfer["questions_sha256"] == sha((INPUT / "depth/transfer.tsv").read_bytes()),
        "Different transfer questions",
    )
    old = read(RECORDS / "studio-dialogue.json")
    review_proposals(read(RECORDS / "rule-review.json"))
    for label in (*SESSIONS, "game-only", "final"):
        session = read(RECORDS / f"studio-{label}.json")
        verify(
            old["sample"] == session["sample"] and session["pinned"] == old["pinned"],
            "Unmatched web conversations",
        )
        verify(
            not session["errors"] and session["restored"] == len(session["turns"]) == 2,
            "Incomplete web session",
        )
        for i, body in enumerate(session["turns"], 1):
            answer(body, pack)
            verify(
                body["turn"] == i and session["pinned"] in body["retrieved"],
                "Missing pin or dialogue history",
            )
            if label == "final":
                verify(
                    body["transfer_questions"]
                    and body["citation_mode"] == "record"
                    and body["references"]
                    and all(transfer_question(r["connection"]) for r in body["references"]),
                    "Missing transfer question",
                )
    return offline


def release(out):
    html = check()
    out.mkdir(parents=True, exist_ok=False)
    archive(out, "source", sources(), version=VERSION)
    archive(out, "data", dataset(current=True), version=VERSION)
    (out / OFFLINE).write_text(html)
    (out / (VERSION + "-technical-report.md")).write_bytes((RECORDS / "report.md").read_bytes())
    (out / (VERSION + "-art-prompts.md")).write_bytes((INPUT / "art-prompts.md").read_bytes())
    sums = manifest({item.name: item.read_bytes() for item in out.iterdir()})
    (out / (VERSION + "-SHA256SUMS.txt")).write_bytes(sums)
    print(sums.decode(), end="")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", required=True, type=Path)
    release(cli.parse_args().out)
