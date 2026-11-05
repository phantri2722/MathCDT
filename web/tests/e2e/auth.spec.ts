import { test, expect, type Page } from "@playwright/test";
import { FIXTURE_PASSWORD, installApi, RESET_TOKEN, VERIFICATION_TOKEN } from "../fixtures/api";

async function logIn(page: Page, email = "learner@example.com", password = FIXTURE_PASSWORD) {
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel("Mật khẩu", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
}

test("private routes require login and resume only a safe local destination", async ({ page }) => {
  const api = await installApi(page, { authenticated: false });
  await page.goto("/practice/11");
  await expect(page).toHaveURL(/\/login\?next=%2Fpractice%2F11$/);
  await expect(page.locator(".practice-workspace")).toHaveCount(0);
  await logIn(page);
  await expect(page).toHaveURL(/\/practice\/11$/);
  await expect(page.getByRole("heading", { level: 1, name: "Phương trình có dấu ngoặc" })).toBeVisible();
  await expect(page.locator(".app-user")).toContainText("learner@example.com");
  const request = api.requests.find(item => item.method === "POST" && item.path === "/auth/login")!;
  expect(request.postData).toEqual({ email: "learner@example.com", password: FIXTURE_PASSWORD });
  expect(request.headers["x-csrf-token"]).toBeUndefined();
  expect(api.requests.slice(api.requests.indexOf(request) + 1).some(item => item.path === "/auth/me")).toBe(true);
  const persisted = await page.evaluate(() => JSON.stringify({ ...localStorage }));
  expect(persisted).not.toContain(FIXTURE_PASSWORD);
  expect(persisted).not.toContain("learner@example.com");
});

test("login rejects external next destinations and reports incorrect credentials", async ({ page }) => {
  const api = await installApi(page, { authenticated: false });
  await page.goto(`/login?next=${encodeURIComponent("//attacker.invalid/steal")}`);
  await logIn(page, "learner@example.com", "wrong-password");
  await expect(page.locator(".auth-alert")).toContainText("Email hoặc mật khẩu không đúng");
  await expect(page).toHaveURL(/\/login\?/);
  expect(api.state.authenticated).toBe(false);
  await logIn(page);
  await expect(page).toHaveURL(/\/exercises$/);
  await expect(page.getByRole("heading", { level: 1, name: "Bài tập", exact: true })).toBeVisible();
});

test("unverified login offers verification guidance without exposing learning data", async ({ page }) => {
  const api = await installApi(page, { authenticated: false, verified: false });
  await page.goto("/login");
  await logIn(page);
  await expect(page.locator(".auth-alert")).toContainText("Email chưa được xác thực");
  await expect(page.getByRole("link", { name: "Hướng dẫn xác thực email" })).toBeVisible();
  expect(api.requests.some(item => item.path === "/exercises")).toBe(false);
});

test("a session failure opens the login form and retries the original protected destination", async ({ page }) => {
  const api = await installApi(page);
  api.state.sessionStatus = 503;
  await page.goto("/practice/11");
  await expect(page).toHaveURL(/\/login\?next=%2Fpractice%2F11$/);
  await expect(page.getByRole("heading", { name: "Đăng nhập", exact: true })).toBeVisible();
  await expect(page.locator(".auth-session-notice")).toContainText("Dịch vụ tài khoản đang tạm gián đoạn");
  await page.getByLabel("Email", { exact: true }).fill("draft@example.com");
  await page.getByLabel("Mật khẩu", { exact: true }).fill("draft-password");
  await page.getByRole("button", { name: "Thử kết nối lại", exact: true }).click();
  await expect(page.locator(".auth-session-notice")).toBeVisible();
  await expect(page.getByLabel("Email", { exact: true })).toHaveValue("draft@example.com");
  await expect(page.getByLabel("Mật khẩu", { exact: true })).toHaveValue("draft-password");
  expect(api.requests.some(item => item.path === "/exercises")).toBe(false);
  await expect(page.locator(".app-shell")).toHaveCount(0);
  api.state.sessionStatus = undefined;
  await page.getByRole("button", { name: "Thử kết nối lại", exact: true }).click();
  await expect(page).toHaveURL(/\/practice\/11$/);
  await expect(page.locator("#practice-next-step")).toBeVisible();
});

test("the home page renders login before the session check finishes and stays usable offline", async ({ page }) => {
  const api = await installApi(page, { authenticated: false });
  api.state.sessionStatus = 503;
  let release!: () => void;
  const pending = new Promise<void>(resolve => { release = resolve; });
  await page.route("**/api/auth/me", async route => { await pending; await route.fallback(); });
  try {
    await page.goto("/");
    await expect(page).toHaveURL(/\/login$/);
    await expect(page.getByRole("heading", { name: "Đăng nhập", exact: true })).toBeVisible();
    await page.getByLabel("Email", { exact: true }).fill("learner@example.com");
    await page.getByLabel("Mật khẩu", { exact: true }).fill(FIXTURE_PASSWORD);
    release();
    await expect(page.locator(".auth-session-notice")).toBeVisible();
    api.failNext("POST", "/auth/login", 503);
    await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
    await expect(page.locator(".auth-alert-error")).toContainText("tạm gián đoạn");
    await expect(page.getByLabel("Email", { exact: true })).toHaveValue("learner@example.com");
    await expect(page.getByLabel("Mật khẩu", { exact: true })).toHaveValue(FIXTURE_PASSWORD);
    await expect(page.getByRole("link", { name: "Tạo tài khoản", exact: true })).toBeVisible();
    await expect(page.getByRole("link", { name: "Quên mật khẩu?", exact: true })).toBeVisible();
    await expect(page.locator(".app-shell")).toHaveCount(0);
  } finally { release(); }
});

test("logout sends CSRF and keeps the current account visible until the server accepts it", async ({ page }) => {
  const api = await installApi(page);
  await page.goto("/exercises");
  await expect(page.getByRole("heading", { name: "Bài tập", level: 1, exact: true })).toBeVisible();
  api.failNext("POST", "/auth/logout", 503, { detail: "Practice storage is temporarily unavailable" });
  await page.getByRole("button", { name: "Đăng xuất", exact: true }).click();
  await expect(page.locator(".app-logout-error")).toBeVisible();
  await expect(page.locator(".app-user")).toContainText("learner@example.com");
  expect(api.state.authenticated).toBe(true);
  await page.getByRole("button", { name: "Đăng xuất", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Đăng nhập", level: 1, exact: true })).toBeVisible();
  expect(api.state.authenticated).toBe(false);
  const requests = api.requests.filter(item => item.method === "POST" && item.path === "/auth/logout");
  expect(requests).toHaveLength(2);
  expect(requests.every(request => request.headers["x-csrf-token"] === api.state.user.csrf_token)).toBe(true);
  await expect(page.locator(".app-shell")).toHaveCount(0);
});

test("an expired session removes private views and requires a new login", async ({ page }) => {
  const api = await installApi(page);
  await page.goto("/exercises");
  await expect(page.locator(".catalog-table tbody tr")).toHaveCount(4);
  api.expire();
  await page.getByRole("link", { name: "Tiếp tục bài tập", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Đăng nhập", level: 1, exact: true })).toBeVisible();
  await expect(page.locator(".app-shell")).toHaveCount(0);
  await expect(page.locator(".practice-workspace")).toHaveCount(0);
});

test("registration validates confirmation and verification requires an explicit click", async ({ page }) => {
  const api = await installApi(page, { authenticated: false });
  await page.goto("/register");
  await page.getByLabel("Email", { exact: true }).fill("new-learner@example.com");
  await page.getByLabel("Mật khẩu mới", { exact: true }).fill("new-password123");
  await page.getByLabel("Nhập lại mật khẩu", { exact: true }).fill("different-password");
  await page.getByRole("button", { name: "Tạo tài khoản", exact: true }).click();
  await expect(page.locator("#auth-confirm-password-error")).toContainText("chưa khớp");
  expect(api.requests.some(item => item.path === "/auth/register")).toBe(false);
  await page.getByLabel("Nhập lại mật khẩu", { exact: true }).fill("new-password123");
  await page.getByRole("button", { name: "Tạo tài khoản", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Kiểm tra email của bạn" })).toBeVisible();
  expect(api.requests.find(item => item.path === "/auth/register")?.postData).toEqual({ email: "new-learner@example.com", password: "new-password123" });
  await page.goto(`/auth/verify?token=${VERIFICATION_TOKEN}`);
  await expect(page.getByRole("heading", { name: "Xác thực email", exact: true })).toBeVisible();
  expect(api.requests.filter(item => item.path === "/auth/verify")).toHaveLength(0);
  await page.getByRole("button", { name: "Xác nhận email", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Email đã được xác thực" })).toBeVisible();
  expect(api.requests.filter(item => item.path === "/auth/verify")).toHaveLength(1);
  expect(api.state.authenticated).toBe(false);
  await page.getByRole("link", { name: "Đăng nhập", exact: true }).click();
  await logIn(page, "new-learner@example.com", "new-password123");
  await expect(page).toHaveURL(/\/exercises$/);
});

test("missing or invalid verification tokens show guidance without an automatic request", async ({ page }) => {
  const api = await installApi(page, { authenticated: false });
  await page.goto("/verify-email");
  await expect(page.getByRole("heading", { name: "Xác thực email", exact: true })).toBeVisible();
  await expect(page.getByText("Chưa có mã xác thực hợp lệ trên trang này.", { exact: false })).toBeVisible();
  await expect(page.getByRole("button", { name: "Xác nhận email", exact: true })).toHaveCount(0);
  expect(api.requests.some(item => item.path === "/auth/verify")).toBe(false);
  await page.goto("/verify-email?token=invalid-token");
  await page.getByRole("button", { name: "Xác nhận email", exact: true }).click();
  await expect(page.locator(".auth-alert")).toContainText("không hợp lệ");
  await expect(page.getByRole("link", { name: "Đăng nhập để gửi lại xác thực", exact: true })).toBeVisible();
});

test("forgot password stays generic and a pasted reset token changes the password", async ({ page }) => {
  const api = await installApi(page, { authenticated: false });
  await page.goto("/forgot-password");
  await page.getByLabel("Email", { exact: true }).fill("unknown@example.com");
  await page.getByRole("button", { name: "Gửi hướng dẫn", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("Nếu email đã được xác thực");
  expect(api.requests.find(item => item.path === "/auth/forgot")?.postData).toEqual({ email: "unknown@example.com" });
  await page.getByRole("link", { name: "Tôi đã có mã đặt lại", exact: true }).click();
  await page.getByLabel("Mã đặt lại mật khẩu", { exact: true }).fill(RESET_TOKEN);
  await page.getByLabel("Mật khẩu mới", { exact: true }).fill("changed-password123");
  await page.getByLabel("Nhập lại mật khẩu mới", { exact: true }).fill("changed-password123");
  await page.getByRole("button", { name: "Đặt lại mật khẩu", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Mật khẩu đã được thay đổi" })).toBeVisible();
  expect(api.requests.find(item => item.path === "/auth/reset")?.postData).toEqual({ token: RESET_TOKEN, new_password: "changed-password123" });
  expect(api.state.authenticated).toBe(false);
  await page.getByRole("link", { name: "Đăng nhập bằng mật khẩu mới", exact: true }).click();
  await logIn(page, "learner@example.com", "changed-password123");
  await expect(page).toHaveURL(/\/exercises$/);
});

test("the reset alias accepts a token and expired tokens offer a fresh request", async ({ page }) => {
  const api = await installApi(page, { authenticated: false });
  await page.goto("/auth/reset?token=expired-token");
  await expect(page.getByLabel("Mã đặt lại mật khẩu", { exact: true })).toHaveValue("expired-token");
  expect(api.requests.some(item => item.path === "/auth/reset")).toBe(false);
  await page.getByLabel("Mật khẩu mới", { exact: true }).fill("new-password123");
  await page.getByLabel("Nhập lại mật khẩu mới", { exact: true }).fill("new-password123");
  await page.getByRole("button", { name: "Đặt lại mật khẩu", exact: true }).click();
  await expect(page.locator(".auth-alert")).toContainText("đã hết hạn");
  await expect(page.getByRole("link", { name: "Yêu cầu mã đặt lại mới", exact: true })).toBeVisible();
});

test("account screens remain usable on a narrow mobile viewport", async ({ page }) => {
  await installApi(page, { authenticated: false });
  await page.setViewportSize({ width: 390, height: 844 });
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  for (const path of ["/login", "/register", "/forgot-password", "/reset-password", "/verify-email"]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    expect(overflow, path).toBeLessThanOrEqual(1);
  }
  expect(errors).toEqual([]);
});
