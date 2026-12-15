"""Reconcile denominators, published texts, masked grades and token costs offline."""

import argparse
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path

from funatlas.studio.catalog import BUNDLE, listings
from funatlas.studio.pack import load, rows
from funatlas.studio.records import Reading
from funatlas.studio.sources import Batch

from .bindings import verify_receipt
from .discover import BATCH, MAX_PAGES, PAGE, PROTOCOL, TAG
from .meter import CEILING, FINGERPRINT, SCALE, charged
from .quality import derive
from .release import INFERENCE, RESULTS, by_label, dump, replay

FRAME = Path("eval/v02/discovery")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def census(pack):
    info = json.loads((FRAME / "receipt.json").read_bytes())
    private = json.loads((RESULTS / "private-ledger.json").read_bytes())
    rules = {k: v.scan for k, v in pack.topics.items()}
    require(
        sha256(json.dumps(rules, sort_keys=True).encode()).hexdigest() == private["scan_rules"],
        "New locator rules",
    )
    stamp = datetime.fromisoformat(info.pop("started"))
    require(
        info
        == dict(
            protocol=PROTOCOL,
            country="US",
            language="english",
            tag=TAG,
            page=PAGE,
            batch=BATCH,
            patterns=private["original_topics"],
        ),
        "Different discovery strategy",
    )
    pages = list(map(json.loads, (FRAME / "search.jsonl").read_bytes().splitlines()))
    require(0 < len(pages) <= MAX_PAGES, "Page limit")
    slots = []
    for i, page in enumerate(pages):
        require(
            page["start"] == i * PAGE
            and len(page["ids"]) + page["nonapp"] <= PAGE
            and stamp <= datetime.fromisoformat(page["fetched"]),
            "Unexpected page",
        )
        slots.extend(page["ids"])
    require(
        len(pages) == min(MAX_PAGES, (pages[0]["total"] + PAGE - 1) // PAGE), "Incomplete page set"
    )
    catalog = listings()
    require(list(catalog) == list(dict.fromkeys(slots)), "Discovery and catalog disagree")
    exclusions = Counter()
    for g in catalog.values():
        if g.status == "released":
            require(
                TAG in g.tags[:20] and g.release <= stamp.timestamp(), "Release or tag mismatch"
            )
        elif g.status == "unreleased":
            exclusions[
                "no_date"
                if not g.release
                else "future"
                if g.release > stamp.timestamp()
                else "other_unreleased"
            ] += 1
        else:
            exclusions[g.status] += 1
    facets = {
        name: sum(k in g.tags for g in pack.catalog.values()) for k, name in pack.facets.items()
    }
    return dict(
        search_pages=len(pages),
        reported_total=pages[0]["total"],
        app_slots=len(slots),
        non_apps=sum(p["nonapp"] for p in pages),
        duplicates=len(slots) - len(catalog),
        distinct=len(catalog),
        excluded=dict(exclusions),
        released=len(pack.catalog),
        placeholder_titles=sum(g.title == f"Steam App {g.app}" for g in pack.catalog.values()),
        cue_apps=sum(bool(g.cues) for g in pack.catalog.values()),
        facets=facets,
    )


def workload(replies):
    def total(group):
        return dict(
            requests=len(group),
            finish=dict(sorted(Counter(r.finish for r in group).items())),
            prompt_tokens=sum(r.usage.prompt_tokens for r in group),
            cache_hits=sum(r.usage.prompt_cache_hit_tokens for r in group),
            completion_tokens=sum(r.usage.completion_tokens for r in group),
            peak_cny=sum(charged(r) for r in group) / SCALE,
        )

    all_calls = list(replies.values())
    for r in all_calls:
        require(
            r.requested_at.tzinfo and r.fingerprint == FINGERPRINT, "Deployment or timezone changed"
        )
        t = r.requested_at.astimezone(timezone(timedelta(hours=8)))
        require(
            t.weekday() < 5 and (9 <= t.hour < 12 or 14 <= t.hour < 18),
            "Peak estimate needs a different rate",
        )
    result = {
        "all": total(all_calls),
        "model": all_calls[0].model,
        "fingerprint": FINGERPRINT,
        "first_utc": min(r.requested_at for r in all_calls).isoformat(),
        "last_utc": max(r.requested_at for r in all_calls).isoformat(),
        "cap_cny": CEILING / SCALE,
    }
    require(sum(charged(r) for r in all_calls) <= CEILING, "Over budget")
    for kind in ["extract", "judge", "gate", "route", "concern"]:
        group = [r for k, r in replies.items() if kind in k.split("-")]
        result[kind] = total(group)
    require(
        sum(
            g["requests"]
            for g in (result[k] for k in ["extract", "judge", "gate", "route", "concern"])
        )
        == len(all_calls),
        "Unexpected receipt class",
    )
    return result


def coverage(pack):
    batches = list(rows(BUNDLE / "batches.jsonl", Batch))
    editorial = list(rows(BUNDLE / "readings.jsonl", Reading))
    rechecks = list(map(json.loads, (RESULTS / "recheck.jsonl").read_bytes().splitlines()))
    require(
        all(len({pack.notes[k].source for k in item["keys"]}) == 1 for item in rechecks),
        "Unrelated recheck grouping",
    )
    refs = {k for s in pack.studies.values() for k in s.support + s.counter}
    cards = set(pack.candidates)
    focus = set(pack.anchors)
    topics = {}
    for topic in pack.topics:
        notes = [n for n in pack.notes.values() if topic in n.topics]
        leads = [lead for lead in pack.proposals.values() if lead.topic == topic]
        topics[topic] = dict(
            catalog_cues=sum(topic in g.cues for g in pack.catalog.values()),
            leads=len(leads),
            lead_apps=len({lead.app for lead in leads}),
            focus_apps=len({pack.apps[n.key] for n in notes}),
            changes=sum(n.kind == "change" for n in notes),
            player_notes=sum(n.kind != "change" for n in notes),
            studies=sum(topic in s.topics for s in pack.studies.values()),
        )
    volumes = {}
    for n, band in enumerate(("under_25", "25_to_249", "250_to_2499", "2500_or_more")):
        games = {g.app for g in pack.catalog.values() if g.band == n}
        volumes[band] = dict(
            catalog=len(games), screened_apps=len(games & cards), focus=len(games & focus)
        )
    return dict(
        **pack.stats(),
        evidence_apps=len(cards | focus),
        overlap=len(cards & focus),
        catalog_only=len(set(pack.catalog) - cards - focus),
        depth_by_review_count=volumes,
        source_batches=len(batches),
        received=sum(b.received for b in batches),
        rejected=dict(sum((Counter(b.rejected) for b in batches), Counter())),
        retained_by_stream=dict(
            sorted(
                Counter(
                    s.language if s.channel == "review" else s.channel
                    for s in pack.sources.values()
                ).items()
            )
        ),
        notes_by_kind=dict(sorted(Counter(n.kind for n in pack.notes.values()).items())),
        cited_source_versions=len({n.source for n in pack.notes.values()}),
        distinct_notes_in_studies=len(refs),
        distinct_games_in_studies=len({pack.apps[k] for k in refs}),
        new_fetch_checks=len(rechecks),
        new_fetch_marks=dict(Counter(k["status"] for k in rechecks for _ in k["keys"])),
        editorial_exclusions=dict(Counter(r.exclude for r in editorial if r.exclude)),
        topic_edits=sum(bool(r.retag) for r in editorial),
        role_edits=sum(bool(r.role) for r in editorial),
        by_topic=topics,
    )


def reconcile():
    pack = load()
    verify_receipt(pack, json.loads((RESULTS / "ingestion.json").read_bytes()))
    raw, report = replay(INFERENCE)
    require(dump(raw) == (BUNDLE / "proposals.jsonl").read_text(), "Proposal replay mismatch")
    require(
        report == json.loads((RESULTS / "screening.json").read_bytes()), "Screening report mismatch"
    )
    gates, quality = derive(INFERENCE)
    require(dump(gates) == (BUNDLE / "gate.jsonl").read_text(), "Quality gate mismatch")
    require(quality == json.loads((RESULTS / "quality.json").read_bytes()), "Masked audit mismatch")
    return dict(
        dataset=pack.revision,
        discovery=census(pack),
        usage=workload(by_label(INFERENCE)),
        coverage=coverage(pack),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    result = reconcile()
    out = RESULTS / "audit.json"
    if args.write:
        out.write_text(json.dumps(result, indent=2) + "\n")
    else:
        require(result == json.loads(out.read_bytes()), "Audit changed")
    print(json.dumps({"dataset": result["dataset"], **result["usage"]["all"]}))
