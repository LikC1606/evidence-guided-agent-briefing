"""Independent reconstruction audit for the fact/construction factorial."""

import json
from pathlib import Path
from statistics import mean

import numpy as np

import run_prior_sensor_facts_construction as campaign
import run_prior_sensor_agent as original


def main():
    manifest = campaign.read(campaign.OUT / "manifest.json")
    seal = campaign.read(campaign.OUT / "truth_seal.json")
    analysis = campaign.read(campaign.OUT / "analysis.json")
    records = original.rows(campaign.OUT / "runs.jsonl")
    started = original.rows(campaign.OUT / "started.jsonl")
    closure_path = campaign.OUT / "service_closure.json"
    closure = campaign.read(closure_path) if closure_path.exists() else None
    record_ids = {r["cell_id"] for r in records}
    started_ids = {r["cell_id"] for r in started}
    planned_ids = {c["cell_id"] for c in manifest["cells"]}
    assert len(planned_ids) == len(manifest["cells"]) == 80
    assert len(record_ids) == len(records) and len(started_ids) == len(started)
    if closure:
        assert record_ids <= started_ids <= planned_ids
        assert closure["planned_calls"] == 80
        assert closure["started_calls"] == len(started) and closure["saved_terminal_records"] == len(records)
        assert set(closure["interrupted_unknown"]) == started_ids - record_ids
        assert set(closure["unrun"]) == planned_ids - started_ids
        assert closure["query_scoring_before_stop"] is False
        for filename, key in (("manifest.json", "manifest_sha256"), ("runs.jsonl", "runs_sha256"), ("started.jsonl", "started_sha256")):
            assert campaign.sha(campaign.OUT / filename) == closure[key]
        assert closure["closure_script_sha256"] == campaign.sha(campaign.ROOT / "paper/analysis/close_prior_sensor_facts_construction.py")
        assert analysis["service_closure_sha256"] == campaign.sha(closure_path)
        assert analysis["interrupted_unknown"] == len(closure["interrupted_unknown"])
        assert analysis["unrun"] == len(closure["unrun"])
        last = [r for r in records if r["model"] == "deepseek-flash"][-5:]
        assert all(r["reply"]["status"] in ("http_error", "transport_unknown") for r in last)
        assert closure["evidence"] == [{"cell_id": r["cell_id"], "status": r["reply"]["status"], "error": r["reply"]["error"]} for r in last]
        assert max(r["ended_at"] for r in records) < closure["closed_at"] < analysis["analyzed_at"]
    else:
        assert record_ids == started_ids == planned_ids
    assert seal["manifest_sha256"] == campaign.sha(campaign.OUT / "manifest.json")
    assert seal["model_calls_before_seal"] == 0
    for name, expected in seal["source_hashes"].items():
        assert campaign.sha(campaign.ROOT / name) == expected
    for name, expected in manifest["source_hashes"].items():
        assert campaign.sha(campaign.ROOT / name) == expected, name
    assert analysis["manifest_sha256"] == campaign.sha(campaign.OUT / "manifest.json")
    assert analysis["runs_sha256"] == campaign.sha(campaign.OUT / "runs.jsonl")
    assert analysis["calls"] == len(started) and analysis["valid_programs"] == sum(r["evaluation"]["execution_valid"] for r in records)
    assert len(analysis["outputs"]) == 80 and len(analysis["contrasts"]) == 100 and len(analysis["quadruples"]) == 20
    assert len(analysis["summaries"]) == 8
    cells = {c["cell_id"]: c for c in manifest["cells"]}
    outputs = {r["cell_id"]: r for r in analysis["outputs"]}
    starts = {r["cell_id"]: r for r in started}
    assert len(cells) == len(outputs) == 80 and len(starts) == len(started)
    if closure:
        for cell_id in planned_ids - record_ids:
            row = outputs[cell_id]
            status = "interrupted_unknown" if cell_id in started_ids else "not_started"
            assert not row["execution_valid"] and row["transport_status"] == status
            assert row["usage"] == {} and row["finish_reason"] is None and "query" not in row
    assert manifest["modules"] == campaign.MODULES and manifest["materials"] == campaign.MATERIALS
    for name, module in manifest["modules"].items():
        assert manifest["module_lengths"][name] == {"characters": len(module), "words": len(module.split())}
    for active, control in (("fact", "fact_control"), ("construction", "construction_control")):
        for unit in ("words", "characters"):
            a, b = [manifest["module_lengths"][name][unit] for name in (active, control)]
            assert abs(a - b) / min(a, b) <= .1
    assert manifest["attempts_per_cell"] == 1 and manifest["workers"] == 2
    assert manifest["stream_byte_bound"] == 8 * 1024**2
    assert max(r["ended_at"] for r in records) < analysis["analyzed_at"]
    assert manifest["frozen_at"] < seal["sealed_at"] < min(r["began_at"] for r in records)
    arrays, truth, source_initials, source_records = {}, {}, {}, {}
    for dataset, base in campaign.DATASETS.items():
        source_initials[dataset] = campaign.read(base / "agent/initial_manifest.json")
        source_records[dataset] = {r["cell_id"]: r for r in original.rows(base / "agent/runs.jsonl")}
        original_arrays = np.load(base / "assets.npz", allow_pickle=False)
        workers = np.load(campaign.OUT / (dataset + "_worker_inputs.npz"), allow_pickle=False)
        assert set(workers.files) == {"train_x", "train_y", "validation_x", "validation_y", "validation_rotated_x", "query_x", "query_rotated_x"}
        assert campaign.sha(campaign.OUT / (dataset + "_worker_inputs.npz")) == manifest["worker_inputs_sha256"][dataset]
        for name in ("train_x", "train_y", "validation_x", "validation_y", "validation_rotated_x"):
            assert np.array_equal(workers[name], original_arrays[name])
        if dataset == "har":
            query_source = np.load(base / "holdout/worker_inputs.npz", allow_pickle=False)
            query_truth = np.load(base / "holdout/truth.npz", allow_pickle=False)
            assert np.array_equal(workers["query_x"], query_source["test_x"])
            assert np.array_equal(workers["query_rotated_x"], query_source["test_rotated_x"])
            truth[dataset] = (query_truth["test_y"], query_truth["test_subject"])
        else:
            assert np.array_equal(workers["query_x"], original_arrays["query_x"])
            assert np.array_equal(workers["query_rotated_x"], original_arrays["query_rotated_x"])
            truth[dataset] = (original_arrays["query_y"], original_arrays["query_subject"])
        arrays[dataset] = original_arrays
    assembled = 0
    for record in records:
        cell = cells[record["cell_id"]]
        assert record["payload_sha256"] == cell["payload_sha256"] == original.digest(cell["payload"])
        assert record["payload_sha256"] == starts[record["cell_id"]]["payload_sha256"]
        assert record["began_at"] == starts[record["cell_id"]]["at"]
        wire, reply = cell["payload"], record["reply"]
        assert wire["model"] == cell["model"] and wire["temperature"] == .6 and wire["max_tokens"] == 32768
        assert wire["stream"] and wire["stream_options"] == {"include_usage": True}
        content, reasoning, finish, usage = [], [], None, {}
        for event in reply["stream_events"]:
            body = event.get("body", {})
            if body.get("usage"):
                usage = body["usage"]
            for choice in body.get("choices") or []:
                delta = choice.get("delta") or {}
                content.append(delta.get("content") or "")
                reasoning.append(delta.get("reasoning_content") or delta.get("reasoning") or "")
                finish = choice.get("finish_reason") or finish
        assert "".join(content) == reply["text"]
        assert "".join(reasoning) == reply["body"]["choices"][0]["message"]["reasoning_content"]
        assert usage == reply["usage"] and finish == reply["finish_reason"]
        if reply["status"] == "response":
            assert reply["terminal_done"] and reply["stream_events"][-1]["terminal"] == "[DONE]"
            assembled += 1
        expected_code = original.extract(reply["text"]) if reply["status"] == "response" and finish == "stop" else None
        assert expected_code == record["code"]
        row = outputs[record["cell_id"]]
        assert row["execution_valid"] == record["evaluation"]["execution_valid"]
        assert row["transport_status"] == reply["status"] and row["finish_reason"] == finish and row["usage"] == usage
        if record["code"]:
            path = campaign.OUT / "programs" / (record["cell_id"].replace(":", "_") + ".py")
            assert path.read_text() == record["code"]
        if record["evaluation"]["execution_valid"]:
            assert record["evaluation"]["classifier_fits"] == 1
            for stage in ("validation", "query"):
                path = campaign.OUT / record["evaluation"][stage + "_prediction_path"]
                assert campaign.sha(path) == record["evaluation"][stage + "_prediction_sha256"]
                predicted = np.load(path, allow_pickle=False)
                y = arrays[cell["dataset"]]["validation_y"] if stage == "validation" else truth[cell["dataset"]][0]
                expected = campaign.har.score(y, predicted)
                for metric, value in expected.items():
                    assert row[stage][metric] == value
                if stage == "query":
                    subjects = truth[cell["dataset"]][1]
                    participants = {str(int(s)): campaign.har.score(y[subjects == s], predicted[subjects == s])["macro_f1"] for s in sorted(set(subjects))}
                    assert row[stage]["participants"] == participants
        else:
            assert "query" not in row
    for parent in manifest["parents"]:
        base = campaign.DATASETS[parent["dataset"]]
        source_initial = source_initials[parent["dataset"]]
        source_cell = next(c for c in source_initial["cells"] if c["cell_id"] == parent["source_cell"])
        source_record = source_records[parent["dataset"]][parent["source_cell"]]
        public = {k: v for k, v in source_record["evaluation"].items() if k not in {
            "query_prediction_path", "query_prediction_sha256", "validation_prediction_path",
            "validation_prediction_sha256", "execution_seconds"}}
        assert parent["context"] == source_cell["payload"]["messages"][1]["content"]
        assert parent["public_feedback"] == public
        common = parent["context"] + "\n\nInitial program:\n" + source_record["code"]
        common += "\n\nShared public execution feedback:\n" + json.dumps(public)
        assert parent["common_revision_prefix"] == common
        branches = [c for c in manifest["cells"] if c["parent_id"] == parent["parent_id"]]
        assert len(branches) == 8
        assert {(c["model"], c["arm"]) for c in branches} == {(m, a) for m in campaign.MODELS for a in campaign.ARMS}
        for cell in branches:
            text = common + "\n\nOptional prior material:\n" + campaign.MATERIALS[cell["arm"]]
            text += "\n\nRevise the feature program. Return only complete build_features code."
            assert cell["payload"]["messages"] == [{"role": "system", "content": original.SYSTEM}, {"role": "user", "content": text}]
    for row in analysis["contrasts"]:
        prefix = f"{row['dataset']}:{row['model']}:{row['regime']}:{row['draw']}:"
        a, b = [outputs[prefix + arm] for arm in row["contrast"].split("-")]
        complete = a["execution_valid"] and b["execution_valid"]
        assert row["complete"] == complete
        assert row["macro_f1_delta"] == (a["query"]["macro_f1"] - b["query"]["macro_f1"] if complete else None)
    for dataset in campaign.DATASETS:
        draws = 2 if dataset == "har" else 3
        for model in campaign.MODELS:
            for regime in ("native", "rotated"):
                for draw in range(draws):
                    prefix = f"{dataset}:{model}:{regime}:{draw}:"
                    block = {a: outputs[prefix + a] for a in campaign.ARMS}
                    q = next(r for r in analysis["quadruples"] if (r["dataset"], r["model"], r["regime"], r["draw"]) ==
                             (dataset, model, regime, draw))
                    complete = all(v["execution_valid"] for v in block.values())
                    assert q["complete"] == complete
                    if complete:
                        g, f, o, fo = [block[a]["query"]["macro_f1"] for a in campaign.ARMS]
                        assert q["fact_main"] == ((f - g) + (fo - o)) / 2
                        assert q["construction_main"] == ((o - g) + (fo - f)) / 2
                        assert q["interaction"] == fo - f - o + g
                    else:
                        assert q["fact_main"] is None and q["construction_main"] is None and q["interaction"] is None
    for summary in analysis["summaries"]:
        selected = [r for r in analysis["contrasts"] if all(r[k] == summary[k] for k in ("dataset", "model", "regime"))]
        assert len(selected) == summary["planned"] * 5
        for contrast in campaign.CONTRASTS:
            rows = [r for r in selected if r["contrast"] == contrast]
            expected = summary["pairs"][contrast]
            deltas = [r["macro_f1_delta"] for r in rows if r["complete"]]
            assert expected["complete"] == len(deltas)
            assert expected["mean_delta"] == (mean(deltas) if deltas else None)
        qrows = [r for r in analysis["quadruples"] if all(r[k] == summary[k] for k in ("dataset", "model", "regime"))]
        complete_q = [r for r in qrows if r["complete"]]
        assert summary["complete_quadruples"] == len(complete_q)
        for name in ("fact_main", "construction_main", "interaction"):
            assert summary["factorial"][name] == (mean(r[name] for r in complete_q) if complete_q else None)
    result = {"passed": True, "model_calls": 0, "fits": 0, "candidate_executions": 0,
              "requests": len(started), "planned_requests": 80, "saved_terminal_records": len(records),
              "interrupted_unknown": len(started_ids - record_ids), "unrun": len(planned_ids - started_ids),
              "assembled_streams": assembled, "valid_programs": analysis["valid_programs"],
              "prediction_sets": sum(2 for r in records if r["evaluation"]["execution_valid"]),
              "query_labels_absent": True, "all_local_requests_closed_before_scoring": True,
              "remote_interrupted_outcomes": "unknown" if closure else "none",
              "parent_states": 10, "source_hashes": manifest["source_hashes"],
              "analysis_sha256": campaign.sha(campaign.OUT / "analysis.json"),
              "audit_script_sha256": campaign.sha(Path(__file__))}
    campaign.write(campaign.OUT / "independent_audit.json", result)
    print(json.dumps({k: v for k, v in result.items() if k != "source_hashes"}))


if __name__ == "__main__":
    main()
