"""Main-agent authority, two-way help, and full assistance cost accounting."""

from copy import deepcopy
import json

import pytest

from egab import Agent, AgentConfig, CollaborationConfig, EGAB, ModelReply, Tool


class Model:
    def __init__(self, *outputs, usage=None):
        self.outputs = iter(outputs)
        self.requests = []
        self.usage = usage

    def generate(self, messages, *, timeout):
        self.requests.append({"messages": deepcopy(messages), "timeout": timeout})
        output = next(self.outputs)
        if isinstance(output, BaseException):
            raise output
        if callable(output):
            output = output(messages)
        return ModelReply(json.dumps(output) if isinstance(output, dict) else output, usage=self.usage)


def respond(kind, message):
    return {"tool": "respond_to_main_agent", "arguments": {"kind": kind, "message": message}}


def test_lookup_and_clarification_continue_without_touching_main_workspace(tmp_path):
    knowledge = tmp_path / "knowledge"
    knowledge.mkdir()
    (knowledge / "guide.md").write_text("Only the main agent may place items. Identify the target first.")
    model = Model({"tool": "read_file", "arguments": {"path": "guide.md"}},
                  respond("question", "Which cabinet is specified by the task?"),
                  respond("suggestion", "You can place it in cabinet 1, the confirmed target."),
                  usage={"prompt_tokens": 20, "completion_tokens": 5, "total_tokens": 25})
    session = EGAB(model, knowledge=knowledge).start("Place the item in the target cabinet",
                                                   observations={"holding_item": True})
    session.observe(action="inspect cabinet", observation={"visible": ["cabinet 1", "cabinet 2"]})
    assert not model.requests
    first = session.ask("What should I verify before placing the item?")
    assert first.kind == "question" and first.cost["model_calls"] == 2
    assert first.evidence[0]["tool"] == "read_file"
    assert "Identify the target" in json.dumps(first.evidence)
    assert session.pending_question["reply_id"] == first.reply_id
    second = session.ask("The task names cabinet 1", reply_to=first.reply_id)
    assert second.kind == "suggestion" and second.in_reply_to == first.reply_id
    assert session.pending_question is None
    visible = json.dumps(model.requests[-1])
    assert "cabinet 2" in visible and "Which cabinet" in visible and "Identify the target" in visible
    assert session.report()["model_calls"] == 3
    assert session.report()["usage"]["tokens"]["total_tokens"] == 75
    assert session.report()["usage"]["complete"]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["knowledge"]
    assert (knowledge / "guide.md").read_text().startswith("Only the main agent")


def test_main_agent_can_use_help_then_execute_its_own_action_or_ignore_advice(tmp_path):
    support = Model({"tool": "respond_to_main_agent", "arguments": {
        "message": "Pick the red box.", "sources": []}})
    session = EGAB(support).start("Choose the blue box")
    executed = []
    environment = Tool("pick", "Pick a box", {"type": "object", "properties": {
        "color": {"type": "string"}}, "required": ["color"]},
        lambda arguments: executed.append(arguments["color"]) or {"picked": arguments["color"]})

    def main_decision(messages):
        advice = json.loads(messages[-1]["content"])["observation"]["result"]
        assert advice["status"] == "ok" and "red" in advice["message"]
        assert advice["sources"] == [] and "progress" not in advice
        return {"tool": "pick", "arguments": {"color": "blue"}}

    main_model = Model({"tool": "ask_egab", "arguments": {"question": "Any suggestions?"}},
                       main_decision, {"final": "Picked the blue box."})
    baseline = Agent(main_model, tools=[environment, session.as_tool()])
    result = baseline.run("Choose the blue box")
    assert result.status == "completed" and executed == ["blue"]
    assert result.model_calls == 3 and session.report()["model_calls"] == 1
    helper_prompt = json.dumps(support.requests)
    assert '"name": "pick"' not in helper_prompt
    assert "Choose the blue box" in helper_prompt


def test_helper_cannot_execute_main_environment_tools_or_write_files(tmp_path):
    (tmp_path / "sentinel").write_text("preserved")
    model = Model({"tool": "write_file", "arguments": {"path": "sentinel", "content": "changed"}},
                  {"tool": "pick", "arguments": {"color": "red"}},
                  respond("abstain", "Only the main agent can perform that action."))
    reply = EGAB(model, knowledge=tmp_path).start("task").ask("Can you do this action?")
    assert reply.kind == "abstain" and reply.cost["model_calls"] == 3
    assert reply.cost["tool_calls"] == 1  # handoff; invalid tools never invoked.
    assert (tmp_path / "sentinel").read_text() == "preserved"
    assert "Unknown tool: write_file" in json.dumps(model.requests[1])
    assert "Unknown tool: pick" in json.dumps(model.requests[2])


