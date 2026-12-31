# Phiếu Kiểm Thử Phần Cứng Từng Bước (Bring-Up Checklist: Stage 0–6) — KhanhChos Xiaozhi ESP32-S3

> [!CAUTION]
> **Nguyên tắc vàng trước khi chạm mỏ hàn hoặc cấp điện:**
> 1. **CHỈ DÙNG NGUỒN USB-UART (`CH343P`)** cho toàn bộ `Stage 0–6`. **KHÔNG** nối 2 pin `16340` hay mạch `5 V 2 A` (`GAP-01`).
> 2. **TEST BẰNG HEADER / DÂY JUMPER TẠM TRƯỚC KHI HÀN CỐ ĐỊNH:** Ở `Stage 3–6`, luôn cắm/kẹp thử qua hàng chân header 2.54 mm và dây jumper cái–cái để xác nhận linh kiện chạy ổn định 100% trước khi hàn dây chết vào bo hoặc lắp vào vỏ `P01..P04`.
> 3. **Mọi thao tác rút/cắm dây đều phải RÚT CÁP USB trước.**

---

## Stage 0 — Kiểm tra an toàn điện, vật lý & dây dẫn trước cấp nguồn

- **Trạng thái hiện tại:** 🟡 **BẮT BUỘC CHẠY LẠI MỖI LẦN THAY ĐỔI DÂY / HÀN MỚI**
- **Dụng cụ:** Đồng hồ vạn năng (VOM thang thông mạch & đo điện trở), kính lúp/camera điện thoại soi mối hàn, cáp USB-C truyền dữ liệu (`A02`), quạt hút khói hàn (khi hàn).
- **Điều kiện tiên quyết:** Bo `V1695` và toàn bộ mô-đun đang **rút hoàn toàn khỏi nguồn USB**. Hai viên pin `16340` + mạch `5 V 2 A` (`A03`) được cất riêng ra khỏi bàn test.
- **Các bước kiểm tra & khuyến nghị đấu nối tạm:**
  1. Kiểm tra khe thẻ MicroSD trên mặt sau `V1695` **hoàn toàn trống** (nhường `GPIO38, 39, 40`).
  2. Đo thông mạch giữa `5V` ↔ `GND` và `3V3` ↔ `GND` trên bo `V1695` và trên từng mô-đun (`ST7789`, `INMP441`, `MAX98357A`) **trước khi cắm nguồn**.
  3. Kiểm tra cáp USB-C cắm đúng cổng **`USB-UART (CH343P)`** (không cắm nhầm sang `USB-OTG` khi nạp cấu hình `CDCOnBoot=Disabled`).
  4. Kiểm tra cỡ dây: **tuyệt đối không** dùng dây đồng `0.1 mm` (`A04`) cho nguồn `5V`, `3V3`, `GND` chính hoặc dây loa; chỉ dùng dây `22–24 AWG` (`A01`) cho nguồn/loa.
- **Tiêu chí ĐẠT (`PASS`):**
  - Không có ngắn mạch (không kêu bíp thông mạch; điện trở `VCC–GND` > vài trăm `Ω` / ổn định theo nạp tụ).
  - Khe MicroSD trống; pin `16340` cách ly hoàn toàn; các dây nguồn/tín hiệu đúng màu, không tưa sợi chạm chéo.
- **Ngưỡng CẮT NGUỒN KHẨN CẤP (`EMERGENCY STOP`):**
  - Nghe tiếng "rè"/nóng bất thường ở cổng USB PC hoặc chip `1117C 33` / `CH343P` nóng rát ngay khi cắm (< 5 giây).
  - Phát hiện chập `GND–VCC` trên bo màn `ST7789` hoặc mô-đun vừa hàn.
  - Ngửi thấy mùi khét nhựa thông bất thường hoặc thấy khói.
- **Cô lập lỗi nhanh:** Rút cáp USB ngay lập tức → soi cầu thiếc dưới kính lúp/ảnh zoom → dùng bấc hút thiếc/nhựa thông vệ sinh sạch → đo lại VOM trước khi cắm lại.

