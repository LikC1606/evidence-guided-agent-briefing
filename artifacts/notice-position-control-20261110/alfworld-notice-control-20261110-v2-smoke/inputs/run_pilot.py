"""A bounded ALFWorld pilot using the pinned SAG author's episode functions.

Both arms freeze the actor and disable online demonstration/SFT updates. This is
an inference-policy development experiment, not a full SAG reproduction.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import random
import re
import shutil
import statistics
import sys
import time
from collections import deque
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent
FAMILY_KEYS = {
    "pick_and_place": "put", "look_at_obj": "examine",
    "pick_clean_then_place": "clean", "pick_heat_then_place": "heat",
    "pick_cool_then_place": "cool", "pick_two_obj": "puttwo",
}
REVIEW_PROMPT = """You are reviewing a household agent's next decision.
Use only the task and observations below. In at most 60 words state:
1) the evidence established; 2) evidence still missing; 3) one useful next action.
Do not invent observations. Give a short note, not a final task-success claim.
TASK AND INITIAL OBSERVATION:
{initial}
RECENT EXECUTED ACTIONS AND OBSERVATIONS:
{history}
PROPOSED ACTION:
{action}
CURRENT VALID ACTIONS:
{admissible}
REVIEW NOTE:
"""


class EpisodeLimit(RuntimeError):
    pass


class EpisodeFinished(RuntimeError):
    pass


def check_deadline(deadline: Optional[float]) -> None:
    if deadline is not None and time.monotonic() > deadline:
        raise EpisodeLimit("episode wall-time budget reached")


def sha256(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def load_upstream() -> SimpleNamespace:
    """Load definitions only: never execute upstream's model or benchmark startup."""
    import torch
    from difflib import get_close_matches

    path = ROOT / "sag-upstream" / "SAG_alfworld.py"
    tree = ast.parse(path.read_text(), filename=str(path))
    constants = {"SURFACE_NAMES", "CONTAINER_NAMES", "GATE_CFG", "CRITIC_STEP_PROMPT",
                 "DEMO_CFG", "SUCCESS_DEMOS", "SFT_CFG", "prefixes"}
    nodes = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            nodes.append(node)
        elif isinstance(node, ast.Assign) and all(isinstance(t, ast.Name) and t.id in constants for t in node.targets):
            nodes.append(node)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id in constants:
            nodes.append(node)
    namespace = dict(globals(), torch=torch, get_close_matches=get_close_matches,
                     decision_logs=[], success_steps_list=[], success_trajectories=[],
                     failure_trajectories=[], TOTAL_PROMPT_TOKENS=0, TOTAL_GEN_TOKENS=0)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), namespace)
    return SimpleNamespace(namespace=namespace)


def environment_builder(plan: dict):
    import yaml
    from alfworld.agents.environment import get_environment
    from alfworld.info import ALFRED_PDDL_PATH, ALFRED_TWL2_PATH

    logic = ROOT / "data" / "logic"
    logic.mkdir(exist_ok=True)
    for source, name in [(ALFRED_PDDL_PATH, "alfred.pddl"), (ALFRED_TWL2_PATH, "alfred.twl2")]:
        if not (logic / name).exists():
            shutil.copyfile(source, logic / name)
    config = yaml.safe_load((ROOT / "upstream-base-config.yaml").read_text())
    for key, value in config["dataset"].items():
        if isinstance(value, str):
            config["dataset"][key] = value.replace("$ALFWORLD_DATA", str(ROOT / "data"))
    config["logic"] = {"domain": str(logic / "alfred.pddl"), "grammar": str(logic / "alfred.twl2")}
    config["general"]["use_cuda"] = False  # TextWorld itself uses CPU.
    config["general"]["random_seed"] = 42
    config["dagger"]["training"]["max_nb_steps_per_episode"] = plan["native_step_limit"]
    config["rl"]["training"]["max_nb_steps_per_episode"] = plan["native_step_limit"]
    return get_environment(config["env"]["type"])(config, train_eval=plan["train_eval"]), config


