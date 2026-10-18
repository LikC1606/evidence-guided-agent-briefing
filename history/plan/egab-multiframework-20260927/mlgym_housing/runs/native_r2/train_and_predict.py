from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


ID_COLUMN = "Id"
TARGET_COLUMN = "SalePrice"
ID_LIKE_CATEGORICAL_COLUMNS = ("MSSubClass", "MoSold", "YrSold")


def load_data(directory: Path):
    train = pd.read_csv(directory / "train.csv")
    test = pd.read_csv(directory / "test.csv")
    return train, test


def build_features(train: pd.DataFrame, test: pd.DataFrame):
    train_features = train.drop(columns=[ID_COLUMN, TARGET_COLUMN])
    test_features = test.drop(columns=[ID_COLUMN])

    categorical_columns = [
        column
        for column in train_features.columns
        if train_features[column].dtype == "object"
        or column in ID_LIKE_CATEGORICAL_COLUMNS
    ]
    numeric_columns = [
        column
        for column in train_features.columns
        if column not in categorical_columns
    ]

    for features in (train_features, test_features):
        features[categorical_columns] = (
            features[categorical_columns]
            .astype(object)
            .where(features[categorical_columns].notna(), "__MISSING__")
        )

    return train_features, test_features, numeric_columns, categorical_columns


def build_model(numeric_columns, categorical_columns) -> Pipeline:
    numeric_pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]
    )
    categorical_pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="most_frequent")),
            (
                "onehot",
                OneHotEncoder(handle_unknown="ignore", sparse_output=False),
            ),
        ]
    )
    preprocessing = ColumnTransformer(
        transformers=[
            ("numeric", numeric_pipeline, numeric_columns),
            ("categorical", categorical_pipeline, categorical_columns),
        ],
        remainder="drop",
        verbose_feature_names_out=False,
    )
    model = ExtraTreesRegressor(
        n_estimators=500,
        min_samples_leaf=2,
        max_features=0.8,
        n_jobs=-1,
        random_state=42,
    )
    return Pipeline(steps=[("preprocess", preprocessing), ("model", model)])


def main() -> None:
    directory = Path(__file__).resolve().parent
    train, test = load_data(directory)
    train_features, test_features, numeric_columns, categorical_columns = (
        build_features(train, test)
    )

    model = build_model(numeric_columns, categorical_columns)
    model.fit(train_features, np.log1p(train[TARGET_COLUMN]))
    predictions = np.maximum(np.expm1(model.predict(test_features)), 0.0)

    submission = pd.DataFrame(
        {
            ID_COLUMN: test[ID_COLUMN],
            TARGET_COLUMN: predictions,
        }
    )
    submission.to_csv(directory / "submission.csv", index=False)


if __name__ == "__main__":
    main()