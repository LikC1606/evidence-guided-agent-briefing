"""Review schema and marker counts cannot identify a separate product dataset."""

import sqlite3

import pytest

from egab import EGAB
from scripts.database_assistance import prepare_turn
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, prompt_request, reply
from tests.test_database_dataset_investigation import DESCRIPTION
from tests.test_database_query_focus import historical_source, receipt


TASK = ('For verified electronics reviews, how much longer on average in characters are '
        '1-star review bodies than 5-star review bodies? Only count non-empty body text. '
        'Round to 1 decimal place.' + DESCRIPTION)
CATALOG = "SELECT name FROM sqlite_master WHERE type='table';"
REVIEW_SCHEMA = 'PRAGMA table_info(feedback_n7);'
MARKERS = 'SELECT vrf,COUNT(*) FROM feedback_n7 GROUP BY vrf;'
DISCOVERY = 'PRAGMA table_info("stock_n2");'


@pytest.fixture
def database():
    with sqlite3.connect(':memory:') as db:
        db.executescript(
            'CREATE TABLE feedback_n7(id INTEGER PRIMARY KEY,item_id TEXT,ref_id TEXT,'
            'ttl TEXT,body TEXT,rtg REAL,vrf INTEGER);'
            "INSERT INTO feedback_n7 VALUES (1,'A','B','Great','Works well',5,1);"
            'CREATE TABLE stock_n2(ref_id TEXT PRIMARY KEY,ttl TEXT,main_cat TEXT,prc REAL);'
            "INSERT INTO stock_n2 VALUES ('A','USB cable','Computers',10);"
        )
        yield db


@pytest.mark.parametrize('marker_observed', [False, True])
def test_schema_and_verification_counts_keep_dataset_applicability_open(database, marker_observed):
    observations = [receipt(database, REVIEW_SCHEMA)]
    if marker_observed:
        observations.append(receipt(database, MARKERS))
    prepared = prepare_turn(
        TASK, 'Help.', receipts=observations,
        sources={'Q0:O1': historical_source(receipt(database, CATALOG))}, automatic=True,
        new_receipt_ids={f'O{len(observations)}'}, new_historical_ids=set(),
        context={'queries_remaining': 11},
    )
    gap = prepared['gap']
    assert gap['decision'] == 'dataset_representation'
    assert 'verification-marker distribution do not identify' in gap['objective']
    assert DISCOVERY in gap['objective']
    assert 'numeric suffix establish neither' in gap['objective']
    assert prepared['budget'] == {'queries_remaining': 11}
    assert prepared['historical_source_ids'] == ['Q0:O1']
    assert 'stock_n2' in prepared['brief_support']['target_tables']
    decision = prepared['property_decisions'][0]
    assert decision['record_kind'] == 'review' and decision['state'] == 'structure_unobserved'
    assert not gap.get('dataset_observation')
    assert not decision.get('semantically_verified')


def test_known_product_structure_supplies_product_titles_without_pairing_suffixes(database):
    prepared = prepare_turn(
        TASK, 'Help.', receipts=[receipt(database, 'PRAGMA table_info(stock_n2);'),
                                receipt(database, REVIEW_SCHEMA)], sources={},
        automatic=True, new_receipt_ids={'O2'}, new_historical_ids=set(),
    )
    gap = prepared['gap']
    assert gap['decision'] == 'dataset_representation'
    assert gap['dataset_observation'] == {'table': 'stock_n2', 'columns': ['ttl', 'main_cat']}
    assert 'A supported product-group role does not establish' in gap['objective']
    assert 'actual product relation' in gap['objective']
    assert 'O1' in gap['source_ids']


def test_review_titles_do_not_become_product_category_evidence(database):
    prepared = prepare_turn(
        TASK, 'Help.', receipts=[receipt(database, REVIEW_SCHEMA),
                                receipt(database, 'SELECT ttl,body FROM feedback_n7 LIMIT 5;')],
        sources={'Q0:O1': historical_source(receipt(database, CATALOG))},
        automatic=True, new_receipt_ids={'O2'}, new_historical_ids=set(),
    )
    decision = prepared['property_decisions'][0]
    assert decision['state'] == 'structure_unobserved'
    assert decision['discovery_commands'] == [DISCOVERY]
    assert 'Review titles are not representative product titles' in decision['objective']
    assert 'Representative product titles are already observed' not in decision['objective']


def test_without_catalog_the_review_excerpt_is_bounded_and_remains_a_hint(database):
    prepared = prepare_turn(TASK, 'Help.', receipts=[receipt(database, REVIEW_SCHEMA)], sources={})
    gap = prepared['gap']
    decision = prepared['property_decisions'][0]
    query = decision['discovery_commands'][0]
    assert 'substr("body",1,160) AS review_excerpt' in query and query.endswith('LIMIT 5;')
    assert database.execute(query).fetchall() == [(1, 'A', 'B', 'Great', 'Works well')]
    assert 'discovery hints only' in gap['objective']
    assert 'Keep dataset identity a hypothesis' in gap['objective']


def test_dataset_discovery_uses_existing_cursor_and_never_executes_advice(database):
    model = Model(reply('Suggested query: ' + DISCOVERY, ['Q0:O1', 'O1']),
                  reply('Suggested query: ' + DISCOVERY, ['Q0:O1', 'O2']))
    history = {'Q0:O1': historical_source(receipt(database, CATALOG))}
    with EGAB(model).start(TASK, environment_id='clbench-database', historical_evidence=history) as session:
        observe_sql(session, database, REVIEW_SCHEMA)
        executed = []
        database.set_trace_callback(executed.append)
        result = session.brief()
        assert result.status == 'ok' and DISCOVERY in result.message
        assert result.cost['model_calls'] == 1 and executed == []
        assert session.observation_count == 1 and session.brief() is None
        observe_sql(session, database, MARKERS)
        result = session.brief()
        assert result.status == 'ok' and DISCOVERY in result.message
        assert result.cost['model_calls'] == 1 and session.observation_count == 2
        assert 'verification-marker distribution do not identify' in prompt_request(model, 1)
        assert session.brief() is None


def test_zero_budget_removes_observation_requirement(database):
    prepared = prepare_turn(TASK, 'Help.', receipts=[receipt(database, REVIEW_SCHEMA)], sources={},
                            context={'queries_remaining': 0})
    assert not prepared['gap'].get('dataset_observation')
    assert prepared['gap']['objective'].startswith('Explain this gap using existing public evidence only.')


def test_generic_database_tasks_do_not_assume_separate_datasets(database):
    prepared = prepare_turn('Count verified electronics reviews.', 'Help.',
                            receipts=[receipt(database, REVIEW_SCHEMA)], sources={})
    assert all(item['decision'] != 'dataset_representation' for item in prepared['property_decisions'])
    assert prepared['gap']['decision'] == 'verification_encoding'
