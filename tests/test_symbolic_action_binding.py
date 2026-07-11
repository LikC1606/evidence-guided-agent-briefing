import json

import pytest

from scripts.symbolic_action_binding import extract_action_bindings, main
from scripts.symbolic_strategy_contract import fallback_strategy


def test_symbolic_binding_normalizes_unordered_strategy_fields() -> None:
    first = fallback_strategy(["p000"], 1)
    first["formula_strategies"][0].update(
        unary_transforms=["sqrt", "identity"],
        interactions=[["x1", "x0"], ["x2", "x0"]],
    )
    second = json.loads(json.dumps(first))
    second["formula_strategies"][0].update(
        unary_transforms=["identity", "sqrt"],
        interactions=[["x0", "x2"], ["x0", "x1"]],
    )

    assert extract_action_bindings(first, ["p000"]) == extract_action_bindings(
        second, ["p000"]
    )


def test_symbolic_binding_rejects_incomplete_strategy() -> None:
    with pytest.raises(ValueError, match="missing formula strategy"):
        extract_action_bindings(fallback_strategy(["p000"], 1), ["p000", "p001"])


def test_public_helper_prints_only_binding_map(tmp_path, capsys) -> None:
    strategy = tmp_path / "strategy.json"
    manifest = tmp_path / "manifest.json"
    strategy.write_text(
        json.dumps(fallback_strategy(["p000"], 1)), encoding="utf-8"
    )
    manifest.write_text(
        json.dumps({"problems": [{"formula_id": "p000"}]}), encoding="utf-8"
    )

    assert main(
        ["--strategy", str(strategy), "--public-manifest", str(manifest)]
    ) == 0
    assert set(json.loads(capsys.readouterr().out)) == {"p000"}
