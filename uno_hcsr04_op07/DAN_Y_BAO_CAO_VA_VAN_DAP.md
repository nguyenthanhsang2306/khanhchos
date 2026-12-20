# Dàn ý Báo cáo, Khung 9 Slide & Bộ Câu hỏi Vấn đáp — Môn Cảm biến và Xử lý tín hiệu

> **Tên đề tài gợi ý:**
> **Thiết kế, hiệu chuẩn và đánh giá hệ thống đo & cảnh báo khoảng cách siêu âm HC-SR04 kết hợp xử lý tín hiệu tương tự (`OP07CP`) và số (Arduino UNO R3 + Kalman)**

Tài liệu này gom sẵn toàn bộ phần lý thuyết, công thức toán học, khung slide và câu trả lời vấn đáp khớp **100%** với mạch thật, [uno_hcsr04_op07.ino](uno_hcsr04_op07.ino), [HUONG_DAN_DAU_NOI.md](HUONG_DAN_DAU_NOI.md) và [analyze_experiments.py](analyze_experiments.py). Toàn bộ Bảng 1–4 dưới đây đã được điền **100% từ dữ liệu CSV thực đo ngày `20/12/2026`**, đối chiếu khớp hoàn toàn với [calib_summary.json](../plots/calib_summary.json) và 6 biểu đồ `fig1–fig6` trong [plots/](../plots).

---

## 1. Cấu trúc 9 Slide Thuyết trình (gọn, đúng trọng tâm Bách Khoa)

| Slide | Tiêu đề & Nội dung chính | Hình / Bảng đính kèm |
| :---: | :--- | :--- |
| **1** | **Trang bìa & Đặt vấn đề:** Bài toán phát hiện vật cản `≤ 20 cm`, đặc điểm đầu ra xung số `ECHO` của HC-SR04, mục tiêu đối chứng song song nhánh xử lý Số (**DSP**) và Tương tự (**ASP**). | Sơ đồ khối tổng quan hệ thống |
| **2** | **Đặc trưng cảm biến HC-SR04 & Hiệu chuẩn tĩnh:** Công thức $d = t_{\mu\text{s}}/58$, kết quả đo 8 mốc `5–50 cm`, Bias/RMSE trước & sau hiệu chuẩn OLS $d_{\text{corr}} = a\,d_{\text{meas}} + b$. | `fig1_calibration.png` + Bảng 1 |
| **3** | **Ảnh hưởng vật liệu & góc nghiêng:** Khảo sát phản xạ/hấp thụ sóng `40 kHz` tại `20 cm` trên vải, mút xốp, bìa cứng và sách nghiêng `15°–45°`; phân biệt **mẫu không hợp lệ (`valid=0`)** với **mẫu hợp lệ nhưng sai lệch lớn (`|d_đo − 20| > 10 cm`, như `45°` lệch `+53.21 cm`, 100% mẫu vượt `10 cm`)**. | `fig5_surface_angle.png` + Bảng 2 |
| **4** | **Thiết kế mạch điều hòa tín hiệu tương tự (`PWM-DAC` + `RC` + `2× OP07CP`):** Giải thích Fast-PWM `976.56 Hz`, lọc thông thấp RC thụ động bậc 1 (`10 kΩ + 10 µF`), `OP07CP #1` buffer và `OP07CP #2` comparator trên nguồn `2S 18650` + cầu chia `1:2` bảo vệ `A2`/`A3`. | Sơ đồ nguyên lý ASCII / ảnh chụp mạch thật |
| **5** | **Chứng minh vai trò tầng Buffer (`OP07CP #1`):** Đáp ứng bước mạch RC có buffer (`Vf = 3.616 V`, `τ = 98.60 ms`, $C_{\text{est}} = 9.86\,\mu\text{F}$) và đối chứng khi bỏ buffer gắn tải `20 kΩ` (`Vf = 2.404 V` còn `66.5%`, biên độ bước `ΔV` còn `67.3%`, `τ = 67.98 ms` — khớp lý thuyết `66.7%`, `66.7 ms`). | `fig3_rc_step_response.png` + Bảng 4 |
| **6** | **Xử lý tín hiệu số (DSP) & Bộ lọc Kalman 2 trạng thái:** Chuỗi lọc realtime trên UNO (`Raw`, `Median 5`, `EMA α=0.30`) và **Kalman CV $[d, v]^T$ + Innovation Gate + vùng theo dõi `2–50 cm`** chạy offline trên cùng tập `eval_mask` (`176/180` mẫu, giảm nhiễu cao tần từ `9.824 cm` xuống `0.832 cm`). | `fig2_filters_compare.png` + Bảng 3 |
| **7** | **Đối chứng toàn hệ thống `SW` vs `HW_OPAMP`:** Bảng chéo `2×2 SW × HW` trên `180` mẫu (`77.22%` đồng thuận đặc tính quyết định — `37/41 = 90.24%` mẫu khác biệt tập trung tại đoạn giữ chốt hysteresis `7.4–11.0 s` quanh `21.03 cm`, cùng lưu ý `OP07 #2` lật quanh `PWM 154/155 ≈ 3.03–3.05 V` tại `~19.5 cm`). | `fig4_sw_vs_hw.png` |
| **8** | **Phân tích cận cảnh nhiễu & liên hệ mô hình RC:** Xung cảnh báo ngắn trên `HW` khi tay vẫy tạo gai đơn (`4.5 s` & `4.9 s` trong `motion.csv`, `SW=0` giữ ổn định); kiểm chứng định lượng từ `τ = 98.6 ms` của `Fig3` dự đoán `V_OP1(4.6 s) ≈ 3.000 V` khớp thực đo **`3.001 V`** trên `Fig6`. | `fig6_boundary_zoom.png` |
| **9** | **Kết luận & Hướng cải tiến:** Tổng hợp đóng góp, thừa nhận trung thực hạn chế (PWM vòng qua UNO, mạch lọc RC thụ động bậc 1 chưa phải Butterworth bậc 2, Kalman chạy offline có vùng mất bám `>50 cm`), đề xuất hướng nghiên cứu mạch đọc thẳng `ECHO` bằng `RC + LM393`. | Bảng tổng kết & hướng phát triển |

