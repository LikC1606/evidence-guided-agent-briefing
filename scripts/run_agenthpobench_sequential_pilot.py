"""Small runtime bridge from the EGAB adapter to AgentHPOBench task runners.

AgentHPOBench keeps the benchmark evaluator in one ``run_formal_*_agent.py``
module per task.  EGAB only needs a narrow interface around those modules:
load the task, expose its discrete search space and baseline, run one
evaluation, and (optionally) ask Codex for one legal action.  This file keeps
that benchmark-specific glue out of the controller itself.

The bridge intentionally does not clone repositories or install dependencies.
Those remain explicit setup steps in the benchmark checkout.  If the host has
no Conda installation, a tiny shell shim can be used for the AgentHPOBench
scripts that only use ``conda activate`` as an environment selector; set
``EGAB_AGENTHPOBENCH_CONDA_SHIM=0`` to disable that behaviour.
"""

from __future__ import annotations

import contextlib
import importlib.util
import json
import os
import shlex
import shutil
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Iterator


_TASK_IDS = (
    "llm_c_fineweb10b",
    "torch_conv_kan_cifar10",
    "open_r1_math500",
    "agent_lightning_room_selector",
    "uni2ts_lsf_etth1",
    "timesfm_etth1_long_horizon",
    "modernbert_mnli_accuracy",
    "cifar10_airbench94",
    "noisygl_cora_uniform30_gcn",
    "tabmini_molecular_biology_promoters_auc",
    "binary_diffusion_adult_rf",
    "xlstm_parity",
    "vbll_yacht_rmse",
    "tabm_california_rmse",
    "timexer_pjm_168_24_mse",
    "ablkit_hwf_reasoning_accuracy",
    "tunedgnn_cora_gcn_accuracy",
    "verl_grpo_gsm8k",
    "forest_diffusion_iris_f1fake",
    "var_imagenet256",
    "align_anything_ragen_bandit",
    "chronos_t5_tiny_monash_weather_wql",
    "hyperboliccv_cifar100_accuracy",
    "itransformer_ettm2_96_mse",
    "timemixer_ettm2_96_mse",
    "art_2048_win_rate",
    "open_r1_multimodal_mathvista_accuracy",
    "rankup_utkface_mae",
    "sparsetsf_ettm1_96_mse",
    "simple_rl_reason_qwen25_05b_math500",
)


LOWER_BETTER_TOKENS = ("loss", "mse", "rmse", "mae", "wape", "fid", "wql", "error", "perplexity")


def _is_lower_better_metric(metric: str) -> bool:
    words = "".join(ch if ch.isalnum() else " " for ch in metric.lower()).split()
    return any(token in words for token in LOWER_BETTER_TOKENS)


def _metadata(root: Path, task_id: str) -> dict[str, Any]:
    """Load one task's metadata and normalise metric/direction fields."""

    path = root / "tasks" / "main" / task_id / "baseline.json"
    payload: dict[str, Any] = {}
    if path.is_file():
        raw = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            payload = raw
    budget = payload.get("budget_protocol")
    if not isinstance(budget, dict):
        budget = {}
    metric = payload.get("metric") or budget.get("metric")
    baseline = payload.get("baseline")
    if not metric and isinstance(baseline, dict):
        metric = baseline.get("metric")
    if metric:
        payload["metric"] = str(metric)
    higher = payload.get("higher_is_better")
    if higher is None:
        higher = budget.get("higher_is_better")
    if higher is None and isinstance(baseline, dict):
        higher = baseline.get("higher_is_better")
    if higher is None and payload.get("direction") in {"higher_is_better", "lower_is_better"}:
        higher = payload["direction"] == "higher_is_better"
    if higher is None:
        # Undeclared: loss/error-style metric names are minimized.
        higher = not _is_lower_better_metric(str(metric or ""))
    payload["direction"] = "higher" if bool(higher) else "lower"
    payload.setdefault("id", task_id)
    return payload


def _build_tasks() -> dict[str, dict[str, Any]]:
    configured = Path(
        os.environ.get("EGAB_AGENTHPOBENCH_ROOT", "/workspace/external/agenthpobench")
    ).expanduser()
    return {task_id: _metadata(configured, task_id) for task_id in _TASK_IDS}


# The adapter uses this mapping before it has loaded a task module.  Keep the
# complete id list available even when the benchmark checkout is not at the
# default path; metadata is refreshed by ``load_task_module`` below.
TASKS = _build_tasks()


def _formal_script(root: Path, task_id: str) -> Path:
    task_dir = root / "tasks" / "main" / task_id
    candidates = sorted(task_dir.glob("run_formal_*_agent.py"))
    if not candidates:
        raise FileNotFoundError(
            f"AgentHPOBench formal runner not found for {task_id}: {task_dir}"
        )
    return candidates[0]


