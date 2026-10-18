"""Use a frozen prompt-only Westlake provider with the existing search harness."""

from __future__ import annotations

import argparse
import hashlib
from http.client import HTTPException
from importlib.metadata import version
import json
import os
import socket
import sys
import threading
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts import run_prior_vectorization_autoresearch as harness


class WestlakeProposalProvider:
    def __init__(self, *, base_url, model, max_tokens, temperature, timeout, schema, stream=False,
                 wall_deadline=False):
        if not os.getenv("WESTLAKEHPC_API_KEY"):
            raise ValueError("WESTLAKEHPC_API_KEY is missing")
        parsed = urlsplit(base_url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("API base URL must be a credential-free HTTP(S) URL")
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.timeout = timeout
        self.schema = json.loads(Path(schema).read_text())
        self.stream = stream
        self.wall_deadline = wall_deadline
        self.stream_parser = None
        if stream:
            dependencies = ROOT.parent / ".cache" / "egab-sse-deps"
            if dependencies.is_dir():
                sys.path.insert(0, str(dependencies))
            from sseclient import SSEClient
            self.stream_parser = SSEClient

    def metadata(self):
        metadata = {
            "provider": "westlake_chat_completions",
            "base_url": self.base_url,
            "requested_model": self.model,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "timeout_seconds": self.timeout,
            "key_source": "WESTLAKEHPC_API_KEY environment only; not archived",
            "http_attempts_per_proposal_attempt": 1,
            "content_retries": 0,
            "length_expansion": False,
            "sampling_seed_control": "unavailable",
            "stream": self.stream,
            "sse_parser_version": version("sseclient-py") if self.stream else None,
            "adapter_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "invalid_json_policy": "retain raw response; consume candidate slot as invalid proposal",
            "transport_error_policy": "freeze-controlled harness attempts, then fail-stop",
        }
        if self.wall_deadline:
            metadata["wall_deadline_seconds"] = self.timeout
        return metadata

    def read_body(self, response, round_dir, started, deadline_expired):
        timer = None
        if self.wall_deadline:
            remaining = self.timeout - (time.monotonic() - started)
            if remaining <= 0:
                deadline_expired.set()
                raise TimeoutError("Provider total wall deadline exceeded")
            transport_socket = response.fp.raw._sock

            def expire():
                deadline_expired.set()
                try:
                    transport_socket.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

            timer = threading.Timer(remaining, expire)
            timer.daemon = True
            timer.start()
        try:
            if self.stream:
                return json.dumps(self.read_stream(response, round_dir)).encode()
            return response.read(2_000_001)
        finally:
            if timer is not None:
                timer.cancel()
            if deadline_expired.is_set():
                raise TimeoutError("Provider total wall deadline exceeded")

    def read_stream(self, response, round_dir):
        contents = []
        thoughts = []
        response_id = model = finish_reason = usage = None
        done = False
        with (round_dir / "raw_response.sse").open("wb") as archive:
            def archived_lines():
                size = 0
                for line in response:
                    size += len(line)
                    if size > 64_000_000:
                        raise ValueError("SSE archive exceeds frozen 64MB limit")
                    archive.write(line)
                    archive.flush()
                    yield line
            for event in self.stream_parser(archived_lines()).events():
                if event.data == "[DONE]":
                    done = True
                    break
                chunk = json.loads(event.data)
                response_id = chunk.get("id") or response_id
                model = chunk.get("model") or model
                if chunk.get("usage"):
                    usage = chunk["usage"]
                choices = chunk.get("choices") or []
                if not choices:
                    continue
                choice = choices[0]
                delta = choice.get("delta") or {}
                if delta.get("content"):
                    contents.append(delta["content"])
                if delta.get("reasoning") or delta.get("reasoning_content"):
                    thoughts.append(delta.get("reasoning") or delta["reasoning_content"])
                if choice.get("finish_reason"):
                    finish_reason = choice["finish_reason"]
        if not done or finish_reason is None:
            raise ValueError("SSE closed without both completion and finish markers")
        return {"id": response_id, "model": model, "usage": usage or {},
                "choices": [{"finish_reason": finish_reason,
                             "message": {"content": "".join(contents), "reasoning": "".join(thoughts)}}]}

    def propose(self, prompt, round_dir):
        started = time.monotonic()
        request_payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": "Return exactly one JSON object satisfying this complete schema. "
                 "No Markdown fence or tools.\n" + json.dumps(self.schema, sort_keys=True)},
                {"role": "user", "content": prompt},
            ],
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
        }
        if self.stream:
            request_payload.update(stream=True, stream_options={"include_usage": True})
        raw_bytes = json.dumps(request_payload).encode()
        harness.atomic_write_json(round_dir / "request.json", request_payload)
        record = {
            "base_url": self.base_url, "requested_model": self.model,
            "request_sha256": hashlib.sha256(raw_bytes).hexdigest(),
            "max_tokens": self.max_tokens, "temperature": self.temperature,
            "http_attempts": 1, "response_received": False,
        }
        request = Request(self.base_url + "/chat/completions", data=raw_bytes, headers={
            "Authorization": "Bearer " + os.environ["WESTLAKEHPC_API_KEY"],
            "Content-Type": "application/json",
        })
        error = None
        payload = None
        timed_out = False
        deadline_expired = threading.Event()
        try:
            with urlopen(request, timeout=self.timeout) as response:
                record["http_status"] = response.status
                response_bytes = self.read_body(response, round_dir, started, deadline_expired)
            if len(response_bytes) > 2_000_000:
                raise ValueError("Provider response exceeds frozen archive limit")
            response_text = response_bytes.decode("utf-8")
            harness.atomic_write_text(round_dir / "raw_response.json", response_text)
            body = json.loads(response_text)
            choice = (body.get("choices") or [{}])[0]
            content = (choice.get("message") or {}).get("content") or ""
            record.update(response_received=True, response_id=body.get("id"),
                          response_model=body.get("model"), finish_reason=choice.get("finish_reason"),
                          usage=body.get("usage", {}), raw_response_sha256=hashlib.sha256(response_bytes).hexdigest())
            try:
                payload = json.loads(content)
                record["strict_json_valid"] = isinstance(payload, dict)
                if not isinstance(payload, dict):
                    payload = None
            except (json.JSONDecodeError, TypeError):
                record["strict_json_valid"] = False
        except HTTPError as exc:
            record.update(http_status=exc.code, error_type="HTTPError")
            error = f"Westlake HTTP {exc.code}"
        except (URLError, OSError, HTTPException) as exc:
            timed_out = isinstance(exc, (TimeoutError, socket.timeout)) or isinstance(getattr(exc, "reason", None), (TimeoutError, socket.timeout))
            record["error_type"] = type(exc).__name__
            error = f"Westlake transport failure: {type(exc).__name__}"
        except (ValueError, UnicodeError) as exc:
            record["error_type"] = type(exc).__name__
            error = f"Westlake response envelope failure: {type(exc).__name__}"
        seconds = time.monotonic() - started
        record["wall_seconds"] = seconds
        stream_path = round_dir / "raw_response.sse"
        if stream_path.is_file():
            record["raw_sse_sha256"] = hashlib.sha256(stream_path.read_bytes()).hexdigest()
        if self.wall_deadline:
            record.update(wall_deadline_seconds=self.timeout, wall_deadline_exceeded=deadline_expired.is_set())
        harness.atomic_write_json(round_dir / "provider_record.json", record)
        return harness.ProposalResult(payload=payload, returncode=0 if error is None else 1,
                                      timed_out=timed_out, wall_seconds=round(seconds, 6),
                                      error=error, repaired=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, add_help=False)
    parser.add_argument("--api-base-url", default="http://47.114.62.223/v1")
    parser.add_argument("--api-max-tokens", type=int, default=8192)
    parser.add_argument("--api-temperature", type=float, default=0.6)
    parser.add_argument("--api-timeout", type=int, default=180)
    parser.add_argument("--api-stream", action="store_true")
    parser.add_argument("--api-wall-deadline", action="store_true")
    provider_args, harness_args = parser.parse_known_args(argv)
    args = harness.parse_args(harness_args)
    if not 0 <= provider_args.api_temperature <= 2 or provider_args.api_max_tokens < 1 or provider_args.api_timeout < 1:
        parser.error("Invalid provider temperature, token limit, or timeout")
    provider = WestlakeProposalProvider(base_url=provider_args.api_base_url, model=args.model,
        max_tokens=provider_args.api_max_tokens, temperature=provider_args.api_temperature,
        timeout=provider_args.api_timeout, schema=args.proposal_schema, stream=provider_args.api_stream,
        wall_deadline=provider_args.api_wall_deadline)
    args.proposal_provider_metadata = provider.metadata()
    try:
        harness.run_experiment(args, proposal_provider=provider)
    except (OSError, RuntimeError, ValueError) as exc:
        return harness.fail(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
