#!/usr/bin/env python3
"""Compile project context into STORM-style retrieval planning artifacts.

This is a generic bridge from local project understanding to retrieval
questions. It should not encode project-specific route choices.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


PLACEHOLDER_RE = re.compile(r"^<.*>$")
WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9_+./-]{2,}")

SECTION_ALIASES = {
    "objective": ["task objective", "objective", "goal"],
    "metric": ["benchmark and metric", "metric", "score"],
    "budget": ["budget and resources", "budget", "resources"],
    "edits": ["allowed and forbidden edits", "allowed edits", "forbidden edits"],
    "baseline": ["baseline and prior results", "baseline", "prior results"],
    "failure": ["observed failure modes", "failure modes", "errors"],
    "search": ["search implication", "search implications", "retrieval implications"],
}


def read_text(path: Path) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")


def read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}


def is_placeholder(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        stripped = value.strip()
        return not stripped or bool(PLACEHOLDER_RE.match(stripped)) or bool(re.search(r"<[^>]+>", stripped))
    if isinstance(value, (list, tuple, set)):
        return not any(not is_placeholder(item) for item in value)
    if isinstance(value, dict):
        return not any(not is_placeholder(item) for item in value.values())
    return False


def flatten(value: Any) -> list[str]:
    if is_placeholder(value):
        return []
    if isinstance(value, str):
        return [clean_text(value)]
    if isinstance(value, (list, tuple, set)):
        items: list[str] = []
        for item in value:
            items.extend(flatten(item))
        return items
    if isinstance(value, dict):
        items = []
        for key, item in value.items():
            if is_placeholder(item):
                continue
            if isinstance(item, (list, tuple, set, dict)):
                for flattened in flatten(item):
                    items.append(f"{key}: {flattened}")
            else:
                items.append(f"{key}: {clean_text(str(item))}")
        return items
    return [clean_text(str(value))]


def clean_text(value: str) -> str:
    value = re.sub(r"`([^`]+)`", r"\1", value)
    value = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", value)
    value = re.sub(r"^[\w./-]+\.(?:md|txt|py|json|log|sh):\s*", "", value, flags=re.I)
    value = re.sub(r"\s+", " ", value).strip(" -:\t")
    return value[:260]


def unique(items: list[str], limit: int | None = None) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for item in items:
        cleaned = clean_text(item)
        if is_placeholder(cleaned):
            continue
        key = cleaned.casefold()
        if key in seen:
            continue
        seen.add(key)
        output.append(cleaned)
        if limit is not None and len(output) >= limit:
            break
    return output


def parse_markdown_sections(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    current = "preamble"
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            current = stripped.lstrip("#").strip().casefold()
            sections.setdefault(current, [])
            continue
        bullet = re.match(r"^(?:[-*+]\s+|\d+[.)]\s+)(.+)$", stripped)
        if bullet:
            value = clean_text(bullet.group(1))
            if not is_placeholder(value):
                sections.setdefault(current, []).append(value)
    return sections


def section_values(sections: dict[str, list[str]], alias_key: str) -> list[str]:
    aliases = SECTION_ALIASES[alias_key]
    values: list[str] = []
    for heading, items in sections.items():
        if any(alias in heading for alias in aliases):
            values.extend(items)
    return unique(values, 12)


def first_non_placeholder(*values: Any, default: str) -> str:
    for value in values:
        flattened = flatten(value)
        if flattened:
            return flattened[0]
    return default


def context_terms(task_context: dict[str, Any], sections: dict[str, list[str]]) -> list[str]:
    fields = [
        task_context.get("task_objective"),
        task_context.get("benchmark"),
        task_context.get("metric"),
        task_context.get("task_regime"),
        task_context.get("known_baseline"),
        task_context.get("method_preferences"),
        task_context.get("resource_limits"),
        task_context.get("search_implications"),
        section_values(sections, "objective"),
        section_values(sections, "metric"),
        section_values(sections, "search"),
    ]
    text = " ".join(item for field in fields for item in flatten(field))
    stop = {
        "the",
        "and",
        "for",
        "with",
        "from",
        "that",
        "this",
        "what",
        "which",
        "under",
        "after",
        "before",
        "fill",
        "unknown",
        "not",
        "found",
        "metric",
        "budget",
        "project",
    }
    terms: list[str] = []
    for match in WORD_RE.finditer(text):
        term = match.group(0).strip(".,;:()[]{}")
        if term.casefold() in stop:
            continue
        terms.append(term)
    return unique(terms, 18)


def join_context(items: list[str], fallback: str) -> str:
    if not items:
        return fallback
    return "; ".join(items[:3])


def build_artifacts(task_root: Path) -> dict[Path, str]:
    storm_dir = task_root / "storm"
    project_context_text = read_text(task_root / "project_context.md")
    task_context = read_json(task_root / "task_context.json")
    sections = parse_markdown_sections(project_context_text)

    objective = first_non_placeholder(
        task_context.get("task_objective"),
        section_values(sections, "objective"),
        default="Improve the downstream research task under its documented metric and budget",
    )
    benchmark = first_non_placeholder(
        task_context.get("benchmark"),
        section_values(sections, "metric"),
        default="the local benchmark or evaluation protocol",
    )
    metric = first_non_placeholder(
        task_context.get("metric"),
        default="the documented endpoint metric",
    )
    budget = first_non_placeholder(
        task_context.get("budget"),
        section_values(sections, "budget"),
        default="the documented runtime, compute, token, or API budget",
    )
    regime = first_non_placeholder(
        task_context.get("task_regime"),
        default="the local task regime",
    )
    allowed = join_context(flatten(task_context.get("allowed_edits")) + section_values(sections, "edits"), "the documented allowed edit surface")
    forbidden = join_context(flatten(task_context.get("forbidden_edits")), "evaluator, data, seeds, budget, or other non-comparable surfaces if forbidden locally")
    baseline = first_non_placeholder(
        task_context.get("known_baseline"),
        section_values(sections, "baseline"),
        default="the local baseline and prior results",
    )
    prior = first_non_placeholder(
        task_context.get("prior_results"),
        section_values(sections, "baseline"),
        default="available local pilot results",
    )
    failures = unique(flatten(task_context.get("failure_modes")) + section_values(sections, "failure"), 8)
    risk_policy = first_non_placeholder(
        task_context.get("risk_policy"),
        default="avoid non-comparable changes and prefer reversible feasibility probes",
    )
    search_implications = task_context.get("search_implications") if isinstance(task_context.get("search_implications"), dict) else {}
    search_values = section_values(sections, "search")
    implementation_hints = [item for item in search_values if re.search(r"github|docs?|documentation|implementation|repository|issue|source", item, re.I)]
    method_hints = [item for item in search_values if item not in implementation_hints]
    methods = unique(flatten(search_implications.get("methods_to_search")) + method_hints, 8)
    negative = unique(flatten(search_implications.get("negative_evidence_to_search")) + failures, 8)
    implementation = unique(flatten(search_implications.get("implementation_sources_to_search")) + implementation_hints, 8)
    exclusions = unique(flatten(search_implications.get("exclusion_boundaries")) + [forbidden], 8)
    terms = context_terms(task_context, sections)

    method_focus = join_context(methods, "method families that can improve the task without violating local constraints")
    failure_focus = join_context(negative, "known failure modes, negative evidence, and transfer risks")
    implementation_focus = join_context(implementation, "implementation reports, project documentation, and reproducible code examples")
    core_term_lines = "\n".join(f"- {term}" for term in terms[:10]) if terms else "- local benchmark\n- endpoint metric\n- resource budget"
    exclusion_lines = "\n".join(f"- {item}" for item in exclusions[:6]) if exclusions else f"- {forbidden}"

    topic_framing = f"""# STORM Topic Framing

