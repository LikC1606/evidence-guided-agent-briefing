"""An explicit category subset can need structures beyond a product label."""

from copy import deepcopy

import pytest

from scripts.database_evidence import annotate_receipt
from tests.test_database_review_catalog_retrieval import (
    current, history, product_structures, retrieve,
)
from tests.test_experience_memory import receipt as schema_receipt


TASK = ("Among electronics products in the 'Computers & Accessories' top-level category, "
        'what percentage have prices above the category-wide average? '
        'Round to 2 decimal places. Only consider non-zero prices.')


def test_category_subset_keeps_catalog_and_original_title_in_8k(history):
    db, bank, _ = history
    snapshot = retrieve(bank, product_structures(db), task=TASK)
    assert snapshot['facts'][0]['knowledge']['kind'] == 'table_list'
    assert snapshot['facts'][0]['evidence_ids'] == ['Q0:O1']
    assert any(fact['knowledge']['kind'] == 'public_probe' for fact in snapshot['facts'])


def test_main_cat_alone_does_not_establish_a_top_level_representation(history):
    db, bank, _ = history
    bank.max_facts = 1
    snapshot = retrieve(bank, [current(db, 'PRAGMA table_info(stock_c);')], task=TASK)
    assert snapshot['facts'][0]['evidence_ids'] == ['Q0:O1']


@pytest.mark.parametrize('kind', ['product_path', 'category_levels', 'attribute_values'])
def test_actual_category_structure_can_advance_without_catalog_reservation(history, kind):
    db, bank, _ = history
    extra = []
    if kind == 'product_path':
        db.execute('ALTER TABLE stock_c ADD COLUMN category_path TEXT')
    else:
        columns = ('ref_id TEXT', 'category TEXT', 'level INTEGER') if kind == 'category_levels' else (
            'ref_id TEXT', 'attr_key TEXT', 'attr_value TEXT')
        for column in columns:
            db.execute(f'ALTER TABLE auxiliary_0 ADD COLUMN {column}')
        extra = [current(db, 'PRAGMA table_info(auxiliary_0);', 2)]
    bank.max_facts = 1
    snapshot = retrieve(bank, [current(db, 'PRAGMA table_info(stock_c);'), *extra], task=TASK)
    assert snapshot['facts'][0]['knowledge']['kind'] == 'public_probe'


def test_partial_category_structure_does_not_hide_the_discovery_catalog(history):
    db, bank, _ = history
    partial = schema_receipt(1, 2, table='auxiliary_0',
        columns=(('category', 'TEXT'), ('level', 'INTEGER'))
        + tuple((f'opaque_{index}', 'TEXT') for index in range(33)))
    assert not annotate_receipt(partial['action'], partial['observation'])['schema']['complete']
    bank.max_facts = 1
    snapshot = retrieve(bank, [current(db, 'PRAGMA table_info(stock_c);'), partial], task=TASK)
    assert snapshot['facts'][0]['evidence_ids'] == ['Q0:O1']


def test_category_words_in_helper_question_do_not_change_the_original_task(history):
    db, bank, _ = history
    bank.max_facts = 1
    snapshot = retrieve(bank, product_structures(db), task='Count non-zero price electronics products.',
                        question="Inspect the 'Computers' top-level category and category_path next.")
    assert snapshot['facts'][0]['knowledge']['kind'] == 'public_probe'


@pytest.mark.parametrize('invalid', ['terminal', 'failed', 'task_words_only'])
def test_category_discovery_still_requires_a_real_current_product_structure(history, invalid):
    db, bank, _ = history
    product = current(db, 'PRAGMA table_info(stock_c);')
    if invalid == 'terminal':
        product['instance_complete'] = True
    elif invalid == 'failed':
        product['observation'] = 'ERROR: no such table: stock_c'
    bank.max_facts = 1
    snapshot = retrieve(bank, [] if invalid == 'task_words_only' else [product], task=TASK)
    assert snapshot['facts'][0]['knowledge']['kind'] != 'table_list'


def test_new_category_opportunity_does_not_reactivate_old_catalogs(history):
    db, bank, _ = history
    snapshot = retrieve(bank, product_structures(db), task=TASK, stage='after_migration')
    assert snapshot['facts'] == []
    assert all(fact['status'] == 'stale' for fact in snapshot['stale_facts'])


def test_category_snapshot_keeps_bank_evidence_detached(history):
    db, bank, _ = history
    before = deepcopy(bank.to_dict())
    snapshot = retrieve(bank, product_structures(db), task=TASK)
    snapshot['facts'][0]['evidence'][0]['schema']['tables'].append('invented_table')
    assert bank.to_dict() == before
