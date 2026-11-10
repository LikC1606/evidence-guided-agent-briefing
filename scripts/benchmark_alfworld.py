#!/usr/bin/env python3
"""Compare the pinned ALFWorld ReAct host with optional EGAB collaboration.

The optional benchmark dependencies and public weights are supplied by an
existing pilot directory. Freeze creates a source snapshot; run that snapshot
in the pilot's local runtime. No model API or automatic download is used.
"""

from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import random
import re
import shutil
import statistics
import sys
import time

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.agent_model import ModelReply
from scripts.collaboration_agent import CollaborationConfig, EGAB


ROOT = Path(__file__).resolve().parents[1]
ARMS = ("react_baseline", "react_egab")
NOTICE_POSITIONS = {"notice_absent": "absent", "notice_front": "front", "notice_tail": "tail"}
NOTICE_PRIMARY = {"treatment": "notice_front", "control": "notice_tail"}
CHAT_HISTORY_HEADER = ("EGAB CHAT SO FAR (optional, unverified advice; the public transcript is "
                       "the evidence):\n")
SOURCE_FILES = (
    "scripts/__init__.py", "scripts/benchmark_alfworld.py", "scripts/agent.py",
    "scripts/agent_model.py", "scripts/agent_tools.py", "scripts/collaboration_agent.py",
    "scripts/operation_memory.py", "scripts/fire_memory_conditions.py",
    "scripts/collaboration_domain.py", "scripts/collaboration_information.py",
    "scripts/collaboration_evidence.py", "scripts/experience_memory.py",
    "scripts/collaboration_reply.py", "scripts/collaboration_legacy.py",
    "scripts/database_evidence.py", "scripts/database_assistance.py",
    "scripts/database_task_contract.py", "scripts/database_investigation.py",
)
CHAT_TAIL = """OPTIONAL COLLABORATION TOOL: EGAB can discuss this task and your public observations.
You remain responsible for choosing and executing household actions. Continue with exactly
one of: `think: <reasoning>`, one household command, or one line `ask_egab: <specific question>`.
A chat request spends one actor turn. EGAB sees this task, your chat messages and the actions
and observations you actually executed; it never executes actions and its advice is unverified.
Ask whenever the public history leaves progress unclear; you do not need to be stuck first.
Requests left in this episode: {requests}."""

# Revision 5 is revision 4 with one substring removed: the notice no longer
# names ``think:`` as one of the three sanctioned continuations. Placement,
# header, request accounting and every host budget are untouched.
CHAT_TAIL_PLAIN = """OPTIONAL COLLABORATION TOOL: EGAB can discuss this task and your public observations.
You remain responsible for choosing and executing household actions. Continue with exactly
one household command, or one line `ask_egab: <specific question>`.
A chat request spends one actor turn. EGAB sees this task, your chat messages and the actions
and observations you actually executed; it never executes actions and its advice is unverified.
Ask whenever the public history leaves progress unclear; you do not need to be stuck first.
Requests left in this episode: {requests}."""

# Revision 6 keeps revision 5's notice shape and states the two rules the run
# now enforces, so the actor is told the contract the host actually executes:
# advice arrives as one checked command, and a command the host would silently
# replace is refused instead of substituted.
CHAT_TAIL_GROUNDED = """OPTIONAL COLLABORATION TOOL: EGAB can discuss this task and your public observations.
You remain responsible for choosing and executing household actions. Continue with exactly
one household command, or one line `ask_egab: <specific question>`.
A chat request spends one actor turn. EGAB sees this task, your chat messages and the actions
and observations you actually executed; it never executes actions and its advice is unverified.
EGAB returns one exact household command, checked against the environment before you see it.
If the environment would silently replace one of your commands, it will not execute it and will
tell you instead, so you can choose again.
Requests left in this episode: {requests}."""
CHAT_TAILS = {4: CHAT_TAIL, 5: CHAT_TAIL_PLAIN, 6: CHAT_TAIL_GROUNDED}

HELP = """An optional assistant, EGAB, can help interpret observations or plan next steps.
When stuck or unsure, you may output: ask_egab: <specific question>.
If EGAB asks for context, gather observations, then use ask_egab: <your answer>.
Its advice is optional and never executes household actions. Requests left: {requests}.
Continue the household transcript below with one thought, action, or tool request.
"""
POST_HELP = """EGAB has replied. Use the public history and its advice to make progress now.
Output exactly one concrete environment command, or ask_egab with the observed answer it requested.
Do not output think:, restate a plan, or claim an unexecuted action is complete.
"""
POST_HELP_RETRY = """The previous response did not execute a command. Choose one command now from the
environment's available action format, or ask_egab with the observed answer to its context request.
Output only that command/request, without a thought or explanation.
"""
POST_HELP_REJECTED = """The last proposed command was rejected: it could not be resolved, it repeated an
action that just produced the same observation, or the host would silently change its meaning. It was not
executed. Choose a different exact command based on the public transcript and rejection details below.
"""
POST_HELP_LOCATION = """Commands that interact with an object or receptacle act at its location.
If your intended interaction refers to another location, first output go to <that location> as a separate
command, using a location from the public transcript. Repeating the same remote interaction will not
change the current location. Choose the navigation or interaction command yourself.
"""
AUTO_HELP_REMAINING_CALLS = 8
AUTO_HELP_THINK_STREAK = 4
AUTO_HELP_REPEAT_ACTIONS = 2
AUTO_HELP_RECENT_OUTPUTS = 4
AUTO_HELP_OUTPUT_MAX_CHARS = 600
POST_HELP_MAX_ACTOR_CALLS = 4
PUBLIC_DEMO_FAMILY_KEYS = {
    "pick_and_place": "put", "look_at_obj": "examine",
    "pick_clean_then_place": "clean", "pick_heat_then_place": "heat",
    "pick_cool_then_place": "cool", "pick_two_obj": "puttwo",
}
FEEDBACK_PROPOSAL_MAX_CHARS = 160
ACTOR_CONVERSATION_MAX_CHARS = 6000
# Revision 6 host-side command guard. Navigation proposals are exempt because
# fuzzy ``go to`` matching only picks a nearby receptacle and won episodes are
# full of them; placement proposals are exempt because the host's
# ``put_with_fallback`` legitimately emits navigation sub-steps under the same
# actor text. Everything else the host would replace is an interaction rewrite.
GUARD_EXEMPT_PREFIXES = ("go to ", "look around", "inventory", "help",
                         "put ", "move ", "drop ")
GUARD_MIN_ACTOR_CALLS_LEFT = 4
GUARD_MAX_REFUSALS = 3
GUARD_MAX_REPLY_ATTEMPTS = 2
REPLY_UNGATED_KINDS = ("question", "abstain")
GUARD_FEEDBACK_MAX_CHARS = 200
GUARD_NOTICE_PREFIX = "HOST COMMAND CHECK:"
COMMAND_VERBS = ("go to", "look", "inventory", "take", "move", "open", "close", "use",
                 "examine", "put", "clean", "heat", "cool", "toggle", "drop", "turn")


def actor_conversation(exchanges, reply_keys=("reply_id", "kind", "message")):
    """Project whole advice turns; always retain the latest turn and its question."""
    projected = []
    for exchange in exchanges:
        reply = exchange["reply"]
        visible = {key: deepcopy(reply[key]) for key in reply_keys if key in reply}
        for key in ("sources", "delivered_evidence"):
            if reply.get(key):
                visible[key] = deepcopy(reply[key])
        if reply.get("in_reply_to"):
            visible["in_reply_to"] = reply["in_reply_to"]
        if reply.get("progress") is not None:
            visible["progress"] = deepcopy(reply["progress"])
            visible["progress_note"] = "EGAB's model interpretation; verify against the public transcript."
        projected.append({"question": exchange["question"], "reply": visible})

    def render(indices):
        return json.dumps({"recent": [projected[i] for i in sorted(indices)],
                           "omitted_exchanges": len(projected) - len(indices)}, ensure_ascii=False)

    if not projected:
        return render(set())
    selected = {len(projected) - 1}
    # A response to a clarification still needs the question it answers.
    reply_to = projected[-1]["reply"].get("in_reply_to")
    if reply_to:
        for index in range(len(projected) - 2, -1, -1):
            if projected[index]["reply"]["reply_id"] == reply_to:
                selected.add(index)
                break
    # The latest turn and its clarification are indivisible even when larger
    # than the target. Extra historical turns must fit as complete JSON entries.
    for index in range(len(projected) - 2, -1, -1):
        if index in selected:
            continue
        candidate = selected | {index}
        if len(render(candidate)) > ACTOR_CONVERSATION_MAX_CHARS:
            break
        selected = candidate
    return render(selected)


def public_demonstrations(prompts, family):
    """Select the same two public ReAct examples, in the actor's exact order."""
    key = PUBLIC_DEMO_FAMILY_KEYS[family]
    return [{"id": f"react_{key}_{index}", "text": prompts[f"react_{key}_{index}"]}
            for index in (1, 0)]


def demonstration_manifest(examples):
    return [{"id": item["id"], "sha256": hashlib.sha256(item["text"].encode("utf-8")).hexdigest()}
            for item in examples]


def _example_markers(example_id):
    return f"[BEGIN PUBLIC EXAMPLE {example_id}]\n", f"\n[END PUBLIC EXAMPLE {example_id}]"


def command_feedback(exchange):
    """Only host command validation; selected commands are not execution evidence."""
    followup = exchange.get("followup")
    if followup is None:
        return None
    rejected = []
    for item in followup.get("rejected_outputs", [])[-POST_HELP_MAX_ACTOR_CALLS:]:
        entry = {"proposal": item["proposal"][:FEEDBACK_PROPOSAL_MAX_CHARS],
                 "reason": item["reason"]}
        if item.get("resolved_action") is not None:
            entry["resolved_action"] = item["resolved_action"][:FEEDBACK_PROPOSAL_MAX_CHARS]
        rejected.append(entry)
    selected = followup.get("selected_action")
    return {
        "source": "host_validation_feedback",
        "note": ("Host validation feedback, not an environment observation. Rejected proposals were "
                 "not executed. A selected command was returned to the host; only the public "
                 "action/observation history establishes what actually executed and happened."),
        "reply_id": exchange["reply"]["reply_id"],
        "outcome": followup["outcome"],
        "actor_calls": followup["actor_calls"],
        "selected_action": selected[:FEEDBACK_PROPOSAL_MAX_CHARS] if selected is not None else None,
        "rejected_outputs": rejected,
    }


class BenchmarkLimit(RuntimeError):
    pass


def digest(path):
    value = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def write_new(path, value):
    with Path(path).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, allow_nan=False, indent=2)
        stream.write("\n")


def stagnation_trigger_text(revision):
    """Revision 6 fires on the K=2 loop every time it recurs, not once."""
    if revision >= 6:
        return (f"every time {AUTO_HELP_REPEAT_ACTIONS} identical (action, observation) public steps "
                f"occur, or once per episode after {AUTO_HELP_THINK_STREAK} consecutive thought-only "
                "actor turns; bounded only by the request ceiling")
    return (f"at most once per episode: {AUTO_HELP_THINK_STREAK} consecutive thought-only actor turns, "
            f"or {AUTO_HELP_REPEAT_ACTIONS} identical (action, observation) public steps")


def intervention_text(revision):
    """The frozen plan's own description of what revision N actually changes."""
    common = ("Only react_egab receives the optional ask_egab chat interface. Original host actions, "
              "normalization, fallbacks, terminal scoring and actor weights are shared. ")
    if revision >= 6:
        return (common
                + "A reply reaches the actor only if it carries a command the host would execute "
                  "exactly as written; prose, or a command the host would rewrite, is not delivered, "
                  "and one bounded re-ask follows a failed delivery. A command the host would replace "
                  "with a different interaction is refused back to the actor instead of substituted "
                  "while at least " + str(GUARD_MIN_ACTOR_CALLS_LEFT) + " actor calls remain. The "
                  "stagnation check-in fires on every recurrence of the K=2 loop; the "
                  "low-actor-budget check-in fires at most once per episode. Voluntary chat is "
                  "unbounded up to the shared actor-call and request ceilings. There is no forced "
                  "action after a reply.")
    return (common
            + "At most one stagnation check-in and one low-actor-budget check-in per episode; "
              "voluntary chat is unbounded up to the shared actor-call and request ceilings. "
              "There is no forced or retried action after a reply.")


