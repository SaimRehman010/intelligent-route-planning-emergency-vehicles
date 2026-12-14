"""Load and prepare the Lahore traffic dataset from Hugging Face."""

import json
import os
from functools import lru_cache
from pathlib import Path

import pandas as pd


DATASET_ID = "HaajraMumtaz/LahoreTrafficData"
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CACHE = PROJECT_ROOT / ".cache" / "huggingface"
ZONE_FILE = "lahore-zones.geojson"

EXPECTED_COLUMNS = [
    "origin_zone", "dest_zone", "road_type", "speed_limit_kmh",
    "num_lanes", "is_one_way", "distance_km", "road_curvature",
    "has_signal", "is_construction", "weather_condition", "day_of_week",
    "time_slot", "is_weekend", "is_holiday", "day_type",
    "congestion_multiplier",
]

NUMERIC_COLUMNS = [
    "origin_zone", "dest_zone", "speed_limit_kmh", "num_lanes",
    "is_one_way", "distance_km", "road_curvature", "has_signal",
    "is_construction", "is_weekend", "is_holiday", "congestion_multiplier",
]

REQUIRED_VALUES = [
    "origin_zone", "dest_zone", "road_type", "speed_limit_kmh",
    "distance_km", "congestion_multiplier",
]


def load_lahore_traffic_data(cache_dir=DEFAULT_CACHE):
    """Download or load the Hugging Face train split and return a DataFrame.

    The Hugging Face Datasets cache is stored under the project directory so
    subsequent runs can reuse it. The cached data is excluded from Git.
    """
    cache_path = Path(cache_dir).resolve()
    cache_path.mkdir(parents=True, exist_ok=True)
    # Hugging Face Hub keeps downloaded source files separately from the
    # processed Datasets cache. Put both caches under the project folder.
    os.environ["HF_HOME"] = str(cache_path)
    os.environ["HF_HUB_CACHE"] = str(cache_path / "hub")
    os.environ["HF_DATASETS_CACHE"] = str(cache_path / "datasets")

    return _load_lahore_traffic_data(str(cache_path)).copy(deep=True)


@lru_cache(maxsize=3)
def _load_lahore_traffic_data(cache_path):
    """Load/clean each local HF cache once per process."""
    try:
        from datasets import load_dataset
    except ImportError as error:
        raise ImportError(
            "Install project dependencies first: python -m pip install -r requirements.txt"
        ) from error
    dataset = load_dataset(DATASET_ID, cache_dir=cache_path)
    if "train" not in dataset:
        raise ValueError(f"Dataset {DATASET_ID} has no 'train' split.")

    raw_data = dataset["train"].to_pandas()
    return validate_and_process(raw_data)


def validate_and_process(raw_data):
    """Validate expected fields, clean values, and add historical time fields."""
    missing_columns = [
        column for column in EXPECTED_COLUMNS if column not in raw_data.columns
    ]
    if missing_columns:
        raise ValueError(
            "Lahore traffic dataset is missing expected columns: "
            + ", ".join(missing_columns)
        )

    data = raw_data.copy()
    for column in NUMERIC_COLUMNS:
        data[column] = pd.to_numeric(data[column], errors="coerce")

    text_columns = [
        "road_type", "weather_condition", "day_of_week", "time_slot", "day_type"
    ]
    for column in text_columns:
        data[column] = data[column].astype("string").str.strip().str.lower()
        data[column] = data[column].replace("", pd.NA)

    # Zone identifiers and binary fields must be valid integers when present.
    integer_columns = [
        "origin_zone", "dest_zone", "num_lanes", "is_one_way", "has_signal",
        "is_construction", "is_weekend", "is_holiday",
    ]
    for column in integer_columns:
        fractional_values = (
            data[column].notna() & (data[column] % 1 != 0)
        ).fillna(False)
        data.loc[fractional_values.to_numpy(dtype=bool), column] = pd.NA

    for column in ["is_one_way", "has_signal", "is_construction", "is_weekend", "is_holiday"]:
        data.loc[~data[column].isin([0, 1]) & data[column].notna(), column] = pd.NA

    # A missing weather/time category is explicitly represented as unknown.
    for column in ["weather_condition", "time_slot", "road_type"]:
        data[column] = data[column].fillna("unknown")

    missing_before_cleaning = int(data[REQUIRED_VALUES].isna().any(axis=1).sum())
    duplicate_rows = int(data.duplicated().sum())
    data = data.drop_duplicates().copy()
    data = data.dropna(subset=REQUIRED_VALUES).copy()

    valid_rows = (
        (data["origin_zone"] > 0)
        & (data["dest_zone"] > 0)
        & (data["speed_limit_kmh"] > 0)
        & (data["distance_km"] > 0)
        & (data["congestion_multiplier"] > 0)
        & (data["num_lanes"].isna() | (data["num_lanes"] > 0))
        & (data["road_curvature"].isna() | (data["road_curvature"] >= 0))
    )
    invalid_rows = int((~valid_rows).sum())
    data = data.loc[valid_rows].copy()
    for column in integer_columns:
        data[column] = data[column].astype("Int64")

    # These are estimates from distance, posted speed, and the dataset's
    # historical congestion factor. They are not live observations.
    data["free_flow_time_min"] = data["distance_km"] / data["speed_limit_kmh"] * 60
    data["estimated_travel_time_min"] = (
        data["free_flow_time_min"] * data["congestion_multiplier"]
    )
    data = data.reset_index(drop=True)
    data.attrs["cleaning_summary"] = {
        "input_rows": len(raw_data),
        "output_rows": len(data),
        "rows_missing_required_values": missing_before_cleaning,
        "duplicate_rows_removed": duplicate_rows,
        "rows_with_invalid_positive_values": invalid_rows,
    }
    return data


