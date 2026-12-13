# Arduino UNO R3 — Xe mini dừng trước vật cản & phát hiện va chạm

Nhánh `arduino-uno-r3` chứa **toàn bộ phần Arduino UNO R3** của repo: sketch thử nghiệm, hướng dẫn đấu nối, kế hoạch dự án và nhật ký tiến độ riêng cho UNO R3.

> Nhánh liên quan:
> * `main` — mục lục tổng quan của repo.
> * [`research-framework`](https://github.com/nguyenthanhsang2306/khanhchos/tree/research-framework) — pipeline Python thu dữ liệu/huấn luyện Decision Tree + firmware xe đầy đủ cho UNO R3.
> * `esp32-s3-n16r8` — robot Xiaozhi AI trên ESP32-S3 (màn ST7789 + micro I2S INMP441 được chuyển hẳn sang đó).

---

## 1. Mục tiêu dự án

Theo [Ke_hoach_xe_Arduino_phat_hien_va_cham.docx](Ke_hoach_xe_Arduino_phat_hien_va_cham.docx):

* Xe mini **Arduino UNO R3** tự dừng khi vật cản `≤ 20 cm` (cảm biến siêu âm **HC-SR04**).
* Phát hiện va chạm bằng mô hình **Decision Tree** trên tín hiệu **MPU6050** (cửa sổ `100 ms`, `100 Hz`, bộ đệm `120 byte` trong `2 KB` SRAM).
* Thử nghiệm tầng xử lý tương tự bằng op-amp **OP07CP** (đệm điện áp + so sánh ngưỡng phần cứng).

---

## 2. Cấu trúc thư mục

```text
Khanh_beo/  (nhánh arduino-uno-r3)
├── Ke_hoach_xe_Arduino_phat_hien_va_cham.docx  # Kế hoạch gốc của dự án xe
├── NHAT_KY_TIEN_DO.md                          # Nhật ký tiến độ riêng cho UNO R3
├── README.md                                   # Tài liệu này
├── test_hcsr04/
│   └── test_hcsr04.ino                         # Test nhanh HC-SR04 (TRIG=A0, ECHO=A1)
├── uno_hcsr04_op07/
│   ├── uno_hcsr04_op07.ino                     # HC-SR04 -> PWM -> lọc RC -> OP07CP (đệm + so sánh)
│   └── HUONG_DAN_DAU_NOI.md                    # Hướng dẫn đấu nối 3 giai đoạn
└── test_tft_st7789/
    ├── test_tft_st7789.ino                     # Test màn 1.54" ST7789 240x240 trên UNO (Software SPI)
    └── HUONG_DAN_DAU_NOI.md                    # Đấu nối ST7789 qua trở hạ áp + lý do không dùng INMP441 trên UNO
```

---

## 3. Phần cứng đang dùng

| Linh kiện | Ghi chú |
| :--- | :--- |
| Arduino UNO R3 (USB-Serial **CH340**, cổng `COM17`) | Logic **5 V**, 2 KB SRAM. Driver CH340 phải hạ về bản `3.5.2019.1` (xem nhật ký). |
| Cảm biến siêu âm **HC-SR04** | `VCC→5V`, `GND→GND`, `TRIG→A0`, `ECHO→A1` |
| IC op-amp **OP07CP** (DIP-8, nhiều con) | Không rail-to-rail, cần nguồn `≥ 6 V` để chạy chuẩn |
| Điện trở `10 kΩ`, tụ `10 µF`, LED, dây jumper, breadboard | Lọc RC thông thấp cho PWM `D5/D6` |
| *(Đã test trên UNO)* Màn **1.54" ST7789 240×240 Ver:1.1** | Chạy được bằng Software SPI; dự án chính của màn này nay nằm ở nhánh `esp32-s3-n16r8` |

**Còn thiếu cho xe hoàn chỉnh:** `MPU6050`, driver `TB6612FNG`, khung xe + 2 motor + bánh, công tắc hành trình (`D3`), nút nhấn (`D4`), pin `2S 18650` + mạch sạc `TP4056`.

---

## 4. Sơ đồ chân chuẩn của xe (giữ đồng bộ mọi sketch)

| Chân UNO | Chức năng |
| :--- | :--- |
| `A0` / `A1` | HC-SR04 `TRIG` / `ECHO` |
| `A2` / `A3` | Đọc ngõ ra OP07CP #1 (đệm) / OP07CP #2 (so sánh) |
| `D5` / `D6` | PWM khoảng cách / PWM ngưỡng `20 cm` (~`2.35 V`) |
| `D3` | Công tắc hành trình (dự kiến) |
| `D4` | Nút nhấn chạy lại |
| `D13` | LED báo dừng (**không dùng khi gắn màn SPI** vì `D13 = SCK`) |

---

## 5. Cách nạp & chạy

1. Cài **Arduino IDE 2.x**, chọn Board **Arduino Uno** và cổng `COM17` (hoặc cổng CH340 tương ứng).
2. Mở sketch cần chạy:
   * [test_hcsr04/test_hcsr04.ino](test_hcsr04/test_hcsr04.ino) — kiểm tra cảm biến khoảng cách.
   * [uno_hcsr04_op07/uno_hcsr04_op07.ino](uno_hcsr04_op07/uno_hcsr04_op07.ino) — theo [HUONG_DAN_DAU_NOI.md](uno_hcsr04_op07/HUONG_DAN_DAU_NOI.md).
   * [test_tft_st7789/test_tft_st7789.ino](test_tft_st7789/test_tft_st7789.ino) — cần thư viện `Adafruit GFX Library` + `Adafruit ST7735 and ST7789 Library`, xem [HUONG_DAN_DAU_NOI.md](test_tft_st7789/HUONG_DAN_DAU_NOI.md).
3. Mở **Serial Monitor** ở `115200 baud`.

---

## 6. Lưu ý an toàn điện áp

* UNO R3 xuất logic **5 V** — mọi module 3.3 V (ST7789, INMP441, MPU6050 bản không có ổn áp) phải đi qua **chuyển mức** hoặc **cầu phân áp/trở hạn dòng**.
* Micro I2S **INMP441** **không dùng được trên UNO R3** (không có I2S phần cứng, cần `SCK ≥ 500 kHz` liên tục) → đã chuyển sang nhánh `esp32-s3-n16r8`.
* Khi cấp `OP07CP` bằng nguồn ngoài `7.4–12 V`, **không nối thẳng chân OUT vào `A2/A3`** — phải chia áp trước.

Chi tiết quá trình, sự cố và bài học: xem [NHAT_KY_TIEN_DO.md](NHAT_KY_TIEN_DO.md).
