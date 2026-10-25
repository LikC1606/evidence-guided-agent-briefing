"""Qualified missing columns across direct table aliases, without executing advice."""

from copy import deepcopy
import json
import os
from pathlib import Path
import sqlite3

import pytest

from scripts import benchmark_database as database
from scripts.database_assistance import advice_problem, schema_problem
from scripts.database_evidence import annotate_receipt
from tests.test_database_brief_v11 import LedgerModel
from tests.test_database_entry_control_v10 import observe
from tests.test_database_query_focus import receipt
from tests.test_database_semantic_v11 import plan, public_question


@pytest.fixture
def public_database():
    with sqlite3.connect(':memory:') as db:
        db.executescript(
            'CREATE TABLE products(id TEXT PRIMARY KEY, title TEXT, mean_rating REAL, price REAL);'
            'CREATE TABLE reviews(id INTEGER PRIMARY KEY, product_key TEXT, alt_key TEXT, rating INTEGER, body TEXT);'
            "INSERT INTO products VALUES ('P1','A product',4.5,20);"
            "INSERT INTO reviews VALUES (1,'P1','other',1,'A public review');")
        evidence = []
        for table in ('products', 'reviews'):
            value = receipt(db, f'PRAGMA table_info({table});')
            evidence.append({**value, **annotate_receipt(value['action'], value['observation'])})
        yield db, evidence


@pytest.mark.parametrize('sql,reference,table', [
    ('SELECT p.rating AS product_rating FROM products p;', 'p.rating', 'products'),
    ('SELECT p.rating product_rating FROM products AS p;', 'p.rating', 'products'),
    ('SELECT p."rating" AS product_rating FROM "products" p;', 'p.rating', 'products'),
    ('SELECT p."rating.value" AS product_rating FROM products p;', 'p.rating.value', 'products'),
    ('SELECT p.RATING AS product_rating FROM PRODUCTS P;', 'p.rating', 'products'),
    ('SELECT products.rating FROM products JOIN reviews r ON r.product_key=products.id;',
     'products.rating', 'products'),
    ('SELECT r.rating, p1.rating AS bad, p2.price AS price FROM reviews r '
     'LEFT JOIN products p1 ON r.product_key=p1.id LEFT JOIN products p2 ON r.alt_key=p2.id;',
     'p1.rating', 'products'),
    ('SELECT p.title FROM reviews r JOIN products p ON r.product_key=p.absent;', 'p.absent', 'products'),
    ('SELECT p.title FROM reviews r JOIN products p ON r.product_key=p.id WHERE p.absent=1;',
     'p.absent', 'products'),
    ('SELECT p.title FROM reviews r JOIN products p ON r.product_key=p.id ORDER BY p.absent;',
     'p.absent', 'products'),
    ('SELECT p1.id FROM products p1 JOIN products p2 ON p1.id=p2.absent;', 'p2.absent', 'products'),
    ('SELECT products.mean_rating FROM reviews products JOIN products p ON products.product_key=p.id;',
     'products.mean_rating', 'reviews'),
])
def test_missing_qualified_column_is_rejected_using_its_actual_base_schema(public_database, sql, reference, table):
    db, evidence = public_database
    reason = schema_problem(sql, evidence, include_columns=True)
    assert reason and 'schema for ' + table in reason and reference in reason
    assert 'observed columns are' in reason and advice_problem(sql, evidence)
    with pytest.raises(sqlite3.OperationalError, match='no such column'):
        db.execute(sql)


