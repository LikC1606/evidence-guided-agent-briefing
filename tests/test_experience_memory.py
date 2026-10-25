import json
from copy import deepcopy

import pytest

from scripts.database_evidence import blocked_sql
from scripts.experience_memory import ExperienceBank, RetrievalIntent


def receipt(question=0, observation=1, *, table='event_log', columns=(('event_id', 'INTEGER'), ('logged_at', 'TEXT')), **extra):
    rows = '\n'.join(f'{index} | {name} | {sql_type} | 0 | NULL | 0' for index, (name, sql_type) in enumerate(columns))
    return {
        'evidence_id': f'Q{question}:O{observation}', 'question_index': question,
        'action': {'action': 'QUERY', 'content': f'PRAGMA table_info({table})'},
        'observation': 'Query result:\n\ncid | name | type | notnull | dflt_value | pk\n----+------+------+---------+------------+---\n' + rows,
        **extra,
    }


def failure(question=0, observation=1, *, sql='SELECT missing FROM event_log', error='no such column: missing', **extra):
    return {
        'evidence_id': f'Q{question}:O{observation}', 'question_index': question,
        'action': {'action': 'QUERY', 'content': sql}, 'observation': 'Query result:\n\nERROR: ' + error, **extra,
    }


def response(claim='event_log.logged_at is a TEXT field.', evidence_id='Q0:O1', replaces=None, **extra):
    return json.dumps({'facts': [{'claim': claim, 'evidence_ids': [evidence_id],
                                'replaces': [] if replaces is None else replaces, **extra}]})


def observe(bank, receipts, question=0, stage='current'):
    return bank.observe_receipts(receipts, question_index=question, stage=stage)


def test_public_schema_has_host_provenance_and_semantics_remain_unverified():
    bank = ExperienceBank()
    public = receipt(private_grade='PRIVATE_GRADE', hidden_state='PRIVATE_STATE')
    result = bank.ingest(response(), [public], question_index=0, stage='current')
    assert result['added_count'] == 1 and result['errors'] == []
    fact = result['added'][0]
    assert fact['id'] == 'M1' and fact['question_index'] == 0
    assert fact['knowledge']['kind'] == 'table_schema'
    assert fact['evidence_backed'] and not fact['semantically_verified']
    assert len(fact['evidence'][0]['sha256']) == 64
    assert fact['evidence'][0]['outcome'] == 'success'
    assert 'PRIVATE' not in json.dumps(bank.to_dict())
    assert 'PRAGMA table_info' not in json.dumps(bank.to_dict())
    public['observation'] = 'MUTATED'
    fact['claim'] = 'MUTATED'
    audit = bank.to_dict()
    audit['facts'].clear()
    assert bank.to_dict()['total_count'] == 1
    assert 'MUTATED' not in json.dumps(bank.to_dict())


def test_host_extraction_survives_no_model_output_and_is_idempotent():
    bank = ExperienceBank()
    first = observe(bank, [receipt()])
    assert first['added_count'] == 1
    assert first['added'][0]['source'] == 'host_extraction'
    assert observe(bank, [receipt()])['added_count'] == 0
    assert bank.ingest('{"facts":[]}', [receipt()], question_index=0, stage='current')['added_count'] == 0


@pytest.mark.parametrize('identifier,receipts,question', [
    ('Q0:O99', [receipt()], 0), ('Q1:O1', [receipt()], 0),
    ('Q0:O1', [receipt(1)], 1), ('Q1:O1', [receipt(1)], 0),
    ('Q0:O1', [receipt(question_index=1)], 0),
    ('Q0:O1', [receipt(stage='other')], 0),
    ('Q00:O1', [{**receipt(), 'evidence_id': 'Q00:O1'}], 0),
])
def test_forged_evidence_is_rejected_even_when_independent_host_metadata_is_usable(identifier, receipts, question):
    bank = ExperienceBank()
    result = bank.ingest(response(evidence_id=identifier), receipts, question_index=question, stage='current')
    assert result['rejected_count'] == 1
    assert all(identifier not in fact['evidence_ids'] for fact in result['added']) or identifier == 'Q0:O1' and question == 0 and not result['added']


@pytest.mark.parametrize('copies', [
    [receipt(), receipt(table='contradiction')],
    [receipt(question_index=1), receipt()],
    [receipt(), receipt(question_index=1)],
])
def test_duplicate_receipt_ids_fail_closed(copies):
    bank = ExperienceBank()
    result = bank.ingest(response(), copies, question_index=0, stage='current')
    assert result['added_count'] == 0 and result['rejected_count'] == 1
    assert any('duplicate evidence_id' in error for error in result['errors'])


def test_failure_replay_cannot_be_promoted_to_a_positive_suggestion():
    # Public pilot failure chain: a failed snippet was later copied as advice.
    sql = 'SELECT name FROM items_g1 WHERE rating IS NOT NULL AND review_score IS NOT NULL'
    public = failure(4, 4, sql=sql, error='no such column: name')
    bank = ExperienceBank()
    result = bank.ingest(response('Start with ' + sql, 'Q4:O4'), [public], question_index=4, stage='current')
    assert result['rejected_count'] == 1
    assert result['added_count'] == 1  # only the host's negative constraint
    fact = result['added'][0]
    assert fact['knowledge']['kind'] == 'missing_column'
    assert fact['evidence'][0]['missing_identifier'] == 'name'
    assert fact['evidence'][0]['tables'] == ['items_g1']
    assert sql not in json.dumps(bank.to_dict())
    snapshot = bank.snapshot('name items_g1', 'current')
    assert snapshot['facts'][0]['evidence'][0]['error_kind'] == 'missing_column'
    assert blocked_sql(sql + ' LIMIT 1', snapshot['facts'][0]['evidence'])
    request = bank.consolidation_messages('Find metadata', [public], question_index=4, stage='current')
    assert sql not in request[1]['content']
    assert 'no such column: name' not in request[1]['content']  # typed, not a reusable SQL example


@pytest.mark.parametrize('claim', [
    'When querying for counts, ensure the correct table is used.',
    'Inspect metadata before querying.',
    'The table event_log has the correct data.',
    'Use SELECT logged_at FROM event_log to solve the next question.',
    'event_log contains all electronics products.',
    'event_log.logged_at is measured in milliseconds since an epoch.',
])
def test_generic_rules_solution_sql_and_unsupported_mappings_do_not_enter_memory(claim):
    bank = ExperienceBank()
    result = bank.ingest(response(claim), [receipt()], question_index=0, stage='current')
    assert result['rejected_count'] == 1
    assert result['added'][0]['source'] == 'host_extraction'
    assert claim not in json.dumps(bank.to_dict())


