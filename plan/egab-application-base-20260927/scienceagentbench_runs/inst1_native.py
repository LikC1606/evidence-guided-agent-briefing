from __future__ import annotations

import csv
import gzip
import io
import urllib.request
from pathlib import Path

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.multioutput import MultiOutputClassifier


DATA_DIR = Path("benchmark/datasets/clintox")
OUTPUT_PATH = Path("pred_results/clintox_test_pred.csv")
CANONICAL_URL = "https://deepchemdata.s3-us-west-1.amazonaws.com/datasets/clintox.csv.gz"
RANDOM_STATE = 42


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def load_local_data() -> tuple[list[dict[str, str]], list[dict[str, str]]] | None:
    train_path = DATA_DIR / "clintox_train.csv"
    test_path = DATA_DIR / "clintox_test.csv"
    if train_path.exists() and test_path.exists():
        return read_csv(train_path), read_csv(test_path)
    return None


def download_canonical_data() -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    with urllib.request.urlopen(CANONICAL_URL) as response:
        rows = list(csv.DictReader(io.StringIO(gzip.decompress(response.read()).decode())))

    rng = np.random.default_rng(RANDOM_STATE)
    indices = rng.permutation(len(rows))
    test_size = int(np.ceil(0.1 * len(rows)))
    test_indices = set(indices[:test_size].tolist())
    train = [row for index, row in enumerate(rows) if index not in test_indices]
    test = [row for index, row in enumerate(rows) if index in test_indices]
    return train, test


def train_and_predict(
    train_rows: list[dict[str, str]], test_rows: list[dict[str, str]]
) -> np.ndarray:
    train_smiles = [row["smiles"] for row in train_rows]
    test_smiles = [row["smiles"] for row in test_rows]
    labels = np.array(
        [[int(row["FDA_APPROVED"]), int(row["CT_TOX"])] for row in train_rows],
        dtype=np.int64,
    )

    vectorizer = TfidfVectorizer(analyzer="char", ngram_range=(2, 5), sublinear_tf=True)
    train_features = vectorizer.fit_transform(train_smiles)
    test_features = vectorizer.transform(test_smiles)

    model = MultiOutputClassifier(
        RandomForestClassifier(
            n_estimators=500,
            class_weight="balanced_subsample",
            n_jobs=-1,
            random_state=RANDOM_STATE,
        )
    )
    model.fit(train_features, labels)
    return np.column_stack(
        [estimator.predict_proba(test_features)[:, 1] for estimator in model.estimators_]
    )


def main() -> None:
    data = load_local_data() or download_canonical_data()
    train_rows, test_rows = data
    probabilities = train_and_predict(train_rows, test_rows)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_PATH.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["smiles", "FDA_APPROVED_probability", "CT_TOX_probability"])
        for row, probability in zip(test_rows, probabilities):
            writer.writerow([row["smiles"], f"{probability[0]:.6f}", f"{probability[1]:.6f}"])


if __name__ == "__main__":
    main()