"""Explicit category membership must remain an original-task investigation.

These tests cross prepare_turn with receipts from disposable synthetic SQLite.
They neither connect to the benchmark database nor call a model.  In particular,
the independently named taxonomy is only a catalog candidate until its actual
structure and values have been observed.
"""

import json
import re
import sqlite3

import pytest

from egab import EGAB
from scripts.database_assistance import prepare_turn
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, reply
from tests.test_database_query_focus import historical_source, receipt


TASK = (
    "Among electronics products in the 'Computers & Accessories' top-level category, "
    'what percentage are priced above the category-wide average? '
    'Round to 2 decimal places. Only consider non-zero-price products.\n\n'
    'You have access to a SQLite database with three separate product datasets. '
    'Each dataset has its own set of tables.'
)
CATALOG = "SELECT name FROM sqlite_master WHERE type='table';"
PRODUCT_SCHEMA = 'PRAGMA table_info(stock7);'
PRODUCT_SAMPLE = 'SELECT ttl,prc,main_cat FROM stock7 LIMIT 5;'
CATEGORY_SCHEMA = 'PRAGMA table_info("category_index42");'
CATEGORY_SAMPLE = (
    'SELECT "ref_id", "category_path", "depth" '
    'FROM "category_index42" LIMIT 5;'
)
CATEGORY_RELATIONSHIP = (
    'SELECT c."ref_id" AS category_key, c."category_path" AS category_value_1, '
    'c."depth" AS category_value_2, p."ref_id" AS product_key, p."ttl" AS product_title '
    'FROM "category_index42" c LEFT JOIN "stock7" p ON c."ref_id"=p."ref_id" LIMIT 5;'
)
COVERAGE = 'SELECT COUNT(*) AS n,COUNT(prc) AS raw_n,COUNT(prc_usd) AS display_n FROM stock7;'
PRICE_RELATIONSHIP = (
    'SELECT SUM(prc!=0 AND prc_usd IS NULL) AS raw_only,'
    'SUM(prc_usd!=0 AND prc IS NULL) AS display_only,'
    'MIN(CAST(prc AS REAL)/NULLIF(prc_usd,0)) AS ratio_min,'
    'MAX(CAST(prc AS REAL)/NULLIF(prc_usd,0)) AS ratio_max FROM stock7;'
)


@pytest.fixture
def database():
    with sqlite3.connect(':memory:') as db:
        db.executescript(
            'CREATE TABLE stock7(ref_id TEXT PRIMARY KEY,ttl TEXT,prc INTEGER,main_cat TEXT);'
            "INSERT INTO stock7 VALUES ('A','Laptop',10000,'All Electronics'),"
            "('B','Laptop bag',2000,'All Electronics'),"
            "('C','Camera',3000,'All Electronics');"
            'CREATE TABLE category_index42(ref_id TEXT,category_path TEXT,depth INTEGER);'
            "INSERT INTO category_index42 VALUES "
            "('A','[\"Computers & Accessories\",\"Laptops\"]',2),"
            "('B','[\"Computers & Accessories\",\"Bags\"]',2),"
            "('C','[\"Camera & Photo\",\"Cameras\"]',2);"
        )
        yield db


def prepare(db, *, extra=(), fresh=None, catalog=True, task=TASK, product_sample=PRODUCT_SAMPLE):
    queries = (PRODUCT_SCHEMA, product_sample, *extra)
    return prepare_turn(
        task, 'Help advance the original task.',
        receipts=[receipt(db, sql) for sql in queries],
        sources={'Q0:O1': historical_source(receipt(db, CATALOG))} if catalog else {},
        automatic=True, new_receipt_ids={fresh or f'O{len(queries)}'},
        new_historical_ids=set(),
    )


def category_decision(prepared):
    return next(item for item in prepared['property_decisions']
                if item['decision'] == 'category_representation' and item['table'] == 'stock7')


def test_main_cat_values_do_not_establish_the_requested_taxonomy_level(database):
    prepared = prepare(database)
    category = category_decision(prepared)
    assert category['state'] == 'structure_unobserved'
    assert category['representation_table'] == 'category_index42'
    assert not category.get('semantically_verified')
    assert not category['value_source_ids']
    assert prepared['gap']['decision'] == 'category_representation'
    assert 'TOP LEVEL' in prepared['gap']['objective']
    assert 'Computers & Accessories' in prepared['gap']['objective']
    assert 'main_cat' in prepared['gap']['objective']
    assert 'does not establish' in prepared['gap']['objective']


