"""Optional pre-action help through session and stdio seams.

Scripted local models check when help runs and what it can affect. These checks
do not establish the quality of suggestions from a real model.
"""

from copy import deepcopy
import json

import pytest

from egab import CollaborationConfig, EGAB
from scripts.database_evidence import annotate_receipt
from tests.test_collaboration_agent import Model
from tests.test_run_collaboration import cli, cli_env, endpoint, responses


FAILED_ACTION = {"action": "QUERY", "content": "SELECT missing FROM items"}
FAILED_OBSERVATION = "ERROR: no such column: missing"
CANDIDATE = {"action": "QUERY", "content": "PRAGMA table_info(items)"}
CONTEXT = {"queries_remaining": 10, "actor_calls_remaining": 20}
SCHEMA_OBSERVATION = (
    "Query result:\n\ncid | name | type | notnull | dflt_value | pk\n"
    "----+------+-------+---------+------------+---\n"
    "0 | cost | REAL | 0 | NULL | 0"
)


def suggestion(message="The current error identifies a missing column.", sources=("O1",)):
    return {"tool": "respond_to_main_agent", "arguments": {
        "message": message, "sources": list(sources)}}


def start(model, *, with_schema=False, **configuration):
    history = ({"Q0:O1": {**annotate_receipt(CANDIDATE, SCHEMA_OBSERVATION),
                           "stage": "clbench-database", "status": "current"}}
               if with_schema else None)
    return EGAB(model, config=CollaborationConfig(**configuration)).start(
        "Inspect the public items schema before answering.", environment_id="clbench-database",
        historical_evidence=history)


def observe_error(session):
    session.observe(action=FAILED_ACTION, observation=FAILED_OBSERVATION)


def test_no_information_is_silent_and_observe_never_runs_the_model():
    model = Model()
    with start(model) as session:
        assert session.brief() is None
        assert session.brief() is None
        observe_error(session)
        assert session.report()["model_calls"] == 0
        assert model.requests == []
    assert model.requests == []


@pytest.mark.parametrize("candidate", [None, CANDIDATE])
def test_same_evidence_and_candidate_are_delivered_only_once_without_execution(candidate):
    model = Model(suggestion())
    with start(model, with_schema=True) as session:
        observe_error(session)
        receipts = deepcopy(session.public_receipts)
        reply = session.brief(candidate=candidate, context=CONTEXT, max_model_calls=1)
        assert reply.status == "ok" and reply.sources == ["O1"]
        assert session.brief(candidate=candidate, context=CONTEXT, max_model_calls=1) is None
        assert len(model.requests) == session.report()["model_calls"] == 1
        # Proposing SQL does not execute an environment action or make a receipt.
        assert session.public_receipts == receipts
        assert session.observation_count == 1


def test_new_historical_information_can_be_delivered_before_any_environment_action():
    model = Model(suggestion("An earlier schema lists items.cost; verify it before reuse.", ["M1"]))
    history = {"M1": {"claim": "Earlier items columns include cost.",
                      "stage": "earlier", "status": "stale", "semantically_verified": False}}
    with EGAB(model).start("Inspect items costs.", historical_evidence=history) as session:
        reply = session.brief(context=CONTEXT)
        assert reply.status == "ok" and reply.sources == ["M1"]
        assert reply.to_dict()["delivered_evidence"][0]["status"] == "stale"
        assert session.brief(context=CONTEXT) is None
        assert session.public_receipts == []
    assert len(model.requests) == 1


@pytest.mark.parametrize("remaining", ["queries_remaining", "actor_calls_remaining"])
def test_no_remaining_environment_or_actor_budget_silences_brief_but_not_chat(remaining):
    model = Model(suggestion("The error can still be discussed without another query."))
    with start(model, with_schema=True) as session:
        observe_error(session)
        assert session.brief(context={**CONTEXT, remaining: 0}) is None
        assert model.requests == []
        assert session.chat("Explain the observed error without requesting an action.").status == "ok"
    assert len(model.requests) == 1


@pytest.mark.parametrize("first", ["brief", "chat"])
@pytest.mark.parametrize("configuration", [{"max_model_calls": 1}, {"max_requests": 1}])
def test_brief_and_chat_share_call_and_request_budgets(first, configuration):
    model = Model(suggestion())
    with start(model, with_schema=True, **configuration) as session:
        observe_error(session)
        if first == "brief":
            assert session.brief(context=CONTEXT).status == "ok"
            assert session.chat("Discuss this error further.").status in {"call_limit", "request_limit"}
        else:
            assert session.chat("Explain the observed error.").status == "ok"
            assert session.brief(context=CONTEXT) is None
        assert session.report()["model_calls"] == len(model.requests) == 1


