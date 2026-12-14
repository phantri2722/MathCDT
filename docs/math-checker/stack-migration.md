# Tổng kết nâng cấp `feat/stack-checker` (STACK CAS + MathLive/KaTeX + Phân quyền tạo đề)

> **Trạng thái hiện tại trên `main`.** Tài liệu này mô tả đợt chuyển sang STACK ban đầu. Engine `stack_v1` hiện hỗ trợ **9 `problem_kind`**: 5 dạng chấm chuỗi tương đương (`equation` [+ cờ `assume_pos`], `evaluate`, `expand`, `factor`, `prime_factor`) và 4 dạng chấm đáp án cuối (`derivative`, `integral`, `vector`, `set`). Chi tiết ở [Đợt 1](stack-phase1-spec.md), [Đợt 2](stack-phase2-spec.md) và [Đợt 3](stack-phase3-spec.md). Allowlist ở mục 3.2 bên dưới là bản gốc và nay được áp theo từng `problem_kind`. Schema đầy đủ gồm các migration `001`–`009` (xem mục 3.1). Hai giới hạn hiện tại: trường `statement` chỉ để hiển thị (STACK không phân tích hay chấm văn bản), và phương trình lượng giác không được đưa vào `EquivFirst` vì STACK chấm sai nghiệm tổng quát.

## 1. Mục tiêu & Tóm tắt thay đổi

Bản cập nhật này đưa toàn bộ bài toán kiểm tra từng bước của **MathCDT** sang **1 engine duy nhất là STACK CAS (`stack_v1`)**, loại bỏ engine bậc nhất cục bộ (`v1_checker`), đồng thời bổ sung phân quyền tài khoản, chức năng tạo/xem trước đề bài cho giáo viên và thống nhất giao diện nhập/hiển thị toán bằng **MathLive + KaTeX** trên nền `origin/main` (giữ nguyên API versioning `/api/v1` và `pyproject.toml`).

### Phạm vi dạng toán hỗ trợ mới
Ngoài phương trình bậc nhất một ẩn, hệ thống hiện hỗ trợ:
- Phương trình bậc hai (kể cả nghiệm vô tỉ, ví dụ `x^2 - 2 = 0`)
- Phương trình chứa ẩn ở mẫu (ví dụ `1/(x - 1) = 2`)
- Phương trình chứa trị tuyệt đối (`abs(x - 3) = 5`)
- Bất phương trình bậc 1, bậc 2 (`x^2 - 4 <= 0`)
- Hệ 2 phương trình bậc nhất (`x + y = 5 and x - y = 1`)

---

## 2. Kiến trúc tổng quan

```text
Browser (Next.js — MathLive + KaTeX)
   │  POST /api/v1/attempts/{id}/steps
   │  POST /api/v1/attempts/{id}/steps/{step_id}/retry-check
   │  POST /api/v1/exercises  &  POST /api/v1/exercises/preview
   ▼
Next.js BFF Proxy (web/src/app/api/[...path]/route.ts)
   ▼
FastAPI Backend (server/src/app/main.py — /api/v1)
   ├── PostgreSQL (:5432) — lưu accounts, exercises, practice_attempts,
   │                        practice_steps, practice_checks (is_terminal),
   │                        tutoring_exchanges
   └── STACK REST (:3080/grade) ──▶ Goemaxima sandbox (:8080, read_only, cap_drop: ALL)
        ├── Node 0: EquivFirst (assume_real) — kiểm tra chuỗi tương đương từng bước
        └── Node 1: _SOLVED_FORM (rc/leaf)   — xác định bước cuối là đáp án hoàn thành
```

---

## 3. Chi tiết thay đổi theo từng phần

