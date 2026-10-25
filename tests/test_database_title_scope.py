"""Moving to another relation must not erase an observed product sample."""

import json
import sqlite3

import pytest

from scripts.database_assistance import prepare_turn
from tests.test_database_dataset_investigation import DESCRIPTION
from tests.test_database_query_focus import historical_source, receipt


@pytest.mark.parametrize('fresh', [False, True])
def test_title_retention_does_not_reopen_all_table_history_or_trigger_help(fresh):
    with sqlite3.connect(':memory:') as db:
        db.executescript(
            'CREATE TABLE catalog_a(ttl TEXT, main_cat TEXT, prc REAL);'
            "INSERT INTO catalog_a VALUES ('Pencil','All Electronics',2.5);"
            'CREATE TABLE catalog_b(ttl TEXT, main_cat TEXT, prc REAL);'
            "INSERT INTO catalog_b VALUES ('USB cable','Computers',10);"
        )
        sources = {
            'Q0:O1': historical_source(receipt(db, 'SELECT ttl, main_cat, prc FROM catalog_a LIMIT 5')),
            'Q0:O2': historical_source(receipt(db, 'SELECT COUNT(*), COUNT(prc) FROM catalog_a')),
            'Q0:O3': {**historical_source(receipt(db, 'SELECT ttl, main_cat, prc FROM catalog_b LIMIT 5')), 'status': 'stale'},
        }
        prepared = prepare_turn(
            'How many office product reviews were posted in 2022?' + DESCRIPTION, 'Help.',
            receipts=[receipt(db, 'PRAGMA table_info(catalog_a)'),
                      receipt(db, 'PRAGMA table_info(catalog_b)')],
            sources=sources, automatic=True, new_historical_ids=set(sources),
            new_receipt_ids={'O2'} if fresh else set(),
        )
        assert prepared['historical_source_ids'] == ['Q0:O1']
        assert 'Q0:O1' not in prepared['brief_support']['new_source_ids']
        assert 'catalog_a' not in prepared['brief_support']['target_tables']
        dataset = next(item for item in prepared['property_decisions'] if item.get('table') == 'catalog_a')
        assert dataset['state'] == 'observed_values_available'
        if not fresh:
            assert prepared['gap'] is None


def test_only_the_selected_objective_instructs_the_helper():
    with sqlite3.connect(':memory:') as db:
        db.executescript(
            'CREATE TABLE catalog_a(ttl TEXT, main_cat TEXT, prc REAL);'
            "INSERT INTO catalog_a VALUES ('Pencil','All Electronics',2.5);"
            'CREATE TABLE catalog_b(ttl TEXT, main_cat TEXT, prc INTEGER, prc_usd REAL);'
        )
        prepared = prepare_turn(
            'How many office product reviews were posted in 2022?' + DESCRIPTION, 'Help.',
            receipts=[receipt(db, 'PRAGMA table_info(catalog_a)')],
            sources={
                'Q0:O1': historical_source(receipt(db, 'SELECT ttl, main_cat, prc FROM catalog_a LIMIT 5')),
                'Q0:O2': historical_source(receipt(db, 'PRAGMA table_info(catalog_b)')),
            },
        )
        encoded = prepared['request'].split(
            'PROPERTY DECISIONS (derived locators; inspect their public sources before using them):\n', 1)[1]
        index = json.JSONDecoder().raw_decode(encoded)[0]
        chosen = next(item for item in index if item.get('table') == 'catalog_a')
        other = [item for item in index if item.get('table') == 'catalog_b']
        assert chosen['objective'] in prepared['gap']['objective']
        assert other and all('objective' not in item for item in other)
        assert 'two concrete product types' in prepared['gap']['objective']
        assert 'review relation' in prepared['gap']['objective']
