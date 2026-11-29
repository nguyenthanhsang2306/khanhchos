# Nhật Ký Tiến Độ & Tổng Hợp Kỹ Thuật — Xe Arduino UNO R3 Phát Hiện Va Chạm

Tài liệu này tổng hợp toàn bộ quá trình hiện thực hóa, xử lý sự cố phần cứng, phân tích linh kiện/nguồn và xây dựng bộ khung nghiên cứu tính đến thời điểm hiện tại.

---

## 1. Tổng quan dự án & phần cứng hiện có

* **Mục tiêu gốc** (theo [Ke_hoach_xe_Arduino_phat_hien_va_cham.docx](Ke_hoach_xe_Arduino_phat_hien_va_cham.docx)): xây dựng xe mini Arduino UNO R3 tự dừng trước vật cản bằng **HC-SR04** (`≤ 20 cm`), đồng thời phát hiện va chạm bằng mô hình **Decision Tree** chạy trên tín hiệu **MPU6050** (cửa sổ `100 ms`, `100 Hz`, bộ đệm `120 byte` trên 2 KB SRAM của UNO R3).
* **Phần cứng đã có trên bàn:**
  * Arduino UNO R3 (bản dùng chip nạp USB-Serial **CH340**, nhận cổng `COM17`).
  * Cảm biến siêu âm **HC-SR04** (4 chân: `VCC`, `GND`, `TRIG`, `ECHO`).
  * Nhiều IC op-amp **`OP07CP`** (vỏ DIP-8).
  * Linh kiện phụ trên breadboard: điện trở `10 kΩ`, tụ điện `10 µF`, đèn LED, dây jumper.

---

## 2. Nhật ký xử lý phần cứng & các bài học thực nghiệm

### 2.1. Khắc phục lỗi nạp code Arduino UNO R3 (Driver CH340 trên Windows)
* **Hiện tượng gặp phải:**
  * Ban đầu Arduino IDE báo `NO PORTS DISCOVERED`, sau đó báo `Error: cannot set com-state for \\.\COM17` và `programmer is not responding: not in sync: resp=0x00` kèm `Access is denied`.
* **Nguyên nhân gốc:** Trong *Device Manager*, `USB-SERIAL CH340 (COM17)` đang chạy driver **`3.9.2024.9`** (16/09/2024) — phiên bản này có lỗi tương thích trên Windows 10/11 với chip CH340 clone. Chạy trực tiếp bộ cài trong file `.zip` cũng báo `NO FOUND *.INF!`.
* **Cách xử lý thành công:**
  1. Giải nén hoàn toàn gói driver cũ (`3.5.2019.1`) ra thư mục bình thường.
  2. Gỡ thiết bị cũ trong *Device Manager*, chọn **Update Driver → Browse my computer → Let me pick from a list → Have Disk... → chọn file `CH341SER.INF`**.
  3. Sau khi hạ driver thành công, code biên dịch (`6860 bytes` flash, `303 bytes` RAM) nạp lên UNO R3 trơn tru.

### 2.2. Kiểm thử cảm biến khoảng cách HC-SR04 (`TRIG = A0`, `ECHO = A1`)
* **Quy ước chân** (giữ đồng bộ với sơ đồ chân kế hoạch xe): `VCC → 5V`, `GND → GND`, `TRIG → A0`, `ECHO → A1`.
* **Hiện tượng gặp phải khi test:**
  * Ban đầu báo `echo_valid = 0` / `Mat Echo (ECHO=LOW)`. Khi thử rút dây, chân `A1` thả nổi bắt nhiễu điện lưới `50 Hz` (~`8 ms`), tạo giá trị ảo `~125–140 cm`.
* **Cách xử lý:**
  * Tách riêng sketch tối giản [test_hcsr04.ino](test_hcsr04/test_hcsr04.ino) và bản đọc chậm `500 ms` dùng `pulseIn(PIN_ECHO, HIGH, 30000UL)` để kiểm tra đường truyền và phần cứng.
  * Kết quả: HC-SR04 đã đo được khoảng cách thực ổn định (ví dụ `15–36 cm`), LED `D13` bật sáng khi vật cản `≤ 20 cm`.

