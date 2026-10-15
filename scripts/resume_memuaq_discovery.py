#!/usr/bin/env python3
"""Run the frozen discovery with bounded Wikipedia retries and inspected replay."""

import argparse
import importlib.util
import json
from pathlib import Path
import sys
import time

import requests


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["build", "evaluate", "analyze"])
    parser.add_argument("--recover", help="Inspected recovery metadata under runtime-incidents")
    args = parser.parse_args()
    path = Path(__file__).with_name("run_memuaq_discovery.py")
    spec = importlib.util.spec_from_file_location("frozen_memuaq_discovery", path)
    run = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(run)
    from memuaq.llm import ChatResponse

    recovery = None
    if args.recover:
        recovery = json.loads((run.OUT / "runtime-incidents" / args.recover).read_text())
        target = run.OUT / recovery["episode"]
        source = run.OUT / recovery["archive"]
        if (target / "started.json").exists() and not (target / "completed.json").exists():
            raise RuntimeError("Recovery target already started; inspect this attempt first")
    wiki_index = 0
    replayed_calls = 0
    original_chat = run.RecordedClient.chat
    original_get = run.WikiTransport.get

    def replay_chat(client, messages, **kwargs):
        nonlocal replayed_calls
        if recovery and client.output == target:
            call = source / f"call-{client.index + 1:03d}"
            if client.index < recovery["replay_model_calls"]:
                record = json.loads((call / "record.json").read_text())
                expected = json.loads((call / "request.json").read_text())
                actual = {"model": client.profile.model, "messages": list(messages),
                          "temperature": client.profile.temperature,
                          "max_tokens": client.profile.max_tokens, **kwargs}
                if record["status"] != "delivered" or expected != actual:
                    raise RuntimeError("Saved model request differs; replay stopped")
                raw = json.loads((call / "response.json").read_text())
                choice = raw["choices"][0]
                if choice["finish_reason"] != "stop" or choice["message"].get("tool_calls"):
                    raise RuntimeError("Unsupported saved model response")
                client.index += 1
                replayed_calls += 1
                run.write(target / f"replay-model-{client.index:03d}.json", {
                    "source": str(call), "request_sha256": run.digest(call / "request.json"),
                    "response_sha256": run.digest(call / "response.json"),
                    "request_exactly_matched": True, "new_model_call": False})
                return ChatResponse(content=choice["message"]["content"],
                                    usage=raw.get("usage"), finish_reason=choice["finish_reason"])
        return original_chat(client, messages, **kwargs)

    def resilient_get(url, **kwargs):
        nonlocal wiki_index
        if recovery and run.CURRENT.get() == target:
            wiki_index += 1
            saved = source / "wikipedia" / f"request-{wiki_index:03d}.json"
            if wiki_index <= recovery["replay_wikipedia_responses"] + 1:
                previous = json.loads(saved.read_text())
                if previous["url"] != url or previous["params"] != kwargs.get("params"):
                    raise RuntimeError("Saved Wikipedia request differs; replay stopped")
                if previous.get("http_status") == 200:
                    run.write(target / f"replay-wikipedia-{wiki_index:03d}.json", {
                        "source": str(saved), "sha256": run.digest(saved),
                        "request_exactly_matched": True, "new_http_request": False})
                    response = requests.Response()
                    response.status_code = 200
                    response._content = previous["response_text"].encode("utf-8")
                    response.encoding = "utf-8"
                    response.url = url
                    return response
                if previous.get("error_type") not in {"SSLError", "ConnectionError", "Timeout", "ReadTimeout"}:
                    raise RuntimeError("Saved failure is not an inspected transport error")
                if replayed_calls != recovery["replay_model_calls"] or wiki_index - 1 != recovery["replay_wikipedia_responses"]:
                    raise RuntimeError("Replay did not reach the inspected failure boundary")
                run.write(target / "replay-boundary.json", {
                    "model_calls_replayed": replayed_calls,
                    "wikipedia_responses_replayed": wiki_index - 1,
                    "all_requests_exactly_matched": True,
                    "resume_at": str(saved)})
        for attempt in range(3):
            try:
                return original_get(url, **kwargs)
            except (requests.ConnectionError, requests.Timeout) as exc:
                output = run.CURRENT.get()
                if output:
                    folder = output / "transport-retries"
                    folder.mkdir(exist_ok=True)
                    run.write(folder / f"retry-{len(list(folder.glob('retry-*.json'))) + 1:03d}.json", {
                        "url": url, "params": kwargs.get("params"), "attempt": attempt + 1,
                        "maximum_attempts": 3, "error_type": type(exc).__name__,
                        "exhausted": attempt == 2})
                if attempt == 2:
                    raise
                time.sleep(attempt + 1)

    run.RecordedClient.chat = replay_chat
    run.WikiTransport.get = staticmethod(resilient_get)
    amendment = {"launcher": str(Path(__file__).resolve()),
                 "sha256": run.digest(Path(__file__)),
                 "wikipedia_transport_attempts": 3, "backoff_seconds": [1, 2],
                 "retry_scope": "ConnectionError/SSLError/Timeout only; same URL and parameters",
                 "model_sdk_retries": 0,
                 "recovery": "Exact saved requests/responses replayed with per-call hash references"}
    amendment_path = run.OUT / "runtime-incidents/transport-amendment.json"
    if amendment_path.exists() and json.loads(amendment_path.read_text()) != amendment:
        raise RuntimeError("Recovery launcher changed after freezing")
    run.write(amendment_path, amendment)
    sys.argv = [str(path), args.stage]
    run.main()


if __name__ == "__main__":
    main()
