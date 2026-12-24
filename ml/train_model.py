"""
AgroCool Bio-vault — Offline Ridge Regression Shelf-Life Model Trainer

Supports:
- Local .csv / .json bench-trial datasets (including nested ThingSpeak/Firebase JSON)
- Built-in synthetic fallback dataset (offline out-of-the-box)
- Optional read-only Supabase fetch (--source supabase) using environment variables
  (SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY / SUPABASE_ANON_KEY; never hardcoded)

Exports mathematically unscaled raw-space Ridge weights for offline ESP32 C++ inference.

Usage:
    python ml/train_model.py                        # Run with default sample dataset
    python ml/train_model.py --data data/trial.csv  # Train on a CSV dataset
    python ml/train_model.py --source supabase      # Fetch from Supabase (falls back to sample)
"""

from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.preprocessing import StandardScaler

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SAMPLE_JSON = REPO_ROOT / "data" / "sample_trial.json"
DEFAULT_SAMPLE_CSV = REPO_ROOT / "data" / "sample_trial.csv"

REQUIRED_COLUMNS = [
    "BatchID",
    "Temp",
    "RH",
    "Gas",
    "Thermal_Hours",
    "Remaining_Hours",
]

FEATURE_COLUMNS = ["Temp", "RH", "Gas", "Thermal_Hours"]

FEATURE_UNITS = {
    "Temp": "degC",
    "RH": "%RH (0-100)",
    "Gas": "ppm (MQ-135 volatile gas concentration)",
    "Thermal_Hours": "degC*h (cumulative sum of temp_c * dt_hours)",
}

# Freshness grade thresholds (hours of remaining shelf life)
GRADE_A_MIN_HOURS = 48.0
GRADE_B_MIN_HOURS = 24.0
GRADE_C_MIN_HOURS = 8.0

