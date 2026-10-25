"""Baseline reuse over temporary public fixtures, without inference or a DB.

The actual freeze, integrity checks, run loop, sessions and analysis execute.
Only Git metadata, the model transport and the native evaluator are local test
adapters. Historical calls deliberately stay outside the new run's ledger.
"""

from copy import deepcopy
from dataclasses import dataclass
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.agent_model import ModelReply
from scripts import benchmark_database as database


def read_json(path):
    return json.loads(Path(path).read_text())


def write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False))


def synthetic_result(arm="baseline", run_index=0):
    return {
        "arm": arm, "run_index": run_index, "score": 1.0,
        "metrics": {"correct": 40, "total_questions": 40, "total_queries": 0},
        "summary": "Forty public synthetic outcomes; no benchmark data was used.",
        "outcomes": [{"instance_id": f"public-fixture-{index}", "instance_index": index,
                      "reward": 1.0, "success": True} for index in range(40)],
        "cost": {"model_calls": 40, "by_role": {"actor": 40},
                 "tokens": {"prompt_tokens": 80, "completion_tokens": 40, "total_tokens": 120},
                 "usage_complete": True, "generation_seconds": 4.0,
                 "external_model_api_cost_usd": 0, "gpu_cost_usd": None},
        "memory": {"facts": [], "total_count": 0},
    }


@pytest.fixture
def campaigns(tmp_path, monkeypatch):
    upstream, assets, model = [tmp_path / name for name in ("upstream", "assets", "model")]
    for path in (upstream, assets, model):
        path.mkdir()
    tracked = {"src/public_fixture.py": "PUBLIC_FIXTURE = True\n",
               "data/database_exploration/questions.json": '{"public_fixture": true}\n',
               "README.md": "Disposable public software test fixture.\n"}
    for name, content in tracked.items():
        path = upstream / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    for name in ("products.db", "products_drifted.db"):
        # Deliberately not SQLite: freeze hashes files; no evaluator opens them.
        (assets / name).write_bytes(("public fixture bytes: " + name).encode())
    manifest = {
        "dataset_repository": "public/synthetic-software-fixture", "dataset_revision": "fixture-v1",
        "files": [{"name": name, "sha256": database.digest(assets / name)}
                  for name in ("products.db", "products_drifted.db")],
    }
    write_json(assets / "manifest.json", manifest)
    (model / "weights.safetensors").write_bytes(b"public fixture; not loadable weights")
    (model / "config.json").write_text('{"synthetic": true}')

    def git_output(arguments, **kwargs):
        assert Path(kwargs["cwd"]).resolve() == upstream.resolve()
        if arguments[1] == "rev-parse":
            return database.UPSTREAM_COMMIT
        if arguments[1] == "status":
            return ""
        if arguments[1] == "ls-files":
            return ("\0".join(tracked) + "\0").encode()
        raise AssertionError(arguments)

    monkeypatch.setattr(database.subprocess, "check_output", git_output)
    historical = tmp_path / "historical-protocol-nine"
    database.freeze(upstream, assets, model, historical, assistance_mode="chat")
    (historical / "run").mkdir()
    result_path = historical / "run/baseline--run-0--result.json"
    write_json(result_path, synthetic_result())
    (historical / "run/calls.jsonl").write_text(json.dumps({
        "arm": "baseline", "role": "actor", "historical_marker": "HISTORICAL_LEDGER_ONLY"}) + "\n")
    return SimpleNamespace(root=tmp_path, upstream=upstream, assets=assets, model=model,
                           historical=historical, result_path=result_path)


def freeze_reusing(campaigns, *, name="next-campaign", **options):
    target = campaigns.root / name
    options.setdefault("entry_control", True)
    plan = database.freeze(campaigns.upstream, campaigns.assets, campaigns.model, target,
                           baseline_from=campaigns.historical, **options)
    return target, plan


def change_historical_plan(campaigns, change):
    path = campaigns.historical / "plan.json"
    plan = read_json(path)
    change(plan)
    write_json(path, plan)


