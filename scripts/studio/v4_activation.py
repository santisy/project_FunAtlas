"""Replay one reviewed Steam refresh. Optionally test its index inside a rollback."""

import argparse
import json
import shutil
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from funatlas.config import Settings
from funatlas.db import database
from funatlas.embedding import Encoder
from funatlas.encoder_assets import MODEL_REV
from funatlas.flash import MODEL, Completion
from funatlas.studio.billing import FINGERPRINT
from funatlas.studio.discovery import describe
from funatlas.studio.fieldwork import expanded_pack
from funatlas.studio.indexing import edition_id, material, publish
from funatlas.studio.retrieval import rank
from funatlas.studio.service import Library, pin
from funatlas.studio.updates import approve, decode, digest, encode, initial, load
from funatlas.studio.usage import peak

from . import refresh
from .field.audit import PUBLIC, require
from .field.replay import read

ROOT = PUBLIC.parent / "refresh"
# This fixture tests propagation of two known additions. It is outside the retrieval benchmark.
REVIEWED = "bd85f86e71138eeba6e5d1b4e618f2d029a52bc6145310852ef39b08670a2b78"
EXCLUDED = "g346900-r247ee01c46e9ae-0c83557a66"
PROBES = {
    "g1794680-r9dedcf7233baa8-f0c8cae17a": "equipment effects hide the map",
    "g346900-r215a7f813acffe-45ea8b730a": "business progress frozen after prestige",
}


def receipt(row):
    """Expose only reproducible cost inputs. Ignore raw messages and editorial output."""
    call = Completion.model_validate({**row, "content": ""})
    return call.model_dump(mode="json", exclude={"content", "ms"})


def totals(calls):
    """Audit cost inputs without trusting reported token totals."""
    receipts = {}
    for row in calls:
        call = Completion.model_validate({**row, "content": "", "ms": 0})
        require(
            row == call.model_dump(mode="json", exclude={"content", "ms"})
            and call.model == MODEL
            and call.fingerprint == FINGERPRINT
            and call.finish == "stop"
            and call.requested_at.tzinfo
            and call.input_sha256 not in receipts,
            "Unexpected refresh receipt",
        )
        receipts[call.input_sha256] = call
    cost = sum(c.usage.cost_cny(peak=peak(c.requested_at, set())) for c in receipts.values())
    return dict(
        model=MODEL,
        fingerprint=FINGERPRINT,
        calls=len(receipts),
        requests_sha256=sha256("".join(sorted(receipts)).encode()).hexdigest(),
        prompt=sum(c.usage.prompt_tokens for c in receipts.values()),
        cached=sum(c.usage.prompt_cache_hit_tokens for c in receipts.values()),
        generated=sum(c.usage.completion_tokens for c in receipts.values()),
        estimated_cny=round(cost, 8),
    )


def prepare(base, private):
    """Read saved pages and receipts without enabling the network or modifying the originals."""
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        for name in ("steam", "receipts"):
            shutil.copytree(private / name, folder / name)
        shutil.copyfile(private / "scope.json", folder / "scope.json")
        state = initial(base)
        proposed = refresh.draft(state, folder)
        require(proposed, "Missing refresh proposal")
        rows = [r.model_dump(mode="json") for r in proposed.observations]
        seal = sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()
        require(seal == REVIEWED, "Refresh rows changed since source inspection")
        selected = refresh.select(proposed, [EXCLUDED])
        scope = read(folder / "scope.json")
        meter = read(folder / "accounting.json")
        require(meter["through"] == scope["until"], "Cutoff changed")
        calls = [receipt(r) for r in meter["calls"]]
        return selected, dict(
            apps=scope["apps"],
            through=scope["until"],
            sampling=meter["counts"],
            admission=meter["policy"],
            precision=meter["precision"],
            usage=totals(calls),
            receipts=calls,
            reviewed_sha256=seal,
            withheld=EXCLUDED,
            reason="Combines legacy saves with a separate monitor setting.",
        )


