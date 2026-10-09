# MathCDT – Đặc tả Actor, Use case và Database

Oct 9, 2026 · @qu4ng 1e

## 1. Phạm vi và quy ước

Đặc tả này dành cho phiên bản đầu tiên: một actor người dùng (học sinh), 12 use case và 16 bảng PostgreSQL, bám theo BR01–BR16, QR01–QR09 và CON01–CON04.

- **Miền toán:** chỉ phương trình bậc nhất một ẩn trong ngân hàng bài đã duyệt (CON01).
- **Ngôn ngữ:** giao diện, phản hồi và hội thoại bằng tiếng Việt (CON03).
- **Người dùng ứng dụng:** chỉ học sinh; không có tài khoản giáo viên (CON04).
- **Ranh giới hệ thống:** giao diện học sinh, backend, bộ kiểm tra toán học (Math Checker), bộ giải xác định (Solver) và cơ sở dữ liệu nằm *trong* hệ thống. Dịch vụ suy luận LLM mã nguồn mở (CON02) nằm *ngoài* và được mô hình hoá là actor phụ.
- **Mã định danh:** ACT-xx cho actor, UC-xx cho use case, tên bảng và cột dạng snake\_case.

Math Checker không phải actor: tính đúng của nó là nghĩa vụ của hệ thống (QR01, QR02), nên nó được kiểm thử như một thành phần nội bộ, kể cả khi triển khai thành dịch vụ riêng.

## 2. Actor

Học sinh là actor chính duy nhất; Dịch vụ LLM là actor phụ chỉ tham gia các use case gia sư; người duyệt nội dung đứng ngoài ứng dụng.

| ID | Actor | Loại | Mô tả | Tương tác với hệ thống |
| --- | --- | --- | --- | --- |
| ACT-01 | Học sinh (Learner) | Chính, con người | Học sinh THCS Việt Nam đã học phương trình bậc nhất một ẩn và cần luyện thêm. Lớp cụ thể chưa chốt. | Đăng nhập, chọn hoặc nhận đề xuất bài, nhập và sửa bước giải, hỏi gia sư, yêu cầu gợi ý, xem lại bài. |
| ACT-02 | Dịch vụ LLM (LLM Inference Service) | Phụ, hệ thống ngoài | Mô hình mã nguồn mở được phục vụ qua API suy luận. Chỉ nhận ngữ cảnh do hệ thống dựng và trả về văn bản; không truy cập CSDL. | Tham gia UC-07 đến UC-10. Có thể chậm hoặc lỗi, nên mọi use case dùng nó đều có luồng dự phòng (BR16, QR06). |
| ACT-03 | Người duyệt nội dung (giáo viên, nhóm dự án) | Bên liên quan, ngoài ứng dụng | Duyệt bài tập, danh mục kỹ năng, danh mục lỗi và gợi ý soạn sẵn. Không có giao diện trong phiên bản đầu (CON04). | Nạp nội dung đã duyệt vào CSDL qua script seed; tham gia đánh giá QR01, QR03, QR04. |

Không có actor quản trị viên vì chưa có BR nào cho quản trị trong ứng dụng; nếu sau này cần giao diện quản lý ngân hàng bài, ACT-03 sẽ trở thành actor của ứng dụng.

## 3. Use case tổng quan

12 use case chia thành ba nhóm: bắt đầu luyện tập, giải bài và gia sư AI; mọi BR01–BR16 đều được ít nhất một use case hiện thực.

&#91;embedded content: Sơ đồ use case · 12 use case, 2 actor\]

Đường liền là liên kết actor; đường nét đứt là «include» hoặc «extend», mũi tên chỉ từ use case gọi hoặc mở rộng tới use case đích.

| ID | Use case | Actor | Quan hệ | BR chính |
| --- | --- | --- | --- | --- |
| UC-01 | Đăng nhập | ACT-01 | — | (QR09) |
| UC-02 | Chọn bài tập | ACT-01 | — | BR01, BR14 |
| UC-03 | Nhận đề xuất bài tập | ACT-01 | — | BR13, BR14 |
| UC-04 | Nhập bước giải | ACT-01 | «include» UC-05 | BR02, BR14 |
| UC-05 | Kiểm tra bước giải | ACT-01 | «include» UC-12 | BR03, BR04, BR05, BR16 |
| UC-06 | Sửa bước đã nhập | ACT-01 | «include» UC-05 | BR06 |
| UC-07 | Hỏi gia sư về một bước | ACT-01, ACT-02 | «include» UC-12 | BR07, BR08, BR10, BR16 |
| UC-08 | Yêu cầu giải thích lại | ACT-01, ACT-02 | «extend» UC-07 | BR08, BR09 |
| UC-09 | Yêu cầu gợi ý theo mức | ACT-01, ACT-02 | «include» UC-12 | BR08, BR11, BR16 |
| UC-10 | Yêu cầu bước giải mẫu hoặc lời giải | ACT-01, ACT-02 | «extend» UC-09, «include» UC-12 | BR11 |
| UC-11 | Xem lại và tiếp tục bài làm | ACT-01 | — | BR15 |
| UC-12 | Cập nhật bằng chứng luyện tập | (hệ thống) | được include | BR12 |

