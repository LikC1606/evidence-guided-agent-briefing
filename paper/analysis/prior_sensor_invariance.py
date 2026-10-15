"""Prospective admission of sensor-coordinate representation tasks."""

import argparse
import hashlib
import io
import json
from pathlib import Path
import time
import urllib.request
import zipfile

import numpy as np
from scipy.spatial.transform import Rotation
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score


REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "paper/analysis/results/prior_sensor_invariance_raw"
PROTOCOL = REPO / "docs/prior-sensor-invariance-protocol.md"
URL = "https://archive.ics.uci.edu/static/public/240/human+activity+recognition+using+smartphones.zip"
METADATA_URL = "https://archive.ics.uci.edu/api/dataset?id=240"
PARTICIPANTS = {
    "train": [1, 3, 5, 6, 7, 8, 11, 14, 15, 16],
    "validation": [17, 19, 21, 22],
    "query": [23, 25, 26, 27, 28, 29, 30],
}
CHANNELS = [
    "body_acc_x", "body_acc_y", "body_acc_z",
    "body_gyro_x", "body_gyro_y", "body_gyro_z",
    "total_acc_x", "total_acc_y", "total_acc_z",
]
CLASSIFIER = dict(
    n_estimators=160, min_samples_leaf=2, max_features=1.0,
    random_state=611203, n_jobs=1,
)
POLICIES = ("axis", "magnitude", "gram", "union")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def source_hashes():
    return {str(p.relative_to(REPO)): sha(p) for p in (Path(__file__), PROTOCOL)}


def bounded_get(url, limit):
    with urllib.request.urlopen(url, timeout=120) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Acquisition byte bound exceeded")
    return data


def dataset_archive():
    with zipfile.ZipFile(OUT / "uci_har.zip") as outer:
        if "UCI HAR Dataset.zip" in outer.namelist():
            return zipfile.ZipFile(io.BytesIO(outer.read("UCI HAR Dataset.zip")))
    return zipfile.ZipFile(OUT / "uci_har.zip")


def acquire():
    OUT.mkdir(parents=True, exist_ok=True)
    if (OUT / "admission_design.json").exists():
        raise RuntimeError("Do not replace an existing admission design")
    archive = OUT / "uci_har.zip"
    if not archive.exists():
        archive.write_bytes(bounded_get(URL, 80 * 1024**2))
    metadata_path = OUT / "uci_metadata.json"
    if not metadata_path.exists():
        metadata_path.write_bytes(bounded_get(METADATA_URL, 256 * 1024))
    metadata = json.loads(metadata_path.read_text())["data"]
    assert metadata["uci_id"] == 240 and metadata["num_instances"] == 10299
    assert "30 volunteers" in metadata["additional_info"]["summary"]
    with zipfile.ZipFile(archive) as outer:
        assert outer.testzip() is None
    with dataset_archive() as handle:
        bad = handle.testzip()
        assert bad is None, bad
        readme = handle.read("UCI HAR Dataset/README.txt")
        (OUT / "source_README.txt").write_bytes(readme)
        features = handle.read("UCI HAR Dataset/features_info.txt")
        (OUT / "source_features_info.txt").write_bytes(features)
    design = {
        "frozen_at": time.time(), "stage": "admission_before_numeric_extraction",
        "source_hashes": source_hashes(), "archive_url": URL,
        "metadata_url": METADATA_URL, "archive_sha256": sha(archive),
        "metadata_sha256": sha(metadata_path), "zip_crc_passed": True,
        "participants": PARTICIPANTS, "sampling_stride": 6,
        "rotation_seeds": {"validation": 611201, "query": 611202},
        "classifier": CLASSIFIER, "policies": POLICIES,
        "primary_endpoint": "macro_f1",
        "representativeness": "Authored coordinate perturbations of public recordings",
    }
    write_json(OUT / "admission_design.json", design)
    print(json.dumps({"stage": "acquired_and_frozen", "archive_bytes": archive.stat().st_size,
                      "zip_crc_passed": True, "model_calls": 0}), flush=True)


def verify():
    design = json.loads((OUT / "admission_design.json").read_text())
    assert design["source_hashes"] == source_hashes(), "Admission sources changed"
    assert design["archive_sha256"] == sha(OUT / "uci_har.zip")
    assert design["metadata_sha256"] == sha(OUT / "uci_metadata.json")
    return design


def selected_indices(labels, subjects, requested):
    rows = []
    for participant in requested:
        for label in range(1, 7):
            matching = np.flatnonzero((subjects == participant) & (labels == label))
            assert len(matching)
            rows.extend(matching[::6].tolist())
    return np.asarray(rows, dtype=np.int64)


def rotate(windows, seed):
    matrices = Rotation.random(len(windows), random_state=seed).as_matrix()
    assert np.allclose(np.linalg.det(matrices), 1.0, atol=1e-12)
    vectors = windows.reshape(len(windows), 128, 3, 3)
    transformed = np.einsum("ntgj,nij->ntgi", vectors, matrices)
    return transformed.reshape(windows.shape), matrices