def check(base, delta):
    """Load approved bytes in an isolated archive and check the original after deselection."""
    keys = [r.note.key for r in delta.observations]
    require(set(keys) == PROBES.keys(), "Unexpected selection")
    with TemporaryDirectory() as temp:
        state = initial(base)
        path = approve(state, delta, Path(temp), expected=digest(delta))
        child = load(base, path)
        require(
            load(base, None).pack.notes == base.notes
            and child.pack.notes.keys() - base.notes.keys() == set(keys)
            and EXCLUDED not in child.pack.notes
            and all(child.cutoff(w.app, w.channel) == w.through for w in delta.windows)
            and all(
                child.cutoff(w.app, "announcement") == state.original_cutoff for w in delta.windows
            ),
            "Unexpected stream change",
        )
    edition = edition_id(child.pack, MODEL_REV)
    refs = describe(child.pack, edition, keys).records
    require(
        [e.digest for e in refs] == [r.source.sha256 for r in delta.observations]
        and all(e.span == r.note.span for e, r in zip(refs, delta.observations, strict=True)),
        "Changed source reference",
    )
    return child.pack, dict(
        base=base.revision,
        child=child.pack.revision,
        notes_before=len(base.notes),
        notes_after=len(child.pack.notes),
        old_index=edition_id(base, MODEL_REV),
        new_index=edition,
        keys=keys,
    )


def exercise(base, child, probes=None):
    """Test publication, search, and rollback on one connection. No committed index switch."""
    cfg = Settings()
    encoder = Encoder(cfg.cache)
    ranks = {}
    with database(cfg, max_size=1) as pool, pool.connection() as conn:
        parent = pin(conn, base)
        require(parent[1] == MODEL_REV, "Install the base vector edition first")
        with conn.transaction(force_rollback=True):
            result = publish(conn, child, encoder)
            require(not result["existing"], "Use a schema without the example addition")
            edition, version = pin(conn, child)
            require(version == MODEL_REV, "Expected a vector index")
            lib = Library(child, edition, encoder, pool)
            for key, query in (PROBES if probes is None else probes).items():
                hit = rank(conn, lib, query, study=False, apps=[child.apps[key]])
                require(key in hit.lexical and key in hit.vector, "Missing added passage")
                ranks[key] = dict(
                    query=query,
                    lexical=1 + hit.lexical.index(key),
                    vector=1 + hit.vector.index(key),
                )
        require(pin(conn, base) == parent, "Parent pointer changed")
        require(
            not conn.execute(
                "SELECT 1 FROM atlas_edition WHERE dataset=%s", (child.revision,)
            ).fetchone(),
            "Child was retained",
        )
    return dict(new_vectors=result["new_vectors"], ranks=ranks, parent_restored=True)


def verify(base, delta, data):
    child, ids = check(base, delta)
    require(data["edition"] == ids, "Wrong activation data")
    scan, db = data["sample"], data["database"]
    require(
        scan["reviewed_sha256"] == REVIEWED
        and scan["withheld"] == EXCLUDED
        and scan["usage"] == totals(scan["receipts"])
        and len(scan["receipts"]) == 44
        and set(scan["apps"]) <= base.catalog.keys()
        and len(scan["apps"]) == len(set(scan["apps"])) == 12
        and all(
            w.through.timestamp() == scan["through"] and w.app in scan["apps"]
            for w in delta.windows
        )
        and scan["sampling"]["published"] == len(PROBES) + 1,
        "Unexpected sampling scope",
    )
    hashes = {row.body_hash for row in material(child)} - {row.body_hash for row in material(base)}
    require(
        db["new_vectors"] == len(hashes)
        and db["parent_restored"] is True
        and db["ranks"].keys() == PROBES.keys()
        and all(
            r["query"] == PROBES[k] and min(r["vector"], r["lexical"]) >= 1
            for k, r in db["ranks"].items()
        ),
        "Unexpected index report",
    )
    return child


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument(
        "--prepare", type=Path, help="Rebuild the reviewed fixture from private pages"
    )
    parser.add_argument(
        "--database", action="store_true", help="Exercise PostgreSQL under rollback"
    )
    args = parser.parse_args()
    base = expanded_pack()
    if args.prepare:
        if not args.database or args.root.exists():
            parser.error("Preparation needs --database and a new output directory")
        delta, sample = prepare(base, args.prepare)
        child, ids = check(base, delta)
        data = dict(sample=sample, edition=ids, database=exercise(base, child))
        verify(base, delta, data)
        args.root.mkdir(parents=True)
        (args.root / "update.json").write_bytes(encode(delta))
        (args.root / "study.json").write_text(json.dumps(data, indent=2) + "\n")
    else:
        delta = decode((args.root / "update.json").read_bytes())
        data = read(args.root / "study.json")
        child = verify(base, delta, data)
        if args.database:
            require(exercise(base, child) == data["database"], "Activation replay changed")
    print(json.dumps(data["database"], indent=2))


if __name__ == "__main__":
    main()
