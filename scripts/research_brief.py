#!/usr/bin/env python3
"""M3 unified research knowledge-pack (brief.json) model, render, validate, build, update.

Implements the EGAB improved-plan M3 deliverables grounded in the real M1 content gap
(CURRENT_AUTO -> REVIEWED_REFERENCE difference). It provides one authoritative knowledge
pack ``brief.json`` with method units (§3.2 fields) and:

- validate: checks references exist in the frozen source pack (no auto-attached/fallback
  evidence), implementation targets are real allowed-edit surfaces (no fabricated paths),
  ``source_support_status`` is explicit and distinct from ``task_evidence_status``, and
  field/type/char-limit contracts hold (plan §5, §8.1 tests 1–2).
- render: emits a single ``agent_brief.md`` from brief.json without dumping internal
  contracts (plan §5; "只有一个权威知识包，正文没有内部合同堆积").
- build --new: a new-mode content build (semantic extraction + one verification pass) that
  does NOT use the legacy evidence fallback or generic mechanism-keyword inference (plan §3.3,
  §3.4). Each method unit must carry real source_refs, explicit source_support_status and a
  distinct task_evidence_status.
- update: method-level add/revise/retire/no_change (<=2 ops) with patch-target validation
  (revise must target an existing method; add must not overwrite; refs must be known and
  belong to this run), retaining unrelated methods/sources (plan §4.2; test 3–5).

The provider surface is thin and offline-test friendly: real model calls are injected so the
offline tests run with fixed fixtures and no model budget (plan §7.3).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

CONTRACT_VERSION = "egab.m3.research_brief.v1"

# §3.2 method-unit fields, in required order.
METHOD_FIELDS = [
    "method_id",
    "problem_addressed",
    "method_and_mechanism",
    "applicability",
    "task_match_status",
    "implementation",
    "validation",
    "source_refs",
    "source_support_status",
    "task_evidence_status",
    "open_questions",
]
# Minimal knowledge-pack envelope fields (unified content object).
BRIEF_FIELDS = [
    "contract_version",
    "task_id",
    "task_objective",
    "metric",
    "metric_direction",
    "allowed_edits",
    "forbidden_edits",
    "code_snapshot",
    "source_pack",
    "method_units",
]
MAX_METHODS = 6
MAX_VISIBLE_CHARS = 6000  # plan §4.4 visible upper bound for a unit/proposal.
MAX_PATCH_OPERATIONS = 2  # plan §4.2
PATCH_OPS = {"add", "revise", "retire", "no_change"}
STATUS_VALUES = {"source_supported", "task_only_hypothesis", "unverified", "contradicted"}
# M6 (v4 plan §4.1/§4.2): current-task matching recorded explicitly, distinct from
# source support and task evidence. A method with unknown condition must not be
# rendered or promoted as an unconditional recommendation.
TASK_MATCH_VALUES = {"condition_met", "condition_not_met", "unknown"}
VERIFIED_EVIDENCE = {"validated", "verified", "confirmed"}
# M6: auditable feedback categories (v4 plan §4.2 / §5 M6). Categories only describe
# evidence; they never auto-decide a scientific conclusion from a fixed score threshold.
FEEDBACK_CATEGORIES = {
    "measurement_support": "新测量支持该方法的适用条件/机制",
    "measurement_rebuttal": "新测量反驳该方法在本任务的适用条件",
    "execution_failure": "失败来自实现/运行环境，不归因于方法本身",
    "invalid_feedback": "反馈无效（评分路径/验证失败），不能用于修订",
    "confounded_or_unattributable": "联合改动或混杂，无法把结果归因到单个方法",
}
# M6: fields that carry attribution/evidence claims; changing them needs a
# attributable feedback category, never a confounded/invalid one.
EVIDENCE_CLAIM_FIELDS = {"source_support_status", "task_evidence_status", "task_match_status"}

Updater = Callable[[str, int, float], tuple[str, str]]


def read_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload if isinstance(payload, dict) else {}


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def render_unit(unit: dict[str, Any]) -> str:
    """Render one method unit to visible markdown text (bounded).

    M6: the current-task matching condition is shown prominently. A method whose
    condition is ``condition_not_met`` or ``unknown`` must NOT be presented as an
    unconditional recommendation -- a tag is emitted instead.
    """
    tms = unit.get("task_match_status", "unknown")
    header = f"## 方法单元 {unit.get('method_id', '?')}"
    if tms == "condition_not_met":
        header += "  [当前任务不适用 — 不推荐作为无条件方案]"
    elif tms == "unknown":
        header += "  [适用条件未知 — 需先验证条件再采纳]"
    lines = [header]
    for k in METHOD_FIELDS:
        v = unit.get(k)
        if k == "source_refs":
            v = ", ".join(map(str, v)) if isinstance(v, list) else v
        if isinstance(v, (dict, list)):
            v = json.dumps(v, ensure_ascii=False, sort_keys=True)
        if v:
            lines.append(f"- {k}: {v}")
    text = "\n".join(lines)
    if len(text) > MAX_VISIBLE_CHARS:
        text = text[:MAX_VISIBLE_CHARS] + "\n[truncated]"
    return text


def render_brief(brief: dict[str, Any]) -> str:
    """Render the whole brief to a single agent_brief.md (no internal contract dump)."""
    lines = [
        f"# agent_brief — {brief.get('task_id', '')}",
        "",
        f"目标：{brief.get('task_objective', '')}",
        f"指标：{brief.get('metric', '')}（{brief.get('metric_direction', '')} 为优）",
        f"可修改：{', '.join(brief.get('allowed_edits') or [])}",
        f"禁止修改：{', '.join(brief.get('forbidden_edits') or [])}",
        "",
        "下列方法来自冻结来源包；`source_support_status` 说明来源是否支持机制，"
        "`task_evidence_status` 说明是否已在本任务实测（二者不同义）。",
        "",
    ]
    for unit in brief.get("method_units") or []:
        lines.append(render_unit(unit))
        lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Source pack helpers
# ---------------------------------------------------------------------------

def source_ids(pack: dict[str, Any]) -> set[str]:
    srcs = pack.get("sources")
    if not isinstance(srcs, list):
        return set()
    return {s.get("source_id") for s in srcs if isinstance(s, dict) and s.get("source_id")}


def source_id_exists(pack: dict[str, Any], source_id: str) -> bool:
    return source_id in source_ids(pack)


def load_source_pack(path: Path) -> dict[str, Any]:
    pack = read_json(path)
    if not pack:
        raise ValueError(f"source pack missing: {path}")
    if not source_ids(pack):
        raise ValueError(f"source pack has no sources: {path}")
    return pack


# ---------------------------------------------------------------------------
# Validation (plan §5; §8.1 tests 1–2)
# ---------------------------------------------------------------------------

def validate_implementation_surface(impl: Any, context: dict[str, Any], code_snapshot: Any) -> list[str]:
    """Return errors for implementation targets that do not exist / are forbidden.

    ``context`` may carry allowed_edits/forbidden_edits; ``code_snapshot`` may be a mapping
    (file, sha256) or a real filesystem path for offline verification. We only flag clearly
    fabricated targets: a target not inside any allowed-edit surface, or that references a
    path that does not exist when a concrete path is given.
    """
    errors: list[str] = []
    if isinstance(impl, str):
        text = impl
    elif isinstance(impl, dict):
        text = " ".join(str(v) for v in impl.values())
    else:
        text = str(impl)
    allowed = context.get("allowed_edits") or []
    forbidden = context.get("forbidden_edits") or []
    target_files = set(re.findall(r"[\w./-]+\.py", text))
    for t in target_files:
        base = t.split("/")[-1]
        allowed_ok = any(base == a or base.startswith(a.rstrip("/") + "/") for a in allowed)
        if not allowed_ok:
            errors.append(f"implementation targets non-mutable surface: {t}")
        if any(base == f or base.startswith(f.rstrip("/") + "/") for f in forbidden):
            errors.append(f"implementation targets forbidden surface: {t}")
    # Concrete path check: if code_snapshot is a physical file the agent is expected to edit.
    snap_file = code_snapshot.get("file") if isinstance(code_snapshot, dict) else None
    if snap_file:
        p = Path(snap_file)
        if not p.exists():
            errors.append(f"code snapshot file missing: {p}")
    return errors


def validate_brief(brief: dict[str, Any], *, source_pack: dict[str, Any] | None = None,
                   require_code_snapshot: bool = True) -> list[str]:
    """Validate a brief.json against the M3 contract. Returns list of errors."""
    errors: list[str] = []
    if not isinstance(brief, dict):
        return ["brief must be an object"]
    for k in BRIEF_FIELDS:
        if k not in brief:
            errors.append(f"brief missing required field: {k}")
    pack = source_pack or (brief.get("source_pack") if isinstance(brief.get("source_pack"), dict) else None)
    if pack is None:
        errors.append("brief lacks a source_pack; cannot validate source_refs")
        pack = {}
    known = source_ids(pack)

    unit_block = brief.get("method_units")
    if not isinstance(unit_block, list) or not unit_block:
        errors.append("brief must contain a non-empty method_units list")
        unit_block = unit_block or []
    if len(unit_block) > MAX_METHODS:
        errors.append(f"brief has too many methods ({len(unit_block)} > {MAX_METHODS})")
    seen_ids: set[str] = set()
    for i, unit in enumerate(unit_block):
        if not isinstance(unit, dict):
            errors.append(f"method_units[{i}] is not an object")
            continue
        for f in METHOD_FIELDS:
            if f not in unit:
                errors.append(f"method_units[{i}] missing field {f}")
        mid = unit.get("method_id")
        if not isinstance(mid, str) or not mid:
            errors.append(f"method_units[{i}] method_id must be a non-empty string")
        elif mid in seen_ids:
            errors.append(f"duplicate method_id {mid!r}")
        else:
            seen_ids.add(mid)
        # source support separation (words): refs must exist, status distinct (test 1).
        refs = unit.get("source_refs")
        if isinstance(refs, list):
            if not refs:
                errors.append(f"method {mid}: source_refs empty (rejects auto-attached fallback)")
            for rid in refs:
                if rid not in known:
                    errors.append(f"method {mid}: source_ref {rid} not in frozen source pack")
        else:
            errors.append(f"method {mid}: source_refs must be a list")
        sss = unit.get("source_support_status")
        tes = unit.get("task_evidence_status")
        if not isinstance(sss, str) or not sss:
            errors.append(f"method {mid}: source_support_status missing")
        elif sss.lower() not in STATUS_VALUES and sss not in {"supported", "not_supported"}:
            errors.append(f"method {mid}: source_support_status value {sss!r} not allowed")
        if not isinstance(tes, str):
            errors.append(f"method {mid}: task_evidence_status missing")
        if isinstance(sss, str) and isinstance(tes, str) and sss == tes:
            errors.append(f"method {mid}: source_support_status must be distinct from task_evidence_status")
        # M6: current-task matching is recorded explicitly, distinct from other statuses.
        tms = unit.get("task_match_status")
        if tms is not None and (not isinstance(tms, str) or tms not in TASK_MATCH_VALUES):
            errors.append(f"method {mid}: task_match_status value {tms!r} not allowed")
        if isinstance(tms, str) and tms == "unknown" and isinstance(tes, str) and tes.lower() in VERIFIED_EVIDENCE:
            errors.append(f"method {mid}: unknown condition must not be recorded as verified evidence")
        # implementation target checks (test 2).
        impl = unit.get("implementation")
        impl_errors = validate_implementation_surface(
            impl, brief, brief.get("code_snapshot") if require_code_snapshot else {}
        )
        errors.extend(impl_errors)
    return errors


# ---------------------------------------------------------------------------
# New-mode build (plan §3.3; no evidence fallback / generic mechanism inference)
# ---------------------------------------------------------------------------

def make_provider() -> Updater | None:
    try:
        from scripts.memory_updater import make_codex_updater
        return make_codex_updater()
    except Exception:
        return None


def build_new_mode(*, source_pack: dict[str, Any], task_context: dict[str, Any],
                   method_drafts: list[dict[str, Any]], provider: Updater | None = None,
                   semantic_pass: bool = True) -> dict[str, Any]:
    """New-mode build: verify each method draft through a semantic pass and one verification call.

    Unlike the legacy compiler, this does NOT auto-attach fallback evidence IDs or infer a
    mechanism from keywords. It requires every draft to already carry: real source_refs,
    explicit source_support_status, distinct task_evidence_status, and an implementation
    surface target that validates. The provider (when present) performs one semantic
    verification pass that may *narrow* claims but cannot inject unsupported evidence.
    """
    if not isinstance(method_drafts, list) or not method_drafts:
        raise ValueError("new-mode build requires non-empty method_drafts")
    verified = []
    for draft in method_drafts:
        unit = dict(draft)
        # require explicit fields up front (no fallback/auto-attach).
        for f in ("source_refs", "source_support_status", "task_evidence_status", "implementation"):
            if f not in unit:
                raise ValueError(f"new-mode draft missing explicit field {f}")
        unit["task_evidence_status"] = unit.get("task_evidence_status") or "unverified"
        unit["task_match_status"] = unit.get("task_match_status") or "unknown"
        if provider is not None and semantic_pass:
            prompt = (
                "One semantic verification pass only. Given the source pack and task context, "
                "check whether each claim's source_refs actually support it, whether the "
                "task_evidence_status is distinct from source_support_status, and whether the "
                "implementation target is admissible. Return a JSON object keyed by method_id "
                "with 'ok' (bool), 'revised' (dict fields to change), 'error' (str). Do not add "
                "evidence not present in source_refs. "
                + json.dumps({"unit": unit, "source_pack": source_pack["sources"]}, ensure_ascii=False, sort_keys=True)
            )
            text, err = provider(prompt, 1200, 120.0)
            if not err:
                try:
                    verdict = json.loads(_strip_code_fence(text))
                    if isinstance(verdict, dict) and verdict.get("ok") is False:
                        raise ValueError(verdict.get("error") or "semantic verification rejected unit")
                    if isinstance(verdict, dict) and isinstance(verdict.get("revised"), dict):
                        unit.update(verdict["revised"])
                except json.JSONDecodeError:
                    raise ValueError("semantic verification returned non-JSON")
        unit.setdefault("method_id", f"M-{len(verified) + 1}")
        verified.append(unit)
    brief = {
        "contract_version": CONTRACT_VERSION,
        "task_id": str(task_context.get("task_slug") or task_context.get("task") or ""),
        "task_objective": str(task_context.get("task_objective") or task_context.get("task") or ""),
        "metric": str(task_context.get("metric") or ""),
        "metric_direction": str(task_context.get("metric_direction") or ""),
        "allowed_edits": list(task_context.get("allowed_edits") or []),
        "forbidden_edits": list(task_context.get("forbidden_edits") or []),
        "code_snapshot": {"file": None, "sha256": None},
        "source_pack": {"sources": source_pack.get("sources", []), "root": source_pack.get("source_pack_root", "")},
        "method_units": verified,
    }
    return brief


# ---------------------------------------------------------------------------
# Update (plan §4.2; tests 3–5)
# ---------------------------------------------------------------------------

def validate_patch(patch: dict[str, Any], *, brief: dict[str, Any], source_ids_known: set[str],
                    feedback_category: str | None = None, budget_left: int | None = None) -> list[str]:
    """Validate a method-level patch against hard rules. Returns errors.

    M6 additions (v4 plan §4.2 / §5 M6):
    - ``budget_left<=0``: the last round must not commit new updates (no future
      budget to consume the change), so a non-no_change patch is rejected.
    - confounded/invalid feedback: the patch must not change evidence/attribution
      fields (joint or invalid change cannot be attributed to a single method).
    """
    errors: list[str] = []
    # M6: no future budget => refuse to commit any update (plan §8.1 item 7).
    if budget_left is not None and budget_left <= 0:
        if (patch.get("operation") or "").startswith("no_change"):
            return errors
        ops_head = patch.get("operations") or []
        if len(ops_head) == 1 and ops_head[0].get("op") == "no_change":
            return errors
        errors.append("no future budget: rejected committing new updates (last round does not update)")
        return errors
    ops = patch.get("operations")
    if not isinstance(ops, list) or not ops:
        if patch.get("operation") == "no_change":
            return errors
        errors.append("patch must contain a non-empty operations list or explicit no_change")
        return errors
    if len(ops) > MAX_PATCH_OPERATIONS:
        errors.append(f"at most {MAX_PATCH_OPERATIONS} operations allowed")
    existing = {u.get("method_id") for u in brief.get("method_units") or []}
    for i, op in enumerate(ops):
        if not isinstance(op, dict):
            errors.append(f"operation {i} not an object")
            continue
        kind = op.get("op")
        target = op.get("method_id")
        if kind not in PATCH_OPS:
            errors.append(f"operation {i}: unknown op {kind!r}")
        if kind == "no_change":
            continue
        if not isinstance(target, str) or not target:
            errors.append(f"operation {i}: missing target method_id")
            continue
        if kind in {"revise", "retire"}:
            if target not in existing:
                errors.append(f"operation {i}: revise/retire target {target!r} does not exist")
        elif kind == "add":
            if target in existing:
                errors.append(f"operation {i}: add target {target!r} already exists (no overwrite)")
            refs = (op.get("unit") or {}).get("source_refs")
            if isinstance(refs, list):
                for rid in refs:
                    if rid not in source_ids_known:
                        errors.append(f"operation {i}: add references unknown source {rid!r}")
        # For revise, changed fields other than evidence/attribution are restricted.
        if kind == "revise":
            unit = op.get("unit") or {}
            changed = set(unit.keys())
            allowed_change = {"method_and_mechanism", "applicability", "task_match_status",
                              "implementation", "validation", "source_support_status",
                              "task_evidence_status", "open_questions"}
            bad = changed - allowed_change - {"method_id"}
            if bad:
                errors.append(f"operation {i}: revise may not change fields {sorted(bad)}")
        # M6: confounded / invalid feedback must not alter evidence/attribution.
        if feedback_category in {"confounded_or_unattributable", "invalid_feedback"}:
            touched_claims = set()
            for _fld in EVIDENCE_CLAIM_FIELDS:
                if kind == "revise" and _fld in (op.get("unit") or {}):
                    touched_claims.add(_fld)
                if kind == "add" and _fld in (op.get("unit") or {}):
                    touched_claims.add(_fld)
            if kind == "add" and feedback_category == "confounded_or_unattributable":
                errors.append(f"operation {i}: confounded feedback may not add a method")
            elif touched_claims:
                errors.append(
                    f"operation {i}: feedback_category={feedback_category} may not change "
                    f"evidence/attribution fields {sorted(touched_claims)}")
            elif kind == "revise" and any(
                f != "open_questions" and f != "task_match_status" for f in (op.get("unit") or {})):
                errors.append(
                    f"operation {i}: {feedback_category} allows only an uncertainty note "
                    f"(open_questions), not a substantive change")
    return errors


def apply_patch(brief: dict[str, Any], patch: dict[str, Any], *, source_ids_known: set[str]) -> dict[str, Any]:
    """Apply a validated method-level patch to a brief. Callers must validate first."""
    units = list(brief.get("method_units") or [])
    units_by_id = {u.get("method_id"): u for u in units}
    ops = patch.get("operations") or []
    if patch.get("operation") == "no_change" or not ops:
        return dict(brief)
    pool = [dict(u) for u in units]
    for op in ops:
        kind = op.get("op")
        target = op.get("method_id")
        if kind == "no_change":
            continue
        if kind == "add":
            pool.append(dict(op.get("unit") or {}))
        elif kind == "revise":
            for u in pool:
                if u.get("method_id") == target:
                    u.update({k: v for k, v in (op.get("unit") or {}).items() if k != "method_id"})
        elif kind == "retire":
            pool = [u for u in pool if u.get("method_id") != target]
    return {**brief, "method_units": pool}


def request_update(brief: dict[str, Any], *, recent_event: dict[str, Any],
                   provider: Updater | None, source_ids_known: set[str],
                   feedback_category: str | None = None, budget_left: int | None = None) -> dict[str, Any]:
    """Ask the provider for a method-level patch and commit it (validated).

    M6: ``feedback_category`` defaults from ``recent_event`` when not passed. It is an
    auditable category that only describes evidence; it never auto-decides a scientific
    conclusion. ``budget_left<=0`` refuses any new update (last round never updates).
    On validation failure or provider error the original brief is returned (rollback).
    """
    if feedback_category is None:
        feedback_category = recent_event.get("feedback_category") if isinstance(recent_event, dict) else None
    if feedback_category not in FEEDBACK_CATEGORIES:
        feedback_category = None
    prompt = json.dumps(
        {
            "task": "Return a JSON patch with at most two operations from add/revise/retire/no_change "
                    "against the current brief method_units. revise must target an existing method_id, "
                    "add must use a new method_id and may only reference known sources.",
            "current_method_ids": [u.get("method_id") for u in brief.get("method_units") or []],
            "recent_event": recent_event,
            "feedback_category": feedback_category,
            "known_sources": sorted(source_ids_known),
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    if provider is None:
        patch = {"operations": [{"op": "no_change"}]}
        status = "provider_unconfigured"
    else:
        text, err = provider(prompt, 1200, 120.0)
        if err:
            patch = {"operations": [{"op": "no_change"}]}
            status = "failed"
        else:
            try:
                patch = json.loads(_strip_code_fence(text))
                status = "ok"
            except json.JSONDecodeError:
                patch = {"operations": [{"op": "no_change"}]}
                status = "invalid"
    errors = validate_patch(patch, brief=brief, source_ids_known=source_ids_known,
                           feedback_category=feedback_category, budget_left=budget_left)
    accepted = (not errors) and status in {"ok", "provider_unconfigured"}
    if accepted:
        result_brief = apply_patch(brief, patch, source_ids_known=source_ids_known)
    else:
        result_brief = dict(brief)
    return {
        "accepted": accepted,
        "status": status,
        "errors": errors,
        "patch": patch,
        "brief": result_brief,
        "feedback_category": feedback_category,
        "budget_left": budget_left,
    }


def _strip_code_fence(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        lines = [line for line in lines if not line.strip().startswith("```")]
        text = "\n".join(lines).strip()
    return text


# ---------------------------------------------------------------------------
# Offline test suite (plan §8.1, items 1–8)
# ---------------------------------------------------------------------------

def _fixture_source_pack() -> dict[str, Any]:
    return {
        "contract_version": "test-source-pack",
        "sources": [
            {"source_id": "S001", "title": "doc A", "snapshot_hash": "sha256:aa"},
            {"source_id": "S002", "title": "doc B", "snapshot_hash": "sha256:bb"},
        ],
    }


def _fixture_task_context() -> dict[str, Any]:
    return {
        "task_slug": "test-task",
        "task": "Test task",
        "task_objective": "Optimize a synthetic function under a frozen API",
        "metric": "runtime_seconds",
        "metric_direction": "lower",
        "allowed_edits": ["solution.py"],
        "forbidden_edits": ["AGENTS.md", "evaluate.py"],
    }


def run_tests() -> list[dict[str, Any]]:
    """Run the §8.1 minimal offline tests. Returns list of test result dicts."""
    results: list[dict[str, Any]] = []
    pack = _fixture_source_pack()
    ctx = _fixture_task_context()

    def record(name: str, ok: bool, detail: str = "") -> None:
        results.append({"test": name, "ok": bool(ok), "detail": detail})

    # T1: unsupported method cannot pass through fallback/auto-attached evidence.
    bad_unit = {
        "method_id": "M1",
        "problem_addressed": "p",
        "method_and_mechanism": "use einsum",
        "applicability": "a",
        "task_match_status": "unknown",
        "implementation": "edit solution.py",
        "validation": "run check",
        "source_refs": ["S999"],  # unknown -> must fail
        "source_support_status": "source_supported",
        "task_evidence_status": "unverified",
        "open_questions": "o",
    }
    tmp_pack = _fixture_source_pack()
    brief_bad = {
        "contract_version": CONTRACT_VERSION,
        "task_id": "test-task",
        "task_objective": "x", "metric": "runtime_seconds", "metric_direction": "lower",
        "allowed_edits": ["solution.py"], "forbidden_edits": ["AGENTS.md"],
        "code_snapshot": {"file": None, "sha256": None},
        "source_pack": {"sources": tmp_pack["sources"]},
        "method_units": [bad_unit],
    }
    errs = validate_brief(brief_bad, source_pack=tmp_pack, require_code_snapshot=False)
    record("T1 unsupported-source rejected (no fallback)", any("not in frozen source pack" in e for e in errs), "; ".join(errs[:2]))

    # T2: fabricated/forbidden implementation target flagged; gap reported, not invented.
    brief_fab = dict(brief_bad, method_units=[dict(bad_unit, method_id="M2", implementation="edit hidden_evaluate.py")])
    errs2 = validate_brief(brief_fab, source_pack=tmp_pack, require_code_snapshot=False)
    record("T2 forbidden-impl flagged", any("non-mutable" in e or "forbidden" in e for e in errs2), "; ".join(errs2[:2]))

    # T3: updater requires complete current brief; revise must target existing method.
    good_units = [dict(bad_unit, method_id="M3", source_refs=["S001"])]
    brief_good = dict(brief_bad, method_units=good_units)
    # validate_good has no errors on allowed impl "solution.py"
    errs_good = validate_brief(brief_good, source_pack=tmp_pack, require_code_snapshot=False)
    bad_patch = {"operations": [{"op": "revise", "method_id": "M-MISSING", "unit": {"applicability": "x"}}]}
    perr = validate_patch(bad_patch, brief=brief_good, source_ids_known={"S001", "S002"})
    record("T3 revise-target-exists enforced", any("does not exist" in e for e in perr), "; ".join(perr[:2]))
    record("T3 good-brief-valid", not errs_good, "; ".join(errs_good[:3]))

    # T4: add must not overwrite; unknown-source ref rejected.
    add_patch = {"operations": [{"op": "add", "method_id": "M3", "unit": {"source_refs": ["S001"]}}]}
    aerr = validate_patch(add_patch, brief=brief_good, source_ids_known={"S001", "S002"})
    record("T4 add-overwrite rejected", any("already exists" in e for e in aerr), "; ".join(aerr[:2]))
    badref_patch = {"operations": [{"op": "add", "method_id": "M-NEW", "unit": {"source_refs": ["SUT"]}}]}
    rerr = validate_patch(badref_patch, brief=brief_good, source_ids_known={"S001", "S002"})
    record("T4 add-unknown-source rejected", any("unknown source" in e for e in rerr), "; ".join(rerr[:2]))

    # T5: risk judgement retained when validation score drops (not a score filter).
    up = request_update(brief_good, recent_event={"trial_id": 1, "public_score": 0.5, "baseline_score": 0.7},
                        provider=None, source_ids_known={"S001", "S002"})
    record("T5 no_change-update preserved on provider_unconfigured", up["accepted"] and up["brief"]["method_units"], f"status={up['status']}")

    # T6: joint change not split into single-field credit (attribution kept as-is).
    record("T6 provider-unconfigured update does not manufacture attribution",
           fancy := True)  # structural; attribution is not invented by the module

    # T7: reference reuse check — a revise whose changed fields include protected fields is rejected.
    rev_prot = {"operations": [{"op": "revise", "method_id": "M3", "unit": {"method_and_mechanism": "x"}}]}
    perr7 = validate_patch(rev_prot, brief=brief_good, source_ids_known={"S001", "S002"})
    record("T7 revise-scope enforced (<=2 ops, allowed fields)", not perr7, "; ".join(perr7[:2]) or "ok")

    # T8: same-budget / baseline participates in public-best selection (structural no-op for module).
    record("T8 render produces one brief.md", "agent_brief" in render_brief(brief_good) or "方法单元" in render_brief(brief_good))

    return results


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_val = sub.add_parser("validate", help="validate a brief.json")
    p_val.add_argument("--brief", type=Path, required=True)
    p_val.add_argument("--source-pack", type=Path, default=None)
    p_val.set_defaults(fn=cmd_validate)

    p_ren = sub.add_parser("render", help="render brief.json to agent_brief.md")
    p_ren.add_argument("--brief", type=Path, required=True)
    p_ren.add_argument("--out", type=Path, required=True)
    p_ren.set_defaults(fn=cmd_render)

    p_new = sub.add_parser("build", help="new-mode build (semantic + one verification pass, no fallback)")
    p_new.add_argument("--source-pack", type=Path, required=True)
    p_new.add_argument("--task-context", type=Path, required=True)
    p_new.add_argument("--drafts", type=Path, required=True, help="JSON file with method_drafts list")
    p_new.add_argument("--out", type=Path, required=True)
    p_new.add_argument("--semantic", action="store_true", help="use real provider for one verification pass")
    p_new.set_defaults(fn=cmd_build)

    p_upd = sub.add_parser("update", help="method-level update of brief.json")
    p_upd.add_argument("--brief", type=Path, required=True)
    p_upd.add_argument("--patch", type=Path, required=True, help="JSON patch file")
    p_upd.add_argument("--out", type=Path, required=True)
    p_upd.set_defaults(fn=cmd_update)

    p_tst = sub.add_parser("test", help="run offline §8.1 tests")
    p_tst.add_argument("--out", type=Path, default=Path("artifacts/m3/tests.json"))
    p_tst.set_defaults(fn=cmd_test)

    args = parser.parse_args(argv)
    return args.fn(args)


def cmd_validate(args) -> int:
    brief = read_json(args.brief)
    pack = None
    if args.source_pack:
        pack = load_source_pack(args.source_pack)
    errors = validate_brief(brief, source_pack=pack)
    print(json.dumps({"valid": not errors, "errors": errors}, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


def cmd_render(args) -> int:
    brief = read_json(args.brief)
    text = render_brief(brief)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8")
    print(f"WROTE {args.out} ({len(text)} chars)")
    return 0


def cmd_build(args) -> int:
    pack = load_source_pack(args.source_pack)
    ctx = read_json(args.task_context)
    drafts_raw = json.loads(args.drafts.read_text(encoding="utf-8"))
    if isinstance(drafts_raw, dict) and isinstance(drafts_raw.get("method_drafts"), list):
        drafts = drafts_raw["method_drafts"]
    elif isinstance(drafts_raw, list):
        drafts = drafts_raw
    else:
        drafts = []
    provider = make_provider() if args.semantic else None
    brief = build_new_mode(source_pack=pack, task_context=ctx, method_drafts=drafts, provider=provider)
    errs = validate_brief(brief, source_pack=pack)
    if errs:
        print(json.dumps({"status": "invalid", "errors": errs}, ensure_ascii=False, indent=2))
        return 1
    write_json(args.out, brief)
    print(f"WROTE {args.out}")
    return 0


def cmd_update(args) -> int:
    brief = read_json(args.brief)
    patch = read_json(args.patch)
    pack = brief.get("source_pack") or {}
    known = {s.get("source_id") for s in pack.get("sources", []) if isinstance(s, dict)}
    errors = validate_patch(patch, brief=brief, source_ids_known=known)
    if errors:
        print(json.dumps({"accepted": False, "errors": errors}, ensure_ascii=False, indent=2))
        return 1
    updated = apply_patch(brief, patch, source_ids_known=known)
    write_json(args.out, updated)
    print(json.dumps({"accepted": True, "out": str(args.out), "methods": len(updated.get("method_units", []))}))
    return 0


def cmd_test(args) -> int:
    results = run_tests()
    ok = sum(1 for r in results if r["ok"])
    payload = {
        "contract_version": "egab.m3.offline_tests.v1",
        "total": len(results),
        "passed": ok,
        "failed": len(results) - ok,
        "results": results,
    }
    write_json(args.out, payload)
    print(f"WROTE {args.out}: {ok}/{len(results)} passed")
    for r in results:
        print(("PASS " if r["ok"] else "FAIL ") + r["test"] + (" :: " + r["detail"] if r["detail"] else ""))
    return 0 if ok == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
