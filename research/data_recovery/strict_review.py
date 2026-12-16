"""Read every ungraded positive using post-selection aliases and previously unread controls."""

import argparse
import hmac
import re
import secrets
from pathlib import Path

from research.label_recovery.panel import check
from scripts.studio.field.decision_ledger import decode

from . import audit_table, public_audit, review_census, single_audit, single_screen, work
from .claim_report import AUDITS
from .decision_pass import PRIVATE
from .inventory import resolve
from .queue import file_hash
from .receipts import canonical, digest, private_root

PLAN = Path(__file__).with_name("strict-plan.md")


def paths(wave):
    check(wave in single_screen.WAVES, "Unknown production wave")
    return tuple(AUDITS / f"strict-{wave}-{n}" for n in ("packets.json", "votes.tsv", "audit.json"))


def material(wave, write):
    private_root(PRIVATE)
    path = PRIVATE / f"strict-{wave}.salt"
    work.check_file(path)
    if write and not path.exists():
        with path.open("xb") as f:
            path.chmod(0o600)
            f.write(secrets.token_bytes(32))
    salt = path.read_bytes()
    check(len(salt) == 32 and not path.stat().st_mode & 0o077, "Invalid blinding salt")
    return salt


def membership(wave, entries, prior, salt):
    """Return alias to original ID. No ID in this population has a previous vote."""
    check(len(salt) == 32 and prior.keys() <= entries.keys(), "Missing prior proposals or salt")

    def rank(what, key):
        return digest(f"FunAtlas/strict/v1/{wave}/{what}/{key}".encode()), key

    pending = entries.keys() - prior.keys()
    approvals = [key for key in pending if entries[key]["group"] == "passed"]
    held = [key for key in pending if entries[key]["group"] == "held"]
    check(len(approvals) + len(held) == len(pending), "Invalid approval status")
    controls = sorted(held, key=lambda key: rank("control", key))[: len(approvals) // 8]
    aliases = {
        hmac.digest(salt, f"{wave}/{key}".encode(), "sha256").hex()[:16]: key
        for key in approvals + controls
    }
    check(
        len(aliases) == len(approvals) + len(controls) and aliases.keys().isdisjoint(entries),
        "Repeated or revealing alias",
    )
    order = sorted(aliases, key=lambda key: rank("deal", key))
    n = (len(order) + 239) // 240
    packets = {f"strict-{wave}-{i + 1}": order[i::n] for i in range(n)}
    return aliases, packets


def frame(wave, salt):
    _, approved, prior = single_audit.public(wave)
    table, seal, _, _ = single_audit.paths(wave)
    rows = public_audit.table(table, decode(seal.read_bytes())["proposals"], single_audit.HEAD)
    aliases, packets = membership(wave, rows, prior, salt)
    return approved, prior, aliases, packets


def proof(wave, salt, exports):
    return dict(
        wave=wave,
        method=file_hash(Path(__file__)),
        plan=file_hash(PLAN),
        rubric=file_hash(PLAN.parent / "rubrics/reviews.md"),
        original=file_hash(single_audit.paths(wave)[3]),
        salt_commitment=digest(salt),
        packets=exports,
    )


def results(wave, salt, grades, hashes):
    """Strictly bind aliases and votes to ordered packets and the original accepted universe."""
    approved, prior, aliases, packets = frame(wave, salt)
    draw = paths(wave)[0]
    sealed = decode(draw.read_bytes())
    exports = sealed["packets"]
    check(
        draw.read_bytes() == canonical(proof(wave, salt, exports)) + b"\n"
        and packets.keys() == exports.keys()
        and all(
            set(v) == {"count", "packet"}
            and type(v["count"]) is int
            and len(packets[name]) == v["count"]
            and re.fullmatch("[0-9a-f]{64}", v["packet"])
            for name, v in exports.items()
        )
        and hashes.keys() == {f"{key}-{suffix}" for key in packets for suffix in ("a", "b")}
        and all(re.fullmatch("[0-9a-f]{64}", h) for h in hashes.values()),
        "Unbound draw, packets or readers",
    )
    votes = {
        k: public_audit.score_pair(v)
        for k, v in public_audit.parse_table(grades, single_audit.VOTE).items()
    }
    check(votes.keys() == aliases.keys(), "Missing or unexpected paired grade")
    fresh = {aliases[k]: v for k, v in votes.items()}
    combined = combine(approved, prior, fresh)
    groups = {}
    for name, keys in (
        ("additional", fresh.keys() & approved.keys()),
        ("held", fresh.keys() - approved.keys()),
        ("combined", approved.keys()),
    ):
        if keys:
            groups[name] = audit_table.by_group(keys, combined if name == "combined" else fresh)
    summary = dict(
        draw=file_hash(draw), ratings=digest(grades), readers=hashes, salt=salt.hex(), groups=groups
    )
    return summary, approved, combined


def combine(approved, prior, fresh):
    check(
        prior.keys().isdisjoint(fresh) and approved.keys() <= (prior.keys() | fresh.keys()),
        "Regraded or missing approval",
    )
    return {key: prior[key] if key in prior else fresh[key] for key in approved}


def public(wave):
    _, table, report = paths(wave)
    prior = decode(report.read_bytes())
    result = results(wave, bytes.fromhex(prior["salt"]), table.read_bytes(), prior["readers"])
    check(report.read_bytes() == canonical(result[0]) + b"\n", "Different paired results")
    return result


def run(wave, *, packets=False, write=False):
    draw, table, report = paths(wave)
    salt = material(wave, packets and write)
    _, _, aliases, groups = frame(wave, salt)
    pairs, _ = single_audit.run(wave)
    inverse = {k: v for v, k in aliases.items()}
    cases = {}
    for ref, r in pairs:
        uid = single_audit.mask(wave, ref["item"])
        if uid in inverse:
            key = inverse[uid]
            check(key not in cases and ref["route"] == "prioritize", "Duplicate or invalid source")
            cases[key] = dict(id=key, passage=resolve(ref)["passage"], **r["proposal"])
    samples, exports = review_census.prepare(groups, cases, write=write and packets)
    review_census.freeze(draw, canonical(proof(wave, salt, exports)) + b"\n", write and packets)
    if packets:
        print(wave, len(samples), len(cases))
        return
    raw, _, hashes = review_census.grade(samples)
    summary, _, _ = results(wave, salt, raw, hashes)
    review_census.freeze(table, raw, write)
    review_census.freeze(report, canonical(summary) + b"\n", write)
    check(public(wave)[0] == summary, "Paired readings changed")
    print(wave, {k: v["all_three"]["both_yes"] for k, v in summary["groups"].items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wave", choices=single_screen.WAVES)
    parser.add_argument("--packets", action="store_true")
    parser.add_argument("--write", action="store_true")
    run(**vars(parser.parse_args()))
