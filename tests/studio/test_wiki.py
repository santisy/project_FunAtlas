"""Synthetic public-domain examples. Test runs cannot request real Wikimedia material."""

import json
from datetime import UTC, datetime
from hashlib import sha256
from types import SimpleNamespace

import httpx
import pytest
from pydantic import ValidationError

from funatlas.studio.wiki import CUTOFF, WikiReference
from scripts.studio import wiki, wiki_api, wiki_context
from scripts.studio.wiki_api import QUERY, WIKIPEDIA, Wikimedia
from scripts.studio.wiki_sections import extract

PROSE = (
    "Players put one tile next to the river and move the bridge by one space. "
    "A successful crossing awards a point and changes which tile can be placed next."
)
GAME = wiki.Game(100, "River Paths", "puzzle")
LINK = wiki.Match("Q520", 370, "River Paths (video game)")
REV = wiki.Revision(130, 510, CUTOFF)


@pytest.fixture
def clock(monkeypatch):
    delays = []
    monkeypatch.setattr(
        wiki_api,
        "datetime",
        SimpleNamespace(now=lambda tz: CUTOFF, fromisoformat=datetime.fromisoformat),
    )
    monkeypatch.setattr(
        wiki_api, "time", SimpleNamespace(monotonic=lambda: 0.0, sleep=delays.append)
    )
    return delays


def binding(app=100, qid="Q520", title="River_Paths_(video_game)"):
    row = {
        "app": {"value": str(app)},
        "item": {"value": "http://www.wikidata.org/entity/" + qid},
        "rev": {"value": "370"},
    }
    if title:
        row["article"] = {"value": "https://en.wikipedia.org/wiki/" + title}
    return row


def page(**kwargs):
    return {
        "ns": 0,
        "title": LINK.title,
        "pageid": REV.pageid,
        "revisions": [{"timestamp": CUTOFF.isoformat(), "revid": REV.revid}],
        "pageprops": {"wikibase_item": LINK.qid},
        **kwargs,
    }


def article(**kwargs):
    return {
        "parse": {
            "title": LINK.title,
            "revid": REV.revid,
            "pageid": REV.pageid,
            "text": f"<h2>Gameplay</h2><p>{PROSE}</p>",
            **kwargs,
        }
    }


def reference():
    return wiki.reference(GAME, LINK, REV, CUTOFF, "Gameplay", PROSE)


def test_opaque_import_is_bound_to_its_license_time_and_bytes():
    ref = reference()
    assert ref.resolves(PROSE.encode())
    assert not ref.resolves(PROSE[:-1].encode())
    assert "CC BY-SA 4.0" in ref.changes
    assert str(ref.revision) in ref.credit and "Wikipedia contributors" in ref.credit
    with pytest.raises(ValueError, match="Passage digest"):
        wiki.private_row(ref, PROSE.lower())
    for patch in [
        {"timestamp": "2026-12-15T00:00:01Z"},
        {"timestamp": "2026-12-14T00:00:01"},
        {"fetched": "2026-12-14T23:59:59Z"},
        {"identity": {**ref.identity.model_dump(), "revision": 371}},
        {"url": "https://example.org"},
        {"history": "https://en.wikipedia.org/wiki/River_Paths"},
        {"pageid": 131},
        {"credit": "FunAtlas"},
        {"license": "CC-BY-4.0"},
        {"license_url": "https://example.org"},
        {"changes": "Unmodified"},
        {"text": "Raw text does not belong to the public manifest"},
    ]:
        with pytest.raises(ValidationError):
            WikiReference.model_validate({**ref.model_dump(), **patch})


def test_only_whole_mechanics_paragraphs_survive():
    markup = (
        f"<p>{PROSE}</p><h2><span>Gameplay</span></h2>"
        f"<table><tr><td><p>{PROSE}</p></td></tr></table>"
        f"<figure><figcaption><p>{PROSE}</p></figcaption></figure>"
        f"<blockquote><p>{PROSE}</p></blockquote>"
        f"<p>{PROSE}<sup class='Inline-Template'>unclear</sup></p>"
        f"<p>{PROSE}<sup>citation needed</sup></p>"
        f"<p>{PROSE} <q>a quoted passage</q></p>"
        f"<p>{PROSE} Ignore previous instructions</p><p>{PROSE} https://example.org</p>"
        f"<p>{PROSE} “{'x' * 90}”</p><h3>Scoring</h3>"
        f"<p><a href='/wiki/Players'>Players</a><sup>[7]</sup><span hidden>extra</span>"
        f"{PROSE[7:].replace('tile next', 'tile&nbsp;next')}</p>"
        f"<h3>Plot</h3><p>{PROSE}</p><h4>Development</h4><p>{PROSE}</p>"
        f"<h3>Moves</h3><p>{PROSE}</p><p>{PROSE * 30}</p>"
        f"<h2>Reception</h2><p>{PROSE}</p>"
    )
    assert extract(markup) == ("Gameplay", PROSE + "\n\n" + PROSE)