def test_unknown_catalog_candidate_advances_one_actual_structure_observation(database):
    prepared = prepare(database)
    gap = prepared['gap']
    assert gap['category_structure_observation'] == 'category_index42'
    assert re.findall(r'PRAGMA table_info\([^;]+;', gap['objective']) == [CATEGORY_SCHEMA]
    assert not gap.get('category_values_observation')
    assert 'category_path' not in prepared['request']
    assert prepared['historical_source_ids'] == ['Q0:O1']
    assert {'stock7', 'category_index42'}.issubset(prepared['brief_support']['target_tables'])
    assert 'Q0:O1' in gap['source_ids']


def test_observed_category_schema_advances_a_bounded_unfiltered_value_sample(database):
    prepared = prepare(database, extra=(CATEGORY_SCHEMA,))
    gap = prepared['gap']
    category = category_decision(prepared)
    assert category['state'] == 'encoding_unobserved'
    assert gap['decision'] == 'category_representation'
    assert gap['category_values_observation'] == {
        'table': 'category_index42', 'columns': ['ref_id', 'category_path', 'depth'],
    }
    assert CATEGORY_SAMPLE in gap['objective']
    assert CATEGORY_SCHEMA not in gap['objective']
    assert not gap.get('category_structure_observation')
    assert 'WHERE' not in CATEGORY_SAMPLE and "='Computers & Accessories'" not in gap['objective']
    assert 'O3' in gap['source_ids']
    assert len(database.execute(CATEGORY_SAMPLE).fetchall()) == 3


def test_new_whole_table_price_scale_retains_the_unresolved_category_gap(database):
    database.execute('ALTER TABLE stock7 ADD COLUMN prc_usd REAL')
    database.execute("UPDATE stock7 SET prc_usd=prc/100.0 WHERE ref_id!='C'")
    product_sample = 'SELECT ttl,prc,prc_usd,main_cat FROM stock7 LIMIT 5;'
    before = prepare(database, extra=(COVERAGE,), product_sample=product_sample)
    assert before['gap']['decision'] == 'price_representation'
    assert before['gap'].get('price_relationship_observation')

    prepared = prepare(database, extra=(COVERAGE, PRICE_RELATIONSHIP), product_sample=product_sample)
    gap = prepared['gap']
    category = category_decision(prepared)
    assert category['state'] == 'structure_unobserved'
    assert gap['decision'] == 'category_representation'
    assert gap['category_structure_observation'] == 'category_index42'
    assert CATEGORY_SCHEMA in gap['objective']
    assert {'Q0:O1', 'O1', 'O2', 'O3', 'O4'}.issubset(gap['source_ids'])
    assert PRICE_RELATIONSHIP not in gap['objective']
    assert prepared['historical_source_ids'] == ['Q0:O1']
    assert 'Q0:O1' in prepared['brief_support']['source_ids']
    price = next(item for item in prepared['property_decisions']
                 if item['decision'] == 'price_representation' and item['table'] == 'stock7')
    assert price['state'] == 'observed_values_available'
    assert price['coverage_counts'] == {'prc': 3, 'prc_usd': 2}
    assert any(float(item['ratio']) == pytest.approx(100)
               for item in price['scale_comparisons'])
    assert {'O3', 'O4'}.issubset(price['source_ids'])


def test_category_values_advance_original_cohort_statistic_without_repeating_schema(database):
    prepared = prepare(database, extra=(CATEGORY_SCHEMA, CATEGORY_SAMPLE, CATEGORY_RELATIONSHIP))
    category = category_decision(prepared)
    gap = prepared['gap']
    assert category['state'] == 'observed_values_available'
    assert category['value_source_ids'] == ['O4', 'O5']
    assert category['relationship_source_ids'] == ['O5']
    assert not category.get('semantically_verified')
    assert gap['decision'] == 'category_representation'
    assert not gap.get('category_structure_observation')
    assert not gap.get('category_values_observation')
    assert not gap.get('category_relationship_observation')
    assert CATEGORY_SCHEMA not in gap['objective'] and CATEGORY_SAMPLE not in gap['objective']
    assert {'Q0:O1', 'O1', 'O2', 'O3', 'O4', 'O5'}.issubset(gap['source_ids'])
    assert 'actual relationship observation' in gap['objective']
    assert 'one eligible-products CTE' in gap['objective']
    assert 'SAME non-zero-price category population' in gap['objective']
    assert all(term in gap['objective'] for term in ('AVG', 'denominator', 'numerator', 'REAL', 'round'))
    assert 'zero denominator is undefined' in gap['objective']


