"""An optional explicit observation can be discussed once after a real receipt.

Scripted models and public strings exercise the session Interface; these tests
neither execute environment SQL nor establish the quality of real advice.
"""
from copy import deepcopy
import json

import pytest

from egab import CollaborationConfig, EGAB
from scripts.database_investigation import (multiple_statement_problem, proposed_observation,
                                            related_observations, unsupported_result_claim)
from tests.test_collaboration_agent import Model
from tests.test_collaboration_domain import category_receipt, config, profile_tables
from scripts.collaboration_domain import make_evidence_adapter


BUDGET = {'queries_remaining': 8, 'actor_calls_remaining': 16}
SCHEMA_SQL = 'PRAGMA table_info(attrs)'
SCHEMA = ('Query result:\n\ncid | name | type | notnull | dflt_value | pk\n'
          '----+------+-----+---------+------------+---\n'
          '0 | attr_key | TEXT | 0 | NULL | 0\n'
          '1 | attr_val | TEXT | 0 | NULL | 0')
PUBLIC_FIELDS = {'reply_id', 'status', 'message', 'sources', 'delivered_evidence'}


def query(sql):
    return {'action': 'QUERY', 'content': sql}


def reply(message='The field meaning remains unresolved.', sources=()):
    return {'tool': 'respond_to_main_agent',
            'arguments': {'message': message, 'sources': list(sources)}}


def start(model, **configuration):
    return EGAB(model, config=CollaborationConfig(**configuration)).start(
        'Find which attribute describes the leading brand.',
        environment_id='clbench-database', environment='live')


def propose(session):
    return session.chat('Which new observation would help?', context=BUDGET)


@pytest.mark.parametrize('message, sql', [
    ('Next observation: {"action":"QUERY","content":"PRAGMA table_info(attrs);"}', SCHEMA_SQL + ';'),
    ('Inspect these fields next:\n```sql\nPRAGMA table_info(attrs);\n```', SCHEMA_SQL + ';'),
    ('Inspect `PRAGMA table_info(attrs)` next.', SCHEMA_SQL),
    ('```json\n{"action":"QUERY","content":"SELECT attr_key FROM attrs LIMIT 4"}\n```',
     'SELECT attr_key FROM attrs LIMIT 4'),
    ('Do not execute the failed lookup. Next observation: `PRAGMA table_info(attrs)`.', SCHEMA_SQL),
    ('Inspect the attribute tables. Suggested query: PRAGMA table_info(attrs);', SCHEMA_SQL + ';'),
    ('Exact command: QUERY PRAGMA table_info(attrs); Then interpret its result.', SCHEMA_SQL + ';'),
    ("Execute: SELECT attr_val FROM attrs WHERE attr_key = 'a;b' LIMIT 4;",
     "SELECT attr_val FROM attrs WHERE attr_key = 'a;b' LIMIT 4;"),
    ('Suggested query:\nSELECT COUNT(*)\nFROM attrs;', 'SELECT COUNT(*)\nFROM attrs;'),
    ('Use the following query to compute the median price:\n\nWITH prices AS '
     '(SELECT price FROM attrs) SELECT AVG(price) FROM prices;',
     'WITH prices AS (SELECT price FROM attrs) SELECT AVG(price) FROM prices;'),
    ('Here is a suggested query structure:\n\nSELECT COUNT(*) FROM attrs;',
     'SELECT COUNT(*) FROM attrs;'),
    ('Suggested query: SELECT COUNT(*) -- not a terminator ;\nFROM attrs;',
     'SELECT COUNT(*) -- not a terminator ;\nFROM attrs;'),
    ('```sql\n-- inspect columns\nPRAGMA table_info(attrs);\n```',
     '-- inspect columns\nPRAGMA table_info(attrs);'),
])
def test_explicit_code_json_or_labeled_command_can_propose_one_observation(message, sql):
    assert proposed_observation(message) == query(sql)