def inspect_columns(data):
    """Return a readable summary for every loaded source column."""
    summary = []
    for column in data.columns:
        summary.append({
            "column": column,
            "dtype": str(data[column].dtype),
            "missing": int(data[column].isna().sum()),
            "unique_values": int(data[column].nunique(dropna=True)),
            "examples": data[column].dropna().head(3).tolist(),
        })
    return summary


def inspect_gulberg_zone_mapping(data, cache_dir=DEFAULT_CACHE):
    """Inspect published zone polygons and report zone-level coverage.

    The dataset publishes origin/destination zone IDs, and its companion
    GeoJSON describes named Lahore polygons. This checks that relationship;
    it does not claim that a zone trip identifies an individual road segment.
    """
    try:
        from huggingface_hub import hf_hub_download
    except ImportError as error:
        raise ImportError(
            "Install project dependencies first: python -m pip install -r requirements.txt"
        ) from error

    cache_path = Path(cache_dir)
    cache_path.mkdir(parents=True, exist_ok=True)
    geojson_path = hf_hub_download(
        repo_id=DATASET_ID,
        filename=ZONE_FILE,
        repo_type="dataset",
        cache_dir=str(cache_path),
    )
    with open(geojson_path, encoding="utf-8") as zone_file:
        zone_document = json.load(zone_file)

    zone_names = {}
    for feature in zone_document.get("features", []):
        properties = feature.get("properties", {})
        zone_id = properties.get("zoneId")
        zone_name = properties.get("name")
        geometry = feature.get("geometry", {})
        if zone_id in (None, "") or not zone_name or geometry.get("type") != "Polygon":
            continue
        try:
            zone_id = int(zone_id)
        except (TypeError, ValueError):
            continue
        # Keep the first actual polygon with a name; ignore duplicate fragments.
        zone_names.setdefault(zone_id, str(zone_name).strip())

    gulberg_zone_ids = sorted(
        zone_id for zone_id, name in zone_names.items()
        if "gulberg" in name.lower() and "cantt" not in name.lower()
    )
    observed_ids = set(data["origin_zone"].dropna().astype(int))
    observed_ids.update(data["dest_zone"].dropna().astype(int))
    mapped_ids = sorted(observed_ids.intersection(zone_names))

    return {
        "zone_names": zone_names,
        "observed_zone_ids": sorted(observed_ids),
        "mapped_zone_ids": mapped_ids,
        "gulberg_zone_ids": gulberg_zone_ids,
        "gulberg_names": {
            zone_id: zone_names[zone_id] for zone_id in gulberg_zone_ids
        },
        "rows_touching_gulberg": int((
            data["origin_zone"].isin(gulberg_zone_ids)
            | data["dest_zone"].isin(gulberg_zone_ids)
        ).sum()),
        "road_edge_mapping_available": False,
        "limitation": (
            "Zone polygons support zone-level geography (including central "
            "Gulberg), but the current project graph has no coordinates or "
            "zone IDs. Dataset rows describe zone-to-zone trips, not identified "
            "road segments, so they cannot defensibly set individual graph-edge costs."
        ),
    }


def estimate_historical_zone_trip(
    data, origin_zone, dest_zone, weather_condition=None, time_slot=None
):
    """Estimate a zone-to-zone historical trip time for an exact zone pair.

    Returns None when the exact pair (and any requested context) has no data.
    The result is a historical zone-trip estimate, not live traffic and not an
    edge travel time for the existing synthetic graph.
    """
    matches = data[
        (data["origin_zone"] == origin_zone)
        & (data["dest_zone"] == dest_zone)
    ]
    if weather_condition:
        matches = matches[
            matches["weather_condition"] == str(weather_condition).strip().lower()
        ]
    if time_slot:
        matches = matches[matches["time_slot"] == str(time_slot).strip().lower()]
    if matches.empty:
        return None

    return {
        "origin_zone": int(origin_zone),
        "dest_zone": int(dest_zone),
        "records": int(len(matches)),
        "median_estimated_travel_time_min": float(
            matches["estimated_travel_time_min"].median()
        ),
        "median_congestion_multiplier": float(
            matches["congestion_multiplier"].median()
        ),
        "road_types": sorted(matches["road_type"].dropna().unique().tolist()),
        "source": "historical Hugging Face dataset; not live traffic",
    }


def main():
    """Download/cache the dataset and print its schema and mapping summary."""
    data = load_lahore_traffic_data()
    print(f"Dataset: {DATASET_ID}")
    print(f"Rows after cleaning: {len(data):,}")
    print("Cleaning:", data.attrs["cleaning_summary"])
    print("Columns:")
    for column in inspect_columns(data):
        print(
            f"  {column['column']}: {column['dtype']}; "
            f"missing={column['missing']}; unique={column['unique_values']}; "
            f"examples={column['examples']}"
        )
    print(
        "Congestion multiplier range:",
        f"{data['congestion_multiplier'].min():.3f}–"
        f"{data['congestion_multiplier'].max():.3f}",
    )
    print("Road types:", sorted(data["road_type"].unique().tolist()))
    print("Weather categories:", sorted(data["weather_condition"].unique().tolist()))
    print("Time slots:", sorted(data["time_slot"].unique().tolist()))

    mapping = inspect_gulberg_zone_mapping(data)
    print("Gulberg named zone IDs:", mapping["gulberg_names"])
    print("Dataset rows touching those zones:", mapping["rows_touching_gulberg"])
    print("Individual road mapping available:", mapping["road_edge_mapping_available"])
    print("Mapping note:", mapping["limitation"])
    print("Estimated travel times are historical speed-limit/congestion estimates, not live observations.")


if __name__ == "__main__":
    main()
