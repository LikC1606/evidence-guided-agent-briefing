#!/usr/bin/env python3
"""Patch ScienceAgentBench with a CodexEngine (codex exec --json) backend.

ScienceAgentBench's `agent.py` -> `engine.base_engine.LLMEngine` picks OpenAI or
Bedrock by engine name. This patch adds a `codex - <model>` route so EGAB can drive
SciBench tasks through the local `codex` CLI (e.g. glm-flash) with no OpenAI/Bedrock
key, then wires the four-arm knowledge-injection driver on top.

Artifacts are gitignored (`artifacts/`), so this script is the tracked, reproducible
way to (re)build the integration onto a fresh clone of ScienceAgentBench.

Usage:
  python scripts/patch_scienceagentbench_for_egab.py \
      --sciencebench <path/to/ScienceAgentBench>
"""

from __future__ import annotations

import argparse
from pathlib import Path

CODEX_ENGINE_SRC = '''"""CodexEngine: route LLM calls through `codex exec` (codex-cli) instead of OpenAI/Bedrock.

This lets ScienceAgentBench run on any backend codex can reach (here glm-flash)
without requiring an OpenAI or Bedrock API key. It satisfies the same interface
as OpenAIEngine.respond(): returns (text, prompt_tokens, completion_tokens).
"""

import json
import os
import shutil
import subprocess


class CodexEngine:
    """SciBench engine backed by the local `codex` CLI (codex exec --json)."""

    def __init__(self, llm_engine_name, model=None, timeout=600, workdir=None):
        self.llm_engine_name = llm_engine_name
        self.model = model or "glm-flash"
        self.timeout = timeout
        self.workdir = workdir or os.getcwd()
        if shutil.which("codex") is None:
            raise RuntimeError("codex CLI not found on PATH; cannot use CodexEngine")

    def respond(self, user_input, temperature, top_p):
        """Returns (text, prompt_tokens, completion_tokens)."""
        prompt = _flatten_msgs(user_input)
        out, err = _run_codex(self.model, prompt, self.workdir, self.timeout)
        if not out:
            raise RuntimeError("codex exec returned no output: %s" % (err or "TIMEOUT"))
        return _parse_jsonl(out, err)


def _flatten_msgs(msgs):
    parts = []
    for m in msgs:
        content = m.get("content", "")
        if isinstance(content, list):
            content = "".join(c.get("text", "") for c in content if isinstance(c, dict))
        parts.append(f"[{m.get('role', 'user')}]\\n{content}")
    return "\\n\\n".join(parts)


def _run_codex(model, prompt, workdir, timeout):
    codex = shutil.which("codex")
    if codex is None:
        raise RuntimeError("codex CLI not found on PATH")
    env = dict(os.environ)
    cmd = [codex, "exec", "--json", "--model", model, "--skip-git-repo-check"]
    try:
        proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True,
                              cwd=workdir, env=env, timeout=timeout)
        return proc.stdout, proc.stderr
    except subprocess.TimeoutExpired:
        return "", "TIMEOUT"


def _parse_jsonl(out, err=""):
    text = ""
    ptok = ctok = 0
    for line in out.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "item.completed":
            item = ev.get("item", {})
            if item.get("type") == "agent_message":
                text = item.get("text", "") or text
        elif ev.get("type") == "turn.completed":
            usage = ev.get("usage", {}) or {}
            ptok = int(usage.get("input_tokens", 0) or 0)
            ctok = int(usage.get("output_tokens", 0) or 0)
    if not text:
        raise RuntimeError("no agent_message found in codex output: %s" % (err or out[:500]))
    return text, ptok, ctok
'''

BASE_ENGINE_PATCH = '''class LLMEngine():
    def __init__(self, llm_engine_name):
        self.llm_engine_name = llm_engine_name
        self.engine = None
        if llm_engine_name.startswith("gpt") or llm_engine_name.startswith("o1"):
            from engine.openai_engine import OpenaiEngine
            self.engine = OpenaiEngine(llm_engine_name)
        elif llm_engine_name.startswith("codex"):
            from engine.codex_engine import CodexEngine
            model = llm_engine_name[len("codex-"):] if llm_engine_name.startswith("codex-") else None
            self.engine = CodexEngine(llm_engine_name, model=model)
        else:
            from engine.bedrock_engine import BedrockEngine
            self.engine = BedrockEngine(llm_engine_name)

    def respond(self, user_input, temperature, top_p):
        return self.engine.respond(user_input, temperature, top_p)
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sciencebench", required=True, type=Path)
    args = ap.parse_args()

    root: Path = args.sciencebench.resolve()
    engine_dir = root / "engine"
    if not engine_dir.exists():
        raise SystemExit("engine/ not found; is this a ScienceAgentBench clone? " + str(root))

    (engine_dir / "codex_engine.py").write_text(CODEX_ENGINE_SRC)
    (engine_dir / "base_engine.py").write_text(BASE_ENGINE_PATCH)
    print("Patched ScienceAgentBench at %s (codex_engine.py + base_engine.py)" % root)


if __name__ == "__main__":
    main()
