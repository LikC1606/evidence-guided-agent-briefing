"""A separate category dataset is not a guessed literal category subset."""

import sqlite3

import pytest

from egab import EGAB
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, prompt_request, reply


DESCRIPTION = ('\n\nYou have access to a SQLite database that contains three separate product datasets '
               'covering different categories. Each dataset has its own set of tables.')


@pytest.mark.parametrize('statistic', ["COUNT(*)", "AVG(prc)"])
def test_a_zero_or_null_from_a_guessed_category_does_not_end_dataset_discovery(statistic):
    model = Model(reply('Suggested query: SELECT ttl, main_cat, prc FROM inventory LIMIT 3;', ['O1']),
                  reply('Suggested query: SELECT ttl, main_cat, prc FROM inventory LIMIT 3; '
                        'This subset does not establish the dataset population.', ['O1', 'O2']))
    with sqlite3.connect(':memory:') as db:
        db.executescript('CREATE TABLE inventory(ttl TEXT, main_cat TEXT, prc REAL);'
                         "INSERT INTO inventory VALUES ('Computer cable','Computers',12.0),"
                         "('Speaker','Home Audio',30.0);")
        with EGAB(model).start('What is the median price of electronics products?' + DESCRIPTION,
                               environment_id='clbench-database') as session:
            observe_sql(session, db, 'PRAGMA table_info(inventory)')
            first = session.brief()
            assert first.status == 'ok' and session.observation_count == 1
            assert 'dataset_representation' in prompt_request(model)
            observe_sql(session, db, f"SELECT {statistic} FROM inventory WHERE main_cat='electronics'")
            second = session.brief()
            assert second.status == 'ok'
            request = prompt_request(model, 1)
            assert 'A guessed category equality returning zero' in request
            assert ('whole-dataset task to one category label' if statistic == 'COUNT(*)'
                    else 'simple AVG computes a mean') in request
            assert session.observation_count == 2
            assert session.brief() is None
    assert len(model.requests) == 2


def test_the_public_tasks_explicit_subcategory_is_kept():
    model = Model(reply('Suggested query: SELECT ttl, main_cat, prc FROM inventory LIMIT 3; '
                        'The original category restriction still applies.', ['O1']),
                  reply('Suggested query: SELECT ttl, main_cat, prc FROM inventory LIMIT 3; '
                        'The attempted category predicate does not establish its actual representation.',
                        ['O1', 'O2']))
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE inventory(ttl TEXT, main_cat TEXT, prc REAL)')
        with EGAB(model).start("Among electronics products in the Computers category, what is the median price?"
                               + DESCRIPTION, environment_id='clbench-database') as session:
            observe_sql(session, db, 'PRAGMA table_info(inventory)')
            assert session.brief().status == 'ok'
            request = prompt_request(model)
            assert 'additional category restriction explicitly requested' in request
            assert 'Computers' in request
            observe_sql(session, db, "SELECT COUNT(*) FROM inventory WHERE main_cat='Computers'")
            result = session.brief()
            assert result is not None and result.status == 'ok'
            assert 'SELECT ttl, main_cat, prc' in result.message
            # Keep an explicit subset, while investigating an unobserved
            # membership representation after its guessed equality returns 0.
            recovery = prompt_request(model, 1)
            assert 'category_representation' in recovery
            assert 'A guessed category equality returning zero' in recovery
            assert 'whole-dataset task to one category label' not in recovery
            assert session.brief() is None
    assert len(model.requests) == 2


def test_generic_sqlite_tasks_do_not_assume_separate_category_datasets():
    model = Model()
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE inventory(ttl TEXT, main_cat TEXT)')
        with EGAB(model).start('Count electronics products.', environment_id='clbench-database') as session:
            observe_sql(session, db, 'PRAGMA table_info(inventory)')
            assert session.brief() is None
    assert not model.requests


