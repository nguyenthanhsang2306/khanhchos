# Nhật Ký Tiến Độ — Robot Trợ Lý Xiaozhi AI (ESP32-S3-CAM N16R8)

* **Nhánh làm việc:** `esp32-s3-n16r8` · **Nhánh khung chuẩn:** `main`
* **Ngày khởi tạo mới:** `14/12/2026`
* **Trạng thái tổng thể:** **`Đã hoàn thành Bước 1 (bo ESP32-S3-N16R8), Bước 2 (chốt bảng GPIO PCB V1695) và Bước 3 (PASS màn hình ST7789 trên ESP32-S3) — Sẵn sàng sang Bước 4 (micro INMP441).`** *(Nhật ký cũ trước khi bắt đầu lại được lưu trong lịch sử Git tại commit `8ae1060`, không tính vào tiến độ lượt này.)*

---

## 1. Mục tiêu & Quy tắc bắt buộc trước khi làm

### 1.1. Mục tiêu dự án
Phát triển robot trợ lý AI cá nhân tiếng Việt trên nền **ESP32-S3-CAM N16R8**, ưu tiên chạy ổn định qua nguồn USB rồi mở rộng từng phần:
* Hội thoại tiếng Việt hai chiều qua Wi-Fi và hiển thị biểu cảm trên màn hình TFT ST7789.
* Quan sát và phân tích hình ảnh theo yêu cầu qua camera OV2640.
* Hỗ trợ học tập, ghi nhớ thông tin được cho phép, mở rộng sang Edge AI / TinyML và nâng cấp phần cứng về sau.

### 1.2. Nguyên tắc an toàn & Kỷ luật ghi nhận
* **Chỉ dùng nguồn USB** ở các bước đầu; **chưa dùng pin 16340 & mạch sạc xả `5 V 2 A`** khi chưa xác minh đầy đủ hóa học cell, BMS, IC sạc (`R_PROG`) và chống dòng ngược.
* **Không nối loa `8 Ω 2 W` trực tiếp vào GPIO** (bắt buộc qua ampli I²S như `MAX98357A`); dây đồng `0.1 mm` chỉ dùng cho tín hiệu ngắn, không dùng làm dây nguồn hoặc dây loa.
* **Không suy đoán GPIO từ tên `N16R8`** và **không lấy kết quả Arduino UNO làm kết quả ESP32-S3**.
* Phân biệt rõ 4 trạng thái: **Viết code | Compile | Nạp bo | Đo thực tế**; không đưa mật khẩu Wi-Fi, token hay khóa bí mật vào nhật ký hoặc Git.

---

## 2. Linh kiện hiện có (trạng thái xuất phát)

| # | Linh kiện | Trạng thái ban đầu | Lưu ý an toàn / kiểm chứng |
| :-: | :--- | :--- | :--- |
| 1 | **ESP32-S3-CAM N16R8 + Camera OV2640** | ✅ Bo ESP32-S3-N16R8 PASS Bước 1 (16 MiB Flash + 8 MiB OPI PSRAM); Camera `TY-OV2640-V1.0` chưa kiểm thử | `[Board-Schematic / PCB]` + `[Measured-Log]`: PCB `ESP32-S3 WROOM` (`V1695 127294G_Y1127_231016`), cầu `CH343P` (`USB-UART`), `USB-OTG`, LDO `1117C 33`, khe SD (`GPIO38–40`), LED `IO2` (`GPIO2`), RGB LED (`GPIO48`), Camera 14 chân (`GPIO4–13, 15–18`), PSRAM (`GPIO35–37`). |
| 2 | **TFT ST7789 1.54" 240×240 SPI** | ✅ PASS trên ESP32-S3 (Bước 3 — Hardware SPI PASS tới `40 MHz`, ~`27–28 ms/frame`, SPI_MODE0, RGB, INVON) | `[Board-Schematic / PCB]` + `[Measured-Log]` (`1.54TFT-SPI-ST7789 Ver:1.1`): 8 chân `GND, VCC, SCL, SDA, RST, DC, CS, BL`, LDO `U7`, transistor đèn nền `U6`, dãy trở nối tiếp `470 Ω` (`471`). Đấu thực tế trên S3: `VCC=5V`, `BL=3V3`, `SCL=21`, `SDA=47`, `RST=2`, `DC=14`, `CS=38` (khe SD trống). |
| 3 | **Micro INMP441 I²S** | ⏳ Chưa kiểm thử | Chỉ cấp nguồn `3.3 V` (tối đa `3.6 V`), không cấp `5 V`. |
| 4 | **Loa `8 Ω 2 W`** | ⏳ Chưa kiểm thử | Cần ampli I²S, cấm nối thẳng vào GPIO. |
| 5 | **Mạch khuếch đại I²S `MAX98357A`** | 🛒 Chưa xác nhận có / chưa mua | Cần xác nhận trước khi thực hiện bước kiểm thử loa. |
| 6 | **2× Pin 16340 + Mạch sạc xả Type-C `5 V 2 A`** | ⛔ Chưa sử dụng | Tạm loại khỏi nguyên mẫu để chờ xác minh an toàn. |
| 7 | **Dây đồng `0.1 mm` + Dụng cụ hàn** | ⏳ Chưa sử dụng | Dây `0.1 mm` chỉ dùng tín hiệu; nguồn/loa cần dây `22–24 AWG`. |

