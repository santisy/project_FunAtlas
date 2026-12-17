"""Export approved notes, public answers and numerical outcomes, never operator source text."""

from collections import Counter

from funatlas.studio.snapshot import load

from . import (
    audit,
    confirmation_run,
    ledger,
    quick,
    seal,
    target_run,
    targets,
    transfer,
    transfer_plan,
)
from .cohort import ROOT, fingerprint, read, require


def get(stem):
    return read(ROOT / (stem + ".json"))


def label(items, authors=None):
    author = {n[0]: n for n in (authors or [])}
    return {
        q: dict(t, author=author.get(q[0], "later" if q.startswith("m") else "original"))
        for q, t in items.items()
    }


def task_sets():
    return dict(
        earlier=label(quick.population("prior")[1]),
        control=label(targets.trial(True), targets.GROUPS),
        open=label(confirmation_run.questions(review=True), seal.AUTHORS),
        makers=label(transfer_plan.tasks(review=True), transfer_plan.AUTHORS),
    )


def mark(rows, ids):
    result = {}
    for a, grades in rows.items():
        values = {}
        for q in ids:
            v = grades[q]
            pair = dict(left=v["left"], right=v["right"])
            require(
                all(v[k] == value for k, value in audit.scored(pair).items()),
                "Reading inconsistency",
            )
            values[q] = pair
        result[a] = values
    return result


def marked(population, tasks, path, arms, compare, *, kinds=None, prefix="", split=False):
    wanted = [q for q, t in tasks[population].items() if not kinds or t["kind"] in kinds]
    raw = get(path)
    entries = {a: {q: raw[a][prefix + q] for q in wanted} for a in arms}
    return dict(
        population=population,
        ids=sorted(wanted),
        compare=compare,
        split=split,
        marks=mark(entries, wanted),
    )


def primary(tasks):
    return dict(
        target_grade=marked("control", tasks, "targets/outcomes", "ASL", ["AL", "SL"]),
        maker=marked(
            "open",
            tasks,
            "private/prospective/client/review/metrics",
            "AERV",
            ["AE", "RV"],
            split=True,
        ),
        flash=marked(
            "open",
            tasks,
            "fresh/review/metrics",
            "ASBCDEL",
            ["A" + a for a in "SBCDEL"],
            split=True,
        ),
        contrasts=marked(
            "open", tasks, "private/contrast/review/metrics", "VH", ["VH"], kinds=["contrast"]
        ),
    )


def approved_note(pack, key):
    item = pack.notes[key]
    app = pack.apps[key]
    doc = pack.sources[item.source]
    require(doc.channel in ("review", "discussion"), "Unexpected source domain")
    return dict(
        game=pack.catalog[app].title,
        app=app,
        genre=pack.genres[app],
        statement=item.statement,
        limit=item.limit,
        document=doc.sha256,
        channel=doc.channel,
    )


def visible(pack, keys):
    return [
        dict(game=pack.catalog[pack.apps[k]].title, statement=pack.notes[k].statement) for k in keys
    ]


def rankings(name, needed):
    quick.before(name)
    prefix = "quick/" + name + "/"
    _, items, goals = quick.population(name)
    prior, panels, reply, call = (get(prefix + n) for n in ("prior", "panels", "mcp", "single"))
    result = {}
    for q in items:
        old = prior[q]
        r = reply[q]
        target = goals[q]
        keys = dict(A=old["A"], B=panels[q], K=r["keys"], L=old["L"])
        for label, values in keys.items():
            needed.update(values)
            expected = values.index(target) + 1 if target in values else None
            require(expected == r["ranks"]["quick" if label == "K" else label], "Rank changed")
        needed.add(target)
        result[q] = dict(
            target=target,
            **keys,
            selected=r["selected"],
            receipts=dict(
                quick=call[q]["digest"],
                **{key: old[key]["digest"] for key in ("intent", "plan", "pick")},
            ),
        )
    return result


