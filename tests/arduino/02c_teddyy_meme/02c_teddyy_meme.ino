// TEDDYY MEME EDITION — 8 Lossless 240x240 Tho Bay Mau Memes on ST7789 (zero external libraries).
// Keeps exact Stage 3 wiring: GND->GND, VCC->5V, BL->3V3, SCL->21, SDA->47, RST->2, DC->14, CS->38.
#include <Arduino.h>
#include <SPI.h>
#include <math.h>
#include <esp_heap_caps.h>
#include <esp_psram.h>
#include <esp_system.h>
#include <esp_timer.h>
#include "meme_assets.h"

#if !defined(CONFIG_IDF_TARGET_ESP32S3)
#error Select an ESP32-S3 board before compiling.
#endif

// Locked Stage 2/3 GPIO mapping (MicroSD slot must stay empty because GPIO38 = TFT_CS)
static const int8_t TFT_SCL = 21;
static const int8_t TFT_SDA = 47;
static const int8_t TFT_DC  = 14;
static const int8_t TFT_RST = 2;
static const int8_t TFT_CS  = 38;

static const int TFT_WIDTH  = 240;
static const int TFT_HEIGHT = 240;
static const size_t FB_BYTES = MEME_PIXELS * sizeof(uint16_t);

// ST7789 commands
static const uint8_t CMD_SWRESET = 0x01;
static const uint8_t CMD_SLPOUT  = 0x11;
static const uint8_t CMD_NORON   = 0x13;
static const uint8_t CMD_INVON   = 0x21;
static const uint8_t CMD_DISPON  = 0x29;
static const uint8_t CMD_CASET   = 0x2A;
static const uint8_t CMD_RASET   = 0x2B;
static const uint8_t CMD_RAMWR   = 0x2C;
static const uint8_t CMD_MADCTL  = 0x36;
static const uint8_t CMD_COLMOD  = 0x3A;

static const uint32_t SPI_SPEEDS_HZ[] = {40000000UL, 20000000UL, 10000000UL};
static const size_t   SPI_SPEED_COUNT = sizeof(SPI_SPEEDS_HZ) / sizeof(SPI_SPEEDS_HZ[0]);
static const uint32_t MEME_DURATION_MS = 3500UL;
static const uint32_t TRANSITION_MS    = 320UL;

SPIClass tftSpi(FSPI);
static uint16_t *memeCache[MEME_COUNT] = {nullptr};
static uint16_t *compFb = nullptr;
static uint16_t txChunk[TFT_WIDTH * 8];

static size_t   speedIdx     = 0;  // Verified 40 MHz default
static uint8_t  rotation     = 0;
static uint16_t xOffset      = 0;
static uint16_t yOffset      = 0;
static bool     autoCycle    = true;
static bool     motionOn     = true;
static bool     hudEnabled   = true;
static uint8_t  currentMeme  = 0;
static uint8_t  prevMeme     = 0;
static uint32_t memeStartMs  = 0;
static uint32_t transStartMs = 0;
static bool     inTransition = false;
static uint32_t lastRenderMs = 0;
static uint32_t lastFlushMs  = 0;
static bool     psramReady   = false;

// --- Compact 5x7 Bitmap Font (A-Z, lowercase d/e/y for "Teddyy", '*' = center dot) ---
static const uint8_t GLYPH_SPACE[5] = {0x00, 0x00, 0x00, 0x00, 0x00};
static const uint8_t GLYPH_DOT[5]   = {0x00, 0x00, 0x18, 0x18, 0x00};
static const uint8_t GLYPH_D_LOW[5] = {0x38, 0x44, 0x44, 0x48, 0x7F};
static const uint8_t GLYPH_E_LOW[5] = {0x38, 0x54, 0x54, 0x54, 0x18};
static const uint8_t GLYPH_Y_LOW[5] = {0x0E, 0x50, 0x50, 0x50, 0x3E};

