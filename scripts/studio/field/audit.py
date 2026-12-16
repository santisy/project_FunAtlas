"""Reconcile the public evidence, acquisition counts and hashed model receipts without a key."""

import argparse
import csv
import json
from collections import Counter, defaultdict
from datetime import datetime
from hashlib import sha256
from pathlib import Path

from funatlas.flash import MODEL, Completion
from funatlas.studio.billing import FINGERPRINT
from funatlas.studio.depth import current_pack
from funatlas.studio.fieldwork import FIELD, Observation, expanded_pack
from funatlas.studio.pack import Pack, rows
from funatlas.studio.reader import no_duplicates
from funatlas.studio.records import ViewLink

from .capture import FIRST_PAGES, STREAMS, digest, sample
from .contrasts import samples as comparison_samples
from .pair_review import Review
from .refine import ELIGIBLE, PUBLISH
from .release import DECISIONS, HOLDS, holds
from .replay import read

PUBLIC = HOLDS.parent


def require(value, message):
    if not value:
        raise ValueError(message)


def lines(path):
    with path.open("rb") as f:
        for line in f:
            yield json.loads(line, object_pairs_hook=no_duplicates)


def tsv(path):
    with path.open(newline="") as f:
        yield from csv.DictReader(f, delimiter="\t")


def document_counts(pack: Pack, app: int) -> dict[str, int]:
    """Reused passages from the same source text add topics but no extra documents."""
    reviews, discussions, topics = set(), set(), set()
    for key in pack.anchors.get(app, ()):
        note = pack.notes[key]
        source = pack.sources[note.source]
        if source.channel == "review":
            reviews.add(source.sha256)
            topics.update(note.topics)
        elif source.channel == "discussion":
            discussions.add(source.sha256)
    return dict(
        player_documents=len(reviews | discussions),
        review_documents=len(reviews),
        review_topics=len(topics),
    )


def per_title(
    pack: Pack, acquired: dict, counts: dict, listing_loops: dict[int, str]
) -> list[dict]:
    pairs = Counter(pack.apps[x.positive] for x in pack.views)
    links = Counter(pack.apps[x.change] for x in pack.timeline)
    data = []
    for app, game in sorted(pack.catalog.items()):
        stats = Counter(
            pack.sources[pack.notes[k].source].channel for k in pack.anchors.get(app, [])
        )
        genre = pack.genres[app]
        row = acquired[app, "steam" if genre == "deckbuilder" else "casual"]
        detail = row["channels"]
        require(
            not game.title.startswith(("=", "+", "-", "@", "\t", "\n")), "Unsafe spreadsheet label"
        )
        data.append(
            dict(
                app=app,
                title=game.title,
                genre=genre,
                listing_loop=listing_loops[app],
                design_sample=(
                    "original"
                    if genre == "deckbuilder"
                    else "depth"
                    if app in pack.sampled
                    else "light"
                ),
                wiki_rules=stats["wiki"],
                steam_pages=len(detail),
                review_inputs=sum(n["distinct"] for k, n in detail.items() if k != "patch"),
                news_inputs=detail["patch"]["distinct"],
                forum_inputs=acquired.get((app, "forum"), {}).get("counts", {}).get("received", 0),
                candidates=counts[app]["considered"],
                new_notes=counts[app]["published"],
                reviews=stats["review"],
                discussions=stats["discussion"],
                dated_changes=stats["announcement"],
                player_notes=stats["review"] + stats["discussion"],
                **document_counts(pack, app),
                store_leads=len(pack.candidates.get(app, [])),
                paired_views=pairs[app],
                change_links=links[app],
                both=int(app in pack.focus),
            )
        )
    return data