def target_answers(needed):
    answers = get("targets/answers")
    windows = get("targets/windows")
    result = {}
    for a, rows in answers.items():
        out = {}
        for q, d in rows.items():
            needed.update(windows[a][q])
            out[q] = dict(
                keys=d["keys"],
                window=windows[a][q],
                note=d["draft"]["missing"] if d["draft"] else None,
            )
        result[a] = out
    return result


def observations(pack, needed):
    # Only A and E are the public treatments. Resolve their original selection against the
    # exact released notes in the saved public windows before allowing any client commentary.
    selected = get("private/prospective/client/selected")
    outputs = get("private/prospective/client/visible")
    windows = get("fresh/windows")
    published = {}
    for arm in ("A", "E"):
        published[arm] = {}
        for q, nums in selected[arm].items():
            window = windows[arm][q]
            keys = [window[int(x) - 1] for x in nums]
            needed.update(window)
            out = outputs[arm][q]
            require(out is not None or not nums, "Missing output")
            if out:
                require(visible(pack, keys) == out["observations"], "Unapproved account")
            published[arm][q] = dict(
                keys=keys,
                window=window,
                **{k: out[k] if out else None for k in ("missing", "hypothesis", "test")},
            )
    return published


def design_answers(pack, needed):
    source = get("transfer/sources")
    proposals = get("transfer/clients/proposals")
    checked = get("transfer/checked")
    result = {}
    for q, sources in source.items():
        result[q] = {}
        for arm, row in sources.items():
            keys = checked[q][arm]
            out = proposals[arm][q]
            require(
                visible(pack, keys) == [row["records"][i - 1] for i in out["cite"]],
                "Changed consultation",
            )
            needed.update(keys)
            result[q][arm] = dict(
                keys=keys,
                rows=out["cite"],
                link=out["link"],
                proposal=out["proposal"],
                test=out["test"],
                characters=sum(len(r["statement"]) for r in row["records"]),
            )
    return result


def contrast():
    fit = "private/contrast/fit/"
    x = [get(fit + k + "-read") for k in ("one", "two")]
    tests = get(fit + "metrics")
    result = {}
    for a, records in tests.items():
        result[a] = {}
        for q, t in records.items():
            pair = [v[a].get(q, dict(exact=0, split=False)) for v in x]
            values = [[r["exact"], r["split"]] for r in pair]
            require(
                t["exact"] == min(v[0] for v in values) and t["split"] == all(v[1] for v in values),
                "Support disagreement",
            )
            result[a][q] = values
    # The only released archive fields are counts, task codes, language presence and ratings.
    prov = {}
    data = get("private/contrast/windows")
    for q, selected in get("private/contrast/maker/resolved").items():
        row = data[q]
        prov[q] = dict(
            zh=sum(r["language"] == "schinese" for r in selected),
            new=sum(r["center"] not in row["origins"]["prior"][:8] for r in selected),
            context=sum(len(row["context"][r["center"]]) > 1 for r in selected),
        )
    return result, prov


def archive_membership():
    locations = get("private/alternative/paths")
    require(set(locations) == {"all", "direct", "useful"}, "Unexpected provenance format")
    result = {}
    for metric, details in locations.items():
        usage = {k: details[k] for k in ("questions", "opportunities_among_30")}
        for k in ("distinct", "pairs"):
            usage[k] = {
                key: n
                for key, n in details[k].items()
                if key
                in {
                    "untraced",
                    "queue_pending",
                    "queue_overlap",
                    "queue_prioritize",
                    "queue_retain",
                    "queue_disjoint",
                    "queue_defer",
                    "published_overlap",
                    "published_same",
                    "published_elsewhere",
                    "older_draw_prefix",
                    "older_other_prefix",
                }
            }
            require(
                usage[k] == details[k] and all(type(n) is int for n in usage[k].values()),
                "Unexpected trace",
            )
        result[metric] = usage
    for name in ("alternative", "context"):
        for arm, entries in get("private/" + name + "/report").items():
            require(
                arm in ("lexical", "dense", "expanded", "varied", "expanded_context"),
                "Unknown search",
            )
            result[arm] = {
                q: {k: bool(rec[k]) for k in ("direct", "useful")} for q, rec in entries.items()
            }
    return result


