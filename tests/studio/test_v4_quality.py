"""Reject malformed evidence, cross-sample leaks and approvals that silently edit content."""

import json
from collections import Counter
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest

from funatlas.studio.cohorts import assemble, export, restore
from funatlas.studio.fieldwork import EXPANDED
from funatlas.studio.updates import digest, encode, initial, load
from funatlas.studio.wiki import WikiReference
from scripts.studio import refresh
from scripts.studio.field import admission, admit_build, wiki_rules
from scripts.studio.field.annotation import compact
from scripts.studio.field.casual import order
from scripts.studio.field.refine import project, public_record
from scripts.studio.field.selection import spread
from tests.studio.test_v4_field import candidate, fragment, reply
from tests.studio.test_v4_updates import addition, observation

ROOT = Path(__file__).resolve().parents[2] / "eval/v04"


def test_sampling_frame_preserves_depth_and_disjoint_discovery_groups(pack, tmp_path):
    folder = ROOT / "casual"
    extended = assemble(
        pack, folder / "candidates.jsonl", folder / "catalog.jsonl", folder / "facets.json"
    )
    deep, light = order(extended, True), order(extended, False)
    assert set(deep) == extended.sampled
    assert Counter(extended.genres[a] for a in deep) == {
        g: 80 for g in ("arcade", "idle", "management", "puzzle", "tabletop")
    }
    assert len(set(deep + light)) == len(deep + light) == 6056
    assert set(pack.catalog).isdisjoint(deep + light)
    assert len(set(extended.genres[a] for a in deep[:5])) == 5
    metadata = export(extended, tmp_path)
    restored = restore(pack, tmp_path, **metadata)
    assert restored.genres == extended.genres
    assert restored.sampled == extended.sampled
    assert restored.topics == extended.topics
    assert not pack.genres
    with pytest.raises(ValueError, match="already extended"):
        restore(extended, tmp_path, **metadata)
    taxonomy = tmp_path / "taxonomy.json"
    taxonomy.write_bytes(taxonomy.read_bytes().replace(b"timing window", b"hacked timing"))
    with pytest.raises(ValueError, match="taxonomy"):
        restore(pack, tmp_path, **metadata)
    metadata["taxonomy_sha256"] = sha256(taxonomy.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="topic definitions"):
        restore(pack, tmp_path, **metadata)


def test_depth_source_cells_precede_popularity_and_patch_repeats():
    base = fragment()

    def item(i, stream, rank, source):
        return replace(
            base,
            stratum=stream,
            source=base.source.model_copy(update={"key": source}),
            span=base.span.model_copy(update={"sha256": sha256(str(i).encode()).hexdigest()}),
            rank=rank,
        )

    strata = {
        "en-up": [item(i, "en-up", i, f"review{i}") for i in range(100)],
        "zh-recent-down": [item(100, "zh-recent-down", 2, "minority")],
        "patch": [
            item(101, "patch", 50, "same"),
            item(102, "patch", 49, "same"),
            item(103, "patch", 4, "other"),
            item(104, "patch", 2, "weak"),
        ],
    }
    narrow = spread(strata, depth=False)
    assert len(narrow) == 8
    assert narrow[1].stratum == "zh-recent-down"
    assert [f.source.key for f in narrow[-2:]] == ["same", "other"]
    deep = spread(strata, depth=True)
    assert len({f.key for f in deep}) == 32 + 3
    assert deep == spread({k: v[::-1] for k, v in strata.items()}, depth=True)


def test_reindexing_never_upgrades_uncertainty_or_leaks_optional_anchors():
    c = candidate()
    verdict = dict(
        key=c.fragment.key,
        index={"status": "stance", "facets": ["neutral"]},
        fields={"status": "ok", "condition": "after paying for another shop roll"},
    )
    changed = project(c, verdict)
    assert changed.row.note.experience.stance == "unassessed"
    assert changed.row.note.experience.response is None
    assert c.row.note.experience.stance == "negative"
    public = public_record(verdict)
    assert "condition_sha256" in public["fields"]
    assert "condition" not in public["fields"] and "condition" in verdict["fields"]
    verdict["index"]["facets"] = ["positive"]
    assert project(c, verdict) is None
    with pytest.raises(ValueError, match="Mismatched"):
        project(c, {**verdict, "key": "changed"})


