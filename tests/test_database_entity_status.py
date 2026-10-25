"""Count the requested entity and keep purchase labels out of sale status."""

import sqlite3

import pytest

from scripts.database_assistance import prepare_turn
from scripts.database_task_contract import build_task_contract
from tests.test_database_product_review_contract import receipt


@pytest.mark.parametrize('task,grain', [
    ('What percentage of office product reviewers have left reviews on products spanning '
     '2 or more different top-level categories? Round to 2 decimal places.', 'reviewers'),
    ('Among customer reviews on office products that are archived from sale, what '
     'percentage are verified purchases? Round to 1 decimal place.', 'reviews'),
    ('How many distinct instrument brand names appear on products in the current attribute '
     'feed but have no customer review dated in 2022 for any of those products?', 'brands'),
    ('What percentage of camera reviewers have left reviews on several products?', 'reviewers'),
    ('Among reviewers of products that are archived, what percentage are active?', 'reviewers'),
    ('What percentage of product reviews on archived products have a text label?', 'reviews'),
    ('Among customer reviews of active products, what percentage are verified?', 'reviews'),
    ('How many distinct camera brand names appear in products with reviews?', 'brands'),
    ('How many brand names exist on products that have reviews?', 'brands'),
    ('How many customer reviews from active products are verified?', 'reviews'),
    ('How many products appear in reviews written by customers?', 'products'),
    ('How many product reviewers have reviewed several brands?', 'reviewers'),
    ('How many rows of product attribute data exist in the current feed?', 'attribute_rows'),
    ('What is the median price of active products with customer reviews?', 'products'),
])
def test_entity_head_survives_later_product_and_review_mentions(task, grain):
    contract = build_task_contract(task)
    assert contract['grain'] == grain
    constraint = next(item for item in contract['checklist'] if item['id'] == 'statistical_grain')
    assert constraint['requirement'].startswith(f'Count/aggregate {grain};')


@pytest.mark.parametrize('task', [
    'How many brands and products appear in the current feed?',
    'What percentage of reviewers or products are active?',
    'Among products and reviews, what percentage are active?',
    'How many pairs of reviewers and products have reviews?',
    'How many manufacturers with product reviews are active?',
    'What percentage of manufacturers with product reviews are active?',
    'How many records appear on products with reviews?',
])
def test_unresolved_or_coordinated_entity_does_not_borrow_a_later_noun(task):
    contract = build_task_contract(task)
    assert contract['grain'] == 'unknown'
    assert not any(item['id'] == 'statistical_grain' for item in contract['checklist'])


def test_brand_excerpt_stops_before_the_products_predicate():
    contract = build_task_contract('How many distinct brand names appear on products with reviews?')
    constraint = next(item for item in contract['checklist'] if item['id'] == 'statistical_grain')
    assert constraint['task_excerpt'] == 'brand names'


@pytest.mark.parametrize('verification', [
    'verified_status', 'unverified_status', 'verification_status',
    'purchase_verification_status', 'review_verification_status',
    'vrf_status', 'purchase_flag_status',
])
def test_verification_status_cannot_become_a_product_active_status(verification):
    with sqlite3.connect(':memory:') as database:
        database.execute(f'CREATE TABLE inventory(status TEXT, {verification} TEXT)')
        prepared = prepare_turn('How many active products have verified purchases?', 'Help.',
                                receipts=[receipt(database, 'PRAGMA table_info(inventory)')], sources={})
    active = [item for item in prepared['property_decisions'] if item['decision'] == 'active_status_encoding']
    assert [(item['table'], item['column']) for item in active] == [('inventory', 'status')]


@pytest.mark.parametrize('status', ['status', 'sale_status', 'is_active', 'archived', 'discontinued'])
def test_real_product_status_candidates_remain_available(status):
    with sqlite3.connect(':memory:') as database:
        database.execute(f'CREATE TABLE inventory({status} TEXT, verified_status TEXT)')
        prepared = prepare_turn('How many active products have verified purchases?', 'Help.',
                                receipts=[receipt(database, 'PRAGMA table_info(inventory)')], sources={})
    active = next(item for item in prepared['property_decisions'] if item['decision'] == 'active_status_encoding')
    assert active['column'] == status and active['source_ids'] == ['O1']
    assert any(item['decision'] == 'verification_encoding' and item['column'] == 'verified_status'
               for item in prepared['property_decisions'])


def test_observed_sale_status_values_remain_a_supported_active_decision():
    with sqlite3.connect(':memory:') as database:
        database.execute('CREATE TABLE inventory(status TEXT, verified_status TEXT)')
        database.executemany('INSERT INTO inventory VALUES(?,?)',
                             [('active', 'verified'), ('archived', None)])
        current = [receipt(database, 'PRAGMA table_info(inventory)'),
                   receipt(database, 'SELECT status, COUNT(*) FROM inventory GROUP BY status', 2)]
        prepared = prepare_turn('How many active products have verified purchases?', 'Help.',
                                receipts=current, sources={})
    active = next(item for item in prepared['property_decisions'] if item['decision'] == 'active_status_encoding')
    assert active['column'] == 'status' and active['state'] == 'observed_values_available'
    assert active['source_ids'] == ['O1', 'O2']


def test_verification_only_structure_does_not_create_an_active_status_decision():
    with sqlite3.connect(':memory:') as database:
        database.execute('CREATE TABLE feedback(verified_status TEXT, verification_status TEXT)')
        prepared = prepare_turn('How many active products have reviews?', 'Help.',
                                receipts=[receipt(database, 'PRAGMA table_info(feedback)')], sources={})
    assert not any(item['decision'] == 'active_status_encoding' for item in prepared['property_decisions'])
