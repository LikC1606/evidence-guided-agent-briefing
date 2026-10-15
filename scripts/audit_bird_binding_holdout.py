#!/usr/bin/env python3
"""Audit saved requests/scores; replay only the lone fenced-SQL delivery failure."""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import run_bird_binding_holdout as run
import run_bird_binding_holdout_westlake_recovery as recovery


def main():
    frozen = run.read(run.FROZEN / "manifest.json")
    target = recovery.RECOVERY
    binding = run.read(target / "manifest.json")
    amendment = run.read(target / "technical-amendment.json")
    paths = [run.FROZEN / "manifest.json", target / "manifest.json", target / "technical-amendment.json",
             target / "results.json", target / "summary.json", recovery.FAILED / "manifest.json",
             recovery.FAILED / "results.json", recovery.FAILED / "summary.json", Path(__file__).resolve()]
    for name, expected in frozen["source_files_sha256"].items():
        run.require(run.sha(run.ROOT / name) == expected, "Frozen source changed: " + name)
    for name, expected in frozen["frozen_artifact_sha256"].items():
        path = run.FROZEN / name
        run.require(run.sha(path) == expected, "Frozen artifact changed: " + name)
        paths.append(path)
    for name, expected in binding["execution_files_sha256"].items():
        run.require(run.sha(run.ROOT / name) == expected, "Runner implementation changed: " + name)
    run.require(amendment["recovery_wrapper_sha256"] == run.sha(Path(recovery.__file__)), "Recovery wrapper changed")
    run.require(amendment["failed_results_sha256"] == run.sha(recovery.FAILED / "results.json"), "Failed batch changed")
    run.require(amendment["failed_manifest_sha256"] == run.sha(recovery.FAILED / "manifest.json"), "Failed binding changed")
    run.require(amendment["frozen_manifest_sha256"] == binding["frozen_manifest_sha256"] == run.sha(run.FROZEN / "manifest.json"), "Manifest lineage mismatch")
    rows = run.read(target / "results.json")
    failed = run.read(recovery.FAILED / "results.json")
    index = {r["cell_id"]: r for r in rows}
    failed_index = {r["cell_id"]: r for r in failed}
    cells = {c["cell_id"]: c for c in frozen["cells"]}
    run.require(len(rows) == len(index) == len(failed) == len(failed_index) == len(cells) == 24,
                "Missing or duplicate recorded cell")
    run.require(set(index) == set(failed_index) == set(cells), "Cell identifiers differ")
    tasks = {t["question_id"]: t for t in run.read(run.FROZEN / "tasks.json")}
    messages = run.read(run.FROZEN / "messages.json")
    for key, row in index.items():
        cell_path = target / key
        request_path = cell_path / "request.json"
        request = run.read(request_path)
        run.require(request == {"model": frozen["model"], "messages": messages[key],
                                "temperature": frozen["temperature"], "max_tokens": frozen["max_tokens"]},
                    "Request differs from frozen payload")
        run.require(request == run.read(recovery.FAILED / key / "request.json"), "Recovery changed request payload")
        run.require(run.value_sha(request) == row["request_sha256"] == failed_index[key]["request_sha256"], "Request hash mismatch")
        run.require(all(row[k] == cells[key][k] for k in ("question_id", "arm")), "Metadata differs")
        run.require(row == run.read(cell_path / "result.json"), "Aggregate differs from per-cell result")
        response_path = cell_path / "response.raw.json"
        run.require(run.sha(response_path) == row["raw_response_sha256"], "Raw response hash mismatch")
        response = run.read(response_path)
        choice = response["choices"][0]
        run.require((choice["message"].get("content") or "") == row["response_text"], "Reply text differs")
        run.require(len(row["transport"]["calls"]) == 1, "Unexpected extra model attempt")
        call = row["transport"]["calls"][0]
        run.require(call["status"] == "response" and call["finish_reason"] == choice["finish_reason"] and call["usage"] == response["usage"], "Service accounting mismatch")
        task = tasks[row["question_id"]]
        run.require(len(row["instances"]) == len(task["instances"]) == 3, "Incomplete instance scores")
        for observed, expected in zip(row["instances"], task["instances"]):
            run.require(observed["case_id"] == expected["case_id"] and observed["expected"] == expected["expected"], "Instance metadata mismatch")
            execution = observed["execution"]
            passed = execution["status"] == "executed" and run.parsing.same_value(execution["value"], expected["expected"])
            run.require(observed["passed"] == passed, "Saved scoring comparison mismatch")
        run.require(row["original_correct"] == row["instances"][0]["passed"] and
                    row["all_instances_correct"] == all(c["passed"] for c in row["instances"]), "Aggregate score mismatch")
        run.require(failed_index[key]["status"] == "service_failure" and failed_index[key]["http_status"] == 404,
                    "First attempt was not an unsupported-model failure")
        paths.extend([request_path, response_path, cell_path / "result.json", recovery.FAILED / key / "request.json"])
    summary = run.read(target / "summary.json")
    reconstructed = run.summarize(rows, frozen)
    run.require(all(summary[name] == value for name, value in reconstructed.items()), "Summary reconstruction differs")

    delivery = [row for row in rows if row["status"] == "delivery_failure"]
    run.require(len(delivery) == 1 and delivery[0]["cell_id"] == "Q154-N", "Expected lone delivery diagnostic changed")
    row = delivery[0]
    match = re.fullmatch(r"\s*```sql\s*\n(.*?)\n```\s*", row["response_text"], re.DOTALL)
    run.require(match is not None, "Saved response is not exactly one SQL fence")
    sql = match.group(1)
    with sqlite3.connect(run.parsing.DATABASE.resolve().as_uri() + "?mode=ro", uri=True) as original:
        with sqlite3.connect(":memory:") as connection:
            original.backup(connection)
            replay = run.score_sql(connection, tasks[154], sql)
    run.require(replay["all_instances_correct"], "Extracted SQL did not pass all instances")
    original_only = [r["cell_id"] for r in rows if r["original_correct"] and not r["all_instances_correct"]]
    threshold_met = len({r["question_id"] for r in rows if r["cell_id"] in original_only}) >= 2
    output = {"status": "passed", "recorded_cells_checked": 24, "saved_instance_scores_checked": 72,
              "frozen_request_payloads_identical_in_recovery": True,
              "original_database_unchanged": run.sha(run.parsing.DATABASE) == frozen["source_files_sha256"][str(run.parsing.DATABASE.relative_to(run.ROOT))],
              "actual_generation_endpoint_attempts": 48, "unsupported_account_404_attempts": 24,
              "successful_model_responses": 24, "model_discovery_gets": 1,
              "new_model_calls_in_audit": 0, "new_sql_executions_in_audit": 3,
              "primary_scores_unchanged": True,
              "fenced_sql_diagnostic": {"cell_id": "Q154-N", "extraction": "Remove the single outer sql fence only; SQL text unchanged",
                                        "sql": sql, "score": replay,
                                        "interpretation": "Interface diagnostic, not a replacement primary score or new model generation"},
              "original_only_model_outputs": original_only,
              "continuation_threshold_met": threshold_met,
              "decision": "Freeze an independent validation if warranted" if threshold_met else "Stop expanding this cohort: continuation threshold not met",
              "source_hashes": {str(p.relative_to(run.ROOT)): run.sha(p) for p in paths}}
    run.write_new(target / "audit.json", output)
    print(run.json.dumps({k: v for k, v in output.items() if k not in ("source_hashes", "fenced_sql_diagnostic")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
