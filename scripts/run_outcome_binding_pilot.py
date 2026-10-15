"""Run the frozen excerpt-level paired pilot; never execute model output."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
from datetime import datetime, timezone
import hashlib
import json
import multiprocessing
from pathlib import Path
import signal
import time
import urllib.error
import urllib.request

from run_tau_policy_configured_provider import configured_provider

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts/outcome-binding-pilot-20261010"
SYSTEM = """Use only the supplied excerpts to classify the study's reported difference for the requested intervention relative to the comparator with respect to the requested outcome.
Return increased or decreased for a reported statistically significant increase or decrease; return no_significant_difference when the study reports no significant difference or the absence of events in both arms. Return insufficient if the excerpts do not establish the requested comparison. These labels concern the reported outcome, not whether a treatment is beneficial. Respect the wording of the outcome, including improvement or reduction.
Return the required JSON with direction and evidence. Each evidence item must identify a supplied excerpt_id and quote an exact, short substring supporting your answer. You may cite more than one excerpt. Do not add outside facts. If insufficient, cite relevant excerpts if any or return an empty evidence list."""
DIRECTIONS = ("increased", "decreased", "no_significant_difference", "insufficient")
SCHEMA = {"type": "object", "properties": {
    "direction": {"type": "string", "enum": list(DIRECTIONS)},
    "evidence": {"type": "array", "items": {"type": "object", "properties": {
        "excerpt_id": {"type": "string"}, "quote": {"type": "string"}},
        "required": ["excerpt_id", "quote"], "additionalProperties": False}}},
    "required": ["direction", "evidence"], "additionalProperties": False}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(path)


def validate(manifest):
    frozen = json.loads((OUT / "freeze-manifest.json").read_text())
    for name, expected in {**frozen["hashes"], **manifest["hashes"]}.items():
        if digest(ROOT / name) != expected:
            raise RuntimeError("frozen_file_changed: " + name)


def prepare():
    path = OUT / "execution-manifest.json"
    if path.exists():
        value = json.loads(path.read_text()); validate(value); return value
    base, model, _ = configured_provider()
    if base != "http://47.114.62.223/v1":
        raise RuntimeError("unexpected_provider")
    inputs = json.loads((OUT / "inputs.json").read_text())
    assert len(inputs) == 60 and len({x["cell_id"] for x in inputs}) == 60
    paths = [Path(__file__), OUT / "freeze-manifest.json", OUT / "structured-output-docs-read.json",
             ROOT / "scripts/run_tau_policy_configured_provider.py",
             ROOT / "scripts/run_penguins_prior_pilot.py",
             ROOT / "scripts/screen_tau_policy_compression.py"]
    value = {"created_at": datetime.now(timezone.utc).isoformat(), "base_url": base,
        "model_label": model, "backend_identity_independently_verified": False,
        "credential_source": "configured_auth_json_value_never_recorded", "wire_api": "responses",
        "system": SYSTEM, "output_schema": SCHEMA, "strict": True, "stream": True, "store": False,
        "reasoning_effort": "low", "max_output_tokens": 2048, "max_workers": 2,
        "response_deadline_s": 180, "network_timeout_s": 90, "sse_byte_cap": 2_000_000,
        "retry": {"only_code": "gateway_concurrency_limit", "empty_output_only": True,
                  "maximum_extra_attempts": 2, "delay_s": 20},
        "planned_requests": 60, "order": [x["cell_id"] for x in inputs],
        "first_request": "first_frozen_experimental_cell_also_checks_interface_no_extra_probe",
        "interrupted_request": "preserve_started_file_do_not_reissue",
        "hashes": {str(p.relative_to(ROOT)): digest(p) for p in paths}}
    validate(value); save(path, value); return value


def request_once(item, manifest, path):
    if path.exists():
        return json.loads(path.read_text())
    started_path = path.with_suffix(".started.json")
    if started_path.exists():
        raise RuntimeError("interrupted_request_not_reissued: " + item["cell_id"])
    base, model, key = configured_provider()
    if (base, model) != (manifest["base_url"], manifest["model_label"]):
        raise RuntimeError("configured_provider_changed")
    # This construction reads no gold, review notes, or other cell outputs.
    user = {"question": item["question"], "excerpts": item["excerpts"]}
    payload = {"model": model, "instructions": manifest["system"],
        "input": [{"role": "user", "content": json.dumps(user, ensure_ascii=False)}],
        "text": {"format": {"type": "json_schema", "name": "study_outcome",
                             "schema": manifest["output_schema"], "strict": True}},
        "reasoning": {"effort": manifest["reasoning_effort"]},
        "max_output_tokens": manifest["max_output_tokens"], "stream": True, "store": False}
    save(started_path, {"cell_id": item["cell_id"], "endpoint": base + "/responses", "payload": payload})
    result = {"status": "service_failure", "text": "", "output": [], "usage": {}}
    start = time.monotonic()
    def deadline(_signum, _frame):
        raise TimeoutError("overall response deadline")
    previous = signal.signal(signal.SIGALRM, deadline)
    signal.alarm(manifest["response_deadline_s"])
    request = urllib.request.Request(base + "/responses", data=json.dumps(payload).encode(),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json", "Accept": "text/event-stream"})
    try:
        with path.with_suffix(".sse.ndjson").open("w") as events:
            with urllib.request.urlopen(request, timeout=manifest["network_timeout_s"]) as response:
                result["http_status"] = response.status
                size, terminal = 0, None
                for raw in response:
                    size += len(raw)
                    if size > manifest["sse_byte_cap"]:
                        raise ValueError("SSE byte cap exceeded")
                    line = raw.decode(errors="replace").strip()
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    event = json.loads(data)
                    events.write(json.dumps(event, ensure_ascii=False) + "\n")
                    if event.get("type") == "response.output_text.delta":
                        result["text"] += event.get("delta", "")
                    if event.get("type") == "error":
                        result["service_error"] = event
                    if event.get("type") in ("response.completed", "response.incomplete", "response.failed"):
                        terminal = event.get("response", {})
                        result.update(response=terminal, output=terminal.get("output") or [],
                            response_status=terminal.get("status"), usage=terminal.get("usage") or {},
                            response_model=terminal.get("model"))
                        if terminal.get("error"):
                            result["service_error"] = terminal["error"]
                        break
                result["sse_bytes"] = size
                if not terminal or terminal.get("status") != "completed":
                    raise RuntimeError("response_did_not_complete")
                if result["response_model"] != manifest["model_label"]:
                    raise RuntimeError("response_model_label_changed")
                result["status"] = "response"
    except urllib.error.HTTPError as error:
        excerpt = error.read(2000).decode(errors="replace").replace(key, "[REDACTED]")
        result.update(error_type=type(error).__name__, http_status=error.code, error_excerpt=excerpt)
        try:
            detail = json.loads(excerpt); result["service_error"] = detail.get("error", detail)
        except (ValueError, AttributeError):
            pass
    except Exception as error:
        result.update(error_type=type(error).__name__, error_message=str(error).replace(key, "[REDACTED]")[:400])
    finally:
        signal.alarm(0); signal.signal(signal.SIGALRM, previous)
        result["elapsed_s"] = round(time.monotonic() - start, 3)
        save(path, result)
    return result


def run_cell(item, manifest):
    directory = OUT / "runs" / item["cell_id"]
    for attempt in range(3):
        path = directory / ("response.json" if attempt == 0 else f"response.retry-{attempt}.json")
        if attempt and not path.exists():
            time.sleep(manifest["retry"]["delay_s"])
        result = request_once(item, manifest, path)
        save(directory / "routing.json", {"attempt": attempt, "response_file": str(path.relative_to(ROOT))})
        if result["status"] == "response":
            return item["cell_id"]
        error = result.get("service_error") or {}
        code = error.get("code") if isinstance(error, dict) else None
        if code != manifest["retry"]["only_code"] or result["text"] or result["output"] or attempt == 2:
            raise RuntimeError("service_failure: " + item["cell_id"] + ": " + str(result.get("http_status", code)))


def parsed_output(result):
    if result.get("status") != "response" or result.get("response_status") != "completed":
        raise ValueError("no_complete_response")
    # Only complete terminal message output is interpreted, never partial deltas.
    texts = [c["text"] for i in result["output"] if i.get("type") == "message"
             for c in i.get("content", []) if c.get("type") == "output_text"]
    if len(texts) != 1:
        raise ValueError("expected_one_terminal_text")
    def unique_keys(pairs):
        out = {}
        for key, value in pairs:
            if key in out: raise ValueError("duplicate_key")
            out[key] = value
        return out
    value = json.loads(texts[0], object_pairs_hook=unique_keys)
    if not isinstance(value, dict) or set(value) != {"direction", "evidence"}:
        raise ValueError("invalid_output_fields")
    if value["direction"] not in DIRECTIONS or not isinstance(value["evidence"], list):
        raise ValueError("invalid_direction_or_evidence")
    for e in value["evidence"]:
        if not isinstance(e, dict) or set(e) != {"excerpt_id", "quote"} or not all(isinstance(v, str) for v in e.values()):
            raise ValueError("invalid_citation_fields")
    return value


def evaluate(value, item, gold):
    excerpts = {e["excerpt_id"]: e["text"] for e in item["excerpts"]}
    exact = bool(value["evidence"]) and all(e["quote"] and e["excerpt_id"] in excerpts
        and e["quote"] in excerpts[e["excerpt_id"]] for e in value["evidence"])
    target = any(e["excerpt_id"] in gold["target_excerpt_ids"] for e in value["evidence"])
    return {"direction": value["direction"], "label_correct": value["direction"] == gold["direction"],
            "exact_source_quotes": exact, "references_annotated_target_excerpt": target,
            "citation_semantically_verified": False}


def summarize(manifest):
    inputs = json.loads((OUT / "inputs.json").read_text())
    gold = {g["query_id"]: g for g in json.loads((OUT / "gold.json").read_text())}
    results, usage, retries = [], {"input_tokens": 0, "output_tokens": 0}, 0
    for item in inputs:
        directory = OUT / "runs" / item["cell_id"]
        routing = directory / "routing.json"
        if not routing.exists(): continue
        r = json.loads(routing.read_text()); retries += r["attempt"]
        response = json.loads((ROOT / r["response_file"]).read_text())
        if response["status"] != "response": continue
        qid, condition = item["cell_id"].rsplit("-", 1)
        row = {"cell_id": item["cell_id"], "query_id": qid, "study_id": item["study_id"], "condition": condition,
               "gold_direction": gold[qid]["direction"], "usage": response["usage"]}
        try:
            parsed = parsed_output(response)
            row.update(valid_output=True, parsed=parsed, **evaluate(parsed, item, gold[qid]))
        except (ValueError, TypeError, KeyError) as error:
            row.update(valid_output=False, label_correct=None, error=str(error)[:120])
        results.append(row)
        for key in usage: usage[key] += response["usage"].get(key, 0)
    byid = {r["cell_id"]: r for r in results}
    contrasts = []
    for qid, g in gold.items():
        t, s = byid.get(qid + "-T"), byid.get(qid + "-S")
        if t and s:
            contrasts.append({"query_id": qid, "study_id": g["study_id"], "gold_direction": g["direction"],
                "T_correct": t["label_correct"], "S_correct": s["label_correct"],
                "correct_to_wrong": t["label_correct"] is True and s["label_correct"] is False,
                "wrong_to_correct": t["label_correct"] is False and s["label_correct"] is True,
                "zero_to_significant": g["direction"] == "no_significant_difference" and t["label_correct"] is True
                    and s.get("direction") in ("increased", "decreased")})
    arms = {}
    for condition in ("T", "S"):
        cells = [r for r in results if r["condition"] == condition]
        studies = {r["study_id"] for r in cells}
        arms[condition] = {"responses": len(cells), "valid_output": sum(r["valid_output"] for r in cells),
            "label_correct": sum(r["label_correct"] is True for r in cells),
            "both_queries_correct_studies": sum(sum(r["label_correct"] is True for r in cells if r["study_id"] == study) == 2 for study in studies),
            "exact_source_quotes": sum(r.get("exact_source_quotes", False) for r in cells),
            "references_annotated_target_excerpt": sum(r.get("references_annotated_target_excerpt", False) for r in cells)}
    value = {"completed_responses": len(results), "planned_responses": 60, "arms": arms,
        "paired_questions": len(contrasts), "correct_to_wrong": sum(c["correct_to_wrong"] for c in contrasts),
        "wrong_to_correct": sum(c["wrong_to_correct"] for c in contrasts),
        "zero_to_significant": sum(c["zero_to_significant"] for c in contrasts),
        "harm_candidate_studies": len({c["study_id"] for c in contrasts if c["correct_to_wrong"]}),
        "usage": usage, "transport_retries": retries, "failed_attempt_usage_unknown": retries > 0,
        "semantic_citation_audit_pending": True}
    save(OUT / "scores.json", results); save(OUT / "contrasts.json", contrasts); save(OUT / "batch-status.json", value)
    return value


def offline_preflight():
    item = {"excerpts": [{"excerpt_id": "e1", "text": "No group difference."}, {"excerpt_id": "e2", "text": "Other outcome increased."}]}
    gold = {"direction": "no_significant_difference", "target_excerpt_ids": ["e1"]}
    correct = {"direction": "no_significant_difference", "evidence": [{"excerpt_id": "e1", "quote": "No group difference."}]}
    assert evaluate(correct, item, gold)["label_correct"]
    wrong = {"direction": "increased", "evidence": [{"excerpt_id": "e2", "quote": "Other outcome increased."}]}
    checked = evaluate(wrong, item, gold)
    assert not checked["label_correct"] and checked["exact_source_quotes"] and not checked["references_annotated_target_excerpt"]
    fake = {"direction": "no_significant_difference", "evidence": [{"excerpt_id": "e1", "quote": "Invented quotation."}]}
    assert evaluate(fake, item, gold)["label_correct"] and not evaluate(fake, item, gold)["exact_source_quotes"]
    terminal = {"status": "response", "response_status": "completed", "text": "wrong partial text", "output": [{"type": "message", "content": [{"type": "output_text", "text": json.dumps(correct)}]}]}
    assert parsed_output(terminal) == correct
    terminal["response_status"] = "incomplete"
    try: parsed_output(terminal)
    except ValueError: pass
    else: raise AssertionError("incomplete_response_accepted")
    save(OUT / "evaluator-preflight.json", {"status": "passed", "checks": 5, "model_calls": 0})


def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--run", action="store_true"); args = parser.parse_args()
    manifest = prepare(); offline_preflight()
    if not args.run:
        print(json.dumps({"prepared": True, "planned_requests": 60, "model_calls": 0})); return
    inputs = json.loads((OUT / "inputs.json").read_text())
    started = time.monotonic()
    try:
        run_cell(inputs[0], manifest)
        first = json.loads((ROOT / json.loads((OUT / "runs" / inputs[0]["cell_id"] / "routing.json").read_text())["response_file"]).read_text())
        parsed_output(first)
        print(json.dumps({"interface": "passed", "completed": 1, "planned": 60}), flush=True)
        # Independent requests; each worker has its own main-thread deadline.
        with ProcessPoolExecutor(max_workers=2, mp_context=multiprocessing.get_context("spawn")) as pool:
            iterator = iter(inputs[1:]); pending = {}
            for _ in range(2):
                item = next(iterator); pending[pool.submit(run_cell, item, manifest)] = item["cell_id"]
            count = 1
            while pending:
                done, _ = wait(pending, return_when=FIRST_COMPLETED)
                for future in done:
                    cell_id = pending.pop(future); future.result(); count += 1
                    save(OUT / "progress.json", {"completed": count, "planned": 60, "last_cell": cell_id, "elapsed_s": round(time.monotonic() - started, 1)})
                    print(json.dumps({"completed": count, "planned": 60, "cell": cell_id}), flush=True)
                    item = next(iterator, None)
                    if item is not None: pending[pool.submit(run_cell, item, manifest)] = item["cell_id"]
        validate(manifest); summary = summarize(manifest)
        save(OUT / "runner-exit.json", {"status": "completed", "exit_code": 0, "elapsed_s": round(time.monotonic() - started, 2), "frozen_hashes": "passed"})
        print(json.dumps(summary, ensure_ascii=False), flush=True)
    except Exception as error:
        summary = summarize(manifest)
        save(OUT / "runner-exit.json", {"status": "stopped", "exit_code": 1, "error": str(error)[:300], "elapsed_s": round(time.monotonic() - started, 2), "completed_responses": summary["completed_responses"]})
        raise


if __name__ == "__main__":
    main()
