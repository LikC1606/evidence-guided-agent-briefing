from __future__ import annotations

import json
import os
import subprocess
import tempfile
import venv
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace

import pytest
from jsonschema import Draft202012Validator

from scripts.prior_protocol import read_json
from scripts import run_prior_yelp_autoresearch as yelp_runner
from scripts.run_prior_yelp_autoresearch import (
    ARMS,
    build_prompt,
    CodexProposalProvider,
    DEFAULT_SCHEMA,
    DEFAULT_PRIOR_ROOT,
    SequenceProposalProvider,
    arm_order,
    audit_arm,
    execute_candidate,
    run_experiment,
    selected_cpus,
    sha256_file,
    stage_arm_workspace,
    structured_planning_state,
    validate_controlled_route,
    validate_prediction_file,
    validate_proposal,
    validate_train_source,
)
from scripts.yelp_autoresearch_trace import (
    RUBRIC_HASH,
    annotate_action,
    extract_action_profile,
)
from scripts.score_prior_yelp_autoresearch import (
    delta_summary,
    interpretation_limit,
    normalized_auc,
    paired_rows,
    require_complete_search,
)


def write_jsonl(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows),
        encoding="utf-8",
    )


def test_codex_provider_disables_code_mode_and_host(tmp_path: Path) -> None:
    provider = object.__new__(CodexProposalProvider)
    provider.node = Path("/node")
    provider.package_root = Path("/codex")
    provider.model = "model"
    provider.reasoning_effort = "medium"

    command = provider._command(tmp_path / "io", tmp_path / "codex-home")
    shell = command[6]
    assert "--disable code_mode " in shell
    assert "--disable code_mode_host " in shell


def minimal_workspace(root: Path) -> Path:
    workspace = root / "workspace"
    data = workspace / "data"
    data.mkdir(parents=True)
    train_rows = [
        {"case_id": "t0", "text": "zero", "label": 0},
        {"case_id": "t1", "text": "one", "label": 1},
    ]
    calibration_rows = [
        {"case_id": "c0", "text": "zero"},
        {"case_id": "c1", "text": "one"},
    ]
    evaluation_rows = [
        {"case_id": "e0", "text": "zero"},
        {"case_id": "e1", "text": "one"},
        {"case_id": "e2", "text": "other"},
    ]
    write_jsonl(data / "train.jsonl", train_rows)
    write_jsonl(data / "calibration.jsonl", calibration_rows)
    write_jsonl(data / "evaluation.jsonl", evaluation_rows)
    (data / "data_manifest.json").write_text(
        json.dumps({"contract_version": "test", "class_count": 5}) + "\n",
        encoding="utf-8",
    )
    (workspace / "task_context.json").write_text('{"task": "fixture"}\n', encoding="utf-8")
    return workspace


def minimal_calibration_bundle(root: Path, workspace: Path) -> Path:
    bundle = root / "calibration_bundle"
    bundle.mkdir(parents=True)
    source = (
        Path(__file__).resolve().parents[1]
        / "assets"
        / "confirmatory_tasks"
        / "yelp-review-full"
        / "calibration_bundle"
        / "public_check.py"
    )
    scorer = bundle / "public_check.py"
    scorer.write_bytes(source.read_bytes())
    labels = bundle / "calibration_labels.jsonl"
    write_jsonl(
        labels,
        [
            {"case_id": "c0", "label": 0, "source_index": 0},
            {"case_id": "c1", "label": 1, "source_index": 1},
        ],
    )
    manifest = {
        "contract_version": "egab.yelp_review_full_calibration_manifest.v1",
        "calibration_count": 2,
        "class_count": 5,
        "max_prediction_bytes": 2 * 1024 * 1024,
        "max_prediction_line_bytes": 2048,
        "agent_calibration_sha256": sha256_file(
            workspace / "data" / "calibration.jsonl"
        ),
        "labels_sha256": sha256_file(labels),
        "scorer_sha256": sha256_file(scorer),
        "feedback_boundary": "fixture",
    }
    (bundle / "manifest.json").write_text(
        json.dumps(manifest, sort_keys=True) + "\n", encoding="utf-8"
    )
    return bundle


