"""Build a new edition offline. Switch the head only after all foreign keys and counts agree."""

import json
from collections.abc import Iterator
from dataclasses import dataclass
from hashlib import sha256
from typing import Any

from psycopg.types.json import Jsonb

from ..db import Conn
from ..embedding import Encoder
from ..encoder_assets import MODEL_REV
from .depth import CURRENT
from .fieldwork import EXPANDED
from .mechanics import FACETS, vocabulary
from .pack import Pack
from .records import Transition
from .sources import Record

INDEX_FORMAT = "english-fts-e5-single-1"


@dataclass(frozen=True)
class Unit:
    key: str
    kind: str
    app: int | None
    ref: str | None
    topics: list[str]
    text: str
    item: Record
    transition: Transition | None = None

    @property
    def body_hash(self) -> str:
        return sha256(self.text.encode()).hexdigest()


def edition_id(pack: Pack, encoder: str) -> str:
    layout = INDEX_FORMAT
    if pack.plan.pack in {CURRENT, EXPANDED}:
        layout += "/mechanics-1/" + sha256(json.dumps(FACETS, sort_keys=True).encode()).hexdigest()
    if pack.plan.pack == EXPANDED:
        layout += "/player-condition-response-1"
    return sha256(f"{layout}/{pack.revision}/{encoder}".encode()).hexdigest()


def material(pack: Pack) -> Iterator[Unit]:
    for n in pack.notes.values():
        change = pack.changes.get(n.key)
        extra = " ".join((change.when, change.operator, change.prior or "")) if change else ""
        if pack.plan.pack in {CURRENT, EXPANDED}:
            extra = vocabulary(n.statement, change)
        if n.experience:
            x = n.experience
            extra = " ".join(part for part in [x.mechanic, x.condition, x.response, extra] if part)
        yield Unit(
            n.key,
            n.kind,
            pack.apps[n.key],
            n.source,
            n.topics,
            f"{pack.listing(n.key).title} {n.statement} {extra}".strip(),
            n,
            change,
        )
    for p in pack.proposals.values():
        yield Unit(
            p.id,
            "lead",
            p.app,
            f"store-{p.app}",
            [p.topic],
            f"{pack.listing(p.id).title} {p.statement}",
            p,
        )
    for q in pack.studies.values():
        yield Unit(
            q.id,
            "study",
            None,
            None,
            q.topics,
            " ".join([q.title, q.conjecture, q.rival, *q.terms]),
            q,
        )


def game_rows(pack: Pack, edition: str) -> Iterator[tuple[Any, ...]]:
    for g in pack.catalog.values():
        info = pack.games.get(g.app)
        yield (
            edition,
            g.app,
            g.title,
            info.alias if info else None,
            g.tags,
            list(g.cues),
            g.reviews,
            len(pack.candidates.get(g.app, [])),
            len(pack.anchors.get(g.app, [])),
        )


def source_rows(pack: Pack, edition: str) -> Iterator[tuple[Any, ...]]:
    ids = {g.key: g.app_id for g in pack.games.values()}
    for s in pack.sources.values():
        yield (
            edition,
            ids[s.game],
            s.key,
            s.channel,
            s.sha256,
            Jsonb(s.model_dump(mode="json", exclude_none=True)),
        )
    for g in pack.catalog.values():
        yield (
            edition,
            g.app,
            f"store-{g.app}",
            "catalog",
            g.sha256,
            Jsonb(g.model_dump(mode="json", exclude_none=True)),
        )


def edge_rows(pack: Pack, edition: str) -> Iterator[tuple[str, ...]]:
    for study in pack.studies.values():
        for perspective, refs in [("support", study.support), ("counter", study.counter)]:
            for ref in refs:
                yield (edition, study.id, ref, perspective)


def _insert(
    conn: Conn,
    pack: Pack,
    edition: str,
    version: str,
    docs: list[Unit],
    vectors: dict[str, str | None],
) -> None:
    conn.execute(
        "INSERT INTO atlas_edition(edition,dataset,pack,encoder,stats) VALUES (%s,%s,%s,%s,%s)",
        (edition, pack.revision, pack.plan.pack, version, Jsonb(pack.stats())),
    )
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO atlas_game VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)", game_rows(pack, edition)
        )
        cursor.executemany(
            "INSERT INTO atlas_source VALUES (%s,%s,%s,%s,%s,%s)", source_rows(pack, edition)
        )
        cursor.executemany(
            """INSERT INTO atlas_unit (edition,key,kind,app,ref,topics,phase,op,payload,body_hash,terms,embedding)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,to_tsvector('english',%s),%s::vector)""",
            (
                (
                    edition,
                    d.key,
                    d.kind,
                    d.app,
                    d.ref,
                    d.topics,
                    d.transition.phase if d.transition else None,
                    d.transition.operator if d.transition else None,
                    Jsonb(
                        {
                            "item": d.item.model_dump(mode="json"),
                            "transition": d.transition.model_dump() if d.transition else None,
                        }
                    ),
                    d.body_hash,
                    d.text,
                    vectors[d.body_hash],
                )
                for d in docs
            ),
        )
        cursor.executemany("INSERT INTO atlas_edge VALUES (%s,%s,%s,%s)", edge_rows(pack, edition))


