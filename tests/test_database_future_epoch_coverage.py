"""Raw public range counterexamples to SQLite's finite calendar, with real SQL."""

import sqlite3

import pytest

from scripts.database_task_contract import assess_answer, assess_query, build_task_contract
from tests.test_database_probe_memory import receipt


CODE = "observed_epoch_calendar_loss"
TASK = "How many reviews have timestamps corresponding to dates in the year 2037 or later?"
CONTRACT = build_task_contract(TASK)
RANGE = "SELECT MIN(raw_epoch), MAX(raw_epoch) FROM reviews"
GROUPED = ("SELECT raw_epoch,COUNT(*),MIN(raw_epoch),MAX(raw_epoch) FROM reviews "
           "GROUP BY raw_epoch IS NULL,LENGTH(CAST(raw_epoch AS TEXT))")
COUNT = ("SELECT COUNT(*) FROM reviews "
         "WHERE datetime(raw_epoch/1000.0,'unixepoch') >= '2037-01-01'")
RAW_COUNT = ("SELECT COUNT(*) FROM reviews "
             "WHERE raw_epoch >= CAST(strftime('%s','2037-01-01') AS INTEGER)*1000")


@pytest.fixture
def database():
    with sqlite3.connect(":memory:") as db:
        db.executescript("CREATE TABLE reviews(raw_epoch INTEGER, other_epoch INTEGER, body TEXT);")
        boundary = db.execute("SELECT CAST(strftime('%s','9999-12-31 23:59:59') AS INTEGER)+1").fetchone()[0]
        old = db.execute("SELECT CAST(strftime('%s','2020-01-01') AS INTEGER)*1000").fetchone()[0]
        db.executemany("INSERT INTO reviews VALUES(?,?,?)", [
            (old, old, "ordinary"), (boundary*1000, old, "outside calendar"),
            ((boundary+1234)*1000, old, "another outlier"), (None, None, "missing"),
        ])
        yield db


def issues(report, field="warnings"):
    return [item for item in report[field] if item["code"] == CODE]


def test_real_sqlite_calendar_boundary_and_raw_comparison_preserve_extreme_values(database):
    last_second, after_last = database.execute(
        "SELECT CAST(strftime('%s','9999-12-31 23:59:59') AS INTEGER), "
        "CAST(strftime('%s','9999-12-31 23:59:59') AS INTEGER)+1").fetchone()
    assert database.execute("SELECT datetime(?,'unixepoch')", (last_second,)).fetchone() == ("9999-12-31 23:59:59",)
    assert database.execute("SELECT datetime(?,'unixepoch')", (after_last,)).fetchone() == (None,)
    assert database.execute(COUNT).fetchone() == (0,)
    assert database.execute(RAW_COUNT).fetchone() == (2,)
    # Actual missing values remain outside both counts.
    assert database.execute("SELECT COUNT(*) FROM reviews WHERE raw_epoch IS NULL").fetchone() == (1,)


@pytest.mark.parametrize("profile", [
    RANGE,
    GROUPED,
    "SELECT MIN(raw_epoch) AS arbitrary_label,MAX(raw_epoch) AS opposite_label FROM reviews",
    "SELECT MIN(r.raw_epoch),MAX(r.raw_epoch) FROM reviews AS r",
    "SELECT MAX(raw_epoch) newest,MIN(raw_epoch) oldest,COUNT(*) FROM reviews",
])
def test_unfiltered_same_field_ranges_warn_and_future_scalar_answer_requires_repair(database, profile):
    raw = receipt(database, profile, 1)
    query = assess_query(CONTRACT, COUNT, [raw])
    warning, = issues(query)
    assert warning["confidence"] == "high" and warning["evidence_ids"] == ["Q0:O1"]
    assert not issues(query, "blocking_issues")  # Exploration still executes.
    assert "assumed unit" in warning["message"] and "NULL" in warning["message"]
    assert "strftime('%s'" in warning["message"] and "neither the unit nor the correct count" in warning["message"]
    counted = receipt(database, COUNT, 2)
    blocked, = issues(assess_answer(CONTRACT, "0", [raw, counted]), "blocking_issues")
    assert set(blocked["evidence_ids"]) == {"Q0:O1", "Q0:O2"}


@pytest.mark.parametrize("scale", [1, 1000, 1000000])
def test_proof_uses_only_the_divisor_in_the_observed_query(scale):
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE events(ticks INTEGER)")
        boundary = db.execute("SELECT CAST(strftime('%s','9999-12-31 23:59:59') AS INTEGER)+1").fetchone()[0]
        db.execute("INSERT INTO events VALUES(?)", (boundary*scale,))
        expression = "ticks" if scale == 1 else f"ticks/{scale}.0"
        count = f"SELECT COUNT(*) FROM events WHERE datetime({expression},'unixepoch') >= '2037-01-01'"
        profile = receipt(db, "SELECT MIN(ticks),MAX(ticks) FROM events", 1)
        assert db.execute(count).fetchone() == (0,)
        assert issues(assess_query(CONTRACT, count, [profile]))[0]["confidence"] == "high"
        wider = count.replace(expression, f"ticks/{scale*1000}.0")
        assert not issues(assess_query(CONTRACT, wider, [profile]))


