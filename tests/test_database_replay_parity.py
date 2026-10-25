"""The live host and fresh public-cut adapter submit the same model requests.

All SQL below is inert text. Scripted model and receipt adapters exercise the
caller seams without starting a worker, evaluator, database or baseline run.
"""

from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from scripts.agent_model import ModelReply
from scripts import benchmark_database as database
from scripts import replay_database_collaboration as replay


BAD = {"action": "QUERY", "content": "SELECT absent FROM items"}
ANSWER = {"action": "ANSWER", "content": "unresolved"}
ERROR = "Query result:\nERROR: no such column: absent"
SCHEMA_ACTION = {"action": "QUERY", "content": "PRAGMA table_info(items)"}
SCHEMA = ("Query result:\ncid | name | type | notnull | dflt_value | pk\n"
          "--- | --- | --- | --- | --- | ---\n0 | id | INTEGER | 0 | None | 1\n"
          "1 | name | TEXT | 0 | None | 0")


def suggestion(sources=("O1",)):
    return {"tool": "respond_to_main_agent", "arguments": {
        "message": "Use the observed schema to choose a supported field.", "sources": list(sources)}}


class Transport:
    model = "scripted-public-parity"

    def __init__(self, actors=(), helpers=()):
        self.actors, self.helpers = iter(actors), iter(helpers)
        self.calls, self.context = [], {}

    def generate(self, messages, *, role="actor", max_tokens=512, timeout=60):
        output = next(self.actors if role == "actor" else self.helpers)
        text = output if isinstance(output, str) else json.dumps(output, ensure_ascii=False)
        usage = {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}
        self.calls.append({"role": role, "messages": deepcopy(messages), "max_tokens": max_tokens,
                           "timeout": timeout, "text": text, "usage": usage, "seconds": 0})
        return ModelReply(text, usage=usage, model=self.model)


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    # Both callers derive monotonic deadlines. Freeze elapsed time so their
    # submitted timeout parameters can be compared exactly.
    monkeypatch.setattr(database.time, "monotonic", lambda: 100.0)


def configuration(**changes):
    return {**database.CALLER_DEFAULTS, "protocol_revision": 11, "assistance_mode": "brief",
            "semantic_assistance": False, "query_guard_arms": [], **changes}


def public_task(index=0, receipts=()):
    return {"question_index": index, "question_id": f"public-{index}", "stage": "pre_migration",
            "prompt": "Return item names from the observed items schema.",
            "receipts": [{"action": deepcopy(action), "observation": body} for action, body in receipts]}


def query(task):
    return SimpleNamespace(instance_id=task["question_id"], instance_index=task["question_index"],
                           prompt=task["prompt"])


def record(host, action, observation, *, terminal=False):
    host.executed_action, host.executed_metadata = deepcopy(action), {}
    host.observe(SimpleNamespace(content=observation, instance_complete=terminal))


def compare_requests(tmp_path, current, *, history=(), helpers=(), config=None, arm="egab_experience"):
    config = config or configuration()
    actors = []
    for old in history:
        actors.extend(item["action"] for item in old["receipts"])
        actors.append(ANSWER)
    actors.extend(item["action"] for item in current["receipts"])
    actors.append(ANSWER)
    live = Transport(actors, helpers)
    host = database.DatabaseSession(live, config, arm, 0, tmp_path)
    for old in history:
        for receipt in old["receipts"]:
            action, _ = host.respond(query(old))
            assert action == receipt["action"]
            record(host, action, receipt["observation"])
        action, _ = host.respond(query(old))
        assert action == ANSWER
        record(host, action, "Private terminal feedback stays outside model inputs.", terminal=True)
    for receipt in current["receipts"]:
        action, _ = host.respond(query(current))
        assert action == receipt["action"]
        record(host, action, receipt["observation"])
    if host.current is None:
        host.start_question(query(current))
    start = len(live.calls)
    host.respond(query(current))
    actual = live.calls[start:]

    replay_transport = Transport([ANSWER], helpers)
    case = {"name": "public-cut", "current": current, "history": list(history),
            "request": {"question": "Old ASK text must not enter the default brief.",
                        "candidate": {"action": "QUERY", "content": "SELECT fabricated FROM items"}}}
    result = replay.replay_case(case, replay.CallBudget(replay_transport, 12),
                                config=config, actor_next=True, arm=arm)
    assert actual == replay_transport.calls
    assert host.collaboration.report()["model_calls"] == result["session_report"]["model_calls"]
    assert host.collaboration.report()["requests"] == result["session_report"]["requests"]
    assert result["candidate"] is None
    assert result["context"]["actor_calls_remaining"] == max(
        0, config["actor_max_calls_per_question"] - len(current["receipts"]))
    return host, result, actual


