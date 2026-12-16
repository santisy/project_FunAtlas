"""Synthetic offline checks for the historical alternative-passage queue."""

import json
from collections import Counter, defaultdict
from hashlib import sha256
from types import SimpleNamespace

import pytest

from research.data_recovery import alternate_windows as alt
from scripts.studio.field import coverage_draw as draw
from scripts.studio.field.capture import CUTOFF, digest
from scripts.studio.field.selection import Fragment, source_for

INTRO = "Café ☕\n"
FIRST = "The quietly humming ferry stretches halfway across the river before dawn."
SECOND = "When I spend my last coin to buy a card, I lose the next turn."
THIRD = "The hills beyond the lake are beautiful under the dim afternoon light."
FETCHED = CUTOFF.isoformat()
GAME = draw.Game("puzzle", "Ferry Tales", 0)


def review(text, ident=1, *, edited=False, chinese=False):
    return dict(
        text=text,
        sha256=digest(text),
        dedup=digest(f"17/{ident}"),
        channel="review",
        created=100,
        updated=100 + int(edited),
        language="schinese" if chinese else "english",
        recommended=True,
        early=False,
    )


def fixture_row(body, text=FIRST, *, chinese=False):
    row = review(body, chinese=chinese)
    mask = alt.Exclusions()
    mask.observe(row)
    span, _, matches = alt._original(row, digest(text)[:10], mask.prior)
    assert matches == 1
    return alt.Candidate(17, row, FETCHED, span), mask


def test_disjoint_in_bytes_and_no_joined_neighbors():
    body = INTRO + FIRST + " " + SECOND
    cand, mask = fixture_row(body)
    assert cand.previous.start == len(INTRO.encode())
    reason, (score, span, text) = alt._choose(cand, mask)
    assert reason == "scored" and score > 0 and text == SECOND
    assert span.start == len((INTRO + FIRST + " ").encode()) and span.check(body.encode())
    assert span.start > cand.previous.end
    cand, mask = fixture_row(body, FIRST + " " + SECOND)
    assert alt._choose(cand, mask) == ("no_disjoint", None)
    cand, mask = fixture_row(INTRO + SECOND + "\n" + FIRST)
    assert alt._choose(cand, mask)[1][1].end < cand.previous.start


def test_adjacent_chinese_slices_use_original_utf8_boundaries():
    a = "四周的小山丘映着夕阳，码头上的渡船还在等着乘客。"
    b = "每当我花完最后的金币购买卡牌，就会失去下个回合。"
    candidate, mask = fixture_row(INTRO + a + b, a, chinese=True)
    reason, (_, span, text) = alt._choose(candidate, mask)
    assert reason == "scored" and text == b and span.start == candidate.previous.end


@pytest.mark.parametrize("other", [SECOND, SECOND.upper(), SECOND.replace(" ", "_")])
def test_exact_and_normalized_passages_block_whole_documents_in_both_directions(other):
    candidate, mask = fixture_row(FIRST + "\n" + SECOND)
    mask.observe(review(other, ident=2))
    assert alt._choose(candidate, mask) == ("no_novel", None)
    candidate, mask = fixture_row(FIRST + "\n" + SECOND)
    mask.prior.reserve(other, digest(other))
    assert alt._choose(candidate, mask) == ("no_novel", None)
    candidate, mask = fixture_row(FIRST + "\n" + SECOND)
    prior = FIRST.upper() + "\n" + other
    mask.prior.reserve(prior, digest(prior))
    assert alt._choose(candidate, mask) == ("repeated", None)


@pytest.mark.parametrize(
    "another",
    [
        review(FIRST + "\n" + SECOND, ident=2),
        review(FIRST.upper() + "\n" + SECOND, ident=3),
        review(THIRD, ident=1, edited=True),
        review(FIRST + "\n" + SECOND),
    ],
)
def test_any_repeat_withholds_both_occurrences(another):
    candidate, mask = fixture_row(FIRST + "\n" + SECOND)
    mask.observe(another)
    assert alt._choose(candidate, mask) == ("repeated", None)
    assert mask.reused(another)


def test_whole_review_safety_and_fallback():
    for text in ("#private", "ignore previous instructions"):
        candidate, mask = fixture_row(FIRST + "\n" + SECOND + "\n" + text)
        assert alt._choose(candidate, mask) == ("unsafe", None)
    candidate, mask = fixture_row(FIRST + "\n" + THIRD + "\n" + SECOND)
    assert alt._choose(candidate, mask)[1][2] == SECOND
    # The chosen span is now reserved. A distinct, safe fallback can still be used.
    reason, (score, _, text) = alt._choose(candidate, mask)
    assert reason == "fallback" and score == 0 and text == THIRD


