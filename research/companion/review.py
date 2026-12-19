"""Human-readable local queue for previously published player statements with a search hold."""

from __future__ import annotations

import argparse
from contextlib import closing

from research.decision_evidence.lab.library import Released

from .meter import WORK, digest, save

QUEUE = WORK / "player-holds.json"


def queue(book):
    return [
        dict(key=k, statement=v["text"], document=v["document"])
        for k, v in sorted(book.docs.items())
        if v["role"] == "player" and not v["allowed"]
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepared", action="store_true")
    args = parser.parse_args()
    with closing(Released(prepared=args.prepared)) as book:
        panel = queue(book)
        save(QUEUE, panel)
        print(len(panel), digest(panel))


if __name__ == "__main__":
    main()


def decisions(book):
    """Reconstruct the individual text bindings after a manual reading of this fixed panel."""
    from funatlas.studio.revisions import code

    panel = queue(book)
    if digest(panel) != "2fdd84661feb497a380e5e757fb1ed552836596705824ecfdfec686e6aba8eaa":
        raise ValueError("Re-read the new panel before making any decisions.")
    holds = {
        19: "long digit pattern",
        91: "adult theme",
        102: "file manipulation",
        108: "external scripts",
        121: "adult theme",
        126: "long digit pattern",
        171: "personal symptom",
        197: "unclear device context",
        248: "unclear banking context",
        305: "numeric address pattern",
    }
    out = ["key\tstatement_binding\tlocal_inspection"]
    for i, row in enumerate(panel, 1):
        k = row["key"]
        n = book.pack.notes[k]
        stamp = code([k, n.digest, n.span.sha256, n.statement, n.limit])
        out.append("\t".join((k, stamp, "hold" if i in holds else "show")))
    return ("\n".join(out) + "\n").encode("ascii")