@pytest.mark.parametrize('invalid, corrected, feedback', [
    ('Suggested query: SELECT * FROM attrs LIMIT 0; '
     'This would establish its columns and data types.',
     'Suggested query: PRAGMA table_info(attrs); This returns declared columns and types.',
     'LIMIT 0 returns no displayed rows'),
    ('Suggested query: SELECT CAST(current_n AS REAL) / older_n FROM measurements; '
     'This returns the ratio rounded to 2 decimal places.',
     'Suggested query: SELECT ROUND(CAST(current_n AS REAL) / older_n, 2) FROM measurements; '
     'This returns the ratio rounded to 2 decimal places.',
     'does not perform the claimed decimal rounding'),
    ('Suggested query: WITH current_feed AS (SELECT COUNT(*) AS n FROM attrs), '
     'older_feed AS (SELECT COUNT(*) AS d FROM older_attrs) '
     'SELECT 1.0 * n / d AS ratio FROM current_feed, older_feed; '
     'This query computes the ratio, rounding to 2 decimal places.',
     'Suggested query: WITH current_feed AS (SELECT COUNT(*) AS n FROM attrs), '
     'older_feed AS (SELECT COUNT(*) AS d FROM older_attrs) '
     'SELECT ROUND(1.0 * n / d, 2) AS ratio FROM current_feed, older_feed; '
     'This query computes the ratio, rounding to 2 decimal places.',
     'does not perform the claimed decimal rounding'),
])
def test_database_adapter_repairs_claims_not_supported_by_its_sql_within_existing_budget(
        invalid, corrected, feedback):
    model = Model(reply(invalid), reply(corrected))
    with start(model, max_steps=2, max_model_calls=2) as session:
        result = session.chat('Suggest one useful public observation.')
        assert result.status == 'ok' and result.message == corrected
        assert len(model.requests) == session.report()['model_calls'] == 2
        assert session.public_receipts == []
        validation = [event for event in session.events if event['event'] == 'response_validation']
        assert [event['accepted'] for event in validation] == [False]
        assert feedback in json.dumps(model.requests[1]['messages'])
        assert session._investigation['proposed_action'] == proposed_observation(corrected)


@pytest.mark.parametrize('message', [
    'Inspect another relevant table.',
    'PRAGMA table_info(attrs)',  # Unquoted prose is not an executable proposal.
    'Do not execute `PRAGMA table_info(attrs)`.',
    'The previous command was `PRAGMA table_info(attrs)`.',
    'Try `SELECT attr_key FROM attrs` or `SELECT attr_val FROM attrs`.',
    '```sql\nSELECT attr_key FROM attrs; SELECT attr_val FROM attrs;\n```',
    '{"candidate":{"action":"QUERY","content":"PRAGMA table_info(attrs)"}}',
    '{"action":"ANSWER","content":"unknown"}',
    'Suggested query: PRAGMA table_info(attrs)',
    'Do not use the suggested query: PRAGMA table_info(attrs);',
    'The previous exact command: PRAGMA table_info(attrs);',
    'Exact command: SELECT attr_key FROM attrs; SELECT attr_val FROM attrs;',
    'Execute: QUERY PRAGMA table_info(attrs); and QUERY PRAGMA table_info(other_attrs);',
    'Suggested query: PRAGMA table_info(attrs); Exact command: PRAGMA table_info(other_attrs);',
    'Inspect `PRAGMA table_info(attrs)`. Suggested query: PRAGMA table_info(other_attrs);',
    '{"candidate":"Suggested query: PRAGMA table_info(attrs);"}',
    'Suggested query: SELECT COUNT(*) FROM attrs;\nSELECT COUNT(*) FROM older_attrs;',
    'Suggested query: SELECT COUNT(*) FROM attrs; /* compare */ SELECT COUNT(*) FROM older_attrs;',
    'Suggested query: SELECT COUNT(*) FROM attrs; -- compare\nSELECT COUNT(*) FROM older_attrs;',
    'Suggested query: SELECT COUNT(*) FROM attrs;\nSELECT COUNT(*) FROM older_attrs',
    '{"action":"QUERY","content":"SELECT COUNT(*) FROM attrs; SELECT COUNT(*) FROM older_attrs;"}',
    ('Suggested query: SELECT COUNT(*) AS current_n FROM attrs; '
     'Follow this with: SELECT COUNT(*) AS older_n FROM older_attrs; '
     'Then compute: SELECT CAST(current_n AS REAL) / older_n FROM '
     '(SELECT COUNT(*) AS current_n FROM attrs), (SELECT COUNT(*) AS older_n FROM older_attrs);'),
])
def test_ambiguous_prose_or_rejected_examples_do_not_require_a_new_protocol(message):
    assert proposed_observation(message) is None


