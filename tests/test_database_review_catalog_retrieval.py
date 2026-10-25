"""Missing review structure keeps a complete catalog ahead of large titles."""

from copy import deepcopy
import json
import sqlite3

import pytest

from egab import CollaborationConfig
from scripts.collaboration_domain import DatabaseEvidenceAdapter
from scripts.collaboration_evidence import historical_sources
from scripts.database_evidence import annotate_receipt
from scripts.experience_memory import ExperienceBank
from tests.test_database_probe_memory import receipt
from tests.test_experience_memory import receipt as schema_receipt


TASK = ('How many electronics products priced above $50 have at least 5 reviews '
        'and an average review rating below 3.0?')
CATALOG = "SELECT name FROM sqlite_master WHERE type='table';"
TITLE_IDS = {'stock_a': 'Q0:O3', 'stock_c': 'Q0:O5'}


@pytest.fixture
def history():
    with sqlite3.connect(':memory:') as db:
        bank = ExperienceBank(max_chars=8000)
        for table in TITLE_IDS:
            db.execute(f'CREATE TABLE {table}(ref_id TEXT PRIMARY KEY, ttl TEXT, '
                       'main_cat TEXT, prc INTEGER, prc_usd REAL)')
            db.executemany(f'INSERT INTO {table} VALUES (?, ?, ?, ?, ?)',
                           [(str(index), f'USB cable {index} ' + 'X' * 225,
                             'Computers', 6000 + index, 60.0 + index) for index in range(10)])
        # Names are only catalog candidates; the suffixes deliberately differ.
        db.execute('CREATE TABLE feedback_z(id INTEGER PRIMARY KEY, item_id TEXT, '
                   'ref_id TEXT, rating REAL, body TEXT)')
        for index in range(8):
            db.execute(f'CREATE TABLE auxiliary_{index}(id INTEGER)')
        queries = [CATALOG]
        for table in TITLE_IDS:
            queries += [f'PRAGMA table_info({table});',
                        f'SELECT ttl,main_cat,prc,prc_usd FROM {table} LIMIT 10;']
        public = [receipt(db, sql, index) for index, sql in enumerate(queries, 1)]
        assert bank.observe_receipts(public, question_index=0, stage='current')['errors'] == []
        yield db, bank, public


def current(db, sql, index=1):
    return {**receipt(db, sql, index), 'evidence_id': f'Q1:O{index}', 'question_index': 1}


def retrieve(bank, receipts, *, task=TASK, question='Help advance the task.', stage='current'):
    adapter = DatabaseEvidenceAdapter(experience=True, config=CollaborationConfig(), bank=bank)
    snapshot = adapter.prepare_experience(task, question, None, receipts, stage)
    assert len(json.dumps(snapshot, allow_nan=False, sort_keys=True)) <= 8000
    return snapshot


def product_structures(db):
    return [current(db, f'PRAGMA table_info({table});', index)
            for index, table in enumerate(TITLE_IDS, 1)]


def test_complete_catalog_and_current_product_title_coexist_under_real_8k_budget(history):
    db, bank, public = history
    original = deepcopy(bank.to_dict())
    snapshot = retrieve(bank, product_structures(db))
    sources = historical_sources(snapshot)
    catalog = sources['Q0:O1']
    assert catalog['schema']['complete']
    assert 'feedback_z' in catalog['schema']['tables']
    assert catalog['stage'] == catalog['status'] == 'current'
    assert catalog['semantically_verified'] is False
    titles = set(TITLE_IDS.values()) & sources.keys()
    assert titles
    originals = {item['evidence_id']: item for item in public}
    for identifier in titles:
        assert sources[identifier]['action'] == originals[identifier]['action']
        assert sources[identifier]['observation'] == originals[identifier]['observation']
        assert not sources[identifier]['truncated']
    assert bank.to_dict() == original