@pytest.mark.parametrize(
    "fields,outcome",
    [
        (["A concrete choice", 1, 1, 1, 1], "pass"),
        (["A concrete choice", 1, 0, 1, 0], "scope"),
        (["A concrete choice", 1, 1, 0, 1], "utility"),
        (["No", 1, 1, 1, 1], "utility"),
        (["A concrete choice", True, 1, 1, 1], "invalid"),
        (["A concrete choice", 1, 1, 1], "invalid"),
    ],
)
def test_all_admission_fields_are_required(fields, outcome):
    assert admission.verdict("fields4", fields) == outcome


def test_admission_receipts_bind_model_and_require_two_distinct_completed_checks(tmp_path):
    c = candidate()
    (tmp_path / "receipts").mkdir()
    policy = ["direct4", "fields4"]
    records = []
    for mode, answer in zip(policy, [["pass"], ["A concrete choice", 1, 1, 1, 1]], strict=True):
        meter = SimpleNamespace(
            measure=lambda _stage, body, a=answer: reply(body, compact({"rows": [[0, *a]]}))
        )
        result = admission.examine((c,), tmp_path, mode, meter)
        assert result == admission.examine((c,), tmp_path, mode, None)
        assert c.fragment.text not in str(result)
        records.append(result)
    path = tmp_path / "admission.jsonl"
    path.write_text("".join(compact(r) + "\n" for r in records))
    votes, charges = admit_build.verify_calls(path, policy)
    assert votes[c.fragment.key] == dict.fromkeys(policy, "pass") and len(charges) == 2
    for bad in (
        records[:1],
        records * 2,
        records[::-1],
        [records[0], dict(records[1], finish="length")],
    ):
        path.write_text("".join(compact(r) + "\n" for r in bad))
        with pytest.raises(ValueError):
            admit_build.verify_calls(path, policy)


def wiki_fixture():
    text = "A switch opens the exit only while both characters are on adjacent tiles."
    source = WikiReference.model_validate_json(
        (ROOT / "wiki/references.jsonl").read_bytes().splitlines()[0]
    )
    ref = source.model_copy(
        update={"sha256": sha256(text.encode()).hexdigest(), "nbytes": len(text.encode())}
    )
    return wiki_rules.segments(ref, text, "sample")[0]


def test_wiki_disagreement_missing_cues_and_excess_precision_are_excluded():
    f = wiki_fixture()
    proposed = [
        "position",
        "The two characters must stand next to each other for the exit switch to work.",
    ]
    index = ["both characters", "position", "none"]
    status, approved = wiki_rules.candidate(f, proposed, index)
    assert status == "candidate"
    assert approved.note.kind == "rule" and approved.note.experience is None
    assert approved.source.wiki == f.source.wiki
    assert wiki_rules.candidate(f, proposed, ["both characters", "tempo", "none"])[0] == "topic"
    assert (
        wiki_rules.candidate(f, proposed, ["imaginary phrase", "position", "none"])[0]
        == "index-cue"
    )
    assert (
        wiki_rules.candidate(f, ["position", proposed[1] + " Wait 15 seconds."], index)[0]
        == "number"
    )


def test_wiki_truncation_requires_an_actual_complete_retry(tmp_path):
    (tmp_path / "receipts").mkdir()
    a = wiki_fixture()
    b = replace(a, source=a.source.model_copy(update={"key": "changed-w1"}))
    calls = []

    def scripted(stage, body):
        rows = json.loads(body["messages"][-1]["content"])
        if stage == "wiki04-index":
            return reply(
                body,
                compact({"rows": [[i, "both characters", "position", "none"] for i, _ in rows]}),
            )
        if stage == "wiki04-extract":
            return reply(
                body,
                compact(
                    {
                        "rows": [
                            [
                                i,
                                "position",
                                "The two characters must stand next to each other for the exit switch to work.",
                            ]
                            for i, _ in rows
                        ]
                    }
                ),
            )
        if len(rows) > 1 or rows[0]["id"] == 0:
            return reply(body, "unusable fragment", finish="length")
        return reply(body, compact({"rows": [[1, "yes", "on adjacent tiles"]]}))

    outcomes, accepted = wiki_rules.check_batch(
        (a, b), tmp_path, SimpleNamespace(measure=scripted), calls
    )
    assert [d["decision"] for d in outcomes] == ["unverified", "accepted"]
    assert [o.note.key for o in accepted] == [b.key]
    assert all("unusable fragment" not in f.read_text() for f in (tmp_path / "receipts").iterdir())
    assert wiki_rules.check_batch((a, b), tmp_path, None, []) == (outcomes, accepted)
    assert [r["finish"] for r in calls] == ["stop", "stop", "length", "length", "stop"]


