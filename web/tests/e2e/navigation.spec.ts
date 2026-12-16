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
  await page.locator(".history-status-filters").getByRole("button", { name: /Hoàn thành/ }).click();
  await expect(page.locator("article")).toHaveCount(1);
  await expect(page.locator("article")).toContainText("Bài làm #12");
  await page.reload();
  await expect(page.locator("article")).toHaveCount(1);
  await page.getByRole("button", { name: "Xóa bộ lọc", exact: true }).click();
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
  await expect(dialog).toContainText("Phương trình có dấu ngoặc");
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
  await expect(page.locator(".history-feedback-banner")).toContainText("Đã xóa bài làm");
  await expect(page.locator(".history-feedback-banner").getByRole("button", { name: "Hoàn tác", exact: true })).toBeVisible();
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

test("catalog supports recommendation dismiss/restore, / and ? shortcuts, and display preferences persist across reload", async ({ page }) => {
  await installApi(page);
  await page.goto("/exercises");

  // Dismiss and restore recommendation (persisted across reload).
  await page.getByRole("button", { name: "Ẩn đề xuất", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Đã tạm ẩn đề xuất", exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "Đã tạm ẩn đề xuất", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Hiện lại đề xuất", exact: true }).click();
  await expect(page.getByRole("button", { name: "Ẩn đề xuất", exact: true })).toBeVisible();

  // `/` focuses catalog search; `?` opens Help modal with keyboard shortcuts.
  await page.locator(".catalog-intro h1").click();
  await page.keyboard.press("/");
  await expect(page.locator("#catalog-search")).toBeFocused();
  await page.locator(".catalog-intro h1").click();
  await page.keyboard.press("?");
  const helpDialog = page.getByRole("dialog", { name: "Luyện tập cùng MathCDT", exact: true });
  await expect(helpDialog).toBeVisible();
  await expect(helpDialog).toContainText("Phím tắt nhanh");
  await page.keyboard.press("Escape");

  // Display preferences modal toggles Dark Mode, Large Font, and Sound, persists across reload, and fits mobile 390px.
  await page.getByRole("button", { name: "Tùy chỉnh hiển thị", exact: true }).click();
  const prefsDialog = page.getByRole("dialog", { name: "Tùy chỉnh hiển thị", exact: true });
  await expect(prefsDialog).toBeVisible();
  await prefsDialog.getByRole("button", { name: "Tối", exact: true }).click();
  await prefsDialog.getByRole("button", { name: "Lớn", exact: true }).click();
  await prefsDialog.getByRole("switch", { name: /Phát âm báo nhẹ/ }).click();
  await prefsDialog.getByRole("button", { name: "Xong", exact: true }).click();

  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect(page.locator("html")).toHaveAttribute("data-font-scale", "large");
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect(page.locator("html")).toHaveAttribute("data-font-scale", "large");

  await page.setViewportSize({ width: 390, height: 908 });
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1);
  expect(overflow).toBe(false);
});

