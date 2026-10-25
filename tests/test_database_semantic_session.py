"""End-to-end session checks with disposable public fixtures and no model/DB."""
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from scripts.agent_model import ModelReply
from scripts.benchmark_database import ACTOR_INSTRUCTIONS, DatabaseSession, historical_sources
from scripts.database_assistance import calculate
from scripts.database_evidence import annotate_receipt


def plan():
    return {'memory_max_facts': 48, 'memory_max_chars': 8000, 'helper_max_tokens': 512,
            'response_timeout_seconds': 60, 'question_wall_seconds': 240,
            'actor_max_calls_per_question': 12, 'actor_max_tokens': 512,
            'helper_calls_per_question': 6, 'helper_requests_per_question': 3,
            'helper_steps_per_request': 2, 'helper_timeout_seconds': 20,
            'consolidation_calls_per_question': 0, 'query_budget': 15,
            'semantic_assistance': True, 'reserve_answer_check_requests': 1,
            'reserve_answer_check_calls': 2, 'max_answer_repairs': 2}


def query(prompt='How many rows are in inventory?'):
    return SimpleNamespace(prompt=prompt, instance_id='public-0', instance_index=0, metadata={})


class Model:
    def __init__(self, actions, invalid_helper=False):
        self.actions = iter(actions)
        self.invalid_helper = invalid_helper
        self.calls = []
        self.context = {}

    def generate(self, messages, *, role='actor', max_tokens=512, timeout=60):
        if role == 'actor':
            text = json.dumps(next(self.actions))
        else:
            text = json.dumps({'tool': 'respond_to_main_agent', 'arguments': {
                'kind': 'suggestion', 'message': 'Verify the original population and compute from current data.',
                'progress': {'completed': '', 'remaining': 'Verify the current answer.',
                             'evidence_ids': ['unknown'] if self.invalid_helper else []}}})
        self.calls.append({'call_id': len(self.calls) + 1, **deepcopy(self.context), 'role': role,
                           'messages': deepcopy(messages), 'text': text, 'seconds': 0,
                           'usage': {'prompt_tokens': 1, 'completion_tokens': 1, 'total_tokens': 2}})
        return ModelReply(text, usage=self.calls[-1]['usage'])


def observe(session, action, body):
    session.executed_action = action
    session.observe(SimpleNamespace(content=body, instance_complete=False))


def test_all_success_episode_gets_final_check_and_same_actor_system_prompt(tmp_path):
    model = Model([{'action': 'QUERY', 'content': 'SELECT COUNT(*) AS n FROM inventory'},
                   {'action': 'ANSWER', 'content': '12'}, {'action': 'ANSWER', 'content': '12'}])
    session = DatabaseSession(model, plan(), 'egab_experience', 0, tmp_path)
    action, _ = session.respond(query())
    observe(session, action, 'Query result (1/15 queries used, 14 remaining):\n\nn\n---\n12')
    answer, metadata = session.respond(query())
    assert answer == {'action': 'ANSWER', 'content': '12'} and not metadata
    checks = [c for c in session.current['consultations'] if c['trigger'] == 'answer_check']
    assert len(checks) == 1
    assert all(call['messages'][0]['content'] == ACTOR_INSTRUCTIONS for call in model.calls if call['role'] == 'actor')
    assert not session.current.get('answer_rejections')


def test_final_request_and_two_calls_survive_intermediate_protocol_failures(tmp_path):
    model = Model([{'action': 'QUERY', 'content': 'SELECT COUNT(*) AS n FROM inventory'},
                   {'action': 'ANSWER', 'content': '12'}, {'action': 'ANSWER', 'content': '12'}], invalid_helper=True)
    session = DatabaseSession(model, plan(), 'egab_experience', 0, tmp_path)
    action, _ = session.respond(query())
    assert session.collaboration.model_calls == 2
    observe(session, action, 'Query result (1/15 queries used, 14 remaining):\n\nn\n---\n12')
    session.consult('sql_error', 'Fixture intermediate request.')
    assert session.collaboration.model_calls == 4
    assert session.consult('repeated_query', 'Must not consume final budget.') is None
    answer, _ = session.respond(query())
    assert answer['content'] == '12'
    assert session.collaboration.requests == 3 and session.collaboration.model_calls == 6
    assert [c['trigger'] for c in session.current['consultations']] == ['initial', 'sql_error', 'answer_check']
    assert session.current['consultation_skips'][-1]['reason'] == 'reserved_final_request'