---

## Stage 1 — Kiểm tra bo trần ESP32-S3-CAM N16R8 (`01_board_info.ino`)

- **Trạng thái hiện tại:** ✅ **ĐÃ PASS (14/12/2026)** *(Chạy lại nếu thay bo mới hoặc nghi ngờ hỏng Flash/PSRAM/cáp USB).*
- **Dụng cụ:** Cáp USB-C data (`A02`), PC cài Arduino IDE `2.3.7` (`esp32:esp32 3.3.12`) hoặc `arduino-cli`, VOM.
- **Điều kiện tiên quyết:** Đạt `Stage 0`. Chưa nối ngoại vi (`ST7789`, `INMP441`, `MAX98357A`) khi test bo trần lần đầu.
- **Thiết lập & Khuyến nghị:**
  - Chưa hàn cố định bất kỳ dây nào vào header; cắm trực tiếp USB-UART.
  - FQBN khóa: `Flash Mode: QIO 80MHz`, `Flash Size: 16MB`, `PSRAM: OPI PSRAM`, `Partition: 16M (3MB APP/9.9MB FATFS)`, `USB Mode: Hardware CDC and JTAG`, `Upload Mode: UART0 / Hardware CDC`, `USB CDC On Boot: Disabled`, Serial `115200 baud`.
- **Tiêu chí ĐẠT (`PASS`):**
  - Log Serial hiển thị rõ: `Chip = ESP32-S3, revision = 2, cores = 2`, `SDK = v5.5.5`, `reset reason = 1` (`ESP_RST_POWERON`).
  - `Flash physical = 16777216 bytes (16.00 MiB)`, `PSRAM initialized = YES`, `PSRAM detected = 8388608 bytes (8.00 MiB)`.
  - `Uptime` tăng đều mỗi `5000 ms`, `Internal 8-bit heap free` ổn định (`~356 KB`), không reset lặp.
  - (Khuyến nghị bổ sung đo VOM): Điện áp chân `5V` đạt `4.75–5.25 V`, chân `3V3` đạt `3.20–3.40 V`.
- **Ngưỡng CẮT NGUỒN KHẨN CẤP:**
  - `1117C 33` nóng bỏng tay, `3V3 < 3.0 V` hoặc `5V < 4.5 V`, hoặc `ESP_RST_BROWNOUT` xuất hiện liên tục.
- **Cô lập lỗi nhanh:**
  - *Dừng im sau `entry 0x403c88b8`:* kiểm tra lại `USB CDC On Boot: Disabled` (khi cắm cổng `USB-UART`) và `Flash Mode: QIO 80MHz` (không chọn `OPI` cho Flash).
  - *`PSRAM initialized = NO`:* kiểm tra `Tools > PSRAM: OPI PSRAM`.
  - *Không nhận cổng COM:* kiểm tra driver WCH `CH343P` và thử cáp USB-C khác (loại trừ cáp chỉ sạc).

---

## Stage 2 — Đối chiếu bảng chân PCB V1695 & Khóa xung đột phần mềm

- **Trạng thái hiện tại:** ✅ **ĐÃ PASS (14/12/2026)** · Đã kiểm chứng tự động qua `hardware/pin_validator.py`.
- **Dụng cụ:** PC chạy Python 3, file `hardware/pinmap.json`, bo thật `V1695` để soi silkscreen mặt trước & sau.
- **Điều kiện tiên quyết:** Đạt `Stage 1`.
- **Các bước kiểm tra:**
  1. Chạy lệnh kiểm tra tự động:
     ```powershell
     python hardware\pin_validator.py --all-profiles
     python hardware\generate_artifacts.py
     ```
  2. Đối chiếu trực quan trên bo `V1695` thật:
     - Nhóm `•` PSRAM (`GPIO35–37`), nhóm `~` MicroSD (`GPIO38–40`), nhóm `—` Camera (`GPIO4–13, 15–18`).
     - LED `IO2` (`GPIO2`), RGB LED (`GPIO48`), chân `3V3` và chân `EN` nằm sát ngay dưới `3V3`.
