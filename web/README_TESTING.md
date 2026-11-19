# Hướng dẫn và hạn chế khi người khác thử nghiệm MathCDT

Tài liệu dành cho người tổ chức buổi thử nghiệm và người chạy dự án. Nội dung được đối chiếu với mã nguồn hiện tại; các hạn chế dưới đây vẫn cần tính đến dù giao diện đã hiển thị đầy đủ.

**Hình thức phù hợp hiện tại:** thử nghiệm có người hướng dẫn trên máy đã thiết lập sẵn. Muốn người dùng tự đăng ký, nhận email và truy cập từ máy khác cần hoàn thiện thêm cấu hình và luồng vận hành.

Hướng dẫn cài đặt chi tiết: [frontend](README.md), [backend và database](../server/README.md).

## 1. Các bất cập ảnh hưởng trực tiếp đến người thử

| Vấn đề hiện tại | Ảnh hưởng khi thử nghiệm | Cách chuẩn bị hoặc xử lý |
| --- | --- | --- |
| Email xác thực và khôi phục **chỉ được ghi vào log backend** | Người thử chờ Gmail nhưng không nhận được thư; không tự hoàn tất đăng ký hoặc khôi phục mật khẩu được. Câu thông báo trên giao diện có thể khiến họ hiểu rằng thư thật đã được gửi. | Người điều phối lấy đúng liên kết/mã cho từng người trong log. Thông báo hạn chế này trước buổi thử. Muốn thử luồng email thực tế phải triển khai gửi thư thật. |
| Cần chạy đồng thời frontend, backend và PostgreSQL | Chỉ mở frontend vẫn thấy form, nhưng đăng ký hoặc lưu bài có thể trả `503`. | Kiểm tra cả ba dịch vụ và các migration trước buổi thử. |
| Database cũ có thể thiếu migration tài khoản hoặc trợ giảng | Database có bảng `accounts` nhưng thiếu `email`/`password_hash` vẫn không đăng ký được. | Đối chiếu schema và áp dụng migration còn thiếu; giữ nguyên dữ liệu hiện có. |
| Cấu hình mặc định phục vụ cùng máy | `localhost` trên máy của người thử trỏ về máy họ. Gửi đường dẫn localhost qua tin nhắn không cho phép họ dùng máy chủ của bạn. | Chọn thử trực tiếp trên máy đã chuẩn bị, hoặc triển khai địa chỉ HTTPS dùng chung và kiểm tra lại toàn bộ luồng. |
| Trợ giảng phụ thuộc Gemini và cấu hình môi trường | Có thể làm bài bình thường nhưng phần trợ giảng không trả lời do thiếu key, lỗi quyền, quota hoặc timeout. | Nạp key vào môi trường tiến trình backend và thử trước một yêu cầu có kiểm soát. Ghi nhận riêng lỗi dịch vụ AI. |
| Dùng chung một tài khoản giữa nhiều người | Bài làm và hội thoại bị trộn. Một người đăng xuất hoặc đổi mật khẩu có thể làm các phiên khác của tài khoản đó mất hiệu lực. | Mỗi người dùng một tài khoản thử riêng; hạn chế các thao tác tài khoản trong lúc người khác đang dùng cùng tài khoản. |
| Bản nháp chưa gửi chỉ nằm trong bộ nhớ trang | Tải lại hoặc chuyển trang có thể mất phương trình đang nhập, câu hỏi và cách nghĩ chưa gửi. | Hướng dẫn gửi bước và chờ máy chủ xác nhận trước khi rời trang. Cảnh báo rời trang hiện chỉ theo dõi bản nháp phương trình; không bảo vệ mọi chuyển route hoặc câu hỏi chưa gửi. |
| Ngân hàng bài và bộ kiểm tra có phạm vi giới hạn | Seed development có bốn bài phương trình bậc nhất. Biểu thức ngoài phạm vi có thể trả “Chưa hỗ trợ”. | Dùng các bài trong ngân hàng và cách nhập được hướng dẫn. Phân biệt “Chưa hỗ trợ”, “Chưa tương đương” và “Chưa kiểm tra được”. |
| Thông báo `503` trên form còn chung chung | Người thử không biết backend chưa chạy, database chưa sẵn sàng hay thiếu schema. | Người điều phối kiểm tra trạng thái dịch vụ và log, thay vì chỉ yêu cầu người thử nhấn lại nhiều lần. |

## 2. Chuẩn bị môi trường trước buổi thử

### Máy và cấu hình