### 2.3. Thực nghiệm mạch lọc RC & Op-Amp `OP07CP`
* **Thiết kế thử nghiệm trên UNO R3** ([uno_hcsr04_op07.ino](uno_hcsr04_op07/uno_hcsr04_op07.ino), [HUONG_DAN_DAU_NOI.md](uno_hcsr04_op07/HUONG_DAN_DAU_NOI.md)):
  * Ánh xạ khoảng cách `0..50 cm` thành xung PWM ở chân `~5` (`PWM 80..180`, tương ứng `~1.57 V .. 3.53 V`, mốc `20 cm` là `PWM 120 ≈ 2.35 V`) và mức tham chiếu `~2.35 V` tại chân `~6`.
  * Dùng lọc thông thấp RC (`10 kΩ` + tụ `10 µF`) để chuyển xung PWM thành điện áp DC mượt trước khi đưa vào tầng đệm/so sánh Op-Amp.
* **Các phát hiện quan trọng từ thực nghiệm:**
  1. **Kiểm tra dây `A2` và lọc RC trên breadboard:** Khi cắm dây `A2` thẳng vào chân `3.3V` trên UNO, giá trị đọc ổn định quanh `~3.35–3.50 V` (chứng tỏ chân `A2` và dây tốt). Khi cắm qua breadboard, điện áp vẫn dao động `0.6–4.1 V` do hở mạch/lệch hàng lỗ `a–e` hoặc tụ chưa nối chuẩn xuống `GND`. Cần cô lập test riêng 3 hàng lỗ (`5`, `10`, `15`) cho `10 kΩ + tụ 10 µF` đến khi `OP1(A2)` đứng im bám sát `D5(muc tieu)`.
  2. **Giới hạn vật lý của `OP07CP` theo datasheet Texas Instruments:**
     * `OP07CP` **không phải op-amp rail-to-rail** và cần nguồn tối thiểu **`6 V`** (`±3 V`), mất vùng đệm khoảng `~2 V` ở mỗi biên nguồn.
     * Khi cấp `5 V` từ cổng USB UNO, chip bị thiếu áp nên dễ méo tín hiệu ở biên dưới (`~1.7 V`), đồng thời ngõ ra mức thấp chỉ tụt xuống quanh `~1.4 V` (không về `0 V`) khiến **LED đỏ nối thẳng xuống `GND` luôn sáng mờ / không tắt hẳn**.
* **Hai hướng khắc phục dứt điểm đã chốt:**
  * **Hướng A (chạy thẳng `5 V` USB — khuyên dùng cho mạch 5 V):** Thay bằng **`LM358`** (xuống sát `0 V`, chạy `3–32 V`, 1 con chứa sẵn 2 op-amp) hoặc **`MCP6002`** (Rail-to-Rail `0–5 V`). *Lưu ý bắt buộc:* sơ đồ chân `LM358`/`MCP6002` khác `OP07CP` (`VCC = chân 8`, `OUT1 = 1`, `OUT2 = 7`), không cắm đè lên dây cũ của `OP07CP`.
  * **Hướng B (tận dụng dàn `OP07CP` có sẵn):** Cấp nguồn riêng **`7.4–12 V`** vào chân `7 (V+)`, nối chung **`GND`** giữa pin với UNO và chân `4 (V-)`.
    * *Quy tắc an toàn:* Ở nguồn `12 V`, chân `6 (OUT)` lên tới `~10.5 V` → **tuyệt đối không nối thẳng vào `A2`/`A3` của UNO**; dùng LED qua trở `1 kΩ` (dùng LED xanh hoặc mắc nối tiếp thêm diode nếu là LED đỏ để tắt tối hẳn) hoặc qua cầu phân áp chia 3 (`10 kΩ + 10 kΩ + 10 kΩ`) trước khi về `A3`.

---

## 3. Phương án chọn pin & nguồn sạc tối ưu chi phí

Vì `OP07CP` chỉ tiêu thụ `~0.02 A` nhưng động cơ xe (`TB6612FNG`) cần dòng xả `≥ 2 A`, đồng thời cần tách nguồn động cơ (`VM`) khỏi nguồn UNO (`5 V` USB/pin dự phòng) để tránh reset mạch khi phanh/đề-pa:

| Phương án nguồn | Điện áp (đơn lẻ → ghép nối tiếp) | Phù hợp cho | Sạc & Chi phí ước tính |
| :--- | :--- | :--- | :--- |
| **2S 18650** *(Khuyên dùng cho xe mini 6 V)* | `3.7 V/viên` (đầy `4.2 V`) → **`7.4–8.4 V`** | Chạy tốt cả **`OP07CP`** (`≥ 6 V`) lẫn **motor giảm tốc 6 V** | 2 pin 18650 tháo khối + đế 2 cell + **1 mạch sạc `TP4056` Type-C** (tháo từng viên sạc `4.2 V`) (~`50–55k`) |
| **6 pin tiểu AA kiềm (Alkaline)** | `1.5 V/viên` → **`9.0 V`** | Chạy chuẩn `OP07CP` & test motor 6 V (giới hạn `PWM ≤ 160`) | Không cần mua sạc (~`35–45k`, tránh pin than rẻ tiền sụt áp) |
| **3S 18650** *(Nếu dùng motor 12 V)* | `3.7 V/viên` → **`11.1–12.6 V`** | Motor `12 V` (ví dụ motor xe cân bằng) + `OP07CP` | Cần sạc rời nhiều khe hoặc `BMS 3S` + sạc `12.6 V` |
| **Pin vuông 9 V / Adapter 12 V** | **`9 V`** / **`12 V`** | Chỉ để test bàn cho `OP07CP` (pin vuông 9 V không kéo nổi motor) | Pin vuông 9 V + kẹp (~`15–20k`) hoặc adapter WiFi/camera cũ |

---

## 4. Bộ khung nghiên cứu trên Git (`research-framework`) & kết quả chạy thử nghiệm

