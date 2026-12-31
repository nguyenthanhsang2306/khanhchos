# Embedded Hardware Bring-Up Checklists (Arduino, ESP32, STM32)

Modular bench checklists covering power/battery safety, wire sizing, board-variant pinout pitfalls, USB/SPI/PSRAM isolation, display/camera debugging, and I2S audio/BTL speaker bring-up.

---

## 1. Power Rails, Battery Safety & Wire Sizing (Zero Trial-and-Error)

1. **Pre-Energize Battery Hard-Stop Checklist (Mandatory Before Wiring Cells):**
   - **Disambiguate Conflicting Labels:** Never charge or parallel/series-wire cells with conflicting shop descriptions (e.g., `"16340 CR123A"`). Primary `CR123A` (`3.0 V` lithium) cells **must NEVER be charged**; measuring `< 0.1 V` (`0.05 V`) voltage delta between two unverified cells does **not** prove matched capacity, internal resistance, or safe pairing. Never solder directly onto bare lithium cells; use a proper USB supply for initial prototype bring-up.
   - **Verify Cell + BMS + Charger IC:** Confirm exact cell datasheet chemistry (`Li-ion` `3.6–4.2 V` vs `LiFePO4` `3.2–3.65 V`), continuous C-rate, matching `1S`/`2S` BMS protection, and actual charger IC `R_PROG` limit. A module labeled `"5V 2A output"` states only its boost converter rating, **not** safe battery charge current (e.g., `5 V * 2 A` at `90%` boost efficiency draws `~3.00 A` from a `3.7 V` cell).
   - **Dual-Supply & Continuity Check:** Before powering on, verify polarity, run a power-off continuity/resistance check for rail-to-GND solder bridges, confirm no simultaneous dual-`5V` USB + boost back-feeding without a verified power-mux, and confirm smoke extraction when soldering.
2. **Wire Gauge & Rail Integrity:**
   - Thin `0.1 mm` enameled copper wire ($\rho \approx 1.68 \times 10^{-8}\ \Omega\cdot\text{m} \Rightarrow \approx 2.14\ \Omega/\text{m}$, yielding $\sim 0.43\text{ V}$ ideal drop across two `10 cm` leads at `1 A`) is strictly for short low-current signal traces after verifying enamel stripping/insulation—**never** use it for main power rails or `8 Ohm` speaker wiring.
   - Measure `3.3V` (or `5V` on AVR) at the board pin under idle and peak Wi-Fi/backlight/audio loads (`< 3.0V` triggers ESP32 brownout resets). Use `3.3V` UART adapters on ESP32/STM32.

---

## 2. Board Variants, Memory SKU vs. Pinouts & USB Ports

1. **Memory SKU != Board Pinout:**
   - Suffixes like `ESP32-S3-WROOM-1-N16R8` specify `16 MB` Flash + `8 MB` Octal PSRAM—they **do not** identify board PCB routing for `TFT_DC`, `I2S_WS`, or `CAM_D0`. Flag reserved chip pins upfront:
     - **ESP32-S3 Octal PSRAM (`R8`):** Avoid `GPIO35–37` (Octal SPI) and `GPIO26–32` (Flash); audit strapping pins `GPIO0`, `GPIO3`, `GPIO45` (`VDD_SPI`), `GPIO46`.
     - **ESP32 (classic):** `GPIO6–11` reserved for Flash; `GPIO34–39` input-only.
     - **STM32:** Check `NRST`, `BOOT0`, `SWDIO`/`SWCLK` (`PA13/PA14`), and Nucleo solder bridges (`SB`); preserve `.ioc` locks.
     - **Arduino UNO / AVR:** `5V` logic levels (`3.3V` peripherals require level shifting unless proven 5V-tolerant).
2. **Native USB vs. External USB-UART Bridge:**
   - Dual-USB ESP32-S3 boards expose **Native USB (`GPIO19/20` = `D-/D+`)** and **UART Bridge (`CH340`/`CP2102` on `UART0`)**.
   - Firmware with `ARDUINO_USB_CDC_ON_BOOT=1` loses serial/USB immediately if LCD SPI or another peripheral reuses `GPIO19/20`. Toggle the board's `DISABLE_LCD` Kconfig option (e.g., `CONFIG_BREAD_COMPACT_WIFI_CAM_DISABLE_LCD=y`) or omit LCD init during Stage 1–2 boot/PSRAM/camera checks, or monitor via separate `UART0`.

