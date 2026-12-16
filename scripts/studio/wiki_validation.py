"""Pre-registered source-first checks for the Wikipedia rule extraction study."""

import argparse
import csv
import json
import re
from collections import Counter
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

from funatlas.studio.wiki import WikiReference

from .wiki import PRIVATE, PUBLIC, encode, write

PLAN = PUBLIC / "audit-plan.json"
REGISTERED = "8a027d506e889a7c56131d7efdf987cbceb3c4cebc980a19e30b76fa12e50858"
CARD = PUBLIC / "source-cards.jsonl"
SEAL = PUBLIC / "source-seal.json"


def digest(value: bytes) -> str:
    return sha256(value).hexdigest()


def registration() -> dict[str, Any]:
    material = PLAN.read_bytes()
    if digest(material) != REGISTERED:
        raise ValueError("Registration changed")
    plan: dict[str, Any] = json.loads(material)
    return plan


def sample(references: list[WikiReference]) -> list[WikiReference]:
    plan = registration()
    skipped = set(plan["excluded_pilot_apps"])
    if len({ref.app for ref in references}) != len(references):
        raise ValueError("Repeated game in sampling frame")

    def rank(ref: WikiReference) -> str:
        return digest(f"{plan['version']}\n{ref.app}".encode())

    frame = sorted((r for r in references if r.app not in skipped), key=rank)
    target = plan["per_genre"] * len(plan["genres"])
    if len(frame) < target:
        raise ValueError("Too few eligible observations for the registered sample")
    counts: Counter[str] = Counter()
    selected, reserves = [], []
    for ref in frame:
        if counts[ref.genre] < plan["per_genre"]:
            selected.append(ref)
            counts[ref.genre] += 1
        else:
            reserves.append(ref)
    selected.extend(reserves[: target - len(selected)])
    return sorted(selected, key=lambda ref: (plan["genres"].index(ref.genre), rank(ref)))


def chosen() -> dict[int, WikiReference]:
    refs = [
        WikiReference.model_validate_json(line)
        for line in (PUBLIC / "references.jsonl").read_bytes().splitlines()
    ]
    return {ref.app: ref for ref in sample(refs)}


def passages(refs: dict[int, WikiReference]) -> dict[int, str]:
    data: dict[int, str] = {}
    for line in (PRIVATE / "import.jsonl").read_bytes().splitlines():
        row = json.loads(line)
        app = row["app"]
        if app in refs:
            text = row.pop("text")
            if (
                app in data
                or WikiReference.model_validate(row) != refs[app]
                or not refs[app].resolves(text.encode())
            ):
                raise ValueError(f"Source mismatch for app {app}")
            data[app] = text
    if data.keys() != refs.keys():
        raise ValueError("Missing source passage")
    return data


def checked_note(body: str, note: str) -> str:
    if len(note.strip()) < 20 or not note.isprintable():
        raise ValueError("Expected a single-line diagnostic")
    words = re.findall(r"\w+", note.casefold())
    original = " ".join(re.findall(r"\w+", body.casefold()))
    if any(" ".join(words[i : i + 8]) in original for i in range(len(words) - 7)):
        raise ValueError("Paraphrase the source independently")
    return note.strip()


def seal(refs: dict[int, WikiReference], path: Path) -> None:
    if SEAL.exists() or CARD.exists():
        raise ValueError("The source-first record was already sealed")
    data = passages(refs)
    with path.open(encoding="utf-8", newline="") as stream:
        notes = list(csv.DictReader(stream, delimiter="\t"))
    by_app = {int(note["app"]): note for note in notes}
    if by_app.keys() != refs.keys() or len(notes) != len(refs):
        raise ValueError("Every selected title needs one source-first record")
    public = bytearray()
    for app, ref in refs.items():
        note = by_app[app]
        number = int(note["paragraph"])
        paragraphs = data[app].split("\n\n")
        if number < 1 or number > len(paragraphs):
            raise ValueError(f"Missing paragraph for app {app}")
        public.extend(
            encode(
                {
                    "app": app,
                    "game": ref.game,
                    "genre": ref.genre,
                    "revision": ref.revision,
                    "paragraph": number,
                    "paragraph_sha256": digest(paragraphs[number - 1].encode()),
                    "rule": checked_note(data[app], note["rule"]),
                    "boundary": checked_note(data[app], note["boundary"]),
                    "credit": ref.credit,
                    "history": ref.history,
                    "url": ref.url,
                    "changes": ref.changes,
                    "license": ref.license,
                    "license_url": ref.license_url,
                }
            )
        )
    summary = {
        "registered_sha256": REGISTERED,
        "references_sha256": digest((PUBLIC / "references.jsonl").read_bytes()),
        "sealed_utc": datetime.now(UTC).isoformat(),
        "source_cards_sha256": digest(bytes(public)),
        "titles": len(refs),
        "genres": dict(Counter(r.genre for r in refs.values())),
    }
    write(CARD, bytes(public))
    write(SEAL, (json.dumps(summary, indent=2) + "\n").encode())


def verify_seal(refs: dict[int, WikiReference]) -> None:
    index = json.loads(SEAL.read_bytes())
    content = CARD.read_bytes()
    cards = [json.loads(line) for line in content.splitlines()]
    if (
        index["registered_sha256"] != REGISTERED
        or index["references_sha256"] != digest((PUBLIC / "references.jsonl").read_bytes())
        or index["source_cards_sha256"] != digest(content)
        or index["titles"] != len(refs)
        or index["genres"] != dict(Counter(r.genre for r in refs.values()))
        or [card["app"] for card in cards] != list(refs)
        or datetime.fromisoformat(index["sealed_utc"])
        <= datetime.fromisoformat(registration()["registered_utc"])
    ):
        raise ValueError("Changed source-first record")
    for card in cards:
        ref = refs[card["app"]]
        for field in (
            "game",
            "genre",
            "revision",
            "credit",
            "history",
            "url",
            "changes",
            "license",
            "license_url",
        ):
            if card[field] != getattr(ref, field):
                raise ValueError("Incorrect source card attribution")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--seal", type=Path, help="Seal independently authored source notes.")
    mode.add_argument("--verify", action="store_true", help="Check sample and public receipts.")
    args = parser.parse_args()
    sample_refs = chosen()
    if args.seal:
        seal(sample_refs, args.seal)
    if args.verify or args.seal:
        verify_seal(sample_refs)
    for ref in sample_refs.values():
        print(f"{ref.genre}\t{ref.app}\t{ref.game}\t{ref.revision}")


if __name__ == "__main__":
    main()
