#!/usr/bin/env python3
"""Shared LLM client for EGAB benchmark drivers (WestlakeHPC / glm-flash).

Uses a plain OpenAI-compatible chat-completions call so code-generation
benchmarks get a pure completion channel: no shell, no file tools, and
therefore no way for the agent to read the hidden tests or the dataset.

All calls in one process are serialized with a file lock because the shared
WestlakeHPC account serves roughly one concurrent request (extra concurrency
returns 429). The lock is shared across processes via ``EGAB_LLM_LOCK``.
"""

from __future__ import annotations

import fcntl
import json
from contextlib import contextmanager
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_BASE_URL = os.environ.get("EGAB_LLM_BASE_URL", "https://hpc-api.westlake.edu.cn/v1")
DEFAULT_MODEL = os.environ.get("EGAB_LLM_MODEL", "glm-flash")
LOCK_PATH = Path(os.environ.get("EGAB_LLM_LOCK", "/tmp/egab_llm.lock"))
# The WestlakeHPC account serves a handful of requests at once; 16 concurrent
# probes gave 10x200/6x429, 6 gave 6x200. Six slots plus backoff is safe.
SLOTS = max(1, int(os.environ.get("EGAB_LLM_SLOTS", "4")))


def _api_key() -> str:
    key = (
        os.environ.get("EGAB_LLM_API_KEY")
        or os.environ.get("WESTLAKEHPC_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
    )
    if key:
        return key
    auth = Path(os.environ.get("CODEX_HOME", "/run/determined/workdir/home/.codex")) / "auth.json"
    try:
        return json.loads(auth.read_text())["OPENAI_API_KEY"]
    except Exception as exc:  # pragma: no cover - configuration error path
        raise RuntimeError(f"no API key available (env EGAB_LLM_API_KEY / {auth}): {exc}")


class LLMError(RuntimeError):
    def __init__(self, message: str, calls: list[dict] | None = None):
        super().__init__(message)
        self.calls = calls or []


def _post(payload: dict, timeout: int) -> dict:
    request = urllib.request.Request(
        f"{DEFAULT_BASE_URL}/chat/completions",
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": f"Bearer {_api_key()}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode())


def chat(
    messages: list[dict],
    *,
    model: str = DEFAULT_MODEL,
    max_tokens: int = 4096,
    temperature: float = 0.6,
    timeout: int | None = None,
    retries: int | None = None,
    expand_on_length: bool = True,
    allow_expand: bool = True,
    max_tokens_cap: int = 32768,
    extra_body: dict | None = None,
) -> dict:
    """Return {"text", "reasoning", "prompt_tokens", "completion_tokens", "elapsed_s"}."""
    timeout = int(os.environ.get("EGAB_LLM_TIMEOUT", "240")) if timeout is None else timeout
    retries = int(os.environ.get("EGAB_LLM_RETRIES", "5")) if retries is None else retries
    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    if extra_body:
        payload.update(extra_body)
    last = ""
    calls: list[dict] = []
    LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    started = time.time()
    with _slot():
        for attempt in range(retries):
            call_started = time.time()
            try:
                body = _post(payload, timeout)
                choice = (body.get("choices") or [{}])[0]
                message = choice.get("message") or {}
                text = message.get("content") or ""
                reasoning = message.get("reasoning") or message.get("reasoning_content") or ""
                usage = body.get("usage") or {}
                calls.append({
                    "status": "response", "max_tokens": payload["max_tokens"],
                    "finish_reason": choice.get("finish_reason"),
                    "prompt_tokens": int(usage.get("prompt_tokens") or 0),
                    "completion_tokens": int(usage.get("completion_tokens") or 0),
                    "usage_available": bool(usage),
                    "usage": usage,
                    "elapsed_s": round(time.time() - call_started, 3),
                    "response_id": body.get("id"), "response_model": body.get("model"),
                })
                if expand_on_length and not text and choice.get("finish_reason") == "length":
                    last = "completion hit the token ceiling before emitting content"
                    if not allow_expand:
                        break
                    payload["max_tokens"] = min(int(payload["max_tokens"]) * 2, max_tokens_cap)
                    continue
                return {
                    "text": text,
                    "reasoning": reasoning,
                    "prompt_tokens": sum(c.get("prompt_tokens", 0) for c in calls),
                    "completion_tokens": sum(c.get("completion_tokens", 0) for c in calls),
                    "elapsed_s": round(time.time() - started, 1),
                    "finish_reason": choice.get("finish_reason"),
                    "calls": calls,
                }
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode(errors="replace")[:300]
                last = f"HTTP {exc.code}: {detail}"
                calls.append({"status": "http_error", "http_status": exc.code,
                              "max_tokens": payload["max_tokens"], "usage_available": False,
                              "elapsed_s": round(time.time() - call_started, 3)})
                if exc.code in (429, 500, 502, 503, 504):
                    time.sleep(min(10 * (attempt + 1), 60))
                    continue
                raise LLMError(last, calls) from exc
            except Exception as exc:  # timeout, connection reset, bad JSON
                last = f"{type(exc).__name__}: {exc}"
                calls.append({"status": "transport_error", "error_type": type(exc).__name__,
                              "max_tokens": payload["max_tokens"], "usage_available": False,
                              "elapsed_s": round(time.time() - call_started, 3)})
                time.sleep(min(10 * (attempt + 1), 60))
        raise LLMError(f"gave up after {retries} attempts: {last}", calls)


@contextmanager
def _slot():
    """Hold one of ``SLOTS`` cross-process slots for the duration of a call."""
    handles = []
    try:
        for index in range(SLOTS):
            path = LOCK_PATH.with_name(f"{LOCK_PATH.name}.{index}")
            handle = path.open("w")
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                handle.close()
                continue
            handles.append(handle)
            yield
            return
        # every slot is busy: wait for the first one
        handle = LOCK_PATH.with_name(f"{LOCK_PATH.name}.0").open("w")
        handles.append(handle)
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield
    finally:
        for handle in handles:
            try:
                fcntl.flock(handle, fcntl.LOCK_UN)
            finally:
                handle.close()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("prompt")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    args = parser.parse_args()
    print(chat([{"role": "user", "content": args.prompt}], model=args.model, max_tokens=2048))