def add_public_manifest(workspace: Path) -> None:
    files = []
    for relative in [
        "data/train.jsonl",
        "data/calibration.jsonl",
        "data/evaluation.jsonl",
    ]:
        path = workspace / relative
        files.append(
            {
                "path": relative,
                "sha256": sha256_file(path),
                "size_bytes": path.stat().st_size,
            }
        )
    (workspace / "data" / "data_manifest.json").write_text(
        json.dumps(
            {
                "contract_version": "egab.yelp_review_full_public_data.v2",
                "training_count": 2,
                "calibration_count": 2,
                "evaluation_count": 3,
                "class_count": 5,
                "files": files,
            },
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )


VALID_TRAIN = '''from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def rows(path: Path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def write(path: Path, cases):
    with path.open("w", encoding="utf-8") as handle:
        for case in cases:
            handle.write(json.dumps({"case_id": case["case_id"], "probabilities": [1.0, 0.0, 0.0, 0.0, 0.0]}) + "\\n")


def main():
    write(ROOT / "calibration_predictions.jsonl", rows(ROOT / "data" / "calibration.jsonl"))
    write(ROOT / "submission.jsonl", rows(ROOT / "data" / "evaluation.jsonl"))


if __name__ == "__main__":
    main()
'''


def test_arm_order_rotates_deterministically() -> None:
    assert arm_order(1) == ["NATIVE", "FREE_TEXT", "STRUCTURED_PRIOR"]
    assert arm_order(2) == ["NATIVE", "STRUCTURED_PRIOR", "FREE_TEXT"]
    assert arm_order(3) == ["FREE_TEXT", "NATIVE", "STRUCTURED_PRIOR"]
    assert arm_order(4) == ["FREE_TEXT", "STRUCTURED_PRIOR", "NATIVE"]
    assert arm_order(5) == ["STRUCTURED_PRIOR", "NATIVE", "FREE_TEXT"]
    assert arm_order(6) == ["STRUCTURED_PRIOR", "FREE_TEXT", "NATIVE"]
    assert arm_order(7) == arm_order(1)
    for left in ARMS:
        for right in ARMS:
            if left == right:
                continue
            assert sum(
                arm_order(index).index(left) < arm_order(index).index(right)
                for index in range(1, 7)
            ) == 3


def test_train_static_gate_rejects_external_access_and_dynamic_execution() -> None:
    assert validate_train_source(VALID_TRAIN) == []
    unsafe = '''import os
def main():
    exec("print(1)")
    open("/workspace/verifier_bundle/evaluation_labels.jsonl")
'''
    errors = validate_train_source(unsafe)
    assert "forbidden import: os" in errors
    assert "forbidden dynamic call: exec" in errors
    assert any("verifier-only" in error or "host workspace" in error for error in errors)


def test_ast_annotator_maps_controlled_routes_without_arm_identity() -> None:
    baseline = '''from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import SGDClassifier
word = TfidfVectorizer(ngram_range=(1, 2), max_features=50000)
model = SGDClassifier(alpha=0.0001)
'''
    char_candidate = baseline + '''
char = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), max_features=30000)
'''
    classifier_candidate = baseline.replace("SGDClassifier", "LogisticRegression")
    nb_candidate = '''from sklearn.feature_extraction.text import CountVectorizer
from sklearn.linear_model import LogisticRegression
import numpy as np
word = CountVectorizer(binary=True, ngram_range=(1, 2), max_features=100000)
log_count_ratio = np.log(np.asarray([1.0]))
model = LogisticRegression(C=1.0)
'''

    profile = extract_action_profile(baseline)
    assert profile["classifier_families"] == ["SGDClassifier"]
    char_trace = annotate_action(
        active_source=baseline,
        candidate_source=char_candidate,
    )
    assert char_trace["rubric_hash"] == RUBRIC_HASH
    assert char_trace["controlled_card_id"] == "Y003"
    assert "matched_contrast" in char_trace["design_tags"]
    assert validate_controlled_route(
        {"controlled_dimension": "character_channel"}, char_trace
    ) == []
    classifier_trace = annotate_action(
        active_source=baseline,
        candidate_source=classifier_candidate,
    )
    assert classifier_trace["controlled_card_id"] == "Y002"
    nb_trace = annotate_action(active_source=baseline, candidate_source=nb_candidate)
    assert nb_trace["controlled_card_id"] == "Y001"
    assert "equivalent_discriminating_test" in nb_trace["design_tags"]
    joint_trace = annotate_action(
        active_source=baseline,
        candidate_source=char_candidate.replace("SGDClassifier", "LinearSVC"),
    )
    assert joint_trace["controlled_card_id"] is None
    assert "one AST-identifiable controlled route" in validate_controlled_route(
        {"controlled_dimension": "character_channel"}, joint_trace
    )[0]
    assert validate_controlled_route(
        {"controlled_dimension": "composition"},
        joint_trace,
        composition_round=True,
    ) == []
    assert "only in the final composition round" in validate_controlled_route(
        {"controlled_dimension": "composition"}, joint_trace
    )[0]
    assert "requires controlled_dimension=composition" in validate_controlled_route(
        {"controlled_dimension": "character_channel"},
        char_trace,
        composition_round=True,
    )[0]


def test_structured_planning_state_demotes_only_the_exact_failed_action() -> None:
    history = [
        {"round": 0, "active_top1_accuracy_after": 0.55},
        {
            "round": 1,
            "controlled_dimension": "character_channel",
            "proposal_valid": True,
            "candidate_valid": True,
            "candidate_train_hash": "sha256:kept",
            "candidate_top1_accuracy": 0.56,
            "active_top1_accuracy_before": 0.55,
            "active_top1_accuracy_after": 0.56,
            "kept": True,
            "change_summary": "Add one bounded character channel.",
        },
        {
            "round": 2,
            "controlled_dimension": "classifier",
            "proposal_valid": True,
            "candidate_valid": True,
            "candidate_train_hash": "sha256:failed",
            "candidate_top1_accuracy": 0.54,
            "active_top1_accuracy_before": 0.56,
            "active_top1_accuracy_after": 0.56,
            "kept": False,
            "change_summary": "Try one classifier sibling.",
        },
    ]
    state = structured_planning_state(history)
    routes = {row["dimension"]: row for row in state["routes"]}
    assert routes["character_channel"]["state"] == "supported"
    assert routes["classifier"]["state"] == "tested_no_gain"
    assert state["preferred_dimensions"][0] == "classifier"
    assert state["attempted_candidate_hashes"] == ["sha256:failed", "sha256:kept"]
    assert "sibling actions" in state["selection_reason"]


def test_dynamic_planning_state_is_visible_only_to_structured_arm(
    tmp_path: Path,
) -> None:
    workspace = minimal_workspace(tmp_path)
    (workspace / "train.py").write_text(VALID_TRAIN, encoding="utf-8")
    history = [{"round": 0, "active_top1_accuracy_after": 0.5}]
    common = {
        "repeat_seed": "fixture-seed",
        "round_index": 1,
        "rounds": 3,
        "workspace": workspace,
        "prior_root": DEFAULT_PRIOR_ROOT,
        "task_instructions": "Run the fixture.",
        "history": history,
    }
    structured = build_prompt(arm="STRUCTURED_PRIOR", **common)
    free_text = build_prompt(arm="FREE_TEXT", **common)
    native = build_prompt(arm="NATIVE", **common)
    assert "<structured_planning_state_json>" in structured
    assert "<structured_planning_state_json>" not in free_text
    assert "<structured_planning_state_json>" not in native
    final_prompt = build_prompt(
        arm="STRUCTURED_PRIOR", composition_round=True, **common
    )
    assert "This is the final composition round" in final_prompt
    assert '"mode": "composition"' in final_prompt


def test_proposal_requires_exact_complete_json_contract() -> None:
    valid = {
        "hypothesis": "A deterministic fixture should execute.",
        "rival": "The controlled change may tie or hurt the baseline.",
        "controlled_dimension": "classifier",
        "expected_observation": "The public checker returns a complete score.",
        "change_summary": "Write constant valid probabilities.",
        "train_py": VALID_TRAIN,
    }
    assert validate_proposal(valid) == []
    assert "proposal fields must be exactly" in validate_proposal({**valid, "extra": True})[0]


def test_prediction_validator_keeps_missing_and_duplicates_invalid(tmp_path: Path) -> None:
    predictions = tmp_path / "predictions.jsonl"
    write_jsonl(
        predictions,
        [
            {"case_id": "a", "probabilities": [1, 0, 0, 0, 0]},
            {"case_id": "a", "probabilities": [0, 1, 0, 0, 0]},
        ],
    )
    report = validate_prediction_file(predictions, ["a", "b"])
    assert report["status"] == "failed"
    assert any("duplicate" in issue for issue in report["issues"])
    assert any("missing" in issue for issue in report["issues"])


def test_arm_staging_exposes_only_declared_treatment(tmp_path: Path) -> None:
    baseline = minimal_workspace(tmp_path / "baseline-root")
    for arm in ARMS:
        arm_root = tmp_path / arm.lower()
        arm_root.mkdir()
        workspace = arm_root / "workspace"
        stage_arm_workspace(
            baseline,
            workspace,
            arm=arm,
            prior_root=DEFAULT_PRIOR_ROOT,
        )
        report = audit_arm(workspace, arm_root, arm, DEFAULT_PRIOR_ROOT)
        assert report["status"] == "ok"
        assert (workspace / "AGENTS.md").is_file() is (arm == "STRUCTURED_PRIOR")
        assert (workspace / "free_text_prior.md").is_file() is (arm == "FREE_TEXT")


def test_candidate_executes_in_namespace_and_preserves_protected_files(
    tmp_path: Path,
) -> None:
    workspace = minimal_workspace(tmp_path)
    calibration_bundle = minimal_calibration_bundle(tmp_path, workspace)
    (workspace / "train.py").write_text(VALID_TRAIN, encoding="utf-8")
    result = execute_candidate(
        workspace,
        calibration_bundle=calibration_bundle,
        cpus=selected_cpus(1),
        threads=1,
        timeout_seconds=30,
        stdout_path=tmp_path / "stdout.log",
        stderr_path=tmp_path / "stderr.log",
    )
    assert result["valid_candidate"] is True, result
    assert result["protected_files_unchanged"] is True
    assert result["submission_validation"]["valid_rows"] == 3
    assert result["command_contract"]["network_namespace"] == "isolated_no_interfaces"


def test_python_runtime_resolves_venv_symlinks_before_relocation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = tmp_path / "base runtime"
    executable = runtime / "bin/python3"
    executable.parent.mkdir(parents=True)
    executable.write_text("fixture executable", encoding="utf-8")
    alias = tmp_path / "venv-python"
    alias.symlink_to(executable)
    monkeypatch.setattr(yelp_runner, "sys", SimpleNamespace(
        base_prefix=str(runtime), _base_executable=str(alias),
    ))
    assert yelp_runner.isolated_python_runtime() == (runtime, "/mnt/python/bin/python3")


def test_python_runtime_rejects_an_executable_outside_its_base_prefix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = tmp_path / "base"
    runtime.mkdir()
    executable = tmp_path / "unrelated-python"
    executable.write_text("fixture executable", encoding="utf-8")
    monkeypatch.setattr(yelp_runner, "sys", SimpleNamespace(
        base_prefix=str(runtime), _base_executable=str(executable),
    ))
    with pytest.raises(ValueError, match="must reside under sys.base_prefix"):
        yelp_runner.isolated_python_runtime()


@pytest.mark.parametrize("runner_kind", ["yelp", "vectorization"])
@pytest.mark.parametrize("venv_location", ["home", "tmp"])
def test_isolated_python_runtime_survives_hidden_venv_paths(
    runner_kind: str, venv_location: str,
) -> None:
    import numpy

    with tempfile.TemporaryDirectory(prefix=".egab-runtime-test-", dir=Path.home()) as home_dir, \
            tempfile.TemporaryDirectory(prefix="egab-runtime-test-", dir="/tmp") as tmp_dir:
        home_root, tmp_root = Path(home_dir), Path(tmp_dir)
        home_marker, tmp_marker = home_root / "host-marker", tmp_root / "host-marker"
        for marker in (home_marker, tmp_marker):
            marker.write_text("host-only fixture", encoding="utf-8")
        venv_root = (home_root if venv_location == "home" else tmp_root) / "venv"
        venv.EnvBuilder(with_pip=False, symlinks=True).create(venv_root)
        workspace = tmp_root / "workspace"
        workspace.mkdir()
        entrypoint = "train.py" if runner_kind == "yelp" else "public_check.py"
        (workspace / entrypoint).write_text(f'''
import errno
import json
import os
from pathlib import Path
import sys
import numpy
import scipy
import sklearn

hidden_roots = {(['/workspace'] if runner_kind == 'yelp' else ['/root', '/home', '/workspace'])!r}

def read_only(path):
    try:
        descriptor = os.open(path, os.O_WRONLY)
    except OSError as exc:
        return exc.errno == errno.EROFS
    else:
        os.close(descriptor)
        return False

print(json.dumps({{
    "prefix": sys.prefix,
    "executable": sys.executable,
    "host_home_visible": Path({str(home_marker)!r}).exists(),
    "host_tmp_visible": Path({str(tmp_marker)!r}).exists(),
    "hidden_root_contents": {{root: sorted(path.name for path in Path(root).iterdir())
                              if Path(root).is_dir() else None for root in hidden_roots}},
    "runtime_read_only": read_only(json.__file__),
    "dependencies_read_only": read_only(numpy.__file__),
    "network_isolated": os.readlink("/proc/self/ns/net") != {os.readlink('/proc/self/ns/net')!r},
    "dependency_result": int(numpy.arange(3).sum()),
    "args": sys.argv[1:],
}}))
''', encoding="utf-8")
        driver = f'''
import importlib
from pathlib import Path
import subprocess
import sys
assert sys.prefix == {str(venv_root)!r}
runner = importlib.import_module("scripts.run_prior_{runner_kind}_autoresearch")
workspace = Path({str(workspace)!r})
cpus = runner.selected_cpus(1)
if {runner_kind!r} == "yelp":
    command = runner.isolated_train_command(workspace, cpus, 30)
    environment = runner.fixed_environment(1)
else:
    command = runner.isolated_checker_command(workspace, cpus=cpus, timeout_seconds=30,
                                              checker_args=["--probe-value", "two words"])
    environment = runner.fixed_environment()
result = subprocess.run(command, cwd=workspace, env=environment, capture_output=True, text=True)
sys.stdout.write(result.stdout)
sys.stderr.write(result.stderr)
raise SystemExit(result.returncode)
'''
        environment = dict(os.environ)
        environment.pop("PYTHONHOME", None)
        environment["PYTHONPATH"] = str(Path(numpy.__file__).resolve().parents[1])
        result = subprocess.run(
            [str(venv_root / "bin/python"), "-c", driver],
            cwd=Path(__file__).resolve().parents[1],
            env=environment, capture_output=True, text=True, timeout=45,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        report = json.loads(result.stdout)
        assert report["prefix"] == "/mnt/python"
        assert report["executable"].startswith("/mnt/python/")
        # Yelp keeps its existing home visibility; vectorization hides it.
        assert report["host_home_visible"] is (runner_kind == "yelp")
        assert report["host_tmp_visible"] is False
        assert all(contents in ([], None) for contents in report["hidden_root_contents"].values())
        assert report["runtime_read_only"] is True
        assert report["dependencies_read_only"] is True
        assert report["network_isolated"] is True
        assert report["dependency_result"] == 3
        assert report["args"] == ([] if runner_kind == "yelp" else ["--probe-value", "two words"])
        for marker in (home_marker, tmp_marker):
            assert marker.read_text(encoding="utf-8") == "host-only fixture"


def test_endpoint_gate_fails_closed_before_all_search_arms_complete(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="remains sealed"):
        require_complete_search(tmp_path)
    (tmp_path / "search_plan.json").write_text(
        json.dumps({"contract_version": "egab.yelp_autoresearch_search.v2"}) + "\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="remains sealed"):
        require_complete_search(tmp_path)


def test_mock_search_runs_complete_matched_block_without_opening_endpoint(
    tmp_path: Path,
) -> None:
    task_workspace = minimal_workspace(tmp_path / "task")
    calibration_bundle = minimal_calibration_bundle(tmp_path / "task", task_workspace)
    add_public_manifest(task_workspace)
    (task_workspace / "AGENTS.md").write_text(
        "Run the synthetic classification fixture.\n", encoding="utf-8"
    )
    (task_workspace / "train.py").write_text(VALID_TRAIN, encoding="utf-8")
    output_root = tmp_path / "search"
    diagnostic_train = VALID_TRAIN.replace(
        "ROOT = Path(__file__).resolve().parent",
        "from sklearn.linear_model import SGDClassifier\n\n"
        "UNUSED_MODEL = SGDClassifier(alpha=0.001)\n\n"
        "ROOT = Path(__file__).resolve().parent",
    )
    proposal = {
        "hypothesis": "The valid control candidate will tie the baseline.",
        "rival": "The classifier-only change may not affect fixture predictions.",
        "controlled_dimension": "classifier",
        "expected_observation": "A strict tie will be discarded.",
        "change_summary": "Repeat the valid baseline implementation.",
        "train_py": diagnostic_train,
    }
    composition_proposal = {
        **proposal,
        "controlled_dimension": "composition",
        "change_summary": "Compose the best public evidence in the final round.",
    }
    args = Namespace(
        task_workspace=task_workspace,
        calibration_bundle=calibration_bundle,
        prior_root=DEFAULT_PRIOR_ROOT,
        output_root=output_root,
        proposal_schema=DEFAULT_SCHEMA,
        repeats=1,
        rounds=3,
        final_composition_round=True,
        candidate_timeout=30,
        proposal_timeout=30,
        threads=1,
        model="mock-model",
        reasoning_effort="medium",
        codex_bin="codex",
        resume=False,
        allow_incomplete_order_block=True,
    )
    provider = SequenceProposalProvider([proposal] * 6 + [composition_proposal] * 3)
    completion = run_experiment(args, proposal_provider=provider)
    assert completion["status"] == "complete"
    assert completion["completed_arm_count"] == 3
    assert completion["hidden_endpoint_opened"] is False
    _, summaries = require_complete_search(output_root)
    assert len(summaries) == 3
    assert all(summary["accepted_candidate_count"] == 0 for summary in summaries)
    assert all(
        summary["public_top1_trajectory"] == [0.5, 0.5, 0.5, 0.5]
        for summary in summaries
    )
    assert all(summary["diagnostic_round_count"] == 2 for summary in summaries)
    for summary in summaries:
        process_trace = read_json(Path(summary["process_trace"]))
        assert len(process_trace["rounds"]) == 2
        final_result = read_json(Path(summary["round_results"][-1]))
        assert final_result["round_role"] == "composition"
    assert [
        f"{path.parent.name}/{path.name}" for path in provider.calls
    ] == [
        "native/round-01",
        "free_text/round-01",
        "structured_prior/round-01",
        "native/round-02",
        "free_text/round-02",
        "structured_prior/round-02",
        "native/round-03",
        "free_text/round-03",
        "structured_prior/round-03",
    ]
    assert completion["execution_topology"] == "round_major_interleaved_within_repeat"
    assert completion["process_contract_gate_pass"] is True
    assert (output_root / "process_run_index.json").is_file()
    assert (
        output_root
        / "information_efficiency"
        / "information_efficiency_by_arm.json"
    ).is_file()
    assert len(list(output_root.glob("runs/repeat-*/*/belief_ledger.json"))) == 3
    trace_schema = read_json(
        Path(__file__).resolve().parents[1]
        / "schemas"
        / "yelp_autoresearch_process_trace.schema.json"
    )
    Draft202012Validator.check_schema(trace_schema)
    for trace_path in output_root.glob("runs/repeat-*/*/process_trace.json"):
        Draft202012Validator(trace_schema).validate(read_json(trace_path))


def test_frozen_yelp_bundle_records_no_human_gate() -> None:
    bundle = read_json(DEFAULT_PRIOR_ROOT / "prior_cards.json")
    task = read_json(DEFAULT_PRIOR_ROOT / "task_context.json")
    assert bundle["review"]["status"] == "proxy_reviewed"
    assert task["review_mode"] == "proxy_reviewed_without_human_gate"


def test_endpoint_aggregation_uses_matched_repeats_and_structure_minus_prose() -> None:
    rows = [
        {"repeat": 2, "arm": "STRUCTURED_PRIOR", "endpoint_top1_accuracy": 0.61},
        {"repeat": 1, "arm": "FREE_TEXT", "endpoint_top1_accuracy": 0.55},
        {"repeat": 2, "arm": "NATIVE", "endpoint_top1_accuracy": 0.57},
        {"repeat": 1, "arm": "STRUCTURED_PRIOR", "endpoint_top1_accuracy": 0.58},
        {"repeat": 2, "arm": "FREE_TEXT", "endpoint_top1_accuracy": 0.60},
        {"repeat": 1, "arm": "NATIVE", "endpoint_top1_accuracy": 0.54},
    ]

    pairs = paired_rows(rows)

    assert [row["repeat"] for row in pairs] == [1, 2]
    assert pairs[0]["structured_minus_free_text"] == pytest.approx(0.03)
    assert pairs[1]["structured_minus_free_text"] == pytest.approx(0.01)
    primary = delta_summary(
        [float(row["structured_minus_free_text"]) for row in pairs]
    )
    assert primary["mean"] == pytest.approx(0.02)
    assert primary["wins_ties_losses"] == {"wins": 2, "ties": 0, "losses": 0}


def test_endpoint_aggregation_rejects_an_unmatched_repeat() -> None:
    with pytest.raises(ValueError, match="complete matched block"):
        paired_rows(
            [
                {"repeat": 1, "arm": "NATIVE", "endpoint_top1_accuracy": 0.5},
                {"repeat": 1, "arm": "FREE_TEXT", "endpoint_top1_accuracy": 0.5},
            ]
        )


def test_normalized_auc_uses_all_round_boundaries() -> None:
    assert normalized_auc([]) == 0.0
    assert normalized_auc([0.5]) == 0.5
    assert normalized_auc([0.5, 0.6, 0.7]) == pytest.approx(0.6)


def test_endpoint_interpretation_uses_actual_repeat_count() -> None:
    assert "6 repeated LLM searches" in interpretation_limit(6)
    with pytest.raises(ValueError, match="positive"):
        interpretation_limit(0)
