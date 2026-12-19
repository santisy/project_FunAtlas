"""Run once per assigned request, in a mixed order across all arms. Replay saved records by default."""

from __future__ import annotations

import argparse
import fcntl
import gzip
import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from threading import Event

from funatlas.flash import MODEL, Completion, Flash, request_digest
from funatlas.studio.billing import FINGERPRINT, charged, reserved
from research.evidence_loop.meter import Tape, read

from . import protocol
from .meter import HERE, WORK, Meter, digest, save, usage
from .score import score

INPUT = WORK / "study-input.json"
OUT = WORK / "study-summary.json"


def mix(tasks, *, live=False, workers=5):
    """A distinct tape for each slot, condition and order, even for byte-identical requests."""
    abort = Event()
    keys = [(stage, slot) for stage, slot, _ in tasks]
    protocol.require(len(set(keys)) == len(tasks) and 1 <= workers <= 6, "Unexpected task keys.")
    ordered = sorted(tasks, key=lambda r: digest(["mixed19", r[0], r[1]]))
    with Flash() if live else nullcontext(None) as flash:
        model = Meter(flash) if flash else None

        def complete(row):
            if abort.is_set():
                raise RuntimeError("Paused after a request failure.")
            stage, slot, body = row
            pin = digest([stage, slot, request_digest(body)])
            folder = WORK / "study-requests" / stage
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            with (folder / (pin + ".lock")).open("a") as f:
                fcntl.flock(f, fcntl.LOCK_EX)
                tape = Tape(folder / pin, stage, model)
                failed = folder / (pin + ".failed")
                if failed.exists():
                    return None
                try:
                    result = tape.answer("turn", body)
                    tape.complete()
                    return result
                except RuntimeError as exc:
                    # Never retry a timeout. Leave its reservation in place.
                    if str(exc).startswith("DeepSeek network failure"):
                        save(
                            failed, {"request": request_digest(body), "reason": "transport failure"}
                        )
                        return None
                    abort.set()
                    raise
                except Exception:
                    abort.set()
                    raise

        results = {}
        with ThreadPoolExecutor(workers) as pool:
            for task, r in zip(ordered, pool.map(complete, ordered), strict=True):
                results[task[:2]] = r
                if len(results) % 50 == 0 or len(results) == len(tasks):
                    print("Completed", len(results), "/", len(tasks), flush=True)
    return results


def frozen(data):
    facts, briefs = protocol.assignment()
    protocol.require(
        [c["task"] for c in data["cases"]] == facts + briefs, "Unexpected assigned slots."
    )
    seal = read(WORK / "study-input-seal.json")
    protocol.require(
        seal == {"input": digest(data), "makers": protocol.identities(list(protocol.makers(data)))},
        "Study inputs changed.",
    )


def pack(data, answers):
    return {
        "inputs": data,
        "receipts": [
            {"stage": k[0], "id": k[1], "reply": v.model_dump(mode="json") if v else None}
            for k, v in sorted(answers.items())
        ],
    }


def verify(doc):
    """Verify exact per-request bodies, maker and judge membership, deployment and meter."""
    data = doc["inputs"]
    all_replies = {
        (item["stage"], item["id"]): Completion.model_validate(item["reply"])
        if item["reply"]
        else None
        for item in doc["receipts"]
    }
    tasks = [*protocol.makers(data), *protocol.judges(data, all_replies)]
    protocol.require(
        len(tasks) == len(doc["receipts"]) == len(all_replies), "Receipt count changed."
    )
    for stage, slot, body in tasks:
        reply = all_replies[stage, slot]
        if reply is None:
            continue
        protocol.require(
            reply.input_sha256 == request_digest(body)
            and reply.model == MODEL
            and reply.fingerprint == FINGERPRINT
            and charged(reply) <= reserved(body),
            "Invalid response record.",
        )
    return score(data, all_replies)


def store_gzip(path, doc):
    """Preserve nested key order. Reference fields are serialized into the provider message."""
    raw = json.dumps(doc, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
    value = gzip.compress(raw, mtime=0)
    if path.exists():
        protocol.require(gzip.decompress(path.read_bytes()) == raw, "Archive differs.")
    else:
        with path.open("xb") as stream:
            stream.write(value)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=["prepare", "writers", "judges", "replay", "verify"])
    p.add_argument("--live", action="store_true", help="Authorize these metered Flash calls.")
    args = p.parse_args()
    if args.phase == "verify":
        with gzip.open(HERE / "study.json.gz", "rt", encoding="utf-8") as f:
            archive = json.load(f)
        actual = verify(archive)
        protocol.require(actual == read(HERE / "results.json"), "Results changed.")
        print("Verified", len(archive["receipts"]), "request slots and all summary values.")
        return
    if args.phase == "prepare":
        data = protocol.prepare()
        save(INPUT, data)
        seal = {"input": digest(data), "makers": protocol.identities(list(protocol.makers(data)))}
        save(WORK / "study-input-seal.json", seal)
        print("Sealed", seal)
        return
    data = read(INPUT)
    frozen(data)
    writers = list(protocol.makers(data))
    answers = mix(writers, live=args.live and args.phase == "writers")
    judges = list(protocol.judges(data, answers))
    save(WORK / "judge-seal.json", {"requests": len(judges), "hash": protocol.identities(judges)})
    if args.phase == "writers":
        print("Sealed", len(judges), "blinded judge requests.")
        print(usage())
        return
    answers.update(mix(judges, live=args.live and args.phase == "judges"))
    packet = pack(data, answers)
    result = verify(packet)
    save(OUT, result)
    store_gzip(WORK / "study.json.gz", packet)
    print(json.dumps({k: v for k, v in result.items() if k not in {"per_item", "calls"}}, indent=2))
    print(usage())


if __name__ == "__main__":
    main()
