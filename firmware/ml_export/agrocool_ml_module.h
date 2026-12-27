#pragma once
// ============================================================================
// AgroCool Bio-vault — Offline Edge-ML Inference & Thermal Tracker Module
// ============================================================================
// IDE-agnostic C++ header (compatible with both Arduino IDE and PlatformIO).
// 100% OFFLINE: zero Wi-Fi/HTTP dependencies, zero GPIO pin definitions,
// zero transistor/MOSFET/relay/PWM hardware driver code.
//
// Outputs clean actuator decisions for your hardware driver layer:
//   - int  fan_duty_pct  (0..100 integer duty cycle)
//   - bool pump_on       (true = ON, false = OFF, with hysteresis & 92% RH cutoff)
//   - float remaining_hrs & char grade ('A', 'B', 'C', 'D')
// ============================================================================

#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <cstring>

#include "model_weights.h"

#ifdef ARDUINO
#include <Arduino.h>
#endif

#if defined(ESP32) && defined(ARDUINO)
#include <Preferences.h>
#endif

namespace AgroCoolML {

// ----------------------------------------------------------------------------
// Data Structures
// ----------------------------------------------------------------------------
struct SensorInput {
    float temp_c;        // Chamber air temperature (degC)
    float rh_pct;        // Chamber relative humidity (0.0 .. 100.0 %RH)
    float gas_value;     // Headspace volatile gas concentration (ppm, MQ-135)
    float thermal_hours; // Cumulative thermal exposure (degC*h)
};

struct MlOutput {
    bool        valid;            // false if any sensor input was NaN/Inf/out-of-bounds
    float       remaining_hrs;    // Predicted remaining shelf life in hours (>= 0.0f)
    char        grade;            // 'A' (>=48h), 'B' (>=24h), 'C' (>=8h), 'D' (<8h)
    int         fan_duty_pct;     // Variable fan speed command: integer 0..100
    bool        gas_purge_active; // true when fan is boosted to purge elevated ethylene gas
    bool        pump_on;          // Binary water pump command: true=ON, false=OFF
    const char* model_version;    // Embedded MODEL_VERSION tag
};

// ----------------------------------------------------------------------------
// Validation & Core Inference Functions
// ----------------------------------------------------------------------------
inline bool isFiniteFloat(float v) {
    return std::isfinite(v) != 0;
}

inline bool isValidSensorInput(const SensorInput& in) {
    if (!isFiniteFloat(in.temp_c) || !isFiniteFloat(in.rh_pct) ||
        !isFiniteFloat(in.gas_value) || !isFiniteFloat(in.thermal_hours)) {
        return false;
    }
    if (in.rh_pct < 0.0f || in.rh_pct > 100.0f) return false;
    if (in.gas_value < 0.0f || in.thermal_hours < 0.0f) return false;
    return true;
}

inline float predictRemainingHours(
    float temp_c,
    float rh_pct,
    float gas_value,
    float thermal_hours
) {
    if (!isFiniteFloat(temp_c) || !isFiniteFloat(rh_pct) ||
        !isFiniteFloat(gas_value) || !isFiniteFloat(thermal_hours)) {
        return 0.0f;
    }
    const float raw = SHELF_BIAS
                    + SHELF_W_TEMP    * temp_c
                    + SHELF_W_RH      * rh_pct
                    + SHELF_W_GAS     * gas_value
                    + SHELF_W_THERMAL * thermal_hours;
    return (raw > 0.0f) ? raw : 0.0f;
}

inline char classifyGrade(float remaining_hrs) {
    if (!isFiniteFloat(remaining_hrs)) return 'D';
    if (remaining_hrs >= GRADE_A_MIN_HOURS) return 'A';
    if (remaining_hrs >= GRADE_B_MIN_HOURS) return 'B';
    if (remaining_hrs >= GRADE_C_MIN_HOURS) return 'C';
    return 'D';
}

inline bool computeGasPurgeActive(float gas_value, bool prev_purge_active = false) {
    if (!isFiniteFloat(gas_value) || gas_value < 0.0f) return false;
    if (gas_value >= GAS_PURGE_ON_PPM) return true;
    if (gas_value <= GAS_PURGE_OFF_PPM) return false;
    return prev_purge_active;
}

inline int computeFanDutyPct(
    float temp_c,
    float rh_pct,
    float gas_value,
    bool  prev_purge_active = false
) {
    if (!isFiniteFloat(temp_c) || !isFiniteFloat(rh_pct) || !isFiniteFloat(gas_value)) {
        return 0;  // Fail-safe
    }
    const float raw = FAN_BIAS
                    + FAN_W_TEMP * temp_c
                    + FAN_W_RH   * rh_pct
                    + FAN_W_GAS  * gas_value;
    float clamped = raw;
    if (clamped < static_cast<float>(FAN_MIN_DUTY_PCT)) clamped = static_cast<float>(FAN_MIN_DUTY_PCT);
    if (clamped > static_cast<float>(FAN_MAX_DUTY_PCT)) clamped = static_cast<float>(FAN_MAX_DUTY_PCT);

    int duty = static_cast<int>(std::floor(clamped + 0.5f));
    const bool purge_active = computeGasPurgeActive(gas_value, prev_purge_active);
    if (purge_active && duty < GAS_PURGE_MIN_FAN_PCT) {
        duty = GAS_PURGE_MIN_FAN_PCT;
    }
    if (duty > 0 && FAN_MIN_NONZERO_DUTY_PCT > 0 && duty < FAN_MIN_NONZERO_DUTY_PCT) {
        duty = FAN_MIN_NONZERO_DUTY_PCT;
    }
    if (duty < 0) duty = 0;
    if (duty > 100) duty = 100;
    return duty;
}

inline bool computePumpOn(float temp_c, float rh_pct, bool prev_pump_on) {
    // 1. Fail-safe OFF on invalid sensor readings
    if (!isFiniteFloat(temp_c) || !isFiniteFloat(rh_pct) || rh_pct < 0.0f || rh_pct > 100.0f) {
        return false;
    }
    // 2. Hard mold-prevention safety cutoff
    if (rh_pct >= PUMP_OFF_MAX_RH_PCT) {
        return false;
    }
    // 3. Turn ON when air/pad is too dry
    if (rh_pct <= PUMP_DRY_ON_RH_PCT) {
        return true;
    }
    // 4. Turn ON when chamber is warm and humidity is safely below upper bound
    if (temp_c >= PUMP_ON_TEMP_C && rh_pct <= PUMP_ON_MAX_RH_PCT) {
        return true;
    }
    // 5. Turn OFF once chamber has cooled below lower hysteresis threshold
    if (temp_c <= PUMP_OFF_TEMP_C) {
        return false;
    }
    // 6. Hysteresis deadband: keep previous pump state to prevent chattering
    return prev_pump_on;
}

inline MlOutput runInference(const SensorInput& in, bool prev_pump_on, bool prev_purge_active = false) {
    MlOutput out;
    out.model_version = MODEL_VERSION;

    if (!isValidSensorInput(in)) {
        out.valid            = false;
        out.remaining_hrs    = 0.0f;
        out.grade            = 'D';
        out.fan_duty_pct     = 0;
        out.gas_purge_active = false;
        out.pump_on          = false;  // Fail-safe OFF
        return out;
    }

    out.valid            = true;
    out.remaining_hrs    = predictRemainingHours(in.temp_c, in.rh_pct, in.gas_value, in.thermal_hours);
    out.grade            = classifyGrade(out.remaining_hrs);
    out.gas_purge_active = computeGasPurgeActive(in.gas_value, prev_purge_active);
    out.fan_duty_pct     = computeFanDutyPct(in.temp_c, in.rh_pct, in.gas_value, prev_purge_active);
    out.pump_on          = computePumpOn(in.temp_c, in.rh_pct, prev_pump_on);
    return out;
}

// ----------------------------------------------------------------------------
// Thermal Exposure Accumulator (Exact Python Parity + Optional ESP32 NVS Save)
// ----------------------------------------------------------------------------
// Formula: thermal_hours += temp_c * (dt_ms / 3600000.0f)
// Saves to ESP32 NVS Flash every 3 seconds (3000 ms) by default.
// Accumulates while batch_active_ is true, and pauses when markSold() is called
// until resetBatch() starts the next batch.
class ThermalTracker {
public:
    explicit ThermalTracker(uint32_t nvs_save_interval_ms = 3000UL)
        : thermal_hours_(0.0f),
          last_update_ms_(0),
          last_save_ms_(0),
          save_interval_ms_(nvs_save_interval_ms),
          has_prev_time_(false),
          batch_active_(true),
          nvs_enabled_(false) {}