class TrackedEnvironment:
    def __init__(self, env, max_steps: int, deadline: Optional[float] = None):
        self.env = env
        self.max_steps = max_steps
        self.trace = []
        self.info = None
        self.deadline = deadline

    @property
    def success(self):
        return any(row["won"] and row.get("within_wall_budget", True) for row in self.trace)

    def step(self, actions):
        if self.trace and self.trace[-1]["done"]:
            raise EpisodeFinished("native environment is already terminal")
        check_deadline(self.deadline)
        if len(self.trace) >= self.max_steps:
            raise EpisodeLimit("native environment step cap reached")
        result = self.env.step(actions)
        observations, rewards, dones, info = result
        self.info = info
        self.trace.append({"action": actions[0], "observation": observations[0],
                           "reward": float(rewards[0]), "done": bool(dones[0]),
                           "won": bool(info.get("won", [False])[0]),
                           "within_wall_budget": self.deadline is None or time.monotonic() <= self.deadline})
        check_deadline(self.deadline)
        return result


class DecisionReview:
    """Transient review before placement/use, or once per eight decisions.

    ALFWorld exposes a terminal binary reward, so the second trigger is an
    eight-decision interval without terminal reward, not dense-score progress.
    The actor retains control; review is injected into exactly one re-ask.
    """

    def __init__(self, generate, initial: str, tracked: TrackedEnvironment, canonicalize):
        self.generate = generate
        self.initial = initial
        self.tracked = tracked
        self.canonicalize = canonicalize
        self.decisions = 0
        self.last_review = 0
        self.commit_reviews = 0
        self.interval_reviews = 0
        self.notes = []

    def complete(self, prompt: str, stop=None, max_new_tokens: int = 100) -> str:
        action = self.generate(prompt, stop=stop, max_new_tokens=max_new_tokens, role="actor")
        self.decisions += 1
        if action.lower().startswith("think:"):
            return action
        info = self.tracked.info or {}
        admissible = info.get("admissible_commands", [[]])
        if admissible and isinstance(admissible[0], list):
            admissible = admissible[0]
        executable = self.canonicalize(action, admissible) or action
        commit = bool(re.match(r"^(put|move|drop|use)\s", executable, re.IGNORECASE))
        kind = None
        if commit and self.commit_reviews < 4:
            kind = "commit"
        elif self.decisions - self.last_review >= 8 and self.interval_reviews < 4:
            kind = "interval"
        if kind is None:
            return action
        history = "\n".join(f"{x['action']} -> {x['observation']}" for x in self.tracked.trace)[-12000:]
        note = self.generate(REVIEW_PROMPT.format(initial=self.initial, history=history,
                             action=action, admissible="\n".join(admissible)),
                             stop=[], max_new_tokens=200, role="reviewer")
        note = " ".join(note.split()[:60])[:700]
        self.last_review = self.decisions
        if kind == "commit":
            self.commit_reviews += 1
        else:
            self.interval_reviews += 1
        if not note:
            return action
        reask = prompt + (f"\nREVIEW NOTE: {note}\n"
                          "If evidence is missing, gather it before committing. "
                          "Choose exactly one next action.\n>")
        revised = self.generate(reask, stop=stop, max_new_tokens=max_new_tokens, role="reask")
        self.notes.append({"decision": self.decisions, "kind": kind, "note": note,
                           "proposed": action, "reasked": revised})
        return revised or action


def delimiter_stopping(tokenizer, prompt_length, delimiters):
    """Stop batch-one greedy decoding once text already discarded by SAG starts.

    SAG returns only the first line even when generation continues for 100
    tokens. This shared host optimization preserves that returned text.
    """
    from transformers import StoppingCriteria, StoppingCriteriaList

    class StopAtDelimiter(StoppingCriteria):
        def __call__(self, input_ids, scores, **kwargs):
            generated = tokenizer.decode(input_ids[0, prompt_length:], skip_special_tokens=True)
            return any(value in generated for value in delimiters)

    return StoppingCriteriaList([StopAtDelimiter()]) if delimiters else StoppingCriteriaList()


