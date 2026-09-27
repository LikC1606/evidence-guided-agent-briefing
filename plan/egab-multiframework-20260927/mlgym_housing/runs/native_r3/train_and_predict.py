import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor


def load_dataset(path):
    data = pd.read_csv(path)
    if "Id" not in data.columns:
        raise KeyError(f"Missing required 'Id' column in {path}")
    return data


def prepare_features(train, test):
    y = np.log1p(train["SalePrice"].to_numpy(dtype=float))

    train_features = train.drop(columns=["SalePrice"]).copy()
    test_features = test.copy()

    combined = pd.concat([train_features, test_features], ignore_index=True)
    categorical_columns = combined.select_dtypes(exclude=[np.number]).columns.tolist()

    for column in categorical_columns:
        combined[column] = combined[column].fillna("Missing").astype(str)

    combined = pd.get_dummies(combined, columns=categorical_columns, dtype=float)

    train_x = combined.iloc[: len(train_features), :].copy()
    test_x = combined.iloc[len(train_features) :, :].copy()
    train_x, test_x = train_x.align(test_x, join="left", axis=1, fill_value=0.0)

    return train_x, test_x, y


def main():
    train = load_dataset("train.csv")
    test = load_dataset("test.csv")

    train_x, test_x, y = prepare_features(train, test)

    model = HistGradientBoostingRegressor(
        loss="squared_error",
        learning_rate=0.05,
        max_iter=600,
        max_leaf_nodes=15,
        min_samples_leaf=10,
        l2_regularization=0.01,
        early_stopping=True,
        validation_fraction=0.1,
        n_iter_no_change=30,
        random_state=42,
    )
    model.fit(train_x, y)

    predictions = np.expm1(model.predict(test_x))
    submission = pd.DataFrame(
        {
            "Id": test["Id"].to_numpy(),
            "SalePrice": predictions,
        }
    )

    submission.to_csv("submission.csv", index=False)


if __name__ == "__main__":
    main()