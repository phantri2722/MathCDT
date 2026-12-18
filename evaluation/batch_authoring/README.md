# Đánh giá planner và sinh bài AI theo lô

Chạy từ thư mục gốc.

```bash
uv run --locked python -m evaluation.batch_authoring.run \
  --output evaluation/batch_authoring/fake_results.json
```

[Ca kiểm tra](cases.json) chứa dữ liệu cho Gemini và STACK giả lập, nhãn trùng và biểu thức kỳ vọng của rubric. [Kết quả](fake_results.json) ghi từng ca, số lượt gọi provider, trạng thái trả về của STACK giả lập, mức đích, mức ước lượng, mức đã neo và thời gian xử lý trong harness. Rubric kiểm dạng toán và đặc trưng biểu thức từ kỳ vọng viết riêng cho từng ca. Số liệu STACK chỉ tính trên ứng viên đã đến checker giả lập. Báo cáo nguồn trùng có cả mẫu cùng cấu trúc nhưng khác biểu thức.

Dò trùng chuẩn hóa khoảng trắng, tên biến và giá trị số. Hai bài cùng dạng nhưng khác số vẫn có thể được giữ. Hệ thống đánh dấu gần trùng khi cùng cấu trúc, có ít nhất bốn số và chỉ đổi nhẹ một số. Cosine chỉ dùng giữa các bài public đã có vector hợp lệ để sắp xếp mốc hoặc lọc ví dụ public gần trùng. Biểu thức lịch sử, bài giao, bài riêng và bản nháp được so trên máy chủ.

Báo cáo `demo_planner` chạy với đồng hồ cố định ngày 18-12-2026, fixture 31 học sinh và catalog hiện có. Nó ghi những tổ hợp còn thiếu mốc cho nhóm A ở mức 1, nhóm E với ba ô mức 3 mỗi học sinh, và cold-start với ba ô chẩn đoán một học sinh. Cold-start dùng thứ tự phương trình cân bằng, tính phân số, phân phối trong phương trình. Khi repo có quan hệ kỹ năng đã duyệt, planner có thể chọn kỹ năng tiếp theo. Fixture hiện dùng phương án thử thách cùng kỹ năng gần nhất cho nhóm E.

Harness chạy tại chỗ với fixture. Thời gian quan sát được và điểm rubric giới hạn trong các mẫu đã định trước. Chất lượng phương án sinh thật, độ chính xác của thang ước lượng trên bài mới và độ trễ với STACK/Gemini thật cần dữ liệu live.

## Hợp đồng bản nháp

Gửi `specs[].rows[].spec` từ planner vào `rows` của request sinh và chuyển kèm `intent` nếu có. `draft_rows` chứa các ô hiện có, gồm ô đang chờ và biểu thức đã sinh nếu có. Server tính giới hạn 100 trên hợp hai danh sách theo `row_id`, rồi dò với các biểu thức của những ô khác. Gửi từng lô nối tiếp để lô sau nhận các biểu thức lô trước vừa hoàn tất.

Ngân sách sinh ở backend là 135 giây mỗi request, tối đa bốn lượt xử lý ứng viên đồng thời và 45 giây mỗi lần gọi Gemini. Proxy cho phép 145 giây và `apiRequest` mặc định 150 giây cho route sinh. Mỗi tab có một request sinh đang chạy.

## Chat refine

Đầu vào `/exercises/ai-refine-batch` lấy spec, segment và biểu thức tối đa 200 ký tự nếu ô đã sinh, một mã `draft_revision` do client tạo, câu lệnh, scope có trường `type` và tối đa sáu lượt trước. Dùng `history_turn` từ phản hồi cho lượt sau để giữ nội dung đã rút gọn, phạm vi và số ô thực sự đã áp ở lượt trước. Biểu thức chỉ dùng trên server để rút đặc trưng cấu trúc cho mô tả ô. Alias ổn định theo phiên đăng nhập staff khi thêm hoặc xóa ô. Tên trong tài khoản hiện chỉ có thể suy ra từ email. Bộ lọc chuyển tên khớp email thành alias và loại các dấu hiệu định danh, transcript hoặc lời giải nhận diện được trong câu lệnh.

Backend trả patch gắn với revision. Mỗi thao tác `regenerate` hoặc `add` có `spec` dùng trực tiếp trong `/exercises/ai-generate-batch`. Khi giáo viên bỏ qua kỹ năng hoặc mức đích của một lệnh thêm, lấy mặc định từ ô có slot nhỏ nhất của học sinh đó. Delta áp trên mức hiện tại và dừng ở 1 hoặc 5. Client gom tối đa năm học sinh một request, cập nhật bản nháp trong bộ nhớ sau khi đối chiếu revision và giữ gói cũ nếu gói thay thế sinh thiếu. Mỗi lượt diễn giải dùng tối đa một call Gemini với timeout 45 giây. Timeout proxy là 60 giây và client là 65 giây.

Dùng lệnh đầu trang để chạy cả ca sinh và ca refine. `refine_fake` dùng [các ca refine](refine_cases.json) để kiểm patch, mức bài đã qua pipeline sinh với STACK giả lập, lựa chọn hợp lệ và việc rút gọn payload. `refine_live` ghi `not_run`. Tỷ lệ fake chỉ đo các phản hồi đã viết sẵn. Schema gửi provider dùng tập từ khóa JSON Schema của Gemini, còn server kiểm lại bằng kiểu strict trước khi mở rộng thao tác. [Tài liệu Gemini](https://ai.google.dev/api/generate-content)
