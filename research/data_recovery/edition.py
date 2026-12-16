"""Select an explicit, content-bound review edition and reconstruct its per-title depth offline."""

import argparse
import csv
import io
import re
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from funatlas.studio.updates import decode as decode_delta
from research.label_recovery.panel import check, same_or_new
from scripts.studio.field import edition_depth, pagination_frame
from scripts.studio.field.decision_ledger import decode

from . import capture_depth, older_queue, public_edition, supplement
from .queue import PARENT, file_hash
from .receipts import canonical, digest

EDITIONS = Path("eval/v05/editions")
FORMAT = "funatlas-review-edition-1"


def location(name):
    check(bool(re.fullmatch("[a-z][a-z0-9-]{0,47}", name)), "Invalid edition name")
    path = EDITIONS / (name + ".json")
    check(not path.is_symlink() and path.absolute() == path.resolve(), "Invalid edition path")
    return path


def signature(stages):
    check(
        stages
        and len(stages) == len(set(stages))
        and all(re.fullmatch("[a-z][a-z0-9-]{0,47}", key) for key in stages),
        "Unexpected or repeated stage",
    )
    return [dict(name=k, sha256=file_hash(supplement.DEST / k / "manifest.json")) for k in stages]


def read(name):
    path = location(name)
    raw = path.read_bytes()
    info = decode(raw)
    check(
        info["format"] == FORMAT
        and info["name"] == name
        and info["parent"] == PARENT
        and raw == canonical(info) + b"\n",
        "Different edition",
    )
    order = [r["name"] for r in info["stages"]]
    check(signature(order) == info["stages"], "Changed manifest")
    return info, order


def compose(stages):
    """Run the frozen primary stages first. Personal actions never modify their audits."""
    i = next((i for i, s in enumerate(stages) if s.startswith("personal-")), len(stages))
    primary, extra = stages[:i], stages[i:]
    state, deltas, counts = public_edition.load(primary)
    added = {o.note.key for p in deltas for o in decode_delta(p.read_bytes()).observations}
    if extra:
        from . import personal_stage

        check(tuple(extra) == personal_stage.STAGES[: len(extra)], "Unordered personal supplements")
        for stage in extra:
            wave = stage.removeprefix("personal-")
            check(("remainder" if wave == "coverage" else wave) in primary, "Missing primary draw")
            state, keys = personal_stage.replay(state, wave)
            counts[True] += len(keys)
            added.update(keys)
    check(len(added) == counts.total(), "Incorrect added key count")
    return state, added, counts


def load(name):
    """Load a named edition from the checkout. Never use a mutable archive or the network."""
    info, order = read(name)
    state, _, counts = compose(order)
    check(
        state.pack.revision == info["revision"]
        and not state.high_water
        and info["searchable"] == len(state.pack.apps)
        and info["notes"] == len(state.pack.notes)
        and info["direct"] == counts[True]
        and info["unsampled"] == counts[False],
        "Unreproducible edition",
    )
    return state


