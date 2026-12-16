"""The public latency run measures complete requests, with no hosted tools or runtime overlays."""

from collections import Counter
from copy import deepcopy

import pytest

from scripts.studio import v4_latency as bench


def test_transport_and_workload_exclude_the_account_and_fresh_questions(monkeypatch):
    for k in (
        "DEEPSEEK_API_KEY",
        "FUNATLAS_PROJECT",
        "FUNATLAS_UPDATE",
        "FUNATLAS_AUTHORIZED_REPORT",
    ):
        monkeypatch.setenv(k, "must-not-propagate")
    env = bench.stdio("v04").env
    assert env["FUNATLAS_EDITION"] == "v04" and "must-not-propagate" not in env.values()
    common = list(bench.workload("v03", "test"))
    expanded = list(bench.workload("v04", "test"))
    assert [r for r in expanded if r[0] in {x for x, _ in common}] == common
    assert Counter(name for name, _ in expanded) == {
        "find_examples": 41,
        "browse_games": 41,
        "inspect_evidence": 41,
        "compare_player_views": 11,
        "inspect_change_context": 11,
    }
    assert bench.timing(list(range(1, 21))) == {
        "n": 20,
        "median_ms": 10.5,
        "p95_ms": 19,
        "max_ms": 20,
    }


def test_latency_report_rejects_dropped_or_different_responses():
    runs = [
        dict(
            version=v,
            edition=v,
            tools=list(bench.KINDS),
            handshake_ms=1,
            inventory_ms=2,
            responses_sha256="test",
            calls=[
                dict(tool=k, ms=3, count=1, structured_bytes=30) for k, _ in bench.workload(v, v)
            ],
        )
        for v in bench.ORDER
    ]
    summary = bench.summarize(runs)
    assert summary["v04"]["tools"]["find_examples"]["n"] == 123
    altered = deepcopy(runs)
    altered[-1]["responses_sha256"] = "changed"
    with pytest.raises(ValueError, match="Responses"):
        bench.summarize(altered)
    runs[1]["calls"].pop()
    with pytest.raises(ValueError, match="workload"):
        bench.summarize(runs)
