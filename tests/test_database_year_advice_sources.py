"""Historical dependencies travel with year-coverage suggestions through EGAB."""

import json
import re
import sqlite3

import pytest

from egab import EGAB
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, prompt_request, reply


TASK = ('How many instrument brands have reviews in each of the years 2019, 2020, and 2021? '
        'Infer the review year from the fields actually populated on each review.')
SAMPLE = ('SELECT a.product_id, a.attr_key, a.attr_val, r.review_year, r.posted_at '
          'FROM attributes a JOIN reviews r ON a.product_id=r.product_id '
          "WHERE a.attr_key='Brand' LIMIT 5")


@pytest.fixture
def database():
    with sqlite3.connect(':memory:') as connection:
        connection.executescript(
            'CREATE TABLE attributes(product_id TEXT, attr_key TEXT, attr_val TEXT);'
            'CREATE TABLE reviews(product_id TEXT, review_year INTEGER, posted_at TEXT);'
            "INSERT INTO attributes VALUES ('a','Brand','Maker'),('b','Brand Name','Other');"
            "INSERT INTO reviews VALUES ('a',2019,NULL),('b',NULL,'2020-01-02');")
        yield connection


def remember_attributes(egab, database):
    with egab.start('Inspect attribute structure and keys.', environment_id='clbench-database',
                    environment='current', question_index=0) as earlier:
        observe_sql(earlier, database, 'PRAGMA table_info(attributes)')
        observe_sql(earlier, database,
                    "SELECT DISTINCT attr_key FROM attributes WHERE attr_key LIKE '%brand%'")


@pytest.mark.parametrize('cited, missing', [
    ([], ['Q0:O1', 'Q0:O2']),
    (['O1'], ['Q0:O1', 'Q0:O2']),
    (['Q0:O1'], ['Q0:O2']),
    (['Q0:O2'], ['Q0:O1']),
])
def test_historical_schema_and_key_dependencies_require_their_sources(database, cited, missing):
    def repair(messages):
        feedback = json.loads(messages[-1]['content'])['observation']['error']
        assert 'historical structure or attribute-key observations' in feedback
        assert all(source_id in feedback for source_id in missing)
        return reply('Brand and per-review time values remain unobserved. Suggested query: ' + SAMPLE + ';',
                     ['Q0:O1', 'Q0:O2', 'O1'])

    model = Model(reply('Suggested query: ' + SAMPLE + ';', cited), repair)
    egab = EGAB(model, experience=True)
    remember_attributes(egab, database)
    with egab.start(TASK, environment_id='clbench-database', environment='current',
                    question_index=1) as session:
        observe_sql(session, database, 'PRAGMA table_info(reviews)')
        result = session.brief()
        assert result.status == 'ok' and result.cost['model_calls'] == 2
        assert session.report()['requests'] == 1 and session.observation_count == 1
        assert result.sources == ['Q0:O1', 'Q0:O2', 'O1']
        bodies = {source['evidence_id']: source for source in result.delivered_evidence}
        assert bodies['Q0:O1']['schema']['table'] == 'attributes'
        assert bodies['Q0:O2']['knowledge'][0]['values'] == ['Brand', 'Brand Name']
        assert bodies['Q0:O2']['knowledge'][0]['complete'] is False


def test_memory_index_citations_deliver_the_same_historical_bodies(database):
    def cite_indexes(messages):
        text = messages[1]['content']
        ids = [match[1] for match in re.finditer(
            r'^\[(M\d+)\] Historical source:\n([^\n]+)', text, re.MULTILINE)
            if any(source in json.loads(match[2]).get('evidence_ids', [])
                   for source in ('Q0:O1', 'Q0:O2'))]
        assert len(ids) == 2
        return reply('Suggested query: ' + SAMPLE + ';', ids)

    model = Model(cite_indexes)
    egab = EGAB(model, experience=True)
    remember_attributes(egab, database)
    with egab.start(TASK, environment_id='clbench-database', environment='current',
                    question_index=1) as session:
        observe_sql(session, database, 'PRAGMA table_info(reviews)')
        result = session.brief()
        assert result.status == 'ok' and result.cost['model_calls'] == 1
        assert {'Q0:O1', 'Q0:O2'} <= {source['evidence_id'] for source in result.delivered_evidence}


@pytest.mark.parametrize('sql', [
    'PRAGMA table_info(attributes)',
    'SELECT * FROM attributes LIMIT 5',
    'SELECT brand, review_year FROM new_review_feed LIMIT 5',
])
def test_new_discoveries_can_remain_uncited(database, sql):
    model = Model(reply('Suggested query: ' + sql + ';'))
    egab = EGAB(model, experience=True)
    remember_attributes(egab, database)
    with egab.start(TASK, environment_id='clbench-database', environment='current',
                    question_index=1) as session:
        observe_sql(session, database, 'PRAGMA table_info(reviews)')
        result = session.brief()
        assert result.status == 'ok' and result.sources == result.delivered_evidence == []
        assert session.model_calls == 1 and session.observation_count == 1


@pytest.mark.parametrize('structure', [
    'PRAGMA table_info(attributes)',
    'SELECT product_id, attr_key, attr_val FROM attributes LIMIT 5',
])
def test_current_equivalent_observations_need_no_historical_citations(database, structure):
    model = Model(reply('Suggested query: ' + SAMPLE + ';'))
    egab = EGAB(model, experience=True)
    remember_attributes(egab, database)
    with egab.start(TASK, environment_id='clbench-database', environment='current',
                    question_index=1) as session:
        observe_sql(session, database, 'PRAGMA table_info(reviews)')
        observe_sql(session, database, structure)
        observe_sql(session, database,
                    "SELECT DISTINCT attr_key FROM attributes WHERE attr_key LIKE '%brand%'")
        result = session.chat('What observation would establish the entity and populated time fields?')
        assert result.status == 'ok' and result.sources == []
        assert session.model_calls == 1 and session.observation_count == 3


def test_statistic_correction_has_one_consistent_reply_order(database):
    model = Model(reply('This counts reviews in any year, so each-year coverage remains unresolved. '
                        'Suggested query: ' + SAMPLE + ';', ['Q0:O1', 'Q0:O2', 'O1']))
    egab = EGAB(model, experience=True)
    remember_attributes(egab, database)
    with egab.start(TASK, environment_id='clbench-database', environment='current',
                    question_index=1) as session:
        observe_sql(session, database, 'PRAGMA table_info(reviews)')
        observe_sql(session, database,
                    'SELECT COUNT(DISTINCT product_id) FROM reviews WHERE review_year IN (2019,2020,2021)')
        result = session.brief()
        assert result.status == 'ok'
        request = prompt_request(model)
        assert 'Start your message with the concrete correction' in request
        assert 'Then give one exact Suggested query:' in request
        assert 'must begin Suggested query:' not in request
        assert 'Lead with Suggested query:' not in request
