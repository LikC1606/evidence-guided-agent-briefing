"""Only evidenced, unqualified inner projections warrant a scope discussion."""

from copy import deepcopy
import sqlite3

import pytest

from scripts.database_task_contract import assess_query, build_task_contract, implicit_outer_projection
from egab import EGAB
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, prompt_request, reply


@pytest.fixture
def database():
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE catalog(ref_id TEXT, enabled INTEGER)")
        db.execute("CREATE TABLE events(id INTEGER PRIMARY KEY, ref_id TEXT)")
        db.executemany("INSERT INTO catalog VALUES (?, ?)", [("A", 1), ("B", 0)])
        db.executemany("INSERT INTO events VALUES (?, ?)", [(1, "A"), (2, "B")])
        db.execute("CREATE TABLE catalog_with_id(id TEXT, enabled INTEGER)")
        db.executemany("INSERT INTO catalog_with_id VALUES (?, ?)", [("A", 1), ("B", 0)])
        yield db


def schema(db, table, source_id):
    return {"source_id": source_id, "schema": {
        "kind": "table_schema", "table": table, "complete": True,
        "columns": [{"name": row[1], "type": row[2]} for row in db.execute(f"PRAGMA table_info({table})")],
    }}


def evidence(db):
    return [schema(db, "catalog", "Q0:O1"), schema(db, "events", "Q0:O2"),
            schema(db, "catalog_with_id", "Q0:O3")]


BAD = "SELECT e.id FROM events e WHERE e.ref_id IN (SELECT id FROM catalog WHERE enabled=1)"


def test_timeout_consultation_explains_scope_using_both_complete_schemas(database):
    model = Model(reply('Suggested query: SELECT ref_id, enabled FROM catalog LIMIT 5;', ['O1', 'O2']))
    with EGAB(model).start('Count matching events.', environment_id='clbench-database') as session:
        observe_sql(session, database, 'PRAGMA table_info(catalog)')
        observe_sql(session, database, 'PRAGMA table_info(events)')
        session.observe(action={'action': 'QUERY', 'content': BAD},
                        observation='Query result:\n\nERROR: Query timed out after 10 seconds')
        result = session.brief()
        assert result.status == 'ok' and result.cost['model_calls'] == 1
        request = prompt_request(model)
        assert 'KNOWN OBSTACLE (error)' in request
        assert 'implicit correlated subquery' in request and '`events.id`' in request
        assert session.observation_count == 3


def test_unqualified_inner_projection_really_binds_outer_column(database):
    warning = implicit_outer_projection(BAD, evidence(database))
    assert warning["code"] == "implicit_outer_projection"
    assert warning["confidence"] == "medium"
    assert warning["evidence_ids"] == ["Q0:O1", "Q0:O2"]
    assert "`events.id`" in warning["message"]
    assert "`catalog`" in warning["message"]
    assert any("CORRELATED LIST SUBQUERY" in row[3]
               for row in database.execute("EXPLAIN QUERY PLAN " + BAD))
    assert database.execute(BAD).fetchall() == []
    correct = "SELECT e.id FROM events e WHERE e.ref_id IN (SELECT c.ref_id FROM catalog c WHERE c.enabled=1)"
    assert database.execute(correct).fetchall() == [(1,)]
    assert implicit_outer_projection(correct, evidence(database)) is None


def test_the_same_name_resolution_can_also_turn_membership_into_a_tautology(database):
    sql = "SELECT e.id FROM events e WHERE e.id IN (SELECT id FROM catalog WHERE enabled=1)"
    assert database.execute(sql).fetchall() == [(1,), (2,)]
    assert implicit_outer_projection(sql, evidence(database))


@pytest.mark.parametrize("sql,expected", [
    # Existing inner columns take precedence over outer columns.
    ("SELECT e.id FROM events e WHERE e.ref_id IN (SELECT id FROM catalog_with_id WHERE enabled=1)", [(1,)]),
    # Explicit inner and outer projections preserve the caller's scope choice.
    ("SELECT e.id FROM events e WHERE e.ref_id IN (SELECT c.ref_id FROM catalog c WHERE c.enabled=1)", [(1,)]),
    ("SELECT e.id FROM events e WHERE e.id IN (SELECT e.id FROM catalog WHERE enabled=1)", [(1,), (2,)]),
    # Correlation itself is legal and cannot be treated as an error.
    ("SELECT e.id FROM events e WHERE EXISTS (SELECT 1 FROM catalog c WHERE c.ref_id=e.ref_id AND c.enabled=1)", [(1,)]),
    # CTEs and derived aliases can replace a table's published column names.
    ("WITH catalog(id,enabled) AS (VALUES ('A',1)) SELECT e.id FROM events e WHERE e.ref_id IN (SELECT id FROM catalog WHERE enabled=1)", [(1,)]),
    ("SELECT e.id FROM events e WHERE e.ref_id IN (SELECT id FROM (SELECT ref_id AS id, enabled FROM catalog) c WHERE enabled=1)", [(1,)]),
    # SQLite supplies these columns even though PRAGMA does not list them.
    *[(f"SELECT e.id FROM events e WHERE e.id IN (SELECT {name} FROM catalog WHERE enabled=1)", [(1,)])
      for name in ("rowid", "_rowid_", "oid")],
    ("SELECT e.id FROM events e WHERE e.ref_id IN (SELECT ref_id AS id FROM catalog WHERE enabled=1)", [(1,)]),
])
def test_legal_or_unrecognized_scopes_are_not_flagged(database, sql, expected):
    assert database.execute(sql).fetchall() == expected
    assert implicit_outer_projection(sql, evidence(database)) is None


