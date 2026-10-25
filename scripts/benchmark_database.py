#!/usr/bin/env python3
"""Run EGAB against the native CL-BENCH database task with forward-only memory.

The evaluator owns the database and scorer. An offline model worker receives only
public messages, in a container without the benchmark files or network access.
Optional benchmark dependencies are imported only by the run command.
"""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
from copy import deepcopy
import hashlib
import importlib
import json
import math
import os
from pathlib import Path
import re
import select
import shutil
import statistics
import subprocess
import sys
import time

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.agent_model import ModelReply
from scripts.collaboration_agent import CollaborationConfig, EGAB
from scripts.database_assistance import (advice_problem, catalog_problem, schema_problem,
                                         contradicted_schema_claim, public_tools, unsupported_mapping)
from scripts.database_investigation import (multiple_statement_problem, observation_commands,
                                             unsupported_result_claim)
from scripts.database_task_contract import build_task_contract, assess_query, assess_answer
from scripts.database_evidence import annotate_receipt, blocked_sql, normalize_sql
from scripts.experience_memory import ExperienceBank
from scripts.collaboration_evidence import (
    EVIDENCE_SLOT, actor_context, historical_properties, historical_projection,
    historical_sources, cited_sources, receipt_marker, is_receipt_message,
    evidence_slot, evidence_context,
)


ROOT = Path(__file__).resolve().parents[1]
UPSTREAM_COMMIT = "5f8c50eb1e84b2eda2ef4faff757dfc812a0ea26"
ARMS = ("baseline", "egab_no_experience", "egab_experience")
ENTRY_CONTROL_ARM = "entry_control"
SUPPORTED_ARMS = ARMS + (ENTRY_CONTROL_ARM,)
CALLER_DEFAULTS = {
    "query_budget": 15,
    "actor_max_calls_per_question": 24, "actor_max_tokens": 512, "actor_history_chars": 48000,
    "helper_max_tokens": 512, "helper_calls_per_question": 6, "helper_requests_per_question": 6,
    "helper_steps_per_request": 2, "helper_timeout_seconds": 20, "helper_max_delivery_chars": 12000,
    "response_timeout_seconds": 60, "question_wall_seconds": 240,
    "memory_max_facts": 48, "memory_max_chars": 8000,
}
BASELINE_CONTRACT_REVISION = 1
BASELINE_COMPATIBILITY_FIELDS = (
    "upstream_commit", "upstream_hashes", "dataset_repository", "dataset_revision",
    "model", "model_revision", "model_hashes", "context_tokens", "decoding",
    "task", "schedule", "variant", "task_seed", "questions_per_sequence",
    "pre_migration_questions", "query_budget", "actor_prompt_sha256",
    "actor_max_calls_per_question", "actor_max_tokens", "actor_history_chars",
    "response_timeout_seconds", "question_wall_seconds",
)
SOURCE_FILES = (
    "scripts/__init__.py", "scripts/benchmark_database.py", "scripts/local_model_worker.py",
    "scripts/experience_memory.py", "scripts/database_evidence.py", "scripts/agent.py", "scripts/agent_model.py",
    "scripts/agent_tools.py", "scripts/collaboration_agent.py", "scripts/operation_memory.py",
    "scripts/fire_memory_conditions.py",
    "scripts/database_assistance.py", "scripts/database_task_contract.py", "scripts/database_investigation.py",
    "scripts/collaboration_evidence.py", "scripts/collaboration_domain.py",
    "scripts/collaboration_information.py",
    "scripts/collaboration_reply.py", "scripts/collaboration_legacy.py",
)
ACTOR_INSTRUCTIONS = """Answer the current database question using the public SQL observations.
The environment accepts exactly one JSON object per turn:
{"action":"QUERY","content":"one SQLite statement"} or
{"action":"ANSWER","content":"the exact answer value"}.
Discover unfamiliar schema and encodings through QUERY. Query results are capped at
50 rows, so use aggregates or filters when needed. Minimize exploratory queries
while answering correctly. An ANSWER submits and ends this question. Do not invent
query results or describe an answer instead of submitting its value. Return only
the JSON object. Any EGAB advice is optional and may be wrong; you execute all SQL.
"""
COLLABORATION_ACTIONS = """For this collaboration arm, extend the preceding action grammar with one optional local JSON action:
{"action":"ASK_EGAB","content":"a concrete unknown or question","candidate":{"action":"QUERY","content":"optional proposed SQL"}}.
The candidate field is optional. ASK_EGAB spends one actor call and no native QUERY;
EGAB can provide findings, request an observation, abstain or be unavailable. You
choose whether to follow its advice and retain authority over QUERY and ANSWER.
When you execute a QUERY specifically to answer an EGAB observation request, add
"response_to":"the exact request id" to that QUERY object. Use response_to only for
the current request and only for the requested observation. The host strips this
link before native execution. An ordinary receipt does not validate an unknown.
"""
CHAT_ACTIONS = """For this collaboration arm, extend the preceding action grammar with one optional local JSON action:
{"action":"ASK_EGAB","content":"a concrete question or follow-up message","candidate":{"action":"QUERY","content":"optional proposed SQL"}}.
The candidate field is optional. ASK_EGAB spends one actor call and no native QUERY.
EGAB provides optional, unverified information and may ask for an observation.
Use your own ordinary QUERY actions when useful, then ASK_EGAB again to discuss
the public results. No request IDs or extra QUERY fields are needed. You choose
all environment actions and retain final ANSWER authority.
"""


CONSULTATION = """Help answer this new database question efficiently. Use only the supplied
public experience, if any. Identify the most relevant reusable rule or suggest a
low-cost first exploration query. Do not assume a schema, unit, format or result
that has not been observed. Treat stale experience as requiring verification.
No SQL has been executed for this question yet. Give a concise suggestion using
respond_to_main_agent; you do not execute queries. Historical M/Q citations refer
only to earlier questions, not current progress. Never recommend a command
contradicted by negative evidence. Prefer concrete observed table/column/format
knowledge over a generic instruction to find a table. Quote any proposed SQL in a
fenced sql block. Cite at most four relevant IDs.
"""


def digest(path):
    value = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def write_new(path, value):
    with Path(path).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, allow_nan=False, indent=2)
        stream.write("\n")


def strict_object(text):
    text = text.strip()
    if text.startswith("```json\n") and text.endswith("```"):
        text = text[8:-3].strip()
    elif text.startswith("```\n") and text.endswith("```"):
        text = text[4:-3].strip()

    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate JSON key")
            result[key] = value
        return result

    def invalid(value):
        raise ValueError("Non-finite JSON value")

    value = json.loads(text, object_pairs_hook=unique, parse_constant=invalid)
    if not isinstance(value, dict):
        raise ValueError("Expected one JSON object")
    return value


def parse_database_action(text):
    value = strict_object(text)
    if (set(value) != {"action", "content"} or value["action"] not in ("QUERY", "ANSWER")
            or not isinstance(value["content"], str) or not value["content"].strip()):
        raise ValueError("Return exactly action QUERY/ANSWER and a nonempty content string")
    return value


@contextmanager
def working_directory(path):
    previous = Path.cwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(previous)


def _select_arms(arms, available):
    selected = list(available if arms is None else arms)
    if not selected or len(set(selected)) != len(selected) or any(arm not in available for arm in selected):
        raise ValueError("arms must select unique supported arms from: " + ", ".join(available))
    return selected