@pytest.mark.parametrize("profile", [
    RANGE + " WHERE raw_epoch IS NOT NULL",
    RANGE + " LIMIT 1",
    GROUPED + " HAVING COUNT(*)>1",
    "SELECT MIN(raw_epoch/1000.0),MAX(raw_epoch/1000.0) FROM reviews",
    "SELECT MIN(raw_epoch),MAX(other_epoch) FROM reviews",
    "SELECT MIN(other_epoch),MAX(other_epoch) FROM reviews",
    "SELECT raw_epoch FROM reviews LIMIT 10",
    "SELECT MIN(raw_epoch),MAX(raw_epoch) FROM reviews JOIN (SELECT 1) ON 1",
])
def test_filtered_transformed_different_field_and_sample_evidence_are_unknown(database, profile):
    public = receipt(database, profile, 1)
    assert not issues(assess_query(CONTRACT, COUNT, [public]))


def test_other_table_range_cannot_prove_conversion_loss(database):
    database.execute("CREATE TABLE other_reviews AS SELECT * FROM reviews")
    raw = receipt(database, RANGE.replace("FROM reviews", "FROM other_reviews"), 1)
    assert not issues(assess_query(CONTRACT, COUNT, [raw]))


@pytest.mark.parametrize("expression", [
    "raw_epoch/1000000.0", "raw_epoch*1.0/1000", "raw_epoch/-1000", "raw_epoch/0",
])
def test_a_different_or_unrecognized_unit_expression_is_not_certified(database, expression):
    raw = receipt(database, RANGE, 1)
    count = COUNT.replace("raw_epoch/1000.0", expression)
    assert not issues(assess_query(CONTRACT, count, [raw]))


@pytest.mark.parametrize("count", [
    COUNT + " OR raw_epoch>=CAST(strftime('%s','2037-01-01') AS INTEGER)*1000",
    COUNT + " AND raw_epoch<253402300800000",
    COUNT.replace("datetime(raw_epoch/1000.0,'unixepoch')", "COALESCE(datetime(raw_epoch/1000.0,'unixepoch'),'9999-12-31')"),
    COUNT.replace("SELECT COUNT(*)", "SELECT COUNT(*)+1"),
    COUNT.replace("SELECT COUNT(*)", "SELECT raw_epoch,COUNT(*)") + " GROUP BY raw_epoch",
    "WITH source AS (SELECT * FROM reviews) " + COUNT.replace("FROM reviews", "FROM source"),
])
def test_complex_queries_alternatives_and_subset_guards_never_become_high_confidence_vetoes(database, count):
    raw, measured = receipt(database, RANGE, 1), receipt(database, count, 2)
    final = assess_answer(CONTRACT, measured["observation"].splitlines()[-1], [raw, measured])
    assert not issues(final, "blocking_issues")
    assert all(item["confidence"] != "high" for item in issues(final))


def test_a_legal_finite_calendar_year_does_not_need_to_include_out_of_calendar_values(database):
    task = build_task_contract("How many reviews were posted in calendar year 2020?")
    count = COUNT.replace("'2037-01-01'", "'2020-01-01'") + " AND datetime(raw_epoch/1000.0,'unixepoch')<'2021-01-01'"
    assert database.execute(count).fetchone() == (1,)
    public = [receipt(database, RANGE, 1), receipt(database, count, 2)]
    assert not issues(assess_answer(task, "1", public), "blocking_issues")


def test_task_with_an_explicit_upper_year_is_not_an_open_ended_future_count(database):
    task = build_task_contract("How many reviews were posted after 2037 but before 2040?")
    public = [receipt(database, RANGE, 1), receipt(database, COUNT, 2)]
    assert not issues(assess_answer(task, "0", public), "blocking_issues")


def test_a_new_raw_comparison_supersedes_the_earlier_calendar_limited_count(database):
    public = [receipt(database, RANGE, 1), receipt(database, COUNT, 2), receipt(database, RAW_COUNT, 3)]
    assert not issues(assess_answer(CONTRACT, "2", public), "blocking_issues")
    assert not issues(assess_query(CONTRACT, RAW_COUNT, public))


def test_ranges_with_no_nonnull_numeric_values_do_not_establish_calendar_loss(database):
    database.execute("DELETE FROM reviews WHERE raw_epoch IS NOT NULL")
    raw = receipt(database, RANGE, 1)
    assert not issues(assess_query(CONTRACT, COUNT, [raw]))
