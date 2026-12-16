# Đánh giá Hệ thống MathCDT theo Giáo trình Tương tác Người – Máy (HCI)

- **Nguồn lý thuyết chuẩn**: Giáo trình *Tương tác người – máy* (TS. Ngô Thị Duyên, Trường Đại học Công nghệ – ĐHQGHN, NXB ĐHQGHN — [`Tương tác người - máy_NXB.pdf`](../course/T%C6%B0%C6%A1ng%20t%C3%A1c%20ng%C6%B0%E1%BB%9Di%20-%20m%C3%A1y_NXB.pdf), 373 trang nội dung).
- **Phạm vi kiểm tra mã nguồn**: Nhánh `main` tại commit `9c4f0cb` (`web/src/` và các phản hồi từ `server/src/`).
- **Tài liệu liên quan**: Bản tự đánh giá trước đó ở nhánh `feat/fe @ 0c29cdf` được lưu tại [`HCI_Principles_and_Review.md`](./HCI_Principles_and_Review.md).

---

## 1. Tổng quan & Bối cảnh

So với báo cáo tự đánh giá trước đây ở `0c29cdf` (tự chấm 23/23), kiểm tra thực tế trên `main` (`9c4f0cb`) cho thấy hệ thống đạt **nền tảng tốt (~75–80%)**, nhưng **chưa đạt 100%** do hai nguyên nhân:

1. **Hồi quy từ refactor `/teacher` (`9c4f0cb`)**: Đưa lại một số chữ cỡ nhỏ `text-[11px]`, tắt `:focus-visible` bằng `focus-visible:outline-none`, thiếu ngữ nghĩa ARIA ở `SkillPicker` / tabs, và còn sót biến CSS chưa khai báo trong `:root`.
2. **Các nguyên lý sâu hơn của giáo trình chưa được đáp ứng đầy đủ**: Đặc biệt ở khả năng phục hồi lùi (Undo khi xóa bước cuối — Chương 5), khả năng bao phủ ngôn ngữ nhập trên bàn phím ảo (Abowd & Beale — Chương 2), và các nguyên tắc cốt lõi của Tương tác Người – AI (giới hạn năng lực AI, giải thích lý do gợi ý, phản hồi chất lượng AI — Chương 8).

---

## 2. Các điểm đã đáp ứng tốt

- **Luồng luyện tập từng bước & Bảo toàn dữ liệu**: Lưu trạng thái theo `state_version` kèm idempotency key, giữ nguyên bản nháp khi lỗi mạng hoặc xung đột `409`, cảnh báo `beforeunload` khi rời trang có bản nháp chưa gửi (`practice-workspace.tsx`, `provider.tsx`).
- **Kiểm soát chế độ (Mode Error Prevention)**: Hiển thị rõ trạng thái đang sửa bước cũ (`.is-editing`), đang hỏi tiếp phản hồi cũ (`.practice-followup`), và banner đồng bộ lại khi có xung đột `409`.
- **Chuyển dịch Ngôn ngữ lõi sang Ngôn ngữ nhiệm vụ**: Việt hóa 170/170 bài tập seed (`resolveExerciseTitle`), dịch >30 thông báo lỗi STACK/Backend sang tiếng Việt (`translateApiMessage` trong `client.ts`), render KaTeX đồng bộ ở bài giải và công thức (`maxima.ts`).
- **Tổ chức tri giác Gestalt & Typography**: Bố cục 2 cột tách biệt bài giải và Trợ giảng (`practice-columns`), font `Be Vietnam Pro` self-hosted đủ 4 trọng lượng (`400–700`) hỗ trợ đầy đủ dấu tiếng Việt.
- **Khả năng tiếp cận nền tảng**: `<html lang="vi">`, `.skip-link`, `Modal` bẫy focus và trả focus khi đóng (`dialog.tsx`), `role="alert"` / `aria-live="polite"`, `@media (prefers-reduced-motion: reduce)`.
- **Minh bạch quyền riêng tư & Điểm kết thúc (Closure)**: Thông báo rõ hội thoại Trợ giảng AI và bài làm đã xóa được giữ riêng tư trước giảng viên; khi hoàn thành bài (`attempt.completed`), tự động thu gọn ô nhập bước mới và gợi ý bài tiếp theo.

---

