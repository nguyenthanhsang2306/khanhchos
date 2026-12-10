# Hướng dẫn đấu nối & chạy thử: Màn hình `154TFT-SPI-ST7789 ver:1.1` trên Arduino UNO R3 (kèm lưu ý micro I2S `CU212906`)

Tài liệu này hướng dẫn kiểm tra màn hình **`154TFT-SPI-ST7789 ver:1.1`** trên **Arduino UNO R3**, đồng thời giải thích lý do **không đấu chung micro `CU212906` (`Vdd, GND, SD, L/R, WS, SCK`) vào UNO R3** và các hướng thay thế an toàn.

---

## 1. Cảnh báo & ghi chú về micro `CU212906` (`Vdd, GND, SD, L/R, WS, SCK`)

### 1.1. Đây là micro số MEMS chuẩn I2S (INMP441), chạy thuần `3.3V`
* Hàng chân **`Vdd, GND, SD, L/R, WS, SCK`** là chuẩn giao tiếp **I2S (Inter-IC Sound)** đặc trưng của dòng micro số **INMP441** (`CU212906` là mã lô/đóng gói in trên vỏ micro).
* **Cảnh báo nguồn:** INMP441 dùng nguồn và mức logic **`1.8V–3.3V`** (tuyệt đối tối đa `3.6V`). **KHÔNG cắm `Vdd` hay các chân tín hiệu vào nguồn `5V` của Arduino UNO R3** vì sẽ làm hỏng micro.

### 1.2. Vì sao không dùng được trên Arduino UNO R3?
1. **Không có ngoại vi I2S phần cứng:** Vi điều khiển ATmega328P trên UNO R3 chỉ có UART/SPI/I²C, không có bộ I2S.
2. **Yêu cầu xung `SCK` liên tục tốc độ cao:** Theo datasheet INMP441, chân `SCK` cần xung nhịp liên tục tối thiểu **`500 kHz`** (`0.5–3.2 MHz`, chuẩn khung `64 × f_s`); nếu xung dừng hoặc chậm hơn `500 kHz`, chip tự chuyển sang chế độ ngủ (*standby*) nên không thể đọc kiểu bit-bang chậm.
3. **Giới hạn phần cứng khác:** UNO R3 chạy logic `5V` và chỉ có `2 KB` SRAM, không đủ tài nguyên vừa phát xung I2S liên tục vừa đệm dữ liệu âm thanh 24-bit.

### 1.3. Hai hướng xử lý khuyên dùng
* **Hướng 1 — Chuyển sang bo `3.3V` có I2S phần cứng (nếu muốn giữ micro `CU212906` / INMP441):**
  * Dùng **ESP32 / ESP32-S3** hoặc **Raspberry Pi Pico (RP2040)**. Các bo này chạy logic `3.3V` nên cắm trực tiếp được **cả màn hình `154TFT-SPI-ST7789` lẫn micro `INMP441`** mà không cần mạch chuyển mức hay cầu phân áp.
  * Bảng ý nghĩa 6 chân micro để tham khảo khi chuyển sang ESP32 / RP2040:

| Chân trên micro | Chức năng I2S (INMP441) | Ghi chú đấu trên bo `3.3V` (ESP32/RP2040) |
| :--- | :--- | :--- |
| `Vdd` | Nguồn dương (`1.8V–3.3V`) | Nối chân `3.3V` (không nối `5V`) |
| `GND` | Mass (`0V`) | Nối `GND` |
| `SD` | Serial Data (ngõ ra dữ liệu âm thanh) | Nối chân `I2S_DIN` của MCU |
| `L/R` | Chọn kênh Trái/Phải | Nối `GND` = kênh Trái (Left), nối `3.3V` = kênh Phải (Right) |
| `WS` | Word Select / Frame Clock (`LRCLK`) | Nối chân `I2S_WS` của MCU |
| `SCK` | Serial Data Clock (`BCLK`, `0.5–3.2 MHz`) | Nối chân `I2S_SCK` của MCU |

