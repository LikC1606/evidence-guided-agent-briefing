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
SOURCE_FILES = (
    "scripts/__init__.py", "scripts/benchmark_alfworld.py", "scripts/agent.py",
    "scripts/agent_model.py", "scripts/agent_tools.py", "scripts/collaboration_agent.py",
    "scripts/operation_memory.py", "scripts/fire_memory_conditions.py",
)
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
POST_HELP_REJECTED = """The last proposed command would repeat an environment action that just produced the same
observation, or it could not be resolved to an environment command. It was not executed. Choose a different
concrete command based on the public transcript; do not repeat that proposal or the repeated action.
"""
AUTO_HELP_REMAINING_CALLS = 8
AUTO_HELP_THINK_STREAK = 4
AUTO_HELP_REPEAT_ACTIONS = 2
AUTO_HELP_RECENT_OUTPUTS = 4
AUTO_HELP_OUTPUT_MAX_CHARS = 600
POST_HELP_MAX_ACTOR_CALLS = 4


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


def freeze(pilot_root, out, task_ids=None):
    pilot_root = pilot_root.resolve(strict=True)
    previous = json.loads((pilot_root / "pilot-plan.json").read_text())
    if previous["split"] != "valid_seen" or previous["max_decisions"] != 29:
        raise ValueError("Expected the existing 12-task development pilot")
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
    tasks = previous["tasks"]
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
    plan = {
        "schema": "egab.alfworld.collaboration.v1", "arms": list(ARMS),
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
        "egab_max_steps_per_ask": 2, "egab_max_requests": 4,
        "wall_seconds_per_episode": 900, "egab_timeout_per_ask": 60,
        "scope": ("Paired development comparison on previously exposed tasks; one greedy pass, frozen before this run; no unseen-test claim"
                  if len(tasks) == len(previous["tasks"]) else
                  "Diagnostic smoke comparison on a selected subset of previously exposed tasks; not an efficacy estimate"),
        "information": "Original two public demonstrations and task observations. With each EGAB request, EGAB gets the four most recent main-agent outputs (model-generated and unverified) plus executed actions/observations; no reward, won, game files, oracle, other episodes, memory bank, or environment tools.",
        "budget": "All actor calls including asking/reconsideration, EGAB generations, generated tokens and elapsed time share the episode limits. Equal ceilings do not imply equal actual spending.",
        "intervention": "Only react_egab receives the optional ask_egab interface, its own persistent episode conversation, and bounded post-reply normalization/repetition feedback; original host actions, fallbacks, terminal scoring and actor weights are shared.",
        "interface_format": "event-driven-v7: the original native prompt passes through unchanged until the first collaboration request; after that, brief instructions and prior exchanges precede the native transcript; the latest EGAB reply and concrete-command requirement are repeated immediately before the generation boundary; EGAB is consulted after four thought-only turns, repeated identical public action outcomes, or at the final eight actor calls; automatic check-ins include up to four recent main-agent outputs; after a reply, commands that would normalize to the just-repeated action or cannot be resolved are rejected for up to four total actor calls; normalization preview preserves the host's raw-then-stripped order",
        "egab_auto_triggers": {"consecutive_thinks": AUTO_HELP_THINK_STREAK,
                               "identical_action_observations": AUTO_HELP_REPEAT_ACTIONS,
                               "remaining_actor_calls": AUTO_HELP_REMAINING_CALLS,
                               "max_stagnation_checkins": 1, "max_budget_checkins": 1},
        "egab_post_reply_action_required": True,
        "egab_post_reply_max_actor_calls": POST_HELP_MAX_ACTOR_CALLS,
        "egab_post_reply_immediate_retries": POST_HELP_MAX_ACTOR_CALLS - 1,
        "online_sft": False, "online_demo_updates": False,
    }
    schedule = [{"task": task["id"], "arm": arm} for task in plan["tasks"] for arm in ARMS]
    random.Random(plan["seed"]).shuffle(schedule)
    plan["schedule"] = schedule
    write_new(out / "plan.json", plan)
    return plan