@pytest.mark.parametrize('claim', [
    'Table event_log does not exist.',
    'Do not query non-existent tables (e.g., event_log).',
    'Column missing does not exist in another_log.',
    'Column wrong does not exist in event_log.',
    'event_log.missing is a TEXT field.',
])
def test_missing_column_never_becomes_missing_table_or_a_renamed_object(claim):
    bank = ExperienceBank()
    result = bank.ingest(response(claim), [failure()], question_index=0, stage='current')
    assert result['rejected_count'] == 1
    assert result['added'][0]['knowledge'] == {'kind': 'missing_column', 'tables': ['event_log'], 'identifier': 'missing', 'scope': 'table'}
    assert result['added'][0]['source'] == 'host_extraction'


def test_supported_negative_summary_keeps_exact_object_and_type():
    bank = ExperienceBank()
    result = bank.ingest(response('Do not query non-existent columns (e.g., missing in event_log).'), [failure()], question_index=0, stage='current')
    assert result['rejected_count'] == 0
    assert result['added'][0]['source'] == 'model_summary'
    assert result['added'][0]['evidence'][0]['outcome'] == 'error'
    assert not result['added'][0]['semantically_verified']


def test_all_cited_ids_must_support_the_specific_property():
    bank = ExperienceBank()
    text = json.dumps({'facts': [{'claim': 'event_log.logged_at is a TEXT field.', 'evidence_ids': ['Q0:O1', 'Q0:O2']}]})
    result = bank.ingest(text, [receipt(), receipt(observation=2, table='user_log')], question_index=0, stage='current')
    assert result['rejected_count'] == 1
    assert result['added_count'] == 2
    assert all(fact['source'] == 'host_extraction' for fact in result['added'])


def test_unrelated_or_generic_replacement_cannot_delete_specific_knowledge():
    bank = ExperienceBank()
    observe(bank, [receipt()])
    bad = bank.ingest(response('Column missing does not exist in user_log.', 'Q1:O1', ['M1']),
                      [failure(1, sql='SELECT missing FROM user_log')], question_index=1, stage='current')
    assert bad['rejected_count'] == 1
    assert bank.to_dict()['facts'][0]['status'] == 'current'
    assert bank.to_dict()['facts'][0]['replaced_by'] is None


def test_fresh_same_object_schema_supersedes_old_schema_and_keeps_audit():
    bank = ExperienceBank()
    observe(bank, [receipt()], stage='old')
    result = bank.ingest(response('event_log.logged_at is a INTEGER field.', 'Q1:O1', ['M1']),
                         [receipt(1, columns=(('logged_at', 'INTEGER'),))], question_index=1, stage='new')
    assert result['rejected_count'] == 0
    old, new = bank.to_dict()['facts']
    assert (old['status'], old['replaced_by']) == ('replaced', new['id'])
    assert new['replaces'] == ['M1'] and new['evidence_ids'] == ['Q1:O1']
    assert old['evidence_ids'] == ['Q0:O1']


def test_missing_and_forged_same_response_replacements_fail():
    bank = ExperienceBank()
    result = bank.ingest(response(replaces=['M99']), [receipt()], question_index=0, stage='current')
    assert result['rejected_count'] == 1
    assert result['added'][0]['source'] == 'host_extraction'
    fresh = ExperienceBank()
    payload = {'facts': [
        {'claim': 'event_log.logged_at is a TEXT field.', 'evidence_ids': ['Q0:O1'], 'replaces': []},
        {'claim': 'event_log.logged_at is a TEXT field.', 'evidence_ids': ['Q0:O1'], 'replaces': ['M1']},
    ]}
    result = fresh.ingest(json.dumps(payload), [receipt()], question_index=0, stage='current')
    assert result['added_count'] == 1 and result['rejected_count'] == 1


def test_stage_transition_stales_without_reactivation_and_requires_specific_relevance():
    bank = ExperienceBank()
    observe(bank, [receipt()], stage='old')
    snapshot = bank.snapshot('logged_at', 'new')
    assert snapshot['facts'] == []
    assert snapshot['stale_facts'][0]['status'] == 'stale'
    assert snapshot['stale_facts'][0]['stage'] == 'old'
    assert not bank.snapshot('unrelated typography', 'new')['stale_facts']
    bank.advance_stage('old')
    assert not bank.snapshot('logged_at', 'old')['facts']


def test_boilerplate_does_not_retrieve_irrelevant_failures():
    bank = ExperienceBank()
    observe(bank, [failure(sql='SELECT obsolete_flag FROM archived_log', error='no such column: obsolete_flag')])
    prompt = ('Find the newest customer.\n\nYou have access to a SQLite database. '
              'Explore tables and schema before you QUERY.\nActions:\nQUERY ANSWER')
    assert bank.snapshot(prompt, 'current')['facts'] == []
    assert bank.snapshot('archived_log obsolete_flag', 'current')['facts']


def test_structured_request_keeps_existing_string_snapshot_semantics():
    bank = ExperienceBank()
    observe(bank, [receipt()])
    query = 'Find event_log.logged_at.\nYou have access to a SQLite database.'
    assert bank.snapshot(query, 'current') == bank.snapshot(RetrievalIntent('', query), 'current')


@pytest.mark.parametrize('change, omitted', [
    ('identical', True), ('extended', True), ('different_type', False),
    ('missing_column', False), ('incomplete', False), ('other_table', False),
])
def test_known_schema_only_omits_equal_or_more_complete_current_columns(change, omitted):
    bank = ExperienceBank()
    knowledge = deepcopy(observe(bank, [receipt()])['added'][0]['knowledge'])
    if change == 'extended':
        knowledge['columns'].append({'name': 'extra', 'type': 'TEXT'})
    elif change == 'different_type':
        knowledge['columns'][0]['type'] = 'TEXT'
    elif change == 'missing_column':
        knowledge['columns'].pop()
    elif change == 'incomplete':
        knowledge['complete'] = False
    elif change == 'other_table':
        knowledge['table'] = 'other_log'
    intent = RetrievalIntent('event_log', '', known_properties=(knowledge,))
    snapshot = bank.snapshot(intent, 'current')
    assert bool(snapshot['facts']) is not omitted
    assert snapshot['total_count'] == 1
    assert snapshot['omitted_count'] == int(omitted)
    assert bank.retrieval_diagnostics['omission_counts'] == {
        'relevance': int(omitted), 'stale_limit': 0, 'char_budget': 0, 'fact_limit': 0}


