---
task_id: KC-HANDOFF-03
goal: Sửa R2-01..R2-08 từ review vòng 2 trên Draft PR #7
scope: Chỉ tools/handoff.py, tests/test_handoff.py, docs/HANDOFF.md, HANDOFF.md trên work/esp32-handoff
base_branch: esp32-s3-n16r8
work_branch: work/esp32-handoff
status: ACTIVE
session_id: sess-2108e5179faf
updated_utc: 2027-01-02T06:32:11Z
last_update_kind: claim
pr: #7
tested_code_sha: 11c2b17b5cb253dfffe92143ff4f3b0276c231e1
tested_code_fingerprint: tree256:6f3f43c75495d8dc
test_status: PASS
unblock_condition: none
---

## Đã xong
- Truy vết lịch sử: KC-HANDOFF-01 DONE (366181a5cd83c333eb7a3d91e1fa3e26cff7310a), KC-HANDOFF-02 (a88c77a3944916293f21bacc1fd2483f880e0a0f).
- R2-01: dùng symbolic-ref HEAD đầy đủ (refs/heads/), chống tag trùng tên nhánh trên cả 6 lệnh ghi.
- R2-02/R2-03: thêm _stage_handoff_and_commit kiểm tra lại branch/HEAD/index/worktree/HANDOFF.md sau mạng và trước commit; rollback chỉ khôi phục khi byte khớp bản vừa ghi.
- R2-04: push bằng SHA bất biến đã xác minh (<sha>:refs/heads/<branch>) kèm is_ancestor và CAS lease.
- R2-05: thêm _fetch_and_verify_checkpoint đối chiếu cả FETCH_HEAD SHA và nội dung HANDOFF.md sau push, sync và status.
- R2-06/R2-07/R2-08: khóa base_branch khớp checkpoint DONE gốc (chặn work/*), chuẩn hóa task_id (cấm khoảng trắng) và chuẩn hóa PR theo repo slug.
- Tích hợp test_l..test_s và bổ sung test_t; cập nhật docs/HANDOFF.md.

## Còn dở
- Chờ ChatGPT review vòng 3 cho KC-HANDOFF-03 trên Draft PR #7; chưa merge.

## File liên quan
- tools/handoff.py, tests/test_handoff.py, docs/HANDOFF.md, HANDOFF.md

## Kiểm thử
- Lệnh: `python3 -B -m unittest tests.test_handoff -v; python3 -B test_pr7_handoff_review.py -v; python3 -B tests/run_all.py --skip-browser; git diff --check`
- Kết quả: test_handoff 20/20 PASS (48.405s); review độc lập 8/8 PASS (7.204s); race loop 5x8/8 PASS; run_all 49/49 PASS (10.986s); diff --check exit 0

## Lỗi còn lại
- Không có lỗi test. Giới hạn: cửa sổ vi mô POSIX giữa kiểm tra cuối và git commit; CAS phụ thuộc remote hỗ trợ lease; mất mạng sau nhận push trả SYNC_UNKNOWN.

## Bước tiếp theo
- ChatGPT review vòng 3 diff KC-HANDOFF-03 trên Draft PR #7 (giữ nguyên Draft, không tự merge).

## Tiêu chí hoàn thành
- R2-01..R2-08 pass cả bộ test tích hợp lẫn test độc lập, validation HEAD hợp lệ (code_test_match MATCH), đẩy lên work/esp32-handoff.
