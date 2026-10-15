#!/usr/bin/env python3
"""Execute exactly the frozen N/F requests and score their saved SQL unchanged."""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import hashlib
import json
import os
import sqlite3
import time
import tomllib
import urllib.error
import urllib.request
from pathlib import Path

import egab_llm_client as llm
import run_bird_dictionary_pilot as parsing
import run_bird_semantic_checks as scoring
from run_penguins_prior_pilot import codex_dir

ROOT = Path(__file__).resolve().parents[1]
FROZEN = ROOT / "artifacts/bird-binding-holdout-20261010"
OUTPUT = ROOT / "artifacts/bird-binding-holdout-run-20261010"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def value_sha(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def write_new(path, value):
    with path.open("x") as stream:
        stream.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def credential(base_url):
    directory = codex_dir()
    require(directory is not None, "Configured provider directory not found")
    config_path = directory / "config.toml"
    config = tomllib.loads(config_path.read_text())
    provider_name = config.get("model_provider")
    provider = config.get("model_providers", {}).get(provider_name, {})
    require(str(provider.get("base_url", "")).rstrip("/") == base_url.rstrip("/"),
            "Selected provider does not match the frozen endpoint")
    env_name = provider.get("env_key")
    if provider.get("experimental_bearer_token"):
        key, origin = provider["experimental_bearer_token"], "selected_provider.experimental_bearer_token"
    elif provider.get("api_key"):
        key, origin = provider["api_key"], "selected_provider.api_key"
    elif env_name:
        key, origin = os.environ.get(env_name), "selected_provider.env_key:" + env_name
    else:
        auth_path = directory / "auth.json"
        key, origin = read(auth_path).get("OPENAI_API_KEY"), str(auth_path) + ":OPENAI_API_KEY"
    require(isinstance(key, str) and bool(key), "No credential for the selected provider")
    return key, {"config_path": str(config_path), "provider": provider_name,
                 "credential_source": origin, "endpoint": base_url}


def score_sql(connection, task, sql):
    instances = []
    for case in task["instances"]:
        connection.execute("SAVEPOINT frozen_binding_variant")
        try:
            for patch in case["patches"]:
                require(connection.execute(patch["sql"], patch["parameters"]).rowcount == patch["expected_changed_rows"],
                        "Frozen patch affected unexpected rows")
            execution = scoring.execute(connection, sql)
            passed = execution["status"] == "executed" and parsing.same_value(execution["value"], case["expected"])
            instances.append({"case_id": case["case_id"], "expected": case["expected"],
                              "passed": passed, "execution": execution})
        finally:
            connection.execute("ROLLBACK TO frozen_binding_variant")
            connection.execute("RELEASE frozen_binding_variant")
    return {"original_correct": instances[0]["passed"],
            "all_instances_correct": all(case["passed"] for case in instances), "instances": instances}


def summarize(records, manifest):
    arms = {}
    for arm in ("N", "F"):
        rows = [r for r in records if r["arm"] == arm]
        calls = [c for r in rows for c in r.get("transport", {}).get("calls", [])]
        arms[arm] = {"planned_questions": 12, "recorded_questions": len(rows),
                     "original_correct": sum(r["original_correct"] for r in rows),
                     "all_instances_correct": sum(r["all_instances_correct"] for r in rows),
                     "original_only_ids": [r["question_id"] for r in rows if r["original_correct"] and not r["all_instances_correct"]],
                     "statuses": dict(collections.Counter(r["status"] for r in rows)),
                     "known_usage": {field: sum(c.get(field, 0) for c in calls if c.get("usage_available"))
                                     for field in ("prompt_tokens", "completion_tokens")},
                     "usage_unavailable_attempts": sum(not c.get("usage_available") for c in calls),
                     "actual_attempts": len(calls)}
    calls = [c for r in records for c in r.get("transport", {}).get("calls", [])]
    return {"planned_requests": 24, "recorded_cells": len(records), "actual_attempts": len(calls),
            "complete": len(records) == 24, "arms": arms,
            "F_minus_N_original": (arms["F"]["original_correct"] - arms["N"]["original_correct"]) / 12,
            "F_minus_N_all_instances": (arms["F"]["all_instances_correct"] - arms["N"]["all_instances_correct"]) / 12,
            "finish_reasons": dict(collections.Counter(c.get("finish_reason", "no_response") for c in calls)),
            "service_statuses": dict(collections.Counter(c["status"] for c in calls)),
            "response_model_labels": sorted({str(c.get("response_model")) for c in calls if c.get("response_model")}),
            "backend_model_identity_independently_verified": False,
            "scope": "One database, twelve purposively selected questions, one generation per arm; finite frozen variants",
            "frozen_manifest_sha256": sha(FROZEN / "manifest.json")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()
    manifest = read(FROZEN / "manifest.json")
    for name, expected in manifest["source_files_sha256"].items():
        require(sha(ROOT / name) == expected, "Frozen source changed: " + name)
    for name, expected in manifest["frozen_artifact_sha256"].items():
        require(sha(FROZEN / name) == expected, "Frozen artifact changed: " + name)
    tasks = {task["question_id"]: task for task in read(FROZEN / "tasks.json")}
    messages = read(FROZEN / "messages.json")
    require(len(manifest["cells"]) == len(messages) == 24 and len(tasks) == 12, "Frozen request coverage mismatch")
    require({c["cell_id"] for c in manifest["cells"]} == set(messages), "Frozen message identifiers mismatch")
    if not args.run:
        print(json.dumps({"status": "ready", "planned_requests": 24, "endpoint": manifest["base_url"]}))
        return
    key, key_origin = credential(manifest["base_url"])
    implementation = {str(path.relative_to(ROOT)): sha(path) for path in (
        Path(__file__).resolve(), Path(llm.__file__), Path(parsing.__file__), Path(scoring.__file__),
        ROOT / "scripts/run_penguins_prior_pilot.py")}
    run_binding = {"frozen_manifest_sha256": sha(FROZEN / "manifest.json"),
                   "execution_files_sha256": implementation, "credential_provenance": key_origin,
                   "planned_requests": 24, "no_retries_or_token_expansion": True}
    OUTPUT.mkdir(parents=True, exist_ok=True)
    if (OUTPUT / "manifest.json").exists():
        require(read(OUTPUT / "manifest.json") == run_binding, "Execution binding changed; existing run is immutable")
    else:
        write_new(OUTPUT / "manifest.json", run_binding)
    records = []
    with sqlite3.connect(parsing.DATABASE.resolve().as_uri() + "?mode=ro", uri=True) as original:
        with sqlite3.connect(":memory:") as connection:
            original.backup(connection)
            for cell in manifest["cells"]:
                cell_dir = OUTPUT / cell["cell_id"]
                cell_dir.mkdir(exist_ok=True)
                result_path = cell_dir / "result.json"
                payload = {"model": manifest["model"], "messages": messages[cell["cell_id"]],
                           "temperature": manifest["temperature"], "max_tokens": manifest["max_tokens"]}
                payload_sha = value_sha(payload)
                if result_path.exists():
                    row = read(result_path)
                    require(row["request_sha256"] == payload_sha, "Saved result request differs")
                    records.append(row)
                    continue
                row = {**cell, "request_sha256": payload_sha, "original_correct": False,
                       "all_instances_correct": False, "instances": []}
                started_path = cell_dir / "started.json"
                if started_path.exists():
                    row.update(status="interrupted_unknown", reason="Started cell without completed record; not reissued")
                    write_new(result_path, row)
                    records.append(row)
                    continue
                write_new(cell_dir / "request.json", payload)
                write_new(started_path, {"started_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                                         "request_sha256": payload_sha})
                start = time.monotonic()
                attempt = {"max_tokens": manifest["max_tokens"], "usage_available": False}
                try:
                    request = urllib.request.Request(manifest["base_url"].rstrip("/") + "/chat/completions",
                        data=json.dumps(payload).encode(), headers={"Authorization": "Bearer " + key,
                        "Content-Type": "application/json"})
                    with llm._slot():
                        with urllib.request.urlopen(request, timeout=manifest["timeout_seconds"]) as response:
                            raw = response.read()
                    raw = raw.replace(key.encode(), b"[REDACTED_CREDENTIAL]")
                    (cell_dir / "response.raw.json").write_bytes(raw)
                    body = json.loads(raw)
                    require(isinstance(body, dict) and bool(body.get("choices")), "Unexpected service response shape")
                    choice = body["choices"][0]
                    reply = choice.get("message") or {}
                    text = reply.get("content") or ""
                    usage = body.get("usage") or {}
                    attempt.update(status="response", finish_reason=choice.get("finish_reason"),
                                   response_id=body.get("id"), response_model=body.get("model"),
                                   usage_available=bool(usage), usage=usage,
                                   prompt_tokens=int(usage.get("prompt_tokens") or 0),
                                   completion_tokens=int(usage.get("completion_tokens") or 0))
                    row.update(raw_response_sha256=sha(cell_dir / "response.raw.json"),
                               response_text=text, response_reasoning=reply.get("reasoning") or reply.get("reasoning_content") or "")
                    try:
                        sql = parsing.parse_reply(text)
                    except (AttributeError, TypeError):
                        sql = None
                    row["sql"] = sql
                    row.update(score_sql(connection, tasks[cell["question_id"]], sql))
                    if row["all_instances_correct"]:
                        status = "all_instances_correct"
                    elif row["original_correct"]:
                        status = "original_only"
                    elif sql is None:
                        status = "delivery_failure"
                    else:
                        status = "wrong_result" if row["instances"][0]["execution"]["status"] == "executed" else row["instances"][0]["execution"]["status"]
                    row["status"] = status
                except urllib.error.HTTPError as error:
                    raw = error.read().replace(key.encode(), b"[REDACTED_CREDENTIAL]")
                    (cell_dir / "error-response.raw.txt").write_bytes(raw)
                    attempt.update(status="http_error", http_status=error.code)
                    row.update(status="service_failure", error_type="HTTPError", http_status=error.code)
                except Exception as error:
                    if attempt.get("status") != "response":
                        attempt.update(status="transport_error", error_type=type(error).__name__)
                        row.update(status="service_failure", error_type=type(error).__name__)
                    else:
                        row.update(status="local_scoring_failure", error_type=type(error).__name__)
                attempt["elapsed_seconds"] = round(time.monotonic() - start, 3)
                row["transport"] = {"calls": [attempt]}
                write_new(result_path, row)
                records.append(row)
                progress = summarize(records, manifest)
                (OUTPUT / "progress.json").write_text(json.dumps(progress, ensure_ascii=False, indent=2) + "\n")
                print(json.dumps({"completed": len(records), "cell": cell["cell_id"], "status": row["status"],
                                  "values": [c["execution"].get("value") for c in row["instances"]],
                                  "finish_reason": attempt.get("finish_reason")}), flush=True)
                if row.get("http_status") in (401, 403):
                    print(json.dumps({"status": "halted_authentication_failure", "actual_attempts": len(records)}), flush=True)
                    return
    summary = summarize(records, manifest)
    require(sha(parsing.DATABASE) == manifest["source_files_sha256"][str(parsing.DATABASE.relative_to(ROOT))],
            "Original database bytes changed during execution")
    summary["original_database_unchanged"] = True
    if not (OUTPUT / "results.json").exists():
        write_new(OUTPUT / "results.json", records)
        write_new(OUTPUT / "summary.json", summary)
    print(json.dumps({"status": "complete", **summary}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
