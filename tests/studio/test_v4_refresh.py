"""Exercise refresh commands on synthetic Steam pages, without a network or model client."""

import json
import os
import sys
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from funatlas.studio import cli, fieldwork
from funatlas.studio.fieldwork import EXPANDED, Observation
from funatlas.studio.records import Experience, Note
from funatlas.studio.updates import apply, decode, digest, initial
from scripts.studio import refresh
from scripts.studio.field.capture import normalize, write
from scripts.studio.field.replay import Candidate, read
from tests.studio.test_v4_updates import APP, CATALOG_ONLY, addition, observation


@pytest.fixture
def state(pack, monkeypatch):
    def offline(*args, **kwargs):
        pytest.fail("Unexpected network, production input or model access")

    parent = replace(
        pack,
        plan=pack.plan.model_copy(update={"pack": EXPANDED}),
        genres=dict.fromkeys(pack.catalog, "deckbuilder"),
    )

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return parent.plan.cutoff + timedelta(seconds=60)

    monkeypatch.setattr(refresh, "datetime", Clock)
    monkeypatch.setattr(refresh, "Flash", offline)
    monkeypatch.setattr(refresh, "collect", offline)
    monkeypatch.setattr(refresh, "expanded_pack", lambda: parent)
    monkeypatch.setattr(fieldwork, "expanded_pack", lambda: parent)
    monkeypatch.setattr(refresh, "verify", lambda: [{"eligible": True, "methods": ["scripted"]}])
    monkeypatch.setattr(refresh, "precision_policy", lambda: [{"eligible": True, "methods": []}])
    monkeypatch.setattr(refresh, "annotate", offline)
    monkeypatch.delenv("FUNATLAS_UPDATE", raising=False)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    return initial(parent)


def pages(folder, *, app, until, reviews=(), patch=None):
    root = folder / str(app)
    root.mkdir(parents=True, exist_ok=True)
    write(root / "recent.json", {"app": app, "until": until})
    items = [
        {
            "language": "english",
            "recommendationid": str(index + 1),
            "voted_up": True,
            "timestamp_created": created,
            "timestamp_updated": created + int(edited),
            "review": f"After the {name} reward, I liked choosing a bonus card to draw before committing to a path.",
        }
        for index, (name, created, edited) in enumerate(reviews)
    ]
    news = (
        []
        if patch is None
        else [
            {
                "appid": app,
                "gid": "92722",
                "feedname": "steam_community_announcements",
                "date": patch,
                "title": "Update 1.42",
                "contents": "Bonus draw now grants an extra choice after the first turn.",
            }
        ]
    )
    for stream in refresh.FIRST_PAGES:
        incoming = (
            {"appnews": {"appid": app, "newsitems": news}}
            if stream == "patch"
            else {"response": {"reviews": items if stream == "en-recent" else []}}
        )
        page = normalize(app, stream, incoming, until, datetime.fromtimestamp(until, UTC))
        write(root / f"{stream}.json", page)


def sample(state, folder):
    cutoff = int(state.original_cutoff.timestamp())
    until = cutoff + 12
    write(folder / "scope.json", {"apps": [APP], "until": until})
    pages(folder / "steam", app=APP, until=until, reviews=[("sample", cutoff + 2, False)])
    return until


def scripted(fragments, app, folder, meter, policy):
    assert meter is None and policy == ["scripted"]
    rows = []
    for fragment in fragments:
        note = Note(
            key=fragment.key,
            source=fragment.source.key,
            digest=fragment.source.sha256,
            span=fragment.span,
            kind="reaction",
            topics=["draw"],
            statement="One player liked selecting a bonus draw before committing to a path.",
            limit="The report belongs to this player.",
            experience=Experience(mechanic="Bonus draw", stance="positive", review="verified"),
        )
        row = Observation(app=app, source=fragment.source, note=note, sample=fragment.stratum)
        rows.append(Candidate(fragment, row))
    return rows, []


def test_invalid_capture_scope_and_expired_cutoff_fail_before_network(state, tmp_path):
    t = int(state.original_cutoff.timestamp())
    for apps, until in [
        ([], None),
        ([APP, APP], None),
        ([4294967295], None),
        ([APP], 0),
        ([APP], t),
        ([APP], t + 61),
    ]:
        with pytest.raises(ValueError):
            refresh.capture(state, tmp_path, apps, until, 1.0)
    assert not list(tmp_path.iterdir())


def test_resume_keeps_the_exact_app_list_and_through_time(state, tmp_path, monkeypatch):
    trace = []

    def capture(folder, apps, *, until, recent, pause):
        trace.append((apps, until, recent, pause))
        if len(trace) > 1:
            for app in apps:
                pages(folder, app=app, until=until)

    monkeypatch.setattr(refresh, "collect", capture)
    t = int(state.original_cutoff.timestamp())
    apps = [APP, CATALOG_ONLY]
    with pytest.raises(RuntimeError, match="incomplete"):
        refresh.capture(state, tmp_path, apps, t + 15, 1.2)
    for request, cutoff in [(apps, t + 16), (apps, 0), (apps[::-1], None)]:
        with pytest.raises(ValueError, match="fresh folder"):
            refresh.capture(state, tmp_path, request, cutoff, 1.2)
    refresh.capture(state, tmp_path, apps, None, 1.2)
    assert trace == [(apps, t + 15, True, 1.2)] * 2


