# Bảng Đấu Nối Chuẩn PCB V1695 (`pcb_v1695_locked`) — KhanhChos Xiaozhi ESP32-S3

> [!WARNING]
> **TRẠNG THÁI XÁC MINH: `PARTIAL_VERIFIED_ST7789_ONLY`**
> - `can_export_formal_solder_diagram`: **`False`**
> - `can_emit_peripheral_flash_cmd`: **`False`**
> - `can_compile_lab_unverified_targets`: **`True`**
> - Chỉ **Bo ESP32-S3 (Bước 1)** và **Màn hình ST7789 (Bước 3)** đã đo PASS trên phần cứng thật. Micro `INMP441` (Bước 4), ampli `MAX98357A` (Bước 5 — chưa mua `GAP-03`), và thứ tự `OV2640 D0–D7` (`GAP-02`) **chưa xác minh phần cứng**. Pin `16340` và mạch `5V 2A` bị **KHÓA AN TOÀN (`GAP-01`)**: chỉ cấp nguồn qua cổng **USB-UART (`CH343P`)**.

## 1. Thông tin bo mạch & baseline nguồn

- **SKU / PCB:** `ESP32-S3-CAM-N16R8` · `ESP32-S3 WROOM / V1695 127294G_Y1127_231016`
- **Cầu USB–UART:** `WCH CH343P` (`GPIO43/44`) · **Native USB-OTG:** `GPIO19/20`
- **Camera gắn sẵn:** `TY-OV2640-V1.0`
- **LCD đã PASS:** `1.54TFT-SPI-ST7789 Ver:1.1 (240x240, U7 LDO, U6 BL transistor, 470R series)`
- **Xiaozhi Upstream SHA:** `e954b6b32bab1eb660df8a96919494d849d1dcba`

## 2. Bảng đấu nối chân chi tiết (`pcb_v1695_locked`)

