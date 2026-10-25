"""Only bounded public exploration survives the next database question."""

import json
import sqlite3

import pytest

from egab import EGAB
from scripts.database_evidence import annotate_receipt
from scripts.experience_memory import ExperienceBank
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql


DESCRIPTION = ('\n\nYou have access to a SQLite database that contains three separate '
               'product datasets. Each dataset has its own set of tables.')
SAMPLE = 'SELECT title, main_category, price_raw, price_display FROM inventory LIMIT 10;'
COVERAGE = ('SELECT COUNT(*) AS total_rows, COUNT(price_raw) AS raw_present, '
            'COUNT(price_display) AS display_present FROM inventory;')
RELATIONSHIP = (
    'SELECT SUM(price_raw IS NOT NULL AND price_display IS NULL) AS missing, '
    'SUM(price_display IS NOT NULL AND price_raw IS NULL) AS reverse_missing, '
    'MIN(CAST(price_raw AS REAL)/NULLIF(price_display,0)) AS scale_min, '
    'MAX(CAST(price_raw AS REAL)/NULLIF(price_display,0)) AS scale_max FROM inventory;'
)


@pytest.fixture
def database():
    with sqlite3.connect(':memory:') as db:
        db.executescript(
            'CREATE TABLE inventory(title TEXT, main_category TEXT, price_raw INTEGER, price_display REAL);'
            "INSERT INTO inventory VALUES ('USB cable','Computers',1000,10.0),"
            "('Wireless headphones','Headphones',3000,NULL),('Laptop adapter','Computers',10000,100.0);"
            'CREATE TABLE review_log(review_id INTEGER, ref_id TEXT, ts INTEGER);'
            "INSERT INTO review_log VALUES (1,'A',1640995200000),(2,'B',1651363200000);"
        )
        yield db


def receipt(db, sql, index=1, **extra):
    cursor = db.execute(sql)
    names = [column[0] for column in cursor.description]
    rows = [' | '.join('NULL' if value is None else str(value) for value in row)
            for row in cursor.fetchall()]
    return {
        'evidence_id': f'Q0:O{index}', 'question_index': 0, 'stage': 'current',
        'action': {'action': 'QUERY', 'content': sql},
        'observation': ('Query result:\n\n' + ' | '.join(names) + '\n'
                        + '+'.join('-' * len(name) for name in names) + '\n' + '\n'.join(rows)),
        **extra,
    }


def decisions(request):
    marker = 'PROPERTY DECISIONS (derived locators; inspect their public sources before using them):\n'
    return json.JSONDecoder().raw_decode(request.split(marker, 1)[1])[0]


def refresh(session, question, sql):
    candidate = {'action': 'QUERY', 'content': sql}
    session._refresh_experience(question, candidate)
    return session.domain.prepare_turn(
        session.task, question, receipts=session.public_receipts,
        sources=session.historical_evidence, candidate=candidate,
        context={'queries_remaining': 15},
    )


def test_next_question_reads_original_product_probes_and_reuses_price_decisions(database):
    model = Model()
    egab = EGAB(model, experience=True)
    with egab.start('Inspect product representations.', environment_id='clbench-database',
                    environment='current') as first:
        observe_sql(first, database, 'PRAGMA table_info(inventory)')
        sample = observe_sql(first, database, SAMPLE)
        coverage = observe_sql(first, database, COVERAGE)
        relationship = observe_sql(first, database, RELATIONSHIP)
    assert first.experience_extraction['added_count'] == 4

    with egab.start('What is the median price of electronics products in dollars?' + DESCRIPTION,
                    environment_id='clbench-database', environment='current') as second:
        prepared = refresh(second, 'Reuse observed product prices and their coverage.', SAMPLE)
        read = second.tools['read_public_evidence']
        for identifier, sql, original in (
            ('Q0:O2', SAMPLE, sample), ('Q0:O3', COVERAGE, coverage),
            ('Q0:O4', RELATIONSHIP, relationship),
        ):
            value = read.execute({'evidence_id': identifier})
            assert not value['truncated']
            source = value['source']
            assert source['action'] == {'action': 'QUERY', 'content': sql}
            assert source['observation'] == original
            assert source['source'] == 'historical_experience'
            assert source['semantically_verified'] is False
        properties = decisions(prepared['request'])
        dataset = next(item for item in properties if item['decision'] == 'dataset_representation')
        price = next(item for item in properties if item['decision'] == 'price_representation')
        assert dataset['state'] == price['state'] == 'observed_values_available'
        assert 'Q0:O2' in dataset['source_ids']
        assert {'Q0:O2', 'Q0:O3', 'Q0:O4'} <= set(price['source_ids'])
        assert price['coverage_counts'] == {'price_raw': 3, 'price_display': 2}
        assert second.public_receipts == []
    assert model.requests == []  # No new SQL or model call is needed for recall.