**Truy vết BR → UC**

| BR | Use case | BR | Use case |
| --- | --- | --- | --- |
| BR01 | UC-02 | BR09 | UC-08 |
| BR02 | UC-04 | BR10 | UC-07 (luồng làm rõ) |
| BR03 | UC-05, UC-06 | BR11 | UC-09, UC-10 |
| BR04 | UC-05 | BR12 | UC-12 |
| BR05 | UC-05 | BR13 | UC-03 |
| BR06 | UC-06 | BR14 | UC-02, UC-03, UC-04 |
| BR07 | UC-07 | BR15 | UC-11 |
| BR08 | UC-07, UC-08, UC-09 | BR16 | UC-05, UC-07, UC-09 |

BR10 (làm rõ cách hiểu) và BR16 (xử lý lỗi dịch vụ) không tách thành use case riêng mà là luồng thay thế trong các use case liên quan.

## 4. Đặc tả chi tiết use case

Mọi trợ giúp được đo trên một thang 6 mức; mức 4–5 chỉ xuất hiện khi học sinh yêu cầu rõ ràng (BR11, QR05).

| Mức | Tên | Nội dung được phép | Use case |
| --- | --- | --- | --- |
| 0 | Không trợ giúp | Chỉ phản hồi kiểm tra bước | UC-05 |
| 1 | Giải thích | Trả lời câu hỏi, giải thích quy tắc; không nêu bước tiếp theo | UC-07, UC-08 |
| 2 | Gợi ý định hướng | Chỉ ra điều cần chú ý | UC-09 |
| 3 | Gợi ý cụ thể | Nêu phép biến đổi nên làm, chưa cho kết quả | UC-09 |
| 4 | Bước giải mẫu | Một bước đầy đủ, đã kiểm chứng | UC-10 |
| 5 | Lời giải đầy đủ | Toàn bộ lời giải, đã kiểm chứng | UC-10 |

### UC-01 Đăng nhập

Actor: ACT-01 · Truy vết: QR09, BR15 · Tiền điều kiện: học sinh đã có tài khoản.

1. Học sinh nhập tên đăng nhập và mật khẩu.
2. Hệ thống xác thực, tạo phiên gắn với `learner_id`.
3. Hệ thống hiển thị bài đang làm dở (nếu có) và đề xuất bài (UC-03).

- **2a. Sai thông tin:** báo lỗi chung, không tiết lộ tài khoản có tồn tại hay không.
- **Hậu điều kiện:** mọi truy vấn và mọi ngữ cảnh gửi LLM trong phiên chỉ dùng dữ liệu của `learner_id` này.

### UC-02 Chọn bài tập

Actor: ACT-01 · Truy vết: BR01, BR14 · Tiền điều kiện: đã đăng nhập.

1. Học sinh mở ngân hàng bài.
2. Hệ thống liệt kê bài có `status = reviewed`, kèm kỹ năng, độ khó và trạng thái đã làm của học sinh.
3. Học sinh lọc theo kỹ năng hoặc độ khó và chọn bài.
4. Hệ thống tạo `attempt` mới (`in_progress`) và mở không gian giải.

- **4a. Đã có bài làm dở cho bài này:** hỏi tiếp tục hay làm lại; làm lại thì bài cũ chuyển `abandoned`.
- **Hậu điều kiện:** nếu đang có đề xuất chưa phản hồi, đề xuất đó chuyển `declined` (học sinh đã bỏ qua đề xuất, BR14).

### UC-03 Nhận đề xuất bài tập

Actor: ACT-01 · Truy vết: BR13, BR14 · Kích hoạt: sau đăng nhập hoặc khi kết thúc một bài.

1. Hệ thống áp quy tắc đề xuất trên `learner_skill_evidence` và chọn một bài chưa làm.
2. Hệ thống hiển thị bài cùng lý do bằng tiếng Việt, ví dụ: “Bạn gặp lỗi nhân phân phối ở 2 trong 3 bài gần nhất; bài này luyện lại kỹ năng đó.”
3. Học sinh chấp nhận; hệ thống tạo `attempt` có `recommendation_id` như UC-02 bước 4.

- **1a. Chưa có bằng chứng:** đề xuất bài dễ nhất và nói rõ lý do là chưa có dữ liệu.
- **3a. Học sinh từ chối:** đề xuất chuyển `declined`, chuyển sang UC-02.

Quy tắc ban đầu (ngưỡng còn mở, mục 7):