def test_known_properties_free_snapshot_space_without_hiding_different_or_stale_history():
    bank = ExperienceBank(max_chars=1800)
    known = observe(bank, [receipt(table='known')])['added'][0]['knowledge']
    observe(bank, [receipt(1, table='other')], question=1)
    intent = RetrievalIntent('known', '', known_properties=(known,))
    snapshot = bank.snapshot(intent, 'current')
    assert [fact['knowledge']['table'] for fact in snapshot['facts']] == ['other']
    assert bank.retrieval_diagnostics['omission_counts'] == {
        'relevance': 1, 'stale_limit': 0, 'char_budget': 0, 'fact_limit': 0}
    stale = bank.snapshot(intent, 'new')
    assert stale['facts'] == stale['stale_facts'] == []
    assert bank.retrieval_diagnostics['omission_counts']['relevance'] == 2
    assert bank.to_dict()['facts'][0]['status'] == 'stale'


@pytest.mark.parametrize('change, omitted', [('reordered', True), ('incomplete', False), ('extended', True)])
def test_known_catalog_matches_table_sets_without_losing_completeness(change, omitted):
    bank = ExperienceBank()
    public = {'evidence_id': 'Q0:O1', 'question_index': 0,
              'action': {'action': 'QUERY', 'content': "SELECT name FROM sqlite_master WHERE type='table'"},
              'observation': 'Query result:\n\nname\n----\nevent_log\nuser_log'}
    known = deepcopy(observe(bank, [public])['added'][0]['knowledge'])
    if change == 'reordered':
        known['tables'].reverse()
    elif change == 'incomplete':
        known['complete'] = False
    else:
        known['tables'].append('other_log')
    snapshot = bank.snapshot(RetrievalIntent('event_log', '', known_properties=(known,)), 'current')
    assert bool(snapshot['facts']) is not omitted


@pytest.mark.parametrize('field', ['task', 'question', 'candidate', 'recent_observations'])
def test_structured_negative_retrieval_requires_the_missing_identifier_in_public_values(field):
    bank = ExperienceBank(max_chars=8000)
    observe(bank, [
        failure(observation=1, sql='SELECT review_count FROM items_g2', error='no such column: review_count'),
        failure(observation=2, sql='SELECT i.category FROM items_g1 i JOIN attrs_g1 a ON i.id=a.id',
                error='no such column: i.category'),
        failure(observation=3, sql='SELECT * FROM attrs_g2', error='no such table: attrs_g2'),
        failure(observation=4, sql='SELECT i.brand FROM items_g2 i', error='no such column: i.brand'),
    ])
    value = 'Inspect i.brand on items_g2; SELECT COUNT(*) FROM items_g1'
    fields = {'task': 'Inspect current items.', 'question': ''}
    if field in {'task', 'question'}:
        fields[field] = value
    elif field == 'candidate':
        fields[field] = {'action': 'QUERY', 'content': value}
    else:
        fields[field] = ({'action': {'action': 'QUERY', 'content': value}, 'observation': 'Public result'},)
    snapshot = bank.snapshot(RetrievalIntent(**fields), 'current')
    assert [fact['knowledge']['identifier'] for fact in snapshot['facts']] == ['i.brand']
    # Existing string callers retain broader object-based constraint lookup.
    assert {fact['knowledge']['identifier'] for fact in bank.snapshot(value, 'current')['facts']} > {'i.brand'}


def test_structured_missing_table_matches_its_full_name_without_suffix_or_key_matches():
    bank = ExperienceBank()
    observe(bank, [failure(sql='SELECT * FROM main.attrs_g2', error='no such table: main.attrs_g2')])
    assert not bank.snapshot(RetrievalIntent('Inspect items_g2', ''), 'current')['facts']
    assert not bank.snapshot(RetrievalIntent('Inspect records', '', candidate={
        'main.attrs_g2': 'SELECT * FROM items_g2'}), 'current')['facts']
    snapshot = bank.snapshot(RetrievalIntent('Inspect records', '', candidate={
        'action': 'QUERY', 'content': 'SELECT * FROM main.attrs_g2'}), 'current')
    assert snapshot['facts'][0]['knowledge']['identifier'] == 'main.attrs_g2'
    stale = bank.snapshot(RetrievalIntent('Inspect items_g2', ''), 'new')
    assert stale['facts'] == stale['stale_facts'] == []


def test_complete_current_catalog_deduplicates_historical_subsets_without_generalizing_partial_catalogs():
    bank = ExperienceBank()
    public = {'evidence_id': 'Q0:O1', 'question_index': 0,
              'action': {'action': 'QUERY', 'content': "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'event_%'"},
              'observation': 'Query result:\n\nname\n----\nevent_log'}
    observe(bank, [public])
    complete = {'kind': 'table_list', 'tables': ['event_log', 'user_log'], 'complete': True}
    assert not bank.snapshot(RetrievalIntent('event_log', '', known_properties=(complete,)), 'current')['facts']
    partial = {**complete, 'complete': False}
    snapshot = bank.snapshot(RetrievalIntent('event_log', '', known_properties=(partial,)), 'current')
    assert snapshot['facts'][0]['evidence'][0]['schema']['tables'] == ['event_log']
    assert snapshot['facts'][0]['evidence'][0]['schema']['complete'] is False
    # A partial current catalog cannot erase a broader historical table list.
    narrower = {**complete, 'tables': ['user_log'], 'complete': False}
    assert bank.snapshot(RetrievalIntent('event_log', '', known_properties=(narrower,)), 'current')['facts']


