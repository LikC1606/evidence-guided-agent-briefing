from __future__ import annotations

import json

import pytest

from scripts.scienceagentbench_egab_adapter import (
    ScienceAgentBenchAdapter,
    build_prior,
    import_stub,
)

_TASK = {
    "instance_id": 7,
    "task_inst": "Train a model and save predictions.",
    "domain_knowledge": "Use ECFP fingerprints. Balance the classes.",
    "dataset_folder_tree": "|-- demo/\n|---- data.csv",
    "dataset_preview": "a,b\n1,2",
    "gold_program_name": "demo.py",
    "output_fname": "pred_results/out.csv",
    "github_name": "org/repo",
}


class _Result:
    def __init__(self, payload):
        self.payload, self.error, self.repaired = payload, None, False


class _Provider:
    def __init__(self, programs):
        self.programs, self.prompts = list(programs), []

    def propose(self, prompt, _step_dir):
        self.prompts.append(prompt)
        return _Result({"next_action": "write_program", "reason": "r", "program": self.programs.pop(0),
                        "prior_used": None, "guidance_refs": None})


class _Executor:
    def __init__(self, stages):
        self.stages, self.programs = dict(stages), []

    def run(self, task, program, round_dir):
        self.programs.append(program)
        return {"stage": self.stages[program], "feedback": f"feedback for {program.strip()}"}


def _adapter(tmp_path, programs, stages, use_knowledge=False):
    tmp_path.mkdir(parents=True, exist_ok=True)
    annotations = tmp_path / "ann.jsonl"
    annotations.write_text(json.dumps(_TASK) + "\n")
    adapter = ScienceAgentBenchAdapter("7", 1, "arm", tmp_path / "out", {"annotations": str(annotations), "use_knowledge": use_knowledge})
    adapter.provider_kind, adapter.provider = "codex", _Provider(programs)
    adapter.executor = _Executor(stages)
    return adapter


def test_build_prior_keeps_full_annotation_and_github_source() -> None:
    prior = build_prior(_TASK)
    assert prior == {"guidance": ["Use ECFP fingerprints. Balance the classes."], "sources": ["https://github.com/org/repo"]}
    long_task = {**_TASK, "domain_knowledge": " ".join(["Sentence number %d is here." % i for i in range(60)])}
    items = build_prior(long_task)["guidance"]
    assert 1 < len(items) <= 4 and all(len(item) <= 500 for item in items)
    assert " ".join(items) == " ".join(long_task["domain_knowledge"].split())
    assert build_prior({**_TASK, "domain_knowledge": ""}) is None


def test_import_stub_keeps_absolute_imports_only() -> None:
    stub = import_stub("import pandas as pd\nfrom . import local\ndef f():\n    import numpy\nfrom rdkit import Chem\n")
    assert stub == "from rdkit import Chem\nimport numpy\nimport pandas as pd\n"
    with pytest.raises(SyntaxError):
        import_stub("def broken(:\n")


def test_base_revises_last_program_and_direct_adds_knowledge(tmp_path) -> None:
    adapter = _adapter(tmp_path, ["p1", "p2"], {"p1": 2, "p2": 1})
    adapter.execute(adapter.propose_base({}, ["write_program"])["next_action"], 1.0)
    adapter.propose_base({}, ["write_program"])
    first, second = adapter.provider.prompts
    assert "Use ECFP" not in first
    assert "Your previous program" not in first
    assert "p1" in second and "feedback for p1" in second
    direct = _adapter(tmp_path / "d", ["p1"], {"p1": 4}, use_knowledge=True)
    direct.propose_base({}, ["write_program"])
    assert "Use ECFP fingerprints" in direct.provider.prompts[0]


def test_egab_revises_incumbent_and_shows_prior(tmp_path) -> None:
    adapter = _adapter(tmp_path, ["p1", "p2", "p3"], {"p1": 3, "p2": 1, "p3": 4})
    prior = build_prior(_TASK)
    adapter.propose({"external_prior": prior, "recent_history": []}, ["write_program"])
    assert "Use ECFP" in adapter.provider.prompts[0] and "advisory" in adapter.provider.prompts[0]
    adapter.execute("write_program", 1.0)
    adapter.propose({"recent_history": []}, ["write_program"])
    regressed = adapter.execute("write_program", 1.0)
    # p2 got less far, so the incumbent (and the next revision's base) stays p1.
    assert regressed["active_score"] == 3.0 and adapter.incumbent["stage"] == 3
    adapter.propose({"recent_history": []}, ["write_program"])
    assert "Incumbent program (stage 3)" in adapter.provider.prompts[2] and "p1" in adapter.provider.prompts[2]
    adapter.execute("write_program", 1.0)
    out = tmp_path / "out"
    assert (out / "submission_best.py").read_text() == "p3" and (out / "submission_last.py").read_text() == "p3"


def test_model_call_holds_the_shared_lock(tmp_path) -> None:
    import fcntl

    lock = tmp_path / "llm.lock"
    adapter = _adapter(tmp_path, ["p1"], {"p1": 4})
    adapter.run_spec["llm_lock"] = str(lock)
    held = []

    class Probe(_Provider):
        def propose(self, prompt, step_dir):
            with open(lock, "a") as other:
                try:
                    fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    held.append(False)
                except BlockingIOError:
                    held.append(True)
            return super().propose(prompt, step_dir)

    adapter.provider = Probe(["p1"])
    adapter.propose_base({}, ["write_program"])
    assert held == [True]


def test_unchanged_revision_stops_like_official_self_debug(tmp_path) -> None:
    adapter = _adapter(tmp_path, ["p1", "p1"], {"p1": 2})
    adapter.propose_base({}, ["write_program"])
    adapter.execute("write_program", 1.0)
    assert adapter.propose_base({}, ["write_program"]) == {"_stop": "program_unchanged"}


def test_fallback_reruns_last_program(tmp_path) -> None:
    adapter = _adapter(tmp_path, ["p1"], {"p1": 2, "": 0})
    assert adapter.execute("write_program", 1.0)["score"] == 0.0  # nothing proposed yet
    adapter.propose_base({}, ["write_program"])
    adapter.execute("write_program", 1.0)
    adapter.execute("write_program", 1.0)
    assert adapter.executor.programs == ["", "p1", "p1"]
