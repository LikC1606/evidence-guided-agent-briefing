"""Source-bound property reuse through sessions, not a model-quality estimate."""

import json
import sqlite3

import pytest
from scripts.database_assistance import _property_decisions

from egab import EGAB
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, prompt_request, prompt_target, reply


TASK = ('Compare average review text length between reviews missing a text verification '
        'label and reviews that have one. Ignore reviews with no body text.')


def decisions(model, turn=0):
    request = prompt_request(model, turn)
    return json.JSONDecoder().raw_decode(request.split('PROPERTY DECISIONS ', 1)[1].split('\n', 1)[1])[0]


def source(egab, database):
    session = egab.start('Inspect the public review-label encoding.', environment_id='clbench-database', environment='old')
    observe_sql(session, database, 'PRAGMA table_info(feedback)')
    observe_sql(session, database, 'SELECT DISTINCT verified_status FROM feedback')
    assert session.model_calls == 0
    session.close()


def database():
    connection = sqlite3.connect(':memory:')
    connection.executescript("CREATE TABLE feedback(body TEXT, vrf INTEGER, verified_status TEXT);"
                             "INSERT INTO feedback VALUES ('abc',1,'verified'),('longer text',0,NULL);")
    return connection


def test_public_label_property_is_retrieved_and_used_without_rediscovery_in_a_later_task():
    model = Model(reply('The cited text label has an observed missing state; numeric purchase flags remain a separate property.',
                        ['Q0:O1', 'Q0:O2']))
    egab = EGAB(model, experience=True)
    with database() as connection:
        source(egab, connection)
    assert model.requests == []
    session = egab.start(TASK, environment_id='clbench-database', environment='old')
    result = session.chat('What is already known about the requested groups?', context={'queries_remaining': 8})
    assert result.status == 'ok' and session.observation_count == 0
    target = next(item for item in decisions(model) if item['decision'] == 'verification_encoding')
    assert target['table'] == 'feedback' and target['column'] == 'verified_status'
    assert target['state'] == 'observed_values_available'
    assert set(target['source_ids']) == {'Q0:O1', 'Q0:O2'}
    encoded = json.dumps(result.delivered_evidence)
    assert 'null_observed' in encoded and 'verified_status' in encoded
    assert all(item['semantically_verified'] is False for item in result.delivered_evidence)
    assert result.delivery['adoption'] == 'not_observed'
    assert session.model_calls == 1


def test_filtered_attribute_keys_reach_a_later_helper_with_exact_labels_and_scope():
    model = Model(reply('Use the observed Brand spelling when exploring the attribute feed; '
                        'Brand Name and Processor Brand remain separate observed keys.', ['Q0:O2']))
    egab = EGAB(model, experience=True)
    with sqlite3.connect(':memory:') as connection:
        connection.executescript('CREATE TABLE attributes(product_id TEXT, attr_key TEXT, attr_val TEXT);'
                                 "INSERT INTO attributes VALUES ('a','Brand','Maker'),"
                                 "('b','Brand Name','Other'),('c','Processor Brand','Chip');")
        with egab.start('Inspect attribute keys.', environment_id='clbench-database',
                        environment='current') as earlier:
            observe_sql(earlier, connection, 'PRAGMA table_info(attributes)')
            observe_sql(earlier, connection,
                        "SELECT DISTINCT attr_key FROM attributes WHERE attr_key LIKE '%brand%' LIMIT 10")
        with egab.start('How many instrument brands have reviews in each of the years 2019, 2020, and 2021?',
                        environment_id='clbench-database', environment='current') as session:
            result = session.chat('What actual entity key spellings have already been observed?')
            assert result.status == 'ok' and result.sources == ['Q0:O2']
            request = json.dumps(model.requests[0]['messages'])
            assert "Brand" in request and "Processor Brand" in request
            evidence, = result.delivered_evidence
            assert evidence['semantically_verified'] is False
            assert evidence['knowledge'][0]['filter']['pattern'] == '%brand%'
            assert evidence['knowledge'][0]['complete'] is False
            assert session.observation_count == 0
    assert len(model.requests) == 1


@pytest.mark.parametrize('next_request', ['chat', 'error'])
def test_successful_review_sample_retains_history_without_automatic_planning(next_request):
    model = Model(reply('The cited review structure is available.', ['Q0:O1']))
    egab = EGAB(model, experience=True)
    context = {'queries_remaining': 10, 'actor_calls_remaining': 20}
    with sqlite3.connect(':memory:') as connection:
        connection.executescript('CREATE TABLE fdbk_g1(item_id TEXT, ts INTEGER, body TEXT);'
                                 "INSERT INTO fdbk_g1 VALUES ('example',1640995200,'review');")
        with egab.start('Inspect the review structure.', environment_id='clbench-database',
                         environment='before') as earlier:
            observe_sql(earlier, connection, 'PRAGMA table_info(fdbk_g1)')
        with egab.start('How many musical instrument reviews have nonempty body text?',
                        environment_id='clbench-database',
                        environment='before') as session:
            assert session.brief(context=context) is None
            observe_sql(session, connection, 'SELECT * FROM fdbk_g1 LIMIT 5')
            assert session.brief(context=context) is None
            assert model.requests == [] and session.report()['requests'] == 0
            assert 'Q0:O1' in session.historical_evidence
            if next_request == 'error':
                observe_sql(session, connection, 'SELECT missing FROM fdbk_g1')
                result = session.brief(context=context)
                assert prompt_target(model)['gap']['reason'] == 'error'
                assert 'Q0:O1' in prompt_target(model)['gap']['source_ids']
            else:
                result = session.chat('Explain the limits of the observed review structure.')
            assert result is not None and result.status == 'ok'
            assert result.sources == ['Q0:O1']
            assert result.delivered_evidence[0]['evidence_id'] == 'Q0:O1'
    assert len(model.requests) == 1


