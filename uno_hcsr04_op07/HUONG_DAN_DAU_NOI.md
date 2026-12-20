# Hướng dẫn đấu nối & thực nghiệm: Arduino UNO R3 + HC-SR04 + 2× `OP07CP` (Nguồn `2S 18650`)

Tài liệu này khớp **100%** với firmware [uno_hcsr04_op07.ino](uno_hcsr04_op07.ino) và script phân tích [analyze_experiments.py](analyze_experiments.py), thiết kế cho bộ linh kiện sẵn có: **Arduino UNO R3 + HC-SR04 + 2× `OP07CP` + 2 cell `18650` (`~7.7–7.9 V`, max `8.4 V`) + ≥ 6 điện trở `10 kΩ` + 2 tụ `10 µF` + breadboard**.

---

## 1. Sơ đồ chân IC `OP07CP` (DIP-8)

Soi chấm tròn hoặc vết khuyết (notch) ở đầu IC quay lên trên, đếm ngược chiều kim đồng hồ:

```text
         +---u---+
NULL   1 |       | 8  NULL
IN(-)  2 | OP07  | 7  V+  (+ Pin 2S: ~7.7-8.4 V)
IN(+)  3 |  CP   | 6  OUT
V-(GND)4 |       | 5  NC
         +-------+
```

* **Chân 2 (`IN-`)**: Ngõ vào đảo
* **Chân 3 (`IN+`)**: Ngõ vào không đảo
* **Chân 4 (`V-`)**: Nối **`GND` chung**
* **Chân 6 (`OUT`)**: Ngõ ra tín hiệu (**không nối thẳng vào `A2`/`A3` khi dùng pin `2S`, phải qua cầu chia đôi `10 kΩ + 10 kΩ`**)
* **Chân 7 (`V+`)**: Nối cực **`+` pin `2S 18650`**
* **Chân 1, 5, 8**: Để trống (không nối)

---

## 2. Quy tắc điện áp, an toàn pin `2S 18650` & nguyên lý chọn dải PWM

1. **Tại sao phải cấp nguồn `2S 18650` (`6.4–8.4 V`) thay vì `5 V` USB cho `OP07CP`?**
   * Theo datasheet Texas Instruments, `OP07CP` **không phải op-amp rail-to-rail** và yêu cầu nguồn đơn tối thiểu **`6 V`** (`±3 V`), mất vùng đệm khoảng `~1.4–2.0 V` ở mỗi biên nguồn.
   * Hai viên `18650 Li-ion` (`3.7 V` danh định, đo thực tế `~3.85–3.96 V/viên`, ghép nối tiếp `2S ≈ 7.7–7.9 V`, sạc đầy `8.4 V`) đáp ứng đúng điều kiện nguồn `≥ 6 V` của `OP07CP`.
2. **Bắt buộc chia áp `1:2` (`10 kΩ + 10 kΩ`) cho CẢ `A2` và `A3`:**
   * Khi pin `2S` ở mức `7.8 V` (hoặc sạc đầy `8.4 V`), ngõ ra mức cao `V_OH` của `OP07CP #2` có thể đạt **`~6.0–7.0 V`** — vượt mức đo `0–5 V` và giới hạn tuyệt đối `5.5 V` của chân GPIO `ATmega328P`.
   * Qua cầu chia đôi **`10 kΩ + 10 kΩ`** (`V_ADC = V_OUT / 2`), kể cả khi op-amp bão hòa chạm `8.4 V` thì điện áp vào `A2`/`A3` tối đa chỉ **`4.2 V`** (hoàn toàn an toàn, trở kháng nguồn Thévenin `5 kΩ` đạt chuẩn ADC `≤ 10 kΩ`). Firmware tự nhân `DIVIDER_OP1 = 2.0` và `DIVIDER_OP2 = 2.0` để hiển thị lại đúng điện áp thật tại chân 6.
   * *(Lưu ý nếu thử nguồn `12 V` ngoài sau này: `10.5 V / 2 = 5.25 V` vẫn quá áp — nguồn `12 V` bắt buộc phải dùng cầu chia 3 với `10 kΩ + 10 kΩ + 10 kΩ`, lấy áp trên 1 con dưới).*
