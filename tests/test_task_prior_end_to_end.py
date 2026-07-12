import json
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.analyze_bayesian_prior_experiment import summarize_trajectory
from scripts.generate_route_probe_matrix import build_route_probe_matrix
from scripts.task_prior_contracts import canonical_json_bytes
from scripts.theory_alignment import theory_alignment
from scripts.freeze_task_prior import verify_task_prior
from scripts.task_prior_adapters import mount_prior_arm


ROOT = Path(__file__).resolve().parents[1]
FIXTURE_ROOT = ROOT / "tests" / "fixtures" / "task_prior"
RUNTIME_ONLY_ARTIFACT_NAMES = {
    "current_run_endpoint.json",
    "current_run_trajectory.json",
    "endpoint_metrics.json",
    "observed_treatment_result.json",
    "route_trajectory.json",
    "run_metrics.json",
}
RUNTIME_ONLY_JSON_KEYS = {
    "current_run_endpoint",
    "current_run_trajectory",
    "endpoint_metrics",
    "observed_treatment_result",
    "route_trajectory",
    "run_metrics",
}
CURRENT_RUN_ENDPOINT_SENTINEL = "CURRENT_RUN_ENDPOINT_SENTINEL"


def assert_no_runtime_json_keys(value: object, artifact: Path) -> None:
    if isinstance(value, dict):
        for key, nested in value.items():
            normalized_key = str(key).casefold()
            assert normalized_key not in RUNTIME_ONLY_JSON_KEYS, (
                f"{artifact.as_posix()} contains forbidden runtime JSON key {key}"
            )
            assert_no_runtime_json_keys(nested, artifact)
    elif isinstance(value, list):
        for nested in value:
            assert_no_runtime_json_keys(nested, artifact)


def assert_no_current_run_outcome_leakage(root: Path) -> None:
    for artifact in sorted(path for path in root.rglob("*") if path.is_file()):
        relative = artifact.relative_to(root)
        normalized_path = relative.as_posix().casefold()
        assert artifact.name.casefold() not in RUNTIME_ONLY_ARTIFACT_NAMES, (
            f"{normalized_path} uses forbidden runtime artifact name {artifact.name}"
        )
        try:
            content = artifact.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        assert CURRENT_RUN_ENDPOINT_SENTINEL.casefold() not in content.casefold(), (
            f"{normalized_path} contains forbidden sentinel "
            f"{CURRENT_RUN_ENDPOINT_SENTINEL}"
        )
        in_sources = "sources" in {part.casefold() for part in relative.parts}
        if artifact.suffix.casefold() == ".json" and not in_sources:
            assert_no_runtime_json_keys(json.loads(content), relative)


def snapshot_frozen_package_bytes(
    root: Path, manifest: dict[str, object]
) -> dict[str, bytes]:
    records = manifest["files"]
    assert isinstance(records, list)
    frozen_paths = [str(record["path"]) for record in records]
    assert all(not path.startswith("arm_artifacts/") for path in frozen_paths)
    return {
        path: (root / path).read_bytes()
        for path in [*frozen_paths, "manifest.json"]
    }


