"""Answer-review lifecycle at native respond/observe with disposable public receipts."""

import json

import pytest

from scripts import benchmark_database as database
from tests.test_database_answer_check_observation import (
    CHECK, FIRST, REPAIR, SEVEN, SUGGESTED_SQL, ZERO, ZERO_BODY,
)
from tests.test_database_brief_v11 import LedgerModel, advice
from tests.test_database_entry_control_v10 import observe
from tests.test_database_semantic_v11 import plan, public_question


SAMPLE = {"action": "QUERY", "content": "SELECT label FROM inventory LIMIT 1"}
SAMPLE_BODY = "Query result:\nlabel\n-----\nDesk organizer"
BROKEN = {"action": "QUERY", "content": "SELECT absent FROM inventory"}
ERROR = "Query result:\nERROR: no such column: absent"


def start_with_count(tmp_path, actors, helpers, **changes):
    settings = {"helper_requests_per_question": 2, "helper_calls_per_question": 2}
    settings.update(changes)
    model = LedgerModel([FIRST, *actors], helpers)
    session = database.DatabaseSession(model, plan(**settings), "egab_experience", 0, tmp_path)
    question = public_question()
    assert session.respond(question) == (FIRST, {})
    observe(session, FIRST, ZERO_BODY)
    return model, session, question


def checks(session):
    return [entry for entry in session.current["consultations"] if entry["trigger"] == "answer_check"]


def test_unrelated_success_preserves_target_and_receives_followup_review(tmp_path):
    model, session, question = start_with_count(
        tmp_path, [ZERO, SAMPLE, ZERO, REPAIR], [advice(CHECK), advice(CHECK, ["O1", "O2"])])
    assert session.respond(question) == (SAMPLE, {})
    pending = session.answer_check_pending

    observe(session, SAMPLE, SAMPLE_BODY)

    assert session.answer_checked is False and session.answer_check_pending is pending
    assert pending["query"] == SUGGESTED_SQL and pending["status"] == "new_public_observation"
    assert session.respond(question) == (REPAIR, {})
    assert len(checks(session)) == 2 and checks(session)[-1]["receipt_count"] == 2
    assert pending["review_status"] == "reviewed"
    assert session.answer_check_pending["query"] == SUGGESTED_SQL
    assert session.answer_check_pending["status"] == "pending" and session.answer_checked is False
    helper_text = json.dumps([call["messages"] for call in model.calls if call["role"] == "helper"][-1])
    assert "previous check requested this observation target" in helper_text and SUGGESTED_SQL in helper_text
    assert "Desk organizer" in helper_text
    assert len(session.receipts) == 2 and session.current["actions"] == [FIRST, SAMPLE, REPAIR]


def test_error_after_completed_review_invalidates_check_and_rechecks_same_answer(tmp_path):
    model, session, question = start_with_count(
        tmp_path, [ZERO, BROKEN, ZERO, ZERO],
        [advice("O1 reports 0; the evidence supports submission."),
         advice("O2 is a failed query; O1 remains the observed count 0.", ["O1", "O2"])])
    assert session.respond(question) == (BROKEN, {})
    assert session.answer_checked is True and session.answer_check_pending is None

    observe(session, BROKEN, ERROR)

    assert session.answer_checked is False
    assert session.respond(question) == (ZERO, {})
    assert session.answer_checked is True and len(checks(session)) == 2
    assert checks(session)[-1]["receipt_count"] == 2
    assert session.collaboration.model_calls == session.collaboration.requests == 2
    assert session.answer_repairs == 0
    assert [call["role"] for call in model.calls].count("helper") == 2


def test_errors_after_observation_progress_do_not_suppress_followup_check(tmp_path):
    another = {"action": "QUERY", "content": "SELECT other_absent FROM inventory"}
    model, session, question = start_with_count(
        tmp_path, [ZERO, SAMPLE, BROKEN, another, ZERO, REPAIR],
        [advice(CHECK), advice(CHECK, ["O1", "O2", "O3", "O4"])])
    assert session.respond(question) == (SAMPLE, {})
    pending = session.answer_check_pending
    observe(session, SAMPLE, SAMPLE_BODY)
    for query, body in ((BROKEN, ERROR), (another, ERROR.replace("absent", "other_absent"))):
        assert session.respond(question) == (query, {})
        observe(session, query, body)
        assert session.answer_checked is False and session.answer_check_pending is pending

    assert session.respond(question) == (REPAIR, {})
    assert len(checks(session)) == 2 and checks(session)[-1]["receipt_count"] == 4
    assert session.collaboration.model_calls == session.collaboration.requests == 2
    assert session.answer_repairs == 0
    assert len(session.receipts) == 4
    helper_text = json.dumps([call["messages"] for call in model.calls if call["role"] == "helper"][-1])
    assert "no such column: absent" in helper_text and "no such column: other_absent" in helper_text


def test_progress_without_remaining_helper_budget_stays_explicitly_unresolved(tmp_path):
    model, session, question = start_with_count(
        tmp_path, [ZERO, SAMPLE, SEVEN, SEVEN, SEVEN], [advice(CHECK)],
        helper_requests_per_question=1, helper_calls_per_question=1)
    assert session.respond(question) == (SAMPLE, {})
    observe(session, SAMPLE, SAMPLE_BODY)

    assert session.respond(question) == (SEVEN, {})

    assert session.answer_checked is False and session.answer_repairs == 2
    assert session.answer_check_pending["status"] == "unresolved_submission"
    unresolved, = session.current["unresolved_answer_submissions"]
    assert unresolved["reason"] == "answer_repair_budget_exhausted"
    assert unresolved["pending_observation"]["query"] == SUGGESTED_SQL
    assert unresolved["pending_observation"]["evidence_id"] == "Q0:O2"
    assert len(checks(session)) == 1 and len(session.receipts) == 2
    assert session.collaboration.model_calls == session.collaboration.requests == 1
    assert len([call for call in model.calls if call["role"] == "actor"]) == 6


@pytest.mark.parametrize("terminal", [False, True])
def test_unreviewed_progress_remains_unresolved_on_host_or_terminal_limit(tmp_path, terminal):
    _, session, question = start_with_count(tmp_path, [ZERO, SAMPLE], [advice(CHECK)])
    assert session.respond(question) == (SAMPLE, {})
    pending = session.answer_check_pending
    observe(session, SAMPLE, SAMPLE_BODY)
    if terminal:
        observe(session, ZERO, "Synthetic terminal receipt.", terminal=True)
        assert pending["status"] == "unresolved_terminal"
    else:
        session.plan["actor_max_calls_per_question"] = session.current["actor_calls"]
        assert session.respond(question)[1] == {"latency_timeout": True}
        assert pending["status"] == "unresolved_host_limit"
    assert session.answer_checked is False
