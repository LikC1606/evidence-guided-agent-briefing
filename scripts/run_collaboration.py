#!/usr/bin/env python3
"""Serve EGAB as a cooperating agent over stdin/stdout JSON lines.

The main agent keeps task execution authority. Brief and chat share one task
budget; public observations never call the model. Close ends a task; EOF ends the
process and its retained experience.
"""

from __future__ import annotations

import argparse
from contextlib import ExitStack
import json
import math
from pathlib import Path
import sys
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.agent_model import AgentModelError, OpenAICompatibleModel
from scripts.collaboration_agent import CollaborationConfig, EGAB
from scripts.operation_memory import audit_bank


_FIELDS = {
    "start": {"task", "task_id", "task_group_id", "environment_id", "observations",
              "historical_evidence", "environment", "question_index", "deadline"},
    "observe": {"action", "observation", "context", "response_to"},
    "brief": {"context", "candidate", "max_model_calls"},
    "ask": {"question", "reply_to", "context", "candidate", "max_model_calls"},
    "chat": {"question", "context", "candidate", "max_model_calls"},
    "cancel": {"reason"},
    "close": set(),
}


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--knowledge", type=Path, help="Existing directory of supporting documents")
    parser.add_argument("--base-url", help="OpenAI-compatible base URL; otherwise EGAB_BASE_URL")
    parser.add_argument("--model", help="Model name; otherwise EGAB_MODEL")
    parser.add_argument("--max-tokens", type=int, default=1024, help="Output-token cap per model call")
    parser.add_argument("--max-steps", type=int, default=6, help="Maximum model/tool turns per request for help")
    parser.add_argument("--max-model-calls", type=int, default=30, help="Total model-call budget for the session")
    parser.add_argument("--max-requests", type=int, help="Total ask budget for the session, including follow-ups")
    parser.add_argument("--timeout", type=float, default=60, help="Time budget per collaboration job, including follow-ups")
    parser.add_argument("--request-timeout", type=float, default=60, help="Socket timeout per model request")
    parser.add_argument("--experience", action="store_true", help="Let EGAB extract and retrieve public structured experience")
    parser.add_argument("--no-retain-experience", action="store_true", help="Reset experience when starting each task")
    parser.add_argument("--memory-max-facts", type=int, default=48, help="Maximum retained experience facts")
    parser.add_argument("--memory-max-chars", type=int, default=8000, help="Maximum retrieved experience JSON characters")
    parser.add_argument("--max-delivery-chars", type=int, default=12000, help="Maximum final serialized collaboration reply characters")
    parser.add_argument("--memory-bank", type=Path, help="Optional source-bound operation memory")
    parser.add_argument("--memory-sources", type=Path, help="Source root to audit (default: bank directory)")
    parser.add_argument("--out", type=Path, help="Fresh optional directory for events.jsonl and report.json")
    args = parser.parse_args(argv)
    if args.memory_sources and not args.memory_bank:
        parser.error("--memory-sources requires --memory-bank")
    return args


def _strict_json(text: str) -> Any:
    def reject_constant(_value):
        raise ValueError("Nonfinite JSON numbers are not supported")

    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate JSON object keys are not supported")
            result[key] = value
        return result

    try:
        result = json.loads(text, parse_constant=reject_constant, object_pairs_hook=unique_object)
        json.dumps(result, allow_nan=False)
        return result
    except (ValueError, TypeError, RecursionError):
        raise ValueError("Command must be valid finite JSON with unique object keys") from None


def _command(text: str) -> tuple[str, dict]:
    value = _strict_json(text)
    if not isinstance(value, dict):
        raise ValueError("Command must be a JSON object")
    op = value.get("op")
    if not isinstance(op, str) or op not in _FIELDS:
        raise ValueError("op must be start, observe, brief, chat, cancel, ask, or close")
    arguments = {key: item for key, item in value.items() if key != "op"}
    if arguments.keys() - _FIELDS[op]:
        raise ValueError(f"Unexpected fields for {op}")
    if op == "start":
        if not isinstance(arguments.get("task"), str) or not arguments["task"].strip():
            raise ValueError("start requires a nonempty task string")
        for key in ("task_id", "task_group_id", "environment_id", "environment"):
            if key in arguments and arguments[key] is not None and (
                not isinstance(arguments[key], str) or not arguments[key].strip()
            ):
                raise ValueError(f"{key} must be a nonempty string")
        if "environment_id" in arguments and arguments["environment_id"] is None:
            raise ValueError("environment_id must be a nonempty string")
        if arguments.get("observations") is not None and not isinstance(arguments["observations"], dict):
            raise ValueError("observations must be an object")
        if arguments.get("historical_evidence") is not None and not isinstance(arguments["historical_evidence"], dict):
            raise ValueError("historical_evidence must be an object")
        if arguments.get("question_index") is not None and (
            type(arguments["question_index"]) is not int or arguments["question_index"] < 0
        ):
            raise ValueError("question_index must be a nonnegative integer")
        if arguments.get("deadline") is not None and (
            isinstance(arguments["deadline"], bool)
            or not isinstance(arguments["deadline"], (int, float))
            or not math.isfinite(arguments["deadline"])
        ):
            raise ValueError("deadline must be a finite monotonic time")
    if op in {"ask", "chat"}:
        if not isinstance(arguments.get("question"), str) or not arguments["question"].strip():
            raise ValueError(f"{op} requires a nonempty question string")
        if arguments.get("reply_to") is not None and (
            not isinstance(arguments["reply_to"], str) or not arguments["reply_to"].strip()
        ):
            raise ValueError("reply_to must be a nonempty string")
    if op in {"ask", "chat", "brief"}:
        if arguments.get("max_model_calls") is not None and (
            type(arguments["max_model_calls"]) is not int or arguments["max_model_calls"] <= 0
        ):
            raise ValueError("max_model_calls must be a positive integer or None")
    if op == "observe" and arguments.get("response_to") is not None and (
        not isinstance(arguments["response_to"], str) or not arguments["response_to"].strip()
    ):
        raise ValueError("response_to must be a nonempty string")
    if op == "cancel" and "reason" in arguments and (
        not isinstance(arguments["reason"], str) or not arguments["reason"].strip()
    ):
        raise ValueError("reason must be a nonempty string")
    if op in {"observe", "ask", "chat", "brief"} and arguments.get("context") is not None and not isinstance(arguments["context"], dict):
        raise ValueError("context must be an object")
    return op, arguments


