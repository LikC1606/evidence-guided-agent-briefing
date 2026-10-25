"""Keep an all-NULL candidate sample from becoming a joint-match dead end."""

from copy import deepcopy
import json
import os
from pathlib import Path
import sqlite3

import pytest

from egab import EGAB
from scripts.collaboration_agent import CollaborationConfig
from scripts.collaboration_domain import DatabaseEvidenceAdapter
from scripts.database_task_contract import build_task_contract
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, reply
from tests.test_database_query_focus import historical_source, receipt


TASK = ('For verified electronics reviews, how much longer on average are 1-star '
        'review bodies than 5-star review bodies? Only count non-empty body text. '
        'You have access to a SQLite database with three separate product datasets. '
        'Each dataset has its own set of tables.')
CATALOG = "SELECT name FROM sqlite_master WHERE type='table';"
DISCOVERY = 'PRAGMA table_info("feedback_b");'
JOINS = ('FROM feedback_a r LEFT JOIN stock p1 ON r.item_id=p1.ref_id '
         'LEFT JOIN stock p2 ON r.ref_id=p2.ref_id ')
COMPARISON = (
    'SELECT r.id AS review_row_id,r.item_id AS link_1,r.ref_id AS link_2,'
    'r.ttl AS review_title,substr(r.body,1,240) AS review_excerpt,'
    'p1.ref_id AS product_key_1,p1.ttl AS product_title_1,p1.prc AS product_price_1,'
    'p2.ref_id AS product_key_2,p2.ttl AS product_title_2,p2.prc AS product_price_2 '
    + JOINS + 'WHERE r.item_id IS NOT r.ref_id ORDER BY r.id LIMIT 2;')
JOINT_MATCH = COMPARISON.replace('LEFT JOIN', 'INNER JOIN')


@pytest.fixture
def database():
    with sqlite3.connect(':memory:') as db:
        db.executescript(
            'CREATE TABLE stock(ref_id TEXT PRIMARY KEY,ttl TEXT,prc REAL);'
            "INSERT INTO stock VALUES ('A','USB cable',60),('B','Camera',70);"
            'CREATE TABLE feedback_a(id INTEGER PRIMARY KEY,item_id TEXT,ref_id TEXT,'
            'rtg REAL,vrf INTEGER,ttl TEXT,body TEXT);'
            "INSERT INTO feedback_a VALUES (1,'C','D',1,1,'Pencil','Good pencil'),"
            "(2,'E','F',5,1,'Pen','Good ink'),(3,'A','G',1,1,'Cable','USB cable'),"
            "(4,'H','B',5,1,'Camera','Camera works');"
            'CREATE TABLE feedback_b(id INTEGER PRIMARY KEY,item_id TEXT,ref_id TEXT,'
            'rtg REAL,vrf INTEGER,ttl TEXT,body TEXT);')
        yield db


def prepared_adapter(db, *, comparison=COMPARISON, extra=(), catalog=True):
    observations = [receipt(db, sql) for sql in (
        'PRAGMA table_info(stock);', 'SELECT ttl,prc FROM stock LIMIT 5;',
        'PRAGMA table_info(feedback_a);', comparison, *extra)]
    sources = {f'O{i}': {**deepcopy(item), 'source': 'main_observation'}
               for i, item in enumerate(observations, 1)}
    if catalog:
        sources['Q0:O1'] = historical_source(receipt(db, CATALOG))
    adapter = DatabaseEvidenceAdapter(experience=False, config=CollaborationConfig())
    prepared = adapter.prepare_turn(TASK, 'Choose the next observation.', receipts=observations,
        sources=sources, new_receipt_ids={f'O{len(observations)}'}, new_historical_ids=set(), automatic=True)
    return adapter, sources, prepared


def validate(adapter, sources, sql):
    return adapter.validate_reply({'message': 'Suggested query: ' + sql}, sources=sources)


