"""The standalone browser and agent brief must retain scope, checks and attribution."""

import base64
import gzip
import json
import re
from hashlib import sha256

import pytest

from scripts.studio.evidence_desk import data as desk


@pytest.fixture(scope="module")
def library():
    return desk.dataset()


def test_full_export_has_consistent_counts_pairs_and_embedded_bytes(library):
    doc = desk.render(library).decode()
    assert "connect-src 'none'" in doc and "default-src 'none'" in doc
    assert "unsafe-inline" not in doc
    for tag in ["style", "script"]:
        code = re.search(f"<{tag}>(.*?)</{tag}>", doc, re.S)[1]
        digest = base64.b64encode(sha256(code.encode()).digest()).decode()
        assert f"'sha256-{digest}'" in doc
    raw = re.search(r'<script id="embedded" [^>]+>(.*?)</script>', doc)[1]
    embedded = json.loads(gzip.decompress(base64.b64decode(raw, validate=True)))
    assert embedded == json.loads(json.dumps(library))
    rows = {r["key"]: r for r in library["evidence"]}
    apps = {g["app"]: g for g in library["games"]}
    assert library["version"]["counts"] == {"catalog": len(apps), "searchable": len(rows)}
    assert all(r["game"] == apps[r["app"]]["game"] for r in rows.values())
    assert library["contrasts"]
    for view in library["contrasts"]:
        pos, neg = (rows[view[k]] for k in ("positive", "negative"))
        assert pos["app"] == neg["app"]
        assert pos["experience"]["stance"] == "positive"
        assert neg["experience"]["stance"] == "negative"
    assert {x["source"] for x in rows.values()} == {
        "discussion",
        "store",
        "wiki",
        "review",
        "announcement",
    }


def test_inert_payload_and_url_policy():
    needle = '</script><b id="injected">text</b><script>'
    assert needle not in desk.render({"game": needle}).decode()
    for bad in (
        "javascript:alert(1)",
        "https://itch.io@example.org/game",
        "https://itch.io:443/",
        "https://itch.io\\@attack.example.org/",
        "https://itch.io/\tfoo",
        "http://itch.io/",
    ):
        with pytest.raises(ValueError):
            desk.check_link(bad)
    desk.check_link("https://itch.io/game")


def example(library):
    wiki = next(r for r in library["evidence"] if r.get("wiki"))
    action = next(
        r for r in library["evidence"] if r.get("highlight", {}).get("type") == "behavior"
    )
    return {
        "format": desk.BRIEF_FORMAT,
        "dataset": library["version"]["dataset"],
        "maker": {"question": "What did they do?", "constraint": "Keep hints optional."},
        "wiki_notice": library["notice"],
        "references": [{k: r[k] for k in desk.BRIEF_FIELDS if k in r} for r in [wiki, action]],
    }


def test_brief_matches_the_pinned_references(library):
    data = example(library)
    assert desk.verify(desk.canonical(data), library) == 2
    data["maker"]["question"] = "Changed question"
    assert desk.verify(desk.canonical(data), library) == 2
    del data["wiki_notice"]
    with pytest.raises(ValueError):
        desk.verify(desk.canonical(data), library)
    data["references"].pop(0)
    assert desk.verify(desk.canonical(data), library) == 1
    for key in (
        "limit",
        "statement",
        "url",
        "digest",
        "span",
        "source",
        "app",
        "key",
        "game",
        "recorded",
        "wiki",
    ):
        doc = example(library)
        del doc["references"][0][key]
        with pytest.raises(ValueError):
            desk.verify(desk.canonical(doc), library)
    for key in ("highlight", "snapshot_check"):
        doc = example(library)
        del doc["references"][1][key]
        with pytest.raises(ValueError):
            desk.verify(desk.canonical(doc), library)


def test_tampering_duplicate_keys_and_wrong_versions_fail(library):
    data = example(library)
    row = data["references"][0]
    for changed in [
        dict(data, dataset="0" * 64),
        dict(data, format="unknown"),
        dict(data, hidden="unverified"),
        dict(data, references=[]),
        dict(data, references=[row] * 2),
        dict(data, references=[row] * 9),
        dict(data, references=[dict(row, app=float(row["app"]))]),
        dict(data, references=[dict(row, wiki=dict(row["wiki"], credit="wrong"))]),
        dict(data, maker={"question": "x" * 501, "constraint": ""}),
        dict(data, maker={"question": "x\x00", "constraint": ""}),
        dict(data, maker={"question": "text", "constraint": False}),
    ]:
        with pytest.raises(ValueError):
            desk.verify(desk.canonical(changed), library)
    with pytest.raises(ValueError):
        desk.verify(b'{"format":"ignored",' + desk.canonical(data)[1:], library)
    with pytest.raises(ValueError):
        desk.verify(b" " * desk.MAX_BYTES + b"{}", library)
