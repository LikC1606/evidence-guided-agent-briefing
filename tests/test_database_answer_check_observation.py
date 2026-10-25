"""Missing answer-check observations through native respond/observe, without inference."""

import json

import pytest

from scripts import benchmark_database as database
from tests.test_database_brief_v11 import LedgerModel, advice
from tests.test_database_entry_control_v10 import observe
from tests.test_database_semantic_v11 import plan as semantic_plan, public_question


FIRST = {"action": "QUERY", "content":
         "SELECT COUNT(*) AS result FROM inventory WHERE datetime(ts,'unixepoch') >= '2022-01-01'"}
SUGGESTED_SQL = ("SELECT COUNT(*) AS result FROM inventory "
                 "WHERE datetime(ts/1000.0,'unixepoch') >= '2022-01-01';")
REPAIR = {"action": "QUERY", "content":
          "SELECT COUNT(*) AS result FROM inventory WHERE datetime(CAST(ts AS REAL)/1000,'unixepoch') >= '2022-01-01'"}
ZERO = {"action": "ANSWER", "content": "0"}
SEVEN = {"action": "ANSWER", "content": "7"}
ZERO_BODY = "Query result:\nresult\n------\n0"
SEVEN_BODY = "Query result:\nresult\n------\n7"
CHECK = ("ANSWER 0 is consistent with the observed count. However, the time unit remains "
         "unresolved. Suggested query: " + SUGGESTED_SQL)


def plan(**changes):
    # Only the reserved answer check can use the helper; pending reminders do
    # not get another request or model call of their own.
    settings = {"helper_requests_per_question": 1, "helper_calls_per_question": 2}
    settings.update(changes)
    return semantic_plan(**settings)


def session_with_count(tmp_path, actions, message=CHECK, *, helper_replies=(), **changes):
    model = LedgerModel([FIRST, *actions], [advice(message), *helper_replies])
    session = database.DatabaseSession(model, plan(**changes), "egab_experience", 0, tmp_path)
    question = public_question()
    first, metadata = session.respond(question)
    assert first == FIRST and metadata == {}
    observe(session, first, ZERO_BODY)
    return model, session, question


def test_pending_check_requires_observation_before_repeated_answer_then_accepts_actor_repair(tmp_path):
    model, session, question = session_with_count(
        tmp_path, [ZERO, ZERO, REPAIR, SEVEN, SEVEN], helper_requests_per_question=2,
        helper_replies=[advice("O2 reports the repaired count 7; the evidence supports submission.", ["O2"])])

    action, metadata = session.respond(question)

    assert action == REPAIR and metadata == {}
    assert session.current["actions"] == [FIRST, REPAIR]
    assert len(session.receipts) == 1  # The host never executes the suggestion.
    assert session.answer_checked is False and session.answer_repairs == 1
    pending, = session.current["answer_check_observations"]
    assert pending["query"] == SUGGESTED_SQL and pending["status"] == "pending"
    assert session.current["answer_rejections"][0]["pending_observation"] == pending
    actor = [call for call in model.calls if call["role"] == "actor"][-1]
    assert "pending missing observation" in json.dumps(actor["messages"])
    assert actor["messages"][0]["content"] == database.ACTOR_INSTRUCTIONS
    assert [call["role"] for call in model.calls] == ["actor", "actor", "helper", "actor", "actor"]

    observe(session, action, SEVEN_BODY)

    # Execution advances the observation target; only a later helper review
    # can complete the check against the original task.
    assert session.answer_check_pending is pending and session.answer_checked is False
    assert pending["status"] == "new_public_observation" and pending["evidence_id"] == "Q0:O2"
    assert "no semantic correctness" in pending["resolution_scope"]
    assert session.respond(question) == (SEVEN, {})
    assert session.answer_check_pending is None and session.answer_checked is True
    assert pending["review_status"] == "reviewed" and pending["review_receipt_count"] == 2
    assert [item["trigger"] for item in session.current["consultations"]] == ["answer_check"] * 2
    assert session.collaboration.model_calls == session.collaboration.requests == 2
    assert not session.current.get("unresolved_answer_submissions")


@pytest.mark.parametrize("body", [
    "Query result:\nERROR: no such column: absent", "Query result:\n(no results)",
])
def test_failed_or_empty_query_does_not_complete_pending_observation(tmp_path, body):
    broken = {"action": "QUERY", "content": "SELECT absent FROM inventory"}
    model, session, question = session_with_count(
        tmp_path, [ZERO, broken, ZERO, REPAIR, SEVEN, SEVEN], helper_requests_per_question=2,
        helper_replies=[advice("O3 reports the repaired count 7; the evidence supports submission.", ["O3"])])
    assert session.respond(question) == (broken, {})
    observe(session, broken, body)
    assert session.answer_check_pending["status"] == "pending" and session.answer_checked is False

    assert session.respond(question) == (REPAIR, {})
    assert session.answer_repairs == 1
    observe(session, REPAIR, SEVEN_BODY)
    assert session.respond(question) == (SEVEN, {})
    assert session.current["answer_check_observations"][0]["evidence_id"] == "Q0:O3"
    assert len([call for call in model.calls if call["role"] == "helper"]) == 2


