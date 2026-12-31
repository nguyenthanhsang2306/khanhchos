# Khanh_beo — Bộ khung tổng quan kho dự án vi điều khiển

Nhánh `main` là **bộ khung sạch (mục lục tổng quan)** của repo: chỉ gồm [`README.md`](README.md), [`.gitignore`](.gitignore) và cấu hình môi trường [`.agents/environment.json`](.agents/environment.json), **không chứa mã nguồn hay tài liệu riêng** của bất kỳ vi điều khiển nào.

Toàn bộ mã nguồn firmware, sơ đồ đấu nối và nhật ký tiến độ được tách riêng theo từng nhánh vi điều khiển để không lẫn code, thư viện và mức điện áp logic.

---

## 1. Kho này gồm những gì? (Bản đồ các nhánh)

| Nhánh | Vi điều khiển / Nền tảng | Dự án & thành phần chính | Trạng thái |
| :--- | :--- | :--- | :--- |
| [`main`](https://github.com/nguyenthanhsang2306/khanhchos/tree/main) | — *(Chỉ là bộ khung)* | Chứa mục lục [`README.md`](README.md), [`.gitignore`](.gitignore) và [`.agents/environment.json`](.agents/environment.json) làm điểm xuất phát sạch cho các nhánh mới | Bộ khung chuẩn |
| [`arduino-uno-r3`](https://github.com/nguyenthanhsang2306/khanhchos/tree/arduino-uno-r3) | **Arduino UNO R3** (ATmega328P, CH340, logic `5 V`) | Xe mini dừng trước vật cản & phát hiện va chạm: cảm biến siêu âm **HC-SR04**, mạch lọc RC + op-amp **OP07CP**, test màn **ST7789 1.54"** trên UNO (Software SPI), tài liệu kế hoạch và nhật ký riêng | Đã đồng bộ trên `origin` |
| [`research-framework`](https://github.com/nguyenthanhsang2306/khanhchos/tree/research-framework) | **Arduino UNO R3 + Python** | Bộ khung nghiên cứu & pipeline ML: thu dữ liệu **MPU6050** qua Serial, sanity check, huấn luyện **Decision Tree**, xuất `collision_tree.h` và firmware xe đầy đủ (`HC-SR04` + `MPU6050` + `TB6612FNG`) | Khung đã chạy demo (đã đồng bộ trên `origin`) |
| [`esp32-s3-n16r8`](https://github.com/nguyenthanhsang2306/khanhchos/tree/esp32-s3-n16r8) | **ESP32-S3-CAM N16R8** (16 MB Flash + 8 MB PSRAM, logic `3.3 V`) | Robot **Xiaozhi AI** (`xiaozhi-esp32`): bo **ESP32-S3-CAM + OV2640**, màn **ST7789 1.54" 240×240**, micro số I2S **INMP441** (`CU212906`), loa **8 Ω 2 W** *(chờ `MAX98357A`)*, chỉ dùng nguồn **USB-UART `CH343P` 5 V** *(nhánh pin `16340` / mạch `5 V 2 A` đang khóa an toàn **`GAP-01`**)* | Đang phát triển (đã đồng bộ trên `origin`) |

> **Lưu ý đồng bộ:** Cả 4 nhánh dài hạn (`main`, `arduino-uno-r3`, `research-framework`, `esp32-s3-n16r8`) đã được đồng bộ đầy đủ trên GitHub (`origin`).

> [!CAUTION]
> **Khóa an toàn nguồn `GAP-01` (ESP32-S3-CAM N16R8 Rev A):** Theo [`hardware/bringup_checklist.md`](https://github.com/nguyenthanhsang2306/khanhchos/blob/esp32-s3-n16r8/hardware/bringup_checklist.md), Rev A **chỉ dùng nguồn USB-UART `CH343P` 5 V**. **KHÔNG** sạc hay đấu pin `16340` / mạch sạc xả `5 V 2 A` cho đến khi đóng hồ sơ an toàn `GAP-01`.

### Cấu trúc tổng thể của các nhánh

```text
Khanh_beo/
├── [main]  (bộ khung sạch — không chứa code vi điều khiển)
│   ├── README.md
│   ├── .gitignore
│   └── .agents/
│       ├── environment.json
│       └── setup_env.sh
│
├── [arduino-uno-r3]  (mã nguồn & tài liệu Arduino UNO R3)
│   ├── README.md
│   ├── NHAT_KY_TIEN_DO.md
│   ├── Ke_hoach_xe_Arduino_phat_hien_va_cham.docx
│   ├── test_hcsr04/
│   ├── uno_hcsr04_op07/
│   └── test_tft_st7789/
│
├── [research-framework]  (pipeline Python + firmware UNO R3 hoàn chỉnh)
│   ├── README.md
│   ├── main.py / collect.py / inference.py
│   ├── configs/
│   ├── docs/
│   ├── firmware/
│   └── src/
│
└── [esp32-s3-n16r8]  (Robot Xiaozhi AI trên ESP32-S3-CAM N16R8)
    ├── README.md                                  # Danh sách linh kiện, sơ đồ GPIO, khóa nguồn USB-Only Rev A (GAP-01)
    └── NHAT_KY_TIEN_DO.md                         # Nhật ký test màn ST7789, nhận diện INMP441, tiến độ phần cứng
```

---

## 2. Chuyển nhánh nhanh & tạo nhánh cho vi điều khiển mới

### 2.1. Chuyển sang nhánh chứa mã nguồn

```powershell
git switch arduino-uno-r3        # Mở code & nhật ký Arduino UNO R3
git switch research-framework    # Mở pipeline Python + firmware xe UNO R3
git switch esp32-s3-n16r8        # Mở dự án Robot Xiaozhi AI (ESP32-S3-CAM N16R8)
git switch main                  # Quay lại khung tổng quan
```

### 2.2. Tạo nhánh mới từ bộ khung `main`

Khi bắt đầu dự án trên một vi điều khiển khác (ví dụ STM32, RP2040, ESP32-C3...), tạo nhánh thẳng từ `main` để có khung sạch gồm `README.md` và `.gitignore`, không dính code cũ của UNO hay ESP32-S3:

```powershell
git switch main
git switch -c <ten-vi-dieu-khien>
```

---

## 3. Quy ước chuẩn cho mỗi nhánh vi điều khiển

1. **Tách bạch theo vi điều khiển:** Mỗi nhánh chỉ chứa mã nguồn, thư viện và tài liệu của đúng 1 họ vi điều khiển. Tuyệt đối không trộn sketch `5 V` (UNO R3) với firmware `3.3 V` (ESP32-S3).
2. **Hai file bắt buộc ở thư mục gốc mỗi nhánh:**
   * `README.md` — mô tả mục tiêu, danh sách linh kiện, bảng chân GPIO/mức điện áp logic và hướng dẫn nạp code.
   * `NHAT_KY_TIEN_DO.md` — ghi lại quá trình lắp mạch, sự cố thực nghiệm và các bước tiếp theo.
3. **An toàn phần cứng trước khi chạy:** Luôn ghi rõ điện áp hoạt động (`5 V` hay `3.3 V`), linh kiện còn thiếu và các lưu ý nguồn/chân cấm trong `README.md` trước khi đấu dây thật.
4. **Quản lý Git gọn gàng:** Commit theo từng mốc rõ ràng trên nhánh riêng; chỉ push lên `origin` khi cần sao lưu hoặc sau khi đã kiểm tra sạch sẽ.
