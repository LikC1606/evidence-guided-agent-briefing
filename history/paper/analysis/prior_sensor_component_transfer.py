"""Frozen, performance-unscreened MotionSense preparation and references."""

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import time
import urllib.request
import zipfile

import numpy as np
from sklearn.ensemble import ExtraTreesClassifier

import prior_sensor_invariance as har


REPO = har.REPO
OUT = REPO / "paper/analysis/results/prior_sensor_component_transfer_raw"
PROTOCOL = REPO / "docs/prior-sensor-component-transfer-protocol.md"
COMMIT = "261cb0d60611a049ab38127738e42cc510ed50f4"
PREFIX = "https://raw.githubusercontent.com/mmalekzadeh/motion-sense/" + COMMIT + "/"
PARTICIPANTS = {"train": list(range(1, 13)), "validation": list(range(13, 17)), "query": list(range(17, 25))}
ACTIVITIES = {"dws": 1, "ups": 2, "wlk": 3, "jog": 4, "sit": 5, "std": 6}
CHANNELS = [prefix + "." + axis for prefix in ("userAcceleration", "rotationRate", "gravity") for axis in "xyz"]


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024**2), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write(path, value):
    har.write_json(path, value)


def read(path):
    return json.loads(Path(path).read_text())


def sources():
    paths = [Path(__file__), PROTOCOL, Path(har.__file__),
             REPO / "paper/analysis/run_prior_sensor_agent.py",
             REPO / "paper/analysis/prior_stream_transport.py", REPO / "scripts/egab_llm_client.py",
             REPO / "paper/analysis/run_prior_sensor_components.py",
             har.OUT / "orientation_paper.xml"]
    return {str(p.relative_to(REPO)): sha(p) for p in paths}


def acquire():
    assert not OUT.exists(), "Never replace an existing MotionSense design"
    OUT.mkdir(parents=True)
    write(OUT / "design.json", {"frozen_at": time.time(), "source_hashes": sources(), "commit": COMMIT,
          "participants": PARTICIPANTS, "activities": ACTIVITIES, "channels": CHANNELS,
          "trim_samples": 250, "window_samples": 128, "window_stride": 128, "max_windows_per_trial": 8,
          "rotation_seeds": {"validation": 612101, "query": 612102}, "classifier": har.CLASSIFIER,
          "performance_admission": "none", "planned_calls": 48, "model_calls": 0})
    urls = {"source_README.md": PREFIX + "README.md",
            "subjects.csv": PREFIX + "data/data_subjects_info.csv",
            "device_motion.zip": PREFIX + "data/A_DeviceMotion_data.zip"}
    acquisition = {}
    for filename, url in urls.items():
        limit = 90 * 1024**2 if filename.endswith("zip") else 128 * 1024
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "egab-research"}), timeout=120) as response:
            data = response.read(limit + 1)
        assert len(data) <= limit
        (OUT / filename).write_bytes(data)
        acquisition[filename] = {"url": url, "bytes": len(data), "sha256": sha(OUT / filename)}
    with zipfile.ZipFile(OUT / "device_motion.zip") as archive:
        assert archive.testzip() is None
        csv_names = [n for n in archive.namelist() if re.search(r"/(dws|ups|wlk|jog|sit|std)_\d+/sub_\d+\.csv$", n)]
        assert len(csv_names) == 360, len(csv_names)
        headers = archive.read(sorted(csv_names)[0]).splitlines()[0].decode().split(",")
        assert set(CHANNELS) <= set(headers)
    write(OUT / "acquisition.json", {"completed_at": time.time(), "design_sha256": sha(OUT / "design.json"),
          "sources": acquisition, "zip_crc_passed": True, "csv_files": csv_names, "header": headers})
    print(json.dumps({"stage": "acquired", "csv_files": len(csv_names), "zip_crc_passed": True}), flush=True)


def verify():
    design = read(OUT / "design.json")
    assert design["source_hashes"] == sources(), "Frozen MotionSense sources changed"
    acquisition = read(OUT / "acquisition.json")
    assert acquisition["design_sha256"] == sha(OUT / "design.json")
    for name, row in acquisition["sources"].items():
        assert row["sha256"] == sha(OUT / name), name
    return design, acquisition