---

## 3. Bảng tiến độ theo từng bước

| Bước | Hạng mục | Viết code | Compile | Nạp bo | Đo thực tế | Trạng thái |
| :-: | :--- | :-: | :-: | :-: | :-: | :--- |
| **Bước 1** | Kiểm tra bo ESP32-S3 trần (Chip, Flash, PSRAM, heap, reset) | ✅ Đã xong | ✅ Đã xong | ✅ Đã xong | ✅ PASS | ✅ Hoàn thành (14/12/2026) |
| **Bước 2** | Xác minh ảnh 2 mặt PCB thật & chốt bảng GPIO chống xung đột | — | — | — | — | ✅ Hoàn thành (14/12/2026) |
| **Bước 3** | Kiểm thử độc lập màn hình ST7789 trên ESP32-S3 | ✅ Đã xong | ✅ Đã xong | ✅ Đã xong | ✅ PASS | ✅ Hoàn thành (14/12/2026) |
| **Bước 4** | Kiểm thử độc lập micro INMP441 (I²S simplex `16 kHz`) | ⬜ Chưa | ⬜ Chưa | ⬜ Chưa | ⬜ Chưa | ⬜ Chưa thực hiện |
| **Bước 5** | Kiểm thử độc lập ampli `MAX98357A` + loa `8 Ω 2 W` | ⬜ Chưa | ⬜ Chưa | ⬜ Chưa | ⬜ Chưa | ⬜ Chưa thực hiện |
| **Bước 6** | Kiểm thử độc lập camera OV2640 theo yêu cầu | ⬜ Chưa | ⬜ Chưa | ⬜ Chưa | ⬜ Chưa | ⬜ Chưa thực hiện |
| **Bước 7** | Tích hợp firmware `xiaozhi-esp32` (ESP-IDF `6.0.1+`) bản USB ổn định | ⬜ Chưa | ⬜ Chưa | ⬜ Chưa | ⬜ Chưa | ⬜ Chưa thực hiện |
| **Bước 8** | Mở rộng thị giác theo yêu cầu, học tập, ghi nhớ có phép & Edge AI / TinyML | ⬜ Chưa | ⬜ Chưa | ⬜ Chưa | ⬜ Chưa | ⬜ Chưa thực hiện |
| **Bước 9** | Nâng cấp phần cứng & hệ nguồn pin sau khi xác minh an toàn | ⬜ Chưa | ⬜ Chưa | ⬜ Chưa | ⬜ Chưa | ⬜ Chưa thực hiện |

> *Ghi chú trạng thái thực hành: **Bước 1** ([01_board_info.ino](tests/arduino/01_board_info/01_board_info.ino)) và **Bước 3** ([02_st7789_test.ino](tests/arduino/02_st7789_test/02_st7789_test.ino)) đã nạp & đo PASS thực tế trên bo thật; **Bước 2** đã chốt bảng GPIO từ PCB thật; các **Bước 4–9** chưa thực hiện.*

---

## 4. Nhật ký thực hành theo ngày

