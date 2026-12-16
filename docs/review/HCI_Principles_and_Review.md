# Nguyên tắc Tương tác Người – Máy (HCI) & Đánh giá Mức độ Đáp ứng của MathCDT

> [!NOTE]
> Tài liệu này ghi nhận kết quả đánh giá tại nhánh `feat/fe` (commit `0c29cdf`). Để xem báo cáo đối chiếu chặt chẽ mới nhất trên nhánh `main` (commit `9c4f0cb`) theo giáo trình *Tương tác người – máy*, xem [`HCI_Textbook_Audit.md`](./HCI_Textbook_Audit.md).

- **Nguồn lý thuyết chuẩn**: Giáo trình *Tương tác người - máy* (TS. Ngô Thị Duyên, Trường Đại học Công nghệ – ĐHQGHN, NXB ĐHQGHN — `Tương tác người - máy_NXB.pdf`, 373 trang).
- **Phạm vi đánh giá Implementation**: Mã nguồn Frontend hiện tại trên nhánh `feat/fe` (tới commit `0c29cdf`, bao gồm các bản sửa PR #7, PR #8 `/teacher`, 5 commit cải tiến HCI `d2a9acf` -> `a8d4669`, 4 gói hoàn thiện `f511490` -> `2d4a53e`, đồng bộ typography nhãn Trợ giảng `58a2350`, và Việt hóa trọn vẹn chọn bài từ ngân hàng/bài giao/mã tự tạo `0c29cdf`).
- **Quy ước trạng thái đánh giá**:
  - ✅ **Đạt**: Đã được hiện thực rõ ràng, nhất quán và kiểm chứng trên mã nguồn/kiểm thử.
  - ⚠️ **Đạt một phần**: Đã đáp ứng ở các luồng chính nhưng còn thiếu sót ở một số màn hình phụ (ví dụ trang `/teacher` mới gộp từ PR #8) hoặc chi tiết nhỏ.
  - ❌ **Chưa đạt**: Chưa được hiện thực hoặc đang vi phạm nguyên tắc.

---

## Phần I. Hệ thống Nguyên tắc HCI một hệ thống tương tác nên tuân theo

Dựa trên cấu trúc của Giáo trình *Tương tác người - máy*, các nguyên tắc thiết kế hệ thống tương tác được hệ thống hóa thành **8 trụ cột** từ yếu tố con người, mô hình tương tác đến khả năng tiếp cận và tương tác Người – AI:

### 1. Yếu tố Thị giác, Đọc hiểu & Tri giác (Chương 1, Mục 1.2.1.2 & 1.2.2.1)
1. **Độ tương phản màu chuẩn WCAG 2.2 AA** (*Mục 1.2.1.2, tr. 16*): Văn bản thường đạt tối thiểu **4,5:1**; chữ cỡ lớn và thành phần giao diện/viền điều khiển/vòng tiêu điểm đạt tối thiểu **3:1**.
2. **Không truyền tải thông tin chỉ bằng màu sắc** (*Mục 1.2.1.2, tr. 18; Mẫu dư thừa thông tin, Mục 3.5.4.3, tr. 153*): Do khoảng ~8% nam giới và ~1% nữ giới gặp rối loạn thị giác màu (đỏ–lục), trạng thái hệ thống phải kết hợp **Màu sắc + Biểu tượng + Nhãn chữ**.
3. **Khả năng đọc văn bản (Typography & Legibility)** (*Mục 1.2.1.2, tr. 19–20*): Hỗ trợ đầy đủ dấu tiếng Việt, cỡ chữ tối thiểu dễ đọc ($\ge$ `12px` cho chú thích, `14px–16px` cho nội dung chính), khoảng cách dòng hợp lý, tránh lạm dụng `ALL CAPS` kéo dài.
4. **Năm quy luật tổ chức tri giác Gestalt** (*Mục 1.2.2.1, tr. 30*): *Gần nhau (Proximity)*, *Giống nhau (Similarity)*, *Liền mạch (Continuity)*, *Đóng kín (Closure)*, *Hình – nền (Figure–Ground)*.
5. **Đặc trưng tiền chú ý & Chống mù biến đổi / mù bất chú ý** (*Mục 1.2.2.1, tr. 32–33*): Mỗi màn hình cần một điểm nhấn thị giác chính gắn với mục tiêu trọng tâm; tín hiệu cảnh báo/lỗi/trạng thái thay đổi phải đủ nổi bật ngay trong vùng chú ý.

### 2. Vận động, Điều khiển & Định luật Fitts (Chương 1, Mục 1.2.1.5 & Chương 2, Mục 2.2.2)
6. **Định luật Fitts** (*Mục 1.2.1.5, tr. 26–28*): Thời gian định vị mục tiêu tuân theo $T = a + b\log_2(D/S + 1)$. Cần tăng kích thước vùng bấm $S$ cho hành động chính, giảm khoảng cách $D$ tới điểm thao tác thường xuyên và giãn cách hợp lý giữa các nút gần nhau.
7. **Quy ước thiết bị trỏ & Bàn phím** (*Mục 2.2.2.1, tr. 71; Mục 2.2.2.4, tr. 75; Mục 2.2.2.7, tr. 79*): Hỗ trợ nhấp/nhấp đúp tự nhiên, vùng chạm đủ lớn trên màn hình cảm ứng, điều hướng bàn phím mượt mà (phím mũi tên, `Enter`, `Escape`, `Tab`).

### 3. Nhận thức, Trí nhớ làm việc & Giảm tải nhận thức (Chương 1, Mục 1.2.2.2–1.2.2.3 & Chương 3, Mục 3.3.1)
8. **Giới hạn trí nhớ làm việc ($7 \pm 2$) & Gộp nhóm (Chunking)** (*Mục 1.2.2.3, tr. 36–40*): Không nhồi nhét quá nhiều lựa chọn, bộ lọc hoặc cụm thông tin rời rạc trên cùng một khung nhìn; gom nhóm logic và tiết lộ thông tin theo ngữ cảnh (*progressive disclosure*).
9. **Nhận biết hơn ghi nhớ (Recognition over Recall)** (*Mục 1.2.2.3, tr. 46; Nielsen #6, tr. 265*): Hiển thị sẵn trạng thái, ngữ cảnh đang chọn, hướng dẫn nhập liệu và các lựa chọn ngay tại điểm tương tác.
10. **Cảm xúc & Động lực người dùng** (*Mục 1.2.3, tr. 52–55*): Đáp ứng 3 tầng cảm xúc của Norman (*Cảm tính – Hành vi – Phản tư*) và nuôi dưỡng cảm giác tự chủ, kiểm soát (Thuyết Tự quyết Deci & Ryan; Mô hình TAM).

### 4. Khung tương tác, Mô hình tinh thần & Ngôn ngữ nhiệm vụ (Chương 2, Mục 2.8 & Chương 3, Mục 3.2)
11. **Thu hẹp Khoảng cách thực thi & Khoảng cách đánh giá** (*Mô hình 7 giai đoạn của Norman, Mục 2.8.2, tr. 114–115*): Người dùng biết ngay phải bấm/nhập vào đâu để hành động và đọc được ngay kết quả hệ thống sau khi thực hiện.
12. **Chuyển dịch Ngôn ngữ lõi sang Ngôn ngữ nhiệm vụ** (*Khung Abowd & Beale, Mục 2.8.3, tr. 116–117; Nielsen #2, tr. 265*): Không để lộ mã kỹ thuật nội bộ (slug CSDL, cú pháp máy, mã lỗi thô) ra giao diện người học; dùng thuật ngữ và ký hiệu toán học tự nhiên.
13. **Tính hiển thị, Phản hồi, Ánh xạ & Dấu hiệu chỉ dẫn (Affordance / Signifier)** (*Mục 3.2.1–3.2.2, tr. 127–129*): Mọi đối tượng có vẻ bấm được phải thực sự bấm được; trạng thái đồng bộ/tải/lưu phải phản hồi tức thì.
14. **Tính nhất quán 3 cấp độ** (*Mục 3.2.4, tr. 130; Shneiderman #1, tr. 262; Nielsen #4, tr. 265*): Nhất quán về **thị giác** (màu, bo góc, kiểu hiển thị công thức), **thao tác** (cách bấm, phím tắt) và **ngữ nghĩa** (nhãn trạng thái không mâu thuẫn nhau).

### 5. Kiến trúc thông tin, Điều hướng & Kiểm soát chế độ (Chương 3, Mục 3.4 & Chương 5, Mục 5.3.2)
15. **Trả lời 4 câu hỏi điều hướng cục bộ** (*Mục 3.4.2.1, tr. 135*): *Tôi đang ở đâu? Tôi có thể làm gì ở đây? Nếu thực hiện điều gì xảy ra? Tôi đã làm gì rồi?*
16. **Tuân thủ quy ước Web & Tránh trùng lặp điều hướng** (*Mục 5.3.2, tr. 258*): Logo góc trái dẫn về trang chính, thanh điều hướng rõ vị trí hiện tại, một thanh breadcrumb duy nhất và thống nhất từ vựng.
17. **Phòng tránh lỗi chế độ (Mode Error)** (*Mục 3.4.2.3, tr. 137*): Khi chuyển chế độ (ví dụ đang sửa bước cũ, đang hỏi tiếp một phản hồi, đang xem bản nháp), giao diện phải báo rõ chế độ hiện hành.

### 6. Phòng ngừa lỗi, Phục hồi & Khép kín thao tác (Chương 3, Mục 3.3.2; Chương 5, Mục 5.2 & 5.4; Chương 7, Mục 7.2.3.2)
18. **Phòng ngừa lỗi thực thi (Slips) & lỗi nhận thức (Mistakes)** (*Mục 3.3.2, tr. 132–133; Shneiderman #5, tr. 262; Nielsen #5, tr. 265*): Tách khoảng cách các nút nguy hiểm (như Xóa), xác nhận trước khi thực hiện thao tác không thể hoàn tác (*Nguyên tắc công sức tương xứng, Dix, tr. 252*).
19. **Hỗ trợ nhận biết, chẩn đoán và phục hồi lỗi** (*Dix Mục 5.2.3.2, tr. 251; Nielsen #9, tr. 265*): Thông báo lỗi cụ thể bằng tiếng Việt tự nhiên, bảo toàn dữ liệu bản nháp chưa lưu và cung cấp nút thử lại/đồng bộ rõ ràng.
20. **Thiết kế đối thoại có điểm kết thúc rõ ràng (Closure)** (*Shneiderman #4, tr. 262; Mục 7.2.3.2, tr. 320–321*): Khi hoàn thành nhiệm vụ, hệ thống phải khép kín luồng nhập liệu chính, ghi nhận thành quả và gợi ý bước tiếp theo.

### 7. Thiết kế Bao trùm & Khả năng Tiếp cận (Chương 3, Mục 3.5)
21. **7 nguyên tắc Thiết kế Bao trùm** (*Mục 3.5.1, tr. 142–143*): Công bằng, linh hoạt, đơn giản trực quan, thông tin dễ nhận biết, dung sai lỗi, **nỗ lực thể chất thấp** và **kích thước vùng chạm đạt chuẩn** (tối thiểu `24×24 CSS px` theo WCAG 2.2, khuyến nghị `44×44 pt` cho cảm ứng).
22. **4 nguyên tắc WCAG (POUR) & Công nghệ hỗ trợ (AT)** (*Mục 3.5.3–3.5.4, tr. 147–150*): Có thể nhận biết, có thể thao tác bằng bàn phím (vòng `:focus-visible` rõ ràng, thứ tự DOM khớp thứ tự thị giác), dễ hiểu, và tương thích trình đọc màn hình (`lang="vi"`, `skip-link`, `role="alert"` / `aria-live`, landmark ARIA không trùng nhãn, hỗ trợ `prefers-reduced-motion`).

### 8. Tương tác Người – AI (Human-AI Interaction – Chương 8, Mục 8.4)
23. **Minh bạch năng lực, Duy trì ngữ cảnh & Quyền kiểm soát của con người** (*Mục 8.4.1–8.4.4, tr. 349–352; Amershi et al., 2019*): Làm rõ AI đang trao đổi về bước nào, cho phép người dùng chủ động chọn mức độ hỗ trợ (giàn giáo sư phạm), chấp nhận hoặc từ chối gợi ý thích nghi, và vẫn làm việc bình thường khi AI tạm gián đoạn.

---

## Phần II. Design Critique & Review Mức độ Đáp ứng của Implementation Hiện tại

### Tổng quan (Overall Impression – Quy tắc 2 giây)
Sau loạt cải tiến HCI ban đầu (`d2a9acf` -> `a8d4669`), hợp nhất PR #8 (`dd9acf1`), 4 gói hoàn thiện (`f511490` -> `2d4a53e`) và 2 bản tinh chỉnh Việt hóa/typography cuối (`58a2350` -> `0c29cdf`), toàn bộ giao diện học sinh (`/login`, `/exercises`, `/practice/[id]`, `/history`) và không gian giảng viên (`/teacher`) đều đạt **độ tương phản WCAG 2.2 AA, tính nhất quán hệ thống thiết kế, vùng chạm tối ưu theo Định luật Fitts, giảm tải nhận thức $7 \pm 2$ và khả năng tiếp cận toàn diện**.

- **Tổng hợp mức độ bao phủ (23 nguyên tắc)**: **23 / 23 Đạt (✅ — 100%)** · **0 Đạt một phần (⚠️)** · **0 Chưa đạt (❌)**.

---

### Bảng Review Chi tiết Implementation theo 23 Nguyên tắc HCI

| # | Nguyên tắc HCI (Giáo trình) | Trạng thái | Minh chứng trong Implementation (`feat/fe` @ `0c29cdf`) | Ghi chú |
| :-: | :--- | :---: | :--- | :--- |
| 1 | **Tương phản màu WCAG 2.2 AA** *(tr. 16)* | ✅ **Đạt** | Đã nâng toàn bộ token ở `globals.css` (`--color-neutral-60: #63636c` ~5,9:1, `--color-neutral-50: #878792` ~3,6:1, tông `warning` `#734900` trên `#fef5d4` ~6,9:1), chuẩn hóa `var(--color-neutral-*)` trong `teacher-workspace.css` và nâng toàn bộ viền input/select/card trên `/teacher` + `/exercises` lên `border-neutral-50` / `border-neutral-40`. | Đạt cả luồng học sinh và giảng viên. |
| 2 | **Dư thừa thông tin – Không chỉ dùng màu** *(tr. 18, 153)* | ✅ **Đạt** | `FeedbackIcon` + nhãn chữ tiếng Việt + màu ngữ nghĩa trên mọi trạng thái bước (`Hợp lệ`, `Chưa tương đương`, `Đáp án cuối`, `Chưa hỗ trợ`) tại `practice-workspace.tsx` và các thẻ trạng thái trên `/exercises`, `/history`, `/teacher`. | Đạt tốt cho người rối loạn sắc giác đỏ–lục. |
| 3 | **Khả năng đọc văn bản (Typography)** *(tr. 19–20)* | ✅ **Đạt** | Self-hosted `Be Vietnam Pro` đủ 4 trọng lượng (`400–700`, kiểm chứng bằng `typography.spec.ts`), toàn bộ văn bản phụ trên cả luồng học sinh, `/history` và `/teacher` đã nâng lên tối thiểu `12px` (`text-xs`), placeholder đồng nhất font/cỡ chữ. | Đọc rõ tiếng Việt có dấu trên mọi màn hình. |
| 4 | **5 Quy luật Gestalt** *(tr. 30)* | ✅ **Đạt** | Nhóm thẻ bài tập (`.exercise-tile`, `.catalog-assigned-card`), tách cột lời giải vs cột Trợ giảng (`.practice-columns`), nền lưới chấm nhẹ tạo phân tách Hình–Nền rõ cho khung đề bài (`.practice-original`) và bìa công thức (`.exercise-cover`). | Bố cục 2 cột rõ ràng, chuyển 1 cột mượt ở `< 960px`. |
| 5 | **Tiền chú ý & Chống mù bất chú ý** *(tr. 32–33)* | ✅ **Đạt** | Ô nhập công thức `MathStepInput` gắn `.practice-equation-editor` (`min-height: 64px`, `font-size: 22px`, viền `1.5px`), cảnh báo thiếu ô `.practice-input-alert` có nền đỏ nhạt + chữ đậm; hộp hoàn thành `.practice-complete` nổi bật. | Đạt tốt trên luồng luyện tập. |
| 6 | **Định luật Fitts** *(tr. 26–28)* | ✅ **Đạt** | Toàn bộ thẻ `.exercise-tile` và `.catalog-assigned-card` mở rộng vùng bấm toàn thẻ bằng `::after` stretched-action; `.practice-icon-button` đạt `34×34px` (`gap: 6px`) và `40×40px` trên mobile/tablet (`<= 768px`); `.practice-followup button` đạt `26×26px`; `.teacher-chip button` đạt tối thiểu `24×24px`. | Vùng chạm được kiểm chứng bằng `teacher.spec.ts`. |
| 7 | **Quy ước chuột & bàn phím** *(tr. 71, 79)* | ✅ **Đạt** | `Enter` gửi bước / gửi câu hỏi, `Shift+Enter` xuống dòng, `Escape` đóng modal và trả focus về nút mở (`dialog.tsx`), `user-select: none` trên cover/tiêu đề thẻ bài tập tránh bôi đen chữ khi nhấp đúp; MathLive hỗ trợ phím mũi tên trong phân số/căn. | Đạt tốt. |
| 8 | **Giới hạn trí nhớ làm việc & Chunking** *(tr. 36–40)* | ✅ **Đạt** | Ẩn dropdown `#practice-parent-exchange` khi chưa có phản hồi để hỏi tiếp; gộp gọn hàng *Cách giải thích* trong `.practice-tutor-controls` và đồng bộ cỡ chữ/trọng lượng nhãn với *Mức trợ giúp*; form soạn bài `exercise-author-form.tsx` giữ 3 nhóm cốt lõi ở trên và gom 4 tùy chọn phụ (*Mã bài*, *Kỹ năng*, *Độ khó*, *Ngân hàng chung*) vào `<details>` có tóm tắt động; tách `/teacher` thành 3 tab riêng biệt. | Nằm gọn trong ngưỡng $7 \pm 2$. |
| 9 | **Nhận biết hơn ghi nhớ** *(tr. 46, 265)* | ✅ **Đạt** | Khung ngữ cảnh Trợ giảng luôn hiển thị rõ đang hỏi về bước nào cùng công thức KaTeX; ô nhập có gợi ý trực tiếp và bàn phím toán ảo MathLive; form tạo bài giáo viên có chức năng **Xem trước STACK** (`exercise-author-form.tsx`) và tóm tắt các tùy chọn đã chọn trên tiêu đề `<details>`. | Đạt tốt. |
| 10 | **Cảm xúc & Động lực người dùng** *(tr. 52–55)* | ✅ **Đạt** | Giọng văn sư phạm tích cực (*"Mỗi phép biến đổi là một bước tiến"*, *"Không cần vội"*), hộp hoàn thành có biểu tượng cúp và ghi nhận hoàn thành không cần gia sư; nút đề xuất thích nghi có giải thích lý do rõ ràng. | Đạt tốt. |
| 11 | **Khoảng cách thực thi & đánh giá** *(tr. 114–115)* | ✅ **Đạt** | Trạng thái lưu máy chủ hiển thị rõ (`Đang gửi và kiểm tra…`, `Đã lưu trên máy chủ`, `Chưa xác nhận bước vừa gửi`), phản hồi STACK gắn từng bước và cập nhật ngay theo `current_path`. | Đạt tốt. |
| 12 | **Ngôn ngữ lõi -> Ngôn ngữ nhiệm vụ** *(tr. 116–117, 265)* | ✅ **Đạt** | `adapter.ts` (`resolveExerciseTitle`) Việt hóa toàn bộ 170/170 bài tập seed và chuyển mã tự tạo `custom-*` thành *"Bài tập tự tạo · <Dạng toán>"*; `teacher-workspace.tsx` và `exercise-catalog.tsx` hiển thị tên tiếng Việt thay cho `item.key` thô ở *Chọn từ ngân hàng*, *Bài đã giao*, *Học sinh & bài làm* và thẻ *Bài giảng viên giao*; `maxima.ts` render đẹp `binomial`/`C` ($\binom{n}{k}$), `logbase`, `gcd`, `lcm`, `union`, `intersection`; bỏ chữ `"Maxima"` khỏi ô nhập học sinh; `client.ts` (`translateApiMessage`) dịch toàn bộ lỗi cú pháp/validation từ STACK/Backend sang tiếng Việt. | Đạt hoàn chỉnh, không lộ slug kỹ thuật. |
| 13 | **Hiển thị, Phản hồi & Signifier** *(tr. 127–129)* | ✅ **Đạt** | Thẻ `.exercise-tile` và `.catalog-assigned-card` có `cursor: pointer`, hiệu ứng `:hover` nổi nhẹ và viền focus rõ; trạng thái `pending` / `loading` có spinner (`practice-status-spin`) và `aria-busy`; nút giao bài khi chưa chọn học sinh không khóa im lặng mà giải thích rõ khi bấm. | Đạt tốt. |
| 14 | **Tính nhất quán 3 cấp độ** *(tr. 130, 265)* | ✅ **Đạt** | Thống nhất `<MaximaMath>` (KaTeX) tại bài giải, Trợ giảng AI, lịch sử bước, `/history` và `/teacher`; chuẩn hóa trạng thái `Đang luyện lại`; dùng đồng bộ `.ui-checkbox`, `.ui-radio`, bo góc `10px` và biến `--color-neutral-*` trên mọi màn hình. | Nhất quán thị giác, thao tác và ngữ nghĩa. |
| 15 | **4 câu hỏi điều hướng cục bộ** *(tr. 135)* | ✅ **Đạt** | Thanh điều hướng đánh dấu `aria-current="page"`, có breadcrumb `Học tập > ...`, tiêu đề trang và thẻ trạng thái (`Đã hoàn thành`, `Bài làm #id`) rõ ràng. | Đạt tốt. |
| 16 | **Quy ước Web & Không trùng lặp điều hướng** *(tr. 258)* | ✅ **Đạt** | Logo `MathCDT` góc trái về `/exercises`; đã gỡ thanh breadcrumb bị lặp trên `/practice/[id]`, chỉ còn **1** `<nav aria-label="Đường dẫn">` duy nhất mỗi trang. | Đạt tốt. |
| 17 | **Kiểm soát chế độ (Mode Error)** *(tr. 137)* | ✅ **Đạt** | Khi sửa bước cũ có khung `.is-editing` + ghi chú *"Bản nháp đang sửa · Phản hồi ở trên dành cho phiên bản đã gửi"*; khi hỏi tiếp phản hồi cũ có banner `.practice-followup` và nút `X` hủy; khi có xung đột phiên bản (`409`) có banner yêu cầu tải lại. | Đạt tốt. |
| 18 | **Phòng ngừa lỗi (Slips / Mistakes)** *(tr. 132–133, 252)* | ✅ **Đạt** | Xác nhận modal trước khi xóa bài làm (`/history`), xóa bài tập (`/exercises`), thu hồi bài giao (`/teacher`); cảnh báo rời trang (`beforeunload`) khi có bản nháp chưa gửi; kiểm tra `is_trivially_already_solved` và nút *Xem trước STACK* khi giáo viên tạo bài; nút xóa bước cuối đổi sang màu `danger` khi hover và cách nút khác `6px`. | Đạt tốt. |
| 19 | **Chẩn đoán & Phục hồi lỗi** *(tr. 251, 265)* | ✅ **Đạt** | Lỗi gửi bước/hỏi AI luôn **bảo toàn bản nháp**, dùng lại idempotency key để thử lại an toàn; lưu toàn bộ **Lịch sử phiên bản bước** (`Lịch sử bước`); có nút *Thử kiểm tra lại* khi `check_failed`; thông báo lỗi tiếng Việt cụ thể theo mã HTTP/STACK và tự xóa khi người dùng chỉnh sửa. | Đạt tốt. |
| 20 | **Điểm kết thúc rõ ràng (Closure)** *(tr. 262, 320–321)* | ✅ **Đạt** | Khi `attempt.completed === true`, ô nhập bước mới tự thu gọn (`hidden`), nhường trọng tâm cho thẻ hoàn thành, giải thích công nhận tương đương đáp án cuối và nút chính *Chọn bài luyện tập tiếp theo* (kèm nút phụ *+ Thử thêm cách biến đổi khác*). | Đạt tốt. |
| 21 | **Thiết kế bao trùm & Vùng chạm** *(tr. 142–143)* | ✅ **Đạt** | Kiểm chứng responsive ở `1320px`, `768px`, `390px` trên tất cả các trang kể cả `/teacher` (`navigation.spec.ts`, `auth.spec.ts`, `teacher.spec.ts`), không tràn ngang; nút chính `32px–44px`, `.ui-checkbox`/`.ui-radio` `18px`, `.teacher-chip button` $\ge$ `24×24px`, nút icon bước giải trên mobile `40×40px`. | Đạt chuẩn WCAG 2.2 trên cả desktop và mobile. |
| 22 | **WCAG POUR & Công nghệ hỗ trợ** *(tr. 147–150)* | ✅ **Đạt** | `<html lang="vi">`, `.skip-link`, vòng `:focus-visible` độ tương phản cao (`#18181b`), thứ tự DOM của trang Auth khớp thứ tự hiển thị trái–phải, `Modal` bẫy focus và trả focus khi đóng, `role="alert"` / `aria-live="polite"`, `@media (prefers-reduced-motion: reduce)`. | Đạt tốt. |
| 23 | **Tương tác Người – AI (HAI)** *(tr. 349–352)* | ✅ **Đạt** | Học sinh chủ động chọn 4 mức hỗ trợ (từ khái niệm -> gợi ý -> 1 bước -> lời giải đầy đủ); gợi ý thích nghi có quyền *Chọn mức này* hoặc *Bỏ qua đề xuất*; bài làm toán vẫn hoạt động độc lập khi AI tạm gián đoạn; minh bạch quyền riêng tư hội thoại AI trước giảng viên. | Đạt tốt. |

---

### Kết quả Design Critique & Kiểm chứng Sau Hoàn thiện (`feat/fe` @ `0c29cdf`)

- **Kiểm chứng tự động**: `npm run typecheck`, `npm run build` thành công; `npx playwright test` vượt qua **49/49** bài kiểm thử kích hoạt (`auth`, `learning-adapter`, `mathcdt`, `navigation`, `proxy`, `teacher`, `typography` — 2 bài trong `hydration.spec.ts` chỉ chạy khi đặt `PLAYWRIGHT_DEV=1`).
- **Điểm làm tốt nổi bật**:
  - Đồng bộ trọn vẹn luồng học sinh và giảng viên theo cùng một hệ thống token WCAG 2.2 AA và điều khiển `.ui-*`.
  - Chuyển dịch toàn diện ngôn ngữ lõi STACK/Maxima sang tiếng Việt tự nhiên (tên bài, công thức KaTeX và toàn bộ thông báo lỗi nhập liệu).
  - Giao diện rõ mục tiêu, vùng bấm trực quan theo Định luật Fitts và chống hồi quy bằng kiểm thử E2E tự động.