@pytest.mark.parametrize('sql', [
    JOINT_MATCH,
    JOINT_MATCH.replace('INNER JOIN', 'JOIN'),
    JOINT_MATCH.replace(' r ', ' AS r ').replace(' p1 ', ' AS p1 ').replace(' p2 ', ' AS p2 '),
    JOINT_MATCH.replace('r.item_id=p1.ref_id', '(p1.ref_id=r.item_id)')
               .replace('r.ref_id=p2.ref_id', '(p2.ref_id=r.ref_id)'),
    JOINT_MATCH.replace('feedback_a', '"feedback_a"').replace('stock', '[stock]')
               .replace('r.item_id', 'r."item_id"'),
    'SELECT r.id ' + JOINS + 'WHERE p1.ref_id IS NOT NULL AND p2.ref_id IS NOT NULL LIMIT 5;',
    'SELECT r.id ' + JOINS.replace('LEFT JOIN stock p1', 'INNER JOIN stock p1')
        + 'WHERE (p2.ref_id IS NOT NULL) LIMIT 5;',
    'SELECT COUNT(*) AS shared_matches ' + JOINS.replace('LEFT JOIN', 'JOIN') + ';',
])
def test_joint_matching_after_an_actual_unmatched_sample_is_repaired(database, sql):
    adapter, sources, prepared = prepared_adapter(database)
    relation = next(item for item in prepared['property_decisions']
                    if item['decision'] == 'product_review_relation')
    assert relation['state'] == 'pairing_unresolved'
    reason = validate(adapter, sources, sql)
    assert reason and 'BOTH candidate links' in reason and '["O4"]' in reason
    assert 'bounded sample' in reason and 'not proof of whole-table zero' in reason
    assert 'Suggested query: ' + DISCOVERY in reason


@pytest.mark.parametrize('sql', [
    CATALOG,
    'PRAGMA foreign_key_list(feedback_a);',
    DISCOVERY,
    'SELECT id,item_id,ref_id,ttl,substr(body,1,240) FROM feedback_b LIMIT 5;',
    'SELECT COUNT(*) AS reviews,SUM(p1.ref_id IS NOT NULL) AS candidate_1,'
        'SUM(p2.ref_id IS NOT NULL) AS candidate_2 ' + JOINS + ';',
    'SELECT COUNT(*),SUM(EXISTS(SELECT 1 FROM stock p WHERE p.ref_id=r.item_id)),'
        'SUM(EXISTS(SELECT 1 FROM stock p WHERE p.ref_id=r.ref_id)) FROM feedback_a r;',
    'SELECT r.id,p.ttl FROM feedback_a r JOIN stock p ON r.item_id=p.ref_id LIMIT 5;',
    'SELECT r.id,p.ttl FROM feedback_a r JOIN stock p ON r.ref_id=p.ref_id LIMIT 5;',
    'SELECT r.id,p1.ttl,p2.ttl ' + JOINS + 'WHERE p1.ref_id IS NOT NULL LIMIT 5;',
    'SELECT r.id,p1.ttl,p2.ttl ' + JOINS
        + 'WHERE p1.ref_id IS NOT NULL OR p2.ref_id IS NOT NULL LIMIT 5;',
    'SELECT r.id,p1.ttl,p2.ttl ' + JOINS
        + 'WHERE NOT (p1.ref_id IS NULL AND p2.ref_id IS NULL) LIMIT 5;',
    'SELECT r.id,p1.ttl,p2.ttl ' + JOINS
        + 'WHERE p1.ref_id IS NULL OR p2.ref_id IS NULL LIMIT 5;',
    COMPARISON.replace('LIMIT 2', 'LIMIT 2 OFFSET 2'),
    'SELECT item_id,ref_id,COUNT(*) FROM feedback_a '
        'WHERE item_id=ref_id GROUP BY item_id,ref_id LIMIT 5;',
    'SELECT r.id,p.ttl FROM feedback_a r JOIN stock p '
        'ON r.item_id=p.ref_id OR r.ref_id=p.ref_id LIMIT 5;',
    'SELECT r.id,p.ttl FROM feedback_a r JOIN stock p ON r.item_id=p.ref_id UNION ALL '
        'SELECT r.id,p.ttl FROM feedback_a r JOIN stock p ON r.ref_id=p.ref_id LIMIT 5;',
])
def test_independent_candidates_and_new_observations_remain_available(database, sql):
    adapter, sources, _ = prepared_adapter(database)
    assert validate(adapter, sources, sql) is None