class LocalGeneration:
    def __init__(self, model, tokenizer, plan: dict):
        self.model, self.tokenizer, self.plan = model, tokenizer, plan
        self.calls = []
        self.started = time.monotonic()
        self.deadline = self.started + self.plan["wall_seconds_per_episode"]

    def __call__(self, prompt: str, stop=None, max_new_tokens: int = 100, role: str = "actor") -> str:
        import torch
        if len(self.calls) >= self.plan["max_generation_calls_per_episode"]:
            raise EpisodeLimit("model generation call cap reached")
        check_deadline(self.deadline)
        inputs = self.tokenizer(prompt, return_tensors="pt").to(self.model.device)
        begin = time.monotonic()
        with torch.inference_mode():
            output = self.model.generate(**inputs, max_new_tokens=max_new_tokens, do_sample=False,
                                         pad_token_id=self.tokenizer.eos_token_id,
                                         stopping_criteria=delimiter_stopping(self.tokenizer, inputs["input_ids"].shape[1], stop),
                                         max_time=max(0.001, self.deadline - time.monotonic()))
        tokens = output[0, inputs["input_ids"].shape[1]:]
        text = self.tokenizer.decode(tokens, skip_special_tokens=True)
        self.calls.append({"role": role, "prompt_tokens": inputs["input_ids"].shape[1],
                           "generated_tokens": len(tokens), "seconds": time.monotonic() - begin,
                           "prompt": prompt, "raw_response": text})
        check_deadline(self.deadline)
        for delimiter in stop or []:
            index = text.find(delimiter)
            if index >= 0:
                text = text[:index]
                break
        return text.strip()


def preflight(plan: dict, out: Path) -> None:
    builder, config = environment_builder(plan)
    records = []
    for task in plan["tasks"]:
        path = ROOT / "data" / task["gamefile"]
        assert sha256(path) == task["sha256"]
        assert "/valid_seen/" in str(path)
        builder.game_files = [str(path)]
        env = builder.init_env(batch_size=1)
        try:
            observations, info = env.reset()
            assert Path(info["extra.gamefile"][0]).resolve() == path.resolve()
            assert "Your task is to:" in observations[0]
            records.append({"id": task["id"], "family": task["family"],
                            "admissible_actions": len(info["admissible_commands"][0]),
                            "initial_observation_sha256": hashlib.sha256(observations[0].encode()).hexdigest()})
        finally:
            env.close()
    output = {"status": "passed", "model_calls": 0, "episodes_reset": len(records),
              "plan_sha256": sha256(ROOT / "pilot-plan.json"), "records": records,
              "effective_config": config}
    out.write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps({"preflight": "passed", "episodes_reset": len(records), "model_calls": 0}), flush=True)


