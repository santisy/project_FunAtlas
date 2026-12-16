"""Data never becomes executable markup. The browser contract binds every tested byte."""

import base64
import gzip
import json
import re
from hashlib import sha256

import pytest

from scripts.studio.field.atlas import render, trusted, verified_file
from scripts.studio.field.lineage import SHEETS
from scripts.studio.field.screening import derive


def test_offline_data_is_inert_and_hashes_cover_only_programs():
    data = {"title": '</script><img src="x" onerror="bad()">', "example": "Café \u2028"}
    first = render(data)
    assert first == render(data)
    html = first.decode()
    assert data["title"] not in html
    assert "unsafe-inline" not in html and "default-src 'none'" in html
    for tag in ("style", 'script type="module"'):
        body = html.partition(f"<{tag}>")[2].partition("</" + tag.split()[0] + ">")[0]
        assert (
            body and f"'sha256-{base64.b64encode(sha256(body.encode()).digest()).decode()}'" in html
        )
    payload = re.search(r'id="payload">([a-zA-Z0-9+/=]+)</script>', html)[1]
    assert json.loads(gzip.decompress(base64.b64decode(payload))) == data
    with pytest.raises(ValueError, match="Unexpected"):
        render({"token": "sk-" + "0" * 35})


@pytest.mark.parametrize(
    "bad",
    [
        "javascript:alert(1)",
        "http://store.steampowered.com/app/1",
        "https://itch.io@other.invalid/",
        "https://lemmy.world.example/post/1",
    ],
)
def test_only_fixed_https_hosts_are_allowed(bad):
    with pytest.raises(ValueError, match="host"):
        trusted(bad)
    good = "https://store.steampowered.com/app/1/"
    assert trusted(good) == good


def test_shell_cannot_mount_different_or_untested_release(tmp_path):
    body = b"offline study"
    report = dict(
        mode="release",
        sha256=sha256(body).hexdigest(),
        pages=[
            dict(
                width=w,
                overflow=False,
                externalRequests=0,
                reactionCells=4,
                secondReadings={"agreed": 21, "disputed": 14},
                additions={
                    "first": {"titles": 72, "reviews": 299, "qualified": 37},
                    "second": {"titles": 93, "reviews": 438, "qualified": 54},
                    "both": {"titles": 133, "reviews": 737, "qualified": 91},
                },
                languageGroups=3,
                samplingGroups=5,
                screeningScopes=28,
                depthChecks=12,
                allocationChecks=20,
                mechanicCells=120,
                sourceYear="2026",
                revision="version",
                updateRevisions=["round-1", "round-2"],
                sources=["players", "discussion", "announcement", "wiki", "store", "review"],
            )
            for w in (1440, 1024, 390, 320)
        ],
    )

    def save(name):
        (tmp_path / f"{name}-explorer.json").write_text(json.dumps(dict(report, engine=name)))

    save("chromium")
    save("webkit")
    assert verified_file(body, "version", tmp_path) == body
    assert verified_file(body, "round-1", tmp_path) == body
    assert verified_file(body, "round-2", tmp_path) == body
    report["pages"][1]["updateRevisions"] = ["round-1", "unverified"]
    save("webkit")
    with pytest.raises(ValueError, match="browser tests"):
        verified_file(body, "round-2", tmp_path)
    report["pages"][1]["updateRevisions"] = ["round-1", "round-2"]
    save("webkit")
    for raw, revision in ((body, "old"), (body + b"tampered", "version")):
        with pytest.raises(ValueError, match="browser tests"):
            verified_file(raw, revision, tmp_path)
    report["pages"][1]["externalRequests"] = 1
    save("webkit")
    with pytest.raises(ValueError, match="browser tests"):
        verified_file(body, "version", tmp_path)


