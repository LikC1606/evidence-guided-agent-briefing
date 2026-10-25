"""Dataset interpretation uses one neutral, explicitly projected consultation."""

from copy import deepcopy
import json
import sqlite3

import pytest

from egab import EGAB
from scripts.benchmark_database import DatabaseSession
from scripts.database_assistance import prepare_turn, unsupported_mapping
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, reply
from tests.test_database_query_focus import historical_source, receipt


DESCRIPTION = ('\n\nYou have access to a SQLite database with three separate product datasets '
               'covering different categories: office products, electronics, and musical instruments. '
               'Each dataset has its own set of tables.')
TASK = 'How many electronics products priced above $51 have at least 5 reviews?' + DESCRIPTION
SCHEMA = 'PRAGMA table_info(stock_a);'
SAMPLE = 'SELECT ttl,main_cat,prc FROM stock_a LIMIT 5;'


@pytest.fixture
def database():
    with sqlite3.connect(':memory:') as db:
        db.executescript(
            'CREATE TABLE stock_a(ref_id TEXT PRIMARY KEY, ttl TEXT, main_cat TEXT, prc REAL);'
            "INSERT INTO stock_a VALUES ('A','Pencil','All Electronics',60),"
            "('B','Desk organizer','Computers',70);"
            'CREATE TABLE feedback(id INTEGER PRIMARY KEY, item_id TEXT, rtg REAL, ttl TEXT, body TEXT);'
            "INSERT INTO feedback VALUES (1,'A',2,'Great pencil','Works');"
        )
        yield db


def prepared(db, *, history=None, observations=None, context=None, fresh=None):
    return prepare_turn(TASK, 'Help with the desired result.',
        sources={'Q0:O1': historical_source(receipt(db, SAMPLE))} if history is None else history,
        receipts=[receipt(db, SCHEMA)] if observations is None else observations,
        automatic=True, new_receipt_ids={'O1'} if fresh is None else fresh,
        new_historical_ids=set(), context=context)


def test_neutral_view_delivers_only_visible_titles_and_costs_one_normal_call(database):
    model = Model(reply('Earlier electronics hypothesis.', []),
                  reply('The pencil and desk organizer support office products as a working '
                        'interpretation of this sample; unseen records remain uncertain.', ['Q0:O1']))
    original = historical_source(receipt(database, SAMPLE))
    with EGAB(model).start(TASK, environment_id='clbench-database',
            historical_evidence={'Q0:O1': original}) as session:
        assert session.chat('Remember the desired result.').status == 'ok'
        observe_sql(session, database, SCHEMA)
        before = deepcopy(session.source_registry['Q0:O1'])
        executed = []
        database.set_trace_callback(executed.append)
        result = session.brief()
        assert result.status == 'ok' and result.cost['model_calls'] == 1
        assert len(model.requests) == 2 and executed == []
        visible = json.dumps(model.requests[-1]['messages'], ensure_ascii=False)
        assert 'Pencil' in visible and 'Desk organizer' in visible
        assert 'musical instruments' in visible and 'original order' in visible
        for hidden in ('above $51', 'All Electronics', 'Computers', 'Earlier electronics hypothesis',
                       'Remember the desired result.', SAMPLE, SCHEMA, 'rtg', 'main_cat'):
            assert hidden not in visible
        delivered = result.delivered_evidence
        assert len(delivered) == 1 and delivered[0]['evidence_id'] == 'Q0:O1'
        projection = delivered[0]
        assert projection['truncated'] is True
        assert projection['projection']['kind'] == 'product_title_sample'
        assert 'Pencil' in projection['excerpt'] and 'All Electronics' not in json.dumps(projection)
        assert 'action' not in projection and 'schema' not in projection
        assert session.source_registry['Q0:O1'] == before
        assert session.public_receipts[0]['action']['content'] == SCHEMA
        assert session.brief() is None


