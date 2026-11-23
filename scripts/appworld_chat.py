"""Retry a context rejection while keeping the task and latest tool output."""

import json
from urllib.error import HTTPError
from urllib.request import Request


def is_context_error(error):
    return (isinstance(error, dict) and error.get("param") == "input_tokens"
            and "maximum context length" in error.get("message", ""))


def recoverable_inference_error(message):
    if message.startswith("TimeoutError:"):
        return True
    prefix = "RuntimeError: Inference HTTP 400: "
    if message.startswith(prefix):
        try:
            return is_context_error(json.loads(message[len(prefix):])["error"])
        except (ValueError, KeyError, TypeError):
            return False
    return False


def open_chat(request, urlopen, *, prefix_size, timeout, on_trim=None):
    """Drop oldest actor/tool pairs only if the server rejects the token count."""
    payload = None
    while True:
        try:
            return urlopen(request, timeout=timeout)
        except HTTPError as exc:
            with exc:
                body = exc.read().decode(errors="replace")
            error = {}
            if exc.code == 400:
                try:
                    error = json.loads(body)["error"]
                except (ValueError, KeyError, TypeError):
                    pass
            if not is_context_error(error):
                raise RuntimeError(f"Inference HTTP {exc.code}: {body[:700]}") from exc
            if payload is None:
                payload = json.loads(request.data)
            messages = payload["messages"]
            if len(messages) - prefix_size < 4:
                raise RuntimeError(f"Inference HTTP {exc.code}: {body[:700]}") from exc
            del messages[prefix_size:prefix_size + 2]
            headers = {name: value for name, value in request.header_items()
                       if name.lower() != "content-length"}
            request = Request(request.full_url, data=json.dumps(payload).encode(),
                              headers=headers, method=request.get_method())
            if on_trim is not None:
                on_trim()
