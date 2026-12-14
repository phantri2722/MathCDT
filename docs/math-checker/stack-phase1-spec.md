# Đặc tả kỹ thuật mở rộng STACK Đợt 1 (`feat/stack-checker`)

## 1. Tổng quan & Phạm vi Đợt 1

Bản mở rộng này nâng cấp engine `stack_v1` để hỗ trợ thêm 4 dạng bài tập mới bên cạnh giải phương trình/bất phương trình truyền thống, đồng thời giữ nguyên mô hình kiểm tra từng bước tương đương (`input: equiv` + `EquivFirst`).

### Năm loại bài (`problem_kind`) và cờ `assume_pos`

| `problem_kind` | Phạm vi áp dụng | Cờ `assume_pos` |
| :--- | :--- | :--- |
| `equation` *(mặc định)* | Phương trình, bất phương trình, hệ phương trình (kể cả tìm $u_1, d, q$ trong cấp số cộng/nhân; hệ thức Pytago) | Có thể bật `true` cho bài toán ẩn dương ($c > 0$) |
| `evaluate` | Tính giá trị biểu thức số (phân số, lũy thừa), công thức hình học (`S = pi*5^2`), số hạng/tổng cấp số (`u_n = 2 + (10 - 1)*3`), ƯCLN/BCNN (`gcd(24, 36)`, `lcm(12, 18)`) | Không hỗ trợ (`false`) |
| `expand` | Khai triển và rút gọn đa thức (`(x + 1)^2 → x^2 + 2*x + 1`) | Không hỗ trợ (`false`) |
| `factor` | Phân tích đa thức 1 biến thành nhân tử (`x^2 - 4 → (x - 2)*(x + 2)`) | Không hỗ trợ (`false`) |
| `prime_factor` | Phân tích số nguyên dương ($\ge 2$) thành tích các thừa số nguyên tố (`360 → 2^3*3^2*5` hoặc `2*2*2*3*3*5`) | Không hỗ trợ (`false`) |

> **Lưu ý về trường `statement`:** Cột `statement` (`text`, nullable) chỉ dùng để hiển thị đề bài bằng lời cho học sinh. **Ngữ cảnh văn bản hiện chưa được STACK phân tích hay chấm trực tiếp** — mọi phép kiểm tra vẫn xuất phát từ `equation_text` (`original_equation`).

---

## 2. Kiến trúc kiểm tra STACK (`server/src/modules/mathematics/stack_v1.py`)

### 2.1. Cấu hình PRT theo từng `problem_kind`

Tất cả các dạng đều đi qua **Node 0 (`EquivFirst`)** với `questionsimplify: '0'`, `autosimplify: '0'` để giữ nguyên cấu trúc bước làm của học sinh, sau đó rẽ sang **Node 1** kiểm tra điều kiện kết thúc (`is_terminal`):

| `problem_kind` | Node 0 (`EquivFirst` `testoptions`) | Node 1 (`answertest` kiểm tra bước cuối) | Preview giáo viên (`solve_stack_equation`) |
| :--- | :--- | :--- | :--- |
| `equation` | `assume_real` (hoặc `assume_pos` nếu `assume_pos=true`) | `AlgEquiv(mcdt_ok, true)` với `_SOLVED_FORM` | `fourier_elim` / `solve` theo danh sách biến trích từ đề |
| `evaluate` | `assume_real` | `EqualComAss(last(ans1), ev(expand(first(ta)), simp))` | `ev(expand(first(ta)), simp)` |
| `expand` | `assume_real` | `Expanded(last(ans1), ev(expand(first(ta)), simp))` | `ev(expand(first(ta)), simp)` |
| `factor` | `assume_real` | `FacForm(last(ans1), ev(factor(first(ta)), simp))` với `testoptions: mcdt_v` | `ev(factor(first(ta)), simp)` |
| `prime_factor` | `assume_real` | `AlgEquiv(mcdt_ok, true)` với `_PRIME_FACTOR_FORM` (`primep`) | `ev(ifactors(first(ta)), simp)` format thành `2^3 * 3^2 * 5` |

