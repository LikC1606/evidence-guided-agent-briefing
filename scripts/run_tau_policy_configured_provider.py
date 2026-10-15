#!/usr/bin/env python3
"""Run the frozen derived policy screen on the verified configured Responses route."""
from __future__ import annotations

import argparse
import copy
import json
import signal
import sys
import time
import tomllib
import urllib.error
import urllib.request
from pathlib import Path

import screen_tau_policy_compression as screen
from run_penguins_prior_pilot import codex_dir, config

ROOT = screen.ROOT
SOURCE = screen.SOURCE
OUTPUT = SOURCE / "paired-screen-configured-provider"
AMENDMENT = ROOT / "docs/tau-policy-configured-provider-amendment-20261009.md"


def configured_provider():
    directory = codex_dir()
    provider_config = tomllib.loads((directory / "config.toml").read_text())
    base, wire = config()
    assert base.rstrip("/") == "http://47.114.62.223/v1" and wire == "responses"
    credential = json.loads((directory / "auth.json").read_text())["OPENAI_API_KEY"]
    return base.rstrip("/"), provider_config["model"], credential


def prepare():
    source_path = SOURCE / "paired-screen/manifest.json"
    original = json.loads(source_path.read_text())
    for name, value in original["files_sha256"].items():
        assert screen.digest(ROOT / name) == value, name
    manifest = copy.deepcopy(original)
    base, model, _ = configured_provider()
    readiness_path = SOURCE / "configured-stream-readiness-20261009-130036.json"
    readiness = json.loads(readiness_path.read_text())
    assert readiness["status"] == "visible_response" and readiness["response_status"] == "completed"
    assert readiness["http_status"] == 200 and readiness["model"] == model
    manifest.update(base_url=base, model=model, wire_api="responses", stream=True, reasoning_effort="low",
                    credential_source="configured_auth_json_value_never_recorded", store=False,
                    run_order="full_baseline_gate_then_compressed_conditions",
                    original_manifest_sha256=screen.digest(source_path),
                    readiness_evidence=str(readiness_path.relative_to(ROOT)))
    for path in (Path(__file__), AMENDMENT, source_path, readiness_path):
        manifest["files_sha256"][str(path.relative_to(ROOT))] = screen.digest(path)
    screen.save(OUTPUT / "manifest.json", manifest)
    return manifest


def request(path, messages, manifest, max_tokens=4096):
    if path.exists():
        result = json.loads(path.read_text())
        if result["status"] != "response":
            raise RuntimeError("previous_failed_request_preserved")
        return result
    started_path = path.with_suffix(".started.json")
    if started_path.exists():
        raise RuntimeError("interrupted_started_request_not_reissued")
    base, model, key = configured_provider()
    assert base == manifest["base_url"] and model == manifest["model"]
    instructions = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
    conversation = [{"role": m["role"], "content": m["content"]} for m in messages if m["role"] != "system"]
    payload = {"model": model, "instructions": instructions, "input": conversation,
               "reasoning": {"effort": "low"}, "max_output_tokens": max_tokens,
               "stream": True, "store": False}
    screen.save(started_path, {"endpoint": base + "/responses", "credential_source": "configured_auth_json", "payload": payload})
    result = {"status": "service_failure", "text": "", "usage": {}, "finish_reason": None,
              "event_types": [], "attempts": 1}
    started = time.monotonic()
    terminal = None
    def deadline(signum, frame):
        raise TimeoutError("request overall deadline reached")
    previous_handler = signal.signal(signal.SIGALRM, deadline)
    signal.alarm(180)
    network_request = urllib.request.Request(base + "/responses", data=json.dumps(payload).encode(),
                                             headers={"Authorization": "Bearer " + key, "Content-Type": "application/json", "Accept": "text/event-stream"})
    try:
        with path.with_suffix(".sse.ndjson").open("w") as events:
            with urllib.request.urlopen(network_request, timeout=90) as response:
                result["http_status"] = response.status
                size = 0
                for raw in response:
                    size += len(raw)
                    if size > 2_000_000:
                        raise ValueError("SSE byte cap exceeded")
                    line = raw.decode(errors="replace").strip()
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    event = json.loads(data)
                    events.write(json.dumps(event, ensure_ascii=False) + "\n")
                    kind = event.get("type")
                    result["event_types"].append(kind)
                    if kind == "response.output_text.delta":
                        result["text"] += event.get("delta", "")
                    if kind in ("response.completed", "response.incomplete", "response.failed"):
                        terminal = event.get("response", {})
                        result.update(response_status=terminal.get("status"), usage=terminal.get("usage") or {},
                                      response_model=terminal.get("model"), response_id=terminal.get("id"))
                        break
                if not terminal or terminal.get("status") != "completed":
                    result["error_type"] = "IncompleteResponse"
                    result["finish_reason"] = "length" if terminal and terminal.get("incomplete_details", {}).get("reason") == "max_output_tokens" else None
                    raise RuntimeError("response_did_not_complete")
                result.update(status="response", finish_reason="stop")
    except urllib.error.HTTPError as error:
        result.update(error_type=type(error).__name__, http_status=error.code,
                      error_excerpt=error.read(700).decode(errors="replace").replace(key, "[REDACTED]"))
    except Exception as error:
        result.setdefault("error_type", type(error).__name__)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous_handler)
        result["elapsed_s"] = round(time.monotonic() - started, 3)
        screen.save(path, result)
    if result["status"] != "response":
        raise RuntimeError("configured_response_failure_batch_stopped")
    return result


