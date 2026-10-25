"""Tool citations retain the public body actually shown to the helper."""

from copy import deepcopy
import json

import pytest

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


def system_tools(messages):
    specifications = json.loads(messages[0]['content'].split('Available tools:\n', 1)[1])
    return {specification['name']: specification for specification in specifications}


def test_long_tool_result_can_be_reread_and_cited_without_restoring_hidden_middle():
    middle, tail = "UNSEEN_MIDDLE_MARKER", "READBACK_TAIL_MARKER"
    body = {"text": "PUBLIC_HEAD " + "x" * 15000 + middle + "y" * 5000 + tail}
    seen = []

    def read_document(messages):
        assert 'read_public_evidence' not in system_tools(messages)
        return {'tool': 'lookup', 'arguments': {}}

    def read_again(messages):
        visible = json.dumps(messages)
        assert middle not in visible and tail not in visible
        assert "T1" in json.dumps(tool_feedback(messages, "lookup"))
        reader = system_tools(messages)['read_public_evidence']
        assert reader['parameters']['properties']['evidence_id']['enum'] == ['T1']
        return {"tool": "read_public_evidence", "arguments": {"evidence_id": "T1"}}

    def cite_excerpt(messages):
        feedback = tool_feedback(messages, "read_public_evidence")
        assert feedback["ok"] is True
        assert tail in json.dumps(feedback) and middle not in json.dumps(messages)
        return reply("The public document is available as an incomplete excerpt.")

    def validate(arguments, **context):
        seen.append(deepcopy(context["sources"]["T1"]))

    model = Model(read_document, read_again, cite_excerpt)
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

    def cite_material(messages):
        assert 'read_public_evidence' not in system_tools(messages)
        assert tool_feedback(messages, 'lookup')['ok'] is True
        return reply('The guide describes the final-page flag.')

    def discuss_material(messages):
        visible = json.dumps(messages)
        assert "PUBLIC_GUIDE_BODY" in visible
        assert '"information_tool"' in "\n".join(message["content"] for message in messages)
        assert "[T1] Historical source:" not in visible
        assert 'read_public_evidence' not in system_tools(messages)
        return reply("The same public guide describes the final-page flag.")

    model = Model({"tool": "lookup", "arguments": {}},
                  cite_material, discuss_material)
    session = EGAB(model, tools=[lookup_tool(body)],
                   config=CollaborationConfig(max_steps=2)).start("Inspect pagination")
    first = session.chat("Read and cite the public guide.")
    second = session.chat("What did that guide say?")
    assert first.status == second.status == "ok"
    assert second.sources == ["T1"]
    assert second.delivered_evidence[0]["source"] == "information_tool"
    assert second.delivered_evidence[0]["observation"] == body


@pytest.mark.parametrize('entry', ['chat', 'brief'])
def test_full_current_and_stale_incomplete_schema_sources_need_no_read_option(entry):
    old_schema = {'kind': 'table_schema', 'table': 'old_items', 'complete': False,
                  'columns': [{'name': 'PRIOR_COLUMN_SENTINEL', 'type': 'TEXT'}]}

    def cite_visible_sources(messages):
        assert 'read_public_evidence' not in system_tools(messages)
        visible = messages[1]['content']
        assert visible.count('CURRENT_SOURCE_MARKER') == 1
        assert visible.count('PRIOR_COLUMN_SENTINEL') == 1
        return reply('The current receipt and the incomplete older projection are visible.',
                     ['O1', 'Q0:O1'])

    model = Model(cite_visible_sources)
    session = EGAB(model).start('Discuss the visible sources.', historical_evidence={
        'Q0:O1': {'schema': old_schema, 'stage': 'before', 'status': 'stale',
                  'semantically_verified': False}})
    session.observe(action='inspect a public item', observation='CURRENT_SOURCE_MARKER')

    result = (session.chat('Discuss only what these sources show.') if entry == 'chat' else
              session.brief(context={'queries_remaining': 1}))

    assert result is not None and result.status == 'ok'
    assert result.sources == ['O1', 'Q0:O1'] and result.cost['model_calls'] == 1
    delivered = {source['evidence_id']: source for source in result.delivered_evidence}
    assert delivered['Q0:O1']['schema'] == old_schema
    assert delivered['Q0:O1']['stage'] == 'before' and delivered['Q0:O1']['status'] == 'stale'
    assert delivered['Q0:O1']['semantically_verified'] is False
    # Restricting the helper's choices does not remove the host's registry reader.
    assert session.tools['read_public_evidence'].execute({'evidence_id': 'O1'})['source'][
        'observation'] == 'CURRENT_SOURCE_MARKER'


