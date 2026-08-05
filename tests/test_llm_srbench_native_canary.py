from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import h5py
import numpy as np

from scripts.build_llm_srbench_native_canary import (
    build,
    main as build_main,
    select_candidates,
)
from scripts.llm_srbench_owner_launcher import (
    audit_candidate_source,
    build_egab_lite_native_screen_artifact,
    decide_native_screen,
    score_candidate,
)
from scripts.run_llm_srbench_native_trial import (
    MODEL,
    REASONING_EFFORT,
    _owner_round,
    _quest_id,
    _write_round_contract,
)
from scripts import run_llm_srbench_native_trial as native_trial


ROOT = Path(__file__).resolve().parents[1]


def _fixture(
    tmp_path: Path,
    problem_count: int = 6,
    *,
    benchmark_subset: str = "lsr_transform",
    dataset_identifier: str | None = None,
) -> tuple[Path, Path, list[dict]]:
    metadata_path = tmp_path / "metadata.json"
    samples_path = tmp_path / "samples.hdf5"
    rows: list[dict] = []
    with h5py.File(samples_path, "w") as sample_file:
        root = sample_file.create_group(benchmark_subset)
        if dataset_identifier is not None:
            root = root.create_group(dataset_identifier)
        for index in range(problem_count):
            name = f"blind-problem-{index:02d}"
            rows.append(
                {
                    "name": name,
                    "symbols": ["target", "x", "z"],
                    "symbol_descs": [
                        "Measured output",
                        "First physical input",
                        "Second physical input",
                    ],
                    "symbol_properties": ["variable", "variable", "variable"],
                    "expression": f"PRIVATE_FORMULA_{index}",
                }
            )
            rng = np.random.default_rng(1000 + index)
            train_X = rng.normal(size=(120, 2))
            test_X = rng.normal(size=(60, 2))
            train_y = 2.0 * train_X[:, 0] - 0.5 * train_X[:, 1] + index
            test_y = 2.0 * test_X[:, 0] - 0.5 * test_X[:, 1] + index
            ood_y = np.full(test_X.shape[0], 100.0 + index)
            group = root.create_group(name)
            group.create_dataset("train", data=np.column_stack([train_y, train_X]))
            group.create_dataset("test", data=np.column_stack([test_y, test_X]))
            group.create_dataset("ood_test", data=np.column_stack([ood_y, test_X]))
    metadata_path.write_text(json.dumps(rows), encoding="utf-8")
    return metadata_path, samples_path, rows


def test_blind_selection_does_not_read_target_expression(tmp_path: Path) -> None:
    _, samples_path, rows = _fixture(tmp_path)
    first = select_candidates(rows, samples_path=samples_path, count=3)
    changed = [{**row, "expression": f"CHANGED_{index}"} for index, row in enumerate(rows)]
    second = select_candidates(changed, samples_path=samples_path, count=3)

    assert first["selected"] == second["selected"]
    assert "target_expression" in first["forbidden_selection_fields"]
    assert first["eligible_count"] == len(rows)


def test_synth_selection_hash_is_scoped_to_dataset_identifier(tmp_path: Path) -> None:
    _, samples_path, rows = _fixture(
        tmp_path,
        benchmark_subset="lsr_synth",
        dataset_identifier="phys_osc",
    )
    first = select_candidates(
        rows,
        samples_path=samples_path,
        count=3,
        benchmark_subset="lsr_synth",
        dataset_identifier="phys_osc",
    )
    assert first["dataset_identifier"] == "phys_osc"
    selected = first["selected"][0]
    expected = hashlib.sha256(
        f"{first['selection_seed']}\0phys_osc\0{selected['name']}".encode()
    ).hexdigest()
    assert selected["rank_sha256"] == expected


