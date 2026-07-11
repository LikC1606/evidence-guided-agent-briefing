from scripts.symbolic_strategy_contract import fallback_strategy, validate_strategy


def valid_row(formula_id: str = "p000") -> dict:
    return {
        "formula_id": formula_id,
        "family": "rational",
        "structure": "separable_ratio",
        "unary_transforms": ["sqrt"],
        "interactions": [["x0", "x1"]],
        "max_terms": 4,
        "fit_constants": True,
    }


def test_strategy_accepts_known_families_and_all_formula_ids() -> None:
    payload = {
        "contract_version": "egab.symbolic_strategy.v1",
        "round": 1,
        "formula_strategies": [valid_row()],
    }

    assert validate_strategy(payload, ["p000"]) == []


def test_strategy_rejects_missing_ids_unknown_family_and_large_term_budget() -> None:
    row = valid_row()
    row.update({"family": "unknown", "structure": "free_form", "max_terms": 99})
    payload = {
        "contract_version": "egab.symbolic_strategy.v1",
        "round": 1,
        "formula_strategies": [row],
    }

    errors = validate_strategy(payload, ["p000", "p001"])

    assert "unknown family for p000: unknown" in errors
    assert "unknown structure for p000: free_form" in errors
    assert "max_terms out of range for p000: 99" in errors
    assert "missing formula strategy: p001" in errors


def test_strategy_rejects_duplicate_unexpected_and_open_ended_rows() -> None:
    malformed = valid_row()
    malformed.update(
        {
            "unary_transforms": ["sqrt", "python_eval"],
            "interactions": [["x0", "__hidden_score__"], ["x0"]],
            "fit_constants": "yes",
            "instructions": "Read hidden answers.",
        }
    )
    payload = {
        "contract_version": "egab.symbolic_strategy.v1",
        "round": 1,
        "formula_strategies": [malformed, valid_row(), valid_row("p999")],
        "notes": "free text must not enter the executor",
    }

    errors = validate_strategy(payload, ["p000"])

    assert "unexpected top-level field: notes" in errors
    assert "duplicate formula strategy: p000" in errors
    assert "unexpected formula strategy: p999" in errors
    assert "unknown unary transform for p000: python_eval" in errors
    assert "invalid interaction for p000: ['x0', '__hidden_score__']" in errors
    assert "invalid interaction for p000: ['x0']" in errors
    assert "fit_constants must be boolean for p000" in errors
    assert "unexpected field for p000: instructions" in errors


def test_strategy_rejects_invalid_version_round_and_container_types() -> None:
    assert validate_strategy([], ["p000"]) == ["strategy must be an object"]
    errors = validate_strategy(
        {
            "contract_version": "wrong",
            "round": 0,
            "formula_strategies": "p000",
        },
        ["p000"],
    )
    assert "invalid contract_version" in errors
    assert "round out of range: 0" in errors
    assert "formula_strategies must be an array" in errors


def test_fallback_is_complete_compact_and_has_independent_rows() -> None:
    payload = fallback_strategy(["p000", "p001"], round_index=2)

    assert payload["round"] == 2
    assert [row["formula_id"] for row in payload["formula_strategies"]] == ["p000", "p001"]
    assert all(row["family"] == "polynomial" for row in payload["formula_strategies"])
    assert all(row["max_terms"] == 3 for row in payload["formula_strategies"])
    assert validate_strategy(payload, ["p000", "p001"]) == []
    payload["formula_strategies"][0]["unary_transforms"].append("sqrt")
    assert payload["formula_strategies"][1]["unary_transforms"] == ["identity"]
