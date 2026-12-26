#include "display_ui.h"
#include "config.h"
#include <SPI.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ILI9341.h>
#include <cmath>
#include <cstdio>
#include <cstring>

#ifndef ILI9341_NORON
#define ILI9341_NORON    0x13
#endif
#ifndef ILI9341_VSCRDEF
#define ILI9341_VSCRDEF  0x33
#endif
#ifndef ILI9341_VSCRSADD
#define ILI9341_VSCRSADD 0x37
#endif

// Portrait 240x320 UI palette (RGB565)
static constexpr uint16_t COLOR_CARD_BG     = 0x1106; // Dark navy hero card background
static constexpr uint16_t COLOR_CARD_BORDER = 0x3A6B; // Subtle slate card border
static constexpr uint16_t COLOR_DIVIDER     = 0x3186; // Subtle horizontal divider
static constexpr uint16_t COLOR_SUBTEXT     = 0xCE79; // Soft light-gray for "hrs left"

// Portrait layout geometry constants
static constexpr int16_t SCREEN_W = 240;
static constexpr int16_t SCREEN_H = 320;
static constexpr int16_t VAL_X    = 64;
static constexpr int16_t VAL_W    = SCREEN_W - VAL_X - 2; // 174 px (14 chars @ size 2)

class AgroCoolILI9341 : public Adafruit_ILI9341 {
public:
  AgroCoolILI9341(int8_t cs, int8_t dc, int8_t rst)
      : Adafruit_ILI9341(cs, dc, rst) {}

  void setAddrWindow(uint16_t x1, uint16_t y1, uint16_t w, uint16_t h) override {
    int32_t ax = static_cast<int32_t>(x1) + TFT_X_OFFSET;
    int32_t ay = static_cast<int32_t>(y1) + TFT_Y_OFFSET;
    if (ax < 0) ax = 0;
    if (ay < 0) ay = 0;
    Adafruit_ILI9341::setAddrWindow(
        static_cast<uint16_t>(ax),
        static_cast<uint16_t>(ay),
        w,
        h);
  }
};

static AgroCoolILI9341 tft(TFT_CS, TFT_DC, -1);

// Cached state for zero-flicker partial redraws
static char     s_lastGrade          = '\0';
static int      s_lastRemHrs         = -1;
static uint32_t s_lastUptimeSec      = 0xFFFFFFFFUL;
static uint16_t s_lastFooterColor    = 0xFFFF;
static char     s_lastFooterText[48] = "";

static uint16_t gradeToColor(char grade) {
  switch (grade) {
    case 'A': return ILI9341_GREEN;
    case 'B': return ILI9341_YELLOW;
    case 'C': return ILI9341_ORANGE;
    case 'D':
    default:  return ILI9341_RED;
  }
}

// Prints a value at size 2 when it fits within maxWidth px, falling back to size 1 otherwise.
static void printFitValue(int16_t x, int16_t y, int16_t maxWidth,
                          uint16_t color, const char* text) {
  const size_t len = std::strlen(text);
  const int16_t wSize2 = static_cast<int16_t>(len) * 12;
  tft.setTextColor(color);
  if (wSize2 <= maxWidth) {
    tft.setTextSize(2);
    tft.setCursor(x, y);
  } else {
    tft.setTextSize(1);
    tft.setCursor(x, y + 4);
  }
  tft.print(text);
}