@pytest.mark.parametrize("sql,error", [
    ("SELECT e.id FROM events e, events f WHERE e.ref_id IN (SELECT id FROM catalog WHERE enabled=1)", "ambiguous column name"),
    ("SELECT e.id FROM events e WHERE e.ref_id IN (SELECT max(id) FROM catalog WHERE enabled=1)", "misuse of aggregate"),
])
def test_ambiguous_sources_and_aggregate_scope_errors_are_not_called_outer_bindings(database, sql, error):
    with pytest.raises(sqlite3.OperationalError, match=error):
        database.execute(sql)
    assert implicit_outer_projection(sql, evidence(database)) is None


def test_function_argument_commas_do_not_look_like_multiple_from_sources(database):
    sql = BAD + " AND instr(e.ref_id, 'A')>0"
    assert database.execute(sql).fetchall() == []
    assert implicit_outer_projection(sql, evidence(database))


@pytest.mark.parametrize("change", ["incomplete", "stale", "truncated", "error", "terminal", "missing_source", "missing_outer"])
def test_missing_current_complete_schema_proof_stays_unknown(database, change):
    observed = evidence(database)
    if change == "incomplete":
        observed[0]["schema"]["complete"] = False
    elif change == "stale":
        observed[0]["status"] = "stale"
    elif change == "truncated":
        observed[0]["truncated"] = True
    elif change == "error":
        observed[0]["outcome"] = "error"
    elif change == "terminal":
        observed[0]["instance_complete"] = True
    elif change == "missing_source":
        observed[0].pop("source_id")
    else:
        observed.pop(1)
    assert implicit_outer_projection(BAD, observed) is None


def test_absent_column_on_both_scopes_is_not_reported_as_an_outer_binding(database):
    sql = BAD.replace("SELECT id FROM catalog", "SELECT nonexistent FROM catalog")
    with pytest.raises(sqlite3.OperationalError, match="no such column"):
        database.execute(sql)
    assert implicit_outer_projection(sql, evidence(database)) is None


def test_conflicting_complete_schemas_do_not_prove_an_absence(database):
    observed = evidence(database)
    conflict = deepcopy(observed[0])
    conflict["source_id"] = "Q0:O4"
    conflict["schema"]["columns"].append({"name": "id", "type": "TEXT"})
    assert implicit_outer_projection(BAD, [*observed, conflict]) is None


def test_repeated_schema_sources_are_deduplicated_in_the_issue(database):
    observed = evidence(database)
    warning = implicit_outer_projection(BAD, observed + [deepcopy(observed[0])])
    assert warning["evidence_ids"] == ["Q0:O1", "Q0:O2"]


def test_the_recognizer_uses_observed_names_instead_of_special_casing_id(database):
    database.execute("CREATE TABLE messages(message_key INTEGER, topic TEXT)")
    database.execute("CREATE TABLE topics(topic TEXT, enabled INTEGER)")
    sql = "SELECT m.topic FROM messages AS m WHERE m.topic IN (SELECT message_key FROM topics t WHERE t.enabled=1)"
    warning = implicit_outer_projection(sql, [schema(database, "messages", "O1"), schema(database, "topics", "O2")])
    assert warning["evidence_ids"] == ["O2", "O1"]
    assert "`messages.message_key`" in warning["message"]


def test_assess_query_exposes_only_a_warning_with_the_schema_source_ids(database):
    receipts = []
    for table, source_id in (("catalog", "Q0:O1"), ("events", "Q0:O2")):
        rows = database.execute(f"PRAGMA table_info({table})").fetchall()
        observation = "Query result:\n\ncid | name | type | notnull | dflt_value | pk\n----+------+-------+---------+------------+---\n"
        observation += "\n".join(" | ".join("NULL" if item is None else str(item) for item in row) for row in rows)
        receipts.append({"evidence_id": source_id,
                         "action": {"action": "QUERY", "content": f"PRAGMA table_info({table})"},
                         "observation": observation})
    audit = assess_query(build_task_contract("How many events belong to an enabled catalog item?"), BAD, receipts)
    warning = next(item for item in audit["warnings"] if item["code"] == "implicit_outer_projection")
    assert warning["evidence_ids"] == ["Q0:O1", "Q0:O2"]
    assert not audit["blocking_issues"]
