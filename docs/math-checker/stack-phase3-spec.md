# Đặc tả kỹ thuật mở rộng STACK Đợt 3 — Chấm đáp án cuối (`input: algebraic`)

Tài liệu này bổ sung cho [stack-phase1-spec.md](stack-phase1-spec.md) và [stack-phase2-spec.md](stack-phase2-spec.md), mô tả **Hướng 2 (Đợt 3)**: mở rộng `stack_v1` sang chế độ **`input: algebraic`** để chấm đáp án cuối cho các dạng toán giải tích, vectơ và tập hợp.

---

## 1. Phạm vi `ALGEBRAIC_KINDS`

Bốn `problem_kind` mới dùng `input: algebraic` (không dùng `EquivFirst` từng bước):

| `problem_kind` | Mô tả | `questionvariables` (`ta`) | Bộ chấm Node 0 | Preview (`solve_stack_equation`) |
| :--- | :--- | :--- | :--- | :--- |
| `derivative` | Tính đạo hàm 1 biến | `mcdt_v:first(listofvars(expr)); ta:ev(diff(expr,mcdt_v),simp);` | `Diff` (`testoptions: mcdt_v`) | Trả biểu thức đạo hàm `ta` |
| `integral` | Tìm nguyên hàm 1 biến (bắt buộc `+ c`) | `mcdt_v:first(listofvars(expr)); ta:ev(integrate(expr,mcdt_v),simp)+c;` | `Int` (`testoptions: mcdt_v`) | Trả biểu thức nguyên hàm `ta` (`+ c`) |
| `vector` | Phép toán vectơ (`+`, `-`, tích vô hướng `.`) | `ta:ev(expr,simp);` | `EqualComAss` | Trả vectơ hoặc vô hướng `ta` |
| `set` | Phép toán tập hợp (`union`, `intersection`, `setdifference`) | `ta:ev(expr,simp);` | `Sets` | Trả tập hợp kết quả `ta` |

- `assume_pos` không áp dụng cho 4 dạng này (`false`).
- Chỉ dòng cuối của học sinh được gửi sang STACK; các dòng trước chỉ được kiểm tra cú pháp. Mỗi bước nộp được chấm độc lập với đáp án cuối, nên bước trung gian không phải đáp án sẽ là `invalid`.
- Khi Node 0 trả về đúng, PRT đi qua Node 1 (`AlgEquiv('true', 'true')`) để trả `chain-valid` + `final-answer` (`StackCheck("valid", terminal=True)`). Nếu sai, trả `StackCheck("invalid", terminal=False)`.

---

## 2. Allowlist & Giao diện

- **`derivative` / `integral`:** Cho phép `sin`, `cos`, `tan`, `exp`, `ln`, `sqrt` (được phép chứa biến), `abs`, `pi`, `e`; yêu cầu đúng 1 biến. Riêng `integral` cho phép học sinh nhập hằng số `c` hoặc `C`.
- **`vector`:** Cho phép `[...]` (1–6 phần tử, phân cách bằng `,`) và dấu `.` (tích vô hướng).
- **`set`:** Cho phép `{...}` (0–20 phần tử) và các hàm 2 đối số `union`, `intersection`, `setdifference`.
- **Database ([009_add_algebraic_problem_kinds.sql](../../server/migrations/009_add_algebraic_problem_kinds.sql)):** Mở rộng check constraint `exercises_problem_kind_allowed` và `practice_attempts_problem_kind_allowed` lên 9 giá trị.
- **Frontend (`web/src/`):** Thêm nhãn/gợi ý tiếng Việt, badge **`Chấm đáp án cuối`** trong [practice-workspace.tsx](../../web/src/features/practice/practice-workspace.tsx), hỗ trợ hiển thị `{ }`, `\cdot`, `\sin`, `\cos`, `\tan`, `\exp`, `\cup`, `\cap`, `\setminus` trong [maxima.ts](../../web/src/shared/math/maxima.ts), và 8 bài mẫu Category 12 trong [dev_exercises.sql](../../server/seeds/dev_exercises.sql) (tổng **74 bài**).
