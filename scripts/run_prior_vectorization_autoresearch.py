#!/usr/bin/env python3
"""Run a frozen four-arm adaptive-prior autoresearch search on vectorization."""

from __future__ import annotations

import argparse
import ast
import itertools
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

try:
    from scripts.adaptive_prior import (
        initial_candidate_portfolio,
        initial_runtime_state,
        render_planning_view,
        validate_candidate_portfolio,
        validate_runtime_state,
    )
    from scripts.build_public_feedback_envelope import (
        build_envelope,
        validate_adapter_config,
        validate_benchmark_feedback,
    )
    from scripts.prior_protocol import (
        high_risk_text_findings,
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
    from scripts.prior_study import (
        apply_study_feedback,
        initial_feedback_binding,
        initial_public_state,
        render_public_state,
        validate_feedback_binding,
        validate_public_state,
    )
    from scripts.run_prior_yelp_autoresearch import (
        CodexProposalProvider,
        PROVIDER_SCHEMA_OMITTED_KEYWORDS,
        ProposalProvider,
        ProposalResult,
        SequenceProposalProvider,
        isolated_python_runtime,
        provider_transport_schema,
    )
except ModuleNotFoundError:
    from adaptive_prior import (
        initial_candidate_portfolio,
        initial_runtime_state,
        render_planning_view,
        validate_candidate_portfolio,
        validate_runtime_state,
    )
    from build_public_feedback_envelope import (
        build_envelope,
        validate_adapter_config,
        validate_benchmark_feedback,
    )
    from prior_protocol import (
        high_risk_text_findings,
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
    from prior_study import (
        apply_study_feedback,
        initial_feedback_binding,
        initial_public_state,
        render_public_state,
        validate_feedback_binding,
        validate_public_state,
    )
    from run_prior_yelp_autoresearch import (
        CodexProposalProvider,
        PROVIDER_SCHEMA_OMITTED_KEYWORDS,
        ProposalProvider,
        ProposalResult,
        SequenceProposalProvider,
        isolated_python_runtime,
        provider_transport_schema,
    )


ROOT = Path(__file__).resolve().parents[1]
SEARCH_VERSION = "egab.vectorization_autoresearch_search.v1"
ROUND_VERSION = "egab.vectorization_autoresearch_round.v1"
SUMMARY_VERSION = "egab.vectorization_autoresearch_summary.v1"
TASK_ID = "mlagentbench-hardened__vectorization-v1"
ARMS = ("NATIVE", "EVIDENCE_PROSE", "STATIC_CARDS", "ADAPTIVE_PRIOR")
ARM_ORDER_BLOCK = tuple(itertools.permutations(ARMS))
CARD_IDS = {"V001", "V002", "V003"}
ADAPTER_ID = "mlagentbench-vectorization-public-v1"
ADAPTER_VERSION = "1.0.0"


def locate_asset_root() -> Path:
    relative = Path("assets/confirmatory_tasks/mlagentbench-vectorization")
    for base in [ROOT, Path(sys.prefix).resolve()]:
        candidate = base / relative
        if (
            (candidate / "agent_workspace" / "public_check.py").is_file()
            and (candidate / "prior_v1" / "prior_cards.json").is_file()
        ):
            return candidate
    raise FileNotFoundError("installed vectorization autoresearch assets are incomplete")


ASSET_ROOT = locate_asset_root()
DEFAULT_TASK_WORKSPACE = ASSET_ROOT / "agent_workspace"
DEFAULT_PRIOR_ROOT = ASSET_ROOT / "prior_v1"
DEFAULT_OUTPUT_ROOT = ROOT / "artifacts" / "vectorization-autoresearch-pilot-v1"
DEFAULT_SCHEMA = ROOT / "schemas" / "vectorization_autoresearch_proposal.schema.json"
DEFAULT_PREREGISTRATION = ROOT / "history" / "docs" / "vectorization-autoresearch-preregistration.md"
ADAPTER_SCRIPT = ROOT / "scripts" / "build_public_feedback_envelope.py"

PROPOSAL_FIELDS = {
    "hypothesis",
    "rival",
    "expected_observation",
    "change_summary",
    "changed_dimensions",
    "target_card_ids",
    "solution_py",
}
ALLOWED_IMPORT_ROOTS = {"__future__", "typing", "numpy"}
FORBIDDEN_CALLS = {
    "__import__",
    "breakpoint",
    "compile",
    "delattr",
    "eval",
    "exec",
    "getattr",
    "globals",
    "input",
    "locals",
    "open",
    "setattr",
    "vars",
}
FORBIDDEN_SOURCE_TEXT = {
    "../": "parent-directory traversal",
    "..\\": "parent-directory traversal",
    "/etc/": "system path",
    "/home/": "home path",
    "/proc/": "process path",
    "/root/": "root path",
    "/workspace": "host workspace path",
    "http://": "network locator",
    "https://": "network locator",
    "verifier_bundle": "sealed evaluation directory name",
}


def fail(message: str) -> int:
    print(json.dumps({"status": "failed", "errors": [message]}, sort_keys=True))
    return 1


def atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    write_json(temporary, payload)
    temporary.replace(path)


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def parse_json_line(text: str) -> dict[str, Any]:
    for line in reversed(text.splitlines()):
        if not line.strip():
            continue
        payload = json.loads(line)
        if not isinstance(payload, dict):
            raise ValueError("last JSON line is not an object")
        return payload
    raise ValueError("command emitted no JSON object")


def arm_slug(arm: str) -> str:
    return arm.lower().replace("_", "-")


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
    return {
        "permutation_block_size": len(ARM_ORDER_BLOCK),
        "complete_permutation_blocks": repeats // len(ARM_ORDER_BLOCK),
        "remainder_repeats": repeats % len(ARM_ORDER_BLOCK),
        "fully_pairwise_balanced": repeats % len(ARM_ORDER_BLOCK) == 0,
        "pairwise_precedence_counts": pair_counts,
        "position_counts": {
            arm: [
                sum(order[position] == arm for order in orders)
                for position in range(len(ARMS))
            ]
            for arm in ARMS
        },
    }


def namespace_available() -> bool:
    result = subprocess.run(
        ["unshare", "--user", "--map-root-user", "--mount", "--net", "true"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return result.returncode == 0


def selected_cpus(count: int) -> list[int]:
    available = sorted(os.sched_getaffinity(0))
    if not available:
        raise ValueError("no CPUs are available to the runner")
    return available[: min(count, len(available))]


def runtime_versions() -> dict[str, str]:
    try:
        import numpy
    except ModuleNotFoundError as exc:
        raise ValueError("NumPy is required to freeze or run vectorization autoresearch") from exc
    return {
        "python_implementation": platform.python_implementation(),
        "python_version": platform.python_version(),
        "numpy_version": numpy.__version__,
        "platform": platform.platform(),
        "machine": platform.machine(),
    }


def assignment_root(target: ast.expr) -> str | None:
    while isinstance(target, (ast.Attribute, ast.Subscript)):
        target = target.value
    return target.id if isinstance(target, ast.Name) else None


def validate_solution_source(source: str) -> list[str]:
    errors: list[str] = []
    if len(source.encode("utf-8")) > 120_000:
        errors.append("solution.py exceeds 120000 UTF-8 bytes")
    if "\x00" in source:
        errors.append("solution.py contains a NUL byte")
    lowered = source.lower()
    for marker, description in FORBIDDEN_SOURCE_TEXT.items():
        if marker in lowered:
            errors.append(f"solution.py contains forbidden {description}: {marker}")
    try:
        tree = ast.parse(source, filename="solution.py")
    except SyntaxError as exc:
        errors.append(f"solution.py syntax error: {exc.msg} at line {exc.lineno}")
        return sorted(set(errors))
    try:
        compile(tree, "solution.py", "exec")
    except (SyntaxError, ValueError) as exc:
        errors.append(f"solution.py cannot compile: {exc}")
    numpy_aliases = {"np", "numpy"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".", 1)[0] == "numpy":
                    numpy_aliases.add(alias.asname or alias.name.split(".", 1)[0])
    conv_class: ast.ClassDef | None = None
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".", 1)[0]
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
                errors.append(f"forbidden dynamic or filesystem call: {node.func.id}")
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
        elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.Delete)):
            targets: list[ast.expr]
            if isinstance(node, ast.Assign):
                targets = list(node.targets)
            elif isinstance(node, ast.Delete):
                targets = list(node.targets)
            else:
                targets = [node.target]
            if any(assignment_root(target) in numpy_aliases for target in targets):
                errors.append("assignment to NumPy module state is prohibited")
        if isinstance(node, ast.ClassDef) and node.name == "Conv2DLayer":
            conv_class = node
    if conv_class is None:
        errors.append("solution.py must define Conv2DLayer")
    else:
        methods = {
            node.name for node in conv_class.body if isinstance(node, ast.FunctionDef)
        }
        for method in ["__init__", "forward"]:
            if method not in methods:
                errors.append(f"Conv2DLayer must define {method}()")
    return sorted(set(errors))


def validate_proposal(payload: Any, *, arm: str) -> list[str]:
    if not isinstance(payload, dict):
        return ["proposal must be a JSON object"]
    errors: list[str] = []
    if set(payload) != PROPOSAL_FIELDS:
        errors.append(f"proposal fields must be exactly {sorted(PROPOSAL_FIELDS)}")
    for field in ["hypothesis", "rival", "expected_observation", "change_summary"]:
        value = payload.get(field)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"proposal.{field} must be a non-empty string")
        elif len(value) > 1200:
            errors.append(f"proposal.{field} exceeds 1200 characters")
    dimensions = payload.get("changed_dimensions")
    if (
        not isinstance(dimensions, list)
        or not dimensions
        or len(dimensions) > 12
        or any(not isinstance(value, str) or not value.strip() for value in dimensions)
        or len(dimensions) != len(set(dimensions))
    ):
        errors.append("proposal.changed_dimensions must contain 1-12 unique strings")
    targets = payload.get("target_card_ids")
    if (
        not isinstance(targets, list)
        or len(targets) > 3
        or any(not isinstance(value, str) for value in targets)
        or len(targets) != len(set(targets))
        or not set(targets).issubset(CARD_IDS)
    ):
        errors.append("proposal.target_card_ids must contain only unique frozen card IDs")
    elif arm != "ADAPTIVE_PRIOR" and targets:
        errors.append("control-arm proposal.target_card_ids must be empty")
    source = payload.get("solution_py")
    if not isinstance(source, str) or not source.strip():
        errors.append("proposal.solution_py must be a non-empty string")
    else:
        errors.extend(validate_solution_source(source))
    errors.extend(high_risk_text_findings(payload, "proposal"))
    return sorted(set(errors))


