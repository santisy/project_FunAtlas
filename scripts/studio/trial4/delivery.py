"""Summarize private startup measurements for a specific paired viewer."""

import json
from hashlib import sha256
from statistics import median

from ..isolation import ROOT
from ..workbench import sky_files

PROFILES = (
    {"width": 1366, "height": 768, "downMbps": 10, "latencyMs": 100},
    {"width": 390, "height": 790, "downMbps": 3, "latencyMs": 160},
)
RESULT = ROOT / "docs/v04/trials/delivery.json"


def verify(report: dict, online: str):
    page, files = sky_files(online)
    expected = {p.decode(): len(data) for p, data in files.values()}
    fingerprint = sha256(page).hexdigest()
    if report["engine"] != "chromium" or not report["version"] or report["repetitions"] != 3:
        raise ValueError("Unexpected delivery protocol")
    results = []
    for profile, run in zip(PROFILES, report["runs"], strict=True):
        if run["profile"] != profile or len(run["samples"]) != 3:
            raise ValueError("Unexpected delivery profile")
        row = dict(profile)
        for kind in ("cold", "warm"):
            samples = [s[kind] for s in run["samples"]]
            for sample in samples:
                if (
                    sample["bodySHA256"] != fingerprint
                    or sample["decodedBytes"] != len(page)
                    or not 0 < sample["htmlBytes"] <= sample["rootTransferred"] < len(page)
                    or not 0 < sample["domMs"] <= sample["loadMs"] <= sample["guideMs"]
                    or sample["firstClickMs"] <= 0
                ):
                    raise ValueError("Changed page or inconsistent navigation data")
                assets = sample["assets"]
                if (
                    len(assets) != len(expected)
                    or {a["path"]: a["bytes"] for a in assets} != expected
                    or any(
                        a["transferred"] < 0 or (a["transferred"] == 0) != (kind == "warm")
                        for a in assets
                    )
                ):
                    raise ValueError("Changed artwork or unexpected cache behavior")
            row[kind] = {
                metric: median(s[metric] for s in samples)
                for metric in (
                    "domMs",
                    "loadMs",
                    "guideMs",
                    "firstClickMs",
                    "htmlBytes",
                )
            }
        results.append(row)
    return results


def verify_release():
    from .site import pair

    return verify(json.loads(RESULT.read_bytes()), pair(online=True)[0])


if __name__ == "__main__":
    print(json.dumps(verify_release(), indent=2))