@pytest.mark.parametrize('incomplete', [
    'Inspect the title and category fields without filtering.',
    "Suggested query: SELECT ttl, main_cat, prc FROM inventory WHERE main_cat='Electronics' LIMIT 5;",
    'Suggested query: SELECT ttl, main_cat, prc FROM inventory LIMIT 0;',
])
def test_dataset_discovery_repairs_advice_before_delivery_without_running_it(incomplete):
    sample = 'SELECT ttl, main_cat, prc FROM inventory LIMIT 5;'
    model = Model(reply(incomplete, ['O1']), reply('Suggested query: ' + sample, ['O1']))
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE inventory(ttl TEXT, main_cat TEXT, prc REAL)')
        with EGAB(model).start('Find the median electronics price.' + DESCRIPTION,
                               environment_id='clbench-database') as session:
            observe_sql(session, db, 'PRAGMA table_info(inventory)')
            result = session.brief()
            assert result.status == 'ok' and sample in result.message
            assert result.cost['model_calls'] == 2
            assert session.observation_count == 1


def test_exhausted_query_budget_allows_an_honest_unresolved_reply():
    model = Model(reply('Dataset identity remains unresolved; no query remains.', ['O1']))
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE inventory(ttl TEXT, main_cat TEXT, prc REAL)')
        with EGAB(model).start('Find the median electronics price.' + DESCRIPTION,
                               environment_id='clbench-database') as session:
            observe_sql(session, db, 'PRAGMA table_info(inventory)')
            result = session.chat('What remains unknown?', context={'queries_remaining': 0})
            assert result.status == 'ok' and result.cost['model_calls'] == 1
            assert session.observation_count == 1


def test_matching_category_advice_is_repaired_after_the_actual_sample():
    model = Model(reply('Suggested query: SELECT ttl, main_cat FROM inventory LIMIT 5;', ['O1']),
                  reply("Suggest the next step: SELECT ttl, main_cat FROM inventory WHERE main_cat='All Electronics' LIMIT 5;", ['O2']),
                  reply('Suggested query: SELECT name FROM sqlite_master WHERE type=\'table\';', ['O2']))
    with sqlite3.connect(':memory:') as db:
        db.executescript('CREATE TABLE inventory(ttl TEXT, main_cat TEXT);'
                         "INSERT INTO inventory VALUES ('Pencil','All Electronics'),('Stamp','Office');")
        with EGAB(model).start('Find the median electronics price.' + DESCRIPTION,
                               environment_id='clbench-database') as session:
            observe_sql(session, db, 'PRAGMA table_info(inventory)')
            assert session.brief().status == 'ok'
            observe_sql(session, db, 'SELECT ttl, main_cat FROM inventory LIMIT 5')
            result = session.brief()
            assert result.status == 'ok' and 'sqlite_master' in result.message
            assert result.cost['model_calls'] == 2 and session.observation_count == 2


def test_new_product_records_are_discussed_without_claiming_complete_schema():
    model = Model(reply('Suggested query: PRAGMA table_info(inventory);', ['O1']))
    with sqlite3.connect(':memory:') as db:
        db.executescript('CREATE TABLE inventory(ttl TEXT, main_cat TEXT, prc REAL, unseen TEXT);'
                         "INSERT INTO inventory VALUES ('Computer display','Computers',40.0,'hidden');")
        with EGAB(model).start('Find the median electronics price.' + DESCRIPTION,
                               environment_id='clbench-database') as session:
            observe_sql(session, db, 'SELECT ttl, main_cat, prc FROM inventory LIMIT 5')
            result = session.brief()
            assert result.status == 'ok' and result.cost['model_calls'] == 1
            request = prompt_request(model)
            assert 'dataset_representation' in request and 'observed_values_available' in request
            assert 'unseen' not in request
            assert session.observation_count == 1 and session.brief() is None