@pytest.mark.parametrize('message', [
    ('Suggested query: SELECT * FROM product_attributes_g3 LIMIT 0; '
     'This would establish the unknown structure of the product_attributes_g3 table, '
     'showing its columns and data types.'),
    ('Suggested query: SELECT * FROM product_attributes_g3 LIMIT 0; '
     'This would establish its schema and column names.'),
])
def test_zero_row_limit_does_not_support_claim_of_displayed_schema(message):
    reason = unsupported_result_claim(message)
    assert 'no displayed rows' in reason and 'PRAGMA table_info' in reason


@pytest.mark.parametrize('sql', [
    'SELECT * FROM attrs LIMIT 0 OFFSET 1',
    'SELECT * FROM attrs LIMIT 3',
    'SELECT CAST(n AS REAL) / d AS ratio FROM measurements',
    'WITH current_feed AS (SELECT 3 AS n), older_feed AS (SELECT 2 AS d) '
    'SELECT CAST(n AS REAL) / d AS ratio FROM current_feed, older_feed',
])
def test_schema_or_rounding_lint_does_not_reject_supported_nonclaims(sql):
    assert multiple_statement_problem(sql) is None
    assert unsupported_result_claim(f'Suggested query: {sql};') is None


@pytest.mark.parametrize('sql', [
    'SELECT ROUND(CAST(n AS REAL) / d, 2) FROM measurements',
    'WITH ratio AS (SELECT CAST(n AS REAL) / d AS value FROM measurements) '
    'SELECT ROUND(value, 2) FROM ratio',
    'SELECT ROUND(n / d, 2) AS ratio FROM measurements',
])
def test_explicit_rounding_expression_supports_its_claim(sql):
    assert unsupported_result_claim(
        f'Suggested query: {sql}; This returns the result rounded to 2 decimal places.') is None


@pytest.mark.parametrize('message', [
    'Suggested query: SELECT CAST(n AS REAL) / d FROM measurements; '
    'This returns the ratio rounded to 2 decimal places.',
    'Suggested query: SELECT ROUND(CAST(n AS REAL) / d, 1) FROM measurements; '
    'This returns the ratio rounded to 2 decimal places.',
    'Suggested query: WITH ratio AS (SELECT CAST(n AS REAL) / d AS value FROM measurements) '
    'SELECT value FROM ratio; This returns the ratio rounded to 2 decimal places.',
])
def test_rounding_claim_requires_round_in_the_top_level_projection(message):
    assert 'does not perform the claimed decimal rounding' in unsupported_result_claim(message)


def test_zero_row_limit_may_be_suggested_without_an_unsupported_schema_claim():
    assert unsupported_result_claim(
        'Suggested query: SELECT * FROM attrs LIMIT 0; This checks whether any rows are displayed.') is None


@pytest.mark.parametrize('environment', ['clbench-database', 'generic-environment'])
def test_only_database_collaboration_repairs_multi_statement_advice_without_a_host_validator(environment):
    invalid = 'Suggested query: SELECT COUNT(*) FROM attrs; SELECT COUNT(*) FROM older_attrs;'
    repaired = 'Suggested query: PRAGMA table_info(attrs);'
    model = Model(reply(invalid), reply(repaired))
    session = EGAB(model, config=CollaborationConfig(max_steps=2, max_model_calls=2)).start(
        'Inspect the public data.', environment_id=environment)
    result = session.chat('Which observation would help?')
    assert result.status == 'ok' and set(result.to_dict()) == PUBLIC_FIELDS
    assert session.public_receipts == []
    if environment == 'clbench-database':
        assert result.message == repaired and len(model.requests) == 2
        assert 'one SQL statement' in json.dumps(model.requests[1]['messages'])
        assert session._investigation['proposed_action'] == query('PRAGMA table_info(attrs);')
    else:
        assert result.message == invalid and len(model.requests) == 1
        assert session._investigation is None


