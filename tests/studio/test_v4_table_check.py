"""Read the delivered tables independently of the objects used to write them."""

import csv
import io
import json
from hashlib import sha256
from types import SimpleNamespace

import pytest

from funatlas.studio.discovery import describe
from funatlas.studio.fieldwork import FIELD, Observation
from funatlas.studio.records import Screening
from scripts.studio.field.backfill import DEST
from scripts.studio.field.table_check import archive_reader, check, rows, supplement
from scripts.studio.package import cell, manifest


def encode(value):
    return (json.dumps(value) + "\n").encode()


def digest(data):
    return sha256(data).hexdigest()


def write(data, name, items):
    fields = list(dict.fromkeys(k for item in items for k in item))
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(fields)
    for row in items:
        writer.writerow(cell(row.get(k)) for k in fields)
    data[name + ".csv"] = stream.getvalue().encode()
    data[name + ".jsonl"] = b"".join(map(encode, items))
    data[name + ".schema.json"] = encode({"properties": {k: {} for k in fields}})


def readings(data, name):
    return list(map(json.loads, data[name + ".jsonl"].splitlines()))


def source_ledgers(app):
    """Exercise all four public source formats on one title, using the real export path."""
    prefix = f'{{"app":{app},'.encode()
    ledger = [
        Observation.model_validate_json(line)
        for name in ("observations", "rules")
        for line in (FIELD / (name + ".jsonl")).read_bytes().splitlines()
        if line.startswith(prefix)
    ]
    article = next(o.source.wiki for o in ledger if o.source.wiki)
    notes = {o.note.key: o.note for o in ledger}
    raw = json.loads((FIELD / "screening.json").read_bytes())
    screening = {k: Screening.model_validate(raw[k]) for k in notes if k in raw}
    pack = SimpleNamespace(
        apps=dict.fromkeys(notes, app),
        listing=lambda _: SimpleNamespace(app=app, title=article.game),
        genres={app: article.genre},
        notes=notes,
        sources={o.source.key: o.source for o in ledger},
        changes={o.note.key: o.transition for o in ledger if o.transition},
        screening=screening,
        studies={},
    )
    evidence = describe(pack, "0" * 64, list(notes)).records
    result = {
        "field/screening.json": encode({k: raw[k] for k in screening}),
        "wiki/references.jsonl": encode(article.model_dump(mode="json")),
        "field/taxonomy.json": encode({"facets": {"7": "Casual"}}),
        "field/catalog.jsonl": encode(
            dict(
                genre="idle",
                fetched="2026-01-01T00:00:00Z",
                row=dict(app=11, title=" + Action", tags=[7], reviews=3),
            )
        ),
    }
    decisions = ["app\tstage\tkey\tsample\toutcome\n"]
    accepted = []
    observations, rules = [], []
    for row in ledger:
        key = row.note.key
        line = row.model_dump_json(exclude_none=True).encode() + b"\n"
        if row.source.wiki:
            rules.append(line)
            accepted.append(
                dict(
                    key=key,
                    decision="accepted",
                    span=row.note.span.model_dump(),
                    statement_sha256=digest(row.note.statement.encode()),
                )
            )
        else:
            observations.append(line)
            decisions.append(f"{app}\t{screening[key].stage}\t{key}\t{row.sample}\tpublished\n")
    result["field/observations.jsonl"] = b"".join(observations)
    result["audit/decisions.tsv"] = "".join(decisions).encode()
    result["wiki/rules.jsonl"] = b"".join(rules)
    result["wiki/verification.jsonl"] = encode(
        dict(app=app, revision=article.revision, sha256=article.sha256, decisions=accepted)
    )
    result["wiki/source-seal.json"] = encode(
        dict(references_sha256=digest(result["wiki/references.jsonl"]))
    )
    result["wiki/audit.json"] = encode(
        dict(
            articles=1,
            rules=len(rules),
            rules_sha256=digest(result["wiki/rules.jsonl"]),
            verification_sha256=digest(result["wiki/verification.jsonl"]),
        )
    )
    return result, pack, article, evidence