- **Tiêu chí ĐẠT (`PASS`):**
  - `pin_validator.py --all-profiles` trả về `suite_passed=True`, `pcb_v1695_locked` có `Hard Errors (0): None`.
  - Ghi nhận đúng cổng chặn an toàn (`can_export_formal_solder_diagram=False`, `can_emit_peripheral_flash_cmd=False`).
- **Ngưỡng CẮT NGUỒN KHẨN CẤP:** Không áp dụng (kiểm tra tĩnh trên máy & mắt thường, bo rút nguồn).
- **Cô lập lỗi nhanh:** Nếu phát hiện biến thể PCB khác marking `V1695 127294G_Y1127_231016`, dừng lại ngay, đo thông mạch header và cập nhật `pinmap.json` trước khi cắm bất kỳ dây nào.

---

## Stage 3 — Kiểm thử độc lập màn hình `ST7789 1.54" Ver:1.1` (`02_st7789_test` / `02b` / `02c`)

- **Trạng thái hiện tại:** ✅ **ĐÃ PASS `02_st7789_test.ino` & `02b` bản v1 (14/12/2026)** · `02b` v2 SDF & `02c` sẵn sàng test tiếp nếu muốn.
- **Dụng cụ:** Màn `1.54TFT-SPI-ST7789 Ver:1.1` (`P05`), dây jumper cái–cái qua header 2.54 mm (**khuyên dùng jumper tạm trước khi hàn cố định**), VOM.
- **Điều kiện tiên quyết:** Đạt `Stage 0–2`. Đã đo chắc chắn **không chập `GND–VCC`** trên bo màn `P05`. Rút nguồn USB trước khi cắm 8 dây.
- **Đấu dây khóa (`pcb_v1695_locked`):**
  - `GND -> GND` | `VCC -> 5V` (qua LDO `U7 W206-3.3`) | `BL -> 3V3` *(CẨN THẬN: không cắm nhầm chân `EN`)*
  - `SCL -> GPIO21` | `SDA -> GPIO47` | `DC -> GPIO14` | `RST -> GPIO2` (chia `IO2 LED`) | `CS -> GPIO38` (khe SD trống)
- **Tiêu chí ĐẠT (`PASS`):**
  - Lên hình ngay ở `10 MHz` (`SPI_MODE0`, `INVON`, `RGB`, `rot=0`): nền đen sâu, viền trắng `2 px` đủ 4 cạnh, 4 ô góc `TL=Đỏ, TR=Lục, BL=Lam, BR=Vàng`, 6 cột màu rõ nét không sọc rác.
  - Phím `s` nâng lên `20 MHz` và `40 MHz` (`clear=27 ms` ~37 FPS) sạch nét; `reset reason = 1`, `PSRAM free` giữ nguyên (`0` xung đột).
  - (Nếu test `02b` v2 / `02c`): chạy ổn định không nhiễu SPI, không rò PSRAM, điện áp `3V3 >= 3.15 V`.
- **Ngưỡng CẮT NGUỒN KHẨN CẤP:**
  - Màn hình nóng bất thường ở mặt sau (`U7` hoặc `U6`), trắng xóa kèm `1117C 33` nóng gắt, hoặc `reset reason = brownout`.
- **Cô lập lỗi nhanh:**
  - *Màn đen, đèn nền không sáng:* kiểm tra dây `BL` có cắm nhầm sang chân `EN` trên `V1695` không.
  - *Màn sáng nền trắng nhưng không lên hình / sọc nhiễu:* hạ SPI về `10 MHz` hoặc `4 MHz`, kiểm tra lại dây `CS=38`, `DC=14`, `RST=2`, đảm bảo khe MicroSD trống.
  - *Sai màu / lệch viền:* thử phím `i` (`INVON/INVOFF`), `b` (`RGB/BGR`), `r` (`rotation 0..3`).

---

