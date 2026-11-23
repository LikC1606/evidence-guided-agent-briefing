"""Run AutomationBench's official API agent with and without the EGAB tool adapter."""

from __future__ import annotations

import argparse
import asyncio
from collections import Counter
import gzip
import hashlib
import json
import os
from pathlib import Path
import random
import re
from statistics import mean
import subprocess
import time
import traceback
from importlib.metadata import version

from automationbench.clients import RetryingOpenAIChatCompletionsClient
from automationbench.domains import PUBLIC_DOMAINS, get_domain_dataset
from automationbench.rubric import create_rubric, partial_credit, task_completed_correctly
from automationbench.runner import AutomationBenchEnv
from automationbench.schema.world import WorldState
from automationbench.tools.api.search import _compute_url, _load_schemas
from automationbench.utils.bm25 import BM25Scorer
from verifiers.types import ClientConfig, ToolMessage

from scripts.automationbench_evidence import Catalog, Evidence, json_value, preview, terms, wire
from scripts.benchmark_automationbench_evidence import BENCHMARK_COMMIT, comparison, digest, native_service


MODES = ("baseline", "baseline-egab")
MODEL = "qwen2.5-7b-instruct"
MODEL_DIR = Path("/data/lzh/models/Qwen2.5-7B-Instruct")
CHECKPOINT_SHA256 = {
    "MANIFEST.json": "6dfbca430295bb95ffafe2c04a2ffbadc1851045f8ff96f78b8909036035dcff",
    "config.json": "7463bb0ea78315365e6c6b74de4e73bbcc8359dfb0c5a737584e077d42c0b03c",
    "model.safetensors.index.json": "624bf7c47cd12468fdc16e38a47cf4f19e0415b859a223ba3c027eed2f0e1028",
}
SERVICE = "egab-automationbench-qwen25-7b-18868"
BASE_URL = "http://127.0.0.1:18868/v1"
CONTEXT = 65536
MAX_TURNS = 50
SAMPLING = {"temperature": 0, "seed": 42, "max_tokens": 768}
STATE_COLUMNS = ["_task_contract_sha256", "_assertion_results", "_end_state", "_perf", "_egab_events"]
PRIOR_COLUMNS = ["_problem_prior_snapshot", "_problem_prior_cost"]
PRIOR_COST_METRICS = ("prior_catalog_lookups", "prior_manual_lookups", "prior_setup_seconds", "prior_proposal_calls")
GUIDANCE = "Previous API results can be inspected by evidence ID with evidence_read."
PRIOR_GUIDANCE = "Optional: propose_check records a prediction before an API call."
CATALOG_LOCATION = f"https://github.com/zapier/AutomationBench/blob/{BENCHMARK_COMMIT}/automationbench/tools/api/schemas"


def evidence_read(source: str, path: str = "", contains: str = "", offset: int = 0) -> str:
    """Retrieve parts of one previous API result without calling the app again.

    Args:
        source: The evidence number from a successful result, such as E8.
        path: Optional JSON pointer, such as /records or /records/0/name.
        contains: Optional literal text to find in array entries.
        offset: Start at this row or character, zero by default.
    """
    raise RuntimeError("Evidence lookup requires the current episode.")


def propose_check(claim: str, check: str, tool: str, arguments: str, pointer: str, expected: str,
                  tolerance: float = 0, refs: str = "[]", supersedes: str = "") -> str:
    """Record a prediction before making its native tool call.

    Args:
        claim: The fact or assumption the result should test.
        check: How the result can change your next action.
        tool: The native probe tool, api_fetch or api_search.
        arguments: The complete probe arguments as a JSON object encoded in a string.
        pointer: JSON pointer into the native result, or an empty string for the root.
        expected: The JSON encoding of the expected string, number, or boolean.
        tolerance: Absolute numeric tolerance, zero for an exact match.
        refs: JSON array of relevant source, hypothesis or observation refs.
        supersedes: An earlier active hypothesis ID when revising a prediction.
    """
    raise RuntimeError("A prediction requires the current episode.")


