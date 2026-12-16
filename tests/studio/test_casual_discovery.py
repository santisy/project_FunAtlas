"""Synthetic Steam responses, plus invariants of the released casual catalog."""

import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

import httpx
import pytest

from funatlas.studio.catalog import BUNDLE, listings
from funatlas.studio.cohorts import Entry
from scripts.studio import casual_catalog_api as api
from scripts.studio.casual_catalog_release import CAP, assemble, export, read_screen
from scripts.studio.casual_catalog_rules import (
    ANCHORS,
    CASUAL,
    CUTOFF,
    EXCLUDE,
    english,
    family,
    listing,
    match_genre,
    safe_title,
    valid,
)
from scripts.studio.casual_discovery import batches, plan
from scripts.studio.discover import normalize, text_of

BODY = "[p]Match the colors and solve a logic puzzle game with your friends.[/p]"
STAMP = "2026-12-15T01:23:00+00:00"
ROOT = Path(__file__).resolve().parents[2] / "eval/v04/casual"


def game(app=1, title="Tile Lane", tags=(1664, 597), body=BODY, **kwargs):
    return (
        dict(
            id=app,
            appid=app,
            success=1,
            visible=True,
            item_type=0,
            type=0,
            name=title,
            tagids=list(tags),
            release={"steam_release_date": CUTOFF},
            reviews={"summary_filtered": {"review_count": 12}},
            basic_info={"short_description": ""},
            full_description_bbcode=body,
        )
        | kwargs
    )


def page(*games):
    return dict(fetched=STAMP, rows=list(games))


def test_plural_filters_and_conjoined_tags():
    query = api.search_request((1664, 597), 500, 500)["query"]
    assert "filter" not in query
    assert query["filters"] == dict(
        released_only=True,
        type_filters={"include_games": True},
        tagids_must_match=[{"tagids": [1664]}, {"tagids": [597]}],
    )
    assert query["start"] == 500
    with pytest.raises(ValueError):
        api.search_request((1664,), 0, 501)
    with pytest.raises(ValueError):
        api.search_request((), 0, 1)


@pytest.mark.parametrize("apps", [[], [1, 1], [0], [False], list(range(1, 37))])
def test_batch_bounds(apps):
    with pytest.raises(ValueError):
        api.items_request(apps)


def test_capture_minimizes_response_resumes_and_rejects_cache_edits(tmp_path):
    def reply(request):
        assert request.url.host == "api.steampowered.com"
        assert request.url.path == "/" + api.ITEMS
        assert set(request.url.params) == {"input_json"}
        assert "cookie" not in request.headers
        return httpx.Response(200, json={"response": {"store_items": [game(9, account="omitted")]}})

    folder = tmp_path / "pages"
    with httpx.Client(
        transport=httpx.MockTransport(reply), cookies={"accidental": "remove"}
    ) as http:
        client = api.Client(folder, http, 1)
        first = api.verify(client, [2, 9])
        assert first["rows"][0] == {"id": 2}
        assert "account" not in first["rows"][1]
        assert api.verify(client, [2, 9]) == first
        with pytest.raises(api.RequestLimit):
            list(batches(client, [1]))
    path = next(folder.glob("*.json"))
    assert not path.stat().st_mode & 0o077
    offline = api.Client(folder)
    assert api.verify(offline, [2, 9]) == first
    with pytest.raises(FileNotFoundError):
        api.verify(offline, [9, 2])
    altered = json.loads(path.read_bytes())
    altered["rows"][1]["name"] = "Overwritten title"
    path.write_bytes(api.encode(altered))
    with pytest.raises(ValueError, match="changed"):
        api.verify(offline, [2, 9])


def test_api_rejects_nonprivate_cache_and_nonmetadata_requests(tmp_path):
    folder = tmp_path / "public"
    folder.mkdir()
    folder.chmod(0o755)
    with pytest.raises(ValueError, match="private"):
        api.Client(folder)
    with pytest.raises(ValueError, match="Unsupported"):
        api.Client(tmp_path / "safe").read("reviews", {}, dict)


