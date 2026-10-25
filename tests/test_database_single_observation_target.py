"""A consultation must not demand mutually exclusive prerequisite queries."""

import sqlite3

import pytest

from egab import EGAB
from scripts.database_assistance import prepare_turn
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, reply
from tests.test_database_query_focus import historical_source, receipt


TASK = ('How many electronics products priced above $50 have at least 5 reviews '
        'and an average review rating below 3.0?')
ENVIRONMENT = ('\n\nYou have access to a SQLite database with three separate product datasets. '
               'Each dataset has its own set of tables.')
SCHEMA = 'PRAGMA table_info(catalog_entries);'
COVERAGE = ('SELECT COUNT(*) AS total_rows,COUNT(price) AS price_nonnull,'
            'COUNT(price_usd) AS price_usd_nonnull FROM catalog_entries;')
SAMPLE = 'SELECT title,price,price_usd FROM catalog_entries LIMIT 5;'
TARGET_KEYS = {'dataset_observation', 'price_structure_observation',
               'price_coverage_observation', 'price_relationship_observation'}


@pytest.fixture
def database():
    with sqlite3.connect(':memory:') as db:
        db.executescript(
            'CREATE TABLE catalog_entries(ref_id TEXT PRIMARY KEY,title TEXT,price INTEGER,price_usd REAL);'
            "INSERT INTO catalog_entries VALUES ('A','USB cable',10000,100),"
            "('B','Camera',5000,NULL);"
        )
        yield db


def test_dataset_value_observation_is_one_target_despite_a_pending_price_relationship(database):
    prepared = prepare_turn(TASK + ENVIRONMENT, 'Help.',
        receipts=[receipt(database, SCHEMA)],
        sources={'Q0:O2': historical_source(receipt(database, COVERAGE))},
        automatic=True, new_receipt_ids={'O1'}, new_historical_ids=set())
    gap = prepared['gap']
    assert gap['decision'] == 'dataset_representation'
    assert TARGET_KEYS.intersection(gap) == {'dataset_observation'}
    assert 'Suggested query: SELECT SUM(' not in gap['objective']
    assert any(item['decision'] == 'price_representation'
               and item['state'] == 'relationship_unverified' for item in prepared['property_decisions'])


def test_selected_title_sample_passes_reply_validation_in_one_call(database):
    model = Model(reply('Suggested query: ' + SAMPLE, ['O1']))
    with EGAB(model).start(TASK + ENVIRONMENT, environment_id='clbench-database',
                           historical_evidence={'Q0:O2': historical_source(receipt(database, COVERAGE))}) as session:
        observe_sql(session, database, SCHEMA)
        result = session.brief()
        assert result.status == 'ok' and SAMPLE in result.message
        assert result.cost['model_calls'] == len(model.requests) == 1
        assert session.observation_count == 1


def test_price_only_objective_keeps_its_required_relationship_observation(database):
    prepared = prepare_turn(TASK, 'Help.', receipts=[receipt(database, SCHEMA)],
        sources={'Q0:O2': historical_source(receipt(database, COVERAGE))},
        automatic=True, new_receipt_ids={'O1'}, new_historical_ids=set())
    assert prepared['gap']['decision'] == 'price_representation'
    assert TARGET_KEYS.intersection(prepared['gap']) == {'price_relationship_observation'}