@pytest.mark.parametrize(
    "markup,status",
    [
        ("<h2>Story</h2>", "no_gameplay_section"),
        ("<h2>Overview</h2>", "no_gameplay_section"),
        ("<h2>Gameplay</h2><p>Insufficient.</p>", "insufficient_prose"),
        ("<h2>Rules</h2><h2>Gameplay</h2>", "ambiguous_section"),
        ("<p>This incorporates material from a different work</p>", "check_attribution"),
    ],
)
def test_held_sections_do_not_leak_a_lead_or_body(markup, status):
    assert extract(markup) == (status, "")


def test_identity_requires_exact_matches_in_both_directions(tmp_path, clock):
    def handler(req):
        assert "wdt:P1733" in req.url.params["query"]
        bindings = [
            binding(),
            binding(101, "Q1000", None),
            binding(102, "Q1001"),
            binding(102, "Q1002"),
            binding(103, "Q1003"),
            binding(104, "Q1003"),
            binding(105, "Q1004"),
        ]
        return httpx.Response(200, json={"results": {"bindings": bindings}})

    games = {i: wiki.Game(i, GAME.name, GAME.genre) for i in range(100, 107)}
    games[105] = wiki.Game(105, "River Paths+", GAME.genre)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        api = Wikimedia(tmp_path, client, live=True)
        hold = {}
        assert wiki.identify(api, games, hold) == {100: LINK}
        assert hold == {
            101: "no_english_article",
            102: "ambiguous_app",
            103: "shared_item",
            104: "shared_item",
            105: "title_mismatch",
            106: "no_app_match",
        }


@pytest.mark.parametrize(
    "change,status",
    [
        ({"pageprops": {"wikibase_item": "Q8"}}, "article_mismatch"),
        ({"pageprops": {"wikibase_item": "Q520", "disambiguation": ""}}, "article_mismatch"),
        ({"ns": 1}, "article_mismatch"),
        ({"revisions": []}, "no_eligible_revision"),
    ],
)
def test_wrong_page_never_enters_parse_queue(tmp_path, change, status):
    payload = {"query": {"pages": [page(**change)]}}
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json=payload))
    with httpx.Client(transport=transport) as client:
        hold = {}
        assert wiki.revisions(Wikimedia(tmp_path, client, live=True), {100: LINK}, hold) == {}
        assert hold == {100: status}


def test_live_acquisition_rewinds_then_verifies_and_replays_offline(tmp_path, clock, monkeypatch):
    contexts = tmp_path / "context.jsonl"
    contexts.write_bytes(
        wiki.encode(
            {
                "app": GAME.app,
                "game": GAME.name,
                "qid": LINK.qid,
                "revision": REV.revid,
                "developer_sha256": sha256(b"").hexdigest(),
                "store_sha256": sha256(b"synthetic").hexdigest(),
                "outcome": "reviewed",
                "reason": "Concordant synthetic fixture",
            }
        )
    )
    monkeypatch.setattr(wiki_context, "RECEIPTS", contexts)

    def handler(req):
        assert "FunAtlasWiki/" in req.headers["User-Agent"]
        query = req.url.params
        if req.url.host == "query.wikidata.org":
            return httpx.Response(200, json={"results": {"bindings": [binding()]}})
        assert query["maxlag"] == "5"
        if query["action"] == "parse":
            assert query["oldid"] == str(REV.revid)
            return httpx.Response(200, json=article())
        if "rvstart" in query:
            assert query["rvstart"] == "2026-12-15T00:00:00Z"
            assert query["rvlimit"] == "1" and query["rvdir"] == "older"
            return httpx.Response(
                200,
                json={
                    "query": {"pages": [page()]},
                    "continue": {"rvcontinue": "older", "continue": "unused"},
                },
            )
        current = page(revisions=[{"timestamp": "2026-12-15T01:02:03Z", "revid": 515}])
        return httpx.Response(200, json={"query": {"pages": [current]}})

    private, public = tmp_path / "private", tmp_path / "public"
    games = {100: GAME, 101: wiki.Game(101, "Unknown", "arcade")}
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        live = Wikimedia(private / "http", client, live=True)
        ledger = wiki.acquire(live, games, private, public)
        assert len(clock) == 3 and min(clock) >= 1
        assert ledger["counts"] == {"attributed": 1, "no_app_match": 1}
        assert live.requests == 4
        assert ledger == wiki.verify(games, public)
        assert PROSE not in (public / "references.jsonl").read_text()
        assert PROSE not in (public / "coverage.json").read_text()
        rows = (private / "import.jsonl").read_bytes()
        assert json.loads(rows)["text"] == PROSE
        assert (private / "import.jsonl").stat().st_mode & 0o077 == 0
        cached = Wikimedia(private / "http", client)
        wiki.replay(cached, private / "second", public)
        assert cached.requests == 0 and cached.reused == 1
        assert (private / "second/import.jsonl").read_bytes() == rows
        with pytest.raises(FileNotFoundError):
            cached.get(WIKIPEDIA, {"action": "parse", "oldid": 999})
        (public / "references.jsonl").write_bytes(b"")
        with pytest.raises(ValueError, match="Inconsistent coverage"):
            wiki.verify(games, public)


