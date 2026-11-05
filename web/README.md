# MathCDT frontend

Frontend v1 cho học sinh: tài khoản email, luyện tập phương trình từng bước, phản hồi từ bộ kiểm tra, trợ giảng theo mức hỗ trợ và mở lại bài làm. Sử dụng Next.js App Router, React, TypeScript, Tailwind CSS v4 và Lucide React.

Khi mời người khác chạy thử, xem [hướng dẫn thử nghiệm và các hạn chế hiện tại](README_TESTING.md), gồm email xác thực, thiết lập môi trường, truy cập từ máy khác và kịch bản kiểm tra.

## Chạy cùng backend

1. Thiết lập database, migrations và seed bài tập theo [hướng dẫn backend](../server/README.md). Backend không có tài khoản đăng nhập mặc định hoặc cơ chế bỏ qua xác thực.
2. Mở terminal tại thư mục gốc `MathCDT` (nơi có `server/`, `web/` và `pixi.toml`). Nếu terminal đang ở `MathCDT/web`, chạy `cd ..` trước. Cài dependency và khởi động backend bằng đúng Python của môi trường dự án:

   ```powershell
   .\.pixi\envs\default\python.exe -m pip install -r server/requirements.txt
   $env:MATHCDT_BASE_URL = 'http://localhost:3000'
   .\.pixi\envs\default\python.exe -m uvicorn server.src.app.dev:app --host 127.0.0.1 --port 8001
   ```

   Các lệnh trên dùng môi trường Pixi đã tạo tại `.pixi/envs/default`. Nếu chưa có môi trường này, chạy `pixi install` từ `MathCDT` trước. Dấu nhắc `(MathCDT)` không bảo đảm lệnh `python` đang trỏ tới môi trường đó; dùng đường dẫn đầy đủ như trên để tránh chạy nhầm `C:\Python314\python.exe`. File `.env` ở gốc dự án cần có `DATABASE_URL` và `SECRET_KEY` (ít nhất 32 byte) theo hướng dẫn backend. Giữ terminal backend đang chạy.

3. Mở terminal khác tại `MathCDT/web` và chạy frontend:

   ```powershell
   npm.cmd install
   if (!(Test-Path .env.local)) { Copy-Item .env.example .env.local }
   npm.cmd run dev
   ```

   Trong `web/.env.local`, đặt `MATHCDT_API_URL=http://127.0.0.1:8001` để khớp cổng backend ở bước 2. Nếu vừa sửa cấu hình khi frontend đang chạy, khởi động lại frontend.

4. Mở `http://localhost:3000`. Trên macOS/Linux dùng `npm` thay cho `npm.cmd` và `cp` thay cho `Copy-Item`.

`MATHCDT_API_URL` trong `.env.local` là địa chỉ backend **phía server**; file `.env.example` dùng `http://127.0.0.1:8001` để khớp lệnh chạy ở trên. Trình duyệt gọi `/api/*` cùng origin với frontend; proxy Next.js chuyển tiếp cookie phiên HttpOnly và CSRF tới các endpoint được phép. Không cần đưa địa chỉ backend hoặc token bí mật vào `NEXT_PUBLIC_*`. Giữ nguyên cùng hostname khi đăng nhập và học tập.

Các lệnh trên dùng cổng `8001` vì cổng `8000` trên máy phát triển đang được ứng dụng khác sử dụng. Cấu hình local hiện cũng dùng cổng `8001`; không sao chép đè `.env.local` đã chỉnh. Nếu chọn cổng khác, sửa cả `--port` của backend và `MATHCDT_API_URL` của frontend cho khớp. PostgreSQL phải đang chạy theo [hướng dẫn backend](../server/README.md).

