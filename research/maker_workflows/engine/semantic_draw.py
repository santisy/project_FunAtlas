"""Predeclared sampling frame, excluding earlier target titles."""

from hashlib import sha256

from funatlas.studio import snapshot
from research.evidence_loop.meter import exclusive

from . import bridge_draw, draw_controls
from .bench import HERE, ROOT
from .prompt_seal import ORDER, digest

OUT = ROOT / "semantic"
SALT = "funatlas-client-source-check-001/"


def draw(pack):
    used = {pack.apps[t["key"]] for t in draw_controls.draw(pack) + bridge_draw.draw(pack)}
    keys = sorted(pack.notes, key=lambda k: sha256((SALT + k).encode()).digest())
    rows = []
    for genre in ORDER:
        for link in (True, False):
            for key in keys:
                n = pack.notes[key]
                app = pack.apps[key]
                if (
                    app in used
                    or pack.genres[app] != genre
                    or pack.sources[n.source].channel != "review"
                ):
                    continue
                if (
                    not n.experience
                    or bool(n.experience.condition and n.experience.response) != link
                ):
                    continue
                rows.append(
                    dict(id=f"t{len(rows) + 1:02}", key=key, genre=genre, statement=n.statement)
                )
                used.add(app)
                break
            else:
                raise ValueError("Not enough samples")
    return rows


def setup():
    OUT.mkdir(exist_ok=True, parents=True)
    for sub in ("oak", "pine", "control"):
        (OUT / sub).mkdir(exist_ok=True)
    exclusive(
        OUT / "protocol.json",
        {
            p.name: digest(p.read_bytes())
            for p in (HERE / "semantic-plan.md", HERE / "semantic_draw.py")
        },
    )
    records = draw(snapshot.load().pack)
    exclusive(OUT / "targets.json", records)
    exclusive(
        OUT / "control" / "notes.json",
        [{k: v for k, v in item.items() if k != "key"} for item in records],
    )
    print("Prepared", len(records), "masked prompts")


if __name__ == "__main__":
    setup()