def test_cli_freeze_snapshots_baseline_and_accepts_helper_and_protocol_changes(campaigns, capsys):
    historical = campaigns.historical
    source_plan = read_json(historical / "plan.json")
    assert source_plan["protocol_revision"] == 9
    # Historical v9b plans predate the independently versioned baseline contract.
    source_plan.pop("baseline_contract_revision")
    # A helper-only change must not invalidate the unchanged baseline actor.
    helper_name = "scripts/collaboration_reply.py"
    helper = historical / "source" / helper_name
    helper.write_text(helper.read_text() + "\n# Earlier synthetic helper revision.\n")
    source_plan["source_hashes"][helper_name] = database.digest(helper)
    source_plan["helper_max_tokens"] = 137
    source_plan["helper_calls_per_question"] = 2
    source_plan["memory_max_chars"] = 4000
    source_plan["context_delivery"] = "earlier helper-only delivery protocol"
    write_json(historical / "plan.json", source_plan)
    source_plan_hash = database.digest(historical / "plan.json")
    source_result_hash = database.digest(campaigns.result_path)
    target = campaigns.root / "next-via-cli"

    assert database.main([
        "freeze", "--upstream", str(campaigns.upstream), "--assets", str(campaigns.assets),
        "--model-path", str(campaigns.model), "--out", str(target), "--entry-control",
        "--baseline-from", str(historical), "--assistance-mode", "chat",
    ]) == 0

    assert json.loads(capsys.readouterr().out)["campaign"] == str(target)
    plan = database.verify_snapshot(target)
    assert plan["protocol_revision"] == 10
    assert plan["arms"] == [*database.ARMS, database.ENTRY_CONTROL_ARM]
    assert plan["helper_max_tokens"] == 512
    assert plan["source_hashes"][helper_name] != source_plan["source_hashes"][helper_name]
    reuse = plan["baseline_reuse"]
    assert reuse["source_campaign"] == str(historical.resolve())
    assert reuse["source_plan"] == {"path": "baseline/plan.json", "sha256": source_plan_hash}
    assert reuse["results"]["0"] == {
        "path": "baseline/baseline--run-0--result.json", "sha256": source_result_hash,
        "source_result": str(campaigns.result_path.resolve()),
    }
    assert (target / reuse["source_plan"]["path"]).read_bytes() == (historical / "plan.json").read_bytes()
    assert (target / reuse["results"]["0"]["path"]).read_bytes() == campaigns.result_path.read_bytes()
    assert not (target / "baseline/calls.jsonl").exists()
    # Only the historical baseline has completed. Other arms/analysis are not
    # prerequisites for using that complete, compatible reference result.
    assert not (historical / "run/analysis.json").exists()


def test_cli_freeze_c_only_uses_explicit_helper_limits_without_changing_actor(campaigns, capsys):
    target = campaigns.root / "c-only-via-cli"
    assert database.main([
        "freeze", "--upstream", str(campaigns.upstream), "--assets", str(campaigns.assets),
        "--model-path", str(campaigns.model), "--out", str(target),
        "--arms", "egab_experience", "--baseline-from", str(campaigns.historical),
        "--helper-calls-per-question", "12", "--helper-requests-per-question", "12",
        "--helper-timeout-seconds", "40", "--semantic-assistance",
        "--reserve-answer-check-requests", "1", "--reserve-answer-check-calls", "2",
        "--max-answer-repairs", "2",
    ]) == 0
    assert json.loads(capsys.readouterr().out)["arms"] == ["egab_experience"]
    plan = database.verify_snapshot(target)
    assert plan["arms"] == ["egab_experience"] and plan["entry_control"]["enabled"] is False
    config = database.collaboration_config(plan, retain_experience=True)
    assert (config.max_model_calls, config.max_requests, config.timeout) == (12, 12, 40)
    assert plan["query_budget"] == 15 and plan["actor_max_calls_per_question"] == 24
    assert plan["response_timeout_seconds"] == 60 and plan["question_wall_seconds"] == 240
    assert plan["actor_prompt_sha256"] == read_json(campaigns.historical / "plan.json")["actor_prompt_sha256"]
    assert (target / "baseline/baseline--run-0--result.json").read_bytes() == campaigns.result_path.read_bytes()


