"""Observed price differences must survive consultation preparation.

These fixtures use an in-memory database only.  They exercise the same
prepare_turn interface that supplies the helper, without choosing a business
meaning for any candidate price or making model calls.
"""

from contextlib import contextmanager
from decimal import Decimal
import sqlite3

import pytest

from scripts.database_assistance import prepare_turn


TASK = 'What is the mean list price in dollars across all products with a positive list price?'
PRICE_NAMES = ('price_base', 'price_display', 'price_revision')


@contextmanager
def database(*, constant=False, equal_coverage=False, populated=True, names=PRICE_NAMES):
    base, display, revision = names
    with sqlite3.connect(':memory:') as db:
        db.execute(f'CREATE TABLE stock(title TEXT, {base} INTEGER, '
                   f'{display} REAL, {revision} INTEGER)')
        rows = [('Unknown one', None, None, None), ('Unknown two', None, None, None)]
        if populated:
            rows += [('Cable', 1000, 10.0, 2000 if constant else 1200),
                     ('Headphones', 2400, 24.0, 4800 if constant else 1800),
                     ('Adapter', 3000, 30.0 if equal_coverage else None,
                      6000 if constant else 3600)]
        db.executemany('INSERT INTO stock VALUES (?, ?, ?, ?)', rows)
        yield db


def receipt(db, sql):
    cursor = db.execute(sql)
    headers = [column[0] for column in cursor.description]
    rows = [' | '.join('NULL' if value is None else str(value) for value in row)
            for row in cursor.fetchall()]
    return {'action': {'action': 'QUERY', 'content': sql},
            'observation': 'Query result:\n\n' + ' | '.join(headers) + '\n'
                           + '+'.join('-' * len(name) for name in headers) + '\n'
                           + '\n'.join(rows)}


def relationship_query(names=PRICE_NAMES):
    base, display, revision = names
    expressions = []
    for index, other in enumerate((revision, display)):
        expressions += [f'SUM({base} != 0 AND {other} IS NULL) AS lost_{index}',
                        f'SUM({other} != 0 AND {base} IS NULL) AS reverse_{index}',
                        f'MIN(CAST({base} AS REAL)/NULLIF({other},0)) AS lo_{index}',
                        f'MAX(CAST({base} AS REAL)/NULLIF({other},0)) AS hi_{index}']
    return 'SELECT ' + ', '.join(expressions) + ' FROM stock'


def evidence(db, *, sampled_values=False, names=PRICE_NAMES):
    sample = 'SELECT title, ' + ', '.join(names) + ' FROM stock'
    sample += ' WHERE ' + names[0] + ' IS NOT NULL LIMIT 3' if sampled_values else ' LIMIT 2'
    coverage = 'SELECT COUNT(*) AS n, ' + ', '.join(
        f'COUNT({name}) AS present_{index}' for index, name in enumerate(names)) + ' FROM stock'
    return [receipt(db, 'PRAGMA table_info(stock)'), receipt(db, coverage),
            receipt(db, relationship_query(names)), receipt(db, sample)]


def price_decision(receipts, *, sources=None):
    prepared = prepare_turn(TASK, 'Resolve the requested price representation.',
                            receipts=receipts, sources=sources or {},
                            context={'queries_remaining': 10})
    return next(item for item in prepared['property_decisions']
                if item['decision'] == 'price_representation' and item['table'] == 'stock')


def test_all_null_prefix_is_not_an_observed_price_encoding():
    with database(constant=True) as db:
        price = price_decision(evidence(db))
    assert price['state'] != 'observed_values_available'
    assert price['coverage_counts']['price_base'] == 3
    assert price['scale_comparisons']  # Real full-table comparisons remain usable.