## 3. Chi tiết 17 vấn đề chưa khớp / hồi quy

Quy ước trạng thái khắc phục:
- ✅ **Đã khắc phục (Nhóm 1)**: Đã sửa và kiểm chứng trong đợt triển khai Nhóm 1.
- ⏳ **Đang mở (Nhóm 2 / 3 / 4)**: Sẽ triển khai ở các đợt tiếp theo.

### Mức Cao (High) — 6 vấn đề

| # | Vấn đề | Tham chiếu Giáo trình | Vị trí trong Codebase | Tác động & Chi tiết | Hướng khắc phục | Trạng thái |
| :-: | :--- | :--- | :--- | :--- | :--- | :---: |
| 1 | **Xóa bước cuối không có xác nhận và không thể Hoàn tác (Undo)** | **Ch. 5 – Mục 5.2.3.2** (*Phục hồi lùi & Công sức tương xứng*, tr. 251–252); **Shneiderman #6** (tr. 262); **Nielsen #3** (tr. 265); **Ch. 3 – Mục 3.5.1 #5** (tr. 143) | `web/src/features/practice/practice-workspace.tsx:252-279, 369, 391` | Bấm nút thùng rác gọi thẳng `removeLast()` lên server. Sau khi xóa, bước biến mất khỏi `steps` khiến nút *Lịch sử bước* của vị trí đó cũng biến mất — người học không thể xem lại hay khôi phục bước vừa lỡ tay xóa. | Thêm thanh **Hoàn tác (Undo)** tạm thời ngay sau khi xóa bước cuối để khôi phục nhanh mà vẫn giữ nguyên bản nháp đang gõ. | ✅ **Đã khắc phục (Nhóm 2)** |
| 2 | **Bàn phím ảo MathLive thiếu bao phủ ngôn ngữ nhập & lặp phím `-`** | **Ch. 2 – Mục 2.8.3** (*Khung Abowd & Beale – Thực thi / bao phủ ngôn ngữ nhập*, tr. 116–117); **Ch. 3 – Mục 3.5.1 #1–#2**; **Ch. 5 – Mục 5.2.3.4** (tr. 253) | `web/src/shared/math/math-step-input.tsx`; `web/src/shared/math/maxima.ts` | `keyboardLayout` trước đây chỉ có 1 trang cơ bản (`x, y`) và **lặp phím `-` 2 lần**. Thiếu `sin`, `cos`, `tan`, `ln`, `lg`, `logbase`, `π`, `e`, `C(n,k)`, `{ }`, `[ ]`, `∪`, `∩`, các biến khác. | Xóa phím `-` trùng; nâng cấp thành bàn phím 2 tab (`Cơ bản` và `Hàm & Ký hiệu`); hỗ trợ render `pi`, `!` và bỏ dấu ngoặc kép quanh tên hàm MathLive. | ✅ **Đã khắc phục (Nhóm 3)** |
| 3 | **Biến CSS `--danger-bg` và `--danger-border` chưa khai báo trong `:root`** | **Ch. 1 – Mục 1.2.2.1** (*Chống mù bất chú ý*, tr. 32–33); **Ch. 3 – Mục 3.2.1** (tr. 127); **Nielsen #1 & #9** (tr. 265) | `web/src/app/globals.css:33-44`; `app-shell.css:25`; `exercise-catalog.css:61` | `:root` chỉ có `--danger`, thiếu `--danger-bg` / `--danger-border` nên `.app-logout-error` mất nền và `.catalog-action-error` mất cả nền lẫn viền. | Khai báo `--danger-bg`, `--danger-border`, `--success-bg`, `--success-border`, `--warning-bg`, `--info-bg` trong `:root`. | ✅ **Đã khắc phục (Nhóm 1)** |
| 4 | **Hồi quy `:focus-visible` & thiếu ARIA/keyboard ở `/teacher` và `SkillPicker`** | **Ch. 3 – Mục 3.5.3.2** (*WCAG POUR: Có thể thao tác & Vững chắc AT*, tr. 147–148); **Ch. 5 – Mục 5.3.1** (tr. 257) | `exercise-author-form.tsx:130,176-200,212,222,286,334`; `teacher-workspace.tsx`; `skill-picker.tsx`; `auth.css:30-34`; `exercise-catalog.css:31-42` | **(a) Focus ring**: Dùng `focus-visible:outline-none` / `outline: 0` với vòng `#e4e4e7` (`1.26:1`) hoặc `#d4d4d8` (`1.48:1`), dưới chuẩn 3:1. **(b) SkillPicker**: `role="combobox"` thiếu điều hướng `ArrowUp`/`ArrowDown`/`Enter` và trả focus khi `Escape`. **(c) Tab & Switch**: Thiếu `aria-controls`/`tabpanel`/mũi tên chuyển tab, thiếu `aria-pressed` ở nút chuyển chế độ, ô tìm kiếm/select lọc thiếu `<label>`/`aria-label`. | Nhóm 1: Khôi phục `:focus-visible` `2px solid #18181b` (`15.67:1`). Nhóm 2: Bổ sung điều hướng bàn phím `ArrowDown`/`ArrowUp`/`Enter`/`Escape` (capture phase cô lập Modal) + trả focus cho `SkillPicker`, `role="tabpanel"` + phím mũi tên cho Tabs `/teacher`, `aria-pressed` và `aria-label`. | ✅ **Đã khắc phục (Nhóm 1 & 2)** |
| 5 | **Vi phạm độ tương phản màu WCAG 2.2 AA (`< 4.5:1`) còn sót** | **Ch. 1 – Mục 1.2.1.2** (*Tương phản màu*, tr. 16); **Ch. 3 – Mục 3.5.3.1** (tr. 146); **Ch. 5 – Mục 5.3.1** (tr. 257) | `exercise-catalog.css:14,20,24`; `app-shell.css:46`; `practice-workspace.css:2,3,81,121,126`; `auth.css:78`; `practice-workspace.tsx:351,404` | `#757575` trên `#eff5f1` = **4.17:1**, trên `#f5f5f5` = **4.23:1**, trên `#fafafa` = **4.41:1** (đều < 4.5:1); icon `#bcb0f5` trên trắng = **1.97:1** (< 3:1). | Đổi toàn bộ `#757575` sang `#63636c` (`5.45:1–5.95:1`); thay màu icon tím cũ bằng `text-neutral-70` / `text-neutral-60`. | ✅ **Đã khắc phục (Nhóm 1)** |
| 6 | **Thiếu các nguyên tắc cốt lõi của Tương tác Người – AI (HCAI)** | **Ch. 8 – Mục 8.4.1, 8.4.2, 8.4.4, 8.4.5** (*Minh bạch giới hạn AI, calibrated trust, giải thích lý do gợi ý, phản hồi & kiểm soát*, tr. 349–352; Amershi et al., 2019) | `practice-workspace.tsx`; `server/src/modules/adaptation/policy.py`; `provider.tsx`; `exercise-catalog.tsx` | (a) Chưa nêu giới hạn năng lực AI / khuyến nghị kiểm chứng với máy chấm toán. (b) `support_suggestion.label` không giải thích *vì sao* gợi ý mức hỗ trợ đó. (c) Thiếu nút phản hồi chất lượng AI / ẩn đề xuất. (d) Không có nút hủy khi chờ AI (`timeoutMs: 120000`). | Bổ sung disclaimer calibrated trust, giải thích lý do dựa trên lịch sử kỹ năng (`primary.name_vi`), nút đánh giá *Hữu ích / Chưa rõ* kèm gợi ý giải thích dễ hiểu hơn, nút *Ẩn / Hiện đề xuất* bài tập, và nút *Hủy chờ* yêu cầu AI. | ✅ **Đã khắc phục (Nhóm 4)** |

