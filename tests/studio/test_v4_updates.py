"""Exercise manual Steam additions against archived fixtures and disposable directories."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta, timezone
from hashlib import sha256

import pytest
from pydantic import ValidationError

from funatlas.db import database
from funatlas.studio.discovery import cite
from funatlas.studio.fieldwork import EXPANDED, Observation
from funatlas.studio.indexing import edition_id, publish
from funatlas.studio.records import Experience, Note, Transition
from funatlas.studio.service import pin
from funatlas.studio.sources import Source, Span
from funatlas.studio.updates import (
    Delta,
    Window,
    apply,
    approve,
    decode,
    digest,
    encode,
    initial,
    load,
)

APP = 646570
CATALOG_ONLY = 432380
DAY = 86_400


@pytest.fixture
def baseline(pack):
    # No production update, acquisition or hosted model is needed.
    plan = pack.plan.model_copy(update={"pack": EXPANDED})
    return initial(replace(pack, plan=plan, genres=dict.fromkeys(pack.catalog, "deckbuilder")))


def observation(
    state,
    *,
    app=APP,
    body=b"Fixture body.",
    created=2,
    fetched=2 * DAY,
    patch=False,
    gid="99001",
    edited=False,
    start=0,
    end=None,
):
    end = len(body) if end is None else end
    game = state.pack.games[app].key if app in state.pack.games else f"g{app}"
    stamp = state.original_cutoff + timedelta(seconds=created)
    document = sha256(body).hexdigest()
    span = Span(start=start, end=end, sha256=sha256(body[start:end]).hexdigest())
    assert span.check(body)
    prefix = "n" if patch else "r"
    source = Source(
        key=f"{game}-{prefix}{document[:14]}",
        game=game,
        channel="announcement" if patch else "review",
        language="unknown" if patch else "english",
        gid=gid if patch else None,
        created=int(stamp.timestamp()),
        updated=None if patch else int(stamp.timestamp()) + int(edited),
        sha256=document,
        nbytes=len(body),
        fetched=state.original_cutoff + timedelta(seconds=fetched),
        recommended=None if patch else True,
    )
    note = Note(
        key=f"{source.key}-{span.sha256[:10]}",
        source=source.key,
        digest=document,
        span=span,
        kind="change" if patch else "report",
        topics=["draw"],
        statement="A bonus draw was added." if patch else "One player liked the extra draw.",
        limit="Only this historical record.",
        experience=None
        if patch
        else Experience(mechanic="Bonus draw", stance="positive", review="model-checked"),
        version=f"Announcement {stamp.date()}" if patch else None,
    )
    transition = (
        Transition(
            note=note.key, phase="draw", operator="grant", when=note.version, effect=note.statement
        )
        if patch
        else None
    )
    return Observation(
        app=app,
        source=source,
        note=note,
        transition=transition,
        sample="patch" if patch else "en-up",
    )


def addition(state, *observations, through=10):
    windows = [
        Window(
            app=app,
            channel=channel,
            after=state.cutoff(app, channel),
            through=state.original_cutoff + timedelta(seconds=through),
        )
        for app, channel in sorted({(r.app, r.source.channel) for r in observations})
    ]
    return Delta(
        base=state.base,
        parent=state.pack.revision,
        windows=windows,
        observations=list(observations),
    )


def test_app_and_channel_clocks_are_independent_and_existing_records_survive(baseline, pack):
    with pytest.raises(ValueError, match="expanded"):
        initial(pack)
    assert load(baseline.pack).pack is baseline.pack
    original = baseline.pack
    before = original.stats()
    code = "spire-en11-2"
    old = cite(original, code)
    review = observation(baseline)
    first = addition(baseline, review, through=DAY + 3)
    updated = apply(baseline, first)
    assert updated.pack.revision == digest(first)
    assert updated.pack.revision != original.revision
    assert updated.cutoff(APP, "review") == first.windows[0].through
    assert (
        updated.cutoff(APP, "announcement")
        == updated.cutoff(CATALOG_ONLY, "review")
        == original.plan.cutoff
    )
    change = observation(updated, body=b"New patch.", patch=True)
    second = addition(updated, change, through=DAY)
    latest = apply(updated, second)
    assert latest.pack.plan.cutoff == updated.pack.plan.cutoff
    assert latest.cutoff(APP, "announcement") == second.windows[0].through
    assert latest.pack.games[APP].news_before == second.windows[0].through.date()
    assert latest.pack.changes[change.note.key] == change.transition
    assert latest.pack.anchors[APP] == [*original.anchors[APP], review.note.key, change.note.key]
    assert latest.pack.views is original.views and cite(latest.pack, code) == old
    assert latest.pack.stats()["anchors"] == before["anchors"] + 2
    assert original.stats() == before and review.note.key not in original.apps
    assert change.note.key not in updated.pack.apps
    # A caller changing its own mutable input cannot modify the approved projection.
    review.note.topics.append("economy")
    assert updated.pack.notes[review.note.key].topics == ["draw"]
    with pytest.raises(TypeError):
        updated.high_water[APP, "review"] = original.plan.cutoff


def test_first_observation_for_a_catalog_only_game_does_not_change_its_group(baseline):
    assert CATALOG_ONLY not in baseline.pack.games
    item = observation(baseline, app=CATALOG_ONLY)
    result = apply(baseline, addition(baseline, item))
    assert result.pack.games[CATALOG_ONLY].key == f"g{CATALOG_ONLY}"
    assert result.pack.anchors[CATALOG_ONLY] == [item.note.key]
    assert result.pack.genres == baseline.pack.genres
    assert result.pack.stats()["catalog_only"] == baseline.pack.stats()["catalog_only"] - 1
    assert cite(result.pack, item.note.key).game == baseline.pack.catalog[CATALOG_ONLY].title
    assert result.cutoff(CATALOG_ONLY, "announcement") == baseline.original_cutoff


def test_explicit_nonempty_utc_windows(baseline):
    t = baseline.original_cutoff
    end = t + timedelta(seconds=10)
    for after in (
        t.replace(tzinfo=None),
        t.astimezone(timezone(timedelta(hours=3))),
        t.replace(microsecond=1),
        end,
    ):
        with pytest.raises(ValidationError):
            Window(app=APP, channel="review", after=after, through=end)
    for channel in ("wiki", "discussion", "listing"):
        with pytest.raises(ValidationError):
            Window(app=APP, channel=channel, after=t, through=end)
    item = observation(baseline)
    delta = addition(baseline, item)
    window = delta.windows[0]
    for windows in ([], [window, window], [window.model_copy(update={"channel": "announcement"})]):
        with pytest.raises(ValidationError):
            Delta(base=baseline.base, parent=baseline.base, windows=windows, observations=[item])
    with pytest.raises(ValueError):
        baseline.cutoff(4294967295, "review")


@pytest.mark.parametrize(
    "bad",
    [
        {"created": 0},
        {"created": 11},
        {"edited": True},
        {"fetched": 9},
        {"created": 0, "patch": True},
    ],
)
def test_historical_edited_and_late_sources_are_rejected(baseline, bad):
    row = observation(baseline, **bad)
    with pytest.raises(ValueError, match="Out-of-window"):
        apply(baseline, addition(baseline, row))


def test_exact_upper_bound_and_no_lost_or_repeated_seconds(baseline):
    row = observation(baseline, created=10, fetched=10)
    first = addition(baseline, row)
    current = apply(baseline, first)
    next_row = observation(current, body=b"Next.", created=11)
    second = addition(current, next_row, through=15)
    assert next_row.note.key in apply(current, second).pack.notes
    for gap in (-1, 1):
        window = second.windows[0]
        bad = window.model_copy(update={"after": window.after + timedelta(seconds=gap)})
        with pytest.raises(ValueError, match="previous stream"):
            apply(current, second.model_copy(update={"windows": [bad]}))
    for broken in (first, second.model_copy(update={"base": "0" * 64})):
        with pytest.raises(ValueError, match="base or parent"):
            apply(current, broken)


def test_game_identity_topic_and_nested_model_revalidation(baseline):
    row = observation(baseline)
    for bad in [
        row.model_copy(update={"app": CATALOG_ONLY}),
        row.model_copy(update={"note": row.note.model_copy(update={"topics": ["made-up"]})}),
        row.model_copy(
            update={
                "note": row.note.model_copy(
                    update={
                        "experience": row.note.experience.model_copy(update={"review": "verified"})
                    }
                )
            }
        ),
        row.model_copy(update={"source": row.source.model_copy(update={"key": "bad-source"})}),
        row.model_copy(update={"note": row.note.model_copy(update={"digest": "a" * 64})}),
    ]:
        with pytest.raises(ValueError):
            apply(baseline, addition(baseline, bad))
    missing = 4294967295
    bad = observation(baseline, app=missing)
    window = addition(baseline, row).windows[0].model_copy(update={"app": missing})
    with pytest.raises(ValueError, match="released"):
        apply(
            baseline,
            Delta(base=baseline.base, parent=baseline.base, windows=[window], observations=[bad]),
        )


def test_repeated_review_fragments_and_documents_are_rejected(baseline):
    left = observation(baseline, body=b"left-right", end=4)
    right = observation(baseline, body=b"left-right", start=5)
    copy = observation(baseline, body=b"left-again", end=4)
    for other in (left, right, copy):
        with pytest.raises(ValueError, match=r"Duplicate|Existing"):
            apply(baseline, addition(baseline, left, other))


def test_disjoint_patch_observations_share_one_source_once(baseline):
    def patch(**args):
        return observation(baseline, patch=True, body=b"Updated first. Updated second.", **args)

    first = patch(end=14)
    second = patch(start=14)
    combined = apply(baseline, addition(baseline, second, first))
    assert len(combined.pack.sources) == len(baseline.pack.sources) + 1
    assert len(combined.pack.changes) == len(baseline.pack.changes) + 2
    for invalid in (patch(start=13), patch(start=14, fetched=DAY)):
        with pytest.raises(ValueError, match=r"Overlapping|changed"):
            apply(baseline, addition(baseline, first, invalid))
    for other in (
        patch(start=15, created=11),
        observation(combined, body=b"Edited text.", created=11, patch=True, gid="099001"),
    ):
        with pytest.raises(ValueError, match=r"Existing|published"):
            apply(combined, addition(combined, other, through=20))


def test_canonical_checksum_rejects_duplicates_edits_and_extra_fields(baseline, tmp_path):
    delta = addition(baseline, observation(baseline))
    raw = encode(delta)
    assert digest(delta) == sha256(raw).hexdigest() and decode(raw) == delta
    for data in (
        raw + b" ",
        raw.replace(b'{"base":', b'{"base":"x","base":'),
        b'{"extra":1,' + raw[1:],
        b"{}",
    ):
        with pytest.raises(ValueError):
            decode(data)
    original = digest(delta)
    delta.observations[0].note.topics.append("economy")
    with pytest.raises(ValueError, match="operator-approved"):
        approve(baseline, delta, tmp_path / "staged", expected=original)
    assert not (tmp_path / "staged").exists()


def test_revision_selection_rollback_and_changed_ancestor(baseline, tmp_path):
    folder = tmp_path / "published"
    one = addition(baseline, observation(baseline))
    first = approve(baseline, one, folder, expected=digest(one))
    assert first.name == f"{digest(one)}.json" and first.read_bytes() == encode(one)
    current = load(baseline.pack, first)
    two = addition(current, observation(current, created=15, body=b"Second review."), through=20)
    with pytest.raises(ValueError, match="Missing"):
        approve(current, two, tmp_path / "detached", expected=digest(two))
    second = approve(current, two, folder, expected=digest(two))
    assert load(baseline.pack, second) == apply(current, two)
    assert load(baseline.pack, first) == current
    assert load(baseline.pack) == baseline
    with pytest.raises(ValueError, match="another base"):
        load(replace(baseline.pack, revision="1" * 64), second)
    first.write_bytes(encode(one).replace(b"liked", b"hated"))
    with pytest.raises(ValueError, match="checksum"):
        load(baseline.pack, second)


def test_only_private_regular_digest_named_files(baseline, tmp_path):
    folder = tmp_path / "archive"
    delta = addition(baseline, observation(baseline))
    path = approve(baseline, delta, folder, expected=digest(delta))
    with pytest.raises(ValueError, match="archive"):
        load(baseline.pack, tmp_path / "missing" / path.name)
    for name in ["latest.json", "pending", "0" * 64 + ".txt", baseline.base + ".json"]:
        with pytest.raises(ValueError):
            load(baseline.pack, folder / name)
    path.chmod(0o644)
    with pytest.raises(ValueError, match="private"):
        load(baseline.pack, path)
    path.chmod(0o600)
    alias = tmp_path / "linked"
    alias.symlink_to(folder, target_is_directory=True)
    with pytest.raises(ValueError, match="links"):
        load(baseline.pack, alias / path.name)
    link = tmp_path / "other"
    link.hardlink_to(path)
    with pytest.raises(ValueError, match="regular"):
        load(baseline.pack, path)
    path.unlink()
    path.symlink_to(link)
    with pytest.raises(ValueError, match="unsafe"):
        load(baseline.pack, path)
    folder.chmod(0o755)
    with pytest.raises(ValueError, match="private"):
        load(baseline.pack, path)


def test_concurrent_approval_never_replaces_an_existing_revision(baseline, tmp_path):
    delta = addition(baseline, observation(baseline))
    folder = tmp_path / "private"

    def commit():
        try:
            return approve(baseline, delta, folder, expected=digest(delta))
        except FileExistsError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [f.result() for f in (pool.submit(commit), pool.submit(commit))]
    assert results.count(None) == 1
    path = next(r for r in results if r)
    assert list(folder.iterdir()) == [path]
    assert load(baseline.pack, path) == apply(baseline, delta)


@pytest.mark.db
def test_child_index_activation_and_rollback_in_disposable_transaction(store, baseline, tmp_path):
    delta = addition(baseline, observation(baseline, app=CATALOG_ONLY))
    path = approve(baseline, delta, tmp_path / "archive", expected=digest(delta))
    child = load(baseline.pack, path).pack
    assert store.schema.startswith("fa_studio_test_")
    with database(store) as pool, pool.connection() as conn:

        def heads():
            return conn.execute("SELECT * FROM atlas_head ORDER BY pack").fetchall()

        before = heads()
        with conn.transaction(force_rollback=True):
            publish(conn, baseline.pack, None)
            original = pin(conn, baseline.pack)
            publish(conn, child, None)
            assert pin(conn, child) == (edition_id(child, "lexical"), "lexical")
            with pytest.raises(RuntimeError, match="No matching"):
                pin(conn, baseline.pack)
            publish(conn, baseline.pack, None)
            assert pin(conn, baseline.pack) == original
        assert heads() == before
        assert not conn.execute(
            "SELECT 1 FROM atlas_edition WHERE dataset=%s", (child.revision,)
        ).fetchone()


def historical(state, row):
    from funatlas.studio.records import Screening
    from funatlas.studio.updates import HISTORY_START

    return Delta(
        format="funatlas-review-backfill-1",
        base=state.base,
        parent=state.pack.revision,
        windows=[
            Window(
                app=row.app,
                channel=row.source.channel,
                after=HISTORY_START,
                through=state.original_cutoff,
            )
        ],
        observations=[row],
        screening={
            row.note.key: Screening(
                stage="backfill",
                sample=row.sample,
                appraisal_disputed=False,
                appraisal_unsupported=False,
                final_request_sha256="b" * 64,
                assistant_checks=("backfill-review",),
            )
        },
    )


def test_historical_review_adds_provenance_without_advancing_a_stream(baseline, tmp_path):
    earlier = observation(baseline, created=-DAY)
    past = historical(baseline, earlier)
    revised = apply(baseline, past)
    assert revised.pack.plan.cutoff == baseline.original_cutoff
    assert not revised.high_water and revised.pack.screening == {
        **baseline.pack.screening,
        **past.screening,
    }
    assert earlier.note.key not in baseline.pack.screening
    later = observation(revised, body=b"After cutoff.")
    delta = addition(revised, later)
    expanded = apply(revised, delta)
    assert expanded.cutoff(APP, "review") == delta.windows[0].through
    assert expanded.pack.screening[earlier.note.key].stage == "backfill"
    assert b'"screening":' not in encode(delta)
    archive = tmp_path / "updates"
    approve(baseline, past, archive, expected=digest(past))
    path = approve(revised, delta, archive, expected=digest(delta))
    restored = load(baseline.pack, path)
    assert restored.pack.revision == expanded.pack.revision
    assert restored.pack.screening == expanded.pack.screening
    duplicate = historical(expanded, earlier)
    with pytest.raises(ValueError, match="Duplicate"):
        apply(expanded, duplicate)
    second = historical(expanded, observation(baseline, created=-2 * DAY, body=b"Older, distinct."))
    extended = apply(expanded, second)
    assert extended.high_water == expanded.high_water
    assert extended.pack.plan.cutoff == expanded.pack.plan.cutoff


def test_only_checked_historical_steam_texts_can_be_added(baseline):
    row = observation(baseline, created=-1)
    valid = historical(baseline, row)
    mark = valid.screening[row.note.key]
    for update in (
        {"stage": "casual"},
        {"appraisal_disputed": True},
        {"appraisal_unsupported": True},
        {"assistant_checks": ()},
        {"sample": "zh-up"},
    ):
        modified = mark.model_copy(update=update)
        with pytest.raises(ValueError, match="Invalid update"):
            apply(baseline, valid.model_copy(update={"screening": {row.note.key: modified}}))
    with pytest.raises(ValueError, match="Invalid update"):
        apply(baseline, valid.model_copy(update={"screening": None}))
    with pytest.raises(ValueError, match="Invalid update"):
        apply(baseline, valid.model_copy(update={"format": "funatlas-steam-update-1"}))
    for window in (
        {"after": baseline.original_cutoff - timedelta(days=2)},
        {"through": baseline.original_cutoff + timedelta(days=2)},
    ):
        with pytest.raises(ValueError, match="original edition cutoff"):
            apply(
                baseline,
                valid.model_copy(update={"windows": [valid.windows[0].model_copy(update=window)]}),
            )
    for bad in (observation(baseline, created=1), observation(baseline, created=-2, edited=True)):
        with pytest.raises(ValueError, match="Out-of-window"):
            apply(baseline, historical(baseline, bad))
    with pytest.raises(ValueError):
        historical(baseline, observation(baseline, created=-1, patch=True))
