"""Issue a smaller balanced control set from games unseen in the previous draw."""

from hashlib import sha256

from funatlas.studio import snapshot
from research.evidence_loop.meter import exclusive

from . import draw_controls
from .bench import ROOT
from .prompt_seal import ORDER

NEW = ROOT / "bridge-authors"
SEED = "funatlas-semantic-bridge-v1/"


def draw(pack):
    used = {pack.apps[r["key"]] for r in draw_controls.draw(pack)}
    order = sorted(pack.notes, key=lambda k: sha256((SEED + k).encode()).digest())
    selected = []
    for i, genre in enumerate(ORDER):
        for kind in ("paired", "negative" if i % 2 else "positive"):
            for key in order:
                note = pack.notes[key]
                app = pack.apps[key]
                if (
                    app in used
                    or pack.genres[app] != genre
                    or pack.sources[note.source].channel != "review"
                ):
                    continue
                exp = note.experience
                if not exp:
                    continue
                if (kind == "paired" and exp.condition and exp.response) or exp.stance == kind:
                    used.add(app)
                    selected.append(
                        dict(
                            id=f"t{len(selected) + 1:02}",
                            key=key,
                            kind=kind,
                            genre=genre,
                            statement=note.statement,
                        )
                    )
                    break
            else:
                raise ValueError("Not enough new games")
    return selected


if __name__ == "__main__":
    targets = draw(snapshot.load().pack)
    (NEW / "control").mkdir(exist_ok=True, parents=True)
    (NEW / "free").mkdir(exist_ok=True)
    exclusive(NEW / "targets.json", targets)
    exclusive(
        NEW / "control" / "notes.json",
        [{k: r[k] for k in ("id", "genre", "statement")} for r in targets],
    )
    print("New titles", len(targets))