def test_silent_cut_matches_live_actor_input_and_uses_no_helper(tmp_path):
    host, result, calls = compare_requests(tmp_path, public_task())
    assert [call["role"] for call in calls] == ["actor"]
    assert result["new_reply"] is None and host.current["consultations"] == []


def test_error_cut_matches_helper_and_actor_messages_parameters_and_counts(tmp_path):
    host, result, calls = compare_requests(tmp_path, public_task(receipts=[(SCHEMA_ACTION, SCHEMA), (BAD, ERROR)]),
                                           helpers=[suggestion()])
    assert [call["role"] for call in calls] == ["helper", "actor"]
    assert result["new_reply"] == host.current["consultations"][0]["reply"]
    assert calls[0]["timeout"] == 20 and calls[1]["timeout"] == 58


@pytest.mark.parametrize("arm", database.ARMS[1:])
def test_history_is_retained_only_in_the_experience_arm_like_the_live_host(tmp_path, arm):
    prior = public_task(0, [(SCHEMA_ACTION, SCHEMA)])
    host, result, calls = compare_requests(tmp_path, public_task(1), history=[prior],
                                           helpers=[suggestion(["Q0:O1"])], arm=arm)
    assert result["arm"] == arm
    if arm == "egab_experience":
        assert [call["role"] for call in calls] == ["helper", "actor"]
        assert result["new_reply"]["sources"] == ["Q0:O1"]
        assert result["session_report"]["experience_snapshot"]["total_count"] > 0
    else:
        assert [call["role"] for call in calls] == ["actor"]
        assert result["new_reply"] is None
        assert result["session_report"]["experience_snapshot"]["total_count"] == 0
        assert "Q0:O1" not in json.dumps(calls)
    assert "Private terminal" not in json.dumps(calls)


def test_replay_applies_the_same_actor_context_trimming(tmp_path):
    wide = ({"action": "QUERY", "content": "SELECT description FROM items"},
            "Query result:\ndescription\n-----\n" + "public filler " * 900)
    _, result, calls = compare_requests(tmp_path, public_task(receipts=[wide, (BAD, ERROR)]),
                                        helpers=[suggestion(["O2"])],
                                        config=configuration(actor_history_chars=2200))
    assert result["actor_context_omissions"] > 0
    assert len(json.dumps(calls[-1]["messages"], ensure_ascii=False)) <= 2200


def test_two_helper_steps_cannot_become_a_three_step_replay_reply(tmp_path):
    read = {"tool": "read_public_evidence", "arguments": {"evidence_id": "O1"}}
    _, result, calls = compare_requests(tmp_path, public_task(receipts=[(SCHEMA_ACTION, SCHEMA), (BAD, ERROR)]),
                                        helpers=[read, read])
    assert [call["role"] for call in calls] == ["helper", "helper", "actor"]
    assert result["new_reply"] is None and result["reply_cost"]["model_calls"] == 2


def test_query_budget_exhaustion_is_the_same_silent_actor_turn(tmp_path):
    pairs = [({"action": "QUERY", "content": f"SELECT {index}"}, f"Query result:\n{index}")
             for index in range(14)] + [(BAD, ERROR)]
    _, result, calls = compare_requests(tmp_path, public_task(receipts=pairs))
    assert [call["role"] for call in calls] == ["actor"]
    assert result["context"]["queries_remaining"] == 0 and result["new_reply"] is None


def test_actor_budget_exhaustion_does_not_purchase_help_or_another_actor_call(tmp_path):
    _, result, calls = compare_requests(tmp_path, public_task(receipts=[(BAD, ERROR)]),
                                        config=configuration(actor_max_calls_per_question=1))
    assert calls == [] and result["context"]["actor_calls_remaining"] == 0
    assert result["new_reply"] is None and "actor_next" not in result
