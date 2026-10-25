#!/usr/bin/env python3
"""Inspect fresh EGAB advice at public cuts of an existing database campaign.

This is a diagnostic fragment replay, not a scored benchmark. Only public task
prompts and nonterminal QUERY action/observation pairs enter EGAB. Earlier public
receipts rebuild typed experience without replaying old model consolidation.
No SQLite file, scorer, gold answer, result metadata or question_history is used.
An optional actor call proposes one next action; the script never executes it.
Each cut starts fresh budgets and a transcript reconstructed from executed QUERY
receipts. It does not resume the old actor dialogue or EGAB consultation state.
"""

from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import sys
import time

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.benchmark_database import (
    ACTOR_INSTRUCTIONS, CALLER_DEFAULTS, RoleModel, collaboration_config,
    collaboration_context, collaboration_advice_message, open_model, summarize_calls,
)
from scripts.collaboration_agent import EGAB
from scripts.collaboration_evidence import actor_context
from scripts.database_evidence import annotate_receipt


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CASES = ((10, 7), (29, 14), (29, 15))
DEFAULT_QUESTION = (
    "Help advance the original task from these public observations. Identify a "
    "useful next step and what remains unverified."
)


def _json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + "\n"


def _digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _write(path, value):
    with Path(path).open("x", encoding="utf-8") as stream:
        stream.write(_json(value))


def parse_case(value):
    try:
        question_index, receipt_count = (int(part) for part in value.split(":"))
        if question_index < 0 or receipt_count < 0:
            raise ValueError
    except ValueError:
        raise argparse.ArgumentTypeError("case must be nonnegative question_index:QUERY_count") from None
    return question_index, receipt_count


def public_episode(raw, *, receipt_count=None):
    """Project before inspecting bodies; discard terminal and future feedback."""
    receipts = []
    for receipt in raw["receipts"]:
        if receipt_count is not None and len(receipts) >= receipt_count:
            break
        # Do not inspect terminal action/observation, even if it was a QUERY
        # whose native feedback also includes grading or a reference answer.
        if receipt.get("instance_complete") is not False:
            break
        action = receipt["action"]
        if action["action"] != "QUERY":
            raise ValueError("A nonterminal replay receipt must be an executed QUERY")
        if not isinstance(action["content"], str) or not isinstance(receipt["observation"], str):
            raise ValueError("Replay requires text SQL and its public text observation")
        receipts.append({"action": {"action": "QUERY", "content": action["content"]},
                         "observation": receipt["observation"]})
    if receipt_count is not None and len(receipts) != receipt_count:
        raise ValueError("Requested cut exceeds available nonterminal QUERY receipts")
    return {"question_index": raw["question_index"], "question_id": raw["question_id"],
            "stage": raw["stage"], "prompt": raw["prompt"], "receipts": receipts}


def public_request(raw, receipt_count):
    """Read only the main request at this cut, not later dialogue or replies."""
    for event in raw.get("collaboration_events", []):
        if event.get("event") != "main_request":
            continue
        if event.get("context", {}).get("queries_executed") != receipt_count:
            continue
        candidate = event.get("candidate")
        if candidate is not None:
            if not isinstance(candidate, dict) or candidate.get("action") not in {"QUERY", "ANSWER"}:
                raise ValueError("Recorded candidate must be a public database action")
            candidate = {"action": candidate["action"], "content": candidate["content"]}
        return {"question": event["message"], "candidate": candidate, "origin": "recorded_main_request"}
    return {"question": DEFAULT_QUESTION, "candidate": None, "origin": "diagnostic_followup"}


