// ============================================================================
// AgroCool Bio-Vault — Updated ESP32 Wokwi Simulation (v1.1-gas-purge)
// ============================================================================
// Matches the final hardware architecture:
//   - 2.4" SPI TFT (ILI9341, 240x320) with 10-Parameter AgroCool ML UI
//   - Internal & External Temp/RH sensors (DHT22 in Wokwi; AHT20 on real PCB)
//   - MQ-135 Gas potentiometer (GPIO 34) + 1S/4S Battery (GPIO 35) + Solar (GPIO 32)
//   - Offline Ridge + Arrhenius ML Shelf-Life & Grade A-D prediction
//   - Variable Fan PWM (GPIO 25) + Ethylene Gas-Purge Override (>=250 ppm -> >=85%)
//   - 6-Priority Binary Water Pump ON/OFF Hysteresis (GPIO 4, hard OFF >=92% RH)
// ============================================================================

#include <SPI.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ILI9341.h>
#include <DHT.h>
#include <cmath>
#include <cstdio>

// --- Pin Map (matches AgroCool Bio-Vault Schematic) ---
#define TFT_CS        5
#define TFT_RST       17
#define TFT_DC        16
#define TFT_MOSI      23
#define TFT_SCK       18

#define PIN_DHT_IN    21
#define PIN_DHT_OUT   22
#define PIN_GAS_ADC   34
#define PIN_BATT_ADC  35
#define PIN_SOLAR_ADC 32

#define PIN_FAN_PWM   25
#define PIN_PUMP_OUT  4
#define PIN_PURGE_LED 26

// --- Embedded ML Weights (exact agrocool-ml-v1.1-gas-purge constants) ---
static constexpr const char* MODEL_VERSION = "agrocool-ml-v1.1-gas-purge";
static constexpr float SHELF_BIAS      = 110.448645f;
static constexpr float SHELF_W_TEMP    = -3.170107f;
static constexpr float SHELF_W_RH      =  0.633933f;
static constexpr float SHELF_W_GAS     = -0.016773f;
static constexpr float SHELF_W_THERMAL = -0.034138f;

static constexpr float FAN_BIAS        = -39.075799f;
static constexpr float FAN_W_TEMP      =   3.013818f;
static constexpr float FAN_W_RH        =   0.152734f;
static constexpr float FAN_W_GAS       =   0.044841f;

static constexpr float GAS_PURGE_ON    = 250.0f;
static constexpr float GAS_PURGE_OFF   = 180.0f;
static constexpr int   GAS_PURGE_FAN   = 85;

static constexpr float PUMP_ON_TEMP_C      = 25.50f;
static constexpr float PUMP_OFF_TEMP_C     = 24.00f;
static constexpr float PUMP_DRY_ON_RH_PCT  = 78.00f;
static constexpr float PUMP_ON_MAX_RH_PCT  = 88.00f;
static constexpr float PUMP_OFF_MAX_RH_PCT = 92.00f;

// --- UI Palette (RGB565) ---
static constexpr uint16_t COLOR_HEADER_BG   = 0x1B06;
static constexpr uint16_t COLOR_CARD_BG     = 0x0907;
static constexpr uint16_t COLOR_CARD_BORDER = 0x3A8D;
static constexpr uint16_t COLOR_RING_TRACK  = 0x2A2B;
static constexpr uint16_t COLOR_DIVIDER     = 0x2965;

Adafruit_ILI9341 tft(TFT_CS, TFT_DC, TFT_RST);
DHT dhtIn(PIN_DHT_IN, DHT22);
DHT dhtOut(PIN_DHT_OUT, DHT22);

static bool     prevPumpOn     = false;
static bool     prevPurgeOn    = false;
static float    thermalHours   = 204.23f; // Example mid-trial thermal accumulation
static uint32_t lastTickMs     = 0;
static char     lastGrade      = '\0';

uint16_t gradeColor(char g) {
  if (g == 'A') return ILI9341_GREEN;
  if (g == 'B') return ILI9341_YELLOW;
  if (g == 'C') return ILI9341_ORANGE;
  return ILI9341_RED;
}

int gradeSweep(char g) {
  if (g == 'A') return 285;
  if (g == 'B') return 215;
  if (g == 'C') return 145;
  return 75;
}

void drawGradeRing(int16_t cx, int16_t cy, char grade) {
  uint16_t col = gradeColor(grade);
  int sweep = gradeSweep(grade);
  tft.fillCircle(cx, cy, 30, COLOR_RING_TRACK);
  for (int deg = 0; deg <= sweep; deg += 3) {
    float rad = (deg - 90) * 0.0174532925f;
    tft.fillCircle(cx + (int16_t)lround(27.5f * cos(rad)),
                   cy + (int16_t)lround(27.5f * sin(rad)), 2, col);
  }
  tft.fillCircle(cx, cy, 24, COLOR_CARD_BG);
  tft.setTextSize(4);
  tft.setTextColor(col);
  tft.setCursor(cx - 10, cy - 14);
  tft.print(grade);
}