@pytest.mark.parametrize('message', [
    'Inspect `PRAGMA table_info(attrs)` next.',
    'Inspect the attribute table. Suggested query: PRAGMA table_info(attrs);',
])
def test_matching_success_is_discussed_once_without_environment_execution_or_verification(message):
    model = Model(reply(message), reply(sources=['O1']))
    with start(model) as session:
        first = propose(session)
        assert set(first.to_dict()) == PUBLIC_FIELDS
        assert session.public_receipts == []
        session.observe(action=query(SCHEMA_SQL), observation=SCHEMA)
        assert session.report()['model_calls'] == len(model.requests) == 1
        second = session.brief(context=BUDGET)
        assert second is not None and second.sources == ['O1']
        prompt = model.requests[-1]['messages'][1]['content']
        assert 'investigation_result' in prompt and first.reply_id in prompt
        assert 'now supplies the complete observed structure' in prompt
        assert 'targeted value/key observation' in prompt
        assert 'Find which attribute describes the leading brand.' in prompt
        assert json.dumps(SCHEMA) in prompt
        assert 'MAIN AGENT CANDIDATE (unexecuted)' not in prompt
        assert second.delivery['adoption'] == 'not_observed'
        assert session.pending_request is None
        assert all(job['observation_requests'] == [] for job in session.report()['jobs'])
        assert session.brief(context=BUDGET) is None
        session.observe(action=query('SELECT COUNT(*) FROM attrs'),
                        observation='Query result:\n\nCOUNT(*)\n--------\n2')
        assert session.brief(context=BUDGET) is None
        assert session.report()['model_calls'] == len(model.requests) == 2


def test_new_delivered_observation_replaces_the_old_target_and_uses_shared_calls():
    values_sql = 'SELECT DISTINCT attr_key FROM attrs LIMIT 4'
    model = Model(reply('Inspect `PRAGMA table_info(attrs)`.'),
                  reply(f'Test the remaining meaning with `{values_sql}`.', ['O1']),
                  reply('The values include brand; the join and answer remain unresolved.', ['O2']))
    with start(model, max_model_calls=3, max_requests=3) as session:
        propose(session)
        session.observe(action=query(SCHEMA_SQL), observation=SCHEMA)
        assert session.brief(context=BUDGET).status == 'ok'
        session.observe(action=query(values_sql), observation='Query result:\n\nattr_key\n--------\nbrand')
        last = session.brief(context=BUDGET)
        assert last.status == 'ok' and last.delivery['adoption'] == 'not_observed'
        assert session.brief(context=BUDGET) is None
        assert session.report()['requests'] == session.report()['model_calls'] == len(model.requests) == 3


@pytest.mark.parametrize('message', [
    'Use the public evidence independently.',
    'Do not execute `PRAGMA table_info(attrs)`.',
    'Try `PRAGMA table_info(attrs)` or `PRAGMA table_info(other_attrs)`.',
])
def test_a_success_without_a_pending_unambiguous_target_is_silent(message):
    model = Model(reply(message))
    with start(model) as session:
        propose(session)
        session.observe(action=query(SCHEMA_SQL), observation=SCHEMA)
        assert session.brief(context=BUDGET) is None
        assert len(model.requests) == 1


