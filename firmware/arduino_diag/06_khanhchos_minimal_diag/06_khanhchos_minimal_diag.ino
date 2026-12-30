// KhanhChos ESP32-S3-CAM N16R8 — Minimal Safe Diagnostic & Interactive Block Runner
// Boot behavior: ONLY reports chip, 16 MiB Flash, 8 MiB OPI PSRAM, heap, reset reason,
// and PCB V1695 pin table. Peripheral pins are ONLY exercised on explicit Serial command.

#include <Arduino.h>
#include <SPI.h>
#include <driver/i2s_std.h>
#include <esp_flash.h>
#include <esp_heap_caps.h>
#include <esp_psram.h>
#include <esp_system.h>
#include <esp_timer.h>
#include <math.h>

#if !defined(CONFIG_IDF_TARGET_ESP32S3)
#error Select an ESP32-S3 board before compiling.
#endif

// Verified ST7789 PCB V1695 pins
static const int8_t TFT_SCL = 21;
static const int8_t TFT_SDA = 47;
static const int8_t TFT_DC  = 14;
static const int8_t TFT_RST = 2;
static const int8_t TFT_CS  = 38;

// Locked INMP441 pins (DESIGN_ONLY)
static const int MIC_SCK = 41;
static const int MIC_WS  = 42;
static const int MIC_SD  = 1;

static SPIClass tftSpi(FSPI);
static bool lcdReady = false;

static void printBoardReport() {
  Serial.println("\n=== KHANHCHOS / 06 MINIMAL SAFE DIAGNOSTIC ===");
  Serial.printf("Chip = %s rev %u, cores = %u\n",
                ESP.getChipModel(), (unsigned)ESP.getChipRevision(), (unsigned)ESP.getChipCores());
  Serial.printf("SDK = %s | reset_reason = %d | uptime = %lu ms\n",
                ESP.getSdkVersion(), (int)esp_reset_reason(), (unsigned long)millis());

  uint32_t flashBytes = 0;
  if (esp_flash_get_physical_size(nullptr, &flashBytes) == ESP_OK) {
    Serial.printf("Flash = %lu bytes (%.2f MiB)\n", (unsigned long)flashBytes, flashBytes / 1048576.0);
  }
  const bool psramOk = esp_psram_is_initialized();
  Serial.printf("PSRAM initialized = %s", psramOk ? "YES" : "NO");
  if (psramOk) {
    Serial.printf(" | total = %u bytes (%.2f MiB) | free = %u bytes\n",
                  (unsigned)esp_psram_get_size(),
                  esp_psram_get_size() / 1048576.0,
                  (unsigned)ESP.getFreePsram());
  } else {
    Serial.println(" (Check Tools > PSRAM: OPI PSRAM)");
  }
  Serial.printf("Internal 8-bit heap free = %u bytes (largest block = %u)\n",
                (unsigned)heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT),
                (unsigned)heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT));
  Serial.println("Locked PCB V1695 map: LCD(21,47,14,2,38) | Mic(41,42,1) | Amp-opt(39,40,48) | USB-OTG(19,20 FREE)");
}

static void printMenu() {
  Serial.println("\nCommands (safe on-demand only):");
  Serial.println("  'i' -> Board/Flash/PSRAM/Heap report");
  Serial.println("  'd' -> Verified ST7789 5-color + 4-corner border test (40 MHz SPI2)");
  Serial.println("  'm' -> Opt-in INMP441 500ms I2S0 RX probe (GPIO41/42/1, 3.3V only)");
  Serial.println("  's' -> Subtitle mode status (MAX98357A disabled)");
  Serial.println("  'u' -> Native USB (19/20) & Flash/PSRAM isolation audit");
  Serial.println("  'h' -> Show this menu");
}