| Quy tắc | Điều kiện | Bài được đề xuất |
| --- | --- | --- |
| R1 | Cùng một loại lỗi lặp lại trong các bài gần nhất của một kỹ năng | Bài chưa làm, cùng kỹ năng, cùng độ khó |
| R2 | Bài gần nhất của kỹ năng hoàn thành không trợ giúp | Bài cùng kỹ năng, độ khó cao hơn một bậc |
| R3 | Bài gần nhất hoàn thành có trợ giúp hoặc đã xem lời giải | Bài tương đương, để kiểm tra khả năng tự làm (SG3) |

### UC-04 Nhập bước giải

Actor: ACT-01 · Truy vết: BR02, BR14, QR07, QR08 · Tiền điều kiện: có `attempt` đang làm.

1. Hệ thống hiển thị đề và các bước trước đó.
2. Học sinh gõ phương trình tiếp theo bằng bàn phím và gửi.
3. Hệ thống lưu `solution_step` và `step_revision` rồi mới báo “đã lưu”.
4. Hệ thống thực hiện UC-05.

- **2a.** Học sinh có thể giải đến hết mà không mở gia sư (BR14).
- **3a. Lưu thất bại:** giữ nội dung ở client, báo chưa lưu, cho thử lại; không hiển thị “đã lưu”.

### UC-05 Kiểm tra bước giải

Actor: ACT-01 · Truy vết: BR03, BR04, BR05, BR16, QR01 · Kích hoạt: include từ UC-04, UC-06, hoặc học sinh bấm “Kiểm tra lại”.

1. Hệ thống gửi cặp (bước trước, bước hiện tại) cho Math Checker; bước đầu tiên được so với đề.
2. Checker phân tích cú pháp, kiểm tra hai phương trình có cùng tập nghiệm và nhận diện phép biến đổi.
3. Hệ thống lưu `step_check` và hiển thị một trong bốn trạng thái bằng chữ kèm biểu tượng (QR08): *Hợp lệ*, *Chưa đúng*, *Chưa hỗ trợ dạng nhập*, *Không kiểm tra được*.
4. Nếu *Chưa đúng* và khớp một `error_type`: hệ thống chỉ ra chuyển tiếp bị ảnh hưởng và giải thích vì sao cần sửa, không đưa ra bước đúng (BR05).
5. Nếu bước là kết luận nghiệm đúng: `attempt` chuyển `completed` và được xếp `outcome` theo mức trợ giúp cao nhất đã dùng.
6. Hệ thống thực hiện UC-12.

- **2a. Cách giải khác nhưng hợp lệ** (ví dụ chia hai vế cho 2 trước khi phá ngoặc): trả *Hợp lệ* (BR03).
- **2b. Không phân tích được hoặc ngoài miền** (ví dụ có x²): *Chưa hỗ trợ dạng nhập*, kèm hướng dẫn cách nhập.
- **2c. Checker lỗi hoặc quá thời gian:** *Không kiểm tra được*, giữ nguyên bước, cho thử lại, hiển thị gợi ý soạn sẵn nếu có (BR16).
- **4a. Sai nhưng không nhận diện được lỗi:** báo bước không tương đương với bước trước và mời học sinh hỏi gia sư.

### UC-06 Sửa bước đã nhập

Actor: ACT-01 · Truy vết: BR06 · Tiền điều kiện: bài làm có ít nhất một bước.

1. Học sinh chọn bước k và sửa.
2. Hệ thống tạo `step_revision` mới cho bước k và đặt nó làm bản hiện hành.
3. Hệ thống đánh dấu các kết quả kiểm tra của bước k đến bước cuối là không còn hiện hành.
4. Hệ thống kiểm tra lại bước k rồi lần lượt các bước sau (UC-05) và hiển thị bước nào thay đổi trạng thái.

- **4a.** Học sinh có thể xoá các bước phía sau thay vì giữ lại (`removed_at`).
- **Hậu điều kiện:** các revision cũ được giữ làm bằng chứng số lần sửa (BR12).

### UC-07 Hỏi gia sư về một bước

Actor: ACT-01, ACT-02 · Truy vết: BR07, BR08, BR10, BR16, QR02–QR05, QR09 · Tiền điều kiện: có `attempt`; học sinh chọn một bước hoặc chính đề bài.

1. Học sinh gõ câu hỏi bằng tiếng Việt.
2. Hệ thống lưu tin nhắn vào luồng hội thoại của bước đó.
3. Hệ thống dựng ngữ cảnh chỉ từ dữ liệu của học sinh hiện tại: đề, các bước hiện hành và kết quả kiểm tra, tin nhắn trước trong luồng, tóm tắt `learner_skill_evidence`, mức trợ giúp đã dùng.
4. Hệ thống gửi ngữ cảnh và chỉ dẫn cho ACT-02: trả lời đúng câu hỏi, không tiết lộ bước tiếp theo, không khẳng định chắc chắn điều suy đoán về học sinh.
5. ACT-02 trả về câu trả lời.
6. Hệ thống trích các biến đổi toán học trong câu trả lời và kiểm bằng Checker; biến đổi không đạt không được gắn nhãn “đã kiểm chứng” (QR02).
7. Hệ thống hiển thị câu trả lời, lưu tin nhắn kèm ảnh chụp ngữ cảnh, ghi trợ giúp mức 1 và thực hiện UC-12.
8. Học sinh có thể hỏi tiếp trong cùng luồng; lặp lại từ bước 1.

