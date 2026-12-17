"""Report input delivery counts and argument boundaries. Do not print private prompts or scores."""

from collections import Counter

from funatlas.studio import snapshot
from funatlas.studio.evidence_search import constraints

from .common import check, read
from .prospective import verify_inputs
from .requests import FAMILIES, HOME
from .role_audit import summary
from .trial import cases


def check_start():
    print("Request proof", verify_inputs())
    print(summary([*FAMILIES, "plans"])["checked"])
    pack = snapshot.load().pack
    for kind in FAMILIES:
        home = HOME / kind
        rows = cases(home)
        spec = read(home / "focus.json")
        check(set(rows) == set(spec), "Mismatch")
        counts = Counter()
        for q, query in rows.items():
            plan = spec[q]
            check(plan["valid"] and all(s in query.query for s in plan["parts"]), "Plan injection")
            try:
                scope = constraints(pack, query)
                counts["narrowed" if scope.apps else "by_genre"] += 1
            except ValueError:
                counts["scope_error"] += 1
        print(kind, len(rows), counts)


if __name__ == "__main__":
    check_start()