| Net | Subsystem | Owner | ESP32-S3 GPIO / Rail | Chiều | Điện áp | Verification Tier | Nguồn chứng cứ | Ghi chú & Chân dùng chung |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `ST7789_SCL` | `display` | `st7789` | `GPIO21` | `output` | `3.3V` | `HARDWARE_VERIFIED` | `NHAT_KY_TIEN_DO.md#Step3 + 02_st7789_test.ino` | SPI2 FSPI SCLK, verified up to 40 MHz *(shared: —)* |
| `ST7789_SDA` | `display` | `st7789` | `GPIO47` | `output` | `3.3V` | `HARDWARE_VERIFIED` | `NHAT_KY_TIEN_DO.md#Step3 + 02_st7789_test.ino` | SPI2 FSPI MOSI *(shared: —)* |
| `ST7789_DC` | `display` | `st7789` | `GPIO14` | `output` | `3.3V` | `HARDWARE_VERIFIED` | `NHAT_KY_TIEN_DO.md#Step3 + 02_st7789_test.ino` | Data/Command *(shared: —)* |
| `ST7789_RST` | `display` | `st7789` | `GPIO2` | `output` | `3.3V` | `HARDWARE_VERIFIED` | `NHAT_KY_TIEN_DO.md#Step3 + 02_st7789_test.ino` | Hardware Reset; shares onboard IO2 LED *(shared: onboard_led_io2)* |
| `ST7789_CS` | `display` | `st7789` | `GPIO38` | `output` | `3.3V` | `HARDWARE_VERIFIED` | `NHAT_KY_TIEN_DO.md#Step3 + 02_st7789_test.ino` | Reuses SD_CMD; MicroSD slot MUST stay empty *(shared: microsd_cmd_unused)* |
| `ST7789_VCC` | `power` | `st7789` | `5V_USB` | `power` | `5.0V` | `HARDWARE_VERIFIED` | `NHAT_KY_TIEN_DO.md#Step3` | Fed via onboard U7 W206-3.3 LDO; 02_st7789_test.ino serial prints static 'VCC=3V3' *(shared: —)* |
| `ST7789_BL` | `power` | `st7789` | `3V3_LDO` | `power` | `3.3V` | `HARDWARE_VERIFIED` | `NHAT_KY_TIEN_DO.md#Step3` | Hardwired to 3V3 (do not confuse with adjacent EN pin) *(shared: —)* |
| `INMP441_SCK` | `mic` | `inmp441` | `GPIO41` | `clock` | `3.3V` | `DESIGN_ONLY` | `NHAT_KY_TIEN_DO.md#Step2` | I2S0 Simplex RX BCLK (1.024 MHz @ 16 kHz 2x32-bit slots) *(shared: —)* |
| `INMP441_WS` | `mic` | `inmp441` | `GPIO42` | `output` | `3.3V` | `DESIGN_ONLY` | `NHAT_KY_TIEN_DO.md#Step2` | I2S0 Simplex RX LRCLK (16 kHz) *(shared: —)* |
| `INMP441_SD` | `mic` | `inmp441` | `GPIO1` | `input` | `3.3V` | `DESIGN_ONLY` | `NHAT_KY_TIEN_DO.md#Step2` | I2S0 Simplex RX DIN *(shared: —)* |
| `INMP441_LR` | `mic` | `inmp441` | `GND` | `power` | `0V` | `DESIGN_ONLY` | `NHAT_KY_TIEN_DO.md#Step2` | Tied to GND (Left channel) *(shared: —)* |
| `INMP441_VDD` | `power` | `inmp441` | `3V3_LDO` | `power` | `3.3V` | `DESIGN_ONLY` | `INMP441 Datasheet + NHAT_KY_TIEN_DO.md#1.2` | STRICTLY 3.3V (max 3.6V). NEVER connect to 5V *(shared: —)* |
| `MAX98357A_BCLK` | `amp` | `max98357a` | `GPIO39` | `clock` | `3.3V` | `DESIGN_ONLY` | `NHAT_KY_TIEN_DO.md#Step2` | I2S1 Simplex TX BCLK; MicroSD slot MUST stay empty *(shared: microsd_clk_unused)* |
| `MAX98357A_LRC` | `amp` | `max98357a` | `GPIO40` | `output` | `3.3V` | `DESIGN_ONLY` | `NHAT_KY_TIEN_DO.md#Step2` | I2S1 Simplex TX LRCLK; MicroSD slot MUST stay empty *(shared: microsd_d0_unused)* |
| `MAX98357A_DIN` | `amp` | `max98357a` | `GPIO48` | `output` | `3.3V` | `DESIGN_ONLY` | `NHAT_KY_TIEN_DO.md#Step2` | Shares GPIO48 with onboard RGB LED; BUILTIN_LED_GPIO MUST be GPIO_NUM_NC when speaker amp enabled (alt: GPIO38 if TFT_CS=GND) *(shared: onboard_rgb_led_disabled)* |
| `MAX98357A_VIN` | `power` | `max98357a` | `5V_USB` | `power` | `5.0V` | `DESIGN_ONLY` | `NHAT_KY_TIEN_DO.md#Step2 + README.md#4.2` | Module NOT yet purchased (GAP-03); 8 Ohm 2 W speaker across OUT+/OUT- only *(shared: —)* |
| `CAM_SIOD` | `camera` | `ov2640` | `GPIO4` | `bidir` | `3.3V` | `BOARD_SILKSCREEN` | `NHAT_KY_TIEN_DO.md#Step1` | OV2640 SCCB SDA (group 4-13,15-18; schematic PDF pending GAP-02) *(shared: —)* |
| `CAM_SIOC` | `camera` | `ov2640` | `GPIO5` | `output` | `3.3V` | `BOARD_SILKSCREEN` | `NHAT_KY_TIEN_DO.md#Step1` | OV2640 SCCB SCL *(shared: —)* |
| `CAM_VSYNC` | `camera` | `ov2640` | `GPIO6` | `input` | `3.3V` | `BOARD_SILKSCREEN` | `NHAT_KY_TIEN_DO.md#Step1` | OV2640 VSYNC *(shared: —)* |
| `CAM_HREF` | `camera` | `ov2640` | `GPIO7` | `input` | `3.3V` | `BOARD_SILKSCREEN` | `NHAT_KY_TIEN_DO.md#Step1` | OV2640 HREF *(shared: —)* |
| `CAM_PCLK` | `camera` | `ov2640` | `GPIO13` | `input` | `3.3V` | `BOARD_SILKSCREEN` | `NHAT_KY_TIEN_DO.md#Step1` | OV2640 PCLK *(shared: —)* |
| `CAM_XCLK` | `camera` | `ov2640` | `GPIO15` | `clock` | `3.3V` | `BOARD_SILKSCREEN` | `NHAT_KY_TIEN_DO.md#Step1` | OV2640 XCLK 20 MHz *(shared: —)* |
| `CAM_D0` | `camera` | `ov2640` | `GPIO11` | `input` | `3.3V` | `PROVISIONAL_UNVERIFIED` | `ESP32S3-EYE convention (unverified D0-D7 order, GAP-02)` | Verify D0-D7 permutation against PCB V1695 schematic/continuity before camera test *(shared: —)* |
| `CAM_D1` | `camera` | `ov2640` | `GPIO9` | `input` | `3.3V` | `PROVISIONAL_UNVERIFIED` | `ESP32S3-EYE convention (GAP-02)` | Unverified D0-D7 permutation *(shared: —)* |
| `CAM_D2` | `camera` | `ov2640` | `GPIO8` | `input` | `3.3V` | `PROVISIONAL_UNVERIFIED` | `ESP32S3-EYE convention (GAP-02)` | Unverified D0-D7 permutation *(shared: —)* |
| `CAM_D3` | `camera` | `ov2640` | `GPIO10` | `input` | `3.3V` | `PROVISIONAL_UNVERIFIED` | `ESP32S3-EYE convention (GAP-02)` | Unverified D0-D7 permutation *(shared: —)* |
| `CAM_D4` | `camera` | `ov2640` | `GPIO12` | `input` | `3.3V` | `PROVISIONAL_UNVERIFIED` | `ESP32S3-EYE convention (GAP-02)` | Unverified D0-D7 permutation *(shared: —)* |
| `CAM_D5` | `camera` | `ov2640` | `GPIO18` | `input` | `3.3V` | `PROVISIONAL_UNVERIFIED` | `ESP32S3-EYE convention (GAP-02)` | Unverified D0-D7 permutation *(shared: —)* |
| `CAM_D6` | `camera` | `ov2640` | `GPIO17` | `input` | `3.3V` | `PROVISIONAL_UNVERIFIED` | `ESP32S3-EYE convention (GAP-02)` | Unverified D0-D7 permutation *(shared: —)* |
| `CAM_D7` | `camera` | `ov2640` | `GPIO16` | `input` | `3.3V` | `PROVISIONAL_UNVERIFIED` | `ESP32S3-EYE convention (GAP-02)` | Unverified D0-D7 permutation *(shared: —)* |
| `BOOT_BUTTON` | `board_controls` | `board` | `GPIO0` | `input` | `3.3V` | `BOARD_SILKSCREEN` | `NHAT_KY_TIEN_DO.md#Step1` | Onboard IO0 BOOT button *(shared: strapping_boot)* |