static const uint8_t GLYPH_AZ[26][5] = {
  {0x7E, 0x11, 0x11, 0x11, 0x7E}, // A
  {0x7F, 0x49, 0x49, 0x49, 0x36}, // B
  {0x3E, 0x41, 0x41, 0x41, 0x22}, // C
  {0x7F, 0x41, 0x41, 0x22, 0x1C}, // D
  {0x7F, 0x49, 0x49, 0x49, 0x41}, // E
  {0x7F, 0x09, 0x09, 0x09, 0x01}, // F
  {0x3E, 0x41, 0x49, 0x49, 0x7A}, // G
  {0x7F, 0x08, 0x08, 0x08, 0x7F}, // H
  {0x00, 0x41, 0x7F, 0x41, 0x00}, // I
  {0x20, 0x40, 0x41, 0x3F, 0x01}, // J
  {0x7F, 0x08, 0x14, 0x22, 0x41}, // K
  {0x7F, 0x40, 0x40, 0x40, 0x40}, // L
  {0x7F, 0x02, 0x0C, 0x02, 0x7F}, // M
  {0x7F, 0x04, 0x08, 0x10, 0x7F}, // N
  {0x3E, 0x41, 0x41, 0x41, 0x3E}, // O
  {0x7F, 0x09, 0x09, 0x09, 0x06}, // P
  {0x3E, 0x41, 0x51, 0x21, 0x5E}, // Q
  {0x7F, 0x09, 0x19, 0x29, 0x46}, // R
  {0x46, 0x49, 0x49, 0x49, 0x31}, // S
  {0x01, 0x01, 0x7F, 0x01, 0x01}, // T
  {0x3F, 0x40, 0x40, 0x40, 0x3F}, // U
  {0x1F, 0x20, 0x40, 0x20, 0x1F}, // V
  {0x3F, 0x40, 0x38, 0x40, 0x3F}, // W
  {0x63, 0x14, 0x08, 0x14, 0x63}, // X
  {0x07, 0x08, 0x70, 0x08, 0x07}, // Y
  {0x61, 0x51, 0x49, 0x45, 0x43}  // Z
};

static const uint8_t *getGlyph5x7(char c) {
  if (c == '*') return GLYPH_DOT;
  if (c == 'd') return GLYPH_D_LOW;
  if (c == 'e') return GLYPH_E_LOW;
  if (c == 'y') return GLYPH_Y_LOW;
  if (c >= 'A' && c <= 'Z') return GLYPH_AZ[c - 'A'];
  if (c >= 'a' && c <= 'z') return GLYPH_AZ[c - 'a'];
  return GLYPH_SPACE;
}

static inline uint16_t rgb565(uint8_t r, uint8_t g, uint8_t b) {
  return (uint16_t)(((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3));
}

static inline uint16_t blend565(uint16_t bg, uint16_t fg, uint8_t alpha) {
  if (alpha == 0) return bg;
  if (alpha == 255) return fg;
  const uint32_t a = (uint32_t)alpha + 1;
  const uint32_t inv = 256U - alpha;
  const uint32_t r = (((bg >> 11) & 0x1F) * inv + ((fg >> 11) & 0x1F) * a) >> 8;
  const uint32_t g = (((bg >> 5) & 0x3F) * inv + ((fg >> 5) & 0x3F) * a) >> 8;
  const uint32_t b = ((bg & 0x1F) * inv + (fg & 0x1F) * a) >> 8;
  return (uint16_t)((r << 11) | (g << 5) | b);
}

static inline void blendPixel(int x, int y, uint16_t fg, uint8_t alpha) {
  if ((unsigned)x < (unsigned)TFT_WIDTH && (unsigned)y < (unsigned)TFT_HEIGHT && alpha > 0) {
    uint16_t *p = &compFb[(size_t)y * TFT_WIDTH + x];
    *p = blend565(*p, fg, alpha);
  }
}

// --- ST7789 Low-Level Driver ---

static SPISettings activeSpiSettings() {
  return SPISettings(SPI_SPEEDS_HZ[speedIdx], MSBFIRST, SPI_MODE0);
}

static void st7789WriteCmd(uint8_t cmd) {
  tftSpi.beginTransaction(activeSpiSettings());
  digitalWrite(TFT_DC, LOW);
  digitalWrite(TFT_CS, LOW);
  tftSpi.write(cmd);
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
    case 0: madctl = 0x00; xOffset = 0;  yOffset = 0;  break;
    case 1: madctl = 0x60; xOffset = 0;  yOffset = 0;  break;
    case 2: madctl = 0xC0; xOffset = 0;  yOffset = 80; break;
    case 3: madctl = 0xA0; xOffset = 80; yOffset = 0;  break;
  }
  st7789WriteCmdData(CMD_MADCTL, &madctl, 1);
}

