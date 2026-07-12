#!/usr/bin/env python3

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "egab.py"
POLICY_READ_HINT = "If `policy_ir.json` is mounted, read `policy_ir.json` after the primary brief before editing."


def write_fake_mlagentbench_repo(repo_root: Path) -> None:
    package = repo_root / "MLAgentBench"
    package.mkdir(parents=True)
    (package / "runner.py").write_text(
        '''"""
This file is the entry point for MLAgentBench.
"""

import argparse
import sys
from MLAgentBench import LLM
from MLAgentBench.environment import Environment
from MLAgentBench.agents.agent import Agent, SimpleActionAgent, ReasoningActionAgent
from MLAgentBench.agents.agent_research import ResearchAgent
from MLAgentBench.agents.agent_langchain import LangChainAgent
try:
    from MLAgentBench.agents.agent_autogpt  import AutoGPTAgent
except:
    print("Failed to import AutoGPTAgent; Make sure you have installed the autogpt dependencies if you want to use it.")


def run(agent_cls, args):
    with Environment(args) as env:

        print("=====================================")
        research_problem, benchmark_folder_name = env.get_task_description()
        print("Benchmark folder name: ", benchmark_folder_name)
        print("Research problem: ", research_problem)
        print("Lower level actions enabled: ", [action.name for action in env.low_level_actions])
        print("High level actions enabled: ", [action.name for action in env.high_level_actions])
        print("Read only files: ", env.read_only_files, file=sys.stderr)
        print("=====================================")

        agent = agent_cls(args, env)
        final_message = agent.run(env)
        print("=====================================")
        print("Final message: ", final_message)

    env.save("final")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--task", type=str, default="debug", help="task name")
    parser.add_argument("--log-dir", type=str, default="./logs", help="log dir")
    parser.add_argument("--work-dir", type=str, default="./workspace", help="work dir")

    # general agent configs
    parser.add_argument("--agent-type", type=str, default="ResearchAgent", help="agent type")

    args = parser.parse_args()
    run(getattr(sys.modules[__name__], args.agent_type), args)
''',
        encoding="utf-8",
    )
    (package / "LLM.py").write_text(
        '''""" This file contains the code for calling all LLM APIs. """

import os
from functools import partial
import tiktoken

try:
    import openai
    openai.organization, openai.api_key  =  open("openai_api_key.txt").read().strip().split(":")
    os.environ["OPENAI" + "_API_KEY"] = openai.api_key
except Exception as e:
    print(e)
    print("Could not load OpenAI API key openai_api_key.txt.")


def log_to_file(log_file, prompt, completion, model, max_tokens_to_sample):
    with open(log_file, "a") as f:
        f.write(completion)


def complete_text_openai(prompt, stop_sequences=[], model="gpt-3.5-turbo", max_tokens_to_sample=500, temperature=0.2, log_file=None, **kwargs):
    """ Call the OpenAI API to complete a prompt."""
    response = openai.ChatCompletion.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=temperature,
        max_tokens=max_tokens_to_sample,
        stop=stop_sequences,
    )
    completion = response["choices"][0]["message"]["content"]
    if log_file is not None:
        log_to_file(log_file, prompt, completion, model, max_tokens_to_sample)
    return completion


def complete_text(prompt, log_file, model, **kwargs):
    return complete_text_openai(prompt, log_file=log_file, model=model, **kwargs)
''',
        encoding="utf-8",
    )


def run_patch(repo_root: Path, *extra_args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI), "patch-mlagentbench", "--repo-root", str(repo_root), *extra_args],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def test_patch_mlagentbench_applies_runner_and_openai_adapters_idempotently(tmp_path: Path) -> None:
    repo_root = tmp_path / "MLAgentBench"
    write_fake_mlagentbench_repo(repo_root)

    completed = run_patch(repo_root)

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["status"] == "ok"
    assert payload["repo_root"] == str(repo_root.resolve())
    assert sorted(payload["patched_files"]) == ["MLAgentBench/LLM.py", "MLAgentBench/runner.py"]

    runner_text = (repo_root / "MLAgentBench" / "runner.py").read_text(encoding="utf-8")
    assert 'parser.add_argument("--egab-mount-dir"' in runner_text
    assert "def mount_egab_artifacts(args, env):" in runner_text
    assert "def inject_egab_prompt_hint(env, mounted_files):" in runner_text
    assert "Your next action must be `Read File`" in runner_text
    assert POLICY_READ_HINT in runner_text
    assert "LangChainAgent = None" in runner_text

    llm_text = (repo_root / "MLAgentBench" / "LLM.py").read_text(encoding="utf-8")
    assert "def load_codex_openai_config():" in llm_text
    assert "def load_openai_api_key():" in llm_text
    assert "auth" + ".json" in llm_text
    assert "client.responses.create" in llm_text
    assert "client.chat.completions.create" in llm_text

    second = run_patch(repo_root)

    assert second.returncode == 0, second.stderr
    second_payload = json.loads(second.stdout)
    assert second_payload["status"] == "ok"
    assert second_payload["patched_files"] == []
    assert runner_text.count("def mount_egab_artifacts(args, env):") == 1
    assert llm_text.count("def load_openai_api_key():") == 1


def test_patch_mlagentbench_check_only_reports_missing_patch_without_writing(tmp_path: Path) -> None:
    repo_root = tmp_path / "MLAgentBench"
    write_fake_mlagentbench_repo(repo_root)

    completed = run_patch(repo_root, "--check-only")

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["status"] == "failed"
    assert payload["mode"] == "check-only"
    assert any("MLAgentBench/runner.py" in finding for finding in payload["findings"])
    assert "--egab-mount-dir" not in (repo_root / "MLAgentBench" / "runner.py").read_text(encoding="utf-8")

    patched = run_patch(repo_root)
    assert patched.returncode == 0, patched.stderr

    checked = run_patch(repo_root, "--check-only")
    assert checked.returncode == 0, checked.stderr
    checked_payload = json.loads(checked.stdout)
    assert checked_payload["status"] == "ok"
    assert checked_payload["patched_files"] == []


def test_patch_mlagentbench_upgrades_existing_runner_prompt_to_policy_read_hint(tmp_path: Path) -> None:
    repo_root = tmp_path / "MLAgentBench"
    write_fake_mlagentbench_repo(repo_root)
    initial = run_patch(repo_root)
    assert initial.returncode == 0, initial.stderr
    runner_path = repo_root / "MLAgentBench" / "runner.py"
    runner_path.write_text(runner_path.read_text(encoding="utf-8").replace(POLICY_READ_HINT, ""), encoding="utf-8")

    checked = run_patch(repo_root, "--check-only")
    assert checked.returncode == 1
    assert POLICY_READ_HINT not in runner_path.read_text(encoding="utf-8")

    upgraded = run_patch(repo_root)

    assert upgraded.returncode == 0, upgraded.stderr
    payload = json.loads(upgraded.stdout)
    assert payload["status"] == "ok"
    assert payload["patched_files"] == ["MLAgentBench/runner.py"]
    assert POLICY_READ_HINT in runner_path.read_text(encoding="utf-8")
