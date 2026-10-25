"""Exercise v11 semantic assistance through the real host/session interface.

Only the model transport is scripted. Fixtures contain public synthetic receipts;
no database, benchmark evaluator or model weights are loaded.
"""

import json

import pytest

from scripts import benchmark_database as database
from tests.test_database_brief_v11 import (
    BAD_QUERY, ERROR, LedgerModel, advice, remember_public_schema,
)
from tests.test_database_entry_control_v10 import observe, plan as chat_plan, query


COUNT_QUERY = {"action": "QUERY", "content": "SELECT COUNT(*) AS result FROM inventory"}
COUNT_BODY = "Query result (1/15 queries used, 14 remaining):\nresult\n------\n12"


def plan(**changes):
    settings = chat_plan(
        protocol_revision=11, assistance_mode="brief", semantic_assistance=True,
        query_guard_arms=[], consolidation_calls_per_question=0,
        reserve_answer_check_requests=1, reserve_answer_check_calls=2,
        max_answer_repairs=2,
    )
    settings.update(changes)
    return settings


def public_question(index=0):
    current = query()
    current.prompt = "How many rows are in inventory?"
    current.instance_index = index
    current.instance_id = f"public-question-{index}"
    return current


def failed_query_session(tmp_path, helpers):
    model = LedgerModel([BAD_QUERY, COUNT_QUERY], helpers)
    session = database.DatabaseSession(model, plan(), "egab_experience", 0, tmp_path)
    current = public_question(1)
    first, _ = session.respond(current)
    remember_public_schema(session)
    observe(session, first, ERROR)
    return model, session, current


def actor_advice(messages):
    return [json.loads(message["content"].split("\n", 1)[1]) for message in messages
            if message["content"].startswith(database.ADVICE_PREFIX)]


def test_automatic_semantic_brief_receives_original_task_contract(tmp_path):
    model, session, current = failed_query_session(tmp_path, [advice(
        "The public error rejects absent. Suggested query: SELECT COUNT(*) AS result FROM inventory;")])

    action, metadata = session.respond(current)

    assert action == COUNT_QUERY and metadata == {}
    assert [call["role"] for call in model.calls] == ["actor", "helper", "actor"]
    contract = session.current["task_contract"]
    assert contract == session.task_contract and contract["statistic"] == "count"
    assert any("EGAB task conditions" in item["content"] for item in model.calls[0]["messages"])
    consultation, = session.current["consultations"]
    assert consultation["trigger"] == "brief"
    assert consultation["context"]["task_contract"] == contract
    assert "last_query_diagnostic" in consultation["context"]
    assert "last_answer_diagnostic" in consultation["context"]
    helper_input = "\n".join(item["content"] for item in model.calls[1]["messages"])
    assert json.dumps(contract, ensure_ascii=False) in helper_input
    assert "CALLER CONTEXT" in helper_input
    assert "private-gold" not in helper_input and "private-sql" not in helper_input
    assert len(session.receipts) == 1 and session.current["actions"] == [BAD_QUERY, COUNT_QUERY]
    delivered, = actor_advice(model.calls[-1]["messages"])
    assert delivered["suggested_action"] == {**COUNT_QUERY, "content": COUNT_QUERY["content"] + ";"}
    assert "not executed" in delivered["suggestion_scope"]


@pytest.mark.parametrize("repairs", [True, False])
def test_semantic_validator_rejects_bad_sql_and_repairs_within_existing_budget(tmp_path, repairs):
    bad = advice("Suggested query: SELECT absent FROM inventory;")
    good = advice("The failed field is unobserved. Suggested query: SELECT COUNT(*) AS result FROM inventory;")
    model, session, current = failed_query_session(tmp_path, [bad, good if repairs else bad])

    action, metadata = session.respond(current)

    assert action == COUNT_QUERY and metadata == {}
    assert session.helper.response_validator == session.validate_advice
    assert [call["role"] for call in model.calls] == ["actor", "helper", "helper", "actor"]
    assert session.collaboration.report()["model_calls"] == 2
    assert session.collaboration.report()["requests"] == 1
    validations = [event for event in session.collaboration.events
                   if event["event"] == "response_validation"]
    assert validations[0]["accepted"] is False
    assert "missing_column" in validations[0]["error"]
    assert "CORRECTION REQUIRED" in json.dumps(model.calls[2]["messages"])
    delivered = actor_advice(model.calls[-1]["messages"])
    if repairs:
        assert validations[-1]["accepted"] is True
        assert len(delivered) == 1 and delivered[0]["message"] == good["arguments"]["message"]
        assert delivered[0]["sources"] == ["O1"]
    else:
        assert validations[-1]["accepted"] is False and delivered == []
    assert all(item["message"] != bad["arguments"]["message"] for item in delivered)
    assert session.current["actions"] == [BAD_QUERY, COUNT_QUERY] and len(session.receipts) == 1