- **5a. Câu hỏi mơ hồ:** gia sư nêu cách hiểu của mình và hỏi lại; học sinh xác nhận hoặc sửa, sau đó tiếp tục bước 3 (BR10).
- **5b. Học sinh sửa cách hiểu của gia sư** (“Không, em hỏi là…”): ghi nhận như một câu trả lời làm rõ, quay lại bước 3.
- **5c. LLM lỗi hoặc quá thời gian:** báo gia sư tạm không khả dụng, giữ câu hỏi, cho thử lại, hiển thị gợi ý soạn sẵn phù hợp nếu có (BR16).
- **6a. Câu trả lời chứa nghiệm cuối hoặc bước tiếp theo khi chưa được yêu cầu:** sinh lại một lần; vẫn vi phạm thì thay bằng gợi ý soạn sẵn (QR05).

### UC-08 Yêu cầu giải thích lại

Actor: ACT-01, ACT-02 · Truy vết: BR08, BR09, QR03 · Quan hệ: «extend» UC-07 tại bước 8.

1. Học sinh chọn “Đơn giản hơn”, “Cách giải thích khác” hoặc “Cho ví dụ”.
2. Hệ thống ghi loại yêu cầu và chạy UC-07 bước 3–7 với chỉ dẫn tương ứng, giữ nguyên khó khăn toán học đang bàn.
3. Với “Cho ví dụ”: ví dụ dùng phương trình khác đề đang làm, và mọi biến đổi trong ví dụ đều qua Checker.

### UC-09 Yêu cầu gợi ý theo mức

Actor: ACT-01, ACT-02 · Truy vết: BR08, BR11, BR16, QR05 · Tiền điều kiện: có bước hiện tại.

1. Học sinh bấm “Gợi ý”.
2. Hệ thống xác định mức kế tiếp cho bước này (2, rồi 3).
3. Hệ thống ưu tiên `reviewed_hint` khớp bài, loại lỗi hoặc kỹ năng; nếu không có thì sinh bằng ACT-02 trong khuôn khổ của mức.
4. Hệ thống hiển thị gợi ý, ghi trợ giúp với `explicitly_requested = true` và thực hiện UC-12.

- **2a. Đã ở mức 3:** hệ thống đưa lựa chọn xem bước giải mẫu (UC-10), không tự chuyển.
- **3a. LLM lỗi và không có gợi ý soạn sẵn:** báo không có gợi ý, cho thử lại.

### UC-10 Yêu cầu bước giải mẫu hoặc lời giải

Actor: ACT-01, ACT-02 · Truy vết: BR11, QR02 · Quan hệ: «extend» UC-09.

1. Học sinh chọn “Xem bước tiếp theo” (mức 4) hoặc “Xem lời giải” (mức 5).
2. Hệ thống xác nhận một lần và cho biết bài sẽ được ghi là đã xem lời giải mẫu.
3. Solver xác định sinh các biến đổi; ACT-02 chỉ viết lời giải thích quanh chúng.
4. Mỗi biến đổi được Checker kiểm; chỉ biến đổi đạt mới mang nhãn “đã kiểm chứng”.
5. Hệ thống hiển thị, ghi trợ giúp mức 4 hoặc 5 và thực hiện UC-12.

- **3a. LLM lỗi:** hiển thị các biến đổi của Solver kèm giải thích soạn sẵn.

### UC-11 Xem lại và tiếp tục bài làm

Actor: ACT-01 · Truy vết: BR15, QR07.

1. Học sinh mở “Bài đã làm”.
2. Hệ thống liệt kê các `attempt` mới nhất trước, với trạng thái và `outcome`.
3. Học sinh chọn một bài.
4. Bài đang làm: hệ thống khôi phục các bước hiện hành, kết quả kiểm tra và luồng hội thoại, rồi chuyển sang UC-04. Bài đã xong: hiển thị chỉ đọc, gồm các lần sửa và trợ giúp đã dùng.

- **4a. Dịch vụ LLM không khả dụng:** việc khôi phục không bị ảnh hưởng vì dữ liệu nằm trong CSDL (QR07).

### UC-12 Cập nhật bằng chứng luyện tập

Actor: không có (được include) · Truy vết: BR12 · Kích hoạt: sau mỗi `step_check`, mỗi `assistance_event`, và khi `attempt` kết thúc.

1. Hệ thống xác định kỹ năng liên quan qua `exercise_skill` và `error_type.skill_id`.
2. Hệ thống cập nhật `learner_skill_evidence`: số lần lỗi theo loại, số lần thành công không trợ giúp và có trợ giúp, thời điểm luyện gần nhất.
3. Hệ thống không gán nhãn năng lực cố định; một lỗi đơn lẻ không được coi là quan niệm sai lâu dài.