def verify_inputs(plan):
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
    def __init__(self, generation):
        self.generation = generation
        self.model = generation.plan["model"]

    def generate(self, messages, *, timeout):
        prompt = self.generation.tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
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

    def _stagnation_reason(self):
        if self.consecutive_thinks >= AUTO_HELP_THINK_STREAK:
            return "The main agent has produced consecutive thought-only turns without an environment action."
        if self._repeated_action() is not None:
            return "The same public environment action produced the same observation repeatedly."
        return None

    def _repeated_action(self):
        recent = [item for item in self.session.history if item.get("kind") == "main_observation"][-AUTO_HELP_REPEAT_ACTIONS:]
        if (len(recent) == AUTO_HELP_REPEAT_ACTIONS
                and len({json.dumps((item.get("action"), item.get("observation")), sort_keys=True)
                         for item in recent}) == 1):
            return recent[-1].get("action")
        return None

    @staticmethod
    def _with_tail_instruction(prompt, instruction):
        """Put the newest instruction at the actual continuation point."""
        body = prompt.rstrip()
        marker = body[-1:] if body.endswith(">") else ""
        if marker:
            body = body[:-1].rstrip()
        return body + "\n" + instruction.strip() + ("\n>" if marker else "")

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
        recent_outputs = [{"actor_call": item["actor_call"], "text": item["text"],
                           "verified": False} for item in self.recent_outputs[-AUTO_HELP_RECENT_OUTPUTS:]]
        context = {
            "automatic_trigger": trigger,
            "actor_calls_used": self._actor_calls(),
            "actor_calls_remaining": max(0, self.max_actor_calls - self._actor_calls()),
            "recent_main_agent_outputs": recent_outputs,
            "recent_main_agent_outputs_note": (
                "Model-generated and unverified; use only to understand the main agent's stated reasoning, "
                "not as evidence that an action occurred or an object state is true."
            ),
        }
        before = len(self.generation.calls)
        reply = self.session.ask(question, context=context)
        self.exchanges.append({"question": question, "trigger": trigger, "context": context,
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
                notes = json.dumps(self.exchanges, ensure_ascii=False)[-6000:]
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
                actor_prompt = self._with_tail_instruction(actor_prompt, tail_instruction)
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
                    actor_prompt = self._with_tail_instruction(actor_prompt, retry_instruction)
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
            context = {"recent_main_agent_outputs": [
                {"actor_call": item["actor_call"], "text": item["text"], "verified": False}
                for item in self.recent_outputs[-AUTO_HELP_RECENT_OUTPUTS:]],
                "recent_main_agent_outputs_note": (
                    "Model-generated and unverified; public environment actions and observations in the "
                    "conversation history remain the evidence of what occurred."
                )}
            reply = self.session.ask(question, reply_to=pending["reply_id"] if pending else None,
                                     context=context)
            self.exchanges.append({"question": question, "trigger": "voluntary", "context": context,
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
              "attention": "sdpa; cuDNN SDP disabled in both arms", "local_only": True})
    builder, config = host.environment_builder(plan)
    write_new(out / "environment-config.json", config)
    prompts = json.loads((pilot / "sag-upstream/prompots/alfworld_3prompts_1.json").read_text())
    ns = host.load_upstream().namespace
    ns["GATE_CFG"]["enable"] = ns["SFT_CFG"]["enable"] = ns["DEMO_CFG"]["enable"] = False
    tasks = {task["id"]: task for task in plan["tasks"]}
    rows = []
    for index, scheduled in enumerate(plan["schedule"], 1):
        task, arm = tasks[scheduled["task"]], scheduled["arm"]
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
            if arm == "react_egab":
                session = EGAB(SupportModel(generation), config=CollaborationConfig(
                    max_steps=plan["egab_max_steps_per_ask"], max_model_calls=plan["egab_max_model_calls"],
                    timeout=plan["egab_timeout_per_ask"])).start(observation,
                    task_id=task["id"], task_group_id=task["id"], environment_id="alfworld-public-v1")
            tracked = observed_environment(host, env, generation, plan, session)
            tracked.info = info
            if session is not None:
                # Inspect the same normalization as the frozen host, without
                # exposing its admissible-action list to either model.
                def resolve_action(candidate):
                    return resolve_host_action(candidate, ns["get_valid_actions"](tracked.info),
                                               ns["canonicalize_action"])

                actor = CooperatingActor(generation, session, plan["egab_max_requests"],
                                         plan["max_actor_calls"], resolve_action=resolve_action)
            ns["env"], ns["decision_logs"] = tracked, []
            ns["llm"] = actor.complete if actor else generation
            key = host.FAMILY_KEYS[task["family"]]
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
                   "trace": trace, "model_calls": calls, "upstream_trajectory": trajectory,
                   "egab_exchanges": actor.exchanges if actor else [], "egab_report": report,
                   "egab_events": session.events if session else []}
        write_new(out / f"{task['id']}--{arm}.json", receipt)
        rows.append(row)
        print(f"[{index}/{len(plan['schedule'])}] END {task['id']} {arm}: "
              f"won={row['success']} steps={row['steps']} calls={len(calls)} "
              f"egab={row['egab_calls']} seconds={row['seconds']:.1f} limit={row['limit_reason']} error={error}", flush=True)
        if error:
            raise RuntimeError(f"Infrastructure error saved in {task['id']}--{arm}.json")
    write_new(out / "rows.json", rows)
    return analyze(out)


def analyze(out):
    plan = json.loads((out / "plan.json").read_text())
    rows, receipts = [], {}
    for scheduled in plan["schedule"]:
        key = (scheduled["task"], scheduled["arm"])
        receipt = json.loads((out / f"{key[0]}--{key[1]}.json").read_text())
        row, calls, trace = receipt["row"], receipt["model_calls"], receipt["trace"]
        assert key == (row["task"], row["arm"]) and not row["error"]
        assert row["success"] == any(x["won"] and x["within_wall_budget"] for x in trace)
        assert row["steps"] == len(trace) <= plan["native_step_limit"]
        assert row["model_calls"] == len(calls) <= plan["max_generation_calls_per_episode"]
        assert row["actor_calls"] == sum(c["role"] == "actor" for c in calls) <= plan["max_actor_calls"]
        assert row["egab_calls"] == sum(c["role"] == "egab" for c in calls) <= plan["egab_max_model_calls"]
        assert row["generated_tokens"] == sum(c["generated_tokens"] for c in calls) <= plan["max_generated_tokens"]
        assert row["prompt_tokens"] == sum(c["prompt_tokens"] for c in calls)
        assert row["egab_requests"] == len(receipt["egab_exchanges"]) <= plan["egab_max_requests"]
        assert row["egab_auto_requests"] == sum(item.get("trigger") != "voluntary" for item in receipt["egab_exchanges"])
        assert row["egab_voluntary_requests"] == sum(item.get("trigger") == "voluntary" for item in receipt["egab_exchanges"])
        exchanges = receipt["egab_exchanges"]
        assert all(item.get("trigger") in ("voluntary", "stagnation", "low_actor_budget") for item in exchanges)
        assert sum(item["trigger"] == "stagnation" for item in exchanges) <= 1
        assert sum(item["trigger"] == "low_actor_budget" for item in exchanges) <= 1
        for item in exchanges:
            context = item["context"]
            recent = context["recent_main_agent_outputs"]
            assert len(recent) <= AUTO_HELP_RECENT_OUTPUTS
            assert all(x["verified"] is False and len(x["text"]) <= AUTO_HELP_OUTPUT_MAX_CHARS for x in recent)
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
            assert all(item.get("reason") in ("not_resolvable", "repeats_same_action_and_observation")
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
            observed = [e for e in receipt["egab_events"] if e["event"] == "main_observation"]
            assert [(e["action"], e["observation"]) for e in observed] == [(r["action"], r["observation"]) for r in trace]
        rows.append(row)
        receipts[key] = receipt
    assert rows == json.loads((out / "rows.json").read_text())
    assert len(receipts) == len(plan["tasks"]) * len(ARMS)
    for task in plan["tasks"]:
        assert receipts[(task["id"], ARMS[0])]["initial_observation"] == receipts[(task["id"], ARMS[1])]["initial_observation"]
    summary = {}
    for arm in ARMS:
        subset = [row for row in rows if row["arm"] == arm]
        summary[arm] = {"successes": sum(row["success"] for row in subset), "episodes": len(subset),
            **{f"mean_{key}": statistics.mean(row[key] for row in subset) for key in
               ("model_calls", "actor_calls", "egab_calls", "egab_requests", "prompt_tokens", "generated_tokens", "steps", "seconds")}}
    wins = sum(receipts[(t["id"], ARMS[1])]["row"]["success"] and not receipts[(t["id"], ARMS[0])]["row"]["success"] for t in plan["tasks"])
    losses = sum(receipts[(t["id"], ARMS[0])]["row"]["success"] and not receipts[(t["id"], ARMS[1])]["row"]["success"] for t in plan["tasks"])
    n = wins + losses
    pvalue = min(1.0, 2 * sum(math.comb(n, k) for k in range(min(wins, losses) + 1)) / 2 ** n)
    result = {"status": "ok", "scope": plan["scope"], "arms": summary,
              "paired": {"egab_wins": wins, "egab_losses": losses, "ties": len(plan["tasks"]) - n,
                         "exact_mcnemar_p": pvalue}, "receipts_verified": len(rows)}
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
    parser.add_argument("--tasks", nargs="+", help="Optional task IDs for a diagnostic smoke campaign")
    args = parser.parse_args(argv)
    if args.freeze:
        if args.pilot_root is None:
            parser.error("--freeze requires --pilot-root")
        result = freeze(args.pilot_root, args.out, task_ids=args.tasks)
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
