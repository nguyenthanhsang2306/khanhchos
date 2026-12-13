# Nhật Ký Tiến Độ — Robot Xiaozhi AI trên ESP32-S3-CAM N16R8

* **Nhánh:** `esp32-s3-n16r8` (đổi tên từ `test-st7789-sound-cu212906`, đã xóa toàn bộ file Arduino UNO R3).
* **Cập nhật lần cuối:** 14/12/2026.
* **Tài liệu chính:** [README.md](README.md) (linh kiện, phân bổ GPIO, sơ đồ nguồn).

---

## 1. Bối cảnh & lý do chuyển sang ESP32-S3

* Ban đầu màn **ST7789 1.54"** và micro **INMP441** được thử trên **Arduino UNO R3** (nhánh cũ `test-st7789-sound-cu212906`).
* Kết luận sau thử nghiệm (10–11/12/2026):
  * UNO R3 **kéo được màn ST7789** nhưng phải qua trở hạ áp và Software SPI chậm (~`200–300 kHz`).
  * UNO R3 **không đọc được INMP441**: không có I2S phần cứng, micro cần `SCK` liên tục `0.5–3.2 MHz` và chỉ chịu `≤ 3.6 V`.
* Mục tiêu mới: làm **robot Xiaozhi AI** (`xiaozhi-esp32`) → chọn **ESP32-S3 bản N16R8** (bắt buộc có PSRAM để chạy xử lý âm thanh, wake word, giao diện LVGL).

---

## 2. Nhật ký theo mốc thời gian

### 10/12/2026 — Test màn ST7789 1.54" Ver:1.1 (trên UNO R3, tham chiếu)
* **Sự cố cầu thiếc:** mối hàn hàng chân bị dính thiếc chập **`GND–VCC`** → đã vệ sinh, tách cầu thiếc trước khi cấp điện lại.
* **Sự cố màn chỉ nháy 1 lần rồi trắng:** thư viện Adafruit gửi lệnh khởi tạo ở `8 MHz` trước khi hạ tốc SPI; qua điện trở nối tiếp tín hiệu bị méo → chuyển sang **Software SPI** thì chạy.
* **Kết quả: PASS 100%** — đủ 5 màu, viền 240×240 đủ 4 góc, chữ rõ, bộ đếm chạy đều, không sọc/điểm chết. Nhiễu "muối tiêu" lúc vừa cấp điện là GRAM chưa khởi tạo (bình thường; trên ESP32-S3 SPI `40 MHz` sẽ gần như không thấy).
* **Soi bo màn:** có IC hạ áp **U7 `W206-3.3`** và **5 trở `470 Ω`** nối tiếp đường tín hiệu → khi dùng với ESP32-S3 (logic 3.3 V) **cắm thẳng, không cần thêm trở phân áp**.
* Sketch & hướng dẫn test trên UNO được lưu ở nhánh `arduino-uno-r3` (`test_tft_st7789/`).

### 10/12/2026 — Nhận diện micro "CU212906"
* Hàng chân `Vdd, GND, SD, L/R, WS, SCK` → micro số **MEMS I2S INMP441**; `CU212906` là **mã lô** in trên vỏ, không phải tên linh kiện.
* Thuần **3.3 V**; `L/R` nối `GND` = kênh trái.

### 11/12/2026 — Chốt hướng dự án Xiaozhi AI
* Linh kiện chuẩn của Xiaozhi: ESP32-S3 N16R8 + INMP441 + MAX98357A + loa 4–8 Ω + màn ST7789/OLED.
* Đã có sẵn: màn ST7789, INMP441. Cần mua: ESP32-S3 N16R8, MAX98357A, loa.

### 13/12/2026 — Nhận hàng đợt 1

| # | Linh kiện | SL | Tình trạng |
| :-: | :--- | :-: | :--- |
| 1 | Bảng phát triển CAM ESP32-S3 N16R8 WiFi + Bluetooth + camera OV2640 | 1 | ✅ Đã nhận — chưa cấp điện test |
| 2 | Màn TFT LCD 1.54" ST7789 SPI Ver:1.1 240×240 (U7 `W206-3.3`, 5 trở `470 Ω`) | 1 | ✅ Đã test PASS 100% (trên UNO R3) |
| 3 | Cảm biến âm thanh INMP441 MEMS I2S (`Vdd, GND, SD, L/R, WS, SCK`, 3.3 V, lô `CU212906`) | 1 | ✅ Đã nhận — chờ test I2S trên ESP32-S3 |
| 4 | Loa mini mỏng 8 Ω 2 W (3525) | 1 | ✅ Đã nhận — **chờ MAX98357A** |
| 5 | Pin sạc 16340 CR123A 3.7 V 1300 mAh đầu nhọn | 2 | ✅ Đã nhận — cần đo áp từng viên trước khi ghép |
| 6 | Mạch sạc xả pin dự phòng 5 V 2 A Type-C 1S 3.7 V (chưa hàn cổng USB) | 1 | ✅ Đã nhận — cần hàn dây ngõ ra |
| 7 | Dây đồng câu mạch 0.1 mm 1 lõi (combo 3 cuộn) | 1 | ✅ Đã nhận |
| 8 | Bộ 15 món mỏ hàn thiếc chỉnh nhiệt Shengbo CXQ2032 60 W 220 V | 1 | ✅ Đã nhận |