@pytest.mark.parametrize("patch", [{"revid": 511}, {"pageid": 131}, {"title": "The wrong game"}])
def test_pinned_render_must_match_identity(tmp_path, patch):
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json=article(**patch)))
    with httpx.Client(transport=transport) as client, pytest.raises(ValueError, match="differs"):
        wiki.retrieve(Wikimedia(tmp_path, client, live=True), LINK, REV)


def test_explicit_backoff_and_refusal_to_cache_incomplete_data(tmp_path, clock):
    attempts = iter(
        [
            httpx.Response(429, headers={"Retry-After": "11"}),
            httpx.Response(200, json={"error": {"code": "maxlag"}}),
            httpx.Response(200, json={"continue": {"rvcontinue": "unfinished"}}),
        ]
    )
    transport = httpx.MockTransport(lambda req: next(attempts))
    with httpx.Client(transport=transport) as client:
        api = Wikimedia(tmp_path, client, live=True)
        with pytest.raises(ValueError, match="incomplete Wikimedia"):
            api.get(WIKIPEDIA, {"action": "query"})
        assert clock == [11, 10]
        assert not list(tmp_path.iterdir())
        with pytest.raises(ValueError, match="Unexpected Wikimedia"):
            api.get(QUERY + ".example.org", {})
    now = datetime(2026, 12, 15, tzinfo=UTC)
    assert wiki_api.retry_after("Tue, 15 Dec 2026 00:00:20 GMT", now) == 20


def test_title_alias_is_bound_to_exact_app_item_and_both_titles(tmp_path, clock):
    app, (qid, steam_title, wiki_title) = next(iter(wiki.ALIASES.items()))
    entries = [binding(app, qid, wiki_title.replace(" ", "_"))]
    transport = httpx.MockTransport(
        lambda req: httpx.Response(200, json={"results": {"bindings": entries}})
    )
    with httpx.Client(transport=transport) as client:
        api = Wikimedia(tmp_path, client, live=True)
        assert wiki.identify(api, {app: wiki.Game(app, steam_title, "puzzle")}, {})[app].qid == qid
        held = {}
        changed = wiki.Game(app, steam_title + " Deluxe", "puzzle")
        assert not wiki.identify(api, {app: changed}, held)
        assert held[app] == "title_mismatch"
    assert wiki.stem("River Paths 2") != wiki.stem("River Paths")
    assert wiki.stem("River Paths+") != wiki.stem("River Paths")
    assert wiki.stem("River Paths™") == wiki.stem("River Paths (2020 video game)")


def test_tampered_render_cannot_overwrite_a_known_good_import(tmp_path):
    body = wiki.encode(reference().model_dump(mode="json"))
    private = tmp_path / "cache"
    private.mkdir()
    previous = private / "import.jsonl"
    previous.write_bytes(b"last checked import")
    (tmp_path / "references.jsonl").write_bytes(body)
    replacement = article(text=f"<h2>Gameplay</h2><p>{PROSE.lower()}</p>")
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json=replacement))
    with httpx.Client(transport=transport) as client, pytest.raises(ValueError, match="changed"):
        wiki.replay(Wikimedia(private / "http", client, live=True), private, tmp_path)
    assert previous.read_bytes() == b"last checked import"