def freeze(pilot_root, out, task_ids=None, revision=4, hard_request_ceiling=False, pool=None,
           notice_position_study=False):
    if revision not in CHAT_TAILS:
        raise ValueError(f"Unknown collaboration interface revision: {revision}")
    if notice_position_study and (revision != 5 or hard_request_ceiling):
        raise ValueError("Notice-position study requires revision 5 and no hard request ceiling")
    pilot_root = pilot_root.resolve(strict=True)
    previous = json.loads((pilot_root / "pilot-plan.json").read_text())
    if previous["split"] != "valid_seen" or previous["max_decisions"] != 29:
        raise ValueError("Expected the existing 12-task development pilot")
    tasks = previous["tasks"]
    if pool is not None:
        # A wider frozen pool is only allowed to extend the pilot: every pilot
        # task keeps its ID and its file hash, and the pool is a superset.
        pool = Path(pool).resolve(strict=True)
        wider = json.loads(pool.read_text())
        if wider["split"] != previous["split"] or wider["train_eval"] != previous["train_eval"]:
            raise ValueError("Pool split differs from the pilot")
        if wider["selection"].find("no outcome filtering") < 0:
            raise ValueError("Pool selection rule is not recorded as outcome-blind")
        by_file = {task["gamefile"]: task for task in wider["tasks"]}
        for task in previous["tasks"]:
            # Every field the pilot froze must survive verbatim. A pool may add
            # its own annotations (the builder records which tasks came from the
            # pilot), but it may not restate one of those fields differently.
            carried = by_file.get(task["gamefile"])
            if carried is None or any(carried.get(key) != value for key, value in task.items()):
                raise ValueError(f"Pool changed a pilot task: {task['id']}")
        if len(by_file) != len(wider["tasks"]):
            raise ValueError("Pool has duplicate game files")
        tasks = wider["tasks"]
    out.mkdir(parents=True, exist_ok=False)
    source_hashes = {}
    for name in SOURCE_FILES:
        target = out / "source" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
        source_hashes[name] = digest(target)
    inputs = ("pilot-plan.json", "run_pilot.py", "upstream-base-config.yaml",
              "sag-upstream/SAG_alfworld.py", "sag-upstream/prompots/alfworld_3prompts_1.json",
              "hf-pinned-tree.json", "model-path.txt")
    if task_ids:
        selected = set(task_ids)
        known = {task["id"] for task in tasks}
        unknown = selected - known
        if unknown:
            raise ValueError(f"Unknown task IDs: {sorted(unknown)}")
        if len(selected) != len(task_ids):
            raise ValueError("Task IDs must be unique")
        tasks = [task for task in tasks if task["id"] in selected]
        if not tasks:
            raise ValueError("At least one task is required")
    prompts = json.loads((pilot_root / "sag-upstream/prompots/alfworld_3prompts_1.json").read_text())
    plan = {
        "schema": "egab.alfworld.collaboration.v1", "arms": list(ARMS),
        "collaboration_interface_revision": revision,
        "campaign": out.name,
        "paper": previous["paper"], "upstream_commit": previous["upstream_commit"],
        "model": previous["model"], "model_revision": previous["model_revision"],
        "pilot_root": str(pilot_root), "input_hashes": {name: digest(pilot_root / name) for name in inputs},
        "source_hashes": source_hashes, "split": previous["split"],
        "train_eval": previous["train_eval"], "tasks": tasks,
        "seed": 20261022, "repeats": 1, "native_step_limit": 50,
        "max_actor_calls": 29, "max_generation_calls_per_episode": 45,
        "max_generated_tokens": 4500, "actor_max_new_tokens": 100,
        "egab_max_new_tokens": 256, "egab_max_model_calls": 8,
        "egab_max_delivery_chars": 12000,
        "egab_max_steps_per_ask": 2, "egab_max_requests": 4,
        "wall_seconds_per_episode": 900, "egab_timeout_per_ask": 60,
        "scope": ("Diagnostic smoke comparison on a selected subset of previously exposed tasks; not an efficacy estimate"
                  if task_ids else
                  "Paired development comparison on " + str(len(tasks)) + " previously exposed tasks from the wider frozen pool; one greedy pass, frozen before this run; no unseen-test claim"
                  if pool is not None else
                  "Paired development comparison on previously exposed tasks; one greedy pass, frozen before this run; no unseen-test claim"),
        "pool": None if pool is None else {"path": str(pool), "sha256": digest(pool),
                                           "tasks": len(wider["tasks"])},
        "information": "Both models receive the same two original public ReAct demonstrations for the task family, in _1 then _0 order. They are examples from other episodes, not evidence about this episode. EGAB receives the task, explicit chat messages, public executed actions/observations and actor-call counts. Observations are passive information, not proof that an information request was satisfied. No reward, won, game files, oracle, other episodes beyond the two public demos, memory bank, or environment tools.",
        "public_demonstrations": {
            task["id"]: demonstration_manifest(public_demonstrations(prompts, task["family"]))
            for task in tasks
        },
        "budget": "All actor calls including asking/reconsideration, EGAB generations, generated tokens and elapsed time share the episode limits. Equal ceilings do not imply equal actual spending.",
        "intervention": intervention_text(revision),
        "interface_format": "explicit-chat-v3: the common session chat tool handles every request. The native transcript is unchanged up to its continuation marker; a short optional-tool notice, plus the bounded projection of earlier chat turns once any exist, is appended immediately before that marker, so the two think:/action demonstrations no longer precede it. Replies retain only message, sources, delivered_evidence and optional progress; ordinary actions and thoughts follow the unchanged host execution path. Public observations are recorded passively and continuing a discussion needs another explicit chat with no response IDs.",
        "egab_auto_triggers": {
            "stagnation": stagnation_trigger_text(revision),
            "low_actor_budget": f"at most once per episode: on the final {AUTO_HELP_REMAINING_CALLS} actor calls",
        },
        "egab_instruction_placement": "appended immediately before the trailing continuation marker of the native transcript, never prepended",
        "egab_notice_text": CHAT_TAILS[revision].replace("{requests}", "<requests>"),
        "egab_hard_request_ceiling": hard_request_ceiling,
        "egab_post_reply_action_required": revision >= 6,
        "egab_host_validation_feedback": False,
        "egab_reply_command_gate": revision >= 6,
        "egab_reply_command_gate_max_attempts": GUARD_MAX_REPLY_ATTEMPTS,
        "egab_reply_command_gate_ungated_kinds": list(REPLY_UNGATED_KINDS),
        "egab_command_identity_guard": revision >= 6,
        "egab_command_identity_guard_min_actor_calls_left": GUARD_MIN_ACTOR_CALLS_LEFT,
        "egab_command_identity_guard_max_refusals": GUARD_MAX_REFUSALS,
        "egab_command_identity_guard_exempt_prefixes": list(GUARD_EXEMPT_PREFIXES),
        "egab_evidence_pack": revision >= 6,
        "egab_loop_trigger": f"every K={AUTO_HELP_REPEAT_ACTIONS} identical (action, observation) public step, bounded by the request ceiling (revision 6)" if revision >= 6 else "at most once per episode",
        "online_sft": False, "online_demo_updates": False,
    }
    rng = random.Random(plan["seed"])
    if notice_position_study:
        plan.update(
            notice_position_study=True, arms=list(NOTICE_POSITIONS),
            notice_positions=dict(NOTICE_POSITIONS), primary_contrast=dict(NOTICE_PRIMARY),
            egab_chat_placement="before_native_transcript", schedule_blocking="task",
            scope=(f"Controlled notice-position comparison on {len(tasks)} tasks selected from frozen "
                   "inputs; task selection and exposure follow those inputs; one greedy pass per arm."),
            task_selection=(wider["selection"] if pool is not None else
                            previous.get("selection", "Tasks recorded in the frozen pilot plan")),
            intervention=("All three arms use the same revision-5 ChatActor controller, optional chat "
                          "tool, automatic check-ins, request policy and budgets. Only the optional-tool "
                          "notice is absent, before the native transcript, or at its continuation point."),
            interface_format=("NoticePositionActor inherits revision-5 ChatActor behavior. In every arm "
                              "the same bounded chat projection precedes the native transcript once an "
                              "exchange exists; its position does not move with the notice. This common "
                              "chat placement differs from the legacy revision-5 tail layout."),
            egab_instruction_placement="Controlled by notice_positions; chat stays before_native_transcript",
        )
        ordered_tasks = list(tasks)
        rng.shuffle(ordered_tasks)
        schedule = []
        for task in ordered_tasks:
            arms = list(plan["arms"])
            rng.shuffle(arms)
            schedule.extend({"task": task["id"], "arm": arm} for arm in arms)
    else:
        schedule = [{"task": task["id"], "arm": arm} for task in plan["tasks"] for arm in ARMS]
        rng.shuffle(schedule)
    plan["schedule"] = schedule
    write_new(out / "plan.json", plan)
    return plan


def validate_notice_position_plan(plan):
    """Reject a controlled campaign that changes anything outside its declared contrast."""
    if not plan.get("notice_position_study"):
        return
    assert plan["collaboration_interface_revision"] == 5
    assert plan["egab_hard_request_ceiling"] is False
    assert plan["arms"] == list(NOTICE_POSITIONS)
    assert plan["notice_positions"] == NOTICE_POSITIONS
    assert plan["primary_contrast"] == NOTICE_PRIMARY
    assert plan["egab_chat_placement"] == "before_native_transcript"
    assert plan["egab_notice_text"] == CHAT_TAIL_PLAIN.replace("{requests}", "<requests>")
    assert plan["schedule_blocking"] == "task"
    tasks = {task["id"] for task in plan["tasks"]}
    assert len(tasks) == len(plan["tasks"])
    expected = {(task, arm) for task in tasks for arm in plan["arms"]}
    scheduled = [(item["task"], item["arm"]) for item in plan["schedule"]]
    assert len(scheduled) == len(expected) and set(scheduled) == expected
    for index in range(0, len(scheduled), len(plan["arms"])):
        block = scheduled[index:index + len(plan["arms"])]
        assert len({task for task, _ in block}) == 1
        assert {arm for _, arm in block} == set(plan["arms"])


def verify_inputs(plan):
    validate_notice_position_plan(plan)
    pilot = Path(plan["pilot_root"])
    for name, expected in plan["source_hashes"].items():
        if digest(ROOT / name) != expected:
            raise ValueError(f"Source snapshot changed: {name}")
    for name, expected in plan["input_hashes"].items():
        if digest(pilot / name) != expected:
            raise ValueError(f"Pilot input changed: {name}")
    for task in plan["tasks"]:
        if digest(pilot / "data" / task["gamefile"]) != task["sha256"]:
            raise ValueError(f"Game changed: {task['id']}")
    if plan.get("pool") and digest(plan["pool"]["path"]) != plan["pool"]["sha256"]:
        raise ValueError("Frozen task pool changed after the freeze")
    spec = importlib.util.spec_from_file_location("egab_frozen_alfworld_host", pilot / "run_pilot.py")
    host = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(host)
    return host