def problem_objective(messages):
    return "\n".join(message["content"] for message in messages if message["role"] == "user")


def prepare_problem_prior(objective, catalog, paths):
    from scripts.problem_prior import ProblemPrior
    from scripts.problem_sources import select_problem_sources

    # Keep the catalog scoped to explicitly named apps when the request names any.
    named_queries, other_queries = {}, []
    for clause in re.split(r"[.!?]\s+|\s+(?:and|then)\s+", objective, flags=re.IGNORECASE)[:6]:
        words = terms(clause)
        if not words:
            continue
        services = dict.fromkeys(
            service for i in range(len(words)) for size in (3, 2, 1)
            if (service := catalog.service("".join(words[i:i + size])))
        )
        if not services:
            other_queries.append(clause)
        for service in services:
            named_queries.setdefault(service, []).append(clause)
    queries = [(" ".join(parts), service) for service, parts in list(named_queries.items())[:4]]
    if not queries:
        queries = [(clause, None) for clause in other_queries[:2]]
    ranked = [catalog.rank(query, service=service)[:4] for query, service in queries]
    sources = {}
    for rank in range(4):
        for choices in ranked:
            if rank >= len(choices):
                continue
            doc = choices[rank]
            ref = f"API-{doc['id']}"
            if ref in sources:
                continue
            filename = "chatgpt" if doc["service"] == "openai" else doc["service"]
            excerpt = f"{doc['method']} {doc['url']}. {doc.get('description', '')}"
            sources[ref] = {"ref": ref, "title": doc["id"], "locator": f"{CATALOG_LOCATION}/{filename}.jsonc",
                            "excerpt": excerpt[:330]}
            if len(sources) == 4:
                break
        if len(sources) == 4:
            break
    manuals = select_problem_sources(objective, paths, limit=2) if paths else []
    manuals = [{**source, "excerpt": source["excerpt"][:330]} for source in manuals]
    prior_id = hashlib.sha256(objective.encode()).hexdigest()[:16]
    prior = ProblemPrior(prior_id, objective, sources=[*sources.values(), *manuals])
    return prior, {"catalog_lookups": len(ranked), "manual_lookups": int(bool(paths))}


def problem_prior_prompt(prior):
    sources = prior.sources
    docs = [s for s in sources if s["ref"].startswith("API-")]
    manuals = [s for s in sources if not s["ref"].startswith("API-")]
    selected = (manuals[:1] + docs)[:2]
    if not selected:
        return PRIOR_GUIDANCE
    return PRIOR_GUIDANCE + "\nBackground:\n" + "\n".join(
        f"{s['ref']}: {' '.join(s['excerpt'].split())[:160]}" for s in selected)


def prior_probe_args(tool, arguments):
    """Use the same representation for a planned probe and its native receipt."""
    args = dict(arguments)
    if tool == "api_search":
        args.setdefault("top_k", 5)
    if tool == "api_fetch":
        if isinstance(args.get("method"), str):
            args["method"] = args["method"].upper()
        for field in ("params", "body"):
            value = args.get(field)
            if isinstance(value, str):
                decoded = json_value(value)
                if isinstance(decoded, dict):
                    value = decoded
            if value in (None, "", {}):
                args.pop(field, None)
            else:
                args[field] = value
    return args


def register_prior_check(prior, *, claim, check, tool, arguments, pointer, expected, tolerance=0,
                         refs="[]", supersedes=""):
    if tool not in {"api_search", "api_fetch"}:
        raise ValueError("Use api_search or api_fetch as the native probe.")
    args = json.loads(arguments) if isinstance(arguments, str) else arguments
    if not isinstance(args, dict):
        raise ValueError("Probe arguments must describe a JSON object.")
    return prior.propose(claim=claim, check=check, tool=tool, arguments=prior_probe_args(tool, args),
                         pointer=pointer, expected=json.loads(expected) if isinstance(expected, str) else expected,
                         tolerance=tolerance, refs=json.loads(refs) if isinstance(refs, str) else refs,
                         supersedes=supersedes or None)


