# KhanhChos ESP32-S3-CAM N16R8 (`khanhchos-s3-cam-n16r8`)

Custom Xiaozhi AI board definition for **ESP32-S3-CAM N16R8** (`PCB V1695 127294G_Y1127_231016`), pinned against `78/xiaozhi-esp32` SHA `e954b6b32bab1eb660df8a96919494d849d1dcba` (**ESP-IDF `>= 6.0.1`**).

---

## 1. Build Variants (`config.json`)

| Build Name | Speaker Amp (`MAX98357A`) | Onboard RGB LED (`GPIO48`) | OV2640 Camera | Notes |
| :--- | :--- | :--- | :--- | :--- |
| `khanhchos-s3-cam-n16r8-no-amp` | **Disabled** (`NoSpeakerRxOnlyCodec`) | Enabled (`SingleLed(48)`) | Disabled | **Default safe build** while MAX98357A is absent (`GAP-03`); TTS renders as subtitles/logs |
| `khanhchos-s3-cam-n16r8-amp` | **Enabled** (`NoAudioCodecSimplex`) | **Disabled** (`GPIO_NUM_NC`) | Disabled | Enforces single owner on `GPIO48` (`MAX98357A_DIN`) |
| `khanhchos-s3-cam-n16r8-cam-lab` | **Disabled** (`NoSpeakerRxOnlyCodec`) | Enabled (`SingleLed(48)`) | **Enabled** (`Esp32Camera`, `fb_count=1`, PSRAM) | Lab-only build until OV2640 `D0-D7` continuity is verified (`GAP-02`) |

All variants enable:
- 16 MB QIO Flash + 8 MB Octal (OPI) PSRAM + `partitions/v2/16m.csv`
- `CONFIG_LCD_ST7789_240X240=y`
- `CONFIG_LANGUAGE_VI_VN=y`
- `CONFIG_OTA_URL=""` (**OTA disabled by default**; for local demo WebSocket provisioning with `services/demo_server.py`, start the server bound to LAN via `.\run.ps1 demo -BindHost 0.0.0.0 -Port 8765`, and set `CONFIG_OTA_URL="http://<PC_LAN_IP>:8765/api/ota"` in `sdkconfig` or provision via Wi-Fi portal so `/api/ota` returns `websocket.url = "ws://<PC_LAN_IP>:8765/xiaozhi/v1/"`)

---

## 2. PCB V1695 Locked GPIO Pin Table (`pcb_v1695_locked`)

| Subsystem | Signal | GPIO | Bus / Rate | Status & Ownership Notes |
| :--- | :--- | :--- | :--- | :--- |
| **ST7789 1.54" LCD** | `SCL` | `GPIO21` | `SPI2_HOST` @ `40 MHz` | `HARDWARE_VERIFIED` (Step 3 PASS) |
| | `SDA` | `GPIO47` | `SPI2_HOST` MOSI | `HARDWARE_VERIFIED` (Step 3 PASS) |
| | `DC` | `GPIO14` | Output | `HARDWARE_VERIFIED` (Step 3 PASS) |
| | `RST` | `GPIO2` | Output | Shares onboard `IO2` LED; `HARDWARE_VERIFIED` |
| | `CS` | `GPIO38` | Output | Reuses `SD_CMD` — **MicroSD slot MUST stay empty** |
| | `VCC` / `BL` | `5V` / `3V3` | Power | `VCC->5V` via panel U7 LDO; `BL->3V3` hardwired (`GPIO_NUM_NC`) |
| **INMP441 Mic** | `SCK` | `GPIO41` | `I2S0` RX BCLK (`16 kHz`) | `DESIGN_ONLY`; 32-bit mono Left slot |
| | `WS` | `GPIO42` | `I2S0` RX LRCLK (`16 kHz`) | `DESIGN_ONLY` |
| | `SD` | `GPIO1` | `I2S0` RX DIN | `DESIGN_ONLY` |
| | `L/R` / `VDD` | `GND` / `3V3` | Power | **STRICTLY 3.3V** (never 5V) |
| **MAX98357A Amp** | `BCLK` | `GPIO39` | `I2S1` TX (`24 kHz`) | Gated by `CONFIG_KHANHCHOS_ENABLE_SPEAKER_AMP`; MicroSD slot empty |
| | `LRC` | `GPIO40` | `I2S1` TX (`24 kHz`) | Gated by `CONFIG_KHANHCHOS_ENABLE_SPEAKER_AMP`; MicroSD slot empty |
| | `DIN` | `GPIO48` | `I2S1` TX (`24 kHz`) | **Exclusive owner of GPIO48** (`BUILTIN_LED_GPIO=GPIO_NUM_NC` when enabled) |
| **OV2640 Camera** | `SIOD / SIOC` | `GPIO4 / 5` | SCCB | Gated by `CONFIG_KHANHCHOS_ENABLE_CAMERA` |
| | `VSYNC / HREF` | `GPIO6 / 7` | DVP | `BOARD_SILKSCREEN` |
| | `PCLK / XCLK` | `GPIO13 / 15` | DVP (`20 MHz`) | `BOARD_SILKSCREEN` |
| | `D0..D7` | `11,9,8,10,12,18,17,16` | DVP 8-bit | **PROVISIONAL_UNVERIFIED** (`GAP-02`, verify before production) |
| **Board / Reserved** | `BOOT` | `GPIO0` | Input | Short press: toggle chat / Wi-Fi config; long press: reset Wi-Fi |
| | `USB-OTG` | `GPIO19, GPIO20` | Native USB | **Reserved & untouched** |
| | `UART0` | `GPIO43, GPIO44` | CH343P console | `115200 baud` |
| | `Flash / PSRAM` | `GPIO26..37` | SPI / OPI | **Reserved & untouched** |

---

## 3. Mandatory Safety Warnings

1. **USB-Only Power Hold (`GAP-01`):** Run exclusively from USB `5V` during Steps 1–8. Do **not** wire 16340 Li-ion/CR123A cells or the `5V 2A` boost/charger board until cell chemistry, BMS, and `R_PROG` limits are verified.
2. **No Direct Speaker on GPIO:** Never connect the `8 Ω 2 W` speaker directly to any ESP32-S3 GPIO. Always use `MAX98357A` across `OUT+` / `OUT-` with `22–24 AWG` wire (never `0.1 mm` enameled signal wire for power or speaker leads).
3. **MicroSD Slot Must Stay Empty:** `GPIO38` (`TFT_CS`), `GPIO39` (`MAX98357A_BCLK`), and `GPIO40` (`MAX98357A_LRC`) share the onboard MicroSD card slot pads.
4. **GPIO48 Single-Owner Rule:** Never enable both `SingleLed(GPIO48)` and `MAX98357A(GPIO48)` simultaneously (`static_assert` enforced at compile time).
5. **INMP441 Voltage Limit:** Connect `INMP441 VDD` strictly to `3.3V` (`<= 3.6V`), never `5V`.
6. **ST7789 Backlight Pin:** Wire LCD `BL` to `3.3V` — do **not** confuse `3V3` with the adjacent `EN` pin on PCB V1695.