def test_answers_rows_terminal_query_and_host_complete_feedback_are_excluded_everywhere():
    bank = ExperienceBank()
    terminal = {'evidence_id': 'Q0:O2', 'question_index': 0, 'action': {'action': 'ANSWER', 'content': 'SECRET_ANSWER'},
                'observation': 'Question 1: CORRECT!\nYour answer: SECRET_ANSWER'}
    aggregate = {'evidence_id': 'Q0:O3', 'question_index': 0, 'action': {'action': 'QUERY', 'content': 'SELECT COUNT(*) FROM event_log'},
                 'observation': 'Query result:\n\nCOUNT(*)\n--------\n7654321'}
    complete_query = receipt(observation=4, table='SECRET_COMPLETED_QUERY', instance_complete=True)
    scalar = {'evidence_id': 'Q0:O5', 'question_index': 0, 'action': {'action': 'QUERY', 'content': 'SELECT logged_at FROM event_log LIMIT 1'},
              'observation': 'Query result:\n\nlogged_at\n---------\n2042-03-04'}
    receipts = [receipt(), terminal, aggregate, complete_query, scalar]
    result = bank.ingest(response(evidence_id='Q0:O2'), receipts, question_index=0, stage='current')
    assert result['rejected_count'] == 1 and result['added_count'] == 1
    messages = bank.consolidation_messages('Find metadata', receipts, question_index=0, stage='current')
    all_stored = json.dumps(bank.to_dict()) + messages[1]['content']
    for forbidden in ('SECRET_ANSWER', 'SECRET_COMPLETED_QUERY', '7654321', '2042-03-04', 'CORRECT', 'COUNT(*)'):
        assert forbidden not in all_stored
    assert [item['evidence_id'] for item in json.loads(messages[1]['content'])['current_receipts']] == ['Q0:O1']


def test_observed_format_retains_no_sample_value_or_inferred_units():
    bank = ExperienceBank()
    public = {'evidence_id': 'Q0:O1', 'question_index': 0, 'action': {'action': 'QUERY', 'content': 'SELECT logged_at FROM event_log LIMIT 2'},
              'observation': 'Query result:\n\nlogged_at\n---------\n2042-03-04\n2042-04-05'}
    result = observe(bank, [public])
    assert result['added'][0]['knowledge']['kind'] == 'value_format'
    assert '2042-03-04' not in json.dumps(bank.to_dict())
    assert 'YYYY-MM-DD' in bank.snapshot('logged_at', 'current')['facts'][0]['claim']


def test_fresh_schema_resolves_previous_errors_without_deleting_history():
    bank = ExperienceBank()
    observe(bank, [failure()])
    assert bank.snapshot('event_log missing', 'current')['facts']
    observe(bank, [receipt(1, columns=(('missing', 'TEXT'),))], question=1)
    facts = bank.to_dict()['facts']
    assert facts[0]['status'] == 'resolved'
    assert facts[0]['resolved_by_evidence_ids'] == ['Q1:O1']
    assert all(fact['knowledge']['kind'] != 'missing_column' for fact in bank.snapshot('missing', 'current')['facts'])
    assert any(event['event'] == 'constraint_resolved' for event in bank.to_dict()['events'])


def test_catalog_schemas_are_fact_local_and_fit_snapshot_instead_of_repeating_whole_catalog():
    bank = ExperienceBank(max_chars=8000)
    lines = [f'log_{index} | CREATE TABLE log_{index}(id INTEGER, stamp TEXT DEFAULT \'SECRET_{index}\');' for index in range(9)]
    public = {'evidence_id': 'Q0:O1', 'question_index': 0,
              'action': {'action': 'QUERY', 'content': "SELECT name, sql FROM sqlite_master WHERE type='table' ORDER BY name"},
              'observation': 'Query result:\n\nname | sql\n-----+----\n' + '\n'.join(lines)}
    result = observe(bank, [public])
    schemas = [fact for fact in result['added'] if fact['knowledge']['kind'] == 'table_schema']
    assert len(schemas) == 9
    for fact in schemas:
        assert fact['evidence'][0]['schema']['table'] == fact['knowledge']['table']
        assert 'schemas' not in fact['evidence'][0]
        assert fact['evidence'][0]['knowledge'] == []
    snapshot = bank.snapshot('id stamp', 'current')
    assert snapshot['facts']
    assert len(json.dumps(snapshot)) <= 8000
    assert 'SECRET_' not in json.dumps(bank.to_dict())


def test_capacity_protects_stable_schema_from_many_distinct_failed_guesses():
    bank = ExperienceBank(max_facts=3)
    observe(bank, [receipt()])
    for question in range(1, 9):
        observe(bank, [failure(question, sql=f'SELECT nonexistent_{question} FROM event_log', error=f'no such column: nonexistent_{question}')], question=question)
    audit = bank.to_dict()
    assert audit['live_count'] == 3 and audit['total_count'] == 9
    assert audit['facts'][0]['status'] == 'current'
    assert audit['facts'][0]['knowledge']['kind'] == 'table_schema'
    assert any(fact['status'] == 'retired' for fact in audit['facts'])


def test_filtered_catalog_cannot_replace_complete_or_broader_table_discovery():
    bank = ExperienceBank()
    def catalog(question, suffix, names):
        return {'evidence_id': f'Q{question}:O1', 'question_index': question,
                'action': {'action': 'QUERY', 'content': "SELECT name FROM sqlite_master WHERE type='table' " + suffix},
                'observation': 'Query result:\n\nname\n----\n' + '\n'.join(names)}
    observe(bank, [catalog(0, '', ['event_log', 'user_log', 'flag_log'])])
    partial = observe(bank, [catalog(1, "AND name='event_log'", ['event_log'])], question=1)
    assert not partial['added'][0]['knowledge']['complete']
    assert bank.to_dict()['facts'][0]['status'] == 'current'
    assert bank.to_dict()['facts'][0]['replaced_by'] is None
    assert {'event_log', 'user_log', 'flag_log'} <= set(bank.to_dict()['facts'][0]['knowledge']['tables'])
    old_partial = observe(bank, [catalog(2, "AND name IN ('event_log','user_log')", ['event_log', 'user_log'])], question=2)['added'][0]
    observe(bank, [catalog(3, "AND name='event_log'", ['event_log'])], question=3)
    audit = {fact['id']: fact for fact in bank.to_dict()['facts']}
    assert audit[old_partial['id']]['status'] == 'current'


def test_serialized_budget_unicode_stale_cap_and_complete_claims_are_bounded():
    bank = ExperienceBank(max_facts=8, max_chars=1800)
    for question in range(5):
        observe(bank, [receipt(question, table=f'记录_{question}')], question=question, stage='old')
    snapshot = bank.snapshot('记录', 'new')
    assert len(snapshot['stale_facts']) <= 2
    assert len(json.dumps(snapshot)) <= 1800
    assert len(json.dumps(snapshot, ensure_ascii=False)) <= 1800
    shown = len(snapshot['facts']) + len(snapshot['stale_facts'])
    assert snapshot['total_count'] == shown + snapshot['omitted_count']
    tiny = ExperienceBank(max_chars=256)
    observe(tiny, [receipt()])
    result = tiny.snapshot('logged_at', 'current')
    assert result['facts'] == [] and result['omitted_count'] == 1