def test_review_discovery_catalog_gets_first_opportunity_before_large_title_probes(history):
    db, bank, _ = history
    bank.max_facts = 1
    snapshot = retrieve(bank, product_structures(db))
    assert snapshot['facts'][0]['knowledge']['kind'] == 'table_list'
    assert snapshot['facts'][0]['evidence_ids'] == ['Q0:O1']


@pytest.mark.parametrize('task', [
    'Count electronics products priced above $50.',
    'Count electronics products with stored average rating below 3.0.',
])
def test_no_review_task_does_not_receive_a_catalog_reservation(history, task):
    db, bank, _ = history
    bank.max_facts = 1
    snapshot = retrieve(bank, product_structures(db), task=task,
                        question='Inspect the review information next.')
    assert snapshot['facts'][0]['knowledge']['kind'] == 'public_probe'


@pytest.mark.parametrize('variant', ['failed', 'empty', 'partial', 'terminal', 'task_words_only'])
def test_only_actual_complete_product_structure_enables_review_catalog_priority(history, variant):
    db, bank, _ = history
    product = current(db, 'PRAGMA table_info(stock_c);')
    if variant == 'failed':
        forged = annotate_receipt(product['action'], product['observation'])['knowledge']
        product.update(observation='ERROR: no such table: stock_c', knowledge=forged)
    elif variant == 'empty':
        product['observation'] = 'Query result:\n\n(no results)'
    elif variant == 'partial':
        product = schema_receipt(1, table='stock_c', columns=(('ttl', 'TEXT'), ('prc', 'REAL'))
                                 + tuple((f'opaque_{index}', 'TEXT') for index in range(33)))
    elif variant == 'terminal':
        product['instance_complete'] = True
    bank.max_facts = 1
    snapshot = retrieve(bank, [] if variant == 'task_words_only' else [product],
                        task=TASK + ' stock_c has product titles and prices.')
    assert snapshot['facts'][0]['knowledge']['kind'] != 'table_list'


def test_observed_complete_review_structure_does_not_reserve_discovery_catalog(history):
    db, bank, _ = history
    bank.max_facts = 1
    snapshot = retrieve(bank, [*product_structures(db),
                              current(db, 'PRAGMA table_info(feedback_z);', 3)])
    assert snapshot['facts'][0]['knowledge']['kind'] == 'public_probe'


def test_partial_review_structure_keeps_its_discovery_catalog(history):
    db, bank, _ = history
    partial = schema_receipt(1, 3, table='feedback_z', columns=(('body', 'TEXT'), ('rating', 'REAL'))
                             + tuple((f'opaque_{index}', 'TEXT') for index in range(33)))
    assert not annotate_receipt(partial['action'], partial['observation'])['schema']['complete']
    bank.max_facts = 1
    snapshot = retrieve(bank, [*product_structures(db), partial])
    assert snapshot['facts'][0]['evidence_ids'] == ['Q0:O1']


def test_stale_catalog_is_not_reserved_or_reactivated(history):
    db, bank, _ = history
    snapshot = retrieve(bank, product_structures(db), stage='after_migration')
    assert snapshot['facts'] == []
    for source in historical_sources(snapshot).values():
        assert source['status'] == 'stale' and source['stage'] == 'current'


def test_partial_catalog_is_not_given_review_discovery_priority(history):
    db, _, _ = history
    bank = ExperienceBank(max_chars=8000)
    public = [receipt(db, sql, index) for index, sql in enumerate([
        "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'stock_%';",
        'PRAGMA table_info(stock_c);',
        'SELECT ttl,main_cat,prc,prc_usd FROM stock_c LIMIT 10;',
    ], 1)]
    assert bank.observe_receipts(public, question_index=0, stage='current')['errors'] == []
    bank.max_facts = 1
    snapshot = retrieve(bank, [current(db, 'PRAGMA table_info(stock_c);')])
    assert snapshot['facts'][0]['knowledge']['kind'] == 'public_probe'