def test_matching_product_label_does_not_establish_an_attribute_feed_mapping():
    model = Model(reply('The observed product labels do not identify the attribute feeds.', ['Q0:O2']))
    egab = EGAB(model, experience=True)
    with sqlite3.connect(':memory:') as connection:
        connection.executescript('CREATE TABLE items_g3(ref_id TEXT, main_cat TEXT);'
                                 "INSERT INTO items_g3 VALUES ('a','Musical Instruments'),('b','Office Products');")
        with egab.start('Inspect public product labels.', environment_id='clbench-database',
                         environment='after') as earlier:
            observe_sql(earlier, connection, 'PRAGMA table_info(items_g3)')
            observe_sql(earlier, connection, 'SELECT DISTINCT main_cat FROM items_g3')
        with egab.start('For musical instruments, what is the ratio of how many lines of product '
                        'attribute data exist in the current feed to how many exist in the older '
                        'attribute export? Round to 2 decimal places.',
                        environment_id='clbench-database', environment='after') as session:
            assert session.brief(context={'queries_remaining': 15, 'actor_calls_remaining': 24}) is None
            assert model.requests == [] and session.report()['requests'] == 0
            assert 'Q0:O2' in session.historical_evidence
            result = session.chat('What do the observed product labels establish?')
            assert result.status == 'ok' and result.sources == ['Q0:O2']
            assert result.delivered_evidence[0]['evidence_id'] == 'Q0:O2'
    assert len(model.requests) == 1


@pytest.mark.parametrize('failed_sql', ['PRAGMA table_info(products)', 'SELECT category FROM items'])
def test_attribute_row_count_uses_known_catalog_and_structure_as_its_information_goal(failed_sql):
    model = Model(reply('Inspect the unknown attribute representation. '
                        'Suggested query: SELECT * FROM product_attributes LIMIT 3;', ['Q0:O1']))
    egab = EGAB(model, experience=True)
    with sqlite3.connect(':memory:') as connection:
        connection.executescript('CREATE TABLE items(ref_id TEXT, main_cat TEXT);'
                                 "INSERT INTO items VALUES ('a','Musical Instruments');"
                                 'CREATE TABLE attrs_legacy(ref_id TEXT, attr_key TEXT, attr_val TEXT);'
                                 'CREATE TABLE product_attributes(ref_id TEXT, attribute TEXT);')
        with egab.start('Inspect public representations.', environment_id='clbench-database',
                         environment='same') as earlier:
            observe_sql(earlier, connection, "SELECT name FROM sqlite_master WHERE type='table'")
            observe_sql(earlier, connection, 'PRAGMA table_info(attrs_legacy)')
            observe_sql(earlier, connection, 'PRAGMA table_info(items)')
            observe_sql(earlier, connection, 'SELECT DISTINCT main_cat FROM items')
        with egab.start('What is the ratio of how many lines of product attribute data exist '
                        'in the current feed to how many exist in the older attribute export?',
                        environment_id='clbench-database', environment='same') as session:
            assert session.brief() is None and model.requests == []
            if failed_sql.startswith('PRAGMA'):
                assert connection.execute(failed_sql).fetchall() == []
                session.observe(action={'action': 'QUERY', 'content': failed_sql},
                                observation='Query result:\n\n(no results)')
            else:
                observe_sql(session, connection, failed_sql)
            count = session.observation_count
            result = session.brief(context={'queries_remaining': 14, 'actor_calls_remaining': 23})
            assert result.status == 'ok' and session.observation_count == count
            target = next(item for item in decisions(model) if item['decision'] == 'attribute_row_population')
            assert target['state'] == 'population_unobserved'
            candidates = {item['table']: item for item in target['candidates']}
            assert set(candidates) == {'attrs_legacy', 'product_attributes'}
            assert candidates['attrs_legacy']['state'] == 'structure_observed'
            assert candidates['attrs_legacy']['source_ids'] == ['Q0:O1', 'Q0:O2']
            assert candidates['product_attributes']['state'] == 'structure_unobserved'
            assert candidates['product_attributes']['source_ids'] == ['Q0:O1']
            obstacle = prompt_request(model).split('ADVANCE ONE DECISION IN THE ORIGINAL TASK:\n', 1)[1].split('\n', 1)[0]
            assert obstacle == target['objective']
            assert 'not products' in obstacle and 'remain unestablished' in obstacle
            assert set(prompt_target(model)['gap']['source_ids']) >= {'O1', 'Q0:O1', 'Q0:O2'}
            assert prompt_target(model)['gap']['reason'] == ('empty' if failed_sql.startswith('PRAGMA') else 'error')
            assert session.brief() is None
    assert len(model.requests) == 1


