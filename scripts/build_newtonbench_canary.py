#!/usr/bin/env python3
"""Build a frozen NewtonBench canary with an owner-only source tree."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any


TASKS: dict[str, dict[str, Any]] = {
    "newtonbench-fourier-hard-v0": {
        "title": "Shifted Fourier-Law Discovery",
        "module": "modules.m3_fourier_law.core",
        "difficulty": "hard",
        "system": "vanilla_equation",
        "law_version": "v0",
        "function_parameters": ["k", "A", "delta_T", "d"],
        "input_ranges": {
            "k": [0.1, 10.0],
            "A": [0.0001, 0.01],
            "delta_T": [10.0, 1000.0],
            "d": [0.01, 1.0],
        },
        "measurement": "power transfer rate P",
    },
    "newtonbench-sound-hard-v0": {
        "title": "Shifted Sound-Speed Law Discovery",
        "module": "modules.m8_sound_speed.core",
        "difficulty": "hard",
        "system": "vanilla_equation",
        "law_version": "v0",
        "function_parameters": ["gamma", "T", "M"],
        "experiment_parameters": ["adiabatic_index", "temperature", "molar_mass"],
        "parameter_map": {
            "gamma": "adiabatic_index",
            "T": "temperature",
            "M": "molar_mass",
        },
        "input_ranges": {
            "adiabatic_index": [1.3, 1.7],
            "temperature": [10.0, 1000.0],
            "molar_mass": [0.001, 0.1],
        },
        "measurement": "sound speed v",
    },
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _tree_sha256(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        if not path.is_file() or ".git" in path.parts or "__pycache__" in path.parts:
            continue
        relative = path.relative_to(root).as_posix()
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _source_commit(source_root: Path) -> str | None:
    completed = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=source_root,
        capture_output=True,
        text=True,
        check=False,
    )
    value = completed.stdout.strip()
    return value if completed.returncode == 0 and len(value) == 40 else None


def _program(task_id: str, spec: dict[str, Any]) -> str:
    experiment_parameters = list(
        spec.get("experiment_parameters", spec["function_parameters"])
    )
    ranges = "\n".join(
        f"- `{name}`: [{bounds[0]}, {bounds[1]}]"
        for name, bounds in spec["input_ranges"].items()
    )
    signature = ", ".join(spec["function_parameters"])
    return f'''# {spec["title"]}

You are studying a simulated universe whose physical law may differ from the familiar law in our universe. Discover the law from controlled experiments. Do not assume the canonical formula is correct.

## Controls

{ranges}

Each valid experiment returns the measured {spec["measurement"]}. You may request at most 20 parameter rows in one round.

## One-Action Protocol

You have at most 10 rounds. In each round, choose exactly one action:

1. Experiment: replace `action.json` with

```json
{{"action": "experiment", "round": <round>, "experiments": [{{{", ".join(f'\"{name}\": <number>' for name in experiment_parameters)}}}]}}
```

2. Final: replace `action.json` with `{{"action": "final", "round": <round>}}` and replace `discovered_law.py` with exactly one function:

```python
def discovered_law({signature}):
    return ...
```

The final function may use numeric constants, local assignments, arithmetic, powers, and the preloaded functions `sqrt`, `exp`, `log`, `log10`, `sin`, `cos`, `tan`, and `abs`. Do not import modules. The expression space is otherwise open.

Read `feedback_history.json` before every decision. Do not inspect owner files, benchmark source, sibling runs, historical results, or network resources. Write `round_ledger.md` with the current hypothesis, action rationale, and expected information gain. Stop after producing this round's files.
'''


def _task_contract(task_id: str, spec: dict[str, Any]) -> dict[str, Any]:
    return {
        "contract_version": "egab.newtonbench_task_contract.v1",
        "task_id": task_id,
        "benchmark": "NewtonBench, ICLR 2026, arXiv:2510.07172",
        "task_objective": "Discover an owner-held shifted physical law by active experimentation.",
        "metric": ["rmsle", "functional_exact_accuracy"],
        "budget": "At most 10 turns; one experiment request of at most 20 rows or one final law per turn.",
        "allowed_edit_surface": ["action.json", "discovered_law.py"],
        "proposal_space": "open_expression",
        "owner_only": [
            "NewtonBench source and laws.py",
            "law version",
            "hidden evaluation inputs and targets",
            "final metrics before final submission",
        ],
        "fixed_conditions": {
            "difficulty": spec["difficulty"],
            "system": spec["system"],
            "noise_level": 0.0,
            "evaluation_points": 5000,
        },
    }


def build_task(source_root: Path, output_root: Path, task_id: str) -> dict[str, Any]:
    if task_id not in TASKS:
        raise ValueError(f"unsupported task: {task_id}")
    source = source_root.expanduser().resolve()
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(f"output already exists: {output}")
    required = [source / "modules", source / "utils"]
    if not all(path.is_dir() for path in required):
        raise ValueError("NewtonBench source tree is incomplete")
    spec = TASKS[task_id]
    parameter_map = spec.get("parameter_map", {})
    evaluation_input_ranges = {
        name: spec["input_ranges"][parameter_map.get(name, name)]
        for name in spec["function_parameters"]
    }
    owner = output / "owner_eval"
    agent = output / "agent_seed"
    owner.mkdir(parents=True)
    agent.mkdir(parents=True)
    shutil.copy2(Path(__file__).with_name("newtonbench_owner_launcher.py"), owner / "launcher.py")
    shutil.copytree(
        source,
        owner / "repo",
        ignore=shutil.ignore_patterns(
            ".git", "__pycache__", "evaluation_results", ".env", "*.pyc"
        ),
    )
    owner_config = {
        "contract_version": "egab.newtonbench_owner_config.v1",
        "task_id": task_id,
        "source_root": "repo",
        "module": spec["module"],
        "difficulty": spec["difficulty"],
        "system": spec["system"],
        "law_version": spec["law_version"],
        "noise_level": 0.0,
        "function_parameters": spec["function_parameters"],
        "input_ranges": spec["input_ranges"],
        "evaluation_input_ranges": evaluation_input_ranges,
        "experiment_seed": 2026071800,
        "evaluation_seed": 2026071801,
        "evaluation_points": 5000,
        "exact_rtol": 1e-7,
        "exact_atol": 1e-9,
    }
    (owner / "owner_config.json").write_text(
        json.dumps(owner_config, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (agent / "program.md").write_text(_program(task_id, spec), encoding="utf-8")
    (agent / "task_contract.json").write_text(
        json.dumps(_task_contract(task_id, spec), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (agent / "action.json").write_text(
        '{"action": "pending", "round": 0}\n', encoding="utf-8"
    )
    parameters = ", ".join(spec["function_parameters"])
    (agent / "discovered_law.py").write_text(
        f"def discovered_law({parameters}):\n    return float('nan')\n",
        encoding="utf-8",
    )
    (agent / "feedback_history.json").write_text("[]\n", encoding="utf-8")
    (agent / "round_ledger.md").write_text("# Pending\n", encoding="utf-8")
    manifest = {
        "contract_version": "egab.newtonbench_canary_build.v1",
        "task_id": task_id,
        "selection_status": "frozen_before_treatment",
        "counted": False,
        "condition": "NATIVE_only",
        "source_url": "https://github.com/HKUST-KnowComp/NewtonBench",
        "source_commit": _source_commit(source),
        "source_tree_sha256": _tree_sha256(source),
        "agent_seed_sha256": _tree_sha256(agent),
        "owner_launcher_sha256": _sha256(owner / "launcher.py"),
        "owner_config_sha256": _sha256(owner / "owner_config.json"),
        "hidden_law_visible_in_agent_seed": any(
            path.name == "laws.py" for path in agent.rglob("*")
        ),
    }
    (output / "build_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--task-id", choices=sorted(TASKS), required=True)
    args = parser.parse_args(argv)
    manifest = build_task(args.source_root, args.output_root, args.task_id)
    print(json.dumps(manifest, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
