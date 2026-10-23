"""Exercise the helper contract through real conversation entry points."""

from copy import deepcopy
import json

import pytest

from egab import CollaborationConfig, EGAB
from scripts.benchmark_alfworld import actor_conversation
from tests.test_collaboration_agent import Model
from tests.test_run_collaboration import cli, cli_env, endpoint, responses


def reply(message="What units does the task require?", sources=()):
    return {"tool": "respond_to_main_agent", "arguments": {
        "message": message, "sources": list(sources)}}


def copy_repair_example(messages):
    feedback = json.loads(messages[-1]["content"])
    assert feedback["tool"] == "respond_to_main_agent"
    assert feedback["observation"]["ok"] is False
    error = feedback["observation"]["error"]
    return json.loads(error.split("Minimal reply: ", 1)[1].splitlines()[0])


@pytest.mark.parametrize("entry", ["chat", "tool", "stdio", "legacy"])
def test_copying_the_actual_repair_example_delivers_a_valid_reply(entry, tmp_path, cli_env):
    # This is the v8b failure trigger. The correction comes verbatim from the
    # host feedback, including its tool envelope, rather than a scripted fix.
    invalid = {"tool": "respond_to_main_agent", "arguments": {
        "kind": "need_observation", "message": "Inspect the public response."}}
    if entry == "stdio":
        def respond(request, turn):
            return invalid if turn == 1 else copy_repair_example(request["messages"])

        with endpoint(respond) as (url, requests):
            output = responses(cli([
                {"op": "start", "task": "Inspect the public response", "environment_id": "api"},
                {"op": "chat", "question": "What is missing?"}, {"op": "close"},
            ], tmp_path, {**cli_env, "EGAB_BASE_URL": url, "EGAB_MODEL": "fixture"}))
        assert all(item["ok"] for item in output) and len(requests) == 2
        data = output[1]["result"]
    else:
        model = Model(invalid, copy_repair_example,
                      usage={"prompt_tokens": 8, "completion_tokens": 2, "total_tokens": 10})
        session = EGAB(model, config=CollaborationConfig(max_steps=2)).start("Inspect a public response")
        if entry == "tool":
            data = session.as_tool().execute({"question": "What is missing?"})
        else:
            data = (session.ask if entry == "legacy" else session.chat)("What is missing?").to_dict()
        assert session.report()["usage"]["tokens"]["total_tokens"] == 20
        assert len(model.requests) == 2
    assert data["status"] == "ok" and data["message"] == "What observation is missing?"
    assert data["sources"] == []
    if entry == "legacy":
        assert data["cost"]["model_calls"] == 2 and data["kind"] == "question"
    else:
        assert set(data) == {"reply_id", "status", "message", "sources", "delivered_evidence"}
        report = output[-1]["result"] if entry == "stdio" else session.report()
        assert report["model_calls"] == 2


def test_chat_cites_current_and_qualified_historical_sources_without_a_progress_form():
    historical = {
        "M1": {"claim": "An earlier response used milliseconds", "stage": "old", "status": "stale",
               "evidence_ids": ["Q0:O1"], "semantically_verified": False},
        "Q0:O1": {"observation": {"unit": "ms"}, "stage": "old", "status": "stale",
                  "semantically_verified": False},
    }
    message = "O1 reports seconds. The old millisecond example is stale; confirm the required output units."
    session = EGAB(Model(reply(message, ["O1", "M1"]))).start(
        "Inspect response units", historical_evidence=historical)
    session.observe(action="Read response", observation={"unit": "s"})
    result = session.chat("What units can I use?")
    assert result.status == "ok" and result.message == message
    assert result.sources == ["O1", "M1"] == result.delivery["cited_ids"]
    delivered = {item["evidence_id"]: item for item in result.delivered_evidence}
    assert set(delivered) == {"O1", "M1", "Q0:O1"}
    assert delivered["O1"]["observation"] == {"unit": "s"}
    assert delivered["M1"]["status"] == "stale"
    assert delivered["Q0:O1"]["semantically_verified"] is False
    assert result.progress is result.scope is result.request is None
    assert result.unknowns == [] and session.pending_request is session.pending_question is None
    assert session.report()["jobs"][0]["observation_requests"] == []


