---
task_id: KC-HANDOFF-02
goal: Sửa H-01..H-05 cho công cụ và quy trình bàn giao trên Draft PR #7
scope: Chỉ tools/handoff.py, tests/test_handoff.py, docs/HANDOFF.md, AGENTS.md, HANDOFF.md trên work/esp32-handoff
base_branch: esp32-s3-n16r8
work_branch: work/esp32-handoff
status: READY
session_id: none
updated_utc: 2026-12-31T21:39:25Z
last_update_kind: release
pr: #7
tested_code_sha: 82326e008c536b22ff22912369182e56f76ce917
tested_code_fingerprint: tree256:744ece139343c5ca
test_status: PASS
unblock_condition: none
---

## Đã xong
- Kế thừa lịch sử KC-HANDOFF-01 đã DONE tại 366181a5cd83c333eb7a3d91e1fa3e26cff7310a.
- H-01: init kiểm tra detached HEAD, 4 nhánh dài hạn và khớp nhánh checkout trước khi chạm file/index/ref.
- H-02: init từ chối index có file stage (kể cả stage một phần/HANDOFF.md), xác nhận chỉ commit HANDOFF.md.
- H-03: release chặn cây làm việc bẩn (trừ file gitignore); bảo vệ HANDOFF.md cục bộ ở claim/save/release/takeover/init.
- H-04: sync từ chối nhánh remote đã xóa (REMOTE_BRANCH_MISSING); push dùng chung kiểm tra is_ancestor và CAS lease.
- H-05: giữ ALREADY_EXISTS mặc định (kể cả --overwrite); thêm init --from-done --expected-source-sha tạo READY sạch.
- Cập nhật docs/HANDOFF.md, mục Session Handoff Protocol của AGENTS.md và bổ sung 5 test hồi quy test_g..test_k.

## Còn dở
- Chờ ChatGPT review bản sửa KC-HANDOFF-02 trên Draft PR #7; chưa merge.

## File liên quan
- tools/handoff.py, tests/test_handoff.py, docs/HANDOFF.md, AGENTS.md, HANDOFF.md

## Kiểm thử
- Lệnh: `python3 -B -m unittest tests.test_handoff -v; python3 -B tests/run_all.py --skip-browser; git diff --check`
- Kết quả: test_handoff 11/11 PASS (48 subTest, 31.815s, exit 0); test_c+test_j lặp 3x PASS; run_all 49/49 PASS (11.023s, exit 0); diff --check exit 0

## Lỗi còn lại
- Không có lỗi test. Giới hạn còn lại: CAS phụ thuộc remote hỗ trợ lease; mất mạng ngay sau khi server nhận commit trả SYNC_UNKNOWN.

## Bước tiếp theo
- ChatGPT review diff KC-HANDOFF-02 trên Draft PR #7 (không tự merge, giữ nguyên Draft).

## Tiêu chí hoàn thành
- H-01..H-05 có test hồi quy pass, validation tại HEAD hợp lệ với code_test_match MATCH, đẩy lên work/esp32-handoff chờ ChatGPT review.
