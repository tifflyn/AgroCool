"""
AgroCool Bio-Vault — Lightweight ESP32-Ready ML Digital Twin Controller.

Trains two compact Degree-2 Polynomial Ridge models directly from the 1-D M-Cycle
physics solver (10W / 10D finalized prototype) — ready to be fine-tuned later on
real ESP32 sensor CSV logs and exported directly as C++ constants:

1. Auto-Drip Peristaltic Pump Model:
     drip_rate_ml_hr = g_ML(T_amb, RH_amb, fan_speed_pct)   [1.20x evap target]
   -> Converts to drops/min across 20 boiled cotton threads and 5V peristaltic
      pump pulse schedule (ON seconds per 5-minute cycle, zero night-time siphon).

2. Optional Eco-Fan Trim Model (55% - 65% PWM):
     eco_fan_pct = f_ML(T_amb, RH_amb, produce_kg)
   -> Keeps fruits as cold as possible (65% PWM in peak afternoon heat) while
      gently trimming to 55% PWM during cool Malaysian nights or light produce loads
      (-31% fan power for only +0.03 deg C).
"""

from __future__ import annotations

import json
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

WEIGHTS_PATH = Path(__file__).resolve().parent / "controller_weights.json"
DEFAULT_PUMP_FLOW_ML_S = 0.80   # Standard 5V mini peristaltic pump (~48 mL/min = 0.80 mL/s)
DEFAULT_PUMP_RATED_W = 1.50     # Peak 5V peristaltic pump power while pulsing (~300 mA)
FIXED_VALVE_REF_ML_HR = 55.3    # Peak hot-dry manual valve setting (35 C, 50% RH, 65% fan)
DROP_VOLUME_ML = 0.05           # Standard 20 drops/mL
N_COTTON_THREADS = 20           # 2 boiled cotton threads per wet channel (10W -> 20 threads)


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
