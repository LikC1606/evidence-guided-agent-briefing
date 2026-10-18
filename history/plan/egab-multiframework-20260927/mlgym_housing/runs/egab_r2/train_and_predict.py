import os
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

QUALITY_MAP = {
    "Po": 0,
    "Fa": 1,
    "TA": 2,
    "Gd": 3,
    "Ex": 4,
}

ORDINAL_MAPS = {
    "BsmtFinType1": {"Unf": 0, "LwQ": 1, "Rec": 2, "BLQ": 3, "ALQ": 4, "GLQ": 5},
    "BsmtFinType2": {"Unf": 0, "LwQ": 1, "Rec": 2, "BLQ": 3, "ALQ": 4, "GLQ": 5},
    "BsmtExposure": {"No": 0, "Mn": 1, "Av": 2, "Gd": 3},
    "Functional": {"Sal": 0, "Sev": 1, "Maj2": 2, "Maj1": 3, "Mod": 4, "Min2": 5, "Min1": 6, "Typ": 7},
}

QUALITY_COLUMNS = [
    "ExterQual",
    "ExterCond",
    "BsmtQual",
    "BsmtCond",
    "HeatingQC",
    "KitchenQual",
    "FireplaceQu",
    "GarageQual",
    "GarageCond",
    "PoolQC",
]


def load_dataset(path):
    if not os.path.exists(path):
        raise FileNotFoundError(f"Required file not found: {path}")
    return pd.read_csv(path)


def encode_ordinals(frame):
    result = frame.copy()

    for column in QUALITY_COLUMNS + list(ORDINAL_MAPS):
        if column not in result.columns:
            continue

        if column in ORDINAL_MAPS:
            mapping = ORDINAL_MAPS[column]
        else:
            mapping = QUALITY_MAP

        result[column] = result[column].map(mapping).astype(float).fillna(-1.0)

    return result


def build_preprocessor(feature_frame):
    numeric_columns = feature_frame.select_dtypes(include=np.number).columns.tolist()
    categorical_columns = [
        column for column in feature_frame.columns if column not in numeric_columns
    ]

    numeric_pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
        ]
    )

    categorical_pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="constant", fill_value="__MISSING__")),
            ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]
    )

    return ColumnTransformer(
        transformers=[
            ("numeric", numeric_pipeline, numeric_columns),
            ("categorical", categorical_pipeline, categorical_columns),
        ],
        remainder="drop",
    )


def build_model():
    return HistGradientBoostingRegressor(
        loss="squared_error",
        learning_rate=0.03,
        max_iter=1200,
        max_leaf_nodes=31,
        min_samples_leaf=15,
        l2_regularization=1.0,
        early_stopping=True,
        validation_fraction=0.1,
        n_iter_no_change=50,
        random_state=42,
    )


def main():
    train = load_dataset("train.csv")
    test = load_dataset("test.csv")

    if "Id" not in test.columns:
        raise ValueError("test.csv must contain an Id column")
    if "SalePrice" not in train.columns:
        raise ValueError("train.csv must contain a SalePrice column")

    test_ids = test["Id"]
    y_log = np.log1p(train["SalePrice"])

    train_features = train.drop(columns=["Id", "SalePrice"], errors="ignore")
    test_features = test.drop(columns=["Id"], errors="ignore")

    train_features = encode_ordinals(train_features)
    test_features = encode_ordinals(test_features)
    test_features = test_features.reindex(columns=train_features.columns)

    X_train, X_val, y_train, y_val = train_test_split(
        train_features,
        y_log,
        test_size=0.12,
        random_state=42,
    )

    preprocessor = build_preprocessor(train_features)
    X_train_transformed = preprocessor.fit_transform(X_train)
    X_val_transformed = preprocessor.transform(X_val)
    X_test_transformed = preprocessor.transform(test_features)

    model = build_model()
    model.fit(X_train_transformed, y_train)

    val_pred_log = model.predict(X_val_transformed)
    val_pred = np.expm1(val_pred_log)
    val_true = np.expm1(y_val)

    validation_rmse = mean_squared_error(val_true, val_pred) ** 0.5
    validation_r2 = r2_score(val_true, val_pred)
    print(f"Validation RMSE: {validation_rmse:.2f}")
    print(f"Validation R2: {validation_r2:.4f}")

    model.fit(preprocessor.transform(train_features), y_log)
    test_pred = np.expm1(model.predict(X_test_transformed))

    submission = pd.DataFrame(
        {
            "Id": test_ids,
            "SalePrice": test_pred,
        }
    )
    submission.to_csv("submission.csv", index=False)


if __name__ == "__main__":
    main()