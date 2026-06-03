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
        "route_prior": "Use implementation and documentation sources to reduce patch risk, not as evidence that a route improves endpoint metrics.",
        "train_py_direction": "Translate implementation hints into minimal, auditable `train.py` patches and keep source class labels visible.",
        "risk": "GitHub and docs are feasibility evidence only; they are not scholarly or endpoint evidence.",
    },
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
    "language model",
    "large language model",
    "llm",
    "transformer",
    "gpt",
    "nanogpt",
    "val_bpb",
    " bpb",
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


def url_for(entry: dict[str, Any]) -> str:
    return str(entry.get("url") or entry.get("doi") or "").strip()


def slugify(value: str) -> str:
    tokens = re.findall(r"[a-zA-Z][a-zA-Z0-9]+", value.lower())
    return "_".join(tokens[:6]) or "derived_route"


def title_case_label(value: str) -> str:
    words = [word for word in re.findall(r"[a-zA-Z][a-zA-Z0-9-]*", value) if word.lower() not in TASK_TERM_STOPWORDS]
    return " ".join(word.capitalize() for word in words[:6]) or "Evidence-derived route"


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
    for width in [5, 4, 3, 2]:
        for index in range(0, max(0, len(words) - width + 1)):
            phrase = " ".join(words[index : index + width])
            if len(phrase) >= 12 and phrase not in phrases:
                phrases.append(phrase)
            if len(phrases) >= 3:
                return phrases
    return phrases


def uses_lm_domain_pack(task: str, task_context: dict[str, Any], registry: list[dict[str, Any]]) -> bool:
    text = taxonomy_basis_text(task, task_context, registry)
    return any(trigger in text for trigger in LM_ROUTE_FAMILY_TRIGGERS)


def taxonomy_mode(task: str, task_context: dict[str, Any], registry: list[dict[str, Any]]) -> str:
    return "lm_static_pack" if uses_lm_domain_pack(task, task_context, registry) else "dynamic_task_derived"


