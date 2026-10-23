"""Resident offline Transformers model over JSONL stdin/stdout.

Requests contain only ``messages``, ``max_tokens``, ``timeout`` and an optional
``json_object`` boolean (false by default). No history survives a request. A
successful response reports text, token usage, model, seconds, status and a
finish_reason: eos, length, json_object, timeout or stop. A timeout may return
partial text with status=timeout. Errors contain status, error_type and a safe
error message, never a native exception string.

JSON object stopping is opt-in. It accepts an opening ```json fence, returns
the first complete object without that fence, and counts all generated tokens.
Generation deadlines are cooperative, checked between decoding steps; callers
can terminate the process for a hard deadline. Model libraries load lazily so
the protocol and parser can be tested without installing Torch/Transformers.
"""
from __future__ import annotations

import argparse
from contextlib import redirect_stdout
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import sys
import time
import traceback
from typing import Any


DEFAULT_CONTEXT_TOKENS = 24_576
MAX_REQUEST_CHARS = 8 * 1024 * 1024
TEXT_ROLES = frozenset({"system", "user", "assistant", "developer"})


class ProtocolError(ValueError):
    """A request error with a message constructed by this module."""


class ContextLimitError(ValueError):
    """A prompt and output reservation that exceed the configured context."""


class RequestTimeoutError(TimeoutError):
    """The deadline expired before generation started."""


class ModelLoadError(RuntimeError):
    """A local configuration or loading failure."""


@dataclass(frozen=True)
class Request:
    messages: list[dict[str, str]]
    max_tokens: int
    timeout: float
    json_object: bool = False


def _reject_constant(_value: str) -> None:
    raise ValueError("Non-finite JSON number.")


def parse_request(line: str) -> Request:
    try:
        value = json.loads(line, parse_constant=_reject_constant)
    except (ValueError, TypeError, RecursionError):
        raise ProtocolError("Request must be a JSON object.") from None
    required = {"messages", "max_tokens", "timeout"}
    if (not isinstance(value, dict) or not required.issubset(value)
            or set(value) - required - {"json_object"}):
        raise ProtocolError("Expected messages, max_tokens, timeout and optional json_object.")
    messages = value["messages"]
    if not isinstance(messages, list) or not messages:
        raise ProtocolError("messages must be a nonempty list of text messages.")
    for message in messages:
        if (not isinstance(message, dict) or set(message) != {"role", "content"}
                or not isinstance(message["role"], str)
                or message["role"] not in TEXT_ROLES
                or not isinstance(message["content"], str)):
            raise ProtocolError("Each message must contain a text role and string content.")
    max_tokens = value["max_tokens"]
    if type(max_tokens) is not int or max_tokens <= 0:
        raise ProtocolError("max_tokens must be a positive integer.")
    timeout = value["timeout"]
    if type(timeout) not in (float, int):
        raise ProtocolError("timeout must be a finite positive number.")
    try:
        timeout = float(timeout)
    except (ValueError, OverflowError):
        raise ProtocolError("timeout must be a finite positive number.") from None
    if not math.isfinite(timeout) or timeout <= 0:
        raise ProtocolError("timeout must be a finite positive number.")
    json_object = value.get("json_object", False)
    if type(json_object) is not bool:
        raise ProtocolError("json_object must be a boolean.")
    return Request([dict(item) for item in messages], max_tokens, timeout, json_object)


def json_object_span(text: str) -> tuple[int, int] | None:
    """Locate a valid leading JSON object, respecting strings and nesting."""
    start = len(text) - len(text.lstrip())
    if text[start:start + 7].lower() == "```json":
        start += 7
        while start < len(text) and text[start].isspace():
            start += 1
    if start >= len(text) or text[start] != "{":
        return None
    stack: list[str] = []
    in_string = escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char in "[{":
            stack.append(char)
        elif char in "]}":
            if not stack or stack.pop() != (
                "[" if char == "]" else "{"
            ):
                return None
            if not stack:
                try:
                    value = json.loads(text[start:index + 1], parse_constant=_reject_constant)
                except (ValueError, RecursionError):
                    return None
                return (start, index + 1) if isinstance(value, dict) else None
    return None


