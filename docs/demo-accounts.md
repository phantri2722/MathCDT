# Danh sách Tài khoản & Hồ sơ Học sinh Demo (`mathcdt_dev`)

> **Lưu ý:** Tài liệu này được sinh tự động từ trạng thái thực tế của database `mathcdt_dev` qua [`server/seed_demo_data.py`](../server/seed_demo_data.py). Tổng cộng có **34 tài khoản** (1 admin, 2 giảng viên, 31 học sinh chia làm 7 nhóm chân dung A–G).

---

## 1. Tài khoản Quản trị & Giảng viên

| ID | Email | Vai trò | Mật khẩu | Ghi chú |
| --- | --- | --- | --- | --- |
| `1` | `admin@vnu.edu.vn` | `admin` | *(mật khẩu cũ trước khi seed)* | Quản trị viên — xem toàn bộ bài giao, 27 bài làm mẫu |
| `2` | `teacher@mathcdt.dev` | `teacher` | *(mật khẩu cũ trước khi seed)* | Giảng viên chính — tác giả 3 bài mẫu, đã giao 20 bài |
| `11` | `teacher2@mathcdt.dev` | `teacher` | `Demo@1234` | Giảng viên phụ — đã giao 1 bài |

---

## 2. Kịch bản gợi ý để demo AI Tạo & Giao bài cá nhân hóa

| Nhóm | Tên nhóm | Số HS | Mục đích demo AI |
| --- | --- | --- | --- |
| **A** | Yếu / Mất gốc Đại số cơ bản | 5 | AI nhận diện lỗi lặp lại (chuyển vế sai dấu, phân phối, phân số) → sinh gói bài ôn nền tảng độ khó 1–2; thử prompt chỉnh sửa *"hạ độ khó xuống mức 1"*. |
| **B** | Phụ thuộc trợ giảng AI | 4 | Có 3–4 lượt hỏi AI (`tutoring_exchanges`) và chưa tự giải độc lập → AI đề xuất bài tương đương yêu cầu làm không trợ giúp. |
| **C** | Trung bình / Lỗ hổng cục bộ | 5 | Chọn cả nhóm → AI tạo **nhiều bài khác nhau cá nhân hóa cho từng em** đúng lỗ hổng tuần này (bậc hai, trị tuyệt đối, hữu tỉ, hệ PT, hình học). |
| **D** | Khá / Chuyên đề THPT | 5 | AI tạo đồng loạt nhiều dạng toán (`derivative`, `integral`, `equation`, `evaluate`, `vector`) theo đúng chuyên đề mỗi em đang vướng. |
| **E** | Giỏi / Thử thách nâng cao | 4 | Độ khó 2–3 đạt ~100% → demo tinh chỉnh ngữ cảnh *"bỏ nhóm Giỏi ra khỏi bài cơ bản, tạo riêng bộ 3 bài thử thách độ khó 3"*. |
| **F** | Cold-start & Nghỉ học lâu | 6 | 3 em mới tinh (`0` bài) + 3 em nghỉ > 2 tuần có bài **quá hạn** → demo khởi tạo lộ trình mới và nhắc ôn tập. |
| **G** | Chưa xác thực email | 2 | Bị khóa chọn khi giao bài (hiển thị nhãn *"Chưa xác thực email"*). |

---

## 3. Chi tiết 31 tài khoản Học sinh

### Nhóm A — Yếu / Mất gốc Đại số cơ bản (5 học sinh)

