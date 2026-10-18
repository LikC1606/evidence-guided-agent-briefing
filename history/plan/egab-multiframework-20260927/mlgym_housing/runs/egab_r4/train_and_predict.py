from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

BASE_DIR = Path(__file__).resolve().parent
RANDOM_STATE = 42

QUALITY_COLUMNS = [
    "ExterQual", "ExterCond", "BsmtQual", "BsmtCond", "HeatingQC",
    "KitchenQual", "FireplaceQu", "GarageQual", "GarageCond", "PoolQC",
]

QUALITY_SCALE = {
    "Ex": 5,
    "Gd": 4,
    "TA": 3,
    "Fa": 2,
    "Po": 1,
}


def add_derived_features(frame: pd.DataFrame) -> pd.DataFrame:
    frame = frame.copy()
    frame["TotalSF"] = frame.get("TotalBsmtSF", 0) + frame.get("1stFlrSF", 0) + frame.get("2ndFlrSF", 0)
    frame["TotalBath"] = frame.get("FullBath", 0) + 0.5 * frame.get("HalfBath", 0) + frame.get("BsmtFullBath", 0) + 0.5 * frame.get("BsmtHalfBath", 0)
    frame["TotalPorchSF"] = frame.get("OpenPorchSF", 0) + frame.get("3SsnPorch", 0) + frame.get("EnclosedPorch", 0) + frame.get("ScreenPorch", 0)
    frame["HouseAge"] = frame.get("YrSold", 0) - frame.get("YearBuilt", 0)
    frame["RemodAge"] = frame.get("YrSold", 0) - frame.get("YearRemodAdd", 0)
    frame["IsRemodeled"] = (frame.get("YearRemodAdd", 0) != frame.get("YearBuilt", 0)).astype(int)
    return frame


def encode_quality(frame: pd.DataFrame) -> pd.DataFrame:
    frame = frame.copy()
    for column in QUALITY_COLUMNS:
        if column in frame.columns:
            frame[column] = frame[column].map(QUALITY_SCALE).fillna(0)
    return frame


def build_preprocessor(feature_columns: pd.Index):
    numeric_columns = [column for column in feature_columns if pd.api.types.is_numeric_dtype(feature_columns[column])]

    try:
        one_hot_encoder = OneHotEncoder(handle_unknown="ignore", sparse_output=False)
    except TypeError:
        one_hot_encoder = OneHotEncoder(handle_unknown="ignore", sparse=False)

    numeric_pipeline = Pipeline([("imputer", SimpleImputer(strategy="median"))])
    categorical_columns = [column for column in feature_columns if column not in numeric_columns]
    categorical_pipeline = Pipeline([
        ("imputer", SimpleImputer(strategy="constant", fill_value="Missing")),
        ("encoder", one_hot_encoder),
    ])

    return ColumnTransformer([
        ("numeric", numeric_pipeline, numeric_columns),
        ("categorical", categorical_pipeline, categorical_columns),
    ])


def build_model():
    return HistGradientBoostingRegressor(
        max_iter=900,
        learning_rate=0.045,
        max_leaf_nodes=15,
        min_samples_leaf=12,
        l2_regularization=1.0,
        early_stopping=True,
        validation_fraction=0.1,
        random_state=RANDOM_STATE,
    )


def main():
    train = pd.read_csv(BASE_DIR / "train.csv")
    test = pd.read_csv(BASE_DIR / "test.csv")

    if "Id" not in train.columns or "Id" not in test.columns or "SalePrice" not in train.columns:
        raise ValueError("Both files must contain Id; train.csv must also contain SalePrice")

    train = add_derived_features(train)
    test = add_derived_features(test)
    train = encode_quality(train)
    test = encode_quality(test)

    feature_columns = train.columns.drop(["Id", "SalePrice"])
    X = train[feature_columns]
    y = np.log1p(train["SalePrice"])
    test_features = test[feature_columns]

    X_train, X_valid, y_train, y_valid = train_test_split(
        X, y, test_size=0.15, random_state=RANDOM_STATE
    )

    validation_pipeline = Pipeline([
        ("preprocessor", build_preprocessor(feature_columns)),
        ("model", build_model()),
    ])
    validation_pipeline.fit(X_train, y_train)
    validation_predictions = validation_pipeline.predict(X_valid)

    rmse = np.sqrt(mean_squared_error(y_valid, validation_predictions))
    r2 = r2_score(y_valid, validation_predictions)
    print(f"Validation RMSE (log target): {rmse:.5f}")
    print(f"Validation R2 (log target): {r2:.5f}")

    final_pipeline = Pipeline([
        ("preprocessor", build_preprocessor(feature_columns)),
        ("model", build_model()),
    ])
    final_pipeline.fit(X, y)

    predictions = np.expm1(final_pipeline.predict(test_features))
    predictions = np.maximum(predictions, 0)

    submission = pd.DataFrame({"Id": test["Id"], "SalePrice": predictions})
    submission.to_csv(BASE_DIR / "submission.csv", index=False)


if __name__ == "__main__":
    main()