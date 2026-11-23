from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys

import pytest


RUNNER = """
import json
from pathlib import Path
from types import SimpleNamespace

SPLIT_SIZES = {"test_challenge": 4}
urllib = SimpleNamespace(request=SimpleNamespace(urlopen=None))

def public_api_docs(data):
    return {}

def model_call(args, messages):
    with (args.root / "requests.jsonl").open("a") as requests:
        requests.write(json.dumps([args.mode, args.task, args.api_base, messages]) + "\\n")
    if args.task == "partial" and args.mode == "react" and (args.root / "timeout").exists():
        (args.root / "timeout").unlink()
        raise TimeoutError("fixture transport timeout")
    return "new reply", {}, "stop"

def solve(args, task, template):
    args.task = task
    case = args.out / task
    case.mkdir()
    with (case / "trajectory.jsonl").open("w") as trace:
        for step in (1, 2):
            if step == 1 and args.mode in ("commit-page-check", "commit-page-check-receipt", "commit-page-check-history"):
                prefix = (args.reference[0] / task / "trajectory.jsonl").read_text().splitlines()[0]
                row = json.loads(prefix) | {"from_reference": True}
            else:
                response, usage, finish = model_call(args, [step])
                row = {"step": step, "from_reference": False, "response": response,
                       "usage": usage, "finish_reason": finish, "observation": "seen"}
            trace.write(json.dumps(row) + "\\n")
            trace.flush()
    row = {"task_id": task, "success": True}
    for name in ("summary.json", "score.json"):
        (case / name).write_text(json.dumps(row))
    return row
"""


def write_json(path, obj):
    path.write_text(json.dumps(obj), encoding="utf-8")