def _patch_module_paths(module: ModuleType, root: Path, task_id: str, output_dir: Path) -> None:
    """Redirect a formal task runner's relative paths into this run directory."""

    task_dir = root / "tasks" / "main" / task_id
    module.ROOT = root.resolve()
    module.FORMAL_DIR = task_dir.resolve()
    eval_candidates = sorted(task_dir.glob("eval_*.py"))
    if eval_candidates:
        module.EVAL_SCRIPT = eval_candidates[0].resolve()
    run_root = output_dir.resolve() / "benchmark_trials"
    run_root.mkdir(parents=True, exist_ok=True)
    module.OUT_DIR = run_root
    module.RESULT_ROOT = output_dir.resolve()
    module.RESULT_FILE = output_dir.resolve() / "summary.json"

    # Formal scripts use these task-specific dictionaries when they construct
    # fixed-budget evaluation commands.  Copy before changing so the module's
    # global state cannot leak into another adapter instance.
    if isinstance(getattr(module, "FIXED_BUDGET", None), dict):
        module.FIXED_BUDGET = dict(module.FIXED_BUDGET)
        for key in ("seed", "noise_seed"):
            if key in module.FIXED_BUDGET:
                module.FIXED_BUDGET[key] = int(getattr(module, "_EGAB_SEED", 0))
    if isinstance(getattr(module, "FIXED", None), dict):
        module.FIXED = dict(module.FIXED)
        if "seed" in module.FIXED:
            module.FIXED["seed"] = int(getattr(module, "_EGAB_SEED", 0))


@contextlib.contextmanager
def _run_environment(root: Path, output_dir: Path, seed: int) -> Iterator[None]:
    """Set per-run environment variables consumed by official evaluators."""

    names = (
        "AUTOREP_PROCESS_SEED",
        "AUTOREP_REPLICATE_SEED",
        "CONDA_ROOT",
        "FOREST_EVAL_PYTHON",
        "PATH",
        "BASH_ENV",
        "CUDA_VISIBLE_DEVICES",
        "EGAB_AGENTHPOBENCH_CPU_ONLY",
        "TIMEXER_CUDA_VISIBLE_DEVICES",
        "QWEN_CUDA_VISIBLE_DEVICES",
        "NOISYGL_CUDA_VISIBLE_DEVICES",
        "TABM_CUDA_VISIBLE_DEVICES",
        "VBLL_CUDA_VISIBLE_DEVICES",
    )
    previous = {name: os.environ.get(name) for name in names}
    os.environ["AUTOREP_PROCESS_SEED"] = str(seed)
    os.environ["AUTOREP_REPLICATE_SEED"] = str(seed)
    os.environ.setdefault("FOREST_EVAL_PYTHON", sys.executable)

    # A CPU-only launch is opt-in so legacy GPU-capable workflows retain their
    # existing behavior.  The task wrappers use different CUDA variable names
    # and several of them default to a visible device, so clear all of them in
    # one place before any evaluator subprocess is created.
    if os.environ.get("EGAB_AGENTHPOBENCH_CPU_ONLY", "0").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }:
        os.environ["EGAB_AGENTHPOBENCH_CPU_ONLY"] = "1"
        os.environ["CUDA_VISIBLE_DEVICES"] = ""
        for name in (
            "TIMEXER_CUDA_VISIBLE_DEVICES",
            "QWEN_CUDA_VISIBLE_DEVICES",
            "NOISYGL_CUDA_VISIBLE_DEVICES",
            "TABM_CUDA_VISIBLE_DEVICES",
            "VBLL_CUDA_VISIBLE_DEVICES",
        ):
            os.environ[name] = ""

    # The checked-in AgentHPOBench commands source conda.sh and then activate
    # an environment.  A shim lets a local venv execute the same scripts when
    # Conda is unavailable; it does not pretend that missing Python packages
    # are installed.
    if (
        os.environ.get("EGAB_AGENTHPOBENCH_CONDA_SHIM", "1") != "0"
        and shutil.which("conda") is None
    ):
        shim_root = output_dir.resolve() / "conda-shim"
        profile = shim_root / "etc" / "profile.d"
        profile.mkdir(parents=True, exist_ok=True)
        shim = profile / "conda.sh"
        if not shim.exists():
            shim.write_text(
                "conda() {\n"
                "  if [ \"$1\" = activate ]; then return 0; fi\n"
                "  return 0\n"
                "}\n",
                encoding="utf-8",
            )
        os.environ["CONDA_ROOT"] = str(shim_root)

    # The official shell snippets call ``python`` rather than ``python3``.
    # Some minimal containers expose only the latter, so provide a local
    # executable alias while preserving the caller's interpreter and PATH.
    python_bin = output_dir.resolve() / "python-shim" / "bin"
    python_bin.mkdir(parents=True, exist_ok=True)
    python_alias = python_bin / "python"
    if not python_alias.exists():
        # A symlink outside the venv makes CPython miss ``pyvenv.cfg`` and
        # fall back to system site-packages.  Use a tiny wrapper so the
        # venv launcher is invoked by its original path.
        python_alias.write_text(
            "#!/bin/sh\nexec "
            + shlex.quote(sys.executable)
            + " \"$@\"\n",
            encoding="utf-8",
        )
        python_alias.chmod(0o755)
    path_value = f"{python_bin}{os.pathsep}{os.environ.get('PATH', '')}"
    os.environ["PATH"] = path_value
    # Login shells may rebuild PATH from /etc/profile. BASH_ENV is read after
    # that step and restores the venv-backed shim for official evaluators.
    bash_env = output_dir.resolve() / "python-shim" / "bash_env.sh"
    bash_env.write_text(
        "PATH=" + shlex.quote(path_value) + ":$PATH\nexport PATH\n",
        encoding="utf-8",
    )
    os.environ["BASH_ENV"] = str(bash_env)

    try:
        yield
    finally:
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def load_task_module(
    benchmark_root: Path, task_id: str, output_dir: Path, seed: int
) -> ModuleType:
    """Import one official task runner and redirect its output paths."""

    root = Path(benchmark_root).expanduser().resolve()
    script = _formal_script(root, task_id)
    TASKS[task_id] = _metadata(root, task_id)
    module_name = f"_egab_agenthpobench_{task_id}_{int(seed)}"
    spec = importlib.util.spec_from_file_location(module_name, script)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load AgentHPOBench runner: {script}")
    module = importlib.util.module_from_spec(spec)
    module._EGAB_SEED = int(seed)
    # Most formal runners only import standard-library modules at import time;
    # retain the benchmark checkout on sys.path for task-local helper imports.
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    with _run_environment(root, Path(output_dir), int(seed)):
        spec.loader.exec_module(module)
    _patch_module_paths(module, root, task_id, Path(output_dir))
    return module