@pytest.mark.parametrize('sql', [
    'SELECT r.rating, p.mean_rating AS product_rating FROM reviews r LEFT JOIN products p ON r.product_key=p.id;',
    'SELECT r.rating, p.price FROM reviews AS r JOIN products AS p ON r.product_key=p.id LIMIT 17 OFFSET 0;',
    'SELECT r.rating, p1.price, p2.price FROM reviews r LEFT JOIN products p1 ON r.product_key=p1.id '
    'LEFT JOIN products p2 ON r.alt_key=p2.id;',
    'SELECT rating FROM reviews r JOIN products p ON r.product_key=p.id;',
    'SELECT "missing" AS result FROM products p;',
    'SELECT "p.rating" AS result FROM products p;',
    'SELECT products.rating, p.mean_rating FROM reviews products JOIN products p ON products.product_key=p.id;',
    'SELECT r.rating, p.price FROM reviews r, products p WHERE r.product_key=p.id;',
    'SELECT p.* FROM products p JOIN reviews r ON r.product_key=p.id;',
])
def test_valid_aliases_unqualified_resolution_and_dqs_literals_remain_allowed(public_database, sql):
    db, evidence = public_database
    assert schema_problem(sql, evidence) is None
    db.execute(sql)


@pytest.mark.parametrize('sql', [
    'WITH p AS (SELECT price AS rating FROM products) SELECT p.rating FROM p;',
    'SELECT p.rating FROM (SELECT price AS rating FROM products) p;',
    'SELECT r.rating FROM reviews r JOIN (SELECT price AS rating FROM products) p ON r.rating=p.rating;',
    'SELECT p.rating FROM products p UNION SELECT r.rating FROM reviews r;',
    'SELECT p.rating FROM products p EXCEPT SELECT r.rating FROM reviews r;',
    'SELECT p.rating FROM products p INTERSECT SELECT r.rating FROM reviews r;',
    "SELECT p.rating FROM products p JOIN json_each('[1]') j;",
    'SELECT p.rating FROM reviews p JOIN products p ON p.id=p.id;',
    'SELECT unknown_alias.rating FROM reviews r JOIN products p ON r.product_key=p.id;',
    'SELECT p.rating FROM main.products p JOIN reviews r ON r.product_key=p.id;',
    'SELECT absent FROM reviews r JOIN products p ON r.product_key=p.id;',
])
def test_complex_or_unresolved_scopes_are_left_to_sqlite(public_database, sql):
    _, evidence = public_database
    assert schema_problem(sql, evidence) is None


@pytest.mark.parametrize('change', ['unknown', 'incomplete'])
def test_unknown_or_incomplete_target_schema_cannot_establish_a_missing_column(public_database, change):
    _, evidence = public_database
    evidence = deepcopy(evidence)
    if change == 'unknown':
        evidence = evidence[1:]
    else:
        evidence[0]['schema']['complete'] = False
        evidence[0]['knowledge'][0]['complete'] = False
    assert schema_problem('SELECT p.rating AS product_rating FROM products p JOIN reviews r ON r.product_key=p.id;',
                          evidence) is None


def test_newly_observed_complete_schema_can_discharge_the_missing_column(public_database):
    db, evidence = public_database
    sql = 'SELECT p.rating AS product_rating FROM products p;'
    assert schema_problem(sql, evidence)
    db.execute('ALTER TABLE products ADD COLUMN rating INTEGER')
    latest = receipt(db, 'PRAGMA table_info(products);')
    evidence.append({**latest, **annotate_receipt(latest['action'], latest['observation'])})
    assert schema_problem(sql, evidence) is None
    db.execute(sql)


def test_host_rejects_the_unexecuted_column_error_but_accepts_an_actor_chosen_repair(tmp_path, public_database):
    db, evidence = public_database
    first = evidence[0]['action']
    bad = {'action': 'QUERY', 'content':
           'SELECT p.rating AS product_rating FROM reviews r LEFT JOIN products p ON r.product_key=p.id;'}
    repair = {'action': 'QUERY', 'content':
              'SELECT r.rating, p.title FROM reviews r LEFT JOIN products p ON r.product_key=p.id LIMIT 17;'}
    model = LedgerModel([first, bad, repair])
    session = database.DatabaseSession(model, plan(query_guard_arms=['egab_experience'],
        helper_requests_per_question=1, helper_calls_per_question=2), 'egab_experience', 0, tmp_path)
    question = public_question()
    assert session.respond(question) == (first, {})
    observe(session, first, evidence[0]['observation'])
    executed = []
    db.set_trace_callback(executed.append)

    assert session.respond(question) == (repair, {})

    rejected, = session.current['proposal_rejections']
    assert rejected['action'] == bad and 'p.rating' in rejected['reason']
    assert 'observed columns are' in rejected['reason']
    assert session.current['actions'] == [first, repair] and len(session.receipts) == 1
    assert [call['role'] for call in model.calls] == ['actor', 'actor', 'actor']
    assert executed == []