---

## 2. Bảng Công thức Toán học & Thiết kế Cốt lõi (để đưa vào Báo cáo / Slide)

1. **Nguyên lý Time-of-Flight (HC-SR04):**
   $$d_{\text{cm}} = \frac{c \cdot t_{\text{ECHO}}}{2} \approx \frac{t_{\mu\text{s}}}{58} \quad (c \approx 343\text{ m/s ở }20\,^\circ\text{C})$$
2. **Hiệu chuẩn tĩnh bằng Hồi quy tuyến tính (OLS):**
   $$d_{\text{corr}} = a \cdot d_{\text{meas}} + b, \qquad \text{Bias} = \frac{1}{N}\sum_{i=1}^N (x_i - x_{\text{true}}), \qquad \text{RMSE} = \sqrt{\frac{1}{N}\sum_{i=1}^N (x_i - x_{\text{true}})^2}$$
3. **Chuyển đổi khoảng cách → PWM → Điện áp DC (`Timer0 Fast-PWM` ≈ `976.56 Hz`):**
   $$\text{PWM} = \text{round}(135 + \text{clamp}(d,\,0,\,50)) \in [135,\,185], \qquad V_{\text{target}} = 5.0 \times \frac{\text{PWM} + 1}{256}$$
   * Mốc `0 cm` (`PWM = 135`): `2.656 V`; mốc `20 cm` (`PWM = 155`): `3.047 V`; mốc `50 cm` (`PWM = 185`): `3.633 V`.
   * Giữ dải `2.66–3.63 V` nằm gọn ở giữa vùng làm việc tuyến tính (common-mode & output swing) của `OP07CP` trên nguồn `2S 18650`, đồng thời $|V_{\text{dist}} - V_{\text{ref}}| \le 0.586\text{ V} < 0.7\text{ V}$ tạo khoảng dự phòng an toàn với các biến thể op-amp có cặp diode kẹp đầu vào.
