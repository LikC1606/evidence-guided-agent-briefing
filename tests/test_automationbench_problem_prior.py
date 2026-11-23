import asyncio
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

try:
    import automationbench
except ModuleNotFoundError as error:
    if error.name != "automationbench":
        raise
    raise unittest.SkipTest("AutomationBench integration checks require its pinned environment") from error

from automationbench.clients import RetryingOpenAIChatCompletionsClient
from automationbench.domains import get_domain_dataset
from automationbench.rubric import create_rubric
from automationbench.runner import AutomationBenchEnv
from automationbench.tools.api.search import _compute_url, _load_schemas
from automationbench.utils.bm25 import BM25Scorer
from verifiers.types import Response, ResponseMessage, ToolCall, Usage

from scripts.automationbench_evidence import Catalog, wire
from scripts.benchmark_automationbench_baseline import (
    GUIDANCE, MAX_TURNS, MODES, EvidenceAutomationBenchEnv, run_episode, save,
    saved_messages, summarize, task_key,
)


class ScriptedClient(RetryingOpenAIChatCompletionsClient):
    """Use the native rollout, replacing only the model response."""

    def __init__(self, *turns):
        self.turns = iter((*turns, ()))
        self.requests = []

    async def get_response(self, *, prompt, model, tools, sampling_args, state):
        self.requests.append((saved_messages(prompt), [tool.model_dump() for tool in tools]))
        call_id = f"turn-{len(self.requests)}"
        calls = [ToolCall(id=f"{call_id}-{i}", name=name, arguments=wire(args))
                 for i, (name, args) in enumerate(next(self.turns))]
        return Response(
            id=call_id, created=0, model=model,
            usage=Usage(prompt_tokens=20, reasoning_tokens=0, completion_tokens=5, total_tokens=25),
            message=ResponseMessage(role="assistant", content=None if calls else "Finished.",
                                    tool_calls=calls or None, is_truncated=False,
                                    finish_reason="tool_calls" if calls else "stop"),
        )


def prediction(tool, args, pointer, expected):
    return "propose_check", {
        "claim": f"Verify {pointer}", "check": "Use the observed value for the next operation.",
        "tool": tool, "arguments": wire(args), "pointer": pointer, "expected": wire(expected),
        "tolerance": 0, "refs": "[]", "supersedes": "",
    }


class AutomationBenchProblemPriorTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = get_domain_dataset("simple")
        cls.rows = {row["example_id"]: row for row in cls.dataset if row["example_id"] in {3001, 3002, 3166}}
        cls.catalog = Catalog(_load_schemas(), _compute_url, BM25Scorer)

    def env(self, *, egab=False, prior=False, manuals=()):
        args = (self.dataset, create_rubric())
        if egab:
            return EvidenceAutomationBenchEnv(*args, toolset="api", max_turns=MAX_TURNS, catalog=self.catalog,
                                              problem_prior=prior, problem_sources=manuals)
        return AutomationBenchEnv(*args, toolset="api", max_turns=MAX_TURNS)

    async def test_native_prompt_and_tool_schemas_stay_compatible_without_prior(self):
        row = self.rows[3001]
        baseline_client, egab_client = ScriptedClient(), ScriptedClient()
        baseline, egab = await asyncio.gather(run_episode(self.env(), baseline_client, row),
                                             run_episode(self.env(egab=True), egab_client, row))
        baseline_prompt, baseline_tools = baseline_client.requests[0]
        egab_prompt, egab_tools = egab_client.requests[0]
        self.assertEqual(baseline_prompt, row["prompt"])
        self.assertEqual(egab_prompt, [{**baseline_prompt[0], "content": baseline_prompt[0]["content"]
                                       + "\n\n" + GUIDANCE}, *baseline_prompt[1:]])
        self.assertEqual(egab_tools[:-1], baseline_tools)
        self.assertEqual(egab_tools[-1]["name"], "evidence_read")
        self.assertEqual(baseline["task_contract"], egab["task_contract"])
        self.assertNotIn("problem_prior", baseline)
        self.assertNotIn("problem_prior", egab)

    async def test_searches_named_apps_and_keeps_concurrent_problems_separate(self):
        with TemporaryDirectory() as temporary:
            manual = Path(temporary) / "workflow.md"
            manual.write_text("# Opportunity updates\nVerify the Salesforce opportunity stage before announcing a "
                              "closed opportunity in the Slack sales channel.\n", encoding="utf-8")
            env = self.env(egab=True, prior=True, manuals=(manual,))
            first_client = ScriptedClient((prediction("api_search", {"query": "salesforce opportunity"},
                                                       "/count", 5),))
            first, second = await asyncio.gather(run_episode(env, first_client, self.rows[3166]),
                                                 run_episode(env, ScriptedClient(), self.rows[3002]))
            one, two = first["problem_prior"], second["problem_prior"]
            apps = {source["ref"].split(".")[0] for source in one["sources"] if source["ref"].startswith("API-")}
            self.assertEqual(apps, {"API-salesforce", "API-slack"})
            self.assertTrue(any(source["locator"] == f"{manual.resolve()}#L2" for source in one["sources"]))
            self.assertGreaterEqual(first["result"]["prior_catalog_lookups"], 2)
            self.assertEqual(first["result"]["prior_manual_lookups"], 1)
            instructions = first["prompt"][0]["content"].split(GUIDANCE, 1)[1]
            self.assertIn("Verify the Salesforce opportunity", instructions)
            self.assertIn("API-", instructions)
            self.assertLess(len(instructions), 600)
            tool = next(tool for tool in first_client.requests[0][1] if tool["name"] == "propose_check")
            self.assertEqual(tool["parameters"]["properties"]["arguments"]["type"], "string")
            self.assertEqual([record["id"] for record in one["hypotheses"]], ["H1"])
            self.assertNotEqual(one["problem_id"], two["problem_id"])
            self.assertEqual((two["hypotheses"], two["observations"]), ([], []))
            self.assertFalse(any(source["ref"].startswith("API-slack.") for source in two["sources"]))

    async def test_original_tools_supply_feedback_and_native_scores_replay(self):
        row = self.rows[3001]
        search = {"query": "salesforce contact"}
        gmail = {"method": "GET", "url": "https://gmail.googleapis.com/gmail/v1/users/me/messages/msg_3001"}
        missing = {**gmail, "url": gmail["url"] + "-missing"}
        write = {"method": "PATCH", "url": "https://yourinstance.salesforce.com/services/data/v61.0/"
                 "sobjects/Contact/003001", "body": wire({"Phone": "+1-555-0101"})}
        scripted = ScriptedClient(
            (prediction("api_search", search, "/count", 5), ("api_search", {**search, "top_k": 5})),
            (prediction("api_fetch", {**gmail, "method": "get", "params": "{}"}, "/id", "msg_3001"),
             prediction("api_fetch", gmail, "/subject", "Meeting agenda"),
             prediction("api_fetch", gmail, "/absent", True), ("api_fetch", gmail)),
            (prediction("api_fetch", missing, "/id", "msg_3001"), ("api_fetch", missing)),
            (prediction("api_fetch", {**write, "body": {"Phone": "+1-555-0101"}}, "/success", True),
             ("api_fetch", write)),
            (("api_fetch", write),),
        )
        baseline, egab = await asyncio.gather(
            run_episode(self.env(), ScriptedClient((("api_fetch", write),)), row),
            run_episode(self.env(egab=True, prior=True), scripted, row),
        )
        self.assertEqual((baseline["result"]["passed"], egab["result"]["passed"]), (1, 1))
        self.assertEqual(egab["result"]["prior_proposal_calls"], 6)
        payloads = [json.loads(msg["content"]) for msg in egab["completion"] if msg["role"] == "tool"]
        state = egab["problem_prior"]
        updates = {u["hypothesis"]: u for o in state["observations"] for u in o["updates"]}
        self.assertEqual([updates[f"H{i}"]["outcome"] for i in range(1, 7)],
                         ["support", "support", "contradict", "gap", "gap", "gap"])
        self.assertEqual(updates["H4"]["reason"], "missing result field")
        self.assertEqual(updates["H5"]["reason"], "tool reported failure")
        self.assertEqual([p for p in payloads if "hypothesis" in p],
                         [{"hypothesis": f"H{i}"} for i in range(1, 7)])
        search_response = next(p for p in payloads if "count" in p.get("result", {}))
        self.assertNotIn("note", search_response)  # Ordinary match.
        gmail_response = next(p for p in payloads if "subject" in p.get("result", {}))
        self.assertIn("H3", gmail_response["note"])  # One conflict, also a match and a gap.
        self.assertNotIn("\n", gmail_response["note"])
        self.assertNotIn("prior", gmail_response)
        write_receipt = egab["egab_events"][-1]
        write_check = egab["problem_prior"]["hypotheses"][-1]
        self.assertIn(write_receipt["prior_observation"], write_check["gaps"])
        self.assertNotIn("note", payloads[-1])  # The same missing field was already noted once.

        with TemporaryDirectory() as temporary:
            out = Path(temporary)
            key = task_key("simple", row)
            for mode, record in zip(MODES, (baseline, egab), strict=True):
                (out / mode).mkdir()
                save(out / mode / f"{key}.json.gz", record)
            with redirect_stdout(io.StringIO()):
                await summarize({"simple": self.dataset}, [("simple", row)], out, prior_catalog=self.catalog)
            results = json.loads((out / "results.json").read_text(encoding="utf-8"))
            self.assertEqual(results["native_grades_recomputed"], 2)
            self.assertEqual(results["baseline-egab"]["prior_proposal_calls"], 6)

    async def test_native_requests_execute_once_and_local_lookup_does_not_call_the_app(self):
        row = self.rows[3001]
        url = "https://yourinstance.salesforce.com/services/data/v61.0/sobjects/Contact/003001"
        write = {"method": "PATCH", "url": url, "body": {"Phone": "+1-555-0101"}}
        denied = {"method": "GET", "url": "https://slack.com/api/conversations.list"}
        read = {"method": "GET", "url": url}
        turns = ((("api_fetch", write),), (("api_fetch", denied), ("api_fetch", denied)),
                 (("api_fetch", read), ("api_fetch", write)))
        env = self.env(egab=True)
        fetch = Mock(wraps=env.tool_map["api_fetch"])
        search = Mock(wraps=env.tool_map["api_search"])
        env.tool_map.update(api_fetch=fetch, api_search=search)
        original, advised = await asyncio.gather(run_episode(self.env(), ScriptedClient(*turns), row),
            run_episode(env, ScriptedClient(*turns, (("evidence_read", {"source": "E4", "path": "/Phone"}),)), row))
        self.assertEqual([{k: v for k, v in call.kwargs.items() if k != "world"} for call in fetch.call_args_list],
                         [write, denied, denied, read, write])
        search.assert_not_called()
        self.assertEqual(advised["result"]["automatic_target_reads"], 0)
        self.assertEqual(advised["result"]["automatic_searches"], 0)
        self.assertEqual([e["via"] for e in advised["egab_events"]], ["actor"] * 6)
        for record in (original, advised):
            phones = {c["id"]: c["phone"] for c in record["end_state"]["salesforce"]["contacts"]}
            self.assertEqual(phones["003001"], "+1-555-0101")
        self.assertEqual(original["assertions"], advised["assertions"])
        self.assertEqual((advised["result"]["passed"], original["result"]["passed"]), (1, 1))
        receipts = [m["content"] for m in advised["completion"] if m["role"] == "tool"]
        originals = [m["content"] for m in original["completion"] if m["role"] == "tool"]
        self.assertEqual(receipts[1:3], originals[1:3])  # Native denials, no holding or repair.
        self.assertEqual(json.loads(receipts[1])["error"]["code"], 401)
        self.assertEqual(json.loads(receipts[-1])["text"], "+1-555-0101")


if __name__ == "__main__":
    unittest.main()
