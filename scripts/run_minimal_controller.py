#!/usr/bin/env python3
"""Replay or run the small EGAB feedback controller from a JSON contract."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

try:
    from scripts.minimal_controller import ControllerConfig, run_loop
except ModuleNotFoundError:
    from minimal_controller import ControllerConfig, run_loop


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="JSON contract with actions and scripted steps")
    parser.add_argument("--output", type=Path, help="Write the resulting controller state")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    payload: dict[str, Any] = json.loads(args.input.read_text(encoding="utf-8"))
    config_payload = payload.get("config", {})
    raw_threshold = config_payload.get("quality_threshold")
    config = ControllerConfig(
        budget=float(config_payload["budget"]),
        patience=int(config_payload.get("patience", 2)),
        min_rounds_before_patience=int(
            config_payload.get("min_rounds_before_patience", 3)
        ),
        quality_threshold=float(raw_threshold) if raw_threshold is not None else None,
        direction=config_payload.get("direction", "higher"),
    )
    steps = iter(payload.get("steps", []))

    def execute(action: str, cost: float) -> dict[str, Any]:
        # Scripted results are used for deterministic smoke/replay only.
        current = getattr(execute, "step", None)
        if current is None:
            raise RuntimeError("scripted step was not prepared")
        result = dict(current.get("result", {}))
        scripted_action = result.get("action")
        if scripted_action is not None and scripted_action != action:
            raise ValueError(
                f"scripted result action {scripted_action!r} does not match selected action {action!r}"
            )
        result["action"] = action
        result.setdefault("cost", cost)
        execute.step = None
        return result

    def propose_and_prepare(summary: dict[str, Any], valid_actions: tuple[str, ...]) -> Any:
        execute.step = None
        try:
            step = next(steps)
        except StopIteration:
            return {"_stop": "scripted_steps_exhausted"}
        execute.step = step
        return step.get("proposal", {})

    state = run_loop(
        config,
        payload["valid_actions"],
        propose_and_prepare,
        execute,
        task_id=str(payload.get("task_id", "task")),
    )
    rendered = json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
