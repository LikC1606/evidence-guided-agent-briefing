"""Product/review link progress must retain its unresolved price prerequisite."""

from contextlib import contextmanager
from decimal import Decimal
import json
import sqlite3

import pytest

from egab import EGAB
from scripts.database_assistance import prepare_turn
from scripts.database_investigation import proposed_observation
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, prompt_request, reply
from tests.test_database_query_focus import historical_source, receipt


TASK = ('How many office product reviews are for products priced above $20? '
        'You have access to a SQLite database with three separate product datasets. '
        'Each dataset has its own set of tables.')
SCHEMA = 'PRAGMA table_info(stock);'
REVIEW_SCHEMA = 'PRAGMA table_info(feedback);'
TITLES = 'SELECT ttl FROM stock LIMIT 5;'
SAMPLE = 'SELECT ttl,price_base,price_display FROM stock LIMIT 5;'
COVERAGE = ('SELECT COUNT(*) AS all_rows,COUNT(price_base) AS base_rows,'
            'COUNT(price_display) AS display_rows FROM stock;')
COMPARISON = (
    'SELECT r.id AS review_row_id,r.item_id AS link_1,r.ref_id AS link_2,'
    'r.ttl AS review_title,substr(r.body,1,240) AS review_excerpt,'
    'p1.ref_id AS product_key_1,p1.ttl AS product_title_1,p1.price_base AS product_price_1,'
    'p2.ref_id AS product_key_2,p2.ttl AS product_title_2,p2.price_base AS product_price_2 '
    'FROM feedback r LEFT JOIN stock p1 ON r.item_id=p1.ref_id '
    'LEFT JOIN stock p2 ON r.ref_id=p2.ref_id '
    'WHERE r.item_id IS NOT r.ref_id ORDER BY r.id LIMIT 5;')
MEASUREMENT = ('SELECT COUNT(*) FROM feedback r JOIN stock p ON r.ref_id=p.ref_id '
               'WHERE CAST(p.price_base AS REAL)/100 > 20;')
TARGETS = {'dataset_observation', 'price_structure_observation',
           'price_coverage_observation', 'price_relationship_observation'}


@contextmanager
def database(*, orphan=False, foreign_key=False, single_price=False):
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE stock(ref_id TEXT PRIMARY KEY,ttl TEXT,price_base INTEGER'
                   + ('' if single_price else ',price_display REAL') + ')')
        rows = [('A', 'Wall key rack', 1876, 18.76),
                ('B', 'Chair caster wheels', 3000, 30.0),
                ('C', 'Desk organizer', 3500, None),
                ('D', 'Unknown price', None, None)]
        db.executemany('INSERT INTO stock VALUES (' + ','.join('?' for _ in range(3 if single_price else 4))
                       + ')', [row[:3] if single_price else row for row in rows])
        db.execute('CREATE TABLE feedback(id INTEGER PRIMARY KEY,item_id TEXT,ref_id TEXT '
                   + ('REFERENCES stock(ref_id)' if foreign_key else '')
                   + ',ttl TEXT,body TEXT)')
        db.executemany('INSERT INTO feedback VALUES (?,?,?,?,?)', [
            (1, 'old-A', 'unmatched-A' if orphan else 'A', 'Sturdy rack', 'The key hooks hold our mail.'),
            (2, 'old-B', 'unmatched-B' if orphan else 'B', 'Rolls smoothly', 'These wheels fit my office chair.'),
            (3, 'old-C', 'unmatched-C' if orphan else 'C', 'Organized desk', 'The desk organizer works well.')])
        yield db


def observations(db, *, sample=True, coverage=True, foreign_key=False, comparison=True):
    commands = [SCHEMA, REVIEW_SCHEMA, TITLES]
    if sample:
        commands.append(SAMPLE)
    if coverage:
        commands.append(COVERAGE)
    if foreign_key:
        commands.append('PRAGMA foreign_key_list(feedback);')
    if comparison:
        commands.append(COMPARISON)
    return [receipt(db, sql) for sql in commands]


def prepare(values, *, sources=None, task=TASK):
    return prepare_turn(task, 'Advance this observed relationship and its original price condition.',
                        receipts=values, sources=sources or {}, automatic=True,
                        new_historical_ids=set(), new_receipt_ids={f'O{len(values)}'})