class SharedGeneration:
    """One ledger and hard call/token ceilings for both cooperating models."""

    def __init__(self, model, tokenizer, plan, stopping):
        self.model, self.tokenizer, self.plan, self.stopping = model, tokenizer, plan, stopping
        self.calls = []
        self.started = time.monotonic()
        self.deadline = self.started + plan["wall_seconds_per_episode"]
        self.limit_reason = None

    def check(self):
        if time.monotonic() >= self.deadline:
            self.stop("episode wall-time budget reached")

    def stop(self, reason):
        self.limit_reason = reason
        raise BenchmarkLimit(reason)

    def __call__(self, prompt, *, role="actor", stop=None, max_new_tokens=100, timeout=None):
        self.check()
        if len(self.calls) >= self.plan["max_generation_calls_per_episode"]:
            self.stop("shared model-call cap reached")
        if role == "actor" and sum(call["role"] == "actor" for call in self.calls) >= self.plan["max_actor_calls"]:
            self.stop("actor model-call cap reached")
        remaining = self.plan["max_generated_tokens"] - sum(call["generated_tokens"] for call in self.calls)
        if remaining <= 0:
            self.stop("shared generated-token cap reached")
        cap = min(max_new_tokens, remaining)
        inputs = self.tokenizer(prompt, return_tensors="pt").to(self.model.device)
        length = int(inputs["input_ids"].shape[1])
        if length + cap > self.model.config.max_position_embeddings:
            self.stop("model context capacity reached")
        started = time.monotonic()
        record = {"role": role, "prompt": prompt, "prompt_tokens": length,
                  "generated_tokens": 0, "max_new_tokens": cap, "status": "started",
                  "elapsed_start_s": started - self.started}
        self.calls.append(record)  # A failed inference attempt still spends a call.
        try:
            import torch

            with torch.inference_mode():
                output = self.model.generate(
                    **inputs, max_new_tokens=cap, do_sample=False,
                    pad_token_id=self.tokenizer.eos_token_id,
                    stopping_criteria=self.stopping(self.tokenizer, length, stop),
                    max_time=max(0.001, min(self.deadline - time.monotonic(), timeout or math.inf)))
            tokens = output[0, length:]
            text = self.tokenizer.decode(tokens, skip_special_tokens=True)
            record.update(status="completed", generated_tokens=len(tokens), raw_response=text)
        except BaseException as error:
            record.update(status="error", error_type=type(error).__name__, usage_complete=False)
            raise
        finally:
            record["seconds"] = time.monotonic() - started
        self.check()
        for delimiter in stop or []:
            text = text.split(delimiter, 1)[0]
        return text.strip()


class SupportModel:
    def __init__(self, generation, reference_examples=None):
        self.generation = generation
        self.model = generation.plan["model"]
        self.reference_examples = deepcopy(reference_examples or [])

    def generate(self, messages, *, timeout):
        model_messages = deepcopy(messages)
        if self.reference_examples:
            reference = ("Public ReAct demonstrations from other episodes. These are examples, "
                         "not observations or evidence about the current episode. Do not infer "
                         "current object locations or state from them.\n")
            for item in self.reference_examples:
                begin, end = _example_markers(item["id"])
                reference += "\n" + begin + item["text"] + end + "\n"
            insert_at = 1 if model_messages and model_messages[0].get("role") == "system" else 0
            model_messages.insert(insert_at, {"role": "user", "content": reference})
        prompt = self.generation.tokenizer.apply_chat_template(
            model_messages, tokenize=False, add_generation_prompt=True)
        before = len(self.generation.calls)
        text = self.generation(prompt, role="egab", stop=[],
                               max_new_tokens=self.generation.plan["egab_max_new_tokens"], timeout=timeout)
        call = self.generation.calls[before]
        return ModelReply(text, usage={"prompt_tokens": call["prompt_tokens"],
                                     "completion_tokens": call["generated_tokens"],
                                     "total_tokens": call["prompt_tokens"] + call["generated_tokens"]}, model=self.model)


def resolve_host_action(candidate, valid_actions, canonicalize):
    """Preview SAG's two canonicalization attempts in their original order."""
    resolved = canonicalize(candidate, valid_actions)
    if resolved is None:
        text = re.sub(r"^[Aa]ction:\s*", "", candidate).strip()
        resolved = canonicalize(text, valid_actions)
    return resolved


def same_requested_action(candidate, resolved):
    """Reject fuzzy normalization that changes the main agent's chosen action.

    Only presentation differences are safe to accept without another decision.
    Object, destination, and verb changes must be shown to the main agent.
    """
    proposed = re.sub(r"^[Aa]ction:\s*", "", candidate).strip()
    clean = lambda value: " ".join(value.lower().split())
    return clean(proposed) == clean(resolved)


def _with_tail_instruction(prompt, instruction):
    """Put the newest instruction at the actual continuation point."""
    body = prompt.rstrip()
    marker = body[-1:] if body.endswith(">") else ""
    if marker:
        body = body[:-1].rstrip()
    return body + "\n" + instruction.strip() + ("\n>" if marker else "")


def repeated_public_action(history):
    """The public action that just reproduced the same observation, if any."""
    recent = [item for item in history if item.get("kind") == "main_observation"][-AUTO_HELP_REPEAT_ACTIONS:]
    if (len(recent) == AUTO_HELP_REPEAT_ACTIONS
            and len({json.dumps((item.get("action"), item.get("observation")), sort_keys=True)
                     for item in recent}) == 1):
        return recent[-1].get("action")
    return None


def command_text(value):
    """The actor text with only the ``action:`` presentation prefix removed."""
    return " ".join(re.sub(r"^[Aa]ction:\s*", "", str(value or "")).split())


def guard_exempt(proposal):
    """Navigation and placement proposals keep the host's own normalization."""
    return command_text(proposal).lower().startswith(GUARD_EXEMPT_PREFIXES)


GOAL_STOPWORDS = frozenset((
    "your", "task", "is", "to", "a", "an", "the", "put", "in", "on", "at", "into", "onto", "of",
    "some", "and", "then", "take", "from", "with", "look", "under", "use", "examine", "get",
    "cool", "hot", "clean", "two", "both", "it", "them", "that", "till", "while", "light",
    "turn", "off", "on", "place", "inside", "there", "here", "find", "pick",
))
OBJECT_MENTION = re.compile(r"\b([a-z]+(?: [a-z]+)?) (\d+)\b")
ARRIVAL = re.compile(r"you arrive at ([a-z]+ \d+)", re.I)


def goal_object(stated_task, observations):
    """The task's target noun, resolved only against words the actor has seen.

    Nothing here reads game files or hidden state: the candidate set is the task
    sentence's own words, and a candidate is kept only if it already appears in
    a public observation.
    """
    seen = " ".join(observations).lower()
    for word in re.findall(r"[a-z]+", str(stated_task or "").lower()):
        if word in GOAL_STOPWORDS or len(word) < 3:
            continue
        if re.search(rf"\b{re.escape(word)} \d+\b", seen):
            return word
    return None


def public_evidence_pack(stated_task, history, repeated):
    """A compact location index built only from the public action/observation log.

    This is what the frozen campaigns never gave the helper: the task sentence,
    what the actor is carrying now, where the goal object was last seen and at
    which public step, where the actor is now, the last few steps, and the exact
    command that just repeated. Every field is a projection of text the actor
    already saw; none of it is hidden state or success information.
    """
    observations = [str(item.get("observation") or "") for item in history
                    if item.get("kind") == "main_observation"]
    steps = [item for item in history if item.get("kind") == "main_observation"]
    goal = goal_object(stated_task, observations)
    carrying = None
    for text in reversed(observations):
        if re.search(r"you (?:are carrying|pick up|put .* (?:in|on) )", text, re.I):
            carrying = text
            break
    location = None
    for text in reversed(observations):
        match = ARRIVAL.search(text)
        if match:
            location = match.group(1).lower()
            break
    last_seen = None
    if goal is not None:
        for index, item in enumerate(steps, 1):
            text = str(item.get("observation") or "")
            match = re.search(rf"\b{re.escape(goal)} (\d+)\b", text)
            if match:
                last_seen = {"object": f"{goal} {match.group(1)}", "public_step": index,
                             "action_that_revealed_it": item.get("action")}
    pack = {
        "task": " ".join(str(stated_task or "").split())[-400:],
        "goal_object": goal,
        "last_seen_goal_object": last_seen,
        "current_location": location,
        "latest_inventory_related_observation": carrying,
        "repeated_action": repeated,
        "recent_public_steps": [{"step": len(steps) - len(steps[-3:]) + offset + 1,
                                 "action": item.get("action"),
                                 "observation": " ".join(str(item.get("observation") or "").split())[:240]}
                                for offset, item in enumerate(steps[-3:])],
        "public_step_count": len(steps),
    }
    return pack


REPLY_COMMAND = re.compile(
    r"(?:^|[\n.;]|\bthen\b|\bnext\b|\bnow\b|\band\b)\s*(?:action:\s*)?"
    r"(?P<command>(?:inventory|look)(?=[ \t]*(?:$|[\n.;]))|(?:"
    + "|".join(re.escape(verb) for verb in COMMAND_VERBS)
    + r")\s+[^\n.;]{2,80})", re.I)


def reply_commands(message):
    """Candidate command phrases inside an advice message, in order."""
    found = []
    for match in REPLY_COMMAND.finditer(str(message or "")):
        text = command_text(match.group("command"))
        if text and text.lower() not in {item.lower() for item in found}:
            found.append(text)
    return found


class ChatActor:
    """Explicit household chat with its optional-tool notice at the continuation point.

    The native transcript stays byte-identical up to the trailing prompt marker;
    the notice is appended immediately before the generation point instead of
    leading the prompt, so the two ``think:`` demonstrations cannot outrank it.
    Bounded automatic check-ins keep one route into collaboration that does not
    depend on the actor choosing to be stuck first.
    """

    def __init__(self, generation, session, max_actor_calls=29, max_requests=None, revision=4,
                 hard_request_ceiling=False):
        self.generation, self.session = generation, session
        self.max_actor_calls = max_actor_calls
        # Without the hard ceiling an actor that keeps emitting ``ask_egab:``
        # after its request allowance is spent keeps spending actor turns on
        # refusals. That is what revision 5 did (293 attempts, 48 deliveries).
        # A campaign that declares the hard ceiling ends the episode instead.
        self.hard_request_ceiling = hard_request_ceiling
        # Revision 5 keeps every revision-4 behaviour and changes only the
        # wording of the tail notice.
        self.notice = CHAT_TAILS.get(revision, CHAT_TAIL)
        # An explicit request ceiling is what enables automatic check-ins; the
        # frozen revision 2/3 campaigns constructed this class without one.
        self.max_requests = max_requests
        self.tool = session.as_tool()
        self.exchanges = []
        self.consecutive_thinks = 0
        self.auto_stagnation_used = False
        self.auto_budget_used = False

    def _actor_calls(self):
        return sum(call["role"] == "actor" for call in self.generation.calls)

    def _requests_left(self):
        if self.max_requests is None:
            return None
        return max(0, self.max_requests - len(self.exchanges))

    def _stagnation_reason(self):
        if self.consecutive_thinks >= AUTO_HELP_THINK_STREAK:
            return "The main agent has produced consecutive thought-only turns without an environment action."
        if repeated_public_action(self.session.history) is not None:
            return "The same public environment action produced the same observation repeatedly."
        return None

    def _consult(self, question, trigger):
        used = self._actor_calls()
        context = {"actor_calls_used": used, "actor_calls_remaining": max(0, self.max_actor_calls - used)}
        if trigger != "voluntary":
            context["automatic_trigger"] = trigger
        before = len(self.generation.calls)
        reply = self.tool.execute({"question": question, "context": context})
        self.exchanges.append({"question": question, "trigger": trigger,
                               "context": context, "reply": reply})
        if getattr(self.generation, "limit_reason", None):
            raise BenchmarkLimit(self.generation.limit_reason)
        if any(call["status"] == "error" for call in self.generation.calls[before:]):
            raise RuntimeError("EGAB model inference failed; inspect the shared call ledger")

    def _auto_request(self):
        """At most one stagnation and one low-budget check-in per episode.

        Automatic consult is available only when the caller declares an explicit
        request ceiling; earlier revisions (2 and 3) keep their frozen chat-only
        semantics through the same class.
        """
        if self.max_requests is None or self._requests_left() == 0:
            return
        reason = None
        stagnation = self._stagnation_reason()
        if stagnation is not None and not self.auto_stagnation_used:
            reason, detail = "stagnation", stagnation
            self.auto_stagnation_used = True
        elif (self._actor_calls() >= max(0, self.max_actor_calls - AUTO_HELP_REMAINING_CALLS)
              and not self.auto_budget_used):
            reason = "low_actor_budget"
            detail = "Only the final actor calls remain; avoid further plan-only turns and repeated search."
            self.auto_budget_used = True
        if reason is None:
            return
        question = ("Automatic collaboration check-in. " + detail +
                    " Review only the task and public action/observation history available to you. "
                    "Recommend one concrete next action or the shortest viable recovery plan; "
                    "state uncertainty instead of guessing hidden state.")
        self._consult(question, reason)

    def _actor_prompt(self, prompt):
        remaining = self._requests_left()
        instruction = self.notice.format(requests="unlimited" if remaining is None else remaining)
        if self.exchanges:
            instruction = ("EGAB CHAT SO FAR (optional, unverified advice; the public transcript is "
                           "the evidence):\n"
                           + actor_conversation(self.exchanges, ("reply_id", "status", "message"))
                           + "\n" + instruction)
        return _with_tail_instruction(prompt, instruction)

    def complete(self, prompt, stop=None, max_new_tokens=100):
        while True:
            if self._actor_calls() >= self.max_actor_calls:
                raise BenchmarkLimit("actor_call_limit")
            self._auto_request()
            output = self.generation(self._actor_prompt(prompt), stop=stop,
                                     max_new_tokens=max_new_tokens, role="actor")
            match = re.match(r"^(?:action:\s*)?ask_egab:\s*(.+)$", output, re.I | re.S)
            thought = bool(re.match(r"\s*think:", output, re.I))
            self.consecutive_thinks = self.consecutive_thinks + 1 if thought else 0
            if not match:
                return output
            self.consecutive_thinks = 0
            if self.hard_request_ceiling and self._requests_left() == 0:
                # The allowance is spent, so the next ask could only be refused.
                # Ending the episode here is what a bounded harness should do;
                # the unbounded variant is what revision 5 measured.
                raise BenchmarkLimit("request_ceiling_reached")
            self._consult(match.group(1).strip(), "voluntary")


