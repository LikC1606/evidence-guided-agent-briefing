#!/usr/bin/env python3
"""Continue a frozen selective AppWorld comparison on two identical replicas."""

from argparse import ArgumentParser, Namespace
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
from threading import local
from urllib.request import urlopen

from appworld_chat import open_chat, recoverable_inference_error
from resume_appworld_run import completed_steps, live_outputs, read_json


ARMS = {"guided": "react", "selective-status": "commit-status",
        "selective-pagination": "commit-pagination"}
PAGINATION_INSTRUCTION_ARMS = {"guided": "react", "commit-page-check": "commit-page-check",
                               "commit-page-check-receipt": "commit-page-check-receipt"}
PAGE_HISTORY = "commit-page-check-history"


def review_arms(pagination_instruction, history_digest):
    if history_digest is not None:
        return PAGINATION_INSTRUCTION_ARMS | {PAGE_HISTORY: PAGE_HISTORY}
    return PAGINATION_INSTRUCTION_ARMS if pagination_instruction else ARMS


def save(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def check_or_save(path, expected):
    if path.is_file():
        if read_json(path) != expected:
            raise ValueError(f"Frozen continuation metadata changed: {path}")
    else:
        save(path, expected)


def graded_row(case, task):
    row = read_json(case / "summary.json")
    score = read_json(case / "score.json")
    if (row["task_id"] != task or score["task_id"] != task or "error" in row
            or any(row[key] != value for key, value in score.items())):
        raise ValueError(f"Inconsistent native grade for {task}")
    return row


def file_digests(case):
    return {name: sha256((case / name).read_bytes()).hexdigest()
            for name in ("trajectory.jsonl", "summary.json", "score.json") if (case / name).is_file()}


def source_archive(source, tasks, *, pagination_driver_sha256=None, page_history_sha256=None):
    archive = {"path": str(source), "run_sha256": sha256((source / "run.json").read_bytes()).hexdigest()}
    rows = None
    if pagination_driver_sha256 is not None:
        raw_results = (source / "results.json").read_bytes()
        rows = json.loads(raw_results)
        if [row["task_id"] for row in rows] != tasks or any("error" in row for row in rows):
            raise ValueError("Pagination instruction requires a complete graded Guided ReAct archive")
        archive.update(pagination_driver_sha256=pagination_driver_sha256,
                       results_sha256=sha256(raw_results).hexdigest())
    if page_history_sha256 is not None:
        archive["page_history_sha256"] = page_history_sha256
    files = {}
    for index, task in enumerate(tasks):
        case = source / task
        row = graded_row(case, task) if (case / "summary.json").is_file() else None
        if rows is not None and (row != rows[index] or not (case / "trajectory.jsonl").is_file()
                                 or not (case / "task.json").is_file()):
            raise ValueError(f"Missing or changed Guided ReAct episode for {task}")
        if case.is_dir():
            digests = files[task] = file_digests(case)
            if rows is not None:
                digests["task.json"] = sha256((case / "task.json").read_bytes()).hexdigest()
    archive["cases"] = files
    return archive


def assemble_results(destination):
    """Validate the durable episode records before replacing any aggregate."""
    archive = read_json(destination / "source-archive.json")
    pagination_driver_sha256 = archive.get("pagination_driver_sha256")
    page_history_sha256 = archive.get("page_history_sha256")
    pagination_instruction = pagination_driver_sha256 is not None
    arms = review_arms(pagination_instruction, page_history_sha256)
    source = Path(archive["path"])
    prior = read_json(source / "run.json")
    tasks = prior["task_ids"]
    if source_archive(source, tasks, pagination_driver_sha256=pagination_driver_sha256,
                      page_history_sha256=page_history_sha256) != archive:
        raise ValueError("The original episode archive changed after migration")
    routes = read_json(destination / "inference-routing.json")
    endpoints = read_json(destination / "guided" / "run.json")["inference_replicas"]
    assigned = assign_replicas(tasks, source, pagination_instruction=pagination_instruction)
    if routes != {task: endpoints[assigned[task]] for task in tasks}:
        raise ValueError("The replica routing differs from the frozen assignment")
    report = Counter(archived_guided_grades=0, preserved_guided_prefixes=0,
                     context_retries=0, episodes_with_context_retries=0,
                     assigned_original=sum(value == 0 for value in assigned.values()),
                     assigned_replica=sum(value == 1 for value in assigned.values()))
    results = {}
    for arm, mode in arms.items():
        if pagination_instruction:
            run = read_json(destination / arm / "run.json")
            reference = [str(destination / "guided")] if arm != "guided" else []
            archived_digest = {"guided": prior["driver_sha256"], PAGE_HISTORY: page_history_sha256}.get(
                arm, pagination_driver_sha256)
            if (run["mode"] != mode or run["driver_sha256"] != archived_digest
                    or run["inference_replicas"] != endpoints or run["reference"] != reference
                    or run["review_on_page_gap"] != bool(reference)):
                raise ValueError(f"Frozen pagination settings differ for {arm}")
        rows = results[arm] = []
        for task in tasks:
            case = destination / arm / task
            rows.append(graded_row(case, task))
            if arm == "guided" and "summary.json" in archive["cases"].get(task, {}):
                if not case.is_symlink() or case.resolve() != (source / task).resolve():
                    raise ValueError(f"Archived grade was replaced for {task}")
                report["archived_guided_grades"] += 1
            else:
                execution = read_json(case / "execution.json")
                if execution["api_base"] != routes[task]:
                    raise ValueError(f"Inference route differs for {arm}/{task}")
                retries = execution.get("context_retries", 0)
                report.update(context_retries=retries, episodes_with_context_retries=bool(retries))
                trace = completed_steps(case / "trajectory.jsonl")
                replayed_steps = execution["replayed_steps"]
                if (not 0 <= replayed_steps <= len(trace)
                        or len(list(live_outputs(trace[replayed_steps:]))) != execution["fresh_model_responses"]):
                    raise ValueError(f"Fresh inference count differs for {arm}/{task}")
                if replayed_steps:
                    resumed = read_json(case / "resume.json")
                    previous = Path(resumed["source"])
                    attempts = destination / "partial-attempts" / arm / task
                    if (previous.parent != attempts and (arm != "guided" or previous != source / task)
                            or resumed["replayed_steps"] != replayed_steps
                            or trace[:replayed_steps] != completed_steps(previous / "trajectory.jsonl")):
                        raise ValueError(f"Saved continuation prefix differs for {arm}/{task}")
                if arm == "guided" and task in archive["cases"]:
                    saved = completed_steps(source / task / "trajectory.jsonl")
                    if trace[:len(saved)] != saved:
                        raise ValueError(f"Original rollout prefix differs for {task}")
                    report["preserved_guided_prefixes"] += bool(saved)
    for arm, rows in results.items():
        save(destination / arm / "results.json", rows)
    save(destination / "replica-audit.json", dict(report))


def assign_replicas(tasks, source, *, pagination_instruction=False):
    if pagination_instruction:
        # Every archived task has the same two remaining arms.
        return {task: index % 2 for index, task in enumerate(tasks)}
    # A saved graded prefix needs only the two continuation arms.
    assigned = {}
    load = [0, 0]
    for task in tasks:
        case = source / task
        if case.exists():
            assigned[task] = 0
            load[0] += 2 if (case / "summary.json").is_file() else 3
    for task in tasks:
        if task not in assigned:
            replica = int(load[1] < load[0])
            assigned[task] = replica
            load[replica] += 3
    return assigned


def continue_run(source, driver_path, destination, endpoints, jobs, timeout, *, repair_blocked=False,
                 pagination_instruction=False, page_history_path=None):
    if page_history_path is not None and not pagination_instruction:
        raise ValueError("The history driver requires the pagination instruction policy")
    history_digest = sha256(page_history_path.read_bytes()).hexdigest() if page_history_path else None
    arms = review_arms(pagination_instruction, history_digest)
    prior = read_json(source / "run.json")
    paths = {key: Path(prior[key]) for key in ("root", "prompt")}
    data = paths["root"] / "data"
    split_file = data / "datasets" / (prior["split"] + ".txt")
    prompt = paths["prompt"].read_text(encoding="utf-8")
    tasks = split_file.read_text(encoding="utf-8").splitlines()
    driver_sha256 = sha256(driver_path.read_bytes()).hexdigest()
    if (prior["mode"] != "react" or prior["reference"] or prior["smoke"] or not prior["guided"]
            or prior["task_ids"] != tasks
            or len(set(tasks)) != len(tasks)
            or sha256(split_file.read_bytes()).hexdigest() != prior["split_sha256"]
            or sha256(prompt.encode()).hexdigest() != prior["prompt_sha256"]
            or (not pagination_instruction and (prior["api_base"] != endpoints[0]
                                                or driver_sha256 != prior["driver_sha256"]))
            or (data / "version.txt").read_text().strip() != prior["data_version"]):
        raise ValueError("The saved Guided ReAct configuration differs from this campaign")
    if pagination_instruction and any(prior.get(key) for key in (
        "task_id", "model_replay", "replay_only", "policy", "repair_empty_action", "review_on_page_gap",
        "merge_page_sizes", "page_cursors", "reuse_page_review", "reuse_observed_pages",
        "reuse_observed_details", "reuse_empty_page_tails", "write_recovery",
    )):
        raise ValueError("Pagination instruction requires the standard Guided ReAct policy")
    archive = source_archive(source, tasks, pagination_driver_sha256=driver_sha256 if pagination_instruction else None,
                             page_history_sha256=history_digest)
    for endpoint in endpoints:
        with urlopen(endpoint + "/models", timeout=10) as response:
            if not any(model["id"] == prior["model"] for model in json.load(response)["data"]):
                raise ValueError("The configured model must match on both replicas")

    spec = spec_from_file_location("frozen_appworld_driver", driver_path)
    runner = module_from_spec(spec)
    spec.loader.exec_module(runner)
    if len(tasks) != runner.SPLIT_SIZES[prior["split"]]:
        raise ValueError("The run requires the complete official split")
    drivers = {arm: runner for arm in arms}
    if page_history_path is not None:
        history_spec = spec_from_file_location("frozen_appworld_history_driver", page_history_path)
        history_runner = module_from_spec(history_spec)
        history_spec.loader.exec_module(history_runner)
        drivers[PAGE_HISTORY] = history_runner
    docs = runner.public_api_docs(data)
    model_calls = {driver: driver.model_call for driver in set(drivers.values())}
    request = runner.urllib.request.urlopen
    state = local()

    def record_prompt_size(prompt_messages):
        def remember_initial_prompt(*args, **kwargs):
            messages = prompt_messages(*args, **kwargs)
            state.prefix_size = len(messages)
            return messages
        return remember_initial_prompt

    def context_retry():
        state.context_retries += 1

    def observed_prefix():
        actual = completed_steps(state.trace)
        count = min(len(actual), len(state.saved))
        if actual[:count] != state.saved[:count]:
            raise RuntimeError("The replayed prefix differs from the saved trajectory")
        return count

    def model_call(args, messages, **kwargs):
        if args.api_base != state.endpoint:
            raise RuntimeError("A task cannot change inference replicas")
        if not state.live:
            count = observed_prefix() if state.saved else 0
            saved = next(state.replies, None)
            if saved is not None:
                for _ in range(saved.get("discarded_history_pairs", 0)):
                    kwargs["on_trim"]()
                return saved["response"], saved["usage"], saved["finish_reason"]
            if count != len(state.saved):
                raise RuntimeError("Replay reached live inference before checking the full saved prefix")
            state.live = True
        state.runner_handles_context = "prefix_size" in kwargs
        if on_trim := kwargs.get("on_trim"):
            def counted_trim():
                context_retry()
                on_trim()

            kwargs["on_trim"] = counted_trim
        reply = state.call_model(args, messages, **kwargs)
        state.fresh += 1
        return reply

    def inference_request(model_request, **kwargs):
        if model_request.full_url != state.endpoint.rstrip("/") + "/chat/completions":
            raise RuntimeError("The request went to a different inference endpoint")
        if state.runner_handles_context:
            return request(model_request, timeout=timeout)
        return open_chat(model_request, request, prefix_size=state.prefix_size,
                         timeout=timeout, on_trim=context_retry)

    for driver in model_calls:
        driver.model_call = model_call
        if hasattr(driver, "prompt_messages"):
            driver.prompt_messages = record_prompt_size(driver.prompt_messages)
        driver.urllib.request.urlopen = inference_request

    destination.mkdir(parents=True, exist_ok=True)
    routes = assign_replicas(tasks, source, pagination_instruction=pagination_instruction)
    check_or_save(destination / "source-archive.json", archive)
    check_or_save(destination / "inference-routing.json", {task: endpoints[routes[task]] for task in tasks})
    configs = {}
    for arm, mode in arms.items():
        out = destination / arm
        out.mkdir(exist_ok=True)
        references = [destination / "guided"] if arm != "guided" else []
        config = prior | {
            "mode": mode, "out": str(out), "review_on_page_gap": bool(references),
            "reference": list(map(str, references)), "jobs": jobs,
            "inference_replicas": endpoints,
        }
        if pagination_instruction and arm != "guided":
            config["driver_sha256"] = history_digest if arm == PAGE_HISTORY else driver_sha256
            config.pop("recovery", None)
        check_or_save(out / "run.json", config)
        configs[arm] = config | paths | {"out": out, "docs": docs, "reference": references}

    def saved_case(case, arm):
        if not case.is_dir():
            return None
        attempts = destination / "partial-attempts" / arm / case.name
        attempts.mkdir(parents=True, exist_ok=True)
        attempt = attempts / str(len(list(attempts.iterdir())))
        case.rename(attempt)
        return attempt

    def run_case(task, arm, endpoint):
        config = configs[arm]
        driver = drivers[arm]
        case = config["out"] / task
        earlier = source / task if arm == "guided" else None
        if earlier is not None and (earlier / "summary.json").is_file():
            row = graded_row(earlier, task)
            if not case.is_symlink():
                case.symlink_to(earlier, target_is_directory=True)
            elif case.resolve() != earlier.resolve():
                raise ValueError(f"Unexpected archived grade link for {task}")
            return row

        entries = destination / "partial-attempts" / arm / task
        plans = destination / "execution-plan" / arm
        plans.mkdir(parents=True, exist_ok=True)
        plan = plans / f"{task}.json"
        route = {"api_base": endpoint}
        check_or_save(plan, route)
        if (case / "execution.json").is_file():
            row = graded_row(case, task)
            if read_json(case / "execution.json")["api_base"] != endpoint:
                raise ValueError(f"Stored result was generated on a different endpoint for {arm}/{task}")
            return row

        saved_case(case, arm)
        ancestors = ([earlier] if earlier else []) + (
            sorted(entries.iterdir(), key=lambda item: int(item.name)) if entries.exists() else []
        )
        saved = []
        for attempt_path in ancestors:
            prefix = completed_steps(attempt_path / "trajectory.jsonl")
            count = min(len(prefix), len(saved))
            if prefix[:count] != saved[:count]:
                raise RuntimeError(f"Saved attempts disagree for {arm}/{task}")
            if len(prefix) >= len(saved):
                earlier, saved = attempt_path, prefix
        context_retries = 0
        for attempt in range(2):
            state.saved = saved
            state.replies = live_outputs(saved)
            state.trace = case / "trajectory.jsonl"
            state.endpoint = endpoint
            state.call_model = model_calls[driver]
            state.live = False
            state.fresh = 0
            state.context_retries = context_retries
            try:
                row = driver.solve(Namespace(**(config | {"api_base": endpoint})), task, prompt)
                if saved:
                    if observed_prefix() != len(saved) or next(state.replies, None) is not None:
                        raise RuntimeError("The episode ended before the saved prefix was fully replayed")
                    save(case / "resume.json", {"source": str(earlier), "replayed_steps": len(saved)})
                save(case / "execution.json", route | {
                    "replayed_steps": len(saved), "fresh_model_responses": state.fresh,
                    "context_retries": state.context_retries,
                })
                return row
            except TimeoutError:
                if attempt == 1:
                    raise
                context_retries = state.context_retries
                count = observed_prefix() if saved else 0
                attempt_path = saved_case(case, arm)
                if count == len(saved) and attempt_path is not None:
                    earlier = attempt_path
                    saved = completed_steps(earlier / "trajectory.jsonl")

    def run_task(task):
        endpoint = endpoints[routes[task]]
        result = {}
        for arm in arms:
            try:
                result[arm] = run_case(task, arm, endpoint)
            except Exception as exc:
                result[arm] = {"task_id": task, "error": f"{type(exc).__name__}: {exc}"}
                case = configs[arm]["out"] / task
                if not case.is_symlink():
                    case.mkdir(exist_ok=True)
                    save(case / "error.json", result[arm])
                if arm == "guided":
                    for treatment in tuple(arms)[1:]:
                        result[treatment] = {"task_id": task, "error": "Guided rollout failed"}
                    break
        return result

    selected = tasks
    if repair_blocked:
        # The main rollout abandons both continuations when Guided ReAct fails.
        # Repair these groups without writing the main process's result files.
        selected = []
        for task in tasks:
            error = destination / "guided" / task / "error.json"
            if (error.is_file() and recoverable_inference_error(read_json(error)["error"])
                    and all(not (destination / arm / task).exists() for arm in tuple(arms)[1:])):
                selected.append(task)
        print(f"Recovering {len(selected)} blocked task groups", flush=True)
    results = {}
    with ThreadPoolExecutor(jobs) as original, ThreadPoolExecutor(jobs) as replica:
        pools = (original, replica)
        pending = {pools[routes[task]].submit(run_task, task): task for task in selected}
        coverage = Counter()
        for future in as_completed(pending):
            rows = results[pending[future]] = future.result()
            coverage.update(arm for arm, row in rows.items() if "error" not in row)
            if len(results) % 20 == 0 or len(results) == len(selected):
                print(f"Finished {len(results)}/{len(selected)} task groups", dict(coverage), flush=True)
    if repair_blocked:
        return any(coverage[arm] != len(selected) for arm in arms)
    unfinished = any(
        "error" in results[task][arm]
        and not (destination / arm / task / "execution.json").is_file()
        for task in tasks for arm in arms
    )
    if unfinished:
        for arm in arms:
            save(configs[arm]["out"] / "results.json", [results[task][arm] for task in tasks])
        return True
    assemble_results(destination)
    return False


def main():
    parser = ArgumentParser(description=__doc__)
    for path in ("source", "driver", "out"):
        parser.add_argument("--" + path, type=lambda value: Path(value).resolve(), required=path == "out")
    parser.add_argument("--page-history-driver", type=lambda value: Path(value).resolve(),
                        help="Run the scope history control with its own frozen driver")
    parser.add_argument("--endpoint", action="append", default=[])
    parser.add_argument("--jobs", type=int, default=16, help="Concurrent tasks per replica")
    parser.add_argument("--timeout", type=int, default=1200, help="HTTP request timeout in seconds")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--repair-blocked", action="store_true",
                      help="Repair failed Guided ReAct groups without assembling the whole split")
    mode.add_argument("--assemble-only", action="store_true",
                      help="Rebuild the complete results from disk after the rollout stops")
    mode.add_argument("--pagination-instruction", action="store_true",
                      help="Run both pagination instruction arms from a complete Guided ReAct archive")
    args = parser.parse_args()
    if args.assemble_only:
        assemble_results(args.out)
        return 0
    if args.source is None or args.driver is None:
        parser.error("Continuation requires --source and --driver")
    if len(set(args.endpoint)) != 2 or len(args.endpoint) != 2 or min(args.jobs, args.timeout) < 1:
        parser.error("Use two distinct model endpoints and positive jobs and timeout")
    return continue_run(args.source, args.driver, args.out, args.endpoint, args.jobs, args.timeout,
                        repair_blocked=args.repair_blocked, pagination_instruction=args.pagination_instruction,
                        page_history_path=args.page_history_driver)


if __name__ == "__main__":
    raise SystemExit(main())
