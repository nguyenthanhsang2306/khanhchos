# Lộ Trình Nghiên Cứu Xe Arduino UNO R3: Dừng Trước Vật Cản & Phát Hiện Va Chạm

Tài liệu này chia đồ án trong [Ke_hoach_xe_Arduino_phat_hien_va_cham.docx](Ke_hoach_xe_Arduino_phat_hien_va_cham.docx) thành **8 bài thực hành nghiên cứu tuần tự (P1 → P8)**. Ở mỗi bài đều yêu cầu **dự đoán trước khi đo**, chạy **sanity check**, ghi số liệu thực nghiệm và trả lời câu hỏi kiểm tra bản chất.

---

## Đọc trước khi bắt đầu

1. **Nguyên tắc vàng của nghiên cứu thực nghiệm:**
   * **Không sửa dữ liệu để hợp thức hóa kết quả:** mất Echo, rớt mẫu I²C, xe báo nhầm khi phanh hay qua gờ đều là dữ liệu quý để phân tích giới hạn cảm biến.
   * **Tách tập theo buổi (`session_id`):** tuyệt đối không xáo trộn ngẫu nhiên các cửa sổ trượt chồng lấp 20 ms vào cả Train và Test (sẽ gây rò rỉ dữ liệu làm Accuracy ảo). Buổi 1–3 Train, Buổi 4 Validation, Buổi 5–6 Test.
   * **Đồng bộ tuyệt đối giữa Python và UNO R3:** công thức 4 đặc trưng (`peak_decel_x`, `peak_az_dev`, `range_ax`, `peak_abs_gy`), dấu trục (`X` tiến, `Y` trái, `Z` lên) và đơn vị (`g`, `°/s`) trên PC và trong `collision_tree.h` phải khớp hoàn toàn.

---

## Giai đoạn 1 — Cảm biến khoảng cách & Mạch tương tự (Đồ đang có)

### P1 — HC-SR04 không chặn (`PCINT1`) & Khảo sát giới hạn vật lý
* **Mục tiêu:** Thay `pulseIn()` (gây treo CPU 30 ms) bằng ngắt đổi mức `PCINT1` trên `A1` (`TRIG = A0`, `ECHO = A1`), giữ nhịp `100 Hz` và chốt dừng `≤ 20 cm`.
* **Phần cứng / Dữ liệu:** Arduino UNO R3 + HC-SR04 + thước kẻ + tấm bìa cứng + mút xốp.
* **Thí nghiệm & Câu hỏi cần trả lời:**
  1. Đo tại mốc `10, 20, 30, 50 cm` vuông góc: sai số trung bình là bao nhiêu cm?
  2. Nghiêng tấm bìa `30°` và `45°`, và thay bằng mút xốp mềm: tỷ lệ mất Echo (`echo_valid = 0`) là bao nhiêu %?
  3. Tại sao không thể chỉ dựa vào HC-SR04 để phát hiện va chạm?
* **Chỉ tiêu hoàn thành:** Nhịp vòng lặp ổn định `10 ms`, có bảng số liệu so sánh tấm phẳng vs tấm nghiêng vs vật mềm.

### P2 — Mạch lọc RC & Op-Amp so sánh ngưỡng phần cứng
* **Mục tiêu:** Biến xung PWM `D5` thành điện áp DC mượt qua mạch lọc RC (`10 kΩ + 10 µF`) và dùng Op-Amp (`LM358` / `MCP6002` ở `5 V`, hoặc `OP07CP` khi có nguồn `≥ 9 V`) để bật đèn cảnh báo phần cứng tại mốc `20 cm`.
* **Phần cứng / Dữ liệu:** UNO R3 + breadboard + trở `10 kΩ` + tụ `10 µF` + Op-Amp + LED.
* **Thí nghiệm & Câu hỏi cần trả lời:**
  1. Tại sao `OP07CP` chạy nguồn `5 V` bị méo ở biên dưới/trên, trong khi nguồn `9 V` hoặc `LM358` lại chạy ổn?
  2. Hằng số thời gian `τ = R × C` với `10 kΩ` và `10 µF` là bao nhiêu ms? Độ gợn sóng còn lại là bao nhiêu V?
* **Chỉ tiêu hoàn thành:** Điện áp sau RC bám sát giá trị mục tiêu (`sai lệch < 0.05 V`) và mạch so sánh lật trạng thái dứt khoát quanh `20 cm`.

---

## Giai đoạn 2 — Cảm biến quán tính 6 trục (`MPU6050`) & Thu thập CSV