def test_fresh_attribute_catalog_triggers_row_population_investigation_without_brand_prerequisite():
    model = Model(reply('Inspect the listed attribute representation.', ['O1']))
    with sqlite3.connect(':memory:') as connection:
        connection.execute('CREATE TABLE attributes_export(ref_id TEXT, payload TEXT)')
        with EGAB(model).start('How many rows of attribute data exist?',
                               environment_id='clbench-database') as session:
            observe_sql(session, connection, "SELECT name FROM sqlite_master WHERE type='table'")
            result = session.brief(context={'queries_remaining': 14})
            assert result.status == 'ok'
            assert prompt_target(model)['gap']['reason'] == 'property_investigation'
            assert decisions(model)[0]['decision'] == 'attribute_row_population'
            assert session.observation_count == 1


@pytest.mark.parametrize('task', ['How many product reviews have attributes?', 'How many rows are in the event log?',
                                  'How many rows of products have no attribute data?',
                                  'How many product rows have attributes?'])
def test_unrelated_row_or_review_counts_do_not_become_attribute_population_goals(task):
    model = Model(reply())
    with sqlite3.connect(':memory:') as connection:
        connection.execute('CREATE TABLE attributes_export(ref_id TEXT, payload TEXT)')
        with EGAB(model).start(task, environment_id='clbench-database') as session:
            observe_sql(session, connection, "SELECT name FROM sqlite_master WHERE type='table'")
            assert session.brief() is None and model.requests == []
            assert session.chat('Explain the limits of the catalog.').status == 'ok'
            assert 'attribute_row_population' not in prompt_request(model)


def test_attribute_row_goal_uses_complete_structure_without_a_separate_catalog():
    model = Model(reply('Observe representative attribute records.', ['O1']))
    with sqlite3.connect(':memory:') as connection:
        connection.execute('CREATE TABLE attributes_export(ref_id TEXT, payload TEXT)')
        with EGAB(model).start('How many rows of attribute data exist?',
                               environment_id='clbench-database') as session:
            observe_sql(session, connection, 'PRAGMA table_info(attributes_export)')
            assert session.brief().status == 'ok'
            target = decisions(model)[0]
            assert target['decision'] == 'attribute_row_population'
            assert target['candidates'] == [{'table': 'attributes_export', 'source_ids': ['O1'],
                                            'state': 'structure_observed', 'observations': []}]


def test_two_feed_candidates_move_directly_to_count_comparison_after_category_column_error():
    model = Model(reply('Measure the two candidate table sizes without a category filter.', ['O1', 'O2', 'O3']))
    task = ('For musical instruments, what is the ratio of how many lines of product attribute data exist '
            'in the current feed to how many exist in the older attribute export? Round to 2 decimal places.')
    with sqlite3.connect(':memory:') as connection:
        connection.executescript('CREATE TABLE items_g3(ref_id TEXT, main_cat TEXT);'
                                 'CREATE TABLE attrs_g3_legacy(ref_id TEXT, attr_key TEXT, attr_val TEXT);'
                                 'CREATE TABLE product_attributes_g3(ref_id TEXT, attr_key TEXT, attr_val TEXT);')
        with EGAB(model).start(task, environment_id='clbench-database', environment='post_migration') as session:
            observe_sql(session, connection, "SELECT name FROM sqlite_master WHERE type='table'")
            observe_sql(session, connection, 'PRAGMA table_info(attrs_g3_legacy)')
            observe_sql(session, connection, 'PRAGMA table_info(product_attributes_g3)')
            observe_sql(session, connection,
                        "SELECT COUNT(*) FROM product_attributes_g3 WHERE category = 'musical_instruments'")
            assert session.brief(context={'queries_remaining': 11, 'actor_calls_remaining': 20}).status == 'ok'
            target = next(item for item in decisions(model) if item['decision'] == 'attribute_row_population')
            assert target['comparison_candidates'] == ['product_attributes_g3', 'attrs_g3_legacy']
            assert 'requested measurement, not another schema or sample lookup' in target['objective']
            assert 'whole-table COUNT(*)' in target['objective']
            assert 'rounded comparison' in target['objective']
            assert 'Do not add a category or attr_key filter' in target['objective']
            assert session.observation_count == 4


@pytest.mark.parametrize('alias', ['', ' AS n', ' n'])
def test_filtered_attribute_count_keeps_its_scope_and_repeated_query_diagnostic(alias):
    model = Model(reply('Inspect the records without the assumed category predicate.', ['O1', 'O2']),
                  reply('Reuse the zero only within its attempted scope.', ['O3']))
    with sqlite3.connect(':memory:') as connection:
        connection.executescript('CREATE TABLE attributes_export(ref_id TEXT, attr_key TEXT, attr_val TEXT);'
                                 "INSERT INTO attributes_export VALUES ('a', 'Brand', 'Example');")
        with EGAB(model).start('How many rows of attribute data exist?',
                               environment_id='clbench-database') as session:
            observe_sql(session, connection, 'PRAGMA table_info(attributes_export)')
            sql = f"SELECT COUNT(*){alias} FROM attributes_export WHERE attr_key = 'category'"
            observe_sql(session, connection, sql)
            assert session.brief().status == 'ok'
            target = decisions(model)[0]
            assert target['state'] == 'population_unverified'
            assert target['candidates'][0]['observations'] == [{'source_id': 'O2', 'scope': 'filtered_count'}]
            assert 'Even zero does not establish that the table is empty' in target['objective']
            assert 'without an assumed category predicate' in target['objective']
            assert session.brief() is None
            observe_sql(session, connection, sql)
            assert session.brief().status == 'ok'
            assert prompt_target(model, 1)['gap']['reason'] == 'repeated_query'
            assert 'one different exact public command' in prompt_request(model, 1)
            assert decisions(model, 1)[0]['candidates'][0]['observations'][-1]['source_id'] == 'O3'