### Mức Trung bình (Medium) — 7 vấn đề

| # | Vấn đề | Tham chiếu Giáo trình | Vị trí trong Codebase | Tác động & Chi tiết | Hướng khắc phục | Trạng thái |
| :-: | :--- | :--- | :--- | :--- | :--- | :---: |
| 7 | **Hồi quy cỡ chữ `< 12px` (`text-[11px]`) trên `/teacher`** | **Ch. 1 – Mục 1.2.1.2** (*Đọc & xử lý văn bản*, tr. 19–20) | `teacher-workspace.tsx:647,845`; `skill-picker.tsx:248,259` | Commit `9c4f0cb` dùng lại `text-[11px]` cho nhãn trạng thái xác thực và tiêu đề nhóm kỹ năng. | Nâng lên `text-xs` (`12px`). | ✅ **Đã khắc phục (Nhóm 1)** |
| 8 | **Thiếu nhất quán 3 cấp độ & lỗi hover nút phụ** | **Ch. 3 – Mục 3.2.4** (tr. 130); **Ch. 5 – Mục 5.2.1.5** (tr. 239–240); **Shneiderman #1**; **Nielsen #4** | `globals.css:68-73`; `exercise-catalog.tsx:247`; `teacher-workspace.tsx`; `practice-workspace.tsx`; `practice-workspace.css`; `math-step-input.tsx` | (a) `.ui-button:hover` bị ghi đè. (b) Nút *Xóa bài tập* thiếu `tone="danger"`. (c) Nhãn trạng thái bước giải lệch giữa HS và GV, thiếu icon ở `/teacher`. (d) `displayMathVariables` đổi `x → X` lệch với KaTeX $x$ và câu trả lời AI không render KaTeX inline; bong bóng chat học sinh còn màu tím cũ. | Nhóm 1: Sửa `--button-bg-hover` và `tone="danger"`. Nhóm 3: Thống nhất `STEP_STATUS_LABELS` / `STEP_STATUS_TONES` + icon trạng thái ở `/teacher`, thay `displayMathVariables` bằng `<MathRichText />` render KaTeX inline giữ nguyên `x` thường, đồng bộ màu bong bóng chat & token `text-danger`/`text-success`. | ✅ **Đã khắc phục (Nhóm 1 & 3)** |
| 9 | **Hướng dẫn nhập liệu & Trợ giúp lỗi thời, lộ cú pháp thô** | **Ch. 3 – Mục 3.2.3** (tr. 129); **Nielsen #2 & #10** (tr. 265–266) | `adapter.ts`; `practice-workspace.tsx`; `app-shell.tsx:40` | Hướng dẫn chỉ nhắc phương trình v1 (`x, y, 0–10`); modal *Lịch sử bước* lộ chuỗi thô *"Biểu thức gốc"*; dialog Hướng dẫn dùng chung cho cả Giảng viên và mọi dạng toán. | Cập nhật `PROBLEM_KIND_INPUT_GUIDES` & `stepSubmissionLabel` theo từng `problemKind`; bỏ chuỗi thô *"Biểu thức gốc:"* trong modal lịch sử; cập nhật dialog Hướng dẫn cho bàn phím 2 tab và vai trò Giảng viên. | ✅ **Đã khắc phục (Nhóm 3)** |
| 10 | **Nuốt lỗi im lặng khi tải `/accounts` và `/skills`** | **Ch. 5 – Mục 5.2.3.1** (tr. 249); **Nielsen #1 & #9** (tr. 265) | `teacher-workspace.tsx`; `skill-picker.tsx`; `exercise-catalog.tsx` | Khi API `/accounts` hoặc `/skills` lỗi, UI gán mảng rỗng và báo không tìm thấy dữ liệu thay vì báo lỗi kết nối + nút thử lại. | Hiển thị `role="alert"` rõ ràng kèm nút *Thử lại* khi tải danh sách học sinh hoặc kỹ năng thất bại. | ✅ **Đã khắc phục (Nhóm 2)** |
| 11 | **Mất focus bàn phím sau khi nộp bước & phản hồi lỗi STACK chung chung** | **Ch. 5 – Mục 5.2.3.3** (*Tính đáp ứng*); **Nielsen #9** (tr. 265) | `practice-workspace.tsx`; `math-step-input.tsx`; `server/src/modules/mathematics/stack_v1.py:1164-1171` | `draftInput.current?.focus()` chỉ trỏ vào `<textarea>` fallback, không focus lại `MathStepInput` khi đang dùng MathLive; phản hồi bước sai chỉ có 1 câu chung *"Bước biến đổi chưa đúng."* | Expose `focusRef` trên `MathStepInput` để giữ mạch gõ sau khi nộp bước; bổ sung nút *"Hỏi trợ giảng về bước này"* ngay dưới bước `invalid`. | ✅ **Đã khắc phục (Nhóm 2)** |
| 12 | **Một số vùng chạm nhỏ hơn chuẩn `24×24 CSS px`** | **Ch. 1 – Mục 1.2.1.5** (tr. 26–28); **Ch. 3 – Mục 3.5.1 #7** (tr. 143) | `teacher-workspace.tsx`; `exercise-author-form.tsx`; `practice-workspace.css` | Nút `Bỏ chọn` / `Chọn tất cả` và `<summary>` cao ~16–20px. | Tăng `min-height: 28px` và `padding` vùng chạm. | ✅ **Đã khắc phục (Nhóm 2)** |
| 13 | **Breadcrumb dùng `<a href>` reload toàn trang & thiếu cảnh báo mất nháp ở `/teacher`** | **Ch. 5 – Mục 5.2.3.3** (tr. 252–253); **Nielsen #5** (tr. 265) | `app-shell.tsx:37`; `teacher-workspace.tsx` | `<a href="/exercises">` làm tải lại toàn bộ trang thay vì chuyển route SPA; `/teacher` chưa cảnh báo rời trang khi đang soạn dở đề. | Nhóm 1: Đổi sang `<Link href="/exercises">`. Nhóm 2: Thêm `beforeunload` cho `/teacher`. | ✅ **Đã khắc phục (Nhóm 1 & 2)** |

