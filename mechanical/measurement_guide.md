# Hướng Dẫn Đo Kích Thước Thực Tế Bằng Thước Kẹp (Caliper Measurement Guide)

> **CẢNH BÁO AN TOÀN ĐIỆN & CƠ KHÍ TRƯỚC KHI ĐO:**
> 1. **Rút hoàn toàn cáp USB và ngắt mọi nguồn điện** khỏi bo `ESP32-S3-CAM N16R8`, màn `ST7789`, `INMP441`, `OV2640` trước khi dùng thước kẹp.
> 2. Nếu dùng **thước kẹp kim loại (inox)**, dán một lớp băng dính cách điện (`Kapton` hoặc băng keo điện mỏng) lên đầu hàm đo hoặc **tuyệt đối không kẹp chạm các chân linh kiện SMD / tụ / pin** để tránh trầy mạch hoặc phóng tĩnh điện. Ưu tiên dùng **thước kẹp nhựa điện tử** cho PCB.
> 3. **Tuyệt đối không dùng kích thước đường chéo `1.54"` (`27.72 × 27.72 mm` vùng hiển thị)** để làm kích thước hốc lắp bo màn hình `ST7789`! Phải đo toàn bộ **bo mạch mang (`1.54TFT-SPI-ST7789 Ver:1.1`)** gồm cả phần đầu cắm 8 chân và linh kiện mặt sau (`U7`, `U6`, dãy trở `470 Ω`).
> 4. **Rev A chỉ dùng nguồn USB** (`CH343P` / `USB-OTG`). **Không đo hay nhét pin `16340` và mạch sạc `5 V 2 A` vào khoang Rev A** vì đang bị khóa an toàn (`GAP-01`).

---

## 1. Quy Trình 5 Bước Mở Khóa Xuất File In 3D (`.stl`)

1. Dùng thước kẹp có độ phân giải `0.05–0.1 mm` đo lần lượt từng mục ở Bảng 2 bên dưới, ghi kết quả vào cột **Số đo thật (mm)**.
2. Mở file [`dimensions.json`](dimensions.json), cập nhật giá trị `value_mm` cho đúng các khóa JSON tương ứng, đồng thời đổi `"verification_status"` từ `"ESTIMATED_UNMEASURED"` sang **`"CALIPER_VERIFIED"`** cho toàn bộ các mục mô-đun phần cứng (`parts.P05..P10`, ngoại trừ kích thước vùng hiển thị & chiều rộng ăng-ten) và ghi `"source": "Caliper measured YYYY-MM-DD"`. *(Lưu ý: hệ thống khóa cứng **từ chối mở khóa STL** nếu đổi sang `"DATASHEET_NOMINAL"` thay cho `"CALIPER_VERIFIED"`.)*
3. Khi **tất cả** trường không còn `"ESTIMATED_UNMEASURED"`, đổi 2 cờ ở đầu [`dimensions.json`](dimensions.json):
   - `"all_measured_verified": true`
   - `"stl_release_allowed": true`
4. Chạy lại công cụ kiểm tra va chạm và xuất bản vẽ đối chiếu:
   - `python mechanical\cad_engine.py` *(hoặc `.\run.ps1 model`)*
   - Kiểm tra `mechanical\exports\interference_report.json` phải đạt `"overall_geometry_status": "PASS"` (`0` va chạm 3D).
   - In file [`mechanical/exports/paper_gauge_1to1.svg`](exports/paper_gauge_1to1.svg) ở tỷ lệ **`100% / Actual Size`** trên giấy A4, dùng thước đo kiểm tra hai vạch chuẩn **`100.0 mm`** và **`50.0 mm`**, rồi đặt thử linh kiện thật lên giấy để khớp lần cuối.
5. Khi đã có **OpenSCAD CLI** trên máy, chạy:
   - `python mechanical\cad_engine.py --export-stl`

---

## 2. Phiếu Đo Từng Linh Kiện Khớp Khóa `dimensions.json`

### P05 — Màn hình `1.54TFT-SPI-ST7789 Ver:1.1` (8 chân)

