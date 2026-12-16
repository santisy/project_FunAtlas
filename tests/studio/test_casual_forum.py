"""Invented pages and in-memory HTTP responses. No live access or real comments."""

from collections import Counter
from hashlib import sha256
from types import SimpleNamespace

import httpx
import pytest

from scripts.studio import casual_forum as sample
from scripts.studio import community_http as net
from scripts.studio import community_itch as itch

URL = "https://fixture.itch.io/garden-puzzle"
LIST = "https://itch.io/games/genre-puzzle"
NAMES = {123: "Garden Puzzle"}
GROUPS = {123: "puzzle"}
TEXT = "I found the hidden puzzle in the garden harder after the tiles moved each turn."
OTHER = "I kept the bonus tile until the sixth round because it was my only safe move."
ROBOT = "User-agent: *\nAllow: /"


def listing(*pairs):
    return "".join(
        f'<div class="game_title"><a href="{url}">{title}</a></div>' for url, title in pairs
    ).encode()


def comment(post, text=TEXT, *, date="2026-12-14", user="SyntheticByline"):
    return f"""
        <div class="community_post" id="post-{post}">
          <span class="post_author"><a href="https://itch.io/profile/{user}">{user}</a></span>
          <span class="post_date" title="{date} 01:02:03"><a href="https://itch.io/post/{post}">Posted</a></span>
          <div class="post_body"><p>{text}</p></div>
        </div>"""


def game(*posts, title="Garden Puzzle", apps=(123,), description="", before=None):
    links = "".join(
        f'<a href="https://store.steampowered.com/app/{app}/">Steam</a>' for app in apps
    )
    marker = (
        f'<a class="page_link" href="{URL}/comments?before={before}">Older</a>' if before else ""
    )
    return (
        f'<h1>{title}</h1><div class="formatted_description">{description}{links}</div>'
        + "".join(posts)
        + marker
    ).encode()


def row(post, text=TEXT, **kwargs):
    return (
        dict(
            app=123,
            source="itch",
            id=str(post),
            thread=str(post),
            date="2026-12-14",
            fetched="2026-12-15T17:12:13Z",
            text=text,
            project_version="unverified",
        )
        | kwargs
    )


@pytest.fixture
def clock(monkeypatch):
    now = [100.0]

    def wait(seconds):
        now[0] += seconds

    monkeypatch.setattr(net, "time", SimpleNamespace(time=lambda: now[0], sleep=wait))
    monkeypatch.setattr(sample, "SECTIONS", (("genre-puzzle", 1),))
    return now


def test_section_fingerprint_and_balanced_title_priority():
    assert (
        sha256(net.encode(sample.SECTIONS)).hexdigest()
        == "df98bf3e76de1d3545b6e1e148ccc02d3dd8f9fc3d2df8c588f526922ee2e59d"
    )
    assert len(sample.LISTINGS) == 500 and set(Counter(sample.LISTINGS.values()).values()) == {100}
    groups = dict(enumerate(sample.TAGS, 1))
    groups.update({6: "idle", 7: "puzzle"})
    options = {
        f"https://test.itch.io/title-{i}": a for i, a in enumerate([1, 1, 2, 3, 3, 4, 5, 6, 7])
    }
    selected = sample.balanced(options, groups, 7)
    assert set(selected.values()) == set(groups)
    assert {groups[a] for a in list(selected.values())[:5]} == set(sample.TAGS)
    assert selected == sample.balanced(dict(reversed(list(options.items()))), groups, 7)


def test_only_explicit_version_suffixes_and_unique_titles():
    names = {1: "gardenpuzzle", 2: "garden"}
    body = listing(
        (URL, "Garden Puzzle (free demo)"),
        (URL + "-2", "Garden Puzzle 2"),
        ("https://fixture.itch.io/search", "Garden Puzzle"),
    )
    options = itch.candidates(body, names)["links"]
    result = sample.listing(body, names, options)
    assert result["links"] == {URL: [1]} and result["demos"] == [URL]
    for other in ("gardenpuzzle", "gardenpuzzlefreedemo"):
        titles = names | {3: other}
        assert not sample.listing(body, titles, itch.candidates(body, titles)["links"])["links"]


@pytest.mark.parametrize(
    "fields",
    [
        {"title": "Garden Puzzle 2"},
        {"apps": (777,)},
        {"apps": (123, 777)},
        {"apps": ()},
    ],
)
def test_exact_steam_link_and_heading_are_both_required(fields):
    entry = comment(1) + comment(2, '<a href="https://store.steampowered.com/app/123">Steam</a>')
    parsed = sample.project_page(game(entry, **fields), URL, 123, "gardenpuzzle", False)
    assert not parsed["apps"] and TEXT not in str(parsed)