- **Hậu điều kiện:** dữ liệu sẵn sàng cho UC-03 và cho ngữ cảnh của UC-07.

## 5. Database: mô hình dữ liệu

CSDL quan hệ (PostgreSQL) gồm năm nhóm bảng; bài làm là trung tâm, mọi dữ liệu cá nhân đều truy về `learner` qua `attempt`.

| Nhóm | Bảng | Phục vụ |
| --- | --- | --- |
| Người học | `learner` | UC-01, QR09 |
| Nội dung đã duyệt | `skill`, `exercise`, `exercise_skill`, `error_type`, `reviewed_hint` | CON01, BR05, BR16 |
| Bài làm | `attempt`, `solution_step`, `step_revision`, `step_check` | BR02–BR06, BR15 |
| Gia sư và trợ giúp | `tutor_thread`, `tutor_message`, `generated_transformation`, `assistance_event` | BR07–BR11, QR02 |
| Bằng chứng và đề xuất | `learner_skill_evidence`, `recommendation` | BR12–BR14 |

```mermaid
erDiagram
  learner ||--o{ attempt : "làm"
  learner ||--o{ recommendation : "nhận"
  learner ||--o{ learner_skill_evidence : "có"
  skill ||--o{ learner_skill_evidence : "theo"
  exercise ||--o{ exercise_skill : "luyện"
  skill ||--o{ exercise_skill : "thuộc"
  skill ||--o{ error_type : "phân loại"
  exercise |o--o{ reviewed_hint : "gắn"
  skill |o--o{ reviewed_hint : "gắn"
  error_type |o--o{ reviewed_hint : "gắn"
  exercise ||--o{ attempt : "được làm"
  exercise ||--o{ recommendation : "được đề xuất"
  recommendation |o--o| attempt : "dẫn tới"
  attempt ||--o{ solution_step : "gồm"
  solution_step ||--|{ step_revision : "có phiên bản"
  step_revision ||--o{ step_check : "được kiểm"
  error_type |o--o{ step_check : "nhận diện"
  attempt ||--o{ tutor_thread : "có"
  solution_step |o--o{ tutor_thread : "được hỏi"
  tutor_thread ||--|{ tutor_message : "chứa"
  reviewed_hint |o--o{ tutor_message : "dự phòng"
  tutor_message ||--o{ generated_transformation : "chứa"
  attempt ||--o{ assistance_event : "ghi"
  tutor_message |o--o{ assistance_event : "sinh ra"
```

Ba lựa chọn thiết kế chính:

- **Bước giải có phiên bản:** `solution_step` là vị trí, `step_revision` là nội dung từng lần sửa. Sửa bước không xoá dữ liệu cũ, nên vừa kiểm tra lại được (BR06) vừa đếm được số lần sửa (BR12).
- **Kết quả kiểm tra tách khỏi bước:** `step_check` ghi cặp revision được so và cờ `is_current`, nên khi bước trước bị sửa chỉ cần đánh dấu kết quả cũ là hết hiệu lực.
- **Trợ giúp ghi thành sự kiện:** `assistance_event` có mức và cờ yêu cầu rõ ràng, nên phân biệt được tự làm với có trợ giúp (BR12) và chặn được lời giải không được yêu cầu (BR11).

## 6. Định nghĩa bảng

16 bảng PostgreSQL; mọi bảng có `id uuid PRIMARY KEY DEFAULT gen_random_uuid()` (trừ bảng danh mục dùng `smallint`) và `created_at timestamptz NOT NULL DEFAULT now()`, nên hai cột này không lặp lại bên dưới.

**Kiểu enum**

| Enum | Giá trị |
| --- | --- |
| `content_status` | draft, reviewed, retired |
| `solution_kind` | unique, none, infinite |
| `attempt_status` | in\_progress, completed, abandoned |
| `attempt_outcome` | unaided (mức 0), assisted (mức 1–3), shown\_solution (mức 4–5) |
| `check_result` | valid, invalid, unsupported\_input, check\_failed |
| `sender` | learner, tutor, system |
| `request_kind` | question, simpler, another\_explanation, example, clarification\_reply, hint, worked\_step, full\_solution |
| `response_kind` | answer, clarification\_request, hint, worked\_step, full\_solution, unavailable\_notice |
| `message_status` | ok, failed, fallback\_reviewed |
| `assistance_source` | llm, reviewed\_hint, solver |
| `recommendation_status` | shown, accepted, declined, expired |

### 6.1 Người học

**`learner`**

| Cột | Kiểu | Ràng buộc | Ý nghĩa |
| --- | --- | --- | --- |
| username | text | UNIQUE, NOT NULL | Tên đăng nhập |
| password\_hash | text | NOT NULL | Băm bằng argon2 hoặc bcrypt |
| display\_name | text | NOT NULL | Tên hiển thị |
| grade | smallint | NULL, CHECK 6–9 | Lớp, tùy chọn |
| last\_login\_at | timestamptz | NULL | Lần đăng nhập gần nhất |