@pytest.fixture(scope="module")
def sample():
    app = 2379780
    result, pack, article, evidence = source_ledgers(app)
    game = dict(app=11, genre="idle", game=" + Action")
    write(
        result,
        "games",
        [
            dict(
                **game,
                lead_keys=[],
                note_keys=["a", "b"],
                store="https://store.steampowered.com/app/11/?l=english",
                tags=["Casual"],
                reviews=3,
                retrieved="2026-01-01T00:00:00+00:00",
            ),
            dict(
                app=app,
                genre=article.genre,
                game=article.game,
                store=f"https://store.steampowered.com/app/{app}/?l=english",
                lead_keys=[],
                note_keys=list(pack.notes),
            ),
        ],
    )
    result["audit/by-game.tsv"] = (
        f"app\ttitle\tgenre\tstore_leads\n11\t + Action\tidle\t0\n{app}\t{article.game}\t{article.genre}\t0\n"
    ).encode()
    write(
        result,
        "evidence",
        [
            *(
                dict(**game, key=k, source="review", kind="report", studies=["sample"])
                for k in "ab"
            ),
            *(item.model_dump(mode="json") for item in evidence),
        ],
    )
    positive = [o.key for o in evidence if o.experience and o.experience.stance == "positive"]
    negative = [o.key for o in evidence if o.experience and o.experience.stance == "negative"]
    views = [
        dict(positive=a, negative=b, mechanic="A choice")
        for a, b in zip(positive[:2], negative[:2], strict=True)
    ]
    timeline = [
        dict(change=a, review=b, mechanic="An operation", relation="same_operation")
        for a, b in zip(list(pack.changes)[:2], negative[:2], strict=True)
    ]
    write(result, "contrasts", views)
    write(result, "timeline", timeline)
    write(result, "studies", [dict(id="sample", support=["a"], counter=["b"])])
    result["field/views.jsonl"] = result["contrasts.jsonl"]
    result["field/timeline.jsonl"] = result["timeline.jsonl"]
    result["audit/view-review.tsv"] = (
        "positive\tnegative\tdecision\treason\n"
        + "".join(f"{v['positive']}\t{v['negative']}\tretain\ttrade-off\n" for v in views)
    ).encode()
    result["audit/chronology-review.tsv"] = (
        "change\treview\tdecision\treason\n"
        + "".join(f"{v['change']}\t{v['review']}\tretain\t{v['relation']}\n" for v in timeline)
    ).encode()
    rules = sum(o.source == "wiki" for o in evidence)
    result["field/manifest.json"] = encode(
        dict(
            count=len(evidence),
            rules=rules,
            views=len(views),
            timeline=len(timeline),
            **{
                name.split("/")[1].split(".")[0] + "_sha256": digest(data)
                for name, data in result.items()
                if name.startswith("field/") or name == "wiki/rules.jsonl"
            },
        )
    )
    revision = digest(result["field/manifest.json"])
    counts = dict(
        catalog=2,
        anchors=len(evidence) + 2,
        screened_units=0,
        steam_reviews=2 + sum(o.source == "review" for o in evidence),
        discussion_notes=sum(o.source == "discussion" for o in evidence),
        changes=len(pack.changes),
        wiki_rules=rules,
        paired_views=len(views),
        change_links=len(timeline),
        studies=1,
    )
    result["version.json"] = encode(dict(dataset=revision, counts=counts))
    files = {
        k.removeprefix("audit/"): digest(v) for k, v in result.items() if k.startswith("audit/")
    }
    result["audit/audit.json"] = encode(dict(revision=revision, coverage=counts, files=files))
    second_readings(result, views, revision, files)
    return result


def second_readings(result, views, revision, files):
    reviews = []
    for i, (view, sheet) in enumerate(zip(views, ["judgments", "followup"], strict=True)):
        review = dict(
            id=("d001", "x001")[i],
            reason=("trade-off", "unclear")[i],
            rationale="One reading of the pair.",
        )
        result[f"readings/{sheet}.tsv"] = (
            "id\treason\trationale\n" + "\t".join(review.values()) + "\n"
        ).encode()
        reviews.append(
            dict(
                **review,
                positive=view["positive"],
                negative=view["negative"],
                editorial="trade-off",
                masked_pass=i == 0,
            )
        )
    result["readings/review.json"] = encode(
        dict(
            dataset=revision,
            editorial_sha256=files["view-review.tsv"],
            original_sha256=digest(result["readings/judgments.tsv"]),
            followup_sha256=digest(result["readings/followup.tsv"]),
            pairs=[dict(**review, released=True) for review in reviews],
        )
    )
    result["field/view-assessments.json"] = encode(reviews)


