#!/usr/bin/env python3
"""Resolve optional command-line tools across supported platforms."""

from __future__ import annotations

import os
import shutil
from pathlib import Path


def find_bash() -> str | None:
    discovered = shutil.which("bash")
    if discovered:
        return discovered
    if os.name != "nt":
        return None
    git = shutil.which("git")
    if not git:
        return None
    candidate = Path(git).resolve().parents[1] / "bin" / "bash.exe"
    return str(candidate) if candidate.is_file() else None