# Map legacy column names and Supabase snake_case columns to the canonical schema.
COLUMN_ALIASES = {
    "GasPPM": "Gas",
    "ThermalHours": "Thermal_Hours",
    "batch_id": "BatchID",
    "temp": "Temp",
    "rh": "RH",
    "gas": "Gas",
    "thermal_hours": "Thermal_Hours",
    "remaining_hours": "Remaining_Hours",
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
            f"{', '.join(missing)}.\n"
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


def classify_grade(remaining_hours: float) -> str:
    """Classify predicted remaining shelf life (hours) into Grade A/B/C/D."""
    if not math.isfinite(remaining_hours):
        return "D"
    if remaining_hours >= GRADE_A_MIN_HOURS:
        return "A"
    if remaining_hours >= GRADE_B_MIN_HOURS:
        return "B"
    if remaining_hours >= GRADE_C_MIN_HOURS:
        return "C"
    return "D"


def predict_remaining_hours(
    temp_c: float,
    rh_pct: float,
    gas_ppm: float,
    thermal_hours: float,
    weights: dict[str, Any],
) -> float:
    """Offline raw-space Ridge prediction (clamped >= 0.0, 0.0 on NaN/Inf)."""
    if (
        not math.isfinite(temp_c)
        or not math.isfinite(rh_pct)
        or not math.isfinite(gas_ppm)
        or not math.isfinite(thermal_hours)
    ):
        return 0.0

    raw = (
        float(weights["bias"])
        + float(weights["w_temp"]) * float(temp_c)
        + float(weights["w_rh"]) * float(rh_pct)
        + float(weights["w_gas"]) * float(gas_ppm)
        + float(weights["w_thermal"]) * float(thermal_hours)
    )
    return max(0.0, raw)


def fetch_supabase_training_data(
    *,
    min_rows: int = 8,
    timeout_sec: float = 8.0,
) -> tuple[pd.DataFrame, str]:
    """Fetch labeled training rows from Supabase `public.readings` via env vars.

    Reads SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY (or SUPABASE_ANON_KEY) from
    the process environment. Never hardcodes credentials.
    """
    url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    key = (
        os.environ.get("SUPABASE_PUBLISHABLE_KEY", "").strip()
        or os.environ.get("SUPABASE_ANON_KEY", "").strip()
    )
    if not url or not key:
        raise RuntimeError(
            "SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY (or SUPABASE_ANON_KEY) "
            "environment variables are not set."
        )

    endpoint = (
        f"{url}/rest/v1/readings"
        "?select=batch_id,temp,rh,gas,thermal_hours,remaining_hours"
        "&remaining_hours=not.is.null"
        "&order=id.asc"
    )
    req = Request(
        endpoint,
        headers={
            "apikey": key,
            "Authorization": f"Bearer {key}",
            "Accept": "application/json",
        },
        method="GET",
    )
    try:
        with urlopen(req, timeout=timeout_sec) as resp:
            rows = json.loads(resp.read().decode("utf-8"))
    except (URLError, OSError, ValueError) as exc:
        raise RuntimeError(f"Failed to fetch Supabase readings: {exc}") from exc

    if not isinstance(rows, list) or len(rows) < min_rows:
        raise RuntimeError(
            f"Supabase returned {len(rows) if isinstance(rows, list) else 0} labeled row(s); "
            f"need at least {min_rows} rows to train."
        )

    df = pd.DataFrame(rows).rename(columns=COLUMN_ALIASES)
    for col in FEATURE_COLUMNS + ["Remaining_Hours"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=REQUIRED_COLUMNS).reset_index(drop=True)

    if len(df) < min_rows or df["BatchID"].nunique() < 2:
        raise RuntimeError(
            f"Insufficient valid labeled Supabase data ({len(df)} rows across "
            f"{df['BatchID'].nunique()} batch(es); need >= {min_rows} rows and >= 2 batches)."
        )

    return df[REQUIRED_COLUMNS], f"supabase_rows:{len(df)}_batches:{df['BatchID'].nunique()}"


def load_training_dataset(
    source: str = "sample",
    data_path: Path | None = None,
) -> tuple[pd.DataFrame, str]:
    """Load training data from explicit file, sample dataset, or Supabase with safe fallback."""
    if data_path is not None:
        df = load_dataset(data_path)
        return df, f"file:{data_path.as_posix()}_rows:{len(df)}_batches:{df['BatchID'].nunique()}"

    if source == "supabase":
        try:
            return fetch_supabase_training_data()
        except RuntimeError as exc:
            print(f"[WARN] Supabase fetch unavailable ({exc}). Falling back to local sample dataset.")
            df_fb, fb_prov = load_training_dataset(source="sample", data_path=None)
            return df_fb, f"supabase_fallback_to_{fb_prov}"

    if DEFAULT_SAMPLE_JSON.exists():
        df = load_dataset(DEFAULT_SAMPLE_JSON)
        return df, f"sample_file:data/sample_trial.json_rows:{len(df)}_batches:{df['BatchID'].nunique()}"
    if DEFAULT_SAMPLE_CSV.exists():
        df = load_dataset(DEFAULT_SAMPLE_CSV)
        return df, f"sample_file:data/sample_trial.csv_rows:{len(df)}_batches:{df['BatchID'].nunique()}"

    df = generate_synthetic_data()
    return df, f"sample_synthetic_rows:{len(df)}_batches:{df['BatchID'].nunique()}"


def train_shelf_life_model(df: pd.DataFrame, alpha: float = 1.0) -> dict[str, Any]:
    """Train StandardScaler + Ridge shelf-life model and unscale to raw physical units."""
    n_batches = int(df["BatchID"].nunique())
    if n_batches < 2:
        raise ValueError(
            "At least 2 distinct BatchID groups are required to train the shelf-life model."
        )

    X = df[FEATURE_COLUMNS]
    y = df["Remaining_Hours"]

    if n_batches >= 4:
        gss = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=42)
        train_idx, test_idx = next(gss.split(X, y, groups=df["BatchID"]))
        validation_mode = "group_shuffle_split"
    else:
        train_idx = np.arange(len(df))
        test_idx = np.arange(len(df))
        validation_mode = "in_sample_small_trial"

    scaler = StandardScaler()
    X_train_s = scaler.fit_transform(X.iloc[train_idx])

    model = Ridge(alpha=alpha)
    model.fit(X_train_s, y.iloc[train_idx])

    # Unscale weights back to raw physical sensor units for lightweight ESP32 inference:
    #   y = intercept + sum(coef_i * (x_i - mean_i) / scale_i)
    #     = (intercept - sum((coef_i / scale_i) * mean_i)) + sum((coef_i / scale_i) * x_i)
    raw_coefs = model.coef_ / scaler.scale_
    raw_intercept = float(model.intercept_ - np.sum(raw_coefs * scaler.mean_))

    preds = np.clip(raw_intercept + X.iloc[test_idx].values @ raw_coefs, 0.0, None)
    mae = float(mean_absolute_error(y.iloc[test_idx], preds))
    r2 = float(r2_score(y.iloc[test_idx], preds))

    return {
        "algorithm": "StandardScaler + Ridge (unscaled to raw sensor units)",
        "alpha": float(alpha),
        "feature_columns": list(FEATURE_COLUMNS),
        "feature_units": dict(FEATURE_UNITS),
        "bias": raw_intercept,
        "w_temp": float(raw_coefs[0]),
        "w_rh": float(raw_coefs[1]),
        "w_gas": float(raw_coefs[2]),
        "w_thermal": float(raw_coefs[3]),
        "raw_coefs": raw_coefs,
        "mae": mae,
        "r2": r2,
        "validation_mode": validation_mode,
        "n_train": int(len(train_idx)),
        "n_test": int(len(test_idx)),
        "n_batches": n_batches,
        "grade_thresholds": {
            "A": GRADE_A_MIN_HOURS,
            "B": GRADE_B_MIN_HOURS,
            "C": GRADE_C_MIN_HOURS,
        },
    }


