# Đánh giá Nguyên tắc HCI trên Nhánh `main` & So sánh Phương án Hoàn thiện với Nhánh `feat/fe`

- **Nguồn lý thuyết chuẩn**: Giáo trình *Tương tác người - máy* (TS. Ngô Thị Duyên, Trường Đại học Công nghệ – ĐHQGHN, NXB ĐHQGHN — `Tương tác người - máy_NXB.pdf`, 373 trang).
- **Đối tượng đánh giá chính**: Mã nguồn Frontend (`web/`) trên nhánh `origin/main` tại commit `0b9f5d8` (*Merge pull request #8 from phantri2722/feat/teacher*).
- **Nhánh đối chiếu chuẩn**: Nhánh `feat/fe` tại commit `0c29cdf` (đã merge `origin/main` và hoàn thiện toàn bộ nâng cấp HCI thuần Frontend, không động vào Backend `server/`).
- **Quy ước đánh giá**:
  - ✅ **Đạt**: Đáp ứng rõ ràng, nhất quán trong mã nguồn và luồng sử dụng thực tế.
  - ⚠️ **Đạt một phần**: Đáp ứng ở luồng cơ bản nhưng còn thiếu sót hoặc mất đồng bộ ở một số màn hình/trạng thái.
  - ❌ **Chưa đạt**: Chưa hiện thực hoặc đang vi phạm đáng kể nguyên tắc HCI.

---

## Phần I. Hệ thống 23 Nguyên tắc HCI theo Giáo trình Chuẩn

Dựa trên cấu trúc của Giáo trình *Tương tác người - máy*, một hệ thống tương tác học tập có tích hợp AI và nhập liệu toán học nên tuân thủ **8 trụ cột / 23 nguyên tắc** sau:

1. **Tương phản màu chuẩn WCAG 2.2 AA** *(Ch.1, Mục 1.2.1.2, tr. 16)*: Văn bản thường đạt tối thiểu **4,5:1**; chữ cỡ lớn, viền điều khiển và vòng tiêu điểm đạt tối thiểu **3:1**.
2. **Không truyền tải thông tin chỉ bằng màu sắc** *(Ch.1, tr. 18; Ch.3, Mục 3.5.4.3, tr. 153)*: Kết hợp **Màu sắc + Biểu tượng + Nhãn chữ** để hỗ trợ người khiếm thị màu (~8% nam, ~1% nữ).
3. **Khả năng đọc văn bản (Typography & Legibility)** *(Ch.1, tr. 19–20)*: Đầy đủ dấu tiếng Việt, cỡ chữ tối thiểu dễ đọc ($\ge$ `12px` cho nhãn/chú thích, `14px–16px` cho nội dung chính), khoảng cách dòng thoáng.
4. **Năm quy luật tổ chức tri giác Gestalt** *(Ch.1, Mục 1.2.2.1, tr. 30)*: *Gần nhau (Proximity)*, *Giống nhau (Similarity)*, *Liền mạch (Continuity)*, *Đóng kín (Closure)*, *Hình – nền (Figure–Ground)*.
5. **Đặc trưng tiền chú ý & Chống mù bất chú ý** *(Ch.1, tr. 32–33)*: Mỗi màn hình làm rõ điểm nhấn trọng tâm và làm nổi bật cảnh báo lỗi/xác nhận ngay vùng chú ý.
6. **Định luật Fitts** *(Ch.1, Mục 1.2.1.5, tr. 26–28)*: $T = a + b\log_2(D/S + 1)$ — tăng vùng bấm $S$ cho tác vụ chính, giảm khoảng cách thao tác $D$ và tách khoảng cách giữa nút an toàn với nút xóa.
7. **Quy ước thiết bị trỏ & Bàn phím** *(Ch.2, Mục 2.2.2, tr. 71–79)*: Hỗ trợ phím tắt tự nhiên (`Enter`, `Shift+Enter`, `Escape`, phím mũi tên) và không chọn nhầm văn bản khi nhấp/nhấp đúp.
8. **Giới hạn trí nhớ làm việc ($7 \pm 2$) & Gộp nhóm (Chunking)** *(Ch.1, tr. 36–40)*: Không dàn trải quá nhiều trường/lựa chọn cùng lúc; dùng cơ chế tiết lộ tăng dần (*progressive disclosure*).
9. **Nhận biết hơn ghi nhớ (Recognition over Recall)** *(Ch.1, tr. 46; Nielsen #6, tr. 265)*: Hiển thị sẵn ngữ cảnh, tên gọi dễ hiểu và xem trước trực quan tại điểm thao tác.
10. **Cảm xúc & Động lực người dùng** *(Ch.1, Mục 1.2.3, tr. 52–55)*: Phản hồi sư phạm khích lệ (3 tầng cảm xúc của Norman), tôn trọng quyền tự chủ (Deci & Ryan).
11. **Thu hẹp Khoảng cách thực thi & đánh giá** *(Norman 7 giai đoạn, Ch.2, tr. 114–115)*: Người dùng biết ngay bấm vào đâu để làm và đọc được ngay phản hồi đúng từ hệ thống.
12. **Chuyển dịch Ngôn ngữ lõi sang Ngôn ngữ nhiệm vụ** *(Abowd & Beale, Ch.2, tr. 116–117; Nielsen #2, tr. 265)*: Không làm lộ slug CSDL, cú pháp nội bộ hay thông báo lỗi tiếng Anh thô ra giao diện người học/giảng viên.
13. **Tính hiển thị, Phản hồi & Dấu hiệu chỉ dẫn (Affordance / Signifier)** *(Ch.3, tr. 127–129)*: Thành phần bấm được phải có dấu hiệu nhận biết rõ (`cursor: pointer`, hiệu ứng hover/focus) và không khóa im lặng không rõ lý do.
14. **Tính nhất quán 3 cấp độ** *(Ch.3, tr. 130; Shneiderman #1, tr. 262; Nielsen #4, tr. 265)*: Nhất quán về **thị giác**, **thao tác** và **ngữ nghĩa** trên mọi trang.
15. **Trả lời 4 câu hỏi điều hướng cục bộ** *(Ch.3, Mục 3.4.2.1, tr. 135)*: *Tôi đang ở đâu? Làm gì ở đây? Xảy ra điều gì? Đã làm gì rồi?*
16. **Quy ước Web & Tránh trùng lặp điều hướng** *(Ch.5, Mục 5.3.2, tr. 258)*: Logo góc trái về trang chính, một thanh breadcrumb duy nhất và thống nhất từ vựng.
17. **Phòng tránh lỗi chế độ (Mode Error)** *(Ch.3, Mục 3.4.2.3, tr. 137)*: Phân biệt rõ chế độ đang sửa bước cũ, hỏi tiếp phản hồi cũ hay xung đột dữ liệu.
18. **Phòng ngừa lỗi thực thi (Slips) & nhận thức (Mistakes)** *(Ch.3, tr. 132–133; Dix, tr. 252; Shneiderman #5, tr. 262)*: Tách nút nguy hiểm, xác nhận thao tác không thể hoàn tác, cảnh báo mất bản nháp.
19. **Nhận biết, chẩn đoán và phục hồi lỗi** *(Dix, tr. 251; Nielsen #9, tr. 265)*: Lỗi cụ thể bằng tiếng Việt tự nhiên, bảo toàn bản nháp chưa lưu và hỗ trợ thử lại.
20. **Thiết kế đối thoại có điểm kết thúc rõ ràng (Closure)** *(Shneiderman #4, tr. 262; Ch.7, tr. 320–321)*: Khi hoàn thành bài, khép kín luồng nhập chính và dẫn dắt sang bài tiếp theo.
21. **Thiết kế bao trùm & Vùng chạm đạt chuẩn** *(Ch.3, Mục 3.5.1, tr. 142–143)*: Responsive không tràn ngang (`1320px / 768px / 390px`), vùng chạm đạt chuẩn ($\ge$ `24×24 CSS px` theo WCAG 2.2; tối ưu cảm ứng).
22. **WCAG POUR & Công nghệ hỗ trợ (AT)** *(Ch.3, tr. 147–150)*: Thứ tự DOM khớp thứ tự hiển thị, `:focus-visible` rõ nét ($\ge$ `3:1`), `skip-link`, `role="alert"` / `aria-live`, `prefers-reduced-motion`.
23. **Tương tác Người – AI (Human-AI Interaction)** *(Ch.8, Mục 8.4, tr. 349–352)*: Minh bạch ngữ cảnh bước đang hỏi, người dùng chủ động chọn mức giàn giáo sư phạm, không bị chặn việc chính khi AI lỗi.

---

## Phần II. Review Chi tiết Implementation trên Nhánh `main` (`0b9f5d8`)

### 1. Design Critique Tổng quan Nhánh `main`
- **Ấn tượng ban đầu (Quy tắc 2 giây)**: Nhánh `main` đã có khung sản phẩm tương đối đầy đủ cho cả học sinh (`/exercises`, `/practice/[id]`, `/history`) và giảng viên (`/teacher` vừa gộp từ PR #8), dùng bảng màu tối giản rõ bố cục 2 cột. Tuy nhiên, nếu xét chặt chẽ theo giáo trình HCI và kiểm tra thực tế từng màn hình, nhánh `main` còn **4 điểm gãy nghiêm trọng (Critical)** và nhiều mảnh ghép thiếu nhất quán giữa phần cũ với phần `/teacher` mới hợp nhất.
- **Tổng hợp mức độ bao phủ trên `main` (23 nguyên tắc)**:
  - ✅ **Đạt**: **6 / 23** (*26,1%*) — (#2, #4, #10, #15, #17, #23)
  - ⚠️ **Đạt một phần**: **13 / 23** (*56,5%*) — (#3, #5, #7, #8, #9, #11, #13, #14, #16, #18, #19, #20, #22)
  - ❌ **Chưa đạt**: **4 / 23** (*17,4%*) — (#1, #6, #12, #21)

### 2. Bảng Đánh giá Từng Nguyên tắc trên Nhánh `main` (`0b9f5d8`)

| # | Nguyên tắc HCI | Trạng thái trên `main` | Đánh giá & Minh chứng Thực tế trên Codebase `origin/main` |
| :-: | :--- | :---: | :--- |
| 1 | **Tương phản màu WCAG 2.2 AA** | ❌ **Chưa đạt** | `globals.css` dùng `--color-neutral-60: #9e9e9e` (đạt **2,68:1** trên nền trắng, trượt 4,5:1), `--color-neutral-70: #757575` trên `#f6f6f7` (**4,27:1**), `.ui-tag[data-tone="warning"]` (`#b7a819` trên `#fffadc` chỉ **2,31:1**), viền control `#c2c2c2` (**1,78:1**) và `#e0e0e0` (**1,32:1**) đều dưới chuẩn 3:1. Riêng `teacher-workspace.css` tham chiếu nhầm `--neutral-90`, `--neutral-70`, `--neutral-30` không tồn tại trong `globals.css`. |
| 2 | **Dư thừa thông tin (Không chỉ màu)** | ✅ **Đạt** | Các trạng thái bước (`FeedbackIcon` + chữ + màu) và thẻ trạng thái (`StatusTag`) đều truyền tải đồng thời màu sắc, biểu tượng và nhãn chữ. |
| 3 | **Khả năng đọc (Typography)** | ⚠️ **Đạt một phần** | Font `Be Vietnam Pro` self-hosted 4 trọng lượng đủ dấu tiếng Việt, nhưng hàng loạt nhãn phụ ở `auth.css`, `app-shell.css`, `exercise-catalog.css`, `practice-workspace.css` và `teacher-workspace.tsx` dùng `9px`, `10px`, `11px`, `text-[11px]` — dưới ngưỡng đọc `12px`. |
| 4 | **5 Quy luật Gestalt** | ✅ **Đạt** | Tách 2 cột làm bài / trợ giảng, nhóm thẻ bài tập và khung đề bài nền chấm tạo Phân tách Hình–Nền rõ ràng (dù đường viền `#ededed` hơi mờ). |
| 5 | **Tiền chú ý & Chống mù bất chú ý** | ⚠️ **Đạt một phần** | Có hộp hoàn thành và khung lỗi API, nhưng `MathStepInput` (`math-step-input.tsx`) chỉ dùng viền mỏng `border-neutral-30 px-3 py-2 text-base` chưa nổi bật làm điểm nhập chính; cảnh báo thiếu ô `{incomplete && <p role="alert">...}` là dòng chữ trơn dễ bị bỏ qua. |
| 6 | **Định luật Fitts** | ❌ **Chưa đạt** | Trên `/exercises`, toàn thẻ `.exercise-tile` và thẻ bài giảng viên giao không bấm được — người dùng phải rê chuột vào đúng nút/chữ nhỏ (*"Bắt đầu"*, *"Tiếp tục"*); `.practice-icon-button` chỉ `28×28px`; `.ui-button` mặc định `min-height: 28px`; `.teacher-chip button` và `.practice-followup button` chưa đảm bảo vùng bấm. |
| 7 | **Quy ước chuột & bàn phím** | ⚠️ **Đạt một phần** | Đã hỗ trợ `Enter`, `Shift+Enter`, `Escape` của `Modal`, phím mũi tên MathLive, nhưng bìa và tiêu đề `.exercise-tile` thiếu `user-select: none` dễ bôi đen nhầm chữ khi nhấp/nhấp đúp; thẻ bài giao thiếu cơ chế mở từ toàn thẻ. |
| 8 | **Trí nhớ làm việc ($7 \pm 2$) & Chunking** | ⚠️ **Đạt một phần** | `exercise-author-form.tsx` đổ phẳng 8 trường (*Dạng toán, Mã bài tập, Đề bài bằng lời, Biểu thức, Xem trước, Kỹ năng, Độ khó, Ngân hàng chung*) trên cùng một màn hình; `#practice-parent-exchange` luôn hiện dù danh sách hỏi tiếp rỗng. |
| 9 | **Nhận biết hơn ghi nhớ** | ⚠️ **Đạt một phần** | Đã có nút *Xem trước STACK* và khung ngữ cảnh Trợ giảng, nhưng danh sách bài ở `/teacher` và nhiều bài ở `/exercises` hiển thị mã thô `linear-distribute`, `stack-quad-irrational` làm người dùng phải đoán nội dung bài từ mã. |
| 10 | **Cảm xúc & Động lực** | ✅ **Đạt** | Thông điệp hướng dẫn tích cực (*"Không cần vội"*, *"Mỗi phép biến đổi là một bước tiến"*), ghi nhận hoàn thành không cần gia sư. |
| 11 | **Khoảng cách thực thi & đánh giá** | ⚠️ **Đạt một phần** | Luồng làm bài học sinh phản hồi trạng thái lưu rõ, nhưng trên `/teacher`: (a) `teacher-workspace.tsx` kiểm tra `Boolean(student.verified_at)` trong khi Backend trả `verified: boolean`, khiến **mọi học sinh bị hiển thị là chưa xác thực và khóa checkbox**; (b) nút giao bài `disabled` im lặng khi chưa chọn học sinh. |
| 12 | **Ngôn ngữ lõi -> Ngôn ngữ nhiệm vụ** | ❌ **Chưa đạt** | (a) `adapter.ts` chỉ Việt hóa **4/170** bài seed (`PT01`–`PT04`), **166 bài** còn lại hiện tên thô như `Bài tập stack-quad-irrational` hoặc `custom-equation-...`; (b) `teacher-workspace.tsx` phần *Chọn từ ngân hàng* hiện `{item.key}`, phần *Bài đã giao* & thẻ bài giao học sinh thiếu tên bài tiếng Việt; (c) `client.ts` thiếu `translateApiMessage()` nên lỗi STACK/Backend trả về **nguyên tiếng Anh** (`"Write * between factors..."`); (d) `maxima.ts` chưa render $\binom{n}{k}$ cho `binomial`/`C`, $\log_b(x)$ cho `logbase`, `gcd`, `lcm`, `union`, `intersection`; ô nhập bước vẫn ghi chữ `"Maxima"`. |
| 13 | **Hiển thị, Phản hồi & Signifier** | ⚠️ **Đạt một phần** | Thẻ bài tập không có `cursor: pointer` hay hiệu ứng hover nâng viền; bài đã hoàn thành nhưng đang luyện lại chỉ hiện mỗi nhãn `"Đang làm"` dễ gây hiểu nhầm mất kết quả cũ; nút *Giao bài* khóa im lặng khi chưa chọn học sinh. |
| 14 | **Tính nhất quán 3 cấp độ** | ⚠️ **Đạt một phần** | Trên `/practice/[id]`, phần giải dùng KaTeX (`<MaximaMath>`) nhưng ngữ cảnh Trợ giảng, chuỗi ví dụ `worked_sequences` và *Lịch sử bước* lại hiện chuỗi ASCII thô (`displayMathVariables`); trang `/teacher` dùng hệ biến CSS lỗi (`--neutral-*`), viền và checkbox Tailwind lệch khỏi `.ui-*`. |
| 15 | **4 câu hỏi điều hướng cục bộ** | ✅ **Đạt** | Thanh điều hướng dùng `aria-current="page"`, có tiêu đề trang, trạng thái bài làm và đường dẫn rõ. |
| 16 | **Quy ước Web & Tránh trùng điều hướng** | ⚠️ **Đạt một phần** | Logo về `/exercises` đúng chuẩn, nhưng trang `/practice/[id]` hiện **2 thanh breadcrumb trùng nhau** (`AppShell` ở topbar và `.practice-breadcrumb` ngay bên dưới). |
| 17 | **Kiểm soát chế độ (Mode Error)** | ✅ **Đạt** | Đã có `.is-editing` + nhắc nhở đang sửa nháp, banner xung đột `409`, banner `.practice-followup` khi hỏi tiếp phản hồi cũ. |
| 18 | **Phòng ngừa lỗi (Slips / Mistakes)** | ⚠️ **Đạt một phần** | Có modal xác nhận xóa và cảnh báo `beforeunload`, nhưng hai nút sửa/xóa bước `.practice-icon-button` chỉ `28×28px` cách nhau `2px` (`gap: 2px`), nút xóa không chuyển tông đỏ cảnh báo khi hover -> dễ bấm nhầm xóa bước. |
| 19 | **Chẩn đoán & Phục hồi lỗi** | ⚠️ **Đạt một phần** | Đã giữ bản nháp và idempotency key khi lỗi mạng/409, nhưng vì chưa dịch lỗi STACK/Backend ở `client.ts` nên thông báo chẩn đoán cú pháp toàn bộ là **tiếng Anh**, gây khó khăn lớn cho học sinh và giảng viên. |
| 20 | **Điểm kết thúc rõ ràng (Closure)** | ⚠️ **Đạt một phần** | Khi `attempt.completed === true`, hộp chúc mừng hiện ra nhưng ô nhập *"Bước tiếp theo của bạn"* vẫn mở ngay phía dưới như chưa kết thúc bài (người dùng dễ tưởng hệ thống chưa ghi nhận xong bài). |
| 21 | **Thiết kế bao trùm & Vùng chạm** | ❌ **Chưa đạt** | Nhiều control nhỏ hơn chuẩn tối thiểu `24×24 CSS px`: `.ui-checkbox`/`.ui-radio` `16px`, `.ui-toggle` `32×19px`, `.ui-button` `28px`, `.practice-icon-button` `28×28px` (không tăng lên `40×40px` trên mobile), `.teacher-chip button` không có min-size; chưa có bộ test E2E bảo vệ luồng `/teacher` và responsive `/teacher`. |
| 22 | **WCAG POUR & Công nghệ hỗ trợ** | ⚠️ **Đạt một phần** | Có `lang="vi"`, `.skip-link`, `Modal` focus trap và `prefers-reduced-motion`, nhưng: (a) `auth-pages.tsx` đặt `<aside>` trước `<main>` trong DOM rồi dùng CSS `grid-column` đảo ngược trái–phải, làm thứ tự `Tab` và screen reader đi ngược; (b) `.ui-button` / `.ui-checkbox` / `.field` tắt `outline` và dùng `box-shadow` nhạt `#e4e4e7` thiếu tương phản focus ring. |
| 23 | **Tương tác Người – AI (HAI)** | ✅ **Đạt** | Người học chủ động chọn 4 mức hỗ trợ, tự do nhận/bỏ gợi ý thích nghi, vẫn giải toán được khi AI lỗi và được thông báo quyền riêng tư rõ ràng (chỉ cần gộp gọn control và hiển thị KaTeX trong khung chat). |

---

## Phần III. So sánh Trực diện: Nhánh `main` (`0b9f5d8`) vs Nhánh `feat/fe` (`0c29cdf`)

| Tiêu chí / Nhóm nguyên tắc | Nhánh `main` (`0b9f5d8`) | Nhánh `feat/fe` (`0c29cdf`) | Tệp thay đổi chính |
| :--- | :--- | :--- | :--- |
| **Tổng điểm phủ HCI** | **6/23 Đạt**, **13/23 Một phần**, **4/23 Chưa đạt** | **23/23 Đạt (100%)** | Tổng 20 file trong `web/` (+910 / -454 dòng) |
| **Lỗi chức năng & Dữ liệu `/teacher`** | Check `student.verified_at` -> mọi học sinh bị coi là *Chưa xác thực email*, khóa giao bài | Check `student.verified ?? student.verified_at` -> nhận đúng học sinh đã xác thực | `teacher-workspace.tsx` |
| **Việt hóa tên bài & 170 bài seed** | Chỉ map 4/170 bài (`PT01`–`PT04`); *Chọn từ ngân hàng* hiện `{item.key}`; *Bài đã giao* và thẻ học sinh thiếu tên bài; mã `custom-*` hiện thô | `resolveExerciseTitle()` phủ **170/170** bài seed + định dạng `custom-*` thành *"Bài tập tự tạo · <Dạng toán>"*; hiển thị đầy đủ trên `/exercises` và `/teacher` | `adapter.ts`, `index.ts`, `teacher-workspace.tsx`, `exercise-catalog.tsx` |
| **Dịch lỗi STACK & Backend** | Lỗi validation/STACK hiển thị nguyên tiếng Anh (*"Write \* between factors..."*, *"The equation is already in solved form"*, ...) | `translateApiMessage()` dịch >30 mẫu lỗi chính xác & regex tham số sang tiếng Việt cho cả `/practice` và `/teacher` | `client.ts`, `exercise-author-form.tsx` |
| **Render toán học KaTeX** | Khung Trợ giảng, *Lịch sử bước* và `worked_sequences` in text thô; thiếu `binomial`/`C`, `logbase`, `gcd`, `lcm`, `union`, `intersection` | Đồng bộ `<MaximaMath>` ở tất cả bề mặt; `maxima.ts` bổ sung đầy đủ $\binom{n}{k}$, $\log_b(x)$, $\gcd$, $\operatorname{lcm}$, $\cup$, $\cap$, $\setminus$ | `maxima.ts`, `practice-workspace.tsx` |
| **Tương phản WCAG 2.2 AA & CSS Token** | `--color-neutral-60` 2,68:1, `--color-neutral-70` 4,27:1, warning 2,31:1, viền 1,32–1,78:1; `teacher-workspace.css` sai biến `--neutral-*` | Nâng chuẩn `--color-neutral-60` (`#63636c`, 5,95:1), `--color-neutral-70` (`#52525b`, 7,16:1), warning (`#734900`, 7,17:1), viền (`#878792`, 3,55:1); sửa hết token ở `teacher-workspace.css` | `globals.css`, `colors.ts`, `teacher-workspace.css`, `auth.css`, `exercise-catalog.css`, `practice-workspace.css` |
| **Cỡ chữ & Độ rõ ràng** | Nhiều chữ phụ `9px`, `10px`, `11px`, `text-[11px]` | Nâng toàn bộ text nhỏ nhất lên $\ge$ `12px`; đồng bộ typography nhãn *Cách giải thích* bằng *Mức trợ giúp* | `auth.css`, `app-shell.css`, `exercise-catalog.css`, `practice-workspace.css`, `teacher-workspace.tsx` |
| **Định luật Fitts & Vùng chạm** | Chỉ bấm được nút chữ nhỏ trên thẻ; nút icon `28×28px` (`gap: 2px`), nút `28px`, checkbox `16px`, toggle `32×19px` | Stretched click toàn thẻ `.exercise-tile` & `.catalog-assigned-card`; `.practice-icon-button` `34×34px` (`gap: 6px`, hover danger rõ; `40×40px` trên mobile); `.ui-checkbox` `18px`, `.ui-toggle` `38×24px`, chip button `24×24px` | `globals.css`, `exercise-catalog.css`, `exercise-catalog.tsx`, `practice-workspace.css`, `teacher-workspace.css` |
| **Chunking ($7 \pm 2$) & Khép kín (Closure)** | Form `/teacher` dàn 8 trường phẳng; ô nhập bước mở sẵn dù đã hoàn thành bài; dropdown `#practice-parent-exchange` hiện cả khi rỗng | Gom 4 tùy chọn phụ vào `<details>` có tóm tắt động; ẩn ô nhập mới khi hoàn thành (mở lại qua *+ Thử thêm cách biến đổi khác*); ẩn dropdown khi chưa có phản hồi; gộp gọn điều khiển Trợ giảng | `exercise-author-form.tsx`, `practice-workspace.tsx`, `practice-workspace.css` |
| **Điều hướng, Thứ tự DOM & Focus** | Trùng 2 breadcrumb ở `/practice/[id]`; DOM `AuthFrame` ngược chiều hiển thị; focus ring bị xóa `outline` | Gỡ breadcrumb trùng; đưa `<main>` lên trước `<aside>` trong DOM khớp trái–phải; dùng `:focus-visible` `2px solid #18181b` + ring `3–4px` | `practice-workspace.tsx`, `auth-pages.tsx`, `auth.css`, `globals.css` |
| **Kiểm thử E2E chống hồi quy** | Chưa có test cho `/teacher`, dịch lỗi tiếng Việt, thẻ bài giao hoặc mã `custom-*` | Thêm `teacher.spec.ts` (touch targets, verified student, lỗi tiếng Việt, bank picker, responsive `1320/768/390px`, click toàn thẻ bài giao) & mở rộng `learning-adapter.spec.ts` (**49/49 pass**) | `teacher.spec.ts`, `learning-adapter.spec.ts` |

---