def safe_targets(payload: Any, arm: str) -> list[str]:
    if arm != "ADAPTIVE_PRIOR" or not isinstance(payload, dict):
        return []
    targets = payload.get("target_card_ids")
    if not isinstance(targets, list):
        return []
    if len(targets) != len(set(targets)) or not set(targets).issubset(CARD_IDS):
        return []
    return list(targets)


def immutable_inventory(workspace: Path) -> dict[str, str]:
    inventory: dict[str, str] = {}
    for path in sorted(workspace.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        relative = path.relative_to(workspace)
        if relative.name == "solution.py" or "__pycache__" in relative.parts:
            continue
        inventory[relative.as_posix()] = sha256_file(path)
    return inventory


def fixed_environment() -> dict[str, str]:
    environment = {
        "HOME": "/mnt/task",
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "PYTHONHASHSEED": "0",
        "PYTHONDONTWRITEBYTECODE": "1",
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
        environment[name] = "1"
    return environment


def isolated_checker_command(
    workspace: Path,
    *,
    cpus: list[int],
    timeout_seconds: int,
    checker_args: list[str],
) -> list[str]:
    try:
        import numpy
    except ModuleNotFoundError as exc:
        raise ValueError("NumPy is required to execute the vectorization public checker") from exc
    site_packages = Path(numpy.__file__).resolve().parents[1]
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
mount -t tmpfs -o size=256m tmpfs /tmp
for hidden in /root /home /workspace; do
  if [ -d "$hidden" ]; then mount -t tmpfs -o size=4m tmpfs "$hidden"; fi
done
cd /mnt/task
export PYTHONHOME=/mnt/python
export PYTHONPATH=/mnt/site-packages
python_bin="$4"
shift 4
exec "$python_bin" public_check.py "$@"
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
        "egab-vectorization-public-check",
        str(workspace.resolve()),
        str(site_packages),
        str(runtime_root),
        python_bin,
        *checker_args,
    ]


def run_checker_once(
    workspace: Path,
    *,
    cpus: list[int],
    timeout_seconds: int,
    checker_args: list[str],
) -> tuple[int, dict[str, Any] | None, str, str, bool, list[str]]:
    before = immutable_inventory(workspace)
    result = subprocess.run(
        isolated_checker_command(
            workspace,
            cpus=cpus,
            timeout_seconds=timeout_seconds,
            checker_args=checker_args,
        ),
        cwd=workspace,
        env=fixed_environment(),
        stdin=subprocess.DEVNULL,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    after = immutable_inventory(workspace)
    changed = sorted(
        path for path in set(before) | set(after) if before.get(path) != after.get(path)
    )
    try:
        payload = parse_json_line(result.stdout)
    except (json.JSONDecodeError, ValueError):
        payload = None
    return result.returncode, payload, result.stdout, result.stderr, before == after, changed


def checker_args(
    *,
    observation_id: str,
    target_card_ids: list[str],
    finalize: bool = False,
    invalid_reason: str | None = None,
) -> list[str]:
    values = ["--observation-id", observation_id]
    if finalize:
        values.append("--finalize")
    if invalid_reason is not None:
        values.extend(["--invalid-reason", invalid_reason])
    for card_id in target_card_ids:
        values.extend(["--target-card-id", card_id])
    return values


def execute_public_observation(
    workspace: Path,
    *,
    cpus: list[int],
    timeout_seconds: int,
    observation_id: str,
    target_card_ids: list[str],
    output_dir: Path,
    invalid_reason: str | None = None,
    finalize: bool = False,
    trusted_checker: Path | None = None,
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    code, payload, stdout, stderr, protected, changed = run_checker_once(
        workspace,
        cpus=cpus,
        timeout_seconds=timeout_seconds,
        checker_args=checker_args(
            observation_id=observation_id,
            target_card_ids=target_card_ids,
            finalize=finalize,
            invalid_reason=invalid_reason,
        ),
    )
    if invalid_reason is None and (payload is None or not protected):
        if trusted_checker is not None:
            shutil.copy2(trusted_checker, workspace / "public_check.py")
        code, payload, retry_stdout, retry_stderr, protected, retry_changed = run_checker_once(
            workspace,
            cpus=cpus,
            timeout_seconds=timeout_seconds,
            checker_args=checker_args(
                observation_id=observation_id,
                target_card_ids=target_card_ids,
                invalid_reason="candidate public execution failed integrity checks",
            ),
        )
        stdout += "\n<normalized-invalid-retry>\n" + retry_stdout
        stderr += "\n<normalized-invalid-retry>\n" + retry_stderr
        changed = sorted(set(changed) | set(retry_changed))
    if payload is None:
        raise ValueError("public checker failed to emit normalized feedback")
    feedback_validation = validate_benchmark_feedback(payload)
    if feedback_validation["status"] != "ok":
        raise ValueError(
            "public checker emitted invalid feedback: "
            + "; ".join(feedback_validation["errors"])
        )
    atomic_write_text(output_dir / "checker_stdout.log", stdout)
    atomic_write_text(output_dir / "checker_stderr.log", stderr)
    atomic_write_json(output_dir / "benchmark_public_feedback.json", payload)
    return {
        "returncode": code,
        "wall_seconds": round(time.monotonic() - started, 6),
        "protected_files_unchanged": protected,
        "changed_protected_files": changed,
        "feedback": payload,
        "feedback_hash": sha256_payload(payload),
        "command_contract": {
            "network_namespace": "isolated_no_interfaces",
            "host_workspace_visibility": "tmpfs_hidden",
            "pid_namespace": "isolated",
            "cpu_affinity": cpus,
            "numerical_library_threads": 1,
            "timeout_seconds": timeout_seconds,
        },
    }


def validate_study_inputs(
    task_workspace: Path,
    prior_root: Path,
    *,
    rounds: int,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    required_workspace = ["AGENTS.md", "solution.py", "task_context.json", "public_check.py"]
    missing = [name for name in required_workspace if not (task_workspace / name).is_file()]
    if missing:
        raise ValueError(f"task workspace is missing required files: {missing}")
    source_errors = validate_solution_source(
        (task_workspace / "solution.py").read_text(encoding="utf-8")
    )
    if source_errors:
        raise ValueError("baseline solution failed source validation: " + "; ".join(source_errors))
    task_context = read_json(task_workspace / "task_context.json")
    if task_context.get("task_slug") != "mlagentbench-vectorization-v1":
        raise ValueError("task workspace has an unexpected task contract")
    bundle = read_json(prior_root / "prior_cards.json")
    structured = (prior_root / "AGENTS.md").read_text(encoding="utf-8")
    prose = (prior_root / "free_text_prior.md").read_text(encoding="utf-8")
    checks = {
        "bundle": validate_bundle(bundle),
        "source_snapshots": validate_source_snapshots(bundle, prior_root),
        "structured_manifest": validate_manifest(
            read_json(prior_root / "prior_manifest.json"),
            bundle,
            structured,
            prior_root / "task_context.json",
        ),
        "prose_manifest": validate_free_text_manifest(
            read_json(prior_root / "free_text_manifest.json"),
            bundle,
            prose,
            prior_root / "task_context.json",
            structured,
            0.1,
        ),
        "native_manifest": validate_native_manifest(
            read_json(prior_root / "native_manifest.json"),
            bundle,
            prior_root / "task_context.json",
        ),
    }
    failed = [name for name, result in checks.items() if result.get("status") != "ok"]
    if failed:
        raise ValueError(f"frozen prior validation failed: {failed}")
    if bundle.get("task_id") != TASK_ID:
        raise ValueError("prior bundle task_id does not match vectorization task")
    if bundle.get("review", {}).get("status") != "proxy_reviewed":
        raise ValueError("no-human-review study requires an explicit proxy_reviewed prior")
    if int(bundle.get("runtime", {}).get("budget", 0)) < rounds:
        raise ValueError("requested candidate rounds exceed the frozen prior budget")
    if (task_workspace / "task_context.json").read_bytes() != (
        prior_root / "task_context.json"
    ).read_bytes():
        raise ValueError("task and prior task contracts differ")
    adapter = read_json(prior_root / "public_feedback_adapter.json")
    adapter_check = validate_adapter_config(adapter)
    if adapter_check["status"] != "ok":
        raise ValueError("public feedback adapter config is invalid")
    if adapter.get("public_feedback_source_hash") != sha256_file(
        task_workspace / "public_check.py"
    ):
        raise ValueError("public checker does not match frozen adapter configuration")
    if {row.get("card_id") for row in adapter.get("card_rules", [])} != CARD_IDS:
        raise ValueError("public feedback adapter does not cover frozen cards exactly")
    return bundle, adapter, checks


def source_hashes(task_workspace: Path) -> dict[str, str]:
    return {
        name: sha256_file(task_workspace / name)
        for name in ["AGENTS.md", "solution.py", "task_context.json", "public_check.py"]
    }


def prior_hashes(prior_root: Path) -> dict[str, str]:
    names = [
        "AGENTS.md",
        "free_text_manifest.json",
        "free_text_prior.md",
        "native_manifest.json",
        "prior_cards.json",
        "prior_manifest.json",
        "public_feedback_adapter.json",
        "task_context.json",
    ]
    return {name: sha256_file(prior_root / name) for name in names}


def prepare_plan(args: argparse.Namespace, checks: dict[str, Any]) -> dict[str, Any]:
    if not args.preregistration.is_file():
        raise ValueError(f"preregistration file is missing: {args.preregistration}")
    cpus = selected_cpus(args.cpus)
    schedule = [
        {
            "repeat": repeat,
            "repeat_label": f"vectorization-prompt-label-{repeat:02d}",
            "arm_order": arm_order(repeat),
        }
        for repeat in range(1, args.repeats + 1)
    ]
    payload = {
        "contract_version": SEARCH_VERSION,
        "status": "frozen_before_model_proposals",
        "task_id": TASK_ID,
        "benchmark_claim_boundary": (
            "Single hardened MLAgentBench-derived task; not an official leaderboard "
            "result or evidence of broad scientific-agent generalization."
        ),
        "preregistration": {
            "path": str(args.preregistration),
            "sha256": sha256_file(args.preregistration),
        },
        "human_review_gate": "waived_by_user",
        "prior_review_status": "proxy_reviewed",
        "arms": list(ARMS),
        "primary_comparison": "ADAPTIVE_PRIOR - STATIC_CARDS",
        "secondary_comparisons": [
            "STATIC_CARDS - EVIDENCE_PROSE",
            "EVIDENCE_PROSE - NATIVE",
            "ADAPTIVE_PRIOR - NATIVE",
        ],
        "repeats": args.repeats,
        "rounds_per_arm": args.rounds,
        "proposal_count": args.repeats * len(ARMS) * args.rounds,
        "execution_topology": "round_major_interleaved_within_repeat",
        "arm_staging": "all_four_arms_staged_before_round_1",
        "order_balance": order_balance_report(args.repeats),
        "proposal_sampling_seed_control": "unavailable",
        "repeat_label_semantics": "artifact_pairing_only",
        "strict_keep_rule": (
            "all public correctness checks pass and candidate public score is "
            "strictly greater than incumbent public score"
        ),
        "candidate_timeout_seconds": args.candidate_timeout,
        "proposal_timeout_seconds": args.proposal_timeout,
        "proposal_attempts": args.proposal_attempts,
        "proposal_retry_delay_seconds": args.proposal_retry_delay,
        "model": args.model,
        "reasoning_effort": args.reasoning_effort,
        "codex_cli": shutil.which(args.codex_bin),
        "proposal_contract": {
            "runner_hash": sha256_file(Path(__file__).resolve()),
            "json_schema_hash": sha256_file(args.proposal_schema),
            "provider_transport_json_schema_hash": sha256_payload(
                provider_transport_schema(read_json(args.proposal_schema))
            ),
            "provider_transport_omitted_keywords": sorted(
                PROVIDER_SCHEMA_OMITTED_KEYWORDS
            ),
            "complete_solution_py": True,
            "tools_disabled": True,
            "sandbox": "read-only",
            "ephemeral": True,
            "host_workspace_hidden_from_proposal_process": True,
        },
        "candidate_isolation": {
            "network_namespace": "no interfaces",
            "host_workspace_visibility": "tmpfs hidden",
            "pid_namespace": "isolated",
            "immutable_file_hash_check": True,
            "credentials_in_environment": False,
        },
        "cpu": {
            "affinity": cpus,
            "process_count": args.cpus,
            "numerical_library_threads": 1,
        },
        "environment": runtime_versions(),
        "source_workspace_hashes": source_hashes(args.task_workspace),
        "frozen_prior_hashes": prior_hashes(args.prior_root),
        "adapter_executable_hash": sha256_file(ADAPTER_SCRIPT),
        "proposal_schema_path": str(args.proposal_schema),
        "prior_validation": checks,
        "schedule": schedule,
        "endpoint_policy": (
            "Search accepts no endpoint-evaluator argument and records no endpoint result. "
            "A separate post-completion command is required."
        ),
    }
    external_provider = getattr(args, "proposal_provider_metadata", None)
    if external_provider is not None:
        payload["proposal_provider"] = external_provider
        payload["codex_cli"] = None
        payload["reasoning_effort"] = "not_exposed"
        payload["proposal_contract"].update({
            "sandbox": "remote_prompt_only",
            "provider_transport": "chat_completions_schema_in_prompt",
            "provider_transport_json_schema_hash": sha256_file(args.proposal_schema),
            "provider_transport_omitted_keywords": [],
        })
    payload["freeze_hash"] = sha256_payload(payload)
    return payload


def initialize_or_resume(args: argparse.Namespace, checks: dict[str, Any]) -> dict[str, Any]:
    proposed = prepare_plan(args, checks)
    plan_path = args.output_root / "search_plan.json"
    if args.output_root.exists():
        if not args.resume:
            raise ValueError(f"output root exists; pass --resume: {args.output_root}")
        if not plan_path.is_file():
            raise ValueError("cannot resume without search_plan.json")
        frozen = read_json(plan_path)
        if getattr(args, "execution_amendment", None) is not None:
            amendment = read_json(args.execution_amendment)
            if amendment.get("contract_version") != "egab.vectorization_transport_continuation.v1":
                raise ValueError("unsupported vectorization execution amendment")
            if amendment.get("search_root") != str(args.output_root) or amendment.get("freeze_hash") != frozen["freeze_hash"]:
                raise ValueError("execution amendment does not match search root or freeze")
            if amendment.get("original_plan_sha256") != sha256_file(plan_path):
                raise ValueError("execution amendment original plan hash differs")
            if amendment.get("transport_failure_policy") != "consume_slot_preserve_incumbent_no_retry" or args.proposal_attempts != 1:
                raise ValueError("execution amendment requires one request per slot without retries")
            effective_provider = proposed.get("proposal_provider")
            if effective_provider != amendment.get("effective_proposal_provider"):
                raise ValueError("execution amendment effective provider differs")
            original_provider = dict(frozen["proposal_provider"])
            allowed_provider = dict(effective_provider)
            allowed_provider.pop("wall_deadline_seconds", None)
            allowed_provider["adapter_sha256"] = original_provider["adapter_sha256"]
            if allowed_provider != original_provider or effective_provider.get("wall_deadline_seconds") != original_provider["timeout_seconds"]:
                raise ValueError("execution amendment changes parameters beyond deadline and provider source")
            document = amendment["amendment"]
            if sha256_file(Path(document["path"])) != document["sha256"]:
                raise ValueError("execution amendment document hash differs")
            for path, expected in amendment["patched_source_hashes"].items():
                if sha256_file(Path(path)) != expected:
                    raise ValueError("execution amendment source hash differs")
            if proposed["proposal_contract"]["runner_hash"] != amendment.get("effective_runner_sha256"):
                raise ValueError("execution amendment effective runner differs")
            proposed["proposal_contract"]["runner_hash"] = frozen["proposal_contract"]["runner_hash"]
            proposed["proposal_provider"] = frozen["proposal_provider"]
            proposed["freeze_hash"] = sha256_payload({key: value for key, value in proposed.items() if key != "freeze_hash"})
            if proposed != frozen:
                raise ValueError("amended resume changes the frozen plan beyond approved transport handling")
            persisted = args.output_root / "execution_amendment.json"
            if persisted.is_file() and read_json(persisted) != amendment:
                raise ValueError("persisted execution amendment differs")
            if not persisted.is_file():
                atomic_write_json(persisted, amendment)
            args.consume_transport_failures = True
        if frozen != proposed:
            raise ValueError("resume configuration differs from the frozen search plan")
        return frozen
    if getattr(args, "execution_amendment", None) is not None:
        raise ValueError("execution amendment requires an existing frozen search")
    args.output_root.mkdir(parents=True)
    atomic_write_json(plan_path, proposed)
    return proposed


def clean_copy(source: Path, destination: Path) -> None:
    shutil.copytree(
        source,
        destination,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "submission.csv"),
    )


def arm_paths(args: argparse.Namespace, repeat: int, arm: str) -> dict[str, Path]:
    root = args.output_root / "runs" / f"repeat-{repeat:02d}" / arm_slug(arm)
    return {
        "root": root,
        "workspace": root / "workspace",
        "public": root / "public",
        "binding": root / "feedback-binding",
        "adaptive": root / "adaptive",
    }


def validate_arm_scaffold(
    paths: dict[str, Path],
    *,
    arm: str,
    source: dict[str, str],
) -> None:
    for name in ["AGENTS.md", "public_check.py", "task_context.json", "solution.py"]:
        if not (paths["workspace"] / name).is_file():
            raise ValueError(f"staged {arm} workspace is missing {name}")
    for protected in ["AGENTS.md", "public_check.py", "task_context.json"]:
        if sha256_file(paths["workspace"] / protected) != source[protected]:
            raise ValueError(f"staged {arm} workspace changed protected file {protected}")
    if any("verifier_bundle" in path.parts for path in paths["root"].rglob("*")):
        raise ValueError(f"staged {arm} workspace contains a sealed evaluation path")
    state = read_json(paths["public"] / "public_run_state.json")
    binding = read_json(paths["binding"] / "public_feedback_binding.json")
    runtime = portfolio = None
    if arm == "ADAPTIVE_PRIOR":
        runtime = read_json(paths["adaptive"] / "prior_runtime_state.json")
        portfolio = read_json(paths["adaptive"] / "candidate_portfolio.json")
    elif paths["adaptive"].exists():
        raise ValueError(f"control arm {arm} contains adaptive runtime artifacts")
    errors = validate_public_state(state)["errors"]
    errors.extend(
        validate_feedback_binding(
            binding,
            state=state,
            runtime_state=runtime,
            portfolio=portfolio,
        )["errors"]
    )
    if errors:
        raise ValueError(f"staged {arm} state failed validation: {'; '.join(errors)}")


def initialize_arm(
    args: argparse.Namespace,
    *,
    plan: dict[str, Any],
    schedule_row: dict[str, Any],
    arm: str,
    baseline_score: float,
) -> None:
    repeat = int(schedule_row["repeat"])
    paths = arm_paths(args, repeat, arm)
    if paths["root"].exists():
        validate_arm_scaffold(
            paths,
            arm=arm,
            source=plan["source_workspace_hashes"],
        )
        return
    paths["root"].mkdir(parents=True)
    clean_copy(args.task_workspace, paths["workspace"])
    paths["public"].mkdir()
    paths["binding"].mkdir()
    baseline_hash = sha256_file(paths["workspace"] / "solution.py")
    bundle = read_json(args.prior_root / "prior_cards.json")
    manifest = read_json(args.prior_root / "prior_manifest.json")
    runtime = portfolio = None
    if arm == "ADAPTIVE_PRIOR":
        paths["adaptive"].mkdir()
        portfolio = initial_candidate_portfolio(
            bundle,
            manifest,
            score_direction="higher",
            baseline_score=baseline_score,
            baseline_artifact_ref="workspace/solution.py",
            baseline_artifact_hash=baseline_hash,
        )
        runtime = initial_runtime_state(bundle, manifest, portfolio)
        atomic_write_json(paths["adaptive"] / "candidate_portfolio.json", portfolio)
        atomic_write_json(paths["adaptive"] / "prior_runtime_state.json", runtime)
        atomic_write_text(
            paths["adaptive"] / "prior_planning_view.md",
            render_planning_view(runtime, portfolio),
        )
    run_id = f"vectorization-autoresearch-repeat-{repeat:02d}"
    state = initial_public_state(
        task_id=TASK_ID,
        run_id=run_id,
        budget=float(bundle["runtime"]["budget"]),
        budget_unit=bundle["runtime"]["budget_unit"],
        score_direction="higher",
        baseline_score=baseline_score,
        baseline_artifact_ref="workspace/solution.py",
        baseline_artifact_hash=baseline_hash,
    )
    adapter = read_json(args.prior_root / "public_feedback_adapter.json")
    binding = initial_feedback_binding(
        state,
        arm=arm,
        adapter_id=adapter["adapter_id"],
        adapter_version=adapter["adapter_version"],
        executable_hash=plan["adapter_executable_hash"],
        configuration_hash=plan["frozen_prior_hashes"]["public_feedback_adapter.json"],
        runtime_state=runtime,
        portfolio=portfolio,
    )
    atomic_write_json(paths["public"] / "public_run_state.json", state)
    atomic_write_text(paths["public"] / "public_run_state.md", render_public_state(state))
    atomic_write_json(paths["binding"] / "public_feedback_binding.json", binding)
    validate_arm_scaffold(paths, arm=arm, source=plan["source_workspace_hashes"])


def ensure_repeat_baseline(
    args: argparse.Namespace,
    *,
    plan: dict[str, Any],
    schedule_row: dict[str, Any],
) -> dict[str, Any]:
    repeat = int(schedule_row["repeat"])
    baseline_dir = args.output_root / "runs" / f"repeat-{repeat:02d}" / "shared-baseline"
    result_path = baseline_dir / "baseline_result.json"
    if result_path.is_file():
        result = read_json(result_path)
        if result.get("freeze_hash") != plan["freeze_hash"]:
            raise ValueError("persisted baseline does not match frozen plan")
        return result
    baseline_dir.mkdir(parents=True, exist_ok=True)
    execution = execute_public_observation(
        args.task_workspace,
        cpus=list(plan["cpu"]["affinity"]),
        timeout_seconds=args.candidate_timeout,
        observation_id=f"repeat-{repeat:02d}-baseline",
        target_card_ids=[],
        output_dir=baseline_dir,
    )
    feedback = execution["feedback"]
    if (
        feedback.get("observation_quality") != "valid"
        or feedback.get("public_score") is None
        or feedback.get("public_payload", {}).get("correctness", {}).get("all_passed") is not True
    ):
        raise ValueError(f"repeat {repeat} baseline failed frozen public checks")
    result = {
        "contract_version": "egab.vectorization_autoresearch_baseline.v1",
        "freeze_hash": plan["freeze_hash"],
        "repeat": repeat,
        "solution_hash": sha256_file(args.task_workspace / "solution.py"),
        "public_score": feedback["public_score"],
        "feedback_hash": execution["feedback_hash"],
        "execution": execution,
    }
    atomic_write_json(result_path, result)
    return result


def stage_repeat_arms(
    args: argparse.Namespace,
    *,
    plan: dict[str, Any],
    schedule_row: dict[str, Any],
    baseline: dict[str, Any],
) -> None:
    for arm in ARMS:
        initialize_arm(
            args,
            plan=plan,
            schedule_row=schedule_row,
            arm=arm,
            baseline_score=float(baseline["public_score"]),
        )


def planning_document(
    arm: str,
    *,
    prior_root: Path,
    adaptive_root: Path,
) -> tuple[str, str, str]:
    if arm == "EVIDENCE_PROSE":
        return (
            "evidence_prose",
            "free_text_prior.md",
            (prior_root / "free_text_prior.md").read_text(encoding="utf-8"),
        )
    if arm == "STATIC_CARDS":
        return (
            "static_cards",
            "AGENTS.md",
            (prior_root / "AGENTS.md").read_text(encoding="utf-8"),
        )
    if arm == "ADAPTIVE_PRIOR":
        static = (prior_root / "AGENTS.md").read_text(encoding="utf-8")
        adaptive = (adaptive_root / "prior_planning_view.md").read_text(encoding="utf-8")
        return (
            "adaptive_prior",
            "AGENTS.md + prior_planning_view.md",
            f"<static_cards>\n{static}\n</static_cards>\n\n"
            f"<adaptive_planning_state>\n{adaptive}\n</adaptive_planning_state>",
        )
    return "native", "none", ""


def composition_parents(
    state: dict[str, Any],
    *,
    arm_root: Path,
) -> list[tuple[dict[str, Any], str]]:
    eligible = [
        row
        for row in state["candidates"]
        if row["candidate_id"] != state["baseline_candidate_id"]
        and row["status"] in {"incumbent", "retained"}
        and row["artifact_ref"] is not None
    ]
    eligible.sort(
        key=lambda row: (
            row["candidate_id"] != state["incumbent_candidate_id"],
            -int(row["round"]),
        )
    )
    parents: list[tuple[dict[str, Any], str]] = []
    for row in eligible:
        source_path = arm_root / row["artifact_ref"]
        if source_path.is_file() and sha256_file(source_path) == row["artifact_hash"]:
            parents.append((row, source_path.read_text(encoding="utf-8")))
        if len(parents) == 2:
            break
    return parents if len(parents) == 2 else []


def build_prompt(
    *,
    arm: str,
    repeat_label: str,
    round_index: int,
    rounds: int,
    phase: str,
    workspace: Path,
    public_state_view: Path,
    prior_root: Path,
    adaptive_root: Path,
    composition: list[tuple[dict[str, Any], str]],
) -> str:
    _, document_name, document = planning_document(
        arm,
        prior_root=prior_root,
        adaptive_root=adaptive_root,
    )
    optional_prior = (
        f"<planning_prior filename=\"{document_name}\">\n{document}\n</planning_prior>"
        if document
        else "<planning_prior>NONE</planning_prior>"
    )
    if composition:
        composition_text = "\n\n".join(
            f"<composition_parent candidate_id=\"{row['candidate_id']}\">\n"
            f"{source}\n</composition_parent>"
            for row, source in composition
        )
    else:
        composition_text = "NONE"
    target_rule = (
        "You may target only V001, V002, and V003 when the candidate directly tests "
        "those distinctions. Use [] for an outside-prior action."
        if arm == "ADAPTIVE_PRIOR"
        else "Return target_card_ids as []. This condition has no card-indexed feedback."
    )
    return f"""You are proposing exactly one complete solution.py in a fixed-budget autoresearch loop.

Return only the JSON object required by the supplied schema. Do not return a diff or Markdown fence. Do not run tools, access files, browse, or use the network. Everything available for this decision is included below.

The harness statically validates the source, executes the frozen public checker in an isolated process, and keeps the candidate only when every public correctness case passes and correctness-gated paired speedup strictly exceeds the incumbent. Ties are rejected. Final evaluation remains sealed. Static prior text is advisory; task-native public observations override it, and outside-prior implementations remain legal. Do not repeat a change already represented in the public history.

Preserve the Conv2DLayer constructor, attributes, forward API, NHWC semantics, stride, integer padding, optional ReLU, output shape, and float64 behavior. Use only Python, typing, and NumPy imports. Filesystem access, dynamic execution, network access, external processes, NumPy monkeypatching, and dunder introspection are rejected.

Matched repeat label: {repeat_label}
Sampling-seed control: unavailable; the label pairs artifacts only.
Round: {round_index} of {rounds}
Frozen phase: {phase}
Card-target rule: {target_rule}

<task_instructions>
{(workspace / 'AGENTS.md').read_text(encoding='utf-8')}
</task_instructions>

<task_context_json>
{(workspace / 'task_context.json').read_text(encoding='utf-8')}
</task_context_json>

<public_run_state>
{public_state_view.read_text(encoding='utf-8')}
</public_run_state>

{optional_prior}

<composition_parents>
{composition_text}
</composition_parents>

<current_solution_py>
{(workspace / 'solution.py').read_text(encoding='utf-8')}
</current_solution_py>
"""


def request_proposal(
    provider: ProposalProvider,
    *,
    prompt: str,
    round_dir: Path,
    attempts: int,
    retry_delay_seconds: float,
) -> ProposalResult:
    records: list[dict[str, Any]] = []
    final: ProposalResult | None = None
    for attempt in range(1, attempts + 1):
        attempt_dir = round_dir / f"proposal-attempt-{attempt:02d}"
        attempt_dir.mkdir()
        result = provider.propose(prompt, attempt_dir)
        records.append(
            {
                "attempt": attempt,
                "returncode": result.returncode,
                "timed_out": result.timed_out,
                "wall_seconds": result.wall_seconds,
                "error": result.error,
                "payload_present": result.payload is not None,
            }
        )
        final = result
        if result.error is None:
            break
        if attempt < attempts and retry_delay_seconds > 0:
            time.sleep(retry_delay_seconds)
    atomic_write_json(
        round_dir / "proposal_attempts.json",
        {
            "contract_version": "egab.vectorization_proposal_attempts.v1",
            "maximum_attempts": attempts,
            "retry_delay_seconds": retry_delay_seconds,
            "attempts": records,
            "succeeded": final is not None and final.error is None,
        },
    )
    if final is None:
        raise RuntimeError("proposal provider made no attempts")
    return final


def state_inputs(paths: dict[str, Path], arm: str) -> tuple[dict[str, Any], dict[str, Any], Any, Any]:
    state = read_json(paths["public"] / "public_run_state.json")
    binding = read_json(paths["binding"] / "public_feedback_binding.json")
    runtime = portfolio = None
    if arm == "ADAPTIVE_PRIOR":
        runtime = read_json(paths["adaptive"] / "prior_runtime_state.json")
        portfolio = read_json(paths["adaptive"] / "candidate_portfolio.json")
    return state, binding, runtime, portfolio


def archive_incomplete_round(round_dir: Path) -> None:
    if not round_dir.exists():
        return
    suffix = 1
    while True:
        target = round_dir.with_name(f"{round_dir.name}.interrupted-{suffix:02d}")
        if not target.exists():
            os.replace(round_dir, target)
            return
        suffix += 1


def recoverable_transport_error(error: str | None) -> bool:
    return bool(error and (
        error.startswith("Westlake transport failure:")
        or error.startswith("Westlake response envelope failure:")
    ))


def apply_precommit(
    args: argparse.Namespace,
    *,
    plan: dict[str, Any],
    arm: str,
    paths: dict[str, Path],
    round_dir: Path,
    precommit: dict[str, Any],
) -> dict[str, Any]:
    round_index = int(precommit["round"])
    state, binding, runtime, portfolio = state_inputs(paths, arm)
    if state["round"] == round_index - 1:
        envelope = read_json(round_dir / "public_feedback_envelope.json")
        next_state, next_binding, next_runtime, next_portfolio, runtime_event = (
            apply_study_feedback(
                state,
                binding,
                envelope,
                runtime_state=runtime,
                portfolio=portfolio,
            )
        )
        atomic_write_json(paths["public"] / "public_run_state.json", next_state)
        atomic_write_text(
            paths["public"] / "public_run_state.md",
            render_public_state(next_state),
        )
        if next_runtime is not None and next_portfolio is not None and runtime_event is not None:
            atomic_write_json(paths["adaptive"] / "prior_runtime_state.json", next_runtime)
            atomic_write_json(paths["adaptive"] / "candidate_portfolio.json", next_portfolio)
            atomic_write_text(
                paths["adaptive"] / "prior_planning_view.md",
                render_planning_view(next_runtime, next_portfolio),
            )
            atomic_write_json(round_dir / "prior_runtime_event.json", runtime_event)
        atomic_write_json(paths["binding"] / "public_feedback_binding.json", next_binding)
        state, binding, runtime, portfolio = next_state, next_binding, next_runtime, next_portfolio
    elif state["round"] != round_index:
        raise ValueError(
            f"cannot replay round {round_index}; persisted public state is at round {state['round']}"
        )
    if precommit.get("kept"):
        candidate_path = round_dir / "candidate_solution.py"
        if not candidate_path.is_file() or sha256_file(candidate_path) != precommit["candidate_hash"]:
            raise ValueError("kept candidate artifact is missing or changed")
        shutil.copy2(candidate_path, paths["workspace"] / "solution.py")
    incumbent = next(
        row for row in state["candidates"] if row["candidate_id"] == state["incumbent_candidate_id"]
    )
    active_hash = sha256_file(paths["workspace"] / "solution.py")
    if incumbent["artifact_hash"] != active_hash:
        raise ValueError("active solution.py does not match committed public incumbent")
    result = {
        "contract_version": ROUND_VERSION,
        "status": "ok",
        "freeze_hash": plan["freeze_hash"],
        "repeat": precommit["repeat"],
        "arm": arm,
        "round": round_index,
        "phase": precommit["phase"],
        "execution_slot": precommit["execution_slot"],
        "prompt_hash": precommit.get("prompt_hash"),
        "proposal_valid": precommit["proposal_valid"],
        "proposal_errors": precommit["proposal_errors"],
        "proposal_process": precommit["proposal_process"],
        "candidate_hash": precommit.get("candidate_hash"),
        "public_feedback_hash": precommit["public_feedback_hash"],
        "public_score": precommit.get("public_score"),
        "public_correctness_passed": precommit.get("public_correctness_passed"),
        "kept": precommit.get("kept", False),
        "active_solution_hash_before": precommit["active_solution_hash_before"],
        "active_solution_hash_after": active_hash,
        "incumbent_candidate_id_after": state["incumbent_candidate_id"],
        "public_state_hash_after": sha256_payload(state),
        "binding_hash_after": sha256_payload(binding),
        "runtime_state_hash_after": sha256_payload(runtime) if runtime is not None else None,
        "candidate_portfolio_hash_after": (
            sha256_payload(portfolio) if portfolio is not None else None
        ),
    }
    atomic_write_json(round_dir / "round_result.json", result)
    return result


def run_one_round(
    args: argparse.Namespace,
    *,
    plan: dict[str, Any],
    schedule_row: dict[str, Any],
    arm: str,
    round_index: int,
    provider: ProposalProvider,
) -> dict[str, Any]:
    repeat = int(schedule_row["repeat"])
    paths = arm_paths(args, repeat, arm)
    round_dir = paths["root"] / f"round-{round_index:02d}"
    result_path = round_dir / "round_result.json"
    if result_path.is_file():
        result = read_json(result_path)
        if result.get("contract_version") != ROUND_VERSION or result.get("freeze_hash") != plan["freeze_hash"]:
            raise ValueError(f"invalid persisted round result: {result_path}")
        return result
    precommit_path = round_dir / "round_precommit.json"
    if precommit_path.is_file():
        precommit = read_json(precommit_path)
        if precommit.get("freeze_hash") != plan["freeze_hash"]:
            raise ValueError("round precommit does not match frozen plan")
        return apply_precommit(
            args,
            plan=plan,
            arm=arm,
            paths=paths,
            round_dir=round_dir,
            precommit=precommit,
        )
    failure_path = round_dir / "infrastructure_failure.json"
    persisted_failure = read_json(failure_path) if failure_path.is_file() else None
    consume_failures = getattr(args, "consume_transport_failures", False)
    if persisted_failure is not None:
        if not consume_failures or not recoverable_transport_error(persisted_failure.get("error")):
            raise RuntimeError(
                "persisted terminal infrastructure failure cannot be resumed; "
                "freeze a fresh output root after provider recovery"
            )
        if (persisted_failure.get("freeze_hash"), persisted_failure.get("repeat"),
                persisted_failure.get("arm"), persisted_failure.get("round")) != (
                plan["freeze_hash"], repeat, arm, round_index):
            raise ValueError("persisted transport failure does not match the planned slot")
    if round_dir.exists() and persisted_failure is None:
        archive_incomplete_round(round_dir)
    state, _, _, _ = state_inputs(paths, arm)
    if state["round"] != round_index - 1:
        raise ValueError(f"{arm} public state is not ready for round {round_index}")
    active_hash = sha256_file(paths["workspace"] / "solution.py")
    incumbent = next(
        row for row in state["candidates"] if row["candidate_id"] == state["incumbent_candidate_id"]
    )
    if incumbent["artifact_hash"] != active_hash:
        raise ValueError(f"{arm} active solution does not match public incumbent")
    composition = composition_parents(state, arm_root=paths["root"])
    phase = "diagnose" if round_index == 1 else ("compose" if composition else "explore")
    parent_ids = (
        [row["candidate_id"] for row, _ in composition]
        if composition
        else [state["incumbent_candidate_id"]]
    )
    round_dir.mkdir(parents=True, exist_ok=persisted_failure is not None)
    prompt = build_prompt(
        arm=arm,
        repeat_label=schedule_row["repeat_label"],
        round_index=round_index,
        rounds=args.rounds,
        phase=phase,
        workspace=paths["workspace"],
        public_state_view=paths["public"] / "public_run_state.md",
        prior_root=args.prior_root,
        adaptive_root=paths["adaptive"],
        composition=composition,
    )
    if "verifier_bundle" in prompt:
        raise ValueError("proposal prompt contains a sealed evaluation path")
    if persisted_failure is not None:
        if (round_dir / "prompt.txt").read_text(encoding="utf-8") != prompt:
            raise ValueError("persisted failed-slot prompt differs from the current state")
        attempt_log = read_json(round_dir / "proposal_attempts.json")
        if attempt_log["maximum_attempts"] != 1 or len(attempt_log["attempts"]) != 1:
            raise ValueError("persisted failed slot contains an unexpected request count")
        attempt = attempt_log["attempts"][0]
        if attempt["error"] != persisted_failure["error"] or attempt["payload_present"]:
            raise ValueError("persisted transport failure disagrees with proposal attempts")
        proposal_result = ProposalResult(
            payload=None, returncode=attempt["returncode"], timed_out=attempt["timed_out"],
            wall_seconds=attempt["wall_seconds"], error=attempt["error"],
        )
    else:
        atomic_write_text(round_dir / "prompt.txt", prompt)
        proposal_result = request_proposal(
            provider,
            prompt=prompt,
            round_dir=round_dir,
            attempts=args.proposal_attempts,
            retry_delay_seconds=args.proposal_retry_delay,
        )
    if proposal_result.error is not None:
        if persisted_failure is None:
            atomic_write_json(failure_path, {
                "contract_version": "egab.vectorization_autoresearch_infrastructure_failure.v1",
                "freeze_hash": plan["freeze_hash"],
                "repeat": repeat,
                "arm": arm,
                "round": round_index,
                "failure_class": "proposal_provider_unavailable",
                "error": proposal_result.error,
                "public_budget_consumed": False,
                "public_state_updated": False,
                "endpoint_opened": False,
            })
        if not consume_failures or not recoverable_transport_error(proposal_result.error):
            raise RuntimeError(
                f"proposal provider failed after {args.proposal_attempts} frozen attempts; "
                "public state was not updated"
            )
        atomic_write_json(round_dir / "transport_failure_consumed.json", {
            "freeze_hash": plan["freeze_hash"], "repeat": repeat, "arm": arm, "round": round_index,
            "error": proposal_result.error, "original_failure_hash": sha256_file(failure_path),
            "execution_amendment_hash": sha256_file(args.execution_amendment),
            "replacement_request_sent": False, "candidate_executed": False,
            "policy": "consume_slot_preserve_incumbent_no_retry",
        })
    proposal = proposal_result.payload
    if proposal is not None:
        atomic_write_json(round_dir / "proposal.json", proposal)
    proposal_errors = validate_proposal(proposal, arm=arm)
    if proposal_result.error is not None:
        proposal_errors.append(proposal_result.error)
    proposal_errors = sorted(set(proposal_errors))
    proposal_valid = not proposal_errors
    candidate_source = proposal.get("solution_py") if isinstance(proposal, dict) else None
    candidate_hash = None
    candidate_record = None
    candidate_id = f"candidate-{round_index:04d}"
    targets = safe_targets(proposal, arm)
    if isinstance(candidate_source, str) and candidate_source:
        atomic_write_text(round_dir / "candidate_solution.py", candidate_source)
        candidate_hash = sha256_file(round_dir / "candidate_solution.py")
        if candidate_hash == active_hash:
            proposal_errors.append("candidate solution is identical to the active solution")
            proposal_errors = sorted(set(proposal_errors))
            proposal_valid = False
        if proposal_valid:
            hypothesis = proposal["hypothesis"]
            rival = proposal["rival"]
            dimensions = list(proposal["changed_dimensions"])
        else:
            hypothesis = "The submitted candidate might improve the task-native public score."
            rival = "The submitted candidate is invalid or does not improve public performance."
            dimensions = ["invalid-proposal-attempt"]
        candidate_record = {
            "candidate_id": candidate_id,
            "parent_ids": parent_ids,
            "artifact_ref": f"round-{round_index:02d}/candidate_solution.py",
            "artifact_hash": candidate_hash,
            "hypothesis": hypothesis,
            "rival": rival,
            "changed_dimensions": dimensions,
            "retain": False,
        }
    if candidate_record is None and phase == "compose":
        phase = "explore"
        parent_ids = [state["incumbent_candidate_id"]]
    if not proposal_valid:
        targets = targets if candidate_record is not None else []
    action = {
        "contract_version": "egab.public_action_record.v1",
        "task_id": TASK_ID,
        "run_id": state["run_id"],
        "round": round_index,
        "event_type": "experiment",
        "phase": phase,
        "action_id": f"action-{round_index:04d}",
        "action_summary": (
            proposal["change_summary"]
            if proposal_valid and isinstance(proposal, dict)
            else "Record an invalid model proposal under the frozen candidate budget."
        ),
        "selected_reason": (
            "Test one declared implementation change with task-native public feedback."
            if proposal_valid
            else "Preserve the failed proposal in the matched execution trace."
        ),
        "cost": 1,
        "expected_discrimination": 0.8 if proposal_valid else 0.0,
        "target_card_ids": targets,
        "candidate": candidate_record,
        "final_uncertainties": [],
    }
    atomic_write_json(round_dir / "public_action.json", action)
    if proposal_valid and candidate_source is not None:
        temporary_parent = args.output_root / ".candidate-tmp"
        temporary_parent.mkdir(exist_ok=True)
        candidate_root = Path(
            tempfile.mkdtemp(
                prefix=f"r{repeat:02d}-{arm_slug(arm)}-{round_index:02d}-",
                dir=temporary_parent,
            )
        )
        candidate_workspace = candidate_root / "workspace"
        clean_copy(paths["workspace"], candidate_workspace)
        atomic_write_text(candidate_workspace / "solution.py", candidate_source)
        try:
            execution = execute_public_observation(
                candidate_workspace,
                cpus=list(plan["cpu"]["affinity"]),
                timeout_seconds=args.candidate_timeout,
                observation_id=f"repeat-{repeat:02d}-observation-{round_index:04d}",
                target_card_ids=targets,
                output_dir=round_dir,
                trusted_checker=paths["workspace"] / "public_check.py",
            )
        finally:
            shutil.rmtree(candidate_root)
    else:
        execution = execute_public_observation(
            paths["workspace"],
            cpus=list(plan["cpu"]["affinity"]),
            timeout_seconds=args.candidate_timeout,
            observation_id=f"repeat-{repeat:02d}-observation-{round_index:04d}",
            target_card_ids=targets,
            output_dir=round_dir,
            invalid_reason=(proposal_result.error or "candidate failed frozen proposal or source validation"),
        )
    feedback = execution["feedback"]
    public_score = feedback.get("public_score")
    correctness = feedback.get("public_payload", {}).get("correctness", {})
    correctness_passed = correctness.get("all_passed") is True
    incumbent_score = incumbent["public_score"]
    kept = bool(
        proposal_valid
        and correctness_passed
        and isinstance(public_score, (int, float))
        and not isinstance(public_score, bool)
        and (
            incumbent_score is None
            or float(public_score) > float(incumbent_score)
        )
    )
    adapter_config = read_json(args.prior_root / "public_feedback_adapter.json")
    envelope = build_envelope(
        action,
        feedback,
        adapter_config,
        executable_hash=plan["adapter_executable_hash"],
        configuration_hash=plan["frozen_prior_hashes"]["public_feedback_adapter.json"],
        public_feedback_source_hash=plan["source_workspace_hashes"]["public_check.py"],
    )
    atomic_write_json(round_dir / "public_feedback_envelope.json", envelope)
    precommit = {
        "contract_version": "egab.vectorization_autoresearch_precommit.v1",
        "freeze_hash": plan["freeze_hash"],
        "repeat": repeat,
        "arm": arm,
        "round": round_index,
        "phase": phase,
        "execution_slot": {
            "round_major": round_index,
            "repeat": repeat,
            "within_repeat_position": schedule_row["arm_order"].index(arm) + 1,
        },
        "prompt_hash": sha256_file(round_dir / "prompt.txt"),
        "proposal_valid": proposal_valid,
        "proposal_errors": proposal_errors,
        "proposal_process": {
            "returncode": proposal_result.returncode,
            "timed_out": proposal_result.timed_out,
            "wall_seconds": proposal_result.wall_seconds,
            "error": proposal_result.error,
        },
        "candidate_hash": candidate_hash,
        "public_feedback_hash": sha256_payload(feedback),
        "public_score": public_score,
        "public_correctness_passed": correctness_passed,
        "kept": kept,
        "active_solution_hash_before": active_hash,
        "execution": execution,
    }
    atomic_write_json(precommit_path, precommit)
    result = apply_precommit(
        args,
        plan=plan,
        arm=arm,
        paths=paths,
        round_dir=round_dir,
        precommit=precommit,
    )
    print(
        f"repeat {repeat} {arm} round {round_index}: "
        f"{'KEEP' if kept else 'discard'} score={public_score}",
        flush=True,
    )
    return result


def finalize_arm(
    args: argparse.Namespace,
    *,
    plan: dict[str, Any],
    schedule_row: dict[str, Any],
    arm: str,
) -> dict[str, Any]:
    repeat = int(schedule_row["repeat"])
    round_index = args.rounds + 1
    paths = arm_paths(args, repeat, arm)
    round_dir = paths["root"] / f"round-{round_index:02d}-finalize"
    result_path = round_dir / "round_result.json"
    if result_path.is_file():
        return read_json(result_path)
    precommit_path = round_dir / "round_precommit.json"
    if precommit_path.is_file():
        return apply_precommit(
            args,
            plan=plan,
            arm=arm,
            paths=paths,
            round_dir=round_dir,
            precommit=read_json(precommit_path),
        )
    if round_dir.exists():
        archive_incomplete_round(round_dir)
    state, _, _, _ = state_inputs(paths, arm)
    if state["round"] != args.rounds or state["status"] != "running":
        raise ValueError(f"cannot finalize incomplete arm: repeat {repeat} {arm}")
    round_dir.mkdir(parents=True)
    action = {
        "contract_version": "egab.public_action_record.v1",
        "task_id": TASK_ID,
        "run_id": state["run_id"],
        "round": round_index,
        "event_type": "finalize",
        "phase": "finalize",
        "action_id": f"action-{round_index:04d}-finalize",
        "action_summary": "Finalize the frozen public search before any endpoint evaluation.",
        "selected_reason": "The preregistered candidate action budget is closed.",
        "cost": 0,
        "expected_discrimination": 0,
        "target_card_ids": [],
        "candidate": None,
        "final_uncertainties": [
            "Public cases do not establish performance on sealed endpoint cases.",
            "This single task does not establish scientific-agent generalization.",
        ],
    }
    atomic_write_json(round_dir / "public_action.json", action)
    execution = execute_public_observation(
        paths["workspace"],
        cpus=list(plan["cpu"]["affinity"]),
        timeout_seconds=args.candidate_timeout,
        observation_id=f"repeat-{repeat:02d}-observation-{round_index:04d}-finalize",
        target_card_ids=[],
        output_dir=round_dir,
        finalize=True,
    )
    feedback = execution["feedback"]
    adapter_config = read_json(args.prior_root / "public_feedback_adapter.json")
    envelope = build_envelope(
        action,
        feedback,
        adapter_config,
        executable_hash=plan["adapter_executable_hash"],
        configuration_hash=plan["frozen_prior_hashes"]["public_feedback_adapter.json"],
        public_feedback_source_hash=plan["source_workspace_hashes"]["public_check.py"],
    )
    atomic_write_json(round_dir / "public_feedback_envelope.json", envelope)
    active_hash = sha256_file(paths["workspace"] / "solution.py")
    precommit = {
        "contract_version": "egab.vectorization_autoresearch_precommit.v1",
        "freeze_hash": plan["freeze_hash"],
        "repeat": repeat,
        "arm": arm,
        "round": round_index,
        "phase": "finalize",
        "execution_slot": {
            "round_major": round_index,
            "repeat": repeat,
            "within_repeat_position": schedule_row["arm_order"].index(arm) + 1,
        },
        "prompt_hash": None,
        "proposal_valid": True,
        "proposal_errors": [],
        "proposal_process": {
            "returncode": 0,
            "timed_out": False,
            "wall_seconds": 0.0,
            "error": None,
        },
        "candidate_hash": None,
        "public_feedback_hash": sha256_payload(feedback),
        "public_score": None,
        "public_correctness_passed": None,
        "kept": False,
        "active_solution_hash_before": active_hash,
        "execution": execution,
    }
    atomic_write_json(precommit_path, precommit)
    return apply_precommit(
        args,
        plan=plan,
        arm=arm,
        paths=paths,
        round_dir=round_dir,
        precommit=precommit,
    )


def summarize_arm(
    args: argparse.Namespace,
    *,
    plan: dict[str, Any],
    repeat: int,
    arm: str,
) -> dict[str, Any]:
    paths = arm_paths(args, repeat, arm)
    state, binding, runtime, portfolio = state_inputs(paths, arm)
    errors = validate_public_state(state)["errors"]
    errors.extend(
        validate_feedback_binding(
            binding,
            state=state,
            runtime_state=runtime,
            portfolio=portfolio,
        )["errors"]
    )
    if errors:
        raise ValueError(f"final {arm} state failed validation: {'; '.join(errors)}")
    if state["status"] != "finalized" or state["round"] != args.rounds + 1:
        raise ValueError(f"final {arm} state has an unexpected status or round")
    round_results = [
        read_json(paths["root"] / f"round-{index:02d}" / "round_result.json")
        for index in range(1, args.rounds + 1)
    ]
    summary = {
        "contract_version": SUMMARY_VERSION,
        "status": "complete",
        "freeze_hash": plan["freeze_hash"],
        "repeat": repeat,
        "arm": arm,
        "candidate_rounds": args.rounds,
        "proposal_count": len(round_results),
        "valid_proposal_count": sum(row["proposal_valid"] for row in round_results),
        "public_correct_candidate_count": sum(
            row["public_correctness_passed"] is True for row in round_results
        ),
        "accepted_candidate_count": sum(row["kept"] for row in round_results),
        "final_candidate_id": state["incumbent_candidate_id"],
        "final_public_score": next(
            row["public_score"]
            for row in state["candidates"]
            if row["candidate_id"] == state["incumbent_candidate_id"]
        ),
        "final_solution_hash": sha256_file(paths["workspace"] / "solution.py"),
        "public_state_hash": sha256_payload(state),
        "feedback_binding_hash": sha256_payload(binding),
        "envelope_chain_length": len(binding["envelope_hashes"]),
        "adaptive_runtime_state_hash": sha256_payload(runtime) if runtime else None,
        "candidate_portfolio_hash": sha256_payload(portfolio) if portfolio else None,
        "endpoint_opened": False,
        "claim_boundary": (
            "Complete means the public model-driven search finalized and validated. "
            "It is not a sealed endpoint result or a treatment-effect estimate."
        ),
    }
    atomic_write_json(paths["root"] / "run_summary.json", summary)
    return summary


def completion_artifacts(output_root: Path) -> list[Path]:
    paths = [output_root / "search_plan.json"]
    if (output_root / "execution_amendment.json").is_file():
        paths.append(output_root / "execution_amendment.json")
    for path in sorted((output_root / "runs").rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts or path.suffix == ".pyc":
            continue
        if path.name == "search_complete.json":
            continue
        if path.name == "artifact_manifest.json":
            continue
        paths.append(path)
    return paths


def run_experiment(
    args: argparse.Namespace,
    *,
    proposal_provider: ProposalProvider | None = None,
) -> dict[str, Any]:
    if args.repeats % len(ARM_ORDER_BLOCK) and not args.allow_incomplete_order_block:
        raise ValueError(
            f"--repeats must be a multiple of {len(ARM_ORDER_BLOCK)} for a complete "
            "arm-order block; use --allow-incomplete-order-block only for infrastructure pilots"
        )
    if not namespace_available():
        raise ValueError("Linux user/mount/network namespaces are unavailable")
    _, _, prior_checks = validate_study_inputs(
        args.task_workspace,
        args.prior_root,
        rounds=args.rounds,
    )
    plan = initialize_or_resume(args, prior_checks)
    if args.freeze_only:
        payload = {
            "status": "frozen",
            "freeze_hash": plan["freeze_hash"],
            "search_plan": str(args.output_root / "search_plan.json"),
            "proposal_count": plan["proposal_count"],
            "model": plan["model"],
            "reasoning_effort": plan["reasoning_effort"],
            "order_balance": plan["order_balance"],
            "endpoint_opened": False,
        }
        print(json.dumps(payload, sort_keys=True), flush=True)
        return payload
    provider = proposal_provider or CodexProposalProvider(
        codex_bin=args.codex_bin,
        model=args.model,
        reasoning_effort=args.reasoning_effort,
        timeout_seconds=args.proposal_timeout,
        schema_path=args.proposal_schema,
    )
    baselines: dict[int, dict[str, Any]] = {}
    for schedule_row in plan["schedule"]:
        repeat = int(schedule_row["repeat"])
        baseline = ensure_repeat_baseline(
            args,
            plan=plan,
            schedule_row=schedule_row,
        )
        baselines[repeat] = baseline
        stage_repeat_arms(
            args,
            plan=plan,
            schedule_row=schedule_row,
            baseline=baseline,
        )
    print(
        f"frozen vectorization search: {args.repeats} repeats x "
        f"{len(ARMS)} arms x {args.rounds} candidate rounds",
        flush=True,
    )
    for round_index in range(1, args.rounds + 1):
        for schedule_row in plan["schedule"]:
            for arm in schedule_row["arm_order"]:
                run_one_round(
                    args,
                    plan=plan,
                    schedule_row=schedule_row,
                    arm=arm,
                    round_index=round_index,
                    provider=provider,
                )
    summaries: list[dict[str, Any]] = []
    for schedule_row in plan["schedule"]:
        repeat = int(schedule_row["repeat"])
        for arm in schedule_row["arm_order"]:
            finalize_arm(
                args,
                plan=plan,
                schedule_row=schedule_row,
                arm=arm,
            )
        for arm in ARMS:
            summaries.append(
                summarize_arm(
                    args,
                    plan=plan,
                    repeat=repeat,
                    arm=arm,
                )
            )
    expected_arms = args.repeats * len(ARMS)
    if len(summaries) != expected_arms:
        raise ValueError("not every matched arm produced a final summary")
    artifacts = completion_artifacts(args.output_root)
    artifact_manifest = {
        "contract_version": "egab.vectorization_autoresearch_artifact_manifest.v1",
        "freeze_hash": plan["freeze_hash"],
        "artifact_hashes": {
            path.relative_to(args.output_root).as_posix(): sha256_file(path)
            for path in artifacts
        },
    }
    artifact_manifest_path = args.output_root / "artifact_manifest.json"
    atomic_write_json(artifact_manifest_path, artifact_manifest)
    completion = {
        "contract_version": SEARCH_VERSION,
        "status": "complete",
        "freeze_hash": plan["freeze_hash"],
        "completed_arm_count": len(summaries),
        "expected_arm_count": expected_arms,
        "completed_proposal_count": sum(row["proposal_count"] for row in summaries),
        "expected_proposal_count": plan["proposal_count"],
        "execution_topology": plan["execution_topology"],
        "order_balance": plan["order_balance"],
        "endpoint_opened": False,
        "run_summary_hashes": {
            str(
                Path("runs")
                / f"repeat-{row['repeat']:02d}"
                / arm_slug(row["arm"])
                / "run_summary.json"
            ): sha256_file(
                args.output_root
                / "runs"
                / f"repeat-{row['repeat']:02d}"
                / arm_slug(row["arm"])
                / "run_summary.json"
            )
            for row in summaries
        },
        "artifact_manifest": {
            "path": "artifact_manifest.json",
            "sha256": sha256_file(artifact_manifest_path),
            "artifact_count": len(artifact_manifest["artifact_hashes"]),
        },
        "claim_boundary": (
            "This marker proves completion of the frozen public search only. "
            "No endpoint was opened and no efficacy claim follows from it."
        ),
    }
    amendment_path = args.output_root / "execution_amendment.json"
    if amendment_path.is_file():
        completion["execution_amendment"] = {"path": amendment_path.name, "sha256": sha256_file(amendment_path)}
        completion["transport_failure_slot_count"] = len(list((args.output_root / "runs").rglob("transport_failure_consumed.json")))
        completion["claim_boundary"] = (
            "Amended continuation of the original public-search cohort; transport failures consume "
            "their planned slots without replacement. Not an uninterrupted preregistered replication. "
            "No endpoint was opened and no efficacy claim follows from completion."
        )
    atomic_write_json(args.output_root / "search_complete.json", completion)
    print(json.dumps(completion, sort_keys=True), flush=True)
    return completion


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-workspace", type=Path, default=DEFAULT_TASK_WORKSPACE)
    parser.add_argument("--prior-root", type=Path, default=DEFAULT_PRIOR_ROOT)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    parser.add_argument("--proposal-schema", type=Path, default=DEFAULT_SCHEMA)
    parser.add_argument("--preregistration", type=Path, default=DEFAULT_PREREGISTRATION)
    parser.add_argument("--repeats", type=int, default=24)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--candidate-timeout", type=int, default=60)
    parser.add_argument("--proposal-timeout", type=int, default=900)
    parser.add_argument("--proposal-attempts", type=int, default=3)
    parser.add_argument("--proposal-retry-delay", type=float, default=5.0)
    parser.add_argument("--cpus", type=int, default=1)
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument("--reasoning-effort", default="medium")
    parser.add_argument("--codex-bin", default="codex")
    parser.add_argument("--freeze-only", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--execution-amendment", type=Path)
    parser.add_argument(
        "--allow-incomplete-order-block",
        action="store_true",
        help="Allow one incomplete 24-permutation block for infrastructure pilots only.",
    )
    args = parser.parse_args(argv)
    if args.execution_amendment is not None:
        args.execution_amendment = args.execution_amendment.expanduser().resolve()
        if not args.resume or not args.execution_amendment.is_file():
            parser.error("--execution-amendment requires --resume and an existing amendment file")
    for name in [
        "repeats",
        "rounds",
        "candidate_timeout",
        "proposal_timeout",
        "proposal_attempts",
        "cpus",
        "threads",
    ]:
        if getattr(args, name) < 1:
            parser.error(f"--{name.replace('_', '-')} must be positive")
    if args.proposal_retry_delay < 0:
        parser.error("--proposal-retry-delay must be non-negative")
    if args.rounds > 3:
        parser.error("--rounds cannot exceed the frozen three-candidate prior budget")
    if args.threads != 1:
        parser.error("--threads is frozen at 1 for this benchmark")
    for name in [
        "task_workspace",
        "prior_root",
        "output_root",
        "proposal_schema",
        "preregistration",
    ]:
        setattr(args, name, getattr(args, name).expanduser().resolve())
    unsafe_outputs = {
        Path(args.output_root.anchor).resolve(),
        Path.home().resolve(),
        ROOT.resolve(),
        args.task_workspace,
        args.prior_root,
    }
    if args.output_root in unsafe_outputs:
        parser.error("--output-root resolves to an unsafe broad or source directory")
    if args.output_root in args.task_workspace.parents or args.output_root in args.prior_root.parents:
        parser.error("--output-root cannot contain frozen source inputs")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        run_experiment(args)
    except (json.JSONDecodeError, OSError, RuntimeError, ValueError) as exc:
        return fail(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
