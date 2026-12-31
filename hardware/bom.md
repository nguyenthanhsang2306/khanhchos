# Danh Sách Linh Kiện (BOM) & Tiêu Chí Thay Thế — KhanhChos Xiaozhi ESP32-S3

> [!WARNING]
> **Trạng thái nguồn điện & phần cứng hiện tại (`Rev A — USB-Only`):**
> - **Đang chạy nguồn USB-UART (`CH343P`) duy nhất.** Hạng mục pin `16340` và mạch `5V 2A` (`A03`) bị **KHÓA AN TOÀN (`GAP-01`)** (ghi đè `README.md §3`).
> - Còn thiếu **mạch ampli `MAX98357A` (`P10`, `GAP-03`)** và **dây nguồn/loa `22–24 AWG` (`A01`)** trước khi kiểm thử Bước 5.
> - Vỏ cơ khí `P01..P04` chưa có file CAD/STL trong repo (`PLANNED_MECHANICAL`).

---

## 1. Bảng BOM chuẩn (`P01..P10` & Vật tư phụ trợ `A01..A07`)

| BOM ID | Linh kiện / Mã hiệu | SL | Nhóm | Trạng thái | Verification Tier | Nguồn chứng cứ | Lưu ý kỹ thuật & An toàn |
| :---: | :--- | :-: | :--- | :--- | :--- | :--- | :--- |
| **`P01`** | **Front Bezel** *(mặt nạ trước)* | 1 | Cơ khí | ⬜ `PLANNED_MECHANICAL` | `NOT_FABRICATED` | Yêu cầu vỏ dự án *(chưa có STL/CAD trong repo)* | Chừa cửa sổ cho LCD 1.54" (`P05`), ống kính `OV2640` (`P07`), khoảng hở cho LDO `U7` & trở `470 Ω` mặt sau màn. |
| **`P02`** | **Cream Body** *(thân vỏ màu kem)* | 1 | Cơ khí | ⬜ `PLANNED_MECHANICAL` | `NOT_FABRICATED` | Yêu cầu vỏ dự án | Khoang chứa `V1695` (`P06`), lỗ thoát âm cho `INMP441` (`P08`), buồng loa `3525` (`P09`), vị trí gắn `MAX98357A` (`P10`). |
| **`P03`** | **Rear Lid** *(nắp lưng)* | 1 | Cơ khí | ⬜ `PLANNED_MECHANICAL` | `NOT_FABRICATED` | Yêu cầu vỏ dự án | Chừa khe cổng `USB-UART (CH343P)`, lỗ nhấn `BOOT IO0`/`EN`, thoát nhiệt `1117C 33`; **không nhốt pin `16340` chưa xác minh (`GAP-01`)**. |
| **`P04`** | **Desk Stand** *(đế để bàn)* | 1 | Cơ khí | ⬜ `PLANNED_MECHANICAL` | `NOT_FABRICATED` | Yêu cầu vỏ dự án | Đế nghiêng góc nhìn robot + rãnh giữ/giảm lực căng cáp USB-C. |
| **`P05`** | **Màn TFT ST7789 1.54" 240×240 SPI** (`1.54TFT-SPI-ST7789 Ver:1.1`, LDO `U7 W206-3.3`, `U6`, `470 Ω` `471`) | 1 | Hiển thị | ✅ **`PASS on UNO & PASS on S3`** | `HARDWARE_VERIFIED` | `README.md §2` + `NHAT_KY_TIEN_DO.md` Bước 3 + `02_st7789_test.ino` | Đã vệ sinh cầu thiếc chập `GND–VCC` từ đầu. Đấu thật trên S3: `VCC=5V` (qua `U7`), `BL=3V3`, `SCL=21`, `SDA=47`, `RST=2`, `DC=14`, `CS=38` (khe SD trống). PASS tới `40 MHz`. Tránh cắm nhầm chân `EN` dưới `3V3`. |
| **`P06`** | **ESP32-S3-CAM N16R8** (`ESP32-S3 WROOM / V1695 127294G_Y1127_231016`, `WCH CH343P`, LDO `1117C 33`) | 1 | Bo chính MCU | ✅ **`PASS Step 1`** | `HARDWARE_VERIFIED` | `NHAT_KY_TIEN_DO.md` Bước 1 + `01_board_info.ino` | `rev=2`, `2 cores`, `16 MiB QIO Flash`, `8 MiB OPI PSRAM`, `SDK v5.5.5`, `rst=1`. Khe MicroSD (`GPIO38–40`) bắt buộc để trống; `GPIO48` là RGB LED; `GPIO2` là LED `IO2`. |
| **`P07`** | **Camera OV2640** (`TY-OV2640-V1.0`) | 1 | Camera | ⏳ **`UNVERIFIED`** *(Chờ Bước 6)* | `PROVISIONAL_UNVERIFIED` | `NHAT_KY_TIEN_DO.md §2` + `pinmap.json` (`GAP-02`) | Cáp dẹt **FPC 24 chân** chuẩn OV2640 DVP (chiếm **`14` chân GPIO**: `GPIO4–13, 15–18`; 10 chân còn lại là nguồn/GND/AGND/NC). Thứ tự `D0–D7` đang tạm theo chuẩn `ESP32S3-EYE`, cần xác minh thông mạch/schematic trước khi chốt. |
| **`P08`** | **Micro MEMS I²S INMP441** *(mã lô `CU212906`)* | 1 | Âm thanh (Thu) | ⏳ **`PENDING Step 4`** | `DESIGN_ONLY` | `NHAT_KY_TIEN_DO.md` Bước 2 + `README.md §2` | **TUYỆT ĐỐI chỉ cấp `3.3 V`** (tối đa `3.6 V`), cấm cấp `5 V`. Chân khóa: `SCK=41`, `WS=42`, `SD=1`, `L/R=GND` (kênh trái). |
| **`P09`** | **Loa mini mỏng 3525 `8 Ω 2 W`** | 1 | Âm thanh (Phát) | ⏳ **`PENDING Step 5`** *(bị chặn bởi `P10`)* | `DESIGN_ONLY` | `NHAT_KY_TIEN_DO.md §2` + `README.md §2` | **Cấm nối thẳng vào GPIO.** Bắt buộc đấu vào ngõ `OUT+ / OUT-` (BTL) của `MAX98357A` bằng dây `22–24 AWG` (không nối `OUT-` xuống `GND`). |
| **`P10`** | **Mạch khuếch đại I²S `MAX98357A`** | 1 | Ampli I²S | 🛒 **`MISSING — cần mua`** | `MISSING_HARDWARE` | `NHAT_KY_TIEN_DO.md §2 #5` + `README.md §2.1` (`GAP-03`) | Chân khóa dự kiến: `BCLK=39`, `LRC=40`, `DIN=48` (bắt buộc tắt `BUILTIN_LED_GPIO`), `VIN=5V`. |
| **`A01`** | **Dây điện `22–24 AWG`** (đỏ / đen) | 1 bộ | Dây nguồn & loa | 🛒 **`MISSING — cần mua`** | `MISSING_HARDWARE` | `NHAT_KY_TIEN_DO.md §1.2` + `README.md §2.1` | Bắt buộc cho đường nguồn `5V/GND` và dây loa `8 Ω 2 W`. |
| **`A02`** | **Cáp USB-C truyền dữ liệu** *(Data Cable)* | 1 | Nguồn & Nạp | ✅ **`IN_USE / PASS Steps 1, 3`** | `HARDWARE_VERIFIED` | `NHAT_KY_TIEN_DO.md` Bước 1, 3 | Cắm cổng `USB-UART (CH343P)`, đảm bảo có đường `D+/D-` và sụt áp thấp tại `~475 mA`. |
| **`A03`** | **2× Pin 16340 (`CR123A 3.7 V 1300 mAh`) + Mạch sạc xả `5 V 2 A` Type-C (1S, chưa hàn USB)** | 1 bộ | Nguồn pin | ⛔ **`SAFETY HOLD — GAP-01`** | `BLOCKED_UNVERIFIED` | `NHAT_KY_TIEN_DO.md §1.2, §2 #6` *(ghi đè `README.md §3`)* | **CẤM KẾT NỐI / CẤM SẠC.** Chưa xác minh hóa học cell (rủi ro nhầm pin sơ cấp `CR123A 3.0 V` gây nổ khi sạc), chưa có BMS, chưa đọc datasheet IC sạc (`R_PROG`), chưa có mạch chống đẩy ngược `5 V`. |
| **`A04`** | **Dây đồng câu mạch `0.1 mm`** *(combo 3 cuộn)* | 1 | Dây tín hiệu | ✅ **`ON_HAND`** | `HARDWARE_AVAILABLE` | `NHAT_KY_TIEN_DO.md §2 #7` | **CHỈ dùng cho tín hiệu mảnh/ngắn** (`~2.14 Ω/m`, sụt `~0.43 V @ 1 A` qua `2×10 cm`). Cấm dùng cho nguồn chính hoặc loa. |
| **`A05`** | **Bộ 15 món mỏ hàn `Shengbo CXQ2032 60 W 220 V`** | 1 | Dụng cụ | ✅ **`ON_HAND`** | `HARDWARE_AVAILABLE` | `README.md §2 #8` | Ưu tiên test bằng header/jumper tạm ở Bước 4–6 trước khi hàn chết; kiểm tra thông mạch `GND–VCC` sau mỗi lần hàn. |
| **`A06`** | **Đế pin 16340 kép + Băng keo cách điện / Kapton** | 1 | Phụ kiện pin | 🛒⛔ **`MISSING / HOLD — GAP-01`** | `BLOCKED_UNVERIFIED` | `README.md §2.1` + `NHAT_KY_TIEN_DO.md §1.2` | Cấm hàn thiếc trực tiếp lên cực pin lithium trần; chỉ mua/dùng sau khi đóng `GAP-01`. |
| **`A07`** | **Nút nhấn / Công tắc trượt + Tụ lọc `100 µF` & `0.1 µF`** | 1 bộ | Điều khiển & Lọc nguồn | 🟡 **`OPTIONAL / MISSING`** | `DESIGN_ONLY` | `README.md §2.1` + `embedded-bringup` | Tụ `100 µF + 0.1 µF` gắn sát chân `VIN/GND` của `MAX98357A` để chống sụt áp xung loa; nút đánh thức & công tắc ngắt nguồn. |