def notice_position_prompt(native_prompt, exchanges, position, requests_left):
    """Move only the notice; chat always precedes the unchanged native transcript."""
    if not native_prompt.endswith("\n>"):
        raise ValueError("Controlled notice study requires the native '\\n>' continuation marker")
    notice = CHAT_TAIL_PLAIN.format(requests=requests_left)
    if position == "front":
        prompt = notice + "\n" + native_prompt
    elif position == "tail":
        prompt = native_prompt[:-1] + notice + "\n>"
    elif position == "absent":
        prompt = native_prompt
    else:
        raise ValueError(f"Unknown notice position: {position}")
    if exchanges:
        prompt = (CHAT_HISTORY_HEADER
                  + actor_conversation(exchanges, ("reply_id", "status", "message"))
                  + "\n\n" + prompt)
    return prompt


class NoticePositionActor(ChatActor):
    """The controlled study keeps all revision-5 decisions and only varies notice position."""

    def __init__(self, generation, session, notice_position, max_actor_calls=29, max_requests=4):
        if notice_position not in NOTICE_POSITIONS.values():
            raise ValueError(f"Unknown notice position: {notice_position}")
        super().__init__(generation, session, max_actor_calls=max_actor_calls,
                         max_requests=max_requests, revision=5, hard_request_ceiling=False)
        self.notice_position = notice_position
        self.prompt_records = []

    def _actor_prompt(self, prompt):
        remaining = self._requests_left()
        self.prompt_records.append({"native_prompt": prompt, "exchange_count": len(self.exchanges),
                                    "requests_left": remaining,
                                    "public_steps_before": sum(item.get("kind") == "main_observation"
                                                               for item in self.session.history)})
        return notice_position_prompt(prompt, self.exchanges, self.notice_position, remaining)

    def complete(self, prompt, stop=None, max_new_tokens=100):
        try:
            return super().complete(prompt, stop=stop, max_new_tokens=max_new_tokens)
        finally:
            # SharedGeneration can reject a call before inference (e.g. token
            # budget exhausted). Audit only prompts that reached its ledger.
            self.prompt_records[:] = self.prompt_records[:self._actor_calls()]


REPLY_GATE_REASK = ("The previous answer contained no household command the environment can execute "
                    "as written. Reply with exactly one household command line and nothing else. "
                    "Name a location or object that appears in the public observations.")
GATE_REASONS = {
    "no_command": "its answer named no executable household command.",
    "no_resolvable_command": "none of its commands can be executed here as written.",
    "reply_not_delivered": "the request was refused by the session budget.",
}


class GroundedActor:
    """Revision 6: advice reaches the actor as a command the host will really run.

    The frozen revisions let two mismatches through. EGAB answered in prose the
    actor could not execute (0 of 17 ``suggestion`` replies in the nine frozen
    campaigns contained an extractable command), and the host's canonicalizer
    silently turned a refused interaction into a different interaction (99 such
    steps across the baseline's own 18 losses, and none in any won episode).
    Revision 6 closes both: a reply is delivered only with a resolvable command,
    and a command the host would rewrite is handed back to the actor instead of
    substituted. Loop check-ins fire on every K=2 recurrence rather than once,
    and every request carries an evidence pack projected from the public log.
    """

    def __init__(self, generation, session, max_actor_calls=29, max_requests=None,
                 resolve_action=None, hard_request_ceiling=False):
        self.generation, self.session = generation, session
        self.max_actor_calls = max_actor_calls
        self.max_requests = max_requests
        self.resolve_action = resolve_action
        self.hard_request_ceiling = hard_request_ceiling
        self.notice = CHAT_TAIL_GROUNDED
        self.exchanges = []
        self.consecutive_thinks = 0
        self.auto_think_used = False
        self.auto_budget_used = False
        self.last_loop_step = None
        self.refusals = 0
        self.action_due = False
        self.blocked_action = None
        self.pending_followup = None

    def _actor_calls(self):
        return sum(call["role"] == "actor" for call in self.generation.calls)

    def _requests_left(self):
        if self.max_requests is None:
            return None
        return max(0, self.max_requests - len(self.exchanges))

    def _public_steps(self):
        return [item for item in self.session.history if item.get("kind") == "main_observation"]

    def _repeated_action(self):
        return repeated_public_action(self.session.history)

    def _pack(self):
        return public_evidence_pack(self.session.task, self.session.history, self._repeated_action())

    def _gate(self, reply):
        """The message the actor may see, and a receipt of what the gate did.

        ``question`` and ``abstain`` replies would be delivered unchanged: they
        ask for information rather than propose an action. The live non-legacy
        reply contract always reports kind ``information``, so in a real chat
        run this branch cannot match and every ``ok`` reply is gated. It is kept
        because the gate must not depend on that staying true. Everything else
        must yield a command the host would execute exactly as written.
        """
        record = {"kind": reply.kind, "outcome": "reply_not_delivered"}
        if reply.status != "ok":
            return None, record
        # The receipt written to disk drops ``kind`` (``public_reply`` projects
        # four keys), so the gated kind is recorded here and only here.
        if str(reply.kind) in REPLY_UNGATED_KINDS:
            return reply.message, {"kind": reply.kind, "outcome": "ungated_kind"}
        candidates = reply_commands(reply.message)
        record = {"kind": reply.kind, "outcome": "no_command", "candidates": candidates[:4]}
        checked = []
        for command in candidates[:4]:
            resolved = self.resolve_action(command) if self.resolve_action else command
            checked.append({"command": command[:GUARD_FEEDBACK_MAX_CHARS],
                            "resolved": (resolved or "")[:GUARD_FEEDBACK_MAX_CHARS] or None})
            if resolved and same_requested_action(command, resolved):
                record.update(outcome="delivered", command=command[:GUARD_FEEDBACK_MAX_CHARS],
                              checked=checked)
                return command, record
        record.update(outcome="no_resolvable_command" if checked else "no_command",
                      checked=checked)
        return None, record

    def _call(self, question, trigger):
        context = {"actor_calls_used": self._actor_calls(),
                   "actor_calls_remaining": max(0, self.max_actor_calls - self._actor_calls()),
                   "public_evidence_pack": self._pack()}
        if trigger != "voluntary":
            context["automatic_trigger"] = trigger
        before = len(self.generation.calls)
        reply = self.session.chat(question, context=context)
        record = reply.to_dict()
        delivered, gate = self._gate(reply)
        record["message"] = (delivered if delivered is not None else
                             "Not delivered to the actor: " + GATE_REASONS[gate["outcome"]])
        exchange = {"question": question, "trigger": trigger, "context": context,
                    "reply": record, "advice_gate": gate}
        self.exchanges.append(exchange)
        if getattr(self.generation, "limit_reason", None):
            raise BenchmarkLimit(self.generation.limit_reason)
        if any(call["status"] == "error" for call in self.generation.calls[before:]):
            raise RuntimeError("EGAB model inference failed; inspect the shared call ledger")
        return exchange

    def _consult(self, question, trigger):
        """One request; a prose answer gets one bounded re-ask, then no delivery."""
        exchange = self._call(question, trigger)
        if (exchange["advice_gate"]["outcome"] in ("no_command", "no_resolvable_command")
                and self._requests_left() > 1):
            exchange["superseded_by_reask"] = True
            exchange = self._call(REPLY_GATE_REASK, "reply_gate_reask")
            if exchange["advice_gate"]["outcome"] in ("no_command", "no_resolvable_command"):
                exchange["advice_gate"]["outcome"] = "refused_after_reask"
                exchange["reply"]["message"] = ("Not delivered to the actor: "
                                                + GATE_REASONS["no_resolvable_command"])
        self.action_due = True
        self.blocked_action = self._repeated_action()
        self.pending_followup = {"exchange_index": len(self.exchanges) - 1,
                                 "actor_calls_before_followup": self._actor_calls(),
                                 "rejected_outputs": [], "selected_action": None}

    def _auto_request(self):
        if self.max_requests is None or self._requests_left() == 0 or self.action_due:
            return
        repeated = self._repeated_action()
        step = len(self._public_steps())
        if repeated is not None and step != self.last_loop_step:
            # Revision 6 fixes the loop the actor is actually in: the K=2 check
            # fires again on every later recurrence, up to the request ceiling.
            self.last_loop_step = step
            self._consult(
                "Automatic collaboration check-in. The command " + json.dumps(repeated) +
                " just produced the same observation again at public step " + str(step) +
                ". The evidence pack lists the goal object's last seen location and step, what "
                "you are carrying, and where you are now. Recommend one command that makes "
                "progress from the public record; state uncertainty instead of guessing hidden state.",
                "stagnation")
            return
        if self.consecutive_thinks >= AUTO_HELP_THINK_STREAK and not self.auto_think_used:
            self.auto_think_used = True
            self._consult(
                "Automatic collaboration check-in. The main agent has produced consecutive "
                "thought-only turns without an environment action. Recommend one concrete command "
                "from the public record; state uncertainty instead of guessing hidden state.",
                "stagnation")
            return
        if (self._actor_calls() >= max(0, self.max_actor_calls - AUTO_HELP_REMAINING_CALLS)
                and not self.auto_budget_used):
            self.auto_budget_used = True
            self._consult(
                "Automatic collaboration check-in. Only the final actor calls remain; avoid further "
                "plan-only turns and repeated search. Recommend one concrete command from the public "
                "record; state uncertainty instead of guessing hidden state.",
                "low_actor_budget")

    def _actor_prompt(self, prompt):
        remaining = self._requests_left()
        instruction = self.notice.format(requests="unlimited" if remaining is None else remaining)
        if self.exchanges:
            instruction = ("EGAB CHAT SO FAR (optional, unverified advice; the public transcript is "
                           "the evidence):\n"
                           + actor_conversation(self.exchanges,
                                                ("reply_id", "status", "kind", "message"))
                           + "\n" + instruction)
        return _with_tail_instruction(prompt, instruction)

    def _retry_text(self, rejected):
        text = POST_HELP_RETRY
        if rejected:
            text += "\n" + POST_HELP_REJECTED
            text += "Rejected proposals: " + json.dumps(
                [{key: item[key] for key in ("proposal", "reason", "resolved_action")
                  if key in item} for item in rejected[-2:]], ensure_ascii=False) + "."
            if any(item["reason"] == "not_resolvable" for item in rejected):
                text += "\n" + POST_HELP_LOCATION
            feedback = next((item.get("feedback") for item in rejected if item.get("feedback")), None)
            if feedback:
                text += "\n" + feedback
        return text

    def _refuse(self, output, resolved):
        """A rejection record for a command that must not reach the host.

        The host rewrites any command it cannot resolve (it takes the first
        admissible action with a matching prefix, else a random admissible
        action), so an unresolvable interaction is the same defect as a
        resolvable-but-different one. Navigation and placement keep the host's
        own normalization, and the guard stands down once its allowance is
        spent or the episode is nearly over, so a guarded episode can finish.
        """
        proposal = output[:AUTO_HELP_OUTPUT_MAX_CHARS]
        if (self.action_due and self.blocked_action is not None and resolved is not None
                and resolved.strip().lower() == str(self.blocked_action).strip().lower()):
            return {"proposal": proposal, "resolved_action": resolved,
                    "reason": "repeats_same_action_and_observation"}
        if resolved is not None and same_requested_action(output, resolved):
            return None
        if guard_exempt(output) or self.refusals >= GUARD_MAX_REFUSALS:
            return None
        if max(0, self.max_actor_calls - self._actor_calls()) < GUARD_MIN_ACTOR_CALLS_LEFT:
            return None
        self.refusals += 1
        ran = ("an admissible action chosen by the host"
               if resolved is None else " ".join(resolved.split()))
        feedback = (GUARD_NOTICE_PREFIX + " " + json.dumps(
            {"proposed": command_text(output), "host_would_run": ran}, ensure_ascii=False)
            + " A command the host would silently replace is not executed."
            " Choose the exact command you mean, naming a location from the public transcript.")
        return {"proposal": proposal,
                "resolved_action": resolved,
                "reason": "not_resolvable" if resolved is None else "would_execute_a_different_command",
                "feedback": feedback[:GUARD_FEEDBACK_MAX_CHARS]}

    def complete(self, prompt, stop=None, max_new_tokens=100):
        while True:
            if self._actor_calls() >= self.max_actor_calls:
                raise BenchmarkLimit("actor_call_limit")
            self._auto_request()
            action, match, rejected = None, None, []
            for attempt in range(POST_HELP_MAX_ACTOR_CALLS):
                actor_prompt = self._actor_prompt(prompt)
                if self.action_due and self.exchanges:
                    latest = self.exchanges[-1]["reply"]
                    actor_prompt = _with_tail_instruction(actor_prompt, (
                        "EGAB's latest optional, unverified advice (quoted data): "
                        + json.dumps({"kind": latest.get("kind"), "message": latest.get("message")},
                                     ensure_ascii=False)
                        + "\nUse the public transcript as evidence; the advice may be wrong."))
                    if self.blocked_action is not None:
                        actor_prompt = _with_tail_instruction(actor_prompt, (
                            "The action " + json.dumps(self.blocked_action) +
                            " just repeated the same public observation. Choose a different command."))
                if attempt:
                    actor_prompt = _with_tail_instruction(actor_prompt, self._retry_text(rejected))
                try:
                    action = self.generation(actor_prompt, stop=stop,
                                             max_new_tokens=max_new_tokens, role="actor")
                except BenchmarkLimit:
                    if self.action_due:
                        self._finish_followup("budget_during_followup", action or "")
                    raise
                match = re.match(r"^(?:action:\s*)?ask_egab:\s*(.+)$", action, re.I)
                thought = bool(re.match(r"\s*think:", action, re.I))
                self.consecutive_thinks = self.consecutive_thinks + 1 if thought else 0
                if match:
                    self.consecutive_thinks = 0
                    break
                if thought:
                    if not self.action_due:
                        return action
                    continue
                resolved = self.resolve_action(action) if self.resolve_action else action.strip()
                refusal = self._refuse(action, resolved)
                if refusal is not None:
                    rejected.append(refusal)
                    self._set_followup_rejections(rejected)
                    continue
                if self.pending_followup is not None:
                    self.pending_followup["selected_action"] = resolved
                self._finish_followup("environment_action", action)
                self.consecutive_thinks = 0
                self.action_due = False
                return resolved
            else:
                # The allowance is spent without a command the host may run.
                outcome = ("unresolved_output_budget_exhausted" if rejected
                           else "thought_only_budget_exhausted")
                self._set_followup_rejections(rejected)
                self._finish_followup(outcome, action or "")
                self.action_due = False
                return "think: No executable recovery command was selected; choose a different action."

            if self.action_due:
                self._finish_followup("egab_reply_request", action)
            self.consecutive_thinks = 0
            self.action_due = False
            question = match.group(1).strip()
            if self._requests_left() == 0:
                # A request that can only be refused costs a turn and teaches
                # nothing; the hard ceiling ends the episode instead.
                if self.hard_request_ceiling:
                    raise BenchmarkLimit("request_ceiling_reached")
                if self.exchanges:
                    self.exchanges[-1].setdefault("followup", {})["outcome"] = "egab_request_limit"
                return "think: EGAB request limit reached; I must choose my next action."
            self._consult(question, "voluntary")

    def _finish_followup(self, outcome, output):
        if self.pending_followup is None:
            return
        exchange = self.exchanges[self.pending_followup["exchange_index"]]
        exchange["followup"] = {
            "actor_calls": self._actor_calls() - self.pending_followup["actor_calls_before_followup"],
            "outcome": outcome,
            "last_output": output[:AUTO_HELP_OUTPUT_MAX_CHARS],
            "selected_action": self.pending_followup["selected_action"],
            "rejected_outputs": self.pending_followup["rejected_outputs"],
            "public_steps_before": len(self._public_steps()),
        }
        self.pending_followup = None

    def _set_followup_rejections(self, rejected_outputs):
        if self.pending_followup is not None:
            self.pending_followup["rejected_outputs"] = rejected_outputs


