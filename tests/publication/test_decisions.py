"""Check the searches behind the examples a maker can try from GitHub."""

import re
import shlex
from datetime import datetime
from pathlib import Path

from scripts.companion.knowledge import load
from scripts.companion.search import Scope, Search
from scripts.companion.session import Ask, Challenge, Conversation


def test_each_prompt_cites_the_notes_found_by_its_command():
    guide = Path("docs/demo/decisions.md").read_text()
    cases = guide.split("\n## ")[1:]
    assert len(cases) == 8
    search = Search(load())

    for case in cases:
        prompt = case.split("```text\n")[1].split("\n```")[0]
        # Parse the published arguments, without executing shell text from Markdown.
        command = case.split("```sh\n")[1].split("\n```")[0]
        argv = shlex.split(command.replace("\\\n", ""))
        assert argv[:6] == ["uv", "run", "--frozen", "python", "-m", "scripts.companion.ask"]
        question, app_flag, app, terms_flag, terms, *rest = argv[6:]
        assert (app_flag, terms_flag) == ("--app", "--terms")
        session = Conversation(search)
        response = session.consult(
            Ask(question=question, scope=Scope(app=int(app)), search_terms=terms)
        )
        matches = {r["key"]: r for r in response["references"]}
        notes = re.findall(r"^- (.+?) · `([\w-]+)` · (.+)$", case, re.M)
        assert notes and len(notes) == case.count("\n- ")
        for date, key, text in notes:
            row = matches[key]
            assert row["game"] in prompt and row["app"] == int(app)
            assert row["statement"] == text
            assert row["date"][:10] == datetime.strptime(date, "%d %b %Y").date().isoformat()

        if rest:
            flag, number, objection = rest
            assert flag == "--challenge"
            key = response["references"][int(number) - 1]["key"]
            assert key == notes[0][1]
            result = session.challenge(
                Challenge(turn=response["turn"], key=key, category="scope", observation=objection)
            )
            remaining = {r["key"] for r in result["reconsider"]["references"]}
            assert key not in remaining and notes[1][1] in remaining
