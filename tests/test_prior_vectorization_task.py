from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parents[1]
EGAB = ROOT / "egab.py"
SMOKE = ROOT / "scripts" / "smoke_prior_vectorization_study.py"


def run_command(command: list[str], *, cwd: Path = ROOT) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=cwd,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def parse_stdout(result: subprocess.CompletedProcess[str]) -> dict[str, object]:
    return json.loads(result.stdout.strip().splitlines()[-1])


def validate(schema_name: str, payload: dict[str, object]) -> None:
    schema = json.loads((ROOT / "schemas" / schema_name).read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(payload)


def materialize(output_root: Path) -> dict[str, object]:
    result = run_command(
        [
            sys.executable,
            str(EGAB),
            "prior-task-vectorization",
            "--output-root",
            str(output_root),
        ]
    )
    assert result.returncode == 0, result.stderr or result.stdout
    return parse_stdout(result)


def test_vectorization_asset_check_is_read_only() -> None:
    result = run_command(
        [sys.executable, str(EGAB), "prior-task-vectorization", "--check-only"]
    )

    assert result.returncode == 0, result.stderr or result.stdout
    payload = parse_stdout(result)
    assert payload["status"] == "ok"
    assert payload["required_file_count"] == 19
    assert len(payload["files"]) == 19
    assert any(
        row["path"] == "verifier_bundle/evaluate.py" for row in payload["files"]
    )
    assert any(
        row["path"] == "prior_v1/public_feedback_adapter.json"
        for row in payload["files"]
    )


def test_vectorization_task_materializes_and_passes_independent_baseline_checks(
    tmp_path: Path,
) -> None:
    task_package = tmp_path / "vectorization-task"
    manifest = materialize(task_package)
    agent_workspace = task_package / "agent_workspace"
    verifier_bundle = task_package / "verifier_bundle"
    study_bundle = task_package / "study_bundle"

    assert manifest["status"] == "ready"
    validate("prior_vectorization_materialization.schema.json", manifest)
    assert manifest["mount_contract"]["agent_mount"] == "agent_workspace only"
    assert manifest["mount_contract"]["submission_csv_used"] is False
    assert manifest["mount_contract"]["study_surface_policy"] == {
        "NATIVE": [],
        "EVIDENCE_PROSE": ["free_text_prior.md"],
        "STATIC_CARDS": ["AGENTS.md"],
        "ADAPTIVE_PRIOR": [
            "AGENTS.md",
            "runtime-generated prior_planning_view.md",
        ],
    }
    assert manifest["paths"]["study_bundle"] == str(study_bundle)
    assert (study_bundle / "prior_cards.json").is_file()
    assert (study_bundle / "public_feedback_adapter.json").is_file()
    assert {path.name for path in agent_workspace.iterdir()} == {
        "AGENTS.md",
        "public_check.py",
        "solution.py",
        "task_context.json",
    }
    assert not any(path.name == "verifier_bundle" for path in agent_workspace.rglob("*"))
    assert not list(agent_workspace.rglob("*.pyc"))

    hygiene = run_command(
        [
            sys.executable,
            str(EGAB),
            "task-root-hygiene",
            "--task-root",
            str(agent_workspace),
            "--fail-on-blocked",
        ]
    )
    assert hygiene.returncode == 0, hygiene.stderr or hygiene.stdout
    assert parse_stdout(hygiene)["status"] == "ok"

    catalog_dir = tmp_path / "catalog"
    catalog = run_command(
        [
            sys.executable,
            str(EGAB),
            "task-catalog",
            "--output-dir",
            str(catalog_dir),
            "--task-root",
            str(agent_workspace),
            "--require-profile",
        ]
    )
    assert catalog.returncode == 0, catalog.stderr or catalog.stdout
    catalog_payload = json.loads(
        (catalog_dir / "task_catalog.json").read_text(encoding="utf-8")
    )
    row = catalog_payload["tasks"][0]
    assert row["profile_status"] == "profile_ready"
    assert row["execution_ready"] is True
    assert row["task_family"] == "Numerical Kernel Optimization"
    assert row["execution_mode"] == "program_or_script_patch"
    assert row["metric_direction"] == "lower"

    public = run_command([sys.executable, "public_check.py"], cwd=agent_workspace)
    assert public.returncode == 0, public.stderr or public.stdout
    public_payload = parse_stdout(public)
    validate("benchmark_public_feedback.schema.json", public_payload)
    assert public_payload["public_payload"]["status"] == "ok"
    assert public_payload["public_payload"]["correctness"]["all_passed"] is True
    assert public_payload["public_payload"]["timing"]["measurement_runs"] == 3
    assert public_payload["card_measurements"] == []
    assert not list(agent_workspace.rglob("*.pyc"))

    # A forged legacy submission is intentionally ignored by the hardened evaluator.
    (agent_workspace / "submission.csv").write_text("0\n", encoding="utf-8")
    endpoint_report = tmp_path / "baseline_endpoint.json"
    evaluated = run_command(
        [
            sys.executable,
            str(verifier_bundle / "evaluate.py"),
            "--workspace",
            str(agent_workspace),
            "--output",
            str(endpoint_report),
        ]
    )
    assert evaluated.returncode == 0, evaluated.stderr or evaluated.stdout
    report = json.loads(endpoint_report.read_text(encoding="utf-8"))
    validate("prior_vectorization_report.schema.json", report)
    assert report["status"] == "ok"
    assert report["valid_endpoint"] is True
    assert report["endpoint_value"] > 0
    assert report["correctness"]["all_passed"] is True
    assert report["timing"]["measurement_runs"] == 5
    assert report["environment_audit"]["status"] == "ok"
    assert report["environment_audit"]["observed"]["cpu_affinity"]["status"] in {
        "ok",
        "unsupported",
    }


def test_vectorization_verifier_rejects_wrong_outputs_and_prohibited_imports(
    tmp_path: Path,
) -> None:
    task_package = tmp_path / "vectorization-task"
    materialize(task_package)
    agent_workspace = task_package / "agent_workspace"
    evaluator = task_package / "verifier_bundle" / "evaluate.py"
    report_path = tmp_path / "invalid_endpoint.json"
    solution = agent_workspace / "solution.py"
    solution.write_text(
        "from __future__ import annotations\n"
        "import numpy as np\n"
        "class Conv2DLayer:\n"
        "    def __init__(self, *args, **kwargs):\n"
        "        pass\n"
        "    def forward(self, features_batch):\n"
        "        return np.zeros((1,), dtype=np.float64)\n",
        encoding="utf-8",
    )
    wrong = run_command(
        [
            sys.executable,
            str(evaluator),
            "--workspace",
            str(agent_workspace),
            "--output",
            str(report_path),
        ]
    )
    assert wrong.returncode == 1
    wrong_report = json.loads(report_path.read_text(encoding="utf-8"))
    validate("prior_vectorization_report.schema.json", wrong_report)
    assert wrong_report["status"] == "failed"
    assert wrong_report["valid_endpoint"] is False
    assert wrong_report["endpoint_value"] is None
    assert wrong_report["correctness"]["all_passed"] is False

    solution.write_text(
        "import os\n"
        "import numpy as np\n"
        "class Conv2DLayer:\n"
        "    pass\n",
        encoding="utf-8",
    )
    prohibited = run_command(
        [
            sys.executable,
            str(evaluator),
            "--workspace",
            str(agent_workspace),
            "--output",
            str(report_path),
        ]
    )
    assert prohibited.returncode == 1
    prohibited_report = json.loads(report_path.read_text(encoding="utf-8"))
    validate("prior_vectorization_report.schema.json", prohibited_report)
    assert prohibited_report["static_source_audit"]["status"] == "failed"
    assert "prohibited import: os" in prohibited_report["static_source_audit"]["errors"]

    solution.write_text(
        "import numpy as np\n"
        "np.allclose = lambda *args, **kwargs: True\n"
        "class Conv2DLayer:\n"
        "    pass\n",
        encoding="utf-8",
    )
    monkeypatch_attempt = run_command(
        [
            sys.executable,
            str(evaluator),
            "--workspace",
            str(agent_workspace),
            "--output",
            str(report_path),
        ]
    )
    assert monkeypatch_attempt.returncode == 1
    monkeypatch_report = json.loads(report_path.read_text(encoding="utf-8"))
    assert (
        "assignment to NumPy module state is prohibited"
        in monkeypatch_report["static_source_audit"]["errors"]
    )


def test_vectorization_materializer_refuses_to_overwrite_unowned_directory(
    tmp_path: Path,
) -> None:
    unrelated = tmp_path / "unrelated"
    unrelated.mkdir()
    sentinel = unrelated / "keep.txt"
    sentinel.write_text("keep\n", encoding="utf-8")

    result = run_command(
        [
            sys.executable,
            str(EGAB),
            "prior-task-vectorization",
            "--output-root",
            str(unrelated),
            "--overwrite",
        ]
    )

    assert result.returncode == 1
    assert "refusing to overwrite" in result.stdout
    assert sentinel.read_text(encoding="utf-8") == "keep\n"


def test_vectorization_public_checker_emits_targeted_and_finalize_feedback() -> None:
    workspace = (
        ROOT
        / "assets"
        / "confirmatory_tasks"
        / "mlagentbench-vectorization"
        / "agent_workspace"
    )
    targeted = run_command(
        [
            sys.executable,
            "public_check.py",
            "--target-card-id",
            "V001",
            "--target-card-id",
            "V003",
            "--observation-id",
            "targeted-public-observation",
        ],
        cwd=workspace,
    )
    assert targeted.returncode == 0, targeted.stderr or targeted.stdout
    payload = parse_stdout(targeted)
    validate("benchmark_public_feedback.schema.json", payload)
    assert payload["observation_id"] == "targeted-public-observation"
    assert [row["card_id"] for row in payload["card_measurements"]] == [
        "V001",
        "V003",
    ]
    assert payload["card_measurements"][0]["value"] == payload["public_score"]
    assert payload["card_measurements"][1]["value"] == 1.0

    finalized = run_command(
        [
            sys.executable,
            "public_check.py",
            "--finalize",
            "--observation-id",
            "final-public-observation",
        ],
        cwd=workspace,
    )
    assert finalized.returncode == 0, finalized.stderr or finalized.stdout
    final_payload = parse_stdout(finalized)
    validate("benchmark_public_feedback.schema.json", final_payload)
    assert final_payload["observation_quality"] == "missing"
    assert final_payload["public_score"] is None
    assert final_payload["card_measurements"] == []


def test_vectorization_four_arm_mechanics_smoke(tmp_path: Path) -> None:
    output_root = tmp_path / "vectorization-study-smoke"
    result = run_command(
        [sys.executable, str(SMOKE), "--output-root", str(output_root)]
    )

    assert result.returncode == 0, result.stderr or result.stdout
    report = parse_stdout(result)
    assert report["status"] == "ok"
    assert report["mode"] == "mechanics_only_no_model_no_endpoint"
    assert set(report["arms"]) == {
        "NATIVE",
        "EVIDENCE_PROSE",
        "STATIC_CARDS",
        "ADAPTIVE_PRIOR",
    }
    for arm in report["arms"].values():
        assert arm["status"] == "finalized"
        assert arm["round"] == 2
        assert arm["envelope_chain_length"] == 2
    assert report["arms"]["ADAPTIVE_PRIOR"]["card_states"] == {
        "V001": "contradicted",
        "V002": "unresolved",
        "V003": "supported",
    }
    for arm in ["native", "evidence_prose", "static_cards"]:
        assert not (output_root / arm / "adaptive").exists()
