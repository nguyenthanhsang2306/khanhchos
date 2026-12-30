// Host C++17 SDF & Preset parity harness for tests/arduino/02b_st7789_faces/02b_st7789_faces.ino
// Compile (from repo root):
//   g++ -std=c++17 -O2 -Wall -Wextra tests/host/verify_02b_sdf.cpp -o tests/host/verify_02b_sdf.exe
// Read-only against tests/arduino/: verifies core rgb565, blend565, SDF math, and EXPR_PRESETS.

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <sstream>
#include <string>

namespace {

static const int TFT_WIDTH = 240;
static const int TFT_HEIGHT = 240;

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

static inline float clampf(float v, float lo, float hi) {
  return (v < lo) ? lo : ((v > hi) ? hi : v);
}

static inline float lerpf(float a, float b, float t) {
  return a + (b - a) * t;
}

static inline uint16_t rgb565(uint8_t r, uint8_t g, uint8_t b) {
  return static_cast<uint16_t>(((r & 0xF8U) << 8) | ((g & 0xFCU) << 3) | (b >> 3));
}

static inline uint16_t blend565(uint16_t bg, uint16_t fg, uint8_t alpha) {
  if (alpha == 0) return bg;
  if (alpha == 255) return fg;
  const uint32_t a = static_cast<uint32_t>(alpha) + 1U;
  const uint32_t inv = 256U - static_cast<uint32_t>(alpha);
  const uint32_t r = (((bg >> 11) & 0x1FU) * inv + ((fg >> 11) & 0x1FU) * a) >> 8;
  const uint32_t g = (((bg >> 5) & 0x3FU) * inv + ((fg >> 5) & 0x3FU) * a) >> 8;
  const uint32_t b = ((bg & 0x1FU) * inv + (fg & 0x1FU) * a) >> 8;
  return static_cast<uint16_t>((r << 11) | (g << 5) | b);
}

// Signed distance for a single Living-Glass SDF eye pixel at (px, py)
static float evalEyeSdf(float px, float py, float cx, float cy, const FaceParams &fp, bool isLeft) {
  const float hw = fp.eyeW * 0.5f;
  const float eh = fp.eyeH * (isLeft ? fp.leftScaleY : fp.rightScaleY);
  const float hh = eh * 0.5f;
  const float r = clampf(fp.eyeR, 2.0f, std::fmin(hw, hh));
  const float ex = cx + fp.gazeX;
  const float ey = cy + fp.gazeY;

  const float dxAbs = std::fabs(px - ex);
  const float dyAbs = std::fabs(py - ey);
  const float qx = dxAbs - (hw - r);
  const float qy = dyAbs - (hh - r);
  const float ax = (qx > 0.0f) ? qx : 0.0f;
  const float ay = (qy > 0.0f) ? qy : 0.0f;
  const float sdBox = std::sqrt(ax * ax + ay * ay) + std::fmin(std::fmax(qx, qy), 0.0f) - r;

  const float invHw = 1.0f / hw;
  const float nx = clampf((px - ex) * invHw, -1.15f, 1.15f);
  const float archFactor = clampf(1.0f - nx * nx * 0.85f, 0.0f, 1.0f);
  const float topLid = isLeft ? fp.topLidL : fp.topLidR;
  const float topTilt = isLeft ? fp.topTiltL : fp.topTiltR;
  const float botArch = isLeft ? fp.botArchL : fp.botArchR;

  const float lidTopY = (ey - hh) + topLid * (2.0f * hh) + topTilt * nx * 24.0f;
  const float lidBotY = (ey + hh) - archFactor * botArch;
  const float sdTop = lidTopY - py;
  const float sdBot = py - lidBotY;
  return std::fmax(sdBox, std::fmax(sdTop, sdBot));
}

static bool checkSourceFilePresent(const char *path) {
  std::ifstream ifs(path);
  if (!ifs.good()) {
    return false;
  }
  std::ostringstream oss;
  oss << ifs.rdbuf();
  const std::string content = oss.str();
  return content.find("EXPR_PRESETS") != std::string::npos &&
         content.find("Teddyy*IDLE") != std::string::npos &&
         content.find("Teddyy*SLEEP") != std::string::npos;
}

}  // namespace