### 14/12/2026 — Bước 1: Kiểm tra bo trần ESP32-S3-CAM N16R8 (PASS)
* **Trạng thái 4 mức:** Viết code (`✅`) | Compile (`✅`) | Nạp bo (`✅`) | Đo thực tế (`✅ PASS`)
* **Phần cứng & PCB xác nhận từ ảnh 2 mặt (`[Board-Schematic / PCB]`):**
  * Module khắc `ESP32-S3-N16R8`, PCB mặt trước `ESP32-S3 WROOM`, mặt sau `V1695 127294G_Y1127_231016`, camera `TY-OV2640-V1.0` (chưa kích hoạt).
  * Cầu USB–UART `WCH CH343P` (`USB-UART`), cổng `USB-OTG` (`GPIO19/20`), LDO `1117C 33`, nút `EN/RST` & `BOOT IO0`, LED `IO2` (`GPIO2`) và RGB LED (`GPIO48`).
  * Silkscreen mặt sau phân nhóm: Camera (`—`: `GPIO4–13, 15–18`), khe thẻ SD (`~`: `GPIO38, 39, 40`), Octal PSRAM (`•`: `GPIO35, 36, 37`).
* **Thiết lập Arduino IDE 2.3.7 (`esp32:esp32 3.3.12`) cho cổng `USB-UART (CH343P)`:**
  * `Board: ESP32S3 Dev Module` · `Flash Mode: QIO 80MHz` · `Flash Size: 16MB (128Mb)` · `PSRAM: OPI PSRAM` · `Partition Scheme: 16M Flash (3MB APP/9.9MB FATFS)` · `USB Mode: Hardware CDC and JTAG` · `Upload Mode: UART0 / Hardware CDC` · `USB CDC On Boot: Disabled` · `Serial Monitor: 115200 baud`.
* **Kết quả đo thực tế (`[Measured-Log]`, `tests/arduino/01_board_info/01_board_info.ino`):**
  * `Chip = ESP32-S3, revision = 2, cores = 2`
  * `SDK = v5.5.5`, `reset reason (esp_reset_reason_t) = 1` (`ESP_RST_POWERON`)
  * `Flash physical = 16777216 bytes (16.00 MiB)`
  * `PSRAM initialized = YES` · `PSRAM detected = 8388608 bytes (8.00 MiB)`
  * `PSRAM heap total = 8388608 bytes (8.00 MiB)` · `PSRAM heap free = 8384788 bytes (8.00 MiB)`
  * `Internal 8-bit heap free = 356500 bytes (0.34 MiB)` (ổn định giữa các chu kỳ)
  * `Uptime`: tăng đều `5813 ms` → `10847 ms` (`+5034 ms`, không reset lặp)
* **Việc tiếp theo:** Chốt bảng chân GPIO ở Bước 2 (xác nhận có dùng khe thẻ SD hay không) và kiểm tra ảnh mặt sau màn ST7789 1.54" Ver:1.1 trước khi chuyển sang Bước 3.

### 14/12/2026 — Bước 2 & Chuẩn bị Bước 3: Chốt bảng GPIO & Verify `02_st7789_test.ino`
* **Trạng thái 4 mức (Bước 3):** Viết code (`✅`) | Compile (`✅`) | Nạp bo (`⏳ Chưa`) | Đo thực tế (`⏳ Chưa`)
* **Xác minh mặt sau màn hình (`[Board-Schematic / PCB]`):** `1.54TFT-SPI-ST7789 Ver:1.1`, hàng 8 chân `GND, VCC, SCL, SDA, RST, DC, CS, BL`, LDO `U7`, transistor đèn nền `U6`, dãy trở nối tiếp `470 Ω` (`471`), mối hàn header sạch.
* **Bảng GPIO đã chốt cho PCB `V1695` (để trống khe thẻ MicroSD để mở khóa `GPIO38–40`):**
  * **Chừa cố định:** Camera OV2640 (`4–13, 15–18`), Flash (`26–32`), Octal PSRAM (`35–37`), `USB-OTG` (`19–20`), `USB-UART` (`43–44`), Strapping (`0, 3, 45, 46`).
  * **ST7789 (SPI2 Hardware):** `SCL=21`, `SDA=47`, `DC=14`, `RST=2` (chung LED `IO2`), `CS=38` (dùng `SD_CMD`), `VCC=3V3`, `BL=3V3`, `GND=GND`.
  * **INMP441 (I²S0 Simplex RX — Bước 4):** `SCK=41`, `WS=42`, `SD=1`, `L/R=GND`, `Vdd=3V3`.
  * **MAX98357A (I²S1 Simplex TX — Bước 5):** `BCLK=39`, `LRC=40`, `DIN=48` (hoặc `GPIO38` nếu `TFT_CS=GND`).