## 3. Các chân bị chiếm / bảo vệ trên ESP32-S3 N16R8 & PCB V1695

| Nhóm | GPIO | Trạng thái | Lý do / Ràng buộc |
| :--- | :--- | :--- | :--- |
| **Flash SPI (QIO 16 MB)** | `[26, 27, 28, 29, 30, 31, 32]` | CẤM DÙNG | Bus Flash nội bộ, không đưa ra header (`FLASH_SPI_RESERVED`). |
| **Octal PSRAM (OPI 8 MB)** | `[33, 34, 35, 36, 37]` (in mặt sau: `[35, 36, 37]`) | CẤM DÙNG | Bus PSRAM Octal; chạm vào gây crash ngay khi bật OPI PSRAM. |
| **Native USB-OTG** | `[19, 20]` | GIỮ NGUYÊN | `D-/D+` của cổng `USB-OTG`; không dùng cho LCD SPI như bản mẫu upstream. |
| **UART0 (`CH343P`)** | `[43, 44]` | GIỮ NGUYÊN | Cổng nạp & Serial Monitor `115200 baud` qua `USB-UART`. |
| **Strapping Pins** | `[0, 3, 45, 46]` | HẠN CHẾ / CẢNH BÁO | `GPIO0` là nút `BOOT`; không kéo/lái output làm sai mức khởi động hoặc `VDD_SPI` (`GPIO45`). |
| **Khe MicroSD (`~`)** | `[38, 39, 40]` | **ĐỂ TRỐNG KHE THẺ** | Nhường `GPIO38` (`ST7789_CS`), `GPIO39` (`MAX98357A_BCLK`), `GPIO40` (`MAX98357A_LRC`). |
| **LED `IO2`** | `GPIO2` | Dùng chung có kiểm soát | `ST7789_RST` dùng `GPIO2`; LED `IO2` nháy khi reset LCD (đã PASS Bước 3). |
| **Onboard RGB LED** | `GPIO48` | Tắt khi gắn ampli | `MAX98357A_DIN` dự kiến dùng `GPIO48` → bắt buộc `#undef BUILTIN_LED_GPIO` (`-1`). |

