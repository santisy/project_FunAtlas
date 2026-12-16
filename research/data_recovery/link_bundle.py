"""Project all admitted interaction studies for a named review and news edition."""

import argparse
import os
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import get_args

from pydantic import ValidationError

from funatlas.studio import interactions
from funatlas.studio.snapshot import encode
from funatlas.studio.sources import Digest, Key, Record
from research.label_recovery.panel import check

from . import edition, link_stage, news_edition
from .receipts import canonical, digest
from .snapshot import NEWS, with_announcements


class Admission(Record):
    key: Key
    statement_sha256: Digest
    document: Digest
    passage: Digest
    link: interactions.Link
    request: Digest
    review: Digest


def public(stage, pack):
    if stage.startswith("personal-"):
        from . import personal_stage

        return personal_stage.links(stage, pack)
    from . import link_audit

    return link_audit.public(stage, pack)


def projection(pack, order):
    """A missing study is an error. A completed study may have zero endorsed pairs."""
    audits = {}
    links = {}
    receipts = set()
    for stage in order:
        if stage not in link_stage.STAGES and not stage.startswith("personal-"):
            continue
        check(stage not in audits, "Repeated interaction stage")
        report, entries = public(stage, pack)
        index = b"".join(canonical(entries[k]) + b"\n" for k in sorted(entries))
        check(
            report["stage"] == stage
            and report["index"] == digest(index)
            and report["counts"]["published"] == len(entries),
            "Interaction audit and published index disagree",
        )
        audits[stage] = digest(canonical(report) + b"\n")
        types = Counter(dict.fromkeys(get_args(interactions.Kind), 0))
        for key, row in entries.items():
            try:
                item = Admission.model_validate_json(canonical(row), strict=True)
            except ValidationError:
                raise ValueError("Invalid public interaction fields") from None
            note = pack.notes.get(key)
            check(
                key == item.key
                and key not in links
                and note is not None
                and item.statement_sha256 == digest(note.statement.encode())
                and item.document == note.digest
                and item.passage == note.span.sha256
                and item.request != item.review
                and not receipts.intersection((item.request, item.review)),
                "Repeated or unbound interaction admission",
            )
            receipts.update((item.request, item.review))
            links[key] = interactions.bind(pack, key, item.link)
            types[item.link.type] += 1
        check(dict(types) == report["types"], "Interaction type totals differ")
    check(audits, "The review edition contains no prospective interaction studies")
    return interactions.Bundle(
        format="funatlas-interactions-1",
        revision=pack.revision,
        audits=audits,
        entries=tuple(links[k] for k in sorted(links)),
    )


def prepare(reviews, news, folder=None, *, write=False):
    folder = interactions.BUNDLE if folder is None else folder
    check(folder.absolute() == folder.resolve(), "Unexpected interaction directory")
    record, order = edition.read(reviews)
    state = edition.load(reviews)
    check(record["revision"] == state.pack.revision, "Changed review edition")
    state = with_announcements(state, news, news_edition.load)
    check(not state.high_water, "Historical release moved a cutoff")
    pack = state.pack
    bundle = projection(pack, order)
    raw = encode(bundle)
    pin = digest(raw)
    if folder.resolve() == interactions.BUNDLE.resolve():
        check(pin == interactions.BUNDLE_SHA256, "Stage and pin the interaction bundle first")
    if write:
        target = folder / interactions.FILENAME
        folder.mkdir(parents=True, exist_ok=True)
        files = set(folder.iterdir())
        check(
            not files
            or (
                files == {target}
                and target.is_file()
                and not target.is_symlink()
                and target.stat().st_nlink == 1
            ),
            "Unexpected file in the interaction directory",
        )
        with TemporaryDirectory(dir=folder.parent) as work:
            stage = Path(work)
            path = stage / interactions.FILENAME
            path.write_bytes(raw)
            interactions.load(pack, stage, pin=pin)
            os.replace(path, target)
    hints = interactions.load(pack, folder, pin=pin)
    return dict(
        reviews=reviews,
        news=news,
        revision=pack.revision,
        sha256=pin,
        stages=list(bundle.audits),
        published=len(hints),
        types=dict(Counter(h.type for h in hints.values())),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("reviews")
    cli.add_argument("news", choices=NEWS)
    cli.add_argument("--folder", type=Path, default=interactions.BUNDLE)
    cli.add_argument("--write", action="store_true", help="Replace the verified projection")
    print(prepare(**vars(cli.parse_args())))
