"""Tool citations retain the public body actually shown to the helper."""

from copy import deepcopy
import json

from egab import CollaborationConfig, EGAB, Tool
from tests.test_collaboration_agent import Model


def reply(message, sources=("T1",)):
    return {"tool": "respond_to_main_agent", "arguments": {
        "message": message, "sources": list(sources)}}


def lookup_tool(body):
    return Tool("lookup", "Read a disposable synthetic public document", {
        "type": "object", "properties": {}, "additionalProperties": False},
        lambda arguments: deepcopy(body))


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
    raise AssertionError(f"No visible feedback for {name}")


def test_long_tool_result_can_be_reread_and_cited_without_restoring_hidden_middle():
    middle, tail = "UNSEEN_MIDDLE_MARKER", "READBACK_TAIL_MARKER"
    body = {"text": "PUBLIC_HEAD " + "x" * 15000 + middle + "y" * 5000 + tail}
    seen = []

    def read_again(messages):
        visible = json.dumps(messages)
        assert middle not in visible and tail not in visible
        assert "T1" in json.dumps(tool_feedback(messages, "lookup"))
        return {"tool": "read_public_evidence", "arguments": {"evidence_id": "T1"}}

    def cite_excerpt(messages):
        feedback = tool_feedback(messages, "read_public_evidence")
        assert feedback["ok"] is True
        assert tail in json.dumps(feedback) and middle not in json.dumps(messages)
        return reply("The public document is available as an incomplete excerpt.")

    def validate(arguments, **context):
        seen.append(deepcopy(context["sources"]["T1"]))

    model = Model({"tool": "lookup", "arguments": {}}, read_again, cite_excerpt)
    session = EGAB(model, tools=[lookup_tool(body)], response_validator=validate,
                   config=CollaborationConfig(max_steps=3)).start("Inspect a synthetic public document")
    result = session.chat("Look up the document and reread its registered source.")
    assert result.status == "ok" and result.sources == ["T1"]
    assert result.cost["model_calls"] == 3 and len(model.requests) == 3
    assert tail in json.dumps(seen) and middle not in json.dumps(seen)
    delivered = {item["evidence_id"]: item for item in result.delivered_evidence}
    assert delivered["T1"]["source"] == "information_tool"
    assert middle not in json.dumps(delivered)


def test_validator_cannot_read_tool_suffix_omitted_from_the_model_observation():
    hidden = "END_ONLY_MARKER"
    body = {"text": "PUBLIC_PREFIX " + "x" * 20000 + hidden}
    seen = []

    def cite_visible_result(messages):
        assert hidden not in json.dumps(messages)
        feedback = tool_feedback(messages, "lookup")
        assert feedback["ok"] is True and "T1" in json.dumps(feedback)
        return reply("Only an incomplete public prefix is visible.")

    def validate(arguments, **context):
        seen.append(deepcopy(context["sources"]["T1"]))

    model = Model({"tool": "lookup", "arguments": {}}, cite_visible_result)
    session = EGAB(model, tools=[lookup_tool(body)], response_validator=validate,
                   # Isolate visibility from delivery: the complete 12k visible
                   # projection is now delivered, rather than shortened again.
                   config=CollaborationConfig(max_steps=2, max_delivery_chars=16000)).start("Inspect a synthetic public document")
    result = session.chat("Read the public document once.")
    assert result.status == "ok" and result.sources == ["T1"]
    assert hidden not in json.dumps(seen)
    assert '"truncated": true' in json.dumps(seen)
    assert hidden not in json.dumps(result.delivered_evidence)


def test_later_chat_keeps_tool_material_separate_from_historical_experience():
    body = {"text": "PUBLIC_GUIDE_BODY: Only has_next=false marks the final page."}

    def discuss_material(messages):
        visible = json.dumps(messages)
        assert "PUBLIC_GUIDE_BODY" in visible
        assert '"information_tool"' in "\n".join(message["content"] for message in messages)
        assert "[T1] Historical source:" not in visible
        return reply("The same public guide describes the final-page flag.")

    model = Model({"tool": "lookup", "arguments": {}},
                  reply("The guide describes the final-page flag."), discuss_material)
    session = EGAB(model, tools=[lookup_tool(body)],
                   config=CollaborationConfig(max_steps=2)).start("Inspect pagination")
    first = session.chat("Read and cite the public guide.")
    second = session.chat("What did that guide say?")
    assert first.status == second.status == "ok"
    assert second.sources == ["T1"]
    assert second.delivered_evidence[0]["source"] == "information_tool"
    assert second.delivered_evidence[0]["observation"] == body