def reasons(marks):
    from .transfer_clients import read_table

    output = {
        a: {q: {r: dict(advice=None, evidence=None) for r in pair} for q, pair in group.items()}
        for a, group in marks.items()
    }
    for study, dims in (
        ("advice", ["legal", "behavior", "test"]),
        ("evidence", ["contributions", "flag"]),
    ):
        for reader in ("one", "two"):
            for n in (0, 1):
                stem = f"transfer/{study}/{reader}{n}"
                keys = get(stem + "-ids")
                path = ROOT / stem / "grades.tsv"
                for row in read_table(path, ["id", *dims, "reason"], keys):
                    q, arms = keys[row["id"]]
                    for a in arms:
                        require(
                            all(int(row[d]) == marks[a][q][reader][d] for d in dims),
                            "Rating mismatch",
                        )
                        output[a][q][reader][study] = row["reason"]
    return output


def proposals(data, pack):
    from . import challenge_study

    challenge_study.verify()
    src = get("challenge/source")
    changes = get("challenge/changes")
    receipts = get("challenge/verified")
    windows = {}
    for q, record in src.items():
        windows[q] = {}
        for a in "UCAD":
            pool = record[a]["keys"]
            require(visible(pack, pool) == record[a]["records"], "Invalid evidence population")
            windows[q][a] = pool
            data["notes"].update({k: approved_note(pack, k) for k in pool})
            change = changes[a][q]
            keys = [pool[i - 1] for i in change["cite"]]
            if a in "AD":
                require(receipts[q][a]["keys"] == keys, "Unverified review")
            change["keys"] = keys
        require(
            record["request"]["draft"] == {k: changes["U"][q][k] for k in ("proposal", "test")},
            "Draft drift",
        )
    ratings = get("challenge/ratings")
    require(audit.preference(ratings) == get("challenge/preferences"), "Consensus drift")
    data["reviews"] = dict(
        ratings=ratings,
        windows=windows,
        changes=changes,
        critique=get("challenge/focus/reviews"),
        contacts={
            q: dict(reference=rec["D"]["identity"], resolved=receipts[q]["D"]["receipt"])
            for q, rec in src.items()
        },
    )
    data["timing"]["reviews"] = get("challenge/ms")
    data["locks"]["review"] = fingerprint(get("challenge/lock"))


def materialize(*, interim=False):
    target_run.check()
    transfer.check()
    receipts = list(ledger.tapes())
    usage = ledger.reconcile(receipts)
    require(usage == get("release/usage") and receipts == get("release/receipts"), "New costs")
    tasks = task_sets()
    pack = load().pack
    needed = set()
    ranking = dict(earlier=rankings("prior", needed), control=rankings("replication", needed))
    fit, recovered = contrast()
    records = observations(pack, needed)
    design = design_answers(pack, needed)
    writer = target_answers(needed)
    notes = {k: approved_note(pack, k) for k in sorted(needed)}
    for c in (ranking["control"], ranking["earlier"]):
        for v in c.values():
            for label in ("B", "K"):
                require(
                    len(v[label]) == len({notes[k]["document"] for k in v[label]}),
                    "Repeated source",
                )
    manifest = seal.verify()
    scopes = Counter(pack.sources[n.source].channel for n in pack.notes.values())
    leads = len(set(pack.apps) - set(pack.notes))
    require(len(pack.notes) + leads == len(pack.apps), "Catalog count mismatch")
    data = dict(
        edition=manifest["edition"],
        corpus=dict(
            games=len(pack.catalog),
            titles=len(set(pack.apps.values())),
            records=len(pack.notes),
            store_leads=leads,
            searchable=len(pack.apps),
            by_channel=dict(scopes),
        ),
        usage=usage,
        receipts=receipts,
        locks=dict(
            open=fingerprint(manifest),
            controls=fingerprint(get("targets/lock")),
            design=fingerprint(get("transfer/lock")),
            quick=fingerprint(get("quick/method-panel")),
        ),
        tasks=tasks,
        notes=notes,
        ranking=ranking,
        target_writer=writer,
        readers=primary(tasks),
        public_maker=records,
        selection=get("fresh/flow"),
        by_lane=get("targets/positions"),
        contrast_fit=fit,
        contrast_provenance=recovered,
        screening=archive_membership(),
        designs=design,
        timing=dict(
            earlier=get("quick/prior/ms"),
            control=get("quick/replication/ms"),
            panels=get("panel/pilot/ms"),
            desk=get("desk/timing"),
            design=get("transfer/latency"),
        ),
    )
    secondary(data, tasks, interim)
    scores = audit.assess(data)
    require(
        scores["target_answer"]["overall"]["counts"] == get("targets/summary")["overall"],
        "Outcome drift",
    )
    for name, subdir in (("maker", "private/prospective/client"), ("flash", "fresh")):
        for family, stats in get(subdir + "/review/summary").items():
            require(scores[name][family]["counts"] == stats["counts"], "Primary results drift")
    for study, folder in (("design", "transfer"), ("revised", "transfer/revision")):
        require(
            scores[study]["overall"]["counts"] == get(folder + "/summary")["counts"],
            "Proposal score drift",
        )
    return data, scores


