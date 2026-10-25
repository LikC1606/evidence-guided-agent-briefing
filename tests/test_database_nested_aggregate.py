"""Reject the observed invalid SQL before execution; preserve legal scopes.

The four bad statements are public nonterminal QUERYs from q03 attempt14.
SQLite data is synthetic and disposable; the host uses scripted transport only.
"""

import sqlite3
from types import SimpleNamespace

import pytest

from scripts import benchmark_database as database
from scripts.database_task_contract import assess_query, build_task_contract
from tests.test_database_brief_v11 import LedgerModel
from tests.test_database_entry_control_v10 import observe
from tests.test_database_semantic_v11 import plan


TASK = ('How many electronics products priced above $50 have at least 5 reviews '
        'and an average review rating below 3.0?')
ACTUAL_FAILED_QUERIES = [
    'SELECT SUM("prc" > 50 AND COUNT("fdbk_id") >= 5 AND AVG("rtg") < 3.0) AS count FROM "items_g2"',
    'SELECT SUM(CASE WHEN "prc" > 50 AND COUNT("fdbk_id") >= 5 AND AVG("rtg") < 3.0 THEN 1 ELSE 0 END) AS count FROM "items_g2"',
    'SELECT SUM(CASE WHEN "prc" > 50 AND COUNT(T1.ref_id) >= 5 AND AVG(T1.avg_rtg) < 3.0 THEN 1 ELSE 0 END) AS count FROM items_g2 T1',
    'SELECT SUM(CASE WHEN "prc" > 50 AND COUNT(T1.ref_id) >= 5 AND AVG(T1.avg_rtg) < 3.0 THEN 1 ELSE 0 END) AS count FROM (SELECT * FROM items_g2) T1',
]
CORRECTED = ('SELECT COUNT(*) FROM ('
             'SELECT p.ref_id FROM items_g2 p JOIN fdbk_g2 r ON r.ref_id=p.ref_id '
             'WHERE p.prc_usd > 50 GROUP BY p.ref_id '
             'HAVING COUNT(*) >= 5 AND AVG(r.rtg) < 3.0) qualifying_products')


@pytest.fixture
def db():
    with sqlite3.connect(':memory:') as connection:
        connection.executescript(
            'CREATE TABLE items_g2(ref_id TEXT PRIMARY KEY, prc REAL, prc_usd REAL, '
            'avg_rtg REAL, fdbk_id INTEGER, rtg REAL);'
            'CREATE TABLE fdbk_g2(id INTEGER PRIMARY KEY, ref_id TEXT, rtg REAL);'
            "INSERT INTO items_g2 VALUES ('A',60,60,2,101,2), ('B',70,70,4,102,4),"
            "('C',80,80,2,103,2), ('D',40,40,2,104,2);"
        )
        connection.executemany('INSERT INTO fdbk_g2(ref_id,rtg) VALUES (?,?)',
            [(key, rating) for key, rating, count in [('A', 2, 5), ('B', 4, 5),
                                                     ('C', 2, 4), ('D', 2, 5)]
             for _ in range(count)])
        yield connection


