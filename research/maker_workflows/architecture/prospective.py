"""Run the prospective comparison with question-only plans. Verify cold replay before writing."""

import argparse
from collections import Counter

from funatlas.studio.investigation_prompts import Focus

from .accounting import audit
from .commit import verify
from .common import check, digest, fingerprint, read, save
from .requests import FAMILIES, HOME
from .trial import ED, run


def verify_inputs():
    verify()
    files = read(HOME / "requests.json")
    check(
        all(fingerprint(HOME / path) == mark for path, mark in files.items()),
        "Question delivery changed",
    )
    return digest(files)


def main(family, live):
    signature = verify_inputs()
    root = HOME / family
    raw = read(root / "focus.json")
    prepared = {
        q: Focus(t["mode"], tuple(t["parts"]), tuple(t["search"]), t["valid"])
        for q, t in raw.items()
    }
    check(set(prepared) == set(read(root / "inputs.json")), "Incomplete or extraneous plan")
    run(root, ED, root / "result", live=live, prepared=prepared, batch=24)
    if live:
        return
    verify_inputs()
    p = root / "result/sources.json"
    # Any prior failed call is kept in the denominator.
    counts = Counter()
    for q, item in read(p).items():
        check(item["plan"] == raw[q] and item["receipt"] is None, "Inconsistent plan")
        if "failed" in item:
            counts["failure"] += 1
            continue
        check(len(item["first"]) <= 12 and set(item["arms"]) == set("ABCD"), "Opening budget")
        counts["queries"] += 1
        for r in item["arms"].values():
            n = r["additional"]["keys"]
            k = r["keys"]
            check(
                len(n) <= 12
                and set(n).isdisjoint(item["first"])
                and len(k) == len(set(k)) <= 8
                and set(k) <= set(n + item["first"]),
                "Budget or provenance",
            )
            counts["slates"] += 1
    save(
        root / "verification.json",
        dict(result=fingerprint(p), requests=signature, verified=True, counts=dict(counts)),
    )
    print("Cold replay", dict(counts))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("family", choices=[*FAMILIES, "all"])
    ap.add_argument("--live", action="store_true")
    cfg = ap.parse_args()
    for name in FAMILIES if cfg.family == "all" else [cfg.family]:
        main(name, cfg.live)
    print("Study receipts", len(audit()))
