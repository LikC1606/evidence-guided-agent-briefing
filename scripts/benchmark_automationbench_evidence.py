"""Evaluate one evidence-guided agent against the archived original agent."""

from __future__ import annotations

import argparse
import asyncio
from collections import Counter, defaultdict
import copy
import gzip
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import random
from statistics import mean
import subprocess
import sys
import time
import traceback

from scripts.automationbench_evidence import Catalog, Evidence, INSTRUCTIONS, wire


BENCHMARK_COMMIT = "4a8e1061254004d9dac807054eed33fad7d1ff14"
SERVICE = "egab-appworld-small-qwen3.5-4b-18853"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path):
    with (gzip.open(path, "rt", encoding="utf-8") if path.suffix == ".gz" else path.open()) as stream:
        return json.load(stream)


def write_json(path, data):
    temporary = path.with_suffix(".part")
    temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    temporary.replace(path)


def load_driver(previous):
    """Use the historical tokenizer, native dispatch, scorer and request limits."""
    manifest = read_json(previous / "public" / "manifest.json")
    assert manifest["benchmark_commit"] == BENCHMARK_COMMIT
    for name, expected in manifest["sources"].items():
        assert digest(previous / name) == expected, name
    spec = importlib.util.spec_from_file_location("automationbench_archived_driver", previous / "run.py")
    driver = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = driver
    sys.path.insert(0, str(previous))
    try:
        spec.loader.exec_module(driver)
    finally:
        sys.path.pop(0)
    return driver, manifest


def allowed_gpu(upstream, driver):
    import httpx

    commit = subprocess.check_output(["git", "-C", str(upstream), "rev-parse", "HEAD"], text=True).strip()
    assert commit == BENCHMARK_COMMIT
    assert not subprocess.check_output(["git", "-C", str(upstream), "status", "--porcelain"])
    gpu = subprocess.check_output(["nvidia-smi", "-i", "0", "--query-gpu=uuid", "--format=csv,noheader"], text=True).strip()
    info = json.loads(subprocess.check_output(["docker", "inspect", SERVICE]))[0]
    devices = {device for request in info["HostConfig"]["DeviceRequests"] for device in request["DeviceIDs"]}
    assert info["State"]["Running"] and devices == {"0"} and f"CUDA_VISIBLE_DEVICES={gpu}" in info["Config"]["Env"]
    with httpx.Client(timeout=5, trust_env=False) as client:
        reply = client.get(f"{driver.API_BASE}/models")
        reply.raise_for_status()
        assert any(row["id"] == driver.MODEL and row["max_model_len"] == 32768 for row in reply.json()["data"])
    return gpu


def public_tools(original):
    tools = copy.deepcopy(original)
    search, fetch, _ = [t["function"] for t in tools]
    assert search["name"] == "api_search" and fetch["name"] == "api_fetch"
    search["description"] = ("Find a documented endpoint for the specific fact or action you need. "
                             "Repeated searches expose new candidates when available.")
    search["parameters"]["required"] = ["query"]
    search["parameters"]["properties"].update({
        "service": {"type": "string", "description": "App name if known, such as Gmail or Salesforce."},
        "method": {"type": "string", "description": "Optional HTTP method filter. Omit if unsure."},
    })
    fetch["parameters"]["required"] = ["method", "url"]
    tools.append({"type": "function", "function": {
        "name": "evidence_read", "description": "Retrieve results from a prior successful API call without calling the app again.",
        "parameters": {"type": "object", "required": ["source"], "additionalProperties": False, "properties": {
            "source": {"type": "string", "description": "Evidence number, for example E8."},
            "path": {"type": "string", "description": "Optional JSON pointer, for example /records or /records/0/name."},
            "contains": {"type": "string", "description": "Optional literal text to match in array entries."},
            "offset": {"type": "integer", "description": "Start at this row or character, zero by default."},
        }},
    }})
    return tools


def native_service(url):
    from automationbench.tools.api.fetch import _router_service, _url_to_internal_path

    try:
        _, router = _url_to_internal_path(url)
    except ValueError:
        return ""
    return _router_service(router) if router is not None else ""


def repeated(evidence):
    tail = evidence.events[-6:]
    if len(tail) != 6 or len({event["turn"] for event in tail}) != 6:
        return False
    event = tail[-1]
    if event["name"] not in {"api_search", "evidence_read"} and not (
            event["name"] == "api_fetch" and (event["outcome"] != "returned" or event["args"].get("method") == "GET")):
        return False
    return all((row["name"], row["args"], row["response"]) == (event["name"], event["args"], event["response"])
               for row in tail)


