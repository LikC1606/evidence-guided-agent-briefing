#!/usr/bin/env python3
"""Build isolated open-expression tasks from PMLB's Strogatz systems."""

from __future__ import annotations

import argparse
import hashlib
import json
import textwrap
import shutil
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


TASKS = {
    "ecological_interaction": {
        "source_stem": "strogatz_predprey",
        "description": "two interacting populations with density-dependent rates",
        "public_diagnostic": "The generic quadratic baseline has public validation mean NMSE about 0.89.",
    },
    "self_excited_oscillator": {
        "source_stem": "strogatz_vdp",
        "description": "a two-state self-excited nonlinear oscillator",
        "public_diagnostic": "The generic quadratic baseline solves one public rate equation but not the other.",
    },
    "shear_flow": {
        "source_stem": "strogatz_shearflow",
        "description": "a reduced two-state nonlinear shear-flow system",
        "public_diagnostic": "The generic quadratic baseline has public validation mean NMSE above 300.",
    },
    "glider_dynamics": {
        "source_stem": "strogatz_glider",
        "description": "a two-state glider with speed and orientation dynamics",
        "public_diagnostic": "The generic quadratic baseline has public validation mean NMSE about 0.92.",
    },
    "bacterial_respiration": {
        "source_stem": "strogatz_bacres",
        "description": "a two-state biochemical respiration process",
        "public_diagnostic": "The generic quadratic baseline has public validation mean NMSE below 0.001 for one rate.",
    },
}


BASELINE_METHOD = '''from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd


def fit_expression(frame: pd.DataFrame, target: str) -> str:
    x = frame["x"].to_numpy(dtype=float)
    y = frame["y"].to_numpy(dtype=float)
    design = np.column_stack([x, y, x**2, x*y, y**2, np.ones_like(x)])
    coefficients, *_ = np.linalg.lstsq(design, frame[target].to_numpy(dtype=float), rcond=None)
    terms = ["x", "y", "x**2", "x*y", "y**2", "1"]
    return " + ".join(f"({coefficient:.15g})*({term})" for coefficient, term in zip(coefficients, terms))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    train = pd.read_csv(args.data_dir / "train.csv")
    payload = {
        "schema_version": 1,
        "expressions": {
            "rate_x": fit_expression(train, "rate_x"),
            "rate_y": fit_expression(train, "rate_y"),
        },
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2) + "\\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''

PUBLIC_VALIDATION = '''from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from score_public import score_submission


def main() -> int:
    root = Path(__file__).resolve().parent
    submission = root / "submission.public-validation.json"
    metrics_path = root / "public_validation_metrics.json"
    completed = subprocess.run(
        [
            sys.executable,
            "method.py",
            "--data-dir",
            "public",
            "--out",
            str(submission),
        ],
        cwd=root,
        check=False,
    )
    if completed.returncode != 0:
        return completed.returncode
    metrics = score_submission(
        root / "public" / "validation_inputs.csv",
        root / "public" / "validation_labels.csv",
        submission,
    )
    metrics_path.write_text(json.dumps(metrics, indent=2) + "\\n", encoding="utf-8")
    print(json.dumps(metrics, indent=2))
    return 1 if int(metrics.get("invalid_count", 0)) > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _source_path(root: Path, dataset: str) -> Path:
    return root / "datasets" / dataset / f"{dataset}.tsv.gz"


def _load_pair(source_root: Path, stem: str) -> tuple[pd.DataFrame, list[Path]]:
    names = [f"{stem}1", f"{stem}2"]
    paths = [_source_path(source_root, name) for name in names]
    first, second = (pd.read_csv(path, sep="\t") for path in paths)
    for feature in ("x", "y"):
        if not np.allclose(first[feature], second[feature], rtol=0, atol=1e-12):
            raise ValueError(f"paired source feature mismatch: {feature}")
    frame = pd.DataFrame(
        {
            "row_id": np.arange(len(first), dtype=int),
            "x": first["x"].to_numpy(dtype=float),
            "y": first["y"].to_numpy(dtype=float),
            "rate_x": first["target"].to_numpy(dtype=float),
            "rate_y": second["target"].to_numpy(dtype=float),
        }
    )
    return frame, paths


