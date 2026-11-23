#!/usr/bin/env python3
"""Recompute frozen plan arguments with and without later-page records."""

import argparse
from collections import Counter
from copy import deepcopy
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

from freezegun import freeze_time

from appworld_agent_audit import read_trace
from appworld_agent_results import read_json


class MissingRead(ValueError):
    pass


def load_frozen(path):
    spec = spec_from_file_location(path.stem, path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def audit(run, model, split):
    runtime = load_frozen(run / "frozen" / "appworld_action_plan.py")
    driver = load_frozen(run / "frozen" / "benchmark_appworld_agent.py")
    folder = run / model / split / "execute"
    config = read_json(folder / "run.json")
    data = Path(config["root"]) / "data"
    docs = driver.public_api_docs(data)
    results = read_json(folder / "results.json")
    if [row["task_id"] for row in results] != config["task_ids"] or any("error" in row for row in results):
        raise ValueError("Expected a complete set of native scores")

    def page_width(endpoint, take):
        parameter = next(p for p in docs[endpoint]["parameters"] if p["name"] == "page_limit")
        return runtime.maximum_page_size(parameter) if take is None else parameter["default"]

    class RecordedPlan(runtime.ActionPlan):
        def __init__(self, inputs, first_page_only):
            super().__init__(docs, None, None, lambda _: None, lambda: config["apis"],
                             read_limit=48, step_limit=config["step_apis"])
            self.records = {}
            self.first_page_only = first_page_only
            for record in inputs:
                endpoint = tuple(record["endpoint"].split("."))
                key = runtime.json_digest([endpoint, record["arguments"], record["pages"] > 0, record["take"]])
                self.records[key] = record

        def _read(self, endpoint, arguments, *, take=None, collection=False):
            key = runtime.json_digest([endpoint, arguments, collection, take])
            if key not in self.cache:
                if key not in self.records:
                    raise MissingRead()
                record = deepcopy(self.records[key])
                if self.first_page_only and record["pages"] > 1:
                    record["value"] = record["value"][:page_width(endpoint, take)]
                    record.update(pages=1, exhausted=False)
                self.inputs.append(record)
                self.cache[key] = json.dumps(record["value"], ensure_ascii=False, allow_nan=False)
            return json.loads(self.cache[key])

    counts, cases = Counter(), []
    for row in results:
        task = row["task_id"]
        stage = None
        for step in read_trace(folder / task / "trajectory.jsonl"):
            if step.get("pending"):
                stage = step["checkpoint"]
            packet = step.get("action_plan", {})
            if "inputs" not in packet:
                continue
            counts["plans"] += 1
            has_later_records = any(
                record["pages"] > 1 and len(record["value"]) >
                page_width(tuple(record["endpoint"].split(".")), record["take"])
                for record in packet["inputs"]
            )
            current_time = read_json(data / "tasks" / task / "specs.json")["datetime"]
            with freeze_time(current_time):
                original = RecordedPlan(packet["inputs"], False)
                exact = original.prepare(step["code"], stage)
                if exact != {key: packet[key] for key in exact}:
                    raise ValueError(f"Full packet failed to replay for {task}")
                counts["exact_full_replay"] += 1
                if not has_later_records:
                    continue
                counts["plans_with_later_records"] += 1
                clipped = RecordedPlan(packet["inputs"], True)
                try:
                    reduced = clipped.prepare(step["code"], stage)
                except MissingRead:
                    disposition = "unavailable_dependent_query"
                except Exception as error:
                    if (str(error) == "The plan must acquire evidence and produce a call"
                            and clipped.inputs and not clipped.calls):
                        disposition = "no_staged_call"
                    else:
                        disposition = "first_page_error"
                else:
                    disposition = "same" if reduced["calls"] == exact["calls"] else "different"
                counts[disposition] += 1
                if disposition != "same":
                    cases.append({
                        "task": task, "step": step["step"], "stage": stage, "disposition": disposition,
                        "full_calls": len(exact["calls"]), "first_page_staged_calls": len(clipped.calls),
                        "original_native_success": row["success"],
                    })
    return {"model": model, "split": split, "n_tasks": len(results), "counts": counts, "cases": cases}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--model", default="qwen3.5-4b")
    parser.add_argument("--split", choices=("dev", "test_normal", "test_challenge"), default="dev")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    report = audit(args.run, args.model, args.split)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