---

## 3. SPI, I2C & Peripheral Conflict Isolation (No Cross-Board Extrapolation)

1. **No Cross-Board Extrapolation:** Display/sensor success on **Arduino UNO (`5V`, slow software/hardware SPI)** proves panel life only—it does **not** validate ESP32-S3 wiring, `3.3V` margins, PSRAM/strapping pins, or `40 MHz` hardware SPI.
2. **Binary-Search Isolation (Screen Blank + USB Drops):**
   - Disable LCD init (`DISABLE_LCD`) and flash a `1 Hz` boot + Flash/PSRAM size heartbeat; check `GPIO19/20` (USB), `GPIO35–37` (Octal PSRAM), `GPIO45/46` (strapping), and `3.3V` droop; drop SPI clock (`40 MHz -> 10 MHz -> 4 MHz`).
3. **I2C Quick Check:** Confirm `4.7 kOhm` pull-ups to `3.3V`, run a single-device `i2c_scanner`, and verify `ADDR`.

---

## 4. Display & Camera Bring-Up Checklist

- **SPI TFT / OLED (`ST7789`, `ST7735`, `ILI9341`, `SSD1306`):** Verify `CS` presence (`TFT_HAS_CS`), `VCC` (`3.3V` vs `5V` LDO), `CS`/`RST` timing, `BL` drive, solid color bars (`R/G/B/W/K`) + 4-corner border test (verifying rotation, `RGB`/`BGR`, offset, inversion, reset recovery), and `MALLOC_CAP_DMA` / PSRAM buffers.
- **DVP Camera (`OV2640` / `OV5640`):** Verify `XCLK` (`10–20 MHz`), camera LDOs, SCCB probe ID (`0x30`/`0x3C`) before VSYNC/HREF DMA capture; test `100` `QVGA JPEG` frames (1 framebuffer) tracking decoded count, errors, ms/frame, free heap, and Wi-Fi frame drops on a private network.

---

## 5. I2S Audio & BTL Speaker Bring-Up

1. **Simplex vs. Duplex & Camera Collision:** Keep I²S **simplex** on initial bring-up whenever mic (`16 kHz`) and speaker (`24 kHz`) sample rates differ or enabling full-duplex in template `config.h` switches pins (`GPIO4/5/6/7`) that collide with `OV2640` `SIOD/SIOC/VSYNC/HREF` (full-duplex on one I²S port also requires shared `BCLK`/`WS` compatibility).
2. **`INMP441` MEMS Mic (`3.3V`, Philips I²S):** Tie `L/R` to `GND` (Left) or `VDD` (Right). `24-bit` signed samples inside two `32-bit` slots per frame (`64` bits/frame) at `WS = 16 kHz` require **`BCLK = 64 * 16,000 = 1.024 MHz`**. Verify by comparing `5 s` silence vs. `5 s` speech RMS at fixed distance, zero-sample ratio, clipping, bit alignment, and sign extension before `PCM16` conversion.
3. **`8 Ohm` Speaker + Class-D Amp (`MAX98357A`):** Never drive an `8 Ohm` speaker from a GPIO pin. Connect the speaker strictly across bridge-tied-load **`OUT+` and `OUT-`** (**never** ground `OUT-`). Start with a soft `1 kHz` sine tone, check `SD`/`GAIN` pull-ups per breakout, add `>= 100 uF + 0.1 uF` `5V` decoupling, and **never** extrapolate `8 Ohm` power ratings from `4 Ohm` specs.

---

## 6. Required Bring-Up Report & Secret Redaction

Include: `(1) BOM table with source/certainty tags`, `(2) PCB- & firmware-SHA-pinned GPIO table`, `(3) conflict & safety stop-gate check`, `(4) per-block test matrix`, `(5) secret-redacted log` (redact Wi-Fi passwords, API tokens, device keys, and private audio/video), and `(6) missing-evidence list`.
