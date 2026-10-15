"""Audit MotionSense acquisition, material contrasts and saved predictions."""

import csv
import io
import json
from pathlib import Path
from statistics import mean
import zipfile

import numpy as np

import prior_sensor_component_transfer as data
import prior_sensor_invariance as har
import run_prior_sensor_agent as original
import run_prior_sensor_components as campaign


OUT = campaign.OUT


def main():
    design, acquisition = data.verify()
    inputs = data.read(data.OUT / "input_manifest.json")
    amendment = data.read(data.OUT / "extraction_amendment.json")
    initial = data.read(OUT / "initial_manifest.json")
    revision = data.read(OUT / "revision_manifest.json")
    analysis = data.read(OUT / "analysis.json")
    references = data.read(data.OUT / "reference_manifest.json")
    assert len(initial["cells"]) == 6 and len(revision["cells"]) == 42
    assert initial["source_hashes"] == revision["source_hashes"]
    for name, expected in initial["source_hashes"].items():
        assert data.sha(data.REPO / name) == expected, name
    assert inputs["extraction_amendment_sha256"] == data.sha(data.OUT / "extraction_amendment.json")
    assert inputs["assets_sha256"] == initial["assets_sha256"] == data.sha(data.OUT / "assets.npz")
    assert initial["worker_inputs_sha256"] == data.sha(OUT / "worker_inputs.npz")
    assert analysis["runs_sha256"] == data.sha(OUT / "runs.jsonl")
    assert analysis["revision_manifest_sha256"] == data.sha(OUT / "revision_manifest.json")
    assert design["frozen_at"] < amendment["frozen_at"] < inputs["prepared_at"] < references["finished_at"] < initial["frozen_at"]
    assert initial["materials"] == campaign.MATERIALS
    for measure in (len, lambda text: len(text.split())):
        assert .9 <= measure(original.BACKGROUND) / measure(original.CONDITION) <= 1.1
    assert initial["materials"]["M"] == original.METHOD
    assert initial["materials"]["C"] == original.METHOD + "\n\n" + original.CONDITION
    assert initial["materials"]["P"] == original.METHOD + "\n\n" + original.BACKGROUND
    arrays = np.load(data.OUT / "assets.npz", allow_pickle=False)
    workers = np.load(OUT / "worker_inputs.npz", allow_pickle=False)
    assert set(workers.files) == {"train_x", "train_y", "validation_x", "validation_y",
                                  "validation_rotated_x", "query_x", "query_rotated_x"}
    for name in workers.files:
        assert np.array_equal(workers[name], arrays[name])
    expected_rows = {"train": 1382, "validation": 449, "query": 921}
    for stage, participants in data.PARTICIPANTS.items():
        assert set(arrays[stage + "_subject"]) == set(participants)
        assert len(arrays[stage + "_y"]) == inputs["summary"][stage]["rows"] == expected_rows[stage]
        if stage != "train":
            transformed, matrices = har.rotate(arrays[stage + "_x"], design["rotation_seeds"][stage])
            assert np.array_equal(transformed, arrays[stage + "_rotated_x"])
            assert np.array_equal(matrices, arrays[stage + "_rotation"])
    assert not set(data.PARTICIPANTS["train"]) & set(data.PARTICIPANTS["validation"] + data.PARTICIPANTS["query"])
    assert not set(data.PARTICIPANTS["validation"]) & set(data.PARTICIPANTS["query"])
    inventory = inputs["inventory"]
    assert len(inventory) == len(acquisition["csv_files"]) == 360
    assert {r["file"] for r in inventory} == set(acquisition["csv_files"])
    with zipfile.ZipFile(data.OUT / "device_motion.zip") as archive:
        assert archive.testzip() is None
        for row in inventory:
            reader = csv.DictReader(io.StringIO(archive.read(row["file"]).decode()))
            signals = np.asarray([[float(r[c]) for c in data.CHANNELS] for r in reader])
            signals[:, 6:9] += signals[:, :3]
            assert len(signals) == row["samples"]
            trim = min(250, len(signals) // 10)
            starts = np.arange(trim, len(signals) - trim - 128 + 1, 128, dtype=np.int64)
            selected = starts[np.linspace(0, len(starts) - 1, min(8, len(starts)), dtype=np.int64)]
            assert row["trim"] == trim and row["selected_starts"] == selected.tolist()
            assert all(b - a >= 128 for a, b in zip(selected, selected[1:]))
            stage = row["split"]
            mask = arrays[stage + "_file"] == row["file_index"]
            assert np.array_equal(arrays[stage + "_start"][mask], selected)
            assert np.array_equal(arrays[stage + "_x"][mask], np.stack([signals[s:s + 128] for s in selected]))
            assert np.all(arrays[stage + "_y"][mask] == data.ACTIVITIES[row["activity"]])
            assert np.all(arrays[stage + "_subject"][mask] == row["participant"])
    raw = original.rows(OUT / "runs.jsonl")
    started = original.rows(OUT / "started.jsonl")
    assert len(raw) == len(started) == len({r["cell_id"] for r in raw}) == 48
    records = {r["cell_id"]: r for r in raw}
    starts = {r["cell_id"]: r for r in started}
    cells = {c["cell_id"]: c for c in initial["cells"] + revision["cells"]}
    assert set(records) == set(starts) == set(cells)
    assert max(r["ended_at"] for r in raw) < analysis["analyzed_at"]
    assert all(records[c["cell_id"]]["ended_at"] <= revision["frozen_at"] for c in initial["cells"])
    scored = {r["cell_id"]: r for r in analysis["outputs"]}
    prediction_sets, assembled, length_terminations = 0, 0, 0
    for key, record in records.items():
        cell, reply, evaluation = cells[key], record["reply"], record["evaluation"]
        assert original.digest(cell["payload"]) == cell["payload_sha256"] == starts[key]["payload_sha256"] == record["payload_sha256"]
        assert record["began_at"] == starts[key]["at"]
        assert record["began_at"] >= (initial["frozen_at"] if cell["stage"] == "initial" else revision["frozen_at"])
        wire = cell["payload"]
        assert wire["model"] == "deepseek-flash" and wire["temperature"] == .6 and wire["max_tokens"] == 32768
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
        assert "".join(content) == reply["text"] and "".join(reasoning) == reply["body"]["choices"][0]["message"]["reasoning_content"]
        assert finish == reply["finish_reason"] and usage == reply["usage"]
        if reply["status"] == "response":
            assert reply["terminal_done"] and reply["stream_events"][-1]["terminal"] == "[DONE]"
            assembled += 1
        expected_code = original.extract(reply["text"]) if reply["status"] == "response" and finish == "stop" else None
        assert record["code"] == expected_code
        length_terminations += finish == "length"
        if expected_code:
            assert (OUT / "programs" / (key.replace(":", "_") + ".py")).read_text() == expected_code
        assert scored[key]["execution_valid"] == evaluation["execution_valid"]
        if not evaluation["execution_valid"]:
            assert "query" not in scored[key]
            continue
        assert evaluation["classifier_fits"] == 1 and 1 <= evaluation["feature_count"] <= 256
        for stage in ("validation", "query"):
            path = OUT / evaluation[stage + "_prediction_path"]
            assert data.sha(path) == evaluation[stage + "_prediction_sha256"]
            prediction = np.load(path, allow_pickle=False)
            expected = har.score(arrays[stage + "_y"], prediction)
            for metric, value in expected.items():
                assert scored[key][stage][metric] == value
            if stage == "query":
                participants = {str(int(s)): har.score(arrays[stage + "_y"][arrays[stage + "_subject"] == s],
                        prediction[arrays[stage + "_subject"] == s])["macro_f1"] for s in data.PARTICIPANTS[stage]}
                assert scored[key][stage]["participants"] == participants
            prediction_sets += 1
    for parent in initial["cells"]:
        record = records[parent["cell_id"]]
        public = {k: v for k, v in record["evaluation"].items() if k not in {
            "query_prediction_path", "query_prediction_sha256", "validation_prediction_path",
            "validation_prediction_sha256", "execution_seconds"}}
        common = campaign.task(parent["regime"]) + "\n\nInitial program:\n" + (record["code"] or "[No complete program]")
        common += "\n\nShared public execution feedback:\n" + json.dumps(public)
        branches = [c for c in revision["cells"] if c["parent"] == parent["cell_id"]]
        assert {c["arm"] for c in branches} == set(campaign.ARMS)
        for cell in branches:
            text = common + ("\n\nOptional prior material:\n" + campaign.MATERIALS[cell["arm"]] if campaign.MATERIALS[cell["arm"]] else "")
            text += "\n\nRevise the feature program. Return only complete build_features code."
            assert cell["payload"]["messages"] == [{"role": "system", "content": original.SYSTEM}, {"role": "user", "content": text}]
    reference_predictions = np.load(data.OUT / "reference_predictions.npz", allow_pickle=False)
    assert references["predictions_sha256"] == data.sha(data.OUT / "reference_predictions.npz")
    for policy in har.POLICIES:
        for regime in campaign.REGIMES:
            query_prediction = reference_predictions[policy + "_" + regime + "_query"]
            assert analysis["references"][policy][regime] == har.score(arrays["query_y"], query_prediction)
            validation_prediction = reference_predictions[policy + "_" + regime + "_validation"]
            assert references["validation"][policy][regime] == har.score(arrays["validation_y"], validation_prediction)
            prediction_sets += 2
    assert len(analysis["contrasts"]) == 42 and len(analysis["summaries"]) == 14
    for row in analysis["contrasts"]:
        prefix = f"revision:{row['model']}:{row['regime']}:{row['draw']}:"
        left, right = [scored[prefix + a] for a in row["contrast"].split("-")]
        complete = left["execution_valid"] and right["execution_valid"]
        assert row["complete"] == complete
        if not complete:
            assert row["macro_f1_delta"] is None
            continue
        assert row["macro_f1_delta"] == left["query"]["macro_f1"] - right["query"]["macro_f1"]
        pd = {s: left["query"]["participants"][s] - right["query"]["participants"][s] for s in left["query"]["participants"]}
        assert row["participant_deltas"] == pd and row["participant_equal_mean_delta"] == mean(pd.values())
        assert row["participant_wins"] == sum(d > 1e-12 for d in pd.values())
        assert row["participant_ties"] == sum(abs(d) <= 1e-12 for d in pd.values())
        assert row["participant_losses"] == sum(d < -1e-12 for d in pd.values())
    for row in analysis["summaries"]:
        selected = [r for r in analysis["contrasts"] if all(r[k] == row[k] for k in ("model", "regime", "contrast"))]
        assert len(selected) == row["planned"] == 3
        deltas = [r["macro_f1_delta"] for r in selected if r["complete"]]
        assert row["complete"] == len(deltas) and row["mean_delta"] == (mean(deltas) if deltas else None)
    result = {"passed": True, "model_calls": 0, "fits": 0, "candidate_executions": 0,
              "requests": 48, "assembled_streams": assembled, "length_terminations": length_terminations,
              "valid_programs": sum(r["execution_valid"] for r in analysis["outputs"]),
              "prediction_sets": prediction_sets, "participant_disjoint": True, "query_labels_absent": True,
              "all_final_scoring_after_calls": True, "source_files": 360, "no_performance_admission": True,
              "rows": expected_rows, "source_hashes": initial["source_hashes"],
              "analysis_sha256": data.sha(OUT / "analysis.json"), "runs_sha256": data.sha(OUT / "runs.jsonl"),
              "audit_script_sha256": data.sha(Path(__file__))}
    data.write(data.OUT / "independent_audit.json", result)
    print(json.dumps({k: v for k, v in result.items() if k != "source_hashes"}))


if __name__ == "__main__":
    main()
