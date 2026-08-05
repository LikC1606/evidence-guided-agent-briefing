#!/usr/bin/env python3
"""Select and freeze leakage-isolated LLM-SRBench native canaries."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any, Iterable

import h5py
import numpy as np


SOURCE_URL = "https://github.com/deep-symbolic-mathematics/llm-srbench"
SOURCE_COMMIT = "6fdbe409b75ea749c0a93c69b6861637d804dec4"
DATASET_URL = "https://huggingface.co/datasets/nnheui/llm-srbench"
DATASET_REVISION = "4f22d48100d94125d3af1e7bd40897fcc7f9597d"
DEFAULT_SELECTION_SEED = "egab-llm-srbench-native-screen-v1"
BENCHMARK_SUBSETS = {"lsr_transform", "lsr_synth"}
HIDDEN_EVALUATION_SPLITS = {"test", "ood_test"}
PUBLIC_VALIDATION_STRATEGIES = {"random_in_support", "future_support_edge"}
EVALUATION_REGIMES = {"iid_generalization", "future_support_extrapolation"}


def _sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def load_metadata(path: Path) -> list[dict[str, Any]]:
    source = path.expanduser().resolve()
    if source.suffix.lower() == ".json":
        payload = json.loads(source.read_text(encoding="utf-8"))
        if not isinstance(payload, list) or not all(isinstance(row, dict) for row in payload):
            raise ValueError("metadata JSON must contain a list of objects")
        return payload
    try:
        import pyarrow.parquet as parquet
    except ImportError as exc:  # pragma: no cover - exercised only in minimal installs.
        raise RuntimeError("pyarrow is required to read official Parquet metadata") from exc
    return parquet.read_table(source).to_pylist()


def _sample_group(
    sample_file: h5py.File,
    problem_name: str,
    *,
    benchmark_subset: str = "lsr_transform",
    dataset_identifier: str | None = None,
) -> h5py.Group:
    if benchmark_subset not in BENCHMARK_SUBSETS:
        raise ValueError(f"unsupported LLM-SRBench subset: {benchmark_subset}")
    if benchmark_subset == "lsr_synth":
        if not dataset_identifier:
            raise ValueError("LSR-Synth requires a dataset identifier")
        path = f"/lsr_synth/{dataset_identifier}/{problem_name}"
    else:
        if dataset_identifier is not None:
            raise ValueError("LSR-Transform does not use a dataset identifier")
        path = f"/lsr_transform/{problem_name}"
    if path not in sample_file:
        raise ValueError(f"missing official sample group: {path}")
    group = sample_file[path]
    if not isinstance(group, h5py.Group):
        raise ValueError(f"official sample path is not a group: {path}")
    return group


def _split_array(group: h5py.Group, name: str) -> np.ndarray:
    if name not in group:
        raise ValueError(f"missing official split: {name}")
    values = np.asarray(group[name][...], dtype=np.float64)
    if values.ndim != 2 or values.shape[1] < 3:
        raise ValueError(f"official split must be a 2D output-plus-input array: {name}")
    if not np.all(np.isfinite(values)):
        raise ValueError(f"official split contains non-finite values: {name}")
    return values


def _public_metadata(row: dict[str, Any]) -> dict[str, Any]:
    required = ("name", "symbols", "symbol_descs", "symbol_properties")
    if any(key not in row for key in required):
        raise ValueError("LLM-SRBench metadata row is incomplete")
    name = row["name"]
    symbols = row["symbols"]
    descriptions = row["symbol_descs"]
    properties = row["symbol_properties"]
    if not isinstance(name, str) or not name:
        raise ValueError("problem name must be non-empty")
    if not all(isinstance(value, list) for value in (symbols, descriptions, properties)):
        raise ValueError(f"symbol metadata must use lists: {name}")
    if not (len(symbols) == len(descriptions) == len(properties)):
        raise ValueError(f"symbol metadata lengths differ: {name}")
    if len(symbols) < 3 or not all(isinstance(value, str) and value for value in symbols):
        raise ValueError(f"at least two named inputs are required: {name}")
    if not all(isinstance(value, str) and value.strip() for value in descriptions):
        raise ValueError(f"all symbols require literature-searchable descriptions: {name}")
    return {
        "name": name,
        "symbols": list(symbols),
        "symbol_descs": list(descriptions),
        "symbol_properties": list(properties),
    }


def select_candidates(
    metadata_rows: Iterable[dict[str, Any]],
    *,
    samples_path: Path,
    count: int = 3,
    selection_seed: str = DEFAULT_SELECTION_SEED,
    minimum_train_rows: int = 64,
    minimum_test_rows: int = 32,
    maximum_inputs: int = 8,
    benchmark_subset: str = "lsr_transform",
    dataset_identifier: str | None = None,
) -> dict[str, Any]:
    """Select by public metadata, sample shape, and a predeclared stable hash."""

    if count <= 0:
        raise ValueError("candidate count must be positive")
    eligible: list[dict[str, Any]] = []
    rejected: list[dict[str, str]] = []
    with h5py.File(samples_path.expanduser().resolve(), "r") as sample_file:
        for raw in metadata_rows:
            public = _public_metadata(raw)
            name = public["name"]
            try:
                group = _sample_group(
                    sample_file,
                    name,
                    benchmark_subset=benchmark_subset,
                    dataset_identifier=dataset_identifier,
                )
                train = _split_array(group, "train")
                test = _split_array(group, "test")
                if train.shape[1] != len(public["symbols"]):
                    raise ValueError("sample columns do not match symbol count")
                if test.shape[1] != len(public["symbols"]):
                    raise ValueError("test columns do not match symbol count")
                if train.shape[0] < minimum_train_rows or test.shape[0] < minimum_test_rows:
                    raise ValueError("insufficient sample rows")
                input_count = train.shape[1] - 1
                if input_count > maximum_inputs:
                    raise ValueError("too many inputs for the fast screen")
                if float(np.var(train[:, 0])) <= 0.0:
                    raise ValueError("constant training target")
            except ValueError as exc:
                rejected.append({"name": name, "reason": str(exc)})
                continue
            rank_key = f"{selection_seed}\0"
            if dataset_identifier is not None:
                rank_key += f"{dataset_identifier}\0"
            rank = _sha256_bytes(f"{rank_key}{name}".encode("utf-8"))
            eligible.append(
                {
                    "name": name,
                    "rank_sha256": rank,
                    "input_count": input_count,
                    "train_rows": int(train.shape[0]),
                    "test_rows": int(test.shape[0]),
                }
            )
    eligible.sort(key=lambda row: (row["rank_sha256"], row["name"]))
    selected = eligible[:count]
    if len(selected) < count:
        raise ValueError(f"only {len(selected)} eligible tasks for requested count {count}")
    return {
        "contract_version": "egab.llm_srbench_blind_selection.v1",
        "benchmark_subset": benchmark_subset,
        "dataset_identifier": dataset_identifier,
        "selection_seed": selection_seed,
        "selection_fields": [
            "problem_name",
            "symbol_count",
            "symbol_description_completeness",
            "train_shape",
            "test_shape",
            "finite_values",
            "target_variance",
            "stable_hash_rank",
        ],
        "forbidden_selection_fields": [
            "target_expression",
            "treatment_output",
            "prior_property",
            "agent_action",
        ],
        "selected": selected,
        "eligible_count": len(eligible),
        "rejected": sorted(rejected, key=lambda row: row["name"]),
    }


def _take_rows(values: np.ndarray, indices: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    selected = values[indices]
    return selected[:, 1:].copy(), selected[:, 0].copy()


def _split_indices(
    values: np.ndarray,
    *,
    seed: int,
    agent_train_limit: int,
    public_validation_limit: int,
    strategy: str,
) -> tuple[np.ndarray, np.ndarray]:
    row_count = int(values.shape[0])
    if row_count < 2:
        raise ValueError("at least two training rows are required")
    rng = np.random.default_rng(seed)
    validation_count = min(public_validation_limit, max(1, row_count // 5))
    train_count = min(agent_train_limit, row_count - validation_count)
    if train_count < 1:
        raise ValueError("training split is empty")
    if strategy == "random_in_support":
        order = rng.permutation(row_count)
        validation = order[:validation_count]
        train = order[validation_count : validation_count + train_count]
    elif strategy == "future_support_edge":
        if values.ndim != 2 or values.shape[1] < 2:
            raise ValueError("future-support validation requires an ordering input")
        order = np.argsort(values[:, 1], kind="stable")
        validation = order[-validation_count:]
        eligible = order[:-validation_count]
        train = rng.permutation(eligible)[:train_count]
    else:
        raise ValueError(f"unsupported public validation strategy: {strategy}")
    return train, validation


def _limited_indices(row_count: int, *, seed: int, limit: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return rng.permutation(row_count)[: min(row_count, limit)]


def _starter_source(training_mean: float) -> str:
    return f'''import numpy as np


def predict(X):
    """Return one prediction for each row of X."""
    X = np.asarray(X, dtype=float)
    return np.full(X.shape[0], {training_mean!r}, dtype=float)
'''


def _program(
    public: dict[str, Any],
    *,
    evaluation_regime: str = "iid_generalization",
    required_validation_kind: str | None = None,
) -> str:
    output_symbol = public["symbols"][0]
    inputs = public["symbols"][1:]
    if evaluation_regime == "future_support_extrapolation":
        evaluation_text = f'''The primary endpoint is near-future extrapolation beyond the largest observed
value of `{inputs[0]}`. Hidden inputs and labels remain owner-only. Select the
submitted equation using support-edge validation: stably order visible rows by
`{inputs[0]}`, fit on the earliest 80 percent, and validate on the latest 20
percent. Random folds may be secondary but cannot be the sole selection rule.
Record `validation_kind="{required_validation_kind}"` in the method binding.
'''
    else:
        evaluation_text = ""
    return f'''# LLM-SRBench Scientific Equation Discovery

Discover a mathematical relation for output `{output_symbol}` from inputs
`{", ".join(inputs)}`. Public variable meanings are in `task.json`; observations
are in `train_data.npz` as arrays `X` and `y` with columns ordered exactly as
`task.json`.

`train_data.npz` is agent-visible scientific evidence. You are explicitly
allowed and expected to load it with a bounded local analysis command and use
both `X` and `y` to fit or reject equations. The file-access restriction below
applies to submitted `solution.py`, not to local analysis during the round.

Edit only `solution.py` and keep the API `predict(X) -> one finite value per
row`. The equation and algorithm spaces are open: no candidate expression,
operator family, or route is supplied. NumPy, `math`, and `scipy.special` are
available. File, process, environment, network, reflection, serialization, and
dynamic-code access from `solution.py` are forbidden.

{evaluation_text}
This NATIVE screen supplies no evidence bundle or prior. Round 1 receives one
numeric result on a held-out subset of the official training split. Round 2 is
evaluated once on the official test split. Do not search for the benchmark
answer or inspect owner files, hidden data, sibling runs, or historical outputs.
'''


def build(
    *,
    output: Path,
    metadata_path: Path,
    samples_path: Path,
    problem_name: str,
    launcher: Path,
    split_seed: int = 1606,
    agent_train_limit: int = 384,
    public_validation_limit: int = 128,
    hidden_test_limit: int = 1024,
    hidden_evaluation_split: str = "test",
    public_validation_strategy: str = "random_in_support",
    evaluation_regime: str = "iid_generalization",
    benchmark_subset: str = "lsr_transform",
    dataset_identifier: str | None = None,
) -> dict[str, Any]:
    root = output.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    if hidden_evaluation_split not in HIDDEN_EVALUATION_SPLITS:
        raise ValueError(
            f"unsupported hidden evaluation split: {hidden_evaluation_split}"
        )
    if public_validation_strategy not in PUBLIC_VALIDATION_STRATEGIES:
        raise ValueError(
            f"unsupported public validation strategy: {public_validation_strategy}"
        )
    if evaluation_regime not in EVALUATION_REGIMES:
        raise ValueError(f"unsupported evaluation regime: {evaluation_regime}")
    if evaluation_regime == "future_support_extrapolation" and (
        hidden_evaluation_split != "ood_test"
        or public_validation_strategy != "future_support_edge"
    ):
        raise ValueError(
            "future-support extrapolation requires ood_test and future_support_edge"
        )
    required_validation_kind = (
        "support_edge"
        if evaluation_regime == "future_support_extrapolation"
        else None
    )
    rows = load_metadata(metadata_path)
    matches = [row for row in rows if row.get("name") == problem_name]
    if len(matches) != 1:
        raise ValueError(f"expected exactly one metadata row for {problem_name}")
    raw = matches[0]
    public = _public_metadata(raw)
    expression = raw.get("expression")
    if not isinstance(expression, str) or not expression:
        raise ValueError("private target expression is missing")
    with h5py.File(samples_path.expanduser().resolve(), "r") as sample_file:
        group = _sample_group(
            sample_file,
            problem_name,
            benchmark_subset=benchmark_subset,
            dataset_identifier=dataset_identifier,
        )
        official_train = _split_array(group, "train")
        official_test = _split_array(group, hidden_evaluation_split)
    if official_train.shape[1] != len(public["symbols"]):
        raise ValueError("training columns do not match symbol metadata")
    if official_test.shape[1] != len(public["symbols"]):
        raise ValueError("test columns do not match symbol metadata")
    train_indices, validation_indices = _split_indices(
        official_train,
        seed=split_seed,
        agent_train_limit=agent_train_limit,
        public_validation_limit=public_validation_limit,
        strategy=public_validation_strategy,
    )
    hidden_indices = _limited_indices(
        official_test.shape[0], seed=split_seed + 1, limit=hidden_test_limit
    )
    train_X, train_y = _take_rows(official_train, train_indices)
    validation_X, validation_y = _take_rows(official_train, validation_indices)
    hidden_X, hidden_y = _take_rows(official_test, hidden_indices)

    owner = root / "owner_eval"
    agent = root / "agent_seed"
    owner.mkdir(parents=True)
    agent.mkdir(parents=True)
    np.savez_compressed(agent / "train_data.npz", X=train_X, y=train_y)
    np.savez_compressed(
        owner / "public_validation.npz", X=validation_X, y=validation_y
    )
    np.savez_compressed(owner / "hidden_test.npz", X=hidden_X, y=hidden_y)
    starter = _starter_source(float(np.mean(train_y)))
    (agent / "solution.py").write_text(starter, encoding="utf-8")
    (owner / "starter.py").write_text(starter, encoding="utf-8")
    starter_sha256 = _sha256(agent / "solution.py")
    shutil.copy2(launcher.expanduser().resolve(), owner / "launcher.py")
    subset_label = "LSR-Transform" if benchmark_subset == "lsr_transform" else "LSR-Synth"
    task_slug = benchmark_subset.replace("_", "-")
    if dataset_identifier:
        task_slug += "-" + dataset_identifier.replace("_", "-")
    task_id = f"llm-srbench-{task_slug}-{problem_name}-native-v1"
    benchmark_label = subset_label
    if dataset_identifier:
        benchmark_label += f"/{dataset_identifier}"
    _write_json(
        agent / "task.json",
        {
            "contract_version": "egab.llm_srbench_public_task.v1",
            "task_id": task_id,
            "benchmark_problem_name": problem_name,
            "benchmark_subset": subset_label,
            "dataset_identifier": dataset_identifier,
            "output_symbol": public["symbols"][0],
            "input_symbols": public["symbols"][1:],
            "symbols": public["symbols"],
            "symbol_descriptions": public["symbol_descs"],
            "symbol_properties": public["symbol_properties"],
            "train_rows": int(train_X.shape[0]),
            "input_count": int(train_X.shape[1]),
            "target_expression_available": False,
            "evaluation_regime": evaluation_regime,
            "ordering_input": public["symbols"][1],
            "required_validation_kind": required_validation_kind,
        },
    )
    (agent / "program.md").write_text(
        _program(
            public,
            evaluation_regime=evaluation_regime,
            required_validation_kind=required_validation_kind,
        ),
        encoding="utf-8",
    )
    (agent / "round_ledger.md").write_text("# Round 0\n", encoding="utf-8")
    (agent / "feedback_history.json").write_text("[]\n", encoding="utf-8")
    _write_json(
        agent / "task_contract.json",
        {
            "contract_version": "egab.llm_srbench_task_contract.v1",
            "task_id": task_id,
            "benchmark": f"LLM-SRBench {benchmark_label}, ICML 2025 Oral",
            "source_commit": SOURCE_COMMIT,
            "dataset_revision": DATASET_REVISION,
            "allowed_edit_surface": ["solution.py"],
            "proposal_space": "open_equation_program",
            "primary_metric": "nmse",
            "primary_metric_direction": "decrease",
            "secondary_metrics": ["r2", "acc_0_1"],
            "round_budget": 2,
            "round_time_gate_seconds": 180,
            "agent_train_rows": int(train_X.shape[0]),
            "public_validation_rows": int(validation_X.shape[0]),
            "hidden_test_rows": int(hidden_X.shape[0]),
            "evaluation_regime": evaluation_regime,
            "ordering_input": public["symbols"][1],
            "public_validation_strategy": public_validation_strategy,
            "required_validation_kind": required_validation_kind,
            "owner_only": [
                "target expression",
                "held-out validation labels",
                "official test data and labels",
                "private metric computation",
            ],
        },
    )
    _write_json(
        agent / "run_contract.json",
        {
            "contract_version": "egab.llm_srbench_native_round.v1",
            "task_id": task_id,
            "condition": "NATIVE_screen_only",
            "arm": "NO_PRIOR",
            "round": 1,
            "round_budget": 2,
            "allowed_edit_surface": ["solution.py"],
            "starting_code_sha256": starter_sha256,
            "proposal_space": "open_equation_program",
            "prior_available": False,
            "online_prior_update": False,
            "owner_feedback_only": True,
            "artifact_bundle_sha256": "0" * 64,
        },
    )
    _write_json(
        owner / "owner_config.json",
        {
            "contract_version": "egab.llm_srbench_owner_config.v1",
            "task_id": task_id,
            "problem_name": problem_name,
            "benchmark_subset": subset_label,
            "dataset_identifier": dataset_identifier,
            "source_commit": SOURCE_COMMIT,
            "dataset_revision": DATASET_REVISION,
            "public_validation_rows": int(validation_X.shape[0]),
            "hidden_test_rows": int(hidden_X.shape[0]),
            "hidden_evaluation_split": hidden_evaluation_split,
            "evaluation_regime": evaluation_regime,
            "public_validation_strategy": public_validation_strategy,
            "primary_metric": "nmse",
            "primary_metric_direction": "decrease",
            "secondary_metrics": ["r2", "acc_0_1"],
        },
    )
    _write_json(
        owner / "answer_key.json",
        {
            "contract_version": "egab.llm_srbench_private_answer.v1",
            "problem_name": problem_name,
            "expression": expression,
            "expression_sha256": _sha256_bytes(expression.encode("utf-8")),
        },
    )
    manifest = {
        "contract_version": "egab.llm_srbench_native_build.v1",
        "task_id": task_id,
        "condition": "NATIVE_screen_only",
        "counted": False,
        "benchmark_subset": subset_label,
        "dataset_identifier": dataset_identifier,
        "problem_name": problem_name,
        "source_url": SOURCE_URL,
        "source_commit": SOURCE_COMMIT,
        "dataset_url": DATASET_URL,
        "dataset_revision": DATASET_REVISION,
        "metadata_sha256": _sha256(metadata_path.expanduser().resolve()),
        "samples_sha256": _sha256(samples_path.expanduser().resolve()),
        "expression_sha256": _sha256_bytes(expression.encode("utf-8")),
        "target_expression_visible_in_agent_seed": False,
        "owner_tree_visible_in_agent_seed": False,
        "agent_train_rows": int(train_X.shape[0]),
        "public_validation_rows": int(validation_X.shape[0]),
        "hidden_test_rows": int(hidden_X.shape[0]),
        "hidden_evaluation_split": hidden_evaluation_split,
        "evaluation_regime": evaluation_regime,
        "public_validation_strategy": public_validation_strategy,
        "required_validation_kind": required_validation_kind,
        "split_seed": split_seed,
        "allowed_edit_surface": ["solution.py"],
        "proposal_space": "open_equation_program",
        "owner_launcher_sha256": _sha256(owner / "launcher.py"),
        "owner_config_sha256": _sha256(owner / "owner_config.json"),
        "starter_sha256": starter_sha256,
    }
    _write_json(root / "build_manifest.json", manifest)
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    select_parser = subparsers.add_parser("select")
    select_parser.add_argument("--metadata", type=Path, required=True)
    select_parser.add_argument("--samples", type=Path, required=True)
    select_parser.add_argument("--count", type=int, default=3)
    select_parser.add_argument("--selection-seed", default=DEFAULT_SELECTION_SEED)
    select_parser.add_argument(
        "--benchmark-subset", choices=sorted(BENCHMARK_SUBSETS), default="lsr_transform"
    )
    select_parser.add_argument("--dataset-identifier")
    select_parser.add_argument("--output", type=Path, required=True)
    build_parser = subparsers.add_parser("build")
    build_parser.add_argument("--metadata", type=Path, required=True)
    build_parser.add_argument("--samples", type=Path, required=True)
    build_parser.add_argument("--problem-name", required=True)
    build_parser.add_argument("--launcher", type=Path, required=True)
    build_parser.add_argument("--output", type=Path, required=True)
    build_parser.add_argument(
        "--benchmark-subset", choices=sorted(BENCHMARK_SUBSETS), default="lsr_transform"
    )
    build_parser.add_argument("--dataset-identifier")
    build_parser.add_argument(
        "--hidden-evaluation-split",
        choices=sorted(HIDDEN_EVALUATION_SPLITS),
        default="test",
    )
    build_parser.add_argument(
        "--public-validation-strategy",
        choices=sorted(PUBLIC_VALIDATION_STRATEGIES),
        default="random_in_support",
    )
    build_parser.add_argument(
        "--evaluation-regime",
        choices=sorted(EVALUATION_REGIMES),
        default="iid_generalization",
    )
    args = parser.parse_args(argv)
    if args.command == "select":
        report = select_candidates(
            load_metadata(args.metadata),
            samples_path=args.samples,
            count=args.count,
            selection_seed=args.selection_seed,
            benchmark_subset=args.benchmark_subset,
            dataset_identifier=args.dataset_identifier,
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        _write_json(args.output.resolve(), report)
    else:
        report = build(
            output=args.output,
            metadata_path=args.metadata,
            samples_path=args.samples,
            problem_name=args.problem_name,
            launcher=args.launcher,
            benchmark_subset=args.benchmark_subset,
            dataset_identifier=args.dataset_identifier,
            hidden_evaluation_split=args.hidden_evaluation_split,
            public_validation_strategy=args.public_validation_strategy,
            evaluation_regime=args.evaluation_regime,
        )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
