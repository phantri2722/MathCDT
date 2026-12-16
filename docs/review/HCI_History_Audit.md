# Đánh giá & Khắc phục `/history` theo Giáo trình Tương tác Người – Máy (HCI)

- **Nguồn lý thuyết chuẩn**: Giáo trình *Tương tác người – máy* (TS. Ngô Thị Duyên, Trường Đại học Công nghệ – ĐHQGHN, NXB ĐHQGHN — [`Tương tác người - máy_NXB.pdf`](../course/T%C6%B0%C6%A1ng%20t%C3%A1c%20ng%C6%B0%E1%BB%9Di%20-%20m%C3%A1y_NXB.pdf)).
- **Phạm vi**: Trang lịch sử luyện tập `http://localhost:3000/history` trên nhánh `feat/fe` (đã rebase lên `main` tại `2eccbc3`), gồm nâng cấp Frontend (`web/src/`) và bổ sung API hỗ trợ (`server/src/modules/practice/`, `openapi.yaml`).
- **Tài liệu liên quan**: [`HCI_Exercises_Catalog_Audit.md`](./HCI_Exercises_Catalog_Audit.md), [`HCI_Textbook_Audit.md`](./HCI_Textbook_Audit.md), [`HCI_Principles_and_Review.md`](./HCI_Principles_and_Review.md).

---

## 1. Bảng đối chiếu các vấn đề HCI & Thay đổi đã triển khai

