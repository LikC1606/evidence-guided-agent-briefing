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


def feedback_event_from_row(row: dict[str, Any], *, index: int) -> dict[str, Any]:
    """Map one committed public evaluation_history row to a feedback event."""
    kind = str(row.get("kind") or "candidate")
    candidate_id = row.get("candidate_id") or row.get("candidate_hash") or f"cand_{index}"
    return {
        "trial_id": str(candidate_id),
        "event_index": index,
        "kind": kind,
        "attribution_unit": "atomic",
        "public_score": row.get("score"),
        "baseline_score": row.get("baseline_score"),
        "changed_fields": list(row.get("changed_fields") or []),
        "effective_changed_fields": list(row.get("changed_fields") or []),
        "metric": (row.get("metrics") or {}).get("roc_auc") if isinstance(row.get("metrics"), dict) else row.get("score"),
    }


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
    ) -> None:
        self.manager = manager
        self.history_path = Path(history_path).expanduser().resolve()
        self.output_path = Path(output_path).expanduser().resolve()
        self.initial_material = initial_material
        self.history_text_fn = history_text_fn
        self._seen_rows = 0
        self.delivered: list[dict[str, Any]] = []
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
                    "score": row.get("score"),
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
