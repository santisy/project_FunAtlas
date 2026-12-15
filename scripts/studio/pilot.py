"""Build the single-file, browser-only rule comparison from the frozen starter."""

import argparse
from hashlib import sha256
from pathlib import Path

from .isolation import FIXTURE
from .portable import b64, secure

UI = Path(__file__).with_name("pilot")
ENGINE = FIXTURE.parent / "pilot"
NAME = "FunAtlas-Playtest.html"
ASSETS = [
    *(FIXTURE / k for k in ["tide.js", "index.html", "coast.svg", "harbor.css"]),
    ENGINE / "pair.js",
    *(UI / k for k in ["index.html", "trial.css", "pilot.js"]),
]


def build_id():
    lines = [f"{p.name}\0{sha256(p.read_bytes()).hexdigest()}" for p in ASSETS]
    return sha256("\n".join(lines).encode()).hexdigest()


def page():
    base = (FIXTURE / "index.html").read_text()
    sprite = base.split("<body>", 1)[1].split("<main>", 1)[0].strip()
    if not sprite.startswith("<svg ") or not sprite.endswith("</svg>") or "<script" in sprite:
        raise ValueError("Unexpected illustration library")
    html = (UI / "index.html").read_text().replace("@SPRITE@", sprite)
    svg = "data:image/svg+xml;base64," + b64((FIXTURE / "coast.svg").read_bytes())
    css = (FIXTURE / "harbor.css").read_text().replace('url("coast.svg")', f'url("{svg}")')
    return secure(
        html,
        css + "\n" + (UI / "trial.css").read_text(),
        [
            (FIXTURE / "tide.js").read_text(),
            (ENGINE / "pair.js").read_text(),
            (UI / "pilot.js").read_text().replace("@BUILD@", build_id()),
        ],
    )


def write(folder):
    folder.mkdir(exist_ok=True, parents=True)
    (folder / NAME).write_text(page())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    write(parser.parse_args().out)