def prepare_fixture_inputs(run_root: Path) -> tuple[Path, Path]:
    inputs = run_root / "inputs"
    repo = inputs / "upstream_repo"
    repo.mkdir(parents=True)
    shutil.copy2(FIXTURE_ROOT / "upstream_repo" / "README.md", repo / "README.md")
    env = {
        **os.environ,
        "GIT_AUTHOR_DATE": "2024-01-01T00:00:00Z",
        "GIT_COMMITTER_DATE": "2024-01-01T00:00:00Z",
    }
    subprocess.run(["git", "init"], cwd=repo, env=env, check=True, stdout=subprocess.PIPE)
    subprocess.run(["git", "config", "user.email", "fixture@example.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Fixture"], cwd=repo, check=True)
    subprocess.run(["git", "add", "README.md"], cwd=repo, check=True)
    subprocess.run(
        ["git", "commit", "-m", "fixture"],
        cwd=repo,
        env=env,
        check=True,
        stdout=subprocess.PIPE,
    )

    page = inputs / "paper.html"
    shutil.copy2(FIXTURE_ROOT / "sources" / "paper.html", page)
    task_contract = inputs / "task_contract.json"
    shutil.copy2(FIXTURE_ROOT / "task_contract.json", task_contract)
    candidates = json.loads((FIXTURE_ROOT / "candidates.json").read_text(encoding="utf-8"))
    for row in candidates:
        if row["candidate_id"] == "C1":
            row["url"] = page.resolve().as_uri()
        elif row["candidate_id"] == "C2":
            row["url"] = repo.resolve().as_uri()
    candidates_path = inputs / "candidates.json"
    candidates_path.write_text(json.dumps(candidates, indent=2) + "\n", encoding="utf-8")
    return task_contract, candidates_path


def prepare_bayesian_compiler_replay(run_root: Path) -> tuple[Path, dict[str, object]]:
    replay = run_root / "compiler_replay"
    shutil.copytree(FIXTURE_ROOT / "compiler_outputs", replay)
    candidate_path = replay / "evidence-prior" / "prior_candidate.json"
    candidate = json.loads(candidate_path.read_text(encoding="utf-8"))
    candidate["routes"][0]["role"] = "candidate"
    candidate["routes"][1]["role"] = "fallback"
    candidate["route_evidence_assessments"] = [
        {
            "evidence_id": "E-001",
            "route_id": "R1",
            "task_relevance": 0.9,
            "source_reliability": 0.9,
            "applicability": 0.8,
            "directional_support": 0.2,
        },
        {
            "evidence_id": "E-001",
            "route_id": "R2",
            "task_relevance": 1.0,
            "source_reliability": 0.9,
            "applicability": 0.9,
            "directional_support": 1.0,
        },
    ]
    candidate_path.write_text(json.dumps(candidate, indent=2) + "\n", encoding="utf-8")
    return replay, candidate


