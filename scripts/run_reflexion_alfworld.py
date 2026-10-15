#!/usr/bin/env python3
"""Reflexion (faithful) on ALFWorld - Reflexion's headline interactive dataset.

Reflexion (Shinn et al., NeurIPS 2023, arXiv 2303.11366) reports ALFWorld 134/134 with Reflexion
against 109/134 for its ReAct baseline, using the `eval_out_of_distribution` (valid_unseen) split
of the 134 ALFWorld games. This driver reuses that split, the same text interface, and the same
binary task-completion reward.

  react           : one episode, ReAct-style thought/action loop (Reflexion's base agent)
  reflexion       : up to `trials` episodes of the same game; each failed episode is followed by
                    a self-reflection stored in a short memory and prepended to the next episode
  reflexion_egab  : the same loop plus the EGAB diagnostic channel, which turns the agent's own
                    failed episode into a briefing: the actions that changed nothing, the actions
                    it repeated, and the task-relevant objects it never interacted with

The EGAB channel is derived from the agent's *own* trace and the task text. No oracle state, no
plan, and no reference trajectory is ever shown - the agent is told what its own episode actually
did, which is what raw ReAct history fails to surface.

Runs under the ALFWorld virtualenv (textworld + alfworld), with ALFWORLD_DATA pointing at the
extracted `json_2.1.1_json` release.
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import random
import re
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from egab_llm_client import chat  # noqa: E402
def _think_extra() -> dict:
    """Disable the model's thinking channel unless EGAB_THINK=1.

    With thinking on, glm-flash spends the entire completion budget on `reasoning` and returns an
    empty `content`; on the newest LeetCode Hard statements that happens at every size up to the
    32k cap, so every call fails. This mirrors the SciCode driver's flag.
    """
    on = str(os.environ.get("EGAB_THINK", "0")).strip().lower() not in ("", "0", "no", "false", "off")
    return {"chat_template_kwargs": {"enable_thinking": on}}


def _chat(messages, **kwargs):
    kwargs.setdefault("extra_body", _think_extra())
    return chat(messages, **kwargs)


DEFAULT_CFG = ROOT / "plan/egab-reflexion-20261013/alfworld/base_config.yaml"
ALFWORLD_DATA = os.environ.get("ALFWORLD_DATA",
                               "/run/determined/workdir/home/egab_work/alfworld-data")

SYSTEM = (
    "You are an agent acting in a text-based household. At every turn reply with exactly two "
    "lines:\nThought: <one sentence of reasoning>\n"
    "Action: <one command, copied verbatim from the admissible commands>"
)

REFLECT_SYSTEM = (
    "You are reflecting on a failed episode so that the next attempt completes the task. Be "
    "specific about what you failed to do. Three lines at most."
)

_TASK = re.compile(r"Your task is to:\s*(.+?)\s*$", re.I | re.M)
_ACTION = re.compile(r"^\s*Action\s*:\s*(.+?)\s*$", re.I | re.M)
_SEE = re.compile(r"[Yy]ou see\s+(.+?)\.", re.S)
_HISTORY_TURNS = 12
MAX_STEPS = 40


# --------------------------------------------------------------------------------------
# environment
# --------------------------------------------------------------------------------------

def build_env(cfg, game_file: str):
    import textworld
    import textworld.gym
    from alfworld.agents.environment.alfred_tw_env import AlfredDemangler, AlfredInfos

    infos = textworld.EnvInfos(won=True, admissible_commands=True, extras=["gamefile"])
    env_id = textworld.gym.register_games(
        [game_file], infos, batch_size=1, asynchronous=True,
        max_episode_steps=MAX_STEPS,
        wrappers=[AlfredDemangler(shuffle=False), AlfredInfos])
    return textworld.gym.make(env_id)


def game_files(cfg, limit: int, seed: int) -> list[str]:
    from alfworld.agents.environment import get_environment

    probe = dict(cfg)
    probe["dataset"] = dict(cfg["dataset"])
    probe["dataset"]["num_eval_games"] = 0
    env = get_environment(cfg["env"]["type"])(probe, train_eval="eval_out_of_distribution")
    files = sorted(env.game_files)
    if limit and limit < len(files):
        files = sorted(random.Random(seed).sample(files, limit))
    return files


def first(obs) -> str:
    return obs[0] if isinstance(obs, (list, tuple)) else str(obs)


# --------------------------------------------------------------------------------------
# prompting and parsing
# --------------------------------------------------------------------------------------

def task_text(observation: str) -> str:
    match = _TASK.search(observation)
    return match.group(1).strip() if match else ""


def parse_action(text: str, admissible: list[str]) -> str:
    found = _ACTION.findall(text)
    raw = (found[-1] if found else text.strip().splitlines()[-1]).strip().strip("`*")
    lowered = {a.lower(): a for a in admissible}
    if raw.lower() in lowered:
        return lowered[raw.lower()]
    guess = difflib.get_close_matches(raw.lower(), list(lowered), n=1, cutoff=0.75)
    if guess:
        return lowered[guess[0]]
    return raw


def build_prompt(goal: str, observation: str, admissible: list[str], history: list,
                 memory: str) -> str:
    parts = [f"## Task\n\n{goal}", f"## Current observation\n\n{observation}"]
    if history:
        lines = []
        for past_obs, past_act in history[-_HISTORY_TURNS:]:
            lines.append(f"> Action: {past_act}\n{past_obs.strip()}")
        parts.append("## Earlier in this episode\n\n" + "\n\n".join(lines))
    parts.append("## Admissible commands\n\n" + "\n".join(f"- {a}" for a in admissible))
    if memory:
        parts.append("## Notes from earlier failed attempts\n" + memory)
    parts.append("Reply with `Thought:` then `Action:`.")
    return "\n\n".join(parts)


# --------------------------------------------------------------------------------------
# EGAB evidence
# --------------------------------------------------------------------------------------

_OBJECT = re.compile(r"^\s*([a-z]+ \d+)\s*$")


def seen_objects(observations: list[str]) -> set[str]:
    objects: set[str] = set()
    for observation in observations:
        for block in _SEE.findall(observation):
            for item in re.split(r",| and ", block):
                item = item.strip().lower()
                if _OBJECT.match(item):
                    objects.add(item)
    return objects


def task_objects(goal: str, objects: set[str]) -> list[str]:
    """Objects the task text names and the agent has actually seen in this episode."""
    nouns = {w.lower() for w in re.findall(r"[a-z]+", goal)}
    return sorted(o for o in objects if o.rsplit(" ", 1)[0] in nouns)


def egab_evidence(goal: str, actions: list[str], observations: list[str]) -> str:
    """Briefing distilled from the agent's own failed episode. No oracle state is used."""
    unchanged, repeated = [], []
    counts = Counter(actions)
    for action, count in counts.most_common():
        if count > 1:
            repeated.append(f"`{action}` x{count}")
    for action, after in zip(actions, observations[1:]):
        if "Nothing happens" in after:
            unchanged.append(action)
    objects = seen_objects(observations)
    relevant = task_objects(goal, objects)
    touched = [o for o in relevant if any(o in a.lower() for a in actions)]
    untouched = [o for o in relevant if o not in touched]
    lines = [
        "EGAB diagnostic feedback. The episode ended without the task being completed. This is a "
        "summary of what your own episode actually did - no hidden state or reference plan is "
        "shown.",
        f"- you took {len(actions)} actions over {len(observations)} observations",
        f"- {len(set(actions))} of them were distinct",
    ]
    if repeated:
        lines.append("- you repeated: " + ", ".join(repeated[:5]))
    if unchanged:
        lines.append("- these actions changed nothing at all: "
                     + ", ".join(f"`{a}`" for a in dict.fromkeys(unchanged[:5])))
    if untouched:
        lines.append("- the task names these objects, you saw them, and you never picked them up "
                     "or used them: " + ", ".join(untouched[:6]))
    if not unchanged and not repeated and not untouched:
        lines.append("- no action was wasted; the task may have been abandoned before finishing")
    return "\n".join(lines)


