#!/usr/bin/env python3
"""Run a leakage-isolated three-arm autoresearch search on hardened Yelp."""

from __future__ import annotations

import argparse
import ast
import hashlib
import itertools
import json
import math
import os
import platform
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

try:
    from scripts.audit_prior_workspace import audit_workspace
    from scripts.prior_protocol import (
        read_json,
        sha256_file,
        sha256_payload,
        validate_bundle,
        validate_free_text_manifest,
        validate_manifest,
        validate_native_manifest,
        validate_source_snapshots,
        write_json,
    )
    from scripts.yelp_autoresearch_trace import (
        RUBRIC_HASH,
        annotate_action,
        build_process_ledger,
    )
except ModuleNotFoundError:
    from audit_prior_workspace import audit_workspace
    from prior_protocol import (
        read_json,
        sha256_file,
        sha256_payload,
        validate_bundle,
        validate_free_text_manifest,
        validate_manifest,
        validate_native_manifest,
        validate_source_snapshots,
        write_json,
    )
    from yelp_autoresearch_trace import (
        RUBRIC_HASH,
        annotate_action,
        build_process_ledger,
    )


ROOT = Path(__file__).resolve().parents[1]
SEARCH_VERSION = "egab.yelp_autoresearch_search.v3"
ROUND_VERSION = "egab.yelp_autoresearch_round.v3"
LEGACY_SEARCH_VERSION = "egab.yelp_autoresearch_search.v2"
ARMS = ("NATIVE", "FREE_TEXT", "STRUCTURED_PRIOR")
ARM_ORDER_BLOCK = tuple(itertools.permutations(ARMS))
CONTROLLED_DIMENSION_CARDS = {
    "nb_log_count_ratio": "Y001",
    "classifier": "Y002",
    "character_channel": "Y003",
    "word_vectorizer": "Y004",
}
COMPOSITION_DIMENSION = "composition"
DEFAULT_TASK_ROOT = (
    ROOT
    / "artifacts"
    / "prior-confirmatory-candidates"
    / "yelp-review-full-hardened-v3"
)
DEFAULT_TASK_WORKSPACE = DEFAULT_TASK_ROOT / "agent_workspace"
DEFAULT_CALIBRATION_BUNDLE = DEFAULT_TASK_ROOT / "calibration_bundle"
DEFAULT_PRIOR_ROOT = (
    ROOT / "assets" / "confirmatory_tasks" / "yelp-review-full" / "prior_v1"
)
DEFAULT_OUTPUT_ROOT = ROOT / "artifacts" / "yelp-autoresearch-pilot-v3"
DEFAULT_SCHEMA = ROOT / "schemas" / "autoresearch_train_proposal.schema.json"
DEFAULT_TRACE_SCHEMA = ROOT / "schemas" / "yelp_autoresearch_process_trace.schema.json"
DEFAULT_PREREGISTRATION = ROOT / "history" / "docs" / "yelp-autoresearch-v3-preregistration.md"
PROVIDER_SCHEMA_OMITTED_KEYWORDS = frozenset({"allOf", "uniqueItems"})

MUTABLE_ROOT_FILES = {
    "train.py",
    "calibration_predictions.jsonl",
    "submission.jsonl",
}
IGNORED_PARTS = {"__pycache__", ".pytest_cache"}
ALLOWED_IMPORT_ROOTS = {
    "__future__",
    "collections",
    "dataclasses",
    "functools",
    "itertools",
    "json",
    "math",
    "numpy",
    "pathlib",
    "re",
    "scipy",
    "sklearn",
    "statistics",
    "time",
    "typing",
    "warnings",
}
FORBIDDEN_CALLS = {
    "breakpoint",
    "compile",
    "eval",
    "exec",
    "globals",
    "input",
    "locals",
    "vars",
    "__import__",
}
FORBIDDEN_TEXT = {
    "../": "parent-directory traversal",
    "..\\": "parent-directory traversal",
    "/etc/": "system path",
    "/home/": "external home path",
    "/proc/": "process path",
    "/workspace": "host workspace path",
    "evaluation_labels": "verifier-only label name",
    "replication_reserve": "verifier-only reserve name",
    "source_index": "upstream identity field",
    "verifier_bundle": "verifier-only directory name",
    "http://": "network locator",
    "https://": "network locator",
}
CODEX_DISABLED_FEATURES = (
    "apps",
    "browser_use",
    "browser_use_external",
    "code_mode_host",
    "computer_use",
    "image_generation",
    "multi_agent",
    "shell_tool",
    "skill_search",
    "unified_exec",
    "workspace_dependencies",
)
CODEX_AUTH_FILENAME = "auth" + ".json"


def fail(message: str) -> int:
    print(json.dumps({"status": "failed", "errors": [message]}, sort_keys=True))
    return 1


def atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    write_json(temporary, payload)
    temporary.replace(path)