### 6.2 Nội dung đã duyệt (ACT-03 nạp)

**`skill`** — danh mục kỹ năng

| Cột | Kiểu | Ràng buộc | Ý nghĩa |
| --- | --- | --- | --- |
| code | text | UNIQUE, NOT NULL | Ví dụ EXPAND\_BRACKETS, TRANSPOSE\_TERM, DIVIDE\_BOTH\_SIDES |
| name\_vi | text | NOT NULL | Tên tiếng Việt |
| description\_vi | text | NULL | Mô tả |
| sort\_order | smallint | NOT NULL | Thứ tự hiển thị |

**`exercise`** — ngân hàng bài (CON01)

| Cột | Kiểu | Ràng buộc | Ý nghĩa |
| --- | --- | --- | --- |
| code | text | UNIQUE, NOT NULL | Mã bài |
| equation\_text | text | NOT NULL | Dạng hiển thị, ví dụ `2(x + 3) = 10` |
| equation\_canonical | text | NOT NULL | Dạng máy đọc cho Checker |
| solution\_kind | solution\_kind | NOT NULL | Một nghiệm, vô nghiệm, vô số nghiệm |
| solution\_value | text | CHECK có giá trị khi và chỉ khi `solution_kind = unique` | Ví dụ `2`, `-3/4` |
| difficulty | smallint | NOT NULL, CHECK 1–5 | Độ khó |
| status | content\_status | NOT NULL | Chỉ `reviewed` được hiển thị |
| reviewed\_by | text | CHECK có giá trị khi `status = reviewed` | Người duyệt |
| reviewed\_at | timestamptz | như trên | Thời điểm duyệt |

**`exercise_skill`** — PK (`exercise_id`, `skill_id`), cả hai là FK.

**`error_type`** — danh mục lỗi nhận diện được (BR05)

| Cột | Kiểu | Ràng buộc | Ý nghĩa |
| --- | --- | --- | --- |
| code | text | UNIQUE, NOT NULL | Ví dụ DISTRIBUTE\_PARTIAL (2(x + 3) → 2x + 3), SIGN\_ON\_TRANSPOSE, ONE\_SIDE\_ONLY |
| skill\_id | smallint | FK → skill, NOT NULL | Kỹ năng bị ảnh hưởng |
| name\_vi | text | NOT NULL | Tên lỗi |
| explanation\_vi | text | NOT NULL | Giải thích đã duyệt vì sao cần sửa |

**`reviewed_hint`** — gợi ý soạn sẵn, dùng cho UC-09 và dự phòng BR16

| Cột | Kiểu | Ràng buộc | Ý nghĩa |
| --- | --- | --- | --- |
| exercise\_id | uuid | FK, NULL | Gắn với một bài |
| skill\_id | smallint | FK, NULL | Hoặc một kỹ năng |
| error\_type\_id | smallint | FK, NULL | Hoặc một loại lỗi; CHECK ít nhất một trong ba cột có giá trị |
| level | smallint | NOT NULL, CHECK 1–3 | Mức trên thang trợ giúp |
| content\_vi | text | NOT NULL | Nội dung |
| status, reviewed\_by, reviewed\_at |  | như `exercise` | Trạng thái duyệt |

### 6.3 Bài làm

**`attempt`**

| Cột | Kiểu | Ràng buộc | Ý nghĩa |
| --- | --- | --- | --- |
| learner\_id | uuid | FK, NOT NULL | Chủ bài làm |
| exercise\_id | uuid | FK, NOT NULL | Bài tập |
| recommendation\_id | uuid | FK, NULL, UNIQUE | Đề xuất đã được chấp nhận |
| status | attempt\_status | NOT NULL | Trạng thái |
| max\_assistance\_level | smallint | NOT NULL DEFAULT 0, CHECK 0–5 | Mức trợ giúp cao nhất đã dùng |
| outcome | attempt\_outcome | CHECK có giá trị khi và chỉ khi `status = completed` | Phân biệt tự làm và có trợ giúp (BR12) |
| last\_activity\_at | timestamptz | NOT NULL | Dùng để sắp xếp UC-11 |
| completed\_at | timestamptz | NULL | Thời điểm hoàn thành |

Chỉ mục: UNIQUE (`learner_id`, `exercise_id`) WHERE `status = 'in_progress'`; (`learner_id`, `last_activity_at` DESC).

**`solution_step`**

| Cột | Kiểu | Ràng buộc | Ý nghĩa |
| --- | --- | --- | --- |
| attempt\_id | uuid | FK, NOT NULL | Bài làm |
| position | smallint | NOT NULL, CHECK ≥ 1; UNIQUE (`attempt_id`, `position`) | Vị trí bước; đề là vị trí 0 ngầm định |
| current\_revision\_id | uuid | FK → step\_revision, NULL, DEFERRABLE | Bản hiện hành |
| removed\_at | timestamptz | NULL | Bước đã bị học sinh xoá |

