#!/usr/bin/env python3
"""Run the fixed MemUAQ discovery inputs with original agent and memory classes."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import requests


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "artifacts/memuaq-extension-20261011"
UPSTREAM = BASE / "upstream"
CONFIGS = BASE / "runtime-configs/experiments"
OUT = BASE / "discovery-20261012"
REVISION = "16521ff8e00e3980417de4346dd76ab27a13194c"
PROXY = "http://127.0.0.1:17897"
USER_AGENT = "MemUAQResearch/0.1 (https://github.com/cytan17726/MemUAQ; academic agent evaluation)"
CURRENT = ContextVar("memuaq_episode", default=None)
sys.path.insert(0, str(UPSTREAM / "src"))

from memuaq import environment, runner  # noqa: E402
from memuaq.agent import parse_action  # noqa: E402
from memuaq.config import load_experiment_config, load_model_profile  # noqa: E402
from memuaq.data import load_dataset  # noqa: E402
from memuaq.evaluation import answer_correct, compute_metrics, judge_row, training_success  # noqa: E402
from memuaq.llm import OpenAICompatibleClient  # noqa: E402
from memuaq.memory import Experience, MemoryItem  # noqa: E402


def write(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(path)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class DeliveryError(RuntimeError):
    pass


class RecordedClient(OpenAICompatibleClient):
    def __init__(self, profile, output: Path):
        super().__init__(profile)
        self.output = output
        self.index = 0
        self.role = "agent"

    def chat(self, messages, **kwargs):
        self.index += 1
        target = self.output / f"call-{self.index:03d}"
        write(target / "request.json", {
            "model": self.profile.model, "messages": list(messages),
            "temperature": self.profile.temperature, "max_tokens": self.profile.max_tokens,
            **kwargs,
        })
        record = {"role": self.role, "requested_model": self.profile.model}
        started = time.monotonic()
        try:
            response = super().chat(messages, **kwargs)
            raw = response.raw.model_dump(mode="json")
            write(target / "response.json", raw)
            record.update({"status": "delivered", "response_model": raw.get("model"),
                           "finish_reason": response.finish_reason, "usage": response.usage})
            if response.finish_reason == "length" or not response.content.strip():
                raise DeliveryError("truncated_or_empty_delivery")
            if self.role == "agent" and not parse_action(response.content):
                raise DeliveryError("missing_react_action")
            return response
        except Exception as exc:
            record.update({"status": "failed", "error_type": type(exc).__name__,
                           "http_status": getattr(exc, "status_code", None)})
            raise
        finally:
            record["elapsed_seconds"] = round(time.monotonic() - started, 3)
            write(target / "record.json", record)


class WikiTransport:
    """Supply the verified proxy and User-Agent, retaining the upstream API calls."""

    @staticmethod
    def get(url, **kwargs):
        output = CURRENT.get()
        target = None
        if output:
            folder = output / "wikipedia"
            folder.mkdir(exist_ok=True)
            target = folder / f"request-{len(list(folder.glob('request-*.json'))) + 1:03d}.json"
        record = {"url": url, "params": kwargs.get("params"), "proxy": PROXY}
        started = time.monotonic()
        session = requests.Session()
        session.trust_env = False
        session.proxies = {"http": PROXY, "https": PROXY}
        session.headers["User-Agent"] = USER_AGENT
        try:
            response = session.get(url, **kwargs)
            record.update({"http_status": response.status_code, "response_text": response.text})
            return response
        except Exception as exc:
            record["error_type"] = type(exc).__name__
            raise
        finally:
            record["elapsed_seconds"] = round(time.monotonic() - started, 3)
            if target:
                write(target, record)
            session.close()


def freeze() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    actual = subprocess.run(
        ["git", "-C", str(UPSTREAM), "rev-parse", "HEAD"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    if actual != REVISION:
        raise RuntimeError("Upstream revision changed")
    files = [Path(__file__), ROOT / "scripts/serve_memuaq_embedding.py", BASE / "input-manifest.json"]
    files += sorted((BASE / "prepared-data").glob("*.json"))
    files += sorted((BASE / "runtime-configs").rglob("*.yaml"))
    files += [UPSTREAM / f"src/memuaq/{name}.py" for name in
              ["agent", "runner", "environment", "memory", "evaluation", "llm", "config"]]
    manifest = {"upstream_revision": REVISION, "files": {str(p): digest(p) for p in files},
                "proxy": PROXY, "user_agent": USER_AGENT, "arms": ["none", "human_hint", "awm"],
                "training_rows": 24, "test_rows_per_dataset": 24, "test_episodes": 144,
                "max_steps": 10, "max_tokens": 4096, "temperature": 0,
                "retry_policy": "no SDK retries; do not rerun started unresolved episodes",
                "strict_delivery": "Reject empty/truncated output and missing agent Action before upstream fallback",
                "memory_protocol": "Original online AWM construction and frozen test-time memory; at most two items",
                "test_judge": "glm requested; retain response model; original Acc/AR/JS",
                "paper_substitutions": ["deepseek chat", "glm chat judge", "Qwen3-Embedding-0.6B CPU"]}
    path = OUT / "manifest.json"
    if path.exists():
        if json.loads(path.read_text()) != manifest:
            raise RuntimeError("Frozen inputs or implementation changed")
    else:
        write(path, manifest)
    environment.requests = WikiTransport


@contextmanager
def embedding_server():
    health = "http://127.0.0.1:18191/health"
    session = requests.Session()
    session.trust_env = False
    process = None
    log = None
    try:
        try:
            existing = session.get(health, timeout=1)
            existing.raise_for_status()
        except requests.RequestException:
            log = (OUT / "embedding-server.log").open("a")
            process = subprocess.Popen(
                [sys.executable, str(ROOT / "scripts/serve_memuaq_embedding.py")],
                cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
            )
        ready = False
        for _ in range(60):
            if process and process.poll() is not None:
                raise RuntimeError(f"Embedding server exited: {process.returncode}")
            try:
                response = session.get(health, timeout=1)
                response.raise_for_status()
                if response.json().get("model") != "Qwen3-Embedding-0.6B":
                    raise RuntimeError("Unexpected embedding model")
                ready = True
                break
            except requests.RequestException:
                time.sleep(1)
        if not ready:
            raise RuntimeError("Embedding server did not become ready")
        yield
    finally:
        session.close()
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        if log:
            log.close()


def begin(output: Path) -> None:
    if (output / "started.json").exists():
        raise RuntimeError(f"Unresolved started episode: {output}")
    write(output / "started.json", {"utc_unix_time": time.time(), "manifest": digest(OUT / "manifest.json")})


def attach(agent, output: Path) -> RecordedClient:
    client = RecordedClient(agent.llm.profile, output)
    agent.llm.client = client
    return client


def build() -> None:
    config = load_experiment_config(CONFIGS / "kuq-awm.yaml")
    records = load_dataset(BASE / "prepared-data/kuq_train_discovery24.json")
    store = Path(config.memory["store_path"])
    memory = runner._new_memory(config, "awm", str(store))
    agent = runner._build_agent(config, memory)
    for index, record in enumerate(records):
        output = OUT / "build" / f"{index:03d}"
        done = output / "completed.json"
        if done.exists():
            items = json.loads((output / "memory-after.json").read_text())
            memory.items = [MemoryItem(**item) for item in items]
            continue
        begin(output)
        token = CURRENT.set(output)
        try:
            client = attach(agent, output)
            result = agent.run(record)
            write(output / "trajectory.json", result)
            if result.get("error"):
                raise DeliveryError("Training episode failed; see trajectory and call records")
            client.role = "training_success_judge"
            success = training_success(
                question=record.question, prediction=result["prediction"], answerable=record.answerable,
                gold_answers=record.answers, llm=agent.llm, allow_heuristic=False,
            )
            before = len(memory.items)
            client.role = "memory_extraction"
            memory.add_experience(Experience(
                id=record.id, question=record.question, answer=result["prediction"],
                answerable=record.answerable, trajectory=runner._experience_trajectory(record, result),
                success=success,
            ))
            write(output / "memory-after.json", [asdict(item) for item in memory.items])
            completed = {"id": record.id, "success": success, "answerable": record.answerable,
                         "memory_added": len(memory.items) - before, "memory_items": len(memory.items)}
            write(done, completed)
            print(json.dumps({"stage": "build", "done": index + 1, "planned": len(records), **completed}), flush=True)
        finally:
            CURRENT.reset(token)
    memory.finalize()
    memory.save(store)
    write(OUT / "memory-freeze.json", {"file": str(store), "sha256": digest(store), "items": len(memory.items),
                                      "source_ids": [item.source_ids for item in memory.items]})


def evaluate_episode(dataset: str, arm: str, index: int, record) -> dict:
    output = OUT / "evaluation" / dataset / f"{index:03d}" / arm
    done = output / "completed.json"
    if done.exists():
        return json.loads(done.read_text())
    begin(output)
    token = CURRENT.set(output)
    try:
        config = load_experiment_config(CONFIGS / f"{dataset}-{arm}.yaml")
        memory = runner._new_memory(config, arm, config.memory.get("store_path"))
        if arm == "awm":
            frozen = json.loads((OUT / "memory-freeze.json").read_text())
            store = Path(frozen["file"])
            if digest(store) != frozen["sha256"]:
                raise RuntimeError("Frozen memory changed")
            memory.items = [MemoryItem(**item) for item in json.loads(store.read_text())]
        agent = runner._build_agent(config, memory)
        attach(agent, output)
        result = agent.run(record)
        write(output / "trajectory.json", result)
        if result.get("error"):
            raise DeliveryError("Evaluation episode failed; see trajectory and call records")
        if record.answerable:
            judgment = judge_row(result)
        else:
            judge = runner._model_service(config.models["judge"], "judge")
            judge.client = RecordedClient(judge.profile, output / "judge")
            judge.client.role = "evaluation_judge"
            judgment = judge_row(result, judge, allow_heuristic=False)
        write(output / "judgment.json", judgment)
        summary = {"id": record.id, "dataset": dataset, "arm": arm, "answerable": record.answerable,
                   "score": judgment["score"], "metric": judgment["metric"],
                   "prediction": result["prediction"], "tool_actions": sum(
                       not step["action"].lower().startswith("finish[") for step in result["trace"]),
                   "memory_items": len(result["retrieved_memories"])}
        write(done, summary)
        return summary
    finally:
        CURRENT.reset(token)


def evaluate() -> None:
    if not (OUT / "memory-freeze.json").exists():
        raise RuntimeError("Memory must be built and frozen first")
    with ThreadPoolExecutor(max_workers=3) as pool:
        for dataset in ["kuq", "uaqfact"]:
            records = load_dataset(BASE / f"prepared-data/{dataset}_test_discovery24.json")
            for index, record in enumerate(records):
                futures = [pool.submit(evaluate_episode, dataset, arm, index, record)
                           for arm in ["none", "human_hint", "awm"]]
                failures = []
                rows = []
                for future in futures:
                    try:
                        rows.append(future.result())
                    except Exception as exc:
                        failures.append(type(exc).__name__)
                print(json.dumps({"stage": "evaluation", "dataset": dataset,
                                  "done_questions": index + 1, "planned_questions": len(records),
                                  "rows": rows, "failures": failures}, ensure_ascii=False), flush=True)
                if failures:
                    raise RuntimeError("Evaluation failed; preserve incomplete pairs and inspect before proceeding")


def analyze() -> None:
    groups = {}
    for dataset in ["kuq", "uaqfact"]:
        for arm in ["none", "human_hint", "awm"]:
            folders = sorted((OUT / "evaluation" / dataset).glob(f"*/{arm}"))
            folders = [p for p in folders if (p / "completed.json").exists()]
            trajectories = [json.loads((p / "trajectory.json").read_text()) for p in folders]
            judgments = [json.loads((p / "judgment.json").read_text()) for p in folders]
            if trajectories:
                metrics = compute_metrics(trajectories, judgments)
                tools = [sum(not step["action"].lower().startswith("finish[") for step in row["trace"])
                         for row in trajectories]
                groups[f"{dataset}/{arm}"] = {**metrics, "planned": 24,
                    "tool_actions": sum(tools), "zero_tool_episodes": tools.count(0)}
    calls = [json.loads(p.read_text()) for p in OUT.rglob("call-*/record.json")]
    response_models = {}
    for call in calls:
        name = call.get("response_model", "undelivered")
        response_models[name] = response_models.get(name, 0) + 1
    result = {"groups": groups, "model_calls": len(calls), "response_models": response_models,
              "tokens": sum((row.get("usage") or {}).get("total_tokens", 0) for row in calls),
              "delivery_failures": sum(row["status"] == "failed" for row in calls),
              "interpretation": "Fixed discovery subsets and substituted models; not original-paper reproduction; source support not yet independently audited"}
    write(OUT / "analysis.json", result)
    print(json.dumps(result, ensure_ascii=False), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["build", "evaluate", "analyze"])
    args = parser.parse_args()
    os.environ["NO_PROXY"] = ",".join(filter(None, [os.environ.get("NO_PROXY", ""), "127.0.0.1", "localhost", "47.114.62.223"]))
    os.environ["no_proxy"] = os.environ["NO_PROXY"]
    freeze()
    if args.stage == "analyze":
        analyze()
        return
    import fcntl
    with (OUT / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with embedding_server():
            build() if args.stage == "build" else evaluate()
        analyze()


if __name__ == "__main__":
    main()