def test_semantic_session_preserves_builtin_public_receipt_and_tool_registry(tmp_path):
    calculate = {"tool": "calculate", "arguments": {"expression": "12/2", "decimal_places": 1}}
    model = LedgerModel([COUNT_QUERY], [calculate, advice(
        "O1 supplies 12; explicit arithmetic gives 6.0. The formula remains a caller choice.", ["O1", "T1"])])
    session = database.DatabaseSession(model, plan(), "egab_experience", 0, tmp_path)
    action, _ = session.respond(public_question())
    observe(session, action, COUNT_BODY)

    reply = session.collaboration.chat("Calculate 12 divided by 2 using the public operand.")

    assert reply.status == "ok" and reply.sources == ["O1", "T1"]
    assert reply.cost["model_calls"] == 2
    assert session.helper.tools == {}  # Do not shadow the session's registry reader.
    assert set(session.collaboration.tools) == {"calculate", "read_public_evidence"}
    reader = session.collaboration.tools["read_public_evidence"]
    public_receipt = reader.execute({"evidence_id": "O1"})["source"]
    tool_receipt = reader.execute({"evidence_id": "T1"})["source"]
    assert public_receipt["evidence_id"] == "O1" and public_receipt["action"] == COUNT_QUERY
    assert public_receipt["observation"] == COUNT_BODY
    assert tool_receipt["evidence_id"] == "T1" and tool_receipt["tool"] == "calculate"
    assert tool_receipt["observation"]["rounded"] == "6.0"
    delivered = {source["evidence_id"]: source for source in reply.delivered_evidence}
    assert delivered["O1"]["source"] == "main_observation"
    assert delivered["T1"]["source"] == "information_tool"
    assert session.current["actions"] == [COUNT_QUERY] and len(session.receipts) == 1


def test_wrong_answer_uses_modern_answer_check_without_losing_selected_sources(tmp_path):
    wrong = {"action": "ANSWER", "content": "99"}
    correct = {"action": "ANSWER", "content": "12"}
    correction = advice("O1 reports the explicit scalar result 12; the proposed 99 contradicts it.")
    # The second reply lets an old two-step legacy path fail its own contract
    # rather than merely exhausting the scripted transport.
    model = LedgerModel([COUNT_QUERY, wrong, correct], [correction, correction])
    session = database.DatabaseSession(model, plan(), "egab_experience", 0, tmp_path)
    current = public_question()
    action, _ = session.respond(current)
    observe(session, action, COUNT_BODY)

    answer, metadata = session.respond(current)

    assert answer == correct and metadata == {}
    checks = [item for item in session.current["consultations"] if item["trigger"] == "answer_check"]
    assert len(checks) == 1
    check = checks[0]
    assert check["reply"]["status"] == "ok"
    assert check["reply"]["sources"] == ["O1"]
    assert {source["evidence_id"] for source in check["reply"]["delivered_evidence"]} == {"O1"}
    assert check["actor_evidence_ids"] == ["O1"]
    assert check["context"]["task_contract"] == session.task_contract
    assert any(issue["code"] == "scalar_result_mismatch" for issue in
               check["context"]["last_answer_diagnostic"]["blocking_issues"])
    assert check["context"]["last_answer_diagnostic"]["evidence_ids"] == ["O1"]
    assert session.current["last_answer_diagnostic"]["evidence_ids"] == ["Q0:O1"]
    request = model.calls[2]["messages"][1]["content"].split("CALLER CONTEXT", 1)[0]
    assert '"evidence_ids": ["O1"]' in request and "Q0:O1" not in request
    delivered = actor_advice(model.calls[-1]["messages"])
    assert delivered == [check["reply"]]
    assert delivered[0]["delivered_evidence"][0]["observation"] == COUNT_BODY
    assert [call["role"] for call in model.calls] == ["actor", "actor", "helper", "actor"]
    assert session.collaboration.report()["model_calls"] == 1
    assert session.current["actions"] == [COUNT_QUERY, correct]
    assert session.current["unexecuted_answer_checks"] == [wrong]


def test_unavailable_answer_check_can_retry_after_new_actor_proposal(tmp_path):
    wrong = {"action": "ANSWER", "content": "99"}
    correct = {"action": "ANSWER", "content": "12"}
    invalid = advice("An unknown receipt cannot support this answer.", ["O999"])
    correction = advice("O1 reports the scalar result 12.")
    model = LedgerModel([COUNT_QUERY, wrong, correct, correct], [invalid, invalid, correction])
    session = database.DatabaseSession(model, plan(), "egab_experience", 0, tmp_path)
    current = public_question()
    action, _ = session.respond(current)
    observe(session, action, COUNT_BODY)

    assert session.respond(current)[0] == correct

    checks = [item for item in session.current["consultations"] if item["trigger"] == "answer_check"]
    assert [item["reply"]["status"] for item in checks] == ["step_limit", "ok"]
    assert session.answer_checked is True
    assert session.collaboration.model_calls == 3


def test_baseline_and_disabled_semantic_brief_keep_native_actor_inputs(tmp_path):
    requests = []
    for arm, enabled in (("baseline", True), ("egab_experience", False),
                         (database.ENTRY_CONTROL_ARM, True)):
        model = LedgerModel([COUNT_QUERY])
        session = database.DatabaseSession(model, plan(semantic_assistance=enabled), arm, 0, tmp_path)

        assert session.respond(public_question())[0] == COUNT_QUERY

        requests.append(model.calls[0]["messages"])
        assert "task_contract" not in session.current
        assert [call["role"] for call in model.calls] == ["actor"]
        if session.helper is not None:
            assert session.helper.response_validator is None
    assert requests[0] == requests[1] == requests[2]
    assert requests[0] == [{"role": "system", "content": database.ACTOR_INSTRUCTIONS},
                           {"role": "user", "content": public_question().prompt}]