- Các lệnh bên dưới dành cho **PowerShell trên Windows**. Pixi của dự án hiện khai báo `win-64`; quy trình macOS/Linux chưa được xác nhận đầy đủ.
- Chuẩn bị Node.js, Docker Desktop và môi trường Python của dự án. Nếu chưa có `.pixi/envs/default`, chạy `pixi install` từ thư mục `MathCDT`.
- Chuẩn bị `.env` ở gốc dự án theo mẫu, với thông tin PostgreSQL và `SECRET_KEY` riêng. `DATABASE_URL` phải khớp cổng, tên database và thông tin đăng nhập của PostgreSQL. Không sao chép cấu hình bí mật từ máy người khác vào tài liệu.
- Cổng PostgreSQL được chọn qua `POSTGRES_PORT`. Máy phát triển hiện dùng `5434`; máy mới cần kiểm tra cấu hình của chính máy đó.
- `web/.env.local` cần có `MATHCDT_API_URL=http://127.0.0.1:8001` để khớp lệnh backend bên dưới. File mẫu frontend đã dùng cổng này.
- Đặt rõ `MATHCDT_BASE_URL=http://localhost:3000` trong môi trường backend. Nếu thiếu cấu hình, một số giá trị fallback trong mã vẫn dùng cổng `8000`.

### Database

Từ thư mục `MathCDT`, mở Docker Desktop rồi chạy:

```powershell
docker compose up -d postgres-dev
docker compose ps
```

Container cần ở trạng thái chạy và `healthy`. Với database mới, áp dụng các migration theo thứ tự sau, rồi nạp seed theo [hướng dẫn backend](../server/README.md):

1. `001_create_practice_schema.sql`
2. `002_add_account_credentials.sql`
3. `002_create_tutoring_exchanges.sql`
4. `server/seeds/dev_exercises.sql`

Với database đã có dữ liệu, kiểm tra migration nào còn thiếu trước khi chạy. Các migration không được thiết kế để chạy lặp tùy ý. Không reset hoặc xóa database chỉ để xử lý thông báo `503`.

README backend hiện có một ghi chú reset schema cho database development cũ. Không thực hiện bước reset đó nếu có dữ liệu cần giữ. Migration credentials thêm các cột `NOT NULL`; nếu bảng tài khoản cũ đã có bản ghi nhưng chưa có email/mật khẩu, người quản trị cần chuẩn bị kế hoạch chuyển đổi dữ liệu trước khi áp dụng migration.

Các bảng cần cho luồng chính gồm `accounts`, `exercises`, `practice_attempts`, `practice_steps`, `practice_checks` và `tutoring_exchanges`. Bảng tài khoản cần các cột `email`, `password_hash`, `verified_at`, `session_epoch` từ migration credentials.

### Backend và frontend

Terminal backend, tại thư mục **MathCDT**:

```powershell
.\.pixi\envs\default\python.exe -m pip install -r server/requirements.txt
$env:MATHCDT_BASE_URL = 'http://localhost:3000'
.\.pixi\envs\default\python.exe -m uvicorn server.src.app.dev:app --host 127.0.0.1 --port 8001
```

Giữ terminal này để đọc log xác thực. Dấu nhắc `(MathCDT)` chưa bảo đảm lệnh `python` đang dùng đúng môi trường; đường dẫn Python rõ ràng ở trên giúp tránh lỗi thiếu `uvicorn`.

Terminal frontend, tại thư mục **MathCDT/web**:

```powershell
npm.cmd install
if (!(Test-Path .env.local)) { Copy-Item .env.example .env.local }
npm.cmd run dev
```

Giữ một tiến trình cho mỗi dịch vụ. Lỗi `WinError 10048` khi chạy backend nghĩa là cổng đã có tiến trình sử dụng; kiểm tra dịch vụ đang chạy trước khi mở thêm. Khi sửa cấu hình môi trường, khởi động lại đúng dịch vụ để nạp cấu hình mới.

### Kiểm tra sẵn sàng

- Mở `http://127.0.0.1:8001/docs` và xác nhận tiêu đề **MathCDT API**. Cổng có phản hồi chưa bảo đảm đó là đúng dự án.
- Mở `http://localhost:3000/login` và xác nhận form hiển thị.
- `GET /api/auth/me` trả `401` khi chưa đăng nhập là kết quả bình thường. Kết quả này hoặc trang `/docs` hoạt động chưa chứng minh database đã sẵn sàng.
- Kiểm tra tài khoản, schema và bốn bài seed trên môi trường thử trước khi mời người khác.
- Kiểm tra một vòng đăng ký → xác thực → đăng nhập → lưu một bước → mở lại bài → đăng xuất bằng tài khoản thử của người tổ chức.

## 3. Xác thực email trong bản development

