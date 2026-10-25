"""Mapping checks distinguish columns and observed rows from whole-table guesses."""

import sqlite3

import pytest

from scripts.database_assistance import unsupported_mapping
from scripts.benchmark_database import DatabaseSession
from scripts.database_evidence import annotate_receipt


def public_receipt(db, sql):
    cursor = db.execute(sql)
    headers = [column[0] for column in cursor.description]
    rows = [' | '.join('NULL' if value is None else str(value) for value in row)
            for row in cursor.fetchall()]
    observation = ('Query result:\n\n' + ' | '.join(headers) + '\n'
                   + '+'.join('-' * len(header) for header in headers) + '\n'
                   + '\n'.join(rows))
    action = {'action': 'QUERY', 'content': sql}
    return {**annotate_receipt(action, observation), 'action': action, 'observation': observation}


@pytest.fixture
def public_evidence():
    with sqlite3.connect(':memory:') as db:
        db.executescript(
            'CREATE TABLE items_g2(ttl TEXT, main_cat TEXT, prc INTEGER, prc_usd REAL);'
            "INSERT INTO items_g2 VALUES ('Wireless headphones','Headphones',12900,129.0),"
            "('Laptop adapter','Computers',NULL,NULL);"
        )
        yield {
            'schema': public_receipt(db, 'PRAGMA table_info(items_g2)'),
            'sample': public_receipt(db, 'SELECT ttl, main_cat, prc, prc_usd FROM items_g2 LIMIT 10'),
            'filtered': public_receipt(db, "SELECT ttl, main_cat, prc, prc_usd FROM items_g2 "
                                         "WHERE main_cat='Headphones' LIMIT 10"),
            'category': public_receipt(db, 'SELECT DISTINCT main_cat FROM items_g2'),
        }


def test_attempt11_candidate_and_price_column_message_is_not_a_table_mapping(public_evidence):
    message = (
        "The 'items_g2' table has been identified as a potential candidate for the electronics dataset. "
        "The 'prc_usd' column appears to be the correct price representation in dollars, as it contains "
        "non-NULL values for some electronics products. To compute the median, preserve the original conditions."
    )
    assert unsupported_mapping(message, [public_evidence['sample']]) is None


ATTEMPT12_CONTAINS = (
    "The 'items_g2' table contains electronics products and has two price columns: 'prc' and 'prc_usd'."
)


@pytest.mark.parametrize('evidence,allowed', [
    ('sample', True), ('schema', False), ('filtered', False), ('category', False),
])
def test_attempt12_contains_description_uses_unfiltered_titles_without_magic_words(
        public_evidence, evidence, allowed):
    reason = unsupported_mapping(ATTEMPT12_CONTAINS, [public_evidence[evidence]])
    assert (reason is None) is allowed


@pytest.mark.parametrize('citation_field', ['sources', 'progress'])
def test_database_advice_validation_delivers_the_cited_attempt12_description(
        tmp_path, public_evidence, citation_field):
    host = DatabaseSession(None, {'memory_max_facts': 48, 'memory_max_chars': 8000},
                           'egab_no_experience', 0, tmp_path)
    host.current = {'question_index': 0}
    arguments = {'message': ATTEMPT12_CONTAINS}
    arguments[citation_field] = ['O7'] if citation_field == 'sources' else {'evidence_ids': ['O7']}
    sources = {'O7': {**public_evidence['sample'], 'source': 'main_observation'}}
    options = {'task': '', 'question': '', 'sources': sources, 'context': {}, 'prior_replies': []}
    assert host.validate_advice(arguments, **options) is None
    assert host.validate_advice({'message': ATTEMPT12_CONTAINS, 'sources': []}, **options)


@pytest.mark.parametrize('message', [
    "The 'prc_usd' column contains non-NULL prices for some electronics products.",
    "The column 'prc_usd' contains non-NULL prices for some electronics products.",
    "The field 'prc_usd' contains non-NULL prices for some electronics products.",
    "'prc_usd' contains non-NULL prices for some electronics products.",
    "The 'items_g2' table has the 'prc_usd' column, which contains non-NULL electronics prices.",
])
def test_column_claims_are_not_checked_as_dataset_table_identity(message, public_evidence):
    assert unsupported_mapping(message, [public_evidence['sample']]) is None
    assert unsupported_mapping(message, [public_evidence['schema']]) is None


@pytest.mark.parametrize('message', [
    "'items_g2' contains some electronics products in the observed rows.",
    "The observed sample from 'items_g2' contains electronics products.",
    "'items_g2' contains electronics products in this sample.",
])
def test_scoped_row_statements_can_cite_actual_title_samples(message, public_evidence):
    assert unsupported_mapping(message, [public_evidence['sample']]) is None
    assert unsupported_mapping(message, [public_evidence['schema']])