@pytest.mark.parametrize('actual_sql', [
    "SELECT attr_key FROM attrs WHERE attr_val = 'blue' LIMIT 4",
    "SELECT attr_key FROM attrs WHERE attr_val = 'red' LIMIT 1",
    "SELECT attr_key FROM attrs WHERE attr_val = 'red' LIMIT 4 OFFSET 1",
    "SELECT attr_key FROM other_attrs WHERE attr_val = 'red' LIMIT 4",
])
def test_unrelated_or_rewritten_observations_do_not_trigger_followup(actual_sql):
    sql = "SELECT attr_key FROM attrs WHERE attr_val = 'red' LIMIT 4"
    model = Model(reply(f'Inspect `{sql}`.'))
    with start(model) as session:
        propose(session)
        session.observe(action=query(actual_sql), observation='Query result:\n\nattr_key\n--------\nbrand')
        assert session.brief(context=BUDGET) is None
        assert len(model.requests) == 1


def test_a_real_explicit_discussion_consumes_the_old_target_even_without_its_result():
    model = Model(reply('Inspect `PRAGMA table_info(attrs)`.'), reply('No further observation is justified.'))
    with start(model) as session:
        propose(session)
        session.chat('Reconsider using only the existing evidence.', context=BUDGET)
        session.observe(action=query(SCHEMA_SQL), observation=SCHEMA)
        assert session.brief(context=BUDGET) is None
        assert len(model.requests) == 2


def test_failed_followup_consumes_the_old_target_without_an_automatic_retry():
    model = Model(reply('Inspect `PRAGMA table_info(attrs)`.'), RuntimeError('scripted failure'))
    with start(model) as session:
        propose(session)
        session.observe(action=query(SCHEMA_SQL), observation=SCHEMA)
        assert session.brief(context=BUDGET) is None
        session.observe(action=query('SELECT COUNT(*) FROM attrs'),
                        observation='Query result:\n\nCOUNT(*)\n--------\n2')
        assert session.brief(context=BUDGET) is None
        assert session.report()['model_calls'] == len(model.requests) == 2


def test_undelivered_reply_cannot_open_an_investigation():
    message = 'Context ' * 300 + 'Inspect `PRAGMA table_info(attrs)`.'
    model = Model(reply(message))
    with start(model, max_steps=1, max_delivery_chars=2048) as session:
        assert propose(session).status == 'delivery_limit'
        session.observe(action=query(SCHEMA_SQL), observation=SCHEMA)
        assert session.brief(context=BUDGET) is None
        assert len(model.requests) == 1


def test_cancel_discards_the_optional_target_without_blocking_main_actions():
    model = Model(reply('Inspect `PRAGMA table_info(attrs)`.'))
    with start(model) as session:
        propose(session)
        session.cancel('Continue independently.')
        session.observe(action=query(SCHEMA_SQL), observation=SCHEMA)
        assert session.brief(context=BUDGET) is None
        assert len(model.requests) == 1


@pytest.mark.parametrize('remaining', ['queries_remaining', 'actor_calls_remaining'])
def test_zero_budget_suppresses_automatic_followup_and_keeps_explicit_chat_available(remaining):
    model = Model(reply('Inspect `PRAGMA table_info(attrs)`.'), reply(sources=['O1']))
    with start(model) as session:
        propose(session)
        session.observe(action=query(SCHEMA_SQL), observation=SCHEMA)
        assert session.brief(context={**BUDGET, remaining: 0}) is None
        assert len(model.requests) == 1
        assert session.chat('Discuss the actual result without another action.').status == 'ok'
        assert len(model.requests) == 2


@pytest.mark.parametrize('limits', [{'max_model_calls': 1}, {'max_requests': 1}])
def test_followup_does_not_reset_shared_model_or_request_limits(limits):
    model = Model(reply('Inspect `PRAGMA table_info(attrs)`.'))
    with start(model, **limits) as session:
        propose(session)
        session.observe(action=query(SCHEMA_SQL), observation=SCHEMA)
        assert session.brief(context=BUDGET) is None
        assert session.report()['requests'] == session.report()['model_calls'] == len(model.requests) == 1


