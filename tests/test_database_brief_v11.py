"""Public local fixtures for the pre-action database collaboration host.

Native respond/observe and the real collaboration session execute here. Only the
model transport is scripted; these checks make no real-model quality claim.
"""

from copy import deepcopy
import json

import pytest

from scripts.agent_model import ModelReply
from scripts import benchmark_database as database
from tests.test_database_baseline_reuse import campaigns, read_json, write_json
from tests.test_database_entry_control_v10 import observe, plan as chat_plan, query


BAD_QUERY = {"action": "QUERY", "content": "SELECT absent FROM inventory"}
ERROR = "Query result (1/15 queries used, 14 remaining):\nERROR: no such column: absent"
ANSWER = {"action": "ANSWER", "content": "unresolved"}
SCHEMA_BODY = (
    "Query result:\n\ncid | name | type | notnull | dflt_value | pk\n"
    "----+------+-------+---------+------------+---\n"
    "0 | price | REAL | 0 | NULL | 0"
)


def plan(**changes):
    return chat_plan(protocol_revision=11, assistance_mode="brief", semantic_assistance=False,
                     query_guard_arms=[], **changes)


def advice(message="The public error names an absent column; inspect the inventory schema.", sources=("O1",)):
    return {"tool": "respond_to_main_agent", "arguments": {
        "message": message, "sources": list(sources)}}


def following_query():
    current = query()
    current.instance_index = 1
    current.instance_id = "synthetic-current-question"
    return current


def remember_public_schema(session, table="inventory"):
    """Rebuild one earlier public receipt through normal typed extraction."""
    result = session.bank.observe_receipts([{
        "evidence_id": "Q0:O1", "instance_complete": False,
        "action": {"action": "QUERY", "content": f"PRAGMA table_info({table})"},
        "observation": SCHEMA_BODY,
    }], question_index=0, stage=session.stage)
    assert result["added_count"] == 1 and not result["errors"]


class LedgerModel:
    """A local transport recording successful and failed inference attempts."""

    def __init__(self, actors, helpers=()):
        self.actors, self.helpers = iter(actors), iter(helpers)
        self.calls, self.context = [], {}

    def generate(self, messages, *, role="actor", max_tokens=512, timeout=60):
        item = next(self.actors if role == "actor" else self.helpers)
        if callable(item):
            item = item(messages)
        failed = isinstance(item, Exception)
        record = {
            "call_id": len(self.calls) + 1, **deepcopy(self.context), "role": role,
            "messages": deepcopy(messages), "status": "error" if failed else "ok",
            "text": None if failed else item if isinstance(item, str) else json.dumps(item),
            "usage": None if failed else {"prompt_tokens": 2, "completion_tokens": 1, "total_tokens": 3},
            "seconds": 0.1,
        }
        if failed:
            record["error"] = type(item).__name__
        self.calls.append(record)
        if failed:
            raise item
        return ModelReply(record["text"], usage=record["usage"])


def test_silent_baseline_treatments_and_control_have_identical_actor_inputs(tmp_path):
    requests = {}
    for arm in database.SUPPORTED_ARMS:
        output = tmp_path / arm
        output.mkdir()
        model = LedgerModel([{"action": "QUERY", "content": "SELECT 1"}, ANSWER])
        session = database.DatabaseSession(model, plan(), arm, 0, output)
        action, _ = session.respond(query())
        observe(session, action, "Query result:\nvalue\n-----\n1")
        assert [call["role"] for call in model.calls] == ["actor"]
        assert session.respond(query())[0] == ANSWER
        assert session.current["consultations"] == []
        assert session.current.get("brief_attempts", []) == []
        requests[arm] = [call["messages"] for call in model.calls]

    for messages in requests.values():
        assert messages == requests["baseline"]
        assert messages[0] == [{"role": "system", "content": database.ACTOR_INSTRUCTIONS},
                               {"role": "user", "content": query().prompt}]
        assert all(database.ADVICE_PREFIX not in message["content"]
                   for request in messages for message in request)
    assert "private-gold" not in json.dumps(requests) and "private-sql" not in json.dumps(requests)