def test_terminal_receipt_does_not_claim_the_missing_observation_was_completed(tmp_path):
    _, session, question = session_with_count(tmp_path, [ZERO, REPAIR])
    assert session.respond(question) == (REPAIR, {})

    observe(session, REPAIR, SEVEN_BODY, terminal=True)

    assert session.current is None and session.answer_checked is False
    pending, = session.episodes[0]["answer_check_observations"]
    assert pending["status"] == "unresolved_terminal" and "evidence_id" not in pending


def test_already_successfully_observed_suggestion_does_not_reopen_a_check(tmp_path):
    same = "Suggested query: SELECT /* observed */ COUNT(*) AS result FROM inventory WHERE datetime(ts,'unixepoch') >= '2022-01-01';"
    model, session, question = session_with_count(tmp_path, [ZERO, ZERO], same)

    assert session.respond(question) == (ZERO, {})

    assert session.answer_checked is True and session.answer_check_pending is None
    assert not session.current.get("answer_check_observations")
    assert not session.current.get("answer_rejections")
    assert len([call for call in model.calls if call["role"] == "helper"]) == 1
    assert session.current["actions"] == [FIRST, ZERO] and len(session.receipts) == 1


@pytest.mark.parametrize("message", [
    "The current evidence supports submission. Example: `SELECT COUNT(*) FROM inventory;`.",
    "Optional Suggested query: SELECT COUNT(*) FROM inventory;",
    "If useful, Suggested query: SELECT COUNT(*) FROM inventory;",
    "Suggested query: PRAGMA table_info(inventory);",
    "Suggested query: WITH rows AS (SELECT * FROM inventory) SELECT COUNT(*) FROM rows;",
    "Suggested query: SELECT COUNT(*) FROM inventory; Alternative next query: SELECT COUNT(*) FROM other_inventory;",
])
def test_examples_non_selects_and_multiple_alternatives_do_not_become_required_observations(tmp_path, message):
    _, session, question = session_with_count(tmp_path, [ZERO, ZERO], message)

    assert session.respond(question) == (ZERO, {})

    assert session.answer_checked is True and session.answer_check_pending is None
    assert not session.current.get("answer_check_observations")
    assert not session.current.get("answer_rejections")


@pytest.mark.parametrize("changes,answers,repairs,reason", [
    ({"query_budget": 1}, 2, 0, "query_budget_exhausted"),
    ({"max_answer_repairs": 0}, 2, 0, "answer_repair_budget_exhausted"),
    ({"max_answer_repairs": 2}, 4, 2, "answer_repair_budget_exhausted"),
    ({"actor_max_calls_per_question": 3}, 2, 0, "actor_call_budget_exhausted"),
])
def test_exhausted_budgets_submit_with_explicit_unresolved_pending_check(tmp_path, changes, answers, repairs, reason):
    model, session, question = session_with_count(tmp_path, [ZERO] * answers, **changes)

    assert session.respond(question) == (ZERO, {})

    assert session.answer_checked is False and session.answer_repairs == repairs
    assert session.current["answer_check_observations"][0]["status"] == "unresolved_submission"
    unresolved, = session.current["unresolved_answer_submissions"]
    assert unresolved["reason"] == unresolved["pending_observation"]["reason"] == reason
    assert unresolved["pending_observation"]["query"] == SUGGESTED_SQL
    assert len(session.receipts) == 1 and session.current["actions"] == [FIRST, ZERO]
    assert len([call for call in model.calls if call["role"] == "actor"]) == answers + 1
    assert len([call for call in model.calls if call["role"] == "helper"]) == 1


def test_response_timeout_keeps_pending_check_explicit_without_new_calls(tmp_path, monkeypatch):
    now = [0.0]
    monkeypatch.setattr(database.time, "monotonic", lambda: now[0])

    def late_answer(messages):
        now[0] = 59.0
        return ZERO

    model, session, question = session_with_count(tmp_path, [ZERO, late_answer])

    answer, metadata = session.respond(question)

    assert answer == {"action": "ANSWER", "content": ""} and metadata == {"latency_timeout": True}
    assert session.answer_checked is False
    pending, = session.current["answer_check_observations"]
    assert pending["status"] == "unresolved_host_limit" and pending["reason"] == "late_model_response"
    assert len(model.calls) == 4 and session.collaboration.model_calls == 1
