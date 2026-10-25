import json

import pytest

from scripts.database_evidence import annotate_receipt
from scripts.experience_memory import ExperienceBank, RetrievalIntent


def discovery(column, labels, *, counted=False, suffix=''):
    projection = column + (', COUNT(*)' if counted else '')
    sql = f'SELECT {projection if counted else "DISTINCT " + projection} FROM inventory'
    if counted:
        sql += f' GROUP BY {column}'
    sql += suffix
    header = column + (' | COUNT(*)' if counted else '')
    rows = [label + (' | 9876543' if counted else '') for label in labels]
    return {
        'evidence_id': 'Q0:O1', 'question_index': 0,
        'action': {'action': 'QUERY', 'content': sql},
        'observation': 'Query result:\n\n' + header + '\n--------\n' + '\n'.join(rows),
    }


def annotate(receipt):
    return annotate_receipt(receipt['action'], receipt['observation'])


@pytest.mark.parametrize('counted', [False, True])
def test_null_does_not_discard_observed_labels_or_become_a_label(counted):
    public = discovery('main_cat', ['NULL', 'Garden', 'Tools', 'null'], counted=counted)
    profile, = annotate(public)['knowledge']
    assert profile == {
        'kind': 'categorical_profile', 'table': 'inventory', 'column': 'main_cat',
        'values': ['Garden', 'Tools'], 'complete': False,
        'null_observed': True, 'observed_label_count': 2,
        'retained_label_count': 2, 'omitted_label_count': 0,
        'observed_scope': 'unfiltered_group_by' if counted else 'unfiltered_distinct',
    }
    assert '9876543' not in json.dumps(profile)


@pytest.mark.parametrize('counted', [False, True])
@pytest.mark.parametrize('column', ['main_cat', 'brand', 'brand_name'])
def test_wide_discovery_keeps_one_bounded_partial_profile_in_observed_order(counted, column):
    labels = ['Garden', 'Tools'] + [f'Department {index:02}' for index in range(30)]
    public = discovery(column, ['NULL', *labels], counted=counted)
    profile, = annotate(public)['knowledge']
    assert profile['values'] == sorted(labels[:8])
    assert profile['complete'] is False
    assert profile['null_observed'] is True
    assert profile['observed_label_count'] == 32
    assert profile['retained_label_count'] == 8
    assert profile['omitted_label_count'] == 24
    assert profile['observed_scope'] == ('unfiltered_group_by' if counted else 'unfiltered_distinct')


def test_partial_profile_preserves_character_and_label_limits():
    labels = [f'Department {index} ' + 'a' * 32 for index in range(20)]
    profile, = annotate(discovery('category', labels))['knowledge']
    assert 2 <= len(profile['values']) <= 8
    assert sum(map(len, profile['values'])) <= 256
    assert len(profile['values']) < len(labels)
    assert set(profile['values']) <= set(labels)
    assert profile['complete'] is False
    assert profile['null_observed'] is False
    assert profile['observed_label_count'] == len(labels)
    assert profile['retained_label_count'] == len(profile['values'])
    assert profile['omitted_label_count'] == len(labels) - len(profile['values'])


def test_text_verification_labels_are_observed_without_inferring_flag_meaning():
    public = discovery('verified_status', ['verified', 'NULL', 'unverified'])
    profile, = annotate(public)['knowledge']
    assert profile['column'] == 'verified_status'
    assert profile['values'] == ['unverified', 'verified']
    assert profile['complete'] is False
    assert profile['null_observed'] is True
    numeric, = annotate(discovery('verified_status', ['0', '1', 'NULL']))['knowledge']
    assert numeric['values'] == ['0', '1']
    assert numeric['null_observed'] is True and numeric['complete'] is False


@pytest.mark.parametrize('column', ['main_cat', 'verified_status', 'brand'])
def test_one_lexical_label_and_null_establish_two_observed_states(column):
    profile, = annotate(discovery(column, ['verified', 'NULL']))['knowledge']
    assert profile['values'] == ['verified']
    assert profile['null_observed'] is True
    assert profile['observed_label_count'] == profile['retained_label_count'] == 1
    assert profile['omitted_label_count'] == 0
    assert profile['complete'] is False


@pytest.mark.parametrize('column,labels,suffix', [
    ('main_cat', ['NULL'], ''),
    ('main_cat', ['Garden'], ''),
    ('main_cat', ['Garden', 'Tools'], " WHERE main_cat IN ('Garden', 'Tools')"),
    ('main_cat', ['Garden', 'Tools'], ' ORDER BY COUNT(*) DESC LIMIT 2'),
    ('main_cat', ['Garden', 'Tools', '12345'], ''),
    ('main_cat', ['Garden', 'Tools', 'a' * 65], ''),
    ('brand', ['Single Maker'], ''),
    ('review_text', ['Garden', 'Tools'], ''),
])
def test_non_domain_filtered_or_ranked_discovery_is_not_retained(column, labels, suffix):
    assert annotate(discovery(column, labels, suffix=suffix))['knowledge'] == []


def test_empty_filtered_lookup_cannot_create_a_profile():
    public = discovery('main_cat', [], suffix=" WHERE main_cat = 'Guessed Category'")
    public['observation'] = 'Query result:\n\n(no results)'
    result = annotate(public)
    assert result['outcome'] == 'empty'
    assert result['knowledge'] == []