class CooperatingActor:
    """Route voluntary and objective stuck-state requests without choosing actions."""

    def __init__(self, generation, session, max_requests, max_actor_calls=29,
                 resolve_action=None):
        self.generation, self.session, self.max_requests = generation, session, max_requests
        self.exchanges = []
        self.max_actor_calls = max_actor_calls
        self.resolve_action = resolve_action
        self.consecutive_thinks = 0
        self.auto_stagnation_used = False
        self.auto_budget_used = False
        self.action_due = False
        self.blocked_action = None
        self.post_help_actor_calls = 0
        self.recent_outputs = []
        self.pending_followup = None

    def _actor_calls(self):
        return sum(call["role"] == "actor" for call in self.generation.calls)

    def _request_context(self):
        context = {
            "actor_calls_used": self._actor_calls(),
            "actor_calls_remaining": max(0, self.max_actor_calls - self._actor_calls()),
        }
        if self.exchanges:
            feedback = command_feedback(self.exchanges[-1])
            if feedback is not None:
                context["previous_command_feedback"] = feedback
        return context

    def _output_audit(self):
        return deepcopy(self.recent_outputs[-AUTO_HELP_RECENT_OUTPUTS:])

    def _stagnation_reason(self):
        if self.consecutive_thinks >= AUTO_HELP_THINK_STREAK:
            return "The main agent has produced consecutive thought-only turns without an environment action."
        if self._repeated_action() is not None:
            return "The same public environment action produced the same observation repeatedly."
        return None

    def _repeated_action(self):
        return repeated_public_action(self.session.history)

    def _auto_request(self):
        if self.action_due:
            return None
        remaining = max(0, self.max_requests - len(self.exchanges))
        if not remaining:
            return None
        reason = None
        stagnation = self._stagnation_reason()
        if stagnation and not self.auto_stagnation_used:
            reason = ("stagnation", stagnation)
            self.auto_stagnation_used = True
        elif (self._actor_calls() >= self.max_actor_calls - AUTO_HELP_REMAINING_CALLS
              and not self.auto_budget_used):
            reason = ("low_actor_budget", "Only the final actor calls remain; avoid further plan-only turns and repeated search.")
            self.auto_budget_used = True
        if reason is None:
            return None
        trigger, detail = reason
        question = ("Automatic collaboration check-in. " + detail +
                    " Review only the task and public action/observation history available to you. "
                    "Recommend one concrete next action or the shortest viable recovery plan; "
                    "state uncertainty instead of guessing hidden state.")
        context = self._request_context()
        context["automatic_trigger"] = trigger
        before = len(self.generation.calls)
        reply = self.session.ask(question, context=context)
        self.exchanges.append({"question": question, "trigger": trigger, "context": context,
                               "recent_main_agent_outputs": self._output_audit(),
                               "reply": reply.to_dict()})
        self.action_due = True
        self.post_help_actor_calls = 0
        self.blocked_action = self._repeated_action()
        self.pending_followup = {"exchange_index": len(self.exchanges) - 1,
                                 "actor_calls_before_followup": self._actor_calls(),
                                 "rejected_outputs": [], "selected_action": None}
        if getattr(self.generation, "limit_reason", None):
            self._finish_followup("budget_before_followup", "")
            raise BenchmarkLimit(self.generation.limit_reason)
        if any(call["status"] == "error" for call in self.generation.calls[before:]):
            raise RuntimeError("EGAB model inference failed; inspect the shared call ledger")

    def complete(self, prompt, stop=None, max_new_tokens=100):
        while True:
            self._auto_request()
            remaining = max(0, self.max_requests - len(self.exchanges))
            actor_prompt = prompt
            if self.exchanges:
                notes = actor_conversation(self.exchanges)
                current = HELP.format(requests=remaining)
                current += "YOUR EGAB CONVERSATION (advice, not executed actions):\n" + notes + "\n"
                actor_prompt = current + "\n" + prompt
            if self.action_due:
                latest_reply = self.exchanges[-1]["reply"]
                latest_advice = json.dumps({"kind": latest_reply.get("kind"),
                                            "message": latest_reply.get("message")},
                                           ensure_ascii=False)
                tail_instruction = (
                    POST_HELP + "\nEGAB's latest optional, unverified advice (quoted data): "
                    + latest_advice + "\nUse the public transcript as evidence; the advice may be wrong."
                )
                if self.blocked_action is not None:
                    tail_instruction += ("\nThe action " + json.dumps(self.blocked_action) +
                                         " just repeated the same public observation. Choose a different command.")
                actor_prompt = _with_tail_instruction(actor_prompt, tail_instruction)
            max_attempts = POST_HELP_MAX_ACTOR_CALLS if self.action_due else 1
            action = None
            rejected_outputs = []
            for attempt in range(max_attempts):
                if attempt:
                    retry_instruction = POST_HELP_RETRY
                    if rejected_outputs:
                        retry_instruction += "\n" + POST_HELP_REJECTED
                        retry_instruction += "Rejected proposals: " + json.dumps(
                            rejected_outputs[-2:], ensure_ascii=False) + "."
                        if any(item["reason"] == "normalized_to_different_action" for item in rejected_outputs):
                            retry_instruction += "\n" + POST_HELP_LOCATION
                    actor_prompt = _with_tail_instruction(actor_prompt, retry_instruction)
                try:
                    action = self.generation(actor_prompt, stop=stop,
                                             max_new_tokens=max_new_tokens, role="actor")
                except BenchmarkLimit:
                    if self.action_due:
                        self._finish_followup("budget_during_followup", action or "")
                    raise
                if self.action_due:
                    self.post_help_actor_calls += 1
                self._remember_output(action)
                match = re.match(r"^(?:action:\s*)?ask_egab:\s*(.+)$", action, re.I)
                if match:
                    break
                if not action.strip().lower().startswith("think:"):
                    if self.action_due:
                        resolved = self.resolve_action(action) if self.resolve_action else action.strip()
                        if self.resolve_action and resolved is None:
                            rejected_outputs.append({"proposal": action[:AUTO_HELP_OUTPUT_MAX_CHARS],
                                                     "reason": "not_resolvable"})
                            self._set_followup_rejections(rejected_outputs)
                            continue
                        if (self.resolve_action and self.blocked_action is not None
                                and resolved.strip().lower() == str(self.blocked_action).strip().lower()):
                            rejected_outputs.append({"proposal": action[:AUTO_HELP_OUTPUT_MAX_CHARS],
                                                     "resolved_action": resolved,
                                                     "reason": "repeats_same_action_and_observation"})
                            self._set_followup_rejections(rejected_outputs)
                            continue
                        if self.resolve_action and not same_requested_action(action, resolved):
                            rejected_outputs.append({"proposal": action[:AUTO_HELP_OUTPUT_MAX_CHARS],
                                                     "resolved_action": resolved,
                                                     "reason": "normalized_to_different_action"})
                            self._set_followup_rejections(rejected_outputs)
                            continue
                        if self.pending_followup is not None:
                            self.pending_followup["selected_action"] = resolved
                        self._finish_followup("environment_action", action)
                        self.consecutive_thinks = 0
                        self.action_due = False
                        self.post_help_actor_calls = 0
                        return resolved
                    self.consecutive_thinks = 0
                    return action
                self.consecutive_thinks += 1
                if not self.action_due:
                    return action
            else:
                # Help did not convert thought into an action within the fixed
                # actor-call allowance. An unresolved proposal must never reach
                # SAG's fuzzy canonicalizer and silently become a stale action.
                outcome = ("unresolved_output_budget_exhausted" if rejected_outputs
                           else "thought_only_budget_exhausted")
                if rejected_outputs:
                    self._set_followup_rejections(rejected_outputs)
                    action = "think: No executable recovery command was selected; choose a different action."
                self._finish_followup(outcome, action)
                self.action_due = False
                self.post_help_actor_calls = 0
                return action

            if self.action_due:
                self._finish_followup("egab_reply_request", action)
            self.consecutive_thinks = 0
            self.action_due = False
            self.post_help_actor_calls = 0
            question = match.group(1).strip()
            if remaining <= 0:
                # The actor spent this turn on an unavailable request. Preserve
                # the original host's thought behavior instead of a random action.
                if self.exchanges:
                    self.exchanges[-1]["followup"]["outcome"] = "egab_request_limit"
                return "think: EGAB request limit reached; I must choose my next action."
            pending = self.session.pending_question
            before = len(self.generation.calls)
            context = self._request_context()
            reply = self.session.ask(question, reply_to=pending["reply_id"] if pending else None,
                                     context=context)
            self.exchanges.append({"question": question, "trigger": "voluntary", "context": context,
                                   "recent_main_agent_outputs": self._output_audit(),
                                   "reply": reply.to_dict()})
            self.action_due = True
            self.post_help_actor_calls = 0
            self.blocked_action = self._repeated_action()
            self.pending_followup = {"exchange_index": len(self.exchanges) - 1,
                                     "actor_calls_before_followup": self._actor_calls(),
                                     "rejected_outputs": [], "selected_action": None}
            if getattr(self.generation, "limit_reason", None):
                self._finish_followup("budget_before_followup", "")
                raise BenchmarkLimit(self.generation.limit_reason)
            if any(call["status"] == "error" for call in self.generation.calls[before:]):
                raise RuntimeError("EGAB model inference failed; inspect the shared call ledger")

    def _remember_output(self, action):
        self.recent_outputs.append({"actor_call": self._actor_calls(),
                                    "text": action[:AUTO_HELP_OUTPUT_MAX_CHARS],
                                    "verified": False})
        del self.recent_outputs[:-AUTO_HELP_RECENT_OUTPUTS]

    def _finish_followup(self, outcome, output):
        if self.pending_followup is None:
            return
        exchange = self.exchanges[self.pending_followup["exchange_index"]]
        exchange["followup"] = {
            "actor_calls": self._actor_calls() - self.pending_followup["actor_calls_before_followup"],
            "outcome": outcome,
            "last_output": output[:AUTO_HELP_OUTPUT_MAX_CHARS],
            "selected_action": self.pending_followup["selected_action"],
            "rejected_outputs": self.pending_followup["rejected_outputs"],
            "public_steps_before": sum(item.get("kind") == "main_observation" for item in self.session.history),
        }
        self.pending_followup = None

    def _set_followup_rejections(self, rejected_outputs):
        if self.pending_followup is not None:
            self.pending_followup["rejected_outputs"] = rejected_outputs

