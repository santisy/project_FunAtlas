"""Check the data-only tables against their published ledgers, offline.

The archive has no separate ledger for inherited notes, leads or study text.
Those rows have file checksums and relational checks only. The original passages
and private update proposals cannot be reconstructed here. Authenticate the outer
archive separately before trusting the included checksums or running this file.
"""

import argparse
import csv
import io
import json
from collections import Counter, defaultdict
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode


def require(ok, message):
    if not ok:
        raise ValueError(message)


def checked(read, name, digest):
    data = read(name)
    require(
        data is not None and sha256(data).hexdigest() == digest, f"Checksum mismatch for {name}"
    )
    return data


def archive_reader(root):
    """The release builder runs check() before creating this outer checksum list."""
    checksums = {}
    for line in (root / "CHECKSUMS.sha256").read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        require(name not in checksums, "Repeated archive checksum")
        checksums[name] = digest

    # Only open fixed paths requested by the checker, never paths supplied by a ledger.
    def read(name):
        return checked(lambda path: (root / path).read_bytes(), name, checksums.get(name))

    return read


def same_json(left, right):
    """JSON booleans must stay distinct from the numbers 0 and 1."""
    return json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True)


def unique_object(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "Repeated JSON field")
    return obj


def same_cell(value, text):
    if isinstance(value, (dict, list)):
        return same_json(json.loads(text, object_pairs_hook=unique_object), value)
    expected = "" if value is None else str(value)
    if expected.lstrip().startswith(("=", "+", "-", "@")):
        expected = "'" + expected
    return expected == text


def rows(read, name, *, schemas):
    """Compare each quoted CSV row with its JSON representation, in file order."""
    schema = json.loads(read(name + ".schema.json"))
    if schemas:
        from jsonschema import Draft202012Validator

        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
    stream = io.TextIOWrapper(io.BytesIO(read(name + ".csv")), encoding="utf-8", newline="")
    reader = csv.reader(stream, strict=True)
    fields = next(reader, [])
    require(fields and fields == list(schema["properties"]), f"Changed {name} columns")
    records = io.BytesIO(read(name + ".jsonl"))
    for i, (line, cells) in enumerate(zip(records, reader, strict=True), 1):
        row = json.loads(line, object_pairs_hook=unique_object)
        if schemas:
            validator.validate(row)
        require(
            row.keys() <= set(fields)
            and set(schema.get("required", [])) <= row.keys()
            and len(fields) == len(cells)
            and all(same_cell(row.get(k), cell) for k, cell in zip(fields, cells, strict=True)),
            f"CSV disagrees with {name} record {i}",
        )
        yield row


def timestamp(value):
    return None if value is None else datetime.fromtimestamp(value, UTC).isoformat()


def locator(app, source):
    """Rebuild the published locator from the sealed source, without fetching it."""
    if source["channel"] == "wiki":
        return (
            source["wiki"]["url"],
            "private normalized Wikipedia gameplay section at the cited revision",
        )
    if source["channel"] == "discussion":
        post = source["discussion"]
        prefix = {"itch": "https://itch.io/post/", "lemmy": "https://lemmy.world/comment/"}
        url = prefix[post["site"]] + post["post"]
        return url, "private normalized discussion body, posting day in UTC"
    if source["channel"] == "announcement":
        url = f"https://store.steampowered.com/news/app/{app}/view/{source['gid']}"
        return url, "title + LF + original contents"
    require(source["channel"] == "review", "Unknown field source")
    created = source["created"]
    query = {
        "appid": app,
        "languages": [source["language"]],
        "filter": 1,
        "purchase_type": 1,
        "filter_offtopic_activity": False,
        "review_type": 0,
        "num_per_page": 100,
        "cursor": "*",
        "date_range_start": max(0, created - 1),
        "date_range_end": created + 1,
    }
    endpoint = "https://api.steampowered.com/IUserReviewsService/GetAppReviews/v1/?"
    params = urlencode({"input_json": json.dumps(query, separators=(",", ":"))})
    return endpoint + params, "original review field"


