import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.model_selection import KFold, cross_val_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.ensemble import RandomForestRegressor


def main():
    train = pd.read_csv("train.csv")
    test = pd.read_csv("test.csv")

    target = "SalePrice"
    id_column = "Id"
    feature_columns = [column for column in train.columns if column not in {id_column, target}]

    X = train[feature_columns]
    y = train[target]
    X_test = test[feature_columns]

    categorical_columns = X.select_dtypes(include=["object", "category"]).columns.tolist()
    numeric_columns = X.columns.difference(categorical_columns).tolist()

    numeric_pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]
    )

    categorical_pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]
    )

    preprocessing = ColumnTransformer(
        transformers=[
            ("numeric", numeric_pipeline, numeric_columns),
            ("categorical", categorical_pipeline, categorical_columns),
        ]
    )

    model = Pipeline(
        steps=[
            ("preprocessing", preprocessing),
            ("regressor", RandomForestRegressor(n_estimators=500, random_state=42, n_jobs=-1)),
        ]
    )

    cv = KFold(n_splits=5, shuffle=True, random_state=42)
    mae_scores = cross_val_score(model, X, y, cv=cv, scoring="neg_mean_absolute_error", n_jobs=-1)
    rmse_scores = cross_val_score(model, X, y, cv=cv, scoring="neg_root_mean_squared_error", n_jobs=-1)

    print(f"CV MAE: {-mae_scores.mean():.2f} +/- {mae_scores.std():.2f}")
    print(f"CV RMSE: {-rmse_scores.mean():.2f} +/- {rmse_scores.std():.2f}")

    model.fit(X, y)
    predictions = model.predict(X_test)

    submission = pd.DataFrame(
        {
            "Id": test[id_column],
            "SalePrice": predictions,
        }
    )
    submission.to_csv("submission.csv", index=False)


if __name__ == "__main__":
    main()