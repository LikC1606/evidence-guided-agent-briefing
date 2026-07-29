from __future__ import annotations

from scripts.analyze_pmlb_structural_loo_campaign import (
    exact_one_sided_sign_flip_p_value,
)


def test_exact_sign_flip_has_resolution_for_nineteen_source_families() -> None:
    values = [float(index + 1) for index in range(19)]
    assert exact_one_sided_sign_flip_p_value(values) == 1 / (2**19)