| # | Vấn đề trước khi sửa | Tham chiếu Giáo trình | Thay đổi đã triển khai | Trạng thái |
| :-: | :--- | :--- | :--- | :---: |
| **1** | **Thiếu phản hồi xác nhận sau khi xóa bài làm & thiếu số đếm theo từng trạng thái**. | **Ch. 5 – Mục 5.2.1.2** (*Tính tổng hợp được / Trung thực tức thời*, tr. 235–236); **Shneiderman #3 & #4** (tr. 262); **Nielsen #1** (tr. 265) | Bổ sung banner phản hồi `.history-feedback-banner` (`role="status"`) thông báo rõ bài làm vừa xóa; chuyển bộ lọc sang tab trạng thái có số đếm lọc chéo (`Tất cả`, `Đang làm`, `Hoàn thành`) và thêm thanh tóm tắt tiến độ `.history-progress` (`role="progressbar"`). | ✅ Đã sửa |
| **2** | **Thiếu thời gian làm bài thực tế; dùng chú thích kỹ thuật *"theo thứ tự máy chủ trả về"***. | **Ch. 5 – Mục 5.2.3.1** (*Tính quan sát được*, tr. 248–250); **Nielsen #1 & #2** (tr. 265) | Backend trả thêm `updated_at` trên `AttemptSummaryResponse` ([`api.py`](../../server/src/modules/practice/api.py)); Frontend thêm `formatRelativeTimeVi` ([`adapter.ts`](../../web/src/shared/learning/adapter.ts)) hiển thị `<time>` tương đối (kèm tooltip ngày giờ đầy đủ) và viết lại ghi chú chân trang bằng ngôn ngữ tự nhiên. | ✅ Đã sửa |
| **3** | **Xóa không thể hoàn tác dù DB chỉ soft-delete; trạng thái lọc rỗng thiếu lối thoát an toàn**. | **Ch. 5 – Mục 5.2.3.2** (*Khả năng phục hồi*, tr. 249); **Mục 5.5** (*Mẫu "Xác nhận trước khi xóa"* & *"Go Back to a Safe Place"*, tr. 269); **Shneiderman #6 & Nielsen #3** | Bổ sung endpoint `POST /attempts/{attempt_id}/restore` ([`service.py`](../../server/src/modules/practice/service.py), [`repository.py`](../../server/src/modules/practice/repository.py)) và `restoreAttempt` trong [`provider.tsx`](../../web/src/shared/learning/provider.tsx); hiển thị nút **Hoàn tác** ngay trên banner sau khi xóa, và thêm nút **Xóa bộ lọc** khi lọc rỗng. | ✅ Đã sửa |
| **4** | **Nút `Xóa` đặt sát nút chính (`gap-2`) & modal xác nhận thiếu tên bài / phương trình**. | **Ch. 5 – Mục 5.3.3** (*Tránh đặt gần mục có hệ quả khác nhau*, tr. 261); **Norman #5** (tr. 264); **Nielsen #5 & #6** (tr. 265) | Tách biệt nút `Xóa` bằng `.history-danger-wrap` (khoảng cách + đường phân cách dọc trên desktop) và tách phân cấp `primary` cho *Tiếp tục* / `outline` cho *Xem bài làm*; hiển thị `.history-delete-preview` gồm tên bài, trạng thái và phương trình `MaximaMath` ngay trong modal xác nhận. | ✅ Đã sửa |
| **5** | **Thiếu nhất quán với `/exercises` (dùng `<select>` đơn lẻ, `Tag` thiếu icon, bỏ qua `problemKind` / `statement`)**. | **Ch. 5 – Mục 5.2.1.5** (*Tính nhất quán & Khái quát hóa*, tr. 239–241); **Shneiderman #1 & Nielsen #4** (tr. 262, 265) | Đồng bộ mẫu thanh công cụ, `StatusTag` có icon, chip `PROBLEM_KIND_LABELS[attempt.problemKind]`, độ khó, kỹ năng chính và hiển thị `attempt.statement`; cập nhật lại dòng gợi ý phím `/` trong [`app-shell.tsx`](../../web/src/shared/layout/app-shell.tsx). | ✅ Đã sửa |
| **6** | **Hiển thị `#id` kỹ thuật làm nhãn chính thay cho tên bài tập / đề toán**. | **Ch. 5 – Mục 5.4.3** (*Tương thích thế giới thực & Nhận biết thay vì ghi nhớ*, Nielsen #2 & #6, tr. 265); **Shneiderman #8** (tr. 262) | Đưa tên bài tập (`.history-item-title`) và biểu thức toán làm trọng tâm nhận diện ở đầu mỗi thẻ; chuyển `Bài làm #<id>` thành thông tin phụ trợ cỡ nhỏ. | ✅ Đã sửa |
| **7** | **Thiếu tìm kiếm, lọc dạng bài, sắp xếp, phân trang, lưu URL & tùy biến cỡ chữ Lớn**. | **Ch. 5 – Mục 5.2.2** (*Tính linh hoạt & Tính tùy biến*, tr. 241–247); **Mục 5.2.3.4** (*Tính phù hợp nhiệm vụ*, tr. 253); **Shneiderman #2 & Nielsen #7** | Thêm tìm kiếm không dấu theo tên/phương trình/kỹ năng (gắn phím tắt `/` và `Esc`), lọc theo dạng bài (`#history-kind`), sắp xếp (`#history-sort`), phân trang `PAGE_SIZE = 12`, lưu bộ lọc vào URL query params, và CSS tokens `--history-text-*` tỷ lệ theo `html[data-font-scale="large"]`. | ✅ Đã sửa |

---

## 2. Tệp đã thay đổi & Kết quả kiểm chứng

- **Backend & Hợp đồng OpenAPI**:
  - [`server/src/modules/practice/model.py`](../../server/src/modules/practice/model.py)
  - [`server/src/modules/practice/repository.py`](../../server/src/modules/practice/repository.py)
  - [`server/src/modules/practice/service.py`](../../server/src/modules/practice/service.py)
  - [`server/src/modules/practice/api.py`](../../server/src/modules/practice/api.py)
  - [`openapi.yaml`](../../openapi.yaml)
- **Frontend**:
  - [`web/src/shared/learning/types.ts`](../../web/src/shared/learning/types.ts), [`web/src/shared/learning/adapter.ts`](../../web/src/shared/learning/adapter.ts), [`web/src/shared/learning/index.ts`](../../web/src/shared/learning/index.ts), [`web/src/shared/learning/provider.tsx`](../../web/src/shared/learning/provider.tsx)
  - [`web/src/shared/layout/app-shell.tsx`](../../web/src/shared/layout/app-shell.tsx)
  - [`web/src/features/practice/practice-history.tsx`](../../web/src/features/practice/practice-history.tsx), [`web/src/features/practice/practice-history.css`](../../web/src/features/practice/practice-history.css)
- **Kiểm thử**:
  - [`server/src/modules/practice/tests/test_history_api.py`](../../server/src/modules/practice/tests/test_history_api.py)
  - [`tests/integration/test_practice_service.py`](../../tests/integration/test_practice_service.py)
  - [`web/tests/fixtures/api.ts`](../../web/tests/fixtures/api.ts), [`web/tests/e2e/learning-adapter.spec.ts`](../../web/tests/e2e/learning-adapter.spec.ts), [`web/tests/e2e/navigation.spec.ts`](../../web/tests/e2e/navigation.spec.ts)
- **Kết quả chạy kiểm chứng**:
  - `.venv/bin/pytest server/src/modules/practice/tests/ server/src/modules/tutoring/tests/test_app.py -q`: **26 passed, 182 subtests passed**.
  - `.venv/bin/python -m server.export_openapi --check`: thoát `0`.
  - `npm run typecheck` (trong `web/`): thoát `0`.
  - `npm run build` (trong `web/`): thoát `0`.
  - `npx playwright test tests/e2e/navigation.spec.ts tests/e2e/learning-adapter.spec.ts tests/e2e/hydration.spec.ts tests/e2e/auth.spec.ts tests/e2e/proxy.spec.ts tests/e2e/typography.spec.ts` (trong `web/`): **39 passed, 2 skipped** (2 bài bỏ qua sẵn có trong `hydration.spec.ts`), bao gồm kiểm tra dark mode WCAG AA contrast trên `/history`, responsive `390px`/`768px`/`1320px`, cỡ chữ Lớn và luồng Xóa → Hoàn tác.