def test_build_isolates_formula_and_hidden_data(tmp_path: Path) -> None:
    metadata_path, samples_path, rows = _fixture(tmp_path)
    problem = rows[2]
    output = tmp_path / "canary"
    manifest = build(
        output=output,
        metadata_path=metadata_path,
        samples_path=samples_path,
        problem_name=problem["name"],
        launcher=ROOT / "scripts" / "llm_srbench_owner_launcher.py",
    )

    agent = output / "agent_seed"
    owner = output / "owner_eval"
    program = (agent / "program.md").read_text(encoding="utf-8")
    public_task = json.loads((agent / "task.json").read_text(encoding="utf-8"))
    run_contract = json.loads(
        (agent / "run_contract.json").read_text(encoding="utf-8")
    )
    agent_bytes = b"\n".join(
        path.read_bytes() for path in sorted(agent.rglob("*")) if path.is_file()
    )
    assert problem["expression"].encode("utf-8") not in agent_bytes
    assert public_task["target_expression_available"] is False
    assert manifest["target_expression_visible_in_agent_seed"] is False
    assert manifest["owner_tree_visible_in_agent_seed"] is False
    assert manifest["hidden_evaluation_split"] == "test"
    assert run_contract["starting_code_sha256"] == manifest["starter_sha256"]
    assert "agent-visible scientific evidence" in program
    assert "allowed and expected to load it" in program
    assert "not to local analysis during the round" in program
    assert (agent / "task_contract.json").is_file()
    assert (owner / "answer_key.json").is_file()
    assert not (agent / "hidden_test.npz").exists()
    with np.load(agent / "train_data.npz", allow_pickle=False) as train:
        assert train["X"].shape == (96, 2)
        assert train["y"].shape == (96,)


def test_build_supports_official_lsr_synth_group_path(tmp_path: Path) -> None:
    metadata_path, samples_path, rows = _fixture(
        tmp_path,
        benchmark_subset="lsr_synth",
        dataset_identifier="phys_osc",
    )
    output = tmp_path / "synth-canary"

    manifest = build(
        output=output,
        metadata_path=metadata_path,
        samples_path=samples_path,
        problem_name=rows[0]["name"],
        launcher=ROOT / "scripts" / "llm_srbench_owner_launcher.py",
        benchmark_subset="lsr_synth",
        dataset_identifier="phys_osc",
    )

    task = json.loads((output / "agent_seed" / "task.json").read_text())
    assert manifest["benchmark_subset"] == "LSR-Synth"
    assert manifest["dataset_identifier"] == "phys_osc"
    assert task["benchmark_subset"] == "LSR-Synth"
    assert task["dataset_identifier"] == "phys_osc"
    assert "lsr-synth-phys-osc" in manifest["task_id"]


def test_build_can_select_owner_only_ood_endpoint(tmp_path: Path) -> None:
    metadata_path, samples_path, rows = _fixture(
        tmp_path,
        benchmark_subset="lsr_synth",
        dataset_identifier="chem_react",
    )
    output = tmp_path / "ood-canary"

    manifest = build(
        output=output,
        metadata_path=metadata_path,
        samples_path=samples_path,
        problem_name=rows[1]["name"],
        launcher=ROOT / "scripts" / "llm_srbench_owner_launcher.py",
        benchmark_subset="lsr_synth",
        dataset_identifier="chem_react",
        hidden_evaluation_split="ood_test",
    )

    owner_config = json.loads(
        (output / "owner_eval" / "owner_config.json").read_text()
    )
    agent_contract = json.loads(
        (output / "agent_seed" / "task_contract.json").read_text()
    )
    with np.load(output / "owner_eval" / "hidden_test.npz") as hidden:
        assert np.all(hidden["y"] == 101.0)
    assert manifest["hidden_evaluation_split"] == "ood_test"
    assert owner_config["hidden_evaluation_split"] == "ood_test"
    assert "hidden_evaluation_split" not in agent_contract


