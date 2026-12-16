"""Replay the historical Steam capture and its frozen passage queue offline."""

import argparse
import csv
import io
import json
import os
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from hashlib import sha256
from statistics import median

from funatlas.studio.reader import no_duplicates
from scripts.studio.field import older_capture as capture
from scripts.studio.field import pagination_frame as pagination
from scripts.studio.field import passage_index as index
from scripts.studio.field.passage_report import require

from . import older_queue as queue

BASELINE = pagination.DEST / "review-loss.tsv"
BASELINE_SHA256 = "b0482004da964c09e86bf5d03a306ea88874f0dd30ed86f67501c3775510833c"
EXPECTED = dict(games=7300, received=597497, invalid=984, overlap=50835, captured=545678)
PUBLIC = pagination.DEST / "capture-depth.json"


def _baseline():
    """Bind every historical denominator to both public tables, including zero-stream games."""
    raw = BASELINE.read_bytes()
    require(sha256(raw).hexdigest() == BASELINE_SHA256, "Changed review-loss table")
    games = pagination._games()
    rows = {}
    totals = Counter()
    for row in csv.DictReader(io.StringIO(raw.decode()), delimiter="\t"):
        app = int(row["app"])
        require(app in games and app not in rows, "Unknown or duplicate game")
        game = games[app]
        old = {k: int(row[k]) for k in ("received", "invalid", "overlap", "captured")}
        require(
            min(old.values()) >= 0
            and old["received"] == old["invalid"] + old["overlap"] + old["captured"]
            and old["captured"] == game["captured_docs"] >= game["unchanged_docs"] >= 0
            and int(row["retained"]) == game["retained_docs"]
            and row["genre"] == game["genre"]
            and row["plan"] == game["plan"],
            "Mismatched game or previous review counts",
        )
        totals.update(games=1, **old)
        rows[app] = dict(
            app=app,
            genre=game["genre"],
            plan=game["plan"],
            **{f"previous_{k}": v for k, v in old.items()},
            previous_unchanged=game["unchanged_docs"],
        )
    require(rows.keys() == games.keys() and dict(totals) == EXPECTED, "Wrong baseline totals")
    return rows


@dataclass(repr=False)
class Mask:
    """All valid observations of a single app, across languages and filters."""

    first: dict[bytes, bytes] = field(default_factory=dict)
    bodies: set[bytes] = field(default_factory=set)

    def observe(self, row, counts):
        identity, body = bytes.fromhex(row["dedup"]), bytes.fromhex(row["sha256"])
        # Reserve both even for a collision. One edited ID can introduce another body,
        # and a copied body can introduce another ID.
        previous = self.first.get(identity)
        repeated_body = body in self.bodies
        self.first.setdefault(identity, body)
        self.bodies.add(body)
        if previous is not None:
            counts["duplicate_id"] += 1
            counts["changed_id"] += previous != body
        elif repeated_body:
            counts["body_match"] += 1
        else:
            counts["added"] += 1
            counts["added_edited" if row["created"] != row["updated"] else "added_unchanged"] += 1
            return True
        return False


def _history(base):
    """Check the original index selection, then recover IDs lost to body de-duplication."""
    app = base["app"]
    folder = pagination.archive_path(app)
    digests = []
    indexed = {row["sha256"] for row, _ in index._reviews(folder.parent, app, digests)}
    mask, stats = Mask(), Counter()
    accepted = set()
    for name, expected in zip(index.streams_for(folder), digests, strict=True):
        if name == "patch":
            continue
        path = folder / f"{name}.json"
        queue._check_target(path, private=True)
        raw = path.read_bytes()
        require(sha256(raw).hexdigest() == expected, "Historical page changed during replay")
        page = json.loads(raw, object_pairs_hook=no_duplicates)
        stats.update(received=page["received"], invalid=sum(page["rejected"].values()))
        for row in page["records"]:
            require(
                row["channel"] == "review"
                and row["language"] == index.LANGUAGES[name.split("-")[0]]
                and re.fullmatch("[0-9a-f]{64}", row["dedup"])
                and row["sha256"] == index.digest(row["text"]),
                "Invalid historical review",
            )
            if mask.observe(row, stats):
                accepted.add(row["sha256"])
    require(
        accepted == indexed
        and len(indexed) == stats["added"] == base["previous_captured"]
        and stats["added_unchanged"] == base["previous_unchanged"]
        and stats["received"] == base["previous_received"]
        and stats["invalid"] == base["previous_invalid"]
        and stats["duplicate_id"] + stats["body_match"] == base["previous_overlap"],
        "Historical mask disagrees with the index or review-loss counts",
    )
    return mask