static void stWriteCmd(uint8_t cmd) {
  tftSpi.beginTransaction(SPISettings(40000000UL, MSBFIRST, SPI_MODE0));
  digitalWrite(TFT_DC, LOW);
  digitalWrite(TFT_CS, LOW);
  tftSpi.write(cmd);
  digitalWrite(TFT_CS, HIGH);
  tftSpi.endTransaction();
}

static void stWriteData(const uint8_t *buf, size_t len) {
  tftSpi.beginTransaction(SPISettings(40000000UL, MSBFIRST, SPI_MODE0));
  digitalWrite(TFT_DC, HIGH);
  digitalWrite(TFT_CS, LOW);
  tftSpi.writeBytes(buf, len);
  digitalWrite(TFT_CS, HIGH);
  tftSpi.endTransaction();
}

static void stFillRect(uint16_t x, uint16_t y, uint16_t w, uint16_t h, uint16_t rgb565) {
  uint8_t winX[4] = {(uint8_t)(x >> 8), (uint8_t)x, (uint8_t)((x + w - 1) >> 8), (uint8_t)(x + w - 1)};
  uint8_t winY[4] = {(uint8_t)(y >> 8), (uint8_t)y, (uint8_t)((y + h - 1) >> 8), (uint8_t)(y + h - 1)};
  stWriteCmd(0x2A);
  stWriteData(winX, 4);
  stWriteCmd(0x2B);
  stWriteData(winY, 4);
  stWriteCmd(0x2C);

  static uint16_t rowBuf[240];
  uint16_t be = (uint16_t)((rgb565 >> 8) | (rgb565 << 8));
  for (uint16_t i = 0; i < w && i < 240; ++i) {
    rowBuf[i] = be;
  }
  tftSpi.beginTransaction(SPISettings(40000000UL, MSBFIRST, SPI_MODE0));
  digitalWrite(TFT_DC, HIGH);
  digitalWrite(TFT_CS, LOW);
  for (uint16_t r = 0; r < h; ++r) {
    tftSpi.writeBytes((const uint8_t *)rowBuf, w * 2);
  }
  digitalWrite(TFT_CS, HIGH);
  tftSpi.endTransaction();
}

static void runVerifiedLcdQuickTest() {
  if (!lcdReady) {
    pinMode(TFT_DC, OUTPUT);
    pinMode(TFT_RST, OUTPUT);
    pinMode(TFT_CS, OUTPUT);
    digitalWrite(TFT_CS, HIGH);
    tftSpi.begin(TFT_SCL, -1, TFT_SDA, -1);

    digitalWrite(TFT_RST, HIGH);
    delay(10);
    digitalWrite(TFT_RST, LOW);
    delay(20);
    digitalWrite(TFT_RST, HIGH);
    delay(120);

    stWriteCmd(0x01);  // SWRESET
    delay(150);
    stWriteCmd(0x11);  // SLPOUT
    delay(120);
    uint8_t colmod = 0x55;
    stWriteCmd(0x3A);
    stWriteData(&colmod, 1);
    uint8_t madctl = 0x00;  // RGB, rot=0
    stWriteCmd(0x36);
    stWriteData(&madctl, 1);
    stWriteCmd(0x21);  // INVON
    stWriteCmd(0x13);  // NORON
    stWriteCmd(0x29);  // DISPON
    delay(40);
    lcdReady = true;
  }

  const uint16_t colors[5] = {0x0000, 0xF800, 0x07E0, 0x001F, 0xFFFF};
  const char *names[5] = {"BLACK", "RED", "GREEN", "BLUE", "WHITE"};
  for (int i = 0; i < 5; ++i) {
    int64_t t0 = esp_timer_get_time();
    stFillRect(0, 0, 240, 240, colors[i]);
    Serial.printf("[LCD] Fill %s -> %lld ms @ 40 MHz\n", names[i], (long long)((esp_timer_get_time() - t0) / 1000));
    delay(150);
  }
  stFillRect(0, 0, 240, 240, 0x0000);
  stFillRect(0, 0, 240, 2, 0xFFFF);
  stFillRect(0, 238, 240, 2, 0xFFFF);
  stFillRect(0, 0, 2, 240, 0xFFFF);
  stFillRect(238, 0, 2, 240, 0xFFFF);
  stFillRect(4, 4, 24, 24, 0xF800);      // TL Red
  stFillRect(212, 4, 24, 24, 0x07E0);    // TR Green
  stFillRect(4, 212, 24, 24, 0x001F);    // BL Blue
  stFillRect(212, 212, 24, 24, 0xFFE0);  // BR Yellow
  Serial.println("[LCD] 4-corner border pattern rendered.");
}

