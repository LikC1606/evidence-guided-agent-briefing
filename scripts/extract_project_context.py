#!/usr/bin/env python3
"""Create project-context artifacts from local files for evidence-guided briefing.

This script does not infer final method choices. It extracts local constraints
and writes a human-editable `project_context.md` plus machine-readable
`task_context.json` scaffold for retrieval and memo synthesis.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


DEFAULT_PATTERNS = [
    "README*",
    "readme*",
    "program.md",
    "TASK*.md",
    "task*.md",
    "benchmark*.md",
    "train.py",
    "run*.sh",
    "results*.json",
    "metrics*.json",
    "*.log",
]


def iter_candidate_files(project_root: Path, extra: list[Path], max_files: int) -> list[Path]:
    seen: set[Path] = set()
    files: list[Path] = []
    for path in extra:
        resolved = path.expanduser().resolve()
        if resolved.is_file() and resolved not in seen:
            files.append(resolved)
            seen.add(resolved)
    for pattern in DEFAULT_PATTERNS:
        for path in sorted(project_root.glob(pattern)):
            if not path.is_file():
                continue
            resolved = path.resolve()
            if resolved in seen:
                continue
            files.append(resolved)
            seen.add(resolved)
            if len(files) >= max_files:
                return files
    return files[:max_files]


def read_excerpt(path: Path, max_chars: int) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text[:max_chars]


def find_lines(text: str, patterns: list[str], limit: int = 8) -> list[str]:
    hits: list[str] = []
    for line in text.splitlines():
        lowered = line.lower()
        if any(pattern in lowered for pattern in patterns):
            clean = line.strip()
            if clean and clean not in hits:
                hits.append(clean[:240])
            if len(hits) >= limit:
                break
    return hits


def clean_text(value: str) -> str:
    value = re.sub(r"`([^`]+)`", r"\1", value)
    value = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", value)
    value = re.sub(r"\s+", " ", value).strip(" -:\t")
    return value[:260]


def is_placeholder(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        stripped = value.strip()
        return not stripped or bool(re.fullmatch(r"<[^>]+>", stripped)) or bool(re.search(r"<[^>]+>", stripped))
    if isinstance(value, (list, tuple, set)):
        return not any(not is_placeholder(item) for item in value)
    if isinstance(value, dict):
        return not any(not is_placeholder(item) for item in value.values())
    return False


def unique(items: list[str], limit: int | None = None) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for item in items:
        cleaned = clean_text(str(item))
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


def first_match_from_summaries(summaries: list[dict[str, Any]], needles: list[str], prefer_paths: list[str] | None = None) -> str:
    prefer_paths = prefer_paths or []
    ordered = sorted(summaries, key=lambda item: (0 if any(item["path"].endswith(path) for path in prefer_paths) else 1, item["path"]))
    for item in ordered:
        for key in ["objective_hints", "metric_hints", "budget_hints", "edit_surface_hints", "failure_hints", "search_hints"]:
            for hit in item[key]:
                lowered = hit.lower()
                if all(needle in lowered for needle in needles):
                    return hit
    return ""


def extract_program_value(summaries: list[dict[str, Any]], filename: str, needles: list[str]) -> str:
    for item in summaries:
        if not item["path"].endswith(filename):
            continue
        for key in ["objective_hints", "metric_hints", "budget_hints", "edit_surface_hints", "failure_hints", "search_hints"]:
            for hit in item[key]:
                lowered = hit.lower()
                if all(needle in lowered for needle in needles):
                    return hit
    return ""


def strip_field_prefix(value: str) -> str:
    value = clean_text(value)
    value = re.sub(r"^[A-Za-z0-9_.-]+\.(?:md|txt|py|json|log|sh):\s*", "", value)
    value = re.sub(
        r"^(task|objective|goal|metric|score|budget|allowed edits?|forbidden edits?|known baseline|baseline|prior results?|failure modes?|failure mode|implementation sources? to search)\s*:\s*",
        "",
        value,
        flags=re.I,
    )
    return clean_text(value)


def line_field_name(value: str) -> str:
    cleaned = clean_text(value)
    match = re.match(r"^([A-Za-z][A-Za-z ]{1,40})\s*:", cleaned)
    return match.group(1).strip().lower() if match else ""


def first_hint(hints: list[str], fallback: str, patterns: list[str] | None = None) -> str:
    candidates = hints
    if patterns:
        candidates = [hint for hint in hints if any(re.search(pattern, hint, re.I) for pattern in patterns)]
    for hint in candidates:
        value = strip_field_prefix(hint)
        if value and not is_placeholder(value):
            return value
    return fallback


def split_hint_list(hints: list[str], fallback: list[str]) -> list[str]:
    values: list[str] = []
    for hint in hints:
        cleaned = strip_field_prefix(hint)
        cleaned = re.sub(r"\band\b", ",", cleaned, flags=re.I)
        for part in re.split(r"[,;]", cleaned):
            item = clean_text(part)
            if item and not is_placeholder(item):
                values.append(item)
    return unique(values, 12) or fallback


def allowed_edit_hints(edit_hints: list[str]) -> list[str]:
    return [
        hint
        for hint in edit_hints
        if line_field_name(hint) in {"allowed edit", "allowed edits", "allowed and forbidden edits"}
        or re.search(r"\b(allowed|may modify|can modify|edit surface|editable)\b", hint, re.I)
    ]


def forbidden_edit_hints(edit_hints: list[str]) -> list[str]:
    return [
        hint
        for hint in edit_hints
        if line_field_name(hint) in {"forbidden edit", "forbidden edits"}
        or re.search(r"\b(forbidden|do not|must not|unchanged|without changing|cannot modify)\b", hint, re.I)
    ]


def infer_metric(metric_hints: list[str]) -> str:
    metric = first_hint(metric_hints, "documented endpoint metric", [r"\bmetric\b", r"val_bpb", r"validation", r"loss", r"accuracy", r"auc", r"rmse"])
    lower_source = " ".join(metric_hints).lower()
    if "val_bpb" in lower_source and "val_bpb" not in metric:
        metric = "val_bpb, lower is better"
    if any(term in lower_source for term in ["lower is better", "minimize", "lowest", "loss", "rmse", "bpb"]) and "lower is better" not in metric.lower():
        metric = f"{metric}, lower is better"
    if any(term in lower_source for term in ["higher is better", "maximize", "accuracy", "auc", "f1"]) and "higher is better" not in metric.lower() and "lower is better" not in metric.lower():
        metric = f"{metric}, higher is better"
    return metric


def infer_budget(budget_hints: list[str]) -> str:
    budget = first_hint(budget_hints, "documented runtime, compute, token, or API budget", [r"budget", r"timeout", r"wall[- ]clock", r"\bgpu\b", r"\d+\s*(s|min|minutes?)"])
    lower = " ".join(budget_hints).lower()
    if budget != "documented runtime, compute, token, or API budget" and "budget" not in budget.lower():
        if any(term in lower for term in ["wall-clock", "wall clock", "timeout", "fixed", "candidate"]):
            budget = f"fixed budget: {budget}"
    return budget


def infer_task_regime(objective: str, metric: str, budget: str, summaries: list[dict[str, Any]]) -> str:
    text = " ".join(
        [objective, metric, budget]
        + [hint for item in summaries for key in ["objective_hints", "metric_hints", "budget_hints", "edit_surface_hints"] for hint in item[key]]
    ).lower()
    if any(term in text for term in ["train.py", "train", "training", "transformer", "nanogpt", "gpt"]) and any(term in text for term in ["fixed", "wall-clock", "wall clock", "timeout", "5-minute", "300s"]):
        return "short fixed-budget train-from-scratch model and training-recipe optimization"
    if any(term in text for term in ["api", "token", "llm"]):
        return "fixed-budget LLM or API-based optimization"
    if any(term in text for term in ["supervised", "classification", "f1", "accuracy", "auc"]):
        return "supervised learning under a fixed evaluation protocol"
    return "local task regime inferred from inspected project artifacts"


def infer_benchmark(project_root: Path, objective: str, metric: str, budget: str) -> str:
    text = " ".join([project_root.name, objective, metric, budget]).lower()
    if "autoresearch" in text and ("nanogpt" in text or "val_bpb" in text):
        return "AutoResearch nanoGPT fixed-budget benchmark"
    if any(term in text for term in ["train", "training", "transformer", "gpt", "nanogpt"]):
        return "fixed-budget training benchmark"
    return f"local benchmark or evaluation protocol for {project_root.name}"


def infer_methods(objective_hints: list[str], metric_hints: list[str], edit_hints: list[str], failure_hints: list[str]) -> list[str]:
    text = " ".join(objective_hints + metric_hints + edit_hints + failure_hints).lower()
    methods: list[str] = []
    if any(term in text for term in ["architecture", "model", "transformer", "depth", "width", "attention"]):
        methods.append("architecture and attention/head-geometry mechanisms")
    if any(term in text for term in ["optimizer", "adam", "schedule", "learning", "lr", "training"]):
        methods.append("optimizer and learning-rate schedule")
    if any(term in text for term in ["batch", "throughput", "wall-clock", "wall clock", "timeout", "gpu"]):
        methods.append("batch/update-frequency and throughput-safe training changes")
    if any(term in text for term in ["regularization", "overfit", "validation"]):
        methods.append("regularization and validation-stable training methods")
    return unique(methods, 8) or ["task-fit method families from scholarly, documentation, GitHub, and local-artifact evidence"]


def summarize_file(project_root: Path, path: Path, max_chars: int) -> dict[str, Any]:
    text = read_excerpt(path, max_chars)
    rel = path.relative_to(project_root) if path.is_relative_to(project_root) else path
    return {
        "path": str(rel),
        "size_bytes": path.stat().st_size,
        "objective_hints": find_lines(text, ["objective", "task", "goal", "optimize", "improve", "score"]),
        "metric_hints": find_lines(text, ["metric", "score", "accuracy", "loss", "auc", "rmse", "bpb", "validation"]),
        "budget_hints": find_lines(text, ["budget", "timeout", "time", "gpu", "round", "seed", "token"]),
        "edit_surface_hints": find_lines(text, ["allowed", "forbidden", "modify", "edit", "do not", "only"]),
        "failure_hints": find_lines(text, ["error", "fail", "oom", "invalid", "crash", "regress", "worse"]),
        "search_hints": find_lines(text, ["search", "github", "docs", "documentation", "implementation", "repository", "issue", "source"]),
    }


def render_markdown(project_root: Path, summaries: list[dict[str, Any]]) -> str:
    objective_hints = [hint for item in summaries for hint in item["objective_hints"]]
    objective_line = objective_hints[0] if objective_hints else "<fill from inspected artifacts and user goal>"
    lines = [
        "# Project Context",
        "",
        "This file is generated from local artifacts and should be reviewed before retrieval.",
        "It records project facts and uncertainties; it is not a fixed method policy.",
        "",
        "## Task objective",
        "",
        f"- {objective_line}",
        "",
        "## Local artifacts inspected",
        "",
    ]
    for item in summaries:
        lines.append(f"- `{item['path']}` ({item['size_bytes']} bytes)")
    sections = [
        ("Benchmark and metric", "metric_hints"),
        ("Budget and resources", "budget_hints"),
        ("Allowed and forbidden edits", "edit_surface_hints"),
        ("Baseline and prior results", "objective_hints"),
        ("Observed failure modes", "failure_hints"),
        ("Search implication hints", "search_hints"),
    ]
    for title, key in sections:
        lines.extend(["", f"## {title}", ""])
        any_hit = False
        for item in summaries:
            for hit in item[key]:
                any_hit = True
                lines.append(f"- `{item['path']}`: {hit}")
        if not any_hit:
            lines.append("- <not found; fill manually or from user context>")
    lines.extend(
        [
            "",
            "## Search implications",
            "",
            "- Methods to search for: <derive from task objective and failure modes>",
            "- Negative evidence to search for: <derive from mismatch/resource risks>",
            "- Implementation or documentation sources to search for: <libraries, official docs, repos>",
            "- Exclusion boundaries: <what should not be searched or recommended>",
            "",
            "## Review questions",
            "",
            "- Which local constraints are uncertain or need human correction?",
            "- Which prior failures should shape retrieval queries?",
            "- Which methods require implementation-feasibility evidence before being recommended?",
        ]
    )
    return "\n".join(lines) + "\n"


def render_task_context(project_root: Path, summaries: list[dict[str, Any]]) -> dict[str, Any]:
    objective_hints = [hint for item in summaries for hint in item["objective_hints"]]
    metric_hints = [hint for item in summaries for hint in item["metric_hints"]]
    budget_hints = [hint for item in summaries for hint in item["budget_hints"]]
    edit_hints = [hint for item in summaries for hint in item["edit_surface_hints"]]
    failure_hints = [hint for item in summaries for hint in item["failure_hints"]]
    search_hints = [hint for item in summaries for hint in item["search_hints"]]

    objective = first_hint(objective_hints, "Improve the downstream task under the documented metric and budget", [r"task", r"objective", r"goal", r"improve", r"optimize"])
    metric = infer_metric(metric_hints)
    budget = infer_budget(budget_hints)
    benchmark = infer_benchmark(project_root, objective, metric, budget)
    task_regime = infer_task_regime(objective, metric, budget, summaries)
    allowed_edits = split_hint_list(allowed_edit_hints(edit_hints), ["documented allowed edit surface from project artifacts"])
    forbidden_edits = split_hint_list(forbidden_edit_hints(edit_hints), ["evaluator", "data", "seed", "budget", "other non-comparable surfaces if forbidden locally"])
    known_baseline = first_match_from_summaries(summaries, ["baseline"], ["program.md", "README.md"]) or "Use the repository default/reference implementation as baseline"
    known_baseline = strip_field_prefix(known_baseline)
    prior_results = first_hint(
        [hint for hint in objective_hints + metric_hints + edit_hints if re.search(r"prior|result|plateau|baseline|stable|unstable|worse|best", hint, re.I)],
        "No prior local results found in inspected artifacts",
    )
    risk_policy = "avoid non-comparable changes and prefer reversible feasibility probes"
    resource_limits = first_hint(
        [hint for hint in budget_hints if re.search(r"gpu|accelerator|memory|resource|wall[- ]clock|timeout", hint, re.I)],
        "Use documented local resource limits; prefer small reversible probes for resource-sensitive changes",
    )
    success_rule = f"Improve {metric} under comparable {budget}"
    search_implications = {
        "methods_to_search": infer_methods(objective_hints, metric_hints, edit_hints, failure_hints),
        "negative_evidence_to_search": unique(failure_hints + ["non-comparable changes", "resource failures", "weak transfer to the local benchmark"], 8),
        "implementation_sources_to_search": unique([strip_field_prefix(hint) for hint in search_hints], 8),
        "exclusion_boundaries": forbidden_edits,
    }
    return {
        "schema_version": 1,
        "project_root": str(project_root),
        "local_artifacts_inspected": [item["path"] for item in summaries],
        "task_objective": objective,
        "benchmark": benchmark,
        "metric": metric,
        "budget": budget,
        "task_regime": task_regime,
        "allowed_edits": allowed_edits,
        "forbidden_edits": forbidden_edits,
        "known_baseline": known_baseline,
        "prior_results": prior_results,
        "failure_modes": failure_hints,
        "risk_policy": risk_policy,
        "method_preferences": "Prefer task-fit mechanism routes before repeated scalar tuning when the benchmark and edit surface allow it; preserve comparability",
        "resource_limits": resource_limits,
        "desired_brief_style": "compact executable route policy grounded in reviewed memo",
        "success_rule": success_rule,
        "search_implications": search_implications,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract local project context for evidence-guided agent briefing.")
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--include", action="append", default=[], help="Additional local file to inspect; may be repeated.")
    parser.add_argument("--max-files", type=int, default=24)
    parser.add_argument("--max-chars-per-file", type=int, default=12000)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    task_root = args.task_root.expanduser().resolve()
    project_root = args.project_root.expanduser().resolve()
    task_root.mkdir(parents=True, exist_ok=True)
    extra = [Path(item) for item in args.include]
    files = iter_candidate_files(project_root, extra, args.max_files)
    summaries = [summarize_file(project_root, path, args.max_chars_per_file) for path in files]

    outputs = {
        task_root / "project_context.md": render_markdown(project_root, summaries),
        task_root / "task_context.json": json.dumps(render_task_context(project_root, summaries), ensure_ascii=False, indent=2) + "\n",
        task_root / "project_context_sources.json": json.dumps(summaries, ensure_ascii=False, indent=2) + "\n",
    }
    for path, content in outputs.items():
        if path.exists() and not args.overwrite:
            raise SystemExit(f"Refusing to overwrite {path}; use --overwrite")
        path.write_text(content, encoding="utf-8")
        print(f"Wrote: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