def _collect(baseline, streams, entries, receipt):
    """Reopen every page in stream order and join queued passages by their private locators."""
    remaining = Counter(s.app for s in streams)
    require(len({(s.app, s.language) for s in streams}) == len(streams), "Repeated stream")
    masks, counts = {}, defaultdict(Counter)
    pages = sha256()
    item = next(entries, None)
    for ordinal, stream in enumerate(streams, 1):
        app = stream.app
        require(
            stream.ordinal == ordinal
            and app in baseline
            and stream.genre == baseline[app]["genre"],
            "Invalid stream order or cohort",
        )
        if app not in masks:
            masks[app] = _history(baseline[app])
        c = counts[app]
        c["streams"] += 1
        for n, page, checksum in queue._pages(stream):
            pages.update(checksum.encode("ascii"))
            c.update(pages=1, received=page["received"], invalid=sum(page["rejected"].values()))
            for pos, row in enumerate(page["records"], 1):
                added = masks[app].observe(row, c)
                if item is None or item["locator"] != dict(
                    ordinal=ordinal, page=n, record=pos, page_sha256=checksum
                ):
                    continue
                require(
                    added
                    and row["created"] == row["updated"]
                    and item["app"] == app
                    and item["source"]["sha256"] == row["sha256"]
                    and item["rank"] == c["eligible"] + 1,
                    "Queued review outside the unchanged additions",
                )
                c["eligible"] += 1
                item = next(entries, None)
        remaining[app] -= 1
        if not remaining[app]:
            del masks[app]
    require(item is None, "Queue locator missing or out of order")
    require(pages.hexdigest() == receipt["pages_sha256"], "Changed capture pages")
    return counts


def _row(base, c):
    fields = (
        "streams",
        "pages",
        "received",
        "invalid",
        "duplicate_id",
        "changed_id",
        "body_match",
        "added",
        "added_edited",
        "added_unchanged",
        "eligible",
    )
    overlap = c["duplicate_id"] + c["body_match"]
    require(
        all(type(c[k]) is int and c[k] >= 0 for k in fields)
        and c["streams"] <= len(index.LANGUAGES)
        and c["streams"] <= c["pages"] <= capture.MAX_PAGES * c["streams"]
        and c["received"] <= pagination.SIZE * c["pages"]
        and c["received"] == c["invalid"] + overlap + c["added"]
        and c["changed_id"] <= c["duplicate_id"]
        and c["added"] == c["added_edited"] + c["added_unchanged"]
        and c["eligible"] <= c["added_unchanged"],
        "Unreconciled capture counts",
    )
    return dict(
        **base,
        **{k: c[k] for k in fields},
        cumulative_received=base["previous_received"] + c["received"],
        cumulative_invalid=base["previous_invalid"] + c["invalid"],
        cumulative_overlap=base["previous_overlap"] + overlap,
        cumulative_captured=base["previous_captured"] + c["added"],
        cumulative_unchanged=base["previous_unchanged"] + c["added_unchanged"],
    )


def _group(rows):
    sums = Counter()
    for row in rows:
        sums.update({k: v for k, v in row.items() if k not in ("app", "genre", "plan")})
    return dict(
        games=len(rows),
        stream_games=sum(bool(r["streams"]) for r in rows),
        gaining_games=sum(bool(r["added"]) for r in rows),
        eligible_games=sum(bool(r["eligible"]) for r in rows),
        median_previous=median(r["previous_captured"] for r in rows),
        median_cumulative=median(r["cumulative_captured"] for r in rows),
        **sums,
    )