def observe_prior(prior, event):
    """Observe a fresh result before the display layer wraps or previews it."""
    if event["outcome"] == "held" or event["via"] != "actor" or event["name"] not in {"api_search", "api_fetch"}:
        return None
    try:
        result = json.loads(event["response"])
    except (TypeError, ValueError):
        result = {"incomplete": True}
    return prior.observe(event["name"], prior_probe_args(event["name"], event["args"]), result,
                         ok=event["outcome"] == "returned")


def native_event(name, args, index, turn, response):
    payload = json_value(response)
    error = None
    if isinstance(payload, dict):
        status = payload.get("status_code", payload.get("status"))
        detail = payload.get("error")
        if isinstance(detail, dict) and detail:
            error = {"code": detail.get("code", status), "message": str(detail.get("message", detail))}
        elif detail or payload.get("ok") is False or payload.get("success") is False:
            error = {"code": status, "message": str(detail or payload.get("message") or "Request rejected")}
        elif isinstance(status, int) and status >= 400:
            error = {"code": status, "message": str(payload.get("message", "Request rejected"))}
    event = {"index": index, "turn": turn, "name": name, "args": args,
             "outcome": "rejected" if error else "returned", "response": response}
    if error:
        event["native_error"] = error
    return event


class EvidenceAutomationBenchEnv(AutomationBenchEnv):
    """Attach EGAB to native tool dispatch while inheriting the official rollout."""

    def __init__(self, *args, catalog, problem_prior=False, problem_sources=(), **kwargs):
        tools = [evidence_read, propose_check] if problem_prior else [evidence_read]
        super().__init__(*args, tools=tools, **kwargs)
        self.catalog = catalog
        self.problem_prior_enabled = problem_prior
        self.problem_sources = problem_sources

    async def setup_state(self, state, **kwargs):
        state = await super().setup_state(state, **kwargs)
        # The official setup has already fingerprinted the unmodified task.
        policy = Evidence(self.catalog, native_service, tool_limit=0)
        state["_egab_policy"] = policy
        state["_egab_events"] = policy.events
        system, *rest = state["prompt"]
        instructions = GUIDANCE
        if self.problem_prior_enabled:
            started = time.monotonic()
            prior, cost = prepare_problem_prior(problem_objective(rest), self.catalog, self.problem_sources)
            state["_problem_prior"] = prior
            state["_problem_prior_cost"] = {**cost, "seconds": round(time.monotonic() - started, 6)}
            instructions += "\n\n" + problem_prior_prompt(prior)
        state["prompt"] = [system.model_copy(update={"content": system.content + "\n\n" + instructions}), *rest]
        return state

    async def cleanup(self, state, *args, **kwargs):
        if prior := state.get("_problem_prior"):
            state["_problem_prior_snapshot"] = prior.snapshot()
        await super().cleanup(state, *args, **kwargs)

    def update_tool_args(self, tool_name, tool_args, messages, state, **kwargs):
        args = super().update_tool_args(tool_name, tool_args, messages, state, **kwargs)
        if tool_name in {"api_search", "api_fetch", "evidence_read"} or (
                self.problem_prior_enabled and tool_name == "propose_check"):
            args["_egab_state"] = state
        return args

    async def call_tool(self, tool_name, tool_args, tool_call_id, **kwargs):
        if tool_name not in {"api_search", "api_fetch", "evidence_read"} and not (
                self.problem_prior_enabled and tool_name == "propose_check"):
            return await super().call_tool(tool_name, tool_args, tool_call_id, **kwargs)

        state = tool_args.pop("_egab_state")
        policy = state["_egab_policy"]
        prior = state.get("_problem_prior")
        turn = len(state["trajectory"])
        if tool_name == "propose_check":
            try:
                hypothesis = register_prior_check(prior, **tool_args)
            except (TypeError, ValueError) as error:
                content, outcome = {"issue": str(error)}, "rejected"
            else:
                content = {"hypothesis": hypothesis["id"]}
                outcome = "returned"
            policy.local(tool_name, tool_args, turn, content, outcome=outcome)
            return ToolMessage(role="tool", tool_call_id=tool_call_id, content=wire(content))

        if tool_name == "evidence_read":
            event = policy.inspect(tool_args, turn)
            return ToolMessage(role="tool", tool_call_id=tool_call_id, content=event["response"])

        # The host receives the actor's own request, including its original world and arguments.
        message = await super().call_tool(tool_name, tool_args, tool_call_id, **kwargs)
        public_args = {k: v for k, v in tool_args.items() if k != "world"}
        event = policy.record(native_event(tool_name, public_args, len(policy.events) + 1, turn, message.content),
                              via="actor")
        payload = json_value(message.content)
        answer = {"result": payload}
        if event["outcome"] == "returned":
            if tool_name == "api_fetch" and str(public_args.get("method", "")).upper() != "GET":
                policy.epoch += 1
            policy.data[event["index"]] = (payload, policy.epoch)
            answer["evidence"] = f"E{event['index']}"
            if len(message.content) > 5600:
                answer.update(result=preview(payload), truncated=True)
        if prior:
            observation = observe_prior(prior, event)
            event["prior_observation"] = observation["id"]
            if note := prior.advisory(observation):
                answer["note"] = note
        return message.model_copy(update={"content": wire(answer)}) if len(answer) > 1 else message