def check_binding(row):
    app, note, src = row["app"], row["note"], row["source"]
    span, key = note["span"], note["key"]
    game = src["game"]
    require(
        src["key"].startswith(game + "-")
        and (not (game.startswith("g") and game[1:].isdigit()) or game == f"g{app}")
        and note["source"] == src["key"]
        and key == f"{src['key']}-{span['sha256'][:10]}"
        and note["digest"] == src["sha256"]
        and 0 <= span["start"] < span["end"] <= src["nbytes"],
        f"Unbound source or passage for {key}",
    )
    if src["channel"] == "review":
        sample = row["sample"]
        require(
            sample.startswith({"english": "en-", "schinese": "zh-"}[src["language"]])
            and (src.get("recommended") is None or src["recommended"] is sample.endswith("-up")),
            f"Wrong review sample for {key}",
        )


def projection(row, game, screening):
    """Reconstruct every exported field of one new observation, including omitted defaults."""
    check_binding(row)
    note, source, app = row["note"], row["source"], row["app"]
    url, normalization = locator(app, source)
    result = {
        "key": note["key"],
        "app": app,
        "game": game[0],
        "genre": game[1],
        "kind": note["kind"],
        "statement": note["statement"],
        "version": note.get("version"),
        "limit": note["limit"],
        "topics": note["topics"],
        "relation": None,
        "role": None,
        "source": source["channel"],
        "language": source["language"],
        "url": url,
        "recorded": timestamp(source.get("created")),
        "edited": timestamp(source.get("updated")),
        "retrieved": datetime.fromisoformat(source["fetched"]).isoformat(),
        "digest": source["sha256"],
        "span": note["span"],
        "normalization": normalization,
        "studies": [],
    }
    if row.get("transition"):
        result["relation"] = {"prior": None, **row["transition"]}
    if note.get("experience"):
        result["experience"] = {"condition": None, "response": None, **note["experience"]}
    if screening:
        require(row["sample"] == screening["sample"], "Unmatched screening sample")
        result["screening"] = screening
    for name in ("wiki", "discussion", "recommended", "early_access"):
        if source.get(name) is not None:
            result[name] = source[name]
    return result


def by_key(items, name):
    index = {}
    for item in items:
        key = item[name]
        require(key not in index, f"Repeated ledger {name}")
        index[key] = item
    return index


def tsv(content):
    return csv.DictReader(io.TextIOWrapper(io.BytesIO(content), encoding="utf-8"), delimiter="\t")


def audited_table(read, audit, name):
    return tsv(checked(read, "audit/" + name, audit["files"][name]))


def catalog(read, manifest, audit, *, schemas):
    facets = json.loads(checked(read, "field/taxonomy.json", manifest["taxonomy_sha256"]))["facets"]
    extra = {}
    for line in checked(read, "field/catalog.jsonl", manifest["catalog_sha256"]).splitlines():
        entry = json.loads(line)
        listing = entry["row"]
        app = listing["app"]
        require(app not in extra, "Repeated catalog entry")
        extra[app] = {
            "genre": entry["genre"],
            "game": listing["title"],
            "reviews": listing.get("reviews"),
            "retrieved": datetime.fromisoformat(entry["fetched"]).isoformat(),
            "tags": [facets[str(t)] for t in listing["tags"] if str(t) in facets],
        }
    identities = by_key(audited_table(read, audit, "by-game.tsv"), "app")
    games, index = {}, {}
    for row in rows(read, "games", schemas=schemas):
        app = row["app"]
        require(app not in games and str(app) in identities, "Repeated or unknown game")
        identity = identities.pop(str(app))
        require(
            row["game"] == identity["title"]
            and row["genre"] == identity["genre"]
            and len(row["lead_keys"]) == int(identity["store_leads"])
            and row["store"] == f"https://store.steampowered.com/app/{app}/?l=english",
            f"Wrong game identity for {app}",
        )
        if row["genre"] != "deckbuilder":
            expected = extra.pop(app, {})
            require(
                expected and same_json({k: row[k] for k in expected}, expected),
                f"Changed catalog metadata for {app}",
            )
        games[app] = row["game"], row["genre"]
        for lead, field in [(True, "lead_keys"), (False, "note_keys")]:
            for key in row[field]:
                require(key not in index, "Repeated game reference")
                index[key] = app, lead
    require(not extra and not identities, "Incomplete game index")
    return games, index


