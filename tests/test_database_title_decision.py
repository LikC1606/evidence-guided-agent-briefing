"""Title evidence and price/category coverage are different decisions."""

import sqlite3

import pytest

from egab import EGAB
from scripts.database_assistance import prepare_turn
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, reply
from tests.test_database_dataset_investigation import DESCRIPTION
from tests.test_database_query_focus import receipt


@pytest.mark.parametrize('filtered', [False, True])
def test_titles_do_not_require_all_category_and_price_projections(filtered):
    with sqlite3.connect(':memory:') as db:
        db.executescript('CREATE TABLE catalog_a(ttl TEXT, main_cat TEXT, prc REAL);'
                         "INSERT INTO catalog_a VALUES ('Pencil','All Electronics',2.5);")
        sample = 'SELECT ttl,prc FROM catalog_a' + (" WHERE ttl LIKE '%Pencil%'" if filtered else '') + ' LIMIT 5'
        prepared = prepare_turn('Find the median electronics price.' + DESCRIPTION, 'Help.',
            receipts=[receipt(db, 'PRAGMA table_info(catalog_a)'), receipt(db, sample)], sources={})
        dataset = next(item for item in prepared['property_decisions']
                       if item['decision'] == 'dataset_representation')
        assert dataset['state'] == ('encoding_unobserved' if filtered else 'observed_values_available')
        assert ('Representative product titles are already observed' in dataset['objective']) is not filtered


def test_successful_product_schema_followup_requires_the_first_title_sample():
    model = Model(reply('Suggested query: PRAGMA table_info(inventory);', ['O1']),
                  reply('Suggested query: SELECT prc FROM inventory LIMIT 5;', ['O2']),
                  reply('Suggested query: SELECT ttl, main_cat, prc FROM inventory LIMIT 5;', ['O2']))
    with sqlite3.connect(':memory:') as db:
        db.executescript('CREATE TABLE inventory(ttl TEXT, main_cat TEXT, prc REAL);'
                         "INSERT INTO inventory VALUES ('Pencil','Office',2.5);")
        with EGAB(model).start('Find the median electronics price.' + DESCRIPTION,
                               environment_id='clbench-database') as session:
            observe_sql(session, db, 'SELECT price FROM inventory')
            assert session.chat('Help inspect the missing price field.').status == 'ok'
            observe_sql(session, db, 'PRAGMA table_info(inventory)')
            result = session.brief()
            assert result.status == 'ok' and result.cost['model_calls'] == 2
            assert 'ttl, main_cat, prc' in result.message
            assert session.observation_count == 2
