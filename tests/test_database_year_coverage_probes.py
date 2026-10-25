"""Year-coverage probes and their scope through the collaboration Interface.

Scripted replies and disposable SQLite data exercise delivery and public
evidence handling; no benchmark database or inference model is used.
"""

import json
import sqlite3

import pytest

from egab import EGAB
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, prompt_request, prompt_target, reply


TASK = ('How many brands have at least one customer review in each of the '
        'calendar years 2019, 2020, and 2021? Infer the review year from the '
        'fields that are actually populated on each review.')
SAMPLE = 'SELECT product_id, review_year, posted_at FROM reviews LIMIT 5'
PRIMARY_YEAR_COVERAGE = (
    'SELECT COUNT(*) FROM (SELECT b.brand FROM brands b JOIN reviews r '
    'ON b.product_id=r.product_id WHERE r.review_year IN (2019,2020,2021) '
    'GROUP BY b.brand HAVING COUNT(DISTINCT r.review_year)=3)'
)
FALLBACK_COVERAGE = (
    'WITH dated AS (SELECT product_id, COALESCE(review_year, '
    "CAST(strftime('%Y',posted_at) AS INTEGER)) AS derived_year FROM reviews) "
    'SELECT COUNT(*) FROM (SELECT b.brand FROM brands b JOIN dated d '
    'ON b.product_id=d.product_id WHERE d.derived_year IN (2019,2020,2021) '
    'GROUP BY b.brand HAVING COUNT(DISTINCT d.derived_year)=3)'
)


@pytest.fixture
def database():
    with sqlite3.connect(':memory:') as connection:
        connection.executescript(
            'CREATE TABLE brands(product_id TEXT PRIMARY KEY, brand TEXT);'
            'CREATE TABLE reviews(product_id TEXT REFERENCES brands(product_id), '
            'review_year INTEGER, posted_at TEXT);'
            "INSERT INTO brands VALUES ('a','Shared'),('b','Shared'),('c','Incomplete');"
            "INSERT INTO reviews VALUES ('a',2019,NULL),('b',2020,NULL),"
            "('b',NULL,'2021-01-02'),('c',2019,NULL),('c',2020,NULL);"
        )
        yield connection


def establish_sources(session, connection, *, sample=True):
    observe_sql(session, connection, 'PRAGMA table_info(reviews)')
    observe_sql(session, connection, 'SELECT product_id, brand FROM brands')
    if sample:
        observe_sql(session, connection, SAMPLE)


def coverage_decision(model):
    request = prompt_request(model)
    encoded = request.split('PROPERTY DECISIONS ', 1)[1].split('\n', 1)[1]
    decisions, _ = json.JSONDecoder().raw_decode(encoded)
    return next(item for item in decisions if item['decision'] == 'entity_year_coverage')


@pytest.mark.parametrize('sample', [False, True])
@pytest.mark.parametrize('sql', [
    'SELECT COUNT(*) FROM reviews WHERE review_year IS NULL',
    'PRAGMA foreign_key_list(reviews)',
])
def test_null_coverage_and_foreign_key_probes_are_delivered(database, sample, sql):
    model = Model(reply('Suggested query: ' + sql + ';', ['O1']))
    with EGAB(model).start(TASK, environment_id='clbench-database') as session:
        establish_sources(session, database, sample=sample)
        count = session.observation_count
        result = session.chat('Which exact public probe resolves the remaining premise?')
        assert result.status == 'ok' and sql in result.message
        assert result.cost['model_calls'] == 1 and session.report()['requests'] == 1
        assert session.observation_count == count
        # Delivery grants no helper-side environment execution. The main agent
        # can choose to execute the advice after it receives the reply.
        observe_sql(session, database, sql)
        assert session.observation_count == count + 1
        assert len(model.requests) == 1