3. **Thứ tự bật/tắt nguồn chống cấp ngược (back-powering) & an toàn pin `18650`:**
   * **Luôn dùng khay pin `2S`** có công tắc (tuyệt đối không hàn thiếc trực tiếp lên cực cell `18650` xả cao `10 A`, tránh chập dây trên breadboard).
   * **Khi bật:** Cắm **USB cho UNO R3 trước** rồi bật công tắc **pin `2S` cho `OP07CP`** *(datasheet TI `SLOS099` mục 6.1 giới hạn điện áp ngõ vào theo nguồn cấp `V+` và không đảm bảo an toàn nếu cấp PWM từ UNO vào ngõ vào IC khi pin `2S` đang tắt; nếu muốn chạy chỉ bằng USB thì phải cô lập/nhổ 2 `OP07CP` khỏi mạch RC)*.
   * **Khi tắt:** Ngắt **pin `2S` trước** → mới rút **cáp USB** (không để pin cấp ngược vào `A2`/`A3` khi UNO tắt).
   * **Tuyệt đối không** để cực `+` pin `2S` chạm đường `5V` của UNO hoặc `VCC` của HC-SR04. *(Phương án dự phòng nếu pin có sự cố: rút hoàn toàn pin và 2 `OP07CP`, chạy thẳng `HC-SR04 + lọc RC` bằng nguồn `5V` USB vẫn làm được các thí nghiệm đo/lọc số và bước nhảy RC).*
4. **Tại sao firmware đổi dải PWM sang `135..185` (`~2.66–3.63 V`)?**
   * Lý do chính là giữ toàn bộ dải tín hiệu nằm **gọn ở giữa vùng điện áp làm việc tuyến tính** (common-mode & output swing) của `OP07CP` trên nguồn đơn `2S 18650` (`6.4–8.4 V`), tránh chạm vùng chết `~1.4–2.0 V` ở hai biên nguồn *(datasheet TI `SLOS099` chỉ công bố $V_{ICR} = \pm 13\text{ V}$ ở nguồn $\pm 15\text{ V}$)*.
   * Đồng thời, giữ chênh lệch $|V_{\text{dist}} - V_{\text{ref}}| \le 0.59\text{ V} < 0.7\text{ V}$ như khoảng dự phòng an toàn *(TI `SLOS099` cho phép áp vi sai tối đa $\pm 30\text{ V}$, nhưng một số biến thể op-amp chính xác có cặp diode kẹp ngược song song $\sim 0.7\text{ V}$ giữa `IN+` và `IN-` có thể dẫn dòng kéo lệch $V_{\text{ref}}$ qua trở `10 kΩ`)*.
5. **Tại sao ngõ ra `OP07CP #2` KHÔNG cần điện trở pull-up?**
   * `OP07CP` có tầng ra **push-pull (Class-AB)** chủ động cả cấp dòng (source) lẫn hút dòng (sink), khác với comparator cực thu hở (**open-collector**) như `LM393` mới cần điện trở kéo lên `5 V`.

---

## 3. Danh sách linh kiện & Sơ đồ đấu nối đầy đủ (6× `10 kΩ` + 2× `10 µF`)

### Linh kiện sử dụng trên breadboard
* **1× Arduino UNO R3** + cáp USB
* **1× HC-SR04**
* **2× `OP07CP`** (DIP-8)
* **6× Điện trở `10 kΩ`**:
  * `R1` (`10 kΩ`): lọc thông thấp RC cho `D5` (`V_dist`)
  * `R2` (`10 kΩ`): lọc thông thấp RC cho `D6` (`V_ref`)
  * `R3, R4` (`10 kΩ + 10 kΩ`): cầu chia đôi từ `OP07 #1 OUT` vào **`A2`**
  * `R5, R6` (`10 kΩ + 10 kΩ`): cầu chia đôi từ `OP07 #2 OUT` vào **`A3`**
* **2× Tụ hóa `10 µF`**:
  * `C1` (`10 µF`): từ nút `V_filt` xuống `GND` (chân dài `+` vào tín hiệu, chân `-` vạch trắng xuống `GND`)
  * `C2` (`10 µF`): từ nút `V_ref` xuống `GND`
* **1× Khay pin `2S 18650`** (`~7.7–7.9 V`) + dây jumper (có thể thêm dây jumper ở `D4` chạm `GND` làm nút Reset)

