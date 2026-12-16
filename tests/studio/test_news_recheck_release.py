"""Replay the actual published ledger without access to the archive or private ratings."""

from collections import Counter
from dataclasses import replace

import pytest

from research.data_recovery import news_draw, news_edition, news_inventory, news_recheck
from research.data_recovery import news_recheck_draw as draw
from research.data_recovery import news_recheck_release as release
from research.data_recovery.receipts import canonical, digest
from research.evidence_loop.editions import parent
from scripts.studio.field.decision_ledger import decode


@pytest.fixture(scope="module")
def confirmed():
    return news_edition.load(parent(), "confirmation")


def test_public_replay_requires_no_private_inputs_and_preserves_dates(confirmed, monkeypatch):
    def private(*args, **kwargs):
        pytest.fail("Private input opened")

    for module, name in (
        (draw, "prepare"),
        (news_draw, "readings"),
        (news_inventory, "candidates"),
    ):
        monkeypatch.setattr(module, name, private)
    manifest, child = news_recheck.verify(confirmed)
    assert digest(release.MANIFEST.read_bytes()) == news_recheck.MANIFEST_SHA
    assert news_recheck.DOCUMENT.read_bytes() == news_recheck.render(manifest)
    assert not confirmed.high_water and not child.high_water
    assert confirmed.original_cutoff == child.original_cutoff == child.pack.plan.cutoff
    assert confirmed.pack.revision != child.pack.revision
    assert confirmed.pack.changes.items() <= child.pack.changes.items()
    assert confirmed.pack.notes.items() <= child.pack.notes.items()
    additions = child.pack.changes.keys() - confirmed.pack.changes.keys()
    assert len(additions) == manifest["published"]
    assert not additions & confirmed.pack.notes.keys()
    assert manifest["games"] == len({child.pack.apps[k] for k in additions})
    assert manifest["changes_after"] == len(child.pack.changes)
    assert manifest["games_after"] == len({child.pack.apps[k] for k in child.pack.changes})
    assert manifest["inputs"] == len(manifest["excluded"]) + len(additions) == 621
    assert manifest["by_reason"] == Counter(manifest["excluded"].values())
    assert manifest["controls"] == manifest["by_reason"]["prior-pair"] == 89
    assert manifest["eligible"] == manifest["second"] - manifest["controls_passed"]
    assert manifest["eligible"] == manifest["prior"] - manifest["by_reason"]["second-pair"]
    for field in (
        "inputs",
        "approved",
        "prior",
        "second",
        "eligible",
        "published",
        "before_release",
    ):
        assert manifest[field] == sum(cohort[field] for cohort in manifest["cohorts"].values())


@pytest.mark.parametrize("attack", ["reading", "result", "omit", "order", "exclusions", "extra"])
def test_resealing_a_modified_edition_cannot_hide_drift(confirmed, monkeypatch, tmp_path, attack):
    folder = tmp_path / "public"
    folder.mkdir()
    manifest = decode(release.MANIFEST.read_bytes())
    lines = release.DATA.read_bytes().splitlines(keepends=True)
    first = decode(lines[0])
    if attack in ("reading", "result"):
        first["reading" if attack == "reading" else "first_result"] = "0" * 64
        lines[0] = canonical(first) + b"\n"
    elif attack == "omit":
        lines.pop(0)
        manifest["published"] -= 1
        manifest["excluded"][first["id"]] = "unclear-subject"
    elif attack == "order":
        lines[0], lines[1] = lines[1], lines[0]
    elif attack == "exclusions":
        manifest["excluded"].popitem()
    else:
        (folder / "unexpected").touch()
    data = b"".join(lines)
    manifest["data"] = digest(data)
    raw = canonical(manifest) + b"\n"
    monkeypatch.setattr(release, "FOLDER", folder)
    monkeypatch.setattr(release, "MANIFEST", folder / "manifest.json")
    monkeypatch.setattr(release, "DATA", folder / "observations.jsonl")
    release.DATA.write_bytes(data)
    release.MANIFEST.write_bytes(raw)
    monkeypatch.setattr(news_recheck, "MANIFEST_SHA", digest(raw))
    with pytest.raises(ValueError, match="verification failed"):
        news_recheck.replay(confirmed)


def test_unconfirmed_and_live_parents_fail(confirmed):
    one = next(iter(confirmed.pack.changes))
    changes = confirmed.pack.changes.copy()
    del changes[one]
    wrong = replace(confirmed, pack=replace(confirmed.pack, changes=changes))
    with pytest.raises(ValueError, match="verification failed"):
        news_recheck.summary(wrong)
    cursor = {(confirmed.pack.apps[one], "announcement"): confirmed.original_cutoff}
    with pytest.raises(ValueError, match="verification failed"):
        news_recheck.replay(replace(confirmed, high_water=cursor))
