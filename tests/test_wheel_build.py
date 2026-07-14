from pathlib import Path

from scripts.check_wheel_build import REQUIRED_SUFFIXES, check_wheel_build


ROOT = Path(__file__).resolve().parents[1]

TASK_PRIOR_RUNTIME_FILES = {
    "configs/task_prior_defaults.json",
    "schemas/bayesian_prior.schema.json",
    "schemas/prior_use_trace.schema.json",
    "schemas/soft_prior.schema.json",
    "schemas/task_prior_evidence.schema.json",
    "schemas/task_prior_manifest.schema.json",
    "schemas/task_prior_queries.schema.json",
    "schemas/task_prior_task_contract.schema.json",
    "scripts/acquire_task_prior_sources.py",
    "scripts/audit_task_prior_evidence.py",
    "scripts/build_evidence_registry.py",
    "scripts/compile_soft_prior.py",
    "scripts/discover_task_prior_sources.py",
    "scripts/freeze_task_prior.py",
    "scripts/generate_prior_arm_artifacts.py",
    "scripts/mount_autoresearch_prior.py",
    "scripts/mount_deepscientist_prior.py",
    "scripts/parse_task_prior_sources.py",
    "scripts/prior_compiler_prompts.py",
    "scripts/run_prior_compiler_codex.py",
    "scripts/run_task_prior_pipeline.py",
    "scripts/select_task_prior_sources.py",
    "scripts/task_prior_adapters.py",
    "scripts/task_prior_contracts.py",
    "schemas/bayesian_prior.v2.schema.json",
    "schemas/route_probe_manifest.schema.json",
    "scripts/theory_aligned_prior.py",
    "scripts/generate_route_probe_matrix.py",
    "scripts/theory_alignment.py",
    "scripts/prior_reranking.py",
    "schemas/prior_reranking.schema.json",
}


def test_wheel_build_includes_external_symbolic_assets() -> None:
    required = {
        "schemas/external_symbolic_source_catalog.schema.json",
        "configs/external_symbolic_catalog_selection.json",
        "benchmarks/external_symbolic_policy/source_catalog.json",
        "benchmarks/external_symbolic_policy/selection_audit.json",
        "benchmarks/external_symbolic_policy/source_manifest.json",
        "benchmarks/external_symbolic_policy/policy_source/evidence_registry.json",
        "benchmarks/external_symbolic_policy/policy_source/reviewed_memo_v2.md",
        "benchmarks/external_symbolic_policy/policy_source/policy_ir.json",
        "benchmarks/external_symbolic_policy/policy_source/agent_brief.md",
        "schemas/symbolic_analysis.schema.json",
        "templates/external_symbolic_discovery/program.md",
        "templates/external_symbolic_discovery/task_context.json",
        "templates/deepscientist_skills/egab-symbolic-experiment/SKILL.md",
        "schemas/policy_ir.v2.schema.json",
        "schemas/policy_ir.v3.schema.json",
        "schemas/decision_trace.schema.json",
        "schemas/decision_trace.v2.schema.json",
        "scripts/action_binding.py",
        "scripts/symbolic_action_binding.py",
        "scripts/route_action_constraints.py",
        "scripts/symbolic_route_action.py",
        "benchmarks/external_symbolic_policy/policy_source_v2/policy_ir.json",
        "benchmarks/external_symbolic_policy/policy_source_v2/agent_brief.md",
        "examples/minimal/task_v2/policy_ir.json",
        "examples/minimal/task_v2/arm_artifacts/VERIFIED_POLICY_BRIEF/policy_ir.json",
        *TASK_PRIOR_RUNTIME_FILES,
    }
    assert required.issubset(REQUIRED_SUFFIXES)

    report = check_wheel_build()

    assert report["status"] == "ok", report
    assert report["missing_required_suffixes"] == []


def test_runtime_dependencies_are_declared() -> None:
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")

    assert '"PyYAML>=6,<7"' in pyproject
    assert '"pypdf>=5,<6"' in pyproject
