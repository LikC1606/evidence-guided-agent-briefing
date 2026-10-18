"""Reconstruct sensor data, shared-state prompts, SSE replies, and endpoints."""

import hashlib
import io
import json
from pathlib import Path
import zipfile

import numpy as np
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score


REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "paper/analysis/results/prior_sensor_invariance_raw"
AGENT = OUT / "agent"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(path):
    return json.loads(Path(path).read_text())


def records(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines()]


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def checked_metric(y, prediction, expected):
    assert prediction.shape == y.shape and np.isfinite(prediction).all()
    assert set(prediction).issubset(set(range(1, 7)))
    macro = f1_score(y, prediction, labels=list(range(1, 7)), average="macro")
    assert abs(macro - expected["macro_f1"]) < 1e-12
    assert abs(accuracy_score(y, prediction) - expected["accuracy"]) < 1e-12
    assert confusion_matrix(y, prediction, labels=range(1, 7)).tolist() == expected["confusion"]


def admission():
    design, manifest, result = [load(OUT / name) for name in (
        "admission_design.json", "input_manifest.json", "admission_result.json")]
    for name, expected in design["source_hashes"].items():
        assert sha(REPO / name) == expected
    assert design["archive_sha256"] == sha(OUT / "uci_har.zip")
    assert design["metadata_sha256"] == sha(OUT / "uci_metadata.json")
    assert manifest["assets_sha256"] == result["assets_sha256"] == sha(OUT / "assets.npz")
    assert manifest["admission_design_sha256"] == result["admission_design_sha256"] == sha(OUT / "admission_design.json")
    arrays = np.load(OUT / "assets.npz", allow_pickle=False)
    with zipfile.ZipFile(OUT / "uci_har.zip") as outer:
        assert outer.testzip() is None
        inner_bytes = outer.read("UCI HAR Dataset.zip")
    with zipfile.ZipFile(io.BytesIO(inner_bytes)) as handle:
        assert handle.testzip() is None
        prefix = "UCI HAR Dataset/train/"
        def read(name, dtype=float):
            return np.loadtxt(io.BytesIO(handle.read(prefix + name)), dtype=dtype)
        labels, subjects = read("y_train.txt", np.int64), read("subject_train.txt", np.int64)
        channels = (
            "body_acc_x", "body_acc_y", "body_acc_z", "body_gyro_x", "body_gyro_y",
            "body_gyro_z", "total_acc_x", "total_acc_y", "total_acc_z")
        original = np.stack([read("Inertial Signals/" + c + "_train.txt") for c in channels], axis=-1)
        test_subjects = np.loadtxt(io.BytesIO(handle.read("UCI HAR Dataset/test/subject_test.txt")), dtype=int)
    seen = set()
    participants = set()
    for split in ("train", "validation", "query"):
        requested = design["participants"][split]
        assert not participants & set(requested)
        participants.update(requested)
        expected_indices = []
        for subject in requested:
            for label in range(1, 7):
                expected_indices.extend(np.where((subjects == subject) & (labels == label))[0][::6].tolist())
        indices = arrays[split + "_source_index"]
        assert indices.tolist() == expected_indices
        assert not seen & set(indices)
        seen.update(indices)
        assert np.array_equal(original[indices], arrays[split + "_x"])
        assert np.array_equal(labels[indices], arrays[split + "_y"])
        assert np.array_equal(subjects[indices], arrays[split + "_subject"])
        if split == "train":
            continue
        matrices = arrays[split + "_rotation"]
        identity = matrices @ np.transpose(matrices, (0, 2, 1))
        assert np.allclose(identity, np.eye(3), atol=1e-12)
        assert np.allclose(np.linalg.det(matrices), 1.0, atol=1e-12)
        before = arrays[split + "_x"].reshape(-1, 128, 3, 3)
        after = arrays[split + "_rotated_x"].reshape(-1, 128, 3, 3)
        for group in range(3):
            reconstructed = np.matmul(before[:, :, group], np.transpose(matrices, (0, 2, 1)))
            assert np.allclose(reconstructed, after[:, :, group], atol=1e-12)
        assert np.allclose(np.linalg.norm(before, axis=-1), np.linalg.norm(after, axis=-1), atol=1e-12)
        for left in range(3):
            for right in range(left, 3):
                assert np.allclose((before[:, :, left] * before[:, :, right]).sum(axis=-1),
                                   (after[:, :, left] * after[:, :, right]).sum(axis=-1), atol=1e-12)
    assert not participants & set(test_subjects), "Reserved official test subjects used"
    reference = np.load(OUT / "reference_predictions.npz", allow_pickle=False)
    assert result["predictions_sha256"] == sha(OUT / "reference_predictions.npz")
    assert len(reference.files) == 16
    for policy, row in result["references"].items():
        for regime in ("native", "rotated"):
            for split in ("validation", "query"):
                checked_metric(arrays[split + "_y"], reference[policy + "_" + regime + "_" + split],
                               row["regimes"][regime][split])
    return arrays, {"zip_crc_passed": True, "participant_disjoint": True,
                    "reserved_test_subjects_unused": True, "prediction_sets": 16}


