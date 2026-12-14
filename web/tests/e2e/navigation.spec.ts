import { test, expect } from "@playwright/test";
import { installApi } from "../fixtures/api";

test("Học tập opens the catalog with a document navigation and restores saved server work", async ({ page }) => {
  await installApi(page);
  const errors: string[] = [];
  const documents: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("request", request => {
    if (request.isNavigationRequest() && request.resourceType() === "document" && new URL(request.url()).pathname === "/exercises") documents.push(request.url());
  });
  await page.route("**/exercises*", async route => {
    // A client route request must not be needed for this breadcrumb.
    if (route.request().headers()["rsc"] === "1") await route.abort();
    else await route.fallback();
  });
  await page.goto("/practice/11");
  const input = page.locator("math-field#practice-next-step");
  await input.pressSequentially("2X=4");
  await input.press("Enter");
  await expect(input).toHaveJSProperty("value", "");
  await expect(page.locator(".practice-save-state")).toContainText("Đã lưu trên máy chủ");
  await page.getByRole("link", { name: "Học tập", exact: true }).click();
  await expect(page).toHaveURL(/\/exercises$/);
  await expect(page.locator(".exercise-grid > li")).toHaveCount(4);
  await expect(page.locator(".practice-workspace")).toHaveCount(0);
  expect(documents).toHaveLength(1);
  // Remove the synthetic RSC failure before testing normal client navigation.
  await page.unroute("**/exercises*");
  await page.getByRole("link", { name: "Tiếp tục: Phương trình có dấu ngoặc", exact: true }).click();
  await expect(page.locator(".practice-step")).toHaveCount(2);
  await expect(page.locator(".practice-step").last().getByRole("button", { name: "Chọn bước 2: 2*x=4" })).toBeVisible();
  expect(errors).toEqual([]);
});

test("catalog supports search, server recommendations, multiple attempts and history", async ({ page }) => {
  const api = await installApi(page);
  await page.goto("/exercises");
  await expect(page.locator(".exercise-grid > li")).toHaveCount(4);
  await page.getByRole("searchbox", { name: "Tìm bài tập" }).fill("dau ngoac");
  await expect(page.locator(".exercise-grid > li")).toHaveCount(1);
  await page.getByRole("button", { name: "Xóa từ khóa tìm kiếm" }).click();
  await page.getByRole("button", { name: "Luyện lại: Phương trình có dấu ngoặc", exact: true }).click();
  await expect(page).toHaveURL(/\/practice\/13$/);
  await expect(page.locator("#practice-next-step")).toBeVisible();
  expect(api.requests.filter(item => item.method === "POST" && item.path === "/attempts")).toHaveLength(1);
  await page.getByRole("link", { name: "Lịch sử luyện tập", exact: true }).click();
  await expect(page.locator("article")).toHaveCount(3);
  await expect(page.locator("article").first()).toContainText("Bài làm #13");
  await page.getByRole("combobox", { name: "Lọc lịch sử" }).selectOption("completed");
  await expect(page.locator("article")).toHaveCount(1);
  await expect(page.locator("article")).toContainText("Bài làm #12");
  await page.reload();
  await expect(page.locator("article")).toHaveCount(3);
});

test("history hides an attempt only after confirmation and frees its exercise", async ({ page }) => {
  const api = await installApi(page);
  const deletes = () => api.requests.filter(request => request.method === "DELETE");
  await page.goto("/history");
  await expect(page.locator("article")).toHaveCount(2);
  const dialog = page.getByRole("dialog", { name: "Xóa bài làm #11?" });
  await page.getByRole("button", { name: "Xóa bài làm #11", exact: true }).click();
  await expect(dialog).toBeVisible();
  await dialog.getByRole("button", { name: "Hủy", exact: true }).click();
  await expect(dialog).toBeHidden();
  expect(deletes()).toHaveLength(0);
  api.failNext("DELETE", "/attempts/11", 409, { detail: "a tutoring request is still pending" });
  await page.getByRole("button", { name: "Xóa bài làm #11", exact: true }).click();
  await dialog.getByRole("button", { name: "Xóa bài làm", exact: true }).click();
  await expect(dialog.getByRole("alert")).toContainText("Trợ giảng đang xử lý");
  await expect(page.locator("article")).toHaveCount(2);
  await dialog.getByRole("button", { name: "Xóa bài làm", exact: true }).click();
  await expect(dialog).toBeHidden();
  await expect(page.locator("article")).toHaveCount(1);
  await expect(page.locator("article")).toContainText("Bài làm #12");
  expect(deletes().map(request => request.path)).toEqual(["/attempts/11", "/attempts/11"]);
  expect(deletes()[1].headers["x-csrf-token"]).toBeTruthy();
  await page.goto("/exercises");
  await expect(page.getByRole("button", { name: "Bắt đầu: Phương trình có dấu ngoặc", exact: true })).toBeVisible();
});

test("catalog distinguishes empty data from an unavailable service and recommendation failure", async ({ page }) => {
  const api = await installApi(page, { emptyBank: true });
  const unavailable = { status: 503, json: { detail: "Temporarily unavailable" } };
  await page.goto("/exercises");
  await expect(page.getByRole("heading", { name: "Chưa có bài tập", exact: true })).toBeVisible();
  await page.route("**/api/v1/exercises", route => route.fulfill(unavailable));
  await page.reload();
  await expect(page.getByRole("heading", { name: "Chưa thể tải bài tập", exact: true })).toBeVisible();
  await page.unroute("**/api/v1/exercises");
  await page.getByRole("button", { name: "Thử lại", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Chưa có bài tập", exact: true })).toBeVisible();
  api.state.exercises.push({ id: "2", exercise_key: "linear-two-step", equation_text: "3x-5=7", has_attempt: false, completed: false });
  await page.route("**/api/v1/recommendations", route => route.fulfill(unavailable));
  await page.reload();
  await expect(page.getByRole("heading", { name: "Chưa tải được đề xuất", exact: true })).toBeVisible();
  await expect(page.locator(".exercise-grid > li")).toHaveCount(1);
  await page.getByRole("button", { name: "Bắt đầu: Phương trình hai bước", exact: true }).click();
  await expect(page).toHaveURL(/\/practice\/13$/);
  await expect(page.locator("#practice-next-step")).toBeVisible();
});

for (const width of [1320, 768, 390]) {
  test(`learning pages remain usable at ${width}px`, async ({ page }) => {
    await installApi(page);
    await page.setViewportSize({ width, height: 908 });
    for (const route of ["/exercises", "/practice/11", "/history"]) {
      await page.goto(route);
      await expect(page.locator(".app-main h1")).toBeVisible();
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1);
      expect(overflow, `${route} should fit ${width}px`).toBe(false);
    }
    if (width < 1024) {
      await page.getByRole("button", { name: "Mở menu điều hướng", exact: true }).click();
      await expect(page.getByRole("dialog", { name: "Không gian học tập", exact: true })).toBeVisible();
      await page.keyboard.press("Escape");
    }
    await page.screenshot({ path: `test-results/learning-${width}.png`, fullPage: true });
  });
}
