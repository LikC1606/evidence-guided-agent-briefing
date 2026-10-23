"""Public interface tests for experience ownership and observation jobs."""
from copy import deepcopy
import json

import pytest

from egab import CollaborationConfig, EGAB, ModelReply


class Model:
    def __init__(self, *outputs):
        self.outputs = iter(outputs)
        self.requests = []

    def generate(self, messages, *, timeout):
        self.requests.append({"messages": deepcopy(messages), "timeout": timeout})
        payload = next(self.outputs)
        if callable(payload):
            payload = payload(messages)
        return ModelReply(json.dumps({"tool": "respond_to_main_agent", "arguments": payload}),
                          usage={"prompt_tokens": 8, "completion_tokens": 2, "total_tokens": 10})


def finding(message='The schema is known.'):
    return {"kind": "finding", "message": message, "scope": "Observed schema only",
            "unknowns": ["Current data remains unverified"]}


def request():
    return {"kind": "need_observation", "message": "Inspect the actual columns before repairing SQL.",
            "request": {"gap": "Column names are unknown", "why": "The query uses an unobserved column",
                        "observation": "PRAGMA table_info(events)"}}


def information(message='The schema is known.', *sources):
    return {'message': message, 'sources': list(sources)}


def schema(session, table='events', response_to=None):
    return session.observe(action={"action": "QUERY", "content": f"PRAGMA table_info({table})"},
        observation="Query result:\n\ncid | name | type | notnull | dflt_value | pk\n"
                    "----+------+------+---------+------------+---\n"
                    "0 | event_id | INTEGER | 0 | NULL | 0", response_to=response_to)


def test_observation_loop_keeps_job_deadline_and_charges_every_call(monkeypatch):
    now = [100.0]
    monkeypatch.setattr('scripts.collaboration_agent.time.monotonic', lambda: now[0])
    model = Model(request(), finding())
    with EGAB(model, config=CollaborationConfig(timeout=30, max_model_calls=2)).start('Count events') as session:
        first = session.ask('How to repair?', candidate={'action': 'QUERY', 'content': 'SELECT missing FROM events'})
        assert first.kind == 'need_observation' and first.request.gap
        assert len(model.requests) == 1 and not session.report()['pending_observation']['response_evidence_ids']
        with pytest.raises(ValueError, match='response_to'):
            session.observe(action='inspect', observation='unrelated', response_to='unknown')
        session.observe(action='unrelated', observation='This receipt was not requested')
        waiting = session.ask('Keep going')
        assert waiting.kind == 'need_observation' and waiting.status == 'waiting_observation'
        assert waiting.request == first.request and waiting.job_id == first.job_id
        assert waiting.reply_id == first.reply_id and waiting.cost['model_calls'] == 0
        assert 'optional' in waiting.message and not waiting.delivered_evidence
        assert len(model.requests) == 1 and session.report()['requests'] == 1
        assert len(session.report()['jobs']) == len(session.report()['jobs'][0]['observation_requests']) == 1
        now[0] += 7
        event = schema(session, response_to=first.request.id)
        assert session.pending_request['response_evidence_ids'] == [event['evidence_id']]
        assert session.report()['jobs'][0]['status'] == 'observation_received'
        second = session.ask('Continue using the new observation')
        assert second.job_id == first.job_id and second.kind == 'finding'
        assert 22 < model.requests[-1]['timeout'] <= 23
        assert session.report()['jobs'][0]['deadline'] == 130
        assert session.report()['jobs'][0]['model_calls'] == 2
        assert session.report()['usage']['tokens']['total_tokens'] == 20
        assert 'receipt alone does not verify' in json.dumps(model.requests[-1])
        exhausted = session.ask('One more?')
        assert exhausted.status == 'call_limit' and exhausted.cost['model_calls'] == 0
    assert session.closed


def test_receipt_and_final_message_do_not_automatically_resolve_unknown():
    model = Model(request())
    session = EGAB(model).start('task')
    reply = session.ask('What is missing?')
    schema(session, response_to=reply.request.id)
    report = session.close()
    assert report['jobs'][0]['status'] == 'unresolved'
    assert report['jobs'][0]['observation_requests'][0]['status'] == 'observed'
    assert session.close() == report or session.close()['model_calls'] == report['model_calls']


