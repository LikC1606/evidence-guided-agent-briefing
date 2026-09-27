import csv
import os

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.compose import make_column_selector
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


TARGET = "SalePrice"
RANDOM_STATE = 42


def build_model(random_state):
    numeric_transformer = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]
    )
    categorical_transformer = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="constant", fill_value="__MISSING__")),
            ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]
    )

    preprocessing = ColumnTransformer(
        transformers=[
            ("numeric", numeric_transformer, make_column_selector(dtype_include=np.number)),
            ("categorical", categorical_transformer, make_column_selector(dtype_exclude=np.number)),
        ],
        remainder="drop",
        sparse_threshold=0.0,
    )
    model = HistGradientBoostingRegressor(
        loss="squared_error",
        learning_rate=0.05,
        max_iter=500,
        max_leaf_nodes=15,
        min_samples_leaf=15,
        l2_regularization=1.0,
        early_stopping=True,
        validation_fraction=0.1,
        n_iter_no_change=25,
        random_state=random_state,
    )
    return Pipeline(steps=[("preprocessing", preprocessing), ("model", model)])


def main():
    train = pd.read_csv("train.csv")
    test = pd.read_csv("test.csv")

    if TARGET not in train.columns:
        raise ValueError(f"Missing target column: {TARGET}")
    if "Id" not in train.columns or "Id" not in test.columns:
        raise ValueError("Both train.csv and test.csv must contain an Id column")

    feature_columns = [column for column in train.columns if column not in (TARGET, "Id")]
    missing_columns = sorted(set(feature_columns) - set(test.columns))
    if missing_columns:
        raise ValueError(f"Missing feature columns in test.csv: {missing_columns}")

    numeric_features = train[feature_columns].select_dtypes(include=["number"])
    categorical_features = train[feature_columns].select_dtypes(exclude=["number"])

    log_target = np.log1p(train[TARGET])
    (
        train_numeric,
        validation_numeric,
        train_categorical,
        validation_categorical,
        train_y,
        validation_y,
    ) = train_test_split(
        numeric_features,
        categorical_features,
        log_target,
        test_size=0.1,
        random_state=RANDOM_STATE,
    )

    def make_frame(numeric_part, categorical_part):
        return pd.concat([numeric_part, categorical_part], axis=1)

    validation_model = build_model(RANDOM_STATE)
    validation_model.fit(make_frame(train_numeric, train_categorical), train_y)
    validation_prediction = np.expm1(
        validation_model.predict(make_frame(validation_numeric, validation_categorical))
    )
    validation_rmse = np.sqrt(mean_squared_error(np.expm1(validation_y), validation_prediction))
    validation_r2 = r2_score(np.expm1(validation_y), validation_prediction)
    print(f"Validation RMSE: {validation_rmse:.4f}")
    print(f"Validation R2: {validation_r2:.4f}")

    final_model = build_model(RANDOM_STATE)
    final_model.fit(train[feature_columns], log_target)
    test_prediction = np.maximum(np.expm1(final_model.predict(test[feature_columns])), 0)

    with open("submission.csv", "w", newline="") as output_file:
        writer = csv.writer(output_file)
        writer.writerow(["Id", "SalePrice"])
        writer.writerows(zip(test["Id"].tolist(), test_prediction.tolist()))

    print(f"Wrote {len(test)} predictions to {os.path.abspath('submission.csv')}")


if __name__ == "__main__":
    main()