- **Tiền tố nội bộ `mcdt_*`:** Toàn bộ biến và hàm nội bộ trong `feedbackvariables` và `questionvariables` đều dùng tiền tố `mcdt_*` (`mcdt_vs`, `mcdt_lo`, `mcdt_p`, `mcdt_q`, `mcdt_rc`, `mcdt_e`, `mcdt_leaf`, `mcdt_sa`, `mcdt_L`, `mcdt_ok`, `mcdt_tgt`, `mcdt_v`, `mcdt_pf`, `mcdt_sol`) để không trùng với tên biến học sinh (ví dụ biến `L`).
- **Quy tắc `prime_factor`:** `_PRIME_FACTOR_FORM` kiểm tra từng thừa số của `last(ans1)` phải là số nguyên tố (`primep`) hoặc lũy thừa `p^k` với `p` nguyên tố và `k >= 2`. Chấp nhận cả dạng viết rời (`2*2*2*3*3*5`) lẫn dạng lũy thừa (`2^3*3^2*5`), nhưng từ chối `5^1`, `6*60`, hoặc `360`. Học sinh không được viết `360 = ...` ở đầu dòng.
- **Quy tắc `gcd`/`lcm` trong `evaluate`:** Nếu dòng cuối của học sinh vẫn còn lời gọi `gcd(...)` hoặc `lcm(...)` chưa tính thành số, `check_stack_step` ép `terminal = False` (tránh trường hợp Maxima tự rút gọn Lisp `gcd(24,36)` thành `12` làm lặp lại đề bài bị tính nhầm là hoàn thành).

### 2.2. Allowlist, Bảo mật & Chuẩn hóa đầu vào

- **Tên biến hợp lệ:** Chữ cái đơn `[A-Za-z]` (cấm `e` và `i` vì trùng hằng số Euler và đơn vị ảo `%i` trong STACK) hoặc biến có chỉ số ngắn khớp `^[A-Za-z]_[A-Za-z0-9]{1,3}$` (hỗ trợ `u_n`, `u_1`, `S_5`). Ở bước làm học sinh (`_validate_line`), chỉ cho phép các biến đã xuất hiện trong đề bài gốc.
- **Hàm & hằng số theo `kind`:**
  - `equation`: `sqrt`, `abs`, `pi`, `and`, `or`.
  - `evaluate`: `abs`, `pi`, `gcd`, `lcm` (**cấm `sqrt`** ở Đợt 1 vì Maxima chuyển `sqrt(8)` thành `2^(3/2)` và không trục căn thức `1/sqrt(2)`, gây âm tính giả ở `EqualComAss`). Dấu `,` chỉ được phép bên trong cặp ngoặc của `gcd(...)`/`lcm(...)` (từ 2 đến 4 đối số).
  - `expand`, `factor`: `abs`, `pi` (`factor` yêu cầu đúng 1 biến duy nhất).
  - `prime_factor`: không cho biến, hàm, hằng số hay dấu quan hệ; đề bài phải là số nguyên $\ge 2$; giới hạn số mũ tăng từ `10` lên `20` (`MAX_LEARNER_PRIME_POWER = 20`).
- **Số thập phân (`_rewrite_decimals`):** Input `equiv` của STACK từ chối số thực dấu phẩy động (`forbidfloat` mặc định). Hệ thống tự động quy đổi số thập phân hữu hạn sang phân số chính xác bằng `fractions.Fraction` (ví dụ `0.4` → `(2/5)`) trước khi gửi sang STACK.
- **Chuẩn hóa đầu vào từ MathLive (`_normalize_student_line` & `web/src/shared/math/maxima.ts`):**
  - Bỏ khoảng trắng giữa tên hàm (`gcd`, `lcm`, `sqrt`, `abs`) và dấu `(` (ví dụ `gcd (24,12)` → `gcd(24,12)`).
  - Tự chèn `*` giữa số và chữ cái đứng sau (ví dụ `3d=9` → `3*d=9`, tránh Maxima hiểu `3d` là ký hiệu số thực khoa học).
  - Chỉ chuyển `and`/`or` sang `nounand`/`nounor` trong `questionvariables` (`ta:[...]`), giữ nguyên `and`/`or` ở `answers["ans1"]`.

