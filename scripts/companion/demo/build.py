"""Preserve the submitted rule functions and shared artwork. Add the same study controls to both."""

from __future__ import annotations

import json
from base64 import b64encode
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Any

from research.companion.maker import evidence
from research.companion.maker.experiment import HERE as MAKER
from research.companion.maker.experiment import SLOTS
from research.evidence_loop.meter import read
from scripts.companion import playtest
from scripts.companion.report import feedback

HERE = Path(__file__).resolve().parent
GAME = MAKER / "game"
ASSETS = GAME / "assets"
ROOT = HERE.parents[2]


def encoded(content: bytes) -> str:
    return b64encode(content).decode("ascii")


def checksum(s: str) -> str:
    return "'sha256-" + encoded(sha256(s.encode("utf8")).digest()) + "'"


def embed(data: object) -> str:
    return json.dumps(data, allow_nan=False, ensure_ascii=True, separators=(",", ":")).replace(
        "<", "\\u003c"
    )


def project(slot: dict[str, Any], summary: dict[str, Any]) -> dict[str, Any]:
    phases = slot["phases"]
    responses = iter(slot["responses"])
    items = []
    count = 0
    for name in ("draft", "final"):
        row = phases[name]
        events = row["events"][count:]
        count = len(row["events"])
        exchanges = []
        for event in events:
            if event.get("category") == "funatlas":
                res = next(responses)
                exchanges.append(dict(event=event, reply=res["structuredContent"]))
        items.append(
            dict(
                name=name,
                edited=row["message"],
                seconds=row["receipt"]["seconds"],
                exchanges=exchanges,
                events=events,
            )
        )
    if next(responses, None) is not None:
        raise ValueError("Unmatched tool response.")
    report = phases["final"]["browser"]
    doc = dict(observed=report, interpretation=feedback(report), possible_analogies=[])
    return dict(
        summary=summary,
        source=phases["final"]["rules"],
        phases=items,
        report=encoded(playtest.render(doc).encode()),
    )


@dataclass(frozen=True)
class Page:
    html: bytes
    policy: str
    pair: str


def render(*, online: bool = False) -> Page:
    packet = evidence.load()
    result = read(evidence.SUMMARY)
    code = [packet["slots"][name]["phases"]["final"]["rules"] for name in SLOTS]
    frame = (GAME / "index.html").read_text().split("<body>", 1)[1].split("</body>", 1)[0]
    bar = (HERE / "bar.html").read_text()
    frame = frame.replace("<main>", "<main>" + bar).replace(
        "</main>", '<button id="continue" hidden type="button"></button></main>'
    )
    frame += (HERE / "dialogs.html").read_text()
    css = (
        (ASSETS / "style.css")
        .read_text()
        .replace(
            'url("fredoka.woff2")',
            'url("data:font/woff2;base64,'
            + encoded((ASSETS / "fredoka.woff2").read_bytes())
            + '")',
        )
    )
    css += "\n" + (HERE / "demo.css").read_text()
    # All inserted JS comes from versioned source checked by evidence.load().
    functions = ",\n".join("(()=>{\n" + s + "\nreturn garden;\n})()" for s in code)
    artifacts = dict(
        jar=(HERE / "jar.svg").read_text(),
        cli=result["cli"],
        model=result["model"],
        prompts=[(MAKER / f).read_text() for f in ("draft.txt", "revise.txt")],
        picture=encoded((GAME / "reference.png").read_bytes()),
        records=[project(packet["slots"][name], result["slots"][name]) for name in SLOTS],
        license=(ASSETS / "OFL.txt").read_text(),
    )
    logic = "\n".join(
        p.read_text()
        for p in (
            ASSETS / "art.js",
            HERE / "state.js",
            ASSETS / "ui.js",
            HERE / "evidence.js",
            HERE / "panel.js",
        )
    )
    pair = sha256(
        embed([result["digest"], artifacts, code, logic, frame, css]).encode()
    ).hexdigest()
    js = "\n".join(
        (
            '"use strict";',
            "(() => {",
            f"const rules = [{functions}];",
            f"const data={embed(artifacts)};",
            f'const pair="{pair}";',
            f"const hosted={embed(online)};",
            logic,
            "})();",
        )
    )
    if "</script" in js.lower() or "</style" in css.lower():
        raise ValueError("Unexpected inline terminator.")
    connect = "'self'" if online else "'none'"
    csp = (
        f"default-src 'none'; script-src {checksum(js)}; style-src {checksum(css)}; "
        f"font-src data:; img-src data:; connect-src {connect}; base-uri 'none'; form-action 'none'; object-src 'none'"
    )
    icon = encoded((ROOT / "brand" / "favicon.svg").read_bytes())
    html = f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{csp}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#a5def0">
<title>Honey Hop · A FunAtlas playtest</title>
<link rel="icon" href="data:image/svg+xml;base64,{icon}">
<style>{css}</style></head>
<body>{frame}<script>{js}</script></body></html>
"""
    return Page(html.encode("utf8"), csp, pair)