Generated from `project_context.md` and `task_context.json`. Review before retrieval.

## Task objective

- {objective}

## Decision to support

- Which evidence-grounded route families should a downstream agent try first for `{benchmark}` under `{metric}` and `{budget}`?

## Core terms

{core_term_lines}

## Synonyms and adjacent terms

- benchmark protocol: {benchmark}
- metric target: {metric}
- task regime: {regime}
- editable surface: {allowed}
- baseline context: {baseline}

## Exclusion boundaries

{exclusion_lines}

## Initial uncertainty

- Which literature-backed methods transfer to this exact metric, budget, and allowed edit surface?
- Which routes are plausible in papers but risky or non-comparable in this project?
"""

    perspectives = f"""# STORM Perspectives

## Benchmark perspective

- What does prior work report for tasks comparable to {benchmark}, and how are results made comparable under {metric}?

## Baseline-family perspective

- Which baseline families or reference implementations should be considered when interpreting {baseline}?

## Method-family perspective

- Which {method_focus} have evidence for improving {metric} in {regime}?

## Implementation feasibility perspective

- Which implementation reports, GitHub examples, or documentation explain whether these methods fit {allowed} and {budget}?

## Failure / limitation perspective

- What evidence warns against routes affected by {failure_focus}?

## Recency / frontier perspective

- What recent work changes the route ranking for {benchmark} or {method_focus}?
"""

    question_bank = f"""# STORM Question Bank

## Direct task questions

- Which methods directly target {objective} under {metric} and {budget}?
- Which evidence is specific enough to transfer to {benchmark} rather than only a broader related setting?