def wiki_rows(read, manifest, games):
    seal = json.loads(read("wiki/source-seal.json"))
    audit = json.loads(read("wiki/audit.json"))
    refs = checked(read, "wiki/references.jsonl", seal["references_sha256"])
    articles = by_key(map(json.loads, refs.splitlines()), "app")
    require(
        len(articles) == audit["articles"]
        and audit["rules"] == manifest["rules"]
        and audit["rules_sha256"] == manifest["rules_sha256"],
        "Wrong Wikipedia edition",
    )
    accepted = {}
    decisions = checked(read, "wiki/verification.jsonl", audit["verification_sha256"])
    for line in decisions.splitlines():
        packet = json.loads(line)
        article = articles[packet["app"]]
        require(
            article["revision"] == packet["revision"] and article["sha256"] == packet["sha256"],
            "Wrong Wikipedia revision",
        )
        for entry in packet["decisions"]:
            if entry["decision"] == "accepted":
                require(entry["key"] not in accepted, "Repeated Wikipedia decision")
                accepted[entry["key"]] = article, entry
    require(len(accepted) == manifest["rules"], "Wrong Wikipedia decision count")
    for line in checked(read, "wiki/rules.jsonl", manifest["rules_sha256"]).splitlines():
        row = json.loads(line)
        app, note, source = row["app"], row["note"], row["source"]
        article, decision = accepted.pop(note["key"], (None, None))
        require(
            article is not None
            and source["channel"] == row["sample"] == "wiki"
            and note["kind"] == "rule"
            and article["app"] == app
            and games[app] == (article["game"], article["genre"])
            and same_json(source["wiki"], article)
            and source["sha256"] == article["sha256"]
            and note["span"] == decision["span"]
            and sha256(note["statement"].encode()).hexdigest() == decision["statement_sha256"],
            "Rule differs from Wikipedia attribution or decision",
        )
        yield row
    require(not accepted, "Missing accepted Wikipedia rule")


def fingerprint(item):
    return sha256(json.dumps(item, sort_keys=True).encode()).digest()


def field_index(read, manifest, audit, games):
    """Store only per-key fingerprints while checking the two public representations."""
    screening = json.loads(checked(read, "field/screening.json", manifest["screening_sha256"]))
    published = by_key(
        (r for r in audited_table(read, audit, "decisions.tsv") if r["outcome"] == "published"),
        "key",
    )
    require(
        published.keys() == screening.keys()
        and len(published) == manifest["count"] - manifest["rules"],
        "Incomplete screening history",
    )
    expected = {}
    for line in checked(
        read, "field/observations.jsonl", manifest["observations_sha256"]
    ).splitlines():
        row = json.loads(line)
        key, app = row["note"]["key"], row["app"]
        decision = published.pop(key, None)
        require(
            decision is not None
            and app in games
            and str(app) == decision["app"]
            and row["sample"] == decision["sample"]
            and screening[key]["stage"] == decision["stage"],
            f"Missing or conflicting publication decision for {key}",
        )
        expected[key] = fingerprint(projection(row, games[app], screening[key]))
    require(not published, "Missing published observations")
    for row in wiki_rows(read, manifest, games):
        key = row["note"]["key"]
        require(key not in expected, "Repeated field key")
        expected[key] = fingerprint(projection(row, games[row["app"]], None))
    return expected


def check_readings(read, audit, retained):
    """A second reading can object to a published pair. Keep both decisions intact."""
    report = json.loads(read("readings/review.json"))
    require(
        report["dataset"] == audit["revision"]
        and report["editorial_sha256"] == audit["files"]["view-review.tsv"],
        "Wrong comparison review edition",
    )
    sheets = (("judgments.tsv", "original_sha256"), ("followup.tsv", "followup_sha256"))
    judgments = by_key(
        (r for name, key in sheets for r in tsv(checked(read, "readings/" + name, report[key]))),
        "id",
    )
    published = []
    pending = retained.copy()
    for record in report["pairs"]:
        pair = record["positive"], record["negative"]
        require(record["released"] is (pair in retained), "Mismatched comparison disposition")
        if record["released"]:
            judgment = judgments.pop(record["id"], None)
            editorial = pending.pop(pair, None)
            require(
                judgment is not None
                and editorial is not None
                and record["editorial"] == editorial
                and record["masked_pass"]
                is (judgment["reason"] in {"trade-off", "different-perception"})
                and all(record[k] == v for k, v in judgment.items()),
                "Mismatched independent reading",
            )
            published.append({k: v for k, v in record.items() if k != "released"})
    require(
        not pending and same_json(published, json.loads(read("field/view-assessments.json"))),
        "Changed comparison assessments",
    )


