# Khanh_beo — Kho dự án vi điều khiển (bộ khung tổng quan)

Nhánh `main` là **bộ khung tổng quan / mục lục** của repo. Mỗi vi điều khiển (hoặc mảng nghiên cứu) được tách thành **một nhánh riêng**, có `README.md` và `NHAT_KY_TIEN_DO.md` độc lập để không lẫn code, sơ đồ chân và linh kiện giữa các bo.

---

## 1. Bản đồ các nhánh

| Nhánh | Vi điều khiển / Mảng | Nội dung chính | Trạng thái |
| :--- | :--- | :--- | :--- |
| [`main`](https://github.com/nguyenthanhsang2306/khanhchos/tree/main) | — (bộ khung) | Mục lục này + bản chụp ban đầu của dự án Arduino UNO R3 | Ổn định |
| `arduino-uno-r3` | **Arduino UNO R3** (ATmega328P, CH340) | Xe mini dừng trước vật cản HC-SR04 + OP07CP, test màn ST7789 trên UNO, kế hoạch xe phát hiện va chạm | Đang phát triển (cục bộ) |
| [`research-framework`](https://github.com/nguyenthanhsang2306/khanhchos/tree/research-framework) | Arduino UNO R3 + Python | Pipeline thu dữ liệu MPU6050, sanity check, huấn luyện Decision Tree, xuất `collision_tree.h` | Khung đã chạy demo |
| `esp32-s3-n16r8` | **ESP32-S3-CAM N16R8** (16 MB Flash + 8 MB PSRAM, OV2640) | Robot **Xiaozhi AI** (`xiaozhi-esp32`): màn ST7789 1.54", micro I2S INMP441, loa 8 Ω 2 W, nguồn pin 16340 | Đang gom linh kiện (cục bộ) |

> Các nhánh `arduino-uno-r3` và `esp32-s3-n16r8` hiện mới nằm ở máy cục bộ, chưa push lên GitHub.

---

## 2. Chuyển nhanh giữa các nhánh

```powershell
git switch arduino-uno-r3        # Dự án xe Arduino UNO R3
git switch research-framework    # Bộ khung nghiên cứu Python + firmware UNO R3
git switch esp32-s3-n16r8        # Robot Xiaozhi AI trên ESP32-S3-CAM N16R8
git switch main                  # Quay về mục lục
```

---

## 3. Quy ước chung cho mọi nhánh vi điều khiển

1. Mỗi nhánh **chỉ chứa code/tài liệu của đúng 1 họ vi điều khiển**. Không trộn sketch UNO (5 V) với firmware ESP32-S3 (3.3 V).
2. Mỗi nhánh có tối thiểu:
   * `README.md` — mô tả dự án, danh sách linh kiện, sơ đồ chân, cách build/nạp.
   * `NHAT_KY_TIEN_DO.md` — nhật ký tiến độ, sự cố phần cứng & bài học thực nghiệm.
3. Ghi rõ **mức điện áp logic** (5 V hay 3.3 V) trước mọi bảng đấu dây.
4. Commit nhỏ, thông điệp rõ ràng; chỉ push khi đã kiểm tra trên phần cứng thật.

---

## 4. Nội dung đang có trên `main`

Các file dưới đây là **bản chụp ban đầu** của dự án Arduino UNO R3 (giữ nguyên để tham chiếu lịch sử). Bản cập nhật mới nhất nằm trên nhánh `arduino-uno-r3`.

* [`Ke_hoach_xe_Arduino_phat_hien_va_cham.docx`](Ke_hoach_xe_Arduino_phat_hien_va_cham.docx)
* [`NHAT_KY_TIEN_DO.md`](NHAT_KY_TIEN_DO.md)
* [`test_hcsr04/`](test_hcsr04/)
* [`uno_hcsr04_op07/`](uno_hcsr04_op07/)