def test_exact_whole_table_zero_null_count_allows_single_year_measurement(database):
    database.execute('UPDATE reviews SET review_year=2021 WHERE review_year IS NULL')
    model = Model(reply('Suggested query: ' + PRIMARY_YEAR_COVERAGE + ';', ['O1', 'O3', 'O4']))
    with EGAB(model).start(TASK, environment_id='clbench-database') as session:
        establish_sources(session, database)
        observe_sql(session, database, 'SELECT COUNT(*) FROM reviews WHERE review_year IS NULL')
        result = session.chat('Use the observed year coverage to suggest the brand count.')
        assert result.status == 'ok' and PRIMARY_YEAR_COVERAGE in result.message
        assert result.cost['model_calls'] == 1
        assert session.observation_count == 4
        # Shared qualifies through two different products; Incomplete does not.
        assert database.execute(PRIMARY_YEAR_COVERAGE).fetchone() == (1,)
        observe_sql(session, database, PRIMARY_YEAR_COVERAGE)


def test_filtered_zero_null_count_does_not_justify_single_year_measurement(database):
    model = Model(
        reply('Suggested query: ' + PRIMARY_YEAR_COVERAGE + ';', ['O1', 'O3', 'O4']),
        reply('Suggested query: ' + FALLBACK_COVERAGE + ';', ['O1', 'O3', 'O4']),
    )
    with EGAB(model).start(TASK, environment_id='clbench-database') as session:
        establish_sources(session, database)
        filtered = "SELECT COUNT(*) FROM reviews WHERE review_year IS NULL AND product_id='c'"
        assert database.execute(filtered).fetchone() == (0,)
        observe_sql(session, database, filtered)
        result = session.chat('Preserve every review when suggesting the brand count.')
        assert result.status == 'ok' and FALLBACK_COVERAGE in result.message
        assert result.cost['model_calls'] == 2 and session.report()['requests'] == 1
        assert session.observation_count == 4
        assert database.execute(PRIMARY_YEAR_COVERAGE).fetchone() == (0,)
        assert database.execute(FALLBACK_COVERAGE).fetchone() == (1,)


def test_same_named_time_sample_from_another_table_does_not_establish_review_values(database):
    database.executescript(
        'CREATE TABLE archive(product_id TEXT, review_year INTEGER, posted_at TEXT);'
        "INSERT INTO archive VALUES ('old',2020,'2020-01-02');"
    )
    model = Model(reply('Suggested query: ' + SAMPLE + ';', ['O1', 'O2']))
    with EGAB(model).start(TASK, environment_id='clbench-database') as session:
        establish_sources(session, database, sample=False)
        observe_sql(session, database,
                    'SELECT product_id, review_year, posted_at FROM archive LIMIT 5')
        result = session.chat('What remains unobserved for the reviews table?')
        assert result.status == 'ok' and SAMPLE in result.message
        target = coverage_decision(model)
        assert target['review_time_observations'] == []
        assert 'next missing observation is actual time values' in target['objective']
        assert session.observation_count == 3 and result.cost['model_calls'] == 1


def test_zero_null_proof_on_another_table_does_not_cover_same_named_review_year(database):
    database.executescript(
        'CREATE TABLE archive(product_id TEXT, review_year INTEGER, posted_at TEXT);'
        "INSERT INTO archive VALUES ('old',2020,'2020-01-02');"
    )
    model = Model(
        reply('Suggested query: ' + PRIMARY_YEAR_COVERAGE + ';', ['O1', 'O3', 'O5']),
        reply('Suggested query: ' + FALLBACK_COVERAGE + ';', ['O1', 'O3']),
    )
    with EGAB(model).start(TASK, environment_id='clbench-database') as session:
        establish_sources(session, database)
        observe_sql(session, database, 'PRAGMA table_info(archive)')
        observe_sql(session, database, 'SELECT COUNT(*) FROM archive WHERE review_year IS NULL')
        result = session.chat('Does the review population support a single-year-field count?')
        assert result.status == 'ok' and FALLBACK_COVERAGE in result.message
        assert result.cost['model_calls'] == 2 and session.report()['requests'] == 1
        assert session.observation_count == 5
        assert database.execute(PRIMARY_YEAR_COVERAGE).fetchone() == (0,)
        assert database.execute(FALLBACK_COVERAGE).fetchone() == (1,)