async def evaluate(driver, actor, catalog, env, domain, row):
    state = await env.setup_state(row)
    messages = copy.deepcopy(row["prompt"])
    assert messages[0]["role"] == "system"
    messages[0]["content"] += "\n\n" + INSTRUCTIONS
    evidence = Evidence(catalog, native_service, tool_limit=driver.MAX_TOOLS)
    episode = driver.Episode(state, messages, events=evidence.events)
    observations = []
    start = time.monotonic()

    def dispatch(call, index, turn):
        return driver.execute(state, call, index, turn)

    while len(episode.turns) < driver.MAX_TURNS and len(evidence.events) < driver.MAX_TOOLS:
        answer = await actor.complete(messages)
        if answer is None:
            episode.stop = "context_budget"
            break
        episode.turns.append(answer)
        turn = len(episode.turns)
        content, calls = driver.unpack_calls(answer["text"])
        if not calls:
            if answer["finish_reason"] == "length" or "<tool_call" in content:
                messages.append({"role": "assistant", "content": answer["text"]})
                messages.append({"role": "tool", "content": "No complete tool call was parsed. Reissue a complete call."})
                continue
            episode.stop = "finished"
            break
        messages.append({"role": "assistant", "content": content, "tool_calls": calls})
        for call in calls:
            if len(evidence.events) >= driver.MAX_TOOLS:
                break
            observation = evidence.step(call, turn, dispatch)
            observations.append(observation)
            messages.append({"role": "tool", "content": wire(observation)})
        if repeated(evidence):
            episode.stop = "repeated_identical_results"
            break
    if episode.stop is None:
        episode.stop = "turn_budget" if len(episode.turns) >= driver.MAX_TURNS else "tool_budget"
    return {"domain": domain, "example_id": row["example_id"], "prompt": row["prompt"],
            "task_contract": state["_task_contract_sha256"], "turns": episode.turns,
            "tools": episode.events, "observations": observations,
            "result": {**driver.score(episode), **driver.run_total(episode)},
            "seconds": round(time.monotonic() - start, 3)}


def task_file(domain, row):
    return f"{domain}-{row['example_id']}.json.gz"


def comparison(rows):
    names = ("original", "redesigned")
    outcomes = {name: [row[name] for row in rows] for name in names}
    summary = {name: {"passed": sum(s["passed"] for s in records),
                      **{key: mean(s[key] for s in records)
                         for key in ("partial_credit", "model_turns", "tool_calls", "prompt_tokens", "completion_tokens")}}
               for name, records in outcomes.items()}
    deltas = defaultdict(list)
    by_domain = defaultdict(Counter)
    for row in rows:
        domain = row["domain"]
        deltas[domain].append(row["redesigned"]["passed"] - row["original"]["passed"])
        by_domain[domain].update(tasks=1, **{name: row[name]["passed"] for name in names})
    changes = Counter(x for domain in deltas.values() for x in domain)
    wins, losses = changes[1], changes[-1]
    rng = random.Random(42)
    draws = sorted(sum(sum(rng.choices(items, k=len(items))) for items in deltas.values()) / len(rows)
                   for _ in range(10_000))
    discordant = wins + losses
    p_value = min(1.0, 2 * sum(math.comb(discordant, k) for k in range(min(wins, losses) + 1)) / 2 ** discordant)
    return {"tasks": len(rows), **summary, "wins": wins, "losses": losses, "ties": changes[0],
            "difference": (wins - losses) / len(rows), "bootstrap_ci95": [draws[249], draws[9749]],
            "mcnemar_exact_p": p_value,
            "by_domain": {domain: dict(counts) for domain, counts in by_domain.items()},
            "wins_ids": [row["id"] for row in rows if row["redesigned"]["passed"] > row["original"]["passed"]],
            "loss_ids": [row["id"] for row in rows if row["redesigned"]["passed"] < row["original"]["passed"]]}


async def summarize(driver, tasks, previous, out):
    from automationbench.schema.world import WorldState

    rows = []
    sources = Counter()
    stops = Counter()
    for env, domain, row in tasks:
        filename = task_file(domain, row)
        raw = read_json(previous / "public" / filename)
        new = read_json(out / filename)
        state = await env.setup_state(row)
        assert raw["task_contract"] == new["task_contract"] == state["_task_contract_sha256"]
        assert raw["prompt"] == new["prompt"] == row["prompt"]
        assert len(new["turns"]) <= driver.MAX_TURNS and len(new["tools"]) <= driver.MAX_TOOLS
        assert [event["index"] for event in new["tools"]] == list(range(1, len(new["tools"]) + 1))
        assert all(event["turn"] <= len(new["turns"]) for event in new["tools"])
        native = new["result"]
        state["world"] = WorldState.model_validate(native["end_state"])
        replay = driver.Episode(state, [], new["tools"], new["turns"], stop=native["stop"])
        scored = {**driver.score(replay), **driver.run_total(replay)}
        assert all(native[key] == scored[key] for key in native if key != "end_state"), filename
        sources.update(event["via"] for event in new["tools"])
        stops[native["stop"]] += 1
        rows.append({"domain": domain, "id": filename.removesuffix(".json.gz"),
                     "original": raw["arms"]["raw"], "redesigned": native})
    assert len(rows) == 600
    report = {**comparison(rows), "native_grades_recomputed": len(rows), "tool_sources": dict(sources),
              "redesigned_stop_reasons": dict(stops)}
    write_json(out / "results.json", report)
    print(wire(report), flush=True)