4. **Mạch lọc thông thấp RC bậc 1 (không phải Butterworth bậc 2) & Chứng minh tầng Buffer:**
   $$\tau = R_1 C_1 = 10\text{ k}\Omega \times 10\,\mu\text{F} = 100\text{ ms}, \qquad f_c = \frac{1}{2\pi R_1 C_1} \approx 1.59\text{ Hz}$$
   $$V(t) = V_0 + (V_f - V_0)\left(1 - e^{-t/\tau}\right), \qquad V(\tau) = V_0 + 0.6321\,(V_f - V_0) \implies C_{\text{est}} = \frac{\tau_{\text{meas}}}{R_{\text{th}}}$$
   * **Có Buffer `OP07 #1`:** trở kháng vào rất lớn → $R_{\text{th}} = R_1 = 10\text{ k}\Omega$, $\tau = 100\text{ ms}$, biên độ đạt `100%`.
   * **Không Buffer (tải $R_L = 10\text{ k}\Omega$):** áp còn `50%` và $R_{\text{th}} = 10\text{ k}\Omega \parallel 10\text{ k}\Omega = 5\text{ k}\Omega \implies \tau \approx 50\text{ ms}$. *(Nếu dùng tải $R_L = 20\text{ k}\Omega$: áp còn `66.7%` và $R_{\text{th}} = 6.67\text{ k}\Omega \implies \tau \approx 66.7\text{ ms}$).*
5. **Tương đương toán học `EMA ↔ Kalman 1D xác lập` (mô hình random walk 1D, điểm nhấn lý thuyết):**
   $$y[n] = \alpha x[n] + (1 - \alpha)y[n - 1] \quad (\alpha = 0.30)$$
   Ở trạng thái xác lập của Kalman 1D ($x_k = x_{k-1}$), hệ số lọc hội tụ về hằng số $K_\infty = \alpha$, ứng với tỷ số nhiễu:
   $$\frac{Q}{R} = \frac{K_\infty^2}{1 - K_\infty} = \frac{0.30^2}{1 - 0.30} \approx 0.1286$$
6. **Bộ lọc Kalman 2 trạng thái (`Constant-Velocity`, chạy offline trong Python):**
   $$\mathbf{x}_k = \begin{bmatrix} d_k \\ v_k \end{bmatrix}, \quad \mathbf{F}_k = \begin{bmatrix} 1 & \Delta t_k \\ 0 & 1 \end{bmatrix}, \quad \mathbf{Q}_k = q_a \begin{bmatrix} \frac{\Delta t_k^4}{4} & \frac{\Delta t_k^3}{2} \\ \frac{\Delta t_k^3}{2} & \Delta t_k^2 \end{bmatrix}, \quad \mathbf{H} = \begin{bmatrix} 1 & 0 \end{bmatrix}$$
   * Khởi tạo/tái khởi tạo $P_v = 400\text{ (cm/s)}^2$ ($\sigma_v = 20\text{ cm/s}$), giới hạn vận tốc $|v| \le 100\text{ cm/s}$, vùng theo dõi mục tiêu `[2, 50] cm` (`out_of_range` tách riêng), dùng $R_{\text{thiết kế}} = \max(R_{\text{median}},\,0.04)\text{ cm}^2$.
   * **Innovation Gate & Mất bám:** $y_k = z_k - \hat{d}_{k|k-1}$, $S_k = P_{k|k-1}^{(0,0)} + R$. Nếu $|y_k| > \max(3.5\sqrt{S_k},\,2.5\text{ cm})$ → loại gai 1 mẫu (Predict-only); re-init khi có $\ge 2$ mẫu gated in-range liên tiếp cách nhau `< 5 cm`; nếu thời gian không cập nhật (invalid/out-of-range/gated) vượt `0.5 s` hoặc vị trí dự đoán vượt `[2, 400] cm` → đánh dấu **mất bám** (`NaN`) và chỉ tái bắt mục tiêu khi có `2` mẫu in-range nhất quán `< 5 cm`.
   * Cập nhật hiệp phương sai bằng **dạng Joseph** ($\mathbf{P}_k = (\mathbf{I}-\mathbf{K}_k\mathbf{H})\mathbf{P}_{k|k-1}(\mathbf{I}-\mathbf{K}_k\mathbf{H})^T + R\mathbf{K}_k\mathbf{K}_k^T$) để đảm bảo $\mathbf{P}_k$ luôn đối xứng xác định dương.

---

## 3. Số Liệu Thực Nghiệm Đã Kiểm Chứng (Đo ngày `20/12/2026`)