def source_hashes(problem_prior=False):
    names = [Path(__file__).name, "automationbench_evidence.py", "benchmark_automationbench_evidence.py"]
    if problem_prior:
        names.extend(("problem_prior.py", "problem_sources.py"))
    return {name: digest(Path(__file__).with_name(name)) for name in names}


def model_service():
    info = json.loads(subprocess.check_output(["docker", "inspect", SERVICE]))[0]
    devices = {device for request in info["HostConfig"]["DeviceRequests"] for device in request["DeviceIDs"]}
    gpu = subprocess.check_output(["nvidia-smi", "-i", "0", "--query-gpu=uuid", "--format=csv,noheader"],
                                  text=True).strip()
    mount = next(mount for mount in info["Mounts"] if mount["Destination"] == "/model")
    command = info["Config"]["Cmd"]
    overrides = [json_value(value) for key, value in zip(command, command[1:]) if key == "--hf-overrides"]
    rope = {"rope_type": "yarn", "original_max_position_embeddings": 32768, "factor": 2.0, "rope_theta": 1000000.0}
    expected = {"--served-model-name": MODEL, "--host": "127.0.0.1", "--port": "18868",
                "--dtype": "bfloat16", "--max-model-len": str(CONTEXT),
                "--tool-call-parser": "hermes"}
    if not (info["State"]["Running"] and devices == {"0"}
            and mount["Type"] == "bind" and mount["RW"] is False
            and Path(mount["Source"]).resolve() == MODEL_DIR.resolve() and command[0] == "/model"
            and f"CUDA_VISIBLE_DEVICES={gpu}" in info["Config"]["Env"]
            and "--enable-auto-tool-choice" in command and overrides == [{"rope_parameters": rope}]
            and not any(arg.partition("=")[0] == "--reasoning-parser" for arg in command)
            and all(command.count(key) == 1 and command[command.index(key) + 1:command.index(key) + 2] == [value]
                    for key, value in expected.items())):
        raise RuntimeError("The expected BF16 7B structured tool service is not running on physical GPU 0.")
    if {name: digest(MODEL_DIR / name) for name in CHECKPOINT_SHA256} != CHECKPOINT_SHA256:
        raise RuntimeError("Local model manifest, configuration, or weight index differs from the frozen checkpoint.")
    return {"gpu_uuid": gpu, "image": info["Image"], "command": command}