@pytest.mark.parametrize('alias', ['', ' AS n', ' n'])
def test_single_attribute_count_reuses_observed_records_and_row_count_without_inventing_two_feeds(alias):
    model = Model(reply('The observed table contains one row; its dataset still needs confirmation.', ['O1', 'O2', 'O3']))
    with sqlite3.connect(':memory:') as connection:
        connection.executescript('CREATE TABLE attributes_export(ref_id TEXT, payload TEXT);'
                                 "INSERT INTO attributes_export VALUES ('a', 'example');")
        with EGAB(model).start('How many rows of attribute data exist?',
                               environment_id='clbench-database') as session:
            observe_sql(session, connection, 'PRAGMA table_info(attributes_export)')
            observe_sql(session, connection, 'SELECT * FROM attributes_export LIMIT 3')
            observe_sql(session, connection, f'SELECT COUNT(*){alias} FROM attributes_export')
            assert session.brief().status == 'ok'
            target = decisions(model)[0]
            assert target['state'] == 'population_unverified'
            assert target['candidates'][0]['observations'] == [
                {'source_id': 'O2', 'scope': 'records'}, {'source_id': 'O3', 'scope': 'table_row_count'}]
            assert 'row count for this candidate is already observed at O3; reuse it' in target['objective']
            assert 'current/older' not in target['objective']
            assert 'another feed' not in target['objective']
            assert session.brief() is None


def test_attribute_discovery_target_follows_public_task_words_and_advances_after_each_observation():
    model = Model(reply('Suggested query: PRAGMA table_info(product_attributes);', ['O1']),
                  reply('Suggested query: SELECT * FROM product_attributes LIMIT 3;', ['O2']),
                  reply('Measure candidate row counts.', ['O3']))
    with sqlite3.connect(':memory:') as connection:
        connection.executescript('CREATE TABLE attrs_other(ref_id TEXT, attr_key TEXT, attr_val TEXT);'
                                 'CREATE TABLE product_attributes(ref_id TEXT, attr_key TEXT, attr_val TEXT);'
                                 "INSERT INTO product_attributes VALUES ('a', 'Weight', '1 pound');")
        with EGAB(model).start('What is the ratio of how many lines of product attribute data exist '
                               'in the current feed to how many exist in the older export?',
                               environment_id='clbench-database') as session:
            observe_sql(session, connection, "SELECT name FROM sqlite_master WHERE type='table'")
            assert session.brief().status == 'ok'
            assert decisions(model)[0]['focus_table'] == 'product_attributes'
            assert 'unknown structure' in decisions(model)[0]['objective']
            observe_sql(session, connection, 'PRAGMA table_info(product_attributes)')
            assert session.brief().status == 'ok'
            assert decisions(model, 1)[0]['focus_table'] == 'product_attributes'
            assert 'goal is representative records' in decisions(model, 1)[0]['objective']
            assert prompt_target(model, 1)['gap']['reason'] == 'investigation_result'
            observe_sql(session, connection, 'SELECT * FROM product_attributes LIMIT 3')
            assert session.brief().status == 'ok'
            assert prompt_target(model, 2)['gap']['reason'] == 'investigation_result'
            assert 'next missing measurement is its whole-table attribute row count' in decisions(model, 2)[0]['objective']
            assert 'Continue the same information objective' not in prompt_request(model, 2)
            assert 'remain hypotheses' in decisions(model, 2)[0]['objective']
            assert 'Counting only category/ranking-key records measures a different subset' in decisions(model, 2)[0]['objective']


def test_public_dataset_description_reaches_helper_without_turn_budget_boilerplate():
    model = Model(reply('The public description identifies separate datasets, not their table names.', ['O1']))
    description = ('You have access to a SQLite database containing separate product datasets. '
                   'Each dataset has its own set of tables. Explore the schema to determine their categories.')
    task = ('How many rows of product attribute data exist?\n\n' + description
            + '\n\nYou may run up to 15 exploratory SQL queries.\n\nActions:\n QUERY or ANSWER\n\n'
              'Queries used so far this question: 0/15')
    with sqlite3.connect(':memory:') as connection:
        connection.execute('CREATE TABLE product_attributes(ref_id TEXT, payload TEXT)')
        with EGAB(model).start(task, environment_id='clbench-database') as session:
            observe_sql(session, connection, 'PRAGMA table_info(product_attributes)')
            assert session.brief(context={'queries_remaining': 14}).status == 'ok'
            request = prompt_request(model)
            assert request.count(description) == 1
            assert 'You may run up to' not in request and 'Queries used so far' not in request
            assert 'queries_remaining' in request
            assert 'statistical_grain' in request


