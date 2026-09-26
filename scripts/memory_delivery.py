#!/usr/bin/env python3
"""Host-side memory delivery for the EGAB/GENERIC memory arms.

This module wires the real committed public evaluations produced by a running
DeepScientist quest into the conditional memory update loop (task book 4.5 / 6.4).
A :class:`MemoryDeliveryMonitor` watches ``benchmark/evaluation_history.jsonl``
for newly committed rows and, for each new candidate row past the baseline,
asks the configured :class:`scripts.experimental_memory.MemoryManager` to update
the run memory, then writes the rendered active memory to
``egab_input/memory_context.md`` so the next proposal input can consume it.

Delivery is *positional and host-verified*: the monitor records every memory
version it wrote and where it placed it. Whether an autonomous agent actually
re-reads the file between proposals is a separate consumption fact that the
caller marks ``delivery_unverified`` unless it can point to a later model
request / host context that included the file (task book 4.5).
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Callable

try:
    from scripts.experimental_memory import MemoryManager, render_memory
except ModuleNotFoundError:
    from experimental_memory import MemoryManager, render_memory

HISTORY_FILENAME = "evaluation_history.jsonl"
MEMORY_CONTEXT_FILENAME = "memory_context.md"


def read_jsonl_rows(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not path.is_file():
        return rows
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def _row_score(row: dict[str, Any]) -> Any:
    """Best-effort public score for one evaluation_history row.

    Outcome-run rows (mounted ``egab_record.py``) carry the primary metric value
    under the metric-named field (e.g. ``correctness_gated_geometric_mean_median_runtime_seconds``),
    not ``score``. Fall back to that field when present so dynamic-memory updates
    receive real values instead of null.
    """
    value = row.get("score")
    if value is not None:
        return value
    metric_name = row.get("metric")
    if metric_name and isinstance(metric_name, str):
        candidate = row.get(metric_name)
        if candidate is not None:
            return candidate
    return None


def feedback_event_from_row(row: dict[str, Any], *, index: int) -> dict[str, Any]:
    """Map one committed public evaluation_history row to a feedback event."""
    kind = str(row.get("kind") or "candidate")
    candidate_id = row.get("candidate_id") or row.get("candidate_hash") or f"cand_{index}"
    public_score = _row_score(row)
    metric = None
    if isinstance(row.get("metrics"), dict):
        metric = row.get("metrics", {}).get("roc_auc")
    if metric is None:
        metric = public_score
    changed = list(row.get("changed_fields") or row.get("effective_changed_fields") or [])
    return {
        "trial_id": str(candidate_id),
        "event_index": index,
        "kind": kind,
        "attribution_unit": "atomic",
        "public_score": public_score,
        "baseline_score": row.get("baseline_score"),
        "changed_fields": changed,
        "effective_changed_fields": changed,
        "metric": metric,
    }



# M7 (EGAB_SELECTIVE_UPDATE): a feedback is only ``attributable`` when the host/event
# explicitly tags it as such (measurement support or rebuttal). A score change alone is
# never turned into an automatic conclusion (v4 plan Sec 4.2/5 M7); anything untagged or
# joint is treated conservatively as non-attributable and the brief is retained.
SELECTIVE_ATTRIBUTABLE = {"measurement_support", "measurement_rebuttal"}
SELECTIVE_NONATTRIBUTABLE = {
    "execution_failure",
    "invalid_feedback",
    "confounded_or_unattributable",
}


def selective_update_decision(event, *, budget_left):
    """Return (should_update, feedback_category, reason) for a selective arm event."""
    cat = event.get("feedback_category")
    if cat not in SELECTIVE_ATTRIBUTABLE and not event.get("attributable"):
        reason_cat = cat if cat in SELECTIVE_NONATTRIBUTABLE else "confounded_or_unattributable"
        return False, reason_cat, "feedback not attributable; retaining brief (no_change)"
    if budget_left <= 0:
        return False, cat, "no future budget; last round does not update"
    return True, cat, ""


class MemoryDeliveryMonitor:
    """Watch a quest's committed public evaluations and refresh memory_context.md."""

    def __init__(
        self,
        *,
        manager: MemoryManager,
        history_path: Path,
        output_path: Path,
        initial_material: str,
        history_text_fn: Callable[[list[dict[str, Any]]], str] | None = None,
        selective: bool = False,
        max_evaluations: int = 0,
    ) -> None:
        self.manager = manager
        self.history_path = Path(history_path).expanduser().resolve()
        self.output_path = Path(output_path).expanduser().resolve()
        self.initial_material = initial_material
        self.history_text_fn = history_text_fn
        self.selective = selective
        self.max_evaluations = max_evaluations
        self._seen_rows = 0
        self.delivered: list[dict[str, Any]] = []
        self.no_change_count = 0
        self.errors: list[str] = []

    def baseline_index(self) -> int:
        rows = read_jsonl_rows(self.history_path)
        for i, row in enumerate(rows):
            if str(row.get("kind") or "") == "baseline":
                return i
        return 0

    def _render_history(self, rows: list[dict[str, Any]]) -> str:
        if self.history_text_fn is not None:
            return self.history_text_fn(rows)
        parts = []
        for row in rows:
            parts.append(
                {
                    "index": row.get("evaluation_index"),
                    "kind": row.get("kind"),
                    "score": _row_score(row),
                    "changed_fields": row.get("changed_fields"),
                }
            )
        return json.dumps(parts, ensure_ascii=False)

    def poll(self) -> list[dict[str, Any]]:
        """Deliver memory_context.md for any newly committed candidate rows."""
        rows = read_jsonl_rows(self.history_path)
        new_rows = rows[self._seen_rows :]
        self._seen_rows = len(rows)
        baseline_at = max(self.baseline_index(), 0)
        newly_delivered: list[dict[str, Any]] = []
        for row in new_rows:
            index = int(row.get("evaluation_index") if row.get("evaluation_index") is not None else 0)
            if index <= baseline_at:
                continue
            event = feedback_event_from_row(row, index=index)
            event.setdefault("feedback_category", "confounded_or_unattributable")
            if self.selective:
                committed = sum(1 for rec in self.delivered if rec.get("memory_update_status") == "ok")
                budget_left = max((self.max_evaluations or 0) - committed, 0)
                should, cat, reason = selective_update_decision(event, budget_left=budget_left)
                event["feedback_category"] = cat
                if not should:
                    self.no_change_count += 1
                    self.delivered.append({
                        "evaluation_index": index,
                        "trial_id": event["trial_id"],
                        "memory_version": None,
                        "memory_context_emitted": "",
                        "memory_update_status": "no_change",
                        "reason": reason,
                        "delivered_to": str(self.output_path),
                        "delivered_text": "",
                        "delivery_verified": False,
                    })
                    continue
            try:
                self.manager.run.append_public_event(event)
                update = self.manager.request_update(
                    recent_event=event,
                    initial_material=self.initial_material,
                    history_text=self._render_history(rows[: index + 1]),
                )
            except Exception as exc:  # keep downstream search alive on updater failure
                self.errors.append(f"memory update failed at event {index}: {exc}")
                continue
            self.output_path.parent.mkdir(parents=True, exist_ok=True)
            text = self.manager.version_text()
            if text:
                self.output_path.write_text(text, encoding="utf-8")
            record = {
                "evaluation_index": index,
                "trial_id": event["trial_id"],
                "memory_version": update.get("version"),
                "memory_context_emitted": update.get("memory_context_emitted"),
                "memory_update_status": update.get("status"),
                "delivered_to": str(self.output_path),
                "delivered_text": text,
                "delivery_verified": self.output_path.is_file(),
            }
            self.delivered.append(record)
            newly_delivered.append(record)
        return newly_delivered

    def run(self) -> list[dict[str, Any]]:
        """Deliver once and return the full delivery manifest."""
        self.poll()
        return list(self.delivered)

    def manifest(self) -> dict[str, Any]:
        return {
            "mode": self.manager.mode,
            "output_path": str(self.output_path),
            "history_path": str(self.history_path),
            "delivered": self.delivered,
            "no_change_count": self.no_change_count,
            "selective": self.selective,
            "errors": self.errors,
            "status": "ok" if not self.errors else "partial",
            "consumption_verification": "unverified",
            "note": (
                "Positional host delivery only: memory_context.md was written for each "
                "committed candidate event. Whether an autonomous agent re-read it in a "
                "later proposal requires separate host/model-input evidence."
            ),
        }


def render_memory_placeholder() -> str:
    """Empty placeholder used before any candidate event has occurred."""
    return render_memory([])