@pytest.mark.parametrize("status", [302, 403, 429])
def test_stop_and_persist_backoff(tmp_path, status):
    reply = httpx.Response(
        status, headers={"Retry-After": "300", "Location": "https://example.org/"}
    )
    with httpx.Client(transport=httpx.MockTransport(lambda _: reply)) as http:
        client = api.Client(tmp_path / "pages", http, 2)
        start = api.time.time()
        with pytest.raises(httpx.HTTPStatusError):
            api.verify(client, [1])
        assert float(client.next_read.read_bytes()) >= start + (
            300 if status == 429 else api.INTERVAL
        )
        assert not list(client.folder.glob("*.json"))
        assert client.left == 1


@pytest.mark.parametrize("method", ["query", "browse"])
def test_mismatched_identity_fails_closed(tmp_path, method):
    data = {
        "metadata": {"total_matching_records": 1},
        "ids": [{"appid": 42}],
        "store_items": [game(43)],
    }
    reply = httpx.Response(200, json={"response": data})
    with httpx.Client(transport=httpx.MockTransport(lambda _: reply)) as http:
        c = api.Client(tmp_path / "pages", http, 1)
        with pytest.raises(ValueError, match=r"identity|AppID"):
            if method == "query":
                api.search(c, (1664,), 0, 10)
            else:
                api.verify(c, [42])


@pytest.mark.parametrize(
    ("changes", "why"),
    [
        ({"type": 1}, "product"),
        ({"success": 0}, "product"),
        ({"appid": 2}, "product"),
        ({"visible": False}, "product"),
        ({"item_type": 1}, "product"),
        ({"title": "A Game Demo"}, "title"),
        ({"title": "A Game Prologue"}, "title"),
        ({"release": {"steam_release_date": CUTOFF + 1}}, "release"),
        ({"release": {"steam_release_date": 1, "is_coming_soon": True}}, "release"),
        ({"tags": [1664, 1091588]}, "excluded_tag"),
        ({"tags": [1664, 9130]}, "excluded_tag"),
        ({"reviews": {"summary_filtered": {"review_count": 0}}}, "no_reviews"),
    ],
)
def test_product_gates(changes, why):
    assert valid(game(**changes), set()) == why
    assert valid(game(), {1}) == "previous_catalog"


@pytest.mark.parametrize(
    "title", ["", "=1", " +1", "-1", "@formula", "＠foo", "x" * 101, "a\nb", "a\tb", "\u202eevil"]
)
def test_display_gate(title):
    assert not safe_title(title)


@pytest.mark.parametrize(
    ("genre", "tags", "text"),
    [
        ("puzzle", (1665, 1666, 597), "Match-3 challenges and spells in a card game."),
        ("management", (12472, 597), "Serve customers and restock your small bakery."),
        ("idle", (615955, 12472, 597), "An idle game where you run a farm to earn upgrades."),
        ("arcade", (1773, 597), "An endless runner where players dodge obstacles."),
        ("tabletop", (1770, 597), "A family board game where you move pieces by rolling dice."),
        (None, (597,), "Puzzle game with matching colored tiles."),
        (None, (1664, 597), "Start your own space enterprise and enjoy a rich story."),
        (None, (1664, 597), "This is a free prologue for an upcoming puzzle game."),
        (None, (12472, 597), "Manage your relationships with an extensive dialogue tree."),
        (None, (615955, 597), "An idle game for quiet afternoons near the shore."),
        (None, (615955, 597), "A clicker game with upgrades and Steam inventory drops."),
        (None, (1770, 597), "A companion app for a board game with dice."),
        (None, (1770, 597), "Turn-based dungeon crawler with a tactical board game twist."),
        (None, (1770, 597, 32322), "This board game is about a growing deck of cards."),
        (None, (1773, 597), "A fast-paced history of strategic trade negotiations."),
    ],
)
def test_genre_needs_context(genre, tags, text):
    assert match_genre(game(tags=tags), text) == genre