def freeze(upstream, assets, model_path, out, *, run_indices=(0,), model_name="Qwen/Qwen2.5-7B-Instruct",
           query_guard_arms=(), entry_control=False, baseline_from=None, assistance_mode="brief",
           helper_model_path=None, helper_model_name=None, helper_model_revision=None,
           helper_context_tokens=None, semantic_assistance=False,
           reserve_answer_check_requests=0, reserve_answer_check_calls=0,
           max_answer_repairs=0, arms=None, helper_calls_per_question=None,
           helper_requests_per_question=None, helper_timeout_seconds=None):
    """Snapshot source/configuration before model inference; never overwrite a run."""
    upstream, assets, model_path = [Path(p).resolve(strict=True) for p in (upstream, assets, model_path)]
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=upstream, text=True).strip()
    if revision != UPSTREAM_COMMIT:
        raise ValueError(f"Expected CL-BENCH commit {UPSTREAM_COMMIT}")
    if subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"], cwd=upstream):
        raise ValueError("Upstream tracked sources must be unchanged")
    indices = list(run_indices)
    if not indices or any(type(i) is not int or i < 0 for i in indices) or len(set(indices)) != len(indices):
        raise ValueError("run_indices must be unique nonnegative integers")
    arms = _select_arms(ARMS if arms is None else arms, SUPPORTED_ARMS)
    if entry_control and ENTRY_CONTROL_ARM not in arms:
        arms.append(ENTRY_CONTROL_ARM)
    entry_control = ENTRY_CONTROL_ARM in arms
    helper_limits = {}
    for name, value in (("helper_calls_per_question", helper_calls_per_question),
                        ("helper_requests_per_question", helper_requests_per_question)):
        if value is not None:
            if type(value) is not int or value <= 0:
                raise ValueError(f"{name} must be a positive integer")
            helper_limits[name] = value
    if helper_timeout_seconds is not None:
        if (type(helper_timeout_seconds) not in (int, float)
                or not math.isfinite(helper_timeout_seconds) or helper_timeout_seconds <= 0):
            raise ValueError("helper_timeout_seconds must be a positive finite number")
        helper_limits["helper_timeout_seconds"] = helper_timeout_seconds
    query_guard_arms = list(query_guard_arms)
    if (len(set(query_guard_arms)) != len(query_guard_arms)
            or any(arm not in ARMS[1:] for arm in query_guard_arms)):
        raise ValueError("query_guard_arms may contain each collaboration arm once; baseline is invariant")
    if assistance_mode not in {"brief", "chat"}:
        raise ValueError("assistance_mode must be brief or chat")
    if type(semantic_assistance) is not bool:
        raise ValueError("semantic_assistance must be a boolean")
    for name, value in (("reserve_answer_check_requests", reserve_answer_check_requests),
                        ("reserve_answer_check_calls", reserve_answer_check_calls),
                        ("max_answer_repairs", max_answer_repairs)):
        if type(value) is not int or value < 0:
            raise ValueError(f"{name} must be a nonnegative integer")
    if not semantic_assistance and any((reserve_answer_check_requests,
                                        reserve_answer_check_calls, max_answer_repairs)):
        raise ValueError("answer-check budgets require semantic_assistance")
    helper_model = None
    if helper_model_path is not None:
        if not isinstance(helper_model_name, str) or not helper_model_name.strip():
            raise ValueError("helper_model_name is required with helper_model_path")
        if helper_context_tokens is not None and (type(helper_context_tokens) is not int or helper_context_tokens <= 0):
            raise ValueError("helper_context_tokens must be a positive integer")
        helper_path = Path(helper_model_path).resolve(strict=True)
        helper_hashes = {p.name: digest(p) for p in sorted(helper_path.iterdir())
                         if p.is_file() and p.suffix in (".json", ".txt", ".safetensors")}
        if not any(name.endswith(".safetensors") for name in helper_hashes):
            raise ValueError("No local helper model weights found")
        helper_model = {"model": helper_model_name, "model_path": str(helper_path),
                        "model_revision": helper_model_revision, "model_hashes": helper_hashes,
                        "context_tokens": helper_context_tokens or 24576}
    elif any(option is not None for option in (helper_model_name, helper_model_revision, helper_context_tokens)):
        raise ValueError("helper_model_path is required for helper model options")
    db_inputs = {}
    asset_manifest = json.loads((assets / "manifest.json").read_text())
    expected_assets = {entry["name"]: entry for entry in asset_manifest["files"]}
    for name in ("products.db", "products_drifted.db"):
        file = assets / name
        if not file.is_file():
            raise FileNotFoundError(file)
        db_inputs[name] = {"path": str(file), "sha256": digest(file), "bytes": file.stat().st_size}
        if db_inputs[name]["sha256"] != expected_assets[name]["sha256"]:
            raise ValueError(f"Asset does not match its pinned manifest: {name}")
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=False)
    source_hashes = {}
    for name in SOURCE_FILES:
        target = out / "source" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
        source_hashes[name] = digest(target)
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=upstream).decode().split("\0")
    upstream_hashes = {}
    for name in tracked:
        if not name:
            continue
        selected = ((name.startswith("src/") and name.endswith((".py", ".json")))
                    or (name.startswith("data/database_exploration/") and name.endswith(".json"))
                    or name in ("LICENSE", "pyproject.toml", "README.md"))
        if not selected:
            continue
        target = out / "upstream" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(upstream / name, target)
        upstream_hashes[name] = digest(target)
    for name, item in db_inputs.items():
        (out / "upstream/data/database_exploration" / name).symlink_to(item["path"])
    shutil.copyfile(assets / "manifest.json", out / "asset-manifest.json")
    model_hashes = {p.name: digest(p) for p in sorted(model_path.iterdir())
                    if p.is_file() and p.suffix in (".json", ".txt", ".safetensors")}
    if not any(name.endswith(".safetensors") for name in model_hashes):
        raise ValueError("No local model weights found")
    protocol_revision = 11 if assistance_mode == "brief" else (10 if entry_control else 9)
    plan = {
        "schema": "egab.clbench.database.v2", "protocol_revision": protocol_revision, "campaign": out.name,
        "assistance_mode": assistance_mode,
        # Increment when the baseline execution contract changes, independently
        # of helper/experience revisions. Existing v7-v10 plans use revision 1.
        "baseline_contract_revision": BASELINE_CONTRACT_REVISION,
        "paper": "https://arxiv.org/abs/2606.05661", "upstream_commit": revision,
        "task": "database_exploration", "schedule": "default", "variant": "schema_drift",
        "task_seed": 42, "run_indices": indices, "arms": arms,
        "questions_per_sequence": 40, "pre_migration_questions": 20,
        **CALLER_DEFAULTS,
        **helper_limits,
        "consolidation_max_tokens": 768,
        "helper_feedback_triggers": [],
        "consolidation_calls_per_question": 0,
        "semantic_assistance": semantic_assistance,
        "reserve_answer_check_requests": reserve_answer_check_requests,
        "reserve_answer_check_calls": reserve_answer_check_calls,
        "max_answer_repairs": max_answer_repairs,
        "max_query_rejections_without_observation": 4,
        "consolidation_timeout_seconds": 60,
        "model": model_name, "model_path": str(model_path), "model_hashes": model_hashes,
        "model_revision": "a09a35458c702b33eeacc393d103063234e8bc28",
        "dataset_repository": asset_manifest["dataset_repository"],
        "dataset_revision": asset_manifest["dataset_revision"],
        "asset_manifest_sha256": digest(out / "asset-manifest.json"),
        "context_tokens": 24576, "decoding": "greedy; no sampling or model updates",
        "source_hashes": source_hashes, "upstream_hashes": upstream_hashes, "database_inputs": db_inputs,
        "scope": "Prospective EGAB paired pilot using the native task; not an official leaderboard reproduction",
        "baseline_lifecycle": "Complete native task for every arm; actor context clears every question; no reset_baseline_instance",
        "experience": "Only C retains narrow typed public schema, format, categorical profiles, explicitly declared relations and negative constraints from earlier completed questions. No inferred dataset identity, units, epoch, task answers, counts, raw rows or complete SQL. Observed properties retain scoped verification; whole-task semantic verification remains false. B extracts then discards. Fresh bank for every run/arm.",
        "collaboration": "B/C use explicit EGAB chat through the common session tool. No automatic consultation, response IDs, opening consultation or final-answer check. Public executed observations are passive information; the actor chooses whether to chat again and observations do not establish verification. Each reply contains its own bounded selected evidence. EGAB owns experience, retrieval, lifecycle and helper budgets; the actor executes every SQL query. All calls remain charged. An optional entry_control arm uses the identical chat entry and CHAT_ACTIONS but returns a five-field no_information response without EGAB/helper/model/tool work, experience, guard or consolidation; its ASK still consumes the actor call.",
        "actor_prompt_sha256": hashlib.sha256(ACTOR_INSTRUCTIONS.encode("utf-8")).hexdigest(),
        "shared_actor": "A uses the unchanged pilot-v2 actor system instructions. B/C append the same optional ASK_EGAB chat extension at system priority; native QUERY/ANSWER objects are unchanged. ASK_EGAB spends an actor call without native SQL. QUERY budgets remain native and equal. No host SQL is executed in place of the actor.",
        "collaboration_actor_prompt_sha256": hashlib.sha256((ACTOR_INSTRUCTIONS + "\n" + CHAT_ACTIONS).encode("utf-8")).hexdigest(),
        "query_guard_arms": query_guard_arms,
        "entry_control": {
            "enabled": bool(entry_control),
            "arm": ENTRY_CONTROL_ARM,
            "purpose": "Separate the effect of the shared ASK_EGAB entry prompt from information supplied by EGAB.",
            "system_prompt": "ACTOR_INSTRUCTIONS + CHAT_ACTIONS, byte-identical to egab_no_experience and egab_experience",
            "chat_actions": "CHAT_ACTIONS",
        },
        "four_arm_comparison": ("control_vs_baseline, egab_no_experience_vs_control, "
                                 "egab_experience_vs_control; retain the original C-vs-A/B comparisons"
                                 if entry_control else None),
        "context_delivery": "chat_reply_v2: helper returns message/sources; the host registers public O/M/Q/T sources and delivers selected evidence bodies. No caller-managed evidence slot or accumulated source registry. The host retains ordinary public observations and trims its normal history.",
        "migration": "Native notice retained; old facts become stale only after the public notice",
        "deadlines": "Host checks response and question deadlines after generation; late proposals are discarded and the native latency_timeout path scores the question zero. Upstream runner timeout hooks are not wired.",
        "information": "Worker receives public prompt, executed SQL/results and optional EGAB advice only. No benchmark files, DB paths, future questions, private reference SQL or scorer metadata are supplied to model or helper.",
        "cost": "All actor/helper/consolidation calls, errors, tokens and elapsed time logged. Local GPU inference has no external model API charge; hardware cost is not estimated.",
    }
    if helper_model is not None:
        plan["helper_model"] = helper_model
    if assistance_mode == "brief":
        plan.update(
            collaboration="B/C poll session.brief before normal actor generation. EGAB uses public task progress "
                          "and new relevant experience to decide whether to advise; None adds no actor message. "
                          "observe/start/close use no model. Suggestions use the shared helper request/call budget; "
                          "the actor alone executes SQL and submits answers. No extra actor reconsideration call.",
            shared_actor="All arms use unchanged ACTOR_INSTRUCTIONS and QUERY/ANSWER grammar. "
                         "No ASK_EGAB entry extension. Silent B/C and entry_control inputs equal baseline inputs.",
            collaboration_actor_prompt_sha256=plan["actor_prompt_sha256"],
            context_delivery="brief_reply_v2: each nonempty reply delivers message, source IDs and selected "
                             "public evidence bodies. No message, evidence slot or prompt extension on None.",
            entry_control={"enabled": bool(entry_control), "arm": ENTRY_CONTROL_ARM,
                           "purpose": "Silent host control with baseline actor input and no EGAB work.",
                           "system_prompt": "ACTOR_INSTRUCTIONS, byte-identical in every arm",
                           "chat_actions": None},
        )
    if baseline_from is not None:
        plan["baseline_reuse"] = pin_baseline(plan, baseline_from, out)
    write_new(out / "plan.json", plan)
    return plan


def pin_baseline(plan, source_campaign, destination):
    """Freeze completed baseline results without importing historical model calls."""
    source_campaign = Path(source_campaign).resolve(strict=True)
    source_plan_path = source_campaign / "plan.json"
    previous = json.loads(source_plan_path.read_text())
    mismatches = [key for key in BASELINE_COMPATIBILITY_FIELDS
                  if key not in previous or previous[key] != plan[key]]
    previous_contract = previous.get("baseline_contract_revision")
    if previous_contract is None and previous.get("protocol_revision") in (7, 8, 9, 10):
        previous_contract = 1
    if previous_contract != plan["baseline_contract_revision"]:
        mismatches.append("baseline_contract_revision")
    worker = "scripts/local_model_worker.py"
    if previous.get("source_hashes", {}).get(worker) != plan["source_hashes"][worker]:
        mismatches.append("local_model_worker")
    def database_hashes(value):
        return {name: (item["sha256"], item["bytes"])
                for name, item in value["database_inputs"].items()}

    if database_hashes(previous) != database_hashes(plan):
        mismatches.append("database_inputs")
    if mismatches:
        raise ValueError("Baseline reuse requires matching inputs: " + ", ".join(mismatches))

    results = {}
    for run_index in plan["run_indices"]:
        source = source_campaign / "run" / f"baseline--run-{run_index}--result.json"
        record = json.loads(source.read_text())
        outcomes = record.get("outcomes", [])
        count = plan["questions_per_sequence"]
        if (run_index not in previous["run_indices"] or record.get("arm") != "baseline"
                or record.get("run_index") != run_index
                or record.get("metrics", {}).get("total_questions") != count
                or len(outcomes) != count
                or [item.get("instance_index") for item in outcomes] != list(range(count))
                or len({item.get("instance_id") for item in outcomes}) != count):
            raise ValueError(f"Baseline reuse requires a complete baseline for run {run_index}")
        results[str(run_index)] = {"path": f"baseline/{source.name}",
                                   "sha256": digest(source), "source_result": str(source)}
    frozen = destination / "baseline"
    frozen.mkdir()
    shutil.copyfile(source_plan_path, frozen / "plan.json")
    for item in results.values():
        shutil.copyfile(item["source_result"], destination / item["path"])
    return {"source_campaign": str(source_campaign),
            "source_plan": {"path": "baseline/plan.json", "sha256": digest(frozen / "plan.json")},
            "results": results}


def verify_snapshot(campaign):
    campaign = Path(campaign).resolve(strict=True)
    plan = json.loads((campaign / "plan.json").read_text())
    if digest(campaign / "asset-manifest.json") != plan["asset_manifest_sha256"]:
        raise ValueError("Frozen asset manifest changed")
    for directory, key in (("source", "source_hashes"), ("upstream", "upstream_hashes")):
        for name, expected in plan[key].items():
            if digest(campaign / directory / name) != expected:
                raise ValueError(f"Frozen input changed: {directory}/{name}")
    for name, item in plan["database_inputs"].items():
        if digest(campaign / "upstream/data/database_exploration" / name) != item["sha256"]:
            raise ValueError(f"Database changed: {name}")
    for name, expected in plan["model_hashes"].items():
        if digest(Path(plan["model_path"]) / name) != expected:
            raise ValueError(f"Model changed: {name}")
    helper_model = plan.get("helper_model")
    if helper_model:
        for name, expected in helper_model["model_hashes"].items():
            if digest(Path(helper_model["model_path"]) / name) != expected:
                raise ValueError(f"Helper model changed: {name}")
    reuse = plan.get("baseline_reuse")
    if reuse:
        for item in (reuse["source_plan"], *reuse["results"].values()):
            if digest(campaign / item["path"]) != item["sha256"]:
                raise ValueError(f"Frozen baseline changed: {item['path']}")
    return plan


class ModelRequestError(RuntimeError):
    def __init__(self, reason):
        self.reason = reason
        super().__init__(f"Offline worker request failed: {reason}")


class PipeModel:
    """One persistent model worker; requests contain only public messages."""

    def __init__(self, command, log_path, stderr_path, model):
        self.calls = []
        self.model = model
        self.context = {}
        self._log = Path(log_path).open("x", encoding="utf-8")
        self._stderr = Path(stderr_path).open("x", encoding="utf-8")
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=self._stderr, text=True, bufsize=1)

    def generate(self, messages, *, role="actor", max_tokens=512, timeout=60):
        record = {"call_id": len(self.calls) + 1, **deepcopy(self.context), "role": role,
                  "messages": deepcopy(messages), "max_tokens": max_tokens, "status": "started"}
        self.calls.append(record)
        started = time.monotonic()
        record.update(started_monotonic=started, request_timeout_seconds=timeout)
        try:
            request = {"messages": messages, "max_tokens": max_tokens, "timeout": timeout, "json_object": True}
            self.process.stdin.write(json.dumps(request, ensure_ascii=False, allow_nan=False) + "\n")
            self.process.stdin.flush()
            ready, _, _ = select.select([self.process.stdout], [], [], timeout + 15)
            if not ready:
                self.process.kill()
                raise RuntimeError("Offline worker exceeded its response deadline")
            line = self.process.stdout.readline()
            if not line:
                raise RuntimeError("Offline worker exited; inspect worker.log")
            result = strict_object(line)
            record.update(worker=result, status=result.get("status", "error"))
            if result.get("usage") is not None:
                record["usage"] = result["usage"]
            if result.get("status") != "ok":
                raise ModelRequestError(result.get("error_type", result.get("status", "unknown")))
            usage = result.get("usage")
            record["usage"] = usage
            record["text"] = result["text"]
            return ModelReply(result["text"], usage=usage, model=self.model)
        except BaseException as exc:
            record.update(status="error", error_type=type(exc).__name__)
            raise
        finally:
            record["finished_monotonic"] = time.monotonic()
            record["seconds"] = record["finished_monotonic"] - started
            self._log.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
            self._log.flush()

    def close(self):
        if self.process.poll() is None:
            self.process.stdin.close()
            try:
                self.process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.process.terminate()
                try:
                    self.process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait()
        self._log.close()
        self._stderr.close()


