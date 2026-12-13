"""Optional ML forecast for historical Kaggle traffic-count data."""

from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATASET = PROJECT_ROOT / "traffic.csv"
FEATURES = [
    "Junction", "hour", "day_of_week", "month", "is_weekend",
    "lag_1", "lag_24", "lag_168",
]


def prepare_traffic_data(dataset_path=DEFAULT_DATASET):
    """Read the original CSV and create time and past-count features."""
    data = pd.read_csv(dataset_path, parse_dates=["DateTime"])
    required_columns = {"DateTime", "Junction", "Vehicles"}
    missing_columns = required_columns - set(data.columns)
    if missing_columns:
        names = ", ".join(sorted(missing_columns))
        raise ValueError(f"Traffic dataset is missing required columns: {names}")

    data = data.sort_values(["Junction", "DateTime"]).copy()
    for lag in (1, 24, 168):
        data[f"lag_{lag}"] = data.groupby("Junction")["Vehicles"].shift(lag)

    data["hour"] = data["DateTime"].dt.hour
    data["day_of_week"] = data["DateTime"].dt.day_of_week
    data["month"] = data["DateTime"].dt.month
    data["is_weekend"] = (data["DateTime"].dt.day_of_week >= 5).astype(int)
    return data.dropna(subset=FEATURES + ["Vehicles"]).sort_values("DateTime")


def train_and_evaluate(dataset_path=DEFAULT_DATASET):
    """Train a random forest using a chronological holdout and compare a baseline."""
    data = prepare_traffic_data(dataset_path)
    if len(data) < 100:
        raise ValueError("Not enough rows remain after creating historical lag features.")

    cutoff = data["DateTime"].quantile(0.8)
    train_rows = data["DateTime"] < cutoff
    test_rows = ~train_rows
    if not train_rows.any() or not test_rows.any():
        raise ValueError("Could not split traffic data into earlier and later periods.")

    model = RandomForestRegressor(
        n_estimators=80,
        min_samples_leaf=3,
        random_state=42,
        n_jobs=-1,
    )
    model.fit(data.loc[train_rows, FEATURES], data.loc[train_rows, "Vehicles"])

    actual = data.loc[test_rows, "Vehicles"]
    predicted = model.predict(data.loc[test_rows, FEATURES])
    baseline = data.loc[test_rows, "lag_168"]

    metrics = {
        "target": "Vehicles (hourly traffic count)",
        "train_rows": int(train_rows.sum()),
        "test_rows": int(test_rows.sum()),
        "cutoff": cutoff,
        "junctions": sorted(int(value) for value in data["Junction"].unique()),
        "model_mae": float(mean_absolute_error(actual, predicted)),
        "model_rmse": float(np.sqrt(mean_squared_error(actual, predicted))),
        "model_r2": float(r2_score(actual, predicted)),
        "baseline_mae": float(mean_absolute_error(actual, baseline)),
        "baseline_rmse": float(np.sqrt(mean_squared_error(actual, baseline))),
        "baseline_r2": float(r2_score(actual, baseline)),
    }
    return model, metrics


def main():
    """Train and print test-set metrics for the local traffic file."""
    if not DEFAULT_DATASET.exists():
        print(f"Dataset not found: {DEFAULT_DATASET}")
        print("Place the Kaggle traffic.csv file in the project root to run this optional extension.")
        return

    _, metrics = train_and_evaluate()
    print("Optional historical traffic-volume forecast")
    print("Target: Vehicles; test set is later in time than the training set.")
    print(f"Training rows: {metrics['train_rows']:,}; test rows: {metrics['test_rows']:,}")
    print(f"Historical test period starts: {metrics['cutoff']}")
    print(f"Dataset Junction IDs: {metrics['junctions']}")
    print("Random forest: "
          f"MAE={metrics['model_mae']:.2f}, "
          f"RMSE={metrics['model_rmse']:.2f}, R2={metrics['model_r2']:.3f}")
    print("Weekly lag baseline: "
          f"MAE={metrics['baseline_mae']:.2f}, "
          f"RMSE={metrics['baseline_rmse']:.2f}, R2={metrics['baseline_r2']:.3f}")
    print("These historical junction IDs do not map to the synthetic city graph."
          " Predictions are not used to alter route costs.")


if __name__ == "__main__":
    main()