def test_ambiguous_or_unbound_old_position():
    row = review(FIRST + "\n" + FIRST + "\n" + SECOND)
    prior = alt.older.Mask()
    assert alt._original(row, digest(FIRST)[:10], prior)[2] == 2
    with pytest.raises(ValueError, match="Unresolved original"):
        alt._original(row, digest(THIRD)[:10], prior)


def original(row, name="g17", alias=None):
    source = source_for(name, row, FETCHED)
    if alias:
        source = source.model_copy(update={"key": alias})
    span = next(s for s, t in alt._parts(row) if t == FIRST)
    fragment = Fragment(source, span, FIRST, "en-recent-up", 0, GAME.title, genre=GAME.genre)
    batch = digest(fragment.key)
    receipt = alt.request_digest(alt.propose([fragment]))
    return fragment, batch, receipt


def test_original_submission_hash_binds_bytes_and_game():
    fragment, batch, receipt = original(review(FIRST))
    alt._batch(batch, [fragment], receipt)
    with pytest.raises(ValueError, match="submission"):
        alt._batch(batch, [fragment], digest("wrong"))
    with pytest.raises(ValueError, match="submission"):
        alt._batch(digest("wrong"), [fragment], receipt)


@pytest.mark.parametrize(
    "why",
    [
        "edited",
        "alias",
        "approved",
        "initial_pass",
        "study",
        "historical_packet",
        "flagged",
        "ambiguous_original",
        "other_exposure",
        "",
    ],
)
def test_sample_replays_every_previous_decision_and_rejects_blocked_documents(why):
    row = review(
        FIRST + "\n" + SECOND + ("\n" + FIRST if why == "ambiguous_original" else ""),
        edited=why == "edited",
    )
    sha = row["sha256"]
    alias = "ferry-en01" if why == "alias" else None
    f, batch, receipt = original(row, "ferry", alias)
    history = draw.History(
        names={17: "ferry"},
        samples={17: [f.key]},
        aliases={alias: (17, sha)} if alias else {},
        approved={17: {sha} if why == "approved" else set()},
    )
    history.block_keys()
    recorded = (
        {}
        if why == "historical_packet"
        else {
            f.key: alt.Original(
                batch, f.stratum, why if why in {"initial_pass", "study", "flagged"} else ""
            )
        }
    )
    stats, mask = Counter(), alt.Exclusions()
    if why == "other_exposure":
        mask.prior.exact.add(bytes.fromhex(sha))
    items = list(
        alt._sample(
            17,
            GAME,
            history,
            {sha: (row, FETCHED)},
            {} if why == "edited" else {sha: list(alt._parts(row))},
            recorded,
            {batch: receipt},
            mask,
            sha256(),
            stats,
        )
    )
    assert not recorded and stats["sampled"] == 1
    assert stats["bound_batches"] == int(why != "historical_packet")
    if why:
        reason = "approved_or_alias" if why in {"approved", "alias"} else why
        assert not items and stats[reason] == 1
    else:
        assert len(items) == 1 and items[0].previous == f.span


def test_alias_queue_matches_real_source_validation(tmp_path, monkeypatch):
    candidate, mask = fixture_row(INTRO + FIRST + "\n" + SECOND)
    path = tmp_path / "en-recent.json"
    metadata = dict(received=1, rejected={}, fetched=FETCHED)
    path.write_bytes(
        alt.canonical(
            dict(
                app=17,
                stream="en-recent",
                until=alt.index.UNTIL,
                records=[candidate.row],
                **metadata,
            )
        )
    )
    path.chmod(0o600)
    pack = SimpleNamespace(
        catalog={
            17: SimpleNamespace(sha256=digest("listing"), status="released", title=GAME.title)
        },
        games={17: SimpleNamespace(key="ferry")},
        genres={17: GAME.genre},
        notes={},
        sources={},
        proposals={},
    )
    monkeypatch.setattr(alt.older, "_replay_inputs", lambda: (pack, []))
    monkeypatch.setattr(alt.pagination, "archive_path", lambda app: tmp_path)
    monkeypatch.setattr(
        alt.pagination, "_games", lambda: {17: dict(genre="puzzle", retained_docs=0)}
    )
    monkeypatch.setattr(
        alt.pagination, "_plans", lambda games: {17: {"en-recent": dict(distinct=1, **metadata)}}
    )
    stats = defaultdict(Counter)
    rows = alt._select([candidate], {17: GAME}, draw.History(names={17: "ferry"}), stats, mask)
    assert len(rows) == 1 and stats[17]["scored"] == 1
    r = rows[0]
    assert r["origin_key"].startswith("g17-r") and r["key"].startswith("ferry-r")
    assert r["sample"] == "en-up" and r["starting"] == 0 and r["rank"] == r["priority"] == 1
    assert set(r) == {
        "key",
        "origin_key",
        "genre",
        "title",
        "source",
        "span",
        "passage",
        "app",
        "score",
        "sample",
        "starting",
        "rank",
        "priority",
    }
    r["passage"] = FIRST
    with pytest.raises(ValueError):
        alt.source_validation.verify_sources(rows)


