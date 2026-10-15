import os
import tempfile
import unittest
from contextlib import nullcontext
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from scripts import egab_llm_client as client


def response(text="answer", finish="stop", prompt_tokens=5, completion_tokens=3):
    return {
        "choices": [{"finish_reason": finish, "message": {"content": text}}],
        "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens},
    }


class LLMClientCompatibilityTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.responses = []
        self.sent = []

        def post(payload, timeout):
            self.sent.append((deepcopy(payload), timeout))
            return self.responses.pop(0)

        for mocked in (
            patch.object(client, "LOCK_PATH", Path(folder.name) / "client.lock"),
            patch.object(client, "_slot", nullcontext),
            patch.object(client, "_post", side_effect=post),
        ):
            mocked.start()
            self.addCleanup(mocked.stop)

    def test_remote_extra_body_and_local_usage_metadata_coexist(self):
        self.responses = [response()]
        result = client.chat([], timeout=10, retries=1, extra_body={"enable_thinking": False})
        self.assertIs(self.sent[0][0]["enable_thinking"], False)
        self.assertEqual(result["text"], "answer")
        self.assertEqual(result["prompt_tokens"], 5)
        self.assertEqual(result["completion_tokens"], 3)
        self.assertEqual(len(result["calls"]), 1)

    def test_remote_expansion_cap_preserves_local_total_usage(self):
        self.responses = [response("", "length"), response(prompt_tokens=7, completion_tokens=4)]
        result = client.chat([], timeout=10, retries=2, max_tokens=1024, max_tokens_cap=1500)
        self.assertEqual([payload["max_tokens"] for payload, _ in self.sent], [1024, 1500])
        self.assertEqual(result["prompt_tokens"], 12)
        self.assertEqual(result["completion_tokens"], 7)
        self.assertEqual(len(result["calls"]), 2)

    def test_local_budget_flag_returns_truncated_response_without_retry(self):
        self.responses = [response("", "length")]
        result = client.chat([], timeout=10, retries=2, expand_on_length=False)
        self.assertEqual(result["text"], "")
        self.assertEqual(result["finish_reason"], "length")
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(len(result["calls"]), 1)

    def test_remote_budget_flag_raises_with_preserved_usage_without_retry(self):
        self.responses = [response("", "length")]
        with self.assertRaises(client.LLMError) as caught:
            client.chat([], timeout=10, retries=2, allow_expand=False)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(caught.exception.calls[0]["completion_tokens"], 3)

    def test_local_environment_timeout_and_retry_defaults_remain_supported(self):
        self.responses = [response("", "length")]
        with patch.dict(os.environ, {"EGAB_LLM_TIMEOUT": "17", "EGAB_LLM_RETRIES": "1"}):
            with self.assertRaises(client.LLMError):
                client.chat([])
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.sent[0][1], 17)


if __name__ == "__main__":
    unittest.main()
