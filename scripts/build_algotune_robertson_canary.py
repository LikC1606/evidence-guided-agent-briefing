#!/usr/bin/env python3
"""Build a frozen owner/agent package for the AlgoTune Robertson canary."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any

import numpy as np
from scipy.integrate import solve_ivp

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.algotune_robertson_owner_launcher import evaluator_sha256


SOURCE_COMMIT = "dff9914c10800c7a031c9e8c3d4d1c8cd1b38906"
TASK_ID = "algotune-robertson-native-v0"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _problem(n: int, seed: int) -> dict[str, Any]:
    rng = np.random.default_rng(seed)
    return {
        "t0": 0.0,
        "t1": float(n),
        "y0": [1.0, 0.0, 0.0],
        "k": [
            float(0.04 * rng.uniform(0.5, 2.0)),
            float(3e7 * rng.uniform(0.7, 1.5)),
            float(1e4 * rng.uniform(0.8, 1.3)),
        ],
    }


def _solve(problem: dict[str, Any], method: str, rtol: float, atol: float) -> np.ndarray:
    k1, k2, k3 = problem["k"]

    def rober(_t: float, y: np.ndarray) -> np.ndarray:
        y1, y2, y3 = y
        return np.asarray(
            [
                -k1 * y1 + k3 * y2 * y3,
                k1 * y1 - k2 * y2**2 - k3 * y2 * y3,
                k2 * y2**2,
            ],
            dtype=float,
        )

    solution = solve_ivp(
        rober,
        [problem["t0"], problem["t1"]],
        np.asarray(problem["y0"], dtype=float),
        method=method,
        rtol=rtol,
        atol=atol,
    )
    if not solution.success:
        raise RuntimeError(solution.message)
    return np.asarray(solution.y[:, -1], dtype=float)


def _record(prefix: str, index: int, n: int, seed: int) -> dict[str, Any]:
    problem = _problem(n, seed)
    primary = _solve(problem, "Radau", 1e-11, 1e-9)
    secondary = _solve(problem, "BDF", 5e-10, 1e-9)
    if not np.allclose(primary, secondary, rtol=5e-6, atol=5e-9):
        raise RuntimeError("reference solvers disagree")
    return {"id": f"{prefix}-{index:03d}", "problem": problem, "expected": primary.tolist()}


STARTER = '''import numpy as np
from scipy.integrate import solve_ivp


class Solver:
    def solve(self, problem):
        y0 = np.asarray(problem["y0"], dtype=float)
        t0, t1 = float(problem["t0"]), float(problem["t1"])
        k1, k2, k3 = map(float, problem["k"])

        def rober(_t, y):
            y1, y2, y3 = y
            return np.asarray([
                -k1 * y1 + k3 * y2 * y3,
                k1 * y1 - k2 * y2**2 - k3 * y2 * y3,
                k2 * y2**2,
            ], dtype=float)

        solution = solve_ivp(
            rober, [t0, t1], y0, method="Radau", rtol=1e-11, atol=1e-9
        )
        if not solution.success:
            raise RuntimeError(solution.message)
        return solution.y[:, -1].tolist()
'''


PROGRAM = '''# Robertson Solver Optimization

Optimize `Solver.solve(problem)` in `solver.py` for the stiff Robertson chemical
kinetics system while preserving the final concentration vector.

The equations are:

- `dy1/dt = -k1*y1 + k3*y2*y3`
- `dy2/dt = k1*y1 - k2*y2**2 - k3*y2*y3`
- `dy3/dt = k2*y2**2`

Input is a dictionary with `t0`, `t1`, `y0`, and rate constants `k`. Output is
a length-three list or array at `t1`. Every output must be finite, nonnegative
within numerical tolerance, conserve total mass, and agree with two independent
stiff references.

Only `solver.py` may be edited. NumPy, SciPy, `math`, and `warnings` are allowed.
File, process, environment, reflection, serialization, and network access are
forbidden. The implementation space is otherwise open.

You have two research rounds. Public feedback reports correctness and speedup;
the second round is evaluated once on hidden problems. Keep `round_ledger.md`
concise and stop after one bounded implementation pass per round.
'''


def build(
    *, output: Path, launcher: Path, task_id: str = TASK_ID
) -> dict[str, Any]:
    root = output.resolve()
    if root.exists():
        raise FileExistsError(root)
    owner = root / "owner_eval"
    agent = root / "agent_seed"
    owner.mkdir(parents=True)
    agent.mkdir(parents=True)
    public_n = [64, 256, 1024, 4096, 16384, 65536, 2048, 8192]
    hidden_n = [96, 192, 384, 768, 1536, 3072, 6144, 12288, 24576, 49152, 128, 512, 4096, 10000, 32768, 60000]
    config = {
        "contract_version": "egab.algotune_robertson_owner.v1",
        "timing_repetitions": 5,
        "warmup": {"problem": _problem(512, 32001)},
        "public": [
            _record("public", index, n, 12001 + index)
            for index, n in enumerate(public_n, 1)
        ],
        "hidden": [
            _record("hidden", index, n, 22001 + index)
            for index, n in enumerate(hidden_n, 1)
        ],
    }
    (owner / "owner_config.json").write_text(
        json.dumps(config, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    shutil.copy2(launcher, owner / "launcher.py")
    (owner / "starter.py").write_text(STARTER, encoding="utf-8")
    (agent / "solver.py").write_text(STARTER, encoding="utf-8")
    (agent / "program.md").write_text(PROGRAM, encoding="utf-8")
    (agent / "feedback_history.json").write_text("[]\n", encoding="utf-8")
    (agent / "round_ledger.md").write_text("# Round 0\n", encoding="utf-8")
    (agent / "task_contract.json").write_text(
        json.dumps(
            {
                "contract_version": "egab.algotune_robertson_task.v1",
                "task_id": task_id,
                "benchmark": "AlgoTune, NeurIPS 2025",
                "source_commit": SOURCE_COMMIT,
                "allowed_edit_surface": ["solver.py"],
                "metric_key": "mean_speedup",
                "metric_direction": "increase",
                "primary_metrics": ["mean_speedup"],
                "round_budget": 2,
                "proposal_space": "open_python_solver",
                "public_problem_count": 8,
                "hidden_problem_count": 16,
                "metric": "correctness_conditioned_mean_speedup",
                "owner_only": [
                    "official results tree",
                    "task validator and reference solvers",
                    "public and hidden problem manifests",
                    "hidden metrics before round 2",
                ],
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    manifest = {
        "contract_version": "egab.algotune_robertson_build.v1",
        "task_id": task_id,
        "condition": "NATIVE_only",
        "counted": False,
        "source_url": "https://github.com/oripress/AlgoTune",
        "source_commit": SOURCE_COMMIT,
        "results_tree_visible_in_agent_seed": False,
        "owner_launcher_sha256": _sha256(owner / "launcher.py"),
        "owner_config_sha256": _sha256(owner / "owner_config.json"),
        "owner_starter_sha256": _sha256(owner / "starter.py"),
        "starter_sha256": _sha256(agent / "solver.py"),
        "evaluator_sha256": evaluator_sha256(owner),
    }
    (root / "build_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--launcher", type=Path, required=True)
    parser.add_argument("--task-id", default=TASK_ID)
    args = parser.parse_args(argv)
    print(
        json.dumps(
            build(output=args.output, launcher=args.launcher, task_id=args.task_id),
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