## Benchmark and dataset questions

- How do comparable studies define the benchmark protocol, data regime, metric direction, and non-comparable outputs for {benchmark}?
- Which evaluation details must remain fixed to keep results comparable under {metric}?

## Baseline questions

- Which baselines or reference implementations are necessary to interpret {baseline}?
- Which prior local result or pilot observation should override a generic literature recommendation: {prior}?

## Method questions

- Which route families are supported by evidence for {method_focus}?
- Which route families are feasible within the allowed edit surface: {allowed}?
- Which route families require only local scalar tuning, and which require macro mechanism changes?

## Implementation and non-paper questions

- Which GitHub repositories, official docs, issue discussions, or implementation notes explain how to apply {implementation_focus}?
- Which implementation details are likely to break under {budget} or the local dependency/resource limits?

## Contradiction and failure questions

- Which papers, docs, issues, or reports show failures, regressions, or weak transfer for {failure_focus}?
- Which recommendations would become invalid if {forbidden} are modified?

## Recency questions

- What recent papers, code releases, or benchmark reports would change the route priority for {benchmark}?
- Are there newer negative results or implementation caveats that supersede older method recommendations?
"""

    seed_terms = unique(
        terms
        + flatten(task_context.get("benchmark"))
        + flatten(task_context.get("metric"))
        + methods
        + implementation,
        14,
    )
    if not seed_terms:
        seed_terms = ["benchmark protocol", "endpoint metric", "method implementation", "negative evidence"]
    source_rows = [
        "| Source or term | Type | Why surfaced | Follow-up action |",
        "|---|---|---|---|",
    ]
    for term in seed_terms:
        source_type = "web" if re.search(r"github|docs|issue|implementation|repository", term, re.I) else "term"
        source_rows.append(
            f"| {term} | `{source_type}` | Derived from project context | Search scholarly, documentation, GitHub, and local-artifact sources |"
        )

    limitations = unique(
        failures
        + exclusions
        + [
            f"Evidence may not transfer to {benchmark} under {metric}.",
            f"Routes may violate allowed edit surface: {allowed}.",
            f"Resource constraints may invalidate methods under {budget}.",
            risk_policy,
        ],
        10,
    )
    storm_limitations = "# STORM Limitations\n\n## Source bias risks\n\n"
    storm_limitations += "\n".join(f"- {item}" for item in limitations[:4])
    storm_limitations += "\n\n## Missing viewpoints\n\n"
    storm_limitations += f"- Implementation feasibility evidence for {allowed}\n- Negative or failed-transfer evidence for {failure_focus}\n"
    storm_limitations += "\n## Unverified claims\n\n"
    storm_limitations += f"- Route priority for {method_focus} is unverified until retained evidence cards support it.\n"
    storm_limitations += "\n## Required follow-up searches\n\n"
    storm_limitations += f"- Search negative evidence for {failure_focus}\n- Search implementation evidence for {implementation_focus}\n"

    question_tree = f"""# STORM Question Tree

Generated from local project context. Treat branches as retrieval hypotheses, not evidence claims.

## route

- Decision question: Which route family should be tried first for {objective}?
- Branches:
  - evidence-supported macro mechanism route
  - implementation-feasible baseline or training route
  - low-risk scalar tuning route

## benchmark

- Decision question: What benchmark, metric, and budget constraints determine comparability?
- Branches:
  - {benchmark}
  - {metric}
  - {budget}

## implementation_feasibility

- Decision question: Which route families fit {allowed} without touching {forbidden}?
- Branches:
  - project documentation and GitHub implementation evidence
  - local resource and dependency constraints

## failure_mode

- Decision question: What evidence should demote or block a route?
- Branches:
  - {failure_focus}
  - non-comparable edits
  - resource failure

## claim_boundary

- Decision question: What can the final memo claim before downstream experiments run?
- Branches:
  - evidence supports route priority
  - endpoint improvement requires comparable local evaluation
"""

    return {
        storm_dir / "topic_framing.md": topic_framing,
        storm_dir / "perspectives.md": perspectives,
        storm_dir / "question_bank.md": question_bank,
        storm_dir / "question_tree.md": question_tree,
        storm_dir / "source_seeds.md": "# STORM Source Seeds\n\nThese are unverified seeds, not retained evidence.\n\n" + "\n".join(source_rows) + "\n",
        storm_dir / "storm_limitations.md": storm_limitations,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Compile project context into STORM retrieval artifacts.")
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    task_root = args.task_root.expanduser().resolve()
    outputs = build_artifacts(task_root)
    for path, content in outputs.items():
        if path.exists() and not args.overwrite:
            print(f"Skipped existing file: {path}")
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        print(f"Wrote: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