def sha256_text(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def parse_json_line(text: str) -> dict[str, Any]:
    for line in reversed(text.splitlines()):
        if not line.strip():
            continue
        payload = json.loads(line)
        if not isinstance(payload, dict):
            raise ValueError("last JSON line is not an object")
        return payload
    raise ValueError("command emitted no JSON object")


def arm_order(repeat_index: int) -> list[str]:
    if repeat_index < 1:
        raise ValueError("repeat_index must be positive")
    return list(ARM_ORDER_BLOCK[(repeat_index - 1) % len(ARM_ORDER_BLOCK)])


def order_balance_report(repeats: int) -> dict[str, Any]:
    orders = [arm_order(index) for index in range(1, repeats + 1)]
    pair_counts: dict[str, dict[str, int]] = {}
    for left, right in itertools.combinations(ARMS, 2):
        left_first = sum(order.index(left) < order.index(right) for order in orders)
        pair_counts[f"{left}|{right}"] = {
            f"{left}_before_{right}": left_first,
            f"{right}_before_{left}": repeats - left_first,
        }
    position_counts = {
        arm: [sum(order[position] == arm for order in orders) for position in range(3)]
        for arm in ARMS
    }
    return {
        "permutation_block_size": len(ARM_ORDER_BLOCK),
        "complete_permutation_blocks": repeats // len(ARM_ORDER_BLOCK),
        "remainder_repeats": repeats % len(ARM_ORDER_BLOCK),
        "fully_pairwise_balanced": repeats % len(ARM_ORDER_BLOCK) == 0,
        "pairwise_precedence_counts": pair_counts,
        "position_counts": position_counts,
    }


def selected_cpus(count: int) -> list[int]:
    if count < 1:
        raise ValueError("thread count must be positive")
    available = sorted(os.sched_getaffinity(0))
    if not available:
        raise ValueError("no CPUs are available to the runner")
    return available[: min(count, len(available))]


def runtime_versions() -> dict[str, str]:
    import numpy
    import scipy
    import sklearn

    return {
        "python_implementation": platform.python_implementation(),
        "python_version": platform.python_version(),
        "numpy_version": numpy.__version__,
        "scipy_version": scipy.__version__,
        "scikit_learn_version": sklearn.__version__,
    }


def validate_train_source(source: str) -> list[str]:
    errors: list[str] = []
    encoded = source.encode("utf-8")
    if len(encoded) > 120_000:
        errors.append("train.py exceeds 120000 UTF-8 bytes")
    if "\x00" in source:
        errors.append("train.py contains a NUL byte")
    lowered = source.lower()
    for marker, description in FORBIDDEN_TEXT.items():
        if marker in lowered:
            errors.append(f"train.py contains forbidden {description}: {marker}")
    try:
        tree = ast.parse(source, filename="train.py")
    except SyntaxError as exc:
        errors.append(f"train.py syntax error: {exc.msg} at line {exc.lineno}")
        return sorted(set(errors))
    try:
        compile(tree, "train.py", "exec")
    except (SyntaxError, ValueError) as exc:
        errors.append(f"train.py cannot compile: {exc}")
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots = [alias.name.split(".", 1)[0] for alias in node.names]
            for root in roots:
                if root not in ALLOWED_IMPORT_ROOTS:
                    errors.append(f"forbidden import: {root}")
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                errors.append("relative imports are forbidden")
            root = (node.module or "").split(".", 1)[0]
            if root not in ALLOWED_IMPORT_ROOTS:
                errors.append(f"forbidden import: {root or '<empty>'}")
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_CALLS:
                errors.append(f"forbidden dynamic call: {node.func.id}")
            if isinstance(node.func, ast.Attribute) and node.func.attr in {
                "connect",
                "download",
                "request",
                "system",
                "urlopen",
            }:
                errors.append(f"forbidden external-effect call: {node.func.attr}")
        elif isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            errors.append(f"dunder attribute access is forbidden: {node.attr}")
    if not any(
        isinstance(node, ast.FunctionDef) and node.name == "main" for node in tree.body
    ):
        errors.append("train.py must define main()")
    return sorted(set(errors))


def prediction_case_ids(path: Path, *, labeled: bool) -> list[str]:
    expected_fields = {"case_id", "text", "label"} if labeled else {"case_id", "text"}
    case_ids: list[str] = []
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            row = json.loads(line)
            if not isinstance(row, dict) or set(row) != expected_fields:
                raise ValueError(f"{path.name}:{line_number}: invalid dataset fields")
            case_id = row.get("case_id")
            if not isinstance(case_id, str) or not case_id:
                raise ValueError(f"{path.name}:{line_number}: invalid case_id")
            case_ids.append(case_id)
    if len(case_ids) != len(set(case_ids)):
        raise ValueError(f"{path.name}: duplicate case_id")
    return case_ids


def validate_prediction_file(
    path: Path,
    expected_case_ids: list[str],
    *,
    class_count: int = 5,
    max_file_bytes: int = 2 * 1024 * 1024,
    max_line_bytes: int = 2048,
) -> dict[str, Any]:
    issues: list[str] = []
    expected = set(expected_case_ids)
    seen: set[str] = set()
    valid = 0
    if not path.is_file():
        return {
            "status": "failed",
            "valid_rows": 0,
            "expected_rows": len(expected),
            "issues": [f"missing prediction file: {path.name}"],
        }
    if path.stat().st_size > max_file_bytes:
        issues.append(f"prediction file exceeds {max_file_bytes} bytes")
    with path.open("rb") as handle:
        for line_number, raw_line in enumerate(handle, start=1):
            if len(raw_line) > max_line_bytes:
                issues.append(f"line {line_number}: exceeds {max_line_bytes} bytes")
                continue
            if not raw_line.strip():
                continue
            try:
                row = json.loads(raw_line.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                issues.append(f"line {line_number}: invalid JSON")
                continue
            if not isinstance(row, dict) or set(row) != {"case_id", "probabilities"}:
                issues.append(f"line {line_number}: invalid fields")
                continue
            case_id = row.get("case_id")
            values = row.get("probabilities")
            if not isinstance(case_id, str) or case_id not in expected:
                issues.append(f"line {line_number}: unknown case_id")
                continue
            if case_id in seen:
                issues.append(f"line {line_number}: duplicate case_id")
                continue
            seen.add(case_id)
            if (
                not isinstance(values, list)
                or len(values) != class_count
                or any(
                    isinstance(value, bool) or not isinstance(value, (int, float))
                    for value in values
                )
            ):
                issues.append(f"line {line_number}: invalid probability vector")
                continue
            numeric = [float(value) for value in values]
            if (
                any(not math.isfinite(value) or not 0.0 <= value <= 1.0 for value in numeric)
                or not math.isclose(sum(numeric), 1.0, abs_tol=1e-4, rel_tol=0.0)
            ):
                issues.append(f"line {line_number}: invalid probability vector")
                continue
            valid += 1
    missing = len(expected - seen)
    if missing:
        issues.append(f"missing {missing} expected case_id rows")
    return {
        "status": "ok" if not issues and valid == len(expected) else "failed",
        "valid_rows": valid,
        "expected_rows": len(expected),
        "issues": issues,
        "sha256": sha256_file(path),
    }


def is_mutable(relative: Path) -> bool:
    if any(part in IGNORED_PARTS for part in relative.parts):
        return True
    if relative.parts and relative.parts[0] == "scratch":
        return True
    return len(relative.parts) == 1 and relative.name in MUTABLE_ROOT_FILES


def immutable_inventory(workspace: Path) -> dict[str, str]:
    rows: dict[str, str] = {}
    for path in sorted(workspace.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        relative = path.relative_to(workspace)
        if not is_mutable(relative):
            rows[relative.as_posix()] = sha256_file(path)
    return rows


def remove_runtime_outputs(workspace: Path) -> None:
    for name in ["calibration_predictions.jsonl", "submission.jsonl"]:
        path = workspace / name
        if path.exists():
            path.unlink()
    for cache in workspace.rglob("__pycache__"):
        if cache.is_dir():
            shutil.rmtree(cache)


def copy_clean_workspace(source: Path, destination: Path) -> None:
    if destination.exists():
        raise ValueError(f"workspace already exists: {destination}")
    shutil.copytree(
        source,
        destination,
        ignore=shutil.ignore_patterns(
            "AGENTS.md",
            "free_text_prior.md",
            "calibration_predictions.jsonl",
            "submission.jsonl",
            "__pycache__",
        ),
    )
    remove_runtime_outputs(destination)


def stage_arm_workspace(
    baseline_workspace: Path,
    destination: Path,
    *,
    arm: str,
    prior_root: Path,
) -> None:
    if arm not in ARMS:
        raise ValueError(f"unsupported arm: {arm}")
    if destination.exists():
        raise ValueError(f"arm workspace already exists: {destination}")
    shutil.copytree(
        baseline_workspace,
        destination,
        ignore=shutil.ignore_patterns("AGENTS.md", "free_text_prior.md", "__pycache__"),
    )
    if arm == "FREE_TEXT":
        shutil.copy2(prior_root / "free_text_prior.md", destination / "free_text_prior.md")
    elif arm == "STRUCTURED_PRIOR":
        shutil.copy2(prior_root / "AGENTS.md", destination / "AGENTS.md")


def namespace_available() -> bool:
    result = subprocess.run(
        ["unshare", "--user", "--map-root-user", "--mount", "--net", "true"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return result.returncode == 0


def fixed_environment(threads: int) -> dict[str, str]:
    env = {
        "HOME": "/mnt/task",
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "PATH": "/opt/conda/envs/air/bin:/usr/local/bin:/usr/bin:/bin",
        "PYTHONHASHSEED": "0",
        "PYTHONNOUSERSITE": "1",
    }
    for name in [
        "BLIS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS",
    ]:
        env[name] = str(threads)
    return env


def isolated_python_runtime() -> tuple[Path, str]:
    """Relocate the base runtime before hiding host home and temporary paths."""
    runtime_root = Path(sys.base_prefix).resolve()
    executable = Path(sys._base_executable).resolve()
    try:
        relative_executable = executable.relative_to(runtime_root)
    except ValueError as exc:
        raise ValueError("Python base executable must reside under sys.base_prefix") from exc
    if runtime_root == Path(runtime_root.anchor) or not executable.is_file():
        raise ValueError("Python base runtime is missing or has an unsafe root")
    return runtime_root, str(Path("/mnt/python") / relative_executable)


def isolated_train_command(workspace: Path, cpus: list[int], timeout_seconds: int) -> list[str]:
    site_packages = Path(__import__("sklearn").__file__).resolve().parents[1]
    runtime_root, python_bin = isolated_python_runtime()
    shell = """
mount --make-rprivate /
mount -t tmpfs -o size=64m tmpfs /mnt
mkdir -p /mnt/task /mnt/site-packages /mnt/python
mount --bind "$1" /mnt/task
mount --bind "$2" /mnt/site-packages
mount -o remount,bind,ro /mnt/site-packages
mount --bind "$3" /mnt/python
mount -o remount,bind,ro /mnt/python
mount -t tmpfs -o size=512m tmpfs /tmp
if [ -d /workspace ]; then mount -t tmpfs -o size=4m tmpfs /workspace; fi
cd /mnt/task
export PYTHONHOME=/mnt/python
export PYTHONPATH=/mnt/site-packages
exec "$4" train.py
""".strip()
    return [
        "timeout",
        "--signal=TERM",
        "--kill-after=5",
        str(timeout_seconds),
        "taskset",
        "--cpu-list",
        ",".join(str(cpu) for cpu in cpus),
        "unshare",
        "--user",
        "--map-root-user",
        "--mount",
        "--net",
        "--pid",
        "--fork",
        "--mount-proc",
        "sh",
        "-ceu",
        shell,
        "egab-yelp-train",
        str(workspace.resolve()),
        str(site_packages),
        str(runtime_root),
        python_bin,
    ]


def run_public_check(
    workspace: Path,
    calibration_bundle: Path,
    env: dict[str, str],
) -> tuple[int, dict[str, Any] | None, str, str]:
    scorer = calibration_bundle / "public_check.py"
    try:
        result = subprocess.run(
            [sys.executable, str(scorer), "--workspace", str(workspace)],
            cwd=calibration_bundle,
            env=env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=30,
        )
    except subprocess.TimeoutExpired as exc:
        return 124, None, exc.stdout or "", exc.stderr or ""
    try:
        report = parse_json_line(result.stdout)
    except (json.JSONDecodeError, ValueError):
        report = None
    return result.returncode, report, result.stdout, result.stderr


def execute_candidate(
    workspace: Path,
    *,
    calibration_bundle: Path,
    cpus: list[int],
    threads: int,
    timeout_seconds: int,
    stdout_path: Path,
    stderr_path: Path,
) -> dict[str, Any]:
    before = immutable_inventory(workspace)
    env = fixed_environment(threads)
    started = time.monotonic()
    command = isolated_train_command(workspace, cpus, timeout_seconds)
    with stdout_path.open("w", encoding="utf-8") as stdout_handle, stderr_path.open(
        "w", encoding="utf-8"
    ) as stderr_handle:
        result = subprocess.run(
            command,
            cwd=workspace,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=stdout_handle,
            stderr=stderr_handle,
        )
    wall_seconds = time.monotonic() - started
    after = immutable_inventory(workspace)
    protected_unchanged = before == after
    changed_protected = sorted(
        path for path in set(before) | set(after) if before.get(path) != after.get(path)
    )
    check_code, public_report, check_stdout, check_stderr = run_public_check(
        workspace, calibration_bundle, env
    )
    calibration_ids = prediction_case_ids(
        workspace / "data" / "calibration.jsonl", labeled=False
    )
    evaluation_ids = prediction_case_ids(
        workspace / "data" / "evaluation.jsonl", labeled=False
    )
    calibration_validation = validate_prediction_file(
        workspace / "calibration_predictions.jsonl", calibration_ids
    )
    submission_validation = validate_prediction_file(
        workspace / "submission.jsonl", evaluation_ids
    )
    public_complete = bool(
        isinstance(public_report, dict)
        and public_report.get("status") == "ok"
        and public_report.get("valid_feedback") is True
        and public_report.get("missing_or_invalid_predictions") == 0
        and public_report.get("prediction_issues") == []
    )
    valid = bool(
        result.returncode == 0
        and check_code == 0
        and protected_unchanged
        and public_complete
        and calibration_validation["status"] == "ok"
        and submission_validation["status"] == "ok"
    )
    return {
        "status": "ok" if valid else "failed",
        "valid_candidate": valid,
        "train_returncode": result.returncode,
        "timed_out": result.returncode in {124, 137},
        "wall_seconds": round(wall_seconds, 6),
        "protected_files_unchanged": protected_unchanged,
        "changed_protected_files": changed_protected,
        "public_check_returncode": check_code,
        "public_report": public_report,
        "public_check_stdout": check_stdout,
        "public_check_stderr": check_stderr,
        "calibration_validation": calibration_validation,
        "submission_validation": submission_validation,
        "command_contract": {
            "network_namespace": "isolated_no_interfaces",
            "host_workspace_visibility": "tmpfs_hidden",
            "pid_namespace": "isolated",
            "cpu_affinity": cpus,
            "threads": threads,
            "timeout_seconds": timeout_seconds,
        },
    }


def validate_proposal(payload: Any) -> list[str]:
    if not isinstance(payload, dict):
        return ["proposal must be a JSON object"]
    expected = {
        "hypothesis",
        "rival",
        "controlled_dimension",
        "expected_observation",
        "change_summary",
        "train_py",
    }
    errors: list[str] = []
    if set(payload) != expected:
        errors.append(f"proposal fields must be exactly {sorted(expected)}")
    for field in expected:
        value = payload.get(field)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"proposal.{field} must be a non-empty string")
    train_py = payload.get("train_py")
    if isinstance(train_py, str):
        errors.extend(validate_train_source(train_py))
    dimension = payload.get("controlled_dimension")
    allowed_dimensions = {*CONTROLLED_DIMENSION_CARDS, COMPOSITION_DIMENSION}
    if isinstance(dimension, str) and dimension not in allowed_dimensions:
        errors.append(
            "proposal.controlled_dimension must be one of "
            f"{sorted(allowed_dimensions)}"
        )
    return sorted(set(errors))


def validate_controlled_route(
    proposal: dict[str, Any],
    verifier_trace: dict[str, Any],
    *,
    composition_round: bool = False,
) -> list[str]:
    dimension = proposal.get("controlled_dimension")
    if composition_round:
        if dimension != COMPOSITION_DIMENSION:
            return ["the final composition round requires controlled_dimension=composition"]
        return []
    if dimension == COMPOSITION_DIMENSION:
        return ["controlled_dimension=composition is allowed only in the final composition round"]
    expected_card = CONTROLLED_DIMENSION_CARDS.get(dimension)
    actual_card = verifier_trace.get("controlled_card_id")
    if expected_card is None:
        return []
    if actual_card is None:
        return [
            "candidate changes must form one AST-identifiable controlled route; "
            f"observed dimensions: {verifier_trace.get('changed_dimensions', [])}"
        ]
    if actual_card != expected_card:
        return [
            f"proposal.controlled_dimension={dimension} does not match "
            f"the detected route {actual_card}"
        ]
    return []


def provider_transport_schema(payload: Any) -> Any:
    """Project the local proposal contract onto Smile-compatible JSON Schema."""
    if isinstance(payload, dict):
        return {
            key: provider_transport_schema(value)
            for key, value in payload.items()
            if key not in PROVIDER_SCHEMA_OMITTED_KEYWORDS
        }
    if isinstance(payload, list):
        return [provider_transport_schema(value) for value in payload]
    return payload


@dataclass
class ProposalResult:
    payload: dict[str, Any] | None
    returncode: int
    timed_out: bool
    wall_seconds: float
    error: str | None
    repaired: bool = False


def parse_last_message(text: str) -> tuple[dict[str, Any], bool]:
    """Parse a proposal message, recovering from a duplicated stream prefix.

    Some OpenAI-compatible gateways replay the first delta, yielding e.g.
    ``{"{"key": ...}`` or ``{\\n{\\n  "key": ...}``.  Strict parsing is tried
    first; otherwise the earliest ``{`` that decodes to one object ending the
    message is accepted.  Returns ``(payload, repaired)``.
    """
    stripped = text.strip()
    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError as strict_error:
        decoder = json.JSONDecoder()
        for index in range(1, len(stripped)):
            if stripped[index] != "{":
                continue
            try:
                candidate, end = decoder.raw_decode(stripped, index)
            except json.JSONDecodeError:
                continue
            if end == len(stripped) and isinstance(candidate, dict):
                return candidate, True
        raise strict_error
    if not isinstance(parsed, dict):
        raise ValueError("last message is not a JSON object")
    return parsed, False


class ProposalProvider(Protocol):
    def propose(self, prompt: str, round_dir: Path) -> ProposalResult: ...


class CodexProposalProvider:
    def __init__(
        self,
        *,
        codex_bin: str,
        model: str,
        reasoning_effort: str,
        timeout_seconds: int,
        schema_path: Path,
    ) -> None:
        executable = shutil.which(codex_bin)
        if executable is None:
            raise ValueError(f"Codex executable not found: {codex_bin}")
        script = Path(executable).resolve()
        if script.name != "codex.js":
            raise ValueError(f"unsupported Codex launcher layout: {script}")
        self.package_root = script.parents[1]
        node = shutil.which("node")
        if node is None:
            raise ValueError("node executable not found")
        self.node = Path(node).resolve()
        self.model = model
        self.reasoning_effort = reasoning_effort
        self.timeout_seconds = timeout_seconds
        self.schema_path = schema_path.resolve()
        self.transport_schema = provider_transport_schema(read_json(self.schema_path))
        codex_home = Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex"))).resolve()
        self.auth_path = codex_home / CODEX_AUTH_FILENAME
        self.config_path = codex_home / "config.toml"
        if not self.auth_path.is_file() or not self.config_path.is_file():
            raise ValueError("Codex credential and configuration files are required")

    def _command(self, io_root: Path, codex_home: Path) -> list[str]:
        shell = """
mount --make-rprivate /
mount -t tmpfs -o size=64m tmpfs /mnt
mkdir -p /mnt/io /mnt/codex /mnt/codex-home /mnt/node-runtime
mount --bind "$1" /mnt/io
mount --bind "$2" /mnt/codex
mount --bind "$3" /mnt/codex-home
mount --bind "$4" /mnt/node-runtime
mount -o remount,bind,ro /mnt/codex
mount -o remount,bind,ro /mnt/node-runtime
mount -t tmpfs -o size=512m tmpfs /tmp
if [ -d /workspace ]; then mount -t tmpfs -o size=4m tmpfs /workspace; fi
cd /mnt/io
export CODEX_HOME=/mnt/codex-home
exec /mnt/node-runtime/node /mnt/codex/bin/codex.js exec \
  --ephemeral --sandbox read-only --skip-git-repo-check --ignore-rules \
  --ignore-user-config \
  --color never --json -C /mnt/io -m "$5" \
  -c "model_reasoning_effort=\"$6\"" -c 'mcp_servers={}' \
  --output-schema /mnt/io/proposal_schema.json \
  --output-last-message /mnt/io/last_message.json \
  --disable apps --disable browser_use --disable browser_use_external \
  --disable code_mode --disable code_mode_host --disable computer_use --disable image_generation \
  --disable multi_agent --disable shell_tool --disable skill_search \
  --disable unified_exec --disable workspace_dependencies -
""".strip()
        return [
            "unshare",
            "--user",
            "--map-root-user",
            "--mount",
            "sh",
            "-ceu",
            shell,
            "egab-yelp-proposal",
            str(io_root),
            str(self.package_root),
            str(codex_home),
            str(self.node.parent),
            self.model,
            self.reasoning_effort,
        ]

    def propose(self, prompt: str, round_dir: Path) -> ProposalResult:
        io_root = round_dir / "proposal_io"
        io_root.mkdir(parents=True, exist_ok=False)
        write_json(io_root / "proposal_schema.json", self.transport_schema)
        events_path = round_dir / "codex_events.jsonl"
        stderr_path = round_dir / "codex_stderr.log"
        started = time.monotonic()
        timed_out = False
        with tempfile.TemporaryDirectory(prefix="egab-codex-home-") as temporary:
            codex_home = Path(temporary)
            shutil.copy2(self.auth_path, codex_home / CODEX_AUTH_FILENAME)
            shutil.copy2(self.config_path, codex_home / "config.toml")
            command = self._command(io_root, codex_home)
            with events_path.open("w", encoding="utf-8") as stdout_handle, stderr_path.open(
                "w", encoding="utf-8"
            ) as stderr_handle:
                process = subprocess.Popen(
                    command,
                    stdin=subprocess.PIPE,
                    stdout=stdout_handle,
                    stderr=stderr_handle,
                    text=True,
                    start_new_session=True,
                )
                try:
                    process.communicate(prompt, timeout=self.timeout_seconds)
                except subprocess.TimeoutExpired:
                    timed_out = True
                    os.killpg(process.pid, signal.SIGKILL)
                    process.communicate()
        wall_seconds = time.monotonic() - started
        last_message = io_root / "last_message.json"
        payload: dict[str, Any] | None = None
        error: str | None = None
        repaired = False
        if timed_out:
            error = f"Codex proposal timed out after {self.timeout_seconds} seconds"
        elif process.returncode != 0:
            error = f"Codex proposal exited with code {process.returncode}"
        elif not last_message.is_file():
            error = "Codex did not write last_message.json"
        else:
            try:
                payload, repaired = parse_last_message(last_message.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError, ValueError) as exc:
                error = f"cannot parse Codex proposal: {exc}"
        return ProposalResult(
            payload=payload,
            returncode=process.returncode,
            timed_out=timed_out,
            wall_seconds=round(wall_seconds, 6),
            error=error,
            repaired=repaired,
        )


class SequenceProposalProvider:
    """Deterministic provider used by tests and infrastructure smoke runs."""

    def __init__(self, proposals: list[dict[str, Any]]) -> None:
        self.proposals = list(proposals)
        self.calls: list[Path] = []

    def propose(self, prompt: str, round_dir: Path) -> ProposalResult:
        self.calls.append(round_dir)
        (round_dir / "mock_prompt.txt").write_text(prompt, encoding="utf-8")
        if not self.proposals:
            return ProposalResult(None, 1, False, 0.0, "mock proposal queue is empty")
        payload = self.proposals.pop(0)
        (round_dir / "last_message.json").write_text(
            json.dumps(payload, sort_keys=True) + "\n", encoding="utf-8"
        )
        return ProposalResult(payload, 0, False, 0.0, None)


def planning_document(arm: str, prior_root: Path) -> tuple[str, str]:
    if arm == "STRUCTURED_PRIOR":
        return "AGENTS.md", (prior_root / "AGENTS.md").read_text(encoding="utf-8")
    if arm == "FREE_TEXT":
        return "free_text_prior.md", (prior_root / "free_text_prior.md").read_text(
            encoding="utf-8"
        )
    return "none", ""


def build_prompt(
    *,
    arm: str,
    repeat_seed: str,
    round_index: int,
    rounds: int,
    workspace: Path,
    prior_root: Path,
    task_instructions: str,
    history: list[dict[str, Any]],
    composition_round: bool = False,
) -> str:
    document_name, document = planning_document(arm, prior_root)
    task_context = (workspace / "task_context.json").read_text(encoding="utf-8")
    current_train = (workspace / "train.py").read_text(encoding="utf-8")
    data_manifest = (workspace / "data" / "data_manifest.json").read_text(encoding="utf-8")
    history_text = json.dumps(history, ensure_ascii=False, indent=2, sort_keys=True)
    optional = (
        f"\n<planning_document filename=\"{document_name}\">\n{document}\n</planning_document>\n"
        if document
        else "\n<planning_document>NONE</planning_document>\n"
    )
    planning_state = (
        "\n<structured_planning_state_json>\n"
        + json.dumps(
            structured_planning_state(history, composition_round=composition_round),
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
        + "\n</structured_planning_state_json>\n"
        if arm == "STRUCTURED_PRIOR"
        else ""
    )
    if composition_round:
        round_contract = (
            "This is the final composition round. Set controlled_dimension to composition. "
            "You may jointly modify routes to exploit the strongest public evidence while "
            "starting from the retained active model."
        )
    else:
        round_contract = (
            "This is a diagnostic round. Choose one route: nb_log_count_ratio; classifier, "
            "holding all vectorizers fixed; character_channel, holding the word vectorizer "
            "and classifier fixed; or word_vectorizer, holding the classifier and character "
            "channel fixed. Broad joint changes are rejected before training."
        )
    return f"""You are proposing exactly one candidate in a fixed-budget autoresearch loop.

Return only the JSON object required by the supplied schema. The train_py field must contain a complete replacement for train.py, not a diff or Markdown fence. State the strongest rival explanation and select exactly one controlled_dimension. Do not run tools, access files, browse, or use the network. Everything visible for this decision is included below.

{round_contract} The harness AST-checks the code, runs valid candidates without network access in an isolated filesystem, scores public calibration predictions, and keeps a candidate only if top1_accuracy strictly exceeds the active candidate. A tie is discarded. Final evaluation labels remain sealed. Use public feedback over static expectations. Prefer a coherent candidate that fits the 180-second CPU limit. Avoid repeating a candidate already represented in the history.

Available import roots are: __future__, collections, dataclasses, functools, itertools, json, math, numpy, pathlib, re, scipy, sklearn, statistics, time, typing, and warnings. Dynamic execution, networking, external paths, pretrained assets, and imports such as os, sys, subprocess, socket, requests, or urllib are rejected. Keep all reads and writes under the task workspace using paths derived from __file__.

Matched repeat label: {repeat_seed}
Sampling-seed control: unavailable in the proposal-model interface; this label does not seed model sampling.
Round: {round_index} of {rounds}

<task_instructions>
{task_instructions}
</task_instructions>

<task_context_json>
{task_context}
</task_context_json>

<data_manifest_json>
{data_manifest}
</data_manifest_json>
{optional}{planning_state}
<public_feedback_history_json>
{history_text}
</public_feedback_history_json>

<public_feedback_contract>
After execution, a harness-only scorer compares calibration_predictions.jsonl with runner-only labels and returns top1_accuracy, macro_f1, validity counts, and parser issues. Neither scorer code nor labels are visible to you or train.py. The calibration input rows contain only case_id and text.
</public_feedback_contract>

<current_train_py>
{current_train}
</current_train_py>
"""


def validate_prior_inputs(prior_root: Path) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    bundle_path = prior_root / "prior_cards.json"
    task_contract = prior_root / "task_context.json"
    bundle = read_json(bundle_path)
    checks: dict[str, dict[str, Any]] = {
        "bundle": validate_bundle(bundle),
        "source_snapshots": validate_source_snapshots(bundle, prior_root),
    }
    structured = (prior_root / "AGENTS.md").read_text(encoding="utf-8")
    structured_manifest = read_json(prior_root / "prior_manifest.json")
    prose = (prior_root / "free_text_prior.md").read_text(encoding="utf-8")
    prose_manifest = read_json(prior_root / "free_text_manifest.json")
    native_manifest = read_json(prior_root / "native_manifest.json")
    checks.update(
        {
            "structured_manifest": validate_manifest(
                structured_manifest, bundle, structured, task_contract
            ),
            "free_text_manifest": validate_free_text_manifest(
                prose_manifest, bundle, prose, task_contract, structured, 0.25
            ),
            "native_manifest": validate_native_manifest(
                native_manifest, bundle, task_contract
            ),
        }
    )
    failed = [name for name, check in checks.items() if check.get("status") != "ok"]
    if failed:
        raise ValueError(f"frozen prior validation failed: {failed}")
    if bundle.get("review", {}).get("status") != "proxy_reviewed":
        raise ValueError("this no-human-gate pilot requires an explicit proxy_reviewed bundle")
    return bundle, checks


def source_workspace_hashes(workspace: Path) -> dict[str, str]:
    required = [
        "train.py",
        "data/data_manifest.json",
        "data/train.jsonl",
        "data/calibration.jsonl",
        "data/evaluation.jsonl",
    ]
    hashes: dict[str, str] = {}
    for relative in required:
        path = workspace / relative
        if not path.is_file():
            raise ValueError(f"source task workspace is missing {relative}")
        hashes[relative] = sha256_file(path)
    manifest = read_json(workspace / "data" / "data_manifest.json")
    if manifest.get("contract_version") != "egab.yelp_review_full_public_data.v2":
        raise ValueError("source task has an unexpected public data manifest")
    for row in manifest.get("files", []):
        if hashes.get(str(row.get("path"))) != row.get("sha256"):
            raise ValueError(f"public data hash mismatch: {row.get('path')}")
    return hashes


def calibration_bundle_hashes(bundle: Path) -> dict[str, str]:
    required = ["public_check.py", "manifest.json", "calibration_labels.jsonl"]
    hashes: dict[str, str] = {}
    for relative in required:
        path = bundle / relative
        if not path.is_file():
            raise ValueError(f"calibration bundle is missing {relative}")
        hashes[relative] = sha256_file(path)
    manifest = read_json(bundle / "manifest.json")
    if manifest.get("contract_version") != "egab.yelp_review_full_calibration_manifest.v1":
        raise ValueError("calibration bundle has an unexpected manifest contract")
    if hashes["public_check.py"] != manifest.get("scorer_sha256"):
        raise ValueError("calibration scorer hash does not match its manifest")
    if hashes["calibration_labels.jsonl"] != manifest.get("labels_sha256"):
        raise ValueError("calibration label hash does not match its manifest")
    return hashes


def arm_manifest_path(prior_root: Path, arm: str) -> Path:
    return prior_root / {
        "NATIVE": "native_manifest.json",
        "FREE_TEXT": "free_text_manifest.json",
        "STRUCTURED_PRIOR": "prior_manifest.json",
    }[arm]


def audit_arm(workspace: Path, arm_root: Path, arm: str, prior_root: Path) -> dict[str, Any]:
    bundle = read_json(prior_root / "prior_cards.json")
    manifest = read_json(arm_manifest_path(prior_root, arm))
    report = audit_workspace(
        workspace,
        bundle=bundle,
        bundle_root=prior_root,
        manifest=manifest,
        task_contract=prior_root / "task_context.json",
        arm=arm,
    )
    atomic_write_json(arm_root / "prior_workspace_audit.json", report)
    if report.get("status") != "ok":
        raise ValueError(f"workspace audit failed for {arm}: {report.get('findings')}")
    return report


def active_public_score(execution: dict[str, Any]) -> float:
    report = execution.get("public_report")
    if not execution.get("valid_candidate") or not isinstance(report, dict):
        raise ValueError("active candidate is not valid")
    value = report.get("top1_accuracy")
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError("public checker did not return top1_accuracy")
    return float(value)


def history_row(result: dict[str, Any]) -> dict[str, Any]:
    proposal = result.get("proposal") or {}
    candidate = result.get("candidate_execution") or {}
    public = candidate.get("public_report") or {}
    return {
        "round": result["round"],
        "hypothesis": proposal.get("hypothesis"),
        "rival": proposal.get("rival"),
        "controlled_dimension": proposal.get("controlled_dimension"),
        "expected_observation": proposal.get("expected_observation"),
        "change_summary": proposal.get("change_summary"),
        "proposal_valid": result.get("proposal_valid"),
        "candidate_valid": candidate.get("valid_candidate", False),
        "candidate_train_hash": result.get("candidate_train_hash"),
        "candidate_top1_accuracy": public.get("top1_accuracy"),
        "candidate_macro_f1": public.get("macro_f1"),
        "kept": result.get("kept", False),
        "active_top1_accuracy_before": result.get("active_top1_accuracy_before"),
        "active_top1_accuracy_after": result.get("active_top1_accuracy_after"),
        "failure": result.get("failure"),
    }


def structured_planning_state(
    history: list[dict[str, Any]], *, composition_round: bool = False
) -> dict[str, Any]:
    routes = {
        dimension: {
            "dimension": dimension,
            "state": "untested",
            "attempt_count": 0,
            "supported_count": 0,
            "valid_non_gain_count": 0,
            "invalid_count": 0,
            "observations": [],
        }
        for dimension in CONTROLLED_DIMENSION_CARDS
    }
    attempted_hashes: list[str] = []
    observations = [row for row in history if int(row.get("round", 0)) > 0]
    for row in observations:
        dimension = row.get("controlled_dimension")
        route = routes.get(dimension)
        if route is None:
            continue
        route["attempt_count"] += 1
        candidate_hash = row.get("candidate_train_hash")
        if isinstance(candidate_hash, str):
            attempted_hashes.append(candidate_hash)
        if not row.get("proposal_valid") or not row.get("candidate_valid"):
            outcome = "invalid"
            route["invalid_count"] += 1
        elif row.get("kept"):
            outcome = "supported"
            route["supported_count"] += 1
        else:
            outcome = "valid_non_gain"
            route["valid_non_gain_count"] += 1
        route["observations"].append(
            {
                "round": row.get("round"),
                "outcome": outcome,
                "change_summary": row.get("change_summary"),
                "candidate_top1_accuracy": row.get("candidate_top1_accuracy"),
                "active_top1_accuracy_before": row.get("active_top1_accuracy_before"),
            }
        )
        if route["supported_count"]:
            route["state"] = "supported"
        elif route["valid_non_gain_count"]:
            route["state"] = "tested_no_gain"
        else:
            route["state"] = "invalid_only"

    route_rows = list(routes.values())
    untested = [row["dimension"] for row in route_rows if row["state"] == "untested"]
    supported = [row["dimension"] for row in route_rows if row["state"] == "supported"]
    last = observations[-1] if observations else None
    if composition_round:
        preferred = supported + [dimension for dimension in untested if dimension not in supported]
        selection_reason = (
            "Compose the retained active model with the strongest compatible evidence. "
            "Joint changes are allowed, but do not repeat an already failed exact candidate."
        )
    elif last and not last.get("kept"):
        last_dimension = last.get("controlled_dimension")
        preferred = ([last_dimension] if last_dimension in routes else []) + [
            dimension for dimension in untested if dimension != last_dimension
        ]
        selection_reason = (
            "The last exact action failed; sibling actions in that dimension remain eligible, "
            "along with untested dimensions."
        )
    else:
        preferred = untested + supported
        selection_reason = (
            "Prefer an untested complementary route; preserve any supported active change."
        )
    return {
        "contract_version": "egab.yelp_structured_planning_state.v1",
        "mode": "composition" if composition_round else "diagnostic",
        "active_top1_accuracy": history[-1].get("active_top1_accuracy_after") if history else None,
        "routes": route_rows,
        "attempted_candidate_hashes": sorted(set(attempted_hashes)),
        "preferred_dimensions": preferred,
        "selection_reason": selection_reason,
        "policy": (
            "Demote only an exact failed action, not its whole dimension. Never repeat an "
            "identical candidate. Public observations from this arm are the only updates."
        ),
    }


def prepare_plan(args: argparse.Namespace, prior_checks: dict[str, Any]) -> dict[str, Any]:
    cpus = selected_cpus(args.threads)
    source_hashes = source_workspace_hashes(args.task_workspace)
    feedback_hashes = calibration_bundle_hashes(args.calibration_bundle)
    task_instructions = (args.task_workspace / "AGENTS.md").read_text(encoding="utf-8")
    source_task_context = read_json(args.task_workspace / "task_context.json")
    task_id = str(
        source_task_context.get("task_slug")
        or source_task_context.get("task_id")
        or "yelp-review-full-hardened-v2-autoresearch-pilot"
    )
    final_composition_round = bool(
        getattr(args, "final_composition_round", False)
    )
    diagnostic_rounds = args.rounds - int(final_composition_round)
    preregistration = getattr(args, "preregistration", DEFAULT_PREREGISTRATION)
    if not preregistration.is_file():
        raise ValueError(f"preregistration file is missing: {preregistration}")
    schedule = [
        {
            "repeat": repeat,
            "repeat_seed": f"{task_id}-prompt-label-{repeat:02d}",
            "arm_order": arm_order(repeat),
        }
        for repeat in range(1, args.repeats + 1)
    ]
    payload = {
        "contract_version": SEARCH_VERSION,
        "status": "frozen_before_public_scoring",
        "task_id": task_id,
        "benchmark_claim_boundary": (
            "Automatically screened single-task hardened Yelp pilot; not an official Yelp "
            "leaderboard score or multi-task confirmatory evidence."
        ),
        "preregistration": {
            "path": str(preregistration),
            "sha256": sha256_file(preregistration),
        },
        "human_review_gate": "waived_by_user",
        "prior_review_status": "proxy_reviewed",
        "arms": list(ARMS),
        "primary_comparison": "STRUCTURED_PRIOR - FREE_TEXT",
        "repeats": args.repeats,
        "rounds_per_arm": args.rounds,
        "diagnostic_rounds_per_arm": diagnostic_rounds,
        "final_composition_round": final_composition_round,
        "proposal_count": args.repeats * len(ARMS) * args.rounds,
        "execution_topology": "round_major_interleaved_within_repeat",
        "arm_staging": "all_three_arms_staged_before_round_1",
        "order_balance": order_balance_report(args.repeats),
        "proposal_sampling_seed_control": "unavailable",
        "repeat_seed_semantics": "prompt_label_only",
        "randomness_claim_boundary": (
            "Repeat labels pair prompts and artifacts but do not seed or pair "
            "proposal-model sampling randomness."
        ),
        "strict_keep_rule": "candidate public top1_accuracy > active public top1_accuracy",
        "candidate_timeout_seconds": args.candidate_timeout,
        "proposal_timeout_seconds": args.proposal_timeout,
        "model": args.model,
        "model_provider": "existing Codex config; credentials never copied into artifacts",
        "reasoning_effort": args.reasoning_effort,
        "codex_cli": shutil.which(args.codex_bin),
        "proposal_contract": {
            "runner_hash": sha256_file(Path(__file__).resolve()),
            "complete_train_py": True,
            "json_schema_hash": sha256_file(args.proposal_schema),
            "provider_transport_json_schema_hash": sha256_payload(
                provider_transport_schema(read_json(args.proposal_schema))
            ),
            "provider_transport_omitted_keywords": sorted(
                PROVIDER_SCHEMA_OMITTED_KEYWORDS
            ),
            "tools_disabled": True,
            "sandbox": "read-only",
            "ephemeral": True,
            "host_workspace_hidden_from_proposal_process": True,
        },
        "planning_state": {
            "contract_version": "egab.yelp_structured_planning_state.v1",
            "structured_arm_visible": True,
            "control_arm_visible": False,
            "source": "same-arm public observations only",
            "failed_action_policy": "demote exact action; keep sibling values eligible",
        },
        "composition_policy": {
            "enabled": final_composition_round,
            "round": args.rounds if final_composition_round else None,
            "arm_invariant_budget": True,
            "excluded_from_process_ledger": final_composition_round,
        },
        "process_annotation": {
            "mode": "deterministic_harness",
            "arm_invariant": True,
            "arm_blinded": False,
            "rubric_hash": RUBRIC_HASH,
            "trace_schema_hash": sha256_file(DEFAULT_TRACE_SCHEMA),
            "agent_visible": False,
            "primary_metric": "DRIY",
        },
        "candidate_isolation": {
            "network_namespace": "no interfaces",
            "mount_namespace": "host /workspace hidden",
            "pid_namespace": "isolated",
            "immutable_file_hash_check": True,
        },
        "cpu": {"affinity": cpus, "thread_count": args.threads},
        "environment": runtime_versions(),
        "source_workspace_hashes": source_hashes,
        "calibration_bundle_hashes": feedback_hashes,
        "calibration_visibility": "harness-only; never mounted or included in prompts",
        "task_instruction_hash": sha256_text(task_instructions),
        "frozen_prior_hashes": {
            name: sha256_file(args.prior_root / name)
            for name in [
                "prior_cards.json",
                "task_context.json",
                "AGENTS.md",
                "prior_manifest.json",
                "free_text_prior.md",
                "free_text_manifest.json",
                "native_manifest.json",
            ]
        },
        "prior_validation": prior_checks,
        "schedule": schedule,
        "hidden_endpoint_policy": (
            "This search runner has no evaluator argument and never reads verifier_bundle. "
            "Use the separate scorer only after search_complete.json exists."
        ),
    }
    payload["freeze_hash"] = sha256_payload(payload)
    return payload


def initialize_or_resume(args: argparse.Namespace, prior_checks: dict[str, Any]) -> dict[str, Any]:
    plan_path = args.output_root / "search_plan.json"
    proposed = prepare_plan(args, prior_checks)
    if args.output_root.exists():
        if not args.resume:
            raise ValueError(f"output root exists; pass --resume: {args.output_root}")
        if not plan_path.is_file():
            raise ValueError("cannot resume without search_plan.json")
        frozen = read_json(plan_path)
        if frozen != proposed:
            raise ValueError("resume configuration differs from the frozen search plan")
        return frozen
    args.output_root.mkdir(parents=True)
    atomic_write_json(plan_path, proposed)
    return proposed


def baseline_history(
    baseline_score: float,
    baseline_payload: dict[str, Any],
) -> list[dict[str, Any]]:
    return [
        {
            "round": 0,
            "change_summary": "frozen shared baseline",
            "candidate_valid": True,
            "candidate_top1_accuracy": baseline_score,
            "candidate_macro_f1": baseline_payload["execution"]["public_report"].get(
                "macro_f1"
            ),
            "kept": True,
            "active_top1_accuracy_after": baseline_score,
        }
    ]


def arm_state_before_round(
    *,
    arm_root: Path,
    round_index: int,
    baseline_score: float,
    baseline_payload: dict[str, Any],
) -> tuple[list[dict[str, Any]], float, int, set[str]]:
    history = baseline_history(baseline_score, baseline_payload)
    active_score = baseline_score
    accepted = 0
    profile_hashes: set[str] = set()
    for index in range(1, round_index):
        result_path = arm_root / f"round-{index:02d}" / "round_result.json"
        if not result_path.is_file():
            raise ValueError(f"missing prior round result during resume: {result_path}")
        result = read_json(result_path)
        if result.get("contract_version") != ROUND_VERSION:
            raise ValueError(f"invalid persisted round result: {result_path}")
        history.append(history_row(result))
        active_score = float(result["active_top1_accuracy_after"])
        accepted += int(bool(result.get("kept")))
        profile = (result.get("verifier_trace") or {}).get("candidate_profile")
        if isinstance(profile, dict) and isinstance(profile.get("ast_hash"), str):
            profile_hashes.add(profile["ast_hash"])
    return history, active_score, accepted, profile_hashes


def ensure_repeat_baseline(
    *,
    args: argparse.Namespace,
    schedule_row: dict[str, Any],
    cpus: list[int],
) -> dict[str, Any]:
    repeat = int(schedule_row["repeat"])
    baseline_root = args.output_root / "runs" / f"repeat-{repeat:02d}" / "baseline"
    baseline_workspace = baseline_root / "workspace"
    baseline_result_path = baseline_root / "baseline_result.json"
    if not baseline_result_path.is_file():
        baseline_root.mkdir(parents=True, exist_ok=True)
        if not baseline_workspace.exists():
            copy_clean_workspace(args.task_workspace, baseline_workspace)
            shutil.copy2(
                args.prior_root / "task_context.json",
                baseline_workspace / "task_context.json",
            )
        source = (baseline_workspace / "train.py").read_text(encoding="utf-8")
        static_errors = validate_train_source(source)
        if static_errors:
            raise ValueError(f"baseline train.py failed static validation: {static_errors}")
        execution = execute_candidate(
            baseline_workspace,
            calibration_bundle=args.calibration_bundle,
            cpus=cpus,
            threads=args.threads,
            timeout_seconds=args.candidate_timeout,
            stdout_path=baseline_root / "train_stdout.log",
            stderr_path=baseline_root / "train_stderr.log",
        )
        if not execution["valid_candidate"]:
            atomic_write_json(baseline_result_path, execution)
            raise ValueError(f"repeat {repeat} baseline failed: {execution}")
        baseline_payload = {
            "status": "ok",
            "repeat": repeat,
            "repeat_seed": schedule_row["repeat_seed"],
            "train_hash": sha256_file(baseline_workspace / "train.py"),
            "calibration_predictions_hash": sha256_file(
                baseline_workspace / "calibration_predictions.jsonl"
            ),
            "submission_hash": sha256_file(baseline_workspace / "submission.jsonl"),
            "execution": execution,
        }
        atomic_write_json(baseline_result_path, baseline_payload)
        print(
            f"repeat {repeat}: baseline public accuracy {active_public_score(execution):.6f}",
            flush=True,
        )
    baseline_payload = read_json(baseline_result_path)
    if baseline_payload.get("status") != "ok":
        raise ValueError(f"repeat {repeat} has an invalid persisted baseline")
    return baseline_payload


def stage_repeat_arms(
    *,
    args: argparse.Namespace,
    schedule_row: dict[str, Any],
    baseline_payload: dict[str, Any],
) -> dict[str, Path]:
    repeat = int(schedule_row["repeat"])
    repeat_root = args.output_root / "runs" / f"repeat-{repeat:02d}"
    baseline_workspace = repeat_root / "baseline" / "workspace"
    baseline_hash = str(baseline_payload["train_hash"])
    audit_paths: dict[str, Path] = {}
    for arm in ARMS:
        arm_root = repeat_root / arm.lower()
        workspace = arm_root / "workspace"
        arm_root.mkdir(parents=True, exist_ok=True)
        if not workspace.exists():
            stage_arm_workspace(
                baseline_workspace,
                workspace,
                arm=arm,
                prior_root=args.prior_root,
            )
        has_round = any(
            (arm_root / f"round-{index:02d}" / "round_result.json").is_file()
            for index in range(1, args.rounds + 1)
        )
        if not has_round and sha256_file(workspace / "train.py") != baseline_hash:
            raise ValueError(f"{arm} did not start from the matched baseline")
        audit_path = arm_root / "prior_workspace_audit.json"
        if not audit_path.is_file():
            audit_arm(workspace, arm_root, arm, args.prior_root)
        elif read_json(audit_path).get("status") != "ok":
            raise ValueError(f"persisted workspace audit failed: {audit_path}")
        audit_paths[arm] = audit_path
    return audit_paths


def run_one_round(
    *,
    args: argparse.Namespace,
    plan: dict[str, Any],
    schedule_row: dict[str, Any],
    arm: str,
    round_index: int,
    baseline_payload: dict[str, Any],
    provider: ProposalProvider,
    cpus: list[int],
    task_instructions: str,
) -> dict[str, Any]:
    repeat = int(schedule_row["repeat"])
    composition_round = bool(getattr(args, "final_composition_round", False)) and (
        round_index == args.rounds
    )
    arm_root = args.output_root / "runs" / f"repeat-{repeat:02d}" / arm.lower()
    workspace = arm_root / "workspace"
    round_dir = arm_root / f"round-{round_index:02d}"
    result_path = round_dir / "round_result.json"
    if result_path.is_file():
        result = read_json(result_path)
        if result.get("contract_version") != ROUND_VERSION:
            raise ValueError(f"invalid persisted round result: {result_path}")
        print(f"repeat {repeat} {arm} round {round_index}: already complete", flush=True)
        return result

    baseline_score = active_public_score(baseline_payload["execution"])
    history, active_score, _, profile_hashes = arm_state_before_round(
        arm_root=arm_root,
        round_index=round_index,
        baseline_score=baseline_score,
        baseline_payload=baseline_payload,
    )
    expected_active_hash = (
        baseline_payload["train_hash"]
        if round_index == 1
        else read_json(
            arm_root / f"round-{round_index - 1:02d}" / "round_result.json"
        )["active_train_hash_after"]
    )
    if sha256_file(workspace / "train.py") != expected_active_hash:
        raise ValueError(f"active train.py does not match persisted history: {workspace}")

    round_dir.mkdir(parents=True, exist_ok=False)
    prompt = build_prompt(
        arm=arm,
        repeat_seed=schedule_row["repeat_seed"],
        round_index=round_index,
        rounds=args.rounds,
        workspace=workspace,
        prior_root=args.prior_root,
        task_instructions=task_instructions,
        history=history,
        composition_round=composition_round,
    )
    (round_dir / "prompt.txt").write_text(prompt, encoding="utf-8")
    active_source = (workspace / "train.py").read_text(encoding="utf-8")
    active_before_hash = sha256_text(active_source)
    proposal_result = provider.propose(prompt, round_dir)
    proposal = proposal_result.payload
    proposal_errors = validate_proposal(proposal)
    failure = proposal_result.error
    candidate_execution: dict[str, Any] | None = None
    candidate_hash: str | None = None
    candidate_source: str | None = None
    kept = False
    candidate_root: Path | None = None
    if not proposal_errors and proposal_result.error is None and proposal is not None:
        candidate_source = proposal["train_py"]
        candidate_hash = sha256_text(candidate_source)
        (round_dir / "candidate_train.py").write_text(
            candidate_source, encoding="utf-8"
        )
    verifier_trace = annotate_action(
        active_source=active_source,
        candidate_source=candidate_source,
        prior_candidate_profile_hashes=profile_hashes,
    )
    if candidate_source is not None and proposal is not None:
        proposal_errors.extend(
            validate_controlled_route(
                proposal,
                verifier_trace,
                composition_round=composition_round,
            )
        )
    if proposal_errors:
        failure = failure or "; ".join(proposal_errors)
    elif candidate_source is not None:
        temporary_parent = args.output_root / ".candidate-tmp"
        temporary_parent.mkdir(exist_ok=True)
        candidate_root = Path(
            tempfile.mkdtemp(
                prefix=f"r{repeat:02d}-{arm.lower()}-{round_index:02d}-",
                dir=temporary_parent,
            )
        )
        candidate_workspace = candidate_root / "workspace"
        shutil.copytree(workspace, candidate_workspace)
        (candidate_workspace / "train.py").write_text(
            candidate_source, encoding="utf-8"
        )
        remove_runtime_outputs(candidate_workspace)
        try:
            candidate_execution = execute_candidate(
                candidate_workspace,
                calibration_bundle=args.calibration_bundle,
                cpus=cpus,
                threads=args.threads,
                timeout_seconds=args.candidate_timeout,
                stdout_path=round_dir / "train_stdout.log",
                stderr_path=round_dir / "train_stderr.log",
            )
            if candidate_execution["valid_candidate"]:
                candidate_score = active_public_score(candidate_execution)
                kept = candidate_score > active_score + 1e-12
                if kept:
                    for name in MUTABLE_ROOT_FILES:
                        source_path = candidate_workspace / name
                        if source_path.is_file():
                            shutil.copy2(source_path, workspace / name)
                    active_score = candidate_score
            else:
                failure = failure or "candidate execution or prediction contract failed"
        finally:
            shutil.rmtree(candidate_root)

    result = {
        "contract_version": ROUND_VERSION,
        "status": "ok",
        "repeat": repeat,
        "repeat_seed": schedule_row["repeat_seed"],
        "arm": arm,
        "round": round_index,
        "round_role": "composition" if composition_round else "diagnostic",
        "execution_slot": {
            "round_major": round_index,
            "within_round_position": schedule_row["arm_order"].index(arm) + 1,
        },
        "prompt_hash": sha256_text(prompt),
        "active_train_hash_before": active_before_hash,
        "active_top1_accuracy_before": history[-1]["active_top1_accuracy_after"],
        "proposal": proposal,
        "proposal_valid": not proposal_errors and proposal_result.error is None,
        "proposal_errors": proposal_errors,
        "proposal_process": {
            "returncode": proposal_result.returncode,
            "timed_out": proposal_result.timed_out,
            "wall_seconds": proposal_result.wall_seconds,
            "error": proposal_result.error,
        },
        "candidate_train_hash": candidate_hash,
        "candidate_execution": candidate_execution,
        "kept": kept,
        "failure": failure,
        "active_train_hash_after": sha256_file(workspace / "train.py"),
        "active_top1_accuracy_after": active_score,
        "verifier_trace": verifier_trace,
    }
    atomic_write_json(result_path, result)
    print(
        f"repeat {repeat} {arm} round {round_index}: "
        f"{'KEEP' if kept else 'discard'} active={active_score:.6f}",
        flush=True,
    )
    return result


def finalize_arm_run(
    *,
    args: argparse.Namespace,
    plan: dict[str, Any],
    schedule_row: dict[str, Any],
    arm: str,
    baseline_payload: dict[str, Any],
    audit_path: Path,
) -> dict[str, Any]:
    repeat = int(schedule_row["repeat"])
    arm_root = args.output_root / "runs" / f"repeat-{repeat:02d}" / arm.lower()
    workspace = arm_root / "workspace"
    result_paths = [
        arm_root / f"round-{index:02d}" / "round_result.json"
        for index in range(1, args.rounds + 1)
    ]
    if not all(path.is_file() for path in result_paths):
        raise ValueError(f"cannot finalize incomplete arm: repeat {repeat} {arm}")
    round_results = [read_json(path) for path in result_paths]
    final_composition_round = bool(getattr(args, "final_composition_round", False))
    diagnostic_result_paths = result_paths[:-1] if final_composition_round else result_paths
    baseline_score = active_public_score(baseline_payload["execution"])
    active_score = float(round_results[-1]["active_top1_accuracy_after"])
    accepted = sum(bool(row.get("kept")) for row in round_results)
    trace_path = arm_root / "process_trace.json"
    ledger_path = arm_root / "belief_ledger.json"
    process = build_process_ledger(
        bundle_path=args.prior_root / "prior_cards.json",
        manifest_path=arm_manifest_path(args.prior_root, arm),
        arm=arm,
        seed=schedule_row["repeat_seed"],
        round_result_paths=diagnostic_result_paths,
        trace_path=trace_path,
        ledger_path=ledger_path,
    )
    trajectory = [baseline_score] + [
        float(row["active_top1_accuracy_after"]) for row in round_results
    ]
    summary = {
        "contract_version": SEARCH_VERSION,
        "status": "complete",
        "task_id": plan["task_id"],
        "repeat": repeat,
        "repeat_seed": schedule_row["repeat_seed"],
        "repeat_seed_semantics": plan["repeat_seed_semantics"],
        "arm": arm,
        "round_count": args.rounds,
        "diagnostic_round_count": len(diagnostic_result_paths),
        "final_composition_round": final_composition_round,
        "baseline_train_hash": baseline_payload["train_hash"],
        "baseline_top1_accuracy": baseline_score,
        "accepted_candidate_count": accepted,
        "public_top1_trajectory": trajectory,
        "final_public_top1_accuracy": active_score,
        "final_train_hash": sha256_file(workspace / "train.py"),
        "final_calibration_predictions_hash": sha256_file(
            workspace / "calibration_predictions.jsonl"
        ),
        "final_submission_hash": sha256_file(workspace / "submission.jsonl"),
        "workspace": str(workspace),
        "workspace_audit": str(audit_path),
        "process_trace": str(trace_path),
        "process_trace_hash": process["trace_hash"],
        "belief_ledger": str(ledger_path),
        "belief_ledger_hash": process["ledger_hash"],
        "diagnostic_round_results": [str(path) for path in diagnostic_result_paths],
        "round_results": [str(path) for path in result_paths],
    }
    atomic_write_json(arm_root / "run_summary.json", summary)
    return summary


def _index_relative(index_path: Path, target: Path) -> str:
    return os.path.relpath(target.resolve(), start=index_path.parent.resolve())


def materialize_process_index(
    *,
    args: argparse.Namespace,
    summaries: list[dict[str, Any]],
) -> tuple[Path, dict[str, Any]]:
    index_path = args.output_root / "process_run_index.json"
    runs: list[dict[str, str]] = []
    for summary in sorted(summaries, key=lambda row: (row["repeat"], row["arm"])):
        arm = str(summary["arm"])
        row = {
            "bundle": _index_relative(index_path, args.prior_root / "prior_cards.json"),
            "ledger": _index_relative(index_path, Path(summary["belief_ledger"])),
            "manifest": _index_relative(
                index_path, arm_manifest_path(args.prior_root, arm)
            ),
            "task_contract": _index_relative(
                index_path, args.prior_root / "task_context.json"
            ),
            "workspace": _index_relative(index_path, Path(summary["workspace"])),
            "workspace_audit": _index_relative(
                index_path, Path(summary["workspace_audit"])
            ),
        }
        if arm == "STRUCTURED_PRIOR":
            row["visible_prior"] = _index_relative(
                index_path, args.prior_root / "AGENTS.md"
            )
        elif arm == "FREE_TEXT":
            row["visible_prior"] = _index_relative(
                index_path, args.prior_root / "free_text_prior.md"
            )
            row["structured_reference"] = _index_relative(
                index_path, args.prior_root / "AGENTS.md"
            )
        runs.append(row)
    payload = {"runs": runs}
    atomic_write_json(index_path, payload)
    return index_path, payload


def aggregate_process_metrics(args: argparse.Namespace, index_path: Path) -> dict[str, Any]:
    output_dir = args.output_root / "information_efficiency"
    stdout_path = args.output_root / "information_efficiency_stdout.log"
    stderr_path = args.output_root / "information_efficiency_stderr.log"
    command = [
        sys.executable,
        str(ROOT / "scripts" / "aggregate_information_efficiency.py"),
        str(index_path),
        "--output-dir",
        str(output_dir),
        "--require-matched",
        "--require-frozen-artifacts",
        "--overwrite",
    ]
    process = subprocess.run(
        command,
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=300,
    )
    stdout_path.write_text(process.stdout, encoding="utf-8")
    stderr_path.write_text(process.stderr, encoding="utf-8")
    if process.returncode != 0:
        raise ValueError(
            "information-efficiency aggregation failed: "
            + (process.stderr.strip() or process.stdout.strip())
        )
    return parse_json_line(process.stdout)


def run_experiment(
    args: argparse.Namespace,
    *,
    proposal_provider: ProposalProvider | None = None,
) -> dict[str, Any]:
    """Run the v3 round-major, order-balanced search contract."""

    if getattr(args, "final_composition_round", False) and args.rounds < 2:
        raise ValueError("--final-composition-round requires at least two rounds")
    if (
        args.repeats % len(ARM_ORDER_BLOCK) != 0
        and not getattr(args, "allow_incomplete_order_block", False)
    ):
        raise ValueError(
            f"--repeats must be a multiple of {len(ARM_ORDER_BLOCK)} to balance all "
            "arm-order permutations; use --allow-incomplete-order-block only for smoke tests"
        )
    if not namespace_available():
        raise ValueError("Linux user/mount/network namespaces are unavailable")
    _, prior_checks = validate_prior_inputs(args.prior_root)
    plan = initialize_or_resume(args, prior_checks)
    if getattr(args, "freeze_only", False):
        payload = {
            "status": "frozen",
            "freeze_hash": plan["freeze_hash"],
            "search_plan": str(args.output_root / "search_plan.json"),
            "public_score_opened": False,
            "order_balance": plan["order_balance"],
        }
        print(json.dumps(payload, sort_keys=True), flush=True)
        return payload

    cpus = list(plan["cpu"]["affinity"])
    task_instructions = (args.task_workspace / "AGENTS.md").read_text(encoding="utf-8")
    provider = proposal_provider or CodexProposalProvider(
        codex_bin=args.codex_bin,
        model=args.model,
        reasoning_effort=args.reasoning_effort,
        timeout_seconds=args.proposal_timeout,
        schema_path=args.proposal_schema,
    )
    print(
        f"frozen interleaved search: {args.repeats} repeats x "
        f"{len(ARMS)} arms x {args.rounds} rounds",
        flush=True,
    )
    baseline_by_repeat: dict[int, dict[str, Any]] = {}
    audits_by_repeat: dict[int, dict[str, Path]] = {}
    for schedule_row in plan["schedule"]:
        repeat = int(schedule_row["repeat"])
        baseline = ensure_repeat_baseline(
            args=args,
            schedule_row=schedule_row,
            cpus=cpus,
        )
        baseline_by_repeat[repeat] = baseline
        audits_by_repeat[repeat] = stage_repeat_arms(
            args=args,
            schedule_row=schedule_row,
            baseline_payload=baseline,
        )

    for round_index in range(1, args.rounds + 1):
        for schedule_row in plan["schedule"]:
            repeat = int(schedule_row["repeat"])
            for arm in schedule_row["arm_order"]:
                run_one_round(
                    args=args,
                    plan=plan,
                    schedule_row=schedule_row,
                    arm=arm,
                    round_index=round_index,
                    baseline_payload=baseline_by_repeat[repeat],
                    provider=provider,
                    cpus=cpus,
                    task_instructions=task_instructions,
                )

    summaries: list[dict[str, Any]] = []
    for schedule_row in plan["schedule"]:
        repeat = int(schedule_row["repeat"])
        for arm in ARMS:
            summaries.append(
                finalize_arm_run(
                    args=args,
                    plan=plan,
                    schedule_row=schedule_row,
                    arm=arm,
                    baseline_payload=baseline_by_repeat[repeat],
                    audit_path=audits_by_repeat[repeat][arm],
                )
            )

    expected = args.repeats * len(ARMS)
    if len(summaries) != expected:
        raise ValueError(f"search ended with {len(summaries)} of {expected} arm summaries")
    index_path, _ = materialize_process_index(args=args, summaries=summaries)
    process_report = aggregate_process_metrics(args, index_path)
    summary_paths = sorted(
        (args.output_root / "runs").glob("repeat-*/*/run_summary.json")
    )
    process_paths = sorted(
        [
            index_path,
            *args.output_root.glob("runs/repeat-*/*/process_trace.json"),
            *args.output_root.glob("runs/repeat-*/*/belief_ledger.json"),
            *(args.output_root / "information_efficiency").glob("*"),
        ]
    )
    completion = {
        "contract_version": SEARCH_VERSION,
        "status": "complete",
        "freeze_hash": plan["freeze_hash"],
        "completed_arm_count": len(summaries),
        "expected_arm_count": expected,
        "completed_proposal_count": args.repeats * len(ARMS) * args.rounds,
        "execution_topology": plan["execution_topology"],
        "order_balance": plan["order_balance"],
        "hidden_endpoint_opened": False,
        "process_contract_gate_pass": bool(process_report.get("contract_gate_pass")),
        "run_summary_hashes": {
            path.relative_to(args.output_root).as_posix(): sha256_file(path)
            for path in summary_paths
        },
        "process_artifact_hashes": {
            path.relative_to(args.output_root).as_posix(): sha256_file(path)
            for path in process_paths
            if path.is_file()
        },
    }
    atomic_write_json(args.output_root / "search_complete.json", completion)
    print(json.dumps(completion, sort_keys=True), flush=True)
    return completion


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-workspace", type=Path, default=DEFAULT_TASK_WORKSPACE)
    parser.add_argument(
        "--calibration-bundle", type=Path, default=DEFAULT_CALIBRATION_BUNDLE
    )
    parser.add_argument("--prior-root", type=Path, default=DEFAULT_PRIOR_ROOT)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    parser.add_argument("--proposal-schema", type=Path, default=DEFAULT_SCHEMA)
    parser.add_argument(
        "--preregistration",
        type=Path,
        default=DEFAULT_PREREGISTRATION,
    )
    parser.add_argument("--repeats", type=int, default=6)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument(
        "--final-composition-round",
        action="store_true",
        help="Reserve the final round for arm-invariant joint exploitation.",
    )
    parser.add_argument("--candidate-timeout", type=int, default=180)
    parser.add_argument("--proposal-timeout", type=int, default=900)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument("--reasoning-effort", default="medium")
    parser.add_argument("--codex-bin", default="codex")
    parser.add_argument("--freeze-only", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument(
        "--allow-incomplete-order-block",
        action="store_true",
        help="Allow an unbalanced repeat count for infrastructure smoke tests only.",
    )
    args = parser.parse_args(argv)
    for name in ["repeats", "rounds", "candidate_timeout", "proposal_timeout", "threads"]:
        if getattr(args, name) < 1:
            parser.error(f"--{name.replace('_', '-')} must be positive")
    args.task_workspace = args.task_workspace.expanduser().resolve()
    args.calibration_bundle = args.calibration_bundle.expanduser().resolve()
    args.prior_root = args.prior_root.expanduser().resolve()
    args.output_root = args.output_root.expanduser().resolve()
    args.proposal_schema = args.proposal_schema.expanduser().resolve()
    args.preregistration = args.preregistration.expanduser().resolve()
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        run_experiment(args)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return fail(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