def save(path, record):
    temporary = path.with_suffix(".part")
    if path.suffix == ".gz":
        with gzip.open(temporary, "wt", encoding="utf-8", compresslevel=2) as stream:
            stream.write(wire(record))
    else:
        temporary.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def read(path):
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        record = json.load(stream)
    if record.get("model") != MODEL:
        raise ValueError(f"Expected a {MODEL} trajectory at {path}.")
    return record


def task_key(domain, row):
    return f"{domain}-{row['example_id']}"


def saved_messages(messages):
    return [message if isinstance(message, dict) else message.model_dump(mode="json", exclude_none=True)
            for message in messages]


async def run_episode(env, client, row):
    started = time.monotonic()
    with_prior = getattr(env, "problem_prior_enabled", False)
    columns = STATE_COLUMNS + PRIOR_COLUMNS if with_prior else STATE_COLUMNS
    result = await env.run_rollout(row, client, MODEL, SAMPLING, state_columns=columns)
    if result.get("error") or not result["is_completed"]:
        raise RuntimeError(f"Rollout did not complete: {result.get('error') or result['stop_condition']}")
    metrics, usage = result["metrics"], result["token_usage"]
    events = result.get("_egab_events") or []
    processed = (result.get("_perf") or {}).get("tool_calls", 0)
    searches = sum(event["via"] == "repair_discovery" for event in events)
    reads = sum(event["via"] == "target_read" for event in events)
    record = {
        "model": MODEL,
        "task_contract": result["_task_contract_sha256"],
        "result": {
            "passed": int(metrics["task_completed_correctly"]),
            "partial_credit": float(metrics["partial_credit"]),
            "model_turns": int(metrics["num_turns"]),
            "tool_calls": int(processed) + searches + reads,
            "actor_tool_calls": int(processed),
            "actor_tool_proposals": int(metrics["total_tool_calls"]),
            "prompt_tokens": int(usage["input_tokens"]),
            "completion_tokens": int(usage["output_tokens"]),
            "automatic_searches": searches,
            "automatic_target_reads": reads,
            "evidence_reads": sum(event["name"] == "evidence_read" for event in events),
            "stop": result["stop_condition"],
            "seconds": round(time.monotonic() - started, 3),
        },
        "prompt": saved_messages(result["prompt"]),
        "completion": saved_messages(result["completion"]),
        "egab_events": events,
        "assertions": result["_assertion_results"],
        "end_state": result["_end_state"],
    }
    if with_prior:
        cost = result["_problem_prior_cost"]
        record["problem_prior"] = result["_problem_prior_snapshot"]
        record["result"].update(
            prior_catalog_lookups=cost["catalog_lookups"],
            prior_manual_lookups=cost["manual_lookups"],
            prior_setup_seconds=cost["seconds"],
            prior_proposal_calls=sum(event["name"] == "propose_check" for event in events),
        )
    return record


def audit_problem_prior(prior, events, snapshot):
    for event in events:
        if event["name"] == "propose_check" and event["outcome"] == "returned":
            hypothesis = register_prior_check(prior, **event["args"])
            assert hypothesis["id"] == json_value(event["response"])["hypothesis"]
            continue
        observation = observe_prior(prior, event)
        assert event.get("prior_observation") == (observation["id"] if observation else None)
    assert snapshot == prior.snapshot()