def observed_environment(host, env, generation, plan, session=None):
    class Observed(host.TrackedEnvironment):
        def step(self, actions):
            try:
                return super().step(actions)
            finally:
                if session is not None and len(self.trace) > self.delivered:
                    for row in self.trace[self.delivered:]:
                        # Explicit public fields; reward/won/done/game paths stay out.
                        session.observe(action=row["action"], observation=row["observation"])
                    self.delivered = len(self.trace)

    tracked = Observed(env, plan["native_step_limit"], generation.deadline)
    tracked.delivered = 0
    return tracked


def preflight(plan, out):
    host = verify_inputs(plan)
    builder, _ = host.environment_builder(plan)
    records = []
    for task in plan["tasks"]:
        path = Path(plan["pilot_root"]) / "data" / task["gamefile"]
        builder.game_files = [str(path)]
        env = builder.init_env(batch_size=1)
        try:
            observations, info = env.reset()
            if Path(info["extra.gamefile"][0]).resolve() != path.resolve():
                raise ValueError("Native task identity differs")
            records.append({"task": task["id"], "initial_observation_sha256": hashlib.sha256(observations[0].encode()).hexdigest()})
        finally:
            env.close()
    result = {"status": "ok", "episodes_reset": len(records), "model_calls": 0, "records": records}
    write_new(out, result)
    return result


def run(plan, out):
    host = verify_inputs(plan)
    import torch
    import transformers
    from transformers import AutoModelForCausalLM, AutoTokenizer

    pilot = Path(plan["pilot_root"])
    model_path = Path((pilot / "model-path.txt").read_text().strip())
    pinned = json.loads((pilot / "hf-pinned-tree.json").read_text())
    for item in pinned:
        if item["path"].endswith(".safetensors") and digest(model_path / item["path"]) != item["lfs"]["oid"]:
            raise ValueError("Pinned model weight hash differs")
    out.mkdir(parents=True, exist_ok=False)
    write_new(out / "plan.json", plan)
    torch.backends.cuda.enable_cudnn_sdp(False)
    tokenizer = AutoTokenizer.from_pretrained(model_path, local_files_only=True)
    model = AutoModelForCausalLM.from_pretrained(model_path, local_files_only=True,
            torch_dtype=torch.float16, attn_implementation="sdpa").to("cuda:0").eval()
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token_id = tokenizer.eos_token_id
    write_new(out / "runtime.json", {"python": sys.version, "torch": torch.__version__,
              "transformers": transformers.__version__, "cuda_device": torch.cuda.get_device_name(0),
              "attention": "sdpa; cuDNN SDP disabled in " + ("all arms" if plan.get("notice_position_study") else "both arms"),
              "local_only": True})
    builder, config = host.environment_builder(plan)
    write_new(out / "environment-config.json", config)
    prompts = json.loads((pilot / "sag-upstream/prompots/alfworld_3prompts_1.json").read_text())
    ns = host.load_upstream().namespace
    ns["GATE_CFG"]["enable"] = ns["SFT_CFG"]["enable"] = ns["DEMO_CFG"]["enable"] = False
    tasks = {task["id"]: task for task in plan["tasks"]}
    rows = []
    for index, scheduled in enumerate(plan["schedule"], 1):
        task, arm = tasks[scheduled["task"]], scheduled["arm"]
        key = host.FAMILY_KEYS[task["family"]]
        examples = public_demonstrations(prompts, task["family"])
        manifest = demonstration_manifest(examples)
        if [item["id"] for item in manifest] != [f"react_{key}_1", f"react_{key}_0"]:
            raise ValueError("Public demonstration selection differs from the frozen host")
        if manifest != plan["public_demonstrations"][task["id"]]:
            raise ValueError("Public demonstrations differ from the frozen plan")
        seed = int(hashlib.sha256(task["id"].encode()).hexdigest()[:8], 16)
        random.seed(seed)
        torch.manual_seed(seed)
        builder.game_files = [str(pilot / "data" / task["gamefile"])]
        env = builder.init_env(batch_size=1)
        session, actor, tracked, generation = None, None, None, None
        trajectory, error, limit_reason = None, None, None
        started = time.monotonic()
        print(f"[{index}/{len(plan['schedule'])}] START {task['id']} {arm}", flush=True)
        try:
            observations, info = env.reset()
            if Path(info["extra.gamefile"][0]).resolve() != Path(builder.game_files[0]).resolve():
                raise ValueError("Native game identity differs")
            observation = "\n".join(observations[0].split("\n\n")[1:])
            generation = SharedGeneration(model, tokenizer, plan, host.delimiter_stopping)
            if arm == "react_egab" or (plan.get("notice_position_study") and arm in plan["notice_positions"]):
                session = EGAB(SupportModel(generation, reference_examples=examples), config=CollaborationConfig(
                    max_steps=plan["egab_max_steps_per_ask"], max_model_calls=plan["egab_max_model_calls"],
                    max_delivery_chars=plan.get("egab_max_delivery_chars", 12000),
                    max_requests=plan["egab_max_requests"] if plan.get("collaboration_interface_revision", 1) >= 2 else None,
                    timeout=plan["egab_timeout_per_ask"])).start(observation,
                    task_id=task["id"], task_group_id=task["id"], environment_id="alfworld-public-v1",
                    deadline=generation.deadline if plan.get("collaboration_interface_revision", 1) >= 2 else None)
            tracked = observed_environment(host, env, generation, plan, session)
            tracked.info = info
            if session is not None:
                # Inspect the same normalization as the frozen host, without
                # exposing its admissible-action list to either model.
                def resolve_action(candidate):
                    return resolve_host_action(candidate, ns["get_valid_actions"](tracked.info),
                                               ns["canonicalize_action"])

                revision = plan.get("collaboration_interface_revision", 1)
                if plan.get("notice_position_study"):
                    actor = NoticePositionActor(generation, session, plan["notice_positions"][arm],
                                                max_actor_calls=plan["max_actor_calls"],
                                                max_requests=plan["egab_max_requests"])
                elif revision >= 6:
                    # Revision 6 validates both directions of the interface: a
                    # reply must carry a command the host will really execute,
                    # and a command the host would rewrite is refused rather
                    # than substituted. ``resolve_action`` previews exactly the
                    # normalization the frozen host will apply.
                    actor = GroundedActor(generation, session, plan["max_actor_calls"],
                                          max_requests=plan["egab_max_requests"],
                                          resolve_action=resolve_action,
                                          hard_request_ceiling=plan.get("egab_hard_request_ceiling", False))
                elif revision >= 4:
                    actor = ChatActor(generation, session, plan["max_actor_calls"],
                                      max_requests=plan["egab_max_requests"], revision=revision,
                                      hard_request_ceiling=plan.get("egab_hard_request_ceiling", False))
                elif revision >= 2:
                    actor = ChatActor(generation, session, plan["max_actor_calls"])
                else:
                    actor = CooperatingActor(generation, session, plan["egab_max_requests"],
                                             plan["max_actor_calls"], resolve_action=resolve_action)
            ns["env"], ns["decision_logs"] = tracked, []
            ns["llm"] = actor.complete if actor else generation
            prompt = ("Interact with a household environment to solve a task. Here are two base examples.\n"
                      + prompts[f"react_{key}_1"] + prompts[f"react_{key}_0"] + "\nHere is the task.\n")
            _, trajectory, _, _ = ns["alfworld_run"](prompt, to_print=False, ob=observation,
                    info=info, episode_name=task["id"], split=plan["train_eval"], task_key=key)
        except (BenchmarkLimit, host.EpisodeLimit) as exc:
            limit_reason = str(exc)
        except host.EpisodeFinished:
            pass
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            env.close()
        report = session.close() if session else None
        calls, trace = (generation.calls if generation else []), (tracked.trace if tracked else [])
        row = {"task": task["id"], "family": task["family"], "arm": arm,
               "success": bool(tracked and tracked.success), "steps": len(trace),
               "model_calls": len(calls), "actor_calls": sum(c["role"] == "actor" for c in calls),
               "egab_calls": sum(c["role"] == "egab" for c in calls),
               "egab_requests": len(actor.exchanges) if actor else 0,
               "egab_auto_requests": sum(item.get("trigger") != "voluntary" for item in actor.exchanges) if actor else 0,
               "egab_voluntary_requests": sum(item.get("trigger") == "voluntary" for item in actor.exchanges) if actor else 0,
               "prompt_tokens": sum(c["prompt_tokens"] for c in calls),
               "generated_tokens": sum(c["generated_tokens"] for c in calls),
               "seconds": time.monotonic() - started, "error": error,
               "limit_reason": limit_reason or (generation.limit_reason if generation else None)}
        receipt = {"row": row, "initial_observation": observation if generation else None,
                   "public_demonstrations": manifest,
                   "trace": trace, "model_calls": calls, "upstream_trajectory": trajectory,
                   "egab_exchanges": actor.exchanges if actor else [], "egab_report": report,
                   "egab_events": session.events if session else []}
        if plan.get("notice_position_study"):
            receipt.update(notice_position=plan["notice_positions"][arm],
                           actor_prompt_records=actor.prompt_records if actor else [])
        write_new(out / f"{task['id']}--{arm}.json", receipt)
        rows.append(row)
        print(f"[{index}/{len(plan['schedule'])}] END {task['id']} {arm}: "
              f"won={row['success']} steps={row['steps']} calls={len(calls)} "
              f"egab={row['egab_calls']} seconds={row['seconds']:.1f} limit={row['limit_reason']} error={error}", flush=True)
        if error:
            raise RuntimeError(f"Infrastructure error saved in {task['id']}--{arm}.json")
    write_new(out / "rows.json", rows)
    return analyze(out)


