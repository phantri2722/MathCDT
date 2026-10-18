# MathCDT – Đặc tả Actor, Use case và Database

Oct 9, 2026 · @qu4ng 1e

## 1. Phạm vi và quy ước

MathCDT giúp học sinh lớp 8 **hiểu lỗi ở đúng bước mình sai và tự giải tiếp** phương trình bậc nhất một ẩn: gia sư AI tiếng Việt trả lời câu hỏi của em, còn Math Checker bảo đảm mọi kết luận đúng/sai về toán.

Đặc tả này dành cho phiên bản đầu tiên: một actor người dùng (học sinh), 13 use case, 15 bảng và 4 view PostgreSQL, bám theo BR01–BR16, QR01–QR09 và CON01–CON04.

- **Miền toán:** chỉ phương trình bậc nhất một ẩn trong ngân hàng bài đã duyệt (CON01).
- **Ngôn ngữ:** giao diện, phản hồi và hội thoại bằng tiếng Việt (CON03).
- **Người dùng ứng dụng:** chỉ học sinh; không có tài khoản giáo viên (CON04).
- **Ranh giới hệ thống:** giao diện học sinh, backend, bộ kiểm tra toán học (Math Checker), bộ giải xác định (Solver) và cơ sở dữ liệu nằm *trong* hệ thống. Dịch vụ LLM (bất kỳ endpoint tương thích OpenAI; CON02 đã nới, không bắt buộc mã nguồn mở) nằm *ngoài* và được mô hình hoá là actor phụ.
- **Mã định danh:** ACT-xx cho actor, UC-xx cho use case, tên bảng và cột dạng snake\_case.
- **Lớp mục tiêu:** tạm chọn lớp 8, chưa chốt.
- **Tài liệu liên quan:** Vision Doc, PRD, ADR và Roadmap trong [thư mục MathCDT trên Confluence](https://lvshunghoa.atlassian.net/wiki/spaces/SD/folder/164041). ADR chứa kiến trúc, hợp đồng Math Engine, LLM adapter và REST API; Roadmap chứa cách chia sprint theo feature.

Math Checker không phải actor: tính đúng của nó là nghĩa vụ của hệ thống (QR01, QR02), nên nó được kiểm thử như một thành phần nội bộ, kể cả khi triển khai thành dịch vụ riêng.

## 2. Actor

Học sinh là actor chính duy nhất; Dịch vụ LLM là actor phụ chỉ tham gia các use case gia sư; người duyệt nội dung đứng ngoài ứng dụng.

| ID | Actor | Loại | Mô tả | Tương tác với hệ thống |
| --- | --- | --- | --- | --- |
| ACT-01 | Học sinh (Learner) | Chính, con người | Học sinh THCS Việt Nam đã học phương trình bậc nhất một ẩn và cần luyện thêm. Tạm chọn lớp 8. | Đăng ký, đăng nhập, chọn hoặc nhận đề xuất bài, nhập và sửa bước giải, hỏi gia sư, yêu cầu gợi ý, xem lại bài. |
| ACT-02 | Dịch vụ LLM (LLM Inference Service) | Phụ, hệ thống ngoài | Bất kỳ model nào phục vụ qua API tương thích OpenAI; mỗi thành viên có thể test bằng một model khác nhau. Chỉ nhận ngữ cảnh do hệ thống dựng và trả về văn bản; không truy cập CSDL. | Tham gia UC-07 đến UC-10. Có thể chậm hoặc lỗi, nên mọi use case dùng nó đều có luồng dự phòng (BR16, QR06). |
| ACT-03 | Người duyệt nội dung (giáo viên, nhóm dự án) | Bên liên quan, ngoài ứng dụng | Duyệt bài tập, danh mục kỹ năng, danh mục lỗi và gợi ý soạn sẵn. Không có giao diện trong phiên bản đầu (CON04). | Nạp nội dung đã duyệt vào CSDL qua script seed; tham gia đánh giá QR01, QR03, QR04. |

Không có actor quản trị viên vì chưa có BR nào cho quản trị trong ứng dụng; nếu sau này cần giao diện quản lý ngân hàng bài, ACT-03 sẽ trở thành actor của ứng dụng.

## 3. Use case tổng quan

13 use case chia thành ba nhóm: bắt đầu luyện tập, giải bài và gia sư AI; mọi BR01–BR16 đều được ít nhất một use case hiện thực.

&#91;embedded content: Sơ đồ use case · 13 use case, 2 actor\]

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
| UC-13 | Đăng ký | ACT-01 | — | (QR09) |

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

### Vòng đời bài làm và đề xuất

Một bài làm chỉ hoàn thành khi bước cuối là kết luận đúng **và** mọi bước hiện hành đều *Hợp lệ*; một đề xuất chỉ có một trạng thái `shown` tại một thời điểm cho mỗi học sinh.

```mermaid
stateDiagram-v2
  [*] --> in_progress : UC-02 / UC-03 tạo attempt
  in_progress --> completed : UC-05 kết luận đúng, mọi bước Hợp lệ
  in_progress --> abandoned : UC-02 4a làm lại, hoặc bấm Bỏ bài
  completed --> [*]
  abandoned --> [*]
```

| Trigger | Từ | Sang | Ghi gì |
| --- | --- | --- | --- |
| Học sinh chọn bài (UC-02) hoặc chấp nhận đề xuất (UC-03) | — | `in_progress` | `attempt` mới |
| Bước cuối là kết luận đúng và mọi bước hiện hành *Hợp lệ* (UC-05) | `in_progress` | `completed` | `ended_at`; `outcome` suy ra trong `attempt_summary` |
| Học sinh chọn làm lại bài đang dở (UC-02 4a) hoặc bấm "Bỏ bài" | `in_progress` | `abandoned` | `ended_at` |
| Học sinh sửa bước của bài đã `completed` | — | — | **Không cho phép**; bài đã xong chỉ đọc (UC-11) |

```mermaid
stateDiagram-v2
  [*] --> shown : UC-03 tạo đề xuất
  shown --> accepted : học sinh chấp nhận
  shown --> declined : học sinh từ chối, hoặc tự chọn bài khác (UC-02)
  shown --> expired : có đề xuất mới thay thế
```

| Trigger | Từ | Sang |
| --- | --- | --- |
| Sau đăng nhập mà chưa có đề xuất `shown`, hoặc sau khi một bài kết thúc (UC-03) | — | `shown` |
| Học sinh bấm "Làm bài này" | `shown` | `accepted` |
| Học sinh bấm "Để sau", hoặc tự chọn bài khác trong ngân hàng (UC-02) | `shown` | `declined` |
| Một bài khác kết thúc trong khi đề xuất cũ vẫn `shown`: hệ thống tạo đề xuất mới từ bằng chứng mới | `shown` | `expired` |

**VD:** An đăng nhập và thấy đề xuất REC1 (`shown`). An bỏ qua, mở "Bài đã làm" và hoàn thành nốt bài dở. Bằng chứng đã đổi, nên REC1 chuyển `expired` và hệ thống tạo REC2.

### UC-01 Đăng nhập

Actor: ACT-01 · Truy vết: QR09 · Tiền điều kiện: học sinh đã có tài khoản (UC-13).

1. Học sinh nhập tên đăng nhập và mật khẩu.
2. Hệ thống xác thực, tạo phiên gắn với `learner_id`.
3. Hệ thống hiển thị bài đang làm dở (nếu có) và đề xuất bài (UC-03).

- **2a. Sai thông tin:** báo lỗi chung, không tiết lộ tài khoản có tồn tại hay không.
- **Hậu điều kiện:** mọi truy vấn và mọi ngữ cảnh gửi LLM trong phiên chỉ dùng dữ liệu của `learner_id` này.

### UC-13 Đăng ký

Actor: ACT-01 · Truy vết: QR09 · Tiền điều kiện: chưa đăng nhập.

1. Học sinh chọn "Đăng ký" và nhập tên đăng nhập, mật khẩu, nhập lại mật khẩu, tên hiển thị, lớp (không bắt buộc).
2. Hệ thống validate từng trường theo bảng dưới.
3. Hệ thống tạo `learner` với `password_hash` băm bằng argon2id, tạo phiên và chuyển sang UC-01 bước 3.

| Trường | Quy tắc | Thông báo khi sai |
| --- | --- | --- |
| Tên đăng nhập | 3–50 ký tự; chữ không dấu, số, `.`, `_`; không trùng, **không phân biệt hoa thường** | "Tên đăng nhập này đã có người dùng" |
| Mật khẩu | Tối thiểu 8 ký tự; khớp ô nhập lại | "Mật khẩu cần ít nhất 8 ký tự" · "Hai mật khẩu chưa khớp" |
| Tên hiển thị | 1–50 ký tự | "Em hãy nhập tên hiển thị" |
| Lớp | Bỏ trống, hoặc 6–9 | "Lớp phải từ 6 đến 9" |

- **2a. Tên đã tồn tại:** **VD:** đã có `an.nguyen`, bạn khác gõ `An.Nguyen` → báo trùng, giữ nguyên các ô đã nhập trừ mật khẩu.
- **Ngoài phạm vi:** email, xác minh tài khoản, quên mật khẩu. Khi học sinh quên mật khẩu, nhóm dự án reset bằng script.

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

Quy tắc ban đầu, xét theo thứ tự R1 → R3 → R2 và dừng ở quy tắc đầu tiên khớp; R0 chỉ dùng khi chưa có bằng chứng:

| Quy tắc | Điều kiện | Bài được đề xuất |
| --- | --- | --- |
| R0 | Học sinh chưa hoàn thành bài nào và chưa có lỗi nào được ghi nhận | Bài chưa làm có độ khó thấp nhất (luồng 1a) |
| R1 | Cùng một loại lỗi xuất hiện ở ít nhất 2 trong 3 bài gần nhất của một kỹ năng | Bài chưa làm, cùng kỹ năng, cùng độ khó |
| R2 | Bài gần nhất của kỹ năng hoàn thành không trợ giúp | Bài cùng kỹ năng, độ khó cao hơn một bậc |
| R3 | Bài gần nhất hoàn thành có trợ giúp hoặc đã xem lời giải | Bài tương đương, để kiểm tra khả năng tự làm (SG3) |

Không còn bài chưa làm khớp quy tắc thì nới dần: bỏ điều kiện độ khó, rồi bỏ điều kiện kỹ năng, cuối cùng chọn bài đã làm lâu nhất. Lý do hiển thị luôn nêu rõ quy tắc nào đã được dùng.

### UC-04 Nhập bước giải

Actor: ACT-01 · Truy vết: BR02, BR14, QR07, QR08 · Tiền điều kiện: có `attempt` đang làm.

1. Hệ thống hiển thị đề và các bước trước đó.
2. Học sinh gõ phương trình tiếp theo bằng bàn phím và gửi.
3. Hệ thống lưu `solution_step` và `step_revision` rồi mới báo “đã lưu”.
4. Hệ thống thực hiện UC-05.

- **2a.** Học sinh có thể giải đến hết mà không mở gia sư (BR14).
- **3a. Lưu thất bại:** giữ nội dung ở client, báo chưa lưu, cho thử lại; không hiển thị “đã lưu”.
- **3b. Gửi trùng hoặc gửi đồng thời:** mọi lệnh ghi vào một bài làm đều khoá dòng `attempt` (`SELECT … FOR UPDATE`) rồi mới tính `position` và `revision_no`. Nội dung gửi lên trùng revision hiện hành thì hệ thống trả lại bước đó, không tạo dòng mới. **VD:** An bấm "Gửi" hai lần với `2x + 6 = 10` → danh sách bước vẫn chỉ có một bước này.

### UC-05 Kiểm tra bước giải

Actor: ACT-01 · Truy vết: BR03, BR04, BR05, BR16, QR01 · Kích hoạt: include từ UC-04, UC-06, hoặc học sinh bấm “Kiểm tra lại”.

1. Hệ thống gửi cặp (bước trước, bước hiện tại) cho Math Checker; bước đầu tiên được so với đề.
2. Checker phân tích cú pháp, kiểm tra hai phương trình có cùng tập nghiệm, rồi tìm các phép biến đổi nối chúng. Một bước được dùng **tối đa 2 phép** (tập phép ở ADR mục 5.1).
3. Hệ thống lưu `step_check` và hiển thị một trong **năm** trạng thái bằng chữ kèm biểu tượng (QR08), theo bảng dưới.
4. Nếu *Chưa đúng* và khớp một `error_type`: hệ thống chỉ ra chuyển tiếp bị ảnh hưởng và giải thích vì sao cần sửa, không đưa ra bước đúng (BR05).
5. Nếu bước là **kết luận đúng** và **mọi bước hiện hành đều *Hợp lệ***: `attempt` chuyển `completed`; `outcome` được suy ra trong view `attempt_summary` từ mức trợ giúp cao nhất đã dùng.
6. Hệ thống thực hiện UC-12.

| Trạng thái | `result` | Khi nào | Tính là bước hợp lệ? |
| --- | --- | --- | --- |
| *Hợp lệ* | `valid` | Cùng tập nghiệm với bước trước, nối được bằng ≤ 2 phép | Có |
| *Chưa đúng* | `invalid` | Khác tập nghiệm với bước trước | Không |
| *Bước quá dài* | `oversized_step` | Cùng tập nghiệm nhưng cần > 2 phép | Không |
| *Chưa hỗ trợ dạng nhập* | `unsupported_input` | Không phân tích được, có biến khác `x`, hoặc bậc > 1 | Không |
| *Không kiểm tra được* | `check_failed` | Checker lỗi hoặc quá 3 giây | Không (chưa biết) |

**Kết luận đúng** theo loại nghiệm của bài:

| `solution_kind` | Học sinh viết | VD |
| --- | --- | --- |
| `unique` | `x = a` với `a` là nghiệm | `x = 2` |
| `none` | Đẳng thức giữa hai hằng số, sai | `0 = 5`, `1 = 6` |
| `infinite` | Đẳng thức giữa hai hằng số, đúng | `0 = 0`, `6 = 6` |

- **2a. Cách giải khác nhưng hợp lệ** (ví dụ chia hai vế cho 2 trước khi phá ngoặc): trả *Hợp lệ* (BR03).
- **2b. Không phân tích được hoặc ngoài miền** (ví dụ có x²): *Chưa hỗ trợ dạng nhập*, kèm hướng dẫn cách nhập.
- **2c. Checker lỗi hoặc quá 3 giây:** *Không kiểm tra được*, giữ nguyên bước, cho thử lại. Nếu có gợi ý soạn sẵn phù hợp, hiện nút "Xem gợi ý"; học sinh bấm thì hiển thị và ghi `assistance_event` (`source = reviewed_hint`, `explicitly_requested = true`) (BR16).
- **2d. Bước quá dài:** **VD:** đề `2(x + 3) = 10`, An gõ ngay `x = 2`. Tập nghiệm khớp nhưng cần 3 phép (phá ngoặc, trừ 6, chia 2) → *"Bước quá dài: em hãy viết từng bước, mỗi bước tối đa 2 phép biến đổi"*. Bài chưa hoàn thành; An sửa hoặc xoá bước này (UC-06).
- **4a. Sai nhưng không nhận diện được lỗi:** báo bước không tương đương với bước trước và mời học sinh hỏi gia sư.
- **5a. Kết luận đúng nhưng còn bước chưa *Hợp lệ*:** bài chưa hoàn thành; hệ thống chỉ ra bước đầu tiên cần sửa. **VD:** Checker quá thời gian ở bước 2 (*Không kiểm tra được*); các bước sau vẫn *Hợp lệ* và An viết đến `x = 2` → *"Em đã ra nghiệm, nhưng bước 2 chưa được kiểm tra. Bấm Kiểm tra lại."*

### UC-06 Sửa bước đã nhập

Actor: ACT-01 · Truy vết: BR06 · Tiền điều kiện: bài làm có ít nhất một bước.

1. Học sinh chọn bước k và sửa.
2. Hệ thống thêm `step_revision` mới cho bước k; revision mới nhất tự động là bản hiện hành.
3. Kết quả kiểm tra cũ của bước k đến bước cuối tự hết hiệu lực vì không còn khớp cặp revision hiện hành (view `current_step_check`).
4. Hệ thống kiểm tra lại bước k rồi lần lượt các bước sau (UC-05) và hiển thị bước nào thay đổi trạng thái.

- **4a.** Học sinh có thể xoá các bước phía sau thay vì giữ lại (`removed_at`).
- **Hậu điều kiện:** các revision cũ được giữ làm bằng chứng số lần sửa (BR12).

### UC-07 Hỏi gia sư về một bước

Actor: ACT-01, ACT-02 · Truy vết: BR07, BR08, BR10, BR16, QR02–QR05, QR09 · Tiền điều kiện: có `attempt`; học sinh chọn một bước hoặc chính đề bài.

1. Học sinh gõ câu hỏi bằng tiếng Việt.
2. Hệ thống lưu tin nhắn vào luồng hội thoại của bước đó.
3. Hệ thống dựng ngữ cảnh chỉ từ dữ liệu của học sinh hiện tại: đề, các bước hiện hành và kết quả kiểm tra, tin nhắn trước trong luồng, tóm tắt `learner_skill_evidence`, mức trợ giúp đã dùng. Bằng chứng tính trên các bài khác, không gồm bài đang làm.
4. Hệ thống gửi ngữ cảnh và chỉ dẫn cho ACT-02: trả lời đúng câu hỏi, không tiết lộ bước tiếp theo, không khẳng định chắc chắn điều suy đoán về học sinh.
5. ACT-02 trả về câu trả lời.
6. Hệ thống trích các biến đổi toán học trong câu trả lời và kiểm bằng Checker; biến đổi không đạt không được gắn nhãn “đã kiểm chứng” (QR02).
7. Hệ thống hiển thị câu trả lời, lưu tin nhắn kèm ảnh chụp ngữ cảnh, ghi trợ giúp mức 1 và thực hiện UC-12.
8. Học sinh có thể hỏi tiếp trong cùng luồng; lặp lại từ bước 1.

- **5a. Câu hỏi mơ hồ:** gia sư nêu cách hiểu của mình và hỏi lại; học sinh xác nhận hoặc sửa, sau đó tiếp tục bước 3 (BR10).
- **5b. Học sinh sửa cách hiểu của gia sư** (“Không, em hỏi là…”): ghi nhận như một câu trả lời làm rõ, quay lại bước 3.
- **5c. LLM lỗi hoặc quá 30 giây:** báo gia sư tạm không khả dụng, giữ câu hỏi, cho thử lại, hiển thị gợi ý soạn sẵn phù hợp nếu có (BR16). Gợi ý soạn sẵn hiển thị ở đây được ghi `assistance_event` theo mức của gợi ý, `source = reviewed_hint`, `explicitly_requested = true` vì học sinh đã chủ động hỏi. Lỗi kết nối, HTTP 429 hoặc 5xx được thử lại 1 lần; quá thời gian thì không thử lại.
- **6a. Câu trả lời chứa nghiệm cuối hoặc bước tiếp theo khi chưa được yêu cầu:** sinh lại một lần; vẫn vi phạm thì thay bằng gợi ý soạn sẵn (QR05). Câu trả lời ở mức ≤ 3 vi phạm khi chứa: bước kế tiếp mà Solver tính từ bước hiện hành của học sinh, `x = <nghiệm>`, hoặc kết luận cuối của bài. Phương trình khác đề (ví dụ minh hoạ) không tính là vi phạm. VD: An ở bước `2x + 6 = 10` hỏi "Giờ em làm gì?"; LLM trả lời "Trừ 6 hai vế được `2x = 4`" → trùng bước Solver kế tiếp nên bị sinh lại.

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
2. View `learner_skill_evidence` tổng hợp từ `step_check`, `assistance_event` và `attempt`: số lần lỗi theo loại, số bài hoàn thành không trợ giúp và có trợ giúp, thời điểm luyện gần nhất. Không có bước ghi riêng, nên bằng chứng luôn khớp dữ liệu gốc.
3. Hệ thống không gán nhãn năng lực cố định; một lỗi đơn lẻ không được coi là quan niệm sai lâu dài.

- **Hậu điều kiện:** dữ liệu sẵn sàng cho UC-03 và cho ngữ cảnh của UC-07.

## 5. Database: mô hình dữ liệu

CSDL quan hệ (PostgreSQL 15+) gồm 15 bảng chia năm nhóm và 4 view suy ra; bài làm là trung tâm, mọi dữ liệu cá nhân đều truy về `learner` qua `attempt` hoặc `recommendation`.

| Nhóm | Bảng hoặc view | Phục vụ |
| --- | --- | --- |
| Người học | `learner` | UC-01, UC-13, QR09 |
| Nội dung đã duyệt | `skill`, `exercise`, `exercise_skill`, `error_type`, `reviewed_hint` | CON01, BR05, BR16 |
| Đề xuất và bài làm | `recommendation`, `attempt`, `solution_step`, `step_revision`, `step_check` | BR02–BR06, BR13–BR15 |
| Gia sư và trợ giúp | `tutor_thread`, `tutor_message`, `generated_transformation`, `assistance_event` | BR07–BR11, QR02 |
| View suy ra | `current_step_revision`, `current_step_check`, `attempt_summary`, `learner_skill_evidence` | BR06, BR12, BR13 |

```mermaid
erDiagram
  learner ||--o{ attempt : "làm"
  learner ||--o{ recommendation : "nhận"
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
  step_revision |o--o{ step_check : "là bước trước"
  error_type |o--o{ step_check : "nhận diện"
  attempt ||--o{ tutor_thread : "có"
  solution_step |o--o{ tutor_thread : "được hỏi"
  tutor_thread ||--|{ tutor_message : "chứa"
  step_revision |o--o{ tutor_message : "được bàn"
  reviewed_hint |o--o{ tutor_message : "dùng"
  tutor_message ||--o{ generated_transformation : "chứa"
  attempt ||--o{ assistance_event : "ghi"
  solution_step |o--o{ assistance_event : "tại"
  tutor_message |o--o{ assistance_event : "sinh ra"
```

ERD chỉ gồm bảng; bốn view ở mục 6.6 được dựng từ các bảng này. Bốn lựa chọn thiết kế chính:

- **Bước giải có phiên bản, không có con trỏ “hiện hành”:** `solution_step` là vị trí, `step_revision` là nội dung từng lần sửa và chỉ được thêm. Bản hiện hành là revision mới nhất, nên sửa bước chỉ cần một lệnh INSERT (BR06) và vẫn đếm được số lần sửa (BR12).
- **Kết quả kiểm tra gắn với cặp revision:** `step_check` ghi revision được kiểm và revision đứng trước. Khi bước trước bị sửa, kết quả cũ tự hết hiệu lực vì không còn khớp cặp hiện hành, không cần cập nhật cờ nào.
- **Trợ giúp ghi thành sự kiện:** `assistance_event` có mức và cờ yêu cầu rõ ràng, nên phân biệt được tự làm với có trợ giúp (BR12) và chặn được lời giải không được yêu cầu bằng CHECK (BR11).
- **Tổng hợp là view:** `outcome`, mức trợ giúp cao nhất và bằng chứng theo kỹ năng được tính từ dữ liệu gốc, không lưu trùng nên không thể lệch.

## 6. Định nghĩa bảng

Lược đồ gồm 15 bảng và 4 view trên PostgreSQL 15 trở lên; DDL dưới đây là định nghĩa chuẩn, có thể chạy theo đúng thứ tự xuất hiện.

### 6.1 Quy ước thiết kế

- **Khoá chính:** `BIGINT GENERATED ALWAYS AS IDENTITY`, tên `<bảng>_id`. Không dùng uuid vì hệ thống chỉ có một CSDL; quyền truy cập do kiểm tra phân quyền đảm bảo (QR09), không dựa vào id khó đoán.
- **Kiểu dữ liệu:** chuỗi `TEXT`, số nguyên `BIGINT`, thời gian `TIMESTAMPTZ`, boolean luôn `NOT NULL`, dữ liệu bán cấu trúc `JSONB`.
- **ENUM chỉ cho tập nhỏ, ổn định:** `content_status`, `solution_kind`, `message_sender`. Các tập còn có thể mở rộng (trạng thái bài làm, kết quả kiểm tra, loại yêu cầu, nguồn trợ giúp, mã quy tắc) dùng `TEXT` + `CHECK` để thêm giá trị không cần đổi kiểu.
- **Khoá ngoại:** mọi FK đều ghi rõ `ON DELETE` và đều có index (PostgreSQL không tự tạo). Dữ liệu của học sinh xoá dây chuyền từ `learner` để đáp ứng yêu cầu xoá dữ liệu cá nhân; nội dung đã duyệt dùng `RESTRICT` và được ngừng dùng bằng `status = 'retired'` thay vì xoá.
- **Chuẩn hoá trước:** giá trị suy ra được (bản hiện hành của bước, kết quả kiểm tra hiện hành, `outcome`, bằng chứng theo kỹ năng) là view, không lưu trùng. Chỉ chuyển sang materialized view khi đo thấy chậm.
- **Thứ tự:** sắp xếp theo `seq` và `revision_no`, không theo `created_at`, vì `now()` trả về thời điểm bắt đầu transaction nên nhiều dòng trong cùng transaction có cùng giá trị.
- **Không phân vùng:** khối lượng dự kiến của một dự án môn học thấp hơn nhiều ngưỡng cần phân vùng. JSONB chưa cần index GIN vì chỉ đọc nguyên khối.

**Thay đổi so với bản trước**

| Thay đổi | Lý do |
| --- | --- |
| `uuid` → `BIGINT` identity | Không cần id toàn cục hay khó đoán |
| Bỏ `solution_step.current_revision_id` | Bản hiện hành là revision có `revision_no` lớn nhất; bỏ được phụ thuộc vòng giữa hai bảng |
| Bỏ `step_check.is_current` | Suy ra được từ cặp revision hiện hành; tránh cập nhật hàng loạt mỗi khi sửa bước |
| Bỏ `attempt.max_assistance_level`, `outcome`, `last_activity_at` | Suy ra từ `assistance_event` và các bảng con; ngưỡng xếp `outcome` còn mở nên tính trong view dễ đổi |
| `learner_skill_evidence` từ bảng thành view | Là tổng hợp thuần, lưu riêng sẽ có nguy cơ lệch với dữ liệu gốc |
| 11 ENUM → 3 ENUM + `TEXT CHECK` | Tránh `ALTER TYPE` khi tập giá trị thay đổi |
| Thêm index cho mọi FK và `ON DELETE` cho mọi FK | Quy tắc của PostgreSQL |
| Thêm UNIQUE trên `LOWER(username)`, `equation_canonical` và tối đa một đề xuất đang hiển thị cho mỗi học sinh | Chặn trùng tài khoản, trùng đề, trùng đề xuất |
| Thêm CHECK `ended_at` khớp `status`, `request_kind` và `response_kind` khớp `sender` | Toàn vẹn dữ liệu ngay tại CSDL |
| Thêm oversized\_step vào step\_check.result và generated\_transformation.check\_result | Bước hợp lệ nhưng gộp quá 2 phép biến đổi (UC-05 luồng 2d) |
| Thay REVOKE bằng hai role và GRANT tường minh (mục 6.8) | REVOKE trên một role chưa từng được cấp quyền không có tác dụng |

### 6.2 Kiểu dữ liệu và người học

```sql
CREATE TYPE content_status AS ENUM ('draft', 'reviewed', 'retired');
CREATE TYPE solution_kind  AS ENUM ('unique', 'none', 'infinite');
CREATE TYPE message_sender AS ENUM ('learner', 'tutor', 'system');

CREATE TABLE learner (
  learner_id    BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  username      TEXT NOT NULL CHECK (LENGTH(username) BETWEEN 3 AND 50),
  password_hash TEXT NOT NULL,                           -- argon2id
  display_name  TEXT NOT NULL,
  grade         BIGINT CHECK (grade BETWEEN 6 AND 9),    -- tùy chọn
  last_login_at TIMESTAMPTZ,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX learner_username_lower_uq ON learner (LOWER(username));
```

### 6.3 Nội dung đã duyệt

```sql
CREATE TABLE skill (
  skill_id       BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  code           TEXT NOT NULL UNIQUE,                   -- EXPAND_BRACKETS, TRANSPOSE_TERM…
  name_vi        TEXT NOT NULL,
  description_vi TEXT,
  sort_order     BIGINT NOT NULL DEFAULT 0
);

CREATE TABLE exercise (
  exercise_id        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  code               TEXT NOT NULL UNIQUE,
  equation_text      TEXT NOT NULL,                      -- hiển thị: 2(x + 3) = 10
  equation_canonical TEXT NOT NULL UNIQUE,               -- cho Checker: Eq(2*(x + 3), 10)
  solution_kind      solution_kind NOT NULL,
  solution_value     TEXT,                               -- '2', '-3/4'
  difficulty         BIGINT NOT NULL CHECK (difficulty BETWEEN 1 AND 5),
  status             content_status NOT NULL DEFAULT 'draft',
  reviewed_by        TEXT,
  reviewed_at        TIMESTAMPTZ,
  created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK ((solution_kind = 'unique') = (solution_value IS NOT NULL)),
  CHECK (status <> 'reviewed' OR (reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL))
);
-- UC-02 chỉ liệt kê bài đã duyệt, lọc theo độ khó
CREATE INDEX exercise_reviewed_difficulty_idx ON exercise (difficulty) WHERE status = 'reviewed';

CREATE TABLE exercise_skill (
  exercise_id BIGINT NOT NULL REFERENCES exercise ON DELETE CASCADE,
  skill_id    BIGINT NOT NULL REFERENCES skill ON DELETE RESTRICT,
  PRIMARY KEY (exercise_id, skill_id)
);
CREATE INDEX ON exercise_skill (skill_id);

CREATE TABLE error_type (
  error_type_id  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  code           TEXT NOT NULL UNIQUE,                   -- DISTRIBUTE_PARTIAL, SIGN_ON_TRANSPOSE…
  skill_id       BIGINT NOT NULL REFERENCES skill ON DELETE RESTRICT,
  name_vi        TEXT NOT NULL,
  explanation_vi TEXT NOT NULL                           -- giải thích đã duyệt (BR05)
);
CREATE INDEX ON error_type (skill_id);

CREATE TABLE reviewed_hint (
  reviewed_hint_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  exercise_id      BIGINT REFERENCES exercise ON DELETE RESTRICT,
  skill_id         BIGINT REFERENCES skill ON DELETE RESTRICT,
  error_type_id    BIGINT REFERENCES error_type ON DELETE RESTRICT,
  level            BIGINT NOT NULL CHECK (level BETWEEN 1 AND 3),
  content_vi       TEXT NOT NULL,
  status           content_status NOT NULL DEFAULT 'draft',
  reviewed_by      TEXT,
  reviewed_at      TIMESTAMPTZ,
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (num_nonnulls(exercise_id, skill_id, error_type_id) >= 1),
  CHECK (status <> 'reviewed' OR (reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL))
);
CREATE INDEX ON reviewed_hint (exercise_id);
CREATE INDEX ON reviewed_hint (skill_id);
CREATE INDEX ON reviewed_hint (error_type_id);
```

### 6.4 Đề xuất và bài làm

`recommendation` đứng trước `attempt` vì `attempt` tham chiếu tới nó.

```sql
CREATE TABLE recommendation (
  recommendation_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  learner_id        BIGINT NOT NULL REFERENCES learner ON DELETE CASCADE,
  exercise_id       BIGINT NOT NULL REFERENCES exercise ON DELETE RESTRICT,
  rule_code         TEXT NOT NULL CHECK (rule_code IN ('R0', 'R1', 'R2', 'R3')),
  reason_vi         TEXT NOT NULL,                       -- lý do hiển thị (BR13)
  evidence_snapshot JSONB NOT NULL,                      -- số liệu dùng để quyết định
  status            TEXT NOT NULL DEFAULT 'shown'
                    CHECK (status IN ('shown', 'accepted', 'declined', 'expired')),
  closed_at         TIMESTAMPTZ,
  created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK ((status = 'shown') = (closed_at IS NULL))
);
CREATE INDEX ON recommendation (learner_id, created_at DESC);
CREATE INDEX ON recommendation (exercise_id);
-- mỗi học sinh tối đa một đề xuất đang hiển thị
CREATE UNIQUE INDEX recommendation_one_shown_uq ON recommendation (learner_id) WHERE status = 'shown';

CREATE TABLE attempt (
  attempt_id        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  learner_id        BIGINT NOT NULL REFERENCES learner ON DELETE CASCADE,
  exercise_id       BIGINT NOT NULL REFERENCES exercise ON DELETE RESTRICT,
  recommendation_id BIGINT UNIQUE REFERENCES recommendation ON DELETE SET NULL,
  status            TEXT NOT NULL DEFAULT 'in_progress'
                    CHECK (status IN ('in_progress', 'completed', 'abandoned')),
  created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
  ended_at          TIMESTAMPTZ,
  CHECK ((status = 'in_progress') = (ended_at IS NULL))
);
CREATE INDEX ON attempt (learner_id, created_at DESC);
CREATE INDEX ON attempt (exercise_id);
-- mỗi học sinh tối đa một bài đang làm cho mỗi đề
CREATE UNIQUE INDEX attempt_one_in_progress_uq ON attempt (learner_id, exercise_id)
  WHERE status = 'in_progress';

CREATE TABLE solution_step (
  solution_step_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  attempt_id       BIGINT NOT NULL REFERENCES attempt ON DELETE CASCADE,
  position         BIGINT NOT NULL CHECK (position >= 1),   -- đề bài là vị trí 0 ngầm định
  removed_at       TIMESTAMPTZ,
  UNIQUE (attempt_id, position)                             -- đồng thời là index cho FK
);

CREATE TABLE step_revision (
  step_revision_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  solution_step_id BIGINT NOT NULL REFERENCES solution_step ON DELETE CASCADE,
  revision_no      BIGINT NOT NULL CHECK (revision_no >= 1),
  input_text       TEXT NOT NULL,                           -- nguyên văn học sinh gõ
  parsed_expr      TEXT,                                    -- NULL khi không phân tích được
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (solution_step_id, revision_no)
);
-- revision chỉ được thêm, không được sửa (QR07)
-- mathcdt_app chỉ có SELECT, INSERT trên bảng này (mục 6.8)

CREATE TABLE step_check (
  step_check_id        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  step_revision_id     BIGINT NOT NULL REFERENCES step_revision ON DELETE CASCADE,
  previous_revision_id BIGINT REFERENCES step_revision ON DELETE CASCADE,  -- NULL: so với đề
  result               TEXT NOT NULL
                       CHECK (result IN ('valid', 'invalid', 'oversized_step',
                                          'unsupported_input', 'check_failed')),
  error_type_id        BIGINT REFERENCES error_type ON DELETE RESTRICT,
  feedback_vi          TEXT,
  details              JSONB NOT NULL DEFAULT '{}',          -- đầu ra Checker
  is_final_answer      BOOLEAN NOT NULL DEFAULT false,
  checker_version      TEXT NOT NULL,
  latency_ms           BIGINT CHECK (latency_ms >= 0),       -- đo QR06
  checked_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (error_type_id IS NULL OR result = 'invalid'),
  CHECK (NOT is_final_answer OR result = 'valid')
);
-- tra kết quả mới nhất của một cặp revision (view current_step_check)
CREATE INDEX ON step_check (step_revision_id, previous_revision_id, checked_at DESC);
CREATE INDEX ON step_check (previous_revision_id);
CREATE INDEX ON step_check (error_type_id) WHERE error_type_id IS NOT NULL;
```

Khi học sinh xoá bước rồi viết lại ở cùng vị trí, ứng dụng đặt lại `removed_at = NULL` và thêm revision mới, thay vì tạo dòng `solution_step` thứ hai.

### 6.5 Gia sư và trợ giúp

```sql
CREATE TABLE tutor_thread (
  tutor_thread_id  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  attempt_id       BIGINT NOT NULL REFERENCES attempt ON DELETE CASCADE,
  solution_step_id BIGINT REFERENCES solution_step ON DELETE CASCADE,  -- NULL: hỏi về đề
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE NULLS NOT DISTINCT (attempt_id, solution_step_id)            -- một luồng mỗi bước
);
CREATE INDEX ON tutor_thread (solution_step_id);

CREATE TABLE tutor_message (
  tutor_message_id  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  tutor_thread_id   BIGINT NOT NULL REFERENCES tutor_thread ON DELETE CASCADE,
  seq               BIGINT NOT NULL CHECK (seq >= 1),
  sender            message_sender NOT NULL,
  request_kind      TEXT CHECK (request_kind IN ('question', 'simpler', 'another_explanation',
                      'example', 'clarification_reply', 'hint', 'worked_step', 'full_solution')),
  response_kind     TEXT CHECK (response_kind IN ('answer', 'clarification_request', 'hint',
                      'worked_step', 'full_solution', 'unavailable_notice')),
  about_revision_id BIGINT REFERENCES step_revision ON DELETE SET NULL,
  content_vi        TEXT NOT NULL,
  status            TEXT NOT NULL DEFAULT 'ok'
                    CHECK (status IN ('ok', 'failed', 'fallback_reviewed')),
  reviewed_hint_id  BIGINT REFERENCES reviewed_hint ON DELETE RESTRICT,
  model_name        TEXT,
  model_version     TEXT,
  context_snapshot  JSONB,                                 -- ngữ cảnh gửi LLM (QR03, QR09)
  latency_ms        BIGINT CHECK (latency_ms >= 0),
  created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (tutor_thread_id, seq),
  CHECK ((sender = 'learner') = (request_kind IS NOT NULL)),
  CHECK ((sender = 'tutor') = (response_kind IS NOT NULL)),
  CHECK (status <> 'fallback_reviewed' OR reviewed_hint_id IS NOT NULL)
);
CREATE INDEX ON tutor_message (about_revision_id);
CREATE INDEX ON tutor_message (reviewed_hint_id) WHERE reviewed_hint_id IS NOT NULL;

CREATE TABLE generated_transformation (
  generated_transformation_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  tutor_message_id BIGINT NOT NULL REFERENCES tutor_message ON DELETE CASCADE,
  ordinal          BIGINT NOT NULL CHECK (ordinal >= 1),
  from_expr        TEXT NOT NULL,
  to_expr          TEXT NOT NULL,
  source           TEXT NOT NULL CHECK (source IN ('llm', 'solver')),
  check_result     TEXT NOT NULL
                   CHECK (check_result IN ('valid', 'invalid', 'oversized_step',
                                          'unsupported_input', 'check_failed')),
  is_verified      BOOLEAN GENERATED ALWAYS AS (check_result = 'valid') STORED,  -- QR02
  checker_version  TEXT NOT NULL,
  UNIQUE (tutor_message_id, ordinal)
);

CREATE TABLE assistance_event (
  assistance_event_id  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  attempt_id           BIGINT NOT NULL REFERENCES attempt ON DELETE CASCADE,
  solution_step_id     BIGINT REFERENCES solution_step ON DELETE CASCADE,
  tutor_message_id     BIGINT REFERENCES tutor_message ON DELETE CASCADE,
  level                BIGINT NOT NULL CHECK (level BETWEEN 1 AND 5),
  source               TEXT NOT NULL CHECK (source IN ('llm', 'reviewed_hint', 'solver')),
  explicitly_requested BOOLEAN NOT NULL,
  created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (level < 4 OR explicitly_requested)              -- BR11 ngay tại CSDL
);
CREATE INDEX ON assistance_event (attempt_id, level);
CREATE INDEX ON assistance_event (solution_step_id);
CREATE INDEX ON assistance_event (tutor_message_id);
```

### 6.6 View suy ra

Bốn view thay cho các cột và bảng tổng hợp của bản trước; ứng dụng luôn truy vấn chúng kèm `WHERE learner_id = …` hoặc `WHERE attempt_id = …`.

```sql
-- Bản hiện hành của mỗi bước = revision có revision_no lớn nhất
CREATE VIEW current_step_revision AS
SELECT DISTINCT ON (r.solution_step_id) r.*
FROM step_revision r
ORDER BY r.solution_step_id, r.revision_no DESC;

-- Kết quả kiểm tra hiện hành: lần kiểm tra mới nhất của cặp
-- (revision hiện hành của bước, revision hiện hành của bước còn hiệu lực ngay trước).
-- result IS NULL nghĩa là cặp này chưa được kiểm tra, ví dụ ngay sau khi sửa bước trước (UC-06).
CREATE VIEW current_step_check AS
WITH s AS (
  SELECT st.attempt_id, st.solution_step_id, st.position, cr.step_revision_id,
         LAG(cr.step_revision_id) OVER (PARTITION BY st.attempt_id ORDER BY st.position)
           AS expected_previous_revision_id
  FROM solution_step st
  JOIN current_step_revision cr ON cr.solution_step_id = st.solution_step_id
  WHERE st.removed_at IS NULL
)
SELECT s.attempt_id, s.solution_step_id, s.position, s.step_revision_id,
       c.step_check_id, c.result, c.error_type_id, c.feedback_vi, c.is_final_answer, c.checked_at
FROM s
LEFT JOIN LATERAL (
  SELECT sc.*
  FROM step_check sc
  WHERE sc.step_revision_id = s.step_revision_id
    AND sc.previous_revision_id IS NOT DISTINCT FROM s.expected_previous_revision_id
  ORDER BY sc.checked_at DESC
  LIMIT 1
) c ON true;

-- Tóm tắt bài làm: mức trợ giúp cao nhất, outcome, lần hoạt động gần nhất.
-- Ngưỡng outcome (mức 1 có tính là có trợ giúp không) chỉ cần sửa tại đây.
CREATE VIEW attempt_summary AS
SELECT a.*,
       ae.max_level AS max_assistance_level,
       CASE WHEN a.status <> 'completed' THEN NULL
            WHEN ae.max_level = 0 THEN 'unaided'
            WHEN ae.max_level <= 3 THEN 'assisted'
            ELSE 'shown_solution' END AS outcome,
       GREATEST(a.created_at, a.ended_at, act.last_revision_at, act.last_message_at)
         AS last_activity_at
FROM attempt a
CROSS JOIN LATERAL (
  SELECT COALESCE(MAX(e.level), 0) AS max_level
  FROM assistance_event e WHERE e.attempt_id = a.attempt_id
) ae
CROSS JOIN LATERAL (
  SELECT (SELECT MAX(r.created_at)
          FROM solution_step s JOIN step_revision r ON r.solution_step_id = s.solution_step_id
          WHERE s.attempt_id = a.attempt_id) AS last_revision_at,
         (SELECT MAX(m.created_at)
          FROM tutor_thread t JOIN tutor_message m ON m.tutor_thread_id = t.tutor_thread_id
          WHERE t.attempt_id = a.attempt_id) AS last_message_at
) act;

-- Bằng chứng luyện tập theo kỹ năng (BR12), dùng cho đề xuất và ngữ cảnh gia sư.
-- Không có cột trình độ hay xếp loại.
CREATE VIEW learner_skill_evidence AS
WITH o AS (
  SELECT a.learner_id, es.skill_id,
         COUNT(*) FILTER (WHERE a.outcome = 'unaided')        AS unaided_success_count,
         COUNT(*) FILTER (WHERE a.outcome = 'assisted')       AS assisted_success_count,
         COUNT(*) FILTER (WHERE a.outcome = 'shown_solution') AS shown_solution_count,
         MAX(a.ended_at)                                      AS last_completed_at
  FROM attempt_summary a
  JOIN exercise_skill es ON es.exercise_id = a.exercise_id
  WHERE a.status = 'completed'
  GROUP BY a.learner_id, es.skill_id
), e AS (
  SELECT a.learner_id, et.skill_id,
         COUNT(DISTINCT sc.step_revision_id)                          AS error_count,
         (ARRAY_AGG(sc.error_type_id ORDER BY sc.checked_at DESC))[1] AS last_error_type_id,
         MAX(sc.checked_at)                                           AS last_error_at
  FROM step_check sc
  JOIN error_type et   ON et.error_type_id = sc.error_type_id
  JOIN step_revision r ON r.step_revision_id = sc.step_revision_id
  JOIN solution_step s ON s.solution_step_id = r.solution_step_id
  JOIN attempt a       ON a.attempt_id = s.attempt_id
  GROUP BY a.learner_id, et.skill_id
)
SELECT COALESCE(o.learner_id, e.learner_id)  AS learner_id,
       COALESCE(o.skill_id, e.skill_id)      AS skill_id,
       COALESCE(o.unaided_success_count, 0)  AS unaided_success_count,
       COALESCE(o.assisted_success_count, 0) AS assisted_success_count,
       COALESCE(o.shown_solution_count, 0)   AS shown_solution_count,
       COALESCE(e.error_count, 0)            AS error_count,
       e.last_error_type_id,
       GREATEST(o.last_completed_at, e.last_error_at) AS last_practiced_at
FROM o
FULL JOIN e ON e.learner_id = o.learner_id AND e.skill_id = o.skill_id;
```

**Tách dữ liệu học sinh (QR09):** API luôn lọc theo `learner_id` của phiên. Có thể bật thêm Row-Level Security trên `learner`, `attempt`, `recommendation` theo `current_setting('app.learner_id')`. Các bảng con chỉ được truy cập qua `attempt` nên không cần lặp lại `learner_id`.

### 6.7 Dữ liệu mẫu

Các bản ghi dưới đây kể cùng một kịch bản: học sinh An giải `2(x + 3) = 10`, phá ngoặc sai ở bước 1, hỏi gia sư, sửa lại rồi hoàn thành có trợ giúp; sau đó nhận đề xuất bài tương tự. Khoá viết tắt (`L1`, `EX1`…) thay cho id `bigint` để dễ dò khoá ngoại; `created_at` chỉ ghi khi cần.

**`learner`**

| learner\_id | username | password\_hash | display\_name | grade | last\_login\_at |
| --- | --- | --- | --- | --- | --- |
| L1 | an.nguyen | `$argon2id$v=19$…` | Nguyễn Văn An | 8 | 2026-10-09 20:00+07 |

**`skill`**

| skill\_id | code | name\_vi | sort\_order |
| --- | --- | --- | --- |
| SK1 | EXPAND\_BRACKETS | Phá ngoặc | 1 |
| SK2 | TRANSPOSE\_TERM | Chuyển vế | 2 |
| SK3 | DIVIDE\_BOTH\_SIDES | Chia hai vế cho cùng một số | 3 |

**`exercise`**

| exercise\_id | code | equation\_text | equation\_canonical | solution\_kind | solution\_value | difficulty | status | reviewed\_by |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| EX1 | LE-001 | `2(x + 3) = 10` | `Eq(2*(x + 3), 10)` | unique | 2 | 2 | reviewed | gv.lan |
| EX2 | LE-002 | `3(x - 2) = 9` | `Eq(3*(x - 2), 9)` | unique | 5 | 2 | reviewed | gv.lan |
| EX3 | LE-017 | `2x + 1 = 2(x + 3)` | `Eq(2*x + 1, 2*(x + 3))` | none | NULL | 3 | reviewed | gv.lan |

EX3 minh hoạ CHECK: vô nghiệm nên `solution_value` phải là NULL.

**`exercise_skill`**

| exercise\_id | skill\_id |
| --- | --- |
| EX1 | SK1 |
| EX1 | SK2 |
| EX1 | SK3 |
| EX2 | SK1 |

**`error_type`**

| error\_type\_id | code | skill\_id | name\_vi | explanation\_vi |
| --- | --- | --- | --- | --- |
| ET1 | DISTRIBUTE\_PARTIAL | SK1 | Nhân phân phối thiếu hạng tử | Số đứng trước ngoặc phải nhân với mọi hạng tử trong ngoặc. |
| ET2 | SIGN\_ON\_TRANSPOSE | SK2 | Sai dấu khi chuyển vế | Chuyển một hạng tử sang vế kia thì phải đổi dấu hạng tử đó. |

**`reviewed_hint`**

| reviewed\_hint\_id | exercise\_id | skill\_id | error\_type\_id | level | content\_vi | status |
| --- | --- | --- | --- | --- | --- | --- |
| H1 | NULL | NULL | ET1 | 2 | Em kiểm tra xem số 2 đã nhân với những hạng tử nào trong ngoặc. | reviewed |
| H2 | EX1 | NULL | NULL | 3 | Nhân 2 với cả x và 3, rồi viết lại vế trái. | reviewed |

**`recommendation`**

| recommendation\_id | learner\_id | exercise\_id | rule\_code | reason\_vi | evidence\_snapshot | status | closed\_at |
| --- | --- | --- | --- | --- | --- | --- | --- |
| REC1 | L1 | EX2 | R3 | Bạn vừa giải một bài phá ngoặc có hỏi gia sư; thử bài tương tự này tự làm nhé. | `{"skill":"EXPAND_BRACKETS","last_outcome":"assisted","error_count":1}` | accepted | 2026-10-09 20:15+07 |

**`attempt`**

| attempt\_id | learner\_id | exercise\_id | recommendation\_id | status | created\_at | ended\_at |
| --- | --- | --- | --- | --- | --- | --- |
| A1 | L1 | EX1 | NULL | completed | 2026-10-09 20:05+07 | 2026-10-09 20:14+07 |
| A2 | L1 | EX2 | REC1 | in\_progress | 2026-10-09 20:16+07 | NULL |

**`solution_step`**

| solution\_step\_id | attempt\_id | position | removed\_at |
| --- | --- | --- | --- |
| S1 | A1 | 1 | NULL |
| S2 | A1 | 2 | NULL |
| S3 | A1 | 3 | NULL |

**`step_revision`**

| step\_revision\_id | solution\_step\_id | revision\_no | input\_text | parsed\_expr |
| --- | --- | --- | --- | --- |
| RV1 | S1 | 1 | `2x + 3 = 10` | `Eq(2*x + 3, 10)` |
| RV2 | S1 | 2 | `2x + 6 = 10` | `Eq(2*x + 6, 10)` |
| RV3 | S2 | 1 | `2x = 4` | `Eq(2*x, 4)` |
| RV4 | S3 | 1 | `x = 2` | `Eq(x, 2)` |

RV1 vẫn được giữ sau khi An sửa; RV2 có `revision_no` lớn hơn nên `current_step_revision` trả về RV2 cho S1.

**`step_check`**

| step\_check\_id | step\_revision\_id | previous\_revision\_id | result | error\_type\_id | feedback\_vi | details | is\_final\_answer | checker\_version | latency\_ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| C1 | RV1 | NULL | invalid | ET1 | Bước 1 chưa đúng: phép phá ngoặc chưa nhân 2 với mọi hạng tử. | `{"op":"expand","terms_in_bracket":2,"terms_multiplied":1}` | false | 0.3.1 | 85 |
| C2 | RV2 | NULL | valid | NULL | Hợp lệ | `{"op":"expand"}` | false | 0.3.1 | 70 |
| C3 | RV3 | RV2 | valid | NULL | Hợp lệ | `{"op":"subtract_both_sides","term":"6"}` | false | 0.3.1 | 64 |
| C4 | RV4 | RV3 | valid | NULL | Hợp lệ, đã tìm được nghiệm | `{"op":"divide_both_sides","by":"2"}` | true | 0.3.1 | 66 |

`current_step_check` của A1 trả về C2, C3, C4; C1 không xuất hiện vì RV1 không còn là bản hiện hành, nhưng vẫn được tính vào bằng chứng lỗi.

**`tutor_thread`**

| tutor\_thread\_id | attempt\_id | solution\_step\_id |
| --- | --- | --- |
| T1 | A1 | S1 |

**`tutor_message`**

| tutor\_message\_id | tutor\_thread\_id | seq | sender | request\_kind | response\_kind | about\_revision\_id | content\_vi | status | model\_name | latency\_ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| M1 | T1 | 1 | learner | question | NULL | RV1 | Tại sao phải nhân 2 với cả số 3? | ok | NULL | NULL |
| M2 | T1 | 2 | tutor | NULL | answer | RV1 | 2(x + 3) nghĩa là hai lần cả nhóm (x + 3), nên 2 nhân với x và cũng nhân với 3. Ví dụ: 3(x + 1) = 9 thành 3x + 3 = 9. Em thử viết lại bước 1 nhé. | ok | oss-llm (chưa chọn) | 2400 |

`context_snapshot` của M2 (rút gọn): `{"exercise":"LE-001","steps":[{"pos":1,"input":"2x + 3 = 10","result":"invalid","error":"DISTRIBUTE_PARTIAL"}],"evidence":{"EXPAND_BRACKETS":{"error_count":0}},"assistance_used":0}`.

Bộ dựng ngữ cảnh đọc `learner_skill_evidence` **sau khi loại bài đang làm**, nên `error_count = 0` dù C1 đã tồn tại: gia sư không coi lỗi vừa mắc là bằng chứng từ trước. Bản thân view vẫn đếm C1, như bảng kết quả view ở dưới.

**`generated_transformation`**

| generated\_transformation\_id | tutor\_message\_id | ordinal | from\_expr | to\_expr | source | check\_result | is\_verified | checker\_version |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| G1 | M2 | 1 | `3(x + 1) = 9` | `3x + 3 = 9` | llm | valid | true (sinh tự động) | 0.3.1 |

**`assistance_event`**

| assistance\_event\_id | attempt\_id | solution\_step\_id | tutor\_message\_id | level | source | explicitly\_requested |
| --- | --- | --- | --- | --- | --- | --- |
| AE1 | A1 | S1 | M2 | 1 | llm | true |

Một bản ghi `level = 4, explicitly_requested = false` sẽ bị CHECK từ chối (BR11).

**Kết quả các view**

`attempt_summary` cho A1: `max_assistance_level = 1`, `outcome = assisted`, `last_activity_at = 2026-10-09 20:14+07`.

`learner_skill_evidence` với `learner_id = L1`:

| learner\_id | skill\_id | unaided\_success\_count | assisted\_success\_count | shown\_solution\_count | error\_count | last\_error\_type\_id | last\_practiced\_at |
| --- | --- | --- | --- | --- | --- | --- | --- |
| L1 | SK1 | 0 | 1 | 0 | 1 | ET1 | 2026-10-09 20:14+07 |
| L1 | SK2 | 0 | 1 | 0 | 0 | NULL | 2026-10-09 20:14+07 |
| L1 | SK3 | 0 | 1 | 0 | 0 | NULL | 2026-10-09 20:14+07 |

### 6.8 Role và quyền truy cập

Ứng dụng chạy bằng `mathcdt_app`, chỉ được **thêm** vào các bảng ghi lịch sử; migration và seed chạy bằng `mathcdt_owner`. Chạy khối này sau khi đã tạo mọi bảng và view.

```sql
CREATE ROLE mathcdt_owner LOGIN;   -- sở hữu schema, chạy migration và seed
CREATE ROLE mathcdt_app   LOGIN;   -- backend dùng khi chạy

GRANT USAGE ON SCHEMA public TO mathcdt_app;

-- Nội dung đã duyệt: chỉ đọc
GRANT SELECT ON skill, exercise, exercise_skill, error_type, reviewed_hint TO mathcdt_app;

-- Bảng lịch sử: chỉ thêm, không sửa, không xoá (QR07)
GRANT SELECT, INSERT ON step_revision, step_check, tutor_message,
                        generated_transformation, assistance_event TO mathcdt_app;

-- Bảng có trạng thái thay đổi
GRANT SELECT, INSERT, UPDATE ON learner, recommendation, attempt,
                                solution_step, tutor_thread TO mathcdt_app;

GRANT SELECT ON current_step_revision, current_step_check,
                attempt_summary, learner_skill_evidence TO mathcdt_app;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO mathcdt_app;
```

Xoá dữ liệu một học sinh là thao tác quản trị, chạy bằng `mathcdt_owner` qua `DELETE FROM learner`, các bảng con xoá dây chuyền.

## 7. Truy vết QR và quyết định còn mở

Mỗi QR có ít nhất một điểm hiện thực cụ thể trong use case hoặc lược đồ; tám quyết định đã chốt ngày 18/10/2026, bốn quyết định còn mở không chặn việc bắt đầu cài đặt.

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

**Quyết định đã chốt**

| Quyết định | Chốt | Ở đâu |
| --- | --- | --- |
| Cơ chế danh tính | Học sinh tự đăng ký bằng tên đăng nhập và mật khẩu; không email, không quên mật khẩu tự phục vụ | UC-13 |
| Độ lớn một bước | Tối đa **2 phép biến đổi**; quá thì báo *Bước quá dài* | UC-05 |
| Thư viện Checker, Solver và định dạng nhập | SymPy; nhập văn bản thuần bằng bàn phím | ADR mục 5.1 |
| Lưu `context_snapshot` | Lưu đầy đủ, xoá dây chuyền theo `learner` | 6.5 |
| Ngưỡng và thứ tự đề xuất | R1: cùng lỗi ở ≥ 2 trong 3 bài gần nhất; xét R1 → R3 → R2; R0 khi chưa có bằng chứng | UC-03 |
| Tech stack | FastAPI + SymPy + PostgreSQL + Next.js | ADR mục 2 |
| LLM | Không bắt buộc mã nguồn mở; gọi qua adapter tương thích OpenAI, mỗi thành viên dùng model riêng | ADR mục 5.2 |
| Lớp mục tiêu | Tạm lớp 8 | Mục 1 |

**Quyết định còn mở**

1. Mức 1 (giải thích) có tính là “có trợ giúp” khi xếp `outcome` không; thiết kế hiện tại tính là có.
2. Ngưỡng R1–R3 có cần chỉnh sau khi có dữ liệu thật không (mặc định ở bảng trên).
3. Chốt lớp (hiện tạm lớp 8) và chương trình mục tiêu, quyết định danh mục `skill`, `error_type` và tiêu chí QR04.
4. Model cho bản demo cuối, cùng ngưỡng QR03, QR04 và thời gian phản hồi của gia sư (QR06).