def test_next_question_reuses_raw_time_sample_without_certifying_an_epoch(database):
    model = Model()
    egab = EGAB(model, experience=True)
    with egab.start('Inspect review records.', environment_id='clbench-database',
                    environment='current') as first:
        observe_sql(first, database, 'PRAGMA table_info(review_log)')
        original = observe_sql(first, database, 'SELECT ref_id, ts FROM review_log LIMIT 5')
    with egab.start('How many reviews were posted in 2022?', environment_id='clbench-database',
                    environment='current') as second:
        prepared = refresh(second, 'What review time evidence is already observed?',
                           'SELECT ref_id, ts FROM review_log LIMIT 5')
        source = second.tools['read_public_evidence'].execute({'evidence_id': 'Q0:O2'})['source']
        assert source['observation'] == original
        time = next(item for item in decisions(prepared['request'])
                    if item['decision'] == 'time_representation')
        assert time['state'] == 'observed_values_available'
        assert time['source_ids'] == ['Q0:O1', 'Q0:O2']
        fact = next(item for item in egab.experience.to_dict()['facts']
                    if item['knowledge']['kind'] == 'public_probe')
        assert 'epoch' not in fact['knowledge'] and 'unit' not in fact['knowledge']
        assert not fact['semantically_verified']
    assert model.requests == []


@pytest.mark.parametrize('operator', ['!=', '<>'])
def test_relationship_probe_may_add_nonzero_missingness_counts(database, operator):
    sql = RELATIONSHIP.replace('SELECT ', (
        f'SELECT SUM(price_raw {operator} 0 AND price_display IS NULL) AS eligible_missing, '
        f'SUM(price_display {operator} 0 AND price_raw IS NULL) AS reverse_eligible_missing, '
    ), 1)
    value = receipt(database, sql)
    bank = ExperienceBank()
    added = bank.observe_receipts([value], question_index=0, stage='current')['added']
    assert len(added) == 1
    assert added[0]['knowledge']['purpose'] == 'numeric_relationship'
    assert added[0]['evidence'][0]['observation'] == value['observation']
    assert added[0]['evidence'][0]['action']['content'] == sql


@pytest.mark.parametrize('sql', [
    'SELECT AVG(price_raw) FROM inventory',
    'SELECT MIN(price_raw), MAX(price_raw) FROM inventory',
    'SELECT COUNT(*) FROM inventory',
    'SELECT COUNT(*), COUNT(price_raw), COUNT(price_display) FROM inventory WHERE price_raw>0',
    'SELECT COUNT(*), COUNT(price_raw) FROM inventory',
    'WITH ranked AS (SELECT price_raw, ROW_NUMBER() OVER (ORDER BY price_raw) AS rn, '
    'COUNT(*) OVER () AS n FROM inventory) SELECT AVG(price_raw) FROM ranked WHERE rn IN ((n+1)/2,(n+2)/2)',
    'SELECT title, price_raw FROM inventory',
    'SELECT title, price_raw FROM inventory LIMIT 11',
    'SELECT title, price_raw FROM inventory WHERE price_raw>0 LIMIT 5',
    'SELECT title, price_raw FROM inventory ORDER BY price_raw DESC LIMIT 1',
    'SELECT title, price_raw FROM inventory WHERE main_category=\'Computers\' LIMIT 5',
    'SELECT title, price_raw FROM (SELECT * FROM inventory) LIMIT 5',
    'SELECT title, price_raw FROM inventory JOIN review_log ON 1=1 LIMIT 5',
    'SELECT price_raw FROM inventory LIMIT 5',
    'SELECT SUM(price_raw IS NOT NULL AND price_display IS NULL), '
    'MIN(price_raw/NULLIF(price_display,0)), MAX(price_raw/NULLIF(price_display,0)) FROM inventory',
    'SELECT SUM(price_raw!=0 AND price_display IS NULL), '
    'SUM(price_display!=0 AND price_raw IS NULL), MIN(price_raw/NULLIF(price_display,0)), '
    'MAX(price_raw/NULLIF(price_display,0)) FROM inventory',
])
def test_ordinary_answers_and_task_filtered_queries_are_not_retained(database, sql):
    value = receipt(database, sql)
    assert not annotate_receipt(value['action'], value['observation'])['knowledge']
    bank = ExperienceBank()
    assert bank.observe_receipts([value], question_index=0, stage='current')['added_count'] == 0
    assert bank.to_dict()['facts'] == []