### 3.1. Hạ tầng & Database
- **`compose.yaml`**: thêm 2 service `maxima` (`mathinstitut/goemaxima:2026062900-latest`, `read_only: true`, `cap_drop: [ALL]`, `GOEMAXIMA_QUEUE_LEN=32`) và `stack` (`stackmaths/stackapi:2026062900-latest`, bind `127.0.0.1:3080`) dưới `profiles: ["stack"]`.
- **`.env.example` & `server/src/app/dev.py`**: bổ sung biến môi trường tùy chọn `STACK_API_URL` và `STACK_MAX_CONCURRENCY` (mặc định `10`).
- **Migrations mới**:
  - `server/migrations/004_add_roles_and_authorship.sql`: thêm cột `accounts.role` (`student` | `teacher` | `admin`), `exercises.author_id`, và `ON DELETE CASCADE` cho các bảng liên quan.
  - `server/migrations/005_add_check_is_terminal.sql`: thêm `practice_checks.is_terminal boolean not null default false` để lưu kết quả đáp án cuối từ STACK.
  - Các migration bổ sung sau đó (thứ tự áp dụng `001` → `009`; số `002` dùng cho 2 file là `002_add_account_credentials.sql` và `002_create_tutoring_exchanges.sql`, áp dụng theo thứ tự này):
    - `006_add_adaptation_metadata.sql` (nhánh `feat/adaptive-engine`): `exercises.difficulty_rank` và các bảng `skills`, `exercise_skills`, `error_patterns`, `error_observations`.
    - `007_add_check_evidence_order.sql` (nhánh `feat/adaptive-engine`): `practice_checks.recorded_state_version`.
    - `008_add_exercise_problem_kind.sql`: `problem_kind`, `assume_pos`, `statement` trên `exercises` và `practice_attempts` ([Đợt 1](stack-phase1-spec.md)).
    - `009_add_algebraic_problem_kinds.sql`: mở rộng check constraint `problem_kind` lên 9 giá trị ([Đợt 3](stack-phase3-spec.md)).
- **Seed (`server/seeds/dev_exercises.sql`)**: chuẩn hóa toàn bộ 40 bài bậc nhất sang cú pháp STACK (dấu `*` tường minh, ví dụ `2*(x+3)=10`) + bổ sung 5 bài mẫu nâng cao (tổng **45 bài** ở đợt này, toàn bộ đều vượt qua allowlist). Sau Đợt 1–3 file seed có **74 bài** phủ đủ 9 `problem_kind`.

### 3.2. Backend (`server/src/modules/`)
- **`mathematics/`**:
  - Thêm `stack_v1.py`: adapter đồng bộ (`httpx.Client`, `threading.Semaphore(STACK_MAX_CONCURRENCY)`, timeout `8s`), gồm:
    - `validate_stack_equation`: allowlist tokenizer (chỉ cho `x`, `y`, `sqrt`, `abs`, `and`, `or`, số mũ nguyên `0–10`, chặn `!`, `%i`, `inf`, hàm/biến lạ, nhân ngầm).
    - `check_stack_step`: giới hạn chi phí biểu thức học sinh (tối đa 50 bước, lồng mũ ≤ 2 tầng), chấm chuỗi bằng `EquivFirst` + vị từ `_SOLVED_FORM`.
    - `solve_stack_equation`: giải thử bằng `fourier_elim` / `solve` phục vụ xem trước đề của giáo viên.
  - Xóa `v1_checker.py`, `terminal.py` và các test cũ của `v1`.
- **`practice/`**:
  - Chuyển toàn bộ validation đề bài, `submit_step`, `retry_check` sang `stack_v1`. Khi STACK lỗi/timeout, bước giải vẫn được lưu và gắn `outcome = "check_failed"` (không trả 500).
  - `evaluate_path()` xác định hoàn thành (`completed = true`) khi toàn chuỗi liên tiếp `valid` và bước cuối có `is_terminal = true`.
  - Bổ sung phân quyền tác giả đề (`POST /api/v1/exercises`, `PATCH/DELETE /api/v1/exercises/{id}`, khóa sửa khi đã có bài làm `409 Conflict`), xem bài làm học sinh theo `owner_id` (cho `teacher`/`admin`), và 2 endpoint mới:
    - `POST /api/v1/exercises/preview` (`teacher`/`admin`): xem trước đề + nghiệm Maxima.
    - `POST /api/v1/attempts/{attempt_id}/steps/{step_id}/retry-check`: kiểm tra lại bước `check_failed`.
- **`accounts/`**: bổ sung router quản lý tài khoản theo role (`/api/v1/accounts`) và trả thêm trường `role` trong `GET /api/v1/auth/me`.
- **`tutoring/`**: cập nhật `model.py`, `policy.py`, `prompts/system_prompt.txt` sang kiểm chứng `worked_sequences` bằng `validate_stack_equation` + `check_stack_step`.
- **`openapi.yaml`**: đã tái sinh đầy đủ bằng `server/export_openapi.py`.