def test_english_normalization_and_digest():
    body = BODY + "[img]no_image[/img][p]Café &amp; tea[/p]"
    expected = normalize(body).encode()
    item = game(body=body, tags=(597, 1664))
    row = listing(item)
    assert row.tags == [597, 1664]
    assert row.reviews == 12 and not row.cues
    assert (row.sha256, row.nbytes) == (sha256(expected).hexdigest(), len(expected))
    assert not english("Проверка" * 20)
    assert english(text_of(item))


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("Cloud Cart", "Cloud Cart II"),
        ("Cloud Cart™", "Cloud Cart: Midnight"),
        ("Cloud Cart", "Cloud Cart 2 HD"),
        ("Cloud Cart", "Cloud Cart Anniversary Edition"),
    ],
)
def test_family(a, b):
    assert family(a) == family(b)


def test_queue_is_disjoint_deterministic_and_covers_overlaps():
    items = {i: game(i, tags=(1664, 597, 1773)) for i in (6, 4, 2)}
    assert plan(items, {4}) == plan(dict(reversed(items.items())), {4}) == [2, 6]


def test_assembly_prioritizes_reviewed_games_and_does_not_publish_text(tmp_path):
    items = [
        game(2),
        game(3, "Tile Lane II"),
        game(4, "Other"),
        game(7, "Seen"),
        game(8, "Older 2"),
    ]
    prior = {7: listing(game(7, "Older"))}
    broad, deep, skip = assemble([page(*items)], prior, {3: "puzzle"}, 1)
    assert broad == deep and [r["row"]["app"] for r in deep] == [3]
    assert skip == {"family": 2, "cap": 1, "previous_catalog": 1}
    export(tmp_path, broad, deep, {"597": "Casual"})
    for path in tmp_path.iterdir():
        assert "Match the colors" not in path.read_text()
    with pytest.raises(ValueError, match="Rescreen"):
        assemble([page(game())], {}, {1: "management"})
    with pytest.raises(ValueError, match="series"):
        assemble([page(*items)], prior, {2: "puzzle", 3: "puzzle"})
    with pytest.raises(ValueError, match="Duplicate"):
        assemble([page(game(), game())], {}, {})
    with pytest.raises(ValueError, match="UTC"):
        assemble([dict(page(game()), fetched=STAMP[:19])], {}, {})


def test_release_identity_and_metadata():
    reviewed = read_screen(ROOT / "screened.tsv")
    deep = [
        Entry.model_validate_json(line)
        for line in (ROOT / "catalog.jsonl").read_bytes().splitlines()
    ]
    broad = [
        Entry.model_validate_json(line)
        for line in (ROOT / "candidates.jsonl").read_bytes().splitlines()
    ]
    assert deep == broad[: len(deep)]
    assert list(reviewed.items()) == [(e.row.app, e.genre) for e in deep]
    prior = listings()
    assert not set(prior).intersection(e.row.app for e in broad)
    assert (
        len({e.row.app for e in broad}) == len({family(e.row.title) for e in broad}) == len(broad)
    )
    assert Counter(e.genre for e in deep) == dict.fromkeys(ANCHORS, 80)
    assert max(Counter(e.genre for e in broad).values()) <= CAP
    facets = json.loads((ROOT / "facets.json").read_text())
    base = json.loads((BUNDLE / "facets.json").read_text())
    assert set(map(int, facets)) == CASUAL.union(*ANCHORS.values())
    assert all(base[t] == facets[t] for t in base.keys() & facets.keys())
    for entry in broad:
        row = entry.row
        assert safe_title(row.title) and row.release <= CUTOFF
        assert row.nbytes > 0 and row.reviews > 0 and not row.cues
        assert ANCHORS[entry.genre].intersection(row.tags) and not EXCLUDE.intersection(row.tags)
