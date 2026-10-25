"""Only unfiltered raw format diagnostics survive into the next consultation."""

import json
import sqlite3

import pytest

from egab import CollaborationConfig
from scripts.collaboration_domain import DatabaseEvidenceAdapter
from scripts.collaboration_evidence import historical_sources
from scripts.database_evidence import annotate_receipt
from scripts.experience_memory import ExperienceBank, RetrievalIntent
from tests.test_database_probe_memory import receipt


PROFILE = ('SELECT typeof(ts) AS type, length(CAST(ts AS TEXT)) AS length, '
           'COUNT(*), MIN(ts), MAX(ts) FROM feedback GROUP BY type, length')


@pytest.fixture
def database():
    with sqlite3.connect(':memory:') as db:
        db.executescript('CREATE TABLE feedback(id INTEGER PRIMARY KEY, ts, other_value, ttl TEXT, body TEXT);')
        values = (1640995200000, 1651363200000, 999499485000000,
                  1640995200, '2022-01-01', '2022-05-01 00:00:00', None)
        db.executemany('INSERT INTO feedback(ts, other_value, ttl, body) VALUES (?, ?, ?, ?)',
                       [(value, 1, 'Review title', 'Review text') for value in values])
        yield db


@pytest.mark.parametrize('sql', [
    PROFILE,
    ('SELECT typeof(ts), length(CAST(ts AS TEXT)), COUNT(*), MIN(ts), MAX(ts) '
     'FROM feedback GROUP BY typeof(ts), length(CAST(ts AS TEXT));'),
    ('SELECT typeof(ts) AS storage, length(ts) AS width, MIN(ts), MAX(ts), COUNT(*) '
     'FROM feedback GROUP BY width, storage;'),
    ('SELECT typeof(feedback.ts), length(CAST(feedback.ts AS TEXT)), COUNT(*), '
     'MIN(feedback.ts), MAX(feedback.ts) FROM feedback '
     'GROUP BY typeof(feedback.ts), length(CAST(feedback.ts AS TEXT));'),
])
def test_raw_format_profiles_preserve_mixed_storage_and_large_values(database, sql):
    public = receipt(database, sql)
    projection = annotate_receipt(public['action'], public['observation'])
    probe, = projection['knowledge']
    assert probe['kind'] == 'public_probe' and probe['purpose'] == 'raw_format_profile'
    assert probe['table'] == 'feedback' and probe['columns'] == ['ts']
    assert not {'unit', 'epoch', 'encoding', 'dataset'} & probe.keys()
    bank = ExperienceBank(max_chars=8000)
    added = bank.observe_receipts([public], question_index=0, stage='current')['added']
    assert len(added) == 1
    evidence = added[0]['evidence'][0]
    assert evidence['action'] == public['action'] and evidence['observation'] == public['observation']
    assert '999499485000000' in evidence['observation'] and 'NULL' in evidence['observation']
    assert 'No timestamp unit or epoch is inferred' in added[0]['claim']
    assert added[0]['semantically_verified'] is False


@pytest.mark.parametrize('sql', [
    'SELECT MIN(ts), MAX(ts) FROM feedback',
    'SELECT typeof(ts), length(ts), COUNT(*) FROM feedback GROUP BY typeof(ts), length(ts)',
    "SELECT strftime('%Y',ts/1000.0,'unixepoch'), COUNT(*) FROM feedback GROUP BY 1",
    PROFILE.replace('FROM feedback', 'FROM feedback WHERE ts IS NOT NULL'),
    PROFILE + ' HAVING COUNT(*) > 1',
    PROFILE + ' LIMIT 10',
    PROFILE + ' ORDER BY type, length',
    PROFILE.replace('GROUP BY type, length', 'GROUP BY type'),
    PROFILE.replace('GROUP BY type, length', 'GROUP BY type, length, id'),
    PROFILE.replace('COUNT(*)', 'COUNT(DISTINCT ts)'),
    PROFILE.replace('MIN(ts)', 'MIN(ts / 1000.0)'),
    PROFILE.replace('MAX(ts)', 'MAX(other_value)'),
    PROFILE.replace('typeof(ts)', 'typeof(other_value)'),
    PROFILE.replace('length(CAST(ts AS TEXT))', "length(strftime('%Y',ts/1000.0,'unixepoch'))"),
    ('SELECT typeof(ts), length(ts), COUNT(*), MIN(ts), MAX(ts) FROM feedback '
     'GROUP BY typeof(ts), length(CAST(ts AS TEXT))'),
    PROFILE.replace('FROM feedback', 'FROM feedback JOIN (SELECT 1) ON 1'),
    PROFILE.replace('FROM feedback', 'FROM (SELECT * FROM feedback) AS feedback'),
])
def test_task_aggregates_filters_and_other_groupings_are_not_reusable_profiles(database, sql):
    public = receipt(database, sql)
    assert not annotate_receipt(public['action'], public['observation'])['knowledge']
    bank = ExperienceBank()
    assert bank.observe_receipts([public], question_index=0, stage='current')['added_count'] == 0


