#!/usr/bin/env python3

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from scripts.platform_tools import find_bash


SKILL_ROOT = Path(__file__).resolve().parents[1]
INIT_SCRIPT = SKILL_ROOT / "scripts" / "init_task_bootstrap.sh"
EXTRACT_SCRIPT = SKILL_ROOT / "scripts" / "extract_project_context.py"
COMPILE_SEARCH_SCRIPT = SKILL_ROOT / "scripts" / "compile_storm_to_search_plan.py"
COMPILE_CONTEXT_SCRIPT = SKILL_ROOT / "scripts" / "compile_project_context_to_storm.py"
COMPILE_MEMO_SCRIPT = SKILL_ROOT / "scripts" / "compile_reviewed_memo_to_brief.py"
COMPILE_AGENT_CONTEXT_SCRIPT = SKILL_ROOT / "scripts" / "compile_agent_context.py"
RUN_SEARCH_PLAN_SCRIPT = SKILL_ROOT / "scripts" / "run_search_plan.py"
DRAFT_EVIDENCE_CARDS_SCRIPT = SKILL_ROOT / "scripts" / "draft_evidence_cards_from_retrieval.py"
DEFAULT_PIPELINE_SCRIPT = SKILL_ROOT / "scripts" / "run_default_briefing_pipeline.py"
UPDATE_LITERATURE_STATUS_SCRIPT = SKILL_ROOT / "scripts" / "update_literature_status.py"
CLEANUP_LEGACY_COMPAT_SCRIPT = SKILL_ROOT / "scripts" / "cleanup_legacy_compat_paths.py"
STATUS_UTILS_SCRIPT = SKILL_ROOT / "scripts" / "literature_status_utils.py"