def test_new_sample_can_be_interpreted_without_another_environment_query(database):
    value = prepared(database, history={}, observations=[receipt(database, SCHEMA), receipt(database, SAMPLE)],
                     fresh={'O2'})
    view = value['focused_evidence']
    assert list(view['sources']) == ['O2']
    assert view['sources']['O2']['source'] == 'main_observation'
    assert json.loads(view['sources']['O2']['excerpt']) == [
        {'row': 1, 'titles': ['Pencil']}, {'row': 2, 'titles': ['Desk organizer']}]


@pytest.mark.parametrize('options', [
    {'context': {'trigger': 'answer_check'}},
    {'context': {'trigger': 'query_rejection'}},
    {'fresh': set()},
])
def test_existing_obligations_or_consumed_receipt_keep_the_full_consultation(database, options):
    assert 'focused_evidence' not in prepared(database, **options)


@pytest.mark.parametrize('sql', [
    "SELECT ttl,main_cat,prc FROM stock_a WHERE main_cat='All Electronics' LIMIT 5;",
    'SELECT COUNT(*) FROM stock_a;',
    'SELECT ttl,body,rtg FROM feedback LIMIT 5;',
])
def test_filtered_aggregate_and_review_titles_do_not_create_the_neutral_view(database, sql):
    source = historical_source(receipt(database, sql))
    assert 'focused_evidence' not in prepared(database, history={'Q0:O1': source})


def test_stale_or_incomplete_sample_cannot_enter_the_view(database):
    original = historical_source(receipt(database, SAMPLE))
    for qualification in ({'status': 'stale'}, {'truncated': True}, {'instance_complete': True}):
        assert 'focused_evidence' not in prepared(database, history={'Q0:O1': {**original, **qualification}})


def test_unknown_declared_categories_do_not_get_invented_from_the_requested_target(database):
    value = prepare_turn('Find the electronics price.\n\nYou have access to a SQLite database '
        'with three separate product datasets. Each dataset has its own set of tables.', 'Help.',
        receipts=[receipt(database, SCHEMA)],
        sources={'Q0:O1': historical_source(receipt(database, SAMPLE))})
    assert 'focused_evidence' not in value


def test_explicit_question_and_candidate_keep_their_original_consultation_target(database):
    value = prepare_turn(TASK, 'Explain this missing field.',
        receipts=[receipt(database, SCHEMA)],
        sources={'Q0:O1': historical_source(receipt(database, SAMPLE))},
        candidate={'action': 'QUERY', 'content': 'SELECT missing FROM stock_a;'}, automatic=False)
    assert 'focused_evidence' not in value
    assert 'Explain this missing field.' in value['request']
    assert 'SELECT missing FROM stock_a;' in value['request']


def test_visible_projection_supports_working_role_but_not_exclusive_identity(database):
    sources = list(prepared(database)['focused_evidence']['sources'].values())
    assert unsupported_mapping('`stock_a` likely contains office products.', sources, task=TASK) is None
    assert unsupported_mapping('`stock_a` contains only office products.', sources, task=TASK)
    assert unsupported_mapping('`stock_a` likely contains office products.',
        [{**sources[0], 'status': 'stale'}], task=TASK)


def test_host_validation_uses_the_title_projection_without_rehydrating_hidden_columns(database, tmp_path):
    source = prepared(database)['focused_evidence']['sources']['Q0:O1']
    # Exercise the current-receipt branch too: it must not re-annotate a field
    # projection as though its hidden SQL and complete schema were displayed.
    visible = {'O2': {**source, 'evidence_id': 'O2', 'source': 'main_observation'}}
    host = DatabaseSession(None, {'memory_max_facts': 48, 'memory_max_chars': 8000},
                           'egab_no_experience', 0, tmp_path)
    host.current = {'question_index': 0}
    visible['O2']['stage'] = host.stage
    options = dict(task=TASK, question='Interpret the sample.', sources=visible, context={}, prior_replies=[])
    assert host.validate_advice({'message': '`stock_a` likely contains office products.',
                                 'sources': ['O2']}, **options) is None
    assert host.validate_advice({'message': '`stock_a` contains only office products.',
                                'sources': ['O2']}, **options)
    assert 'All Electronics' not in json.dumps(visible)
