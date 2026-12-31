# AUDIO-01 · Kiểm thử giọng nói tiếng Việt

Mục tiêu là kiểm tra riêng hai khả năng của KhanhChos. Người nghe có thể nhận ra lời nói trong Studio không? Robot có thể nghe và trả lời đúng câu vừa nói không?

## Hiện trạng tại `fa05e257`

| Thành phần | Bằng chứng | Ý nghĩa |
| --- | --- | --- |
| Mẫu “Đi ngủ” | [Bộ tạo âm](../services/audio_fixtures.py#L71-L126) tạo [hai đoạn âm theo cao độ và thời lượng](../services/audio_fixtures.py#L193-L201). | Dùng để thử nhịp chuyển động miệng. Chưa thể đánh giá độ rõ của giọng tiếng Việt. |
| Nút phát mẫu | [Studio gửi tên mẫu](../sim/js/app.js#L759-L783). [Máy chủ chọn câu theo tên mẫu](../services/demo_server.py#L1385-L1424). | Giao diện hiện đúng “Đi ngủ” chưa chứng minh máy chủ nhận dạng được tiếng nói. |
| Hội thoại qua WebSocket | [Bài test vòng hội thoại](../tests/test_ws_protocol.py#L105-L120) gửi sẵn chữ “Xin chào”. [Bài test chỉ gửi âm thanh](../tests/test_ws_protocol.py#L525-L531) mong đợi `REAL_STT_UNAVAILABLE` ở chế độ `real`. | Bài test kiểm tra giao thức và cách báo thiếu bộ nhận dạng. |
| Âm thanh trả về | [Máy chủ trả WAV qua HTTP khi tổng hợp giọng thật](../services/demo_server.py#L437-L440). | Cần kiểm tra riêng đường truyền Opus tới thiết bị. |

## Các phép thử đề xuất

| Phép thử | Cách kiểm tra | Dấu hiệu đạt |
| --- | --- | --- |
| Nghe mẫu trong Studio | Phát xen kẽ “Đi ngủ”, “Thức dậy” và “Xin chào”. Ẩn tên mẫu, phụ đề và biểu cảm trước khi nghe. | Người nghe ghi lại đúng từng câu. Ghi riêng các từ nghe nhầm và hiện tượng rè hoặc mất đầu câu. |
| Nhận dạng từ âm thanh | Gửi hai câu khác nhau từ micro ở chế độ `real`, bỏ cả `text` và `sample_hint`. Thử thêm một lượt im lặng. | Bản chép lời khớp từng câu. Khi im lặng, hệ thống không tự điền câu mặc định. |
| Phát câu trả lời | So sánh nội dung câu trả lời với WAV trên PC và âm thanh giải mã từ các gói Opus thực tế. | Nghe được đúng nội dung trên từng đường phát. Ghi riêng đường chưa có dữ liệu. |
| Kiểm tra trên bo | Khi được phép thử phần cứng, nói hai câu qua INMP441 và nghe phản hồi trên loa của robot. | Ghi lại câu nói, bản chép lời, câu trả lời nghe được và thời gian từ lúc nói xong đến khi có tiếng. |

## Cách ghi nhận

Các phép thử trên đang chờ xác minh. Trong mỗi báo cáo, ghi SHA đã thử, môi trường, đầu vào, kết quả quan sát và phần chưa kiểm tra. Tách kết quả trên PC khỏi kết quả đo trên bo. Chỉ chia sẻ log đã loại bỏ dữ liệu riêng tư.
