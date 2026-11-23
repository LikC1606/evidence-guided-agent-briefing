#!/usr/bin/env python3
"""Grade paired rollouts on all 1,534 questions of BIRD dev_20240627."""

from __future__ import annotations

import argparse
import ast
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from itertools import combinations, product
import math
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import time
from types import FunctionType
from urllib.request import urlopen

import ecc_matched_stage as common


OFFICIAL_REV = "faf754671f5b850e1b4d1ff870db37a6a2480df6"
OFFICIAL_SOURCE = ("https://raw.githubusercontent.com/AlibabaResearch/DAMO-ConvAI/"
                   + OFFICIAL_REV + "/bird/llm/src/evaluation.py")
OFFICIAL_SHA256 = "2f591e559dc2d97e5b35d5b656e80b0c2edf968f0bb5a78ddfd1d88b4bbbc472"
DATASET_HASHES = {
    "dev.json": "630272f2b1c44d8cef2c3b246f623355cf0bbc1e832c81061df895530dfc2f06",
    "dev.sql": "42087d70ed96496b2746a7453e530155076564df127acd1e87d5fa710b6a3805",
}
TIE_FILE = "dev_tied_append.json"
TIE_SHA256 = "872beb775ae240a5cb56cf1e8e5ddeaf2955867af7b483b8df243780eacd5ec0"
DIFFICULTY = {"simple": 925, "moderate": 464, "challenging": 145}
QUESTIONS = 1534
ARMS = ("guard", "generic_retry", "targeted_ecc", "independent_probe")
COSTS = ("model_calls", "environment_queries", "prompt_tokens", "completion_tokens")
STATUSES = ("correct", "wrong_result", "no_submission", "prediction_error", "prediction_timeout",
            "reference_error", "reference_timeout")


def official_function(path: Path):
    source = path.read_bytes()
    if sha256(source).hexdigest() != OFFICIAL_SHA256:
        raise ValueError(f"Official evaluator hash does not match {OFFICIAL_REV}: {path}")
    # Compile exactly the pinned scoring function without the upstream CLI or func_timeout dependency.
    node, = (node for node in ast.parse(source).body
             if isinstance(node, ast.FunctionDef) and node.name == "execute_sql")
    globals_ = {"sqlite3": sqlite3}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), globals_)
    return globals_["execute_sql"]


def pin_official(args) -> None:
    if args.out.exists():
        official_function(args.out)
    else:
        with urlopen(OFFICIAL_SOURCE, timeout=20) as response:
            source = response.read()
        if sha256(source).hexdigest() != OFFICIAL_SHA256:
            raise ValueError("Downloaded evaluator differs from the pinned digest")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("xb") as stream:
            stream.write(source)
    print(f"Pinned BIRD evaluator {OFFICIAL_REV} at {args.out}")


