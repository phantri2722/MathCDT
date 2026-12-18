"use client";

export const SESSION_EXPIRED_EVENT = "mathcdt:session-expired";
let csrfToken: string | null = null;
export const MAX_BATCH_GENERATION_REQUESTS = 2;
let batchGenerationInFlight = 0;

export function setCsrfToken(token: string | null) { csrfToken = token; }

export class ApiError extends Error {
  constructor(public status: number, message: string, public code?: string, public detail?: unknown) {
    super(message);
    this.name = "ApiError";
  }
}

export type ApiRequestOptions = RequestInit & { json?: unknown; timeoutMs?: number; csrf?: boolean; notifyAuth?: boolean };

const messages: Record<number, string> = {
  400: "Yêu cầu chưa hợp lệ. Hãy kiểm tra thông tin và thử lại.",
  401: "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.",
  403: "Phiên truy cập không còn hợp lệ hoặc email chưa được xác thực.",
  404: "Không tìm thấy dữ liệu hoặc bạn không có quyền truy cập.",
  409: "Bài làm đã thay đổi. Hãy tải lại dữ liệu trước khi gửi tiếp.",
  422: "Thông tin chưa hợp lệ. Hãy kiểm tra các trường vừa nhập.",
  429: "Dịch vụ đang giới hạn yêu cầu. Vui lòng thử lại sau.",
  502: "Dịch vụ chưa thể trả lời. Bạn có thể thử lại sau.",
  503: "Dịch vụ tạm thời chưa sẵn sàng. Vui lòng thử lại sau.",
  504: "Dịch vụ phản hồi quá lâu. Vui lòng kiểm tra lại trạng thái.",
};

const exactTranslations: Record<string, string> = {
  "Authentication required": messages[401],
  "Verified session required": messages[403],
  "Role not permitted": "Tài khoản hiện tại không có quyền thực hiện thao tác này.",
  "Practice resource not found": messages[404],
  "Practice storage is temporarily unavailable": messages[503],
  "password must be 8-128 characters": "Mật khẩu cần từ 8 đến 128 ký tự.",
  "exercise_key is already in use": "Mã bài tập này đã tồn tại. Hãy chọn mã khác hoặc để trống để hệ thống tự tạo.",
  "exercise_key cannot be blank": "Mã bài tập không được chỉ chứa khoảng trắng.",
  "visibility must be 'public' or 'assigned'": "Chế độ hiển thị bài tập phải là công khai hoặc giao riêng.",
  "difficulty_rank must be between 1 and 10": "Độ khó phải nằm trong khoảng từ 1 đến 10.",
  "Unsupported problem kind": "Dạng toán này chưa được hỗ trợ.",
  "Positive variable assumption is only supported for equations": "Tùy chọn giả định biến dương (> 0) chỉ hỗ trợ cho dạng Giải phương trình.",
  "The equation is empty": "Vui lòng nhập biểu thức hoặc phương trình gốc.",
  "Write * between factors, for example 2*x instead of 2x": "Hãy viết dấu * giữa các thừa số, ví dụ 2*x thay vì 2x.",
  "Division by zero": "Biểu thức có phép chia cho 0 không hợp lệ.",
  "Parentheses are not balanced": "Dấu ngoặc () hoặc []/{} chưa đóng mở cân xứng.",
  "Parentheses are not balanced or the equation is incomplete": "Dấu ngoặc chưa cân xứng hoặc phương trình/biểu thức chưa hoàn chỉnh.",
  "The expression is incomplete": "Biểu thức chưa hoàn chỉnh. Hãy kiểm tra lại toán tử và các vế.",
  "Square roots of an expression with a variable are not supported": "Dạng toán này chưa hỗ trợ căn bậc hai chứa biến.",
  "gcd and lcm require 2 to 4 arguments": "Hàm gcd và lcm cần từ 2 đến 4 đối số, cách nhau bởi dấu phẩy.",
  "This function requires exactly 2 arguments": "Hàm này cần đúng 2 đối số, cách nhau bởi dấu phẩy.",
  "Relations (=, <, >, <=, >=) are not allowed for this problem kind": "Dạng toán này chỉ nhập biểu thức, không dùng dấu quan hệ (=, <, >, <=, >=).",
  "Evaluation problems may only use '=' as <var> = <expression>": "Với dạng Tính giá trị biểu thức, chỉ dùng dấu '=' theo mẫu <biến> = <biểu thức> (vd: S = pi*5^2) hoặc chỉ nhập biểu thức cần tính.",
  "Each part needs exactly one relation (=, <, >, <=, >=) outside parentheses": "Mỗi phần của phương trình cần có đúng một dấu quan hệ (=, <, >, <=, >=) nằm ngoài ngoặc.",
  "Each part needs exactly one relation and complete sides": "Phương trình cần có đầy đủ cả hai vế và đúng một dấu quan hệ (=, <, >, <=, >=).",
  "The equation must contain at least one variable": "Phương trình phải chứa ít nhất một biến (ví dụ x).",
  "The expression must contain at least one variable": "Biểu thức phải chứa ít nhất một biến (ví dụ x).",
  "Factoring problems must contain exactly one variable": "Bài phân tích thành nhân tử phải chứa đúng một biến.",
  "Derivative and integral problems must contain exactly one variable": "Bài đạo hàm và nguyên hàm phải chứa đúng một biến.",
  "Vector problems must contain at least one vector [a, b]": "Bài toán vectơ cần chứa ít nhất một vectơ dạng [a, b].",
  "Set problems must contain at least one set {a, b}": "Bài toán tập hợp cần chứa ít nhất một tập hợp dạng {a, b}.",
  "Prime factorization problems must be a single integer >= 2": "Bài phân tích thừa số nguyên tố chỉ nhận một số nguyên >= 2.",
  "Prime factorization problems must be an integer >= 2": "Bài phân tích thừa số nguyên tố cần nhập số nguyên >= 2.",
  "Use ln(x) for natural log, lg(x) for base-10 log, or logbase(x, b)": "Hãy dùng ln(x) cho logarit tự nhiên, lg(x) cho logarit cơ số 10 hoặc logbase(x, b).",
  "Chained, nested, or too many powers are not supported": "Chưa hỗ trợ lũy thừa lồng nhau, nối tiếp hoặc quá nhiều phép lũy thừa.",
  "The checker cannot read this equation": "Máy chấm STACK chưa đọc được biểu thức này. Hãy kiểm tra lại cú pháp.",
  "The equation is already in solved form": "Đề bài đang ở dạng kết quả/nghiệm cuối cùng, hãy nhập bài toán chưa giải.",
  "The checker could not solve this equation automatically": "Máy chấm chưa thể tự động giải phương trình này.",
  "The equation is true for every value (an identity)": "Phương trình đúng với mọi giá trị của biến (đồng nhất thức).",
  "The equation has no real solution": "Phương trình vô nghiệm trên tập số thực.",
};