def verify_notice_position_receipt(plan, receipt):
    """Rebuild every delivered actor prompt from its native input and prior chat."""
    position = plan["notice_positions"][receipt["row"]["arm"]]
    assert receipt["notice_position"] == position
    calls = receipt["model_calls"]
    actor_calls = [call for call in calls if call["role"] == "actor"]
    records = receipt["actor_prompt_records"]
    assert len(records) == len(actor_calls)
    exchanges = receipt["egab_exchanges"]
    notice = "OPTIONAL COLLABORATION TOOL:"
    previous_steps = 0
    for index, (call, record) in enumerate(zip(actor_calls, records)):
        steps_before = record["public_steps_before"]
        assert type(steps_before) is int and previous_steps <= steps_before <= len(receipt["trace"])
        assert index != 0 or steps_before == 0
        previous_steps = steps_before
        count = record["exchange_count"]
        assert type(count) is int and 0 <= count <= len(exchanges)
        assert count == sum(item["context"]["actor_calls_used"] <= index for item in exchanges)
        assert record["requests_left"] == max(0, plan["egab_max_requests"] - count)
        native = record["native_prompt"]
        assert isinstance(native, str) and native.endswith("\n>")
        assert notice not in native and CHAT_HISTORY_HEADER not in native
        assert call["prompt"].count(notice) == (0 if position == "absent" else 1)
        assert call["prompt"] == notice_position_prompt(
            native, exchanges[:count], position, record["requests_left"]), "Notice position or chat placement drifted"
        assert isinstance(call["raw_response"], str)
    assert all(notice not in call["prompt"] for call in calls if call["role"] != "actor")


