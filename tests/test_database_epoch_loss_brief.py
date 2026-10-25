"""A public raw-range counterexample reaches the actual collaboration seam."""

import sqlite3

from egab import EGAB
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, prompt_request, reply


def test_future_count_reuses_the_observed_raw_range_to_request_repair_once():
    profile = 'SELECT MIN(ts), MAX(ts) FROM feedback'
    wrong = "SELECT COUNT(*) FROM feedback WHERE datetime(ts/1000.0,'unixepoch') >= '2042-01-01'"
    corrected = ("SELECT COUNT(*) FROM feedback WHERE ts >= "
                 "CAST(strftime('%s','2042-01-01') AS INTEGER)*1000")
    model = Model(reply('The observed range includes values this conversion discards as NULL. '
                        'Suggested query: ' + corrected + ';', ['O2', 'O3']))
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE feedback(ts INTEGER)')
        db.executemany('INSERT INTO feedback VALUES (?)', [(1704067200000,), (999499485000000,)])
        assert db.execute(wrong).fetchone() == (0,)
        assert db.execute(corrected).fetchone() == (1,)
        with EGAB(model).start('How many reviews have timestamps corresponding to dates in '
                               'the year 2042 or later?', environment_id='clbench-database') as session:
            observe_sql(session, db, 'PRAGMA table_info(feedback)')
            observe_sql(session, db, profile)
            observe_sql(session, db, wrong)
            result = session.brief(context={'queries_remaining': 12})
            assert result is not None and result.status == 'ok'
            request = prompt_request(model)
            assert 'KNOWN OBSTACLE (task_statistic_gap)' in request
            assert 'supported calendar' in request and 'O2' in request and 'O3' in request
            assert 'REPLY FOCUS:' in request and corrected in result.message
            assert session.observation_count == 3 and session.brief() is None
    assert len(model.requests) == 1
