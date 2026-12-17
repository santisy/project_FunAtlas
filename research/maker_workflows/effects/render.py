"""Create a local review file. Embed only public paraphrases, masked results and synthetic tasks."""

import base64
import hashlib
import json
from pathlib import Path

from research.evidence_loop.holdout import REPORT
from research.evidence_loop.meter import read
from research.evidence_loop.score import load

from .panel import HERE, canonical


def design_cases():
    draft = load(REPORT, "design", "a")
    cases = {}
    for row in map(json.loads, (REPORT / "design-panel.jsonl").read_bytes().splitlines()):
        q = row["id"]
        cases[q] = {
            "criterion": row["criterion"],
            "request": row["request"],
            "answers": {k: v[q]["answer"] for k, v in draft.items()},
        }
    return cases


def inline(raw):
    return base64.b64encode(raw).decode("ascii")


def render(root: Path) -> bytes:
    results = read(root / "results.json")
    keys = ("comparison", "selection", "revisit", "losses", "design", "original_design")
    data = dict(
        results={k: results[k] for k in keys},
        cases=read(root / "cases.json"),
        designs=design_cases(),
        supply=read(root / "supply.json"),
        reranked=read(root / "cold-score.json")["counts"],
    )
    safe = canonical(data).decode("utf8").replace("<", r"\u003c")
    code = (HERE / "report.js").read_bytes()
    digest = inline(hashlib.sha256(code).digest())
    document = (HERE / "report.html").read_text(encoding="utf8")
    logo = inline(Path("brand/funatlas.svg").read_bytes())
    return (
        document.replace("__LOGO__", logo)
        .replace("__INTEGRITY__", digest)
        .replace("__SCRIPT__", code.decode("utf8"))
        .replace("__DATA__", safe)
    ).encode("utf8")