def supplement(read, path, base, parent, cutoff, games, known):
    """Follow an optional batch to its parent, retained decisions and provider requests."""

    def sealed(name, digest):
        return checked(read, path + "/" + name, digest)

    summary = json.loads(read(path + "/summary.json"))
    seal = json.loads(sealed("seal.json", summary["seal_sha256"]))
    data = json.loads(sealed("update.json", summary["update"]))
    selection = json.loads(sealed("selection.json", seal["selection_sha256"]))
    activation = json.loads(read(path + "/activation.json"))
    require(
        data["format"] == "funatlas-review-backfill-1"
        and data["base"] == base
        and data["parent"] == summary["dataset"] == seal["dataset"] == parent
        and selection.get("parent", selection.get("dataset")) == parent
        and selection.get("base", parent) == summary.get("base", parent) == base
        and read(path + "/selection.sha256").decode().strip() == seal["selection_sha256"]
        and activation["dataset"] == summary["update"],
        "Historical update chain or checksum mismatch",
    )
    rows = data["observations"]
    apps = {row["app"] for row in rows}
    windows = data["windows"]
    require(
        apps <= games.keys()
        and len(apps) == len(windows)
        and apps == {w["app"] for w in windows}
        and all(
            w["channel"] == "review"
            and w["through"] == cutoff
            and w["after"] == "1970-01-01T00:00:00Z"
            for w in windows
        ),
        "Unexpected historical game or cutoff",
    )
    packets = selection["packets"]
    decisions = {}
    ledger = sealed("ledger.jsonl", seal["ledger_sha256"])
    for app, line in zip(sorted(map(int, packets)), ledger.splitlines(), strict=True):
        packet = json.loads(line)
        require(packet["app"] == app, "Wrong historical application")
        finished = {c["input_sha256"] for c in packet["calls"] if c["finish"] == "stop"}
        for key, decision in by_key(packet["checks"], "key").items():
            require(key in packets[str(app)], "Historical review outside selection")
            if decision.get("edition_check") == "published":
                require(
                    decision["verdict"] == "pass"
                    and decision["request"] in finished
                    and key not in decisions,
                    "Invalid final review receipt",
                )
                decisions[key] = app, decision
    topics = json.loads(sealed("topics.json", summary["topics_sha256"]))
    require(
        len(decisions) == seal["proposals"] and topics.keys() == decisions.keys(),
        "Incomplete historical decisions",
    )
    ordered = sorted(
        decisions, key=lambda k: (sha256(("funatlas-backfill-1/mask/" + k).encode()).digest(), k)
    )
    judgments = sealed("review.tsv", summary["judgments_sha256"])
    reviews = tsv(judgments)
    retained = set()
    for i, (key, review) in enumerate(zip(ordered, reviews, strict=True), 1):
        require(
            review["id"] == f"m{i:04d}" and review["decision"] in {"pass", "hold"},
            "Unmatched review",
        )
        if review["decision"] == "pass":
            retained.add(key)
    require(
        [r["note"]["key"] for r in rows] == [k for k in decisions if k in retained]
        and retained == data["screening"].keys()
        and not retained.intersection(known),
        "Repeated or unreviewed evidence",
    )
    until = datetime.fromisoformat(cutoff).timestamp()
    for row in rows:
        check_binding(row)
        app, note, source = row["app"], row["note"], row["source"]
        key = note["key"]
        screening = data["screening"][key]
        selected_app, decision = decisions[key]
        require(
            app == selected_app
            and source["game"] == f"g{app}"
            and source["key"] == f"g{app}-r{source['sha256'][:14]}"
            and source["channel"] == "review"
            and source["created"] <= source["updated"] <= until
            and note["topics"] == topics[key]
            and screening["stage"] == "backfill"
            and screening["sample"] == row["sample"]
            and screening["assistant_checks"] == ["backfill-review"]
            and screening["appraisal_disputed"] is decision["disputed"]
            and screening["appraisal_unsupported"] is decision["unsupported"]
            and screening["final_request_sha256"] == decision["request"],
            "Unbound historical review",
        )
    known.update(retained)
    return {"dataset": summary["update"], "reviews": len(rows), "games_with_additions": len(apps)}