## Stage 4 — Kiểm thử độc lập micro I²S `INMP441` *(I²S0 Simplex RX `16 kHz`)*

- **Trạng thái hiện tại:** ⬜ **CHƯA THỰC HIỆN (Ưu tiên kế tiếp — Step 4)**
- **Dụng cụ:** Mô-đun `INMP441` (`P08`, lô `CU212906`), header/breadboard + dây jumper tạm (**CHƯA hàn cố định**), VOM, sketch test I²S0 Simplex RX (`driver/i2s_std.h`).
- **Điều kiện tiên quyết:** Đạt `Stage 0–2`. Đã đo thông mạch giữa `VDD` và `GND` trên `INMP441`. Kiểm tra lại chắc chắn dây nguồn `INMP441` cắm vào **`3V3`**, **TUYỆT ĐỐI KHÔNG CẮM `5V`**.
- **Đấu dây khóa (`pcb_v1695_locked`):**
  - `VDD -> 3V3` (**3.3 V nghiêm ngặt, tối đa 3.6 V**) | `GND -> GND` | `L/R -> GND` (kênh trái)
  - `SCK -> GPIO41` (`BCLK = 1.024 MHz`) | `WS -> GPIO42` (`LRCLK = 16 kHz`) | `SD -> GPIO1` (`DIN`)
  - *Lưu ý:* Nếu màn `ST7789` đang nối vào chân `3V3` duy nhất cho `BL`, tạm dùng breadboard hoặc jumper chia chữ Y để test riêng `INMP441` trước (không hàn chập lên chân header).
- **Quy trình test đề xuất:**
  1. Đo điện áp tại chân `VDD` của `INMP441` bằng VOM ngay sau khi cấp nguồn (`3.20–3.40 V`).
  2. Ghi log `5 s` im lặng tuyệt đối và `5 s` nói ở khoảng cách cố định (`~30 cm`), chuyển đổi mẫu `24-bit signed` trong slot `32-bit` (Philips I²S, `BCLK = 64 × 16,000 = 1.024 MHz`) sang `PCM16` với sign-extension đúng.
- **Tiêu chí ĐẠT (`PASS`):**
  - Không có mẫu toàn `0` (`zero-sample ratio < 1%`), không kẹt giá trị hằng `-1` / `0x7FFFFF` (clipping).
  - RMS khi nói cao hơn rõ rệt so với nền im lặng (`SNR` phân biệt rõ, ví dụ `RMS_speech / RMS_silence >= 4x`), không nhiễu xung click.
  - Bo chạy liên tục ≥ 2 phút với `reset reason = 1`, `INMP441` nguội hoàn toàn.
- **Ngưỡng CẮT NGUỒN KHẨN CẤP:**
  - Phát hiện đấu nhầm `VDD` sang `5 V`, hoặc sờ `INMP441` thấy nóng, hoặc `3V3 < 3.0 V`.
- **Cô lập lỗi nhanh:**
  - *Toàn số `0`:* kiểm tra chân `L/R` đã nối `GND` chưa (nếu để hở floating dễ mất khung trái), kiểm tra `SD=GPIO1` và hướng slot `Left/Mono` trong `i2s_std_config_t`.
  - *Giá trị toàn `0xFFFFFFFF` / bão hòa lớn:* kiểm tra sai dịch bit (`>> 8` vs `>> 14` với dữ liệu 24-bit trái-căn trong 32-bit) hoặc thiếu xung `SCK` liên tục.

---

## Stage 5 — Kiểm thử độc lập ampli `MAX98357A` + Loa `3525 8 Ω 2 W` *(I²S1 Simplex TX)*