@pytest.fixture
def generation_database():
    """One table family per dataset generation, with a shared review schema."""
    with sqlite3.connect(':memory:') as db:
        db.executescript(
            'CREATE TABLE items_g1(id TEXT PRIMARY KEY, ref_id TEXT, prc REAL);'
            'CREATE TABLE items_g3(id TEXT PRIMARY KEY, ref_id TEXT, prc REAL);'
            'CREATE TABLE fdbk_g1(id INTEGER PRIMARY KEY, ref_id TEXT, rating INTEGER);'
            'CREATE TABLE fdbk_g3(id INTEGER PRIMARY KEY, ref_id TEXT, rating INTEGER);'
            "INSERT INTO items_g1 VALUES ('P1','P1',20);"
            "INSERT INTO items_g3 VALUES ('P3','P3',30);"
            'INSERT INTO fdbk_g1 VALUES (1,1,2);'
            'INSERT INTO fdbk_g3 VALUES (3,3,2);')
        evidence = []
        for table in ('fdbk_g1', 'items_g3'):
            value = receipt(db, f'PRAGMA table_info({table});')
            evidence.append({**value, **annotate_receipt(value['action'], value['observation'])})
        yield db, evidence


@pytest.mark.parametrize('sql', [
    'SELECT COUNT(*) AS total FROM products WHERE absent > 1;',
    'SELECT COUNT(*) AS total, MAX(price) AS top FROM products WHERE absent > 1;',
    'SELECT DISTINCT price AS shown FROM products WHERE absent > 1;',
    'SELECT COUNT(*) AS total FROM products WHERE absent > 1 ORDER BY total;',
])
def test_explicit_output_alias_does_not_hide_a_bare_missing_column(public_database, sql):
    db, evidence = public_database
    reason = schema_problem(sql, evidence, include_columns=True)
    assert reason and 'schema for products' in reason and 'absent' in reason
    assert 'observed columns are' in reason
    with pytest.raises(sqlite3.OperationalError):
        db.execute(sql)


@pytest.mark.parametrize('sql', [
    # An implicit alias can shadow a bare name in ORDER BY or HAVING.
    'SELECT COUNT(*) total FROM products WHERE absent > 1;',
    # SQLite may read an unresolved double-quoted identifier as a string.
    'SELECT COUNT(*) AS total FROM products WHERE "absent" > 1;',
    'SELECT COUNT(*) AS total FROM "products" WHERE absent > 1;',
    # A bound parameter, a derived table and a table-valued function each have
    # their own scope rules.
    'SELECT ? AS total FROM products WHERE absent > 1;',
    'SELECT rating AS shown FROM (SELECT price AS rating FROM products);',
    "SELECT rating AS shown FROM products p JOIN json_each('[1]') j;",
    # A table alias needs its own binding analysis.
    'SELECT rating AS shown FROM products p WHERE absent > 1;',
    # Joined and derived scopes stay out of the bare-column rule.
    'SELECT COUNT(*) AS total FROM products p JOIN reviews r ON r.product_key=p.id WHERE absent > 1;',
    'WITH c AS (SELECT price AS absent FROM products) SELECT COUNT(*) AS total FROM products WHERE absent > 1;',
    # An output alias may legitimately repeat a projected expression.
    'SELECT price AS shown FROM products WHERE price > 1 ORDER BY shown;',
])
def test_alias_tolerant_bare_scope_stays_conservative(public_database, sql):
    _, evidence = public_database
    assert schema_problem(sql, evidence, include_columns=True) is None


def test_bare_missing_column_without_alias_is_still_rejected(public_database):
    _, evidence = public_database
    sql = 'SELECT COUNT(*) FROM products WHERE absent > 1;'
    reason = schema_problem(sql, evidence, include_columns=True)
    assert reason and 'schema for products' in reason and 'absent' in reason


