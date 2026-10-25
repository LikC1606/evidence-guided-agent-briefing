"""New SQL risks reuse public structure without losing the queried time field."""

import json
import sqlite3

from egab import EGAB
from scripts.database_assistance import prepare_turn
from scripts.database_evidence import annotate_receipt
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, prompt_request, reply


DESCRIPTION = (
    '\n\nYou have access to a SQLite database that contains three separate product '
    'datasets covering different categories. Each dataset has its own set of tables.'
)


def receipt(db, sql):
    """Format only results from this disposable, synthetic database."""
    cursor = db.execute(sql)
    names = [column[0] for column in cursor.description]
    rows = [' | '.join('NULL' if value is None else str(value) for value in row)
            for row in cursor.fetchall()]
    return {
        'action': {'action': 'QUERY', 'content': sql},
        'observation': ('Query result:\n\n' + ' | '.join(names) + '\n'
                        + '+'.join('-' * len(name) for name in names) + '\n'
                        + '\n'.join(rows)),
    }


def historical_source(value):
    return {**annotate_receipt(value['action'], value['observation']), **value,
            'stage': 'current', 'status': 'current', 'source': 'historical_experience'}


def property_decisions(request):
    marker = 'PROPERTY DECISIONS (derived locators; inspect their public sources before using them):\n'
    return json.JSONDecoder().raw_decode(request.split(marker, 1)[1])[0]


def test_queried_review_time_survives_unrelated_product_and_price_decisions():
    task = ('How many office product reviews were posted in 2026 for products priced '
            'strictly between $30 and $90?' + DESCRIPTION)
    with sqlite3.connect(':memory:') as db:
        db.executescript(
            'CREATE TABLE review_stream(id INTEGER PRIMARY KEY, ref_id TEXT, ts INTEGER);'
            "INSERT INTO review_stream VALUES (1,'A',1767225600000);"
        )
        history = historical_source(receipt(db, 'PRAGMA table_info(review_stream)'))
        observations = []
        # These successful partial samples create more unrelated discovery
        # decisions than fit in the consultation's small displayed selection.
        for table in ('catalog_beta', 'catalog_gamma', 'catalog_delta'):
            db.execute(f'CREATE TABLE {table}(ttl TEXT, main_cat TEXT, prc REAL)')
            db.execute(f'INSERT INTO {table} VALUES (?, ?, ?)', ('Cable', 'Computers', 45.0))
            observations.append(receipt(db, f'SELECT ttl, main_cat, prc FROM {table} LIMIT 2'))
        observations.append(receipt(db, 'SELECT COUNT(*) FROM review_stream WHERE ts > 0'))

        prepared = prepare_turn(
            task, 'Help interpret this measurement.', receipts=observations,
            sources={'Q0:O1': history}, new_historical_ids=set(), new_receipt_ids={'O4'},
            context={'queries_remaining': 4}, automatic=True,
        )

        assert prepared['gap'] is not None
        decisions = property_decisions(prepared['request'])
        temporal = next(item for item in decisions
                        if item['decision'] == 'time_representation'
                        and item['table'] == 'review_stream')
        assert temporal['columns'] == ['ts']
        assert temporal['source_ids'] == ['Q0:O1']
        assert 'Q0:O1' in prepared['gap']['source_ids']
        assert 'raw' in prepared['gap']['objective'].casefold()
        assert 'encoding' in prepared['gap']['problem'].casefold()
        assert observations[-1]['observation'].rstrip().endswith('1')