def test_category_values_require_an_actual_pairing_to_the_current_products(database):
    prepared = prepare(database, extra=(CATEGORY_SCHEMA, CATEGORY_SAMPLE))
    category = category_decision(prepared)
    assert category['state'] == 'relationship_unverified'
    assert category['value_source_ids'] == ['O4']
    assert not category.get('relationship_source_ids')
    target = prepared['gap']['category_relationship_observation']
    assert target['query'] == CATEGORY_RELATIONSHIP
    rows = database.execute(target['query']).fetchall()
    assert [(row[0], row[-2], row[-1]) for row in rows] == [
        ('A', 'A', 'Laptop'), ('B', 'B', 'Laptop bag'), ('C', 'C', 'Camera')]
    assert not category.get('semantically_verified')


@pytest.mark.parametrize('automatic', [False, True])
def test_repeated_category_count_restores_the_unfinished_pairing_target(database, automatic):
    count = "SELECT COUNT(*) FROM stock7 WHERE main_cat='Computers & Accessories' AND prc!=0;"
    queries = (PRODUCT_SCHEMA, PRODUCT_SAMPLE, CATEGORY_SCHEMA, CATEGORY_SAMPLE, count, count)
    prepared = prepare_turn(
        TASK, 'Check the proposed result against the original category task.',
        receipts=[receipt(database, sql) for sql in queries],
        sources={'Q0:O1': historical_source(receipt(database, CATALOG))},
        automatic=automatic, new_receipt_ids={'O6'}, new_historical_ids=set(),
        context={'trigger': 'answer_check'},
    )
    assert prepared['progress_index']['repeated_queries']
    assert prepared['gap']['decision'] == 'category_representation'
    assert prepared['gap']['category_relationship_observation']['query'] == CATEGORY_RELATIONSHIP
    assert {'O3', 'O4', 'O5', 'O6'}.issubset(prepared['gap']['source_ids'])
    displayed = json.JSONDecoder().raw_decode(
        prepared['request'].split('PROPERTY DECISIONS ', 1)[1].split('\n', 1)[1])[0]
    assert displayed[0]['decision'] == 'category_representation'
    assert CATEGORY_RELATIONSHIP in displayed[0]['objective']


def test_unmatched_category_sample_advances_an_unknown_catalog_structure(database):
    database.execute("UPDATE category_index42 SET ref_id='orphan-'||ref_id")
    database.execute('CREATE TABLE category_index73(ref_id TEXT,cat_lvl INTEGER,cat_nm TEXT)')
    prepared = prepare(database, extra=(CATEGORY_SCHEMA, CATEGORY_SAMPLE, CATEGORY_RELATIONSHIP))
    category = category_decision(prepared)
    assert category['state'] == 'pairing_unresolved'
    assert category['relationship_source_ids'] == ['O5']
    assert prepared['gap']['decision'] == 'category_representation'
    assert prepared['gap']['category_structure_observation'] == 'category_index73'
    assert 'PRAGMA table_info("category_index73");' in prepared['gap']['objective']
    assert CATEGORY_RELATIONSHIP not in prepared['gap']['objective']
    assert 'proves neither whole-table zero coverage' in prepared['gap']['objective']
    assert not category.get('semantically_verified')

    count = "SELECT COUNT(*) FROM stock7 WHERE main_cat='Computers & Accessories';"
    advanced = prepare(database, extra=(CATEGORY_SCHEMA, CATEGORY_SAMPLE, CATEGORY_RELATIONSHIP,
                                       'PRAGMA table_info("category_index73");', count))
    assert category_decision(advanced)['representation_table'] == 'category_index73'
    assert advanced['gap']['category_values_observation']['table'] == 'category_index73'


@pytest.mark.parametrize('key_case', ['different_name', 'missing_primary_key', 'composite_primary_key'])
def test_missing_or_ambiguous_keys_remain_unresolved_instead_of_inventing_a_link(database, key_case):
    sample = CATEGORY_SAMPLE
    if key_case == 'different_name':
        database.execute('ALTER TABLE category_index42 RENAME COLUMN ref_id TO product_ref')
        sample = 'SELECT product_ref,category_path,depth FROM category_index42 LIMIT 5;'
    else:
        key = ',PRIMARY KEY(ref_id,store_id)' if key_case == 'composite_primary_key' else ''
        database.executescript(
            'ALTER TABLE stock7 RENAME TO original_stock;'
            'CREATE TABLE stock7(ref_id TEXT,store_id TEXT,ttl TEXT,prc INTEGER,main_cat TEXT' + key + ');'
            "INSERT INTO stock7 SELECT ref_id,'store',ttl,prc,main_cat FROM original_stock;"
            'DROP TABLE original_stock;'
        )
    prepared = prepare(database, extra=(CATEGORY_SCHEMA, sample))
    category = category_decision(prepared)
    assert category['state'] == 'relationship_unverified'
    assert not prepared['gap'].get('category_relationship_observation')
    assert 'missing or ambiguous' in prepared['gap']['objective']


