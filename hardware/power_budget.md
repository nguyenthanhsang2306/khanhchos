# Phân Tích Ngân Sách Nguồn & Quy Tắc An Toàn Điện — KhanhChos Xiaozhi ESP32-S3 (`Rev A`)

> [!CAUTION]
> **Chính sách nguồn hiện hành (`GAP-01` — USB-Only):**
> - Toàn bộ Bước 1–8 **CHỈ dùng nguồn `5 V` từ cổng `USB-UART (CH343P)`**.
> - **CẤM** đấu 2 viên pin `16340` và mạch sạc xả `5 V 2 A` (ghi đè `README.md §3`) cho tới khi đóng đủ hồ sơ `GAP-01` (hóa học cell, BMS, `R_PROG` IC sạc, cách ly chống đẩy ngược `5 V`).

---

## 1. Quy ước mức độ tin cậy số liệu

Mọi thông số dòng điện và công suất dưới đây tách biệt rõ 3 nhãn chứng cứ:
- **`[Datasheet]`**: Thông số lấy từ tài liệu kỹ thuật linh kiện (`ESP32-S3`, `INMP441`, `OV2640`, `MAX98357A`, `AMS1117-3.3` / `1117C 33`, dây đồng chuẩn).
- **`[Estimated]`**: Ước lượng kỹ thuật theo tải điển hình hoặc tham số trong `hardware/pinmap.json` (chưa đo trực tiếp bằng đồng hồ dòng / INA219).
- **`[Measured]`**: Thông số đã quan sát trực tiếp từ log phần cứng thật (`NHAT_KY_TIEN_DO.md` Bước 1 & Bước 3). **Lưu ý:** Dự án chưa đo dòng `mA` bằng ampe kế/INA219 nên các ô dòng đo thực tế được ghi rõ là *Chưa đo trực tiếp*.

---

## 2. Ngân sách theo từng đường nguồn (Per-Rail Power Budget)

### 2.1. Đường nguồn `5V_USB` (Ngõ vào USB-C `CH343P`) — Phân tích theo chế độ đỉnh

Toàn bộ dòng qua LDO `1117C 33` (`3V3_LDO`) đều được cấp từ ngõ vào `5V_USB`. Bảng dưới tách rõ cấu hình hiện tại (chưa có ampli) và đỉnh đồng thời khi lắp đủ linh kiện:

| Chế độ vận hành | Thành phần dòng cộng vào `5V_USB` (`mA`) | Tổng đỉnh `5V_USB` (`mA`) | So với cổng USB 2.0 (`500 mA`) | Khuyến nghị cấp nguồn |
| :--- | :--- | :---: | :---: | :--- |
| **Chế độ A — Hiện tại (Không ampli, không camera)** | `376.4 mA` qua `1117C 33` (`340` Wi-Fi TX + `35` BL + `1.4` mic) + `15 mA` (`CH343P` & tĩnh LDO) + `15 mA` (`ST7789 VCC` qua `U7`) | **`406.4 mA`** `[Estimated]` | Đạt (`81.3%`) | Cổng USB 2.0 / USB-C máy tính chạy được |
| **Chế độ B — Hội thoại có ampli `MAX98357A` (không camera)** | `376.4 mA` (`3V3_LDO`) + `15 mA` (`CH343P/LDO`) + `15 mA` (`ST7789`) + `280 mA` (`MAX98357A` đỉnh loa `8 Ω`) | **`686.4 mA`** `[Datasheet / Estimated]` | **Vượt `500 mA`** | Dùng **hub USB có nguồn ngoài hoặc adapter `5 V >= 1.5–2 A`** *(cổng USB 3.0 trên PC vẫn chỉ bảo đảm `500 mA` cho `CH343P` USB 2.0 Full-Speed)*; lắp tụ `100 µF + 0.1 µF` sát ampli |
| **Chế độ C — Đỉnh đồng thời (Wi-Fi TX + OV2640 + Loa + LCD)** | `496.4 mA` (`3V3_LDO` gồm `120 mA` OV2640) + `15 mA` (`CH343P/LDO`) + `15 mA` (`ST7789`) + `280 mA` (`MAX98357A`) | **`806.4 mA`** `[Datasheet / Estimated]` | **Vượt `500 mA` mạnh** | **Không dùng cổng USB máy tính trực tiếp**; bắt buộc nguồn USB hub cấp điện ngoài hoặc adapter ổn áp `5 V >= 1.5–2 A` (có cầu đo áp `5V` & `3V3` trước khi bật đồng thời) |