def load_inputs(campaign, cases, *, arm="egab_experience", run_index=0,
                entry="brief", candidate_diagnostic=False):
    """Separate every cut from later receipts while retaining earlier tasks."""
    campaign = Path(campaign)
    plan_path = campaign / "plan.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    config = {**CALLER_DEFAULTS,
              **{key: plan[key] for key in CALLER_DEFAULTS if key in plan},
              **{key: plan[key] for key in ("model", "model_path", "context_tokens")}}
    if "helper_model" in plan:
        config["helper_model"] = plan["helper_model"]
    hashes = {"plan.json": _digest(plan_path)}
    records = {}
    for index in range(max(index for index, _ in cases) + 1):
        path = campaign / "run" / f"{arm}--run-{run_index}--q-{index:02d}.json"
        records[index] = json.loads(path.read_text(encoding="utf-8"))
        hashes[str(path.relative_to(campaign))] = _digest(path)
    slices = []
    for index, count in cases:
        current = public_episode(records[index], receipt_count=count)
        request = {"question": DEFAULT_QUESTION, "candidate": None, "origin": "fresh_pre_action_cut"}
        if entry == "chat" or candidate_diagnostic:
            request = public_request(records[index], count)
            if not candidate_diagnostic:
                request["candidate"] = None
        slices.append({"name": f"q{index:02d}-after-{count}-queries", "current": current,
                       "history": [public_episode(records[previous]) for previous in range(index)],
                       "request": request})
    return {"config": config, "arm": arm, "run_index": run_index, "cases": slices}, hashes


def source_hashes():
    paths = {Path(__file__).resolve(), ROOT / "scripts/local_model_worker.py",
             *(ROOT / "scripts").glob("collaboration*.py")}
    for name, module in list(sys.modules.items()):
        if name.startswith("scripts.") and getattr(module, "__file__", None):
            path = Path(module.__file__).resolve()
            if path.is_relative_to(ROOT) and path.is_file():
                paths.add(path)
    return {str(path.relative_to(ROOT)): _digest(path) for path in sorted(paths)}


class CallBudget:
    """Shared hard cap on attempted helper and optional actor requests."""

    def __init__(self, client, limit):
        self.client, self.limit, self.issued = client, limit, 0
        self.model = client.model
        self.helper_model_name = getattr(client, "helper_model_name", client.model)

    @property
    def remaining(self):
        return self.limit - self.issued

    def generate(self, messages, **kwargs):
        if self.remaining <= 0:
            raise RuntimeError("Public replay model-call budget exhausted")
        self.issued += 1
        return self.client.generate(messages, **kwargs)


def _observe_episode(session, episode):
    for number, receipt in enumerate(episode["receipts"], 1):
        outcome = annotate_receipt(receipt["action"], receipt["observation"])["outcome"]
        session.observe(action=receipt["action"], observation=receipt["observation"],
                        context={"receipt_id": f"Q{episode['question_index']}:O{number}",
                                 "outcome": outcome, "stage": episode["stage"]})