def prepare():
    verify()
    assert not (OUT / "assets.npz").exists(), "Do not overwrite extracted arrays"
    with dataset_archive() as handle:
        def array(name, dtype=float):
            return np.loadtxt(io.BytesIO(handle.read("UCI HAR Dataset/train/" + name)),
                              dtype=dtype)
        signals = np.stack([
            array("Inertial Signals/" + channel + "_train.txt") for channel in CHANNELS
        ], axis=-1)
        labels = array("y_train.txt", np.int64)
        subjects = array("subject_train.txt", np.int64)
    assert signals.shape == (7352, 128, 9)
    assert np.isfinite(signals).all()
    assets, summary, used = {}, {}, set()
    for stage, participants in PARTICIPANTS.items():
        indices = selected_indices(labels, subjects, participants)
        assert not set(indices) & used
        used.update(indices)
        assets[stage + "_x"] = signals[indices]
        assets[stage + "_y"] = labels[indices]
        assets[stage + "_subject"] = subjects[indices]
        assets[stage + "_source_index"] = indices
        if stage != "train":
            transformed, matrices = rotate(signals[indices], 611201 if stage == "validation" else 611202)
            assets[stage + "_rotated_x"] = transformed
            assets[stage + "_rotation"] = matrices
        summary[stage] = {"rows": len(indices), "subjects": participants,
                          "class_counts": {str(c): int(np.sum(labels[indices] == c)) for c in range(1, 7)}}
    np.savez_compressed(OUT / "assets.npz", **assets)
    write_json(OUT / "input_manifest.json", {
        "admission_design_sha256": sha(OUT / "admission_design.json"),
        "assets_sha256": sha(OUT / "assets.npz"), "summary": summary,
        "generated_worker_permissions": "No query labels or source archive path",
    })
    print(json.dumps({"stage": "prepared", "rows": {s: v["rows"] for s, v in summary.items()},
                      "model_calls": 0}), flush=True)


def temporal_statistics(series):
    assert series.ndim == 3
    time_stats = [
        np.mean(series, axis=1), np.std(series, axis=1), np.min(series, axis=1),
        np.max(series, axis=1), np.median(series, axis=1),
        np.sqrt(np.mean(series**2, axis=1)),
        np.mean(np.abs(np.diff(series, axis=1)), axis=1),
    ]
    spectrum = np.abs(np.fft.rfft(series - series.mean(axis=1, keepdims=True), axis=1))**2
    bands = [(1, 4), (4, 9), (9, 17), (17, 65)]
    time_stats.extend(np.mean(spectrum[:, lo:hi], axis=1) for lo, hi in bands)
    return np.concatenate(time_stats, axis=1)


def features(windows, policy):
    windows = np.asarray(windows, dtype=np.float64)
    if policy == "axis":
        return temporal_statistics(windows)
    body, omega, total = [windows[:, :, k:k + 3] for k in (0, 3, 6)]
    gravity = total - body
    vectors = np.stack([body, omega, total, gravity], axis=2)
    if policy == "magnitude":
        return temporal_statistics(np.linalg.norm(vectors, axis=3))
    if policy == "gram":
        products = np.einsum("ntic,ntjc->ntij", vectors, vectors)
        i, j = np.triu_indices(4)
        return temporal_statistics(products[:, :, i, j])
    if policy == "union":
        return np.concatenate([features(windows, "axis"), features(windows, "gram")], axis=1)
    raise ValueError(policy)


def score(labels, prediction):
    return {
        "macro_f1": float(f1_score(labels, prediction, labels=range(1, 7), average="macro")),
        "accuracy": float(accuracy_score(labels, prediction)),
        "confusion": confusion_matrix(labels, prediction, labels=range(1, 7)).tolist(),
    }


def references():
    verify()
    manifest = json.loads((OUT / "input_manifest.json").read_text())
    assert sha(OUT / "assets.npz") == manifest["assets_sha256"]
    assert not (OUT / "admission_result.json").exists(), "Do not rescore admission"
    arrays = np.load(OUT / "assets.npz", allow_pickle=False)
    outputs, audit = {}, {}
    predictions = {}
    for policy in POLICIES:
        train = features(arrays["train_x"], policy)
        if policy in ("magnitude", "gram"):
            a = features(arrays["validation_x"], policy)
            b = features(arrays["validation_rotated_x"], policy)
            error = float(np.max(np.abs(a - b)))
            assert np.allclose(a, b, rtol=1e-9, atol=1e-8), (policy, error)
            audit[policy] = {"max_rotation_feature_difference": error}
        model = ExtraTreesClassifier(**CLASSIFIER).fit(train, arrays["train_y"])
        outputs[policy] = {"feature_count": train.shape[1], "regimes": {}}
        for regime in ("native", "rotated"):
            metrics = {}
            for stage in ("validation", "query"):
                name = stage + ("_rotated_x" if regime == "rotated" else "_x")
                pred = model.predict(features(arrays[name], policy))
                predictions[policy + "_" + regime + "_" + stage] = pred
                metrics[stage] = score(arrays[stage + "_y"], pred)
            outputs[policy]["regimes"][regime] = metrics
        print(json.dumps({"reference": policy, "features": train.shape[1],
                          "query_f1": {r: outputs[policy]["regimes"][r]["query"]["macro_f1"]
                                       for r in ("native", "rotated")}}), flush=True)
    np.savez_compressed(OUT / "reference_predictions.npz", **predictions)
    gap = outputs["gram"]["regimes"]["rotated"]["query"]["macro_f1"] - outputs["axis"]["regimes"]["rotated"]["query"]["macro_f1"]
    result = {
        "status": "admitted_for_development" if gap >= .05 else "closed_no_meaningful_gap",
        "admission_design_sha256": sha(OUT / "admission_design.json"),
        "assets_sha256": sha(OUT / "assets.npz"),
        "predictions_sha256": sha(OUT / "reference_predictions.npz"),
        "references": outputs, "invariance_audit": audit, "rotated_gram_minus_axis": gap,
        "fits": 4, "model_calls": 0, "independent_scientific_task_families": 1,
        "limitation": "Development admission, not agent evidence or held-out confirmation",
    }
    write_json(OUT / "admission_result.json", result)
    print(json.dumps({"stage": "reference_complete", "status": result["status"],
                      "rotated_gram_minus_axis_f1": gap, "model_calls": 0}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("acquire", "prepare", "references"))
    action = parser.parse_args().action
    globals()[action]()