---

## 3. Database, API, Tutoring & Frontend

- **Database ([006_add_exercise_problem_kind.sql](file:///Users/qu4ll12/Projects/MATHCDT/server/migrations/006_add_exercise_problem_kind.sql)):**
  - Thêm `problem_kind` (`not null default 'equation'`), `assume_pos` (`not null default false`, check constraint chỉ bật khi `problem_kind = 'equation'`), và `statement` (`text`, check constraint không rỗng nếu khác `null`) vào `exercises` và snapshot vào `practice_attempts`.
- **Practice API ([api.py](file:///Users/qu4ll12/Projects/MATHCDT/server/src/modules/practice/api.py) & [openapi.yaml](file:///Users/qu4ll12/Projects/MATHCDT/openapi.yaml)):**
  - Bổ sung `problem_kind`, `assume_pos`, `statement` trên `CreateExerciseRequest`, `UpdateExerciseRequest`, `ExerciseResponse`, `AttemptResponse`, `AttemptSummaryResponse` và `problem_kind`, `assume_pos` trên `PreviewExerciseRequest`.
- **Tutoring ([context.py](file:///Users/qu4ll12/Projects/MATHCDT/server/src/modules/tutoring/context.py), [policy.py](file:///Users/qu4ll12/Projects/MATHCDT/server/src/modules/tutoring/policy.py), [system_prompt.txt](file:///Users/qu4ll12/Projects/MATHCDT/server/src/modules/tutoring/prompts/system_prompt.txt)):**
  - Truyền `problem_kind`, `assume_pos`, `statement` vào `TutoringContext` và `provider_context["work"]`; `validate_candidate` kiểm chứng `worked_sequences` bằng đúng `kind` và `assume_pos` của bài làm.
- **Frontend (`web/src/`) & Seeds ([dev_exercises.sql](file:///Users/qu4ll12/Projects/MATHCDT/server/seeds/dev_exercises.sql)):**
  - Cập nhật types/adapter/provider (`web/src/shared/learning/*`), modal tạo bài tập ([exercise-catalog.tsx](file:///Users/qu4ll12/Projects/MATHCDT/web/src/features/exercises/exercise-catalog.tsx)), và giao diện luyện tập ([practice-workspace.tsx](file:///Users/qu4ll12/Projects/MATHCDT/web/src/features/practice/practice-workspace.tsx)) kèm 10 bài tập mẫu phủ đủ 5 dạng.

---

## 4. Giới hạn đã biết & Lộ trình tiếp theo

1. **Giới hạn hiện tại của Đợt 1:**
   - Ngữ cảnh văn bản (`statement`) chỉ để hiển thị; bước lập mô hình từ lời văn sang biểu thức chưa được chấm.
   - Chưa hỗ trợ căn thức (`sqrt`) trong `evaluate`.
   - Giao diện giáo viên mới có Tạo + Xem trước (chưa nối UI Sửa/Xóa dù backend đã có `PATCH`/`DELETE /exercises/{id}`).
2. **Đợt 2 (giữ engine `EquivFirst`):**
   - Tổ hợp & xác suất (`binomial(n,k)` / map `C(n,k)`, giai thừa `!` giới hạn cận trên chống DoS).
   - Phương trình mũ & logarit (`ln`, `lg`, `logbase`, mở biến trên số mũ có kiểm soát chi phí).
   - *Không* đưa phương trình lượng giác vào `EquivFirst` vì STACK đánh dấu sai nghiệm tổng quát (`sin(x)=1/2 → x=pi/6` bị chấm đúng, còn họ nghiệm `+ 2*k*pi` bị chấm sai).
3. **Đợt 3 (bổ sung chế độ `input: algebraic` chấm đáp án cuối):**
   - Đạo hàm (`Diff`), Nguyên hàm (`Int`), Vectơ và Tập hợp (`AlgEquiv`).
