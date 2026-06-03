#!/usr/bin/env python3
"""Write an offline dataset suite plan for improving and evaluating EGAB."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


SUITE_VERSION = "egab.dataset_suite.v1"


DATASETS: list[dict[str, Any]] = [
    {
        "dataset_id": "internal_traces",
        "name": "Internal EGAB artifact traces",
        "role": "project_native_trace",
        "priority": 1,
        "improves": [
            "task-context extraction",
            "evidence-to-memo alignment",
            "memo-to-brief compilation",
            "failure-mode regression tests",
        ],
        "signal": "Whether generated briefs preserve project constraints and route evidence from real EGAB runs.",
        "integration_action": "Curate existing memo, reviewed memo, agent brief, evidence registry, coverage, and proxy-review artifacts into local JSONL examples.",
        "risk": "Small and project-specific; use it for regression and preference calibration, not broad generalization claims.",
    },
    {
        "dataset_id": "qasper",
        "name": "QASPER",
        "role": "evidence_grounded_qa",
        "priority": 2,
        "improves": [
            "paper-grounded question answering",
            "evidence span selection",
            "answer abstention when evidence is missing",
        ],
        "signal": "Whether retrieved paper evidence supports a specific answer rather than a generic summary.",
        "integration_action": "Map questions to EGAB search questions and require cited evidence snippets in the memo draft.",
        "risk": "QA format is narrower than route planning; do not treat QA accuracy as endpoint-improvement evidence.",
    },
    {
        "dataset_id": "scitldr",
        "name": "SciTLDR",
        "role": "scientific_compression",
        "priority": 3,
        "improves": [
            "short evidence summaries",
            "memo compression",
            "brief concision",
        ],
        "signal": "Whether long scientific abstracts can be compressed into faithful one-sentence task-linked evidence cards.",
        "integration_action": "Use paper abstracts and TLDRs to test evidence-card summary length, faithfulness, and missing-claim control.",
        "risk": "Compression alone can reward fluent but non-actionable summaries; pair with route-relevance checks.",
    },
    {
        "dataset_id": "litqa2",
        "name": "LAB-Bench / LitQA2",
        "role": "literature_qa",
        "priority": 4,
        "improves": [
            "multi-paper retrieval",
            "scientific fact verification",
            "answer grounding",
        ],
        "signal": "Whether literature retrieval finds enough evidence to answer difficult scientific questions.",
        "integration_action": "Use it as a retrieval-and-grounding stress test before downstream agent experiments.",
        "risk": "Question answering is not the same as producing route priors; report it as a support metric only.",
    },
    {
        "dataset_id": "autoresearchbench",
        "name": "AutoResearchBench",
        "role": "deep_research_process",
        "priority": 5,
        "improves": [
            "multi-step literature discovery",
            "search plan adaptation",
            "source triangulation",
        ],
        "signal": "Whether the system can sustain a deep-research loop across search, evidence selection, and synthesis.",
        "integration_action": "Adapt tasks into EGAB bootstrap cases that produce search logs, evidence cards, and agent briefs.",
        "risk": "External benchmark may require nontrivial adapter work and metric normalization.",
    },
    {
        "dataset_id": "autosdt5k",
        "name": "AutoSDT-5K",
        "role": "software_discovery",
        "priority": 6,
        "improves": [
            "GitHub and non-paper source discovery",
            "repository evidence extraction",
            "implementation-feasibility notes",
        ],
        "signal": "Whether retrieved code and documentation sources are relevant to a task and usable by a downstream agent.",
        "integration_action": "Use repository tasks to test non-paper retrieval, selected-source archiving, and feasibility constraints.",
        "risk": "Software-discovery success may not transfer to scholarly evidence quality without separate paper checks.",
    },
    {
        "dataset_id": "autosota_transfer",
        "name": "AutoSOTA transfer tasks",
        "role": "downstream_transfer",
        "priority": 7,
        "improves": [
            "brief usefulness for autonomous optimization",
            "route-prior quality",
            "end-to-end benchmark transfer",
        ],
        "signal": "Whether an EGAB brief improves a downstream autonomous optimization score under equal budget.",
        "integration_action": "Keep ProteinBinding, TreeHFD, BinaryClassEval, and related tasks as final transfer evaluations after upstream suite gates pass.",
        "risk": "Expensive and noisy; use only after retrieval and brief-quality failures are controlled by cheaper datasets.",
    },
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    return parser.parse_args()


def write_markdown(path: Path, suite: dict[str, Any]) -> None:
    lines = [
        "# EGAB Dataset Suite",
        "",
        "This suite is for project improvement and evaluation planning, not manuscript drafting.",
        "",
        "| priority | dataset | role | integration action | risk |",
        "|---:|---|---|---|---|",
    ]
    for card in sorted(suite["datasets"], key=lambda item: item["priority"]):
        lines.append(
            "| {priority} | {dataset} | {role} | {action} | {risk} |".format(
                priority=card["priority"],
                dataset=card["dataset_id"],
                role=card["role"],
                action=card["integration_action"],
                risk=card["risk"],
            )
        )
    lines.extend(
        [
            "",
            "## Recommended Order",
            "",
            "1. Curate internal traces for project-native regression tests.",
            "2. Add QASPER, SciTLDR, and LitQA2 as cheap retrieval and synthesis gates.",
            "3. Add AutoResearchBench and AutoSDT-5K adapters for deep research and software-source stress tests.",
            "4. Use AutoSOTA tasks only as final downstream transfer checks.",
        ]
    )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    args = parse_args()
    output_dir = args.output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    suite = {
        "contract_version": SUITE_VERSION,
        "status": "ok",
        "objective": "Use datasets to improve and evaluate EGAB retrieval, evidence synthesis, memo review, brief compilation, and downstream transfer.",
        "datasets": DATASETS,
    }
    suite_json = output_dir / "dataset_suite.json"
    suite_md = output_dir / "dataset_suite.md"
    suite_json.write_text(json.dumps(suite, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_markdown(suite_md, suite)
    print(
        json.dumps(
            {
                "status": "ok",
                "dataset_suite_json": str(suite_json),
                "dataset_suite_md": str(suite_md),
                "dataset_count": len(DATASETS),
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