* **Hướng 2 — Giữ nguyên Arduino UNO R3 (đổi sang cảm biến âm thanh 5V):**
  * Nếu bắt buộc test âm thanh trên UNO R3, hãy thay bằng module mic analog/so sánh chạy `5V` như **MAX4466**, **MAX9814** (ngõ ra Analog) hoặc **KY-037 / KY-038 (LM393)** (`AO` / `DO`).

---

## 2. Cảnh báo điện áp `3.3V` cho màn hình `154TFT-SPI-ST7789 ver:1.1` trên UNO R3

1. **Nguồn `VCC` bắt buộc nối `3.3V` của UNO R3:**
   * IC **ST7789** hoạt động ở **`3.3V`**. Chỉ nối `5V` nếu mặt sau PCB ghi rõ hỗ trợ `3.3V–5V` và có sẵn IC ổn áp 3 chân trên bo; mặc định an toàn nhất là cấp **`3.3V`**.
2. **Bảo vệ các chân SPI (`SCL`, `SDA`, `RES`, `DC`, `CS`) khỏi mức `5V` của UNO R3:**
   * UNO R3 xuất tín hiệu `5V`, còn ST7789 dùng logic `3.3V`. Nên dùng mạch chuyển mức logic `5V → 3.3V` hoặc lắp **cầu phân áp điện trở** trên mỗi đường từ UNO → TFT:
     ```text
     Chân UNO (5V) ──[ R1 ]──┬──> Chân TFT (3.3V)
                             │
                           [ R2 ]
                             │
                            GND
     ```
     * **Cặp chuẩn:** `R1 = 1 kΩ`, `R2 = 2 kΩ` (`~3.33 V`, chạy ổn định ở `#define TFT_SPI_HZ 4000000UL`) hoặc `R1 = 2.2 kΩ`, `R2 = 3.3 kΩ` (`~3.0 V`).
     * **Nếu tận dụng điện trở `10 kΩ` có sẵn trên bàn:** dùng `R1 = 10 kΩ` nối tiếp với `R2 = 20 kΩ` (ghép nối tiếp 2 con `10 kΩ` xuống `GND`), đồng thời **bắt buộc hạ `#define TFT_SPI_HZ` trong code xuống `1000000UL`**.