async def main(args):
    import httpx
    from automationbench.domains import PUBLIC_DOMAINS, get_domain_dataset
    from automationbench.rubric import create_rubric
    from automationbench.runner import AutomationBenchEnv
    from automationbench.tools.api.search import _compute_url, _load_schemas
    from automationbench.utils.bm25 import BM25Scorer

    driver, previous = load_driver(args.previous)
    domains = ["simple"] if args.smoke else PUBLIC_DOMAINS
    tasks = []
    for domain in domains:
        dataset = get_domain_dataset(domain)
        env = AutomationBenchEnv(dataset, create_rubric(), toolset="api")
        tasks.extend((env, domain, row) for row in dataset if not args.smoke or row["example_id"] in args.smoke)
    assert len(tasks) == (len(set(args.smoke)) if args.smoke else 600)
    if not args.smoke:
        assert {(domain, row["example_id"]) for _, domain, row in tasks} == {
            (row["domain"], row["id"]) for row in previous["tasks"]}
    random.Random(driver.SEED).shuffle(tasks)
    runs = {"benchmark_commit": BENCHMARK_COMMIT, "model": driver.MODEL, "model_revision": driver.MODEL_REVISION,
            "seed": driver.SEED, "physical_gpu": 0, "thinking": False, "jobs": args.jobs,
            "max_turns": driver.MAX_TURNS, "max_tools": driver.MAX_TOOLS, "max_output": driver.MAX_OUTPUT,
            "max_prompt_tokens": driver.MAX_PROMPT, "max_observation_tokens": driver.MAX_OBSERVATION,
            "full_public_suite": not args.smoke, "sources": {name: digest(Path(__file__).with_name(name))
                for name in ("automationbench_evidence.py", "benchmark_automationbench_evidence.py")},
            "previous_manifest": digest(args.previous / "public" / "manifest.json"),
            "tasks": [task_file(domain, row) for _, domain, row in tasks]}
    args.out.mkdir(parents=True, exist_ok=True)
    manifest_path = args.out / "manifest.json"
    if manifest_path.exists():
        assert read_json(manifest_path) == runs, "Use a new output directory when settings or code change."
    else:
        assert not args.summarize, "The requested run has no manifest."
        write_json(manifest_path, runs)
    if args.summarize:
        assert not args.smoke
        await summarize(driver, tasks, args.previous, args.out)
        return 0

    gpu = allowed_gpu(args.upstream, driver)
    catalog = Catalog(_load_schemas(), _compute_url, BM25Scorer)
    print(f"{len(tasks)} episodes, {driver.MODEL}, GPU 0 ({gpu}), {args.jobs} workers", flush=True)
    work = iter(tasks)
    done = passed = failures = 0
    async with httpx.AsyncClient(base_url=driver.API_BASE, timeout=160, trust_env=False,
                                 limits=httpx.Limits(max_connections=args.jobs)) as client:
        actor = driver.Actor(client, public_tools(tasks[0][0]._all_oai_tools))

        async def worker():
            nonlocal done, passed, failures
            for env, domain, row in work:
                file = args.out / task_file(domain, row)
                try:
                    if file.exists():
                        record = read_json(file)
                    else:
                        record = await evaluate(driver, actor, catalog, env, domain, row)
                        driver.save(file, record)
                except Exception as exc:
                    failures += 1
                    file.with_suffix(".error.txt").write_text(traceback.format_exc())
                    print(f"{file.name} error {type(exc).__name__}: {exc}", flush=True)
                    continue
                file.with_suffix(".error.txt").unlink(missing_ok=True)
                done += 1
                passed += record["result"]["passed"]
                if args.smoke or done % 10 == 0 or done == len(tasks):
                    print(f"{done}/{len(tasks)} saved, {passed} passed, {failures} infrastructure errors", flush=True)

        await asyncio.gather(*(worker() for _ in range(args.jobs)))
    if failures or done != len(tasks):
        return 1
    if not args.smoke:
        await summarize(driver, tasks, args.previous, args.out)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", type=Path, required=True)
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=26)
    parser.add_argument("--smoke", type=int, nargs="+", help="Original Simple task IDs for integration checks")
    parser.add_argument("--summarize", action="store_true", help="Regrade and compare a finished full run")
    options = parser.parse_args()
    if options.jobs < 1:
        parser.error("--jobs must be positive")
    for name in ("upstream", "previous", "out"):
        setattr(options, name, getattr(options, name).resolve())
    raise SystemExit(asyncio.run(main(options)))
