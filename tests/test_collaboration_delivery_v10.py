"""Public, synthetic checks for one bounded collaboration delivery contract.

These use the caller's chat/tool/stdio interfaces and local model adapters. They
exercise delivery mechanics, not the quality of a real model's advice.
"""

from copy import deepcopy
import json

import pytest

from egab import CollaborationConfig, EGAB, Tool
from tests.test_collaboration_agent import Model
from tests.test_run_collaboration import cli, cli_env, endpoint, responses


PUBLIC_FIELDS = {"reply_id", "status", "message", "sources", "delivered_evidence"}


def reply(message, sources=()):
    return {"tool": "respond_to_main_agent", "arguments": {
        "message": message, "sources": list(sources)}}


def encoded(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def historical_sources(body_chars=750):
    """Eight explicitly cited indexes share six distinct public source bodies."""
    history = {}
    dependencies = [[1], [2], [3], [4], [5], [6], [1, 2], [5, 6]]
    for index, dependencies_ in enumerate(dependencies, 1):
        history[f"M{index}"] = {
            "claim": f"UNIQUE_INDEX_BODY_{index}: Earlier schema evidence requires revalidation. " + "m" * 90,
            "evidence_ids": [f"Q0:O{dependency}" for dependency in dependencies_],
            "stage": "previous-schema", "status": "stale", "semantically_verified": False,
            "property_verification": {"scope": "earlier schema structure only", "verified": True,
                                      "current_task_verified": False},
        }
    for index in range(1, 7):
        history[f"Q0:O{index}"] = {
            "public_text": f"UNIQUE_RECEIPT_BODY_{index}: " + "q" * body_chars,
            "stage": "previous-schema", "status": "stale", "outcome": "success",
            "semantically_verified": False,
            "property_verification": {"scope": "public schema in the previous environment",
                                      "verified": True, "current_task_verified": False},
            "revalidation": "Reinspect current schema; this does not establish present task completion.",
        }
    return history


def run_conversation(entry, tmp_path, cli_env, outputs, *, questions=None,
                     historical=None, knowledge=None, tools=None, **configuration):
    questions = questions or ["Which public evidence can help?"]
    if entry == "stdio":
        assert tools is None, "The stdio interface exposes knowledge files, not arbitrary Python tools."
        actions = iter(outputs)

        def respond(request, turn):
            action = next(actions)
            return action(request["messages"]) if callable(action) else action

        args = []
        for name, value in configuration.items():
            args.extend(["--" + name.replace("_", "-"), str(value)])
        if knowledge is not None:
            args.extend(["--knowledge", str(knowledge)])
        commands = [{"op": "start", "task": "Inspect synthetic public supporting material",
                     "historical_evidence": historical or {}}]
        commands.extend({"op": "chat", "question": question} for question in questions)
        commands.append({"op": "close"})
        with endpoint(respond) as (url, requests):
            output = responses(cli(commands, tmp_path, {
                **cli_env, "EGAB_BASE_URL": url, "EGAB_MODEL": "synthetic-delivery-fixture"}, args))
        assert all(item["ok"] for item in output)
        return [item["result"] for item in output if item["op"] == "chat"], output[-1]["result"], requests

    model = Model(*outputs, usage={"prompt_tokens": 10, "completion_tokens": 3, "total_tokens": 13})
    session = EGAB(model, knowledge=knowledge, tools=tools,
                   config=CollaborationConfig(**configuration)).start(
        "Inspect synthetic public supporting material", historical_evidence=historical)
    results = []
    with session:
        for question in questions:
            if entry == "tool":
                results.append(session.as_tool().execute({"question": question}))
            else:
                assert entry == "chat"
                results.append(session.chat(question).to_dict())
    return results, session.report(), model.requests


def assert_public_reply(result):
    assert set(result) == PUBLIC_FIELDS
    assert isinstance(result["reply_id"], str) and result["reply_id"]
    assert len(encoded(result)) <= 12000


@pytest.mark.parametrize("entry", ["chat", "tool", "stdio"])
def test_eight_citations_deliver_fourteen_complete_bodies_once(entry, tmp_path, cli_env):
    historical = historical_sources()
    citations = [f"M{index}" for index in range(1, 9)]
    message = "These earlier schema sources are stale and require current revalidation."
    results, report, requests = run_conversation(
        entry, tmp_path, cli_env, [reply(message, citations)], historical=historical)
    result = results[0]
    assert_public_reply(result)
    assert result["status"] == "ok" and result["message"] == message
    assert result["sources"] == citations
    delivered = result["delivered_evidence"]
    by_id = {item["evidence_id"]: item for item in delivered}
    assert len(delivered) == len(by_id) == 14
    assert set(by_id) == set(historical)
    for identifier, original in historical.items():
        assert by_id[identifier] == {
            **original, "evidence_id": identifier, "source": "historical_experience"}
    public = encoded(result)
    for index in range(1, 9):
        assert public.count(f"UNIQUE_INDEX_BODY_{index}:") == 1
    for index in range(1, 7):
        assert public.count(f"UNIQUE_RECEIPT_BODY_{index}:") == 1
    # The supported content fits as one canonical body table. The former two
    # public containers alone exceed the budget even without diagnostics.
    assert len(encoded({"evidence": delivered, "delivered_evidence": delivered})) > 12000
    assert report["model_calls"] == len(requests) == 1
    assert report["usage"]["tokens"]["total_tokens"] == 13


@pytest.mark.parametrize("entry", ["chat", "tool", "stdio"])
def test_delivery_overflow_can_be_corrected_within_the_existing_two_calls(entry, tmp_path, cli_env):
    historical = historical_sources(body_chars=2300)
    citations = [f"M{index}" for index in range(1, 9)]
    unsupported_message = "All eight earlier schemas establish the current task's result."

    def narrow_after_feedback(messages):
        feedback = tool_feedback(messages, "respond_to_main_agent")
        assert feedback["ok"] is False
        assert "delivery budget" in feedback["error"]
        return reply("M1 is earlier schema evidence only; revalidate it before reuse.", ["M1"])

    results, report, requests = run_conversation(
        entry, tmp_path, cli_env,
        [reply(unsupported_message, citations), narrow_after_feedback],
        questions=["Compare the earlier schemas.", "Another consultation after the call budget."],
        historical=historical, max_steps=2, max_model_calls=2)
    first, exhausted = results
    assert_public_reply(first)
    assert first["status"] == "ok" and first["sources"] == ["M1"]
    assert {item["evidence_id"] for item in first["delivered_evidence"]} == {"M1", "Q0:O1"}
    assert unsupported_message not in encoded(first)
    assert_public_reply(exhausted)
    assert exhausted["status"] == "call_limit"
    assert exhausted["sources"] == exhausted["delivered_evidence"] == []
    assert report["model_calls"] == len(requests) == 2
    assert report["usage"]["tokens"]["total_tokens"] == 26


@pytest.mark.parametrize("entry", ["chat", "tool", "stdio"])
def test_overflow_without_a_correction_step_delivers_no_unsupported_conclusion(entry, tmp_path, cli_env):
    unsupported_message = "This oversized bundle proves the task is complete."
    results, report, requests = run_conversation(
        entry, tmp_path, cli_env,
        [reply(unsupported_message, [f"M{index}" for index in range(1, 9)])],
        historical=historical_sources(body_chars=2300), max_steps=1, max_model_calls=1)
    result = results[0]
    assert_public_reply(result)
    assert result["status"] == "delivery_limit"
    assert result["sources"] == result["delivered_evidence"] == []
    assert unsupported_message not in encoded(result)
    assert report["model_calls"] == len(requests) == 1
    assert report["usage"]["tokens"]["total_tokens"] == 13


@pytest.mark.parametrize("entry", ["chat", "tool", "stdio"])
def test_explicit_tool_source_remains_visible_and_citable_in_the_next_chat(entry, tmp_path, cli_env):
    body = "PUBLIC_GUIDE_V10: Only has_next=false marks the final page."
    (tmp_path / "guide.md").write_text(body)

    def cite_first(messages):
        feedback = tool_feedback(messages, "read_file")
        assert feedback["ok"] is True and feedback["result"]["evidence_id"] == "T1"
        return reply("The guide describes the final-page flag.", ["T1"])

    def discuss_without_another_lookup(messages):
        visible = encoded(messages)
        assert body in visible
        assert "[T1] Information source:" in visible and "[T1] Historical source:" not in visible
        return reply("The same public guide says has_next=false marks the final page.", ["T1"])

    results, report, requests = run_conversation(
        entry, tmp_path, cli_env,
        [{"tool": "read_file", "arguments": {"path": "guide.md"}},
         cite_first, discuss_without_another_lookup],
        questions=["Read guide.md and cite its rule.", "What did that public guide say?"],
        knowledge=tmp_path, max_steps=2, max_model_calls=3)
    for result in results:
        assert_public_reply(result)
        assert result["status"] == "ok" and result["sources"] == ["T1"]
        assert len(result["delivered_evidence"]) == 1
        source = result["delivered_evidence"][0]
        assert source["source"] == "information_tool" and source["tool"] == "read_file"
        assert source["observation"]["content"] == body
    assert report["model_calls"] == len(requests) == 3
    assert report["usage"]["tokens"]["total_tokens"] == 39


def tool_feedback(messages, name):
    for message in reversed(messages):
        if message["role"] != "user":
            continue
        try:
            value = json.loads(message["content"])
        except ValueError:
            continue
        if isinstance(value, dict) and value.get("tool") == name:
            return value["observation"]
    raise AssertionError(f"No visible tool feedback for {name}")


@pytest.mark.parametrize("entry", ["chat", "tool"])
def test_readback_excerpt_survives_a_new_chat_without_restoring_unseen_middle(entry, tmp_path, cli_env):
    # A Python lookup tool can return >12k. The CLI's read_file tool itself caps
    # its result at 12k, so it cannot exercise this two-stage omission fixture.
    hidden, tail = "NEVER_VISIBLE_MIDDLE_V10", "READBACK_VISIBLE_TAIL_V10"
    body = {"text": "PUBLIC_HEAD_V10 " + "x" * 15000 + hidden + "y" * 5000 + tail}
    lookup = Tool("lookup", "Read a synthetic public document", {
        "type": "object", "properties": {}, "additionalProperties": False},
        lambda arguments: deepcopy(body))

    def read_again(messages):
        visible = encoded(messages)
        assert hidden not in visible and tail not in visible
        assert "T1" in encoded(tool_feedback(messages, "lookup"))
        return {"tool": "read_public_evidence", "arguments": {"evidence_id": "T1"}}

    def cite_readback(messages):
        feedback = tool_feedback(messages, "read_public_evidence")
        assert feedback["ok"] is True and tail in encoded(feedback)
        assert hidden not in encoded(messages)
        return reply("The public document is visible as an incomplete excerpt.", ["T1"])

    def discuss_excerpt(messages):
        visible = encoded(messages)
        assert tail in visible and hidden not in visible
        assert "[T1] Information source:" in visible
        return reply("The same incomplete public excerpt remains available.", ["T1"])

    results, report, requests = run_conversation(
        entry, tmp_path, cli_env,
        [{"tool": "lookup", "arguments": {}}, read_again, cite_readback, discuss_excerpt],
        questions=["Read and reread the document, then cite the excerpt.", "Discuss the same public excerpt."],
        tools=[lookup], max_steps=3, max_model_calls=4)
    for result in results:
        assert_public_reply(result)
        assert result["status"] == "ok" and result["sources"] == ["T1"]
        assert len(result["delivered_evidence"]) == 1
        source = result["delivered_evidence"][0]
        assert source["source"] == "information_tool" and source["truncated"] is True
        assert tail in encoded(source) and hidden not in encoded(source)
    assert report["model_calls"] == len(requests) == 4
    assert report["usage"]["tokens"]["total_tokens"] == 52


def test_legacy_serialization_retains_diagnostics_while_chat_uses_the_public_projection():
    model = Model({"tool": "respond_to_main_agent", "arguments": {
        "kind": "information", "message": "No observed fact is available yet."}},
        reply("No observed fact is available yet."))
    with EGAB(model).start("Inspect public supporting material") as session:
        legacy = session.ask("What is known?").to_dict()
        assert PUBLIC_FIELDS <= set(legacy)
        assert {"kind", "cost", "evidence", "progress", "job_id", "delivery", "request"} <= set(legacy)
        assert legacy["kind"] == "information" and legacy["cost"]["model_calls"] == 1
        public = session.chat("Discuss without a legacy handshake.").to_dict()
        assert_public_reply(public)
        assert public["status"] == "ok"
    assert len(model.requests) == 2