class RoleRoutedModel:
    """Two local workers behind the host's existing model and cost interface."""

    def __init__(self, actor, helper, log_path):
        self.actor, self.helper = actor, helper
        self.model, self.helper_model_name = actor.model, helper.model
        self.calls, self.context = [], {}
        self._log = Path(log_path).open("x", encoding="utf-8")

    def generate(self, messages, *, role="actor", max_tokens=512, timeout=60):
        client = self.helper if role in {"helper", "consolidation", "helper_preflight"} else self.actor
        client.context = deepcopy(self.context)
        start = len(client.calls)
        try:
            return client.generate(messages, role=role, max_tokens=max_tokens, timeout=timeout)
        finally:
            # PipeModel records failed calls too. Preserve its full record while
            # giving every role one host-wide order for consultation IDs/costs.
            for call in client.calls[start:]:
                record = {**call, "call_id": len(self.calls) + 1, "model": client.model}
                self.calls.append(record)
                self._log.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
            self._log.flush()

    def close(self):
        try:
            self.helper.close()
        finally:
            try:
                self.actor.close()
            finally:
                self._log.close()


class RoleModel:
    def __init__(self, model, role, max_tokens, remaining=None):
        self.client, self.role, self.max_tokens = model, role, max_tokens
        self.model = (getattr(model, "helper_model_name", getattr(model, "model", None))
                      if role in {"helper", "consolidation"} else getattr(model, "model", None))
        self.remaining = remaining
        self.fatal_error = None

    def generate(self, messages, *, timeout):
        if self.remaining is not None:
            timeout = min(timeout, self.remaining())
        if timeout <= 0:
            raise ModelRequestError("RequestTimeoutError")
        try:
            return self.client.generate(messages, role=self.role, max_tokens=self.max_tokens, timeout=timeout)
        except ModelRequestError as error:
            if error.reason not in ("ContextLimitError", "RequestTimeoutError", "timeout"):
                self.fatal_error = error
            raise
        except Exception as error:
            self.fatal_error = error
            raise


def public_query(query):
    """Explicit projection: never pass native metadata or schema/scorer objects."""
    return {"prompt": query.prompt, "question_id": query.instance_id,
            "question_index": query.instance_index}


ADVICE_PREFIX = "Optional EGAB advice (not an executed action):\n"


def collaboration_config(plan, *, retain_experience):
    """Use the same task resources for live and public-cut collaboration."""
    plan = {**CALLER_DEFAULTS, **plan}
    return CollaborationConfig(
        max_steps=plan.get("helper_steps_per_request", 2),
        max_model_calls=plan.get("helper_calls_per_question", 6),
        max_requests=plan.get("helper_requests_per_question", CALLER_DEFAULTS["helper_requests_per_question"]),
        timeout=plan.get("helper_timeout_seconds", 20),
        max_delivery_chars=plan.get("helper_max_delivery_chars", 12000),
        memory_max_facts=plan["memory_max_facts"],
        memory_max_chars=plan["memory_max_chars"],
        retain_experience=retain_experience,
    )


def collaboration_context(plan, receipt_count, *, actor_calls=None):
    context = {"queries_executed": receipt_count,
               "queries_remaining": max(0, plan.get("query_budget", 15) - receipt_count)}
    if actor_calls is not None:
        context["actor_calls_remaining"] = max(0, plan["actor_max_calls_per_question"] - actor_calls)
    return context


def collaboration_advice_message(data):
    advice = deepcopy(data)
    if advice.get("status") == "ok":
        commands = observation_commands(advice.get("message", ""))
        if len(commands) == 1 and not multiple_statement_problem(commands[0]):
            # Translate an already delivered suggestion into the actor's native
            # grammar. No action is selected or executed here. Keeping the SQL
            # intact avoids losing paired fields or adding guessed filters when
            # the actor copies it out of a paragraph.
            advice["suggested_action"] = {"action": "QUERY", "content": commands[0]}
            advice["suggestion_scope"] = ("Optional next QUERY, not executed. If using it, preserve its "
                                          "columns and predicates; they target a specific evidence gap.")
    return {"role": "user", "content": ADVICE_PREFIX + json.dumps(advice, ensure_ascii=False)}


def advice_sql(message):
    """Check explicit advice commands; execution proposals are checked separately."""
    candidates = observation_commands(message)
    # Explicit parentheses bound these commands even when the model uses prose.
    candidates.extend(re.findall(
        r"\bPRAGMA\s+(?:table_info|table_xinfo|foreign_key_list)\s*\(\s*(?:[A-Za-z_]\w*|'[^'\n]+'|\"[^\"\n]+\")\s*\)",
        message, flags=re.I))
    return list(dict.fromkeys(candidates))