def dataset(root: Path, db_root: Path | None) -> tuple[dict, dict, dict]:
    expected_hashes = {filename: common.digest(root / filename) for filename in DATASET_HASHES}
    if expected_hashes != DATASET_HASHES:
        raise ValueError(f"Expected the original BIRD dev_20240627 files at {root}")
    labels = common.read_json(root / "dev.json")
    gold_lines = (root / "dev.sql").read_text(encoding="utf-8").splitlines()
    if len(labels) != QUESTIONS or len(gold_lines) != QUESTIONS:
        raise ValueError("Unexpected BIRD dev cohort size")
    if Counter(task["difficulty"] for task in labels) != DIFFICULTY:
        raise ValueError("Unexpected BIRD dev difficulty counts")
    difficulties = {task["question_id"]: task["difficulty"] for task in labels}
    databases = {task["db_id"] for task in labels}
    if len(databases) != 11 or set(difficulties) != set(range(QUESTIONS)):
        raise ValueError("Unexpected BIRD dev database or question IDs")
    task_index = {}
    for qid, (task, line) in enumerate(zip(labels, gold_lines)):
        sql, db_id = line.rsplit("\t", 1)
        if (task["question_id"], task["db_id"], task["SQL"].strip()) != (qid, db_id, sql.strip()):
            raise ValueError(f"BIRD JSON and official gold SQL disagree for question {qid}")
        task_index[qid] = {"db_id": db_id, "difficulty": difficulties[qid], "gold": sql.strip()}
    files = {db_id: (db_root or root / "dev_databases") / db_id / f"{db_id}.sqlite" for db_id in sorted(databases)}
    for db_id, path in files.items():
        if not path.is_file():
            raise FileNotFoundError(f"Missing BIRD database for {db_id}: {path}")
        wal = path.with_name(path.name + "-wal")
        if wal.exists() and wal.stat().st_size:
            raise ValueError(f"BIRD snapshot has a nonempty WAL: {wal}")
    tie_path = root / TIE_FILE
    if common.digest(tie_path) != TIE_SHA256:
        raise ValueError(f"Supplemental BIRD release file differs: {tie_path}")
    alternatives = common.read_json(tie_path)
    if len(alternatives) != 42 or len({item["question_id"] for item in alternatives}) != 42:
        raise ValueError("Unexpected BIRD tied alternatives inventory")
    tie_metadata = {"sha256": TIE_SHA256, "released_alternatives": len(alternatives),
                    "changed_question_ids": [], "changed_evidence_ids": [], "same_sql_ids": []}
    for alternative in alternatives:
        qid = alternative["question_id"]
        main = labels[qid]
        if any(alternative[key] != main[key] for key in ("question_id", "db_id", "difficulty")):
            raise ValueError(f"Tied alternative identity differs for BIRD question {qid}")
        for field in ("question", "evidence"):
            if alternative[field] != main[field]:
                tie_metadata[f"changed_{field}_ids"].append(qid)
        alt_sql = alternative["SQL"].strip()
        if alt_sql == task_index[qid]["gold"]:
            tie_metadata["same_sql_ids"].append(qid)
        else:
            task_index[qid]["tie_gold"] = alt_sql
    return task_index, files, tie_metadata


class ReadOnlyExecution:
    """Provides the connection/cursor calls used by the pinned evaluator."""

    def __init__(self, timeout: float) -> None:
        self.deadline = time.monotonic() + timeout
        self.conn: sqlite3.Connection | None = None
        self.phase = ""
        self.timed_out = False

    def connect(self, db_path):
        uri = Path(db_path).resolve().as_uri() + "?mode=ro&immutable=1"
        self.conn = sqlite3.connect(uri, uri=True, timeout=5)
        self.conn.execute("PRAGMA query_only=ON")
        self.conn.set_authorizer(common.read_only_action)
        self.conn.set_progress_handler(self.expired, 10_000)
        return self

    def expired(self) -> bool:
        self.timed_out = time.monotonic() >= self.deadline
        return self.timed_out

    def cursor(self):
        self.cur = self.conn.cursor()
        return self

    def execute(self, sql: str):
        self.phase = "prediction" if not self.phase else "reference"
        if self.expired():
            raise sqlite3.OperationalError("BIRD EX deadline exceeded")
        self.cur.execute(sql)

    def fetchall(self):
        return self.cur.fetchall()

    def close(self):
        if self.conn is not None:
            self.conn.close()


def load_run(root: Path, db_hashes: dict) -> tuple[dict, str]:
    frozen = common.read_json(root / "freeze.json")
    if (frozen["release"], frozen["source_json_sha256"], frozen["tasks"], frozen["sqlite"], frozen["databases"]) != (
        "dev_20240627", DATASET_HASHES["dev.json"], QUESTIONS, sqlite3.sqlite_version, sorted(db_hashes)
    ):
        raise ValueError(f"Rollout freeze differs from the BIRD evaluation: {root}")
    for filename, expected in frozen["files"].items():
        if common.digest(root / filename) != expected:
            raise ValueError(f"Frozen rollout file changed: {filename}")
    if common.digest(common.SOURCE) != frozen["files"][common.SOURCE.name]:
        raise ValueError("Scorer depends on a different SQLite tool version from rollout")
    schemas = common.read_json(root / "schemas.json")
    if db_hashes != {db_id: info["sha256"] for db_id, info in schemas.items()}:
        raise ValueError("Rollout and evaluation database snapshots differ")
    return frozen, common.digest(root / "freeze.json")