@pytest.mark.parametrize("arguments, diagnostic", [
    ({"message": "Unsupported source", "sources": ["O999"]}, "Unknown or omitted"),
    ({"message": "Too many sources", "sources": ["O1"] * 9}, "too many items"),
    ({"message": "Malformed sources", "sources": "O1"}, "expected array"),
    ({"message": "   ", "sources": []}, "nonempty string"),
])
def test_invalid_sources_are_rejected_without_rewriting_or_hidden_calls(arguments, diagnostic):
    def correct(messages):
        feedback = json.loads(messages[-1]["content"])["observation"]
        assert diagnostic in feedback["error"]
        return reply("The visible response reports seconds.", ["O1"])

    model = Model({"tool": "respond_to_main_agent", "arguments": arguments}, correct)
    session = EGAB(model, config=CollaborationConfig(max_steps=2, max_model_calls=2)).start("Inspect units")
    session.observe(action="Read", observation={"unit": "s"})
    result = session.chat("Which unit is observed?")
    assert result.status == "ok" and result.sources == ["O1"]
    assert result.cost["model_calls"] == 2 and len(model.requests) == 2
    assert session.chat("Another question").status == "call_limit"


def test_host_policy_receives_the_new_contract_and_cannot_mutate_evidence_or_message():
    seen = []

    def validate(arguments, **context):
        seen.append(deepcopy((arguments, context)))
        arguments["message"] = "Policy mutation"
        context["sources"]["O1"]["observation"]["unit"] = "changed"
        if len(seen) == 1:
            return "State the observed unit and its limits."

    model = Model(reply("The whole task is complete.", ["O1"]),
                  reply("Only the response's unit is known.", ["O1"]))
    session = EGAB(model, response_validator=validate).start("Inspect units")
    session.observe(action="Read", observation={"unit": "s"})
    result = session.as_tool().execute({"question": "What is supported?", "candidate": {"unit": "s"}})
    assert result["status"] == "ok" and result["message"] == "Only the response's unit is known."
    assert all(set(arguments) == {"message", "sources"} for arguments, _ in seen)
    assert result["delivered_evidence"][0]["observation"] == {"unit": "s"}
    assert session.report()["model_calls"] == 2


def test_switching_from_legacy_wait_to_chat_keeps_budget_deadline_and_receipts(monkeypatch):
    now = [10.0]
    monkeypatch.setattr("scripts.collaboration_agent.time.monotonic", lambda: now[0])
    legacy = {"tool": "respond_to_main_agent", "arguments": {
        "kind": "need_observation", "message": "Inspect the pagination flag.", "request": {
            "gap": "Unknown pagination", "why": "Decide whether to continue", "observation": "Read has_next"}}}
    model = Model(legacy, reply("This unrelated receipt does not establish pagination.", ["O1"]),
                  reply("The pagination remains unknown."),
                  usage={"prompt_tokens": 8, "completion_tokens": 2, "total_tokens": 10})
    session = EGAB(model, config=CollaborationConfig(timeout=5, max_model_calls=3)).start("Inspect pagination")
    first = session.ask("What should I inspect?")
    session.observe(action="Read something else", observation={"status": 200})
    now[0] = 12
    second = session.chat("Discuss this unrelated observation.")
    assert second.status == "ok" and second.request is None
    record = session.report()["jobs"][0]["observation_requests"][0]
    assert record["status"] == "discussed" and record["response_evidence_ids"] == []
    # A late explicit legacy response is stored without reopening the retired job.
    session.observe(action="Read has_next", observation=True, response_to=first.request.id)
    assert session.report()["jobs"][0]["observation_requests"][0]["status"] == "late_observed"
    third = session.as_tool().execute({"question": "What remains?"})
    assert third["status"] == "ok" and all(job["deadline"] == 15 for job in session.report()["jobs"])
    assert session.report()["usage"]["tokens"]["total_tokens"] == 30
    assert session.ask("Can the legacy entry reset my budget?").status == "call_limit"
    assert len(model.requests) == 3 and session.report()["remaining_model_calls"] == 0