def test_new_scope_error_can_brief_once_after_both_schemas_were_discussed():
    model = Model(
        reply('The two complete schemas are observed; their link meaning is still unverified.',
              ['Q0:O1', 'Q0:O2']),
        reply('The catalog has no id, so the bare inner id can read feedback_log.id. '
              'Suggested query: SELECT ref_id, enabled FROM catalog_entries LIMIT 2;',
              ['Q0:O1', 'Q0:O2']),
    )
    egab = EGAB(model, experience=True)
    with sqlite3.connect(':memory:') as db:
        db.executescript(
            'CREATE TABLE catalog_entries(ref_id TEXT PRIMARY KEY, enabled INTEGER);'
            'CREATE TABLE feedback_log(id INTEGER PRIMARY KEY, ref_id TEXT);'
            "INSERT INTO catalog_entries VALUES ('A',1),('B',0);"
            "INSERT INTO feedback_log VALUES (1,'A'),(2,'B');"
        )
        with egab.start('Inspect the observed structures.', environment_id='clbench-database',
                        environment='current') as earlier:
            observe_sql(earlier, db, 'PRAGMA table_info(catalog_entries)')
            observe_sql(earlier, db, 'PRAGMA table_info(feedback_log)')

        task = 'Count matching records from feedback_log and catalog_entries.'
        with egab.start(task, environment_id='clbench-database', environment='current') as session:
            discussed = session.chat('Discuss both complete schemas without assuming a relationship.')
            assert discussed.status == 'ok'
            assert set(discussed.sources) == {'Q0:O1', 'Q0:O2'}
            assert session.observation_count == 0

            sql = ('SELECT r.id FROM feedback_log r WHERE r.ref_id IN '
                   '(SELECT id FROM catalog_entries WHERE enabled=1)')
            # The tiny fixture proves this real SQLite name-resolution shape;
            # the public timeout below simulates a host failure, not its runtime.
            assert any('CORRELATED LIST SUBQUERY' in row[3]
                       for row in db.execute('EXPLAIN QUERY PLAN ' + sql))
            session.observe(action={'action': 'QUERY', 'content': sql},
                            observation='Query result:\n\nERROR: query exceeded 10s timeout')
            observed = list(session.public_receipts)

            result = session.brief()
            assert result is not None and result.status == 'ok'
            assert result.cost['model_calls'] == 1
            request = prompt_request(model, 1)
            assert 'KNOWN OBSTACLE (error)' in request
            assert 'query exceeded 10s timeout' in request
            assert 'implicit correlated subquery' in request
            assert '`feedback_log.id`' in request
            assert 'Q0:O1' in request and 'Q0:O2' in request
            assert 'REPLY FOCUS:' in request
            assert 'latest executed result' in request
            assert session.public_receipts == observed and session.observation_count == 1
            assert session.brief() is None
            assert len(model.requests) == 2

            # Reusing structure for this specific diagnosis must not make every
            # later missing-column error eligible for another automatic request.
            observe_sql(session, db, 'SELECT absent_column FROM catalog_entries')
            assert session.brief() is None
            assert len(model.requests) == 2 and session.observation_count == 2


def test_old_schemas_without_a_fresh_scope_error_do_not_restart_automatic_help():
    with sqlite3.connect(':memory:') as db:
        db.executescript(
            'CREATE TABLE catalog_entries(ref_id TEXT PRIMARY KEY, enabled INTEGER);'
            'CREATE TABLE feedback_log(id INTEGER PRIMARY KEY, ref_id TEXT);'
        )
        sources = {
            'Q0:O1': historical_source(receipt(db, 'PRAGMA table_info(catalog_entries)')),
            'Q0:O2': historical_source(receipt(db, 'PRAGMA table_info(feedback_log)')),
        }
        observations = [{
            'action': {'action': 'QUERY', 'content':
                       'SELECT r.id FROM feedback_log r WHERE r.ref_id IN '
                       '(SELECT id FROM catalog_entries WHERE enabled=1)'},
            'observation': 'Query result:\n\nERROR: query exceeded 10s timeout',
        }]
        prepared = prepare_turn(
            'Count matching records from feedback_log and catalog_entries.', 'Help.',
            receipts=observations, sources=sources, new_historical_ids=set(),
            new_receipt_ids=set(), automatic=True,
        )
        assert prepared['gap'] is None