def test_actor_receives_concrete_contradiction_then_repairs_without_host_sql(tmp_path):
    model = Model([{'action': 'QUERY', 'content': 'SELECT category FROM inventory'},
                   {'action': 'ANSWER', 'content': '2023-09'}, {'action': 'ANSWER', 'content': '2023-09'},
                   {'action': 'QUERY', 'content': "SELECT strftime('%Y-%m',created) AS month, COUNT(*) AS n FROM feedback GROUP BY month ORDER BY n DESC LIMIT 1"},
                   {'action': 'ANSWER', 'content': '2021-11'}])
    session = DatabaseSession(model, plan(), 'egab_experience', 0, tmp_path)
    q = query('In which year-month were the most reviews posted? Report as YYYY-MM.')
    first, _ = session.respond(q)
    observe(session, first, 'Query result (1/15 queries used, 14 remaining):\n\ncategory\n---\nTools')
    repair, _ = session.respond(q)
    assert repair['action'] == 'QUERY' and 'strftime' in repair['content']
    assert session.current.get('answer_rejections')
    assert len(session.current['actions']) == 2  # Only the two actor-proposed queries executed.
    observe(session, repair, 'Query result (2/15 queries used, 13 remaining):\n\nmonth | n\n------+--\n2021-11 | 42')
    answer, _ = session.respond(q)
    assert answer['content'] == '2021-11'


def test_auxiliary_tools_have_no_database_capability_and_zero_is_not_invented(tmp_path):
    model = Model([{'action': 'QUERY', 'content': 'SELECT COUNT(*) AS n FROM inventory'},
                   {'action': 'ANSWER', 'content': '0'}, {'action': 'ANSWER', 'content': '0'}])
    session = DatabaseSession(model, plan(), 'egab_no_experience', 0, tmp_path)
    action, _ = session.respond(query())
    observe(session, action, 'Query result (1/15 queries used, 14 remaining):\n\nn\n---\n0')
    assert set(session.helper.tools) == {'calculate', 'read_public_evidence'}
    assert session.helper.tools['calculate'].execute({'expression': '3756/7949*100', 'decimal_places': 1})['rounded'] == '47.3'
    assert session.helper.tools['read_public_evidence'].execute({'evidence_id': 'O1'})['source']['outcome'] == 'success'
    assert len(session.current['actions']) == 1
    answer, _ = session.respond(query())
    assert answer['content'] == '0' and not session.current.get('answer_rejections')


def test_baseline_has_no_semantic_checks_or_added_tools(tmp_path):
    model = Model([{'action': 'ANSWER', 'content': 'guess'}])
    session = DatabaseSession(model, plan(), 'baseline', 0, tmp_path)
    answer, _ = session.respond(query())
    assert answer['content'] == 'guess'
    assert session.helper is None and not session.current.get('task_contract')
    assert [call['role'] for call in model.calls] == ['actor']
    assert len(model.calls[0]['messages']) == 2


def test_calculator_result_reaches_actor_without_forged_receipt(tmp_path):
    class CalculatorModel(Model):
        def generate(self, messages, *, role='actor', max_tokens=512, timeout=60):
            if role == 'helper':
                step = sum(call['role'] == 'helper' for call in self.calls)
                payload = ({'tool': 'calculate', 'arguments': {'expression': '3756/7949*100', 'decimal_places': 1}}
                           if step == 0 else {'tool': 'respond_to_main_agent', 'arguments': {
                               'kind': 'information', 'message': 'Explicit arithmetic rounds to 47.3; verify operand population.',
                               'progress': {'completed': '', 'remaining': 'Verify operands.', 'evidence_ids': []}}})
                text = json.dumps(payload)
                self.calls.append({'call_id': len(self.calls) + 1, **deepcopy(self.context), 'role': role,
                                   'messages': deepcopy(messages), 'text': text, 'seconds': 0,
                                   'usage': {'prompt_tokens': 1, 'completion_tokens': 1, 'total_tokens': 2}})
                return ModelReply(text, usage=self.calls[-1]['usage'])
            return super().generate(messages, role=role, max_tokens=max_tokens, timeout=timeout)

    model = CalculatorModel([{'action': 'QUERY', 'content': 'SELECT COUNT(*) AS n FROM inventory'}])
    session = DatabaseSession(model, plan(), 'egab_no_experience', 0, tmp_path)
    action, _ = session.respond(query())
    actor = next(call for call in model.calls if call['role'] == 'actor')
    advice = next(message['content'] for message in actor['messages'] if message['content'].startswith('Optional EGAB advice'))
    assert 'calculate' in advice and '47.3' in advice
    assert not session.actor_sources and not session.receipts
    assert len(session.current['actions']) == 1 and action['action'] == 'QUERY'


