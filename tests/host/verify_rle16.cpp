// Host C++17 parity harness for tests/arduino/02c_teddyy_meme/meme_assets.h
// Compile (from repo root):
//   g++ -std=c++17 -O2 -Wall -Wextra -Itests/host/shim tests/host/verify_rle16.cpp -o tests/host/verify_rle16.exe
// Read-only against tests/arduino/: includes meme_assets.h directly without modification.

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <vector>

#include "../../tests/arduino/02c_teddyy_meme/meme_assets.h"

namespace {

constexpr uint64_t kFnv1aOffsetBasis = 0xCBF29CE484222325ULL;
constexpr uint64_t kFnv1aPrime       = 0x100000001B3ULL;

// Exact mirror of decodeRle16() from tests/arduino/02c_teddyy_meme/02c_teddyy_meme.ino
static bool decodeRle16(const uint16_t *rle, size_t rleLen, uint16_t *dst, size_t *outPosOut) {
  size_t idx = 0;
  size_t outPos = 0;
  while (idx < rleLen && outPos < MEME_PIXELS) {
    const uint16_t hdr = pgm_read_word(&rle[idx++]);
    if (hdr & 0x8000U) {
      const size_t cnt = static_cast<size_t>(hdr & 0x7FFFU) + 1U;
      if (idx >= rleLen) {
        if (outPosOut != nullptr) {
          *outPosOut = outPos;
        }
        return false;
      }
      const uint16_t val = pgm_read_word(&rle[idx++]);
      const size_t endPos = min(MEME_PIXELS, outPos + cnt);
      while (outPos < endPos) {
        dst[outPos++] = val;
      }
    } else {
      const size_t cnt = static_cast<size_t>(hdr) + 1U;
      const size_t endPos = min(MEME_PIXELS, outPos + cnt);
      while (outPos < endPos && idx < rleLen) {
        dst[outPos++] = pgm_read_word(&rle[idx++]);
      }
    }
  }
  if (outPosOut != nullptr) {
    *outPosOut = outPos;
  }
  return outPos == MEME_PIXELS;
}

static uint64_t fnv1a64BytesLe(const std::vector<uint16_t> &pixels) {
  uint64_t h = kFnv1aOffsetBasis;
  for (uint16_t w : pixels) {
    const uint8_t lo = static_cast<uint8_t>(w & 0xFFU);
    const uint8_t hi = static_cast<uint8_t>((w >> 8) & 0xFFU);
    h ^= static_cast<uint64_t>(lo);
    h *= kFnv1aPrime;
    h ^= static_cast<uint64_t>(hi);
    h *= kFnv1aPrime;
  }
  return h;
}

static uint64_t fnv1a64Words(const std::vector<uint16_t> &pixels) {
  uint64_t h = kFnv1aOffsetBasis;
  for (uint16_t w : pixels) {
    h ^= static_cast<uint64_t>(w);
    h *= kFnv1aPrime;
  }
  return h;
}

}  // namespace

int main() {
  std::vector<uint16_t> fb(MEME_PIXELS, 0);
  bool allOk = true;

  std::printf("{\n");
  std::printf("  \"width\": %zu,\n", MEME_WIDTH);
  std::printf("  \"height\": %zu,\n", MEME_HEIGHT);
  std::printf("  \"pixels\": %zu,\n", MEME_PIXELS);
  std::printf("  \"count\": %zu,\n", MEME_COUNT);
  std::printf("  \"endianness\": \"little-endian-rgb565\",\n");
  std::printf("  \"memes\": [\n");

  for (size_t i = 0; i < MEME_COUNT; ++i) {
    std::fill(fb.begin(), fb.end(), 0);
    size_t outPos = 0;
    const bool ok = decodeRle16(MEME_ASSETS[i].rle, MEME_ASSETS[i].rleLen, fb.data(), &outPos);
    const bool pixelOk = ok && (outPos == 57600U);
    if (!pixelOk) {
      allOk = false;
    }

    const uint64_t fnvBytes = fnv1a64BytesLe(fb);
    const uint64_t fnvWords = fnv1a64Words(fb);

    std::printf("    {\n");
    std::printf("      \"index\": %zu,\n", i);
    std::printf("      \"name\": \"%s\",\n", MEME_ASSETS[i].name);
    std::printf("      \"rleLen\": %zu,\n", MEME_ASSETS[i].rleLen);
    std::printf("      \"motionMode\": %u,\n", static_cast<unsigned>(MEME_ASSETS[i].motionMode));
    std::printf("      \"outPos\": %zu,\n", outPos);
    std::printf("      \"ok\": %s,\n", pixelOk ? "true" : "false");
    std::printf("      \"raw_rgb565_fnv1a64\": \"0x%016llx\",\n",
                static_cast<unsigned long long>(fnvBytes));
    std::printf("      \"raw_rgb565_fnv1a64_u16\": \"0x%016llx\"\n",
                static_cast<unsigned long long>(fnvWords));
    std::printf("    }%s\n", (i + 1 < MEME_COUNT) ? "," : "");
  }

  std::printf("  ],\n");
  std::printf("  \"all_ok\": %s\n", allOk ? "true" : "false");
  std::printf("}\n");

  return allOk ? 0 : 1;
}