* **Kết quả biên dịch `tests/arduino/02_st7789_test/02_st7789_test.ino` (`arduino-cli compile`, zero thư viện ngoài):**
  * FQBN (`USB-UART CH343P`): `esp32:esp32:esp32s3:FlashMode=qio,FlashSize=16M,PSRAM=opi,PartitionScheme=app3M_fat9M_16MB,USBMode=hwcdc,UploadMode=default,CDCOnBoot=default`
  * **Exit `0`**, Sketch `314548 bytes` (`9%` / `3145728 bytes`), Global variables `23208 bytes` (`7%` / `327680 bytes`).
* **Việc tiếp theo:** Kiểm tra lại không chập `GND–VCC` trên màn ST7789, đấu đúng 8 dây ở trạng thái rút nguồn USB, nạp `02_st7789_test.ino`, thử nâng xung `10 -> 20 -> 40 MHz` qua phím `s` và chụp ảnh màn hình hiển thị khung viền 4 góc + gửi log Serial.

### 14/12/2026 — Bước 3: Kiểm thử độc lập màn hình ST7789 trên ESP32-S3 (PASS)
* **Trạng thái 4 mức:** Viết code (`✅`) | Compile (`✅`) | Nạp bo (`✅`) | Đo thực tế (`✅ PASS`)
* **Đấu dây thực tế:** `GND→GND`, `VCC→5V` (qua LDO `U7` trên bo màn), `BL→3V3`, `SCL→GPIO21`, `SDA→GPIO47`, `RST→GPIO2`, `DC→GPIO14`, `CS→GPIO38` (khe thẻ MicroSD trống). *(Ghi chú: dòng chữ `VCC=3V3` in trên Serial là chuỗi cố định trong sketch; phần cứng đấu thật `VCC=5V`, `BL=3V3`).*
* **Kết quả đo thực tế (`[Measured-Log]`, ảnh chụp + Serial Monitor `115200 baud`, `02_st7789_test.ino`):**
  * Cấu hình chạy chuẩn ngay lần đầu: `spi=10 MHz`, `mode=SPI_MODE0`, `rot=0` (`xOff=0, yOff=0`), `invert=ON (INVON 0x21)`, `order=RGB`.
  * Hiển thị ảnh thật: nền đen sâu, viền trắng 2 px sát đủ 4 cạnh không cắt mép, 4 ô góc chuẩn (`TL=Đỏ`, `TR=Lục`, `BL=Lam`, `BR=Vàng`), 6 cột màu (`Đỏ, Lục, Lam, Vàng, Cyan, Tím`) sắc nét không sọc rác.
  * Hiệu năng & ổn định: `Fill BLACK -> 96 ms`, `clear=96 ms`, `Reset reason=1` (không sụt áp), `Uptime=20146 ms → 35148 ms` (`+15002 ms`), `Internal free=345004 bytes` (ổn định), `PSRAM free=8384788 bytes` (0 xung đột PSRAM).
  * Thử nâng xung SPI (phím `s`, `[Measured-Log]` Serial): `spi=40 MHz` đạt `clear=27 ms` (~37 FPS), `Reset reason=1`, `Uptime=147397 → 155902 ms`, `Internal free=345004 bytes`, `PSRAM free=8384788 bytes` (đã xác nhận bằng mắt thật cả `20 MHz` và `40 MHz` đều mượt, sạch nét → chốt `40 MHz` cho LVGL/Xiaozhi, dự phòng `20 MHz`).
  * Demo biểu cảm liên tục (`tests/arduino/02b_st7789_faces/02b_st7789_faces.ino` bản v1, `[Measured-Log]`): 8 biểu cảm chạy bằng framebuffer RGB565 trên PSRAM (`115.2 KB`), ổn định `0` rò rỉ (`int=345204 B`, `psram=8268048 B`, `rst=1`, `Uptime` bền bỉ tới `273.3 s` / ~4.5 phút); tốc độ thực đo: `10 MHz = 97 ms (~10.3 FPS)`, `20 MHz = 51 ms (~19.6 FPS)`, `40 MHz = 28 ms (~35.7 FPS)`. *(Bản nâng cấp v2 SDF neon bloom đã biên dịch `exit 0`, chờ người dùng nạp thử).*