@pytest.mark.parametrize(
    "values", ["", "one\tunknown\twhy", "two\tpass\t", "three\thold\ta\nthree\tpass\tb"]
)
def test_wiki_holds_cannot_be_empty_duplicated_or_ambiguous(tmp_path, values):
    table = tmp_path / "validation.tsv"
    table.write_text("key\tdecision\treason\n" + values)
    with pytest.raises(ValueError):
        wiki_rules.dispositions(table)


def test_operator_may_remove_but_never_rewrite_a_staged_selection(pack, tmp_path, monkeypatch):
    state = initial(replace(pack, plan=pack.plan.model_copy(update={"pack": EXPANDED})))
    left = observation(state, body=b"Retained note")
    right = observation(state, body=b"Withheld change", patch=True)
    full = addition(state, left, right)
    for unwanted in ([left.note.key, right.note.key], [right.note.key] * 2, ["unknown"]):
        with pytest.raises(ValueError):
            refresh.select(full, unwanted)
    chosen = refresh.select(full, [right.note.key])
    assert chosen.observations == [left]
    assert [w.channel for w in chosen.windows] == ["review"]
    monkeypatch.setattr(refresh, "draft", lambda *_: full)
    refresh.stage(state, tmp_path, exclude=[right.note.key])
    assert (tmp_path / "candidate.json").read_bytes() == encode(full)
    directory = tmp_path / "private"
    directory.mkdir(mode=0o700)
    altered = left.model_copy(
        update={
            "note": left.note.model_copy(
                update={"statement": "One player claimed an unrelated benefit."}
            )
        }
    )
    forged = addition(state, altered)
    (tmp_path / f"selection-{digest(forged)}.json").write_bytes(encode(forged))
    with pytest.raises(ValueError, match="exactly match"):
        refresh.authorize(state, tmp_path, directory, digest(forged))
    assert not list(directory.iterdir())
    refresh.authorize(state, tmp_path, directory, digest(chosen))
    updated = load(state.pack, directory / (digest(chosen) + ".json"))
    assert left.note.key in updated.pack.notes and right.note.key not in updated.pack.notes
    assert updated.cutoff(right.app, "announcement") == state.original_cutoff


def test_stream_annotates_only_committed_sources_and_resumes(tmp_path, monkeypatch):
    from scripts.studio.field import capture, casual
    from scripts.studio.field.capture import digest as checksum

    calls = []
    seen = []
    missing = {("zh-recent", 24)}

    def page(client, app, stream, until, pause):
        calls.append((stream, app))
        if (stream, app) in missing:
            raise ValueError("Incomplete")
        return {"stream": stream, "app": app, "until": until, "received": 0, "records": []}

    def annotate(app, pack, folder, private, meter):
        assert capture.complete(folder / str(app))
        seen.append(app)
        (private / f"refined-casual-{app}.json").write_text(checksum(str(app)))

    monkeypatch.setattr(capture, "get", page)
    monkeypatch.setattr(casual, "process", annotate)
    args = (
        None,
        tmp_path / "source",
        tmp_path / "private",
        (([21, 22], True), ([23, 24], False)),
        2,
        1,
        None,
    )
    with pytest.raises(RuntimeError, match="1 titles"):
        casual.stream(*args)
    assert sorted(seen) == [21, 22, 23]
    assert len(calls) == 12
    missing.clear()
    casual.stream(*args)
    casual.stream(*args)
    assert sorted(seen) == [21, 22, 23, 24]
    assert len(calls) == 13 and calls[-1] == ("zh-recent", 24)
