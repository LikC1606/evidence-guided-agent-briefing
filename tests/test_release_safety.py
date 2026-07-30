#!/usr/bin/env python3

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from scripts.check_release_safety import (
    PRIVATE_PATH_PATTERNS,
    is_allowed_defensive_secret_reference,
)


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_release_safety.py"


def test_release_safety_accepts_current_repo() -> None:
    result = subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Release safety check passed" in result.stdout


def test_release_safety_allows_cleanup_plan_secret_filename_examples() -> None:
    text = (ROOT / "scripts" / "check_release_safety.py").read_text(encoding="utf-8")

    assert "tests/test_release_cleanup_plan.py" in text


def test_release_safety_ignores_python_build_artifacts() -> None:
    text = (ROOT / "scripts" / "check_release_safety.py").read_text(encoding="utf-8")

    assert '"build"' in text
    assert '"dist"' in text
    assert "egg-info" in text


def test_private_path_patterns_do_not_reject_https_urls() -> None:
    source_url = "https://space.mit.edu/home/tegmark/aifeynman.html"
    private_path = "output written to /home/researcher/results.json"

    assert not any(pattern.search(source_url) for pattern in PRIVATE_PATH_PATTERNS)
    assert any(pattern.search(private_path) for pattern in PRIVATE_PATH_PATTERNS)


def test_release_safety_allows_only_exact_owner_defensive_references() -> None:
    owner = "scripts/adbench_owner_launcher.py"
    cmapss_owner = "scripts/cmapss_fd002_owner_launcher.py"
    classification_owner = "scripts/matbench_classification_owner_launcher.py"
    hyperspectral_owner = "scripts/hyperspectral_spatial_owner_launcher.py"
    satlib_owner = "scripts/mlgym_satlib_owner_launcher.py"
    ucr_campaign = "scripts/run_ucr_predictive_v15_main_campaign.py"

    assert is_allowed_defensive_secret_reference(owner, '        "OPENAI_API_KEY",')
    assert is_allowed_defensive_secret_reference(owner, '    "auth.json",')
    assert is_allowed_defensive_secret_reference(
        classification_owner, '        "OPENAI_API_KEY",'
    )
    assert is_allowed_defensive_secret_reference(
        classification_owner, '    "auth.json",'
    )
    assert is_allowed_defensive_secret_reference(
        hyperspectral_owner, '        "OPENAI_API_KEY",'
    )
    assert is_allowed_defensive_secret_reference(
        hyperspectral_owner, '    "auth.json",'
    )
    assert is_allowed_defensive_secret_reference(satlib_owner, '    "auth.json",')
    assert is_allowed_defensive_secret_reference(
        cmapss_owner, '        "OPENAI_API_KEY",'
    )
    assert is_allowed_defensive_secret_reference(
        ucr_campaign, '        "OPENAI_API_KEY",'
    )
    evaluator_scrubbers = (
        "scripts/run_glider_dynamics_fresh_state_autoresearch_replication.py",
        "scripts/run_glider_dynamics_fresh_state_deepscientist.py",
        "scripts/run_pmlb_gametes_fresh_state_deepscientist.py",
        "scripts/run_shear_flow_fresh_state_deepscientist.py",
        "scripts/run_uci_physics_native_headroom.py",
    )
    assert all(
        is_allowed_defensive_secret_reference(path, '        "OPENAI_API_KEY",')
        for path in evaluator_scrubbers
    )
    uci_physics_owner = "scripts/uci_physics_owner_launcher.py"
    assert is_allowed_defensive_secret_reference(
        uci_physics_owner, '        "OPENAI_API_KEY",'
    )
    assert is_allowed_defensive_secret_reference(
        uci_physics_owner, '    "auth.json",'
    )
    assert not is_allowed_defensive_secret_reference(
        owner, 'token_path = "/private/auth.json"'
    )
    assert not is_allowed_defensive_secret_reference(
        "scripts/untrusted.py", '"OPENAI_API_KEY",'
    )