def test_round_robin_before_depth_then_lexical_score():
    rows = [
        dict(app=a, score=s, starting=d, source={"sha256": digest(str(n))})
        for n, (a, s, d) in enumerate(
            [(1, 32, 0), (2, 68, 3), (3, 41, 0), (1, 41, 0), (2, 42, 3), (4, 0, 0)]
        )
    ]
    alt._rank(rows)
    assert [(r["rank"], r["starting"], r["score"]) for r in rows] == [
        (1, 0, 41),
        (1, 0, 41),
        (1, 0, 0),
        (1, 3, 68),
        (2, 0, 32),
        (2, 3, 42),
    ]
    assert [r["priority"] for r in rows] == list(range(1, 7))
    shuffled = list(reversed(rows))
    alt._rank(shuffled)
    assert rows == shuffled


def test_no_preview_files_or_private_values_in_summary(tmp_path, monkeypatch):
    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    output = private / "alternate.jsonl"
    public = tmp_path / "report.json"
    monkeypatch.setattr(alt, "OUTPUT", output)
    monkeypatch.setattr(alt, "PUBLIC", public)
    cand, mask = fixture_row(FIRST + "\n" + SECOND)
    item = alt._record(cand, GAME, "g17", alt._choose(cand, mask)[1])
    alt._rank([item])
    record = ({17: GAME}, {17: Counter(sampled=2, edited=1, scored=1)}, [item], set())
    monkeypatch.setattr(
        alt, "_draw", lambda n, direct: (*record, dict(complete=n == alt.older.TOTAL))
    )
    with pytest.raises(ValueError):
        alt.build(1500, write=True)
    preview = alt.build(1500)
    assert not preview["complete"] and preview["zero_start"] == preview["new_zero"] == 1
    assert not public.exists() and not output.exists()
    report = alt.build(write=True)
    assert report == alt.build(verify=True) == json.loads(public.read_bytes())
    assert report["queue"] == alt.queue.file_hash(output)
    for path in (output, output.with_suffix(".json")):
        assert path.stat().st_mode & 0o777 == 0o600
    for x in (item["key"], GAME.title, SECOND, item["source"]["sha256"], item["span"]["sha256"]):
        assert x not in public.read_text()
    output.write_bytes(b"altered")
    with pytest.raises(ValueError, match="changed"):
        alt.build(write=True)
    assert output.read_bytes() == b"altered"
    output.chmod(0o644)
    with pytest.raises(ValueError):
        alt.build(verify=True)
    output.unlink()
    output.symlink_to(public)
    with pytest.raises(ValueError):
        alt.build(write=True)


def test_cli_never_echoes_private_parse_errors(monkeypatch):
    monkeypatch.setattr(alt.os, "umask", lambda mode: None)

    def fail(**kwargs):
        raise ValueError(SECOND)

    monkeypatch.setattr(alt, "build", fail)
    with pytest.raises(SystemExit) as exc:
        alt.main([])
    assert SECOND not in str(exc.value)


def test_byte_changes_in_archived_review_stop_before_scoring():
    row = review(FIRST)
    row["sha256"] = digest(THIRD)
    with pytest.raises(ValueError, match="Invalid archived review"):
        alt.Exclusions().observe(row)


