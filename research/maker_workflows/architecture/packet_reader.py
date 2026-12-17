"""Minimal stdlib-only packet reader, executed in its own namespace."""

import json
import os
import re
import sys
from pathlib import Path


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def grams(t):
    tokens = re.findall("[a-z0-9]+", t.lower())
    return {tuple(tokens[i : i + 4]) for i in range(len(tokens) - 3)}


def local_checks(spec, r, values, seen):
    if "first" in values and "phrase" in values:
        lead = values["first"]
        other = values["second"]
        require(lead != "-" and lead in r["question"], "first must be verbatim")
        require(
            (other == "-") == (values["alternate"] == "-") == (values["mode"] == "account"),
            "need count",
        )
        if other != "-":
            require(other in r["question"], "second must be verbatim")
        require(values["phrase"] != "-", "missing alternate search")
    elif "one" in values and "question" in values:
        if list(values.values()) == ["-"] * 3:
            return
        require(
            values["question"] != "-" and values["one"] != values["two"], "two different records"
        )
        for k in (values["one"], values["two"]):
            require(k in r["sources"] and k not in seen, "unknown or repeated source")
            require(not (grams(values["question"]) & grams(r["sources"][k])), "four-word copy")
            seen.add(k)
    elif "question" in values:
        require(values["question"] != "-", "missing request")
    if "citations" in values:
        ids = [x for x in values["citations"].split(",") if x != "-"]
        require(
            len(set(ids)) == len(ids) and all(i in r["reports"] for i in ids),
            "citation outside this packet",
        )
        require(bool(ids) == (values["basis"] != "-"), "supply basis only with citations")
        require(values["response"] != "-", "missing answer")
    if "summary" in values:
        require(
            (values["summary"] == "X") == (r["summary"] is None),
            "check whether a summary is supplied",
        )
    if "rank" in values:
        ids = sorted(r["options"])
        for field in ("rank", "legal", "test"):
            require(len(values[field]) == len(ids), "exactly one mark per option in " + field)
        digits = {int(x) for x in values["rank"]}
        require(digits == set(range(1, max(digits) + 1)), "use consecutive tiers starting at one")
    if "support" in values and values["error"] == "1":
        require(values["support"] == "N", "an unsupported assertion is N")


def validate(job, body):
    ids = [x["id"] for x in job["items"]]
    rows = {}
    seen = set()
    item = {x["id"]: x for x in job["items"]}
    for line in body.splitlines():
        cells = [x.strip() for x in line.split("|")]
        if cells == [""]:
            continue
        code = cells[0]
        require(code in ids and code not in rows, "Unknown or duplicate row " + code[:10])
        spec = job["format"]
        require(len(cells) == len(spec) + 1, code + " column count")
        values = {}
        for rules, cell in zip(spec, cells[1:], strict=True):
            field = rules["name"]
            msg = f"{code} {field} "
            require(
                cell and len(cell) <= rules.get("chars", 1200) and cell.isprintable(),
                msg + "characters",
            )
            if "pattern" in rules:
                require(re.fullmatch(rules["pattern"], cell), msg + "invalid format")
            if "words" in rules and cell != "-":
                lo, hi = rules["words"]
                require(lo <= len(cell.split()) <= hi, msg + "words " + str(len(cell.split())))
            values[field] = cell
        try:
            local_checks(spec, item[code], values, seen)
        except ValueError as e:
            raise ValueError(f"{code} {e}") from e
        rows[code] = values
    require(set(rows) == set(ids), "Missing IDs " + str(sorted(set(ids) - set(rows))[:10]))
    return rows


def main():
    job = json.loads(Path("/in/job.json").read_bytes())
    cmd = sys.argv[1:]
    if cmd == ["brief"]:
        print(job["brief"])
        print(
            f"Rows {len(job['items'])}. Output without header. Separate fields with vertical bars in this order."
        )
        print("|".join(["id"] + [r["name"] for r in job["format"]]))
    elif cmd[0] == "show" and len(cmd) == 3 and all(i.isdecimal() for i in cmd[1:]):
        a, b = map(int, cmd[1:])
        require(1 <= a <= b <= len(job["items"]), "Use 1-based inclusive row numbers")
        for r in job["items"][a - 1 : b]:
            print(json.dumps(r, ensure_ascii=False))
    elif cmd == ["submit"]:
        print(json.dumps(validate(job, sys.stdin.read()), ensure_ascii=False, sort_keys=True))
    elif cmd == ["isolation"]:
        require(
            not Path("/home").exists() and not Path("/root").exists() and not Path("/run").exists(),
            "Unexpected mount",
        )
        require(not set(os.environ) - {"HOME", "LC_ALL", "PATH", "PWD"}, "Unexpected environment")
        require(set(Path("/in").iterdir()) == {Path("/in/job.json")}, "Unexpected input")
        print(
            "Single mount, clean environment, no home. Interfaces",
            sorted(
                x.split(":")[0].strip() for x in Path("/proc/net/dev").read_text().splitlines()[2:]
            ),
        )
    else:
        raise ValueError("Unknown command")


if __name__ == "__main__":
    try:
        main()
    except ValueError as exc:
        sys.exit(str(exc))
