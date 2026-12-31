# Project Glossary — Xiaozhi AI ESP32-S3-CAM N16R8

- **ESP32-S3-N16R8 (`V1695`)**: Espressif ESP32-S3 module with 16 MiB QIO Flash (`GPIO26–32`) and 8 MiB Octal (`OPI`) PSRAM (`GPIO35–37`) mounted on PCB `ESP32-S3 WROOM` (`V1695 127294G_Y1127_231016`). `[PRIMARY MATERIAL: SRC-01]`
- **CH343P**: Onboard USB-to-UART bridge connected to the `USB-UART` port (`UART0`, `GPIO43/44`), distinct from native `USB-OTG` (`GPIO19/20`). `[PRIMARY MATERIAL: SRC-01]`
- **ST7789 1.54" 240×240 Ver:1.1 (`1.54TFT-SPI-ST7789`)**: IPS TFT SPI display module with onboard LDO `U7`, backlight transistor `U6`, and `470 Ω` (`471`) series resistors on signal lines. `[PRIMARY MATERIAL: SRC-01, SRC-02]`
- **INMP441 (`CU212906`)**: 3.3 V-only MEMS I2S microphone (`Vdd, GND, SD, L/R, WS, SCK`, max `3.6 V`). `[PRIMARY MATERIAL: SRC-01, SRC-02]`
- **MAX98357A**: I2S Class-D mono amplifier required to drive the `8 Ω 2 W` speaker (not yet confirmed/purchased in workspace). `[PRIMARY MATERIAL: SRC-01, SRC-02]`
- **TY-OV2640-V1.0**: DVP camera module occupying 14 GPIOs (`GPIO4–13, 15–18`), not yet hardware-tested. `[PRIMARY MATERIAL: SRC-01]`
- **FSPI / SPI2**: Hardware SPI peripheral used by `02_st7789_test.ino` via GPIO matrix (`SCL=21, SDA=47, DC=14, RST=2, CS=38`) up to `40 MHz`. `[PRIMARY MATERIAL: SRC-01, SRC-04]`
- **INVON (`0x21`)**: ST7789 display inversion command required alongside `SPI_MODE0` and `RGB` color order for accurate colors on this IPS panel. `[PRIMARY MATERIAL: SRC-01, SRC-04]`
- **FQBN**: Fully Qualified Board Name in Arduino CLI / IDE specifying exact Flash mode (`qio`), Flash size (`16M`), PSRAM (`opi`), partition scheme (`app3M_fat9M_16MB`), and USB mode (`hwcdc`, `CDCOnBoot=default`). `[PRIMARY MATERIAL: SRC-01]`
- **BTL (Bridge-Tied Load)**: Differential speaker output stage (e.g., on `MAX98357A`) whose negative terminal must never be shorted to `GND`. `[SUPPLEMENTARY / SAFETY RULE]`