static void runOptInMicProbe() {
  Serial.println("[MIC] Running opt-in 500 ms INMP441 probe (SCK=41, WS=42, SD=1)...");
  i2s_chan_handle_t rx = nullptr;
  i2s_chan_config_t chanCfg = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);
  if (i2s_new_channel(&chanCfg, nullptr, &rx) != ESP_OK) {
    Serial.println("[MIC] i2s_new_channel failed.");
    return;
  }
  i2s_std_config_t stdCfg = {};
  stdCfg.clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(16000);
  stdCfg.slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO);
  stdCfg.slot_cfg.slot_mask = I2S_STD_SLOT_LEFT;
  stdCfg.gpio_cfg.mclk = I2S_GPIO_UNUSED;
  stdCfg.gpio_cfg.bclk = (gpio_num_t)MIC_SCK;
  stdCfg.gpio_cfg.ws   = (gpio_num_t)MIC_WS;
  stdCfg.gpio_cfg.dout = I2S_GPIO_UNUSED;
  stdCfg.gpio_cfg.din  = (gpio_num_t)MIC_SD;

  if (i2s_channel_init_std_mode(rx, &stdCfg) != ESP_OK || i2s_channel_enable(rx) != ESP_OK) {
    Serial.println("[MIC] I2S0 RX init/enable failed.");
    i2s_del_channel(rx);
    return;
  }

  static int32_t buf[256];
  int total = 0;
  int32_t peak = 0;
  double sumSq = 0.0;
  while (total < 8000) {
    size_t gotBytes = 0;
    if (i2s_channel_read(rx, buf, sizeof(buf), &gotBytes, pdMS_TO_TICKS(250)) != ESP_OK || gotBytes == 0) {
      break;
    }
    int n = (int)(gotBytes / sizeof(int32_t));
    for (int i = 0; i < n && total < 8000; ++i) {
      int32_t s = buf[i] >> 16;
      int32_t a = s < 0 ? -s : s;
      if (a > peak) peak = a;
      sumSq += (double)s * (double)s;
      total++;
    }
  }
  i2s_channel_disable(rx);
  i2s_del_channel(rx);
  Serial.printf("[MIC] Probe done: samples=%d rms=%.1f peak=%ld\n",
                total, total > 0 ? sqrt(sumSq / total) : 0.0, (long)peak);
}

void setup() {
  Serial.begin(115200);
  delay(750);
  printBoardReport();
  printMenu();
}

void loop() {
  while (Serial.available() > 0) {
    char cmd = (char)Serial.read();
    if (cmd == 'i' || cmd == 'I') {
      printBoardReport();
    } else if (cmd == 'd' || cmd == 'D') {
      runVerifiedLcdQuickTest();
    } else if (cmd == 'm' || cmd == 'M') {
      runOptInMicProbe();
    } else if (cmd == 's' || cmd == 'S') {
      Serial.println("[SUBTITLE] MAX98357A disabled (no speaker amp wired); TTS output renders via subtitles/logs.");
    } else if (cmd == 'u' || cmd == 'U') {
      Serial.println("[AUDIT] Native USB GPIO19/20 untouched | Flash GPIO26-32 untouched | OPI PSRAM GPIO33-37 untouched | UART0 GPIO43-44 console active.");
    } else if (cmd == 'h' || cmd == 'H' || cmd == '?') {
      printMenu();
    }
  }
  delay(50);
}
