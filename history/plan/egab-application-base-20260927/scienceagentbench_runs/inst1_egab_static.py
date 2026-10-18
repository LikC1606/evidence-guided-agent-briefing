import argparse
from pathlib import Path

import pandas as pd
from deepchem.data import CSVLoader
from deepchem.models import MultitaskClassifier


LABEL_COLUMNS = ["FDA_APPROVED", "CT_TOX"]
DEFAULT_DATASET_DIR = Path("benchmark/datasets/clintox")
DEFAULT_OUTPUT_PATH = Path("pred_results/clintox_test_pred.csv")


def train_and_predict(dataset_dir: Path) -> pd.DataFrame:
    train_path = dataset_dir / "clintox_train.csv"
    test_path = dataset_dir / "clintox_test.csv"
    if not train_path.exists() or not test_path.exists():
        raise FileNotFoundError(f"Expected ClinTox files at {train_path} and {test_path}")

    loader = CSVLoader(
        tasks=LABEL_COLUMNS,
        feature_field="smiles",
        featurizer="ecfp",
    )
    train_dataset = loader.create_dataset(str(train_path))
    test_dataset = loader.create_dataset(str(test_path))

    model = MultitaskClassifier(
        n_tasks=len(LABEL_COLUMNS),
        n_features=1024,
        layer_sizes=[1000],
    )
    model.fit(train_dataset)

    predictions = model.predict(test_dataset)
    if predictions.ndim == 3:
        probabilities = predictions[:, :, 1]
    else:
        probabilities = predictions[:, 1::2]

    smiles = pd.read_csv(test_path)["smiles"]
    return pd.DataFrame(
        {
            "smiles": smiles,
            "FDA_APPROVED_probability": probabilities[:, 0],
            "CT_TOX_probability": probabilities[:, 1],
        }
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset-dir", type=Path, default=DEFAULT_DATASET_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    args = parser.parse_args()

    args.output.parent.mkdir(parents=True, exist_ok=True)
    predictions = train_and_predict(args.dataset_dir)
    predictions.to_csv(args.output, index=False)
    print(f"Wrote {len(predictions)} predictions to {args.output}")


if __name__ == "__main__":
    main()