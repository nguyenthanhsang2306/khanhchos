# Báo Cáo Bàn Giao Trước Khi Hàn — Dự Án Robot Xiaozhi AI (`KhanhChos ESP32-S3-CAM N16R8`)

> [!CAUTION]
> ## Kết Luận An Toàn Bắt Buộc Trước Khi Cầm Mỏ Hàn & In 3D
>
> 1. **TÌNH TRẠNG HÀN MẠCH HOÀN CHỈNH: `CHƯA ĐỦ ĐIỀU KIỆN HÀN BẢN HOÀN CHỈNH` (`pcb_v1695_locked` giữ `can_export_formal_solder_diagram = False`)**
>    - **Chỉ mới xác minh trên bo thật:** Bo trần `ESP32-S3-CAM N16R8 V1695` (Bước 1) và màn `1.54TFT-SPI-ST7789 Ver:1.1` qua SPI `40 MHz` (Bước 3).
>    - **Các nút chặn chưa mở (`GAP-01..03` & Bước 4–6):**
>      - **`GAP-01` (Khóa pin & Boost 5V):** CẤM sạc hoặc đấu 2 pin `"16340 CR123A"` và mạch `5 V 2 A` cho tới khi xác định đúng cell sạc Li-ion `3.7 V` (không phải pin sơ cấp `CR123A 3.0 V`), có BMS `1S`, kiểm tra `R_PROG` IC sạc và có chống đẩy ngược `5 V`. **Toàn bộ Bước 1–8 (`Rev A`) CHỈ chạy nguồn USB `5 V`.**
>      - **`GAP-03` (Thiếu vật tư bước 5):** Chưa có mạch khuếch đại **`MAX98357A` (`P10`)** và dây **`22–24 AWG` (`A01`)**. Cấm nối thẳng loa `8 Ω 2 W` vào GPIO; cấm dùng dây men đồng `0.1 mm` cho nguồn `5 V/GND` hoặc loa.
>      - **Bước 4 (`INMP441`):** Chưa chạy thử thực tế (`VDD` bắt buộc `3.3 V`, cấm `5 V`).
>      - **`GAP-02` (`OV2640`):** Thứ tự chân `D0–D7` (`GPIO11, 9, 8, 10, 12, 18, 17, 16`) mới suy từ `ESP32S3-EYE` (`PROVISIONAL_UNVERIFIED`), cần đo kiểm tra trên `PCB V1695`.
>      - **Khe thẻ MicroSD (`GPIO38–40`):** Bắt buộc **để trống hoàn toàn** vì `ST7789_CS=GPIO38`, `MAX98357A_BCLK=GPIO39`, `MAX98357A_LRC=GPIO40`.
> 2. **TÌNH TRẠNG FILE IN 3D (`.stl`): `CHƯA MỞ KHÓA XUẤT STL`**
>    - Còn **`29` thông số** kích thước mô-đun thật (`P05..P10`) ở trạng thái `ESTIMATED_UNMEASURED` trong [`mechanical/dimensions.json`](mechanical/dimensions.json).
>    - Cổng `mechanical/cad_engine.py --export-stl` và `.\run.ps1 checklist` từ chối xuất `.stl` (thoát mã `2`) cho tới khi đo thước kẹp thật, cập nhật trạng thái `CALIPER_VERIFIED`, và máy có `OpenSCAD CLI` (hiện `NOT_INSTALLED`).

---

## 1. Khởi Động Nhanh (`Quick Start`)

Mở Windows PowerShell tại thư mục gốc repo `D:\Khanh_beo` và chạy:

```powershell
.\run.ps1 demo
```

Lệnh trên tự động sinh asset offline (nếu thiếu), khởi chạy máy chủ mô phỏng localhost `http://127.0.0.1:8765` và mở giao diện **KhanhChos Xiaozhi Studio** trên trình duyệt.

