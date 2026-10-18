"""One bounded NO_MEMORY OS episode with a separate trusted native worker.

The model has only the disposable container's Bash tool. This is an information
boundary for model requests, not a privilege boundary between the host processes.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import re
import selectors
import signal
import subprocess
import sys
import time

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import appworld_episode as transport_module


SCHEMA = "egab.os_interaction_episode.v2"
PROTOCOL_LIMIT = 8_000_000
PROTOCOL_INPUT_LIMIT = 1_048_576
ORDINARY_TERMINAL = {"completed", "agent_validation_failed", "task_limit_reached"}


class WorkerFailure(Exception):
    pass


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, value):
    with Path(path).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def instruction_digest(text):
    return hashlib.sha256(" ".join(text.split()).encode("utf-8")).hexdigest()


def validate(config):
    fields = {"schema", "task", "worker", "worker_python", "system_prompt", "model", "limits"}
    if not isinstance(config, dict) or set(config) != fields or config["schema"] != SCHEMA:
        raise ValueError("invalid OS episode schema")
    task = config["task"]
    if (not isinstance(task, dict) or set(task) != {"sample_index", "instruction", "instruction_sha256"}
            or not isinstance(task["sample_index"], str) or not task["sample_index"]
            or not isinstance(task["instruction"], str) or not task["instruction"].strip()
            or instruction_digest(task["instruction"]) != task["instruction_sha256"]):
        raise ValueError("invalid public task")
    worker = config["worker"]
    required = {"environment", "source", "data_file", "data_sha256", "prompt_path", "image_id",
                "sample_index", "public_instruction_sha256", "max_round", "command_timeout",
                "task_wall_seconds", "run_id"}
    if (not isinstance(worker, dict) or not required.issubset(worker)
            or set(worker) - required - {"max_output_bytes"}
            or worker["environment"] != "os_interaction"
            or worker["sample_index"] != task["sample_index"]
            or worker["public_instruction_sha256"] != task["instruction_sha256"]
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,90}", worker["run_id"])):
        raise ValueError("invalid worker identity")
    for field in ("source", "data_file", "prompt_path"):
        if not isinstance(worker[field], str) or not Path(worker[field]).is_absolute():
            raise ValueError("worker paths must be absolute")
    if (not re.fullmatch(r"[0-9a-f]{64}", worker["data_sha256"])
            or not re.fullmatch(r"sha256:[0-9a-f]{64}", worker["image_id"])
            or not isinstance(config["worker_python"], str)
            or not Path(config["worker_python"]).is_absolute()
            or not isinstance(config["system_prompt"], str) or not config["system_prompt"].strip()):
        raise ValueError("worker interpreter, image or system prompt invalid")
    limits = config["limits"]
    if (not isinstance(limits, dict) or set(limits) != {
            "max_model_calls", "max_rounds", "max_total_tokens", "wall_seconds"}
            or any(type(value) is not int or value <= 0 for value in limits.values())
            or worker["max_round"] != limits["max_rounds"]
            or worker["task_wall_seconds"] != limits["wall_seconds"]
            or any(type(worker[key]) is not int or worker[key] <= 0 for key in (
                "max_round", "command_timeout", "task_wall_seconds"))
            or type(worker.get("max_output_bytes", 4_000_000)) is not int
            or worker.get("max_output_bytes", 4_000_000) <= 0):
        raise ValueError("invalid or inconsistent episode limits")
    model = config["model"]
    common = {"mode", "name", "wire_api", "reasoning_effort", "max_output_tokens", "timeout_seconds",
              "input_framing_tokens"}
    mode = model.get("mode") if isinstance(model, dict) else None
    expected = common | ({"base_url_env", "api_key_env", "proxy_env"} if mode == "live" else {"responses"})
    if (mode not in {"live", "scripted"} or set(model) != expected
            or not isinstance(model["name"], str) or not model["name"].strip()
            or model["wire_api"] != "responses" or model["reasoning_effort"] != "low"
            or type(model["input_framing_tokens"]) is not int or model["input_framing_tokens"] < 0
            or any(type(model[key]) is not int or model[key] <= 0
                   for key in ("max_output_tokens", "timeout_seconds"))):
        raise ValueError("invalid model contract")
    if mode == "live":
        for key in ("base_url_env", "api_key_env", "proxy_env"):
            if key == "proxy_env" and model[key] is None:
                continue
            if not isinstance(model[key], str) or not re.fullmatch(r"[A-Z][A-Z0-9_]*", model[key]):
                raise ValueError("provider values must be runtime environment references")
    elif (not isinstance(model["responses"], list) or not model["responses"]
          or any(not isinstance(value, str) for value in model["responses"])):
        raise ValueError("scripted mode requires explicit synthetic responses")


def transport_config(config):
    model = deepcopy(config["model"])
    model["temperature"] = 0
    if model["mode"] == "live":
        endpoint = os.environ.get(model.pop("base_url_env"))
        if not endpoint:
            raise ValueError("provider endpoint environment is empty")
        from urllib.parse import urlsplit
        url = urlsplit(endpoint)
        if (url.scheme not in {"https", "http"} or not url.hostname or url.username or url.password
                or url.query or url.fragment or any(ch.isspace() for ch in endpoint)):
            raise ValueError("provider endpoint is invalid")
        model["base_url"] = endpoint
    else:
        # The reused transport's synthetic branch uses Chat Completions envelopes.
        # Live and local HTTP fixture requests retain the actual Responses wire.
        model.pop("wire_api")
        model.pop("reasoning_effort")
    return {"model": model, "limits": deepcopy(config["limits"])}


class OSRecordedTransport(transport_module.RecordedTransport):
    """Use an explicit provider framing reserve while retaining raw usage charges."""

    def stream_response(self, request, folder, timeout):
        terminal, size = None, 0
        self.stream_close_failed = False
        diagnostic = {
            "schema": "egab.os_response_stream_diagnostic.v1", "end_reason": "exception",
            "events_recorded": 0, "output_text_delta_events": 0, "terminal_event_type": None,
            "error_code": None, "http_status_code": None, "exception_kind": None,
        }
        try:
            with self.responses_client.responses.create(**request, timeout=timeout) as stream:
                status = getattr(getattr(stream, "response", None), "status_code", None)
                if type(status) is int and 100 <= status <= 599:
                    diagnostic["http_status_code"] = status
                for event in stream:
                    value = event.model_dump(mode="json")
                    if not isinstance(value, dict) or not isinstance(value.get("type"), str):
                        diagnostic["end_reason"] = "invalid_event"
                        raise transport_module.ProviderFailure("Invalid Responses stream event")
                    size += len(json.dumps(value).encode("utf-8"))
                    if size > 4_000_000:
                        diagnostic["end_reason"] = "event_log_limit"
                        raise transport_module.ProviderFailure("Responses event log size limit reached")
                    transport_module.append(folder / "events.jsonl", value)
                    diagnostic["events_recorded"] += 1
                    if value["type"] == "response.output_text.delta":
                        diagnostic["output_text_delta_events"] += 1
                    if value["type"] == "error":
                        diagnostic["end_reason"] = "error_event"
                        code = value.get("code")
                        diagnostic["error_code"] = (code if code in (
                            "upstream_stream_read_error", "server_error", "rate_limit_exceeded",
                            "invalid_prompt", None) else "other")
                        raise transport_module.ProviderFailure("Responses stream emitted an error event")
                    if value["type"] in {"response.completed", "response.incomplete", "response.failed"}:
                        diagnostic["terminal_event_type"] = value["type"]
                        if not isinstance(value.get("response"), dict):
                            diagnostic["end_reason"] = "invalid_event"
                            raise transport_module.ProviderFailure("Invalid Responses terminal payload")
                        self.terminal_event_type = value["type"]
                        terminal = value["response"]
                        diagnostic["end_reason"] = "terminal_event"
                        break
                    if transport_module.clock() - self.started >= self.config["limits"]["wall_seconds"]:
                        diagnostic["end_reason"] = "wall_limit"
                        raise transport_module.BudgetExhausted("wall limit reached during Responses stream")
            if terminal is None:
                diagnostic["end_reason"] = "missing_terminal"
                raise transport_module.ProviderFailure("Responses stream ended without a terminal event")
        except Exception as error:
            name = type(error).__name__
            diagnostic["exception_kind"] = (
                "timeout" if name in {"APITimeoutError", "ReadTimeout", "ConnectTimeout", "WriteTimeout", "PoolTimeout"}
                else "connection" if name in {"APIConnectionError", "ConnectError", "ReadError", "RemoteProtocolError"}
                else "provider" if name in {"APIError", "APIStatusError", "RateLimitError", "AuthenticationError",
                                           "BadRequestError", "InternalServerError", "PermissionDeniedError"}
                else "local_stop" if isinstance(error, (transport_module.ProviderFailure, transport_module.BudgetExhausted))
                else "other")
            status = getattr(error, "status_code", None)
            if type(status) is int and 400 <= status <= 599:
                diagnostic["http_status_code"] = status
            if terminal is None:
                raise
            # Account for the received terminal before rejecting a failed close.
            self.stream_close_failed = True
            diagnostic["end_reason"] = "terminal_close_error"
        finally:
            write(folder / "stream-diagnostic.json", diagnostic)
        return terminal

    def __call__(self, *, messages, **native_arguments):
        del native_arguments
        limits, model = self.config["limits"], self.config["model"]
        if (self.calls >= limits["max_model_calls"]
                or transport_module.clock() - self.started >= limits["wall_seconds"]):
            raise transport_module.BudgetExhausted("model call or wall limit reached")
        allowance = transport_module.input_bound(messages) + model["input_framing_tokens"]
        output_limit = min(model["max_output_tokens"], limits["max_total_tokens"] - self.tokens - allowance)
        if output_limit <= 0:
            raise transport_module.BudgetExhausted("insufficient remaining token allowance")
        responses_wire = model.get("wire_api") == "responses"
        request = ({"model": model["name"], "input": deepcopy(messages),
                    "reasoning": {"effort": model["reasoning_effort"]},
                    "max_output_tokens": output_limit, "stream": True, "store": False}
                   if responses_wire else {"model": model["name"], "messages": deepcopy(messages),
                                           "temperature": 0, "max_tokens": output_limit})
        self.calls += 1
        folder = self.out / "calls" / str(self.calls).zfill(3)
        folder.mkdir(parents=True)
        write(folder / "request.json", request)
        write(folder / "reservation.json", {
            "public_input_byte_allowance": transport_module.input_bound(messages),
            "provider_input_framing_tokens": model["input_framing_tokens"],
            "reserved_input_tokens": allowance, "reserved_output_tokens": output_limit,
            "previous_provider_total_tokens": self.tokens,
        })
        began = transport_module.clock()
        self.terminal_event_type = None
        self.stream_close_failed = False
        try:
            if model["mode"] == "scripted":
                if self.calls > len(model["responses"]):
                    raise transport_module.ProviderFailure("scripted responses exhausted")
                response = {"model": model["name"], "choices": [{"message": {
                    "role": "assistant", "content": model["responses"][self.calls - 1]},
                    "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}
            else:
                timeout = min(model["timeout_seconds"], limits["wall_seconds"]
                              - (transport_module.clock() - self.started))
                response = self.stream_response(request, folder, max(0.001, timeout))
            write(folder / "response.json", response)
            if isinstance(response.get("model"), str):
                self.response_models.add(response["model"])
            usage = transport_module.usage_from_response(response)
            self.usages.append(usage)
            self.tokens += usage["total_tokens"]
            if (usage["input_tokens"] > allowance or usage["output_tokens"] > output_limit
                    or self.tokens > limits["max_total_tokens"]):
                self.token_allowance_exceeded = True
                raise transport_module.BudgetExhausted("provider usage exceeded the reserved allowance")
            if self.stream_close_failed:
                raise transport_module.ProviderFailure("Responses stream close failed after a terminal event")
            if response.get("model") != model["name"]:
                raise transport_module.ProviderFailure("response model differs from frozen requested model")
            if responses_wire:
                if (response.get("status") != "completed"
                        or self.terminal_event_type != "response.completed"):
                    raise transport_module.ProviderFailure("Responses stream did not complete")
                content = "".join(part.get("text", "") for item in response.get("output", [])
                                  if item.get("type") == "message" for part in item.get("content", [])
                                  if part.get("type") == "output_text")
                response = {"model": response.get("model"), "choices": [{"message": {
                    "role": "assistant", "content": content}}], "usage": {
                    "prompt_tokens": usage["input_tokens"], "completion_tokens": usage["output_tokens"],
                    "total_tokens": usage["total_tokens"]}}
            choices = response.get("choices")
            if (not isinstance(choices, list) or not choices
                    or not isinstance(choices[0].get("message", {}).get("content"), str)
                    or not choices[0]["message"]["content"].strip()):
                raise transport_module.ProviderFailure("provider returned no assistant text")
            if transport_module.clock() - self.started >= limits["wall_seconds"]:
                raise transport_module.BudgetExhausted("wall limit reached after provider response")
            return response
        except (transport_module.BudgetExhausted, transport_module.ProviderFailure,
                transport_module.UsageUnavailable) as error:
            write(folder / "error.json", {"error_type": type(error).__name__})
            raise
        except Exception as error:
            write(folder / "error.json", {"error_type": type(error).__name__})
            raise transport_module.ProviderFailure(type(error).__name__) from None
        finally:
            write(folder / "timing.json", {"seconds": transport_module.clock() - began,
                                           "clock": "clock_gettime(CLOCK_MONOTONIC)"})


def public_messages(value):
    if not isinstance(value, list) or not value:
        raise WorkerFailure("worker omitted public history")
    result = []
    for item in value:
        if (not isinstance(item, dict) or set(item) != {"role", "content"}
                or item["role"] not in {"user", "assistant"}
                or not isinstance(item["content"], str)
                or (result and result[-1]["role"] == item["role"])):
            raise WorkerFailure("invalid public history")
        result.append(deepcopy(item))
    return result


def cleanup_containers(run_id):
    """Remove only this episode's labeled containers, including after worker death."""
    result = {"run_id": run_id, "found_ids": [], "remaining_ids": [], "ok": False}
    args = ["docker", "container", "ls", "--all", "--quiet", "--no-trunc", "--filter",
            "label=egab.os_worker.run=" + run_id]
    try:
        found = subprocess.run(args, capture_output=True, text=True, timeout=15)
        if found.returncode != 0:
            result["error_type"] = "DockerListingFailed"
            return result
        identifiers = found.stdout.split()
        if any(not re.fullmatch(r"[0-9a-f]{64}", identifier) for identifier in identifiers):
            raise WorkerFailure("invalid labeled container identity")
        result["found_ids"] = identifiers
        result["removals"] = []
        for identifier in identifiers:
            removal = subprocess.run(["docker", "container", "rm", "--force", identifier],
                                     capture_output=True, text=True, timeout=15)
            result["removals"].append({"id": identifier, "exit_code": removal.returncode})
        remaining = subprocess.run(args, capture_output=True, text=True, timeout=15)
        result["remaining_ids"] = remaining.stdout.split()
        result["ok"] = remaining.returncode == 0 and not result["remaining_ids"]
    except Exception as exc:
        result["error_type"] = type(exc).__name__
    return result