def test_followup_does_not_extend_the_session_deadline(monkeypatch):
    now = [100.0]
    monkeypatch.setattr('scripts.collaboration_agent.time.monotonic', lambda: now[0])
    model = Model(reply('Inspect `PRAGMA table_info(attrs)`.'))
    with start(model, timeout=5) as session:
        propose(session)
        now[0] = 106.0
        session.observe(action=query(SCHEMA_SQL), observation=SCHEMA)
        assert session.brief(context=BUDGET) is None
        assert len(model.requests) == 1


def test_matched_error_triggers_one_diagnosis_without_verifying_the_observation():
    model = Model(reply('Inspect `PRAGMA table_info(attrs)`.'),
                  reply('That attempt failed; the schema remains unknown.', ['O1']))
    with start(model) as session:
        propose(session)
        session.observe(action=query(SCHEMA_SQL), observation='Query result:\n\nERROR: no such table: attrs')
        result = session.brief(context=BUDGET)
        assert result.status == 'ok'
        prompt = model.requests[-1]['messages'][1]['content']
        assert 'KNOWN OBSTACLE (suggested_query_failed)' in prompt
        assert 'ERROR: no such table: attrs' in prompt
        assert result.delivery['adoption'] == 'not_observed'
        assert session.observation_count == 1
        assert session.brief(context=BUDGET) is None
        assert len(model.requests) == 2


def test_receipt_matching_requires_new_current_complete_evidence_and_preserves_limits():
    sql = "SELECT attr_key FROM attrs WHERE attr_val = 'Red' LIMIT 4"
    investigation = {'origin_reply_id': 'reply-1', 'created_after_observation_count': 1,
                     'proposed_action': query(sql), 'stage': 'live'}
    base = {'action': query(sql), 'observation': 'Query result:\n\nattr_key\n--------\nbrand', 'stage': 'live'}
    receipts = [base, {**base, 'stage': 'before'}, {**base, 'instance_complete': True},
                {**base, 'truncated': True}, {**base, 'observation': 'Question 1: CORRECT!'},
                {**base, 'action': query(sql.replace('LIMIT 4', 'LIMIT 1'))},
                {**base, 'action': query(sql.replace("'Red'", "'red'"))},
                {**base, 'action': query("select /* same command */ attr_key FROM attrs WHERE attr_val = 'Red' limit 4;")}]
    before = deepcopy(receipts)
    assert related_observations(investigation, receipts) == ['O8']
    assert receipts == before


def test_investigation_retrieval_uses_its_action_only_when_no_actor_candidate_exists():
    adapter = make_evidence_adapter('clbench-database', True, config())
    adapter.start('before')
    adapter.observe_receipts([category_receipt()], question_index=0, stage='before')
    adapter.observe_receipts([category_receipt(1, table='books', values=('Books', 'Beauty'))],
                             question_index=1, stage='before')
    investigation = {'proposed_action': query("SELECT main_cat FROM inventory WHERE main_cat = 'Electronics'"),
                     'stage': 'before'}
    without = adapter.prepare_experience('task', 'question', None, [], 'before')
    assert profile_tables(without) == []
    snapshot = adapter.prepare_experience('task', 'question', None, [], 'before', investigation=investigation)
    assert profile_tables(snapshot)[0] == 'inventory'
    explicit = query("SELECT label FROM books WHERE label = 'Books'")
    snapshot = adapter.prepare_experience('task', 'question', explicit, [], 'before', investigation=investigation)
    assert profile_tables(snapshot)[0] == 'books'


def test_generic_session_does_not_interpret_quoted_sql_as_a_database_investigation(monkeypatch):
    def unexpected(*args, **kwargs):
        raise AssertionError('Generic session interpreted SQL')
    monkeypatch.setattr('scripts.collaboration_domain.proposed_observation', unexpected)
    model = Model(reply('Inspect `PRAGMA table_info(attrs)`.'))
    with EGAB(model).start('Inspect a cabinet.', environment_id='alfworld-public-v1') as session:
        assert session.chat('What is unknown?').status == 'ok'
        assert len(model.requests) == 1
