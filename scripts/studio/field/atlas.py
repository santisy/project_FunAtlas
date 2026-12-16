"""Export a searchable, offline data release from checked records and aggregate audit tables."""

import argparse
import base64
import gzip
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit

from funatlas.studio.discovery import describe, topic_coverage
from funatlas.studio.fieldwork import expanded_pack
from funatlas.studio.genres import LABELS
from funatlas.studio.pack import Pack
from funatlas.studio.updates import apply

from ..isolation import ROOT
from ..package import BLOCK
from .audit import PUBLIC, audit, require, tsv
from .backfill import verified as selections
from .backfill_audit import audit as check_supplement
from .contrast_reviews import annotations
from .depth_audit import audit as check_depth
from .loop_audit import verify as verify_loops

WEB = Path(__file__).with_name("atlas")
PUBLIC_HOSTS = {
    "api.steampowered.com",
    "store.steampowered.com",
    "en.wikipedia.org",
    "www.wikidata.org",
    "creativecommons.org",
    "itch.io",
    "lemmy.world",
}
FILE = "FunAtlas-v0.4-explorer.html"


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def trusted(url: str) -> str:
    target = urlsplit(url)
    require(target.scheme == "https" and target.netloc in PUBLIC_HOSTS, "Unknown source host")
    return url


def records(pack: Pack, subset: list[str] | None = None) -> list[dict]:
    keys = sorted(pack.apps if subset is None else subset)
    data = describe(pack, pack.revision, keys).records
    require(len(data) == len(keys), "Unknown evidence")
    results = []
    for item in data:
        trusted(item.url)
        if item.wiki:
            for link in (
                item.wiki.url,
                item.wiki.history,
                item.wiki.license_url,
                item.wiki.identity.url,
            ):
                trusted(link)
        row = item.model_dump(mode="json", exclude={"game", "genre", "studies"}, exclude_none=True)
        results.append(row)
    return results


def games(pack: Pack, table) -> list[dict]:
    results = []
    for row in table:
        app = int(row["app"])
        require(
            row["title"] == pack.catalog[app].title and row["genre"] == pack.genres[app],
            "Mismatched explorer catalog",
        )
        results.append(
            {
                k: v if k in {"title", "genre", "design_sample", "listing_loop"} else int(v)
                for k, v in row.items()
            }
        )
    require([g["app"] for g in results] == sorted(pack.catalog), "Missing or repeated games")
    return results


def build_data(pack: Pack, table, quality: dict):
    return {
        "revision": pack.revision,
        "cutoff": pack.plan.cutoff.date().isoformat(),
        "groups": LABELS,
        "topics": {key: topic.en for key, topic in sorted(pack.topics.items())},
        "counts": topic_coverage(pack),
        "games": games(pack, table),
        "evidence": records(pack),
        "views": [v.model_dump() for v in pack.views],
        "timeline": [v.model_dump() for v in pack.timeline],
        "quality": quality,
    }


def render(data: dict) -> bytes:
    """Only immutable code is executable. Titles and evidence are encoded as inert data."""
    script = (WEB / "atlas.js").read_text()
    styles = (WEB / "atlas.css").read_text()
    html = (WEB / "index.html").read_text()
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    require(not BLOCK.search(blob.decode()), "Unexpected characters or secret in explorer data")
    values = {
        "SCRIPT_HASH": b64(sha256(script.encode()).digest()),
        "STYLE_HASH": b64(sha256(styles.encode()).digest()),
        "STYLE": styles,
        "SCRIPT": script,
        "LOGO": b64((ROOT / "brand/funatlas.svg").read_bytes()),
        "DATA": b64(gzip.compress(blob, compresslevel=5, mtime=0)),
    }
    for name, value in values.items():
        token = f"__{name}__"
        require(token in html, "Missing explorer template marker")
        html = html.replace(token, value)
    require(not BLOCK.search(html), "Unexpected content in explorer")
    return html.encode()


