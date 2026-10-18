"""Preserve the pre-fit extraction stop and freeze a file-length trim amendment."""

import csv
import io
from pathlib import Path
import re
import time
import zipfile

import numpy as np

import prior_sensor_component_transfer as data
import prior_sensor_invariance as har


AMENDMENT = data.REPO / "docs/prior-sensor-component-transfer-extraction-amendment.md"


def main():
    design, acquisition = data.verify()
    assert not (data.OUT / "input_manifest.json").exists()
    assert not (data.OUT / "extraction_amendment.json").exists()
    assert not (data.OUT / "reference_manifest.json").exists() and not (data.OUT / "agent").exists()
    data.write(data.OUT / "extraction_amendment.json", {
        "frozen_at": time.time(), "original_design_sha256": data.sha(data.OUT / "design.json"),
        "source_hashes": {str(p.relative_to(data.REPO)): data.sha(p) for p in (Path(__file__), AMENDMENT)},
        "original_stop": "No eligible window: A_DeviceMotion_data/dws_11/sub_13.csv",
        "original_trim_ineligible_files": 4, "shortest_file_samples": 377,
        "revised_trim": "min(250, floor(file_sample_count/10)) per side",
        "fits_before_amendment": 0, "model_calls_before_amendment": 0,
    })
    grouped = {stage: {"x": [], "y": [], "subject": [], "file": [], "start": []} for stage in data.PARTICIPANTS}
    inventory = []
    with zipfile.ZipFile(data.OUT / "device_motion.zip") as archive:
        for file_index, name in enumerate(sorted(acquisition["csv_files"])):
            match = re.search(r"/(dws|ups|wlk|jog|sit|std)_(\d+)/sub_(\d+)\.csv$", name)
            activity, trial, participant = match.group(1), int(match.group(2)), int(match.group(3))
            stage = next(k for k, ids in data.PARTICIPANTS.items() if participant in ids)
            reader = csv.DictReader(io.StringIO(archive.read(name).decode()))
            assert set(data.CHANNELS) <= set(reader.fieldnames)
            signals = np.asarray([[float(row[c]) for c in data.CHANNELS] for row in reader])
            assert signals.ndim == 2 and signals.shape[1] == 9 and np.isfinite(signals).all()
            signals[:, 6:9] += signals[:, :3]
            trim = min(250, len(signals) // 10)
            starts = np.arange(trim, len(signals) - trim - 128 + 1, 128, dtype=np.int64)
            assert len(starts), name
            selected = starts[np.linspace(0, len(starts) - 1, min(8, len(starts)), dtype=np.int64)]
            assert len(set(selected)) == len(selected)
            windows = np.stack([signals[start:start + 128] for start in selected])
            group = grouped[stage]
            group["x"].append(windows)
            for key, values in (("y", np.full(len(windows), data.ACTIVITIES[activity], np.int64)),
                                ("subject", np.full(len(windows), participant, np.int64)),
                                ("file", np.full(len(windows), file_index, np.int64)), ("start", selected)):
                group[key].append(values)
            inventory.append({"file": name, "file_index": file_index, "participant": participant,
                              "activity": activity, "trial": trial, "samples": len(signals), "trim": trim,
                              "selected_starts": selected.tolist(), "split": stage})
    assert len({(r["participant"], r["trial"]) for r in inventory}) == 360
    assert all(sum(r["participant"] == p for r in inventory) == 15 for p in range(1, 25))
    assets, summaries = {}, {}
    for stage, group in grouped.items():
        for key, values in group.items():
            assets[stage + "_" + key] = np.concatenate(values)
        assert set(assets[stage + "_subject"]) == set(data.PARTICIPANTS[stage])
        assert set(assets[stage + "_y"]) == set(range(1, 7))
        if stage != "train":
            rotated, matrices = har.rotate(assets[stage + "_x"], design["rotation_seeds"][stage])
            assets[stage + "_rotated_x"], assets[stage + "_rotation"] = rotated, matrices
        summaries[stage] = {"rows": len(assets[stage + "_y"]), "participants": data.PARTICIPANTS[stage],
                            "classes": {str(c): int(sum(assets[stage + "_y"] == c)) for c in range(1, 7)}}
    np.savez_compressed(data.OUT / "assets.npz", **assets)
    data.write(data.OUT / "input_manifest.json", {
        "prepared_at": time.time(), "assets_sha256": data.sha(data.OUT / "assets.npz"),
        "design_sha256": data.sha(data.OUT / "design.json"),
        "extraction_amendment_sha256": data.sha(data.OUT / "extraction_amendment.json"),
        "summary": summaries, "inventory": inventory,
    })
    print({"stage": "amended_preparation_complete", "summary": summaries, "excluded_files": 0}, flush=True)


if __name__ == "__main__":
    main()
