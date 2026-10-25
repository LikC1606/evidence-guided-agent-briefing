"""A review-only task must connect observed products with the review rows."""

import sqlite3

import pytest

from scripts.database_assistance import prepare_turn
from tests.test_database_query_focus import historical_source, receipt


TASK = ('For verified electronics reviews, how much longer on average in characters are '
        '1-star review bodies than 5-star review bodies? Only count non-empty body text. '
        'Round to 1 decimal place.\n\nYou have access to a SQLite database that contains '
        'three separate product datasets. Each dataset has its own set of tables.')
PRODUCT = 'PRAGMA table_info(stock2);'
REVIEW = 'PRAGMA table_info(feedback7);'
TITLES = 'SELECT ttl,prc FROM stock2 LIMIT 5;'


@pytest.fixture
def database():
    with sqlite3.connect(':memory:') as db:
        db.executescript('CREATE TABLE stock2(ref_id TEXT PRIMARY KEY,ttl TEXT,prc REAL);'
            "INSERT INTO stock2 VALUES ('A','Camera',60),('B','Computer display',70);"
            'CREATE TABLE feedback7(id INTEGER PRIMARY KEY,item_id TEXT,ref_id TEXT,rtg REAL,body TEXT,vrf INTEGER);'
            "INSERT INTO feedback7 VALUES (1,'A','B',1,'Camera broken',1);")
        yield db


def test_product_titles_advance_review_dataset_to_actual_candidate_relation(database):
    prepared = prepare_turn(TASK, 'Help.', receipts=[receipt(database, sql)
        for sql in (PRODUCT, REVIEW, TITLES)], sources={}, automatic=True,
        new_receipt_ids={'O3'}, new_historical_ids=set())
    gap = prepared['gap']
    assert gap['decision'] == 'product_review_relation'
    assert 'requested dataset is ["electronics"]' in gap['objective']
    assert 'requires establishing applicability' in gap['objective']
    assert 'LEFT JOIN' in gap['objective']
    assert 'PRAGMA table_info("feedback7")' not in gap['objective']
    relation = next(item for item in prepared['property_decisions']
                    if item['decision'] == 'product_review_relation')
    assert relation['product_table'] == 'stock2' and relation['table'] == 'feedback7'
    assert relation['candidate_columns'] == ['item_id', 'ref_id']
    assert relation['state'] == 'relationship_unverified'
    assert not relation.get('semantically_verified')


def test_retrieved_review_schema_stays_visible_when_current_product_titles_arrive(database):
    prepared = prepare_turn(TASK, 'Help.', receipts=[receipt(database, PRODUCT), receipt(database, TITLES)],
        sources={'Q0:O1': historical_source(receipt(database, REVIEW))}, automatic=True,
        new_receipt_ids={'O2'}, new_historical_ids=set())
    assert prepared['gap']['decision'] == 'product_review_relation'
    assert 'Q0:O1' in prepared['historical_source_ids']
    assert 'Q0:O1' in prepared['gap']['source_ids']


def test_product_schema_without_titles_keeps_dataset_observation_first(database):
    prepared = prepare_turn(TASK, 'Help.', receipts=[receipt(database, PRODUCT), receipt(database, REVIEW)],
        sources={}, automatic=True, new_receipt_ids={'O2'}, new_historical_ids=set())
    assert prepared['gap']['decision'] == 'dataset_representation'
    assert prepared['gap']['dataset_observation']['table'] == 'stock2'
    assert all(item['decision'] != 'product_review_relation' for item in prepared['property_decisions'])


def test_plain_review_task_does_not_require_unrequested_product_group_relation(database):
    prepared = prepare_turn('Count verified reviews with non-empty body text.', 'Help.',
        receipts=[receipt(database, sql) for sql in (PRODUCT, REVIEW, TITLES)], sources={})
    assert all(item['decision'] != 'product_review_relation' for item in prepared['property_decisions'])