### P3 — Đọc MPU6050 ở `100 Hz` & Chuyển mức I²C
* **Mục tiêu:** Đấu `A4 (SDA)`, `A5 (SCL)` qua chuyển mức hai chiều (`5 V ↔ 3.3 V`), cấu hình dải `±8 g` / `±500 °/s`, xuất CSV `115200 baud` mà không rớt mẫu.
* **Phần cứng / Dữ liệu:** UNO R3 + MPU6050 + module chuyển mức I²C.
* **Thí nghiệm & Câu hỏi cần trả lời:**
  1. Khi xe đứng yên trên mặt phẳng: `ax, ay, az` và `gx, gy, gz` bằng bao nhiêu?
  2. Gõ nhẹ vào khung xe theo chiều tiến: dấu của `ax_g` dương hay âm? Đỉnh có chạm trần `±8 g` không?
  3. Dùng `Wire.setClock(400000)` mất bao nhiêu µs để đọc 14 byte từ MPU6050?
* **Chỉ tiêu hoàn thành:** `check_sampling_rate()` đạt trung vị `10 ms`, tỷ lệ mẫu chậm `> 15 ms` dưới `1%`.

---

## Giai đoạn 3 — Truyền động động cơ (`TB6612FNG`) & Động học phanh

### P4 — Điều khiển TB6612FNG, Short Brake & Đo quãng đường dừng
* **Mục tiêu:** Đấu `D5/D6 (PWMA/B)`, `D7–D10 (AIN/BIN)`, `D11 (STBY)` kéo xuống khi khởi động, nguồn động cơ `VM` tách riêng (chung `GND`).
* **Phần cứng / Dữ liệu:** Khung xe 2 bánh + 2 motor + TB6612FNG + nguồn pin riêng + công tắc ngắt `VM`.
* **Thí nghiệm & Câu hỏi cần trả lời:**
  1. Kiểm tra chiều quay từng bánh khi kê bánh lên không chạm đất.
  2. Ở 2 mức tốc độ thấp (`PWM_LOW_1`, `PWM_LOW_2`), từ lúc ra lệnh `short brake` đến khi xe đứng hẳn mất quãng đường bao nhiêu cm?
  3. Cần chỉnh ngưỡng dừng HC-SR04 (mặc định `20 cm`) cộng thêm khoảng lệch mũi cản thành bao nhiêu cm để dừng `10/10` lượt không chạm?
* **Chỉ tiêu hoàn thành:** Dừng trước tấm phẳng `10/10` lượt ở cả 2 mức tốc độ; nguồn motor không làm UNO bị reset.

---

## Giai đoạn 4 — Thu thập dữ liệu chuẩn (`240 lượt`)

### P5 — Thu 6 buổi × 4 tình huống (`normal`, `brake`, `bump`, `collision`)
* **Mục tiêu:** Thu đủ 6 buổi độc lập (`40 lượt/buổi` = `240 lượt`, mỗi lượt `3–5 giây`), tắt lệnh dừng khoảng cách khi thu để ghi trọn xung va chạm, gắn công tắc cản trước (`D3`) làm mốc ground-truth.
* **Phần cứng / Dữ liệu:** Xe hoàn chỉnh + `collect.py` + công tắc cản `D3`.
* **Thí nghiệm & Câu hỏi cần trả lời:**
  1. Đặc trưng dạng sóng khác nhau giữa `brake` (phanh gấp), `bump` (qua gờ) và `collision` (va chạm vật mềm) là gì?
  2. Tại sao phải loại bỏ dữ liệu **sau lệnh phanh/cắt nguồn** trên lượt `collision` khỏi tập huấn luyện đặc trưng va chạm?
* **Chỉ tiêu hoàn thành:** Đủ `120` Train (Buổi 1–3), `40` Val (Buổi 4), `80` Test (Buổi 5–6 gồm `20` collision + `60` non-collision), vượt qua mọi bài kiểm tra trong `src/sanity_check.py`.

---

## Giai đoạn 5 — Mô hình hóa, Tối ưu ngưỡng & Xuất mã nhúng UNO R3

