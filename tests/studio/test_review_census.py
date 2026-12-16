"""Exercise the optional direct readings on synthetic frozen review cohorts."""

import json
from pathlib import Path

import pytest

from research.data_recovery import (
    bulk,
    news_draw,
    public_audit,
    single_audit,
    single_replay,
    single_stage,
    supplement,
)
from research.data_recovery import review_census as census
from research.data_recovery.receipts import canonical, digest
from tests.studio.test_single_audit import NO, YES, source_row

ZERO = (0, 0, 0, 0, 0)


def test_deal_every_id_once_in_a_reproducible_order():
    ids = [f"{i:016x}" for i in range(481)]
    packets = census.groups("earlier", ids)
    assert packets == census.groups("earlier", reversed(ids))
    assert packets != census.groups("tail", ids)
    assert list(map(len, packets.values())) == [161, 160, 160]
    expected = sorted(ids, key=lambda uid: digest(f"FunAtlas/review-census/earlier/{uid}".encode()))
    assert list(packets.values()) == [expected[i::3] for i in range(3)]
    assert census.groups("depth", []) == {}
    with pytest.raises(ValueError, match="Repeated"):
        census.groups("depth", ids + ids[:1])
    with pytest.raises(ValueError, match="Unknown"):
        census.original("reach")


def example(i, wave):
    ref, result, source = source_row()
    source["passage"] += f" Fixture {i}."
    raw = source["passage"].encode()
    sha = digest(raw)
    source["source"].update(sha256=sha, nbytes=len(raw), key=f"g12-r{sha[:14]}")
    source["span"].update(end=len(raw), sha256=sha)
    key = f"g12-r{sha[:14]}-{sha[:10]}"
    source["key"] = result["key"] = ref["item"] = key
    ref["document"] = sha
    if wave == "remainder":
        result["independent"] = dict(request="5" * 64, scores={"test": 1})
        result["scope"]["key"] = key
    return ref, result, source


def fixture_wave(wave, tmp_path, monkeypatch):
    """Replace the original extraction and release only. Use the real paired audit and seals."""
    public = tmp_path / "audits"
    public.mkdir()
    monkeypatch.setattr(census, "AUDITS", public)
    monkeypatch.setattr(single_audit, "AUDITS", public)
    monkeypatch.setattr(news_draw, "ROOT", tmp_path / "private")
    monkeypatch.setattr(supplement, "DEST", tmp_path / "stages")
    stage = supplement.DEST / wave
    stage.mkdir(parents=True)
    samples = [example(i, wave) for i in range(5)]
    sources = {ref["item"]: src for ref, _, src in samples}
    for module in (census, single_audit):
        monkeypatch.setattr(module, "resolve", lambda ref: sources[ref["item"]])
    refs = [ref for ref, _, _ in samples]
    ids = [single_audit.mask(wave, ref["item"]) for ref in refs]
    previous = {ids[0]: (YES, NO), ids[1]: (YES, YES), "f" * 16: (YES, YES)}
    primary = wave != "remainder"
    if primary:
        audit = single_audit.paths(wave)[3]
        pairs = [(ref, r) for ref, r, _ in samples]
        eligible = {
            uid: dict(zip(single_audit.HEAD, single_audit.attribute(wave, ref, r), strict=True))
            for uid, (ref, r) in zip(ids, pairs, strict=True)
        }
        monkeypatch.setattr(single_audit, "run", lambda name: (pairs, None))
    else:
        audit = public / f"{wave}-results.json"
        results = [{k: v for k, v in r.items() if k != "scope"} for _, r, _ in samples]
        checks = {r["key"]: r["scope"] for _, r, _ in samples}
        masks = [
            dict(key=ref["item"], id=uid, group="passed")
            for ref, uid in zip(refs[:2], ids[:2], strict=True)
        ]
        grades = {m["key"]: previous[m["id"]] for m in masks}
        cases = bulk.candidates(wave, refs, results, checks, masks, grades)
        table = bulk.eligibility_table(wave, cases)
        (stage / "eligible.tsv").write_bytes(table)
        eligible = bulk.population(wave, table, {}, len(samples))
        folder = news_draw.ROOT / "audit" / wave
        folder.mkdir(parents=True)
        for name in ("packet.jsonl", "mapping.jsonl", "a.tsv", "b.tsv"):
            (folder / name).touch()
        monkeypatch.setattr(census.release_sample, "prepare", lambda name: (refs, results, checks))
        monkeypatch.setattr(census.audit_table, "export", lambda *args: None)
        monkeypatch.setattr(census.audit_table, "validated_votes", lambda name: (masks, grades, {}))
    monkeypatch.setattr(
        single_stage if primary else bulk, "public", lambda *args: (eligible, previous)
    )
    audit.write_bytes(canonical(dict(qualified=False)) + b"\n")
    meta = dict(
        stage=wave,
        baseline=census.PARENT,
        admission="sample-only",
        individual=False,
        format=single_stage.FORMAT if primary else "funatlas-review-stage-1",
    )
    (stage / "manifest.json").write_bytes(canonical(meta) + b"\n")
    return ids, samples, audit