def run_fixture_pipeline(
    run_root: Path,
    *,
    prior_mode: str = "soft-prior",
    compiler_replay_dir: Path = FIXTURE_ROOT / "compiler_outputs",
) -> dict[str, object]:
    task_contract, candidates = prepare_fixture_inputs(run_root)
    output = run_root / "task_prior"
    completed = subprocess.run(
        [
            sys.executable,
            "scripts/run_task_prior_pipeline.py",
            "--task-contract",
            str(task_contract),
            "--candidates",
            str(candidates),
            "--compiler-replay-dir",
            str(compiler_replay_dir),
            "--prior-mode",
            prior_mode,
            "--output",
            str(output),
            "--overwrite",
        ],
        cwd=ROOT,
        check=True,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    status = json.loads(completed.stdout)
    assert status["status"] == "ok"
    assert status["automatic_retries"] == 0
    assert status["model_invocations"] == 0
    assert status["completed_stages"][-1] == "arms_generated"
    assert verify_task_prior(output)["status"] == "ok"
    return {**status, "output_root": str(output)}


def mount_fixture_arm(
    run: dict[str, object], workspace: Path, framework: str
) -> dict[str, object]:
    arm = Path(str(run["output_root"])) / "arm_artifacts" / "SOFT_PRIOR"
    return mount_prior_arm(arm, workspace, framework=framework)


def test_new_task_to_two_framework_mounts_is_reproducible(tmp_path: Path) -> None:
    first = run_fixture_pipeline(tmp_path / "run1")
    second = run_fixture_pipeline(tmp_path / "run2")
    assert first["evidence_snapshot_sha256"] == second["evidence_snapshot_sha256"]
    assert first["prior_sha256"] == second["prior_sha256"]
    ds = mount_fixture_arm(first, tmp_path / "ds", "deepscientist")
    ar = mount_fixture_arm(first, tmp_path / "ar", "autoresearch")
    assert ds["artifact_bundle_sha256"] == ar["artifact_bundle_sha256"]
    assert "This prior is advisory" in (Path(ds["mount_root"]) / "prior.md").read_text(
        encoding="utf-8"
    )
    assert not (Path(ds["mount_root"]) / "search").exists()


@pytest.mark.parametrize(
    ("relative_path", "content", "violation"),
    [
        (
            "nested/current_run_endpoint.json",
            json.dumps({"note": "safe pre-run text"}),
            "current_run_endpoint.json",
        ),
        (
            "nested/payload.json",
            json.dumps({"nested": {"endpoint_metrics": {"score": 0.9}}}),
            "endpoint_metrics",
        ),
        (
            "nested/payload.json",
            json.dumps({"note": "CURRENT_RUN_ENDPOINT_SENTINEL"}),
            "CURRENT_RUN_ENDPOINT_SENTINEL",
        ),
        (
            "sources/brief.md",
            "Do not disclose CURRENT_RUN_ENDPOINT_SENTINEL to the agent.\n",
            "CURRENT_RUN_ENDPOINT_SENTINEL",
        ),
    ],
)
def test_current_run_outcome_scan_rejects_precise_leakage_signals(
    tmp_path: Path, relative_path: str, content: str, violation: str
) -> None:
    artifact = tmp_path / relative_path
    artifact.parent.mkdir(parents=True)
    artifact.write_text(content, encoding="utf-8")

    with pytest.raises(AssertionError, match=violation):
        assert_no_current_run_outcome_leakage(tmp_path)


def test_bayesian_fixture_rehearses_frozen_four_arm_experiment(tmp_path: Path) -> None:
    replay, candidate = prepare_bayesian_compiler_replay(tmp_path)
    run = run_fixture_pipeline(
        tmp_path / "run",
        prior_mode="bayesian-prior",
        compiler_replay_dir=replay,
    )
    output = Path(str(run["output_root"]))
    arms_root = output / "arm_artifacts"
    assert verify_task_prior(output)["status"] == "ok"
    manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    frozen_package_bytes = snapshot_frozen_package_bytes(output, manifest)
    prior = json.loads(frozen_package_bytes["prior.json"])

    assert prior["contract_version"] == "egab.bayesian_prior.v1"
    assert {route["role"] for route in prior["routes"]} == {"candidate", "fallback"}
    assert len(candidate["route_evidence_assessments"]) == 2
    probabilities = {route["route_id"]: route["prior_probability"] for route in prior["routes"]}
    assert probabilities["R2"] > probabilities["R1"]
    assert {path.name for path in arms_root.iterdir()} == {
        "NO_PRIOR",
        "EVIDENCE_ONLY",
        "UNIFORM_PRIOR",
        "EGAB_PRIOR",
    }

    evidence_only = arms_root / "EVIDENCE_ONLY"
    assert not (evidence_only / "prior.json").exists()
    assert not (evidence_only / "prior.md").exists()
    uniform = json.loads(
        (arms_root / "UNIFORM_PRIOR" / "prior.json").read_text(encoding="utf-8")
    )
    informative = json.loads(
        (arms_root / "EGAB_PRIOR" / "prior.json").read_text(encoding="utf-8")
    )
    assert [
        {
            key: value
            for key, value in route.items()
            if key not in {"prior_probability", "prior_log_score"}
        }
        for route in uniform["routes"]
    ] == [
        {
            key: value
            for key, value in route.items()
            if key not in {"prior_probability", "prior_log_score"}
        }
        for route in informative["routes"]
    ]
    assert [route["prior_probability"] for route in uniform["routes"]] != [
        route["prior_probability"] for route in informative["routes"]
    ]

    for arm in ("EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR"):
        for framework in ("deepscientist", "autoresearch"):
            mounted = mount_prior_arm(
                arms_root / arm,
                tmp_path / "mounts" / framework / arm,
                framework=framework,
            )
            assert mounted["arm"] == arm
            arm_manifest = json.loads(
                (arms_root / arm / "mount_manifest.json").read_text(encoding="utf-8")
            )
            assert mounted["artifact_bundle_sha256"] == arm_manifest[
                "artifact_bundle_sha256"
            ]
    no_prior_manifest = json.loads(
        (arms_root / "NO_PRIOR" / "mount_manifest.json").read_text(encoding="utf-8")
    )
    assert no_prior_manifest["mount_files"] == []

    for arm_root in arms_root.iterdir():
        assert_no_current_run_outcome_leakage(arm_root)

    synthetic_trajectories = {
        "NO_PRIOR": [0.0, 0.1, 0.15, 0.2],
        "EVIDENCE_ONLY": [0.0, 0.2, 0.1, 0.3],
        "UNIFORM_PRIOR": [0.0, 0.25, 0.2, 0.4],
        "EGAB_PRIOR": [0.1, 0.4, 0.3, 0.75],
    }
    summaries = {
        arm: summarize_trajectory(values, early_horizon=3)
        for arm, values in synthetic_trajectories.items()
    }
    assert summaries["EGAB_PRIOR"]["early_best_so_far_auc"] == (0.1 + 0.4 + 0.4) / 3
    assert summaries["EGAB_PRIOR"]["early_best_so_far_auc"] > summaries["UNIFORM_PRIOR"][
        "early_best_so_far_auc"
    ]
    assert snapshot_frozen_package_bytes(output, manifest) == frozen_package_bytes


def test_theory_aligned_fixture_rehearses_five_arms_and_isolated_probes(tmp_path: Path) -> None:
    replay, _ = prepare_bayesian_compiler_replay(tmp_path)
    run = run_fixture_pipeline(
        tmp_path / "run",
        prior_mode="theory-aligned-prior",
        compiler_replay_dir=replay,
    )
    output = Path(str(run["output_root"]))
    manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    frozen_bytes = snapshot_frozen_package_bytes(output, manifest)
    prior = json.loads(frozen_bytes["prior.json"])
    arms_root = output / "arm_artifacts"

    assert prior["contract_version"] == "egab.bayesian_prior.v2"
    assert {path.name for path in arms_root.iterdir()} == {
        "NO_PRIOR", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR", "PERMUTED_PRIOR"
    }
    for arm in ("UNIFORM_PRIOR", "EGAB_PRIOR", "PERMUTED_PRIOR"):
        for framework in ("deepscientist", "autoresearch"):
            mounted = mount_prior_arm(
                arms_root / arm, tmp_path / "mounts" / framework / arm, framework=framework
            )
            assert mounted["arm"] == arm
    prior_hash = hashlib.sha256(canonical_json_bytes(prior).rstrip(b"\n")).hexdigest()
    egab_manifest = json.loads(
        (arms_root / "EGAB_PRIOR" / "mount_manifest.json").read_text(encoding="utf-8")
    )
    probes = build_route_probe_matrix(
        prior, task_id="fixture", seeds=[101, 202], budget=2,
        evaluator_sha256="a" * 64, prior_canonical_sha256=prior_hash,
        artifact_bundle_sha256=egab_manifest["artifact_bundle_sha256"],
    )
    assert len(probes["jobs"]) == len(prior["routes"]) * 2
    assert all(job["downstream_mount_allowed"] is False for job in probes["jobs"])
    probabilities = {
        route["route_id"]: route["prior_probability"] for route in prior["routes"]
    }
    aligned = theory_alignment(
        probabilities,
        {route_id: probability for route_id, probability in probabilities.items()},
        early_horizon=3,
    )
    anti_aligned = theory_alignment(
        probabilities,
        dict(zip(probabilities, reversed(list(probabilities.values())), strict=True)),
        early_horizon=3,
    )
    assert aligned["alignment"] >= anti_aligned["alignment"]
    for arm_root in arms_root.iterdir():
        assert_no_current_run_outcome_leakage(arm_root)
    assert snapshot_frozen_package_bytes(output, manifest) == frozen_bytes