def validate_plan(pack: Pack, root: Path):
    plans = {}
    batches = {}
    seed = read(root / "seed-apps.json")
    baseline = current_pack()
    explicit = set(seed["sample"] + seed["linked"])
    require(seed["sample"] == sample(baseline, len(seed["sample"])), "Changed primary sample")
    require(
        seed["adaptive"] == len(baseline.catalog) - len(explicit)
        and explicit <= baseline.catalog.keys(),
        "Invalid extension sample",
    )
    for row in lines(root / "sampling.jsonl"):
        app, stage = row["app"], row["stage"]
        key = (app, stage)
        require(
            app in pack.catalog
            and key not in plans
            and stage in {"steam", "supplement", "forum", "casual"}
            and (stage == "forum" or (stage == "casual") == (app not in baseline.catalog)),
            "Unknown or repeated sample",
        )
        if stage == "supplement":
            require(
                (app, "steam") in plans and not {"counts", "eligible", "channels"} & row.keys(),
                "Double counted sample",
            )
        else:
            c = row["counts"]
            require(
                c["received"] == sum(v for k, v in c.items() if k != "received")
                and min(c.values()) >= 0,
                "Broken acquisition denominator",
            )
            require(sum(row["eligible"].values()) >= row["candidates"], "Oversampled")
            if stage == "casual":
                require(
                    row["depth"] == (app in pack.sampled)
                    and row["genre"] == pack.genres[app]
                    and 0 <= row["candidates"] <= (44 if row["depth"] else 8),
                    "Unexpected cohort, depth or quota",
                )
            if stage in {"steam", "casual"}:
                channels = row["channels"]
                expected = set(FIRST_PAGES)
                for direction in ["en", "zh"]:
                    if app in explicit or (
                        (stage == "steam" or app in pack.sampled)
                        and channels[direction + "-recent"]["received"] == 100
                    ):
                        expected.update([direction + "-up", direction + "-down"])
                require(
                    set(channels) == expected and expected <= set(STREAMS),
                    "Missing or unexpected page",
                )
                received = invalid = unique = 0
                for name, page in channels.items():
                    require(
                        datetime.fromisoformat(page["fetched"]).tzinfo is not None,
                        "Missing capture time",
                    )
                    n = page["received"]
                    rejected = sum(page["rejected"].values())
                    require(
                        0 <= n <= (60 if name == "patch" else 100)
                        and 0 <= page["distinct"] <= n - rejected,
                        "Invalid page count",
                    )
                    received += n
                    invalid += rejected
                    unique += page["distinct"]
                require(
                    (received, invalid, received - invalid - unique)
                    == (c["received"], c["invalid"], c.get("overlap", 0)),
                    "Unaccounted capture overlap",
                )
            else:
                require(not row["channels"], "Unexpected Steam metadata in forum")
        for b in row["batches"]:
            require(b not in batches, "Batch repeated")
            batches[b] = key
        plans[key] = row
    require(
        all((app, s) in plans for app in baseline.catalog for s in ("steam", "supplement"))
        and all((app, "casual") in plans for app in pack.catalog.keys() - baseline.catalog.keys()),
        "Incomplete Steam plan",
    )
    return plans, batches


def check_calls(root: Path, batches: dict):
    calls = {}
    stages = {}
    responses = {}
    seen = set()
    aligned = set()
    verified = set()
    reviewers = {"independent": set(), "anchors": set()}

    def add(obj, stage):
        key = obj["input_sha256"]
        require(
            "content" not in obj and len(obj["response_sha256"]) == 64, "Unsafe or missing receipt"
        )
        data = {k: v for k, v in obj.items() if k != "response_sha256"}
        c = Completion.model_validate({**data, "content": ""})
        require(
            c.model == MODEL and c.fingerprint == FINGERPRINT and c.requested_at.tzinfo is not None,
            "Unpinned model",
        )
        require(
            key not in calls
            or (
                calls[key] == c
                and stages[key] == stage
                and responses[key] == obj["response_sha256"]
            ),
            "Conflicting receipts",
        )
        calls[key] = c
        stages[key] = stage
        responses[key] = obj["response_sha256"]
        return key

    for row in lines(root / "receipts.jsonl"):
        if "batch" in row:
            key = row["batch"]
            require(
                key in batches and key not in seen and 1 <= len(row["calls"]) <= 4,
                "Unexpected extraction receipt",
            )
            seen.add(key)
            for c in row["calls"]:
                require(c["finish"] == "stop", "Unexpected extraction status")
                add(c, "extract_and_critique")
        elif "alignment" in row:
            require(row["alignment"]["finish"] == "stop", "Truncated alignment")
            aligned.add(add(row["alignment"], "alignment"))
        elif "entailment" in row:
            verified.add(add(row["entailment"], "entailment"))
        elif len(row) == 1 and next(iter(row)) in reviewers:
            role = next(iter(row))
            require(row[role]["finish"] == "stop", "Incomplete refinement")
            reviewers[role].add(add(row[role], role))
        else:
            raise ValueError("Unknown receipt")
    require(seen == batches.keys(), "Missing batches")
    for name in ("comparisons.jsonl", "chronology.jsonl"):
        for row in lines(root / name):
            for c in row["calls"]:
                require(c["finish"] == "stop", "Truncated comparison")
                add(c, Path(name).stem)
    return calls, aligned, verified, reviewers, stages


