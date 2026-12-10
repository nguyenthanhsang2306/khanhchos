# Hướng dẫn đấu nối & chạy thử: Màn hình `154TFT-SPI-ST7789 ver:1.1` + Cảm biến âm thanh `CU212906`

Tài liệu này hướng dẫn kiểm tra từng linh kiện rồi ghép chạy chung trên **Arduino UNO R3** theo quy trình cuốn chiếu 3 bước, tránh xung đột chân SPI và bảo vệ mức logic `3.3V` cho màn hình.

---

## 1. Cảnh báo điện áp `3.3V` cho màn hình `154TFT-SPI-ST7789 ver:1.1`

1. **Nguồn `VCC` bắt buộc nối `3.3V` của UNO R3:**
   * IC điều khiển **ST7789** hoạt động ở mức **`3.3V`**. Chỉ nối `5V` nếu mặt sau PCB màn hình ghi rõ hỗ trợ `3.3V–5V` và có IC ổn áp 3 chân (`662K` / `XC6206`) trên bo. Mặc định an toàn nhất là cấp **`3.3V`**.
2. **Bảo vệ các chân tín hiệu SPI (`SCL`, `SDA`, `RES`, `DC`, `CS`) khỏi mức `5V` của UNO R3:**
   * Arduino UNO R3 xuất tín hiệu số ở mức `5V`, còn ST7789 dùng logic `3.3V`. Cắm trực tiếp `5V` kéo dài có thể gây nhiễu hiển thị hoặc làm hỏng IC màn hình.
   * **Cách 1 (Khuyên dùng):** Dùng mạch chuyển mức logic 2 chiều/1 chiều `5V ↔ 3.3V` cho 5 đường `SCL`, `SDA`, `RES`, `DC`, `CS`.
   * **Cách 2 (Cầu phân áp điện trở trên từng đường tín hiệu từ UNO → TFT):**
     ```text
     Chân UNO (5V) ──[ R1 ]──┬──> Chân TFT (3.3V)
                             │
                           [ R2 ]
                             │
                            GND
     ```
     * Chọn cặp **`R1 = 1 kΩ`**, **`R2 = 2 kΩ`** (cho `~3.33 V`, chạy ổn định ở `TFT_SPI_HZ = 4000000UL`) hoặc **`R1 = 2.2 kΩ`**, **`R2 = 3.3 kΩ`** (`~3.0 V`).
     * **Nếu tận dụng điện trở `10 kΩ` có sẵn trên bàn:** Dùng **`R1 = 10 kΩ`** nối tiếp với **`R2 = 20 kΩ`** (ghép nối tiếp 2 con `10 kΩ` xuống `GND`, cho `~3.33 V`), đồng thời **bắt buộc hạ `#define TFT_SPI_HZ` trong code từ `4000000UL` xuống `1000000UL`** để sườn xung không bị bo tròn bởi tụ ký sinh.
3. **Không dùng `LED_BUILTIN` (`D13`) khi nối màn hình:**
   * Trên Arduino UNO R3, chân **`D13`** chính là chân xung đồng hồ SPI phần cứng **`SCK`** nối vào `SCL` của màn hình. Cả hai sketch có màn hình đều đã tắt hoàn toàn việc điều khiển `LED_BUILTIN`.

---

## 2. Sơ đồ đấu dây chi tiết

### 2.1. Màn hình `154TFT-SPI-ST7789 ver:1.1` (240×240, SPI)

Kiểm tra hàng chân hàn trên bo màn hình của bạn thuộc loại **8 chân (có `CS`)** hay **7 chân (không có `CS`)**:

| Chân trên màn hình | Nối vào Arduino UNO R3 | Ghi chú |
| :--- | :--- | :--- |
| `GND` | `GND` | Mass chung toàn mạch |
| `VCC` | `3.3V` | Nguồn `3.3V` từ UNO (xem mục 1) |
| `SCL` (SCK) | `D13` *(qua chuyển mức / phân áp)* | Hardware SPI Clock |
| `SDA` (MOSI) | `D11` *(qua chuyển mức / phân áp)* | Hardware SPI Data |
| `RES` (RST) | `D8` *(qua chuyển mức / phân áp)* | Reset phần cứng |
| `DC` (RS / A0) | `D9` *(qua chuyển mức / phân áp)* | Chọn Data / Command |
| `CS` *(chỉ có ở bản 8 chân)* | `D10` *(qua chuyển mức / phân áp)* | Đặt `#define TFT_HAS_CS 1` (`SPI_MODE0`) |
| `BLK` (BL / LED) | `D6` *(hoặc nối thẳng `3.3V`)* | Nếu nối thẳng `3.3V` thì đặt `#define TFT_BLK -1` |