def test_feed_comparison_prioritizes_a_legacy_hint_and_reuses_both_actual_row_counts():
    model = Model(reply('Suggested query: SELECT COUNT(*) FROM product_attributes_x;', ['O1']),
                  reply('Suggested query: SELECT COUNT(*) FROM attrs_x_legacy;', ['O1', 'O2']))
    with sqlite3.connect(':memory:') as connection:
        connection.executescript('CREATE TABLE attrs_other(payload TEXT);'
                                 'CREATE TABLE attrs_x_legacy(payload TEXT);'
                                 'CREATE TABLE product_attributes_x(payload TEXT);')
        with EGAB(model).start('What is the ratio of how many rows of product attribute data exist '
                               'in the current feed to how many exist in the older export?',
                               environment_id='clbench-database') as session:
            observe_sql(session, connection, "SELECT name FROM sqlite_master WHERE type='table'")
            assert session.brief().status == 'ok'
            first = decisions(model)[0]
            assert first['focus_table'] == 'product_attributes_x'
            assert first['comparison_candidates'] == ['product_attributes_x', 'attrs_x_legacy']
            assert 'not verified feed roles or dataset identity' in first['objective']
            observe_sql(session, connection, 'SELECT COUNT(*) FROM product_attributes_x')
            assert session.brief().status == 'ok'
            second = decisions(model, 1)[0]
            assert second['focus_table'] == 'attrs_x_legacy'
            assert 'next missing measurement is the second candidate' in second['objective']
            assert 'one SQL statement returning the second whole-table count and the requested rounded comparison' in second['objective']
            assert 'cited first operand' in second['objective']
            observe_sql(session, connection, 'SELECT COUNT(*) FROM attrs_x_legacy')
            assert session.brief() is None
            assert len(model.requests) == 2
            assert session.brief() is None


def test_union_all_row_counts_mark_both_candidate_operands_as_measured():
    model = Model(reply('The two whole-table counts and ratio can now be computed.', ['O1', 'O2', 'O3']))
    task = ('What is the ratio of how many lines of product attribute data exist in the current feed '
            'to how many exist in the older attribute export? Round to 2 decimal places.')
    with sqlite3.connect(':memory:') as connection:
        connection.executescript('CREATE TABLE product_attributes_x(payload TEXT);'
                                 'CREATE TABLE attrs_x_legacy(payload TEXT);')
        with EGAB(model).start(task, environment_id='clbench-database') as session:
            observe_sql(session, connection, "SELECT name FROM sqlite_master WHERE type='table'")
            sql = ("SELECT 'current_feed' AS feed, COUNT(*) AS row_count FROM product_attributes_x "
                   "UNION ALL SELECT 'legacy_feed' AS feed, COUNT(*) AS row_count FROM attrs_x_legacy")
            observe_sql(session, connection, sql)
            evidence = [(f'O{index}', receipt) for index, receipt in enumerate(session.public_receipts, 1)]
            target = next(item for item in _property_decisions(task, evidence)
                          if item['decision'] == 'attribute_row_population')
            candidates = {item['table']: item for item in target['candidates']}
            assert candidates['product_attributes_x']['observations'] == [{'source_id': 'O2', 'scope': 'table_row_count'}]
            assert candidates['attrs_x_legacy']['observations'] == [{'source_id': 'O2', 'scope': 'table_row_count'}]
            assert 'Both candidate table row counts are already observed' in target['objective']
            assert session.brief(context={'queries_remaining': 13}) is None
            assert session.model_calls == 0


def test_fresh_schema_after_migration_does_not_refresh_old_encoding():
    model = Model(reply('Current field structure is known, but current text label values still need an observation.', ['O1']))
    egab = EGAB(model, experience=True)
    with database() as connection:
        source(egab, connection)
        session = egab.start(TASK, environment_id='clbench-database', environment='new')
        observe_sql(session, connection, 'PRAGMA table_info(feedback)')
    result = session.brief(context={'queries_remaining': 8, 'actor_calls_remaining': 8})
    assert result is not None and result.status == 'ok'
    target = next(item for item in decisions(model) if item['decision'] == 'verification_encoding')
    assert target['state'] == 'encoding_unobserved' and target['source_ids'] == ['O1']
    assert all(item['knowledge']['kind'] != 'categorical_profile' for item in session.experience_snapshot['facts'])


def test_known_attribute_structure_advances_to_values_without_inventing_a_brand_mapping():
    model = Model(reply('Inspect actual attribute keys before interpreting brands.', ['O1', 'O2', 'O3']))
    egab = EGAB(model)
    session = egab.start('Which instrument brand has the most products?', environment_id='clbench-database')
    with sqlite3.connect(':memory:') as connection:
        connection.executescript('CREATE TABLE items(ref_id TEXT, price REAL);'
                                 'CREATE TABLE attrs(ref_id TEXT, attr_key TEXT, attr_value TEXT);')
        observe_sql(session, connection, "SELECT name FROM sqlite_master WHERE type='table'")
        observe_sql(session, connection, 'PRAGMA table_info(items)')
        observe_sql(session, connection, 'PRAGMA table_info(attrs)')
    result = session.chat('What information is still needed?')
    assert result.status == 'ok'
    target = next(item for item in decisions(model) if item['decision'] == 'attribute_representation')
    assert target['table'] == 'attrs' and target['state'] == 'structure_observed'
    assert set(target['source_ids']) == {'O1', 'O2', 'O3'}
    assert 'dataset identity and join coverage remain unresolved' in target['objective']
    assert session.observation_count == 3


