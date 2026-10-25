"""A completed prerequisite must not compete with the next observation."""

from scripts.database_investigation import observation_commands
from tests.test_database_category_progress import (
    CATEGORY_SCHEMA, COVERAGE, PRICE_RELATIONSHIP, database, prepare,
)


def test_category_target_does_not_reopen_completed_dataset_and_price_investigations(database):
    database.execute('ALTER TABLE stock7 ADD COLUMN prc_usd REAL')
    database.execute('UPDATE stock7 SET prc_usd=prc/100.0')
    prepared = prepare(database, extra=(COVERAGE, PRICE_RELATIONSHIP),
                       product_sample='SELECT ttl,prc,prc_usd,main_cat FROM stock7 LIMIT 5;')
    gap = prepared['gap']
    assert gap['decision'] == 'category_representation'
    assert observation_commands(gap['objective']) == [CATEGORY_SCHEMA]
    assert gap['objective'].index(CATEGORY_SCHEMA) < gap['objective'].index('Product-dataset prerequisite:')
    assert 'First name two concrete product types' not in gap['objective']
    assert 'Exact discovery options' not in gap['objective']
    # Whole-table price facts remain available without another price command.
    price = next(item for item in prepared['property_decisions']
                 if item['decision'] == 'price_representation')
    assert price['state'] == 'observed_values_available'
    assert price['coverage_counts'] == {'prc': 3, 'prc_usd': 3}