def test_partial_price_sample_requires_complete_structure_before_a_statistic():
    model = Model(reply('Suggested query: SELECT AVG(prc) FROM inventory;', ['O1']),
                  reply('Suggested query: PRAGMA table_info(inventory);', ['O1']),
                  reply('Suggested query: SELECT ttl, prc, prc_usd FROM inventory LIMIT 5;', ['O2']))
    with sqlite3.connect(':memory:') as db:
        db.executescript('CREATE TABLE inventory(ttl TEXT, prc INTEGER, prc_usd REAL);'
                         "INSERT INTO inventory VALUES ('Computer display',4999,49.99);")
        with EGAB(model).start('Find the median electronics price in dollars.' + DESCRIPTION,
                               environment_id='clbench-database') as session:
            observe_sql(session, db, 'SELECT ttl, prc FROM inventory LIMIT 5')
            result = session.brief()
            assert result.status == 'ok' and result.cost['model_calls'] == 2
            assert 'PRAGMA' in result.message
            observe_sql(session, db, 'PRAGMA table_info(inventory)')
            result = session.brief()
            assert result.status == 'ok' and result.cost['model_calls'] == 1
            request = prompt_request(model, 2)
            assert 'price_structure_unobserved' not in request
            assert 'prc_usd' in request
            assert 'ROW_NUMBER() OVER (ORDER BY value)' in request
            assert session.observation_count == 2


@pytest.mark.parametrize('sql', [
    "SELECT AVG(prc) FROM (SELECT prc FROM inventory WHERE main_cat IN ('All Electronics','Computers'))",
    "WITH prices AS (SELECT prc FROM inventory WHERE main_cat LIKE '%Electronics%') SELECT AVG(prc) FROM prices",
    "SELECT AVG(prc) FROM inventory WHERE (main_cat='All Electronics')",
])
def test_nested_category_subset_cannot_replace_a_separate_dataset(sql):
    from scripts.database_task_contract import assess_query, build_task_contract

    contract = build_task_contract('Find the median office products price for reviews in 2022.' + DESCRIPTION)
    issues = assess_query(contract, sql, [])['blocking_issues']
    assert [issue['code'] for issue in issues] == ['whole_dataset_category_filter']
    assert 'electronics dataset' not in issues[0]['message']
    assert 'every condition' in issues[0]['message']


def test_a_dollar_field_with_partial_coverage_cannot_skip_the_population_profile():
    profile = 'SELECT COUNT(*) AS total_rows, COUNT(prc) AS raw_n, COUNT(prc_usd) AS usd_n FROM inventory;'
    relationship = ('SELECT SUM(prc IS NOT NULL AND prc_usd IS NULL) AS raw_only, '
                    'SUM(prc_usd IS NOT NULL AND prc IS NULL) AS usd_only, '
                    'SUM(prc !=0 AND prc_usd IS NULL) AS raw_nonzero_only, '
                    'SUM(prc_usd !=0 AND prc IS NULL) AS usd_nonzero_only, '
                    'MIN(CAST(prc AS REAL)/NULLIF(prc_usd,0)) AS scale_min, '
                    'MAX(CAST(prc AS REAL)/NULLIF(prc_usd,0)) AS scale_max FROM inventory;')
    median = ('WITH ranked AS (SELECT prc/100.0 AS value, ROW_NUMBER() OVER (ORDER BY prc) AS rn, '
              'COUNT(*) OVER () AS n FROM inventory WHERE prc>0) '
              'SELECT AVG(value) FROM ranked WHERE rn IN ((n+1)/2,(n+2)/2);')
    model = Model(reply('Suggested query: SELECT AVG(prc_usd) FROM inventory;', ['O1','O2']),
                  reply('Suggested query: ' + profile, ['O1','O2']),
                  reply('Suggested query: SELECT AVG(prc_usd) FROM inventory;', ['O3']),
                  reply('Suggested query: ' + relationship, ['O1','O2','O3']),
                  reply('The dollar column has more prices. Suggested query: '
                        'WITH ranked AS (SELECT prc_usd AS value, ROW_NUMBER() OVER (ORDER BY prc_usd) AS rn, '
                        'COUNT(*) OVER () AS n FROM inventory WHERE prc_usd>0) '
                        'SELECT AVG(value) FROM ranked WHERE rn IN ((n+1)/2,(n+2)/2);', ['O3','O4']),
                  reply('The paired values show scale and O3 shows missing dollar values. '
                        'The full-table scale comparison supports the conversion. '
                        'Suggested query: ' + median, ['O1','O2','O3','O4']))
    with sqlite3.connect(':memory:') as db:
        db.executescript('CREATE TABLE inventory(ttl TEXT, prc INTEGER, prc_usd REAL);'
                         "INSERT INTO inventory VALUES ('Cable',1000,10),('Display',3000,NULL),"
                         "('Speaker',10000,100),('Adapter',NULL,NULL);")
        with EGAB(model).start('Find the median electronics price in dollars.' + DESCRIPTION,
                               environment_id='clbench-database') as session:
            observe_sql(session, db, 'PRAGMA table_info(inventory)')
            observe_sql(session, db, 'SELECT ttl,prc,prc_usd FROM inventory LIMIT 5')
            result = session.brief()
            assert result.status == 'ok' and result.cost['model_calls'] == 2
            assert profile in result.message
            assert session.observation_count == 2  # Advice cannot execute the profile.
            observe_sql(session, db, profile)
            result = session.brief()
            assert result.status == 'ok' and result.cost['model_calls'] == 2
            assert relationship in result.message
            assert 'relationship_unverified' in prompt_request(model, 2)
            assert '"prc": 3' in prompt_request(model, 2)
            assert session.observation_count == 3
            assert db.execute(relationship).fetchone() == (1, 0, 1, 0, 100.0, 100.0)
            observe_sql(session, db, relationship)
            result = session.brief()
            assert result.status == 'ok' and result.cost['model_calls'] == 2
            assert median in result.message
            assert 'prc has MORE prices' in str(model.requests[-1])
            assert db.execute(median).fetchone() == (30.0,)
            assert db.execute('SELECT AVG(prc_usd) FROM inventory').fetchone() == (55.0,)