* **Lưu ý cho bản 7 chân (không có chân `CS`):**
  * Trong [test_tft_st7789.ino](file:///d:/adruino%20R3/test_tft_st7789/test_tft_st7789.ino) và [uno_tft_sound_test.ino](file:///d:/adruino%20R3/uno_tft_sound_test/uno_tft_sound_test.ino), đổi dòng đầu file từ `#define TFT_HAS_CS 1` thành **`#define TFT_HAS_CS 0`**.
  * Khi `TFT_HAS_CS = 0`, code tự chuyển `TFT_CS = -1` và dùng **`SPI_MODE3`** (đặc trưng của các module ST7789 7 chân không chân CS). Chân `D10` vẫn được giữ ở `OUTPUT HIGH` trong `setup()` để SPI phần cứng AVR luôn chạy đúng chế độ Master.

### 2.2. Cảm biến âm thanh `CU212906`

Các module cảm biến âm thanh (dạng `LM393` / `KY-037` / `KY-038` hoặc bo 3–4 chân tương đương) thường có một trong hai kiểu chân sau:

* **Loại 4 chân** *(ví dụ ghi `AO / G / + / DO` hoặc `VCC / GND / DO / AO`)*:

| Chân cảm biến | Nối vào UNO R3 | Ghi chú |
| :--- | :--- | :--- |
| `VCC` / `+` | `5V` | Nếu bo ghi `3.3V` thì cắm `3.3V` |
| `GND` / `G` | `GND` | Mass chung với UNO và màn hình |
| `AO` | `A0` | Ngõ ra tương tự (đo biên độ `P2P`) |
| `DO` | `D2` | Ngõ ra số so sánh ngưỡng (đèn báo trên mạch) |

* **Loại 3 chân** *(chỉ có `VCC`, `GND`, `OUT` hoặc `DO`)*:
  * Nối `VCC → 5V`, `GND → GND`, `OUT/DO → D2`. Bỏ trống `A0` (khi đọc `A0` thả nổi có thể dao động nhẹ, hãy theo dõi cột `DO` và `TRIG`).
* **Chỉnh chiết áp xanh trên cảm biến:**
  * Dùng tua-vít nhỏ xoay chậm chiết áp xanh trên bo `CU212906` khi môi trường yên tĩnh đến đúng điểm **đèn LED báo ngưỡng trên cảm biến vừa tắt hẳn**, rồi vỗ tay kiểm tra để đèn nháy sáng theo từng tiếng động.

---

## 3. Cài đặt thư viện trong Arduino IDE

Mở **Arduino IDE → Library Manager** (biểu tượng chồng sách bên trái hoặc `Ctrl+Shift+I`), tìm và cài 2 thư viện sau:

1. **`Adafruit GFX Library`** (tác giả *Adafruit*)
2. **`Adafruit ST7735 and ST7789 Library`** (tác giả *Adafruit*) — khi hộp thoại hỏi cài các thư viện phụ thuộc (`Adafruit BusIO`), chọn **Install All**.

Chọn Board: **Arduino Uno**, cổng **COM** tương ứng, mở **Serial Monitor** ở tốc độ **`115200 baud`**.

---

## 4. Quy trình test cuốn chiếu 3 bước

### Bước 1: Test riêng cảm biến âm thanh `CU212906` (chưa cắm màn hình)
1. Đấu cảm biến âm thanh vào UNO R3 (`VCC → 5V`, `GND → GND`, `AO → A0`, `DO → D2`).
2. Nạp sketch [test_sound_cu212906.ino](file:///d:/adruino%20R3/test_sound_cu212906/test_sound_cu212906.ino).
3. Mở **Serial Monitor** (`115200 baud`):
   * Lúc yên tĩnh: `p2p` thấp (thường `< 20–40`), `DO: YEN`.
   * Vỗ tay / nói gần micro: `p2p` tăng vọt, `DO` chuyển `KICH`, biến `TRIG` tăng và **LED `D13` trên UNO nháy sáng**.
   * Nếu lúc yên tĩnh `DO` luôn báo `KICH` và lúc vỗ tay lại tắt: gõ **`i`** + Enter để đảo cực kích (`Active-LOW` ↔ `Active-HIGH`), hoặc vặn lại chiết áp xanh trên cảm biến.
   * Có thể gõ **`p`** + Enter rồi mở **Tools → Serial Plotter** (`115200 baud`) để xem dạng sóng `ao_p2p`, `ao_raw`, `do_trig`.

### Bước 2: Test riêng màn hình `154TFT-SPI-ST7789 ver:1.1`
1. Tháo tạm dây `D13` nếu đang thử riêng hoặc nối màn hình đúng theo mục **2.1** (chọn `TFT_HAS_CS` là `1` hoặc `0` cho khớp bản 8/7 chân).
2. Nạp sketch [test_tft_st7789.ino](file:///d:/adruino%20R3/test_tft_st7789/test_tft_st7789.ino).
3. Quan sát kết quả trên màn hình:
   * Màn hình quét lần lượt 5 màu toàn màn: **Đỏ → Xanh lá → Xanh dương → Trắng → Đen**.
   * Sau đó hiện khung viền trắng sát mép `240×240`, 4 góc `TL / TR / BL / BR`, chữ `154TFT ST7789 ver:1.1 240x240`, 6 ô màu mẫu và bộ đếm `UP: ... s` nhảy đều mỗi `0.25 s`.
   * Gõ **`o`** để xoay 4 hướng, **`n`** nếu màu bị đảo âm bản (đen thành trắng, đỏ thành xanh lơ), **`b`** để thử 3 mức sáng đèn nền `BLK`.

### Bước 3: Test kết hợp màn hình ST7789 + cảm biến âm thanh `CU212906`
1. Đấu cả màn hình (mục **2.1**) lẫn cảm biến âm thanh (mục **2.2**) vào UNO R3.
2. Nạp sketch [uno_tft_sound_test.ino](file:///d:/adruino%20R3/uno_tft_sound_test/uno_tft_sound_test.ino). *(Nhớ giữ nguyên giá trị `TFT_HAS_CS`, `TFT_BLK`, `TFT_SPI_HZ` và cực `doActiveLow` bạn đã kiểm chứng ở Bước 1 & 2).*
3. Quan sát màn hình `240×240`:
   * Góc trên phải hiện nhãn **`QUIET`** (xanh lá) khi yên tĩnh và nháy **`SOUND!`** (đỏ) khi vỗ tay hoặc `P2P ≥ 120`.
   * Thẻ thông số hiển thị `P2P`, `PK` (đỉnh lớn nhất), giá trị thô `AO`, trạng thái `D` (`0`/`1`) và bộ đếm số lần kích `#TRIG`.
   * Thanh VU ngang có vạch trắng giữ đỉnh (*peak-hold*) rơi chậm, phía dưới là đồ thị cột cuộn theo thời gian thực kèm đường ngưỡng nét đứt.

---

## 5. Bảng lệnh Serial Monitor (`115200 baud`)

| Lệnh | `test_sound_cu212906` | `test_tft_st7789` | `uno_tft_sound_test` |
| :--- | :--- | :--- | :--- |
| `h` | Hiện hướng dẫn | Hiện hướng dẫn | Hiện hướng dẫn |
| `r` | Reset `peak` & `TRIG` | — | Reset `peak`, `TRIG` & đồ thị |
| `i` | Đảo cực `DO` (HIGH/LOW) | — | Đảo cực `DO` (HIGH/LOW) |
| `p` | Đổi chế độ Monitor ↔ Plotter | — | — |
| `o` | — | Xoay màn hình (`0..3`) | Xoay màn hình (`0..3`) |
| `n` | — | Đảo âm bản màu | Đảo âm bản màu |
| `b` | — | Đổi độ sáng `BLK` (`255/128/40`) | — |
| `t` | — | Quét lại 5 màu test | — |

---

## 6. Xử lý sự cố thường gặp

| Hiện tượng | Nguyên nhân phổ biến | Cách khắc phục |
| :--- | :--- | :--- |
| **Màn hình sáng đèn trắng xóa, không có chữ** | Sai chân `DC`/`RES`/`SCL`/`SDA`, sai `SPI_MODE`, hoặc dây cầu phân áp `10 kΩ` chạy quá nhanh | Kiểm tra lại dây `D8/D9/D11/D13`. Đổi thử `TFT_HAS_CS` (`1 ↔ 0`) hoặc đổi `SPI_MODE0 ↔ SPI_MODE3` / `SPI_MODE2`. Nếu dùng điện trở `10 kΩ`, hạ `TFT_SPI_HZ` xuống `1000000UL`. |
| **Màu bị đảo âm bản (nền đen thành trắng, đỏ thành xanh lơ)** | Một số lô panel `ST7789` mặc định bật/tắt `INVON` ngược nhau | Gõ phím **`n`** trên Serial Monitor, hoặc đặt `bool invertColors = true;` ở đầu file. |
| **Hình bị lệch mép / mất một góc `240×240`** | Đang chọn sai `rotation` | Gõ **`o`** để xoay thử `0, 1, 2, 3` rồi cập nhật `currentRotation` mặc định trong code. |
| **`DO` kẹt mãi ở `1` (`KICH`) hoặc `0` (`YEN`)** | Chiết áp trên cảm biến vặn quá tay hoặc ngược cực kích | Vặn chiết áp xanh chậm đến biên vừa tắt đèn LED trên mạch cảm biến; nếu logic ngược, gõ **`i`** trên Serial Monitor. |
| **`AO` đứng yên quanh `512` hoặc không đổi khi nói** | Hở chân `AO`, hoặc bo cảm biến là loại 3 chân không có ngõ `AO` | Kiểm tra dây `AO → A0` (nếu bo chỉ có 3 chân thì dùng tín hiệu `DO → D2` và điều chỉnh ngưỡng bằng chiết áp). |