### 3.3. Frontend (`web/`)
- **Thay `math-symbol` bằng MathLive + KaTeX**:
  - Xóa `web/src/features/math-symbol/`, `web/playwright.math-symbol.config.ts`, `web/tests/math-symbol/`.
  - Thêm `mathlive`, `katex`, `@types/katex` cùng 2 module gọn: `web/src/shared/math/maxima.ts` (`maximaToTex`, `mathliveToMaxima`) và `web/src/shared/math/math-step-input.tsx` (`MathStepInput` + `MaximaMath`).
- **Trang luyện tập (`practice-workspace.tsx`)**:
  - Toàn bộ đề bài và các bước hiển thị bằng KaTeX, nhập bước bằng MathLive (+ bàn phím toán cảm ứng, fallback textarea).
  - Nút **"Thử kiểm tra lại"** cho bước `check_failed` gọi `retry-check`.
  - Hiển thị rõ trạng thái hoàn thành: badge **`Đã hoàn thành`** trên tiêu đề, nhãn **`Đáp án cuối`** trên bước kết thúc, và đưa banner hoàn thành lên ngay dưới danh sách bước.
- **Danh sách & Tạo bài tập (`exercise-catalog.tsx`)**:
  - Hiển thị đề bằng KaTeX; thêm modal **"Tạo bài tập"** + **"Xem trước"** (hiển thị KaTeX & nghiệm Maxima) cho tài khoản `teacher`/`admin`.
- **BFF Proxy (`web/src/app/api/[...path]/route.ts`)**: giữ nguyên cơ chế `/v1`, mở thêm `POST /exercises`, `POST /exercises/preview`, `POST /attempts/{id}/steps/{step_id}/retry-check`.

---

## 4. Lưu ý quan trọng cho team (Breaking Changes)

1. **Cú pháp đề bài bắt buộc dùng `*` tường minh**: Allowlist của STACK yêu cầu viết `2*(x+3)=10`, `3*x-5=7` thay vì `2(x+3)=10`, `3x-5=7`. Các đề cũ trong DB dev không tương thích nên cần chạy migration mới + nạp lại `server/seeds/dev_exercises.sql` (hoặc reset DB dev).
2. **Engine `v1` và `math-symbol` đã bị xóa hoàn toàn**: Không còn `v1_checker.py`, `terminal.py`, `exercise_bank_validation.json`, hay `web/src/features/math-symbol/`.
3. **Biến môi trường STACK**: Để chấm bài thật ở local, cần bật Docker profile `stack` và thêm `STACK_API_URL=http://127.0.0.1:3080/grade` vào `.env` trước khi chạy `uvicorn`. Nếu thiếu biến này, hệ thống vẫn chạy nhưng bước giải sẽ ở trạng thái `check_failed`.

---

## 5. Hướng dẫn chạy & kiểm thử ở local

### Khởi chạy
```bash
# 1. Bật PostgreSQL + STACK + Goemaxima
docker compose --profile stack up -d

# 2. Thêm vào .env: STACK_API_URL=http://127.0.0.1:3080/grade
#    Với DB dev mới: chạy toàn bộ migration 001–009 theo thứ tự tên file
#    (hai file 002 theo thứ tự add_account_credentials rồi create_tutoring_exchanges)
for f in server/migrations/*.sql; do
  docker compose exec -T postgres-dev psql -U mathcdt -d mathcdt_dev < "$f"
done
#    Với DB dev đã có: chỉ chạy các migration còn thiếu (ví dụ 008 và 009)
#    Nạp ngân hàng đề mẫu (74 bài) và metadata thích ứng tùy chọn
docker compose exec -T postgres-dev psql -U mathcdt -d mathcdt_dev < server/seeds/dev_exercises.sql
docker compose exec -T postgres-dev psql -U mathcdt -d mathcdt_dev < server/seeds/dev_adaptation_metadata.sql

# 3. Backend (port 8000)
uv run uvicorn server.src.app.dev:app --reload --port 8000

# 4. Frontend (port 3000)
cd web && npm install && npm run dev
```

### Kết quả kiểm thử trên `main` trước khi push
- **Backend unit tests** (`mathematics`: 8, `practice`: 9, `tutoring`: 105, `recommendations`: 11): **133/133 passed**
- **Backend integration tests** (`test_stack_practice`, `test_practice_service`, `test_exercise_authoring`, `test_account_management`, `test_tutoring_service`, `test_tutoring_api`): **79/79 passed**
- **Frontend** (`npx next typegen && npm run typecheck && npm run build`): **0 errors**
