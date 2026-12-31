<!-- source_role: PRIMARY_USER_MATERIAL -->
# ST7789 1.54" 240×240 SPI Display Bring-Up (`HARDWARE_VERIFIED`)

## Verified Hardware Wiring & Panel Parameters

[PRIMARY MATERIAL] (`SRC-01` Section 2 #2 & Section 4 Step 3; `SRC-04` lines 16–59, 98–156):
- **Panel Revision:** `1.54TFT-SPI-ST7789 Ver:1.1` (`8-pin`: `GND, VCC, SCL, SDA, RST, DC, CS, BL`, onboard LDO `U7`, backlight transistor `U6`, `470 Ω` series resistors `471`).
- **Actual ESP32-S3 Wiring (`SRC-01` Step 3):** `GND->GND`, `VCC->5V` (via `U7`), `BL->3V3`, `SCL->GPIO21`, `SDA->GPIO47`, `RST->GPIO2`, `DC->GPIO14`, `CS->GPIO38` (MicroSD slot empty). *(Note: `02_st7789_test.ino` prints `"VCC=3V3"` as a static Serial string in `printStatus()`, while real hardware uses `VCC=5V`, `BL=3V3`.)*
- **Verified Protocol & Geometry (`02_st7789_test.ino`):**
  - Bus: Hardware `FSPI` (`SPI2`) via GPIO matrix, `SPI_MODE0`.
  - Orientation: `rot=0`, `MADCTL=0x00` (`xOffset=0, yOffset=0`), color order `RGB`, `COLMOD=0x55` (`RGB565`), `INVON (0x21)`.

## Measured Performance & Memory Margins (`HARDWARE_VERIFIED`)

[PRIMARY MATERIAL] (`SRC-01` Section 4 Step 3):
- **`02_st7789_test.ino` (`[Measured-Log]`):**
  - `10 MHz`: `Fill BLACK -> 96 ms`, `clear=96 ms`, `Reset reason=1`, `Internal free=345004 bytes`, `PSRAM free=8384788 bytes`.
  - `40 MHz` (cycled via `'s'`): `clear=27 ms` (~`37 FPS`), visually clean at both `20 MHz` and `40 MHz`, `Reset reason=1`, `Internal free=345004 bytes`, `PSRAM free=8384788 bytes` (0 PSRAM collision).
- **`02b_st7789_faces.ino` (`[Measured-Log]` v1; `SRC-05`):**
  - Uses `115.2 KB` (`240×240×2`) RGB565 framebuffer in PSRAM (`int=345204 B`, `psram=8268048 B`, `rst=1`, stable up to `273.3 s`).
  - Measured flush speed: `10 MHz = 97 ms (~10.3 FPS)`, `20 MHz = 51 ms (~19.6 FPS)`, `40 MHz = 28 ms (~35.7 FPS)`.
  - Upgraded v2 SDF neon bloom sketch (`02b_st7789_faces.ino`): `BUILD_VERIFIED` (`exit 0`, awaiting flash).
- **`02c_teddyy_meme.ino` (`SRC-06`):** Present in repo (8 lossless `240×240` memes in `meme_assets.h`, `40 MHz` default); `STATIC_ANALYSIS` only (no flash log recorded in `SRC-01`).
