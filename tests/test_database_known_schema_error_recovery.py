"""A new disproven field can reuse a complete schema without reopening all errors."""

import sqlite3

import pytest

from egab import EGAB
from scripts.database_assistance import prepare_turn
from scripts.database_evidence import annotate_receipt
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, prompt_request, reply
from tests.test_database_query_focus import historical_source, receipt


def failure(column='review_count'):
    return {'action': {'action': 'QUERY', 'content': f'SELECT SUM({column}>4) FROM inventory;'},
            'observation': 'Query result:\n\nERROR: no such column: ' + column}


def test_a_fresh_missing_column_reuses_the_actual_complete_schema_once():
    with sqlite3.connect(':memory:') as db:
        db.executescript('CREATE TABLE inventory(product_key TEXT PRIMARY KEY,price REAL);'
                         "INSERT INTO inventory VALUES ('A',25);")
        history = {'Q0:O1': historical_source(receipt(db, 'PRAGMA table_info(inventory);'))}
        values = [failure()]
        result = prepare_turn('How many products have at least five reviews?', 'Help.', receipts=values,
                              sources=history, new_historical_ids=set(), new_receipt_ids={'O1'}, automatic=True)
        assert result['gap'] is not None
        assert result['gap']['schema_error_evidence_ids'] == ['Q0:O1']
        assert 'lacks review_count' in result['gap']['objective']
        assert 'Do not guess another spelling' in result['gap']['objective']
        assert 'Q0:O1' in result['historical_source_ids']
        assert 'O1' in result['brief_support']['new_source_ids']
        values.append(failure())
        repeated = prepare_turn('How many products have at least five reviews?', 'Help.', receipts=values,
                                sources=history, new_historical_ids=set(), new_receipt_ids={'O2'}, automatic=True)
        assert repeated['gap'] is None


@pytest.mark.parametrize('missing', ['rtg_ct', 'review_ct'])
def test_executed_boolean_sum_with_output_alias_reuses_schema_for_the_named_missing_field(missing):
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE items_g2(ref_id TEXT PRIMARY KEY,prc REAL,avg_rtg REAL)')
        sources = {'Q0:O1': historical_source(receipt(db, 'PRAGMA table_info(items_g2);'))}
        value = {'action': {'action': 'QUERY', 'content':
                 f'SELECT SUM(prc > 50 AND {missing} >= 5 AND avg_rtg < 3.0) AS count FROM items_g2'},
                 'observation': 'Query result:\nERROR: no such column: ' + missing}
        projection = annotate_receipt(value['action'], value['observation'])
        assert projection['tables'] == ['items_g2'] and projection['missing_identifier'] == missing
        result = prepare_turn('How many products priced above $50 have at least 5 reviews '
                              'and an average review rating below 3.0?', 'Help.',
                              receipts=[value], sources=sources, new_historical_ids=set(),
                              new_receipt_ids={'O1'}, automatic=True)
        assert result['gap']['schema_error_evidence_ids'] == ['Q0:O1']
        assert f'items_g2 lacks {missing}' in result['gap']['objective']
        assert 'O1' in result['brief_support']['new_source_ids']
        assert 'actual review rows' in result['gap']['objective']
        repeated = prepare_turn('How many products have at least 5 reviews?', 'Help.',
                                receipts=[value, {**value, 'observation': value['observation'].upper(),
                                    'action': {'action': 'QUERY', 'content': value['action']['content'].upper()}}],
                                sources=sources, new_historical_ids=set(), new_receipt_ids={'O2'}, automatic=True)
        assert repeated['gap'] is None


NESTED_QUERIES = (
    'SELECT COUNT(*) FROM fdbk_g1 WHERE item_id IN '
    '(SELECT ref_id FROM items_g2 WHERE prc > 50) AND rtg_ct >= 5 AND avg_rtg < 3.0;',
    'SELECT COUNT(*) FROM items_g2 WHERE prc > 50 AND '
    '(SELECT COUNT(*) FROM fdbk_g1 WHERE fdbk_g1.item_id = items_g2.ref_id '
    'AND rtg_ct >= 5 AND avg_rtg < 3.0) > 0',
)


@pytest.mark.parametrize('sql', NESTED_QUERIES)
def test_nested_actual_error_reuses_complete_schemas_for_all_tables_once(sql):
    with sqlite3.connect(':memory:') as db:
        db.executescript('CREATE TABLE items_g2(ref_id TEXT PRIMARY KEY,prc REAL,avg_rtg REAL);'
                         'CREATE TABLE fdbk_g1(item_id TEXT,rtg REAL);')
        sources = {'Q0:O1': historical_source(receipt(db, 'PRAGMA table_info(items_g2);')),
                   'Q0:O2': historical_source(receipt(db, 'PRAGMA table_info(fdbk_g1);'))}
        value = {'action': {'action': 'QUERY', 'content': sql},
                 'observation': 'Query result:\nERROR: no such column: rtg_ct'}
        task = 'How many products priced above $50 have at least 5 reviews and an average review rating below 3.0?'
        result = prepare_turn(task, 'Help.', receipts=[value], sources=sources,
                              new_historical_ids=set(), new_receipt_ids={'O1'}, automatic=True)
        assert set(result['gap']['schema_error_evidence_ids']) == {'Q0:O1', 'Q0:O2'}
        assert 'all lack rtg_ct' in result['gap']['objective']
        assert 'O1' in result['brief_support']['new_source_ids']
        alternate = {**value, 'action': {'action': 'QUERY', 'content':
                     NESTED_QUERIES[0] if sql == NESTED_QUERIES[1] else NESTED_QUERIES[1]}}
        repeated = prepare_turn(task, 'Help.', receipts=[value, alternate], sources=sources,
                                new_historical_ids=set(), new_receipt_ids={'O2'}, automatic=True)
        assert repeated['gap'] is None


