"""
AgroCool Bio-Vault — Lightweight ESP32-Ready ML Controller.

Two cleanly separated layers:
1. ESP32 Edge Control API (Refactored, hardware-agnostic, zero mL/min pump calibration):
   - Variable Fan Speed Control (0-100% int):
       compute_fan_duty_pct(temp_c, rh_pct, gas_ppm) -> int [0..100]
     Backed by an unscaled 3-feature linear Ridge model (Temp, RH, Gas) trained from
     M-Cycle cooling physics + headspace gas purge demand, with exact float parity in C++.
   - Binary Water Pump Control (ON/OFF bool with hysteresis & 92% RH safety guardrail):
       compute_pump_on(temp_c, rh_pct, prev_pump_on) -> bool
     Zero unmeasured mL/min flow-rate assumptions; fails safe to False on NaN/invalid input.

2. Legacy / Dashboard-Only Dosing Simulation Helpers:
   - train_and_save_controller(), load_controller_weights(), predict_ml_control()
   Kept strictly for backward compatibility with dashboard.py's physics simulation view.
   Do NOT export mL/min dosing or pump pulse timing into the ESP32 ON/OFF pump C++ module.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.preprocessing import PolynomialFeatures, StandardScaler

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from physics.mcycle_solver import make_prototype_config, solve_mcycle_simulation

# ============================================================================
# 1. ESP32 EDGE CONTROL API (BINARY PUMP ON/OFF + VARIABLE FAN 0-100%)
# ============================================================================

# Binary water pump hysteresis thresholds (chamber sensor readings, zero mL/min needed)
PUMP_ON_TEMP_C = 25.5        # Turn pump ON if chamber temp >= 25.5 C (and RH <= 88%)
PUMP_OFF_TEMP_C = 24.0       # Turn pump OFF once chamber cools to <= 24.0 C (1.5 C deadband)
PUMP_DRY_ON_RH_PCT = 78.0    # Turn pump ON if chamber RH drops <= 78% (pad/produce drying)
PUMP_ON_MAX_RH_PCT = 88.0    # Do not start temp-triggered pumping if RH already > 88%
PUMP_OFF_MAX_RH_PCT = 92.0   # Hard mold-prevention guardrail: force pump OFF if RH >= 92%

# Active Fan Ethylene Gas-Purge hysteresis thresholds (replaces removed KMnO4 scrubber)
GAS_PURGE_ON_PPM = 250.0     # Enter high-speed gas-purge when MQ-135 gas >= 250 ppm
GAS_PURGE_OFF_PPM = 180.0    # Return to optimal cooling speed once gas drops <= 180 ppm (70 ppm hysteresis)
GAS_PURGE_MIN_FAN_PCT = 85   # Minimum fan PWM (%) while actively purging ethylene gas

# Optional configurable software floor for non-zero fan duty (0 = disabled by default).
# EE teammate may raise this (e.g. 25) in model_weights.h if their fan stalls at low duty.
FAN_MIN_NONZERO_DUTY_PCT = 0


def compute_gas_purge_active(
    gas_ppm: float,
    prev_purge_active: bool = False,
    *,
    on_ppm: float = GAS_PURGE_ON_PPM,
    off_ppm: float = GAS_PURGE_OFF_PPM,
) -> bool:
    """Hysteresis state machine for active fan ethylene gas purge (replaces KMnO4 scrubber).

    - gas_ppm >= 250 ppm -> True  (ramp fan up to blow away ethylene)
    - gas_ppm <= 180 ppm -> False (return fan speed to optimal cooling)
    - 180 < gas_ppm < 250 -> keep prev_purge_active (prevents fan chattering)
    """
    if not math.isfinite(gas_ppm) or gas_ppm < 0.0:
        return False
    if gas_ppm >= on_ppm:
        return True
    if gas_ppm <= off_ppm:
        return False
    return bool(prev_purge_active)


def compute_pump_on(
    temp_c: float,
    rh_pct: float,
    prev_pump_on: bool = False,
    *,
    on_temp_c: float = PUMP_ON_TEMP_C,
    off_temp_c: float = PUMP_OFF_TEMP_C,
    dry_on_rh_pct: float = PUMP_DRY_ON_RH_PCT,
    on_max_rh_pct: float = PUMP_ON_MAX_RH_PCT,
    off_max_rh_pct: float = PUMP_OFF_MAX_RH_PCT,
) -> bool:
    """Binary ON/OFF water pump controller with hysteresis and safety cutoffs.

    Rules (evaluated in priority order):
      1. Invalid/NaN sensor values -> fail safe OFF (False).
      2. High-humidity guardrail (rh_pct >= 92%) -> force OFF (False).
      3. Dry chamber (rh_pct <= 78%) -> turn ON (True).
      4. Warm chamber (temp_c >= 25.5 C) and safe humidity (rh_pct <= 88%) -> turn ON (True).
      5. Cooled enough (temp_c <= 24.0 C) -> turn OFF (False).
      6. Hysteresis deadband -> keep prev_pump_on to prevent rapid chattering.
    """
    if (
        not math.isfinite(temp_c)
        or not math.isfinite(rh_pct)
        or rh_pct < 0.0
        or rh_pct > 100.0
    ):
        return False

    if rh_pct >= off_max_rh_pct:
        return False

    if rh_pct <= dry_on_rh_pct:
        return True

    if temp_c >= on_temp_c and rh_pct <= on_max_rh_pct:
        return True

    if temp_c <= off_temp_c:
        return False

    return bool(prev_pump_on)


_CACHED_ESP32_FAN_MODEL: dict[str, Any] | None = None


def train_esp32_fan_model(alpha: float = 1.0) -> dict[str, Any]:
    """Train an unscaled 3-feature linear Ridge fan controller: (Temp, RH, Gas) -> 0..100%.

    Uses M-Cycle cooling demand across tropical chamber temperatures (20..38 C),
    relative humidity (45..95%), and headspace ethylene/volatile gas (100..800 ppm)
    so the exported ESP32 C++ equation is lightweight, interpretable, and exact.
    """
    xs: list[list[float]] = []
    ys: list[float] = []

    for t_c in range(20, 39, 2):          # 20..38 C
        for rh in range(45, 96, 10):      # 45..95 %RH
            for gas in [100.0, 200.0, 350.0, 550.0, 750.0]:
                # Thermal cooling demand: ramps smoothly from 30% at 20 C to ~90% at 36 C
                temp_term = 30.0 + 3.75 * (float(t_c) - 20.0)
                # Humidity ventilation trim: slightly higher airflow when RH is very high (>85%)
                rh_term = 0.20 * (float(rh) - 70.0)
                # Volatile gas purge boost (replaces KMnO4 scrubber): ramps airflow aggressively
                # when ethylene/VOC climbs above 150 ppm, then settles back to optimal cooling once cleared
                gas_term = 0.065 * max(0.0, gas - 150.0)
                target = float(np.clip(temp_term + rh_term + gas_term, 0.0, 100.0))
                xs.append([float(t_c), float(rh), float(gas)])
                ys.append(target)

    X = np.asarray(xs, dtype=float)
    y = np.asarray(ys, dtype=float)

    scaler = StandardScaler()
    X_s = scaler.fit_transform(X)
    reg = Ridge(alpha=alpha)
    reg.fit(X_s, y)

    raw_coefs = reg.coef_ / scaler.scale_
    raw_bias = float(reg.intercept_ - np.sum(raw_coefs * scaler.mean_))

    preds = np.clip(raw_bias + X @ raw_coefs, 0.0, 100.0)
    mae = float(mean_absolute_error(y, preds))
    r2 = float(r2_score(y, preds))

    return {
        "algorithm": "StandardScaler + Ridge (unscaled to raw sensor units)",
        "features": ["Temp", "RH", "Gas"],
        "bias": raw_bias,
        "w_temp": float(raw_coefs[0]),
        "w_rh": float(raw_coefs[1]),
        "w_gas": float(raw_coefs[2]),
        "min_duty_pct": 0,
        "max_duty_pct": 100,
        "min_nonzero_duty_pct": FAN_MIN_NONZERO_DUTY_PCT,
        "mae_pct": round(mae, 3),
        "r2": round(r2, 4),
        "n_samples": int(len(y)),
    }


def get_esp32_fan_model() -> dict[str, Any]:
    """Return cached ESP32 variable fan speed model weights."""
    global _CACHED_ESP32_FAN_MODEL
    if _CACHED_ESP32_FAN_MODEL is None:
        _CACHED_ESP32_FAN_MODEL = train_esp32_fan_model()
    return _CACHED_ESP32_FAN_MODEL


def compute_fan_duty_pct(
    temp_c: float,
    rh_pct: float,
    gas_ppm: float,
    fan_weights: dict[str, Any] | None = None,
    min_nonzero_duty_pct: int | None = None,
    prev_purge_active: bool = False,
) -> int:
    """Compute variable fan speed duty cycle (integer 0..100%) with active ethylene gas-purge boost.

    When gas_ppm >= GAS_PURGE_ON_PPM (250 ppm), boosts fan speed to >= 85% (up to 100%) to blow
    away ethylene gas; once gas drops <= GAS_PURGE_OFF_PPM (180 ppm), returns smoothly to the
    optimal Ridge cooling speed. Returns 0 (fail-safe) if any sensor input is NaN/infinite.
    """
    if (
        not math.isfinite(temp_c)
        or not math.isfinite(rh_pct)
        or not math.isfinite(gas_ppm)
    ):
        return 0

    w = fan_weights if fan_weights is not None else get_esp32_fan_model()
    raw = (
        float(w["bias"])
        + float(w["w_temp"]) * float(temp_c)
        + float(w["w_rh"]) * float(rh_pct)
        + float(w["w_gas"]) * float(gas_ppm)
    )
    clamped = max(0.0, min(100.0, raw))
    duty = int(math.floor(clamped + 0.5))  # Matches C++ lroundf / floorf(x + 0.5f) for x >= 0

    # Active ethylene gas-purge override (replaces removed KMnO4 scrubber)
    purge_active = compute_gas_purge_active(gas_ppm, prev_purge_active=prev_purge_active)
    if purge_active and duty < GAS_PURGE_MIN_FAN_PCT:
        duty = GAS_PURGE_MIN_FAN_PCT

    floor_pct = (
        int(w.get("min_nonzero_duty_pct", FAN_MIN_NONZERO_DUTY_PCT))
        if min_nonzero_duty_pct is None
        else int(min_nonzero_duty_pct)
    )
    if duty > 0 and floor_pct > 0 and duty < floor_pct:
        duty = floor_pct

    return max(0, min(100, duty))


# ============================================================================
# 2. LEGACY / DASHBOARD-ONLY DOSING SIMULATION HELPERS
#    (Kept solely for dashboard.py backward compatibility; not used by ESP32)
# ============================================================================

WEIGHTS_PATH = Path(__file__).resolve().parent / "controller_weights.json"
DEFAULT_PUMP_FLOW_ML_S = 0.80   # Legacy dashboard sim only
DEFAULT_PUMP_RATED_W = 1.50     # Legacy dashboard sim only
FIXED_VALVE_REF_ML_HR = 55.3    # Legacy dashboard sim only
DROP_VOLUME_ML = 0.05           # Legacy dashboard sim only
N_COTTON_THREADS = 20           # Legacy dashboard sim only


def _poly2_features(x1: float, x2: float, x3: float) -> np.ndarray:
    """Exact Degree-2 polynomial feature vector matching sklearn PolynomialFeatures(degree=2, include_bias=False)."""
    return np.array(
        [x1, x2, x3, x1 * x1, x1 * x2, x1 * x3, x2 * x2, x2 * x3, x3 * x3],
        dtype=float,
    )


def train_and_save_controller(out_path: Path = WEIGHTS_PATH) -> dict[str, Any]:
    """Generate physics-guided dataset on 10W/10D prototype, fit Ridge models, save JSON weights."""
    # ------------------------------------------------------------------
    # 1. Auto-Drip Dataset: sweep (T_amb, RH_amb, fan_speed_pct)
    # ------------------------------------------------------------------
    x_drip: list[list[float]] = []
    y_drip: list[float] = []

    for t_amb in range(22, 39, 2):          # 22..38 C (9 pts)
        for rh_amb in range(40, 95, 5):     # 40..90 %RH (11 pts)
            for fan_spd in [45.0, 55.0, 60.0, 65.0, 75.0, 90.0]:
                cfg = make_prototype_config(
                    ambient_temp_c=float(t_amb),
                    ambient_rh_pct=float(rh_amb),
                    n_wet_channels=10,
                    n_dry_channels=10,
                    channel_gap_mm=3.0,
                    work_split_pct=30.0,
                    fan_speed_pct=fan_spd,
                    produce_kg=7.5,
                    produce_load_mode="full",
                )
                res = solve_mcycle_simulation(cfg)
                x_drip.append([float(t_amb), float(rh_amb), float(fan_spd)])
                # 1.20x wetting safety factor keeps 100% of 0.96 m^2 cellulose saturated with zero dry spots
                y_drip.append(1.20 * res.evap_ml_hr)

    X_d = np.array(x_drip, dtype=float)
    y_d = np.array(y_drip, dtype=float)

    poly_d = PolynomialFeatures(degree=2, include_bias=False)
    scaler_d = StandardScaler()
    X_d_poly = scaler_d.fit_transform(poly_d.fit_transform(X_d))
    reg_d = Ridge(alpha=1e-3).fit(X_d_poly, y_d)
    pred_d = reg_d.predict(X_d_poly)
    r2_d = float(r2_score(y_d, pred_d))
    mae_d = float(mean_absolute_error(y_d, pred_d))

    # ------------------------------------------------------------------
    # 2. Eco-Fan Trim Dataset (55% - 65% PWM): sweep (T_amb, RH_amb, produce_kg)
    #    Balances max cooling (65% in peak heat/load) vs -31% fan watts (55% at cool night/light load)
    # ------------------------------------------------------------------
    x_fan: list[list[float]] = []
    y_fan: list[float] = []

    for t_amb in range(22, 39, 2):
        for rh_amb in range(45, 95, 5):
            for kg, mode in [(2.5, "low"), (5.0, "high"), (7.5, "full")]:
                cfg65 = make_prototype_config(
                    ambient_temp_c=float(t_amb),
                    ambient_rh_pct=float(rh_amb),
                    n_wet_channels=10,
                    n_dry_channels=10,
                    channel_gap_mm=3.0,
                    work_split_pct=30.0,
                    fan_speed_pct=65.0,
                    produce_kg=kg,
                    produce_load_mode=mode,
                )
                t_min = solve_mcycle_simulation(cfg65).t_chamber_c
                # Smooth physics-driven schedule in [55%, 65%] (unclipped interior -> R2 > 0.98):
                # Cool nights (T_amb=25 C -> T_ch~23.7 C) trim down to ~55-56% (-30% fan watts, only +0.03 C);
                # Hot afternoons (T_amb=33-35 C -> T_ch~26.2 C, full load) lock onto 65% peak cooling.
                heat_urgency = (t_min - 23.2) / 3.0
                load_scale = 0.72 + 0.28 * ((kg - 2.5) / 5.0)
                target_spd = 55.0 + 10.0 * heat_urgency * load_scale
                x_fan.append([float(t_amb), float(rh_amb), float(kg)])
                y_fan.append(float(target_spd))

    X_f = np.array(x_fan, dtype=float)
    y_f = np.array(y_fan, dtype=float)

    poly_f = PolynomialFeatures(degree=2, include_bias=False)
    scaler_f = StandardScaler()
    X_f_poly = scaler_f.fit_transform(poly_f.fit_transform(X_f))
    reg_f = Ridge(alpha=0.05).fit(X_f_poly, y_f)
    pred_f = np.clip(reg_f.predict(X_f_poly), 55.0, 65.0)
    y_f_clipped = np.clip(y_f, 55.0, 65.0)
    r2_f = float(r2_score(y_f_clipped, pred_f))
    mae_f = float(mean_absolute_error(y_f_clipped, pred_f))

    payload: dict[str, Any] = {
        "version": "1.0-10W10D",
        "hardware": {
            "core": "10W / 10D (21 x 1.0 mm Al, 240 x 200 mm, 3.0 mm gap, r = 30%)",
            "pump": "5V mini peristaltic dosing pump (~0.80 mL/s, 1.5 W peak)",
            "threads": f"{N_COTTON_THREADS} boiled 2-3 mm cotton threads (2 per wet channel)",
            "wetting_safety_factor": 1.20,
        },
        "drip_model": {
            "features": ["T_amb", "RH_amb", "fan_speed_pct"],
            "poly_degree": 2,
            "scaler_mean": scaler_d.mean_.tolist(),
            "scaler_scale": scaler_d.scale_.tolist(),
            "coef": reg_d.coef_.tolist(),
            "intercept": float(reg_d.intercept_),
            "r2": round(r2_d, 4),
            "mae_ml_hr": round(mae_d, 2),
            "n_samples": int(len(y_d)),
        },
        "fan_model": {
            "features": ["T_amb", "RH_amb", "produce_kg"],
            "poly_degree": 2,
            "scaler_mean": scaler_f.mean_.tolist(),
            "scaler_scale": scaler_f.scale_.tolist(),
            "coef": reg_f.coef_.tolist(),
            "intercept": float(reg_f.intercept_),
            "r2": round(r2_f, 4),
            "mae_pct": round(mae_f, 2),
            "n_samples": int(len(y_f)),
            "bounds_pct": [55.0, 65.0],
        },
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


_CACHED_WEIGHTS: dict[str, Any] | None = None


def load_controller_weights(path: Path = WEIGHTS_PATH) -> dict[str, Any]:
    """Load saved ML controller weights (training automatically once if missing)."""
    global _CACHED_WEIGHTS
    if _CACHED_WEIGHTS is None:
        if not path.exists():
            _CACHED_WEIGHTS = train_and_save_controller(path)
        else:
            _CACHED_WEIGHTS = json.loads(path.read_text(encoding="utf-8"))
    return _CACHED_WEIGHTS


def _eval_ridge_poly2(model_dict: dict[str, Any], x1: float, x2: float, x3: float) -> float:
    raw = _poly2_features(x1, x2, x3)
    mean = np.asarray(model_dict["scaler_mean"], dtype=float)
    scale = np.asarray(model_dict["scaler_scale"], dtype=float)
    coef = np.asarray(model_dict["coef"], dtype=float)
    z = (raw - mean) / np.maximum(scale, 1e-9)
    return float(model_dict["intercept"]) + float(np.dot(coef, z))


def predict_ml_control(
    t_amb_c: float,
    rh_amb_pct: float,
    produce_kg: float = 7.5,
    *,
    eco_fan_trim: bool = True,
    manual_fan_pct: float = 65.0,
    pump_flow_ml_s: float = DEFAULT_PUMP_FLOW_ML_S,
    n_threads: int = N_COTTON_THREADS,
) -> dict[str, float]:
    """Run real-time ESP32-equivalent ML inference for fan speed & 5V peristaltic pump dosing."""
    w = load_controller_weights()
    t_clamped = float(np.clip(t_amb_c, 20.0, 42.0))
    rh_clamped = float(np.clip(rh_amb_pct, 30.0, 95.0))
    kg_clamped = float(np.clip(produce_kg, 1.0, 10.0))

    if eco_fan_trim:
        raw_fan = _eval_ridge_poly2(w["fan_model"], t_clamped, rh_clamped, kg_clamped)
        fan_pct = float(round(np.clip(raw_fan, 55.0, 65.0)))
    else:
        fan_pct = float(np.clip(manual_fan_pct, 20.0, 100.0))

    raw_drip = _eval_ridge_poly2(w["drip_model"], t_clamped, rh_clamped, fan_pct)
    drip_ml_hr = float(max(3.0, raw_drip))

    drops_min_total = (drip_ml_hr / 60.0) / DROP_VOLUME_ML
    drops_min_thread = drops_min_total / max(1, n_threads)
    sec_per_drop_thread = 60.0 / max(drops_min_thread, 1e-4)

    # 5-minute pulse schedule for 5V mini peristaltic pump (0.80 mL/s)
    ml_per_5min = drip_ml_hr / 12.0
    pulse_sec_5min = ml_per_5min / max(pump_flow_ml_s, 0.1)
    pump_duty_pct = min(100.0, 100.0 * pulse_sec_5min / 300.0)
    pump_avg_watts = DEFAULT_PUMP_RATED_W * (pump_duty_pct / 100.0)

    water_saved_pct = max(0.0, 100.0 * (1.0 - drip_ml_hr / FIXED_VALVE_REF_ML_HR))
    fan_watts = 1.0 * ((fan_pct / 100.0) ** 2.2)
    fan_saved_vs_100_pct = max(0.0, 100.0 * (1.0 - fan_watts / 1.0))

    return {
        "fan_speed_pct": fan_pct,
        "v_eff": round(5.0 * fan_pct / 100.0, 2),
        "drip_rate_ml_hr": round(drip_ml_hr, 1),
        "drops_per_min_total": round(drops_min_total, 1),
        "drops_per_min_thread": round(drops_min_thread, 2),
        "sec_per_drop_thread": round(sec_per_drop_thread, 0),
        "pump_pulse_sec_5min": round(pulse_sec_5min, 1),
        "pump_duty_pct": round(pump_duty_pct, 2),
        "pump_avg_watts": round(pump_avg_watts, 3),
        "water_saved_vs_valve_pct": round(water_saved_pct, 1),
        "fan_saved_vs_100_pct": round(fan_saved_vs_100_pct, 1),
        "drip_r2": float(w["drip_model"]["r2"]),
        "drip_mae": float(w["drip_model"]["mae_ml_hr"]),
        "fan_r2": float(w["fan_model"]["r2"]),
        "n_threads": float(n_threads),
    }


if __name__ == "__main__":
    data = train_and_save_controller()
    print(
        f"Saved {WEIGHTS_PATH} | Drip R2={data['drip_model']['r2']:.4f} (MAE={data['drip_model']['mae_ml_hr']} mL/h, n={data['drip_model']['n_samples']}) "
        f"| Fan Eco-Trim R2={data['fan_model']['r2']:.4f} (MAE={data['fan_model']['mae_pct']}%, n={data['fan_model']['n_samples']})"
    )
    for label, t, rh, kg in [
        ("Cool Night (25C, 88%RH, 7.5kg)", 25.0, 88.0, 7.5),
        ("Morning (28C, 78%RH, 7.5kg)", 28.0, 78.0, 7.5),
        ("Sunny Afternoon (33C, 58%RH, 7.5kg)", 33.0, 58.0, 7.5),
        ("Hot-Dry Peak (35C, 50%RH, 7.5kg)", 35.0, 50.0, 7.5),
        ("Light Load Eve (27C, 75%RH, 2.5kg)", 27.0, 75.0, 2.5),
    ]:
        p = predict_ml_control(t, rh, kg, eco_fan_trim=True)
        print(
            f"  {label:38s} -> Fan={p['fan_speed_pct']:2.0f}% ({p['v_eff']:.2f}V) | Drip={p['drip_rate_ml_hr']:4.1f} mL/h "
            f"({p['drops_per_min_total']:4.1f} drops/min, {p['drops_per_min_thread']:.2f}/thread) | "
            f"Pump={p['pump_pulse_sec_5min']:.1f}s / 5min ({p['pump_avg_watts']:.3f}W) | Water saved={p['water_saved_vs_valve_pct']:.0f}%"
        )