static void st7789Init() {
  digitalWrite(TFT_RST, HIGH);
  delay(10);
  digitalWrite(TFT_RST, LOW);
  delay(20);
  digitalWrite(TFT_RST, HIGH);
  delay(120);

  st7789WriteCmd(CMD_SWRESET);
  delay(150);
  st7789WriteCmd(CMD_SLPOUT);
  delay(120);
  const uint8_t colmod = 0x55;
  st7789WriteCmdData(CMD_COLMOD, &colmod, 1);
  delay(10);
  st7789ApplyOrientation();
  st7789WriteCmd(CMD_INVON);
  st7789WriteCmd(CMD_NORON);
  delay(10);
  st7789WriteCmd(CMD_DISPON);
  delay(40);
}

static uint32_t st7789FlushFramebuffer() {
  if (!compFb) return 0;
  const uint16_t x0 = xOffset;
  const uint16_t x1 = xOffset + TFT_WIDTH - 1;
  const uint16_t y0 = yOffset;
  const uint16_t y1 = yOffset + TFT_HEIGHT - 1;
  const uint8_t caset[4] = {(uint8_t)(x0 >> 8), (uint8_t)(x0 & 0xFF),
                            (uint8_t)(x1 >> 8), (uint8_t)(x1 & 0xFF)};
  const uint8_t raset[4] = {(uint8_t)(y0 >> 8), (uint8_t)(y0 & 0xFF),
                            (uint8_t)(y1 >> 8), (uint8_t)(y1 & 0xFF)};

  const int64_t t0 = esp_timer_get_time();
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

  const int chunkRows = 8;
  const size_t chunkPixels = (size_t)TFT_WIDTH * chunkRows;
  for (int y = 0; y < TFT_HEIGHT; y += chunkRows) {
    const uint16_t *src = compFb + (size_t)y * TFT_WIDTH;
    for (size_t i = 0; i < chunkPixels; ++i) {
      txChunk[i] = __builtin_bswap16(src[i]);
    }
    tftSpi.writeBytes((const uint8_t *)txChunk, chunkPixels * 2);
  }

  digitalWrite(TFT_CS, HIGH);
  tftSpi.endTransaction();
  const int64_t dt = esp_timer_get_time() - t0;
  return (uint32_t)((dt + 500) / 1000);
}

// --- RLE Decoder & PSRAM Asset Setup ---

static bool decodeRle16(const uint16_t *rle, size_t rleLen, uint16_t *dst) {
  size_t idx = 0;
  size_t outPos = 0;
  while (idx < rleLen && outPos < MEME_PIXELS) {
    const uint16_t hdr = pgm_read_word(&rle[idx++]);
    if (hdr & 0x8000U) {
      const size_t cnt = (size_t)(hdr & 0x7FFFU) + 1U;
      if (idx >= rleLen) return false;
      const uint16_t val = pgm_read_word(&rle[idx++]);
      const size_t endPos = min(MEME_PIXELS, outPos + cnt);
      while (outPos < endPos) {
        dst[outPos++] = val;
      }
    } else {
      const size_t cnt = (size_t)hdr + 1U;
      const size_t endPos = min(MEME_PIXELS, outPos + cnt);
      while (outPos < endPos && idx < rleLen) {
        dst[outPos++] = pgm_read_word(&rle[idx++]);
      }
    }
  }
  return outPos == MEME_PIXELS;
}