    void begin(const char* nvs_namespace = "agrocool_ml") {
#if defined(ESP32) && defined(ARDUINO)
        if (prefs_.begin(nvs_namespace, false)) {
            nvs_enabled_ = true;
            float saved = prefs_.getFloat("thermal_hrs", 0.0f);
            if (isFiniteFloat(saved) && saved >= 0.0f) {
                thermal_hours_ = saved;
            }
            batch_active_ = prefs_.getBool("batch_active", true);
        }
#else
        (void)nvs_namespace;
#endif
        has_prev_time_ = false;
    }

    // Call periodically with chamber temp (degC) and millis().
    // Automatically handles uint32_t millis() wraparound.
    // Pauses accumulation if the batch has been marked as sold.
    float update(float temp_c, uint32_t now_ms) {
        if (!batch_active_) {
            last_update_ms_ = now_ms;
            return thermal_hours_;
        }
        if (!isFiniteFloat(temp_c) || temp_c < -10.0f || temp_c > 85.0f) {
            return thermal_hours_;
        }
        if (!has_prev_time_) {
            last_update_ms_ = now_ms;
            last_save_ms_   = now_ms;
            has_prev_time_  = true;
            return thermal_hours_;
        }

        const uint32_t dt_ms = now_ms - last_update_ms_;
        last_update_ms_ = now_ms;

        // Guard against zero-delta or implausible clock jumps (> 24 hours in one step)
        if (dt_ms > 0 && dt_ms <= 86400000UL) {
            const float dt_hours = static_cast<float>(dt_ms) / 3600000.0f;
            if (temp_c > 0.0f) {
                thermal_hours_ += temp_c * dt_hours;
            }
        }

        if (nvs_enabled_ && (now_ms - last_save_ms_) >= save_interval_ms_) {
            saveNow();
            last_save_ms_ = now_ms;
        }
        return thermal_hours_;
    }