### Mức Thấp / Nâng cao (Low) — 4 vấn đề

| # | Vấn đề | Tham chiếu Giáo trình | Vị trí trong Codebase | Ghi chú | Trạng thái |
| :-: | :--- | :--- | :--- | :--- | :---: |
| 14 | Thiếu tùy biến hiển thị (Dark mode, cỡ chữ) cho học tập kéo dài | **Ch. 1 – Mục 1.2.1.2** (tr. 17, 20); **Ch. 5 – Mục 5.2.2.5** (tr. 247–248) | `preferences-context.tsx`; `globals.css`; `app-shell.tsx` | Đã bổ sung hộp thoại *Tùy chỉnh hiển thị* hỗ trợ chế độ Sáng/Tối và cỡ chữ Mặc định/Lớn, lưu qua `localStorage`. | ✅ **Đã khắc phục (Nhóm 4)** |
| 15 | Thiếu phím tắt tăng tốc cho người dùng thành thạo | **Shneiderman #2** (tr. 262); **Nielsen #7** (tr. 265) | `app-shell.tsx`; `exercise-catalog.tsx`; `practice-workspace.tsx` | Đã bổ sung `/` (tìm bài tập / hỏi Trợ giảng), `Alt+N`, `Alt+T`, `?` (mở hướng dẫn có bảng phím tắt). | ✅ **Đã khắc phục (Nhóm 4)** |
| 16 | Nút CTA *"Chọn học sinh để giao bài"* bấm vào lại báo lỗi đỏ | **Ch. 3 – Mục 3.2.1**; **Nielsen #5** | `teacher-workspace.tsx` | Đã tự động đưa tiêu điểm sang ô tìm học sinh (hoặc ô tìm bài ngân hàng) khi thiếu lựa chọn. | ✅ **Đã khắc phục (Nhóm 2)** |
| 17 | Chưa có phản hồi âm thanh/xúc giác tùy chọn cho thao tác quan trọng | **Ch. 1 – Mục 1.2.1.3** (tr. 23); **Ch. 3 – Mục 3.5.2** (tr. 143–145) | `sound.ts`; `preferences-context.tsx`; `practice-workspace.tsx` | Đã bổ sung âm báo Web Audio nhẹ (`valid` / `completed` / `invalid`) mặc định tắt, cho phép bật/tắt trong *Tùy chỉnh hiển thị*. | ✅ **Đã khắc phục (Nhóm 4)** |