def verify_trace(row: dict, freeze: dict, path: Path) -> None:
    shared = row["shared_trace"]
    children = row["continuations"]
    guard_sql = row["arms"]["guard"]["sql"]
    if not shared or list(row["rule_messages"]) != row["fork_trigger"]:
        raise ValueError(f"Shared trace or review trigger missing in {path}")
    expected = set()
    if guard_sql is not None and len(shared) < freeze["calls"]:
        expected.add("independent_probe")
        if row["fork_trigger"]:
            expected.update(("generic_retry", "targeted_ecc"))
    if set(children) != expected or any(not trace for trace in children.values()):
        raise ValueError(f"Policy continuations do not match the shared fork in {path}")
    for arm, outcome in row["arms"].items():
        events = shared + children.get(arm, [])
        costs = dict(model_calls=len(events), environment_queries=sum(event["executed"] for event in events))
        costs.update({key: sum(event["usage"][key] for event in events) for key in COSTS[2:]})
        last = events[-1]
        final_sql = last["content"] if last.get("decision") == "submitted" else (None if arm == "guard" else guard_sql)
        if (any(outcome[key] != value for key, value in costs.items())
                or costs["model_calls"] > freeze["calls"] or costs["environment_queries"] > freeze["sql"]
                or outcome["sql"] != final_sql):
            raise ValueError(f"Policy totals or submitted SQL differ from the trace in {path} {arm}")


def ingest_rows(root: Path, tasks: dict, frozen: dict, identity: str, allow_partial: bool) -> dict:
    paths = {path.stem: path for path in (root / "rows").glob("*.json")}
    expected = {str(qid) for qid in tasks}
    absent, extras = expected - paths.keys(), paths.keys() - expected
    if extras or not paths or (absent and not allow_partial):
        raise ValueError(f"Unexpected rollout inventory: {len(paths)} rows, {len(absent)} absent, {len(extras)} extra")
    rows = {}
    for qid in sorted(map(int, paths)):
        path = paths[str(qid)]
        row = common.read_json(path)
        task = tasks[qid]
        if (type(row.get("question_id")) is not int or row["question_id"] != qid
                or row.get("db_id") != task["db_id"] or row.get("freeze_sha256") != identity
                or set(row.get("arms", {})) != set(ARMS)):
            raise ValueError(f"Wrong BIRD rollout identity or arms in {path}")
        trigger = row.get("fork_trigger")
        if not isinstance(trigger, list) or any(not isinstance(code, str) or not code.strip() for code in trigger):
            raise ValueError(f"Expected fork_trigger issue codes in {path}")
        for arm in ARMS:
            stats = row["arms"][arm]
            sql = stats["sql"]
            if sql is not None and (not isinstance(sql, str) or not sql.strip()):
                raise ValueError(f"Expected nonempty SQL or null in {path} {arm}")
            if any(type(stats.get(key)) is not int or stats[key] < 0 for key in COSTS):
                raise ValueError(f"Invalid rollout costs in {path} {arm}")
        verify_trace(row, frozen, path)
        rows[qid] = {**row, "receipt_sha256": common.digest(path)}
    return rows


def init_grader(source: Path, timeout: float) -> None:
    global _grader, _timeout
    _grader = official_function(source)
    _timeout = timeout


def grade_sql(predicted: str | None, gold: str, db_path: Path) -> dict:
    if predicted is None:
        return {"status": "no_submission", "correct": False}
    connection = ReadOnlyExecution(_timeout)
    try:
        wrapped = FunctionType(_grader.__code__, {"sqlite3": connection})
        correct = bool(wrapped(predicted, gold, str(db_path)))
    except (sqlite3.Error, ValueError, OverflowError) as error:
        if not connection.phase:
            raise RuntimeError(f"Could not start BIRD EX on {db_path}") from error
        suffix = "timeout" if connection.timed_out else "error"
        return {"status": f"{connection.phase}_{suffix}", "correct": False, "error": str(error)}
    finally:
        connection.close()
    return {"status": "correct" if correct else "wrong_result", "correct": correct}


