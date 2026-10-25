"""Observe flag/status spellings without assigning a verified or active value."""

import json
import sqlite3

import pytest

from scripts.database_evidence import annotate_receipt
from scripts.experience_memory import ExperienceBank
from tests.test_database_query_focus import receipt


def observe(column, values, *, sql_type='TEXT', counted=False, query=None):
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE records("' + column + '" ' + sql_type + ', other TEXT)')
        db.executemany('INSERT INTO records VALUES (?, ?)', [(value, 'unrelated') for value in values])
        if query is None:
            query = (f'SELECT "{column}",COUNT(*) FROM records GROUP BY "{column}";' if counted else
                     f'SELECT DISTINCT "{column}" FROM records;')
        public = receipt(db, query)
    return public, annotate_receipt(public['action'], public['observation'])


@pytest.mark.parametrize('counted', [False, True])
@pytest.mark.parametrize('column', [
    'vrf', 'verified', 'verified_status', 'purchase_flag', 'verification_label',
    'status', 'active', 'archived', 'discontinued',
])
def test_direct_flag_state_discovery_preserves_text_numeric_and_null_spellings(column, counted):
    _, annotation = observe(column, ['Y', 'n', '01', '1', None], counted=counted)
    profile, = annotation['knowledge']
    assert profile['kind'] == 'categorical_profile'
    assert profile['table'] == 'records' and profile['column'] == column
    assert profile['values'] == ['01', '1', 'Y', 'n']
    assert profile['null_observed'] is True and profile['complete'] is False
    assert profile['observed_scope'] == ('unfiltered_group_by' if counted else 'unfiltered_distinct')
    assert not {'positive_value', 'verified_value', 'active_value', 'business_mapping'}.intersection(profile)


@pytest.mark.parametrize('counted', [False, True])
@pytest.mark.parametrize('sql_type,values,expected', [
    ('INTEGER', [0, 1, None], ['0', '1']),
    ('REAL', [0.0, 1.0, -1.0, None], ['-1.0', '0.0', '1.0']),
    ('TEXT', ['0', '1', '1.0', '01', None], ['0', '01', '1', '1.0']),
])
def test_numeric_flags_keep_the_returned_values_as_strings(sql_type, values, expected, counted):
    _, annotation = observe('vrf', values, sql_type=sql_type, counted=counted)
    profile, = annotation['knowledge']
    assert profile['values'] == expected
    assert profile['null_observed'] is True and profile['complete'] is False


@pytest.mark.parametrize('counted', [False, True])
@pytest.mark.parametrize('state', ['confirmed', 'N', 'None', 'N/A', 0, None])
def test_one_observed_flag_state_is_information_without_claiming_domain_completeness(state, counted):
    _, annotation = observe('vrf', [state, state], counted=counted)
    profile, = annotation['knowledge']
    assert profile['values'] == ([] if state is None else [str(state)])
    assert profile['null_observed'] is (state is None)
    assert profile['observed_label_count'] == profile['retained_label_count'] == (state is not None)
    assert profile['omitted_label_count'] == 0 and profile['complete'] is False


def test_same_column_like_keeps_its_positive_filter_qualification():
    _, annotation = observe('vrf', ['Y', 'N', None],
        query="SELECT DISTINCT vrf FROM records WHERE vrf LIKE 'Y%' LIMIT 5;")
    profile, = annotation['knowledge']
    assert profile['values'] == ['Y'] and profile['null_observed'] is False
    assert profile['observed_scope'] == 'filtered_distinct'
    assert profile['filter'] == {'column': 'vrf', 'operator': 'LIKE', 'pattern': 'Y%'}
    assert profile['complete'] is False


@pytest.mark.parametrize('query', [
    "SELECT DISTINCT vrf FROM records WHERE vrf='Y';",
    "SELECT vrf,COUNT(*) FROM records WHERE vrf='Y' GROUP BY vrf;",
    "SELECT DISTINCT vrf FROM records WHERE other LIKE 'unrelated';",
    'SELECT vrf,COUNT(*) FROM records GROUP BY vrf HAVING COUNT(*)>1;',
    'SELECT vrf,COUNT(*) FROM records GROUP BY vrf ORDER BY COUNT(*) DESC LIMIT 1;',
    'SELECT COUNT(*) FROM records;',
    'SELECT AVG(vrf) FROM records;',
    'SELECT SUM(vrf) FROM records;',
    'SELECT vrf,COUNT(*) FROM records;',
    "SELECT DISTINCT CASE WHEN vrf='Y' THEN 'verified' ELSE 'unverified' END FROM records;",
])
def test_filtered_populations_ranked_values_and_computed_answers_are_not_flag_profiles(query):
    _, annotation = observe('vrf', ['Y', 'Y', 'N', None], query=query)
    assert annotation['knowledge'] == []


@pytest.mark.parametrize('column,values', [
    ('main_cat', ['0', '1', None]),
    ('brand', ['0', '1', None]),
    ('category', ['Only one category']),
    ('brand_name', ['Only one maker']),
    ('ts', ['0', '1', None]),
    ('year', ['2022', '2023']),
    ('id', ['0', '1', None]),
    ('ref_id', ['0', '1', None]),
    ('product_id', ['Y', 'N']),
])
@pytest.mark.parametrize('counted', [False, True])
def test_ordinary_categories_brands_times_and_ids_keep_the_existing_scope(column, values, counted):
    _, annotation = observe(column, values, counted=counted)
    assert annotation['knowledge'] == []


def test_flag_profile_keeps_the_existing_size_bound_and_partial_qualification():
    values = [f'{i:02}' for i in range(20)]
    _, annotation = observe('vrf', values, counted=True)
    profile, = annotation['knowledge']
    assert profile['values'] == values[:8]
    assert profile['observed_label_count'] == 20
    assert profile['retained_label_count'] == 8 and profile['omitted_label_count'] == 12
    assert profile['complete'] is False


def test_numeric_flag_profile_can_be_reused_without_promoting_a_business_mapping():
    public, annotation = observe('vrf', [0, 1, None], sql_type='INTEGER', counted=True)
    public['evidence_id'] = 'Q0:O1'
    bank = ExperienceBank(max_chars=2800)
    result = bank.observe_receipts([public], question_index=0, stage='current')
    fact, = result['added']
    assert fact['knowledge'] == annotation['knowledge'][0]
    assert fact['semantically_verified'] is False
    assert fact['evidence_ids'] == ['Q0:O1']
    assert 'not an exhaustive domain' in fact['claim']
    assert 'verified=1' not in json.dumps(fact)