@pytest.fixture
def tables(sample):
    return sample.copy()


def test_offline_tables_and_declared_schemas_agree(tables):
    assert check(tables.get)["rows"]["discussion_notes"] == 1
    assert check(tables.get, schemas=True)["rows"]["paired_views"] == 2
    tables["games.csv"] = tables["games.csv"].replace(b"' +", b" +")
    with pytest.raises(ValueError, match="CSV disagrees"):
        list(rows(tables.get, "games", schemas=False))


@pytest.mark.parametrize(
    ("name", "bad", "message"),
    [
        ("timeline", dict(change="a", review="b"), "Broken timeline"),
        ("contrasts", dict(positive="b", negative="a"), "Broken contrasts"),
        ("studies", dict(id="study", support=["z"], counter=["a"]), "study reference"),
    ],
)
def test_consistent_but_mislinked_exports_fail(tables, name, bad, message):
    write(tables, name, [bad])
    with pytest.raises(ValueError, match=message):
        check(tables.get)


@pytest.mark.parametrize(("table", "field"), [("contrasts", "negative"), ("timeline", "review")])
def test_same_game_swap_keeps_both_stances_and_counts_but_breaks_provenance(tables, table, field):
    a, b = readings(tables, table)
    a[field], b[field] = b[field], a[field]
    write(tables, table, [a, b])
    with pytest.raises(ValueError, match="Broken"):
        check(tables.get)


def test_changed_mechanic_does_not_change_either_endpoint(tables):
    views = readings(tables, "contrasts")
    views[0]["mechanic"] = "Something unrelated"
    write(tables, "contrasts", views)
    with pytest.raises(ValueError, match="Broken contrasts"):
        check(tables.get)


def test_independent_objection_cannot_disappear_from_both_exports(tables):
    assessments = json.loads(tables["field/view-assessments.json"])
    review = json.loads(tables["readings/review.json"])
    for item in [assessments[1], review["pairs"][1]]:
        item.update(reason="trade-off", masked_pass=True)
    tables["field/view-assessments.json"] = encode(assessments)
    tables["readings/review.json"] = encode(review)
    with pytest.raises(ValueError, match="independent reading"):
        check(tables.get)


def test_repeated_pair_cannot_take_over_another_pairs_assessment(tables):
    assessments = json.loads(tables["field/view-assessments.json"])
    review = json.loads(tables["readings/review.json"])
    for item in [assessments[1], review["pairs"][1]]:
        item.update({k: assessments[0][k] for k in ("positive", "negative")})
    tables["field/view-assessments.json"] = encode(assessments)
    tables["readings/review.json"] = encode(review)
    with pytest.raises(ValueError, match="independent reading"):
        check(tables.get)


def test_first_duplicate_value_cannot_hide_another_statement(tables):
    tables["evidence.jsonl"] = tables["evidence.jsonl"].replace(
        b'"statement":', b'"statement":"Injected claim","statement":', 1
    )
    with pytest.raises(ValueError, match="Repeated JSON field"):
        check(tables.get)


