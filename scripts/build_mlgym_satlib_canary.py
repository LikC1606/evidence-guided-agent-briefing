#!/usr/bin/env python3
"""Build the frozen owner/agent package for the MLGym/SATLIB candidate."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.mlgym_satlib_owner_launcher import (
    PRIMARY_METRIC,
    TASK_ID,
    evaluator_sha256,
)


MLGYM_COMMIT = "9d40c1b5035202018cd7091fb4e83a9c68b377c0"
UF50_SHA256 = "a40862e52dfdce78620b037254579a02dbda8182d2879433658a4c15cb00327c"
UUF50_SHA256 = "24cc9f492673e0f975fecc56b3a4d8ac21c385cc46205d83b7491a787f43e13d"
SOURCE_COUNT_PER_CLASS = 1000
PUBLIC_COUNT_PER_CLASS = 25
HIDDEN_COUNT_PER_CLASS = 100
SPLIT_SEED = 12072026
AGENT_FILES = (
    "description.txt",
    "heuristic.py",
    "program.md",
    "solver.py",
    "task_contract.json",
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_dimacs(path: Path) -> list[list[int]]:
    clauses: list[list[int]] = []
    pending: list[int] = []
    header_seen = False
    declared_variables = 0
    declared_clauses = 0
    for raw_line in path.read_text(encoding="ascii").splitlines():
        line = raw_line.strip()
        if line.startswith("%"):
            break
        if not line or line.startswith("c"):
            continue
        if line.startswith("p"):
            fields = line.split()
            if header_seen or len(fields) != 4 or fields[1] != "cnf":
                raise ValueError(f"invalid DIMACS header: {path}")
            header_seen = True
            declared_variables = int(fields[2])
            declared_clauses = int(fields[3])
            if declared_variables < 0 or declared_clauses < 0:
                raise ValueError(f"invalid DIMACS header: {path}")
            continue
        for value in map(int, line.split()):
            if value == 0:
                if not pending:
                    raise ValueError(f"empty DIMACS clause: {path}")
                clauses.append(pending)
                pending = []
            else:
                pending.append(value)
    if not header_seen or pending or len(clauses) != declared_clauses:
        raise ValueError(f"DIMACS clause count mismatch: {path}")
    if clauses and max(
        abs(value) for clause in clauses for value in clause
    ) > declared_variables:
        raise ValueError(f"DIMACS variable range mismatch: {path}")
    return clauses


def _record(prefix: str, index: int, path: Path, expected: bool) -> dict[str, Any]:
    return {
        "id": f"{prefix}-{index:03d}",
        "clauses": parse_dimacs(path),
        "expected": expected,
    }


def partition_sources(
    sat_paths: list[Path], unsat_paths: list[Path]
) -> tuple[list[tuple[Path, bool]], list[tuple[Path, bool]], Path]:
    if (
        len(sat_paths) != SOURCE_COUNT_PER_CLASS
        or len(unsat_paths) != SOURCE_COUNT_PER_CLASS
    ):
        raise ValueError("SATLIB source count mismatch")
    required = PUBLIC_COUNT_PER_CLASS + HIDDEN_COUNT_PER_CLASS + 1
    if required > SOURCE_COUNT_PER_CLASS:
        raise ValueError("SATLIB split counts exceed the available source count")
    sat_paths = sorted(path.resolve() for path in sat_paths)
    unsat_paths = sorted(path.resolve() for path in unsat_paths)
    chooser = random.Random(SPLIT_SEED)
    chooser.shuffle(sat_paths)
    chooser.shuffle(unsat_paths)
    public_pairs = [
        *((path, True) for path in sat_paths[:PUBLIC_COUNT_PER_CLASS]),
        *((path, False) for path in unsat_paths[:PUBLIC_COUNT_PER_CLASS]),
    ]
    hidden_start = PUBLIC_COUNT_PER_CLASS
    hidden_stop = hidden_start + HIDDEN_COUNT_PER_CLASS
    hidden_pairs = [
        *((path, True) for path in sat_paths[hidden_start:hidden_stop]),
        *((path, False) for path in unsat_paths[hidden_start:hidden_stop]),
    ]
    return public_pairs, hidden_pairs, sat_paths[-1]


def validate_agent_contract(visible: Path) -> dict[str, Any]:
    try:
        contract = json.loads((visible / "task_contract.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("agent task contract is unreadable") from exc
    expected = {
        "contract_version": "egab.mlgym_satlib_task.v1",
        "task_id": TASK_ID,
        "condition": "condition_agnostic",
        "allowed_edit_surface": ["heuristic.py"],
        "metric_key": PRIMARY_METRIC,
        "metric_direction": "increase",
    }
    for key, value in expected.items():
        if contract.get(key) != value:
            raise ValueError(f"agent task contract mismatch: {key}")
    return contract


def build(
    *,
    output: Path,
    launcher: Path,
    visible_workspace: Path,
    uf_root: Path,
    uuf_root: Path,
    uf_archive: Path,
    uuf_archive: Path,
) -> dict[str, object]:
    target = output.expanduser().resolve()
    if target.exists():
        raise FileExistsError(target)
    if _sha256(uf_archive.expanduser().resolve()) != UF50_SHA256:
        raise ValueError("uf50 archive hash mismatch")
    if _sha256(uuf_archive.expanduser().resolve()) != UUF50_SHA256:
        raise ValueError("uuf50 archive hash mismatch")
    sat_paths = sorted(uf_root.expanduser().resolve().rglob("*.cnf"))
    unsat_paths = sorted(uuf_root.expanduser().resolve().rglob("*.cnf"))
    public_pairs, hidden_pairs, warmup_path = partition_sources(sat_paths, unsat_paths)
    visible = visible_workspace.expanduser().resolve()
    validate_agent_contract(visible)
    launcher = launcher.expanduser().resolve()
    if not launcher.is_file():
        raise FileNotFoundError(launcher)
    config = {
        "contract_version": "egab.mlgym_satlib_owner.v1",
        "task_id": TASK_ID,
        "timing_repetitions": 3,
        "instance_timeout_seconds": 10.0,
        "warmup": {"clauses": parse_dimacs(warmup_path)},
        "public": [
            _record("public", index, path, expected)
            for index, (path, expected) in enumerate(public_pairs, 1)
        ],
        "hidden": [
            _record("hidden", index, path, expected)
            for index, (path, expected) in enumerate(hidden_pairs, 1)
        ],
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{target.name}-", dir=target.parent))
    try:
        root = staging / "package"
        owner = root / "owner_eval"
        agent = root / "agent_seed"
        owner.mkdir(parents=True)
        agent.mkdir()
        for name in AGENT_FILES:
            source = visible / name
            if not source.is_file():
                raise FileNotFoundError(f"declared agent file is missing: {name}")
            shutil.copy2(source, agent / name)
        shutil.copy2(launcher, owner / "launcher.py")
        shutil.copy2(agent / "solver.py", owner / "solver.py")
        shutil.copy2(agent / "heuristic.py", owner / "starter.py")
        (owner / "owner_config.json").write_text(
            json.dumps(config, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        manifest: dict[str, object] = {
            "contract_version": "egab.mlgym_satlib_build.v1",
            "task_id": TASK_ID,
            "condition": "condition_agnostic",
            "counted": False,
            "selection_status": "frozen_before_native_or_treatment",
            "benchmark_adaptation": (
                "MLGym 3SATTime interface with SATLIB uf50/uuf50 owner data"
            ),
            "mlgym_commit": MLGYM_COMMIT,
            "uf50_sha256": UF50_SHA256,
            "uuf50_sha256": UUF50_SHA256,
            "split_counts": {
                "public": 2 * PUBLIC_COUNT_PER_CLASS,
                "hidden": 2 * HIDDEN_COUNT_PER_CLASS,
            },
            "split_seed": SPLIT_SEED,
            "owner_instance_ids_visible": False,
            "results_visible": False,
            "starter_sha256": _sha256(agent / "heuristic.py"),
            "solver_sha256": _sha256(agent / "solver.py"),
            "owner_config_sha256": _sha256(owner / "owner_config.json"),
            "evaluator_sha256": evaluator_sha256(owner),
        }
        (root / "build_manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        if target.exists():
            raise FileExistsError(target)
        root.rename(target)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--launcher", type=Path, required=True)
    parser.add_argument("--visible-workspace", type=Path, required=True)
    parser.add_argument("--uf-root", type=Path, required=True)
    parser.add_argument("--uuf-root", type=Path, required=True)
    parser.add_argument("--uf-archive", type=Path, required=True)
    parser.add_argument("--uuf-archive", type=Path, required=True)
    args = parser.parse_args(argv)
    manifest = build(
        output=args.output,
        launcher=args.launcher,
        visible_workspace=args.visible_workspace,
        uf_root=args.uf_root,
        uuf_root=args.uuf_root,
        uf_archive=args.uf_archive,
        uuf_archive=args.uuf_archive,
    )
    print(json.dumps(manifest, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
