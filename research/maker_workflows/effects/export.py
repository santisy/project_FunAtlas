"""Export only published paraphrases, synthetic tasks, masked grades and numeric operators' counts."""

import argparse
import csv
import shutil
from pathlib import Path

from research.data_recovery import response_review
from research.data_recovery.claim_report import AUDITS
from research.evidence_loop.editions import HERE as ARCHIVE
from research.evidence_loop.meter import read

from . import attrition, design_review, evidence, render
from .panel import HERE, canonical, sha


def save(path, value):
    path.write_bytes(canonical(value) + b"\n")


def actions(dest):
    rows = []
    for wave in ("coverage", "depth"):
        _, _, approved, aliases, _ = response_review.frame(wave)
        masked = {k: v for v, k in aliases.items() if k in approved}
        support = attrition.read_table(AUDITS / f"personal-{wave}-votes.tsv")
        proposals = attrition.read_table(AUDITS / f"personal-{wave}-proposals.tsv")
        second = attrition.read_table(AUDITS / f"response-{wave}-votes.tsv")
        for uid, row in support.items():
            if proposals[uid]["verdict"] != "supported":
                continue
            category = second.get(masked.get(uid), {})
            rows.append(
                dict(
                    wave=wave,
                    group=proposals[uid]["stratum"],
                    **row,
                    later_a=category.get("a", ""),
                    later_b=category.get("b", ""),
                )
            )
    with dest.open("w", encoding="utf8", newline="") as file:
        writer = csv.DictWriter(
            file, delimiter="\t", lineterminator="\n", fieldnames=rows[0].keys()
        )
        writer.writeheader()
        writer.writerows(rows)


def export(root: Path, dest: Path):
    evidence.validate(root)
    dest.mkdir(mode=0o700, parents=True, exist_ok=True)
    payload = dest / "inputs"
    payload.mkdir(exist_ok=True)
    shutil.copyfile(root / "failed-panel.py", payload / "panel-before-fix.txt")
    for name in (
        "plans",
        "editions",
        "transfer-lists",
        "search",
        "seed",
        "consumer-seed",
        "handoff-seed",
        "edition-seed",
        "design-seed",
        "transfer-seed",
        "map-a",
        "map-b",
        "cold",
    ):
        shutil.copyfile(root / f"{name}.json", payload / f"{name}.json")
    for rel in read(HERE / "reader-digests.json"):
        source = (root / rel).parent
        target = payload / source.name
        target.mkdir(exist_ok=True)
        for f in ("panel.jsonl", Path(rel).name, "instruction.md"):
            if (source / f).is_file():
                shutil.copyfile(source / f, target / f)
    for name in ("results", "cases", "supply", "cold-score"):
        save(dest / f"{name}.json", read(root / f"{name}.json"))
    save(payload / "design-cases.json", render.design_cases())
    previous = ARCHIVE / "prospective"
    archive = payload / "prior"
    archive.mkdir(exist_ok=True)
    for pattern in (
        "design-[ab].tsv",
        "design-assignment.json",
        "design-panel.jsonl",
        "source-[012].tsv",
        "source-panel-[012].jsonl",
        "check.tsv",
        "check-panel.jsonl",
    ):
        for file in previous.glob(pattern):
            shutil.copyfile(file, archive / file.name)
    design_seed = read(root / "design-seed.json")
    mappings = read(ARCHIVE / "prospective/design-assignment.json")["cases"]
    for s in "ab":
        _, mp = design_review.deal(design_seed, s)
        save(
            payload / f"design-{s}/decode.json",
            {
                h: dict(question=q, options=[mappings[q][k] for k in slots])
                for h, (q, slots) in mp.items()
            },
        )
    actions(payload / "actions.tsv")
    shutil.copyfile(ARCHIVE / "development/passages.tsv", payload / "passages.tsv")
    for name in ("coverage", "depth"):
        data = read(AUDITS / f"personal-{name}-summary.json")
        save(
            payload / f"action-counts-{name}.json",
            {"count": data["count"], "strata": data["strata"]},
        )
    for name in ("test-run.log", "replay.log"):
        if (root / name).is_file():
            shutil.copyfile(root / name, dest / name)
    for layer in ("development", "prospective"):
        folder = ARCHIVE / layer
        save(payload / f"response-{layer}.json", evidence.answer_replay.archive(folder))
        for f in ("facts-a.tsv", "facts-b.tsv", "facts-assignment.json", "facts-panel.jsonl"):
            if (folder / f).is_file():
                shutil.copyfile(folder / f, payload / f"{layer}-{f}")
    source = dest / "source/research/maker_workflows"
    target = source / "effects"
    target.mkdir(parents=True, exist_ok=True)
    for file in HERE.iterdir():
        if file.suffix in {".py", ".js", ".html", ".md", ".json"} and file.is_file():
            shutil.copyfile(file, target / file.name)
    shutil.copyfile(HERE.parent / "development_cases.py", source / "development_cases.py")
    tests = dest / "source/tests/studio"
    tests.mkdir(parents=True, exist_ok=True)
    for file in Path("tests/studio").glob("test_effect_*.py"):
        shutil.copyfile(file, tests / file.name)
    shutil.copyfile(HERE / "verify.py", dest / "verify.py")
    (dest / "FunAtlas-Effect-Review.html").write_bytes(render.render(root))
    print("Exported", len(list(dest.rglob("*"))), "entries")


def manifest(dest: Path):
    all_files = sorted(p for p in dest.rglob("*") if p.is_file() and p != dest / "SHA256SUMS")
    (dest / "SHA256SUMS").write_text(
        "".join(f"{sha(f.read_bytes())}  {f.relative_to(dest)}\n" for f in all_files)
    )


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("root", type=Path)
    args.add_argument("dest", type=Path)
    cfg = args.parse_args()
    export(cfg.root, cfg.dest)
    manifest(cfg.dest)