def test_retrieval_diagnostics_partition_relevance_and_stale_limit_without_reordering():
    bank = ExperienceBank(max_facts=8, max_chars=12000)
    for question in range(4):
        observe(bank, [receipt(question, table=f'old_{question}', columns=(('flag', 'INTEGER'),))],
                question=question, stage='old')
    observe(bank, [receipt(4, table='unrelated', columns=(('noise', 'TEXT'),))],
            question=4, stage='old')
    observe(bank, [receipt(5, table='active', columns=(('stamp', 'TEXT'),)),
                   failure(5, observation=2, sql='SELECT nonexistent FROM archive',
                           error='no such column: nonexistent')], question=5, stage='new')
    snapshot = bank.snapshot('old active', 'new')
    assert [fact['knowledge']['table'] for fact in snapshot['facts']] == ['active']
    assert [fact['knowledge']['table'] for fact in snapshot['stale_facts']] == ['old_3', 'old_2']
    assert all(fact['stage'] == 'old' and fact['status'] == 'stale'
               for fact in snapshot['stale_facts'])
    diagnostics = bank.retrieval_diagnostics
    assert diagnostics == {
        'stage': 'new', 'total_count': 7, 'selected_count': 3, 'omitted_count': 4,
        'omission_counts': {'relevance': 2, 'stale_limit': 2, 'char_budget': 0, 'fact_limit': 0},
        'archived_count': 0, 'capacity_retired_count': 0,
    }
    assert sum(diagnostics['omission_counts'].values()) == snapshot['omitted_count']
    diagnostics['omission_counts']['relevance'] = 99
    assert bank.retrieval_diagnostics['omission_counts']['relevance'] == 2
    with pytest.raises(AttributeError):
        bank.retrieval_diagnostics = {}
    bank.snapshot('unrelated', 'new')
    assert bank.retrieval_diagnostics['omission_counts']['relevance'] == 5
    assert diagnostics['omission_counts']['relevance'] == 99


@pytest.mark.parametrize('stage', ['current', 's' * 126, '阶' * 21])
def test_retrieval_accounting_does_not_consume_the_minimum_snapshot_budget(stage):
    bank = ExperienceBank(max_chars=256)
    observe(bank, [receipt()], stage=stage)
    snapshot = bank.snapshot('logged_at', stage)
    assert snapshot == {'stage': stage, 'facts': [], 'stale_facts': [],
                        'total_count': 1, 'omitted_count': 1, 'archived_count': 0}
    assert len(json.dumps(snapshot)) <= 256
    assert bank.retrieval_diagnostics == {
        'stage': stage, 'total_count': 1, 'selected_count': 0, 'omitted_count': 1,
        'omission_counts': {'relevance': 0, 'stale_limit': 0, 'char_budget': 1, 'fact_limit': 0},
        'archived_count': 0, 'capacity_retired_count': 0,
    }


def test_capacity_retirements_are_archived_history_not_current_omissions():
    bank = ExperienceBank(max_facts=2, max_chars=8000)
    for question in range(4):
        observe(bank, [receipt(question, columns=((f'field_{question}', 'TEXT'),))],
                question=question)
    for question in range(4, 8):
        observe(bank, [failure(question, sql=f'SELECT missing_{question} FROM event_log',
                               error=f'no such column: missing_{question}')], question=question)
    snapshot = bank.snapshot('event_log', 'current')
    diagnostics = bank.retrieval_diagnostics
    assert snapshot['total_count'] == 2 and snapshot['omitted_count'] == 0
    assert diagnostics['selected_count'] == 2
    assert diagnostics['capacity_retired_count'] == 3
    assert diagnostics['archived_count'] == 6
    assert all(value == 0 for value in diagnostics['omission_counts'].values())


def test_fact_limit_accounts_only_for_unattempted_live_candidates():
    bank = ExperienceBank(max_facts=3, max_chars=8000)
    for question in range(3):
        observe(bank, [receipt(question, table=f'events_{question}')], question=question)
    # Lower the public retrieval limit after ingestion, without another ingest
    # that would retire excess live facts. Ordinary capacity retirement is
    # accounted separately by the previous test.
    bank.max_facts = 1
    snapshot = bank.snapshot('events', 'current')
    assert [fact['knowledge']['table'] for fact in snapshot['facts']] == ['events_2']
    diagnostics = bank.retrieval_diagnostics
    assert diagnostics['total_count'] == 3 and diagnostics['selected_count'] == 1
    assert diagnostics['omitted_count'] == 2
    assert diagnostics['omission_counts'] == {
        'relevance': 0, 'stale_limit': 0, 'char_budget': 0, 'fact_limit': 2}
    assert diagnostics['capacity_retired_count'] == diagnostics['archived_count'] == 0


def test_strict_envelope_failure_does_not_mutate_existing_bank_or_advance_stage():
    bank = ExperienceBank()
    observe(bank, [receipt()])
    before = bank.to_dict()
    bad = ['```json\n{"facts":[]}\n```', '{"facts":[]} trailing', '[]', 'null',
           '{"facts":[],"answer":"secret"}', '{"facts":[],"facts":[]}', '{"facts":[NaN]}',
           '{"facts":null}', json.dumps({'facts': [{}] * 5}), 'x' * 16001,
           '{"facts":[{"claim":"x","claim":"y","evidence_ids":["Q1:O1"]}]}']
    for text in bad:
        result = bank.ingest(text, [receipt(1)], question_index=1, stage='new')
        assert result['errors'] and not result['added']
        assert bank.to_dict() == before


@pytest.mark.parametrize('changes', [
    {'stage': 'forged'}, {'question_index': 99}, {'verified': True}, {'quote': 'invented'},
    {'claim': 'x' * 801}, {'claim': ''}, {'claim': 'bad\x00text'},
    {'evidence_ids': []}, {'evidence_ids': ['Q0:O1', 'Q0:O1']}, {'evidence_ids': [1]},
    {'replaces': 'M1'}, {'replaces': ['M1', 'M1']},
])
def test_per_fact_validation_still_rejects_forged_metadata_and_invalid_bounds(changes):
    candidate = {'claim': 'event_log.logged_at is a TEXT field.', 'evidence_ids': ['Q0:O1'], 'replaces': [], **changes}
    result = ExperienceBank().ingest(json.dumps({'facts': [candidate]}), [receipt()], question_index=0, stage='current')
    assert result['rejected_count'] == 1
    assert result['added_count'] == 1 and result['added'][0]['source'] == 'host_extraction'


