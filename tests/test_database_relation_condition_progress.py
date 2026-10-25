"""Observed links do not supply the values of unprojected review/product flags."""

import sqlite3

import pytest

from scripts.database_assistance import prepare_turn
from tests.test_database_query_focus import receipt
from tests.test_database_unmatched_review_pair import COMPARISON


TASK = ('For verified electronics reviews, how much longer on average in characters '
        'are 1-star review bodies than 5-star review bodies? Only count non-empty '
        'body text. Round to 1 decimal place.\n\nYou have access to a SQLite database '
        'with three separate product datasets. Each dataset has its own set of tables.')
STRUCTURE = ('PRAGMA table_info(stock);', 'SELECT ttl,prc FROM stock LIMIT 5;',
             'PRAGMA table_info(feedback_a);')
VERIFICATION = 'SELECT DISTINCT "vrf" FROM "feedback_a";'


@pytest.fixture
def database():
    with sqlite3.connect(':memory:') as db:
        db.executescript(
            'CREATE TABLE stock(ref_id TEXT PRIMARY KEY,ttl TEXT,prc REAL,status TEXT);'
            "INSERT INTO stock VALUES ('A','USB cable',60,'live'),('B','Camera',70,'retired');"
            'CREATE TABLE feedback_a(id INTEGER PRIMARY KEY,item_id TEXT,ref_id TEXT,'
            'rtg REAL,ttl TEXT,body TEXT,vrf TEXT,purchase_flag INTEGER);'
            "INSERT INTO feedback_a VALUES (1,'C','A',1,'Cable','Cable broke','Y',1),"
            "(2,'D','B',5,'Camera','Camera works','N',0),"
            "(3,'E','A',1,'Cable','Loose connector',NULL,1);"
            'CREATE TABLE unrelated(vrf TEXT);'
            "INSERT INTO unrelated VALUES ('verified'),('unverified');")
        yield db


def prepare(db, *, task=TASK, extra=(), comparison=True, fresh=True):
    commands = (*STRUCTURE, *((COMPARISON,) if comparison else ()), *extra)
    observations = [receipt(db, sql) for sql in commands]
    return prepare_turn(task, 'Help.', receipts=observations, sources={}, automatic=True,
                        new_receipt_ids={f'O{len(observations)}'} if fresh else set(),
                        new_historical_ids=set())


def relation(prepared):
    return next(item for item in prepared['property_decisions']
                if item['decision'] == 'product_review_relation')


def test_link_comparison_advances_missing_verification_values_before_aggregate(database):
    prepared = prepare(database)
    assert relation(prepared)['state'] == 'comparison_observed'
    missing = relation(prepared)['condition_observation']
    assert missing['decision'] == prepared['gap']['decision'] == 'verification_encoding'
    assert missing['table'] == 'feedback_a' and missing['column'] == 'vrf'
    assert missing['state'] == 'encoding_unobserved'
    assert missing['observation_query'] == VERIFICATION
    assert database.execute(missing['observation_query']).fetchall() == [('Y',), ('N',), (None,)]
    assert VERIFICATION in prepared['gap']['objective']
    assert 'Before writing the original aggregate' in prepared['gap']['objective']
    assert 'Lead with one complete Suggested query: for the original statistic' not in prepared['gap']['objective']
    assert 'O4' in prepared['gap']['source_ids']


@pytest.mark.parametrize('query', [VERIFICATION,
    'SELECT vrf,COUNT(*) FROM feedback_a GROUP BY vrf;'])
def test_new_actual_profile_advances_relation_and_retains_displayed_values(database, query):
    prepared = prepare(database, extra=(query,))
    assert 'condition_observation' not in relation(prepared)
    assert prepared['gap']['decision'] == 'product_review_relation'
    assert 'O5' in prepared['gap']['source_ids']
    assert 'O5' in prepared['brief_support']['new_source_ids']
    assert 'actual displayed values and NULL qualifications' in prepared['gap']['objective']
    assert {'source_id': 'O5', 'kind': 'categorical_profile', 'table': 'feedback_a',
            'column': 'vrf'} in prepared['progress_index']['known_properties']