class DatabaseSession:
    """Per-run collaboration state, independent of the native evaluator class."""

    def __init__(self, model, plan, arm, run_index, out):
        if arm not in SUPPORTED_ARMS:
            raise ValueError("Unknown experiment arm")
        self.model, self.plan, self.arm, self.run_index = model, plan, arm, run_index
        self.out = Path(out)
        self.bank = ExperienceBank(max_facts=plan["memory_max_facts"], max_chars=plan["memory_max_chars"])
        self.stage = "pre_migration"
        self.current = None
        self.receipts = []
        self.messages = []
        self.episodes = []
        self.helper = None
        self.collaboration = None
        self.helper_model = None
        self.response_deadline = None
        self.actor_sources = {}
        self.historical_evidence = {}
        self.evidence_slot_index = None
        self.proposed_observation_link = None

    def on_demand(self):
        return self.plan.get("protocol_revision", 0) >= 7

    def explicit_chat(self):
        return self.plan.get("protocol_revision", 0) >= 8

    def pre_action_brief(self):
        # Older frozen plans deliberately keep their original chat behavior.
        return self.plan.get("assistance_mode", "chat") == "brief"

    def query_guard(self):
        if self.on_demand():
            return self.arm not in ("baseline", ENTRY_CONTROL_ARM) and self.arm in self.plan.get("query_guard_arms", [])
        return self.arm not in ("baseline", ENTRY_CONTROL_ARM)

    def remaining(self):
        if self.current is None:
            return 0
        now = time.monotonic()
        seconds = self.plan["question_wall_seconds"] - (now - self.current["started"])
        if self.response_deadline is not None:
            seconds = min(seconds, self.response_deadline - now)
        return max(0, seconds)

    def semantic_assistance(self):
        return self.arm not in ("baseline", ENTRY_CONTROL_ARM) and self.plan.get("semantic_assistance", False)

    def semantic_context(self, context=None):
        """Add the bounded task contract and latest host diagnostics to helper calls.

        The on-demand protocol owns the request lifecycle in ``CollaborationSession``
        rather than in this adapter, so semantic callers must pass the same
        caller-owned context explicitly on both ``brief`` and ``ask`` paths.  Keep
        this seam small and detached: the helper may read these fields, but it
        cannot mutate the session contract or receipts.
        """
        context = dict(context or {})
        if self.semantic_assistance():
            def helper_diagnostic(diagnostic):
                # The host persists canonical Qn:Om receipt IDs; this session
                # exposes its current receipts as Om. Advice must cite the IDs
                # it can actually select, without losing historical Q IDs.
                value = deepcopy(diagnostic)
                if value:
                    for item in [value, *value.get("blocking_issues", []), *value.get("warnings", [])]:
                        if "evidence_ids" in item:
                            prefix = f"Q{self.current['question_index']}:"
                            item["evidence_ids"] = [identifier.removeprefix(prefix)
                                                    for identifier in item["evidence_ids"]]
                return value
            context.update(
                task_contract=deepcopy(self.task_contract),
                last_query_diagnostic=helper_diagnostic(self.current.get("last_query_diagnostic")),
                last_answer_diagnostic=helper_diagnostic(self.current.get("last_answer_diagnostic")),
            )
        return context

    def semantic_request(self, request):
        """Keep helper suggestions tied to the original task conditions."""
        if not self.semantic_assistance():
            return request
        return request + ("\nKeep every original condition and aggregation grain. A missing column calls for "
                          "schema/role discovery, never deleting the condition. Distinguish unresolved mapping, "
                          "units and joins from observed facts. Suggest one exact QUERY with a clear evidence target, "
                          "or explicitly request a missing observation. Empty name searches must broaden. "
                          "Use calculate only for explicit supported operands; do not infer a formula from them.")

    def semantic_call_allowance(self, trigger):
        """Leave the configured final-check budget available during brief polling."""
        report = self.collaboration.report()
        request_limit = self.collaboration.config.max_requests
        calls = report["remaining_model_calls"]
        if trigger != "answer_check":
            if request_limit is not None:
                request_limit -= self.plan.get("reserve_answer_check_requests", 0)
            calls -= self.plan.get("reserve_answer_check_calls", 0)
        reason = ("reserved_final_request" if request_limit is not None
                  and report["requests"] >= request_limit else
                  "reserved_final_calls" if calls <= 0 else None)
        if reason:
            self.current.setdefault("consultation_skips", []).append({"trigger": trigger, "reason": reason})
            return 0
        return calls

    def public_constraints(self):
        return [item for item in self.constraints()
                if not item.get("instance_complete") and item.get("outcome") != "terminal"]

    def validate_advice(self, arguments, *, task, question, sources, context, prior_replies):
        """Check advice using only currently registered, same-stage public data."""
        progress = arguments.get("progress") or {}
        text = "\n".join([arguments.get("message", ""), progress.get("completed", ""),
                           progress.get("remaining", "")])
        evidence = self.public_constraints()
        for sql in advice_sql(text):
            reason = advice_problem(sql, evidence)
            if reason:
                return reason
            diagnostic = assess_query(self.task_contract, sql, self.receipts)
            if diagnostic.get("blocking_issues"):
                return "Preserve the original task: " + "; ".join(
                    item["message"] for item in diagnostic["blocking_issues"][:3])
        # Only selected evidence can justify a claim in this reply. Flatten
        # catalog projections but retain their source limitations.
        selected, seen = [], set()
        pending = [*arguments.get("sources", []), *progress.get("evidence_ids", [])]
        while pending:
            identifier = pending.pop(0)
            if identifier in seen:
                continue
            seen.add(identifier)
            source = sources.get(identifier, {})
            if source.get("stage", self.stage) != self.stage or source.get("status") == "stale":
                continue
            pending.extend(source.get("evidence_ids", []))
            for projection in source.get("projections", [source]):
                if projection.get("source") == "main_observation" and not projection.get("truncated"):
                    projection = {**projection, **annotate_receipt(
                        projection.get("action", {}), projection.get("observation", ""))}
                selected.append({**projection, "evidence_id": projection.get("evidence_id", identifier)})
        # Citation order is chosen by the model, not observation time. A later
        # confirming schema must supersede an older missing-column receipt even
        # when the reply cites the newer receipt first.
        def observation_order(source):
            identifier = source.get("evidence_id", "")
            current = re.fullmatch(r"O([0-9]+)", identifier)
            historical = re.fullmatch(r"Q([0-9]+):O([0-9]+)", identifier)
            if current:
                return (2, self.current["question_index"], int(current.group(1)))
            if historical:
                return (1, int(historical.group(1)), int(historical.group(2)))
            return (0, 0, 0)
        selected.sort(key=observation_order)
        return (unsupported_mapping(text, selected, task=task) or contradicted_schema_claim(text, selected)
                or unsupported_result_claim(text))

    def query_recovery(self):
        """Bound rejected proposals without executing or inventing an action.

        A rejection does not add an observation. Count the whole stalled segment,
        rather than allowing cosmetic SQL edits to reset the repair budget.
        """
        count = sum(item["receipt_count"] == len(self.receipts)
                    for item in self.current["proposal_rejections"])
        if count < 2:
            return False
        public = self.public_constraints()
        properties = [item for source in public
                      for item in [source.get("schema", {}), *source.get("knowledge", [])]
                      if isinstance(item, dict)]
        tables = list(dict.fromkeys(table for item in properties
                      for table in ([item["table"]] if item.get("table") else
                                    item.get("tables", []) if item.get("kind") == "table_list" else [])))
        # These are optional public discovery examples, not host-issued actions.
        examples = ["PRAGMA table_info('" + table.replace("'", "''") + "')"
                    for table in tables[:4]]
        if not examples:
            examples = ["SELECT name FROM sqlite_master WHERE type='table'"]
        event = {"receipt_count": len(self.receipts), "rejections_without_observation": count,
                 "actor_call": self.current["actor_calls"], "discovery_examples": examples}
        self.current.setdefault("query_recovery", []).append(event)
        limit = self.plan.get("max_query_rejections_without_observation", 4)
        if count >= limit:
            self.current["host_limit"] = "proposal_repair_limit"
            event["status"] = "stopped_without_environment_action"
            return True
        self.messages.append({"role": "user", "content":
            "Proposal repair is stalled: " + str(count) + " proposals were rejected without a new "
            "environment observation. Cosmetic rewrites do not add evidence. Choose one different "
            "schema discovery action using an observed identifier, or submit only an answer supported "
            "by current data. Optional discovery examples: " + json.dumps(examples) +
            ". These examples were not executed and do not establish category, units, joins or correctness. "
            "Keep the original task conditions; do not keep guessing the rejected field."})
        event["status"] = "discovery_requested"
        return False

    def constraints(self):
        # Stale schema is a revalidation warning, never an active veto.
        history = [entry for fact in self.current.get("experience_snapshot", {}).get("facts", [])
                   for entry in fact.get("evidence", []) if fact["stage"] == self.stage]
        # Retrieval order is relevance order. Guards need observation order so
        # a fresh schema can discharge an older missing-object error.
        history.sort(key=lambda entry: tuple(map(int, re.fullmatch(r"Q([0-9]+):O([0-9]+)",
                                                                  entry["evidence_id"]).groups())))
        return history + self.receipts

    def consult_chat(self, question, *, candidate=None):
        """Translate only an actor's explicit message to the common tool."""
        call_start = len(self.model.calls)
        context = self.semantic_context(collaboration_context(self.plan, len(self.receipts)))
        arguments = {"question": self.semantic_request(question), "context": context}
        if candidate is not None:
            arguments["candidate"] = candidate
        if self.arm == ENTRY_CONTROL_ARM:
            sequence = self.current.setdefault("entry_control_reply_sequence", 0) + 1
            self.current["entry_control_reply_sequence"] = sequence
            data = {
                "reply_id": f"entry-control-q{self.current['question_index']}-ask-{sequence}",
                "status": "no_information",
                "message": "The entry control arm provides no EGAB information.",
                "sources": [],
                "delivered_evidence": [],
            }
        else:
            data = self.collaboration.as_tool().execute(arguments)
        if self.helper_model is not None and self.helper_model.fatal_error is not None:
            raise self.helper_model.fatal_error
        actor_message = collaboration_advice_message(data)["content"]
        previous = self.current["consultations"][-1]["reply"] if self.current["consultations"] else None
        new_delivery = previous is None or previous["reply_id"] != data["reply_id"]
        # Every explicit tool call needs a result, including a cached budget
        # refusal. A reused reply does not spend another helper call or job.
        self.messages.append({"role": "user", "content": actor_message})
        self.current["experience_snapshot"] = deepcopy(
            self.collaboration.report().get("experience_snapshot", {})
            if self.collaboration is not None else {})
        self.current["retrieval_diagnostics"] = deepcopy(
            self.collaboration.report().get("retrieval_diagnostics", {})
            if self.collaboration is not None else {})
        self.current["consultations"].append({
            "trigger": "explicit", "receipt_count": len(self.receipts), "context": context,
            "candidate": deepcopy(candidate), "call_ids": [
                call.get("call_id", call_start + index + 1)
                for index, call in enumerate(self.model.calls[call_start:])],
            "reply": deepcopy(data), "actor_advice": actor_message, "actor_delivery_new": new_delivery,
            "actor_evidence_ids": [item["evidence_id"] for item in data["delivered_evidence"]],
            "delivery_after_actor_calls": self.current["actor_calls"],
            "response_deadline_monotonic": self.response_deadline,
            "delivered_monotonic": time.monotonic()})
        return data

    def consult_brief(self):
        if self.collaboration is None or self.remaining() <= 2:
            return None
        options = {}
        if self.semantic_assistance():
            allowance = self.semantic_call_allowance("brief")
            if allowance <= 0:
                return None
            options["max_model_calls"] = allowance
        context = self.semantic_context(collaboration_context(
            self.plan, len(self.receipts), actor_calls=self.current["actor_calls"]))
        call_start, request_start = len(self.model.calls), self.collaboration.requests
        reply = self.collaboration.brief(context=context, **options)
        if self.helper_model.fatal_error is not None:
            raise self.helper_model.fatal_error
        report = self.collaboration.report()
        self.current["experience_snapshot"] = deepcopy(report["experience_snapshot"])
        self.current["retrieval_diagnostics"] = deepcopy(report["retrieval_diagnostics"])
        if self.collaboration.requests == request_start:
            return None
        delivered = reply is not None and self.remaining() > 0
        data = reply.to_dict() if reply is not None else None
        attempt = {"trigger": "brief", "receipt_count": len(self.receipts), "context": context,
                   "call_ids": [call.get("call_id", call_start + index + 1)
                                for index, call in enumerate(self.model.calls[call_start:])],
                   "reply": data, "actor_delivery_new": delivered,
                   "delivery_after_actor_calls": self.current["actor_calls"],
                   "response_deadline_monotonic": self.response_deadline}
        if not delivered:
            attempt["status"] = "late_helper_response" if reply is not None else "no_advice"
            self.current.setdefault("brief_attempts", []).append(attempt)
            return None
        message = collaboration_advice_message(data)
        actor_message = message["content"]
        self.messages.append(message)
        self.current["consultations"].append({**attempt, "actor_advice": actor_message,
            "actor_evidence_ids": [item["evidence_id"] for item in data["delivered_evidence"]],
            "delivered_monotonic": time.monotonic()})
        return data

    def consult_on_demand(self, trigger, request, *, candidate=None):
        if self.collaboration is None or self.remaining() <= 2:
            return None
        report = self.collaboration.report()
        request_limit = self.collaboration.config.max_requests
        if trigger != "explicit" and (report["remaining_model_calls"] <= 0 or
                request_limit is not None and report["requests"] >= request_limit):
            return None
        options = {}
        if self.semantic_assistance():
            allowance = self.semantic_call_allowance(trigger)
            if allowance <= 0:
                return None
            options["max_model_calls"] = allowance
        call_start = len(self.model.calls)
        context = self.semantic_context({"trigger": trigger, "queries_executed": len(self.receipts),
                   "queries_remaining": max(0, self.plan.get("query_budget", 15) - len(self.receipts))})
        # Brief uses the same modern reply and source delivery as chat. The
        # legacy observation-request handshake remains exclusive to old plans.
        discuss = self.collaboration.chat if self.pre_action_brief() else self.collaboration.ask
        reply = discuss(self.semantic_request(request), candidate=candidate, context=context, **options)
        if self.helper_model.fatal_error is not None:
            raise self.helper_model.fatal_error
        data = reply.to_dict()
        raw_reply = deepcopy(data)
        if self.remaining() <= 0:
            data.update(kind="unavailable", status="late_helper_response",
                        message="EGAB response arrived after the host deadline.")
        if self.pre_action_brief():
            actor_message = collaboration_advice_message(data)["content"]
            self.messages.append({"role": "user", "content": actor_message})
            report = self.collaboration.report()
            self.current["experience_snapshot"] = deepcopy(report.get("experience_snapshot", {}))
            self.current["retrieval_diagnostics"] = deepcopy(report.get("retrieval_diagnostics", {}))
            self.current["consultations"].append({
                "trigger": trigger, "receipt_count": len(self.receipts), "context": context,
                "candidate": deepcopy(candidate),
                "call_ids": [call.get("call_id", call_start + index + 1)
                             for index, call in enumerate(self.model.calls[call_start:])],
                "reply": data, "raw_reply": raw_reply, "actor_advice": actor_message,
                "actor_evidence_ids": [item["evidence_id"] for item in data["delivered_evidence"]],
                "delivery_after_actor_calls": self.current["actor_calls"],
                "response_deadline_monotonic": self.response_deadline,
                "delivered_monotonic": time.monotonic()})
            return data
        # Evidence retrieval, projection, citation tracking and accumulation are
        # EGAB implementation responsibilities. This adapter delivers the reply
        # and lets the session maintain its single actor evidence slot.
        advice = {key: deepcopy(data[key]) for key in
                  ("kind", "message", "status", "progress", "scope", "unknowns", "request", "job_id", "delivery")
                  if key in data}
        if data.get("request") and data["kind"] == "need_observation":
            advice["observation_response"] = (
                "Add \"response_to\":" + json.dumps(data["request"]["id"]) +
                " to the QUERY that obtains this requested observation. "
                "The main agent chooses and executes the SQL; do not send another ASK_EGAB first.")
        advice["tool_observations"] = [deepcopy(item) for item in data.get("evidence", [])
                                      if item.get("tool") in {"calculate", "read_public_evidence"}]
        actor_message = ADVICE_PREFIX + json.dumps(advice, ensure_ascii=False)
        self.messages.append({"role": "user", "content": actor_message})
        report = self.collaboration.report()
        self.current["experience_snapshot"] = deepcopy(report.get("experience_snapshot", {}))
        self.current["retrieval_diagnostics"] = deepcopy(report.get("retrieval_diagnostics", {}))
        delivered = data.get("delivery", {}).get("delivered_ids", [])
        self.current["consultations"].append({
            "trigger": trigger, "receipt_count": len(self.receipts), "context": context,
            "candidate": deepcopy(candidate),
            "call_ids": [call.get("call_id", call_start + index + 1)
                         for index, call in enumerate(self.model.calls[call_start:])],
            "reply": data, "raw_reply": raw_reply, "actor_advice": actor_message,
            "actor_evidence_ids": list(delivered),
            "delivery_after_actor_calls": self.current["actor_calls"],
            "response_deadline_monotonic": self.response_deadline,
            "delivered_monotonic": time.monotonic()})
        return data

    def parse_actor_proposal(self, text):
        """Handle local collaboration actions before the native QUERY/ANSWER seam."""
        if not self.on_demand() or self.arm == "baseline" or self.pre_action_brief():
            return parse_database_action(text), None
        value = strict_object(text)
        if value.get("action") == "ASK_EGAB":
            if (not {"action", "content"} <= set(value)
                    or not set(value) <= {"action", "content", "candidate"}
                    or not isinstance(value["content"], str) or not value["content"].strip()):
                raise ValueError("ASK_EGAB requires a nonempty content string and optional candidate")
            candidate = value.get("candidate")
            if candidate is not None:
                candidate = parse_database_action(json.dumps(candidate, ensure_ascii=False))
            if self.explicit_chat():
                self.consult_chat(value["content"], candidate=candidate)
            else:
                self.consult("explicit", value["content"], candidate=candidate)
            return None, None
        if self.explicit_chat():
            return parse_database_action(json.dumps(value, ensure_ascii=False)), None
        has_response_to = "response_to" in value
        response_to = value.pop("response_to", None)
        action = parse_database_action(json.dumps(value, ensure_ascii=False))
        if has_response_to:
            pending = self.collaboration.pending_request
            if (action["action"] != "QUERY" or not isinstance(response_to, str)
                    or not pending or response_to != pending["id"]):
                raise ValueError("QUERY response_to must match the current EGAB observation request id")
        return action, response_to

    def consult(self, trigger, request, *, candidate=None):
        if self.on_demand():
            return self.consult_on_demand(trigger, request, candidate=candidate)
        if self.collaboration is None or self.remaining() <= 2:
            return None
        request_limit = self.plan.get("helper_requests_per_question", CALLER_DEFAULTS["helper_requests_per_question"])
        remaining_calls = self.collaboration.report()["remaining_model_calls"]
        if self.semantic_assistance() and trigger != "answer_check":
            request_limit -= self.plan.get("reserve_answer_check_requests", 1)
            remaining_calls -= self.plan.get("reserve_answer_check_calls", 2)
        if self.collaboration.requests >= request_limit:
            self.current.setdefault("consultation_skips", []).append({
                "trigger": trigger, "reason": "reserved_final_request" if self.semantic_assistance() else "request_limit"})
            return None
        if remaining_calls <= 0:
            self.current.setdefault("consultation_skips", []).append({
                "trigger": trigger, "reason": "reserved_final_calls" if self.semantic_assistance() else "call_limit"})
            return None
        call_start = len(self.model.calls)
        context = self.semantic_context({"trigger": trigger, "queries_executed": len(self.receipts),
                   "queries_remaining": max(0, self.plan.get("query_budget", 15) - len(self.receipts))})
        request = self.semantic_request(request)
        reply_to = (self.collaboration.pending_question or {}).get("reply_id")
        options = {"max_model_calls": remaining_calls} if self.semantic_assistance() else {}
        reply = self.collaboration.ask(request, reply_to=reply_to, context=context, **options)
        # Agent catches model exceptions to return a status. Infrastructure
        # failures still terminate this campaign rather than silently degrading.
        if self.helper_model.fatal_error is not None:
            raise self.helper_model.fatal_error
        data = reply.to_dict()
        raw_reply = deepcopy(data)
        if self.remaining() <= 0:
            data.update(kind="unavailable", status="late_helper_response",
                        message="EGAB response arrived after the host deadline.")
        checker = advice_problem if self.semantic_assistance() else blocked_sql
        conflicts = [reason for sql in advice_sql(data["message"])
                     if (reason := checker(sql, self.constraints()))]
        if conflicts:
            data.update(kind="unavailable", status="contradicted_advice",
                        message="EGAB's proposed SQL conflicts with public negative evidence: " + "; ".join(conflicts))
        # Auxiliary tool observations are returned and logged in raw_reply;
        # only explicit registered M/Q/O sources enter the pinned evidence slot.
        registered_reply = deepcopy(data)
        registered_reply["evidence"] = [item for item in data.get("evidence", [])
            if item.get("evidence_id") in self.historical_evidence or re.fullmatch(r"O[1-9][0-9]*", item.get("evidence_id", ""))]
        delivered_sources = cited_sources(registered_reply, self.historical_evidence)
        self.actor_sources.update(delivered_sources)
        self.messages[self.evidence_slot_index]["content"] = evidence_slot(self.actor_sources, self.receipts)
        # Advice retains its citations and qualifications; their bodies have a
        # single fixed location instead of being repeated on each consultation.
        advice = {key: deepcopy(data[key]) for key in ("kind", "message", "status", "progress")}
        advice["evidence_ids"] = list(delivered_sources)
        if self.semantic_assistance():
            advice["tool_observations"] = [deepcopy(item) for item in data.get("evidence", [])
                                         if item.get("tool") in {"calculate", "read_public_evidence"}]
        actor_message = ADVICE_PREFIX + json.dumps(advice, ensure_ascii=False)
        self.messages.append({"role": "user", "content": actor_message})
        event = {"trigger": trigger, "receipt_count": len(self.receipts), "context": context,
                 "call_ids": [call.get("call_id", call_start + index + 1)
                              for index, call in enumerate(self.model.calls[call_start:])],
                 "reply": data, "raw_reply": raw_reply, "actor_advice": actor_message,
                 "actor_evidence_ids": list(delivered_sources),
                 "delivery_after_actor_calls": self.current["actor_calls"],
                 "response_deadline_monotonic": self.response_deadline,
                 "delivered_monotonic": time.monotonic()}
        self.current["consultations"].append(event)
        if trigger == "initial":
            self.current["consultation"] = data
        return data

    def start_question(self, query):
        visible = public_query(query)
        if self.current is not None:
            raise RuntimeError("Previous question was not completed")
        if "NOTICE: The live database schema or contents may have changed" in visible["prompt"]:
            self.stage = "post_migration"
            if not self.on_demand():
                self.bank.advance_stage(self.stage)
        if not self.on_demand() and self.arm != "egab_experience":
            self.bank = ExperienceBank(max_facts=self.plan["memory_max_facts"], max_chars=self.plan["memory_max_chars"])
            self.bank.advance_stage(self.stage)
        self.current = {**visible, "stage": self.stage, "arm": self.arm, "run_index": self.run_index,
                        "started": time.monotonic(), "actor_calls": 0, "actions": [],
                        "validation_errors": [], "call_start": len(self.model.calls),
                        "consultations": [], "proposal_rejections": []}
        self.current["question_started_monotonic"] = self.current["started"]
        self.current["question_deadline_monotonic"] = self.current["started"] + self.plan["question_wall_seconds"]
        self.model.context = {"arm": self.arm, "run_index": self.run_index,
                              "question_index": visible["question_index"], "question_id": visible["question_id"],
                              "response_deadline_monotonic": self.response_deadline,
                              "question_deadline_monotonic": self.current["question_deadline_monotonic"]}
        self.receipts = []
        self.executed_action = None
        self.executed_metadata = {}
        self.proposed_observation_link = None
        self.pending_feedback = None
        self.answer_checked = False
        self.answer_check_pending = None
        self.answer_repairs = 0
        self.task_contract = build_task_contract(visible["prompt"]) if self.semantic_assistance() else {}
        self.messages = [{"role": "system", "content": ACTOR_INSTRUCTIONS},
                         {"role": "user", "content": visible["prompt"]}]
        self.prefix_count = 2
        self.actor_sources = {}
        self.historical_evidence = {}
        self.evidence_slot_index = None
        if self.arm == "baseline":
            return
        if self.on_demand():
            # Keep the baseline bytes untouched; B/C extend the same system
            # instruction at the same priority as its original action grammar.
            if not self.pre_action_brief():
                self.messages[0]["content"] += "\n" + (CHAT_ACTIONS if self.explicit_chat() else COLLABORATION_ACTIONS)
            if self.arm == ENTRY_CONTROL_ARM:
                # This arm deliberately stops at the shared entry seam. It has
                # the same actor-visible prompt as B/C, but no helper/session,
                # retrieval, tools, guard, experience or consolidation.
                self.current["experience_snapshot"] = {}
                self.current["retrieval_diagnostics"] = {}
                self.prefix_count = len(self.messages)
                return
            if self.semantic_assistance():
                self.current["task_contract"] = deepcopy(self.task_contract)
                self.messages.append({"role": "user", "content":
                    "EGAB task conditions (a public-prompt checklist, not verified completion):\n" +
                    json.dumps(self.task_contract, ensure_ascii=False) +
                    "\nRetain these conditions when repairing SQL. Query execution success alone does not establish "
                    "answer correctness. Verify category/dataset, column roles, units and joins; preserve zero/NULL "
                    "as unresolved when the population or denominator is unverified. Use explicit SQL arithmetic "
                    "and rounding after obtaining the correct inputs. Advice is optional."})
            if not self.explicit_chat():
                self.evidence_slot_index = len(self.messages)
                self.messages.append({"role": "user", "content": EVIDENCE_SLOT + "{}"})
            if self.helper is None:
                self.helper_model = RoleModel(self.model, "helper", self.plan["helper_max_tokens"], self.remaining)
                options = {"response_validator": self.validate_advice} if self.semantic_assistance() else {}
                self.helper = EGAB(self.helper_model, experience=True, **options,
                    config=collaboration_config(self.plan, retain_experience=self.arm == "egab_experience"))
            # A replay may rebuild the helper's experience before this first
            # question. Attach the current host policy on that path as well.
            if self.semantic_assistance():
                self.helper.response_validator = self.validate_advice
            self.collaboration = self.helper.start(
                visible["prompt"], task_id=str(visible["question_id"]), environment=self.stage,
                environment_id="clbench-database", question_index=visible["question_index"],
                deadline=self.current["question_deadline_monotonic"],
                observations={"available_actions": ["QUERY", "ANSWER"], "stage": self.stage})
            self.bank = self.helper.experience
            if not self.explicit_chat():
                self.historical_evidence = self.collaboration.historical_evidence
            self.current["experience_snapshot"] = deepcopy(
                self.collaboration.report().get("experience_snapshot", {}))
            self.current["retrieval_diagnostics"] = deepcopy(
                self.collaboration.report().get("retrieval_diagnostics", {}))
            self.prefix_count = len(self.messages)
            return
        if self.semantic_assistance():
            self.current["task_contract"] = deepcopy(self.task_contract)
            self.messages.append({"role": "user", "content":
                "EGAB task conditions (a public-prompt checklist, not verified completion):\n" +
                json.dumps(self.task_contract, ensure_ascii=False) +
                "\nRetain these conditions when repairing SQL. Query execution success alone does not establish "
                "answer correctness. Verify category/dataset, column roles, units and joins; preserve zero/NULL "
                "as unresolved when the population or denominator is unverified. Use explicit SQL arithmetic "
                "and rounding after obtaining the correct inputs. Advice is optional."})
        memory = self.bank.snapshot(visible["prompt"], self.stage)
        self.current["experience_snapshot"] = deepcopy(memory)
        self.current["retrieval_diagnostics"] = deepcopy(self.bank.retrieval_diagnostics)
        self.historical_evidence = historical_sources(memory)
        self.evidence_slot_index = len(self.messages)
        self.messages.append({"role": "user", "content": evidence_slot({}, [])})
        self.helper_model = RoleModel(self.model, "helper", self.plan["helper_max_tokens"], self.remaining)
        options = ({"tools": public_tools(self.receipts, self.historical_evidence),
                    "response_validator": self.validate_advice} if self.semantic_assistance() else {})
        self.helper = EGAB(self.helper_model, **options,
                           config=CollaborationConfig(max_steps=self.plan.get("helper_steps_per_request", 2),
                                                      max_model_calls=self.plan.get("helper_calls_per_question", 6),
                                                      timeout=self.plan.get("helper_timeout_seconds", 20)))
        self.collaboration = self.helper.start(
            visible["prompt"], task_id=str(visible["question_id"]), environment_id="clbench-database",
            historical_evidence=self.historical_evidence,
            observations={"available_actions": ["QUERY", "ANSWER"], "stage": self.stage})
        self.consult("initial", CONSULTATION)
        self.prefix_count = len(self.messages)

    def respond(self, query):
        response_started = time.monotonic()
        self.response_deadline = response_started + self.plan["response_timeout_seconds"] - 2
        if self.current is None:
            self.start_question(query)
        elif query.instance_id != self.current["question_id"]:
            raise RuntimeError("Native question boundary was lost")
        window = {"started_monotonic": response_started, "deadline_monotonic": self.response_deadline,
                  "receipt_count": len(self.receipts)}
        self.current.setdefault("response_windows", []).append(window)
        self.model.context.update(response_deadline_monotonic=self.response_deadline,
                                  question_deadline_monotonic=self.current["question_deadline_monotonic"])
        if self.pre_action_brief():
            self.consult_brief()
        if not self.explicit_chat() and self.pending_feedback:
            trigger, request = self.pending_feedback
            self.pending_feedback = None
            self.consult(trigger, request)
        remaining = self.remaining()
        while self.current["actor_calls"] < self.plan["actor_max_calls_per_question"] and remaining > 0:
            self.current["actor_calls"] += 1
            try:
                if self.explicit_chat() or self.evidence_slot_index is None:
                    messages, omitted = actor_context(self.messages, self.prefix_count,
                                                      self.plan.get("actor_history_chars", 48000))
                elif self.on_demand():
                    messages, omitted, fallback_ids = self.collaboration.actor_context(
                        self.messages, self.prefix_count, self.plan.get("actor_history_chars", 48000),
                        slot_index=self.evidence_slot_index, receipts=self.receipts)
                    self.current.setdefault("context_evidence", []).append({
                        "current_receipt_readbacks": fallback_ids,
                        "evidence_slot_chars": len(messages[self.evidence_slot_index]["content"])})
                else:
                    messages, omitted, fallback_ids = evidence_context(
                        self.messages, self.prefix_count, self.plan.get("actor_history_chars", 48000),
                        self.actor_sources, self.receipts, self.evidence_slot_index)
                    self.current.setdefault("context_evidence", []).append({
                        "source_ids": list(self.actor_sources), "current_receipt_readbacks": fallback_ids,
                        "evidence_slot_chars": len(messages[self.evidence_slot_index]["content"])})
            except ValueError:
                self.current["host_limit"] = "actor_context_limit"
                break
            self.current.setdefault("context_omissions", []).append(omitted)
            try:
                reply = self.model.generate(messages, role="actor", max_tokens=self.plan["actor_max_tokens"],
                                            timeout=min(remaining, self.plan["response_timeout_seconds"]))
            except ModelRequestError as exc:
                if exc.reason not in ("ContextLimitError", "RequestTimeoutError", "timeout"):
                    raise
                self.current["host_limit"] = exc.reason
                break
            self.messages.append({"role": "assistant", "content": reply.text})
            if (time.monotonic() >= self.response_deadline
                    or time.monotonic() - self.current["started"] >= self.plan["question_wall_seconds"]):
                self.current["host_limit"] = "late_model_response"
                self.current.setdefault("discarded_proposals", []).append(reply.text)
                break
            try:
                action, response_to = self.parse_actor_proposal(reply.text)
                if action is None:
                    remaining = self.remaining()
                    continue
                if action["action"] == "QUERY" and self.query_guard():
                    # The opt-in guard checks proposals against public evidence,
                    # including complete catalogs. Default arms remain unchanged
                    # because query_guard() is false for them.
                    reason = (multiple_statement_problem(action["content"])
                              or blocked_sql(action["content"], self.constraints())
                              or catalog_problem(action["content"], self.constraints(),
                                  check_pragma=self.semantic_assistance() and
                                  (not self.on_demand() or self.pre_action_brief())))
                    if self.semantic_assistance():
                        diagnostic = assess_query(self.task_contract, action["content"], self.receipts)
                        self.current["last_query_diagnostic"] = deepcopy(diagnostic)
                        self.current.setdefault("query_diagnostics", []).append({
                            "actor_call": self.current["actor_calls"], "receipt_count": len(self.receipts),
                            "sql": action["content"], "diagnostic": diagnostic})
                        reason = reason or schema_problem(action["content"], self.constraints(),
                                                          include_columns=True,
                                                          rejections=self.current["proposal_rejections"])
                        if diagnostic.get("blocking_issues"):
                            reason = reason or "; ".join(item["message"] for item in diagnostic["blocking_issues"][:3])
                    if reason:
                        self.current["proposal_rejections"].append({
                            "action": action, "reason": reason, "receipt_count": len(self.receipts),
                            "actor_call": self.current["actor_calls"]})
                        self.messages.append({"role": "user", "content":
                            "Host rejected this unexecuted proposal because it contradicts public evidence: " + reason +
                            ". No QUERY was executed or spent. Inspect schema or change the failed assumption."})
                        if self.semantic_assistance() and self.query_recovery():
                            break
                        if (self.semantic_assistance() and self.on_demand()
                                and self.plan.get("assistance_mode") == "brief"
                                and self.remaining() > 2):
                            # The rejected candidate is new public task progress,
                            # not a new environment receipt. Give the collaborator
                            # the actual proposal once per stalled segment so it
                            # can explain the correction instead of polling the
                            # same already-consumed observations again.
                            rejected_here = sum(item["receipt_count"] == len(self.receipts)
                                                for item in self.current["proposal_rejections"])
                            task_filter_repair = any(
                                item["code"] == "whole_dataset_category_filter"
                                for item in diagnostic.get("blocking_issues", []))
                            if rejected_here == 1 and task_filter_repair:
                                self.consult_on_demand(
                                    "query_rejection",
                                    "This proposed QUERY was rejected before execution. It is an unverified "
                                    "proposal: its table choice, joins and stored statistics are not "
                                    "established by the proposal or this rejection. Use the original task "
                                    "and public evidence to identify the next unresolved information target. "
                                    "Preserve all original task conditions and distinguish "
                                    "a query scope error from a missing schema column. Do not repeat "
                                    "complete known schema. Give one exact next QUERY if justified. "
                                    "Host diagnostic: " + reason,
                                    candidate=action)
                            else:
                                self.consult_brief()
                        if not self.explicit_chat() and (not self.on_demand() or "repeated_query" in self.plan.get("helper_feedback_triggers", [])):
                            self.consult("repeated_query", "The main agent proposed another query contradicted by "
                                         "public negative evidence. It was rejected before execution. "
                                         "Explain the failed assumption and propose a different, evidence-based next QUERY. "
                                         "Proposed SQL: " + action["content"] + "\nHost reason: " + reason)
                        remaining = self.remaining()
                        continue
                # The semantic answer seam is part of the new pre-action brief
                # protocol.  Historical on-demand/chat plans (which predate
                # ``assistance_mode``) must retain their original explicit
                # ASK_EGAB behavior and must not unexpectedly consume a helper
                # answer-check call.
                elif (action["action"] == "ANSWER" and self.semantic_assistance()
                      and (not self.on_demand() or self.pre_action_brief())):
                    diagnostic = assess_answer(self.task_contract, action["content"], self.receipts)
                    self.current["last_answer_diagnostic"] = deepcopy(diagnostic)
                    self.current.setdefault("answer_diagnostics", []).append({
                        "actor_call": self.current["actor_calls"], "receipt_count": len(self.receipts),
                        "submitted_proposal": action["content"], "diagnostic": diagnostic})
                    if not self.answer_checked and (self.answer_check_pending is None or
                            self.answer_check_pending["status"] == "new_public_observation"):
                        prior_check = self.answer_check_pending
                        checked = self.consult("answer_check", "Check this proposed ANSWER " +
                            json.dumps(action["content"]) + " against the actual current observations and original "
                            "conditions, including all-success queries, output type, denominator, NULL, units, "
                            "group count and rounding. Diagnostic (conservative, not a proof): " +
                            json.dumps(self.semantic_context()["last_answer_diagnostic"], ensure_ascii=False) +
                            (". The previous check requested this observation target: " +
                             json.dumps(prior_check["query"], ensure_ascii=False) +
                             ". A new public QUERY records progress; determine whether it resolves that "
                             "target and the original task conditions" if prior_check is not None else "") +
                            ". Request one targeted missing observation or advise submission; never invent a value.")
                        # Unavailable/step-limited advice did not complete a
                        # check. Shared request/call limits still bound retries.
                        self.answer_checked = checked is not None and checked.get("status") == "ok"
                        if self.answer_checked:
                            if prior_check is not None:
                                prior_check.update(review_status="reviewed",
                                                   review_receipt_count=len(self.receipts))
                                self.answer_check_pending = None
                            message = checked.get("message", "")
                            label = re.search(r"\bSuggested\s+query\s*:", message, re.I)
                            prefix = re.split(r"[.!?;\n]", message[:label.start()])[-1] if label else ""
                            commands = advice_sql(message) if label and not re.search(
                                r"\b(?:optional|example|alternative|if\s+(?:useful|needed|desired))\b", prefix, re.I) else []
                            if (len(commands) == 1 and re.match(r"\s*SELECT\b", commands[0], re.I)
                                    and not multiple_statement_problem(commands[0])):
                                observed = {normalize_sql(item["action"]["content"]) for item in self.receipts
                                            if not item.get("instance_complete") and item.get("outcome") == "success"
                                            and item.get("action", {}).get("action") == "QUERY"}
                                if normalize_sql(commands[0]) not in observed:
                                    self.answer_check_pending = {
                                        "query": commands[0], "receipt_count": len(self.receipts),
                                        "actor_call": self.current["actor_calls"], "status": "pending"}
                                    self.current.setdefault("answer_check_observations", []).append(self.answer_check_pending)
                                    self.answer_checked = False
                                    self.messages.append({"role": "user", "content":
                                        "Pending EGAB answer check: the Suggested query requests a missing current observation. "
                                        "The helper reply alone does not complete this check. Choose and execute a useful QUERY "
                                        "within the remaining budget; an equivalent repair is allowed. Suggested SQL: " + commands[0] +
                                        "\nNo SQL was executed by this check. A new successful public QUERY records progress, "
                                        "not proof that the answer or suggestion is correct."})
                            self.current.setdefault("unexecuted_answer_checks", []).append(action)
                            remaining = self.remaining()
                            continue
                    if diagnostic.get("blocking_issues") or self.answer_check_pending is not None:
                        limit = self.plan.get("max_answer_repairs", 2)
                        if (self.answer_repairs < limit and len(self.receipts) < self.plan.get("query_budget", 15)
                                and (self.answer_check_pending is None or
                                     self.current["actor_calls"] < self.plan["actor_max_calls_per_question"] and self.remaining() > 0)):
                            self.answer_repairs += 1
                            self.current.setdefault("answer_rejections", []).append({
                                "action": action, "diagnostic": deepcopy(diagnostic),
                                "actor_call": self.current["actor_calls"],
                                **({"pending_observation": deepcopy(self.answer_check_pending)}
                                   if self.answer_check_pending is not None else {})})
                            if self.answer_check_pending is not None:
                                if self.answer_check_pending["status"] == "new_public_observation":
                                    content = ("EGAB answer check received a new public observation, but its follow-up "
                                               "review has not completed. Reassess that evidence against the original "
                                               "conditions and the previous observation target: " +
                                               self.answer_check_pending["query"] +
                                               "\nChoose a targeted QUERY or an equivalent repair if evidence is still "
                                               "missing. Another ANSWER does not complete the review. No ANSWER or "
                                               "QUERY was executed by this check.")
                                else:
                                    content = ("EGAB answer check still has a pending missing observation: no new successful "
                                               "public QUERY has followed its Suggested query. Choose a targeted QUERY or an "
                                               "equivalent repair within the remaining budget. Suggested SQL: " +
                                               self.answer_check_pending["query"] +
                                               "\nAnother ANSWER does not supply this observation. No ANSWER or QUERY was executed by this check.")
                            else:
                                content = ("Public-evidence check found an explicit contradiction in this unsubmitted answer: " +
                                           json.dumps(diagnostic["blocking_issues"], ensure_ascii=False) +
                                           ". Obtain a targeted current observation or repair the formula/format without "
                                           "dropping task conditions. No ANSWER or QUERY was executed by this check.")
                            self.messages.append({"role": "user", "content": content})
                            remaining = self.remaining()
                            continue
                        # Bounded fail-open avoids a hidden unbounded retry loop;
                        # unresolved submission is explicit in diagnostics.
                        reason = "repair_or_query_budget_exhausted"
                        if self.answer_check_pending is not None:
                            reason = ("query_budget_exhausted" if len(self.receipts) >= self.plan.get("query_budget", 15)
                                      else "answer_repair_budget_exhausted" if self.answer_repairs >= limit
                                      else "actor_call_budget_exhausted" if self.current["actor_calls"] >= self.plan["actor_max_calls_per_question"]
                                      else "response_or_question_time_budget_exhausted")
                            self.answer_check_pending.update(status="unresolved_submission", reason=reason)
                        self.current.setdefault("unresolved_answer_submissions", []).append({
                            "action": action, "diagnostic": deepcopy(diagnostic),
                            "reason": reason,
                            **({"pending_observation": deepcopy(self.answer_check_pending)}
                               if self.answer_check_pending is not None else {})})
                elif (not self.on_demand() and action["action"] == "ANSWER" and not self.answer_checked and self.receipts and
                      any(receipt.get("outcome") in ("error", "empty") for receipt in self.receipts)):
                    self.answer_checked = True
                    checked = self.consult("answer_check", "The main agent proposes ANSWER " +
                                           json.dumps(action["content"]) +
                                           ". Check whether the actual current SQL observations support this value, "
                                           "especially category, join, unit and format assumptions. "
                                           "If a specific assumption is unresolved, suggest one targeted QUERY; "
                                           "otherwise advise submission. Do not invent a new answer.")
                    if checked is not None:
                        self.current.setdefault("unexecuted_answer_checks", []).append(action)
                        remaining = self.remaining()
                        continue
                if response_to is not None:
                    self.proposed_observation_link = {"action": deepcopy(action), "request_id": response_to}
                self.current["actions"].append(action)
                window.update(finished_monotonic=time.monotonic(), action=deepcopy(action), metadata={})
                return action, {}
            except (ValueError, TypeError, RecursionError) as exc:
                self.current["validation_errors"].append(str(exc))
                actions = ("QUERY, ANSWER or ASK_EGAB" if self.on_demand() and self.arm != "baseline"
                           and not self.pre_action_brief() else "QUERY or ANSWER")
                self.messages.append({"role": "user", "content": "Invalid action: return only one JSON object "
                                      "with action " + actions + " and string content. No prose."})
                remaining = self.remaining()
        self.current.setdefault("host_limit", "actor_call_or_question_time_limit")
        if self.answer_check_pending is not None and self.answer_check_pending["status"] in {
                "pending", "new_public_observation"}:
            self.answer_check_pending.update(status="unresolved_host_limit", reason=self.current["host_limit"])
        fallback = {"action": "ANSWER", "content": ""}
        self.current["actions"].append(fallback)
        window.update(finished_monotonic=time.monotonic(), action=deepcopy(fallback), metadata={"latency_timeout": True})
        return fallback, {"latency_timeout": True}

    def observe(self, observation, next_query=None):
        if self.current is None or not self.current["actions"]:
            raise RuntimeError("Observation without an executed host action")
        if self.executed_action is None:
            raise RuntimeError("Native task must record the action it actually executed")
        response_to = None
        if not self.explicit_chat():
            link = self.proposed_observation_link
            self.proposed_observation_link = None
            response_to = (link["request_id"] if link and link["action"] == self.executed_action else None)
        receipt = {"evidence_id": f"Q{self.current['question_index']}:O{len(self.receipts) + 1}",
                   "question_index": self.current["question_index"],
                   "stage": self.stage, "instance_complete": observation.instance_complete,
                   "action": deepcopy(self.executed_action), "observation": observation.content,
                   "response_metadata": deepcopy(self.executed_metadata),
                   "observed_monotonic": time.monotonic(),
                   **annotate_receipt(self.executed_action, observation.content)}
        if response_to is not None:
            receipt["response_to"] = response_to
        self.executed_action = None
        self.receipts.append(receipt)
        if self.answer_check_pending is not None:
            if (not observation.instance_complete and receipt["action"].get("action") == "QUERY"
                    and receipt.get("outcome") == "success"
                    and len(self.receipts) > self.answer_check_pending["receipt_count"]):
                self.answer_check_pending.update(status="new_public_observation",
                    evidence_id=receipt["evidence_id"],
                    resolution_scope="New successful QUERY only; no semantic correctness is certified.")
                # Keep the original observation target for the next answer
                # review. Successful execution alone cannot complete it.
                self.answer_checked = False
            elif observation.instance_complete and self.answer_check_pending["status"] in {
                    "pending", "new_public_observation"}:
                self.answer_check_pending.update(status="unresolved_terminal")
        if (self.semantic_assistance() and not observation.instance_complete
                and receipt["action"].get("action") == "QUERY" and receipt.get("outcome") == "error"):
            self.answer_checked = False
        self.messages.append({"role": "user", "content": observation.content})
        if not observation.instance_complete:
            if self.collaboration is not None:
                options = {"response_to": response_to} if self.on_demand() and response_to is not None else {}
                self.collaboration.observe(action=receipt["action"], observation=observation.content,
                    context={"receipt_id": receipt["evidence_id"], "outcome": receipt.get("outcome"),
                             "stage": self.stage}, **options)
            if self.explicit_chat():
                return
            outcome = receipt.get("outcome")
            trigger = "sql_error" if outcome == "error" else "empty_result"
            pending = self.collaboration.pending_request if self.on_demand() and self.collaboration else None
            if self.on_demand() and response_to is not None:
                self.pending_feedback = ("observation_response",
                    "Continue the same collaboration job using the public receipt explicitly linked to "
                    "request " + response_to + ". State what this observation supports and what remains unknown.")
            elif (outcome in ("error", "empty") and self.collaboration is not None
                  and (not self.on_demand() or trigger in self.plan.get("helper_feedback_triggers", []))
                  and (not pending or pending.get("response_evidence_ids"))):
                self.pending_feedback = ("sql_error" if outcome == "error" else "empty_result",
                    "The main agent executed SQL and received the attached current-session observation. "
                    "Diagnose this actual error or empty result. Missing columns do not imply missing tables; "
                    "empty keyword searches do not imply no data. Use observed schema and choose a different "
                    "useful QUERY. Cite current receipt IDs for current progress.")
                self.messages[-1]["content"] += (
                    "\nExecution guidance: " + ("Inspect actual columns/tables and repair the specific SQL error."
                        if outcome == "error" else "An empty result is inconclusive; verify table/category and value encodings. "
                        "If a table-name keyword search was empty, list the actual tables instead of guessing more names."))
            if self.arm != "baseline":
                if self.semantic_assistance() and receipt.get("outcome") == "success":
                    self.messages[-1]["content"] += (
                        "\nEvidence scope: this SQL executed. Verify that its population, joins, predicates, "
                        "units and output support the original question before submitting. Scalar 0/NULL "
                        "does not validate a guessed dataset or undefined denominator.")
                self.messages[-1]["content"] += "\n" + receipt_marker(f"O{len(self.receipts)}", receipt["evidence_id"])
            return
        if self.collaboration is not None:
            self.current["collaboration_report"] = self.collaboration.close()
            self.current["collaboration_events"] = deepcopy(self.collaboration.events)
        if self.on_demand() and self.collaboration is not None:
            self.current["experience_extraction"] = deepcopy(
                self.current["collaboration_report"].get("experience_extraction", {}))
            self.current["experience_snapshot"] = deepcopy(
                self.current["collaboration_report"].get("experience_snapshot", {}))
            self.current["retrieval_diagnostics"] = deepcopy(
                self.current["collaboration_report"].get("retrieval_diagnostics", {}))
            self.current["consolidation"] = {"status": "egab_extraction_only", "model_calls": 0}
            self.current["unknown_resolution"] = summarize_jobs(
                self.current["collaboration_report"].get("jobs", []), explicit_chat=self.explicit_chat())
        elif self.arm not in ("baseline", ENTRY_CONTROL_ARM):
            self.current["host_extraction"] = self.bank.observe_receipts(
                self.receipts, question_index=self.current["question_index"], stage=self.stage)
            if self.plan.get("consolidation_calls_per_question", 1):
                messages = self.bank.consolidation_messages(
                    self.current["prompt"], self.receipts, question_index=self.current["question_index"], stage=self.stage)
                try:
                    reply = self.model.generate(messages, role="consolidation", max_tokens=self.plan["consolidation_max_tokens"],
                                                timeout=self.plan["consolidation_timeout_seconds"])
                except ModelRequestError as exc:
                    if exc.reason not in ("ContextLimitError", "RequestTimeoutError", "timeout"):
                        raise
                    self.current["consolidation"] = {"added": [], "rejected": [], "errors": [exc.reason],
                                                     "retired_ids": [], "added_count": 0, "rejected_count": 0,
                                                     "status": "generation_failed"}
                else:
                    self.current["consolidation"] = self.bank.ingest(
                        reply.text, self.receipts, question_index=self.current["question_index"], stage=self.stage)
            else:
                self.current["consolidation"] = {"status": "host_extraction_only", "model_calls": 0}
        self.current["receipts"] = deepcopy(self.receipts)
        self.current["elapsed_s"] = time.monotonic() - self.current.pop("started")
        calls = self.model.calls[self.current.pop("call_start"):]
        self.current["cost"] = summarize_calls(calls)
        self.current["bank_after"] = self.bank.to_dict()
        path = self.out / f"{self.arm}--run-{self.run_index}--q-{self.current['question_index']:02d}.json"
        write_new(path, self.current)
        self.episodes.append(deepcopy(self.current))
        print(json.dumps({"arm": self.arm, "run_index": self.run_index,
                          "question": self.current["question_index"] + 1, "stage": self.stage,
                          "actor_calls": self.current["actor_calls"],
                          "seconds": round(self.current["elapsed_s"], 2)}, ensure_ascii=False), flush=True)
        self.current = None
        self.messages = []
        self.receipts = []
        if not self.on_demand():
            self.helper = None
            self.helper_model = None
        self.collaboration = None
        self.response_deadline = None
        self.actor_sources = {}
        self.historical_evidence = {}
        self.evidence_slot_index = None
        if not self.on_demand() and self.arm != "egab_experience":
            self.bank = ExperienceBank(max_facts=self.plan["memory_max_facts"], max_chars=self.plan["memory_max_chars"])