### Bảng nối chân chuẩn

| Khối | Chân linh kiện | Nối tới | Ghi chú |
| :--- | :--- | :--- | :--- |
| **Nguồn chung** | Cực `-` pin `2S` | `GND` UNO + chân `4 (V-)` cả 2 `OP07CP` + cực `-` `C1, C2` + `R4, R6` | Mass chung bắt buộc |
| **Nguồn Op-Amp** | Cực `+` pin `2S` (`~7.8 V`) | Chân `7 (V+)` cả 2 `OP07CP` | **Không nối vào `5V` UNO** |
| **HC-SR04** | `VCC` / `GND` / `TRIG` / `ECHO` | `5V` / `GND` / `A0` / `A1` | Dùng nguồn `5V` từ UNO |
| **Nút Reset (tùy chọn)** | Dây jumper `D4` | Chạm `GND` khi cần reset | Dùng `INPUT_PULLUP` |
| **Lọc RC #1 (`V_filt`)** | `D5` → `R1 (10 kΩ)` → nút `V_filt` | `V_filt` → `C1 (+)` → `GND`, và `V_filt` → chân `3 (IN+)` của `OP07 #1` | $\tau = 10\text{ k}\Omega \times 10\,\mu\text{F} = 100\text{ ms}$ |
| **`OP07CP #1` (Buffer)** | Chân `2 (IN-)` ↔ chân `6 (OUT)` | Nối tắt thành mạch Voltage Follower (`V_dist`) | Ngõ ra chân `6` nối sang `IN-` của `OP07 #2` |
| **Cầu chia `A2`** | Chân `6` `OP07 #1` → `R3 (10 kΩ)` → nút `A2` | Từ nút `A2` → `R4 (10 kΩ)` → `GND` | Bảo vệ `A2` (`≤ 4.2 V`) |
| **Lọc RC #2 (`V_ref`)** | `D6` → `R2 (10 kΩ)` → nút `V_ref` | `V_ref` → `C2 (+)` → `GND`, và `V_ref` → chân `3 (IN+)` của `OP07 #2` | $V_{\text{ref}} \approx 3.05\text{ V}$ (`20 cm`) |
| **`OP07CP #2` (Comparator)** | Chân `2 (IN-)` ← `V_dist` (chân `6` `OP07 #1`) | Chân `3 (IN+)` ← `V_ref` | So sánh hở vòng không cần pull-up |
| **Cầu chia `A3`** | Chân `6` `OP07 #2` → `R5 (10 kΩ)` → nút `A3` | Từ nút `A3` → `R6 (10 kΩ)` → `GND` | Bảo vệ `A3` (`≤ 4.2 V`) |

### Sơ đồ nguyên lý ASCII

```text
                    +7.8V (2S 18650, cam sau khi da cam USB UNO)
                       │                   │
                     [Ch7]               [Ch7]
D5 ──[R1 10k]──┬──► IN+(3)             IN+(3) ◄──┬──[R2 10k]── D6 (PWM 155 ~3.05V)
               │    OP07 #1            OP07 #2   │
            [C1 10uF]                  ▲      [C2 10uF]
               │    ┌─IN-(2)           │         │
              GND   │  OUT(6)──┬──► IN-(2)      GND
                    └───┘      │       OUT(6)──[R5 10k]──┬──► A3 UNO
                              [R3 10k]                  [R6 10k]
                               ├──► A2 UNO               │
                              [R4 10k]                  GND
                               │
                              GND
```

*(Đèn cảnh báo dùng trực tiếp **`LED D13`** tích hợp trên UNO R3 để không gây tải lên chân `6` của `OP07CP #2`).*

---

## 4. Bảng lệnh Serial Monitor (`115200 baud`)

Nạp [uno_hcsr04_op07.ino](uno_hcsr04_op07.ino), mở **Serial Monitor (`115200 baud`)** và gửi các lệnh (không phân biệt hoa/thường):

