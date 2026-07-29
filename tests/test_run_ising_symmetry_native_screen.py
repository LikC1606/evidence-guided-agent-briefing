from __future__ import annotations

from scripts.run_ising_symmetry_native_screen import symmetry_route_collision


def test_native_collision_detects_global_reversal_mechanism() -> None:
    hypothesis = {
        "statement": "Average predictions over each sample and its global spin flip.",
        "mechanism": "The phase should be invariant to sign reversal.",
        "isolation_reason": "one mechanism",
    }
    assert symmetry_route_collision(hypothesis, "def main(): pass")


def test_native_collision_does_not_reject_unrelated_open_hypothesis() -> None:
    hypothesis = {
        "statement": "Use local nearest-neighbor correlation summaries.",
        "mechanism": "Ordered phases have stronger short-range correlations.",
        "isolation_reason": "one representation change",
    }
    assert not symmetry_route_collision(hypothesis, "def main(): pass")