| Hạng mục cần đo | Khóa trong `dimensions.json` | Ước tính hiện tại (`± tol`) | Số đo thật (mm) | Cách đặt hàm thước kẹp |
| :--- | :--- | :---: | :---: | :--- |
| Chiều rộng bo PCB màn | `parts.P05.pcb_width_x` | `32.0 ± 0.5` | `________` | Đo hai mép trái–phải của PCB xanh |
| Chiều cao bo PCB màn | `parts.P05.pcb_height_z` | `43.0 ± 0.5` | `________` | Đo mép trên–dưới của PCB (tính cả dải lỗ hàn 8 chân) |
| Độ dày cụm kính + PCB + `U7/U6` | `parts.P05.pcb_thickness_y` | `4.5 ± 0.5` | `________` | Đo từ mặt kính trước tới đỉnh linh kiện cao nhất mặt sau (`U7`/`U6`) |
| Độ nhô cụm chân/dây phía sau | `parts.P05.header_rear_protrusion_y` | `8.0 ± 1.0` | `________` | Đo phần chân cắm + độ uốn dây phía sau mặt PCB |
| Độ lệch tâm vùng hiển thị theo trục Z | `parts.P05.active_center_z_offset_on_pcb` | `+2.4 ± 0.5` | `________` | Công thức: `(Khoảng cách từ mép trên kính tới mép trên PCB - khoảng cách mép dưới) / 2` |

> *Ghi chú:* Vùng hiển thị sáng (`27.72 × 27.72 mm`) đã ghi nhận theo chuẩn tấm nền `1.54" 240×240`. Nếu kính bảo vệ bên ngoài có kích thước khác, kiểm tra lại cửa sổ `parts.P01.lcd_window_width_x` (`28.4 mm`).

---

### P06 — Bo `ESP32-S3-CAM N16R8` (`PCB V1695 127294G_Y1127_231016`)

| Hạng mục cần đo | Khóa trong `dimensions.json` | Ước tính hiện tại (`± tol`) | Số đo thật (mm) | Cách đặt hàm thước kẹp |
| :--- | :--- | :---: | :---: | :--- |
| Chiều rộng bo `V1695` | `parts.P06.pcb_width_x` | `25.5 ± 0.5` | `________` | Đo hai cạnh dài dọc dãy chân header |
| Chiều dài bo `V1695` | `parts.P06.pcb_length_y` | `57.0 ± 0.8` | `________` | Đo từ mép ăng-ten PCB tới mép đầu cổng USB-C |
| Tổng chiều cao xếp chồng (`Z`) | `parts.P06.overall_thickness_z` | `11.5 ± 0.8` | `________` | Đo từ đỉnh vỏ nhôm `WROOM-1` tới đáy cổng USB-C / chân pin dưới |
| Chiều dài vùng ăng-ten PCB | `parts.P06.wifi_antenna_length_y` | `6.0 ± 0.5` | `________` | Đo từ mép lồng sắt `WROOM-1` tới đầu mạch in ăng-ten |
| Khoảng cách tâm 2 cổng USB-C | `parts.P06.usbc_port_spacing_x` | `12.0 ± 0.5` | `________` | Đo từ tâm cổng `USB-UART (CH343P)` tới tâm cổng `USB-OTG` |
| Độ cao tâm cổng USB-C từ đáy cụm | `parts.P06.usbc_center_z_above_bottom` | `3.0 ± 0.5` | `________` | Đo từ mặt dưới cùng của bo/pin tới tâm khe kim loại cổng USB-C |
| Độ lệch nút `BOOT (IO0)` theo X | `parts.P06.boot_btn_offset_x` | `-8.5 ± 0.5` | `________` | Đo khoảng cách tâm nút `BOOT` so với đường tâm dọc giữa bo (dấu `-` nếu bên trái) |
| Độ lệch nút `RST (EN)` theo X | `parts.P06.reset_btn_offset_x` | `+8.5 ± 0.5` | `________` | Đo khoảng cách tâm nút `RST` so với đường tâm dọc giữa bo |
| Khoảng cách nút `BOOT/RST` tới mép sau | `parts.P06.btn_offset_from_rear_y` | `7.6 ± 0.6` | `________` | Đo từ mép PCB phía cổng USB-C vào tới tâm hai nút bấm |

---

### P07 — Cụm Camera `OV2640` (`TY-OV2640-V1.0`) & Cáp FPC

| Hạng mục cần đo | Khóa trong `dimensions.json` | Ước tính hiện tại (`± tol`) | Số đo thật (mm) | Cách đặt hàm thước kẹp |
| :--- | :--- | :---: | :---: | :--- |
| Bề rộng đầu cảm biến/thấu kính | `parts.P07.sensor_head_width_x` | `8.5 ± 0.5` | `________` | Đo thân vuông cụm camera |
| Chiều cao đầu cảm biến/thấu kính | `parts.P07.sensor_head_height_z` | `8.5 ± 0.5` | `________` | Đo cạnh còn lại của thân vuông camera |
| Độ sâu cụm thấu kính (`Y`) | `parts.P07.sensor_head_depth_y` | `6.0 ± 0.6` | `________` | Đo từ mặt sau đầu camera tới mép trước vành ống kính |
| Đường kính ngoài ống kính | `parts.P07.lens_diameter` | `6.8 ± 0.4` | `________` | Đo đường kính trụ tròn ống kính |
| Bề rộng cáp dẹt FPC | `parts.P07.fpc_width_x` | `8.5 ± 0.5` | `________` | Đo bề ngang cáp FPC vàng |
| Chiều dài tự do cáp FPC | `parts.P07.fpc_available_length` | `22.0 ± 2.0` | `________` | Đo từ gốc đầu camera tới ngàm cắm FPC **24 chân** chuẩn DVP (cáp 24 chân dùng 14 tín hiệu GPIO; không kéo căng gãy cáp) |