void initDisplay() {
  Serial.printf("[Display] Initializing ILI9341 (SPI %lu Hz, rot=%d, xOff=%d, yOff=%d, scroll=%d)...\n",
                static_cast<unsigned long>(TFT_SPI_HZ),
                TFT_ROTATION, TFT_X_OFFSET, TFT_Y_OFFSET, TFT_SCROLL_OFFSET);

  pinMode(TFT_CS, OUTPUT);
  digitalWrite(TFT_CS, HIGH);

  pinMode(TFT_RST, OUTPUT);
  digitalWrite(TFT_RST, HIGH); delay(20);
  digitalWrite(TFT_RST, LOW);  delay(20);
  digitalWrite(TFT_RST, HIGH); delay(150);

  SPI.begin(TFT_SCK, -1, TFT_MOSI, TFT_CS);
  tft.begin(TFT_SPI_HZ);
  tft.setRotation(TFT_ROTATION);

  const uint8_t vscrdef[6] = { 0x00, 0x00, 0x01, 0x40, 0x00, 0x00 };
  tft.sendCommand(ILI9341_VSCRDEF, vscrdef, sizeof(vscrdef));

  const uint16_t scrollAddr =
      static_cast<uint16_t>(((TFT_SCROLL_OFFSET % 320) + 320) % 320);
  const uint8_t vscrsadd[2] = {
    static_cast<uint8_t>(scrollAddr >> 8),
    static_cast<uint8_t>(scrollAddr & 0xFF)
  };
  if (scrollAddr == 0) {
    tft.sendCommand(ILI9341_VSCRSADD, vscrsadd, sizeof(vscrsadd));
    tft.sendCommand(ILI9341_NORON);
  } else {
    tft.sendCommand(ILI9341_NORON);
    tft.sendCommand(ILI9341_VSCRSADD, vscrsadd, sizeof(vscrsadd));
  }

  // Reset partial-redraw caches
  s_lastGrade          = '\0';
  s_lastRemHrs         = -1;
  s_lastUptimeSec      = 0xFFFFFFFFUL;
  s_lastFooterColor    = 0xFFFF;
  s_lastFooterText[0]  = '\0';

  tft.setTextWrap(false);
  tft.fillScreen(ILI9341_BLACK);

  // 1. Top Header Bar (y = 0..27)
  tft.fillRect(0, 0, SCREEN_W, 28, ILI9341_DARKGREEN);
  tft.setTextColor(ILI9341_WHITE);
  tft.setTextSize(2);
  tft.setCursor(4, 6);
  tft.print("AgroCool ML");

  // 2. Hero Card Frame (y = 36..119) — static background & border drawn once
  tft.fillRoundRect(8, 36, 224, 84, 8, COLOR_CARD_BG);
  tft.drawRoundRect(8, 36, 224, 84, 8, COLOR_CARD_BORDER);

  // 3. Static Telemetry Labels (size 1, vertically centered against size 2 values)
  tft.setTextSize(1);

  tft.setTextColor(ILI9341_CYAN);
  tft.setCursor(8, 136); tft.print("T/RH:");
  tft.setCursor(8, 160); tft.print("MQ-135:");
  tft.setCursor(8, 184); tft.print("Thermal:");

  // Subtle divider between environment and power sections
  tft.drawFastHLine(10, 206, 220, COLOR_DIVIDER);

  tft.setTextColor(ILI9341_ORANGE);
  tft.setCursor(8, 219); tft.print("1S/4S:");
  tft.setCursor(8, 243); tft.print("Solar:");

  tft.setTextColor(ILI9341_YELLOW);
  tft.setCursor(8,   270); tft.print("Fan:");
  tft.setCursor(132, 270); tft.print("Pump:");

  Serial.println("[Display] Init complete.");
}