def test_instances_and_current_question_evidence_do_not_leak_between_runs():
    first, second = ExperienceBank(), ExperienceBank()
    observe(first, [receipt()])
    assert second.to_dict()['total_count'] == 0
    result = first.ingest(response(evidence_id='Q0:O1'), [receipt(1)], question_index=1, stage='current')
    assert result['rejected_count'] == 1
    assert second.snapshot('logged_at', 'current')['total_count'] == 0


def test_invalid_host_parameters_and_malformed_receipts_are_bounded():
    for kwargs in ({'max_facts': 0}, {'max_facts': True}, {'max_chars': 255}, {'max_chars': True}):
        with pytest.raises(ValueError):
            ExperienceBank(**kwargs)
    bank = ExperienceBank()
    for question in (-1, True, '0'):
        with pytest.raises(ValueError):
            observe(bank, [receipt()], question=question)
    for stage in ('', None, 's' * 129):
        with pytest.raises(ValueError):
            bank.advance_stage(stage)
    for receipts in ([receipt(observation='x' * 64001)], [{**receipt(), 'observation': None}],
                     [{**receipt(), 'observation': '\ud800'}], [receipt(action='not an object')], [receipt()] * 129):
        result = observe(ExperienceBank(), receipts)
        assert not result['added'] and result['errors']


def categorical(question=0, observation=1, *, table='inventory', column='main_cat', values=('Electronics', 'Office Products')):
    return {'evidence_id': f'Q{question}:O{observation}', 'question_index': question,
            'action': {'action': 'QUERY', 'content': f'SELECT DISTINCT {column} FROM {table} LIMIT 8'},
            'observation': f'Query result:\n\n{column}\n--------\n' + '\n'.join(values)}


@pytest.mark.parametrize('kind', ['categorical_profile', 'declared_relation'])
def test_known_non_schema_properties_require_exact_equality(kind):
    bank = ExperienceBank()
    if kind == 'categorical_profile':
        public = categorical()
        query = 'Electronics inventory'
    else:
        public = {'evidence_id': 'Q0:O1', 'question_index': 0,
                  'action': {'action': 'QUERY', 'content': 'PRAGMA foreign_key_list(feedback)'},
                  'observation': 'Query result:\n\nid | seq | table | from | to\n---+-----+-------+------+----\n0 | 0 | inventory | item_id | id'}
        query = 'feedback inventory foreign key'
    known = deepcopy(observe(bank, [public])['added'][0]['knowledge'])
    assert bank.snapshot(RetrievalIntent(query, '', known_properties=(known,)), 'current')['facts'] == []
    if kind == 'categorical_profile':
        known['values'].append('Books')
    else:
        known['referenced_table'] = 'other_inventory'
    snapshot = bank.snapshot(RetrievalIntent(query, '', known_properties=(known,)), 'current')
    assert snapshot['facts'][0]['knowledge']['kind'] == kind


def test_observed_category_profile_has_property_scoped_provenance_but_no_task_semantic_attestation():
    bank = ExperienceBank(max_chars=8000)
    result = observe(bank, [categorical()])
    fact = result['added'][0]
    assert fact['knowledge']['kind'] == 'categorical_profile'
    assert fact['knowledge']['values'] == ['Electronics', 'Office Products']
    assert fact['semantically_verified'] is False
    assert fact['property_verification'] == {'verified': True, 'scope': 'observed_property',
                                             'method': 'public_receipt_projection', 'stage': 'current',
                                             'evidence_ids': ['Q0:O1'], 'property_kind': 'categorical_profile'}
    bad = bank.ingest(response('inventory contains all electronics products.'), [categorical()], question_index=0, stage='current')
    assert bad['rejected_count'] == 1
    snapshot = bank.snapshot('electronics products', 'current')
    assert snapshot['facts'][0]['property_verification'] == fact['property_verification']
    assert 'SELECT DISTINCT' not in json.dumps(bank.to_dict())
    assert 'not an exhaustive domain' in fact['claim']


def test_task_need_ranking_keeps_feedback_schema_and_catalog_before_recent_unrelated_schemas():
    bank = ExperienceBank(max_chars=5200)
    observe(bank, [receipt(table='feedback_observed', columns=(('item_id', 'TEXT'), ('rtg', 'REAL'), ('ts', 'TEXT')))])
    catalog = {'evidence_id': 'Q1:O1', 'question_index': 1,
               'action': {'action': 'QUERY', 'content': "SELECT name FROM sqlite_master WHERE type='table'"},
               'observation': 'Query result:\n\nname\n----\nfeedback_observed\ninventory_observed\nunrelated'}
    observe(bank, [catalog], question=1)
    observe(bank, [receipt(2, table='inventory_observed', columns=(('item_id', 'TEXT'), ('price', 'REAL'), ('brand', 'TEXT')))], question=2)
    for q in range(3, 10):
        observe(bank, [receipt(q, table=f'newer_unrelated_{q}', columns=(('misc', 'TEXT'),))], question=q)
    snapshot = bank.snapshot('Which month has the most product reviews?', 'current')
    schemas = [item['knowledge']['table'] for item in snapshot['facts'] if item['knowledge']['kind'] == 'table_schema']
    assert schemas[0] == 'feedback_observed'
    assert 'inventory_observed' in schemas
    assert any(item['knowledge']['kind'] == 'table_list' for item in snapshot['facts'])
    assert len(json.dumps(snapshot)) <= 5200