---

## 4. Ma trận đối chiếu theo từng Chương Giáo trình

| Chương / Nhóm nguyên lý trong Giáo trình | Mức độ đáp ứng (sau Nhóm 4 — 17/17 đã khắc phục) | Nhận xét trọng tâm |
| :--- | :---: | :--- |
| **Ch. 1 – Yếu tố con người** (Tương phản, Typography, Gestalt, Fitts, Trí nhớ $7\pm 2$, Cảm xúc) | ✅ **Đạt tốt** | Đạt WCAG 2.2 AA trên cả chế độ Sáng và Tối, cỡ chữ Mặc định/Lớn, vùng chạm `>= 24px`, và âm thanh phản hồi tùy chọn. |
| **Ch. 2 – Khung tương tác** (Norman 7 giai đoạn, Abowd & Beale) | ✅ **Đạt tốt** | Đã mở rộng bàn phím ảo MathLive thành 2 tab (*Cơ bản* & *Hàm & Ký hiệu*), xóa phím trùng và chuẩn hóa ngôn ngữ nhiệm vụ theo từng `problemKind`. |
| **Ch. 3 – Nền tảng thiết kế & Tiếp cận** (Hiển thị, Signifier, Nhất quán, Mode, WCAG POUR) | ✅ **Đạt tốt** | Đồng bộ 3 cấp độ nhất quán (nhãn trạng thái HS–GV kèm icon, KaTeX inline trong chat AI giữ `x` thường), ARIA đầy đủ & `:focus-visible`. |
| **Ch. 5 – Quy tắc thiết kế** (Dix, Shneiderman 8, Norman 7, Nielsen 10) | ✅ **Đạt tốt** | Đầy đủ Undo khi xóa bước cuối, khôi phục focus `MathStepInput`, error recovery, `beforeunload`, tùy biến hiển thị và phím tắt tăng tốc (`/`, `Alt+N`, `Alt+T`, `?`). |
| **Ch. 8 – Tương tác Người – AI** (8.4.1–8.4.5: Thích nghi, Hội thoại, HCAI) | ✅ **Đạt tốt** | Có disclaimer calibrated trust, giải thích lý do đề xuất thích nghi theo kỹ năng, nút đánh giá *Hữu ích / Chưa rõ* kèm phục hồi giải thích dễ hiểu hơn, ẩn/hiện đề xuất, và *Hủy chờ* yêu cầu AI. |