def distribution(values):
    ordered = sorted(values)
    require(ordered, "Expected a nonempty sample")
    return {
        k: ordered[round(q * (len(ordered) - 1))]
        for k, q in (
            ("minimum", 0),
            ("p25", 0.25),
            ("median", 0.50),
            ("p75", 0.75),
            ("p90", 0.9),
            ("maximum", 1),
        )
    }


def publish_counts(data, directory: Path, name="by-game.tsv"):
    with (directory / name).open("w", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(data[0]), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)


def verify_comparisons(pack: Pack, root: Path):
    review = Review.load(root / "view-review.tsv")
    expected = {pair.positive: pair for pair in pack.views}
    linked = set()
    used = set()
    counts = Counter()
    for (app, pos, neg), log in zip(
        comparison_samples(pack), lines(root / "comparisons.jsonl"), strict=True
    ):
        require(
            (app, pos, neg) == (log["app"], log["positive"], log["negative"])
            and 0 <= len(log["selected"]) <= log["confirmed"] <= log["proposed"] <= len(pos)
            and len(log["shortlist"]) == log["confirmed"]
            and len(log["calls"]) == 1 + int(bool(log["proposed"])),
            "Scope or totals changed in contrast proposal",
        )
        accepted = []
        for item in log["shortlist"]:
            pair = ViewLink.model_validate(item)
            require(
                pair.positive in pos and pair.negative in neg,
                "Unbound comparison",
            )
            if not review.accept(pair):
                counts["editorial_rejections"] += 1
                continue
            if {pair.positive, pair.negative} & used:
                counts["overlap"] += 1
                continue
            require(expected.get(pair.positive) == pair, "Edited contrast")
            accepted.append(pair.positive)
            used.update((pair.positive, pair.negative))
        require(accepted == log["selected"], "Comparison skipped the editorial check")
        linked.update(accepted)
        counts.update(proposed=log["proposed"], confirmed=log["confirmed"], linked=len(accepted))
    review.finish()
    require(linked == expected.keys(), "Missing pair receipt")
    return counts


def verify_refinement(root, reviewers, released):
    reviewed = set()
    eligible_fields = set()
    used = {"independent": set(), "anchors": set()}
    counts = Counter()
    for r in lines(root / "refinement.jsonl"):
        k = r["key"]
        require(k not in reviewed, "Duplicate refinement")
        reviewed.add(k)
        used["independent"].add(r["independent"])
        index = r["index"]
        counts["source_" + index["status"]] += 1
        if index["status"] not in ELIGIBLE:
            require(
                k not in released and "fields" not in r and "anchors" not in r, "Unsupported tag"
            )
            continue
        require(len(index["cue_sha256"]) == 64, "Missing source cue")
        used["anchors"].add(r["anchors"])
        fields = r["fields"]
        if fields["status"] in PUBLISH:
            eligible_fields.add(k)
        require(
            "condition" not in fields and "response" not in fields, "Unsafe private annotations"
        )
        counts["fields_" + fields["status"]] += 1
        if k not in released:
            continue
        note = released[k].note
        tags = index["facets"]
        require(fields["status"] in PUBLISH and note.topics[0] in tags[:2], "Uncorroborated topic")
        if fields["status"] == "ok":
            require(len(fields["lever_sha256"]) == 64, "Missing feature cue")
        if note.experience:
            x = note.experience
            if fields["status"] != "ok" or index["status"] != "agree":
                require(x.stance == "unassessed", "Inferred assessment reached the index")
            else:
                require(tags[2:] == [x.stance], "Uncorroborated stance")
                if x.stance != "neutral":
                    require(len(fields["appraisal_sha256"]) == 64, "Missing appraisal cue")
            for name in ("condition", "response"):
                phrase = getattr(x, name)
                require(
                    (not phrase or phrase in note.statement)
                    and (digest(phrase) if phrase else None) == fields.get(name + "_sha256"),
                    "Non-extractive annotation",
                )
        else:
            t = released[k].transition
            require(
                t
                and fields["status"] == "ok"
                and index["status"] == "agree"
                and tags[2:] == [t.phase, t.operator],
                "Uncorroborated change",
            )
    require(used == reviewers, "Unresolved independent annotation receipts")
    return reviewed, counts, eligible_fields