### Các lệnh điều phối thống nhất (`.\run.ps1`)

| Lệnh | Tác dụng | Ghi chú |
| :--- | :--- | :--- |
| `.\run.ps1 demo [-Port 8765] [-BindHost 127.0.0.1] [-NoBrowser]` | Chạy web mô phỏng + WebSocket Xiaozhi offline | Dùng `-BindHost 0.0.0.0` khi cho phép ESP32 thật trên Wi-Fi LAN gọi `/api/ota` và `/xiaozhi/v1/` |
| `.\run.ps1 test [-SkipBrowser]` | Chạy toàn bộ test đơn vị, parity C++/JS/Python, WebSocket soak 100 lượt & Playwright E2E | Hỗ trợ cả đường dẫn chứa dấu cách |
| `.\run.ps1 doctor` | Kiểm tra toolchain, SHA-256 5 file gốc, validator GPIO & dò AI cục bộ | Không sửa file |
| `.\run.ps1 build [-CheckOnly] [-ArduinoOnly]` | Kiểm tra overlay `e954b6b3`, biên dịch tuần tự 8 sketch Arduino S3 / ESP-IDF | `-CheckOnly` chỉ đọc; full build yêu cầu `ESP-IDF >= 6.0.1` |
| `.\run.ps1 model [-ExportStl]` | Sinh `khanhchos_pins.h`, SVG sơ đồ chân, bảng đấu dây, CAD views & dưỡng giấy `1:1` | `-ExportStl` bị khóa (`exit 2`) khi chưa đủ `29` số đo `CALIPER_VERIFIED` |
| `.\run.ps1 checklist` | In trạng thái cổng an toàn trước khi hàn, cổng nạp và cổng STL | Liên kết đủ tài liệu thực hành |

---

## 2. Ma Trận Chứng Cứ Kỹ Thuật (Phân Mức Trung Thực 4+ Tầng)

Mọi tuyên bố trong workspace được phân biệt rạch ròi giữa đo thật trên bo, biên dịch thật, đo trên PC và thiết kế/giả lập:

