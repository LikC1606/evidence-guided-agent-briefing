#!/usr/bin/env python3
"""Real updater provider for the EGAB/GENERIC memory loop.

Bridges ``experimental_memory.MemoryManager`` (which expects a
``(prompt, max_tokens, timeout) -> (text, err)`` callable) to the same
Codex provider used to run the benchmark agent (task book 4.5 / 6.3: updater
must consume committed public events and return a JSON patch). The updater is a
short-lived ``codex exec`` invocation so it shares the provider/credentials and
does not consume any evaluation budget.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Callable

Updater = Callable[[str, int, float], tuple[str, str]]


def default_codex_binary() -> str:
    return "/run/determined/workdir/.nvm/versions/node/v24.21.0/bin/codex"


def make_codex_updater(
    *,
    model: str = "glm-flash",
    codex_binary: str | None = None,
    timeout: float = 120.0,
    cwd: Path | None = None,
    extra_flags: list[str] | None = None,
) -> Updater:
    """Return an updater that asks Codex (one-shot) for a JSON memory patch."""
    binary = codex_binary or default_codex_binary()
    workdir = cwd or Path.cwd()
    flags = list(extra_flags or [])
    # deterministic-ish per invocation; no interactive git hooks
    flags += [
        "--skip-git-repo-check",
        "--ephemeral",
        "-s",
        "danger-full-access",
        "-m",
        model,
    ]

    def _rate_limited(stderr: str) -> bool:
        low = stderr.lower()
        return "429" in low or "rate limit" in low or "too many requests" in low

    def updater(prompt: str, max_tokens: int, updater_timeout: float) -> tuple[str, str]:
        # Bounded retry with backoff only for transient rate-limit (429) failures on
        # an *uncommitted* proposal/update call. This never re-runs a committed
        # request and never changes an already-accepted result.
        backoff = float(timeout) and 10.0
        for attempt in range(5):
            with tempfile.TemporaryDirectory(prefix="egab-updater-") as td:
                out = Path(td) / "last_message.txt"
                cmd = [binary, "exec", *flags, "-o", str(out), prompt]
                started = time.monotonic()
                try:
                    proc = subprocess.run(
                        cmd,
                        cwd=str(workdir),
                        capture_output=True,
                        text=True,
                        timeout=max(updater_timeout, timeout),
                    )
                except subprocess.TimeoutExpired:
                    return "", f"updater timed out after {max(updater_timeout, timeout):.0f}s"
                elapsed = time.monotonic() - started
                text = ""
                if out.is_file():
                    text = out.read_text(encoding="utf-8", errors="replace").strip()
                stderr = (proc.stderr or "").strip()[-1500:]
                if proc.returncode != 0 and _rate_limited(stderr) and attempt < 4:
                    time.sleep(backoff * (attempt + 1))
                    continue
                if proc.returncode != 0:
                    return "", f"codex updater rc={proc.returncode}: {stderr or text[:500]}"
                if not text:
                    return "", f"codex updater returned empty output (rc=0, {elapsed:.0f}s)"
                return text, None
        return "", "codex updater exceeded 429 retry limit"

    return updater


def main(argv: list[str] | None = None) -> int:
    """CLI smoke test: prompt on argv/stdin, print last message."""
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="glm-flash")
    parser.add_argument("--codex", default=None)
    parser.add_argument("prompt", nargs="*")
    args = parser.parse_args(argv)
    prompt = " ".join(args.prompt)
    if not prompt:
        prompt = sys.stdin.read()
    updater = make_codex_updater(model=args.model, codex_binary=args.codex)
    text, err = updater(prompt, 1200, 120.0)
    if err:
        sys.stderr.write("ERROR: " + err + "\n")
        return 1
    sys.stdout.write(text + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