def test_build_cli_forwards_owner_only_ood_endpoint(tmp_path: Path) -> None:
    metadata_path, samples_path, rows = _fixture(
        tmp_path,
        benchmark_subset="lsr_synth",
        dataset_identifier="chem_react",
    )
    output = tmp_path / "ood-cli-canary"

    result = build_main(
        [
            "build",
            "--metadata",
            str(metadata_path),
            "--samples",
            str(samples_path),
            "--problem-name",
            rows[1]["name"],
            "--launcher",
            str(ROOT / "scripts" / "llm_srbench_owner_launcher.py"),
            "--output",
            str(output),
            "--benchmark-subset",
            "lsr_synth",
            "--dataset-identifier",
            "chem_react",
            "--hidden-evaluation-split",
            "ood_test",
        ]
    )

    manifest = json.loads((output / "build_manifest.json").read_text())
    assert result == 0
    assert manifest["hidden_evaluation_split"] == "ood_test"


def test_build_future_support_contract_uses_public_support_edge(tmp_path: Path) -> None:
    metadata_path, samples_path, rows = _fixture(
        tmp_path,
        benchmark_subset="lsr_synth",
        dataset_identifier="chem_react",
    )
    output = tmp_path / "future-support-canary"

    manifest = build(
        output=output,
        metadata_path=metadata_path,
        samples_path=samples_path,
        problem_name=rows[1]["name"],
        launcher=ROOT / "scripts" / "llm_srbench_owner_launcher.py",
        benchmark_subset="lsr_synth",
        dataset_identifier="chem_react",
        hidden_evaluation_split="ood_test",
        public_validation_strategy="future_support_edge",
        evaluation_regime="future_support_extrapolation",
    )

    task = json.loads((output / "agent_seed" / "task.json").read_text())
    contract = json.loads(
        (output / "agent_seed" / "task_contract.json").read_text()
    )
    program = (output / "agent_seed" / "program.md").read_text()
    with np.load(output / "agent_seed" / "train_data.npz") as train, np.load(
        output / "owner_eval" / "public_validation.npz"
    ) as validation:
        assert np.max(train["X"][:, 0]) <= np.min(validation["X"][:, 0])
    assert task["evaluation_regime"] == "future_support_extrapolation"
    assert contract["required_validation_kind"] == "support_edge"
    assert manifest["public_validation_strategy"] == "future_support_edge"
    assert "earliest 80 percent" in program
    assert 'validation_kind="support_edge"' in program


def test_future_support_contract_rejects_random_public_validation(
    tmp_path: Path,
) -> None:
    metadata_path, samples_path, rows = _fixture(
        tmp_path,
        benchmark_subset="lsr_synth",
        dataset_identifier="chem_react",
    )

    with __import__("pytest").raises(ValueError, match="requires ood_test"):
        build(
            output=tmp_path / "invalid-future-support",
            metadata_path=metadata_path,
            samples_path=samples_path,
            problem_name=rows[1]["name"],
            launcher=ROOT / "scripts" / "llm_srbench_owner_launcher.py",
            benchmark_subset="lsr_synth",
            dataset_identifier="chem_react",
            hidden_evaluation_split="ood_test",
            evaluation_regime="future_support_extrapolation",
        )


def test_owner_scorer_reports_official_numeric_metrics(tmp_path: Path) -> None:
    metadata_path, samples_path, rows = _fixture(tmp_path)
    problem = rows[3]
    output = tmp_path / "canary"
    build(
        output=output,
        metadata_path=metadata_path,
        samples_path=samples_path,
        problem_name=problem["name"],
        launcher=ROOT / "scripts" / "llm_srbench_owner_launcher.py",
    )
    solution = output / "agent_seed" / "solution.py"
    solution.write_text(
        "import numpy as np\n\n"
        "def predict(X):\n"
        f"    return 2.0 * X[:, 0] - 0.5 * X[:, 1] + {3.0!r}\n",
        encoding="utf-8",
    )

    report = score_candidate(
        candidate=solution, owner_root=output / "owner_eval", phase="final"
    )
    assert report["status"] == "ok"
    assert report["metrics"]["valid"] is True
    assert report["metrics"]["nmse"] < 1.0e-24
    assert report["metrics"]["acc_0_1"] == 1
    assert report["target_expression_exposed"] is False

    solution.write_text(
        "import numpy as np\n\ndef predict(X):\n    return np.zeros(1)\n",
        encoding="utf-8",
    )
    invalid = score_candidate(
        candidate=solution, owner_root=output / "owner_eval", phase="final"
    )
    assert invalid["status"] == "invalid_candidate"
    assert invalid["metrics"]["valid"] is False
    assert "shape_mismatch" in invalid["metrics"]["error"]


