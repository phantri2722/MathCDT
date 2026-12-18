import { NextRequest, NextResponse } from "next/server";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

const routes: [RegExp, string[]][] = [
  [/^accounts$/, ["GET"]],
  [/^accounts\/[1-9]\d*$/, ["GET", "PATCH", "DELETE"]],
  [/^auth\/(register|login|logout|forgot|reset)$/, ["POST"]],
  [/^auth\/(me|verify)$/, ["GET"]],
  [/^exercises$/, ["GET", "POST"]],
  [/^exercises\/[1-9]\d*$/, ["PATCH", "DELETE"]],
  [/^exercises\/preview$/, ["POST"]],
  [/^exercises\/ai-(generate|classify|plan-batch|generate-batch|refine-batch)$/, ["POST"]],
  [/^skills$/, ["GET"]],
  [/^assignments$/, ["GET", "POST"]],
  [/^assignments\/batch$/, ["POST"]],
  [/^assignments\/[1-9]\d*$/, ["PATCH", "DELETE"]],
  [/^recommendations$/, ["GET"]],
  [/^attempts$/, ["GET", "POST"]],
  [/^attempts\/[1-9]\d*$/, ["GET", "DELETE"]],
  [/^attempts\/[1-9]\d*\/steps$/, ["POST"]],
  [/^attempts\/[1-9]\d*\/steps\/[1-9]\d*\/retry-check$/, ["POST"]],
  [/^attempts\/[1-9]\d*\/steps\/remove-last$/, ["POST"]],
  [/^practice\/attempts\/[1-9]\d*\/tutoring\/exchanges$/, ["GET", "POST"]],
  [/^practice\/attempts\/[1-9]\d*\/tutoring\/exchanges\/[1-9]\d*$/, ["GET"]],
];

const routeTimeouts: Record<string, number> = {
  "exercises/ai-generate-batch": 145_000,
  "exercises/ai-refine-batch": 60_000,
  "assignments/batch": 420_000,
};

function failure(status: number, code: string, message: string) {
  return NextResponse.json({ detail: { code, message } }, { status, headers: { "Cache-Control": "no-store" } });
}

async function proxy(request: NextRequest, { params }: { params: Promise<{ path: string[] }> }) {
  const segments = (await params).path;
  const versioned = segments[0] === "v1";
  const path = (versioned ? segments.slice(1) : segments).join("/");
  const entry = routes.find(([pattern]) => pattern.test(path));
  if (!entry) return failure(404, "api_not_found", "Không tìm thấy API.");
  if (!entry[1].includes(request.method)) return failure(405, "method_not_allowed", "Phương thức không được hỗ trợ.");
  if (request.method !== "GET") {
    const origin = request.headers.get("origin");
    // NextURL can normalize the loopback hostname to localhost.
    // Use the HTTP authority the browser actually addressed, including its port.
    const authority = request.headers.get("host") ?? request.nextUrl.host;
    const requestOrigin = `${request.nextUrl.protocol}//${authority}`;
    if (origin && origin !== requestOrigin) return failure(403, "invalid_origin", "Nguồn gửi yêu cầu không hợp lệ.");
  }
  const controller = new AbortController();
  const upstreamTimeoutMs = routeTimeouts[path] ?? 120_000;
  const timer = setTimeout(() => controller.abort(), upstreamTimeoutMs);
  const abort = () => controller.abort();
  request.signal.addEventListener("abort", abort, { once: true });
  try {
    const base = new URL(process.env.MATHCDT_API_URL || "http://127.0.0.1:8000");
    if (!["http:", "https:"].includes(base.protocol) || base.username || base.password) return failure(503, "api_configuration", "Cấu hình kết nối dịch vụ chưa hợp lệ.");
    const prefix = versioned ? "/api" : "";
    const upstream = new URL(`${base.href.replace(/\/$/, "")}${prefix}/${segments.map(encodeURIComponent).join("/")}${request.nextUrl.search}`);
    const headers = new Headers({ Accept: "application/json" });
    const cookie = request.headers.get("cookie")?.split(";").map(value => value.trim()).find(value => value.startsWith("mathcdt_session="));
    if (cookie) headers.set("Cookie", cookie);
    const csrf = request.headers.get("x-csrf-token");
    if (csrf) headers.set("X-CSRF-Token", csrf);
    let body: string | undefined;
    if (request.method === "POST" || request.method === "PATCH") {
      const maxBodyBytes = path === "assignments/batch" ? 2 * 1024 * 1024 : 65_536;
      if (Number(request.headers.get("content-length") || 0) > maxBodyBytes) return failure(413, "request_too_large", "Nội dung gửi quá dài.");
      body = await request.text();
      if (new TextEncoder().encode(body).length > maxBodyBytes) return failure(413, "request_too_large", "Nội dung gửi quá dài.");
      headers.set("Content-Type", request.headers.get("content-type") || "application/json");
    }
    const response = await fetch(upstream, { method: request.method, headers, body, redirect: "manual", cache: "no-store", signal: controller.signal });
    const outgoing = new Headers({ "Cache-Control": "no-store", Vary: "Cookie" });
    if (response.headers.has("content-type")) outgoing.set("Content-Type", response.headers.get("content-type")!);
    for (const value of response.headers.getSetCookie()) if (value.startsWith("mathcdt_session=")) outgoing.append("Set-Cookie", value);
    return new NextResponse(response.status === 204 ? null : await response.arrayBuffer(), { status: response.status, headers: outgoing });
  } catch {
    return failure(controller.signal.aborted ? 504 : 503, controller.signal.aborted ? "upstream_timeout" : "upstream_unavailable", controller.signal.aborted ? "Dịch vụ phản hồi quá lâu. Vui lòng thử kiểm tra lại trạng thái." : "Không thể kết nối máy chủ MathCDT. Vui lòng thử lại sau.");
  } finally {
    clearTimeout(timer);
    request.signal.removeEventListener("abort", abort);
  }
}

export { proxy as GET, proxy as POST, proxy as PATCH, proxy as DELETE };
