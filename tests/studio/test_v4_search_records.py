"""The search reports can be checked without rerunning PostgreSQL or an encoder."""

from copy import deepcopy
from dataclasses import replace

import pytest

from funatlas.encoder_assets import MODEL_REV
from funatlas.studio.discovery import topic_coverage
from funatlas.studio.indexing import edition_id
from scripts.studio import v4_index as index
from scripts.studio import v4_statistics as stats


def search():
    timings = {"q": [2_000_000, 4_000_000, 3_000_000]}
    all_keys = {"q": ["a", "b", "c"]}
    one = {"q": ["a", "b"]}
    runs = {
        "exact": {
            "all": index.score(all_keys, all_keys, timings),
            "one_title": index.score(one, one, timings),
        }
    }
    for ef, mode in index.SEARCHES:
        runs[f"hnsw-{ef}-{mode}"] = {
            "all": index.score({"q": ["a", "b"]}, all_keys, timings),
            "one_title": index.score({"q": []}, one, timings),
        }
    return dict(records=3, questions=1, neighbors=40, repetitions=3, runs=runs)


def check(report):
    index.verify_search(report, {"a": 1, "b": 1, "c": 2}, [{"id": "q", "key": "a"}])


def test_report_counts_empty_queries_and_short_lists():
    report = search()
    check(report)
    rows = report["runs"]["hnsw-40-off"]
    assert rows["all"]["summary"]["overlap_at_5"] == pytest.approx(2 / 3)
    scoped = rows["one_title"]["summary"]
    assert scoped["empty"] == scoped["underfilled"] == 1
    assert scoped["median_ms"] == 3 and scoped["overlap_at_40"] == 0


@pytest.mark.parametrize(
    "change, message",
    [
        ({"keys": ["c"]}, "outside query scope"),
        ({"keys": ["a", "a"]}, "Duplicate"),
        ({"overlap_at_5": 1}, "Changed query"),
        ({"elapsed_ns": [1, 2]}, "timings"),
        ({"elapsed_ns": [1, 2, 3]}, "Changed query"),
    ],
)
def test_search_replay_rejects_corrupt_results(change, message):
    report = search()
    report["runs"]["hnsw-40-off"]["one_title"]["cases"][0].update(change)
    with pytest.raises(ValueError, match=message):
        check(report)


def test_query_coverage_and_all_analysis_trials_are_required(pack):
    sample = replace(pack, genres=dict.fromkeys(pack.catalog, "deckbuilder"))
    probe = {"games": len(sample.catalog), "response_sha256": "a" * 64, "ms": 2}
    report = dict(
        edition=edition_id(sample, MODEL_REV),
        trials=[
            dict(upgrade=flag, before=probe, warm=probe, after=probe, analyze_ms=1)
            for flag in stats.ORDER
        ],
        topic_check=stats.coverage_record(sample.revision, topic_coverage(sample)),
    )
    stats.verify_record(sample, report)
    broken = deepcopy(report)
    broken["trials"][3]["warm"] = {**probe, "response_sha256": "b" * 64}
    with pytest.raises(ValueError, match="response"):
        stats.verify_record(sample, broken)
    report["topic_check"]["queries"] -= 1
    with pytest.raises(ValueError, match="coverage"):
        stats.verify_record(sample, report)
