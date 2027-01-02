---
task_id: KC-HANDOFF-03
goal: KC-HANDOFF-04: Sửa R3-01..R3-05 từ review độc lập vòng 3 trên Draft PR #7
scope: Chỉ tools/handoff.py, tests/test_handoff.py, docs/HANDOFF.md, HANDOFF.md trên work/esp32-handoff
base_branch: esp32-s3-n16r8
work_branch: work/esp32-handoff
status: READY
session_id: none
updated_utc: 2027-01-02T06:40:59Z
last_update_kind: release
pr: #7
tested_code_sha: d74534239b824202fcef7eb23bc7bb9749676f55
tested_code_fingerprint: tree256:8a329095cc44e60b
test_status: PASS
unblock_condition: none
---

## Đã xong
- Truy vết: KC-HANDOFF-01 DONE (366181a5), KC-HANDOFF-02 (a88c77a3), KC-HANDOFF-03 (53c1bf87); task_id giữ nguyên KC-HANDOFF-03 do CLI khóa đổi task_id.
- R3-01: khóa tập --files và blob SHA dự kiến trước git add; từ chối file lạ và đổi blob cùng file trong index.
- R3-02: ghi expected_tree=write-tree, xác minh parent/tree/HANDOFF.md sau commit; dừng LOCAL_ONLY nếu HEAD đổi và không rollback sau commit.
- R3-03: rollback chỉ unstage khi HEAD chưa đổi và blob index khớp đúng blob do lượt chạy vừa stage; bảo toàn bản stage/đĩa của người dùng.
- R3-04/R3-05: status --no-fetch trả UNFETCHED_REMOTE_COMMIT khi chưa có object remote; sync validate checkpoint kể cả khi SHA trùng.
- Bổ sung test_u..test_y và cập nhật docs/HANDOFF.md.

## Còn dở
- Chờ ChatGPT review chốt KC-HANDOFF-04 trên Draft PR #7; chưa merge.

## File liên quan
- tools/handoff.py, tests/test_handoff.py, docs/HANDOFF.md, HANDOFF.md

## Kiểm thử
- Lệnh: `python3 -B test_pr7_handoff_round3.py -v (3x); python3 -B -m unittest tests.test_handoff -v; race loop 5x; python3 -B tests/run_all.py --skip-browser; git diff --check`
- Kết quả: round3 6/6x3 PASS; R2 8/8 PASS; test_handoff 25/25 PASS (83.581s); race loop 5x(10+6) PASS; run_all 49/49 PASS (12.305s); diff --check exit 0

## Lỗi còn lại
- Không có lỗi test. Giới hạn: cửa sổ vi mô POSIX giữa kiểm tra cuối và git commit; CAS phụ thuộc remote hỗ trợ lease; mất mạng sau nhận push trả SYNC_UNKNOWN. File test_pr7_handoff_review.py không có rời trên VM này nên 8 ca R2 chạy trực tiếp qua tests.test_handoff (test_l..test_s).

## Bước tiếp theo
- ChatGPT review chốt diff KC-HANDOFF-04 trên Draft PR #7 (giữ nguyên Draft, chưa merge, chưa triển khai WS-CONTRACT).

## Tiêu chí hoàn thành
- R3-01..R3-05 pass test độc lập và tích hợp, validate HEAD đạt code_test_match=MATCH, remote SHA và clone sạch khớp.