def test_format_groups_remain_bounded_instead_of_retaining_a_wide_value_domain(database):
    database.execute('DELETE FROM feedback')
    database.executemany('INSERT INTO feedback(ts) VALUES (?)', [('X' * length,) for length in range(1, 18)])
    public = receipt(database, PROFILE)
    assert not annotate_receipt(public['action'], public['observation'])['knowledge']


def test_memory_snapshot_and_automatic_preparation_reuse_the_original_profile(database):
    bank = ExperienceBank(max_chars=8000)
    schema = receipt(database, 'PRAGMA table_info(feedback)', 1)
    profile = receipt(database, PROFILE, 2)
    bank.observe_receipts([schema, profile], question_index=0, stage='current')
    # Later wide product samples compete for the same production memory budget.
    for index in range(3):
        table = f'inventory_{index}'
        database.execute(f'CREATE TABLE {table}(title TEXT, price REAL)')
        database.executemany(f'INSERT INTO {table} VALUES (?, ?)',
                             [('Product description ' + str(index) + 'X' * 250, value) for value in range(10)])
        bank.observe_receipts([
            receipt(database, f'PRAGMA table_info({table})', 3 + 2 * index),
            receipt(database, f'SELECT title, price FROM {table} LIMIT 10', 4 + 2 * index),
        ], question_index=0, stage='current')
    intent = RetrievalIntent('How many office product reviews were posted in calendar year 2022 '
                             'for products priced strictly between $20 and $200?', 'Help.',
                             recent_observations=(schema,))
    snapshot = bank.snapshot(intent, 'current')
    assert len(json.dumps(snapshot, sort_keys=True)) <= 8000
    assert bank.retrieval_diagnostics['omission_counts']['char_budget'] > 0
    sources = historical_sources(snapshot)
    source = sources['Q0:O2']
    assert source['action'] == profile['action'] and source['observation'] == profile['observation']
    assert source['semantically_verified'] is False
    adapter = DatabaseEvidenceAdapter(experience=True, config=CollaborationConfig(), bank=bank)
    prepared = adapter.prepare_turn(
        intent.task, intent.question, receipts=[schema], sources=sources, automatic=True,
        new_historical_ids=set(sources), context={'queries_remaining': 14},
    )
    assert 'Q0:O2' in prepared['historical_source_ids']
    decision = next(item for item in prepared['property_decisions']
                    if item['decision'] == 'time_representation')
    assert decision['state'] == 'observed_values_available' and 'Q0:O2' in decision['source_ids']
    assert prepared['gap']['decision'] == 'time_representation'
    assert 'Actual raw time values are already observed' in prepared['request']
    assert 'dataset_observation' not in prepared['gap']


def test_old_stage_and_terminal_profiles_cannot_become_current_time_evidence(database):
    schema, profile = receipt(database, 'PRAGMA table_info(feedback)', 1), receipt(database, PROFILE, 2)
    bank = ExperienceBank(max_chars=8000)
    terminal = {**profile, 'instance_complete': True}
    assert bank.observe_receipts([terminal], question_index=0, stage='current')['added_count'] == 0
    bank.observe_receipts([schema, profile], question_index=0, stage='current')
    sources = historical_sources(bank.snapshot(RetrievalIntent('feedback dates', 'Help.'), 'after'))
    assert sources['Q0:O2']['status'] == 'stale'
    adapter = DatabaseEvidenceAdapter(experience=True, config=CollaborationConfig(), bank=bank)
    prepared = adapter.prepare_turn('How many reviews were posted in 2022?', 'Help.',
                                    receipts=[schema], sources=sources, automatic=True)
    decision = next(item for item in prepared['property_decisions']
                    if item['decision'] == 'time_representation')
    assert decision['state'] == 'encoding_unobserved'
    assert 'Q0:O2' not in prepared['historical_source_ids']