def sampling_costs(pack: Pack, stats: dict) -> dict:
    """Tie each displayed sample and its direct costs to the exact records it opens."""
    ledger = stats["pipeline_receipts"]
    counts = Counter()
    titles = set()
    for key, screening in pack.screening.items():
        app = pack.apps[key]
        label = screening.stage
        if label == "casual":
            label = "depth" if app in pack.sampled else "light"
        counts[label] += 1
        titles.add((label, app))
    by_group = Counter(label for label, _ in titles)
    stages = ledger["by_sample"]
    study = stats["sample_yield"]
    require(
        counts.keys()
        == study["samples"].keys()
        == {"steam", "supplement", "forum", "depth", "light"},
        "Missing fieldwork sample",
    )
    samples = {}
    for name, population in study["samples"].items():
        require(
            counts[name] == population["player_notes"] + population["developer_notes"]
            and by_group[name] == population["games_with_notes"],
            "Sampling filter disagrees with audit",
        )
        samples[name] = {
            "games": by_group[name],
            "notes": counts[name],
            "candidates": population["candidates"],
            "direct": stages[name]["estimated_cny"],
        }
    others = {k: v["estimated_cny"] for k, v in stages.items() if k not in samples}
    require(
        others.keys() <= {"shared", "comparisons", "chronology"}
        and abs(
            sum(r["direct"] for r in samples.values())
            + sum(others.values())
            - ledger["estimated_cny"]
        )
        < 1e-7,
        "Unreconciled fieldwork costs",
    )
    return {
        "total": ledger["estimated_cny"],
        "requests": ledger["unique_requests"],
        "incomplete": ledger["truncated_cny"],
        "shared": others.get("shared", 0),
        "links": others.get("comparisons", 0) + others.get("chronology", 0),
        "samples": samples,
        "before": study["supplement_over_original"]["games_at_ten_before"],
        "after": study["supplement_over_original"]["games_at_ten_after"],
        "added": study["discussions_over_all_steam"]["additional_games_with_player_notes"],
    }


def merged_games(first, second):
    """Count each game once. The second batch starts with the first batch's records."""
    by_app = {row["app"]: dict(row) for row in first}
    for row in second:
        previous = by_app.get(row["app"])
        if previous is None:
            by_app[row["app"]] = dict(row)
            continue
        require(
            previous["genre"] == row["genre"]
            and not previous["qualifies"]
            and previous["before"] + previous["reviews"] == row["before"]
            and previous["topics"] + previous["new_topics"] == row["topics"],
            "The second batch has the wrong starting point",
        )
        for key in ("reviews", "proposed", "new_topics"):
            previous[key] += row[key]
        previous["qualifies"] = row["qualifies"]
    return list(by_app.values())


def overview(cases, first, second):
    totals = {
        key: sum(r[key] for r in cases)
        for key in ("reviews", "proposed", "qualifies", "new_topics")
    }
    require(all(v == first[k] + second[k] for k, v in totals.items()), "Update totals disagree")
    return dict(
        games=len(cases),
        overlap=first["games"] + second["games"] - len(cases),
        passages=first["passages"] + second["passages"],
        estimated_cny=round(first["estimated_cny"] + second["estimated_cny"], 8),
        **totals,
    )


