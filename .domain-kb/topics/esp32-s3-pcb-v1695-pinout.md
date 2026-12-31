<!-- source_role: PRIMARY_USER_MATERIAL -->
# ESP32-S3-CAM N16R8 (PCB V1695) Hardware & GPIO Map

## Board Identity & Verified Resources

[PRIMARY MATERIAL] (`SRC-01` Section 2 & Step 1; `SRC-03` lines 16–40):
- **Module & PCB:** `ESP32-S3-N16R8`, front silkscreen `ESP32-S3 WROOM`, rear silkscreen `V1695 127294G_Y1127_231016`, camera `TY-OV2640-V1.0` (`HARDWARE_NOT_TESTED`).
- **USB & Power Path:** `WCH CH343P` bridge (`USB-UART`), native `USB-OTG` (`GPIO19/20`), LDO `1117C 33`, `EN/RST` & `BOOT IO0` buttons, onboard `LED IO2` (`GPIO2`), `RGB LED` (`GPIO48`).
- **Measured Step 1 Readings (`01_board_info.ino`, `HARDWARE_VERIFIED`):**
  - `Chip = ESP32-S3, revision = 2, cores = 2`, `SDK = v5.5.5`, `reset reason = 1` (`ESP_RST_POWERON`).
  - `Flash physical = 16777216 bytes (16.00 MiB)` (`QIO 80MHz`).
  - `PSRAM initialized = YES`, `PSRAM detected = 8388608 bytes (8.00 MiB)` (`OPI PSRAM`), `PSRAM heap free = 8384788 bytes`, `Internal 8-bit heap free = 356500 bytes`.

## Reserved & Occupied GPIOs (Do Not Reassign)

[PRIMARY MATERIAL] (`SRC-01` Section 4, Step 1–2; `SRC-02` Section 4.1):
- **OV2640 DVP Camera (14 pins, group `—`):** `GPIO4` (`SIOD`), `GPIO5` (`SIOC`), `GPIO6` (`VSYNC`), `GPIO7` (`HREF`), `GPIO8–12` & `GPIO16–18` (`Y2–Y9`), `GPIO13` (`PCLK`), `GPIO15` (`XCLK`).
- **SPI Flash:** `GPIO26–32`.
- **Octal (`OPI`) PSRAM (group `•`):** `GPIO35`, `GPIO36`, `GPIO37`.
- **Native USB-OTG:** `GPIO19` (`D−`), `GPIO20` (`D+`).
- **UART0 / CH343P Console:** `GPIO43` (`TX`), `GPIO44` (`RX`).
- **Strapping Pins:** `GPIO0` (`BOOT`), `GPIO3`, `GPIO45`, `GPIO46`.
- **MicroSD Slot (group `~`):** `GPIO38`, `GPIO39`, `GPIO40` — left empty in this project so `GPIO38–40` remain available for peripherals.

## Locked PCB V1695 Peripheral Pin Table

[PRIMARY MATERIAL] (`SRC-01` Section 4, Step 2–3; `SRC-04` lines 16–20):
- **ST7789 1.54" SPI (`HARDWARE_VERIFIED`):** `SCL=GPIO21`, `SDA=GPIO47`, `DC=GPIO14`, `RST=GPIO2` (shares onboard `IO2` LED), `CS=GPIO38` (reuses `SD_CMD`; keep MicroSD slot empty).
- **INMP441 I2S0 RX (`DESIGN_ONLY`, Step 4):** `SCK=GPIO41`, `WS=GPIO42`, `SD=GPIO1`, `L/R=GND`, `Vdd=3V3`.
- **MAX98357A I2S1 TX (`DESIGN_ONLY`, Step 5):** `BCLK=GPIO39`, `LRC=GPIO40`, `DIN=GPIO48` (or `GPIO38` if `TFT_CS=GND`).

<!-- conflict_status: VERSION_OR_SCOPE_DIFF -->
## Superseded Pin Proposal in `README.md` (`SRC-02`)

[CONFLICT] (`SRC-02` Section 4.2 vs `SRC-01` Section 4): `README.md` proposed `ST7789 RES=48, CS=GND`, `INMP441 SD=40`, `MAX98357A LRC=38, DIN=1` prior to inspecting PCB `V1695`. That proposal is superseded (`GAP-05`) because PCB `V1695` places `RGB LED` on `GPIO48`, `LED IO2` on `GPIO2`, and `SD` slot on `GPIO38–40`. Missing official PCB `V1695` schematic PDF is tracked in `GAP-02`.