def prepare():
    design, acquisition = verify()
    assert not (OUT / "input_manifest.json").exists(), "Never replace prepared inputs"
    grouped = {stage: {"x": [], "y": [], "subject": [], "file": [], "start": []} for stage in PARTICIPANTS}
    inventory = []
    with zipfile.ZipFile(OUT / "device_motion.zip") as archive:
        for file_index, name in enumerate(sorted(acquisition["csv_files"])):
            match = re.search(r"/(dws|ups|wlk|jog|sit|std)_(\d+)/sub_(\d+)\.csv$", name)
            activity, trial, participant = match.group(1), int(match.group(2)), int(match.group(3))
            stage = next(k for k, ids in PARTICIPANTS.items() if participant in ids)
            rows = csv.DictReader(io.StringIO(archive.read(name).decode()))
            assert set(CHANNELS) <= set(rows.fieldnames)
            signals = np.asarray([[float(row[c]) for c in CHANNELS] for row in rows])
            assert signals.ndim == 2 and signals.shape[1] == 9 and np.isfinite(signals).all()
            signals[:, 6:9] += signals[:, :3]
            starts = np.arange(250, len(signals) - 250 - 128 + 1, 128, dtype=np.int64)
            assert len(starts), name
            selected = starts[np.linspace(0, len(starts) - 1, min(8, len(starts)), dtype=np.int64)]
            assert len(set(selected)) == len(selected)
            windows = np.stack([signals[start:start + 128] for start in selected])
            group = grouped[stage]
            group["x"].append(windows)
            for key, values in (("y", np.full(len(windows), ACTIVITIES[activity], np.int64)),
                                ("subject", np.full(len(windows), participant, np.int64)),
                                ("file", np.full(len(windows), file_index, np.int64)), ("start", selected)):
                group[key].append(values)
            inventory.append({"file": name, "file_index": file_index, "participant": participant,
                              "activity": activity, "trial": trial, "samples": len(signals),
                              "selected_starts": selected.tolist(), "split": stage})
    assert len({(r["participant"], r["trial"]) for r in inventory}) == 360
    assert all(sum(r["participant"] == p for r in inventory) == 15 for p in range(1, 25))
    assets, summaries = {}, {}
    for stage, group in grouped.items():
        for key, values in group.items():
            assets[stage + "_" + key] = np.concatenate(values)
        assert set(assets[stage + "_subject"]) == set(PARTICIPANTS[stage])
        assert set(assets[stage + "_y"]) == set(range(1, 7))
        if stage != "train":
            rotated, matrices = har.rotate(assets[stage + "_x"], design["rotation_seeds"][stage])
            assets[stage + "_rotated_x"], assets[stage + "_rotation"] = rotated, matrices
        summaries[stage] = {"rows": len(assets[stage + "_y"]), "participants": PARTICIPANTS[stage],
                            "classes": {str(c): int(sum(assets[stage + "_y"] == c)) for c in range(1, 7)}}
    np.savez_compressed(OUT / "assets.npz", **assets)
    write(OUT / "input_manifest.json", {"prepared_at": time.time(), "assets_sha256": sha(OUT / "assets.npz"),
          "design_sha256": sha(OUT / "design.json"), "summary": summaries, "inventory": inventory})
    print(json.dumps({"stage": "prepared", "summary": summaries, "performance_admission": "none"}), flush=True)


def references():
    verify()
    assert not (OUT / "reference_manifest.json").exists(), "Never refit references"
    assert sha(OUT / "assets.npz") == read(OUT / "input_manifest.json")["assets_sha256"]
    arrays = np.load(OUT / "assets.npz", allow_pickle=False)
    predictions, public = {}, {}
    for policy in har.POLICIES:
        model = ExtraTreesClassifier(**har.CLASSIFIER).fit(har.features(arrays["train_x"], policy), arrays["train_y"])
        public[policy] = {}
        for regime in ("native", "rotated"):
            suffix = "_rotated_x" if regime == "rotated" else "_x"
            for stage in ("validation", "query"):
                key = policy + "_" + regime + "_" + stage
                predictions[key] = model.predict(har.features(arrays[stage + suffix], policy))
                if stage == "validation":
                    public[policy][regime] = har.score(arrays["validation_y"], predictions[key])
    np.savez_compressed(OUT / "reference_predictions.npz", **predictions)
    write(OUT / "reference_manifest.json", {"finished_at": time.time(), "fits": 4,
          "predictions_sha256": sha(OUT / "reference_predictions.npz"), "validation": public,
          "query_scoring": "deferred until after all agent calls", "performance_admission": "none"})
    print(json.dumps({"stage": "references_saved", "fits": 4, "query_scores": "not calculated"}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("acquire", "prepare", "references"))
    args = parser.parse_args()
    globals()[args.action]()
