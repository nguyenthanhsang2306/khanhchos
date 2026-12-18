// TEDDYY V3 ULTRA EDITION — Living-Glass SDF Robot Face on ST7789 240x240 (zero external libraries).
// Keeps exact Stage 3 wiring: GND->GND, VCC->5V, BL->3V3, SCL->21, SDA->47, RST->2, DC->14, CS->38.
#include <Arduino.h>
#include <SPI.h>
#include <math.h>
#include <esp_heap_caps.h>
#include <esp_psram.h>
#include <esp_system.h>
#include <esp_timer.h>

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
static const size_t FB_PIXELS = (size_t)TFT_WIDTH * TFT_HEIGHT;
static const size_t FB_BYTES  = FB_PIXELS * sizeof(uint16_t);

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

// Verified smooth at 40 MHz on real hardware; 's' cycles 40 -> 20 -> 10 MHz
static const uint32_t SPI_SPEEDS_HZ[] = {40000000UL, 20000000UL, 10000000UL};
static const size_t   SPI_SPEED_COUNT = sizeof(SPI_SPEEDS_HZ) / sizeof(SPI_SPEEDS_HZ[0]);

enum TeddyExpr : uint8_t {
  EXPR_IDLE = 0,
  EXPR_HAPPY,
  EXPR_LISTEN,
  EXPR_THINK,
  EXPR_SPEAK,
  EXPR_WINK,
  EXPR_WOW,
  EXPR_LOVE,
  EXPR_SLEEP,
  EXPR_COUNT
};

// '*' renders as a sleek centered status dot between Teddyy and the emotion
static const char *EXPR_HUD[EXPR_COUNT] = {
  "Teddyy*IDLE",
  "Teddyy*HAPPY",
  "Teddyy*LISTEN",
  "Teddyy*THINK",
  "Teddyy*SPEAK",
  "Teddyy*WINK",
  "Teddyy*WOW",
  "Teddyy*LOVE",
  "Teddyy*SLEEP"
};

static const char *EXPR_NAMES[EXPR_COUNT] = {
  "IDLE", "HAPPY", "LISTEN", "THINK", "SPEAK", "WINK", "WOW", "LOVE", "SLEEP"
};

struct FaceParams {
  float eyeW;
  float eyeH;
  float eyeR;
  float leftScaleY;
  float rightScaleY;
  float gazeX;
  float gazeY;
  float topLidL;
  float topLidR;
  float topTiltL;
  float topTiltR;
  float botArchL;
  float botArchR;
  float browLiftL;
  float browLiftR;
  float browTiltL;
  float browTiltR;
  float earLift;
  float smileArch;
  float blushAlpha;
  float noseAlpha;
  float pupilAlpha;
  float themeR;
  float themeG;
  float themeB;
};

static const FaceParams EXPR_PRESETS[EXPR_COUNT] = {
  // IDLE: Electric Cyan
  {46.0f, 56.0f, 16.0f, 1.00f, 1.00f, 0.0f,  0.0f, 0.00f, 0.00f,  0.00f,  0.00f,  0.0f,  0.0f,  0.0f,  0.0f,  0.00f,  0.00f,  0.0f,  9.0f, 0.15f, 0.85f, 1.0f,  20.0f, 235.0f, 255.0f},
  // HAPPY: Neon Mint + Rosy Blush + Smiling Crescent Eyes
  {52.0f, 50.0f, 18.0f, 1.00f, 1.00f, 0.0f, -2.0f, 0.00f, 0.00f,  0.00f,  0.00f, 25.0f, 25.0f, -4.0f, -4.0f, -0.10f,  0.10f, -3.5f, 13.0f, 0.80f, 1.00f, 0.0f,  50.0f, 255.0f, 180.0f},
  // LISTEN: Hyper Sky Blue attentive
  {48.0f, 62.0f, 17.0f, 1.00f, 1.00f, 0.0f, -3.0f, 0.00f, 0.00f,  0.00f,  0.00f,  0.0f,  0.0f, -3.0f, -3.0f,  0.00f,  0.00f, -3.0f,  0.0f, 0.10f, 0.50f, 1.0f,  60.0f, 195.0f, 255.0f},
  // THINK: Cosmic Violet curious tilt
  {46.0f, 56.0f, 16.0f, 0.68f, 1.04f, 8.0f, -8.0f, 0.12f, 0.00f,  0.22f, -0.10f,  2.0f,  0.0f,  3.0f, -5.0f,  0.25f, -0.18f,  0.5f,  2.0f, 0.00f, 0.60f, 1.0f, 175.0f, 125.0f, 255.0f},
  // SPEAK: Bright Aqua
  {46.0f, 54.0f, 16.0f, 1.00f, 1.00f, 0.0f, -1.0f, 0.00f, 0.00f,  0.00f,  0.00f,  4.0f,  4.0f, -2.0f, -2.0f,  0.00f,  0.00f, -2.0f,  0.0f, 0.20f, 0.65f, 1.0f,  25.0f, 250.0f, 245.0f},
  // WINK: Warm Sunset Gold playful wink
  {50.0f, 54.0f, 17.0f, 0.85f, 1.02f, 2.0f,  0.0f, 0.24f, 0.00f,  0.00f,  0.00f, 27.0f,  5.0f,  3.0f, -4.0f, -0.12f,  0.08f, -2.5f, 12.0f, 0.65f, 1.00f, 0.9f, 255.0f, 195.0f,  50.0f},
  // WOW: Golden-Cyan starry eyes
  {54.0f, 56.0f, 27.0f, 1.00f, 1.00f, 0.0f, -2.0f, 0.00f, 0.00f,  0.00f,  0.00f,  0.0f,  0.0f, -7.0f, -7.0f, -0.12f,  0.12f, -4.0f, 14.0f, 0.45f, 0.80f, 0.0f, 255.0f, 220.0f,  70.0f},
  // LOVE: Neon Rose-Pink 3D Glass Hearts
  {48.0f, 52.0f, 16.0f, 1.00f, 1.00f, 0.0f,  0.0f, 0.00f, 0.00f,  0.00f,  0.00f,  0.0f,  0.0f, -3.0f, -3.0f, -0.12f,  0.12f, -3.5f, 12.0f, 0.85f, 1.00f, 0.0f, 255.0f,  75.0f, 150.0f},
  // SLEEP: Twilight Soft Blue heavy lids
  {48.0f, 48.0f, 14.0f, 0.86f, 0.86f, 0.0f,  5.0f, 0.56f, 0.56f, -0.08f,  0.08f,  0.0f,  0.0f,  5.0f,  5.0f, -0.10f,  0.10f,  4.0f,  0.0f, 0.00f, 0.45f, 0.0f,  95.0f, 160.0f, 255.0f}
};

struct Sparkle {
  float x;
  float y;
  float vy;
  float phase;
  uint8_t size;
};

static const size_t SPARKLE_COUNT = 16;
static Sparkle sparkles[SPARKLE_COUNT];

