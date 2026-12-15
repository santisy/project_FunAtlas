"""Bind editorial decisions to exact, validated Steam fragments. No raw bodies in the release."""

import argparse
import json
from collections import Counter
from pathlib import Path

from funatlas.studio.depth import current_pack
from funatlas.studio.engine import encode
from funatlas.studio.pack import load
from funatlas.studio.sources import Batch, Game

from .depth_capture import EXTRA
from .depth_extract import fragments, proposal
from .host import verify
from .isolation import ROOT

INPUT = ROOT / "eval/diner/depth"


def build(capture: Path, out: Path, source: Path = INPUT):
    out.mkdir(parents=True, exist_ok=False)
    pack = load()
    games = []
    batches = []
    for key in EXTRA.values():
        for channel in ("listing", "announcement", "english", "schinese"):
            data = json.loads((capture / f"{key}-{channel}.json").read_bytes())
            if channel == "listing":
                games.append(Game.model_validate(data["game"]).model_dump(mode="json"))
            batch = Batch.model_validate(data["batch"])
            verify(
                all(s.resolves(data["bodies"][s.key].encode()) for s in batch.sources),
                "Source changed",
            )
            batches.append(batch.model_dump(mode="json"))
    fragments_by_game = {}
    notes = []
    changes = []
    for row in (source / "decisions.tsv").read_text().splitlines()[1:]:
        name, selection, phase, operator, topic, statement, limit, expected = row.split("\t")
        if name not in fragments_by_game:
            fragments_by_game[name] = fragments(capture, name, pack)
        i = int(selection)
        s, span, quote = fragments_by_game[name][i]
        verify(expected == span.sha256, "Fragment changed. Review this new version.")
        channel = "announcement" if phase != "player" else "english"
        text = json.loads((capture / f"{name}-{channel}.json").read_bytes())["bodies"][
            s.key
        ].encode()
        verify(
            s.resolves(text) and span.check(text) and text[span.start : span.end].decode() == quote,
            "Invalid locator",
        )
        record = proposal(i, s, span, [topic, phase, operator, statement, limit], pack)
        notes.append(record["note"])
        if record["transition"]:
            changes.append(record["transition"])
    (out / "manifest.json").write_text(
        json.dumps(dict(base=pack.revision, games=games), indent=2) + "\n"
    )
    for key, items in (("notes", notes), ("batches", batches), ("transitions", changes)):
        (out / (key + ".jsonl")).write_text("".join(encode(item) + "\n" for item in items))
    edition = current_pack(out)
    print(
        json.dumps(
            dict(
                delta=dict(Counter(n["kind"] for n in notes)),
                total=edition.stats(),
                with_evidence=len(set(edition.apps.values())),
                revision=edition.revision,
            )
        )
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--capture", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    build(args.capture, args.out)
