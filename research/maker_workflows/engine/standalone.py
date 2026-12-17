"""Verify the archive, paired decisions and tariff with only the Python standard library."""

import json
import re
import runpy
from collections import Counter
from hashlib import file_digest, sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(".cache/work/engine")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def verify_manifest(index):
    seen = set()
    base = index.parent.resolve()
    for row in index.read_text(encoding="utf8").splitlines():
        digest, item = row.split("  ", 1)
        path = base / item
        require(
            re.fullmatch("[0-9a-f]{64}", digest)
            and not Path(item).is_absolute()
            and path == path.resolve()
            and path.is_relative_to(base)
            and path.is_file()
            and path not in seen,
            "Invalid file entry",
        )
        with path.open("rb") as f:
            require(digest == file_digest(f, "sha256").hexdigest(), f"Changed file {item}")
        seen.add(path)
    require(
        seen
        and all(
            f in seen for f in (HERE / "grades.py", HERE / "results.json", HERE / "decisions.py")
        ),
        "Missing release files",
    )
    return len(seen)


def receipts(root, report):
    expected = report["finance"]
    counts = Counter()
    end = Counter()
    files = {}
    prompt = cached = generated = 0
    for path in root.rglob("*.json"):
        raw = path.read_bytes()
        item = json.loads(raw)["reply"]
        require(
            item["model"] == expected["model"] and item["fingerprint"] == expected["fingerprint"],
            "Different deployment",
        )
        rel = path.relative_to(root)
        files[rel.as_posix()] = sha256(raw).hexdigest()
        usage = item["usage"]
        p = usage["prompt_tokens"]
        c = usage["prompt_cache_hit_tokens"]
        g = usage["completion_tokens"]
        require(all(type(v) is int for v in (p, c, g)) and 0 <= c <= p and g >= 0, "Bad usage")
        prompt += p
        cached += c
        generated += g
        end[item["finish"]] += 1
        counts[rel.parts[0]] += 1
    # Use integer tariff units. One yuan equals 100 million units here.
    units = (prompt - cached) * 200 + cached * 4 + generated * 800
    charge = dict(
        prompt_tokens=prompt,
        cached_tokens=cached,
        output_tokens=generated,
        peak_units=units,
        calls=len(files),
        finish=dict(end),
    )
    require(
        charge == expected["total"]
        and expected["units_per_cny"] == 100_000_000
        and units <= expected["cap_units"] == 500_000_000,
        "Cost mismatch",
    )
    require(counts == {k: v["calls"] for k, v in expected["by_study"].items()}, "Study totals")
    stream = json.dumps(files, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    require(
        sha256(stream.encode()).hexdigest() == expected["receipts_sha256"], "Receipt hash mismatch"
    )
    return len(files), units


def main():
    print("Files checked", verify_manifest(Path("SHA256SUMS")))
    report = json.loads((HERE / "results.json").read_bytes())
    panels = runpy.run_path(str(HERE / "grades.py"))["evaluate"]()
    canonical = json.loads(json.dumps(panels))
    require(canonical == report["panels"], "Paired results disagree")
    gates = runpy.run_path(str(HERE / "decisions.py"))["evaluate"](panels)
    require(gates == report["gates"], "Decision differs")
    print(
        "Panels",
        len(panels),
        "cases",
        sum(r["n"] for r in panels.values()),
        "distinct within panel",
        sum(r["distinct"] for r in panels.values()),
    )
    for name, gate in gates.items():
        print(
            name,
            "passed" if gate["passed"] else "held",
            *[k for k, v in gate["checks"].items() if not v],
        )
    n, units = receipts(ROOT / "calls", report)
    print(f"Receipts {n}, estimated peak cost CNY {units / 100_000_000:.8f}")


if __name__ == "__main__":
    main()