| ID | Email | Mật khẩu | Bài giao (Quá hạn) | Bài làm (Xong / Dở) | Hoạt động cuối | Kỹ năng vững | Lỗi ghi nhận | Lượt AI | Đặc điểm demo |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `14` | `chi.le@student.mathcdt.dev` | `Demo@1234` | 1 | 6 (2 / 4) | 18/12/2026 | `linear-equation-balance` (2+/3-) | Sai dấu khi chuyển hạng tử (×3), Bỏ sót hạng tử khi phân phối (×1) | 0 | Làm được phương trình 1 bước nhưng lặp lại nhiều lần lỗi chuyển vế sai dấu và bỏ sót hạng tử khi phân phối. |
| `15` | `dung.pham@student.mathcdt.dev` | `Demo@1234` | 1 | 5 (1 / 4) | 18/12/2026 | `linear-equation-balance` (1+/0-) | Sai dấu khi chuyển hạng tử sau khi khai triển (×1), Chưa nhân hạng tử hằng khi phân phối (×1), Thiếu hạng tử chéo khi khai triển (×1), Nhầm hiệu hai bình phương với bình phương một hiệu (×1) | 0 | Vững 1 bước cơ bản; yếu cả hằng đẳng thức lẫn phân phối có dấu âm và chuyển vế sau khai triển. |
| `17` | `giang.vu@student.mathcdt.dev` | `Demo@1234` | 1 | 5 (2 / 3) | 17/12/2026 | `linear-equation-balance` (2+/0-) | Cộng trực tiếp hai mẫu số (×1), Sai hệ số khi thu gọn hai vế (×1), Thiếu hệ số khi khử mẫu (×1) | 0 | Vững phương trình 1 bước; hổng kiến thức phân số (cộng mẫu số, khử mẫu) và thu gọn hai vế. |
| `19` | `hieu.dang@student.mathcdt.dev` | `Demo@1234` | 1 | 5 (2 / 3) | 17/12/2026 | `linear-equation-balance` (2+/0-) | Sai hàng thập phân khi chia (×1), Đưa ra nghiệm khi còn mâu thuẫn (×1) | 0 | Vững 1 bước cơ bản; hay nhầm hàng thập phân, trường hợp vô nghiệm và cộng nhầm hệ số hai vế. |
| `20` | `khanh.bui@student.mathcdt.dev` | `Demo@1234` | 1 | 5 (1 / 4) | 17/12/2026 | `linear-equation-balance` (1+/1-) | Kết quả là bội thay vì ước (×1), Kết quả là ước thay vì bội (×1), Sai dấu khi chuyển hạng tử (×1), Thiếu một thừa số nguyên tố (×1) | 0 | Yếu số học cơ bản (ƯCLN, BCNN, phân tích thừa số nguyên tố) và sai dấu chuyển vế. |

### Nhóm B — Phụ thuộc trợ giảng AI (4 học sinh)

| ID | Email | Mật khẩu | Bài giao (Quá hạn) | Bài làm (Xong / Dở) | Hoạt động cuối | Kỹ năng vững | Lỗi ghi nhận | Lượt AI | Đặc điểm demo |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `21` | `lan.do@student.mathcdt.dev` | `Demo@1234` | 1 | 3 (3 / 0) | 16/12/2026 | `linear-equation-balance` (1+/0-) | — | 3 (`linear-equation-distribution`) | Đã có 3 lượt hỏi trợ giảng AI trên kỹ năng nhân phân phối, sửa đúng sau gợi ý nhưng chưa tự giải độc lập. |
| `22` | `linh.ngo@student.mathcdt.dev` | `Demo@1234` | 1 | 4 (4 / 0) | 17/12/2026 | `linear-equation-balance` (1+/0-) | — | 4 (`polynomial-expansion`) | Đã có 4 lượt hỏi trợ giảng AI trên kỹ năng khai triển đa thức, chưa có bài tự giải độc lập. |
| `23` | `long.duong@student.mathcdt.dev` | `Demo@1234` | 1 | 3 (3 / 0) | 16/12/2026 | `linear-equation-both-sides` (1+/0-) | — | 3 (`quadratic-equation`) | Đã có 3 lượt hỏi trợ giảng AI trên phương trình bậc hai (thường thiếu nghiệm âm trước khi được nhắc). |
| `24` | `mai.ly@student.mathcdt.dev` | `Demo@1234` | 1 | 3 (3 / 0) | 17/12/2026 | `linear-equation-balance` (1+/0-) | — | 3 (`linear-equation-fractions`) | Đã có 3 lượt hỏi trợ giảng AI trên phương trình chứa phân số (gồm bài do teacher2 giao). |