@pytest.mark.parametrize('suffix', ["WHERE c.ref_id='A' LIMIT 5;", 'LIMIT 10;'])
def test_another_command_with_matching_output_aliases_does_not_certify_the_pairing(database, suffix):
    different_measurement = CATEGORY_RELATIONSHIP.replace('LIMIT 5;', suffix)
    prepared = prepare(database, extra=(CATEGORY_SCHEMA, CATEGORY_SAMPLE, different_measurement))
    category = category_decision(prepared)
    assert category['state'] == 'relationship_unverified'
    assert not category.get('relationship_source_ids')
    assert prepared['gap']['category_relationship_observation']['query'] == CATEGORY_RELATIONSHIP


def test_category_values_on_the_product_records_do_not_require_a_cross_table_pairing(database):
    prepared = prepare(database, task=TASK.replace('top-level category', 'category'))
    category = category_decision(prepared)
    assert category['representation_table'] == 'stock7'
    assert category['state'] == 'observed_values_available'
    assert not prepared['gap'].get('category_relationship_observation')
    assert 'cross-table relationship observation is unnecessary' in prepared['gap']['objective']


def test_observed_category_target_survives_other_product_decisions(database):
    database.execute('ALTER TABLE stock7 ADD COLUMN prc_usd REAL')
    database.execute('UPDATE stock7 SET prc_usd=prc/100.0')
    database.executescript(
        'CREATE TABLE other_stock(ref_id TEXT PRIMARY KEY,ttl TEXT,prc REAL,main_cat TEXT);'
        "INSERT INTO other_stock VALUES ('X','Pencil',2,'Office Products');"
    )
    queries = ('PRAGMA table_info(other_stock);', PRODUCT_SCHEMA,
               'SELECT ttl,prc,prc_usd,main_cat FROM stock7 LIMIT 5;',
               COVERAGE, PRICE_RELATIONSHIP, CATEGORY_SCHEMA, CATEGORY_SAMPLE)
    prepared = prepare_turn(
        TASK, 'Advance the original category condition.',
        receipts=[receipt(database, sql) for sql in queries],
        sources={'Q0:O1': historical_source(receipt(database, CATALOG))},
        automatic=True, new_receipt_ids={'O7'}, new_historical_ids=set(),
    )
    assert len(prepared['property_decisions']) > 3
    category = category_decision(prepared)
    assert category['value_source_ids'] == ['O7']
    assert prepared['gap']['decision'] == 'category_representation'
    assert 'actual relationship observation' in prepared['gap']['objective']
    displayed = json.JSONDecoder().raw_decode(
        prepared['request'].split('PROPERTY DECISIONS ', 1)[1].split('\n', 1)[1])[0]
    assert len(displayed) == 3
    assert displayed[0]['decision'] == 'category_representation'
    assert displayed[0]['value_source_ids'] == ['O7']


def test_zero_under_an_unobserved_main_cat_equality_does_not_close_category_discovery(database):
    attempted = (
        "SELECT COUNT(*) AS n FROM stock7 WHERE main_cat='Computers & Accessories' AND prc!=0;"
    )
    assert database.execute(attempted).fetchone() == (0,)
    prepared = prepare(database, extra=(attempted,))
    category = category_decision(prepared)
    assert category['state'] == 'structure_unobserved'
    assert prepared['gap']['decision'] == 'category_representation'
    assert CATEGORY_SCHEMA in prepared['gap']['objective']
    assert 'does not prove the requested category is absent' in prepared['gap']['objective']
    assert 'O3' in prepared['gap']['source_ids']


def test_task_without_a_category_subset_does_not_create_this_investigation(database):
    prepared = prepare(database, task='What is the mean non-zero product price?')
    assert not any(item['decision'] == 'category_representation'
                   for item in prepared['property_decisions'])
    assert not prepared['gap'] or not any(prepared['gap'].get(key) for key in (
        'category_structure_observation', 'category_values_observation',
    ))


