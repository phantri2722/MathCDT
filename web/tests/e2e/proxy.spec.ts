import { createServer, type IncomingMessage } from "node:http";
import type { AddressInfo } from "node:net";
import { test, expect } from "@playwright/test";
import { NextRequest } from "next/server";
import { DELETE, GET, POST } from "../../src/app/api/[...path]/route";

test("API proxy forwards only the session cookie and CSRF while preserving secure login cookies", async () => {
  const received: { path: string; method?: string; cookie?: string; csrf?: string; authorization?: string; body: string }[] = [];
  const server = createServer(async (request: IncomingMessage, response) => {
    let body = "";
    for await (const chunk of request) body += chunk;
    received.push({ path: request.url!, method: request.method, cookie: request.headers.cookie, csrf: request.headers["x-csrf-token"] as string, authorization: request.headers.authorization, body });
    response.setHeader("Content-Type", "application/json");
    if (request.url === "/api/v1/auth/login") response.setHeader("Set-Cookie", ["mathcdt_session=test-only; Path=/; HttpOnly; Secure; SameSite=Lax", "other_cookie=blocked; Path=/"]);
    response.end(JSON.stringify({ csrf_token: "test-csrf" }));
  });
  await new Promise<void>(resolve => server.listen(0, "127.0.0.1", resolve));
  const previous = process.env.MATHCDT_API_URL;
  process.env.MATHCDT_API_URL = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
  try {
    const request = new NextRequest("http://localhost:3000/api/v1/auth/login", { method: "POST", headers: { Origin: "http://localhost:3000", "Content-Type": "application/json", Cookie: "unrelated=private; mathcdt_session=old-session", "X-CSRF-Token": "test-csrf", Authorization: "Bearer must-not-forward" }, body: JSON.stringify({ email: "test@example.test", password: "test-password" }) });
    const login = await POST(request, { params: Promise.resolve({ path: ["v1", "auth", "login"] }) });
    expect(login.status).toBe(200);
    expect(login.headers.getSetCookie()).toEqual(["mathcdt_session=test-only; Path=/; HttpOnly; Secure; SameSite=Lax"]);
    expect(login.headers.get("cache-control")).toBe("no-store");
    expect(received[0]).toMatchObject({ path: "/api/v1/auth/login", cookie: "mathcdt_session=old-session", csrf: "test-csrf", method: "POST", authorization: undefined });
    expect(JSON.parse(received[0].body)).toEqual({ email: "test@example.test", password: "test-password" });
    await GET(new NextRequest("http://localhost:3000/api/v1/auth/verify?token=test-token"), { params: Promise.resolve({ path: ["v1", "auth", "verify"] }) });
    expect(received[1].path).toBe("/api/v1/auth/verify?token=test-token");
    await GET(new NextRequest("http://localhost:3000/api/auth/me"), { params: Promise.resolve({ path: ["auth", "me"] }) });
    expect(received[2].path).toBe("/auth/me");
  } finally {
    if (previous === undefined) delete process.env.MATHCDT_API_URL; else process.env.MATHCDT_API_URL = previous;
    await new Promise<void>(resolve => server.close(() => resolve()));
  }
});

test("API proxy rejects unknown routes, wrong methods, cross-origin writes and oversized bodies locally", async () => {
  const contexts = (path: string[]) => ({ params: Promise.resolve({ path: ["v1", ...path] }) });
  expect((await GET(new NextRequest("http://localhost/api/v1/not-found"), contexts(["not-found"]))).status).toBe(404);
  expect((await GET(new NextRequest("http://localhost/api/v2/auth/me"), { params: Promise.resolve({ path: ["v2", "auth", "me"] }) })).status).toBe(404);
  expect((await GET(new NextRequest("http://localhost/api/v1/auth/login"), contexts(["auth", "login"]))).status).toBe(405);
  expect((await POST(new NextRequest("http://localhost/api/v1/auth/logout", { method: "POST", headers: { Origin: "https://other.example" } }), contexts(["auth", "logout"]))).status).toBe(403);
  expect((await DELETE(new NextRequest("http://localhost/api/v1/attempts/1", { method: "DELETE", headers: { Origin: "https://other.example" } }), contexts(["attempts", "1"]))).status).toBe(403);
  expect((await DELETE(new NextRequest("http://localhost/api/v1/attempts/1/steps", { method: "DELETE" }), contexts(["attempts", "1", "steps"]))).status).toBe(405);
  // A matching browser Origin must pass the origin check even when Next normalizes the URL.
  const loopback = new NextRequest("http://localhost:3100/api/v1/attempts", {
    method: "POST",
    headers: { host: "127.0.0.1:3100", origin: "http://127.0.0.1:3100" },
    body: "A".repeat(65_537),
  });
  expect((await POST(loopback, contexts(["attempts"]))).status).toBe(413);
  expect((await POST(new NextRequest("http://localhost/api/v1/attempts", { method: "POST", body: "A".repeat(65_537) }), contexts(["attempts"]))).status).toBe(413);
});

test("API proxy forwards a publish batch above the default body limit", async () => {
  const previousFetch = globalThis.fetch;
  const previousApiUrl = process.env.MATHCDT_API_URL;
  process.env.MATHCDT_API_URL = "http://127.0.0.1:8000";
  const body = JSON.stringify({ rows: Array.from({ length: 100 }, () => ({ statement: "Đề bài ".repeat(100) })) });
  const context = { params: Promise.resolve({ path: ["v1", "assignments", "batch"] }) };
  globalThis.fetch = async (url, init) => {
    expect(String(url)).toBe("http://127.0.0.1:8000/api/v1/assignments/batch");
    expect(init?.body).toBe(body);
    expect(new Headers(init?.headers).get("X-CSRF-Token")).toBe("test-csrf");
    return Response.json([], { status: 201 });
  };
  try {
    expect(new TextEncoder().encode(body).length).toBeGreaterThan(65_536);
    const request = new NextRequest("http://localhost/api/v1/assignments/batch", {
      method: "POST", body, headers: { "Content-Type": "application/json", "X-CSRF-Token": "test-csrf" },
    });
    expect((await POST(request, context)).status).toBe(201);
    expect((await GET(new NextRequest(request.url), context)).status).toBe(405);
  } finally {
    globalThis.fetch = previousFetch;
    if (previousApiUrl === undefined) delete process.env.MATHCDT_API_URL; else process.env.MATHCDT_API_URL = previousApiUrl;
  }
});

test("API proxy reports invalid upstream configuration without leaking the configured URL", async () => {
  const previous = process.env.MATHCDT_API_URL;
  process.env.MATHCDT_API_URL = "https://test-user:test-secret@example.test";
  try {
    const response = await GET(new NextRequest("http://localhost/api/v1/auth/me"), { params: Promise.resolve({ path: ["v1", "auth", "me"] }) });
    expect(response.status).toBe(503);
    expect(await response.text()).not.toContain("test-secret");
  } finally {
    if (previous === undefined) delete process.env.MATHCDT_API_URL; else process.env.MATHCDT_API_URL = previous;
  }
});