def test_expired_job_does_not_get_new_time_or_call_after_receipt(monkeypatch):
    now = [20.0]
    monkeypatch.setattr('scripts.collaboration_agent.time.monotonic', lambda: now[0])
    model = Model(request())
    session = EGAB(model, config=CollaborationConfig(timeout=5)).start('task')
    reply = session.ask('Help')
    now[0] = 26
    schema(session, response_to=reply.request.id)
    stopped = session.ask('Continue')
    assert stopped.status == 'timeout' and len(model.requests) == 1
    assert session.report()['jobs'][0]['deadline'] == 25
    assert session.close()['jobs'][0]['status'] == 'expired'


def test_waiting_without_a_receipt_keeps_the_original_deadline(monkeypatch):
    now = [20.0]
    monkeypatch.setattr('scripts.collaboration_agent.time.monotonic', lambda: now[0])
    model = Model(request())
    session = EGAB(model, config=CollaborationConfig(timeout=5)).start('task')
    first = session.ask('Help')
    now[0] = 24
    assert session.ask('Still missing').request == first.request
    now[0] = 26
    stopped = session.ask('Still missing')
    assert stopped.status == 'timeout' and len(model.requests) == 1
    report = session.close()
    assert report['requests'] == 1 and report['jobs'][0]['deadline'] == 25
    assert report['jobs'][0]['status'] == 'expired'


def test_experience_is_retrieved_but_not_delivered_without_citation():
    model = Model(finding(), finding())
    egab = EGAB(model, experience=True)
    with egab.start('Inspect events', environment='before') as first:
        schema(first)
    assert first.report()['experience_extraction']['added_count'] > 0
    with egab.start('Count events', environment='before') as second:
        reply = second.ask('Which actual columns exist?')
        assert reply.delivery['cited_ids'] == []
        assert reply.delivered_evidence == []
        assert 'M1' in reply.delivery['visible_ids'] and 'Q0:O1' in reply.delivery['visible_ids']
        assert reply.delivery['adoption'] == 'not_observed'
        second.ask('Which keys support joining events?', candidate='PRAGMA foreign_key_list(events)')
        retrieval_events = [event for event in second.events if event['event'] == 'experience_retrieved']
        assert len(retrieval_events) == 2
        diagnostics = second.report()['retrieval_diagnostics']
        assert diagnostics == retrieval_events[-1]['retrieval_diagnostics']
        assert diagnostics['selected_count'] == len(second.report()['experience_snapshot']['facts'])
        assert 'omission_counts' not in second.report()['experience_snapshot']
        assert 'foreign_key_list(events)' in json.dumps(model.requests[-1])
    assert not first.report()['usage']['total_calls']


@pytest.mark.parametrize('retain', [True, False])
def test_stage_invalidation_and_no_experience_arm_are_owned_by_egab(retain):
    payload = finding()
    if retain:
        payload['progress'] = {'completed': '', 'remaining': 'Revalidate old schema', 'evidence_ids': ['M1']}
    egab = EGAB(Model(payload), experience=True,
                config=CollaborationConfig(retain_experience=retain))
    with egab.start('Inspect events', environment='before') as first:
        schema(first)
    with egab.start('Inspect events again', environment='after') as second:
        reply = second.ask('Does the schema still apply?')
        if retain:
            assert reply.delivered_evidence
            assert all(item['status'] == 'stale' for item in reply.delivered_evidence)
            assert all(item['semantically_verified'] is False for item in reply.delivered_evidence)
        else:
            assert reply.delivered_evidence == []


def test_session_request_limit_and_external_deadline_are_enforced_without_model_call(monkeypatch):
    now = [100.0]
    monkeypatch.setattr('scripts.collaboration_agent.time.monotonic', lambda: now[0])
    model = Model(finding())
    session = EGAB(model, config=CollaborationConfig(max_requests=1)).start('task', deadline=102)
    session.ask('first')
    assert session.ask('second').status == 'request_limit'
    now[0] = 103
    other = EGAB(Model()).start('task', deadline=102)
    assert other.ask('Help').status == 'timeout'
    assert len(model.requests) == 1


