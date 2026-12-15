"""Publish label decisions and hashes without rewriting any model output as an English quote.

The working ledger retains the exact original responses. The release replays vote accounting
from typed decisions. It cannot reconstruct the withheld prose, so it cannot re-score its meaning.
"""

import json
import re
from hashlib import sha256

from .extract import ROLES, SKIPS, validate

SCHEMA = "screened-units/1"


def project(record, batch, accepted):
    """accepted maps an index to an eligible [topic,role,text] triple from a private run."""
    rows = validate(record, set(range(len(batch))))
    output = []
    for i, unit in enumerate(batch):
        value = accepted.get(i)
        item = dict(id=unit["id"], format="invalid")
        if value:
            topic, role, text = value
            if value != rows.get(i) or topic not in unit["topics"] or role not in ROLES:
                raise ValueError("Projected candidate differs from raw record")
            item.update(
                format="candidate",
                topic=topic,
                role=role,
                statement_sha256=sha256(text.encode()).hexdigest(),
            )
        elif rows.get(i) == []:
            item.update(format="skip")
        output.append(item)
    return dict(
        schema=SCHEMA, response_sha256=sha256(record.content.encode()).hexdigest(), items=output
    )


def unpack(response, batch):
    data = json.loads(response.content)
    if (
        not isinstance(data, dict)
        or set(data) != {"schema", "response_sha256", "items"}
        or data.get("schema") != SCHEMA
        or not re.fullmatch("[a-f0-9]{64}", data.get("response_sha256", ""))
    ):
        raise ValueError("Missing original response fingerprint")
    items = data["items"]
    for unit, item in zip(batch, items, strict=True):
        allowed = {"id", "format"}
        if item["format"] == "candidate":
            allowed.update({"topic", "role", "statement_sha256"})
            if (
                item["role"] not in ROLES
                or item["topic"] not in unit["topics"]
                or not re.fullmatch("[a-f0-9]{64}", item["statement_sha256"])
            ):
                raise ValueError("Invalid candidate metadata")
        elif item["format"] not in {"skip", "invalid"}:
            raise ValueError("Unknown extraction result")
        if set(item) != allowed or item["id"] != unit["id"]:
            raise ValueError("Mismatched extraction identity")
    return items


def combine(batch, items, review):
    chosen = {i for i, x in enumerate(items) if x["format"] == "candidate"}
    if bool(chosen) != (review is not None):
        raise ValueError("Missing or unsolicited review")
    votes = validate(review, chosen) if review else {}
    for i, (unit, item) in enumerate(zip(batch, items, strict=True)):
        vote = votes.get(i, [])
        state = "skip" if item["format"] == "skip" else "invalid"
        if (
            i in chosen
            and len(vote) == 1
            and isinstance(vote[0], str)
            and vote[0] in SKIPS | {"ok"}
        ):
            state = vote[0]
        row = {k: unit[k] for k in ("id", "app", "source", "span")}
        row["state"] = state
        if state == "ok":
            row.update({k: item[k] for k in ("topic", "role", "statement_sha256")})
        yield row
