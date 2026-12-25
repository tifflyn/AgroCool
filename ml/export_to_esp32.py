"""
AgroCool Bio-vault — Offline ML-to-ESP32 C++ Header Exporter

Trains (or loads) the refactored shelf-life Ridge model + variable fan speed Ridge
model + binary pump hysteresis parameters, and auto-generates the IDE-agnostic C++
weights header:
    firmware/ml_export/model_weights.h

Zero GPIO pins, zero hardware drivers, zero mL/min pump flow assumptions.

Usage:
    python ml/export_to_esp32.py
    python ml/export_to_esp32.py --source supabase
    python ml/export_to_esp32.py --data data/sample_trial.csv --out firmware/ml_export/model_weights.h
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ml.train_controller import (
    FAN_MIN_NONZERO_DUTY_PCT,
    GAS_PURGE_MIN_FAN_PCT,
    GAS_PURGE_OFF_PPM,
    GAS_PURGE_ON_PPM,
    PUMP_DRY_ON_RH_PCT,
    PUMP_OFF_MAX_RH_PCT,
    PUMP_OFF_TEMP_C,
    PUMP_ON_MAX_RH_PCT,
    PUMP_ON_TEMP_C,
    compute_fan_duty_pct,
    compute_gas_purge_active,
    compute_pump_on,
    train_esp32_fan_model,
)
from ml.train_model import (
    GRADE_A_MIN_HOURS,
    GRADE_B_MIN_HOURS,
    GRADE_C_MIN_HOURS,
    classify_grade,
    load_training_dataset,
    predict_remaining_hours,
    train_shelf_life_model,
)

DEFAULT_OUT_PATH = REPO_ROOT / "firmware" / "ml_export" / "model_weights.h"
DEFAULT_MODEL_VERSION = "agrocool-ml-v1.1-gas-purge"

# 5 representative operating points for Python <-> C++ parity self-tests
PARITY_SCENARIOS: list[dict[str, Any]] = [
    {
        "name": "cool_fresh_grade_a",
        "temp_c": 23.2,
        "rh_pct": 86.0,
        "gas_value": 140.0,
        "thermal_hours": 120.0,
        "prev_pump_on": False,
    },
    {
        "name": "warm_cooling_demand",
        "temp_c": 28.5,
        "rh_pct": 72.0,
        "gas_value": 240.0,
        "thermal_hours": 520.0,
        "prev_pump_on": False,
    },
    {
        "name": "hysteresis_hold_on",
        "temp_c": 24.8,
        "rh_pct": 84.0,
        "gas_value": 320.0,
        "thermal_hours": 950.0,
        "prev_pump_on": True,
    },
    {
        "name": "high_rh_mold_cutoff",
        "temp_c": 29.0,
        "rh_pct": 94.0,
        "gas_value": 480.0,
        "thermal_hours": 1400.0,
        "prev_pump_on": True,
    },
    {
        "name": "hot_high_gas_urgent",
        "temp_c": 33.5,
        "rh_pct": 62.0,
        "gas_value": 720.0,
        "thermal_hours": 2200.0,
        "prev_pump_on": False,
    },
]


def _escape_c_str(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')


def build_parity_vectors(
    shelf_weights: dict[str, Any],
    fan_weights: dict[str, Any],
) -> list[dict[str, Any]]:
    """Evaluate all parity scenarios using the Python ML pipeline."""
    vectors: list[dict[str, Any]] = []
    for sc in PARITY_SCENARIOS:
        rem = predict_remaining_hours(
            sc["temp_c"],
            sc["rh_pct"],
            sc["gas_value"],
            sc["thermal_hours"],
            shelf_weights,
        )
        grade = classify_grade(rem)
        fan_pct = compute_fan_duty_pct(
            sc["temp_c"],
            sc["rh_pct"],
            sc["gas_value"],
            fan_weights=fan_weights,
        )
        pump_on = compute_pump_on(
            sc["temp_c"],
            sc["rh_pct"],
            prev_pump_on=sc["prev_pump_on"],
        )
        vectors.append(
            {
                **sc,
                "expected_remaining_hrs": rem,
                "expected_grade": grade,
                "expected_fan_duty_pct": fan_pct,
                "expected_pump_on": pump_on,
            }
        )
    return vectors


def render_model_weights_header(
    shelf_weights: dict[str, Any],
    fan_weights: dict[str, Any],
    parity_vectors: list[dict[str, Any]],
    *,
    provenance: str,
    model_version: str,
) -> str:
    """Render the auto-generated C++ header content."""
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    vec_lines: list[str] = []
    for v in parity_vectors:
        prev_lit = "true" if v["prev_pump_on"] else "false"
        exp_pump_lit = "true" if v["expected_pump_on"] else "false"
        vec_lines.append(
            f'    {{"{_escape_c_str(v["name"])}", '
            f'{v["temp_c"]:.3f}f, {v["rh_pct"]:.3f}f, {v["gas_value"]:.3f}f, '
            f'{v["thermal_hours"]:.3f}f, {prev_lit}, '
            f'{v["expected_remaining_hrs"]:.4f}f, \'{v["expected_grade"]}\', '
            f'{v["expected_fan_duty_pct"]}, {exp_pump_lit}}},'
        )
    vec_block = "\n".join(vec_lines)

    return f"""#pragma once