**`step_revision`** — chỉ INSERT, không UPDATE (QR07, BR06)

| Cột | Kiểu | Ràng buộc | Ý nghĩa |
| --- | --- | --- | --- |
| step\_id | uuid | FK, NOT NULL | Bước |
| revision\_no | smallint | NOT NULL; UNIQUE (`step_id`, `revision_no`) | Lần sửa thứ mấy |
| input\_text | text | NOT NULL | Nguyên văn học sinh gõ |
| parsed\_expr | text | NULL | Dạng chuẩn hoá nếu phân tích được |

**`step_check`** — kết quả kiểm tra (BR03–BR05)

| Cột | Kiểu | Ràng buộc | Ý nghĩa |
| --- | --- | --- | --- |
| step\_revision\_id | uuid | FK, NOT NULL | Bước được kiểm |
| previous\_revision\_id | uuid | FK, NULL | Bước dùng để so; NULL nghĩa là so với đề |
| result | check\_result | NOT NULL | Bốn trạng thái của BR04 |
| error\_type\_id | smallint | FK, NULL, CHECK chỉ có khi `result = invalid` | Lỗi nhận diện được |
| feedback\_vi | text | NULL | Phản hồi đã hiển thị |
| details | jsonb | NULL | Đầu ra Checker: phép biến đổi nhận diện, lý do chưa hỗ trợ |
| is\_final\_answer | boolean | NOT NULL DEFAULT false | Bước kết luận nghiệm đúng |
| is\_current | boolean | NOT NULL DEFAULT true | false khi bước trước bị sửa |
| checker\_version | text | NOT NULL | Phiên bản Checker |
| latency\_ms | int | NULL | Đo QR06 |

Chỉ mục: UNIQUE (`step_revision_id`) WHERE `is_current`; (`error_type_id`).

### 6.4 Gia sư và trợ giúp

**`tutor_thread`** — một luồng hội thoại cho mỗi bước

| Cột | Kiểu | Ràng buộc | Ý nghĩa |
| --- | --- | --- | --- |
| attempt\_id | uuid | FK, NOT NULL | Bài làm |
| step\_id | uuid | FK, NULL; UNIQUE NULLS NOT DISTINCT (`attempt_id`, `step_id`) | Bước được hỏi; NULL là hỏi về đề |

**`tutor_message`**

| Cột | Kiểu | Ràng buộc | Ý nghĩa |
| --- | --- | --- | --- |
| thread\_id | uuid | FK, NOT NULL | Luồng |
| seq | int | NOT NULL; UNIQUE (`thread_id`, `seq`) | Thứ tự |
| sender | sender | NOT NULL | Người gửi |
| request\_kind | request\_kind | CHECK chỉ có khi `sender = learner` | Loại yêu cầu (BR09, BR10, BR11) |
| response\_kind | response\_kind | CHECK chỉ có khi `sender = tutor` | Loại phản hồi |
| about\_revision\_id | uuid | FK → step\_revision, NULL | Revision đang bàn lúc hỏi; giữ đúng ngữ cảnh khi bước bị sửa sau đó |
| content\_vi | text | NOT NULL | Nội dung |
| status | message\_status | NOT NULL | Thành công, lỗi, hay dùng gợi ý soạn sẵn |
| reviewed\_hint\_id | uuid | FK, NULL | Gợi ý soạn sẵn đã dùng |
| model\_name, model\_version | text | NULL | Mô hình đã sinh phản hồi |
| context\_snapshot | jsonb | NULL | Ngữ cảnh đã gửi LLM, phục vụ đánh giá QR03 và kiểm tra QR09 |
| latency\_ms | int | NULL | Đo QR06 |

**`generated_transformation`** — biến đổi trong phản hồi gia sư (QR02)

| Cột | Kiểu | Ràng buộc | Ý nghĩa |
| --- | --- | --- | --- |
| message\_id | uuid | FK, NOT NULL | Tin nhắn chứa biến đổi |
| ordinal | smallint | NOT NULL; UNIQUE (`message_id`, `ordinal`) | Thứ tự |
| from\_expr, to\_expr | text | NOT NULL | Phương trình trước và sau |
| source | assistance\_source | NOT NULL | Solver hay LLM |
| check\_result | check\_result | NOT NULL | Kết quả Checker |
| is\_verified | boolean | GENERATED ALWAYS AS (`check_result = 'valid'`) STORED | Giao diện chỉ gắn nhãn “đã kiểm chứng” khi true |
| checker\_version | text | NOT NULL | Phiên bản Checker |

**`assistance_event`** — trợ giúp đã dùng (BR11, BR12)

