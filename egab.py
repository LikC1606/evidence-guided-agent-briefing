#!/usr/bin/env python3
"""Small command dispatcher for Evidence-Guided Agent Briefing."""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse
from urllib.request import url2pathname

try:
    from scripts.config_validation import (
        load_missing_check_registry as load_missing_check_registry_payload,
        validate_repair_templates as validate_repair_templates_payload,
    )
except ModuleNotFoundError:
    from config_validation import (
        load_missing_check_registry as load_missing_check_registry_payload,
        validate_repair_templates as validate_repair_templates_payload,
    )


VERSION = "0.1.0"
ROOT = Path(__file__).resolve().parent
PYTHON = sys.executable
DATA_ROOT = ROOT if (ROOT / "configs").is_dir() else Path(sys.prefix)

COMMANDS = {
    "brief": "scripts/run_default_briefing_pipeline.py",
    "task-prior": "scripts/run_task_prior_pipeline.py",
    "task-prior-v9": "scripts/run_latent_task_prior_pipeline.py",
    "task-prior-v12": "scripts/run_decision_task_prior_pipeline.py",
    "prior-admission-v12": "scripts/run_fixed_prior_admission_codex.py",
    "prior-finalize-v12": "scripts/finalize_fixed_prior_v12.py",
    "predictive-prior-v13": "scripts/finalize_predictive_prior_v13.py",
    "predictive-prior-lite": "scripts/finalize_egab_lite.py",
    "egab-lite-source-audit": "scripts/egab_lite_source_independence.py",
    "egab-lite-cohort": "scripts/build_egab_lite_reference_cohort.py",
    "egab-lite-admit": "scripts/egab_lite_task_admission.py",
    "egab-lite-collect": "scripts/collect_egab_lite_results.py",
    "egab-lite-analyze": "scripts/analyze_egab_lite_experiment.py",
    "egab-lite-canary": "scripts/build_egab_lite_canary.py",
    "task-prior-freeze": "scripts/freeze_task_prior.py",
    "task-prior-arms": "scripts/generate_prior_arm_artifacts.py",
    "latent-prior-arms": "scripts/generate_latent_prior_arms.py",
    "egab-lite-arms": "scripts/generate_egab_lite_arms.py",
    "task-prior-mount-deepscientist": "scripts/mount_deepscientist_prior.py",
    "task-prior-mount-autoresearch": "scripts/mount_autoresearch_prior.py",
    "validate": "scripts/validate_egab_contracts.py",
    "verify": "scripts/verify_policy_ir_artifacts.py",
    "safety": "scripts/check_release_safety.py",
    "routes": "scripts/analyze_route_trajectory.py",
    "process-metrics": "scripts/aggregate_process_metrics.py",
    "endpoint-metrics": "scripts/aggregate_endpoint_metrics.py",
    "target-metrics": "scripts/aggregate_target_metrics.py",
    "compare": "scripts/compare_matched_arms.py",
    "report": "scripts/generate_experiment_report.py",
    "curate": "scripts/curate_valid_runs.py",
    "diagnose": "scripts/diagnose_egab_failures.py",
    "protocol": "scripts/generate_experiment_protocol.py",
    "arm-artifacts": "scripts/generate_arm_artifacts.py",
    "artifact-contract": "scripts/check_artifact_contract.py",
    "datasets": "scripts/plan_dataset_suite.py",
    "benchmarks": "scripts/plan_research_agent_benchmarks.py",
    "benchmark-matrix": "scripts/generate_benchmark_run_matrix.py",
    "benchmark-mounts": "scripts/prepare_benchmark_arm_mounts.py",
    "benchmark-launch": "scripts/generate_benchmark_launch_plan.py",
    "patch-mlagentbench": "scripts/patch_mlagentbench_for_egab.py",
    "mlagentbench-trace-audit": "scripts/audit_mlagentbench_traces.py",
    "traces": "scripts/extract_internal_trace_dataset.py",
    "trace-quality": "scripts/evaluate_internal_trace_quality.py",
    "trace-replay": "scripts/replay_trace_brief_compiler.py",
    "brief-quality": "scripts/evaluate_agent_brief_quality.py",
    "retrieval-quality": "scripts/evaluate_retrieval_quality_gate.py",
    "pipeline-gate": "scripts/run_pipeline_gate.py",
    "batch-gate": "scripts/run_batch_pipeline_gate.py",
    "symbolic-catalog-audit": "scripts/external_symbolic_sources.py",
    "symbolic-catalog-calibrate": "scripts/calibrate_external_symbolic_catalog.py",
    "symbolic-prepare": "scripts/prepare_external_symbolic_task.py",
    "symbolic-run": "scripts/run_external_symbolic_matrix.py",
    "symbolic-audit": "scripts/audit_external_symbolic_run.py",
    "symbolic-analyze": "scripts/analyze_external_symbolic_experiment.py",
    "decision-audit": "scripts/decision_protocol.py",
    "model-contract": "scripts/check_model_contract.py",
}
CONTROL_FORBIDDEN_ARTIFACTS = [
    "agent_brief.md",
    "policy_ir.json",
    "evidence_registry.json",
    "memo_for_review.md",
    "reviewed_memo_v2.md",
    "balanced_agent_brief.md",
    "agent_context.md",
]
DIAGNOSTIC_ARMS = "IRRELEVANT_BRIEF,SEARCH_ONLY"


