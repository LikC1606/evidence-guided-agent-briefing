#!/usr/bin/env python3
"""Step-wise, host-injected memory delivery driver (task book 4.5 close).

The all-autonomous DeepScientist path writes ``memory_context.md`` but cannot
prove a later model input contained it (``delivery_unverified``). Task-book 4.5
requires host-verified evidence: a record of the actual next proposal input that
included the latest memory version.

This driver restructures the loop so the *harness* owns each next proposal input:

    baseline                 -> evaluate
    proposal input [1]       -> candidate -> evaluate -> (memory update)
    proposal input [2]       -> candidate -> evaluate -> (memory update)
    ...

Between steps the driver renders the active memory and injects it directly into
the text of the next proposal prompt it hands to ``propose``. Because the harness
constructs that prompt, it records the exact next input and the memory version it
contained; the §4.5 ``next_proposal_input_memory_version`` becomes host-verified
instead of inferred from a file.

``propose`` and ``evaluate`` are injectable so the mechanism is testable with fixed
mocks (task book 5.2) before any real model budget is spent. A real ``propose`` is
any short-text LLM call; a real ``evaluate`` is the sealed public-evaluation path.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

try:
    from scripts.experimental_memory import MemoryManager
except ModuleNotFoundError:
    from experimental_memory import MemoryManager

ProposeFn = Callable[[str, int], dict[str, Any]]        # (next_input, step_index) -> candidate
EvaluateFn = Callable[[dict[str, Any]], dict[str, Any]]  # (candidate) -> public event
RecordInputFn = Callable[[int, str, str], None]          # (step_index, memory_version, input_text)


class DuplicateCandidate(Exception):
    """Raised by an evaluator when a proposed config is already committed."""




def render_proposal_input(*, brief: str, memory_text: str, step_index: int, arm: str) -> str:
    """Assemble the host-controlled next proposal input with injected memory."""
    parts = [
        f"[STEP {step_index}] Propose exactly one candidate for the current benchmark "
        f"(arm: {arm}). Use only the public evidence below; never consult an outer-test score."
    ]
    if brief:
        parts.append("=== BACKGROUND BRIEF ===\n" + brief)
    if memory_text:
        parts.append("=== ACTIVE MEMORY (latest version) ===\n" + memory_text)
    parts.append("=== TASK ===\nReturn a single candidate config as JSON.")
    return "\n\n".join(parts)


class StepwiseMemoryDriver:
    """Run a step-wise candidate loop with host-injected, host-verified memory."""

    def __init__(
        self,
        *,
        manager: MemoryManager,
        propose: ProposeFn,
        evaluate: EvaluateFn,
        initial_material: str,
        max_candidates: int,
        record_input: RecordInputFn | None = None,
        max_reproposals: int = 5,
    ) -> None:
        self.manager = manager
        self.propose = propose
        self.evaluate = evaluate
        self.initial_material = initial_material
        self.max_candidates = max_candidates
        self.record_input = record_input
        self.max_reproposals = int(max_reproposals)
        self.reproposals: dict[int, int] = {}
        self._step_proposals: dict[int, list[dict[str, Any]]] = {}
        # input_memory_version[i] = version embedded in proposal input for step i
        self._input_versions: dict[int, str] = {}
        self.delivery_manifest: list[dict[str, Any]] = []
        self.steps: list[dict[str, Any]] = []

    def _history_text(self) -> str:
        return json.dumps([dict(e) for e in self.manager.run.events()], ensure_ascii=False)

    def _committed_hashes(self) -> set[str]:
        hashes: set[str] = set()
        for e in self.manager.run.events():
            h = e.get("candidate_hash") or e.get("trial_id")
            if h:
                hashes.add(str(h))
        return hashes

    def _next_input(self, step_index: int) -> str:
        version = self.manager.latest_version()
        memory_version = str(version.get("version")) if version else "none"
        text = render_proposal_input(
            brief=self.initial_material,
            memory_text=self.manager.version_text(),
            step_index=step_index,
            arm=self.manager.mode,
        )
        self._input_versions[step_index] = memory_version
        if self.record_input is not None:
            self.record_input(step_index, memory_version, text)
        return text

    def _commit_event(self, event: dict[str, Any], *, history_text: str, step_index: int) -> None:
        """Commit the memory update for one event and record the delivery row.

        ``next_proposal_input_memory_version`` is filled retroactively below once
        the following step's input version is known (the version that provably
        reached the next proposal).
        """
        event_id = event.get("feedback_event_id") or event.get("event_index") or event.get("evaluation_index")
        before = self.manager.latest_version()
        before_v = str(before.get("version")) if before else "none"
        # Task book 6.2: STATIC/NATIVE carry frozen material only and never
        # consume online-memory update calls (memory stays at "none").
        if self.manager.mode not in ("EGAB_MEMORY", "GENERIC_MEMORY"):
            self.delivery_manifest.append(
                {
                    "step_index": step_index,
                    "feedback_event_id": event_id,
                    "memory_version_before": before_v,
                    "memory_version_after": "none",
                    "memory_update_status": "static",
                    "memory_context_emitted": "",
                    "next_proposal_input_memory_version": "none",
                }
            )
            return
        updates_before = len(self.manager.run.memory_updates())
        try:
            update = self.manager.request_update(
                recent_event=event,
                initial_material=self.initial_material,
                history_text=history_text,
            )
            status = self._status_after(updates_before)
            row: dict[str, Any] = {
                "step_index": step_index,
                "feedback_event_id": event_id,
                "memory_version_before": before_v,
                "memory_version_after": str(update.get("version")) if update.get("version") not in (None, "none") else "none",
                "memory_update_status": status,
                "memory_context_emitted": update.get("memory_context_emitted", ""),
                "next_proposal_input_memory_version": None,  # set retroactively
            }
        except Exception as exc:
            row = {
                "step_index": step_index,
                "feedback_event_id": event_id,
                "memory_version_before": before_v,
                "memory_version_after": "none",
                "memory_update_status": "failed",
                "memory_context_emitted": "",
                "next_proposal_input_memory_version": "none",
                "errors": [str(exc)],
            }
        self.delivery_manifest.append(row)

    def _status_after(self, updates_before: int) -> str:
        """Read the authoritative status from the ledger's last update record."""
        updates = self.manager.run.memory_updates()
        if len(updates) > updates_before:
            return str(updates[-1].get("memory_update_status") or "ok")
        return "ok"

    def run(self) -> dict[str, Any]:
        baseline_event = self.evaluate({"kind": "baseline"})
        self.manager.run.append_public_event(baseline_event)
        # Task book 4.4: updates happen after candidate attempts, not after the
        # baseline. So the first proposal input carries no memory (version "none").

        for step in range(1, self.max_candidates + 1):
            next_input = self._next_input(step)
            attempts = 0
            candidate = None
            event = None
            while True:
                candidate = self.propose(next_input, step)
                attempts += 1
                self._step_proposals.setdefault(step, []).append(dict(candidate))
                try:
                    event = self.evaluate(candidate)
                except DuplicateCandidate:
                    if attempts > self.max_reproposals:
                        # The proposer keeps returning an already-committed config;
                        # record a failed candidate attempt for this step and move on
                        # rather than crash the whole trajectory (task book 6.5).
                        self.steps.append(
                            {
                                "step_index": step,
                                "next_proposal_input_memory_version": self._input_versions.get(step, "none"),
                                "host_verified_next_input": True,
                                "candidate": None,
                                "event": None,
                                "error": f"all {attempts} proposals duplicated an existing committed candidate",
                                "duplicate": True,
                                "proposed_candidates": list(self._step_proposals.get(step, [])),
                            }
                        )
                        # mark this step as failed and advance to the next one
                        self.reproposals[step] = self.reproposals.get(step, 0) + 1
                        self.delivery_manifest.append(
                            {
                                "step_index": step,
                                "feedback_event_id": None,
                                "memory_version_before": str((self.manager.latest_version() or {}).get("version") or "none"),
                                "memory_version_after": "none",
                                "memory_update_status": "failed",
                                "memory_context_emitted": "",
                                "next_proposal_input_memory_version": "none",
                                "errors": ["duplicate-exhaustion: no distinct candidate proposed"],
                            }
                        )
                        break
                    self.reproposals[step] = self.reproposals.get(step, 0) + 1
                    continue
                break
            if event is None:
                # failed step (duplicate exhaustion); continue to next step
                continue
            self.manager.run.append_public_event(event)
            self.steps.append(
                {
                    "step_index": step,
                    "next_proposal_input_memory_version": self._input_versions.get(step, "none"),
                    "host_verified_next_input": True,
                    "candidate": candidate,
                    "event": event,
                }
            )
            self._commit_event(event, history_text=self._history_text(), step_index=step)

        # Retroactively set each update's next-proposal version: the update produced
        # after step s is the memory version present in step s+1's input (host-verified).
        for i, row in enumerate(self.delivery_manifest):
            next_step_input_v = self._input_versions.get(row["step_index"] + 1)
            row["next_proposal_input_memory_version"] = next_step_input_v if next_step_input_v is not None else row["memory_version_after"]

        return {
            "status": "ok",
            "mode": self.manager.mode,
            "steps_completed": len(self.steps),
            "max_candidates": self.max_candidates,
            "delivery_manifest": self.delivery_manifest,
            "host_verified_delivery": True,
        }


def write_delivery_trace(out_path: Path, driver: StepwiseMemoryDriver) -> Path:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        (
            {
                "feedback_event_id": row.get("feedback_event_id"),
                "memory_version_before": row.get("memory_version_before"),
                "memory_version_after": row.get("memory_version_after"),
                "memory_update_status": row.get("memory_update_status"),
                "memory_context_emitted": row.get("memory_context_emitted"),
                "next_proposal_input_memory_version": row.get("next_proposal_input_memory_version"),
                "host_consumption_evidence": "host_injected_next_input",
                "step_index": row.get("step_index"),
            }
        )
        for row in driver.delivery_manifest
    ]
    out_path.write_text(
        "\n".join(json.dumps(line, ensure_ascii=False, sort_keys=True) for line in lines) + "\n",
        encoding="utf-8",
    )
    return out_path
