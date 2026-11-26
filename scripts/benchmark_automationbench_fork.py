"""Evaluate one receipt advisory from a shared, executed simulator state."""

import argparse
import asyncio
from contextvars import ContextVar
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess

from automationbench.clients import RetryingOpenAIChatCompletionsClient
from automationbench.domains import PUBLIC_DOMAINS, get_domain_dataset
from automationbench.runner import AutomationBenchEnv
from automationbench.rubric import create_rubric
from verifiers.types import ClientConfig, State

from scripts.benchmark_automationbench_baseline import (
    BASE_URL, BENCHMARK_COMMIT, MAX_TURNS, MODEL, RECEIPT_ADVISERS, SAMPLING,
    comparison, model_service, read, receipt_adviser, run_episode, save, saved_messages, task_key,
)
from scripts.benchmark_automationbench_evidence import digest
from scripts.benchmark_automationbench_retry import archived_turns, first_trigger


class Checkpoint(Exception):
    def __init__(self, state, prompt, notes):
        self.state = state
        self.prompt = prompt
        self.notes = notes


class ForkingEnv(AutomationBenchEnv):
    def __init__(self, *args, feedback, **kwargs):
        super().__init__(*args, **kwargs)
        self.feedback, self.adviser_factory = RECEIPT_ADVISERS[feedback]
        self.resume = ContextVar("resume", default=None)

    async def setup_state(self, state, **kwargs):
        if resumed := self.resume.get():
            branch, prompt = resumed
            branch["_resume_prompt"] = prompt
            return branch
        state = await super().setup_state(state, **kwargs)
        state["_receipt_adviser"] = receipt_adviser(self.adviser_factory, saved_messages(state["prompt"]))
        state["_egab_events"] = []
        return state

    async def get_prompt_messages(self, state):
        if "_resume_prompt" in state:
            return state.pop("_resume_prompt")
        return await super().get_prompt_messages(state)

    async def env_response(self, messages, state, **kwargs):
        responses = await super().env_response(messages, state, **kwargs)
        if "_receipt_adviser" not in state:
            return responses
        turn = len(state["trajectory"])
        calls = {call.id: call for call in messages[-1].tool_calls}
        state["_pending_notes"] = []
        for position, response in enumerate(responses, 1):
            call = calls[response.tool_call_id]
            ref = f"{turn}.{position}"
            note = self.feedback(state["_receipt_adviser"], call, response.content, turn=turn, ref=ref)
            if note:
                state["_pending_notes"].append(dict(
                    via="retry_advisory", name=call.name, ref=ref, note=note,
                    tool_call_id=response.tool_call_id,
                ))
        return responses

    async def get_model_response(self, state, prompt, **kwargs):
        if notes := state.pop("_pending_notes", []):
            # The tool batch has executed. Keep one copy of the actual state and
            # independently copy it for each native rollout continuation.
            keep = {key: value for key, value in state.items()
                    if key not in {"usage", "usage_tracker", "_receipt_adviser"}}
            snapshot = deepcopy(keep, {id(state["client"]): state["client"]})
            raise Checkpoint(snapshot, deepcopy(prompt), notes)
        return await super().get_model_response(state, prompt, **kwargs)

    async def continue_from(self, point, client, row, *, advise):
        branch = State(deepcopy(point.state, {id(client): client}))
        for step in branch["trajectory"]:
            self.increment_state_usage_from_response(branch, step["response"])
        prompt = deepcopy(point.prompt)
        if advise:
            by_id = {note["tool_call_id"]: note for note in point.notes}
            for message in reversed(prompt):
                if message.role != "tool":
                    break
                if note := by_id.pop(message.tool_call_id, None):
                    message.content += "\n\nEGAB advisory: " + note["note"]
            if by_id:
                raise ValueError("Checkpoint message no longer contains the trigger receipt.")
            branch["_egab_events"] = point.notes
        token = self.resume.set((branch, prompt))
        try:
            return await run_episode(self, client, row)
        finally:
            self.resume.reset(token)