test("dark mode maintains WCAG AA text contrast across catalog, practice, history, and login", async ({ page }) => {
  await page.addInitScript(() => {
    window.localStorage.setItem("mathcdt:ui-preferences", JSON.stringify({ theme: "dark", fontScale: "normal", soundEnabled: false }));
  });
  await installApi(page);

  async function assertContrast(selectors: string[], surfaceSelectors: string[] = []) {
    const results = await page.evaluate(({ selectors, surfaceSelectors }) => {
      const parseColor = (raw: string): [number, number, number, number] => {
        const m = raw.match(/rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)(?:[,\s/]+([\d.]+))?\s*\)/i);
        if (!m) return [0, 0, 0, 0];
        return [Number(m[1]), Number(m[2]), Number(m[3]), m[4] === undefined ? 1 : Number(m[4])];
      };
      const blend = (fg: [number, number, number, number], bg: [number, number, number]): [number, number, number] => {
        const a = fg[3];
        return [
          Math.round(fg[0] * a + bg[0] * (1 - a)),
          Math.round(fg[1] * a + bg[1] * (1 - a)),
          Math.round(fg[2] * a + bg[2] * (1 - a)),
        ];
      };
      const luminance = ([r, g, b]: [number, number, number]) => {
        const lin = [r, g, b].map(v => {
          const c = v / 255;
          return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
        });
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2];
      };
      const contrastRatio = (a: [number, number, number], b: [number, number, number]) => {
        const l1 = luminance(a);
        const l2 = luminance(b);
        return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
      };
      const effectiveBg = (el: Element): [number, number, number] => {
        const layers: [number, number, number, number][] = [];
        let cur: Element | null = el;
        while (cur) {
          const parsed = parseColor(getComputedStyle(cur).backgroundColor);
          if (parsed[3] > 0) layers.push(parsed);
          cur = cur.parentElement;
        }
        let acc: [number, number, number] = [15, 17, 21];
        for (let i = layers.length - 1; i >= 0; i--) {
          acc = blend(layers[i], acc);
        }
        return acc;
      };

      const issues: string[] = [];
      for (const selector of selectors) {
        const el = document.querySelector(selector);
        if (!el) {
          issues.push(`Missing element: ${selector}`);
          continue;
        }
        const style = getComputedStyle(el);
        const fg = parseColor(style.color);
        const bg = effectiveBg(el);
        const ratio = contrastRatio(blend(fg, bg), bg);
        if (ratio < 4.5) {
          issues.push(`${selector}: contrast ${ratio.toFixed(2)} < 4.5 (fg=${style.color}, bg=rgb(${bg.join(", ")}))`);
        }
      }
      for (const selector of surfaceSelectors) {
        const el = document.querySelector(selector);
        if (!el) continue;
        const bg = getComputedStyle(el).backgroundColor;
        if (bg === "rgb(255, 255, 255)") {
          issues.push(`${selector}: surface stayed pure white rgb(255, 255, 255) in dark mode`);
        }
      }
      return issues;
    }, { selectors, surfaceSelectors });
    expect(results).toEqual([]);
  }

  await page.goto("/exercises");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect(page.locator(".catalog-eyebrow").first()).toBeVisible();
  await assertContrast(
    [
      ".catalog-intro h1",
      ".catalog-eyebrow",
      ".catalog-eyebrow svg",
      ".catalog-status-filters > button[aria-pressed='true']",
      ".catalog-status-filters > button[aria-pressed='true'] > span",
      ".catalog-status-filters > button[aria-pressed='false']",
      ".catalog-search-wrap > input",
      ".catalog-topic-filter select",
      ".catalog-progress-stats",
      ".catalog-section-heading > span",
      ".catalog-search-kbd",
      ".exercise-details h3",
      ".exercise-details p",
    ],
    [
      ".catalog-featured-card",
      ".catalog-search-wrap > input",
      ".catalog-topic-filter select",
      ".catalog-status-filters > button[aria-pressed='true'] > span",
      ".exercise-tile",
    ],
  );

  await page.goto("/practice/11");
  await expect(page.locator(".practice-step")).toHaveCount(1);
  await assertContrast(
    [
      ".practice-page-heading h1",
      ".practice-card-heading h2",
      ".practice-step-number",
      ".practice-step-feedback",
      ".practice-composer > label",
      ".practice-equation-editor",
    ],
    [
      ".practice-card",
      ".practice-step",
      ".practice-equation-editor",
    ],
  );

  await page.goto("/history");
  await expect(page.locator("article")).toHaveCount(2);
  await assertContrast(
    [
      "#history-title",
      ".history-progress-stats",
      ".history-search-wrap > input",
      ".history-status-filters > button[aria-pressed='true']",
      ".history-status-filters > button[aria-pressed='false']",
      "#history-sort",
      "button[aria-label='Xóa bài làm #11']",
    ],
    [
      ".history-search-wrap > input",
      "#history-sort",
    ],
  );

  await page.route("**/api/v1/auth/me", route => route.fulfill({ status: 401, json: { detail: "Unauthorized" } }));
  await page.goto("/login");
  await expect(page.locator(".auth-form-heading h1")).toBeVisible();
  await assertContrast(
    [
      ".auth-form-heading h1",
      ".auth-form-field > label",
      ".auth-form-field input",
    ],
    [
      ".auth-form-container",
      ".auth-form-field input",
    ],
  );
});