async def summarize(datasets, tasks, out, *, prior_catalog=None, problem_sources=()):
    audit_envs = {domain: AutomationBenchEnv(dataset, create_rubric(), toolset="api", max_turns=MAX_TURNS)
                  for domain, dataset in datasets.items()}
    rows = []
    stops = {mode: Counter() for mode in MODES}
    for domain, row in tasks:
        key = task_key(domain, row)
        state = await audit_envs[domain].setup_state(row)
        pair = {"domain": domain, "id": key}
        for mode, name in zip(MODES, ("original", "redesigned"), strict=True):
            trial = read(out / mode / f"{key}.json.gz")
            assert trial["task_contract"] == state["_task_contract_sha256"], (mode, key)
            intended_prompt = [dict(message) for message in row["prompt"]]
            if mode == "baseline-egab":
                intended_prompt[0]["content"] += "\n\n" + GUIDANCE
            if mode == "baseline-egab" and prior_catalog is not None:
                prior, cost = prepare_problem_prior(problem_objective(intended_prompt), prior_catalog, problem_sources)
                intended_prompt[0]["content"] += "\n\n" + problem_prior_prompt(prior)
                assert trial["result"]["prior_catalog_lookups"] == cost["catalog_lookups"]
                assert trial["result"]["prior_manual_lookups"] == cost["manual_lookups"]
                audit_problem_prior(prior, trial["egab_events"], trial["problem_prior"])
            else:
                assert "problem_prior" not in trial
            assert [{key: msg[key] for key in ("role", "content")} for msg in trial["prompt"]] == intended_prompt, (
                mode, key)
            state["world"] = WorldState.model_validate(trial["end_state"])
            stats = trial["result"]
            assert stats["partial_credit"] == partial_credit(state), (mode, key)
            assert stats["passed"] == task_completed_correctly(state), (mode, key)
            assert trial["assertions"] == state["_assertion_results"], (mode, key)
            assert 0 < stats["model_turns"] <= MAX_TURNS, (mode, key)
            pair[name] = stats
            stops[mode][stats["stop"]] += 1
        rows.append(pair)
    report = comparison(rows)
    for mode, name in zip(MODES, ("original", "redesigned"), strict=True):
        report[mode] = report.pop(name)
        for metric in ("actor_tool_calls", "automatic_searches", "automatic_target_reads", "evidence_reads"):
            report[mode][metric] = mean(row[name][metric] for row in rows)
        if prior_catalog is not None:
            for metric in PRIOR_COST_METRICS:
                report[mode][metric] = mean(row[name].get(metric, 0) for row in rows)
        report[mode]["stop_reasons"] = dict(stops[mode])
    for row in report["by_domain"].values():
        for mode, name in zip(MODES, ("original", "redesigned"), strict=True):
            row[mode] = row.pop(name)
    report["native_grades_recomputed"] = len(rows) * len(MODES)
    save(out / "results.json", report)
    print(wire(report), flush=True)


