"""Provider checks with mocked transport; no external model requests."""

import io
from http.client import RemoteDisconnected
import json
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError

from run_vectorization_westlake import ROOT, WestlakeProposalProvider


class WestlakeProviderTest(unittest.TestCase):
    def provider(self):
        return WestlakeProposalProvider(base_url="http://47.114.62.223/v1", model="deepseek-flash",
            max_tokens=8192, temperature=0.6, timeout=180,
            schema=ROOT / "schemas" / "vectorization_autoresearch_proposal.schema.json")

    def response(self, content, reason="stop"):
        stream = io.BytesIO(json.dumps({"id": "test-response", "model": "returned-model",
            "choices": [{"message": {"content": content}, "finish_reason": reason}],
            "usage": {"prompt_tokens": 3, "completion_tokens": 5}}).encode())
        stream.status = 200
        return stream

    @patch.dict("os.environ", {"WESTLAKEHPC_API_KEY": "test-placeholder"})
    def test_raw_response_and_usage_are_archived_without_credentials(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch("run_vectorization_westlake.urlopen", return_value=self.response('{"solution_py": "example"}')) as send:
                result = self.provider().propose("public-prompt", root)
            send.assert_called_once()
            self.assertIsNone(result.error)
            self.assertEqual(result.payload["solution_py"], "example")
            record = json.loads((root / "provider_record.json").read_text())
            self.assertEqual(record["response_model"], "returned-model")
            self.assertEqual(record["usage"]["completion_tokens"], 5)
            for path in root.iterdir():
                self.assertNotIn("test-placeholder", path.read_text())

    @patch.dict("os.environ", {"WESTLAKEHPC_API_KEY": "test-placeholder"})
    def test_invalid_json_and_empty_length_response_consume_a_slot_without_retry(self):
        for content, reason in (("```json\n{}\n```", "stop"), ("", "length")):
            with self.subTest(reason=reason), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                with patch("run_vectorization_westlake.urlopen", return_value=self.response(content, reason)) as send:
                    result = self.provider().propose("public-prompt", root)
                send.assert_called_once()
                self.assertIsNone(result.payload)
                self.assertIsNone(result.error)
                self.assertEqual(result.returncode, 0)
                self.assertFalse(result.repaired)
                record = json.loads((root / "provider_record.json").read_text())
                self.assertTrue(record["response_received"])
                self.assertFalse(record["strict_json_valid"])
                self.assertEqual(record["finish_reason"], reason)

    @patch.dict("os.environ", {"WESTLAKEHPC_API_KEY": "test-placeholder"})
    def test_authentication_failure_is_transport_failure_without_internal_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch("run_vectorization_westlake.urlopen", side_effect=HTTPError("test", 401, "invalid", {}, None)) as send:
                result = self.provider().propose("public-prompt", root)
            send.assert_called_once()
            self.assertEqual(result.error, "Westlake HTTP 401")
            self.assertEqual(result.returncode, 1)
            record = json.loads((root / "provider_record.json").read_text())
            self.assertFalse(record["response_received"])
            self.assertEqual(record["http_status"], 401)

    @patch.dict("os.environ", {"WESTLAKEHPC_API_KEY": "test-placeholder"})
    def test_remote_disconnect_is_archived_and_stops_without_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch("run_vectorization_westlake.urlopen", side_effect=RemoteDisconnected("closed")) as send:
                result = self.provider().propose("public-prompt", root)
            send.assert_called_once()
            self.assertEqual(result.returncode, 1)
            self.assertIsNone(result.payload)
            record = json.loads((root / "provider_record.json").read_text())
            self.assertEqual(record["error_type"], "RemoteDisconnected")
            self.assertFalse(record["response_received"])

    @patch.dict("os.environ", {"WESTLAKEHPC_API_KEY": "test-placeholder"})
    def test_stream_reconstruction_retains_usage_and_requires_done(self):
        for complete in (True, False):
            with self.subTest(complete=complete), tempfile.TemporaryDirectory() as tmp:
                provider = WestlakeProposalProvider(base_url="http://47.114.62.223/v1", model="deepseek-flash",
                    max_tokens=32768, temperature=0.6, timeout=480, stream=True,
                    schema=ROOT / "schemas" / "vectorization_autoresearch_proposal.schema.json")
                chunks = [
                    {"id": "stream-test", "model": "returned-model", "choices": [
                        {"delta": {"reasoning_content": "brief reasoning"}, "finish_reason": None}]},
                    {"choices": [{"delta": {"content": '{"solution_py":'}, "finish_reason": None}]},
                    {"choices": [{"delta": {"content": '"sample"}'}, "finish_reason": "stop"}]},
                    {"choices": [], "usage": {"completion_tokens": 7}},
                ]
                raw = ''.join('data: '+json.dumps(chunk)+'\n\n' for chunk in chunks)
                if complete:
                    raw += 'data: [DONE]\n\n'
                response = io.BytesIO(raw.encode()); response.status = 200
                root = Path(tmp)
                with patch("run_vectorization_westlake.urlopen", return_value=response) as send:
                    result = provider.propose("public-prompt", root)
                send.assert_called_once()
                self.assertTrue((root / "raw_response.sse").exists())
                if complete:
                    self.assertEqual(result.payload, {"solution_py": "sample"})
                    record = json.loads((root / "provider_record.json").read_text())
                    self.assertEqual(record["usage"]["completion_tokens"], 7)
                    self.assertIsNone(result.error)
                else:
                    self.assertIsNotNone(result.error)
                    self.assertIsNone(result.payload)

    @patch.dict("os.environ", {"WESTLAKEHPC_API_KEY": "test-placeholder"})
    def test_wall_deadline_interrupts_continuously_active_stream(self):
        reader, writer = socket.socketpair()
        file = reader.makefile("rb")
        stop = threading.Event()

        class Response:
            status = 200
            fp = SimpleNamespace(raw=SimpleNamespace(_sock=reader))

            def __enter__(self):
                return self

            def __exit__(self, *args):
                file.close()

            def __iter__(self):
                return iter(file)

        def send_chunks():
            chunk = b'data: {"choices":[{"delta":{"reasoning":"working"},"finish_reason":null}]}\n\n'
            while not stop.is_set():
                try:
                    writer.sendall(chunk)
                except OSError:
                    return
                stop.wait(0.02)

        thread = threading.Thread(target=send_chunks, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                provider = WestlakeProposalProvider(
                    base_url="http://47.114.62.223/v1", model="deepseek-flash", max_tokens=32768,
                    temperature=0.6, timeout=0.15, stream=True, wall_deadline=True,
                    schema=ROOT / "schemas" / "vectorization_autoresearch_proposal.schema.json",
                )
                started = time.monotonic()
                with patch("run_vectorization_westlake.urlopen", return_value=Response()) as send:
                    result = provider.propose("public-prompt", Path(tmp))
                self.assertLess(time.monotonic() - started, 2)
                send.assert_called_once()
                self.assertTrue(result.timed_out)
                self.assertEqual(result.error, "Westlake transport failure: TimeoutError")
                self.assertIsNone(result.payload)
                record = json.loads((Path(tmp) / "provider_record.json").read_text())
                self.assertTrue(record["wall_deadline_exceeded"])
                self.assertIn("raw_sse_sha256", record)
                self.assertFalse(record["response_received"])
                self.assertFalse((Path(tmp) / "raw_response.json").exists())
        finally:
            stop.set()
            thread.join(timeout=1)
            file.close()
            reader.close()
            writer.close()


if __name__ == "__main__":
    unittest.main()