def relation(prepared):
    return next(item for item in prepared['property_decisions']
                if item['decision'] == 'product_review_relation')


@pytest.mark.parametrize('stage,state', [
    ('values', 'encoding_unobserved'),
    ('coverage', 'population_unverified'),
    ('relationship', 'relationship_unverified'),
])
def test_link_comparison_keeps_missing_price_values_coverage_and_scale_ahead_of_statistics(stage, state):
    with database() as db:
        values = observations(db, sample=stage != 'values', coverage=stage == 'relationship')
        prepared = prepare(values)
        link, gap = relation(prepared), prepared['gap']
        assert link['state'] == 'comparison_observed'
        assert link['price_observation']['state'] == state
        assert gap['decision'] == 'price_representation'
        assert 'resolve this price prerequisite' in gap['objective']
        assert 'original statistic at the reviews grain' not in gap['objective']
        assert 'O1' in link['source_ids']
        if stage == 'values':
            assert not TARGETS.intersection(gap)
            assert 'candidate fields side by side' in gap['objective']
        elif stage == 'coverage':
            assert TARGETS.intersection(gap) == {'price_coverage_observation'}
            command = proposed_observation('Suggested query: ' + gap['objective'].split('Suggested query: ')[-1])
            assert command and db.execute(command['content']).fetchone() == (4, 3, 2)
        else:
            assert TARGETS.intersection(gap) == {'price_relationship_observation'}
            query = gap['price_relationship_observation']['query']
            row = db.execute(query).fetchone()
            assert row[:4] == (1, 0, 1, 0)
            assert row[4:] == pytest.approx((100, 100))
            assert query in gap['objective']
            assert {'O4', 'O5'}.issubset(link['source_ids'])
            assert set(link['source_ids']).issubset(gap['source_ids'])


def test_fresh_whole_table_scale_resumes_relation_with_the_price_evidence_visible():
    with database() as db:
        values = observations(db)
        pending = prepare(values)
        query = pending['gap']['price_relationship_observation']['query']
        values.append(receipt(db, query))
        resumed = prepare(values)
        link, gap = relation(resumed), resumed['gap']
        assert link['state'] == 'comparison_observed' and not link.get('price_observation')
        assert gap['decision'] == 'product_review_relation'
        assert not TARGETS.intersection(gap)
        assert 'original statistic at the reviews grain' in gap['objective']
        assert 'Constant paired scales measured by whole-table MIN/MAX' in gap['objective']
        assert 'price_base' in gap['objective'] and 'price_display' in gap['objective']
        assert 'CAST(price AS REAL)' in gap['objective']
        assert 'O7' in link['source_ids'] and 'O7' in gap['source_ids']
        # This actor-selected SQL is a valid executable join shape; the test
        # neither assigns a business price field nor validates an answer.
        result = db.execute(MEASUREMENT)
        assert len(result.description) == 1 and len(result.fetchall()) == 1


def test_price_diagnostics_and_relation_survive_a_full_decision_display_with_other_tables():
    with database() as db:
        db.executescript(
            'ALTER TABLE stock ADD COLUMN status TEXT;'
            'ALTER TABLE feedback ADD COLUMN vrf TEXT;'
            "UPDATE stock SET status='state-A';"
            "UPDATE feedback SET vrf='marker-A';"
            'CREATE TABLE other_stock(ref_id TEXT PRIMARY KEY,ttl TEXT,price_base INTEGER,price_display REAL);'
            "INSERT INTO other_stock VALUES ('X','USB cable',1000,10);"
            'CREATE TABLE third_stock(ref_id TEXT PRIMARY KEY,ttl TEXT,price_base INTEGER,price_display REAL);'
            "INSERT INTO third_stock VALUES ('Y','Guitar strap',2000,20);")
        history = {f'Q0:O{i}': historical_source(receipt(db, sql))
                   for i, sql in enumerate(('PRAGMA table_info(other_stock);',
                                             'PRAGMA table_info(third_stock);'), 1)}
        values = observations(db)
        values[-1:-1] = [receipt(db, 'SELECT DISTINCT status FROM stock;'),
                        receipt(db, 'SELECT DISTINCT vrf FROM feedback;')]
        task = TASK.replace('office product reviews', 'verified office product reviews').replace(
            'for products priced', 'for active products priced')
        pending = prepare(values, sources=history, task=task)
        # Complete internal decisions are retained beyond the display limit.
        assert len(pending['property_decisions']) > 3
        query = pending['gap']['price_relationship_observation']['query']
        assert relation(pending)['price_observation']['table'] == 'stock'
        values.append(receipt(db, query))
        resumed = prepare(values, sources=history, task=task)
        link, gap = relation(resumed), resumed['gap']
        assert len(resumed['property_decisions']) > 3
        assert gap['decision'] == 'product_review_relation'
        assert 'O9' in link['source_ids'] and 'O9' in gap['source_ids']
        assert 'Constant paired scales measured by whole-table MIN/MAX' in link['objective']
        assert 'other_stock' not in link['objective'] and 'third_stock' not in link['objective']
        price = next(item for item in resumed['property_decisions']
                     if item['decision'] == 'price_representation')
        assert price['state'] == 'observed_values_available'
        assert float(Decimal(price['scale_comparisons'][0]['ratio'])) == pytest.approx(100)


