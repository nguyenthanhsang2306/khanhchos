/*
 * Sketch test kết hợp: Màn hình 154TFT-SPI-ST7789 ver:1.1 (240x240) + Cảm biến âm thanh CU212906
 * Chạy trên Arduino UNO R3.
 *
 * Thư viện cần cài trong Library Manager:
 *   - Adafruit GFX Library
 *   - Adafruit ST7735 and ST7789 Library (chọn Install All để cài kèm Adafruit BusIO)
 *
 * Đấu dây nhanh:
 *   TFT ST7789 (VCC 3.3V! Tín hiệu SPI qua chuyển mức hoặc cầu phân áp):
 *     GND -> GND | VCC -> 3.3V | SCL -> D13 | SDA -> D11
 *     RES -> D8  | DC -> D9    | CS  -> D10 (nếu bản 8 chân) | BLK -> D6 (hoặc 3.3V)
 *   Cảm biến âm thanh CU212906:
 *     VCC/+ -> 5V | GND/G -> GND | AO -> A0 | DO/OUT -> D2
 *
 * Lưu ý: KHÔNG dùng LED_BUILTIN (D13) vì D13 đang làm chân SPI SCK (SCL).
 *
 * Lệnh qua Serial Monitor (115200 baud):
 *   r : Đặt lại Peak và số lần kích (TRIG)
 *   i : Đảo cực kích DO (Active-HIGH <-> Active-LOW)
 *   o : Xoay màn hình (0 -> 1 -> 2 -> 3)
 *   n : Đảo âm bản màu (invertDisplay ON/OFF)
 *   h : Hiện hướng dẫn
 */

#include <SPI.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ST7789.h>
#include <stdio.h>
#include <string.h>

// --- Cấu hình phần cứng màn hình ---
// Đặt 1 cho bản 8 chân (có chân CS -> D10). Đặt 0 cho bản 7 chân (không có CS).
#define TFT_HAS_CS   1

#define TFT_CS       (TFT_HAS_CS ? 10 : -1)
#define TFT_DC       9
#define TFT_RST      8
#define TFT_BLK      6          // Đặt -1 nếu nối thẳng chân BLK lên 3.3V

#define TFT_SPI_MODE (TFT_HAS_CS ? SPI_MODE0 : SPI_MODE3)
// 4 MHz ổn định với mạch chuyển mức hoặc trở 1k/2k; hạ xuống 1000000UL nếu dùng phân áp 10k
#define TFT_SPI_HZ   4000000UL

// --- Cấu hình cảm biến âm thanh CU212906 ---
const uint8_t PIN_SOUND_AO = A0;
const uint8_t PIN_SOUND_DO = 2;

const unsigned long SAMPLE_WINDOW_MS  = 40UL;
const unsigned long HISTORY_STEP_MS   = 80UL;
const unsigned long SERIAL_REPORT_MS  = 150UL;

const uint16_t P2P_ALERT_THRESHOLD    = 120;
const uint16_t VU_MAX_P2P             = 512;

// --- Bảng màu RGB565 ---
static const uint16_t COLOR_BG        = ST77XX_BLACK;
static const uint16_t COLOR_PANEL     = 0x10A2;
static const uint16_t COLOR_BORDER    = 0x4208;
static const uint16_t COLOR_GRID      = 0x632C;

// --- Bố cục giao diện 240x240 ---
static const int16_t VU_INNER_X       = 12;
static const int16_t VU_INNER_Y       = 97;
static const int16_t VU_INNER_W       = 216;
static const int16_t VU_INNER_H       = 22;

static const int16_t GRAPH_X          = 10;
static const int16_t GRAPH_Y          = 127;
static const int16_t GRAPH_H          = 94;
static const uint8_t HISTORY_LEN      = 44;   // 44 cột * 5 px = 220 px

Adafruit_ST7789 tft = Adafruit_ST7789(TFT_CS, TFT_DC, TFT_RST);

// --- Trạng thái runtime ---
bool doActiveLow = false;
uint8_t currentRotation = 2;
bool invertColors = false;

uint16_t peakP2P = 0;
uint32_t triggerCount = 0;
bool prevWindowTriggered = false;

// Lưu trạng thái đã vẽ để cập nhật vi sai (giảm nhấp nháy)
int8_t prevBadgeAlert = -1;
uint8_t prevBarW = 0;
uint8_t vuPeakHoldW = 0;
uint8_t prevPeakHoldW = 0;
uint8_t history[HISTORY_LEN];
uint8_t prevRendered[HISTORY_LEN];

unsigned long lastHistoryMs = 0;
unsigned long lastSerialMs = 0;

