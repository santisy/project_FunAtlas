"""Summarize local pytest XML files without publishing paths, hostnames, logs or secrets."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

from .meter import digest


def summarize(paths: list[Path]) -> dict[str, object]:
    cases: dict[tuple[str, str], str] = {}
    modules: Counter[str] = Counter()
    for path in paths:
        for test in ElementTree.parse(path).findall(".//testcase"):
            ident = test.attrib["classname"], test.attrib["name"]
            if ident in cases:
                raise ValueError(f"Repeated test {ident}.")
            states = [key for key in ("skipped", "error", "failure") if test.find(key) is not None]
            cases[ident] = states[0] if states else "passed"
            modules[ident[0]] += 1
    if not cases:
        raise ValueError("No tests in the supplied report.")
    return {
        "tests": len(cases),
        "outcomes": dict(Counter(cases.values())),
        "case_digest": digest(sorted((m, n, v) for (m, n), v in cases.items())),
        "modules": dict(sorted(modules.items())),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xml", type=Path, nargs="+")
    print(json.dumps(summarize(parser.parse_args().xml), indent=2))
