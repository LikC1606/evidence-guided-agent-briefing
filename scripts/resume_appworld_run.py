"""Recover inference request failures in a frozen AppWorld run."""
from argparse import ArgumentParser, Namespace
from concurrent.futures import ThreadPoolExecutor, as_completed
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
from threading import local

from appworld_chat import open_chat, recoverable_inference_error


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def completed_steps(path):
    if not path.is_file():
        return []
    with path.open("rb") as stream:
        return [json.loads(line) for line in stream if line.endswith(b"\n")]


def live_outputs(steps):
    for step in steps:
        if not (step["from_reference"] or step.get("from_model_replay")):
            yield step
        if verification := step.get("verification"):
            yield from verification["rounds"]


def recover(source, driver, out, jobs, timeout):
    config = read_json(source / "run.json")
    if sha256(driver.read_bytes()).hexdigest() != config["driver_sha256"]:
        raise ValueError("Runner differs from the original run manifest")
    rows = read_json(source / "results.json")
    task_ids = config["task_ids"]
    if [row["task_id"] for row in rows] != task_ids or len(set(task_ids)) != len(task_ids):
        raise ValueError("Results do not cover the original run in manifest order")
    failures = [r for r in rows if "error" in r]
    if not failures or any(not recoverable_inference_error(r["error"]) for r in failures):
        raise ValueError("Recovery requires a terminal run with only timeouts or context rejections")

    for key in ("prompt", "root"):
        config[key] = Path(config[key])
    config["reference"] = [Path(path) for path in config["reference"]]
    if config.get("model_replay"):
        config["model_replay"] = Path(config["model_replay"])
    template = config["prompt"].read_text(encoding="utf-8")
    data = config["root"] / "data"
    split = data / "datasets" / f"{config['split']}.txt"
    if (sha256(template.encode()).hexdigest() != config["prompt_sha256"]
            or sha256(split.read_bytes()).hexdigest() != config["split_sha256"]
            or (data / "version.txt").read_text().strip() != config["data_version"]):
        raise ValueError("The original prompt or data split has changed")

    spec = spec_from_file_location("frozen_appworld_driver", driver)
    runner = module_from_spec(spec)
    spec.loader.exec_module(runner)
    if config.get("omit_react_example"):
        template = runner.omit_react_example(template)
    elif config.get("compact_react_example"):
        template = runner.compact_react_example(template)
    if config.get("effective_prompt_sha256", config["prompt_sha256"]) != sha256(template.encode()).hexdigest():
        raise ValueError("The effective prompt differs from the original run")
    call_model = runner.model_call
    prompt_messages = getattr(runner, "prompt_messages", None)
    record_step = getattr(runner, "record_step", None)
    urlopen = runner.urllib.request.urlopen
    state = local()

    def check_legacy_trace():
        # Earlier frozen drivers flush each completed row directly.
        recorded = completed_steps(state.trace)
        state.preserved = min(len(recorded), len(state.saved))
        if recorded[:state.preserved] != state.saved[:state.preserved]:
            raise RuntimeError("Archived trajectory diverged during replay")

    def remember_initial_prompt(*args, **kwargs):
        messages = prompt_messages(*args, **kwargs)
        state.initial = messages
        return messages

    def reuse_model_response(args, messages, **kwargs):
        if record_step is None:
            check_legacy_trace()
        saved = next(state.outputs, None)
        if saved is not None:
            for _ in range(saved.get("discarded_history_pairs", 0)):
                kwargs["on_trim"]()
            return saved["response"], saved["usage"], saved["finish_reason"]
        if state.preserved != len(state.saved):
            raise RuntimeError("Replay reached live inference before the archived prefix ended")
        state.live_calls += 1
        state.prefix_size = None
        if "prefix_size" not in kwargs and prompt_messages is not None:
            count = len(state.initial)
            state.prefix_size = count if messages[:count] == state.initial else 1
        return call_model(args, messages, **kwargs)

    def check_then_record(trace, record, progress):
        saved = next(state.steps, None)
        if saved is not None and saved != record:
            raise RuntimeError(f"Archived trajectory diverged at step {record['step']}")
        state.preserved += saved is not None
        return record_step(trace, record, progress)

    def request_with_timeout(request, **kwargs):
        if state.prefix_size is not None:
            return open_chat(request, urlopen, prefix_size=state.prefix_size, timeout=timeout)
        return urlopen(request, **(kwargs | {"timeout": timeout}))

    runner.model_call = reuse_model_response
    if prompt_messages is not None:
        runner.prompt_messages = remember_initial_prompt
    if record_step is not None:
        runner.record_step = check_then_record
    runner.urllib.request.urlopen = request_with_timeout
    out.mkdir(parents=True)
    runner.write_json(out / "run.json", read_json(source / "run.json") | {
        "out": str(out), "jobs": jobs,
        "recovery": {"source_run": str(source), "inference_timeout_seconds": timeout},
    })
    args = Namespace(**(config | {"out": out, "docs": runner.public_api_docs(data)}))
    combined = {}
    for row in rows:
        if "error" not in row:
            task = row["task_id"]
            case = source / task
            if row != read_json(case / "summary.json") or not (case / "score.json").is_file():
                raise ValueError(f"Missing original native grade for {task}")
            (out / task).symlink_to(case, target_is_directory=True)
            combined[task] = row

    def resume(row):
        task = row["task_id"]
        prior = source / task
        try:
            saved = completed_steps(prior / "trajectory.jsonl")
            state.saved = saved
            state.trace = out / task / "trajectory.jsonl"
            state.steps = iter(saved)
            state.outputs = live_outputs(saved)
            state.live_calls = state.preserved = 0
            result = runner.solve(args, task, template)
            if record_step is None:
                check_legacy_trace()
            if state.preserved != len(saved) or next(state.outputs, None) is not None:
                raise RuntimeError("Recovery ended before the archived prefix")
            runner.write_json(out / task / "resume.json", {
                "prior_case": str(prior), "preserved_steps": state.preserved,
                "new_inference_requests": state.live_calls,
            })
        except Exception as exc:
            result = {"task_id": task, "error": f"{type(exc).__name__}: {exc}"}
            (out / task).mkdir(exist_ok=True)
            runner.write_json(out / task / "error.json", result)
        return result

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        for future in as_completed([pool.submit(resume, row) for row in failures]):
            row = future.result()
            combined[row["task_id"]] = row
            print(json.dumps(row), flush=True)
    runner.write_json(out / "results.json", [combined[task] for task in task_ids])
    return any("error" in row for row in combined.values())


def main():
    parser = ArgumentParser(description=__doc__)
    for name in ("source", "driver", "out"):
        parser.add_argument("--" + name, required=True, type=lambda value: Path(value).resolve())
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--timeout", type=int, default=900, help="HTTP response timeout in seconds")
    args = parser.parse_args()
    if args.jobs < 1 or args.timeout < 1:
        parser.error("Jobs and timeout must be positive")
    raise SystemExit(recover(args.source, args.driver, args.out, args.jobs, args.timeout))


if __name__ == "__main__":
    main()