### Nhóm C — Trung bình / Lỗ hổng cục bộ (5 học sinh)

| ID | Email | Mật khẩu | Bài giao (Quá hạn) | Bài làm (Xong / Dở) | Hoạt động cuối | Kỹ năng vững | Lỗi ghi nhận | Lượt AI | Đặc điểm demo |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `3` | `student@mathcdt.dev` | *(mật khẩu cũ trước khi seed)* | 3 | 7 (4 / 3) | 18/12/2026 | `linear-equation-balance` (2+/0-), `linear-equation-both-sides` (1+/0-), `linear-equation-distribution` (1+/0-) | Thiếu nhánh trị tuyệt đối (×1), Thiếu hạng tử chéo khi khai triển (×1), Thiếu nghiệm âm (×1) | 0 | Tài khoản HS mặc định: vững bậc nhất cơ bản; gần đây vướng phương trình bậc hai và trị tuyệt đối. |
| `13` | `binh.tran@student.mathcdt.dev` | `Demo@1234` | 2 | 7 (4 / 3) | 18/12/2026 | `linear-equation-balance` (2+/0-), `linear-equation-distribution` (1+/0-), `polynomial-expansion` (1+/0-) | Nhầm hiệu hai bình phương với bình phương một hiệu (×1), Giá trị làm mẫu số bằng không (×1) | 0 | Tiến bộ rõ ở phương trình phân phối (từng sai rồi tự sửa); hiện vướng phương trình hữu tỉ và phân tích nhân tử. |
| `16` | `em.hoang@student.mathcdt.dev` | `Demo@1234` | 1 | 6 (4 / 2) | 17/12/2026 | `linear-equation-balance` (1+/0-), `linear-equation-distribution` (1+/0-), `polynomial-expansion` (2+/0-) | Chọn khoảng nghiệm bên ngoài (×1) | 0 | Vững phương trình bậc nhất & khai triển; đang làm dở bài công khai và vướng bất phương trình bậc hai. |
| `25` | `minh.truong@student.mathcdt.dev` | `Demo@1234` | 0 | 6 (4 / 2) | 17/12/2026 | `linear-equation-balance` (2+/0-), `linear-equation-distribution` (1+/0-), `pythagorean-length` (1+/0-) | Cặp giá trị không thỏa cả hai phương trình (×1) | 0 | Đã khắc phục lỗi chuyển vế bậc nhất, làm được Pythagore; hiện vướng hệ phương trình 2 ẩn. |
| `26` | `nam.phan@student.mathcdt.dev` | `Demo@1234` | 0 | 7 (4 / 3) | 18/12/2026 | `linear-equation-balance` (2+/0-), `polynomial-expansion` (1+/0-), `polynomial-factorization` (1+/0-) | Thừa một bước trong dãy (×1), Thiếu bình phương của bán kính (×1) | 0 | Vững cơ bản và phân tích nhân tử; hiện nhầm công thức diện tích hình tròn và số hạng cấp số cộng. |

### Nhóm D — Khá / Đang mở rộng chuyên đề THPT (5 học sinh)