@pytest.mark.parametrize('scale', [10, 1000])
def test_price_comparison_uses_observed_coverage_not_schema_order_or_a_fixed_scale(scale):
    from scripts.database_assistance import prepare_turn

    with sqlite3.connect(':memory:') as db:
        db.executescript('CREATE TABLE stock(price_usd REAL, price_source INTEGER);')
        db.executemany('INSERT INTO stock VALUES (?,?)', [(2, 2*scale), (None, 4*scale)])
        with EGAB(Model()).start('Find the median product price in dollars.',
                                 environment_id='clbench-database') as session:
            observe_sql(session, db, 'PRAGMA table_info(stock)')
            observe_sql(session, db, 'SELECT price_usd,price_source FROM stock LIMIT 2')
            observe_sql(session, db, 'SELECT COUNT(price_usd) AS x,COUNT(price_source) AS y FROM stock')
            prepared = prepare_turn(session.task, 'What observation is needed?',
                                    receipts=session.public_receipts, sources={})
            query = prepared['gap']['price_relationship_observation']['query']
            assert 'CAST("price_source" AS REAL)/NULLIF("price_usd",0)' in query
            assert db.execute(query).fetchone() == (1, 0, 1, 0, float(scale), float(scale))
            assert str(scale) not in query


def test_distinct_price_populations_are_not_declared_alternate_encodings_by_a_sample():
    from scripts.database_assistance import prepare_turn, price_population_problem

    with sqlite3.connect(':memory:') as db:
        db.executescript('CREATE TABLE stock(price_source REAL, price_usd REAL);'
                         'INSERT INTO stock VALUES (20,2),(60,3),(90,NULL);')
        with EGAB(Model()).start('Find the median product price in dollars.',
                                 environment_id='clbench-database') as session:
            for sql in ['PRAGMA table_info(stock)', 'SELECT price_source,price_usd FROM stock LIMIT 3',
                        'SELECT COUNT(price_source),COUNT(price_usd) FROM stock',
                        'SELECT MIN(CAST(price_source AS REAL)/NULLIF(price_usd,0)), '
                        'MAX(CAST(price_source AS REAL)/NULLIF(price_usd,0)) FROM stock']:
                observe_sql(session, db, sql)
            prepared = prepare_turn(session.task, 'What is supported?', receipts=session.public_receipts, sources={})
            price = next(item for item in prepared['property_decisions'] if item['decision'] == 'price_representation')
            assert price['scale_comparisons'] == []
            assert price_population_problem('SELECT AVG(price_usd) FROM stock', [price]) is None