def test_current_categorical_receipt_supports_only_observed_mapping(tmp_path):
    model = Model([{'action': 'QUERY', 'content': 'SELECT DISTINCT category FROM inventory'}])
    session = DatabaseSession(model, plan(), 'egab_no_experience', 0, tmp_path)
    action, _ = session.respond(query())
    observe(session, action, 'Query result (1/15 queries used, 14 remaining):\n\ncategory\n---\nMusical Instruments\nTools')
    source = {'O1': {'source': 'main_observation', 'action': action,
                     'observation': session.receipts[0]['observation']}}
    args = {'message': "'inventory' contains observed category musical instruments.",
            'progress': {'evidence_ids': ['O1']}}
    options = dict(task='', question='', sources=source, context={}, prior_replies=[])
    assert session.validate_advice(args, **options) is None
    assert session.validate_advice({**args, 'message': "'inventory' is likely the table for electronics."}, **options)
    from scripts.benchmark_database import receipt_marker, is_receipt_message
    assert is_receipt_message(session.messages[-1], receipt_marker('O1', 'Q0:O1'))


def test_progress_identity_claim_is_validated_even_when_message_is_generic(tmp_path):
    model = Model([{'action': 'QUERY', 'content': 'PRAGMA table_info(inventory)'}])
    session = DatabaseSession(model, plan(), 'egab_no_experience', 0, tmp_path)
    session.respond(query())
    args = {'message': 'Inspect the relevant fields.', 'progress': {
        'completed': "Discovered the schema of 'inventory' table, which is likely the electronics dataset.",
        'remaining': 'Verify required conditions.', 'evidence_ids': []}}
    assert session.validate_advice(args, task='', question='', sources={}, context={}, prior_replies=[])


def test_sql_in_progress_cannot_bypass_current_negative_evidence(tmp_path):
    model = Model([{'action': 'QUERY', 'content': 'SELECT missing FROM inventory'}])
    session = DatabaseSession(model, plan(), 'egab_no_experience', 0, tmp_path)
    action, _ = session.respond(query())
    observe(session, action, 'Query result (1/15 queries used, 14 remaining):\nERROR: no such column: missing')
    args = {'message': 'Inspect the relevant fields.', 'progress': {
        'completed': '', 'remaining': 'Try ' + chr(96) + 'SELECT missing FROM inventory' + chr(96),
        'evidence_ids': ['O1']}}
    sources = {'O1': {'source': 'main_observation', 'action': action,
                       'observation': session.receipts[0]['observation']}}
    assert session.validate_advice(args, task='', question='', sources=sources, context={}, prior_replies=[])


def test_identified_relevant_tables_progress_does_not_prove_dataset_from_schema(tmp_path):
    model = Model([{'action': 'QUERY', 'content': 'PRAGMA table_info(inventory)'}])
    session = DatabaseSession(model, plan(), 'egab_experience', 0, tmp_path)
    action, _ = session.respond(query())
    observe(session, action, 'Query result (1/15 queries used, 14 remaining):\n\ncid | name | type | notnull | dflt_value | pk\n0 | price | REAL | 0 | NULL | 0')
    sources = {'O1': {'source': 'main_observation', 'action': action,
                       'observation': session.receipts[0]['observation']}}
    args = {'message': 'Which query should compute the count?', 'progress': {
        'completed': "Identified relevant tables: 'inventory' and 'feedback' for electronics products.",
        'remaining': 'Compute the count.', 'evidence_ids': ['O1']}}
    assert session.validate_advice(args, task='', question='', sources=sources, context={}, prior_replies=[])
    args['progress']['completed'] = 'Identified relevant tables: feedback, inventory for electronics products.'
    assert session.validate_advice(args, task='', question='', sources=sources, context={}, prior_replies=[])


