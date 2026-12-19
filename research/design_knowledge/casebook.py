"""Resolve curated evidence for inspection. No rankings, generated answers or serving changes."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import UTC, datetime
from urllib.parse import urlparse

from .audit import HERE, REVISION, library, report, require
from .passages import anchors, grade

ROLES = {
    "review": "player",
    "discussion": "player",
    "wiki": "rule",
    "announcement": "announcement",
}


def note_record(pack, key):
    note = pack.notes[key]
    source = pack.sources[note.source]
    app = pack.apps[key]
    link = source.link(app) if source.channel == "discussion" else None
    attribution = None
    if source.channel == "announcement":
        require(source.gid is not None, "Announcement without source")
        link = f"https://store.steampowered.com/news/app/{app}/view/{source.gid}"
    elif source.wiki:
        link = str(source.wiki.url)
        attribution = " ".join(
            [source.wiki.credit, source.wiki.changes, str(source.wiki.license_url)]
        )
    return dict(
        id=key,
        title=pack.catalog[app].title,
        role=ROLES[source.channel],
        app=app,
        scope=f"{source.channel.title()} • {datetime.fromtimestamp(source.created, UTC).date()}",
        claim=note.statement,
        limit=note.limit,
        url=link,
        attribution=attribution,
        locator=key,
        document=source.sha256,
        span=note.span.model_dump(),
        edition=REVISION,
    )


def external(rows):
    records = {}
    allowed = {"developer", "guidance", "study", "announcement"}
    for item in rows:
        require(
            set(item) == {"id", "title", "role", "scope", "claim", "limit", "url", "locator"},
            "Bad reference fields",
        )
        require(all(isinstance(i, str) and i.strip() for i in item.values()), "Empty source field")
        require(item["role"] in allowed, "Reference cannot supply a player or outcome")
        u = urlparse(item["url"])
        require(u.scheme == "https" and u.hostname and "@" not in u.netloc, "Invalid source link")
        key = item["id"]
        require(key not in records, "Duplicate external reference")
        records[key] = item
    return records


def join(decision, records, withheld=frozenset()):
    """Drop synthesis on a disputed reference. Never join testimonies into a new witness."""
    require(
        set(decision)
        == {"sources", "id", "question", "distinction", "hypothesis", "check", "missing", "title"},
        "Unreviewed decision fields",
    )
    identifiers = decision["sources"]
    require(
        len(identifiers) >= 2 and len(identifiers) == len(set(identifiers)),
        "Repeated or missing source",
    )
    require(all(key in records for key in identifiers), "Unknown evidence")
    disputed = sorted(set(identifiers) & withheld)
    evidence = [records[k] for k in identifiers if k not in withheld]
    hypothesis = None
    if not disputed:
        hypothesis = dict(
            distinction=decision["distinction"],
            proposal=decision["hypothesis"],
            check=decision["check"],
            depends_on=identifiers,
        )
    return dict(
        id=decision["id"],
        title=decision["title"],
        question=decision["question"],
        evidence=evidence,
        withheld=disputed,
        hypothesis=hypothesis,
        unresolved=decision["missing"] if not disputed else None,
        measured_effect_in_target_game=None,
    )


def build(pack, withheld=frozenset()):
    require(
        report(pack) == json.loads((HERE / "counts.json").read_bytes()), "Unverified snapshot audit"
    )
    readings = grade(pack)
    refs = anchors(pack, readings)
    records = external(json.loads((HERE / "references.json").read_bytes()))
    decisions = json.loads((HERE / "decisions.json").read_bytes())
    require(len({d["id"] for d in decisions}) == len(decisions), "Duplicate case")
    require(not set(records).intersection(pack.notes), "External source shadows a bundled note")
    keys = set(refs) | {s for case in decisions for s in case["sources"] if s not in records}
    for key in sorted(keys):
        require(key in pack.notes, "Unknown note")
        row = note_record(pack, key)
        if key in refs:
            ref = refs[key]
            role = ref["role"]
            row["addition"] = dict(
                role=role,
                claim=readings[key][3] if role == "rationale" else ref["detail"],
                scope=ref["edition"],
                retention=readings[key][2],
                anchor=ref,
                measured_effect=None,
            )
        records[key] = row
    require(withheld <= set(records), "Cannot withhold an unknown source")
    return dict(
        snapshot=REVISION,
        decision_examples=[join(d, records, withheld) for d in decisions],
        source_comparison=[records[key] for key in refs if key not in withheld],
        coverage=dict(Counter(v["role"] for k, v in records.items() if k not in withheld)),
        caution="Curated development examples. An intention, reaction and measured outcome are different claims.",
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--case", help="Show one development example by ID")
    cli.add_argument(
        "--withhold",
        action="append",
        default=[],
        help="Suppress a disputed evidence key and dependent hypotheses",
    )
    args = cli.parse_args()
    data = build(library(), frozenset(args.withhold))
    if args.case:
        choices = {c["id"]: c for c in data["decision_examples"]}
        if args.case not in choices:
            cli.error("Choose one of " + ", ".join(choices))
        data = choices[args.case]
    print(json.dumps(data, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