> *Lưu ý:* Bán kính uốn tối thiểu trong vỏ được khóa cứng `>= 6.0 mm` (`7.0 mm` thiết kế). Không gấp gập vuông góc cáp FPC.

---

### P08 — Micro `INMP441` MEMS I²S (Lô `CU212906`)

| Hạng mục cần đo | Khóa trong `dimensions.json` | Ước tính hiện tại (`± tol`) | Số đo thật (mm) | Cách đặt hàm thước kẹp |
| :--- | :--- | :---: | :---: | :--- |
| Đường kính / bề rộng PCB micro | `parts.P08.pcb_width_x` | `14.0 ± 0.5` | `________` | Đo chiều ngang bo tròn/vuông `INMP441` |
| Bề sâu PCB micro | `parts.P08.pcb_depth_y` | `14.0 ± 0.5` | `________` | Đo chiều còn lại của bo `INMP441` |
| Độ dày PCB + mối hàn | `parts.P08.pcb_thickness_z` | `3.2 ± 0.4` | `________` | Đo từ mặt lỗ thu âm MEMS tới đỉnh mối hàn mặt sau |

---

### P09 — Loa `3525` (`8 Ω 2 W`)

| Hạng mục cần đo | Khóa trong `dimensions.json` | Ước tính hiện tại (`± tol`) | Số đo thật (mm) | Cách đặt hàm thước kẹp |
| :--- | :--- | :---: | :---: | :--- |
| Bề rộng loa | `parts.P09.width_x` | `35.0 ± 0.5` | `________` | Đo cạnh dài khung loa `3525` |
| Bề cao loa | `parts.P09.height_z` | `25.0 ± 0.5` | `________` | Đo cạnh ngắn khung loa `3525` |
| Độ dày củ loa | `parts.P09.depth_y` | `5.5 ± 0.5` | `________` | Đo từ mặt đệm xốp màng loa tới đáy nam châm |

---

### P10 — Mạch khuếch đại `MAX98357A` *(chưa mua — `GAP-03`)*

| Hạng mục cần đo | Khóa trong `dimensions.json` | Ước tính hiện tại (`± tol`) | Số đo thật (mm) | Ghi chú |
| :--- | :--- | :---: | :---: | :--- |
| Chiều rộng bo `MAX98357A` | `parts.P10.module_width_x` | `18.0 ± 0.5` | `________` | Đo sau khi mua đúng module |
| Chiều cao bo `MAX98357A` | `parts.P10.module_height_z` | `19.5 ± 0.5` | `________` | Đo sau khi mua đúng module |
| Độ dày cả domino kẹp loa | `parts.P10.module_depth_y` | `10.5 ± 1.0` | `________` | Đo gồm cả khối terminal bắt dây loa `22–24 AWG` |

> *Ghi chú:* Khoang dự phòng `P10` hiện đã chừa không gian rộng `22.0 × 18.0 × 22.0 mm` và rãnh đi dây `22–24 AWG` tách biệt riêng phía đối diện.

---

## 3. Checklist Trước Khi Chạy Lệnh Mở Khóa

- [ ] Đã đo tất cả `29` thông số `ESTIMATED_UNMEASURED` của `P05..P10` bằng thước kẹp ở trạng thái tắt nguồn.
- [ ] Đã kiểm tra phần nhô chân cắm hàn dây của `P05` (`ST7789`) và `P08` (`INMP441`) để đảm bảo không vượt quá khoảng chừa dây (`8.0 mm`).
- [ ] Đã kiểm thử thực tế hai nút `BOOT (IO0)` và `RST (EN)` khớp đúng vị trí trên mặt trên `P02` (`X = -8.5 / +8.5 mm`).
- [ ] Đã in `exports/paper_gauge_1to1.svg` (tỷ lệ `100%`) và đặt thử linh kiện thật lên giấy khớp 100%.
- [ ] Đã cập nhật `dimensions.json` (`"all_measured_verified": true`, `"stl_release_allowed": true`) rồi chạy `python mechanical\cad_engine.py`.
