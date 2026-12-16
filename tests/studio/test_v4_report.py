"""The portable research note ships with the exact studies and data used for QA."""

import base64
import json
from hashlib import sha256

import pytest

from funatlas.studio.genres import LABELS
from scripts.studio import v4_report as report


def example():
    source = "# A & B\n\n[Game](../game.md#quick-check)\n\n"
    source += "\n".join(f"## Step {i}\n\n<script>bad()</script>\n" for i in range(6))
    files = {"docs/v04/report.md": source.encode(), "docs/game.md": b"## Quick check\n"}
    coverage = {
        g: {"catalog": 1100, "with_players": 105, "players": 400, "changes": 25} for g in LABELS
    }
    return {"revision": "e" * 64, "source_coverage": coverage}, files


def test_portable_report_resolves_links_and_embeds_inert_data():
    stats, files = example()
    markdown, body = report.build(stats, files)
    href = f"{report.REMOTE}/blob/main/docs/game.md#quick-check".encode()
    assert href in markdown and href in body
    assert b"<script" not in body and b"A &amp; B" in body
    assert b"6,600" in body and b"2,400" in body and b"630" in body
    assert body.count(b'<meter min="0" max="1100" value="105"') == 6
    assert b"data:image/svg+xml;base64," in body
    css = body.split(b"<style>")[1].split(b"</style>")[0]
    assert b"style-src 'sha256-" + base64.b64encode(sha256(css).digest()) + b"'" in body
    assert b"default-src 'none'" in body
    assert report.build(stats, files) == (markdown, body)


def test_table_alignment_works_under_the_inline_style_restriction():
    body = report.typeset("| Record | Group | Count |\n| :--- | :---: | ---: |\n| Note | One | 8 |")
    assert " style=" not in body
    for alignment in ("left", "center", "right"):
        assert body.count(f'class="text-align-{alignment}"') == 2


@pytest.mark.parametrize(
    "link",
    [
        "[outside](../../../no.md)",
        "[missing](absent.md)",
        "[anchor](../game.md#unrelated)",
        "[credentials](https://user@host.example/file)",
        "[unresolved][a]\n\n[a]: ./file",
        "[url](http://example.org/)",
        "![image](https://example.org/1.jpg)",
    ],
)
def test_portable_references_must_resolve(link):
    _, files = example()
    with pytest.raises(ValueError):
        report.portable(link, files)


def test_inconsistent_coverage_is_never_printed():
    stats, files = example()
    stats["source_coverage"]["idle"]["players"] = 0
    with pytest.raises(ValueError, match="Inconsistent"):
        report.build(stats, files)
    del stats["source_coverage"]["idle"]
    with pytest.raises(ValueError, match="group"):
        report.build(stats, files)


def test_release_rejects_changes_after_a_browser_run():
    stats, files = example()
    revision = stats["revision"]
    _, body = report.build(stats, files)
    for browser in ["webkit", "chromium"]:
        record = dict(
            engine=browser,
            sha256=sha256(body).hexdigest(),
            pages=[
                dict(width=w, sections=6, dataset=revision, overflow=False, externalRequests=0)
                for w in [1440, 1024, 390, 320]
            ],
        )
        files[f"docs/v04/studio/{browser}-report.json"] = json.dumps(record).encode()
    report.verify_browsers(body, revision, files)
    for html, digest in [(body + b" ", revision), (body, "f" * 64)]:
        with pytest.raises(ValueError, match="dataset"):
            report.verify_browsers(html, digest, files)
    record["pages"][0]["overflow"] = True
    files["docs/v04/studio/chromium-report.json"] = json.dumps(record).encode()
    with pytest.raises(ValueError, match="chromium"):
        report.verify_browsers(body, revision, files)
