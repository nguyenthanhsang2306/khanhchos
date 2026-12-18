// ESP32-S3 standalone ST7789 1.54" 240x240 Hardware SPI diagnostic (zero external libraries).
// Verify Stage 2 PCB-locked GPIOs before wiring: no SD card inserted (GPIO38 used as TFT_CS).
#include <Arduino.h>
#include <SPI.h>
#include <esp_flash.h>
#include <esp_heap_caps.h>
#include <esp_psram.h>
#include <esp_system.h>
#include <esp_timer.h>

#if !defined(CONFIG_IDF_TARGET_ESP32S3)
#error Select an ESP32-S3 board before compiling.
#endif

// Locked Stage 2 GPIO mapping for PCB V1695 (ESP32-S3 WROOM) + 1.54TFT-SPI-ST7789 Ver:1.1
// Wiring: GND->GND, VCC->3V3, SCL->21, SDA->47, RST->2, DC->14, CS->38, BL->3V3
static const int8_t TFT_SCL = 21;  // SPI2 SCLK (clean pin)
static const int8_t TFT_SDA = 47;  // SPI2 MOSI (clean pin)
static const int8_t TFT_DC  = 14;  // Data/Command (clean pin)
static const int8_t TFT_RST = 2;   // Hardware Reset (shares onboard IO2 LED)
static const int8_t TFT_CS  = 38;  // Chip Select (reuses SD_CMD; keep MicroSD slot empty)

static const uint16_t TFT_WIDTH  = 240;
static const uint16_t TFT_HEIGHT = 240;

// RGB565 colors
static const uint16_t COLOR_BLACK   = 0x0000;
static const uint16_t COLOR_WHITE   = 0xFFFF;
static const uint16_t COLOR_RED     = 0xF800;
static const uint16_t COLOR_GREEN   = 0x07E0;
static const uint16_t COLOR_BLUE    = 0x001F;
static const uint16_t COLOR_YELLOW  = 0xFFE0;
static const uint16_t COLOR_CYAN    = 0x07FF;
static const uint16_t COLOR_MAGENTA = 0xF81F;

// ST7789 commands
static const uint8_t CMD_SWRESET = 0x01;
static const uint8_t CMD_SLPOUT  = 0x11;
static const uint8_t CMD_NORON   = 0x13;
static const uint8_t CMD_INVOFF  = 0x20;
static const uint8_t CMD_INVON   = 0x21;
static const uint8_t CMD_DISPON  = 0x29;
static const uint8_t CMD_CASET   = 0x2A;
static const uint8_t CMD_RASET   = 0x2B;
static const uint8_t CMD_RAMWR   = 0x2C;
static const uint8_t CMD_MADCTL  = 0x36;
static const uint8_t CMD_COLMOD  = 0x3A;

static const uint32_t SPI_SPEEDS_HZ[] = {4000000UL, 10000000UL, 20000000UL, 40000000UL};
static const size_t SPI_SPEED_COUNT = sizeof(SPI_SPEEDS_HZ) / sizeof(SPI_SPEEDS_HZ[0]);

SPIClass tftSpi(FSPI);

static size_t   speedIdx      = 1;     // Start safely at 10 MHz through 470-ohm series resistors
static uint8_t  spiMode       = SPI_MODE0;
static uint8_t  rotation      = 0;
static bool     invertDisplay = true;  // Typical IPS ST7789 panels require INVON (0x21)
static bool     useBgr        = false;
static uint16_t xOffset       = 0;
static uint16_t yOffset       = 0;
static uint32_t lastHeartbeatMs = 0;

static SPISettings activeSpiSettings() {
  return SPISettings(SPI_SPEEDS_HZ[speedIdx], MSBFIRST, spiMode);
}

static void st7789WriteCmd(uint8_t cmd) {
  tftSpi.beginTransaction(activeSpiSettings());
  digitalWrite(TFT_DC, LOW);
  digitalWrite(TFT_CS, LOW);
  tftSpi.write(cmd);
  digitalWrite(TFT_CS, HIGH);
  tftSpi.endTransaction();
}