def grade_row(job) -> dict:
    qid, task, path, row = job
    by_sql = {}
    arms = {}
    for arm in ARMS:
        prediction = row["arms"][arm]
        sql = prediction["sql"]
        if sql not in by_sql:
            verdict = grade_sql(sql, task["gold"], path)
            if "tie_gold" in task and verdict["status"] in ("wrong_result", "reference_error", "reference_timeout"):
                verdict["tie_alternative"] = grade_sql(sql, task["tie_gold"], path)
            by_sql[sql] = verdict
        arms[arm] = {
            **by_sql[sql],
            "sql_sha256": sha256(sql.encode()).hexdigest() if sql is not None else None,
            **{key: prediction[key] for key in COSTS},
        }
    return {"question_id": qid, "db_id": task["db_id"], "difficulty": task["difficulty"],
            "receipt_sha256": row["receipt_sha256"], "fork_trigger": row["fork_trigger"], "arms": arms}


def cluster_signflip(deltas: dict[str, int]) -> float:
    observed = abs(sum(deltas.values()))
    alternatives = (sum(value * sign for value, sign in zip(deltas.values(), signs))
                    for signs in product((-1, 1), repeat=len(deltas)))
    return sum(abs(value) >= observed for value in alternatives) / 2 ** len(deltas)


def summarize(rows: list[dict], cluster_test: bool = False) -> dict:
    size = len(rows)
    report = {"n": size, "arms": {}, "paired": {}}
    for arm in ARMS:
        measures = [row["arms"][arm] for row in rows]
        outcomes = Counter(item["status"] for item in measures)
        totals = {field: sum(item[field] for item in measures) for field in COSTS}
        totals["total_tokens"] = totals["prompt_tokens"] + totals["completion_tokens"]
        report["arms"][arm] = {
            "correct": outcomes["correct"], "execution_accuracy_pct": 100 * outcomes["correct"] / size,
            "outcomes": {status: outcomes[status] for status in STATUSES},
            "cost_totals": totals, "cost_per_question": {field: total / size for field, total in totals.items()},
        }
    for base, treatment in combinations(ARMS, 2):
        wins = losses = both_correct = 0
        by_db = defaultdict(int)
        for row in rows:
            baseline = row["arms"][base]["correct"]
            treated = row["arms"][treatment]["correct"]
            wins += treated and not baseline
            losses += baseline and not treated
            both_correct += baseline and treated
            by_db[row["db_id"]] += int(treated) - int(baseline)
        base_cost = report["arms"][base]["cost_totals"]
        test_cost = report["arms"][treatment]["cost_totals"]
        comparison = {
            "wins": wins, "losses": losses, "ties": size - wins - losses, "both_correct": both_correct,
            "both_incorrect": size - wins - losses - both_correct,
            "execution_accuracy_delta_pp": 100 * (wins - losses) / size,
            "cost_delta": {field: test_cost[field] - base_cost[field] for field in test_cost},
        }
        if cluster_test:
            comparison["db_score_deltas"] = dict(sorted(by_db.items()))
            comparison["db_cluster_signflip_p_two_sided"] = cluster_signflip(by_db)
        report["paired"][f"{treatment}_vs_{base}"] = comparison
    return report


def provenance(args, db_paths: dict) -> dict:
    return {
        "dataset": "BIRD dev_20240627", "dataset_sha256": DATASET_HASHES,
        "sqlite": sqlite3.sqlite_version, "timeout_seconds_per_sql_pair": args.timeout,
        "official_evaluator": {"revision": OFFICIAL_REV, "source_url": OFFICIAL_SOURCE, "sha256": OFFICIAL_SHA256},
        "database_sha256": {db_id: common.digest(path) for db_id, path in db_paths.items()},
        "scorer_sha256": common.digest(Path(__file__)),
    }


