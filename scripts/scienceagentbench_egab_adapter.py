"""ScienceAgentBench adapter for the minimal EGAB runner.

One round is one ScienceAgentBench self-debug step: the proposer returns a
complete program, the executor installs its imports and runs it in the
official base image, and the public score is how far it got:

  0 no usable program (empty or syntax error)
  1 dependency install failed
  2 runtime error or timeout
  3 ran but did not write the required output file
  4 ran and wrote the output file (quality threshold; the run stops)

The proposer sees only the task, dataset info, its own programs, and
execution feedback. Evaluation scripts, gold programs, and rubrics are never
mounted; the sealed official harness scores the submitted program afterwards
(``scripts/scienceagentbench/seal_eval.py``).
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any

SAB_ROOT = Path(os.environ.get("EGAB_SAB_ROOT", "/workspace/external/ScienceAgentBench"))
ANNOTATIONS = SAB_ROOT / "_download" / "verified.jsonl"
BASE_IMAGE = os.environ.get("EGAB_SAB_BASE_IMAGE", "sab.base.x86_64:latest")
BUILD_PROXY = os.environ.get("EGAB_BUILD_PROXY", "http://127.0.0.1:18080")
ACTION = "write_program"
QUALITY = 4.0
STAGE_NAMES = {0: "no_program", 1: "install_failed", 2: "runtime_error", 3: "no_output", 4: "ran_with_output"}
MAX_FEEDBACK_CHARS = 8000

# Official agent.py prompts, verbatim except the output channel: our provider
# returns a JSON object, so "wrap your program in a code block" becomes a
# `program` field.
SYSTEM_PROMPT = """You are an expert Python programming assistant that helps scientist users to write high-quality code to solve their tasks.
Given a user request, you are expected to write a complete program that accomplishes the requested task and save any outputs in the correct format.
Return the complete program in the `program` field of your JSON answer."""
SELF_DEBUG_PROMPT = """The user may execute your code and report any exceptions and error messages.
Please address the reported issues and respond with a fixed, complete program."""
FORMAT_PROMPT = """Please keep your response concise.
Please do not suggest a few line changes, incomplete program outline, or partial code that requires the user to modify.
Please do not use any interactive Python commands in your program, such as `!pip install numpy`, which will cause execution errors."""
REQUEST_PROMPT = "Here's the user request you need to work on:"
DATA_INFO_PROMPT = """You can access the dataset at `{dataset_path}`. Here is the directory structure of the dataset:
```
{dataset_folder_tree}
```
Here are some helpful previews for the dataset file(s):
{dataset_preview}"""
# Official error texts from agent.py.
MSG_EXTRACT = "There is a problem extracting packages used in the program. Please use packages that are easier to identify and install via pip."
MSG_INSTALL = "There is a problem resolving the requirements of packages used in the program. Please use packages that do not have conflicts."
MSG_TIMEOUT = "The program fails to finish execution within 900 seconds. Please try to reduce the execution time of your implementation."
MSG_NO_OUTPUT = "The program does not save its output correctly. Please check if the functions are executed and the output path is correct."

def load_tasks(path: Path = ANNOTATIONS) -> dict[int, dict[str, Any]]:
    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    return {int(row["instance_id"]): row for row in rows}


def dataset_path(task: dict[str, Any]) -> str:
    # Same construction as the official run_infer.py.
    return "benchmark/datasets/" + task["dataset_folder_tree"].split("\n")[0][4:]


def build_prior(task: dict[str, Any], max_items: int = 4, max_chars: int = 500) -> dict[str, Any] | None:
    """Turn the task's expert domain_knowledge into a frozen external prior.

    Sentences are packed into at most ``max_items`` items of ``max_chars``
    each, so the full annotation text is kept when it fits (the longest
    non-figure annotation is 1753 chars). Returns None without knowledge.
    """
    text = " ".join(str(task.get("domain_knowledge") or "").split())
    if not text:
        return None
    sentences = re.split(r"(?<=[.!?])\s+", text)
    items: list[str] = []
    for sentence in sentences:
        while len(sentence) > max_chars:
            items.append(sentence[:max_chars])
            sentence = sentence[max_chars:]
        if items and len(items[-1]) + 1 + len(sentence) <= max_chars:
            items[-1] = items[-1] + " " + sentence
        elif sentence:
            items.append(sentence)
    if len(items) > max_items:
        raise ValueError(f"domain_knowledge for task {task['instance_id']} does not fit {max_items} items")
    repo = str(task.get("github_name") or "").strip()
    source = f"https://github.com/{repo}" if repo else "https://github.com/OSU-NLP-Group/ScienceAgentBench"
    return {"guidance": items, "sources": [source]}


def import_stub(program: str) -> str:
    """Every import statement of ``program``, sorted; raises SyntaxError.

    pipreqs only reads imports, so building the dependency image from this
    stub installs the same packages as the full program while letting
    programs with the same imports share one cached image.
    """
    tree = ast.parse(program)
    lines = {
        ast.unparse(node)
        for node in ast.walk(tree)
        if isinstance(node, ast.Import) or (isinstance(node, ast.ImportFrom) and not node.level)
    }
    return "\n".join(sorted(lines)) + "\n"


def _tail(text: str, limit: int = MAX_FEEDBACK_CHARS) -> str:
    text = text or ""
    return text if len(text) <= limit else "..." + text[-limit:]

def _official_instance_dockerfile(pred_program: str) -> str:
    """The harness's per-task Dockerfile, minus the judge-credential ENV lines."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("sab_dockerfiles", SAB_ROOT / "evaluation" / "harness" / "dockerfiles.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    text = module.get_dockerfile_instance("linux/x86_64", BASE_IMAGE, pred_program)
    return "\n".join(line for line in text.splitlines() if not re.match(r"ENV (OPENAI|AZURE)_", line)) + "\n"