> **Số liệu kiểm tra phần cứng đã quan sát trên bàn** *(từ các log CSV thực tế)*:
> * Nguồn pin `2S 18650`: mỗi cell đo quanh `~3.85–3.96 V` → tổng danh định `~7.7–7.92 V`.
> * `OP07CP #1` (Buffer): `OP1` bám `D5` sai lệch tĩnh `~0.01–0.03 V` (lưu ý bước lượng tử ADC qua cầu chia `1:2` là $\Delta V \approx 9.78\text{ mV}$).
> * `OP07CP #2` (Comparator + cầu chia `1:2` tại `A3`): 2 mức bão hòa đo được là **`0.70 V`** (`LOW`) và **`7.22 V`** (`HIGH`). Trong các đoạn xác lập, ranh giới chuyển mức thực nghiệm nằm giữa `PWM 154` (`3.027 V`, `HW=1`) và `PWM 155` (`3.047 V`, `HW=0`, ứng với `~19.5 cm` so với ngưỡng thiết kế `20 cm`).
> * Trong `motion.csv`: 2 gai tay đơn tại `t = 4.5 s` (`10.72 cm`) và `4.9 s` (`11.74 cm`) làm `OP2` bật xung ngắn `7.21 V` (`4.6 s`) và `7.20 V` (`5.0 s`), trong khi `SW` (`Median 5`) giữ ổn định `0`. Khi giữ vật quanh `21 cm` trong đoạn `7.4–11.0 s` (`median` đoạn `21.03 cm`, có mẫu ngoại lai `19.72–58.29 cm`), `SW=1` giữ chốt nhờ hysteresis còn `HW=0`.

### Bảng 1 — Hiệu chuẩn tĩnh HC-SR04 (từ `data_calib/`)
* Phương trình hồi quy OLS: $d_{\text{corr}} = 1.00160 \cdot d_{\text{meas}} - 0.09880\text{ cm}$ ($R^2 = 0.99816$)
* RMSE in-sample: **`0.614 cm`** → **`0.611 cm`** | **LODO CV RMSE:** **`0.698 cm`** (lệch chéo tăng so với `0.614 cm` → **giữ nguyên `CAL_A = 1.000f, CAL_B = 0.000f`** trên firmware) | $R_{\text{20}} = 0.1922\text{ cm}^2$, $R_{\text{median}} = R_{\text{dùng}} = 0.1677\text{ cm}^2$ ($\sigma_{\text{thiết kế}} = 0.410\text{ cm}$)

| Mốc chuẩn (cm) | Số mẫu (`N_valid / N_total`) | Mean (cm) | Bias (cm) | Std (cm) | RMSE (cm) | Trạng thái |
|---:|---:|---:|---:|---:|---:|:---|
| 5 | `40 / 40` (`100.0%`) | `5.22` | `+0.22` | `0.01` | `0.22` | OK |
| 10 | `40 / 40` (`100.0%`) | `9.39` | `-0.61` | `0.60` | `0.85` | OK |
| 15 | `40 / 40` (`100.0%`) | `15.76` | `+0.76` | `0.50` | `0.91` | OK |
| 20 | `40 / 40` (`100.0%`) | `20.64` | `+0.64` | `0.44` | `0.78` | OK |
| 25 | `40 / 40` (`100.0%`) | `24.39` | `-0.61` | `0.41` | `0.73` | OK |
| 30 | `40 / 40` (`100.0%`) | `30.03` | `+0.03` | `0.32` | `0.31` | OK |
| 40 | `40 / 40` (`100.0%`) | `40.05` | `+0.05` | `0.17` | `0.17` | OK |
| 50 | `40 / 40` (`100.0%`) | `49.98` | `-0.02` | `0.41` | `0.41` | OK |

*(Lưu ý trung thực quanh ngưỡng thiết kế: tại mốc tĩnh `20 cm`, Mean thực đo là `20.64 cm` nên cả `40/40` mẫu trong file này đều có `SW = 0, HW = 0` — phản ánh giới hạn phân giải/lệch tuyến tính tự nhiên `±0.6 cm` của cảm biến siêu âm giá rẻ ngay tại biên `20 cm`.)*