class JsonObjectStoppingCriteria:
    """A Transformers-compatible callable for a single generated sequence."""

    def __init__(self, tokenizer: Any, prompt_tokens: int) -> None:
        self.tokenizer = tokenizer
        self.prompt_tokens = prompt_tokens
        self.completed = False

    def __call__(self, input_ids: Any, _scores: Any, **_kwargs: Any) -> bool:
        text = self.tokenizer.decode(
            input_ids[0][self.prompt_tokens:], skip_special_tokens=True,
            clean_up_tokenization_spaces=False,
        )
        self.completed = json_object_span(text) is not None
        return self.completed


class LocalModelWorker:
    def __init__(
        self, tokenizer: Any, model: Any, torch_module: Any, model_name: str,
        context_tokens: int = DEFAULT_CONTEXT_TOKENS, stopping_criteria_type: Any = list,
    ) -> None:
        if type(context_tokens) is not int or context_tokens <= 0:
            raise ModelLoadError("context_tokens must be a positive integer.")
        self.tokenizer = tokenizer
        self.model = model
        self.torch = torch_module
        self.model_name = model_name
        self.stopping_criteria_type = stopping_criteria_type
        native_limit = getattr(getattr(model, "config", None), "max_position_embeddings", None)
        self.context_tokens = (
            min(context_tokens, native_limit)
            if type(native_limit) is int and native_limit > 0 else context_tokens
        )

    def generate(self, request: Request) -> dict[str, Any]:
        started = time.monotonic()
        encoded = self.tokenizer.apply_chat_template(
            request.messages, tokenize=True, add_generation_prompt=True,
            return_tensors="pt", return_dict=True, truncation=False, padding=False,
        )
        prompt_tokens = int(encoded["input_ids"].shape[-1])
        if prompt_tokens + request.max_tokens > self.context_tokens:
            raise ContextLimitError(
                f"prompt_tokens ({prompt_tokens}) + max_tokens ({request.max_tokens}) "
                f"exceeds context_tokens ({self.context_tokens}); nothing was truncated."
            )
        inputs = {name: tensor.to("cuda:0") for name, tensor in encoded.items()}
        remaining = request.timeout - (time.monotonic() - started)
        if remaining <= 0:
            raise RequestTimeoutError("Request timed out before generation started.")
        criteria = JsonObjectStoppingCriteria(self.tokenizer, prompt_tokens)
        kwargs = {
            "max_new_tokens": request.max_tokens, "max_time": remaining,
            "do_sample": False, "num_beams": 1, "num_return_sequences": 1,
            "repetition_penalty": 1.0, "min_new_tokens": 0, "use_cache": True,
            "return_dict_in_generate": False,
            "pad_token_id": (
                self.tokenizer.pad_token_id
                if self.tokenizer.pad_token_id is not None else self.tokenizer.eos_token_id
            ),
        }
        if request.json_object:
            kwargs["stopping_criteria"] = self.stopping_criteria_type([criteria])
        with self.torch.inference_mode():
            outputs = self.model.generate(**inputs, **kwargs)
        generated = outputs[0][prompt_tokens:]
        completion_tokens = len(generated)
        text = self.tokenizer.decode(
            generated, skip_special_tokens=True, clean_up_tokenization_spaces=False,
        )
        seconds = time.monotonic() - started
        eos_ids = getattr(getattr(self.model, "generation_config", None), "eos_token_id", None)
        if eos_ids is None:
            eos_ids = self.tokenizer.eos_token_id
        if isinstance(eos_ids, int):
            eos_ids = [eos_ids]
        span = json_object_span(text) if request.json_object else None
        status = "ok"
        if seconds >= request.timeout:
            status, finish_reason = "timeout", "timeout"
        elif span is not None:
            text = text[span[0]:span[1]]
            finish_reason = "json_object"
        elif completion_tokens and int(generated[-1]) in (eos_ids or []):
            finish_reason = "eos"
        elif completion_tokens >= request.max_tokens:
            finish_reason = "length"
        else:
            finish_reason = "stop"
        return {
            "text": text,
            "usage": {
                "prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens,
                "total_tokens": prompt_tokens + completion_tokens,
            },
            "model": self.model_name, "seconds": seconds, "status": status,
            "finish_reason": finish_reason,
        }


def _load_dependencies() -> tuple[Any, Any, Any, Any]:
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, StoppingCriteriaList
    return torch, AutoModelForCausalLM, AutoTokenizer, StoppingCriteriaList