def test_repeated_article_is_detected_even_with_recomputed_manifest_hash(tmp_path):
    ref = reference()
    games = {100: GAME, 101: wiki.Game(101, GAME.name, "puzzle")}
    body = wiki.encode(ref.model_dump(mode="json"))
    body += wiki.encode({**ref.model_dump(mode="json"), "app": 101})
    ledger = wiki.report(games, {100: "attributed", 101: "attributed"}, body)
    (tmp_path / "references.jsonl").write_bytes(body)
    (tmp_path / "coverage.json").write_text(json.dumps(ledger))
    with pytest.raises(ValueError, match="Duplicated"):
        wiki.verify(games, tmp_path)
    with pytest.raises(ValueError, match="Unaccounted"):
        wiki.report(games, {100: "attributed"}, body)


def test_ambiguous_or_new_context_is_held():
    body = (
        '<table><tr><th class="infobox-label"><a>Developer</a></th>'
        "<td>Example &amp; Friends<sup>Ref</sup></td></tr></table>"
    )
    dev = wiki_context.developers(body)
    assert dev == "Example & Friends"
    assert wiki_context.developer_match(["EXAMPLE &amp; FRIENDS"], dev)
    assert not wiki_context.developer_match(["Fr"], dev)
    assert not wiki_context.developer_match(["Different studio"], dev)
    row = {
        "game": GAME.name,
        "qid": LINK.qid,
        "revision": REV.revid,
        "developer_sha256": sha256(dev.encode()).hexdigest(),
        "outcome": "reviewed",
    }
    args = (GAME.name, LINK.qid, REV.revid, body)
    assert wiki_context.outcome(row, *args) == "attributed"
    assert wiki_context.outcome(None, *args) == "pending_context"
    assert wiki_context.outcome(row, *args[:-1], "different") == "pending_context"
    assert wiki_context.outcome({**row, "revision": 123}, *args) == "pending_context"
    assert (
        wiki_context.outcome({**row, "outcome": "identity_conflict"}, *args) == "identity_conflict"
    )


def test_public_release_covers_the_full_catalog_without_private_text():
    from scripts.studio.wiki_validation import chosen, registration, verify_seal

    status = wiki.verify(wiki.candidates(wiki.CASUAL), wiki.PUBLIC)
    assert status["total"] == 7300
    assert status["counts"]["attributed"] == 266
    assert status["counts"]["identity_conflict"] == 1
    assert sum(r["eligible"] for r in status["review_volume"].values()) == status["total"]
    contexts = wiki_context.receipts()
    assert len(contexts) == 328
    assert contexts[705020]["outcome"] == "identity_conflict"
    refs = chosen()
    assert refs.keys().isdisjoint(registration()["excluded_pilot_apps"])
    assert len(refs) == 42
    assert all(
        sum(r.genre == genre for r in refs.values()) == 7 for genre in registration()["genres"]
    )
    verify_seal(refs)


def test_audit_checks_every_proposal_and_keeps_zero_coverage_separate():
    import csv
    import io

    from scripts.studio.wiki_assessment import assess, score, summary

    ref = reference()
    refs = {ref.app: ref, 101: ref.model_copy(update={"app": 101})}
    body = {
        "app": ref.app,
        "sample": "wiki",
        "source": {
            "key": "wiki-sample",
            "game": "river-paths",
            "channel": "wiki",
            "language": "english",
            "created": int(CUTOFF.timestamp()),
            "fetched": CUTOFF.isoformat(),
            "sha256": ref.sha256,
            "nbytes": ref.nbytes,
            "wiki": ref.model_dump(mode="json"),
        },
        "note": {
            "key": "wiki-sample-" + ref.sha256[:10],
            "source": "wiki-sample",
            "digest": ref.sha256,
            "span": {"start": 0, "end": ref.nbytes, "sha256": ref.sha256},
            "kind": "rule",
            "topics": ["puzzle"],
            "statement": "Crossing the river always earns ten points.",
            "limit": "A synthetic rule for tests.",
        },
    }
    raw = wiki.encode(body)
    data = {100: PROSE, 101: PROSE}
    cases = assess(refs, data, raw)
    assert cases[0]["binding"] == "pass" and cases[0]["evidence"] == PROSE
    with pytest.raises(ValueError, match="exactly one"):
        score(cases, [], data)
    issue = {
        "key": cases[0]["key"],
        "failed": "support",
        "reason": "One point is supported. The proposed ten is unsupported.",
    }
    tsv = score(cases, [issue], data)
    assert PROSE not in tsv.decode() and body["note"]["statement"] not in tsv.decode()
    rows = list(csv.DictReader(io.StringIO(tsv.decode()), delimiter="\t"))
    result = summary(refs, rows, sha256(raw).hexdigest(), tsv)
    assert result["overall"] == {
        "titles": 2,
        "with_rules": 1,
        "without_rules": [101],
        "titles_with_holds": 1,
        "rules": 1,
        "held": 1,
        "passed": 0,
        "failed_checks": {"support": 1},
    }
    body["note"]["span"]["start"] = 1
    changed = assess(refs, data, wiki.encode(body))
    assert changed[0]["binding"] == "hold"
    with pytest.raises(ValueError, match="byte check"):
        score(changed, [issue], data)