def run(plan: dict, out: Path, limit_tasks: Optional[int], verify_scoring: bool) -> None:
    import torch
    import transformers
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from sag_scoring import ambiguity_from_logps, original_score_actions

    # PyTorch 2.11's cuDNN SDPA rebuilds plans for changing decode lengths.
    # Use the same SDPA Flash/Efficient kernels in both arms and all forwards.
    torch.backends.cuda.enable_cudnn_sdp(False)
    assert plan["max_decisions"] == 29, "Pinned author loop has exactly 29 actor decisions"
    assert plan["repeats"] == 1, "This pilot implements one frozen pass"
    for task in plan["tasks"]:
        assert sha256(ROOT / "data" / task["gamefile"]) == task["sha256"]
    model_path = (ROOT / "model-path.txt").read_text().strip()
    pinned_files = [x for x in json.loads((ROOT / "hf-pinned-tree.json").read_text())
                    if x["path"].endswith(".safetensors")]
    for item in pinned_files:
        assert sha256(Path(model_path) / item["path"]) == item["lfs"]["oid"], item["path"]
    out.mkdir(exist_ok=False)
    tokenizer = AutoTokenizer.from_pretrained(model_path, local_files_only=True)
    model = AutoModelForCausalLM.from_pretrained(model_path, local_files_only=True,
                                                torch_dtype=torch.float16, attn_implementation="sdpa").to("cuda:0").eval()
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token_id = tokenizer.eos_token_id
    ns = load_upstream().namespace
    ns.update(model=model, tokenizer=tokenizer, device="cuda:0")
    ns["SFT_CFG"]["enable"] = False
    ns["DEMO_CFG"]["enable"] = False
    builder, config = environment_builder(plan)
    prompts = json.loads((ROOT / "sag-upstream/prompots/alfworld_3prompts_1.json").read_text())
    def task_prompt(task):
        key = FAMILY_KEYS[task["family"]]
        return ("Interact with a household environment to solve a task. Here are two base examples.\n"
                + prompts[f"react_{key}_1"] + prompts[f"react_{key}_0"] + "\nHere is the task.\n")

    if verify_scoring:
        # Reference forwards and warm-up are outside all measured episodes.
        task = plan["tasks"][0]
        builder.game_files = [str(ROOT / "data" / task["gamefile"])]
        env = builder.init_env(batch_size=1)
        try:
            observations, info = env.reset()
            observation = "\n".join(observations[0].split("\n\n")[1:])
            prefix = task_prompt(task) + observation + "\n>"
            actions = info["admissible_commands"][0]
            values = original_score_actions(model, tokenizer, prefix, actions, "cuda:0")
            reference = ns["compute_ambiguity_signals"](prefix, actions)
            measured = ambiguity_from_logps(values)
            errors = [abs(a - b) for a, b in zip(measured, reference)]
            parity = {"candidates": len(actions), "serial_logps": values,
                      "max_absolute_signal_error": max(errors),
                      "upstream_signals": reference, "serial_signals": measured,
                      "tolerance": 1e-6, "passed": max(errors) <= 1e-6,
                      "scoring": "Author serial full forward; row-wise fp32 log_softmax",
                      "outside_episode_timing": True}
            (out / "scoring-parity.json").write_text(json.dumps(parity, indent=2) + "\n")
            if not parity["passed"]:
                raise RuntimeError(f"Author serial scoring parity failed: {parity}")
            print(f"Actual model scoring parity passed: {len(actions)} actions; max error={max(errors):.6f}", flush=True)
            # Check the common early-stop path against author's full generation
            # before any measured episode, using fixed task/critic prefixes.
            generation_parity = []
            for suffix in ("", " look\nNothing happens.\n>", " think: I should inspect the room.\nOK.\n>"):
                inputs = tokenizer(prefix + suffix, return_tensors="pt").to(model.device)
                length = inputs["input_ids"].shape[1]
                kwargs = dict(max_new_tokens=100, do_sample=False, pad_token_id=tokenizer.eos_token_id)
                with torch.inference_mode():
                    full = model.generate(**inputs, **kwargs)[0, length:]
                    early = model.generate(**inputs, **kwargs,
                        stopping_criteria=delimiter_stopping(tokenizer, length, ["\n"]))[0, length:]
                full_text = tokenizer.decode(full, skip_special_tokens=True).split("\n", 1)[0].strip()
                early_text = tokenizer.decode(early, skip_special_tokens=True).split("\n", 1)[0].strip()
                generation_parity.append({"suffix": suffix, "full_response_first_line": full_text,
                    "early_response_first_line": early_text, "full_generated_tokens": len(full),
                    "early_generated_tokens": len(early), "passed": full_text == early_text})
            (out / "generation-parity.json").write_text(json.dumps(generation_parity, indent=2) + "\n")
            assert all(x["passed"] for x in generation_parity), "Common delimiter stopping changed actor response"
            print("Common first-line generation parity passed: 3 fixed prefixes", flush=True)
        finally:
            env.close()
    schedule = [(task, arm) for task in plan["tasks"][:limit_tasks] for arm in plan["arms"]]
    random.Random(plan["seed"]).shuffle(schedule)
    (out / "plan.json").write_text(json.dumps({"pilot": plan, "effective_config": config,
        "schedule": [{"task": t["id"], "arm": a} for t, a in schedule],
        "model_path": model_path, "model_weights": pinned_files,
        "candidate_scoring": "author serial full forward (shared cache rejected by FP16 parity check)",
        "generation_stopping": "Both arms stop once the configured delimiter appears; verified first-line equivalence before episodes",
        "attention_backend": "sdpa; cuDNN SDP disabled in both arms after profile showed repeated graph-plan builds",
        "runtime": {"python": sys.version, "torch": torch.__version__,
                    "transformers": transformers.__version__, "image": os.environ.get("EGAB_RUNTIME_IMAGE")},
        "code_sha256": {p.name: sha256(p) for p in [ROOT / "run_pilot.py", ROOT / "sag_scoring.py",
                       ROOT / "sag-upstream/SAG_alfworld.py", ROOT / "upstream-base-config.yaml"]}}, indent=2) + "\n")
    rows = []
    for index, (task, arm) in enumerate(schedule, 1):
        seed = int(hashlib.sha256(task["id"].encode()).hexdigest()[:8], 16)
        random.seed(seed)
        torch.manual_seed(seed)
        builder.game_files = [str(ROOT / "data" / task["gamefile"])]
        env = builder.init_env(batch_size=1)
        observations, info = env.reset()
        assert Path(info["extra.gamefile"][0]).resolve() == (ROOT / "data" / task["gamefile"]).resolve()
        observation = "\n".join(observations[0].split("\n\n")[1:])
        generation = LocalGeneration(model, tokenizer, plan)
        tracked = TrackedEnvironment(env, plan["native_step_limit"], generation.deadline)
        tracked.info = info
        ns["env"] = tracked
        ns["decision_logs"] = []
        scoring = []

        def signals(prefix, admissible):
            check_deadline(generation.deadline)
            begin = time.monotonic()
            values = original_score_actions(model, tokenizer, prefix, admissible, "cuda:0")
            scoring.append({"candidates": len(admissible), "seconds": time.monotonic() - begin})
            check_deadline(generation.deadline)
            return ambiguity_from_logps(values)

        ns["compute_ambiguity_signals"] = signals
        ns["GATE_CFG"]["enable"] = arm == "sag_frozen"
        review = DecisionReview(generation, observation, tracked, ns["canonicalize_action"])
        if arm == "egab_review":
            ns["llm"] = review.complete
        else:
            def native_llm(prompt, stop=None, max_new_tokens=100):
                return generation(prompt, stop=stop, max_new_tokens=max_new_tokens,
                                  role="critic" if max_new_tokens == 400 else "actor")
            ns["llm"] = native_llm
        key = FAMILY_KEYS[task["family"]]
        prompt = task_prompt(task)
        started = time.monotonic()
        error = None
        limit_reason = None
        try:
            won, trajectory, steps, _ = ns["alfworld_run"](prompt, to_print=False, ob=observation,
                info=info, episode_name=task["id"], split=plan["train_eval"], task_key=key)
        except EpisodeLimit as exc:
            won, trajectory = tracked.success, None
            limit_reason = str(exc)
        except EpisodeFinished:
            won, trajectory = tracked.success, None
        except Exception as exc:
            won, trajectory = False, None
            error = f"{type(exc).__name__}: {exc}"
        finally:
            env.close()
        # Native ALFWorld receipts are authoritative, including helper terminations.
        won = tracked.success
        row = {"task": task["id"], "family": task["family"], "arm": arm,
               "success": bool(won), "steps": len(tracked.trace),
               "model_calls": len(generation.calls),
               "prompt_tokens": sum(x["prompt_tokens"] for x in generation.calls),
               "generated_tokens": sum(x["generated_tokens"] for x in generation.calls),
               "critic_calls": sum(x["role"] in ("critic", "reviewer") for x in generation.calls),
               "gate_evaluations": len(scoring), "gate_seconds": sum(x["seconds"] for x in scoring),
               "seconds": time.monotonic() - started, "error": error, "limit_reason": limit_reason}
        receipt = {"row": row, "initial_observation": observation, "trace": tracked.trace,
                   "upstream_trajectory": trajectory, "model_calls": generation.calls,
                   "notes": review.notes, "gate_log": ns["decision_logs"], "scoring": scoring}
        (out / f"{task['id']}--{arm}.json").write_text(json.dumps(receipt, indent=2) + "\n")
        rows.append(row)
        (out / "rows.json").write_text(json.dumps(rows, indent=2) + "\n")
        print(f"[{index}/{len(schedule)}] {task['id']} {arm}: success={bool(won)} "
              f"steps={row['steps']} calls={row['model_calls']} seconds={row['seconds']:.1f} "
              f"error={error} limit={limit_reason}", flush=True)
        if error:
            raise RuntimeError(f"Infrastructure error; inspect saved receipt: {error}")
    summary = {}
    for arm in plan["arms"]:
        subset = [row for row in rows if row["arm"] == arm]
        summary[arm] = {"successes": sum(x["success"] for x in subset), "episodes": len(subset),
                        **{f"mean_{key}": statistics.mean(x[key] for x in subset)
                           for key in ["steps", "model_calls", "prompt_tokens", "generated_tokens", "seconds", "critic_calls", "gate_seconds"]}}
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--limit-tasks", type=int)
    parser.add_argument("--verify-scoring", action="store_true")
    args = parser.parse_args()
    if args.preflight == args.run:
        parser.error("Choose exactly one of --preflight and --run")
    plan = json.loads((ROOT / "pilot-plan.json").read_text())
    if args.preflight:
        preflight(plan, args.out)
    else:
        run(plan, args.out, args.limit_tasks, args.verify_scoring)


if __name__ == "__main__":
    main()
