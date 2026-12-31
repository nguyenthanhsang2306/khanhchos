---
name: embedded-bringup
description: >-
  Guide initial hardware bring-up and peripheral diagnostics across Arduino/AVR,
  ESP32/S3/C3, and STM32 boards covering power rails, battery safety, SPI/I2C/I2S
  buses, displays, cameras, and audio. Use when wiring or debugging bare boards,
  diagnosing USB vs UART issues, isolating SPI/PSRAM pin conflicts, or stepping
  through staged hardware checks. Do NOT use for RL policy training, domain
  randomization, FPGA SystemVerilog RTL, or cloud machine learning.
---

# Embedded Hardware Bring-Up & Peripheral Diagnostics

Verify board power safety, pin identity, and peripheral subsystems systematically on Arduino, ESP32, and STM32 before integrating full applications. Match the user's prompt language in responses; retain canonical English technical terms in parentheses when replying in non-English.

## 4-Tier Hardware Evidence Provenance

Rank and tag hardware claims strictly rather than treating shop listings or memory SKUs as schematics:

| Tier | Source | Allowed Use |
| :---: | :--- | :--- |
| **1** | **`[Measured-Log]`** (Multimeter, Logic Analyzer, Serial Boot Log) | Confirm actual rail voltages, bus traffic, and working blocks. |
| **2** | **`[Datasheet / RM]`** (MCU Datasheet, Reference Manual, Driver IC PDF) | Confirm electrical limits, reserved Flash/PSRAM/strapping pins, and charge equations. |
| **3** | **`[Board-Schematic / PCB]`** (Exact revision schematic or PCB silkscreen) | Confirm board-specific GPIO routing, pull-ups, and USB bridge wiring. |
| **4** | **`[Shop-Listing — Unverified]`** (E-commerce bullet points) | **Hypotheses only**—confirm physically or with schematic before energizing power or locking pinouts. |

## Electrical & Battery Safety Hard-Stop (Zero Trial-and-Error)

> [!CAUTION]
> **Pause BEFORE first power-on and refuse battery wiring, `1S`/`2S` assembly, or charging** whenever any of these are missing or fail:
> 1. **Cell Identity & Chemistry:** Confirm part number, chemistry, nominal/charge voltage, C-rate, and BMS. Conflicting shop labels (e.g., `"16340 CR123A"`) are unsafe: primary lithium `CR123A` (`3.0 V`) **must NEVER be charged**, `< 0.1 V` (`0.05 V`) voltage delta does **not** verify safe cell pairing, and never solder directly onto bare lithium cells. Default early bring-up to proper USB power.
> 2. **Charger IC & Power Path:** Verify `R_PROG` / charge limits from the actual IC datasheet (**never** infer battery charge current from a `5V` boost output label), polarity, post-solder rail-to-GND short check, and that dual `5V` supplies (USB + boost) cannot back-feed without a verified power-mux.
> 3. **Wire Gauge Limits:** Thin `0.1 mm` magnet wire ($\approx 2.14\ \Omega/\text{m}$, $\sim 0.43\text{ V}$ drop across $2 \times 10\text{ cm}$ at `1 A`) is strictly for short insulated signal traces—never main power rails or `8 Ohm` speaker leads.

## 5-Stage Bring-Up Progression

Advance strictly one stage at a time and separate `code-read`, `built`, `flashed`, and `hardware-measured` status:
1. **Compile:** Verify target board FQBN/SDK target (`esp32s3` vs `uno` vs `stm32`) and partition/PSRAM flags.
2. **Flash & Boot Banner:** Verify **Native USB (`GPIO19/20` on S3)** vs **External USB-UART bridge (`CH340`/`CP2102` on `UART0`)** and record clean boot logs.
3. **Power Rails:** Measure `5V` and `3.3V` under idle and peak TX/display/speaker load.
4. **Per-Block Isolation:** Test **one peripheral at a time** with **no cross-board extrapolation** (Arduino UNO `5V` slow-SPI pass != ESP32-S3 `3.3V` `40 MHz` pass).
5. **Integrated Concurrency:** Re-enable peripherals incrementally to expose bus sharing, DMA, brownout, or pin conflicts.

## Pinout, I²S, Speaker & Conflict Isolation Rules

- **SKU != Pinout:** `N16R8` only flags Octal Flash/PSRAM `GPIO35–37`, Flash `GPIO26–32`, and strapping `GPIO0,3,45,46`—board PCB schematics determine external GPIO routing.
- **Native USB + LCD Conflict:** LCD SPI on `GPIO19/20` drops Native USB console on init—enable `DISABLE_LCD` Kconfig (or skip LCD init) to verify boot/PSRAM/camera first, or read `UART0`.
- **I²S Framing & Duplex Collisions:** Keep I²S **simplex** first when mic (`16 kHz`) and amp (`24 kHz`) rates differ or duplex macros (`GPIO4–7`) collide with `OV2640` `SIOD/SIOC/VSYNC/HREF`. `INMP441` outputs `24-bit` signed samples inside two `32-bit` slots (`BCLK = 64 * 16,000 = 1.024 MHz`).
- **Speaker BTL Wiring:** Never drive an `8 Ohm` speaker from a GPIO; use an I²S Class-D amp (`MAX98357A`) across `OUT+` and `OUT-` (**never** tie `OUT-` to `GND`).

## Required Bring-Up Deliverables & Redaction

Deliver `(1) BOM source/certainty table`, `(2) PCB- & firmware-SHA-pinned GPIO table`, `(3) conflict & stop-gate check`, `(4) per-block test matrix`, `(5) secret-redacted log` (strip Wi-Fi passwords, tokens, device keys, private audio/video), and `(6) missing-evidence summary`. See [hardware-bringup-checklists.md](./references/hardware-bringup-checklists.md) for bench checklists.
