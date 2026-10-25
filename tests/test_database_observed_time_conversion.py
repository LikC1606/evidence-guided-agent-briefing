"""Executed NULL conversion counterexamples remain visible at answer review."""
import sqlite3

import pytest

from scripts.database_task_contract import assess_answer, assess_query, build_task_contract
from tests.test_database_probe_memory import receipt


CODE = 'observed_null_time_conversion'
CONTRACT = build_task_contract('How many reviews were posted in calendar year 2022?')
PROFILE = ("SELECT datetime(ts,'unixepoch') AS date_seconds, "
           "datetime(ts/1000.0,'unixepoch') AS date_milliseconds FROM reviews LIMIT 10")
WRONG = ("SELECT COUNT(*) FROM reviews WHERE "
         "strftime('%Y',datetime(ts,'unixepoch'))='2022' "
         "AND item_id IN(SELECT ref_id FROM products WHERE price>20 AND price<200)")
FIXED = WRONG.replace("datetime(ts,'unixepoch')", "datetime(ts/1000.0,'unixepoch')")


@pytest.fixture
def database():
    with sqlite3.connect(':memory:') as db:
        db.executescript('CREATE TABLE reviews(ts INTEGER, seconds INTEGER, item_id TEXT); '
                         'CREATE TABLE products(ref_id TEXT, price REAL); '
                         "INSERT INTO products VALUES('A',50); "
                         "INSERT INTO reviews VALUES(1640995200000,1640995200,'A'), "
                         "(1651363200000,1651363200,'A'),(NULL,NULL,'A');")
        yield db


def codes(audit, field='warnings'):
    return {issue['code'] for issue in audit[field]}


def test_sample_counterexample_warns_without_vetoing_exploration_and_blocks_final_count(database):
    profile = receipt(database, PROFILE, 1)
    audit = assess_query(CONTRACT, WRONG, [profile])
    assert CODE in codes(audit) and CODE not in codes(audit, 'blocking_issues')
    warning = next(issue for issue in audit['warnings'] if issue['code'] == CODE)
    assert warning['evidence_ids'] == ['Q0:O1']
    assert 'sample' in warning['message'] and 'NULL' in warning['message']
    counted = receipt(database, WRONG, 2)
    assert counted['observation'].rstrip().endswith('0')
    final = assess_answer(CONTRACT, '0', [profile, counted])
    issue = next(issue for issue in final['blocking_issues'] if issue['code'] == CODE)
    assert set(issue['evidence_ids']) == {'Q0:O1', 'Q0:O2'}
    fixed = receipt(database, FIXED, 3)
    assert fixed['observation'].rstrip().endswith('2')
    assert CODE not in codes(assess_answer(CONTRACT, '2', [profile, counted, fixed]), 'blocking_issues')


@pytest.mark.parametrize('profile', [
    PROFILE.replace('date_seconds', 'works').replace('date_milliseconds', 'broken'),
    PROFILE.replace(' AS date_seconds', '').replace(' AS date_milliseconds', ''),
    PROFILE.replace('ts', 'r.ts').replace('FROM reviews', 'FROM reviews AS r'),
    PROFILE.replace(' AS date_seconds', ' left_value').replace(' AS date_milliseconds', ' right_value'),
])
def test_projection_positions_and_resolved_single_table_aliases_bind_counterexamples(database, profile):
    observed = receipt(database, profile)
    assert CODE in codes(assess_query(CONTRACT, WRONG, [observed]))


def test_simple_outer_alias_preserves_the_exact_observed_conversion_at_answer_review(database):
    sql = WRONG.replace('FROM reviews WHERE', 'FROM reviews AS r WHERE').replace('datetime(ts,', 'datetime(r.ts,')
    history = [receipt(database, PROFILE, 1), receipt(database, sql, 2)]
    assert CODE in codes(assess_answer(CONTRACT, '0', history), 'blocking_issues')


