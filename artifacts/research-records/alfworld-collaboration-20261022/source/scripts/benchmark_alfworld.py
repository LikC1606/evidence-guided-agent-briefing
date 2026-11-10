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
HELP = """OPTIONAL COLLABORATION TOOL:
You remain responsible for choosing and executing household actions.
If you need information, troubleshooting, or help planning, you may output one
line: ask_egab: <your specific question>. This spends one of your actor turns.
EGAB sees only this task and your executed actions and observations. Its advice
is optional. If EGAB asks a question, you may gather observations using ordinary
actions, then answer with ask_egab: <the observed details>. You may also continue
without asking. A tool response is not evidence that an action was executed.
At most {requests} requests are available in this episode. When none remain,
choose an ordinary household action or think: <your own reasoning>.
"""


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


def freeze(pilot_root, out):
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
    plan = {
        "schema": "egab.alfworld.collaboration.v1", "arms": list(ARMS),
        "paper": previous["paper"], "upstream_commit": previous["upstream_commit"],
        "model": previous["model"], "model_revision": previous["model_revision"],
        "pilot_root": str(pilot_root), "input_hashes": {name: digest(pilot_root / name) for name in inputs},
        "source_hashes": source_hashes, "split": previous["split"],
        "train_eval": previous["train_eval"], "tasks": previous["tasks"],
        "seed": 20261022, "repeats": 1, "native_step_limit": 50,
        "max_actor_calls": 29, "max_generation_calls_per_episode": 45,
        "max_generated_tokens": 4500, "actor_max_new_tokens": 100,
        "egab_max_new_tokens": 256, "egab_max_model_calls": 8,
        "egab_max_steps_per_ask": 2, "egab_max_requests": 4,
        "wall_seconds_per_episode": 900, "egab_timeout_per_ask": 60,
        "scope": "Paired development comparison on previously exposed tasks; one greedy pass, no tuning or unseen-test claim",
        "information": "Original two public demonstrations and task observations. EGAB gets executed actions/observations only; no reward, won, game files, oracle, other episodes, memory bank, or environment tools.",
        "budget": "All actor calls including asking/reconsideration, EGAB generations, generated tokens and elapsed time share the episode limits. Equal ceilings do not imply equal actual spending.",
        "intervention": "Only react_egab receives the optional ask_egab interface and its own persistent episode conversation; original host actions, fallbacks, terminal scoring and actor weights are shared.",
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


class CooperatingActor:
    """Recognize a voluntary tool request; never choose an environment action."""

    def __init__(self, generation, session, max_requests):
        self.generation, self.session, self.max_requests = generation, session, max_requests
        self.exchanges = []

    def complete(self, prompt, stop=None, max_new_tokens=100):
        while True:
            remaining = max(0, self.max_requests - len(self.exchanges))
            notes = json.dumps(self.exchanges, ensure_ascii=False)[-6000:]
            current = prompt.removesuffix(">") + "\n" + HELP.format(requests=remaining)
            if self.exchanges:
                current += "YOUR EGAB CONVERSATION (advice, not executed actions):\n" + notes + "\n"
            action = self.generation(current + ">", stop=stop, max_new_tokens=max_new_tokens, role="actor")
            match = re.match(r"^(?:action:\s*)?ask_egab:\s*(.+)$", action, re.I)
            if not match:
                return action
            question = match.group(1).strip()
            if remaining <= 0:
                # The actor spent this turn on an unavailable request. Preserve
                # the original host's thought behavior instead of a random action.
                return "think: EGAB request limit reached; I must choose my next action."
            pending = self.session.pending_question
            before = len(self.generation.calls)
            reply = self.session.ask(question, reply_to=pending["reply_id"] if pending else None)
            self.exchanges.append({"question": question, "reply": reply.to_dict()})
            if getattr(self.generation, "limit_reason", None):
                raise BenchmarkLimit(self.generation.limit_reason)
            if any(call["status"] == "error" for call in self.generation.calls[before:]):
                raise RuntimeError("EGAB model inference failed; inspect the shared call ledger")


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
                actor = CooperatingActor(generation, session, plan["egab_max_requests"])
            tracked = observed_environment(host, env, generation, plan, session)
            tracked.info = info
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
    args = parser.parse_args(argv)
    if args.freeze:
        if args.pilot_root is None:
            parser.error("--freeze requires --pilot-root")
        result = freeze(args.pilot_root, args.out)
        print(json.dumps({"status": "frozen", "episodes": len(result["schedule"]), "plan": str(args.out / "plan.json")}))
    elif args.analyze:
        print(json.dumps(analyze(args.out), indent=2))
    else:
        if args.plan is None:
            parser.error("--preflight and --run require --plan")
        plan = json.loads(args.plan.read_text())
        result = preflight(plan, args.out) if args.preflight else run(plan, args.out)
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