# --------------------------------------------------------------------------------------
# the loop
# --------------------------------------------------------------------------------------

def run_episode(env, arm: str, memory: str, model: str, temperature: float,
                max_tokens: int) -> dict:
    obs, info = env.reset()
    observation = first(obs)
    goal = task_text(observation)
    actions: list[str] = []
    observations = [observation]
    history: list[tuple[str, str]] = []
    won = bool(info["won"][0])
    error = ""
    for _ in range(MAX_STEPS):
        admissible = list(info["admissible_commands"][0])
        prompt = build_prompt(goal, observation, admissible, history, memory)
        try:
            reply = _chat([{"role": "system", "content": SYSTEM},
                          {"role": "user", "content": prompt}],
                         model=model, max_tokens=max_tokens, temperature=temperature)
        except Exception as exc:  # noqa: BLE001
            error = f"{type(exc).__name__}: {exc}"
            break
        action = parse_action(reply["text"], admissible)
        history.append((observation, action))
        actions.append(action)
        obs, _scores, dones, info = env.step([action])
        observation = first(obs)
        observations.append(observation)
        if bool(info["won"][0]):
            won = True
        if bool(dones[0]):
            break
    return {"won": won, "steps": len(actions), "actions": actions,
            "observations": observations, "goal": goal, "error": error}


