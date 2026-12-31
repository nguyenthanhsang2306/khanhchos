# Common Errors & Verified Fixes (`.domain-kb/common-errors.md`)

All entries below are grounded in `[PRIMARY MATERIAL: SRC-01]` (`NHAT_KY_TIEN_DO.md` Section 5 & `README.md` Section 2–3).

## 1. `Compilation error: Missing FQBN` (Arduino IDE 2.3.7)
- **Cause:** Board not selected in `Select Board` / `Tools > Board` before adjusting options.
- **Verified Fix:** Select `ESP32S3 Dev Module` first, then set `Flash Mode: QIO 80MHz`, `Flash Size: 16MB (128Mb)`, `PSRAM: OPI PSRAM`, `Partition Scheme: 16M Flash (3MB APP/9.9MB FATFS)`, `USB Mode: Hardware CDC and JTAG`, `USB CDC On Boot: Disabled`. `[PRIMARY MATERIAL: SRC-01]`

## 2. `PSRAM initialized = NO` on ESP32-S3-N16R8
- **Cause:** `ESP32S3 Dev Module` defaults to `PSRAM: Disabled`.
- **Verified Fix:** Enable `Tools > PSRAM: OPI PSRAM` (CLI `PSRAM=opi`). Re-test with `01_board_info.ino`; expected `8388608 bytes (8.00 MiB)`. `[PRIMARY MATERIAL: SRC-01, SRC-03]`

## 3. Silent Serial Monitor After `entry 0x403c88b8`
- **Cause:** Either `Flash Mode: OPI 80MHz` was selected (only PSRAM is OPI on N16R8; Flash 16 MB is `QIO 80MHz`), or `USB CDC On Boot: Enabled` routed `Serial` to the unplugged `USB-OTG` port while plugged into `USB-UART (CH343P)`.
- **Verified Fix:** Lock `Flash Mode: QIO 80MHz` + `PSRAM: OPI PSRAM` + `USB CDC On Boot: Disabled` when using `USB-UART (CH343P)`. `[PRIMARY MATERIAL: SRC-01]`

## 4. ST7789 Power & `3V3` Pin Limitation on PCB V1695
- **Cause:** `ESP32-S3 WROOM V1695` header exposes only one `3V3` pin (next to `EN`), and `1.54TFT-SPI-ST7789 Ver:1.1` has onboard LDO `U7` + `470 Ω` signal resistors.
- **Verified Fix:** Wire screen `VCC -> 5V` (regulated by `U7`) and `BL -> 3V3`. Keep logic pins at `3.3 V`, double-check not to plug into `EN` below `3V3`, and inspect `GND–VCC` for solder bridges before power-on (`SRC-02` Section 2 notes a prior `GND–VCC` solder bridge had to be cleaned). `[PRIMARY MATERIAL: SRC-01, SRC-02]`

## 5. Hardware Safety Traps (Hard Stops)
- **Speaker to GPIO:** Connecting the `8 Ω 2 W` speaker directly to ESP32-S3 GPIO risks permanent pin/SoC damage. Always drive via `MAX98357A`. `[PRIMARY MATERIAL: SRC-01, SRC-02]`
- **5 V to INMP441:** `INMP441` is strictly `3.3 V` (`3.6 V` max); `5 V` damages the MEMS sensor. `[PRIMARY MATERIAL: SRC-01, SRC-02]`
- **Thin `0.1 mm` wire on power/speaker:** Causes voltage drop, heating, or open circuit; use `22–24 AWG` for power and speaker leads. `[PRIMARY MATERIAL: SRC-01, SRC-02]`
- **Unverified 16340 battery / `5 V 2 A` module:** Held offline (`GAP-01`) until cell chemistry, BMS, `R_PROG`, and back-feed isolation are verified. `[PRIMARY MATERIAL: SRC-01]`
