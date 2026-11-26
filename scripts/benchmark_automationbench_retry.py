"""Continue AutomationBench's archived 7B agent after the shared retry adviser speaks."""

import argparse
import asyncio
from collections import Counter
import json
import os
from pathlib import Path
import subprocess

from automationbench.clients import RetryingOpenAIChatCompletionsClient
from automationbench.domains import PUBLIC_DOMAINS, get_domain_dataset
from automationbench.rubric import create_rubric, partial_credit, task_completed_correctly
from automationbench.schema.world import WorldState
from verifiers.types import ClientConfig, Response, ResponseMessage, ToolCall, Usage

from scripts.benchmark_automationbench_baseline import (
    BASE_URL, BENCHMARK_COMMIT, CHECKPOINT_SHA256, CONTEXT, MAX_TURNS, MODEL, SAMPLING,
    RECEIPT_ADVISERS, RetryAutomationBenchEnv, comparison, model_service, read, receipt_adviser, retry_note, run_episode,
    save, saved_messages, source_hashes, task_key,
)
from scripts.benchmark_automationbench_evidence import digest
from scripts.retry_feedback import RetryFeedback


def archived_turns(record):
    turns = []
    for message in record["completion"]:
        if message["role"] == "assistant":
            turns.append((message, []))
        elif message["role"] == "tool":
            turns[-1][1].append(message)
    return turns


def archived_calls(message):
    return [ToolCall.model_validate_json(value) for value in message.get("tool_calls", [])]


def first_trigger(turns, feedback=retry_note, adviser_factory=RetryFeedback, *, prompt=()):
    adviser = receipt_adviser(adviser_factory, prompt)
    for turn, (message, receipts) in enumerate(turns[:-1], 1):
        calls = {call.id: call for call in archived_calls(message)}
        for position, receipt in enumerate(receipts, 1):
            ref = f"{turn}.{position}"
            note = feedback(adviser, calls[receipt["tool_call_id"]], receipt["content"], turn=turn, ref=ref)
            if note:
                return turn, ref, note
    return None


class PrefixClient(RetryingOpenAIChatCompletionsClient):
    """Replay actor outputs only after verifying each exact native input prefix."""

    def __init__(self, live, prompt, turns, prefix):
        self.live = live
        self.prompt = [*prompt]
        self.turns = turns
        self.prefix = prefix

    async def get_response(self, *, prompt, model, tools, sampling_args, state):
        index = len(state["trajectory"])
        if index >= self.prefix:
            if index == self.prefix:
                original = self.prompt[-len(self.turns[index - 1][1]):]
                actual = saved_messages(prompt)
                checked = list(actual)
                for i in range(len(actual) - len(original), len(actual)):
                    text = actual[i]["content"].split("\n\nEGAB advisory: ", 1)[0]
                    checked[i] = {**actual[i], "content": text}
                if checked != self.prompt or not state["_egab_events"]:
                    raise ReplayMismatch("Native tool receipts diverged from the archive at the trigger.")
            return await self.live.get_response(prompt=prompt, model=model, tools=tools,
                                                sampling_args=sampling_args, state=state)

        if saved_messages(prompt) != self.prompt:
            raise ReplayMismatch(f"Native prompt differs from the archive at replay turn {index + 1}.")
        assistant, receipts = self.turns[index]
        calls = archived_calls(assistant)
        self.prompt.extend([{**assistant, "tool_calls": [call.model_dump() for call in calls]}, *receipts])
        return Response(
            id=f"archive-{index + 1}", created=0, model=model,
            usage=Usage(prompt_tokens=0, completion_tokens=0, total_tokens=0, reasoning_tokens=0),
            message=ResponseMessage(content=assistant.get("content"), tool_calls=calls,
                                    finish_reason="tool_calls", is_truncated=False),
        )


class ReplayMismatch(ValueError):
    """The archived actor cannot resume safely on the reconstructed simulator state."""


