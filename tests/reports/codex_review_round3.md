# Codex CLI Review Report — Round 3 (Isolated Path Verification, Safety Gates & Regression Audit)

- **Reviewer:** Codex CLI (`codex.cmd exec --sandbox read-only --effort xhigh`)
- **Session ID:** `01a2cb26-92c4-78c2-aa9a-b42da3ac2020` (`exit 0`)
- **Scope:** Read-only audit of `tests/reports/isolated_r3_run.log` (spaces in path), `run.ps1`, Rev A beginner safety docs (`README.md`, `hardware/bom.md`, `hardware/power_budget.md`, `hardware/bringup_checklist.md`, `hardware/pin_validator.py`), STL caliper gate (`mechanical/cad_engine.py`, `mechanical/measurement_guide.md`, `mechanical/dimensions.json`), and regression checks on all Round 2 patches.

---

## 1. Verbatim Codex CLI Round 3 Report

> ```markdown
> # Engineering Review Round 3 · Chỉ đọc
>
> **Kết luận: chưa chốt hướng dẫn Rev A cho người mới.** Có một lỗi P0 về an toàn pin. Cả 5 file baseline khớp SHA-256 đã khóa và không có diff từ commit `901c08a`. Không sửa file nào.
>
> ## P0 · An toàn
>
> - **README gốc vẫn hướng dẫn sạc bộ pin đang bị khóa bởi GAP-01.** README gọi cell là `16340 CR123A` rồi hướng dẫn sạc riêng lên `4.2 V` và ghép song song. Người mới chỉ đọc README có thể áp dụng hướng dẫn đó cho CR123A sơ cấp `3.0 V`. Quy định USB-only và khóa pin/boost `5 V 2 A` nằm trong tài liệu khác nên không chặn được kịch bản này. Cần bỏ hướng dẫn sạc và sơ đồ đấu pin khỏi quy trình Rev A ngay tại README. [README.md:24] · [README.md:45] · [README.md:100] · [power_budget.md:102]
>
> ## P1 · Lỗi chặn bring-up hoặc làm sai kết quả
>
> 1. **Ngân sách nguồn đánh giá quá cao cổng USB của máy tính.** Tài liệu cho phép dùng cổng USB 3.0 `900 mA` cho tải dự kiến `686.4–806.4 mA`, trong khi đường USB-UART qua `CH343P` là thiết bị Full-Speed. Theo USB-IF, cổng USB 3.0 chuẩn vẫn chỉ bảo đảm tối đa `500 mA` cho thiết bị USB 2.0. Stage 6 còn dẫn `475 mA` cho tải tích hợp mà bảng nguồn tính `806.4 mA`. Cần thống nhất ngân sách và yêu cầu nguồn USB có khả năng cấp dòng đã xác minh trước Stage 5–6.
> 2. **Provisioning Round 2 trả URL mà chính demo server từ chối.** Qua handler thật với I/O trong bộ nhớ, `POST /api/ota` trả `/xiaozhi/v1/` và WebSocket Upgrade vào URL đó nhận `404`. `run.ps1 demo` cũng bind cứng `127.0.0.1`, vì vậy ESP32 trên LAN không thể gọi OTA qua IP máy tính theo README. Cần dùng URL server thực sự phục vụ, hỗ trợ bind LAN có chủ đích và test kết nối bằng URL nhận từ OTA.
> 3. **`-ArduinoOnly` có thể trả `0` dù chưa build sketch nào, và vẫn gọi nhánh build ESP-IDF.** Mô phỏng thiếu Arduino CLI cho kết quả `MISSING_ARDUINO_CLI`, exit `0`; điều kiện cuối chỉ bắt trạng thái `FAIL`. Tên `--sketch` sai cũng cho danh sách rỗng. Ngoài ra, trên Windows script gọi trực tiếp `idf.py` qua `subprocess.run`; kiểm tra cùng cách gọi với một file `.py` có sẵn trả `WinError 193`, còn gọi qua `python.exe` thành công.
> 4. **`cam-lab` vẫn khởi tạo OV2640 lúc boot.** Overlay dời khởi tạo vào `GetCamera()`, nhưng upstream đã pin gọi getter này khi đăng ký công cụ MCP trong `Application::Initialize()`, trước lần chụp đầu. Nếu probe thất bại, constructor upstream trả về nhưng overlay vẫn giữ con trỏ khác `nullptr`, nên lần chụp sau không thử khởi tạo lại.
> 5. **Cổng STL có thể coi số ước tính là số đã đo.** Với dữ liệu hiện tại, hàm export trả `2` và liệt kê 29 mục thiếu. Trong bộ nhớ, giữ nguyên cả 29 giá trị, đổi nhãn thành `DATASHEET_NOMINAL` rồi bật hai cờ thì gate đi qua tới bước tìm OpenSCAD. Hướng dẫn cho phép nhãn này, còn engine chỉ dò đúng chuỗi `ESTIMATED_UNMEASURED`. `checklist` cũng có thể báo `MO` khi chỉ bật cờ đầu tiên.
> 6. **`ping()` timeout có thể làm mất đồng bộ WebSocket.** Tái hiện trong bộ nhớ với một text frame hợp lệ. `ping()` đọc xong header, timeout khi payload chưa tới, rồi `recv()` đọc payload đến muộn như header mới và báo lỗi RSV.
> 7. **Real AI vẫn có hai đường gắn nhãn sai nguồn thoại.** PTT với ô nhập trống tự gửi `Xin chào` trong trường `text`, nên server ghi `text_input` dù người dùng vừa nói câu khác. Ở chiều phát, khi Piper/SAPI thành công, browser nhận WAV thật qua HTTP nhưng WebSocket vẫn gửi packet dựng từ chỉ số frame và RMS.
> 8. **Bộ lọc endpoint local/LAN nhận nhầm hostname DNS.** Kiểm tra trực tiếp cho thấy `10.example.invalid` được phân loại `local/LAN=True`.
>
> ## P2 · Lỗi còn lại
>
> - **Runner còn lỗi quoting và mã thoát.** (`run.ps1:164`, `:294`)
> - **Diagnostic có thể báo hoàn tất sau lỗi.** (`diag_main.c:223`, `:332`; `04_max98357a_test.ino:84`)
> - **Callback webcam cũ có thể xóa preview mới.** (`audio_io.js:391`)
> - **Meme wipe vẫn lệch pixel so với baseline.** (`teddyy_meme.js:379` vs `02c_teddyy_meme.ino:449`)
> - **Tài liệu GAP-02 ghi hai số tiếp điểm FPC khác nhau.** (`bom.md:21` ghi `14 chân` vs `measurement_guide.md:68` ghi `24 chân`)
> ```

