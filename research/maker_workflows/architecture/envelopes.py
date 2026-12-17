"""Blind, immutable one-context packets and proof of which rows were displayed."""

from .common import check, digest, fingerprint, raw, read, save_bytes, sha
from .packet import HOME, SCRIPT, root


def issue(label, items, brief, fields):
    check(len({x["id"] for x in items}) == len(items) > 0, "Bad IDs")
    job = dict(items=items, brief=brief, format=fields)
    msg = raw(job) + b"\n"
    token = digest([label, job])[:16]
    save_bytes(HOME / token / "input/job.json", msg)
    save_bytes(HOME / token / "seal", sha(msg).encode())
    return token


def collect(ticket):
    import json

    folder = root(ticket)
    file = folder / "input/job.json"
    value = read(file)
    seal = fingerprint(file)
    check(seal == (folder / "seal").read_text(), "Question pack changed")
    delivered = read(folder / "delivery.json")
    events = [json.loads(line) for line in (folder / "events.log").read_bytes().splitlines()]
    visited = set()
    for e in events:
        check(e["input"] == seal and e["reader"] == fingerprint(SCRIPT), "Reader changed")
        if e["verb"][0] == "show":
            start, end = map(int, e["verb"][1:])
            visited.update(range(start, end + 1))
    check(
        any(e["verb"] == ["brief"] for e in events)
        and visited == set(range(1, len(value["items"]) + 1)),
        "Not all packet contents displayed",
    )
    check(
        events[-1]["verb"] == ["submit"]
        and events[-1]["result"] == sha((fingerprint(folder / "delivery.json") + "\n").encode()),
        "Unexpected response",
    )
    check(set(delivered) == {r["id"] for r in value["items"]}, "Row mismatch")
    return delivered