async def main(args):
    def git(*command):
        return subprocess.check_output(["git", "-C", str(args.upstream), *command], text=True).strip()

    if git("rev-parse", "HEAD") != BENCHMARK_COMMIT or git("status", "--porcelain"):
        raise ValueError("Use the pinned unmodified benchmark.")
    reference = json.loads((args.reference / "manifest.json").read_text())
    if any(reference.get(key) != value for key, value in dict(
        benchmark_commit=BENCHMARK_COMMIT, model=MODEL, sampling=SAMPLING,
        endpoint=BASE_URL, max_turns=MAX_TURNS, physical_gpu=0, full_public_suite=True,
    ).items()):
        raise ValueError("Reference model and benchmark settings differ.")
    args.out.mkdir(parents=True, exist_ok=True)
    triggers = {}
    for key in reference["tasks"]:
        archived = read(args.reference / "baseline" / f"{key}.json.gz")
        if trigger := first_trigger(archived_turns(archived), *RECEIPT_ADVISERS[args.feedback],
                                    prompt=archived["prompt"]):
            triggers[key] = trigger
    print(f"{len(triggers)}/{len(reference['tasks'])} archived tasks eligible.", flush=True)
    save(args.out / "archived-triggers.json", triggers)
    service = model_service()
    if service != reference["service"]:
        raise ValueError("Reference and running inference services differ.")
    datasets = {domain: get_domain_dataset(domain) for domain in PUBLIC_DOMAINS}
    tasks = {task_key(domain, row): (domain, row)
             for domain, dataset in datasets.items() for row in dataset}
    if len(tasks) != 600 or set(tasks) != set(reference["tasks"]):
        raise ValueError("Native task set differs from the full archive.")
    manifest = dict(reference=str(args.reference.resolve()), feedback=args.feedback, service=service,
                    sources={path.name: digest(path) for path in Path(__file__).parent.glob("*feedback.py")})
    manifest["sources"][Path(__file__).name] = digest(Path(__file__))
    for name in ("benchmark_automationbench_baseline.py", "benchmark_automationbench_retry.py"):
        manifest["sources"][name] = digest(Path(__file__).with_name(name))
    manifest_path = args.out / "manifest.json"
    if manifest_path.exists() and json.loads(manifest_path.read_text()) != manifest:
        raise ValueError("Use a fresh output directory after changing the experiment.")
    save(manifest_path, manifest)
    envs = {domain: ForkingEnv(dataset, create_rubric(), toolset="api", max_turns=MAX_TURNS,
                               feedback=args.feedback) for domain, dataset in datasets.items()}
    os.environ["EGAB_AUTOMATIONBENCH_LOCAL_KEY"] = "local"
    client = RetryingOpenAIChatCompletionsClient(
        ClientConfig(api_key_var="EGAB_AUTOMATIONBENCH_LOCAL_KEY", api_base_url=BASE_URL))
    rows = []
    work = iter(triggers)

    async def worker():
        for key in work:
            path = args.out / f"{key}.json.gz"
            if path.exists():
                record = read(path)
            else:
                domain, row = tasks[key]
                env = envs[domain]
                try:
                    native = await run_episode(env, client, row)
                except Checkpoint as point:
                    raw, advised = await asyncio.gather(
                        env.continue_from(point, client, row, advise=False),
                        env.continue_from(point, client, row, advise=True),
                    )
                    record = dict(model=MODEL, id=key, domain=domain,
                                  checkpoint=dict(turn=len(point.state["trajectory"]),
                                                  prompt=saved_messages(point.prompt), notes=point.notes,
                                                  world_sha256=digest_world(point.state["world"])),
                                  original=raw, redesigned=advised)
                else:
                    record = dict(model=MODEL, id=key, domain=domain, checkpoint=None,
                                  original=native, redesigned=native)
                archived = read(args.reference / "baseline" / f"{key}.json.gz")
                if any(record[arm]["task_contract"] != archived["task_contract"]
                       for arm in ("original", "redesigned")):
                    raise ValueError(f"Task contract changed on {key}.")
                save(path, record)
            rows.append({"id": key, "domain": record["domain"],
                         "original": record["original"]["result"], "redesigned": record["redesigned"]["result"],
                         "triggered": record["checkpoint"] is not None})
            print(f"{len(rows)}/{len(triggers)} tasks saved.", flush=True)

    try:
        await asyncio.gather(*(worker() for _ in range(args.jobs)))
    finally:
        await client.close()
    matched = sorted((row for row in rows if row["triggered"]), key=lambda row: row["id"])
    save(args.out / "results.json", dict(
        full_archive=len(tasks), archived_triggers=len(triggers), live_triggers=len(matched),
        all_reexecuted=comparison(sorted(rows, key=lambda row: row["id"])) if rows else None,
        matched=comparison(matched) if matched else None,
    ))


def digest_world(world):
    import hashlib

    return hashlib.sha256(world.model_dump_json().encode()).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", required=True, type=Path)
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--feedback", required=True, choices=RECEIPT_ADVISERS)
    parser.add_argument("--jobs", type=int, default=12)
    asyncio.run(main(parser.parse_args()))
