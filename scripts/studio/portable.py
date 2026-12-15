"""Build portable HTML with hashed local code. No local server or external assets."""

import argparse
import base64
import json
import re
from hashlib import sha256
from itertools import permutations
from pathlib import Path

from funatlas.encoder_assets import MODEL_REV
from funatlas.studio.discovery import describe
from funatlas.studio.draws import Draw, odds
from funatlas.studio.indexing import edition_id
from funatlas.studio.offers import Shop, refresh
from funatlas.studio.pack import load
from funatlas.studio.turns import Turn, trace

from .isolation import FIXTURE
from .release import RESULTS

UI = Path(__file__).with_name("site")
EXAMPLE = dict(
    energy=2,
    capacity=3,
    hand=[
        dict(id="scout", cost=1),
        dict(id="charge", cost=1, gain=2, grants=["ready"]),
        dict(id="signal", cost=3, requires=["ready"]),
    ],
    goal=["signal"],
)


def b64(data):
    return base64.b64encode(data).decode("ascii")


def hashes(sections):
    return " ".join("'sha256-" + b64(sha256(x.encode()).digest()) + "'" for x in sections)


def secure(html, css, code):
    if "</style" in css.lower() or any("</script" in s.lower() for s in code):
        raise ValueError("Unexpected HTML terminator")
    csp = (
        f"default-src 'none'; script-src {hashes(code)}; style-src {hashes([css])}; "
        "img-src data:; connect-src 'none'; base-uri 'none'; form-action 'none'; object-src 'none'"
    )
    if html.count("@CSP@") != 1 or html.count("@STYLE@") != 1 or html.count("@SCRIPTS@") != 1:
        raise ValueError("Changed HTML template")
    return (
        html.replace("@CSP@", csp)
        .replace("@STYLE@", f"<style>{css}</style>")
        .replace("@SCRIPTS@", "\n".join(f"<script>{js}</script>" for js in code))
    )


def tidepost():
    original = (FIXTURE / "index.html").read_text()
    html = re.sub(
        r'(<meta http-equiv="Content-Security-Policy" content=")[^"]+(">)',
        r"\g<1>@CSP@\g<2>",
        original,
    )
    html = html.replace('<link rel="stylesheet" href="harbor.css">', "@STYLE@")
    scripts = []
    for file in ("tide.js", "harbor.js"):
        marker = f'<script src="{file}" defer></script>'
        if html.count(marker) != 1:
            raise ValueError("Unexpected starter")
        html = html.replace(marker, "")
        scripts.append((FIXTURE / file).read_text())
    svg = "data:image/svg+xml;base64," + b64((FIXTURE / "coast.svg").read_bytes())
    css = (FIXTURE / "harbor.css").read_text().replace('url("coast.svg")', f'url("{svg}")')
    return secure(html.replace("</body>", "@SCRIPTS@\n</body>"), css, scripts)


def interactive():
    # Only precomputed data from the production calculators is used by the viewer.
    hands = {}
    for deck in (10, 12, 16, 20):
        for count in range(3, 9):
            for energy in range(1, 5):
                spec = Draw(deck=deck, hand=count, a=2, b=2, cost_a=2, energy=energy)
                r = odds(spec)
                hands[f"{deck}-{count}-{energy}"] = r.model_dump(exclude={"spec"})
    shops = {}
    for pool in range(4, 13):
        for locks in range(3):
            for new in (0, 1):
                for cash in range(1, 9):
                    spec = Shop(
                        pool=pool,
                        slots=3,
                        locked=locks,
                        minimum_new=new,
                        cash=cash,
                        fee=2,
                        buy_price=4,
                    )
                    shops[f"{pool}-{locks}-{new}-{cash}"] = refresh(spec).model_dump(
                        exclude={"spec", "possible_novelty", "assumptions"}
                    )
    orders = {}
    for energy in range(4):
        for order in permutations(card["id"] for card in EXAMPLE["hand"]):
            turn = Turn(**(EXAMPLE | {"energy": energy}), observed=list(order))
            orders[str(energy) + "-" + "-".join(order)] = trace(turn).model_dump(
                exclude={"assumptions"}
            )
    return dict(hands=hands, shops=shops, orders=orders)


def payload():
    p = load()
    edition = edition_id(p, MODEL_REV)

    def result(name):
        return json.loads((RESULTS / (name + ".json")).read_bytes())

    audit = result("audit")
    if audit["dataset"] != p.revision:
        raise ValueError("Refresh the research audit first")
    games = [
        dict(
            app=app,
            title=g.title,
            alias=p.games[app].alias if app in p.games else "",
            tags=[p.facets[k] for k in g.tags if k in p.facets],
            leads=p.candidates.get(app, []),
            anchors=p.anchors.get(app, []),
            store=g.link,
        )
        for app, g in p.catalog.items()
    ]
    evidence = describe(p, edition, list(p.apps))
    return dict(
        edition=edition,
        games=games,
        topics={t.id: t.en for t in p.topics.values()},
        studies=[s.model_dump() for s in p.studies.values()],
        evidence={r.key: r.model_dump() for r in evidence.records},
        audit=audit,
        quality=result("quality"),
        routing=result("routing")["summary"],
        search=result("evidence")["summary"],
        lab=interactive(),
    )


def atlas():
    data = (
        json.dumps(payload(), ensure_ascii=False, separators=(",", ":"))
        .replace("<", r"\u003c")
        .replace(">", r"\u003e")
        .replace("&", r"\u0026")
    )
    html = secure(
        (UI / "index.html").read_text().replace("@ART@", (UI / "cards.svg").read_text()),
        (UI / "atlas.css").read_text(),
        [(UI / "atlas.js").read_text()],
    )
    if html.count("@DATA@") != 1:
        raise ValueError("Missing data slot")
    return html.replace("@DATA@", data)


def build(out, game_only=False):
    out.mkdir(exist_ok=True, parents=True)
    (out / "Tidepost.html").write_text(tidepost())
    if not game_only:
        (out / "FunAtlas-v0.2.html").write_text(atlas())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--game-only", action="store_true")
    args = p.parse_args()
    build(args.out, args.game_only)