def test_unmatched_product_pair_keeps_pairing_recovery_ahead_of_pending_price_scale():
    with database(orphan=True) as db:
        prepared = prepare(observations(db))
        link, gap = relation(prepared), prepared['gap']
        assert link['state'] == 'pairing_unresolved'
        assert not link.get('price_observation')
        assert gap['reason'] == 'relation_pairing_gap' and gap['decision'] == 'product_review_relation'
        assert not TARGETS.intersection(gap)
        assert 'not proof of whole-table zero coverage' in gap['objective']
        assert "SELECT name FROM sqlite_master WHERE type='table';" in gap['objective']


@pytest.mark.parametrize('comparison', [False, True])
def test_observed_declared_foreign_key_does_not_exempt_the_price_prerequisite(comparison):
    with database(foreign_key=True) as db:
        prepared = prepare(observations(db, foreign_key=True, comparison=comparison))
        link, gap = relation(prepared), prepared['gap']
        assert link['state'] == 'declared_relation_available'
        assert link['declared_relations'][0]['columns'] == ['ref_id']
        assert link['price_observation']['state'] == 'relationship_unverified'
        assert gap['decision'] == 'price_representation'
        query = gap['price_relationship_observation']['query']
        assert query in gap['objective']
        assert db.execute(query).fetchone()[4:] == pytest.approx((100.0, 100.0))


def test_single_price_schema_preserves_the_original_relationship_progress():
    with database(single_price=True) as db:
        values = observations(db, sample=False, coverage=False)
        prepared = prepare(values)
        link, gap = relation(prepared), prepared['gap']
        assert link['state'] == 'comparison_observed'
        assert 'price_observation' not in link
        assert gap['decision'] == 'product_review_relation'
        assert not TARGETS.intersection(gap)
        assert 'original statistic at the reviews grain' in gap['objective']


def test_actual_brief_delivers_the_scale_receipt_when_resuming_an_actor_selected_join():
    with database() as db:
        initial = observations(db)
        pending = prepare(initial)
        query = pending['gap']['price_relationship_observation']['query']
        model = Model(reply('Suggested query: ' + query, ['O4', 'O5', 'O6']),
                      reply('Suggested query: ' + MEASUREMENT, ['O6', 'O7']))
        with EGAB(model).start(TASK, environment_id='clbench-database') as session:
            for item in initial:
                session.observe(action=item['action'], observation=item['observation'])
            first = session.brief()
            assert first and first.status == 'ok' and query in first.message
            observe_sql(session, db, query)
            executed = []
            db.set_trace_callback(executed.append)
            second = session.brief()
            assert second and second.status == 'ok' and MEASUREMENT in second.message
            assert session.observation_count == 7 and executed == []
            assert second.cost['model_calls'] == 1 and len(model.requests) == 2
            request = prompt_request(model, 1)
            assert 'Constant paired scales measured by whole-table MIN/MAX' in request
            assert 'O7' in json.dumps(model.requests[1])
            assert session.domain._reply_context[2]['decision'] == 'product_review_relation'