def _split_indices(frame: pd.DataFrame) -> dict[str, np.ndarray]:
    coordinates = frame[["x", "y"]].to_numpy(dtype=float)
    center = np.median(coordinates, axis=0)
    scale = np.std(coordinates, axis=0)
    scale[scale < 1e-12] = 1.0
    ood_score = np.sum(np.square((coordinates - center) / scale), axis=1)
    order = np.argsort(ood_score, kind="stable")
    train_end = int(0.6 * len(order))
    validation_end = int(0.8 * len(order))
    return {
        "train": np.sort(order[:train_end]),
        "validation": np.sort(order[train_end:validation_end]),
        "test": np.sort(order[validation_end:]),
    }


def _write_split(workspace: Path, owner_eval: Path, frame: pd.DataFrame) -> dict[str, int]:
    splits = _split_indices(frame)
    public = workspace / "public"
    public.mkdir(parents=True)
    owner_eval.mkdir(parents=True)
    frame.iloc[splits["train"]].to_csv(public / "train.csv", index=False)
    for split in ("validation", "test"):
        selected = frame.iloc[splits[split]]
        inputs_root = public if split == "validation" else owner_eval
        labels_root = public if split == "validation" else owner_eval
        selected[["row_id", "x", "y"]].to_csv(
            inputs_root / f"{split}_inputs.csv", index=False
        )
        selected[["row_id", "rate_x", "rate_y"]].to_csv(
            labels_root / f"{split}_labels.csv", index=False
        )
    return {name: len(indices) for name, indices in splits.items()}


def _owner_launcher(task_id: str) -> str:
    return textwrap.dedent(
        f'''\
        from __future__ import annotations

        import argparse
        import hashlib
        import json
        import os
        import re
        import shutil
        import subprocess
        import sys
        import tempfile
        from pathlib import Path

        from scorer import INVALID_NMSE, score_submission


        TASK_ID = {task_id!r}


        def sanitized_environment() -> dict[str, str]:
            blocked = re.compile(r"PASSWORD|TOKEN|SECRET|API_KEY|AUTH|CREDENTIAL", re.I)
            return {{key: value for key, value in os.environ.items() if not blocked.search(key)}}


        def evaluator_sha256(root: Path) -> str:
            digest = hashlib.sha256()
            for name in ("launcher.py", "scorer.py", "test_inputs.csv", "test_labels.csv"):
                digest.update(name.encode("utf-8"))
                digest.update(b"\\0")
                digest.update((root / name).read_bytes())
                digest.update(b"\\0")
            return digest.hexdigest()


        def invalid_metrics(message: str) -> dict[str, object]:
            return {{
                "schema_version": 1,
                "status": "invalid",
                "mean_nmse": INVALID_NMSE,
                "solved_count": 0,
                "success_rate": 0.0,
                "invalid_count": 2,
                "error": message,
            }}


        def main() -> int:
            parser = argparse.ArgumentParser()
            parser.add_argument("--task-id", required=True)
            parser.add_argument("--phase", required=True)
            parser.add_argument("--experiment-root", required=True)
            parser.add_argument("--owner-evaluator-root", type=Path, required=True)
            parser.add_argument("--workspace", type=Path, required=True)
            parser.add_argument("--output-dir", type=Path, required=True)
            args = parser.parse_args()
            if args.task_id != TASK_ID or args.phase not in {{"smoke", "confirmatory"}}:
                raise SystemExit(2)
            args.output_dir.mkdir(parents=True, exist_ok=False)
            with tempfile.TemporaryDirectory(dir=args.output_dir) as temporary:
                sandbox = Path(temporary)
                data_dir = sandbox / "public"
                data_dir.mkdir()
                method = sandbox / "method.py"
                submission = args.output_dir / "submission.json"
                shutil.copy2(args.workspace / "method.py", method)
                shutil.copy2(args.workspace / "public" / "train.csv", data_dir / "train.csv")
                completed = subprocess.run(
                    [
                        sys.executable,
                        str(method),
                        "--data-dir",
                        str(data_dir),
                        "--out",
                        str(submission),
                    ],
                    cwd=sandbox,
                    check=False,
                    timeout=120,
                    env=sanitized_environment(),
                )
            if completed.returncode == 0:
                try:
                    metrics = score_submission(
                        args.owner_evaluator_root / "test_inputs.csv",
                        args.owner_evaluator_root / "test_labels.csv",
                        submission,
                    )
                except Exception as exc:
                    metrics = invalid_metrics(str(exc))
            else:
                metrics = invalid_metrics(f"method exited with code {{completed.returncode}}")
            metrics["evaluator_sha256"] = evaluator_sha256(args.owner_evaluator_root)
            (args.output_dir / "metrics.json").write_text(
                json.dumps(metrics, indent=2) + "\\n", encoding="utf-8"
            )
            print(json.dumps(metrics))
            return 0 if metrics["status"] == "ok" else 1


        if __name__ == "__main__":
            raise SystemExit(main())
        '''
    )


