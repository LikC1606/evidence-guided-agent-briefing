"""Same-receipt schema keys leave room for discovery without losing provenance."""

import json
import sqlite3
from dataclasses import replace

import pytest

from scripts.collaboration_evidence import historical_properties, historical_sources
from scripts.experience_memory import ExperienceBank, RetrievalIntent
from tests.test_database_probe_memory import receipt


def remember(bank, receipts, question=0):
    result = bank.observe_receipts(receipts, question_index=question, stage='current')
    assert result['errors'] == []


def primary_properties(snapshot):
    return [(source_id, item) for source_id, source in historical_sources(snapshot).items()
            for body in source.get('projections', [source]) for item in historical_properties(body)
            if item['kind'] == 'declared_relation' and item['relation_type'] == 'primary_key']


@pytest.fixture
def crowded_bank():
    bank = ExperienceBank(max_chars=8000)
    with sqlite3.connect(':memory:') as db:
        db.executescript(
            'CREATE TABLE inventory(ref_id TEXT PRIMARY KEY, ttl TEXT, main_cat TEXT, '
            'prc INTEGER, prc_num REAL, avg_rtg REAL, rtg_ct INTEGER, str_nm TEXT);'
            'CREATE TABLE other_items(ref_id TEXT, ttl TEXT, main_cat TEXT, prc INTEGER, prc_num REAL);'
            'CREATE TABLE feedback_rows(id INTEGER, rating REAL, body TEXT);'
            'CREATE TABLE other_feedback(id INTEGER);'
        )
        for index in range(8):
            db.execute(f'CREATE TABLE archive_{index}(id INTEGER)')
        title = 'Desk organizer with removable trays and stationery storage pockets. '
        db.executemany('INSERT INTO other_items VALUES (?, ?, ?, ?, ?)',
                       [(str(index), title * 2 + str(index), 'Office Products', 1000, 10)
                        for index in range(10)])
        remember(bank, [
            receipt(db, "SELECT name FROM sqlite_master WHERE type='table'", 1),
            receipt(db, 'PRAGMA table_info(other_items)', 2),
            receipt(db, 'SELECT ttl,main_cat,prc,prc_num FROM other_items LIMIT 10', 3),
            receipt(db, 'PRAGMA table_info(inventory)', 4),
            receipt(db, 'SELECT COUNT(*),COUNT(prc),COUNT(prc_num) FROM inventory', 5),
        ])
        known_schema = next(item for item in bank.to_dict()['facts']
                            if item['knowledge']['kind'] == 'table_schema'
                            and item['knowledge']['table'] == 'other_items')['knowledge']
    intent = RetrievalIntent(
        'How many electronics products priced above $50 have at least 5 reviews '
        'and an average review rating below 3.0?',
        'Inspect the inventory dataset representation.',
        {'action': 'QUERY', 'content': 'SELECT COUNT(*) FROM inventory WHERE prc > 50'},
        known_properties=(known_schema,),
    )
    return bank, intent


def test_same_receipt_key_dedup_keeps_catalog_and_complete_key_in_8000_chars(crowded_bank):
    bank, intent = crowded_bank
    snapshot = bank.snapshot(intent, 'current')
    sources = historical_sources(snapshot)
    assert len(json.dumps(snapshot)) <= 8000
    assert sources['Q0:O1']['schema']['complete']
    assert 'feedback_rows' in sources['Q0:O1']['schema']['tables']
    assert {'Q0:O3', 'Q0:O4', 'Q0:O5'} <= set(sources)
    assert not any(fact['knowledge']['kind'] == 'declared_relation' for fact in snapshot['facts'])
    assert bank.retrieval_diagnostics['omission_counts']['duplicate_property'] == 1
    schema = sources['Q0:O4']
    assert schema['schema']['complete']
    assert schema['semantically_verified'] is False
    assert ('Q0:O4', {'kind': 'declared_relation', 'relation_type': 'primary_key',
                     'table': 'inventory', 'columns': ['ref_id']}) in primary_properties(snapshot)
    assert schema['property_verification']['evidence_ids'] == ['Q0:O4']


def test_explicit_primary_key_request_retains_the_independent_fact(crowded_bank):
    bank, _ = crowded_bank
    snapshot = bank.snapshot('Inspect the primary key of inventory.', 'current')
    assert any(fact['knowledge']['kind'] == 'declared_relation'
               and fact['knowledge']['relation_type'] == 'primary_key' for fact in snapshot['facts'])
    assert len(json.dumps(snapshot)) <= 8000