def task_search_space(task: dict[str, Any], module: ModuleType) -> dict[str, dict[str, list[Any]]]:
    """Return the runner's discrete intervention space in adapter format."""

    raw = getattr(module, "SEARCH_SPACE", None)
    if not isinstance(raw, dict):
        raw = task.get("budget_protocol", {}).get("search_space", {})
    result: dict[str, dict[str, list[Any]]] = {}
    for key, value in raw.items():
        choices = value.get("choices") if isinstance(value, dict) else value
        if not isinstance(choices, (list, tuple)) or not choices:
            continue
        result[str(key)] = {"choices": list(choices)}
    if not result:
        raise ValueError(f"no discrete search space found for {task.get('id')}")
    return result


def task_base_config(
    task: dict[str, Any], module: ModuleType, search_space: dict[str, dict[str, list[Any]]]
) -> dict[str, Any]:
    """Return the official runner baseline, clamped to the allowed choices."""

    raw = getattr(module, "BASE_CONFIG", None)
    if not isinstance(raw, dict):
        protocol = task.get("budget_protocol", {})
        raw = protocol.get("baseline_config") if isinstance(protocol, dict) else None
    if not isinstance(raw, dict):
        raw = {}
    result = dict(raw)
    for key, spec in search_space.items():
        choices = spec["choices"]
        if key not in result:
            result[key] = choices[0]
    clamp = getattr(module, "clamp_config", None)
    if callable(clamp):
        try:
            result = dict(clamp(result))
        except Exception:
            # Some older task runners use a clamp helper with extra globals;
            # the explicit values above remain a valid fallback.
            pass
    return result


def run_task_eval(
    task_id: str,
    module: ModuleType,
    label: str,
    trial_idx: int,
    config: dict[str, Any],
) -> dict[str, Any]:
    """Run one official evaluator and return its benchmark-native result."""

    runner = getattr(module, "run_eval", None)
    if not callable(runner):
        raise AttributeError(f"AgentHPOBench runner has no run_eval(): {task_id}")
    output_dir = Path(getattr(module, "OUT_DIR", Path.cwd()))
    seed = int(getattr(module, "_EGAB_SEED", 0))
    with _run_environment(Path(getattr(module, "ROOT", Path.cwd())), output_dir, seed):
        result = runner(label, int(trial_idx), dict(config))
    if not isinstance(result, dict) or not isinstance(result.get("metrics"), dict):
        raise ValueError(f"invalid evaluator result for {task_id}: expected metrics object")
    return result


def _codex_provider_class():
    # Import lazily: scripted benchmark smokes must not require Codex or its
    # optional runtime dependencies.
    try:
        from scripts.run_prior_yelp_autoresearch import CodexProposalProvider
    except ModuleNotFoundError:
        from run_prior_yelp_autoresearch import CodexProposalProvider
    return CodexProposalProvider


CodexProposalProvider = _codex_provider_class()
