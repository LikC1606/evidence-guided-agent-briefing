"""Real stdlib API check; not an agent benchmark or an efficacy experiment.

Source contract is observed query->rows, target API is sqlite3 execute + fetch.
A generic enumerator matches output behavior without a hand-coded source->target map.
The action grammar and example inputs are authored; extraction is not learned here.
"""
import hashlib
import itertools
import json
import platform
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TRAIN = ["select name from sample order by id", "select name from sample where id = 99"]
TEST = ["select id, name from sample where id >= 2 order by id", "select count(*) from sample"]


def connection():
    conn = sqlite3.connect(":memory:")
    conn.execute("create table sample (id integer, name text)")
    conn.executemany("insert into sample values (?, ?)", [(1, "alpha"), (2, "beta"), (3, "gamma")])
    return conn


def source(sql):
    # This is the observed old one-call return contract, not target mapping advice.
    conn = connection()
    result = list(conn.execute(sql))
    conn.close()
    return result


# Freeze observed source examples before target adaptation. Held-out outputs are
# only consulted by evaluation after adapter selection.
EXPECTED = {sql: source(sql) for sql in TRAIN + TEST}


def execute_candidate(sql, steps):
    conn = connection()
    value = conn
    receipt = []
    try:
        for step in steps:
            # Generic target action grammar, names intentionally opaque to the learner.
            before = type(value).__name__
            if step == "t0":
                value = value.execute(sql)
            elif step == "t1":
                value = value.fetchone()
            elif step == "t2":
                value = value.fetchall()
            elif step == "t3":
                value = value.rowcount
            receipt.append({"tool": step, "input_type": before, "output_type": type(value).__name__})
        if isinstance(value, (list, tuple, int, str, float, bool)) or value is None:
            return {"ok": True, "output": value, "receipt": receipt}
        return {"ok": False, "error_type": "NotSerializable", "receipt": receipt}
    except (AttributeError, sqlite3.Error, TypeError) as exc:
        return {"ok": False, "error_type": type(exc).__name__, "receipt": receipt}
    finally:
        conn.close()


def matches(steps, cases):
    details = []
    for sql in cases:
        actual = execute_candidate(sql, steps)
        expected = EXPECTED[sql]
        # Python equality preserves tuple/list distinction before JSON serialization.
        details.append({"query": sql, "expected": expected, **actual,
                        "matches": actual["ok"] and actual["output"] == expected})
    return all(item["matches"] for item in details), details


def main():
    tried = []
    selected = None
    for length in (1, 2):
        for seq in itertools.product(("t0", "t1", "t2", "t3"), repeat=length):
            passed, receipts = matches(seq, TRAIN)
            tried.append({"program": list(seq), "training_pass": passed, "receipts": receipts})
            if passed:
                selected = seq
                break
        if selected:
            break
    assert selected is not None
    passed, heldout = matches(selected, TEST)
    one_step_pass = any(item["training_pass"] for item in tried if len(item["program"]) == 1)
    result = {
        "scope": "constructed API shape-change using real sqlite3; no natural task or model success claim",
        "python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
        "source_contract": "one call returns rows; established via authored source examples",
        "target_api": {"t0": "Connection/Cursor.execute", "t1": "Cursor.fetchone", "t2": "Cursor.fetchall", "t3": "Cursor.rowcount"},
        "algorithm": "ordinary breadth-first enumeration, no graph transfer mechanism",
        "probe_cost_definition": "candidate programs times authored training cases; each fresh disposable DB",
        "programs_tested": len(tried), "training_candidate_executions": sum(len(x["receipts"]) for x in tried),
        "source_train_calls": len(TRAIN), "source_test_calls": len(TEST),
        "one_step_training_pass": one_step_pass,
        "adapter": list(selected), "heldout_pass": passed, "heldout": heldout,
        "trials": tried,
        "conclusion": "Simple enumeration solves this one-to-many adaptation. Feasibility only; it supplies no advantage for a proposed relation-transfer method.",
        "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    }
    (ROOT / "raw-result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({k: result[k] for k in ("programs_tested", "training_candidate_executions", "one_step_training_pass", "adapter", "heldout_pass", "conclusion")}, ensure_ascii=False))

if __name__ == "__main__":
    main()