### Bảng 2 — Ảnh hưởng vật liệu & góc nghiêng tại `20.0 cm` (từ `data_surface/`)
| Điều kiện | Hợp lệ (`N_valid / N_total`) | Không hợp lệ (`%`) | $\|d_{\text{đo}} - 20\| > 10\text{ cm}$ (`% trên N_valid`) | Mean (cm) | Bias (cm) | Std (cm) |
|:---|---:|---:|---:|---:|---:|---:|
| `vai_0deg` | `40 / 40` | `0.0%` | `0.0%` | `19.40` | `-0.60` | `0.55` |
| `mut_0deg` | `40 / 40` | `0.0%` | `0.0%` | `19.35` | `-0.65` | `0.46` |
| `bia_0deg` | `40 / 40` | `0.0%` | `0.0%` | `19.18` | `-0.82` | `0.29` |
| `sach_15deg` | `40 / 40` | `0.0%` | `0.0%` | `21.53` | `+1.53` | `0.47` |
| `sach_30deg` | `40 / 40` | `0.0%` | `0.0%` | `22.56` | `+2.56` | `0.77` |
| `sach_45deg` | `40 / 40` | `0.0%` | **`100.0%`** | `73.21` | **`+53.21`** | `0.37` |

*(Ghi chú diễn giải: CSV chứng minh tại `45°` toàn bộ `40/40` mẫu có sai số `|d_đo − 20| > 10 cm` với độ chụm rất cao `73.21 ± 0.37 cm`; giả thuyết vật lý hợp lý nhất là tia phản xạ gương `40 kHz` bị hắt lệch sang vật cản/tường nền phía sau thay vì quay thẳng về đầu thu.)*

### Bảng 3 — So sánh 4 thuật toán lọc số trên `motion.csv` (`180/180` mẫu hợp lệ, đánh giá cùng `eval_mask`)
* **Coverage Kalman:** **`176 / 180` (`97.8%`)** | Out-of-range (`>50 cm`): `11`, GateExceeded: `13`, Rejected: `10`, Re-init: `3`, Predict-only: `17`, LostTrack: `1` (mất bám cuối chuỗi `17.7–17.9 s` sau khi mục tiêu ra ngoài `>50 cm` quá `0.5 s`)
* **Đồng thuận `SW vs HW_OPAMP` (trên toàn bộ `180` mẫu hợp lệ):** **`77.22%`** (lệch `41` mẫu) | $P(\text{HW}=1 \mid \text{SW}=1) =$ **`55/93` (`59.1%`)** | **Bảng chéo:** `(0,0)=84, (1,1)=55, (1,0)=38, (0,1)=3` | Độ lệch tổng hợp $V_{\text{OP1}}$ vs $V_{\text{target}}$: **RMSE = `44.7 mV`**

| Thuật toán | Nhiễu cao tần (`cm`) | Std tổng (`cm`) | Lệch `> 3 cm` vs Med | Môi trường chạy |
|:---|---:|---:|---:|:---|
| Raw | `9.824` | `19.063` | `16` | UNO R3 (gốc) |
| Median 5 mẫu | `3.080` | `11.049` | `0` | UNO R3 (realtime) |
| EMA ($\alpha = 0.30$) | `3.076` | `11.716` | `23` | UNO R3 (realtime) |
| Kalman CV $[d,v]^T$ | **`0.832`** | `8.592` | `8` | Python (offline + Gate + TrackRange) |

*(Lưu ý nhận xét trung thực: (1) hai nhánh `SW` và `HW` dùng chung nguồn `HC-SR04 → UNO` nên đây là đối chứng hai chuỗi xử lý chứ không phải hai cảm biến dự phòng độc lập; (2) con số **`77.22%`** là độ đồng thuận trạng thái quyết định giữa hai nhánh, **không** phải độ chính xác phát hiện vật cản — thực tế **`37/41` mẫu khác biệt (`90.24%`)** tập trung có chủ đích tại đoạn dừng `7.4–11.0 s` quanh `21.03 cm`, nơi `SW` giữ chốt cảnh báo nhờ hysteresis `20/22 cm` còn `HW` nhả vì đã vượt ngưỡng so sánh phần cứng.)*

