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
#ifndef ILI9341_MADCTL
#define ILI9341_MADCTL   0x36
#endif

// Portrait 240x320 UI palette (RGB565, standard RGB order)
static constexpr uint16_t COLOR_HEADER_BG   = 0x1B06; // Deep forest green (#1B6034)
static constexpr uint16_t COLOR_CARD_BG     = 0x0907; // Deep dark navy (#0E2038)
static constexpr uint16_t COLOR_CARD_BORDER = 0x3A8D; // Subtle slate border (#385068)
static constexpr uint16_t COLOR_RING_TRACK  = 0x2A2B; // Muted slate gauge track (#2E4458)
static constexpr uint16_t COLOR_DIVIDER     = 0x2965; // Subtle horizontal divider

// Portrait layout geometry constants
static constexpr int16_t SCREEN_W = 240;
static constexpr int16_t SCREEN_H = 320;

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

  // Configures portrait 240x320 mode, flips 180 deg so the 4-pin header is at
  // the top (14-pin at bottom), fixes RGB vs BGR channel order, and forces
  // logical dimensions to 240x320 so y = 240..319 is never clipped.
  void configurePortraitRGB(uint8_t baseRotation) {
    const uint8_t flippedRot = static_cast<uint8_t>((baseRotation + 2U) & 3U);
    setRotation(flippedRot);

    // Force portrait logical dimensions (prevents bottom 80px clipping/static)
    _width  = SCREEN_W;
    _height = SCREEN_H;

    // Issue MADCTL with BGR bit cleared (bit 3 = 0 -> RGB order)
    uint8_t madctl = 0x00;
    switch (flippedRot) {
      case 0: madctl = 0x40; break;               // MX
      case 1: madctl = 0x20; break;               // MV
      case 2: madctl = 0x80; break;               // MY
      case 3: madctl = 0x40 | 0x80 | 0x20; break; // MX | MY | MV
    }
    sendCommand(ILI9341_MADCTL, &madctl, 1);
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

static int gradeToSweepDeg(char grade) {
  switch (grade) {
    case 'A': return 285;
    case 'B': return 215;
    case 'C': return 145;
    case 'D':
    default:  return 75;
  }
}

// Draws the circular Grade gauge ring (dark track + colored arc + centered letter).
// Called only when mlOut.grade changes so there is zero SPI flicker.
static void drawGradeBadge(int16_t cx, int16_t cy, char grade) {
  const uint16_t gradeColor = gradeToColor(grade);
  const int sweepDeg = gradeToSweepDeg(grade);

  // Full dark track ring
  tft.fillCircle(cx, cy, 30, COLOR_RING_TRACK);

  // Colored gauge arc starting at 12 o'clock (-90 deg) clockwise
  constexpr float kDegToRad = 0.0174532925f;
  for (int deg = 0; deg <= sweepDeg; deg += 2) {
    const float rad = static_cast<float>(deg - 90) * kDegToRad;
    const int16_t px = cx + static_cast<int16_t>(std::lround(27.5f * std::cos(rad)));
    const int16_t py = cy + static_cast<int16_t>(std::lround(27.5f * std::sin(rad)));
    tft.fillCircle(px, py, 2, gradeColor);
  }

  // Hollow inner circle
  tft.fillCircle(cx, cy, 24, COLOR_CARD_BG);

  // Single bold Grade letter centered inside ring (size 4: 20x28 px)
  tft.setTextSize(4);
  tft.setTextColor(gradeColor);
  tft.setCursor(cx - 10, cy - 14);
  tft.print(grade);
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
  tft.configurePortraitRGB(TFT_ROTATION);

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

  // 1. Top Header Bar (y = 0..27) — original size 2
  tft.fillRect(0, 0, SCREEN_W, 28, COLOR_HEADER_BG);
  tft.setTextColor(ILI9341_WHITE);
  tft.setTextSize(2);
  tft.setCursor(4, 6);
  tft.print("AgroCool ML");

  // 2. Hero Card Frame (y = 36..119) — static background & border drawn once
  tft.fillRoundRect(8, 36, 224, 84, 8, COLOR_CARD_BG);
  tft.drawRoundRect(8, 36, 224, 84, 8, COLOR_CARD_BORDER);

  // 3. Static Telemetry Labels — original default font, size 2
  tft.setTextSize(2);

  tft.setTextColor(ILI9341_CYAN);
  tft.setCursor(4, 132); tft.print("T/RH:");
  tft.setCursor(4, 156); tft.print("MQ-135:");
  tft.setCursor(4, 180); tft.print("Thermal:");

  // Subtle divider between environment and power sections
  tft.drawFastHLine(10, 206, 220, COLOR_DIVIDER);

  tft.setTextColor(ILI9341_ORANGE);
  tft.setCursor(4, 215); tft.print("1S/4S:");
  tft.setCursor(4, 239); tft.print("Solar:");

  tft.setTextColor(ILI9341_YELLOW);
  tft.setCursor(4,   266); tft.print("Fan:");
  tft.setCursor(116, 266); tft.print("Pump:");

  Serial.println("[Display] Init complete.");
}

void updateDisplay(const SensorData& data,
                   const AgroCoolML::MlOutput& mlOut,
                   float thermalHours,
                   uint32_t uptimeSec) {
  char buf[48];
  tft.setTextWrap(false);

  // 1. Header Uptime (size 2, x = 140..237, y = 4..23)
  if (uptimeSec != s_lastUptimeSec) {
    s_lastUptimeSec = uptimeSec;
    const uint32_t hrs  = (uptimeSec / 3600UL) % 100UL;
    const uint32_t mins = (uptimeSec % 3600UL) / 60UL;
    const uint32_t secs = uptimeSec % 60UL;

    tft.fillRect(140, 4, 98, 20, COLOR_HEADER_BG);
    tft.setTextSize(2);
    tft.setTextColor(ILI9341_WHITE);
    tft.setCursor(142, 6);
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

    const int16_t suffixX = tft.getCursorX();
    tft.setTextSize(1);
    tft.setTextColor(ILI9341_WHITE);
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
    drawGradeBadge(186, 78, grade);
  }

  // All telemetry values use original default font, size 2
  tft.setTextSize(2);

  // 3. T / RH (y = 130..149)
  tft.fillRect(68, 130, 170, 20, ILI9341_BLACK);
  tft.setCursor(68, 132);
  if (data.ahtOk) {
    tft.setTextColor(ILI9341_WHITE);
    tft.printf("%.1fC %.1f%%", data.temperature, data.humidity);
  } else {
    tft.setTextColor(ILI9341_RED);
    tft.print("AHT ERR");
  }

  // 4. MQ-135 (y = 154..173)
  tft.fillRect(92, 154, 146, 20, ILI9341_BLACK);
  tft.setCursor(92, 156);
  tft.setTextColor(ILI9341_WHITE);
  tft.printf("%.0fppm(%d)", data.gasPpm, data.gasRaw);

  // 5. Thermal Hours (y = 178..197)
  tft.fillRect(104, 178, 134, 20, ILI9341_BLACK);
  tft.setCursor(104, 180);
  tft.setTextColor(ILI9341_WHITE);
  tft.printf("%.2f C*h", thermalHours);

  // 6. 1S / 4S Voltages (y = 213..232)
  tft.fillRect(80, 213, 158, 20, ILI9341_BLACK);
  tft.setCursor(80, 215);
  tft.setTextColor(ILI9341_WHITE);
  tft.printf("%.2fV/%.1fV", data.v1s, data.v4s);

  // 7. Solar Voltage (white) + Charging State (green CHG / red OFF) (y = 237..256)
  tft.fillRect(80, 237, 158, 20, ILI9341_BLACK);
  tft.setCursor(80, 239);
  tft.setTextColor(ILI9341_WHITE);
  tft.printf("%.2fV ", data.vSolar);
  tft.setTextColor(data.solarCharging ? ILI9341_GREEN : ILI9341_RED);
  tft.print(data.solarCharging ? "CHG" : "OFF");

  // 8. Fan & Pump (y = 264..283)
  tft.fillRect(54, 264, 56, 20, ILI9341_BLACK);
  tft.setCursor(54, 266);
  tft.setTextColor(mlOut.gas_purge_active ? ILI9341_ORANGE : ILI9341_WHITE);
  tft.printf("%d%%", mlOut.fan_duty_pct);

  tft.fillRect(178, 264, 60, 20, ILI9341_BLACK);
  tft.setCursor(178, 266);
  tft.setTextColor(mlOut.pump_on ? ILI9341_GREEN : ILI9341_ORANGE);
  tft.print(mlOut.pump_on ? "ON" : "OFF");

  // 9. Bottom Footer Status Bar (y = 294..319) — size 1 centered so full model_version fits
  const uint16_t barColor =
      (data.ahtOk && mlOut.valid) ? COLOR_HEADER_BG : ILI9341_RED;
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