@pytest.fixture
def continuation_fixture(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import continue_appworld_replica_run as continuation

    model_listing = b'{"data":[{"id":"frozen-model"}]}'
    monkeypatch.setattr(continuation, "urlopen", lambda url, timeout: BytesIO(model_listing))
    source = tmp_path / "source"
    driver = tmp_path / "driver.py"
    driver.write_text(RUNNER)
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("shared prompt")
    tasks = ["archived", "partial", "new-a", "new-b"]
    split = tmp_path / "data/datasets/test_challenge.txt"
    split.parent.mkdir(parents=True)
    split.write_text("\n".join(tasks) + "\n")
    (split.parent.parent / "version.txt").write_text("0.1.0\n")
    endpoints = ["http://original/v1", "http://replica/v1"]
    source.mkdir()
    write_json(source / "run.json", {
        "root": str(tmp_path), "prompt": str(prompt), "split": "test_challenge",
        "mode": "react", "reference": [], "smoke": 0, "guided": True,
        "api_base": endpoints[0], "task_ids": tasks, "model": "frozen-model",
        "split_sha256": sha256(split.read_bytes()).hexdigest(),
        "driver_sha256": sha256(driver.read_bytes()).hexdigest(),
        "prompt_sha256": sha256(prompt.read_bytes()).hexdigest(), "data_version": "0.1.0",
    })
    return continuation, source, driver, endpoints, tasks


@pytest.mark.parametrize("observation", ["seen", "diverged"])
def test_replicated_continuation_preserves_grades_and_checks_prefix(tmp_path, continuation_fixture, observation):
    continuation, source, driver, endpoints, _ = continuation_fixture
    (source / "archived").mkdir()
    (source / "partial").mkdir()
    old_grade = {"task_id": "archived", "success": False}
    for name in ("summary.json", "score.json"):
        write_json(source / "archived" / name, old_grade)
    saved = {"step": 1, "from_reference": False, "response": "original reply",
             "usage": {}, "finish_reason": "stop", "observation": observation}
    old_prefix = source / "partial/trajectory.jsonl"
    old_prefix.write_text(json.dumps(saved) + "\n{\"partial\":")
    (tmp_path / "timeout").touch()

    destination = tmp_path / "continued"
    failed = continuation.continue_run(source, driver, destination, endpoints, jobs=1, timeout=20)
    requests = (tmp_path / "requests.jsonl").read_bytes()
    calls = [json.loads(line) for line in requests.splitlines()]
    assert old_prefix.read_text() == json.dumps(saved) + "\n{\"partial\":"
    assert json.loads((destination / "guided/results.json").read_text())[0] == old_grade
    assert not any(mode == "react" and task == "archived" for mode, task, *_ in calls)
    partial_calls = [(mode, endpoint, steps) for mode, task, endpoint, steps in calls if task == "partial"]
    if observation == "diverged":
        assert failed
        assert partial_calls == []
        assert "differs" in (destination / "guided/partial/error.json").read_text()
        return

    assert not failed
    assert [(endpoint, steps) for mode, endpoint, steps in partial_calls if mode == "react"] == [
        (endpoints[0], [2]), (endpoints[0], [2]),
    ]
    assert {endpoint for _, endpoint, _ in partial_calls} == {endpoints[0]}
    assert {endpoint for _, task, endpoint, _ in calls if task == "new-a"} == {endpoints[1]}
    report = json.loads((destination / "replica-audit.json").read_text())
    assert report["archived_guided_grades"] == report["preserved_guided_prefixes"] == 1
    assert not continuation.continue_run(source, driver, destination, endpoints, jobs=1, timeout=20)
    assert (tmp_path / "requests.jsonl").read_bytes() == requests

    # A repair can finish after the old coordinator has recorded an error.
    aggregate = destination / "guided/results.json"
    original = aggregate.read_bytes()
    write_json(aggregate, [{"task_id": "partial", "error": "stale inference error"}])
    subprocess.run(
        [sys.executable, "-B", continuation.__file__, "--out", str(destination), "--assemble-only"],
        check=True, capture_output=True, text=True, timeout=20,
    )
    assert aggregate.read_bytes() == original
    assert (tmp_path / "requests.jsonl").read_bytes() == requests


@pytest.mark.parametrize("with_history", [False, True])
def test_pagination_replica_pair_reuses_complete_guided_archive(tmp_path, continuation_fixture, with_history):
    continuation, source, driver, endpoints, tasks = continuation_fixture
    source_manifest = source / "run.json"
    prior = json.loads(source_manifest.read_text())
    archived_digest = sha256(b"older guide").hexdigest()
    write_json(source_manifest, prior | {"driver_sha256": archived_digest})
    archive = []
    for task in tasks:
        case = source / task
        case.mkdir()
        grade = {"task_id": task, "success": False}
        archive.append(grade)
        for name in ("summary.json", "score.json"):
            write_json(case / name, grade)
        write_json(case / "task.json", {"instruction": "fixture instruction"})
        prefix = {"step": 1, "from_reference": False, "response": "archived proposal",
                  "usage": {}, "finish_reason": "stop", "observation": "seen"}
        (case / "trajectory.jsonl").write_text(json.dumps(prefix) + "\n")

    destination = tmp_path / "page-check"
    kwargs = {"jobs": 1, "timeout": 20, "pagination_instruction": True}
    history = tmp_path / "page_history.py"
    if with_history:
        history.write_text(RUNNER.replace('return "new reply"', 'return "history reply"'))
        kwargs["page_history_path"] = history
    write_json(source / "results.json", archive[:-1])
    with pytest.raises(ValueError, match="complete graded Guided ReAct archive"):
        continuation.continue_run(source, driver, destination, endpoints, **kwargs)
    assert not (tmp_path / "requests.jsonl").exists()
    write_json(source / "results.json", archive)
    assert not continuation.continue_run(source, driver, destination, endpoints, **kwargs)

    def result(name):
        return json.loads((destination / name).read_text())

    treatment_arms = ("commit-page-check", "commit-page-check-receipt")
    if with_history:
        treatment_arms += ("commit-page-check-history",)
        trace = destination / "commit-page-check-history" / "archived" / "trajectory.jsonl"
        assert json.loads(trace.read_text().splitlines()[1])["response"] == "history reply"
    assert result("guided/results.json") == archive
    assert result("guided/run.json")["driver_sha256"] == archived_digest
    for task in tasks:
        assert (destination / "guided" / task).is_symlink()
        assert (destination / "guided" / task).resolve() == source / task
    for arm in treatment_arms:
        assert all(row["success"] for row in result(f"{arm}/results.json"))
        digest = sha256(history.read_bytes()).hexdigest() if arm == "commit-page-check-history" else prior["driver_sha256"]
        assert result(f"{arm}/run.json")["driver_sha256"] == digest
    requests = (tmp_path / "requests.jsonl").read_bytes()
    observed = [json.loads(line) for line in requests.splitlines()]
    assert len(observed) == len(treatment_arms) * len(tasks)
    assert {(arm, task, endpoint, tuple(steps)) for arm, task, endpoint, steps in observed} == {
        (arm, task, endpoints[index % 2], (2,))
        for arm in treatment_arms for index, task in enumerate(tasks)
    }
    assert result("replica-audit.json")["archived_guided_grades"] == len(tasks)
    subprocess.run(
        [sys.executable, "-B", continuation.__file__, "--out", str(destination), "--assemble-only"],
        check=True, capture_output=True, text=True, timeout=20,
    )
    assert not continuation.continue_run(source, driver, destination, endpoints, **kwargs)
    assert (tmp_path / "requests.jsonl").read_bytes() == requests

    write_json(source / tasks[0] / "task.json", {"instruction": "changed after launch"})
    with pytest.raises(ValueError, match="archive changed"):
        continuation.assemble_results(destination)