def map_jobs(function, jobs: list, args) -> list:
    init_grader(args.official, args.timeout)
    if args.workers == 1:
        return list(map(function, jobs))
    with ProcessPoolExecutor(max_workers=args.workers, initializer=init_grader,
                             initargs=(args.official, args.timeout)) as executor:
        result = []
        for row in executor.map(function, jobs, chunksize=4):
            result.append(row)
            if len(result) % 200 == 0:
                print(f"Graded {len(result)}/{len(jobs)} questions", flush=True)
        return result


def score(args) -> None:
    tasks, files, ties = dataset(args.dataset, args.db_root)
    evidence = provenance(args, files)
    frozen, identity = load_run(args.run, evidence["database_sha256"])
    receipts = ingest_rows(args.run, tasks, frozen, identity, args.allow_partial)
    jobs = [(qid, tasks[qid], files[tasks[qid]["db_id"]], row) for qid, row in receipts.items()]
    rows = map_jobs(grade_row, jobs, args)
    forked = [row for row in rows if row["fork_trigger"]]
    report = {
        **evidence, "expected_n": QUESTIONS, "complete": len(rows) == QUESTIONS,
        "rollout_freeze_sha256": identity, "model": frozen["model"],
        "missing_question_ids": sorted(tasks.keys() - receipts.keys()),
        "overall": summarize(rows, cluster_test=True),
        "by_difficulty": {}, "by_database": {},
        "fork": {
            "count": len(forked), "by_code": dict(Counter(code for row in forked for code in set(row["fork_trigger"]))),
            "guard_correct": sum(row["arms"]["guard"]["correct"] for row in forked),
            "guard_incorrect": sum(not row["arms"]["guard"]["correct"] for row in forked),
            "triggered": summarize(forked) if forked else None,
        },
    }
    for field, group_name in (("difficulty", "by_difficulty"), ("db_id", "by_database")):
        groups = defaultdict(list)
        for row in rows:
            groups[row[field]].append(row)
        report[group_name] = {key: summarize(group, cluster_test=(field == "difficulty"))
                              for key, group in sorted(groups.items())}
    report["supplemental_released_ties"] = summarize_ties(rows, ties)
    row_output = args.run / "bird-ex-scored.json"
    common.write_json(row_output, rows)
    report["scored_rows_sha256"] = common.digest(row_output)
    common.write_json(args.run / "bird-ex-summary.json", report)
    for arm, outcome in report["overall"]["arms"].items():
        print(f"{arm}: {outcome['correct']}/{len(rows)} ({outcome['execution_accuracy_pct']:.2f}% EX)")


def summarize_ties(rows: list[dict], ties: dict) -> dict:
    augmented = []
    added = {arm: [] for arm in ARMS}
    for row in rows:
        arms = {}
        for arm, value in row["arms"].items():
            alternative = value.get("tie_alternative", {})
            if alternative.get("correct"):
                added[arm].append(row["question_id"])
                arms[arm] = {**value, **alternative}
            else:
                arms[arm] = value
        augmented.append({**row, "arms": arms})
    return {**ties, "added_correct_ids": added, "overall": summarize(augmented, cluster_test=True)}


def audit_gold(job) -> dict:
    qid, task, path = job
    out = {"question_id": qid, **grade_sql(task["gold"], task["gold"], path)}
    if "tie_gold" in task:
        out["tie_alternative"] = grade_sql(task["tie_gold"], task["tie_gold"], path)
    return out