def summarize_jobs(jobs, *, explicit_chat=False):
    """Count observable request lifecycle events, without claiming truth."""
    totals = {"jobs": len(jobs), "requested": 0, "observed": 0,
              "model_supported": 0, "expired": 0, "unresolved": 0}
    for job in jobs:
        for request in job.get("observation_requests", []):
            totals["requested"] += 1
            observed = bool(request.get("response_evidence_ids"))
            totals["observed"] += int(observed)
            if job.get("status") == "expired":
                totals["expired"] += 1
            elif request.get("conclusion") == "model_supported" and observed:
                totals["model_supported"] += 1
            else:
                totals["unresolved"] += 1
    if explicit_chat:
        totals["discussed"] = sum(request.get("status") == "discussed" for job in jobs
                                  for request in job.get("observation_requests", []))
        totals["definition"] = ("Information requests and subsequent discussion are lifecycle events. "
                                "Passive observations are not linked confirmations and never establish that "
                                "a request was satisfied or an answer verified. Native score and complete model "
                                "costs are independent.")
    else:
        totals["definition"] = ("Model-supported means EGAB cited an explicitly requested public observation "
                                "in a finding with no declared unknowns. This model judgement never proves semantic "
                                "truth or native answer correctness. Native score and complete model costs are independent.")
    return totals


