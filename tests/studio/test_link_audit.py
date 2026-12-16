"""Synthetic public updates, private packet grades and offline interaction replay."""

from collections import Counter
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from funatlas.flash import request_digest
from funatlas.studio import updates
from research.data_recovery import (
    cohort_expenses,
    edition,
    interactions,
    link_audit,
    link_stage,
    news_draw,
    single_stage,
    supplement,
)
from research.data_recovery.receipts import canonical, digest
from tests.studio.test_interaction_audit import FIELD, NO, YES
from tests.studio.test_review_census import example, ratings


def write(path, data):
    path.write_bytes(canonical(data) + b"\n")


def read(path):
    return link_audit.index_report.read_json(path)


def test_original_app_bindings_survive_field_expansion():
    # The registered trial and v0.3 extension both predate numeric game keys.
    raw = (supplement.DEST / "remainder" / "update-001.json").read_bytes()
    entries = updates.decode(raw).observations
    assert len(entries) == 1443
    assert all(link_audit.bound_review(item) for item in entries)
    legacy = [r for r in entries if r.source.game != f"g{r.app}"]
    assert len(legacy) == 43
    assert {"ring", "battles"} <= {r.source.game for r in legacy}
    row = next(r for r in legacy if r.source.game == "battles")
    assert not link_audit.bound_review(row.model_copy(update={"app": 998740}))
    fake = row.source.model_copy(update={"game": f"g{row.app}"})
    assert not link_audit.bound_review(row.model_copy(update={"source": fake}))
    note = row.note.model_copy(update={"digest": "8" * 64})
    assert not link_audit.bound_review(row.model_copy(update={"note": note}))


def setup(tmp_path, monkeypatch, approvals=4, vetoes=2):
    """Use real historical deltas and the frozen deal. Stub the qualification and provider."""
    monkeypatch.setattr(link_stage, "AUDITS", tmp_path / "audits")
    monkeypatch.setattr(link_stage, "ROOT", tmp_path / "private")
    monkeypatch.setattr(news_draw, "ROOT", link_stage.ROOT)
    monkeypatch.setattr(link_audit, "DEST", tmp_path / "interactions")
    monkeypatch.setattr(supplement, "DEST", tmp_path / "reviews")
    monkeypatch.setattr(edition, "EDITIONS", tmp_path / "editions")
    monkeypatch.setattr(link_stage, "qualification", lambda: {"result": "9" * 64})
    link_stage.AUDITS.mkdir()
    edition.EDITIONS.mkdir()
    tasks, results, items, screens, calls = [], [], [], {}, {}
    lines = ["\t".join(single_stage.FIELDS)]
    for i in range(approvals + vetoes + 1):
        ref, record, source = example(i, "depth")
        item, screen, line = single_stage.convert("depth", ref, record, True, source)
        text = f"One player says route {i}’s Saturday return trip is free after booking the outbound journey."
        note = item.note.model_copy(update={"statement": text})
        items.append(item.model_copy(update={"note": note}))
        screens[note.key] = screen
        lines.append("\t".join(line))
        tasks.append(dict(key=note.key, note=text, passage=source["passage"]))
        pair = dict(
            cue="booking the outbound journey", result="Saturday return trip is free", type="system"
        )
        checks = dict.fromkeys(interactions.CHECKS, "yes")
        if i >= approvals:
            checks["source"] = "unclear"
        if i == approvals + vetoes:
            pair = {"skip": True}

        def get(stage, body, pair=pair, checks=checks):
            answer = pair if stage == "interaction-highlight" else checks
            key = request_digest(body)
            calls[key] = stage
            return SimpleNamespace(
                input_sha256=key, finish="stop", content=canonical(answer).decode()
            )

        results.append(interactions.examine(SimpleNamespace(get=get), tasks[-1]))

    delta = updates.Delta(
        format="funatlas-review-backfill-1",
        base=edition.PARENT,
        parent="3" * 64,
        observations=items,
        screening=screens,
        windows=[
            updates.Window(
                app=12,
                channel="review",
                after=updates.HISTORY_START,
                through=datetime(2026, 1, 12, tzinfo=UTC),
            )
        ],
    )
    files = {
        "reviews.tsv": ("\n".join(lines) + "\n").encode(),
        "update-001.json": updates.encode(delta),
    }
    meta = dict(
        stage="depth",
        counts=dict(passed=len(tasks)),
        parent=delta.parent,
        child=updates.digest(delta),
        files={name: digest(raw) for name, raw in files.items()},
    )
    supplement.store(supplement.DEST / "depth", files, meta, write=True)
    write(
        edition.location("toy"),
        dict(
            name="toy",
            format=edition.FORMAT,
            revision=meta["child"],
            stages=edition.signature(["depth"]),
            parent=edition.PARENT,
        ),
    )
    inputs, receipt, table, draw, *_ = link_stage.paths("depth")
    _, seal = link_stage.identity("depth", "toy")
    write(inputs, dict(seal, tasks=digest(canonical(tasks))))
    charges = Counter(requests=len(calls), off_peak=len(calls))
    charges["status/complete"] = len(calls)
    stats = dict(
        seal=digest(inputs.read_bytes()),
        output=digest(canonical(results)),
        rows=len(tasks),
        outcomes=Counter(r["outcome"] for r in results),
        cost=dict(
            stages=Counter(calls.values()),
            receipts=digest(canonical(sorted(calls))),
            estimate=cohort_expenses.summary(charges, False),
        ),
    )
    write(receipt, stats)
    data, records, packets, exports = link_stage.prepare("depth", tasks, results, write=True)
    table.write_bytes(data)
    write(draw, dict(proposals=digest(data), run=digest(receipt.read_bytes()), packets=exports))
    ids = [link_stage.mask("depth", t["key"]) for t in tasks]
    for name, packet in packets.items():
        order = [case["id"] for case in packet]
        votes = dict.fromkeys(order, (YES, YES))
        if approvals >= 4:
            votes[ids[2]] = (YES, FIELD)
            votes[ids[3]] = (NO, NO)
        ratings(link_stage.ROOT / "audit" / name, order, votes)

    def extract(stage, release, *, live, workers):
        assert not live and stage == "depth" and release == "toy"
        return tasks, results, stats

    monkeypatch.setattr(link_stage, "extract", extract)
    pack = SimpleNamespace(
        apps={x.note.key: x.app for x in items},
        notes={x.note.key: x.note for x in items},
        sources={x.source.key: x.source for x in items},
    )
    return pack, records