def check(read, *, schemas=False, updates=False):
    version = json.loads(read("version.json"))
    audit = json.loads(read("audit/audit.json"))
    require(
        version["dataset"] == audit["revision"] and version["counts"] == audit["coverage"],
        "Wrong edition or coverage",
    )
    manifest = json.loads(checked(read, "field/manifest.json", version["dataset"]))
    games, index = catalog(read, manifest, audit, schemas=schemas)
    expected = field_index(read, manifest, audit, games)
    records, channels = {}, Counter()
    backlinks = {}
    for item in rows(read, "evidence", schemas=schemas):
        key, app = item["key"], item["app"]
        require(
            key not in records
            and index.get(key) == (app, item["kind"] == "lead")
            and games[app] == (item["game"], item["genre"]),
            "Evidence does not match the game index",
        )
        if key in expected:
            require(
                fingerprint(item) == expected.pop(key),
                f"Evidence differs from published ledger for {key}",
            )
        else:
            require(
                "screening" not in item
                and "wiki" not in item
                and item["source"] not in {"discussion", "wiki"},
                f"Unknown field observation {key}",
            )
        backlinks[key] = item["studies"]
        stance = (item.get("experience") or {}).get("stance")
        records[key] = app, item["source"], stance
        channels[item["source"]] += 1
    require(not expected and records.keys() == index.keys(), "Missing exported evidence")

    def links(table):
        if table == "contrasts":
            ledger, review = "views", "view-review.tsv"
            first, second = "positive", "negative"
            marker, markers = 2, ("positive", "negative")
        else:
            ledger, review = "timeline", "chronology-review.tsv"
            first, second = "change", "review"
            marker, markers = 1, ("announcement", "review")
        source = checked(read, f"field/{ledger}.jsonl", manifest[ledger + "_sha256"])
        retained = {}
        for row in audited_table(read, audit, review):
            if row["decision"] == "retain":
                pair = row[first], row[second]
                require(pair not in retained, f"Repeated {table} decision")
                retained[pair] = row["reason"]
        if table == "contrasts":
            check_readings(read, audit, retained)
        pairs = rows(read, table, schemas=schemas)
        seen = set()
        count = 0
        for pair, original in zip(pairs, source.splitlines(), strict=True):
            a, b = pair[first], pair[second]
            require(a in records and b in records and a != b, f"Unknown {table} record")
            reason = retained.pop((a, b), None)
            require(
                not seen.intersection((a, b))
                and records[a][0] == records[b][0]
                and (records[a][marker], records[b][marker]) == markers
                and reason is not None
                and pair.get("relation", reason) == reason
                and same_json(pair, json.loads(original)),
                f"Broken {table} link",
            )
            seen.update((a, b))
            count += 1
        require(not retained and count == manifest[ledger], f"Missing {table} links")
        return count

    studies = set()
    citations = defaultdict(list)
    for study in rows(read, "studies", schemas=schemas):
        keys = study["support"] + study["counter"]
        require(
            study["id"] not in studies
            and len(set(keys)) == len(keys)
            and set(keys) <= records.keys(),
            "Unknown or repeated study reference",
        )
        studies.add(study["id"])
        for key in keys:
            citations[key].append(study["id"])
    require(
        all(backlinks[key] == citations.get(key, []) for key in records),
        "Unmatched study backlinks",
    )
    totals = dict(
        catalog=len(games),
        anchors=len(records) - channels["store"],
        screened_units=channels["store"],
        steam_reviews=channels["review"],
        discussion_notes=channels["discussion"],
        changes=channels["announcement"],
        wiki_rules=channels["wiki"],
        paired_views=links("contrasts"),
        change_links=links("timeline"),
        studies=len(studies),
    )
    require(all(version["counts"][k] == n for k, n in totals.items()), "Export totals changed")
    result = {"dataset": version["dataset"], "schemas": schemas, "rows": totals}
    if updates:
        cutoff = manifest["cutoff"]
        parent = version["dataset"]
        known = set(records)
        result["optional"] = {}
        for path in ("supplement", "depth-round"):
            info = supplement(read, path, version["dataset"], parent, cutoff, games, known)
            result["optional"][path] = info
            parent = info["dataset"]
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--schemas", action="store_true", help="Also validate JSON with jsonschema")
    cli.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = cli.parse_args()
    result = check(archive_reader(args.root), schemas=args.schemas, updates=True)
    print(json.dumps(result, indent=2))