---

## 5. Lộ trình triển khai & Nhật ký kiểm chứng

- **Nhóm 1 — Vá lỗi kỹ thuật & hồi quy WCAG 2.2 AA** *(Đã triển khai)*:
  - Khai báo `--danger-bg`, `--danger-border`, `--success-bg`, `--success-border`, `--warning-bg`, `--info-bg` trong `:root` và sửa hover background cho `.ui-button` variant (`globals.css`).
  - Nâng toàn bộ chữ `#757575` sang `#63636c`, bỏ màu tím lạc tông (`#8b7abc`, `#bcb0f5`), nâng `text-[11px]` sang `text-xs`.
  - Khôi phục `:focus-visible` độ tương phản cao (`2px solid #18181b`) trên `/teacher`, `SkillPicker`, `auth.css`, `exercise-catalog.css`.
  - Đổi breadcrumb `"Học tập"` sang `<Link href="/exercises">` và thêm `tone="danger"` cho nút xác nhận xóa bài tập.
  - **Kiểm chứng**: `npm run typecheck` (thoát 0), `npm run build` (thoát 0), `npx playwright test` đạt **51/51** bài kiểm thử kích hoạt (2 bài trong `hydration.spec.ts` bỏ qua khi không đặt `PLAYWRIGHT_DEV=1`), bao gồm test hồi quy mới trong `teacher.spec.ts`.
- **Nhóm 2 — Khả năng phục hồi & ARIA** *(Đã triển khai)*:
  - Thêm thanh **Hoàn tác (Undo)** tạm thời khi xóa bước cuối mà vẫn giữ bản nháp đang nhập; bổ sung `focusRef` cho `MathStepInput` để giữ mạch gõ sau khi nộp bước; thêm nút *"Hỏi trợ giảng về bước này"* ngay dưới bước `invalid`.
  - Bổ sung điều hướng bàn phím (`ArrowDown`/`ArrowUp`/`Enter`/`Escape` cô lập trong Modal) + trả focus cho `SkillPicker`; thêm `role="tabpanel"` + mũi tên chuyển tab trên `/teacher`; thêm `aria-pressed`, `aria-label`, xử lý lỗi + nút *Thử lại* cho `/accounts` và `/skills`, cảnh báo `beforeunload` cho `/teacher`, CTA tự đưa tiêu điểm sang ô tìm học sinh, và nâng vùng chạm `>= 24px`.
  - **Kiểm chứng**: `npm run typecheck` (thoát 0), `npm run build` (thoát 0), `npx playwright test` đạt **54/54** bài kiểm thử kích hoạt (2 bài trong `hydration.spec.ts` bỏ qua khi không đặt `PLAYWRIGHT_DEV=1`), bao gồm 3 test mới trong `mathcdt.spec.ts` và `teacher.spec.ts`.