async def main(args):
    upstream_commit = subprocess.check_output(["git", "-C", str(args.upstream), "rev-parse", "HEAD"],
                                              text=True).strip()
    if upstream_commit != BENCHMARK_COMMIT or subprocess.check_output(
            ["git", "-C", str(args.upstream), "status", "--porcelain"]):
        raise RuntimeError("Use the pinned, unmodified AutomationBench checkout.")
    domains = ["simple"] if args.smoke else PUBLIC_DOMAINS
    datasets = {domain: get_domain_dataset(domain) for domain in domains}
    tasks = [(domain, row) for domain, dataset in datasets.items() for row in dataset
             if not args.smoke or row["example_id"] in args.smoke]
    if len({task_key(domain, row) for domain, row in tasks}) != len(tasks) or len(tasks) != (
            len(set(args.smoke)) if args.smoke else 600):
        raise RuntimeError("Task selection does not match the unmodified benchmark split.")
    random.Random(SAMPLING["seed"]).shuffle(tasks)
    manifest_path = args.out / "manifest.json"
    manifest = {"benchmark_commit": upstream_commit, "verifiers": version("verifiers"), "model": MODEL,
                "checkpoint": {"path": str(MODEL_DIR), "files_sha256": CHECKPOINT_SHA256},
                "endpoint": BASE_URL, "physical_gpu": 0, "context": CONTEXT,
                "max_turns": MAX_TURNS, "egab_role": "advisory",
                "sampling": SAMPLING, "jobs": args.jobs, "sources": source_hashes(args.problem_prior),
                "modes": list(MODES), "full_public_suite": not args.smoke,
                "tasks": [task_key(domain, row) for domain, row in tasks]}
    paths = tuple(sorted({path.expanduser().resolve() for path in args.problem_source}))
    if args.problem_prior:
        manifest["problem_prior"] = {"manuals": {str(path): digest(path) for path in paths}}
    if not args.summarize:
        manifest["service"] = model_service()
    if manifest_path.exists():
        recorded = json.loads(manifest_path.read_text(encoding="utf-8"))
        if args.summarize:
            manifest["service"] = recorded["service"]
        if manifest != recorded:
            raise RuntimeError("Use a new output directory when changing the recorded configuration.")
    else:
        if args.summarize:
            raise FileNotFoundError(manifest_path)
        for mode in MODES:
            (args.out / mode).mkdir(parents=True, exist_ok=True)
        save(manifest_path, manifest)
    catalog = Catalog(_load_schemas(), _compute_url, BM25Scorer) if args.problem_prior or not args.summarize else None
    prior_catalog = catalog if args.problem_prior else None
    if args.summarize:
        await summarize(datasets, tasks, args.out, prior_catalog=prior_catalog, problem_sources=paths)
        return 0
    envs = {}
    for domain, dataset in datasets.items():
        envs[domain, MODES[0]] = AutomationBenchEnv(dataset, create_rubric(), toolset="api", max_turns=MAX_TURNS)
        envs[domain, MODES[1]] = EvidenceAutomationBenchEnv(
            dataset, create_rubric(), toolset="api", max_turns=MAX_TURNS, catalog=catalog,
            problem_prior=args.problem_prior, problem_sources=paths)

    os.environ["EGAB_AUTOMATIONBENCH_LOCAL_KEY"] = "local"
    client = RetryingOpenAIChatCompletionsClient(
        ClientConfig(api_key_var="EGAB_AUTOMATIONBENCH_LOCAL_KEY", api_base_url=BASE_URL))
    finished = Counter()
    passed = Counter()
    work = iter((domain, row, mode) for domain, row in tasks for mode in MODES)
    failures = 0
    print(f"{len(tasks)} tasks per mode, {MODEL}, physical GPU 0, {args.jobs} workers", flush=True)

    async def worker():
        nonlocal failures
        for domain, row, mode in work:
            key = task_key(domain, row)
            path = args.out / mode / f"{key}.json.gz"
            error_path = path.with_suffix(".error.txt")
            try:
                if path.exists():
                    record = read(path)
                else:
                    record = await run_episode(envs[domain, mode], client, row)
                    save(path, record)
                error_path.unlink(missing_ok=True)
            except Exception as error:
                failures += 1
                error_path.write_text(traceback.format_exc(), encoding="utf-8")
                print(f"{mode}/{key} {type(error).__name__}: {error}", flush=True)
                continue
            finished[mode] += 1
            passed[mode] += record["result"]["passed"]
            if args.smoke or sum(finished.values()) % 20 == 0:
                print(f"{dict(finished)} saved, {dict(passed)} passed, {failures} errors", flush=True)

    try:
        await asyncio.gather(*(worker() for _ in range(args.jobs)))
    finally:
        await client.close()
    if failures or any(finished[mode] != len(tasks) for mode in MODES):
        return 1
    await summarize(datasets, tasks, args.out, prior_catalog=prior_catalog, problem_sources=paths)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=36)
    parser.add_argument("--smoke", type=int, nargs="+", help="Original Simple practice task IDs.")
    parser.add_argument("--summarize", action="store_true", help="Regrade saved terminal states on CPU.")
    parser.add_argument("--problem-prior", action="store_true",
                        help="Add a fresh problem prior to each EGAB workflow.")
    parser.add_argument("--problem-source", type=Path, action="append", default=[],
                        help="Explicit Markdown or text manual for problem prior retrieval. Repeat for more files.")
    options = parser.parse_args()
    if options.jobs < 1:
        parser.error("--jobs must be positive")
    if options.problem_source and not options.problem_prior:
        parser.error("--problem-source requires --problem-prior")
    result = asyncio.run(main(options))
    raise SystemExit(result)