def command_path(name: str) -> Path:
    return ROOT / COMMANDS[name]


def run_script(name: str, args: list[str]) -> int:
    script = command_path(name)
    command = [PYTHON, str(script), *args]
    return subprocess.run(command, cwd=ROOT).returncode


def parse_preflight_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Check control/treatment EGAB artifact isolation before an experiment.")
    parser.add_argument("--control", type=Path, required=True)
    parser.add_argument("--treatment", type=Path, required=True)
    parser.add_argument("--output", type=Path, help="Write the preflight JSON report to this path.")
    return parser.parse_args(argv)


def control_artifact_errors(control_root: Path) -> list[str]:
    errors: list[str] = []
    for name in CONTROL_FORBIDDEN_ARTIFACTS:
        path = control_root / name
        if path.exists():
            errors.append(f"control arm must not contain EGAB artifact: {path}")
    return errors


def verify_task_root_payload(task_root: Path) -> tuple[int, dict[str, Any]]:
    result = subprocess.run(
        [PYTHON, str(ROOT / "scripts" / "verify_policy_ir_artifacts.py"), str(task_root)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "failed",
            "errors": [result.stderr.strip() or result.stdout.strip() or "verify_policy_ir_artifacts.py produced non-JSON output"],
        }
    return result.returncode, payload


def preflight(argv: list[str]) -> int:
    args = parse_preflight_args(argv)
    control_root = args.control.expanduser().resolve()
    treatment_root = args.treatment.expanduser().resolve()
    output_path = args.output.expanduser().resolve() if args.output else None
    errors = control_artifact_errors(control_root)
    verify_code, treatment_payload = verify_task_root_payload(treatment_root)
    if verify_code != 0:
        errors.extend(str(error) for error in treatment_payload.get("errors", []))
    payload = {
        "status": "ok" if not errors else "failed",
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "command": {
            "control": str(control_root),
            "treatment": str(treatment_root),
            "output": str(output_path) if output_path else "",
        },
        "control": {
            "root": str(control_root),
            "status": "ok" if not control_artifact_errors(control_root) else "failed",
            "forbidden_artifacts": CONTROL_FORBIDDEN_ARTIFACTS,
        },
        "treatment": treatment_payload,
        "errors": errors,
    }
    if output_path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        payload["report_path"] = str(output_path)
        output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["status"] == "ok" else 1


def parse_init_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Initialize an EGAB task directory.")
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--objective", required=True)
    parser.add_argument("--decision", required=True)
    parser.add_argument("--benchmark", default="")
    parser.add_argument("--metric", default="")
    parser.add_argument("--budget", default="")
    parser.add_argument("--task-regime", default="")
    parser.add_argument("--allowed-edit", action="append", default=[])
    parser.add_argument("--forbidden-edit", action="append", default=[])
    parser.add_argument("--success-rule", default="")
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args(argv)


BOOTSTRAP_DIRS = [
    "source_docs",
    "parsed_docs",
    "paper_notes",
    "evidence_cards",
    "human_figures/candidates",
    "human_figures/final",
    "multi_hop",
    "zotero_library",
    "mcp_sources",
    "deepscientist",
    "frontend",
    "storm",
]

BOOTSTRAP_FILES = {
    "project_context.md": """# Project Context

This file must be reviewed before retrieval.

## Task objective

- <what the downstream agent is trying to improve or decide>

## Benchmark and metric

- Benchmark/protocol:
- Metric and direction:

## Budget and resources

- Time/token/GPU/API budget:

## Allowed and forbidden edits

- Allowed:
- Forbidden:
""",
    "memo_for_review.md": """# Memo For Review

This is the canonical human-editable review surface.

## Task objective

<one sentence>

## Decision to support

<one sentence>

## Recommended route

- Baseline recommendation: <summary>
- Method direction: <summary>
- Avoid for now: <summary>
""",
    "storm/topic_framing.md": """# STORM Topic Framing

## Task objective

<one sentence>
""",
    "evidence_cards/README.md": """# Evidence Cards

Create one normalized card per retained paper.
""",
    "paper_notes/TEMPLATE.md": """# <paper title>

- Citation: <citation or URL>
- Role: `baseline|comparison|inspiration|negative-evidence|low-priority`
""",
}


def write_text_if_missing(path: Path, content: str) -> None:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def bootstrap_task_python(task_root: Path) -> None:
    for directory in BOOTSTRAP_DIRS:
        (task_root / directory).mkdir(parents=True, exist_ok=True)
    for relative_path, content in BOOTSTRAP_FILES.items():
        write_text_if_missing(task_root / relative_path, content)


def read_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def init_task(argv: list[str]) -> int:
    args = parse_init_args(argv)
    task_root = args.task_root.expanduser().resolve()
    base_dir = task_root.parent
    slug = task_root.name
    if not slug or not all(char.islower() or char.isdigit() or char == "-" for char in slug):
        print("task_root basename must use lowercase letters, digits, and hyphens only", file=sys.stderr)
        return 2
    bash_path = shutil.which("bash")
    if bash_path:
        bootstrap = subprocess.run(
            [bash_path, str(ROOT / "scripts" / "init_task_bootstrap.sh"), slug, str(base_dir)],
            cwd=ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        if bootstrap.returncode != 0:
            if bootstrap.stdout:
                print(bootstrap.stdout, end="")
            if bootstrap.stderr:
                print(bootstrap.stderr, end="", file=sys.stderr)
            return bootstrap.returncode
    else:
        bootstrap_task_python(task_root)
    task_context_path = task_root / "task_context.json"
    if task_context_path.exists() and not args.overwrite:
        context = read_json(task_context_path)
    else:
        context = {}
    context.update(
        {
            "schema_version": 1,
            "task_objective": args.objective,
            "decision": args.decision,
            "benchmark": args.benchmark,
            "metric": args.metric,
            "budget": args.budget,
            "task_regime": args.task_regime,
            "allowed_edits": args.allowed_edit,
            "forbidden_edits": args.forbidden_edit,
            "desired_brief_style": "compact executable route policy grounded in reviewed memo",
            "success_rule": args.success_rule,
        }
    )
    write_json(task_context_path, context)
    project_context_path = task_root / "project_context.md"
    if args.objective and project_context_path.is_file():
        text = project_context_path.read_text(encoding="utf-8")
        marker = "## Task objective\n\n"
        replacement = f"## Task objective\n\n- {args.objective}\n"
        if marker in text and "<what the downstream agent is trying to improve or decide>" in text:
            text = text.replace(
                "## Task objective\n\n- <what the downstream agent is trying to improve or decide>",
                replacement.rstrip(),
            )
            project_context_path.write_text(text, encoding="utf-8")
    payload = {
        "status": "initialized",
        "task_root": str(task_root),
        "task_context": str(task_context_path),
        "project_context": str(project_context_path),
        "memo_for_review": str(task_root / "memo_for_review.md"),
    }
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0


def run_check(name: str, command: list[str]) -> dict[str, Any]:
    result = subprocess.run(
        command,
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    payload: dict[str, Any] = {
        "name": name,
        "command": command,
        "returncode": result.returncode,
        "status": "ok" if result.returncode == 0 else "failed",
    }
    if result.returncode != 0:
        payload["stderr"] = result.stderr[-4000:]
    return payload


def run_minimal_pipeline_gate_check() -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as tmpdir:
        task_copy = Path(tmpdir) / "task"
        shutil.copytree(DATA_ROOT / "examples" / "minimal" / "task", task_copy)
        return run_check(
            "minimal_pipeline_gate",
            [PYTHON, str(ROOT / "egab.py"), "pipeline-gate", str(task_copy), "--overwrite"],
        )


def run_minimal_pipeline_gate_diagnostic_check() -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as tmpdir:
        task_copy = Path(tmpdir) / "task"
        shutil.copytree(DATA_ROOT / "examples" / "minimal" / "task", task_copy)
        return run_check(
            "minimal_pipeline_gate_diagnostic_arms",
            [
                PYTHON,
                str(ROOT / "egab.py"),
                "pipeline-gate",
                str(task_copy),
                "--overwrite",
                "--diagnostic-arms",
                DIAGNOSTIC_ARMS,
            ],
        )


def run_minimal_batch_coverage_check() -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as tmpdir:
        task_root = Path(tmpdir) / "tasks" / "task"
        shutil.copytree(DATA_ROOT / "examples" / "minimal" / "task", task_root)
        return run_check(
            "minimal_batch_repair_template_coverage",
            [
                PYTHON,
                str(ROOT / "egab.py"),
                "batch-gate",
                str(task_root.parent),
                "--output-dir",
                str(Path(tmpdir) / "batch-gate"),
                "--overwrite",
                "--min-repair-template-coverage",
                "1.0",
            ],
        )


def run_minimal_batch_diagnostic_check() -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as tmpdir:
        task_root = Path(tmpdir) / "tasks" / "task"
        shutil.copytree(DATA_ROOT / "examples" / "minimal" / "task", task_root)
        return run_check(
            "minimal_batch_diagnostic_arms",
            [
                PYTHON,
                str(ROOT / "egab.py"),
                "batch-gate",
                str(task_root.parent),
                "--output-dir",
                str(Path(tmpdir) / "batch-gate"),
                "--overwrite",
                "--diagnostic-arms",
                DIAGNOSTIC_ARMS,
                "--min-repair-template-coverage",
                "1.0",
            ],
        )


def is_source_tree() -> bool:
    return (ROOT / "pyproject.toml").is_file() and (ROOT / ".github").is_dir()


def self_test() -> int:
    checks = [
        run_check("doctor", [PYTHON, str(ROOT / "egab.py"), "doctor"]),
        run_check(
            "minimal_example_validate",
            [
                PYTHON,
                str(ROOT / "egab.py"),
                "validate",
                "--policy-ir",
                str(DATA_ROOT / "examples" / "minimal" / "task" / "policy_ir.json"),
                "--route-summary",
                str(DATA_ROOT / "examples" / "minimal" / "expected" / "route_trajectory_summary.json"),
                "--process-metrics-by-arm",
                str(DATA_ROOT / "examples" / "minimal" / "expected" / "process_metrics_by_arm.json"),
                "--endpoint-metrics-by-arm",
                str(DATA_ROOT / "examples" / "minimal" / "expected" / "endpoint_metrics_by_arm.json"),
                "--matched-arm-comparison",
                str(DATA_ROOT / "examples" / "minimal" / "expected" / "endpoint_comparison" / "matched_arm_comparison.json"),
                "--experiment-report",
                str(DATA_ROOT / "examples" / "minimal" / "expected" / "report" / "experiment_report.json"),
                "--valid-run-summary",
                str(DATA_ROOT / "examples" / "minimal" / "expected" / "valid_run_summary.json"),
                "--valid-run-csv",
                str(DATA_ROOT / "examples" / "minimal" / "expected" / "main_valid_runs.csv"),
                "--failure-diagnosis",
                str(DATA_ROOT / "examples" / "minimal" / "expected" / "failure_diagnosis.json"),
                "--experiment-protocol",
                str(DATA_ROOT / "examples" / "minimal" / "expected" / "experiment_protocol.json"),
            ],
        ),
        run_check("minimal_retrieval_quality", [PYTHON, str(ROOT / "egab.py"), "retrieval-quality", str(DATA_ROOT / "examples" / "minimal" / "task")]),
        run_check("minimal_brief_quality", [PYTHON, str(ROOT / "egab.py"), "brief-quality", str(DATA_ROOT / "examples" / "minimal" / "task")]),
        run_minimal_pipeline_gate_check(),
        run_minimal_pipeline_gate_diagnostic_check(),
        run_minimal_batch_coverage_check(),
        run_minimal_batch_diagnostic_check(),
        run_check("batch_config_example", [PYTHON, str(ROOT / "egab.py"), "batch-gate", "--print-config-example"]),
    ]
    if is_source_tree():
        checks.extend(
            [
                run_check("doc_links", [PYTHON, str(ROOT / "scripts" / "check_doc_links.py")]),
                run_check("repository_manifest", [PYTHON, str(ROOT / "scripts" / "check_repository_manifest.py")]),
                run_check("release_safety", [PYTHON, str(ROOT / "scripts" / "check_release_safety.py")]),
            ]
        )
    failed_checks = [check["name"] for check in checks if check["status"] != "ok"]
    summary = {
        "total": len(checks),
        "passed": len(checks) - len(failed_checks),
        "failed": len(failed_checks),
        "failed_checks": failed_checks,
    }
    status = "ok" if not failed_checks else "failed"
    print(json.dumps({"status": status, "summary": summary, "checks": checks}, ensure_ascii=False, sort_keys=True))
    return 0 if status == "ok" else 1


def config_status(path: Path) -> dict[str, Any]:
    payload: dict[str, Any] = {"path": str(path), "exists": path.is_file(), "status": "ok" if path.is_file() else "missing"}
    if path.is_file():
        try:
            json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            payload["status"] = "invalid_json"
            payload["error"] = str(error)
    return payload


def missing_check_registry_status(path: Path) -> dict[str, Any]:
    payload = config_status(path)
    if payload["status"] != "ok":
        return payload
    registry_payload = load_missing_check_registry_payload(path)
    if registry_payload["status"] != "ok":
        payload["status"] = "invalid_schema"
        payload["recommended_key_count"] = registry_payload["recommended_key_count"]
        payload["findings"] = registry_payload["findings"]
        return payload
    payload["recommended_key_count"] = registry_payload["recommended_key_count"]
    payload["findings"] = []
    return payload


def repair_templates_status(path: Path, registry_path: Path) -> dict[str, Any]:
    payload = config_status(path)
    if payload["status"] != "ok":
        return payload
    validation = validate_default_repair_templates(path, registry_path)
    payload.update(
        {
            "status": validation["status"],
            "template_count": validation["template_count"],
            "findings": validation["findings"],
            "warnings": validation["warnings"],
        }
    )
    return payload


def validate_default_repair_templates(path: Path, registry_path: Path) -> dict[str, Any]:
    return validate_repair_templates_payload(path, registry_path)


def installed_project_root() -> str | None:
    try:
        distribution = importlib.metadata.distribution("evidence-guided-agent-briefing")
        direct_url_text = distribution.read_text("direct_url.json")
    except importlib.metadata.PackageNotFoundError:
        return None
    if not direct_url_text:
        return None
    try:
        payload = json.loads(direct_url_text)
    except json.JSONDecodeError:
        return None
    url = payload.get("url")
    if not isinstance(url, str):
        return None
    parsed = urlparse(url)
    if parsed.scheme != "file":
        return None
    return str(Path(url2pathname(unquote(parsed.path))).resolve())


def installed_root_matches_current_repo(installed_root: str | None) -> bool | None:
    if installed_root is None:
        return None
    installed_path = Path(installed_root)
    if installed_path.suffix == ".whl":
        return None
    return installed_root == str(ROOT)


def environment_status() -> dict[str, Any]:
    console_path = shutil.which("egab")
    installed_root = installed_project_root()
    console_probe = None
    if console_path:
        probe = subprocess.run(
            [console_path, "--version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        console_probe = {
            "returncode": probe.returncode,
            "stdout": probe.stdout.strip(),
            "stderr": probe.stderr.strip(),
        }
    return {
        "module_path": str(Path(__file__).resolve()),
        "console_command": "available" if console_path else "not_on_path",
        "console_path": console_path,
        "console_probe": console_probe,
        "installed_project_root": installed_root,
        "console_root_match": installed_root_matches_current_repo(installed_root),
    }


def doctor() -> int:
    repair_templates_path = DATA_ROOT / "configs" / "repair_templates.json"
    missing_check_registry_path = DATA_ROOT / "configs" / "missing_check_registry.json"
    environment = environment_status()
    payload = {
        "status": "ok",
        "version": VERSION,
        "root": str(ROOT),
        "data_root": str(DATA_ROOT),
        "commands": {"init": "egab.py init", "self-test": "egab.py self-test", "preflight": "egab.py preflight", **COMMANDS},
        "environment": environment,
        "missing_scripts": [
            script for script in COMMANDS.values() if not (ROOT / script).is_file()
        ],
        "config": {
            "repair_templates": repair_templates_status(repair_templates_path, missing_check_registry_path),
            "missing_check_registry": missing_check_registry_status(missing_check_registry_path),
        },
    }
    console_failed = environment["console_probe"] is not None and environment["console_probe"]["returncode"] != 0
    root_mismatch = environment["console_root_match"] is False
    if (
        payload["missing_scripts"]
        or any(item["status"] != "ok" for item in payload["config"].values())
        or console_failed
        or root_mismatch
    ):
        payload["status"] = "failed"
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["status"] == "ok" else 1


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="store_true", help="Print EGAB CLI version.")
    parser.add_argument("command", nargs="?", choices=["doctor", "self-test", "init", "preflight", *COMMANDS])
    parser.add_argument("args", nargs=argparse.REMAINDER)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.version:
        print(f"egab {VERSION}")
        return 0
    if args.command == "doctor":
        return doctor()
    if args.command == "init":
        return init_task(args.args)
    if args.command == "preflight":
        return preflight(args.args)
    if args.command == "self-test":
        return self_test()
    if args.command in COMMANDS:
        return run_script(args.command, args.args)
    print("No command supplied. Run `egab.py --help`.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
