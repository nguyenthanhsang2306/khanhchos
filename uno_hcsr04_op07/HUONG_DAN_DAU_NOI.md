# Hướng dẫn đấu nối & chạy thử: Arduino UNO R3 + HC-SR04 + OP07CP (CP07CP)

Tài liệu này giúp bạn dựng mạch trên breadboard theo **3 giai đoạn cuốn chiếu**, tương thích sẵn bảng chân của kế hoạch xe (`TRIG=A0`, `ECHO=A1`, `PWM=D5/D6`, `D4=Nút`, `D13=LED`).

---

## 1. Kiểm tra chip & sơ đồ chân `OP07CP` (DIP-8)

Soi chữ in trên lưng IC để chắc chắn đó là **`OP07CP`** (op-amp đơn độ chính xác cao, vỏ 8 chân DIP-8). Đặt IC sao cho **vết khuyết (notch) hoặc chấm tròn chân 1 nằm phía trên/bên trái**, đếm ngược chiều kim đồng hồ:

```text
         +---u---+
NULL   1 |       | 8  NULL
IN(-)  2 | OP07  | 7  V+  (5V)
IN(+)  3 |  CP   | 6  OUT
V-(GND)4 |       | 5  NC
         +-------+
```

* **Chân 2 (`IN-`)**: Ngõ vào đảo
* **Chân 3 (`IN+`)**: Ngõ vào không đảo
* **Chân 4 (`V-`)**: Nối `GND`
* **Chân 6 (`OUT`)**: Ngõ ra tín hiệu
* **Chân 7 (`V+`)**: Nối `5V` (hoặc nguồn ngoài, xem lưu ý bên dưới)
* **Chân 1, 5, 8**: Để trống (không nối)

---

## 2. Lưu ý điện áp nguồn cực kỳ quan trọng với `OP07CP`