### Bảng 4 — Đáp ứng bước mạch lọc RC & chứng minh tác dụng Buffer `OP07CP #1` (`step_buffered.csv` & `step_nobuffer.csv`)
| Cấu hình | $V_0$ (V) | $V_f$ (V) | Biên độ bước $\Delta V$ (V) | $\tau_{63.2\%}$ (ms) | $\tau_{\text{LSQ}}$ tự do (ms) | $C_{\text{est}}$ (µF) |
|:---|---:|---:|---:|---:|---:|---:|
| Có Buffer `OP07CP #1` ($R_{\text{th}} = 10\text{ k}\Omega$, lý thuyết `100.0 ms`, `100%`) | `2.647` | `3.616` | `0.969` | **`98.60`** | `100.46` (`RMSE 4.75 mV`) | **`9.86`** |
| Không Buffer + tải `20 kΩ` ($R_{\text{th}} = 6.67\text{ k}\Omega$, lý thuyết `66.7 ms`, `66.7%`) | `1.752` | **`2.404`** | **`0.652`** | **`67.98`** | `66.79` (`RMSE 4.59 mV`) | **`10.20`** |

*(Đối chứng định lượng: khi bỏ buffer với tải `R_L = 20 kΩ` gồm cầu chia `R3 + R4`, tỷ số điện áp xác lập $V_f(\text{4B})/V_f(\text{4A}) = 2.404/3.616 = \mathbf{66.48\%}$ và tỷ số biên độ bước $\Delta V(\text{4B})/\Delta V(\text{4A}) = 0.652/0.969 = \mathbf{67.29\%}$ — khớp sát phân áp lý thuyết $20/(10+20) = \mathbf{66.67\%}$, và $\tau$ rút ngắn về `67.98 ms` khớp `66.67 ms`. Nếu có thêm 2 trở mắc nhánh tải `10 kΩ` song song, biên độ sẽ tụt còn `50%` và $\tau \approx 50\text{ ms}$.)*

---

## 4. Bộ 10 Câu hỏi Vấn đáp Bách Khoa & Cách Trả lời Ăn điểm

1. **Hỏi:** *Tầng ra `OP07CP #2` làm comparator có cần điện trở pull-up lên `5 V` không?*
   **Đáp:** Không. `OP07CP` có tầng ra kéo-đẩy (**Class-AB push-pull**), tự cấp dòng và tự hút dòng; chỉ comparator cực thu hở (**open-collector**) như `LM393` mới cần pull-up. Thực tế đo trên mạch cho thấy `OP2` tự kéo từ `0.70 V` lên `7.20 V` không cần pull-up.

2. **Hỏi:** *Tại sao `OP07CP #1` không nhận thẳng tín hiệu tương tự từ HC-SR04 mà phải qua UNO tạo PWM rồi mới vào op-amp?*
   **Đáp:** HC-SR04 chỉ xuất xung vuông số `ECHO` có độ rộng $t \approx 58\,d_{\text{cm}}\,\mu\text{s}$ (`~1.16 ms` tại `20 cm`) chứ không có ngõ ra analog. Nếu lọc trung bình thẳng xung `ECHO` bằng `10 kΩ + 10 µF`: với chu kỳ kích `60 ms` thì duty chỉ `~1.93%` (`~96.7 mV`), còn với chu kỳ `100 ms` của firmware thì duty chỉ `~1.16%` (`~58 mV`) — quá nhỏ, gợn sóng lớn và nằm ngoài vùng common-mode tuyến tính của `OP07CP`. Vì vậy hệ thống dùng `PWM-DAC` để chuẩn hóa về miền `2.66–3.63 V` phục vụ đối chứng `DSP ↔ ASP` trên cùng dữ liệu cảm biến; còn hướng nghiên cứu bỏ vòng UNO sẽ dùng mạch nạp-xả-so sánh chuyên dụng (ví dụ `RC + LM393`).

3. **Hỏi:** *Sao phải cấp nguồn `2S 18650` (`~7.9 V`) cho `OP07CP` mà không lấy `5 V` USB, và `A2`/`A3` có bị quá áp không?*
   **Đáp:** Datasheet TI (`SLOS099`) của `OP07CP` khuyến nghị nguồn đơn tối thiểu **`6 V`** (`±3 V`), không phải op-amp rail-to-rail (mỗi biên mất `~1.4–2.0 V`). Nguồn `2S 18650` giúp `OP07CP` chạy trong vùng tuyến tính, còn hai chân `A2`, `A3` đều đi qua **cầu chia đôi `10 kΩ + 10 kΩ`**: kể cả `OP2` vọt `7.22 V` (hoặc pin đầy `8.4 V`) thì áp vào chân UNO tối đa chỉ `3.61–4.20 V < 5 V`.

