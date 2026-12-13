# Robot Xiaozhi AI — ESP32-S3-CAM N16R8

Nhánh `esp32-s3-n16r8` dành riêng cho dự án **robot trợ lý giọng nói Xiaozhi AI** (dựa trên mã nguồn mở [`xiaozhi-esp32`](https://github.com/78/xiaozhi-esp32)) chạy trên bo **ESP32-S3-CAM N16R8** (16 MB Flash + 8 MB PSRAM, WiFi + Bluetooth, camera OV2640).

> Nhánh này **không chứa code Arduino UNO R3**. Phần UNO R3 nằm ở nhánh `arduino-uno-r3`; mục lục chung ở nhánh `main`.

---

## 1. Mục tiêu

* Robot nói chuyện hai chiều với AI (LLM) qua WiFi: **nghe** bằng micro I2S INMP441, **nói** qua loa 8 Ω 2 W (qua mạch khuếch đại I2S), **hiển thị** biểu cảm/trạng thái trên màn ST7789 1.54" 240×240.
* Mở rộng sau: dùng **camera OV2640** để nhận diện hình ảnh, chạy pin **16340** độc lập.

---

## 2. Danh sách linh kiện đã nhận

| # | Linh kiện | SL | Ghi chú kỹ thuật |
| :-: | :--- | :-: | :--- |
| 1 | **Bảng phát triển CAM ESP32-S3 N16R8** WiFi + Bluetooth + camera **OV2640** | 1 | 16 MB Flash, 8 MB PSRAM Octal (chiếm `GPIO35–37`). Logic **3.3 V**. Camera chiếm ~14 GPIO (xem mục 4). |
| 2 | **Màn TFT LCD 1.54" ST7789 SPI Ver:1.1** 240×240 | 1 | Trên bo có **IC hạ áp U7 `W206-3.3`** và **5 trở `470 Ω`** nối tiếp các đường tín hiệu. ✅ **Đã test hiển thị PASS 100%** (trên UNO R3, Software SPI) sau khi **vệ sinh cầu thiếc chập `GND–VCC`**. |
| 3 | **Cảm biến âm thanh INMP441** MEMS I2S (`Vdd, GND, SD, L/R, WS, SCK`) | 1 | **Thuần 3.3 V** (tối đa `3.6 V`), mã lô in trên vỏ `CU212906`. Cần `SCK` liên tục `0.5–3.2 MHz`. |
| 4 | **Loa mini mỏng 8 Ω 2 W** (phân loại 3525) | 1 | **Không nối thẳng vào GPIO** — phải qua mạch khuếch đại `MAX98357A`. |
| 5 | **Pin sạc 16340 CR123A 3.7 V 1300 mAh** đầu nhọn | 2 | Ghép **SONG SONG** (1S): `3.7 V` danh định, ~`2600 mAh`. |
| 6 | **Mạch sạc xả pin dự phòng 5 V 2 A Type-C** (1S 3.7 V, bản chưa hàn cổng USB) | 1 | Chỉ nhận **1 cell / nhiều cell song song** (`3.0–4.2 V`). Ngõ ra `5 V` cấp cho ESP32-S3 + MAX98357A. |
| 7 | **Dây đồng câu mạch 0.1 mm** 1 lõi (combo 3 cuộn) | 1 | **Chỉ dùng câu tín hiệu mảnh / sửa mạch.** Không dùng cho dây nguồn hay dây loa. |
| 8 | **Bộ 15 món mỏ hàn thiếc chỉnh nhiệt Shengbo CXQ2032 60 W 220 V** | 1 | Dụng cụ hàn chân header, cổng USB mạch sạc, dây pin. |

### 2.1. ⚠️ Còn thiếu (cần mua thêm)

| Linh kiện | Lý do |
| :--- | :--- |
| **Mạch khuếch đại âm thanh I2S `MAX98357A`** (x1) | GPIO ESP32-S3 chỉ chịu ~`20–40 mA` ở `3.3 V`; loa `8 Ω 2 W` cần dòng hàng trăm mA và tín hiệu analog. **Nối thẳng loa vào GPIO sẽ hỏng chân/chip** và không ra tiếng. MAX98357A nhận I2S số và đẩy loa `3.2 W @ 4 Ω` / ~`1.8 W @ 8 Ω` ở `5 V`. |
| Dây điện **22–24 AWG** (đỏ/đen) | Cho đường pin → mạch sạc → `5V`/`GND` và dây loa. |
| Đế/hộp pin 16340 kép hoặc kẹp pin + băng keo cách điện | Giữ 2 viên song song chắc chắn. |
| *(Tùy chọn)* Nút nhấn, công tắc nguồn trượt | Nút "nói chuyện"/đánh thức, công tắc ngắt pin. |

---

## 3. Các quy tắc an toàn bắt buộc

> [!WARNING]
> **1. Không nối loa 8 Ω 2 W trực tiếp vào GPIO ESP32-S3.** Luôn qua `MAX98357A` (hoặc mạch khuếch đại tương đương).
>
> **2. Ghép 2 viên 16340 SONG SONG, KHÔNG nối tiếp.** Mạch sạc xả `5 V 2 A` là loại **1S (3.7 V)**: nối tiếp thành `7.4 V` sẽ **cháy mạch sạc**.
> * Nối `+` với `+`, `−` với `−`, rồi đưa vào pad `B+` / `B−` của mạch sạc.
> * **Trước khi ghép**, đo 2 viên bằng đồng hồ: chênh lệch phải **< 0.1 V** (nên sạc đầy riêng từng viên tới `4.2 V`). Chênh áp lớn sẽ gây dòng cân bằng rất lớn giữa 2 cell.
> * Dùng 2 viên cùng loại, cùng dung lượng, cùng độ cũ.
>
> **3. Dây đồng 0.1 mm chỉ dùng cho tín hiệu.** Không dùng cho dây nguồn pin, `5V`, `GND` chính hay dây loa — tiết diện quá nhỏ gây sụt áp, nóng và đứt. Dùng dây 22–24 AWG.
>
> **4. Tránh trùng chân GPIO với camera OV2640, PSRAM và Flash** (xem bảng mục 4). Gán nhầm chân camera cho màn/micro sẽ làm camera hoặc thiết bị kia không chạy, thậm chí lỗi khởi động.
>
> **5. INMP441 chỉ cấp 3.3 V.** Không cấp `5 V` vào `Vdd`.

---

## 4. Phân bổ GPIO trên ESP32-S3-CAM N16R8

### 4.1. Chân đã bị chiếm — KHÔNG dùng cho ngoại vi khác

| Nhóm | GPIO | Ghi chú |
| :--- | :--- | :--- |
| Camera OV2640 (DVP) | `4` (SIOD), `5` (SIOC), `6` (VSYNC), `7` (HREF), `8`, `9`, `10`, `11`, `12`, `16`, `17`, `18` (Y2–Y9), `13` (PCLK), `15` (XCLK) | Theo sơ đồ phổ biến của bo ESP32-S3-CAM (giống `CAMERA_MODEL_ESP32S3_EYE`). **Phải đối chiếu lại sơ đồ chân in trên bo thật.** |
| Flash SPI | `26–32` | Không đưa ra header / không dùng |
| PSRAM Octal (bản R8) | `35`, `36`, `37` | Không dùng |
| USB native | `19` (D−), `20` (D+) | Dùng cho nạp/Debug qua cổng USB |
| UART0 | `43` (TX), `44` (RX) | Nạp/Serial qua chip USB-UART (nếu bo có) |
| Strapping | `0` (BOOT), `3`, `45`, `46` | Hạn chế dùng; `GPIO0` là nút BOOT |

### 4.2. Đề xuất đấu nối ban đầu (chưa test trên phần cứng)

> [!IMPORTANT]
> Bảng dưới là **phương án đề xuất** chọn từ các chân còn trống (`1, 14, 21, 38–42, 47, 48`). Trước khi hàn, kiểm tra silkscreen bo của bạn: nếu bo có **khe thẻ TF** thì `38/39/40` trùng với thẻ nhớ (không dùng thẻ cùng lúc); nếu bo có **LED RGB ở `GPIO48`** hoặc LED ở `GPIO2` thì đổi chân tương ứng.

| Thiết bị | Chân thiết bị | GPIO ESP32-S3 | Ghi chú |
| :--- | :--- | :--- | :--- |
| **ST7789 1.54"** | `VCC` | `3V3` | Bo có LDO `W206-3.3` nên cũng có thể cấp `5V`; logic vẫn 3.3 V |
| | `GND` | `GND` | |
| | `SCL` | `GPIO21` | SPI SCLK (SPI2 qua GPIO matrix, tối đa ~`40 MHz`) |
| | `SDA` | `GPIO47` | SPI MOSI |
| | `RES` | `GPIO48` | Reset |
| | `DC` | `GPIO14` | Data/Command |
| | `CS` | `GND` | Màn là thiết bị SPI duy nhất → kéo thấp cố định (hoặc gán 1 GPIO trống nếu cần) |
| | `BLK` | `3V3` | Đèn nền luôn sáng (hoặc gán GPIO để PWM độ sáng) |
| **INMP441** | `Vdd` | `3V3` | **Không cấp 5 V** |
| | `GND` | `GND` | |
| | `SCK` | `GPIO41` | I2S BCLK (micro) |
| | `WS` | `GPIO42` | I2S LRCLK (micro) |
| | `SD` | `GPIO40` | I2S DATA IN |
| | `L/R` | `GND` | Kênh trái |
| **MAX98357A** *(chưa có)* | `VIN` | `5V` (ngõ ra mạch sạc) | Cấp 5 V cho công suất loa lớn hơn |
| | `GND` | `GND` | |
| | `BCLK` | `GPIO39` | I2S BCLK (loa) |
| | `LRC` | `GPIO38` | I2S LRCLK (loa) |
| | `DIN` | `GPIO1` | I2S DATA OUT |
| | `SD` / `GAIN` | để trống | Mặc định bật, gain `9 dB` |
| | `+` / `−` | Loa 8 Ω 2 W | Dây 22–24 AWG |

### 4.3. Sơ đồ nguồn

```text
[16340 #1] ─┐ (+ nối +, − nối −)          ┌──> 5V  ESP32-S3-CAM (LDO trên bo -> 3V3)
            ├──> B+/B−  Mạch sạc xả 5V 2A ─┤
[16340 #2] ─┘          (Type-C để sạc)     └──> VIN MAX98357A ──> Loa 8Ω 2W
                                                  3V3 (từ ESP32) ──> INMP441, logic ST7789
```

* Mọi `GND` nối chung.
* Mạch sạc là bản **chưa hàn cổng USB ra**: hàn dây 22–24 AWG trực tiếp từ pad `OUT+ / OUT−` (5 V) sang bo ESP32-S3.
* Khi cắm USB nạp code vào ESP32-S3, **ngắt đường 5 V từ mạch sạc** (hoặc dùng diode/công tắc) để tránh 2 nguồn 5 V đẩy ngược nhau.

---

## 5. Firmware & công cụ

* **Xiaozhi AI:** [`78/xiaozhi-esp32`](https://github.com/78/xiaozhi-esp32) — build bằng **ESP-IDF 5.x** (`idf.py set-target esp32s3`), chọn cấu hình bo kiểu breadboard + LCD rồi sửa chân trong `config.h` cho khớp bảng mục 4.2; hoặc dùng công cụ web-flash của cộng đồng để thử nhanh.
* **Test từng khối riêng trước khi nạp Xiaozhi** (Arduino IDE + core `esp32` của Espressif, chọn board `ESP32S3 Dev Module`, `Flash Size 16MB`, `PSRAM: OPI PSRAM`):
  1. ST7789: `Adafruit ST7735 and ST7789` hoặc `TFT_eSPI` với Hardware SPI `40 MHz`.
  2. INMP441: driver I2S của ESP-IDF (`driver/i2s_std.h`), in mức âm lượng ra Serial.
  3. MAX98357A + loa: phát sóng sin `1 kHz`.
  4. Camera OV2640: ví dụ `CameraWebServer` (model ESP32-S3 tương ứng bo).

Nhật ký chi tiết: xem [NHAT_KY_TIEN_DO.md](NHAT_KY_TIEN_DO.md).
