from pathlib import Path

from scripts.check_wheel_build import REQUIRED_SUFFIXES, check_wheel_build


ROOT = Path(__file__).resolve().parents[1]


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
    }
    assert required.issubset(REQUIRED_SUFFIXES)

    report = check_wheel_build()

    assert report["status"] == "ok", report
    assert report["missing_required_suffixes"] == []


def test_runtime_dependencies_are_declared() -> None:
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")

    assert '"PyYAML>=6,<7"' in pyproject
    assert '"pypdf>=5,<6"' in pyproject
