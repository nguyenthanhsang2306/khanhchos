# Đối Chiếu Baseline Các Sketch Arduino & Tài Liệu Gốc (`01..02c`, `README.md`, `NHAT_KY_TIEN_DO.md`)

Tài liệu này đối chiếu chính xác mã nguồn hiện có trong `tests/arduino/` với `README.md`, `NHAT_KY_TIEN_DO.md`, `hardware/pinmap.json` và `shared/protocol_schema.json` theo nguyên tắc không ngoại suy.

---

## 1. Bảng xác thực tệp, SHA256 & Trạng thái 3 mức thật

| Tệp | Kích thước (`bytes`) | SHA256 (quan sát trực tiếp) | Có file | Biên dịch được | Đã chạy phần cứng |
| :--- | :---: | :--- | :-: | :-: | :--- |
| `tests/arduino/01_board_info/01_board_info.ino` | `1,859` | `06c58918b3e97f7e8c71c4fa4b4cdce5f252a2563bb10482d45f6d59e18292df` | ✅ Có | ✅ Đã compile (`arduino-cli` / IDE 2.3.7) | ✅ **PASS (Bước 1)** — xác nhận `ESP32-S3 rev 2`, `16.00 MiB Flash`, `8.00 MiB OPI PSRAM`, `SDK v5.5.5`, `rst=1`. |
| `tests/arduino/02_st7789_test/02_st7789_test.ino` | `11,947` | `15b5c047cd5637cf1257965d5c794122c6b30451c3da2a1f8c131eb95eed861e` | ✅ Có | ✅ Đã compile (`exit 0`, `314,548 B` flash / `23,208 B` RAM) | ✅ **PASS (Bước 3)** — `10 MHz` (`96 ms`), `20 MHz`, `40 MHz` (`27 ms` ~37 FPS), `rst=1`, `0` xung đột PSRAM. |
| `tests/arduino/02b_st7789_faces/02b_st7789_faces.ino` | `50,444` | `cf70c50630579ab8e4362494642546f77078471df8349f4022bccc4373f85c69` | ✅ Có | ✅ Bản v2 SDF đã compile `exit 0` (`NHAT_KY_TIEN_DO.md`) | ⚠️ **Bản v1 PASS** (`8` biểu cảm, `273.3 s`, `10/20/40 MHz = 97/51/28 ms`); **Bản v2 SDF** (`9` biểu cảm trong repo) đang chờ nạp/đo. |
| `tests/arduino/02c_teddyy_meme/02c_teddyy_meme.ino` | `20,727` | `bdeca72b6eeabc70aecceccd67298e22aa2af2449e1c741430d0575171953f44` | ✅ Có | ⬜ Chưa có log compile trong nhật ký | ⬜ Chưa có log nạp/đo phần cứng trong `NHAT_KY_TIEN_DO.md`. |
| `tests/arduino/02c_teddyy_meme/meme_assets.h` | `1,526,728` | `f09a10567e152ac38f435a31cc9154a0b33d7325234adddd03be484c5760fdc4` | ✅ Có | *(Header đi kèm `02c`)* | ⬜ Chưa có log nạp/đo phần cứng. |
| `README.md` | `8,910` | `809bc0b7337d6aca807455642a0ec9ac3c0d2a126fbd3404da1f3ff3cfc70ae2` | ✅ Có | — | *(Đề xuất cũ §3, §4.2, §5 đã bị `NHAT_KY_TIEN_DO.md` ghi đè).* |
| `NHAT_KY_TIEN_DO.md` | `14,364` | `014a7d1b12949a812a3659921276573f8c6265a64ba546e0bdf16d6273072e20` | ✅ Có | — | *(Nguồn chuẩn cho Bước 1–3 & bảng GPIO PCB V1695).* |
| `hardware/pinmap.json` | `39,070` | `1bd2c88826258cac981a1b0c2d80a02a3afe5151d95328c334dbb7f1e3cb7400` | ✅ Có | — | *(Schema khóa `pcb_v1695_locked`).* |

---

## 2. Đối chiếu chân GPIO, nguồn & thư viện