def ratings(folder, order, votes):
    for i, reader in enumerate(("a", "b")):
        body = ["id\tsupport\tuseful\tfields\treason"]
        for uid in order:
            body.append("\t".join([uid, *map(str, votes[uid][i][:3]), "private reason"]))
        (folder / f"{reader}.tsv").write_text("\n".join(body) + "\n")


@pytest.mark.parametrize("wave", census.WAVES)
def test_only_new_approvals_with_all_votes_and_exact_receipts(wave, tmp_path, monkeypatch):
    ids, samples, audit = fixture_wave(wave, tmp_path, monkeypatch)
    old = audit.read_bytes()
    census.run(wave, packets=True, write=True)
    bindings, draw, table, summary = census.paths(wave)
    assert bindings.exists() and draw.exists() and not table.exists() and not summary.exists()
    folder = news_draw.ROOT / "audit" / f"census-{wave}-1"
    packet = [json.loads(line) for line in (folder / "packet.jsonl").read_bytes().splitlines()]
    order = [row["id"] for row in packet]
    assert set(order) == set(ids[2:])
    assert all(set(row) == {"id", "passage", *census.Card.model_fields} for row in packet)
    votes = {ids[2]: (YES, YES), ids[3]: (ZERO, ZERO), ids[4]: (YES, NO)}
    ratings(folder, order, votes)
    rows, counts = census.run(wave, write=True)
    assert census.run(wave) == (rows, counts)
    assert rows == samples[2:]
    assert counts == dict(eligible=3, paired=1, withheld=2)
    report, eligible, paired = census.public(wave)
    assert report["counts"] == counts and paired == votes and eligible.keys() == votes.keys()
    assert audit.read_bytes() == old
    for path in census.paths(wave):
        raw = path.read_bytes()
        assert b"private reason" not in raw and b"Fixture" not in raw and b"One player" not in raw
    ref, r, src = rows[0]
    mask = ids[2]
    if wave == "remainder":
        candidate = supplement.Candidate(ref, r, r["scope"], wave, mask, paired[mask])
        item, _, line = supplement.convert(candidate, src)
        fields = supplement.FIELDS
    else:
        item, _, line = single_stage.convert(wave, ref, r, True, src)
        fields = single_stage.FIELDS
    row = dict(zip(fields, line, strict=True))
    decision = eligible[mask]
    census.verify_entry(wave, item, row, decision, decision["card"])
    for col in fields[6:]:
        changed = dict(row, **{col: "a" * 64})
        with pytest.raises(ValueError, match="Changed census"):
            census.verify_entry(wave, item, changed, decision, decision["card"])
    with pytest.raises(ValueError, match="Changed census"):
        census.verify_entry(
            wave, item.model_copy(update={"app": 13}), row, decision, decision["card"]
        )
    # Substitute an original split vote while preserving the row count and updating the TSV hash.
    forged = dict(paired)
    forged[ids[0]] = forged.pop(ids[2])
    table.write_bytes(census.table(forged))
    summary.write_bytes(canonical(dict(report, ratings=digest(table.read_bytes()))) + b"\n")
    with pytest.raises(ValueError, match="population"):
        census.public(wave)


def test_reject_qualified_sample_absent_draw_missing_reader_or_grade_changes(tmp_path, monkeypatch):
    ids, _, audit = fixture_wave("depth", tmp_path, monkeypatch)
    original = audit.read_bytes()
    audit.write_bytes(canonical(dict(qualified=True)) + b"\n")
    with pytest.raises(ValueError, match="failed release sample"):
        census.run("depth", packets=True, write=True)
    audit.write_bytes(original)
    with pytest.raises(ValueError, match="Missing frozen packet"):
        census.run("depth", write=True)
    census.run("depth", packets=True, write=True)
    with pytest.raises(ValueError, match="reader"):
        census.run("depth", write=True)
    folder = news_draw.ROOT / "audit/census-depth-1"
    order = census.groups("depth", ids[2:])["census-depth-1"]
    votes = {uid: (YES, ZERO) for uid in order}
    ratings(folder, order[::-1], votes)
    with pytest.raises(ValueError, match="order"):
        census.run("depth", write=True)
    ratings(folder, order, votes)
    census.run("depth", write=True)
    votes[ids[2]] = (YES, YES)
    ratings(folder, order, votes)
    with pytest.raises(ValueError, match="frozen artifact"):
        census.run("depth", write=True)
    assert census.public("depth")[0]["counts"]["paired"] == 0