def test_chat_final_string_cannot_bypass_required_sources():
    model = Model({"final": "Unsupported uncited conclusion"})
    result = EGAB(model).start("Inspect public evidence").chat("What is known?")
    assert result.status == "invalid_advice" and result.kind == "unavailable"
    assert "Unsupported uncited conclusion" not in result.message
    assert result.sources == [] and len(model.requests) == 1
    assert '{"final":' not in model.requests[0]["messages"][0]["content"]


def test_information_lookup_can_finish_with_the_example_in_its_last_step(tmp_path):
    (tmp_path / "guide.md").write_text("Only has_next=false marks the final page.")

    def finish(messages):
        definitions = json.loads(messages[-1]["content"].split("\nAllowed handoff tools:\n", 1)[1])
        assert len(definitions) == 1
        action = json.loads(definitions[0]["description"].split("Complete reply example: ", 1)[1])
        action["arguments"]["message"] = "The guide says only has_next=false marks the final page."
        action["arguments"]["sources"] = ["T1"]
        return action

    model = Model({"tool": "read_file", "arguments": {"path": "guide.md"}}, finish)
    session = EGAB(model, knowledge=tmp_path, config=CollaborationConfig(max_steps=2)).start("Inspect pagination")
    result = session.chat("Read guide.md, then explain the pagination rule.")
    assert result.status == "ok" and result.sources == ["T1"] and result.cost["model_calls"] == 2
    assert result.delivered_evidence[0]["tool"] == "read_file"
    assert "has_next=false" in json.dumps(result.delivered_evidence)


def test_information_tool_sources_are_registered_citable_and_readable(tmp_path):
    (tmp_path / "guide.md").write_text("Only has_next=false marks the final page.")

    def cite_lookup(messages):
        result = json.loads(messages[-2]["content"])["observation"]["result"]
        assert result["evidence_id"] == "T1" and result["source"] == "information_tool"
        return reply("The guide says has_next=false marks the final page.", [result["evidence_id"]])

    model = Model({"tool": "read_file", "arguments": {"path": "guide.md"}}, cite_lookup,
                  reply("The same public guide still applies to this discussion.", ["T1"]))
    session = EGAB(model, knowledge=tmp_path, config=CollaborationConfig(max_steps=2)).start("Inspect pagination")
    first = session.chat("Read guide.md and cite its rule.")
    assert first.status == "ok" and first.sources == ["T1"]
    assert first.delivery["delivered_ids"] == ["T1"]
    assert first.delivered_evidence[0]["observation"]["content"].startswith("Only has_next=false")
    readback = session.tools["read_public_evidence"].execute({"evidence_id": "T1"})
    assert readback["source"]["tool"] == "read_file"
    assert readback["source"]["arguments"] == {"path": "guide.md"}
    second = session.chat("What rule did the guide state?")
    assert second.status == "ok" and second.sources == ["T1"]


def test_household_projection_keeps_citations_and_their_delivered_bodies():
    source = {"evidence_id": "O1", "source": "main_observation", "observation": "The drawer is closed."}
    value = {"reply_id": "reply-1", "kind": "information", "message": "The drawer is closed.",
             "sources": ["O1"], "delivered_evidence": [source]}
    rendered = json.loads(actor_conversation([{"question": "Can I inspect its contents?", "reply": value}]))
    projected = rendered["recent"][0]["reply"]
    assert projected["sources"] == ["O1"] and projected["delivered_evidence"] == [source]
