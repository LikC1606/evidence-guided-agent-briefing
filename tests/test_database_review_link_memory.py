"""Only observed, bounded candidate comparisons survive into later questions."""

import json

import pytest

from egab import CollaborationConfig, EGAB
from scripts.database_assistance import prepare_turn
from scripts.database_evidence import annotate_receipt
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, reply
from tests.test_database_query_focus import receipt
from tests.test_database_review_link_investigation import (
    COMPARISON, COUNT, TASK, database, relation, structures,
)


def comparison_query(db):
    return relation(prepare_turn(TASK, 'Compare the candidates.',
                                receipts=structures(db), sources={}))['comparison_query']


def remember(egab, db):
    with egab.start(TASK, environment_id='clbench-database', environment='before') as session:
        observe_sql(session, db, 'PRAGMA table_info(catalog_entries)')
        observe_sql(session, db, 'PRAGMA table_info(feedback_rows)')
        sql = comparison_query(db)
        body = observe_sql(session, db, sql)
        current = prepare_turn(TASK, 'Interpret the actual comparison.',
                               receipts=session.public_receipts, sources={})
        assert relation(current)['state'] == 'comparison_observed'
        assert relation(current)['comparison_source_ids'] == ['O3']
    return sql, body


def test_actor_observation_close_and_next_brief_reuse_original_body_and_sources(database):
    # Both candidate links cover every review but select different products.
    assert database.execute('SELECT COUNT(*) FROM feedback_rows WHERE item_id IN '
                            '(SELECT ref_id FROM catalog_entries)').fetchone() == (2,)
    assert database.execute('SELECT COUNT(*) FROM feedback_rows WHERE ref_id IN '
                            '(SELECT ref_id FROM catalog_entries)').fetchone() == (2,)
    model = Model(reply('The observed Pen and Notebook comparisons distinguish the two links in these '
                        'rows; the full-table relationship remains unresolved.', ['Q0:O3']))
    egab = EGAB(model, experience=True, config=CollaborationConfig(memory_max_chars=8000))
    sql, body = remember(egab, database)
    probe = next(fact for fact in egab.experience.to_dict()['facts']
                 if fact['knowledge'].get('purpose') == 'candidate_link_comparison')
    assert probe['knowledge']['table'] == 'feedback_rows'
    assert probe['knowledge']['related_tables'] == ['catalog_entries']
    assert probe['knowledge']['sample_limit'] == 5
    assert probe['knowledge']['observed_row_count'] == 2
    assert len(probe['knowledge']['values_sha256']) == 64
    assert not probe['semantically_verified']
    with egab.start(TASK, environment_id='clbench-database', environment='before') as session:
        observe_sql(session, database, COUNT)
        result = session.brief()
        assert result is not None and result.status == 'ok'
        decision = next(item for item in session.domain._reply_context[3]
                        if item['decision'] == 'product_review_relation')
        assert decision['state'] == 'comparison_observed'
        assert decision['comparison_source_ids'] == ['Q0:O3']
        assert {'Q0:O1', 'Q0:O2', 'Q0:O3'} <= set(decision['source_ids'])
        assert 'Interpret the actual comparison' in session.domain._reply_context[2]['objective']
        original = session.historical_evidence['Q0:O3']
        assert original['action'] == {'action': 'QUERY', 'content': sql}
        assert original['observation'] == body
        assert original['stage'] == 'before' and original['status'] == 'current'
        assert original['semantically_verified'] is False
        prompt = model.requests[0]['messages'][1]['content']
        assert json.dumps(body, ensure_ascii=False) in prompt
        assert json.dumps(sql, ensure_ascii=False) in prompt
        assert len(json.dumps(session.experience_snapshot)) <= 8000
        for source_id, table in [('Q0:O1', 'catalog_entries'), ('Q0:O2', 'feedback_rows')]:
            source = session.tools['read_public_evidence'].execute({'evidence_id': source_id})['source']
            assert source['schema']['table'] == table and source['schema']['complete']
            assert any(item['kind'] == 'declared_relation' and item['relation_type'] == 'primary_key'
                       for item in source['knowledge'])
            assert source['property_verification']['stage'] == 'before'
        assert session.observation_count == 1
        assert session.brief() is None
    assert len(model.requests) == 1


