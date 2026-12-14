"""
AgroCool Bio-vault — Offline Ridge Regression Shelf-Life Model Trainer

Supports both .csv and .json bench-trial datasets (including nested ThingSpeak/Firebase
JSON exports) and exports unscaled raw-space C++ weights for offline ESP32 inference.

Usage:
    python ml/train_model.py                        # Run with synthetic demo data
    python ml/train_model.py --data data/trial.csv  # Train on a CSV dataset
    python ml/train_model.py --data data/trial.json # Train on a JSON dataset
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.preprocessing import StandardScaler

REQUIRED_COLUMNS = [
    "BatchID",
    "Temp",
    "RH",
    "Gas",
    "Thermal_Hours",
    "Remaining_Hours",
]

FEATURE_COLUMNS = ["Temp", "RH", "Gas", "Thermal_Hours"]

# Map legacy column names from earlier synthetic prototypes to the canonical schema.
COLUMN_ALIASES = {
    "GasPPM": "Gas",
    "ThermalHours": "Thermal_Hours",
}

COMMON_JSON_LIST_KEYS = ("feeds", "data", "records", "items", "results", "rows")


def generate_synthetic_data(num_batches: int = 30, seed: int = 42) -> pd.DataFrame:
    """Generate synthetic cooled vs. ambient produce trial batches."""
    np.random.seed(seed)
    rows = []

    for batch_id in range(num_batches):
        base_temp = np.random.uniform(22.0, 36.0)
        base_rh = (
            np.random.uniform(82.0, 92.0)
            if base_temp < 27
            else np.random.uniform(55.0, 75.0)
        )
        total_life_hrs = max(
            36.0, 150.0 - (base_temp - 20.0) * 6.5 + np.random.normal(0, 5)
        )

        thermal_hours = 0.0
        for hr in range(int(total_life_hrs)):
            temp = base_temp + np.random.normal(0, 0.5)
            rh = np.clip(base_rh + np.random.normal(0, 1.5), 40, 99)
            thermal_hours += temp * 1.0

            progress = hr / total_life_hrs
            gas_ppm = 120 + (progress ** 2) * 750 + np.random.normal(0, 15)
            rem_hours = total_life_hrs - hr
            rows.append([batch_id, temp, rh, gas_ppm, thermal_hours, rem_hours])

    return pd.DataFrame(rows, columns=REQUIRED_COLUMNS)


def _load_json_dataset(file_path: Path) -> pd.DataFrame:
    """Load flat record arrays or nested JSON exports (e.g., ThingSpeak/Firebase)."""
    with file_path.open("r", encoding="utf-8") as f:
        raw = json.load(f)

    if isinstance(raw, list):
        has_nested = any(
            isinstance(item, dict)
            and any(isinstance(v, (dict, list)) for v in item.values())
            for item in raw
        )
        if has_nested:
            return pd.json_normalize(raw)
        return pd.read_json(file_path)

    if isinstance(raw, dict):
        # 1. Prefer well-known wrapper keys (e.g., ThingSpeak "feeds", API "data")
        for key in COMMON_JSON_LIST_KEYS:
            if isinstance(raw.get(key), list):
                return pd.json_normalize(raw[key])

        # 2. Fallback: unwrap the first top-level list value
        for value in raw.values():
            if isinstance(value, list):
                return pd.json_normalize(value)

        # 3. Firebase-style object map: {"-Nabc123": {...}, "-Nabc124": {...}}
        if raw and all(isinstance(v, dict) for v in raw.values()):
            return pd.json_normalize(list(raw.values()))

        # 4. Single nested record
        return pd.json_normalize(raw)

    raise ValueError(
        f"Unsupported JSON root type '{type(raw).__name__}' in {file_path}. "
        "Expected a JSON array of records or a JSON object containing a record list."
    )


def load_dataset(file_path: Path) -> pd.DataFrame:
    """Load a .csv or .json dataset and validate required columns."""
    if not file_path.exists():
        raise FileNotFoundError(f"Dataset file not found: {file_path}")

    suffix = file_path.suffix.lower()
    if suffix == ".csv":
        df = pd.read_csv(file_path)
    elif suffix == ".json":
        df = _load_json_dataset(file_path)
    else:
        raise ValueError(
            f"Unsupported file extension '{suffix}' for '{file_path.name}'. "
            "Please provide a .csv or .json file."
        )

    # Apply legacy column aliases only when the canonical column is not already present.
    rename_map = {
        old: new
        for old, new in COLUMN_ALIASES.items()
        if old in df.columns and new not in df.columns
    }
    if rename_map:
        df = df.rename(columns=rename_map)

    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(
            f"Dataset '{file_path.name}' is missing required column(s): "
            f"{', '.join(missiAng)}.\n"
            f"Expected columns: {', '.join(REQUIRED_COLUMNS)}\n"
            f"Found columns:    {', '.join(map(str, df.columns))}"
        )

    # Ensure numeric feature/target columns (handles string numbers in ThingSpeak JSON)
    for col in FEATURE_COLUMNS + ["Remaining_Hours"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    before_drop = len(df)
    df = df.dropna(subset=REQUIRED_COLUMNS).reset_index(drop=True)
    dropped = before_drop - len(df)
    if dropped > 0:
        print(f"Note: Dropped {dropped} row(s) with missing or non-numeric values.")

    return df


def train_and_export(df: pd.DataFrame, alpha: float = 1.0) -> tuple[float, np.ndarray]:
    """Train leakage-free Ridge regression by BatchID and export raw C++ weights."""
    if df["BatchID"].nunique() < 2:
        raise ValueError(
            "At least 2 distinct BatchID groups are required for leakage-free "
            "GroupShuffleSplit evaluation."
        )

    X = df[FEATURE_COLUMNS]
    y = df["Remaining_Hours"]

    # Split by BatchID to prevent time-series data leakage
    gss = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=42)
    train_idx, test_idx = next(gss.split(X, y, groups=df["BatchID"]))

    # Fit scaler strictly on training batches
    scaler = StandardScaler()
    X_train_s = scaler.fit_transform(X.iloc[train_idx])
    X_test_s = scaler.transform(X.iloc[test_idx])

    model = Ridge(alpha=alpha)
    model.fit(X_train_s, y.iloc[train_idx])

    # Unscale weights back to raw sensor units for lightweight ESP32 inference
    raw_coefs = model.coef_ / scaler.scale_
    raw_intercept = float(model.intercept_ - np.sum(raw_coefs * scaler.mean_))

    # Evaluate on unseen batches
    preds = np.clip(raw_intercept + X.iloc[test_idx].values @ raw_coefs, 0, None)
    mae = mean_absolute_error(y.iloc[test_idx], preds)
    r2 = r2_score(y.iloc[test_idx], preds)

    print(f"Training rows: {len(train_idx)} | Unseen test rows: {len(test_idx)}")
    print(f"Unseen-Batch MAE: {mae:.2f} hours")
    print(f"Unseen-Batch R²:  {r2:.3f}\n")

    print("--- COPY & PASTE THESE INTO firmware/src/main.cpp ---")
    print(f"const float BIAS      = {raw_intercept:.4f}f;")
    print(f"const float W_TEMP    = {raw_coefs[0]:.4f}f;")
    print(f"const float W_RH      = {raw_coefs[1]:.4f}f;")
    print(f"const float W_GAS     = {raw_coefs[2]:.4f}f;")
    print(f"const float W_THERMAL = {raw_coefs[3]:.4f}f;")

    return raw_intercept, raw_coefs


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Train AgroCool Ridge Regression model and export ESP32 C++ weights."
    )
    parser.add_argument(
        "--data",
        type=Path,
        default=None,
        help="Path to a .csv or .json produce trial dataset (omit to run synthetic demo).",
    )
    parser.add_argument(
        "--alpha",
        type=float,
        default=1.0,
        help="Ridge L2 regularization strength (default: 1.0).",
    )
    args = parser.parse_args()

    if args.data is not None:
        print(f"Loading dataset: {args.data}")
        df = load_dataset(args.data)
    else:
        print("No --data file specified; generating synthetic produce trial dataset...")
        df = generate_synthetic_data()

    train_and_export(df, alpha=args.alpha)


if __name__ == "__main__":
    main()