def test_screen_before_storage_and_explicit_demo_limit():
    raw = game(
        comment(1),
        comment(2, "My friend tried the puzzle. " + TEXT),
        comment(3, TEXT + " Contact me at @fixture."),
        comment(4, date="2026-12-15"),
        comment(5, user="fixture"),
        comment(6, "<blockquote>" + TEXT + "</blockquote>"),
        description="Try the demo before release.",
    )
    parsed = sample.project_page(raw, URL, 123, "gardenpuzzle", False)
    assert parsed["preview"] and [r["id"] for r in parsed["posts"]] == ["1"]
    for name in ["My friend", "@fixture", "SyntheticByline", "before release", "blockquote"]:
        assert name not in str(parsed)
    assert parsed["screen"]["outside_snapshot"] == 1 and len(parsed["blocked"]) == 3
    image_heading = sample.project_page(game(comment(7), title=""), URL, 123, "gardenpuzzle", False)
    assert image_heading["identity"] == "path" and not image_heading["preview"]


def test_existing_locators_text_and_suppressed_edit_are_excluded():
    previous = [
        {"url": "https://itch.io/post/22", "text": "Unrelated.", "thread": "itch-22", "app": 400},
        {
            "url": "https://itch.io/post/33",
            "text": TEXT.upper() + "!!!",
            "thread": "itch-33",
            "app": 400,
        },
    ]
    more = "I cannot select an extra card after my reward because the last tile blocks it."
    rows = [
        row(22, OTHER),
        row(23),
        row(24, more),
        row(25, "Choosing the best crate was fun. " + TEXT),
    ]
    kept, _, excluded = sample.filtered(rows, {sample.protected("24")}, previous)
    assert [x["id"] for x in kept] == ["25"]
    assert excluded == {"existing_locator": 1, "existing_text": 1, "excluded_edit": 1}


def test_offline_quarantine_removes_additional_social_and_self_disclosure_markers():
    rows = [
        row(1),
        row(2, "I found this via a Patreon post. " + TEXT),
        row(3, "My colleague saw it too. " + OTHER),
    ]
    kept, _, excluded = sample.filtered(rows, set(), [])
    assert [r["id"] for r in kept] == ["1"]
    assert excluded == {"additional_privacy": 2}


def test_wrong_product_on_a_later_page_cannot_supply_posts():
    parsed = sample.project_page(
        game(comment(1), apps=(777,)), URL, 123, "gardenpuzzle", False, continuation=True
    )
    assert parsed["reason"] == "other_product" and not parsed["posts"]
    assert TEXT not in str(parsed)


def test_recheck_staged_inputs_against_origin_and_other_captures(tmp_path):
    session = sample.Session(tmp_path, NAMES, GROUPS)
    valid = sample.community.normalize(row(15))[1]
    with pytest.raises(ValueError, match="scope"):
        sample.check_inputs([valid], [], session)
    session.confirmed[URL] = 123
    sample.check_inputs([valid], [], session)
    for field in [
        {"date": "2026-12-15"},
        {"url": URL},
        {"thread": "other-15"},
        {"project_version": "released"},
        {"language": "unknown"},
        {"app": 777},
    ]:
        with pytest.raises(ValueError, match="scope"):
            sample.check_inputs([valid | field], [], session)
    previous = valid | {"app": 456, "url": "https://itch.io/post/54", "text": TEXT.upper()}
    for staged, old in [([valid, valid], []), ([valid], [previous])]:
        with pytest.raises(ValueError, match="Repeated"):
            sample.check_inputs(staged, old, session)
    session.blocked.add(sample.protected("15"))
    with pytest.raises(ValueError, match="scope"):
        sample.check_inputs([valid], [], session)


def test_access_policy_changes_stop_before_discovery(tmp_path, clock):
    visits = []

    def respond(request):
        visits.append(str(request.url))
        return httpx.Response(
            200, text=ROBOT if request.url.path == "/robots.txt" else "Changed policy"
        )

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        session = sample.Session(tmp_path, NAMES, GROUPS, client=client)
        with pytest.raises(PermissionError, match="terms"):
            session.review_access()
    assert visits == ["https://itch.io/robots.txt", sample.TERMS]


@pytest.mark.parametrize("status", [401, 403, 429])
def test_access_stop_is_persistent(tmp_path, clock, status):
    def respond(request):
        return (
            httpx.Response(200, text=ROBOT)
            if request.url.path == "/robots.txt"
            else httpx.Response(status)
        )

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        session = sample.Session(tmp_path, NAMES, GROUPS, client=client)
        with pytest.raises(httpx.HTTPStatusError):
            session.discover(NAMES)
        with pytest.raises(PermissionError, match="stopped"):
            sample.Session(tmp_path, NAMES, GROUPS, client=client)
    assert sample.Session(tmp_path, NAMES, GROUPS).requests.total() == 2