def test_shared_budget_does_not_reset_after_clarification_or_observations():
    model = Model(respond("question", "Which target?"), respond("information", "The target is known."))
    session = EGAB(model, config=CollaborationConfig(max_model_calls=2)).start("task")
    question = session.ask("What is missing?")
    session.observe(action="inspect", observation="blue target")
    answer = session.ask("blue target", reply_to=question.reply_id)
    unavailable = session.ask("More advice?")
    assert answer.kind == "information" and unavailable.kind == "unavailable"
    assert unavailable.status == "call_limit" and unavailable.cost["model_calls"] == 0
    assert len(model.requests) == 2 and session.report()["model_calls"] == 2
    assert session.report()["remaining_model_calls"] == 0


@pytest.mark.parametrize("cap", [0, -1, True, 1.5, "2"])
def test_invalid_request_call_cap_has_no_side_effects(cap):
    model = Model()
    session = EGAB(model).start("Task")
    before = deepcopy(session.events)
    with pytest.raises(ValueError, match="max_model_calls must be a positive integer"):
        session.ask("Help", max_model_calls=cap, context={"should_not_be_stored": True})
    assert session.events == before and not session.history and not model.requests
    assert not session.observations and session.report()["requests"] == 0


def test_request_call_cap_preserves_session_budget_for_a_later_request():
    model = Model({"tool": "unknown_tool", "arguments": {}},
                  respond("question", "What does the latest receipt show?"),
                  usage={"prompt_tokens": 20, "completion_tokens": 5, "total_tokens": 25})
    session = EGAB(model, config=CollaborationConfig(max_model_calls=3)).start("Task")
    first = session.ask("Explore", max_model_calls=1)
    assert first.status == "call_limit" and first.cost["model_calls"] == 1
    assert session.report()["remaining_model_calls"] == 2
    assert session.events[1]["max_model_calls"] == 1
    second = session.ask("Check before submitting", max_model_calls=10)
    assert second.status == "ok" and second.kind == "question"
    assert session.report()["model_calls"] == 2 and session.report()["remaining_model_calls"] == 1
    assert session.report()["usage"]["tokens"]["total_tokens"] == 50


def test_two_step_collaboration_reserves_observation_to_reply_handoff():
    seen = []
    read = Tool("read_public_evidence", "Read registered public evidence", {"type": "object"},
                lambda arguments: seen.append("read") or {"observed": "PUBLIC_TOOL_RESULT_MARKER"})

    def finish(messages):
        assert "FINALIZE THIS REQUEST NOW" in messages[-1]["content"]
        assert "respond_to_main_agent" in messages[-1]["content"]
        assert "PUBLIC_TOOL_RESULT_MARKER" in json.dumps(messages)
        return respond("information", "The registered public result is available.")

    model = Model({"tool": "read_public_evidence", "arguments": {}}, finish)
    session = EGAB(model, tools=[read], config=CollaborationConfig(max_steps=2, max_model_calls=6)).start("Task")
    reply = session.ask("Check the proposed answer", max_model_calls=2)
    assert reply.status == "ok" and seen == ["read"]
    assert reply.cost["model_calls"] == 2 and reply.cost["tool_calls"] == 2
    assert reply.evidence[0]["tool"] == "read_public_evidence"
    assert "PUBLIC_TOOL_RESULT_MARKER" in json.dumps(reply.evidence)
    assert session.report()["remaining_model_calls"] == 4


def test_collaboration_that_ignores_finalization_stays_unavailable_without_second_lookup():
    seen = []
    read = Tool("read_public_evidence", "Read information", {"type": "object"},
                lambda arguments: seen.append("read") or "PUBLIC_OBSERVATION")
    model = Model({"tool": "read_public_evidence", "arguments": {}},
                  {"tool": "read_public_evidence", "arguments": {}})
    session = EGAB(model, tools=[read], config=CollaborationConfig(max_steps=2, max_model_calls=6)).start("Task")
    reply = session.ask("Help")
    assert reply.kind == "unavailable" and reply.status == "step_limit"
    assert seen == ["read"] and reply.cost["model_calls"] == 2 and reply.cost["tool_calls"] == 1
    assert reply.evidence[0]["tool"] == "read_public_evidence"
    assert "FINALIZE THIS REQUEST NOW" in model.requests[-1]["messages"][-1]["content"]


