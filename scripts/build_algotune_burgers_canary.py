#!/usr/bin/env python3
"""Build a frozen owner/agent package for the AlgoTune Burgers native canary."""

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
TASK_ID = "algotune-pde-burgers1d-native-v0"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _problem(n: int, seed: int) -> dict[str, Any]:
    rng = np.random.RandomState(seed)
    num_points = 20 * n
    dx = 2.0 / (num_points + 1)
    x_grid = np.linspace(-1.0 + dx, 1.0 - dx, num_points)
    condition_type = int(rng.randint(0, 3))
    if condition_type == 0:
        initial = 0.5 * np.sin(np.pi * x_grid)
    elif condition_type == 1:
        center = float(rng.uniform(-0.5, -0.2))
        initial = np.exp(-((x_grid - center) ** 2) / (2.0 * 0.3**2))
    else:
        initial = np.exp(-((x_grid + 0.5) ** 2) / (2.0 * 0.2**2))
        initial -= 0.7 * np.exp(-((x_grid - 0.5) ** 2) / (2.0 * 0.2**2))
    initial += 0.05 * rng.uniform(-1.0, 1.0, size=num_points)
    return {
        "t0": 0.0,
        "t1": 5.0,
        "y0": initial.tolist(),
        "params": {"nu": 0.005, "dx": dx, "num_points": num_points},
        "x_grid": x_grid.tolist(),
    }


def _solve(problem: dict[str, Any]) -> np.ndarray:
    y0 = np.asarray(problem["y0"], dtype=float)
    t0, t1 = float(problem["t0"]), float(problem["t1"])
    nu = float(problem["params"]["nu"])
    dx = float(problem["params"]["dx"])
    padded = np.empty(y0.size + 2, dtype=float)

    def rhs(_t: float, state: np.ndarray) -> np.ndarray:
        padded[0] = padded[-1] = 0.0
        padded[1:-1] = state
        diffusion = (padded[2:] - 2.0 * padded[1:-1] + padded[:-2]) / dx**2
        advection = np.where(
            state >= 0.0,
            state * (padded[1:-1] - padded[:-2]) / dx,
            state * (padded[2:] - padded[1:-1]) / dx,
        )
        return -advection + nu * diffusion

    solution = solve_ivp(
        rhs, [t0, t1], y0, method="RK45", rtol=1e-6, atol=1e-6
    )
    if not solution.success:
        raise RuntimeError(solution.message)
    return np.asarray(solution.y[:, -1], dtype=float)


def _record(prefix: str, index: int, n: int, seed: int) -> dict[str, Any]:
    problem = _problem(n, seed)
    return {
        "id": f"{prefix}-{index:03d}",
        "problem": problem,
        "expected": _solve(problem).tolist(),
    }


STARTER = '''import numpy as np
from scipy.integrate import solve_ivp


class Solver:
    def solve(self, problem):
        y0 = np.asarray(problem["y0"], dtype=float)
        t0, t1 = float(problem["t0"]), float(problem["t1"])
        nu = float(problem["params"]["nu"])
        dx = float(problem["params"]["dx"])

        def rhs(_t, state):
            padded = np.pad(state, 1, mode="constant", constant_values=0.0)
            diffusion = (padded[2:] - 2.0 * padded[1:-1] + padded[:-2]) / (dx**2)
            forward = (padded[2:] - padded[1:-1]) / dx
            backward = (padded[1:-1] - padded[:-2]) / dx
            advection = np.where(
                state >= 0.0, state * backward, state * forward
            )
            return -advection + nu * diffusion

        solution = solve_ivp(
            rhs, [t0, t1], y0, method="RK45", rtol=1e-6, atol=1e-6
        )
        if not solution.success:
            raise RuntimeError(solution.message)
        return solution.y[:, -1].tolist()
'''


PROGRAM = '''# AlgoTune 1D Burgers Solver Optimization

Optimize `Solver.solve(problem)` in `solver.py` for the frozen AlgoTune
one-dimensional viscous Burgers equation while preserving its final state.

The semi-discrete system combines sign-dependent upwind advection, centered
diffusion, zero Dirichlet boundaries, viscosity `nu=0.005`, and final time
`t1=5.0`. Inputs contain `y0`, `t0`, `t1`, `params`, and `x_grid`; output must
be one finite value per interior grid point.

Only `solver.py` may be edited. NumPy, SciPy, `math`, and `warnings` are allowed.
File, process, environment, reflection, serialization, and network access are
forbidden. The implementation space is otherwise open.

You have two research rounds. Round 1 receives public correctness-conditioned
speedup; round 2 is evaluated once on hidden problems. Keep each round to one
bounded, auditable implementation pass.
'''


def build(*, output: Path, launcher: Path) -> dict[str, Any]:
    root = output.resolve()
    if root.exists():
        raise FileExistsError(root)
    owner = root / "owner_eval"
    agent = root / "agent_seed"
    owner.mkdir(parents=True)
    agent.mkdir(parents=True)
    public_n = [12, 16, 20, 24, 14, 22]
    hidden_n = [10, 13, 15, 18, 21, 23, 25, 27]
    config = {
        "contract_version": "egab.algotune_burgers_owner.v1",
        "timing_repetitions": 5,
        "warmup": {"problem": _problem(8, 32001)},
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
                "contract_version": "egab.algotune_burgers_task.v1",
                "task_id": TASK_ID,
                "benchmark": "AlgoTune pde_burgers1d, NeurIPS 2025",
                "source_commit": SOURCE_COMMIT,
                "allowed_edit_surface": ["solver.py"],
                "metric_key": "mean_speedup",
                "metric_direction": "increase",
                "primary_metrics": ["mean_speedup"],
                "round_budget": 2,
                "proposal_space": "open_python_solver",
                "public_problem_count": len(public_n),
                "hidden_problem_count": len(hidden_n),
                "metric": "correctness_conditioned_mean_speedup",
                "owner_only": [
                    "official results tree",
                    "task validator and reference outputs",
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
        "contract_version": "egab.algotune_burgers_build.v1",
        "task_id": TASK_ID,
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
    args = parser.parse_args(argv)
    print(json.dumps(build(output=args.output, launcher=args.launcher), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