def train_and_export(df: pd.DataFrame, alpha: float = 1.0) -> tuple[float, np.ndarray]:
    """Train leakage-free Ridge regression by BatchID and print raw C++ weights."""
    res = train_shelf_life_model(df, alpha=alpha)
    raw_intercept = float(res["bias"])
    raw_coefs = np.asarray(res["raw_coefs"], dtype=float)

    print(
        f"Validation: {res['validation_mode']} | "
        f"Training rows: {res['n_train']} | Eval rows: {res['n_test']} | Batches: {res['n_batches']}"
    )
    print(f"MAE: {res['mae']:.2f} hours | R2: {res['r2']:.3f}\n")

    print("--- UNSCALED RAW-SPACE RIDGE WEIGHTS ---")
    print(f"const float BIAS      = {raw_intercept:.6f}f;")
    print(f"const float W_TEMP    = {raw_coefs[0]:.6f}f;")
    print(f"const float W_RH      = {raw_coefs[1]:.6f}f;")
    print(f"const float W_GAS     = {raw_coefs[2]:.6f}f;")
    print(f"const float W_THERMAL = {raw_coefs[3]:.6f}f;")

    return raw_intercept, raw_coefs


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Train AgroCool Ridge Regression shelf-life model."
    )
    parser.add_argument(
        "--source",
        choices=["sample", "supabase"],
        default="sample",
        help="Training data source: local 'sample' (default) or 'supabase' (env vars required).",
    )
    parser.add_argument(
        "--data",
        type=Path,
        default=None,
        help="Explicit path to a .csv or .json produce trial dataset (overrides --source).",
    )
    parser.add_argument(
        "--alpha",
        type=float,
        default=1.0,
        help="Ridge L2 regularization strength (default: 1.0).",
    )
    args = parser.parse_args()

    df, provenance = load_training_dataset(source=args.source, data_path=args.data)
    print(f"Data provenance: {provenance}")
    train_and_export(df, alpha=args.alpha)


if __name__ == "__main__":
    main()