def test_historical_integer_schema_corrects_mixed_coalesce_year_types(database):
    mixed = FALLBACK_COVERAGE.replace("CAST(strftime('%Y',posted_at) AS INTEGER)",
                                     "strftime('%Y',posted_at)")
    model = Model(reply('Suggested query: ' + mixed + ';', ['O1', 'O2']),
                  reply('Suggested query: ' + FALLBACK_COVERAGE + ';', ['O1', 'O2']))
    egab = EGAB(model, experience=True)
    with egab.start('Inspect review structure.', environment_id='clbench-database') as earlier:
        observe_sql(earlier, database, 'PRAGMA table_info(reviews)')
    with egab.start(TASK, environment_id='clbench-database') as session:
        observe_sql(session, database, 'SELECT product_id, brand FROM brands')
        observe_sql(session, database, SAMPLE)
        result = session.chat('Preserve each populated review year in the measurement.')
        assert result.status == 'ok' and FALLBACK_COVERAGE in result.message
        assert result.cost['model_calls'] == 2 and session.report()['requests'] == 1
        assert session.observation_count == 2
        assert database.execute(mixed).fetchone() == (0,)
        assert database.execute(FALLBACK_COVERAGE).fetchone() == (1,)


def test_corrected_query_label_still_checks_scalar_brand_measurement(database):
    grouped = FALLBACK_COVERAGE.replace('SELECT COUNT(*) FROM (', '', 1)[:-1]
    model = Model(reply('Here is the corrected query:\n' + grouped + ';', ['O1', 'O3']),
                  reply('Suggested query: ' + FALLBACK_COVERAGE + ';', ['O1', 'O3']))
    with EGAB(model).start(TASK, environment_id='clbench-database') as session:
        establish_sources(session, database)
        result = session.chat('Correct the brand/year measurement.')
        assert result.status == 'ok' and FALLBACK_COVERAGE in result.message
        assert result.cost['model_calls'] == 2
        assert session.observation_count == 3


def test_coverage_catalog_alone_keeps_helper_budget_for_executed_measurements(database):
    model = Model()
    with EGAB(model).start(TASK, environment_id='clbench-database') as session:
        observe_sql(session, database, "SELECT name FROM sqlite_master WHERE type='table'")
        observe_sql(session, database, 'PRAGMA table_info(reviews)')
        assert session.brief() is None
    assert model.requests == []


def test_known_brand_keys_and_fresh_time_structure_offer_help_before_wrong_product_count(database):
    sample = ('SELECT b.product_id, b.attr_key, b.attr_val, r.review_year, r.posted_at '
              'FROM attributes b JOIN reviews r ON b.product_id=r.product_id '
              "WHERE b.attr_key='Brand' LIMIT 5")
    model = Model(reply('Suggested query: ' + sample + ';', ['Q0:O1', 'Q0:O2', 'O1']))
    egab = EGAB(model, experience=True)
    database.executescript('CREATE TABLE attributes(product_id TEXT, attr_key TEXT, attr_val TEXT);'
                           "INSERT INTO attributes VALUES ('a','Brand','Shared'),('b','Brand Name','Shared');")
    with egab.start('Inspect the attribute keys.', environment_id='clbench-database') as earlier:
        observe_sql(earlier, database, 'PRAGMA table_info(attributes)')
        observe_sql(earlier, database,
                    "SELECT DISTINCT attr_key FROM attributes WHERE attr_key LIKE '%brand%' LIMIT 10")
    with egab.start(TASK, environment_id='clbench-database') as session:
        observe_sql(session, database, 'PRAGMA table_info(reviews)')
        result = session.brief()
        assert result.status == 'ok' and sample in result.message
        target = coverage_decision(model)
        assert target['entity_observations'] == []
        assert target['entity_key_candidates'][0]['values'] == ['Brand', 'Brand Name']
        assert prompt_target(model)['gap']['reason'] == 'property_investigation'
        assert session.observation_count == 1 and result.cost['model_calls'] == 1
        assert session.brief() is None