@pytest.mark.parametrize(
    ("channel", "key", "value"),
    [
        ("review", "statement", "One player reported an invented drawback."),
        ("review", "digest", "f" * 64),
        ("review", "url", "https://example.org/"),
        ("review", "span.start", 12345),
        ("review", "recommended", 1),
        ("review", "experience.condition", "Invented condition"),
        ("review", "screening.stage", "casual"),
        ("review", "language", "unknown"),
        ("review", "retrieved", "2001-01-01T00:00:00+00:00"),
        ("discussion", "discussion.thread", "different-thread"),
        ("discussion", "normalization", "review"),
        ("announcement", "relation.effect", "An unrelated change"),
        ("announcement", "recorded", None),
        ("wiki", "wiki.credit", "Another article"),
        ("wiki", "wiki.identity.revision", 1),
        ("wiki", "topics", ["other"]),
    ],
)
def test_matching_csv_and_json_cannot_replace_published_fields(tables, channel, key, value):
    items = readings(tables, "evidence")
    item = next(r for r in items if r["source"] == channel and "statement" in r)
    path = key.split(".")
    for k in path[:-1]:
        item = item[k]
    item[path[-1]] = value
    write(tables, "evidence", items)
    with pytest.raises(ValueError, match="published ledger"):
        check(tables.get)


@pytest.mark.parametrize(
    "name",
    [
        "field/manifest.json",
        "field/screening.json",
        "field/observations.jsonl",
        "field/timeline.jsonl",
        "field/views.jsonl",
        "field/catalog.jsonl",
        "field/taxonomy.json",
        "wiki/references.jsonl",
        "wiki/verification.jsonl",
        "wiki/rules.jsonl",
        "audit/by-game.tsv",
        "audit/decisions.tsv",
    ],
)
def test_changed_ledger_cannot_be_trusted(tables, name):
    tables[name] += b" "
    with pytest.raises(ValueError, match="Checksum mismatch"):
        check(tables.get)


def test_changed_catalog_and_study_backlink(tables):
    games = readings(tables, "games")
    games[0]["tags"] = ["Another tag"]
    changed = tables.copy()
    write(changed, "games", games)
    with pytest.raises(ValueError, match="catalog metadata"):
        check(changed.get)
    evidence = readings(tables, "evidence")
    evidence[0]["studies"] = []
    write(tables, "evidence", evidence)
    with pytest.raises(ValueError, match="study backlinks"):
        check(tables.get)


def test_packaged_reader_protects_inherited_rows_without_a_separate_ledger(tables, tmp_path):
    (tmp_path / "CHECKSUMS.sha256").write_bytes(manifest(tables))
    evidence = readings(tables, "evidence")
    evidence[0]["kind"] = "attribution"
    write(tables, "evidence", evidence)
    for name, content in tables.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    with pytest.raises(ValueError, match="Checksum mismatch for evidence"):
        check(archive_reader(tmp_path))


@pytest.mark.parametrize("corruption", ["flags", "source", "selection"])
def test_optional_update_must_still_match_its_ledger_after_rehash(corruption):
    files = (
        "update.json",
        "selection.json",
        "selection.sha256",
        "topics.json",
        "seal.json",
        "ledger.jsonl",
        "summary.json",
        "review.tsv",
    )
    data = {name: (DEST / name).read_bytes() for name in files}
    update = json.loads(data["update.json"])
    row = update["observations"][0]
    key = row["note"]["key"]
    if corruption == "flags":
        screening = update["screening"][key]
        screening["appraisal_disputed"] = not screening["appraisal_disputed"]
    elif corruption == "source":
        row["source"]["sha256"] = row["note"]["digest"] = "0" * 64
    else:
        selection = json.loads(data["selection.json"])
        selection["packets"][str(row["app"])].remove(key)
        data["selection.json"] = encode(selection)
        seal = json.loads(data["seal.json"])
        seal["selection_sha256"] = digest(data["selection.json"])
        data["selection.sha256"] = seal["selection_sha256"].encode()
        data["seal.json"] = encode(seal)
    data["update.json"] = encode(update)
    summary = json.loads(data["summary.json"])
    summary["seal_sha256"] = digest(data["seal.json"])
    summary["update"] = digest(data["update.json"])
    data["summary.json"] = encode(summary)
    data["activation.json"] = encode({"dataset": summary["update"]})
    games = dict.fromkeys(r["app"] for r in summary["cases"])
    base = summary["dataset"]
    known = set()
    with pytest.raises(ValueError, match=r"Unbound historical review|outside selection"):
        supplement(
            lambda p: data[p.split("/")[1]],
            "supplement",
            base,
            base,
            "2026-12-15T00:00:00Z",
            games,
            known,
        )
    assert not known
