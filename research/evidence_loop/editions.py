"""Stage an inactive edition from replayed operator proposals and bound reviewer files."""

import argparse
import os
from hashlib import sha256
from pathlib import Path

from funatlas.studio.fieldwork import expanded_pack
from funatlas.studio.updates import apply, approve, decode, digest, encode, initial, load
from scripts.studio.field.account_admission import read_seal, supplement

from .meter import exclusive, read
from .propose import file_hash
from .terms_dev import ROOT

HERE = Path(__file__).parent
PARENTS = [Path("eval/v04") / k / "update.json" for k in ("backfill", "depth-round")]
FILES = ["panel.jsonl", "mapping.json", "records.json", "a.tsv", "b.tsv"]


def parent():
    state = initial(expanded_pack())
    for path in PARENTS:
        state = apply(state, decode(path.read_bytes()))
    if state.pack.revision != read(HERE / "registration.json")["edition"]:
        raise ValueError("Wrong edition")
    return state


def write_or_verify(path, data, record):
    if record and not path.exists():
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(data)
    if path.read_bytes() != data:
        raise ValueError("Artifact changed")


def stage(folder, dest, *, record=False):
    state = parent()
    records, mapping = read(folder / "records.json"), read(folder / "mapping.json")
    seal_path = dest / "source-seal.json"
    if record and not seal_path.exists():
        dest.mkdir(parents=True, exist_ok=True)
        exclusive(seal_path, {name: file_hash(folder / name) for name in FILES})
    first, second = read_seal(folder, read(seal_path), mapping)
    delta = supplement(state, records, mapping, first, second)
    results = {
        "parent": state.pack.revision,
        "update": digest(delta) if delta else None,
        "proposed": len(mapping),
        "observations": len(delta.observations) if delta else 0,
        "games": len(delta.windows) if delta else 0,
        "decisions": [
            {
                "id": label,
                "a": list(first[label]),
                "b": list(second[label]),
                "key": key,
                "admitted": bool(delta and key in delta.screening),
            }
            for label, key in sorted(mapping.items())
        ],
    }
    if record and not (dest / "admission.json").exists():
        exclusive(dest / "admission.json", results)
    if results != read(dest / "admission.json"):
        raise ValueError("Admission drift")
    if delta:
        write_or_verify(dest / "update.json", encode(delta), record)
    print({k: v for k, v in results.items() if k != "decisions"})
    return delta


def archive(history, dest, expected):
    """Copy into an explicitly named private archive. No serving pointer is touched."""
    base = expanded_pack()
    state = initial(base)
    for path in [*PARENTS, dest / "update.json"]:
        data = path.read_bytes()
        doc = decode(data)
        code = sha256(data).hexdigest()
        if path == dest / "update.json" and (
            code != expected or state.pack.revision != read(HERE / "registration.json")["edition"]
        ):
            raise ValueError("Wrong approval target")
        final = history / (code + ".json")
        if not final.exists():
            final = approve(state, doc, history, expected=code)
        state = load(base, final)
        if state.pack.revision != code or state.high_water:
            raise ValueError("An archive entry changed")
    return state


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", action="store_true")
    parser.add_argument("--approve")
    args = parser.parse_args()
    dest = HERE / "development"
    stage(ROOT, dest, record=args.stage)
    if args.approve:
        archive(Path(".cache/v05/history"), dest, args.approve)