def secondary(data, tasks, interim):
    readers = data["readers"]
    readers["control_caveats"] = marked(
        "control", tasks, "exact/metrics", "ALNK", ["LN", "AK", "LK"], prefix="t"
    )
    readers["open_caveats"] = marked(
        "open", tasks, "exact/metrics", "ALN", ["LN"], kinds=["action", "reaction"], prefix="f"
    )
    data["design"] = get("transfer/readings")
    data["revised"] = get("transfer/revision/readings")
    data["reasons"] = reasons(data["design"])
    latest = get("transfer/revision/latest")
    data["edits"] = {
        q: dict(arm=a, **latest[a][q]) for q, a in get("transfer/revision/delta").items()
    }
    if interim:
        return
    readers["panel"] = marked(
        "open", tasks, "panel/pilot/review/metrics", "AEP", ["AP", "EP"], split=True
    )
    for kind, arms in (("public", "PQ"), ("private", "RH")):
        readers["matched_" + kind] = marked(
            "makers",
            tasks,
            f"private/paired/{kind}/review/metrics",
            arms,
            [arms],
            kinds=["personal", "compare"],
        )
    data["volume"] = {
        k: get(f"private/paired/{k}/review/summary")["volume"] for k in ("private", "public")
    }
    data["locks"]["matched"] = fingerprint(get("private/paired/seal"))
    data["matched_language"] = get("private/paired/language")
    data["timing"]["matched"] = get("private/paired/open-ms")
    data["wide_picks"] = {
        q: [int(n) for n in rows] for q, rows in get("panel/pilot/writer/selected").items()
    }
    data["wide_answers"] = get("panel/pilot/writer/observed")
    data["wide_answers"]["e24"] = None
    data["matched_answers"] = get("private/paired/public/visible")
    data["matched_keys"] = get("private/paired/verified")
    pack = load().pack
    for k in ("P", "Q"):
        for q, keys in data["matched_keys"][k].items():
            ans = data["matched_answers"][k][q]
            require(
                visible(pack, keys) == (ans["observations"] if ans else []),
                "Changed visible report",
            )
            data["notes"].update({s: approved_note(pack, s) for s in keys})
    proposals(data, pack)
    data["wide_keys"] = {}
    for q, entry in get("panel/pilot/checks").items():
        keys = entry["keys"] if q != "e24" else []
        ans = data["wide_answers"][q]
        require(visible(pack, keys) == (ans["observations"] if ans else []), "Changed wider report")
        data["wide_keys"][q] = keys
        data["notes"].update({s: approved_note(pack, s) for s in keys})


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--interim", action="store_true")
    cfg = p.parse_args()
    data, scores = materialize(interim=cfg.interim)
    if not cfg.interim:
        from .cohort import immutable

        immutable(ROOT / "published/evidence.json", data)
        immutable(ROOT / "published/scores.json", scores)
    print(data["corpus"], "verified notes", len(data["notes"]))
    print(data["locks"])
    print([(k, v["overall"]["counts"]) for k, v in scores.items()])