*(Lưu ý nhóm chân PSRAM: mặt sau PCB `V1695` in ký hiệu nhóm PSRAM ở `GPIO35–37`, còn validator phần mềm bảo vệ toàn bộ dải Octal Flash/PSRAM `GPIO33–37` theo thiết kế N16R8.)*

### 2.2. Đường nguồn `3.3V_LDO` (Ngõ ra IC `1117C 33` trên PCB `V1695`)

| Thiết bị / Nhánh tải | Trạng thái phần cứng | Dòng (`mA`) | Nhãn chứng cứ | Ghi chú kỹ thuật |
| :--- | :--- | :---: | :--- | :--- |
| **`ESP32-S3` lõi + Flash + PSRAM + đỉnh Wi-Fi TX** | Đã chạy Bước 1, 3 (chưa Wi-Fi TX) | `340 mA` *(đỉnh Wi-Fi TX)* | `[Datasheet]` (`pinmap.json`) | Đã chạy không Wi-Fi với `Internal free = 345–356 KB`, `PSRAM free = 8.27–8.38 MB`, `rst = 1` `[Measured]` |
| **Đèn nền màn `ST7789_BL` (qua transistor `U6`)** | Đã chạy Bước 3 | `35 mA` | `[Estimated]` (`pinmap.json`) | Đấu trực tiếp `BL -> 3V3`; tránh nhầm chân `EN` ngay dưới `3V3` trên `V1695` |
| **Micro `INMP441` (`VDD = 3.3 V`)** | Chờ Bước 4 | `1.4 mA` | `[Datasheet]` (`INMP441`) | Tối đa cho phép `3.6 V`; **TUYỆT ĐỐI không cấp `5 V`** |
| **Camera `TY-OV2640-V1.0` (khi kích hoạt theo yêu cầu)** | Chờ Bước 6 | `120 mA` *(đỉnh chụp)* | `[Datasheet]` (`pinmap.json`) | Chỉ cấp xung/chụp theo yêu cầu (on-demand) để giảm nhiệt cho `1117C 33` |
| **Tổng ngân sách `3.3V_LDO` (tất cả tải đồng thời)** | Cấu hình tích hợp | **`496.4 mA`** | `[Estimated]` | Nằm dưới **`550 mA`** khuyến nghị và **`800 mA`** tối đa của `AMS1117-3.3 / 1117C 33` `[Datasheet]` |

> [!NOTE]
> **Kiểm tra tản nhiệt `1117C 33` `[Estimated]`:** Với `V_in = 5.0 V`, `V_out = 3.3 V` (`ΔV = 1.7 V`), ở dòng `496.4 mA` công suất tỏa nhiệt trên LDO là $P_{\text{LDO}} = 1.7\text{ V} \times 0.4964\text{ A} \approx 0.84\text{ W}$. Do đó tách `ST7789 VCC` sang `5 V` (dùng LDO `U7` riêng trên bo màn) và tránh giữ camera hoạt động liên tục 100% giúp giảm nhiệt đáng kể cho `1117C 33`.

### 2.3. Đường nguồn `U7 LDO` (`W206-3.3` trên bo `1.54TFT-SPI-ST7789 Ver:1.1`)

| Hạng mục | Thông số / Đường cấp | Nhãn chứng cứ | Ghi chú |
| :--- | :--- | :--- | :--- |
| **Nguồn vào `ST7789_VCC`** | `5.0 V` (`5V_USB`) → vào LDO `U7 W206-3.3` | `[Board-Schematic / PCB]` + `[Measured-Log]` (Bước 3) | Vì PCB `V1695` chỉ có 1 chân `3V3`, nối `VCC -> 5V` và `BL -> 3V3` không cần breadboard chia `3V3` |
| **Tải logic tấm nền `ST7789V`** | `~15 mA` @ `3.3 V` (từ ngõ ra `U7`) | `[Estimated]` | 5 đường tín hiệu `SCL, SDA, RST, DC, CS` có dãy trở `470 Ω` (`471`) bảo vệ ở mức logic `3.3 V` |
| **Nhánh đèn nền `ST7789_BL`** | Nối `3.3 V` từ `V1695` → transistor `U6` (`~35 mA`) | `[Board-Schematic / PCB]` + `[Estimated]` | Đèn nền không lấy dòng từ `U7` mà qua `BL -> 3V3`; nhớ kiểm tra kỹ không chập `GND–VCC` trên bo màn trước khi cấp điện (`README.md §2`) |

### 2.4. Bằng chứng `[Measured]` hiện có từ phần cứng thật (không suy diễn dòng chưa đo)

