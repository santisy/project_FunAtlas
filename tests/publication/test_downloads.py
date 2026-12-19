"""Check the published files and the counts used in the project summary."""

import json
import statistics
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

import pytest

from scripts.publication import downloads, figure


def test_archives_and_project_links_match_the_offline_builds():
    readme = Path("README.md").read_text()
    for name, files in downloads.examples().items():
        path = downloads.FOLDER / name
        assert f"docs/demo/{name}?raw=1" in readme
        downloads.check(path, files)


def test_download_requires_exact_contents_and_names(tmp_path):
    bundle = tmp_path / "example.zip"
    bundle.write_bytes(downloads.archive({"one.html": b"safe"}))
    with pytest.raises(ValueError, match="Different contents"):
        downloads.check(bundle, {"one.html": b"edited"})
    with pytest.raises(ValueError, match="Unexpected files"):
        downloads.check(bundle, {})
    with pytest.raises(ValueError, match="top-level"):
        downloads.archive({"../other": b"unsafe"})


def test_both_figures_match_the_source_counts_and_census():
    table = (figure.DOCS / "README.md").read_text()
    for small, name in [(True, "sources-small.svg"), (False, "sources.svg")]:
        svg = figure.figure(small=small)
        assert svg == (figure.DOCS / name).read_text()
        assert name in Path("README.md").read_text()
        labels = " ".join(ElementTree.fromstring(svg).itertext())
        for title, n, kept, _, _ in figure.counts():
            assert f"| {title} | {n:,} | {kept:,} |" in table
            assert all(v in labels for v in (title, f"{n:,}", f"{kept:,}"))


def test_article_numbers_count_admitted_keys_once_per_row():
    from scripts.companion.knowledge import load

    k = load()
    p = k.pack
    catalog = json.loads(Path("docs/v05/poster-data.json").read_bytes())
    reviews = Counter(
        p.apps[i] for i in k.index if p.sources[p.notes[i].source].channel == "review"
    )
    assert sum(reviews.values()) == 16355 and len(reviews) == 4573
    assert statistics.median(reviews.values()) == 2
    assert round(statistics.mean(reviews.values()), 2) == 3.58
    assert sum(n == 1 for n in reviews.values()) == 1836
    assert sum(n >= 10 for n in reviews.values()) == 358
    all_notes = Counter(p.apps[i] for i in k.index)
    assert sum(n == 1 for n in all_notes.values()) == 1752
    page = Path("README.md").read_text()
    for n in (len(k.index), len(all_notes), len(reviews), len(p.catalog), catalog["archive"]):
        assert f"{n:,}" in page
