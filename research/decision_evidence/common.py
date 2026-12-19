"""Local study records. Everything private stays inside the ignored work directory."""

from __future__ import annotations

import json
from pathlib import Path

from funatlas.flash import Completion, payload
from funatlas.studio.reader import no_duplicates
from research.maker_workflows.architecture.common import (
    GENRES,
    REVISION,
    check,
    digest,
    fingerprint,
    raw,
    read,
    save,
)

HERE = Path(__file__).parent
WORK = Path(".cache/work/decision_evidence")
PILOT = HERE.parent / "design_knowledge"
__all__ = [
    "GENRES",
    "HERE",
    "PILOT",
    "REVISION",
    "WORK",
    "ask",
    "check",
    "digest",
    "fingerprint",
    "parse",
    "raw",
    "read",
    "save",
    "seal",
    "sort_key",
]


def sort_key(group, key):
    return digest(["funatlas-design-02", group, key])


def seal(name, **values):
    """Bind each stage to its inputs and methods. Reruns must reproduce the commitment."""
    record = {"edition": REVISION, **values}
    save(WORK / "locks" / f"{name}.json", record)
    return digest(record)


def ask(system, data, limit):
    return payload(system, raw(data).decode(), limit=limit, output="json_object")


def parse(reply: Completion):
    if reply.finish != "stop":
        return {}
    try:
        obj = json.loads(reply.content, object_pairs_hook=no_duplicates)
    except (ValueError, RecursionError):
        return {}
    return obj if type(obj) is dict else {}