def test_record_history_attaches_only_to_released_items(tmp_path):
    (tmp_path / "decisions.tsv").write_text(
        "key\tstage\tsample\toutcome\n"
        "ok\tforum\tdiscussion\tpublished\nheld\tsteam\ten-up\tvalidation\n"
    )
    (tmp_path / "refinement.jsonl").write_text(
        '{"key":"ok","index":{"status":"agree"},"fields":{"status":"ok"}}\n'
    )
    decision = {
        "key": "ok",
        "checks": [
            {
                "key": "ok",
                "verdict": "pass",
                "calls": [{"finish": "stop", "input_sha256": "a" * 64}],
            }
        ],
    }
    (tmp_path / "precision.jsonl").write_text(json.dumps(decision))
    for name in SHEETS:
        (tmp_path / f"{name}.tsv").write_text("key\tdecision\nheld\thold\n")
    (tmp_path / "confirmation.tsv").write_text("key\tdecision\nok\tpass\n")
    result = derive(tmp_path, tmp_path)
    assert list(result) == ["ok"] and result["ok"].final_request_sha256 == "a" * 64
    assert result["ok"].assistant_checks == ("confirmation",)
    (tmp_path / "precision-test.tsv").write_text("key\tdecision\nok\thold\n")
    with pytest.raises(ValueError, match="Held"):
        derive(tmp_path, tmp_path)


def test_fieldwork_costs_separate_direct_shared_and_link_charges():
    from types import SimpleNamespace

    from scripts.studio.field.atlas import sampling_costs

    labels = ["steam", "supplement", "depth", "light", "forum"]
    pack = SimpleNamespace(
        apps=dict(zip(labels, [1, 1, 2, 3, 4], strict=True)),
        sampled={2},
        screening={
            key: SimpleNamespace(stage="casual" if key in {"depth", "light"} else key)
            for key in labels
        },
    )
    sample = dict(player_notes=1, developer_notes=0, games_with_notes=1, candidates=5)
    groups = {k: {"estimated_cny": 1.0} for k in [*labels, "shared", "comparisons", "chronology"]}
    stats = dict(
        pipeline_receipts=dict(
            by_sample=groups, estimated_cny=8, unique_requests=40, truncated_cny=0.1
        ),
        sample_yield=dict(
            samples={k: sample.copy() for k in labels},
            supplement_over_original=dict(games_at_ten_before=2, games_at_ten_after=9),
            discussions_over_all_steam=dict(additional_games_with_player_notes=1),
        ),
    )
    costs = sampling_costs(pack, stats)
    assert (costs["total"], costs["shared"], costs["links"]) == (8, 1, 2)
    assert costs["samples"]["depth"] == dict(games=1, notes=1, candidates=5, direct=1)
    groups["chronology"]["estimated_cny"] += 0.1
    with pytest.raises(ValueError, match="Unreconciled"):
        sampling_costs(pack, stats)
    stats["sample_yield"]["samples"]["light"]["games_with_notes"] += 1
    with pytest.raises(ValueError, match="disagrees"):
        sampling_costs(pack, stats)


def test_source_text_reuse_cannot_inflate_coverage():
    from types import SimpleNamespace

    from scripts.studio.field.audit import document_counts

    pack = SimpleNamespace(anchors={1: list("abcde")}, notes={}, sources={})
    for key, role, digest, tag in (
        ("a", "review", "first", "refund"),
        ("b", "review", "first", "turn"),
        ("c", "discussion", "first", "refund"),
        ("d", "discussion", "second", "other"),
        ("e", "announcement", "third", "another"),
    ):
        pack.sources[key] = SimpleNamespace(channel=role, sha256=digest)
        pack.notes[key] = SimpleNamespace(source=key, topics=[tag])
    assert document_counts(pack, 1) == {
        "player_documents": 2,
        "review_documents": 1,
        "review_topics": 2,
    }
    assert document_counts(pack, 2) == {
        "player_documents": 0,
        "review_documents": 0,
        "review_topics": 0,
    }