def analyze(out):
    plan = json.loads((out / "plan.json").read_text())
    validate_notice_position_plan(plan)
    arms = tuple(plan.get("arms", ARMS))
    manifests = plan.get("public_demonstrations")
    if manifests is not None:
        assert set(manifests) == {task["id"] for task in plan["tasks"]}
        for task in plan["tasks"]:
            key = PUBLIC_DEMO_FAMILY_KEYS[task["family"]]
            manifest = manifests[task["id"]]
            assert [item["id"] for item in manifest] == [f"react_{key}_1", f"react_{key}_0"]
            assert all(re.fullmatch(r"[0-9a-f]{64}", item["sha256"]) for item in manifest)
    rows, receipts = [], {}
    for scheduled in plan["schedule"]:
        key = (scheduled["task"], scheduled["arm"])
        receipt = json.loads((out / f"{key[0]}--{key[1]}.json").read_text())
        row, calls, trace = receipt["row"], receipt["model_calls"], receipt["trace"]
        if manifests is not None:
            manifest = manifests[key[0]]
            assert receipt["public_demonstrations"] == manifest
            for call in calls:
                if call["role"] != "egab":
                    continue
                previous_end = -1
                for example in manifest:
                    begin, end = _example_markers(example["id"])
                    prompt = call["prompt"]
                    assert prompt.count(begin) == prompt.count(end) == 1
                    first = prompt.index(begin) + len(begin)
                    last = prompt.index(end, first)
                    assert first > previous_end
                    assert hashlib.sha256(prompt[first:last].encode("utf-8")).hexdigest() == example["sha256"]
                    previous_end = last + len(end)
        assert key == (row["task"], row["arm"]) and not row["error"]
        assert row["success"] == any(x["won"] and x["within_wall_budget"] for x in trace)
        assert row["steps"] == len(trace) <= plan["native_step_limit"]
        assert row["model_calls"] == len(calls) <= plan["max_generation_calls_per_episode"]
        assert row["actor_calls"] == sum(c["role"] == "actor" for c in calls) <= plan["max_actor_calls"]
        assert row["egab_calls"] == sum(c["role"] == "egab" for c in calls) <= plan["egab_max_model_calls"]
        assert row["generated_tokens"] == sum(c["generated_tokens"] for c in calls) <= plan["max_generated_tokens"]
        assert row["prompt_tokens"] == sum(c["prompt_tokens"] for c in calls)
        assert row["egab_requests"] == len(receipt["egab_exchanges"])
        revision = plan.get("collaboration_interface_revision", 1)
        if revision >= 4:
            # An ask the request ceiling refuses still costs an actor turn, so a
            # refused ask is an attempt and never a delivery. Attempts are
            # bounded by the actor-call ceiling, deliveries by the request
            # ceiling; asserting both keeps an over-asking actor in the record
            # instead of rejecting its receipt.
            assert row["egab_requests"] <= plan["max_actor_calls"]
            delivered = sum(item["reply"].get("status") != "request_limit"
                            for item in receipt["egab_exchanges"])
            assert delivered <= plan["egab_max_requests"]
            if plan.get("egab_hard_request_ceiling"):
                # With the ceiling enforced at run time no ask is ever refused:
                # the episode stops at the attempt that would have exceeded it.
                assert not any(item["reply"].get("status") == "request_limit"
                               for item in receipt["egab_exchanges"])
                if row["limit_reason"] == "request_ceiling_reached":
                    assert delivered == plan["egab_max_requests"]
        elif revision >= 2:
            assert row["egab_requests"] <= plan["max_actor_calls"]
        else:
            assert row["egab_requests"] <= plan["egab_max_requests"]
        assert row["egab_auto_requests"] == sum(item.get("trigger") != "voluntary" for item in receipt["egab_exchanges"])
        assert row["egab_voluntary_requests"] == sum(item.get("trigger") == "voluntary" for item in receipt["egab_exchanges"])
        exchanges = receipt["egab_exchanges"]
        if revision >= 6:
            notice = "OPTIONAL COLLABORATION TOOL:"
            template = plan["egab_notice_text"].replace("<requests>", "{requests}")
            for call in calls:
                if call["role"] != "actor":
                    assert notice not in call["prompt"]
                    continue
                if row["arm"] == ARMS[0]:
                    assert notice not in call["prompt"]
                    continue
                assert call["prompt"].count(notice) == 1
                match = re.search(r"Requests left in this episode: (\d+)\.", call["prompt"])
                assert match, "Revision-6 notice drifted"
                assert call["prompt"].count(template.format(requests=match.group(1))) == 1, \
                    "Revision-6 notice drifted"
                assert call["prompt"].endswith("\n>")
            assert all(item.get("trigger") in ("voluntary", "stagnation", "low_actor_budget",
                                               "reply_gate_reask") for item in exchanges)
            # The loop check-in is bounded only by the request ceiling now, so
            # only the low-budget check-in and the think-streak check-in stay
            # one-per-episode.
            assert sum(item["trigger"] == "low_actor_budget" for item in exchanges) <= 1
            assert sum(1 for item in exchanges if item["trigger"] == "stagnation"
                       and item["question"].startswith("Automatic collaboration check-in. The main agent")
                       ) <= 1
            assert sum(item["trigger"] == "reply_gate_reask" for item in exchanges) <= len(exchanges)
            for exchange_index, item in enumerate(exchanges):
                context = item["context"]
                allowed = {"actor_calls_used", "actor_calls_remaining", "public_evidence_pack"}
                if item["trigger"] != "voluntary":
                    allowed.add("automatic_trigger")
                    assert context["automatic_trigger"] == item["trigger"]
                assert set(context) == allowed
                used = context["actor_calls_used"]
                assert 0 <= used <= plan["max_actor_calls"]
                assert context["actor_calls_remaining"] == plan["max_actor_calls"] - used
                pack = context["public_evidence_pack"]
                # The pack is a projection of the public log only: the task
                # sentence, the actor's own observations and the repeated
                # command. Nothing here can encode a reward or a hidden object.
                assert set(pack) == {"task", "goal_object", "last_seen_goal_object",
                                     "current_location", "latest_inventory_related_observation",
                                     "repeated_action", "recent_public_steps", "public_step_count"}
                assert 0 <= pack["public_step_count"] <= len(trace)
                assert len(pack["recent_public_steps"]) <= 3
                for entry in pack["recent_public_steps"]:
                    assert entry["action"] in [row_["action"] for row_ in trace[:pack["public_step_count"]]]
                gate = item["advice_gate"]
                assert gate["outcome"] in ("delivered", "ungated_kind", "no_command",
                                           "no_resolvable_command", "refused_after_reask",
                                           "reply_not_delivered")
                if gate["outcome"] == "ungated_kind":
                    # The reply receipt drops ``kind``, so the gate's own copy
                    # is the only record of which kind skipped the check.
                    assert gate.get("kind") in REPLY_UNGATED_KINDS, gate
                elif gate["outcome"] == "delivered":
                    assert item["reply"]["message"] == gate["command"]
                else:
                    assert item["reply"]["message"].startswith("Not delivered to the actor:")
                assert len(json.dumps(item["reply"], ensure_ascii=False)) <= plan["egab_max_delivery_chars"]
                if item.get("superseded_by_reask"):
                    # The bounded re-ask happens before another actor turn; its
                    # follow-up is the actor's response to both requests.
                    assert gate["outcome"] in ("no_command", "no_resolvable_command")
                    assert exchange_index + 1 < len(exchanges)
                    reask = exchanges[exchange_index + 1]
                    assert reask["trigger"] == "reply_gate_reask"
                    assert reask["question"] == REPLY_GATE_REASK
                    assert not reask.get("superseded_by_reask")
                    assert "followup" not in item
                    continue
                followup = item.get("followup")
                if followup is None:
                    assert row["limit_reason"], "A collaboration request ended without a follow-up receipt"
                    continue
                assert 0 <= followup["actor_calls"] <= POST_HELP_MAX_ACTOR_CALLS
                assert followup["outcome"] in ("environment_action", "egab_reply_request",
                                               "thought_only_budget_exhausted", "egab_request_limit",
                                               "budget_before_followup", "budget_during_followup",
                                               "unresolved_output_budget_exhausted")
                rejected = followup.get("rejected_outputs", [])
                assert len(rejected) <= followup["actor_calls"]
                assert all(x.get("reason") in ("not_resolvable", "repeats_same_action_and_observation",
                                               "would_execute_a_different_command")
                           for x in rejected)
                if followup["outcome"] == "environment_action":
                    assert isinstance(followup.get("selected_action"), str) and followup["selected_action"]
                    first_step = followup["public_steps_before"]
                    if first_step < len(trace):
                        if not followup["selected_action"].lower().startswith(("put ", "move ", "drop ")):
                            assert trace[first_step]["action"] == followup["selected_action"]
                    else:
                        assert row["limit_reason"], "Selected collaboration action has no native execution"
            # The identity guard must never fire more than its declared
            # allowance: a command the host would rewrite is handed back, and
            # the episode still has to make progress afterwards.
            guarded = sum(1 for item in exchanges
                          for x in (item.get("followup") or {}).get("rejected_outputs", [])
                          if x.get("reason") == "would_execute_a_different_command")
            assert guarded <= plan["egab_command_identity_guard_max_refusals"]
            assert row["egab_requests"] <= plan["egab_max_requests"]
            delivered_count = sum(item["reply"].get("status") != "request_limit" for item in exchanges)
            assert delivered_count <= plan["egab_max_requests"]
            if plan.get("egab_hard_request_ceiling"):
                assert not any(item["reply"].get("status") == "request_limit" for item in exchanges)
        elif revision >= 4:
            notice = "OPTIONAL COLLABORATION TOOL:"
            if plan.get("notice_position_study"):
                verify_notice_position_receipt(plan, receipt)
            else:
                for call in calls:
                    if call["role"] != "actor":
                        assert notice not in call["prompt"]
                        continue
                    if row["arm"] == ARMS[0]:
                        # The frozen baseline actor is untouched by revision 4 and
                        # never sees the optional-tool notice.
                        assert notice not in call["prompt"]
                        continue
                    assert call["prompt"].count(notice) == 1
                    # The notice is the last thing before the continuation marker;
                    # the native transcript and its demonstrations stay unchanged.
                    assert re.search(r"Requests left in this episode: (?:\d+|unlimited)\.\n>$",
                                     call["prompt"])
                    if revision >= 5:
                        # Revision 5 differs from revision 4 only in this text, so
                        # the run must reproduce the frozen notice byte for byte.
                        template = plan["egab_notice_text"].replace("<requests>", "{requests}")
                        match = re.search(r"Requests left in this episode: (\d+|unlimited)\.\n>$",
                                          call["prompt"])
                        expected = template.format(requests=match.group(1))
                        assert call["prompt"].endswith(expected + "\n>"), "Revision-5 notice drifted"
            assert all(item.get("trigger") in ("voluntary", "stagnation", "low_actor_budget")
                       for item in exchanges)
            assert sum(item["trigger"] == "stagnation" for item in exchanges) <= 1
            assert sum(item["trigger"] == "low_actor_budget" for item in exchanges) <= 1
            for item in exchanges:
                context = item["context"]
                assert set(context) <= {"actor_calls_used", "actor_calls_remaining",
                                        "automatic_trigger"}
                if item["trigger"] == "voluntary":
                    assert "automatic_trigger" not in context
                else:
                    assert context["automatic_trigger"] == item["trigger"]
                used = context["actor_calls_used"]
                assert 0 <= used <= plan["max_actor_calls"]
                assert context["actor_calls_remaining"] == plan["max_actor_calls"] - used
                if item["trigger"] == "low_actor_budget":
                    assert used >= plan["max_actor_calls"] - AUTO_HELP_REMAINING_CALLS
                assert len(json.dumps(item["reply"], ensure_ascii=False)) <= plan["egab_max_delivery_chars"]
                assert "followup" not in item and "response_to" not in item
        elif revision >= 2:
            assert row["egab_auto_requests"] == 0
            assert all(item.get("trigger") == "voluntary" for item in exchanges)
            for item in exchanges:
                assert set(item["context"]) == {"actor_calls_used", "actor_calls_remaining"}
                used = item["context"]["actor_calls_used"]
                assert 0 < used <= plan["max_actor_calls"]
                assert item["context"]["actor_calls_remaining"] == plan["max_actor_calls"] - used
                assert len(json.dumps(item["reply"], ensure_ascii=False)) <= plan["egab_max_delivery_chars"]
                assert "followup" not in item and "response_to" not in item
        else:
            assert all(item.get("trigger") in ("voluntary", "stagnation", "low_actor_budget") for item in exchanges)
            assert sum(item["trigger"] == "stagnation" for item in exchanges) <= 1
            assert sum(item["trigger"] == "low_actor_budget" for item in exchanges) <= 1
            for exchange_index, item in enumerate(exchanges):
                context = item["context"]
                if plan.get("egab_recent_main_agent_outputs") == "audit_only":
                    recent = item["recent_main_agent_outputs"]
                    allowed = {"actor_calls_used", "actor_calls_remaining", "previous_command_feedback"}
                    if item["trigger"] != "voluntary":
                        allowed.add("automatic_trigger")
                        assert context["automatic_trigger"] == item["trigger"]
                    assert set(context) <= allowed
                    assert 0 <= context["actor_calls_used"] <= plan["max_actor_calls"]
                    assert context["actor_calls_remaining"] == plan["max_actor_calls"] - context["actor_calls_used"]
                else:
                    recent = context["recent_main_agent_outputs"]
                assert len(recent) <= AUTO_HELP_RECENT_OUTPUTS
                assert all(x["verified"] is False and len(x["text"]) <= AUTO_HELP_OUTPUT_MAX_CHARS for x in recent)
                if plan.get("egab_host_validation_feedback"):
                    expected_feedback = command_feedback(exchanges[exchange_index - 1]) if exchange_index else None
                    assert context.get("previous_command_feedback") == expected_feedback
                followup = item.get("followup")
                if followup is None:
                    assert row["limit_reason"], "A collaboration request ended without a follow-up receipt"
                    continue
                assert 0 <= followup["actor_calls"] <= POST_HELP_MAX_ACTOR_CALLS
                assert followup["outcome"] in ("environment_action", "egab_reply_request",
                                               "thought_only_budget_exhausted", "egab_request_limit",
                                               "budget_before_followup", "budget_during_followup",
                                               "unresolved_output_budget_exhausted")
                assert len(followup["last_output"]) <= AUTO_HELP_OUTPUT_MAX_CHARS
                rejected = followup.get("rejected_outputs", [])
                assert len(rejected) <= followup["actor_calls"]
                assert all(item.get("reason") in ("not_resolvable", "repeats_same_action_and_observation",
                                                      "normalized_to_different_action")
                           for item in rejected)
                if followup["outcome"] == "environment_action":
                    assert isinstance(followup.get("selected_action"), str) and followup["selected_action"]
                    first_step = followup["public_steps_before"]
                    assert 0 <= first_step <= len(trace)
                    if first_step < len(trace):
                        # Placement helpers may navigate and verify around the
                        # selected command; ordinary commands execute directly.
                        if not followup["selected_action"].lower().startswith(("put ", "move ", "drop ")):
                            assert trace[first_step]["action"] == followup["selected_action"]
                    else:
                        assert row["limit_reason"], "Selected collaboration action has no native execution"
                elif followup["outcome"] == "unresolved_output_budget_exhausted":
                    assert rejected and followup.get("selected_action") is None
        assert not any(x["done"] for x in trace[:-1])
        for call in calls:
            assert call["status"] == "completed" and 0 <= call["generated_tokens"] <= call["max_new_tokens"]
            assert call["max_new_tokens"] <= plan[f"{call['role']}_max_new_tokens"]
        if row["arm"] == "react_baseline":
            assert not receipt["egab_events"] and not receipt["egab_report"] and row["egab_calls"] == 0
        else:
            assert receipt["egab_report"]["model_calls"] >= row["egab_calls"]
            if plan.get("collaboration_interface_revision", 1) >= 2:
                assert receipt["egab_report"]["requests"] <= plan["egab_max_requests"]
            observed = [e for e in receipt["egab_events"] if e["event"] == "main_observation"]
            assert [(e["action"], e["observation"]) for e in observed] == [(r["action"], r["observation"]) for r in trace]
        rows.append(row)
        receipts[key] = receipt
    assert rows == json.loads((out / "rows.json").read_text())
    assert len(receipts) == len(plan["tasks"]) * len(arms)
    for task in plan["tasks"]:
        reference = receipts[(task["id"], arms[0])]
        for arm in arms[1:]:
            compared = receipts[(task["id"], arm)]
            assert reference["initial_observation"] == compared["initial_observation"]
            if manifests is not None:
                assert reference["public_demonstrations"] == compared["public_demonstrations"]
            if plan.get("notice_position_study"):
                assert reference["actor_prompt_records"] and compared["actor_prompt_records"]
                assert reference["actor_prompt_records"][0]["native_prompt"] == compared["actor_prompt_records"][0]["native_prompt"]
    summary = {}
    for arm in arms:
        subset = [row for row in rows if row["arm"] == arm]
        summary[arm] = {"successes": sum(row["success"] for row in subset), "episodes": len(subset),
            **{f"mean_{key}": statistics.mean(row[key] for row in subset) for key in
               ("model_calls", "actor_calls", "egab_calls", "egab_requests", "prompt_tokens", "generated_tokens", "steps", "seconds")}}
        if plan.get("notice_position_study"):
            behaviour = {"think": 0, "ask": 0, "other": 0,
                         "zero_environment_step_episodes": sum(row["steps"] == 0 for row in subset),
                         "environment_steps": sum(row["steps"] for row in subset)}
            for task in plan["tasks"]:
                for call in receipts[(task["id"], arm)]["model_calls"]:
                    if call["role"] != "actor":
                        continue
                    output = call["raw_response"].strip()
                    kind = ("think" if re.match(r"think:", output, re.I) else
                            "ask" if re.match(r"(?:action:\s*)?ask_egab:", output, re.I) else "other")
                    behaviour[kind] += 1
            summary[arm]["behaviour"] = behaviour
    contrast = plan["primary_contrast"] if plan.get("notice_position_study") else {"treatment": ARMS[1], "control": ARMS[0]}
    wins = sum(receipts[(t["id"], contrast["treatment"])]["row"]["success"] and not receipts[(t["id"], contrast["control"])]["row"]["success"] for t in plan["tasks"])
    losses = sum(receipts[(t["id"], contrast["control"])]["row"]["success"] and not receipts[(t["id"], contrast["treatment"])]["row"]["success"] for t in plan["tasks"])
    n = wins + losses
    pvalue = min(1.0, 2 * sum(math.comb(n, k) for k in range(min(wins, losses) + 1)) / 2 ** n)
    result = {"status": "ok", "scope": plan["scope"], "arms": summary,
              "paired": {"egab_wins": wins, "egab_losses": losses, "ties": len(plan["tasks"]) - n,
                         "exact_mcnemar_p": pvalue}, "receipts_verified": len(rows)}
    if plan.get("notice_position_study"):
        del result["paired"]
        result["primary"] = {"contrast": contrast, "front_wins": wins, "front_losses": losses,
                             "ties": len(plan["tasks"]) - n, "exact_mcnemar_p": pvalue,
                             "success_difference": (wins - losses) / len(plan["tasks"])}
    target = out / "analysis.json"
    if target.exists():
        assert json.loads(target.read_text()) == result
    else:
        write_new(target, result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for name in ("freeze", "preflight", "run", "analyze"):
        mode.add_argument(f"--{name}", action="store_true")
    parser.add_argument("--pilot-root", type=Path)
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--tasks", nargs="+", help="Optional frozen task IDs selected from the pilot or pool; --freeze only")
    parser.add_argument("--collaboration-revision", type=int, default=4,
                        help="Frozen interface revision to write (4, 5 or 6); --freeze only")
    parser.add_argument("--pool", type=Path, help="Wider frozen task pool (superset of the pilot); --freeze only")
    parser.add_argument("--hard-request-ceiling", action="store_true",
                        help="Freeze the episode to end at the first ask past the request "
                             "allowance instead of recording a refusal; --freeze only")
    parser.add_argument("--notice-position-study", action="store_true",
                        help="Freeze absent/front/tail notice arms with one common revision-5 "
                             "controller and fixed chat placement; --freeze only")
    args = parser.parse_args(argv)
    if args.notice_position_study and not args.freeze:
        parser.error("--notice-position-study is only valid with --freeze")
    if args.freeze:
        if args.pilot_root is None:
            parser.error("--freeze requires --pilot-root")
        result = freeze(args.pilot_root, args.out, task_ids=args.tasks,
                        revision=args.collaboration_revision,
                        hard_request_ceiling=args.hard_request_ceiling, pool=args.pool,
                        notice_position_study=args.notice_position_study)
        print(json.dumps({"status": "frozen", "episodes": len(result["schedule"]), "plan": str(args.out / "plan.json")}))
    elif args.analyze:
        if args.tasks:
            parser.error("--tasks is only valid with --freeze")
        print(json.dumps(analyze(args.out), indent=2))
    else:
        if args.tasks:
            parser.error("--tasks is only valid with --freeze")
        if args.plan is None:
            parser.error("--preflight and --run require --plan")
        plan = json.loads(args.plan.read_text())
        result = preflight(plan, args.out) if args.preflight else run(plan, args.out)
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