def agent(arrays):
    initial, revision, analysis = [load(AGENT / name) for name in (
        "initial_manifest.json", "revision_manifest.json", "analysis.json")]
    for name, expected in initial["source_hashes"].items():
        assert sha(REPO / name) == expected
    assert initial["source_hashes"] == revision["source_hashes"]
    assert initial["materials"]["C"].startswith(initial["materials"]["M"] + "\n\n")
    inputs = np.load(AGENT / "worker_inputs.npz", allow_pickle=False)
    assert sha(AGENT / "worker_inputs.npz") == initial["worker_inputs_sha256"]
    assert set(inputs.files) == {
        "train_x", "train_y", "validation_x", "validation_y",
        "validation_rotated_x", "query_x", "query_rotated_x"}
    for name in inputs.files:
        assert np.array_equal(inputs[name], arrays[name])
    cells = {c["cell_id"]: c for c in initial["cells"] + revision["cells"]}
    started = records(AGENT / "started.jsonl")
    runs = records(AGENT / "runs.jsonl")
    assert len(cells) == len(started) == len(runs) == 40
    assert len({r["cell_id"] for r in runs}) == 40
    assert {r["cell_id"] for r in started} == set(cells) == {r["cell_id"] for r in runs}
    assert analysis["runs_sha256"] == sha(AGENT / "runs.jsonl")
    prefix = (AGENT / "runs.jsonl").read_bytes().splitlines(keepends=True)[:8]
    assert hashlib.sha256(b"".join(prefix)).hexdigest() == revision["initial_runs_sha256"]
    lookup = {r["cell_id"]: r for r in runs}
    scored = {r["cell_id"]: r for r in analysis["outputs"]}
    assert analysis["analyzed_at"] >= max(r["ended_at"] for r in runs)
    assert max(lookup[c["cell_id"]]["ended_at"] for c in initial["cells"]) <= revision["frozen_at"]
    assert min(lookup[c["cell_id"]]["began_at"] for c in revision["cells"]) >= revision["frozen_at"]
    for parent in initial["cells"]:
        branches = [c for c in revision["cells"] if c["parent"] == parent["cell_id"]]
        assert len(branches) == 4 and {c["arm"] for c in branches} == {"N", "B", "M", "C"}
        surfaces = [c["payload"]["messages"][1]["content"].split("\n\nOptional prior material:", 1)[0]
                    .split("\n\nRevise", 1)[0] for c in branches]
        assert len(set(surfaces)) == 1, "Branch task/code/feedback differs"
        for branch in branches:
            assert branch["payload"]["model"] == parent["model"]
            assert branch["payload"]["max_tokens"] == parent["payload"]["max_tokens"]
            assert branch["payload"]["temperature"] == parent["payload"]["temperature"]
            material = initial["materials"][branch["arm"]]
            if material:
                text = branch["payload"]["messages"][1]["content"]
                assert text.split("\n\nOptional prior material:\n", 1)[1].split("\n\nRevise", 1)[0] == material
    assembled, predictions = 0, 0
    for cell_id, cell in cells.items():
        run = lookup[cell_id]
        assert digest(cell["payload"]) == cell["payload_sha256"] == run["payload_sha256"]
        assert next(r["payload_sha256"] for r in started if r["cell_id"] == cell_id) == cell["payload_sha256"]
        reply = run["reply"]
        content, reasoning = [], []
        for event in reply["stream_events"]:
            for choice in event.get("body", {}).get("choices", []):
                delta = choice.get("delta") or {}
                content.append(delta.get("content") or "")
                reasoning.append(delta.get("reasoning_content") or delta.get("reasoning") or "")
        assert "".join(content) == reply["text"] == reply["body"]["choices"][0]["message"]["content"]
        assert "".join(reasoning) == reply["body"]["choices"][0]["message"]["reasoning_content"]
        if reply["status"] == "response":
            assert reply["terminal_done"] and reply["stream_events"][-1]["terminal"] == "[DONE]"
        assembled += 1
        if run["stage"] == "revision":
            parent = lookup[cell["parent"]]
            text = cell["payload"]["messages"][1]["content"]
            assert (parent["code"] or "[No complete program]") in text
            block = text.split("Shared public execution feedback:\n", 1)[1]
            block = block.split("\n\nOptional prior material:", 1)[0].split("\n\nRevise", 1)[0]
            public = json.loads(block)
            assert "query" not in public and "query_prediction_path" not in public
            if parent["evaluation"]["execution_valid"]:
                assert public["validation"] == parent["evaluation"]["validation"]
        ev = run["evaluation"]
        assert scored[cell_id]["execution_valid"] == ev["execution_valid"]
        if not ev["execution_valid"]:
            assert "query" not in scored[cell_id]
            continue
        for split in ("validation", "query"):
            path = AGENT / ev[split + "_prediction_path"]
            assert sha(path) == ev[split + "_prediction_sha256"]
            checked_metric(arrays[split + "_y"], np.load(path, allow_pickle=False), scored[cell_id][split])
            predictions += 1
    for contrast in analysis["contrasts"]:
        model, regime, draw = [contrast[k] for k in ("model", "regime", "draw")]
        left, right = contrast["contrast"].split("-")
        a, b = [scored[f"revision:{model}:{regime}:{draw}:{arm}"] for arm in (left, right)]
        complete = a["execution_valid"] and b["execution_valid"]
        assert contrast["complete"] == complete
        if complete:
            assert abs(contrast["macro_f1_delta"] - (a["query"]["macro_f1"] - b["query"]["macro_f1"])) < 1e-12
        else:
            assert contrast["macro_f1_delta"] is None
    return {"requests": 40, "assembled_streams": assembled, "prediction_sets": predictions,
            "worker_query_labels_absent": True, "final_scoring_after_calls": True}


def main():
    arrays, result = admission()
    if (AGENT / "analysis.json").exists():
        result["agent"] = agent(arrays)
    result.update(passed=True, model_calls=0, fits=0, candidate_execution=0,
                  audit_script_sha256=sha(Path(__file__)),
                  admission_result_sha256=sha(OUT / "admission_result.json"))
    if (AGENT / "analysis.json").exists():
        result["agent_analysis_sha256"] = sha(AGENT / "analysis.json")
    write_path = OUT / ("independent_agent_audit.json" if "agent" in result else "independent_admission_audit.json")
    write_path.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