@pytest.mark.parametrize("options", [
    {"arms": []}, {"arms": ["egab_experience", "egab_experience"]}, {"arms": ["unknown-arm"]},
    {"helper_calls_per_question": 0}, {"helper_requests_per_question": -1},
    {"helper_timeout_seconds": 0}, {"helper_timeout_seconds": float("nan")},
])
def test_invalid_selection_or_helper_limits_fail_before_creating_a_campaign(campaigns, options):
    target = campaigns.root / "invalid-selection"
    with pytest.raises(ValueError):
        database.freeze(campaigns.upstream, campaigns.assets, campaigns.model, target, **options)
    assert not target.exists()


def test_analyze_c_only_without_a_reference_does_not_require_other_arms(campaigns, capsys):
    target = campaigns.root / "c-only-without-reference"
    database.freeze(campaigns.upstream, campaigns.assets, campaigns.model, target, arms=["egab_experience"])
    (target / "run").mkdir()
    write_json(target / "run/egab_experience--run-0--result.json", synthetic_result("egab_experience"))
    assert database.main(["analyze", "--campaign", str(target), "--arms", "egab_experience"]) == 0
    analysis = json.loads(capsys.readouterr().out)
    assert analysis["complete"] is True and analysis["comparisons"] == []
    assert [row["arm"] for row in analysis["rows"]] == ["egab_experience"]


def test_run_rejects_an_arm_outside_the_frozen_selection_before_opening_workers(campaigns, monkeypatch):
    target = campaigns.root / "frozen-c-only"
    database.freeze(campaigns.upstream, campaigns.assets, campaigns.model, target, arms=["egab_experience"])
    monkeypatch.setattr(database, "ROOT", target / "source")
    with pytest.raises(ValueError, match="arms must select"):
        database.run(target, image="unused", runtime=campaigns.root, gpu="unused", arms=["baseline"])
    assert not (target / "run").exists()


@pytest.mark.parametrize("field, changed", [
    ("actor_prompt_sha256", "different actor prompt"),
    ("model", "public-fixture/different-model"),
    ("model_revision", "different-model-revision"),
    ("dataset_revision", "different-dataset-revision"),
    ("task", "different-software-task"),
    ("variant", "different-schema-variant"),
    ("task_seed", 43),
    ("run_indices", [1]),
    ("questions_per_sequence", 39),
    ("pre_migration_questions", 19),
    ("query_budget", 14),
    ("actor_max_calls_per_question", 23),
    ("actor_max_tokens", 511),
    ("actor_history_chars", 47000),
    ("context_tokens", 24000),
    ("decoding", "sampling instead of greedy"),
    ("response_timeout_seconds", 59),
    ("question_wall_seconds", 239),
    ("baseline_contract_revision", 2),
])
def test_baseline_affecting_configuration_mismatch_is_rejected(campaigns, field, changed):
    change_historical_plan(campaigns, lambda plan: plan.__setitem__(field, changed))
    with pytest.raises(ValueError):
        freeze_reusing(campaigns)


@pytest.mark.parametrize("changed_input", ["weights", "database", "upstream", "worker"])
def test_model_data_upstream_and_worker_changes_cannot_reuse_the_baseline(campaigns, changed_input):
    if changed_input == "weights":
        (campaigns.model / "weights.safetensors").write_bytes(b"different public synthetic weights")
    elif changed_input == "database":
        (campaigns.assets / "products.db").write_bytes(b"different public synthetic database bytes")
        manifest = read_json(campaigns.assets / "manifest.json")
        next(item for item in manifest["files"] if item["name"] == "products.db")["sha256"] = database.digest(
            campaigns.assets / "products.db")
        write_json(campaigns.assets / "manifest.json", manifest)
    elif changed_input == "upstream":
        (campaigns.upstream / "src/public_fixture.py").write_text("PUBLIC_FIXTURE = 'changed'\n")
    else:
        # Keep the old snapshot internally coherent, while changing the actual
        # worker implementation hash used to produce its reference result.
        path = campaigns.historical / "source/scripts/local_model_worker.py"
        path.write_text(path.read_text() + "\n# Different synthetic worker revision.\n")
        change_historical_plan(campaigns, lambda plan: plan["source_hashes"].__setitem__(
            "scripts/local_model_worker.py", database.digest(path)))
    with pytest.raises(ValueError):
        freeze_reusing(campaigns)