def run_game(game_file: str, cfg, arm: str, trials: int, model: str, temperature: float,
             max_tokens: int) -> dict:
    env = build_env(cfg, game_file)
    memory = ""
    records = []
    for trial in range(trials):
        episode = run_episode(env, arm, memory, model, temperature, max_tokens)
        record = {"trial": trial + 1, "won": episode["won"], "steps": episode["steps"],
                  "actions": episode["actions"], "error": episode["error"]}
        records.append(record)
        if episode["won"] or arm == "react":
            break
        if episode["error"]:
            break
        user = (f"The task was:\n\n{episode['goal']}\n\nYou failed: the episode ended after "
                f"{episode['steps']} actions without completing the task.\n\n"
                + (egab_evidence(episode["goal"], episode["actions"], episode["observations"])
                   + "\n\n" if arm == "reflexion_egab" else "")
                + "Write the reflection.")
        try:
            ref = _chat([{"role": "system", "content": REFLECT_SYSTEM},
                        {"role": "user", "content": user}],
                       model=model, max_tokens=min(max_tokens, 512), temperature=temperature)
        except Exception:  # noqa: BLE001
            break
        memory = ref["text"].strip()[:1200]
        record["reflection"] = memory
    won = any(r["won"] for r in records)
    result = {"task_id": f"alfworld/{Path(game_file).parent.name}", "game_file": game_file,
              "arm": arm, "n_trials": len(records), "solved": won,
              "first_trial_solved": bool(records and records[0]["won"]),
              "records": records}
    try:
        env.close()
    except Exception:  # noqa: BLE001
        pass
    return result


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True, choices=["react", "reflexion", "reflexion_egab"])
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--config", default=str(DEFAULT_CFG))
    ap.add_argument("--trials", type=int, default=3)
    ap.add_argument("--limit", type=int, default=40)
    ap.add_argument("--model", default="glm-flash")
    ap.add_argument("--temperature", type=float, default=0.6)
    ap.add_argument("--max-tokens", type=int, default=512)
    ap.add_argument("--seed", type=int, default=20261013)
    args = ap.parse_args()

    import yaml

    cfg = yaml.safe_load(open(args.config))
    cfg["general"]["use_cuda"] = False
    files = game_files(cfg, args.limit, args.seed)

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    out = outdir / f"runs_alfworld_{args.arm}.jsonl"
    done = set()
    if out.exists():
        for line in out.open():
            try:
                row = json.loads(line)
            except Exception:
                pass
            else:
                if not any(rec.get("error") for rec in row.get("records", [])):
                    done.add(row["task_id"])
    print(f"[alfworld/{args.arm}] {len(files)} games, {len(done)} already done", flush=True)
    with out.open("a") as fh:
        for game_file in files:
            task_id = f"alfworld/{Path(game_file).parent.name}"
            if task_id in done:
                continue
            started = time.time()
            try:
                rec = run_game(game_file, cfg, args.arm, args.trials, args.model,
                               args.temperature, args.max_tokens)
            except Exception as exc:  # noqa: BLE001
                print(f"[alfworld/{args.arm}] {task_id} CRASH {type(exc).__name__}: {exc}",
                      flush=True)
                continue
            rec["elapsed_s"] = round(time.time() - started, 1)
            fh.write(json.dumps(rec) + "\n")
            fh.flush()
            print(f"[alfworld/{args.arm}] {task_id} won={rec['solved']} "
                  f"trials={rec['n_trials']} steps={rec['records'][-1]['steps']} "
                  f"{rec['elapsed_s']}s", flush=True)


if __name__ == "__main__":
    main()