@pytest.mark.parametrize('sql', [
    'SELECT COUNT(*) FROM items_g3 AS t1 JOIN fdbk_g3 AS t2 ON t1.ref_id = t2.ref_id WHERE t2.rtg_ct >= 5;',
    'SELECT COUNT(*) FROM items_g3 AS t1 JOIN fdbk_g3 AS t2 ON t1.ref_id = t2.ref_id '
    'WHERE t2.rating >= 2 AND t2.rtg_ct >= 5;',
])
def test_column_ruled_out_for_the_same_generation_is_rejected(generation_database, sql):
    db, evidence = generation_database
    rejection = {'reason': 'The complete public schema for fdbk_g1 lacks rtg_ct '
                           '(referenced as t2.rtg_ct); observed columns are '
                           '`id`, `ref_id`, `rating`. Use an observed column or inspect how '
                           'it encodes the requested condition.'}
    reason = schema_problem(sql, evidence, include_columns=True, rejections=[rejection])
    assert reason and 'rules out rtg_ct on fdbk_g3' in reason and 't2.rtg_ct' in reason
    assert 'schema for fdbk_g1 lacks rtg_ct' in reason
    with pytest.raises(sqlite3.OperationalError, match='no such column'):
        db.execute(sql)


def test_an_executed_missing_column_receipt_is_enough_without_a_host_rejection(generation_database):
    db, evidence = generation_database
    failed = {'action': {'action': 'QUERY', 'content': 'SELECT t.rtg_ct FROM fdbk_g1 t LIMIT 1;'},
              'observation': 'Query result (1/15 queries used, 14 remaining): ERROR: no such column: t.rtg_ct'}
    with pytest.raises(sqlite3.OperationalError):
        db.execute(failed['action']['content'])
    evidence = [*evidence, {**failed, **annotate_receipt(failed['action'], failed['observation'])}]
    sql = 'SELECT COUNT(*) FROM items_g3 AS t1 JOIN fdbk_g3 AS t2 ON t1.ref_id = t2.ref_id WHERE t2.rtg_ct >= 5;'
    assert schema_problem(sql, evidence, include_columns=True)


def test_a_ruling_never_leaks_to_another_generation_family(generation_database):
    db, evidence = generation_database
    # items_g3 genuinely has no `rating`, and the same column name is valid on
    # the review tables. A global column match would block a query that works.
    rejection = {'reason': 'The complete public schema for items_g3 lacks rating '
                           '(referenced as t1.rating).'}
    sql = 'SELECT COUNT(*) FROM items_g3 AS t1 JOIN fdbk_g3 AS t2 ON t1.ref_id = t2.ref_id WHERE t2.rating >= 2;'
    assert schema_problem(sql, evidence, include_columns=True, rejections=[rejection]) is None
    db.execute(sql)


def test_observed_schema_settles_the_column_instead_of_a_family_ruling(generation_database):
    db, evidence = generation_database
    rejection = {'reason': 'The complete public schema for items_g3 lacks ratings.'}
    sql = 'SELECT COUNT(*) FROM items_g3 AS t1 JOIN fdbk_g1 AS t2 ON t1.ref_id = t2.ref_id WHERE t2.ratings >= 5;'
    reason = schema_problem(sql, evidence, include_columns=True, rejections=[rejection])
    assert reason and 'schema for fdbk_g1 lacks ratings' in reason
    with pytest.raises(sqlite3.OperationalError):
        db.execute(sql)


def test_inspecting_the_proposed_table_discharges_the_family_ruling(generation_database):
    db, evidence = generation_database
    db.execute('ALTER TABLE fdbk_g3 ADD COLUMN rtg_ct INTEGER')
    latest = receipt(db, 'PRAGMA table_info(fdbk_g3);')
    evidence = [*evidence, {**latest, **annotate_receipt(latest['action'], latest['observation'])}]
    rejection = {'reason': 'The complete public schema for fdbk_g1 lacks rtg_ct.'}
    sql = 'SELECT COUNT(*) FROM items_g3 AS t1 JOIN fdbk_g3 AS t2 ON t1.ref_id = t2.ref_id WHERE t2.rtg_ct >= 5;'
    assert schema_problem(sql, evidence, include_columns=True, rejections=[rejection]) is None
    db.execute(sql)