4. **Hỏi:** *Tại sao chọn dải `PWM 135..185` thay vì `0..255`?*
   **Đáp:** Lý do chính là giữ toàn bộ tín hiệu `2.66–3.63 V` nằm giữa vùng hoạt động common-mode và output swing tuyến tính của `OP07CP` trên nguồn `2S 18650` *(TI `SLOS099` chỉ công bố $V_{ICR} = \pm 13\text{ V}$ ở nguồn `±15 V`, nên cần khoảng dự phòng lớn ở hai biên)*. Lý do phụ là giữ $|V_{\text{dist}} - V_{\text{ref}}| \le 0.59\text{ V} < 0.7\text{ V}$ để tạo khoảng dự phòng an toàn với các biến thể op-amp chính xác có diode kẹp ngược song song đầu vào *(riêng TI `SLOS099` chịu vi sai tới `±30 V`)*.

5. **Hỏi:** *ADC của UNO có trở kháng vào rất cao rồi, tầng đệm `OP07CP #1` có thừa không?*
   **Đáp:** Nếu chỉ nối vào ADC thì ảnh hưởng tải nhỏ, nhưng một khi mắc tải phía sau (như cầu phân áp bảo vệ `A2`, LED hoặc mạch so sánh), không có buffer sẽ làm sụt áp và co ngắn hằng số thời gian RC. Thực nghiệm đối chứng trực tiếp trên [fig3_rc_step_response.png](../plots/fig3_rc_step_response.png) cho thấy: khi giữ buffer `OP07CP #1`, điện áp xác lập đạt **`3.616 V`** ($\Delta V = 0.969\text{ V}$) và $\tau = 98.60\text{ ms}$ ($\tau_{\text{LSQ}} = 100.46\text{ ms}$, $C_{\text{est}} = 9.86\,\mu\text{F}$); còn khi tháo buffer để tụ `C1` gánh thẳng cầu chia `20 kΩ` (`R3 + R4`), $V_f$ sụt còn **`2.404 V`** (`66.48%`), biên độ bước $\Delta V$ còn **`0.652 V`** (`67.29%`) và $\tau$ tụt về **`67.98 ms`** ($\tau_{\text{LSQ}} = 66.79\text{ ms}$, $C_{\text{est}} = 10.20\,\mu\text{F}$) — khớp lý thuyết phân áp `66.67%` và $R_{\text{th}} = 6.67\text{ k}\Omega \Rightarrow \tau = 66.67\text{ ms}$.

6. **Hỏi:** *Mạch lọc trên breadboard có phải là lọc Butterworth không? Có nâng được không?*
   **Đáp:** Mạch đang lắp là **lọc thông thấp RC thụ động bậc 1** ($f_c \approx 1.59\text{ Hz}$, `-20 dB/dec`) — tuy về toán học hàm truyền bậc 1 trùng dạng Butterworth bậc 1, nhưng hệ chưa triển khai mạch lọc chủ động **Butterworth bậc 2 (Sallen-Key)**. Lý do không lắp Sallen-Key bậc 2 trên breadboard là tụ `10 µF` đang có là **tụ hóa phân cực**, nếu đặt ở nhánh hồi tiếp có nguy cơ chịu áp ngược quá độ khi tín hiệu giảm đột ngột, đồng thời việc tăng bậc lọc tại cùng tần số cắt làm tăng độ trễ quá độ và độ phức tạp chỉnh định.