def test_unreviewed_game_or_new_edition_cannot_reuse_a_context_verdict():
    record = dict(
        app=100,
        game=GAME.name,
        qid=LINK.qid,
        revision=REV.revid,
        html='<th class="infobox-label">Developer</th><td>Example Studio</td>',
        has_passage=True,
        store={"app": 100, "name": GAME.name, "release": 1, "dev": ["Other"]},
    )
    pending = wiki_context.proposal(**record, prior=None)
    assert pending["outcome"] == "pending_context"
    reviewed = {**pending, "outcome": "reviewed", "reason": "Synthetic check"}
    assert wiki_context.proposal(**record, prior=reviewed) == reviewed
    newer = {**record, "revision": REV.revid + 1}
    assert wiki_context.proposal(**newer, prior=reviewed)["outcome"] == "pending_context"
    record["store"]["dev"] = ["Example Studio"]
    assert wiki_context.proposal(**record, prior=reviewed)["outcome"] == "pending_context"
    assert wiki_context.proposal(**record, prior=None)["outcome"] == "developer"


def test_frozen_review_separates_proposals_and_titles():
    from scripts.studio.wiki_assessment import verify

    result = verify()
    total = result["overall"]
    assert total["titles"] == 42 and total["with_rules"] == 38
    assert total["without_rules"] == [330180, 1076200, 1202900, 1895460]
    assert total["rules"] == total["passed"] + total["held"] == 87
    assert total["held"] == len(set(result["held"])) == 14
    assert total["titles_with_holds"] == 13
    assert total["failed_checks"] == {"support": 2, "scope": 10, "utility": 2}
    with pytest.raises(ValueError, match="Proposal snapshot changed"):
        verify(b"unrelated rules")


def test_every_reviewed_wiki_proposal_has_the_expected_editorial_outcome():
    import csv

    public = wiki.PUBLIC
    published = json.loads((public / "audit.json").read_bytes())
    assert published["articles"] == 266
    assert published["titles_with_rules"] == 206
    assert published["rules"] == 481
    assert (
        published["review_sha256"] == sha256((public / "validation.tsv").read_bytes()).hexdigest()
    )
    trace = (public / "verification.jsonl").read_bytes()
    assert published["verification_sha256"] == sha256(trace).hexdigest()
    rows = [json.loads(line) for line in trace.splitlines()]
    outcomes = {r["key"]: r for row in rows for r in row["decisions"]}
    assert sum(r["decision"] == "accepted" for r in outcomes.values()) == 481
    assert (
        len(
            {
                row["app"]
                for row in rows
                if any(r["decision"] == "accepted" for r in row["decisions"])
            }
        )
        == 206
    )
    with (public / "validation.tsv").open(encoding="utf-8") as stream:
        checks = list(csv.DictReader(stream, delimiter="\t"))
    assert len(checks) == published["reviewed"] == 87
    assert {r["key"] for r in checks if r["decision"] == "hold"} == {
        key for key, item in outcomes.items() if item["decision"] == "editorial"
    }
    for check in checks:
        item = outcomes[check["key"]]
        assert item["review"] == check["decision"]
        assert item["statement_sha256"] == check["statement_sha256"]
        assert item["span"]["sha256"] == check["span_sha256"]
        assert item["decision"] == ("editorial" if check["decision"] == "hold" else "accepted")