def test_executed_per_brand_ones_are_not_a_scalar_total(database):
    grouped = FALLBACK_COVERAGE.replace('SELECT COUNT(*) FROM (', '', 1)[:-1]
    grouped = grouped.replace('SELECT b.brand FROM', 'SELECT COUNT(DISTINCT b.brand) FROM')
    model = Model(reply('Suggested query: ' + FALLBACK_COVERAGE + ';', ['O1', 'O2', 'O3']))
    with EGAB(model).start(TASK, environment_id='clbench-database') as session:
        establish_sources(session, database)
        observe_sql(session, database, grouped)
        result = session.brief()
        assert result.status == 'ok'
        assert 'per-brand list' in prompt_request(model)
        assert result.cost['model_calls'] == 1


def test_product_year_coverage_requires_a_brand_representation_before_measurement(database):
    model = Model(reply('Suggested query: SELECT product_id, brand FROM brands;', ['O1', 'O2']))
    with EGAB(model).start(TASK, environment_id='clbench-database') as session:
        observe_sql(session, database, 'PRAGMA table_info(reviews)')
        observe_sql(session, database, 'SELECT COUNT(DISTINCT product_id) FROM reviews '
                    'WHERE review_year IN (2019,2020,2021) GROUP BY product_id '
                    'HAVING COUNT(DISTINCT review_year)=3')
        result = session.brief()
        assert result.status == 'ok'
        assert 'No actual brand-to-product representation' in prompt_request(model)
        assert 'Start your message with the concrete correction to the latest executed result' in prompt_request(model)
        assert 'Counting product IDs is a different measurement' in prompt_request(model)
        assert session.observation_count == 2


def test_linked_brand_time_sample_advances_both_information_needs(database):
    model = Model(reply('Suggested query: ' + FALLBACK_COVERAGE + ';', ['O1', 'O2']))
    with EGAB(model).start(TASK, environment_id='clbench-database') as session:
        observe_sql(session, database, 'PRAGMA table_info(reviews)')
        observe_sql(session, database, 'SELECT b.product_id, b.brand, r.review_year, r.posted_at '
                    'FROM brands b JOIN reviews r ON b.product_id=r.product_id LIMIT 5')
        result = session.brief()
        assert result.status == 'ok' and result.cost['model_calls'] == 1
        target = coverage_decision(model)
        assert target['entity_observations'] == ['O2']
        assert target['review_time_observations'] == ['O2']
        assert database.execute(FALLBACK_COVERAGE).fetchone() == (1,)


def test_separate_annual_counts_are_not_a_joint_brand_count(database):
    sql = ('SELECT COUNT(DISTINCT CASE WHEN review_year=2019 THEN product_id END), '
           'COUNT(DISTINCT CASE WHEN review_year=2020 THEN product_id END), '
           'COUNT(DISTINCT CASE WHEN review_year=2021 THEN product_id END) FROM reviews')
    model = Model(reply('These are separate annual product counts, not qualifying brands. '
                        'Suggested query: PRAGMA table_info(brands);', ['O1']))
    with EGAB(model).start(TASK, environment_id='clbench-database') as session:
        observe_sql(session, database, sql)
        result = session.brief()
        assert result.status == 'ok' and result.cost['model_calls'] == 1
        request = prompt_request(model)
        assert 'marginal totals' in request and 'first value' in request
        assert prompt_target(model)['gap']['reason'] == 'task_statistic_gap'
        assert session.observation_count == 1