1. **`OP07CP` KHÔNG phải op-amp rail-to-rail**:
   * Khi cấp nguồn đơn `5V` (`V+ = 5V`, `V- = GND`) trực tiếp từ UNO R3, vùng điện áp ngõ vào & ngõ ra tuyến tính của `OP07CP` chỉ nằm khoảng **`1.4 V` đến `3.6 V`** (nó không xuống sát `0 V` và cũng không lên sát `5 V`).
   * Vì vậy, file [uno_hcsr04_op07.ino](file:///d:/adruino%20R3/uno_hcsr04_op07/uno_hcsr04_op07.ino) đã **chủ động ánh xạ khoảng cách `0..50 cm` thành PWM `80..180` (`~1.57 V .. 3.53 V`)** — nằm gọn trong vùng hoạt động chuẩn của `OP07CP` ngay trên nguồn `5 V` từ cổng USB.
   * Ở mốc **`20 cm`**, điện áp xuất ra ở `D5` là **PWM `120` ≈ `2.35 V`**.
2. **Cảnh báo nếu cấp nguồn ngoài `9 V–12 V` cho `OP07CP`**:
   * Nếu bạn cấp `V+` bằng pin `9 V` hoặc adapter `12 V` (nhớ nối chung `GND` với UNO), ngõ ra chân 6 có thể lên tới ~`7.5 V–10.5 V`.
   * **TUYỆT ĐỐI KHÔNG** cắm thẳng chân 6 vào chân `A2`/`A3` của Arduino UNO R3 (chỉ chịu tối đa `5 V`). Phải qua **cầu phân áp 2 điện trở bằng nhau** (ví dụ `10 kΩ + 10 kΩ`) trước khi đưa về chân Analog của UNO.

---

## 3. Linh kiện phụ cần chuẩn bị trên breadboard

* Breadboard & dây cắm (đực–đực, đực–cái cho HC-SR04).
* Điện trở **`10 kΩ`** (khoảng 2–4 con) — dùng cho mạch lọc RC và/hoặc cầu phân áp tạo `V_ref`.
* Tụ điện **`1 µF` đến `10 µF`** (1–2 con, tụ gốm hoặc tụ hóa; nếu là tụ hóa chú ý cực `+` vào tín hiệu, cực `-` xuống `GND`) — dùng làm bộ lọc RC biến xung PWM thành điện áp DC mượt.
* *(Tùy chọn)* 1 biến trở **`10 kΩ`** để chỉnh tay ngưỡng khoảng cách dừng; nếu chưa có biến trở, code đã xuất sẵn điện áp tham chiếu **`~2.35 V` (mốc `20 cm`) tại chân `D6`** (chỉ cần thêm 1 trở `10 kΩ` + 1 tụ `1 µF–10 µF` là có `V_ref`).
* *(Tùy chọn)* 1 đèn LED thường + 1 trở **`330 Ω`–`1 kΩ`** gắn ở ngõ ra `OP07CP #2` để nhìn trực quan mà chưa cần mở Serial.
* *(Tùy chọn)* 1 trở **`100 kΩ`** nếu muốn thêm hồi tiếp dương (Schmitt trigger) chống nhấp nháy LED ở biên `20 cm`.

---

## 4. Lắp ráp & kiểm tra theo 3 giai đoạn

### Giai đoạn 1: Arduino UNO R3 + HC-SR04 (chưa cần Op-Amp)

**Đấu dây:**
| HC-SR04 / Nút | Nối vào UNO R3 | Ghi chú |
| :--- | :--- | :--- |
| `VCC` | `5V` | Nguồn 5V từ UNO |
| `GND` | `GND` | Mass chung |
| `TRIG` | `A0` | Ngõ ra số |
| `ECHO` | `A1` | Ngõ vào ngắt `PCINT1` |
| Nút chạy lại *(tạm dùng dây jumper)* | `D4` | Chạm vào `GND` để nhả chốt dừng |

**Chạy thử:**
1. Mở [uno_hcsr04_op07.ino](file:///d:/adruino%20R3/uno_hcsr04_op07/uno_hcsr04_op07.ino) trong Arduino IDE, chọn Board **Arduino UNO**, nạp code.
2. Mở **Serial Monitor** ở tốc độ **`115200 baud`**.
3. Đưa quyển sách/bìa cứng lại gần `≤ 20 cm`: sau 2 lần đo liên tiếp, **LED `D13` sáng** và cột `state` chuyển sang `STOPPED` (`SW_DIST<=20`).
4. Kéo vật cản ra xa `> 20 cm` rồi chạm dây `D4` xuống `GND` (hoặc gõ `r` + Enter trên Serial Monitor): `D13` tắt, xe về `RUNNING`.

---

### Giai đoạn 2: Thêm lọc RC + `OP07CP #1` (Bộ đệm điện áp — Voltage Follower)

Tầng này biến xung PWM ở `D5` thành điện áp DC mượt tỷ lệ với khoảng cách (`0..50 cm` → `~1.57 V .. 3.53 V`) và dùng `OP07CP #1` làm mạch đệm tổng trở ra thấp.

**Đấu dây:**
1. **Mạch lọc thông thấp RC từ `D5`**:
   * `D5` → một đầu điện trở `10 kΩ` → đầu kia gọi là nút **`V_filt`**.
   * Từ nút **`V_filt`** nối tụ `1 µF`–`10 µF` xuống `GND` *(tụ hóa thì chân dài/dương vào `V_filt`, chân ngắn/vạch trắng vào `GND`)*.
2. **Đấu `OP07CP #1` kiểu Voltage Follower**:
   * Chân `7` (`V+`) → `5V` của UNO
   * Chân `4` (`V-`) → `GND` của UNO
   * Chân `3` (`IN+`) → nối vào nút **`V_filt`**
   * Nối tắt **chân `2` (`IN-`) với chân `6` (`OUT`)** (hồi tiếp âm 100%)
   * Chân `6` (`OUT`) → nối vào chân **`A2`** của UNO (đồng thời đây là tín hiệu **`V_dist`** đưa sang Giai đoạn 3).

**Kiểm tra:**
* Trên Serial Monitor gõ **`p`** + Enter để chuyển sang chế độ **Serial Plotter** (sau đó mở *Tools → Serial Plotter* ở `115200 baud`).
* Di chuyển tay/tấm phẳng từ `5 cm` ra `45 cm`: đường `v_buf_V` sẽ lên xuống mượt từ khoảng **`1.6 V` đến `3.5 V`** theo `dist_cm` mà không sụt áp.

---

### Giai đoạn 3: Thêm `OP07CP #2` (Mạch so sánh ngưỡng — Comparator)

Tầng này dùng phần cứng thuần `OP07CP #2` để so sánh điện áp khoảng cách **`V_dist`** (từ chân `6` của `OP07CP #1`) với điện áp ngưỡng **`V_ref`** (`~2.35 V` ứng với `20 cm`).

**Tạo `V_ref` (chọn 1 trong 3 cách):**
* **Cách A (không cần biến trở, dùng `D6` có sẵn trong code)**: Nối `D6` → trở `10 kΩ` → nút **`V_ref`**, từ **`V_ref`** nối tụ `1 µF`–`10 µF` xuống `GND`. Điện áp mặc định là `~2.35 V` (`20 cm`).
* **Cách B (dùng biến trở `10 kΩ`)**: 2 chân bìa của biến trở vào `5V` và `GND`, chân giữa là **`V_ref`** (vặn để chỉnh ngưỡng khoảng cách tùy ý).
* **Cách C (cầu phân áp cố định)**: 2 con `10 kΩ` nối tiếp giữa `5V` và `GND`, điểm giữa cho `2.50 V` (tương ứng ngưỡng khoảng `~23 cm`).

**Đấu dây `OP07CP #2`:**
* Chân `7` (`V+`) → `5V` của UNO
* Chân `4` (`V-`) → `GND` của UNO
* Chân `2` (`IN-`) ← nối với chân `6` (`OUT`) của `OP07CP #1` (**`V_dist`**)
* Chân `3` (`IN+`) ← nối với **`V_ref`**
* Chân `6` (`OUT`) → nối vào chân **`A3`** của UNO
* *(Tùy chọn báo đèn phần cứng)* Chân `6` (`OUT`) → trở `330 Ω`–`1 kΩ` → cực dương LED (chân dài) → cực âm LED xuống `GND`.
* *(Tùy chọn chống nhấp nháy ở biên `20 cm`)* Nối 1 trở `100 kΩ` từ chân `6` (`OUT`) về chân `3` (`IN+`) để tạo trễ *Schmitt trigger*.

**Nguyên lý & kiểm tra:**
* Khi vật cản lại gần (`≤ 20 cm`), **`V_dist` giảm xuống thấp hơn `V_ref`**: vì `IN- < IN+`, ngõ ra chân `6` của `OP07CP #2` nhảy lên mức cao (**`~3.5 V–4.0 V`**), đèn LED ngoài sáng lên và `v_cmp_V` vượt `2.7 V`.
* Trên Serial Monitor gõ **`m`** + Enter để chuyển sang chế độ **`HW_OPAMP`**.
* Lúc này UNO R3 chốt dừng (`D13` sáng, `stop_reason = HW_OPAMP`) **dựa hoàn toàn vào tín hiệu so sánh phần cứng từ `OP07CP #2` tại chân `A3`**.
* Đưa vật cản ra xa (LED ngoài tắt, `v_cmp_V < 2.3 V`) rồi nhấn nút `D4` hoặc gõ `r` để xe chạy lại.

---

## 5. Bảng lệnh nhanh qua Serial Monitor (`115200 baud`)

| Lệnh | Tác dụng |
| :--- | :--- |
| `h` | Hiện danh sách lệnh và tiêu đề cột CSV |
| `m` | Đổi chế độ kích dừng: `SW` (phần mềm HC-SR04) ↔ `HW_OPAMP` (phần cứng `OP07CP` ở `A3`) |
| `r` | Chạy lại (chỉ mở chốt khi vật cản đã ra khỏi vùng ngưỡng) |
| `f` | Cưỡng chế chạy lại ngay (Force reset để test nhanh trên bàn) |
| `p` | Đổi định dạng xuất: `CSV` ↔ `Serial Plotter` (`label:value`) |
