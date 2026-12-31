<!-- source_role: PRIMARY_USER_MATERIAL -->
<!-- conflict_status: SAFETY_OVERRIDE_REQUIRED -->
# Electrical & Battery Safety Hard-Stops

## Active Safety Hold: USB-Only Power (`GAP-01`)

> **[SAFETY WARNING]** `[PRIMARY MATERIAL]` (`SRC-01` Section 1.2 & Section 2 #6):
> Use **USB power only** (`USB-UART CH343P`) for Steps 1–8. **Do NOT use** the `2× 16340` cells or the `5 V 2 A` Type-C charge/discharge module until `GAP-01` is resolved with verified cell chemistry, BMS protection, charger IC `R_PROG` limit, and USB/boost back-feed isolation.

### Conflict Override Against `README.md` (`SRC-02`)
- `[CONFLICT]` (`SRC-02` Section 3 vs `SRC-01` Section 1.2): `README.md` Section 3 states two `16340 CR123A 3.7 V 1300 mAh` cells can be wired in parallel (`1S`) after checking a `< 0.1 V` delta.
- `SRC-01` enforces `SAFETY_OVERRIDE_REQUIRED` over that guidance: a `< 0.1 V` multimeter check alone does not verify cell chemistry (risk of mislabeled 3.0 V primary CR123A cells), internal resistance matching, BMS cutoffs, or `R_PROG` charge current.

## Mandatory Peripheral & Wiring Protections

[PRIMARY MATERIAL] (`SRC-01` Section 1.2 & Section 2; `SRC-02` Section 2.1 & Section 3):
1. **Speaker `8 Ω 2 W`:** NEVER connect directly to ESP32-S3 GPIOs (GPIO drive is ~`20–40 mA` at `3.3 V`). Must go through an I2S amplifier (`MAX98357A`); never ground a `MAX98357A` BTL output.
2. **INMP441 Supply:** Strictly `3.3 V` (`max 3.6 V`). Never apply `5 V` to `Vdd`.
3. **Wire Gauge:** `0.1 mm` enameled copper wire is restricted to short signal repairs only; use `22–24 AWG` for power rails (`5V`, `GND`, battery) and speaker leads.
4. **ST7789 Power & Backlight:** `1.54TFT-SPI-ST7789 Ver:1.1` includes LDO `U7` and series `470 Ω` signal resistors. Wire `VCC -> 5V` (via `U7`), `BL -> 3V3`, keep all SPI lines at `3.3 V`, verify no `GND–VCC` solder short before energizing, and avoid the adjacent `EN` pin right below `3V3` on `V1695`.
5. **USB Flashing Back-Feed Guard:** Whenever USB is connected for flashing/serial debug, physically isolate any external `5 V` rail so two `5 V` sources never back-feed each other.
6. **Hardware Mutation Gate:** Never flash, erase flash, write fuses (`espefuse`), or alter partition tables without explicit user approval for the exact verified board and command.