* **Việc tiếp theo:** Tùy chọn bấm phím `s` thử nâng tốc SPI lên `20 MHz` / `40 MHz` qua trở `470 Ω`, hoặc chuyển thẳng sang **Bước 4 — Test độc lập micro I²S INMP441**.

```markdown
### DD/MM/YYYY — Bước X: <Tên hạng mục>
* **Trạng thái 4 mức:** Viết code (`...`) | Compile (`...`) | Nạp bo (`...`) | Đo thực tế (`...`)
* **Thiết lập / Cấu hình:** `<cổng USB, tùy chọn board/SDK>`
* **Kết quả thực tế (đã ẩn bí mật):** `<trích log Serial / thông số đo thật>`
* **Việc tiếp theo:** `<mục tiêu bước kế>`
```

---

## 5. Bài học từ lỗi (Lessons Learned)

1. **`Compilation error: Missing FQBN` trong Arduino IDE 2.3.7:** Xảy ra khi chưa chọn bo trong ô `Select Board` / `Tools > Board`. Phải chọn `ESP32S3 Dev Module` trước khi chỉnh các mục cấu hình trong `Tools`.
2. **`PSRAM initialized = NO` ở lần chạy đầu (`16:54:55`):** Do mặc định của `ESP32S3 Dev Module` là `PSRAM: Disabled`. Luôn kiểm tra bật `Tools > PSRAM: OPI PSRAM` cho bản `N16R8`; không vội kết luận hỏng chip PSRAM trước khi xác nhận lại cấu hình menu.
3. **Serial dừng im ngay sau `entry 0x403c88b8` (`16:57:05`):** Trên bo hai cổng `USB-UART` + `USB-OTG`, bật `USB CDC On Boot: Enabled` khi cắm cổng `USB-UART` sẽ đẩy `Serial` sang cổng `USB-OTG` không cắm cáp, hoặc chọn nhầm `Flash Mode: OPI 80MHz` (trên N16R8 chỉ PSRAM là `OPI`, còn Flash 16 MB là `QIO 80MHz`). Cấu hình chốt cho cổng `USB-UART (CH343P)` là `Flash Mode: QIO 80MHz` + `PSRAM: OPI PSRAM` + `USB CDC On Boot: Disabled`.
4. **Cấp nguồn `1.54TFT-SPI-ST7789 Ver:1.1` khi bo `ESP32-S3 WROOM V1695` chỉ có 1 chân `3V3`:** Đấu `VCC → 5V` (qua LDO `U7` trên bo màn) và `BL → 3V3` giúp không cần breadboard chia `3V3`, đèn nền sáng rõ, giảm tải IC `1117C 33` trên ESP32-S3 và vẫn an toàn mức logic `3.3 V` trên 5 đường tín hiệu SPI (không cắm nhầm chân `EN` ngay dưới `3V3`). Cấu hình chuẩn đã xác minh trên tấm nền này: `SPI_MODE0`, `INVON (0x21)`, `RGB`, `rot=0` (`xOff=0, yOff=0`), `10 MHz` đạt `96 ms/frame` không reset.

---

## 6. Hoàn thiện Hệ thống Mô phỏng PC, Firmware & Phản biện 3 Vòng *(Trước khi hàn Rev A)*

