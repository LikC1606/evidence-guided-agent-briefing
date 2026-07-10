from argparse import Namespace

from scripts.generate_benchmark_run_matrix import build_matrix


def test_matrix_expands_framework_repetition_and_round_dimensions(tmp_path) -> None:
    args = Namespace(
        benchmark="external-symbolic",
        task="paper30",
        seeds=[0, 1, 2],
        budget="4 rounds",
        model_backend="gpt-5.4",
        agent="same research agent",
        frameworks=["deepscientist", "autoresearch"],
        rounds=4,
        diagnostic_arms="",
    )

    matrix = build_matrix(args, tmp_path)

    assert len(matrix["runs"]) == 72
    assert {row["framework"] for row in matrix["runs"]} == {"deepscientist", "autoresearch"}
    assert {row["round"] for row in matrix["runs"]} == {1, 2, 3, 4}
    assert all(row["execution_model"] == "gpt-5.4" for row in matrix["runs"])
    assert all(row["control_model"] == "gpt-5.6" for row in matrix["runs"])
    assert len({row["run_id"] for row in matrix["runs"]}) == 72
    assert len({row["workspace"] for row in matrix["runs"]}) == 72
    assert len({row["arm_order_block"] for row in matrix["runs"]}) == 6
    first = matrix["runs"][0]
    assert first["run_id"] == "external-symbolic__paper30__deepscientist__no_brief__seed0__r001"
    assert first["status"] == "planned"


def test_default_matrix_preserves_legacy_identifiers_and_workspace_layout(tmp_path) -> None:
    args = Namespace(
        benchmark="MLAgentBench",
        task="demo task",
        seeds=[11],
        budget="100 rounds",
        model_backend="gpt-5.4",
        agent="same downstream agent",
        diagnostic_arms="",
    )

    matrix = build_matrix(args, tmp_path)

    first = matrix["runs"][0]
    assert first["run_id"] == "mlagentbench__demo-task__no_brief__seed11"
    assert first["workspace"] == str(
        tmp_path / "runs" / "mlagentbench" / "demo-task" / "no_brief_seed11"
    )
    assert first["framework"] == "generic"
    assert first["round"] == 1
