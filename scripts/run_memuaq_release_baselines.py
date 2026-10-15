#!/usr/bin/env python3
"""Run unchanged MemUAQ release stages on the full original data splits."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback

import yaml
import run_memuaq_discovery as access
from memuaq import evaluation, memory, runner
from memuaq.config import load_experiment_config


OUT = access.BASE / "baseline-release-20261012"
JOBS = ("kuq-awm", "uaqfact-awm", "kuq-none", "uaqfact-none", "kuq-human_hint", "uaqfact-human_hint")
PHASE = "setup"
JOB = None
ORDINALS = {}


def prepare():
    OUT.mkdir(exist_ok=True)
    templates = {"none": "no_memory", "human_hint": "human_hint", "awm": "awm"}
    model_templates = {"agent": "deepseek-v3.2.example.yaml", "judge": "judge.example.yaml", "embedding": "embedding.example.yaml"}
    for role, filename in model_templates.items():
        profile = yaml.safe_load((access.UPSTREAM / "configs/models" / filename).read_text())
        profile.pop("api_key", None)
        profile.update(model="Qwen3-Embedding-0.6B" if role == "embedding" else "deepseek",
                       base_url="http://127.0.0.1:18191/v1" if role == "embedding" else "http://47.114.62.223/v1")
        profile.update({"api_key": "local"} if role == "embedding" else {"api_key_env": "WESTLAKEHPC_API_KEY"})
        target = OUT / "configs/models" / f"{role}.yaml"
        target.parent.mkdir(parents=True, exist_ok=True)
        text = yaml.safe_dump(profile, sort_keys=False)
        if target.exists():
            assert target.read_text() == text, "Frozen model profile changed"
        else:
            target.write_text(text)
    for job in JOBS:
        dataset, arm = job.split("-", 1)
        template = access.UPSTREAM / "configs/experiments/main" / f"{templates[arm]}.example.yaml"
        config = yaml.safe_load(template.read_text())
        config["models"] = {role: str((OUT / "configs/models" / f"{role}.yaml").resolve()) for role in model_templates}
        config["dataset"] = str((access.UPSTREAM / "configs/datasets" / f"{dataset}.example.yaml").resolve())
        config["name"] = f"release_{dataset}_{arm}"
        config["run"]["output_root"] = str((OUT / "jobs" / job / "native-outputs").resolve())
        target = OUT / "configs" / f"{job}.yaml"
        text = yaml.safe_dump(config, sort_keys=False)
        if target.exists():
            assert target.read_text() == text, "Frozen experiment configuration changed"
        else:
            target.write_text(text)
        loaded = load_experiment_config(target)
        reference = load_experiment_config(template)
        assert len(runner._dataset(loaded, "train")) == 200
        assert len(runner._dataset(loaded, "test")) == 400
        for field in ("agent", "environment", "memory", "evaluation"):
            assert getattr(loaded, field) == getattr(reference, field), f"Original {field} settings changed"
        assert loaded.run["seed"] == 1
    changed = subprocess.run(["git", "-C", str(access.UPSTREAM), "diff", "--name-only"],
                             capture_output=True, text=True, check=True).stdout.strip()
    assert not changed, "Upstream tracked files changed"
    files = list((access.UPSTREAM / "src/memuaq").rglob("*.py"))
    files += [access.UPSTREAM / "data" / f"{name}.json" for name in ("kuq_train", "kuq_test", "uaqfact_train", "uaqfact_test")]
    files += list((OUT / "configs").rglob("*.yaml")) + [Path(__file__)]
    manifest = {"release_revision": access.REVISION, "scope": list(JOBS), "training_episodes": 400,
                "evaluation_episodes": 2400, "training_rows_per_awm_dataset": 200, "test_rows_per_dataset": 400,
                "data": "Original released JSON, original order and labels, no filtering or re-labeling",
                "execution": "Native runner.build_memory, runner.evaluate, runner.judge; observation-only journaling",
                "model_substitutions": {"agent": "deepseek", "judge": "deepseek", "embedding": "Qwen3-Embedding-0.6B"},
                "generation": {"agent_max_tokens": 4096, "judge_max_tokens": 1024, "temperature": 0,
                               "timeout_seconds": 120, "max_retries": 5},
                "access": {"api": "http://47.114.62.223/v1", "wikipedia_proxy": access.PROXY,
                           "user_agent": access.USER_AGENT},
                "unchanged": ["Agent, memory and judge prompts", "Search/Lookup/Finish implementation",
                              "Online training success and workflow extraction", "Separate in-distribution memory libraries",
                              "Top-2 retrieval", "Ten-step agent and original finalization",
                              "Acc/AR/JS and native fallback/error behavior", "Original model-profile token limits and retries"],
                "files": {str(path): access.digest(path) for path in files}}
    target = OUT / "manifest.json"
    if target.exists():
        assert json.loads(target.read_text()) == manifest, "Frozen baseline manifest changed"
    else:
        access.write(target, manifest)
    return manifest


class JournalClient(runner.OpenAICompatibleClient):
    def __init__(self, profile):
        super().__init__(profile)
        self.index = 0

    def chat(self, messages, **kwargs):
        self.index += 1
        folder = JOB / "calls" / PHASE / f"{self.profile.role}-{self.index:06d}"
        access.write(folder / "request.json", {"model": self.profile.model, "messages": list(messages),
                     "temperature": self.profile.temperature, "max_tokens": self.profile.max_tokens, **kwargs})
        started = time.monotonic()
        try:
            response = super().chat(messages, **kwargs)
            access.write(folder / "response.json", response.raw.model_dump(mode="json"))
            access.write(folder / "record.json", {"status": "delivered", "role": self.profile.role,
                         "response_model": response.raw.model, "finish_reason": response.finish_reason,
                         "usage": response.usage, "elapsed_seconds": round(time.monotonic() - started, 3)})
            return response
        except Exception as exc:
            access.write(folder / "record.json", {"status": "failed", "error_type": type(exc).__name__,
                         "elapsed_seconds": round(time.monotonic() - started, 3)})
            raise


def install_journal():
    original_run = runner.WikiReactAgent.run
    original_judge = evaluation.judge_row
    original_add = memory.AWMMemory.add_experience

    def observed_run(self, record, **kwargs):
        ordinal = ORDINALS.get(PHASE, 0)
        ORDINALS[PHASE] = ordinal + 1
        folder = JOB / "journal" / PHASE / f"{ordinal:04d}"
        folder.mkdir(parents=True, exist_ok=True)
        access.CURRENT.set(folder)
        access.write(JOB / "progress.json", {"phase": PHASE, "started": ordinal + 1, "completed": ordinal,
                                           "planned": 200 if PHASE == "memory_build" else 400})
        result = original_run(self, record, **kwargs)
        access.write(folder / "trajectory.json", result)
        access.write(JOB / "progress.json", {"phase": PHASE, "completed": ordinal + 1,
                                           "planned": 200 if PHASE == "memory_build" else 400,
                                           "last_error": result.get("error")})
        return result

    def observed_judge(row, llm=None, **kwargs):
        result = original_judge(row, llm, **kwargs)
        if PHASE == "judge":
            ordinal = ORDINALS.get(PHASE, 0)
            ORDINALS[PHASE] = ordinal + 1
            access.write(JOB / "journal/judge" / f"{ordinal:04d}.json", result)
            access.write(JOB / "progress.json", {"phase": PHASE, "completed": ordinal + 1, "planned": 400})
        return result

    def observed_add(self, experience):
        result = original_add(self, experience)
        access.write(JOB / "latest-memory-checkpoint.json", {"processed": ORDINALS.get("memory_build", 0),
                     "items": [asdict(item) for item in self.items]})
        return result

    runner.OpenAICompatibleClient = JournalClient
    runner.WikiReactAgent.run = observed_run
    evaluation.judge_row = observed_judge
    memory.AWMMemory.add_experience = observed_add
    access.environment.requests = type("Transport", (), {"get": staticmethod(access.WikiTransport.get)})


def worker(job):
    global JOB, PHASE
    JOB = OUT / "jobs" / job
    JOB.mkdir(parents=True, exist_ok=True)
    if (JOB / "started.json").exists():
        raise RuntimeError("Job already started; inspect before any restart to avoid repeated paid calls")
    access.write(JOB / "started.json", {"pid": os.getpid(), "unix_time": time.time(),
                                       "manifest_sha256": access.digest(OUT / "manifest.json")})
    install_journal()
    config = str(OUT / "configs" / f"{job}.yaml")
    stages = {}
    try:
        if job.endswith("-awm"):
            PHASE = "memory_build"
            build = runner.build_memory(config)
            stages[PHASE] = str(build)
            access.write(JOB / "stages.json", stages)
            memory_path = str(build / "memory.json")
        else:
            memory_path = None
        PHASE = "evaluation"
        evaluated = runner.evaluate(config, memory_path=memory_path)
        stages[PHASE] = str(evaluated)
        access.write(JOB / "stages.json", stages)
        PHASE = "judge"
        judged = runner.judge(config, str(evaluated / "trajectories.jsonl"))
        stages[PHASE] = str(judged)
        access.write(JOB / "stages.json", stages)
        access.write(JOB / "completed.json", {"metrics": str(judged.with_name("metrics.json")),
                                               "unix_time": time.time()})
    except Exception as exc:
        access.write(JOB / "failed.json", {"phase": PHASE, "error_type": type(exc).__name__,
                    "traceback": traceback.format_exc(), "unix_time": time.time()})
        raise


def supervise():
    def run(job):
        folder = OUT / "jobs" / job
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / "worker.log").open("x") as log:
            child = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "worker", "--job", job],
                                     cwd=access.ROOT, stdout=log, stderr=subprocess.STDOUT)
            access.write(folder / "process.json", {"pid": child.pid})
            code = child.wait()
            access.write(folder / "exit.json", {"exit_code": code})
            return {"job": job, "exit_code": code}

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(run, JOBS))
    access.write(OUT / "supervisor-completed.json", {"jobs": results})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "worker", "supervise"))
    parser.add_argument("--job", choices=JOBS)
    args = parser.parse_args()
    os.environ["NO_PROXY"] = ",".join(filter(None, [os.environ.get("NO_PROXY", ""), "localhost", "127.0.0.1", "47.114.62.223"]))
    os.environ["no_proxy"] = os.environ["NO_PROXY"]
    if args.stage == "prepare":
        manifest = prepare()
        print(json.dumps({"jobs": manifest["scope"], "training_episodes": 400, "evaluation_episodes": 2400,
                          "agent_max_tokens": 4096, "judge_max_tokens": 1024, "upstream_unmodified": True}))
    elif args.stage == "worker":
        if not args.job:
            parser.error("worker requires --job")
        worker(args.job)
    else:
        supervise()


if __name__ == "__main__":
    main()