| ID | Email | Mật khẩu | Bài giao (Quá hạn) | Bài làm (Xong / Dở) | Hoạt động cuối | Kỹ năng vững | Lỗi ghi nhận | Lượt AI | Đặc điểm demo |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `27` | `nga.dinh@student.mathcdt.dev` | `Demo@1234` | 0 | 6 (4 / 2) | 17/12/2026 | `linear-equation-both-sides` (1+/0-), `polynomial-derivative` (2+/0-), `polynomial-expansion` (1+/0-) | Thiếu hệ số của nguyên hàm (×1), Thiếu một hạng tử của đạo hàm tích (×1) | 0 | Vững Đại số và đạo hàm đa thức; đang luyện đạo hàm tích và nguyên hàm (còn lỗi quy tắc tích & hệ số nguyên hàm). |
| `28` | `ngoc.huynh@student.mathcdt.dev` | `Demo@1234` | 0 | 6 (4 / 2) | 18/12/2026 | `linear-equation-distribution` (1+/0-), `set-intersection` (1+/0-), `set-union` (1+/0-), `vector-addition` (1+/0-) | Sai dấu hạng tử lượng giác (×1), Sai tổng các tích thành phần (×1) | 0 | Vững phép toán tập hợp & cộng vectơ; đang vướng tích vô hướng và dấu nguyên hàm lượng giác. |
| `29` | `nhung.cao@student.mathcdt.dev` | `Demo@1234` | 0 | 6 (4 / 2) | 17/12/2026 | `exponential-equation` (2+/0-), `linear-equation-balance` (1+/0-), `linear-equation-fractions` (1+/0-) | Sai số hạng đầu khi thế công sai (×1), Sai kết quả khi đổi dạng lũy thừa (×1) | 0 | Thành thạo phương trình mũ; đang vướng đổi dạng logarit và hệ cấp số cộng. |
| `30` | `phong.trinh@student.mathcdt.dev` | `Demo@1234` | 0 | 7 (4 / 3) | 18/12/2026 | `fraction-arithmetic` (1+/0-), `greatest-common-divisor` (1+/0-), `least-common-multiple` (1+/0-), `linear-equation-both-sides` (1+/0-) | Cộng trực tiếp các số dưới căn (×1), Thiếu hệ số ở mẫu sau khi trục căn (×1), Sai hệ số khi đưa thừa số ra ngoài căn (×1) | 0 | Vững phân số, ƯCLN/BCNN; đang luyện chuyên đề căn thức (còn lỗi rút gọn, trục căn và cộng căn). |
| `32` | `phuong.luong@student.mathcdt.dev` | `Demo@1234` | 0 | 5 (3 / 2) | 18/12/2026 | `factorial-evaluation` (1+/0-), `linear-equation-distribution` (1+/0-), `polynomial-factorization` (1+/0-) | Đếm cả các hoán vị trong từng nhóm (×1), Đảo tỉ số xác suất (×1) | 0 | Vững giai thừa và Đại số cơ bản; đang vướng tổ hợp và xác suất. |

### Nhóm E — Giỏi / Sẵn sàng thử thách nâng cao (4 học sinh)

| ID | Email | Mật khẩu | Bài giao (Quá hạn) | Bài làm (Xong / Dở) | Hoạt động cuối | Kỹ năng vững | Lỗi ghi nhận | Lượt AI | Đặc điểm demo |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `12` | `an.nguyen@student.mathcdt.dev` | `Demo@1234` | 2 | 10 (10 / 0) | 17/12/2026 | `inequality-solution-set` (1+/0-), `linear-equation-both-sides` (1+/0-), `linear-equation-distribution` (3+/0-), `linear-system` (1+/0-), `polynomial-derivative` (1+/0-), `polynomial-expansion` (1+/0-), `polynomial-factorization` (1+/0-), `product-rule-derivative` (1+/0-) | — | 0 | Hoàn thành 10 bài độc lập độ khó 2–3 (đa bước, hệ PT, bất PT, đạo hàm tích) với độ chính xác 100%. |
| `18` | `ha.vo@student.mathcdt.dev` | `Demo@1234` | 1 | 9 (9 / 0) | 17/12/2026 | `exponential-equation` (1+/0-), `fraction-arithmetic` (1+/0-), `linear-equation-distribution` (2+/0-), `linear-equation-fractions` (2+/0-), `logarithmic-equation` (1+/0-), `polynomial-antiderivative` (1+/0-), `quadratic-equation` (1+/0-) | — | 0 | Hoàn thành 9 bài độc lập độ khó 2–3 (phân số đa bước, bậc hai, logarit, nguyên hàm) không cần trợ giúp. |
| `33` | `quang.mai@student.mathcdt.dev` | `Demo@1234` | 0 | 8 (8 / 0) | 17/12/2026 | `absolute-value-equation` (1+/0-), `linear-equation-both-sides` (1+/0-), `linear-equation-distribution` (1+/0-), `polynomial-derivative` (1+/0-), `polynomial-factorization` (1+/0-), `radical-combination` (1+/0-), `rational-equation` (1+/0-), `vector-dot-product` (1+/0-) | — | 0 | Hoàn thành 8 bài độc lập trải đều Đại số nâng cao, căn thức, đạo hàm và vectơ. |
| `34` | `son.chu@student.mathcdt.dev` | `Demo@1234` | 0 | 8 (8 / 0) | 17/12/2026 | `combination-count` (1+/0-), `combination-probability` (1+/0-), `linear-equation-distribution` (2+/0-), `polynomial-expansion` (1+/0-), `prime-factorization` (1+/0-), `set-intersection` (1+/0-), `trigonometric-antiderivative` (1+/0-) | — | 0 | Hoàn thành 8 bài độc lập trải đều đa bước, số học, xác suất, nguyên hàm lượng giác và tập hợp. |