def group_summary(items: list[dict]) -> dict:
    return {
        "catalog": len(items),
        "listing_loop": dict(Counter(r["listing_loop"] for r in items)),
        "depth_sample": sum(r["design_sample"] == "depth" for r in items),
        "titles_with_notes": sum(
            r["player_notes"] + r["dated_changes"] + r["wiki_rules"] > 0 for r in items
        ),
        "titles_with_players": sum(r["player_notes"] > 0 for r in items),
        "titles_with_at_least_ten_player_notes": sum(r["player_notes"] >= 10 for r in items),
        "player_document_thresholds": {
            str(n): sum(r["player_documents"] >= n for r in items) for n in (1, 3, 5, 10, 25, 50)
        },
        "titles_with_ten_review_documents_and_three_topics": sum(
            r["review_documents"] >= 10 and r["review_topics"] >= 3 for r in items
        ),
        "titles_with_player_and_developer": sum(r["both"] for r in items),
        "titles_with_rules": sum(r["wiki_rules"] > 0 for r in items),
        **{
            k: sum(r[k] for r in items)
            for k in (
                "review_inputs",
                "news_inputs",
                "forum_inputs",
                "candidates",
                "player_notes",
                "dated_changes",
                "wiki_rules",
                "paired_views",
                "change_links",
                "store_leads",
            )
        },
    }