class DockerExecutor:
    """Install a program's imports and run it the way the official harness does.

    The dependency image is built with host networking through the local
    proxy (the default bridge fetches wheels at ~20 kB/s here). The program
    itself runs on the default bridge network with only benchmark/datasets
    mounted read-only and pred_results writable.
    """

    def __init__(self, work_root: Path, timeout_seconds: int = 900, build_timeout_seconds: int = 1800):
        self.work_root = Path(work_root)
        self.timeout_seconds = int(timeout_seconds)
        self.build_timeout_seconds = int(build_timeout_seconds)

    def _dependency_image(self, program_name: str, stub: str, build_dir: Path) -> tuple[str | None, str]:
        key = hashlib.sha256((BASE_IMAGE + "\n" + program_name + "\n" + stub).encode()).hexdigest()[:16]
        tag = f"egab.sab.deps.{key}:latest"
        if subprocess.run(["docker", "image", "inspect", tag], capture_output=True).returncode == 0:
            return tag, "cached"
        build_dir.mkdir(parents=True, exist_ok=True)
        (build_dir / program_name).write_text(stub, encoding="utf-8")
        (build_dir / "config_conda_env.py").write_bytes((SAB_ROOT / "config_conda_env.py").read_bytes())
        (build_dir / "Dockerfile").write_text(_official_instance_dockerfile(program_name), encoding="utf-8")
        args = ["docker", "build", "-q", "--network", "host", "-t", tag]
        for name in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"):
            args += ["--build-arg", f"{name}={BUILD_PROXY}"]
        try:
            result = subprocess.run(args + [str(build_dir)], capture_output=True, text=True, timeout=self.build_timeout_seconds)
        except subprocess.TimeoutExpired:
            return None, "dependency install timed out"
        (build_dir / "build.log").write_text(result.stdout + result.stderr, encoding="utf-8")
        return (tag, "built") if result.returncode == 0 else (None, result.stderr)

    def run(self, task: dict[str, Any], program: str, round_dir: Path) -> dict[str, Any]:
        program_name = "pred_" + task["gold_program_name"]
        round_dir = Path(round_dir)
        round_dir.mkdir(parents=True, exist_ok=True)
        if not program.strip():
            return {"stage": 0, "feedback": MSG_EXTRACT}
        try:
            stub = import_stub(program)
        except SyntaxError as error:
            return {"stage": 0, "feedback": f"{MSG_EXTRACT}\nSyntaxError: {error}"}
        image, build_note = self._dependency_image(program_name, stub, round_dir / "deps_build")
        if image is None:
            return {"stage": 1, "feedback": MSG_INSTALL + "\n" + _tail(build_note, 2000), "deps": "failed"}
        code_dir = round_dir / "program_to_eval"
        code_dir.mkdir(exist_ok=True)
        (code_dir / program_name).write_text(program, encoding="utf-8")
        results = round_dir / "pred_results"
        results.mkdir(exist_ok=True)
        module = "program_to_eval." + program_name[:-3]
        command = [
            "docker", "run", "--rm", "-w", "/testbed",
            "-v", f"{SAB_ROOT / 'benchmark' / 'datasets'}:/testbed/benchmark/datasets:ro",
            "-v", f"{code_dir}:/testbed/program_to_eval:ro",
            "-v", f"{results}:/testbed/pred_results",
            image, "timeout", str(self.timeout_seconds), "/opt/miniconda3/bin/python", "-m", module,
        ]
        try:
            proc = subprocess.run(command, capture_output=True, text=True, timeout=self.timeout_seconds + 120)
            code, stderr = proc.returncode, proc.stderr
        except subprocess.TimeoutExpired:
            code, stderr = 124, ""
        finally:
            # Files written by the container are root-owned; give them back.
            subprocess.run(["docker", "run", "--rm", "-v", f"{results}:/r", BASE_IMAGE, "chown", "-R",
                            f"{os.getuid()}:{os.getgid()}", "/r"], capture_output=True)
        (round_dir / "stderr.log").write_text(stderr or "", encoding="utf-8")
        if code == 124:
            return {"stage": 2, "feedback": MSG_TIMEOUT, "deps": build_note}
        if code != 0:
            return {"stage": 2, "feedback": _tail(stderr), "deps": build_note}
        if not (round_dir / task["output_fname"]).exists():
            return {"stage": 3, "feedback": MSG_NO_OUTPUT, "deps": build_note}
        return {"stage": 4, "feedback": "The program ran and saved its output.", "deps": build_note}