def summarize_calls(calls):
    usage = {key: 0 for key in ("prompt_tokens", "completion_tokens", "total_tokens")}
    complete = True
    for call in calls:
        for key in usage:
            value = (call.get("usage") or {}).get(key)
            if type(value) is int:
                usage[key] += value
            else:
                complete = False
    return {"model_calls": len(calls), "by_role": dict(Counter(c["role"] for c in calls)),
            "tokens": usage, "usage_complete": complete,
            "generation_seconds": sum(c.get("seconds", 0) for c in calls),
            "external_model_api_cost_usd": 0, "gpu_cost_usd": None}


def public_result_record(outcomes, *, arm, run_index, total_queries, cost, memory=None):
    """Export native rewards and identities without traversing private fields."""
    fields = ("instance_id", "instance_index", "success", "reward")
    projected = [({name: outcome[name] for name in fields} if isinstance(outcome, dict)
                  else {name: getattr(outcome, name) for name in fields})
                 for outcome in outcomes]
    record = {
        "arm": arm, "run_index": run_index,
        "score": statistics.mean(item["reward"] for item in projected) if projected else 0.0,
        "metrics": {"correct": sum(item["success"] is True for item in projected),
                    "total_questions": len(projected), "total_queries": total_queries},
        "summary": "Native terminal feedback withheld.",
        "outcomes": projected, "cost": cost,
    }
    if memory is not None:
        record["memory"] = memory
    return record