def test_chat_already_covering_the_receipt_and_candidate_silences_automatic_help():
    model = Model(suggestion())
    with start(model, with_schema=True, max_model_calls=4) as session:
        observe_error(session)
        assert session.chat("Discuss this proposed schema inspection.",
                            candidate=CANDIDATE, context=CONTEXT).status == "ok"
        assert session.report()["remaining_model_calls"] == 3
        assert session.brief(candidate=CANDIDATE, context=CONTEXT) is None
        assert session.report()["remaining_model_calls"] == 3
    assert len(model.requests) == 1


def test_brief_does_not_extend_the_shared_deadline(monkeypatch):
    now = [100.0]
    monkeypatch.setattr("scripts.collaboration_agent.time.monotonic", lambda: now[0])
    model = Model(suggestion())
    with start(model, with_schema=True, timeout=2) as session:
        observe_error(session)
        assert session.brief(context=CONTEXT).status == "ok"
        now[0] = 103.0
        session.observe(action=CANDIDATE, observation=SCHEMA_OBSERVATION)
        session.observe(action={"action": "QUERY", "content": "SELECT absent FROM items"},
                        observation="ERROR: no such column: absent")
        assert session.brief(context=CONTEXT) is None
        assert session.chat("Can this task continue?").status == "timeout"
        assert session.report()["model_calls"] == len(model.requests) == 1


def test_closed_session_rejects_brief_without_a_model_call():
    model = Model()
    session = start(model)
    session.close()
    with pytest.raises(ValueError, match="closed"):
        session.brief()
    assert model.requests == []


def test_stdio_brief_returns_null_or_a_public_reply_and_chat_still_works(tmp_path, cli_env):
    def respond(request, turn):
        visible = json.dumps(request["messages"])
        assert FAILED_OBSERVATION in visible
        if turn == 2:
            assert "EXPLICIT_CHAT_AFTER_BRIEF" in visible
        return suggestion()

    commands = [
        {"op": "start", "task": "Inspect items schema.", "environment_id": "clbench-database"},
        {"op": "brief"},
        {"op": "observe", "action": CANDIDATE, "observation": SCHEMA_OBSERVATION},
        {"op": "observe", "action": FAILED_ACTION, "observation": FAILED_OBSERVATION},
        {"op": "brief", "candidate": CANDIDATE, "context": CONTEXT, "max_model_calls": 1},
        {"op": "brief", "candidate": CANDIDATE, "context": CONTEXT, "max_model_calls": 1},
        {"op": "chat", "question": "EXPLICIT_CHAT_AFTER_BRIEF"},
        {"op": "close"},
    ]
    with endpoint(respond) as (url, requests):
        output = responses(cli(commands, tmp_path, {
            **cli_env, "EGAB_BASE_URL": url, "EGAB_MODEL": "synthetic-brief-fixture"},
            ["--max-model-calls", "2", "--max-steps", "1"]))
    assert all(item["ok"] for item in output)
    assert output[1]["result"] is output[5]["result"] is None
    for index in (4, 6):
        reply = output[index]["result"]
        assert set(reply) == {"reply_id", "status", "message", "sources", "delivered_evidence"}
        assert reply["status"] == "ok" and reply["sources"] == ["O1"]
    assert output[-1]["result"]["model_calls"] == len(requests) == 2


def test_stdio_brief_validates_arguments_and_session_order_without_calls(tmp_path, cli_env):
    commands = [
        {"op": "brief"},
        {"op": "start", "task": "No public evidence yet."},
        {"op": "brief", "question": "brief takes no question"},
        {"op": "brief", "max_model_calls": 0},
        {"op": "brief", "context": []},
        {"op": "brief"},
        {"op": "close"},
        {"op": "brief"},
    ]
    with endpoint(lambda request, turn: suggestion()) as (url, requests):
        output = responses(cli(commands, tmp_path, {
            **cli_env, "EGAB_BASE_URL": url, "EGAB_MODEL": "synthetic-brief-fixture"}))
    assert [item["ok"] for item in output] == [False, True, False, False, False, True, True, False]
    assert output[5]["result"] is None
    assert requests == []
