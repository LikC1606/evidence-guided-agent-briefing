"""An executed NULL conversion counterexample reaches the collaborator."""

import sqlite3

from egab import EGAB
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, prompt_request, reply


def test_new_wrong_time_count_reuses_comparison_to_request_a_correction_once():
    comparison = ('SELECT datetime(ts,\'unixepoch\') AS candidate_a, '
                  'datetime(ts/1000.0,\'unixepoch\') AS candidate_b FROM feedback LIMIT 2')
    wrong = "SELECT COUNT(*) FROM feedback WHERE strftime('%Y',datetime(ts,'unixepoch'))='2024'"
    corrected = "SELECT COUNT(*) FROM feedback WHERE strftime('%Y',datetime(ts/1000.0,'unixepoch'))='2024'"
    model = Model(
        reply('The sample has NULL in one conversion and a date in the other; this does not certify every row.', ['O1', 'O2']),
        reply('The count uses a conversion that returned NULL on the actual sample. '
              'Suggested query: ' + corrected + ';', ['O2', 'O3']),
    )
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE feedback(ts INTEGER)')
        db.execute('INSERT INTO feedback VALUES (1704067200000)')
        assert db.execute(wrong).fetchone() == (0,)
        assert db.execute(corrected).fetchone() == (1,)
        with EGAB(model).start('How many reviews were posted in 2024?', environment_id='clbench-database') as session:
            observe_sql(session, db, 'PRAGMA table_info(feedback)')
            observe_sql(session, db, comparison)
            assert session.chat('Discuss the two actual conversion outputs.').status == 'ok'
            observe_sql(session, db, wrong)
            result = session.brief()
            assert result is not None and result.status == 'ok'
            request = prompt_request(model, 1)
            assert 'KNOWN OBSTACLE (task_statistic_gap)' in request
            assert 'NULL' in request and 'O2' in request and 'O3' in request
            assert 'REPLY FOCUS:' in request
            assert corrected in result.message
            assert session.observation_count == 3 and session.brief() is None
    assert len(model.requests) == 2