@pytest.mark.parametrize('sql', [
    FIXED,
    WRONG.replace("datetime(ts,'unixepoch')", "datetime(seconds,'unixepoch')"),
    "SELECT COUNT(*) FROM reviews WHERE ts>=CAST(strftime('%s','2022-01-01') AS INTEGER)*1000 "
    "AND ts<CAST(strftime('%s','2023-01-01') AS INTEGER)*1000",
    "SELECT datetime(ts,'unixepoch') FROM reviews LIMIT 10",
    "SELECT COUNT(*) FROM reviews WHERE ts IS NULL",
    "SELECT COUNT(*) FROM reviews WHERE strftime('%Y',date(ts,'unixepoch'))='2022'",
])
def test_corrected_other_field_raw_boundaries_and_other_expressions_remain_unknown(database, sql):
    profile = receipt(database, PROFILE)
    assert CODE not in codes(assess_query(CONTRACT, sql, [profile]))


@pytest.mark.parametrize('profile', [
    "SELECT datetime(ts,'unixepoch'), datetime(seconds,'unixepoch') FROM reviews LIMIT 10",
    PROFILE + ' OFFSET 2',  # Both conversions are NULL for the missing raw value.
    "SELECT ts, seconds FROM reviews LIMIT 10",
    PROFILE.replace('FROM reviews', 'FROM reviews JOIN products ON item_id=ref_id'),
    "SELECT datetime(1640995200000,'unixepoch'),datetime(1640995200,'unixepoch') FROM reviews",
])
def test_no_same_field_successful_comparison_means_no_conversion_contradiction(database, profile):
    observed = receipt(database, profile)
    assert CODE not in codes(assess_query(CONTRACT, WRONG, [observed]))


@pytest.mark.parametrize('sql', [
    "SELECT COUNT(*) FROM reviews WHERE strftime('%Y',datetime(ts,'unixepoch'))='2022' OR "
    "strftime('%Y',datetime(ts/1000.0,'unixepoch'))='2022'",
    "SELECT COUNT(*) FROM reviews WHERE strftime('%Y',COALESCE(datetime(ts,'unixepoch'), "
    "datetime(ts/1000.0,'unixepoch')))='2022'",
    "SELECT COUNT(*) FROM reviews WHERE strftime('%Y',IFNULL(datetime(ts,'unixepoch'), "
    "datetime(ts/1000.0,'unixepoch')))='2022'",
    "SELECT COUNT(*) FROM reviews WHERE CASE WHEN datetime(ts,'unixepoch') IS NULL THEN "
    "strftime('%Y',datetime(ts/1000.0,'unixepoch')) ELSE strftime('%Y',datetime(ts,'unixepoch')) END='2022'",
    "SELECT COUNT(*) FROM reviews WHERE datetime(ts,'unixepoch') IS NULL",
    "SELECT COUNT(*) FROM reviews WHERE ts<2000000000 AND "
    "strftime('%Y',datetime(ts,'unixepoch'))='2022'",
    "SELECT COUNT(*) FROM reviews r JOIN products p ON r.item_id=p.ref_id WHERE "
    "strftime('%Y',datetime(r.ts,'unixepoch'))='2022'",
])
def test_alternatives_missing_time_tests_subset_guards_and_join_scopes_do_not_block(database, sql):
    profile, counted = receipt(database, PROFILE, 1), receipt(database, sql, 2)
    audit = assess_answer(CONTRACT, counted['observation'].splitlines()[-1], [profile, counted])
    assert CODE not in codes(audit, 'blocking_issues')


def test_mixed_nulls_support_a_sample_counterexample_without_certifying_an_alternative(database):
    database.execute("INSERT INTO reviews VALUES(1640995200,1640995200,'A')")
    profile = receipt(database, PROFILE)
    audit = assess_query(CONTRACT, WRONG, [profile])
    assert CODE in codes(audit)
    assert all('unit is milliseconds' not in issue['message'] for issue in audit['warnings'])
    assert CODE not in codes(assess_query(build_task_contract('How many reviews exist?'), WRONG, [profile]))


def test_raw_missing_values_and_successes_on_other_rows_are_not_counterexamples(database):
    database.execute('DELETE FROM reviews WHERE ts IS NOT NULL')
    database.execute("INSERT INTO reviews VALUES(1640995200,1640995200,'A')")
    profile = receipt(database, PROFILE)
    assert CODE not in codes(assess_query(CONTRACT, WRONG, [profile]))
