# Đánh giá & Khắc phục `/exercises` theo Giáo trình Tương tác Người – Máy (HCI)

- **Nguồn lý thuyết chuẩn**: Giáo trình *Tương tác người – máy* (TS. Ngô Thị Duyên, Trường Đại học Công nghệ – ĐHQGHN, NXB ĐHQGHN — [`Tương tác người - máy_NXB.pdf`](../course/T%C6%B0%C6%A1ng%20t%C3%A1c%20ng%C6%B0%E1%BB%9Di%20-%20m%C3%A1y_NXB.pdf)).
- **Phạm vi**: Trang danh sách bài tập `http://localhost:3000/exercises` trên nhánh `feat/fe` (đã rebase lên `main` tại `5cbc156`), chỉ chỉnh sửa tầng Frontend (`web/src/`).
- **Tài liệu liên quan**: [`HCI_Textbook_Audit.md`](./HCI_Textbook_Audit.md), [`HCI_Principles_and_Review.md`](./HCI_Principles_and_Review.md).

---

## 1. Bảng đối chiếu 10 vấn đề & Thay đổi đã triển khai

| # | Vấn đề trước khi sửa | Tham chiếu Giáo trình | Thay đổi đã triển khai | Trạng thái |
| :-: | :--- | :--- | :--- | :---: |
| **1** | **Lệch cấp phân loại `kind` & nhãn môn học cứng** (`"Phân phối"`, `"Hai bước"`... tách khỏi `"Giải phương trình"`; header ghi cứng *"Đại số & Phương trình"*). | **Ch. 3 – Mục 3.4.3.3 & 3.4.3.5** (*IA – Nhãn & cấu trúc phân loại*, tr. 139–140); **Mục 3.2.4** (*Nhất quán ngữ nghĩa*, tr. 130); **Nielsen #4** (tr. 265) | Thống nhất `kind` trong `adaptExercise` ([`adapter.ts`](../../web/src/shared/learning/adapter.ts)) theo `PROBLEM_KIND_LABELS[problemKind]` cho toàn bộ 170 bài; cập nhật nhãn `.catalog-subject` thành *"Ngân hàng Toán học"* hoặc tên dạng bài đang chọn. | ✅ Đã sửa |
| **2** | **Đổ phẳng 170 thẻ, thiếu phân trang/sắp xếp & bỏ phí `difficultyRank`/`primarySkillName`**. | **Ch. 1 – Mục 1.2.2.3** (*Trí nhớ $7\pm 2$ & chunking*, tr. 38); **Ch. 3 – Mục 3.4.3.1** (tr. 138); **Ch. 5 – Mục 5.2.3.4 & 5.5** (*Tiết lộ dần*, tr. 253–254, 267–269) | Thêm phân trang `PAGE_SIZE = 18`, bộ lọc độ khó (`#catalog-difficulty`), sắp xếp (`#catalog-sort`: Mặc định / Đang làm lên đầu / Độ khó tăng-giảm), hiển thị chip độ khó + kỹ năng chính trên thẻ, và tìm kiếm theo `primarySkillName` + nhãn độ khó. Đưa số kết quả lên cạnh tiêu đề danh sách. | ✅ Đã sửa |
| **3** | **Số đếm tab trạng thái không phản ánh bộ lọc chéo & mất bộ lọc khi quay lại**. | **Ch. 5 – Mục 5.2.1.1–5.2.1.2** (*Dự đoán & Tổng hợp được*, tr. 235–236); **Mục 5.2.3.1** (*Quan sát & Lưu giữ thông tin*, tr. 249–250); **Nielsen #1 & #3** (tr. 265) | Tính số đếm trên 4 tab trạng thái từ `preStatusMatching` (đã lọc `query`, `kind`, `difficulty`); đồng bộ bộ lọc qua URL query params (`?q=&status=&kind=&difficulty=&sort=&page=`) trong `useEffect`; thêm nút **Xóa bộ lọc** khi có bộ lọc đang bật. | ✅ Đã sửa |
| **4** | **Nuốt lỗi im lặng `assignmentsError`**. | **Ch. 5 – Mục 5.2.3.1** (*Tính quan sát được*, tr. 249); **Nielsen #1 & #9** (tr. 265) | Đọc `assignmentsError` từ `useLearning()`; với vai trò `student`, hiển thị khung `role="alert"` (`.catalog-assignments-error`) kèm nút **Thử lại** (`reload()`). | ✅ Đã sửa |
| **5** | **Màu bìa tô theo `nth-child(3n)` gây nhiễu Gestalt & `StatusTag` thiếu icon**. | **Ch. 1 – Mục 1.2.1.2** (*Không chỉ dùng màu*, tr. 18); **Mục 1.2.2.1 & Ch. 3 – Mục 3.2.5** (*Gestalt*, tr. 30–32, 130) | Gắn màu bìa cố định theo nhóm dạng bài (`exerciseCoverGroup`: `algebra`, `calculus`, `arithmetic`) qua `data-cover-group` ở cả Light/Dark mode; bổ sung icon (`CheckCircle2`, `Clock`, `CircleDashed`) vào `StatusTag`. | ✅ Đã sửa |
| **6** | **Tùy chọn "Cỡ chữ Lớn" bị khóa cứng `px` trong `exercise-catalog.css`**. | **Ch. 5 – Mục 5.2.2.5** (*Tính tùy biến*, tr. 247); **Ch. 3 – Mục 3.5.1 & 3.5.3.2** (tr. 142–147) | Chuyển cỡ chữ các thành phần danh sách sang CSS custom properties (`--catalog-text-xs/sm/md/base`) tỷ lệ theo `html[data-font-scale="large"]`; giữ `.catalog-status-filters` cuộn ngang mượt không tràn ở `390px`. | ✅ Đã sửa |
| **7** | **Gợi ý phím tắt sai ngữ cảnh & thiếu chỉ dẫn `/` ngay tại ô tìm kiếm**. | **Ch. 3 – Mục 3.2.2–3.2.3** (*Signifier & Mô hình tinh thần*, tr. 128–129); **Shneiderman #2** (tr. 262); **Nielsen #6 & #10** (tr. 265–266) | Thêm huy hiệu `<kbd>/</kbd>` trong `#catalog-search`, hỗ trợ phím `Esc` để xóa/rời ô tìm kiếm, và cập nhật `.catalog-keyboard-tip` đúng ngữ cảnh `/exercises`. | ✅ Đã sửa |
| **8** | **Phòng ngừa lỗi ở nút `Xóa`, modal sửa bài & hạn nộp bài giao**. | **Ch. 3 – Mục 3.3.2** (tr. 132); **Ch. 5 – Mục 5.3.3** (tr. 261); **Shneiderman #5 & Nielsen #5** (tr. 262, 265) | Gắn `tone="danger"` + tách khoảng cách (`margin-left: auto`) cho nút `Xóa`; thêm cảnh báo mất dữ liệu (`isEditDirty` / `.catalog-dirty-confirm`) khi đóng modal *Chỉnh sửa bài tập* có thay đổi chưa lưu; gắn nhãn **Quá hạn** / **Sắp hết hạn** cho bài giao và ưu tiên bài chưa hoàn thành lên đầu. | ✅ Đã sửa |
| **9** | **Kiểm soát cá nhân hóa đề xuất AI chưa bền vững & thiếu ngữ cảnh kỹ năng/độ khó**. | **Ch. 8 – Mục 8.4.1 & 8.4.4** (*Giao diện thích nghi: minh bạch & kiểm soát*, tr. 349–352) | Lưu trạng thái ẩn/hiện đề xuất theo `accountId` trong `localStorage` (`mathcdt:rec-dismissed:<id>`); hiển thị thêm tag độ khó & kỹ năng mục tiêu trên thẻ đề xuất. *(Ghi chú: nút "Gợi ý bài khác" cần mở rộng backend `/recommendations`, giữ ngoài phạm vi đợt Frontend này).* | ✅ Đã sửa (FE) |
| **10** | **Phản hồi khi mở bài, tóm tắt tiến độ & Breadcrumb tự trỏ ở trang gốc**. | **Ch. 5 – Mục 5.2.3.3** (*Tính đáp ứng*, tr. 252); **Ch. 1 – Mục 1.2.3** (*Động lực*, tr. 52–54); **Ch. 5 – Mục 5.3.2** (tr. 257–258) | Thêm thanh `.catalog-progress` (`role="progressbar"` + thống kê hoàn thành / đang làm / bài giao); thêm spinner `Loader2` khi đang mở bài; bỏ link tự trỏ *"Học tập"* trên breadcrumb khi đang ở `/exercises` ([`app-shell.tsx`](../../web/src/shared/layout/app-shell.tsx)). | ✅ Đã sửa |

