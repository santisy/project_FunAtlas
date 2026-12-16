"""Explicit, sequential opt-in only. Retain failed reservations when billing is uncertain."""

import fcntl
import json
import os
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from funatlas.flash import MODEL, Completion, Flash, request_digest

# Work in hundredths of a micro yuan to retain fractional cache charges exactly.
SCALE = 100_000_000
CEILING = 130_000_000
FINGERPRINT = "73542ed2c8053d571c85d712aa4ac397"


def reserved(body: dict[str, Any]) -> int:
    # Worst-case input of one token per UTF-8 byte plus framing, without cache benefit.
    size = len(json.dumps(body, ensure_ascii=False).encode()) + 512
    return 200 * size + 800 * int(body["max_tokens"])


def charged(reply: Completion) -> int:
    u = reply.usage
    return peak_units(u.prompt_tokens, u.prompt_cache_hit_tokens, u.completion_tokens)


def peak_units(prompt: int, cached: int, generated: int) -> int:
    if not 0 <= cached <= prompt or generated < 0:
        raise ValueError("Invalid token totals")
    return 200 * (prompt - cached) + 4 * cached + 800 * generated


def replayed(folder: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for p in sorted(folder.glob("*.jsonl")):
        if p.is_symlink() or not p.is_file():
            raise ValueError("Only regular ledger files are permitted")
        rows.extend(json.loads(line) for line in p.read_bytes().splitlines())
    return rows


def spent(records: Iterable[dict[str, Any]]) -> int:
    return sum(charged(Completion.model_validate(r)) for r in records)


def run(
    client: Flash, folder: Path, name: str, label: str, body: dict[str, Any], ceiling: int = CEILING
) -> Completion:
    if not re.fullmatch("[a-z][a-z0-9-]{0,49}", name) or not re.fullmatch(
        "[a-z][a-z0-9-]{0,99}", label
    ):
        raise ValueError("Unsafe ledger label")
    if (
        body["model"] != MODEL
        or not 0 < ceiling <= CEILING
        or type(body.get("max_tokens")) is not int
        or not 1 <= body["max_tokens"] <= 4096
    ):
        raise ValueError("Unexpected model or budget")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = folder / ".running"
    if folder.is_symlink() or lock.is_symlink() or (folder / (name + ".jsonl")).is_symlink():
        raise ValueError("Choose a regular private ledger")
    digest = request_digest(body)
    with lock.open("a+") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX)
        guard.seek(0)
        if guard.read().strip():
            raise RuntimeError(
                "An unfinished request may have been charged. Reconcile before resuming."
            )
        records = replayed(folder)
        if len({r["label"] for r in records}) != len(records) or any(
            r["model"] != MODEL or r["fingerprint"] != FINGERPRINT for r in records
        ):
            raise ValueError("Mixed deployment or duplicate labels in ledger")
        spent_so_far = spent(records)
        cached = [r for r in records if r["label"] == label]
        if cached:
            if len(cached) != 1 or cached[0]["input_sha256"] != digest:
                raise ValueError("Input changed for an existing label")
            return Completion.model_validate(cached[0])
        amount = reserved(body)
        if spent_so_far + amount > ceiling:
            raise ValueError("Refusing another request above the budget")
        guard.write(json.dumps(dict(label=label, sha256=digest, reserved=amount)))
        guard.flush()
        os.fsync(guard.fileno())
        receipt = client.complete(body)
        record = {"label": label, **receipt.model_dump(mode="json")}
        with (folder / (name + ".jsonl")).open("a", encoding="utf-8") as fp:
            print(
                json.dumps(record, ensure_ascii=False, separators=(",", ":")), file=fp, flush=True
            )
            os.fsync(fp.fileno())
        if (
            receipt.input_sha256 != digest
            or receipt.model != MODEL
            or receipt.fingerprint != FINGERPRINT
            or charged(receipt) > amount
        ):
            raise ValueError(
                "Unrecognized model, deployment or charge. Check the receipt before continuing."
            )
        guard.truncate(0)
        guard.flush()
        os.fsync(guard.fileno())
        return receipt