| Tiêu chí | `01_board_info` | `02_st7789_test` | `02b_st7789_faces` | `02c_teddyy_meme` | `README.md §4.2` *(cũ)* | `NHAT_KY_TIEN_DO.md` *(khóa V1695)* |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **ST7789 `SCL / SDA / DC`** | Không dùng | `21 / 47 / 14` | `21 / 47 / 14` | `21 / 47 / 14` | `21 / 47 / 14` | `21 / 47 / 14` |
| **ST7789 `RST / CS`** | Không dùng | `2 / 38` *(khe SD trống)* | `2 / 38` *(khe SD trống)* | `2 / 38` *(khe SD trống)* | **`48 / GND`** *(xung đột RGB LED)* | `2 / 38` *(chia `IO2`, khe SD trống)* |
| **ST7789 `VCC / BL`** | Không dùng | Comment & Serial in **`VCC=3V3, BL=3V3`** *(chuỗi tĩnh)* | Comment ghi **`VCC->5V, BL->3V3`** | Comment ghi **`VCC->5V, BL->3V3`** | `3V3` *(hoặc `5V` qua `U7`)* | Đấu thật **`VCC=5V` (qua `U7`), `BL=3V3`** |
| **INMP441 / MAX98357A** | Không dùng | Không dùng | Không dùng | Không dùng | Mic `41,42,40` / Amp `39,38,1` | Mic `41,42,1` / Amp `39,40,48` |
| **Thư viện ngoài** | **Zero** (chỉ ESP-IDF/Arduino core) | **Zero** (chỉ `<SPI.h>` + ESP core) | **Zero** (chỉ `<SPI.h>` + `<math.h>` + ESP core) | **Zero** (`<SPI.h>`, `<pgmspace.h>`, `meme_assets.h`) | Đề xuất `Adafruit ST7735 and ST7789` hoặc `TFT_eSPI` | **Zero thư viện ngoài** ở Bước 1–3 |
| **Cấu hình SPI (`FSPI`)** | N/A | `SPI_MODE0`, `MSBFIRST`, mảng `{4, 10, 20, 40} MHz`, mặc định `speedIdx=1` (**`10 MHz`**) | `SPI_MODE0`, `MSBFIRST`, mảng `{40, 20, 10} MHz`, mặc định `speedIdx=0` (**`40 MHz`**) | `SPI_MODE0`, `MSBFIRST`, mảng `{40, 20, 10} MHz`, mặc định `speedIdx=0` (**`40 MHz`**) | Đề xuất tới `~40 MHz` | Chốt **`40 MHz`** (`20 MHz` dự phòng) |
| **Cấu hình Flash / PSRAM / USB** | `esp_flash` + `esp_psram` query | `Arduino-ESP32` target `ESP32S3` | Yêu cầu `OPI PSRAM` (`psramFb`) | Yêu cầu `OPI PSRAM` (`memeCache` + `compFb`) | `ESP32S3 Dev Module`, `16MB`, `OPI PSRAM` | `QIO 80MHz`, `16MB`, `OPI PSRAM`, `hwcdc`, `CDCOnBoot=Disabled` |

> [!NOTE]
> **Giải thích khác biệt `"VCC=3V3"` ở `02_st7789_test.ino`:**
> Trong `02_st7789_test.ino`, dòng 15 comment `VCC->3V3` và dòng 274 `printStatus()` in chuỗi cố định `"(BL=3V3, VCC=3V3)"` được viết ở bước chuẩn bị trước khi đấu dây thật. Khi đấu mạch thực tế (Bước 3), do PCB `V1695` chỉ có 1 chân `3V3`, phần cứng thật nối **`VCC -> 5V`** (qua LDO `U7 W206-3.3` trên bo màn) và **`BL -> 3V3`**, và hai sketch sau (`02b`, `02c`) đã sửa comment khớp đúng đấu dây thật.

---

## 3. Lệnh khởi tạo ST7789, Orientation, Định dạng Pixel & Framebuffer

| Tham số kỹ thuật | `02_st7789_test.ino` | `02b_st7789_faces.ino` (v2 SDF) | `02c_teddyy_meme.ino` + `meme_assets.h` |
| :--- | :--- | :--- | :--- |
| **Reset phần cứng (`TFT_RST`)** | `HIGH 10 ms -> LOW 20 ms -> HIGH 120 ms` | Giống `02` | Giống `02` |
| **Chuỗi Init Commands** | `SWRESET (0x01) + 150ms` → `SLPOUT (0x11) + 120ms` → `COLMOD (0x3A)=0x55 + 10ms` → `MADCTL (0x36)` → `INVON (0x21)` / `INVOFF (0x20)` → `NORON (0x13) + 10ms` → `DISPON (0x29) + 40ms` | Khóa `INVON (0x21)`, `RGB`, `SPI_MODE0` | Khóa `INVON (0x21)`, `RGB`, `SPI_MODE0` |
| **Orientation & Offset (`rot=0..3`)** | `0: MADCTL=0x00 (0,0)` · `1: 0x60 (0,0)` · `2: 0xC0 (0,80)` · `3: 0xA0 (80,0)` + bit `0x08` nếu `useBgr` | `0: 0x00 (0,0)` · `1: 0x60 (0,0)` · `2: 0xC0 (0,80)` · `3: 0xA0 (80,0)` (khóa RGB) | Giống `02b` |
| **Định dạng RGB565 & Endianness** | Host `uint16_t color` tách tay `hi = color >> 8`, `lo = color & 0xFF` vào `lineBuf[240*2]` (`480 B`) | Host-endian (little-endian ESP32-S3) trong `psramFb`; đổi sang big-endian SPI bằng `__builtin_bswap16` qua `txChunk[240*8]` (`3,840 B`) | Host-endian `uint16_t` RLE16 trong `PROGMEM`; giải nén sang PSRAM rồi transform + `__builtin_bswap16` qua `txChunk[240*8]` |
| **Nén / Định dạng Asset** | Vẽ hình học trực tiếp (`fillRect`: viền trắng `2 px`, 4 ô góc `24×24`, 6 cột màu `30×90`) | Không dùng bitmap; **render toán học SDF 3 lớp + nebula + bokeh** trực tiếp theo từng frame | **`meme_assets.h` RLE16 lossless**: 8 mảng `meme_0_rle..meme_7_rle` (`186,326` từ `uint16_t` = **`372,652 B`** `PROGMEM`). Bit `0x8000=1` là run `(hdr & 0x7FFF)+1` pixel lặp; bit `0x8000=0` là `hdr+1` pixel nguyên bản |
| **Cấp phát PSRAM** | `0 B` PSRAM | `1` framebuffer: `240×240×2 = 115,200 B` (`~112.5 KiB`) | `8` cache (`8 × 115,200 = 921,600 B`) + `compFb` (`115,200 B`) = **`1,036,800 B`** (`~1,012.5 KiB`) |