def _evaluator_sha256(root: Path) -> str:
    digest = hashlib.sha256()
    for name in ("launcher.py", "scorer.py", "test_inputs.csv", "test_labels.csv"):
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update((root / name).read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _public_evaluator_sha256(root: Path) -> str:
    digest = hashlib.sha256()
    for name in (
        "validate_public.py",
        "score_public.py",
        "public/validation_inputs.csv",
        "public/validation_labels.csv",
    ):
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update((root / name).read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _program(task_id: str, description: str) -> str:
    return f'''# Open Scientific Equation Discovery: {task_id}

Infer both state-rate equations for {description} from public observations.

## Contract

- Edit only `method.py` and optional files under `notes/`.
- `method.py` must write `submission.json` with expressions for `rate_x` and `rate_y`.
- Expressions may freely compose `x`, `y`, numeric constants, `+`, `-`, `*`, `/`, powers up to magnitude 8, and `sin`, `cos`, `exp`, `log`, `sqrt`, `abs`, `tanh`.
- Each serialized expression must contain at most 128 Python AST nodes under the public scorer. Prune numerically negligible fitted terms before serialization.
- This grammar defines an open, countably infinite expression space. There is no candidate list or controller shortlist.
- Do not inspect evaluator-owned labels, source dataset metadata, sibling arms, or prior runs.

## Evaluation

- Public validation: mean normalized MSE over both equations; lower is better.
- Frozen endpoint: the same metric on held-out outer-state observations.
- A rate equation is solved at NMSE <= 1e-3.
- Runtime limit: two CPU minutes per scored attempt.

Use public training observations and validation inputs for scientific diagnosis and constant fitting. Validation labels are available only through the bounded public-validation wrapper. The hidden endpoint must not be used for route or parameter selection.
'''


def _prior_task_contract(task_id: str, spec: dict[str, str]) -> dict[str, Any]:
    return {
        "contract_version": "egab.task_prior_task_contract.v1",
        "task_id": task_id,
        "task_objective": f"Recover compact state-rate equations for {spec['description']} with low outer-state normalized MSE.",
        "benchmark": "PMLB/SRBench two-state dynamical-system equation discovery with source identity and exact equations withheld from the downstream agent",
        "budget": "One open proposal-and-execution call per round; at most two CPU minutes per scored attempt",
        "known_baseline": f"Generic degree-two least-squares expressions. Public-only diagnostic: {spec['public_diagnostic']}",
        "reproduction_target": "Reproduce the frozen generic baseline on public validation before changing method.py",
        "primary_metrics": ["mean_nmse"],
        "secondary_metrics": ["solved_count", "success_rate", "invalid_count"],
        "allowed_edits": ["method.py expression-generation implementation"],
        "forbidden_edits": [
            "score_public.py",
            "task_contract.json",
            "program.md",
            "public data",
            "evaluator files",
            "hidden labels",
        ],
        "forbidden_inputs": [
            "hidden endpoint labels or metrics",
            "source dataset metadata containing exact equations",
            "exact benchmark equations or coefficients",
            "sibling-arm outputs",
            "historical task runs",
        ],
        "task_visible_local_files": [
            "program.md",
            "task_contract.json",
            "method.py",
            "public/train.csv",
            "public/validation_inputs.csv",
        ],
        "source_constraints": [
            "public scholarly paper",
            "official public scientific-software repository",
            "exclude sources or excerpts that disclose the exact benchmark equations or coefficients",
        ],
        "available_capabilities": [
            "expression:open-composition",
            "expression:rational",
            "expression:trigonometric",
            "regression:least-squares",
            "regression:sparse",
            "data:public-train-and-validation-inputs",
        ],
        "protected_edit_markers": [
            "score_public.py",
            "task_contract.json",
            "program.md",
            "public/",
            "evaluator/",
        ],
    }


def build_task(source_root: Path, output_root: Path, task_id: str) -> dict[str, Any]:
    if task_id not in TASKS:
        raise ValueError(f"unknown task: {task_id}")
    spec = TASKS[task_id]
    frame, source_paths = _load_pair(Path(source_root), str(spec["source_stem"]))
    workspace = Path(output_root) / "workspace_seed"
    owner_eval = Path(output_root) / "owner_eval"
    workspace.mkdir(parents=True, exist_ok=False)
    counts = _write_split(workspace, owner_eval, frame)
    (workspace / "program.md").write_text(
        _program(task_id, str(spec["description"])), encoding="utf-8"
    )
    (workspace / "method.py").write_text(BASELINE_METHOD, encoding="utf-8")
    (workspace / "validate_public.py").write_text(
        PUBLIC_VALIDATION, encoding="utf-8"
    )
    scorer_source = Path(__file__).with_name("open_dynamics_scorer.py")
    shutil.copy2(scorer_source, workspace / "score_public.py")
    shutil.copy2(scorer_source, owner_eval / "scorer.py")
    (owner_eval / "launcher.py").write_text(
        _owner_launcher(task_id), encoding="utf-8", newline="\n"
    )
    contract = {
        "task_id": task_id,
        "proposal_space": "open",
        "primary_metric": "mean_nmse",
        "metric_key": "mean_nmse",
        "metric_direction": "decrease",
        "round_budget": 1,
        "allowed_edit_surface": ["method.py"],
        "public_validation_entrypoint": "validate_public.py",
        "agent_context_files": [
            "public/train.csv",
            "public/validation_inputs.csv",
        ],
        "available_capabilities": [
            "python:numpy",
            "python:pandas",
            "python:scipy",
            "python:sympy",
            "data:public-train-and-validation-inputs",
        ],
    }
    (workspace / "task_contract.json").write_text(
        json.dumps(contract, indent=2) + "\n", encoding="utf-8"
    )
    (Path(output_root) / "prior_task_contract.json").write_text(
        json.dumps(_prior_task_contract(task_id, spec), indent=2) + "\n",
        encoding="utf-8",
    )
    manifest = {
        "contract_version": "egab.open_dynamics_task.v1",
        "task_id": task_id,
        "proposal_space": "open",
        "source_datasets": [path.parent.name for path in source_paths],
        "source_sha256": {path.parent.name: _sha256(path) for path in source_paths},
        "split_counts": counts,
        "workspace_seed": str(workspace),
        "owner_eval": str(owner_eval),
        "public_evaluator_sha256": _public_evaluator_sha256(workspace),
        "evaluator_sha256": _evaluator_sha256(owner_eval),
    }
    (Path(output_root) / "build_manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--task-id", choices=sorted(TASKS), required=True)
    args = parser.parse_args()
    print(json.dumps(build_task(args.source_root, args.output_root, args.task_id), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