static bool readDigitalTriggered() {
  int raw = digitalRead(PIN_SOUND_DO);
  return doActiveLow ? (raw == LOW) : (raw == HIGH);
}

static uint16_t zoneColorForX(uint8_t px) {
  uint8_t halfW = (uint8_t)(VU_INNER_W / 2);
  uint8_t highW = (uint8_t)((VU_INNER_W * 4) / 5);
  if (px < halfW) {
    return ST77XX_GREEN;
  }
  if (px < highW) {
    return ST77XX_YELLOW;
  }
  return ST77XX_RED;
}

static uint8_t scaleP2P(uint16_t p2p, uint8_t maxOut) {
  if (p2p >= VU_MAX_P2P) {
    return maxOut;
  }
  return (uint8_t)(((uint32_t)p2p * (uint32_t)maxOut) / (uint32_t)VU_MAX_P2P);
}

static uint8_t getThresholdGraphY() {
  uint8_t th = scaleP2P(P2P_ALERT_THRESHOLD, (uint8_t)GRAPH_H);
  if (th == 0) {
    th = 1;
  }
  return (uint8_t)(GRAPH_Y + GRAPH_H - th);
}

static void drawStatusBadge(bool isAlert) {
  int8_t state = isAlert ? 1 : 0;
  if (state == prevBadgeAlert) {
    return;
  }
  prevBadgeAlert = state;

  uint16_t bg = isAlert ? ST77XX_RED : ST77XX_GREEN;
  uint16_t fg = isAlert ? ST77XX_WHITE : ST77XX_BLACK;

  tft.fillRect(156, 3, 78, 22, bg);
  tft.setTextSize(2);
  tft.setTextColor(fg, bg);
  tft.setCursor(isAlert ? 159 : 165, 6);
  tft.print(isAlert ? F("SOUND!") : F("QUIET"));
}

static void drawMetrics(uint16_t p2p, uint16_t lastRaw, bool doNow) {
  char line1[20];
  char line2[20];
  uint32_t shownTrig = (triggerCount > 9999UL) ? 9999UL : triggerCount;

  snprintf(line1, sizeof(line1), "P2P:%4u  PK:%4u", p2p, peakP2P);
  snprintf(line2, sizeof(line2), "AO:%4u D:%u #%4lu", lastRaw, doNow ? 1 : 0, shownTrig);

  tft.setTextSize(2);
  tft.setTextColor(ST77XX_WHITE, COLOR_PANEL);
  tft.setCursor(18, 39);
  tft.print(line1);

  tft.setTextColor(doNow ? ST77XX_YELLOW : ST77XX_CYAN, COLOR_PANEL);
  tft.setCursor(18, 64);
  tft.print(line2);
}

static void drawVUBarRange(uint8_t startX, uint8_t endX) {
  if (endX <= startX) {
    return;
  }
  const uint8_t halfW = (uint8_t)(VU_INNER_W / 2);
  const uint8_t highW = (uint8_t)((VU_INNER_W * 4) / 5);
  const uint8_t bounds[4] = {0, halfW, highW, (uint8_t)VU_INNER_W};

  for (uint8_t z = 0; z < 3; z++) {
    uint8_t s = (startX > bounds[z]) ? startX : bounds[z];
    uint8_t e = (endX < bounds[z + 1]) ? endX : bounds[z + 1];
    if (e > s) {
      tft.fillRect(VU_INNER_X + s, VU_INNER_Y, e - s, VU_INNER_H, zoneColorForX(s));
    }
  }
}

static void drawVUBar(uint16_t p2p) {
  uint8_t barW = scaleP2P(p2p, (uint8_t)VU_INNER_W);

  // Xóa vạch peak cũ trước khi cập nhật vùng thanh VU
  if (prevPeakHoldW > 1 && prevPeakHoldW <= (uint8_t)VU_INNER_W) {
    uint8_t oldX = prevPeakHoldW - 2;
    if (oldX < prevBarW) {
      tft.fillRect(VU_INNER_X + oldX, VU_INNER_Y, 2, VU_INNER_H, zoneColorForX(oldX));
    } else {
      tft.fillRect(VU_INNER_X + oldX, VU_INNER_Y, 2, VU_INNER_H, COLOR_BG);
    }
  }

  if (barW > prevBarW) {
    drawVUBarRange(prevBarW, barW);
  } else if (barW < prevBarW) {
    tft.fillRect(VU_INNER_X + barW, VU_INNER_Y, prevBarW - barW, VU_INNER_H, COLOR_BG);
  }
  prevBarW = barW;

  // Cập nhật vạch giữ đỉnh (peak-hold) rơi chậm
  if (barW >= vuPeakHoldW) {
    vuPeakHoldW = barW;
  } else if (vuPeakHoldW > 2) {
    vuPeakHoldW -= 2;
  } else {
    vuPeakHoldW = 0;
  }

  if (vuPeakHoldW > 1) {
    uint8_t tickX = vuPeakHoldW - 2;
    tft.fillRect(VU_INNER_X + tickX, VU_INNER_Y, 2, VU_INNER_H, ST77XX_WHITE);
  }
  prevPeakHoldW = vuPeakHoldW;
}