### Nhóm F — Cold-start & Nghỉ học lâu ngày (6 học sinh)

| ID | Email | Mật khẩu | Bài giao (Quá hạn) | Bài làm (Xong / Dở) | Hoạt động cuối | Kỹ năng vững | Lỗi ghi nhận | Lượt AI | Đặc điểm demo |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `31` | `phuc.ta@student.mathcdt.dev` | `Demo@1234` | 0 | 0 (0 / 0) | — | — | — | 0 | Chưa có bài làm và chưa được giao bài — dùng để demo khởi tạo lộ trình cho học sinh mới. |
| `35` | `tam.la@student.mathcdt.dev` | `Demo@1234` | 0 | 0 (0 / 0) | — | — | — | 0 | Chưa có bài làm và chưa được giao bài — dùng để demo khởi tạo lộ trình cho học sinh mới. |
| `36` | `thao.kieu@student.mathcdt.dev` | `Demo@1234` | 0 | 0 (0 / 0) | — | — | — | 0 | Chưa có bài làm và chưa được giao bài — dùng để demo khởi tạo lộ trình cho học sinh mới. |
| `37` | `trang.ton@student.mathcdt.dev` | `Demo@1234` | 1 (1 quá hạn) | 2 (1 / 1) | 26/11/2026 | `linear-equation-balance` (1+/1-) | Sai dấu khi chuyển hạng tử (×1) | 0 | Hoạt động gần nhất cách đây > 3 tuần; đang có 1 bài giao quá hạn chưa làm. |
| `38` | `tuan.ha@student.mathcdt.dev` | `Demo@1234` | 1 (1 quá hạn) | 2 (1 / 1) | 29/11/2026 | `linear-equation-balance` (1+/0-) | Thiếu hạng tử chéo khi khai triển (×1) | 0 | Hoạt động gần nhất cách đây ~3 tuần; đang có 1 bài giao quá hạn chưa làm. |
| `39` | `yen.chau@student.mathcdt.dev` | `Demo@1234` | 1 (1 quá hạn) | 2 (1 / 1) | 30/11/2026 | `linear-equation-distribution` (1+/0-) | — | 0 | Hoạt động gần nhất cách đây ~3 tuần; có 1 bài làm dở cũ và 1 bài giao quá hạn. |

### Nhóm G — Chưa xác thực email (2 học sinh)

| ID | Email | Mật khẩu | Bài giao (Quá hạn) | Bài làm (Xong / Dở) | Hoạt động cuối | Kỹ năng vững | Lỗi ghi nhận | Lượt AI | Đặc điểm demo |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `40` | `quan.unverified@student.mathcdt.dev` | `Demo@1234` | 0 | 0 (0 / 0) | — | — | — | 0 | Tài khoản chưa xác thực email — bị khóa chọn khi giao bài. |
| `41` | `vy.unverified@student.mathcdt.dev` | `Demo@1234` | 0 | 0 (0 / 0) | — | — | — | 0 | Tài khoản chưa xác thực email — bị khóa chọn khi giao bài. |
