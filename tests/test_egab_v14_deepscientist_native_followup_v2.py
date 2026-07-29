from __future__ import annotations

import os

from scripts.run_egab_v14_deepscientist_native_followup_v2 import (
    CODEX_SANDBOX_MODE,
    CONTRACT_NAME,
    CONTRACT_VERSION,
)


def test_v2_freezes_windows_sandbox_repair() -> None:
    assert CONTRACT_NAME == "DEEPSCIENTIST_NATIVE_FOLLOWUP_V2_CONTRACT.json"
    assert CONTRACT_VERSION.endswith(".v2")
    assert CODEX_SANDBOX_MODE == "danger-full-access"


def test_v2_sandbox_override_name_is_not_a_credential() -> None:
    assert "PASSWORD" not in "DEEPSCIENTIST_CODEX_SANDBOX_MODE"
    assert os.environ.get("DEEPSCIENTIST_CODEX_SANDBOX_MODE") in {
        None,
        CODEX_SANDBOX_MODE,
    }
