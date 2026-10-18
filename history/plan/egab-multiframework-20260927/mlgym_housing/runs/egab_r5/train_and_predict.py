import os

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

TRAIN_PATH = "train.csv"
TEST_PATH = "test.csv"
SUBMISSION_PATH = "submission.csv"

train_df = pd.read_csv(TRAIN_PATH)
test_df = pd.read_csv(TEST_PATH)

if "Id" not in test_df.columns:
    raise ValueError("test.csv must contain an Id column")

test_ids = test_df["Id"]

y = train_df["SalePrice"].astype(float)
y_log = np.log1p(y)
X_train_full = train_df.drop(columns=["SalePrice", "Id"], errors="ignore")
X_test = test_df.drop(columns=["Id"], errors="ignore")

numeric_features = X_train_full.select_dtypes(include=[np.number]).columns.tolist()
categorical_features = X_train_full.select_dtypes(exclude=[np.number]).columns.tolist()

numeric_transformer = Pipeline(
    steps=[
        ("imputer", SimpleImputer(strategy="median")),
        ("scaler", StandardScaler()),
    ]
)

try:
    onehot = OneHotEncoder(handle_unknown="ignore", sparse_output=False)
except TypeError:
    onehot = OneHotEncoder(handle_unknown="ignore", sparse=False)

categorical_transformer = Pipeline(
    steps=[
        ("imputer", SimpleImputer(strategy="constant", fill_value="Missing")),
        ("onehot", onehot),
    ]
)

preprocessor = ColumnTransformer(
    transformers=[
        ("numeric", numeric_transformer, numeric_features),
        ("categorical", categorical_transformer, categorical_features),
    ],
    remainder="drop",
    sparse_threshold=0.0,
)

model = Pipeline(
    steps=[
        ("preprocessor", preprocessor),
        (
            "regressor",
            HistGradientBoostingRegressor(
                loss="squared_error",
                learning_rate=0.03,
                max_iter=600,
                max_leaf_nodes=31,
                min_samples_leaf=20,
                l2_regularization=1.0,
                early_stopping="auto",
                validation_fraction=0.1,
                n_iter_no_change=30,
                random_state=42,
            ),
        ),
    ]
)

X_tr, X_val, y_tr_log, y_val_log = train_test_split(
    X_train_full,
    y_log,
    test_size=0.15,
    random_state=42,
)

model.fit(X_tr, y_tr_log)
val_pred_log = model.predict(X_val)
val_pred = np.expm1(val_pred_log)
y_val = np.expm1(y_val_log)

rmse = float(np.sqrt(mean_squared_error(y_val, val_pred)))
r2 = float(r2_score(y_val, val_pred))
print(f"Validation RMSE: {rmse:.4f}")
print(f"Validation R2: {r2:.4f}")

final_model = Pipeline(
    steps=[
        ("preprocessor", preprocessor),
        (
            "regressor",
            HistGradientBoostingRegressor(
                loss="squared_error",
                learning_rate=0.03,
                max_iter=600,
                max_leaf_nodes=31,
                min_samples_leaf=20,
                l2_regularization=1.0,
                early_stopping="auto",
                validation_fraction=0.1,
                n_iter_no_change=30,
                random_state=42,
            ),
        ),
    ]
)

final_model.fit(X_train_full, y_log)
test_pred_log = final_model.predict(X_test)
test_pred = np.expm1(test_pred_log)
test_pred = np.maximum(test_pred, 0)

submission = pd.DataFrame(
    {
        "Id": test_ids,
        "SalePrice": test_pred,
    }
)

submission.to_csv(SUBMISSION_PATH, index=False)
print(f"Wrote {len(submission)} predictions to {os.path.abspath(SUBMISSION_PATH)}")