@pytest.mark.parametrize("robot", [None, ROBOT])
def test_unexpected_html_stops_on_robots_or_listing(tmp_path, clock, robot):
    def respond(request):
        if robot and request.url.path == "/robots.txt":
            return httpx.Response(200, text=robot)
        return httpx.Response(200, text="<title>Just a moment please</title>")

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        session = sample.Session(tmp_path, NAMES, GROUPS, client=client)
        with pytest.raises(PermissionError):
            session.discover(NAMES)
    assert session.stop.is_file()
    assert session.requests.total() == (2 if robot else 1)


def test_no_disallowed_endpoint_or_redirect_target_is_fetched(tmp_path, clock):
    visits = []

    def respond(request):
        visits.append(str(request.url))
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /games/")
        pytest.fail("Disallowed route reached")

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        session = sample.Session(tmp_path, NAMES, GROUPS, client=client)
        with pytest.raises(ValueError, match="Outside"):
            session.page("https://itch.io/search?q=hello", lambda _: {})
        with pytest.raises(PermissionError):
            session.discover(NAMES)
    assert visits == ["https://itch.io/robots.txt"]

    def redirect(request):
        visits.append(str(request.url))
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=ROBOT)
        return httpx.Response(302, headers={"Location": "https://other.invalid/search"})

    with httpx.Client(transport=httpx.MockTransport(redirect), follow_redirects=True) as client:
        session = sample.Session(tmp_path / "another", NAMES, GROUPS, client=client)
        session.discover(NAMES)
    assert visits[-1] == LIST and len(visits) == 3


def test_total_attempts_include_robots_and_carry_over(tmp_path, clock, monkeypatch):
    monkeypatch.setattr(sample, "LIMIT", 2)
    with httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, text=ROBOT))
    ) as client:
        for allowance in (1, 100):
            session = sample.Session(tmp_path, NAMES, GROUPS, client=client, limit=allowance)
            with pytest.raises(StopIteration):
                session.discover(NAMES)
        assert session.requests == {"robots": 2}
        assert sample.Session(tmp_path, NAMES, GROUPS, client=client).left == 0


def test_heading_mismatch_counts_separately_from_verified_heading(tmp_path, clock):
    other = URL + "-other"
    pages = {
        LIST: listing((URL, "Garden Puzzle"), (other, "Garden Puzzle")),
        URL: game(comment(21)),
        other: game(comment(22, OTHER), title="Garden Puzzle 2"),
    }

    def respond(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=ROBOT)
        return httpx.Response(200, content=pages[str(request.url)])

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        session = sample.Session(tmp_path, NAMES, GROUPS, client=client)
        session.discover(NAMES)
        assert [p["id"] for p in session.read_projects(NAMES, 1)] == ["21"]
    assert session.confirmed == {URL: 123}
    assert session.checks == {"heading": 1, "rejected_heading": 1}


def test_same_project_pagination_and_offline_replay(tmp_path, clock, monkeypatch):
    visits = []

    def respond(request):
        assert "cookie" not in request.headers and "authorization" not in request.headers
        visits.append((clock[0], str(request.url)))
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=ROBOT + "\nRequest-rate: 2/16\nCrawl-delay: 7")
        pages = {
            LIST: listing((URL, "Garden Puzzle Demo")),
            URL: game(comment(21), comment(32, OTHER + " @private"), before=15),
            URL + "/comments?before=15": game(comment(12, OTHER), apps=(), before=15),
        }
        return httpx.Response(
            200, content=pages[str(request.url)], headers={"Set-Cookie": "viewer=id"}
        )

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        session = sample.Session(tmp_path, NAMES, GROUPS, client=client)
        session.discover(NAMES)
        assert len(session.read_projects(NAMES, 1)) == 1
        assert len(session.read_projects(NAMES, 5)) == 2
    assert session.requests == {"robots": 2, "tags": 1, "projects": 1, "comments": 1}
    assert [t for t, _ in visits] == [100, 108, 116, 124, 132]
    assert "@private" not in "".join(
        path.read_text() for path in (tmp_path / "pages").glob("*.json")
    )
    monkeypatch.setattr(sample, "records", lambda _: [])
    report = sample.stage(tmp_path, NAMES, GROUPS, {123})
    assert report["titles"] == 1 and report["inputs"] == 2
    assert report["groups"]["puzzle"]["builds"] == {"demo_or_prototype": 2}
    assert report["confirmed_titles"] == report["depth_titles"] == 1
    assert report == sample.stage(tmp_path, NAMES, GROUPS, {123})
    assert report["inputs_sha256"] == sha256((tmp_path / "inputs.jsonl").read_bytes()).hexdigest()
    assert TEXT not in str(report) and URL not in str(report)
    path = tmp_path / "pages" / (sha256(URL.encode()).hexdigest() + ".json")
    path.write_text(path.read_text().replace(TEXT, OTHER))
    with pytest.raises(ValueError, match="Changed discussion snapshot"):
        sample.stage(tmp_path, NAMES, GROUPS, {123})