1. Người thử đăng ký bằng một tài khoản dành cho buổi thử.
2. Người điều phối đọc dòng `email to=...` trong terminal backend và lấy liên kết xác thực gắn với **đúng email** vừa đăng ký.
3. Người thử mở liên kết `/auth/verify?token=<MA_XAC_THUC_TU_LOG>`, nhấn **Xác nhận email**, rồi đăng nhập.
4. Nếu cần hướng dẫn mới, đăng nhập bằng đúng mật khẩu của tài khoản chưa xác thực sẽ tạo lại nội dung xác thực trong log. Đăng ký lại email đã tồn tại không tự gửi lại hướng dẫn.

Khôi phục mật khẩu cũng dùng log: chỉ tài khoản đã xác thực mới được tạo mã khôi phục. Người thử dán mã vào `/reset-password`; mã có hiệu lực 30 phút và chỉ dùng được một lần.

Người tổ chức cần truy cập được log. Nếu backend chạy nền trong phiên của một người khác, người thử sẽ không tự nhìn thấy nội dung này. Không đưa liên kết/mã thật vào README, ảnh báo lỗi hoặc tài liệu chia sẻ.

## 4. Lưu ý riêng cho trợ giảng Gemini

`GEMINI_API_KEY` phải có trong **biến môi trường của tiến trình backend** trước khi khởi động. Với entrypoint `server.src.app.dev`, mã hiện chỉ tự đọc `.env` gốc cho `DATABASE_URL` và `SECRET_KEY`. Chỉ thêm `GEMINI_API_KEY` hoặc `MATHCDT_BASE_URL` vào file `.env` chưa làm các giá trị đó tự được nạp vào tiến trình.

Người điều phối cấu hình key cục bộ và kiểm tra quyền/quota trước buổi thử. Không đưa key vào frontend, README hoặc dữ liệu báo lỗi.

Khi Gemini gặp lỗi, người thử vẫn có thể nhập và kiểm tra bước giải. Nếu mục tiêu là đánh giá trợ giảng, ghi lại lỗi này và thử lại khi dịch vụ sẵn sàng. Các phản hồi AI vẫn cần đánh giá chất lượng; có phản hồi không đồng nghĩa nội dung luôn đúng hoặc hữu ích.

## 5. Khi người thử dùng máy khác

Có hai cách tổ chức:

- **Mỗi người cài dự án trên máy riêng:** mỗi máy cần đủ frontend, backend, database, migration và cấu hình riêng; dữ liệu của các máy không tự đồng bộ với nhau.
- **Nhiều người dùng một máy chủ chung:** chuẩn bị URL HTTPS truy cập được, cấu hình frontend lắng nghe đúng mạng, backend riêng cho máy chủ và đặt `MATHCDT_BASE_URL` theo URL công khai đó. `MATHCDT_API_URL` là địa chỉ backend mà máy chủ frontend truy cập, không phải địa chỉ localhost của người thử.

Cookie phiên có `Secure`, `HttpOnly`, `SameSite=Lax`; proxy cũng kiểm tra `Origin`. Thử qua địa chỉ IP LAN bằng HTTP có thể gặp lỗi cookie hoặc đăng nhập. Luồng LAN, domain HTTPS và reverse proxy chưa được xác nhận bởi các kiểm thử localhost hiện tại; cần thử toàn bộ vòng đăng nhập/lưu bài/xác thực email trên đúng URL dự kiến trước buổi đánh giá.

## 6. Kịch bản đề nghị cho buổi thử

| Kịch bản | Kết quả cần quan sát |
| --- | --- |
| Đăng ký và xác thực | Có thông báo tiếp nhận, người thử mở đúng liên kết và đăng nhập thành công. Ghi lại việc cần người điều phối hỗ trợ lấy link. |
| Nhập mật khẩu sai hoặc chưa xác thực | Có hướng dẫn phù hợp; chưa mở dữ liệu học tập cá nhân. |
| Chọn bài và bắt đầu | Nút bắt đầu tạo một bài làm; tiếp tục mở đúng bài làm đã có. Không đoán attempt ID từ mã bài. |
| Giải bài có dấu ngoặc | Với `2(X+3)=10`, có thể thử `2X+6=10` → `2X=4` → `X=2`; mỗi bước chỉ được xem là đã lưu sau xác nhận máy chủ. |
| Sửa bước trước | Thử sửa bước đầu thành `2X+3=10`, xem phản hồi và kết quả kiểm tra lại các bước sau; lịch sử phiên bản cũ vẫn xem được. |
| Nhập ngoài phạm vi | Thử biểu thức có lũy thừa hoặc nhiều biến; ghi nhận “Chưa hỗ trợ” riêng với phép biến đổi sai. Dùng dấu chấm cho số thập phân và ký hiệu ASCII trong hướng dẫn nhập. |
| Hỏi trợ giảng | Chọn đúng bước, thử mức khái niệm/gợi ý, hỏi tiếp một phản hồi đã xuất bản. Chỉ yêu cầu hướng dẫn một bước hoặc lời giải đầy đủ khi chủ động chọn mức đó. |
| Mở lại bài | Sau khi bước đã lưu, tải lại hoặc mở từ lịch sử: bài làm và hội thoại đã lưu được phục hồi. |
| Mất kết nối | Trong một phiên thử có kiểm soát, kiểm tra thông báo lỗi và bản nháp còn trên trang; không ghi nhận bước chưa được xác nhận là đã lưu. |
| Tài khoản và thiết bị dùng chung | Mỗi người có tài khoản riêng; đăng xuất xong không xem được dữ liệu cá nhân của phiên vừa kết thúc. |
| Quên mật khẩu | Với tài khoản đã xác thực, lấy mã từ log, đặt lại mật khẩu và đăng nhập bằng mật khẩu mới. Các phiên trước mất hiệu lực. |
| Responsive và bàn phím | Thử desktop/mobile, menu điều hướng, Enter gửi, Shift + Enter xuống dòng và focus trong dialog. |

