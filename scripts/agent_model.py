"""Small, dependency-free model client for the standalone EGAB Agent.

This client makes one OpenAI-compatible chat completion request per call. It
does not retry, expand token limits, read credential files, or execute tools.
"""

from __future__ import annotations

import http.client
import json
import math
import os
import socket
from copy import deepcopy
from dataclasses import dataclass
from typing import Any
from urllib import error, parse, request


class AgentModelError(RuntimeError):
    """A configuration, transport, or response error safe to show in a trace."""


@dataclass(frozen=True)
class ModelReply:
    text: str
    usage: dict[str, Any] | None = None
    model: str | None = None


class _NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # In particular, do not forward an Authorization header to another URL.
        return None


def _positive_timeout(value: float, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise AgentModelError(f"{name} must be a positive number.")
    value = float(value)
    if not math.isfinite(value) or value <= 0:
        raise AgentModelError(f"{name} must be a positive number.")
    return value


class OpenAICompatibleModel:
    """Text messages over an explicitly configured /chat/completions endpoint.

    ``timeout`` is the socket timeout for each request. ``generate(timeout=...)``
    can tighten it to the Agent's remaining time budget. No retry occurs after
    any failure, so one generate call corresponds to at most one HTTP request.
    """

    MAX_RESPONSE_BYTES = 8 * 1024 * 1024

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str | None = None,
        max_tokens: int = 2048,
        temperature: float = 0.2,
        timeout: float = 60.0,
        extra_body: dict[str, Any] | None = None,
    ) -> None:
        if not isinstance(base_url, str) or not base_url.strip():
            raise AgentModelError("Set EGAB_BASE_URL or pass base_url explicitly.")
        try:
            url = parse.urlsplit(base_url.strip())
            valid_url = (
                url.scheme in {"http", "https"}
                and bool(url.hostname)
                and url.username is None
                and url.password is None
                and not url.query
                and not url.fragment
            )
            url.port  # Validate the port without including the URL in errors.
        except ValueError:
            valid_url = False
        if not valid_url:
            raise AgentModelError(
                "base_url must be an HTTP(S) URL without credentials, a query, or a fragment."
            )
        if not isinstance(model, str) or not model.strip():
            raise AgentModelError("Set EGAB_MODEL or pass model explicitly.")
        if api_key is not None and not isinstance(api_key, str):
            raise AgentModelError("api_key must be a string or None.")
        if isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or max_tokens < 1:
            raise AgentModelError("max_tokens must be a positive integer.")
        if (
            isinstance(temperature, bool)
            or not isinstance(temperature, (int, float))
            or not math.isfinite(temperature)
            or temperature < 0
        ):
            raise AgentModelError("temperature must be a finite, nonnegative number.")

        if extra_body is not None:
            if not isinstance(extra_body, dict):
                raise AgentModelError("extra_body must be a JSON object or None.")
            try:
                json.dumps(extra_body, ensure_ascii=False, allow_nan=False)
            except (TypeError, ValueError, OverflowError):
                raise AgentModelError("extra_body must be JSON serializable.") from None

        base_url = base_url.strip().rstrip("/")
        self.base_url = base_url
        self.endpoint = (
            base_url
            if parse.urlsplit(base_url).path.endswith("/chat/completions")
            else base_url + "/chat/completions"
        )
        self.model = model.strip()
        self._api_key = api_key
        self.max_tokens = max_tokens
        self.temperature = float(temperature)
        self.timeout = _positive_timeout(timeout, "timeout")
        self._extra_body = deepcopy(extra_body) if extra_body is not None else {}
        self._opener = request.build_opener(_NoRedirect())

    @classmethod
    def from_env(
        cls,
        *,
        base_url: str | None = None,
        model: str | None = None,
        api_key: str | None = None,
        max_tokens: int = 2048,
        temperature: float = 0.2,
        timeout: float = 60.0,
        extra_body: dict[str, Any] | None = None,
    ) -> OpenAICompatibleModel:
        """Resolve explicit arguments first, then EGAB environment settings.

        Both URL and model are required. A key is optional for local endpoints;
        pass ``api_key=""`` to disable a key inherited from the environment.
        """
        if base_url is None:
            base_url = os.environ.get("EGAB_BASE_URL") or os.environ.get("EGAB_LLM_BASE_URL")
        if model is None:
            model = os.environ.get("EGAB_MODEL") or os.environ.get("EGAB_LLM_MODEL")
        if api_key is None:
            api_key = (
                os.environ.get("EGAB_API_KEY")
                or os.environ.get("EGAB_LLM_API_KEY")
                or os.environ.get("OPENAI_API_KEY")
            )
        return cls(
            base_url=base_url,
            model=model,
            api_key=api_key,
            max_tokens=max_tokens,
            temperature=temperature,
            timeout=timeout,
            extra_body=extra_body,
        )

    def generate(
        self, messages: list[dict[str, Any]], *, timeout: float | None = None
    ) -> ModelReply:
        if not isinstance(messages, list) or not messages:
            raise AgentModelError("messages must be a nonempty list of text messages.")
        for message in messages:
            if (
                not isinstance(message, dict)
                or not isinstance(message.get("role"), str)
                or not message["role"]
                or not isinstance(message.get("content"), str)
            ):
                raise AgentModelError("Each message must have a role and string content.")
        effective_timeout = self.timeout
        if timeout is not None:
            effective_timeout = min(self.timeout, _positive_timeout(timeout, "remaining timeout"))
        try:
            request_payload = {
                **self._extra_body,
                "model": self.model,
                "messages": messages,
                "max_tokens": self.max_tokens,
                "temperature": self.temperature,
                "stream": False,
            }
            body = json.dumps(
                request_payload,
                ensure_ascii=False,
                allow_nan=False,
            ).encode("utf-8")
        except (TypeError, ValueError, OverflowError):
            raise AgentModelError("Messages must be JSON serializable text messages.") from None
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self._api_key:
            headers["Authorization"] = "Bearer " + self._api_key
        try:
            req = request.Request(self.endpoint, data=body, headers=headers, method="POST")
            with self._opener.open(req, timeout=effective_timeout) as response:
                raw = response.read(self.MAX_RESPONSE_BYTES + 1)
        except error.HTTPError as exc:
            status = exc.code
            exc.close()
            raise AgentModelError(f"Model endpoint returned HTTP {status}.") from None
        except (TimeoutError, socket.timeout):
            raise AgentModelError("Model request timed out.") from None
        except error.URLError as exc:
            if isinstance(exc.reason, (TimeoutError, socket.timeout)):
                raise AgentModelError("Model request timed out.") from None
            raise AgentModelError("Could not connect to the model endpoint.") from None
        except (OSError, ValueError, http.client.HTTPException):
            # Transport errors may embed URLs, headers, or response content.
            raise AgentModelError("Model request failed during transport.") from None
        if len(raw) > self.MAX_RESPONSE_BYTES:
            raise AgentModelError("Model response exceeded the size limit.")
        try:
            payload = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
            raise AgentModelError("Model response is not valid JSON.") from None
        try:
            choice = payload["choices"][0]
            if (
                isinstance(choice, dict)
                and choice.get("finish_reason") == "length"
                and choice.get("message", {}).get("content") is None
            ):
                raise AgentModelError(
                    "Model reached max_tokens before emitting final content (reasoning exhausted the budget)."
                )
        except AgentModelError:
            raise
        except (KeyError, IndexError, TypeError, AttributeError):
            pass
        try:
            text = payload["choices"][0]["message"]["content"]
            usage = payload.get("usage")
            model = payload.get("model")
            valid = (
                isinstance(text, str)
                and (usage is None or isinstance(usage, dict))
                and (model is None or isinstance(model, str))
            )
        except (KeyError, IndexError, TypeError, AttributeError):
            valid = False
        if not valid:
            raise AgentModelError("Model response must contain choices[0].message.content as text.")
        return ModelReply(text=text, usage=usage, model=model)