def test_unrelated_flag_profile_cannot_supply_selected_review_encoding(database):
    prepared = prepare(database, comparison=False, extra=('PRAGMA table_info(unrelated);',
                       'SELECT DISTINCT vrf FROM unrelated;', COMPARISON))
    missing = relation(prepared)['condition_observation']
    assert missing['table'] == 'feedback_a' and missing['state'] == 'encoding_unobserved'
    assert 'O5' not in missing['source_ids']


def test_filtered_guess_does_not_resolve_the_required_encoding(database):
    prepared = prepare(database, extra=("SELECT DISTINCT vrf FROM feedback_a WHERE vrf='Y';",))
    assert relation(prepared)['condition_observation']['state'] == 'encoding_unobserved'
    assert VERIFICATION in relation(prepared)['objective']


def test_both_unmatched_candidates_keep_pairing_discovery_before_flag_values(database):
    database.execute("UPDATE feedback_a SET ref_id='missing'")
    prepared = prepare(database)
    assert relation(prepared)['state'] == 'pairing_unresolved'
    assert 'condition_observation' not in relation(prepared)
    assert prepared['gap']['reason'] == 'relation_pairing_gap'
    assert VERIFICATION not in prepared['gap']['objective']


def test_declared_relation_also_requires_missing_flag_observation(database):
    database.execute('ALTER TABLE feedback_a RENAME TO old_reviews')
    database.executescript(
        'CREATE TABLE feedback_a(id INTEGER PRIMARY KEY,item_id TEXT,'
        'ref_id TEXT REFERENCES stock(ref_id),rtg REAL,ttl TEXT,body TEXT,vrf TEXT);'
        'INSERT INTO feedback_a SELECT id,item_id,ref_id,rtg,ttl,body,vrf FROM old_reviews;')
    prepared = prepare(database, comparison=False,
                       extra=('PRAGMA foreign_key_list(feedback_a);',))
    assert relation(prepared)['state'] == 'declared_relation_available'
    assert prepared['gap']['decision'] == 'verification_encoding'
    assert 'Use the actual observed declared foreign key first' in prepared['gap']['objective']
    assert VERIFICATION in prepared['gap']['objective']
    assert 'O4' in prepared['gap']['source_ids']


def test_text_label_request_does_not_substitute_observed_numeric_purchase_flag(database):
    task = TASK.replace('For verified electronics reviews',
                        'For electronics reviews with text verification labels')
    prepared = prepare(database, task=task,
                       extra=('SELECT DISTINCT purchase_flag FROM feedback_a;',))
    assert relation(prepared)['condition_observation']['column'] == 'vrf'
    assert relation(prepared)['condition_observation']['state'] == 'encoding_unobserved'


def test_after_verification_observe_actual_product_status_without_rechecking_links(database):
    task = TASK.replace('For verified electronics reviews',
                        'For verified electronics reviews of active products')
    prepared = prepare(database, task=task, extra=(VERIFICATION,))
    missing = relation(prepared)['condition_observation']
    assert missing['decision'] == prepared['gap']['decision'] == 'active_status_encoding'
    assert missing['table'] == 'stock' and missing['column'] == 'status'
    assert missing['observation_query'] == 'SELECT DISTINCT "status" FROM "stock";'
    assert database.execute(missing['observation_query']).fetchall() == [('live',), ('retired',)]
    complete = prepare(database, task=task, extra=(VERIFICATION, missing['observation_query']))
    assert 'condition_observation' not in relation(complete)
    assert complete['gap']['decision'] == 'product_review_relation'
    assert {'O5', 'O6'}.issubset(complete['gap']['source_ids'])


def test_status_on_unrelated_table_cannot_invent_product_active_column(database):
    database.execute('ALTER TABLE stock DROP COLUMN status')
    database.execute('ALTER TABLE unrelated ADD COLUMN status TEXT')
    prepared = prepare(database, extra=('PRAGMA table_info(unrelated);', VERIFICATION))
    assert not any(item['decision'] == 'active_status_encoding'
                   for item in prepared['property_decisions'])
    assert 'condition_observation' not in relation(prepared)


def test_consumed_profile_does_not_restart_consultation(database):
    assert prepare(database, extra=(VERIFICATION,), fresh=False)['gap'] is None