def test_votes_vetoes_and_exact_public_links(tmp_path, monkeypatch):
    pack, _ = setup(tmp_path, monkeypatch)
    assert link_audit.main(["depth", "toy", "--write"]) == 0
    report, entries = link_audit.run("depth", "toy")
    assert report["counts"] == {
        "notes": 7,
        "pass": 4,
        "veto": 2,
        "graded": 5,
        "published": 2,
        "withheld": 2,
    }
    assert report["types"] == dict(system=2, behavior=0, feeling=0)
    assert report["groups"]["pass"]["all_three"]["primary_only"] == 1
    assert report["groups"]["pass"]["all_three"]["both_no"] == 1
    assert report["groups"]["veto"]["all_three"]["both_yes"] == 1
    assert set(entries) == set(list(pack.notes)[:2])
    for key, row in entries.items():
        note = pack.notes[key]
        assert row["key"] == key
        assert row["document"] == note.digest
        assert row["passage"] == note.span.sha256
        assert row["statement_sha256"] == digest(note.statement.encode())
        assert note.statement[slice(*row["link"]["cue"])] == "booking the outbound journey"
        assert note.statement[slice(*row["link"]["result"])] == "Saturday return trip is free"
    for path in (*link_stage.paths("depth"), link_audit.path("depth")):
        data = path.read_bytes()
        assert (
            b"One player" not in data and b"Fixture" not in data and b"private reason" not in data
        )
    monkeypatch.setattr(link_stage, "ROOT", tmp_path / "absent")
    monkeypatch.setattr(news_draw, "ROOT", link_stage.ROOT)
    monkeypatch.setattr(link_stage, "run", lambda *args, **kw: pytest.fail("private replay"))
    assert link_audit.public("depth", pack) == (report, entries)


@pytest.mark.parametrize("vetoes", [0, 2])
def test_no_approvals_means_no_packets_or_links(tmp_path, monkeypatch, vetoes):
    pack, _ = setup(tmp_path, monkeypatch, approvals=0, vetoes=vetoes)
    report, entries = link_audit.run("depth", "toy", write=True)
    assert not entries and not report["readers"] and not report["groups"]
    assert report["counts"]["veto"] == vetoes
    assert report["counts"]["graded"] == report["counts"]["published"] == 0
    assert link_audit.path("depth").read_bytes() == b""
    assert link_audit.public("depth", pack) == (report, {})


def test_one_approval_still_requires_two_complete_readings(tmp_path, monkeypatch):
    pack, _ = setup(tmp_path, monkeypatch, approvals=1)
    folder = link_stage.ROOT / "audit/links-depth-1"
    uid = link_stage.mask("depth", next(iter(pack.notes)))
    ratings(folder, [uid], {uid: (YES, NO)})
    report, entries = link_audit.run("depth", "toy", write=True)
    assert not entries and report["counts"]["withheld"] == 1
    assert report["groups"].keys() == {"pass"}
    ratings(folder, [uid], {uid: (YES, YES)})
    with pytest.raises(ValueError, match="frozen artifact"):
        link_audit.run("depth", "toy", write=True)
    assert link_audit.public("depth", pack) == (report, {})