### P6 — Baseline ngưỡng `ax` vs `DecisionTreeClassifier` & Đối chiếu UNO R3
* **Mục tiêu:** So sánh phương pháp đối chứng (ngưỡng đơn `peak_decel_x`) với cây quyết định (`max_depth` 2–4, `min_samples_leaf` 3–8) trên tập Validation, đánh giá 1 lần trên tập Test theo từng sự kiện (`event-level`), xuất `collision_tree.h`.
* **Phần cứng / Dữ liệu:** `main.py`, `inference.py`, UNO R3 (2 KB SRAM).
* **Thí nghiệm & Câu hỏi cần trả lời:**
  1. Cây quyết định giảm được bao nhiêu ca báo nhầm ở tình huống `brake` và `bump` so với ngưỡng đơn `peak_decel_x`?
  2. Bộ đệm `10 × 6 × int16_t` tốn đúng `120 byte` trên tổng `2048 byte` SRAM; file biên dịch thực tế chiếm bao nhiêu % SRAM?
  3. Khi chạy cùng đoạn mẫu test vector, kết quả dự đoán trên UNO R3 có trùng 100% với Python không?
* **Chỉ tiêu hoàn thành:** Tập Test đạt `≥ 18/20` lượt phát hiện trong `[0, 150] ms` sau mốc cản và `≤ 6/60` lượt báo nhầm.

---

## Giai đoạn 6 — Tích hợp thực địa & Mở rộng Deep Learning

### P7 — Demo tích hợp chạy độc lập bằng pin dự phòng
* **Mục tiêu:** Bật đồng thời rule khoảng cách HC-SR04 (`≤ ngưỡng`) và cây quyết định IMU trên UNO R3, chạy độc lập không cắm máy tính, kiểm thử chốt dừng, LED `D13` và nút chạy lại `D4`.
* **Thí nghiệm & Câu hỏi cần trả lời:**
  1. Độ trễ trung vị và độ trễ lớn nhất từ lúc cản chạm tới lúc ra lệnh `short brake` là bao nhiêu ms?
  2. Ghi log `stop_reason`: những lượt nào dừng do HC-SR04, lượt nào do cây IMU (ví dụ vật cản mềm/nghiêng góc)?
* **Chỉ tiêu hoàn thành:** Đạt đủ bảng chỉ tiêu kiểm thử trong kế hoạch và quay video demo.

### P8 — Mở rộng Deep Learning (`CNN 1D + GRU`) & Dữ liệu công khai (`VZCrash`, `Indoor Surface`)
* **Mục tiêu:** Huấn luyện mạng `CNN 1D + GRU` trên máy tính từ chuỗi 6 kênh IMU thô (không trích đặc trưng thủ công), so sánh công bằng với Decision Tree trên cùng 80 lượt Test của xe, đồng thời thử riêng trên 2 bộ dữ liệu công khai (`VZCrash` trên Hugging Face và `Indoor Surface Classification` trên Mendeley Data — giữ kết quả tách biệt, tuân thủ giấy phép `CC BY-NC 4.0`).
* **Thí nghiệm & Câu hỏi cần trả lời:**
  1. `CNN 1D + GRU` cải thiện F1/báo nhầm bao nhiêu so với Decision Tree, nhưng đổi lại độ trễ cửa sổ và chi phí tính toán tăng lên thế nào?
  2. Vì sao không gộp trực tiếp dữ liệu ô tô thật (`VZCrash`) vào để train chung với xe mini mà phải đánh giá tách riêng?
* **Chỉ tiêu hoàn thành:** Bảng so sánh đối chứng Decision Tree vs CNN1D+GRU và báo cáo thử nghiệm riêng trên dữ liệu công khai.

---

## Theo dõi tiến độ

| Bài | Nội dung | Trạng thái | Nhánh Git | Ghi chú |
| :--- | :--- | :--- | :--- | :--- |
| P1 | HC-SR04 không chặn & khảo sát sai số | `[ ]` | `p1-hcsr04` | Đã test được `pulseIn` |
| P2 | Lọc RC & Op-Amp (`LM358` / `OP07CP`) | `[ ]` | `p2-opamp` | Cần làm phẳng RC `10 kΩ + 10 µF` |
| P3 | MPU6050 `100 Hz` & CSV `115200 baud` | `[ ]` | `p3-mpu6050` | Chờ linh kiện |
| P4 | TB6612FNG, short brake & quãng đường dừng | `[ ]` | `p4-motor` | Chờ linh kiện |
| P5 | Thu `240` lượt (`6 buổi × 4 tình huống`) | `[ ]` | `p5-dataset` | Tạm chạy trước với `demo-synthetic` |
| P6 | Baseline vs Decision Tree & `collision_tree.h` | `[ ]` | `p6-tree` | Đã có sẵn pipeline chạy được ngay |
| P7 | Tích hợp xe chạy độc lập & test chỉ tiêu | `[ ]` | `p7-demo` | — |
| P8 | Mở rộng `CNN 1D + GRU` & `VZCrash` | `[ ]` | `p8-dl` | — |