def _report(baseline, counts, receipt):
    require(counts.keys() <= baseline.keys(), "Unknown app in capture")
    rows = [_row(base, counts.get(app, Counter())) for app, base in sorted(baseline.items())]
    total = _group(rows)
    groups = {
        genre: _group([r for r in rows if r["genre"] == genre])
        for genre in sorted({r["genre"] for r in rows})
    }
    require(
        total["streams"] == receipt["through"] == receipt["streams"]
        and total["stream_games"] == receipt["captured_games"]
        and total["pages"] == receipt["pages"]
        and total["received"] == receipt["received"] == sum(receipt["totals"].values())
        and total["eligible"] == receipt["eligible"] == receipt["totals"]["eligible"]
        and total["eligible_games"] == receipt["games"]
        and receipt["reasons"].keys() <= groups.keys(),
        "Capture totals disagree with queue receipt",
    )
    for genre, group in groups.items():
        reasons = receipt["reasons"].get(genre, {})
        # A global exact or normalized hit may hide a repeated ID in the queue.
        # Any row reaching the edit or window checks must already be a local addition.
        require(
            group["received"] == sum(reasons.values())
            and group["invalid"] == sum(reasons.get(k, 0) for k in queue.REJECTED)
            and group["duplicate_id"] >= reasons.get("prior_id", 0) + reasons.get("repeat_id", 0)
            and group["added_edited"] >= reasons.get("edited", 0)
            and group["added_unchanged"]
            >= sum(reasons.get(k, 0) for k in ("no_safe_passage", "no_novel_passage", "eligible"))
            and group["eligible"] == reasons.get("eligible", 0),
            "Cohort counts disagree with queue receipt",
        )
    buf = io.StringIO()
    writer = csv.DictWriter(buf, tuple(rows[0]), delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    table = buf.getvalue().encode()
    summary = dict(
        format="funatlas-capture-depth-1",
        cutoff=index.CUTOFF.isoformat(),
        through=total["streams"],
        complete=total["streams"] == queue.TOTAL,
        inputs=dict(
            **pagination.SEALS,
            review_loss_sha256=BASELINE_SHA256,
            frame_sha256=pagination.FRAME_SHA256,
            pages_sha256=receipt["pages_sha256"],
            queue_receipt_sha256=sha256(queue.canonical(receipt) + b"\n").hexdigest(),
        ),
        tsv_sha256=sha256(table).hexdigest(),
        total=total,
        by_genre=groups,
    )
    return summary, table


def build(through=None, *, write=False, verify=False):
    """Require a frozen queue for this exact prefix. Never create or change a queue."""
    require(not (write and verify), "Choose either write or verify")
    path = queue.queue_path(through)
    baseline = _baseline()
    streams = pagination.frame()[:through]
    receipt = queue.build(through, verify=True)
    counts = _collect(baseline, streams, queue.read_lines(path), receipt)
    require(queue.file_hash(path) == receipt["queue"], "Changed passage queue")
    report, table = _report(baseline, counts, receipt)
    if write or verify:
        private = not report["complete"]
        dest = queue.PRIVATE / f"capture-depth-{through}.json" if private else PUBLIC
        files = {
            dest.with_suffix(".tsv"): table,
            dest: (json.dumps(report, sort_keys=True, indent=2) + "\n").encode(),
        }
        for target, raw in files.items():
            queue._check_target(target, private=private)
            if verify or target.exists():
                require(target.is_file() and target.read_bytes() == raw, "Missing or stale report")
        if write:
            for target, raw in files.items():
                if not target.exists():
                    capture.exclusive(target, raw)
    return report


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--through", type=int, help="Last stream ordinal, inclusive")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="Write missing reports after replay")
    mode.add_argument("--verify", action="store_true", help="Compare both reports byte for byte")
    args = cli.parse_args(argv)
    if args.through is not None and not 1 <= args.through <= queue.TOTAL:
        cli.error(f"--through must be between 1 and {queue.TOTAL}")
    os.umask(0o077)
    report = build(args.through, write=args.write, verify=args.verify)
    print(json.dumps(report["total"], sort_keys=True))


if __name__ == "__main__":
    main()