| Cột | Kiểu | Ràng buộc | Ý nghĩa |
| --- | --- | --- | --- |
| attempt\_id | uuid | FK, NOT NULL | Bài làm |
| step\_id | uuid | FK, NULL | Bước liên quan |
| message\_id | uuid | FK, NULL | Tin nhắn chứa trợ giúp |
| level | smallint | NOT NULL, CHECK 1–5 | Mức trên thang trợ giúp |
| source | assistance\_source | NOT NULL | Nguồn |
| explicitly\_requested | boolean | NOT NULL; CHECK (`level < 4 OR explicitly_requested`) | Ràng buộc BR11 ngay tại CSDL |

Chỉ mục: (`attempt_id`).

### 6.5 Bằng chứng và đề xuất

**`learner_skill_evidence`** — bảng tổng hợp, PK (`learner_id`, `skill_id`), dựng lại được từ `step_check`, `assistance_event` và `attempt`

| Cột | Kiểu | Ràng buộc | Ý nghĩa |
| --- | --- | --- | --- |
| unaided\_success\_count | int | NOT NULL DEFAULT 0 | Số bài hoàn thành mức 0 |
| assisted\_success\_count | int | NOT NULL DEFAULT 0 | Số bài hoàn thành mức 1–3 |
| shown\_solution\_count | int | NOT NULL DEFAULT 0 | Số bài đã xem lời giải mẫu |
| error\_count | int | NOT NULL DEFAULT 0 | Số bước sai thuộc kỹ năng |
| last\_error\_type\_id | smallint | FK, NULL | Loại lỗi gần nhất |
| last\_practiced\_at | timestamptz | NULL | Lần luyện gần nhất |
| updated\_at | timestamptz | NOT NULL | Lần cập nhật |

Bảng cố ý không có cột “trình độ” hay “xếp loại”, theo yêu cầu không gán nhãn năng lực cố định trong brief.

**`recommendation`**

| Cột | Kiểu | Ràng buộc | Ý nghĩa |
| --- | --- | --- | --- |
| learner\_id | uuid | FK, NOT NULL | Người nhận |
| exercise\_id | uuid | FK, NOT NULL | Bài được đề xuất |
| rule\_code | text | NOT NULL | R0 (chưa có dữ liệu), R1, R2, R3 |
| reason\_vi | text | NOT NULL | Lý do hiển thị cho học sinh (BR13) |
| evidence\_snapshot | jsonb | NOT NULL | Số liệu dùng để quyết định |
| status | recommendation\_status | NOT NULL | Trạng thái phản hồi (BR14) |
| responded\_at | timestamptz | NULL | Lúc chấp nhận hoặc từ chối |

Chỉ mục: (`learner_id`, `created_at` DESC).

## 7. Truy vết QR và quyết định còn mở

Mỗi QR có ít nhất một điểm hiện thực cụ thể trong use case hoặc lược đồ; sáu quyết định dưới đây cần chốt trước khi cài đặt.

| QR | Hiện thực trong thiết kế |
| --- | --- |
| QR01 | UC-05; `step_check` lưu `checker_version`; bộ test lấy từ `exercise` và `error_type` đã duyệt |
| QR02 | UC-07, UC-10; `generated_transformation.is_verified`; Solver sinh biến đổi, LLM chỉ giải thích |
| QR03 | `tutor_message.context_snapshot` cho phép chấm rubric trên đúng ngữ cảnh đã gửi |
| QR04 | Nội dung `*_vi` đều qua ACT-03 duyệt; tiêu chí phụ thuộc lớp học sinh |
| QR05 | CHECK trên `assistance_event`; bộ lọc tiết lộ đáp án ở UC-07 luồng 6a |
| QR06 | `latency_ms` trên `step_check` và `tutor_message` |
| QR07 | Lưu trước khi báo “đã lưu” (UC-04); `step_revision` chỉ INSERT; UC-11 không phụ thuộc LLM |
| QR08 | Trạng thái kiểm tra hiển thị bằng chữ; UC-04, UC-05, UC-06, UC-09 thao tác được bằng bàn phím |
| QR09 | Mọi dữ liệu cá nhân truy về `attempt.learner_id` hoặc `learner_id`; bộ dựng ngữ cảnh lọc theo phiên; có thể bật Row-Level Security của PostgreSQL |

**Quyết định còn mở**

1. Cơ chế danh tính: tài khoản tự tạo, tài khoản cấp theo lớp, hay đăng nhập qua hệ thống của trường.
2. Mức 1 (giải thích) có tính là “có trợ giúp” khi xếp `outcome` không; thiết kế hiện tại tính là có.
3. Ngưỡng của quy tắc R1–R3, ví dụ bao nhiêu lỗi trong bao nhiêu bài gần nhất.
4. Lớp và chương trình mục tiêu, quyết định danh mục `skill`, `error_type` và tiêu chí QR04.
5. Thư viện cho Checker và Solver (ví dụ SymPy) và định dạng nhập: văn bản thuần hay bàn phím toán.
6. Lưu `context_snapshot` đầy đủ hay chỉ tham chiếu, cân nhắc dung lượng và quyền riêng tư của học sinh.
