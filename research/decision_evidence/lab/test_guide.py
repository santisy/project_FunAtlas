"""Keep the published MCP example executable from a clean checkout."""

import json
import re
import tomllib
from pathlib import Path

from .session import Session, SetBrief, Submission


def test_guide():
    text = (Path(__file__).parent / "README.md").read_text()

    def examples(lang):
        return re.findall("```" + lang + "\n(.*?)\n```", text, re.S)

    (toml,) = examples("toml")
    server = tomllib.loads(toml)["mcp_servers"]["funatlas_lab"]
    assert server["args"] == ["-m", "research.decision_evidence.lab", "--linked", "--clarify"]
    brief, change = map(json.loads, examples("json"))

    def no_library():
        raise AssertionError("no library needed")

    session = Session(no_library)
    revision = session.set_brief(SetBrief.model_validate(brief["request"])).revision
    sub = change["submission"]
    sub["revision"] = revision
    result = session.assess(Submission.model_validate(sub))
    assert result.status == "counterexample"
    witness = result.checks.rules[0].example
    assert witness.case == "one-left"
    assert witness.expected.value == 1 and witness.observed.value == 0
    assert witness.baseline_state == "satisfied"
    sub["examples"]["observations"][0]["candidate"] = {}
    sub["replaces"] = result.receipt
    assert session.assess(Submission.model_validate(sub)).status == "open"