| Lệnh | Tác dụng |
| :---: | :--- |
| `h` | Hiện danh sách lệnh và dòng tiêu đề CSV |
| `m` | Chuyển đổi chế độ điều khiển **`LED D13`**: **`SW`** (ngưỡng phần mềm trên `Med`) ↔ **`HW_OPAMP`** (tín hiệu phần cứng từ `OP07CP #2` tại `A3`, hysteresis phần mềm `2.80 V / 3.60 V` — nên test đối chiếu `V_OP2` tại `10 cm` và `40 cm`) |
| `c` | Chuyển sang xuất **CSV** (`t_ms,raw_cm,med_cm,ema_cm,v_target_V,v_op1_V,v_op2_V,sw_alarm,hw_alarm,valid,mode`) để copy lưu thành file `.csv` |
| `p` | Chuyển sang định dạng **Arduino Serial Plotter** (`raw:... med:... ema:... v_op1:... v_op2:...`) |
| `t` | Chuyển về dạng chữ dễ đọc trên bàn test (**mặc định** lúc khởi động) |
| `s` | Chạy bài test **Đáp ứng bước RC**: đặt `D5 = 135` ổn định `600 ms`, nhảy bậc lên `D5 = 185` tại `t = 0` và lấy mẫu `A2`/`A3` mỗi `10 ms` trong `600 ms` (`# STEP_START` ... `# STEP_END`) |
| `r` | Reset bộ lọc số (`Median`, `EMA`), cờ lỗi `LOI_CAM_BIEN` và chốt cảnh báo (hoặc chạm nút `D4` xuống `GND`) |

> **Chú ý trạng thái LED `D13` (có vùng trễ hysteresis):**
> * Sáng hẳn = phát hiện vật cản (`Med ≤ 20 cm` ở `SW`, hoặc `V_OP2 ≥ 3.60 V` ở `HW_OPAMP`).
> * Tắt hẳn = an toàn (`Med ≥ 22 cm` ở `SW`, hoặc `V_OP2 ≤ 2.80 V` ở `HW_OPAMP`).
> * Trong khoảng giữa (`20 < Med < 22 cm` hoặc `2.80 < V_OP2 < 3.60 V`), LED giữ nguyên trạng thái trước đó (nên vẫn có thể đang bật hoặc đang tắt ở `21 cm` tùy hướng tiến/lùi).
> * Nhấp nháy nhanh mỗi `200 ms` = **`LOI_CAM_BIEN`** (mất `ECHO` `≥ 3` lần liên tiếp; mất `1–2` lần đầu sẽ in `MAT_ECHO` trên Serial).

---

## 5. Quy trình đo 4 thí nghiệm & vẽ đồ thị bằng `analyze_experiments.py`

> **Cách nhanh nhất (tự động, có xem `KC` trực tiếp giống Arduino IDE):** Đóng cả **Serial Monitor** lẫn **Serial Plotter** trong Arduino IDE để nhả cổng COM, rồi nhấp đúp [START.bat](START.bat) (hoặc chạy `powershell -ExecutionPolicy Bypass -File uno_hcsr04_op07\collect_data.ps1`). Script tự động:
> * Hiện **`[LIVE] KC | Med | OP1 | OP2 | SW | HW`** theo thời gian thực; đặt vật yên rồi bấm **`SPACE`** để thu hoặc **`S`** để bỏ qua (không dùng `Enter` để chống bấm đúp).
> * Tự gửi lệnh **`r`** reset bộ lọc, bỏ **`10` mẫu warm-up (`1 s`)**, sao lưu file cũ vào `backup_csv\<timestamp>\` trước khi ghi đè, và **tự kiểm tra nhanh (`Mean / Std / Valid / >50 cm`)** cảnh báo đỏ ngay nếu mốc đo dính tường hoặc rung.

Nếu muốn copy thủ công từng file: mở **Serial Monitor**, gõ **`c`** để chuyển sang CSV, copy log dán vào các file `.csv` (có bật hay tắt *Show Timestamp* đều được vì Python tự lọc bỏ timestamp) rồi chạy [analyze_experiments.py](analyze_experiments.py) để tự động tính số liệu và xuất **6 biểu đồ PNG** (xem thêm dàn ý slide & câu hỏi vấn đáp tại [DAN_Y_BAO_CAO_VA_VAN_DAP.md](DAN_Y_BAO_CAO_VA_VAN_DAP.md)). **Lưu ý:** giữ `CAL_A = 1.000f`, `CAL_B = 0.000f` trong suốt quá trình thu dữ liệu (`raw_cm` luôn in `distRaw` gốc, nhưng `CAL_A/CAL_B` tác động lên `Median`, `EMA`, `PWM` và `OP07 #2`, nên giữ mặc định để mọi nhánh xử lý trên UNO và `Kalman` offline dùng cùng một thang khoảng cách).

