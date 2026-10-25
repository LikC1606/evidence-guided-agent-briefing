"""Current complete product structures locate original title bodies under 8K."""

from copy import deepcopy
import json
import sqlite3

import pytest

from egab import CollaborationConfig
from scripts.collaboration_domain import DatabaseEvidenceAdapter
from scripts.collaboration_evidence import historical_sources
from scripts.database_evidence import annotate_receipt
from scripts.experience_memory import ExperienceBank, RetrievalIntent
from tests.test_database_probe_memory import receipt
from tests.test_experience_memory import receipt as schema_receipt


TASK = 'How many office product reviews in 2022 concern products priced between 20 and 200?'
TITLES = {'cobalt': 'Q0:O2', 'quartz': 'Q0:O4'}


@pytest.fixture
def history():
    with sqlite3.connect(':memory:') as db:
        bank = ExperienceBank(max_chars=8000)
        public = []
        for table in TITLES:
            db.execute(f'CREATE TABLE {table}(ttl TEXT, main_cat TEXT, prc INTEGER, prc_usd REAL)')
            db.executemany(f'INSERT INTO {table} VALUES (?, ?, ?, ?)',
                           [(f'{table}-{index}-' + 'X' * 225, None, 12000 + index, 120.0 + index)
                            for index in range(10)])
            for sql in (f'PRAGMA table_info({table})',
                        f'SELECT ttl, main_cat, prc, prc_usd FROM {table} LIMIT 10'):
                public.append(receipt(db, sql, len(public) + 1))
        for sql in (
            'SELECT COUNT(*), COUNT(prc), COUNT(prc_usd) FROM quartz',
            'SELECT SUM(prc IS NOT NULL AND prc_usd IS NULL), '
            'SUM(prc_usd IS NOT NULL AND prc IS NULL), '
            'MIN(CAST(prc AS REAL)/NULLIF(prc_usd,0)), '
            'MAX(CAST(prc AS REAL)/NULLIF(prc_usd,0)) FROM quartz',
        ):
            public.append(receipt(db, sql, len(public) + 1))
        bank.observe_receipts(public, question_index=0, stage='current')
        db.execute('CREATE TABLE testimony(ttl TEXT, body TEXT, rating REAL, item_id TEXT, ts INTEGER)')
        yield db, bank, public


def adapter(bank):
    return DatabaseEvidenceAdapter(experience=True, config=CollaborationConfig(), bank=bank)


def current_schema(db, table, index=1):
    return {**receipt(db, f'PRAGMA table_info({table})', index),
            'evidence_id': f'Q1:O{index}', 'question_index': 1}


@pytest.mark.parametrize('last_table', ['cobalt', 'quartz', 'testimony'])
def test_two_observed_product_structures_keep_both_original_titles_under_pressure(history, last_table):
    db, bank, public = history
    receipts = [current_schema(db, 'cobalt'), current_schema(db, 'quartz', 2)]
    candidate = {'action': 'QUERY', 'content': f'PRAGMA table_info({last_table})'}
    snapshot = adapter(bank).prepare_experience(TASK, 'Help advance the task.', candidate,
                                               receipts, 'current')
    sources = historical_sources(snapshot)
    assert set(TITLES.values()) <= sources.keys()
    assert len(json.dumps(snapshot, sort_keys=True)) <= 8000
    # A title per table gets its opportunity before the latest table's count
    # and scale diagnostics. Keeping those first previously excluded cobalt.
    assert not {'Q0:O5', 'Q0:O6'} & sources.keys()
    full = {item['evidence_id']: item for item in public}
    facts = {fact['evidence_ids'][0]: fact for fact in snapshot['facts']}
    for evidence_id in TITLES.values():
        source, original, fact = sources[evidence_id], full[evidence_id], facts[evidence_id]
        assert source['action'] == original['action']
        assert source['observation'] == original['observation']
        assert not source['truncated']
        assert source['sql_fingerprint'] == annotate_receipt(
            original['action'], original['observation'])['sql_fingerprint']
        assert source['knowledge'] == annotate_receipt(original['action'], original['observation'])['knowledge']
        assert source['stage'] == 'current' and source['status'] == 'current'
        assert source['question_index'] == 0 and source['semantically_verified'] is False
        assert source['property_verification'] == fact['property_verification']
        assert fact['property_verification']['evidence_ids'] == [evidence_id]
        assert fact['source'] == 'host_extraction' and fact['evidence_backed']
        assert not fact['semantically_verified']
        # Full probe meaning remains once under Q, without duplicate M prose.
        assert 'claim' not in sources[fact['id']]
        assert source['knowledge'][0]['columns'] == ['ttl', 'main_cat', 'prc', 'prc_usd']


def test_earlier_observed_structure_survives_more_than_three_later_receipts(history):
    db, bank, _ = history
    receipts = [current_schema(db, 'cobalt'), current_schema(db, 'quartz', 2)]
    for index in range(3, 7):
        receipts.append(current_schema(db, 'testimony', index))
    snapshot = adapter(bank).prepare_experience(TASK, 'Help.', None, receipts, 'current')
    assert set(TITLES.values()) <= historical_sources(snapshot).keys()
    assert len(json.dumps(snapshot)) <= 8000