Bước và hội thoại được lưu theo tài khoản, không theo người đang ngồi trước máy. Kết thúc lượt thử cần nhấn **Đăng xuất**. Phiên backend có giới hạn 12 giờ; đóng trình duyệt không thay thế cho thao tác đăng xuất vì trình duyệt có thể khôi phục phiên.

## 7. Nhận diện lỗi thường gặp

| Biểu hiện | Kiểm tra trước |
| --- | --- |
| `No module named uvicorn` | Đường dẫn Python và việc cài `server/requirements.txt` vào đúng môi trường. |
| `WinError 10048` | Đã có backend hoặc dịch vụ khác giữ cổng. |
| Không nhận email | Bản hiện tại ghi email vào log; kiểm tra đúng terminal backend. |
| “Dịch vụ đang tạm gián đoạn” / `503` | Backend có chạy đúng cổng không, `MATHCDT_API_URL` có khớp không, PostgreSQL có healthy không, schema có đủ không. |
| `401` khi kiểm tra phiên trước đăng nhập | Đây là trạng thái chưa đăng nhập bình thường. `401` khi gửi form đăng nhập có thể là thông tin đăng nhập không đúng. |
| `403` | Đọc phản hồi cụ thể: có thể chưa xác thực email, phiên/CSRF không hợp lệ hoặc Origin không khớp. |
| `409` khi lưu bước | Bài làm đã thay đổi; dùng nút tải bản mới nhất và kiểm tra bản nháp trước khi gửi lại. |
| `404` khi mở bài làm | Kiểm tra attempt ID và tài khoản sở hữu; URL bài làm của người khác không phải đường dẫn chia sẻ công khai. |
| Trợ giảng lỗi nhưng vẫn làm bài được | Kiểm tra môi trường Gemini, quyền truy cập, quota và phản hồi lỗi dịch vụ. |

## 8. Ghi nhận kết quả và giới hạn kiểm thử

Ghi riêng lỗi môi trường và khó khăn thao tác để diễn giải kết quả đánh giá. Mẫu báo lỗi:

```text
Thời điểm:
Thiết bị / hệ điều hành / trình duyệt:
URL hoặc tên màn hình:
Mã người thử (không ghi mật khẩu hoặc token):
Các bước tái hiện:
Kết quả mong đợi:
Kết quả thực tế / nội dung thông báo:
HTTP status nếu có:
Ảnh chụp đã che thông tin nhạy cảm:
```

Kiểm thử frontend tự động dùng fixture HTTP. Chúng kiểm tra giao diện và giao thức dự kiến, chưa chứng minh email thật được chuyển đến Gmail, Gemini đang có quota, chất lượng lời giải AI đạt yêu cầu hoặc nhiều người dùng từ xa hoạt động ổn định.

## 9. Ưu tiên trước khi mở thử nghiệm rộng hơn

1. Gửi email thật, quản lý trạng thái gửi và giới hạn yêu cầu gửi lại/khôi phục trước khi mở đăng ký rộng rãi.
2. Chuẩn hóa cấu hình và kiểm tra sẵn sàng của backend/database/Gemini để giảm lỗi thiết lập.
3. Xác nhận toàn bộ luồng trên domain HTTPS dành cho người thử từ máy khác.
4. Cải thiện thông báo lỗi dịch vụ và khả năng giữ bản nháp chưa gửi.
5. Kiểm tra tải đồng thời, quota/chi phí AI và đánh giá chất lượng trợ giảng trên kịch bản thật.

Các mục này là công việc còn cần thực hiện hoặc xác nhận; việc có tài liệu hướng dẫn chưa làm các hạn chế tự được khắc phục.