void updateDisplay(const SensorData& data,
                   const AgroCoolML::MlOutput& mlOut,
                   float thermalHours,
                   uint32_t uptimeSec) {
  char buf[48];
  tft.setTextWrap(false);

  // 1. Header Uptime (x = 138..237, y = 4..23)
  if (uptimeSec != s_lastUptimeSec) {
    s_lastUptimeSec = uptimeSec;
    const uint32_t hrs  = (uptimeSec / 3600UL) % 100UL;
    const uint32_t mins = (uptimeSec % 3600UL) / 60UL;
    const uint32_t secs = uptimeSec % 60UL;

    tft.fillRect(138, 4, 100, 20, ILI9341_DARKGREEN);
    tft.setTextSize(2);
    tft.setTextColor(ILI9341_WHITE);
    tft.setCursor(140, 6);
    std::snprintf(buf, sizeof(buf), "%02lu:%02lu:%02lu",
                  static_cast<unsigned long>(hrs),
                  static_cast<unsigned long>(mins),
                  static_cast<unsigned long>(secs));
    tft.print(buf);
  }

  // 2a. Hero Remaining Shelf-Life (left side of card: x = 14..147, y = 62..91)
  const int remHrs = (mlOut.remaining_hrs > 0.0f)
                         ? static_cast<int>(std::lround(mlOut.remaining_hrs))
                         : 0;
  if (remHrs != s_lastRemHrs) {
    s_lastRemHrs = remHrs;
    tft.fillRect(14, 62, 134, 30, COLOR_CARD_BG);

    std::snprintf(buf, sizeof(buf), "~%d", remHrs);
    tft.setTextSize(3);
    tft.setTextColor(ILI9341_WHITE);
    tft.setCursor(16, 67);
    tft.print(buf);

    const int16_t suffixX = tft.getCursorX() + 2;
    tft.setTextSize(1);
    tft.setTextColor(COLOR_SUBTEXT);
    tft.setCursor(suffixX, 81); // Baseline-aligned with size 3 digits
    tft.print("hrs left");
  }

  // 2b. Hero Grade Badge Ring (right side of card: cx=186, cy=78, R=30)
  //     Only redrawn when mlOut.grade changes to eliminate SPI flicker.
  char grade = mlOut.grade;
  if (grade != 'A' && grade != 'B' && grade != 'C' && grade != 'D') {
    grade = 'D';
  }
  if (grade != s_lastGrade) {
    s_lastGrade = grade;
    const uint16_t gradeColor = gradeToColor(grade);
    constexpr int16_t cx = 186;
    constexpr int16_t cy = 78;

    tft.fillCircle(cx, cy, 30, gradeColor);
    tft.fillCircle(cx, cy, 25, COLOR_CARD_BG);

    // Single large Grade letter centered inside ring (size 4: 20x28 px)
    tft.setTextSize(4);
    tft.setTextColor(gradeColor);
    tft.setCursor(cx - 10, cy - 14);
    tft.print(grade);
  }

  // 3. T / RH (y = 130..149)
  tft.fillRect(VAL_X, 130, VAL_W, 20, ILI9341_BLACK);
  if (data.ahtOk) {
    std::snprintf(buf, sizeof(buf), "%.1fC  %.1f%%", data.temperature, data.humidity);
    printFitValue(VAL_X, 132, VAL_W, ILI9341_WHITE, buf);
  } else {
    printFitValue(VAL_X, 132, VAL_W, ILI9341_RED, "AHT ERR");
  }

  // 4. MQ-135 (y = 154..173)
  tft.fillRect(VAL_X, 154, VAL_W, 20, ILI9341_BLACK);
  std::snprintf(buf, sizeof(buf), "%.0fppm (%d)", data.gasPpm, data.gasRaw);
  printFitValue(VAL_X, 156, VAL_W, ILI9341_WHITE, buf);

  // 5. Thermal Hours (y = 178..197)
  tft.fillRect(VAL_X, 178, VAL_W, 20, ILI9341_BLACK);
  std::snprintf(buf, sizeof(buf), "%.2f C*h", thermalHours);
  printFitValue(VAL_X, 180, VAL_W, ILI9341_WHITE, buf);

  // 6. 1S / 4S Voltages (y = 213..232)
  tft.fillRect(VAL_X, 213, VAL_W, 20, ILI9341_BLACK);
  std::snprintf(buf, sizeof(buf), "%.2fV/%.1fV", data.v1s, data.v4s);
  printFitValue(VAL_X, 215, VAL_W, ILI9341_WHITE, buf);

  // 7. Solar Voltage + Charging (y = 237..256)
  tft.fillRect(VAL_X, 237, VAL_W, 20, ILI9341_BLACK);
  std::snprintf(buf, sizeof(buf), "%.2fV %s",
                data.vSolar, data.solarCharging ? "CHG" : "OFF");
  printFitValue(VAL_X, 239, VAL_W,
                data.solarCharging ? ILI9341_GREEN : ILI9341_RED, buf);

  // 8. Fan & Pump (y = 264..283)
  tft.fillRect(VAL_X, 264, 62, 20, ILI9341_BLACK);
  std::snprintf(buf, sizeof(buf), "%d%%", mlOut.fan_duty_pct);
  printFitValue(VAL_X, 266, 62,
                mlOut.gas_purge_active ? ILI9341_ORANGE : ILI9341_WHITE, buf);

  tft.fillRect(172, 264, 66, 20, ILI9341_BLACK);
  printFitValue(172, 266, 66,
                mlOut.pump_on ? ILI9341_GREEN : ILI9341_ORANGE,
                mlOut.pump_on ? "ON" : "OFF");

  // 9. Bottom Footer Status Bar (y = 294..319) — only redrawn on state/text change
  const uint16_t barColor =
      (data.ahtOk && mlOut.valid) ? ILI9341_DARKGREEN : ILI9341_RED;
  const char* footerText = nullptr;
  if (!data.ahtOk) {
    footerText = "STATUS: AHT20 ERROR";
  } else if (!mlOut.valid) {
    footerText = "STATUS: ML FAIL-SAFE";
  } else {
    footerText = (mlOut.model_version != nullptr) ? mlOut.model_version : "STATUS: OK";
  }

  if (barColor != s_lastFooterColor || std::strcmp(footerText, s_lastFooterText) != 0) {
    s_lastFooterColor = barColor;
    std::strncpy(s_lastFooterText, footerText, sizeof(s_lastFooterText) - 1);
    s_lastFooterText[sizeof(s_lastFooterText) - 1] = '\0';

    tft.fillRect(0, 294, SCREEN_W, 26, barColor);
    tft.setTextSize(1);
    tft.setTextColor(ILI9341_WHITE);
    const int16_t textW = static_cast<int16_t>(std::strlen(s_lastFooterText)) * 6;
    int16_t textX = (SCREEN_W - textW) / 2;
    if (textX < 4) textX = 4;
    tft.setCursor(textX, 303);
    tft.print(s_lastFooterText);
  }
}
