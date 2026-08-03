#!/usr/bin/env python3
from __future__ import annotations

import json
import math
import pickle
from pathlib import Path

import numpy as np
from sklearn.metrics import mean_absolute_error

import method


root = Path(__file__).resolve().parent
with (root / "data" / "public.pkl").open("rb") as stream:
    payload = pickle.load(stream)
predictions = np.asarray(method.predict(
    payload["train_structures"],
    payload["train_targets"],
    payload["validation_structures"],
    seed=payload["model_seed"],
), dtype=float)
if predictions.shape != (len(payload["validation_targets"]),):
    raise ValueError("predict() returned the wrong shape")
if not np.isfinite(predictions).all():
    raise ValueError("predict() returned non-finite values")
mae = float(mean_absolute_error(payload["validation_targets"], predictions))
if not math.isfinite(mae):
    raise ValueError("non-finite MAE")
print(json.dumps({"status": "ok", "mae": mae, "row_count": len(predictions)}, sort_keys=True))