- **Trạng thái hiện tại:** ⛔ **BỊ CHẶN (`GAP-03` — Chưa mua `MAX98357A` `P10` và dây `22–24 AWG` `A01`)**
- **Dụng cụ:** Ampli `MAX98357A` (`P10`), loa `3525 8 Ω 2 W` (`P09`), dây `22–24 AWG` (`A01`) cho `VIN/GND` & loa, tụ lọc `100 µF + 0.1 µF` (`A07`), jumper tạm cho tín hiệu I²S, VOM, nguồn USB có khả năng cấp ≥ `1.0–2.0 A` *(hub USB có nguồn ngoài / adapter 5V ổn áp; lưu ý cổng USB 3.0 trên PC vẫn chỉ bảo đảm `500 mA` cho cầu `CH343P` USB 2.0 Full-Speed trước đỉnh `686.4 mA`)*.
- **Điều kiện tiên quyết:** Đạt `Stage 0–2`, đã có đủ `P10` và `A01`. Kiểm tra VOM giữa `VIN–GND` và `OUT+–OUT-` không chập.
- **Đấu dây khóa (`pcb_v1695_locked`):**
  - `VIN -> 5V` (dây `22–24 AWG`, gắn tụ `100 µF + 0.1 µF` sát `VIN/GND`) | `GND -> GND` (`22–24 AWG`)
  - `BCLK -> GPIO39` | `LRC -> GPIO40` | `DIN -> GPIO48` *(Firmware BẮT BUỘC `#define CONFIG_KHANHCHOS_ENABLE_SPEAKER_AMP` để tắt `BUILTIN_LED_GPIO`)*
  - **Loa `8 Ω 2 W`:** nối hai dây `22–24 AWG` trực tiếp vào **`OUT+` và `OUT-`**. **TUYỆT ĐỐI KHÔNG nối `OUT-` xuống `GND` và KHÔNG nối loa vào GPIO.**
  - Giữ khe MicroSD (`GPIO38–40`) trống hoàn toàn.
- **Tiêu chí ĐẠT (`PASS`):**
  - Phát sóng sin chuẩn `1 kHz` ở biên độ thấp (`-20 dBFS` → tăng dần `-6 dBFS`) trong trẻo, không rè, không méo tiếng, không cắt xung.
  - `5V` đo tại bo không tụt dưới `4.60 V`; không xảy ra `ESP_RST_BROWNOUT` khi phát liên tục `60 s`.
  - IC `MAX98357A` chỉ ấm nhẹ (≤ ~50°C), không nóng rát.
- **Ngưỡng CẮT NGUỒN KHẨN CẤP:**
  - Loa kêu "bụp" lớn rồi im kèm reset ESP32 (`brownout`).
  - `MAX98357A` nóng bỏng trong vài giây (dấu hiệu chập `OUT+/OUT-` xuống `GND` hoặc sai cực nguồn `VIN`).
  - Ngửi thấy mùi khét từ cuộn dây loa hoặc tụ lọc bị ngược cực.
- **Cô lập lỗi nhanh:**
  - *Im lặng hoàn toàn:* kiểm tra chân `SD` (Shutdown) trên module `MAX98357A` (cần kéo lên đủ mức bật kênh trái/phải theo datasheet mạch breakout), kiểm tra `GPIO48` đã tắt driver RGB LED chưa, kiểm tra khe SD trống.
  - *Phát tiếng bị reset bo:* do cổng USB 2.0 giới hạn dòng hoặc thiếu tụ `100 µF` trên `5V` hoặc dây nguồn `VIN/GND` quá mảnh (phải dùng `22–24 AWG`).

---

## Stage 6 — Kiểm thử độc lập Camera `TY-OV2640-V1.0` (`GAP-02`) & Tích hợp tăng dần

