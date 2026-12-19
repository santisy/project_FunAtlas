"""Prepare the optional hybrid index beside the immutable release. No LLM or database."""

from __future__ import annotations

import argparse
from contextlib import closing

from funatlas.config import Settings
from funatlas.embedding import Encoder
from funatlas.encoder_assets import MODEL_FILES, acquire
from funatlas.studio import case_index, statement_index

from ..common import check, fingerprint
from ..transfer.full import INDEX, PLAYERS, WIKI, load_view
from .library import Released


def prepare(*, fetch=False, verify=False):
    cache = Settings().cache
    if fetch:
        acquire(MODEL_FILES, cache)
    with closing(Released()) as book:
        paths = (INDEX, PLAYERS, WIKI)
        check(not any(p.is_symlink() for p in paths), "Refuse linked index files")
        if verify:
            check(all(p.is_file() for p in paths), "Missing local matrix")
        encoder = Encoder(cache)
        for matrix, builder in ((INDEX, case_index.build), (PLAYERS, statement_index.build)):
            if not matrix.exists():
                print("Building", matrix.name, flush=True)
                builder(matrix, book.pack, encoder)
        with closing(load_view(book.pack, encoder, book.docs)) as view:
            check(tuple(view.keys) == book.keys, "Unexpected retrieval order")
        return {p.name: fingerprint(p) for p in paths}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    flags = cli.add_mutually_exclusive_group()
    flags.add_argument(
        "--fetch",
        action="store_true",
        help="Download only missing, pinned E5 assets and verify their digests",
    )
    flags.add_argument(
        "--check", action="store_true", help="Check all local matrices without building"
    )
    args = cli.parse_args()
    print(prepare(fetch=args.fetch, verify=args.check))
