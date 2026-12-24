#pragma once
// ============================================================================
// AgroCool Bio-vault — Credentials Template (COPY TO secrets.h AND FILL IN)
// ============================================================================
// 1. Copy this file to `secrets.h` in the same folder.
// 2. Replace all placeholder values with your real Wi-Fi & Supabase secrets.
// 3. NEVER commit `secrets.h` to Git (it is ignored by .gitignore).
// ============================================================================

// Wi-Fi credentials
static constexpr const char *WIFI_SSID = "";
static constexpr const char *WIFI_PASSWORD = "";

// Supabase Edge Function ingest endpoint:
//   https://<YOUR_PROJECT_REF>.supabase.co/functions/v1/ingest-reading
static constexpr const char *SUPABASE_INGEST_URL = "";

// Shared device token configured as ESP32_INGEST_TOKEN in Supabase Edge
// Function secrets. Sent in the `x-device-token` HTTP header.
static constexpr const char *ESP32_INGEST_TOKEN = "";

// Optional Supabase anon/publishable key (leave "" if Edge Function JWT verify
// is off, or set it if your Supabase deployment requires `apikey` /
// `Authorization: Bearer`).
static constexpr const char *SUPABASE_ANON_KEY = "";

// Device & trial batch identifiers (stored in public.readings)
static constexpr const char *AGROCOOL_CRATE_ID = "crate-01";
static constexpr const char *AGROCOOL_BATCH_ID = "B01_AgroCool";