static void st7789WriteData8(uint8_t val) {
  tftSpi.beginTransaction(activeSpiSettings());
  digitalWrite(TFT_DC, HIGH);
  digitalWrite(TFT_CS, LOW);
  tftSpi.write(val);
  digitalWrite(TFT_CS, HIGH);
  tftSpi.endTransaction();
}

static void st7789WriteCmdData(uint8_t cmd, const uint8_t *data, size_t len) {
  tftSpi.beginTransaction(activeSpiSettings());
  digitalWrite(TFT_DC, LOW);
  digitalWrite(TFT_CS, LOW);
  tftSpi.write(cmd);
  if (len > 0) {
    digitalWrite(TFT_DC, HIGH);
    tftSpi.writeBytes(data, len);
  }
  digitalWrite(TFT_CS, HIGH);
  tftSpi.endTransaction();
}

static void st7789ApplyOrientation() {
  uint8_t madctl = 0x00;
  switch (rotation & 0x03) {
    case 0:
      madctl = 0x00;
      xOffset = 0;
      yOffset = 0;
      break;
    case 1:
      madctl = 0x60;  // MX | MV
      xOffset = 0;
      yOffset = 0;
      break;
    case 2:
      madctl = 0xC0;  // MX | MY
      xOffset = 0;
      yOffset = 80;
      break;
    case 3:
      madctl = 0xA0;  // MY | MV
      xOffset = 80;
      yOffset = 0;
      break;
  }
  if (useBgr) {
    madctl |= 0x08;
  }
  st7789WriteCmdData(CMD_MADCTL, &madctl, 1);
}

static void st7789ApplyInvert() {
  st7789WriteCmd(invertDisplay ? CMD_INVON : CMD_INVOFF);
}

static void st7789HwReset() {
  digitalWrite(TFT_RST, HIGH);
  delay(10);
  digitalWrite(TFT_RST, LOW);
  delay(20);
  digitalWrite(TFT_RST, HIGH);
  delay(120);
}

static void st7789Init() {
  st7789HwReset();
  st7789WriteCmd(CMD_SWRESET);
  delay(150);
  st7789WriteCmd(CMD_SLPOUT);
  delay(120);
  const uint8_t colmod = 0x55;  // 16-bit/pixel (RGB565)
  st7789WriteCmdData(CMD_COLMOD, &colmod, 1);
  delay(10);
  st7789ApplyOrientation();
  st7789ApplyInvert();
  st7789WriteCmd(CMD_NORON);
  delay(10);
  st7789WriteCmd(CMD_DISPON);
  delay(40);
}

static uint32_t st7789FillRect(uint16_t x, uint16_t y, uint16_t w, uint16_t h, uint16_t color) {
  if (x >= TFT_WIDTH || y >= TFT_HEIGHT || w == 0 || h == 0) {
    return 0;
  }
  if (x + w > TFT_WIDTH) {
    w = TFT_WIDTH - x;
  }
  if (y + h > TFT_HEIGHT) {
    h = TFT_HEIGHT - y;
  }

  const uint16_t x0 = x + xOffset;
  const uint16_t x1 = x0 + w - 1;
  const uint16_t y0 = y + yOffset;
  const uint16_t y1 = y0 + h - 1;

  const uint8_t caset[4] = {(uint8_t)(x0 >> 8), (uint8_t)(x0 & 0xFF),
                            (uint8_t)(x1 >> 8), (uint8_t)(x1 & 0xFF)};
  const uint8_t raset[4] = {(uint8_t)(y0 >> 8), (uint8_t)(y0 & 0xFF),
                            (uint8_t)(y1 >> 8), (uint8_t)(y1 & 0xFF)};

  static uint8_t lineBuf[TFT_WIDTH * 2];
  const uint8_t hi = (uint8_t)(color >> 8);
  const uint8_t lo = (uint8_t)(color & 0xFF);
  for (uint16_t i = 0; i < w; ++i) {
    lineBuf[i * 2] = hi;
    lineBuf[i * 2 + 1] = lo;
  }

  const int64_t tStartUs = esp_timer_get_time();
  tftSpi.beginTransaction(activeSpiSettings());

  digitalWrite(TFT_DC, LOW);
  digitalWrite(TFT_CS, LOW);
  tftSpi.write(CMD_CASET);
  digitalWrite(TFT_DC, HIGH);
  tftSpi.writeBytes(caset, 4);

  digitalWrite(TFT_DC, LOW);
  tftSpi.write(CMD_RASET);
  digitalWrite(TFT_DC, HIGH);
  tftSpi.writeBytes(raset, 4);

  digitalWrite(TFT_DC, LOW);
  tftSpi.write(CMD_RAMWR);
  digitalWrite(TFT_DC, HIGH);
  const size_t rowBytes = (size_t)w * 2;
  for (uint16_t row = 0; row < h; ++row) {
    tftSpi.writeBytes(lineBuf, rowBytes);
  }

  digitalWrite(TFT_CS, HIGH);
  tftSpi.endTransaction();
  const int64_t elapsedUs = esp_timer_get_time() - tStartUs;
  return (uint32_t)((elapsedUs + 500) / 1000);
}

