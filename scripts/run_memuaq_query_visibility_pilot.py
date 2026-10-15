#!/usr/bin/env python3
"""Paired query-line ablation with frozen released AWM retrievals."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import random
import time

import run_memuaq_release_baselines as baseline
from memuaq.agent import WikiReactAgent
from memuaq.data import DatasetRecord
from memuaq.llm import LLMService
from memuaq.memory import AWMMemory, MemoryItem
from memuaq.prompts.agent import SYSTEM_PROMPT


access = baseline.access
OUT = baseline.OUT / "paper-comparison/query-visibility-pilot"
ARMS = ("original_query", "workflow_only")


def read(path):
    return json.loads(Path(path).read_text())


class FixedMemory:
    name = "awm"

    def __init__(self, row, arm):
        self.question = row["question"]
        self.items = []
        for raw in row["retrieved_memories"]:
            item = MemoryItem(**raw)
            prefix = f"Query: {item.query}\n"
            assert item.content.startswith(prefix), "Unexpected memory query format"
            workflow = item.content[len(prefix):]
            assert workflow.startswith("Workflow:")
            if arm == "workflow_only":
                item.content = workflow
            assert item.content.split("Workflow:", 1)[1] == raw["content"].split("Workflow:", 1)[1]
            self.items.append(item)

    def retrieve(self, query):
        assert query == self.question
        return self.items

    def render(self, items):
        return AWMMemory.render(self, items)


def messages(row, arm):
    store = FixedMemory(row, arm)
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "[Memory System Guidance - BEGIN]\n" + store.render(store.items)},
        {"role": "user", "content": f"Question: {row['question']}\nStart solving now. Remember to output one Thought line and one Action line."},
    ]


def prepare():
    source_folder = baseline.OUT / "recovery/jobs/uaqfact-awm/attempt-001"
    stages = read(source_folder / "stages.json")
    source = Path(stages["evaluation"]) / "trajectories.jsonl"
    rows = baseline.evaluation.load_jsonl(source)
    anchor = next(row for row in rows if row["id"] == 1062)
    others = sorted((row for row in rows if row["id"] != 1062), key=lambda row:
                    hashlib.sha256(f"query-visibility-pilot-v1/{row['id']}".encode()).hexdigest())[:8]
    selected = []
    for row in [anchor, *others]:
        compact = {key: row[key] for key in ("id", "question", "gold_answers", "answerable", "question_type")}
        compact["retrieved_memories"] = [{key: item[key] for key in
                                         ("id", "query", "content", "memory_type", "source_ids")}
                                        for item in row["retrieved_memories"]]
        assert FixedMemory(compact, "original_query").render(FixedMemory(compact, "original_query").items) == row["memory_guidance"]
        for arm in ARMS:
            assert messages(compact, arm)[-1] == messages(compact, "original_query")[-1]
        selected.append(compact)
    original_request = source_folder / "calls/evaluation/agent-000735/request.json"
    assert messages(selected[0], "original_query") == read(original_request)["messages"]
    protected = [baseline.OUT / "results.json", baseline.OUT / "manifest.json", source,
                 baseline.OUT / "configs/uaqfact-awm.yaml", baseline.OUT / "configs/models/agent.yaml",
                 source_folder / "metrics.json", original_request, Path(__file__), Path(access.__file__)]
    protected += [access.UPSTREAM / f"src/memuaq/{name}.py" for name in
                  ("agent", "memory", "environment", "llm", "config")]
    protocol = {
        "purpose": "Test whether exposing the old memory Query changes retention of the current task",
        "intervention": "Delete only the leading Query line from each retrieved item; workflows, order, current question and system prompt unchanged",
        "arms": list(ARMS), "rows": selected,
        "selection": "Anchor 1062 is a known failure; eight other tasks are the smallest SHA256(query-visibility-pilot-v1/id) values among all remaining 399 tasks, without filtering on outputs",
        "full_agent": {"id": 1062, "replicates_per_arm": 3, "max_steps": 10, "maximum_calls": 66},
        "first_action": {"ids": [row["id"] for row in others], "calls_per_arm_per_task": 1, "maximum_calls": 16},
        "maximum_agent_calls": 82, "embedding_and_judge_calls": 0,
        "generation": {"model": "deepseek", "base_url": "http://47.114.62.223/v1", "temperature": 0, "max_tokens": 4096, "max_retries": 0},
        "wikipedia_proxy": access.PROXY, "task_order_shuffle_seed": 1062,
        "assessment": "Single Codex reading of task focus and acquired evidence; first-action probes do not measure final accuracy; native answer score is descriptive only",
        "limits": ["Known anchor is outcome-selected; eight probes are exploratory, not representative performance evaluation",
                   "Three temperature-zero calls do not establish independent random seeds or checkpoint identity",
                   "Deleting Query also shortens context; there is no length-matched control",
                   "The intervention does not remove old entities inside Workflow",
                   "Live Wikipedia observations may differ across episodes"],
        "files": {str(path): access.digest(path) for path in protected},
    }
    target = OUT / "protocol.json"
    if target.exists():
        assert read(target) == protocol, "Frozen pilot changed"
    else:
        access.write(target, protocol)
    return protocol


def episode(row, arm, replicate, mode):
    folder = OUT / mode / str(row["id"]) / f"replicate-{replicate:02d}" / arm
    if (folder / "completed.json").exists():
        return read(folder / "completed.json")
    if (folder / "started.json").exists():
        raise RuntimeError("Unresolved started episode; do not repeat delivered calls")
    access.write(folder / "started.json", {"unix_time": time.time(), "protocol_sha256": access.digest(OUT / "protocol.json")})
    profile = replace(access.load_model_profile(baseline.OUT / "configs/models/agent.yaml"), max_retries=0)
    client = access.RecordedClient(profile, folder)
    token = access.CURRENT.set(folder)
    try:
        if mode == "first-action":
            response = client.chat(messages(row, arm))
            result = {"id": row["id"], "question": row["question"], "assistant": response.content,
                      "action": access.parse_action(response.content), "usage": response.usage, "error": None}
        else:
            config = access.load_experiment_config(baseline.OUT / "configs/uaqfact-awm.yaml")
            agent = WikiReactAgent(LLMService(client, profile), baseline.runner._environment(config),
                                   FixedMemory(row, arm), max_steps=10)
            result = agent.run(DatasetRecord(row["id"], row["question"], row["gold_answers"],
                                            row["answerable"], row["question_type"]))
        access.write(folder / "trajectory.json", result)
        if result.get("error"):
            raise access.DeliveryError("Incomplete pilot trajectory; preserve delivered calls")
        assert client.index <= (1 if mode == "first-action" else 11)
        summary = {"id": row["id"], "arm": arm, "replicate": replicate, "mode": mode,
                   "calls": client.index, "first_action": result.get("action") or result["trace"][0]["action"],
                   "prediction": result.get("prediction"), "folder": str(folder)}
        access.write(folder / "completed.json", summary)
        return summary
    except Exception as exc:
        access.write(folder / "failed.json", {"error_type": type(exc).__name__, "calls": client.index})
        raise
    finally:
        access.CURRENT.reset(token)


def run(protocol):
    access.environment.requests = type("Transport", (), {"get": staticmethod(access.WikiTransport.get)})
    tasks = [(protocol["rows"][0], arm, replicate, "full-agent")
             for replicate in range(1, 4) for arm in ARMS]
    tasks += [(row, arm, 1, "first-action") for row in protocol["rows"][1:] for arm in ARMS]
    random.Random(1062).shuffle(tasks)
    summaries, failures = [], []
    with (OUT / "run.lock").open("a") as lock:
        import fcntl
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = {pool.submit(episode, *task): task for task in tasks}
            for future in as_completed(futures):
                row, arm, replicate, mode = futures[future]
                try:
                    summaries.append(future.result())
                    print(json.dumps(summaries[-1], ensure_ascii=False), flush=True)
                except Exception as exc:
                    failures.append({"id": row["id"], "arm": arm, "replicate": replicate,
                                     "mode": mode, "error_type": type(exc).__name__})
                    print(json.dumps({"failed": failures[-1]}), flush=True)
    assert all(access.digest(Path(path)) == digest for path, digest in protocol["files"].items())
    packet = []
    for summary in summaries:
        folder = Path(summary["folder"])
        packet.append({**summary, "trajectory": read(folder / "trajectory.json")})
    access.write(OUT / "review-packet.json", packet)
    access.write(OUT / "run-summary.json", {"completed": len(summaries), "planned": len(tasks),
                 "successful_agent_calls": sum(item["calls"] for item in summaries),
                 "failed_episodes": failures, "protected_files_unchanged": True})
    if failures:
        raise RuntimeError("Pilot has incomplete episodes; see preserved failure records")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "run"))
    stage = parser.parse_args().stage
    os.environ["NO_PROXY"] = ",".join(filter(None, [os.environ.get("NO_PROXY", ""), "localhost", "127.0.0.1", "47.114.62.223"]))
    os.environ["no_proxy"] = os.environ["NO_PROXY"]
    protocol = prepare()
    print(json.dumps({"frozen_tasks": len(protocol["rows"]), "maximum_agent_calls": 82}), flush=True)
    if stage == "run":
        run(protocol)


if __name__ == "__main__":
    main()