def native_system(session, native):
    class System(native.ContinualLearningSystem):
        @property
        def name(self):
            return session.arm

        def reset(self):
            # run_task invokes this once. Per-question resets are owned by the
            # session, preserving C's run-scoped bank and the native task state.
            if session.episodes or session.current is not None:
                raise RuntimeError("Cannot reuse a completed experiment system")

        def respond(self, query):
            action, metadata = session.respond(query)
            return native.Response(action=query.response_schema(**action), metadata=metadata)

        def observe(self, observation, next_query=None):
            if observation.instance_complete:
                # Terminal text and metadata belong to the native evaluator.
                # Do not read them before delivering the lifecycle boundary.
                observation = native.Observation(content="Terminal feedback withheld.",
                    instance_complete=True, metadata={"instance_complete": True})
            session.observe(observation, next_query)

    return System()


def native_task_with_receipts(session, db_task, **kwargs):
    class Task(db_task.DatabaseExploration):
        def step(self, response):
            # Record the actual action at the task boundary, including host
            # timeout fallbacks. The upstream runner has no wired timeout hook.
            # Environment and scoring remain native.
            session.executed_action = response.action.model_dump()
            session.executed_metadata = deepcopy(getattr(response, "metadata", {}) or {})
            return super().step(response)

    return Task(**kwargs)


def worker_command(campaign, plan, *, image, runtime, gpu):
    runtime = Path(runtime).resolve(strict=True)
    return [
        "docker", "run", "--rm", "-i", "--pull=never", "--network", "none",
        "--user", f"{os.getuid()}:{os.getgid()}", "--gpus", f"device={gpu}",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--shm-size", "1g",
        "-e", "HF_HUB_OFFLINE=1", "-e", "TRANSFORMERS_OFFLINE=1", "-e", "OMP_NUM_THREADS=4",
        "-e", "TOKENIZERS_PARALLELISM=false", "-e", "PYTHONDONTWRITEBYTECODE=1",
        "-e", "TORCHINDUCTOR_CACHE_DIR=/tmp/egab-torchinductor",
        "-e", "TRITON_CACHE_DIR=/tmp/egab-triton",
        "-v", f"{runtime}:{runtime}:ro", "-v", f"{plan['model_path']}:/model:ro",
        "-v", f"{campaign / 'source/scripts/local_model_worker.py'}:/worker.py:ro",
        "--entrypoint", str(runtime / "bin/python"), image,
        "-B", "/worker.py", "--model-path", "/model", "--model-name", plan["model"],
        "--context-tokens", str(plan["context_tokens"]),
    ]


def open_model(campaign, plan, out, *, image, runtime, gpu):
    """Open the configured workers with one host ledger for live or replay use."""
    commands = {"command": worker_command(campaign, plan, image=image, runtime=runtime, gpu=gpu)}
    helper_plan = plan.get("helper_model")
    if helper_plan:
        commands["helper_command"] = worker_command(campaign, helper_plan, image=image, runtime=runtime, gpu=gpu)
    model = PipeModel(commands["command"], out / ("actor-calls.jsonl" if helper_plan else "calls.jsonl"),
                      out / "worker.log", plan["model"])
    try:
        if helper_plan:
            helper = PipeModel(commands["helper_command"], out / "helper-calls.jsonl", out / "helper-worker.log",
                               helper_plan["model"])
            try:
                model = RoleRoutedModel(model, helper, out / "calls.jsonl")
            except BaseException:
                helper.close()
                raise
        return model, commands
    except BaseException:
        model.close()
        raise