| Nhãn mức chứng cứ | Hạng mục đã thực hiện | Kết quả quan sát thực tế | File / Bằng chứng đối chiếu |
| :--- | :--- | :--- | :--- |
| **`[Hardware-Verified]`** | Bước 1 (`01_board_info.ino`) & Bước 3 (`02_st7789_test.ino`, `02b_st7789_faces.ino` v1) trên PCB `V1695` + `1.54TFT-SPI-ST7789 Ver:1.1` | Flash `16.00 MiB QIO`, PSRAM `8.00 MiB OPI`, `CH343P UART0`, ST7789 đạt `40 MHz` (`~27–28 ms/frame`, `rst=1` Power-On, không brownout) | [`NHAT_KY_TIEN_DO.md`](NHAT_KY_TIEN_DO.md), [`tests/arduino/`](tests/arduino/) |
| **`[Build-Verified]`** | Biên dịch tuần tự 8/8 sketch Arduino ESP32-S3 (`01..06`, gồm `03..06` mới) & `g++` syntax 3 profile (`config.h`) | **8/8 PASS (`exit=0`)** qua `arduino-cli` (`FQBN esp32s3` OPI PSRAM, flash `8–22%`, RAM `6–8%`); `g++ config.h` `PASS` (`no-amp`, `amp`, `cam-lab`) | [`firmware/build_reports/build_manifest.json`](firmware/build_reports/build_manifest.json), [`.\run.ps1 build -ArduinoOnly`](run.ps1) |
| **`[PC-Measured]`** | Parity C++ (`verify_rle16.exe`, `verify_02b_sdf.exe`), WebSocket 100 lượt soak, `tracemalloc`, full test & đường dẫn có dấu cách | **44/44 test PASS (`0` skip, `0` failure)** trên workspace & bản sao có dấu cách (`isolated_r3_run.log`); soak 100 lượt xử lý **800 binary frames** với bộ nhớ ổn định không rò rỉ *(giá trị đo trực tiếp p50/p95 & đỉnh `tracemalloc` mới nhất ghi tự động tại `tests/reports/soak_100_turns.json`)* | [`tests/reports/soak_100_turns.json`](tests/reports/soak_100_turns.json), [`tests/reports/isolated_r3_run.log`](tests/reports/isolated_r3_run.log), [`tests/reports/test_summary.json`](tests/reports/test_summary.json) |
| **`[Simulated]`** | Web KhanhChos Studio (`02b` SDF RGB565, `02c` meme fixed-point + wipe RGB565, Web Audio lip-sync, Robot 3D, Faults, Opt-in Mic/Cam OFF mặc định) & `MockAdapter` | Chromium Playwright Desktop (`1366×900`) & Mobile (`390×844`) `0` lỗi console/page; `MockAdapter` trả lời tiếng Việt tất định; `RealAIAdapter` trả lỗi trung thực khi thiếu Ollama/STT/TTS | [`sim/index.html`](sim/index.html), [`services/demo_server.py`](services/demo_server.py), [`tests/test_browser_e2e.py`](tests/test_browser_e2e.py) |
| **`[Design-Only]`** | Sơ đồ chân `INMP441`, `MAX98357A`, cổng CAD 3D AABB (`0/136` va chạm, `mic_spk=67.9154 mm`, `wifi_keepout=11.1 mm`, `fpc_r=7.0 mm`, `tip_deg=60.55°`), bảng `16M` partition | Hợp lệ về toán học/kiểm tra tĩnh; **chưa xác minh trên bo thật hoặc thước kẹp thật** | [`hardware/pinmap.json`](hardware/pinmap.json), [`hardware/generated/wiring_diagram.svg`](hardware/generated/wiring_diagram.svg), [`mechanical/exports/preview_views.png`](mechanical/exports/preview_views.png) |
| **`[Unverified]`** | Full build `ESP-IDF >= 6.0.1` (Xiaozhi `e954b6b3` & `esp-idf-diag`), xuất `.stl` bằng `OpenSCAD`, đo `INMP441` / `MAX98357A` / `OV2640 D0–D7`, mạch pin `16340 + 5V 2A` | PC chưa cài `idf.py` (`IDF_NOT_INSTALLED`) và chưa cài `openscad` (`NOT_INSTALLED`); chưa đụng phần cứng từ Bước 4 trở đi | [`firmware/TOOLCHAIN_AND_UPSTREAM.md`](firmware/TOOLCHAIN_AND_UPSTREAM.md), [`hardware/bringup_checklist.md`](hardware/bringup_checklist.md) |

---

## 3. Tổng Hợp Kiến Trúc & Hệ Sinh Thái Tệp Trong Repo

1. **Phần cứng & An toàn điện (`hardware/`):**
   - [`pinmap.json`](hardware/pinmap.json) + [`pin_validator.py`](hardware/pin_validator.py) + [`generate_artifacts.py`](hardware/generate_artifacts.py) → sinh [`khanhchos_pins.h`](hardware/generated/khanhchos_pins.h), [`wiring_table.md`](hardware/generated/wiring_table.md), [`wiring_diagram.svg`](hardware/generated/wiring_diagram.svg).
   - Hồ sơ thực hành cho người mới: [`bom.md`](hardware/bom.md) (`P01..P10`, `A01..A07`), [`power_budget.md`](hardware/power_budget.md) (Chế độ A `406.4 mA`, Chế độ B `686.4 mA`, Chế độ C `806.4 mA`, tính toán trở dây `0.1 mm`), [`bringup_checklist.md`](hardware/bringup_checklist.md) (Stage 0–6).