@pytest.mark.parametrize('entry', ['question', 'candidate', 'recent'])
def test_explicit_table_precedes_newer_broad_role_schemas_and_keeps_alternatives(entry):
    bank = ExperienceBank(max_chars=5200)
    observe(bank, [receipt(table='items_g1', columns=(('ref_id', 'TEXT'), ('main_cat', 'TEXT'), ('status', 'TEXT')))])
    for index, table in enumerate(('items_g2', 'items_g3', 'feedback'), 1):
        observe(bank, [receipt(index, table=table, columns=(('item_id', 'TEXT'), ('price', 'REAL'), ('rtg', 'REAL')))], question=index)
    fields = {'task': 'Compare verified product review ratings in price bands.', 'question': ''}
    action = {'action': 'QUERY', 'content': 'SELECT status FROM items_g1'}
    if entry == 'question':
        fields['question'] = 'What is known about items_g1?'
    elif entry == 'candidate':
        fields['candidate'] = action
    else:
        fields['recent_observations'] = ({'action': action, 'observation': 'ERROR: missing field'},)
    snapshot = bank.snapshot(RetrievalIntent(**fields), 'current')
    schemas = [fact['knowledge']['table'] for fact in snapshot['facts'] if fact['knowledge']['kind'] == 'table_schema']
    assert schemas[0] == 'items_g1'
    assert any(table != 'items_g1' for table in schemas)
    assert len(json.dumps(snapshot)) <= 5200
    assert all(not fact['semantically_verified'] for fact in snapshot['facts'])


@pytest.mark.parametrize('condition,column', [('active', 'status'), ('archived', 'is_archived'),
                                              ('discontinued', 'discontinued')])
def test_catalog_condition_keeps_observed_status_outside_the_current_product_table(condition, column):
    bank = ExperienceBank(max_chars=5200)
    observe(bank, [receipt(table='catalog_records', columns=(('code', 'TEXT'), (column, 'TEXT')))])
    for index, table in enumerate(('recent_products', 'recent_reviews', 'other_products'), 1):
        observe(bank, [receipt(index, table=table,
                              columns=(('item_id', 'TEXT'), ('price', 'REAL'), ('rtg', 'REAL')))],
                question=index)
    intent = RetrievalIntent(f'Compare verified review ratings for {condition} products in price bands.', '',
                             recent_observations=({'action': {'action': 'QUERY',
                                 'content': 'SELECT AVG(rtg) FROM recent_products'},
                                 'observation': 'AVG(rtg)\n4.2'},))
    snapshot = bank.snapshot(intent, 'current')
    schemas = [fact for fact in snapshot['facts'] if fact['knowledge']['kind'] == 'table_schema']
    assert schemas[0]['knowledge']['table'] == 'recent_products'
    status = next(fact for fact in schemas if fact['knowledge']['table'] == 'catalog_records')
    assert status['evidence_ids'] == ['Q0:O1']
    assert column in json.dumps(status['evidence'])
    assert status['semantically_verified'] is False
    assert len(json.dumps(snapshot)) <= 5200


def test_known_named_schema_frees_space_but_does_not_refresh_old_label_properties():
    bank = ExperienceBank(max_chars=6000)
    schema = observe(bank, [receipt(table='inventory', columns=(('category', 'TEXT'), ('price', 'REAL'))) ], stage='old')['added'][0]['knowledge']
    observe(bank, [categorical(1, table='inventory', column='category')], question=1, stage='old')
    observe(bank, [receipt(2, table='inventory', columns=(('category', 'TEXT'), ('price', 'REAL')))], question=2, stage='new')
    intent = RetrievalIntent('Electronics inventory price', '', known_properties=(schema,))
    snapshot = bank.snapshot(intent, 'new')
    assert all(fact['knowledge']['kind'] != 'table_schema' for fact in snapshot['facts'])
    profile = next(fact for fact in snapshot['stale_facts'] if fact['knowledge']['kind'] == 'categorical_profile')
    assert profile['stage'] == 'old' and profile['property_verification']['stage'] == 'old'


def test_observed_category_match_is_first_and_keeps_its_companion_schema():
    bank = ExperienceBank(max_chars=4600)
    observe(bank, [receipt(table='descriptive_inventory', columns=(('main_cat', 'TEXT'), ('amount', 'REAL')))])
    observe(bank, [categorical(1, table='descriptive_inventory')], question=1)
    for q in range(2, 7):
        observe(bank, [receipt(q, table=f'fresh_{q}', columns=(('misc', 'TEXT'),))], question=q)
    snapshot = bank.snapshot('electronics price', 'current')
    assert snapshot['facts'][0]['knowledge']['kind'] == 'categorical_profile'
    assert snapshot['facts'][1]['knowledge'] == {'kind': 'table_schema', 'table': 'descriptive_inventory'}
    assert len(json.dumps(snapshot)) <= 4600


def test_categories_and_declared_keys_stale_on_migration_and_need_fresh_observation():
    bank = ExperienceBank(max_chars=8000)
    observe(bank, [categorical()], stage='old')
    foreign = {'evidence_id': 'Q1:O1', 'question_index': 1,
               'action': {'action': 'QUERY', 'content': 'PRAGMA foreign_key_list(feedback)'},
               'observation': 'Query result:\n\nid | seq | table | from | to\n---+-----+-------+------+----\n0 | 0 | inventory | item_id | id'}
    observe(bank, [foreign], question=1, stage='old')
    old = bank.snapshot('Electronics inventory item_id', 'new')
    assert old['facts'] == []
    assert {fact['knowledge']['kind'] for fact in old['stale_facts']} == {'categorical_profile', 'declared_relation'}
    assert all(fact['stage'] == 'old' and fact['property_verification']['stage'] == 'old' for fact in old['stale_facts'])
    assert bank.snapshot('unrelated typography', 'new')['stale_facts'] == []
    observe(bank, [categorical(2)], question=2, stage='new')
    fresh = bank.snapshot('Electronics', 'new')
    assert fresh['facts'][0]['stage'] == 'new'
    assert fresh['facts'][0]['property_verification']['evidence_ids'] == ['Q2:O1']


def test_narrower_category_profile_does_not_erase_previously_observed_membership():
    bank = ExperienceBank(max_chars=8000)
    observe(bank, [categorical(values=('Electronics', 'Office Products', 'Musical Instruments'))])
    observe(bank, [categorical(1, values=('Electronics', 'Office Products'))], question=1)
    facts = bank.to_dict()['facts']
    assert facts[0]['status'] == facts[1]['status'] == 'current'
    assert 'Musical Instruments' in facts[0]['knowledge']['values']


def test_new_nonnull_profile_cannot_erase_an_observed_null_state():
    bank = ExperienceBank(max_chars=8000)
    observe(bank, [categorical(column='verified_status', values=('verified', 'unverified', 'NULL'))])
    observe(bank, [categorical(1, column='verified_status', values=('verified', 'unverified'))], question=1)
    facts = bank.to_dict()['facts']
    assert facts[0]['status'] == facts[1]['status'] == 'current'
    assert facts[0]['knowledge']['null_observed'] is True
    assert 'NULL was also observed' in facts[0]['claim']


