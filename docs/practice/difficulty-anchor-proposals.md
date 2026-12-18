# Đề xuất bài mốc độ khó (chờ giáo viên duyệt)

Mục đích: để luồng "Giao bài AI" xác nhận được mức khó cho các ô mà planner chọn trong kịch bản demo. Hiện kho chỉ có mốc mức 1 ở `linear-equation-balance` và mức 3 ở `linear-equation-distribution`, `linear-equation-fractions`. Danh sách thiếu mốc lấy từ `evaluation/batch_authoring/fake_results.json` (`demo_planner`).

**Trạng thái: bản nháp do AI soạn, chưa nạp vào seed hay DB.** Biểu thức đã qua kiểm tra cú pháp và giải thật bằng STACK/Maxima (cột "Đáp án STACK"). Mức khó là đề xuất của người soạn và cần giáo viên xác nhận hoặc sửa trước khi dùng làm mốc.

Cách đọc mức: 1 = một bước trực tiếp, số nhỏ. 3 = nhiều bước hoặc phải phối hợp quy tắc (theo thang trong `authoring_ai.py`). Mọi bài mức 2 hiện có trong kho giữ nguyên.

| Kịch bản | Kỹ năng | Dạng | Mức đề xuất | Biểu thức | Đáp án STACK |
| --- | --- | --- | ---: | --- | --- |
| A, cold-start | `linear-equation-distribution` | equation | 1 | `3*(x+1)=9` | x = 2 |
| A, cold-start | `linear-equation-distribution` | equation | 1 | `2*(x-1)=6` | x = 4 |
| A | `linear-equation-both-sides` | equation | 1 | `2*x=x+5` | x = 5 |
| A | `linear-equation-both-sides` | equation | 1 | `3*x=x+8` | x = 4 |
| A | `linear-equation-solution-cases` | equation | 1 | `x+1=x+3` | vô nghiệm |
| A | `linear-equation-solution-cases` | equation | 1 | `x+5=x+2` | vô nghiệm |
| A | `prime-factorization` | prime_factor | 1 | `12` | 2^2 * 3 |
| A | `prime-factorization` | prime_factor | 1 | `30` | 2 * 3 * 5 |
| cold-start | `fraction-arithmetic` | evaluate | 1 | `2/7 + 3/7` | 5/7 |
| cold-start | `fraction-arithmetic` | evaluate | 1 | `5/9 - 2/9` | 1/3 |
| E | `polynomial-antiderivative` | integral | 3 | `6*x^5-4*x^3+3*x^2-7` | x^6-x^4+x^3-7x + c |
| E | `polynomial-antiderivative` | integral | 3 | `2*x^3-x^2/3+5*x-4` | x^4/2 - x^3/9 + 5x^2/2 - 4x + c |
| E | `product-rule-derivative` | derivative | 3 | `(x^2+3*x)*cos(x)` | (2x+3)cos x - (x^2+3x) sin x |
| E | `product-rule-derivative` | derivative | 3 | `x^2*ln(x)` | 2x ln x + x |
| E | `set-intersection` | set | 3 | `intersection(union({1,2,3},{4,5}),{2,4,6,8})` | {2,4} |
| E | `set-intersection` | set | 3 | `intersection(setdifference({1,2,3,4,5,6},{1,3}),union({4,6},{7,8}))` | {4,6} |
| E | `vector-dot-product` | vector | 3 | `[2, -1, 3] . [4, 5, -2]` | -3 |
| E | `vector-dot-product` | vector | 3 | `[1, 2, 3] . [4, -5, 6]` | 12 |

18 bài cho 9 kỹ năng (10 tổ hợp kỹ năng/mức, vì `linear-equation-distribution` dùng chung cho nhóm A và cold-start).

## Điểm giáo viên cần quyết định

1. **Mức có đúng không?** Ranh giới mức 1 và mức 2 ở `linear-equation-distribution` mỏng: `3*(x+1)=9` (mức 1 đề xuất) gần với bài mức 2 sẵn có `2*(x+3)=10`. Nếu giáo viên coi hai bài như nhau thì bỏ bài mức 1 này và chấp nhận "chưa có mốc" cho tổ hợp đó.
2. **Bài vô nghiệm** (`linear-equation-solution-cases`): STACK trả `no_real_solution`. Bài mốc loại này chỉ giao được khi planner cho phép trường hợp vô nghiệm có chủ đích (`allow_no_solution`).
3. **Giới hạn kiểm tra:** phép giao tập hợp chỉ nhận tối đa 2 đối số (`intersection(a, b)`), nên bài mức 3 dùng `union`/`setdifference` lồng thay vì giao ba tập.
4. **Mức 3 của đạo hàm tích:** `x^2*ln(x)` dùng `ln`, Maxima in ra `log`; chỉ ảnh hưởng cách hiển thị đáp án.

## Khi được duyệt, nạp vào kho thế nào

Mỗi bài cần đủ ba chỗ, rồi chạy lại seed:

1. `server/seeds/dev_exercises.sql`: thêm dòng `(exercise_key, equation_text, problem_kind, assume_pos, statement, reviewed_at)`, key ví dụ `anchor-<skill>-<n>`.
2. `server/seeds/adaptation_catalog.json`: thêm mục `primary_skill_key`, `difficulty_rank` (1 hoặc 3, thang catalog cho phép 1–3), `review_reference`.
3. `uv run --locked python -m server.seed_adaptation_catalog --apply` (xem trước không có `--apply`), sau đó `server.backfill_exercise_embeddings` để bài mới có vector.

Cần chạy lại các test phụ thuộc kho bài (`practice/tests/test_exercise_bank.py`, `recommendations/tests/*`, `tests/integration/test_adaptation_evidence.py`, `tests/integration/test_learner_digest.py`) vì thêm bài có thể đổi số đếm hoặc kết quả gợi ý. Chưa chạy bước này.