def verify_index(conn: Conn, pack: Pack, edition: str, version: str) -> None:
    row = conn.execute(
        """SELECT dataset,encoder,stats,
        (SELECT count(*) FROM atlas_game WHERE edition=e.edition) AS games,
        (SELECT count(*) FROM atlas_source WHERE edition=e.edition) AS sources,
        (SELECT count(*) FROM atlas_unit WHERE edition=e.edition) AS units,
        (SELECT count(embedding) FROM atlas_unit WHERE edition=e.edition) AS vectors,
        (SELECT count(*) FROM atlas_edge WHERE edition=e.edition) AS edges
        FROM atlas_edition e WHERE edition=%s""",
        (edition,),
    ).fetchone()
    units = len(pack.apps) + len(pack.studies)
    if (
        not row
        or edition != edition_id(pack, version)
        or row["dataset"] != pack.revision
        or row["stats"] != pack.stats()
        or row["encoder"] != version
        or row["games"] != len(pack.catalog)
        or row["sources"] != len(pack.catalog) + len(pack.sources)
        or row["units"] != units
        or row["vectors"] != (units if version != "lexical" else 0)
        or row["edges"] != sum(1 for _ in edge_rows(pack, edition))
    ):
        raise ValueError("Incomplete or incompatible studio index")

    # The right counts alone cannot detect a changed locator, swapped tag, or wrong edge role.
    games = conn.execute(
        """SELECT app,title,alias,tags,cues,reviews,leads,anchors
        FROM atlas_game WHERE edition=%s""",
        (edition,),
    )
    expected = {r[1]: r[2:] for r in game_rows(pack, edition)}
    if any(
        expected.get(r["app"])
        != tuple(r[k] for k in ("title", "alias", "tags", "cues", "reviews", "leads", "anchors"))
        for r in games
    ):
        raise ValueError("Catalog projection changed")
    sources = conn.execute(
        "SELECT ref,app,channel,digest FROM atlas_source WHERE edition=%s", (edition,)
    )
    links = {r["ref"]: (r["app"], r["channel"], r["digest"]) for r in sources}
    ids = {g.key: g.app_id for g in pack.games.values()}
    if any(
        links.get(s.key) != (ids[s.game], s.channel, s.sha256) for s in pack.sources.values()
    ) or any(
        links.get(f"store-{g.app}") != (g.app, "catalog", g.sha256) for g in pack.catalog.values()
    ):
        raise ValueError("Source projection changed")
    edges = conn.execute(
        "SELECT study,note,perspective FROM atlas_edge WHERE edition=%s", (edition,)
    )
    if {(r["study"], r["note"], r["perspective"]) for r in edges} != {
        edge[1:] for edge in edge_rows(pack, edition)
    }:
        raise ValueError("Evidence links changed")
    docs = {d.key: d for d in material(pack)}
    entries = conn.execute(
        """SELECT key,kind,app,ref,topics,phase,op,body_hash,
        embedding IS NULL OR abs(1+(embedding <#> embedding))<0.001 AS normalized
        FROM atlas_unit WHERE edition=%s""",
        (edition,),
    )
    for r in entries:
        d = docs.get(r["key"])
        if not d or (
            r["kind"],
            r["app"],
            r["ref"],
            r["topics"],
            r["phase"],
            r["op"],
            r["body_hash"],
            r["normalized"],
        ) != (
            d.kind,
            d.app,
            d.ref,
            d.topics,
            d.transition.phase if d.transition else None,
            d.transition.operator if d.transition else None,
            d.body_hash,
            True,
        ):
            raise ValueError("Index projection changed")


def publish(conn: Conn, pack: Pack, encoder: Encoder | None) -> dict[str, Any]:
    version = MODEL_REV if encoder else "lexical"
    edition = edition_id(pack, version)
    docs = list(material(pack))
    vectors: dict[str, str | None] = {}
    new = 0
    # Reuse only exactly matching passage text under the same pinned embedding model.
    if encoder:
        old = conn.execute(
            """SELECT DISTINCT ON (body_hash) body_hash, embedding::text AS value
              FROM atlas_unit JOIN atlas_edition USING(edition)
              WHERE encoder=%s AND body_hash=ANY(%s) AND embedding IS NOT NULL""",
            (version, [d.body_hash for d in docs]),
        ).fetchall()
        vectors.update({r["body_hash"]: r["value"] for r in old})
    for d in docs:
        if d.body_hash not in vectors:
            vectors[d.body_hash] = json.dumps(encoder.passages([d.text])[0]) if encoder else None
            new += int(encoder is not None)
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ("studio:" + pack.plan.pack,))
        existing = conn.execute(
            "SELECT 1 FROM atlas_edition WHERE edition=%s", (edition,)
        ).fetchone()
        if not existing:
            _insert(conn, pack, edition, version, docs, vectors)
        verify_index(conn, pack, edition, version)
        conn.execute(
            """INSERT INTO atlas_head(pack,edition) VALUES (%s,%s)
            ON CONFLICT (pack) DO UPDATE SET edition=excluded.edition
            WHERE atlas_head.edition IS DISTINCT FROM excluded.edition""",
            (pack.plan.pack, edition),
        )
    return {
        "edition": edition,
        "dataset": pack.revision,
        "encoder": version,
        "new_vectors": new,
        "units": len(docs),
        "existing": bool(existing),
        **pack.stats(),
    }