def test_first_brief_uses_undiscussed_structure_before_a_successful_aggregate():
    model = Model(reply('The attribute representation is still unknown.', ['O1', 'O2']))
    session = EGAB(model).start('Which instrument brand has the most products?', environment_id='clbench-database')
    with sqlite3.connect(':memory:') as connection:
        connection.executescript('CREATE TABLE items(ref_id TEXT, price REAL);'
                                 'CREATE TABLE attrs(ref_id TEXT, attr_key TEXT, attr_value TEXT);')
        observe_sql(session, connection, "SELECT name FROM sqlite_master WHERE type='table'")
        observe_sql(session, connection, 'PRAGMA table_info(items)')
        observe_sql(session, connection, 'SELECT COUNT(*) FROM items')
        assert model.requests == []
        result = session.brief(context={'queries_remaining': 8, 'actor_calls_remaining': 8})
        assert result is not None and result.status == 'ok'
        assert prompt_target(model)['gap']['reason'] == 'property_investigation'
        assert set(prompt_target(model)['gap']['source_ids']) == {'O1', 'O2'}
        # A different successful query is new activity, but supplies no new
        # prerequisite for the already discussed unknown attribute structure.
        observe_sql(session, connection, 'SELECT COUNT(ref_id) FROM items')
        assert session.brief(context={'queries_remaining': 7, 'actor_calls_remaining': 7}) is None
    assert len(model.requests) == session.model_calls == 1


def test_repeated_known_verification_sources_do_not_hide_new_status_encoding():
    model = Model(reply('Text labels are observed.', ['O1', 'O4']),
                  reply('Observe the newly found status values.', ['O5']))
    session = EGAB(model).start('Compare verified reviews for active products.', environment_id='clbench-database')
    with sqlite3.connect(':memory:') as connection:
        connection.executescript("CREATE TABLE feedback(verified_status TEXT);"
                                 "INSERT INTO feedback VALUES ('verified'), (NULL);"
                                 'CREATE TABLE products(active_status TEXT);')
        for _ in range(3):
            observe_sql(session, connection, 'PRAGMA table_info(feedback)')
        observe_sql(session, connection, 'SELECT DISTINCT verified_status FROM feedback')
        assert session.chat('What is already observed?').status == 'ok'
        observe_sql(session, connection, 'PRAGMA table_info(products)')
        result = session.brief(context={'queries_remaining': 8, 'actor_calls_remaining': 8})
    assert result is not None and result.status == 'ok'
    assert prompt_target(model, 1)['gap']['reason'] == 'property_investigation'
    selected = decisions(model, 1)
    assert selected[0]['decision'] == 'active_status_encoding'
    assert selected[0]['source_ids'] == ['O5']
    verification = [item for item in selected if item['decision'] == 'verification_encoding']
    assert len(verification) == 1
    assert set(verification[0]['source_ids']) == {'O1', 'O2', 'O3', 'O4'}


def test_new_unresolved_object_gets_space_before_previous_unresolved_objects():
    model = Model(reply(sources=['O1']), reply(sources=['O5']))
    session = EGAB(model).start('Compare verified reviews.', environment_id='clbench-database')
    with sqlite3.connect(':memory:') as connection:
        for index in range(5):
            connection.execute(f'CREATE TABLE feedback_{index}(verified_status TEXT)')
        for index in range(4):
            observe_sql(session, connection, f'PRAGMA table_info(feedback_{index})')
        assert session.chat('What remains unknown?').status == 'ok'
        observe_sql(session, connection, 'PRAGMA table_info(feedback_4)')
        result = session.brief(context={'queries_remaining': 8, 'actor_calls_remaining': 8})
    assert result is not None and result.status == 'ok'
    assert decisions(model, 1)[0]['table'] == 'feedback_4'
    assert decisions(model, 1)[0]['source_ids'] == ['O5']
    assert prompt_target(model, 1)['gap']['source_ids'] == ['O5']


def test_new_attribute_schema_advances_to_values_even_when_prior_advice_has_multiple_commands():
    model = Model(reply('Inspect the attribute tables.', ['O1', 'O2']),
                  reply('The structure is now known; test the actual keys and dataset.', ['O3']))
    session = EGAB(model).start('What brand has the most products?', environment_id='clbench-database')
    with sqlite3.connect(':memory:') as connection:
        connection.executescript('CREATE TABLE items(ref_id TEXT);'
                                 'CREATE TABLE attrs(ref_id TEXT, attr_key TEXT, attr_val TEXT);')
        observe_sql(session, connection, "SELECT name FROM sqlite_master WHERE type='table'")
        observe_sql(session, connection, 'PRAGMA table_info(items)')
        assert session.brief().status == 'ok'
        observe_sql(session, connection, 'PRAGMA table_info(attrs)')
        result = session.brief()
    assert result is not None and result.status == 'ok'
    assert prompt_target(model, 1)['gap']['reason'] == 'property_investigation'
    objective = decisions(model, 1)[0]['objective']
    assert 'structure is already complete' in objective
    assert 'row key' in objective and 'dataset identity' in objective


def test_successful_count_ranking_is_discussed_before_being_treated_as_task_completion():
    model = Model(reply('The ranking is observed; dataset identity still needs evidence.', ['O1', 'O2']))
    session = EGAB(model).start('What brand has the most musical instrument products?', environment_id='clbench-database')
    with sqlite3.connect(':memory:') as connection:
        connection.executescript("CREATE TABLE sample(brand TEXT);INSERT INTO sample VALUES ('Example');")
        observe_sql(session, connection, 'PRAGMA table_info(sample)')
        observe_sql(session, connection, 'SELECT brand, COUNT(*) FROM sample GROUP BY brand ORDER BY COUNT(*) DESC LIMIT 1')
        result = session.brief()
    assert result is not None and result.status == 'ok'
    assert prompt_target(model)['gap']['reason'] == 'ranking_result'
    assert 'incidental matching category label' in prompt_request(model)
    assert session.brief() is None