def load_worker(model_path: str, model_name: str, context_tokens: int) -> LocalModelWorker:
    if not Path(model_path).is_dir():
        raise ModelLoadError("model_path must be an existing local directory.")
    if not model_name.strip():
        raise ModelLoadError("model_name must be nonempty.")
    if type(context_tokens) is not int or context_tokens <= 0:
        raise ModelLoadError("context_tokens must be a positive integer.")
    # These are additional barriers; neither loader can resolve remote assets.
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    torch, model_factory, tokenizer_factory, criteria_type = _load_dependencies()
    if not torch.cuda.is_available():
        raise ModelLoadError("CUDA device 0 is required.")
    disable_cudnn_sdp = getattr(torch.backends.cuda, "enable_cudnn_sdp", None)
    if disable_cudnn_sdp is not None:
        disable_cudnn_sdp(False)
    tokenizer = tokenizer_factory.from_pretrained(
        model_path, local_files_only=True, trust_remote_code=False,
    )
    model = model_factory.from_pretrained(
        model_path, local_files_only=True, trust_remote_code=False,
        torch_dtype=torch.bfloat16, attn_implementation="sdpa",
    )
    model.to("cuda:0")
    model.eval()
    return LocalModelWorker(tokenizer, model, torch, model_name, context_tokens, criteria_type)


def error_response(error: Exception) -> dict[str, str]:
    if type(error) in {ProtocolError, ContextLimitError, RequestTimeoutError, ModelLoadError}:
        name, message = type(error).__name__, str(error)
    else:
        # Model/tokenizer errors can embed prompts, paths and environment values.
        name, message = "GenerationError", "Local model request failed."
    return {"status": "error", "error_type": name, "error": message}


def log_generation_failure(error: Exception) -> None:
    """Locate unexpected worker failures without logging exception text or input."""
    if type(error) in {ProtocolError, ContextLimitError, RequestTimeoutError, ModelLoadError}:
        return
    # Only code locations are recorded: native exception messages may embed
    # prompts, paths, or environment values. Keep the response protocol stable.
    frames = [{"file": Path(frame.filename).name, "line": frame.lineno,
               "function": frame.name} for frame in traceback.extract_tb(error.__traceback__)]
    print(json.dumps({"event": "generation_failure", "exception_type": type(error).__name__,
                      "frames": frames}), file=sys.stderr, flush=True)


def _write_response(output: Any, response: dict[str, Any]) -> None:
    output.write(json.dumps(response, ensure_ascii=False, allow_nan=False) + "\n")
    output.flush()


def serve(worker: LocalModelWorker, source: Any = None, output: Any = None) -> None:
    source = sys.stdin if source is None else source
    output = sys.stdout if output is None else output
    while True:
        line = source.readline(MAX_REQUEST_CHARS + 1)
        if not line:
            return
        try:
            if len(line) > MAX_REQUEST_CHARS:
                while not line.endswith("\n"):
                    line = source.readline(MAX_REQUEST_CHARS + 1)
                    if not line:
                        break
                raise ProtocolError("Request exceeded the line size limit.")
            with redirect_stdout(sys.stderr):
                response = worker.generate(parse_request(line))
        except Exception as error:
            log_generation_failure(error)
            response = error_response(error)
        _write_response(output, response)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-path", required=True)
    parser.add_argument("--model-name", required=True)
    parser.add_argument("--context-tokens", type=int, default=DEFAULT_CONTEXT_TOKENS)
    args = parser.parse_args(argv)
    protocol_output = sys.stdout
    try:
        with redirect_stdout(sys.stderr):
            print("Loading local model.", file=sys.stderr, flush=True)
            worker = load_worker(args.model_path, args.model_name, args.context_tokens)
            from importlib.metadata import version
            print(json.dumps({"runtime": {"python": sys.version,
                  "packages": {name: version(name) for name in ("torch", "transformers", "tokenizers")},
                  "cuda": worker.torch.version.cuda,
                  "gpu": worker.torch.cuda.get_device_name(0)}}), file=sys.stderr, flush=True)
            print("Local model ready.", file=sys.stderr, flush=True)
            serve(worker, output=protocol_output)
    except (BrokenPipeError, KeyboardInterrupt):
        return 0
    except Exception:
        _write_response(protocol_output, error_response(ModelLoadError("Local model could not be loaded.")))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