void drawStaticUI() {
  tft.fillScreen(ILI9341_BLACK);
  tft.setTextWrap(false);

  // Header
  tft.fillRect(0, 0, 240, 28, COLOR_HEADER_BG);
  tft.setTextSize(2);
  tft.setTextColor(ILI9341_WHITE);
  tft.setCursor(4, 6);
  tft.print("AgroCool ML");

  // Hero card
  tft.fillRoundRect(8, 36, 224, 84, 8, COLOR_CARD_BG);
  tft.drawRoundRect(8, 36, 224, 84, 8, COLOR_CARD_BORDER);

  // Labels
  tft.setTextSize(2);
  tft.setTextColor(ILI9341_CYAN);
  tft.setCursor(4, 130); tft.print("T(I/O):");
  tft.setCursor(4, 152); tft.print("RH(I/O):");
  tft.setCursor(4, 174); tft.print("MQ-135:");
  tft.setCursor(4, 196); tft.print("Thermal:");

  tft.drawFastHLine(10, 218, 220, COLOR_DIVIDER);

  tft.setTextColor(ILI9341_ORANGE);
  tft.setCursor(4, 226); tft.print("1S/4S:");
  tft.setCursor(4, 248); tft.print("Solar:");

  tft.setTextColor(ILI9341_YELLOW);
  tft.setCursor(4,   270); tft.print("Fan:");
  tft.setCursor(116, 270); tft.print("Pump:");

  // Footer
  tft.fillRect(0, 294, 240, 26, COLOR_HEADER_BG);
  tft.setTextSize(1);
  tft.setTextColor(ILI9341_WHITE);
  tft.setCursor(42, 303);
  tft.print(MODEL_VERSION);
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_PUMP_OUT, OUTPUT);
  pinMode(PIN_PURGE_LED, OUTPUT);
  pinMode(PIN_FAN_PWM, OUTPUT);

  dhtIn.begin();
  dhtOut.begin();

  SPI.begin(TFT_SCK, -1, TFT_MOSI, TFT_CS);
  tft.begin();
  tft.setRotation(0);
  drawStaticUI();

  lastTickMs = millis();
  Serial.println("[AgroCool Wokwi] Simulation booted: agrocool-ml-v1.1-gas-purge");
}

