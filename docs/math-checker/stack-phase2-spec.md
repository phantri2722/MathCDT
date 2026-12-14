# Đặc tả kỹ thuật mở rộng STACK Đợt 2 & Hoàn thiện Đợt 1 (`feat/stack-checker`)

Tài liệu này bổ sung cho [stack-phase1-spec.md](stack-phase1-spec.md), mô tả các mở rộng thuộc **Hướng 1 (Đợt 2)** và **Hướng 3 (Hoàn thiện Đợt 1)**.

---

## 1. Hoàn thiện Đợt 1 (Hướng 3)

### 1.1. Giao diện Sửa & Xóa bài tập cho giáo viên (`web/src/`)
- **`web/src/shared/learning/` (`types.ts`, `adapter.ts`, `provider.tsx`):**
  - Thêm `authorId` (`author_id`) vào `Exercise` / `ExerciseResponse`.
  - Bổ sung `updateExercise` (`PATCH /api/v1/exercises/{id}`) và `deleteExercise` (`DELETE /api/v1/exercises/{id}`).
- **`web/src/features/exercises/exercise-catalog.tsx`:**
  - Hiển thị nút **Sửa** và **Xóa** trên từng thẻ bài tập khi `user.role === "admin"` hoặc `user.role === "teacher" && item.authorId === user.accountId`.
  - Modal **Chỉnh sửa bài tập** giữ `exercise_key` chỉ đọc, cho phép sửa `equation_text`, `problem_kind`, `assume_pos`, `statement` (backend trả `409 Conflict` nếu bài đã có lượt làm của học sinh).
  - Modal **Xóa bài tập** thực hiện soft-retire (`retired_at`), giữ nguyên lịch sử các bài đã làm.

### 1.2. Hỗ trợ căn thức rút gọn (`sqrt`) trong `evaluate`
- Mở lại `sqrt` trong `_KEYWORDS_BY_KIND["evaluate"]` (vẫn cấm biến bên trong `sqrt(...)`).
- Khi đề `evaluate` chứa `sqrt(...)`, Node 1 chuyển từ `EqualComAss` sang vị từ `_RADICAL_EVAL_FORM` để tránh âm tính giả do Maxima tự đổi `sqrt(8)` → `2^(3/2)`:
  - Mọi `sqrt(n)` phải có `n` nguyên $\ge 2$ không chứa nhân tử chính phương (`ifactors(n)` có mọi số mũ bằng `1`).
  - Mẫu số không chứa `sqrt`, phân số nguyên tối giản (`gcd = 1`).
  - Mỗi tích chứa tối đa 1 thừa số `sqrt(...)`; tổng đã thu gọn các căn thức đồng dạng (`ratsimp`).

---

## 2. Mở rộng Đợt 2 (Hướng 1)

### 2.1. Tổ hợp, giai thừa & xác suất cơ bản (`evaluate`)
- **Hàm `binomial(n, k)` và bí danh `C(n, k)`:**
  - Chỉ nhận đúng 2 đối số (`"two_arg"` frame, kiểm soát dấu `,` theo độ sâu ngoặc).
  - `C(...)` chỉ được coi là hàm tổ hợp khi theo sau bởi `(` trong `evaluate` (nếu đứng riêng lẻ vẫn là tên biến bình thường).
  - Tự động quy đổi `\bC\s*\(` → `binomial(` trước khi gửi sang STACK.
- **Giai thừa hậu tố `!`:**
  - Chỉ cho phép trong `evaluate` khi đứng ngay sau số nguyên không âm $\le 20$ (`MAX_FACTORIAL_N = 20`).
  - Cả `validate_stack_equation` và `_check_learner_cost` đều từ chối `21!`, `x!`, `(5!)!`, và cấm `!` ở mọi `problem_kind` khác.
- Nếu bước cuối của học sinh vẫn còn `binomial(...)`, `C(...)`, hoặc `!`, `check_stack_step` ép `terminal = False`.

### 2.2. Phương trình mũ & logarit (`equation`)
- **Từ khóa mới trong `equation`:** `e` (hằng số Euler `%e`), `ln(...)`, `lg(...)` ($\log_{10}$), `logbase(x, b)` (2 đối số).
  - Cấm `log(...)` để tránh nhầm lẫn ký hiệu Việt Nam ($\log_{10}$) với Maxima ($\ln$), kèm thông báo hướng dẫn dùng `ln`, `lg`, hoặc `logbase`.
- **Số mũ chứa biến có kiểm soát chi phí:**
  - Khi cơ số là hằng số (số hoặc `e`), cho phép số mũ là số nguyên `0..10`, một biến đơn (`2^x`, `e^x`), hoặc biểu thức trong ngoặc `(...)` không chứa `^` lồng bên trong (`"exp_group"` frame — chặn tháp mũ `2^(2^x)`).
  - Khi cơ số chứa biến, giữ nguyên luật số mũ nguyên `0..10` (chặn `x^x`).
- **Preview giáo viên (`_solve_statements`):**
  - Helper `_rewrite_log_for_solve` quy đổi `lg(a)` → `log(a)/log(10)` và `logbase(a, b)` → `log(a)/log(b)` trước khi gọi `radcan(solve(...))`, cho kết quả rút gọn chuẩn (`2^x=8 → [x = 3]`, `3^(2*x-1)=27 → [x = 2]`, `ln(x)=2 → [x = %e^2]`, `lg(x)=2 → [x = 100]`, `logbase(x,2)=3 → [x = 8]`).

---

## 3. Dữ liệu mẫu & Kiểm thử

- Bổ sung 11 bài mẫu Category 11 vào [dev_exercises.sql](file:///Users/qu4ll12/Projects/MATHCDT/server/seeds/dev_exercises.sql) (nâng tổng số bài seed lên **66 bài**).
- Cập nhật [maxima.ts](file:///Users/qu4ll12/Projects/MATHCDT/web/src/shared/math/maxima.ts) (hiển thị `e`, `\ln`, `\lg`; bỏ khoảng trắng trước `(` cho `binomial`, `C`, `ln`, `lg`, `logbase`) và [system_prompt.txt](file:///Users/qu4ll12/Projects/MATHCDT/server/src/modules/tutoring/prompts/system_prompt.txt).