@pytest.mark.parametrize('unsupported', ['missing_schema', 'partial_schema', 'stale_schema', 'known_in_other_table', 'cte'])
def test_nested_actual_error_does_not_open_with_unproved_or_incomplete_scope(unsupported):
    with sqlite3.connect(':memory:') as db:
        db.executescript('CREATE TABLE items_g2(ref_id TEXT PRIMARY KEY,prc REAL,avg_rtg REAL);'
                         'CREATE TABLE fdbk_g1(item_id TEXT,rtg REAL'
                         + (',rtg_ct INTEGER' if unsupported == 'known_in_other_table' else '') + ');')
        sources = {'Q0:O1': historical_source(receipt(db, 'PRAGMA table_info(items_g2);')),
                   'Q0:O2': historical_source(receipt(db, 'PRAGMA table_info(fdbk_g1);'))}
        if unsupported == 'missing_schema':
            sources.pop('Q0:O2')
        elif unsupported == 'partial_schema':
            sources['Q0:O2']['schema']['complete'] = False
            for item in sources['Q0:O2']['knowledge']:
                if item['kind'] == 'table_schema':
                    item['complete'] = False
        elif unsupported == 'stale_schema':
            sources['Q0:O2']['status'] = 'stale'
        sql = (NESTED_QUERIES[0] if unsupported != 'cte' else
               'WITH selected AS (SELECT ref_id,prc FROM items_g2) '
               'SELECT COUNT(*) FROM selected WHERE rtg_ct >= 5')
        value = {'action': {'action': 'QUERY', 'content': sql},
                 'observation': 'Query result:\nERROR: no such column: rtg_ct'}
        result = prepare_turn('How many products have at least five reviews?', 'Help.',
                              receipts=[value], sources=sources, new_historical_ids=set(),
                              new_receipt_ids={'O1'}, automatic=True)
        assert result['gap'] is None


@pytest.mark.parametrize('unsupported', ['known_field', 'multiple_tables', 'qualified_scope'])
def test_executed_error_requires_unambiguous_absence_from_the_complete_table_schema(unsupported):
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE inventory(product_key TEXT PRIMARY KEY,price REAL)')
        sources = {'Q0:O1': historical_source(receipt(db, 'PRAGMA table_info(inventory);'))}
        value = failure('price' if unsupported == 'known_field' else 'review_count')
        if unsupported == 'multiple_tables':
            value['action']['content'] = 'SELECT SUM(review_count>4) AS count FROM inventory, other_inventory;'
        elif unsupported == 'qualified_scope':
            value = failure('missing_scope.review_count')
        result = prepare_turn('How many products have at least five reviews?', 'Help.',
                              receipts=[value], sources=sources, new_historical_ids=set(),
                              new_receipt_ids={'O1'}, automatic=True)
        assert result['gap'] is None


@pytest.mark.parametrize('unsupported', ['absent', 'stale', 'partial', 'syntax', 'unrelated_task'])
def test_unrelated_or_structurally_unsupported_errors_do_not_open_a_consultation(unsupported):
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE inventory(product_key TEXT PRIMARY KEY,price REAL)')
        source = historical_source(receipt(db, 'PRAGMA table_info(inventory);'))
        sources = {'Q0:O1': source}
        if unsupported == 'absent':
            sources = {}
        elif unsupported == 'stale':
            source['status'] = 'stale'
        elif unsupported == 'partial':
            source['schema']['complete'] = False
            for item in source['knowledge']:
                if item['kind'] == 'table_schema':
                    item['complete'] = False
        value = failure()
        if unsupported == 'syntax':
            value = {'action': {'action': 'QUERY', 'content': 'SELECT broken ('},
                     'observation': 'Query result:\n\nERROR: incomplete input'}
        task = ('Inspect inventory.' if unsupported == 'unrelated_task'
                else 'How many products have at least five reviews?')
        result = prepare_turn(task, 'Help.', receipts=[value], sources=sources,
                              new_historical_ids=set(), new_receipt_ids={'O1'}, automatic=True)
        assert result['gap'] is None


def test_the_session_delivers_a_recovery_without_spending_an_environment_query():
    model = Model(reply('The complete structure has no review_count. '
                        "Suggested query: SELECT name FROM sqlite_master WHERE type='table';", ['Q0:O1', 'O1']))
    egab = EGAB(model, experience=True)
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE inventory(product_key TEXT PRIMARY KEY,price REAL)')
        with egab.start('Observe the inventory structure.', environment_id='clbench-database', environment='current') as earlier:
            observe_sql(earlier, db, 'PRAGMA table_info(inventory);')
        with egab.start('How many products have at least five reviews?', environment_id='clbench-database', environment='current') as session:
            session.observe(**failure())
            result = session.brief()
            assert result is not None and result.status == 'ok'
            assert 'no review_count' in result.message
            assert session.observation_count == 1
            assert 'complete public schema for inventory lacks review_count' in prompt_request(model)
            assert session.brief() is None
    assert len(model.requests) == 1
