"""A failed qualified reference and a rejected proposal keep their real scope."""

import sqlite3

import pytest

from egab import EGAB
from scripts import benchmark_database as database
from scripts.database_assistance import prepare_turn
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, prompt_request, reply
from tests.test_database_brief_v11 import LedgerModel, advice, plan
from tests.test_database_entry_control_v10 import query
from tests.test_database_query_focus import DESCRIPTION, historical_source, receipt


BAD_SCOPE = ('SELECT COUNT(*) FROM (SELECT product_key FROM feedback) AS selected_reviews '
             'JOIN inventory p ON feedback.product_key=p.product_key')
GOOD_SCOPE = BAD_SCOPE.replace('feedback.product_key=p.', 'selected_reviews.product_key=p.')


@pytest.fixture
def db():
    with sqlite3.connect(':memory:') as connection:
        connection.executescript(
            'CREATE TABLE inventory(product_key TEXT PRIMARY KEY, price REAL);'
            'CREATE TABLE feedback(review_key INTEGER PRIMARY KEY, product_key TEXT, ts INTEGER);'
            "INSERT INTO inventory VALUES ('A',30);"
            "INSERT INTO feedback VALUES (1,'A',1704067200000);"
        )
        yield connection


def test_current_known_column_scope_error_reaches_helper_once(db):
    with pytest.raises(sqlite3.OperationalError, match='no such column: feedback.product_key'):
        db.execute(BAD_SCOPE)
    assert db.execute(GOOD_SCOPE).fetchone() == (1,)
    model = Model(reply('The schema contains product_key; use selected_reviews in the outer query. '
                        'Suggested query: ' + GOOD_SCOPE + ';', ['O1', 'O2', 'O3']))
    with EGAB(model).start('Count matching reviews posted in 2024.', environment_id='clbench-database') as session:
        observe_sql(session, db, 'PRAGMA table_info(inventory)')
        observe_sql(session, db, 'PRAGMA table_info(feedback)')
        session.observe(action={'action': 'QUERY', 'content': BAD_SCOPE},
                        observation='Query result:\n\nERROR: no such column: feedback.product_key')
        result = session.brief()
        assert result is not None and result.status == 'ok'
        request = prompt_request(model)
        assert 'query name-resolution problem' in request
        assert 'not evidence that the column is absent' in request
        assert 'derived table' in request and 'O2' in request
        assert 'REPLY FOCUS:' in request
        # The unrelated raw-time instruction must not replace this concrete
        # failure with another round of time-format discovery.
        target = request.split('ADVANCE ONE DECISION IN THE ORIGINAL TASK:', 1)[1].split(
            'AUTOMATIC CONSULTATION SUPPORT:', 1)[0]
        assert 'profile the RAW time fields' not in target
        assert session.observation_count == 3 and session.brief() is None
    assert len(model.requests) == 1


@pytest.mark.parametrize('variant', ['absent', 'stale', 'unqualified', 'conflicting'])
def test_scope_diagnosis_requires_current_unambiguous_column_proof(db, variant):
    source = historical_source(receipt(db, 'PRAGMA table_info(feedback)'))
    sources = {'Q0:O1': source}
    missing = 'feedback.product_key'
    sql = BAD_SCOPE
    if variant == 'absent':
        missing = 'feedback.unknown_key'
        sql = sql.replace('product_key', 'unknown_key')
    elif variant == 'stale':
        source['status'] = 'stale'
    elif variant == 'unqualified':
        missing = 'product_key'
    else:
        db.execute('ALTER TABLE feedback RENAME COLUMN product_key TO another_key')
        sources['Q0:O2'] = historical_source(receipt(db, 'PRAGMA table_info(feedback)'))
    prepared = prepare_turn('Count matching reviews.', 'Help.', receipts=[{
        'action': {'action': 'QUERY', 'content': sql},
        'observation': 'Query result:\n\nERROR: no such column: ' + missing,
    }], sources=sources)
    assert 'query name-resolution problem' not in prepared['request']


@pytest.mark.parametrize('bad_proposals', [1, 3])
def test_rejected_candidate_reaches_collaborator_once_without_spending_a_query(tmp_path, bad_proposals):
    rejected = {'action': 'QUERY', 'content':
                "SELECT COUNT(*) FROM inventory WHERE main_cat='Office Products'"}
    corrected = {'action': 'QUERY', 'content': 'SELECT COUNT(*) FROM inventory'}
    model = LedgerModel([*[rejected] * bad_proposals, corrected], [advice(
        'Remove the main_cat predicate from this whole-dataset computation. '
        'Suggested query: SELECT COUNT(*) FROM inventory;', ())])
    config = {**plan(), 'semantic_assistance': True, 'query_guard_arms': ['egab_experience']}
    session = database.DatabaseSession(model, config, 'egab_experience', 0, tmp_path)
    native = query()
    native.prompt = 'How many office products are there?' + DESCRIPTION
    action, _ = session.respond(native)
    assert action == corrected
    assert len(session.current['proposal_rejections']) == bad_proposals
    assert session.receipts == [] and session.collaboration.observation_count == 0
    assert session.current['actions'] == [corrected]
    consultations = session.current['consultations']
    assert len(consultations) == 1
    assert consultations[0]['trigger'] == 'query_rejection'
    assert consultations[0]['candidate'] == rejected
    assert [call['role'] for call in model.calls].count('helper') == 1
    helper = next(call for call in model.calls if call['role'] == 'helper')
    helper_text = '\n'.join(message['content'] for message in helper['messages'])
    assert rejected['content'] in helper_text
    assert 'Remove the added' in helper_text