---

## 2. Tệp đã thay đổi & Kết quả kiểm chứng

- **Mã nguồn**:
  - [`web/src/shared/learning/adapter.ts`](../../web/src/shared/learning/adapter.ts), [`web/src/shared/learning/index.ts`](../../web/src/shared/learning/index.ts)
  - [`web/src/shared/layout/app-shell.tsx`](../../web/src/shared/layout/app-shell.tsx)
  - [`web/src/features/exercises/exercise-catalog.tsx`](../../web/src/features/exercises/exercise-catalog.tsx), [`web/src/features/exercises/exercise-catalog.css`](../../web/src/features/exercises/exercise-catalog.css)
  - [`web/src/app/globals.css`](../../web/src/app/globals.css)
- **Kiểm thử**:
  - [`web/tests/e2e/learning-adapter.spec.ts`](../../web/tests/e2e/learning-adapter.spec.ts)
  - [`web/tests/e2e/navigation.spec.ts`](../../web/tests/e2e/navigation.spec.ts)
- **Kết quả chạy kiểm chứng**:
  - `npm run typecheck`: thoát `0`
  - `npm run build`: thoát `0`
  - `npx playwright test tests/e2e/navigation.spec.ts tests/e2e/learning-adapter.spec.ts tests/e2e/auth.spec.ts tests/e2e/proxy.spec.ts tests/e2e/typography.spec.ts`: **37 / 37 passed**.
  - Lưu ý khi chạy toàn bộ `npx playwright test` trên nền `main` (`5cbc156`): 3 bài kiểm thử ở màn hình khác đã có sai lệch từ trước trên `main` (`mathcdt.spec.ts:277`, `mathcdt.spec.ts:401`, `teacher.spec.ts:212`), không liên quan đến `/exercises`.