---

## 2. Independent Antigravity Audit & Fix Summary

All Round 3 findings were verified independently and resolved prior to final handover:

| ID | Severity | Verdict | Fix Implemented | Verification |
| :--- | :--- | :--- | :--- | :--- |
| **P0** | Critical | **CONFIRMED** | Inserted top `> [!CAUTION]` safety & supersession banner in `README.md` + inline `⛔ [ĐÃ KHÓA AN TOÀN — GAP-01]` locks on `§2 #5–6`, `§3 #2`, and `§4.3` forbidding charging/wiring unverified `"16340 CR123A"` cells / `5V 2A` boost until `GAP-01` is resolved | `test_round3_readme_gap01_safety_and_build_cli_failure_guards` |
| **P1.1** | Important | **CONFIRMED** | Updated `hardware/power_budget.md`, `hardware/bringup_checklist.md`, and `hardware/pin_validator.py` to stop relying on PC USB 3.0 `900 mA` for `CH343P` (USB 2.0 Full-Speed enforces `500 mA` host budget); standardized Stage 5 (`686.4 mA`) & Stage 6 (`806.4 mA`) to require externally powered `5V >= 1.5–2A` hub/adapter | `tests.test_hardware_pins` + `doctor` |
| **P1.2** | Important | **CONFIRMED** | Enabled `/xiaozhi/v1/` and `/xiaozhi/v1` WebSocket Upgrade routes in `services/demo_server.py`, added `-BindHost` parameter in `run.ps1 demo` (default `127.0.0.1`, `-BindHost 0.0.0.0` for LAN ESP32 access), and updated overlay `README.md` | `test_ota_endpoint_binary_json_dispatch_and_real_ai_honesty` connects directly to `POST /api/ota` returned `ws://.../xiaozhi/v1/` |
| **P1.3** | Important | **CONFIRMED** | Made `compile_arduino_sketches` exit `1` on missing `arduino-cli` or unmatched `--sketch`, passed `check_only=True` to `probe_and_build_idf` under `--arduino-only`, required every build `status == "PASS"`, and prefixed `.py` `idf.py` invocations with `sys.executable` | `test_firmware_overlay.py` + `.\run.ps1 build -ArduinoOnly` |
| **P1.4** | Important | **CONFIRMED** | Updated `khanhchos_s3_cam_board.cc` + `kconfig_cmake_entries.json` to document `Application::Initialize()` calling `GetCamera()` at boot and checked `esp_camera_sensor_get() == nullptr` after constructing `Esp32Camera` so failed probes clear `camera_` (`camera_init_failed_ = true`) instead of advertising broken MCP tools | `test_firmware_overlay.py` (compile with ESP-IDF requires `IDF >= 6.0.1`) |
| **P1.5** | Important | **CONFIRMED** | Hardened `mechanical/cad_engine.py::collect_unmeasured_fields` to require `verification_status == "CALIPER_VERIFIED"` on all 29 physical module fields (`parts.P05..P10`), updated `measurement_guide.md`, and updated `run.ps1 checklist` STL check to require `all_measured_verified`, `stl_release_allowed`, and `unmeasured_count == 0` | `test_stl_gate_rejects_datasheet_nominal_relabeling_bypass` (`test_mechanical_cad.py`) |
| **P1.6** | Important | **CONFIRMED** | Shielded single in-flight `self._in_flight_read` task inside `WebSocketConnection._read_until` and cleanly cancelled/awaited it in `close()`, preventing `ping()` timeout from corrupting header/payload frame alignment | Case #5 (`partial_frame_server` timeout mid-frame -> clean `recv() == "hello"`) |
| **P1.7** | Important | **CONFIRMED** | Updated `sim/js/app.js` `stopPtt()` + `demo_server.py` to distinguish `ptt: true` (`mock_ptt_fallback`, empty transcript rejected by `REAL_STT_UNAVAILABLE` in Real AI), and suppressed synthetic `make_opus_frame` packets when Real AI serves local HTTP WAV without an Opus encoder (`ws_binary_audio=False`) | `test_ws_protocol.py` + `.\run.ps1 test` |
| **P1.8** | Important | **CONFIRMED** | Replaced prefix matching in `_is_local_or_lan_url` with `ipaddress.ip_address(...)` + `http`/`https` scheme + exact `localhost`/`.localhost` validation | Blocked `10.example.invalid`, `192.168.evil.example`, `172.16.attacker.com` in `test_ws_protocol.py` |
| **P2.1** | Minor | **CONFIRMED** | Passed `$Root` via `sys.argv[1]` in `run.ps1` and propagated unexpected child exit codes from `run.ps1 demo` | Isolated space-in-path run (`doctor`, `model`, `test`, `checklist`) |
| **P2.2** | Minor | **CONFIRMED** | Propagated `lcd_fill_rect` return codes through `lcd_draw_banner` & `run_lcd_test` in `diag_main.c`; separated `aborted` and `toneOk` vs `drainOk` in `04_max98357a_test.ino` | `test_firmware_overlay.py` + `04_max98357a_test.ino` compiled (`exit 0`) |
| **P2.3** | Minor | **CONFIRMED** | Guarded `this.camVideoEl.srcObject === stream` before clearing `srcObject = null` in `sim/js/audio_io.js` | Node concurrent slow-`play()` race test in `test_ws_protocol.py` |
| **P2.4** | Minor | **CONFIRMED** | Ported RGB565 vertical separator wipe blending (`alpha 190` cyan & `220` white) into `TeddyyMemeRenderer._blendFbPixel565` before `putImageData` | Node wipe transition test in `test_ws_protocol.py` |
| **P2.5** | Minor | **CONFIRMED** | Reconciled `hardware/bom.md` and `mechanical/measurement_guide.md`: `TY-OV2640-V1.0` uses a 24-pin DVP FPC connector carrying 14 GPIO signals (`GPIO4–13, 15–18`) | Verified consistent across BOM & measurement sheet |
