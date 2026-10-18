import argparse
from pathlib import Path

import pandas as pd
from deepchem.data import CSVLoader
from deepchem.models import MultitaskClassifier


LABEL_COLUMNS = ["FDA_APPROVED", "CT_TOX"]
DEFAULT_DATASET_DIR = Path("benchmark/datasets/clintox")
DEFAULT_OUTPUT_PATH = Path("pred_results/clintox_test_pred.csv")


def train_and_predict(dataset_dir: Path, output_path: Path) -> pd.DataFrame:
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
    model.fit(train_dataset, nb_epoch=10)

    predictions = model.predict(test_dataset)
    probabilities = predictions[:, :, 1]

    test_smiles = pd.read_csv(test_path)["smiles"]
    result = pd.DataFrame(
        {
            "smiles": test_smiles,
            "FDA_APPROVED_probability": probabilities[:, 0],
            "CT_TOX_probability": probabilities[:, 1],
        }
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(output_path, index=False)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset-dir", type=Path, default=DEFAULT_DATASET_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    args = parser.parse_args()

    result = train_and_predict(args.dataset_dir, args.output)
    print(f"Wrote {len(result)} predictions to {args.output}")


if __name__ == "__main__":
    main()