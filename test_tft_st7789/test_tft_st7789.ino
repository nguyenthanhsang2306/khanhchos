/*
 * Sketch test độc lập màn hình 154TFT-SPI-ST7789 ver:1.1 (240x240) trên Arduino UNO R3
 * Thư viện cần cài trong Library Manager:
 *   - Adafruit GFX Library
 *   - Adafruit ST7735 and ST7789 Library (chọn Install All để cài kèm Adafruit BusIO)
 *
 * CẢNH BÁO ĐIỆN ÁP:
 *   - VCC nối 3.3V (KHÔNG nối 5V nếu mạch không ghi rõ hỗ trợ 5V).
 *   - Các chân SPI (SCL, SDA, RES, DC, CS) nên qua mạch chuyển mức 5V->3.3V hoặc cầu phân áp.
 *   - KHÔNG dùng LED_BUILTIN (D13) vì D13 đang làm chân SPI SCK (SCL).
 *
 * Lệnh qua Serial Monitor (115200 baud):
 *   o : Xoay màn hình (0 -> 1 -> 2 -> 3)
 *   n : Đảo âm bản màu (invertDisplay ON/OFF)
 *   b : Đổi độ sáng đèn nền BLK (255 -> 128 -> 40) nếu dùng chân D6
 *   t : Chạy lại chuỗi quét màu kiểm tra điểm ảnh
 */

#include <SPI.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ST7789.h>
#include <stdio.h>

// Đặt 1 cho bản 8 chân (có chân CS -> D10). Đặt 0 cho bản 7 chân (không có CS).
#define TFT_HAS_CS   1

#define TFT_CS       (TFT_HAS_CS ? 10 : -1)
#define TFT_DC       9
#define TFT_RST      8
#define TFT_BLK      6          // Đặt -1 nếu nối thẳng chân BLK lên 3.3V
#define TFT_MOSI     11
#define TFT_SCLK     13
// 1 = Software SPI (~200-300 kHz), chạy ổn định ngay cả lúc tft.init() đi qua trở 10 kΩ;
// đặt 0 để dùng Hardware SPI nhanh hơn khi dùng trở <= 1 kΩ hoặc IC chuyển mức.
#define TFT_USE_SOFT_SPI 1

#define TFT_SPI_MODE (TFT_HAS_CS ? SPI_MODE0 : SPI_MODE3)
// 4 MHz ổn định với mạch chuyển mức hoặc trở 1k/2k; hạ xuống 1000000UL nếu dùng phân áp 10k; có thể tăng 8000000UL nếu dùng IC chuyển mức chủ động
#define TFT_SPI_HZ   500000UL

static const uint16_t COLOR_PANEL_BG = 0x10A2;

#if TFT_USE_SOFT_SPI
Adafruit_ST7789 tft = Adafruit_ST7789(TFT_CS, TFT_DC, TFT_MOSI, TFT_SCLK, TFT_RST);
#else
Adafruit_ST7789 tft = Adafruit_ST7789(TFT_CS, TFT_DC, TFT_RST);
#endif

uint8_t currentRotation = 2;
bool invertColors = false;
const uint8_t BRIGHTNESS_LEVELS[3] = {255, 128, 40};
uint8_t brightnessIdx = 0;

unsigned long lastCounterMs = 0;

static void applyBacklight() {
#if TFT_BLK >= 0
  analogWrite(TFT_BLK, BRIGHTNESS_LEVELS[brightnessIdx]);
#endif
}

static void printHelp() {
  Serial.println(F("=== Test Man Hinh 154TFT-SPI-ST7789 ver:1.1 (240x240) ==="));
  Serial.print(F("Cau hinh: HAS_CS="));
  Serial.print(TFT_HAS_CS);
  Serial.print(F(" | SOFT_SPI="));
  Serial.print(TFT_USE_SOFT_SPI);
  Serial.print(F(" | SPI_MODE="));
  Serial.print(TFT_HAS_CS ? 0 : 3);
  Serial.print(F(" | SPI_HZ="));
  Serial.println(TFT_SPI_HZ);
  Serial.println(F("Lenh: [o] Xoay | [n] Dao mau | [b] Do sang BLK | [t] Quet mau | [h] Tro giup"));
}

static void runColorSweep() {
  static const uint16_t SWEEP_COLORS[] = {
    ST77XX_RED, ST77XX_GREEN, ST77XX_BLUE, ST77XX_WHITE, ST77XX_BLACK
  };
  Serial.println(F("Dang quet mau: RED -> GREEN -> BLUE -> WHITE -> BLACK"));
  for (uint8_t i = 0; i < 5; i++) {
    tft.fillScreen(SWEEP_COLORS[i]);
    delay(450);
  }
}

static void drawStatusLine() {
  char buf[32];
  uint8_t blkVal = (TFT_BLK >= 0) ? BRIGHTNESS_LEVELS[brightnessIdx] : 255;
  snprintf(buf, sizeof(buf), "ROT:%u  INV:%s  BLK:%3u",
           currentRotation, invertColors ? "ON " : "OFF", blkVal);
  tft.setTextSize(1);
  tft.setTextColor(ST77XX_WHITE, COLOR_PANEL_BG);
  tft.setCursor(51, 150);
  tft.print(buf);
}

