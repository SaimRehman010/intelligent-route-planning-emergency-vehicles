"""Train and evaluate historical congestion multiplier regressors."""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import ExtraTreesRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.linear_model import Ridge

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC_FOLDER = PROJECT_ROOT / "src"
if str(SRC_FOLDER) not in sys.path:
    sys.path.insert(0, str(SRC_FOLDER))
from dataset_loader import load_lahore_traffic_data


MODEL_PATH = PROJECT_ROOT / "models" / "historical_traffic_congestion.joblib"
METRICS_PATH = PROJECT_ROOT / "output" / "historical_traffic" / "model_metrics.json"
TARGET = "congestion_multiplier"
NUMERIC_FEATURES = [
    "speed_limit_kmh", "num_lanes", "is_one_way", "distance_km",
    "road_curvature", "is_construction", "has_signal",
]
CATEGORICAL_FEATURES = ["road_type", "weather_condition", "time_slot", "day_of_week"]
FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES
GROUP_COLUMNS = ["origin_zone", "dest_zone"]


def build_pipeline(model_name):
    """Build preprocessing and regressor as a single leakage-safe pipeline."""
    numeric = Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("scale", StandardScaler()),
    ])
    categorical = Pipeline([
        ("imputer", SimpleImputer(strategy="most_frequent")),
        ("one_hot", OneHotEncoder(handle_unknown="ignore")),
    ])
    preprocessing = ColumnTransformer([
        ("numeric", numeric, NUMERIC_FEATURES),
        ("categorical", categorical, CATEGORICAL_FEATURES),
    ])
    if model_name == "Ridge regression":
        regressor = Ridge(alpha=1.0)
    elif model_name == "Random forest":
        regressor = RandomForestRegressor(
            n_estimators=160,
            min_samples_leaf=2,
            random_state=42,
            n_jobs=-1,
        )
    else:
        raise ValueError(f"Unknown model: {model_name}")
    return Pipeline([("preprocessing", preprocessing), ("model", regressor)])


def evaluate_models(data, model_path=MODEL_PATH, metrics_path=METRICS_PATH):
    """Hold out complete zone pairs, compare models, and save the best pipeline."""
    missing = sorted(set(FEATURES + GROUP_COLUMNS + [TARGET]) - set(data.columns))
    if missing:
        raise ValueError("Missing model fields: " + ", ".join(missing))
    model_data = data.dropna(subset=[TARGET, *GROUP_COLUMNS]).copy()
    X = model_data[FEATURES]
    y = model_data[TARGET].astype(float)
    groups = (
        model_data["origin_zone"].astype(str)
        + "->"
        + model_data["dest_zone"].astype(str)
    )
    splitter = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=42)
    train_indices, test_indices = next(splitter.split(X, y, groups=groups))
    X_train, X_test = X.iloc[train_indices], X.iloc[test_indices]
    y_train, y_test = y.iloc[train_indices], y.iloc[test_indices]

    results = []
    fitted_models = {}
    for model_name in ["Ridge regression", "Random forest"]:
        pipeline = build_pipeline(model_name)
        pipeline.fit(X_train, y_train)
        predictions = pipeline.predict(X_test)
        metrics = {
            "model": model_name,
            "mae": float(mean_absolute_error(y_test, predictions)),
            "rmse": float(np.sqrt(mean_squared_error(y_test, predictions))),
            "r2": float(r2_score(y_test, predictions)),
        }
        results.append(metrics)
        fitted_models[model_name] = pipeline

    # Save the Random Forest selected before examining test scores. This keeps
    # the test set strictly for evaluation rather than model selection.
    selected_model = "Random forest"
    best_pipeline = fitted_models[selected_model]
    model_path = Path(model_path)
    model_path.parent.mkdir(parents=True, exist_ok=True)
    model_bundle = {
        "pipeline": best_pipeline,
        "target": TARGET,
        "features": FEATURES,
        "model_name": selected_model,
        "training_source": "HaajraMumtaz/LahoreTrafficData; historical data, not live traffic",
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    joblib.dump(model_bundle, model_path)

    report = {
        "dataset": "HaajraMumtaz/LahoreTrafficData",
        "label": "historical congestion multiplier prediction; not a live observation",
        "target": TARGET,
        "features": FEATURES,
        "split": "GroupShuffleSplit by directed origin_zone->dest_zone; 80/20 test_size",
        "train_records": int(len(train_indices)),
        "test_records": int(len(test_indices)),
        "train_zone_pairs": int(groups.iloc[train_indices].nunique()),
        "test_zone_pairs": int(groups.iloc[test_indices].nunique()),
        "zone_pairs_overlap": bool(
            set(groups.iloc[train_indices]) & set(groups.iloc[test_indices])
        ),
        "results": results,
        "selected_model": selected_model,
        "saved_pipeline": str(model_path),
    }
    metrics_path = Path(metrics_path)
    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    metrics_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def predict_multiplier(model_bundle, features):
    """Predict a historical-pattern multiplier for a compatible feature row."""
    if not isinstance(model_bundle, dict) or "pipeline" not in model_bundle:
        raise ValueError("Model bundle must contain its fitted preprocessing pipeline.")
    if not isinstance(features, pd.DataFrame):
        features = pd.DataFrame([features])
    required = model_bundle["features"]
    missing = sorted(set(required) - set(features.columns))
    if missing:
        raise ValueError("Missing prediction features: " + ", ".join(missing))
    value = float(model_bundle["pipeline"].predict(features[required])[0])
    if not np.isfinite(value) or value <= 0:
        raise ValueError("Model produced a non-positive or invalid congestion multiplier.")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-path", default=str(MODEL_PATH))
    parser.add_argument("--metrics-path", default=str(METRICS_PATH))
    args = parser.parse_args()
    data = load_lahore_traffic_data()
    report = evaluate_models(data, args.model_path, args.metrics_path)
    print("Held-out historical congestion model results (not live traffic):")
    for result in report["results"]:
        print(
            f"{result['model']}: MAE={result['mae']:.4f}, "
            f"RMSE={result['rmse']:.4f}, R²={result['r2']:.4f}"
        )
    print("Train/test zone pairs overlap:", report["zone_pairs_overlap"])
    print("Selected model:", report["selected_model"])
    print("Saved pipeline:", report["saved_pipeline"])
    print("Saved metrics:", args.metrics_path)


if __name__ == "__main__":
    main()