2. **Firmware Xiaozhi & Diagnostic (`firmware/`):**
   - Overlay bo [`khanhchos-s3-cam-n16r8`](firmware/xiaozhi-overlay/main/boards/khanhchos-s3-cam-n16r8/README.md) (`config.json`, `config.h`, `khanhchos_s3_cam_board.cc`, `apply_overlay.py`, `patches/kconfig_cmake_entries.json`) bám `78/xiaozhi-esp32 @ e954b6b3`.
   - Scaffold ESP-IDF độc lập [`firmware/esp-idf-diag`](firmware/esp-idf-diag/main/diag_main.c) (`idf_component.yml`, `partitions_16m.csv`) và 4 sketch Arduino S3 an toàn [`firmware/arduino_diag/`](firmware/arduino_diag/) (`03_inmp441_test`, `04_max98357a_test` mặc định `HAS_AMP=0`, `05_ov2640_test` mặc định `PINS_VERIFIED=0`, `06_khanhchos_minimal_diag`).
   - 5 file gốc bất biến tại `tests/arduino/{01..02c}` & `meme_assets.h` **nguyên vẹn 100% SHA-256**.
3. **Backend WebSocket, Audio & AI (`services/` + `shared/`):**
   - Giao thức chung [`shared/protocol_schema.json`](shared/protocol_schema.json), [`shared/state_machine.py`](shared/state_machine.py), [`sim/js/state_machine.js`](sim/js/state_machine.js), [`shared/golden_io_cases.json`](shared/golden_io_cases.json).
   - Server thuần stdlib RFC 6455 [`ws_protocol.py`](services/ws_protocol.py) & [`demo_server.py`](services/demo_server.py), BinaryProtocol v1/v2/v3, [`ai_adapter.py`](services/ai_adapter.py) (`MockAdapter` offline + `RealAIAdapter` opt-in an toàn).
4. **Giao diện Mô phỏng & Cơ khí 3D (`sim/` + `mechanical/`):**
   - UI [`sim/index.html`](sim/index.html) kế thừa phong cách `KhanhChos_Studio.html`, bổ sung render 02b/02c trung thực, Robot 3D tách lớp `P01..P10`, điều khiển lỗi & quyền thiết bị riêng tư.
   - CAD [`mechanical/dimensions.json`](mechanical/dimensions.json), [`cad_engine.py`](mechanical/cad_engine.py), [`khanhchos_enclosure.scad`](mechanical/khanhchos_enclosure.scad), [`measurement_guide.md`](mechanical/measurement_guide.md), ảnh dựng [`preview_views.png`](mechanical/exports/preview_views.png), [`exploded_diagram.svg`](mechanical/exports/exploded_diagram.svg), dưỡng giấy [`paper_gauge_1to1.svg`](mechanical/exports/paper_gauge_1to1.svg).

---

## 4. Tóm Tắt 3 Vòng Phản Biện Độc Lập Bằng Codex CLI

| Vòng | Session ID & Trạng thái | Điểm phát hiện chính & Hành động đã sửa | Tài liệu |
| :-: | :--- | :--- | :--- |
| **Vòng 1** | `01a2c8ec-bbcb-7fb3-98d7-dd4a5cb7fa4d` (`exit 0`) | Chuẩn hóa công suất 3 chế độ (`806.4 mA` Mode C), khóa biên điện áp chân & BTL speaker `OUT-`, chặn pin trên `V1695`, bảo vệ C `#if defined()`, loại suy diễn sai dây `AWG`; phản bác đúng 1 khuyến nghị không chuẩn upstream | [`codex_review_round1.md`](tests/reports/codex_review_round1.md) |
| **Vòng 2** | `01a2caf3-121b-75c0-9937-c0625afc0e5d` (`exit 0`) | Sửa API `EnterWifiConfigMode()` & bộ font `xiaozhi-fonts` 2.x khớp SHA `e954b6b3`, thêm `ALLOW_JPEG_INPUT`, `idf_component.yml`, buffer DMA `on_color_trans_done`, I2S ms + TX drain, `-DSDKCONFIG`, khóa atomic `Device-Id`, hủy timer sample khi Abort, race Mic/Cam, trung thực Real STT/TTS + chặn redirect, RFC 6455 & pixel parity | [`codex_review_round2.md`](tests/reports/codex_review_round2.md) |
| **Vòng 3** | `01a2cb26-92c4-78c2-aa9a-b42da3ac2020` (`exit 0`) | Chặn lỗi an toàn P0 hướng dẫn sạc `"16340 CR123A"` trong `README.md`, sửa ngân sách USB `CH343P` (`500 mA` Full-Speed), mở route `/xiaozhi/v1/` khớp `/api/ota`, khóa `CALIPER_VERIFIED` chống lách gate STL, bảo vệ frame stream khi `ping()` timeout (`asyncio.shield`), chặn DNS spoofing bằng `ipaddress`, sửa quoting `run.ps1`, thống nhất FPC 24 chân `OV2640` | [`codex_review_round3.md`](tests/reports/codex_review_round3.md) |

