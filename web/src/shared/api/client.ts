"use client";

export const SESSION_EXPIRED_EVENT = "mathcdt:session-expired";
let csrfToken: string | null = null;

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

function errorInfo(payload: unknown, status: number) {
  const detail = payload && typeof payload === "object" && "detail" in payload ? payload.detail : undefined;
  if (detail && typeof detail === "object" && !Array.isArray(detail)) {
    const value = detail as Record<string, unknown>;
    return { message: typeof value.message === "string" ? value.message : messages[status] || "Đã có lỗi xảy ra. Vui lòng thử lại.", code: typeof value.code === "string" ? value.code : undefined, detail };
  }
  const translations: Record<string, string> = {
    "Authentication required": messages[401],
    "Verified session required": messages[403],
    "Practice resource not found": messages[404],
    "Practice storage is temporarily unavailable": messages[503],
    "password must be 8-128 characters": "Mật khẩu cần từ 8 đến 128 ký tự.",
  };
  return { message: typeof detail === "string" ? translations[detail] || detail : messages[status] || "Đã có lỗi xảy ra. Vui lòng thử lại.", code: undefined, detail };
}

export async function apiRequest<T>(path: string, options: ApiRequestOptions = {}): Promise<T> {
  if (!path.startsWith("/") || path.startsWith("//")) throw new ApiError(0, "Đường dẫn API không hợp lệ.");
  const { json, timeoutMs = 30_000, csrf = true, notifyAuth = true, signal, ...init } = options;
  const method = (init.method || "GET").toUpperCase();
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (json !== undefined) headers.set("Content-Type", "application/json");
  if (csrf && !["GET", "HEAD", "OPTIONS"].includes(method) && csrfToken) headers.set("X-CSRF-Token", csrfToken);
  const controller = new AbortController();
  const abort = () => controller.abort();
  if (signal?.aborted) controller.abort();
  else signal?.addEventListener("abort", abort, { once: true });
  const timer = setTimeout(abort, timeoutMs);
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
  }
}

export { apiRequest as request };