def test_owner_process_does_not_leak_bytecode_into_agent_workspace(
    tmp_path: Path,
) -> None:
    metadata_path, samples_path, rows = _fixture(tmp_path)
    snapshot = tmp_path / "canary"
    build(
        output=snapshot,
        metadata_path=metadata_path,
        samples_path=samples_path,
        problem_name=rows[0]["name"],
        launcher=ROOT / "scripts" / "llm_srbench_owner_launcher.py",
    )
    workspace = snapshot / "agent_seed"
    owner_output = tmp_path / "owner" / "metrics.json"
    owner_output.parent.mkdir(parents=True)
    report = _owner_round(
        python=Path(sys.executable),
        snapshot=snapshot,
        workspace=workspace,
        phase="development",
        output=owner_output,
    )

    assert report["status"] == "ok"
    assert not list(workspace.rglob("*.pyc"))


def test_candidate_audit_blocks_data_and_dynamic_code_access() -> None:
    violations = audit_candidate_source(
        "import numpy as np\n"
        "def predict(X):\n"
        "    payload = np.load('hidden.npz')\n"
        "    return eval(payload['code'])\n"
    )
    assert "forbidden_attribute:load" in violations
    assert "forbidden_name:eval" in violations
    indirect = audit_candidate_source(
        "import numpy as np\n"
        "def predict(X):\n"
        "    return np.lib.npyio.os.listdir('.')[0]\n"
    )
    assert "forbidden_attribute:lib" in indirect
    assert "forbidden_attribute:npyio" in indirect


def test_native_decision_admits_early_headroom_even_if_round2_saturates() -> None:
    catches_up = [
        {
            "phase": "round1_hidden",
            "round_wall_time_seconds": 60.0,
            "log10_nmse_gain_over_starter": 1.0,
            "metrics": {"valid": True, "nmse": 0.1, "acc_0_1": 0},
        },
        {
            "phase": "final",
            "round_wall_time_seconds": 70.0,
            "log10_nmse_gain_over_starter": 8.0,
            "metrics": {"valid": True, "nmse": 1.0e-10, "acc_0_1": 1},
        },
    ]
    admitted = decide_native_screen(catches_up)
    assert admitted["decision"] == "admit_startup_prior_feasibility_stage"
    assert admitted["round1_hidden_nmse"] == 0.1
    assert admitted["native_reaches_round2_saturation"] is True

    slow = [{**catches_up[0], "round_wall_time_seconds": 181.0}, catches_up[1]]
    assert decide_native_screen(slow)["decision"] == "reject_round1_runtime_budget"

    no_progress = [
        {
            "phase": "round1_hidden",
            "round_wall_time_seconds": 50.0,
            "log10_nmse_gain_over_starter": 0.1,
            "metrics": {"valid": True, "nmse": 0.8, "acc_0_1": 0},
        }
    ]
    assert (
        decide_native_screen(no_progress)["decision"]
        == "reject_no_native_turn1_progress"
    )

    already_solved = [
        {
            "phase": "round1_hidden",
            "round_wall_time_seconds": 50.0,
            "log10_nmse_gain_over_starter": 8.0,
            "metrics": {"valid": True, "nmse": 1.0e-10, "acc_0_1": 1},
        },
    ]
    assert (
        decide_native_screen(already_solved)["decision"]
        == "reject_native_turn1_saturation"
    )

    missing_hidden = [
        {
            "phase": "final",
            "round_wall_time_seconds": 50.0,
            "log10_nmse_gain_over_starter": 0.7,
            "metrics": {"valid": True, "nmse": 0.15, "acc_0_1": 0},
        }
    ]
    assert (
        decide_native_screen(missing_hidden)["decision"]
        == "reject_missing_single_round1_hidden_metric"
    )