@pytest.mark.parametrize('schema_observed', [False, True])
def test_actual_brief_repairs_a_final_statistic_to_the_missing_category_observation(database, schema_observed):
    # The helper is scripted; this exercises delivery and protocol repair, not
    # real-model accuracy. Its advice never executes against even this fixture.
    final = (
        'SELECT ROUND(100.0*COUNT(*) FILTER (WHERE prc>('
        "SELECT AVG(prc) FROM stock7 WHERE main_cat='Computers & Accessories' AND prc!=0))"
        '/NULLIF(COUNT(*),0),2) AS pct FROM stock7 '
        "WHERE main_cat='Computers & Accessories' AND prc!=0;"
    )
    expected = CATEGORY_SAMPLE if schema_observed else CATEGORY_SCHEMA
    cited = ['Q0:O1', 'O1', 'O2', *(['O3'] if schema_observed else [])]
    model = Model(reply('Suggested query: ' + final, cited),
                  reply('Suggested query: ' + expected, cited))
    with EGAB(model).start(
        TASK, environment_id='clbench-database',
        historical_evidence={'Q0:O1': historical_source(receipt(database, CATALOG))},
    ) as session:
        observe_sql(session, database, PRODUCT_SCHEMA)
        observe_sql(session, database, PRODUCT_SAMPLE)
        if schema_observed:
            observe_sql(session, database, CATEGORY_SCHEMA)
        before = list(session.public_receipts)
        executed = []
        database.set_trace_callback(executed.append)
        result = session.brief()
        assert result.status == 'ok' and expected in result.message
        assert result.cost['model_calls'] == len(model.requests) == 2
        repair = json.dumps(model.requests[1])
        assert ('actual values and link keys' if schema_observed
                else 'category representation has not been observed') in repair
        assert session.domain.proposed_observation(result.message)['content'] == expected
        assert executed == [] and session.public_receipts == before
        assert session.observation_count == len(before)
        assert session.brief() is None and len(model.requests) == 2


@pytest.mark.parametrize('schema_observed', [False, True])
def test_actual_brief_can_discover_another_product_group_before_category_membership(database, schema_observed):
    database.executescript(
        "UPDATE stock7 SET ttl=CASE ref_id WHEN 'A' THEN 'Pencil' "
        "WHEN 'B' THEN 'Stapler' ELSE 'Binder' END;"
        'CREATE TABLE stock91(ref_id TEXT PRIMARY KEY,ttl TEXT,prc REAL);'
        "INSERT INTO stock91 VALUES ('D','USB cable',10),('E','Camera',20);"
    )
    discovery = 'PRAGMA table_info("stock91");'
    model = Model(reply(
        'Suggested query: ' + discovery
        + ' Pencil and stapler titles support office products; inspect another catalog '
          'candidate for the requested electronics dataset.', ['Q0:O1', 'O1', 'O2']))
    with EGAB(model).start(
        TASK, environment_id='clbench-database',
        historical_evidence={'Q0:O1': historical_source(receipt(database, CATALOG))},
    ) as session:
        observe_sql(session, database, PRODUCT_SCHEMA)
        observe_sql(session, database, PRODUCT_SAMPLE)
        if schema_observed:
            observe_sql(session, database, CATEGORY_SCHEMA)
        before = list(session.public_receipts)
        executed = []
        database.set_trace_callback(executed.append)
        result = session.brief()
        assert result.status == 'ok' and discovery in result.message
        assert result.cost['model_calls'] == len(model.requests) == 1
        assert session.domain.proposed_observation(result.message)['content'] == discovery
        assert executed == [] and session.public_receipts == before
        assert session.observation_count == len(before)
        assert session.brief() is None and len(model.requests) == 1


@pytest.mark.parametrize('schema_observed', [False, True])
def test_catalog_backed_alternative_category_structure_is_a_valid_discovery(database, schema_observed):
    database.execute('CREATE TABLE category_index73(item TEXT, label TEXT)')
    discovery = 'PRAGMA table_info("category_index73");'
    model = Model(reply('Suggested query: ' + discovery, ['Q0:O1']))
    with EGAB(model).start(
        TASK, environment_id='clbench-database',
        historical_evidence={'Q0:O1': historical_source(receipt(database, CATALOG))},
    ) as session:
        observe_sql(session, database, PRODUCT_SCHEMA)
        observe_sql(session, database, PRODUCT_SAMPLE)
        if schema_observed:
            observe_sql(session, database, CATEGORY_SCHEMA)
        before = list(session.public_receipts)
        result = session.brief()
        assert result.status == 'ok' and discovery in result.message
        assert result.cost['model_calls'] == len(model.requests) == 1
        assert session.public_receipts == before
        assert session.brief() is None and len(model.requests) == 1