Đặt `MATHCDT_BASE_URL=http://localhost:3000` ở môi trường backend để liên kết xác thực dẫn về frontend. Backend hiện ghi email xác thực/khôi phục vào log development; chưa tích hợp dịch vụ gửi thư thật. Liên kết xác thực dùng `/auth/verify?token=...`. Email khôi phục hiện chứa mã dạng văn bản, có thể dán vào `/reset-password`. Không chia sẻ log chứa các mã này.

## Các route

| Route | Chức năng |
| --- | --- |
| `/` | Mở đăng nhập ngay; tự chuyển tới bài tập khi phiên còn hợp lệ |
| `/login` | Đăng nhập và quay về trang học tập được yêu cầu trước đó; form vẫn hiển thị khi backend gián đoạn, kèm nút thử kết nối lại |
| `/register` | Đăng ký, xác nhận mật khẩu và hướng dẫn xác thực email |
| `/verify-email?token=...` | Xác thực email khi người dùng nhấn nút xác nhận |
| `/auth/verify?token=...` | Alias tương thích liên kết backend |
| `/forgot-password` | Yêu cầu mã khôi phục, không tiết lộ email có tồn tại hay không |
| `/reset-password` | Dán mã, nhập và xác nhận mật khẩu mới |
| `/auth/reset?token=...` | Alias hỗ trợ mã trên URL |
| `/exercises` | Tìm kiếm không dấu, lọc, đề xuất từ backend, tạo lần luyện mới hoặc tiếp tục |
| `/practice/[attemptId]` | Bài làm có ID số do backend cấp; gửi/sửa bước, lịch sử phiên bản, trợ giảng |
| `/history` | Mọi lần luyện của tài khoản, lọc trạng thái và mở lại bài làm |
| `/api/[...path]` | Proxy API giới hạn endpoint và HTTP method |

Các URL demo cũ `/practice/linear-*` chuyển về `/exercises`. Không tạo bài làm chỉ bằng việc render hoặc mở một đường dẫn. Nút “Bắt đầu”/“Luyện lại” tạo một attempt mới; “Tiếp tục”/“Xem lại” mở đúng attempt đã lưu. Trang không tồn tại và bài làm không thuộc tài khoản có trạng thái riêng.

## Hành vi học tập

- Nhập một phương trình rồi nhấn Enter để gửi; Shift + Enter xuống dòng. Giao diện hiển thị biến `X`, chuyển về `x` khi gửi phương trình cho bộ kiểm tra. Câu hỏi và cách nghĩ của học sinh được giữ nguyên.
- Chỉ hiển thị “Đã lưu trên máy chủ” sau phản hồi thành công. Lỗi gửi giữ nguyên bản nháp. Yêu cầu chưa rõ kết quả được thử lại với cùng idempotency key và nội dung; không tự tạo thêm lần ghi.
- Khi có xung đột phiên bản, người học tải bản mới nhất và kiểm tra bản nháp trước khi gửi tiếp. Phản hồi mỗi bước gắn đúng ID bước, bước liền trước và check trong `current_path`; không suy luận kết quả toán học trên frontend.
- Phân biệt hợp lệ, chưa tương đương, chưa hỗ trợ, chưa kiểm tra được và kết quả không còn khớp. Các phiên bản cũ và check cũ vẫn xem được. Trạng thái hoàn thành do backend quyết định.
- Trợ giảng có bốn mức: khái niệm, gợi ý, hướng dẫn một bước, lời giải đầy đủ. Có thể chọn cách trình bày, nhập cách nghĩ và hỏi tiếp một phản hồi đã xuất bản. “Ví dụ tương tự” chỉ khả dụng với mức khái niệm/gợi ý.
- Lịch sử hội thoại được đọc lại từ backend. Chỉ phản hồi `published` được hiển thị; yêu cầu chờ được kiểm tra bằng GET có giới hạn, không tự gọi mô hình lần nữa. Trao đổi thuộc phiên bản cũ được đánh dấu theo dữ liệu backend.
- Lỗi trợ giảng không chặn nhập bước giải. Hết phiên sẽ đóng vùng dữ liệu cá nhân và yêu cầu đăng nhập lại. Đăng xuất qua API, không lưu mật khẩu, cookie phiên, CSRF hay bài làm trong localStorage.