test("catalog supports unified kind filter, cross-filtered counts, URL persistence, Esc clear, pagination, assignments error, and large font mobile fit", async ({ page }) => {
  const api = await installApi(page);
  api.state.exercises = [
    ...api.state.exercises.map((ex, idx) => ({
      ...ex,
      problem_kind: "equation" as const,
      difficulty_rank: idx === 0 ? 1 : 2,
      primary_skill_name: idx === 0 ? "Phân phối ngoặc" : "Chuyển vế",
    })),
    {
      id: "5",
      exercise_key: "calc-diff-1",
      equation_text: "x^2",
      problem_kind: "derivative" as const,
      difficulty_rank: 3,
      primary_skill_name: "Đạo hàm cơ bản",
      has_attempt: false,
      completed: false,
    },
  ];

  await page.goto("/exercises");
  // Root /exercises breadcrumb should not render a redundant self-link.
  const breadcrumb = page.getByRole("navigation", { name: "Đường dẫn" });
  await expect(breadcrumb.getByRole("link")).toHaveCount(0);
  await expect(breadcrumb).toContainText("Bài tập");

  // Unified kind filter includes legacy equation exercises under "Giải phương trình".
  await page.locator("#catalog-topic").selectOption("Giải phương trình");
  await expect(page.locator(".exercise-grid > li")).toHaveCount(4);

  // Cross-filtered status tab counts reflect the active kind filter (not all 5).
  const notStartedTab = page.locator(".catalog-status-filters > button").nth(1);
  await expect(notStartedTab).toContainText("2");

  // URL persistence restores filters after reload.
  await expect(page).toHaveURL(/kind=/);
  await page.reload();
  await expect(page.locator("#catalog-topic")).toHaveValue("Giải phương trình");
  await expect(page.locator(".exercise-grid > li")).toHaveCount(4);

  // Clear filters resets state and URL.
  await page.getByRole("button", { name: "Xóa bộ lọc", exact: true }).click();
  await expect(page.locator(".exercise-grid > li")).toHaveCount(5);
  await expect(page).toHaveURL(/\/exercises$/);

  // Escape clears search input.
  const search = page.locator("#catalog-search");
  await search.fill("Phân phối");
  await expect(page.locator(".exercise-grid > li")).toHaveCount(1);
  await search.press("Escape");
  await expect(search).toHaveValue("");
  await expect(page.locator(".exercise-grid > li")).toHaveCount(5);

  // Large font scale scales catalog controls and fits 390px without horizontal overflow.
  await page.evaluate(() => document.documentElement.setAttribute("data-font-scale", "large"));
  const searchSize = await search.evaluate(el => parseFloat(getComputedStyle(el).fontSize));
  expect(searchSize).toBeGreaterThanOrEqual(15);
  await page.setViewportSize({ width: 390, height: 908 });
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1);
  expect(overflow).toBe(false);
  await page.setViewportSize({ width: 1280, height: 800 });

  // Assignments error surfaces alert + retry instead of failing silently.
  await page.route("**/api/v1/auth/me", route => route.fulfill({ json: { ...api.state.user, role: "student" } }));
  await page.route("**/api/v1/assignments", route => route.fulfill({ status: 503, json: { detail: "Unavailable" } }));
  await page.reload();
  const assignAlert = page.locator(".catalog-assignments-error");
  await expect(assignAlert).toBeVisible();
  await expect(assignAlert.getByRole("button", { name: "Thử lại", exact: true })).toBeVisible();
  await page.unroute("**/api/v1/assignments");
  await page.unroute("**/api/v1/auth/me");

  // Pagination appears when > 18 exercises are present.
  api.state.exercises = Array.from({ length: 20 }, (_, i) => ({
    id: String(100 + i),
    exercise_key: `linear-two-step-${i + 1}`,
    equation_text: `${i + 2}*x-1=5`,
    problem_kind: "equation" as const,
    difficulty_rank: 2,
    has_attempt: false,
    completed: false,
  }));
  await page.reload();
  await expect(page.locator(".exercise-grid > li")).toHaveCount(18);
  const pagination = page.getByRole("navigation", { name: "Phân trang bài tập" });
  await expect(pagination).toContainText("Trang 1 / 2");
  await pagination.getByRole("button", { name: "Trang sau" }).click();
  await expect(page.locator(".exercise-grid > li")).toHaveCount(2);
  await expect(pagination).toContainText("Trang 2 / 2");
});