---

## 2. Danh sách cần mua ngay để mở khóa Bước 5

1. **`P10` — Mạch khuếch đại I²S `MAX98357A`** (1 cái).
2. **`A01` — Dây điện mềm `22–24 AWG` đỏ & đen** (tối thiểu 1–2 mét mỗi màu).
3. **`A07` — Khuyến nghị thêm:** 1–2 tụ hóa `100 µF` (10V/16V) + tụ gốm `0.1 µF` (104) cho lọc nguồn `5 V` tại `MAX98357A`; bộ dây jumper cái–cái / header 2.54 mm để test Bước 4–6 trước khi hàn cố định.

---

## 3. Tiêu chí nghiệm thu & thay thế linh kiện (Replacement & Procurement Criteria)

| Hạng mục | Tiêu chí bắt buộc khi mua mới hoặc thay thế |
| :--- | :--- |
| **Ampli `MAX98357A` (`P10`)** | Đúng IC `MAX98357A` (mono Class-D I²S, chuẩn Philips I²S 16/24/32-bit, `8–96 kHz`), điện áp `VIN 2.5–5.5 V`, có đủ chân `VIN, GND, SD, GAIN, DIN, BCLK, LRC, OUT+, OUT-` và kiểm tra sẵn điện trở kéo trên `SD`/`GAIN` theo datasheet mạch breakout. |
| **Dây nguồn & loa (`A01`)** | Dây đồng nhiều sợi (stranded) cỡ **`22 AWG`** (`~0.053 Ω/m`, ưu tiên) hoặc tối đa **`24 AWG`** (`~0.084 Ω/m`), vỏ silicon/PVC chịu nhiệt, phân biệt màu đỏ/đen rõ ràng. Không dùng dây nhôm mạ đồng (CCA) hoặc dây mảnh hơn `24 AWG` (tức số AWG `> 24`, như `26–30 AWG` hoặc dây đồng `0.1 mm` ~ `38 AWG`). |
| **Cáp USB-C (`A02`)** | Cáp USB-C hỗ trợ truyền dữ liệu (`D+/D-` đủ 4 lõi), dài `≤ 1 m`, sụt áp `< 0.25 V` khi tải `500 mA` (tránh cáp chỉ sạc hoặc cáp quá dài gây reset khi Wi-Fi TX). |
| **Hệ nguồn pin thay thế nếu `16340` không đạt `GAP-01` (`A03`)** | Nếu 2 cell `16340` hiện có không có datasheet rõ ràng hoặc có nguy cơ là `CR123A 3.0 V` sơ cấp: **loại bỏ hoàn toàn**, thay bằng pack pin `Li-ion / LiPo 1S (3.7 V)` có mã hiệu nhà sản xuất, **BMS tích hợp sẵn** (OVP/UVP/OCP/SCP), mạch sạc có tài liệu IC xác nhận dòng sạc `I_CHG` qua `R_PROG` (`≤ 0.5 C`), và **power-path / Schottky / công tắc cách ly** chống đẩy ngược `5 V` khi cắm USB. |
| **Màn hình dự phòng cho `P05`** | `1.54"` `240×240` IPS controller `ST7789V`, giao tiếp SPI có chân `CS` rời (tránh bản không `CS` nếu chung bus), có IC hạ áp `3.3 V` + trở nối tiếp `470 Ω` trên đường tín hiệu, kiểm tra không chập `GND–VCC` bằng đồng hồ trước khi cấp điện. |