@pytest.mark.parametrize("action, body", [
    (BAD_QUERY, ERROR),
    ({"action": "QUERY", "content": "PRAGMA table_info(products)"},
     "Query result (1/15 queries used, 14 remaining):\n\n(no results)"),
])
def test_bare_error_or_empty_pragma_with_other_table_history_keeps_baseline_actor_inputs(tmp_path, action, body):
    requests = {}
    for arm in database.SUPPORTED_ARMS:
        output = tmp_path / arm
        output.mkdir()
        model = LedgerModel([action, ANSWER])
        session = database.DatabaseSession(model, plan(), arm, 0, output)
        native = following_query()
        first, _ = session.respond(native)
        remember_public_schema(session, "unrelated_inventory")
        observe(session, first, body)

        assert first == action and session.respond(native)[0] == ANSWER
        assert [call["role"] for call in model.calls] == ["actor", "actor"]
        assert session.current["actions"] == [action, ANSWER] and len(session.receipts) == 1
        assert session.current["consultations"] == []
        assert session.current.get("brief_attempts", []) == []
        if session.collaboration is not None:
            assert session.collaboration.report()["model_calls"] == 0
        requests[arm] = [call["messages"] for call in model.calls]

    for messages in requests.values():
        assert messages == requests["baseline"]
        assert "unrelated_inventory" not in json.dumps(messages)
        assert all(database.ADVICE_PREFIX not in item["content"]
                   for request in messages for item in request)
    assert "private-gold" not in json.dumps(requests) and "private-sql" not in json.dumps(requests)


@pytest.mark.parametrize("arm", database.ARMS[1:])
def test_error_is_passive_until_next_respond_runs_helper_before_one_actor_call(tmp_path, arm):
    model = LedgerModel([BAD_QUERY, ANSWER], [advice()])
    session = database.DatabaseSession(model, plan(), arm, 0, tmp_path)
    native = following_query()
    first, _ = session.respond(native)
    remember_public_schema(session)
    observe(session, first, ERROR)
    assert [call["role"] for call in model.calls] == ["actor"]
    assert session.collaboration.report()["model_calls"] == 0

    second, metadata = session.respond(native)

    assert second == ANSWER and metadata == {}
    assert [call["role"] for call in model.calls] == ["actor", "helper", "actor"]
    assert session.current["actor_calls"] == 2
    assert session.current["actions"] == [BAD_QUERY, ANSWER]
    assert len(session.receipts) == session.collaboration.observation_count == 1
    consultation = session.current["consultations"][0]
    assert consultation["trigger"] == "brief" and consultation["call_ids"] == [2]
    assert consultation["delivery_after_actor_calls"] == 1
    assert consultation["context"]["queries_remaining"] == 14
    assert consultation["context"]["actor_calls_remaining"] == 11
    actor_input = model.calls[-1]["messages"]
    delivered = [item for item in actor_input if item["content"].startswith(database.ADVICE_PREFIX)]
    assert len(delivered) == 1
    assert json.loads(delivered[0]["content"].split("\n", 1)[1])["sources"] == ["O1"]
    assert "private-gold" not in json.dumps(model.calls) and "private-sql" not in json.dumps(model.calls)


def test_fifteen_executed_queries_leave_no_paid_automatic_consultation(tmp_path):
    actions = [{"action": "QUERY", "content": f"SELECT {index}"} for index in range(14)] + [BAD_QUERY]
    model = LedgerModel([*actions, ANSWER])
    session = database.DatabaseSession(model, plan(actor_max_calls_per_question=24),
                                       "egab_experience", 0, tmp_path)
    for index, expected in enumerate(actions):
        action, _ = session.respond(query())
        assert action == expected
        body = ERROR if index == 14 else f"Query result:\nvalue\n-----\n{index}"
        observe(session, action, body)
    assert len(session.receipts) == 15
    assert session.respond(query())[0] == ANSWER
    assert [call["role"] for call in model.calls] == ["actor"] * 16
    assert session.collaboration.report()["model_calls"] == 0
    assert session.current["consultations"] == []