Toàn bộ cấu trúc dự án chuẩn hóa theo mẫu `xauskeleton/DL_Training` được lưu gọn riêng trên nhánh [**`research-framework`**](https://github.com/nguyenthanhsang2306/khanhchos/tree/research-framework) để giữ nhánh `main` gọn nhẹ.

### 4.1. Cấu trúc thư mục trên nhánh `research-framework`
* [`configs/default.yaml`](https://github.com/nguyenthanhsang2306/khanhchos/blob/research-framework/configs/default.yaml): cấu hình cổng Serial, cửa sổ trượt `100 ms` (`10` mẫu, bước `20 ms`), chia buổi `Train [1,2,3]` / `Val [4]` / `Test [5,6]`, ngưỡng HC-SR04 `20 cm`.
* [`docs/lo-trinh-nghien-cuu-xe-arduino.md`](https://github.com/nguyenthanhsang2306/khanhchos/blob/research-framework/docs/lo-trinh-nghien-cuu-xe-arduino.md): lộ trình nghiên cứu 8 bài (`P1 → P8`).
* [`firmware/car_collector_demo/car_collector_demo.ino`](https://github.com/nguyenthanhsang2306/khanhchos/blob/research-framework/firmware/car_collector_demo/car_collector_demo.ino) & [`collision_tree.h`](https://github.com/nguyenthanhsang2306/khanhchos/blob/research-framework/firmware/car_collector_demo/collision_tree.h): firmware hoàn chỉnh cho xe (HC-SR04 ngắt `PCINT1` + MPU6050 + TB6612FNG + cây quyết định).
* [`src/`](https://github.com/nguyenthanhsang2306/khanhchos/tree/research-framework/src): Pipeline Python đầy đủ (`dataset.py`, `sanity_check.py`, `models.py` kèm fallback `NumpyDecisionTree` và khung `CNN1DGRUModel` cho `P8`, `engine.py`, `export_arduino.py`, `visualize.py`, `serial_logger.py`, `utils.py`).
* Điểm chạy gốc trên nhánh `research-framework`: [`main.py`](https://github.com/nguyenthanhsang2306/khanhchos/blob/research-framework/main.py), [`collect.py`](https://github.com/nguyenthanhsang2306/khanhchos/blob/research-framework/collect.py), [`inference.py`](https://github.com/nguyenthanhsang2306/khanhchos/blob/research-framework/inference.py), [`README.md`](https://github.com/nguyenthanhsang2306/khanhchos/blob/research-framework/README.md), [`requirements.txt`](https://github.com/nguyenthanhsang2306/khanhchos/blob/research-framework/requirements.txt).

### 4.2. Kết quả kiểm thử đã chạy (`demo-synthetic` trên CPU/RAM)
* **Tài nguyên tính toán:** Toàn bộ pipeline `P1 → P7` (kể cả lưới `DecisionTreeClassifier`) chạy trực tiếp trên **CPU + RAM máy tính thường trong vài giây**, không cần GPU. (Phần mở rộng `P8: CNN 1D + GRU` nếu chạy dataset lớn có thể đẩy lên Google Colab GPU T4 miễn phí).
* **Lệnh 1:** `python main.py --mode demo-synthetic` (240 lượt mô phỏng 100 Hz: 120 Train / 40 Val / 80 Test):
  * **4/4 Sanity Checks đạt `PASS`:**
    * `sampling_rate`: trung vị `dt = 10.0 ms`, rớt mẫu `0.0%`.
    * `static_gravity`: đoạn đứng yên `ax ≈ 0.006 g`, `ay ≈ 0.0 g`, `az ≈ 1.0 g`, `gy ≈ -0.01 °/s`, không cắt đỉnh (`clipped_runs = 0`).
    * `session_split`: tách biệt tuyệt đối theo `session_id` (`18,248` cửa sổ Train).
    * `feature_parity`: khớp vector chuẩn `[2.5, 0.75, 2.8, 95.0]`.
  * **So sánh trên tập Test (80 lượt = 20 va chạm + 60 không va chạm):**
    * `Baseline (peak_decel_x >= 1.40 g)`: phát hiện **`20/20 (100%)`**, báo nhầm **`0/60 (0.0%)`**, độ trễ trung vị `10.0 ms` (max `20 ms`).
    * `Decision Tree (max_depth=4, min_samples_leaf=3, class_weight="balanced")`: phát hiện **`20/20 (100%)`**, độ trễ `10.0 ms`, nhưng báo nhầm **`14/60 (23.3%)`** (`brake: 3`, `bump: 11`) do cửa sổ trượt tạo mẫu âm nhiều gấp ~100 lần mẫu dương nên `class_weight="balanced"` phạt quá mạnh các cửa sổ nhiễu.
    * *Thử nghiệm đối chứng:* Khi chuyển `class_weight=None` (`max_depth=3, min_samples_leaf=5`), cây đạt **`20/20` phát hiện** và **`0/60` báo nhầm** (`normal: 0, brake: 0, bump: 0`).
  * Đã tự động xuất `collision_tree.h` (`if/else` C++ + 5 vector đối chiếu Python ↔ UNO R3), `outputs/logs/results.json` và 3 biểu đồ PNG.
* **Lệnh 2:** `python inference.py --csv data/synthetic/session_05_run_02_collision.csv --model outputs/models/best_tree.json`:
  * Mốc va chạm `bumper = 1820 ms`, cảnh báo đầu tiên tại `1830 ms` → **độ trễ `10 ms`**.

---

## 5. Các bước tiếp theo cần thực hiện

1. **Chốt phần cứng giai đoạn đầu (P1–P2):** Test dứt điểm lọc RC `10 kΩ + 10 µF` trên 3 hàng lỗ breadboard, rồi lắp Op-Amp với `LM358` (5 V) hoặc `OP07CP` (nguồn pin `7.4–12 V`); hoàn thiện đo khảo sát sai số HC-SR04 (tấm phẳng vs nghiêng góc vs mút mềm).
2. **Mua bổ sung linh kiện còn thiếu:** `MPU6050` (+ chuyển mức I²C nếu cần), `TB6612FNG`, khung xe + 2 motor + bánh, công tắc hành trình (`D3`), nút nhấn (`D4`) và bộ pin `2S 18650` + sạc `TP4056`.
3. **Thu dữ liệu thật & huấn luyện (P3–P7):** Chuyển sang nhánh `research-framework` (`git checkout research-framework`), cài `.venv`, dùng `collect.py` thu đủ `240` lượt (6 buổi) vào `data/raw/`, chạy `python main.py --mode train` để xuất `collision_tree.h` thật nạp lên UNO R3 và kiểm thử xe chạy độc lập.