def verify_official(args) -> None:
    # Compare our adapted connection to the original connection on a disposable SQLite fixture.
    args.out.parent.mkdir(parents=True, exist_ok=True)
    direct = official_function(args.official)
    init_grader(args.official, args.timeout)
    cases = (
        ("same multicolumn rows", "SELECT a,b FROM sample", "SELECT a,b FROM sample", True),
        ("row order is immaterial", "SELECT a,b FROM sample ORDER BY a DESC", "SELECT a,b FROM sample", True),
        ("duplicate rows collapse", "SELECT DISTINCT a,b FROM sample", "SELECT a,b FROM sample", True),
        ("column order is significant", "SELECT b,a FROM sample", "SELECT a,b FROM sample", False),
        ("numeric exactness", "SELECT a+0.00001 FROM sample", "SELECT a FROM sample", False),
        ("NULL equals NULL", "SELECT NULL", "SELECT NULL", True),
        ("both empty regardless of columns", "SELECT a FROM sample WHERE 0", "SELECT a,b FROM sample WHERE 0", True),
        ("invalid prediction", "SELECT missing FROM sample", "SELECT a FROM sample", False),
        ("invalid reference", "SELECT a FROM sample", "SELECT missing FROM sample", False),
    )
    fixture = []
    with TemporaryDirectory(prefix=".bird-ex-parity-", dir=args.out.parent) as temp:
        path = Path(temp) / "grading.sqlite"
        conn = sqlite3.connect(path)
        try:
            conn.executescript("CREATE TABLE sample (a, b); INSERT INTO sample VALUES (1,'one'),(2,'two'),(1,'one');")
        finally:
            conn.close()
        for name, sql, gold, expected in cases:
            try:
                official = bool(direct(sql, gold, str(path)))
            except sqlite3.Error:
                # Upstream execute_model records any SQLite exception as EX=0.
                official = False
            verdict = grade_sql(sql, gold, path)
            if official != expected or verdict["correct"] != official:
                raise ValueError(f"Official grader parity failed: {name}")
            fixture.append({"case": name, "official_ex": int(official), "wrapped_ex": int(verdict["correct"]),
                            "status": verdict["status"]})
    tasks, files, ties = dataset(args.dataset, args.db_root)
    evidence = provenance(args, files)
    jobs = [(qid, task, files[task["db_id"]]) for qid, task in tasks.items()]
    rows = map_jobs(audit_gold, jobs, args)
    failures = [row for row in rows if not row["correct"]]
    alternate_failures = [{"question_id": row["question_id"], **row["tie_alternative"]}
                          for row in rows if "tie_alternative" in row and not row["tie_alternative"]["correct"]]
    ties["alternate_failures"] = alternate_failures
    common.write_json(args.out, {**evidence, "fixture_parity": fixture, "reference_self_match": len(rows) - len(failures),
                                 "reference_total": len(rows), "reference_failures": failures,
                                 "supplemental_released_ties": ties})
    print(f"Verified parity on {len(fixture)} fixtures and {len(rows) - len(failures)}/{len(rows)} self matches")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(required=True)
    pin = subcommands.add_parser("pin-official", help="Archive the immutable upstream evaluation script")
    pin.add_argument("--out", type=Path, required=True)
    pin.set_defaults(command=pin_official)
    evaluate = subcommands.add_parser("score", help="Grade and summarize archived policy rollouts")
    evaluate.add_argument("--run", type=Path, required=True)
    evaluate.add_argument("--allow-partial", action="store_true", help="Report an incomplete smoke subset")
    evaluate.set_defaults(command=score)
    validate = subcommands.add_parser("verify-official", help="Test result-set parity and every reference query")
    validate.add_argument("--out", type=Path, required=True)
    validate.set_defaults(command=verify_official)
    for command in (evaluate, validate):
        command.add_argument("--dataset", type=Path, required=True)
        command.add_argument("--db-root", type=Path, help="Override dev_databases within the dataset directory")
        command.add_argument("--official", type=Path, required=True, help="Pinned upstream evaluator file")
        command.add_argument("--workers", type=int, default=4)
        command.add_argument("--timeout", type=float, default=30.0, help="SQLite seconds for each EX comparison")
    args = parser.parse_args()
    if hasattr(args, "workers") and (args.workers <= 0 or not math.isfinite(args.timeout) or args.timeout <= 0):
        parser.error("--workers and --timeout must be positive")
    args.command(args)


if __name__ == "__main__":
    main()