static void drawGeometryPattern() {
  const uint32_t clearMs = st7789FillRect(0, 0, TFT_WIDTH, TFT_HEIGHT, COLOR_BLACK);

  // 2-px WHITE outer border on all 4 edges (0..239)
  st7789FillRect(0, 0, TFT_WIDTH, 2, COLOR_WHITE);
  st7789FillRect(0, TFT_HEIGHT - 2, TFT_WIDTH, 2, COLOR_WHITE);
  st7789FillRect(0, 0, 2, TFT_HEIGHT, COLOR_WHITE);
  st7789FillRect(TFT_WIDTH - 2, 0, 2, TFT_HEIGHT, COLOR_WHITE);

  // 4 distinct 24x24 corner squares just inside the 2-px white border
  st7789FillRect(2, 2, 24, 24, COLOR_RED);                      // Top-Left
  st7789FillRect(TFT_WIDTH - 26, 2, 24, 24, COLOR_GREEN);       // Top-Right
  st7789FillRect(2, TFT_HEIGHT - 26, 24, 24, COLOR_BLUE);       // Bottom-Left
  st7789FillRect(TFT_WIDTH - 26, TFT_HEIGHT - 26, 24, 24, COLOR_YELLOW);  // Bottom-Right

  // White reference markers above and below the central color bars
  st7789FillRect(119, 44, 2, 20, COLOR_WHITE);
  st7789FillRect(119, 176, 2, 20, COLOR_WHITE);
  st7789FillRect(28, 73, 184, 2, COLOR_WHITE);
  st7789FillRect(28, 165, 184, 2, COLOR_WHITE);
  st7789FillRect(28, 73, 2, 94, COLOR_WHITE);
  st7789FillRect(210, 73, 2, 94, COLOR_WHITE);

  // 6 vertical color bars: RED, GREEN, BLUE, YELLOW, CYAN, MAGENTA (30x90 px each)
  static const uint16_t BARS[6] = {
    COLOR_RED, COLOR_GREEN, COLOR_BLUE, COLOR_YELLOW, COLOR_CYAN, COLOR_MAGENTA
  };
  for (uint16_t i = 0; i < 6; ++i) {
    st7789FillRect(30 + i * 30, 75, 30, 90, BARS[i]);
  }

  Serial.printf("Pattern drawn (clear=%lu ms) | Corner order: TL=RED, TR=GREEN, BL=BLUE, BR=YELLOW\n",
                (unsigned long)clearMs);
}

static void runFullTest() {
  struct ColorStep {
    const char *name;
    uint16_t rgb565;
  };
  static const ColorStep STEPS[5] = {
    {"RED",   COLOR_RED},
    {"GREEN", COLOR_GREEN},
    {"BLUE",  COLOR_BLUE},
    {"WHITE", COLOR_WHITE},
    {"BLACK", COLOR_BLACK}
  };

  Serial.println("\n--- XIAOZHI / 02 ST7789 COLOR SWEEP ---");
  for (size_t i = 0; i < 5; ++i) {
    const uint32_t ms = st7789FillRect(0, 0, TFT_WIDTH, TFT_HEIGHT, STEPS[i].rgb565);
    Serial.printf("Fill %-5s -> %lu ms\n", STEPS[i].name, (unsigned long)ms);
    delay(650);
  }
  drawGeometryPattern();
  Serial.println("--- SWEEP COMPLETE ---");
}

