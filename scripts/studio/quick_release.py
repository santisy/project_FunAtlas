"""Check single-round viewer evidence and export the playable file and source."""

import argparse
from pathlib import Path

from .arena_site import SLOTS, read
from .diner_release import browser_proof
from .diner_site import QUICK, QUICK_RECORDS, quick_pair
from .host import verify
from .package import archive, manifest, sources

VERSION = "FunAtlas-v0.3-One-Round"


def check():
    offline, catalog = quick_pair()
    online, active = quick_pair(online=True)
    verify(active == catalog and len(catalog) == 1, "Unmatched study builds")
    for slot in SLOTS:
        folder = QUICK_RECORDS / slot
        proof = read(folder / "continuations.json")
        probe = read(folder / "probe.json")
        verify(
            proof["sha256"] == probe["final"]
            and proof["prefix"] == probe["path"]
            and proof["seed"] == probe["seed"]
            and set(proof["followups"]) == set(probe["after"]["choices"])
            and all(counts["won"] + counts["lost"] == 16 for counts in proof["followups"].values()),
            "Missing third-play continuations",
        )
    for engine in ("chromium", "webkit"):
        result = read(QUICK_RECORDS / "browser" / (engine + ".json"))
        verify(result["engine"] == engine, "Wrong engine")
        browser_proof(
            result,
            online,
            offline,
            next(iter(catalog)),
            trial=QUICK / "trial",
            records=QUICK_RECORDS,
        )
        for view in result["views"]:
            verify(
                view["guides"] == ["A", "B"]
                and view["menuPreviewsMatched"]
                and view["restartIsolated"]
                and view["helpAfterEnd"],
                "Missing tutorial, menu preview, help or restart proof",
            )
            rounds = view["rounds"]
            verify(
                [r["id"] for r in rounds] == ["A", "B"]
                and all(r["actions"] == 5 and r["outcome"] in {"won", "lost"} for r in rounds),
                "Unverified round length",
            )
        verify(
            all(v["reviewChecked"] for v in result["views"] if v["posts"] or v["offline"])
            and all(v["excludedDisputedAdvice"] for v in result["views"] if v["posts"]),
            "Unverified review correction",
        )
        verify(result["views"][2]["replayReset"], "Reset affected the second game")
    return offline


def release(out: Path):
    offline = check()
    out.mkdir(parents=True, exist_ok=False)
    archive(out, "source", sources(), version=VERSION)
    (out / (VERSION + ".html")).write_text(offline)
    (out / (VERSION + "-report.md")).write_bytes((QUICK_RECORDS / "report.md").read_bytes())
    sums = manifest({p.name: p.read_bytes() for p in out.iterdir()})
    (out / (VERSION + "-SHA256SUMS.txt")).write_bytes(sums)
    print(sums.decode(), end="")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    if args.out:
        release(args.out)
    else:
        check()
        print("Verified both offline and loopback builds")