static void drawHistoryColumn(uint8_t colIdx, uint8_t entry) {
  uint8_t barH = entry & 0x7F;
  bool isAlert = (entry & 0x80) != 0;
  if (barH > (uint8_t)GRAPH_H) {
    barH = (uint8_t)GRAPH_H;
  }

  int16_t x = GRAPH_X + (int16_t)colIdx * 5;
  int16_t emptyH = (int16_t)GRAPH_H - (int16_t)barH;

  if (emptyH > 0) {
    tft.fillRect(x, GRAPH_Y, 4, emptyH, COLOR_BG);
  }
  if (barH > 0) {
    uint16_t barColor = isAlert ? ST77XX_RED : ((barH > (GRAPH_H / 2)) ? ST77XX_YELLOW : ST77XX_CYAN);
    tft.fillRect(x, GRAPH_Y + emptyH, 4, barH, barColor);
  }

  // Giữ đường ngưỡng tham chiếu nét đứt ở phần nền trống
  uint8_t thY = getThresholdGraphY();
  if ((colIdx & 0x01) == 0 && (GRAPH_Y + emptyH) > thY) {
    tft.drawFastHLine(x, thY, 4, COLOR_GRID);
  }
}

static void pushHistorySample(uint16_t p2p, bool isAlert) {
  for (uint8_t i = 0; i < HISTORY_LEN - 1; i++) {
    history[i] = history[i + 1];
  }
  uint8_t h = scaleP2P(p2p, (uint8_t)GRAPH_H) & 0x7F;
  if (isAlert) {
    h |= 0x80;
  }
  history[HISTORY_LEN - 1] = h;

  for (uint8_t i = 0; i < HISTORY_LEN; i++) {
    if (history[i] != prevRendered[i]) {
      drawHistoryColumn(i, history[i]);
      prevRendered[i] = history[i];
    }
  }
}

static void drawStaticUI() {
  tft.fillScreen(COLOR_BG);

  // Header
  tft.fillRect(0, 0, 240, 28, COLOR_PANEL);
  tft.drawFastHLine(0, 28, 240, COLOR_BORDER);
  tft.setTextSize(1);
  tft.setTextColor(ST77XX_WHITE, COLOR_PANEL);
  tft.setCursor(6, 10);
  tft.print(F("ST7789 + CU212906"));

  // Khung thông số
  tft.fillRect(10, 32, 220, 58, COLOR_PANEL);
  tft.drawRect(10, 32, 220, 58, COLOR_BORDER);

  // Khung thanh VU ngang
  tft.drawRect(10, 95, 220, 26, COLOR_BORDER);

  // Khung đồ thị lịch sử
  tft.drawRect(9, 126, 222, 96, COLOR_BORDER);

  // Chân trang hướng dẫn phím lệnh
  tft.setTextSize(1);
  tft.setTextColor(COLOR_GRID, COLOR_BG);
  tft.setCursor(27, 227);
  tft.print(F("115200: r=rst i=inv o=rot n=neg"));

  // Ép vẽ lại toàn bộ vùng động
  prevBadgeAlert = -1;
  prevBarW = 0;
  prevPeakHoldW = 0;
  memset(prevRendered, 0xFF, sizeof(prevRendered));

  drawStatusBadge(false);
  drawMetrics(0, 0, false);
  for (uint8_t i = 0; i < HISTORY_LEN; i++) {
    drawHistoryColumn(i, history[i]);
    prevRendered[i] = history[i];
  }
}

static void printHelp() {
  Serial.println(F("=== ST7789 ver:1.1 + Cam Bien Am Thanh CU212906 (115200 baud) ==="));
  Serial.println(F("Lenh: [r] Reset Peak/Trig | [i] Dao cuc DO | [o] Xoay | [n] Dao mau | [h] Help"));
  Serial.print(F("Cau hinh: TFT_HAS_CS="));
  Serial.print(TFT_HAS_CS);
  Serial.print(F(" | DO="));
  Serial.println(doActiveLow ? F("Active-LOW") : F("Active-HIGH"));
}