def test_progress_column_presence_cannot_contradict_its_cited_error(tmp_path):
    model = Model([{'action': 'QUERY', 'content': 'SELECT verified_purchase FROM inventory'}])
    session = DatabaseSession(model, plan(), 'egab_no_experience', 0, tmp_path)
    action, _ = session.respond(query())
    observe(session, action, 'Query result (1/15 queries used, 14 remaining):\nERROR: no such column: verified_purchase')
    args = {'message': 'Inspect the fields.', 'progress': {
        'completed': 'The inventory table has verified_purchase.', 'remaining': '', 'evidence_ids': ['O1']}}
    sources = {'O1': {'source': 'main_observation', 'action': action,
                       'observation': session.receipts[0]['observation']}}
    assert session.validate_advice(args, task='', question='', sources=sources, context={}, prior_replies=[])


def test_unfenced_pragma_in_advice_respects_complete_observed_catalog(tmp_path):
    model = Model([{'action': 'QUERY', 'content': "SELECT name FROM sqlite_master WHERE type='table'"}])
    session = DatabaseSession(model, plan(), 'egab_no_experience', 0, tmp_path)
    action, _ = session.respond(query())
    observe(session, action, 'Query result (1/15 queries used, 14 remaining):\nname\n---\ninventory')
    args = {'message': 'Use PRAGMA table_info(invented_reviews) to inspect the fields.',
            'progress': {'evidence_ids': []}}
    assert session.validate_advice(args, task='', question='', sources={}, context={}, prior_replies=[])
    args['message'] = 'Use PRAGMA table_info(inventory) to inspect the fields.'
    assert session.validate_advice(args, task='', question='', sources={}, context={}, prior_replies=[]) is None


@pytest.mark.parametrize('message', [
    ('Suggested query: SELECT COUNT(*) AS current_feed_count FROM attributes; '
     'SELECT COUNT(*) AS legacy_feed_count FROM older_attributes; '
     'SELECT CAST(current_feed_count AS REAL) / legacy_feed_count AS ratio '
     'FROM (SELECT COUNT(*) AS current_feed_count FROM attributes), '
     '(SELECT COUNT(*) AS legacy_feed_count FROM older_attributes); '
     'This would establish their ratio rounded to 2 decimal places.'),
    'Suggested query: SELECT COUNT(*) FROM attributes;\nSELECT COUNT(*) FROM older_attributes;',
    'Suggested query: SELECT COUNT(*) FROM attributes; /* compare */ SELECT COUNT(*) FROM older_attributes;',
    'Suggested query: SELECT COUNT(*) FROM attributes; -- compare\nSELECT COUNT(*) FROM older_attributes;',
    '```sql\nSELECT COUNT(*) FROM attributes; SELECT COUNT(*) FROM older_attributes;\n```',
    '{"action":"QUERY","content":"SELECT COUNT(*) FROM attributes; SELECT COUNT(*) FROM older_attributes;"}',
])
def test_each_explicit_advice_command_obeys_single_statement_query_contract_without_prior_error(tmp_path, message):
    session = DatabaseSession(Model([]), plan(), 'egab_no_experience', 0, tmp_path)
    session.current = {'question_index': 0}
    # The capability is known before any native error or public receipt exists.
    reason = session.validate_advice({'message': message, 'sources': []},
        task='', question='', sources={}, context={}, prior_replies=[])
    assert 'one SQL statement' in reason
    assert session.receipts == [] and session.model.calls == []


@pytest.mark.parametrize('message', [
    'Suggested query: SELECT ROUND(1.0 * (SELECT COUNT(*) FROM attributes) / '
    '(SELECT COUNT(*) FROM older_attributes), 2); This would measure a comparison.',
    "Suggested query: SELECT attr_val FROM attributes WHERE attr_key='a;b';",
    'Suggested query: SELECT COUNT(*) /* not a terminator ; */ FROM attributes;',
    'Suggested query: SELECT COUNT(*) -- not a terminator ;\nFROM attributes;',
    'Try `SELECT COUNT(*) FROM attributes;` or `SELECT COUNT(*) FROM older_attributes;`.',
    'Suggested query: SELECT COUNT(*) FROM attributes;\nAlternative next query: SELECT COUNT(*) FROM older_attributes;',
    'Suggested query: SELECT COUNT(*) FROM attributes; '
    'Follow this with: SELECT COUNT(*) FROM older_attributes; Then compute: SELECT 3.0 / 2;',
    'The dataset roles remain unverified; inspect their records before choosing.',
])
def test_single_commands_and_separate_alternatives_remain_valid_advice(tmp_path, message):
    from scripts.database_task_contract import build_task_contract
    session = DatabaseSession(Model([]), plan(), 'egab_no_experience', 0, tmp_path)
    session.current = {'question_index': 0}
    session.task_contract = build_task_contract('Explore the public records.')
    assert session.validate_advice({'message': message, 'sources': []},
        task='', question='', sources={}, context={}, prior_replies=[]) is None
    assert session.receipts == [] and session.model.calls == []