def test_normalizes_legacy_trial_and_hidden_reclassification_for_admission() -> None:
    task_id = "llm-srbench-fixture-native-v1"
    round1 = {
        "task_id": task_id,
        "phase": "round1_hidden",
        "round": 1,
        "round_wall_time_seconds": 60.0,
        "log10_nmse_gain_over_starter": 1.0,
        "metric_source": "official_llm_srbench_numeric_split",
        "status": "ok",
        "revealed_to_agent": False,
        "target_expression_exposed": False,
        "metrics": {"valid": True, "nmse": 0.1, "acc_0_1": 0},
    }
    round2 = {
        "task_id": task_id,
        "phase": "final",
        "round_wall_time_seconds": 70.0,
        "log10_nmse_gain_over_starter": 8.0,
        "metric_source": "official_llm_srbench_numeric_split",
        "status": "ok",
        "target_expression_exposed": False,
        "metrics": {"valid": True, "nmse": 1.0e-10, "acc_0_1": 1},
    }
    reclassification = {
        "contract_version": "egab.llm_srbench_native_screen_reclassification.v2",
        "hidden_feedback_revealed_to_agent": False,
        "paper_endpoint_counted": False,
        "rows": [
            {
                "problem_name": "fixture",
                "task_id": task_id,
                "trial_id": "native-fixture-v1",
                "round1_hidden": round1,
                "round2_hidden": round2,
                "startup_headroom_decision": decide_native_screen([round1, round2]),
            }
        ],
    }
    trial_manifest = {
        "contract_version": "egab.llm_srbench_native_trial.v1",
        "status": "complete",
        "counted": False,
        "condition": "NATIVE_screen_only",
        "task_id": task_id,
        "trial_id": "native-fixture-v1",
        "prior_mounted": False,
        "failure": None,
        "source_build_manifest": {
            "task_id": task_id,
            "problem_name": "fixture",
            "proposal_space": "open_equation_program",
            "target_expression_visible_in_agent_seed": False,
        },
    }

    artifact = build_egab_lite_native_screen_artifact(
        reclassification=reclassification,
        trial_manifest=trial_manifest,
        problem_name="fixture",
        reclassification_sha256="a" * 64,
        trial_manifest_sha256="b" * 64,
    )

    assert artifact["contract_version"] == "egab.egab_lite_native_screen.v2"
    assert artifact["status"] == "passed"
    assert artifact["native_headroom_valid"] is True
    assert artifact["round1_meaningful_progress"] is True
    assert artifact["saturated_by_round1"] is False
    assert artifact["round1_runtime_within_budget"] is True
    assert artifact["round1_owner_endpoint_valid"] is True
    assert artifact["round1_hidden_feedback_revealed_to_agent"] is False
    assert artifact["native_reaches_round2_saturation"] is True
    assert artifact["treatment_outcomes_seen"] is False
    assert artifact["source_artifacts"]["trial_manifest_sha256"] == "b" * 64


def test_rejects_native_screen_normalization_if_hidden_score_was_revealed() -> None:
    task_id = "fixture"
    reclassification = {
        "contract_version": "egab.llm_srbench_native_screen_reclassification.v2",
        "hidden_feedback_revealed_to_agent": True,
        "paper_endpoint_counted": False,
        "rows": [],
    }
    with np.testing.assert_raises_regex(ValueError, "hidden feedback"):
        build_egab_lite_native_screen_artifact(
            reclassification=reclassification,
            trial_manifest={"task_id": task_id},
            problem_name="fixture",
            reclassification_sha256="a" * 64,
            trial_manifest_sha256="b" * 64,
        )


