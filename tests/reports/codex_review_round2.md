# Codex CLI Review Report — Round 2 (Architecture, Upstream Parity & Bug Hunt)

- **Reviewer:** Codex CLI (`codex.cmd exec --sandbox read-only --effort xhigh`)
- **Session ID:** `01a2caf3-121b-75c0-9937-c0625afc0e5d` (`exit 0`)
- **Scope:** Full-repo read-only audit against pinned `78/xiaozhi-esp32 @ e954b6b32bab1eb660df8a96919494d849d1dcba`, ESP-IDF v6.0.1 APIs, WebSocket/BinaryProtocol/RealAI concurrency & security, and PC simulator parity/race safety.

---

## 1. Verbatim Codex CLI Round 2 Report

> ```markdown
> # Round 2 · Engineering review chỉ đọc
>
> **P0 chặn cả ba bản build Xiaozhi.** Đối chiếu trực tiếp với upstream `78/xiaozhi-esp32 @ e954b6b3` xác nhận hai lỗi tương thích. Kiểm tra trong bộ nhớ cũng tái hiện ba lỗi độc lập ở simulator: trùng phiên, phát sinh lượt mới sau abort và webcam còn track mở sau khi release. Không có file nào bị sửa.
>
> ## P0 · Critical
>
> - **Cả ba profile overlay không build được với upstream đã pin.** [khanhchos_s3_cam_board.cc:305](/D:/Khanh_beo/firmware/xiaozhi-overlay/main/boards/khanhchos-s3-cam-n16r8/khanhchos_s3_cam_board.cc:305) gọi `ResetWifiConfiguration()` trong hai callback dùng chung, nhưng `WifiBoard` tại SHA này cung cấp `EnterWifiConfigMode()`. Sau khi sửa lỗi compile đó, [kconfig_cmake_entries.json:41](/D:/Khanh_beo/firmware/xiaozhi-overlay/patches/kconfig_cmake_entries.json:41) vẫn chọn hai font symbol cũ, trong khi `lcd_display.cc` lấy địa chỉ của chúng và dependency `xiaozhi-fonts` 2.x cung cấp Noto Sans và Material Symbols. **Sửa tối thiểu** dùng API Wi‑Fi tại SHA đã pin, chọn bộ font và emoji giống board ST7789 tương ứng của upstream, rồi compile và link cả ba profile.
>
> ## P1 · Important
>
> 1. **Firmware mới flash không tự kết nối demo WebSocket.** Cả ba profile trong [config.json:17](/D:/Khanh_beo/firmware/xiaozhi-overlay/main/boards/khanhchos-s3-cam-n16r8/config.json:17) đặt `CONFIG_OTA_URL=""`. Trên NVS trống, sau khi kết nối Wi‑Fi, upstream báo URL thiếu, lặp kiểm tra phiên bản rồi chọn MQTT mặc định vì chưa nhận cấu hình giao thức. **Sửa tối thiểu** cấu hình endpoint provisioning trả về thông tin WebSocket mà upstream cần. Nếu muốn bỏ OTA, thêm đường khởi tạo WebSocket trực tiếp và bỏ qua bước kiểm tra phiên bản khi OTA tắt.
> 2. **`cam-lab` có thể chụp JPEG nhưng không gửi được ảnh để phân tích.** [khanhchos_s3_cam_board.cc:343](/D:/Khanh_beo/firmware/xiaozhi-overlay/main/boards/khanhchos-s3-cam-n16r8/khanhchos_s3_cam_board.cc:343) chọn `PIXFORMAT_JPEG`. [config.json:39](/D:/Khanh_beo/firmware/xiaozhi-overlay/main/boards/khanhchos-s3-cam-n16r8/config.json:39) thiếu `CONFIG_XIAOZHI_CAMERA_ALLOW_JPEG_INPUT=y`, nên `Explain()` nhận ảnh JPEG nhưng rơi vào đường encode không hỗ trợ đầu vào này. Ngoài ra, constructor bật camera ngay khi boot profile lab, dù Kconfig help mô tả khởi tạo theo yêu cầu. **Sửa tối thiểu** bật JPEG passthrough cho `cam-lab` và dời khởi tạo camera sang lần capture đầu tiên.
> 3. **ESP-IDF diagnostic bật camera sẽ thiếu dependency trên checkout sạch.** [main/CMakeLists.txt:10](/D:/Khanh_beo/firmware/esp-idf-diag/main/CMakeLists.txt:10) thêm `esp32-camera` vào `REQUIRES` theo `CONFIG_KHANHCHOS_DIAG_ENABLE_CAMERA`. ESP-IDF giải dependency trước khi nạp Kconfig, và project không khai báo managed component `espressif/esp32-camera`. **Sửa tối thiểu** khai báo dependency qua `idf_component.yml` hoặc profile CMake, rồi dùng Kconfig để gate phần code khởi tạo camera.
> 4. **LCD diagnostic có thể ghi đè buffer trước khi SPI DMA truyền xong.** [diag_main.c:192](/D:/Khanh_beo/firmware/esp-idf-diag/main/diag_main.c:192) gửi `line_buf` trên stack qua API bất đồng bộ rồi trả về ngay sau dòng cuối. **Sửa tối thiểu** dùng buffer DMA có vòng đời rõ ràng và đợi `on_color_trans_done` trước khi ghi lại hoặc giải phóng.
> 5. **Build script có thể báo thành công với sai profile hoặc khi ESP-IDF build thất bại.** [build_firmware.py:456](/D:/Khanh_beo/firmware/build_firmware.py:456) tách `-B` nhưng dùng chung `sdkconfig` mặc định của project. Ngoài ra, [điều kiện exit:570](/D:/Khanh_beo/firmware/build_firmware.py:570) bỏ qua trạng thái ESP-IDF. **Sửa tối thiểu** đặt `-DSDKCONFIG` riêng cho từng profile, kiểm tra config hiệu lực và trả mã lỗi khi full build thiếu toolchain hoặc build thất bại.
> 6. **Hai reconnect chồng nhau để lại hai phiên sống cùng `Device-Id`.** [demo_server.py:578](/D:/Khanh_beo/services/demo_server.py:578) xóa phiên A rồi `await` shutdown trước khi cập nhật chủ sở hữu. **Sửa tối thiểu** công bố phiên thay thế trước điểm `await` và kiểm tra quyền sở hữu trước khi gửi `hello`.
> 7. **Abort không hủy lượt sample voice đang chờ gửi.** [app.js:690](/D:/Khanh_beo/sim/js/app.js:690) dừng playback, nhưng timer 160 ms ở [app.js:747](/D:/Khanh_beo/sim/js/app.js:747) vẫn gửi `listen.detect`. **Sửa tối thiểu** hủy timer khi abort, disconnect hoặc gửi yêu cầu thay thế, và ràng buộc callback vào WebSocket đã tạo nó.
> 8. **Mic và webcam có thể bật lại sau Release hoặc rò track khi có hai yêu cầu quyền.** [audio_io.js:275](/D:/Khanh_beo/sim/js/audio_io.js:275) và [audio_io.js:348](/D:/Khanh_beo/sim/js/audio_io.js:348) chỉ chặn yêu cầu lặp khi trạng thái đã là `active`. **Sửa tối thiểu** dùng một yêu cầu đang chờ cho mỗi thiết bị, vô hiệu hóa yêu cầu đó khi tắt và gọi `stop()` trên mọi stream trả về sau khi bị hủy.
> 9. **Chế độ Real AI dùng LLM thật nhưng lượt thoại vẫn dùng STT và TTS mẫu.** [demo_server.py:1099](/D:/Khanh_beo/services/demo_server.py:1099) & [demo_server.py:1242](/D:/Khanh_beo/services/demo_server.py:1242) có thể phát transcript `Xin chào` dù người dùng nói câu khác, và [demo_server.py:420](/D:/Khanh_beo/services/demo_server.py:420) vẫn gửi audio mẫu dưới luồng TTS. **Sửa tối thiểu** công bố nguồn của từng phần STT, LLM và TTS; khi chưa nối backend audio, trả trạng thái mô phỏng hoặc chỉ trả văn bản cho lượt real.
> 10. **Chính sách endpoint local của Real AI không áp dụng sau redirect.** [ai_adapter.py:211](/D:/Khanh_beo/services/ai_adapter.py:211) dùng redirect handler mặc định. **Sửa tối thiểu** chặn redirect khác origin cho inference và kiểm tra lại scheme, host trước mỗi redirect được phép.
>
> ## P2 · Minor
>
> - **`ping()` tranh quyền đọc với `recv()` và có thể nhận nhầm Pong.** ([ws_protocol.py:402](/D:/Khanh_beo/services/ws_protocol.py:402))
> - **RFC 6455 và BinaryProtocol còn thiếu kiểm tra ở đầu nhận.** ([ws_protocol.py:294](/D:/Khanh_beo/services/ws_protocol.py:294), [ws_protocol.py:687](/D:/Khanh_beo/services/ws_protocol.py:687), [demo_server.py:1101](/D:/Khanh_beo/services/demo_server.py:1101))
> - **Diagnostic tone có thể bị cắt đuôi và vẫn báo hoàn thành (`pdMS_TO_TICKS` truyền vào millisecond + chưa drain TX).** ([diag_main.c:446](/D:/Khanh_beo/firmware/esp-idf-diag/main/diag_main.c:446), [04_max98357a_test.ino:83](/D:/Khanh_beo/firmware/arduino_diag/04_max98357a_test/04_max98357a_test.ino:83))
> - **No-amp làm mic clip sớm hơn diagnostic (`>> 14` vs `>> 16`).** ([khanhchos_s3_cam_board.cc:209](/D:/Khanh_beo/firmware/xiaozhi-overlay/main/boards/khanhchos-s3-cam-n16r8/khanhchos_s3_cam_board.cc:209))
> - **PNG nguồn đúng kích thước, nhưng frame hiển thị lệch pixel (`teddyy_meme.js` drawImage vs clamped fixed-point sampler; `teddyy_face.js` RGB888 vs RGB565 blending).** ([teddyy_meme.js:239](/D:/Khanh_beo/sim/js/teddyy_meme.js:239), [teddyy_face.js:238](/D:/Khanh_beo/sim/js/teddyy_face.js:238))
> - **`--check-only` vẫn ghi file.** ([build_firmware.py:226](/D:/Khanh_beo/firmware/build_firmware.py:226), [build_firmware.py:556](/D:/Khanh_beo/firmware/build_firmware.py:556))
> ```