def replay_case(case, budget, *, config=None, query_budget=None, max_tokens=None,
                actor_next=False, entry="brief", candidate_diagnostic=False, arm="egab_experience"):
    """Run one fresh session; history reconstruction makes no model requests."""
    if budget.remaining <= 0:
        return {"name": case["name"], "status": "not_run_call_limit"}
    config = {**CALLER_DEFAULTS, **(config or {})}
    if query_budget is not None:
        config["query_budget"] = query_budget
    if max_tokens is not None:
        config["helper_max_tokens"] = config["actor_max_tokens"] = max_tokens
    helper = RoleModel(budget, "helper", config["helper_max_tokens"])
    egab = EGAB(helper, experience=True,
                config=collaboration_config(config, retain_experience=arm == "egab_experience"))
    for episode in case["history"]:
        session = egab.start(episode["prompt"], task_id=str(episode["question_id"]),
                             environment_id="clbench-database", environment=episode["stage"],
                             question_index=episode["question_index"],
                             observations={"available_actions": ["QUERY", "ANSWER"], "stage": episode["stage"]})
        _observe_episode(session, episode)
        session.close()
    current = case["current"]
    started = time.monotonic()
    response_deadline = started + config["response_timeout_seconds"] - 2
    question_deadline = started + config["question_wall_seconds"]

    def remaining():
        return max(0, min(response_deadline, question_deadline) - time.monotonic())

    helper.remaining = remaining
    session = egab.start(current["prompt"], task_id=str(current["question_id"]),
                         environment_id="clbench-database", environment=current["stage"],
                         question_index=current["question_index"], deadline=question_deadline,
                         observations={"available_actions": ["QUERY", "ANSWER"], "stage": current["stage"],
                                       # The live caller polls before its first QUERY, even when
                                       # that poll is silent. Preserve its initial public budget
                                       # fields and their serialization order without inference.
                                       **collaboration_context(config, 0, actor_calls=0)})
    _observe_episode(session, current)
    count = len(current["receipts"])
    # The reconstructed actor made one call for each replayed QUERY. Old ASK,
    # advice, invalid proposals and their spent resources are intentionally absent.
    actor_calls = count
    context = collaboration_context(config, count, actor_calls=actor_calls)
    candidate = case["request"]["candidate"] if candidate_diagnostic else None
    helper_start = len(budget.client.calls)
    reply = None
    if remaining() > 2:
        # The diagnostic transport cap may narrow the shared task budget. With
        # enough capacity this uses exactly the live caller's request resources.
        call_cap = budget.remaining if budget.remaining < config["helper_calls_per_question"] else None
        if entry == "brief":
            reply = session.brief(candidate=candidate, context=context, max_model_calls=call_cap)
        else:
            reply = session.chat(case["request"]["question"], candidate=candidate,
                                 context=context, max_model_calls=call_cap)
    if helper.fatal_error is not None:
        raise helper.fatal_error
    delivered = reply if reply is not None and remaining() > 0 else None
    result = {"name": case["name"], "arm": arm, "entry": entry,
              "status": reply.status if reply else "no_information",
              "mode": "candidate_diagnostic" if candidate_diagnostic else "fresh_public_cut",
              "candidate": candidate, "context": context,
              "reconstructed_actor_calls": actor_calls,
              "new_reply": delivered.to_dict() if delivered else None,
              "reply_cost": summarize_calls(budget.client.calls[helper_start:])}
    if (actor_next and budget.remaining > 0 and remaining() > 0
            and actor_calls < config["actor_max_calls_per_question"]):
        messages = [{"role": "system", "content": ACTOR_INSTRUCTIONS},
                    {"role": "user", "content": current["prompt"]}]
        for receipt in current["receipts"]:
            messages.extend([{"role": "assistant", "content": json.dumps(receipt["action"], ensure_ascii=False)},
                             {"role": "user", "content": receipt["observation"]}])
        if delivered is not None:
            messages.append(collaboration_advice_message(delivered.to_dict()))
        try:
            messages, omitted = actor_context(messages, 2, config["actor_history_chars"])
            result["actor_context_omissions"] = omitted
            actor = budget.generate(messages, role="actor", max_tokens=config["actor_max_tokens"],
                                    timeout=min(remaining(), config["response_timeout_seconds"]))
            result["actor_next"] = {"text": actor.text, "usage": actor.usage, "executed": False}
        except Exception as error:
            result["actor_next"] = {"status": "error", "error_type": type(error).__name__, "executed": False}
    result["session_report"] = session.close()
    return result


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path, help="Fresh output directory")
    parser.add_argument("--case", action="append", type=parse_case, help="0-based question_index:QUERY_count")
    parser.add_argument("--entry", choices=("brief", "chat"), default="brief")
    parser.add_argument("--candidate-diagnostic", action="store_true",
                        help="Inspect the old ASK candidate as a separate diagnostic; not the live pre-action caller")
    parser.add_argument("--arm", choices=("egab_no_experience", "egab_experience"), default="egab_experience")
    parser.add_argument("--run-index", type=int, default=0)
    parser.add_argument("--prepare-only", action="store_true", help="Freeze public inputs without starting a worker")
    parser.add_argument("--runtime", type=Path, help="Existing offline model Python environment for the worker")
    parser.add_argument("--image", default="vllm/vllm-openai:v0.25.0")
    parser.add_argument("--gpu", default="0")
    parser.add_argument("--max-calls", type=int, default=12, help="Combined helper/actor request limit, at most 20")
    parser.add_argument("--max-tokens", type=int, help="Explicit diagnostic override of both model token caps")
    parser.add_argument("--actor-next", action="store_true", help="Propose but never execute one actor action per cut")
    args = parser.parse_args(argv)
    if not 1 <= args.max_calls <= 20:
        parser.error("--max-calls must be between 1 and 20")
    if (args.max_tokens is not None and args.max_tokens <= 0) or args.run_index < 0:
        parser.error("--max-tokens must be positive and --run-index must be nonnegative")
    if not args.prepare_only and args.runtime is None:
        parser.error("--runtime is required unless --prepare-only is set")
    return args