def taxonomy_basis_text(task: str, task_context: dict[str, Any], registry: list[dict[str, Any]]) -> str:
    local_text = " ".join(
        text_for(entry)
        for entry in registry
        if source_for(entry) == "local_artifact" or evidence_type_for(entry) in {"benchmark_documentation", "local_artifact"}
    )
    return " ".join([task, context_text(task_context), local_text]).lower()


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
        evidence_type = evidence_type_for(entry)
        if evidence_type in {"benchmark_documentation", "local_artifact"}:
            continue
        title = title_for(entry)
        text = text_for(entry)
        terms = distinctive_terms(text, anchors)
        if len(terms) < 2:
            continue
        if explicit_offtask_marker_for_anchors(text, anchors):
            continue
        anchor_count = sum(1 for anchor in anchors if anchor in text)
        if is_scholarly_source(source_for(entry)) and anchor_count < MIN_ROUTE_RELEVANCE_FOR_STRONG:
            continue
        label_seed = " ".join(phrases_from_title(title)[:1] or terms[:4])
        family = slugify(label_seed)
        if family in families or family in SUPPORT_ROUTE_FAMILIES:
            family = f"{family}_{index}"
        keywords = sorted(set(phrases_from_title(title) + terms[:8]))
        label = title_case_label(label_seed)
        families[family] = {
            "label": label,
            "keywords": keywords,
            "route_prior": f"Use {label} only if its retained evidence matches the task context, metric, budget, and allowed edit surface.",
            "train_py_direction": f"Translate {label} evidence into one minimal change within the explicitly allowed local edit surface; preserve evaluator, split, labels, seeds, and budget.",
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
    domain_anchor = has_domain_anchor(text)
    anchor_count = task_anchor_count(text)
    title_anchors = title_anchor_count(title_for(entry), set(DOMAIN_ANCHORS))
    content_has_strong_task_overlap = anchor_count >= max(MIN_ROUTE_RELEVANCE_FOR_STRONG + 3, 5)
    score = float(entry.get("retention_score") or entry.get("retrieval_score") or 0.0)
    score += STRONG_SOURCE_BONUS.get(source, 0.0)
    score += min(4.0, sum(families.values()) * 0.8)
    if evidence_type in {"benchmark_documentation", "local_artifact"}:
        score += 3.0
    if evidence_type in {"official_documentation", "technical_documentation", "project_documentation"}:
        score += 1.5
    if noisy:
        score -= 4.0
    if noisy and not families:
        score -= 2.0
    if is_scholarly_source(source) and not domain_anchor:
        score -= 3.0
    if is_scholarly_source(source) and noisy and not domain_anchor:
        score -= 2.0
    if not families and evidence_type not in {"benchmark_documentation", "local_artifact"}:
        score -= 1.5
    if anchor_count < MIN_ROUTE_RELEVANCE_FOR_STRONG and evidence_type not in {"benchmark_documentation", "local_artifact"}:
        score -= 4.0
    score += min(4.0, anchor_count * 0.6)
    if explicit_offtask_marker(text):
        score -= 8.0

    rejected = (
        score < 1.0
        or (noisy and score < 3.0)
        or (is_scholarly_source(source) and not domain_anchor)
        or (anchor_count < MIN_ROUTE_RELEVANCE_FOR_STRONG and evidence_type not in {"benchmark_documentation", "local_artifact", "official_documentation", "project_documentation"})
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
        if anchor_count < MIN_ROUTE_RELEVANCE_FOR_STRONG and evidence_type not in {"benchmark_documentation", "local_artifact"}:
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
        return ", ".join(str(item) for item in allowed[:4])
    if isinstance(allowed, str) and allowed.strip():
        return allowed.strip()
    return "the explicitly allowed local edit surface"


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


def feedback_score_adjustments(local_feedback: dict[str, Any] | None) -> dict[str, float]:
    adjustments: dict[str, float] = {}
    if not feedback_is_leakage_safe(local_feedback):
        return adjustments
    rows = local_feedback.get("route_family_feedback") or []
    if not isinstance(rows, list):
        return adjustments
    for row in rows:
        if not isinstance(row, dict):
            continue
        family = str(row.get("family") or "").strip()
        if family not in ROUTE_FAMILIES:
            continue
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
        adjustments[family] = adjustments.get(family, 0.0) + delta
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
            + " If task-context constraints indicate a mismatch, downgrade this route or convert it into a small feasibility probe."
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
    if context_notes:
        lines.extend(["", "### Context-derived route policy", ""])
        for note in context_notes:
            lines.append(f"- {note}")
    lines.append("")
    return lines


def extract_source_failure_count(review_constraints: dict[str, Any]) -> int:
    text = " ".join(str(item) for item in (review_constraints.get("required_edits") or []) + (review_constraints.get("review_comments") or []))
    match = re.search(r"(\d+)\s+source failures?", text, flags=re.I)
    return int(match.group(1)) if match else 0


def render_ranked_route_plan(route_rows: list[dict[str, Any]], source_failure_count: int, context_notes: list[str] | None = None) -> list[str]:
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
        "- First use the task context, local artifacts, and retained evidence to judge route fit; do not follow generic literature popularity without a task-specific mechanism match.",
        "- Choose the primary route from the highest combined route score after relevance filtering, review constraints, leakage-safe prior feedback, and task-context risk adjustments.",
        "- If review constraints identify small benchmark-valid routes as most actionable, treat that as route-priority evidence and do not bury those routes below generic literature priors.",
        "- If no task-context override exists, first test broad mechanism or framework-level changes that can alter the optimization frontier when allowed by the benchmark.",
        "- Then test mid-level throughput or optimizer-structure changes such as safe effective-batch reductions or parameter-group changes.",
        "- Only after at least two distinct mechanism families have been tested should the agent spend rounds on scalar fine-tuning such as final LR floors, warmdown ratios, or small constant sweeps.",
        "- For long-horizon runs, cover at least three route families in the first 10 valid rounds unless a route produces a clear best-so-far improvement and a concrete follow-up mechanism.",
        "- This is a leakage-free plan: do not use current control-arm or treatment-arm endpoint results to reorder route families during brief compilation.",
        "",
        "### Primary route",
        "",
        f"1. **{primary['label']}** (`{primary['family']}`, score={primary['score']})",
        f"   - Why first: {primary['prior']}",
        f"   - Concrete action surface: {primary['direction']}",
        f"   - Evidence IDs: {', '.join(primary['evidence_ids']) or 'local/task evidence only'}",
        "   - Expected budget-level effect: a testable prior for better endpoint under the same budget, not a guaranteed improvement.",
        f"   - Risk guardrail: {primary['risk']}",
        "",
        "### Secondary routes",
        "",
    ]
    if secondary:
        for index, row in enumerate(secondary, 2):
            lines.extend(
                [
                    f"{index}. **{row['label']}** (`{row['family']}`, score={row['score']})",
                    f"   - Use when: the primary route is invalid, crashes, or loses under equal-budget validation.",
                    f"   - Concrete action surface: {row['direction']}",
                    f"   - Evidence IDs: {', '.join(row['evidence_ids']) or 'local/task evidence only'}",
                    "   - Expected budget-level effect: only evaluate after primary failure or saturation under the same budget.",
                    f"   - Risk guardrail: {row['risk']}",
                ]
            )
    else:
        lines.append("- No secondary route cleared evidence scoring.")
    lines.extend(["", "### Lower-priority exploratory routes", ""])
    if lower_priority:
        for row in lower_priority:
            lines.append(f"- {row['label']} (`{row['family']}`): defer unless primary/secondary routes fail cleanly; risk: {row['risk']}")
    else:
        lines.append("- None.")
    lines.extend(
        [
            "",
            "### Avoid or require strong local evidence",
            "",
            "- Avoid broad architecture rewrites, weight tying, EMA evaluation swaps, new dependencies, evaluator changes, tokenizer changes, or data changes unless a prior benchmark round shows a specific need.",
            "- Avoid increasing `DEVICE_BATCH_SIZE` unless a local memory check or prior same-budget run shows it fits; prefer reducing effective batch or accumulation for batch-route tests.",
            "- Avoid repeated scalar-only schedule tuning before testing attention/window/head geometry and at least one other macro or mid-level mechanism.",
            "- Avoid carrying forward a weak local incumbent just because it is the current local best; use local feedback to diagnose whether the branch should be refined, repaired, or abandoned.",
            "- Avoid changing multiple mechanisms in one round; prefer one reversible allowed-surface mechanism per candidate.",
            "- If source failures exist, failed sources must not increase route priority.",
        ]
    )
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
    lines.extend(["", "### First-10-round portfolio", ""])
    lines.append("- Pre-register route-family allocation before execution; do not reorder it using current ablation endpoint results.")
    if portfolio_rows:
        for index, row in enumerate(portfolio_rows, start=1):
            lines.append(
                f"- Slot {index}: `{row['family']}` / {row['label']} / score={row['score']}; test one minimal, reversible mechanism on the allowed surface."
            )
    lines.extend(
        [
            "- Use at least three distinct route families in the first 10 valid rounds unless one family produces a clear best-so-far improvement and the next patch changes a concrete mechanism.",
            "- Do not spend more than two consecutive valid rounds on scalar-only tuning or one route family without a clear best-so-far result.",
            "- If a route fails or is invalid, mark the mechanism as tested and pivot to the next pre-registered slot; do not keep repairing weak variants indefinitely.",
        ]
    )
    lines.extend(
        [
            "",
            "### Round policy",
            "",
            "- Before proposing the next round, compare the current incumbent with task-context constraints, local feedback, and resource limits; choose refine, repair, pivot, or abandon based on that diagnosis.",
            "- Judge each completed candidate against prior treatment best and matched control using the declared metric direction before labeling it weak or failed.",
            "- Round 1: test the primary route with the smallest reversible patch that satisfies the task-context risk policy.",
            "- Round 2: if Round 1 improves, test one mechanism-level refinement; if it loses or crashes, pivot to the highest distinct secondary family.",
            "- Rounds 3-10: maintain route-family diversity; do not run a scalar-only local search for more than two consecutive valid rounds.",
            "- Round 10+: refine the best mechanism family, but keep one exploratory slot for a distinct macro or mid-level route when progress stalls.",
            "- During brief compilation, only leakage-safe prior feedback may override literature priors; current ablation endpoint results are post-hoc analysis only.",
        ]
    )
    return lines


def policy_pivot_rules(route_rows: list[dict[str, Any]]) -> list[str]:
    if not route_rows:
        return [
            "No strong route is available; repair retrieval, collect better task-local evidence, or run explicitly exploratory execution.",
            "Do not present a preferred route until at least one executable route family has retained evidence.",
        ]
    return [
        "Start with the primary route only if its assumptions match the task context, allowed edit surface, resource limits, and metric contract.",
        "If the primary route is invalid, crashes, exceeds budget, or loses under equal-budget validation, pivot to the highest distinct secondary route family.",
        "Do not spend more than two consecutive valid rounds on scalar-only tuning or one route family without a clear best-so-far result.",
        "After each valid benchmark result, use measured feedback to refine, repair, pivot, or abandon the current route.",
    ]


def policy_avoid_list(source_failure_count: int) -> list[str]:
    avoid = [
        "Do not change evaluator, data, tokenizer, metric parser, seed derivation, launcher semantics, or budget unless explicitly allowed.",
        "Do not treat literature, GitHub, or documentation evidence as endpoint proof.",
        "Do not change multiple mechanisms in one candidate unless the benchmark explicitly asks for a combined route.",
        "Do not keep repairing weak variants after a route family has failed under the benchmark.",
    ]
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


def selected_evidence_cards(selected: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cards: list[dict[str, Any]] = []
    for item in selected:
        entry = item.get("entry") if isinstance(item.get("entry"), dict) else {}
        card = {
            "evidence_id": item["evidence_id"],
            "title": item["title"],
            "source": item["source"],
            "evidence_type": item["evidence_type"],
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
            "evidence_type": item["evidence_type"],
            "route_families": item["families"],
            "score": item["score"],
            "rejection_reason": item["rejection_reason"],
            "noise_terms": item["noise_terms"],
            "task_anchor_count": item["task_anchor_count"],
        }
        for item in rejected
    ]


def policy_route_clusters(route_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    clusters: list[dict[str, Any]] = []
    for rank, row in enumerate(route_rows, start=1):
        evidence_ids = list(row.get("evidence_ids") or [])
        clusters.append(
            {
                "rank": rank,
                "family": row["family"],
                "label": row["label"],
                "score": row["score"],
                "supporting_evidence_ids": evidence_ids,
                "evidence_count": len(evidence_ids),
                "prior": row["prior"],
                "direction": row["direction"],
                "risk": row["risk"],
                "adjustments": {
                    "local_feedback": row.get("local_feedback_adjustment", 0.0),
                    "review": row.get("review_adjustment", 0.0),
                    "static_context": row.get("static_context_adjustment", 0.0),
                },
            }
        )
    return clusters


def build_policy_ir(
    *,
    task: str,
    selected: list[dict[str, Any]],
    rejected: list[dict[str, Any]],
    coverage: dict[str, Any],
    review_constraints: dict[str, Any],
    local_feedback: dict[str, Any],
    task_context: dict[str, Any],
    route_rows: list[dict[str, Any]],
    source_failure_count: int,
    output_name: str,
) -> dict[str, Any]:
    return {
        "contract_version": POLICY_IR_CONTRACT_VERSION,
        "source": "score_and_balance_evidence",
        "task": task,
        "task_context": task_context,
        "evidence_cards": selected_evidence_cards(selected),
        "rejected_evidence": rejected_evidence_cards(rejected),
        "route_clusters": policy_route_clusters(route_rows),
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
        "avoid_list": policy_avoid_list(source_failure_count),
        "claim_boundaries": policy_claim_boundaries(),
        "abstention": {
            "no_strong_route_available": not bool(route_rows),
            "reason": "no executable route family cleared retained-evidence scoring" if not route_rows else "",
        },
        "generated_artifacts": {
            "agent_brief": output_name,
            "evidence_scores": "evidence_scores.json",
            "balanced_evidence_selection": "balanced_evidence_selection.json",
            "route_family_coverage": "route_family_coverage.json",
            "review_constraints": "review_constraints_used.json",
        },
    }



def load_local_feedback(task_root: Path) -> dict[str, Any]:
    path = task_root / "local_feedback.json"
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return {
            "summary": f"Could not parse local_feedback.json: {exc}",
            "route_family_feedback": [],
        }
    return payload if isinstance(payload, dict) else {}


def render_local_feedback_override(local_feedback: dict[str, Any]) -> list[str]:
    if not local_feedback:
        return []
    if not feedback_is_leakage_safe(local_feedback):
        return [
            "## Local feedback override",
            "",
            "- Local feedback file was found but not marked leakage-safe for route ranking.",
            "- Current ablation control-arm or treatment-arm endpoint results must not be used to compile or reorder the treatment brief.",
            "- Ignored feedback can be reported as post-hoc analysis only; it is not part of the intervention document.",
            "",
        ]
    lines = [
        "## Local feedback override",
        "",
        "- History beats prior: measured benchmark feedback overrides literature/source ranking after each valid round.",
        "- After every valid round, choose the next candidate from measured benchmark deltas, not from the static route order alone.",
        "- Interpret feedback with the benchmark metric direction and matched comparison contract before calling a route weak, failed, or underperforming.",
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
            lines.append(f"- `{family}` / {variant} / {outcome}: {instruction}")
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
        f"Task: {task}",
        "",
        "This brief is a strong, risk-filtered execution plan compiled from retained evidence and review constraints. It is not endpoint evidence and does not override benchmark feedback.",
        "",
        "## Brief input contract",
        "",
        "- Treat this brief as a control input, not a survey or prose summary.",
        "- Keep it short enough that the downstream agent can act without rereading the full memo.",
        "- Separate macro routes from scalar fine-tuning.",
        "- State the benchmark contract, allowed edit surface, pivot rules, and escalation triggers.",
        "- If the brief does not say what to do first, when to pivot, and when to stop, it is too weak.",
        "",
        "## Evidence role",
        "",
        "- Scholarly metadata suggests route priors only.",
        "- GitHub and documentation sources support implementation feasibility only.",
        "- Local artifacts define the benchmark contract and override external suggestions.",
        "- Endpoint claims require downstream equal-budget replicated runs.",
        "- The downstream agent remains free to choose routes and must evaluate changes through the benchmark.",
        "- After the first tested round, benchmark feedback overrides external priors.",
        "- If a literature-backed route underperforms, pivot instead of repeating it.",
        "- Use the ranked route plan below to prioritize the first attempt; maintain route-family diversity only after the ranked plan has been tested.",
        "",
    ]
    context_lines = render_task_context(task_context or {}, context_notes)
    if context_lines:
        lines.extend(context_lines)
        lines.extend([
            "- Apply the task context override before the ranked route plan.",
            "- If task context conflicts with generic literature/source ranking, follow task context unless local benchmark feedback proves otherwise.",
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
    lines.extend(render_ranked_route_plan(ranked_routes, source_failure_count, context_notes))
    if feedback_lines:
        lines.extend(["", "## Local feedback reminder", ""])
        lines.append("- The local feedback override above remains active for every round; do not treat the static route table as a fixed script.")
    lines.extend(["", "## Route priors and evidence table", ""])
    lines.extend([
        "",
        "| Route family | Evidence IDs | Prior | Feasible action surface | Main risk |",
        "|---|---|---|---|---|",
    ])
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
    sources = review_constraints.get("sources") or []
    reviewer_type = review_constraints.get("reviewer_type") or ("proxy_model_review" if "proxy_review_response.json" in sources else "unspecified")
    if sources:
        lines.append(f"- Review source files: {', '.join(str(source) for source in sources)}")
        lines.append(f"- Review type: {reviewer_type}")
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

    lines.extend(
        [
            "",
            "## Mandatory constraints",
            "",
            "- Modify only files or components explicitly allowed by the downstream benchmark or task context.",
            "- Preserve data, evaluator, tokenizer, metric parser, launcher, seed derivation, and budget.",
            "- Optimize the benchmark endpoint metric under equal budget; do not treat retrieval evidence as endpoint proof.",
        "- Use external evidence to propose diverse candidates, but let measured benchmark feedback decide continuation or pivot.",
        "- When a route family has already failed under the benchmark, do not repeat minor variants unless there is a concrete new mechanism.",
        "- Record crashes, invalid proposals, time, tokens, and route-family usage as analysis evidence.",
        "- Machine-readable route policy: `policy_ir.json` is the authoritative evidence-to-policy artifact for auditing this brief.",
        "",
        "## Coverage summary",
        "",
        ]
    )
    for family, count in coverage["selected_family_counts"].items():
        status = "covered" if count else "missing"
        lines.append(f"- {family}: {count} selected evidence item(s), {status}")
    if coverage["rejected_count"]:
        lines.append(f"- rejected noisy/low-relevance sources: {coverage['rejected_count']}")
    return "\n".join(lines) + "\n"


def write_outputs(task_root: Path, scored: list[dict[str, Any]], selected: list[dict[str, Any]], task: str, write_agent_brief: bool) -> None:
    rejected = [item for item in scored if item["rejected"]]
    task_context = load_task_context(task_root)
    registry = load_registry(task_root)
    taxonomy = route_taxonomy_metadata(task, task_context, registry)
    coverage = {
        "schema_version": 1,
        "taxonomy_mode": taxonomy["mode"],
        "lm_domain_pack_used": taxonomy["lm_domain_pack_used"],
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
    review_constraints = load_review_constraints(task_root)
    (task_root / "review_constraints_used.json").write_text(json.dumps(review_constraints, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    local_feedback = load_local_feedback(task_root)
    if task_context:
        (task_root / "task_context_used.json").write_text(json.dumps(task_context, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    brief = render_brief(task, selected, coverage, review_constraints, local_feedback, task_context)
    output_name = "agent_brief.md" if write_agent_brief else "balanced_agent_brief.md"
    source_failure_count = extract_source_failure_count(review_constraints)
    ranked_routes = route_scores(selected, len(rejected) + source_failure_count, task_context, local_feedback, review_constraints)
    ranked_routes, _ = rerank_routes_for_task_context(ranked_routes, task_context)
    policy_ir = build_policy_ir(
        task=task,
        selected=selected,
        rejected=rejected,
        coverage=coverage,
        review_constraints=review_constraints,
        local_feedback=local_feedback,
        task_context=task_context,
        route_rows=ranked_routes,
        source_failure_count=source_failure_count,
        output_name=output_name,
    )
    (task_root / "policy_ir.json").write_text(json.dumps(policy_ir, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (task_root / output_name).write_text(brief, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Score evidence, reject noisy sources, and build a route-family-balanced agent brief.")
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--task", default="Use retained evidence to support a downstream research agent under the current benchmark contract.")
    parser.add_argument("--min-per-family", type=int, default=1)
    parser.add_argument("--max-per-family", type=int, default=4)
    parser.add_argument("--max-total", type=int, default=18)
    parser.add_argument("--write-agent-brief", action="store_true", help="Write balanced output to agent_brief.md instead of balanced_agent_brief.md.")
    args = parser.parse_args()

    registry = load_registry(args.task_root)
    task_context = load_task_context(args.task_root)
    configure_task_taxonomy(args.task, task_context, registry)
    scored = [score_entry(entry, index) for index, entry in enumerate(registry, 1)]
    selected = select_balanced(scored, args.min_per_family, args.max_per_family, args.max_total)
    write_outputs(args.task_root, scored, selected, args.task, args.write_agent_brief)
    print(f"Wrote: {args.task_root / 'evidence_scores.json'}")
    print(f"Wrote: {args.task_root / 'rejected_sources.json'}")
    print(f"Wrote: {args.task_root / 'route_family_coverage.json'}")
    print(f"Wrote: {args.task_root / 'policy_ir.json'}")
    print(f"Wrote: {args.task_root / ('agent_brief.md' if args.write_agent_brief else 'balanced_agent_brief.md')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