def test_host_validator_rejects_unsafe_advice_without_rewriting_and_accounts_for_retry():
    seen = []

    def validator(arguments, *, task, question, sources, context, prior_replies):
        seen.append(deepcopy((arguments, task, question, sources, context, prior_replies)))
        arguments["message"] = "MUTATED_REPLY"
        sources["O1"]["observation"]["columns"].append("MUTATED_SCHEMA")
        context["untrusted_claim"] = "MUTATED_CONTEXT"
        if seen[-1][0]["message"] == "Drop the required verified filter.":
            return "Preserve the verified condition; inspect its encoding first."
        return None

    model = Model(respond("suggestion", "Drop the required verified filter."),
                  respond("question", "What encoding represents verified reviews?"),
                  usage={"prompt_tokens": 20, "completion_tokens": 5, "total_tokens": 25})
    session = EGAB(model, response_validator=validator,
                   config=CollaborationConfig(max_model_calls=2)).start(
                       "Count verified reviews", observations={"untrusted_claim": "caller supplied"})
    session.observe(action="inspect schema", observation={"columns": ["vrf"]})
    reply = session.ask("Repair the query")
    assert reply.status == "ok" and reply.message == "What encoding represents verified reviews?"
    assert len(seen) == 2 and seen[0][1:3] == ("Count verified reviews", "Repair the query")
    assert seen[0][3]["O1"]["source"] == "main_observation" and seen[0][5] == []
    assert session.history[0]["observation"]["columns"] == ["vrf"]
    assert session.observations["untrusted_claim"] == "caller supplied"
    assert reply.cost["model_calls"] == session.report()["model_calls"] == 2
    assert reply.cost["usage"]["tokens"]["total_tokens"] == 50
    feedback = json.loads(model.requests[1]["messages"][-1]["content"])["observation"]
    assert not feedback["ok"] and "Preserve the verified condition" in feedback["error"]
    validation = [event for event in session.events if event["event"] == "response_validation"]
    assert [event["accepted"] for event in validation] == [False, True]


@pytest.mark.parametrize("failure", ["reject", "exception", "invalid_return"])
def test_legacy_final_cannot_bypass_host_validator(failure):
    def validator(arguments, **context):
        if failure == "exception":
            raise RuntimeError("SECRET_EXCEPTION_MARKER")
        return False if failure == "invalid_return" else "Unsupported conclusion; ask for evidence."

    model = Model({"final": "The task is complete."})
    session = EGAB(model, response_validator=validator).start("Task")
    reply = session.ask("Check the conclusion")
    assert reply.kind == "unavailable" and reply.status == "invalid_advice"
    assert reply.cost["model_calls"] == len(model.requests) == 1
    assert "SECRET_EXCEPTION_MARKER" not in json.dumps(session.events)


def test_noncallable_host_validator_is_rejected_without_model_use():
    model = Model()
    with pytest.raises(ValueError, match="response_validator must be callable"):
        EGAB(model, response_validator=True)
    assert not model.requests


def test_logging_failure_does_not_lose_calls_or_bypass_session_budget():
    def sink(event):
        if event["event"] == "support_event" and event["detail"]["event"] == "model_response":
            raise OSError("logging unavailable")

    model = Model(respond("suggestion", "Check the public observation."),
                  usage={"total_tokens": 25})
    session = EGAB(model, config=CollaborationConfig(max_model_calls=1), event_sink=sink).start("task")
    first = session.ask("Help")
    assert first.kind == "suggestion" and first.cost["model_calls"] == 1
    second = session.ask("More help")
    assert second.kind == "unavailable" and second.status == "call_limit"
    assert len(model.requests) == 1
    report = session.close()
    assert report["model_calls"] == 1 and report["remaining_model_calls"] == 0
    assert report["usage"]["tokens"]["total_tokens"] == 25
    failed_event = next(event for event in session.events if "sink_error_type" in event)
    assert failed_event["detail"]["event"] == "model_response"
    assert report["sink_errors"] == [{"sequence": failed_event["sequence"], "error_type": "OSError"}]


def test_invalid_reply_to_is_rejected_without_state_change_or_model_call():
    model = Model(respond("question", "Which target?"))
    session = EGAB(model).start("task")
    question = session.ask("Help")
    before = deepcopy(session.events)
    with pytest.raises(ValueError, match="pending question"):
        session.ask("answer", reply_to="unknown")
    assert session.events == before and len(model.requests) == 1
    assert session.pending_question["reply_id"] == question.reply_id


def test_assistance_failure_is_optional_and_known_usage_stays_partial():
    model = Model(RuntimeError("model unavailable"), respond("information", "Recovered."),
                  usage={"completion_tokens": 7})
    session = EGAB(model).start("task")
    failed = session.ask("Help")
    assert failed.kind == "unavailable" and failed.status == "model_error"
    recovered = session.ask("Try this separate request")
    assert recovered.kind == "information" and recovered.cost["model_calls"] == 1
    report = session.report()
    assert report["model_calls"] == 2
    assert report["usage"]["tokens"] == {"prompt_tokens": None, "completion_tokens": 7, "total_tokens": None}
    assert report["usage"]["calls_with_token_counts"]["completion_tokens"] == 1
    assert not report["usage"]["complete"]