async def main(args):
    if subprocess.check_output(["git", "-C", args.upstream, "rev-parse", "HEAD"], text=True).strip() != BENCHMARK_COMMIT:
        raise ValueError("Use the pinned AutomationBench checkout.")
    if subprocess.check_output(["git", "-C", args.upstream, "status", "--porcelain"]):
        raise ValueError("Use the unmodified AutomationBench checkout.")
    reference = json.loads((args.reference / "manifest.json").read_text())
    expected = dict(benchmark_commit=BENCHMARK_COMMIT, model=MODEL, sampling=SAMPLING, endpoint=BASE_URL,
                    context=CONTEXT, max_turns=MAX_TURNS, physical_gpu=0, full_public_suite=True)
    if (any(reference[key] != value for key, value in expected.items())
            or reference["checkpoint"]["files_sha256"] != CHECKPOINT_SHA256):
        raise ValueError("Reference and live model contracts differ.")
    args.out.mkdir(parents=True, exist_ok=True)
    datasets = {domain: get_domain_dataset(domain) for domain in PUBLIC_DOMAINS}
    tasks = {task_key(domain, row): (domain, row) for domain, dataset in datasets.items() for row in dataset}
    if len(tasks) != 600 or set(tasks) != set(reference["tasks"]):
        raise ValueError("Reference and current task lists differ.")
    triggers = {}
    for key in reference["tasks"]:
        trial = read(args.reference / "baseline" / f"{key}.json.gz")
        if trigger := first_trigger(archived_turns(trial), *RECEIPT_ADVISERS[args.feedback], prompt=trial["prompt"]):
            triggers[key] = trigger
    save(args.out / "triggers.json", triggers)
    print(f"{len(triggers)}/{len(tasks)} archived workflows reached a trigger with a turn remaining.", flush=True)
    if args.audit_only:
        return
    service = model_service()
    if service != reference["service"]:
        raise ValueError("Reference and live inference services differ.")
    manifest = {**expected, "reference": str(args.reference.resolve()), "service": service, "feedback": args.feedback,
                "sources": {**source_hashes(), "retry_feedback.py": digest(Path(__file__).with_name("retry_feedback.py")),
                            "capability_feedback.py": digest(Path(__file__).with_name("capability_feedback.py")),
                            "effect_feedback.py": digest(Path(__file__).with_name("effect_feedback.py")),
                            "tool_argument_feedback.py": digest(Path(__file__).with_name("tool_argument_feedback.py")),
                            Path(__file__).name: digest(Path(__file__))},
                "jobs": args.jobs}
    manifest_path = args.out / "manifest.json"
    manifest["sources"]["source_discovery_feedback.py"] = digest(Path(__file__).with_name("source_discovery_feedback.py"))
    if manifest_path.exists() and manifest != json.loads(manifest_path.read_text()):
        raise ValueError("Use a fresh output directory after changing the experiment.")
    save(manifest_path, manifest)
    envs = {domain: RetryAutomationBenchEnv(dataset, create_rubric(), toolset="api", max_turns=MAX_TURNS,
                                            feedback=args.feedback)
            for domain, dataset in datasets.items()}
    out = args.out / "retry"
    out.mkdir(exist_ok=True)
    os.environ["EGAB_AUTOMATIONBENCH_LOCAL_KEY"] = "local"
    client = RetryingOpenAIChatCompletionsClient(
        ClientConfig(api_key_var="EGAB_AUTOMATIONBENCH_LOCAL_KEY", api_base_url=BASE_URL))
    work = iter(triggers)
    completed = Counter()
    unmatched = {}

    async def worker():
        for key in work:
            path = out / f"{key}.json.gz"
            if path.exists():
                completed["cached"] += 1
                continue
            domain, row = tasks[key]
            source = read(args.reference / "baseline" / f"{key}.json.gz")
            prefix, ref, note = triggers[key]
            replay = PrefixClient(client, source["prompt"], archived_turns(source), prefix)
            try:
                record = await run_episode(envs[domain], replay, row)
            except ReplayMismatch as error:
                unmatched[key] = str(error)
                continue
            if record["task_contract"] != source["task_contract"] or record["egab_events"][0]["ref"] != ref:
                raise ValueError(f"Task or trigger fingerprint mismatch on {key}.")
            if record["egab_events"][0]["note"] != note:
                raise ValueError(f"Trigger note mismatch on {key}.")
            record["archived_model_turns"] = prefix
            record["new_prompt_tokens"] = record["result"].pop("prompt_tokens")
            record["new_completion_tokens"] = record["result"].pop("completion_tokens")
            save(path, record)
            completed["new"] += 1
            if sum(completed.values()) % 10 == 0:
                print(f"{dict(completed)} continuations saved.", flush=True)

    try:
        await asyncio.gather(*(worker() for _ in range(args.jobs)))
    finally:
        await client.close()
    save(args.out / "unmatched.json", unmatched)
    rows = []
    for key, (domain, row) in tasks.items():
        if key in unmatched:
            continue
        original = read(args.reference / "baseline" / f"{key}.json.gz")
        revised = read(out / f"{key}.json.gz") if key in triggers else original
        state = await envs[domain].setup_state(row)
        for record in (original, revised):
            if record["task_contract"] != state["_task_contract_sha256"]:
                raise ValueError(f"Task contract mismatch on {key}.")
            state["world"] = WorldState.model_validate(record["end_state"])
            stats = record["result"]
            if not (stats["partial_credit"] == partial_credit(state)
                    and stats["passed"] == task_completed_correctly(state)
                    and record["assertions"] == state["_assertion_results"]):
                raise ValueError(f"Native regrade mismatch on {key}.")
        # The archive stores token totals, not the exact token cost of its replayed prefix.
        # Exclude total tokens from the paired estimate; keep actual continuation usage separately.
        pair = {"id": key, "domain": domain}
        for name, record in (("original", original), ("redesigned", revised)):
            pair[name] = {**record["result"], "prompt_tokens": 0, "completion_tokens": 0}
        rows.append(pair)
    report = comparison(rows)
    for arm in ("original", "redesigned"):
        report[arm].pop("prompt_tokens")
        report[arm].pop("completion_tokens")
    report.update(full_suite_tasks=len(tasks), triggered=len(triggers), replay_mismatches=len(unmatched),
                  native_grades_recomputed=2 * len(rows), continuations=dict(completed))
    save(args.out / "results.json", report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", required=True)
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--jobs", type=int, default=24)
    parser.add_argument("--feedback", choices=RECEIPT_ADVISERS, default="retry")
    parser.add_argument("--audit-only", action="store_true")
    asyncio.run(main(parser.parse_args()))
