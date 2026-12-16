"""Rebuild the sampling frame and conservative game-level coverage ceilings offline."""

import csv
import io
import json
from collections import Counter, defaultdict

from .panel import (
    AUDIT,
    CASE,
    CONTROL,
    FIELD,
    HERE,
    PRIVATE,
    PROTOCOL,
    V04,
    catalog,
    check,
    digest,
    draw,
    load,
    match_level,
    order,
    same_or_new,
)

REASONS = (
    "topic",
    "opposing-stance",
    "skip",
    "no-cue",
    "invalid",
    "fields-no-lever",
    "fields-invalid",
    "fields-vague",
)
PANEL = "10bdff23922976f7fefd78ea20abece21826a2601ee5271399dbc123c593690e"
LINKAGE = "93c56917c0db42c73f91e4752a504571fcf90c25b71cd8540a83bf4c4dbae0ad"


def public_json(value):
    return (json.dumps(value, sort_keys=True, indent=2) + "\n").encode()


def table(rows):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode()


def editions(games, masks):
    """Each update adds one review per new source. Keep the maker diagnostic separate."""
    counts = {app: int(g["review_documents"]) for app, g in games.items()}
    yield "field", counts.copy()
    for name in ("backfill", "depth-round", "maker-followup"):
        if name == "maker-followup":
            # Only the keys from the later diagnostic belong to this study.
            keys = [v for field, v in masks[name] if field == "key"]
        else:
            data = json.loads((V04 / name / "update.json").read_bytes())
            keys = [r["note"]["key"] for r in data["observations"]]
            check(
                all(r["source"]["channel"] == "review" for r in data["observations"]),
                "Unexpected historical source",
            )
        for key in keys:
            subject = key.rsplit("-r", 1)[0]
            check(subject.startswith("g") and subject[1:].isdigit(), "Unrecognized historical app")
            counts[int(subject[1:])] += 1
        if name != "backfill":
            yield (
                ("plus-two-updates" if name == "depth-round" else "plus-maker-diagnostic"),
                counts.copy(),
            )


def ceilings(apps, baseline, cases):
    """Count a candidate at most once per app and source. No quality extrapolation."""
    docs = defaultdict(set)
    for row in cases:
        check(
            row.outcome == CASE and not row.excluded and row.app in apps,
            "Non-case in coverage ceiling",
        )
        docs[row.app].add(next(v for k, v in row.tokens if k == "document"))
    states = [(baseline[a], len(docs.get(a, ()))) for a in apps]
    result = {
        "games": len(states),
        "current_documents": sum(current for current, _ in states),
        "possible_extra_documents": sum(extra for _, extra in states),
        "games_with_candidates": sum(extra > 0 for _, extra in states),
        "zero_now": sum(current == 0 for current, _ in states),
        "one_now": sum(current == 1 for current, _ in states),
        "zero_to_any_max": sum(current == 0 and extra > 0 for current, extra in states),
        "one_to_multiple_max": sum(current == 1 and extra > 0 for current, extra in states),
    }
    for threshold in (2, 5, 10):
        result[f"newly_at_{threshold}_max"] = sum(
            current < threshold <= current + extra for current, extra in states
        )
    return result


def frames(games):
    cells = defaultdict(set)
    for app, game in games.items():
        g, p = game["genre"], game["design_sample"]
        cells[g, p].add(app)
        cells["all", p].add(app)
        cells["all", "all"].add(app)
    return cells


def population(games, masks, pool):
    counts, depth = [], []
    updates = list(editions(games, masks))
    for (genre, plan), apps in sorted(frames(games).items()):
        records = [r for r in pool.values() if r.app in apps]
        cases = [r for r in records if r.outcome == CASE and not r.excluded]
        accepted = [r for r in records if r.outcome == CONTROL and not r.excluded]
        reasons = Counter(r.reason for r in cases)
        check(reasons.keys() <= set(REASONS), "Unexpected refusal reason")
        row = dict(
            genre=genre,
            sample_plan=plan,
            games=len(apps),
            unresolved=sum(r.outcome == CASE for r in records),
            published=sum(r.outcome == CONTROL for r in records),
            eligible_cases=len(cases),
            eligible_controls=len(accepted),
            case_games=len({r.app for r in cases}),
            control_games=len({r.app for r in accepted}),
            topic_case_games=len({r.app for r in cases if r.reason == "topic"}),
        )
        row.update({reason.replace("-", "_"): reasons[reason] for reason in REASONS})
        counts.append(row)
        for edition, baseline in updates:
            for subset, subset_rows in (
                ("all", cases),
                ("topic", [r for r in cases if r.reason == "topic"]),
            ):
                depth.append(
                    dict(
                        edition=edition,
                        genre=genre,
                        sample_plan=plan,
                        subset=subset,
                        **ceilings(apps, baseline, subset_rows),
                    )
                )
    return table(counts), table(depth)