def test_null_sample_does_not_skip_an_unmeasured_coverage_relationship():
    with database(constant=True) as db:
        observations = evidence(db)
    prepared = prepare_turn(TASK, 'Resolve the requested price representation.',
                            receipts=[observations[index] for index in (0, 1, 3)], sources={})
    gap = prepared['gap']
    target = gap['price_relationship_observation']
    assert target['query'] in gap['objective']
    assert set(target['columns']) == set(PRICE_NAMES)


@pytest.mark.parametrize('equal_coverage', [False, True])
@pytest.mark.parametrize('sampled_values', [False, True])
def test_measured_nonconstant_pair_keeps_price_meaning_unresolved(equal_coverage, sampled_values):
    with database(equal_coverage=equal_coverage) as db:
        price = price_decision(evidence(db, sampled_values=sampled_values))
    assert price['state'] != 'observed_values_available'
    comparisons = price.get('nonconstant_comparisons', [])
    variable = next(item for item in comparisons
                    if {item['numerator'], item['denominator']}
                    == {'price_base', 'price_revision'})
    assert Decimal(variable['ratio_min']) < Decimal(variable['ratio_max'])
    assert float(variable['ratio_min']) == pytest.approx(1000 / 1200)
    assert float(variable['ratio_max']) == pytest.approx(2400 / 1800)
    assert all({item['numerator'], item['denominator']}
               != {'price_base', 'price_revision'} for item in price['scale_comparisons'])
    assert set(price['columns']) == set(PRICE_NAMES)
    assert price.get('semantically_verified') is not True


def test_nonconstant_relationship_is_not_inferred_from_candidate_field_names():
    names = ('prc', 'prc_usd', 'prc_v2')
    with database(names=names) as db:
        price = price_decision(evidence(db, sampled_values=True, names=names))
    assert price['state'] != 'observed_values_available'
    assert any({item['numerator'], item['denominator']} == {'prc', 'prc_v2'}
               for item in price.get('nonconstant_comparisons', []))
    assert set(price['columns']) == set(names)
    assert price.get('semantically_verified') is not True


def test_constant_scales_and_populated_samples_keep_existing_progress():
    with database(constant=True) as db:
        price = price_decision(evidence(db, sampled_values=True))
    assert price['state'] == 'observed_values_available'
    assert not price.get('nonconstant_comparisons')
    scales = {(item['numerator'], item['denominator']): Decimal(item['ratio'])
              for item in price['scale_comparisons']}
    assert scales['price_base', 'price_revision'] == Decimal('0.5')
    assert scales['price_base', 'price_display'] == Decimal('100')
    assert price.get('semantically_verified') is not True


def test_later_populated_sample_can_advance_past_null_prefix():
    with database(constant=True) as db:
        observations = evidence(db)
        before = price_decision(observations)
        observations.append(receipt(db, 'SELECT title, ' + ', '.join(PRICE_NAMES)
                                    + ' FROM stock WHERE price_base IS NOT NULL LIMIT 3'))
        after = price_decision(observations)
    assert before['state'] != 'observed_values_available'
    assert after['state'] == 'observed_values_available'


def test_empty_price_population_does_not_turn_nulls_into_encoding_evidence():
    with database(populated=False) as db:
        price = price_decision(evidence(db))
    assert price['state'] != 'observed_values_available'
    assert set(price['coverage_counts'].values()) == {0}
    assert not price['scale_comparisons']
    assert not price.get('nonconstant_comparisons')


def test_historical_nonconstant_profile_survives_a_current_null_sample():
    from scripts.database_evidence import annotate_receipt

    with database() as db:
        observations = evidence(db)
    sources = {f'Q4:O{index}': {**annotate_receipt(item['action'], item['observation']),
                               **item, 'status': 'current', 'stage': 'current'}
               for index, item in enumerate(observations[:3], 1)}
    price = price_decision(observations[3:], sources=sources)
    assert price['state'] != 'observed_values_available'
    assert price.get('nonconstant_comparisons')
    assert 'Q4:O3' in price['source_ids']
    assert 'O1' in price['source_ids']  # Retain the failed sample as observed missingness.