### 14/12/2026 — Tái cấu trúc repo
* Đổi tên nhánh `test-st7789-sound-cu212906` → **`esp32-s3-n16r8`**, xóa toàn bộ file Arduino UNO R3 trên nhánh này.
* Viết mới `README.md` + `NHAT_KY_TIEN_DO.md` riêng cho ESP32-S3 / Xiaozhi AI.
* Phần UNO R3 tách sang nhánh `arduino-uno-r3`; nhánh `main` giữ vai trò mục lục.

---

## 3. Các lưu ý kỹ thuật đã chốt

1. **Thiếu mạch khuếch đại I2S `MAX98357A`** → **không nối thẳng loa 8 Ω 2 W vào GPIO ESP32-S3** (GPIO chỉ chịu vài chục mA, không đẩy được loa và sẽ hỏng chân/chip). Chưa có MAX98357A thì robot chỉ nghe + hiển thị, chưa nói được.
2. **Pin 16340 ghép SONG SONG (1S, 3.7 V)** cho mạch sạc xả 5 V 2 A:
   * `+` nối `+`, `−` nối `−` → vào `B+ / B−`. **Không nối tiếp** (7.4 V sẽ cháy mạch sạc 1S).
   * Đo áp 2 viên trước khi ghép, chênh lệch **< 0.1 V**; cùng loại, cùng dung lượng.
3. **Dây đồng 0.1 mm chỉ dùng câu tín hiệu** — không dùng cho dây nguồn (pin, 5 V, GND chính) hay dây loa; dùng dây 22–24 AWG.
4. **Tránh trùng GPIO với camera OV2640** (`4–13`, `15–18`), Flash (`26–32`), PSRAM Octal (`35–37`), USB (`19/20`), UART0 (`43/44`), strapping (`0, 3, 45, 46`). Phương án đề xuất cho ST7789 / INMP441 / MAX98357A nằm ở [README.md mục 4.2](README.md) — **chưa test, phải đối chiếu silkscreen bo thật** (khe thẻ TF ở `38–40`, LED ở `GPIO2/48` nếu có).
5. **Hàn mạch:** nhiệt mỏ hàn ~`320–350 °C` với thiếc có chì; kiểm tra cầu thiếc bằng đồng hồ thông mạch giữa `GND–VCC` **trước khi cấp điện** (bài học từ sự cố màn ST7789).

---

## 4. Bảng trạng thái tổng hợp

| Hạng mục | Trạng thái |
| :--- | :--- |
| Màn ST7789 1.54" hoạt động | ✅ PASS (trên UNO R3) — ⏳ chưa test trên ESP32-S3 |
| ESP32-S3-CAM N16R8 cấp điện, nạp `Blink`/kiểm tra PSRAM 8 MB | ⏳ Chưa làm |
| Camera OV2640 (`CameraWebServer`) | ⏳ Chưa làm |
| Micro INMP441 thu âm qua I2S | ⏳ Chưa làm |
| Loa 8 Ω 2 W phát âm | 🛒 Chờ mua `MAX98357A` |
| Khối nguồn 2×16340 song song + mạch sạc 5 V 2 A | ⏳ Chưa lắp (cần dây 22–24 AWG) |
| Nạp firmware `xiaozhi-esp32` | ⏳ Chưa làm |

---

## 5. Các bước tiếp theo

1. **Mua `MAX98357A`** (+ dây 22–24 AWG, đế pin 16340 kép).
2. **Kiểm tra bo ESP32-S3-CAM:** cài core `esp32` (Arduino IDE) hoặc ESP-IDF 5.x, chọn `ESP32S3 Dev Module`, `Flash 16MB`, `PSRAM: OPI PSRAM`; in `ESP.getPsramSize()` để xác nhận đủ 8 MB; chạy `CameraWebServer` để xác nhận camera và **chốt sơ đồ chân camera thật** của bo.
3. **Test từng khối theo bảng GPIO đề xuất:** ST7789 (Hardware SPI `40 MHz`) → INMP441 (đo mức âm) → MAX98357A + loa (sóng sin `1 kHz`).
4. **Lắp khối nguồn:** đo áp 2 viên 16340, ghép song song, hàn dây ra 5 V; đo dòng tiêu thụ khi WiFi + loa hoạt động.
5. **Nạp `xiaozhi-esp32`:** cấu hình bo breadboard + LCD 240×240, sửa chân trong `config.h`, kết nối WiFi và server Xiaozhi, thử hội thoại.
6. Ghi kết quả từng bước vào nhật ký này và commit trên nhánh `esp32-s3-n16r8`.