## 4. Ghi chú xung đột với `README.md §4.2` (`GAP-05`) & Log `02_st7789_test.ino`

1. **Xung đột `README.md §4.2` (đã bị thay thế bởi `pcb_v1695_locked`):**

| Net | `README.md §4.2` (Cũ — Không dùng) | `pcb_v1695_locked` (Đang khóa) | Nguyên nhân thay đổi trên PCB V1695 |
| :--- | :--- | :--- | :--- |
| `ST7789_RST` | `GPIO48` | `GPIO2` | GPIO48 là RGB LED trên PCB V1695; chuyển RST sang GPIO2 (LED IO2) — đã PASS Bước 3. |
| `ST7789_CS` | `GND` | `GPIO38` | Gán cứng GPIO38 (SD_CMD, giữ khe SD trống) thay vì nối GND để chủ động SPI CS. |
| `ST7789_VCC` | `3V3 (ghi chú §4.2)` | `5V_USB` | Đấu thực tế `VCC -> 5V` (qua U7 W206-3.3) và `BL -> 3V3` vì V1695 chỉ có 1 chân `3V3`. |
| `INMP441_SD` | `GPIO40` | `GPIO1` | Chuyển từ GPIO40 sang GPIO1 để nhường GPIO39/40 làm BCLK/LRC liên tiếp cho MAX98357A. |
| `MAX98357A_LRC` | `GPIO38` | `GPIO40` | Chuyển từ GPIO38 sang GPIO40 (khi khe SD trống). |
| `MAX98357A_DIN` | `GPIO1` | `GPIO48` | Chuyển từ GPIO1 sang GPIO48 (tắt `BUILTIN_LED_GPIO`), hoặc dùng GPIO38 nếu kéo `TFT_CS=GND`. |

2. **Ghi chú chuỗi log tĩnh trong `tests/arduino/02_st7789_test/02_st7789_test.ino`:**
   - Hàm `printStatus()` (dòng 274) in chuỗi cố định `"(BL=3V3, VCC=3V3)"`, và comment dòng 15 ghi `VCC->3V3`.
   - Đấu nối thực tế đã đo PASS trong `NHAT_KY_TIEN_DO.md` (Bước 3) và `02b`/`02c` là **`VCC -> 5V` (qua LDO `U7 W206-3.3` trên bo màn) và `BL -> 3V3`** (mức logic SPI vẫn là `3.3 V`).