def test_labeled_select_and_query_json_cannot_bypass_public_missing_column_evidence(tmp_path):
    model = Model([{'action': 'QUERY', 'content': 'SELECT missing FROM inventory'}])
    session = DatabaseSession(model, plan(), 'egab_no_experience', 0, tmp_path)
    action, _ = session.respond(query())
    observe(session, action, 'Query result:\nERROR: no such column: missing')
    for message in ('Suggested query: SELECT missing FROM inventory;', json.dumps(action)):
        assert session.validate_advice({'message': message, 'sources': []},
            task='', question='', sources={}, context={}, prior_replies=[])


def test_new_confirming_schema_supersedes_error_regardless_of_citation_order(tmp_path):
    model = Model([{'action': 'QUERY', 'content': 'SELECT verified_purchase FROM inventory'}])
    session = DatabaseSession(model, plan(), 'egab_no_experience', 0, tmp_path)
    action, _ = session.respond(query())
    error = 'Query result (1/15 queries used, 14 remaining):\nERROR: no such column: verified_purchase'
    schema_action = {'action': 'QUERY', 'content': 'PRAGMA table_info(inventory)'}
    schema = 'Query result (2/15 queries used, 13 remaining):\ncid | name | type | notnull | dflt_value | pk\n----+------+------\n0 | verified_purchase | INTEGER | 0 | NULL | 0'
    sources = {'O1': {'source': 'main_observation', 'action': action, 'observation': error},
               'O2': {'source': 'main_observation', 'action': schema_action, 'observation': schema}}
    args = {'message': 'The inventory table has verified_purchase.',
            'progress': {'evidence_ids': ['O2', 'O1']}}
    assert session.validate_advice(args, task='', question='', sources=sources, context={}, prior_replies=[]) is None


def test_rejected_query_loop_requests_discovery_and_can_recover(tmp_path):
    model = Model([{'action': 'QUERY', 'content': 'SELECT missing FROM inventory'},
                   {'action': 'QUERY', 'content': 'SELECT missing FROM inventory LIMIT 1'},
                   {'action': 'QUERY', 'content': 'SELECT missing FROM inventory LIMIT 2'},
                   {'action': 'QUERY', 'content': 'PRAGMA table_info(inventory)'}])
    session = DatabaseSession(model, plan(), 'egab_no_experience', 0, tmp_path)
    action, _ = session.respond(query())
    observe(session, action, 'Query result (1/15 queries used, 14 remaining):\nERROR: no such column: missing')
    discovery, metadata = session.respond(query())
    assert discovery == {'action': 'QUERY', 'content': 'PRAGMA table_info(inventory)'} and not metadata
    assert len(session.receipts) == 1 and len(session.current['proposal_rejections']) == 2
    assert session.current['query_recovery'][-1]['status'] == 'discovery_requested'
    actor = [call for call in model.calls if call['role'] == 'actor'][-1]
    assert 'Proposal repair is stalled' in json.dumps(actor['messages'])


def test_rejected_queries_are_bounded_without_bypassing_guard_or_actor_authority(tmp_path):
    model = Model([{'action': 'QUERY', 'content': 'SELECT missing FROM inventory'},
                   *[{'action': 'QUERY', 'content': 'SELECT missing FROM inventory LIMIT ' + str(i)} for i in range(4)]])
    session = DatabaseSession(model, plan(), 'egab_no_experience', 0, tmp_path)
    action, _ = session.respond(query())
    observe(session, action, 'Query result (1/15 queries used, 14 remaining):\nERROR: no such column: missing')
    fallback, metadata = session.respond(query())
    assert fallback == {'action': 'ANSWER', 'content': ''} and metadata == {'latency_timeout': True}
    assert session.current['host_limit'] == 'proposal_repair_limit'
    assert session.current['actor_calls'] == 5 and len(session.receipts) == 1
    assert len(session.current['actions']) == 2 and len(session.current['proposal_rejections']) == 4
