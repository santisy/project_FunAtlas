"""Public positive controls. An author never receives cues, names, keys or test code."""

from hashlib import sha256

from funatlas.studio import snapshot
from research.evidence_loop.meter import exclusive

from .bench import ROOT
from .prompt_seal import ORDER

NEW = ROOT / "replication"
SEED = "funatlas-control-2026-12-16-v1"


def draw(pack):
    rows = []
    used = set()
    for genre in ORDER:
        for kind, needed in (("paired", 2), ("positive", 1), ("negative", 1)):
            pool = []
            for k, note in pack.notes.items():
                if (
                    pack.genres[pack.apps[k]] != genre
                    or pack.sources[note.source].channel != "review"
                ):
                    continue
                exp = note.experience
                if not exp:
                    continue
                if (kind == "paired" and exp.condition and exp.response) or exp.stance == kind:
                    pool.append(k)
            pool.sort(key=lambda k: sha256((SEED + "/" + k).encode()).digest())
            count = 0
            for k in pool:
                if pack.apps[k] in used:
                    continue
                used.add(pack.apps[k])
                count += 1
                rows.append(
                    dict(
                        id=f"t{len(rows) + 1:02}",
                        key=k,
                        kind=kind,
                        genre=genre,
                        statement=pack.notes[k].statement,
                    )
                )
                if count == needed:
                    break
            if count != needed:
                raise ValueError("Insufficient titles")
    return rows


if __name__ == "__main__":
    pack = snapshot.load().pack
    rows = draw(pack)
    folder = NEW / "control"
    folder.mkdir(exist_ok=True, parents=True)
    for name in ("east", "west"):
        (NEW / name).mkdir(exist_ok=True)
    exclusive(NEW / "targets.json", rows)
    author = [{k: r[k] for k in ("id", "genre", "statement")} for r in rows]
    exclusive(folder / "notes.json", author)
    print("Issued anonymous note count", len(author))