def test_packet_helpers_reject_metadata_and_accept_an_independent_draw(tmp_path, monkeypatch):
    monkeypatch.setattr(news_draw, "ROOT", tmp_path)
    uid = "0" * 16
    _, result, source = source_row()
    row = dict(id=uid, passage=source["passage"], **result["proposal"])
    panels = census.groups("other", [uid])
    for field in ("outcome", "title", "route", "previous"):
        with pytest.raises(ValueError, match="unmasked"):
            census.prepare(panels, {uid: dict(row, **{field: 1})}, write=True)
    packets, hashes = census.prepare(panels, {uid: row}, write=True)
    draw = tmp_path / "draw.json"
    draw.write_bytes(canonical(hashes))
    ratings(tmp_path / "audit/census-other-1", [uid], {uid: (YES, NO)})
    raw, votes, readers = census.grade(packets)
    assert (
        public_audit.score_pair(public_audit.parse_table(raw, single_audit.VOTE)[uid]) == votes[uid]
    )
    assert census.report("other", {uid: row}, votes, readers, draw=draw)["draw"] == digest(
        draw.read_bytes()
    )


def test_cli_keeps_diagnostics_private(monkeypatch, capsys):
    def fail(**kwargs):
        raise ValueError("synthetic private material")

    monkeypatch.setattr(census, "run", fail)
    assert census.main(["earlier", "--packets"]) == 1
    assert census.main(["synthetic private material"]) == 1
    assert "private" not in capsys.readouterr().out


def test_failed_full_draw_replays_original_packets_and_every_vote(tmp_path, monkeypatch):
    """Start at a synthetic offline replay result. Run the original draw and scoring unchanged."""
    wave = "depth"
    for module in (census, single_audit):
        monkeypatch.setattr(module, "AUDITS", tmp_path)
    for module in (news_draw, single_audit):
        monkeypatch.setattr(module, "ROOT", tmp_path / "private")
    monkeypatch.setattr(supplement, "DEST", tmp_path / "stages")
    monkeypatch.setattr(single_audit.expansion, "PUBLIC", tmp_path)
    monkeypatch.setattr(census.single_screen, "method", lambda: {})
    samples = [example(i, wave) for i in range(404)]
    held = samples[-1][1]
    del held["checked"]
    held["outcome"] = "scope-event"
    pairs = [(ref, r) for ref, r, _ in samples]
    sources = {ref["item"]: src for ref, _, src in samples}
    for module in (census, single_audit):
        monkeypatch.setattr(module, "resolve", lambda ref: sources[ref["item"]])
    manifest = tmp_path / "depth.json"
    priority = dict(count=404, cohorts=["management"], languages=["english"])
    manifest.write_bytes(canonical(dict(groups=dict(priority=priority, control=dict(count=0)))))
    replay = dict(
        ready=True,
        wave=wave,
        schema=single_replay.VERSION,
        workflow_sha256=census.file_hash(Path(single_replay.__file__)),
        protocol={},
        manifest=census.file_hash(manifest),
        files={"priority/result-00000.jsonl": "f" * 64},
        by_kind=dict(
            priority=dict(
                ready=True, rows=404, proposed=404, outcomes={"supported": 403, "scope-event": 1}
            ),
            control=dict(ready=True, rows=0, proposed=0, outcomes={}),
        ),
    )
    cost = tmp_path / "cost.json"
    cost.write_bytes(canonical(replay) + b"\n")
    monkeypatch.setattr(single_audit, "cost", lambda name: cost)
    monkeypatch.setattr(single_replay, "run", lambda *a, **kw: ({"priority": pairs}, replay))
    packets = single_audit.draw(wave, pairs, write=True)
    for name, packet in packets.items():
        folder = news_draw.ROOT / "audit" / name
        order = [row["id"] for row in packet]
        ratings(folder, order, {k: (YES, NO if i % 4 == 0 else YES) for i, k in enumerate(order)})
    result, eligible, original_votes = single_audit.grade(wave, packets, write=True)
    assert not result["qualified"] and len(original_votes) == 401
    stage = supplement.DEST / wave
    stage.mkdir(parents=True)
    meta = dict(
        format=single_stage.FORMAT,
        stage=wave,
        baseline=census.PARENT,
        individual=False,
        admission="sample-only",
        proof=single_stage.proof(wave),
        counts=dict(passed=result["paired"], repeated_claim=0, held=result["withheld"]),
    )
    (stage / "manifest.json").write_bytes(canonical(meta) + b"\n")
    frozen = {p: p.read_bytes() for p in single_audit.paths(wave)}
    census.run(wave, packets=True, write=True)
    extra = news_draw.ROOT / "audit" / "census-depth-1"
    ids = [json.loads(line)["id"] for line in (extra / "packet.jsonl").read_bytes().splitlines()]
    assert len(ids) == 3 and set(ids) == eligible.keys() - original_votes.keys()
    ratings(extra, ids, dict.fromkeys(ids, (YES, YES)))
    assert census.run(wave, write=True)[1]["paired"] == 3
    assert all(path.read_bytes() == raw for path, raw in frozen.items())
    previous = news_draw.ROOT / "audit" / "primary-depth-1" / "a.tsv"
    previous.write_bytes(previous.read_bytes().replace(b"private reason", b"revised reason", 1))
    with pytest.raises(ValueError, match="private and public"):
        census.run(wave)
