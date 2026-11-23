from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

import pytest


# This runner matches the old recording interface: it flushes its own JSONL
# rather than exposing record_step. It needs neither Docker nor a model server.
LEGACY_RUNNER = """
import json
from types import SimpleNamespace

def write_json(path, value):
    path.write_text(json.dumps(value))

def public_api_docs(data):
    return {}

def compact_react_example(template):
    return template.replace("ten turns", "five turns")

def omit_react_example(template):
    return template.replace(" with ten turns", "")

urllib = SimpleNamespace(request=SimpleNamespace(urlopen=None))

def model_call(args, messages):
    (args.out / "live-inference").write_text(messages[0]["content"])
    return "fresh model reply", {}, "stop"

def solve(args, task_id, template):
    case = args.out / task_id
    case.mkdir()
    with (case / "trajectory.jsonl").open("w") as trace:
        for step in (1, 2):
            response, usage, finish = model_call(args, [{"role": "user", "content": template}])
            trace.write(json.dumps({
                "step": step, "from_reference": False, "response": response,
                "usage": usage, "finish_reason": finish, "observation": "observed"
            }) + "\\n")
            trace.flush()
    return {"task_id": task_id, "success": True}
"""


@pytest.mark.parametrize(
    ("archived_observation", "prompt_flag", "frozen_prompt", "error"),
    [
        ("observed", None, "prompt with ten turns", None),
        ("different observation", None, "prompt with ten turns", "Archived trajectory diverged"),
        ("observed", "compact_react_example", "prompt with five turns", None),
        ("observed", "omit_react_example", "prompt", None),
        ("observed", "compact_react_example", "prompt with four turns", "The effective prompt differs"),
    ],
    ids=["original", "divergence", "compact", "omitted", "wrong-effective-prompt"],
)
def test_timeout_recovery_uses_frozen_prompt_and_checks_prefix(
    tmp_path, archived_observation, prompt_flag, frozen_prompt, error
):
    driver = tmp_path / "driver.py"
    driver.write_text(LEGACY_RUNNER)
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("prompt with ten turns")
    split = tmp_path / "data/datasets/dev.txt"
    split.parent.mkdir(parents=True)
    split.write_text("episode\n")
    (split.parent.parent / "version.txt").write_text("0.1.0\n")
    source = tmp_path / "source"
    (source / "episode").mkdir(parents=True)
    manifest = {
        "task_ids": ["episode"], "prompt": str(prompt), "root": str(tmp_path),
        "split": "dev", "data_version": "0.1.0", "reference": [],
        "driver_sha256": sha256(driver.read_bytes()).hexdigest(),
        "prompt_sha256": sha256(prompt.read_bytes()).hexdigest(),
        "split_sha256": sha256(split.read_bytes()).hexdigest(),
    }
    if prompt_flag:
        manifest[prompt_flag] = True
        manifest["effective_prompt_sha256"] = sha256(frozen_prompt.encode()).hexdigest()
    (source / "run.json").write_text(json.dumps(manifest))
    (source / "results.json").write_text(json.dumps([
        {"task_id": "episode", "error": "TimeoutError: timed out"},
    ]))
    saved = {
        "step": 1, "from_reference": False, "response": "archived reply",
        "usage": {}, "finish_reason": "stop", "observation": archived_observation,
    }
    prior = source / "episode" / "trajectory.jsonl"
    prior.write_text(json.dumps(saved) + '\n{"incomplete":')
    out = tmp_path / "recovered"
    script = Path(__file__).resolve().parents[1] / "scripts/resume_appworld_run.py"
    process = subprocess.run(
        [sys.executable, str(script), "--source", str(source), "--driver", str(driver),
         "--out", str(out), "--jobs", "1"],
        capture_output=True, text=True, timeout=20,
    )
    assert prior.read_text() == json.dumps(saved) + '\n{"incomplete":'
    if error is None:
        assert process.returncode == 0, process.stderr
        recovered = (out / "episode" / "trajectory.jsonl").read_text().splitlines()
        assert json.loads(recovered[0]) == saved
        assert json.loads(recovered[1])["response"] == "fresh model reply"
        metadata = json.loads((out / "episode" / "resume.json").read_text())
        assert metadata["preserved_steps"] == metadata["new_inference_requests"] == 1
        assert (out / "live-inference").read_text() == frozen_prompt
    else:
        assert process.returncode == 1, process.stderr
        assert error in process.stdout + process.stderr
        assert not (out / "live-inference").exists()