static void printStatus() {
  Serial.println("\n--- XIAOZHI / 02 ST7789 STATUS ---");
  Serial.printf("Pins: SCL=%d, SDA=%d, DC=%d, RST=%d, CS=%d (BL=3V3, VCC=3V3)\n",
                TFT_SCL, TFT_SDA, TFT_DC, TFT_RST, TFT_CS);
  Serial.printf("Config: spi=%lu MHz, mode=SPI_MODE%u, rot=%u, invert=%s, order=%s\n",
                (unsigned long)(SPI_SPEEDS_HZ[speedIdx] / 1000000UL),
                (unsigned)spiMode, (unsigned)rotation,
                invertDisplay ? "ON" : "OFF", useBgr ? "BGR" : "RGB");
  Serial.printf("Reset reason=%d, Uptime=%lu ms, Internal free=%lu bytes, PSRAM free=%lu bytes\n",
                (int)esp_reset_reason(), (unsigned long)millis(),
                (unsigned long)heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT),
                (unsigned long)ESP.getFreePsram());
  Serial.println("Commands [115200 baud]: t=test  r=rotate  i=invert  b=rgb/bgr  m=spi_mode  s=speed(4/10/20/40MHz)  h=hw_reset  ?=status");
}

static void handleSerial() {
  while (Serial.available() > 0) {
    const int ch = Serial.read();
    if (ch == '\r' || ch == '\n' || ch == ' ') {
      continue;
    }
    switch (ch) {
      case 't':
      case 'T':
        runFullTest();
        break;
      case 'r':
      case 'R':
        rotation = (rotation + 1) & 0x03;
        st7789ApplyOrientation();
        drawGeometryPattern();
        printStatus();
        break;
      case 'i':
      case 'I':
        invertDisplay = !invertDisplay;
        st7789ApplyInvert();
        drawGeometryPattern();
        printStatus();
        break;
      case 'b':
      case 'B':
        useBgr = !useBgr;
        st7789ApplyOrientation();
        drawGeometryPattern();
        printStatus();
        break;
      case 'm':
      case 'M':
        spiMode = (spiMode == SPI_MODE0) ? SPI_MODE3 : SPI_MODE0;
        st7789Init();
        drawGeometryPattern();
        printStatus();
        break;
      case 's':
      case 'S':
        speedIdx = (speedIdx + 1) % SPI_SPEED_COUNT;
        st7789Init();
        drawGeometryPattern();
        printStatus();
        break;
      case 'h':
      case 'H':
        Serial.println("Triggering ST7789 hardware reset + re-init...");
        st7789Init();
        drawGeometryPattern();
        printStatus();
        break;
      case '?':
        printStatus();
        break;
      default:
        Serial.printf("Unknown command '%c'. Send '?' for help.\n", (char)ch);
        break;
    }
  }
}

void setup() {
  Serial.begin(115200);
  delay(750);

  pinMode(TFT_CS, OUTPUT);
  digitalWrite(TFT_CS, HIGH);
  pinMode(TFT_DC, OUTPUT);
  digitalWrite(TFT_DC, HIGH);
  pinMode(TFT_RST, OUTPUT);
  digitalWrite(TFT_RST, HIGH);

  tftSpi.begin(TFT_SCL, -1, TFT_SDA, -1);
  st7789Init();
  printStatus();
  runFullTest();
  lastHeartbeatMs = millis();
}

void loop() {
  handleSerial();
  const uint32_t now = millis();
  if (now - lastHeartbeatMs >= 15000UL) {
    lastHeartbeatMs = now;
    printStatus();
  }
  delay(20);
}
