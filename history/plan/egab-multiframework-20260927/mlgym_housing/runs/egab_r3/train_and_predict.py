import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_squared_error, r2_score
from sklearn.model_selection import train_test_split


RANDOM_STATE = 42

ORDINAL_MAPPINGS = {
    "ExterQual": {"Po": 1, "Fa": 2, "TA": 3, "Gd": 4, "Ex": 5},
    "ExterCond": {"Po": 1, "Fa": 2, "TA": 3, "Gd": 4, "Ex": 5},
    "BsmtQual": {"None": 0, "Po": 1, "Fa": 2, "TA": 3, "Gd": 4, "Ex": 5},
    "BsmtCond": {"None": 0, "Po": 1, "Fa": 2, "TA": 3, "Gd": 4, "Ex": 5},
    "HeatingQC": {"Po": 1, "Fa": 2, "TA": 3, "Gd": 4, "Ex": 5},
    "KitchenQual": {"Po": 1, "Fa": 2, "TA": 3, "Gd": 4, "Ex": 5},
    "FireplaceQu": {"None": 0, "Po": 1, "Fa": 2, "TA": 3, "Gd": 4, "Ex": 5},
    "GarageQual": {"None": 0, "Po": 1, "Fa": 2, "TA": 3, "Gd": 4, "Ex": 5},
    "GarageCond": {"None": 0, "Po": 1, "Fa": 2, "TA": 3, "Gd": 4, "Ex": 5},
    "PoolQC": {"None": 0, "Po": 1, "Fa": 2, "TA": 3, "Gd": 4, "Ex": 5},
    "LotShape": {"IR3": 1, "IR2": 2, "IR1": 3, "Reg": 4},
    "LandSlope": {"Sev": 1, "Mod": 2, "Gtl": 3},
    "BsmtExposure": {"None": 0, "No": 1, "Mn": 2, "Av": 3, "Gd": 4},
    "BsmtFinType1": {"None": 0, "Unf": 1, "LwQ": 2, "Rec": 3, "BLQ": 4, "ALQ": 5, "GLQ": 6},
    "BsmtFinType2": {"None": 0, "Unf": 1, "LwQ": 2, "Rec": 3, "BLQ": 4, "ALQ": 5, "GLQ": 6},
    "Functional": {"Sal": 1, "Sev": 2, "Maj2": 3, "Maj1": 4, "Mod": 5, "Min2": 6, "Min1": 7, "Typ": 8},
    "GarageFinish": {"None": 0, "Unf": 1, "RFn": 2, "Fin": 3},
    "Fence": {"None": 0, "MnWw": 1, "GdWo": 2, "MnPrv": 3, "GdPrv": 4},
    "PavedDrive": {"N": 1, "P": 2, "Y": 3},
    "CentralAir": {"N": 1, "Y": 2},
}


def preprocess(train_features, test_features):
    combined = pd.concat([train_features, test_features], axis=0, ignore_index=True)

    for column, mapping in ORDINAL_MAPPINGS.items():
        if column in combined.columns:
            combined[column] = combined[column].fillna("None")
            combined[column] = combined[column].map(mapping).astype(float)

    numeric_columns = combined.select_dtypes(include=["number"]).columns

    for column in combined.columns:
        if column in numeric_columns:
            combined[column] = combined[column].astype(float)
        else:
            combined[column] = combined[column].fillna("Missing").astype(str)

    train_encoded = combined.iloc[: len(train_features)].copy()
    test_encoded = combined.iloc[len(train_features):].copy()

    medians = train_encoded[numeric_columns].median()
    train_encoded[numeric_columns] = train_encoded[numeric_columns].fillna(medians)
    test_encoded[numeric_columns] = test_encoded[numeric_columns].fillna(medians)

    train_encoded, test_encoded = train_encoded.align(test_encoded, join="left", axis=1)
    test_encoded = test_encoded.fillna(0)

    return train_encoded, test_encoded


def build_model():
    return HistGradientBoostingRegressor(
        learning_rate=0.04,
        max_iter=1000,
        max_leaf_nodes=20,
        min_samples_leaf=10,
        l2_regularization=0.5,
        early_stopping=True,
        validation_fraction=0.12,
        n_iter_no_change=30,
        random_state=RANDOM_STATE,
    )


def main():
    train = pd.read_csv("train.csv")
    test = pd.read_csv("test.csv")

    train_ids = train["Id"]
    test_ids = test["Id"]
    y = np.log1p(train["SalePrice"])
    train_features = train.drop(columns=["Id", "SalePrice"])
    test_features = test.drop(columns=["Id"])

    train_encoded, test_encoded = preprocess(train_features, test_features)

    x_train, x_valid, y_train, y_valid = train_test_split(
        train_encoded,
        y,
        test_size=0.15,
        random_state=RANDOM_STATE,
    )

    validation_model = build_model()
    validation_model.fit(x_train, y_train)
    validation_pred = np.expm1(validation_model.predict(x_valid))
    validation_true = np.expm1(y_valid)

    validation_rmse = mean_squared_error(validation_true, validation_pred) ** 0.5
    validation_r2 = r2_score(validation_true, validation_pred)
    print(f"Validation RMSE: {validation_rmse:.2f}")
    print(f"Validation R2: {validation_r2:.4f}")

    final_model = build_model()
    final_model.fit(train_encoded, y)
    predictions = np.expm1(final_model.predict(test_encoded))

    submission = pd.DataFrame({"Id": test_ids, "SalePrice": predictions})
    submission.to_csv("submission.csv", index=False)
    print("Wrote submission.csv")


if __name__ == "__main__":
    main()