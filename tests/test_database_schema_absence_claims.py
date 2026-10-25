"""Complete public schemas constrain advice about column absence too."""
from copy import deepcopy
import json
import sqlite3

import pytest

from egab import CollaborationConfig, EGAB
from scripts.benchmark_database import DatabaseSession
from scripts.database_assistance import contradicted_schema_claim
from scripts.database_evidence import annotate_receipt
from tests.test_collaboration_agent import Model


def schema_source(table='feedback', columns=('id', 'item_id', 'ref_id', 'ts')):
    return {'outcome': 'success', 'schema': {
        'kind': 'table_schema', 'table': table, 'complete': True,
        'columns': [{'name': name, 'type': 'TEXT'} for name in columns]}}


@pytest.mark.parametrize('message', [
    "However, the 'item_id' column does not exist in 'feedback'. Instead, use 'ref_id'.",
    'The item_id column is missing from the feedback table.',
    'Column item_id is not present in feedback.',
    'item_id is not available in table feedback.',
    'The feedback table does not have the item_id column.',
    'feedback does not contain column item_id.',
    'feedback has no item_id column.',
    'feedback lacks item_id.',
    'What is missing? The feedback table does not have item_id.',
])
def test_complete_schema_contradicts_explicit_table_column_absence(message):
    source = schema_source()
    before = deepcopy(source)
    reason = contradicted_schema_claim(message, [source])
    assert reason and 'feedback' in reason and 'item_id' in reason
    assert 'scope' in reason
    assert source == before


@pytest.mark.parametrize('message', [
    'Does the item_id column not exist in feedback?',
    'Is item_id missing from feedback?',
    'What evidence confirms that feedback lacks item_id?',
    'Verify whether feedback lacks item_id.',
    'If feedback lacks item_id, inspect an alternative.',
    'Assuming feedback does not have item_id, inspect an alternative.',
    'The hypothesis is that feedback has no item_id column.',
    'feedback might not have item_id.',
    'The missing-column error does not establish that feedback lacks item_id.',
    'The item_id column does not exist in products.',
    'feedback lacks product_id.',
    'The item_id column does not exist.',
    'The outer derived relation lacks item_id; feedback has item_id.',
    'feedback has item_id.',
    'feedback does not lack item_id.',
])
def test_absence_checker_keeps_questions_hypotheses_and_other_scopes_unknown(message):
    assert contradicted_schema_claim(message, [schema_source()]) is None


@pytest.mark.parametrize('change', [
    {'status': 'stale'}, {'truncated': True}, {'instance_complete': True},
    {'outcome': 'error'}, {'outcome': 'terminal'}, {'outcome': 'unknown'},
    {'schema': {**schema_source()['schema'], 'complete': False}},
    {'schema': {key: value for key, value in schema_source()['schema'].items()
                if key != 'complete'}},
])
def test_absence_checker_requires_complete_current_successful_untruncated_schema(change):
    assert contradicted_schema_claim('feedback lacks item_id.',
                                     [{**schema_source(), **change}]) is None


def test_conflicting_complete_schemas_do_not_establish_current_column_presence():
    full = schema_source()
    changed = schema_source(columns=('id', 'ref_id', 'ts'))
    for sources in ([full, changed], [changed, full]):
        assert contradicted_schema_claim('feedback lacks item_id.', sources) is None
    # Repeated compatible evidence and catalog schema projections are usable.
    catalog = {'outcome': 'success', 'knowledge': [full['schema']]}
    assert contradicted_schema_claim('feedback lacks item_id.', [full, catalog])


def public_sql(connection, sql):
    """Execute only a disposable in-memory fixture and format its public result."""
    action = {'action': 'QUERY', 'content': sql}
    try:
        cursor = connection.execute(sql)
        headers = [column[0] for column in cursor.description]
        rows = [['NULL' if value is None else str(value) for value in row]
                for row in cursor.fetchall()]
        body = '\n'.join([' | '.join(headers), '-+-'.join('-' * len(h) for h in headers),
                          *(' | '.join(row) for row in rows)])
        observation = 'Query result:\n\n' + body
    except sqlite3.OperationalError as error:
        observation = 'Query result:\nERROR: ' + str(error)
    return {'action': action, 'observation': observation}