@pytest.mark.parametrize("fault", ["missing", "short", "metrics", "duplicate", "index", "run", "arm"])
def test_incomplete_or_misidentified_baseline_is_rejected(campaigns, fault):
    result = read_json(campaigns.result_path)
    if fault == "missing":
        campaigns.result_path.unlink()
    else:
        if fault == "short":
            result["outcomes"].pop()
        elif fault == "metrics":
            result["metrics"]["total_questions"] = 39
        elif fault == "duplicate":
            result["outcomes"][1]["instance_id"] = result["outcomes"][0]["instance_id"]
        elif fault == "index":
            result["outcomes"][1]["instance_index"] = 0
        elif fault == "run":
            result["run_index"] = 1
        else:
            result["arm"] = "egab_experience"
        write_json(campaigns.result_path, result)
    with pytest.raises((ValueError, FileNotFoundError)):
        freeze_reusing(campaigns)


@pytest.mark.parametrize("part", ["source_plan", "result"])
def test_frozen_reused_baseline_is_hash_checked(campaigns, part):
    target, plan = freeze_reusing(campaigns)
    reuse = plan["baseline_reuse"]
    file = target / (reuse["source_plan"]["path"] if part == "source_plan" else reuse["results"]["0"]["path"])
    file.write_bytes(file.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="[Bb]aseline|[Ff]rozen"):
        database.verify_snapshot(target)


def test_frozen_reuse_is_independent_of_later_changes_to_the_source_result(campaigns):
    target, plan = freeze_reusing(campaigns)
    frozen_result = target / plan["baseline_reuse"]["results"]["0"]["path"]
    original = frozen_result.read_bytes()
    campaigns.result_path.write_text('{"source_result_changed_after_freeze": true}')
    assert frozen_result.read_bytes() == original
    assert database.verify_snapshot(target)["baseline_reuse"] == plan["baseline_reuse"]


@dataclass
class SyntheticOutcome:
    instance_id: str
    instance_index: int
    reward: float = 1.0
    success: bool = True