// ============================================================================
// AgroCool Bio-vault — Auto-Generated ML Model Weights (ESP32 C++)
// ============================================================================
// DO NOT EDIT MANUALLY — regenerate with:
//     python ml/export_to_esp32.py [--source sample|supabase] [--data <path>]
//
// Hardware-agnostic pure C++ constants (compatible with Arduino IDE & PlatformIO).
// Contains ZERO GPIO pin numbers, ZERO transistor/PWM driver rules, and ZERO
// unmeasured water pump flow-rate (mL/min) assumptions.
//
// Feature order & exact units expected by AgroCoolML::runInference():
//   1. temp_c        : Chamber air temperature in degrees Celsius (degC)
//   2. rh_pct        : Chamber relative humidity in percent (0.0 .. 100.0 %RH)
//   3. gas_value     : Headspace volatile gas concentration in ppm (MQ-135)
//   4. thermal_hours : Cumulative thermal exposure in degC*h
//                      Formula: thermal_hours += temp_c * dt_hours
// ============================================================================

#include <stddef.h>

namespace AgroCoolML {{

// --- Provenance & Metadata ---
static constexpr const char* MODEL_VERSION         = "{_escape_c_str(model_version)}";
static constexpr const char* MODEL_EXPORTED_UTC    = "{now_utc}";
static constexpr const char* MODEL_DATA_PROVENANCE = "{_escape_c_str(provenance)}";
static constexpr const char* SHELF_VALIDATION_MODE = "{_escape_c_str(str(shelf_weights['validation_mode']))}";
static constexpr float       SHELF_EVAL_MAE_HRS    = {shelf_weights['mae']:.4f}f;
static constexpr float       SHELF_EVAL_R2         = {shelf_weights['r2']:.4f}f;

// --- 1. Shelf-Life Ridge Model (Unscaled Raw Physical Units) ---
// remaining_hrs = max(0.0f, SHELF_BIAS + SHELF_W_TEMP*T + SHELF_W_RH*RH
//                          + SHELF_W_GAS*Gas + SHELF_W_THERMAL*ThermalHours)
static constexpr float SHELF_BIAS      = {shelf_weights['bias']:.6f}f;
static constexpr float SHELF_W_TEMP    = {shelf_weights['w_temp']:.6f}f;
static constexpr float SHELF_W_RH      = {shelf_weights['w_rh']:.6f}f;
static constexpr float SHELF_W_GAS     = {shelf_weights['w_gas']:.6f}f;
static constexpr float SHELF_W_THERMAL = {shelf_weights['w_thermal']:.6f}f;

// --- 2. Freshness Grade Thresholds (Remaining Hours) ---
static constexpr float GRADE_A_MIN_HOURS = {GRADE_A_MIN_HOURS:.1f}f;  // >= 48 h -> 'A' (Fresh)
static constexpr float GRADE_B_MIN_HOURS = {GRADE_B_MIN_HOURS:.1f}f;  // >= 24 h -> 'B' (Sell Soon)
static constexpr float GRADE_C_MIN_HOURS = {GRADE_C_MIN_HOURS:.1f}f;  // >=  8 h -> 'C' (Urgent)
                                                                      // <   8 h -> 'D' (Spoiling)

// --- 3. Variable Fan Speed Ridge Model (Unscaled Raw Units -> 0..100%) ---
// fan_raw = FAN_BIAS + FAN_W_TEMP*T + FAN_W_RH*RH + FAN_W_GAS*Gas
static constexpr float FAN_BIAS               = {fan_weights['bias']:.6f}f;
static constexpr float FAN_W_TEMP             = {fan_weights['w_temp']:.6f}f;
static constexpr float FAN_W_RH               = {fan_weights['w_rh']:.6f}f;
static constexpr float FAN_W_GAS              = {fan_weights['w_gas']:.6f}f;
static constexpr int   FAN_MIN_DUTY_PCT       = {int(fan_weights['min_duty_pct'])};
static constexpr int   FAN_MAX_DUTY_PCT       = {int(fan_weights['max_duty_pct'])};
// Optional software floor for non-zero fan duty (0 = disabled).
// Set e.g. 25 if your physical fan stalls at very low duty cycles.
static constexpr int   FAN_MIN_NONZERO_DUTY_PCT = {int(FAN_MIN_NONZERO_DUTY_PCT)};

// --- 3B. Active Fan Ethylene Gas-Purge Hysteresis (Replaces KMnO4 Scrubber) ---
// When MQ-135 gas >= GAS_PURGE_ON_PPM, fan boosts to >= GAS_PURGE_MIN_FAN_PCT (up to 100%).
// Once gas drops <= GAS_PURGE_OFF_PPM, fan returns smoothly to optimal Ridge cooling speed.
static constexpr float GAS_PURGE_ON_PPM       = {GAS_PURGE_ON_PPM:.1f}f;
static constexpr float GAS_PURGE_OFF_PPM      = {GAS_PURGE_OFF_PPM:.1f}f;
static constexpr int   GAS_PURGE_MIN_FAN_PCT  = {int(GAS_PURGE_MIN_FAN_PCT)};

// --- 4. Binary Water Pump ON/OFF Hysteresis Thresholds ---
// Zero mL/min flow-rate calibration required. Fails safe to OFF (false) on NaN.
static constexpr float PUMP_ON_TEMP_C      = {PUMP_ON_TEMP_C:.2f}f;   // Turn ON if T >= 25.5 C (and RH <= 88%)
static constexpr float PUMP_OFF_TEMP_C     = {PUMP_OFF_TEMP_C:.2f}f;  // Turn OFF if T <= 24.0 C (1.5 C deadband)
static constexpr float PUMP_DRY_ON_RH_PCT  = {PUMP_DRY_ON_RH_PCT:.2f}f; // Turn ON if RH <= 78% (pad/air drying)
static constexpr float PUMP_ON_MAX_RH_PCT  = {PUMP_ON_MAX_RH_PCT:.2f}f; // Block temp-based ON if RH > 88%
static constexpr float PUMP_OFF_MAX_RH_PCT = {PUMP_OFF_MAX_RH_PCT:.2f}f; // Hard mold-safety cutoff if RH >= 92%

// --- 5. Embedded Python <-> C++ Parity Self-Test Vectors ---
struct MlParityVector {{
    const char* name;
    float temp_c;
    float rh_pct;
    float gas_value;
    float thermal_hours;
    bool  prev_pump_on;
    float expected_remaining_hrs;
    char  expected_grade;
    int   expected_fan_duty_pct;
    bool  expected_pump_on;
}};

static constexpr size_t ML_PARITY_VECTOR_COUNT = {len(parity_vectors)};
static constexpr MlParityVector ML_PARITY_VECTORS[ML_PARITY_VECTOR_COUNT] = {{
{vec_block}
}};

}}  // namespace AgroCoolML
"""


def export_weights(
    *,
    source: str = "sample",
    data_path: Path | None = None,
    alpha: float = 1.0,
    model_version: str = DEFAULT_MODEL_VERSION,
    out_path: Path = DEFAULT_OUT_PATH,
) -> dict[str, Any]:
    """Train models, write model_weights.h, and print a parity summary table."""
    df, provenance = load_training_dataset(source=source, data_path=data_path)
    shelf_weights = train_shelf_life_model(df, alpha=alpha)
    fan_weights = train_esp32_fan_model(alpha=1.0)
    parity_vectors = build_parity_vectors(shelf_weights, fan_weights)

    header_src = render_model_weights_header(
        shelf_weights,
        fan_weights,
        parity_vectors,
        provenance=provenance,
        model_version=model_version,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(header_src, encoding="utf-8")

    print("=" * 78)
    print(f"AgroCool ESP32 ML Export Complete -> {out_path}")
    print("=" * 78)
    print(f"Model Version : {model_version}")
    print(f"Provenance    : {provenance}")
    print(
        f"Shelf-Life    : {shelf_weights['validation_mode']} | "
        f"MAE={shelf_weights['mae']:.2f} h | R2={shelf_weights['r2']:.4f} | "
        f"batches={shelf_weights['n_batches']}"
    )
    print(
        f"Fan Controller: R2={fan_weights['r2']:.4f} | MAE={fan_weights['mae_pct']:.2f}% | "
        f"range=[{fan_weights['min_duty_pct']}..{fan_weights['max_duty_pct']}%]"
    )
    print(
        f"Pump Control  : Binary ON/OFF hysteresis "
        f"(ON>={PUMP_ON_TEMP_C}C & RH<={PUMP_ON_MAX_RH_PCT}%, "
        f"DRY<={PUMP_DRY_ON_RH_PCT}%, OFF<={PUMP_OFF_TEMP_C}C, CUTOFF>={PUMP_OFF_MAX_RH_PCT}%)"
    )
    print("-" * 78)
    print(
        f"{'Scenario':22s} | {'T(C)':>5s} | {'RH%':>5s} | {'Gas':>5s} | {'ThH':>6s} | "
        f"{'PrevP':>5s} | {'RemH':>6s} | {'Gr':>2s} | {'Fan%':>4s} | {'Pump':>4s}"
    )
    print("-" * 78)
    for v in parity_vectors:
        print(
            f"{v['name']:22s} | {v['temp_c']:5.1f} | {v['rh_pct']:5.1f} | "
            f"{v['gas_value']:5.0f} | {v['thermal_hours']:6.0f} | "
            f"{str(v['prev_pump_on']):>5s} | {v['expected_remaining_hrs']:6.2f} | "
            f"{v['expected_grade']:>2s} | {v['expected_fan_duty_pct']:4d} | "
            f"{'ON' if v['expected_pump_on'] else 'OFF':>4s}"
        )
    print("=" * 78)

    return {
        "provenance": provenance,
        "shelf_weights": shelf_weights,
        "fan_weights": fan_weights,
        "parity_vectors": parity_vectors,
        "out_path": out_path,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Export AgroCool ML models to firmware/ml_export/model_weights.h."
    )
    parser.add_argument(
        "--source",
        choices=["sample", "supabase"],
        default="sample",
        help="Training data source: local 'sample' (default) or 'supabase' (uses env vars).",
    )
    parser.add_argument(
        "--data",
        type=Path,
        default=None,
        help="Explicit .csv or .json dataset path (overrides --source).",
    )
    parser.add_argument(
        "--alpha",
        type=float,
        default=1.0,
        help="Ridge L2 regularization alpha for shelf-life model (default: 1.0).",
    )
    parser.add_argument(
        "--version",
        type=str,
        default=DEFAULT_MODEL_VERSION,
        help=f"Model version tag embedded in header (default: {DEFAULT_MODEL_VERSION}).",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT_PATH,
        help=f"Output header path (default: {DEFAULT_OUT_PATH}).",
    )
    args = parser.parse_args()

    export_weights(
        source=args.source,
        data_path=args.data,
        alpha=args.alpha,
        model_version=args.version,
        out_path=args.out,
    )


if __name__ == "__main__":
    main()
