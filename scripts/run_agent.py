#!/usr/bin/env python3
"""Run EGAB as a standalone agent: task -> model/tools -> answer and trace."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
from uuid import uuid4

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.agent import Agent, AgentConfig
from scripts.agent_model import AgentModelError, OpenAICompatibleModel
from scripts.operation_memory import audit_bank
from scripts.problem_prior import ProblemPrior
from scripts.problem_sources import select_problem_sources


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", nargs="?", help="Task for the agent")
    parser.add_argument("--task-file", type=Path, help="Read the task from a UTF-8 file")
    parser.add_argument("--workspace", type=Path, default=Path("."), help="Existing working directory (default: .)")
    parser.add_argument("--base-url", help="OpenAI-compatible base URL; otherwise EGAB_BASE_URL")
    parser.add_argument("--model", help="Model name; otherwise EGAB_MODEL")
    parser.add_argument("--max-tokens", type=int, default=2048, help="Output-token cap per model call")
    parser.add_argument("--max-steps", type=int, default=30, help="Maximum decision turns")
    parser.add_argument("--max-model-calls", type=int, default=60, help="Total calls, including review and failures")
    parser.add_argument("--timeout", type=float, default=300, help="Run deadline in seconds")
    parser.add_argument("--request-timeout", type=float, default=60, help="Socket timeout per model request")
    parser.add_argument("--allow-shell", action="store_true", help="Enable argv commands with host permissions")
    parser.add_argument("--review", action="store_true", help="Enable internal decision review (default: off)")
    parser.add_argument("--review-interval", type=int, default=5, help="Review every N turns and before final answers")
    parser.add_argument("--tool-argument-feedback", action="store_true",
                        help="Add evidence-based guidance to supported argument errors")
    parser.add_argument("--source-location-feedback", action="store_true",
                        help="Cite a previously listed path when a workspace read fails")
    parser.add_argument("--budget-feedback", action="store_true",
                        help="Offer one evidence-based reminder when the execution budget runs low")
    parser.add_argument("--silent-output-feedback", action="store_true",
                        help="Point to a trailing expression when a Python -c command succeeds with empty stdout")
    parser.add_argument("--memory-bank", type=Path, help="Optional source-bound operation memory")
    parser.add_argument("--memory-sources", type=Path, help="Source root to audit (default: bank directory)")
    parser.add_argument("--problem-prior", action="store_true",
                        help="Collect background and maintain predictions within this scientific problem")
    parser.add_argument("--problem-evidence-tool", action="store_true",
                        help="Let the agent look up recorded evidence by hypothesis ID (enables --problem-prior)")
    parser.add_argument("--problem-state", type=Path,
                        help="Save or resume this problem's notes at this file (enables --problem-prior)")
    parser.add_argument("--problem-source", action="append", type=Path, default=[], metavar="FILE",
                        help="Search this local manual or official documentation before solving (repeatable)")
    parser.add_argument("--task-id", help="Task identity for traces and memory isolation")
    parser.add_argument("--task-group-id", help="Related-task identity for memory isolation")
    parser.add_argument("--environment-id", default="workspace-v1", help="Tool environment identity")
    parser.add_argument("--out", type=Path, help="Fresh output directory (default: workspace/.egab/runs/<unique>)")
    parser.add_argument("--json", action="store_true", help="Print full result JSON instead of the answer")
    args = parser.parse_args(argv)
    if bool(args.task) == bool(args.task_file):
        parser.error("provide either a task or --task-file")
    if args.memory_sources and not args.memory_bank:
        parser.error("--memory-sources requires --memory-bank")
    args.problem_prior = bool(args.problem_prior or args.problem_evidence_tool or args.problem_state or args.problem_source)
    if args.problem_prior and args.memory_bank:
        parser.error("a problem prior cannot be combined with a cross-task --memory-bank")
    return args


def main(argv=None):
    args = parse_args(argv)
    try:
        task = args.task_file.read_text(encoding="utf-8") if args.task_file else args.task
        if not task.strip():
            raise ValueError("Task must not be empty")
        config = AgentConfig(max_steps=args.max_steps, max_model_calls=args.max_model_calls,
                             timeout=args.timeout, review=args.review, review_interval=args.review_interval,
                             problem_evidence_tool=args.problem_evidence_tool,
                             tool_argument_feedback=args.tool_argument_feedback,
                             source_location_feedback=args.source_location_feedback,
                             budget_feedback=args.budget_feedback,
                             silent_output_feedback=args.silent_output_feedback)
        model = OpenAICompatibleModel.from_env(base_url=args.base_url, model=args.model,
                                               max_tokens=args.max_tokens, timeout=args.request_timeout)
        bank, audit = None, None
        if args.memory_bank:
            bank = json.loads(args.memory_bank.read_text(encoding="utf-8"))
            sources = args.memory_sources or args.memory_bank.resolve().parent
            audit = audit_bank(bank, sources)
            if audit["status"] != "ok":
                raise ValueError("Memory source audit failed; check --memory-sources")
        workspace = args.workspace.expanduser().resolve(strict=True)
        agent = Agent(model, workspace=workspace, config=config,
                      allow_shell=args.allow_shell, memory_bank=bank)
        run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid4().hex[:12]
        output = (args.out or workspace / ".egab" / "runs" / run_id).expanduser().resolve()
        prior, task_id = None, args.task_id
        if args.problem_prior:
            task_id = task_id or "problem-" + hashlib.sha256(task.encode()).hexdigest()[:20]
            sources = select_problem_sources(task, args.problem_source)
        output.mkdir(parents=True, exist_ok=False)
        if args.problem_prior:
            prior_path = (args.problem_state or output / "problem-prior.json").expanduser().resolve()
            prior = ProblemPrior(task_id, task, path=prior_path, sources=sources)
        with (output / "events.jsonl").open("x", encoding="utf-8") as stream:
            def write_event(event):
                stream.write(json.dumps(event, ensure_ascii=False, allow_nan=False) + "\n")
                stream.flush()

            agent.event_sink = write_event
            result = agent.run(task, task_id=task_id, task_group_id=args.task_group_id,
                               environment_id=args.environment_id, problem_prior=prior)
        payload = result.to_dict()
        payload["output_dir"] = str(output)
        if prior is not None:
            payload["problem_prior"] = str(prior_path)
        if audit is not None:
            payload["memory_audit"] = audit
        with (output / "result.json").open("x", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
        if result.memory_events:
            with (output / "memory-events.jsonl").open("x", encoding="utf-8") as stream:
                for event in result.memory_events:
                    stream.write(json.dumps(event, ensure_ascii=False, allow_nan=False) + "\n")
    except (AgentModelError, ValueError, OSError, TypeError, KeyError) as exc:
        print(f"egab run: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) if args.json
          else result.answer or f"Stopped: {result.status}: {result.error}")
    print(f"EGAB run: {result.status}; {result.model_calls} model calls; trace: {output}", file=sys.stderr)
    return 0 if result.status == "completed" else 130 if result.status == "interrupted" else 1


if __name__ == "__main__":
    raise SystemExit(main())