def test_failed_optional_helper_stays_in_costs_without_actor_message_injection(tmp_path):
    model = LedgerModel([BAD_QUERY, ANSWER], [database.ModelRequestError("RequestTimeoutError")])
    session = database.DatabaseSession(model, plan(), "egab_no_experience", 0, tmp_path)
    native = following_query()
    first, _ = session.respond(native)
    remember_public_schema(session)
    observe(session, first, ERROR)
    assert session.respond(native)[0] == ANSWER
    assert [call["role"] for call in model.calls] == ["actor", "helper", "actor"]
    assert session.current["consultations"] == []
    assert session.current["brief_attempts"][0]["call_ids"] == [2]
    assert session.current["brief_attempts"][0]["actor_delivery_new"] is False
    assert session.collaboration.report()["model_calls"] == 1
    actor_input = model.calls[-1]["messages"]
    assert all(not item["content"].startswith(database.ADVICE_PREFIX) for item in actor_input)
    assert "RequestTimeoutError" not in json.dumps(actor_input)
    assert model.calls[1]["status"] == "error"

    observe(session, ANSWER, "PRIVATE_TERMINAL_FEEDBACK", terminal=True)
    episode = session.episodes[0]
    assert episode["cost"]["model_calls"] == 3
    assert episode["cost"]["by_role"] == {"actor": 2, "helper": 1}
    assert episode["cost"]["tokens"]["total_tokens"] == 6
    assert episode["cost"]["usage_complete"] is False
    assert episode["cost"]["generation_seconds"] == pytest.approx(0.3)
    assert any(event.get("event") == "support_event" and event["detail"]["event"] == "model_error"
               for event in episode["collaboration_events"])
    assert "PRIVATE_TERMINAL_FEEDBACK" not in json.dumps(model.calls)


@pytest.mark.parametrize('repairs', [True, False])
def test_multi_statement_advice_repair_uses_existing_helper_steps_and_preserves_actor_authority(tmp_path, repairs):
    bad = advice('Suggested query: SELECT COUNT(*) FROM inventory; SELECT COUNT(*) FROM older_inventory;')
    corrected = advice('Suggested query: PRAGMA table_info(inventory);')
    model = LedgerModel([BAD_QUERY, ANSWER], [bad, corrected if repairs else bad])
    session = database.DatabaseSession(model, plan(), 'egab_no_experience', 0, tmp_path)
    native = following_query()
    action, _ = session.respond(native)
    remember_public_schema(session)
    observe(session, action, ERROR)
    assert session.respond(native)[0] == ANSWER
    assert [call['role'] for call in model.calls] == ['actor', 'helper', 'helper', 'actor']
    assert session.collaboration.report()['requests'] == 1
    assert session.collaboration.report()['model_calls'] == 2
    assert session.current['actions'] == [BAD_QUERY, ANSWER] and len(session.receipts) == 1
    assert 'one SQL statement' in json.dumps(model.calls[2]['messages'])
    delivered = [item for item in model.calls[-1]['messages']
                 if item['content'].startswith(database.ADVICE_PREFIX)]
    if repairs:
        assert len(delivered) == 1 and corrected['arguments']['message'] in delivered[0]['content']
    else:
        assert delivered == []
    assert all(bad['arguments']['message'] not in item['content'] for item in delivered)


def test_historical_plan_without_assistance_mode_keeps_explicit_chat(tmp_path):
    settings = chat_plan()
    assert "assistance_mode" not in settings
    model = LedgerModel([{"action": "ASK_EGAB", "content": "Discuss the public task."}, ANSWER],
                        [advice("No current public observation is available.", [])])
    session = database.DatabaseSession(model, settings, "egab_no_experience", 0, tmp_path)
    assert session.respond(query())[0] == ANSWER
    assert [call["role"] for call in model.calls] == ["actor", "helper", "actor"]
    assert model.calls[0]["messages"][0]["content"] == database.ACTOR_INSTRUCTIONS + "\n" + database.CHAT_ACTIONS
    assert session.current["consultations"][0]["trigger"] == "explicit"


def test_old_v9_baseline_can_be_frozen_into_new_default_brief_v11(campaigns):
    historical = read_json(campaigns.historical / "plan.json")
    assert historical["protocol_revision"] == 9
    historical.pop("assistance_mode")
    historical.pop("baseline_contract_revision")
    write_json(campaigns.historical / "plan.json", historical)
    target = campaigns.root / "new-default-brief-v11"

    frozen = database.freeze(campaigns.upstream, campaigns.assets, campaigns.model, target,
                             baseline_from=campaigns.historical, entry_control=True)

    assert frozen["protocol_revision"] == 11 and frozen["assistance_mode"] == "brief"
    assert frozen["collaboration_actor_prompt_sha256"] == frozen["actor_prompt_sha256"]
    assert frozen["entry_control"]["chat_actions"] is None
    reused = target / frozen["baseline_reuse"]["results"]["0"]["path"]
    assert reused.read_bytes() == campaigns.result_path.read_bytes()
    assert database.verify_snapshot(target) == frozen
