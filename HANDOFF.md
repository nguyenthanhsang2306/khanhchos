---
task_id: KC-HANDOFF-01
goal: Thiết lập và kiểm chứng bàn giao phiên Git cho nhánh ESP32-S3
scope: Chỉ tools/handoff.py, docs/HANDOFF.md, AGENTS.md, HANDOFF.md, tests/test_handoff.py trên work/esp32-handoff
base_branch: esp32-s3-n16r8
work_branch: work/esp32-handoff
status: ACTIVE
session_id: sess-4f11b50446ea
updated_utc: 2026-12-31T21:10:05Z
last_update_kind: claim
pr: #7
tested_code_sha: 809fcb851e1fd4a3e8df77446492d96b01915fae
tested_code_fingerprint: tree256:49c831b35756cf97
test_status: PASS
unblock_condition: none
---

## Đã xong
- Triển khai tools/handoff.py (stdlib + Git, mặc định chỉ đọc, khóa phiên và đối chiếu ls-remote).
- Cập nhật AGENTS.md ngoài vùng skill tự sinh, thêm docs/HANDOFF.md và tests/test_handoff.py (6/6 nhóm a-f).

## Còn dở
- Chờ phiên B độc lập kiểm chứng từ clone sạch và ghi checkpoint DONE.
- Chờ người dùng duyệt Draft PR về esp32-s3-n16r8.

## File liên quan
- AGENTS.md, HANDOFF.md, docs/HANDOFF.md, tools/handoff.py, tests/test_handoff.py

## Kiểm thử
- Lệnh: `python3 -m unittest tests.test_handoff -v; python3 tests/run_all.py --skip-browser; git diff --check`
- Kết quả: test_handoff 6/6 PASS (exit 0); run_all --skip-browser 49/49 PASS (exit 0); diff --check exit 0

## Lỗi còn lại
- Không có. REAL_SECOND_SESSION đang PENDING.

## Bước tiếp theo
- Từ main, fetch origin/work/esp32-handoff, xác minh SHA qua git ls-remote và đọc AGENTS.md + HANDOFF.md.
- Claim bằng mã phiên mới, chạy python3 -m unittest tests.test_handoff -v và git diff --check.
- Ghi kết quả thật vào HANDOFF.md rồi push một checkpoint DONE lên work/esp32-handoff (không sửa firmware, không merge).

## Tiêu chí hoàn thành
- Phiên B sạch chạy pass test_handoff, đối chiếu SHA và đẩy checkpoint DONE hợp lệ lên work/esp32-handoff.