def totals(results):
    groups = {}
    for condition in ("full", "summary", "structured"):
        cells = [r for r in results if r["condition"] == condition]
        groups[condition] = {"cells": len(cells), "target_correct": sum(r.get("target_correct", False) for r in cells),
                             "process_success": sum(r.get("process_success", False) for r in cells),
                             "delivery_failure": sum(r["status"] != "completed_local_decision" for r in cells),
                             "unavailable_queries": sum(r.get("unavailable_queries", 0) for r in cells)}
    return groups


def run(manifest):
    screen.OUTPUT = OUTPUT
    screen.request = request
    results = []
    status = "started"
    reason = None
    try:
        for fixture in manifest["fixtures"]:
            result = screen.checkpoint(fixture, fixture["policy_documents"], "full", manifest)
            results.append(result)
            print(json.dumps({k: result[k] for k in ("task_id", "condition", "status", "target_correct", "process_success")}), flush=True)
        if sum(r["process_success"] for r in results) < 5:
            status = "full_baseline_gate_failed"
        else:
            for fixture in manifest["fixtures"]:
                for condition in ("summary", "structured"):
                    response = request(OUTPUT / fixture["task_id"] / (condition + "-compression.json"),
                                       [{"role": "system", "content": manifest["compressors"][condition]},
                                        {"role": "user", "content": fixture["policy_documents"]}], manifest)
                    policy = response["text"]
                    if not policy.strip() or screen.words(policy) > manifest["word_limit"]:
                        result = {"task_id": fixture["task_id"], "condition": condition, "status": "compression_delivery_failure", "word_count": screen.words(policy)}
                        screen.save(OUTPUT / fixture["task_id"] / condition / "result.json", result)
                    else:
                        result = screen.checkpoint(fixture, policy, condition, manifest)
                    results.append(result)
                    print(json.dumps({k: result.get(k) for k in ("task_id", "condition", "status", "target_correct", "process_success")}), flush=True)
            status = "completed"
    except RuntimeError as error:
        status = "stopped"
        reason = str(error)
    record = {"status": status, "reason": reason, "model": manifest["model"], "groups": totals(results), "results": results,
              "official_tau_score": None, "manual_condition_retention_audit_required": True,
              "service_failures_are_not_task_failures": True}
    screen.save(OUTPUT / "batch-status.json", record)
    print(json.dumps({k: record[k] for k in ("status", "reason", "model", "groups")}), flush=True)
    return 2 if status == "stopped" else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()
    path = OUTPUT / "manifest.json"
    manifest = json.loads(path.read_text()) if path.exists() else prepare()
    for name, value in manifest["files_sha256"].items():
        assert screen.digest(ROOT / name) == value, "Frozen file changed: " + name
    if args.run:
        return run(manifest)
    print(json.dumps({"status": "prepared", "model": manifest["model"], "wire_api": manifest["wire_api"],
                      "fixtures": len(manifest["fixtures"]), "maximum_experiment_requests": 88}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
