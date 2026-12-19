"""Build the standalone evidence viewer with only local text, graphics and observations."""

from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import html
import json
from pathlib import Path

from ..certificates.export import DEMOS
from ..questions.stories import views
from ..replay import DATA, load
from ..timing.reader import views as loss_reports

HERE = Path(__file__).resolve().parent
BRAND = HERE.parents[2] / "brand" / "funatlas.svg"
SCRIPTS = (
    "base.js",
    "findings.js",
    "casebook.js",
    "reviews.js",
    "farm.js",
    "garden.js",
    "choices.js",
    "timing.js",
    "probes.js",
    "series.js",
    "proof.js",
    "rules.js",
    "flight.js",
    "clarify.js",
    "sources.js",
    "provenance.js",
    "score.js",
    "selection.js",
    "route.js",
)


def b64(data):
    return base64.b64encode(data).decode("ascii")


def packet():
    data = {
        label: load(name)
        for label, name in [
            ("report", "results"),
            ("usage", "usage"),
            ("examples", "examples"),
            ("records", "precedents"),
            ("integrity", "integrity"),
            ("census", "census"),
            ("lab", "verified-hybrid"),
            ("selector", "selector"),
            ("paths", "paths"),
            ("browser", "browser"),
            ("cases", "decisions"),
            ("votes", "decision-ballots"),
            ("filtering", "selection-check"),
            ("mcp", "mcp-hybrid"),
            ("linked", "mcp-linked"),
            ("links", "links"),
            ("connections", "connections"),
            ("formatting", "format-counts"),
            ("extraSources", "format-examples"),
            ("triads", "triads"),
            ("contribution", "contribution"),
            ("stress", "path-stress"),
        ]
    }
    data["reviewExamples"] = load("review-examples")
    data["reviewResults"] = load("review-results")["results"]
    data["reviewScope"] = load("review-scope")["groups"]
    data["garden"] = load("mcp-outcomes")
    data["consequences"] = load("outcomes")
    data["outcomeProofs"] = load("outcome-traces")["tables"]["creation-1-733"]["examples"]
    data["losses"] = loss_reports(load)
    costs = load("probe-costs")
    tables = {k: {a: b for a, b in r.items() if a != "rows"} for k, r in costs["tables"].items()}
    tables["all"] = costs["all"]
    data["replays"] = dict(
        runs=load("probe-browser")["runs"],
        checks=load("mcp-probes")["calls"],
        study=dict(tables=tables, budgets=costs["budgets"]),
    )
    history = load("repeat-questions")
    data["series"] = dict(
        examples=load("series-browser")["runs"],
        study={
            k: dict(
                all=dict(
                    counts=s["counts"], incoming=sum(g["incoming"] for g in s["games"].values())
                ),
                **{
                    game: dict(counts=g["counts"], incoming=g["incoming"])
                    for game, g in s["games"].items()
                },
            )
            for k, s in history["series"].items()
        },
        control=history["control"],
        checkpoints=history["checkpoints"],
    )
    data["proofs"] = dict(
        packets={p.stem: json.loads(p.read_bytes()) for p in sorted(DEMOS.glob("*.json"))},
        controls=load("proof-switch")["variants"],
        study={k: v["all"] for k, v in load("proof-audit")["studies"].items()},
    )
    data["matches"] = load("followup")["discovery"]
    data["clarify"] = views(load)
    data["announcements"] = load("triad-changes")["eligible"]
    data["sky"] = {}
    for k in ("5", "6"):
        body = gzip.decompress((DATA / f"sky-{k}.json.gz").read_bytes())
        record = json.loads(body)
        data["sky"][k] = record["nodes"]
    return data


def assemble():
    text = (HERE / "index.html").read_text()
    sheet = "\n".join(
        (HERE / n).read_text()
        for n in (
            "main.css",
            "cases.css",
            "clarify.css",
            "reviews.css",
            "choices.css",
            "timing.css",
            "probes.css",
            "series.css",
            "proof.css",
        )
    ).replace("INTERDATA", b64((HERE / "inter.woff2").read_bytes()))
    js = (
        "(() => {\n'use strict'\n" + "\n".join((HERE / n).read_text() for n in SCRIPTS) + "\n})()\n"
    )
    doc = json.dumps(packet(), separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    tokens = dict(
        LOGODATA=b64(BRAND.read_bytes()),
        STYLESHEET=sheet,
        APPHASH=b64(hashlib.sha256(js.encode()).digest()),
        FONTLICENSE=html.escape((HERE / "Inter-LICENSE.txt").read_text()),
        PAYLOAD=doc.replace("<", "\\u003c"),
        APPLICATION=js,
    )
    for key, value in tokens.items():
        if key not in text:
            raise ValueError("Unbound asset " + key)
        text = text.replace(key, value)
    return text


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("dist/FunAtlas-Decision-Lab.html"))
    dest = cli.parse_args().out
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_symlink() or dest.suffix.lower() != ".html":
        cli.error("Use an HTML output file")
    dest.write_text(assemble(), encoding="utf8")
    print(dest.name, dest.stat().st_size)
