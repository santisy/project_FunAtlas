"""The second cutoff comparison uses only public aggregates and paired masked ratings."""

import shutil
from pathlib import Path

import pytest

from research.data_recovery import index_report as trial
from research.data_recovery.queue import file_hash
from research.data_recovery.receipts import canonical, digest


def test_checked_in_report_replays_without_private_inputs(monkeypatch):
    original = Path.open

    def public_only(path, *args, **kwargs):
        assert ".cache" not in path.parts and "private" not in path.parts
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", public_only)
    page = trial.report()
    assert "| Development | 0–10 | 5,632 | 459 | 784 | 325 | 5.8% |" in page
    assert "193/200 · 96.5% (93.0–98.3)" in page
    assert "191/200 · 95.5% (91.7–97.6)" in page
    assert "174/200 · 87.0% (81.6–91.0)" in page
    assert "21/40 · 52.5% (37.5–67.1)" in page
    assert "2/5 · 40.0% (11.8–76.9)" in page
    assert "41/51 · 80.4% (67.5–89.0)" in page
    assert "26 of 200" in page and "split on 10" in page
    rows = (trial.AUDITS / "index-development-ratings.tsv").read_text().splitlines()[1:]
    assert all(row.split("\t")[0] not in page for row in rows)


@pytest.mark.parametrize(
    ("n", "core", "full", "verdict"),
    [(80, 72, 68, "met"), (79, 79, 79, "missed"), (80, 71, 68, "missed"), (80, 72, 67, "missed")],
)
def test_gate_uses_only_confirmation_extras(n, core, full, verdict):
    scores = {
        "supported_and_useful": dict(n=n, both_yes=core),
        "all_three": dict(n=n, both_yes=full),
    }
    assert f"Confirmation {verdict}" in trial.gate({"scores": {"passed": scores}})
    assert "pending" in trial.gate(None)


@pytest.fixture
def confirmation(tmp_path, monkeypatch):
    """Use development votes with synthetic IDs and block digests solely to exercise replay."""
    files = {}
    for suffix in trial.FILES:
        name = "index-development" + suffix
        shutil.copyfile(trial.AUDITS / name, tmp_path / name)
        files[suffix] = tmp_path / ("index-confirmation" + suffix)
        shutil.copyfile(trial.AUDITS / name, files[suffix])
    monkeypatch.setattr(trial, "AUDITS", tmp_path)
    monkeypatch.setattr(trial, "REPORT", tmp_path / "report.md")
    for suffix in ("-ratings.tsv", "-strata.tsv"):
        header, *rows = files[suffix].read_text().splitlines()
        rows = sorted(digest(line[:16].encode())[:16] + line[16:] for line in rows)
        files[suffix].write_text("\n".join([header, *rows]) + "\n")
    source = trial.read_json(files["-sources.json"])
    source.update(range=[27, 8], trace=digest(b"trace"))
    source["summary"]["screened"] = 4096
    source["input"].update(
        rows=4096,
        files={f"priority/result-{i:05d}.jsonl": digest(str(i).encode()) for i in range(27, 35)},
    )
    before = source["input"]["outcome"]
    before = {k: before[k] for k in (*trial.OBJECTIONS, "supported")}
    source["input"]["outcome"] = dict(before, skipped=4096 - sum(before.values()))
    sample = trial.read_json(files[".json"])
    sample.update(packet=digest(b"packet"), mapping=digest(b"mapping"))
    result = trial.read_json(files["-results.json"])
    result["sha256"].update(a=digest(b"a"), b=digest(b"b"))
    strata = trial.read_json(files["-strata.json"])

    def reseal():
        files["-sources.json"].write_bytes(canonical(source) + b"\n")
        sample["parents"] = {"index-confirmation-sources.json": file_hash(files["-sources.json"])}
        files[".json"].write_bytes(canonical(sample) + b"\n")
        result["sha256"].update(
            packet_seal=file_hash(files[".json"]), ratings=file_hash(files["-ratings.tsv"])
        )
        files["-results.json"].write_bytes(canonical(result) + b"\n")
        strata.update(
            grades=file_hash(files["-results.json"]), strata=file_hash(files["-strata.tsv"])
        )
        files["-strata.json"].write_bytes(canonical(strata) + b"\n")

    reseal()
    return files, source, result, strata, reseal