def test_probe_extraction_is_idempotent_and_ignores_forged_or_terminal_fields(database):
    bank = ExperienceBank()
    value = receipt(database, SAMPLE, private_answer='DO_NOT_RETAIN')
    value['action']['private_metadata'] = 'DO_NOT_RETAIN'
    assert bank.observe_receipts([value], question_index=0, stage='current')['added_count'] == 1
    assert bank.observe_receipts([value], question_index=0, stage='current')['added_count'] == 0
    assert 'DO_NOT_RETAIN' not in json.dumps(bank.to_dict())
    evidence = bank.to_dict()['facts'][0]['evidence'][0]
    assert set(evidence['action']) == {'action', 'content'}
    terminal = receipt(database, COVERAGE, 2, instance_complete=True)
    assert bank.observe_receipts([terminal], question_index=0, stage='current')['added_count'] == 0
    ordinary = receipt(database, 'SELECT AVG(price_raw) FROM inventory', 3,
                       knowledge=[{'kind': 'public_probe', 'purpose': 'column_coverage'}])
    assert bank.observe_receipts([ordinary], question_index=0, stage='current')['added_count'] == 0


def test_migration_leaves_probes_stale_and_out_of_current_decisions(database):
    egab = EGAB(Model(), experience=True)
    with egab.start('Inspect product prices.', environment_id='clbench-database',
                    environment='before') as first:
        observe_sql(first, database, 'PRAGMA table_info(inventory)')
        observe_sql(first, database, SAMPLE)
        observe_sql(first, database, COVERAGE)
    with egab.start('What is the median price in inventory?', environment_id='clbench-database',
                    environment='after') as second:
        prepared = refresh(second, 'Inspect inventory after migration.', SAMPLE)
        assert second.experience_snapshot['facts'] == []
        assert all(fact['status'] == 'stale' for fact in second.experience_snapshot['stale_facts'])
        assert 'PROPERTY DECISIONS' not in prepared['request']


def test_probe_bodies_obey_snapshot_budget_and_capacity(database):
    bank = ExperienceBank(max_facts=2, max_chars=1600)
    values = [receipt(database, sql, index) for index, sql in enumerate(
        ('PRAGMA table_info(inventory)', SAMPLE, COVERAGE, RELATIONSHIP), 1)]
    bank.observe_receipts(values, question_index=0, stage='current')
    assert bank.to_dict()['live_count'] == 2
    snapshot = bank.snapshot('inventory product price', 'current')
    assert len(json.dumps(snapshot, allow_nan=False, sort_keys=True)) <= 1600
    assert bank.retrieval_diagnostics['capacity_retired_count'] == 2
    assert bank.retrieval_diagnostics['omission_counts']['char_budget'] >= 1


def test_probe_limits_bound_public_bodies_and_preserve_nullable_values(database):
    ordinary = receipt(database, SAMPLE)
    assert 'NULL' in ordinary['observation']
    assert annotate_receipt(ordinary['action'], ordinary['observation'])['knowledge'][0]['purpose'] == 'row_sample'
    database.execute('UPDATE inventory SET title=?', ('X' * 301,))
    wide = receipt(database, SAMPLE)
    assert annotate_receipt(wide['action'], wide['observation'])['knowledge'] == []


def test_later_price_only_sample_does_not_displace_title_and_category_evidence(database):
    bank = ExperienceBank(max_chars=6500)
    sqls = ('PRAGMA table_info(inventory)', SAMPLE, COVERAGE, RELATIONSHIP,
            'SELECT price_raw, price_display FROM inventory LIMIT 3')
    bank.observe_receipts([receipt(database, sql, index) for index, sql in enumerate(sqls, 1)],
                          question_index=0, stage='current')
    snapshot = bank.snapshot('inventory product prices', 'current')
    probes = [fact for fact in snapshot['facts'] if fact['knowledge']['kind'] == 'public_probe']
    assert probes[0]['knowledge']['columns'] == ['title', 'main_category', 'price_raw', 'price_display']
    assert probes[0]['evidence'][0]['action']['content'] == SAMPLE
    assert len(json.dumps(snapshot, sort_keys=True)) <= 6500


def test_smaller_later_sample_does_not_replace_observed_rows(database):
    bank = ExperienceBank()
    values = [receipt(database, 'PRAGMA table_info(inventory)'), receipt(database, SAMPLE, 2),
              receipt(database, SAMPLE.replace('LIMIT 10', 'LIMIT 1'), 3)]
    bank.observe_receipts(values, question_index=0, stage='current')
    original = bank.to_dict()['facts'][1]
    assert original['status'] == 'current'
    assert original['knowledge']['observed_row_count'] == 3
    snapshot = bank.snapshot('inventory prices', 'current')
    assert snapshot['facts'][1]['evidence'][0]['evidence_id'] == 'Q0:O2'