### Thí nghiệm 1 — Hiệu chuẩn tĩnh HC-SR04 (`calib`)
1. Đặt vật phẳng (quyển sách/bìa cứng) vuông góc tại các mốc `5, 10, 15, 20, 25, 30, 40, 50 cm` (dựng cố định, không cầm tay lúc thu; đo từ mặt lưới 2 ống trụ cảm biến).
2. Ở mỗi mốc, thu `40` dòng CSV lưu thành `data_calib/5cm.csv`, `data_calib/10cm.csv`, ..., `data_calib/50cm.csv`.
3. Chạy lệnh:
   ```powershell
   python uno_hcsr04_op07/analyze_experiments.py calib --dir data_calib --out plots
   ```
   → Sinh bảng **Bias, Std, RMSE**, kiểm chứng chéo **Leave-One-Distance-Out (LODO CV)**, đường chuẩn **`fig1_calibration.png`**, gợi ý giá trị `--kalman-r` (dùng **`median` phương sai các mốc với sàn thiết kế `0.04 cm²`**, đồng thời báo riêng $R_{20}$ và $R_{\text{median}}$), và lưu `plots/calib_summary.json`. Chỉ khuyến nghị copy `CAL_A`, `CAL_B` vào firmware khi LODO CV thực sự giảm sai số so với dữ liệu thô và không còn mốc cảnh báo đỏ.

### Thí nghiệm 2 — Ảnh hưởng vật liệu & góc nghiêng (`surface`)
1. Đặt tâm vật cản cố định ở **`20 cm`**, lần lượt thử: bìa phẳng `0°`, nghiêng `15°`, `30°`, `45°`, vải/áo, mút xốp.
2. Lưu mỗi điều kiện `40` dòng CSV vào `data_surface/` (ví dụ `bia_0deg.csv`, `sach_30deg.csv`, `vai_0deg.csv`).
3. Chạy lệnh:
   ```powershell
   python uno_hcsr04_op07/analyze_experiments.py surface --dir data_surface --true-cm 20 --out plots
   ```
   → Sinh bảng tỷ lệ **Mẫu không hợp lệ (`valid=0`)**, tỷ lệ **Sai mục tiêu `>10 cm` (trên `N_valid`)**, sai số Bias/Std và biểu đồ **`fig5_surface_angle.png`** (có ô phóng đại tự động khi một điều kiện lệch quá lớn như `45°` phản xạ nền).

### Thí nghiệm 3 — So sánh 4 bộ lọc số (`filters`, gồm Kalman 2 trạng thái offline) & đối chứng `SW` vs `HW_OPAMP`
1. Bật chế độ CSV (`c`), giữ yên rồi đưa hộp/sách lớn trượt sát mặt bàn (`38 cm` + 1–2 lần vẫy nhanh tạo gai đơn → dừng `2–3 s` quanh `20 cm` → vào `10–12 cm` → kéo ra `35 cm`), lưu thành `motion.csv`.
2. Chạy lệnh (có thể truyền `--kalman-r` đọc từ `calib_summary.json`, mặc định `0.09` và `--track-max-cm 50`):
   ```powershell
   python uno_hcsr04_op07/analyze_experiments.py filters --input motion.csv --kalman-r 0.09 --kalman-qa 400 --track-max-cm 50 --out plots
   ```
   → Chạy song song **Kalman 2 trạng thái $[d, v]^T$ (offline + Innovation Gate + vùng theo dõi `2–50 cm`)** trên chính cột `raw_cm`, đánh giá cả 4 đường (`Raw`, `Median 5`, `EMA`, `Kalman CV`) trên **cùng tập `eval_mask` (kể cả predict-only)**, in **Coverage (%)**, bảng chéo `2×2 SW × HW`, và xuất **`fig2_filters_compare.png`**, **`fig4_sw_vs_hw.png`**, **`fig6_boundary_zoom.png`** (có thể truyền thêm `--boundary-input data_surface/vai_0deg.csv` nếu muốn zoom file riêng).