def test_real_sqlite_scope_error_does_not_remove_a_column_and_advice_repairs(tmp_path):
    with sqlite3.connect(':memory:') as connection:
        connection.executescript('''
            CREATE TABLE feedback(id INTEGER PRIMARY KEY, item_id TEXT, ref_id TEXT, ts INTEGER);
            CREATE TABLE products(ref_id TEXT PRIMARY KEY, price REAL);
            INSERT INTO feedback VALUES(1, 'p1', 'alternate-key', 1000);
            INSERT INTO products VALUES('p1', 50);
        ''')
        schema = public_sql(connection, 'PRAGMA table_info(feedback)')
        broken_sql = ('SELECT COUNT(*) FROM (SELECT item_id FROM feedback) AS review_ids '
                      'JOIN products ON feedback.item_id=products.ref_id')
        error = public_sql(connection, broken_sql)
        annotation = annotate_receipt(error['action'], error['observation'])
        assert annotation['outcome'] == 'error'
        assert annotation['knowledge'][0]['scope'] == 'query'
        assert 'no such column: feedback.item_id' in error['observation']
        schema_annotation = annotate_receipt(schema['action'], schema['observation'])
        assert schema_annotation['schema']['complete']
        assert contradicted_schema_claim('feedback lacks item_id.', [annotation]) is None
        assert contradicted_schema_claim('feedback has item_id.', [schema_annotation, annotation]) is None

        corrected_sql = broken_sql.replace('ON feedback.item_id', 'ON review_ids.item_id')
        assert connection.execute(corrected_sql).fetchone()[0] == 1

    host = DatabaseSession(None, {'memory_max_facts': 48, 'memory_max_chars': 8000},
                           'egab_no_experience', 0, tmp_path)
    host.current = {'question_index': 0}
    bad = "However, the 'item_id' column does not exist in 'feedback'. Instead, use 'ref_id'."
    fixed = ('The public feedback schema includes item_id. The outer query must refer to '
             'review_ids.item_id because feedback is inside the derived relation. '
             'This error does not establish an alternative linking key.')

    def reply(message):
        return {'tool': 'respond_to_main_agent',
                'arguments': {'kind': 'information', 'message': message, 'progress': {
                    'completed': '', 'remaining': 'Repair the query scope.',
                    'evidence_ids': ['O2', 'O1']}}}

    model = Model(reply(bad), reply(fixed))
    with EGAB(model, response_validator=host.validate_advice,
              config=CollaborationConfig(max_steps=2, max_model_calls=2)).start(
                  'Diagnose the query error using the public schema.') as session:
        session.observe(**schema)
        session.observe(**error)
        result = session.ask('Does this error show that the linking column is absent?')
        assert result.status == 'ok' and result.message == fixed
        assert result.cost['model_calls'] == len(model.requests) == 2
        validations = [event for event in session.events if event['event'] == 'response_validation']
        assert [event['accepted'] for event in validations] == [False, True]
        assert 'complete public schema' in json.dumps(model.requests[1]['messages'])
        assert len(session.public_receipts) == 2


@pytest.mark.parametrize('change', [{'status': 'stale'}, {'stage': 'old-stage'}, {'truncated': True}])
def test_session_citation_cannot_promote_an_ineligible_schema(tmp_path, change):
    host = DatabaseSession(None, {'memory_max_facts': 48, 'memory_max_chars': 8000},
                           'egab_no_experience', 0, tmp_path)
    host.current = {'question_index': 0}
    source = {'source': 'historical_experience', 'stage': host.stage,
              **schema_source(), **change}
    arguments = {'message': 'feedback lacks item_id.', 'sources': ['Q0:O1']}
    assert host.validate_advice(arguments, task='', question='', sources={'Q0:O1': source},
                                context={}, prior_replies=[]) is None