    float getThermalHours() const {
        return thermal_hours_;
    }

    bool isBatchActive() const {
        return batch_active_;
    }

    void setThermalHours(float hours) {
        if (isFiniteFloat(hours) && hours >= 0.0f) {
            thermal_hours_ = hours;
        }
    }

    // Call when farmer clicks "Start New Batch" (e.g., 0.0f for freshly picked,
    // or 740.0f for 1-day-old produce with prior ambient exposure).
    void resetBatch(float initial_thermal_hours = 0.0f) {
        thermal_hours_ = (isFiniteFloat(initial_thermal_hours) && initial_thermal_hours >= 0.0f)
                       ? initial_thermal_hours
                       : 0.0f;
        batch_active_  = true;
        has_prev_time_ = false;
        saveNow();
    }

    // Call when farmer marks the batch as sold; freezes thermal_hours accumulation
    // until resetBatch() is invoked for the next harvest.
    void markSold() {
        batch_active_  = false;
        has_prev_time_ = false;
        saveNow();
    }

    void saveNow() {
#if defined(ESP32) && defined(ARDUINO)
        if (nvs_enabled_) {
            prefs_.putFloat("thermal_hrs", thermal_hours_);
            prefs_.putBool("batch_active", batch_active_);
        }
#endif
    }

private:
    float    thermal_hours_;
    uint32_t last_update_ms_;
    uint32_t last_save_ms_;
    uint32_t save_interval_ms_;
    bool     has_prev_time_;
    bool     batch_active_;
    bool     nvs_enabled_;
#if defined(ESP32) && defined(ARDUINO)
    Preferences prefs_;
#endif
};

// ----------------------------------------------------------------------------
// Webpage -> ESP32 Batch Command Helper (BLE NUS RX / Serial / HTTP JSON)
// ----------------------------------------------------------------------------
// Supported JSON payloads sent by web_app/app.js:
//   {"cmd":"reset_batch","batch_id":"B01_Banana","initial_thermal_hours":0}
//   {"cmd":"reset_batch","batch_id":"B02_Banana","initial_thermal_hours":740}
//   {"cmd":"mark_sold","batch_id":"B01_Banana"}
enum class BatchCommandResult {
    NONE = 0,
    RESET_BATCH,
    MARK_SOLD
};

inline BatchCommandResult handleBatchCommandJson(const char* json, ThermalTracker& tracker) {
    if (json == nullptr || json[0] == '\0') {
        return BatchCommandResult::NONE;
    }

    if (std::strstr(json, "\"reset_batch\"") != nullptr) {
        float init_hrs = 0.0f;
        const char* key = std::strstr(json, "\"initial_thermal_hours\"");
        if (key != nullptr) {
            const char* colon = std::strchr(key, ':');
            if (colon != nullptr) {
                char* endptr = nullptr;
                const float parsed = std::strtof(colon + 1, &endptr);
                if (endptr != (colon + 1) && isFiniteFloat(parsed) && parsed >= 0.0f) {
                    init_hrs = parsed;
                }
            }
        }
        tracker.resetBatch(init_hrs);
        return BatchCommandResult::RESET_BATCH;
    }

    if (std::strstr(json, "\"mark_sold\"") != nullptr) {
        tracker.markSold();
        return BatchCommandResult::MARK_SOLD;
    }

    return BatchCommandResult::NONE;
}

// ----------------------------------------------------------------------------
// Built-In Python <-> C++ Parity Self-Test
// ----------------------------------------------------------------------------
inline bool runMlSelfTestSilent(float float_tol = 0.05f, size_t* failed_count_out = nullptr) {
    size_t failed = 0;
    for (size_t i = 0; i < ML_PARITY_VECTOR_COUNT; ++i) {
        const MlParityVector& v = ML_PARITY_VECTORS[i];
        const SensorInput in = {v.temp_c, v.rh_pct, v.gas_value, v.thermal_hours};
        const MlOutput out = runInference(in, v.prev_pump_on);

        const float rem_err = std::fabs(out.remaining_hrs - v.expected_remaining_hrs);
        const bool ok = out.valid
                     && (rem_err <= float_tol)
                     && (out.grade == v.expected_grade)
                     && (out.fan_duty_pct == v.expected_fan_duty_pct)
                     && (out.pump_on == v.expected_pump_on);
        if (!ok) {
            ++failed;
        }
    }
    if (failed_count_out != nullptr) {
        *failed_count_out = failed;
    }
    return (failed == 0);
}

#ifdef ARDUINO
inline bool runMlSelfTest(Stream& out_stream, float float_tol = 0.05f) {
    size_t failed = 0;
    out_stream.println(F("=== AgroCool ML Parity Self-Test ==="));
    out_stream.print(F("Model: "));
    out_stream.print(MODEL_VERSION);
    out_stream.print(F(" | Provenance: "));
    out_stream.println(MODEL_DATA_PROVENANCE);

    for (size_t i = 0; i < ML_PARITY_VECTOR_COUNT; ++i) {
        const MlParityVector& v = ML_PARITY_VECTORS[i];
        const SensorInput in = {v.temp_c, v.rh_pct, v.gas_value, v.thermal_hours};
        const MlOutput res = runInference(in, v.prev_pump_on);

        const float rem_err = std::fabs(res.remaining_hrs - v.expected_remaining_hrs);
        const bool ok = res.valid
                     && (rem_err <= float_tol)
                     && (res.grade == v.expected_grade)
                     && (res.fan_duty_pct == v.expected_fan_duty_pct)
                     && (res.pump_on == v.expected_pump_on);
        if (!ok) {
            ++failed;
        }
        out_stream.print(ok ? F("[PASS] ") : F("[FAIL] "));
        out_stream.print(v.name);
        out_stream.print(F(" | rem="));
        out_stream.print(res.remaining_hrs, 2);
        out_stream.print(F("h (exp "));
        out_stream.print(v.expected_remaining_hrs, 2);
        out_stream.print(F("h) | grade="));
        out_stream.print(res.grade);
        out_stream.print(F(" | fan="));
        out_stream.print(res.fan_duty_pct);
        out_stream.print(F("% | pump="));
        out_stream.println(res.pump_on ? F("ON") : F("OFF"));
    }

    out_stream.print(F("Result: "));
    out_stream.print(ML_PARITY_VECTOR_COUNT - failed);
    out_stream.print(F("/"));
    out_stream.print(ML_PARITY_VECTOR_COUNT);
    out_stream.println(F(" passed."));
    return (failed == 0);
}
#endif

}  // namespace AgroCoolML