static void handleSerialCommands() {
  while (Serial.available() > 0) {
    char cmd = (char)Serial.read();
    if (cmd == '\n' || cmd == '\r' || cmd == ' ') {
      continue;
    }

    switch (cmd) {
      case 'r':
      case 'R':
        peakP2P = 0;
        triggerCount = 0;
        vuPeakHoldW = 0;
        prevWindowTriggered = false;
        memset(history, 0, sizeof(history));
        memset(prevRendered, 0xFF, sizeof(prevRendered));
        for (uint8_t i = 0; i < HISTORY_LEN; i++) {
          drawHistoryColumn(i, 0);
          prevRendered[i] = 0;
        }
        Serial.println(F("# Da reset Peak, Trigger va do thi"));
        break;

      case 'i':
      case 'I':
        doActiveLow = !doActiveLow;
        prevWindowTriggered = false;
        Serial.print(F("# Cuc kich DO: "));
        Serial.println(doActiveLow ? F("Active-LOW") : F("Active-HIGH"));
        break;

      case 'o':
      case 'O':
        currentRotation = (currentRotation + 1) % 4;
        tft.setRotation(currentRotation);
        drawStaticUI();
        Serial.print(F("# Rotation = "));
        Serial.println(currentRotation);
        break;

      case 'n':
      case 'N':
        invertColors = !invertColors;
        tft.invertDisplay(invertColors);
        Serial.print(F("# invertDisplay = "));
        Serial.println(invertColors ? F("ON") : F("OFF"));
        break;

      case 'h':
      case 'H':
        printHelp();
        break;

      default:
        break;
    }
  }
}

void setup() {
  Serial.begin(115200);
  printHelp();

  pinMode(PIN_SOUND_DO, INPUT);

  // Giữ D10 ở OUTPUT HIGH để đảm bảo SPI phần cứng luôn ở chế độ Master
  pinMode(10, OUTPUT);
  digitalWrite(10, HIGH);

#if TFT_BLK >= 0
  pinMode(TFT_BLK, OUTPUT);
  analogWrite(TFT_BLK, 255);
#endif

  tft.init(240, 240, TFT_SPI_MODE);
  tft.setSPISpeed(TFT_SPI_HZ);
  tft.setRotation(currentRotation);
  tft.invertDisplay(invertColors);
  tft.setTextWrap(false);

  memset(history, 0, sizeof(history));
  drawStaticUI();

  lastHistoryMs = millis();
  lastSerialMs = millis();
}

void loop() {
  handleSerialCommands();

  unsigned long startMs = millis();
  uint16_t minVal = 1023;
  uint16_t maxVal = 0;
  uint16_t lastRaw = 0;
  bool doTriggered = false;

  while ((unsigned long)(millis() - startMs) < SAMPLE_WINDOW_MS) {
    uint16_t val = (uint16_t)analogRead(PIN_SOUND_AO);
    if (val < minVal) {
      minVal = val;
    }
    if (val > maxVal) {
      maxVal = val;
    }
    lastRaw = val;

    if (readDigitalTriggered()) {
      doTriggered = true;
    }
  }

  uint16_t p2p = (maxVal >= minVal) ? (maxVal - minVal) : 0;
  if (p2p > peakP2P) {
    peakP2P = p2p;
  }

  if (doTriggered && !prevWindowTriggered) {
    triggerCount++;
  }
  prevWindowTriggered = doTriggered;

  bool isAlert = doTriggered || (p2p >= P2P_ALERT_THRESHOLD);

  drawStatusBadge(isAlert);
  drawMetrics(p2p, lastRaw, doTriggered);
  drawVUBar(p2p);

  unsigned long nowMs = millis();
  if ((unsigned long)(nowMs - lastHistoryMs) >= HISTORY_STEP_MS) {
    lastHistoryMs = nowMs;
    pushHistorySample(p2p, isAlert);
  }

  if ((unsigned long)(nowMs - lastSerialMs) >= SERIAL_REPORT_MS) {
    lastSerialMs = nowMs;
    Serial.print(F("AO:"));
    Serial.print(lastRaw);
    Serial.print(F(" P2P:"));
    Serial.print(p2p);
    Serial.print(F(" PK:"));
    Serial.print(peakP2P);
    Serial.print(F(" DO:"));
    Serial.print(doTriggered ? 1 : 0);
    Serial.print(F(" TRIG:"));
    Serial.print(triggerCount);
    Serial.println(isAlert ? F(" [SOUND]") : F(" [QUIET]"));
  }
}