def test_multiple_price_fields_continue_from_structure_to_values_without_switching_tables():
    sample = 'SELECT price, price_usd, price_v2, title, category FROM inventory LIMIT 2'
    profile = 'SELECT COUNT(price),COUNT(price_usd),COUNT(price_v2) FROM inventory;'
    model = Model(reply('Suggested query: ' + sample + '; Compare the candidate price representations.', ['O1']),
                  reply('Suggested query: ' + profile, ['O2']),
                  reply('The observed coverage is equal; version meanings remain unresolved.', ['O2','O3']))
    session = EGAB(model).start('How many electronics products have a list price at least 15% '
                                'higher than the positive-price mean?', environment_id='clbench-database')
    with sqlite3.connect(':memory:') as connection:
        connection.executescript('CREATE TABLE inventory(title TEXT, category TEXT, price INTEGER, '
                                 'price_usd REAL, price_v2 INTEGER);'
                                 "INSERT INTO inventory VALUES ('Device','Electronics',2500,25,2700);")
        observe_sql(session, connection, 'PRAGMA table_info(inventory)')
        assert session.brief().status == 'ok'
        target = decisions(model)[0]
        assert target['decision'] == 'price_representation'
        assert target['table'] == 'inventory' and target['state'] == 'encoding_unobserved'
        assert target['columns'] == ['price', 'price_usd', 'price_v2']
        observe_sql(session, connection, sample)
        assert session.brief().status == 'ok'
        target = decisions(model, 1)[0]
        assert target['state'] == 'population_unverified'
        assert target['source_ids'] == ['O1', 'O2']
        assert prompt_target(model, 1)['gap']['reason'] == 'investigation_result'
        observe_sql(session, connection, profile)
        assert session.brief().status == 'ok'
        observe_sql(session, connection, 'SELECT COUNT(*) FROM inventory WHERE price_v2 > 0')
        assert session.brief() is None
    assert session.model_calls == 3


def test_missing_price_alias_uses_already_known_candidate_fields():
    model = Model(reply('Compare the observed price fields on the same records.', ['O1', 'O2']))
    session = EGAB(model).start('What is the mean list price in dollars?', environment_id='clbench-database')
    with sqlite3.connect(':memory:') as connection:
        connection.execute('CREATE TABLE stock(price INTEGER, price_usd REAL)')
        observe_sql(session, connection, 'PRAGMA table_info(stock)')
        observe_sql(session, connection, 'SELECT list_price FROM stock')
    assert session.brief().status == 'ok'
    assert prompt_target(model)['gap']['reason'] == 'error'
    assert set(prompt_target(model)['gap']['source_ids']) == {'O1', 'O2'}
    assert decisions(model)[0]['columns'] == ['price', 'price_usd']


def test_price_representations_do_not_trigger_for_a_task_without_price():
    model = Model()
    session = EGAB(model).start('How many products are in the catalog?', environment_id='clbench-database')
    with sqlite3.connect(':memory:') as connection:
        connection.execute('CREATE TABLE stock(price INTEGER, price_usd REAL)')
        observe_sql(session, connection, 'PRAGMA table_info(stock)')
    assert session.brief() is None and session.model_calls == 0


def test_brand_values_continue_to_linked_review_years_and_keep_missing_time_fallback():
    sample = 'SELECT product_id, review_year, posted_at FROM reviews LIMIT 5'
    coverage = "SELECT COUNT(*) FROM (SELECT b.brand FROM brands b JOIN reviews r " \
               "ON b.product_id=r.product_id WHERE COALESCE(r.review_year, " \
               "CAST(strftime('%Y',r.posted_at) AS INTEGER)) IN (2019,2020,2021) " \
               "GROUP BY b.brand HAVING COUNT(DISTINCT COALESCE(r.review_year, " \
               "CAST(strftime('%Y',r.posted_at) AS INTEGER)))=3)"
    model = Model(reply('Suggested query: ' + sample + '; Inspect per-review populated time fields.', ['O1', 'O2']),
                  reply('Suggested query: ' + coverage.removeprefix('SELECT COUNT(*) FROM (')[:-1] + ';', ['O2']),
                  reply('Suggested query: ' + coverage + ';', ['O1', 'O2', 'O3']))
    session = EGAB(model).start('How many brands have at least one customer review in each of the '
                                'calendar years 2019, 2020, and 2021?', environment_id='clbench-database')
    with sqlite3.connect(':memory:') as connection:
        connection.executescript('CREATE TABLE brands(product_id TEXT, brand TEXT);'
                                 'CREATE TABLE reviews(product_id TEXT, review_year INTEGER, posted_at TEXT);'
                                 "INSERT INTO brands VALUES ('a','Shared'),('b','Shared'),('c','Incomplete');"
                                 "INSERT INTO reviews VALUES ('a',2019,NULL),('b',2020,NULL),"
                                 "('b',NULL,'2021-01-02'),('c',2019,NULL),('c',2020,NULL);")
        observe_sql(session, connection, 'PRAGMA table_info(reviews)')
        observe_sql(session, connection, 'SELECT product_id, brand FROM brands')
        assert session.brief().status == 'ok'
        target = decisions(model)[0]
        assert target['decision'] == 'entity_year_coverage'
        assert target['entity'] == 'brands' and target['years'] == ['2019', '2020', '2021']
        assert target['review_time_candidates'] == [
            {'table': 'reviews', 'columns': ['review_year', 'posted_at'], 'source_id': 'O1'}]
        assert set(target['source_ids']) == {'O1', 'O2'}
        assert session.brief() is None
        observe_sql(session, connection, sample)
        measurement = session.brief()
        assert measurement.status == 'ok' and measurement.cost['model_calls'] == 2
        measured = decisions(model, 1)[0]
        assert measured['review_time_observations'] == ['O3']
        assert 'JOIN the entity/product relation' in measured['objective']
        # Distinct products of Shared jointly cover all years; Incomplete
        # lacks 2021. Observe the actual entity/year measurement via the same
        # public interface, retaining reviews needing a populated-field fallback.
        assert connection.execute(coverage).fetchone() == (1,)
        observe_sql(session, connection, coverage)
        assert session.brief() is None
    assert session.model_calls == 3


