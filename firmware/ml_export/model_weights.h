#pragma once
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

namespace AgroCoolML {

// --- Provenance & Metadata ---
static constexpr const char* MODEL_VERSION         = "agrocool-ml-v1.1-gas-purge";
static constexpr const char* MODEL_EXPORTED_UTC    = "2026-12-25T15:55:36Z";
static constexpr const char* MODEL_DATA_PROVENANCE = "sample_file:data/sample_trial.json_rows:41_batches:6";
static constexpr const char* SHELF_VALIDATION_MODE = "group_shuffle_split";
static constexpr float       SHELF_EVAL_MAE_HRS    = 2.5471f;
static constexpr float       SHELF_EVAL_R2         = 0.9763f;

// --- 1. Shelf-Life Ridge Model (Unscaled Raw Physical Units) ---
// remaining_hrs = max(0.0f, SHELF_BIAS + SHELF_W_TEMP*T + SHELF_W_RH*RH
//                          + SHELF_W_GAS*Gas + SHELF_W_THERMAL*ThermalHours)
static constexpr float SHELF_BIAS      = 110.448645f;
static constexpr float SHELF_W_TEMP    = -3.170107f;
static constexpr float SHELF_W_RH      = 0.633933f;
static constexpr float SHELF_W_GAS     = -0.016773f;
static constexpr float SHELF_W_THERMAL = -0.034138f;

// --- 2. Freshness Grade Thresholds (Remaining Hours) ---
static constexpr float GRADE_A_MIN_HOURS = 48.0f;  // >= 48 h -> 'A' (Fresh)
static constexpr float GRADE_B_MIN_HOURS = 24.0f;  // >= 24 h -> 'B' (Sell Soon)
static constexpr float GRADE_C_MIN_HOURS = 8.0f;  // >=  8 h -> 'C' (Urgent)
                                                                      // <   8 h -> 'D' (Spoiling)

// --- 3. Variable Fan Speed Ridge Model (Unscaled Raw Units -> 0..100%) ---
// fan_raw = FAN_BIAS + FAN_W_TEMP*T + FAN_W_RH*RH + FAN_W_GAS*Gas
static constexpr float FAN_BIAS               = -39.075799f;
static constexpr float FAN_W_TEMP             = 3.013818f;
static constexpr float FAN_W_RH               = 0.152734f;
static constexpr float FAN_W_GAS              = 0.044841f;
static constexpr int   FAN_MIN_DUTY_PCT       = 0;
static constexpr int   FAN_MAX_DUTY_PCT       = 100;
// Optional software floor for non-zero fan duty (0 = disabled).
// Set e.g. 25 if your physical fan stalls at very low duty cycles.
static constexpr int   FAN_MIN_NONZERO_DUTY_PCT = 0;

// --- 3B. Active Fan Ethylene Gas-Purge Hysteresis (Replaces KMnO4 Scrubber) ---
// When MQ-135 gas >= GAS_PURGE_ON_PPM, fan boosts to >= GAS_PURGE_MIN_FAN_PCT (up to 100%).
// Once gas drops <= GAS_PURGE_OFF_PPM, fan returns smoothly to optimal Ridge cooling speed.
static constexpr float GAS_PURGE_ON_PPM       = 250.0f;
static constexpr float GAS_PURGE_OFF_PPM      = 180.0f;
static constexpr int   GAS_PURGE_MIN_FAN_PCT  = 85;

// --- 4. Binary Water Pump ON/OFF Hysteresis Thresholds ---
// Zero mL/min flow-rate calibration required. Fails safe to OFF (false) on NaN.
static constexpr float PUMP_ON_TEMP_C      = 25.50f;   // Turn ON if T >= 25.5 C (and RH <= 88%)
static constexpr float PUMP_OFF_TEMP_C     = 24.00f;  // Turn OFF if T <= 24.0 C (1.5 C deadband)
static constexpr float PUMP_DRY_ON_RH_PCT  = 78.00f; // Turn ON if RH <= 78% (pad/air drying)
static constexpr float PUMP_ON_MAX_RH_PCT  = 88.00f; // Block temp-based ON if RH > 88%
static constexpr float PUMP_OFF_MAX_RH_PCT = 92.00f; // Hard mold-safety cutoff if RH >= 92%

// --- 5. Embedded Python <-> C++ Parity Self-Test Vectors ---
struct MlParityVector {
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
};

static constexpr size_t ML_PARITY_VECTOR_COUNT = 5;
static constexpr MlParityVector ML_PARITY_VECTORS[ML_PARITY_VECTOR_COUNT] = {
    {"cool_fresh_grade_a", 23.200f, 86.000f, 140.000f, 120.000f, false, 84.9756f, 'A', 50, false},
    {"warm_cooling_demand", 28.500f, 72.000f, 240.000f, 520.000f, false, 43.9664f, 'B', 69, true},
    {"hysteresis_hold_on", 24.800f, 84.000f, 320.000f, 950.000f, true, 47.2817f, 'B', 85, true},
    {"high_rh_mold_cutoff", 29.000f, 94.000f, 480.000f, 1400.000f, true, 22.2607f, 'C', 85, false},
    {"hot_high_gas_urgent", 33.500f, 62.000f, 720.000f, 2200.000f, false, 0.0000f, 'D', 100, true},
};

}  // namespace AgroCoolML