def population_audit(pool, masks):
    report = {}
    for name, mask in masks.items():
        matched = [r for r in pool.values() if name in r.excluded]
        report[name] = dict(
            blocked_keys=sum(k == "key" for k, _ in mask),
            matched_cases=sum(r.outcome == CASE for r in matched),
            matched_controls=sum(r.outcome == CONTROL for r in matched),
            match_kinds=dict(Counter(k for r in matched for k, _ in mask & r.tokens)),
        )
    groups = {}
    for group, flag in (("cases", CASE), ("controls", CONTROL)):
        eligible = [r for r in pool.values() if r.outcome == flag and not r.excluded]
        groups[group] = dict(
            before=sum(r.outcome == flag for r in pool.values()),
            after=len(eligible),
            excluded_once=sum(r.outcome == flag and bool(r.excluded) for r in pool.values()),
            original_or_light=sum(r.plan != "depth" for r in eligible),
            distinct_document_prefixes=len(
                {v for r in eligible for k, v in r.tokens if k == "document"}
            ),
            distinct_passage_prefixes=len(
                {v for r in eligible for k, v in r.tokens if k == "span"}
            ),
        )
    return dict(by_exclusion=report, groups=groups)


def input_seals():
    files = {
        "field-games": AUDIT / "by-game.tsv",
        "decisions": AUDIT / "decisions.tsv",
        "refinement": AUDIT / "refinement.jsonl",
        "sampling": AUDIT / "sampling.jsonl",
        "receipts": AUDIT / "receipts.jsonl",
        "published": FIELD / "observations.jsonl",
    }
    for name in ("precision-test", "precision-calibration"):
        for extension in ("json", "tsv"):
            files[f"{name}-{extension}"] = AUDIT / f"{name}.{extension}"
    for name in ("depth-round", "backfill"):
        for filename in ("ledger.jsonl", "selection.json", "update.json"):
            files[f"{name}-{filename}"] = V04 / name / filename
    return {name: digest(path.read_bytes()) for name, path in files.items()}


def make_seal(files, pool, masks):
    pairs = draw(pool.values())
    keys = [row.key for pair in pairs for row in pair]
    check(len(keys) == len(set(keys)) == 120, "Changed sample size")
    matched = Counter(match_level(*p) for p in pairs)
    return public_json(
        dict(
            protocol_sha256=PROTOCOL,
            private_panel_sha256=PANEL,
            private_linkage_sha256=LINKAGE,
            ordered_draw_sha256=digest(("\n".join(keys) + "\n").encode()),
            maker_keys_sha256=digest(
                public_json(sorted(v for k, v in masks["maker-followup"] if k == "key"))
            ),
            inputs_sha256=input_seals(),
            tables_sha256={k: digest(v) for k, v in files.items()},
            exclusions=population_audit(pool, masks),
            pairs=dict(
                n=len(pairs),
                same_app_and_sample=matched[0],
                same_app_other_sample=matched[1],
                different_app_same_sample=matched[2],
                different_app_other_sample=matched[3],
                same_language=sum(a.language == b.language for a, b in pairs),
                distinct_games=len({r.app for pair in pairs for r in pair}),
                by_genre=dict(Counter(r.genre for r, _ in pairs)),
                by_language=dict(Counter(r.language for r, _ in pairs)),
            ),
        )
    )


def linkage_check(rows, pairs):
    expected = [(i, r) for i, pair in enumerate(pairs, 1) for r in pair]
    for link, (i, item) in zip(rows, expected, strict=True):
        check(
            (link["id"], link["key"], link["outcome"], link["pair"])
            == (order("id", item.key)[0][:16], item.key, item.outcome, i),
            "Linkage does not match the draw",
        )


def main():
    check(digest((HERE / "protocol.md").read_bytes()) == PROTOCOL, "Changed protocol")
    games, masks, pool, _ = load(catalog())
    counts, depth = population(games, masks, pool)
    files = {"population.tsv": counts, "depth.tsv": depth}
    seal = make_seal(files, pool, masks)
    if (PRIVATE / "panel.jsonl").exists() or (PRIVATE / "linkage.jsonl").exists():
        check(
            digest((PRIVATE / "panel.jsonl").read_bytes()) == PANEL
            and digest((PRIVATE / "linkage.jsonl").read_bytes()) == LINKAGE,
            "Changed private files",
        )
        linkage_check(
            map(json.loads, (PRIVATE / "linkage.jsonl").read_bytes().splitlines()),
            draw(pool.values()),
        )
    for name, data in {**files, "seal.json": seal}.items():
        same_or_new(HERE / name, data, 0o644)
        print(name, digest(data))


if __name__ == "__main__":
    main()