---

## 5. Việc Người Dùng Cần Chuẩn Bị / Cung Cấp Tiếp Theo

Để mở khóa từ bước mô phỏng sang hàn lắp và in 3D thật, cần lần lượt thực hiện & gửi bổ sung các hạng mục sau:

1. **Vật tư còn thiếu cần mua trước Bước 5 (`GAP-03`):**
   - `1×` Module khuếch đại I²S **`MAX98357A`** (`P10`).
   - Dây điện mềm **`22–24 AWG`** (đỏ/đen) cho đường nguồn `5V/GND` & loa `8 Ω 2 W` (`A01`).
   - `1–2` tụ `100 µF` + tụ gốm `0.1 µF` (`A07`) và dây jumper cái–cái để thử Bước 4–6 trước khi hàn cố định.
2. **Ảnh chụp & Xác nhận cần bổ sung (`GAP-01` & `GAP-02`):**
   - Ảnh chụp **cận cảnh thân vỏ & mã chữ in trên 2 viên pin** đang có (để xác nhận chắc chắn cell Li-ion `3.7 V` có bảo vệ vs `CR123A 3.0 V` sơ cấp không sạc được) + **ảnh rõ mặt trước/sau bo sạc xả `5 V 2 A`** đọc tên IC sạc & điện trở `R_PROG` trước khi xem xét mở `GAP-01`.
   - Ảnh rõ hoặc thông mạch xác nhận sơ đồ chân **`TY-OV2640-V1.0` / `PCB V1695` (`D0–D7`)** để đóng `GAP-02`.
3. **29 Số đo thước kẹp thực tế (mở khóa in 3D STL):**
   - In [`mechanical/exports/paper_gauge_1to1.svg`](mechanical/exports/paper_gauge_1to1.svg) tỷ lệ `100%`, đo đối chiếu vạch `100.0 mm` & `50.0 mm`.
   - Điền đủ `29` số đo phần cứng `P05..P10` theo bảng trong [`mechanical/measurement_guide.md`](mechanical/measurement_guide.md) (nhớ **rút toàn bộ nguồn USB** trước khi đo!), cập nhật vào [`mechanical/dimensions.json`](mechanical/dimensions.json) với trạng thái `"CALIPER_VERIFIED"`.
4. **Thứ tự thực hành phần cứng khuyến nghị (USB-Only `Rev A`):**
   - Chạy **Stage 4** (`firmware/arduino_diag/03_inmp441_test` — kiểm tra kỹ `INMP441 VDD = 3.3 V`, cấm `5 V`) → chờ mua xong `MAX98357A + 22-24 AWG` để chạy **Stage 5** (`04_max98357a_test` dùng hub USB có nguồn ngoài / adapter `5V >= 1.5A`) → xác nhận `GAP-02` rồi chạy **Stage 6** (`05_ov2640_test`).