## Cấu trúc

```text
src/
  app/                  # Route tài khoản, trang học tập và proxy API
  features/accounts/    # Form tài khoản, AuthProvider, AuthGate
  features/exercises/   # Danh sách, tìm kiếm, bộ lọc và đề xuất
  features/practice/    # Không gian bài làm, lịch sử và hội thoại
  shared/api/           # HTTP client, CSRF, timeout và lỗi dịch vụ
  shared/learning/      # DTO adapter, state theo tài khoản, ghi có phiên bản
  shared/layout/        # Sidebar, breadcrumb, menu mobile và đăng xuất
  shared/ui/            # Button, Tag, lựa chọn, dialog và trạng thái trang
```

Palette và Tailwind tokens dùng chung nằm trong `src/app/globals.css`. Toàn bộ chữ và công thức dùng **Be Vietnam Pro**, đóng gói sẵn đầy đủ ký tự Latin/tiếng Việt ở bốn độ đậm 400/500/600/700 trong `src/app/fonts/be-vietnam-pro/`. Giấy phép OFL đi kèm. Giao diện hỗ trợ desktop, tablet và mobile.

## Build và kiểm thử

```powershell
npm.cmd run build
npm.cmd run typecheck
npm.cmd start
```

Playwright dùng Chrome đã cài sẵn. Có thể chọn Edge bằng `$env:PLAYWRIGHT_CHANNEL = 'msedge'`.

```powershell
# Sau khi build, tự chạy production server cổng 3100
npm.cmd run test:e2e

# Hoặc kiểm tra một server đã chạy
$env:PLAYWRIGHT_BASE_URL = 'http://localhost:3000'
npm.cmd run test:e2e
```

Test trình duyệt dùng fixture HTTP theo đúng DTO backend trong `tests/fixtures/api.ts`, không ghi dữ liệu tài khoản thật hoặc gọi Gemini. Bao gồm tài khoản/guard/CSRF, tạo và mở lại nhiều attempt, lưu/sửa bước và retry, xung đột phiên bản, phản hồi trợ giảng và lỗi dịch vụ, font và responsive 1320/768/390px. Các kiểm thử adapter kiểm tra ràng buộc check với `current_path` và giữ nguyên ID BIGINT dạng chuỗi.

Để kiểm tra cảnh báo hydration trong development:

```powershell
$env:PLAYWRIGHT_BASE_URL = 'http://localhost:3000'
$env:PLAYWRIGHT_DEV = '1'
npm.cmd run test:e2e -- hydration.spec.ts
Remove-Item Env:PLAYWRIGHT_DEV
Remove-Item Env:PLAYWRIGHT_BASE_URL
```

Chỉ `<html>` dùng `suppressHydrationWarning` cho thuộc tính trình duyệt/extension thêm vào. Cảnh báo component bên trong vẫn được giữ. Thuộc tính `data-scroll-behavior="smooth"` hỗ trợ chuyển route của Next.js.

Có thể build riêng khi đang chạy dev bằng `$env:MATHCDT_BUILD_DIR = '.next-check'`; khi `start` phải dùng lại cùng biến môi trường. Mặc định vẫn là `.next`.

## Phụ thuộc còn lại của backend

Frontend chạy với API thật, không có chế độ dữ liệu mẫu hoặc phản hồi AI giả trong production. Cần database đã migration/seed, tài khoản đã xác thực và cấu hình Gemini hợp lệ để chạy toàn bộ luồng trực tiếp. Việc gửi email thật và độ sẵn sàng/quota của Gemini do backend quản lý; lỗi tương ứng được hiển thị trên giao diện. Bộ kiểm thử fixture không thay thế kiểm thử tích hợp với các dịch vụ đó.