@pytest.mark.parametrize("separate_helper", [False, True])
@pytest.mark.parametrize("selection", ["default", "freeze_c_only", "run_c_only"])
def test_run_skips_baseline_sessions_and_calls_and_analysis_identifies_historical_cost(
        campaigns, monkeypatch, separate_helper, selection):
    historical = read_json(campaigns.result_path)
    historical["metrics"]["native_private_field"] = "PRIVATE_METRIC_MARKER"
    historical["summary"] = "PRIVATE_SUMMARY_MARKER"
    historical["outcomes"][0]["metadata"] = {"answer": "PRIVATE_OUTCOME_MARKER"}
    historical["native_private_field"] = "PRIVATE_RESULT_MARKER"
    write_json(campaigns.result_path, historical)
    helper_options = {}
    if separate_helper:
        helper_path = campaigns.root / "separate-helper"
        helper_path.mkdir()
        (helper_path / "weights.safetensors").write_bytes(b"public separate helper fixture")
        helper_options = {"helper_model_path": helper_path, "helper_model_name": "public-helper-model"}
    if selection == "freeze_c_only":
        helper_options.update(arms=["egab_experience"], entry_control=False)
    target, plan = freeze_reusing(campaigns, **helper_options)
    source_result_hash = database.digest(campaigns.result_path)
    source_plan_hash = database.digest(campaigns.historical / "plan.json")
    created_arms, models = [], []
    original_session = database.DatabaseSession

    def create_session(model, plan_, arm, run_index, output):
        assert arm != "baseline", "A reused baseline must never create a fresh session"
        created_arms.append(arm)
        return original_session(model, plan_, arm, run_index, output)

    class LedgerModel:
        def __init__(self, command, log_path, stderr_path, model):
            self.calls, self.context = [], {}
            self.model = model
            self.log = Path(log_path).open("x")
            Path(stderr_path).write_text("Synthetic local transport; no worker process was launched.\n")
            self.closed = False
            models.append(self)

        def generate(self, messages, *, role="actor", max_tokens=512, timeout=60):
            assert self.context.get("arm") != "baseline", "Historical calls cannot enter this transport"
            assert role in {"actor", "preflight", "helper_preflight"}
            assert (self.model == "public-helper-model") is (role == "helper_preflight")
            payload = ({"ready": True} if role.endswith("preflight") else
                       {"action": "ANSWER", "content": "1"})
            usage = {"prompt_tokens": 2, "completion_tokens": 1, "total_tokens": 3}
            record = {"call_id": len(self.calls) + 1, **deepcopy(self.context),
                      "role": role, "messages": deepcopy(messages), "usage": usage,
                      "text": json.dumps(payload), "seconds": 0.1, "status": "ok"}
            self.calls.append(record)
            self.log.write(json.dumps(record) + "\n")
            self.log.flush()
            return ModelReply(record["text"], usage=usage)

        def close(self):
            self.log.close()
            self.closed = True

    def run_native_fixture(task, session, **kwargs):
        assert kwargs == {"show_progress": False, "reset_between_instances": False}
        for index in range(40):
            notice = "NOTICE: The live database schema or contents may have changed\n" if index == 20 else ""
            query = SimpleNamespace(instance_id=f"public-fixture-{index}", instance_index=index,
                                    prompt=notice + f"Public synthetic software question {index}.")
            action, metadata = session.respond(query)
            assert action == {"action": "ANSWER", "content": "1"}
            session.executed_action, session.executed_metadata = action, metadata
            session.observe(SimpleNamespace(content="Public synthetic completion feedback.", instance_complete=True))
        class NativeResult:
            instance_outcomes = [SyntheticOutcome(f"public-fixture-{i}", i) for i in range(40)]

            @property
            def metrics(self):
                raise AssertionError("Native metrics must not be read")

            @property
            def summary(self):
                raise AssertionError("Native summary must not be read")

            @property
            def score(self):
                raise AssertionError("The public score must be derived from native rewards")

        return NativeResult()

    modules = {"src.interface": SimpleNamespace(),
               "src.tasks.database_exploration.task": SimpleNamespace(),
               "src.runtime.runner": SimpleNamespace(run_task=run_native_fixture)}
    original_import = database.importlib.import_module

    def native_import(name, *args, **kwargs):
        return modules[name] if name in modules else original_import(name, *args, **kwargs)

    monkeypatch.setattr(database, "ROOT", target / "source")
    monkeypatch.setattr(database.sys, "path", list(database.sys.path))
    monkeypatch.setattr(database, "DatabaseSession", create_session)
    monkeypatch.setattr(database, "PipeModel", LedgerModel)
    monkeypatch.setattr(database, "worker_command", lambda *args, **kwargs: ["synthetic-local-adapter"])
    monkeypatch.setattr(database.importlib, "import_module", native_import)
    monkeypatch.setattr(database, "native_task_with_receipts", lambda *args, **kwargs: SimpleNamespace())
    monkeypatch.setattr(database, "native_system", lambda session, native: session)

    selected = ["egab_experience"] if selection == "run_c_only" else None
    analysis = database.run(target, image="public-fixture-image", runtime=campaigns.root, gpu="unused", arms=selected)

    expected_arms = (["egab_no_experience", "egab_experience", database.ENTRY_CONTROL_ARM]
                     if selection == "default" else ["egab_experience"])
    assert created_arms == expected_arms
    assert read_json(target / "run/launch.json")["arms"] == (plan["arms"] if selected is None else selected)
    assert len(models) == (2 if separate_helper else 1) and all(model.closed for model in models)
    ledger = [json.loads(line) for line in (target / "run/calls.jsonl").read_text().splitlines()]
    actor_calls = 40 * len(expected_arms)
    assert len(ledger) == actor_calls + 1 + int(separate_helper)
    assert [call["call_id"] for call in ledger] == list(range(1, len(ledger) + 1))
    if separate_helper:
        assert all(call["model"] == ("public-helper-model" if call["role"] == "helper_preflight" else plan["model"])
                   for call in ledger)
        assert read_json(target / "run/model-preflight.json")["helper"]["model"] == "public-helper-model"
    else:
        assert ledger == models[0].calls
    assert {call["arm"] for call in ledger} == {"preflight", *created_arms}
    assert "HISTORICAL_LEDGER_ONLY" not in (target / "run/calls.jsonl").read_text()
    assert sum(call["role"] == "preflight" for call in ledger) == 1
    assert sum(call["role"] == "helper_preflight" for call in ledger) == int(separate_helper)
    assert sum(call["role"] == "actor" for call in ledger) == actor_calls
    for arm in expected_arms:
        episodes = sorted((target / "run").glob(f"{arm}--run-0--q-*.json"))
        assert len(episodes) == 40
        if arm == "egab_experience":
            assert read_json(episodes[0])["experience_snapshot"].get("facts", []) == []
    provenance = {
        "execution": "reused", "source_campaign": str(campaigns.historical.resolve()),
        "source_plan_sha256": source_plan_hash, "source_result": str(campaigns.result_path.resolve()),
        "source_result_sha256": source_result_hash, "cost_is_historical": True,
    }
    result = read_json(target / "run/baseline--run-0--result.json")
    assert result["provenance"] == provenance
    original = read_json(campaigns.result_path)
    assert result["score"] == original["score"]
    assert result["metrics"] == {key: original["metrics"][key]
                                  for key in ("correct", "total_questions", "total_queries")}
    assert result["summary"] == "Native terminal feedback withheld."
    assert all(set(outcome) == {"instance_id", "instance_index", "success", "reward"}
               for outcome in result["outcomes"])
    assert "PRIVATE_" not in json.dumps(result)
    assert read_json(target / "baseline/baseline--run-0--result.json") == original
    assert database.digest(target / "baseline/baseline--run-0--result.json") == source_result_hash
    assert database.digest(campaigns.result_path) == source_result_hash
    baseline_row = next(row for row in analysis["rows"] if row["arm"] == "baseline")
    assert baseline_row["provenance"] == provenance
    assert baseline_row["cost"] == original["cost"]
    assert all(row["provenance"] == {"execution": "current_run"}
               for row in analysis["rows"] if row["arm"] != "baseline")
    accounting = analysis["cost_accounting"]
    assert accounting["scope"] == "arm inference only; protocol preflight excluded"
    assert accounting["new_model_calls"] == actor_calls
    assert accounting["reused_model_calls"] == 40
    assert accounting["new_tokens"] == {"prompt_tokens": actor_calls * 2, "completion_tokens": actor_calls,
                                         "total_tokens": actor_calls * 3}
    assert accounting["reused_tokens"] == {"prompt_tokens": 80, "completion_tokens": 40, "total_tokens": 120}
    assert read_json(target / "run/analysis.json") == analysis == database.analyze(target)
    if selection != "default":
        assert [row["arm"] for row in analysis["rows"]] == ["baseline", "egab_experience"]
        assert [(row["test"], row["control"]) for row in analysis["comparisons"]] == [("egab_experience", "baseline")]
        assert not (target / "run/egab_no_experience--run-0--result.json").exists()
        assert not list((target / "run").glob("baseline--run-0--q-*.json"))