@pytest.mark.parametrize('message', [
    "'items_g2' probably contains the electronics dataset.",
    "The 'items_g2' table corresponds to electronics products.",
    "'items_g2' contains the entire electronics dataset, as the sample shows.",
    "'items_g2' contains only electronics products in the observed sample.",
    "'items_g2' contains all electronics products.",
    "'items_g2' exclusively contains electronics products.",
    "'items_g2' contains the electronics dataset, as observed.",
    "Identified relevant tables: 'items_g2' for electronics products.",
    "The 'prc_usd' table likely contains the electronics dataset.",
])
def test_row_samples_do_not_certify_whole_table_identity(message, public_evidence):
    assert unsupported_mapping(message, [public_evidence['schema']])
    assert unsupported_mapping(message, [public_evidence['schema'], public_evidence['sample']])


def test_a_sample_of_another_table_cannot_support_the_named_tables_rows(public_evidence):
    message = "'other_inventory' contains some electronics products in the observed rows."
    assert unsupported_mapping(message, [public_evidence['sample']])


@pytest.mark.parametrize('include_titles', [False, True])
def test_explicit_category_profiles_still_require_the_claimed_label(public_evidence, include_titles):
    with sqlite3.connect(':memory:') as db:
        db.executescript(
            'CREATE TABLE items_g2(main_cat TEXT);'
            "INSERT INTO items_g2 VALUES ('Musical Instruments'),('Tools');"
        )
        profile = public_receipt(db, 'SELECT DISTINCT main_cat FROM items_g2')
    sources = [profile, *([public_evidence['sample']] if include_titles else [])]
    assert unsupported_mapping("'items_g2' contains observed category electronics.", sources)
    assert unsupported_mapping("'items_g2' contains observed category Musical Instruments.", sources) is None


def test_title_product_kinds_are_distinct_from_literal_category_labels(public_evidence):
    sources = [public_evidence['sample'], public_evidence['category']]
    assert unsupported_mapping(ATTEMPT12_CONTAINS, sources) is None
    assert unsupported_mapping("'items_g2' contains observed category electronics.", sources)


@pytest.mark.parametrize('message', [
    "It will show whether the 'items_g2' table contains electronics products and which price is in dollars.",
    "The query will reveal if 'items_g2' contains the electronics dataset.",
])
def test_prospective_observation_purpose_is_not_an_identity_assertion(message, public_evidence):
    assert unsupported_mapping(message, [public_evidence['schema']]) is None
    assert unsupported_mapping(message + " 'items_g2' contains the entire electronics dataset.",
                               [public_evidence['schema']])


def test_attempt15_product_description_is_separate_from_whole_table_price_measurement(public_evidence):
    message = (
        "The current sample from 'items_g2' suggests it contains electronics products, "
        "but we need to confirm the non-NULL counts for the price columns across the whole table. "
        'Suggested query: SELECT COUNT(*), COUNT(prc), COUNT(prc_usd) FROM items_g2;'
    )
    assert unsupported_mapping(message, [public_evidence['sample']]) is None
    assert unsupported_mapping(message, [public_evidence['schema']])
    assert unsupported_mapping("'items_g2' contains electronics products only.",
                               [public_evidence['sample']])


def test_a_name_observed_as_both_table_and_column_keeps_table_claims_checked():
    with sqlite3.connect(':memory:') as db:
        db.executescript('CREATE TABLE inventory(prc_usd REAL); CREATE TABLE prc_usd(sku TEXT);')
        sources = [public_receipt(db, f'PRAGMA table_info({table})')
                   for table in ('inventory', 'prc_usd')]
    assert unsupported_mapping("'prc_usd' probably contains electronics products.", sources)


def test_separate_dataset_task_allows_title_backed_role_interpretation(public_evidence):
    task = ('Find the median electronics price. You have access to a SQLite database with '
            'three separate product datasets. Each dataset has its own tables.')
    message = ("The 'items_g2' table contains the electronics dataset, as evidenced by the product titles. "
               'Suggested query: SELECT COUNT(*) FROM items_g2;')
    assert unsupported_mapping(message, [public_evidence['sample']], task=task) is None
    for source in ('schema', 'filtered', 'category'):
        assert unsupported_mapping(message, [public_evidence[source]], task=task)
    for stronger in ('entire electronics dataset', 'electronics dataset only', 'all electronics products'):
        assert unsupported_mapping("'items_g2' contains the " + stronger + '.',
                                   [public_evidence['sample']], task=task)


def test_actual_advice_validator_reuses_titles_for_separate_dataset_inference(tmp_path, public_evidence):
    from scripts.database_task_contract import build_task_contract

    task = ('Find the median electronics price. Each dataset has its own tables.')
    host = DatabaseSession(None, {'memory_max_facts': 48, 'memory_max_chars': 8000},
                           'egab_no_experience', 0, tmp_path)
    host.current = {'question_index': 0}
    host.task_contract = build_task_contract(task)
    sources = {'O6': {**public_evidence['sample'], 'source': 'main_observation'}}
    arguments = {'message': "The 'items_g2' table contains the electronics dataset, as evidenced "
                            'by the product titles. Suggested query: SELECT COUNT(*) FROM items_g2;',
                 'sources': ['O6']}
    assert host.validate_advice(arguments, task=task, question='', sources=sources,
                                context={}, prior_replies=[]) is None