SPIClass tftSpi(FSPI);
static uint16_t *psramFb = nullptr;
static uint16_t txChunk[TFT_WIDTH * 8];
static uint16_t bgLut[256];
static uint16_t dx2[TFT_WIDTH];
static uint16_t dy2[TFT_HEIGHT];

static size_t   speedIdx     = 0;  // 40 MHz default
static uint8_t  rotation     = 0;
static uint16_t xOffset      = 0;
static uint16_t yOffset      = 0;
static bool     autoCycle    = true;
static bool     hudEnabled   = true;
static bool     earsEnabled  = true;
static bool     scanlinesOn  = true;
static uint8_t  currentExpr  = EXPR_IDLE;
static uint32_t exprStartMs  = 0;
static uint32_t lastBlinkMs  = 0;
static uint32_t lastTickMs   = 0;
static uint32_t lastRenderMs = 0;
static uint32_t lastFlushMs  = 0;

static FaceParams curFace;
static const uint32_t EXPR_DURATION_MS = 4000UL;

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

// --- Color & Math Helpers ---

static inline float clampf(float v, float lo, float hi) {
  return (v < lo) ? lo : ((v > hi) ? hi : v);
}

static inline float lerpf(float a, float b, float t) {
  return a + (b - a) * t;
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
    uint16_t *p = &psramFb[(size_t)y * TFT_WIDTH + x];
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
  if (!psramFb) return 0;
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
    const uint16_t *src = psramFb + (size_t)y * TFT_WIDTH;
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

// --- Radial Nebula, Cyber-Teddy Ears & Ambient Sparkles ---

static void initTablesAndParticles() {
  for (int x = 0; x < TFT_WIDTH; ++x) {
    const int d = x - 120;
    dx2[x] = (uint16_t)(d * d);
  }
  for (int y = 0; y < TFT_HEIGHT; ++y) {
    const int d = y - 116;
    dy2[y] = (uint16_t)(d * d);
  }
  for (size_t i = 0; i < SPARKLE_COUNT; ++i) {
    sparkles[i].x = (float)((i * 43 + 18) % (TFT_WIDTH - 24) + 12);
    sparkles[i].y = (float)((i * 59 + 14) % TFT_HEIGHT);
    sparkles[i].vy = 11.0f + (float)(i % 5) * 4.5f;
    sparkles[i].phase = (float)i * 0.78f;
    sparkles[i].size = (uint8_t)((i % 3 == 0) ? 2 : 1);
  }
}

static void renderNebulaBackground(float tSec, float dtSec, float tr, float tg, float tb) {
  const float auraPulse = 1.0f + 0.16f * sinf(tSec * 1.9f);
  for (int i = 0; i < 256; ++i) {
    const float u = 1.0f - (float)i / 255.0f;
    const float k = (0.012f + 0.115f * u * u * auraPulse);
    bgLut[i] = rgb565((uint8_t)clampf(tr * k, 0.0f, 255.0f),
                      (uint8_t)clampf(tg * k, 0.0f, 255.0f),
                      (uint8_t)clampf(tb * k, 0.0f, 255.0f));
  }

  for (int y = 0; y < TFT_HEIGHT; ++y) {
    const uint16_t dy = dy2[y];
    uint16_t *dst = psramFb + (size_t)y * TFT_WIDTH;
    for (int x = 0; x < TFT_WIDTH; ++x) {
      uint32_t idx = (uint32_t)(dy + dx2[x]) >> 7;
      if (idx > 255U) idx = 255U;
      *dst++ = bgLut[idx];
    }
  }

  const uint16_t themeCol = rgb565((uint8_t)tr, (uint8_t)tg, (uint8_t)tb);
  const uint16_t whiteCol = rgb565(245, 252, 255);

  // Ambient drifting bokeh / twinkling stars / mini hearts
  for (size_t i = 0; i < SPARKLE_COUNT; ++i) {
    sparkles[i].y -= sparkles[i].vy * dtSec;
    if (sparkles[i].y < -8.0f) {
      sparkles[i].y = (float)(TFT_HEIGHT + 8);
    }
    const float tw = 0.25f + 0.75f * (0.5f + 0.5f * sinf(tSec * 3.1f + sparkles[i].phase));
    const uint8_t a = (uint8_t)(tw * 85.0f);
    const int px = (int)(sparkles[i].x + sinf(tSec * 1.2f + sparkles[i].phase) * 5.0f);
    const int py = (int)sparkles[i].y;

    if (currentExpr == EXPR_LOVE && (i % 3 == 0)) {
      // Tiny glowing pixel heart particle
      blendPixel(px - 1, py - 1, themeCol, a);
      blendPixel(px + 1, py - 1, themeCol, a);
      blendPixel(px - 1, py, themeCol, a);
      blendPixel(px,     py, whiteCol, a);
      blendPixel(px + 1, py, themeCol, a);
      blendPixel(px,     py + 1, themeCol, a);
    } else if ((currentExpr == EXPR_HAPPY || currentExpr == EXPR_WOW) && (i % 2 == 0)) {
      // Twinkling 4-point mini star
      blendPixel(px, py, whiteCol, (uint8_t)(tw * 125.0f));
      blendPixel(px - 1, py, themeCol, a);
      blendPixel(px + 1, py, themeCol, a);
      blendPixel(px, py - 1, themeCol, a);
      blendPixel(px, py + 1, themeCol, a);
      if (sparkles[i].size > 1) {
        blendPixel(px - 2, py, themeCol, a / 2);
        blendPixel(px + 2, py, themeCol, a / 2);
        blendPixel(px, py - 2, themeCol, a / 2);
        blendPixel(px, py + 2, themeCol, a / 2);
      }
    } else {
      const int rad = sparkles[i].size;
      for (int dy = -rad; dy <= rad; ++dy) {
        for (int dx = -rad; dx <= rad; ++dx) {
          if (dx * dx + dy * dy <= rad * rad) {
            blendPixel(px + dx, py + dy, themeCol, a);
          }
        }
      }
    }
  }

  // Sleek visor corner framing brackets
  const uint8_t brA = 125;
  for (int i = 0; i < 10; ++i) {
    blendPixel(7 + i, 7, themeCol, brA);
    blendPixel(7, 7 + i, themeCol, brA);
    blendPixel(TFT_WIDTH - 8 - i, 7, themeCol, brA);
    blendPixel(TFT_WIDTH - 8, 7 + i, themeCol, brA);
    blendPixel(7 + i, TFT_HEIGHT - 8, themeCol, brA);
    blendPixel(7, TFT_HEIGHT - 8 - i, themeCol, brA);
    blendPixel(TFT_WIDTH - 8 - i, TFT_HEIGHT - 8, themeCol, brA);
    blendPixel(TFT_WIDTH - 8, TFT_HEIGHT - 8 - i, themeCol, brA);
  }
}

static void drawSingleTeddyEar(float cx, float cy, float rOuter, float innerBiasX,
                               float tr, float tg, float tb) {
  const float bloomR = 6.0f;
  const int x0 = max(0, (int)floorf(cx - rOuter - bloomR));
  const int x1 = min(TFT_WIDTH - 1, (int)ceilf(cx + rOuter + bloomR));
  const int y0 = max(0, (int)floorf(cy - rOuter - bloomR));
  const int y1 = min(TFT_HEIGHT - 1, (int)ceilf(cy + rOuter + bloomR));

  const uint16_t outerCol = rgb565((uint8_t)tr, (uint8_t)tg, (uint8_t)tb);
  const uint16_t innerCol = rgb565((uint8_t)lerpf(tr, 255.0f, 0.42f),
                                   (uint8_t)lerpf(tg, 255.0f, 0.35f),
                                   (uint8_t)lerpf(tb, 255.0f, 0.42f));
  const float rInner = rOuter * 0.50f;
  const float icx = cx + innerBiasX;
  const float icy = cy + 2.0f;

  for (int py = y0; py <= y1; ++py) {
    const float dy = (float)py - cy;
    const float idy = (float)py - icy;
    uint16_t *row = psramFb + (size_t)py * TFT_WIDTH;
    for (int px = x0; px <= x1; ++px) {
      const float dx = (float)px - cx;
      const float dist = sqrtf(dx * dx + dy * dy) - rOuter;
      if (dist >= bloomR) continue;
      if (dist > 0.5f) {
        const float g = 1.0f - (dist - 0.5f) / (bloomR - 0.5f);
        row[px] = blend565(row[px], outerCol, (uint8_t)(g * g * 55.0f));
      } else {
        const float aa = (dist <= -0.5f) ? 1.0f : (0.5f - dist);
        // Glowing outer ring shell + softer glowing inner ear pad
        const float ringDist = fabsf(dist + 1.4f);
        if (ringDist < 1.8f) {
          const float ra = (1.0f - ringDist / 1.8f) * aa;
          row[px] = blend565(row[px], outerCol, (uint8_t)(ra * 185.0f));
        } else {
          row[px] = blend565(row[px], outerCol, (uint8_t)(aa * 32.0f));
        }
        const float idx = (float)px - icx;
        const float iDist = sqrtf(idx * idx + idy * idy) - rInner;
        if (iDist < 0.5f) {
          const float ia = (iDist <= -0.5f) ? 1.0f : (0.5f - iDist);
          row[px] = blend565(row[px], innerCol, (uint8_t)(ia * 75.0f));
        }
      }
    }
  }
}

static void drawTeddyEars(float earLift, float tr, float tg, float tb) {
  if (!earsEnabled) return;
  drawSingleTeddyEar(34.0f, 33.0f + earLift, 19.0f,  2.5f, tr, tg, tb);
  drawSingleTeddyEar(206.0f, 33.0f + earLift, 19.0f, -2.5f, tr, tg, tb);
}

static void drawSoftBlush(float cx, float cy, float rx, float ry, uint8_t maxAlpha) {
  if (maxAlpha < 4) return;
  const uint16_t blushCol = rgb565(255, 92, 150);
  const int x0 = max(0, (int)floorf(cx - rx));
  const int x1 = min(TFT_WIDTH - 1, (int)ceilf(cx + rx));
  const int y0 = max(0, (int)floorf(cy - ry));
  const int y1 = min(TFT_HEIGHT - 1, (int)ceilf(cy + ry));
  const float invRx = 1.0f / rx;
  const float invRy = 1.0f / ry;
  for (int py = y0; py <= y1; ++py) {
    const float ny = ((float)py - cy) * invRy;
    const float ny2 = ny * ny;
    uint16_t *row = psramFb + (size_t)py * TFT_WIDTH;
    for (int px = x0; px <= x1; ++px) {
      const float nx = ((float)px - cx) * invRx;
      const float r2 = nx * nx + ny2;
      if (r2 < 1.0f) {
        const float w = 1.0f - r2;
        row[px] = blend565(row[px], blushCol, (uint8_t)(w * w * (float)maxAlpha));
      }
    }
  }
}

// --- 3-Layer "Living Glass" SDF Eyes, Starlight & 3D Hearts ---

static void drawLivingGlassEye(float cx, float cy, float ew, float eh, float er,
                               float gazeX, float gazeY, float topLid, float topTilt,
                               float botArch, float pupilAlpha,
                               float tr, float tg, float tb) {
  const float hw = ew * 0.5f;
  const float hh = eh * 0.5f;
  const float r = clampf(er, 2.0f, fminf(hw, hh));
  const float bloomR = 14.5f;

  const float ex = cx + gazeX;
  const float ey = cy + gazeY;

  const int x0 = max(0, (int)floorf(ex - hw - bloomR));
  const int x1 = min(TFT_WIDTH - 1, (int)ceilf(ex + hw + bloomR));
  const int y0 = max(0, (int)floorf(ey - hh - bloomR));
  const int y1 = min(TFT_HEIGHT - 1, (int)ceilf(ey + hh + bloomR));

  // 3D parallax inner pupil coordinates (shifts extra with gaze)
  const float pxCenter = ex + gazeX * 0.42f;
  const float pyCenter = ey + gazeY * 0.42f + 1.5f;
  const float invPRx = 1.0f / (hw * 0.48f);
  const float invPRy = 1.0f / fmaxf(6.0f, hh * 0.48f);
  const bool showPupil = (pupilAlpha > 0.08f) && (eh > 26.0f) && (botArch < 14.0f);

  // Triple specular catchlight coordinates
  const float gx1 = ex - hw * 0.30f + gazeX * 0.30f;
  const float gy1 = ey - hh * 0.33f + gazeY * 0.30f;
  const float gx2 = ex + hw * 0.27f + gazeX * 0.22f;
  const float gy2 = ey + hh * 0.28f + gazeY * 0.22f;
  const float gx3 = ex + hw * 0.22f + gazeX * 0.15f;
  const float gy3 = ey - hh * 0.26f + gazeY * 0.15f;

  const uint16_t rimCol = rgb565((uint8_t)tr, (uint8_t)tg, (uint8_t)tb);
  const float invHw = 1.0f / hw;
  const float invHh = 1.0f / (2.0f * hh);

  for (int py = y0; py <= y1; ++py) {
    const float dyAbs = fabsf((float)py - ey);
    const float qy = dyAbs - (hh - r);
    const float vNorm = clampf(((float)py - (ey - hh)) * invHh, 0.0f, 1.0f);
    const float scanMul = (scanlinesOn && (py & 1)) ? 0.91f : 1.0f;
    const float pdy = ((float)py - pyCenter) * invPRy;
    const float pdy2 = pdy * pdy;
    uint16_t *row = psramFb + (size_t)py * TFT_WIDTH;

    for (int px = x0; px <= x1; ++px) {
      const float dxAbs = fabsf((float)px - ex);
      const float qx = dxAbs - (hw - r);

      const float ax = (qx > 0.0f) ? qx : 0.0f;
      const float ay = (qy > 0.0f) ? qy : 0.0f;
      const float sdBox = sqrtf(ax * ax + ay * ay) + fminf(fmaxf(qx, qy), 0.0f) - r;

      const float nx = clampf(((float)px - ex) * invHw, -1.15f, 1.15f);
      const float archFactor = clampf(1.0f - nx * nx * 0.85f, 0.0f, 1.0f);

      const float lidTopY = (ey - hh) + topLid * (2.0f * hh) + topTilt * nx * 24.0f;
      const float lidBotY = (ey + hh) - archFactor * botArch;
      const float sdTop = lidTopY - (float)py;
      const float sdBot = (float)py - lidBotY;
      const float dist = fmaxf(sdBox, fmaxf(sdTop, sdBot));

      if (dist >= bloomR) continue;

      if (dist > 0.5f) {
        const float t = 1.0f - (dist - 0.5f) / (bloomR - 0.5f);
        row[px] = blend565(row[px], rimCol, (uint8_t)(t * t * 115.0f));
      } else {
        const float aa = (dist <= -0.5f) ? 1.0f : (0.5f - dist);

        // Layer 1: Multi-stop jewel gradient + lower caustic bounce light
        const float shadeTop = 0.64f + 0.44f * vNorm; // deeper jewel top -> bright mid/bottom
        const float caustic = clampf((vNorm - 0.62f) * 2.6f, 0.0f, 1.0f) *
                              clampf(1.0f - (-dist) / 10.0f, 0.0f, 1.0f) * 0.42f;
        const float rimGlow = clampf(1.0f - (-dist) / 5.0f, 0.0f, 1.0f) * 0.16f;

        float cr = tr * shadeTop * scanMul;
        float cg = tg * shadeTop * scanMul;
        float cb = tb * shadeTop * scanMul;

        // Layer 2: 3D parallax inner dark pupil core + glowing iris ring
        if (showPupil) {
          const float pdx = ((float)px - pxCenter) * invPRx;
          const float pr = sqrtf(pdx * pdx + pdy2);
          if (pr < 1.15f) {
            if (pr < 0.82f) {
              const float k = 1.0f - 0.46f * pupilAlpha * clampf((0.82f - pr) * 3.5f, 0.0f, 1.0f);
              cr *= k; cg *= k; cb *= k;
            } else {
              // Subtle luminous iris ring around pupil
              const float ring = (1.0f - fabsf(pr - 0.96f) / 0.19f) * 0.24f * pupilAlpha;
              cr = lerpf(cr, 255.0f, ring);
              cg = lerpf(cg, 255.0f, ring);
              cb = lerpf(cb, 255.0f, ring);
            }
          }
        }

        // Apply lower caustic & rim bounce glow
        const float bounce = clampf(caustic + rimGlow, 0.0f, 0.65f);
        cr = lerpf(cr, 255.0f, bounce);
        cg = lerpf(cg, 255.0f, bounce);
        cb = lerpf(cb, 255.0f, bounce);

        // Layer 3: Triple glossy glass catchlights
        if (eh > 22.0f) {
          const float d1 = sqrtf(((float)px - gx1) * ((float)px - gx1) +
                                 ((float)py - gy1) * ((float)py - gy1));
          if (d1 < 6.4f) {
            const float gA = clampf((6.4f - d1) * 0.42f, 0.0f, 0.92f);
            cr = lerpf(cr, 255.0f, gA);
            cg = lerpf(cg, 255.0f, gA);
            cb = lerpf(cb, 255.0f, gA);
          }
          const float d2 = sqrtf(((float)px - gx2) * ((float)px - gx2) +
                                 ((float)py - gy2) * ((float)py - gy2));
          if (d2 < 2.8f) {
            const float gA = clampf((2.8f - d2) * 0.50f, 0.0f, 0.78f);
            cr = lerpf(cr, 255.0f, gA);
            cg = lerpf(cg, 255.0f, gA);
            cb = lerpf(cb, 255.0f, gA);
          }
          const float d3 = sqrtf(((float)px - gx3) * ((float)px - gx3) +
                                 ((float)py - gy3) * ((float)py - gy3));
          if (d3 < 1.8f) {
            const float gA = clampf((1.8f - d3) * 0.55f, 0.0f, 0.62f);
            cr = lerpf(cr, 255.0f, gA);
            cg = lerpf(cg, 255.0f, gA);
            cb = lerpf(cb, 255.0f, gA);
          }
        }

        const uint16_t eyeCol = rgb565((uint8_t)clampf(cr, 0.0f, 255.0f),
                                       (uint8_t)clampf(cg, 0.0f, 255.0f),
                                       (uint8_t)clampf(cb, 0.0f, 255.0f));
        row[px] = blend565(row[px], eyeCol, (uint8_t)(aa * 255.0f));
      }
    }
  }
}

static void drawStarryWowEye(float cx, float cy, float rOuter, float angleRad,
                             float tr, float tg, float tb) {
  // Glowing glass backdrop + rotating 4-point anime starlight inside!
  drawLivingGlassEye(cx, cy, rOuter * 1.95f, rOuter * 2.0f, rOuter,
                     0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f,
                     tr * 0.45f, tg * 0.65f, tb * 0.90f);

  const float cs = cosf(angleRad);
  const float sn = sinf(angleRad);
  const float s = rOuter * 0.85f;
  const float bloomR = 8.0f;
  const int x0 = max(0, (int)floorf(cx - s - bloomR));
  const int x1 = min(TFT_WIDTH - 1, (int)ceilf(cx + s + bloomR));
  const int y0 = max(0, (int)floorf(cy - s - bloomR));
  const int y1 = min(TFT_HEIGHT - 1, (int)ceilf(cy + s + bloomR));

  const uint16_t starGlow = rgb565(255, 240, 120);
  const uint16_t starCore = rgb565(255, 255, 235);

  for (int py = y0; py <= y1; ++py) {
    const float dy = (float)py - cy;
    uint16_t *row = psramFb + (size_t)py * TFT_WIDTH;
    for (int px = x0; px <= x1; ++px) {
      const float dx = (float)px - cx;
      const float u = fabsf(dx * cs - dy * sn);
      const float v = fabsf(dx * sn + dy * cs);
      const float d1 = (u * 3.1f + v) * 0.307f - s * 0.30f;
      const float d2 = (v * 3.1f + u) * 0.307f - s * 0.30f;
      const float dC = sqrtf(u * u + v * v) - s * 0.25f;
      const float dist = fminf(dC, fminf(d1, d2));
      if (dist >= bloomR) continue;
      if (dist > 0.5f) {
        const float g = 1.0f - (dist - 0.5f) / (bloomR - 0.5f);
        row[px] = blend565(row[px], starGlow, (uint8_t)(g * g * 125.0f));
      } else {
        const float aa = (dist <= -0.5f) ? 1.0f : (0.5f - dist);
        row[px] = blend565(row[px], starCore, (uint8_t)(aa * 245.0f));
      }
    }
  }
}

static void drawGlowHeart(float cx, float cy, float s, float tr, float tg, float tb) {
  const float bloomR = 14.0f;
  const int x0 = max(0, (int)floorf(cx - s * 0.78f - bloomR));
  const int x1 = min(TFT_WIDTH - 1, (int)ceilf(cx + s * 0.78f + bloomR));
  const int y0 = max(0, (int)floorf(cy - s * 0.74f - bloomR));
  const int y1 = min(TFT_HEIGHT - 1, (int)ceilf(cy + s * 0.68f + bloomR));
  const uint16_t rimCol = rgb565((uint8_t)tr, (uint8_t)tg, (uint8_t)tb);
  const float invS = 1.0f / s;
  const float gx1 = cx - s * 0.24f;
  const float gy1 = cy - s * 0.16f;
  const float gx2 = cx + s * 0.22f;
  const float gy2 = cy + s * 0.12f;

  for (int py = y0; py <= y1; ++py) {
    const float y = (cy + s * 0.52f - (float)py) * invS;
    const float scanMul = (scanlinesOn && (py & 1)) ? 0.91f : 1.0f;
    const float vGrad = 0.75f + 0.35f * clampf(1.0f - y, 0.0f, 1.0f);
    uint16_t *row = psramFb + (size_t)py * TFT_WIDTH;

    for (int px = x0; px <= x1; ++px) {
      const float x = fabsf((float)px - cx) * invS;
      float sd;
      if (y + x > 1.0f) {
        const float dx = x - 0.25f;
        const float dy = y - 0.75f;
        sd = sqrtf(dx * dx + dy * dy) - 0.35355339f;
      } else {
        const float m = 0.5f * fmaxf(x + y, 0.0f);
        const float dA = x * x + (y - 1.0f) * (y - 1.0f);
        const float dB = (x - m) * (x - m) + (y - m) * (y - m);
        sd = sqrtf(fminf(dA, dB)) * ((x - y > 0.0f) ? 1.0f : -1.0f);
      }
      const float dist = sd * s;
      if (dist >= bloomR) continue;

      if (dist > 0.5f) {
        const float t = 1.0f - (dist - 0.5f) / (bloomR - 0.5f);
        row[px] = blend565(row[px], rimCol, (uint8_t)(t * t * 125.0f));
      } else {
        const float aa = (dist <= -0.5f) ? 1.0f : (0.5f - dist);
        const float core = clampf((-dist) / 11.0f, 0.0f, 1.0f);
        const float bounce = 0.26f * core + clampf(1.0f - (-dist) / 4.5f, 0.0f, 1.0f) * 0.18f;
        float cr = tr * vGrad * scanMul;
        float cg = tg * vGrad * scanMul;
        float cb = tb * vGrad * scanMul;
        cr = lerpf(cr, 255.0f, bounce);
        cg = lerpf(cg, 255.0f, bounce);
        cb = lerpf(cb, 255.0f, bounce);

        const float d1 = sqrtf(((float)px - gx1) * ((float)px - gx1) +
                               ((float)py - gy1) * ((float)py - gy1));
        if (d1 < 5.6f) {
          const float gA = clampf((5.6f - d1) * 0.45f, 0.0f, 0.90f);
          cr = lerpf(cr, 255.0f, gA);
          cg = lerpf(cg, 255.0f, gA);
          cb = lerpf(cb, 255.0f, gA);
        }
        const float d2 = sqrtf(((float)px - gx2) * ((float)px - gx2) +
                               ((float)py - gy2) * ((float)py - gy2));
        if (d2 < 2.2f) {
          const float gA = clampf((2.2f - d2) * 0.55f, 0.0f, 0.65f);
          cr = lerpf(cr, 255.0f, gA);
          cg = lerpf(cg, 255.0f, gA);
          cb = lerpf(cb, 255.0f, gA);
        }
        row[px] = blend565(row[px], rgb565((uint8_t)clampf(cr, 0.0f, 255.0f),
                                           (uint8_t)clampf(cg, 0.0f, 255.0f),
                                           (uint8_t)clampf(cb, 0.0f, 255.0f)),
                           (uint8_t)(aa * 255.0f));
      }
    }
  }
}

// --- Glowing Capsules, Eyebrows, Teddy :3 Smile, Dual-Ribbon Waves & HUD ---

static void drawGlowCapsule(float x0, float y0, float x1, float y1, float thick,
                            float tr, float tg, float tb, float alphaScale = 1.0f) {
  const float r = thick * 0.5f;
  const float bloomR = 6.0f;
  const int bx0 = max(0, (int)floorf(fminf(x0, x1) - r - bloomR));
  const int bx1 = min(TFT_WIDTH - 1, (int)ceilf(fmaxf(x0, x1) + r + bloomR));
  const int by0 = max(0, (int)floorf(fminf(y0, y1) - r - bloomR));
  const int by1 = min(TFT_HEIGHT - 1, (int)ceilf(fmaxf(y0, y1) + r + bloomR));

  const float vx = x1 - x0;
  const float vy = y1 - y0;
  const float len2 = vx * vx + vy * vy;
  const uint16_t glowCol = rgb565((uint8_t)tr, (uint8_t)tg, (uint8_t)tb);
  const uint16_t coreCol = rgb565((uint8_t)lerpf(tr, 255.0f, 0.40f),
                                  (uint8_t)lerpf(tg, 255.0f, 0.40f),
                                  (uint8_t)lerpf(tb, 255.0f, 0.40f));

  for (int py = by0; py <= by1; ++py) {
    uint16_t *row = psramFb + (size_t)py * TFT_WIDTH;
    for (int px = bx0; px <= bx1; ++px) {
      const float wx = (float)px - x0;
      const float wy = (float)py - y0;
      const float t = (len2 > 1e-4f) ? clampf((wx * vx + wy * vy) / len2, 0.0f, 1.0f) : 0.0f;
      const float dx = wx - vx * t;
      const float dy = wy - vy * t;
      const float dist = sqrtf(dx * dx + dy * dy) - r;
      if (dist >= bloomR) continue;
      if (dist > 0.5f) {
        const float g = 1.0f - (dist - 0.5f) / (bloomR - 0.5f);
        row[px] = blend565(row[px], glowCol, (uint8_t)(g * g * 90.0f * alphaScale));
      } else {
        const float aa = (dist <= -0.5f) ? 1.0f : (0.5f - dist);
        row[px] = blend565(row[px], coreCol, (uint8_t)(aa * 255.0f * alphaScale));
      }
    }
  }
}

static void drawEyebrow(float cx, float cy, float halfW, float tilt,
                        float tr, float tg, float tb) {
  const float dy = tilt * 9.0f;
  const float xL = cx - halfW;
  const float xR = cx + halfW;
  const float yL = cy - dy;
  const float yM = cy - 3.0f;
  const float yR = cy + dy;
  drawGlowCapsule(xL, yL, cx, yM, 4.2f, tr, tg, tb, 0.82f);
  drawGlowCapsule(cx, yM, xR, yR, 4.2f, tr, tg, tb, 0.82f);
}

static void drawTeddySmile(float cx, float cy, float archH, float noseA,
                           float tr, float tg, float tb) {
  // Cute glowing soft bear nose dot
  if (noseA > 0.05f) {
    drawGlowCapsule(cx - 2.5f, cy - 15.0f, cx + 2.5f, cy - 15.0f, 6.2f,
                    lerpf(tr, 255.0f, 0.35f), lerpf(tg, 210.0f, 0.25f), lerpf(tb, 235.0f, 0.35f),
                    noseA * 0.90f);
  }
  if (archH < 1.5f) {
    drawGlowCapsule(cx - 12.0f, cy, cx + 12.0f, cy, 4.5f, tr, tg, tb, 0.85f);
    return;
  }
  // Signature cute ':3' double-arc teddy smile
  const float w = 13.5f;
  for (int side = -1; side <= 1; side += 2) {
    const float lobeCx = cx + (float)side * w;
    float px = lobeCx - w;
    float py = cy - 2.0f;
    for (int i = 1; i <= 7; ++i) {
      const float u = -1.0f + 2.0f * ((float)i / 7.0f);
      const float nx = lobeCx + u * w;
      const float ny = (cy - 2.0f) + (1.0f - u * u) * archH;
      drawGlowCapsule(px, py, nx, ny, 4.8f, tr, tg, tb, 0.95f);
      px = nx;
      py = ny;
    }
  }
}

static void drawEqualizerWave(float cx, float cy, float tSec, float tr, float tg, float tb) {
  const int barCount = 9;
  const float spacing = 13.5f;
  const float startX = cx - 0.5f * (float)(barCount - 1) * spacing;
  for (int i = 0; i < barCount; ++i) {
    const float env = 1.0f - 0.11f * fabsf((float)i - 4.0f);
    const float wave = 0.5f + 0.5f * sinf(tSec * 9.5f + (float)i * 0.82f);
    const float h = (6.0f + wave * 26.0f) * env;
    const float bx = startX + (float)i * spacing;
    drawGlowCapsule(bx, cy - h * 0.5f, bx, cy + h * 0.5f, 6.2f, tr, tg, tb, 0.95f);
  }
}

static void drawDualSpeakingWave(float cx, float cy, float tSec, float tr, float tg, float tb) {
  const float w = 50.0f;
  const int segs = 18;
  const float amp1 = 4.0f + 13.5f * (0.5f + 0.5f * sinf(tSec * 12.5f) * cosf(tSec * 4.2f));
  const float amp2 = 3.0f + 9.0f * (0.5f + 0.5f * cosf(tSec * 10.0f));

  // Secondary translucent echo wave
  float p2x = cx - w;
  float p2y = cy;
  for (int i = 1; i <= segs; ++i) {
    const float frac = (float)i / (float)segs;
    const float u = -1.0f + 2.0f * frac;
    const float env = 1.0f - u * u;
    const float nx = cx + u * w;
    const float ny = cy + sinf(frac * 6.28318f * 2.0f - tSec * 11.0f) * amp2 * env;
    drawGlowCapsule(p2x, p2y, nx, ny, 4.0f, tr, tg, tb, 0.42f);
    p2x = nx; p2y = ny;
  }

  // Primary luminous foreground voice ribbon
  float p1x = cx - w;
  float p1y = cy;
  for (int i = 1; i <= segs; ++i) {
    const float frac = (float)i / (float)segs;
    const float u = -1.0f + 2.0f * frac;
    const float env = 1.0f - u * u;
    const float nx = cx + u * w;
    const float ny = cy + sinf(frac * 6.28318f * 1.5f + tSec * 14.5f) * amp1 * env;
    drawGlowCapsule(p1x, p1y, nx, ny, 5.2f, tr, tg, tb, 1.0f);
    p1x = nx; p1y = ny;
  }
}

static void drawGlowZ(float x, float y, float s, float thick, float tr, float tg, float tb) {
  drawGlowCapsule(x, y, x + s, y, thick, tr, tg, tb);
  drawGlowCapsule(x + s, y, x, y + s, thick, tr, tg, tb);
  drawGlowCapsule(x, y + s, x + s, y + s, thick, tr, tg, tb);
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

static void drawHudAndProgress(float tSec, uint32_t exprAge, const char *label,
                               float tr, float tg, float tb) {
  if (!hudEnabled) return;
  const int len = (int)strlen(label);
  const int textW = len * 6 - 1;
  const int pillW = textW + 26;
  const int pillH = 19;
  const int px0 = (TFT_WIDTH - pillW) / 2;
  const int py0 = 8;
  const int r = 9;

  const uint16_t bgCol = rgb565(10, 16, 26);
  const uint16_t rimCol = rgb565((uint8_t)tr, (uint8_t)tg, (uint8_t)tb);

  for (int py = py0; py < py0 + pillH; ++py) {
    const int dy = (py < py0 + r) ? (py0 + r - py) : ((py >= py0 + pillH - r) ? (py - (py0 + pillH - r - 1)) : 0);
    for (int px = px0; px < px0 + pillW; ++px) {
      const int dx = (px < px0 + r) ? (px0 + r - px) : ((px >= px0 + pillW - r) ? (px - (px0 + pillW - r - 1)) : 0);
      const float d = sqrtf((float)(dx * dx + dy * dy));
      if (d <= (float)r + 0.5f) {
        blendPixel(px, py, (d >= (float)r - 0.8f) ? rimCol : bgCol, (d >= (float)r - 0.8f) ? 165 : 200);
      }
    }
  }

  // Pulsing status dot inside HUD pill
  const float pulse = 0.55f + 0.45f * sinf(tSec * 5.2f);
  const int dotCx = px0 + 10;
  const int dotCy = py0 + pillH / 2;
  for (int dy = -3; dy <= 3; ++dy) {
    for (int dx = -3; dx <= 3; ++dx) {
      if (dx * dx + dy * dy <= 7) {
        blendPixel(dotCx + dx, dotCy + dy, rimCol, (uint8_t)(pulse * 255.0f));
      }
    }
  }
  drawText5x7(px0 + 18, py0 + 6, label, rgb565(240, 250, 255), 240);

  // Sleek bottom auto-cycle progress bar
  if (autoCycle) {
    const int barW = 68;
    const int bx0 = (TFT_WIDTH - barW) / 2;
    const int by = TFT_HEIGHT - 12;
    const int fillW = (int)clampf(((float)exprAge / (float)EXPR_DURATION_MS) * (float)barW, 0.0f, (float)barW);
    for (int x = 0; x < barW; ++x) {
      blendPixel(bx0 + x, by, rimCol, (x <= fillW) ? 200 : 38);
      blendPixel(bx0 + x, by + 1, rimCol, (x <= fillW) ? 120 : 20);
    }
  }
}

// --- Morphing Engine & Composition ---

static void updateFaceMorph(float dtSec) {
  const FaceParams &tgt = EXPR_PRESETS[currentExpr];
  const float k = 1.0f - expf(-dtSec * 8.5f);
  curFace.eyeW        = lerpf(curFace.eyeW,        tgt.eyeW,        k);
  curFace.eyeH        = lerpf(curFace.eyeH,        tgt.eyeH,        k);
  curFace.eyeR        = lerpf(curFace.eyeR,        tgt.eyeR,        k);
  curFace.leftScaleY  = lerpf(curFace.leftScaleY,  tgt.leftScaleY,  k);
  curFace.rightScaleY = lerpf(curFace.rightScaleY, tgt.rightScaleY, k);
  curFace.gazeX       = lerpf(curFace.gazeX,       tgt.gazeX,       k);
  curFace.gazeY       = lerpf(curFace.gazeY,       tgt.gazeY,       k);
  curFace.topLidL     = lerpf(curFace.topLidL,     tgt.topLidL,     k);
  curFace.topLidR     = lerpf(curFace.topLidR,     tgt.topLidR,     k);
  curFace.topTiltL    = lerpf(curFace.topTiltL,    tgt.topTiltL,    k);
  curFace.topTiltR    = lerpf(curFace.topTiltR,    tgt.topTiltR,    k);
  curFace.botArchL    = lerpf(curFace.botArchL,    tgt.botArchL,    k);
  curFace.botArchR    = lerpf(curFace.botArchR,    tgt.botArchR,    k);
  curFace.browLiftL   = lerpf(curFace.browLiftL,   tgt.browLiftL,   k);
  curFace.browLiftR   = lerpf(curFace.browLiftR,   tgt.browLiftR,   k);
  curFace.browTiltL   = lerpf(curFace.browTiltL,   tgt.browTiltL,   k);
  curFace.browTiltR   = lerpf(curFace.browTiltR,   tgt.browTiltR,   k);
  curFace.earLift     = lerpf(curFace.earLift,     tgt.earLift,     k);
  curFace.smileArch   = lerpf(curFace.smileArch,   tgt.smileArch,   k);
  curFace.blushAlpha  = lerpf(curFace.blushAlpha,  tgt.blushAlpha,  k);
  curFace.noseAlpha   = lerpf(curFace.noseAlpha,   tgt.noseAlpha,   k);
  curFace.pupilAlpha  = lerpf(curFace.pupilAlpha,  tgt.pupilAlpha,  k);
  curFace.themeR      = lerpf(curFace.themeR,      tgt.themeR,      k);
  curFace.themeG      = lerpf(curFace.themeG,      tgt.themeG,      k);
  curFace.themeB      = lerpf(curFace.themeB,      tgt.themeB,      k);
}

static void renderFrame(uint32_t nowMs, float dtSec) {
  const float tSec = (float)nowMs * 0.001f;
  const uint32_t exprAge = nowMs - exprStartMs;

  updateFaceMorph(dtSec);
  renderNebulaBackground(tSec, dtSec, curFace.themeR, curFace.themeG, curFace.themeB);

  // Natural periodic blink (~3.2 s)
  if (nowMs - lastBlinkMs > 3200UL) {
    lastBlinkMs = nowMs;
  }
  float blink = 0.0f;
  if (currentExpr != EXPR_SLEEP && currentExpr != EXPR_LOVE && currentExpr != EXPR_WOW) {
    const uint32_t bDt = nowMs - lastBlinkMs;
    if (bDt < 150UL) {
      blink = (bDt < 75UL) ? ((float)bDt / 75.0f) : ((float)(150UL - bDt) / 75.0f);
    }
  }

  float bobY = sinf(tSec * 2.1f) * 2.4f;
  if (currentExpr == EXPR_HAPPY || currentExpr == EXPR_WOW) {
    bobY = -fabsf(sinf(tSec * 4.8f)) * 4.5f;
  } else if (currentExpr == EXPR_SLEEP) {
    bobY = sinf(tSec * 1.4f) * 3.2f;
  }

  float microGazeX = 0.0f;
  if (currentExpr == EXPR_IDLE) {
    if (exprAge > 900 && exprAge < 2100) microGazeX = 5.5f;
    else if (exprAge >= 2100 && exprAge < 3100) microGazeX = -5.5f;
  }

  drawTeddyEars(curFace.earLift + bobY * 0.45f, curFace.themeR, curFace.themeG, curFace.themeB);

  const float lx = 74.0f;
  const float rx = 166.0f;
  const float eyeY = 108.0f + bobY;

  // Soft rosy gradient blush
  const uint8_t bAlpha = (uint8_t)(curFace.blushAlpha * 140.0f);
  drawSoftBlush(42.0f, 146.0f + bobY, 19.0f, 10.5f, bAlpha);
  drawSoftBlush(198.0f, 146.0f + bobY, 19.0f, 10.5f, bAlpha);

  // Eyes: LOVE = 3D Glass Hearts; WOW = Rotating Starlight Eyes; others = 3-layer Living Glass
  if (currentExpr == EXPR_LOVE) {
    const float beat = 41.0f + fabsf(sinf(tSec * 5.0f)) * 6.5f;
    drawGlowHeart(lx, eyeY, beat, curFace.themeR, curFace.themeG, curFace.themeB);
    drawGlowHeart(rx, eyeY, beat, curFace.themeR, curFace.themeG, curFace.themeB);
  } else if (currentExpr == EXPR_WOW) {
    const float starR = 27.0f + sinf(tSec * 6.0f) * 1.8f;
    drawStarryWowEye(lx, eyeY, starR, tSec * 1.1f, curFace.themeR, curFace.themeG, curFace.themeB);
    drawStarryWowEye(rx, eyeY, starR, -tSec * 1.1f, curFace.themeR, curFace.themeG, curFace.themeB);
  } else {
    const float blinkScale = 1.0f - blink * 0.90f;
    const float hL = fmaxf(5.5f, curFace.eyeH * curFace.leftScaleY * blinkScale);
    const float hR = fmaxf(5.5f, curFace.eyeH * curFace.rightScaleY * blinkScale);
    drawLivingGlassEye(lx, eyeY, curFace.eyeW, hL, curFace.eyeR,
                       curFace.gazeX + microGazeX, curFace.gazeY,
                       curFace.topLidL, curFace.topTiltL, curFace.botArchL * blinkScale,
                       curFace.pupilAlpha, curFace.themeR, curFace.themeG, curFace.themeB);
    drawLivingGlassEye(rx, eyeY, curFace.eyeW, hR, curFace.eyeR,
                       curFace.gazeX + microGazeX, curFace.gazeY,
                       curFace.topLidR, curFace.topTiltR, curFace.botArchR * blinkScale,
                       curFace.pupilAlpha, curFace.themeR, curFace.themeG, curFace.themeB);
  }

  // Floating expressive eyebrows
  const float browBaseY = eyeY - curFace.eyeH * 0.5f - 12.0f;
  drawEyebrow(lx + (curFace.gazeX + microGazeX) * 0.35f, browBaseY + curFace.browLiftL,
              15.0f, curFace.browTiltL, curFace.themeR, curFace.themeG, curFace.themeB);
  drawEyebrow(rx + (curFace.gazeX + microGazeX) * 0.35f, browBaseY + curFace.browLiftR,
              15.0f, curFace.browTiltR, curFace.themeR, curFace.themeG, curFace.themeB);

  // Mouth & Voice Visualizer area
  const float mouthY = 176.0f + bobY * 0.65f;
  if (currentExpr == EXPR_LISTEN) {
    drawEqualizerWave(120.0f, 184.0f, tSec, curFace.themeR, curFace.themeG, curFace.themeB);
  } else if (currentExpr == EXPR_SPEAK) {
    drawDualSpeakingWave(120.0f, 180.0f, tSec, curFace.themeR, curFace.themeG, curFace.themeB);
  } else if (currentExpr == EXPR_SLEEP) {
    const float br = 0.5f + 0.5f * sinf(tSec * 1.8f);
    drawGlowCapsule(116.0f, mouthY, 124.0f, mouthY, 6.0f + br * 4.0f,
                    curFace.themeR, curFace.themeG, curFace.themeB);
    const float drift = br * 10.0f;
    drawGlowZ(180.0f, 54.0f - drift, 15.0f, 3.0f, curFace.themeR, curFace.themeG, curFace.themeB);
    drawGlowZ(201.0f, 38.0f - drift * 0.6f, 10.0f, 2.4f, curFace.themeR, curFace.themeG, curFace.themeB);
  } else if (currentExpr == EXPR_WOW) {
    const float mr = 10.0f + (0.5f + 0.5f * sinf(tSec * 7.5f)) * 4.5f;
    drawGlowCapsule(120.0f, mouthY - 2.0f, 120.0f, mouthY + 2.0f, mr * 2.0f,
                    curFace.themeR, curFace.themeG, curFace.themeB);
  } else {
    drawTeddySmile(120.0f, mouthY, curFace.smileArch, curFace.noseAlpha,
                   curFace.themeR, curFace.themeG, curFace.themeB);
    if (currentExpr == EXPR_THINK) {
      for (int i = 0; i < 3; ++i) {
        const float p = sinf(tSec * 5.8f - (float)i * 0.9f);
        const float dy = (p > 0.0f) ? (-p * 6.0f) : 0.0f;
        drawGlowCapsule(98.0f + (float)i * 22.0f, 200.0f + dy,
                        98.0f + (float)i * 22.0f, 200.0f + dy, 6.8f,
                        curFace.themeR, curFace.themeG, curFace.themeB);
      }
    }
  }

  drawHudAndProgress(tSec, exprAge, EXPR_HUD[currentExpr], curFace.themeR, curFace.themeG, curFace.themeB);
}

// --- Serial Control & Telemetry ---

static void printStatus() {
  const uint32_t totalMs = lastRenderMs + lastFlushMs;
  const float fps = (totalMs > 0) ? (1000.0f / (float)totalMs) : 0.0f;
  Serial.printf("[Teddyy %u/%u: %s] auto=%s | spi=%lu MHz | render=%lu ms + flush=%lu ms (~%.1f FPS) | int=%lu B | psram=%lu B | rst=%d | up=%lu ms\n",
                (unsigned)(currentExpr + 1), (unsigned)EXPR_COUNT, EXPR_NAMES[currentExpr],
                autoCycle ? "ON" : "OFF",
                (unsigned long)(SPI_SPEEDS_HZ[speedIdx] / 1000000UL),
                (unsigned long)lastRenderMs, (unsigned long)lastFlushMs, fps,
                (unsigned long)heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT),
                (unsigned long)ESP.getFreePsram(),
                (int)esp_reset_reason(),
                (unsigned long)millis());
}

static void setExpression(uint8_t nextExpr, uint32_t nowMs) {
  currentExpr = nextExpr % EXPR_COUNT;
  exprStartMs = nowMs;
  printStatus();
}

static void handleSerial(uint32_t nowMs) {
  while (Serial.available() > 0) {
    const int ch = Serial.read();
    if (ch == '\r' || ch == '\n' || ch == ' ') continue;
    if (ch >= '1' && ch <= '9') {
      autoCycle = false;
      setExpression((uint8_t)(ch - '1'), nowMs);
      continue;
    }
    switch (ch) {
      case 'a':
      case 'A':
        autoCycle = !autoCycle;
        exprStartMs = nowMs;
        Serial.printf("Auto-cycle -> %s\n", autoCycle ? "ON" : "OFF");
        printStatus();
        break;
      case 'n':
      case 'N':
        setExpression((uint8_t)(currentExpr + 1), nowMs);
        break;
      case 's':
      case 'S':
        speedIdx = (speedIdx + 1) % SPI_SPEED_COUNT;
        st7789Init();
        Serial.printf("SPI speed -> %lu MHz\n", (unsigned long)(SPI_SPEEDS_HZ[speedIdx] / 1000000UL));
        printStatus();
        break;
      case 'u':
      case 'U':
        hudEnabled = !hudEnabled;
        Serial.printf("Teddyy HUD -> %s\n", hudEnabled ? "ON" : "OFF");
        break;
      case 'e':
      case 'E':
        earsEnabled = !earsEnabled;
        Serial.printf("Teddyy ears -> %s\n", earsEnabled ? "ON" : "OFF");
        break;
      case 'l':
      case 'L':
        scanlinesOn = !scanlinesOn;
        Serial.printf("OLED scanlines -> %s\n", scanlinesOn ? "ON" : "OFF");
        break;
      case 'r':
      case 'R':
        rotation = (rotation + 1) & 0x03;
        st7789ApplyOrientation();
        Serial.printf("Rotation -> %u\n", (unsigned)rotation);
        break;
      case '?':
        printStatus();
        Serial.println("Commands [115200 baud]: a=auto  n=next  1..9=pick  s=speed(40/20/10MHz)  u=hud  e=ears  l=scanlines  r=rotate  ?=status");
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

  if (esp_psram_is_initialized()) {
    psramFb = (uint16_t *)heap_caps_malloc(FB_BYTES, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
  }
  if (!psramFb) {
    Serial.println("ERROR: PSRAM framebuffer allocation failed. Check OPI PSRAM setting!");
  } else {
    curFace = EXPR_PRESETS[EXPR_IDLE];
    initTablesAndParticles();
    lastTickMs = millis();
    Serial.println("\n--- TEDDYY V3 ULTRA EDITION / ST7789 240x240 ---");
    Serial.println("Commands [115200 baud]: a=auto  n=next  1..9=pick  s=speed(40/20/10MHz)  u=hud  e=ears  l=scanlines  r=rotate  ?=status");
    setExpression(EXPR_IDLE, lastTickMs);
  }
}

void loop() {
  const uint32_t nowMs = millis();
  handleSerial(nowMs);

  if (!psramFb) {
    delay(2000);
    Serial.println("Waiting: PSRAM framebuffer unavailable.");
    return;
  }

  float dtSec = (float)(nowMs - lastTickMs) * 0.001f;
  if (dtSec > 0.1f) dtSec = 0.1f;
  lastTickMs = nowMs;

  if (autoCycle && (nowMs - exprStartMs >= EXPR_DURATION_MS)) {
    setExpression((uint8_t)(currentExpr + 1), nowMs);
  }

  const int64_t r0 = esp_timer_get_time();
  renderFrame(nowMs, dtSec);
  lastRenderMs = (uint32_t)((esp_timer_get_time() - r0 + 500) / 1000);
  lastFlushMs  = st7789FlushFramebuffer();
}