def _write(payload: dict) -> None:
    print(json.dumps(payload, ensure_ascii=False, allow_nan=False), flush=True)


def _error(op: str | None, error: Exception) -> dict:
    return {"ok": False, "op": op, "error": {"type": type(error).__name__, "message": str(error)}}


def main(argv=None) -> int:
    args = parse_args(argv)
    try:
        config = CollaborationConfig(max_steps=args.max_steps, max_model_calls=args.max_model_calls,
                                     timeout=args.timeout, max_requests=args.max_requests,
                                     memory_max_facts=args.memory_max_facts, memory_max_chars=args.memory_max_chars,
                                     retain_experience=not args.no_retain_experience,
                                     max_delivery_chars=args.max_delivery_chars)
        model = OpenAICompatibleModel.from_env(base_url=args.base_url, model=args.model,
                                               max_tokens=args.max_tokens, timeout=args.request_timeout)
        knowledge = args.knowledge.expanduser().resolve(strict=True) if args.knowledge else None
        if knowledge is not None and not knowledge.is_dir():
            raise NotADirectoryError("--knowledge must identify an existing directory")
        bank, audit = None, None
        if args.memory_bank:
            bank = _strict_json(args.memory_bank.read_text(encoding="utf-8"))
            sources = args.memory_sources or args.memory_bank.resolve().parent
            audit = audit_bank(bank, sources)
            if audit["status"] != "ok":
                raise ValueError("Memory source audit failed; check --memory-sources")
        with ExitStack() as stack:
            output = args.out.expanduser().resolve() if args.out else None
            if output is not None:
                output.mkdir(parents=True, exist_ok=False)
                stream = stack.enter_context((output / "events.jsonl").open("x", encoding="utf-8"))

                def event_sink(event):
                    stream.write(json.dumps(event, ensure_ascii=False, allow_nan=False) + "\n")
                    stream.flush()
            else:
                event_sink = None
            egab = EGAB(model, knowledge=knowledge, config=config, memory_bank=bank, event_sink=event_sink,
                        experience=args.experience)
            session = None
            report = None
            reports = []
            try:
                for line in sys.stdin:
                    op = None
                    try:
                        op, arguments = _command(line)
                        if op == "start":
                            if session is not None and not session.closed:
                                raise ValueError("This process already has an open session")
                            session = egab.start(**arguments)
                            report = None
                            result = session.report()
                            if audit is not None:
                                result = {**result, "memory_audit": audit}
                        else:
                            if session is None:
                                raise ValueError("Send start before observe, brief, chat, ask, cancel, or close")
                            if op == "observe":
                                result = session.observe(**arguments)
                            elif op == "brief":
                                reply = session.brief(**arguments)
                                result = None if reply is None else reply.to_dict()
                            elif op == "ask":
                                result = session.ask(**arguments).to_dict()
                            elif op == "chat":
                                result = session.chat(**arguments).to_dict()
                            elif op == "cancel":
                                result = session.cancel(**arguments)
                            else:
                                was_closed = session.closed
                                report = session.close()
                                if not was_closed:
                                    reports.append(report)
                                result = report
                        _write({"ok": True, "op": op, "result": result})
                    except (ValueError, TypeError, KeyError, OSError, RuntimeError) as error:
                        _write(_error(op, error))
            finally:
                if session is not None and report is None:
                    report = session.close()
                    reports.append(report)
                if output is not None:
                    report = report or {"status": "not_started", "model_calls": 0, "events": []}
                    if len(reports) > 1:
                        report = {"sessions": reports,
                                  "model_calls": sum(item["model_calls"] for item in reports)}
                    if audit is not None:
                        report = {**report, "memory_audit": audit}
                    with (output / "report.json").open("x", encoding="utf-8") as stream:
                        json.dump(report, stream, ensure_ascii=False, allow_nan=False, indent=2)
                        stream.write("\n")
    except (AgentModelError, ValueError, OSError, TypeError, KeyError, RuntimeError) as error:
        _write(_error(None, error))
        print(f"egab collaborate: {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("egab collaborate: interrupted", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