def test_reader_options_track_omitted_and_truncated_sources_until_readback():
    def read_omitted(messages):
        reader = system_tools(messages)['read_public_evidence']
        assert set(reader['parameters']['properties']['evidence_id']['enum']) == {'O1', 'O2'}
        assert 'OMITTED_PUBLIC_MARKER' not in json.dumps(messages)
        return {'tool': 'read_public_evidence', 'arguments': {'evidence_id': 'O1'}}

    def cite_readback(messages):
        assert tool_feedback(messages, 'read_public_evidence')['ok'] is True
        reader = system_tools(messages)['read_public_evidence']
        assert reader['parameters']['properties']['evidence_id']['enum'] == ['O2']
        return reply('The original omitted receipt is available with its public body.', ['O1'])

    model = Model(read_omitted, cite_readback)
    session = EGAB(model, config=CollaborationConfig(max_history_chars=600, max_steps=3)).start(
        'Discuss public observations.', historical_evidence={
            'Q0:O1': {'schema': {'kind': 'table_schema', 'table': 'old_items', 'columns': [],
                                 'complete': False}, 'stage': 'before', 'status': 'stale'}})
    session.observe(action='first public observation', observation='OMITTED_PUBLIC_MARKER')
    session.observe(action='recent wide observation', observation='RECENT_PUBLIC_PREFIX ' + 'x' * 2000)

    result = session.chat('Read the omitted receipt before citing it.')

    assert result.status == 'ok' and result.sources == ['O1']
    assert result.cost['model_calls'] == 2 and session.observation_count == 2
    assert result.delivered_evidence[0]['observation'] == 'OMITTED_PUBLIC_MARKER'


def test_custom_same_named_reader_keeps_its_arguments_and_handler():
    calls = []
    custom = Tool('read_public_evidence', 'CUSTOM_READER_DESCRIPTION', {
        'type': 'object', 'properties': {'lookup_key': {'type': 'string'}},
        'required': ['lookup_key'], 'additionalProperties': False},
        lambda arguments: calls.append(deepcopy(arguments)) or {'text': 'CUSTOM_PUBLIC_RESULT'})

    def read_custom(messages):
        assert system_tools(messages)['read_public_evidence'] == custom.spec()
        return {'tool': 'read_public_evidence', 'arguments': {'lookup_key': 'guide'}}

    def discuss_custom(messages):
        feedback = tool_feedback(messages, 'read_public_evidence')
        assert feedback['ok'] is True and feedback['result'] == {'text': 'CUSTOM_PUBLIC_RESULT'}
        return reply('The custom public lookup is available.', ['O1'])

    model = Model(read_custom, discuss_custom)
    session = EGAB(model, tools=[custom], config=CollaborationConfig(max_steps=2)).start(
        'Discuss a public custom lookup.')
    session.observe(action='inspect an item', observation='CURRENT_CUSTOM_LOOKUP_CONTEXT')

    result = session.chat('Use the custom lookup with its documented arguments.')

    assert result.status == 'ok' and result.sources == ['O1']
    assert calls == [{'lookup_key': 'guide'}] and result.cost['model_calls'] == 2