def test_complete_confirmation_is_separate_and_partial_audit_cannot_change_report(confirmation):
    files, *_ = confirmation
    text = trial.report(write=True)
    assert "Confirmation met the registered requirements" in text
    assert "| Confirmation | 27–34 | 4,096 |" in text
    assert text.count("174/200 · 87.0%") == 2
    assert trial.report() == text
    files["-strata.tsv"].unlink()
    with pytest.raises(ValueError, match="Incomplete audit"):
        trial.report(write=True)
    assert trial.REPORT.read_text() == text


@pytest.mark.parametrize("overlap", ["masks", "files"])
def test_resealed_repeated_evidence_cannot_count_as_confirmation(confirmation, overlap):
    files, source, _, _, reseal = confirmation
    if overlap == "masks":
        for suffix in ("-ratings.tsv", "-strata.tsv"):
            shutil.copyfile(trial.AUDITS / ("index-development" + suffix), files[suffix])
    else:
        dev = trial.read_json(trial.AUDITS / "index-development-sources.json")
        source["input"]["files"]["priority/result-00027.jsonl"] = next(
            iter(dev["input"]["files"].values())
        )
    reseal()
    with pytest.raises(ValueError, match="across frames"):
        trial.report(write=True)
    assert not trial.REPORT.exists()


@pytest.mark.parametrize("suffix", trial.FILES)
def test_every_file_is_bound(confirmation, suffix):
    files, *_ = confirmation
    path: Path = files[suffix]
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError):
        trial.panel("confirmation")


@pytest.mark.parametrize(
    "change",
    [
        "range",
        "block",
        "protocol",
        "scope",
        "workflow",
        "method",
        "continued",
        "control",
        "extra",
        "outcomes",
        "margin",
        "small_pool",
        "grade",
        "qualified",
        "interval",
        "membership",
        "vote",
        "pool",
        "objection",
        "boolean",
    ],
)
def test_resealed_inconsistencies_are_rejected(confirmation, change):
    files, source, result, strata, reseal = confirmation
    if change == "range":
        source["range"] = [26, 8]
    elif change == "block":
        blocks = source["input"]["files"]
        blocks["priority/result-00026.jsonl"] = blocks.pop("priority/result-00027.jsonl")
    elif change in {"protocol", "scope", "workflow"}:
        source[change] = "a" * 64
    elif change == "method":
        source["input"]["method"]["policy"] = "a" * 64
    elif change in {"continued", "control", "extra"}:
        source["summary"][change] += 1
    elif change == "outcomes":
        source["outcome"]["reread-mode"] -= 1
        source["outcome"]["reread-topic"] += 1
    elif change == "margin":
        result["groups"]["english"]["passed"] -= 1
    elif change == "small_pool":
        result["groups"]["extension"]["passed"] -= 20
        result["groups"]["fresh"]["passed"] += 20
    elif change == "grade":
        result["agreement"]["held"]["support"]["both_yes"] += 1
    elif change == "qualified":
        result["qualified"] = False
    elif change == "interval":
        strata["groups"]["passed-recover"]["all_three"]["both_interval95"] = [0, 1]
    elif change == "boolean":
        result["agreement"]["held"]["all_three"]["primary_only"] = True
    elif change == "vote":
        path = files["-ratings.tsv"]
        path.write_text(path.read_text().replace("\t1\t", "\t2\t", 1))
    else:
        before, after = {
            "membership": ("\tpassed\t", "\theld\t"),
            "pool": ("\tfresh\t", "\trecover\t"),
            "objection": ("low-mode", "low-other"),
        }[change]
        path = files["-strata.tsv"]
        path.write_text(path.read_text().replace(before, after, 1))
    reseal()
    with pytest.raises(ValueError):
        trial.panel("confirmation")
