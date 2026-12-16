"""The starter client uses one session, requests hosted inference only by opt-in and checks receipts."""

import asyncio
from types import SimpleNamespace

import pytest

from scripts.studio import agent_example as demo


def test_live_example_inherits_only_explicit_host_permissions(monkeypatch):
    monkeypatch.setenv("FUNATLAS_PROJECT", "private-note")
    monkeypatch.setenv("FUNATLAS_AUTHORIZED_REPORT", "game-access")
    monkeypatch.setenv("FUNATLAS_DAILY_CNY", "1.20")
    monkeypatch.setenv("PGPASSWORD", "application-role")
    monkeypatch.setenv("FUNATLAS_ADMIN_PASSWORD", "admin-role")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    with pytest.raises(ValueError, match="DEEPSEEK_API_KEY"):
        demo.stdio(live=True)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "provider-fixture")
    local, live = demo.stdio().env, demo.stdio(live=True).env
    assert live.keys() - local.keys() == {"DEEPSEEK_API_KEY", "FUNATLAS_DAILY_CNY"}
    assert live["FUNATLAS_DAILY_CNY"] == "1.20"
    assert local["PGPASSWORD"] == "application-role"
    assert "admin-role" not in live.values()
    assert not {"FUNATLAS_PROJECT", "FUNATLAS_AUTHORIZED_REPORT"}.intersection(live)


def test_update_selection_is_explicit_and_keeps_other_permissions_closed(monkeypatch):
    monkeypatch.setenv("FUNATLAS_UPDATE", "reviewed.json")
    for name in ("FUNATLAS_PROJECT", "FUNATLAS_AUTHORIZED_REPORT", "DEEPSEEK_API_KEY"):
        monkeypatch.setenv(name, "unrelated")
    base = demo.example_server().env
    assert "FUNATLAS_UPDATE" not in base and "unrelated" not in base.values()
    assert demo.example_server(selected_update=True).env == {
        **base,
        "FUNATLAS_UPDATE": "reviewed.json",
    }
    monkeypatch.delenv("FUNATLAS_UPDATE")
    with pytest.raises(ValueError, match="FUNATLAS_UPDATE"):
        demo.example_server(selected_update=True)


class Client:
    def __init__(self, receipts=True):
        self.requests = []
        self.receipts = receipts

    async def call_tool(self, name, args):
        self.requests.append((name, args))
        note = dict(
            key=demo.KEY,
            game="Example",
            statement="Reported",
            recommended=True,
            experience={},
            limit="Unknown build",
            recorded=None,
            url="example",
        )
        output = {
            "browse_games": dict(games=[dict(app=544730, matched_sources={"review": 1})]),
            "find_examples": dict(results=[note]),
            "inspect_evidence": dict(records=[note]),
            "consult_design": dict(
                turn=len(self.requests) - 3,
                status="proposal",
                answer="Test",
                revision=None,
                mechanism={"alternative": "The animation signals the next turn."},
                contrast={
                    "prediction": "Fewer missed moves.",
                    "rival_prediction": "No improvement.",
                },
                experiment=None,
                question=None,
                references=[],
                receipts=[dict(stage="feasibility", discarded={"problem": "Too late."})]
                if self.receipts
                else [],
                grounding=dict(status="uncited"),
                sources=[],
            ),
        }[name]
        return SimpleNamespace(is_error=False, structured_content=dict(edition="test", **output))


def test_no_canned_advice_when_consultation_is_disabled_or_unmetered():
    local = Client()
    result = asyncio.run(demo.example(local))
    assert not result["turns"] and not result["consultation_requested"]
    assert [name for name, args in local.requests] == [
        "browse_games",
        "find_examples",
        "inspect_evidence",
    ]
    with pytest.raises(ValueError, match="receipt"):
        asyncio.run(demo.example(Client(receipts=False), live=True))
    live = Client()
    result = asyncio.run(demo.example(live, live=True))
    assert [turn["grounding"] for turn in result["turns"]] == ["uncited", "uncited"]
    assert result["turns"][1]["mechanism"]["alternative"] == "The animation signals the next turn."
    assert result["turns"][1]["contrast"]["rival_prediction"] == "No improvement."
    assert result["turns"][1]["rejected_conditions"] == ["Too late."]
    assert live.requests[3][1]["new_project"] and live.requests[3][1]["pins"] == [demo.KEY]
    assert live.requests[4] == ("consult_design", dict(question=demo.QUESTIONS[1]))