test("history supports search, / shortcut, kind filter, sort, URL persistence, delete undo, pagination, and large font mobile fit", async ({ page }) => {
  const api = await installApi(page);
  api.state.exercises.push({
    id: "5",
    exercise_key: "calc-diff-1",
    equation_text: "x^2",
    problem_kind: "derivative" as const,
    difficulty_rank: 3,
    primary_skill_name: "Đạo hàm cơ bản",
    has_attempt: true,
    completed: false,
  });
  api.state.attempts["13"] = {
    id: "13",
    original_equation: "x^2",
    problem_kind: "derivative",
    state_version: "0",
    completed: false,
    steps: [],
    checks: [],
    current_path: { step_ids: [], check_ids: [] },
  };
  api.state.attemptExercises["13"] = "5";

  await page.goto("/history");
  await expect(page.locator("article")).toHaveCount(3);
  await expect(page.locator("article time").first()).toBeVisible();

  // "/" focuses search input; typing filters; Escape clears.
  await page.locator("#history-title").click();
  await page.keyboard.press("/");
  const search = page.locator("#history-search");
  await expect(search).toBeFocused();
  await search.fill("Đạo hàm");
  await expect(page.locator("article")).toHaveCount(1);
  await expect(page.locator("article")).toContainText("Bài làm #13");
  await search.press("Escape");
  await expect(search).toHaveValue("");
  await expect(page.locator("article")).toHaveCount(3);

  // Kind filter updates cross-filtered status tab counts.
  await page.locator("#history-kind").selectOption("equation");
  await expect(page.locator("article")).toHaveCount(2);
  const inProgressTab = page.locator(".history-status-filters > button").nth(1);
  await expect(inProgressTab).toContainText("1");

  // Sort completed first.
  await page.locator("#history-sort").selectOption("completed_first");
  await expect(page.locator("article").first()).toContainText("Bài làm #12");

  // Filtered empty state provides safe-place reset button.
  await search.fill("khong-co-ket-qua");
  await expect(page.locator("article")).toHaveCount(0);
  await page.locator(".history-empty").getByRole("button", { name: "Xóa bộ lọc", exact: true }).click();
  await expect(page.locator("article")).toHaveCount(3);

  // Delete -> Undo restores attempt via POST /attempts/11/restore.
  await page.getByRole("button", { name: "Xóa bài làm #11", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Xóa bài làm #11?" });
  await dialog.getByRole("button", { name: "Xóa bài làm", exact: true }).click();
  await expect(page.locator("article")).toHaveCount(2);
  await page.locator(".history-feedback-banner").getByRole("button", { name: "Hoàn tác", exact: true }).click();
  await expect(page.locator(".history-feedback-banner")).toContainText("Đã khôi phục bài làm");
  await expect(page.locator("article")).toHaveCount(3);

  // Large font scale scales controls and fits 390px without horizontal overflow.
  await page.evaluate(() => document.documentElement.setAttribute("data-font-scale", "large"));
  const searchSize = await search.evaluate(el => parseFloat(getComputedStyle(el).fontSize));
  expect(searchSize).toBeGreaterThanOrEqual(15);
  await page.setViewportSize({ width: 390, height: 908 });
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1);
  expect(overflow).toBe(false);
  await page.setViewportSize({ width: 1280, height: 800 });

  // Pagination appears when > 12 attempts exist.
  for (let i = 14; i <= 26; i += 1) {
    api.state.attempts[String(i)] = {
      id: String(i),
      original_equation: `${i}*x=10`,
      state_version: "0",
      completed: false,
      steps: [],
      checks: [],
      current_path: { step_ids: [], check_ids: [] },
    };
    api.state.attemptExercises[String(i)] = "1";
  }
  await page.reload();
  await expect(page.locator("article")).toHaveCount(12);
  const pagination = page.getByRole("navigation", { name: "Phân trang lịch sử" });
  await expect(pagination).toContainText("Trang 1 / 2");
  await pagination.getByRole("button", { name: "Trang sau" }).click();
  await expect(page.locator("article")).toHaveCount(4);
  await expect(pagination).toContainText("Trang 2 / 2");
});