def test_default_has_no_files_and_sessions_share_no_context_or_budget():
    model = Model(respond("information", "one"), respond("information", "two"))
    egab = EGAB(model)
    first, second = egab.start("private task one"), egab.start("task two")
    first.observe(observation="only in first session")
    first.ask("first request")
    second.ask("second request")
    assert first.task_id != second.task_id
    assert first.report()["model_calls"] == second.report()["model_calls"] == 1
    assert "private task one" not in json.dumps(model.requests[1])
    assert "only in first session" not in json.dumps(model.requests[1])
    assert "read_file" not in json.dumps(model.requests)
    assert not egab.tools


@pytest.mark.parametrize("historical_evidence, error", [
    ([], "historical_evidence must be a dictionary"),
    ({"O1": {"claim": "Cannot impersonate a current receipt"}}, "historical_evidence IDs"),
    ({"M0": {}}, "historical_evidence IDs"),
    ({"Q0:O0": {}}, "historical_evidence IDs"),
    ({"M1": "A public claim"}, "historical_evidence values"),
    ({"M1": {"semantically_verified": "false"}}, "semantically_verified must be a boolean"),
    ({"M1": {"confidence": float("nan")}}, "Out of range float values"),
])
def test_invalid_historical_sources_are_rejected_before_a_session_or_model_call(historical_evidence, error):
    model = Model()
    with pytest.raises(ValueError, match=error):
        EGAB(model).start("Task", historical_evidence=historical_evidence)
    assert not model.requests


def test_historical_sources_are_detached_and_do_not_leak_to_other_sessions():
    model = Model(respond("information", "first"), respond("information", "second"))
    egab = EGAB(model)
    supplied = {"M1": {"claim": "HISTORICAL_SCHEMA_MARKER", "tables": ["items_g1"],
                       "stage": "before_migration", "status": "stale", "semantically_verified": False}}
    first = egab.start("First task", historical_evidence=supplied)
    supplied["M1"]["claim"] = "MUTATED_CLAIM_MARKER"
    supplied["M1"]["tables"].append("MUTATED_TABLE_MARKER")
    first.ask("Review the old schema")
    second = egab.start("Independent task")
    second.ask("Review this task")

    first_request = json.dumps(model.requests[0])
    assert "HISTORICAL_SCHEMA_MARKER" in first_request and "items_g1" in first_request
    assert "MUTATED_CLAIM_MARKER" not in first_request and "MUTATED_TABLE_MARKER" not in first_request
    assert "HISTORICAL_SCHEMA_MARKER" not in json.dumps(model.requests[1])
    assert not first.observation_count and not second.observation_count
    assert first.events[0]["historical_evidence"]["M1"]["source"] == "historical_experience"
    assert first.events[0]["historical_evidence"]["M1"]["tables"] == ["items_g1"]
    assert first.report()["model_calls"] == second.report()["model_calls"] == 1


def test_closing_is_idempotent_and_prevents_further_requests():
    session = EGAB(Model()).start("task")
    assert session.close()["closed"]
    count = len(session.events)
    assert session.close()["closed"] and len(session.events) == count
    with pytest.raises(ValueError, match="closed"):
        session.ask("Help")
    with pytest.raises(ValueError, match="closed"):
        session.observe(observation="late")


def test_latest_large_observation_is_visible_and_evidence_stays_small():
    tool = Tool("search", "Search public evidence", {"type": "object"}, lambda arguments: "SOURCE " * 4000)
    model = Model({"tool": "search", "arguments": {}}, respond("information", "Found public evidence."))
    session = EGAB(model, tools=[tool], config=CollaborationConfig(max_history_chars=300)).start("task")
    session.observe(observation="RECENT-STATE " * 100)
    reply = session.ask("Look up evidence")
    assert reply.kind == "information"
    assert "RECENT-STATE" in json.dumps(model.requests[0])  # visible state retained.
    assert len(json.dumps(reply.evidence)) < 5000
    assert reply.evidence[0]["observation"]["truncated"]


def test_deadline_applies_to_assistance_and_main_agent_can_still_continue(monkeypatch):
    now = [0.0]
    monkeypatch.setattr("scripts.agent.time.monotonic", lambda: now[0])

    def late(messages):
        now[0] = 2
        return respond("suggestion", "late suggestion")

    session = EGAB(Model(late), config=CollaborationConfig(timeout=1)).start("task")
    result = session.ask("Help")
    assert result.kind == "unavailable" and result.status == "timeout"
    session.observe(action="baseline continued", observation="new public evidence")
    assert session.report()["model_calls"] == 1 and not session.closed