def test_missing_only_zero_prices_does_not_reject_a_nonzero_price_aggregate():
    from scripts.database_assistance import prepare_turn, price_population_problem

    with sqlite3.connect(':memory:') as db:
        db.executescript('CREATE TABLE stock(price_source REAL, price_usd REAL);'
                         'INSERT INTO stock VALUES (200,2),(300,3),(0,NULL);')
        with EGAB(Model()).start('Find the median non-zero product price in dollars.',
                                 environment_id='clbench-database') as session:
            for sql in ['PRAGMA table_info(stock)', 'SELECT price_source,price_usd FROM stock LIMIT 3',
                        'SELECT COUNT(price_source),COUNT(price_usd) FROM stock']:
                observe_sql(session, db, sql)
            pending = prepare_turn(session.task, 'What remains?', receipts=session.public_receipts, sources={})
            observe_sql(session, db, pending['gap']['price_relationship_observation']['query'])
            prepared = prepare_turn(session.task, 'What is supported?', receipts=session.public_receipts, sources={})
            price = next(item for item in prepared['property_decisions'] if item['decision'] == 'price_representation')
            assert price['scale_comparisons'][0]['numerator_nonzero_only'] == 0
            assert price_population_problem('SELECT AVG(price_usd) FROM stock WHERE price_usd!=0', [price]) is None


def test_sqlite_float_roundoff_does_not_hide_a_missing_price_population():
    from scripts.database_assistance import prepare_turn, price_population_problem

    with sqlite3.connect(':memory:') as db:
        db.executescript('CREATE TABLE stock(price_source INTEGER, price_usd REAL);')
        db.executemany('INSERT INTO stock VALUES (?,?)',
                       [(value, value/100.0) for value in [7, 29, 56, 58, 1001, 1299]] + [(4000, None)])
        with EGAB(Model()).start('Find the median non-zero product price in dollars.',
                                 environment_id='clbench-database') as session:
            for sql in ['PRAGMA table_info(stock)', 'SELECT price_source,price_usd FROM stock LIMIT 10',
                        'SELECT COUNT(price_source),COUNT(price_usd) FROM stock']:
                observe_sql(session, db, sql)
            pending = prepare_turn(session.task, 'What remains?', receipts=session.public_receipts, sources={})
            query = pending['gap']['price_relationship_observation']['query']
            row = db.execute(query).fetchone()
            assert row[-2] != row[-1]  # SQLite REAL introduces representational roundoff.
            observe_sql(session, db, query)
            prepared = prepare_turn(session.task, 'What is supported?', receipts=session.public_receipts, sources={})
            price = next(item for item in prepared['property_decisions'] if item['decision'] == 'price_representation')
            comparison = price['scale_comparisons'][0]
            assert comparison['numerator_nonzero_only'] == 1
            problem = price_population_problem('SELECT AVG(price_usd) FROM stock WHERE price_usd!=0', [price])
            assert problem and 'price_source has MORE prices' in problem
            assert 'observed range' in problem


@pytest.mark.parametrize('expression, rejected', [
    ('prc/100', True), ('prc/100.0', False), ('CAST(prc AS REAL)/100', False),
])
def test_integer_price_conversion_preserves_fractional_values(expression, rejected):
    from scripts.database_assistance import prepare_turn, price_population_problem

    with sqlite3.connect(':memory:') as db:
        db.executescript('CREATE TABLE stock(prc INTEGER, price_usd REAL);'
                         'INSERT INTO stock VALUES (1299,12.99),(1899,18.99),(2399,NULL);')
        with EGAB(Model()).start('Find the median non-zero product price in dollars.',
                                 environment_id='clbench-database') as session:
            for sql in ['PRAGMA table_info(stock)', 'SELECT prc,price_usd FROM stock LIMIT 3']:
                observe_sql(session, db, sql)
            prepared = prepare_turn(session.task, 'Review conversion.', receipts=session.public_receipts, sources={})
            sql = f'SELECT AVG({expression}) FROM stock WHERE prc>0'
            problem = price_population_problem(sql, prepared['property_decisions'])
            assert bool(problem) is rejected
            assert db.execute(sql).fetchone()[0] == pytest.approx((12+18+23)/3 if rejected
                                                               else (12.99+18.99+23.99)/3)