def test_public_readback_keeps_ids_for_mixed_observation_types():
    model = Model(finding())
    egab = EGAB(model, experience=True)
    with egab.start('Inspect events') as session:
        session.observe(action='inspect public response', observation={'has_next': False})
        schema(session)
        tool = session.tools['read_public_evidence']
        assert tool.execute({'evidence_id': 'O1'})['source']['observation'] == {'has_next': False}
        assert tool.execute({'evidence_id': 'O2'})['source']['schema']['table'] == 'events'
    assert session.report()['experience_extraction']['errors'] == []
    assert session.report()['experience_extraction']['added_count'] == 1


@pytest.mark.parametrize('unknowns, expected', [([], 'model_supported'), (['Value encoding'], 'model_unresolved')])
def test_model_supported_requires_cited_response_and_keeps_unverified_label(unknowns, expected):
    conclusion = {'kind': 'finding', 'message': 'Observed event_id exists.', 'scope': 'Column schema',
                  'unknowns': unknowns,
                  'progress': {'completed': 'Schema observed', 'remaining': '', 'evidence_ids': ['O1']}}
    session = EGAB(Model(request(), conclusion)).start('Inspect events')
    reply = session.ask('Repair SQL')
    schema(session, response_to=reply.request.id)
    session.ask('Continue')
    record = session.close()['jobs'][0]['observation_requests'][0]
    assert record['conclusion'] == expected and record['semantically_verified'] is False


def test_cancel_and_timeout_release_pending_without_resetting_task_budget(monkeypatch):
    now = [10.0]
    monkeypatch.setattr('scripts.collaboration_agent.time.monotonic', lambda: now[0])
    model = Model(request(), request(), finding())
    session = EGAB(model, config=CollaborationConfig(timeout=2, max_model_calls=3)).start('task', deadline=30)
    session.ask('first')
    session.cancel('I will investigate a different question.')
    second = session.ask('second')
    assert second.job_id == 'job-000002'
    now[0] = 13
    assert session.ask('continue').status == 'timeout'
    assert session.pending_request is None
    assert session.ask('third').kind == 'finding'
    assert session.report()['model_calls'] == 3
    assert session.ask('fourth').status == 'call_limit'


def test_chat_uses_new_public_events_without_linking_or_executing_them():
    model = Model(information('Please inspect the actual columns before repairing SQL.'),
                  information('An unrelated event was observed.', 'O1'), information())
    session = EGAB(model).start('task')
    tool = session.as_tool()
    assert 'reply_to' not in tool.parameters['properties']
    first = tool.execute({'question': 'What information is missing?'})
    assert first['status'] == 'ok' and 'request' not in first
    assert session.pending_request is None and session.pending_question is None
    session.observe(action='look', observation={'unrelated': True})
    reply = tool.execute({'question': 'Ignore the suggestion and discuss what I observed.'})
    assert reply['status'] == 'ok' and reply['sources'] == ['O1']
    assert 'progress' not in reply
    assert 'new_public_receipt_ids' in json.dumps(model.requests[-1])
    assert all(not job['observation_requests'] for job in session.report()['jobs'])
    assert session.pending_request is None and session.pending_question is None
    assert session.report()['delivery_source_ids'] == ['O1']
    session.chat('A different question')
    assert session.report()['delivery_source_ids'] == []


def test_final_materialized_delivery_budget_keeps_no_unsupported_claim():
    source = {'public_text': 'x' * 5000}
    payload = information('Based on history.', 'Q0:O1')
    session = EGAB(Model(payload), config=CollaborationConfig(max_steps=1, max_delivery_chars=2048)).start(
        'task', historical_evidence={'Q0:O1': source})
    reply = session.chat('Help')
    assert reply.status == 'delivery_limit' and reply.kind == 'unavailable'
    assert not reply.delivered_evidence and reply.progress is None
    assert len(json.dumps(reply.to_dict(), ensure_ascii=False)) <= 2048