- **Bước 1 (`01_board_info.ino`):** `reset reason = 1` (`ESP_RST_POWERON`), `Uptime 5813 → 10847 ms` không reset sụt áp, `Flash = 16.00 MiB`, `PSRAM = 8.00 MiB` (`356500 B` internal free).
- **Bước 3 (`02_st7789_test.ino` & `02b_st7789_faces.ino` v1):** Chạy ổn định ở `10 / 20 / 40 MHz` SPI (`27–28 ms/frame` tại `40 MHz`), `reset reason = 1`, `Uptime` liên tục tới `273.3 s` (~4.5 phút) không brownout (`ESP_RST_BROWNOUT`), `Internal free = 345004–345204 B`, `PSRAM free = 8268048–8384788 B`.
- **Chưa đo bằng đồng hồ / INA219:** Dòng tiêu thụ tức thời `mA` của từng khối và sụt áp `5V` / `3V3` dưới tải Wi-Fi TX + loa + camera (`Stage 3..6` trong `bringup_checklist.md` yêu cầu đo điện áp thực bằng VOM).

---

## 3. Tính toán điện trở dây đồng `0.1 mm` vs. dây `22–24 AWG`

### 3.1. Công thức tính dây đồng tráng men `0.1 mm` (`A04` — CHỈ DÙNG TÍN HIỆU)

- Điện trở suất đồng ở $20^\circ\text{C}$ `[Datasheet]`: $\rho_{\text{Cu}} \approx 1.68 \times 10^{-8}\ \Omega\cdot\text{m}$.
- Đường kính lõi $d = 0.1\ \text{mm} = 1.0 \times 10^{-4}\ \text{m} \Rightarrow r = 5.0 \times 10^{-5}\ \text{m}$.
- Tiết diện dây:
  $$A = \pi r^2 = \pi \times (5.0 \times 10^{-5}\ \text{m})^2 \approx 7.854 \times 10^{-9}\ \text{m}^2$$
- Điện trở trên mỗi mét chiều dài:
  $$\frac{R}{L} = \frac{\rho_{\text{Cu}}}{A} \approx \frac{1.68 \times 10^{-8}}{7.854 \times 10^{-9}} \approx 2.139\ \Omega/\text{m} \approx \mathbf{2.14\ \Omega/\text{m}}$$
- Với **1 cặp dây cấp nguồn / loa dài `10 cm` mỗi sợi** (tổng chiều dài vòng khép kín đi + về: $L_{\text{loop}} = 2 \times 0.10\ \text{m} = 0.20\ \text{m}$):
  $$R_{\text{loop}} = 0.20\ \text{m} \times 2.139\ \Omega/\text{m} \approx \mathbf{0.428\ \Omega} \approx \mathbf{0.43\ \Omega}$$
- Tại dòng $I = 1.0\ \text{A}$ (đỉnh dòng xung mạch boost hoặc loa/Wi-Fi):
  $$\Delta V = I \cdot R_{\text{loop}} \approx 1.0\ \text{A} \times 0.43\ \Omega = \mathbf{0.43\ V}$$
  $$P_{\text{tỏa nhiệt}} = I^2 \cdot R_{\text{loop}} \approx (1.0\ \text{A})^2 \times 0.43\ \Omega = \mathbf{0.43\ W}$$
- **Hệ quả vật lý:** Mất `0.43 V` trên một đoạn dây chỉ `10 cm` kéo đường `5.0 V` xuống `4.57 V` hoặc kéo đường `3.3 V` xuống `2.87 V` (**thấp hơn ngưỡng brownout của ESP32-S3**), đồng thời làm nóng chảy lớp men/đứt dây và suy giảm công suất loa `8 Ω`!

### 3.2. So sánh với dây nguồn & loa tiêu chuẩn (`22–24 AWG`)

| Cỡ dây | Đường kính (`mm`) | Tiết diện (`mm²`) | Điện trở / mét (`Ω/m`) `[Datasheet]` | Sụt áp qua `2×10 cm` @ `1 A` | Mức độ cho phép |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **`0.1 mm` (men đồng)** | `0.10` | `0.00785` | `~2.14 Ω/m` | **`~0.43 V`** | **CHỈ TÍN HIỆU NGẮN** (cấm nguồn & loa) |
| **`24 AWG`** | `0.511` | `0.205` | `~0.084 Ω/m` | `~0.017 V` | Đạt chuẩn tối thiểu cho `5V/GND` & loa |
| **`22 AWG`** | `0.644` | `0.326` | `~0.053 Ω/m` | `~0.011 V` | **Khuyến nghị ưu tiên** cho `5V/GND` & loa |