def test_native_runner_freezes_local_codex_model_and_round_contract(tmp_path: Path) -> None:
    assert MODEL == "gpt-5.6-terra"
    assert REASONING_EFFORT == "medium"
    first = _quest_id("a-very-long-llm-srbench-task-id" * 3, "native-r1")
    second = _quest_id("a-very-long-llm-srbench-task-id" * 3, "native-r1")
    assert first == second
    assert len(first) == 29
    assert first.startswith("lsrb-")
    assert _quest_id("fixture", "fixture-protocol-v2-native-v1")[-1] != "-"

    _write_round_contract(
        tmp_path,
        task_id="llm-srbench-fixture",
        round_index=2,
        starter_sha256="a" * 64,
    )
    contract = json.loads((tmp_path / "run_contract.json").read_text())
    assert contract["proposal_space"] == "open_equation_program"
    assert contract["starting_code_sha256"] == "a" * 64
    assert contract["prior_available"] is False


def test_native_runner_keeps_round1_hidden_shadow_out_of_agent_feedback(
    tmp_path: Path, monkeypatch,
) -> None:
    metadata_path, samples_path, rows = _fixture(tmp_path)
    snapshot = tmp_path / "snapshot"
    build(
        output=snapshot,
        metadata_path=metadata_path,
        samples_path=samples_path,
        problem_name=rows[0]["name"],
        launcher=ROOT / "scripts" / "llm_srbench_owner_launcher.py",
    )
    owner_calls: list[dict[str, object]] = []

    def fake_agent_round(job):
        (job.workspace / "round_ledger.md").write_text(
            f"# Round {job.round_index}\n", encoding="utf-8"
        )
        return {"status": "ok"}

    def fake_owner_round(*, workspace: Path, phase: str, output: Path, **_kwargs):
        feedback = json.loads(
            (workspace / "feedback_history.json").read_text(encoding="utf-8")
        )
        owner_calls.append(
            {
                "phase": phase,
                "output_name": output.name,
                "feedback": feedback,
            }
        )
        if output.name == "hidden_shadow_metrics.json":
            nmse, gain, acc = 0.1, 1.0, 0
        elif phase == "final":
            nmse, gain, acc = 1.0e-10, 8.0, 1
        else:
            nmse, gain, acc = 0.2, 0.7, 0
        return {
            "status": "ok",
            "phase": phase,
            "metrics": {"valid": True, "nmse": nmse, "acc_0_1": acc},
            "log10_nmse_gain_over_starter": gain,
        }

    monkeypatch.setattr(native_trial, "run_agent_round", fake_agent_round)
    monkeypatch.setattr(native_trial, "_owner_round", fake_owner_round)
    report = native_trial.run_trial(
        run_root=tmp_path / "runs",
        snapshot=snapshot,
        trial_id="shadow-isolation",
        codex_binary=tmp_path / "codex",
        execution_codex_home=tmp_path / "codex-home",
        python=Path(sys.executable),
        deepscientist_src=tmp_path / "deepscientist-src",
        deepscientist_home_template=tmp_path / "deepscientist-template",
        deepscientist_home_root=tmp_path / "deepscientist-homes",
    )

    assert [call["output_name"] for call in owner_calls] == [
        "metrics.json",
        "hidden_shadow_metrics.json",
        "metrics.json",
    ]
    assert owner_calls[0]["feedback"] == []
    assert owner_calls[1]["feedback"] == []
    assert len(owner_calls[2]["feedback"]) == 1
    assert owner_calls[2]["feedback"][0]["phase"] == "development"
    assert report["contract_version"] == "egab.llm_srbench_native_trial.v2"
    assert report["hidden_feedback_revealed_to_agent"] is False
    assert report["round1_hidden_metrics"]["phase"] == "round1_hidden"
    assert report["round1_hidden_metrics"]["revealed_to_agent"] is False
    assert report["decision"]["decision"] == "admit_startup_prior_feasibility_stage"
