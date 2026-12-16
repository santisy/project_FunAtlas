"""Re-resolve one public citation or audit a fixed sample without a model or project key."""

import argparse
import json
import time
import unicodedata
from collections import Counter
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx

from funatlas.steam import SteamError
from funatlas.studio.fieldwork import expanded_pack
from funatlas.studio.pack import Pack
from funatlas.studio.reader import no_duplicates
from funatlas.studio.sources import Source, Span

from ..recheck import check, resolve
from ..wiki import Match, Revision, extract, retrieve
from ..wiki_api import Wikimedia
from .questions import GROUPS

SALT = "funatlas-public-resolution-1/"
QUOTAS = {"english": 3, "schinese": 3, "announcement": 2, "wiki": 2}
STATUSES = {"verified", "missing", "changed", "span-mismatch", "unavailable"}
AUDIT = Path(__file__).resolve().parents[3] / "eval/v04/field/source-check.json"


def reference(pack: Pack, key: str) -> tuple[Source, Span]:
    if key not in pack.notes:
        raise ValueError("Choose a note from this edition, excluding store descriptions")
    note = pack.notes[key]
    return pack.sources[note.source], note.span


def sample(pack: Pack):
    """Stable sampling within each genre and source. Do not replace a failed request."""
    groups = {}
    for key, note in pack.notes.items():
        source = pack.sources[note.source]
        if source.channel == "discussion" or not (
            source.wiki or note.experience or key in pack.changes
        ):
            continue
        kind = source.language if source.channel == "review" else source.channel
        if kind in QUOTAS:
            groups.setdefault((pack.genres[pack.apps[key]], kind), []).append(key)
    for genre in GROUPS:
        for channel, count in QUOTAS.items():
            seen = set()
            for key in sorted(
                groups.get((genre, channel), []), key=lambda k: sha256((SALT + k).encode()).digest()
            ):
                app = pack.apps[key]
                if app in seen:
                    continue
                seen.add(app)
                yield {"key": key, "genre": genre, "kind": channel, "app": app}
                if len(seen) == count:
                    break


def fetch(http, api, game, source):
    if source.channel in {"review", "announcement"}:
        return resolve(http, game, source)
    if ref := source.wiki:
        link = Match(ref.qid, ref.identity.revision, ref.title)
        revision = Revision(ref.pageid, ref.revision, ref.timestamp)
        _, html = retrieve(api, link, revision)
        section, passage = extract(html, revision.revid)
        return [passage.encode()] if section == ref.section else []
    raise ValueError("For a discussion use the normalized source text with --local")


def local_input(source, raw: bytes):
    if source.channel == "discussion":
        return " ".join(unicodedata.normalize("NFKC", raw.decode()).split()).encode()
    return raw


def match(source: Source, span: Span, bodies: list[bytes], *, show: bool = False):
    """Disclose only the requested verified span, and only on an explicit local terminal request."""
    result = {"status": check(bodies, source, [span])}
    if show and result["status"] == "verified":
        body = next(b for b in bodies if source.resolves(b))
        result["excerpt"] = body[span.start : span.end].decode()
    return result


def check_live(pack, targets, *, show=False):
    with (
        TemporaryDirectory() as root,
        httpx.Client(
            trust_env=False, timeout=20, headers={"User-Agent": "FunAtlas/0.4 (citation check)"}
        ) as http,
    ):
        api = Wikimedia(Path(root), http, live=True)
        for i, case in enumerate(targets):
            key = case["key"]
            source, span = reference(pack, key)
            if source.discussion:
                raise ValueError(
                    "Use --local with a discussion post. No forum requests are issued."
                )
            if i:
                time.sleep(1.25)
            http.cookies.clear()
            try:
                bodies = fetch(http, api, pack.games[pack.apps[key]], source)
                result = match(source, span, bodies, show=show)
            except (httpx.HTTPError, SteamError, KeyError, ValueError, TypeError):
                result = {"status": "unavailable"}
            yield {**case, **result, "checked": datetime.now(UTC).isoformat()}


def verify(pack, path=AUDIT):
    artifact = json.loads(path.read_bytes(), object_pairs_hook=no_duplicates)
    if (
        artifact.keys() != {"dataset", "salt", "rows"}
        or artifact["dataset"] != pack.revision
        or artifact["salt"] != SALT
    ):
        raise ValueError("Changed recheck scope")
    counts = Counter()
    for case, row in zip(sample(pack), artifact["rows"], strict=True):
        at = datetime.fromisoformat(row["checked"])
        if (
            row.keys() != case.keys() | {"checked", "status"}
            or any(row[k] != v for k, v in case.items())
            or row["status"] not in STATUSES
            or at.tzinfo is None
            or at < reference(pack, row["key"])[0].fetched
        ):
            raise ValueError("Incorrect citation check record")
        counts[row["status"]] += 1
    if not counts:
        raise ValueError("Empty citation check")
    return dict(counts)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    scope = p.add_mutually_exclusive_group(required=True)
    scope.add_argument("--key")
    scope.add_argument("--sample", type=Path, help="Record the deterministic sample to a new file")
    scope.add_argument("--verify", action="store_true", help="Check the published sample offline")
    p.add_argument("--live", action="store_true", help="Contact Steam or Wikipedia")
    p.add_argument("--local", type=Path, help="Verify one complete normalized document offline")
    p.add_argument(
        "--show", action="store_true", help="Print the single verified excerpt as a JSON string"
    )
    args = p.parse_args()
    if (args.live and args.local) or (args.verify and (args.live or args.local or args.show)):
        p.error("Choose a single mode.")
    if (args.local or args.show) and not args.key:
        p.error("Source text options require one --key.")
    if not (args.verify or args.live or args.local):
        p.error("Use --local to check a document or --live to request one.")
    pack = expanded_pack()
    if args.verify:
        print(verify(pack))
        return
    if args.key:
        source, span = reference(pack, args.key)
        if args.local:
            result = match(
                source, span, [local_input(source, args.local.read_bytes())], show=args.show
            )
        else:
            if source.discussion:
                p.error("Use --local with a normalized discussion post.")
            result = next(check_live(pack, [{"key": args.key}], show=args.show))
        print(json.dumps({"key": args.key, **result}, ensure_ascii=True))
        return
    with args.sample.open("x") as out:
        data = {
            "dataset": pack.revision,
            "salt": SALT,
            "rows": list(check_live(pack, sample(pack))),
        }
        print(json.dumps(data, indent=2), file=out)
    print(verify(pack, args.sample))


if __name__ == "__main__":
    main()
