import path from "node:path";
import { expect, test } from "@playwright/test";

const TEACHER_EMAIL = process.env.BATCH_LIVE_EMAIL || "teacher2@mathcdt.dev";
const TEACHER_PASSWORD = process.env.BATCH_LIVE_PASSWORD ?? "";
const LIVE_ENABLED = process.env.BATCH_LIVE === "1" && TEACHER_PASSWORD !== "";

// Students 14 (weak), 15 (weak), 17 (weak), 21 (support_dependent, rank 2), 31 (cold_start).
const TARGET_STUDENT_EMAILS = [
  "chi.le@student.mathcdt.dev",
  "dung.pham@student.mathcdt.dev",
  "giang.vu@student.mathcdt.dev",
  "lan.do@student.mathcdt.dev",
  "phuc.ta@student.mathcdt.dev",
];

const REFINE_MESSAGE = "Hạ độ khó xuống mức 1 cho nhóm phụ thuộc trợ giảng.";

test.describe("AI batch authoring live E2E", () => {
  test.skip(!LIVE_ENABLED, "Set BATCH_LIVE=1 to run against the real backend and AI provider");

  test("teacher plans, generates, and refines support-dependent student to level 1 without publishing", async ({ page }) => {
    test.setTimeout(300_000);

    // 1. Log in through the real login page.
    await page.goto("/login?next=/teacher");
    await page.getByLabel("Email", { exact: true }).fill(TEACHER_EMAIL);
    await page.getByLabel("Mật khẩu", { exact: true }).fill(TEACHER_PASSWORD);
    await page.getByRole("button", { name: "Đăng nhập" }).click();

    await expect(page).toHaveURL(/\/teacher$/);
    await expect(page.getByRole("heading", { level: 1, name: "Không gian Giảng viên" })).toBeVisible();

    // 2. Open the AI batch-assignment tab and select the 5 target students.
    await page.getByRole("tab", { name: "Giao bài AI" }).click();
    const panel = page.getByRole("tabpanel", { name: "Giao bài AI" });
    const search = panel.getByRole("searchbox", { name: "Tìm học sinh theo email" });

    for (const email of TARGET_STUDENT_EMAILS) {
      await search.fill(email);
      const checkbox = panel.getByRole("checkbox", { name: email, exact: true });
      await expect(checkbox).toBeVisible({ timeout: 15_000 });
      await expect(checkbox).toBeEnabled();
      await checkbox.check();
    }
    await expect(panel.getByText(`Đã chọn ${TARGET_STUDENT_EMAILS.length} học sinh`)).toBeVisible();

    // 3. Plan the batch (deterministic backend planner).
    await panel.getByRole("textbox", { name: "Ý định", exact: true }).fill("Ôn tập phù hợp từng học sinh");
    await panel.getByRole("button", { name: "Lập kế hoạch" }).click();

    const generateButton = panel.getByRole("button", { name: `Sinh ${TARGET_STUDENT_EMAILS.length} bài` });
    await expect(generateButton).toBeVisible({ timeout: 30_000 });
    await expect(panel.locator("[role='alert']")).toHaveCount(0);

    // 4. Generate exercises against the real AI provider and real STACK.
    await generateButton.click();

    const reviewStatus = panel.getByText(
      `${TARGET_STUDENT_EMAILS.length}/${TARGET_STUDENT_EMAILS.length} ô đã xử lý · ${TARGET_STUDENT_EMAILS.length} sẵn sàng · 0 lỗi`,
    );
    await expect(reviewStatus).toBeVisible({ timeout: 180_000 });
    await expect(panel.locator("[role='alert']")).toHaveCount(0);

    const review = panel.getByRole("region", { name: "Duyệt bài trước khi giao" });
    const cells = review.locator(".ai-cells > article.ai-cell");
    await expect(cells).toHaveCount(TARGET_STUDENT_EMAILS.length);
    for (let i = 0; i < TARGET_STUDENT_EMAILS.length; i++) {
      await expect(cells.nth(i).getByRole("checkbox", { name: /Chọn giao/ })).toBeChecked();
    }

    const supportDependentCell = cells.filter({ hasText: "Thường cần trợ giúp" });
    await expect(supportDependentCell).toHaveCount(1);
    await expect(supportDependentCell.getByText("Mức 2", { exact: true })).toBeVisible();

    // 5. Refine via chat: lower difficulty to level 1 for the support-dependent group.
    const chat = panel.getByRole("region", { name: "Chat điều chỉnh" });
    await chat.getByLabel("Yêu cầu điều chỉnh").fill(REFINE_MESSAGE);
    await chat.getByRole("button", { name: "Gửi yêu cầu điều chỉnh" }).click();

    await expect(chat.getByRole("log")).toContainText(REFINE_MESSAGE, { timeout: 150_000 });
    await expect(chat.getByRole("button", { name: "Gửi yêu cầu điều chỉnh" })).toBeEnabled({ timeout: 150_000 });

    // 6. Assert no error banner, all cells ready, and support-dependent student is now level 1.
    await expect(panel.locator("[role='alert']")).toHaveCount(0);
    await expect(reviewStatus).toBeVisible();
    await expect(cells).toHaveCount(TARGET_STUDENT_EMAILS.length);
    for (let i = 0; i < TARGET_STUDENT_EMAILS.length; i++) {
      await expect(cells.nth(i).getByRole("checkbox", { name: /Chọn giao/ })).toBeChecked();
    }
    await expect(supportDependentCell).toHaveCount(1);
    await expect(supportDependentCell.getByText("Mức 1", { exact: true })).toBeVisible();

    // Capture visual evidence without clicking publish.
    await page.screenshot({
      path: path.resolve(__dirname, "../../../test-results/batch-live-refine.png"),
      fullPage: true,
    });
  });
});