---

## 2. Independent Antigravity Verification & Triage Matrix

Every Codex Round 2 finding was verified directly against pinned upstream `78/xiaozhi-esp32 @ e954b6b3`, ESP-IDF v6.0.1 headers, and local execution before patching:

| ID | Severity | Audit Verdict | Action Implemented | Verification Scope |
| :--- | :--- | :--- | :--- | :--- |
| P0 | Critical | **CONFIRMED** (`EnterWifiConfigMode` + `xiaozhi-fonts` 2.x symbols verified in upstream `wifi_board.h` & `main/CMakeLists.txt:916-919`) | Switched `khanhchos_s3_cam_board.cc` to `EnterWifiConfigMode()`; updated `kconfig_cmake_entries.json` to `font_noto_sans_basic_16_4`, `font_material_symbols_16_4`, `noto-color-emoji_64` | Static/overlay check (`test_firmware_overlay.py`); full IDF compile still requires ESP-IDF >= 6.0.1 on host |
| P1.1 | Important | **CONFIRMED** (`CONFIG_OTA_URL=""` keeps offline build clean, but local WS needs provisioning endpoint) | Added local `POST/GET /api/ota` endpoint in `services/demo_server.py`; documented `http://<PC_LAN_IP>:8765/api/ota` provisioning in board `README.md` | HTTP test in `test_ws_protocol.py` |
| P1.2 | Important | **CONFIRMED** | Added `CONFIG_XIAOZHI_CAMERA_ALLOW_JPEG_INPUT=y` to `cam-lab` in `config.json`; moved `InitializeCamera()` out of constructor into lazy `GetCamera()` with idempotency guard | `test_firmware_overlay.py` + `apply_overlay.py --check` |
| P1.3 | Important | **CONFIRMED** | Added `firmware/esp-idf-diag/main/idf_component.yml` declaring `espressif/esp32-camera`; removed Kconfig-dependent `REQUIRES` branch from `main/CMakeLists.txt` | `test_firmware_overlay.py` |
| P1.4 | Important | **CONFIRMED** | Replaced stack `line_buf` with DMA-capable `s_lcd_line_buf` (`heap_caps_malloc`) + `lcd_on_color_trans_done` semaphore wait in `diag_main.c` | Code inspection & `test_firmware_overlay.py` |
| P1.5 | Important | **CONFIRMED** | Passed isolated `-DSDKCONFIG=<profile>` per IDF target in `build_firmware.py`, verified `CONFIG_KHANHCHOS_DIAG_ENABLE_AMP` post-build, added `--arduino-only` (`-ArduinoOnly`), and fail full builds when IDF is missing/failing | `test_firmware_overlay.py`, `.\run.ps1 build -CheckOnly`, `.\run.ps1 build -ArduinoOnly` |
| P1.6 | Important | **CONFIRMED** | Updated `KhanhChosDemoServer._register_device_session` to publish `device_sessions[device_id]` atomically before awaiting shutdown & re-verify ownership before `hello` ack | `test_concurrent_duplicate_device_id_single_owner` (`test_ws_protocol.py`) |
| P1.7 | Important | **CONFIRMED** | Tracked & cleared `appState.sampleTimerId` in `clearPendingSampleTimer()` across `sendAbort`, disconnect, new queries, PTT, and vision; bound callback to `expectedWs` | `sim/js/app.js` syntax + Playwright E2E |
| P1.8 | Important | **CONFIRMED** | Added monotonic request sequence counters `_micReqSeq`/`_camReqSeq` in `AudioIOManager`; stopped tracks of late-resolving/cancelled streams immediately | Node async race unit test in `test_ws_protocol.py` |
| P1.9 | Important | **CONFIRMED** | Denied raw audio STT without transcript/hint in `mode="real"` (`REAL_STT_UNAVAILABLE` instead of fake `"Xin chào"`); suppressed fake `tts_reply_*.wav` under real mode unless Piper/SAPI succeeds (`tts_source="text_only_unavailable"`, `audio_url=None`, `text_only=True`) and labeled `stt_source`/`llm_source`/`tts_source` | `test_ota_endpoint_binary_json_dispatch_and_real_ai_honesty` |
| P1.10 | Important | **CONFIRMED** | Added `_SafeInferenceRedirectHandler` enforcing http/https, local/LAN policy, and blocking cross-origin redirects before `Authorization` can leak | Redirect block test in `test_ws_protocol.py` |
| P2.1 | Minor | **CONFIRMED** | Enforced single-reader `_read_lock` on `WebSocketConnection` and payload-matched `_pong_waiters` | `test_rfc6455_canonical_lengths_pong_match_and_101_headers` |
| P2.2 | Minor | **CONFIRMED** | Enforced minimal 126/127 frame lengths, HTTP `101` `Upgrade` + `Connection` header validation, and `BINARY_TYPE_OPUS`/`BINARY_TYPE_JSON`/unsupported dispatch in `demo_server.py` | `test_ws_protocol.py` |
| P2.3 | Minor | **CONFIRMED** | Passed direct milliseconds to `i2s_channel_read`/`write`, checked errors/short writes, and added silence drain + delay in `diag_main.c`, `03_inmp441_test.ino`, and `04_max98357a_test.ino` | `03` & `04` recompiled cleanly with `arduino-cli`; `diag_main.c` checked in `test_firmware_overlay.py` |
| P2.4 | Minor | **CONFIRMED** | Aligned `NoSpeakerRxOnlyCodec::Read` shift to `>> 16` matching `diag_main.c` and `03_inmp441_test.ino` | `test_firmware_overlay.py` |
| P2.5 | Minor | **CONFIRMED** | Ported fixed-point clamped nearest-neighbor sampler to `TeddyyMemeRenderer` and exact RGB565 quantization/blending to `TeddyyFaceRenderer` | Node pixel parity assertions in `test_ws_protocol.py` |
| P2.6 | Minor | **CONFIRMED** | Made `build_firmware.py --check-only` completely read-only by default (no temp stubs unless `--run-gpp`, no manifest write unless `--write-manifest`) | `test_firmware_overlay.py` (`mtime` & byte equality verified) |
