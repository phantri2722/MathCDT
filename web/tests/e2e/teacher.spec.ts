import { expect, test, type Page } from "@playwright/test";
import { installApi } from "../fixtures/api";

async function installTeacherRoutes(page: Page) {
  const api = await installApi(page);
  await page.route("**/api/v1/auth/me", route =>
    route.fulfill({
      json: {
        account_id: "90",
        email: "teacher@example.com",
        csrf_token: api.state.user.csrf_token,
        role: "teacher",
      },
    }),
  );
  await page.route("**/api/v1/skills", route =>
    route.fulfill({
      json: [{ id: "1", skill_key: "linear-equation-balance", name_vi: "Thực hiện cùng một phép biến đổi ở hai vế" }],
    }),
  );
  await page.route("**/api/v1/accounts*", route =>
    route.fulfill({
      json: {
        items: [
          { id: "101", email: "verified@example.com", role: "student", verified: true, created_at: "2026-12-01T00:00:00Z" },
          { id: "102", email: "pending@example.com", role: "student", verified: false, created_at: "2026-12-01T00:00:00Z" },
        ],
        total: 2,
      },
    }),
  );
  await page.route("**/api/v1/assignments", route =>
    route.request().method() === "GET"
      ? route.fulfill({ json: [] })
      : route.fallback(),
  );
  return api;
}

test("teacher workspace detects verified students, translates backend errors, and meets touch target sizes", async ({ page }) => {
  await installTeacherRoutes(page);
  await page.goto("/teacher");

  await expect(page.getByRole("heading", { level: 1, name: "Không gian Giảng viên" })).toBeVisible();
  const verifiedOption = page.locator("label", { hasText: "verified@example.com" });
  const pendingOption = page.locator("label", { hasText: "pending@example.com" });
  await expect(verifiedOption).toContainText("Đã xác thực");
  await expect(pendingOption).toContainText("Chưa xác thực email");
  await expect(verifiedOption.locator('input[type="checkbox"]')).toBeEnabled();
  await expect(pendingOption.locator('input[type="checkbox"]')).toBeDisabled();

  // Clicking submit without choosing students surfaces clear Vietnamese feedback instead of silent disabled lock.
  await page.getByRole("button", { name: "Chọn học sinh để giao bài" }).click();
  await expect(page.locator(".teacher-workspace").getByRole("alert")).toContainText("Vui lòng chọn ít nhất một học sinh");

  await verifiedOption.locator('input[type="checkbox"]').check();
  const chipRemove = page.getByRole("button", { name: "Bỏ chọn verified@example.com" });
  await expect(chipRemove).toBeVisible();
  const box = await chipRemove.boundingBox();
  expect(box?.width).toBeGreaterThanOrEqual(24);
  expect(box?.height).toBeGreaterThanOrEqual(24);

  // Advanced metadata options stay collapsed until opened, keeping initial form uncluttered.
  const skillSelect = page.locator("#teacher-assign-skill");
  await expect(skillSelect).toBeHidden();
  await page.getByText("Tùy chọn phân loại & hiển thị (không bắt buộc)").click();
  await expect(skillSelect).toBeVisible();
  await skillSelect.selectOption("linear-equation-balance");

  // English STACK syntax error from backend is translated to Vietnamese.
  await page.route("**/api/v1/assignments", async route => {
    if (route.request().method() === "POST") {
      await route.fulfill({
        status: 422,
        json: { detail: "Write * between factors, for example 2*x instead of 2x" },
      });
      return;
    }
    await route.fallback();
  });
  await page.locator("#teacher-assign-equation").fill("2x+3=10");
  await page.getByRole("button", { name: "Giao bài cho 1 học sinh" }).click();
  await expect(page.locator(".teacher-workspace").getByRole("alert")).toContainText("Hãy viết dấu * giữa các thừa số");

  await page.getByRole("button", { name: "Chọn từ ngân hàng" }).click();
  await expect(page.getByText("Phương trình có dấu ngoặc")).toBeVisible();
  await expect(page.getByText("linear-distribute")).toHaveCount(0);

  for (const width of [1320, 768, 390]) {
    await page.setViewportSize({ width, height: 908 });
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1);
    expect(overflow, `/teacher should fit ${width}px`).toBe(false);
  }
});

test("student assignment cards on /exercises support full-card click", async ({ page }) => {
  await installApi(page);
  await page.route("**/api/v1/auth/me", route =>
    route.fulfill({
      json: {
        account_id: "7",
        email: "learner@example.com",
        csrf_token: "fixture-csrf-token",
        role: "student",
      },
    }),
  );
  await page.route("**/api/v1/assignments", route =>
    route.fulfill({
      json: [
        {
          id: "501",
          exercise_id: "1",
          exercise_key: "linear-distribute",
          equation_text: "2*(x+3)=10",
          problem_kind: "equation",
          assume_pos: false,
          statement: null,
          visibility: "assigned",
          student_id: "7",
          student_email: "learner@example.com",
          assigned_by: "90",
          assigned_by_email: "teacher@example.com",
          note: "Ôn lại quy tắc phân phối",
          due_at: null,
          assigned_at: "2026-12-14T10:00:00Z",
          has_attempt: true,
          completed: false,
          open_attempt_id: "11",
          completed_attempt_id: null,
        },
      ],
    }),
  );
  await page.goto("/exercises");
  const assignedCard = page.locator(".catalog-assigned-card").first();
  await expect(assignedCard).toBeVisible();
  await expect(assignedCard).toContainText("Phương trình có dấu ngoặc");
  await expect(assignedCard).not.toContainText("linear-distribute");
  await expect(assignedCard).toContainText("Ôn lại quy tắc phân phối");
  await assignedCard.click({ position: { x: 40, y: 40 } });
  await expect(page).toHaveURL(/\/practice\/11$/);
});