class WorkerClient:
    def __init__(self, config, out):
        trusted = Path(out) / "trusted"
        trusted.mkdir()
        write(trusted / "worker-config.json", config["worker"])
        self.stderr = (trusted / "worker-stderr.log").open("xb")
        child_env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C.UTF-8",
                     "PYTHONUNBUFFERED": "1", "PYTHONDONTWRITEBYTECODE": "1"}
        write(trusted / "worker-environment.json", {"names": sorted(child_env),
                                                   "provider_credentials_forwarded": False})
        self.process = subprocess.Popen(
            [config["worker_python"], str(Path(__file__).with_name("os_interaction_worker.py")),
             "--config", str(trusted / "worker-config.json"), "--out", str(trusted / "runtime")],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.stderr,
            env=child_env, start_new_session=True)
        os.set_blocking(self.process.stdin.fileno(), False)
        self.selector = selectors.DefaultSelector()
        self.selector.register(self.process.stdout, selectors.EVENT_READ)
        self.buffer = b""

    def receive(self, timeout):
        deadline = time.monotonic() + max(0.001, timeout)
        while b"\n" not in self.buffer:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not self.selector.select(remaining):
                raise WorkerFailure("worker response deadline reached")
            chunk = os.read(self.process.stdout.fileno(), 65536)
            if not chunk:
                raise WorkerFailure("worker closed protocol stream")
            self.buffer += chunk
            if len(self.buffer) > PROTOCOL_LIMIT:
                raise WorkerFailure("worker protocol size limit reached")
        line, self.buffer = self.buffer.split(b"\n", 1)
        try:
            value = json.loads(line)
        except (ValueError, UnicodeDecodeError):
            raise WorkerFailure("worker protocol is not JSON") from None
        if not isinstance(value, dict):
            raise WorkerFailure("worker protocol is not an object")
        return value

    def exchange(self, message, timeout):
        encoded = (json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8")
        if len(encoded) > PROTOCOL_INPUT_LIMIT:
            raise WorkerFailure("worker input size limit reached")
        deadline = time.monotonic() + max(0.001, timeout)
        writable = selectors.DefaultSelector()
        try:
            writable.register(self.process.stdin, selectors.EVENT_WRITE)
            pending = memoryview(encoded)
            while pending:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not writable.select(remaining):
                    raise WorkerFailure("worker input deadline reached")
                try:
                    count = os.write(self.process.stdin.fileno(), pending)
                except BlockingIOError:
                    continue
                if count == 0:
                    raise WorkerFailure("worker input closed")
                pending = pending[count:]
        except (BrokenPipeError, OSError):
            raise WorkerFailure("worker input closed") from None
        finally:
            writable.close()
        return self.receive(max(0.001, deadline - time.monotonic()))

    def close(self):
        if self.process.poll() is None:
            try:
                self.process.stdin.write(b'{"op":"abort"}\n')
                self.process.stdin.flush()
                self.process.wait(timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    os.killpg(self.process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                self.process.wait(timeout=10)
        self.selector.close()
        self.process.stdin.close()
        self.process.stdout.close()
        self.stderr.close()
        return self.process.returncode


def run_episode(config, out, *, worker_factory=WorkerClient,
                transport_factory=OSRecordedTransport,
                cleanup_factory=cleanup_containers):
    validate(config)
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=False)
    write(out / "config.json", config)
    started = transport_module.clock()
    worker = transport = None
    history = []
    summary = {"schema": "egab.os_interaction_episode_result.v1",
               "sample_index": config["task"]["sample_index"], "arm": "NO_MEMORY",
               "status": "infrastructure_failure", "stop_batch": True,
               "outcome": "unknown", "native_status": None, "actions_submitted": 0,
               "model_requests": 0, "grade_calls": 0, "error_type": None,
               "input_framing_tokens": config["model"]["input_framing_tokens"],
               "usage_is_synthetic": config["model"]["mode"] == "scripted"}
    try:
        runtime = transport_config(config)
        # Resolve/validate transport before opening any real task container.
        transport = transport_factory(runtime, out, started)
        worker = worker_factory(config, out)
        ready = worker.receive(min(config["worker"]["command_timeout"] + 20,
                                   config["limits"]["wall_seconds"]))
        if ready.get("kind") != "ready" or ready.get("status") != "running":
            raise WorkerFailure("worker initialization failed")
        history = public_messages(ready.get("messages"))
        if len(history) != 3 or history[-1] != {"role": "user", "content": config["task"]["instruction"]}:
            raise WorkerFailure("native reset history differs from public task")
        write(out / "initial-messages.json", history)
        budget_stop = False
        while ready["status"] == "running":
            remaining = config["limits"]["wall_seconds"] - (transport_module.clock() - started)
            if (summary["actions_submitted"] >= config["limits"]["max_rounds"]
                    or transport.calls >= config["limits"]["max_model_calls"] or remaining <= 0):
                budget_stop = True
            if not budget_stop:
                try:
                    response = transport(messages=[{"role": "system", "content": config["system_prompt"]}] + history)
                except transport_module.BudgetExhausted:
                    if len(transport.usages) != transport.calls or transport.token_allowance_exceeded:
                        raise
                    budget_stop = True
            if budget_stop:
                ready = worker.exchange({"op": "limit"}, timeout=10)
                break
            if response.get("model") != config["model"]["name"]:
                raise WorkerFailure("response model differs from frozen requested model")
            text = response["choices"][0]["message"]["content"]
            previous = deepcopy(history)
            summary["actions_submitted"] += 1
            ready = worker.exchange({"op": "act", "text": text}, timeout=max(0.001, min(
                config["worker"]["command_timeout"] + 20,
                config["limits"]["wall_seconds"] - (transport_module.clock() - started))))
            if ready.get("kind") != "observation":
                raise WorkerFailure("worker action failed")
            history = public_messages(ready.get("messages"))
            expected = previous + [{"role": "assistant", "content": text}]
            if history[:len(expected)] != expected or len(history) not in {len(expected), len(expected) + 1}:
                raise WorkerFailure("worker modified existing public history")
            write(out / ("step-" + str(summary["actions_submitted"]).zfill(3) + ".json"), ready)
        summary["native_status"] = ready.get("status")
        if ready.get("status") not in ORDINARY_TERMINAL:
            raise WorkerFailure("worker did not reach a gradable task terminal")
        before_grade = deepcopy(history)
        summary["grade_calls"] = 1
        grade = worker.exchange({"op": "grade"}, timeout=75)
        grade_fields = {"kind", "outcome", "status", "rounds", "resource_limit", "worker_limits", "cleanup"}
        if (grade.get("kind") != "grade" or set(grade) - grade_fields
                or grade.get("outcome") not in {"correct", "incorrect", "unknown"}
                or not grade.get("cleanup", {}).get("ok") or history != before_grade):
            raise WorkerFailure("invalid grade aggregate or cleanup")
        write(out / "grade.json", grade)
        summary["outcome"] = grade["outcome"]
        if grade["outcome"] == "unknown":
            raise WorkerFailure("terminal scoring outcome is unknown")
        summary.update(status="budget_exhausted" if budget_stop else "completed", stop_batch=False)
    except Exception as exc:
        summary["error_type"] = type(exc).__name__
        # Keep exception details out of public logs, including provider SDK errors.
    finally:
        if worker is not None:
            try:
                summary["worker_exit_code"] = worker.close()
                if summary["worker_exit_code"] != 0:
                    summary.update(status="infrastructure_failure", stop_batch=True)
            except Exception as exc:
                summary["worker_close_error_type"] = type(exc).__name__
                summary.update(status="infrastructure_failure", stop_batch=True)
        cleanup = cleanup_factory(config["worker"]["run_id"])
        write(out / "parent-cleanup.json", cleanup)
        if not cleanup.get("ok"):
            summary.update(status="infrastructure_failure", stop_batch=True)
        if transport is not None:
            summary["model_requests"] = transport.calls
            complete = len(transport.usages) == transport.calls
            summary["usage_complete"] = complete
            summary["usage"] = {key: sum(item[key] for item in transport.usages) if complete else None
                                for key in ("input_tokens", "output_tokens", "total_tokens")}
            summary["known_partial_usage"] = {key: sum(item[key] for item in transport.usages)
                                              for key in ("input_tokens", "output_tokens", "total_tokens")}
            summary["response_models"] = sorted(transport.response_models)
            summary["token_allowance_exceeded"] = transport.token_allowance_exceeded
            if not complete or transport.token_allowance_exceeded:
                summary.update(status="infrastructure_failure", stop_batch=True)
            try:
                transport.close()
            except Exception as exc:
                summary["transport_close_error_type"] = type(exc).__name__
                summary.update(status="infrastructure_failure", stop_batch=True)
        else:
            summary["usage_complete"] = True
            summary["usage"] = dict(input_tokens=0, output_tokens=0, total_tokens=0)
            summary["known_partial_usage"] = deepcopy(summary["usage"])
        summary["wall_seconds"] = transport_module.clock() - started
        summary["price_usd"] = None
        write(out / "public-history.json", history)
        write(out / "episode.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    summary = run_episode(read(args.config), args.out)
    print(json.dumps(summary, allow_nan=False))
    return 1 if summary["stop_batch"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
