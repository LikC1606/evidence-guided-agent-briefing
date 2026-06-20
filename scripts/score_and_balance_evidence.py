#!/usr/bin/env python3
"""Score retained evidence, reject noisy items, and build a balanced agent brief.

This script is intentionally local and deterministic. It does not search the
web; it audits an existing `evidence_registry.json` and prevents a brief from
being dominated by one route family just because that family had more hits.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


POLICY_IR_CONTRACT_VERSION = "egab.policy_ir.v1"
DEFAULT_TASK_DESCRIPTION = "Use retained evidence to support a downstream research agent under the current benchmark contract."
TASK_PROFILE_VERSION = "egab.task_profile.v1"
TASK_CONTRACT_VERSION = "egab.task_contract.v1"
TASK_CONTEXT_REPAIR_VERSION = "egab.task_context_repair.v1"
MECHANISM_AUDIT_VERSION = "egab.mechanism_audit.v1"
EVIDENCE_MECHANISM_CARD_VERSION = "egab.evidence_mechanism_card.v1"
ROUTE_EVIDENCE_MECHANISM_BINDING_VERSION = "egab.route_evidence_mechanism_binding.v1"
ROUTE_EXECUTION_CONTRACT_VERSION = "egab.route_execution_contract.v1"
NEGATIVE_TRANSFER_DIAGNOSTICS_VERSION = "egab.negative_transfer_diagnostics.v1"
OPERATIONAL_FIRST_PATCH_VERSION = "egab.operational_first_patch.v1"
REVIEW_STATUS_VERSION = "egab.review_status.v1"
AGENT_BRIEF_AUDIT_NAME = "agent_brief_audit.md"
PROFILE_CORE_FIELDS = ["benchmark", "metric", "budget", "allowed_edits", "forbidden_edits"]
POLICY_EVIDENCE_TYPES = {"support", "contradiction", "limitation", "implementation"}
ROUTE_MEMORY_BANK_SIMILARITY_THRESHOLD = 0.8
MIN_MECHANISM_ONLY_TRANSFER_MATCHED_SEED_TOTAL = 3
MIN_MECHANISM_ONLY_TRANSFER_OUTCOME_COUNT = 2

ROUTE_FAMILIES: dict[str, dict[str, object]] = {
    "attention_kv": {
        "label": "Attention / KV sharing",
        "keywords": [
            "grouped query",
            "gqa",
            "multi query",
            "mqa",
            "kv",
            "key value",
            "attention head",
            "sliding window",
            "sparse attention",
            "flash attention",
        ],
        "mechanisms": ["model_structure_or_head"],
        "route_prior": "Prioritize attention/window/head-geometry changes as macro-level mechanism tests when the benchmark allows architecture edits.",
        "train_py_direction": "Modify attention geometry, head granularity, GQA/MQA, KV sharing, or attention-window pattern inside `train.py` while preserving evaluator, data, tokenizer, and budget.",
        "risk": "Many attention-efficiency sources target inference or large checkpoints; keep patches reversible and validate train-from-scratch fixed-budget gains downstream.",
    },
    "optimizer_schedule": {
        "label": "Optimizer / schedule",
        "keywords": [
            "optimizer",
            "schedule",
            "warmup",
            "warmdown",
            "cooldown",
            "cosine",
            "learning rate",
            "lr",
            "weight decay",
            "decay",
        ],
        "mechanisms": ["optimizer_or_schedule"],
        "route_prior": "Use learning-rate schedule, warmup/warmdown, final LR floor, and optimizer hyperparameter changes after macro mechanisms have been tested or as explicit pairings with a macro route.",
        "train_py_direction": "Change optimizer or scheduler constants/functions in `train.py` without altering metric parsing, data, or launcher semantics.",
        "risk": "Schedule evidence is often general; avoid long local searches over scalar constants before broader mechanism families have been covered.",
    },
    "batch_update_frequency": {
        "label": "Batch / update frequency",
        "keywords": [
            "batch",
            "microbatch",
            "gradient accumulation",
            "accumulation",
            "update frequency",
            "tokens",
            "throughput",
            "mfu",
            "scaling",
            "batch size",
        ],
        "mechanisms": ["batch_or_resource_allocation"],
        "route_prior": "Use safe batch/update-frequency changes as throughput or update-count tests, but do not let them crowd out macro mechanism exploration.",
        "train_py_direction": "Prefer reducing effective batch or gradient accumulation before increasing per-device batch; validate under the same timeout and seed policy.",
        "risk": "Increasing `DEVICE_BATCH_SIZE` can OOM; batch changes can improve or destabilize training and must not dominate the first exploration horizon.",
    },
    "value_embedding_optimizer": {
        "label": "Value / embedding optimizer",
        "keywords": [
            "value embedding",
            "embedding optimizer",
            "embedding",
            "token embedding",
            "word embedding",
            "muon",
            "soap",
            "adamw",
            "parameter group",
            "param group",
            "matrix optimizer",
            "orthogonal",
            "spectral",
            "mup",
        ],
        "mechanisms": ["optimizer_or_schedule", "feature_representation"],
        "route_prior": "Consider optimizer parameter-grouping or embedding/value-matrix treatment as a mid-level mechanism after architecture/attention and safe batch routes are covered.",
        "train_py_direction": "Change optimizer grouping or optimizer choice for embeddings/value-like matrices in `train.py` while preserving data, evaluator, and budget.",
        "risk": "Optimizer evidence can be architecture- and scale-dependent; if first benchmark feedback is weak, pivot rather than repeating the same optimizer family.",
    },
    "local_constraints": {
        "label": "Local benchmark constraints",
        "keywords": [
            "train.py",
            "prepare.py",
            "program.md",
            "readme",
            "benchmark",
            "validation",
            "val_bpb",
            "bpb",
            "metric",
            "seed",
            "tokenizer",
            "evaluator",
        ],
        "mechanisms": ["constraint_guard"],
        "route_prior": "Treat local artifacts as the highest-priority contract for what the downstream agent may and may not change.",
        "train_py_direction": "Use local code and task documentation to keep all proposals within the train.py-only benchmark contract.",
        "risk": "Local artifacts define constraints, not external scientific support for a method.",
    },
    "implementation_feasibility": {
        "label": "Implementation feasibility",
        "keywords": [
            "github",
            "pytorch",
            "implementation",
            "repository",
            "readme",
            "sdpa",
            "cuda",
            "kernel",
            "docs",
        ],
        "mechanisms": ["implementation_surface"],
        "route_prior": "Use implementation and documentation sources to reduce patch risk, not as evidence that a route improves endpoint metrics.",
        "train_py_direction": "Translate implementation hints into minimal, auditable `train.py` patches and keep source class labels visible.",
        "risk": "GitHub and docs are feasibility evidence only; they are not scholarly or endpoint evidence.",
    },
}

MECHANISM_ONTOLOGY: dict[str, dict[str, object]] = {
    "prompt_reasoning_strategy": {
        "label": "Prompt / reasoning strategy",
        "patterns": [
            "prompt",
            "few-shot",
            "few shot",
            "instruction",
            "calibration",
            "reasoning",
            "chain",
            "verifier",
            "abduction",
            "action",
            "prediction",
            "a2p",
        ],
    },
    "output_parsing_validation": {
        "label": "Output parsing / validation",
        "patterns": ["parser", "parse", "output", "format", "validator", "validation", "json", "schema", "prediction row", "step-index"],
    },
    "data_or_input_transformation": {
        "label": "Data / input transformation",
        "patterns": ["augmentation", "augment", "preprocess", "preprocessing", "normalization", "cleaning", "imputation", "featurizer", "feature", "fusion", "representation"],
    },
    "feature_representation": {
        "label": "Feature / representation",
        "patterns": ["embedding", "representation", "featurizer", "feature fusion", "feature"],
    },
    "model_structure_or_head": {
        "label": "Model structure / head",
        "patterns": ["architecture", "attention", "head", "model head", "transformer", "gqa", "mqa", "kv", "classifier head"],
    },
    "optimizer_or_schedule": {
        "label": "Optimizer / schedule",
        "patterns": ["optimizer", "schedule", "learning rate", "lr", "warmup", "warmdown", "weight decay", "parameter group", "adam", "muon"],
    },
    "batch_or_resource_allocation": {
        "label": "Batch / resource allocation",
        "patterns": ["batch", "microbatch", "gradient accumulation", "resource", "gpu", "memory", "throughput", "latency", "api budget"],
    },
    "algorithm_or_heuristic": {
        "label": "Algorithm / heuristic",
        "patterns": ["algorithm", "heuristic", "solver", "search", "dynamic programming", "greedy", "reward", "policy", "controller", "planning", "tool selection"],
    },
    "implementation_surface": {
        "label": "Implementation surface",
        "patterns": ["implementation", "github", "api", "backend", "script", "code", "repository", "pytorch"],
    },
    "constraint_guard": {
        "label": "Constraint guard",
        "patterns": ["evaluator", "label", "hidden", "budget", "forbidden", "allowed", "contract", "split", "seed"],
    },
}

MECHANISM_SOURCE_WEIGHTS = {
    "task_context.allowed_edits": 0.95,
    "task_context.task_regime": 0.9,
    "task_context.benchmark": 0.85,
    "task_context.metric": 0.7,
    "task_context.success_rule": 0.65,
    "route.action": 1.0,
    "route.label": 0.75,
    "route.allowed_surface": 0.9,
    "route.direction": 0.9,
    "route.risk": 0.65,
    "evidence.route_implication": 1.0,
    "evidence.decision_relevance": 0.85,
    "evidence.core_finding": 0.8,
    "evidence.title": 0.65,
    "evidence.abstract": 0.55,
    "route_family.family": 0.65,
    "route_family.label": 0.75,
    "route_family.prior": 0.8,
    "route_family.direction": 0.9,
    "route_family.risk": 0.65,
}

STATIC_ROUTE_FAMILIES = {
    family: {
        key: list(value) if isinstance(value, list) else value
        for key, value in spec.items()
    }
    for family, spec in ROUTE_FAMILIES.items()
}

DEFAULT_FAMILY_PRIORITY = {
    "local_constraints": 100,
    "attention_kv": 95,
    "value_embedding_optimizer": 78,
    "batch_update_frequency": 72,
    "optimizer_schedule": 64,
    "implementation_feasibility": 35,
}

STATIC_DEFAULT_FAMILY_PRIORITY = dict(DEFAULT_FAMILY_PRIORITY)
SUPPORT_ROUTE_FAMILIES = {"local_constraints", "implementation_feasibility"}
LM_ROUTE_FAMILY_TRIGGERS = [
    "language model training",
    "train language model",
    "train-from-scratch language model",
    "nanogpt",
    "val_bpb",
    " bpb",
    "perplexity",
    "next-token",
    "next token",
]

NON_LM_TASK_MARKERS = [
    "non-lm",
    "non lm",
    "not a language model",
    "not language modeling",
    "agent failure attribution",
    "failure attribution",
    "multi-agent trace",
    "multi agent trace",
    "responsible agent",
    "decisive error step",
    "who&when",
    "who and when",
    "who_when",
    "causal step",
    "step accuracy",
    "vision transformer",
    "image classification",
    "computer vision",
    "protein binding",
    "molecular",
    "molecule",
    "graph neural",
    "time series",
    "forecasting",
    "tabular",
    "data cleaning",
    "schema validation",
    "tool-use",
    "tool use",
    "tool-calling",
    "robotics",
    "reinforcement learning",
    "speech recognition",
    "automatic speech recognition",
]

TASK_CONTEXT_FILENAMES = ["task_context.json", "task_context.md"]

MACRO_ROUTE_FAMILIES = {"attention_kv", "value_embedding_optimizer"}
MID_ROUTE_FAMILIES = {"batch_update_frequency"}
MICRO_ROUTE_FAMILIES = {"optimizer_schedule"}

HIGH_RISK_FAMILY_PATTERNS = {
    "architecture_capacity": [
        "weight tying",
        "tie output",
        "increase depth",
        "increase width",
        "larger model",
        "ema",
        "moving average",
        "normalization rewrite",
    ],
    "unsupported_complexity": [
        "new dependency",
        "change evaluator",
        "change tokenizer",
        "change data",
        "rewrite model",
        "multiple mechanisms",
    ],
}

NOISE_KEYWORDS = [
    "quantum",
    "fault-tolerant",
    "cryostat",
    "asr",
    "automatic speech recognition",
    "speech recognition",
    "speech",
    "streaming transformer asr",
    "hallucination detection",
    "hallucination",
    "prompting",
    "prompt engineering",
    "vision transformer",
    "image classification",
    "diffusion",
    "graph neural",
    "protein",
    "protein folding",
    "molecular",
    "molecule",
    "robotics",
    "reinforcement learning",
]

STATIC_NOISE_KEYWORDS = list(NOISE_KEYWORDS)

SCHOLARLY_SOURCES = {"arxiv", "openalex", "semantic_scholar", "crossref"}
DOMAIN_ANCHORS = [
    "language model",
    "large language model",
    "llm",
    "transformer",
    "gpt",
    "nanogpt",
    "training",
    "train from scratch",
    "optimizer",
    "schedule",
    "learning rate",
    "warmup",
    "warmdown",
    "cooldown",
    "batch",
    "gradient accumulation",
    "attention",
    "kv",
    "embedding",
    "validation loss",
    "bpb",
]

STATIC_DOMAIN_ANCHORS = list(DOMAIN_ANCHORS)
OFFTASK_ANCHOR_STOPWORDS = {
    "attention",
    "batch",
    "embedding",
    "equal",
    "gpt",
    "large language model",
    "language model",
    "learning rate",
    "llm",
    "local_artifact",
    "optimizer",
    "schedule",
    "tokenizer",
    "train",
    "training",
    "transformer",
    "validation",
    "validation loss",
}
TASK_TERM_STOPWORDS = {
    "about",
    "after",
    "agent",
    "against",
    "and",
    "are",
    "auc",
    "baseline",
    "benchmark",
    "budget",
    "classification",
    "classifier",
    "contract",
    "current",
    "data",
    "dataset",
    "edit",
    "edits",
    "evaluation",
    "evaluator",
    "fixed",
    "for",
    "from",
    "higher",
    "improve",
    "label",
    "labels",
    "local",
    "lower",
    "metric",
    "model",
    "molecular",
    "molecule",
    "prediction",
    "property",
    "protocol",
    "roc",
    "route",
    "same",
    "score",
    "seed",
    "split",
    "task",
    "test",
    "training",
    "under",
    "with",
}

MIN_ROUTE_RELEVANCE_FOR_STRONG = 2

STRONG_SOURCE_BONUS = {
    "local_artifact": 4.0,
    "pytorch_docs": 2.5,
    "github_project_page": 2.0,
    "huggingface_docs": 1.5,
    "arxiv": 1.5,
    "openalex": 1.3,
    "semantic_scholar": 1.3,
    "crossref": 0.8,
    "github": 1.0,
}


def load_registry(task_root: Path) -> list[dict[str, Any]]:
    path = task_root / "evidence_registry.json"
    if not path.is_file():
        raise SystemExit(f"Missing evidence registry: {path}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise SystemExit(f"Expected a list in {path}")
    return [entry for entry in payload if isinstance(entry, dict)]


def text_for(entry: dict[str, Any]) -> str:
    fields = [
        "title",
        "citation",
        "abstract",
        "abstract_excerpt",
        "core_finding",
        "route_implication",
        "failure_implication",
        "claim_implication",
        "decision_relevance",
        "retrieval_query",
        "primary_bucket",
        "bucket",
        "source",
        "evidence_type",
        "url",
    ]
    values: list[str] = []
    for field in fields:
        value = entry.get(field)
        if isinstance(value, list):
            values.extend(str(item) for item in value)
        elif value is not None:
            values.append(str(value))
    return " ".join(values).lower()


def entry_id(index: int, entry: dict[str, Any]) -> str:
    for key in ["evidence_id", "paper_id", "id"]:
        value = entry.get(key)
        if value:
            return str(value)
    return f"E{index:03d}"


def title_for(entry: dict[str, Any]) -> str:
    return str(entry.get("title") or entry.get("citation") or entry.get("paper_id") or "untitled").strip()


def source_for(entry: dict[str, Any]) -> str:
    return str(entry.get("source") or entry.get("source_type") or "unknown").strip()


def evidence_type_for(entry: dict[str, Any]) -> str:
    return str(entry.get("evidence_type") or entry.get("source_type") or "unknown").strip()


def source_kind_for(entry: dict[str, Any]) -> str:
    return str(entry.get("evidence_subtype") or entry.get("source_type") or entry.get("evidence_type") or "unknown").strip()


def is_local_contract_entry(entry: dict[str, Any]) -> bool:
    return source_for(entry) == "local_artifact" or source_kind_for(entry) in {"benchmark_documentation", "local_artifact"}


def is_documentation_entry(entry: dict[str, Any]) -> bool:
    return source_kind_for(entry) in {"official_documentation", "technical_documentation", "project_documentation"}


def url_for(entry: dict[str, Any]) -> str:
    return str(entry.get("url") or entry.get("doi") or "").strip()


def slugify(value: str) -> str:
    tokens = re.findall(r"[a-zA-Z][a-zA-Z0-9]+", value.lower())
    return "_".join(tokens[:6]) or "derived_route"


def title_case_label(value: str) -> str:
    def display_word(word: str) -> str:
        lowered = word.lower()
        special = {
            "a2p": "A2P",
            "api": "API",
            "llm": "LLM",
            "gpu": "GPU",
            "who": "Who",
            "when": "When",
        }
        if lowered in special:
            return special[lowered]
        return word.capitalize()

    words = [word for word in re.findall(r"[a-zA-Z][a-zA-Z0-9-]*", value) if word.lower() not in TASK_TERM_STOPWORDS]
    rendered: list[str] = []
    index = 0
    while index < len(words) and len(rendered) < 6:
        if words[index].lower() == "who" and index + 1 < len(words) and words[index + 1].lower() == "when":
            rendered.append("Who&When")
            index += 2
            continue
        rendered.append(display_word(words[index]))
        index += 1
    return " ".join(rendered) or "Evidence-derived route"


def tokens_for(value: str) -> list[str]:
    return [token.lower() for token in re.findall(r"[a-zA-Z][a-zA-Z0-9_-]{2,}", value)]


def distinctive_terms(text: str, task_terms: set[str], limit: int = 8) -> list[str]:
    tokens = tokens_for(text)
    terms: list[str] = []
    seen: set[str] = set()
    for token in tokens:
        if token in TASK_TERM_STOPWORDS:
            continue
        if len(token) < 4:
            continue
        if token in seen:
            continue
        if token not in task_terms and len(terms) >= 2:
            continue
        seen.add(token)
        terms.append(token)
        if len(terms) >= limit:
            break
    return terms


def phrases_from_title(title: str) -> list[str]:
    cleaned = re.sub(r"[^A-Za-z0-9 ]+", " ", title).strip()
    words = [word.lower() for word in cleaned.split() if word.lower() not in TASK_TERM_STOPWORDS]
    phrases: list[str] = []
    for width in [6, 5, 4, 3, 2]:
        for index in range(0, max(0, len(words) - width + 1)):
            phrase = " ".join(words[index : index + width])
            if len(phrase) >= 12 and phrase not in phrases:
                phrases.append(phrase)
            if len(phrases) >= 3:
                return phrases
    return phrases


def route_seed_text(entry: dict[str, Any]) -> str:
    values: list[str] = []
    for field in ["route_implication", "decision_relevance", "core_finding", "title"]:
        value = entry.get(field)
        if isinstance(value, str) and value.strip():
            values.append(value.strip())
    return " ".join(values)


def route_label_seed_text(entry: dict[str, Any]) -> str:
    seed = route_seed_text(entry)
    seed = re.sub(
        r"^\s*(use|translate|implement|test|prefer|start with|prioritize)\s+",
        "",
        seed,
        flags=re.I,
    )
    return seed


def compact_audit_text(value: object, limit: int = 180) -> str:
    if isinstance(value, (list, dict)):
        text = json.dumps(value, ensure_ascii=False, sort_keys=True)
    else:
        text = str(value or "")
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return text
    cut = text[: limit - 3].rstrip()
    for separator in [". ", "; ", ", ", " "]:
        index = cut.rfind(separator)
        if index >= max(24, limit // 2):
            cut = cut[: index + (1 if separator in {". ", "; ", ", "} else 0)].rstrip()
            break
    return cut.rstrip(" ,;:") + "..."


def mechanism_source_weight(source: str) -> float:
    if source in MECHANISM_SOURCE_WEIGHTS:
        return MECHANISM_SOURCE_WEIGHTS[source]
    for prefix, weight in MECHANISM_SOURCE_WEIGHTS.items():
        if source.startswith(prefix):
            return weight
    return 0.5


def mechanism_source(source: str, value: object) -> dict[str, object] | None:
    text = compact_audit_text(value)
    if not text:
        return None
    return {
        "source": source,
        "text": text,
        "weight": mechanism_source_weight(source),
    }


def mechanism_sources_from_task_context(task_context: dict[str, Any] | None) -> list[dict[str, object]]:
    task_context = task_context or {}
    sources: list[dict[str, object]] = []
    for key in ["benchmark", "metric", "task_regime", "allowed_edits", "success_rule"]:
        item = mechanism_source(f"task_context.{key}", task_context.get(key))
        if item:
            sources.append(item)
    return sources


def mechanism_sources_from_evidence(entry: dict[str, Any]) -> list[dict[str, object]]:
    sources: list[dict[str, object]] = []
    for key in ["route_implication", "decision_relevance", "core_finding", "title", "abstract", "abstract_excerpt"]:
        item = mechanism_source("evidence.abstract" if key == "abstract_excerpt" else f"evidence.{key}", entry.get(key))
        if item:
            sources.append(item)
    return sources


def mechanism_sources_from_route_family(family: str, spec: dict[str, object]) -> list[dict[str, object]]:
    fields = [
        ("route_family.family", family),
        ("route_family.label", spec.get("label")),
        ("route_family.prior", spec.get("route_prior")),
        ("route_family.direction", spec.get("train_py_direction")),
        ("route_family.risk", spec.get("risk")),
    ]
    return [item for source, value in fields if (item := mechanism_source(source, value))]


def mechanism_sources_from_route(label: str, route_action: str, action_surface: str) -> list[dict[str, object]]:
    fields = [
        ("route.label", label),
        ("route.action", route_action),
        ("route.allowed_surface", action_surface),
    ]
    return [item for source, value in fields if (item := mechanism_source(source, value))]


def mechanism_match_snippet(text: str, pattern: str, width: int = 72) -> str:
    lowered = text.lower()
    start = lowered.find(pattern.lower())
    if start < 0:
        return compact_audit_text(text, width)
    left = max(0, start - width // 2)
    right = min(len(text), start + len(pattern) + width // 2)
    snippet = text[left:right].strip()
    if left > 0:
        snippet = "..." + snippet
    if right < len(text):
        snippet = snippet + "..."
    return snippet


def mechanism_audit_from_sources(
    family: str,
    label: str,
    sources: list[dict[str, object]],
    explicit_mechanisms: list[str] | None = None,
) -> list[dict[str, object]]:
    matches_by_mechanism: dict[str, list[dict[str, object]]] = {}
    for source in sources:
        text = str(source.get("text") or "")
        if not text:
            continue
        lowered = text.lower()
        for mechanism, spec in MECHANISM_ONTOLOGY.items():
            patterns = spec.get("patterns") if isinstance(spec, dict) else []
            if not isinstance(patterns, list):
                continue
            for pattern in patterns:
                pattern_text = str(pattern).lower()
                if pattern_text and pattern_text in lowered:
                    matches_by_mechanism.setdefault(mechanism, []).append(
                        {
                            "source": str(source.get("source") or "unknown"),
                            "pattern": str(pattern),
                            "source_weight": round(float(source.get("weight") or 0.5), 3),
                            "snippet": mechanism_match_snippet(text, str(pattern)),
                        }
                    )
                    break

    explicit = sorted({str(item) for item in (explicit_mechanisms or []) if str(item).strip()})
    inferred = sorted(matches_by_mechanism)
    mechanisms = explicit or inferred
    records: list[dict[str, object]] = []
    for mechanism in mechanisms:
        matches = matches_by_mechanism.get(mechanism, [])
        max_weight = max([float(match.get("source_weight") or 0.5) for match in matches], default=0.55)
        confidence = min(1.0, 0.35 + 0.35 * max_weight + 0.08 * min(4, len(matches)))
        if mechanism in explicit:
            confidence = max(confidence, 0.9)
        spec = MECHANISM_ONTOLOGY.get(mechanism, {})
        records.append(
            {
                "family": family,
                "label": label,
                "mechanism": mechanism,
                "mechanism_label": str(spec.get("label") or title_case_label(mechanism.replace("_", " "))) if isinstance(spec, dict) else title_case_label(mechanism.replace("_", " ")),
                "support_level": "explicit_route_family_spec" if mechanism in explicit else "field_inferred",
                "confidence": round(confidence, 3),
                "needs_review": not matches and mechanism not in explicit,
                "evidence": matches[:6],
            }
        )
    if records:
        return sorted(records, key=lambda row: (-float(row.get("confidence") or 0.0), str(row.get("mechanism"))))
    return [
        {
            "family": family,
            "label": label,
            "mechanism": "task_specific_mechanism",
            "mechanism_label": "Task-specific mechanism",
            "support_level": "fallback_no_canonical_match",
            "confidence": 0.25,
            "needs_review": True,
            "evidence": [
                {
                    "source": "mechanism_audit",
                    "pattern": "",
                    "source_weight": 0.0,
                    "snippet": "No canonical mechanism matched the route, task context, or retained evidence fields.",
                }
            ],
        }
    ]


def mechanism_names_from_audit(records: list[dict[str, object]]) -> list[str]:
    names = [
        str(record.get("mechanism"))
        for record in records
        if isinstance(record, dict) and str(record.get("mechanism") or "").strip()
    ]
    return sorted(set(names)) or ["task_specific_mechanism"]


def canonical_mechanisms_for_text(*parts: object) -> list[str]:
    sources = [item for index, part in enumerate(parts, start=1) if (item := mechanism_source(f"text.part_{index}", part))]
    return mechanism_names_from_audit(mechanism_audit_from_sources("ad_hoc_text", "Ad hoc text", sources))


def mechanism_tags_for_family(family: str, spec: dict[str, object]) -> list[str]:
    existing = spec.get("mechanisms")
    if isinstance(existing, list) and existing:
        return sorted({str(item) for item in existing if str(item).strip()})
    audit = spec.get("mechanism_evidence")
    if isinstance(audit, list) and audit:
        return mechanism_names_from_audit([row for row in audit if isinstance(row, dict)])
    return canonical_mechanisms_for_text(
        family,
        spec.get("label", ""),
        spec.get("route_prior", ""),
        spec.get("train_py_direction", ""),
        spec.get("risk", ""),
    )


def mechanism_evidence_for_family(family: str, spec: dict[str, object]) -> list[dict[str, object]]:
    audit = spec.get("mechanism_evidence")
    if isinstance(audit, list) and audit:
        return [row for row in audit if isinstance(row, dict)]
    explicit = spec.get("mechanisms")
    explicit_mechanisms = [str(item) for item in explicit if str(item).strip()] if isinstance(explicit, list) else None
    return mechanism_audit_from_sources(
        family,
        str(spec.get("label") or family),
        mechanism_sources_from_route_family(family, spec),
        explicit_mechanisms=explicit_mechanisms,
    )


def explicit_taxonomy_request(task_context: dict[str, Any]) -> str:
    values: list[str] = []
    for key in ["route_taxonomy_mode", "taxonomy_mode", "domain_pack", "route_pack"]:
        value = task_context.get(key)
        if value is not None:
            values.append(str(value).lower())
    if task_context.get("force_dynamic_taxonomy") is True:
        values.append("dynamic_task_derived")
    if task_context.get("force_lm_domain_pack") is True:
        values.append("lm_static_pack")
    request = " ".join(values)
    if any(term in request for term in ["dynamic", "task_derived", "task-derived", "generic"]):
        return "dynamic_task_derived"
    if any(term in request for term in ["lm_static", "language_model_training", "nanogpt"]):
        return "lm_static_pack"
    return ""


def contains_marker(text: str, marker: str) -> bool:
    marker = marker.lower().strip()
    if not marker:
        return False
    if marker.startswith(" ") or marker.endswith(" "):
        return marker in text
    pattern = re.escape(marker)
    if marker[0].isalnum() or marker[0] == "_":
        pattern = rf"(?<![a-z0-9_]){pattern}"
    if marker[-1].isalnum() or marker[-1] == "_":
        pattern = rf"{pattern}(?![a-z0-9_])"
    return re.search(pattern, text) is not None


def contains_any_marker(text: str, markers: list[str]) -> bool:
    return any(contains_marker(text, marker) for marker in markers)


def has_non_lm_task_marker(text: str) -> bool:
    return contains_any_marker(text, NON_LM_TASK_MARKERS)


def has_lm_training_marker(text: str) -> bool:
    if contains_any_marker(text, LM_ROUTE_FAMILY_TRIGGERS):
        return True
    training_markers = [
        "language model training",
        "train language model",
        "train-from-scratch",
        "train from scratch",
        "next token",
        "next-token",
        "val_bpb",
        " bpb",
        "perplexity",
    ]
    if contains_marker(text, "transformer") and contains_any_marker(text, training_markers):
        return True
    if contains_marker(text, "gpt") and contains_any_marker(text, ["training", "train.py", "val_bpb", " bpb", "perplexity"]):
        return True
    return False


def uses_lm_domain_pack(task: str, task_context: dict[str, Any], registry: list[dict[str, Any]]) -> bool:
    requested = explicit_taxonomy_request(task_context)
    if requested == "dynamic_task_derived":
        return False
    if requested == "lm_static_pack":
        return True
    profile = build_task_profile(task, task_context, registry)
    if profile.get("domain_pack") == "lm_static_pack":
        return True
    text = taxonomy_basis_text(task, task_context, registry)
    if has_non_lm_task_marker(text):
        return False
    return False


def taxonomy_mode(task: str, task_context: dict[str, Any], registry: list[dict[str, Any]]) -> str:
    return "lm_static_pack" if uses_lm_domain_pack(task, task_context, registry) else "dynamic_task_derived"


def taxonomy_basis_text(task: str, task_context: dict[str, Any], registry: list[dict[str, Any]]) -> str:
    return local_contract_text(task, task_context, registry)


def task_anchor_terms(task: str, task_context: dict[str, Any], registry: list[dict[str, Any]]) -> list[str]:
    text = taxonomy_basis_text(task, task_context, registry)
    terms = [
        token
        for token in tokens_for(text)
        if token not in TASK_TERM_STOPWORDS and len(token) >= 4
    ]
    ordered: list[str] = []
    counts: dict[str, int] = {}
    for term in terms:
        counts[term] = counts.get(term, 0) + 1
    for term, _ in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
        ordered.append(term)
        if len(ordered) >= 32:
            break
    return ordered


def title_anchor_count(title: str, anchors: set[str]) -> int:
    title_terms = set(tokens_for(title))
    return len(title_terms & anchors)


def explicit_offtask_marker_for_anchors(text: str, anchors: list[str] | set[str]) -> bool:
    lowered = text.lower()
    markers = [
        "unrelated to",
        "irrelevant to",
        "not related to",
        "out of domain",
        "off-task",
        "off task",
    ]
    task_anchors = [
        anchor
        for anchor in anchors
        if len(anchor) >= 3 and anchor not in OFFTASK_ANCHOR_STOPWORDS
    ]
    for marker in markers:
        start = lowered.find(marker)
        while start != -1:
            window = lowered[start : start + 220]
            if any(anchor in window for anchor in task_anchors):
                return True
            start = lowered.find(marker, start + len(marker))
    return False


def explicit_offtask_marker(text: str) -> bool:
    return explicit_offtask_marker_for_anchors(text, DOMAIN_ANCHORS)


def build_dynamic_route_families(task: str, task_context: dict[str, Any], registry: list[dict[str, Any]]) -> dict[str, dict[str, object]]:
    if uses_lm_domain_pack(task, task_context, registry):
        return {
            family: {
                key: list(value) if isinstance(value, list) else value
                for key, value in spec.items()
            }
            for family, spec in STATIC_ROUTE_FAMILIES.items()
        }
    anchors = set(task_anchor_terms(task, task_context, registry))
    families: dict[str, dict[str, object]] = {
        "local_constraints": STATIC_ROUTE_FAMILIES["local_constraints"],
        "implementation_feasibility": STATIC_ROUTE_FAMILIES["implementation_feasibility"],
    }
    for index, entry in enumerate(registry, 1):
        if is_local_contract_entry(entry):
            continue
        title = title_for(entry)
        route_seed = route_seed_text(entry)
        label_seed_text = route_label_seed_text(entry)
        text = text_for(entry)
        terms = distinctive_terms(" ".join([route_seed, text]), anchors)
        if len(terms) < 2:
            continue
        if explicit_offtask_marker_for_anchors(text, anchors):
            continue
        anchor_count = sum(1 for anchor in anchors if anchor in text)
        if is_scholarly_source(source_for(entry)) and anchor_count < MIN_ROUTE_RELEVANCE_FOR_STRONG:
            continue
        label_seed = " ".join(phrases_from_title(title)[:1] or phrases_from_title(label_seed_text)[:1] or terms[:4])
        family = slugify(label_seed)
        if family in families or family in SUPPORT_ROUTE_FAMILIES:
            family = f"{family}_{index}"
        keywords = sorted(set(phrases_from_title(label_seed_text) + phrases_from_title(title) + terms[:8]))
        label = title_case_label(label_seed)
        route_implication = str(entry.get("route_implication") or "").strip()
        route_action = route_implication.rstrip(".") if route_implication else f"Translate {label} evidence into one minimal change"
        action_surface = generic_allowed_surface(task_context)
        mechanism_evidence = mechanism_audit_from_sources(
            family,
            label,
            mechanism_sources_from_task_context(task_context)
            + mechanism_sources_from_route(label, route_action, action_surface)
            + mechanism_sources_from_evidence(entry),
        )
        mechanisms = mechanism_names_from_audit(mechanism_evidence)
        families[family] = {
            "label": label,
            "keywords": keywords,
            "mechanisms": mechanisms,
            "mechanism_evidence": mechanism_evidence,
            "route_prior": f"Use {label} only if its retained evidence matches the task context, metric, budget, and allowed edit surface.",
            "train_py_direction": f"{route_action}. Implement through the allowed surface: {action_surface}. Preserve evaluator, labels, data, splits, seeds, and budget unless explicitly allowed.",
            "risk": f"{label} is evidence-derived for this task, not a universal prior; start with a reversible feasibility test and pivot if benchmark feedback is weak.",
        }
    return families


def configure_task_taxonomy(task: str, task_context: dict[str, Any], registry: list[dict[str, Any]]) -> None:
    global ROUTE_FAMILIES, DEFAULT_FAMILY_PRIORITY, DOMAIN_ANCHORS, NOISE_KEYWORDS
    ROUTE_FAMILIES = build_dynamic_route_families(task, task_context, registry)
    DEFAULT_FAMILY_PRIORITY = {
        family: STATIC_DEFAULT_FAMILY_PRIORITY.get(family, max(45, 90 - index * 5))
        for index, family in enumerate(ROUTE_FAMILIES)
    }
    anchors = task_anchor_terms(task, task_context, registry)
    DOMAIN_ANCHORS = sorted(set(STATIC_DOMAIN_ANCHORS + anchors))
    if uses_lm_domain_pack(task, task_context, registry):
        NOISE_KEYWORDS = list(STATIC_NOISE_KEYWORDS)
    else:
        NOISE_KEYWORDS = []


def route_taxonomy_metadata(task: str, task_context: dict[str, Any], registry: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "mode": taxonomy_mode(task, task_context, registry),
        "lm_domain_pack_used": uses_lm_domain_pack(task, task_context, registry),
        "task_anchor_terms": task_anchor_terms(task, task_context, registry),
        "route_families": {family: str(spec["label"]) for family, spec in ROUTE_FAMILIES.items()},
        "route_mechanisms": {family: mechanism_tags_for_family(family, spec) for family, spec in ROUTE_FAMILIES.items()},
        "route_mechanism_audit_summary": {
            family: {
                "mechanisms": mechanism_tags_for_family(family, spec),
                "needs_review": any(bool(row.get("needs_review")) for row in mechanism_evidence_for_family(family, spec)),
            }
            for family, spec in ROUTE_FAMILIES.items()
        },
    }


def family_hits(text: str) -> dict[str, int]:
    hits: dict[str, int] = {}
    for family, spec in ROUTE_FAMILIES.items():
        count = sum(1 for keyword in spec["keywords"] if str(keyword).lower() in text)
        if count:
            hits[family] = count
    return hits


def is_noise(text: str) -> tuple[bool, list[str]]:
    hits = [keyword for keyword in NOISE_KEYWORDS if keyword in text]
    return bool(hits), hits


def has_domain_anchor(text: str) -> bool:
    return any(anchor in text for anchor in DOMAIN_ANCHORS)


def task_anchor_count(text: str) -> int:
    return sum(1 for anchor in DOMAIN_ANCHORS if anchor in text)


def is_scholarly_source(source: str) -> bool:
    return source.lower().strip() in SCHOLARLY_SOURCES


def score_entry(entry: dict[str, Any], index: int) -> dict[str, Any]:
    text = text_for(entry)
    families = family_hits(text)
    noisy, noise_terms = is_noise(text)
    source = source_for(entry)
    evidence_type = evidence_type_for(entry)
    local_contract = is_local_contract_entry(entry)
    documentation = is_documentation_entry(entry)
    domain_anchor = has_domain_anchor(text)
    anchor_count = task_anchor_count(text)
    title_anchors = title_anchor_count(title_for(entry), set(DOMAIN_ANCHORS))
    content_has_strong_task_overlap = anchor_count >= max(MIN_ROUTE_RELEVANCE_FOR_STRONG + 3, 5)
    score = float(entry.get("retention_score") or entry.get("retrieval_score") or 0.0)
    score += STRONG_SOURCE_BONUS.get(source, 0.0)
    score += min(4.0, sum(families.values()) * 0.8)
    if local_contract:
        score += 3.0
    if documentation:
        score += 1.5
    if noisy:
        score -= 4.0
    if noisy and not families:
        score -= 2.0
    if is_scholarly_source(source) and not domain_anchor:
        score -= 3.0
    if is_scholarly_source(source) and noisy and not domain_anchor:
        score -= 2.0
    if not families and not local_contract:
        score -= 1.5
    if anchor_count < MIN_ROUTE_RELEVANCE_FOR_STRONG and not local_contract:
        score -= 4.0
    score += min(4.0, anchor_count * 0.6)
    if explicit_offtask_marker(text):
        score -= 8.0

    rejected = (
        score < 1.0
        or (noisy and score < 3.0)
        or (is_scholarly_source(source) and not domain_anchor)
        or (anchor_count < MIN_ROUTE_RELEVANCE_FOR_STRONG and not local_contract and not documentation)
        or explicit_offtask_marker(text)
        or (is_scholarly_source(source) and title_anchors == 0 and noisy and not content_has_strong_task_overlap)
    )
    reason = ""
    if rejected:
        reason = "low route relevance"
        if noise_terms:
            reason += f"; noise terms: {', '.join(noise_terms)}"
        if is_scholarly_source(source) and not domain_anchor:
            reason += "; missing LM/training domain anchor"
        if anchor_count < MIN_ROUTE_RELEVANCE_FOR_STRONG and not local_contract:
            reason += "; insufficient task-anchor overlap"
        if explicit_offtask_marker(text):
            reason += "; explicit off-task marker"
        if is_scholarly_source(source) and title_anchors == 0 and noisy and not content_has_strong_task_overlap:
            reason += "; title missing task-anchor overlap"
    return {
        "entry": entry,
        "evidence_id": entry_id(index, entry),
        "title": title_for(entry),
        "source": source,
        "evidence_type": evidence_type,
        "url": url_for(entry),
        "families": sorted(families, key=lambda family: (-families[family], family)),
        "score": round(score, 3),
        "rejected": rejected,
        "rejection_reason": reason,
        "noise_terms": noise_terms,
        "domain_anchor": domain_anchor,
        "task_anchor_count": anchor_count,
        "title_anchor_count": title_anchors,
    }


def select_balanced(scored: list[dict[str, Any]], min_per_family: int, max_per_family: int, max_total: int) -> list[dict[str, Any]]:
    accepted = [item for item in scored if not item["rejected"]]
    accepted.sort(key=lambda item: (-item["score"], item["title"]))
    selected: list[dict[str, Any]] = []
    selected_ids: set[str] = set()

    def add(item: dict[str, Any]) -> None:
        if item["evidence_id"] not in selected_ids and len(selected) < max_total:
            selected.append(item)
            selected_ids.add(item["evidence_id"])

    for family in ROUTE_FAMILIES:
        family_items = [item for item in accepted if family in item["families"]]
        for item in family_items[:min_per_family]:
            add(item)

    counts = family_counts(selected)
    for item in accepted:
        if item["evidence_id"] in selected_ids:
            continue
        if not item["families"]:
            continue
        if any(counts.get(family, 0) < max_per_family for family in item["families"]):
            add(item)
            counts = family_counts(selected)
        if len(selected) >= max_total:
            break

    return sorted(selected, key=lambda item: (-item["score"], item["title"]))


def family_counts(items: list[dict[str, Any]]) -> dict[str, int]:
    counts = {family: 0 for family in ROUTE_FAMILIES}
    for item in items:
        for family in item["families"]:
            if family in counts:
                counts[family] += 1
    return counts


def generic_allowed_surface(task_context: dict[str, Any] | None) -> str:
    task_context = task_context or {}
    allowed = task_context.get("allowed_edits")
    if isinstance(allowed, list) and allowed:
        rendered = [str(item) for item in allowed if str(item).strip()]
        if len(rendered) > 6:
            rendered = rendered[:6] + ["other explicitly allowed surfaces"]
        return ", ".join(rendered)
    if isinstance(allowed, str) and allowed.strip():
        return allowed.strip()
    return "the explicitly allowed local edit surface"


def context_guard_text(task_context: dict[str, Any] | None, key: str, fallback: str) -> str:
    task_context = task_context or {}
    value = task_context.get(key)
    if isinstance(value, list) and value:
        return ", ".join(str(item) for item in value)
    if isinstance(value, str) and value.strip():
        return value.strip()
    return fallback


def guard_sentence(*parts: str) -> str:
    cleaned = []
    for part in parts:
        text = part.strip() if part else ""
        if not text:
            continue
        if not text.endswith((".", "!", "?")):
            text += "."
        cleaned.append(text)
    if not cleaned:
        return ""
    return " ".join(cleaned)


def route_contract_lines(task_context: dict[str, Any] | None, row: dict[str, Any]) -> list[str]:
    task_context = task_context or {}
    forbidden = context_guard_text(
        task_context,
        "forbidden_edits",
        "evaluator, data, labels, metric parser, seeds, and budget",
    )
    benchmark = context_guard_text(task_context, "benchmark", "the local benchmark contract")
    task_regime = context_guard_text(task_context, "task_regime", "the local task regime")
    metric = context_guard_text(task_context, "metric", "the declared endpoint metric")
    success_rule = context_guard_text(task_context, "success_rule", "equal-budget downstream validation")
    budget = context_guard_text(task_context, "budget", "the fixed downstream budget")
    resource_limits = context_guard_text(task_context, "resource_limits", "the declared resource limits")
    execution_mode = infer_route_execution_mode(row, task_context)
    return [
        f"   - First implement: test `{row['family']}` with one minimal change on {generic_allowed_surface(task_context)}.",
        f"   - Required execution mode: `{execution_mode}`.",
        f"   - Feasible action surface: allowed surface: {generic_allowed_surface(task_context)}.",
        f"   - Edit guard: allowed={generic_allowed_surface(task_context)}; forbidden={guard_sentence(forbidden)}",
        f"   - Benchmark guard: metric={guard_sentence(metric, success_rule)} budget={guard_sentence(budget, resource_limits)} context={guard_sentence(benchmark, task_regime)}",
        "   - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms.",
        "   - Pivot rule: if invalid, crashes, exceeds budget, or loses under equal-budget validation, pivot or repair retrieval.",
        "   - Claim boundary: Evidence supports route priority only, not endpoint superiority; endpoint claims require downstream equal-budget replicated runs.",
    ]


def infer_route_execution_mode(row: dict[str, Any], task_context: dict[str, Any] | None = None) -> str:
    mechanisms = {str(item) for item in row.get("mechanisms", []) if str(item).strip()} if isinstance(row.get("mechanisms"), list) else set()
    text = " ".join(
        [
            str(row.get("family") or ""),
            str(row.get("label") or ""),
            str(row.get("prior") or ""),
            str(row.get("direction") or ""),
            str(row.get("risk") or ""),
            context_text(task_context or {}),
        ]
    ).lower()
    if "prompt_reasoning_strategy" in mechanisms or any(term in text for term in ["prompt", "few-shot", "few shot", "llm", "gpt", "reasoning", "abduction", "a2p", "model backend", "api"]):
        return "model_backed_reasoning"
    if any(term in mechanisms for term in {"model_structure_or_head", "optimizer_or_schedule", "batch_or_resource_allocation", "data_or_input_transformation", "feature_representation"}):
        if any(term in text for term in ["train", "training", "supervised", "classification", "regression", "fine-tune", "finetune", "lora", "checkpoint"]):
            return "training_or_finetuning"
    if any(term in text for term in ["download", "retrieval", "search", "database", "index", "crawl", "scrape", "knowledge base"]):
        return "retrieval_or_data_build"
    if "output_parsing_validation" in mechanisms or any(term in text for term in ["parser", "schema", "json", "validator", "validation"]):
        return "programmatic_validation"
    if "algorithm_or_heuristic" in mechanisms or any(term in text for term in ["solver", "compiler", "engine", "heuristic", "algorithm"]):
        return "external_solver_or_algorithm"
    return "artifact_backed_experiment"


def execution_artifacts_for_mode(mode: str) -> list[str]:
    return {
        "model_backed_reasoning": ["model_config.json", "raw_model_outputs.jsonl", "parse_report.json", "prediction_or_result_file"],
        "training_or_finetuning": ["train_config.json", "training_log.txt", "checkpoint_or_adapter_manifest.json", "evaluation_report.json"],
        "retrieval_or_data_build": ["source_manifest.json", "download_or_query_log.jsonl", "dedup_or_filter_report.json", "dataset_or_index_manifest.json"],
        "programmatic_validation": ["validation_report.json", "schema_or_contract_tests.txt", "before_after_artifact_manifest.json"],
        "external_solver_or_algorithm": ["solver_config.json", "solver_trace.jsonl", "output_validation_report.json"],
        "artifact_backed_experiment": ["implementation_trace.md", "changed_files_manifest.json", "validation_report.json", "result_summary.json"],
    }.get(mode, ["implementation_trace.md", "validation_report.json", "result_summary.json"])


def forbidden_shortcuts_for_mode(mode: str) -> list[str]:
    generic = [
        "Do not claim the preferred route was executed unless the required artifacts exist.",
        "Do not change evaluator, data, metric parser, budget, or hidden-reference access rules to satisfy the route.",
    ]
    if mode == "model_backed_reasoning":
        return [
            "Do not replace required model-backed reasoning with deterministic keyword or regex rules without a downgrade record.",
            "Do not report a heuristic proxy as the same route family; label it as a downgrade or separate route.",
            *generic,
        ]
    if mode == "training_or_finetuning":
        return [
            "Do not report configuration-only changes as training unless logs and checkpoints/adapters are produced.",
            "Do not reuse stale checkpoints without a manifest that records provenance and compatibility.",
            *generic,
        ]
    if mode == "retrieval_or_data_build":
        return [
            "Do not summarize external resources without a source manifest and retrieval log.",
            "Do not use unversioned downloaded data as endpoint evidence.",
            *generic,
        ]
    return generic


def build_route_execution_contract(row: dict[str, Any], rank: int, task_context: dict[str, Any] | None = None) -> dict[str, Any]:
    mode = infer_route_execution_mode(row, task_context)
    route_id = str(row.get("route_id") or f"{row.get('family', 'unknown')}_{rank - 1}")
    return {
        "contract_version": ROUTE_EXECUTION_CONTRACT_VERSION,
        "route_id": route_id,
        "required_execution_mode": mode,
        "required_artifacts": execution_artifacts_for_mode(mode),
        "downgrade_policy": {
            "allowed_without_review": False,
            "requires_new_route_label": True,
            "required_record_fields": [
                "original_required_execution_mode",
                "proxy_execution_mode",
                "downgrade_reason",
                "missing_required_artifacts",
                "expected_metric_risk",
            ],
        },
        "forbidden_shortcuts": forbidden_shortcuts_for_mode(mode),
        "audit_questions": [
            "Did the implementation produce every required artifact before endpoint scoring?",
            "If execution was downgraded, is the downgrade labeled as a separate route with an explicit reason?",
            "Can an auditor distinguish route selection, route execution, and endpoint outcome evidence?",
        ],
    }


def render_execution_contract_summary(route_rows: list[dict[str, Any]], task_context: dict[str, Any] | None = None) -> list[str]:
    if not route_rows:
        return []
    contract = build_route_execution_contract(route_rows[0], 1, task_context)
    artifacts = [str(item) for item in contract.get("required_artifacts", []) if str(item).strip()]
    shortcuts = [str(item) for item in contract.get("forbidden_shortcuts", []) if str(item).strip()]
    downgrade = contract.get("downgrade_policy") if isinstance(contract.get("downgrade_policy"), dict) else {}
    return [
        "",
        "## Execution contract",
        "",
        f"- Required execution mode: `{contract['required_execution_mode']}`.",
        f"- Required artifacts: {', '.join(artifacts)}.",
        (
            "- Downgrade rule: do not substitute a weaker proxy as the same route; "
            f"new route label required={bool(downgrade.get('requires_new_route_label'))}; "
            f"allowed_without_review={bool(downgrade.get('allowed_without_review'))}."
        ),
        *[f"- Forbidden shortcut: {item}" for item in shortcuts[:4]],
    ]


def using_lm_route_pack() -> bool:
    return any(family in ROUTE_FAMILIES for family in ["attention_kv", "optimizer_schedule", "batch_update_frequency", "value_embedding_optimizer"])


def route_execution_family_count(route_rows: list[dict[str, Any]]) -> int:
    return len({str(row.get("family")) for row in route_rows if row.get("family")})


def forbidden_surface_text(task_context: dict[str, Any] | None) -> str:
    task_context = task_context or {}
    forbidden = task_context.get("forbidden_edits")
    if isinstance(forbidden, list) and forbidden:
        return ", ".join(str(item) for item in forbidden if str(item).strip())
    if isinstance(forbidden, str) and forbidden.strip():
        return forbidden.strip()
    if using_lm_route_pack():
        return "data, evaluator, tokenizer, metric parser, launcher, seed derivation, and budget"
    return "data, evaluator, labels, hidden test answers, metric parser, launcher, seed derivation, and budget"


def search_order_contract_lines(route_rows: list[dict[str, Any]]) -> list[str]:
    lines = [
        "- First use the task context, local artifacts, and retained evidence to judge route fit; do not follow generic literature popularity without a task-specific mechanism match.",
        "- Start with one minimal, auditable change on the allowed task surface; keep the first round tied to explicit evidence IDs.",
    ]
    if using_lm_route_pack():
        lines.extend(
            [
                "- If no task-context override exists, first test broad mechanism or framework-level changes that can alter the optimization frontier when allowed by the benchmark.",
                "- Avoid scalar fine-tuning until at least two distinct mechanism families have been tested.",
            ]
        )
    else:
        lines.extend(
            [
                "- Treat documentation and code evidence as implementation support, not proof that the route will beat the endpoint metric.",
            ]
        )
    family_count = route_execution_family_count(route_rows)
    if family_count >= 3:
        lines.append("- In the first 10 valid rounds, cover at least three route families unless one route has a clear best-so-far mechanism.")
    elif family_count >= 2:
        lines.append("- In the first 10 valid rounds, cover both route families before repeating minor variants unless the primary route has a clear best-so-far mechanism.")
    else:
        lines.append("- If only one executable route family is retained, refine it only with concrete benchmark feedback or repair retrieval before broad exploration.")
    lines.append("- Do not use current control-arm or treatment-arm endpoint results to reorder route families during brief compilation.")
    return lines


def avoid_or_require_lines(
    source_failure_count: int,
    context_notes: list[str] | None,
    task_context: dict[str, Any] | None,
) -> list[str]:
    lines = [
        "- Use one reversible allowed-surface mechanism per candidate.",
        f"- Do not edit forbidden task surfaces: {forbidden_surface_text(task_context)}.",
        "- Do not keep weak variants alive without a concrete new mechanism or validation failure.",
    ]
    if using_lm_route_pack():
        lines[1:1] = [
            "- Avoid broad architecture rewrites, weight tying, EMA evaluation swaps, new dependencies, evaluator changes, tokenizer changes, or data changes unless a prior benchmark round shows a specific need.",
            "- Avoid increasing `DEVICE_BATCH_SIZE` unless a local memory check or prior same-budget run shows it fits; prefer reducing effective batch or accumulation for batch-route tests.",
        ]
    else:
        lines[1:1] = [
            "- Avoid adding a new training pipeline, model architecture, or dependency unless the task context explicitly allows it.",
            "- Avoid optimizing GPU utilization as a goal by itself; the endpoint metric and valid scored rounds are the objective.",
        ]
    if context_notes and any("default configuration anchor" in note.lower() for note in context_notes):
        lines.extend(
            [
                "- Default configuration anchor: baseline/capacity recovery means returning to the current task default/reference configuration, not increasing model size beyond it.",
                "- Do not increase `DEPTH`, width, parameter count, or model size in early rounds unless prior same-budget local evidence already shows the larger candidate is feasible and better.",
                "- If a previous branch reduced architecture capacity, capacity recovery means reverting that reduction toward the default architecture, not exceeding the default architecture.",
            ]
        )
    if source_failure_count:
        lines.append(f"- Current source-failure caveat: `{source_failure_count}` source failure(s) were carried from review; do not use those failed sources as route support.")
    if context_notes:
        lines.append("- Do not override task-context risk policy with generic scholarly priors.")
    return lines


def portfolio_policy_lines(route_rows: list[dict[str, Any]]) -> list[str]:
    family_count = route_execution_family_count(route_rows)
    lines = [
        "- Pre-register route-family allocation; do not reorder it using current ablation endpoint results.",
        "- This is a leakage-free plan: it uses retained evidence, task context, and pre-run constraints rather than current ablation endpoint outcomes.",
    ]
    for index, row in enumerate(route_rows[:4], start=1):
        lines.append(
            f"- Slot {index}: `{row['family']}` / {row['label']} / score={row['score']}; test one minimal, reversible mechanism on the allowed surface."
        )
    if family_count >= 3:
        lines.append("- Use at least three route families in the first 10 valid rounds unless one family produces a clear best-so-far improvement and the next patch changes a concrete mechanism.")
    elif family_count >= 2:
        lines.append("- Use both pre-registered route families in the first 10 valid rounds unless the primary route produces a clear best-so-far improvement and the next patch changes a concrete mechanism.")
    else:
        lines.append("- Do not invent additional route families in the first 10 rounds; if the only retained route stalls, repair evidence retrieval or run explicitly exploratory rounds.")
    lines.append("- Do not spend more than two consecutive valid rounds on one route family without a clear best-so-far result.")
    return lines


def round_policy_lines(route_rows: list[dict[str, Any]]) -> list[str]:
    family_count = route_execution_family_count(route_rows)
    lines = [
        "- Round 1: test the primary route with the smallest reversible patch that satisfies the task-context risk policy.",
        "- After each scored candidate, choose refine, repair, pivot, or abandon from benchmark feedback, task constraints, and resource limits.",
    ]
    if family_count >= 2:
        lines.append("- Round 2: if Round 1 improves, test one mechanism-level refinement; if it loses or crashes, pivot to the highest distinct secondary family.")
        if using_lm_route_pack():
            lines.append("- Rounds 3-10: maintain route-family diversity; do not run a scalar-only local search for more than two consecutive valid rounds.")
            lines.append("- Round 10+: refine the best mechanism family, but keep one exploratory slot for a distinct macro or mid-level route when progress stalls.")
        else:
            lines.append("- Rounds 3-10: cover the pre-registered route families before repeating minor variants; keep route changes tied to measured feedback.")
            lines.append("- Round 10+: refine the best mechanism family, but keep one exploratory slot for a distinct retained route when progress stalls.")
    else:
        lines.append("- Round 2: if Round 1 improves, test one mechanism-level refinement; if it loses or crashes, repair retrieval or switch to explicitly exploratory execution.")
        lines.append("- Rounds 3+: continue only when each candidate changes a concrete mechanism or addresses a measured validation failure; otherwise repair the evidence pool.")
    return lines


def is_train_py_only_context(task_context: dict[str, Any] | None) -> bool:
    text = context_text(task_context or {})
    return "train.py" in text and any(term in text for term in ["train.py only", "allowed_edits", "allowed edits", "only"])


def contextual_direction(family: str, direction: str, task_context: dict[str, Any] | None) -> str:
    if is_train_py_only_context(task_context):
        return direction
    surface = generic_allowed_surface(task_context)
    replacements = {
        "attention_kv": f"Modify attention geometry, head granularity, GQA/MQA, KV sharing, or attention-window pattern only within the allowed surface: {surface}. Preserve evaluator, data, tokenizer, seeds, and budget.",
        "optimizer_schedule": f"Change optimizer or scheduler constants/functions only within the allowed surface: {surface}. Preserve metric parsing, data, launcher semantics, seeds, and budget.",
        "batch_update_frequency": f"Change effective batch, gradient accumulation, or update frequency only within the allowed surface: {surface}. Prefer memory-safe reductions before per-device batch increases.",
        "value_embedding_optimizer": f"Change optimizer grouping or optimizer choice for embeddings/value-like matrices only within the allowed surface: {surface}. Preserve data, evaluator, and budget.",
        "local_constraints": f"Use local code and task documentation to keep all proposals within the allowed surface: {surface}.",
        "implementation_feasibility": f"Translate implementation hints into minimal, auditable patches within the allowed surface: {surface}; keep source class labels visible.",
    }
    return replacements.get(family, direction)


def feedback_is_leakage_safe(local_feedback: dict[str, Any] | None) -> bool:
    if not local_feedback:
        return False
    provenance = str(local_feedback.get("provenance") or local_feedback.get("scope") or local_feedback.get("source") or "").lower()
    explicit = local_feedback.get("leakage_safe")
    if explicit is True:
        return True
    safe_terms = ["pre-registered", "preregistered", "preexisting", "prior pilot", "external", "historical", "before current ablation"]
    unsafe_terms = ["current run", "current ablation", "matched control", "control arm", "treatment underperforms", "seed60", "seed61"]
    return any(term in provenance for term in safe_terms) and not any(term in provenance for term in unsafe_terms)


def parse_optional_float(value: object) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def reliability_weight_for_delta(delta: float, reliability_score: float | None) -> float:
    if reliability_score is None or delta == 0.0:
        return 1.0
    reliability = max(-1.0, min(1.0, reliability_score))
    alignment = reliability if delta > 0 else -reliability
    if alignment >= 0:
        return 1.0 + 0.5 * alignment
    return max(0.25, 1.0 + alignment)


def feedback_base_delta(row: dict[str, Any]) -> float:
    outcome = str(row.get("outcome") or "").lower()
    instruction = str(row.get("instruction") or "").lower()
    delta = 0.0
    if any(term in outcome for term in ["positive", "win", "strong", "promising"]):
        delta += 18.0
    if any(term in outcome for term in ["negative", "weak", "regress", "mixed", "crash", "unstable"]):
        delta -= 22.0
    if any(term in instruction for term in ["do not repeat", "avoid", "delay", "do not force", "do not keep refining"]):
        delta -= 14.0
    if any(term in instruction for term in ["early fallback", "prefer", "keep", "prioritize"]):
        delta += 8.0
    return delta


def feedback_target_families(row: dict[str, Any]) -> set[str]:
    family = str(row.get("family") or "").strip()
    row_mechanisms = {str(item) for item in row.get("mechanisms", []) if str(item).strip()} if isinstance(row.get("mechanisms"), list) else set()
    target_families = {family} if family in ROUTE_FAMILIES else set()
    if row_mechanisms:
        for candidate_family, spec in ROUTE_FAMILIES.items():
            if row_mechanisms & set(mechanism_tags_for_family(candidate_family, spec)):
                target_families.add(candidate_family)
    return target_families


def feedback_adjustment_records(local_feedback: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not feedback_is_leakage_safe(local_feedback):
        return []
    rows = local_feedback.get("route_family_feedback") or [] if isinstance(local_feedback, dict) else []
    if not isinstance(rows, list):
        return []
    records: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        target_families = feedback_target_families(row)
        if not target_families:
            continue
        base_delta = feedback_base_delta(row)
        reliability_score = parse_optional_float(row.get("mechanism_reliability_score"))
        reliability_weight = reliability_weight_for_delta(base_delta, reliability_score)
        scaled_delta = base_delta * reliability_weight
        for target_family in sorted(target_families):
            records.append(
                {
                    "feedback_family": str(row.get("family") or "").strip(),
                    "target_family": target_family,
                    "variant": str(row.get("variant") or "unspecified_variant"),
                    "outcome": str(row.get("outcome") or "unknown_outcome"),
                    "instruction": str(row.get("instruction") or ""),
                    "mechanisms": list(row.get("mechanisms") or []) if isinstance(row.get("mechanisms"), list) else [],
                    "base_delta": round(base_delta, 3),
                    "reliability_weight": round(reliability_weight, 3),
                    "scaled_delta": round(scaled_delta, 3),
                    "mechanism_reliability_score": reliability_score,
                    "mechanism_reliability_evidence_count": int(row.get("mechanism_reliability_evidence_count") or 0),
                }
            )
    return records


def feedback_score_adjustments(local_feedback: dict[str, Any] | None) -> dict[str, float]:
    adjustments: dict[str, float] = {}
    for record in feedback_adjustment_records(local_feedback):
        target_family = str(record.get("target_family") or "")
        if target_family:
            adjustments[target_family] = adjustments.get(target_family, 0.0) + float(record.get("scaled_delta") or 0.0)
    return adjustments


def static_context_score_adjustments(task_context: dict[str, Any] | None) -> dict[str, float]:
    text = context_text(task_context or {})
    if not text:
        return {}
    adjustments: dict[str, float] = {}
    short_fixed = is_short_fixed_budget_training_context(task_context or {})
    if short_fixed:
        if any(term in text for term in ["wall-clock", "wall clock", "300s", "timeout", "fixed-time", "fixed time"]):
            adjustments["batch_update_frequency"] = adjustments.get("batch_update_frequency", 0.0) + 18.0
            adjustments["optimizer_schedule"] = adjustments.get("optimizer_schedule", 0.0) + 10.0
        if any(term in text for term in ["train.py", "allowed_edits", "allowed edits", "optimizer", "schedule"]):
            adjustments["optimizer_schedule"] = adjustments.get("optimizer_schedule", 0.0) + 6.0
            adjustments["value_embedding_optimizer"] = adjustments.get("value_embedding_optimizer", 0.0) + 4.0
        if any(term in text for term in ["memory", "oom", "vram", "out of memory", "gpu memory"]):
            adjustments["batch_update_frequency"] = adjustments.get("batch_update_frequency", 0.0) - 16.0
            adjustments["attention_kv"] = adjustments.get("attention_kv", 0.0) - 8.0
    return adjustments


def review_score_adjustments(review_constraints: dict[str, Any] | None) -> dict[str, float]:
    adjustments: dict[str, float] = {}
    if not review_constraints:
        return adjustments
    text = " ".join(
        str(item)
        for item in (review_constraints.get("required_edits") or []) + (review_constraints.get("review_comments") or [])
    ).lower()
    if not text:
        return adjustments

    actionable_markers = ["actionable", "first route", "first routes", "use first", "prioritize", "prefer"]
    if any(marker in text for marker in actionable_markers):
        if any(term in text for term in ["batch", "update-frequency", "update frequency", "gradient accumulation", "microbatch"]):
            adjustments["batch_update_frequency"] = adjustments.get("batch_update_frequency", 0.0) + 28.0
        if any(term in text for term in ["lr schedule", "learning rate", "schedule", "warmdown", "cooldown", "cosine"]):
            adjustments["optimizer_schedule"] = adjustments.get("optimizer_schedule", 0.0) + 20.0
        if any(term in text for term in ["value embedding", "embedding optimizer", "parameter group"]):
            adjustments["value_embedding_optimizer"] = adjustments.get("value_embedding_optimizer", 0.0) + 12.0
        if any(term in text for term in ["attention", "gqa", "mqa", "kv-sharing", "kv sharing", "head geometry"]):
            adjustments["attention_kv"] = adjustments.get("attention_kv", 0.0) + 12.0

    caution_markers = ["higher-risk", "higher risk", "delay", "avoid", "require local", "require benchmark", "after local"]
    if any(marker in text for marker in caution_markers):
        if any(term in text for term in ["architecture", "attention", "gqa", "mqa", "kv-sharing", "kv sharing"]):
            adjustments["attention_kv"] = adjustments.get("attention_kv", 0.0) - 18.0
        if any(term in text for term in ["optimizer rewrite", "optimizer rewrites"]):
            adjustments["value_embedding_optimizer"] = adjustments.get("value_embedding_optimizer", 0.0) - 8.0
    return adjustments


def route_scores(
    selected: list[dict[str, Any]],
    rejected_count: int,
    task_context: dict[str, Any] | None = None,
    local_feedback: dict[str, Any] | None = None,
    review_constraints: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    counts = family_counts(selected)
    feedback_adjustments = feedback_score_adjustments(local_feedback)
    review_adjustments = review_score_adjustments(review_constraints)
    static_adjustments = static_context_score_adjustments(task_context)
    rows: list[dict[str, Any]] = []
    for family, spec in ROUTE_FAMILIES.items():
        if family in {"implementation_feasibility", "local_constraints"}:
            continue
        evidence_items = [item for item in selected if family in item["families"]]
        if not evidence_items:
            continue
        evidence_score = sum(float(item["score"]) for item in evidence_items)
        score = DEFAULT_FAMILY_PRIORITY.get(family, 50) + 2.0 * counts.get(family, 0) + min(10.0, evidence_score / 2.0)
        score += feedback_adjustments.get(family, 0.0)
        score += review_adjustments.get(family, 0.0)
        score += static_adjustments.get(family, 0.0)
        if rejected_count:
            score -= min(8.0, rejected_count * 0.5)
        rows.append(
            {
                "family": family,
                "label": str(spec["label"]),
                "mechanisms": mechanism_tags_for_family(family, spec),
                "mechanism_evidence": mechanism_evidence_for_family(family, spec),
                "score": round(score, 3),
                "evidence_ids": [item["evidence_id"] for item in evidence_items[:4]],
                "prior": str(spec["route_prior"]),
                "direction": contextual_direction(family, str(spec["train_py_direction"]), task_context),
                "risk": str(spec["risk"]),
                "local_feedback_adjustment": round(feedback_adjustments.get(family, 0.0), 3),
                "review_adjustment": round(review_adjustments.get(family, 0.0), 3),
                "static_context_adjustment": round(static_adjustments.get(family, 0.0), 3),
            }
        )
    return sorted(rows, key=lambda row: (-float(row["score"]), str(row["family"])))


def load_task_context(task_root: Path) -> dict[str, Any]:
    json_path = task_root / "task_context.json"
    if json_path.is_file():
        try:
            payload = json.loads(json_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            return {
                "parse_error": f"Could not parse task_context.json: {exc}",
                "raw_text": json_path.read_text(encoding="utf-8", errors="replace"),
            }
        return payload if isinstance(payload, dict) else {"raw_text": json.dumps(payload, ensure_ascii=False)}

    md_path = task_root / "task_context.md"
    if md_path.is_file():
        return {"raw_text": md_path.read_text(encoding="utf-8", errors="replace")}
    return {}


def context_text(task_context: dict[str, Any]) -> str:
    values: list[str] = []

    def collect(value: Any) -> None:
        if isinstance(value, dict):
            for nested in value.values():
                collect(nested)
        elif isinstance(value, list):
            for nested in value:
                collect(nested)
        elif value is not None:
            values.append(str(value))

    collect(task_context)
    return " ".join(values).lower()


def normalize_context_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def local_contract_text(task: str, task_context: dict[str, Any], registry: list[dict[str, Any]]) -> str:
    local_text = " ".join(
        text_for(entry)
        for entry in registry
        if is_local_contract_entry(entry)
    )
    return " ".join([task, context_text(task_context), local_text]).lower()


def infer_metric_direction(metric: str, success_rule: str) -> str:
    text = f"{metric} {success_rule}".lower()
    if any(term in text for term in ["lower is better", "minimize", "decrease", "smaller is better"]):
        return "lower"
    if any(term in text for term in ["higher is better", "maximize", "increase", "beat", "accuracy", "auc", "f1", "spearman"]):
        return "higher"
    return "unknown"


def infer_execution_mode(task: str, task_context: dict[str, Any], registry: list[dict[str, Any]]) -> str:
    text = local_contract_text(task, task_context, registry)
    allowed_text = " ".join(normalize_context_list(task_context.get("allowed_edits"))).lower()
    regime_text = str(task_context.get("task_regime") or "").lower()
    surface_text = f"{allowed_text} {regime_text}"
    prompt_surface = contains_any_marker(
        surface_text,
        ["prompt", "parser", "api", "backend", "inference", "few-shot", "few shot", "tool selection", "tool-call", "tool call"],
    )
    supervised_surface = contains_any_marker(
        surface_text,
        ["featurizer", "feature engineering", "forecasting", "time series model", "model head", "augmentation", "classifier", "regression", "classification"],
    )
    code_surface = contains_any_marker(
        surface_text,
        ["solver code", "program", "source code", "algorithmic", "heuristic", "solver", "data cleaning script", "cleaning script", "preprocessing pipeline", "schema validator"],
    )
    if code_surface:
        return "program_or_script_patch"
    if prompt_surface:
        return "prompt_or_inference"
    if has_lm_training_marker(text):
        return "lm_training"
    if supervised_surface:
        return "supervised_modeling"
    if has_non_lm_task_marker(text):
        return "task_specific_dynamic"
    return "unknown"


def domain_pack_for_profile(profile: dict[str, Any]) -> str:
    execution_mode = str(profile.get("execution_mode") or "")
    if execution_mode == "lm_training":
        return "lm_static_pack"
    return "dynamic_task_derived"


def profile_confidence(task_context: dict[str, Any], registry: list[dict[str, Any]]) -> str:
    required_fields = ["benchmark", "metric", "budget", "allowed_edits", "forbidden_edits"]
    supplied = sum(1 for field in required_fields if task_context.get(field))
    local_contracts = sum(
        1
        for entry in registry
        if is_local_contract_entry(entry)
    )
    if supplied >= 4 and local_contracts >= 1:
        return "high"
    if supplied >= 2 or local_contracts >= 1:
        return "medium"
    return "low"


def profile_field_sources(task_context: dict[str, Any]) -> dict[str, str]:
    sources: dict[str, str] = {}
    for key in [
        "objective",
        "benchmark",
        "metric",
        "budget",
        "resource_limits",
        "task_regime",
        "allowed_edits",
        "forbidden_edits",
        "success_rule",
    ]:
        context_key = "task_objective" if key == "objective" else key
        value = task_context.get(context_key)
        present = bool(normalize_context_list(value)) if key in {"allowed_edits", "forbidden_edits"} else bool(str(value or "").strip())
        sources[key] = "task_context" if present else "missing"
    sources["metric_direction"] = "derived_from_metric_and_success_rule"
    sources["execution_mode"] = "derived_from_task_profile_surfaces"
    sources["domain_pack"] = "derived_from_execution_mode"
    return sources


def missing_core_profile_fields(task_context: dict[str, Any]) -> list[str]:
    missing: list[str] = []
    for key in PROFILE_CORE_FIELDS:
        value = task_context.get(key)
        present = bool(normalize_context_list(value)) if key in {"allowed_edits", "forbidden_edits"} else bool(str(value or "").strip())
        if not present:
            missing.append(key)
    return missing


def profile_repair_actions(missing_fields: list[str]) -> list[str]:
    hints = {
        "benchmark": "Add `benchmark` describing the task, split regime, and evaluator scope.",
        "metric": "Add `metric` with direction, for example `accuracy, higher is better` or `loss, lower is better`.",
        "budget": "Add `budget` with rounds, time, token, API, or compute limits.",
        "allowed_edits": "Add `allowed_edits` listing the exact surfaces the downstream agent may modify.",
        "forbidden_edits": "Add `forbidden_edits` listing labels, evaluator, data, test set, budget, and sibling-run outputs that must not be touched.",
    }
    return [hints[field] for field in missing_fields if field in hints]


def suggested_context_value(field: str, task: str, task_context: dict[str, Any], registry: list[dict[str, Any]]) -> Any:
    if field == "benchmark":
        for entry in registry:
            if is_local_contract_entry(entry):
                return f"TODO: summarize benchmark contract from `{title_for(entry)}`."
        return f"TODO: describe the benchmark for `{task}`."
    if field == "metric":
        local_text = local_contract_text(task, task_context, registry)
        if "accuracy" in local_text:
            return "TODO: specify accuracy metric and direction, e.g. `accuracy, higher is better`."
        if "loss" in local_text or "bpb" in local_text or "perplexity" in local_text:
            return "TODO: specify loss-like metric and direction, e.g. `loss, lower is better`."
        return "TODO: specify endpoint metric and direction."
    if field == "budget":
        return "TODO: specify rounds, wall-clock, token/API, or compute budget."
    if field == "allowed_edits":
        return ["TODO: list exact files/components/parameters the downstream agent may change"]
    if field == "forbidden_edits":
        return ["labels", "evaluator", "test set", "data split", "budget", "sibling run outputs"]
    return "TODO"


def build_task_context_repair(task: str, task_context: dict[str, Any], registry: list[dict[str, Any]], task_profile: dict[str, Any]) -> dict[str, Any]:
    missing_fields = list(task_profile.get("missing_core_fields") or [])
    suggested_patch = {
        field: suggested_context_value(field, task, task_context, registry)
        for field in missing_fields
    }
    blocking_fields = sorted(set(missing_fields) & {"metric", "budget", "allowed_edits", "forbidden_edits"})
    return {
        "contract_version": TASK_CONTEXT_REPAIR_VERSION,
        "status": "needs_context_repair" if missing_fields else "ok",
        "profile_confidence": task_profile.get("profile_confidence"),
        "execution_mode": task_profile.get("execution_mode"),
        "domain_pack": task_profile.get("domain_pack"),
        "missing_core_fields": missing_fields,
        "blocking_fields_for_verified_policy": blocking_fields,
        "repair_actions": list(task_profile.get("repair_actions") or []),
        "suggested_task_context_patch": suggested_patch,
        "note": "Fill the suggested patch in task_context.json, rerun policy-bundle, then rerun profile-quality and brief-quality.",
    }


def build_task_profile(task: str, task_context: dict[str, Any], registry: list[dict[str, Any]]) -> dict[str, Any]:
    metric = str(task_context.get("metric") or "").strip()
    success_rule = str(task_context.get("success_rule") or "").strip()
    missing_fields = missing_core_profile_fields(task_context)
    profile = {
        "contract_version": TASK_PROFILE_VERSION,
        "objective": str(task_context.get("task_objective") or task).strip(),
        "benchmark": str(task_context.get("benchmark") or "").strip(),
        "metric": metric,
        "metric_direction": infer_metric_direction(metric, success_rule),
        "budget": str(task_context.get("budget") or "").strip(),
        "resource_limits": str(task_context.get("resource_limits") or "").strip(),
        "task_regime": str(task_context.get("task_regime") or "").strip(),
        "allowed_edits": normalize_context_list(task_context.get("allowed_edits")),
        "forbidden_edits": normalize_context_list(task_context.get("forbidden_edits")),
        "success_rule": success_rule,
        "evidence_count": len(registry),
        "local_contract_count": sum(
            1
            for entry in registry
            if is_local_contract_entry(entry)
        ),
        "profile_confidence": profile_confidence(task_context, registry),
        "field_sources": profile_field_sources(task_context),
        "missing_core_fields": missing_fields,
        "repair_actions": profile_repair_actions(missing_fields),
    }
    profile["execution_mode"] = infer_execution_mode(task, task_context, registry)
    profile["domain_pack"] = domain_pack_for_profile(profile)
    return profile


def build_task_contract(task: str, task_context: dict[str, Any], task_profile: dict[str, Any], task_context_repair: dict[str, Any]) -> dict[str, Any]:
    missing_fields = list(task_profile.get("missing_core_fields") or [])
    blocking_fields = list(task_context_repair.get("blocking_fields_for_verified_policy") or [])
    allowed_edits = normalize_context_list(task_profile.get("allowed_edits"))
    forbidden_edits = normalize_context_list(task_profile.get("forbidden_edits"))
    contract_complete = not missing_fields and not blocking_fields
    return {
        "contract_version": TASK_CONTRACT_VERSION,
        "status": "ok" if contract_complete else "needs_context_repair",
        "objective": str(task_profile.get("objective") or task).strip(),
        "benchmark": str(task_profile.get("benchmark") or "").strip(),
        "metric": str(task_profile.get("metric") or "").strip(),
        "metric_direction": str(task_profile.get("metric_direction") or "unknown").strip(),
        "budget": str(task_profile.get("budget") or "").strip(),
        "resource_limits": str(task_profile.get("resource_limits") or "").strip(),
        "task_regime": str(task_profile.get("task_regime") or "").strip(),
        "allowed_edits": allowed_edits,
        "forbidden_edits": forbidden_edits,
        "success_rule": str(task_profile.get("success_rule") or "").strip(),
        "execution_mode": str(task_profile.get("execution_mode") or "").strip(),
        "domain_pack": str(task_profile.get("domain_pack") or "").strip(),
        "valid_run_contract": {
            "must_optimize_declared_metric": bool(str(task_profile.get("metric") or "").strip()),
            "must_preserve_budget": bool(str(task_profile.get("budget") or "").strip()),
            "must_stay_within_allowed_edits": bool(allowed_edits),
            "must_avoid_forbidden_edits": bool(forbidden_edits),
            "must_report_invalid_runs": True,
        },
        "pivot_contract": {
            "pivot_on": [
                "invalid_candidate",
                "crash_or_dependency_failure",
                "budget_or_resource_violation",
                "no_equal_budget_improvement",
            ],
            "do_not_repeat_failed_mechanism_without_new_evidence": True,
        },
        "missing_core_fields": missing_fields,
        "blocking_fields_for_verified_policy": blocking_fields,
        "claim_boundary": "Task contract defines execution validity and comparability only; it is not endpoint evidence.",
        "source": "task_context_and_task_profile",
    }


def is_short_fixed_budget_training_context(task_context: dict[str, Any]) -> bool:
    text = context_text(task_context)
    if not text:
        return False
    training = any(
        term in text
        for term in [
            "train-from-scratch",
            "train from scratch",
            "training from scratch",
            "short training",
            "fixed-budget training",
            "fixed budget training",
        ]
    )
    fixed_budget = any(term in text for term in ["fixed budget", "same budget", "equal budget", "wall-clock", "wall clock", "300s", "timeout"])
    return training and fixed_budget


def capacity_guardrail_notes(task_context: dict[str, Any]) -> list[str]:
    if not is_short_fixed_budget_training_context(task_context):
        return []
    return [
        "Default configuration anchor: interpret baseline or capacity recovery as returning to the current task default/reference configuration, not increasing model size beyond that anchor.",
        "Do not increase `DEPTH`, width, parameter count, or model size in early rounds unless prior same-budget local evidence already shows the larger candidate is feasible and better.",
        "If a previous branch reduced architecture capacity, capacity recovery means reverting that reduction toward the default architecture; it does not mean exceeding the default architecture.",
    ]


def has_memory_pressure_context(task_context: dict[str, Any]) -> bool:
    text = context_text(task_context)
    return any(term in text for term in ["memory", "oom", "vram", "out of memory", "gpu memory"])


def task_context_notes(task_context: dict[str, Any]) -> list[str]:
    if not task_context:
        return []
    notes = [
        "Task context is a project-understanding contract: use it to interpret which retained evidence is applicable, feasible, and comparable for this specific task.",
        "Do not apply a literature-backed method just because it is popular; explain why its assumptions match the benchmark regime, metric, budget, allowed edit surface, and local constraints.",
    ]
    if any(task_context.get(key) for key in ["known_baseline", "prior_results", "local_feedback", "failure_modes"]):
        notes.append("When prior local results or failure modes are supplied, use them as diagnostic context for route fit, not as hard-coded endpoint proof.")
    if task_context.get("risk_policy"):
        notes.append("Apply the supplied risk policy as a guardrail: high-risk or resource-sensitive methods need a safe, reversible first test and an explicit fallback.")
    notes.extend(capacity_guardrail_notes(task_context))
    if is_short_fixed_budget_training_context(task_context):
        notes.extend(
            [
                "Memory-safe first-patch rule: OOM-invalid candidates count as wasted search budget, so any batch/update-frequency route must begin with a lower-memory microbatch probe rather than retaining or increasing the default microbatch.",
                "For batch/update routes, do not set or retain `DEVICE_BATCH_SIZE=128` unless local memory evidence shows the candidate fits; prefer a lower-memory microbatch such as 64 or smaller and adjust effective batch through accumulation if needed.",
            ]
        )
    return notes


def rerank_routes_for_task_context(route_rows: list[dict[str, Any]], task_context: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    if not task_context:
        return route_rows, []
    notes = task_context_notes(task_context)
    contextualized: list[dict[str, Any]] = []
    for original in route_rows:
        row = dict(original)
        row["prior"] = (
            str(row["prior"])
            + " Before using this route, check that its evidence assumptions match the task context and that the first patch is within the allowed edit surface and resource budget."
        )
        row["risk"] = (
            str(row["risk"])
            + " If task-context constraints indicate a mismatch, downgrade this route or convert it into a small feasibility probe; the first implementation should be a safe, reversible first test."
        )
        if is_short_fixed_budget_training_context(task_context):
            row["risk"] = (
                str(row["risk"])
                + " In short fixed-budget train-from-scratch regimes, do not treat baseline or capacity recovery as a license to increase depth, width, parameter count, or model size beyond the task default."
            )
        if row.get("family") == "batch_update_frequency" and is_short_fixed_budget_training_context(task_context):
            row["prior"] = (
                str(row["prior"])
                + " In short fixed-budget training, this route is a feasibility-first probe rather than a default-large-batch recommendation."
            )
            row["direction"] = (
                str(row["direction"])
                + " Do not set or retain `DEVICE_BATCH_SIZE=128` for a batch/update route unless a local memory check proves it fits; prefer a lower-memory microbatch such as 64 or smaller, and change effective batch through accumulation only if the benchmark permits it."
            )
            row["risk"] = (
                str(row["risk"])
                + " OOM-invalid candidates count as wasted search budget; if the first batch probe OOMs, demote this family and pivot instead of repairing minor variants."
            )
        contextualized.append(row)
    return sorted(contextualized, key=lambda row: (-float(row["score"]), str(row["family"]))), notes


def render_task_context(task_context: dict[str, Any], context_notes: list[str]) -> list[str]:
    if not task_context:
        return []
    lines = ["## Task context override", ""]
    parse_error = str(task_context.get("parse_error") or "").strip()
    if parse_error:
        lines.append(f"- Context parse warning: {parse_error}")
    for key in [
        "benchmark",
        "metric",
        "budget",
        "task_regime",
        "allowed_edits",
        "forbidden_edits",
        "known_baseline",
        "prior_results",
        "failure_modes",
        "risk_policy",
        "method_preferences",
        "resource_limits",
        "desired_brief_style",
        "success_rule",
    ]:
        value = task_context.get(key)
        if value is None:
            continue
        rendered = json.dumps(value, ensure_ascii=False, sort_keys=True) if isinstance(value, (list, dict)) else str(value)
        lines.append(f"- `{key}`: {rendered}")
    raw_text = str(task_context.get("raw_text") or "").strip()
    if raw_text and not any(key in task_context for key in ["benchmark", "metric", "budget", "task_regime"]):
        compact = re.sub(r"\s+", " ", raw_text)
        lines.append(f"- `raw_text`: {compact[:800]}")
    extra_notes = [
        note
        for note in context_notes
    ]
    if extra_notes:
        lines.extend(["", "### Context-derived route policy", ""])
        for note in extra_notes:
            lines.append(f"- {note}")
    lines.append("")
    return lines


def selected_entries_by_id(selected: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    for item in selected:
        evidence_id = str(item.get("evidence_id") or "").strip()
        entry = item.get("entry") if isinstance(item.get("entry"), dict) else {}
        if evidence_id and isinstance(entry, dict):
            rows[evidence_id] = entry
    return rows


def route_implication_rows(
    selected: list[dict[str, Any]],
    evidence_ids: list[str] | None = None,
) -> list[tuple[str, str]]:
    allowed = {str(item).strip() for item in (evidence_ids or []) if str(item).strip()}
    rows: list[tuple[str, str]] = []
    seen: set[str] = set()
    for item in selected:
        evidence_id = str(item.get("evidence_id") or "").strip()
        if allowed and evidence_id not in allowed:
            continue
        entry = item.get("entry") if isinstance(item.get("entry"), dict) else {}
        implication = str(
            entry.get("route_implication") or entry.get("decision_relevance") or entry.get("core_finding") or ""
        ).strip()
        if not evidence_id or not implication:
            continue
        normalized = re.sub(r"\s+", " ", implication).strip().rstrip(".")
        key = normalized.lower()
        if key in seen:
            continue
        seen.add(key)
        rows.append((evidence_id, normalized))
    return rows


def evidence_context_text(selected: list[dict[str, Any]], task_context: dict[str, Any] | None) -> str:
    values: list[str] = []
    if isinstance(task_context, dict):
        for key in ["benchmark", "metric", "task_regime", "allowed_edits", "forbidden_edits", "success_rule"]:
            value = task_context.get(key)
            if value is not None:
                values.append(json.dumps(value, ensure_ascii=False) if isinstance(value, (list, dict)) else str(value))
    for item in selected:
        entry = item.get("entry") if isinstance(item.get("entry"), dict) else {}
        for key in ["title", "abstract", "abstract_excerpt", "route_implication", "decision_relevance", "core_finding"]:
            value = entry.get(key)
            if isinstance(value, str) and value.strip():
                values.append(value.strip())
    return " ".join(values)


def extract_split_names(selected: list[dict[str, Any]], task_context: dict[str, Any] | None) -> list[str]:
    text = evidence_context_text(selected, task_context)
    if "split" not in text.lower():
        return []
    names: list[str] = []
    for sentence in re.split(r"[.\n;]+", text):
        if "split" not in sentence.lower():
            continue
        for match in re.findall(r"\b[A-Z][A-Za-z0-9]+(?:[-_][A-Z][A-Za-z0-9]+)+\b", sentence):
            rendered = match.replace("_", "-")
            if rendered not in names:
                names.append(rendered)
        split_match = re.search(r"\bsplits?\b(?!-)", sentence, flags=re.I)
        if not split_match:
            continue
        prefix = sentence[: split_match.start()]
        prefix = prefix[-120:]
        for raw in re.split(r",|\band\b|/|\+", prefix):
            candidate = raw.strip(" :()[]")
            candidate = re.sub(r"^(keep|track|compare|for|on|across|between|the)\s+", "", candidate, flags=re.I)
            if not candidate or len(candidate) > 48:
                continue
            if candidate.lower() in {"use", "use a", "a", "split", "splits"}:
                continue
            if not re.search(r"[A-Z][A-Za-z0-9]", candidate):
                continue
            if re.search(r"\b(benchmark|contract|metric|accuracy|agent|failure|attribution)\b", candidate, flags=re.I):
                continue
            if candidate not in names:
                names.append(candidate)
    return names[:6]


def extract_prediction_fields(selected: list[dict[str, Any]], task_context: dict[str, Any] | None) -> list[str]:
    text = evidence_context_text(selected, task_context)
    field_candidates: list[str] = []
    for sentence in re.split(r"[.\n;]+", text):
        lowered = sentence.lower()
        if not any(marker in lowered for marker in ["prediction", "output", "schema", "row", "include", "validator"]):
            continue
        for match in re.findall(r"\b`?([A-Za-z][A-Za-z0-9_]*_[A-Za-z0-9_]+|file|case_id|id)`?\b", sentence):
            field = match.strip()
            if field and field not in field_candidates:
                field_candidates.append(field)
    return field_candidates[:8]


def inferred_prediction_unit(
    selected: list[dict[str, Any]],
    task_context: dict[str, Any] | None,
    fields: list[str],
) -> str:
    text = evidence_context_text(selected, task_context).lower()
    field_text = " ".join(fields).lower()
    if "step" in field_text or "step_accuracy" in text or "step index" in text or "step-level" in text:
        return "step"
    if "agent" in field_text or "responsible agent" in text:
        return "agent"
    if "class" in field_text or "classification" in text:
        return "class"
    if "score" in field_text or "regression" in text:
        return "score"
    return "prediction target"


def allowed_artifact_parts(task_context: dict[str, Any] | None) -> list[str]:
    allowed = generic_allowed_surface(task_context)
    lowered = allowed.lower()
    parts: list[str] = []
    if any(term in lowered for term in ["prompt", "reasoning", "template"]):
        parts.append("reasoning prompt or procedure")
    if any(term in lowered for term in ["script", "inference", "solver"]):
        parts.append("task-specific inference script")
    if any(term in lowered for term in ["parser", "parse", "output"]):
        parts.append("prediction parser")
    if any(term in lowered for term in ["validator", "validation", "schema"]):
        parts.append("no-label output validator")
    if any(term in lowered for term in ["backend", "api", "model"]):
        parts.append("backend choice within budget")
    return parts


def split_implication_clauses(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text).strip().rstrip(".")
    if ":" in text:
        prefix, suffix = text.split(":", 1)
        if len(prefix) <= 120:
            text = suffix.strip()
    text = re.sub(r"^(use|every route must|the downstream route must)\s+", "", text, flags=re.I)
    pieces = re.split(
        r";|,\s+(?=(?:and\s+)?(?:infer|define|predict|select|produce|keep|translate|include|validate|normalize|implement|test|build|emit|check|optimize)\b)|\s+and\s+(?=(?:infer|define|predict|select|produce|keep|translate|include|validate|normalize|implement|test|build|emit|check|optimize)\b)",
        text,
        flags=re.I,
    )
    clauses: list[str] = []
    for piece in pieces:
        clause = piece.strip(" .")
        clause = re.sub(r"^(and|then)\s+", "", clause, flags=re.I)
        if not clause:
            continue
        if len(clause) < 8:
            continue
        clauses.append(clause[0].upper() + clause[1:])
    return clauses


def operational_recipe_steps(
    selected: list[dict[str, Any]],
    task_context: dict[str, Any] | None,
    implication_rows: list[tuple[str, str]],
    prediction_fields: list[str],
    prediction_unit: str,
) -> list[str]:
    text = evidence_context_text(selected, task_context).lower()
    steps: list[str] = []
    if prediction_unit == "step" and any(term in text for term in ["visible", "step index", "step localization", "step-level"]):
        steps.append("Build an ordered visible step table before selecting the final step.")
    elif prediction_unit != "prediction target":
        steps.append(f"List the visible candidate {prediction_unit}s before selecting the final {prediction_unit}.")

    clause_rows: list[str] = []
    for _, implication in implication_rows:
        for clause in split_implication_clauses(implication):
            if any(existing.lower() == clause.lower() for existing in clause_rows):
                continue
            clause_rows.append(clause)

    def recipe_priority(clause: str) -> tuple[int, str]:
        lowered = clause.lower()
        priority_patterns = [
            (0, ["infer hidden root cause", "infer"]),
            (1, ["minimal corrective action", "define"]),
            (2, ["prevents the failure", "prevent the failure", "predict whether"]),
            (3, ["selecting the responsible step", "select the responsible"]),
            (4, ["optimize step localization", "step localization"]),
            (5, ["one prediction per visible case", "one row per visible case"]),
            (6, ["validator", "validation", "malformed", "missing cases"]),
            (7, ["parser normalization", "parser"]),
            (8, ["split behavior", "split-specific"]),
        ]
        for priority, patterns in priority_patterns:
            if any(pattern in lowered for pattern in patterns):
                return priority, lowered
        return 50, lowered

    for clause in sorted(clause_rows, key=recipe_priority):
        lowered = clause.lower()
        if any(existing.lower().rstrip(".") == lowered for existing in steps):
            continue
        steps.append(clause + ".")
        if len(steps) >= 7:
            break

    if prediction_fields and not any("schema" in step.lower() or "row" in step.lower() for step in steps):
        steps.append(f"Emit the prediction schema exactly: {', '.join(prediction_fields)}.")
    if any(term in text for term in ["validator", "validation", "malformed", "missing cases", "missing case"]):
        if not any("validator" in step.lower() for step in steps):
            steps.append("Run a no-label validator before hidden scoring; reject missing, malformed, or duplicate rows.")
    return steps[:7]


def build_operational_first_patch(
    selected: list[dict[str, Any]],
    route_rows: list[dict[str, Any]],
    task_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not route_rows:
        return {}
    primary = route_rows[0]
    primary_ids = [str(item).strip() for item in primary.get("evidence_ids", []) if str(item).strip()]
    primary_id_set = set(primary_ids)
    primary_family = str(primary.get("family") or "").strip()
    primary_selected = [
        item
        for item in selected
        if str(item.get("evidence_id") or "").strip() in primary_id_set or primary_family in (item.get("families") or [])
    ] or selected
    implication_rows = route_implication_rows(primary_selected) or route_implication_rows(selected)
    prediction_fields = extract_prediction_fields(primary_selected, task_context)
    split_names = extract_split_names(primary_selected, task_context)
    prediction_unit = inferred_prediction_unit(primary_selected, task_context, prediction_fields)
    artifact_parts = allowed_artifact_parts(task_context)
    recipe_steps = operational_recipe_steps(primary_selected, task_context, implication_rows, prediction_fields, prediction_unit)
    if not implication_rows and not prediction_fields and not artifact_parts and not recipe_steps:
        return {}
    return {
        "contract_version": OPERATIONAL_FIRST_PATCH_VERSION,
        "route_family": primary_family,
        "route_label": str(primary.get("label") or ""),
        "supporting_evidence_ids": primary_ids,
        "expected_artifact_parts": artifact_parts,
        "prediction_fields": prediction_fields,
        "prediction_unit": prediction_unit,
        "split_names": split_names,
        "evidence_actions": [
            {
                "evidence_id": evidence_id,
                "action": implication,
            }
            for evidence_id, implication in implication_rows[:5]
        ],
        "recipe_steps": recipe_steps,
        "scope_guard": "Test one minimal, reversible candidate; do not combine it with unrelated mechanisms.",
        "claim_boundary": "Operational first patch is a route-fit prior, not endpoint evidence.",
    }


def render_operational_first_patch(plan: dict[str, Any]) -> list[str]:
    if not plan:
        return []
    route_family = str(plan.get("route_family") or "primary_route")
    artifact_parts = [str(item) for item in plan.get("expected_artifact_parts", []) if str(item).strip()] if isinstance(plan.get("expected_artifact_parts"), list) else []
    prediction_fields = [str(item) for item in plan.get("prediction_fields", []) if str(item).strip()] if isinstance(plan.get("prediction_fields"), list) else []
    split_names = [str(item) for item in plan.get("split_names", []) if str(item).strip()] if isinstance(plan.get("split_names"), list) else []
    supporting_ids = [str(item) for item in plan.get("supporting_evidence_ids", []) if str(item).strip()] if isinstance(plan.get("supporting_evidence_ids"), list) else []
    evidence_actions = plan.get("evidence_actions") if isinstance(plan.get("evidence_actions"), list) else []
    recipe_steps = [str(item) for item in plan.get("recipe_steps", []) if str(item).strip()] if isinstance(plan.get("recipe_steps"), list) else []

    lines = [
        "## Operational first patch",
        "",
        f"- Round 1 should test `{route_family}` with one minimal, reversible candidate; do not combine it with unrelated mechanisms.",
    ]
    if supporting_ids:
        lines.append(f"- Supporting evidence IDs: {', '.join(supporting_ids)}.")
    if artifact_parts:
        lines.append(f"- Expected artifact: {', '.join(artifact_parts)}.")
    if prediction_fields:
        lines.append(f"- Prediction contract: one row per visible case with fields `{', '.join(prediction_fields)}`.")
    if split_names:
        lines.append(f"- Split handling: keep separate diagnostics for {', '.join(split_names)}; if scores diverge, change the weaker split first.")
    if evidence_actions:
        lines.extend(["", "### Evidence-derived actions", ""])
        for action in evidence_actions[:5]:
            if not isinstance(action, dict):
                continue
            evidence_id = str(action.get("evidence_id") or "evidence")
            implication = str(action.get("action") or "")
            if not implication:
                continue
            lines.append(f"- {evidence_id}: {compact_audit_text(implication, 220)}.")
    if recipe_steps:
        lines.extend(["", "### Round-1 execution recipe", ""])
        for index, step in enumerate(recipe_steps, 1):
            rendered = step.rstrip(".") + "."
            lines.append(f"{index}. {rendered}")
    lines.append("")
    return lines


def extract_source_failure_count(review_constraints: dict[str, Any]) -> int:
    text = " ".join(str(item) for item in (review_constraints.get("required_edits") or []) + (review_constraints.get("review_comments") or []))
    match = re.search(r"(\d+)\s+source failures?", text, flags=re.I)
    return int(match.group(1)) if match else 0


def build_review_status(review_constraints: dict[str, Any]) -> dict[str, Any]:
    sources = [str(item) for item in (review_constraints.get("sources") or []) if str(item).strip()]
    reviewer_type = str(review_constraints.get("reviewer_type") or "").strip()
    required_edits = [str(item) for item in (review_constraints.get("required_edits") or []) if str(item).strip()]
    review_comments = [str(item) for item in (review_constraints.get("review_comments") or []) if str(item).strip()]
    verified_policy_ready = bool(sources)
    return {
        "contract_version": REVIEW_STATUS_VERSION,
        "status": "ok" if verified_policy_ready else "missing_review",
        "review_bridge_required": True,
        "verified_policy_ready": verified_policy_ready,
        "sources": sources,
        "reviewer_type": reviewer_type or ("proxy_model_review" if "proxy_review_response.json" in sources else "unspecified"),
        "required_edit_count": len(required_edits),
        "review_comment_count": len(review_comments),
        "claim_boundary": (
            "Unreviewed briefs are provisional and must not be treated as verified-policy treatment artifacts."
            if not verified_policy_ready
            else "Review bridge exists; endpoint claims still require downstream equal-budget runs."
        ),
    }


def render_ranked_route_plan(
    route_rows: list[dict[str, Any]],
    source_failure_count: int,
    context_notes: list[str] | None = None,
    task_context: dict[str, Any] | None = None,
) -> list[str]:
    if not route_rows:
        return [
            "## Strong route plan",
            "",
            "`no_strong_route_available`",
            "",
            "- No executable route family has enough retained evidence for a strong recommendation.",
            "- Run retrieval repair or use explicitly exploratory execution; do not present a preferred route.",
        ]
    primary = route_rows[0]
    secondary = route_rows[1:3]
    lower_priority = route_rows[3:]
    portfolio_rows = route_rows[:4]
    lines = [
        "## Strong route plan",
        "",
        "### Search order contract",
        "",
        "- Primary route means the highest combined route score after relevance filtering, task-fit checks, and review constraints.",
        *search_order_contract_lines(route_rows),
        "",
        "### Primary route",
        "",
        f"1. **{primary['label']}** (`{primary['family']}`, score={primary['score']})",
        f"   - Why first: {primary['prior']}",
        f"   - Concrete action surface: {primary['direction']}",
        f"   - Evidence IDs: {', '.join(primary['evidence_ids']) or 'local/task evidence only'}",
        *route_contract_lines(task_context, primary),
        f"   - Risk guardrail: {primary['risk']}",
        "",
    ]
    if secondary:
        lines.extend(["### Secondary routes", ""])
        for index, row in enumerate(secondary, 2):
            lines.extend(
                [
                    f"{index}. **{row['label']}** (`{row['family']}`, score={row['score']})",
                    f"   - Use when: the primary route is invalid, crashes, or loses under equal-budget validation.",
                    f"   - Concrete action surface: {row['direction']}",
                    f"   - Evidence IDs: {', '.join(row['evidence_ids']) or 'local/task evidence only'}",
                    *route_contract_lines(task_context, row),
                    f"   - Risk guardrail: {row['risk']}",
                ]
            )
    if lower_priority:
        lines.extend(["", "### Lower-priority exploratory routes", ""])
        for row in lower_priority:
            lines.append(f"- {row['label']} (`{row['family']}`): defer unless primary/secondary routes fail cleanly; risk: {row['risk']}")
    elif not secondary:
        lines.extend(["### Secondary routes", "", "- No secondary or exploratory route cleared evidence scoring."])
    lines.extend(["", "### Avoid or require strong local evidence", ""])
    lines.extend(avoid_or_require_lines(source_failure_count, context_notes, task_context))
    lines.extend(["", "### First-10-round portfolio", ""])
    lines.extend(portfolio_policy_lines(portfolio_rows))
    lines.extend(["", "### Round policy", ""])
    lines.extend(round_policy_lines(route_rows))
    return lines


def policy_pivot_rules(route_rows: list[dict[str, Any]]) -> list[str]:
    if not route_rows:
        return [
            "No strong route is available; repair retrieval, collect better task-local evidence, or run explicitly exploratory execution.",
            "Do not present a preferred route until at least one executable route family has retained evidence.",
        ]
    rules: list[Any] = [
        "Start with the primary route only if its assumptions match the task context, allowed edit surface, resource limits, and metric contract.",
        "After each valid benchmark result, use measured feedback to refine, repair, pivot, or abandon the current route.",
    ]
    for index, row in enumerate(route_rows[:-1]):
        from_route = str(row.get("family") or "").strip()
        to_route = str(route_rows[index + 1].get("family") or "").strip()
        if not from_route or not to_route:
            continue
        rules.append(
            {
                "from_route": from_route,
                "to_route": to_route,
                "condition": {
                    "type": "no_improvement",
                    "description": "Pivot if the current route is invalid, crashes, exceeds budget, or loses under equal-budget validation.",
                },
                "priority": index + 1,
            }
        )
    if using_lm_route_pack():
        rules.insert(2, "Do not spend more than two consecutive valid rounds on scalar-only tuning or one route family without a clear best-so-far result.")
    else:
        rules.insert(2, "Do not spend more than two consecutive valid rounds on one route family without a clear best-so-far result.")
    return rules


def policy_avoid_list(source_failure_count: int, task_context: dict[str, Any] | None = None) -> list[str]:
    avoid = [
        f"Do not edit forbidden task surfaces: {forbidden_surface_text(task_context)}.",
        "Do not treat literature, GitHub, or documentation evidence as endpoint proof.",
        "Do not change multiple mechanisms in one candidate unless the benchmark explicitly asks for a combined route.",
        "Do not keep repairing weak variants after a route family has failed under the benchmark.",
    ]
    if not using_lm_route_pack():
        avoid.append("Do not optimize GPU utilization as a standalone objective; prioritize valid scored rounds and the declared endpoint metric.")
    if source_failure_count:
        avoid.append("Do not use failed or degraded sources to increase route priority.")
    return avoid


def policy_claim_boundaries() -> list[str]:
    return [
        "Evidence supports route priority only, not endpoint superiority.",
        "Endpoint claims require downstream equal-budget replicated runs.",
        "Proxy review is not independent human validation.",
        "The downstream agent remains free to optimize and must evaluate changes through the benchmark.",
    ]


def policy_evidence_type(value: Any) -> str:
    evidence_type = str(value or "").strip()
    if evidence_type in POLICY_EVIDENCE_TYPES:
        return evidence_type
    if evidence_type in {"project_documentation", "official_documentation", "technical_documentation", "github", "github_project_page"}:
        return "implementation"
    if evidence_type in {"limitation", "risk", "failure", "failure_mode"}:
        return "limitation"
    if evidence_type in {"contradiction", "negative", "counterevidence"}:
        return "contradiction"
    return "support"


def policy_evidence_card_type_fields(item: dict[str, Any]) -> dict[str, str]:
    source_type = str(item.get("evidence_type") or "").strip()
    normalized = policy_evidence_type(source_type)
    fields = {"evidence_type": normalized}
    if source_type and source_type != normalized:
        fields["evidence_subtype"] = source_type
    return fields


def selected_evidence_cards(selected: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cards: list[dict[str, Any]] = []
    for item in selected:
        entry = item.get("entry") if isinstance(item.get("entry"), dict) else {}
        card = {
            "evidence_id": item["evidence_id"],
            "title": item["title"],
            "source": item["source"],
            **policy_evidence_card_type_fields(item),
            "route_families": item["families"],
            "score": item["score"],
            "url": item["url"],
            "task_anchor_count": item["task_anchor_count"],
        }
        if isinstance(entry, dict) and isinstance(entry.get("attribute_tree"), dict):
            card["attribute_tree"] = entry["attribute_tree"]
        cards.append(card)
    return cards


def rejected_evidence_cards(rejected: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "evidence_id": item["evidence_id"],
            "title": item["title"],
            "source": item["source"],
            **policy_evidence_card_type_fields(item),
            "route_families": item["families"],
            "score": item["score"],
            "rejection_reason": item["rejection_reason"],
            "noise_terms": item["noise_terms"],
            "task_anchor_count": item["task_anchor_count"],
        }
        for item in rejected
    ]


def evidence_metric_hypothesis(
    item: dict[str, Any],
    mechanisms: list[str],
    task_context: dict[str, Any],
    task_profile: dict[str, Any],
) -> str:
    entry = item.get("entry") if isinstance(item.get("entry"), dict) else {}
    metric = str(task_profile.get("metric") or task_context.get("metric") or "the declared benchmark metric").strip()
    direction = str(task_profile.get("metric_direction") or task_context.get("metric_direction") or "unknown").strip()
    route_implication = str(entry.get("route_implication") or entry.get("decision_relevance") or "").strip()
    prefix = metric_hypothesis_prefix(metric, direction)
    if route_implication:
        return (
            f"{prefix}; "
            f"route implication: {compact_audit_text(route_implication, 160)}"
        )
    rendered_mechanisms = ", ".join(mechanisms) if mechanisms else "task_specific_mechanism"
    clean_metric = metric.strip().rstrip(".")
    return f"Test whether {rendered_mechanisms} changes {clean_metric}{metric_direction_phrase(clean_metric, direction)} under the task contract."


def evidence_applicability_conditions(
    item: dict[str, Any],
    task_context: dict[str, Any],
    task_profile: dict[str, Any],
) -> list[str]:
    conditions: list[str] = []
    benchmark = str(task_profile.get("benchmark") or task_context.get("benchmark") or "").strip()
    if benchmark:
        conditions.append(f"Benchmark matches: {benchmark}")
    metric = str(task_profile.get("metric") or task_context.get("metric") or "").strip()
    if metric:
        conditions.append(f"Metric remains: {metric}")
    budget = str(task_profile.get("budget") or task_context.get("budget") or "").strip()
    if budget:
        conditions.append(f"Budget remains: {budget}")
    allowed_surface = generic_allowed_surface(task_context)
    if allowed_surface:
        conditions.append(f"Implementation must stay within: {allowed_surface}")
    if is_local_contract_entry(item.get("entry") if isinstance(item.get("entry"), dict) else {}):
        conditions.append("Use as benchmark-contract evidence, not endpoint-improvement evidence.")
    elif is_documentation_entry(item.get("entry") if isinstance(item.get("entry"), dict) else {}):
        conditions.append("Use as implementation-feasibility evidence, not endpoint-improvement evidence.")
    if not conditions:
        conditions.append("Apply only after verifying task, metric, budget, and allowed edit surface.")
    return conditions


def evidence_failure_conditions(
    item: dict[str, Any],
    mechanisms: list[str],
    task_context: dict[str, Any],
) -> list[str]:
    entry = item.get("entry") if isinstance(item.get("entry"), dict) else {}
    failures: list[str] = []
    if "task_specific_mechanism" in mechanisms:
        failures.append("Only task-specific keyword overlap was found; require manual review or stronger evidence before route promotion.")
    if is_local_contract_entry(entry):
        failures.append("Invalid if used as method-performance evidence rather than a benchmark constraint.")
    if is_documentation_entry(entry):
        failures.append("Invalid if treated as proof of endpoint improvement rather than implementation feasibility.")
    forbidden = task_context.get("forbidden_edits") if isinstance(task_context, dict) else None
    if isinstance(forbidden, list) and forbidden:
        failures.append("Invalid if candidate edits touch forbidden surfaces: " + ", ".join(str(item) for item in forbidden[:6]))
    elif isinstance(forbidden, str) and forbidden.strip():
        failures.append("Invalid if candidate edits touch forbidden surfaces: " + forbidden.strip())
    failures.append("Pivot if equal-budget benchmark feedback is invalid, neutral, or negative for this mechanism.")
    return failures


def metric_direction_phrase(metric: str, direction: str) -> str:
    direction = direction.strip().lower()
    if not direction or direction == "unknown":
        return ""
    metric_lower = metric.lower()
    if direction in {"higher", "lower"} and (
        f"{direction} is better" in metric_lower
        or f"{direction}-is-better" in metric_lower
        or f"{direction} better" in metric_lower
    ):
        return ""
    return f" in the {direction} direction"


def metric_hypothesis_prefix(metric: str, direction: str) -> str:
    clean_metric = metric.strip().rstrip(".")
    return f"Test whether the evidence mechanism changes {clean_metric}{metric_direction_phrase(clean_metric, direction)} under the task contract"


def build_evidence_mechanism_cards(
    selected: list[dict[str, Any]],
    task_context: dict[str, Any],
    task_profile: dict[str, Any],
) -> list[dict[str, Any]]:
    cards: list[dict[str, Any]] = []
    for item in selected:
        entry = item.get("entry") if isinstance(item.get("entry"), dict) else {}
        family = str(item.get("families", ["evidence"])[0] if item.get("families") else "evidence")
        label = str(item.get("title") or entry.get("title") or item.get("evidence_id") or "Evidence")
        audit_rows = mechanism_audit_from_sources(
            family,
            label,
            mechanism_sources_from_evidence(entry),
        )
        mechanisms = mechanism_names_from_audit(audit_rows)
        type_fields = policy_evidence_card_type_fields(item)
        card = {
            "contract_version": EVIDENCE_MECHANISM_CARD_VERSION,
            "evidence_id": item["evidence_id"],
            "title": item["title"],
            "source": item["source"],
            **type_fields,
            "source_kind": source_kind_for(entry),
            "route_families": list(item.get("families") or []),
            "mechanisms": mechanisms,
            "mechanism_evidence": audit_rows,
            "applicability_conditions": evidence_applicability_conditions(item, task_context, task_profile),
            "metric_hypothesis": evidence_metric_hypothesis(item, mechanisms, task_context, task_profile),
            "edit_surface_hint": generic_allowed_surface(task_context),
            "failure_conditions": evidence_failure_conditions(item, mechanisms, task_context),
            "claim_boundary": "Mechanism card is route-fit evidence, not endpoint evidence.",
        }
        cards.append(card)
    return sorted(cards, key=lambda row: (str(row.get("evidence_id") or ""), str(row.get("title") or "")))


def render_evidence_mechanism_card_summary(cards: list[dict[str, Any]], limit: int = 8) -> list[str]:
    if not cards:
        return []
    lines = [
        "",
        "## Evidence mechanism cards",
        "",
        "- Use these cards to translate evidence into candidate mechanisms; they are route-fit priors, not endpoint claims.",
    ]
    for card in cards[:limit]:
        evidence_id = str(card.get("evidence_id") or "unknown")
        mechanisms = ", ".join(str(item) for item in card.get("mechanisms", []) if str(item).strip()) or "task_specific_mechanism"
        route_families = ", ".join(str(item) for item in card.get("route_families", []) if str(item).strip()) or "unclassified"
        metric_hypothesis = compact_audit_text(card.get("metric_hypothesis"), 150)
        failure_conditions = card.get("failure_conditions") if isinstance(card.get("failure_conditions"), list) else []
        failure = compact_audit_text(failure_conditions[0] if failure_conditions else "", 140)
        lines.append(f"- {evidence_id}: mechanisms={mechanisms}; route_families={route_families}.")
        if metric_hypothesis:
            lines.append(f"  - Metric hypothesis: {metric_hypothesis}")
        if failure:
            lines.append(f"  - Failure condition: {failure}")
    if len(cards) > limit:
        lines.append(f"- {len(cards) - limit} additional mechanism card(s) are available in `policy_ir.json` and `evidence_mechanism_cards.json`.")
    return lines


def render_route_evidence_mechanism_binding_summary(bindings: list[dict[str, Any]], limit: int = 4, links_per_route: int = 3) -> list[str]:
    if not bindings:
        return []
    lines = [
        "",
        "## Route-evidence mechanism bindings",
        "",
        "- Use these bindings to audit why a route is prioritized; they explain route-fit priors, not endpoint superiority.",
    ]
    for binding in bindings[:limit]:
        route_id = str(binding.get("route_id") or binding.get("family") or "unknown_route")
        rank = binding.get("rank")
        label = str(binding.get("label") or binding.get("family") or route_id)
        status = str(binding.get("status") or "unknown")
        evidence_ids = ", ".join(str(item) for item in binding.get("supporting_evidence_ids", []) if str(item).strip()) or "none"
        route_mechanisms = ", ".join(str(item) for item in binding.get("route_mechanisms", []) if str(item).strip()) or "none"
        linked_mechanisms = ", ".join(str(item) for item in binding.get("linked_mechanisms", []) if str(item).strip()) or "none"
        rank_text = f"rank={rank}, " if rank not in (None, "") else ""
        lines.append(
            f"- {route_id}: {rank_text}{label}; status={status}; supporting_evidence_ids={evidence_ids}; "
            f"route_mechanisms={route_mechanisms}; linked_mechanisms={linked_mechanisms}."
        )
        evidence_links = binding.get("evidence_links") if isinstance(binding.get("evidence_links"), list) else []
        for link in evidence_links[:links_per_route]:
            if not isinstance(link, dict):
                continue
            evidence_id = str(link.get("evidence_id") or "unknown_evidence")
            link_status = str(link.get("status") or "unknown")
            matched = ", ".join(str(item) for item in link.get("matched_route_mechanisms", []) if str(item).strip()) or "none"
            failure_conditions = link.get("failure_conditions") if isinstance(link.get("failure_conditions"), list) else []
            failure = compact_audit_text(failure_conditions[0] if failure_conditions else "", 120)
            link_line = f"  - {evidence_id}: status={link_status}; matched_mechanisms={matched}."
            if failure:
                link_line += f" First failure condition: {failure}"
            lines.append(link_line)
        if len(evidence_links) > links_per_route:
            lines.append(f"  - {len(evidence_links) - links_per_route} additional evidence link(s) are available in `route_evidence_mechanism_bindings.json`.")
    if len(bindings) > limit:
        lines.append(f"- {len(bindings) - limit} additional route binding(s) are available in `policy_ir.json` and `route_evidence_mechanism_bindings.json`.")
    return lines


def render_startup_route_binding_summary(bindings: list[dict[str, Any]], audit_name: str = AGENT_BRIEF_AUDIT_NAME) -> list[str]:
    if not bindings:
        return []
    binding = bindings[0]
    route_id = str(binding.get("route_id") or binding.get("family") or "primary_route")
    label = str(binding.get("label") or binding.get("family") or route_id)
    evidence_ids = ", ".join(str(item) for item in binding.get("supporting_evidence_ids", []) if str(item).strip()) or "none"
    mechanisms = ", ".join(str(item) for item in binding.get("linked_mechanisms", []) if str(item).strip())
    if not mechanisms:
        mechanisms = ", ".join(str(item) for item in binding.get("route_mechanisms", []) if str(item).strip()) or "none"
    return [
        "",
        "## Route-evidence mechanism bindings",
        "",
        f"- Primary binding: {route_id}; {label}; supporting_evidence_ids={evidence_ids}; linked_mechanisms={mechanisms}.",
        f"- Detailed mechanism cards and evidence-link audit are in `{audit_name}`, `policy_ir.json`, and `route_evidence_mechanism_bindings.json`.",
    ]


def render_evidence_trace_summary(selected: list[dict[str, Any]], audit_name: str = AGENT_BRIEF_AUDIT_NAME) -> list[str]:
    if not selected:
        return []
    lines = [
        "",
        "## Evidence trace",
        "",
        "- Startup evidence IDs:",
    ]
    for item in selected:
        title = compact_audit_text(item.get("title"), 110)
        lines.append(f"  - {item['evidence_id']}: {title}.")
    lines.append(f"- Full audit details are in `{audit_name}`; use `policy_ir.json` as the authoritative machine-readable policy.")
    return lines


def render_agent_brief_audit(
    task: str,
    selected: list[dict[str, Any]],
    coverage: dict[str, Any],
    review_constraints: dict[str, Any],
    task_context: dict[str, Any] | None = None,
    evidence_mechanism_cards: list[dict[str, Any]] | None = None,
    route_evidence_mechanism_bindings: list[dict[str, Any]] | None = None,
    review_status: dict[str, Any] | None = None,
) -> str:
    by_family = {family: [] for family in ROUTE_FAMILIES}
    for item in selected:
        for family in item.get("families", []):
            if family in by_family:
                by_family[family].append(item)

    lines = [
        "# Agent Brief Audit Appendix",
        "",
        f"Task: {task}",
        "",
        "This appendix preserves evidence, review, and mechanism audit details. It is not the startup control brief.",
        "",
        "## Route priors and evidence table",
        "",
        "| Route family | Evidence IDs | Prior | Feasible action surface | Main risk |",
        "|---|---|---|---|---|",
    ]
    for family, spec in ROUTE_FAMILIES.items():
        ids = ", ".join(item["evidence_id"] for item in by_family.get(family, [])[:4]) or "none"
        lines.append(
            "| {label} | {ids} | {prior} | {direction} | {risk} |".format(
                label=spec["label"],
                ids=ids,
                prior=spec["route_prior"],
                direction=contextual_direction(family, str(spec["train_py_direction"]), task_context or {}),
                risk=spec["risk"],
            )
        )

    lines.extend(["", "## Reviewed constraints", ""])
    review_status = review_status or {}
    if review_status:
        status = str(review_status.get("status") or "unknown")
        ready = "true" if review_status.get("verified_policy_ready") is True else "false"
        lines.append(f"- Review status: `{status}`; verified_policy_ready=`{ready}`.")
    sources = review_constraints.get("sources") or []
    reviewer_type = review_constraints.get("reviewer_type") or ("proxy_model_review" if "proxy_review_response.json" in sources else "unspecified")
    if sources:
        lines.append(f"- Review source files: {', '.join(str(source) for source in sources)}")
        lines.append(f"- Review type: {reviewer_type}")
        lines.append("- If review constraints identify small benchmark-valid routes as most actionable, use that review signal to rank route families before broad exploration.")
    else:
        lines.append("- No human/proxy review file was found; treat this as an unreviewed first-pass brief.")
    required_edits = review_constraints.get("required_edits") or []
    review_comments = review_constraints.get("review_comments") or []
    if required_edits:
        lines.append("- Required edits carried into execution:")
        for edit in required_edits:
            lines.append(f"  - {edit}")
    if review_comments:
        lines.append("- Review comments to preserve:")
        for comment in review_comments:
            lines.append(f"  - {comment}")
    if not required_edits and not review_comments:
        lines.append("- No explicit required edits or review comments were supplied.")

    lines.extend(["", "## Selected evidence", ""])
    for item in selected:
        families = ", ".join(item["families"]) or "unclassified"
        url = f" URL: {item['url']}" if item["url"] else ""
        lines.append(
            f"- {item['evidence_id']} [{item['source']} / {item['evidence_type']} / {families}] {item['title']}.{url}"
        )

    mechanism_lines = render_evidence_mechanism_card_summary(evidence_mechanism_cards or [], limit=max(8, len(evidence_mechanism_cards or [])))
    if mechanism_lines:
        lines.extend(mechanism_lines)
    binding_lines = render_route_evidence_mechanism_binding_summary(
        route_evidence_mechanism_bindings or [],
        limit=max(4, len(route_evidence_mechanism_bindings or [])),
        links_per_route=20,
    )
    if binding_lines:
        lines.extend(binding_lines)

    lines.extend(["", "## Coverage summary", ""])
    for family, count in coverage["selected_family_counts"].items():
        status = "covered" if count else "missing"
        lines.append(f"- {family}: {count} selected evidence item(s), {status}")
    if coverage["rejected_count"]:
        lines.append(f"- rejected noisy/low-relevance sources: {coverage['rejected_count']}")
    return "\n".join(lines) + "\n"


def policy_route_clusters(route_rows: list[dict[str, Any]], task_context: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    clusters: list[dict[str, Any]] = []
    for rank, row in enumerate(route_rows, start=1):
        evidence_ids = list(row.get("evidence_ids") or [])
        route_id = str(row.get("route_id") or f"{row.get('family', 'unknown')}_{rank - 1}")
        clusters.append(
            {
                "route_id": route_id,
                "rank": rank,
                "priority": rank,
                "family": row["family"],
                "label": row["label"],
                "mechanisms": list(row.get("mechanisms") or []),
                "mechanism_evidence": list(row.get("mechanism_evidence") or []),
                "score": row["score"],
                "supporting_evidence_ids": evidence_ids,
                "evidence_count": len(evidence_ids),
                "prior": row["prior"],
                "direction": row["direction"],
                "risk": row["risk"],
                "execution_contract": build_route_execution_contract({**row, "route_id": route_id}, rank, task_context),
                "adjustments": {
                    "local_feedback": row.get("local_feedback_adjustment", 0.0),
                    "review": row.get("review_adjustment", 0.0),
                    "static_context": row.get("static_context_adjustment", 0.0),
                },
            }
        )
    return clusters


def build_route_evidence_mechanism_bindings(
    route_rows: list[dict[str, Any]],
    evidence_mechanism_cards: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    card_index = {
        str(card.get("evidence_id") or ""): card
        for card in evidence_mechanism_cards
        if str(card.get("evidence_id") or "").strip()
    }
    bindings: list[dict[str, Any]] = []
    for rank, row in enumerate(route_rows, start=1):
        route_mechanisms = {str(item) for item in row.get("mechanisms", []) if str(item).strip()} if isinstance(row.get("mechanisms"), list) else set()
        evidence_ids = [str(item) for item in row.get("evidence_ids", []) if str(item).strip()] if isinstance(row.get("evidence_ids"), list) else []
        evidence_links: list[dict[str, Any]] = []
        linked_mechanisms: set[str] = set()
        for evidence_id in evidence_ids:
            card = card_index.get(evidence_id)
            if not card:
                evidence_links.append(
                    {
                        "evidence_id": evidence_id,
                        "status": "missing_mechanism_card",
                        "mechanisms": [],
                        "matched_route_mechanisms": [],
                        "metric_hypothesis": "",
                        "failure_conditions": [],
                    }
                )
                continue
            card_mechanisms = [str(item) for item in card.get("mechanisms", []) if str(item).strip()] if isinstance(card.get("mechanisms"), list) else []
            matched = sorted(route_mechanisms & set(card_mechanisms)) if route_mechanisms else card_mechanisms
            linked_mechanisms.update(matched or card_mechanisms)
            evidence_links.append(
                {
                    "evidence_id": evidence_id,
                    "status": "linked",
                    "mechanisms": card_mechanisms,
                    "matched_route_mechanisms": matched,
                    "metric_hypothesis": card.get("metric_hypothesis", ""),
                    "failure_conditions": list(card.get("failure_conditions", []) if isinstance(card.get("failure_conditions"), list) else []),
                }
            )
        missing_count = sum(1 for link in evidence_links if link.get("status") != "linked")
        bindings.append(
            {
                "contract_version": ROUTE_EVIDENCE_MECHANISM_BINDING_VERSION,
                "route_id": str(row.get("route_id") or f"{row.get('family', 'unknown')}_{rank - 1}"),
                "rank": rank,
                "family": str(row.get("family") or ""),
                "label": str(row.get("label") or ""),
                "supporting_evidence_ids": evidence_ids,
                "route_mechanisms": sorted(route_mechanisms),
                "linked_mechanisms": sorted(linked_mechanisms),
                "evidence_links": evidence_links,
                "status": "ok" if evidence_links and missing_count == 0 and linked_mechanisms else "needs_review",
                "claim_boundary": "Route-evidence mechanism bindings explain route-fit priors, not endpoint superiority.",
            }
        )
    return bindings


def build_mechanism_audit(route_rows: list[dict[str, Any]]) -> dict[str, Any]:
    route_families = {str(row.get("family")) for row in route_rows if row.get("family")}
    family_entries: list[dict[str, object]] = []
    for family, spec in ROUTE_FAMILIES.items():
        if family not in route_families:
            continue
        records = mechanism_evidence_for_family(family, spec)
        mechanisms = mechanism_names_from_audit(records)
        family_entries.append(
            {
                "family": family,
                "label": str(spec.get("label") or family),
                "executable_route": family not in SUPPORT_ROUTE_FAMILIES,
                "mechanisms": mechanisms,
                "canonical_mechanism_count": len([item for item in mechanisms if item != "task_specific_mechanism"]),
                "needs_review": any(bool(row.get("needs_review")) for row in records),
                "evidence": records,
            }
        )

    route_entries = [entry for entry in family_entries if str(entry.get("family")) in route_families]
    route_count = len(route_entries)
    canonical_route_count = sum(1 for entry in route_entries if int(entry.get("canonical_mechanism_count") or 0) > 0)
    task_specific_route_count = sum(1 for entry in route_entries if "task_specific_mechanism" in set(entry.get("mechanisms") or []))
    canonical_coverage = canonical_route_count / route_count if route_count else 1.0
    task_specific_ratio = task_specific_route_count / route_count if route_count else 0.0
    return {
        "contract_version": MECHANISM_AUDIT_VERSION,
        "status": "ok" if canonical_coverage >= 0.75 and task_specific_ratio <= 0.25 else "needs_review",
        "route_count": route_count,
        "canonical_route_count": canonical_route_count,
        "task_specific_route_count": task_specific_route_count,
        "canonical_coverage": round(canonical_coverage, 3),
        "task_specific_ratio": round(task_specific_ratio, 3),
        "fallback_policy": "Routes with task_specific_mechanism require context/evidence repair before being treated as transferable priors.",
        "families": family_entries,
    }


def negative_transfer_classification(record: dict[str, Any]) -> str:
    scaled_delta = float(record.get("scaled_delta") or 0.0)
    base_delta = float(record.get("base_delta") or 0.0)
    reliability = parse_optional_float(record.get("mechanism_reliability_score"))
    if scaled_delta < 0:
        if reliability is not None and reliability > 0 and abs(scaled_delta) > abs(base_delta):
            return "amplified_suppression_by_reliable_negative_history"
        if reliability is not None and reliability < 0:
            return "suppressed_by_negative_mechanism_reliability"
        return "suppressed_by_negative_history"
    if base_delta > 0 and scaled_delta < base_delta and reliability is not None and reliability < 0:
        return "positive_feedback_downweighted_by_negative_mechanism_reliability"
    if base_delta < 0 and scaled_delta > base_delta and reliability is not None and reliability < 0:
        return "negative_feedback_weakened_by_contradictory_mechanism_reliability"
    return "no_negative_transfer_signal"


def build_negative_transfer_diagnostics(
    local_feedback: dict[str, Any],
    route_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    route_rank = {
        str(row.get("family")): {
            "rank_after_adjustment": index,
            "score_after_adjustment": row.get("score"),
            "mechanisms": list(row.get("mechanisms") or []),
        }
        for index, row in enumerate(route_rows, start=1)
        if row.get("family")
    }
    ignored = bool(local_feedback) and not feedback_is_leakage_safe(local_feedback)
    if ignored:
        return {
            "contract_version": NEGATIVE_TRANSFER_DIAGNOSTICS_VERSION,
            "status": "ignored_feedback",
            "leakage_safe": False,
            "source": str(local_feedback.get("source") or ""),
            "summary": str(local_feedback.get("summary") or ""),
            "compatibility_status": str(local_feedback.get("compatibility_status") or ""),
            "compatibility_reasons": list(local_feedback.get("compatibility_reasons") or []),
            "diagnostics": [],
            "route_rank_after_adjustment": route_rank,
        }
    records = feedback_adjustment_records(local_feedback)
    diagnostics: list[dict[str, Any]] = []
    for record in records:
        classification = negative_transfer_classification(record)
        if classification == "no_negative_transfer_signal":
            continue
        target_family = str(record.get("target_family") or "")
        route_info = route_rank.get(target_family, {})
        diagnostics.append(
            {
                "classification": classification,
                "target_family": target_family,
                "target_route_rank_after_adjustment": route_info.get("rank_after_adjustment"),
                "target_route_score_after_adjustment": route_info.get("score_after_adjustment"),
                "target_route_mechanisms": list(route_info.get("mechanisms") or []),
                "feedback_family": record.get("feedback_family"),
                "variant": record.get("variant"),
                "outcome": record.get("outcome"),
                "mechanisms": list(record.get("mechanisms") or []),
                "base_delta": record.get("base_delta"),
                "reliability_weight": record.get("reliability_weight"),
                "scaled_delta": record.get("scaled_delta"),
                "mechanism_reliability_score": record.get("mechanism_reliability_score"),
                "mechanism_reliability_evidence_count": record.get("mechanism_reliability_evidence_count"),
                "instruction": record.get("instruction"),
            }
        )
    negative_count = sum(1 for row in diagnostics if float(row.get("scaled_delta") or 0.0) < 0)
    downweighted_count = sum(1 for row in diagnostics if "downweighted" in str(row.get("classification") or ""))
    return {
        "contract_version": NEGATIVE_TRANSFER_DIAGNOSTICS_VERSION,
        "status": "active" if diagnostics else ("clear" if local_feedback else "not_applicable"),
        "leakage_safe": feedback_is_leakage_safe(local_feedback),
        "source": str(local_feedback.get("source") or "") if isinstance(local_feedback, dict) else "",
        "memory_id": str(local_feedback.get("memory_id") or "") if isinstance(local_feedback, dict) else "",
        "profile_similarity": local_feedback.get("profile_similarity") if isinstance(local_feedback, dict) else None,
        "negative_suppression_count": negative_count,
        "downweighted_positive_count": downweighted_count,
        "diagnostics": diagnostics,
        "route_rank_after_adjustment": route_rank,
        "summary": (
            f"{negative_count} route-family adjustment(s) were suppressive; "
            f"{downweighted_count} positive adjustment(s) were downweighted by negative mechanism reliability."
            if diagnostics
            else "No leakage-safe negative-transfer signal was active for the ranked routes."
        ),
    }


def build_policy_ir(
    *,
    task: str,
    selected: list[dict[str, Any]],
    rejected: list[dict[str, Any]],
    coverage: dict[str, Any],
    review_constraints: dict[str, Any],
    local_feedback: dict[str, Any],
    task_context: dict[str, Any],
    task_profile: dict[str, Any],
    task_contract: dict[str, Any],
    task_context_repair: dict[str, Any],
    route_rows: list[dict[str, Any]],
    source_failure_count: int,
    output_name: str,
    mechanism_audit: dict[str, Any],
    evidence_mechanism_cards: list[dict[str, Any]],
    route_evidence_mechanism_bindings: list[dict[str, Any]],
    negative_transfer_diagnostics: dict[str, Any],
    operational_first_patch: dict[str, Any] | None = None,
    review_status: dict[str, Any] | None = None,
    outcome_memory: dict[str, Any] | None = None,
    scored_at: str = "",
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "contract_version": POLICY_IR_CONTRACT_VERSION,
        "source": "score_and_balance_evidence",
        "task": task,
        "task_context": task_context,
        "task_profile": task_profile,
        "task_contract": task_contract,
        "task_context_repair": task_context_repair,
        "mechanism_audit": mechanism_audit,
        "evidence_mechanism_cards": evidence_mechanism_cards,
        "route_evidence_mechanism_bindings": route_evidence_mechanism_bindings,
        "negative_transfer_diagnostics": negative_transfer_diagnostics,
        "operational_first_patch": operational_first_patch or {},
        "review_status": review_status or {},
        "evidence_cards": selected_evidence_cards(selected),
        "rejected_evidence": rejected_evidence_cards(rejected),
        "route_clusters": policy_route_clusters(route_rows, task_context),
        "review_actions": review_constraints,
        "route_taxonomy": coverage.get("route_taxonomy", {}),
        "coverage": coverage,
        "source_degradation": {
            "source_failure_count": source_failure_count,
        },
        "local_feedback": {
            "present": bool(local_feedback),
            "leakage_safe": feedback_is_leakage_safe(local_feedback),
            "summary": str(local_feedback.get("summary") or "") if isinstance(local_feedback, dict) else "",
        },
        "pivot_rules": policy_pivot_rules(route_rows),
        "avoid_list": policy_avoid_list(source_failure_count, task_context),
        "claim_boundaries": policy_claim_boundaries(),
        "abstention": {
            "no_strong_route_available": not bool(route_rows),
            "reason": "no executable route family cleared retained-evidence scoring" if not route_rows else "",
        },
        "generated_artifacts": {
            "agent_brief": output_name,
            "agent_brief_audit": AGENT_BRIEF_AUDIT_NAME,
            "operational_first_patch": "operational_first_patch.json",
            "review_status": "review_status.json",
            "evidence_scores": "evidence_scores.json",
            "balanced_evidence_selection": "balanced_evidence_selection.json",
            "route_family_coverage": "route_family_coverage.json",
            "task_profile": "task_profile.json",
            "task_contract": "task_contract.json",
            "task_context_repair": "task_context_repair.json",
            "mechanism_audit": "mechanism_audit.json",
            "evidence_mechanism_cards": "evidence_mechanism_cards.json",
            "route_evidence_mechanism_bindings": "route_evidence_mechanism_bindings.json",
            "negative_transfer_diagnostics": "negative_transfer_diagnostics.json",
            "review_constraints": "review_constraints_used.json",
            "ekb_trace": "ekb_trace.json",
        },
    }
    if scored_at:
        result["scored_at"] = scored_at
    if outcome_memory:
        result["outcome_memory"] = outcome_memory
    return result



def load_local_feedback(task_root: Path, task_profile: dict[str, Any] | None = None) -> dict[str, Any]:
    path = task_root / "local_feedback.json"
    if not path.is_file():
        memory_feedback = load_route_outcome_memory_feedback(task_root, task_profile or {})
        if memory_feedback:
            return memory_feedback
        return load_route_outcome_memory_bank_feedback(task_root, task_profile or {})
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return {
            "summary": f"Could not parse local_feedback.json: {exc}",
            "route_family_feedback": [],
        }
    return payload if isinstance(payload, dict) else {}


def executable_route_family_names() -> set[str]:
    return {family for family in ROUTE_FAMILIES if family not in SUPPORT_ROUTE_FAMILIES}


def route_outcome_memory_profile_compatibility(
    payload: dict[str, Any],
    task_profile: dict[str, Any],
) -> tuple[bool, list[str]]:
    profile_key = payload.get("profile_key")
    if not isinstance(profile_key, dict):
        return False, ["memory profile_key is missing"]
    reasons: list[str] = []
    for key in ["execution_mode", "domain_pack"]:
        memory_value = str(profile_key.get(key) or "").strip()
        target_value = str(task_profile.get(key) or "").strip()
        if memory_value in {"", "unknown", "mixed"}:
            reasons.append(f"memory {key} is `{memory_value or 'missing'}`")
            continue
        if target_value in {"", "unknown", "mixed"}:
            reasons.append(f"target {key} is `{target_value or 'missing'}`")
            continue
        if memory_value != target_value:
            reasons.append(f"{key} mismatch: memory=`{memory_value}`, target=`{target_value}`")
    return not reasons, reasons


def incompatible_route_outcome_memory_feedback(payload: dict[str, Any], reasons: list[str]) -> dict[str, Any]:
    provenance = payload.get("provenance") if isinstance(payload.get("provenance"), dict) else {}
    return {
        "schema_version": 1,
        "source": "route_outcome_memory",
        "leakage_safe": False,
        "provenance": provenance.get("label", "route_outcome_memory"),
        "summary": "Ignored route_outcome_memory.json because task profile compatibility failed: " + "; ".join(reasons),
        "compatibility_status": "failed",
        "compatibility_reasons": reasons,
        "route_family_feedback": [],
    }


def load_route_outcome_memory_feedback(task_root: Path, task_profile: dict[str, Any]) -> dict[str, Any]:
    path = task_root / "route_outcome_memory.json"
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return {
            "summary": f"Could not parse route_outcome_memory.json: {exc}",
            "route_family_feedback": [],
        }
    if not isinstance(payload, dict):
        return {}
    feedback = payload.get("local_feedback")
    if not isinstance(feedback, dict):
        return {}
    compatible, reasons = route_outcome_memory_profile_compatibility(payload, task_profile)
    if not compatible:
        return incompatible_route_outcome_memory_feedback(payload, reasons)
    feedback = dict(feedback)
    feedback.setdefault("source", "route_outcome_memory")
    provenance = payload.get("provenance")
    if isinstance(provenance, dict):
        feedback.setdefault("provenance", provenance.get("label", "route_outcome_memory"))
        feedback.setdefault("leakage_safe", provenance.get("leakage_safe") is True)
    return feedback


def memory_profile_similarity(
    memory: dict[str, Any],
    task_profile: dict[str, Any],
) -> dict[str, Any]:
    profile_key = memory.get("profile_key")
    if not isinstance(profile_key, dict):
        profile_key = {}
    score = 0.0
    reasons: list[str] = []
    for key, weight in [("execution_mode", 0.55), ("domain_pack", 0.25)]:
        memory_value = str(profile_key.get(key) or "").strip()
        target_value = str(task_profile.get(key) or "").strip()
        if memory_value and target_value and memory_value not in {"unknown", "mixed"} and target_value not in {"unknown", "mixed"} and memory_value == target_value:
            score += weight
        else:
            reasons.append(f"{key} not matched: memory=`{memory_value or 'missing'}`, target=`{target_value or 'missing'}`")
    memory_metric = str(profile_key.get("metric_direction") or "").strip()
    target_metric = str(task_profile.get("metric_direction") or "").strip()
    if memory_metric and target_metric and memory_metric not in {"unknown", "mixed"} and target_metric not in {"unknown", "mixed"} and memory_metric == target_metric:
        score += 0.1
    else:
        reasons.append(f"metric_direction not matched: memory=`{memory_metric or 'missing'}`, target=`{target_metric or 'missing'}`")
    current_families = executable_route_family_names()
    memory_families = {
        str(row.get("family"))
        for row in memory.get("route_family_outcomes", [])
        if isinstance(row, dict) and row.get("family")
    }
    family_overlap = sorted(current_families & memory_families)
    if family_overlap:
        score += 0.1
    else:
        reasons.append("no overlapping executable route families")
    current_mechanisms = {
        mechanism
        for family, spec in ROUTE_FAMILIES.items()
        if family not in SUPPORT_ROUTE_FAMILIES
        for mechanism in mechanism_tags_for_family(family, spec)
    }
    memory_mechanisms = {
        str(mechanism)
        for row in memory.get("route_family_outcomes", [])
        if isinstance(row, dict)
        for mechanism in row.get("mechanisms", [])
        if str(mechanism).strip()
    }
    mechanism_overlap = sorted(current_mechanisms & memory_mechanisms)
    if mechanism_overlap:
        score += 0.1
    else:
        reasons.append("no overlapping canonical mechanisms")
    return {
        "score": round(score, 3),
        "profile_key": profile_key,
        "family_overlap": family_overlap,
        "mechanism_overlap": mechanism_overlap,
        "reasons": reasons,
    }


def bank_memory_entries(payload: dict[str, Any]) -> list[dict[str, Any]]:
    rows = payload.get("memories")
    if not isinstance(rows, list):
        return []
    entries: list[dict[str, Any]] = []
    for index, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            continue
        memory = row.get("memory")
        if not isinstance(memory, dict):
            memory = row
        entries.append(
            {
                "memory_id": str(row.get("memory_id") or f"M{index:03d}"),
                "source_path": str(row.get("source_path") or ""),
                "memory": memory,
            }
        )
    return entries


def route_outcome_memory_is_leakage_safe(memory: dict[str, Any]) -> bool:
    provenance = memory.get("provenance") if isinstance(memory.get("provenance"), dict) else {}
    feedback = memory.get("local_feedback") if isinstance(memory.get("local_feedback"), dict) else {}
    return provenance.get("leakage_safe") is True and feedback.get("leakage_safe") is True


def ignored_route_outcome_memory_bank_feedback(reason: str, candidates: list[dict[str, Any]]) -> dict[str, Any]:
    snippets = []
    for item in candidates[:3]:
        reasons = item.get("reasons") or []
        snippets.append(f"{item.get('memory_id')}: score={item.get('score')}, reasons={'; '.join(str(reason) for reason in reasons[:3])}")
    detail = " | ".join(snippets) if snippets else reason
    return {
        "schema_version": 1,
        "source": "route_outcome_memory_bank",
        "leakage_safe": False,
        "provenance": "route_outcome_memory_bank",
        "summary": f"Ignored route_outcome_memory_bank.json: {reason}. {detail}",
        "compatibility_status": "failed",
        "compatibility_reasons": [reason],
        "route_family_feedback": [],
    }


def mechanism_reliability_for_row(row: dict[str, Any], mechanism_index: dict[str, Any]) -> dict[str, Any]:
    mechanisms = row.get("mechanisms")
    if not isinstance(mechanisms, list):
        return {}
    scores: list[float] = []
    evidence_count = 0
    for mechanism in mechanisms:
        item = mechanism_index.get(str(mechanism))
        if not isinstance(item, dict):
            continue
        score = parse_optional_float(item.get("reliability_score"))
        if score is not None:
            scores.append(score)
        evidence_count += int(item.get("route_outcome_count") or 0)
    if not scores:
        return {}
    return {
        "mechanism_reliability_score": round(sum(scores) / len(scores), 3),
        "mechanism_reliability_evidence_count": evidence_count,
    }


def mechanism_only_transfer_supported(match: dict[str, Any], mechanism_index: dict[str, Any]) -> tuple[bool, list[str]]:
    if match.get("family_overlap"):
        return True, []
    mechanism_overlap = [str(item) for item in match.get("mechanism_overlap", []) if str(item).strip()]
    if not mechanism_overlap:
        return False, ["no route-family overlap and no canonical mechanism overlap"]
    weak: list[str] = []
    for mechanism in mechanism_overlap:
        item = mechanism_index.get(mechanism)
        if not isinstance(item, dict):
            weak.append(f"{mechanism}: missing mechanism_index support")
            continue
        route_outcome_count = int(item.get("route_outcome_count") or 0)
        matched_seed_count_total = int(item.get("matched_seed_count_total") or 0)
        if (
            route_outcome_count >= MIN_MECHANISM_ONLY_TRANSFER_OUTCOME_COUNT
            or matched_seed_count_total >= MIN_MECHANISM_ONLY_TRANSFER_MATCHED_SEED_TOTAL
        ):
            return True, []
        weak.append(
            f"{mechanism}: route_outcome_count={route_outcome_count}, matched_seed_count_total={matched_seed_count_total}"
        )
    return False, [
        "mechanism-only transfer lacks minimum historical support "
        f"(need route_outcome_count>={MIN_MECHANISM_ONLY_TRANSFER_OUTCOME_COUNT} "
        f"or matched_seed_count_total>={MIN_MECHANISM_ONLY_TRANSFER_MATCHED_SEED_TOTAL}): "
        + "; ".join(weak)
    ]


def feedback_from_bank_entry(entry: dict[str, Any], match: dict[str, Any], mechanism_index: dict[str, Any]) -> dict[str, Any]:
    memory = entry["memory"]
    feedback = memory.get("local_feedback")
    if not isinstance(feedback, dict):
        return {}
    overlap = set(match.get("family_overlap") or [])
    mechanism_overlap = set(match.get("mechanism_overlap") or [])
    filtered_rows: list[dict[str, Any]] = []
    for row in feedback.get("route_family_feedback", []):
        if not isinstance(row, dict):
            continue
        row_mechanisms = {str(item) for item in row.get("mechanisms", []) if str(item).strip()} if isinstance(row.get("mechanisms"), list) else set()
        if str(row.get("family") or "") not in overlap and not (mechanism_overlap & row_mechanisms):
            continue
        enriched = dict(row)
        enriched.update(mechanism_reliability_for_row(enriched, mechanism_index))
        filtered_rows.append(enriched)
    if not filtered_rows:
        return {}
    selected = dict(feedback)
    selected["source"] = "route_outcome_memory_bank"
    selected["route_family_feedback"] = filtered_rows
    selected["profile_similarity"] = match.get("score")
    selected["memory_id"] = entry.get("memory_id")
    selected["memory_source_path"] = entry.get("source_path", "")
    selected["leakage_safe"] = route_outcome_memory_is_leakage_safe(memory)
    original_summary = str(feedback.get("summary") or "").strip()
    selected["summary"] = (
        f"Selected route_outcome_memory_bank entry `{entry.get('memory_id')}` "
        f"with profile_similarity={match.get('score')}, "
        f"route_family_overlap={', '.join(sorted(overlap)) or 'none'}, "
        f"mechanism_overlap={', '.join(sorted(mechanism_overlap)) or 'none'}. "
        f"{original_summary}"
    ).strip()
    return selected


def load_route_outcome_memory_bank_feedback(task_root: Path, task_profile: dict[str, Any]) -> dict[str, Any]:
    path = task_root / "route_outcome_memory_bank.json"
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return {
            "schema_version": 1,
            "source": "route_outcome_memory_bank",
            "leakage_safe": False,
            "summary": f"Could not parse route_outcome_memory_bank.json: {exc}",
            "route_family_feedback": [],
        }
    if not isinstance(payload, dict):
        return {}
    mechanism_index = payload.get("mechanism_index") if isinstance(payload.get("mechanism_index"), dict) else {}
    entries = bank_memory_entries(payload)
    candidates: list[dict[str, Any]] = []
    for entry in entries:
        memory = entry["memory"]
        match = memory_profile_similarity(memory, task_profile)
        candidate = {
            "memory_id": entry["memory_id"],
            "score": match["score"],
            "family_overlap": match["family_overlap"],
            "reasons": match["reasons"],
            "entry": entry,
            "match": match,
        }
        candidates.append(candidate)
    candidates.sort(key=lambda item: (-float(item["score"]), str(item["memory_id"])))
    for candidate in candidates:
        if float(candidate["score"]) < ROUTE_MEMORY_BANK_SIMILARITY_THRESHOLD:
            continue
        if not candidate["family_overlap"] and not candidate["match"].get("mechanism_overlap"):
            continue
        supported, support_reasons = mechanism_only_transfer_supported(candidate["match"], mechanism_index)
        if not supported:
            candidate["reasons"].extend(support_reasons)
            continue
        if not route_outcome_memory_is_leakage_safe(candidate["entry"]["memory"]):
            continue
        feedback = feedback_from_bank_entry(candidate["entry"], candidate["match"], mechanism_index)
        if feedback:
            return feedback
    return ignored_route_outcome_memory_bank_feedback(
        f"no leakage-safe memory exceeded similarity threshold {ROUTE_MEMORY_BANK_SIMILARITY_THRESHOLD} with route-family or mechanism overlap",
        candidates,
    )


def render_local_feedback_override(local_feedback: dict[str, Any]) -> list[str]:
    if not local_feedback:
        return []
    if not feedback_is_leakage_safe(local_feedback):
        lines = [
            "## Local feedback override",
            "",
            "- Local feedback file was found but not marked leakage-safe for route ranking.",
        ]
        if local_feedback.get("source") in {"route_outcome_memory", "route_outcome_memory_bank"} and local_feedback.get("compatibility_status") == "failed":
            reasons = local_feedback.get("compatibility_reasons") or []
            reason_text = "; ".join(str(item) for item in reasons) or "profile mismatch"
            source_name = local_feedback.get("source")
            lines.append(f"- Ignored {source_name}.json because it does not match the current task profile: {reason_text}.")
        else:
            lines.append("- Current ablation control-arm or treatment-arm endpoint results must not be used to compile or reorder the treatment brief.")
            lines.append("- current ablation endpoint results are post-hoc analysis only; do not use them as treatment route-ranking evidence.")
            lines.append("- Ignored feedback can be reported as post-hoc analysis only; it is not part of the intervention document.")
        lines.append("")
        return lines
    lines = [
        "## Local feedback override",
        "",
        "- History beats prior: measured benchmark feedback overrides literature/source ranking after each valid round.",
        "- After every valid round, choose the next candidate from measured benchmark deltas, not from the static route order alone.",
        "- Interpret feedback with the benchmark metric direction and matched comparison contract before calling a route weak, failed, or underperforming.",
        "- Compare against the prior treatment best and matched control before labeling a valid candidate as weak.",
        "- Do not call a valid candidate weak if it improves over the prior treatment best or beats the matched no-brief control under the same metric and budget.",
        "- If a candidate is best-so-far but only slightly better, refine one concrete mechanism or test a distinct secondary route; do not revert it solely because the absolute gain looks small.",
        "- Do not repeat a weak prior-backed variant unless the next patch changes a concrete mechanism, not just a scalar around the same failed idea.",
    ]
    summary = str(local_feedback.get("summary") or "").strip()
    if summary:
        lines.append(f"- Prior local feedback summary: {summary}")
    feedback_rows = local_feedback.get("route_family_feedback") or []
    if isinstance(feedback_rows, list) and feedback_rows:
        lines.extend(["", "### Route-family feedback", ""])
        for row in feedback_rows:
            if not isinstance(row, dict):
                continue
            family = str(row.get("family") or "unknown_family")
            variant = str(row.get("variant") or "unspecified_variant")
            outcome = str(row.get("outcome") or "unknown_outcome")
            instruction = str(row.get("instruction") or "Use benchmark feedback before repeating this route.")
            reliability = row.get("mechanism_reliability_score")
            reliability_text = f" / mechanism_reliability={reliability}" if reliability not in (None, "") else ""
            lines.append(f"- `{family}` / {variant} / {outcome}{reliability_text}: {instruction}")
    round_policy_override = local_feedback.get("round_policy_override") or []
    if isinstance(round_policy_override, list) and round_policy_override:
        lines.extend(["", "### Round policy override", ""])
        for item in round_policy_override:
            text = str(item).strip()
            if text:
                lines.append(f"- {text}")
    lines.append("")
    return lines

def load_review_constraints(task_root: Path) -> dict[str, Any]:
    constraints: dict[str, Any] = {
        "sources": [],
        "required_edits": [],
        "review_comments": [],
        "reviewer_type": None,
    }
    for name in ["human_review_sheet.yaml.json", "review_sheet.json", "proxy_review_response.json"]:
        path = task_root / name
        if not path.is_file():
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            constraints["review_comments"].append(f"Could not parse `{name}` as JSON: {exc}")
            continue
        if not isinstance(payload, dict):
            constraints["review_comments"].append(f"`{name}` exists but is not a JSON object.")
            continue
        constraints["sources"].append(name)
        reviewer_type = payload.get("reviewer_type") or payload.get("review_type")
        if reviewer_type and not constraints["reviewer_type"]:
            constraints["reviewer_type"] = str(reviewer_type)
        for key in ["required_edits", "mandatory_changes", "must_fix", "constraints"]:
            value = payload.get(key)
            if isinstance(value, list):
                constraints["required_edits"].extend(str(item).strip() for item in value if str(item).strip())
            elif isinstance(value, str) and value.strip():
                constraints["required_edits"].append(value.strip())
        for key in ["review_comments", "comments", "rationale", "notes", "suggestions"]:
            value = payload.get(key)
            if isinstance(value, list):
                constraints["review_comments"].extend(str(item).strip() for item in value if str(item).strip())
            elif isinstance(value, str) and value.strip():
                constraints["review_comments"].append(value.strip())
    constraints["required_edits"] = sorted(set(constraints["required_edits"]))
    constraints["review_comments"] = sorted(set(constraints["review_comments"]))
    return constraints


def render_brief(
    task: str,
    selected: list[dict[str, Any]],
    coverage: dict[str, Any],
    review_constraints: dict[str, Any],
    local_feedback: dict[str, Any] | None = None,
    task_context: dict[str, Any] | None = None,
    evidence_mechanism_cards: list[dict[str, Any]] | None = None,
    route_evidence_mechanism_bindings: list[dict[str, Any]] | None = None,
    operational_first_patch: dict[str, Any] | None = None,
    review_status: dict[str, Any] | None = None,
) -> str:
    by_family = {family: [] for family in ROUTE_FAMILIES}
    for item in selected:
        for family in item["families"]:
            if family in by_family:
                by_family[family].append(item)

    rejected_count = int(coverage.get("rejected_count", 0))
    source_failure_count = extract_source_failure_count(review_constraints)
    ranked_routes = route_scores(selected, rejected_count + source_failure_count, task_context or {}, local_feedback or {}, review_constraints)
    ranked_routes, context_notes = rerank_routes_for_task_context(ranked_routes, task_context or {})
    lines = [
        "# Agent Brief",
        "",
        "## Task objective",
        "",
        f"Task: {task}",
        "",
        "Use this as a startup control prior. It is not endpoint evidence and does not override benchmark feedback.",
        "",
        "## Execution rules",
        "",
        "- Local artifacts and task context define the benchmark contract; external evidence supplies route priors only.",
        "- The downstream agent remains free to choose routes and must evaluate changes through the benchmark.",
        "- After the first valid score, benchmark feedback overrides static priors.",
        "- Endpoint claims require downstream equal-budget replicated runs.",
        "",
        "## Brief input contract",
        "",
        "- Treat this as a control input, not a survey.",
        "- Keep it short enough that the downstream agent can act without rereading the full memo.",
        "- Separate macro routes from scalar fine-tuning.",
        "- If the brief does not say what to do first, when to pivot, and when to stop, it is too weak.",
        "",
    ]
    context_lines = render_task_context(task_context or {}, context_notes)
    if context_lines:
        lines.extend(context_lines)
        lines.extend([
            "- Apply the task context override before the ranked route plan.",
            "",
        ])
    feedback_lines = render_local_feedback_override(local_feedback or {})
    if feedback_lines:
        lines.extend(feedback_lines)
        if feedback_is_leakage_safe(local_feedback or {}):
            lines.extend([
                "- Apply the ranked route plan below only after this leakage-safe local feedback override.",
                "- If leakage-safe local feedback conflicts with literature/source ranking, follow leakage-safe feedback for the next candidate.",
                "",
            ])
        else:
            lines.extend([
                "- Apply the ranked route plan below without using the ignored local feedback.",
                "- If ignored local feedback conflicts with literature/source ranking, do not use it during treatment brief compilation.",
                "",
            ])
    operational_lines = render_operational_first_patch(operational_first_patch or {})
    if operational_lines:
        lines.extend(operational_lines)
    lines.extend(render_ranked_route_plan(ranked_routes, source_failure_count, context_notes, task_context))
    lines.extend(render_execution_contract_summary(ranked_routes, task_context))
    if feedback_lines:
        lines.extend(["", "## Local feedback reminder", ""])
        lines.append("- The local feedback override above remains active for every round; do not treat the static route table as a fixed script.")
    lines.extend(render_evidence_trace_summary(selected))
    binding_lines = render_startup_route_binding_summary(route_evidence_mechanism_bindings or [])
    if binding_lines:
        lines.extend(binding_lines)

    lines.extend(["", "## Review and audit status", ""])
    review_status = review_status or {}
    if review_status:
        status = str(review_status.get("status") or "unknown")
        ready = "true" if review_status.get("verified_policy_ready") is True else "false"
        lines.append(f"- Review status: `{status}`; verified_policy_ready=`{ready}`.")
        if status != "ok":
            lines.append("- This brief is provisional until a human/proxy review artifact is present.")
    sources = review_constraints.get("sources") or []
    reviewer_type = review_constraints.get("reviewer_type") or ("proxy_model_review" if "proxy_review_response.json" in sources else "unspecified")
    if sources:
        lines.append(f"- Review source files: {', '.join(str(source) for source in sources)}")
        lines.append(f"- Review type: {reviewer_type}")
    else:
        lines.append("- No human/proxy review file was found; treat this as an unreviewed first-pass brief.")
    required_edits = review_constraints.get("required_edits") or []
    review_comments = review_constraints.get("review_comments") or []
    if required_edits or review_comments:
        lines.append("- If review constraints identify small benchmark-valid routes as most actionable, use that review signal to rank route families before broad exploration.")
    if required_edits:
        lines.append("- Required edits carried into execution:")
        for edit in required_edits:
            lines.append(f"  - {edit}")
    else:
        lines.append("- No required review edits were supplied.")
    lines.append(f"- Detailed evidence cards, review comments, and route-evidence bindings are in `{AGENT_BRIEF_AUDIT_NAME}`.")

    lines.extend(
        [
            "",
            "## Mandatory constraints",
            "",
            f"- Modify only allowed components and preserve forbidden surfaces: {forbidden_surface_text(task_context)}.",
            "- Optimize the benchmark endpoint metric under equal budget; do not treat retrieval evidence as endpoint proof.",
            "- Let measured benchmark feedback decide refine, repair, pivot, or abandon.",
            "- Do not repeat failed route variants unless a concrete new mechanism is being tested.",
            "- Machine-readable route policy: `policy_ir.json` is the authoritative evidence-to-policy artifact for auditing this brief.",
            "",
        ]
    )
    return "\n".join(lines) + "\n"


def write_outputs(task_root: Path, scored: list[dict[str, Any]], selected: list[dict[str, Any]], task: str, write_agent_brief: bool) -> None:
    rejected = [item for item in scored if item["rejected"]]
    task_context = load_task_context(task_root)
    registry = load_registry(task_root)
    task_profile = build_task_profile(task, task_context, registry)
    task_context_repair = build_task_context_repair(task, task_context, registry, task_profile)
    task_contract = build_task_contract(task, task_context, task_profile, task_context_repair)
    taxonomy = route_taxonomy_metadata(task, task_context, registry)
    coverage = {
        "schema_version": 1,
        "taxonomy_mode": taxonomy["mode"],
        "lm_domain_pack_used": taxonomy["lm_domain_pack_used"],
        "task_profile_summary": {
            "execution_mode": task_profile["execution_mode"],
            "domain_pack": task_profile["domain_pack"],
            "metric_direction": task_profile["metric_direction"],
            "profile_confidence": task_profile["profile_confidence"],
        },
        "task_anchor_terms": taxonomy["task_anchor_terms"],
        "route_taxonomy": taxonomy,
        "route_families": {family: spec["label"] for family, spec in ROUTE_FAMILIES.items()},
        "selected_family_counts": family_counts(selected),
        "accepted_count": len([item for item in scored if not item["rejected"]]),
        "selected_count": len(selected),
        "rejected_count": len(rejected),
        "brief_balance_ok": all(count > 0 for count in family_counts(selected).values()),
    }
    scored_payload = [
        {
            key: value
            for key, value in item.items()
            if key != "entry"
        }
        for item in scored
    ]
    rejected_payload = [
        {
            key: value
            for key, value in item.items()
            if key != "entry"
        }
        for item in rejected
    ]
    selected_payload = [
        {
            key: value
            for key, value in item.items()
            if key != "entry"
        }
        for item in selected
    ]
    (task_root / "evidence_scores.json").write_text(json.dumps(scored_payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (task_root / "rejected_sources.json").write_text(json.dumps(rejected_payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (task_root / "balanced_evidence_selection.json").write_text(json.dumps(selected_payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (task_root / "route_family_coverage.json").write_text(json.dumps(coverage, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (task_root / "task_profile.json").write_text(json.dumps(task_profile, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (task_root / "task_contract.json").write_text(json.dumps(task_contract, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (task_root / "task_context_repair.json").write_text(json.dumps(task_context_repair, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    review_constraints = load_review_constraints(task_root)
    review_status = build_review_status(review_constraints)
    (task_root / "review_constraints_used.json").write_text(json.dumps(review_constraints, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (task_root / "review_status.json").write_text(json.dumps(review_status, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    local_feedback = load_local_feedback(task_root, task_profile)
    if task_context:
        (task_root / "task_context_used.json").write_text(json.dumps(task_context, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    evidence_mechanism_cards = build_evidence_mechanism_cards(selected, task_context, task_profile)
    output_name = "agent_brief.md" if write_agent_brief else "balanced_agent_brief.md"
    source_failure_count = extract_source_failure_count(review_constraints)
    ranked_routes = route_scores(selected, len(rejected) + source_failure_count, task_context, local_feedback, review_constraints)
    ranked_routes, _ = rerank_routes_for_task_context(ranked_routes, task_context)
    mechanism_audit = build_mechanism_audit(ranked_routes)
    route_evidence_mechanism_bindings = build_route_evidence_mechanism_bindings(ranked_routes, evidence_mechanism_cards)
    operational_first_patch = build_operational_first_patch(selected, ranked_routes, task_context)
    brief = render_brief(
        task,
        selected,
        coverage,
        review_constraints,
        local_feedback,
        task_context,
        evidence_mechanism_cards,
        route_evidence_mechanism_bindings,
        operational_first_patch,
        review_status,
    )
    audit_brief = render_agent_brief_audit(
        task,
        selected,
        coverage,
        review_constraints,
        task_context,
        evidence_mechanism_cards,
        route_evidence_mechanism_bindings,
        review_status,
    )
    negative_transfer = build_negative_transfer_diagnostics(local_feedback, ranked_routes)
    coverage["mechanism_audit_summary"] = {
        "status": mechanism_audit["status"],
        "route_count": mechanism_audit["route_count"],
        "canonical_coverage": mechanism_audit["canonical_coverage"],
        "task_specific_ratio": mechanism_audit["task_specific_ratio"],
    }
    coverage["negative_transfer_summary"] = {
        "status": negative_transfer["status"],
        "negative_suppression_count": negative_transfer.get("negative_suppression_count", 0),
        "downweighted_positive_count": negative_transfer.get("downweighted_positive_count", 0),
    }
    (task_root / "mechanism_audit.json").write_text(json.dumps(mechanism_audit, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (task_root / "evidence_mechanism_cards.json").write_text(json.dumps(evidence_mechanism_cards, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (task_root / "route_evidence_mechanism_bindings.json").write_text(json.dumps(route_evidence_mechanism_bindings, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (task_root / "negative_transfer_diagnostics.json").write_text(json.dumps(negative_transfer, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (task_root / "operational_first_patch.json").write_text(json.dumps(operational_first_patch, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (task_root / "route_family_coverage.json").write_text(json.dumps(coverage, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    from datetime import datetime, timezone

    scored_at = datetime.now(timezone.utc).isoformat()

    # Build ev_scores list for EKB trace
    ev_scores: list[dict[str, Any]] = []
    for i, item in enumerate(scored):
        ev_scores.append({
            "evidence_id": item.get("evidence_id", ""),
            "title": item.get("title", ""),
            "family": item.get("families", ["unknown"])[0] if item.get("families") else "unknown",
            "score": item.get("score", 0.0),
            "selected": not item.get("rejected", True),
            "rank": i,
            "reasons": item.get("noise_terms", []) if item.get("rejected") else [],
            "rejection_reason": item.get("rejection_reason", ""),
        })

    # Build outcome_memory records from leakage-safe local_feedback
    outcome_memory: dict[str, Any] = {}
    if local_feedback and feedback_is_leakage_safe(local_feedback):
        records: list[dict[str, Any]] = []
        for row in (local_feedback.get("route_family_feedback") or []):
            if not isinstance(row, dict):
                continue
            records.append({
                "route_id": str(row.get("family") or ""),
                "predicted_score": 0.0,
                "actual_success": 1.0 if any(term in str(row.get("outcome") or "").lower() for term in ["positive", "win", "strong", "promising"]) else 0.0,
                "mechanism": ", ".join(row.get("mechanisms", []) if isinstance(row.get("mechanisms"), list) else []),
                "reliability": row.get("mechanism_reliability_score", 0.5),
            })
        outcome_memory = {
            "source": "local_feedback",
            "leakage_safe": True,
            "records": records,
            "summary": str(local_feedback.get("summary") or ""),
        }

    policy_ir = build_policy_ir(
        task=task,
        selected=selected,
        rejected=rejected,
        coverage=coverage,
        review_constraints=review_constraints,
        local_feedback=local_feedback,
        task_context=task_context,
        task_profile=task_profile,
        task_contract=task_contract,
        task_context_repair=task_context_repair,
        route_rows=ranked_routes,
        source_failure_count=source_failure_count,
        output_name=output_name,
        mechanism_audit=mechanism_audit,
        evidence_mechanism_cards=evidence_mechanism_cards,
        route_evidence_mechanism_bindings=route_evidence_mechanism_bindings,
        negative_transfer_diagnostics=negative_transfer,
        operational_first_patch=operational_first_patch,
        review_status=review_status,
        outcome_memory=outcome_memory,
        scored_at=scored_at,
    )
    (task_root / "policy_ir.json").write_text(json.dumps(policy_ir, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (task_root / output_name).write_text(brief, encoding="utf-8")
    (task_root / AGENT_BRIEF_AUDIT_NAME).write_text(audit_brief, encoding="utf-8")

    # -- ekb_trace.json (structured run trace for post-hoc analysis) ---------
    trace_payload = {
        "scored_at": scored_at,
        "task": task,
        "evidence_scores": ev_scores,
        "route_scores": [{k: v for k, v in r.items() if k != "mechanism_evidence"} for r in ranked_routes],
        "coverage": coverage,
        "outcome_memory_active": bool(outcome_memory.get("records")),
        "local_feedback_leakage_safe": feedback_is_leakage_safe(local_feedback),
    }
    (task_root / "ekb_trace.json").write_text(json.dumps(trace_payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # -- Build EGAB Knowledge Base (EKB) for downstream agent queries -------
    try:
        from scripts.build_ekb import build_ekb as build_ekb_fn
    except ImportError:
        from build_ekb import build_ekb as build_ekb_fn  # type: ignore[no-redef]
    ekb_path = task_root / "ekb.db"
    build_ekb_fn(ekb_path, policy_ir, task_context or {}, ev_scores)


def main() -> int:
    parser = argparse.ArgumentParser(description="Score evidence, reject noisy sources, and build a route-family-balanced agent brief.")
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--task", default="")
    parser.add_argument("--min-per-family", type=int, default=1)
    parser.add_argument("--max-per-family", type=int, default=4)
    parser.add_argument("--max-total", type=int, default=18)
    parser.add_argument("--write-agent-brief", action="store_true", help="Write balanced output to agent_brief.md instead of balanced_agent_brief.md.")
    args = parser.parse_args()

    registry = load_registry(args.task_root)
    task_context = load_task_context(args.task_root)
    task = str(args.task or task_context.get("task_objective") or DEFAULT_TASK_DESCRIPTION).strip()
    configure_task_taxonomy(task, task_context, registry)
    scored = [score_entry(entry, index) for index, entry in enumerate(registry, 1)]
    selected = select_balanced(scored, args.min_per_family, args.max_per_family, args.max_total)
    write_outputs(args.task_root, scored, selected, task, args.write_agent_brief)
    print(f"Wrote: {args.task_root / 'evidence_scores.json'}")
    print(f"Wrote: {args.task_root / 'rejected_sources.json'}")
    print(f"Wrote: {args.task_root / 'route_family_coverage.json'}")
    print(f"Wrote: {args.task_root / 'task_profile.json'}")
    print(f"Wrote: {args.task_root / 'task_contract.json'}")
    print(f"Wrote: {args.task_root / 'task_context_repair.json'}")
    print(f"Wrote: {args.task_root / 'mechanism_audit.json'}")
    print(f"Wrote: {args.task_root / 'evidence_mechanism_cards.json'}")
    print(f"Wrote: {args.task_root / 'route_evidence_mechanism_bindings.json'}")
    print(f"Wrote: {args.task_root / 'negative_transfer_diagnostics.json'}")
    print(f"Wrote: {args.task_root / 'policy_ir.json'}")
    print(f"Wrote: {args.task_root / ('agent_brief.md' if args.write_agent_brief else 'balanced_agent_brief.md')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