7. **Hỏi:** *Tại sao trên `motion.csv` / `vai_0deg.csv` có đoạn `OP2` bật/tắt ngắn còn nhánh `SW` giữ ổn định?*
   **Đáp:** Vì `OP07CP #2` chạy comparator hở vòng (chưa có hồi tiếp dương *Schmitt trigger* ở phần cứng) nên trong `motion.csv`, chỉ 1 gai đơn khi tay vẫy tại `t = 4.5 s` (`10.72 cm`, ứng với `PWM 146 ⇒ V_target = 2.871 V`) và `4.9 s` (`11.74 cm`) làm tụ RC sụt xuống `3.001 V` (`4.6 s`) / `3.011 V` (`5.0 s`) (`< V_ref`) và kích `OP2` vọt lên `7.214 V` / `7.195 V` (`HW=1`), trong khi `SW` (`Median 5`) lọc sạch gai và giữ ổn định `SW=0`. Đáng chú ý, áp dụng chính hằng số thời gian $\tau = 98.6\text{ ms}$ đo độc lập từ `Fig3` cho gai đầu tiên: $V_{\text{OP1}}(4.6\text{ s}) \approx 2.871 + (3.226 - 2.871)e^{-100/98.6} \approx 3.000\text{ V}$, khớp sát thực đo **`3.001 V`** *(lưu ý kỹ thuật: không kết luận độ rộng xung analog chính xác bằng `100 ms`, vì ADC `A3` lấy mẫu rời rạc mỗi `100 ms`)*. Tương tự quanh ngưỡng `20 cm` (`vai_0deg.csv`: `HW` đảo 5 lần còn `SW=1` giữ 40/40 mẫu; `motion.csv` đoạn `7.4–11.0 s`: `SW=1` giữ chốt quanh `21.03 cm` nhờ hysteresis `20/22 cm`).

8. **Hỏi:** *Tại sao trong code lại đọc `A2`/`A3` TRƯỚC khi gọi `analogWrite(PIN_PWM_DIST, nextPwm)`?*
   **Đáp:** Vì mạch lọc RC có $\tau = 100\text{ ms}$. Nếu vừa đổi PWM đã đọc ADC ngay (`~0.1 ms` sau), tụ mới kịp đổi `0.1%` điện áp nên số đọc bị lệch hẳn một chu kỳ. Đọc `A2`/`A3` ở đầu chu kỳ `100 ms` tiếp theo giúp `v_op1` phản ánh đúng `1 τ` (`63.2%` đáp ứng bước) của `v_target` chu kỳ trước.

9. **Hỏi:** *Bộ lọc `EMA` khác gì `Kalman 1D`? Tại sao lại chọn `Kalman 2 trạng thái` và chạy offline?*
   **Đáp:** `Kalman 1D` (mô hình random walk) với $Q, R$ cố định hội tụ về bộ lọc `EMA` (`EMA α = 0.30` tương ứng $Q/R \approx 0.1286$). `Kalman 2 trạng thái [d, v]^T` mô hình hóa thêm vận tốc giúp **giảm trễ pha** khi vật cản chuyển động đều, kết hợp **Innovation Gate** chống gai, giới hạn vùng theo dõi mục tiêu **`2–50 cm`** (`|v| ≤ 100 cm/s`, `P_v = 400`), và cơ chế **mất bám** sau `0.5 s` không cập nhật (chỉ tái bắt khi có 2 mẫu nhất quán `< 5 cm`). Phần tham số $R$ cần phân biệt $R_{\text{thực nghiệm}}$ (`R_20`, `R_median`) với $R_{\text{thiết kế}} = \max(R_{\text{median}}, 0.04)\text{ cm}^2$ để tránh suy biến khi dữ liệu tĩnh bị lượng tử phẳng. Nhóm chạy Kalman offline trong Python để so sánh công bằng trên **cùng một tập `eval_mask`**.

10. **Hỏi:** *Nếu dùng cho xe chạy thật, hạn chế lớn nhất của hệ hiện tại là gì và hướng cải tiến thế nào?*
    **Đáp:** Có 4 hạn chế chính: (1) vòng lặp `PWM → RC` thêm trễ `~100 ms`, chiếm `D5/D6` và dùng chung nguồn dữ liệu `HC-SR04 → UNO` với nhánh `SW`; (2) `OP07CP` có $V_{OL} \approx 0.70\text{ V}$ và cần nguồn `≥ 6 V`; (3) độ rộng chùm siêu âm dễ bắt phản xạ nền khi vật nghiêng `45°` hoặc ra ngoài trục; (4) `Kalman CV` nhạy với bước nhảy lớn nếu không có giới hạn vùng theo dõi và xác nhận tái bám. Hướng nghiên cứu tiếp theo là tách nhánh analog đọc thẳng `ECHO` bằng mạch nạp-xả `RC + comparator 5 V (LM393)` có thiết kế đầy đủ mạch xả đồng bộ, ngưỡng so sánh và chốt trạng thái, đồng thời kiểm chứng chạy `Kalman` trực tiếp trên UNO R3.