---

## 4. Các quy tắc an toàn điện bắt buộc (Hard-Stop Rules)

1. **Loa `8 Ω 2 W` — Quy tắc ngõ ra cầu BTL (`Bridge-Tied Load`):**
   - **TUYỆT ĐỐI không nối loa trực tiếp vào GPIO ESP32-S3** (dòng tối đa 1 chân GPIO chỉ ~`20–40 mA` @ `3.3 V`, trong khi loa `8 Ω` ở `5 V` qua Class-D cần dòng hàng trăm `mA` — nối thẳng sẽ cháy chân I/O).
   - Bắt buộc qua `MAX98357A`: nối 2 dây loa (`22–24 AWG`) **độc lập vào `OUT+` và `OUT-`**. **Cấm nối `OUT-` xuống `GND`** (Class-D BTL đảo pha hai chân ra; chập `OUT-` xuống `GND` làm đoản mạch tầng công suất).
   - Không ngoại suy công suất `3.2 W @ 4 Ω` sang loa `8 Ω`: ở `VIN = 5 V`, tải `8 Ω` cho công suất thực tế thấp hơn (`~1.56–1.8 W` `[Datasheet]`). Gắn tụ `>= 100 µF` + `0.1 µF` sát `VIN/GND` của `MAX98357A`.
2. **Micro `INMP441` — Quy tắc `3.3 V` tuyệt đối:**
   - Chân `VDD` **chỉ nhận `3.3 V`** (`1.62–3.6 V` `[Datasheet]`). Đấu nhầm `5 V` làm hỏng ASIC/MEMS ngay lập tức.
3. **Màn `ST7789 Ver:1.1` — `VCC=5V`, `BL=3V3` & kiểm tra cầu thiếc `GND–VCC`:**
   - Trước mỗi lần cắm/hàn lại màn hình, dùng đồng hồ thang thông mạch đo giữa `GND` và `VCC` trên bo màn để chắc chắn không còn cầu thiếc chập (`README.md §2`).
   - Đấu đúng `VCC -> 5V` (qua `U7`), `BL -> 3V3`; kiểm tra kỹ hàng header trên `V1695` để **không cắm nhầm `BL` vào chân `EN`** nằm ngay bên dưới `3V3`.
4. **Chống đẩy ngược hai nguồn `5 V` (Dual-5V Backfeed Guard):**
   - Không bao giờ nối đồng thời nguồn `5 V` ngoài (từ mạch boost/nguồn ngoài) vào chân `5V` của `ESP32-S3-CAM` khi đang cắm cáp `USB-C` vào máy tính nếu chưa có mạch **power-mux / diode Schottky / công tắc ngắt vật lý**. Hai bộ ổn áp/nguồn `5 V` đấu song song trực tiếp sẽ đẩy dòng ngược vào cổng USB máy tính hoặc mạch boost.
5. **Khóa an toàn Pin `16340` & Mạch `5 V 2 A` (`GAP-01` — Ghi đè `README.md §3`):**
   - Quy tắc `< 0.1 V` chênh áp trong `README.md §3` bị **VÔ HIỆU HÓA** vì:
     - Nhãn `"16340 CR123A"` rất dễ lẫn với pin sơ cấp `CR123A 3.0 V` (Lithium không sạc được — **sạc vào sẽ phồng/nổ**).
     - Chênh lệch `< 0.1 V` không chứng minh cùng dung lượng thực, cùng nội trở, hay cell có BMS bảo vệ.
     - Nhãn `"5V 2A"` trên mạch boost chỉ là công suất ngõ ra: ở hiệu suất boost `90%`, ngõ ra `5 V × 2 A = 10 W` sẽ rút từ cell `3.7 V` dòng lên tới:
       $$I_{\text{cell}} \approx \frac{10\text{ W}}{0.90 \times 3.7\text{ V}} \approx \mathbf{3.00\ A} \quad (\text{hoặc } \approx \mathbf{3.70\ A} \text{ khi cell sụt xuống } 3.0\text{ V})$$
       mà không hề cho biết dòng sạc `I_CHG` qua điện trở `R_PROG` của IC sạc trên bo đó là bao nhiêu (`C-rate` an toàn cho `16340` hay quá dòng).
   - Chỉ được phép chuyển sang **Bước 9 (Pin)** khi có đủ datasheet cell, mạch BMS `1S`, datasheet IC sạc (`R_PROG`), kiểm tra cực tính/ngắn mạch và sơ đồ cách ly `5 V` USB.