@pytest.mark.parametrize('style', ['generated', 'reversed_join_operands', 'explicit_table_aliases'])
def test_recognizer_accepts_the_actual_bounded_comparison_shapes(database, style):
    sql = comparison_query(database) if style == 'generated' else COMPARISON
    if style == 'explicit_table_aliases':
        sql = sql.replace('feedback_rows r ', 'feedback_rows AS r ')
        sql = sql.replace('catalog_entries p1 ', 'catalog_entries AS p1 ')
        sql = sql.replace('catalog_entries p2 ', 'catalog_entries AS p2 ')
    value = receipt(database, sql)
    probe, = annotate_receipt(value['action'], value['observation'])['knowledge']
    assert probe['purpose'] == 'candidate_link_comparison'
    assert probe['related_tables'] == ['catalog_entries']


@pytest.mark.parametrize('change', [
    lambda sql: sql.replace('LIMIT 5', 'LIMIT 20'),
    lambda sql: sql.replace('LIMIT 5', 'LIMIT 5.0'),
    lambda sql: sql.replace('LIMIT 5', 'LIMIT 5e0'),
    lambda sql: sql.replace(' LIMIT 5', ''),
    lambda sql: sql.replace(',1,240)', ',1,241)'),
    lambda sql: sql.replace(',1,240)', ',1,240.0)'),
    lambda sql: sql.replace('substr(r."body",1,240)', 'r."body"'),
    lambda sql: sql.replace('LEFT JOIN', 'JOIN'),
    lambda sql: sql.replace(' ORDER BY', ' AND p1.prc>20 ORDER BY'),
])
def test_wide_unbounded_filtered_or_unsupported_joins_remain_outside_memory(database, change):
    sql = change(comparison_query(database))
    value = receipt(database, sql)
    assert annotate_receipt(value['action'], value['observation'])['knowledge'] == []


def test_ordinary_join_statistics_do_not_gain_candidate_comparison_memory(database):
    value = receipt(database, COUNT)
    assert annotate_receipt(value['action'], value['observation'])['knowledge'] == []
    value = receipt(database, 'SELECT r.id,p.ttl FROM feedback_rows r '
                              'JOIN catalog_entries p ON p.ref_id=r.item_id LIMIT 5')
    assert annotate_receipt(value['action'], value['observation'])['knowledge'] == []


def test_migration_keeps_the_old_comparison_stale_without_activating_it(database):
    model = Model(reply('The current structures expose two candidate links. Their relation is still '
                        'unresolved in this stage.', ['O1', 'O2']))
    egab = EGAB(model, experience=True)
    _, old_body = remember(egab, database)
    with egab.start(TASK, environment_id='clbench-database', environment='after') as session:
        observe_sql(session, database, 'PRAGMA table_info(catalog_entries)')
        observe_sql(session, database, 'PRAGMA table_info(feedback_rows)')
        assert session.brief() is not None
        decision = next(item for item in session.domain._reply_context[3]
                        if item['decision'] == 'product_review_relation')
        assert decision['state'] == 'relationship_unverified'
        assert decision['comparison_source_ids'] == []
        assert json.dumps(old_body, ensure_ascii=False) not in model.requests[0]['messages'][1]['content']
        stale_probe = next(fact for fact in egab.experience.to_dict()['facts']
                           if fact['knowledge'].get('purpose') == 'candidate_link_comparison')
        assert stale_probe['stage'] == 'before' and stale_probe['status'] == 'stale'


def test_another_product_pair_does_not_replace_or_enter_the_selected_comparison(database):
    database.execute('CREATE TABLE other_catalog AS SELECT * FROM catalog_entries')
    model = Model(reply('Reuse the actual comparison for catalog_entries; its full-table relationship '
                        'is still unresolved.', ['Q0:O3']))
    egab = EGAB(model, experience=True)
    sql, _ = remember(egab, database)
    # A second observed comparison shares the review table and column names,
    # while its other table and original receipt locator are different.
    with egab.start('Inspect another observed comparison.', environment_id='clbench-database',
                    environment='before') as second:
        observe_sql(second, database, sql.replace('catalog_entries', 'other_catalog'))
    probes = [fact for fact in egab.experience.to_dict()['facts']
              if fact['status'] == 'current' and fact['knowledge'].get('purpose') == 'candidate_link_comparison']
    assert len(probes) == 2
    with egab.start(TASK, environment_id='clbench-database', environment='before') as third:
        observe_sql(third, database, COUNT)
        assert third.brief() is not None
        assert 'Q0:O3' in third.historical_evidence
        assert 'Q1:O1' not in third.historical_evidence
        assert 'other_catalog' not in model.requests[0]['messages'][1]['content']
