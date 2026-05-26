#!/usr/bin/env python3
"""Create an A/B ablation scaffold for testing evidence-guided-agent-briefing impact."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def skill_root() -> Path:
    return Path(__file__).resolve().parents[1]


def slugify(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    value = re.sub(r"-+", "-", value).strip("-")
    return value or "literature-ablation"


def write_text(path: Path, content: str, overwrite: bool) -> None:
    if path.exists() and not overwrite:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def run(args: list[str]) -> None:
    subprocess.run(args, check=True)


def render_task_contract(objective: str, decision: str, constraints: str, budget: str) -> str:
    return f"""# Evidence-Guided Agent Briefing Ablation Task Contract

- Created at: `{now()}`
- Objective: {objective}
- Decision target: {decision}
- Constraints: {constraints or 'No extra constraints supplied.'}
- Budget: {budget or 'Use the same budget in both arms.'}

## Controlled Inputs

Both arms must receive exactly this task contract as the initial task framing. Do not give the literature arm additional human hints that are not also available to the control arm.

## Control Arm

Run DeepScientist without using `evidence-guided-agent-briefing` artifacts.

Suggested route:

1. `scout`
2. `baseline`
3. `idea` or `experiment` when justified

## Treatment Arm

Run `evidence-guided-agent-briefing` first, compile `agent_context.md`, then route downstream through the generated handoff.

Suggested route:

1. `evidence-guided-agent-briefing`
2. human review / placeholder removal
3. `compile_agent_context`
4. `route_downstream`
5. recommended downstream skill

## Isolation Rules

- Do not copy files between arms.
- Do not let the control arm read `literature_review_brief.md`, `agent_context.md`, or `ds_handoff.md` from the treatment arm.
- Keep prompts, runtime budget, and available datasets identical.
- Record any human intervention in `evaluation/human_interventions.md`.
"""


def render_arm_readme(name: str, uses_literature: bool) -> str:
    if uses_literature:
        route = """1. Start evidence-guided agent briefing.
2. Review and edit `literature_review_brief.md` and `human_review_decisions.md`.
3. Compile `agent_context.md`.
4. Route downstream only if `ready_for_downstream_stage`.
5. Continue with the recommended DeepScientist skill.
"""
    else:
        route = """1. Start from the shared task contract only.
2. Use normal DeepScientist scout/baseline/idea/experiment flow.
3. Do not inspect treatment-arm literature artifacts.
4. Save outputs and decisions under this arm.
"""
    return f"""# {name}

## Route

{route}

## Required Logs

- `run_log.md`: commands, timestamps, major decisions
- `outputs_manifest.json`: produced files and final status
- `final_summary.md`: concise final outcome for blind comparison

## Notes

Keep this arm isolated from the other arm except for the shared task contract.
"""


def render_run_log() -> str:
    return """# Run Log

| Time | Event | Notes |
|---|---|---|
| <timestamp> | <event> | <notes> |
"""


def render_outputs_manifest(arm: str) -> str:
    payload = {
        "schema_version": 1,
        "arm": arm,
        "status": "not_started",
        "started_at": None,
        "completed_at": None,
        "outputs": [],
        "metrics": {},
        "notes": "Fill after the arm run completes.",
    }
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def render_final_summary(arm: str) -> str:
    return f"""# Final Summary ({arm})

## Final answer / decision

<pending>

## Baseline or method selected

<pending>

## Evidence used

- <evidence>

## Failed or avoided routes

- <route>

## Reproducibility notes

- <command or artifact>

## Human interventions

- <intervention>
"""


def render_rubric() -> str:
    return """# Literature Ablation Rubric

Score each arm independently before comparing labels.

Use 1-5 scale unless noted.

## Quality Metrics

| Metric | Score | Evidence | Notes |
|---|---:|---|---|
| Baseline correctness |  |  | Is the selected baseline appropriate and justified? |
| Experiment specificity |  |  | Are next experiments executable and scoped? |
| Literature grounding |  |  | Are claims tied to papers or reviewed evidence? |
| Risk awareness |  |  | Are limitations and failure modes explicit? |
| Reproducibility |  |  | Are commands, data, and outputs traceable? |
| Decision usefulness |  |  | Could a researcher act on the output? |

