"""Repeat the studio's five-source search over one PostgreSQL session per planning policy."""

import argparse
import json
from dataclasses import replace
from pathlib import Path
from time import perf_counter_ns

from psycopg.errors import QueryCanceled

from funatlas.config import Settings
from funatlas.db import database
from funatlas.encoder_assets import MODEL_REV
from funatlas.studio.indexing import edition_id
from funatlas.studio.retrieval import rank
from funatlas.studio.service import open_library, select_pack

from .field.audit import require
from .host import digest

CHANNELS = ("review", "announcement", "catalog", "discussion", "wiki")
PROFILES = {"auto": 3, "studio": 8, "force_generic_plan": 1}


def sequence(profile):
    if profile == "force_generic_plan":
        return CHANNELS[:1]
    return CHANNELS * PROFILES[profile]


def trial(lib, profile):
    rows = []
    for source in sequence(profile):
        start = perf_counter_ns()
        try:
            with lib.read() as conn:
                if profile == "auto":
                    conn.execute("SET LOCAL plan_cache_mode='auto'")
                elif profile == "force_generic_plan":
                    conn.execute("SET LOCAL plan_cache_mode='force_generic_plan'")
                config = conn.execute(
                    """SELECT pg_backend_pid() AS backend,
                    current_setting('plan_cache_mode') AS mode,
                    current_setting('statement_timeout') AS timeout""",
                    prepare=False,
                ).fetchone()
                if not rows:
                    initial = config
                require(initial == config and config["timeout"] == "5s", "Session changed")
                result = rank(
                    conn, lib, "card", study=False, balanced=True, channels=[source], excluded=[]
                )
                require(result.vector, "Missing vector results")
                checksum = digest([result.lexical, result.vector])
        except QueryCanceled:
            checksum = None
        rows.append(
            dict(
                channel=source,
                result=checksum,
                elapsed_ms=round((perf_counter_ns() - start) / 1e6, 3),
            )
        )
    return dict(mode=initial["mode"], timeout=initial["timeout"], samples=rows)


def measure():
    settings = Settings()
    with open_library(settings, expanded=True) as lib:
        require(lib.encoder is not None, "Install the expanded vector index first")
        results = {}
        for profile in PROFILES:
            with database(settings, max_size=1, read_only=True) as pool:
                with pool.connection() as conn:
                    server = conn.info.server_version
                    threshold = conn.prepare_threshold
                results[profile] = trial(replace(lib, pool=pool), profile)
        return dict(
            edition=lib.edition, postgres=server, prepare_threshold=threshold, profiles=results
        )


def verify(pack, record):
    require(record["edition"] == edition_id(pack, MODEL_REV), "Changed vector edition")
    matches = {}
    counts = {}
    require(set(record["profiles"]) == set(PROFILES), "Unexpected planning profiles")
    for profile in PROFILES:
        group = record["profiles"][profile]
        mode = "force_custom_plan" if profile == "studio" else profile
        require(group["mode"] == mode and group["timeout"] == "5s", "Unexpected plan or timeout")
        rows = group["samples"]
        failures = []
        for i, (channel, row) in enumerate(zip(sequence(profile), rows, strict=True), 1):
            require(row["channel"] == channel and row["elapsed_ms"] > 0, "Changed workload")
            result = row["result"]
            if result is None:
                failures.append(i)
                continue
            require(
                len(result) == 64 and matches.setdefault(channel, result) == result, "Rank changed"
            )
        require(profile != "studio" or not failures, "Cancelled studio search")
        counts[profile] = dict(
            requests=len(rows), cancelled=failures, max_ms=max(r["elapsed_ms"] for r in rows)
        )
    require(set(matches) == set(CHANNELS), "A source was never queried")
    return counts


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", type=Path)
    mode.add_argument("--out", type=Path)
    args = cli.parse_args()
    if args.out and args.out.exists():
        cli.error("Choose a new record path")
    record = json.loads(args.verify.read_bytes()) if args.verify else measure()
    summary = verify(select_pack(expanded=True), record)
    if args.out:
        with args.out.open("x") as target:
            print(json.dumps(record, indent=2), file=target)
    print(summary)


if __name__ == "__main__":
    main()
