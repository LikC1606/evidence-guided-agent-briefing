from __future__ import annotations

from pathlib import Path

import pytest

from scripts.run_newtonbench_native_trial import _safe_remote_root, _snapshot_checksums


def test_remote_snapshot_root_accepts_only_absolute_safe_segments() -> None:
    assert _safe_remote_root("/workspace/air/egab_runs/v12-screen") == (
        "/workspace/air/egab_runs/v12-screen"
    )
    for value in ("relative/root", "/workspace/../secret", "/workspace/x;touch-y"):
        with pytest.raises(ValueError, match="absolute safe path"):
            _safe_remote_root(value)


def test_snapshot_checksums_are_stable_and_do_not_include_deploy_manifest(
    tmp_path: Path,
) -> None:
    (tmp_path / "agent_seed").mkdir()
    (tmp_path / "agent_seed" / "heuristic.py").write_text(
        "def heuristic_fn(*args): return None, True\n", encoding="utf-8"
    )
    (tmp_path / "DEPLOY_SHA256SUMS").write_text("stale\n", encoding="ascii")

    first = _snapshot_checksums(tmp_path)
    second = _snapshot_checksums(tmp_path)

    assert first == second
    assert [relative for _, relative in first] == ["agent_seed/heuristic.py"]