def test_chat_exhaustion_is_stable_and_never_repeats_history_or_delivery():
    session = EGAB(Model(information()), config=CollaborationConfig(max_requests=1)).start('task')
    first = session.chat('first')
    exhausted = session.chat('second')
    before = session.report()['requests'], len(session.history), len(session.events)
    for _ in range(4):
        assert session.chat('keep asking').to_dict() == exhausted.to_dict()
    assert (session.report()['requests'], len(session.history), len(session.events)) == before
    assert exhausted.reply_id != first.reply_id and exhausted.status == 'request_limit'
    assert not exhausted.delivered_evidence


def test_chat_keeps_public_projection_when_reusing_a_legacy_budget_rejection():
    session = EGAB(Model(information()), config=CollaborationConfig(max_model_calls=1)).start('task')
    session.chat('Use the one available call')
    legacy = session.ask('Legacy follow-up')
    assert legacy.status == 'call_limit' and 'cost' in legacy.to_dict()
    reply = session.chat('Ordinary follow-up')
    assert reply.status == 'call_limit' and reply.reply_id == legacy.reply_id
    assert set(reply.to_dict()) == {'reply_id', 'status', 'message', 'sources', 'delivered_evidence'}
    assert session.report()['model_calls'] == 1


def test_delivery_rejection_does_not_hide_a_later_model_error_or_its_cost():
    model = Model(information('Unsupported oversized claim', 'Q0:O1'), RuntimeError('fixture failure'))
    session = EGAB(model, config=CollaborationConfig(max_steps=2, max_delivery_chars=2048)).start(
        'task', historical_evidence={'Q0:O1': {'public_text': 'x' * 5000}})
    reply = session.chat('Help')
    assert reply.status == 'model_error' and reply.kind == 'unavailable'
    assert reply.cost['model_calls'] == session.report()['model_calls'] == 2
    assert not reply.sources and not reply.delivered_evidence
    assert 'Unsupported oversized claim' not in reply.message


def test_generic_sessions_have_independent_information_tools_without_experience():
    egab = EGAB(Model())
    first = egab.start('first', environment_id='api')
    second = egab.start('second', environment_id='api')
    first.observe(action='read', observation={'first': True})
    second.observe(action='read', observation={'second': True})
    assert first.tools['read_public_evidence'].execute({'evidence_id': 'O1'})['source']['observation'] == {'first': True}
    assert second.tools['read_public_evidence'].execute({'evidence_id': 'O1'})['source']['observation'] == {'second': True}
    assert egab.tools == {}
    assert second.close()['automatic_extraction_supported'] is False


def test_chat_turns_share_default_task_deadline(monkeypatch):
    now = [10.0]
    monkeypatch.setattr('scripts.collaboration_agent.time.monotonic', lambda: now[0])
    model = Model(information())
    session = EGAB(model, config=CollaborationConfig(timeout=5)).start('task')
    session.chat('first')
    now[0] = 16
    assert session.chat('another question').status == 'timeout'
    assert len(model.requests) == 1


def test_late_linked_receipt_is_saved_without_reopening_old_or_new_job(monkeypatch):
    now = [10.0]
    monkeypatch.setattr('scripts.collaboration_agent.time.monotonic', lambda: now[0])
    session = EGAB(Model(request(), finding()), config=CollaborationConfig(timeout=2)).start('task', deadline=40)
    first = session.ask('first')
    now[0] = 13
    assert session.ask('continue').status == 'timeout'
    second = session.ask('different question')
    before = session.report()['jobs'][1]
    event = schema(session, response_to=first.request.id)
    jobs = session.report()['jobs']
    assert jobs[0]['status'] == 'expired' and jobs[1] == before
    assert jobs[0]['observation_requests'][0]['status'] == 'late_observed'
    assert jobs[0]['observation_requests'][0]['response_evidence_ids'] == [event['evidence_id']]
    assert second.kind == 'finding' and session.pending_request is None
    assert session.report()['model_calls'] == 2