### Thí nghiệm 4 — Đo đáp ứng bước RC & chứng minh tác dụng Buffer `OP07CP #1` (`step`)
1. Gõ lệnh **`s`**, lưu **đủ 66 dòng** (`t_ms` từ `-50` đến `600`, kèm `# STEP_START` và `# STEP_END`) vào `step_buffered.csv` *(nên đo lại `4A` ngay trước `4B` để cùng phiên)*.
2. *(Thí nghiệm đối chứng `4B` — 5 phút)*: Để chứng minh `OP07CP #1` cách ly trở kháng mà **giữ nguyên firmware `DIVIDER_OP1 = 2.0`**:
   * **Ngắt pin `2S` TRƯỚC rồi mới rút USB UNO.**
   * **CÔ LẬP HOÀN TOÀN 2 IC `OP07CP` (nhổ tạm cả 2 IC ra khỏi breadboard, hoặc rút cả hai dây chân `3 IN+` VÀ tách chân `6 OUT #1` khỏi `R3`)** trước khi cấp USB UNO — tuyệt đối không để chân `IN+` của IC chưa cấp nguồn nối vào nút `V_filt`/`V_ref` đang có PWM!
   * Nối trực tiếp nút **`V_filt`** vào đầu trên cầu chia **`R3 (10 kΩ) → A2 → R4 (10 kΩ) → GND`**, đồng thời chọn 1 trong 2 phương án tải:
     * **Phương án A (đủ ≥ 8 trở `10 kΩ`, khuyên dùng — `R_L = 10 kΩ`):** mắc thêm song song nhánh **`R7 (10 kΩ) → R8 (10 kΩ) → GND`** từ `V_filt` xuống `GND`:
       ```text
       D5 ── R1 (10k) ──┬── V_filt   (2 IC OP07CP đã nhổ khỏi breadboard!)
                        ├── C1 (10uF) ── GND
                        ├── R3 (10k) ── A2 ── R4 (10k) ── GND   (nhánh chia đôi 20k)
                        └── R7 (10k) ─────── R8 (10k) ── GND   (nhánh tải 20k => R_L = 10k)
       ```
       Lúc này biên độ tụt còn **`~50%`** (`~1.32–1.81 V`) và hằng số thời gian giảm còn **`τ ≈ 50 ms`** (`10 kΩ // 10 kΩ = 5 kΩ` với `10 µF`).
     * **Phương án B (chỉ có đúng 6 trở `10 kΩ` — `R_L = 20 kΩ`):** chỉ nối `V_filt` vào `R3 + R4`, không gắn `R7 + R8` → biên độ còn **`~66.7%`** (`~1.76–2.41 V`), **`τ ≈ 66.7 ms`** (`10 kΩ // 20 kΩ = 6.67 kΩ`).
   * **Chỉ cắm USB UNO (KHÔNG bật pin `2S`)**, đo `66` dòng vào `step_nobuffer.csv` *(sau khi xong: rút USB UNO → tháo dây nối tắt `V_filt/R7/R8` → lắp lại đúng 2 IC `OP07CP`, nối lại cả hai dây chân `3 (IN+)` nếu đã rút và nối lại chân `6 (OUT #1) → R3` → rồi mới cắm USB trước, bật pin `2S` sau)*.
3. Chạy lệnh:
   ```powershell
   python uno_hcsr04_op07/analyze_experiments.py step --input step_buffered.csv --no-buffer step_nobuffer.csv --r-load-kohm 10 --out plots
   ```
   *(dùng `--r-load-kohm 20` nếu đo theo Phương án B, hoặc bỏ `--no-buffer` nếu chỉ phân tích `step_buffered.csv`)*
   → Tự động tìm mốc `63.2%`, suy ra $\tau_{\text{meas}}$ và điện dung ước lượng $C_{\text{est}}$ (theo trở danh định), xuất **`fig3_rc_step_response.png`**.

### Chạy thử nhanh không cần phần cứng (`demo-test`)
Kiểm tra trước script trên dữ liệu mẫu mô phỏng:
```powershell
python uno_hcsr04_op07/analyze_experiments.py demo-test --out plots_demo
```