- **Nhóm 3 — Đồng bộ Ngôn ngữ nhiệm vụ & Bàn phím toán** *(Đã triển khai)*:
  - Thống nhất `STEP_STATUS_LABELS`, `STEP_STATUS_TONES`, `stepSubmissionLabel` và `PROBLEM_KIND_INPUT_GUIDES` (`adapter.ts`); bổ sung icon trạng thái trong Tag ở `/teacher` và đồng bộ màu `text-danger`/`text-success`, bỏ màu tím cũ ở bong bóng chat học sinh.
  - Thay `displayMathVariables` (`x → X`) bằng `<MathRichText />` render KaTeX inline trong hội thoại Trợ giảng mà vẫn giữ nguyên `x` thường tiếng Việt; bỏ dòng lộ cú pháp thô *"Biểu thức gốc:"* trong modal lịch sử bước; cập nhật dialog Hướng dẫn ở `AppShell` cho cả học sinh và giảng viên.
  - Mở rộng `maximaToTex` hỗ trợ `pi` và `!`, xử lý hàm MathLive trong `mathliveToMaxima`, xóa phím `-` trùng và nâng cấp bàn phím ảo MathLive thành 2 tab (*Cơ bản* và *Hàm & Ký hiệu*).
  - **Kiểm chứng**: `npm run typecheck` (thoát 0), `npm run build` (thoát 0), `npx playwright test` đạt **57/57** bài kiểm thử kích hoạt (2 bài trong `hydration.spec.ts` bỏ qua khi không đặt `PLAYWRIGHT_DEV=1`), bao gồm 3 test mới trong `learning-adapter.spec.ts`, `mathcdt.spec.ts` và `teacher.spec.ts`.
- **Nhóm 4 — Nâng cấp chuẩn Chương 8 (HCAI) & Tùy biến** *(Đã triển khai)*:
  - Backend (`policy.py`): giải thích lý do `support_suggestion` gắn trực tiếp với tên kỹ năng `primary.name_vi` và phân biệt dựa trên lịch sử hay gợi ý ban đầu.
  - Frontend HCAI (`practice-workspace.tsx`, `provider.tsx`, `exercise-catalog.tsx`): bổ sung disclaimer calibrated trust, nút *Hủy chờ* yêu cầu AI đang xử lý (giữ nguyên câu hỏi), nút đánh giá *Hữu ích / Chưa rõ* kèm chuyển nhanh sang *"Yêu cầu giải thích dễ hiểu hơn"*, và nút *Ẩn / Hiện đề xuất* bài tập.
  - Tùy biến, Phím tắt & Đa mô thức (`preferences-context.tsx`, `sound.ts`, `globals.css`, `app-shell.tsx`): thêm hộp thoại *Tùy chỉnh hiển thị* (Sáng/Tối, Cỡ chữ Mặc định/Lớn, Âm thanh phản hồi Web Audio mặc định tắt), và phím tắt `/`, `Alt+N`, `Alt+T`, `?`.
  - **Kiểm chứng**: `.venv/bin/pytest server/src/modules/adaptation/tests/ server/src/modules/tutoring/tests/ -q` đạt **174/174**; `npm run typecheck` (thoát 0), `npm run build` (thoát 0), `npx playwright test` đạt **59/59** bài kiểm thử kích hoạt (2 bài trong `hydration.spec.ts` bỏ qua khi không đặt `PLAYWRIGHT_DEV=1`).
- **Đợt bổ sung `/exercises` (`feat/fe` rebase lên `main` @ `5cbc156`)** *(Đã triển khai)*:
  - Xem chi tiết tại [`HCI_Exercises_Catalog_Audit.md`](./HCI_Exercises_Catalog_Audit.md) (10/10 mục cải tiến Kiến trúc thông tin, Phân trang, Bộ lọc chéo + URL persistence, Độ khó/Kỹ năng, Bìa cố định theo nhóm toán, Cỡ chữ lớn, Phòng lỗi & HCAI trên `/exercises`; **37/37** Playwright specs liên quan đạt).
