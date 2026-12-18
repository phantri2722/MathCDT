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

Dùng lệnh đầu trang để chạy cả ca sinh và ca refine ở chế độ giả lập (`--mode fake`, mặc định). `refine_fake` dùng [các ca refine](refine_cases.json) để kiểm patch, mức bài đã qua pipeline sinh với STACK giả lập, lựa chọn hợp lệ và việc rút gọn payload. Ở chế độ giả lập, `refine_live` ghi `not_run`. Tỷ lệ fake chỉ đo các phản hồi đã viết sẵn. Schema gửi provider dùng tập từ khóa JSON Schema của Gemini, còn server kiểm lại bằng kiểu strict trước khi mở rộng thao tác. [Tài liệu Gemini](https://ai.google.dev/api/generate-content)

## Đánh giá live với proxy OpenAI-compatible và STACK thật

Chạy chế độ `--mode live` để đo sinh bài và chat refine qua `OpenAICompatAuthoringProvider` thật (một luồng đơn, `max_concurrent_calls=1`) cùng **STACK thật** theo `STACK_API_URL` trong `.env`, trên cùng catalog/fixture học sinh ngoại tuyến của harness. Kết quả lưu tại [live_results.json](live_results.json).

```bash
uv run --locked python -m evaluation.batch_authoring.run \
  --mode live \
  --max-seconds 840 \
  --output evaluation/batch_authoring/live_results.json
```

Chế độ live tự lọc các ca thật: 17/24 ca sinh có kỳ vọng `ready` trong [cases.json](cases.json) (bỏ 7 ca tiêm lỗi/trùng cố ý của fixture giả lập) và 3/4 ca trong [refine_cases.json](refine_cases.json) (bỏ ca tiêm alias giả `reject-invented-alias`).

Kết quả chạy thật ngày 18-12-2026 trên proxy cục bộ (`http://127.0.0.1:1338`, `model=auto`, `max_concurrent_calls=1`) và STACK cục bộ (`http://127.0.0.1:3080/grade`, tổng thời gian 219,22 s, không chạm giới hạn thời gian):

| Hạng mục | Số ca chạy | Đạt (`ready`/pass) | Lỗi `malformed` | STACK `ok` | Độ trễ TB | Ghi chú |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Sinh bài live (`cases.json`, `expect=ready`) | 17/17 | 16/17 (94,12%) | 0 (0 retry nội bộ) | 18/18 | 7.426,82 ms | 19 lượt gọi provider; 1 ca lỗi `factorization` (`duplicate_public`) |
| Chat refine live (`refine_cases.json`) | 3/3 | 3/3 (100%) | 0 (0 retry nội bộ) | 11/11 | 30.978,05 ms | 14 lượt gọi provider; `patch_correct` 3/3; `difficulty_mode` đúng 3/3 (`set`/`set`/`shift`) |

Chi tiết độ chính xác độ khó trên 16 ô `ready` của phần sinh live:

- `difficulty_rank == target_difficulty`: **16/16** (100%, pipeline từ chối mọi ứng viên lệch mức).
- `estimated_difficulty == target_difficulty`: **12/16** (75,0%).
- Ô có mốc (`has_difficulty_anchor=true`): **11/16**; khớp `anchored_difficulty == target_difficulty` **11/11** (100%); khớp `anchored_difficulty == estimated_difficulty` **7/11** (4 ca lệch ước lượng được mốc cứu: `vector-dot` est 1 / anchor 2, `unanchored-distribution` est 2 / anchor 1, `advanced-unanchored-integral` est 4 / anchor 3, `advanced-unanchored-vector` est 2 / anchor 3).
- Ô chưa có mốc (`has_difficulty_anchor=false`): **5/16**; `estimated_difficulty == target_difficulty` **5/5** (100%).
- Ca lỗi duy nhất: `factorization` (`polynomial-factorization`, `factor`, mức 2) thất bại sau 2 lượt gọi provider với mã `duplicate_public` (biểu thức trùng hoặc gần trùng bài công khai).
- Chi tiết 3 ca refine live: `absolute-level-1` (13,24 s, `regenerate`/`set`/1, 1/1 ô `ready`), `replace-advanced-group` (67,40 s, `remove` + `add`×3/`set`/3, 6/6 ô `ready` sau 9 lượt gọi sinh), `follow-up-relative` (12,29 s, `regenerate`/`shift`/-1, 1/1 ô `ready`); cả 3/3 giữ `outbound_reduced=true` và `history_present=true`.

Lưu ý quan trọng:

- **Đo proxy g4f, không phải Gemini:** Các số liệu trên phản ánh proxy OpenAI-compatible cục bộ (g4f, `http://127.0.0.1:1338`, `model=auto`, một luồng đơn) — **không** đo `GeminiExerciseAuthoringProvider` thật. Chất lượng JSON, tỷ lệ trùng đề, độ ổn định và độ trễ trên Gemini thực tế cần một lượt đo riêng bằng `GEMINI_API_KEY`.
- **Phạm vi fixture:** Chế độ live dùng catalog và hồ sơ học sinh ngoại tuyến trong harness (`fixture_catalog`, `FixtureLearners`), chưa gọi Postgres hay `/assignments/batch`.

## Đo hiệu năng 100 ô với STACK thật

Chạy [perf_100.py](perf_100.py) để đo đường sinh/kiểm chứng 100 ô qua `BatchAuthoringService.generate` với provider giả lập 0 ms (trả đề hợp lệ có sẵn trải đều 10 mẫu kỹ năng) và **STACK thật** theo `STACK_API_URL` trong `.env`. Kết quả lưu tại [perf_100_results.json](perf_100_results.json).

```bash
uv run --locked python -m evaluation.batch_authoring.perf_100 \
  --output evaluation/batch_authoring/perf_100_results.json
```

Hợp đồng `GenerateBatchRequest` giới hạn tối đa 5 học sinh/request và 3 ô/học sinh (tối đa 15 ô/request, 100 ô/bản nháp), nên 100 ô (34 học sinh: 33×3 + 1×1) được tách thành 7 request tối đa (`6×15 + 1×10`). Trong server hiện có ba chốt đồng thời dùng chung theo tiến trình: `_AUTHORING_SLOTS = BoundedSemaphore(4)` ở `batch_authoring.py` (dùng chung cho mọi request `generate`), `_STACK_CHECKS = ThreadPoolExecutor(max_workers=4)` ở `batch_publish.py` (dùng chung cho publish, không gọi trong bài đo này), và `STACK_MAX_CONCURRENCY = 10` ở `stack_v1.py`.

Kết quả đo thực tế ngày 18-12-2026 trên STACK cục bộ (`http://127.0.0.1:3080/grade`, probe ban đầu 938,81 ms, 100/100 ô `ready`, 0 lỗi, 100 lượt gọi STACK/chế độ):

| Chế độ (7 request = 100 ô) | Tổng thời gian | Thông lượng | Request p50 / p95 (max) | Ô E2E p50 / p95 (max) | Thực thi ô / STACK p50 / p95 | Đỉnh STACK song song | Lỗi |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `sequential` (1 req, kèm `draft_rows`) | 23,59 s | 4,24 ô/s | 3.387 / 3.837 ms (3.858) | 1.934 / 3.366 ms (3.858) | 920 / 1.041 ms | 4 | 0 |
| `concurrent_2` (2 req song song) | 21,76 s | 4,59 ô/s | 6.662 / 6.802 ms (6.807) | 4.712 / 6.458 ms (6.806) | 935 / 1.062 ms | 4 | 0 |
| `concurrent_3` (3 req song song) | 22,07 s | 4,53 ô/s | 8.098 / 17.202 ms (20.121) | 5.263 / 10.397 ms (20.120) | 941 / 1.033 ms | 4 | 0 |

Nhận xét và lưu ý:

- **Nút thắt tranh chấp 4 slot dùng chung:** Dù `STACK_MAX_CONCURRENCY = 10`, đỉnh gọi STACK song song luôn dừng ở 4 do `_AUTHORING_SLOTS`. Thời gian xử lý thực tế của mỗi ô gần như không đổi (~920–941 ms p50, trong đó overhead Python cục bộ < 1 ms), còn độ trễ từng request và từng ô E2E tăng mạnh khi chạy 2–3 request đồng thời do chờ hàng đợi slot (đến 20,12 s ở một lô trong `concurrent_3` vì `BoundedSemaphore` không bảo đảm FIFO công bằng giữa các luồng). Tổng thời gian 100 ô ở chế độ song song giảm nhẹ (~8%) chỉ vì các request chồng nhau lấp chỗ trống ở lượt cuối 15 mod 4 của mỗi lô.
- **Phạm vi chưa đo trong kịch bản này:** Không gọi LLM thật (Gemini hay proxy 1338), không có tỷ lệ retry do đề sai/trùng, không truy vấn Postgres thật (dùng `OfflineLearners` + `fixture_catalog`), và không gọi `/assignments/batch` publish. Với LLM thật (mỗi lượt giữ chung slot `_AUTHORING_SLOTS` cả khi chờ model lẫn STACK), nhiều giáo viên sinh đồng thời sẽ dễ chạm ngân sách `REQUEST_BUDGET_SECONDS = 135 s`. Ngoài ra, bước kiểm STACK lại khi publish 100 ô dùng riêng pool 4 luồng `_STACK_CHECKS` nên sẽ chịu trần thông lượng tương tự (~21–24 s cho một lần publish 100 ô trên STACK cục bộ này, chưa tính tranh chấp nếu nhiều lần publish chạy cùng lúc).

