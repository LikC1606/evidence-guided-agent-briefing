import json

import pytest

from scripts.symbolic_route_action import (
    SYMBOLIC_TAG_ADAPTER_ID,
    action_vocabulary,
    compile_route_constraints,
    describe_actions,
    main,
)
from scripts.symbolic_strategy_contract import fallback_strategy


def test_symbolic_action_tags_are_deterministic() -> None:
    strategy = fallback_strategy(["p000"], 1)
    row = strategy["formula_strategies"][0]
    row.update(
        family="ratio",
        structure="separable_ratio",
        unary_transforms=["identity", "log"],
        interactions=[["x0", "x1"]],
        max_terms=3,
        fit_constants=False,
    )
    first = describe_actions(strategy, ["p000"])
    second = describe_actions(json.loads(json.dumps(strategy)), ["p000"])
    assert first == second
    assert first["p000"] >= {
        "family:ratio",
        "structure:separable_ratio",
        "transform:identity",
        "transform:log",
        "terms:small",
        "interactions:present",
        "fit_constants:false",
    }
    assert first["p000"] <= action_vocabulary()


def test_symbolic_route_compiler_emits_bounded_constraints() -> None:
    route = {
        "route_id": "route-003",
        "route": "E_AIF_2019: Compare product and ratio before broader rational search.",
        "supporting_evidence_ids": ["E_AIF_2019"],
    }
    constraints = compile_route_constraints(route)
    assert constraints == {
        "contract_version": "egab.route_action_constraints.v1",
        "adapter_id": SYMBOLIC_TAG_ADAPTER_ID,
        "require_any": ["family:product", "family:ratio", "family:rational"],
        "require_all": [],
        "forbid": [],
        "exception_required_for_any": ["family:rational"],
    }


def test_symbolic_route_compiler_captures_small_budget_and_only_when() -> None:
    constraints = compile_route_constraints(
        {
            "route_id": "route-002",
            "route": (
                "Start with polynomial or ode_polynomial and a small term budget; "
                "use product only when interactions are visibly necessary."
            ),
            "supporting_evidence_ids": ["E1"],
        }
    )
    assert constraints is not None
    assert constraints["require_any"] == [
        "family:polynomial",
        "family:product",
        "family:ode_polynomial",
    ]
    assert constraints["require_all"] == ["terms:small"]
    assert constraints["exception_required_for_any"] == ["family:product"]


def test_symbolic_route_compiler_abstains_without_action_terms() -> None:
    route = {
        "route_id": "control-001",
        "route": "Retain an improving incumbent after public feedback.",
        "supporting_evidence_ids": ["E1"],
    }
    assert compile_route_constraints(route) is None


def test_public_helper_reports_action_and_route_compatibility(
    tmp_path, capsys
) -> None:
    strategy = fallback_strategy(["p000"], 1)
    strategy["formula_strategies"][0].update(
        family="ratio", structure="separable_ratio"
    )
    constraints = compile_route_constraints(
        {
            "route_id": "route-003",
            "route": "Compare product and ratio before broader rational search.",
            "supporting_evidence_ids": ["E1"],
        }
    )
    policy = {
        "contract_version": "egab.policy_ir.v3",
        "route_clusters": [
            {
                "route_id": "route-003",
                "supporting_evidence_ids": ["E1"],
                "action_constraints": constraints,
            }
        ],
    }
    trace = {
        "decisions": [
            {
                "unit_id": "p000",
                "selected_route_id": "route-003",
                "action": "select",
                "exception": None,
            }
        ]
    }
    files = {
        "strategy": strategy,
        "manifest": {"problems": [{"formula_id": "p000"}]},
        "policy": policy,
        "trace": trace,
    }
    paths = {}
    for name, payload in files.items():
        paths[name] = tmp_path / f"{name}.json"
        paths[name].write_text(json.dumps(payload), encoding="utf-8")
    assert (
        main(
            [
                "--strategy",
                str(paths["strategy"]),
                "--public-manifest",
                str(paths["manifest"]),
                "--policy-ir",
                str(paths["policy"]),
                "--decision-trace",
                str(paths["trace"]),
            ]
        )
        == 0
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["route_action_report"]["route_action_status"] == "compatible"
    assert set(payload["action_ids"]) == {"p000"}
    assert payload["action_tags"]["p000"] == sorted(
        payload["action_tags"]["p000"]
    )


def test_public_helper_rejects_another_adapter(tmp_path) -> None:
    strategy = fallback_strategy(["p000"], 1)
    payloads = {
        "strategy": strategy,
        "manifest": {"problems": [{"formula_id": "p000"}]},
        "policy": {
            "contract_version": "egab.policy_ir.v3",
            "route_clusters": [
                {
                    "route_id": "route-001",
                    "supporting_evidence_ids": ["E1"],
                    "action_constraints": {
                        "contract_version": "egab.route_action_constraints.v1",
                        "adapter_id": "other.tags.v1",
                        "require_any": ["family:linear"],
                        "require_all": [],
                        "forbid": [],
                        "exception_required_for_any": [],
                    },
                }
            ],
        },
        "trace": {
            "decisions": [
                {
                    "unit_id": "p000",
                    "selected_route_id": "route-001",
                    "action": "select",
                    "exception": None,
                }
            ]
        },
    }
    paths = {}
    for name, payload in payloads.items():
        paths[name] = tmp_path / f"{name}.json"
        paths[name].write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="route action adapter"):
        main(
            [
                "--strategy",
                str(paths["strategy"]),
                "--public-manifest",
                str(paths["manifest"]),
                "--policy-ir",
                str(paths["policy"]),
                "--decision-trace",
                str(paths["trace"]),
            ]
        )