/** Translate common backend/STACK English validation messages into Vietnamese for UI display. */
export function translateApiMessage(message: string): string {
  const trimmed = message.trim();
  if (exactTranslations[trimmed]) return exactTranslations[trimmed];

  let m: RegExpMatchArray | null;
  if ((m = trimmed.match(/^The equation is longer than (\d+) characters$/))) {
    return `Biểu thức vượt quá giới hạn tối đa ${m[1]} ký tự.`;
  }
  if ((m = trimmed.match(/^Numbers may have at most (\d+) digits$/))) {
    return `Mỗi số không được vượt quá ${m[1]} chữ số.`;
  }
  if ((m = trimmed.match(/^An exponent must be a whole number from 0 to (\d+)(?:, a variable, or a parenthesized expression)?$/))) {
    return trimmed.includes("parenthesized")
      ? `Số mũ phải là số nguyên từ 0 đến ${m[1]}, một biến hoặc biểu thức trong ngoặc.`
      : `Số mũ phải là số nguyên từ 0 đến ${m[1]}.`;
  }
  if ((m = trimmed.match(/^The character (.+) is not allowed$/))) {
    return `Ký tự ${m[1]} không được phép dùng trong biểu thức.`;
  }
  if ((m = trimmed.match(/^The name (.+) is not allowed; write \* for multiplication$/))) {
    return `Tên ${m[1]} không được hỗ trợ; hãy viết dấu * cho phép nhân (vd: 2*x).`;
  }
  if ((m = trimmed.match(/^(.+) must be followed by \($/))) {
    return `Cần viết dấu ngoặc mở '(' ngay sau hàm ${m[1]}.`;
  }
  if ((m = trimmed.match(/^Use (and|or) only between complete relations/))) {
    return `Chỉ dùng '${m[1]}' để nối giữa hai phương trình/bất phương trình hoàn chỉnh (vd: x+y=3 ${m[1]} x-y=1).`;
  }
  if ((m = trimmed.match(/^Too many arguments or elements \(max (\d+)\)$/))) {
    return `Quá nhiều đối số hoặc phần tử (tối đa ${m[1]}).`;
  }
  if ((m = trimmed.match(/^Unexpected (.+)$/))) {
    return `Ký hiệu ${m[1]} đặt chưa đúng vị trí trong biểu thức.`;
  }
  return message;
}

function errorInfo(payload: unknown, status: number) {
  const detail = payload && typeof payload === "object" && "detail" in payload ? payload.detail : undefined;
  if (detail && typeof detail === "object" && !Array.isArray(detail)) {
    const value = detail as Record<string, unknown>;
    return { message: typeof value.message === "string" ? translateApiMessage(value.message) : messages[status] || "Đã có lỗi xảy ra. Vui lòng thử lại.", code: typeof value.code === "string" ? value.code : undefined, detail };
  }
  return { message: typeof detail === "string" ? translateApiMessage(detail) : messages[status] || "Đã có lỗi xảy ra. Vui lòng thử lại.", code: undefined, detail };
}

const postTimeouts: Record<string, number> = {
  "/exercises/ai-generate-batch": 150_000,
  "/exercises/ai-refine-batch": 65_000,
  "/assignments/batch": 425_000,
};

export async function apiRequest<T>(path: string, options: ApiRequestOptions = {}): Promise<T> {
  if (!path.startsWith("/") || path.startsWith("//")) throw new ApiError(0, "Đường dẫn API không hợp lệ.");
  const { json, timeoutMs, csrf = true, notifyAuth = true, signal, ...init } = options;
  const method = (init.method || "GET").toUpperCase();
  const postRoute = method === "POST" ? path.split("?")[0] : "";
  const generatesBatch = postRoute === "/exercises/ai-generate-batch";
  if (generatesBatch && batchGenerationInFlight >= MAX_BATCH_GENERATION_REQUESTS) {
    throw new ApiError(429, "Đang sinh đủ số lô cùng lúc. Hãy chờ một lô hoàn tất.", "batch_generation_busy");
  }
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (json !== undefined) headers.set("Content-Type", "application/json");
  if (csrf && !["GET", "HEAD", "OPTIONS"].includes(method) && csrfToken) headers.set("X-CSRF-Token", csrfToken);
  const controller = new AbortController();
  const abort = () => controller.abort();
  if (signal?.aborted) controller.abort();
  else signal?.addEventListener("abort", abort, { once: true });
  const timer = setTimeout(abort, timeoutMs ?? postTimeouts[postRoute] ?? 30_000);
  if (generatesBatch) batchGenerationInFlight++;
  try {
    const response = await fetch(`/api/v1${path}`, { ...init, method, headers, body: json === undefined ? init.body : JSON.stringify(json), credentials: "same-origin", cache: "no-store", signal: controller.signal });
    const text = response.status === 204 ? "" : await response.text();
    let payload: unknown;
    try { payload = text ? JSON.parse(text) : undefined; } catch { payload = undefined; }
    if (!response.ok) {
      const info = errorInfo(payload, response.status);
      if (notifyAuth && (response.status === 401 || response.status === 403)) {
        setCsrfToken(null);
        window.dispatchEvent(new CustomEvent(SESSION_EXPIRED_EVENT));
      }
      throw new ApiError(response.status, info.message, info.code, info.detail);
    }
    if (response.status !== 204 && payload === undefined) throw new ApiError(502, "Dịch vụ trả về dữ liệu chưa hợp lệ.", "invalid_response");
    return payload as T;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (signal?.aborted) throw error;
    if (controller.signal.aborted) throw new ApiError(0, "Yêu cầu phản hồi quá lâu. Hãy kiểm tra lại trạng thái trước khi thử lại.", "request_timeout");
    throw new ApiError(0, "Không thể kết nối dịch vụ. Hãy kiểm tra kết nối và thử lại.", "network_unavailable");
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", abort);
    if (generatesBatch) batchGenerationInFlight--;
  }
}

export { apiRequest as request };
