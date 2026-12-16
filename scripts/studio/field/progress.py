"""Read a running private build. Totals are provisional until the full replay succeeds."""

import argparse
import json
from collections import Counter
from pathlib import Path

from funatlas.studio.cohorts import assemble
from funatlas.studio.depth import current_pack

from .capture import complete
from .refine import ELIGIBLE, PUBLISH
from .replay import read, summary
from .selection import forum_posts

STAGES = ("steam", "supplement", "forum")


def count_stage(folder: Path, stage: str, app: int) -> Counter:
    key = f"{stage}-{app}"
    path = folder / f"plan-{key}.json"
    if not path.is_file():
        return Counter()
    plan = read(path)
    result = Counter(planned_games=1, candidates=plan["candidates"])
    if stage != "supplement":
        result["windows"] = sum(plan["eligible"].values())
    for batch in plan["batches"]:
        dest = folder / f"{key}-{batch}.json"
        if not dest.is_file():
            continue
        for item in read(dest)["decisions"]:
            result["screened"] += 1
            if item["decision"] == "pass":
                result["proposals"] += 1
    if result["screened"] != result["candidates"]:
        return result
    result["screened_games"] += 1
    alignment = folder / f"alignment-{key}.json"
    if not alignment.is_file():
        return result
    result["aligned_games"] += 1
    for row in read(alignment)["decisions"]:
        result["checked_span"] += 1
        result["eligible_for_review"] += int(row["outcome"] == "ok")
    challenge = folder / f"challenge-{key}.json"
    if challenge.is_file():
        result["reviewed_games"] += 1
        for row in read(challenge)["decisions"]:
            result["reviewed"] += 1
            result["passed_review"] += int(row["decision"] == "yes")
    refinement = folder / f"refined-{key}.json"
    if refinement.is_file():
        result["refined_games"] += 1
        for row in read(refinement)["decisions"]:
            result["refined"] += 1
            result["provisional"] += int(
                row["index"]["status"] in ELIGIBLE and row["fields"]["status"] in PUBLISH
            )
    return result


def status(
    capture: Path,
    production: Path,
    forum: Path | None = None,
    app: int | None = None,
    *,
    extra: Path | None = None,
    casual: Path | None = None,
):
    pack = current_pack()
    original = pack.catalog.keys()
    if bool(extra) != bool(casual):
        raise ValueError("Supply both the secondary capture and catalog directory")
    if extra and casual:
        pack = assemble(pack, casual / "candidates.jsonl", casual / "catalog.jsonl")
    if app is not None and app not in pack.catalog:
        raise ValueError("Expected a catalog app")
    selected = set(pack.catalog) if app is None else {app}
    posts = forum_posts(forum) if forum else {}
    captured = Counter(target_steam_games=len(selected))
    stages = {s: Counter() for s in STAGES}
    genres: dict[str, Counter] = {}
    if extra:
        stages["casual"] = Counter()
    # Count each page once even though two complementary passes reuse the capture.
    for title in sorted(selected):
        directory = capture if title in original else extra
        group = genres.setdefault(pack.genres.get(title, "deckbuilder"), Counter())
        group["target"] += 1
        if directory and complete(directory / str(title)):
            captured["steam_games"] += 1
            group["captured"] += 1
            for name, page in summary(directory, title).items():
                prefix = "changes" if name == "patch" else "reviews"
                captured[prefix + "_received"] += page["received"]
                captured[prefix + "_distinct"] += page["distinct"]
                group[prefix + "_distinct"] += page["distinct"]
                captured["pages"] += 1
            passes = ("steam", "supplement") if title in original else ("casual",)
            completed = True
            for s in passes:
                metrics = count_stage(production, s, title)
                completed &= bool(metrics["refined_games"])
                group["provisional"] += metrics["provisional"]
                stages[s].update(metrics)
            group["refined"] += int(completed)
        if title in posts:
            captured["forum_games"] += 1
            captured["forum_posts"] += len(posts[title])
            stages["forum"].update(count_stage(production, "forum", title))
    counts = sum(stages.values(), Counter())
    return {
        "scope": pack.catalog[app].title if app else "catalog",
        "capture": captured,
        "steam_by_genre": genres,
        "fragments": {key: v for key, v in counts.items() if not key.endswith("_games")},
        "passes": stages,
        "note": "Completed pages and checks only. Concurrent writes may be missing. Provisional totals precede deduplication, admission and editorial checks. Steam coverage excludes forums and Wikipedia.",
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--capture", type=Path, required=True)
    p.add_argument("--production", type=Path, required=True)
    p.add_argument("--forum", type=Path)
    p.add_argument("--extra", type=Path)
    p.add_argument("--casual", type=Path)
    p.add_argument("--app", type=int)
    args = p.parse_args()
    print(
        json.dumps(
            status(
                args.capture,
                args.production,
                args.forum,
                args.app,
                extra=args.extra,
                casual=args.casual,
            ),
            indent=2,
        )
    )
