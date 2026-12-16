"""Replay the prospective supplement with canonical game keys, preserving the original seal."""

import argparse
from pathlib import Path

from scripts.studio.field.account_admission import read_seal
from scripts.studio.field.account_keys import resolve

from .editions import FILES, archive, parent, stage, write_or_verify
from .holdout import REPORT, RUN, validate
from .meter import read
from .propose import same
from .prospective import INPUT, check_packet


def restore(record=False):
    validate()
    check_packet()
    original = read(REPORT / "source-seal.json")
    mapping = read(INPUT / "mapping.json")
    first, second = read_seal(INPUT, original, mapping)
    records, resolved, aliases = resolve(parent().pack, read(INPUT / "records.json"), mapping)
    folder, output = RUN / "canonical", RUN / "staged"
    for name in (FILES[0], *FILES[3:]):
        write_or_verify(folder / name, (INPUT / name).read_bytes(), record)
    same(folder / "records.json", records, record)
    same(folder / "mapping.json", resolved, record)
    delta = stage(folder, output, record=record)
    derived = read(output / "source-seal.json")
    if (first, second) != read_seal(folder, derived, resolved) or not delta:
        raise ValueError("Original source judgments changed")
    same(REPORT / "canonical-keys.json", {"derived": derived, "aliases": aliases}, record)
    for name in ("admission.json", "update.json"):
        write_or_verify(REPORT / name, (output / name).read_bytes(), record)
    return delta


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group()
    action.add_argument("--record", action="store_true")
    action.add_argument("--approve")
    args = cli.parse_args()
    restore(args.record)
    if args.approve:
        archive(Path(".cache/v05/history"), REPORT, args.approve)