def test_host_applies_the_family_ruling_after_a_rejection_on_the_observed_generation(tmp_path, generation_database):
    db, evidence = generation_database
    first = evidence[0]['action']
    bad = {'action': 'QUERY', 'content':
           'SELECT COUNT(*) FROM items_g3 AS t1 JOIN fdbk_g1 AS t2 ON t1.ref_id = t2.ref_id '
           'WHERE t2.rtg_ct >= 5;'}
    reuse = {'action': 'QUERY', 'content':
             'SELECT COUNT(*) FROM items_g3 AS t1 JOIN fdbk_g3 AS t2 ON t1.ref_id = t2.ref_id '
             'WHERE t2.rtg_ct >= 5;'}
    repair = {'action': 'QUERY', 'content':
              'SELECT COUNT(*) FROM items_g3 AS t1 JOIN fdbk_g3 AS t2 ON t1.ref_id = t2.ref_id '
              'WHERE t2.rating >= 2 LIMIT 17;'}
    model = LedgerModel([first, bad, reuse, repair])
    session = database.DatabaseSession(model, plan(query_guard_arms=['egab_experience'],
        helper_requests_per_question=1, helper_calls_per_question=2), 'egab_experience', 0, tmp_path)
    question = public_question()
    assert session.respond(question) == (first, {})
    observe(session, first, evidence[0]['observation'])

    assert session.respond(question) == (repair, {})

    first_rejection, second_rejection = session.current['proposal_rejections']
    assert first_rejection['action'] == bad and 'schema for fdbk_g1 lacks rtg_ct' in first_rejection['reason']
    assert second_rejection['action'] == reuse
    assert 'rules out rtg_ct on fdbk_g3' in second_rejection['reason']
    assert 'schema for fdbk_g1 lacks rtg_ct' in second_rejection['reason']
    assert session.current['actions'] == [first, repair] and len(session.receipts) == 1
    db.execute(repair['content'])


@pytest.mark.skipif(not os.environ.get('EGAB_PUBLIC_SCHEMA_REPLAY'),
                    reason='Set EGAB_PUBLIC_SCHEMA_REPLAY to a sanitized public episode for local replay.')
def test_safe_q06_o3_is_rejected_without_forcing_the_helpers_sql():
    path = Path(os.environ['EGAB_PUBLIC_SCHEMA_REPLAY'])
    episode = json.loads(path.read_text())
    view = next(item for item in json.loads(path.with_name('helper-visible-projection.json').read_text())
                if item.get('after_public_observation_count') == 2)
    product_schema = next(item for item in view['historical_sources']['Q1:O5']
                          if item['kind'] == 'table_schema')
    review = episode['receipts'][0]
    evidence = [{'outcome': 'success', 'schema': product_schema},
                annotate_receipt(review['action'], review['observation'])]
    sql = episode['receipts'][2]['action']['content']
    comparison = next(item['comparison_query'] for item in view['property_decisions']
                      if item['decision'] == 'product_review_relation')
    reason = schema_problem(sql, evidence, include_columns=True)
    assert reason and 'items_g2' in reason and 'p1.rtg' in reason
    assert schema_problem(comparison, evidence) is None
    # The guard checks evidence constraints, not equality to the helper's text.
    assert schema_problem(comparison.replace('LIMIT 5;', 'LIMIT 17;'), evidence) is None
    with sqlite3.connect(':memory:') as db:
        for schema in (product_schema, evidence[1]['schema']):
            columns = ', '.join('"' + column['name'].replace('"', '""') + '" ' + column['type']
                                for column in schema['columns'])
            db.execute('CREATE TABLE "' + schema['table'] + '" (' + columns + ')')
        with pytest.raises(sqlite3.OperationalError, match='no such column: p1.rtg'):
            db.execute(sql)
        db.execute(comparison)
