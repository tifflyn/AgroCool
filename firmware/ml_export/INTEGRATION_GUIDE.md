# AgroCool ESP32 ML & Supabase Module — Integration Guide

This folder (`firmware/ml_export/`) is a **plug-and-play, IDE-agnostic C++ header package** (compatible with both **Arduino IDE** and **PlatformIO**) for your master ESP32 firmware.

- **Zero GPIO pin `#define`s** and **zero hardware driver code** (transistor, MOSFET, relay, diode, or PWM register setup stays in your hardware firmware).
- **100% offline ML inference**: losing Wi-Fi or Supabase connectivity never blocks cooling control or shelf-life grading.
- **No `mL/min` pump flow calibration required**: the water pump output is a clean binary `bool pump_on` with hysteresis and a 92% RH mold-safety cutoff.

---

## 1. Files in This Package

| File | Purpose |
|---|---|
| `model_weights.h` | Auto-generated ML weights, thresholds, and 5 parity self-test vectors (`python ml/export_to_esp32.py`). |
| `agrocool_ml_module.h` | Offline ML inference (`runInference`), `ThermalTracker` (with throttled ESP32 NVS save), and `runMlSelfTest(Serial)`. |
| `agrocool_supabase_client.h` | Non-blocking Wi-Fi reconnect + HTTPS upload helper aligned to `supabase/functions/ingest-reading`. |
| `secrets.example.h` | Credential template. Copy to `secrets.h` (gitignored) and fill in your Wi-Fi + Supabase values. |

---

## 2. Inputs & Exact Units

Pass sensor readings into `AgroCoolML::SensorInput`:

| Field | Type | Exact Unit | Notes |
|---|---|---|---|
| `temp_c` | `float` | `°C` | Chamber air temperature |
| `rh_pct` | `float` | `%RH` (`0.0–100.0`) | Chamber relative humidity |
| `gas_value` | `float` | `ppm` | MQ-135 volatile headspace gas concentration in ppm |
| `thermal_hours` | `float` | `°C·h` | Cumulative `Σ(temp_c × dt_hours)` — tracked automatically by `ThermalTracker` |

---

## 3. Outputs You Receive (`AgroCoolML::MlOutput`)

| Field | Type | Meaning |
|---|---|---|
| `valid` | `bool` | `false` if any sensor reading is `NaN`/`Inf`/out-of-range (outputs fail-safe: `fan=0`, `pump=false`). |
| `remaining_hrs` | `float` | Predicted remaining shelf life in hours (`>= 0.0`). |
| `grade` | `char` | `'A'` (`>= 48 h`), `'B'` (`>= 24 h`), `'C'` (`>= 8 h`), `'D'` (`< 8 h`). |
| `fan_duty_pct` | `int` | Variable fan speed command **`0–100`** (`%`). Automatically ramps to **`>= 85%`** during active ethylene gas-purge (`gas >= 250 ppm` until `<= 180 ppm`). Map this to your own PWM/fan driver. |
| `pump_on` | `bool` | Binary water pump command (**`true` = ON, `false` = OFF**). Map this to your own pump switch driver. |
| `gas_purge_active` | `bool` | Active ethylene gas-purge hysteresis state (`true` when blowing out high ethylene gas `>= 250 ppm`, clears at `<= 180 ppm` and returns fan to optimal cooling speed). |
| `model_version` | `const char*` | Version tag embedded at export time (e.g. `"agrocool-ml-v1.1-gas-purge"`). |

> **Optional fan stall floor:** If your physical fan stalls below a certain duty cycle (e.g. 25%), adjust `FAN_MIN_NONZERO_DUTY_PCT` in `model_weights.h` (default `0` = disabled).

---

## 4. Copy-Paste Integration Snippet (~30 Lines)

Copy `firmware/ml_export/*` into your sketch folder (Arduino IDE) or `include/` folder (PlatformIO), create `secrets.h` from `secrets.example.h`, and wire it into your master loop:

```cpp
#include "agrocool_ml_module.h"
#include "agrocool_supabase_client.h"
#include "secrets.h"

AgroCoolML::ThermalTracker thermalTracker;
AgroCoolCloud::SupabaseClient cloud;
bool prevPumpOn = false;
bool prevPurgeActive = false;
uint32_t lastUploadMs = 0;

void setup() {
    Serial.begin(115200);
    thermalTracker.begin();                     // Restores saved thermal_hours from ESP32 NVS
    AgroCoolML::runMlSelfTest(Serial);          // Verifies Python <-> C++ math parity at boot

    cloud.begin({WIFI_SSID, WIFI_PASSWORD, SUPABASE_INGEST_URL,
                 ESP32_INGEST_TOKEN, SUPABASE_ANON_KEY,
                 AGROCOOL_CRATE_ID, AGROCOOL_BATCH_ID, 4000, 15000});
}

void loop() {
    const uint32_t now = millis();
    float tempC = 25.0f, rhPct = 85.0f, gasPpm = 160.0f; // <-- Replace with your sensor reads

    AgroCoolML::SensorInput in = {tempC, rhPct, gasPpm, thermalTracker.update(tempC, now)};
    AgroCoolML::MlOutput out = AgroCoolML::runInference(in, prevPumpOn, prevPurgeActive);
    prevPumpOn = out.pump_on;
    prevPurgeActive = out.gas_purge_active;

    // <-- Apply `out.fan_duty_pct` (0..100) to your fan driver here
    // <-- Apply `out.pump_on` (true/false) to your water pump driver here
    // <-- Update your LED/display using `out.grade` and `out.remaining_hrs`

    if (cloud.ensureWiFiNonBlocking(now) && (now - lastUploadMs >= 30000UL)) {
        int httpCode = 0;
        cloud.uploadReading(in, out, &httpCode);
        lastUploadMs = now;
    }
    delay(2000);
}
```

When starting a new banana batch, call `thermalTracker.resetBatch(0.0f);` (or `740.0f` for 1-day-old ambient produce) and `cloud.setBatchId("B02_AgroCool");`.

---

## 5. Supabase Schema Alignment Note

`uploadReading()` posts strictly to `POST /functions/v1/ingest-reading` with header `x-device-token` and the 7 columns currently defined in `supabase/schema.sql` (`public.readings`):
`crate_id`, `batch_id`, `temp`, `rh`, `gas`, `thermal_hours`, `remaining_hours`.

Fields `grade`, `fan_duty_pct`, `pump_on`, and `model_version` are **not yet columns** in `public.readings` and are therefore omitted from the HTTP POST body (the dashboard computes `grade` live from `remaining_hours`).

---

## 6. Re-Exporting Weights After Real Banana Trials

Once real trial data is collected in CSV/JSON or Supabase, regenerate `model_weights.h` in one command:

```bash
# From a local CSV/JSON trial log:
python ml/export_to_esp32.py --data data/real_banana_trial.csv

# Or directly from Supabase (set SUPABASE_URL & SUPABASE_PUBLISHABLE_KEY in env):
python ml/export_to_esp32.py --source supabase
```

Then copy the updated `firmware/ml_export/model_weights.h` into your firmware and re-flash.
