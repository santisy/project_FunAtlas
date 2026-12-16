"""Exercise the real Decision cap across isolated processes using only synthetic calls."""

import json
import multiprocessing
import os
from hashlib import sha256
from types import SimpleNamespace

import pytest

from scripts.studio.field import decision_ledger as ledger

SPAWN = multiprocessing.get_context("spawn")
TIMEOUT = 30
CRASH = 17


def request(label):
    return json.dumps({"model": ledger.MODEL, "input": str(label)}).encode()


def receipt(tokens):
    usage = {"total_input_tokens": tokens, "total_output_tokens": 0, "total_tokens": tokens}
    return json.dumps({"usage": usage}).encode()


def almost_full(tmp_path, slots):
    """Retain the production tariff. Seed prior full holds plus one confirmed charge."""
    path = tmp_path / "private" / "synthetic.sqlite"
    ledger.initialize(path)
    account = ledger.Ledger(path)
    count, tail = divmod(ledger.LIMIT - slots * ledger.MAX_INPUT, ledger.MAX_INPUT)
    if not tail:
        count, tail = count - 1, ledger.MAX_INPUT
    with account.db(write=True) as db:
        db.executemany(
            """INSERT INTO calls(digest,stage,ts,status,units,elapsed_ms)
            VALUES(?,'history',1,'http-503',?,1)""",
            ((sha256(f"prior-{i}".encode()).hexdigest(), ledger.MAX_INPUT) for i in range(count)),
        )
        db.execute("UPDATE account SET used=? WHERE id=1", (count * ledger.MAX_INPUT,))
    account.call("seed", request("seed"), SimpleNamespace(decide=lambda _: receipt(tail)))
    assert account.summary()["upper_usd"] == ledger.usd(ledger.LIMIT - slots * ledger.MAX_INPUT)
    return path, tail


def contender(path, gate, sent, index):
    account = ledger.Ledger(path)

    def wait_for_snapshot():
        gate.wait()  # Every process has either sent or been refused.
        gate.wait()  # The parent has inspected the outstanding reservations.

    def respond(_):
        sent[index] += 1
        wait_for_snapshot()
        return receipt(7 + index)

    gate.wait()  # All workers opened the ledger before any attempted to reserve.
    try:
        account.call("race", request(index), SimpleNamespace(decide=respond))
    except ledger.BudgetStop:
        wait_for_snapshot()


def crash_after_send(path):
    def disconnect(_):
        os._exit(CRASH)  # Skip all exception handling and settlement.

    ledger.Ledger(path).call("interrupted", request("lost"), SimpleNamespace(decide=disconnect))


def unexpected_send(_):
    pytest.fail("The ledger allowed another send")


def join(child):
    child.join(TIMEOUT)
    if child.is_alive():
        child.kill()
        child.join()
    code = child.exitcode
    child.close()
    return code


def test_processes_race_for_last_two_reservations_then_replay_after_stop(tmp_path):
    path, prior = almost_full(tmp_path, slots=2)
    sent = SPAWN.Array("i", 3, lock=False)  # Each child writes only its own count.
    gate = SPAWN.Barrier(len(sent) + 1, timeout=TIMEOUT)
    workers = [
        SPAWN.Process(target=contender, args=(path, gate, sent, i)) for i in range(len(sent))
    ]
    try:
        for child in workers:
            child.start()
        gate.wait()
        gate.wait()
        pending = ledger.Ledger(path).summary()
        gate.wait()
    finally:
        codes = [join(child) for child in workers if child.pid is not None]
    assert codes == [0, 0, 0]
    assert sorted(sent) == [0, 1, 1]
    assert pending["upper_usd"] == pending["limit_usd"] == "100.0000000"
    assert pending["stopped"] and pending["status"]["pending"] == 2
    assert pending["confirmed_input_tokens"] == prior

    reopened = ledger.Ledger(path)
    settled = reopened.summary()
    actual = sum(7 + i for i, calls in enumerate(sent) if calls)
    assert settled["confirmed_input_tokens"] == prior + actual
    assert settled["upper_usd"] == ledger.usd(ledger.LIMIT - 2 * ledger.MAX_INPUT + actual)
    assert settled["stopped"] and "pending" not in settled["status"]
    # Even with room for another reservation after settlement, the stop is durable.
    with pytest.raises(ledger.BudgetStop):
        reopened.call("restart", request("new"), SimpleNamespace(decide=unexpected_send))
    for i, calls in enumerate(sent):
        if calls:
            assert reopened.call("offline", request(i)) == receipt(7 + i)
        else:
            with pytest.raises(ValueError, match="Missing offline"):
                reopened.call("offline", request(i))
    assert reopened.summary() == settled


def test_process_death_preserves_hold_and_prevents_resubmission(tmp_path):
    path, prior = almost_full(tmp_path, slots=1)
    child = SPAWN.Process(target=crash_after_send, args=(path,))
    child.start()
    assert join(child) == CRASH
    account = ledger.Ledger(path)
    before = account.summary()
    assert before["status"]["pending"] == 1 and not before["stopped"]
    assert before["upper_usd"] == before["limit_usd"]
    client = SimpleNamespace(decide=unexpected_send)
    with pytest.raises(RuntimeError, match="reconciliation"):
        account.call("retry", request("lost"), client)
    assert account.summary() == before
    with pytest.raises(ledger.BudgetStop):
        account.call("next", request("new"), client)
    reopened = ledger.Ledger(path)
    assert reopened.call("offline", request("seed")) == receipt(prior)
    assert reopened.summary() == {**before, "stopped": True}