## 5. Cảnh báo kiểm tra & Cổng chứng cứ (`pin_validator.py`)

### Check-Required Warnings
- **`[ONBOARD_IO2_LED_SHARED]`** ST7789_RST shares GPIO2 with onboard LED IO2 (allowed; LED blinks during reset pulses).
- **`[MICROSD_SLOT_MUST_STAY_EMPTY]`** ST7789_CS reuses MicroSD pin GPIO38; MicroSD slot MUST remain physically empty.
- **`[MICROSD_SLOT_MUST_STAY_EMPTY]`** MAX98357A_BCLK reuses MicroSD pin GPIO39; MicroSD slot MUST remain physically empty.
- **`[MICROSD_SLOT_MUST_STAY_EMPTY]`** MAX98357A_LRC reuses MicroSD pin GPIO40; MicroSD slot MUST remain physically empty.
- **`[STRAPPING_PIN_WARNING]`** BOOT_BUTTON uses ESP32-S3 strapping pin GPIO0; ensure external circuit never alters boot strap levels at reset.
- **`[ONBOARD_RGB_LED_SHARED]`** GPIO48 (MAX98357A_DIN) shares onboard RGB LED; firmware MUST undef/disable BUILTIN_LED_GPIO.
- **`[POWER_RAIL_HEADROOM_TIGHT]`** Power rail 5V_USB peak 406.4 mA uses 81.3% of 500 mA budget; verify 5V drop under load.
- **`[POWER_RAIL_USB2_PEAK_EXCEEDED]`** Concurrent Wi-Fi TX + Camera + MAX98357A peak (806.4 mA @ 5V) exceeds 500 mA USB host port limit (CH343P is USB 2.0 Full-Speed; PC USB 3.0 still enforces 500 mA USB 2.0 unit budget); use an externally powered 5V >= 1.5-2A USB hub/supply when running all blocks together.
- **`[OV2640_D0_D7_UNVERIFIED]`** OV2640 D0-D7 mapping uses ESP32S3-EYE convention (PROVISIONAL_UNVERIFIED, GAP-02); verify continuity against PCB V1695 before camera bring-up.

### Evidence Gates (Đang chặn xuất sơ đồ hàn chính thức & flash ngoại vi chưa kiểm thử)
- **`[UNVERIFIED_INMP441_DESIGN_ONLY]`**: inmp441 (mic) has 4 net(s) at tier 'DESIGN_ONLY' instead of 'HARDWARE_VERIFIED'.
- **`[UNVERIFIED_INMP441_DESIGN_ONLY]`**: inmp441 (power) has 1 net(s) at tier 'DESIGN_ONLY' instead of 'HARDWARE_VERIFIED'.
- **`[UNVERIFIED_MAX98357A_DESIGN_ONLY]`** (`GAP-03`): max98357a (amp) has 3 net(s) at tier 'DESIGN_ONLY' instead of 'HARDWARE_VERIFIED'.
- **`[UNVERIFIED_MAX98357A_DESIGN_ONLY]`** (`GAP-03`): max98357a (power) has 1 net(s) at tier 'DESIGN_ONLY' instead of 'HARDWARE_VERIFIED'.
- **`[UNVERIFIED_OV2640_BOARD_SILKSCREEN]`** (`GAP-02`): ov2640 (camera) has 6 net(s) at tier 'BOARD_SILKSCREEN' instead of 'HARDWARE_VERIFIED'.
- **`[UNVERIFIED_OV2640_PROVISIONAL_UNVERIFIED]`** (`GAP-02`): ov2640 (camera) has 8 net(s) at tier 'PROVISIONAL_UNVERIFIED' instead of 'HARDWARE_VERIFIED'.
- **`[FORMAL_SOLDER_EXPORT_LOCKED]`** (`GAP-01/GAP-02/GAP-03`): ST7789 & Bare Board PASS; INMP441, MAX98357A (missing module), and OV2640 D0-D7 schematic order still pending verification; 16340 battery under safety hold (GAP-01).