def audit(field: Path = FIELD, root: Path = PUBLIC, *, write=False):
    from funatlas.studio.discovery import topic_coverage

    from . import discussion_audit, expansion
    from .admission import PASS
    from .admission_study import verify as verify_study
    from .admit_build import disposition, verify_calls
    from .allocation import allocate, expansion_rows
    from .chronology_audit import verify as verify_chronology
    from .costs import pipeline
    from .flow import Flow
    from .loop_audit import verify as verify_loops
    from .loop_sources import CATALOG
    from .precision_study import verify as verify_precision_study
    from .qualified import (
        assessment_summary,
        calibration_sensitivity,
        decisions,
        grades,
        verify_ledger,
    )
    from .quantities import check as check_quantities
    from .refinement_study import verify as verify_refinement_study
    from .screening import derive
    from .source_check import verify as verify_sources
    from .splits import replay as replay_splits
    from .yield_report import measure

    pack = expanded_pack(field)
    require(
        pack.screening and pack.screening == derive(root, root), "Changed maker screening history"
    )
    recheck = verify_sources(pack, root / "source-check.json")
    verify_refinement_study(root)
    selected = verify_study(root)[0]
    require(selected["eligible"], "No registered admission policy")
    admission, charges = verify_calls(root / "admission.jsonl", selected["methods"])
    final_holds = disposition(root, publication=True)
    precision_policy = verify_precision_study(root)[0]["methods"]
    precision, precision_charges = verify_ledger(root / "precision.jsonl", precision_policy)
    require(
        precision.keys()
        == {
            k
            for k, result in admission.items()
            if all(v == PASS for v in result.values()) and k not in final_holds
        },
        "Precision assessment has a different population",
    )
    calibration = grades(root, "calibration")
    test = grades(root, "test")
    forums, discussion_items = discussion_audit.review(root)
    by_key = {row["key"]: row for row in discussion_items}
    seen_discussions = set()
    subsequent = decisions(precision, calibration, test, forums)
    seen_admission = set()
    plans, batches = validate_plan(pack, root)
    calls, aligned, verified, reviewers, stages = check_calls(root, batches)
    require(not charges.keys() & calls.keys(), "Duplicate admission costs")
    calls.update(charges)
    stages.update(dict.fromkeys(charges, "admission"))
    require(not precision_charges.keys() & calls.keys(), "Duplicate precision costs")
    calls.update(precision_charges)
    stages.update(dict.fromkeys(precision_charges, "precision"))
    released = {o.note.key: o for o in rows(field / "observations.jsonl", Observation)}
    refined, refinement_counts, eligible_fields = verify_refinement(root, reviewers, released)
    flow = Flow(pack.genres.values())
    eligible = set()
    frozen = holds(root / "holds.tsv")
    used, checked = set(), set()
    counts = defaultdict(Counter)
    batch_keys = defaultdict(list)
    samples = Counter()
    by_stage = defaultdict(Counter)
    outcomes = Counter()
    sample_count = Counter()
    challenge_labels = Counter()
    for record in tsv(root / "decisions.tsv"):
        require(tuple(record) == DECISIONS and None not in record.values(), "Broken decision row")
        app, k, stage = int(record["app"]), record["key"], record["stage"]
        batch = record["batch"]
        require(
            k not in used and batches.get(batch) == (app, stage), "Unbound or repeated decision"
        )
        used.add(k)
        batch_keys[batch].append(k)
        samples[app, stage] += 1
        sample_count[app, record["sample"]] += 1
        status = record["outcome"]
        counts[app]["considered"] += 1
        counts[app][status] += 1
        by_stage[stage][status] += 1
        outcomes[status] += 1
        flow.add(pack.genres[app], record, eligible_fields, admission, precision)
        if stage == "forum" and pack.genres[app] != "deckbuilder" and precision.get(k) == "pass":
            require(
                k in by_key and by_key[k]["app"] == app and by_key[k]["genre"] == pack.genres[app],
                "Missing discussion review",
            )
            if k in released:
                require(
                    by_key[k] == discussion_audit.describe(released[k], pack.genres[app]),
                    "Changed discussion source",
                )
            seen_discussions.add(k)
        if status in {
            "published",
            "admission",
            "editorial",
            "precision",
            "calibration",
            "validation",
            "discussion-review",
        }:
            require(k in admission, "Missing final admission checks")
            good = all(d == PASS for d in admission[k].values())
            require(
                status
                == (
                    "admission"
                    if not good
                    else "editorial"
                    if k in final_holds
                    else subsequent.get(k, "published")
                ),
                "Wrong admission outcome",
            )
            seen_admission.add(k)
        require((k in released) == (status == "published"), "Release and decisions disagree")
        require((stage == "forum") == (record["sample"] == "discussion"), "Wrong sampling channel")
        if record["assessment"] != "pass":
            require(
                status == "filtered"
                and not any(
                    record[k]
                    for k in ("check", "alignment", "entailment", "verifier", "cue_sha256")
                ),
                "Rejected extract used downstream",
            )
            continue
        require(record["check"] in aligned, "Missing quotation check")
        checked.add(record["check"])
        if record["alignment"] != "ok":
            require(
                status == "unconfirmed" and not record["cue_sha256"] and not record["verifier"],
                "Unsupported cue",
            )
            continue
        key = record["verifier"]
        challenge_labels[record["entailment"]] += 1
        require(len(record["cue_sha256"]) == 64 and key in verified, "Missing verification")
        if record["entailment"] == "yes":
            eligible.add(k)
        if k in frozen:
            require(status == "held", "Overridden hold")
        elif record["entailment"] != "yes":
            require(status == "challenged", "Challenged case reached publication")
        elif status == "published":
            o = released[k]
            require(
                calls[key].finish == "stop" and o.app == app and o.sample == record["sample"],
                "Missing binding to accepted output",
            )
        else:
            require(
                status
                in {
                    "admission",
                    "editorial",
                    "precision",
                    "calibration",
                    "validation",
                    "discussion-review",
                    "unresolved-fields",
                    "sensitive",
                    "unclear-subject",
                    "after-cutoff",
                    "different-game",
                    "overlap",
                    "repeated-passage",
                    "repeated-claim",
                    "repeated-post",
                },
                "Unknown hold",
            )
    require(
        released.keys() <= used
        and frozen <= used
        and checked == aligned
        and eligible == refined
        and seen_admission == admission.keys()
        and seen_discussions == forums.keys()
        and final_holds <= seen_admission
        and outcomes["editorial"] == len(final_holds),
        "Missing candidate or check",
    )
    require(
        all(samples[k] == plan["candidates"] for k, plan in plans.items()),
        "Incorrect candidate count",
    )
    require(
        all(
            sample_count[a, s]
            <= plans[
                a,
                "forum"
                if s == "discussion"
                else "steam"
                if pack.genres[a] == "deckbuilder"
                else "casual",
            ]["eligible"].get(s, 0)
            for a, s in sample_count
        ),
        "Stratum quota exceeded",
    )
    require(
        set(batch_keys) == set(batches)
        and all(
            1 <= len(keys) <= 8 and digest("/".join(keys)) == key
            for key, keys in batch_keys.items()
        ),
        "Batch digest mismatch",
    )
    comparisons = verify_comparisons(pack, root)
    timeline, chronology = verify_chronology(
        pack, released, root / "chronology.jsonl", root / "chronology-review.tsv"
    )
    require(timeline == pack.timeline, "Published chronology differs from editorial decisions")
    loop_study = verify_loops()
    listing_loops = {row["app"]: row["decision"] for row in lines(CATALOG / "loops.jsonl")}
    require(listing_loops.keys() == pack.catalog.keys(), "Different title set in catalog study")
    table = per_title(pack, plans, counts, listing_loops)
    if write:
        publish_counts(table, root)
    else:
        require(
            list(tsv(root / "by-game.tsv"))
            == [{k: str(v) for k, v in row.items()} for row in table],
            "Title coverage changed",
        )
    account = Counter()
    sources = Counter()
    for o in released.values():
        s = o.source
        sources[s.discussion.site if s.discussion else s.channel] += 1
        if o.note.experience:
            label = (
                "discussion"
                if s.discussion
                else "unspecified"
                if s.recommended is None
                else "recommended"
                if s.recommended
                else "not_recommended"
            )
            account[label + "_" + o.note.experience.stance] += 1
    labels = allocate(root, plans, stages)
    costs = pipeline(root, plans, calls, stages, labels, pack)
    retries, recovery = replay_splits(root, plans, calls, verified)
    if write:
        publish_counts(retries, root, "split-retries.tsv")
    require(
        list(tsv(root / "split-retries.tsv")) == retries
        and recovery["passages"] == challenge_labels.total()
        and recovery["initial_requests"] + recovery["retry_only_requests"]
        == costs["by_stage"]["entailment"]["unique_requests"],
        "Changed entailment retries",
    )
    path = Path(__file__).resolve().parents[3] / "docs/v04/expansion-plan.md"
    require(sha256(path.read_bytes()).hexdigest() == expansion.PLAN, "Expansion rules changed")
    opportunities = list(
        expansion_rows(root, pack, plans, calls, stages, labels, released, listing_loops)
    )
    if write:
        publish_counts(opportunities, root, "expansion.tsv")
    require(
        list(tsv(root / "expansion.tsv"))
        == [{k: str(v) for k, v in row.items()} for row in opportunities],
        "Expansion population or outcomes changed",
    )
    experiment = expansion.compare(root / "expansion.tsv")
    require(
        experiment["full"]["estimated_cny"] == costs["by_sample"]["supplement"]["estimated_cny"],
        "Unreconciled supplemental costs",
    )
    stats = {
        "revision": pack.revision,
        "coverage": pack.stats(),
        "source_coverage": pack.coverage_by_genre,
        "phrase_boundaries": check_quantities(o.note for o in released.values()),
        "topic_coverage": topic_coverage(pack),
        "listing_audit": {
            "sha256": sha256((CATALOG / "loop-audit.json").read_bytes()).hexdigest(),
            "coverage": loop_study["coverage"],
            "usage": loop_study["usage"],
        },
        "by_genre": {
            genre: group_summary([r for r in table if r["genre"] == genre])
            for genre in sorted(set(pack.genres.values()))
        },
        "input": {
            key: sum(r[key] for r in table)
            for key in ("steam_pages", "review_inputs", "news_inputs", "forum_inputs", "candidates")
        },
        "eligible_windows": sum(sum(r.get("eligible", {}).values()) for r in plans.values()),
        "raw_steam_rows": sum(
            r["counts"]["received"] for (a, s), r in plans.items() if s in {"steam", "casual"}
        ),
        "outcomes": dict(outcomes),
        "screening_flow": flow.summary(),
        "per_stage": dict(by_stage),
        "sample_yield": measure(root, field),
        "verification": dict(challenge_labels),
        "refinement": dict(refinement_counts),
        "admission": {
            "methods": selected["methods"],
            "checked": len(admission),
            "decisions": {
                mode: dict(Counter(r[mode] for r in admission.values()))
                for mode in selected["methods"]
            },
        },
        "added_by_source": dict(sources),
        "external_recheck": recheck,
        "discussion_assessment": discussion_audit.counts(forums, discussion_items),
        "source_assessment": {
            trial: assessment_summary(root, trial) for trial in ("calibration", "test")
        },
        "calibration_sensitivity": calibration_sensitivity(root),
        "precision_screen": {
            "methods": precision_policy,
            "outcomes": dict(Counter(precision.values())),
            "reviewed_calibration": dict(Counter(calibration.values())),
            "reviewed_test": dict(Counter(test.values())),
            "additional_holds": dict(Counter(subsequent.values())),
        },
        "views": dict(comparisons),
        "change_links": chronology,
        "local_stance_by_game_recommendation": dict(account),
        "players_per_game": {
            "catalog": distribution(r["player_notes"] for r in table),
            "with_player_notes": distribution(
                r["player_notes"] for r in table if r["player_notes"]
            ),
            "both": distribution(r["player_notes"] for r in table if r["both"]),
            "thresholds": {
                str(n): sum(r["player_notes"] >= n for r in table)
                for n in (1, 10, 25, 50, 100, 150, 200, 250)
            },
        },
        "pipeline_receipts": costs,
        "split_recovery": recovery,
        "expansion": experiment,
        "files": {
            name: sha256((root / name).read_bytes()).hexdigest()
            for name in (
                "seed-apps.json",
                "decisions.tsv",
                "receipts.jsonl",
                "sampling.jsonl",
                "source-check.json",
                "refinement.jsonl",
                "by-game.tsv",
                "expansion.tsv",
                "split-retries.tsv",
                "comparisons.jsonl",
                "holds.tsv",
                "view-review.tsv",
                "gate-study.json",
                "refinement-study.json",
                "admission-study.json",
                "admission.jsonl",
                "steam-spot.tsv",
                "confirmation.tsv",
                "diagnosis.tsv",
                "validation.tsv",
                "admission-validation.tsv",
                "casual-validation.tsv",
                "discussion-sample.json",
                "discussion-review.tsv",
                "chronology-pilot.tsv",
                "chronology.jsonl",
                "chronology-review.tsv",
                "precision-calibration.json",
                "precision-calibration.tsv",
                "precision-study.json",
                "precision.jsonl",
                "precision-test.json",
                "precision-test.tsv",
            )
        },
    }
    stats_path = root / "audit.json"
    if write:
        stats_path.write_text(json.dumps(stats, indent=2, sort_keys=True) + "\n")
    else:
        require(read(stats_path) == stats, "Changed audit report")
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--field", type=Path, default=FIELD)
    parser.add_argument("--root", type=Path, default=PUBLIC)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    print(json.dumps(audit(args.field, args.root, write=args.write), indent=2))


if __name__ == "__main__":
    main()
