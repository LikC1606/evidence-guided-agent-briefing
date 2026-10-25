"""Observed catalogs survive a failed name guess under the same memory budget."""

import json
import sqlite3

import pytest

from scripts.collaboration_evidence import historical_sources
from scripts.collaboration_agent import CollaborationConfig
from scripts.collaboration_domain import DatabaseEvidenceAdapter
from scripts.database_assistance import catalog_problem
from scripts.experience_memory import ExperienceBank, RetrievalIntent


def receipt(db, sql, index):
    cursor = db.execute(sql)
    headers = [column[0] for column in cursor.description]
    rows = [' | '.join('NULL' if value is None else str(value) for value in row)
            for row in cursor.fetchall()]
    return {
        'evidence_id': f'Q0:O{index}', 'question_index': 0, 'stage': 'current',
        'action': {'action': 'QUERY', 'content': sql},
        'observation': ('Query result:\n\n' + ' | '.join(headers) + '\n'
                        + '+'.join('-' * len(header) for header in headers) + '\n'
                        + '\n'.join(rows)),
    }


@pytest.fixture
def bank():
    bank = ExperienceBank(max_chars=5200)
    with sqlite3.connect(':memory:') as db:
        db.executescript(
            'CREATE TABLE inventory(ref_id TEXT PRIMARY KEY, ttl TEXT, main_cat TEXT, '
            'price REAL, average_rating REAL, rating_count INTEGER, store_name TEXT, '
            'description TEXT, features TEXT, recent_average REAL);'
            'CREATE TABLE feedback_log(id INTEGER PRIMARY KEY, item_id TEXT, ref_id TEXT, '
            'rating REAL, ttl TEXT, body TEXT, ts INTEGER, verified INTEGER, helpful INTEGER);'
            'CREATE TABLE spare_inventory(ref_id TEXT);'
            'CREATE TABLE spare_feedback(id INTEGER);'
        )
        title = ('Desktop stationery organizer with adjustable document trays, pen holders, '
                 'and large storage drawers for school supplies and office accessories')
        db.executemany('INSERT INTO inventory(ref_id,ttl,main_cat,price) VALUES (?,?,?,?)',
                       [(str(index), title + str(index), 'Stationery', index + 1.0)
                        for index in range(10)])
        queries = [
            "SELECT name FROM sqlite_master WHERE type='table'",
            'PRAGMA table_info(feedback_log)',
            'PRAGMA table_info(inventory)',
            'SELECT ttl, main_cat, price FROM inventory LIMIT 10',
        ]
        public = [receipt(db, sql, index) for index, sql in enumerate(queries, 1)]
    extraction = bank.observe_receipts(public, question_index=0, stage='current')
    assert extraction['errors'] == []
    return bank


TASK = 'Compare the foreign key and non-primary identifier of low-rated product reviews.'
UNKNOWN_JOIN = (
    'SELECT r.item_id FROM feedback_log r JOIN inventory i ON r.ref_id=i.ref_id '
    'JOIN products p ON i.ref_id=p.product_id WHERE r.rating<=2'
)


@pytest.mark.parametrize('entry', ['candidate', 'failed_join', 'empty_pragma', 'empty_catalog_search'])
def test_name_discovery_keeps_complete_catalog_citable_under_a_crowded_budget(bank, entry):
    candidate = {'action': 'QUERY', 'content': UNKNOWN_JOIN}
    recent = ()
    if entry != 'candidate':
        sql, observation = {
            'failed_join': (UNKNOWN_JOIN, 'ERROR: no such table: products'),
            'empty_pragma': ('PRAGMA table_info(products)', '(no results)'),
            'empty_catalog_search': (
                "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'products%'",
                '(no results)',
            ),
        }[entry]
        candidate = None
        recent = ({'action': {'action': 'QUERY', 'content': sql},
                   'observation': 'Query result:\n' + observation},)
    adapter = DatabaseEvidenceAdapter(experience=True, config=CollaborationConfig(), bank=bank)
    snapshot = adapter.prepare_experience(TASK, '', candidate, recent, 'current')
    sources = historical_sources(snapshot)
    catalog = sources['Q0:O1']
    assert catalog['schema'] == {
        'kind': 'table_list',
        'tables': ['inventory', 'feedback_log', 'spare_inventory', 'spare_feedback'],
        'complete': True,
    }
    assert catalog['semantically_verified'] is False
    projections = [projection for source in sources.values()
                   for projection in source.get('projections', [source])]
    assert 'complete public catalog does not contain products' in catalog_problem(
        'SELECT COUNT(*) FROM products', projections)
    assert catalog_problem('SELECT COUNT(*) FROM inventory', projections) is None
    assert len(json.dumps(snapshot)) <= bank.max_chars


def test_missing_name_does_not_reactivate_an_old_stage_catalog(bank):
    snapshot = bank.snapshot(RetrievalIntent(TASK, '', {'action': 'QUERY', 'content': UNKNOWN_JOIN}),
                             'after_migration')
    assert not snapshot['facts']
    assert all(source['status'] == 'stale' for source in snapshot['stale_facts'])


def test_partial_catalog_stays_partial_during_name_discovery():
    bank = ExperienceBank(max_chars=2600)
    public = {
        'evidence_id': 'Q0:O1', 'question_index': 0,
        'action': {'action': 'QUERY', 'content':
                   "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'inventory%'"},
        'observation': 'Query result:\nname\n----\ninventory',
    }
    bank.observe_receipts([public], question_index=0, stage='current')
    snapshot = bank.snapshot(RetrievalIntent(TASK, '', {'action': 'QUERY', 'content': UNKNOWN_JOIN}),
                             'current')
    source = historical_sources(snapshot)['Q0:O1']
    assert source['schema']['complete'] is False
    assert catalog_problem('SELECT COUNT(*) FROM products', [source]) is None
