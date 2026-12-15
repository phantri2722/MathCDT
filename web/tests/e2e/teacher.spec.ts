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
      json: [
        { id: "1", skill_key: "linear-equation-balance", name_vi: "Thực hiện cùng một phép biến đổi ở hai vế" },
        { id: "2", skill_key: "polynomial-derivative", name_vi: "Tính đạo hàm đa thức" },
      ],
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

test("teacher workspace simplifies authoring, uses searchable skill picker, and meets touch targets", async ({ page }) => {
  await installTeacherRoutes(page);
  await page.goto("/teacher");

  await expect(page.getByRole("heading", { level: 1, name: "Không gian Giảng viên" })).toBeVisible();
  await expect(page.getByText("Mã bài tập")).toHaveCount(0);

  const verifiedOption = page.locator("label", { hasText: "verified@example.com" });
  const pendingOption = page.locator("label", { hasText: "pending@example.com" });
  await expect(pendingOption).toContainText("Chưa xác thực email");
  await expect(verifiedOption.locator('input[type="checkbox"]')).toBeEnabled();
  await expect(pendingOption.locator('input[type="checkbox"]')).toBeDisabled();

  // Without selected students, teacher can save directly to the shared bank (validates empty equation).
  await page.getByRole("button", { name: "Lưu vào ngân hàng chung" }).click();
  await expect(page.locator(".teacher-workspace").getByRole("alert")).toContainText("Vui lòng nhập biểu thức hoặc phương trình");

  await verifiedOption.locator('input[type="checkbox"]').check();
  const chipRemove = page.getByRole("button", { name: "Bỏ chọn verified@example.com" });
  await expect(chipRemove).toBeVisible();
  const box = await chipRemove.boundingBox();
  expect(box?.width).toBeGreaterThanOrEqual(24);
  expect(box?.height).toBeGreaterThanOrEqual(24);

  // Classification stays collapsed until opened; SkillPicker opens upward, filters by kind, and searches accent-insensitively.
  const skillCombobox = page.locator("#teacher-assign-skill");
  await expect(skillCombobox).toHaveCount(0);
  await page.getByRole("button", { name: /Phân loại kỹ năng & độ khó/ }).click();
  await expect(skillCombobox).toBeVisible();
  await skillCombobox.click();
  await expect(page.getByText("Giải phương trình (1)")).toBeVisible();
  await expect(page.getByRole("option", { name: "Tính đạo hàm đa thức" })).toHaveCount(0);
  await page.getByRole("button", { name: "Xem thêm 1 kỹ năng khác" }).click();
  await expect(page.getByRole("option", { name: "Tính đạo hàm đa thức" })).toBeVisible();
  await page.getByLabel("Tìm kỹ năng").fill("bien doi");
  await page.getByRole("option", { name: "Thực hiện cùng một phép biến đổi ở hai vế" }).click();
  await expect(skillCombobox).toContainText("Thực hiện cùng một phép biến đổi ở hai vế");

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

  await page.getByRole("button", { name: /Chọn từ ngân hàng/ }).click();
  await expect(page.getByText("Phương trình có dấu ngoặc")).toBeVisible();
  await expect(page.getByText("linear-distribute")).toHaveCount(0);

  for (const width of [1320, 768, 390]) {
    await page.setViewportSize({ width, height: 908 });
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1);
    expect(overflow, `/teacher should fit ${width}px`).toBe(false);
  }
});

test("teacher catalog uses single create/assign entry and mounts MathLive keyboard inside edit dialog", async ({ page }) => {
  await installTeacherRoutes(page);
  await page.route("**/api/v1/exercises", route =>
    route.fulfill({
      json: [
        {
          id: "1",
          exercise_key: "teacher-custom-1",
          equation_text: "2*x+3=11",
          problem_kind: "equation",
          assume_pos: false,
          statement: "Giải phương trình tìm x.",
          author_id: "90",
          visibility: "public",
          difficulty_rank: 2,
          primary_skill_key: "linear-equation-balance",
          has_attempt: false,
          completed: false,
        },
      ],
    }),
  );

  await page.goto("/exercises");
  await expect(page.getByRole("link", { name: "Tạo & giao bài" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Giao bài cho học sinh" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Tạo bài tập" })).toHaveCount(0);

  // Open edit modal and switch to MathLive input mode; virtual keyboard container must mount inside the top-layer <dialog>.
  await page.getByRole("button", { name: /^Sửa:/ }).click();
  const dialog = page.getByRole("dialog", { name: "Chỉnh sửa bài tập" });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByText("Mã bài tập")).toHaveCount(0);

  await dialog.getByRole("button", { name: "Nhập công thức" }).click();
  const mathField = dialog.locator("math-field");
  await expect(mathField).toBeVisible();
  await mathField.focus();
  const keyboardState = await page.evaluate(() => {
    const dlg = document.querySelector("dialog.app-dialog[open]");
    const vk = (window as Window & { mathVirtualKeyboard?: { container?: HTMLElement | null; show?: () => void } }).mathVirtualKeyboard;
    vk?.show?.();
    const kb = dlg?.querySelector(".ML__keyboard") as HTMLElement | null;
    return {
      containerMatchesDialog: Boolean(dlg && vk && vk.container === dlg),
      mountedInsideDialog: Boolean(kb),
      position: kb ? getComputedStyle(kb).position : null,
    };
  });
  expect(keyboardState).toEqual({
    containerMatchesDialog: true,
    mountedInsideDialog: true,
    position: "fixed",
  });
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