def run(command: list[str]) -> None:
    if command and command[0] == "bash":
        bash = find_bash()
        if bash is None:
            pytest.skip("bash is not installed")
        command = [bash, *command[1:]]
    subprocess.run(command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def make_project(root: Path) -> None:
    root.mkdir(parents=True)
    (root / "README.md").write_text(
        "\n".join(
            [
                "# Example training benchmark",
                "",
                "Task: improve a compact Transformer training run without changing the evaluator.",
                "Metric: validation loss, lower is better.",
                "Budget: each candidate has a 300s wall-clock budget on one accelerator.",
                "Allowed edits: model architecture, optimizer, and training schedule.",
                "Forbidden edits: dataset, tokenizer, evaluator, seed, and runtime budget.",
                "Known baseline: stable reference training recipe.",
                "Prior results: schedule-only tweaks plateaued and wider models were unstable.",
                "Failure mode: OOM occurred when increasing model depth.",
                "Implementation sources to search: GitHub training recipes and official framework docs.",
            ]
        )
        + "\n",
        encoding="utf-8",
    )


def test_search_plan_bootstraps_from_project_context() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        base = Path(tmpdir)
        project = base / "project"
        make_project(project)
        task_base = base / "literature" / "task-bootstrap"
        task_root = task_base / "demo"

        run(["bash", str(INIT_SCRIPT), "demo", str(task_base)])
        run([sys.executable, str(EXTRACT_SCRIPT), str(task_root), "--project-root", str(project), "--overwrite"])
        run([sys.executable, str(COMPILE_SEARCH_SCRIPT), str(task_root), "--overwrite"])

        search_plan = (task_root / "search_plan.md").read_text(encoding="utf-8")
        question_bank = (task_root / "storm" / "question_bank.md").read_text(encoding="utf-8")
        source_seeds = (task_root / "storm" / "source_seeds.md").read_text(encoding="utf-8")

        assert "<add query after editing storm/question_bank.md>" not in search_plan
        assert "<one sentence>" not in search_plan
        assert "validation loss" in search_plan.lower() or "fixed budget" in search_plan.lower()
        assert "fixed-budget" in search_plan.lower() or "5-minute" in search_plan.lower()
        assert "OOM" in search_plan or "oom" in search_plan
        assert "GitHub" in question_bank
        assert "official framework docs" in question_bank
        assert "validation" in source_seeds


def test_explicit_context_compile_respects_task_context_without_fixed_route() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        task_root = Path(tmpdir)
        (task_root / "project_context.md").write_text(
            "# Project Context\n\n"
            "## Task objective\n\n"
            "- Improve a domain-specific model under a fixed evaluation protocol.\n\n"
            "## Search implications\n\n"
            "- Methods to search for: architecture, optimizer, and data-efficient training methods.\n"
            "- Implementation or documentation sources to search for: GitHub examples and official docs.\n",
            encoding="utf-8",
        )
        (task_root / "task_context.json").write_text(
            json.dumps(
                {
                    "task_objective": "Improve a domain-specific model under a fixed evaluation protocol",
                    "benchmark": "custom held-out benchmark",
                    "metric": "F1 score, higher is better",
                    "budget": "equal API and runtime budget",
                    "task_regime": "data-limited supervised learning",
                    "allowed_edits": ["model head", "optimizer", "training recipe"],
                    "forbidden_edits": ["test labels", "evaluator", "budget"],
                    "failure_modes": ["overfitting on small validation split"],
                    "search_implications": {
                        "methods_to_search": ["regularization", "calibration", "parameter-efficient tuning"],
                        "implementation_sources_to_search": ["GitHub examples", "official docs"],
                    },
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

        run([sys.executable, str(COMPILE_CONTEXT_SCRIPT), str(task_root), "--overwrite"])

        question_bank = (task_root / "storm" / "question_bank.md").read_text(encoding="utf-8")
        limitations = (task_root / "storm" / "storm_limitations.md").read_text(encoding="utf-8")

        assert "custom held-out benchmark" in question_bank
        assert "F1 score" in question_bank
        assert "GitHub examples" in question_bank
        assert "official docs" in question_bank
        assert "overfitting on small validation split" in limitations
        assert "generic half-KV" not in question_bank
        assert "AutoResearch" not in question_bank


def test_agent_context_compiler_accepts_agent_brief_default_output() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        task_root = Path(tmpdir)
        (task_root / "task_context.json").write_text(
            json.dumps(
                {
                    "task_objective": "Improve validation loss under a fixed budget",
                    "benchmark": "fixed-budget training benchmark",
                    "metric": "validation loss, lower is better",
                    "budget": "equal wall-clock budget",
                    "allowed_edits": ["model", "optimizer", "schedule"],
                    "forbidden_edits": ["data", "evaluator", "seed", "budget"],
                    "success_rule": "lower validation loss under comparable run",
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        (task_root / "reviewed_memo_v2.md").write_text(
            "# Reviewed Memo v2\n\n"
            "## Key research questions\n\n"
            "- Which route should be tried first under the fixed budget?\n\n"
            "## Route evidence\n\n"
            "- E001: use a macro route with a reversible feasibility check.\n\n"
            "## Baseline evidence\n\n"
            "- E001: schedule-only tweaks appear insufficient.\n\n"
            "## Metric evidence\n\n"
            "- E001: validation loss is the endpoint metric.\n\n"
            "## Failure-mode evidence\n\n"
            "- E001: memory growth can cause OOM.\n\n"
            "## Claim-boundary evidence\n\n"
            "- E001: evidence supports priority only, not endpoint superiority.\n\n"
            "## Recommended route candidates\n\n"
            "- First test a macro mechanism with a small feasibility patch.\n\n"
            "## Open risks and uncertainties\n\n"
            "- Memory feasibility remains uncertain.\n",
            encoding="utf-8",
        )

        run([sys.executable, str(COMPILE_MEMO_SCRIPT), str(task_root), "--overwrite"])
        assert (task_root / "agent_brief.md").is_file()
        assert not (task_root / "agent_brief_v2.md").exists()

        run(
            [
                sys.executable,
                str(COMPILE_AGENT_CONTEXT_SCRIPT),
                str(task_root),
                "--allow-unreviewed",
                "--no-status-update",
                "--no-frontend-refresh",
                "--overwrite",
            ]
        )

        agent_context = (task_root / "agent_context.md").read_text(encoding="utf-8")
        manifest = json.loads((task_root / "agent_context.compile_manifest.json").read_text(encoding="utf-8"))
        assert "Downstream use: `ready_with_unreviewed_override`" in agent_context
        assert "macro route" in agent_context or "macro mechanism" in agent_context
        assert manifest["sources"]["agent_brief"].endswith("agent_brief.md")


def test_compile_reviewed_memo_writes_policy_ir_contract() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        task_root = Path(tmpdir)
        (task_root / "task_context.json").write_text(
            json.dumps(
                {
                    "task_objective": "Improve a benchmark under equal budget.",
                    "metric": "validation loss, lower is better",
                    "budget": "5 rounds",
                    "resource_limits": "single GPU",
                    "benchmark": "fixed validation benchmark",
                    "task_regime": "equal-budget model optimization",
                    "allowed_edits": ["model.py", "train.py"],
                    "forbidden_edits": ["data", "evaluator"],
                    "success_rule": "lower validation loss under comparable run",
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        (task_root / "reviewed_memo_v2.md").write_text(
            "# Reviewed Memo v2\n\n"
            "## Recommended route candidates\n\n"
            "- Try a reversible macro route first.\n"
            "- Pivot to optimizer schedule if the macro route is invalid.\n\n"
            "## Route evidence\n\n"
            "- E001 supports the macro route under equal budget.\n\n"
            "## Failure-mode evidence\n\n"
            "- E001 warns that macro routes can trigger OOM.\n\n"
            "## Claim-boundary evidence\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n",
            encoding="utf-8",
        )

        run([sys.executable, str(COMPILE_MEMO_SCRIPT), str(task_root), "--overwrite"])

        policy_ir = json.loads((task_root / "policy_ir.json").read_text(encoding="utf-8"))
        assert policy_ir["contract_version"] == "egab.policy_ir.v1"
        assert policy_ir["source"] == "reviewed_memo"
        assert policy_ir["review_actions"]["reviewed_memo"] == "reviewed_memo_v2.md"
        assert policy_ir["route_clusters"][0]["rank"] == 1
        assert "Try a reversible macro route first." in policy_ir["route_clusters"][0]["route"]
        assert policy_ir["claim_boundaries"] == [
            "Evidence supports route priority only, not endpoint superiority."
        ]
        assert policy_ir["generated_artifacts"]["agent_brief"] == "agent_brief.md"
        assert policy_ir["route_taxonomy"]["mode"] == "dynamic_task_derived"
        assert policy_ir["route_taxonomy"]["lm_domain_pack_used"] is False
        assert "reviewed_memo_route" in policy_ir["route_taxonomy"]["route_families"]
        brief = (task_root / "agent_brief.md").read_text(encoding="utf-8")
        preferred_route = brief.split("## Preferred route", maxsplit=1)[1].split("## Evidence-to-context fit", maxsplit=1)[0]
        assert "Allowed edit surface: model.py, train.py" in preferred_route
        assert "Do not edit: data, evaluator" in preferred_route
        assert "Budget/resource guard: 5 rounds; single GPU" in preferred_route
        assert "Context fit:" in preferred_route
        assert "fixed validation benchmark" in preferred_route
        assert "equal-budget model optimization" in preferred_route
        assert "Scope guard:" in preferred_route
        assert "one mechanism" in preferred_route
        assert "smallest reversible patch" in preferred_route
        assert "Pivot rule:" in preferred_route
        assert "Metric/success guard: validation loss, lower is better; lower validation loss under comparable run" in preferred_route
        assert "Risk control:" in preferred_route
        assert "macro routes can trigger OOM" in preferred_route
        assert "Claim boundary:" in preferred_route
        assert "not endpoint superiority" in preferred_route


def write_v2_compile_fixture(
    task_root: Path,
    *,
    include_incumbent: bool = True,
    grounded_uncertainty: bool = True,
) -> None:
    (task_root / "task_context.json").write_text(
        json.dumps(
            {
                "task_objective": "Choose a bounded route under equal budget.",
                "benchmark": "public development benchmark",
                "metric": "public validation loss, lower is better",
                "budget": "two bounded rounds",
                "allowed_edits": ["candidate.json"],
                "forbidden_edits": ["evaluator", "private data"],
                "success_rule": "lower public validation loss under equal budget",
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (task_root / "evidence_registry.json").write_text(
        json.dumps([{"evidence_id": "E001", "title": "Reviewed route evidence"}], indent=2)
        + "\n",
        encoding="utf-8",
    )
    incumbent = "- E001: Retain route alpha when an alternative lacks decisive public evidence.\n" if include_incumbent else ""
    uncertainty = (
        "- E001: Public evidence may remain unresolved.\n"
        if grounded_uncertainty
        else "- Public evidence may remain unresolved.\n"
    )
    (task_root / "reviewed_memo_v2.md").write_text(
        "# Reviewed Memo v2\n\n"
        "## Recommended route candidates\n\n"
        "- E001: Compare route alpha and route beta under the bounded public contract.\n"
        f"{incumbent}"
        "- E001: Pivot to route beta only after a declared public trigger.\n\n"
        "## Route evidence\n\n"
        "- E001: The retained evidence supports bounded route comparison.\n\n"
        "## Metric evidence\n\n"
        "- E001: Select the route with lower public validation loss under equal budget.\n\n"
        "## Failure-mode evidence\n\n"
        "- E001: Reject a route when its prerequisite is absent.\n"
        "- E001: Do not expand scope after invalid output.\n\n"
        "## Open risks and uncertainties\n\n"
        f"{uncertainty}\n"
        "## Claim-boundary evidence\n\n"
        "- E001: Evidence supports route priority only, not endpoint superiority.\n",
        encoding="utf-8",
    )


def write_symbolic_v3_compile_fixture(task_root: Path) -> None:
    (task_root / "task_context.json").write_text(
        json.dumps(
            {
                "task_objective": "Choose bounded symbolic action families.",
                "benchmark": "anonymous symbolic development benchmark",
                "metric": "public validation loss under equal budget",
                "budget": "two bounded rounds",
                "allowed_edits": ["strategy.json"],
                "forbidden_edits": ["evaluator", "private data"],
                "success_rule": "lower public validation loss under equal budget",
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    evidence_ids = ["E_AIF_2019", "E_SINDY_2016", "E_SRBENCH_2021"]
    (task_root / "evidence_registry.json").write_text(
        json.dumps(
            [{"evidence_id": value, "title": value} for value in evidence_ids],
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (task_root / "reviewed_memo_v2.md").write_text(
        "# Reviewed Memo v2\n\n"
        "## Recommended route candidates\n\n"
        "- E_AIF_2019, E_SINDY_2016, and E_SRBENCH_2021: First diagnose each formula, then assign the narrowest plausible polynomial, product, ratio, rational, trigonometric, separable, exp_log, or ode_polynomial family.\n"
        "- E_SINDY_2016: For low-order patterns, start with polynomial or ode_polynomial and a small term budget; use product only when interactions are visibly necessary.\n"
        "- E_AIF_2019: For quotient structure, compare product and ratio before broader rational search.\n"
        "- E_AIF_2019: For periodic or composed structure, compare trigonometric, separable, and exp_log routes.\n"
        "- E_SRBENCH_2021: Retain improving assignments and pivot non-improving formulas to the next distinct family.\n\n"
        "## Route evidence\n\n"
        "- E_AIF_2019: Structural decomposition supports bounded route choice.\n"
        "- E_SINDY_2016: Sparse libraries support a small term budget.\n"
        "- E_SRBENCH_2021: Diverse regimes require per-formula choices.\n\n"
        "## Metric evidence\n\n"
        "- E_SRBENCH_2021: Select with public validation and complexity under equal budget.\n\n"
        "## Failure-mode evidence\n\n"
        "- E_AIF_2019: Reject a broad candidate when a narrow structural hypothesis is available.\n"
        "- E_SINDY_2016: Do not expand a sparse library without public evidence.\n\n"
        "## Open risks and uncertainties\n\n"
        "- E_SRBENCH_2021: Public evidence may remain unresolved.\n\n"
        "## Claim-boundary evidence\n\n"
        "- E_AIF_2019: Evidence supports route priority only, not endpoint superiority.\n",
        encoding="utf-8",
    )


def test_compile_reviewed_memo_emits_executable_v3_routes(tmp_path: Path) -> None:
    write_symbolic_v3_compile_fixture(tmp_path)

    completed = subprocess.run(
        [
            sys.executable,
            str(COMPILE_MEMO_SCRIPT),
            str(tmp_path),
            "--policy-version",
            "v3",
            "--route-action-adapter",
            "external_symbolic.strategy-tags.v1",
            "--overwrite",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr

    policy = json.loads((tmp_path / "policy_ir.json").read_text(encoding="utf-8"))
    brief = (tmp_path / "agent_brief.md").read_text(encoding="utf-8")
    assert policy["contract_version"] == "egab.policy_ir.v3"
    selectable = [
        row["route_id"]
        for row in policy["route_clusters"]
        if "action_constraints" in row
    ]
    assert selectable == ["route-002", "route-003", "route-004"]
    assert "action_constraints" not in policy["route_clusters"][0]
    assert "action_constraints" not in policy["route_clusters"][4]
    assert policy["route_clusters"][2]["action_constraints"][
        "exception_required_for_any"
    ] == ["family:rational"]
    route_sections = brief.split("## Preferred route", 1)[1].split(
        "## Metric and baseline contract", 1
    )[0]
    assert "route-001" not in route_sections
    assert "route-005" not in route_sections


def test_compile_reviewed_memo_v3_requires_adapter(tmp_path: Path) -> None:
    write_symbolic_v3_compile_fixture(tmp_path)

    completed = subprocess.run(
        [
            sys.executable,
            str(COMPILE_MEMO_SCRIPT),
            str(tmp_path),
            "--policy-version",
            "v3",
            "--overwrite",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode != 0
    assert "v3 requires --route-action-adapter" in completed.stderr


def test_compile_reviewed_memo_emits_explicit_grounded_v2_protocol(tmp_path: Path) -> None:
    write_v2_compile_fixture(tmp_path)

    run(
        [
            sys.executable,
            str(COMPILE_MEMO_SCRIPT),
            str(tmp_path),
            "--policy-version",
            "v2",
            "--overwrite",
        ]
    )

    policy = json.loads((tmp_path / "policy_ir.json").read_text(encoding="utf-8"))
    brief = (tmp_path / "agent_brief.md").read_text(encoding="utf-8")
    assert policy["contract_version"] == "egab.policy_ir.v2"
    assert [row["route_id"] for row in policy["route_clusters"]] == [
        "route-001",
        "route-002",
        "route-003",
    ]
    protocol = policy["decision_protocol"]
    rules = [
        protocol["candidate_rule"],
        *protocol["ordered_guards"],
        protocol["selection_rule"],
        protocol["incumbent_rule"],
        protocol["pivot_rule"],
        protocol["uncertainty_rule"],
    ]
    assert {rule["rule_id"] for rule in rules} == {
        "candidate-001",
        "guard-001",
        "guard-002",
        "select-001",
        "retain-001",
        "pivot-001",
        "uncertain-001",
    }
    assert all(rule["evidence_ids"] == ["E001"] for rule in rules)
    assert policy["avoid_list"] == ["E001: Do not expand scope after invalid output."]
    assert brief.index("## Decision Protocol") < brief.index("## Task objective")
    for rule in rules:
        instruction = rule.get("instruction") or rule["check"]
        assert brief.count(f"`{rule['rule_id']}`") == 1
        assert brief.count(instruction) == 1
    route_sections = brief.split("## Preferred route", 1)[1].split("## Metric and baseline contract", 1)[0]
    assert protocol["selection_rule"]["instruction"] not in route_sections
    assert protocol["pivot_rule"]["instruction"] not in route_sections
    assert protocol["ordered_guards"][0]["check"] not in route_sections


def test_compile_reviewed_memo_v2_rejects_missing_grounded_incumbent(tmp_path: Path) -> None:
    write_v2_compile_fixture(tmp_path, include_incumbent=False)

    completed = subprocess.run(
        [
            sys.executable,
            str(COMPILE_MEMO_SCRIPT),
            str(tmp_path),
            "--policy-version",
            "v2",
            "--overwrite",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode != 0
    assert "missing grounded incumbent_rule" in completed.stderr


def test_v2_claim_boundary_uncertainty_is_not_rendered_twice(tmp_path: Path) -> None:
    write_v2_compile_fixture(tmp_path, grounded_uncertainty=False)

    run(
        [
            sys.executable,
            str(COMPILE_MEMO_SCRIPT),
            str(tmp_path),
            "--policy-version",
            "v2",
            "--overwrite",
        ]
    )

    policy = json.loads((tmp_path / "policy_ir.json").read_text(encoding="utf-8"))
    brief = (tmp_path / "agent_brief.md").read_text(encoding="utf-8")
    uncertainty = policy["decision_protocol"]["uncertainty_rule"]
    assert brief.count(uncertainty["instruction"]) == 1


def test_v2_role_instructions_remain_unique_when_one_statement_supports_two_roles(
    tmp_path: Path,
) -> None:
    write_v2_compile_fixture(tmp_path)
    memo_path = tmp_path / "reviewed_memo_v2.md"
    memo = memo_path.read_text(encoding="utf-8")
    memo = memo.replace(
        "- E001: Retain route alpha when an alternative lacks decisive public evidence.\n"
        "- E001: Pivot to route beta only after a declared public trigger.\n",
        "- E001: Retain route alpha without decisive alternative evidence and pivot to route beta only after a declared public trigger.\n",
    )
    memo_path.write_text(memo, encoding="utf-8")

    run(
        [
            sys.executable,
            str(COMPILE_MEMO_SCRIPT),
            str(tmp_path),
            "--policy-version",
            "v2",
            "--overwrite",
        ]
    )

    policy = json.loads((tmp_path / "policy_ir.json").read_text(encoding="utf-8"))
    protocol = policy["decision_protocol"]
    texts = [
        protocol["candidate_rule"]["instruction"],
        *[guard["check"] for guard in protocol["ordered_guards"]],
        protocol["selection_rule"]["instruction"],
        protocol["incumbent_rule"]["instruction"],
        protocol["pivot_rule"]["instruction"],
        protocol["uncertainty_rule"]["instruction"],
    ]
    brief = (tmp_path / "agent_brief.md").read_text(encoding="utf-8")
    assert len(texts) == len(set(texts))
    assert all(brief.count(text) == 1 for text in texts)


def test_compile_reviewed_memo_preserves_evidence_ids_and_claim_boundary_in_brief() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        task_root = Path(tmpdir)
        (task_root / "task_context.json").write_text(
            json.dumps({"task_objective": "Improve a benchmark under equal budget."}, ensure_ascii=False, indent=2)
            + "\n",
            encoding="utf-8",
        )
        (task_root / "reviewed_memo_v2.md").write_text(
            "# Reviewed Memo v2\n\n"
            "## Recommended route candidates\n\n"
            "- Try route A first.\n\n"
            "## Route evidence\n\n"
            "- E_ALPHA supports route A.\n"
            "- E_BETA supports a fallback.\n\n"
            "## Claim-boundary evidence\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n",
            encoding="utf-8",
        )

        run([sys.executable, str(COMPILE_MEMO_SCRIPT), str(task_root), "--overwrite"])

        brief = (task_root / "agent_brief.md").read_text(encoding="utf-8")
        assert "Evidence IDs: E_ALPHA, E_BETA" in brief
        preferred_route = brief.split("## Preferred route", maxsplit=1)[1].split("## Evidence-to-context fit", maxsplit=1)[0]
        assert "Supporting evidence IDs: E_ALPHA" in preferred_route
        assert "Evidence supports route priority only, not endpoint superiority." in brief


def test_compile_reviewed_memo_uses_registry_ids_when_memo_has_no_explicit_ids() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        task_root = Path(tmpdir)
        (task_root / "task_context.json").write_text(
            json.dumps({"task_objective": "Improve a benchmark under equal budget."}, ensure_ascii=False, indent=2)
            + "\n",
            encoding="utf-8",
        )
        (task_root / "evidence_registry.json").write_text(
            json.dumps(
                [
                    {"evidence_id": "E001", "source": "local_artifact", "title": "Benchmark contract"},
                    {"evidence_id": "E_ROUTE", "source": "scholarly", "title": "Route evidence"},
                ],
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        (task_root / "reviewed_memo_v2.md").write_text(
            "# Reviewed Memo v2\n\n"
            "The memo is accepted for route selection only and is not endpoint evidence.\n",
            encoding="utf-8",
        )

        run([sys.executable, str(COMPILE_MEMO_SCRIPT), str(task_root), "--overwrite"])

        brief = (task_root / "agent_brief.md").read_text(encoding="utf-8")
        policy_ir = json.loads((task_root / "policy_ir.json").read_text(encoding="utf-8"))
        policy_ids = {card["evidence_id"] for card in policy_ir["evidence_cards"]}
        assert "Evidence IDs: E001, E_ROUTE" in brief
        assert policy_ids == {"E001", "E_ROUTE"}


def test_reviewed_memo_gpt_proxy_note_does_not_trigger_lm_pack_for_molecular_task() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        task_root = Path(tmpdir)
        (task_root / "evidence_registry.json").write_text(
            json.dumps(
                [
                    {
                        "evidence_id": "E1",
                        "title": "TDC ADMET molecular property benchmark",
                        "summary": "Molecular property prediction with fixed evaluator and public-dev split.",
                    }
                ],
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        (task_root / "task_context.json").write_text(
            json.dumps(
                {
                    "task_objective": "Improve TDC ADMET molecular property prediction.",
                    "benchmark": "molecular property prediction",
                    "metric": "mean normalized endpoint score, higher is better",
                    "task_regime": "non-LM tabular molecular property prediction",
                    "allowed_edits": ["RDKit featurization", "scikit-learn model"],
                    "forbidden_edits": ["hidden labels", "evaluator"],
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        (task_root / "reviewed_memo_v2.md").write_text(
            "# Reviewed Memo v2\n\n"
            "Review status: GPT-proxy reviewed for a molecular task.\n\n"
            "## Route evidence\n\n"
            "- E1: Use molecular fingerprints under the fixed evaluator.\n\n"
            "## Recommended route candidates\n\n"
            "- RDKit fingerprint plus simple supervised model. Evidence: E1.\n\n"
            "## Claim-boundary evidence\n\n"
            "- E1: Claim only local public-dev endpoint prediction.\n",
            encoding="utf-8",
        )

        run([sys.executable, str(COMPILE_MEMO_SCRIPT), str(task_root), "--overwrite"])

        policy_ir = json.loads((task_root / "policy_ir.json").read_text(encoding="utf-8"))
        assert policy_ir["route_taxonomy"]["mode"] == "dynamic_task_derived"
        assert policy_ir["route_taxonomy"]["lm_domain_pack_used"] is False


def test_search_plan_emits_quality_report_for_noisy_queries() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        task_root = Path(tmpdir)
        (task_root / "search_plan.md").write_text(
            "# Search Plan\n\n"
            "## Task objective\n\n"
            "Improve validation loss under fixed budget.\n\n"
            "## Decision to support\n\n"
            "Choose a route.\n\n"
            "## Search buckets\n\n"
            "- direct task match\n\n"
            "## Planned rounds\n\n"
            "### Round 1\n\n"
            "- Goal: Test noisy query.\n"
            "- Bucket: direct task match\n"
            "- Query: `Task improve objective budget placeholder fill` \n"
            "- Success signal: any result.\n",
            encoding="utf-8",
        )

        subprocess.run(
            [
                sys.executable,
                str(RUN_SEARCH_PLAN_SCRIPT),
                str(task_root),
                "--provider",
                "dry-run",
                "--rounds",
                "1",
                "--per-query",
                "1",
                "--overwrite-log",
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        quality_path = task_root / "retrieval" / "retrieval_quality_report.json"
        assert quality_path.is_file()
        payload = json.loads(quality_path.read_text(encoding="utf-8"))
        assert payload["summary"]["round_count"] == 1
        assert payload["rounds"][0]["status"] in {"needs_query_repair", "too_thin"}
        assert payload["rounds"][0]["repair_hint"] != "none"


def test_search_plan_repair_hint_rewrites_query() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        task_root = Path(tmpdir)
        (task_root / "storm").mkdir(parents=True, exist_ok=True)
        (task_root / "retrieval").mkdir(parents=True, exist_ok=True)
        (task_root / "retrieval" / "retrieval_quality_report.json").write_text(
            json.dumps(
                {
                    "rounds": [
                        {
                            "round_index": 1,
                            "bucket": "direct task match",
                            "query": "Task improve objective budget placeholder fill",
                            "status": "needs_query_repair",
                            "repair_hint": "tighten query terms",
                        }
                    ]
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        (task_root / "storm" / "question_bank.md").write_text(
            "# STORM Question Bank\n\n## Direct task questions\n\n- Which methods directly target validation loss under fixed budget?\n",
            encoding="utf-8",
        )
        (task_root / "storm" / "source_seeds.md").write_text(
            "# STORM Source Seeds\n\n| Source or term | Type | Why surfaced | Follow-up action |\n|---|---|---|---|\n| validation loss | `term` | task term | search |\n",
            encoding="utf-8",
        )
        (task_root / "storm" / "storm_limitations.md").write_text(
            "# STORM Limitations\n\n## Source bias risks\n\n- none\n",
            encoding="utf-8",
        )
        (task_root / "storm" / "topic_framing.md").write_text(
            "# STORM Topic Framing\n\n## Task objective\n\n- Improve validation loss under fixed budget.\n",
            encoding="utf-8",
        )
        (task_root / "storm" / "perspectives.md").write_text(
            "# STORM Perspectives\n\n## Direct task perspective\n\n- What route should be tried first?\n",
            encoding="utf-8",
        )

        subprocess.run(
            [
                sys.executable,
                str(COMPILE_SEARCH_SCRIPT),
                str(task_root),
                "--overwrite",
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        search_plan = (task_root / "search_plan.md").read_text(encoding="utf-8")
        assert "validation loss" in search_plan.lower() or "fixed budget" in search_plan.lower().lower()
        assert "placeholder" not in search_plan.lower()
        assert "task improve objective budget" not in search_plan.lower()


def test_search_plan_repair_low_quality_emits_repaired_rounds() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        task_root = Path(tmpdir)
        (task_root / "storm").mkdir(parents=True, exist_ok=True)
        (task_root / "storm" / "question_bank.md").write_text(
            "# STORM Question Bank\n\n## Direct task questions\n\n- Which methods directly target validation loss under fixed budget?\n",
            encoding="utf-8",
        )
        (task_root / "storm" / "source_seeds.md").write_text(
            "# STORM Source Seeds\n\n| Source or term | Type | Why surfaced | Follow-up action |\n|---|---|---|---|\n| validation loss | `term` | task term | search |\n",
            encoding="utf-8",
        )
        (task_root / "storm" / "storm_limitations.md").write_text(
            "# STORM Limitations\n\n## Source bias risks\n\n- none\n",
            encoding="utf-8",
        )
        (task_root / "storm" / "topic_framing.md").write_text(
            "# STORM Topic Framing\n\n## Task objective\n\n- Improve validation loss under fixed budget.\n",
            encoding="utf-8",
        )
        (task_root / "storm" / "perspectives.md").write_text(
            "# STORM Perspectives\n\n## Direct task perspective\n\n- What route should be tried first?\n",
            encoding="utf-8",
        )
        (task_root / "search_plan.md").write_text(
            "# Search Plan\n\n## Task objective\n\nImprove validation loss.\n\n## Decision to support\n\nChoose a route.\n\n## Planned rounds\n\n### Round 1\n\n- Goal: Test noisy query.\n- Bucket: direct task match\n- Query: `Task improve objective budget placeholder fill`\n- Success signal: any result.\n",
            encoding="utf-8",
        )

        subprocess.run(
            [
                sys.executable,
                str(RUN_SEARCH_PLAN_SCRIPT),
                str(task_root),
                "--provider",
                "dry-run",
                "--rounds",
                "1",
                "--per-query",
                "1",
                "--repair-low-quality",
                "--overwrite-log",
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        quality_path = task_root / "retrieval" / "retrieval_quality_report.json"
        payload = json.loads(quality_path.read_text(encoding="utf-8"))
        assert payload["summary"]["round_count"] == 2
        assert (task_root / "retrieval" / "search_log.generated.md").is_file()
        assert payload["rounds"][0]["query"] == "Task improve objective budget placeholder fill"
        assert payload["rounds"][0]["repair_stage"] == "original"
        assert payload["rounds"][1]["repair_stage"] == "repaired"
        assert "placeholder" not in payload["rounds"][1]["query"].lower()


def test_search_results_filter_weak_task_relevance_before_card_drafting() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        task_root = Path(tmpdir)
        (task_root / "search_plan.md").write_text(
            "# Search Plan\n\n"
            "## Planned rounds\n\n"
            "### Round 1\n\n"
            "- Goal: Find optimizer schedule evidence.\n"
            "- Bucket: method family\n"
            "- Query: `transformer language model optimizer schedule validation loss`\n"
            "- Success signal: directly relevant optimizer/schedule source.\n",
            encoding="utf-8",
        )

        run([sys.executable, str(RUN_SEARCH_PLAN_SCRIPT), str(task_root), "--provider", "dry-run", "--rounds", "1"])

        import importlib.util

        spec = importlib.util.spec_from_file_location("run_search_plan_module", RUN_SEARCH_PLAN_SCRIPT)
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        round_item = module.SearchRound(
            index=1,
            goal="Find optimizer schedule evidence.",
            bucket="method family",
            query="transformer language model optimizer schedule validation loss",
            success_signal="directly relevant optimizer/schedule source.",
        )
        relevant = module.PaperCandidate(
            provider="openalex",
            round_index=1,
            bucket="method family",
            query=round_item.query,
            provider_rank=1,
            title="Learning rate schedules for transformer language model training",
            year="2025",
            authors=[],
            venue="",
            doi="",
            url="",
            pdf_url="",
            cited_by_count=20,
            abstract="Transformer language model training with optimizer schedule improves validation loss.",
            candidate_role="method-candidate",
            evidence_type="scholarly_metadata",
            source_type="scholarly",
            retrieval_score=10.0,
        )
        irrelevant = module.PaperCandidate(
            provider="openalex",
            round_index=1,
            bucket="method family",
            query=round_item.query,
            provider_rank=1,
            title="Quantum robotics benchmark with many citations",
            year="2025",
            authors=[],
            venue="",
            doi="",
            url="",
            pdf_url="",
            cited_by_count=100000,
            abstract="A robotics and protein benchmark unrelated to language model optimizer schedules.",
            candidate_role="method-candidate",
            evidence_type="scholarly_metadata",
            source_type="scholarly",
            retrieval_score=100.0,
        )

        filtered = module.apply_task_relevance([irrelevant, relevant], min_relevance=0.22)
        assert relevant in filtered
        assert irrelevant not in filtered
        assert relevant.task_relevance_score > irrelevant.task_relevance_score
        assert "transformer" in relevant.task_relevance_terms


def test_draft_evidence_cards_skips_too_thin_candidates_by_default() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        task_root = Path(tmpdir)
        (task_root / "retrieval").mkdir(parents=True, exist_ok=True)
        (task_root / "task_context.json").write_text(
            json.dumps({"task_objective": "Improve a benchmark", "benchmark": "demo", "metric": "score"}, indent=2) + "\n",
            encoding="utf-8",
        )
        (task_root / "retrieval" / "raw_results.jsonl").write_text(
            json.dumps(
                {
                    "provider": "openalex",
                    "round_index": 1,
                    "bucket": "direct task match",
                    "query": "noisy query",
                    "title": "Noisy Candidate",
                    "year": "2025",
                    "authors": ["A. Author"],
                    "venue": "Demo",
                    "doi": "",
                    "url": "https://example.com/noisy",
                    "pdf_url": "",
                    "abstract": "A candidate from a too-thin round.",
                    "candidate_role": "task-match-candidate",
                    "evidence_type": "scholarly_metadata",
                    "source_type": "scholarly",
                }
            )
            + "\n",
            encoding="utf-8",
        )
        (task_root / "retrieval" / "retrieval_quality_report.json").write_text(
            json.dumps(
                {
                    "rounds": [
                        {
                            "round_index": 1,
                            "query": "noisy query",
                            "status": "too_thin",
                            "repair_stage": "original",
                        }
                    ]
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

        run([sys.executable, str(DRAFT_EVIDENCE_CARDS_SCRIPT), str(task_root), "--overwrite"])

        manifest = json.loads((task_root / "evidence_cards" / "drafts" / "draft_manifest.json").read_text(encoding="utf-8"))
        assert manifest["card_count"] == 0


def test_draft_evidence_cards_writes_unreviewed_card_for_usable_candidate() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        task_root = Path(tmpdir)
        (task_root / "retrieval").mkdir(parents=True, exist_ok=True)
        (task_root / "task_context.json").write_text(
            json.dumps({"task_objective": "Improve validation loss", "benchmark": "demo benchmark", "metric": "validation loss"}, indent=2) + "\n",
            encoding="utf-8",
        )
        (task_root / "retrieval" / "raw_results.jsonl").write_text(
            json.dumps(
                {
                    "provider": "github",
                    "round_index": 2,
                    "bucket": "method family",
                    "query": "transformer optimizer implementation",
                    "title": "useful/repo",
                    "year": "2026",
                    "authors": ["maintainer"],
                    "venue": "GitHub repository",
                    "doi": "",
                    "url": "https://github.com/useful/repo",
                    "pdf_url": "",
                    "abstract": "Implementation recipe with optimizer details.",
                    "candidate_role": "implementation-candidate",
                    "evidence_type": "implementation",
                    "source_type": "implementation",
                }
            )
            + "\n",
            encoding="utf-8",
        )
        (task_root / "retrieval" / "retrieval_quality_report.json").write_text(
            json.dumps(
                {
                    "rounds": [
                        {
                            "round_index": 2,
                            "query": "transformer optimizer implementation",
                            "status": "good",
                            "repair_stage": "original",
                        }
                    ]
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

        run([sys.executable, str(DRAFT_EVIDENCE_CARDS_SCRIPT), str(task_root), "--overwrite"])

        cards = list((task_root / "evidence_cards" / "drafts").glob("*.md"))
        card_text = "\n".join(path.read_text(encoding="utf-8") for path in cards)
        assert "review_status: draft_unreviewed" in card_text
        assert "demo benchmark" in card_text
        assert "validation loss" in card_text
        assert "supports no endpoint claim" in card_text


def test_default_pipeline_dry_run_has_expected_steps() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        base = Path(tmpdir)
        project = base / "project"
        make_project(project)
        task_root = base / "literature" / "task-bootstrap" / "demo"

        completed = subprocess.run(
            [
                sys.executable,
                str(DEFAULT_PIPELINE_SCRIPT),
                str(task_root),
                "--project-root",
                str(project),
                "--provider",
                "dry-run",
                "--dry-run",
                "--overwrite",
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert "extract_project_context.py" in completed.stdout
        assert "compile_storm_to_search_plan.py" in completed.stdout
        assert "run_search_plan.py" in completed.stdout
        assert "draft_evidence_cards_from_retrieval.py" in completed.stdout


def test_default_pipeline_skips_agent_brief_without_reviewed_status() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        base = Path(tmpdir)
        project = base / "project"
        make_project(project)
        task_root = base / "literature" / "task-bootstrap" / "demo"

        completed = subprocess.run(
            [
                sys.executable,
                str(DEFAULT_PIPELINE_SCRIPT),
                str(task_root),
                "--project-root",
                str(project),
                "--provider",
                "dry-run",
                "--overwrite",
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert not (task_root / "agent_brief.md").exists()
        status = json.loads((task_root / "pipeline_status.json").read_text(encoding="utf-8"))
        compile_step = next(step for step in status["steps"] if step["name"] == "compile_agent_brief")
        assert compile_step["returncode"] == "skipped"
        assert compile_step["review_status"] == "unreviewed"
        assert "review gate not satisfied" in compile_step["reason"]
        assert "agent_brief.md" not in completed.stdout


def test_default_pipeline_verifies_policy_ir_after_brief_compile() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        base = Path(tmpdir)
        project = base / "project"
        make_project(project)
        task_root = base / "literature" / "task-bootstrap" / "demo"
        run(["bash", str(INIT_SCRIPT), "demo", str(base / "literature" / "task-bootstrap")])
        (task_root / "reviewed_memo_v2.md").write_text(
            "# Reviewed Memo v2\n\n"
            "## Recommended route candidates\n\n"
            "- First test a macro mechanism with a small feasibility patch.\n\n"
            "## Route evidence\n\n"
            "- E001: use a macro route with a reversible feasibility check.\n\n"
            "## Claim-boundary evidence\n\n"
            "- E001: evidence supports priority only, not endpoint superiority.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            [
                sys.executable,
                str(DEFAULT_PIPELINE_SCRIPT),
                str(task_root),
                "--project-root",
                str(project),
                "--provider",
                "dry-run",
                "--allow-unreviewed-brief",
                "--overwrite",
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        status = json.loads((task_root / "pipeline_status.json").read_text(encoding="utf-8"))
        assert any(step["name"] == "verify_policy_ir_artifacts" and step["returncode"] == 0 for step in status["steps"])
        assert "verify_policy_ir_artifacts.py" in completed.stdout


def test_update_literature_status_script_updates_fields() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        task_root = Path(tmpdir)
        (task_root / "literature_status.md").write_text(
            "# Literature Status\n\n- Status: `not_started`\n- Review status: `unreviewed`\n- Agent context status: `missing`\n- Agent context freshness: `stale`\n- Notes: <optional>\n",
            encoding="utf-8",
        )

        run(
            [
                sys.executable,
                str(UPDATE_LITERATURE_STATUS_SCRIPT),
                str(task_root),
                "--review-status",
                "reviewed",
                "--agent-context-status",
                "ready",
                "--agent-context-freshness",
                "fresh",
                "--notes",
                "checked by proxy",
            ]
        )

        text = (task_root / "literature_status.md").read_text(encoding="utf-8")
        assert "- Review status: `reviewed`" in text
        assert "- Agent context status: `ready`" in text
        assert "- Agent context freshness: `fresh`" in text
        assert "- Notes: `checked by proxy`" in text


def test_cleanup_legacy_compat_paths_archives_old_brief_files() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        task_root = Path(tmpdir)
        (task_root / "memo_for_review.md").write_text("canonical memo\n", encoding="utf-8")
        (task_root / "literature_review_brief.md").write_text("old brief\n", encoding="utf-8")
        (task_root / "agent_brief.md").write_text("canonical brief\n", encoding="utf-8")
        (task_root / "agent_brief_v2.md").write_text("old v2 brief\n", encoding="utf-8")

        run([sys.executable, str(CLEANUP_LEGACY_COMPAT_SCRIPT), str(task_root), "--overwrite"])

        assert not (task_root / "literature_review_brief.md").exists()
        assert not (task_root / "agent_brief_v2.md").exists()
        assert (task_root / "legacy_compat" / "literature_review_brief.md").is_file()
        assert (task_root / "legacy_compat" / "agent_brief_v2.md").is_file()


def test_canonical_review_path_prefers_reviewed_memo_then_memo() -> None:
    import runpy

    with tempfile.TemporaryDirectory() as tmpdir:
        task_root = Path(tmpdir)
        ns = runpy.run_path(str(STATUS_UTILS_SCRIPT))
        canonical_review_path = ns["canonical_review_path"]

        (task_root / "literature_review_brief.md").write_text("legacy\n", encoding="utf-8")
        assert canonical_review_path(task_root).name == "literature_review_brief.md"
        (task_root / "memo_for_review.md").write_text("memo\n", encoding="utf-8")
        assert canonical_review_path(task_root).name == "memo_for_review.md"
        (task_root / "reviewed_memo_v2.md").write_text("reviewed\n", encoding="utf-8")
        assert canonical_review_path(task_root).name == "reviewed_memo_v2.md"


if __name__ == "__main__":
    test_search_plan_bootstraps_from_project_context()
    test_explicit_context_compile_respects_task_context_without_fixed_route()
    test_agent_context_compiler_accepts_agent_brief_default_output()
    test_search_plan_emits_quality_report_for_noisy_queries()
    test_search_plan_repair_hint_rewrites_query()
    test_search_plan_repair_low_quality_emits_repaired_rounds()
    test_draft_evidence_cards_skips_too_thin_candidates_by_default()
    test_draft_evidence_cards_writes_unreviewed_card_for_usable_candidate()
    test_default_pipeline_dry_run_has_expected_steps()
    test_default_pipeline_skips_agent_brief_without_reviewed_status()
    test_update_literature_status_script_updates_fields()
    test_cleanup_legacy_compat_paths_archives_old_brief_files()
    test_canonical_review_path_prefers_reviewed_memo_then_memo()
    print("project context bridge tests passed")


def test_search_plan_compacts_autoresearch_queries_for_external_apis() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        task_root = Path(tmpdir)
        (task_root / "storm").mkdir(parents=True, exist_ok=True)
        (task_root / "storm" / "question_bank.md").write_text(
            "# STORM Question Bank\n\n"
            "## Direct task questions\n\n"
            "- Which evidence is specific enough to transfer to By design training runs for a fixed 5-minute time budget wall clock excluding startup/compilation regardless of the details of your compute. The metric is val_bpb validation bits per byte lower is better and the downstream agent edits train.py?\n",
            encoding="utf-8",
        )
        (task_root / "storm" / "source_seeds.md").write_text(
            "# STORM Source Seeds\n\n"
            "| Source or term | Type | Why surfaced | Follow-up action |\n"
            "|---|---|---|---|\n"
            "| autoresearch nanoGPT fixed budget | `term` | benchmark | search |\n"
            "| meat computers in group meeting unrelated phrase | `term` | noisy readme phrase | reject |\n",
            encoding="utf-8",
        )
        (task_root / "storm" / "storm_limitations.md").write_text("# STORM Limitations\n", encoding="utf-8")
        (task_root / "storm" / "topic_framing.md").write_text(
            "# STORM Topic Framing\n\n## Task objective\n\n- Improve AutoResearch nanoGPT val_bpb under a fixed 300s budget.\n",
            encoding="utf-8",
        )
        (task_root / "storm" / "perspectives.md").write_text("# STORM Perspectives\n", encoding="utf-8")

        subprocess.run(
            [sys.executable, str(COMPILE_SEARCH_SCRIPT), str(task_root), "--overwrite"],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        search_plan = (task_root / "search_plan.md").read_text(encoding="utf-8")
        query_lines = [line for line in search_plan.splitlines() if line.startswith("- Query:")]
        assert query_lines
        for line in query_lines:
            query = line.split("`", 2)[1]
            assert len(query) <= 180
            assert "meat computers" not in query.lower()
            assert "By design training runs" not in query
        assert "autoresearch" in search_plan.lower() or "nanogpt" in search_plan.lower()
        assert "val_bpb" in search_plan or "validation" in search_plan.lower()


def test_search_plan_does_not_inject_lm_terms_for_admet_tasks() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        task_root = Path(tmpdir)
        (task_root / "storm").mkdir(parents=True, exist_ok=True)
        (task_root / "storm" / "question_bank.md").write_text(
            "# STORM Question Bank\n\n"
            "## Direct task questions\n\n"
            "- Which CPU-safe molecular-property modeling methods improve TDC ADMET public-dev endpoints under the AISB T3 evaluator?\n\n"
            "## Method questions\n\n"
            "- Which RDKit fingerprint and scikit-learn baselines are strong for small ADMET classification and regression datasets?\n",
            encoding="utf-8",
        )
        (task_root / "storm" / "source_seeds.md").write_text(
            "# STORM Source Seeds\n\n"
            "| Source or term | Type | Why surfaced | Follow-up action |\n"
            "|---|---|---|---|\n"
            "| TDC ADMET molecular property prediction | `benchmark` | target benchmark | search |\n"
            "| RDKit Morgan fingerprints scikit-learn random forest | `method` | feasible CPU route | search |\n",
            encoding="utf-8",
        )
        (task_root / "storm" / "storm_limitations.md").write_text(
            "# STORM Limitations\n\n"
            "- Small ADMET splits can overfit; validate with out-of-fold predictions and avoid hidden labels.\n",
            encoding="utf-8",
        )
        (task_root / "storm" / "topic_framing.md").write_text(
            "# STORM Topic Framing\n\n"
            "## Task objective\n\n"
            "- Improve AISB T3 public-dev TDC ADMET molecular property prediction while preserving evaluator comparability.\n",
            encoding="utf-8",
        )
        (task_root / "storm" / "perspectives.md").write_text("# STORM Perspectives\n", encoding="utf-8")

        run([sys.executable, str(COMPILE_SEARCH_SCRIPT), str(task_root), "--overwrite"])

        search_plan = (task_root / "search_plan.md").read_text(encoding="utf-8")
        lowered = search_plan.lower()
        assert "tdc" in lowered
        assert "admet" in lowered
        assert "rdkit" in lowered or "morgan" in lowered
        assert "nanogpt" not in lowered
        assert "autoresearch" not in lowered
        assert "val_bpb" not in lowered


def test_github_query_never_exceeds_github_search_limit() -> None:
    import importlib.util
    import sys

    spec = importlib.util.spec_from_file_location("run_search_plan_module", RUN_SEARCH_PLAN_SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

    long_query = (
        "idea give implementation details are likely to break under The idea: give an AI agent a small but real "
        "LLM training setup and let it experiment autonomously overnight. It modifies the code trains for 5 minutes "
        "checks if the result improved keeps or discards with AutoResearch nanoGPT validation bpb train.py optimizer architecture"
    )
    github_query = module.github_query(long_query)
    assert len(github_query) <= 256
    assert "language:Python" in github_query
    assert "meat computers" not in github_query.lower()
    assert "transformer" in github_query.lower() or "nanogpt" in github_query.lower()
