#pragma once
// ============================================================================
// AgroCool Bio-vault — Lightweight Wi-Fi + Supabase Upload Helper (ESP32)
// ============================================================================
// IDE-agnostic C++ header (Arduino IDE & PlatformIO, ESP32 core).
// Uses only built-in <WiFi.h>, <WiFiClientSecure.h>, and <HTTPClient.h>
// (no ArduinoJson or extra third-party libraries required).
//
// Design guarantees:
//   - Non-blocking Wi-Fi reconnect with cooldown: losing Wi-Fi NEVER stalls
//     offline ML inference or actuator control.
//   - Strictly aligned with `supabase/functions/ingest-reading/index.ts` and
//     `supabase/schema.sql` (`public.readings`):
//       Sent fields: crate_id, batch_id, temp, rh, gas, thermal_hours, remaining_hours
//       Auth header: x-device-token (and optional apikey / Authorization)
//   - Note on schema: `grade`, `fan_duty_pct`, `pump_on`, and `model_version`
//     are NOT columns in `public.readings` yet, so they are omitted from the
//     JSON payload to keep ingest strictly schema-valid.
// ============================================================================

#include <cstdio>
#include <cstring>

#include "agrocool_ml_module.h"

#if defined(ESP32) && defined(ARDUINO)
#include <Arduino.h>
#include <HTTPClient.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>

namespace AgroCoolCloud {

struct SupabaseConfig {
    const char* wifi_ssid;
    const char* wifi_password;
    const char* ingest_url;      // https://<ref>.supabase.co/functions/v1/ingest-reading
    const char* device_token;    // Sent as `x-device-token`
    const char* anon_key;        // Optional (can be "" or nullptr)
    const char* crate_id;        // e.g. "crate-01"
    const char* batch_id;        // e.g. "B01_AgroCool"
    uint32_t    http_timeout_ms; // Default 4000 ms (short so loop stays responsive)
    uint32_t    wifi_retry_ms;   // Default 15000 ms reconnect cooldown
};

class SupabaseClient {
public:
    SupabaseClient()
        : cfg_{nullptr, nullptr, nullptr, nullptr, nullptr, "crate-01", "B01_AgroCool", 4000UL, 15000UL},
          last_wifi_attempt_ms_(0),
          wifi_started_(false) {}

    // Non-blocking initialization: starts Wi-Fi association in station mode
    // without blocking setup().
    void begin(const SupabaseConfig& cfg) {
        cfg_ = cfg;
        if (cfg_.http_timeout_ms == 0) cfg_.http_timeout_ms = 4000UL;
        if (cfg_.wifi_retry_ms == 0) cfg_.wifi_retry_ms = 15000UL;

        WiFi.mode(WIFI_STA);
        WiFi.setAutoReconnect(true);
        if (cfg_.wifi_ssid != nullptr && cfg_.wifi_ssid[0] != '\0') {
            WiFi.begin(cfg_.wifi_ssid, cfg_.wifi_password);
            last_wifi_attempt_ms_ = millis();
            wifi_started_ = true;
        }
    }

    // Call from loop(). Non-blocking: triggers reconnect only if disconnected
    // and cooldown has elapsed. Returns true when Wi-Fi is currently connected.
    bool ensureWiFiNonBlocking(uint32_t now_ms) {
        if (WiFi.status() == WL_CONNECTED) {
            return true;
        }
        if (cfg_.wifi_ssid == nullptr || cfg_.wifi_ssid[0] == '\0') {
            return false;
        }
        if (!wifi_started_ || (now_ms - last_wifi_attempt_ms_) >= cfg_.wifi_retry_ms) {
            WiFi.disconnect(false, false);
            WiFi.begin(cfg_.wifi_ssid, cfg_.wifi_password);
            last_wifi_attempt_ms_ = now_ms;
            wifi_started_ = true;
        }
        return false;
    }

    bool isWiFiConnected() const {
        return WiFi.status() == WL_CONNECTED;
    }

    void setBatchId(const char* batch_id) {
        if (batch_id != nullptr && batch_id[0] != '\0') {
            cfg_.batch_id = batch_id;
        }
    }

    // Uploads one reading + ML shelf-life prediction to the Supabase Edge Function.
    // Returns true on HTTP 2xx; writes HTTP status code (or -1 if offline/invalid)
    // to http_status_out when non-null.
    bool uploadReading(
        const AgroCoolML::SensorInput& in,
        const AgroCoolML::MlOutput& out,
        int* http_status_out = nullptr
    ) {
        if (http_status_out != nullptr) *http_status_out = -1;

        if (!isWiFiConnected()) return false;
        if (cfg_.ingest_url == nullptr || cfg_.ingest_url[0] == '\0') return false;
        if (cfg_.device_token == nullptr || cfg_.device_token[0] == '\0') return false;
        if (!AgroCoolML::isValidSensorInput(in)) return false;

        char json_buf[320];
        int written = 0;
        const char* crate = (cfg_.crate_id != nullptr && cfg_.crate_id[0] != '\0') ? cfg_.crate_id : "crate-01";
        const char* batch = (cfg_.batch_id != nullptr && cfg_.batch_id[0] != '\0') ? cfg_.batch_id : "B01_AgroCool";

        if (out.valid && AgroCoolML::isFiniteFloat(out.remaining_hrs)) {
            written = std::snprintf(
                json_buf, sizeof(json_buf),
                "{\"crate_id\":\"%s\",\"batch_id\":\"%s\","
                "\"temp\":%.2f,\"rh\":%.2f,\"gas\":%.2f,"
                "\"thermal_hours\":%.2f,\"remaining_hours\":%.2f}",
                crate, batch,
                in.temp_c, in.rh_pct, in.gas_value,
                in.thermal_hours, out.remaining_hrs
            );
        } else {
            written = std::snprintf(
                json_buf, sizeof(json_buf),
                "{\"crate_id\":\"%s\",\"batch_id\":\"%s\","
                "\"temp\":%.2f,\"rh\":%.2f,\"gas\":%.2f,"
                "\"thermal_hours\":%.2f,\"remaining_hours\":null}",
                crate, batch,
                in.temp_c, in.rh_pct, in.gas_value,
                in.thermal_hours
            );
        }

        if (written <= 0 || static_cast<size_t>(written) >= sizeof(json_buf)) {
            return false;
        }

        WiFiClientSecure client;
        // Prototype convenience: skips root CA bundle management on ESP32.
        // For production TLS pinning, replace with client.setCACert(SUPABASE_ROOT_CA).
        client.setInsecure();

        HTTPClient http;
        http.setTimeout(static_cast<uint16_t>(cfg_.http_timeout_ms));
        if (!http.begin(client, cfg_.ingest_url)) {
            return false;
        }

        http.addHeader("Content-Type", "application/json");
        http.addHeader("x-device-token", cfg_.device_token);
        if (cfg_.anon_key != nullptr && cfg_.anon_key[0] != '\0') {
            http.addHeader("apikey", cfg_.anon_key);
            char auth_hdr[320];
            std::snprintf(auth_hdr, sizeof(auth_hdr), "Bearer %s", cfg_.anon_key);
            http.addHeader("Authorization", auth_hdr);
        }

        const int status = http.POST(reinterpret_cast<uint8_t*>(json_buf), static_cast<size_t>(written));
        http.end();

        if (http_status_out != nullptr) *http_status_out = status;
        return (status >= 200 && status < 300);
    }

private:
    SupabaseConfig cfg_;
    uint32_t       last_wifi_attempt_ms_;
    bool           wifi_started_;
};

}  // namespace AgroCoolCloud
#endif
