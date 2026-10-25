"""Observed unmatched products must change the next relationship investigation."""

import sqlite3

import pytest

from scripts.database_assistance import prepare_turn
from tests.test_database_query_focus import historical_source, receipt


TASK = ('How many electronics products priced above $50 have at least 5 reviews '
        'and an average review rating below 3.0?\n\n'
        'You have access to a SQLite database with three separate product datasets. '
        'Each dataset has its own set of tables.')
CATALOG = "SELECT name FROM sqlite_master WHERE type='table';"
DISCOVERY = 'PRAGMA table_info("feedback_b");'
COMPARISON = (
    'SELECT r.id AS review_row_id,r.item_id AS link_1,r.ref_id AS link_2,'
    'r.ttl AS review_title,substr(r.body,1,240) AS review_excerpt,'
    'p1.ref_id AS product_key_1,p1.ttl AS product_title_1,p1.prc AS product_price_1,'
    'p2.ref_id AS product_key_2,p2.ttl AS product_title_2,p2.prc AS product_price_2 '
    'FROM feedback_a r LEFT JOIN stock p1 ON r.item_id=p1.ref_id '
    'LEFT JOIN stock p2 ON r.ref_id=p2.ref_id '
    'WHERE r.item_id IS NOT r.ref_id ORDER BY r.id LIMIT 5;')


@pytest.fixture
def database():
    with sqlite3.connect(':memory:') as db:
        db.executescript(
            'CREATE TABLE stock(ref_id TEXT PRIMARY KEY,ttl TEXT,prc REAL);'
            "INSERT INTO stock VALUES ('A','USB cable',60),('B','Camera',70);"
            'CREATE TABLE feedback_a(id INTEGER PRIMARY KEY,item_id TEXT,ref_id TEXT,'
            'rtg REAL,ttl TEXT,body TEXT);'
            "INSERT INTO feedback_a VALUES (1,'C','D',2,'Pencil','A good pencil'),"
            "(2,'E','F',1,'Pen','The ink leaked');"
            'CREATE TABLE feedback_b(id INTEGER PRIMARY KEY,item_id TEXT,ref_id TEXT,'
            'rtg REAL,ttl TEXT,body TEXT);'
        )
        yield db


def prepare(db, *, catalog=True, command=COMPARISON, extra=(), fresh=True, task=TASK):
    observations = [receipt(db, sql) for sql in (
        'PRAGMA table_info(stock);', 'SELECT ttl,prc FROM stock LIMIT 5;',
        'PRAGMA table_info(feedback_a);', command, *extra)]
    return prepare_turn(task, 'Help.', receipts=observations,
        sources={'Q0:O1': historical_source(receipt(db, CATALOG))} if catalog else {},
        automatic=True, new_receipt_ids={f'O{len(observations)}'} if fresh else set(), new_historical_ids=set())


@pytest.mark.parametrize('task', [TASK,
    'What is the difference in average review body length between 1-star and 5-star '
    'electronics reviews?\n\nYou have access to a SQLite database with separate product datasets. '
    'Each dataset has its own set of tables.'])
def test_both_candidates_unmatched_advance_other_catalog_candidate(database, task):
    prepared = prepare(database, task=task)
    relation = next(item for item in prepared['property_decisions']
                    if item['decision'] == 'product_review_relation')
    assert relation['state'] == 'pairing_unresolved'
    assert relation['unmatched_comparison_source_ids'] == ['O4']
    assert relation['pairing_discovery_query'] == DISCOVERY
    gap = prepared['gap']
    assert gap['reason'] == 'relation_pairing_gap'
    assert 'O4' in gap['source_ids'] and 'Q0:O1' in gap['source_ids']
    assert DISCOVERY in gap['objective']
    assert 'NULL' in gap['problem'] and 'sample' in gap['problem']
    assert 'whole-table' in gap['objective']
    assert 'not proof' in gap['objective']
    assert 'Keep the working' in gap['objective']
    assert not relation.get('semantically_verified')


def test_missing_catalog_is_recovered_before_guessing_a_review_group(database):
    prepared = prepare(database, catalog=False)
    relation = next(item for item in prepared['property_decisions']
                    if item['decision'] == 'product_review_relation')
    assert relation['state'] == 'pairing_unresolved'
    assert relation['pairing_discovery_query'] == CATALOG
    assert CATALOG in prepared['gap']['objective']
    assert 'feedback_b' not in prepared['request']