void loop() {
  uint32_t now = millis();
  if (now - lastTickMs < 1000) return;
  float dtHrs = (now - lastTickMs) / 3600000.0f;
  lastTickMs = now;

  // 1. Read sensors
  float tIn  = dhtIn.readTemperature();
  float rhIn = dhtIn.readHumidity();
  float tOut = dhtOut.readTemperature();
  float rhOut = dhtOut.readHumidity();
  if (isnan(tIn))  tIn = 26.6f;
  if (isnan(rhIn)) rhIn = 85.0f;
  if (isnan(tOut)) tOut = 29.3f;
  if (isnan(rhOut)) rhOut = 82.1f;

  int gasRaw = analogRead(PIN_GAS_ADC);
  float gasPpm = 40.0f + (gasRaw / 4095.0f) * 460.0f; // 40..500 ppm

  int battPct = (int)lround((analogRead(PIN_BATT_ADC) / 4095.0f) * 100.0f);
  float vSolar = (analogRead(PIN_SOLAR_ADC) / 4095.0f) * 6.5f;
  bool solarChg = (vSolar >= 4.5f);

  thermalHours += tIn * dtHrs;

  // 2. Offline Ridge Shelf-Life & Grade
  float rem = SHELF_BIAS + SHELF_W_TEMP * tIn + SHELF_W_RH * rhIn
            + SHELF_W_GAS * gasPpm + SHELF_W_THERMAL * thermalHours;
  if (rem < 0.0f) rem = 0.0f;
  char grade = (rem >= 48.0f) ? 'A' : (rem >= 24.0f) ? 'B' : (rem >= 8.0f) ? 'C' : 'D';

  // 3. Fan PWM + Gas-Purge Hysteresis
  if (gasPpm >= GAS_PURGE_ON) prevPurgeOn = true;
  else if (gasPpm <= GAS_PURGE_OFF) prevPurgeOn = false;

  float fanRaw = FAN_BIAS + FAN_W_TEMP * tIn + FAN_W_RH * rhIn + FAN_W_GAS * gasPpm;
  int fanDuty = (int)lround(fminf(100.0f, fmaxf(0.0f, fanRaw)));
  if (prevPurgeOn && fanDuty < GAS_PURGE_FAN) fanDuty = GAS_PURGE_FAN;

  // 4. 6-Priority Binary Pump ON/OFF Safety Logic
  bool pumpOn = prevPumpOn;
  if (rhIn < 0.0f || rhIn > 100.0f)      pumpOn = false; // P1
  else if (rhIn >= PUMP_OFF_MAX_RH_PCT)  pumpOn = false; // P2 Hard mold cutoff
  else if (rhIn <= PUMP_DRY_ON_RH_PCT)   pumpOn = true;  // P3 Dry pad ON
  else if (tIn >= PUMP_ON_TEMP_C && rhIn <= PUMP_ON_MAX_RH_PCT) pumpOn = true; // P4
  else if (tIn <= PUMP_OFF_TEMP_C)       pumpOn = false; // P5
  prevPumpOn = pumpOn;

  // 5. Drive Actuators
  analogWrite(PIN_FAN_PWM, (fanDuty * 255) / 100);
  digitalWrite(PIN_PUMP_OUT, pumpOn ? HIGH : LOW);
  digitalWrite(PIN_PURGE_LED, prevPurgeOn ? HIGH : LOW);

  // 6. Update 10-Parameter TFT UI
  char buf[32];
  uint32_t sec = now / 1000UL;
  tft.fillRect(140, 4, 98, 20, COLOR_HEADER_BG);
  tft.setTextSize(2); tft.setTextColor(ILI9341_WHITE); tft.setCursor(142, 6);
  snprintf(buf, sizeof(buf), "%02lu:%02lu:%02lu", (sec/3600)%100, (sec%3600)/60, sec%60);
  tft.print(buf);

  tft.fillRect(14, 62, 134, 30, COLOR_CARD_BG);
  tft.setTextSize(3); tft.setTextColor(ILI9341_WHITE); tft.setCursor(16, 67);
  snprintf(buf, sizeof(buf), "~%d", (int)lround(rem));
  tft.print(buf);
  int16_t sx = tft.getCursorX();
  tft.setTextSize(1); tft.setCursor(sx + 2, 81); tft.print("hrs left");

  if (grade != lastGrade) { lastGrade = grade; drawGradeRing(186, 78, grade); }

  tft.setTextSize(2);
  tft.fillRect(88, 128, 150, 20, ILI9341_BLACK);
  tft.setTextColor(ILI9341_WHITE); tft.setCursor(88, 130);
  tft.printf("%.1f/%.1fC", tIn, tOut);

  tft.fillRect(100, 150, 138, 20, ILI9341_BLACK);
  tft.setCursor(100, 152);
  tft.printf("%.0f/%.0f%%", rhIn, rhOut);

  tft.fillRect(92, 172, 146, 20, ILI9341_BLACK);
  tft.setCursor(92, 174);
  tft.printf("%.0fppm(%d)", gasPpm, gasRaw / 4);

  tft.fillRect(104, 194, 134, 20, ILI9341_BLACK);
  tft.setCursor(104, 196);
  tft.printf("%.1f C*h", thermalHours);

  tft.fillRect(80, 224, 158, 20, ILI9341_BLACK);
  tft.setCursor(80, 226);
  tft.printf("%d%%/%d%%", battPct, battPct);

  tft.fillRect(80, 246, 158, 20, ILI9341_BLACK);
  tft.setCursor(80, 248);
  tft.printf("%.2fV ", vSolar);
  tft.setTextColor(solarChg ? ILI9341_GREEN : ILI9341_RED);
  tft.print(solarChg ? "CHG" : "OFF");

  tft.fillRect(54, 268, 56, 20, ILI9341_BLACK);
  tft.setCursor(54, 270);
  tft.setTextColor(prevPurgeOn ? ILI9341_ORANGE : ILI9341_WHITE);
  tft.printf("%d%%", fanDuty);

  tft.fillRect(178, 268, 60, 20, ILI9341_BLACK);
  tft.setCursor(178, 270);
  tft.setTextColor(pumpOn ? ILI9341_GREEN : ILI9341_ORANGE);
  tft.print(pumpOn ? "ON" : "OFF");

  Serial.printf("{\"T_in\":%.1f,\"T_out\":%.1f,\"RH_in\":%.1f,\"Gas\":%.0f,\"Rem\":%.1f,\"Grade\":\"%c\",\"Fan\":%d,\"Pump\":%s,\"Purge\":%s}\n",
                tIn, tOut, rhIn, gasPpm, rem, grade, fanDuty, pumpOn ? "true" : "false", prevPurgeOn ? "true" : "false");
}