def test_receipt_holds_can_occur_during_either_read():
    charges = Counter(requests=6, off_peak=4, non_stop=2, reserved=100)
    charges.update({"status/complete": 4, "status/unsettled": 2})
    stats = dict(
        seal="1" * 64,
        output="2" * 64,
        rows=4,
        outcomes={"incomplete": 1, "invalid-review": 1, "transport": 2},
        cost=dict(
            stages={"interaction-highlight": 4, "interaction-review": 2},
            receipts="3" * 64,
            estimate=cohort_expenses.summary(charges, False),
        ),
    )
    link_audit.validate_run(stats, 4, {})
    stats["cost"]["estimate"]["non_stop"] += 1
    with pytest.raises(ValueError, match="receipts"):
        link_audit.validate_run(stats, 4, {})


@pytest.mark.parametrize(
    "case",
    [
        "missing",
        "veto",
        "duplicate",
        "document",
        "passage",
        "statement_sha256",
        "request",
        "review",
        "overlap",
        "float",
        "extra",
        "order",
    ],
)
def test_rehashing_changed_public_links_is_insufficient(tmp_path, monkeypatch, case):
    pack, records = setup(tmp_path, monkeypatch)
    report, entries = link_audit.run("depth", "toy", write=True)
    key = sorted(entries)[0]
    row = entries[key]
    if case == "missing":
        del entries[key]
    elif case == "veto":
        rejected = next(r for r in records.values() if r["outcome"] != "supported")
        entries[rejected["key"]] = dict(row, key=rejected["key"])
    elif case == "overlap":
        row["link"]["cue"] = row["link"]["result"]
    elif case == "float":
        row["link"]["cue"][0] = float(row["link"]["cue"][0])
    elif case not in {"duplicate", "order"}:
        row[case] = "a" * 64
    raw = link_audit.encode(entries)
    if case == "duplicate":
        raw += canonical(row) + b"\n"
    if case == "order":
        raw = b"".join(reversed(raw.splitlines(keepends=True)))
    link_audit.path("depth").write_bytes(raw)
    write(link_stage.paths("depth")[-1], dict(report, index=digest(raw)))
    with pytest.raises(ValueError):
        link_audit.public("depth", pack)


@pytest.mark.parametrize("case", ["app", "note", "source", "unpublished"])
def test_pack_binding_covers_entire_stage(tmp_path, monkeypatch, case):
    pack, _ = setup(tmp_path, monkeypatch)
    link_audit.run("depth", "toy", write=True)
    key = next(iter(pack.notes))
    note = pack.notes[key]
    if case == "app":
        pack.apps[key] += 1
    elif case == "source":
        del pack.sources[note.source]
    elif case == "note":
        pack.notes[key] = note.model_copy(update={"statement": note.statement + " changed"})
    else:
        pack.notes.popitem()
    with pytest.raises(ValueError, match="different note"):
        link_audit.public("depth", pack)


@pytest.mark.parametrize(
    "case",
    ["qualification", "receipts", "packet", "population", "binding", "reader", "grade", "vote"],
)
def test_resealed_audit_still_requires_exact_original_draw_and_grade(tmp_path, monkeypatch, case):
    pack, records = setup(tmp_path, monkeypatch)
    report, _ = link_audit.run("depth", "toy", write=True)
    inputs, receipt, table, draw, ratings_path, summary = link_stage.paths("depth")
    stats, proof = read(receipt), read(draw)
    if case == "qualification":
        write(inputs, dict(read(inputs), result="a" * 64))
    if case == "receipts":
        stats["cost"]["estimate"]["distinct_requests"] -= 1
    if case == "packet":
        proof["packets"]["links-depth-1"]["count"] += 1
    if case == "population":
        table.write_bytes(table.read_bytes().replace(b"\tpass\t", b"\tveto\t", 1))
    if case == "binding":
        uid = link_stage.mask("depth", next(iter(pack.notes)))
        row = next(r for r in table.read_text().splitlines() if r.startswith(uid))
        table.write_text(table.read_text().replace(row.split("\t")[-1], "b" * 64))
    if case == "reader":
        report["readers"].popitem()
    if case == "grade":
        report["groups"]["pass"]["all_three"]["both_yes"] += 1
    if case == "vote":
        raw = ratings_path.read_bytes()
        held = [uid.encode() for uid, r in records.items() if r["outcome"] != "supported"]
        ratings_path.write_bytes(raw.replace(*held) if held[0] in raw else raw.replace(*held[::-1]))
    write(receipt, dict(stats, seal=digest(inputs.read_bytes())))
    write(draw, dict(proof, run=digest(receipt.read_bytes()), proposals=digest(table.read_bytes())))
    write(
        summary,
        dict(report, draw=digest(draw.read_bytes()), ratings=digest(ratings_path.read_bytes())),
    )
    with pytest.raises(ValueError):
        link_audit.public("depth", pack)


def test_cli_fails_closed_on_missing_reader_and_rejects_live_flag(tmp_path, monkeypatch, capsys):
    setup(tmp_path, monkeypatch)
    (link_stage.ROOT / "audit/links-depth-1/b.tsv").unlink()
    assert link_audit.main(["depth", "toy", "--write"]) == 1
    assert link_audit.main(["depth", "toy", "--live"]) == 1
    assert "private" not in capsys.readouterr().out
    assert not link_audit.path("depth").exists()