def test_brand_names_compared_with_year_strings_raise_a_specific_time_gap_after_success():
    model = Model(reply('Entity names are not review years; linked review time is unresolved.', ['O1', 'O2']))
    session = EGAB(model).start('How many brands have reviews in each of the years 2019, 2020, '
                                'and 2021?', environment_id='clbench-database')
    with sqlite3.connect(':memory:') as connection:
        connection.executescript('CREATE TABLE attributes(attr_key TEXT, attr_val TEXT);'
                                 "INSERT INTO attributes VALUES ('Brand','Example');")
        observe_sql(session, connection, "SELECT attr_val FROM attributes WHERE attr_key='Brand'")
        observe_sql(session, connection, "SELECT COUNT(DISTINCT attr_val) FROM attributes WHERE "
                    "attr_key='Brand' AND attr_val IN (SELECT attr_val FROM attributes "
                    "WHERE attr_key='Review_Year' AND attr_val='2019')")
    assert session.brief().status == 'ok'
    assert prompt_target(model)['gap']['reason'] == 'task_statistic_gap'
    assert decisions(model)[0]['decision'] == 'entity_year_coverage'


def test_any_year_brand_count_prompts_coverage_correction_after_success():
    model = Model(reply('ANY requested year is not EACH year; group linked reviews by brand.', ['O1', 'O2']))
    session = EGAB(model).start('How many brands have reviews in each of the years 2019, 2020, '
                                'and 2021?', environment_id='clbench-database')
    with sqlite3.connect(':memory:') as connection:
        connection.executescript('CREATE TABLE brands(product_id TEXT, brand TEXT);'
                                 'CREATE TABLE reviews(product_id TEXT, review_year INTEGER);'
                                 "INSERT INTO brands VALUES ('a','Incomplete');"
                                 "INSERT INTO reviews VALUES ('a',2019);")
        observe_sql(session, connection, 'SELECT product_id, brand FROM brands')
        observe_sql(session, connection, 'SELECT COUNT(DISTINCT b.brand) FROM brands b '
                    'JOIN reviews r ON b.product_id=r.product_id WHERE r.review_year IN (2019,2020,2021)')
        assert session.brief().status == 'ok'
        assert prompt_target(model)['gap']['reason'] == 'task_statistic_gap'
        assert 'ANY requested year, not EACH year' in prompt_request(model)
        assert 'COUNT(DISTINCT derived_review_year) = 3' in prompt_request(model)
        assert session.brief() is None
    assert session.model_calls == 1


@pytest.mark.parametrize('first', [
    'Inspect the reviews table for populated review time fields.',
    'Suggested query: SELECT brand FROM brands;',
    'Suggested query: SELECT DISTINCT brand FROM brands LIMIT 10;',
    'Suggested query: SELECT COUNT(DISTINCT brand) FROM linked_reviews WHERE review_year IN (2019,2020,2021);',
])
def test_year_coverage_advice_correction_stays_in_the_same_request(first):
    sample = 'SELECT brand, review_year FROM linked_reviews LIMIT 5'
    model = Model(reply(first, ['O1']), reply('Suggested query: ' + sample + ';', ['O1']))
    session = EGAB(model).start('How many brands have reviews in each of the years 2019, 2020, '
                                'and 2021?', environment_id='clbench-database')
    with sqlite3.connect(':memory:') as connection:
        connection.executescript('CREATE TABLE brands(brand TEXT);'
                                 'CREATE TABLE linked_reviews(brand TEXT, review_year INTEGER);'
                                 "INSERT INTO brands VALUES ('Example');")
        observe_sql(session, connection, 'PRAGMA table_info(linked_reviews)')
        observe_sql(session, connection, 'SELECT brand FROM brands')
        result = session.brief()
        assert result.status == 'ok' and sample in result.message
        assert result.cost['model_calls'] == 2
        assert session.report()['requests'] == 1
        assert session.observation_count == 2
        # No helper-side database executor exists. Only the main agent can
        # choose to execute the corrected observation after delivery.
        observe_sql(session, connection, sample)
        assert session.observation_count == 3


def test_year_coverage_reply_can_state_specific_insufficiency_without_sql():
    model = Model(reply('The linked review time fields are unknown; the brand list alone cannot '
                        'establish each-year coverage.', ['O1']))
    session = EGAB(model).start('How many brands have reviews in each of the years 2019, 2020, '
                                'and 2021?', environment_id='clbench-database')
    with sqlite3.connect(':memory:') as connection:
        connection.executescript('CREATE TABLE brands(brand TEXT);'
                                 "INSERT INTO brands VALUES ('Example');")
        observe_sql(session, connection, 'SELECT brand FROM brands')
        assert session.brief().status == 'ok'
    assert session.model_calls == 1