* **Trạng thái cổng an toàn hiện hành:**
  * **`[Hardware-Verified]` trên bo thật:** Chỉ có **Bước 1** (`01_board_info.ino`) và **Bước 3** (`02_st7789_test.ino` tới `40 MHz` & `02b_st7789_faces.ino` v1). Không chạy thêm bước phần cứng mới trong giai đoạn hoàn thiện phần mềm offline này.
  * **Khóa nguồn `GAP-01` (USB-Only Rev A):** Ghi đè hoàn toàn quy trình sạc/đấu pin `16340 CR123A` và mạch `5 V 2 A` trong `README.md §3` (đã thêm cảnh báo khóa an toàn đầu file và ngay trong mục pin của `README.md`).
  * **Cảnh báo nguồn USB:** `CH343P` là USB 2.0 Full-Speed nên cổng USB 2.0/3.0 máy tính vẫn chỉ bảo đảm `500 mA`; khi bật ampli `MAX98357A` (`686.4 mA` đỉnh) hoặc đồng thời Wi-Fi + Camera + Loa (`806.4 mA` đỉnh) cần **hub USB có nguồn ngoài hoặc adapter `5 V >= 1.5–2 A`**.
  * **Khóa thiếu linh kiện (`GAP-03`):** Chưa có module ampli `MAX98357A` (`P10`) và dây `22–24 AWG` (`A01`); không được nối thẳng loa `8 Ω 2 W` vào GPIO và không dùng dây `0.1 mm` cho nguồn/loa.
  * **Khóa camera (`GAP-02`):** Dãy `OV2640 D0–D7` (`GPIO11, 9, 8, 10, 12, 18, 17, 16`) đang giữ ở mức `PROVISIONAL_UNVERIFIED` trong cấu hình `cam-lab`; chỉ bật sau khi đo thông mạch đúng với `PCB V1695` (cáp FPC 24 chân dùng 14 tín hiệu GPIO).
  * **Khóa xuất STL in 3D:** `mechanical/dimensions.json` còn `29` thông số phần cứng `P05..P10` ở trạng thái `ESTIMATED_UNMEASURED`; `cad_engine.py --export-stl` và `.\run.ps1 checklist` khóa cứng xuất STL tới khi đo bằng thước kẹp thật và cập nhật thành `CALIPER_VERIFIED`.
* **Hệ thống đã xây dựng & kiểm chứng trước khi hàn:**
  * **Runner thống nhất:** [`run.ps1`](run.ps1) (`doctor`, `demo`, `test`, `build`, `model`, `checklist`) đã chạy độc lập trên bản sao đường dẫn có khoảng trắng (`KhanhChos Isolated R3`) với 4 lệnh thoát `0` và `44/44` test PASS (`0` skip).
  * **Mô phỏng PC hoàn chỉnh (`services/` + `sim/`):** Server RFC 6455 WebSocket/HTTP chuẩn stdlib (`demo_server.py`, `ws_protocol.py` hỗ trợ `/ws` & `/xiaozhi/v1/`, BinaryProtocol v1/v2/v3, `/api/ota`, `RealAIAdapter` trung thực + chặn DNS/redirect), UI `KhanhChos Studio` (`index.html`, `teddyy_face.js` SDF RGB565, `teddyy_meme.js` fixed-point + wipe RGB565, `robot_3d.js`, `audio_io.js` opt-in an toàn).
  * **Firmware & Công cụ build (`firmware/`):** Custom board Xiaozhi `khanhchos-s3-cam-n16r8` bám SHA `e954b6b3` (`ESP-IDF >= 6.0.1`), `esp-idf-diag` độc lập (`IDF_NOT_INSTALLED` trên PC hiện tại nên chưa compile ELF ESP-IDF), và **8/8 sketch Arduino ESP32-S3** (`01..02c` gốc bất biến SHA-256 + `03..06` chẩn đoán an toàn mới) đã biên dịch tuần tự `PASS (exit 0)` qua `arduino-cli`.
  * **Phản biện độc lập Codex CLI 3 vòng (`tests/reports/codex_review_round1.md`..`round3.md`):** Phát hiện và khắc phục triệt để xung đột API/font Xiaozhi `e954b6b3`, khóa DMA/I2S, race trùng `Device-Id`, hủy timer sample khi Abort, race mic/camera, lỗ hổng DNS/redirect `RealAI`, lỗ hổng bypassed `STL` `DATASHEET_NOMINAL`, lỗi `pin_validator.py` CLI, và cảnh báo pin `README.md`.
* **Hồ sơ tổng hợp bàn giao:** Xem [`HANDOVER_REPORT.md`](HANDOVER_REPORT.md).
