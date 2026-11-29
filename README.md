# Khung Nghiên Cứu Xe Arduino UNO R3: Dừng Trước Vật Cản & Phát Hiện Va Chạm

Bộ khung chuẩn hóa quy trình thí nghiệm, thu thập dữ liệu, kiểm chứng tính hợp lệ (sanity check), huấn luyện mô hình và xuất mã C nhúng lên **Arduino UNO R3** (2 KB SRAM), tham khảo cấu trúc từ `xauskeleton/DL_Training` và bám sát [Ke_hoach_xe_Arduino_phat_hien_va_cham.docx](docs/Ke_hoach_xe_Arduino_phat_hien_va_cham.docx).

---

## 1. Cấu trúc thư mục chuẩn trên `research-framework`

```text
adruino R3/
├── configs/
│   └── default.yaml                      # Cấu hình serial, cửa sổ 100 ms, chia buổi, lưới tham số
├── docs/
│   ├── Ke_hoach_xe_Arduino_phat_hien_va_cham.docx
│   ├── NHAT_KY_TIEN_DO.md                # Tổng hợp kỹ thuật & tiến độ đã làm tới hiện tại
│   └── lo-trinh-nghien-cuu-xe-arduino.md # Lộ trình 8 bài (P1 -> P8) kèm câu hỏi kiểm tra
├── firmware/
│   ├── car_collector_demo/
│   │   ├── car_collector_demo.ino        # Firmware đầy đủ UNO R3 (HC-SR04 + MPU6050 + TB6612FNG + cây)
│   │   └── collision_tree.h              # Header C++ tự sinh từ pipeline Python
│   ├── test_hcsr04/                      # Sketch test nhanh HC-SR04
│   └── uno_hcsr04_op07/                  # Sketch & hướng dẫn HC-SR04 + Op-Amp
├── src/
│   ├── __init__.py
│   ├── dataset.py                        # Đọc CSV 100 Hz, trích 4 đặc trưng, chia theo session_id
│   ├── models.py                         # Baseline ngưỡng gia tốc X + DecisionTreeClassifier (+ fallback NumPy)
│   ├── engine.py                         # Đánh giá theo cửa sổ & phát lại theo sự kiện thời gian thực
│   ├── sanity_check.py                   # Kiểm tra nhịp 100 Hz, trọng lực tĩnh +1g, chống rò rỉ buổi
│   ├── export_arduino.py                 # Xuất cây thành if/else C++ & vector đối chiếu bit-exact
│   ├── visualize.py                      # Vẽ dạng sóng 4 tình huống, phân bố đặc trưng, confusion matrix
│   ├── serial_logger.py                  # Thu CSV từ UNO R3 qua cổng COM (115200 baud)
│   └── utils.py                          # Seed, YAML, JSON, tạo dữ liệu mô phỏng 6 buổi (240 lượt)
├── main.py                               # Chạy pipeline: sanity check -> train/val -> test -> xuất .h
├── collect.py                            # Ghi 1 lượt đo từ Arduino UNO R3 ra CSV + metadata.csv
├── inference.py                          # Phát lại (replay) 1 lượt CSV theo đúng nhịp 20 ms của UNO
├── requirements.txt
└── .gitignore
```

---

## 2. Cài đặt môi trường & chạy thử ngay

### 2.1. Tạo môi trường ảo `.venv` (khuyên dùng)
```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```
*(Ghi chú: riêng chế độ `--mode demo-synthetic` và `inference.py` đã hỗ trợ sẵn chỉ với `numpy`, `matplotlib`, `pyyaml` nên có thể chạy thử ngay lập tức).*

### 2.2. Các lệnh chạy nhanh
```powershell
# 1. Chạy thử toàn bộ pipeline trên dữ liệu mô phỏng 6 buổi (240 lượt):
python main.py --mode demo-synthetic

# 2. Phát lại 1 lượt va chạm theo thời gian thực như trên Arduino UNO R3:
python inference.py --csv data/synthetic/session_05_run_01_collision.csv --model outputs/models/best_tree.json

# 3. Khi có xe thật, thu 1 lượt CSV từ cổng COM17:
python collect.py --port COM17 --session 1 --run 1 --scenario normal --speed low --duration 5

# 4. Huấn luyện trên dữ liệu thật trong data/raw/:
python main.py --mode train
```

---

## 3. Quy trình tạo nhánh Git cho mỗi giai đoạn (Project)

Mỗi giai đoạn nghiên cứu trong [lo-trinh-nghien-cuu-xe-arduino.md](docs/lo-trinh-nghien-cuu-xe-arduino.md) nên phát triển hoặc ghi log thí nghiệm trên một nhánh riêng tách từ `research-framework`:

```bash
git checkout research-framework
git checkout -b p1-hcsr04
```

---

## 4. Mẫu Báo Cáo Chuẩn Cho Mỗi Branch Project

*(Khi hoàn thành mỗi bài từ P1 đến P8, điền đầy đủ các mục dưới đây)*

### 4.1. Dữ liệu & Cấu hình phần cứng
- **Phần cứng sử dụng:** (UNO R3, HC-SR04, LM358/OP07CP, MPU6050, TB6612FNG, pin...)
- **Số buổi / số lượt / cách chia Train–Val–Test (cố định theo `session_id`):**
- **Tình huống & số mẫu mỗi tình huống (`normal`, `brake`, `bump`, `collision`):**

### 4.2. Dự đoán trước khi chạy (Bắt buộc ghi trước khi chạy thí nghiệm)
| Thí nghiệm | Kết quả kỳ vọng | Lý do dự đoán | Kết quả thực tế | Giải thích chỗ lệch |
| :--- | :--- | :--- | :--- | :--- |
| Thí nghiệm 1 | | | | |

### 4.3. Checklist Sanity Check trước khi Train / Chốt cấu hình
- [ ] Tần số lấy mẫu thực tế đạt `100 Hz` (`dt_ms` trung vị `≈ 10 ms`, tỷ lệ rớt mẫu `< 1%`).
- [ ] Khi xe đứng yên: `ax ≈ 0 g`, `ay ≈ 0 g`, `az ≈ +1 g`, `gyro ≈ 0 °/s`, không cắt đỉnh `±8 g`.
- [ ] Không có rò rỉ dữ liệu giữa `Train / Val / Test` (`session_id` tách biệt hoàn toàn).
- [ ] Kiểm tra đối chiếu đặc trưng giữa Python (`dataset.py`) và C++ (`collision_tree.h`) khớp nhau.

### 4.4. Bảng kết quả thực nghiệm (tách rõ 4 tình huống)
| Mô hình / Cấu hình | Phát hiện đúng (`collision`) | Báo sớm (`< t_bumper`) | Báo nhầm `normal` | Báo nhầm `brake` | Báo nhầm `bump` | Độ trễ trung vị / max (ms) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Baseline ngưỡng `ax` | | | | | | |
| Decision Tree (chọn) | | | | | | |

### 4.5. Kết quả Replay (`inference.py`) & Chạy thật trên UNO R3 + Phân tích lỗi
- **SRAM sử dụng sau khi biên dịch (`Sketch` / `Global variables`):**
- **Số lượt dừng trước vật cản phẳng (`HC-SR04`):** `.../10`
- **Các ca báo nhầm hoặc bỏ sót và nguyên nhân vật lý:**

### 4.6. Những điều còn chưa hiểu & Trả lời câu hỏi kiểm tra
- ...