def test_review_titles_do_not_certify_a_product_dataset_role():
    with sqlite3.connect(':memory:') as db:
        db.executescript('CREATE TABLE feedback(ttl TEXT, body TEXT, ts INTEGER);'
                         "INSERT INTO feedback VALUES ('Good headphones','Works',42);")
        sample = public_receipt(db, 'SELECT ttl,body,ts FROM feedback LIMIT 3')
    task = 'Find electronics products. Each dataset has its own tables.'
    assert unsupported_mapping("'feedback' contains the electronics dataset.", [sample], task=task)


Q07_SAMPLE_CONTRAST = (
    "The current sample from 'items_g1' does not support the 'Computers & Accessories' category "
    'as it contains products like toner cartridges, desk organizers, and office signs, which align '
    "with the 'office products' category. To advance the task, inspect another candidate table from "
    "the public catalog, such as 'items_g2'. Suggested query: PRAGMA table_info(\"items_g2\");"
)
Q07_TASK = ("Find electronics products in the 'Computers & Accessories' category. "
            'Each dataset has its own tables.')


@pytest.fixture
def contrasted_samples():
    with sqlite3.connect(':memory:') as db:
        db.executescript(
            'CREATE TABLE items_g1(ttl TEXT, main_cat TEXT, prc REAL);'
            'CREATE TABLE items_g2(ttl TEXT, main_cat TEXT, prc REAL);'
            "INSERT INTO items_g1 VALUES ('Toner cartridge','All Electronics',26.12),"
            "('Desk organizer','Amazon Home',NULL),('Office sign','Office Products',NULL);"
            "INSERT INTO items_g2 VALUES ('Speaker','Audio',20);"
        )
        yield {
            'schema': public_receipt(db, 'PRAGMA table_info(items_g1)'),
            'sample': public_receipt(db, 'SELECT ttl,main_cat,prc FROM items_g1 LIMIT 10'),
            'filtered': public_receipt(db, "SELECT ttl,main_cat,prc FROM items_g1 "
                                         "WHERE main_cat='Office Products' LIMIT 10"),
            'other': public_receipt(db, 'SELECT ttl,main_cat,prc FROM items_g2 LIMIT 10'),
            'catalog': public_receipt(db, "SELECT name FROM sqlite_master WHERE type='table'"),
        }


def test_sample_backed_negative_category_judgment_can_advance_dataset_discovery(contrasted_samples):
    sources = [contrasted_samples['sample'], contrasted_samples['catalog']]
    assert unsupported_mapping(Q07_SAMPLE_CONTRAST, sources, task=Q07_TASK) is None


@pytest.mark.parametrize('evidence', ['schema', 'filtered', 'other', 'catalog'])
def test_negative_category_judgment_still_requires_the_named_tables_unfiltered_products(
        contrasted_samples, evidence):
    assert unsupported_mapping(Q07_SAMPLE_CONTRAST, [contrasted_samples[evidence]], task=Q07_TASK)


@pytest.mark.parametrize('message', [
    "'items_g1' contains all office products.",
    "The sample from 'items_g1' does not support electronics because it contains only office products.",
    "'items_g1' contains observed category electronics.",
    "The sample from 'items_g1' does not support electronics as it contains products like signs, "
    'which align with the office products top-level category.',
    "The sample from 'items_g1' does not support electronics as it contains products like signs, "
    'which align with the office products category and establish complete taxonomy membership.',
])
def test_sample_contrast_does_not_certify_taxonomy_or_exclusivity(contrasted_samples, message):
    assert unsupported_mapping(message, [contrasted_samples['sample']], task=Q07_TASK)


def test_actual_advice_validator_accepts_the_title_backed_negative_category_judgment(
        tmp_path, contrasted_samples):
    from scripts.database_task_contract import build_task_contract

    host = DatabaseSession(None, {'memory_max_facts': 48, 'memory_max_chars': 8000},
                           'egab_no_experience', 0, tmp_path)
    host.current = {'question_index': 7}
    host.task_contract = build_task_contract(Q07_TASK)
    sources = {source_id: {**contrasted_samples[key], 'source': 'historical_experience'}
               for source_id, key in [('Q1:O4', 'sample'), ('Q0:O15', 'catalog')]}
    arguments = {'message': Q07_SAMPLE_CONTRAST, 'sources': list(sources)}
    assert host.validate_advice(arguments, task=Q07_TASK, question='', sources=sources,
                                context={}, prior_replies=[]) is None