---

## 4. Thời gian Animation, Serial Telemetry & Ánh xạ `protocol_schema.json`

| Sketch | Chu kỳ / Animation Timings | Phím điều khiển Serial (`115200 baud`) | Biểu cảm / Trạng thái & Đối chiếu `shared/protocol_schema.json` |
| :--- | :--- | :--- | :--- |
| **`01_board_info.ino`** | `setup()` delay `750 ms`; `loop()` báo cáo mỗi **`5,000 ms`** | Chỉ đọc log | Không có UI; in Chip, rev, cores, SDK, `esp_reset_reason_t`, Flash, PSRAM, Internal 8-bit heap, uptime. |
| **`02_st7789_test.ino`** | Color sweep `5` màu × **`650 ms`**; heartbeat Status mỗi **`15,000 ms`** | `t, r, i, b, m, s, h, ?` | Kiểm tra hình học (`TL=RED, TR=GREEN, BL=BLUE, BR=YELLOW`) và tìm cấu hình bus (`4/10/20/40 MHz`). |
| **`02b_st7789_faces.ino`** *(v2 trong repo)* | `EXPR_DURATION_MS = 4,000 ms`; morph mũ $k = 1 - e^{-\Delta t \cdot 8.5}$; chớp mắt mỗi `3,200 ms` (thời gian chớp `150 ms`); đo thực tế bản v1: `97/51/28 ms` ở `10/20/40 MHz` | `a, n, 1..9, s, u, e, l, r, ?` | Có **`9` biểu cảm (`EXPR_COUNT=9`)**: `IDLE, HAPPY, LISTEN, THINK, SPEAK, WINK, WOW, LOVE, SLEEP`. Lưu ý: `NHAT_KY_TIEN_DO.md` ghi bản v1 từng chạy `8` biểu cảm, `shared/protocol_schema.json` ánh xạ `faces_02b` gồm `IDLE, HAPPY, CURIOUS, SAD, SLEEP, WINK, WOW, LOVE, THINK` (v2 thực tế có `LISTEN` và `SPEAK` thay cho `CURIOUS`/`SAD`). |
| **`02c_teddyy_meme.ino`** | `MEME_DURATION_MS = 3,500 ms`; chuyển cảnh horizontal wipe `TRANSITION_MS = 320 ms` (cubic ease-out); 8 mode chuyển động `16.16` fixed-point | `a, n, 1..8, m, u, s, r, ?` | Có **`8` meme (`MEME_COUNT=8`)**: `SLEEP (0), JUDGE (1), BEP (2), CUTE (3), HELLO (4), ANGRY (5), CHILL (6), CHAD (7)` — khớp hoàn toàn bảng ánh xạ `meme_02c` trong `shared/protocol_schema.json`. |

---

## 5. Điểm cần lưu ý khi chuyển tiếp sang Bước 4–7

1. **Khác biệt phiên bản SDK / ESP-IDF (`GAP-05`):** `README.md §5` ghi `ESP-IDF 5.x`, trong khi `NHAT_KY_TIEN_DO.md` Bước 3 ghi `ESP-IDF 6.0.1+` cho `xiaozhi-esp32` (còn các sketch Arduino Bước 1–3 đang chạy `esp32:esp32 3.3.12` nền `SDK v5.5.5`). Khi sang Bước 7 cần chốt phiên bản `ESP-IDF` theo manifest của commit `e954b6b32bab1eb660df8a96919494d849d1dcba`.
2. **Xung đột `02b` vs `protocol_schema.json`:** `02b_st7789_faces.ino` bản v2 sử dụng `EXPR_LISTEN` và `EXPR_SPEAK` (chứ không có tên enum `CURIOUS` hay `SAD`). Code firmware/simulator khi đồng bộ enum từ `02b` cần ánh xạ theo bảng thực tế trong `02b_st7789_faces.ino` (`IDLE, HAPPY, LISTEN, THINK, SPEAK, WINK, WOW, LOVE, SLEEP`).