def test_semantic_properties_survive_historical_source_projection_with_exact_provenance():
    from scripts.benchmark_database import historical_properties, historical_sources

    bank = ExperienceBank(max_chars=8000)
    observe(bank, [categorical()])
    foreign = {'evidence_id': 'Q1:O1', 'question_index': 1,
               'action': {'action': 'QUERY', 'content': 'PRAGMA foreign_key_list(feedback)'},
               'observation': 'Query result:\n\nid | seq | table | from | to\n---+-----+-------+------+----\n0 | 0 | inventory | item_id | id'}
    observe(bank, [foreign], question=1)
    snapshot = bank.snapshot('Electronics inventory item_id', 'current')
    sources = historical_sources(snapshot)
    for fact in snapshot['facts']:
        if fact['knowledge']['kind'] not in {'categorical_profile', 'declared_relation'}:
            continue
        evidence = sources[fact['evidence_ids'][0]]
        assert any(all(item.get(key) == value for key, value in fact['knowledge'].items())
                   for item in historical_properties(evidence))
        assert evidence['property_verification'] == fact['property_verification']
        assert sources[fact['id']]['property_verification'] == fact['property_verification']
        assert evidence['semantically_verified'] is False


def wide_related_bank(*, max_chars=8000):
    bank = ExperienceBank(max_chars=max_chars)
    columns = [('id', 'INTEGER'), ('link_token', 'TEXT'), ('rating', 'REAL'), ('review_body', 'TEXT'), ('created_at', 'TEXT')]
    columns += [(f'context_payload_{index:02}', 'VARCHAR(128)') for index in range(11)]
    observe(bank, [receipt(table='opinions', columns=tuple(columns))])
    observe(bank, [receipt(1, table='inventory', columns=tuple([('code', 'TEXT'), ('price', 'REAL'), ('category', 'TEXT')] + [(f'catalog_payload_{index:02}', 'VARCHAR(128)') for index in range(13)]))], question=1)
    foreign = {'evidence_id': 'Q2:O1', 'question_index': 2,
               'action': {'action': 'QUERY', 'content': 'PRAGMA foreign_key_list(opinions)'},
               'observation': 'Query result:\n\nid | seq | table | from | to\n---+-----+-------+------+----\n0 | 0 | inventory | link_token | code'}
    primary = receipt(2, observation=2, table='opinions', columns=tuple(columns))
    primary['observation'] = primary['observation'].replace('0 | id | INTEGER | 0 | NULL | 0', '0 | id | INTEGER | 0 | NULL | 1')
    observe(bank, [foreign, primary], question=2)
    observe(bank, [categorical(3, table='inventory', column='category')], question=3)
    for question in range(4, 8):
        observe(bank, [receipt(question, table=f'irrelevant_archive_{question}', columns=tuple((f'opaque_field_{index:02}', 'VARCHAR(128)') for index in range(16)))], question=question)
    catalog = {'evidence_id': 'Q8:O1', 'question_index': 8,
               'action': {'action': 'QUERY', 'content': "SELECT name FROM sqlite_master WHERE type='table'"},
               'observation': 'Query result:\n\nname\n----\nopinions\ninventory\nirrelevant_archive_4'}
    observe(bank, [catalog], question=8)
    return bank


def test_wide_schemas_cannot_crowd_out_relevant_declared_keys_and_category_profile():
    from scripts.benchmark_database import historical_properties, historical_sources

    bank = wide_related_bank()
    query = 'Compare the primary identifier and foreign key for Electronics product reviews.'
    snapshot = bank.snapshot(query, 'current')
    kinds = [fact['knowledge']['kind'] for fact in snapshot['facts']]
    assert 'categorical_profile' in kinds and 'declared_relation' in kinds
    relations = [fact for fact in snapshot['facts'] if fact['knowledge']['kind'] == 'declared_relation']
    assert {fact['knowledge']['relation_type'] for fact in relations} == {'primary_key', 'foreign_key'}
    schemas = {fact['knowledge']['table'] for fact in snapshot['facts'] if fact['knowledge']['kind'] == 'table_schema'}
    assert {'opinions', 'inventory'} <= schemas
    assert 'table_list' in kinds
    assert len(json.dumps(snapshot)) <= 8000
    assert len(snapshot['facts']) + len(snapshot['stale_facts']) <= 48
    sources = historical_sources(snapshot)
    full = {fact['id']: fact for fact in bank.to_dict()['facts']}
    for fact in snapshot['facts']:
        properties = []
        for evidence_id in fact['evidence_ids']:
            source = sources[evidence_id]
            for body in source.get('projections', [source]):
                properties.extend(historical_properties(body))
        assert full[fact['id']]['knowledge'] in properties
        assert fact['semantically_verified'] is False


def test_relation_role_hints_require_observed_related_schema_and_do_not_force_unrelated_keys():
    bank = wide_related_bank()
    relevant = bank.snapshot('Join verified product reviews to prices by the declared foreign key.', 'current')
    assert any(fact['knowledge']['kind'] == 'declared_relation' and fact['knowledge']['relation_type'] == 'foreign_key' for fact in relevant['facts'])
    unrelated = bank.snapshot('Identify the primary key of the unrelated logged_at event records.', 'current')
    assert not any(fact['knowledge']['kind'] == 'declared_relation' for fact in unrelated['facts'])


def test_compact_snapshot_keeps_canonical_meaning_once_and_does_not_reactivate_old_relations():
    bank = wide_related_bank()
    old = bank.snapshot('opinions primary foreign key', 'new')
    assert not old['facts']
    assert len(old['stale_facts']) <= 2
    assert all(fact['status'] == 'stale' and fact['stage'] == 'current' for fact in old['stale_facts'])
    assert len(json.dumps(old)) <= 8000
    for fact in old['stale_facts']:
        for evidence in fact['evidence']:
            assert 'public_text' not in evidence
            assert 'schema' in evidence and 'knowledge' in evidence
    fresh = receipt(9, table='opinions', columns=(('id', 'INTEGER'), ('review_body', 'TEXT')))
    observe(bank, [fresh], question=9, stage='new')
    now = bank.snapshot('opinions primary foreign key', 'new')
    assert all(fact['knowledge']['kind'] != 'declared_relation' for fact in now['facts'])
    assert all(fact['property_verification']['stage'] == 'current' for fact in now['stale_facts'])
