import os
import subprocess
from pathlib import Path

import pytest

from research.companion import costs
from research.companion.explorer.__main__ import data, render


def test_usage_report_includes_unresolved_reservations():
    report = costs.charges()
    assert report == costs.read(costs.HERE / "costs.json")
    assert report["including_reservations_cny"] < 12
    assert len(report["open_reservations"]) == 2
    assert report["unresolved_slots"] == 5


def test_study_view_escapes_untrusted_text():
    page = render({"notes": "</script><b>raw</b>"})
    assert page.count("</script>") == 1
    assert "default-src 'none'" in page
    assert "<b>raw</b>" not in page


@pytest.mark.skipif(
    os.getenv("FUNATLAS_BROWSER_TESTS") != "1", reason="Requires Node and Chromium."
)
def test_all_cases_and_sources_open_offline(tmp_path):
    payload = data()
    assert len(payload["sources"]) == 1510
    wiki = [n for n in payload["sources"].values() if "en.wikipedia.org/" in n["url"]]
    assert len(wiki) == 47 and all(n["wiki"]["credit"] for n in wiki)
    page = tmp_path / "results.html"
    page.write_text(render(payload))
    subprocess.run(
        ["node", str(Path(__file__).with_name("explorer.cjs")), str(page)], check=True, timeout=120
    )