def test_sampled_product_named_primary_is_not_an_explicit_key_request(crowded_bank):
    bank, intent = crowded_bank
    current = {'action': {'action': 'QUERY', 'content': 'SELECT ttl FROM other_items LIMIT 5'},
               'observation': 'Query result:\n\nttl\n---\nPrimary wire speaker cable'}
    snapshot = bank.snapshot(replace(intent, recent_observations=(current,)), 'current')
    assert 'Q0:O1' in historical_sources(snapshot)
    assert not any(fact['knowledge']['kind'] == 'declared_relation' for fact in snapshot['facts'])
    assert len(json.dumps(snapshot)) <= 8000


def test_same_key_in_a_different_schema_receipt_is_not_deduplicated():
    bank = ExperienceBank(max_chars=8000)
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE inventory(ref_id TEXT PRIMARY KEY, title TEXT)')
        remember(bank, [receipt(db, 'PRAGMA table_info(inventory)', 1)])
        db.execute('ALTER TABLE inventory ADD COLUMN prc REAL')
        remember(bank, [receipt(db, 'PRAGMA table_info(inventory)', 2)])
    snapshot = bank.snapshot('Inspect inventory product representations.', 'current')
    key = next(fact for fact in snapshot['facts'] if fact['knowledge']['kind'] == 'declared_relation')
    schema = next(fact for fact in snapshot['facts'] if fact['knowledge']['kind'] == 'table_schema')
    assert key['evidence_ids'] == ['Q0:O1']
    assert schema['evidence_ids'] == ['Q0:O2']
    assert bank.retrieval_diagnostics['omission_counts'].get('duplicate_property', 0) == 0


def test_a_schema_that_cannot_fit_does_not_suppress_its_key():
    bank = ExperienceBank(max_chars=1700)
    with sqlite3.connect(':memory:') as db:
        columns = ', '.join(f'context_payload_{index:02}_long_column_name VARCHAR(128)'
                            for index in range(31))
        db.execute(f'CREATE TABLE inventory(ref_id TEXT PRIMARY KEY,{columns})')
        remember(bank, [receipt(db, 'PRAGMA table_info(inventory)', 1)])
    full_schema = next(fact['knowledge'] for fact in bank.to_dict()['facts']
                       if fact['knowledge']['kind'] == 'table_schema')
    assert full_schema['complete']
    snapshot = bank.snapshot('Inspect inventory product representations.', 'current')
    assert not any(fact['knowledge']['kind'] == 'table_schema' for fact in snapshot['facts'])
    assert any(fact['knowledge']['kind'] == 'declared_relation' for fact in snapshot['facts'])
    assert ('Q0:O1', {'kind': 'declared_relation', 'relation_type': 'primary_key',
                     'table': 'inventory', 'columns': ['ref_id']}) in primary_properties(snapshot)
    assert len(json.dumps(snapshot)) <= 1700


def test_incomplete_schema_does_not_suppress_its_key():
    bank = ExperienceBank(max_chars=12000)
    with sqlite3.connect(':memory:') as db:
        columns = ', '.join(f'payload_{index:02} TEXT' for index in range(32))
        db.execute(f'CREATE TABLE inventory(ref_id TEXT PRIMARY KEY,{columns})')
        remember(bank, [receipt(db, 'PRAGMA table_info(inventory)', 1)])
    snapshot = bank.snapshot('Inspect inventory product representations.', 'current')
    assert any(fact['knowledge']['kind'] == 'declared_relation' for fact in snapshot['facts'])
    schema = next(fact for fact in snapshot['facts']
                  if fact['knowledge']['kind'] == 'table_schema')
    assert not schema['evidence'][0]['schema']['complete']
    assert bank.retrieval_diagnostics['omission_counts'].get('duplicate_property', 0) == 0


def test_schema_excluded_as_already_known_does_not_suppress_the_key():
    bank = ExperienceBank(max_chars=3000)
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE inventory(ref_id TEXT PRIMARY KEY, title TEXT)')
        remember(bank, [receipt(db, 'PRAGMA table_info(inventory)', 1)])
    schema = next(fact['knowledge'] for fact in bank.to_dict()['facts']
                  if fact['knowledge']['kind'] == 'table_schema')
    snapshot = bank.snapshot(RetrievalIntent('Inspect inventory product representations.', '',
                                            known_properties=(schema,)), 'current')
    assert not any(fact['knowledge']['kind'] == 'table_schema' for fact in snapshot['facts'])
    assert any(fact['knowledge']['kind'] == 'declared_relation' for fact in snapshot['facts'])