def test_joint_empty_does_not_disprove_either_independent_candidate(database):
    assert database.execute(JOINT_MATCH).fetchall() == []
    assert database.execute('SELECT COUNT(*) FROM feedback_a r JOIN stock p '
                            'ON r.item_id=p.ref_id').fetchone() == (1,)
    assert database.execute('SELECT COUNT(*) FROM feedback_a r JOIN stock p '
                            'ON r.ref_id=p.ref_id').fetchone() == (1,)
    adapter, sources, _ = prepared_adapter(database, extra=(JOINT_MATCH,))
    assert validate(adapter, sources, JOINT_MATCH)


def test_absent_catalog_feedback_supplies_a_real_recovery_command(database):
    adapter, sources, _ = prepared_adapter(database, catalog=False)
    reason = validate(adapter, sources, JOINT_MATCH)
    assert 'Suggested query: ' + CATALOG in reason
    assert 'feedback_b' not in reason


def test_later_actual_matches_end_the_unmatched_only_restriction(database):
    adapter, sources, prepared = prepared_adapter(
        database, extra=(COMPARISON.replace('LIMIT 2', 'LIMIT 4'),))
    relation = next(item for item in prepared['property_decisions']
                    if item['decision'] == 'product_review_relation')
    assert relation['state'] == 'comparison_observed'
    assert validate(adapter, sources, JOINT_MATCH) is None


@pytest.mark.parametrize('sql', [
    JOINT_MATCH.replace('r.ref_id=p2.ref_id', 'r.ref_id=p2.prc'),
    JOINT_MATCH.replace('r.ref_id=p2.ref_id', 'r.ref_id=p2.ttl'),
    JOINT_MATCH.replace('r.ref_id=p2.ref_id', 'r.item_id=p2.ref_id'),
    JOINT_MATCH.replace('r.ref_id=p2.ref_id', 'NOT (r.ref_id=p2.ref_id)'),
    JOINT_MATCH.replace('r.ref_id=p2.ref_id', 'r.ref_id=p2.ref_id OR r.rtg=1'),
])
def test_other_keys_and_boolean_hypotheses_are_not_classified_as_the_dead_end(database, sql):
    adapter, sources, _ = prepared_adapter(database)
    assert validate(adapter, sources, sql) is None


def test_actual_helper_repair_is_advice_only_and_does_not_advance_actor_cursor(database):
    model = Model(reply('Suggested query: ' + JOINT_MATCH, ['O4']),
                  reply('The prefix leaves both candidates unresolved. Suggested query: ' + CATALOG, ['O4']))
    with EGAB(model, experience=False).start(TASK, environment_id='clbench-database') as session:
        for sql in ('PRAGMA table_info(stock);', 'SELECT ttl,prc FROM stock LIMIT 5;',
                    'PRAGMA table_info(feedback_a);', COMPARISON):
            observe_sql(session, database, sql)
        executed = []
        database.set_trace_callback(executed.append)
        result = session.chat('Use the latest comparison to advance the unresolved pairing.')
        assert result.status == 'ok' and CATALOG in result.message
        assert result.cost['model_calls'] == 2 and session.observation_count == 4
        assert 'BOTH candidate links' in json.dumps(model.requests[1])
        assert executed == []


@pytest.mark.skipif(not os.environ.get('EGAB_PUBLIC_PAIRING_REPLAY'),
                    reason='optional sanitized public attempt directory')
def test_attempt03_real_gap_decision_and_helper_proposal_are_rejected():
    directory = Path(os.environ['EGAB_PUBLIC_PAIRING_REPLAY'])
    episode = json.loads((directory / 'public-episode.json').read_text())
    public = json.loads((directory / 'helper-pairing-progression.json').read_text())
    adapter = DatabaseEvidenceAdapter(experience=False, config=CollaborationConfig())
    # Frozen public boundaries replay the exact prepared state, without a
    # benchmark database, raw actor calls, terminal result or scorer access.
    adapter._reply_context = (build_task_contract(episode['prompt']), episode['receipts'][:3],
                             public['first_pairing_gap']['gap'],
                             public['first_pairing_visible']['property_decisions'], False)
    message = public['first_pairing_reply']['message']
    reason = adapter.validate_reply({'message': message}, sources={})
    assert reason and 'BOTH candidate links' in reason and '["O3"]' in reason
    assert 'Suggested query: ' + CATALOG in reason
    assert validate(adapter, {}, CATALOG) is None