def capture(older):
    previous = edition_depth.passage.read_tsv(edition_depth.COVERAGE)
    check(len(previous) == len({r["app"] for r in previous}) == 7300, "Incomplete game coverage")
    hashes = {"previous": file_hash(edition_depth.COVERAGE)}
    if not older:
        return previous, hashes
    path = capture_depth.PUBLIC
    supplement_path = path.with_suffix(".tsv")
    extra = decode(path.read_bytes())
    receipt = decode(older_queue.PUBLIC.read_bytes())
    check(
        extra["format"] == "funatlas-capture-depth-1"
        and extra["complete"] is True
        and extra["tsv_sha256"] == file_hash(supplement_path)
        and extra["inputs"]["review_loss_sha256"] == capture_depth.BASELINE_SHA256
        and extra["inputs"]["frame_sha256"] == pagination_frame.FRAME_SHA256
        and extra["inputs"]["queue_receipt_sha256"] == digest(canonical(receipt) + b"\n")
        and extra["through"] == receipt["through"] == older_queue.TOTAL
        and extra["inputs"]["pages_sha256"] == receipt["pages_sha256"],
        "Incomplete capture extension",
    )
    hashes.update(extension=file_hash(path))
    with supplement_path.open(newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t", strict=True))
    index = {int(r["app"]): r for r in rows}
    check(len(index) == len(rows) == len(previous), "Incomplete capture rows")
    for row in previous:
        r = index[row["app"]]
        check(
            r["genre"] == row["genre"]
            and r["plan"] == row["plan"]
            and int(r["previous_captured"]) == row["captured_docs"]
            and int(r["previous_unchanged"]) == row["unchanged_docs"]
            and int(r["cumulative_captured"]) == row["captured_docs"] + int(r["added"])
            and int(r["cumulative_unchanged"]) == row["unchanged_docs"] + int(r["added_unchanged"])
            and 0 <= int(r["added_unchanged"]) <= int(r["added"]),
            "Unreconciled historical extension",
        )
        row["captured_docs"] = int(r["cumulative_captured"])
        row["unchanged_docs"] = int(r["cumulative_unchanged"])
    return previous, hashes


def depth(state, added, captures):
    """A game-topic pair counts once no matter how many notes or aliases match."""
    pack = state.pack
    check(
        pack.genres == {r["app"]: r["genre"] for r in captures}
        and pack.catalog.keys() == pack.genres.keys(),
        "Catalog mismatch",
    )
    by_game = defaultdict(list)
    for key, note in pack.notes.items():
        src = pack.sources[note.source]
        if src.channel == "review":
            by_game[pack.apps[key]].append((key, src.sha256, note.topics))
    result = []
    for r in captures:
        group = by_game[r["app"]]
        prior = {d for key, d, _ in group if key not in added}
        new = {d for key, d, _ in group if key in added}
        all_topics = {t for _, _, tags in group for t in tags}
        previous = {t for key, _, tags in group if key not in added for t in tags}
        check(
            len(prior) == r["retained_docs"]
            and len(new) == sum(key in added for key, _, _ in group)
            and not prior & new
            and len(prior) + len(new) <= r["captured_docs"]
            and r["retained_unchanged_docs"] + len(new) <= r["unchanged_docs"],
            "Unreconciled title or repeated document",
        )
        result.append(
            dict(
                app=r["app"],
                genre=r["genre"],
                plan=r["plan"],
                captured=r["captured_docs"],
                unchanged=r["unchanged_docs"],
                previous=len(prior),
                added=len(new),
                reviews=len(prior) + len(new),
                previous_topics=len(previous),
                added_topics=len(all_topics - previous),
                topics=len(all_topics),
            )
        )
    check(sum(r["added"] for r in result) == len(added), "Non-review in supplement")
    return result


def summary(rows):
    return dict(
        games=len(rows),
        **{
            k: sum(r[k] for r in rows)
            for k in (
                "captured",
                "unchanged",
                "previous",
                "added",
                "reviews",
                "previous_topics",
                "added_topics",
                "topics",
            )
        },
        gaining=sum(r["added"] > 0 for r in rows),
        first=sum(r["added"] > 0 and not r["previous"] for r in rows),
        with_new_topic=sum(r["added_topics"] > 0 for r in rows),
        with_reviews=sum(r["reviews"] > 0 for r in rows),
        median=median(r["reviews"] for r in rows),
        zero=sum(r["reviews"] == 0 for r in rows),
        one=sum(r["reviews"] == 1 for r in rows),
        two_to_nine=sum(2 <= r["reviews"] < 10 for r in rows),
        ten_plus=sum(r["reviews"] >= 10 for r in rows),
        ten_plus_three_topics=sum(r["reviews"] >= 10 and r["topics"] >= 3 for r in rows),
    )


def report(name, stages):
    check(tuple(stages[:4]) == public_edition.PANELS, "Expected all first panels")
    state, added, counts = compose(stages)
    input_rows, inputs = capture("earlier" in stages)
    rows = depth(state, added, input_rows)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, list(rows[0]), delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    data = buf.getvalue().encode()
    pack = state.pack
    channels = Counter(pack.sources[n.source].channel for n in pack.notes.values())
    check(channels["review"] == sum(r["reviews"] for r in rows), "Wrong review count")
    totals = summary(rows)
    info = dict(
        format=FORMAT,
        name=name,
        parent=PARENT,
        revision=pack.revision,
        cutoff=state.original_cutoff.isoformat(),
        stages=signature(stages),
        sources=inputs,
        games_sha256=digest(data),
        notes=len(pack.notes),
        searchable=len(pack.apps),
        channels=dict(channels),
        listings=len(pack.apps) - len(pack.notes),
        direct=counts[True],
        unsampled=counts[False],
        total=totals,
        by_genre={
            k: summary([r for r in rows if r["genre"] == k])
            for k in sorted(set(pack.genres.values()))
        },
    )
    return info, data


def run(name, extra=(), *, record=False, table=None):
    target = location(name)
    if record:
        stages = (*public_edition.PANELS, *extra)
    else:
        check(not extra, "Read a named edition without specifying new stages")
        _, stages = read(name)
    info, data = report(name, stages)
    raw = canonical(info) + b"\n"
    if record:
        EDITIONS.mkdir(parents=True, exist_ok=True)
        same_or_new(target, raw)
    check(target.read_bytes() == raw, "Changed edition")
    if table:
        check(table.absolute() == table.resolve() and not table.is_symlink(), "Invalid table path")
        same_or_new(table, data)
    print(info["name"], info["revision"], info["searchable"], info["channels"], info["total"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("name")
    cli.add_argument("--extra", nargs="+", default=[])
    cli.add_argument("--record", action="store_true")
    cli.add_argument("--table", type=Path)
    run(**vars(cli.parse_args()))