3. **Không dùng `LED_BUILTIN` (`D13`) khi gắn màn hình:**
   * Trên UNO R3, **`D13`** chính là chân SPI **`SCK`** (`SCL`). Sketch [test_tft_st7789.ino](file:///d:/adruino%20R3/test_tft_st7789/test_tft_st7789.ino) không điều khiển `LED_BUILTIN`.

---

## 3. Sơ đồ đấu dây `154TFT-SPI-ST7789 ver:1.1` ↔ Arduino UNO R3

Kiểm tra hàng chân trên bo màn hình của bạn thuộc loại **8 chân (có `CS`)** hay **7 chân (không có `CS`)**:

| Chân trên màn hình | Nối vào Arduino UNO R3 | Ghi chú |
| :--- | :--- | :--- |
| `GND` | `GND` | Mass chung |
| `VCC` | `3.3V` | Nguồn `3.3V` từ UNO |
| `SCL` (`SCK`) | `D13` *(qua chuyển mức / phân áp)* | Hardware SPI Clock |
| `SDA` (`MOSI`) | `D11` *(qua chuyển mức / phân áp)* | Hardware SPI Data |
| `RES` (`RST`) | `D8` *(qua chuyển mức / phân áp)* | Reset phần cứng |
| `DC` (`RS` / `A0`) | `D9` *(qua chuyển mức / phân áp)* | Chọn Data / Command |
| `CS` *(chỉ có ở bản 8 chân)* | `D10` *(qua chuyển mức / phân áp)* | Đặt `#define TFT_HAS_CS 1` (`SPI_MODE0`) |
| `BLK` (`BL` / `LED`) | `D6` *(hoặc nối thẳng `3.3V`)* | Nếu nối thẳng `3.3V` thì đặt `#define TFT_BLK -1` |

* **Lưu ý cho bản 7 chân (không có chân `CS`):**
  * Mở [test_tft_st7789.ino](file:///d:/adruino%20R3/test_tft_st7789/test_tft_st7789.ino), sửa dòng đầu cấu hình thành **`#define TFT_HAS_CS 0`**.
  * Khi `TFT_HAS_CS = 0`, code tự chuyển `TFT_CS = -1` và dùng **`SPI_MODE3`**, đồng thời giữ `D10` ở `OUTPUT HIGH` để SPI phần cứng AVR luôn chạy đúng chế độ Master.

---

## 4. Cài đặt thư viện & chạy thử

### 4.1. Cài đặt thư viện trong Arduino IDE
Mở **Arduino IDE → Library Manager** (`Ctrl+Shift+I`), cài 2 thư viện của *Adafruit*:
1. **`Adafruit GFX Library`**
2. **`Adafruit ST7735 and ST7789 Library`** — chọn **Install All** để cài kèm `Adafruit BusIO`.

Chọn Board **Arduino Uno**, đúng cổng **COM**, mở **Serial Monitor** ở **`115200 baud`**.

### 4.2. Chạy sketch [test_tft_st7789.ino](file:///d:/adruino%20R3/test_tft_st7789/test_tft_st7789.ino)
Sau khi nạp thành công:
* Màn hình quét lần lượt 5 màu toàn màn: **Đỏ → Xanh lá → Xanh dương → Trắng → Đen**.
* Tiếp theo hiển thị khung viền trắng `240×240`, 4 góc `TL / TR / BL / BR`, tiêu đề `154TFT ST7789 ver:1.1 240x240`, 6 ô màu mẫu RGB565 và bộ đếm `UP: ... s` tăng đều mỗi `0.25 s`.

### 4.3. Bảng lệnh Serial Monitor (`115200 baud`)

| Lệnh | Tác dụng |
| :--- | :--- |
| `o` | Xoay màn hình qua 4 hướng (`0 → 1 → 2 → 3`) |
| `n` | Đảo âm bản màu (`invertDisplay` ON/OFF) |
| `b` | Đổi độ sáng đèn nền `BLK` (`255 → 128 → 40`) khi dùng chân `D6` |
| `t` | Chạy lại chuỗi quét 5 màu kiểm tra điểm ảnh |
| `h` | Hiện thông số cấu hình và danh sách lệnh |

---

## 5. Xử lý sự cố thường gặp

| Hiện tượng | Nguyên nhân phổ biến | Cách khắc phục |
| :--- | :--- | :--- |
| **Màn hình sáng trắng, không hiện chữ/hình** | Sai chân `DC`/`RES`/`SCL`/`SDA`, sai `SPI_MODE`, hoặc phân áp `10 kΩ` chạy SPI quá nhanh | Kiểm tra lại dây `D8/D9/D11/D13`. Đổi thử `TFT_HAS_CS` (`1 ↔ 0`) hoặc thử `SPI_MODE0` / `SPI_MODE2` / `SPI_MODE3`. Nếu dùng cầu phân áp `10 kΩ`, hạ `TFT_SPI_HZ` xuống `1000000UL`. |
| **Màu bị đảo âm bản (đen thành trắng, đỏ thành xanh lơ)** | Một số lô panel ST7789 mặc định đảo cực `INVON` | Gõ **`n`** trên Serial Monitor, hoặc sửa mặc định `bool invertColors = true;` trong code. |
| **Hình bị lệch mép / mất một góc `240×240`** | Sai hướng xoay `rotation` | Gõ **`o`** để xoay thử `0, 1, 2, 3` rồi cập nhật `currentRotation` mặc định. |
| **Đèn nền tắt tối hoàn toàn** | Chân `BLK` chưa cấp nguồn hoặc để `-1` nhưng quên nối `3.3V` | Nối `BLK` vào `D6` (với `#define TFT_BLK 6`) hoặc nối thẳng `BLK → 3.3V`. |