@pytest.mark.parametrize('sql', ACTUAL_FAILED_QUERIES, ids=['O8', 'O9', 'O11', 'O12'])
def test_real_failed_query_is_blocked_by_host_without_spending_sql_or_helper_budget(db, tmp_path, sql):
    with pytest.raises(sqlite3.OperationalError, match='misuse of aggregate function COUNT'):
        db.execute(sql)
    bad = {'action': 'QUERY', 'content': sql}
    good = {'action': 'QUERY', 'content': CORRECTED}
    transport = LedgerModel([bad, good])
    config = plan(query_guard_arms=['egab_experience'], helper_calls_per_question=12,
                  helper_requests_per_question=12, query_budget=15)
    host = database.DatabaseSession(transport, config, 'egab_experience', 0, tmp_path)
    question = SimpleNamespace(instance_id='synthetic-nested-aggregate', instance_index=0,
                               prompt=TASK, metadata={})
    host.start_question(question)
    # Native attempt14 has spent ten calls at O7. Only its two reserved final
    # checks remain; this structural correction needs no further helper call.
    host.collaboration.model_calls = 10

    action, _ = host.respond(question)

    assert action == good
    rejected, = host.current['proposal_rejections']
    assert rejected['action'] == bad and rejected['receipt_count'] == 0
    assert 'same SELECT expression scope' in rejected['reason']
    assert host.current['query_diagnostics'][0]['diagnostic']['blocking_issues'][0]['code'] == 'nested_aggregate_scope'
    assert host.receipts == [] and host.collaboration.observation_count == 0
    assert host.current['actions'] == [good]
    assert host.collaboration.model_calls == 10 and host.collaboration.requests == 0
    assert [call['role'] for call in transport.calls] == ['actor', 'actor']
    assert any('No QUERY was executed or spent' in item['content'] for item in host.messages)
    assert db.execute(action['content']).fetchone() == (1,)
    observe(host, action, 'Query result (1/15 queries used, 14 remaining):\nCOUNT(*)\n--------\n1')
    assert len(host.receipts) == host.collaboration.observation_count == 1
    assert host.plan['query_budget'] == 15 and host.collaboration.config.max_model_calls == 12


@pytest.mark.parametrize('sql, expected', [
    (CORRECTED, [(1,)]),
    ('SELECT SUM(n) FROM (SELECT ref_id, COUNT(*) AS n FROM fdbk_g2 GROUP BY ref_id)', [(19,)]),
    ('WITH counts AS (SELECT ref_id, COUNT(*) AS n FROM fdbk_g2 GROUP BY ref_id) '
     'SELECT SUM(n) FROM counts', [(19,)]),
    ('SELECT SUM((SELECT COUNT(*) FROM fdbk_g2 r WHERE r.ref_id=p.ref_id)) FROM items_g2 p', [(19,)]),
    ('SELECT SUM(COUNT(*)) OVER () FROM fdbk_g2 GROUP BY ref_id', [(19,)] * 4),
    ('SELECT SUM(COUNT(*)) FILTER (WHERE COUNT(*) >= 5) OVER () '
     'FROM fdbk_g2 GROUP BY ref_id', [(15,)] * 4),
    ('SELECT SUM(COUNT(*)) OVER all_groups FROM fdbk_g2 GROUP BY ref_id '
     'WINDOW all_groups AS ()', [(19,)] * 4),
    ('SELECT SUM(AVG(rtg)) OVER () FROM fdbk_g2 GROUP BY ref_id', [(10.0,)] * 4),
    ('SELECT SUM(SUM(rtg)) OVER () FROM fdbk_g2 GROUP BY ref_id', [(48.0,)] * 4),
    ("SELECT SUM(CASE WHEN 'COUNT(*)' != '' THEN prc ELSE 0 END) FROM items_g2", [(250.0,)]),
])
def test_executable_separate_scopes_and_window_aggregates_remain_available(db, sql, expected):
    assert db.execute(sql).fetchall() == expected
    diagnostic = assess_query(build_task_contract(TASK), sql, [])
    assert not any(issue['code'] == 'nested_aggregate_scope' for issue in diagnostic['blocking_issues'])


@pytest.mark.parametrize('sql', [
    'SELECT SUM(AVG(rtg)) FROM fdbk_g2',
    'SELECT SUM(SUM(rtg)) FROM fdbk_g2',
    'SELECT SUM(COUNT(*)) FILTER (WHERE rtg > 0) FROM fdbk_g2',
])
def test_other_proven_nonwindow_sum_nesting_is_rejected(db, sql):
    with pytest.raises(sqlite3.OperationalError, match='misuse of aggregate function'):
        db.execute(sql)
    diagnostic = assess_query(build_task_contract(TASK), sql, [])
    assert [issue['code'] for issue in diagnostic['blocking_issues']] == ['nested_aggregate_scope']