static void drawUptimeCounter(unsigned long nowMs) {
  unsigned long sec = nowMs / 1000UL;
  unsigned long tenths = (nowMs % 1000UL) / 100UL;
  char buf[20];
  snprintf(buf, sizeof(buf), "UP: %5lu.%lu s", sec, tenths);

  tft.setTextSize(2);
  tft.setTextColor(ST77XX_CYAN, ST77XX_BLACK);
  tft.setCursor(42, 180);
  tft.print(buf);
}

static void drawStaticScreen() {
  tft.fillScreen(ST77XX_BLACK);

  // Khung viền ngoài 240x240 để kiểm tra lệch tâm / cắt mép
  tft.drawRect(0, 0, 240, 240, ST77XX_WHITE);

  // Đánh dấu 4 góc
  tft.setTextSize(1);
  tft.fillRect(4, 4, 6, 6, ST77XX_RED);
  tft.setTextColor(ST77XX_WHITE, ST77XX_BLACK);
  tft.setCursor(14, 4);
  tft.print(F("TL"));

  tft.fillRect(230, 4, 6, 6, ST77XX_GREEN);
  tft.setCursor(214, 4);
  tft.print(F("TR"));

  tft.fillRect(4, 230, 6, 6, ST77XX_BLUE);
  tft.setCursor(14, 228);
  tft.print(F("BL"));

  tft.fillRect(230, 230, 6, 6, ST77XX_YELLOW);
  tft.setCursor(214, 228);
  tft.print(F("BR"));

  // Tiêu đề trung tâm
  tft.setTextSize(2);
  tft.setTextColor(ST77XX_WHITE, ST77XX_BLACK);
  tft.setCursor(42, 42);
  tft.print(F("154TFT ST7789"));

  tft.setTextColor(ST77XX_YELLOW, ST77XX_BLACK);
  tft.setCursor(30, 66);
  tft.print(F("ver:1.1 240x240"));

  // Dải ô màu chuẩn RGB565
  static const uint16_t SWATCHES[6] = {
    ST77XX_RED, ST77XX_GREEN, ST77XX_BLUE,
    ST77XX_YELLOW, ST77XX_CYAN, ST77XX_ORANGE
  };
  for (uint8_t i = 0; i < 6; i++) {
    int16_t x = 20 + (int16_t)i * 34;
    tft.fillRect(x, 98, 30, 24, SWATCHES[i]);
    tft.drawRect(x, 98, 30, 24, ST77XX_WHITE);
  }

  // Khung thông tin cấu hình
  tft.fillRect(20, 140, 200, 28, COLOR_PANEL_BG);
  tft.drawRect(20, 140, 200, 28, ST77XX_WHITE);
  drawStatusLine();

  drawUptimeCounter(millis());

  tft.setTextSize(1);
  tft.setTextColor(ST77XX_WHITE, ST77XX_BLACK);
  tft.setCursor(24, 212);
  tft.print(F("115200: o=rot n=inv b=blk t=test"));
}

static void handleSerialCommands() {
  while (Serial.available() > 0) {
    char cmd = (char)Serial.read();
    if (cmd == '\n' || cmd == '\r' || cmd == ' ') {
      continue;
    }

    switch (cmd) {
      case 'o':
      case 'O':
        currentRotation = (currentRotation + 1) % 4;
        tft.setRotation(currentRotation);
        drawStaticScreen();
        Serial.print(F("# Rotation = "));
        Serial.println(currentRotation);
        break;

      case 'n':
      case 'N':
        invertColors = !invertColors;
        tft.invertDisplay(invertColors);
        drawStatusLine();
        Serial.print(F("# invertDisplay = "));
        Serial.println(invertColors ? F("ON") : F("OFF"));
        break;

      case 'b':
      case 'B':
        brightnessIdx = (brightnessIdx + 1) % 3;
        applyBacklight();
        drawStatusLine();
        Serial.print(F("# Backlight = "));
        Serial.println((TFT_BLK >= 0) ? BRIGHTNESS_LEVELS[brightnessIdx] : 255);
        break;

      case 't':
      case 'T':
        runColorSweep();
        drawStaticScreen();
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

  // Giữ chân D10 ở OUTPUT HIGH để SPI phần cứng UNO R3 luôn ở chế độ Master
  // ngay cả khi chạy bản 7 chân (TFT_HAS_CS == 0)
  pinMode(10, OUTPUT);
  digitalWrite(10, HIGH);

#if TFT_BLK >= 0
  pinMode(TFT_BLK, OUTPUT);
#endif
  applyBacklight();

  Serial.println(F("Dang khoi tao ST7789..."));
  tft.init(240, 240, TFT_SPI_MODE);
#if !TFT_USE_SOFT_SPI
  tft.setSPISpeed(TFT_SPI_HZ);
#endif
  tft.setRotation(currentRotation);
  tft.invertDisplay(invertColors);
  tft.setTextWrap(false);

  runColorSweep();
  drawStaticScreen();
  lastCounterMs = millis();
  Serial.println(F("Khoi tao ST7789 xong."));
}

void loop() {
  handleSerialCommands();

  unsigned long nowMs = millis();
  if ((unsigned long)(nowMs - lastCounterMs) >= 250UL) {
    lastCounterMs = nowMs;
    drawUptimeCounter(nowMs);
  }
}