def test_only_genuinely_new_material_reaches_extraction(state, tmp_path):
    previous = apply(state, addition(state, observation(state), through=10))
    t = int(state.original_cutoff.timestamp())
    reviews = [
        ("old", t, False),
        ("early", t + 5, False),
        ("edge", t + 10, False),
        ("new", t + 11, False),
        ("last", t + 12, False),
        ("edited", t + 11, True),
        ("future", t + 13, False),
    ]
    pages(tmp_path, app=APP, until=t + 12, reviews=reviews, patch=t + 5)
    fragments, counts = refresh.fresh(previous, APP, tmp_path, t + 12)
    assert counts["received"] == 8
    assert sorted((f.source.channel, f.source.created - t) for f in fragments) == [
        ("announcement", 5),
        ("review", 11),
        ("review", 12),
    ]
    assert not any("edited" in f.text for f in fragments)


@pytest.mark.parametrize("corrupt", ["marker", "until", "fetch", "body", "missing"])
def test_corrupt_capture_cannot_be_staged(state, tmp_path, corrupt):
    until = sample(state, tmp_path)
    root = tmp_path / "steam" / str(APP)
    path = root / ("recent.json" if corrupt == "marker" else "en-recent.json")
    data = read(path)
    if corrupt in ("marker", "until"):
        data["until"] -= 1
    if corrupt == "fetch":
        data["fetched"] = datetime.fromtimestamp(until - 2, UTC).isoformat()
    if corrupt == "body":
        data["records"][0]["text"] += " Hidden edit."
    write(path, data)
    if corrupt == "missing":
        path.unlink()
    with pytest.raises(ValueError):
        refresh.stage(state, tmp_path)
    assert not (tmp_path / "candidate.json").exists()


def test_admission_failure_and_empty_result_never_publish(state, tmp_path, monkeypatch):
    sample(state, tmp_path)
    monkeypatch.setattr(refresh, "annotate", lambda *args: ([], []))
    refresh.stage(state, tmp_path)
    assert not (tmp_path / "candidate.json").exists()
    assert read(tmp_path / "accounting.json")["counts"]["new_windows"] == 1
    monkeypatch.setattr(refresh, "verify", lambda: [{"eligible": False}])
    with pytest.raises(ValueError, match="eligible"):
        refresh.stage(state, tmp_path)


def test_refresh_inherits_the_precision_winner_and_records_failed_checks(
    state, tmp_path, monkeypatch
):
    sample(state, tmp_path)
    monkeypatch.setattr(refresh, "annotate", scripted)
    monkeypatch.setattr(
        refresh, "precision_policy", lambda: [{"eligible": True, "methods": ["deliberation"]}]
    )

    def reject(item, methods, folder, meter):
        assert methods == ["deliberation"] and folder == tmp_path and meter is None
        return {"checks": [{"verdict": "incomplete", "calls": [{"finish": "length"}]}]}

    monkeypatch.setattr(refresh, "qualify", reject)
    refresh.stage(state, tmp_path)
    assert not (tmp_path / "candidate.json").exists()
    data = read(tmp_path / "accounting.json")
    assert data["precision"] == ["deliberation"]
    assert data["counts"]["precision_rejected"] == data["counts"]["before_precision"] == 1
    assert data["calls"][-1]["finish"] == "length"


def test_changed_or_missing_receipt_replay_blocks_approval(state, tmp_path, monkeypatch):
    sample(state, tmp_path)
    monkeypatch.setattr(refresh, "annotate", scripted)
    refresh.stage(state, tmp_path)
    path = tmp_path / "candidate.json"
    raw = path.read_bytes()
    candidate = decode(raw)
    assert candidate.observations[0].note.experience.review == "model-checked"
    assert b"After the sample reward" not in raw and b"recommendationid" not in raw
    folder = tmp_path / "archive"
    with pytest.raises(ValueError):
        refresh.authorize(state, tmp_path, folder, "0" * 64)
    # An operator cannot silently rewrite one paraphrase, even with a matching new hash.
    path.write_bytes(raw.replace(b"liked selecting", b"disliked selecting"))
    altered = decode(path.read_bytes())
    with pytest.raises(ValueError):
        refresh.authorize(state, tmp_path, folder, digest(altered))
    path.write_bytes(raw)
    monkeypatch.setattr(refresh, "annotate", lambda *args: ([], []))
    with pytest.raises(ValueError):
        refresh.stage(state, tmp_path)
    with pytest.raises(ValueError):
        refresh.authorize(state, tmp_path, folder, digest(candidate))
    assert not folder.exists() and path.read_bytes() == raw


def test_offline_cli_replay_select_and_rollback_without_install(
    state, tmp_path, monkeypatch, capsys
):
    sample(state, tmp_path)
    monkeypatch.setattr(refresh, "annotate", scripted)
    private = ["refresh", "--private", str(tmp_path)]
    folder = tmp_path / "archive"
    previous = os.umask(0o077)
    try:
        for _ in range(2):
            monkeypatch.setattr(sys, "argv", [*private, "stage"])
            refresh.main()
        raw = (tmp_path / "candidate.json").read_bytes()
        revision = digest(decode(raw))
        monkeypatch.setattr(
            sys, "argv", [*private, "approve", "--directory", str(folder), "--expected", revision]
        )
        refresh.main()
    finally:
        os.umask(previous)
    capsys.readouterr()
    approved = folder / (revision + ".json")
    assert approved.read_bytes() == raw and refresh.snapshot().pack is state.pack

    def stats():
        monkeypatch.setattr(sys, "argv", ["funatlas-studio", "--expanded", "stats"])
        cli.main()
        return json.loads(capsys.readouterr().out)

    original = stats()
    monkeypatch.setenv("FUNATLAS_UPDATE", str(approved))
    assert refresh.snapshot().pack.revision == revision
    child = stats()
    assert child["dataset"] == revision and child["anchors"] == original["anchors"] + 1
    monkeypatch.delenv("FUNATLAS_UPDATE")
    assert stats() == original