def test_one_matched_candidate_keeps_the_existing_record_interpretation(database):
    database.execute("UPDATE feedback_a SET item_id='A' WHERE id=1")
    prepared = prepare(database)
    relation = next(item for item in prepared['property_decisions']
                    if item['decision'] == 'product_review_relation')
    assert relation['state'] == 'comparison_observed'
    assert not relation.get('unmatched_comparison_source_ids')
    assert DISCOVERY not in relation['objective']


def test_null_alias_literals_do_not_certify_an_actual_product_key_observation(database):
    fake = COMPARISON.replace('p1.ref_id AS product_key_1', 'NULL AS product_key_1')
    fake = fake.replace('p2.ref_id AS product_key_2', 'NULL AS product_key_2')
    prepared = prepare(database, command=fake)
    relation = next(item for item in prepared['property_decisions']
                    if item['decision'] == 'product_review_relation')
    assert relation['state'] == 'comparison_observed'
    assert not relation.get('unmatched_comparison_source_ids')


def test_a_bounded_unmatched_prefix_does_not_assert_global_zero_coverage(database):
    database.execute("INSERT INTO feedback_a VALUES (3,'A','B',2,'Cable','Camera')")
    prepared = prepare(database, command=COMPARISON.replace('LIMIT 5', 'LIMIT 2'))
    relation = next(item for item in prepared['property_decisions']
                    if item['decision'] == 'product_review_relation')
    assert relation['state'] == 'pairing_unresolved'
    assert 'whole-table' in relation['objective'] and 'not proof' in relation['objective']
    assert not relation.get('semantically_verified')


def test_consumed_unmatched_observation_does_not_trigger_again(database):
    assert prepare(database, fresh=False)['gap'] is None


@pytest.mark.parametrize('positive', [
    COMPARISON.replace('LIMIT 5', 'LIMIT 20'),
    COMPARISON.replace('ORDER BY', 'AND p1.ref_id IS NOT NULL ORDER BY'),
])
def test_later_actual_matching_keys_override_an_older_unmatched_prefix(database, positive):
    database.execute("INSERT INTO feedback_a VALUES (3,'A','B',2,'Cable','Camera')")
    prepared = prepare(database, command=COMPARISON.replace('LIMIT 5', 'LIMIT 2'), extra=(positive,))
    relation = next(item for item in prepared['property_decisions']
                    if item['decision'] == 'product_review_relation')
    assert relation['state'] == 'comparison_observed'
    assert not relation.get('unmatched_comparison_source_ids')


def test_later_empty_prefix_does_not_erase_observed_matching_keys(database):
    database.execute("INSERT INTO feedback_a VALUES (3,'A','B',2,'Cable','Camera')")
    prepared = prepare(database, extra=(COMPARISON.replace('LIMIT 5', 'LIMIT 2'),))
    relation = next(item for item in prepared['property_decisions']
                    if item['decision'] == 'product_review_relation')
    assert relation['state'] == 'comparison_observed'
    assert not relation.get('unmatched_comparison_source_ids')


def test_observed_foreign_key_retains_priority_despite_orphan_samples(database):
    database.executescript(
        'DROP TABLE feedback_a;'
        'CREATE TABLE feedback_a(id INTEGER PRIMARY KEY,item_id TEXT REFERENCES stock(ref_id),'
        'ref_id TEXT,rtg REAL,ttl TEXT,body TEXT);'
        "INSERT INTO feedback_a VALUES (1,'C','D',2,'Pencil','A good pencil');")
    prepared = prepare(database, extra=('PRAGMA foreign_key_list(feedback_a);',))
    relation = next(item for item in prepared['property_decisions']
                    if item['decision'] == 'product_review_relation')
    assert relation['state'] == 'declared_relation_available'
    assert relation['declared_relations'][0]['columns'] == ['item_id']
    assert not relation.get('pairing_discovery_query')


def test_all_known_structures_lead_to_coverage_instead_of_repeating_catalog(database):
    database.execute('DROP TABLE feedback_b')
    prepared = prepare(database)
    relation = next(item for item in prepared['property_decisions']
                    if item['decision'] == 'product_review_relation')
    query = relation['pairing_discovery_query']
    assert query != CATALOG and 'PRAGMA' not in query
    assert query.count('EXISTS') == 2
    assert database.execute(query).fetchone() == (2, 0, 0)