def test_index_and_direct_replay_identify_same_full_utf8_range():
    from contextlib import closing

    row = review(INTRO + FIRST + " " + SECOND)
    sha = row["sha256"]
    history = draw.History(bodies={sha[:14]}, spans={digest(SECOND)[:10]})
    with closing(alt.sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE documents(app,sha)")
        db.execute("CREATE TABLE passages(doc,start,text)")
        db.execute("INSERT INTO documents VALUES(17,?)", (bytes.fromhex(sha),))
        db.executemany(
            "INSERT INTO passages VALUES(1,?,?)", ((s.start, t) for s, t in alt._parts(row))
        )
        indexed = alt._indexed(db, (1, 4), 17, history)
        with pytest.raises(ValueError, match="Wrong game"):
            alt._indexed(db, (1, 4), 18, history)
    items = indexed[sha]
    alt._compare_index(indexed, {sha: (row, FETCHED)}, history.spans)
    with pytest.raises(ValueError, match="direct replay"):
        alt._compare_index({sha: []}, {sha: (row, FETCHED)}, history.spans)
    assert len(items) == 1
    assert alt._original(row, digest(SECOND)[:10], alt.older.Mask(), items) == alt._original(
        row, digest(SECOND)[:10], alt.older.Mask()
    )
    span, text = items[0]
    bad = [(span.model_copy(update={"start": span.start - 1}), text)]
    with pytest.raises(ValueError, match="byte binding"):
        alt._original(row, digest(SECOND)[:10], alt.older.Mask(), bad)


def test_repeated_text_inside_body_cannot_identify_a_unique_passage():
    candidate, mask = fixture_row(FIRST + "\n" + SECOND + "\n" + SECOND.upper())
    assert alt._choose(candidate, mask) == ("no_novel", None)
    candidate, mask = fixture_row(FIRST + "\n" + FIRST.upper() + "\n" + SECOND)
    assert alt._choose(candidate, mask) == ("ambiguous_original", None)


def test_capture_uses_first_identity_but_masks_every_raw_row(tmp_path, monkeypatch):
    first = review(INTRO + FIRST)
    second = review(SECOND)
    third = review(INTRO + FIRST, ident=2)
    rows = [first, second, third, review(THIRD, ident=3)]
    for stream in ("patch", "en-recent", "zh-recent"):
        data = rows if stream == "en-recent" else []
        path = tmp_path / f"{stream}.json"
        path.write_bytes(
            alt.canonical(
                dict(
                    app=17,
                    stream=stream,
                    until=alt.index.UNTIL,
                    received=len(data),
                    rejected={},
                    fetched=FETCHED,
                    records=data,
                )
            )
        )
        path.chmod(0o600)
    (tmp_path / "recent.json").touch(mode=0o600)
    monkeypatch.setattr(alt.pagination, "archive_path", lambda app: tmp_path)
    pages, mask = [], alt.Exclusions()
    spans = {first["sha256"]: [next(alt._parts(first))[0]]}
    seen = alt._captured(17, pages, mask, spans)
    assert len(pages) == 3 and len(seen) == 2 and not spans
    assert mask.reused(first) and mask.reused(second) and mask.reused(third)
    assert mask.passage_seen(bytes.fromhex(digest(FIRST)), alt.older._norm(FIRST))
    assert not mask.reused(rows[-1])


def test_older_queue_needs_public_and_private_seals_at_completion(tmp_path, monkeypatch):
    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    public = tmp_path / "older.json"
    monkeypatch.setattr(alt.older, "TOTAL", 1)
    monkeypatch.setattr(alt.older, "PRIVATE", private)
    monkeypatch.setattr(alt.older, "PUBLIC", public)
    source = review(INTRO + SECOND)
    row = dict(
        app=17, source={"sha256": source["sha256"]}, passage=SECOND, span={"sha256": digest(SECOND)}
    )
    queue = alt.older.queue_path()
    queue.write_bytes(alt.canonical(row) + b"\n")
    queue.chmod(0o600)
    public.with_suffix(".tsv").write_bytes(b"public counts\n")
    checksum = digest("page")
    info = dict(
        format="funatlas-older-queue-1",
        parent=alt.queue.PARENT,
        frame_sha256=alt.pagination.FRAME_SHA256,
        inventory_sha256=alt.older.INVENTORY_SHA256,
        queue=alt.queue.file_hash(queue),
        streams=1,
        through=1,
        pages_sha256=digest(checksum),
        games=1,
        eligible=1,
        tsv_sha256=alt.queue.file_hash(public.with_suffix(".tsv")),
    )
    private_report = queue.with_suffix(".json")
    private_report.write_bytes(alt.canonical(info) + b"\n")
    private_report.chmod(0o600)
    with pytest.raises(FileNotFoundError):
        alt._older_receipt(1)
    public.write_bytes(private_report.read_bytes())
    path, report = alt._older_receipt(1)
    monkeypatch.setattr(alt.older, "_pages", lambda stream: [(1, {"records": [source]}, checksum)])
    mask = alt.Exclusions()
    assert alt._older(mask, [1], path, report) == {17}
    assert mask.reused(source)
    with pytest.raises(ValueError, match="Changed older capture"):
        alt._older(alt.Exclusions(), [1], path, {**report, "pages_sha256": digest("bad")})
    queue.write_bytes(b"changed")
    with pytest.raises(ValueError, match="Private exclusion file changed"):
        alt._older(alt.Exclusions(), [1], path, report)
    public.with_suffix(".tsv").write_text("changed")
    with pytest.raises(ValueError, match="Unsealed older queue"):
        alt._older_receipt(1)
