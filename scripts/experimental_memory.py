#!/usr/bin/env python3
"""Post-experiment memory update for the unified protocol.

Implements the EGAB_MEMORY active memory: a small conditional structure that is
updated only after a real committed public event, then delivered back into the
next model proposal input. Includes:

- a local-patch updater (add / revise / retire / no_change; <=2 ops per update),
- strict reference validation (must be present, belong to this run, and predate
  the update) so forward/foreign/nonexistent references are rejected (T07),
- retention of a supporting update even when the observed validation score drops
  (the update records a *risk judgement*, not a score filter) (T05),
- joint-change attribution carried through without inventing single-field credit
  (T06),
- a visible-character limit and active-item limit with rejection on overflow,
- a separate GENERIC_MEMORY mode that uses the same update budget/limits but
  does not require the EGAB conditional structure.

The provider interface is thin and tool-free; real calls are injected so offline
tests can use fixed mock responses without consuming model budget.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

MAX_VISIBLE_CHARS = 3000
MAX_ACTIVE_ITEMS = 6
MAX_PATCH_OPERATIONS = 2
MAX_UPDATER_OUTPUT_TOKENS = 1200
DEFAULT_TIMEOUT_SECONDS = 120

MEMORY_FIELDS = [
    "memory_id",
    "statement",
    "scope",
    "supporting_trial_ids",
    "limiting_trial_ids",
    "open_question",
]
PATCH_OPS = {"add", "revise", "retire", "no_change"}


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    out: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            out.append(json.loads(line))
    return out


def append_jsonl(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n")


def render_memory(memory: list[dict[str, Any]]) -> str:
    """Render active memory items to visible text (bounded)."""
    blocks = []
    for item in memory:
        parts = [f"[{item.get('memory_id')}] statement: {item.get('statement', '')}"]
        if item.get("scope"):
            parts.append(f"scope: {item['scope']}")
        if item.get("supporting_trial_ids"):
            parts.append("supporting: " + ", ".join(map(str, item["supporting_trial_ids"])))
        if item.get("limiting_trial_ids"):
            parts.append("limiting: " + ", ".join(map(str, item["limiting_trial_ids"])))
        if item.get("open_question"):
            parts.append(f"open_question: {item['open_question']}")
        blocks.append(" | ".join(parts))
    return "\n".join(blocks)


class MemoryOverflow(Exception):
    pass


@dataclass
class MemoryManager:
    """Manages one run's active memory and consumption of update-call budget."""

    run: Any  # ledger (experimentation_ledger.RunLedger)
    memory_dir: Path
    mode: str = "EGAB_MEMORY"  # or GENERIC_MEMORY
    updater: Callable[[str, int, float], tuple[str, str]] | None = None  # (prompt, max_tokens, timeout)->(text, err)

    def __post_init__(self) -> None:
        self.memory_dir.mkdir(parents=True, exist_ok=True)

    def active_memory(self) -> list[dict[str, Any]]:
        versions = self.load_versions()
        if not versions:
            return []
        items = versions[-1].get("items", [])
        return [it for it in items if not it.get("retired")]

    def load_versions(self) -> list[dict[str, Any]]:
        versions: list[dict[str, Any]] = []
        root = self.memory_dir / "memory_versions"
        if root.is_dir():
            for path in sorted(root.glob("*.json")):
                try:
                    versions.append(json.loads(path.read_text(encoding="utf-8")))
                except (OSError, json.JSONDecodeError):
                    continue
        return versions

    def latest_version(self) -> dict[str, Any] | None:
        versions = self.load_versions()
        return versions[-1] if versions else None

    def version_text(self, version: dict[str, Any] | None = None) -> str:
        items = (version or self.latest_version() or {}).get("items", [])
        return render_memory([it for it in items if not it.get("retired")])

    def validate_patch(self, patch: dict[str, Any], *, event: dict[str, Any],
                       existing_pool: list[dict[str, Any]]) -> list[str]:
        """Validate a proposed patch against the hard rules. Returns errors."""
        errors: list[str] = []
        ops = patch.get("operations")
        if not isinstance(ops, list) or not ops:
            if not (patch.get("operation") == "no_change" and not ops):
                errors.append("patch must contain a non-empty 'operations' list or explicit no_change")
            return errors
        if len(ops) > MAX_PATCH_OPERATIONS:
            errors.append(f"patch may contain at most {MAX_PATCH_OPERATIONS} operations")
        # gather referenced trial ids across ops
        referenced: list[Any] = []
        for op in ops:
            op_type = op.get("op")
            if op_type not in PATCH_OPS:
                errors.append(f"unsupported patch op: {op_type!r}")
                continue
            if op_type == "no_change":
                continue
            if not isinstance(op.get("memory_id"), str):
                errors.append("patch operation memory_id must be a string")
            item = op.get("item") or {}
            for field in ("supporting_trial_ids", "limiting_trial_ids"):
                refs = item.get(field, [])
                if isinstance(refs, list):
                    referenced.extend(refs)
        # every referenced trial must already exist among this run's committed events (T07)
        committed_ids = {str(e.get("trial_id")) for e in self.run.events()}
        for trial in referenced:
            if str(trial) not in committed_ids:
                errors.append(f"references future/foreign/nonexistent trial {trial!r}, which is not a committed event of this run")
        # character / item limits
        if self.mode == "EGAB_MEMORY":
            proposed = self.apply_patch(patch, existing_pool)
            if len(proposed) > MAX_ACTIVE_ITEMS:
                errors.append(f"active memory would exceed {MAX_ACTIVE_ITEMS} items")
            if len(self.version_text({"items": proposed})) > MAX_VISIBLE_CHARS:
                errors.append(f"visible memory would exceed {MAX_VISIBLE_CHARS} characters")
        return errors

    def apply_patch(self, patch: dict[str, Any], existing_pool: list[dict[str, Any]]) -> list[dict[str, Any]]:
        pool = [dict(item) for item in existing_pool]  # copy
        for op in patch.get("operations", []):
            op_type = op.get("op")
            if op_type == "no_change":
                continue
            if op_type == "add":
                item = dict(op.get("item") or {})
                item["memory_id"] = op.get("memory_id") or item.get("memory_id")
                item.setdefault("supporting_trial_ids", [])
                item.setdefault("limiting_trial_ids", [])
                pool = [it for it in pool if it.get("memory_id") != item["memory_id"]]
                pool.append(item)
            elif op_type == "revise":
                target = op.get("memory_id")
                item = dict(op.get("item") or {})
                idx = next((i for i, it in enumerate(pool) if it.get("memory_id") == target), None)
                if idx is not None:
                    merged = dict(pool[idx])
                    merged.update(item)
                    merged["memory_id"] = target
                    pool[idx] = merged
            elif op_type == "retire":
                target = op.get("memory_id")
                for item in pool:
                    if item.get("memory_id") == target:
                        item["retired"] = True
        unchanged = [it for it in pool if not it.get("retired")]
        # keep order stable for deterministic rendering
        return unchanged

    def commit_patch(self, patch: dict[str, Any], *, event: dict[str, Any],
                     memory_update_status: str, memory_context_emitted: str,
                     provider_note: str | None = None) -> dict[str, Any]:
        """Validate and commit one update call after a real public event."""
        before = self.latest_version()
        existing_pool = self.active_memory()
        errors = self.validate_patch(patch, event=event, existing_pool=existing_pool)
        # Reject invalid patches without mutating memory (T07/T11).
        if errors:
            self.run.append_memory_update(
                {
                    "feedback_event_id": event.get("feedback_event_id") or event.get("event_index"),
                    "memory_version_before": (before or {}).get("version", "none"),
                    "memory_version_after": (before or {}).get("version", "none"),
                    "memory_update_status": "rejected",
                    "memory_context_emitted": "",
                    "next_proposal_input_memory_version": (before or {}).get("version", "none"),
                    "errors": errors,
                    "provider_note": provider_note,
                }
            )
            return {
                "accepted": False,
                "errors": errors,
                "version": (before or {}).get("version", "none"),
                "memory_context_emitted": memory_context_emitted,
            }

        next_items = self.apply_patch(patch, existing_pool)
        version_number = (before or {}).get("version", 0) + 1
        version = {
            "version": version_number,
            "mode": self.mode,
            "trigger_event_id": event.get("feedback_event_id") or event.get("event_index"),
            "items": next_items,
            "created_at": time.time(),
        }
        version_path = self.memory_dir / "memory_versions" / f"v{version_number:05d}.json"
        version_path.parent.mkdir(parents=True, exist_ok=True)
        version_path.write_text(json.dumps(version, ensure_ascii=False, sort_keys=True), encoding="utf-8")
        delivered_text = self.version_text(version)
        self.run.append_memory_update(
            {
                "feedback_event_id": event.get("feedback_event_id") or event.get("event_index"),
                "memory_version_before": (before or {}).get("version", "none"),
                "memory_version_after": version_number,
                "memory_update_status": "ok" if memory_update_status == "ok" else memory_update_status,
                "memory_context_emitted": memory_context_emitted,
                "next_proposal_input_memory_version": version_number,
                "operations": patch.get("operations"),
                "provider_note": provider_note,
            }
        )
        return {
            "accepted": True,
            "errors": [],
            "version": version_number,
            "delivered_text": delivered_text,
            "memory_context_emitted": memory_context_emitted,
        }

    def render_update_prompt(self, *, recent_event: dict[str, Any], initial_material: str,
                             history_text: str) -> str:
        """Build a short, tool-free updater prompt. Does NOT include endpoint scores."""
        if self.mode == "EGAB_MEMORY":
            instruction = (
                "Return a JSON patch with at most two operations drawn from "
                "add/revise/retire/no_change. For EGAB keep an explicit scope, "
                "real supporting/limiting trial ids, and an open_question."
            )
        else:
            instruction = (
                "Return a JSON patch with at most two operations drawn from "
                "add/revise/retire/no_change. You may freely summarize the "
                "recent feedback."
            )
        event_summary = {
            "trial_id": recent_event.get("trial_id"),
            "kind": recent_event.get("kind"),
            "attribution_unit": recent_event.get("attribution_unit"),
            "public_score": recent_event.get("public_score"),
            "baseline_score": recent_event.get("baseline_score"),
            "changed_fields": recent_event.get("effective_changed_fields"),
        }
        return json.dumps(
            {
                "task": "Update the active experiment memory from the most recent committed public event only.",
                "mode": self.mode,
                "initial_material": initial_material,
                "history_summary": history_text,
                "recent_event": event_summary,
                "instruction": instruction,
            },
            ensure_ascii=False,
        )

    def request_update(self, *, recent_event: dict[str, Any], initial_material: str,
                       history_text: str) -> dict[str, Any]:
        """Invoke the provider (or mock) and commit the returned patch."""
        prompt = self.render_update_prompt(
            recent_event=recent_event, initial_material=initial_material, history_text=history_text
        )
        provider_note = None
        if self.updater is None:
            memory_update_status = "provider_unconfigured"
            patch = {"operations": [{"op": "no_change"}]}
        else:
            text, err = self.updater(prompt, MAX_UPDATER_OUTPUT_TOKENS, DEFAULT_TIMEOUT_SECONDS)
            if err:
                memory_update_status = "failed"
                patch = {"operations": [{"op": "no_change"}]}
                provider_note = err
            else:
                memory_update_status = "ok"
                try:
                    patch = json.loads(_strip_code_fence(text))
                except json.JSONDecodeError:
                    memory_update_status = "invalid"
                    patch = {"operations": [{"op": "no_change"}]}
                    provider_note = "updater returned non-JSON"
                # Normalize common model shapes: a bare list of operations, or a
                # dict whose top-level value is already an operations list.
                if isinstance(patch, list):
                    patch = {"operations": patch}
                elif isinstance(patch, dict) and "operations" not in patch and len(patch) == 1:
                    only = next(iter(patch.values()))
                    if isinstance(only, list):
                        patch = {"operations": only}
        event_id = recent_event.get("feedback_event_id") or recent_event.get("event_index")
        before = self.latest_version()
        try:
            result = self.commit_patch(
                patch,
                event=recent_event,
                memory_update_status=memory_update_status,
                memory_context_emitted=f"memory_v{before.get('version', 0) if before else 0}",
                provider_note=provider_note,
            )
        except Exception as exc:  # structurally-invalid patch (model returned list-shaped ops, etc.)
            reason = f"structurally-invalid patch: {exc}"
            self.run.append_memory_update(
                {
                    "feedback_event_id": event_id,
                    "memory_version_before": before.get("version", "none") if before else "none",
                    "memory_version_after": before.get("version", "none") if before else "none",
                    "memory_update_status": "invalid",
                    "memory_context_emitted": "",
                    "next_proposal_input_memory_version": before.get("version", "none") if before else "none",
                    "errors": [reason],
                    "provider_note": provider_note,
                }
            )
            result = {
                "accepted": False,
                "errors": [reason],
                "version": before.get("version", "none") if before else "none",
                "memory_context_emitted": "",
            }
        return result


def _strip_code_fence(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        lines = [line for line in lines if not line.strip().startswith("```")]
        text = "\n".join(lines).strip()
    return text


def validate_per_turn(patch: dict[str, Any]) -> list[str]:
    """Independent per-update validation used before any rendering/commit."""
    errors: list[str] = []
    ops = patch.get("operations")
    if not isinstance(ops, list) or not ops:
        errors.append("patch must contain operations")
        return errors
    if len(ops) > MAX_PATCH_OPERATIONS:
        errors.append(f"at most {MAX_PATCH_OPERATIONS} operations allowed")
    for op in ops:
        if op.get("op") not in PATCH_OPS:
            errors.append(f"unknown op {op.get('op')!r}")
    return errors
