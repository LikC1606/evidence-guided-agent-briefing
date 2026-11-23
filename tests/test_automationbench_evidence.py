import json
import unittest

from scripts.automationbench_evidence import Catalog, Evidence


def endpoint(name, path, method="GET", description=""):
    return {"id": name, "path": path, "method": method, "description": description}


class KeywordScores:
    def __init__(self, documents):
        self.documents = [set(doc.split()) for doc in documents]

    def scores(self, query):
        return [len(set(query.split()) & doc) for doc in self.documents]


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        schemas = {
            "records": {"endpoints": [
                endpoint("records.items.find", "/records/query", "POST", "search items by name"),
                endpoint("records.items.list", "/records/items", description="list items"),
                endpoint("records.items.get", "/records/items/{id}"),
                endpoint("records.items.update", "/records/items/{id}", "PATCH"),
            ]},
            "archive": {"endpoints": [endpoint("archive.items.list", "/archive/items", description="list items")]},
        }
        catalog = Catalog(schemas, lambda service, base, path: "https://example.test" + path, KeywordScores)
        self.evidence = Evidence(catalog, lambda url: url.split("/")[3], tool_limit=12)
        self.dispatched = []

    def dispatch(self, call, index, turn):
        args = call["arguments"]
        self.dispatched.append((args["method"], args["url"]))
        result = getattr(self, "native_result", {"id": "record-1", "status": "pending"})
        event = {"index": index, "turn": turn, "args": args, "name": call["name"], "response": json.dumps(result),
                 "outcome": "rejected" if "error" in result else "returned"}
        if "error" in result:
            event["native_error"] = result["error"]
        return event

    def step(self, turn, name, **args):
        return self.evidence.step({"name": name, "arguments": args}, turn, self.dispatch)

    def test_rephrased_searches_progress_through_the_same_candidates(self):
        first = self.step(1, "api_search", query="find items", service="records", top_k=1)
        second = self.step(2, "api_search", query="items find", service="records", top_k=1)
        self.assertEqual(first["result"]["results"][0]["method"], "POST")
        self.assertNotEqual(first["result"]["results"][0]["id"], second["result"]["results"][0]["id"])
        self.assertEqual(self.dispatched, [])

    def test_rejected_service_is_excluded_without_excluding_shared_host(self):
        self.native_result = {"error": {"code": 401, "message": "No records account is connected to this workspace"}}
        bad_url = "https://example.test/records/items"
        result = self.step(1, "api_fetch", method="GET", url=bad_url)
        candidates = result["repair_discovery"]["result"]["results"]
        self.assertEqual({row["service"] for row in candidates}, {"archive"})
        held = self.step(2, "api_fetch", method="GET", url=bad_url)
        self.assertEqual(held["result"]["observed_at"], "E1")
        self.assertEqual(len(self.dispatched), 1)
        self.native_result = {"items": [{"id": "known"}]}
        observed = self.step(3, "api_fetch", method="GET", url="https://example.test/archive/items")
        self.assertEqual(observed["result"], self.native_result)

    def test_write_waits_until_actor_can_see_target_read(self):
        url = "https://example.test/records/items/record-1"
        held = self.step(1, "api_fetch", method="PATCH", url=url, body='{"status":"done"}')
        self.assertEqual(held["target_read"]["result"]["id"], "record-1")
        self.step(1, "api_fetch", method="PATCH", url=url, body='{"status":"done"}')
        self.assertEqual(self.dispatched, [("GET", url)])
        self.step(2, "api_fetch", method="PATCH", url=url, body='{"status":"done"}')
        self.assertEqual(self.dispatched, [("GET", url), ("PATCH", url)])

    def test_filtered_evidence_keeps_the_original_row_index_and_values(self):
        self.native_result = {"items": [{"id": f"id-{i}", "status": "x" * 500} for i in range(12)]}
        url = "https://example.test/records/items"
        first = self.step(1, "api_fetch", method="GET", url=url)
        repeat = self.step(2, "api_fetch", method="GET", url=url)
        self.assertEqual(repeat["same_result_as"], first["evidence"])
        filtered = self.step(3, "evidence_read", source=first["evidence"], path="/items", contains="id-11")
        extracted = filtered["result"]["rows"]
        self.assertEqual(extracted, [{"index": 11, "value": self.native_result["items"][11]}])
        self.assertEqual(len(self.dispatched), 2)


if __name__ == "__main__":
    unittest.main()
