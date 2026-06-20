#!/usr/bin/env python3
"""Build and verify task-level execution contracts for EGAB handoffs."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


CONTRACT_VERSION = "egab.task_execution_contract.v1"
MAX_SOURCE_CHARS = 40000
LOCAL_SUFFIXES = {".md", ".txt", ".json", ".jsonl", ".csv", ".tsv", ".yaml", ".yml"}
FORBIDDEN_SOURCE_FRAGMENTS = {
    "hidden",
    "gold",
    "target_lock",
    "baseline_trajectory",
    "no_brief_results",
    "sibling",
    "endpoint_score",
    "scores_",
    "debug.log",
}

ZERO_BASED_PATTERNS = [
    re.compile(r"\b0[-\s]?based\b", re.I),
    re.compile(r"\bzero[-\s]?based\b", re.I),
    re.compile(r"\bstarts?\s+(?:at|from)\s+0\b", re.I),
    re.compile(r"\bindex(?:es|ing)?\s+(?:starts?|begins?)\s+(?:at|from)\s+0\b", re.I),
]
ONE_BASED_PATTERNS = [
    re.compile(r"\b1[-\s]?based\b", re.I),
    re.compile(r"\bone[-\s]?based\b", re.I),
    re.compile(r"\bstarts?\s+(?:at|from)\s+1\b", re.I),
    re.compile(r"\bindex(?:es|ing)?\s+(?:starts?|begins?)\s+(?:at|from)\s+1\b", re.I),
]
INDEX_SCOPE_PATTERN = re.compile(r"\b(step|history_index|visible step|index|turn|round|position)\b", re.I)
FORBIDDEN_LINE_PATTERN = re.compile(
    r"\b(forbidden|do not use|must not use|exclude|excluded|label leakage|leakage|hidden label)\b",
    re.I,
)
FIELD_TOKEN_PATTERN = re.compile(r"`([A-Za-z_][A-Za-z0-9_]{1,63})`|\"([A-Za-z_][A-Za-z0-9_]{1,63})\"|'([A-Za-z_][A-Za-z0-9_]{1,63})'")
SNAKE_FIELD_PATTERN = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]{2,63}\b")
VALID_STEP_AGENT_PATTERN = re.compile(
    r"(?:step\s*)?(\d{1,4})\s*(?:[|:,-]|->)\s*([A-Za-z][A-Za-z0-9_ .-]{1,80})(?::|$)",
    re.I,
)


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_json(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def context_text(value: Any) -> str:
    values: list[str] = []

    def collect(item: Any) -> None:
        if isinstance(item, dict):
            for nested in item.values():
                collect(nested)
        elif isinstance(item, list):
            for nested in item:
                collect(nested)
        elif item is not None:
            values.append(str(item))

    collect(value)
    return " ".join(values)


def normalize_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def compact_text(value: object, limit: int = 500) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip(" ,;:") + "..."


def source_is_allowed(path: Path, task_root: Path) -> bool:
    try:
        relative = str(path.resolve().relative_to(task_root.resolve()))
    except (OSError, ValueError):
        return False
    lowered = relative.lower()
    if any(fragment in lowered for fragment in FORBIDDEN_SOURCE_FRAGMENTS):
        return False
    return path.is_file() and path.suffix.lower() in LOCAL_SUFFIXES


def source_rows(task_root: Path, policy_ir: dict[str, Any] | None = None) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    task_context = read_json(task_root / "task_context.json")
    if isinstance(task_context, dict):
        rows.append(
            {
                "source_path": "task_context.json",
                "source_role": "task_context",
                "text": json.dumps(task_context, ensure_ascii=False, sort_keys=True),
            }
        )
    if isinstance(policy_ir, dict) and policy_ir:
        subset = {
            key: policy_ir.get(key)
            for key in [
                "task",
                "task_context",
                "task_profile",
                "diagnostic_prior",
                "route_clusters",
                "known_failure_modes",
            ]
            if key in policy_ir
        }
        rows.append(
            {
                "source_path": "policy_ir.json",
                "source_role": "policy_ir",
                "text": json.dumps(subset, ensure_ascii=False, sort_keys=True),
            }
        )
    facts = read_json(task_root / "resource_prior_facts.json")
    if isinstance(facts, dict) and isinstance(facts.get("facts"), list):
        for fact in facts["facts"]:
            if not isinstance(fact, dict):
                continue
            rows.append(
                {
                    "source_path": str(fact.get("source_path") or "resource_prior_facts.json"),
                    "source_role": str(fact.get("fact_type") or "source_fact"),
                    "text": " ".join(
                        [
                            str(fact.get("evidence_span") or ""),
                            json.dumps(fact.get("normalized") or {}, ensure_ascii=False, sort_keys=True),
                        ]
                    ),
                }
            )
    for dirname in ["source_docs", "parsed_docs", "public_assets"]:
        directory = task_root / dirname
        if not directory.is_dir():
            continue
        for path in sorted(directory.rglob("*"))[:80]:
            if not source_is_allowed(path, task_root):
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="replace")[:MAX_SOURCE_CHARS]
            except OSError:
                continue
            rows.append(
                {
                    "source_path": str(path.relative_to(task_root)),
                    "source_role": dirname,
                    "text": text,
                }
            )
    return rows


def split_candidate_lines(text: str) -> list[str]:
    return [
        compact_text(raw, 900)
        for raw in re.split(r"[\n\r]+|(?<=[.;])\s+", text)
        if len(raw.strip()) >= 8
    ]


def basis_for_line(line: str) -> str:
    zero = any(pattern.search(line) for pattern in ZERO_BASED_PATTERNS)
    one = any(pattern.search(line) for pattern in ONE_BASED_PATTERNS)
    lowered = line.lower()
    if zero and not one:
        return "0-based"
    if one and not zero:
        return "1-based"
    if "step {idx}" in lowered or "step {i}" in lowered or ("enumerate(" in lowered and "step" in lowered):
        return "0-based"
    return ""


def scope_for_line(line: str) -> str:
    lowered = line.lower()
    if "history_index" in lowered:
        return "history_index"
    if "visible" in lowered and "step" in lowered:
        return "visible_step_index"
    if "step" in lowered:
        return "step_index"
    if "turn" in lowered:
        return "turn_index"
    if "round" in lowered:
        return "round_index"
    return "index"


def extract_field_names(line: str) -> list[str]:
    fields: list[str] = []
    for match in FIELD_TOKEN_PATTERN.finditer(line):
        value = next(group for group in match.groups() if group)
        fields.append(value)
    lowered = line.lower()
    if any(term in lowered for term in ["field", "schema", "column", "preserve", "keep", "retain", "include"]):
        for token in SNAKE_FIELD_PATTERN.findall(line):
            if token.lower() in {
                "field",
                "fields",
                "schema",
                "column",
                "columns",
                "preserve",
                "retain",
                "include",
                "output",
                "format",
                "json",
                "csv",
            }:
                continue
            if "_" in token or token in {"name", "role", "id"}:
                fields.append(token)
    return sorted(dict.fromkeys(fields))


def add_unique(rows: list[dict[str, Any]], row: dict[str, Any], key_fields: list[str]) -> None:
    key = tuple(json.dumps(row.get(field), sort_keys=True) for field in key_fields)
    for existing in rows:
        existing_key = tuple(json.dumps(existing.get(field), sort_keys=True) for field in key_fields)
        if key == existing_key:
            return
    rows.append(row)


def extract_indexing_contracts(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    contracts: list[dict[str, Any]] = []
    for source in rows:
        for line in split_candidate_lines(source["text"]):
            if not INDEX_SCOPE_PATTERN.search(line):
                continue
            basis = basis_for_line(line)
            if not basis:
                continue
            add_unique(
                contracts,
                {
                    "scope": scope_for_line(line),
                    "basis": basis,
                    "must_preserve_exact_basis": True,
                    "evidence": line,
                    "source_path": source["source_path"],
                    "source_role": source["source_role"],
                    "confidence": 0.86 if "based" in line.lower() else 0.72,
                },
                ["scope", "basis", "evidence"],
            )
    return contracts[:12]


def extract_field_preservation_contracts(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    contracts: list[dict[str, Any]] = []
    trigger = re.compile(r"\b(preserve|retain|keep|do not drop|history items use|items use|field preservation|name|role)\b", re.I)
    strong_preservation = re.compile(r"\b(preserve|retain|keep|do not drop|history items use|items use|field preservation)\b", re.I)
    for source in rows:
        for line in split_candidate_lines(source["text"]):
            if not trigger.search(line):
                continue
            if FORBIDDEN_LINE_PATTERN.search(line):
                continue
            fields = extract_field_names(line)
            if not fields:
                continue
            identity_fields = {"name", "role", "content"} & set(fields)
            if strong_preservation.search(line) or (identity_fields and "history" in line.lower()):
                add_unique(
                    contracts,
                    {
                        "scope": "input_or_output_record",
                        "required_fields": fields[:16],
                        "must_preserve": True,
                        "evidence": line,
                        "source_path": source["source_path"],
                        "source_role": source["source_role"],
                        "confidence": 0.78,
                    },
                    ["scope", "required_fields", "evidence"],
                )
    return contracts[:12]


def extract_forbidden_field_contracts(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    contracts: list[dict[str, Any]] = []
    def answer_field_like(fields: list[str]) -> bool:
        lowered = {field.lower() for field in fields}
        return any(field.startswith("mistake_") for field in lowered) or bool(
            lowered & {"labels", "label", "target", "answer", "is_correct", "is_corrected"}
        )

    for source in rows:
        in_forbidden_section = False
        raw_lines = source["text"].splitlines()
        candidate_lines = split_candidate_lines(source["text"])
        for raw_line in raw_lines:
            line = compact_text(raw_line, 900)
            if not line:
                continue
            heading = line.lstrip("#").strip().lower() if line.startswith("#") else ""
            if heading and not any(term in heading for term in ["forbidden", "exclude", "leakage"]):
                in_forbidden_section = False
            if (
                in_forbidden_section
                and not line.lstrip().startswith("-")
                and not line.endswith(":")
                and not FORBIDDEN_LINE_PATTERN.search(line)
            ):
                in_forbidden_section = False
            if FORBIDDEN_LINE_PATTERN.search(line):
                in_forbidden_section = True
            if not in_forbidden_section and not FORBIDDEN_LINE_PATTERN.search(line):
                continue
            if not line.lstrip().startswith("-") and not FORBIDDEN_LINE_PATTERN.search(line):
                continue
            fields = extract_field_names(line)
            if not fields:
                continue
            if not in_forbidden_section and not answer_field_like(fields):
                continue
            add_unique(
                contracts,
                {
                    "scope": "prediction_input",
                    "forbidden_fields": fields[:24],
                    "must_not_use_for_prediction": True,
                    "evidence": line,
                    "source_path": source["source_path"],
                    "source_role": source["source_role"],
                    "confidence": 0.82,
                },
                ["scope", "forbidden_fields", "evidence"],
            )
        for line in candidate_lines:
            fields = extract_field_names(line)
            if not FORBIDDEN_LINE_PATTERN.search(line) and not ("answer field" in line.lower() and answer_field_like(fields)):
                continue
            if not fields:
                continue
            add_unique(
                contracts,
                {
                    "scope": "prediction_input",
                    "forbidden_fields": fields[:24],
                    "must_not_use_for_prediction": True,
                    "evidence": line,
                    "source_path": source["source_path"],
                    "source_role": source["source_role"],
                    "confidence": 0.82,
                },
                ["scope", "forbidden_fields", "evidence"],
            )
    return contracts[:12]


def extract_output_contracts(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    contracts: list[dict[str, Any]] = []
    trigger = re.compile(r"\b(output|submission|prediction|answer|schema|format|parser|json|csv|column|field)\b", re.I)
    for source in rows:
        for line in split_candidate_lines(source["text"]):
            if not trigger.search(line):
                continue
            fields = extract_field_names(line)
            add_unique(
                contracts,
                {
                    "scope": "candidate_output",
                    "required_fields": fields[:16],
                    "evidence": line,
                    "source_path": source["source_path"],
                    "source_role": source["source_role"],
                    "confidence": 0.7,
                },
                ["scope", "required_fields", "evidence"],
            )
    return contracts[:16]


def clean_agent_name(value: str) -> str:
    value = re.sub(r"\s+", " ", value).strip(" -|:;,")
    if len(value) > 48:
        value = value[:48].rstrip()
    return value


def extract_valid_pair_contracts(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    contracts: list[dict[str, Any]] = []
    for source in rows:
        pairs: list[dict[str, Any]] = []
        for line in split_candidate_lines(source["text"]):
            lowered = line.lower()
            if "step" not in lowered and "agent" not in lowered:
                continue
            for match in VALID_STEP_AGENT_PATTERN.finditer(line):
                agent = clean_agent_name(match.group(2))
                if not agent or agent.lower() in {"step", "agent", "role", "name"}:
                    continue
                pairs.append({"step": int(match.group(1)), "agent": agent})
        deduped: list[dict[str, Any]] = []
        seen: set[tuple[int, str]] = set()
        for pair in pairs:
            key = (int(pair["step"]), str(pair["agent"]))
            if key in seen:
                continue
            seen.add(key)
            deduped.append(pair)
        if len(deduped) >= 2:
            contracts.append(
                {
                    "scope": "step_agent_pair",
                    "fields": ["step", "agent"],
                    "valid_pairs": deduped[:40],
                    "must_choose_agent_from_same_step": True,
                    "evidence": f"Extracted {len(deduped)} valid step-agent pairs from {source['source_path']}.",
                    "source_path": source["source_path"],
                    "source_role": source["source_role"],
                    "confidence": 0.82,
                }
            )
    return contracts[:4]


def brief_must_include(contract: dict[str, Any]) -> list[str]:
    required: list[str] = []
    for item in contract.get("indexing_contracts", []):
        if isinstance(item, dict) and item.get("basis"):
            required.append(str(item["basis"]))
            required.append(str(item.get("scope") or "index"))
    for item in contract.get("field_preservation_contracts", []):
        if isinstance(item, dict):
            required.extend(normalize_list(item.get("required_fields")))
    for item in contract.get("forbidden_field_contracts", []):
        if isinstance(item, dict):
            required.extend(normalize_list(item.get("forbidden_fields")))
    if contract.get("valid_value_contracts"):
        required.append("valid step-agent pairs")
    return sorted(dict.fromkeys(required))


def build_task_execution_contract(task_root: Path, policy_ir: dict[str, Any] | None = None) -> dict[str, Any]:
    task_root = task_root.expanduser().resolve()
    rows = source_rows(task_root, policy_ir)
    contract = {
        "contract_version": CONTRACT_VERSION,
        "status": "empty",
        "generated_at": now_iso(),
        "task_root": str(task_root),
        "source_count": len(rows),
        "indexing_contracts": extract_indexing_contracts(rows),
        "field_preservation_contracts": extract_field_preservation_contracts(rows),
        "forbidden_field_contracts": extract_forbidden_field_contracts(rows),
        "output_contracts": extract_output_contracts(rows),
        "valid_value_contracts": extract_valid_pair_contracts(rows),
        "forbidden_drift": [
            "Do not change an extracted index basis, output schema, identity field, or valid value set in the downstream prompt.",
            "Do not collapse task-specific identity fields into generic role labels when source artifacts expose a specific name/identity field.",
            "Do not infer answers outside the extracted valid output domain unless the downstream run records a new free-route contract.",
        ],
        "claim_boundary": "Task execution contracts preserve benchmark-visible format and identity constraints; they are not endpoint evidence.",
    }
    if any(
        contract[key]
        for key in [
            "indexing_contracts",
            "field_preservation_contracts",
            "forbidden_field_contracts",
            "output_contracts",
            "valid_value_contracts",
        ]
    ):
        contract["status"] = "ok"
    contract["brief_must_include"] = brief_must_include(contract)
    return contract


def render_task_execution_contract_appendix(contract: dict[str, Any]) -> str:
    if not isinstance(contract, dict) or contract.get("status") not in {"ok", "partial"}:
        return ""
    lines = [
        "## Task Execution Contract Appendix",
        "",
        "These source-derived constraints override generic summary wording during downstream execution.",
    ]
    indexing = [item for item in contract.get("indexing_contracts", []) if isinstance(item, dict)]
    if indexing:
        lines.extend(["", "### Indexing", ""])
        for item in indexing[:8]:
            basis = str(item.get("basis") or "")
            scope = str(item.get("scope") or "index")
            opposite = "1-based" if basis == "0-based" else "0-based" if basis == "1-based" else "another basis"
            lines.append(f"- `{scope}` must stay `{basis}`; do not convert it to {opposite}. Evidence: {item.get('evidence', '')}")
    fields = [item for item in contract.get("field_preservation_contracts", []) if isinstance(item, dict)]
    if fields:
        lines.extend(["", "### Field Preservation", ""])
        for item in fields[:8]:
            required = ", ".join(f"`{field}`" for field in normalize_list(item.get("required_fields"))[:12])
            lines.append(f"- Preserve fields {required}; do not collapse them into generic labels. Evidence: {item.get('evidence', '')}")
    outputs = [item for item in contract.get("output_contracts", []) if isinstance(item, dict)]
    if outputs:
        lines.extend(["", "### Output Format", ""])
        for item in outputs[:6]:
            fields_text = ", ".join(f"`{field}`" for field in normalize_list(item.get("required_fields"))[:10])
            suffix = f" Required fields: {fields_text}." if fields_text else ""
            lines.append(f"- Candidate output must respect this public contract.{suffix} Evidence: {item.get('evidence', '')}")
    forbidden_fields = [item for item in contract.get("forbidden_field_contracts", []) if isinstance(item, dict)]
    if forbidden_fields:
        lines.extend(["", "### Forbidden Fields", ""])
        for item in forbidden_fields[:6]:
            fields_text = ", ".join(f"`{field}`" for field in normalize_list(item.get("forbidden_fields"))[:16])
            if fields_text:
                lines.append(f"- Do not use fields {fields_text} for prediction. Evidence: {item.get('evidence', '')}")
    valid_values = [item for item in contract.get("valid_value_contracts", []) if isinstance(item, dict)]
    if valid_values:
        lines.extend(["", "### Valid Step-Agent Pairs", ""])
        for item in valid_values[:2]:
            pairs = item.get("valid_pairs") if isinstance(item.get("valid_pairs"), list) else []
            rendered_pairs = []
            for pair in pairs[:12]:
                if isinstance(pair, dict):
                    rendered_pairs.append(f"{pair.get('step')}:{pair.get('agent')}")
            if rendered_pairs:
                lines.append("- Valid step-agent pairs: " + "; ".join(rendered_pairs))
            if item.get("must_choose_agent_from_same_step") is True:
                lines.append("- Choose the agent from the same selected step; do not predict a step and unrelated agent independently.")
    drift = normalize_list(contract.get("forbidden_drift"))
    if drift:
        lines.extend(["", "### Drift Guards", ""])
        for item in drift:
            lines.append(f"- {item}")
    return "\n".join(lines).rstrip() + "\n"


def has_negated_phrase(text: str, phrase: str) -> bool:
    escaped = re.escape(phrase)
    return bool(
        re.search(rf"\b(?:not|no|never)\s+{escaped}\b", text, flags=re.I)
        or re.search(rf"\bdo\s+not\s+(?:use|convert(?:\s+\w+){{0,4}}\s+to)?\s*{escaped}\b", text, flags=re.I)
    )


def text_contains_index_basis(text: str, basis: str) -> bool:
    patterns = ZERO_BASED_PATTERNS if basis == "0-based" else ONE_BASED_PATTERNS if basis == "1-based" else []
    return any(pattern.search(text) for pattern in patterns)


def text_contains_forbidden_basis(text: str, required_basis: str) -> bool:
    forbidden = "1-based" if required_basis == "0-based" else "0-based" if required_basis == "1-based" else ""
    if not forbidden:
        return False
    if not text_contains_index_basis(text, forbidden):
        return False
    return not has_negated_phrase(text, forbidden)


def task_execution_contract_errors(contract: Any, brief_text: str) -> list[str]:
    if not isinstance(contract, dict) or contract.get("status") not in {"ok", "partial"}:
        return []
    errors: list[str] = []
    lowered = brief_text.lower()
    if "task execution contract" not in lowered and "execution contract appendix" not in lowered:
        errors.append("agent_brief.md missing task execution contract section")
    for index, item in enumerate(contract.get("indexing_contracts", [])):
        if not isinstance(item, dict):
            continue
        basis = str(item.get("basis") or "")
        if basis and not text_contains_index_basis(brief_text, basis):
            errors.append(f"task_execution_contract.indexing_contracts[{index}] basis `{basis}` is not preserved in agent_brief.md")
        if text_contains_forbidden_basis(brief_text, basis):
            forbidden = "1-based" if basis == "0-based" else "0-based"
            errors.append(
                f"task_execution_contract.indexing_contracts[{index}] requires `{basis}` but agent_brief.md contains non-negated `{forbidden}`"
            )
    for index, item in enumerate(contract.get("field_preservation_contracts", [])):
        if not isinstance(item, dict):
            continue
        missing = [
            field
            for field in normalize_list(item.get("required_fields"))[:16]
            if field.lower() not in lowered
        ]
        if missing:
            errors.append(
                f"task_execution_contract.field_preservation_contracts[{index}] fields missing from agent_brief.md: {', '.join(missing)}"
            )
    for index, item in enumerate(contract.get("forbidden_field_contracts", [])):
        if not isinstance(item, dict):
            continue
        missing = [
            field
            for field in normalize_list(item.get("forbidden_fields"))[:24]
            if field.lower() not in lowered
        ]
        if missing:
            errors.append(
                f"task_execution_contract.forbidden_field_contracts[{index}] forbidden fields missing from agent_brief.md: {', '.join(missing)}"
            )
    for index, item in enumerate(contract.get("valid_value_contracts", [])):
        if not isinstance(item, dict):
            continue
        pairs = item.get("valid_pairs") if isinstance(item.get("valid_pairs"), list) else []
        if not pairs:
            continue
        if "valid step-agent pairs" not in lowered and "valid pairs" not in lowered:
            errors.append(f"task_execution_contract.valid_value_contracts[{index}] valid pair set is not named in agent_brief.md")
            continue
        first = pairs[0] if isinstance(pairs[0], dict) else {}
        first_step = str(first.get("step") or "")
        first_agent = str(first.get("agent") or "").lower()
        if first_step and first_step not in brief_text:
            errors.append(f"task_execution_contract.valid_value_contracts[{index}] sample step `{first_step}` missing from agent_brief.md")
        if first_agent and first_agent not in lowered:
            errors.append(f"task_execution_contract.valid_value_contracts[{index}] sample value `{first.get('agent')}` missing from agent_brief.md")
    return errors