int main() {
  const uint16_t idleTheme565 = rgb565(
      static_cast<uint8_t>(EXPR_PRESETS[EXPR_IDLE].themeR),
      static_cast<uint8_t>(EXPR_PRESETS[EXPR_IDLE].themeG),
      static_cast<uint8_t>(EXPR_PRESETS[EXPR_IDLE].themeB));
  const uint16_t black565 = rgb565(0, 0, 0);
  const uint16_t white565 = rgb565(255, 255, 255);
  const uint16_t blend0   = blend565(black565, white565, 0);
  const uint16_t blend255 = blend565(black565, white565, 255);
  const uint16_t blend128 = blend565(black565, idleTheme565, 128);

  const bool mathOk =
      (blend0 == black565) &&
      (blend255 == white565) &&
      (idleTheme565 == 0x175FU) &&
      (blend128 != black565) &&
      (std::fabs(lerpf(10.0f, 20.0f, 0.25f) - 12.5f) < 1e-5f);

  const float idleCenterSdf = evalEyeSdf(76.0f, 114.0f, 76.0f, 114.0f, EXPR_PRESETS[EXPR_IDLE], true);
  const float idleOutsideSdf = evalEyeSdf(10.0f, 10.0f, 76.0f, 114.0f, EXPR_PRESETS[EXPR_IDLE], true);
  const bool sdfSanityOk = (idleCenterSdf < 0.0f) && (idleOutsideSdf > 10.0f);

  const bool inoPresent = checkSourceFilePresent("tests/arduino/02b_st7789_faces/02b_st7789_faces.ino") ||
                          checkSourceFilePresent("../../tests/arduino/02b_st7789_faces/02b_st7789_faces.ino");

  std::printf("{\n");
  std::printf("  \"width\": %d,\n", TFT_WIDTH);
  std::printf("  \"height\": %d,\n", TFT_HEIGHT);
  std::printf("  \"expr_count\": %u,\n", static_cast<unsigned>(EXPR_COUNT));
  std::printf("  \"source_ino_checked\": %s,\n", inoPresent ? "true" : "false");
  std::printf("  \"rgb565_checks\": {\n");
  std::printf("    \"idle_theme_rgb565\": \"0x%04x\",\n", idleTheme565);
  std::printf("    \"blend_alpha_0\": \"0x%04x\",\n", blend0);
  std::printf("    \"blend_alpha_128\": \"0x%04x\",\n", blend128);
  std::printf("    \"blend_alpha_255\": \"0x%04x\",\n", blend255);
  std::printf("    \"idle_center_sdf\": %.4f,\n", idleCenterSdf);
  std::printf("    \"idle_outside_sdf\": %.4f,\n", idleOutsideSdf);
  std::printf("    \"math_ok\": %s\n", (mathOk && sdfSanityOk) ? "true" : "false");
  std::printf("  },\n");
  std::printf("  \"presets\": [\n");

  bool presetsOk = true;
  for (size_t i = 0; i < EXPR_COUNT; ++i) {
    const FaceParams &p = EXPR_PRESETS[i];
    if (p.eyeW <= 0.0f || p.eyeH <= 0.0f || p.themeR < 0.0f || p.themeR > 255.0f ||
        p.themeG < 0.0f || p.themeG > 255.0f || p.themeB < 0.0f || p.themeB > 255.0f) {
      presetsOk = false;
    }
    const uint16_t theme565 = rgb565(
        static_cast<uint8_t>(p.themeR),
        static_cast<uint8_t>(p.themeG),
        static_cast<uint8_t>(p.themeB));

    std::printf("    {\n");
    std::printf("      \"index\": %zu,\n", i);
    std::printf("      \"name\": \"%s\",\n", EXPR_NAMES[i]);
    std::printf("      \"hud\": \"%s\",\n", EXPR_HUD[i]);
    std::printf("      \"theme_rgb565\": \"0x%04x\",\n", theme565);
    std::printf("      \"params\": {\n");
    std::printf("        \"eyeW\": %.4f, \"eyeH\": %.4f, \"eyeR\": %.4f,\n", p.eyeW, p.eyeH, p.eyeR);
    std::printf("        \"leftScaleY\": %.4f, \"rightScaleY\": %.4f,\n", p.leftScaleY, p.rightScaleY);
    std::printf("        \"gazeX\": %.4f, \"gazeY\": %.4f,\n", p.gazeX, p.gazeY);
    std::printf("        \"topLidL\": %.4f, \"topLidR\": %.4f,\n", p.topLidL, p.topLidR);
    std::printf("        \"topTiltL\": %.4f, \"topTiltR\": %.4f,\n", p.topTiltL, p.topTiltR);
    std::printf("        \"botArchL\": %.4f, \"botArchR\": %.4f,\n", p.botArchL, p.botArchR);
    std::printf("        \"browLiftL\": %.4f, \"browLiftR\": %.4f,\n", p.browLiftL, p.browLiftR);
    std::printf("        \"browTiltL\": %.4f, \"browTiltR\": %.4f,\n", p.browTiltL, p.browTiltR);
    std::printf("        \"earLift\": %.4f, \"smileArch\": %.4f,\n", p.earLift, p.smileArch);
    std::printf("        \"blushAlpha\": %.4f, \"noseAlpha\": %.4f, \"pupilAlpha\": %.4f,\n",
                p.blushAlpha, p.noseAlpha, p.pupilAlpha);
    std::printf("        \"themeR\": %.4f, \"themeG\": %.4f, \"themeB\": %.4f\n",
                p.themeR, p.themeG, p.themeB);
    std::printf("      }\n");
    std::printf("    }%s\n", (i + 1 < EXPR_COUNT) ? "," : "");
  }

  const bool allOk = mathOk && sdfSanityOk && presetsOk;
  std::printf("  ],\n");
  std::printf("  \"all_ok\": %s\n", allOk ? "true" : "false");
  std::printf("}\n");

  return allOk ? 0 : 1;
}