def additions(pack: Pack) -> dict:
    """Keep optional records separate from the base and each batch separately auditable."""
    original = check_supplement(pack=pack)
    state, first, one = original
    _, _, second, two = check_depth(original=original)
    keys = {o.note.key: "first" for o in first.observations}
    keys.update({o.note.key: "second" for o in second.observations})
    both = apply(apply(state, first), second).pack
    cases = merged_games(one["cases"], two["cases"])
    combined = overview(cases, one["all"]["union"], two["all"])
    groups = {
        genre: overview(
            [r for r in cases if r["genre"] == genre],
            stats["union"],
            two["by_group"][genre],
        )
        for genre, stats in one["by_group"].items()
    }
    rows = records(both, list(keys))
    require(
        len(keys) == len(rows) == combined["reviews"]
        and not keys.keys() & pack.apps.keys()
        and all(r["screening"]["stage"] == "backfill" for r in rows)
        and Counter(r["app"] for r in rows) == Counter({r["app"]: r["reviews"] for r in cases}),
        "Optional records do not match the approved edition",
    )
    for row in rows:
        row["batch"] = keys[row["key"]]
    return {
        "evidence": rows,
        "both": dict(cases=cases, all=combined, groups=groups, revision=both.revision),
        "first": dict(
            cases=one["cases"],
            assigned=selections(pack)["rules"],
            all=one["all"],
            groups=one["by_group"],
            revision=one["update"],
        ),
        "second": dict(
            cases=two["cases"], all=two["all"], groups=two["by_group"], revision=two["update"]
        ),
    }


def build(stats=None) -> bytes:
    verified = stats or audit()
    pack = expanded_pack()
    require(verified["revision"] == pack.revision, "Explorer needs the published edition")
    loops = verify_loops()
    quality = {
        "decisions": verified["outcomes"],
        "admission": verified["admission"]["checked"],
        "test": verified["precision_screen"]["reviewed_test"],
        "listing": loops["pooled_diagnostic"]["model"],
        "resolution": verified["external_recheck"],
        "costs": sampling_costs(pack, verified),
        "flow": verified["screening_flow"],
        "byGroup": {
            group: item["estimated_cny"]
            for group, item in verified["pipeline_receipts"]["by_genre"].items()
        },
        "expansion": verified["expansion"]["by_cap"],
    }
    data = build_data(pack, tsv(PUBLIC / "by-game.tsv"), quality)
    data["additions"] = additions(pack)
    readings = annotations(pack)
    for link in data["views"]:
        link["assessment"] = readings[link["positive"], link["negative"]]
    require(
        sum("screening" in r for r in data["evidence"]) == verified["outcomes"]["published"],
        "Unaccounted explorer additions",
    )
    return render(data)


def verified_file(body: bytes, revision: str, qa=ROOT / "docs/v04/studio") -> bytes:
    """Only the exact browser-tested file for this dataset may be served or released."""
    digest = sha256(body).hexdigest()
    covered = None
    for browser in ("chromium", "webkit"):
        report = json.loads((qa / f"{browser}-explorer.json").read_bytes())
        pages = report["pages"]
        if covered is None and pages:
            covered = [pages[0]["revision"], *pages[0].get("updateRevisions", [])]
        require(
            report["engine"] == browser
            and report["sha256"] == digest
            and report["mode"] == "release"
            and covered
            and len(set(covered)) == len(covered) == 3
            and revision in covered
            and [p["width"] for p in pages] == [1440, 1024, 390, 320]
            and all(
                [p["revision"], *p.get("updateRevisions", [])] == covered
                and not p["overflow"]
                and p["externalRequests"] == 0
                and p["reactionCells"] == 4
                and p["languageGroups"] == 3
                and p["samplingGroups"] == 5
                and p["screeningScopes"] == 28
                and p["depthChecks"] == 12
                and p["secondReadings"] == {"agreed": 21, "disputed": 14}
                and p["additions"]
                == {
                    "first": {"titles": 72, "reviews": 299, "qualified": 37},
                    "second": {"titles": 93, "reviews": 438, "qualified": 54},
                    "both": {"titles": 133, "reviews": 737, "qualified": 91},
                }
                and p["allocationChecks"] == 20
                and p["mechanicCells"] == 120
                and p["sourceYear"] == "2026"
                and p["sources"]
                == ["players", "discussion", "announcement", "wiki", "store", "review"]
                for p in pages
            ),
            "The data explorer differs from its browser tests or installed edition",
        )
    return body


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.out.suffix != ".html" or args.out.is_symlink():
        p.error("Choose an HTML output file")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    body = build()
    args.out.write_bytes(body)
    print(args.out, len(body), sha256(body).hexdigest())


if __name__ == "__main__":
    main()
