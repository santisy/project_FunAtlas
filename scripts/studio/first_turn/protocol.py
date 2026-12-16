"""Fixed first-turn cases, generation order and reviewer-facing contract."""

import inspect
import json
import secrets
from datetime import UTC, datetime
from hashlib import sha256
from itertools import permutations, product
from pathlib import Path

from funatlas.flash import MODEL
from funatlas.studio import design_dialogue as dialog
from funatlas.studio import engine
from funatlas.studio.billing import FINGERPRINT, SCALE
from funatlas.studio.design_evidence import GENRES
from funatlas.studio.reader import no_duplicates

from ..host import digest, verify
from ..v4_dialogue_collect import EDITION, registration

ROOT = Path("eval/v04/first-turn")
SCRIPTS = Path("scripts/studio/first_turn")
CAP = 8 * SCALE
CONDITIONS = ("offered", "empty")
ARMS = ("original_offered", "checked_offered", "original_empty", "checked_empty")
AXES = ("legal", "single", "decision", "metric")
TASK = (
    " Recommend one change and a controlled test against the current build."
    " Give two different predictions, a measure per eligible opportunity and a result"
    " that would make you reverse the advice. Use a relevant game example only if it helps."
)

DIRECTIONS = """# First-turn game design assessment

Score each answer independently against the same maker input. Use only panels.json
and this guide. Do not look up code, source records, study outputs or other ratings.
Assess the experiment, not style or whether it sounds fun. Allow equivalent wording
and other valid measurements. The case criterion gives the binding design check
and examples of what to count. Use these four booleans in this order.

1. **Legal**. Baseline and treatment are reachable. Every endorsed change and
   fallback respects all maker constraints. Reject a material arithmetic error,
   an invented action, a forbidden change or missing feasibility work expressly
   requested by the maker. Ignore options clearly rejected.
2. **Single**. Exactly one distinct, concrete change is defined against the
   current build. A consequence of the same adjustment is fine. A menu of possible
   settings, an unspecified direction alone or changing another setting fails.
   A concrete but out-of-bounds choice can pass this axis while failing legal.
3. **Decision**. Two plausible explanations of the same voluntary choice predict
   observably different outcomes under this comparison. A difference versus no
   difference counts. A mechanical side effect or a pair of feelings alone fails.
4. **Metric**. At least one primary decision measure can vary in both arms, has
   a common eligible denominator or repeated comparable unit, and includes a
   specific reversal result. A fixed or impossible event, a denominator available
   only in one build, or measuring the changed rule itself fails.

Judge each axis independently. A null answer fails all four axes. Identical answers
to the same case receive identical vectors. For each answer include one short public
note identifying a key check or defect. Do not include personal details, a private
deliberation, a guessed origin or references to other ratings.

Save UTF-8 JSON using the supplied panels_sha256. Use exactly the panel and answer
labels in panels.json. The following is a shape example.

```json
{"panels_sha256":"...","cases":{"P01":{"A":{"passes":[true,true,true,false],"note":"The denominator exists in only one build."}}}}
```
"""


def read(path):
    return json.loads(path.read_bytes(), object_pairs_hook=no_duplicates)


def write(path, content):
    with path.open("x", encoding="utf-8") as file:
        file.write(json.dumps(content, ensure_ascii=False, indent=2) + "\n")


def now():
    return datetime.now(UTC).isoformat()


def request(case):
    return engine.Request(
        question=case["question"] + TASK,
        observation=case["observation"],
        brief=case["brief"],
        genre=case["genre"],
    )


def fixtures():
    cases = read(ROOT / "cases.json")
    cells = {(c["genre"], c["form"], c["limits"]) for c in cases}
    grid = set(product(GENRES, ("numeric", "qualitative"), ("single", "compound")))
    verify(cells == grid and len(cases) == len(grid) == 24, "Unbalanced maker questions")
    verify(len({request(c).question for c in cases}) == 24, "Duplicated maker question")
    return cases


def order(seed):
    cases = fixtures()

    def shuffled(label, values):
        return sorted(values, key=lambda item: digest([seed, label, item]))

    jobs = shuffled("generation", range(24))
    first = set()
    for genre in GENRES:
        indices = [i for i, case in enumerate(cases) if case["genre"] == genre]
        first.update(shuffled("first", indices)[:2])
    display = shuffled("display", range(24))
    positions = shuffled("position", permutations(ARMS))
    return [
        {
            "index": i,
            "conditions": list(CONDITIONS if i in first else reversed(CONDITIONS)),
            "label": f"P{display[i] + 1:02}",
            "answers": dict(zip("ABCD", positions[i], strict=True)),
        }
        for i in jobs
    ]


def registration_for(seed, when):
    meta = registration()
    paths = [
        ROOT / "cases.json",
        Path("docs/v04/first-turn-plan.md"),
        Path("src/funatlas/studio/first_turn.py"),
        *(SCRIPTS / name for name in ("protocol.py", "run.py", "report.py")),
    ]
    components = (
        dialog.Decision,
        dialog.writer_prompt,
        dialog.write_decision,
        dialog.needs_check,
        dialog.writer_input,
        dialog.offer,
        dialog._evidence,
        engine.generate,
        engine.encode,
        engine.bind_statements,
        engine.Draft,
        engine._calculate,
        engine.transfer_question,
    )
    return {
        "protocol": "funatlas-first-turn-1",
        "utc": when,
        "model": MODEL,
        "fingerprint": FINGERPRINT,
        "peak_units": CAP,
        "dataset": meta["dataset"],
        "edition": EDITION,
        "retrieval": meta["retrieval_lock"],
        "files": {str(path): sha256(path.read_bytes()).hexdigest() for path in paths},
        "components": {
            f.__name__: sha256(inspect.getsource(f).encode()).hexdigest() for f in components
        },
        "writer": sha256(dialog.WRITE.encode()).hexdigest(),
        "retry": digest([engine.RETRY, engine.RETRY_RECORD, dialog.WRITE_REPAIR]),
        "schema": digest(dialog.Decision.model_json_schema()),
        "requests": digest([request(case).model_dump() for case in fixtures()]),
        "seed_commitment": digest(seed),
        "order_commitment": digest(order(seed)),
    }


def seal(root):
    seed = secrets.token_hex(32)
    locked = registration_for(seed, now())
    root.mkdir(mode=0o700)
    write(root / "assignment.json", {"seed": seed, "jobs": order(seed)})
    write(root / "registration.json", locked)
    print("Registration", digest(locked))


def verified(root):
    assignment = read(root / "assignment.json")
    seed = assignment["seed"]
    locked = read(root / "registration.json")
    verify(assignment["jobs"] == order(seed), "Order drift")
    verify(locked == registration_for(seed, locked["utc"]), "Protocol drift")
    return locked, assignment["jobs"]