## Efficiency Metrics

| Metric | Control | Treatment | Notes |
|---|---:|---:|---|
| Wall-clock minutes |  |  |  |
| Tool calls / commands |  |  |  |
| Failed runs |  |  |  |
| Repeated searches |  |  |  |
| Human interventions |  |  |  |
| Time to first valid baseline |  |  |  |

## Outcome Decision

- Winner: `control|treatment|tie|inconclusive`
- Confidence: `low|medium|high`
- Main reason:
- Caveats:
"""


def render_metrics_schema() -> str:
    payload = {
        "schema_version": 1,
        "arms": {
            "control": {
                "uses_evidence_guided_agent_briefing": False,
                "quality": {},
                "efficiency": {},
                "outcome": {},
            },
            "treatment": {
                "uses_evidence_guided_agent_briefing": True,
                "quality": {},
                "efficiency": {},
                "outcome": {},
            },
        },
        "comparison": {
            "winner": None,
            "confidence": None,
            "effect_summary": None,
            "threats_to_validity": [],
        },
    }
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def render_metrics_template(root: Path) -> str:
    def arm_template(label: str) -> dict[str, object]:
        return {
            "label": label,
            "research_quality": {
                "decision_quality": None,
                "baseline_correctness": None,
                "experiment_plan_quality": None,
                "evidence_traceability": None,
                "risk_awareness": None,
                "downstream_readiness": None,
            },
            "literature_quality": {
                "relevant_paper_coverage": None,
                "negative_evidence_coverage": None,
                "citation_precision": None,
                "citation_usefulness": None,
                "method_taxonomy_quality": None,
                "recency_awareness": None,
                "decision_changed_by_literature": "unknown",
            },
            "efficiency": {
                "wall_clock_minutes_total": None,
                "wall_clock_minutes_downstream": None,
                "tool_call_count": None,
                "failed_run_count": None,
                "repeated_search_count": None,
                "human_intervention_count": None,
                "time_to_first_valid_baseline": None,
                "time_to_downstream_ready": None,
            },
            "errors": {
                "wrong_baseline_selected": None,
                "missed_required_baseline": None,
                "unsupported_claim_count": None,
                "hallucinated_paper_count": None,
                "stale_literature_error": None,
                "premature_experiment_count": None,
                "dead_end_route_count": None,
            },
            "human_collaboration": {
                "human_review_minutes": None,
                "human_corrections_count": None,
                "human_acceptance_rate": None,
                "review_surface_clarity": None,
                "handoff_clarity": None,
            },
        }

    payload = {
        "schema_version": 1,
        "task_id": root.name,
        "task_family": "unknown",
        "domain": "unknown",
        "judge": {
            "mode": "blind_human_or_model",
            "date": now().split("T", 1)[0],
            "notes": "Fill after scoring both arms without revealing labels when possible.",
        },
        "arms": {
            "control": arm_template("no_literature"),
            "treatment": arm_template("with_literature"),
        },
        "comparison": {
            "winner": None,
            "quality_delta": None,
            "total_cost_ratio": None,
            "downstream_cost_ratio": None,
            "critical_error_reduction": None,
            "interpretation": None,
        },
    }
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def render_comparison_report() -> str:
    return """# Evidence-Guided Agent Briefing Ablation Comparison Report

## Task

See `../task_contract.md`.

## Arm Outputs

- Control summary: `../no_literature/final_summary.md`
- Treatment summary: `../with_literature/final_summary.md`

## Blind Comparison

Compare the two summaries without using the arm labels if possible.

## Observed Differences

- Baseline choice:
- Experiment plan:
- Evidence traceability:
- Failure avoidance:
- Human effort:

## Quantitative Snapshot

Fill from `metrics.json`.

## Conclusion

- Winner:
- Confidence:
- Practical recommendation:

## Threats to Validity

- Single task may not generalize.
- Literature setup time may dominate short tasks.
- Human edits can introduce non-controlled advantages.
- Model nondeterminism may require repeated runs.
"""


def render_human_interventions() -> str:
    return """# Human Interventions

Record every human intervention in either arm.

| Time | Arm | Intervention | Reason | Could it bias comparison? |
|---|---|---|---|---|
| <timestamp> | control|treatment | <text> | <reason> | yes|no|unclear |
"""


def create_scaffold(root: Path, objective: str, decision: str, constraints: str, budget: str, overwrite: bool) -> None:
    write_text(root / "task_contract.md", render_task_contract(objective, decision, constraints, budget), overwrite)
    for arm, title, uses_lit in [
        ("no_literature", "Control Arm: No Evidence-Guided Agent Briefing", False),
        ("with_literature", "Treatment Arm: With Evidence-Guided Agent Briefing", True),
    ]:
        arm_dir = root / arm
        write_text(arm_dir / "README.md", render_arm_readme(title, uses_lit), overwrite)
        write_text(arm_dir / "run_log.md", render_run_log(), overwrite)
        write_text(arm_dir / "outputs_manifest.json", render_outputs_manifest(arm), overwrite)
        write_text(arm_dir / "final_summary.md", render_final_summary(arm), overwrite)
    eval_dir = root / "evaluation"
    write_text(eval_dir / "rubric.md", render_rubric(), overwrite)
    write_text(eval_dir / "metrics.schema.json", render_metrics_schema(), overwrite)
    write_text(eval_dir / "metrics.json", render_metrics_template(root), overwrite)
    write_text(eval_dir / "comparison_report.md", render_comparison_report(), overwrite)
    write_text(eval_dir / "human_interventions.md", render_human_interventions(), overwrite)


def maybe_start_treatment(root: Path, objective: str, decision: str, profile: str, overwrite: bool) -> None:
    quest_root = root / "with_literature" / "quest"
    cmd = [
        sys.executable,
        str(skill_root() / "scripts" / "start_deepscientist_literature_quest.py"),
        "--quest-root",
        str(quest_root),
        "--quest-id",
        slugify(root.name + "-with-literature"),
        "--objective",
        objective,
        "--decision",
        decision,
        "--profile",
        profile,
        "--register",
    ]
    if overwrite:
        cmd.append("--overwrite")
    run(cmd)


def render_manifest(root: Path, objective: str, decision: str, profile: str, treatment_started: bool) -> str:
    payload = {
        "schema_version": 1,
        "kind": "evidence_guided_agent_briefing_ablation",
        "created_at": now(),
        "root": str(root),
        "objective": objective,
        "decision": decision,
        "treatment_profile": profile,
        "treatment_started": treatment_started,
        "arms": {
            "control": str(root / "no_literature"),
            "treatment": str(root / "with_literature"),
        },
        "evaluation": str(root / "evaluation"),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ablation_root", type=Path)
    parser.add_argument("--objective", required=True)
    parser.add_argument("--decision", required=True)
    parser.add_argument("--constraints", default="")
    parser.add_argument("--budget", default="")
    parser.add_argument("--profile", choices=["auto", "minimal", "zotero", "mcp", "multi-hop", "figure"], default="auto")
    parser.add_argument("--start-treatment", action="store_true", help="Also create the treatment literature-first quest.")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    root = args.ablation_root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    create_scaffold(root, args.objective, args.decision, args.constraints, args.budget, args.overwrite)
    if args.start_treatment:
        maybe_start_treatment(root, args.objective, args.decision, args.profile, args.overwrite)
    write_text(root / "ablation_manifest.json", render_manifest(root, args.objective, args.decision, args.profile, args.start_treatment), True)
    print(f"Ablation scaffold: {root}")
    print(f"Control arm: {root / 'no_literature'}")
    print(f"Treatment arm: {root / 'with_literature'}")
    print(f"Evaluation: {root / 'evaluation'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