static bool initPsramMemes() {
  if (!esp_psram_is_initialized()) return false;
  compFb = (uint16_t *)heap_caps_malloc(FB_BYTES, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
  if (!compFb) return false;

  for (size_t i = 0; i < MEME_COUNT; ++i) {
    memeCache[i] = (uint16_t *)heap_caps_malloc(FB_BYTES, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    if (!memeCache[i]) return false;
    if (!decodeRle16(MEME_ASSETS[i].rle, MEME_ASSETS[i].rleLen, memeCache[i])) {
      Serial.printf("ERROR: RLE decode failed on meme #%u (%s)\n", (unsigned)i, MEME_ASSETS[i].name);
      return false;
    }
  }
  return true;
}

// --- Motion & Transition Renderer ---

static void computeMemeTransform(uint8_t mode, float ageSec, float &zoom, float &sx, float &sy) {
  zoom = 1.0f;
  sx = 0.0f;
  sy = 0.0f;
  if (!motionOn) return;

  switch (mode) {
    case 0: // SLEEP: gentle rocking sway
      zoom = 1.05f;
      sx = sinf(ageSec * 1.9f) * 4.5f;
      sy = cosf(ageSec * 3.8f) * 2.0f;
      break;
    case 1: // JUDGE: dramatic slow zoom creep-in
      zoom = 1.00f + 0.11f * fminf(1.0f, ageSec / 2.6f);
      sy = sinf(ageSec * 2.0f) * 1.0f;
      break;
    case 2: { // BEP: punchy slap impact shake at start & repeat jolt every 1.6s
      zoom = 1.07f;
      const float pulseT = fmodf(ageSec, 1.60f);
      const float env = expf(-pulseT * 7.5f);
      sx = sinf(pulseT * 52.0f) * 7.5f * env;
      sy = cosf(pulseT * 41.0f) * 4.0f * env;
      break;
    }
    case 3: // CUTE: playful happy bounce
      zoom = 1.06f;
      sy = -fabsf(sinf(ageSec * 4.6f)) * 5.8f;
      break;
    case 4: // HELLO: cheerful friendly wave bob
      zoom = 1.05f;
      sx = sinf(ageSec * 3.2f) * 3.5f;
      sy = cosf(ageSec * 6.4f) * 2.8f;
      break;
    case 5: // ANGRY: comic rage tremor
      zoom = 1.07f;
      sx = sinf(ageSec * 44.0f) * 3.4f;
      sy = cosf(ageSec * 57.0f) * 2.6f;
      break;
    case 6: // CHILL: zero-gravity cosmic float
      zoom = 1.06f;
      sx = sinf(ageSec * 1.8f) * 5.5f;
      sy = cosf(ageSec * 1.4f) * 4.5f;
      break;
    case 7: // CHAD: Sigma confident zoom pulse
      zoom = 1.00f + 0.08f * (0.5f - 0.5f * cosf(ageSec * 1.5f));
      sy = -1.5f;
      break;
  }
}

static void renderTransformedRegion(const uint16_t *src, uint16_t *dst,
                                    int dstXStart, int dstXEnd, int srcPanOffsetX,
                                    float zoom, float shiftX, float shiftY) {
  if (dstXStart >= dstXEnd) return;
  if (fabsf(zoom - 1.0f) < 0.002f && fabsf(shiftX) < 0.4f && fabsf(shiftY) < 0.4f && srcPanOffsetX == 0) {
    if (dstXStart == 0 && dstXEnd == TFT_WIDTH) {
      memcpy(dst, src, FB_BYTES);
      return;
    }
  }

  const float invZ = 1.0f / zoom;
  const int32_t stepFp = (int32_t)(65536.0f * invZ);
  const float uOrigin = 120.0f - 120.0f * invZ - shiftX + (float)srcPanOffsetX * invZ;
  const float vOrigin = 120.0f - 120.0f * invZ - shiftY;
  const int32_t u0Fp = (int32_t)(uOrigin * 65536.0f) + dstXStart * stepFp;
  int32_t vFp = (int32_t)(vOrigin * 65536.0f);

  for (int y = 0; y < TFT_HEIGHT; ++y) {
    int sy = vFp >> 16;
    if (sy < 0) sy = 0;
    else if (sy >= TFT_HEIGHT) sy = TFT_HEIGHT - 1;
    const uint16_t *srcRow = src + (size_t)sy * TFT_WIDTH;
    uint16_t *dstRow = dst + (size_t)y * TFT_WIDTH;

    int32_t uFp = u0Fp;
    for (int x = dstXStart; x < dstXEnd; ++x) {
      int sx = uFp >> 16;
      if (sx < 0) sx = 0;
      else if (sx >= TFT_WIDTH) sx = TFT_WIDTH - 1;
      dstRow[x] = srcRow[sx];
      uFp += stepFp;
    }
    vFp += stepFp;
  }
}

static void drawText5x7(int x, int y, const char *txt, uint16_t col, uint8_t alpha) {
  int cx = x;
  for (const char *p = txt; *p != '\0'; ++p) {
    const uint8_t *glyph = getGlyph5x7(*p);
    for (int colIdx = 0; colIdx < 5; ++colIdx) {
      const uint8_t bits = glyph[colIdx];
      for (int rowIdx = 0; rowIdx < 7; ++rowIdx) {
        if (bits & (1U << rowIdx)) {
          blendPixel(cx + colIdx, y + rowIdx, col, alpha);
        }
      }
    }
    cx += 6;
  }
}

static void drawTeddyBadge(uint32_t ageMs) {
  if (!hudEnabled) return;
  char label[32];
  snprintf(label, sizeof(label), "Teddyy*%s", MEME_ASSETS[currentMeme].name);
  const int len = (int)strlen(label);
  const int textW = len * 6 - 1;
  const int pillW = textW + 24;
  const int pillH = 17;
  const int px0 = (TFT_WIDTH - pillW) / 2;
  const int py0 = TFT_HEIGHT - pillH - 6;
  const int r = 8;

  const uint16_t bgCol  = rgb565(12, 16, 24);
  const uint16_t rimCol = rgb565(50, 225, 255);
  const uint16_t txtCol = rgb565(245, 252, 255);

  for (int py = py0; py < py0 + pillH; ++py) {
    const int dy = (py < py0 + r) ? (py0 + r - py) : ((py >= py0 + pillH - r) ? (py - (py0 + pillH - r - 1)) : 0);
    for (int px = px0; px < px0 + pillW; ++px) {
      const int dx = (px < px0 + r) ? (px0 + r - px) : ((px >= px0 + pillW - r) ? (px - (px0 + pillW - r - 1)) : 0);
      const float d = sqrtf((float)(dx * dx + dy * dy));
      if (d <= (float)r + 0.5f) {
        blendPixel(px, py, (d >= (float)r - 0.8f) ? rimCol : bgCol, (d >= (float)r - 0.8f) ? 160 : 195);
      }
    }
  }

  // Status dot + "Teddyy * <MEME>"
  for (int dy = -2; dy <= 2; ++dy) {
    for (int dx = -2; dx <= 2; ++dx) {
      if (dx * dx + dy * dy <= 5) {
        blendPixel(px0 + 9 + dx, py0 + pillH / 2 + dy, rimCol, 240);
      }
    }
  }
  drawText5x7(px0 + 16, py0 + 5, label, txtCol, 245);

  if (autoCycle) {
    const int barW = pillW - 20;
    const int fillW = min(barW, (int)((uint32_t)barW * ageMs / MEME_DURATION_MS));
    for (int i = 0; i <= fillW; ++i) {
      blendPixel(px0 + 10 + i, py0 + pillH - 2, rimCol, 220);
    }
  }
}

static void renderScene(uint32_t nowMs) {
  const uint32_t ageMs = nowMs - memeStartMs;
  const float ageSec = (float)ageMs * 0.001f;

  float zCur, sxCur, syCur;
  computeMemeTransform(MEME_ASSETS[currentMeme].motionMode, ageSec, zCur, sxCur, syCur);

  if (inTransition) {
    const uint32_t dt = nowMs - transStartMs;
    if (dt >= TRANSITION_MS) {
      inTransition = false;
      renderTransformedRegion(memeCache[currentMeme], compFb, 0, TFT_WIDTH, 0, zCur, sxCur, syCur);
    } else {
      const float u = (float)dt / (float)TRANSITION_MS;
      const float inv = 1.0f - u;
      const float eased = 1.0f - inv * inv * inv; // cubic ease-out
      const int splitX = (int)lroundf((float)TFT_WIDTH * (1.0f - eased));
      renderTransformedRegion(memeCache[prevMeme], compFb, 0, splitX, TFT_WIDTH - splitX, 1.0f, 0.0f, 0.0f);
      renderTransformedRegion(memeCache[currentMeme], compFb, splitX, TFT_WIDTH, -splitX, zCur, sxCur, syCur);
      // Crisp glowing wipe line
      const uint16_t wipeCol = rgb565(90, 240, 255);
      for (int y = 0; y < TFT_HEIGHT; ++y) {
        blendPixel(splitX - 1, y, wipeCol, 190);
        blendPixel(splitX, y, rgb565(255, 255, 255), 220);
      }
    }
  } else {
    renderTransformedRegion(memeCache[currentMeme], compFb, 0, TFT_WIDTH, 0, zCur, sxCur, syCur);
  }

  drawTeddyBadge(ageMs);
}

// --- Serial Control & Status ---

static void printStatus() {
  const uint32_t totalMs = lastRenderMs + lastFlushMs;
  const float fps = (totalMs > 0) ? (1000.0f / (float)totalMs) : 0.0f;
  Serial.printf("[Teddyy MEME %u/%u: %s] auto=%s | motion=%s | spi=%lu MHz | render=%lu ms + flush=%lu ms (~%.1f FPS) | int=%lu B | psram=%lu B | rst=%d | up=%lu ms\n",
                (unsigned)(currentMeme + 1), (unsigned)MEME_COUNT, MEME_ASSETS[currentMeme].name,
                autoCycle ? "ON" : "OFF", motionOn ? "ON" : "OFF",
                (unsigned long)(SPI_SPEEDS_HZ[speedIdx] / 1000000UL),
                (unsigned long)lastRenderMs, (unsigned long)lastFlushMs, fps,
                (unsigned long)heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT),
                (unsigned long)ESP.getFreePsram(),
                (int)esp_reset_reason(),
                (unsigned long)millis());
}

static void selectMeme(uint8_t nextIdx, uint32_t nowMs) {
  const uint8_t target = nextIdx % MEME_COUNT;
  if (target != currentMeme) {
    prevMeme = currentMeme;
    currentMeme = target;
    transStartMs = nowMs;
    inTransition = true;
  }
  memeStartMs = nowMs;
  printStatus();
}

static void handleSerial(uint32_t nowMs) {
  while (Serial.available() > 0) {
    const int ch = Serial.read();
    if (ch == '\r' || ch == '\n' || ch == ' ') continue;
    if (ch >= '1' && ch <= '8') {
      autoCycle = false;
      selectMeme((uint8_t)(ch - '1'), nowMs);
      continue;
    }
    switch (ch) {
      case 'a':
      case 'A':
        autoCycle = !autoCycle;
        memeStartMs = nowMs;
        Serial.printf("Auto-cycle -> %s\n", autoCycle ? "ON" : "OFF");
        printStatus();
        break;
      case 'n':
      case 'N':
        selectMeme((uint8_t)(currentMeme + 1), nowMs);
        break;
      case 'm':
      case 'M':
        motionOn = !motionOn;
        Serial.printf("Meme comic motion -> %s\n", motionOn ? "ON" : "OFF");
        break;
      case 'u':
      case 'U':
        hudEnabled = !hudEnabled;
        Serial.printf("Teddyy badge -> %s\n", hudEnabled ? "ON" : "OFF");
        break;
      case 's':
      case 'S':
        speedIdx = (speedIdx + 1) % SPI_SPEED_COUNT;
        st7789Init();
        Serial.printf("SPI speed -> %lu MHz\n", (unsigned long)(SPI_SPEEDS_HZ[speedIdx] / 1000000UL));
        printStatus();
        break;
      case 'r':
      case 'R':
        rotation = (rotation + 1) & 0x03;
        st7789ApplyOrientation();
        Serial.printf("Rotation -> %u\n", (unsigned)rotation);
        break;
      case '?':
        printStatus();
        Serial.println("Commands [115200 baud]: a=auto  n=next  1..8=pick  m=motion  u=badge  s=speed(40/20/10MHz)  r=rotate  ?=status");
        break;
      default:
        Serial.printf("Unknown '%c'. Send '?' for help.\n", (char)ch);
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

  const int64_t t0 = esp_timer_get_time();
  psramReady = initPsramMemes();
  const uint32_t decMs = (uint32_t)((esp_timer_get_time() - t0 + 500) / 1000);

  if (!psramReady) {
    Serial.println("ERROR: Failed to decode memes into PSRAM. Check OPI PSRAM setting!");
  } else {
    memeStartMs = millis();
    Serial.printf("\n--- TEDDYY MEME EDITION (%u memes decoded into PSRAM in %lu ms) ---\n",
                  (unsigned)MEME_COUNT, (unsigned long)decMs);
    Serial.println("Commands [115200 baud]: a=auto  n=next  1..8=pick  m=motion  u=badge  s=speed(40/20/10MHz)  r=rotate  ?=status");
    printStatus();
  }
}

void loop() {
  const uint32_t nowMs = millis();
  handleSerial(nowMs);

  if (!psramReady) {
    delay(2000);
    Serial.println("Waiting: PSRAM memes unavailable.");
    return;
  }

  if (autoCycle && (nowMs - memeStartMs >= MEME_DURATION_MS)) {
    selectMeme((uint8_t)(currentMeme + 1), nowMs);
  }

  const int64_t r0 = esp_timer_get_time();
  renderScene(nowMs);
  lastRenderMs = (uint32_t)((esp_timer_get_time() - r0 + 500) / 1000);
  lastFlushMs  = st7789FlushFramebuffer();
}
