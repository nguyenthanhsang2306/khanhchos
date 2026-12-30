# Toolchain & Upstream Pin — KhanhChos ESP32-S3-CAM N16R8

## 1. Pinned Upstream (`78/xiaozhi-esp32`)

| Field | Value | Notes |
| :--- | :--- | :--- |
| Repository | `https://github.com/78/xiaozhi-esp32` | Open-source voice/multimodal AI assistant |
| Pinned Commit SHA | `e954b6b32bab1eb660df8a96919494d849d1dcba` | Locked in `hardware/pinmap.json` & `shared/protocol_schema.json` |
| Repository License | `MIT` | See `LICENSE` in upstream checkout |
| Required ESP-IDF | **`>= 6.0.1`** (`release/v6.1` preferred) | **ESP-IDF 5.x is NOT supported** for SHA `e954b6b3` |
| Host Python | `3.12` | Verified local `Python 3.12.2` |

> [!WARNING]
> **Documentation Conflict Notice (`README.md` §5):**
> `README.md` Section 5 mentions `ESP-IDF 5.x` for `78/xiaozhi-esp32`. That note is **outdated** for pinned upstream SHA `e954b6b32bab1eb660df8a96919494d849d1dcba`. Building `xiaozhi-esp32` at this SHA requires **ESP-IDF `>= 6.0.1`** (`release/v6.1` preferred), because upstream relies on ESP-IDF 6.x APIs, `lvgl ~9.5.0`, and `esp_lvgl_port ~2.9.3`.
> Standalone Arduino-ESP32 diagnostic sketches (`tests/arduino/` and `firmware/arduino_diag/`) remain pinned separately on **Arduino-ESP32 `3.3.12` (`SDK v5.5.5`)**.

---

## 2. Upstream Component Dependencies & Licenses (`main/idf_component.yml`)

| Component | Version Constraint | License | Purpose in KhanhChos Build |
| :--- | :--- | :--- | :--- |
| `78/xiaozhi-esp32` | SHA `e954b6b3` | `MIT` | Core assistant state machine, WebSocket/MQTT protocol, UI, audio pipeline |
| `lvgl/lvgl` | `~9.5.0` | `MIT` | LVGL v9 UI rendering on 240×240 ST7789 |
| `espressif/esp_lvgl_port` | `~2.9.3` | `Apache-2.0` | Thread-safe LVGL task, tick, and `esp_lcd` display port |
| `espressif/esp32-camera` | `^2.1.7` | `Custom` (Espressif / Apache-2.0 derived) | OV2640 DVP driver (`CONFIG_KHANHCHOS_ENABLE_CAMERA` only) |
| `espressif/esp_audio_codec` | `~2.5.0` | `Custom` (Espressif Hardware License) | Opus / PCM audio codec pipeline |
| `espressif/esp-sr` | `==2.4.7` | `Custom` (Espressif MIT — Espressif chips only) | Audio Front-End (AFE), WakeNet, and VAD |

---

## 3. Standalone Diagnostics Toolchain (Arduino-ESP32 `3.3.12`)

Verified on real PCB V1695 hardware in Steps 1 and 3 (`NHAT_KY_TIEN_DO.md` §4):

- **Core:** `esp32:esp32` version **`3.3.12`** (underlying ESP-IDF **`SDK v5.5.5`**)
- **CLI Binary:** `C:\Users\Nguyen Thanh Sang\AppData\Local\Programs\Arduino IDE\resources\app\lib\backend\resources\arduino-cli.exe`
- **Verified FQBN (CH343P `USB-UART`, OPI PSRAM, 16 MB QIO Flash):**
  ```text
  esp32:esp32:esp32s3:FlashMode=qio,FlashSize=16M,PSRAM=opi,PartitionScheme=app3M_fat9M_16MB,USBMode=hwcdc,UploadMode=default,CDCOnBoot=default
  ```
- **Critical Board Settings:**
  - `FlashMode=qio`, `FlashSize=16M` (16 MiB Flash is QIO, **never** OPI)
  - `PSRAM=opi` (8 MiB Octal PSRAM reserves `GPIO33-37` / silkscreen `GPIO35-37`)
  - `USBMode=hwcdc`, `CDCOnBoot=default` (Disabled -> keeps serial logs on CH343P `UART0 GPIO43/44` at `115200 baud`, while keeping Native USB `GPIO19/20` untouched and unallocated by peripherals)

---

## 4. Custom Board vs. Upstream `bread-compact-wifi-s3cam`

Do **not** use upstream `bread-compact-wifi-s3cam` directly on PCB V1695:

1. Upstream assigns ST7789 `CLK/MOSI` to `GPIO19/20`, which collides with ESP32-S3 Native USB OTG (`D-/D+`).
2. Upstream assigns `CS` to `GPIO45` (strapping pin `VDD_SPI`) and targets `240x320` instead of our verified `240x240` ST7789 panel.
3. Upstream assumes a speaker amplifier (`MAX98357A`) is always populated. Our PCB V1695 does **not** yet have `MAX98357A` wired (`GAP-03`), and `GPIO48` is shared with the onboard WS2812 RGB LED.

Our overlay board (`khanhchos-s3-cam-n16r8`) resolves all three issues:
- Locks verified PCB V1695 pins (`SCL=21, SDA=47, DC=14, RST=2, CS=38, BL=NC` hardwired `3V3`, `INMP441 SCK=41, WS=42, SD=1`, keeping `GPIO19/20` free).
- Provides `khanhchos-s3-cam-n16r8-no-amp` (default safe build with TX disabled and subtitle/log output via `NoSpeakerRxOnlyCodec`).
- Enforces single GPIO48 ownership: when `CONFIG_KHANHCHOS_ENABLE_SPEAKER_AMP=y`, `BUILTIN_LED_GPIO` is forced to `GPIO_NUM_NC`.
- Gates OV2640 behind `CONFIG_KHANHCHOS_ENABLE_CAMERA` (`PROVISIONAL_UNVERIFIED D0-D7` until `GAP-02` schematic/continuity verification).
- Disables OTA by default (`CONFIG_OTA_URL=""`).

---

## 5. Reproducible Workflow

1. **Validate local firmware definitions & partitions offline:**
   ```powershell
   python firmware\build_firmware.py --check-only
   ```
2. **Compile all standalone Arduino diagnostics (01..02c + 03..06) sequentially:**
   ```powershell
   python firmware\build_firmware.py
   ```
3. **Apply the Xiaozhi custom board overlay to a clean `78/xiaozhi-esp32` checkout at SHA `e954b6b3`:**
   ```powershell
   git clone https://github.com/78/xiaozhi-esp32.git D:\src\xiaozhi-esp32
   git -C D:\src\xiaozhi-esp32 checkout e954b6b32bab1eb660df8a96919494d849d1dcba
   python firmware\xiaozhi-overlay\apply_overlay.py --target D:\src\xiaozhi-esp32 --dry-run
   python firmware\xiaozhi-overlay\apply_overlay.py --target D:\src\xiaozhi-esp32
   python firmware\xiaozhi-overlay\apply_overlay.py --target D:\src\xiaozhi-esp32 --check
   ```
4. **Build Xiaozhi in ESP-IDF >= 6.0.1 (`release/v6.1`):**
   ```powershell
   # Inside activated ESP-IDF >= 6.0.1 PowerShell environment:
   cd D:\src\xiaozhi-esp32
   idf.py set-target esp32s3
   python scripts\build.py --board khanhchos-s3-cam-n16r8
   ```