def run(campaign, *, image, runtime, gpu, arms=None):
    campaign = Path(campaign).resolve(strict=True)
    if ROOT != campaign / "source":
        raise ValueError("Run the frozen campaign/source/scripts/benchmark_database.py")
    plan = verify_snapshot(campaign)
    arms = _select_arms(arms, plan["arms"])
    out = campaign / "run"
    out.mkdir(exist_ok=False)
    # All inference is offline and local; keep the evaluator's pricing import
    # from making an unrelated request to refresh third-party model prices.
    os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
    os.environ["LITELLM_LOG"] = "ERROR"
    sys.path.insert(0, str(campaign / "upstream"))
    native = importlib.import_module("src.interface")
    db_task = importlib.import_module("src.tasks.database_exploration.task")
    runner = importlib.import_module("src.runtime.runner")
    model, commands = open_model(campaign, plan, out, image=image, runtime=runtime, gpu=gpu)
    try:
        write_new(out / "launch.json", {**commands, "python": sys.version, "network": "none",
                                        "plan_sha256": digest(campaign / "plan.json"), "arms": arms})
        model.context = {"arm": "preflight"}
        reply = model.generate([{"role": "user", "content": 'Return exactly {"ready":true}.'}],
                               role="preflight", max_tokens=32, timeout=180)
        if strict_object(reply.text) != {"ready": True}:
            raise RuntimeError("Model protocol preflight did not pass")
        preflight = {"ok": True, "usage": reply.usage, "no_benchmark_question": True}
        if plan.get("helper_model"):
            reply = model.generate([{"role": "user", "content": 'Return exactly {"ready":true}.'}],
                                   role="helper_preflight", max_tokens=32, timeout=180)
            if strict_object(reply.text) != {"ready": True}:
                raise RuntimeError("Helper model protocol preflight did not pass")
            preflight["helper"] = {"ok": True, "model": plan["helper_model"]["model"], "usage": reply.usage}
        write_new(out / "model-preflight.json", preflight)
        for run_index in plan["run_indices"]:
            reuse = plan.get("baseline_reuse")
            if reuse:
                # A historical reference remains available when only C executes.
                item = reuse["results"][str(run_index)]
                historical = json.loads((campaign / item["path"]).read_text())
                record = public_result_record(historical["outcomes"], arm="baseline", run_index=run_index,
                    total_queries=historical["metrics"]["total_queries"], cost=historical["cost"])
                record["provenance"] = {
                    "execution": "reused", "source_campaign": reuse["source_campaign"],
                    "source_plan_sha256": reuse["source_plan"]["sha256"],
                    "source_result": item["source_result"],
                    "source_result_sha256": item["sha256"], "cost_is_historical": True,
                }
                write_new(out / f"baseline--run-{run_index}--result.json", record)
                print(json.dumps({"reused_arm": "baseline", "run_index": run_index,
                                  "source_campaign": reuse["source_campaign"],
                                  "score": record["score"], "correct": record["metrics"]["correct"],
                                  "new_model_calls": 0}), flush=True)
            for arm in arms:
                if arm == "baseline" and reuse:
                    continue
                start = len(model.calls)
                session = DatabaseSession(model, plan, arm, run_index, out)
                with working_directory(campaign / "upstream"):
                    task = native_task_with_receipts(session, db_task, schedule="default", run_index=run_index)
                    result = runner.run_task(task, native_system(session, native), show_progress=False,
                                             reset_between_instances=False)
                if len(result.instance_outcomes) != 40 or len(session.episodes) != 40:
                    raise RuntimeError("Incomplete native task sequence")
                # Only native rewards/identities leave the evaluator. Query
                # counts come from actions accepted by its task boundary.
                total_queries = sum(receipt["action"]["action"] == "QUERY"
                                    for episode in session.episodes for receipt in episode["receipts"])
                record = public_result_record(result.instance_outcomes, arm=arm, run_index=run_index,
                    total_queries=total_queries, cost=summarize_calls(model.calls[start:]),
                    memory=session.bank.to_dict())
                if plan.get("protocol_revision", 0) >= 7:
                    record["unknown_resolution"] = summarize_jobs([
                        job for episode in session.episodes
                        for job in episode.get("collaboration_report", {}).get("jobs", [])],
                        explicit_chat=session.explicit_chat())
                write_new(out / f"{arm}--run-{run_index}--result.json", record)
                print(json.dumps({"completed_arm": arm, "run_index": run_index,
                                  "score": record["score"], "correct": record["metrics"]["correct"]}), flush=True)
        analysis = analyze(campaign, arms=arms)
        write_new(out / "analysis.json", analysis)
        return analysis
    finally:
        model.close()


def analyze(campaign, *, arms=None):
    campaign = Path(campaign)
    plan = json.loads((campaign / "plan.json").read_text())
    if arms is None:
        launch_path = campaign / "run/launch.json"
        if launch_path.is_file():
            arms = json.loads(launch_path.read_text()).get("arms")
    arms = _select_arms(arms, plan["arms"])
    result_arms = list(arms)
    if plan.get("baseline_reuse") and "baseline" not in result_arms:
        result_arms.insert(0, "baseline")
    rows, comparisons = [], []
    for run_index in plan["run_indices"]:
        results = {}
        for arm in result_arms:
            result = json.loads((campaign / "run" / f"{arm}--run-{run_index}--result.json").read_text())
            results[arm] = result
            rows.append({"arm": arm, "run_index": run_index, "score": result["score"],
                         "cumulative_reward": sum(o["reward"] for o in result["outcomes"]),
                         "correct": result["metrics"]["correct"], "questions": result["metrics"]["total_questions"],
                         "total_queries": result["metrics"]["total_queries"],
                         "pre_migration_score": statistics.mean(o["reward"] for o in result["outcomes"][:20]),
                         "post_migration_score": statistics.mean(o["reward"] for o in result["outcomes"][20:]),
                         "cost": result["cost"],
                         "provenance": result.get("provenance", {"execution": "current_run"}),
                         **({"unknown_resolution": result["unknown_resolution"]}
                            if "unknown_resolution" in result else {})})
        def compare(test_arm, control_arm, *, label=None, include_cost=False):
            test, base = results[test_arm], results[control_arm]
            outcomes = []
            for a, b in zip(test["outcomes"], base["outcomes"], strict=True):
                if (a["instance_id"], a["instance_index"]) != (b["instance_id"], b["instance_index"]):
                    raise ValueError("Paired question order differs")
                outcomes.append({"id": a["instance_id"], "index": a["instance_index"],
                                 "reward_delta": a["reward"] - b["reward"],
                                 "success_test": a["success"], "success_control": b["success"]})
            comparison = {"test": test_arm, "control": control_arm, "run_index": run_index,
                          "score_delta": test["score"] - base["score"], "paired": outcomes}
            if label is not None:
                comparison["comparison"] = label
            if include_cost:
                test_cost, control_cost = test["cost"], base["cost"]
                test_roles, control_roles = test_cost.get("by_role", {}), control_cost.get("by_role", {})
                token_delta = None
                if test_cost.get("usage_complete") and control_cost.get("usage_complete"):
                    token_delta = {key: test_cost.get("tokens", {}).get(key, 0) -
                                   control_cost.get("tokens", {}).get(key, 0)
                                   for key in ("prompt_tokens", "completion_tokens", "total_tokens")}
                comparison["cost"] = {
                    "test": test_cost,
                    "control": control_cost,
                    "delta": {
                        "model_calls": test_cost["model_calls"] - control_cost["model_calls"],
                        "by_role": {role: test_roles.get(role, 0) - control_roles.get(role, 0)
                                    for role in sorted(set(test_roles) | set(control_roles))},
                        "tokens": token_delta,
                        "generation_seconds": test_cost.get("generation_seconds", 0) -
                                             control_cost.get("generation_seconds", 0),
                    },
                }
            comparisons.append(comparison)

        if "egab_experience" in results:
            for control in ("baseline", "egab_no_experience"):
                if control in results:
                    compare("egab_experience", control)
        if ENTRY_CONTROL_ARM in results:
            if "baseline" in results:
                compare(ENTRY_CONTROL_ARM, "baseline", label="control_vs_baseline", include_cost=True)
            if "egab_no_experience" in results:
                compare("egab_no_experience", ENTRY_CONTROL_ARM, label="B_vs_control", include_cost=True)
            if "egab_experience" in results:
                compare("egab_experience", ENTRY_CONTROL_ARM, label="C_vs_control", include_cost=True)
    analysis = {"schema": "egab.clbench.database.analysis.v1", "scope": plan["scope"],
                "complete": True, "rows": rows, "comparisons": comparisons,
                "limits": ["One sequence is a development pilot; no independent significance claim",
                           "Helper input length differs between B and C; actual tokens are reported",
                           "Terminal feedback and raw result rows are excluded from retained experience; arbitrary model claim semantics are not mechanically proven",
                           "Original published stateful gain has not been independently reproduced"]}
    if plan.get("baseline_reuse"):
        accounting = {"scope": "arm inference only; protocol preflight excluded"}
        for name, reused in (("new", False), ("reused", True)):
            costs = [row["cost"] for row in rows
                     if (row["provenance"]["execution"] == "reused") == reused]
            accounting[name + "_model_calls"] = sum(cost["model_calls"] for cost in costs)
            accounting[name + "_tokens"] = (
                {key: sum(cost["tokens"][key] for cost in costs)
                 for key in ("prompt_tokens", "completion_tokens", "total_tokens")}
                if all(cost.get("usage_complete") for cost in costs) else None)
        analysis["cost_accounting"] = accounting
    return analysis


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    freeze_parser = sub.add_parser("freeze", help="Snapshot native task, EGAB source, local model and data hashes")
    for name in ("upstream", "assets", "model-path", "out"):
        freeze_parser.add_argument(f"--{name}", type=Path, required=True)
    freeze_parser.add_argument("--run-indices", type=int, nargs="+", default=[0])
    freeze_parser.add_argument("--arms", nargs="+", choices=SUPPORTED_ARMS,
                               help="Freeze selected arms; default keeps the three-arm comparison")
    freeze_parser.add_argument("--model-name", default="Qwen/Qwen2.5-7B-Instruct")
    freeze_parser.add_argument("--helper-model-path", type=Path,
                               help="Optional separate local model for EGAB; actor model stays fixed")
    freeze_parser.add_argument("--helper-model-name", help="Model identity for the separate EGAB worker")
    freeze_parser.add_argument("--helper-model-revision", help="Optional upstream revision of the helper weights")
    freeze_parser.add_argument("--helper-context-tokens", type=int,
                               help="Separate helper context limit; defaults to the actor's 24576 tokens")
    freeze_parser.add_argument("--helper-calls-per-question", type=int,
                               help="Override the frozen helper model-call budget per question")
    freeze_parser.add_argument("--helper-requests-per-question", type=int,
                               help="Override the frozen helper consultation budget per question")
    freeze_parser.add_argument("--helper-timeout-seconds", type=float,
                               help="Helper consultation deadline; defaults to 20 seconds")
    freeze_parser.add_argument("--query-guard-arms", nargs="*", choices=ARMS[1:], default=[],
                               help="Independent failed-query guard experiment; default is disabled")
    freeze_parser.add_argument("--entry-control", action="store_true",
                               help="Add a no-information arm using the selected assistance entry")
    freeze_parser.add_argument("--assistance-mode", choices=("brief", "chat"), default="brief",
                               help="Pre-action optional assistance (default) or legacy explicit ASK_EGAB chat")
    freeze_parser.add_argument("--semantic-assistance", action="store_true",
                               help="Enable public task-contract checks and answer review for collaboration arms")
    freeze_parser.add_argument("--reserve-answer-check-requests", type=int, default=0,
                               help="Helper requests reserved for the final ANSWER check (requires semantic assistance)")
    freeze_parser.add_argument("--reserve-answer-check-calls", type=int, default=0,
                               help="Helper model calls reserved for the final ANSWER check (requires semantic assistance)")
    freeze_parser.add_argument("--max-answer-repairs", type=int, default=0,
                               help="Maximum unexecuted ANSWER repairs after a blocking task-contract diagnostic")
    freeze_parser.add_argument("--baseline-from", type=Path,
                               help="Reuse complete baseline results from a compatible frozen campaign")
    run_parser = sub.add_parser("run", help="Run selected frozen sequences with persistent offline workers")
    run_parser.add_argument("--campaign", type=Path, required=True)
    run_parser.add_argument("--arms", nargs="+", choices=SUPPORTED_ARMS,
                            help="Run a subset of the frozen arms; defaults to all frozen arms")
    run_parser.add_argument("--image", required=True)
    run_parser.add_argument("--runtime", type=Path, required=True)
    run_parser.add_argument("--gpu", required=True)
    analyze_parser = sub.add_parser("analyze", help="Recompute complete paired outcomes")
    analyze_parser.add_argument("--campaign", type=Path, required=True)
    analyze_parser.add_argument("--arms", nargs="+", choices=SUPPORTED_ARMS,
                                help="Analyze selected frozen arms; defaults to the launch selection")
    args = parser.parse_args(argv)
    if args.command == "freeze":
        result = freeze(args.upstream, args.assets, args.model_path, args.out,
                        run_indices=args.run_indices, model_name=args.model_name,
                        query_guard_arms=args.query_guard_arms, entry_control=args.entry_control,
                        baseline_from=args.baseline_from, assistance_mode=args.assistance_mode,
                        helper_model_path=args.helper_model_path, helper_model_name=args.helper_model_name,
                        helper_model_revision=args.helper_model_revision,
                        helper_context_tokens=args.helper_context_tokens,
                        arms=args.arms, helper_calls_per_question=args.helper_calls_per_question,
                        helper_requests_per_question=args.helper_requests_per_question,
                        helper_timeout_seconds=args.helper_timeout_seconds,
                        semantic_assistance=args.semantic_assistance,
                        reserve_answer_check_requests=args.reserve_answer_check_requests,
                        reserve_answer_check_calls=args.reserve_answer_check_calls,
                        max_answer_repairs=args.max_answer_repairs)
        print(json.dumps({"campaign": str(args.out), "arms": result["arms"],
                          "questions_per_arm": 40, "run_indices": result["run_indices"],
                          "reused_baseline": bool(result.get("baseline_reuse"))}))
    elif args.command == "run":
        run(args.campaign, image=args.image, runtime=args.runtime, gpu=args.gpu, arms=args.arms)
    else:
        print(json.dumps(analyze(args.campaign, arms=args.arms), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