def test_recent_receipts_can_locate_titles_without_precomputed_known_properties(history):
    db, bank, _ = history
    recent = (current_schema(db, 'cobalt'), current_schema(db, 'quartz', 2))
    snapshot = bank.snapshot(RetrievalIntent(TASK, 'Help.', recent_observations=recent), 'current')
    assert set(TITLES.values()) <= historical_sources(snapshot).keys()
    assert len(json.dumps(snapshot)) <= 8000


@pytest.mark.parametrize('variant', ['failed', 'empty', 'partial', 'terminal', 'task_words_only'])
def test_unsuccessful_or_incomplete_structure_does_not_reserve_a_title(history, variant):
    db, bank, _ = history
    current = current_schema(db, 'cobalt')
    full_schema = annotate_receipt(current['action'], current['observation'])['knowledge'][0]
    if variant == 'failed':
        current['observation'] = 'Query result:\n\nERROR: no such table: cobalt'
        current.update(outcome='success', knowledge=[full_schema], schema=full_schema)
    elif variant == 'empty':
        current['observation'] = 'Query result:\n\n(no results)'
    elif variant == 'partial':
        current = schema_receipt(1, table='cobalt', columns=(('ttl', 'TEXT'), ('prc', 'REAL')) +
                                 tuple((f'opaque_{index}', 'TEXT') for index in range(33)))
        assert not annotate_receipt(current['action'], current['observation'])['schema']['complete']
    elif variant == 'terminal':
        current['instance_complete'] = True
    else:
        current = None
    # Limit retrieval slots after populating history, without retiring facts.
    # A valid current structure would put its title first; otherwise the
    # existing named-schema fallback retains the actually observed structure.
    bank.max_facts = 1
    candidate = {'action': 'QUERY', 'content': 'PRAGMA table_info(cobalt)'}
    snapshot = adapter(bank).prepare_experience(
        TASK + ' The cobalt dataset is office products.', 'Help.', candidate,
        [current] if current else [], 'current')
    assert TITLES['cobalt'] not in historical_sources(snapshot)
    assert snapshot['facts'][0]['knowledge']['kind'] == 'table_schema'


def test_review_title_alone_does_not_receive_product_title_reservation(history):
    db, bank, _ = history
    db.execute("INSERT INTO testimony VALUES ('Review heading', 'Review body', 5, 'X', 123)")
    values = [receipt(db, 'PRAGMA table_info(testimony)', 7),
              receipt(db, 'SELECT ttl, body, rating FROM testimony LIMIT 5', 8)]
    bank.observe_receipts(values, question_index=0, stage='current')
    known = annotate_receipt(values[0]['action'], values[0]['observation'])['knowledge']
    # No product descriptors/category/price accompanies this ttl, so the
    # named product schema retains its normal priority over a review heading.
    bank.max_facts = 1
    intent = RetrievalIntent(TASK, 'Help.', {'action': 'QUERY', 'content': 'PRAGMA table_info(cobalt)'},
                             known_properties=tuple(known))
    snapshot = bank.snapshot(intent, 'current')
    assert 'Q0:O8' not in historical_sources(snapshot)
    assert snapshot['facts'][0]['knowledge']['kind'] == 'table_schema'


def test_price_only_filtered_and_terminal_samples_do_not_replace_original_title(history):
    db, bank, _ = history
    values = [receipt(db, 'SELECT prc, prc_usd FROM cobalt LIMIT 10', 7),
              receipt(db, 'SELECT ttl, prc FROM cobalt WHERE prc > 0 LIMIT 10', 8),
              receipt(db, 'SELECT ttl, prc FROM cobalt LIMIT 10', 9, instance_complete=True)]
    bank.observe_receipts(values, question_index=0, stage='current')
    snapshot = adapter(bank).prepare_experience(TASK, 'Help.', None,
                                               [current_schema(db, 'cobalt')], 'current')
    sources = historical_sources(snapshot)
    assert TITLES['cobalt'] in sources
    assert not {'Q0:O8', 'Q0:O9'} & sources.keys()
    first = snapshot['facts'][0]
    assert first['evidence_ids'] == [TITLES['cobalt']]


def test_current_structure_never_reactivates_old_stage_title_rows(history):
    db, bank, _ = history
    receipts = [current_schema(db, 'cobalt'), current_schema(db, 'quartz', 2)]
    snapshot = adapter(bank).prepare_experience(TASK, 'Help.', None, receipts, 'after_migration')
    assert snapshot['facts'] == []
    assert len(snapshot['stale_facts']) <= 2
    assert len(json.dumps(snapshot)) <= 8000
    for fact in snapshot['stale_facts']:
        assert fact['stage'] == 'current' and fact['status'] == 'stale'
        assert not fact['semantically_verified']
    for source in historical_sources(snapshot).values():
        assert source['status'] == 'stale' and source['stage'] == 'current'


def test_title_compaction_leaves_original_bank_evidence_detached(history):
    db, bank, public = history
    original = deepcopy(bank.to_dict())
    snapshot = adapter(bank).prepare_experience(TASK, 'Help.', None,
        [current_schema(db, 'cobalt'), current_schema(db, 'quartz', 2)], 'current')
    snapshot['facts'][0]['evidence'][0]['observation'] = 'changed'
    assert bank.to_dict() == original
    assert public[3]['observation'] in json.dumps(original).replace('\\n', '\n')