def proposal_schema() -> dict[str, Any]:
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "additionalProperties": False,
        "required": ["next_action", "reason", "program", "prior_used", "guidance_refs"],
        "properties": {
            "next_action": {"type": "string", "enum": [ACTION]},
            "reason": {"type": "string", "minLength": 1},
            "program": {"type": "string"},
            "prior_used": {"type": ["boolean", "null"]},
            "guidance_refs": {"type": ["array", "null"], "items": {"type": "integer"}},
        },
    }


def _scripted_program(task: dict[str, Any], attempt: int) -> str:
    """Deterministic smoke programs: a runtime error, then a placeholder output.

    They exercise install, run, feedback, and stop; the placeholder is not a
    solution and scores 0 in the sealed evaluation.
    """
    if attempt == 0:
        return "import pandas as pd\n\nraise RuntimeError('scripted first attempt')\n"
    out = task["output_fname"]
    return (
        "import os\nimport pandas as pd\n\n"
        f"os.makedirs(os.path.dirname({out!r}), exist_ok=True)\n"
        f"with open({out!r}, 'w') as handle:\n    handle.write('placeholder\\n')\n"
    )


class ScienceAgentBenchAdapter:
    def __init__(self, task_id: str, seed: int, arm: str, output_dir: Path, run_spec: dict[str, Any]):
        self.task_id, self.seed, self.arm = str(task_id), int(seed), arm
        self.output_dir = Path(output_dir)
        self.run_spec = run_spec
        self.task = load_tasks(Path(run_spec.get("annotations", ANNOTATIONS)))[int(task_id)]
        self.direction = "higher"
        # Direct-Knowledge puts the raw annotation in the prompt, as the
        # official use_knowledge flag does; EGAB gets it as external_prior.
        self.use_knowledge = bool(run_spec.get("use_knowledge", False))
        self.executor = DockerExecutor(self.output_dir / "rounds", int(run_spec.get("exec_timeout_seconds", 900)))
        self.system_message = (
            SYSTEM_PROMPT + "\n\n" + SELF_DEBUG_PROMPT + "\n\n" + FORMAT_PROMPT + "\n\n" + REQUEST_PROMPT
            + "\n" + self.task["task_inst"]
            + ("\n" + str(self.task["domain_knowledge"]) if self.use_knowledge else "")
            + "\n" + DATA_INFO_PROMPT.format(
                dataset_path=dataset_path(self.task),
                dataset_folder_tree=self.task["dataset_folder_tree"],
                dataset_preview=self.task["dataset_preview"],
            )
        )
        self.programs: dict[str, str] = {}
        self.last: dict[str, Any] | None = None
        self.incumbent: dict[str, Any] | None = None
        self.attempts: list[dict[str, Any]] = []
        self._pending: str | None = None
        self._step = 0
        self.provider_kind = str(run_spec.get("provider", "scripted"))
        self.provider = None
        self.schema_path = self.output_dir / "action_schema.json"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.schema_path.write_text(json.dumps(proposal_schema(), indent=2) + "\n", encoding="utf-8")
        if self.provider_kind == "codex":
            try:
                from scripts.run_prior_yelp_autoresearch import CodexProposalProvider
            except ModuleNotFoundError:
                from run_prior_yelp_autoresearch import CodexProposalProvider
            self.provider = CodexProposalProvider(
                codex_bin=str(run_spec.get("codex_bin", "codex")),
                model=str(run_spec.get("model", "deepseek")),
                reasoning_effort=str(run_spec.get("reasoning_effort", "medium")),
                timeout_seconds=int(run_spec.get("timeout_seconds", 300)),
                schema_path=self.schema_path,
            )
        elif self.provider_kind != "scripted":
            raise ValueError("provider must be 'scripted' or 'codex'")

    def _locked_propose(self, prompt: str, step_dir: Path):
        """Call the provider, holding ``llm_lock`` if set.

        Parallel shards share one lock so at most one model call is in flight:
        the account's concurrency limit is about one request, while program
        builds and runs still overlap across shards.
        """
        lock_path = self.run_spec.get("llm_lock")
        if not lock_path:
            return self.provider.propose(prompt, step_dir)
        import fcntl

        with open(lock_path, "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                return self.provider.propose(prompt, step_dir)
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)

    # --- controller protocol -------------------------------------------------
    def valid_actions(self) -> dict[str, float]:
        return {ACTION: 1.0}

    def initial_result(self) -> dict[str, Any]:
        return {"score": 0.0, "candidate": {"program_sha": None, "stage": 0}, "feedback": "no program yet"}

    def is_action_applicable(self, action: str) -> bool:
        return action == ACTION

    def _ask(self, prompt: str, revise_from: dict[str, Any] | None, request: dict[str, Any], prefix: str) -> dict[str, Any]:
        if self.provider_kind == "scripted":
            program = _scripted_program(self.task, len(self.attempts))
            payload = {"next_action": ACTION, "reason": "scripted smoke program", "program": program}
        else:
            step_dir = self.output_dir / "agent_steps" / f"{prefix}-{self._step + 1:02d}"
            attempt = 1
            while step_dir.exists():
                attempt += 1
                step_dir = self.output_dir / "agent_steps" / f"{prefix}-{self._step + 1:02d}-retry{attempt}"
            step_dir.mkdir(parents=True)
            (step_dir / "agent_visible_request.json").write_text(json.dumps(request, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            result = self._locked_propose(prompt, step_dir)
            if result.error or not result.payload or not isinstance(result.payload.get("program"), str):
                return {"_stop": "proposal_error"}
            payload = result.payload
        program = payload["program"]
        if revise_from is not None and program == self.programs.get(revise_from["program_sha"]):
            # Official early stop: debugging returned the same program.
            return {"_stop": "program_unchanged"}
        self._pending = program
        proposal = {"next_action": ACTION, "reason": str(payload.get("reason") or "")}
        if isinstance(payload.get("prior_used"), bool):
            proposal["prior_used"] = payload["prior_used"]
        if isinstance(payload.get("guidance_refs"), list):
            proposal["guidance_refs"] = payload["guidance_refs"]
        return proposal

    def propose_base(self, summary, actions):
        """Native self-debug: revise the last program with its full error, as agent.py does."""
        prompt = self.system_message
        if self.last is not None:
            prompt += (
                "\n\nYour previous program:\n```python\n" + self.programs[self.last["program_sha"]] + "\n```\n\n"
                "Execution feedback:\n" + self.last["feedback"] + "\n\nRespond with a fixed, complete program."
            )
        prompt += "\n\nSet prior_used and guidance_refs to null."
        return self._ask(prompt, self.last, {"native_self_debug": True, "revise_last": self.last is not None}, "base-step")

    def propose(self, summary, actions):
        """EGAB: revise the incumbent, with the three-event window and the prior."""
        window = [
            {
                "round": event.get("round"),
                "stage": event.get("score"),
                "evidence_status": event.get("evidence_status"),
                "feedback": event.get("feedback"),
                "proposal_reason": event.get("proposal_reason"),
                "incumbent_event": event.get("incumbent_event", False),
                **({"guidance_refs": event["guidance_refs"]} if event.get("guidance_refs") else {}),
            }
            for event in summary.get("recent_history") or []
        ]
        request: dict[str, Any] = {
            "stages": STAGE_NAMES,
            "quality_stage": int(QUALITY),
            "budget_remaining": summary.get("budget_remaining"),
            "recent_history": window,
        }
        for field in ("external_prior", "prior_status"):
            if summary.get(field):
                request[field] = summary[field]
        rules = (
            "\n\nEvidence-guided planning. Each attempt is scored by how far it got: "
            + ", ".join(f"{k} {v}" for k, v in STAGE_NAMES.items())
            + ". recent_history is the controller's window of attempts; the entry with incumbent_event=true "
            "produced the incumbent program below, which is the furthest-progressing program so far. "
            "Revise the incumbent so it reaches the next stage; a later attempt that got less far does not replace it. "
        )
        if "external_prior" in request or "prior_status" in request:
            rules += (
                "external_prior is expert guidance for this task; it is advisory, and public execution "
                "feedback overrides it. prior_status settles each item as untested, supported, "
                "inconclusive, contradicted, or withdrawn; do not keep following a contradicted or withdrawn "
                "item. Set guidance_refs to the guidance_index values your program follows (or null) and "
                "prior_used accordingly. "
            )
        else:
            rules += "Set prior_used to false and guidance_refs to null. "
        prompt = self.system_message + rules + "\n\n" + json.dumps(request, indent=2, ensure_ascii=False, sort_keys=True)
        if self.incumbent is not None:
            prompt += (
                "\n\nIncumbent program (stage " + str(self.incumbent["stage"]) + "):\n```python\n"
                + self.programs[self.incumbent["program_sha"]] + "\n```\n\nIts execution feedback:\n" + self.incumbent["feedback"]
            )
        return self._ask(prompt, self.incumbent, request, "step")

    def execute(self, action: str, cost: float) -> dict[str, Any]:
        if action != ACTION:
            raise ValueError(f"unknown action: {action}")
        program = self._pending
        self._pending = None
        if program is None:
            # Fixed-order fallback after repeated proposal failures: rerun the last program.
            program = self.programs.get(self.last["program_sha"], "") if self.last else ""
        self._step += 1
        result = self.executor.run(self.task, program, self.output_dir / "rounds" / f"round-{self._step:02d}")
        digest = hashlib.sha256(program.encode()).hexdigest()[:16]
        self.programs[digest] = program
        attempt = {"round": self._step, "program_sha": digest, "stage": int(result["stage"]), "feedback": result["feedback"]}
        self.attempts.append({**attempt, "deps": result.get("deps")})
        self.last = attempt
        # Strictly further only, matching the controller's zero-margin improvement.
        if self.incumbent is None or attempt["stage"] > self.incumbent["stage"]:
            self.incumbent = attempt
        (self.output_dir / "submission_last.py").write_text(program, encoding="utf-8")
        (self.output_dir / "submission_best.py").write_text(self.programs[self.incumbent["program_sha"]], encoding="utf-8")
        short = f"stage {attempt['stage']} {STAGE_NAMES[attempt['stage']]}: " + _tail(result["feedback"], 600)
        return {
            "action": action,
            "cost": cost,
            "score": float(attempt["stage"]),
            "candidate": {"program_sha": digest, "stage": attempt["stage"]},
            "active_candidate": {"program_sha": self.incumbent["program_sha"], "stage": self.incumbent["stage"]},
            "active_score": float(self.incumbent["stage"]),
            "feedback": short,
        }

    def run_metadata(self) -> dict[str, Any]:
        return {
            "sab": {
                "instance_id": int(self.task_id),
                "use_knowledge": self.use_knowledge,
                "stages": [a["stage"] for a in self.attempts],
                "final_stage_last": self.last["stage"] if self.last else 0,
                "final_stage_best": self.incumbent["stage"] if self.incumbent else 0,
                "gold_program_name": self.task["gold_program_name"],
            }
        }


def create_adapter(task_id, seed, arm, output_dir, run_spec):
    return ScienceAgentBenchAdapter(task_id, seed, arm, output_dir, run_spec)