@pytest.mark.parametrize('labels', [['Brand'], ['Brand', 'Brand Name', 'Processor Brand']])
def test_same_column_like_discovery_keeps_positive_case_sensitive_labels_and_filter(labels):
    public = discovery('attr_key', labels, suffix=" WHERE attr_key LIKE '%brand%' LIMIT 10")
    profile, = annotate(public)['knowledge']
    assert profile['values'] == sorted(labels)
    assert profile['filter'] == {'column': 'attr_key', 'operator': 'LIKE', 'pattern': '%brand%'}
    assert profile['observed_scope'] == 'filtered_distinct'
    assert profile['complete'] is False
    assert profile['null_observed'] is False


@pytest.mark.parametrize('suffix', [
    " WHERE other_column LIKE '%brand%'", " WHERE attr_key NOT LIKE '%brand%'",
    " WHERE attr_key LIKE '%brand%' AND active=1", " WHERE attr_key LIKE '%brand%' OR active=1",
    " WHERE attr_key LIKE '%brand%' COLLATE NOCASE", " WHERE attr_key LIKE '%brand%' ORDER BY COUNT(*) DESC",
    " WHERE attr_key LIKE '%brand%' UNION SELECT attr_key FROM archived",
])
def test_like_discovery_does_not_expand_to_other_predicates_or_scopes(suffix):
    assert annotate(discovery('attr_key', ['Brand', 'Brand Name'], suffix=suffix))['knowledge'] == []


def test_filtered_positive_profile_retains_scope_when_reused():
    public = discovery('attr_key', ['Brand', 'Brand Name', 'Processor Brand'],
                       suffix=" WHERE attr_key LIKE '%brand%' LIMIT 10")
    bank = ExperienceBank(max_chars=2800)
    result = bank.observe_receipts([public], question_index=0, stage='current')
    assert result['added_count'] == 1 and result['errors'] == []
    fact, = result['added']
    assert fact['semantically_verified'] is False
    assert 'Filtered categorical discovery' in fact['claim']
    assert "LIKE '%brand%'" in fact['claim']
    assert 'missing labels do not establish absence' in fact['claim']
    snapshot = bank.snapshot('instrument brand attr_key', 'current')
    retrieved, = snapshot['facts']
    assert retrieved['evidence'][0]['knowledge'] == [fact['knowledge']]
    assert len(json.dumps(snapshot)) <= 2800


def test_plural_task_entity_keeps_matching_labels_ahead_of_recent_unrelated_profiles():
    bank = ExperienceBank(max_chars=2800)
    brand_keys = discovery('attr_key', ['Brand', 'Brand Name', 'Processor Brand'],
                            suffix=" WHERE attr_key LIKE '%brand%' LIMIT 10")
    bank.observe_receipts([brand_keys], question_index=0, stage='current')
    other_keys = discovery('attr_key', ['Current Rating', 'Grade Rating', 'Operating Voltage'],
                            suffix=" WHERE attr_key LIKE '%rating%' LIMIT 10")
    other_keys['evidence_id'] = 'Q1:O1'
    other_keys['question_index'] = 1
    bank.observe_receipts([other_keys], question_index=1, stage='current')
    snapshot = bank.snapshot(RetrievalIntent('How many brands have reviews in each year?',
                                             'Help advance the task.'), 'current')
    fact, = snapshot['facts']
    assert fact['evidence_ids'] == ['Q0:O1']
    assert fact['evidence'][0]['knowledge'][0]['values'] == ['Brand', 'Brand Name', 'Processor Brand']
    assert len(json.dumps(snapshot)) <= 2800


def test_recent_schema_headers_do_not_outrank_the_requested_entity_label():
    bank = ExperienceBank(max_chars=2800)
    bank.observe_receipts([discovery('attr_key', ['Brand', 'Brand Name', 'Processor Brand'],
                                     suffix=" WHERE attr_key LIKE '%brand%' LIMIT 10")],
                          question_index=0, stage='current')
    other = discovery('attr_key', ['Model Name', 'Name', 'Type', 'Description'])
    other.update(evidence_id='Q1:O1', question_index=1)
    bank.observe_receipts([other], question_index=1, stage='current')
    intent = RetrievalIntent('How many instrument brands have reviews in each year?', 'Help advance the task.',
                              recent_observations=({'observation': 'name | type | description | model'},))
    snapshot = bank.snapshot(intent, 'current')
    fact, = snapshot['facts']
    assert fact['evidence_ids'] == ['Q0:O1']
    assert len(json.dumps(snapshot)) <= 2800


def test_partial_profile_is_reusable_in_bank_with_original_scope_and_budget():
    public = discovery('main_cat', ['NULL', 'Garden', 'Tools', *[f'Department {index}' for index in range(30)]])
    bank = ExperienceBank(max_chars=2400)
    result = bank.observe_receipts([public], question_index=0, stage='current')
    assert result['errors'] == []
    assert result['added_count'] == 1
    fact, = result['added']
    assert fact['knowledge'] == annotate(public)['knowledge'][0]
    assert fact['knowledge']['complete'] is False
    assert fact['evidence_ids'] == ['Q0:O1']
    assert fact['semantically_verified'] is False
    assert 'not an exhaustive domain' in fact['claim']
    snapshot = bank.snapshot('Garden products', 'current')
    retrieved, = snapshot['facts']
    assert retrieved['evidence'][0]['knowledge'] == [fact['knowledge']]
    assert len(json.dumps(snapshot)) <= 2400
    assert bank.observe_receipts([public], question_index=0, stage='current')['added_count'] == 0