def main(argv=None):
    args = parse_args(argv)
    inputs, hashes = load_inputs(args.campaign, args.case or DEFAULT_CASES,
                                arm=args.arm, run_index=args.run_index,
                                entry=args.entry, candidate_diagnostic=args.candidate_diagnostic)
    if args.max_tokens is not None:
        inputs["config"].update(helper_max_tokens=args.max_tokens, actor_max_tokens=args.max_tokens)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    _write(out / "public-inputs.json", inputs)
    manifest = {"kind": "public_database_fragment_replay", "campaign": str(args.campaign.resolve()),
                "arm": inputs["arm"],
                "input_sha256": _digest(out / "public-inputs.json"), "historical_file_sha256": hashes,
                "source_sha256": source_hashes(), "max_model_calls": args.max_calls,
                "max_tokens": args.max_tokens, "actor_next": args.actor_next, "entry": args.entry,
                "candidate_diagnostic": args.candidate_diagnostic,
                "caller_config": inputs["config"],
                "state_reconstruction": {
                    "kind": "fresh_public_cut",
                    "actor_history": "Re-encoded executed QUERY/observation pairs only; no old ASK, advice or invalid proposals.",
                    "actor_calls_used": "Number of reconstructed current QUERY pairs, not the old campaign counter.",
                    "helper_resources": "Fresh task call/request/time budgets; no old consultation or discussed-state restoration.",
                    "timing": "Fresh response and question deadlines; previous inference/execution time is not replayed.",
                },
                "memory": ("Rebuilt typed experience from prior nonterminal public receipts; no old model consolidation."
                           if inputs["arm"] == "egab_experience" else
                           "No cross-task experience; each rebuilt task starts with an empty experience bank."),
                "scope": "Advice and optional next-action inspection; no SQL execution, benchmark scoring or baseline run."}
    if args.prepare_only:
        _write(out / "manifest.json", manifest)
        _write(out / "summary.json", {"status": "prepared", "model_calls": 0,
                                      "cases": [case["name"] for case in inputs["cases"]]})
        return 0
    worker_path = out / "source/scripts/local_model_worker.py"
    worker_path.parent.mkdir(parents=True)
    shutil.copyfile(ROOT / "scripts/local_model_worker.py", worker_path)
    client, commands = open_model(out, inputs["config"], out,
                                  image=args.image, runtime=args.runtime, gpu=args.gpu)
    results = []
    try:
        manifest["worker_command"] = commands["command"]
        if "helper_command" in commands:
            manifest["helper_worker_command"] = commands["helper_command"]
        _write(out / "manifest.json", manifest)
        budget = CallBudget(client, args.max_calls)
        for case in inputs["cases"]:
            client.context = {"fragment": case["name"]}
            start = len(client.calls)
            result = replay_case(case, budget, config=inputs["config"], actor_next=args.actor_next,
                                 entry=args.entry, candidate_diagnostic=args.candidate_diagnostic, arm=inputs["arm"])
            result["cost"] = summarize_calls(client.calls[start:])
            _write(out / f"{case['name']}.json", result)
            results.append(result)
            print(json.dumps({"fragment": case["name"], "status": result["status"],
                              "model_calls": result["cost"]["model_calls"]}), flush=True)
    finally:
        client.close()
        _write(out / "summary.json", {"status": "complete" if len(results) == len(inputs["cases"]) else "incomplete",
                                      "cases": [{"name": result["name"], "status": result["status"]}
                                                for result in results],
                                      "cost": summarize_calls(client.calls), "scope": manifest["scope"]})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