- **Trạng thái hiện tại:** ⬜ **CHƯA THỰC HIỆN (Chờ đóng `GAP-02` & hoàn tất Stage 4–5)**
- **Dụng cụ:** Bo `V1695` kèm `TY-OV2640-V1.0` (`P07`), sơ đồ nguyên lý `PCB V1695` (hoặc đồng hồ kim nhỏ đo thông mạch FPC), bộ định tuyến Wi-Fi thử nghiệm riêng.
- **Điều kiện tiên quyết:** Đạt `Stage 0–5`. **Xác minh sơ đồ/thông mạch 8 chân `CAM_D0..D7`** trên `V1695` trước khi bật DMA camera (đóng `GAP-02`). Không nối đồng thời mọi thứ khi chưa test camera độc lập.
- **Quy trình 2 pha:**
  - **Pha 6A (Độc lập OV2640 — tắt LCD/Audio nếu cần chẩn đoán):**
    1. Cấp `XCLK = 20 MHz` (`GPIO15`) và probe SCCB (`SIOD=4, SIOC=5`), xác nhận đọc đúng Sensor ID `OV2640` (`0x26 / 0x42` hoặc địa chỉ SCCB `0x30/0x60`).
    2. Chụp thử **`100` khung `QVGA JPEG`** (1 framebuffer trong PSRAM) trên mạng nội bộ, ghi log số khung thành công, số khung lỗi, `ms/frame`, `Internal free`, `PSRAM free`.
  - **Pha 6B (Tích hợp tăng dần — Incremental Concurrency):**
    1. Bật `ST7789 (40 MHz)` + `INMP441 (I²S0 16 kHz)` → kiểm tra không mất gói âm thanh, không sọc màn hình.
    2. Thêm `MAX98357A (I²S1 24 kHz)` → kiểm tra phát/thu song song (simplex 2 port độc lập, `GPIO48` đã tắt RGB LED), đo lại `5V` & `3V3`.
    3. Thêm `OV2640` chụp theo yêu cầu (on-demand) + Wi-Fi → theo dõi nhiệt độ `1117C 33` và biên độ sụt áp `5V` (đỉnh dự kiến Chế độ C lên tới `806.4 mA`, vượt `500 mA` của cổng USB máy tính chuẩn kể cả USB 3.0 qua `CH343P` Full-Speed; **bắt buộc dùng hub USB có nguồn ngoài hoặc adapter `5 V >= 1.5–2 A`** khi chạy tích hợp đầy đủ).
- **Tiêu chí ĐẠT (`PASS`):**
  - Probe SCCB ra đúng ID `OV2640`, chụp đủ `100/100` (hoặc `>= 98/100`) khung `QVGA JPEG` đúng màu sắc (không sọc hoán vị `D0–D7`).
  - Tổ hợp đầy đủ `ST7789 + INMP441 + MAX98357A + OV2640 (on-demand) + Wi-Fi` chạy ổn định ≥ 10 phút trên USB, `reset reason = 1`, `3V3 >= 3.15 V`, không rò rỉ heap/PSRAM.
- **Ngưỡng CẮT NGUỒN KHẨN CẤP:**
  - `1117C 33` quá nhiệt (> 85°C, bỏng tay) hoặc ESP32 brownout liên tục khi bật Wi-Fi + Camera + Loa.
  - Hình ảnh toàn xanh/tím/rác kèm sụt áp nặng `3V3` (nghi ngờ ngắn mạch cáp FPC camera).
- **Cô lập lỗi nhanh:**
  - *Probe SCCB thất bại:* kiểm tra lại cáp FPC `TY-OV2640-V1.0` đã gài chặt vào socket trên `V1695` chưa, kiểm tra `XCLK=15`, `SIOD=4`, `SIOC=5`.
  - *Ảnh sai màu / nhiễu sọc ngang dọc:* hoán vị `D0–D7` chưa đúng so với `V1695` (`GAP-02`) — đối chiếu lại cặp chân `11, 9, 8, 10, 12, 18, 17, 16` theo mạch thật thay vì giả định `ESP32S3-EYE`.

---

## Quy tắc ẩn bí mật trong nhật ký đo (Secret Redaction)

Trước khi lưu log Serial vào `NHAT_KY_TIEN_DO.md` hoặc gửi báo cáo:
- **Xóa / thay bằng `<REDACTED>`** toàn bộ `Wi-Fi SSID` nhạy cảm, mật khẩu Wi-Fi, `Authorization / Bearer token`, `Device-Id / MAC` thật nếu cần ẩn, URL server nội bộ chứa key, và tuyệt đối không lưu dữ liệu âm thanh/ảnh camera riêng tư vào Git.
