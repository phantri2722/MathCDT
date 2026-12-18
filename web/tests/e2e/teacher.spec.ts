import { expect, test, type Page } from "@playwright/test";
import { installApi } from "../fixtures/api";
import { DRAFT_RATIONALE, installTeacherAiRoutes, LOWER_DIFFICULTY, REPLACE_ADVANCED } from "../fixtures/teacher-ai";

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

test("teacher workspace meets HCI Group 1 tokens, typography >= 12px, focus-visible, and SPA breadcrumb", async ({ page }) => {
  await installTeacherRoutes(page);
  await page.goto("/teacher");
  await expect(page.getByRole("heading", { level: 1, name: "Không gian Giảng viên" })).toBeVisible();

  const rootVars = await page.evaluate(() => {
    const cs = getComputedStyle(document.documentElement);
    return {
      dangerBg: cs.getPropertyValue("--danger-bg").trim(),
      dangerBorder: cs.getPropertyValue("--danger-border").trim(),
    };
  });
  expect(rootVars.dangerBg).not.toBe("");
  expect(rootVars.dangerBorder).not.toBe("");

  await page.getByRole("button", { name: /Phân loại kỹ năng & độ khó/ }).click();
  await page.locator("#teacher-assign-skill").click();

  const smallestFont = await page.evaluate(() => {
    const root = document.querySelector(".teacher-workspace");
    if (!root) return 0;
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    let min = Infinity;
    let node: Node | null;
    while ((node = walker.nextNode())) {
      if (!node.textContent?.trim()) continue;
      const el = node.parentElement;
      if (!el) continue;
      const cs = getComputedStyle(el);
      if (cs.display === "none" || cs.visibility === "hidden") continue;
      const rect = el.getBoundingClientRect();
      if (rect.width === 0 || rect.height === 0) continue;
      min = Math.min(min, parseFloat(cs.fontSize));
    }
    return min;
  });
  expect(smallestFont).toBeGreaterThanOrEqual(12);

  // Close SkillPicker and trigger keyboard modality so :focus-visible activates.
  await page.keyboard.press("Escape");
  await page.locator("#teacher-assign-kind").focus();
  await page.keyboard.press("Tab");
  const focusedOutline = await page.evaluate(() => {
    const el = document.activeElement as HTMLElement | null;
    if (!el) return null;
    const cs = getComputedStyle(el);
    return {
      id: el.id,
      matchesFocusVisible: el.matches(":focus-visible"),
      outlineStyle: cs.outlineStyle,
      outlineWidth: parseFloat(cs.outlineWidth),
    };
  });
  expect(focusedOutline?.matchesFocusVisible).toBe(true);
  expect(focusedOutline?.outlineStyle).not.toBe("none");
  expect(focusedOutline?.outlineWidth).toBeGreaterThanOrEqual(2);

  await page.locator("#teacher-assign-skill").focus();
  await page.keyboard.press("Shift+Tab");
  await page.keyboard.press("Tab");
  const skillOutline = await page.evaluate(() => {
    const el = document.querySelector("#teacher-assign-skill") as HTMLElement | null;
    if (!el) return null;
    const cs = getComputedStyle(el);
    return {
      isActive: document.activeElement === el,
      matchesFocusVisible: el.matches(":focus-visible"),
      outlineStyle: cs.outlineStyle,
      outlineWidth: parseFloat(cs.outlineWidth),
    };
  });
  expect(skillOutline?.isActive).toBe(true);
  expect(skillOutline?.matchesFocusVisible).toBe(true);
  expect(skillOutline?.outlineStyle).not.toBe("none");
  expect(skillOutline?.outlineWidth).toBeGreaterThanOrEqual(2);

  await page.evaluate(() => {
    (window as Window & { __spaMarker?: string }).__spaMarker = "alive";
  });
  await page.getByRole("navigation", { name: "Đường dẫn" }).getByRole("link", { name: "Học tập" }).click();
  await expect(page).toHaveURL(/\/exercises$/);
  const spaMarker = await page.evaluate(() => (window as Window & { __spaMarker?: string }).__spaMarker);
  expect(spaMarker).toBe("alive");
});

test("teacher workspace supports ARIA tab keyboard navigation, SkillPicker Escape isolation, accounts retry, and CTA focus", async ({ page }) => {
  await installTeacherRoutes(page);
  await page.goto("/teacher");
  await expect(page.getByRole("tabpanel")).toHaveAttribute("id", "teacher-panel-assign");

  // ArrowRight / ArrowLeft moves between ARIA tabs and tabpanels.
  const assignTab = page.getByRole("tab", { name: /Tạo & giao bài/ });
  await assignTab.focus();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("tab", { name: "Giao bài AI" })).toBeFocused();
  await expect(page.getByRole("tabpanel")).toHaveAttribute("id", "teacher-panel-ai");
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("tab", { name: /Bài đã giao/ })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("tabpanel")).toHaveAttribute("id", "teacher-panel-list");
  await page.keyboard.press("ArrowLeft");
  await page.keyboard.press("ArrowLeft");
  await expect(assignTab).toHaveAttribute("aria-selected", "true");

  // Touch target >= 24px on Chọn tất cả / Bỏ chọn and aria-pressed on mode toggles.
  const selectAllBtn = page.getByRole("button", { name: "Chọn tất cả", exact: true });
  const selectAllBox = await selectAllBtn.boundingBox();
  expect(selectAllBox?.height).toBeGreaterThanOrEqual(24);
  await expect(page.getByRole("button", { name: "Tạo bài mới", exact: true })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("button", { name: "Cú pháp", exact: true })).toHaveAttribute("aria-pressed", "true");

  // SkillPicker ArrowDown + Enter selects and returns focus to trigger.
  await page.getByRole("button", { name: /Phân loại kỹ năng & độ khó/ }).click();
  const skillTrigger = page.locator("#teacher-assign-skill");
  await skillTrigger.focus();
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  await expect(skillTrigger).toContainText("Thực hiện cùng một phép biến đổi ở hai vế");
  await expect(skillTrigger).toBeFocused();

  // Existing-exercise CTA focuses student search when 0 students selected.
  await page.getByRole("button", { name: /Chọn từ ngân hàng/ }).click();
  await page.locator('input[name="bank-exercise"]').first().check();
  await page.getByRole("button", { name: "Chọn học sinh để giao bài", exact: true }).click();
  await expect(page.locator('input[aria-label="Tìm theo email học sinh"]')).toBeFocused();

  // Accounts 503 surfaces error alert with retry button and recovers when retried.
  let failAccounts = true;
  await page.route("**/api/v1/accounts*", route => {
    if (failAccounts) {
      return route.fulfill({ status: 503, json: { detail: "Service unavailable" } });
    }
    return route.fulfill({
      json: {
        items: [{ id: "101", email: "verified@example.com", role: "student", verified: true, created_at: "2026-12-01T00:00:00Z" }],
        total: 1,
      },
    });
  });
  await page.locator('input[aria-label="Tìm theo email học sinh"]').fill("ver");
  const studentAlert = page.getByRole("tabpanel").locator(".teacher-student-list").getByRole("alert");
  await expect(studentAlert).toBeVisible();
  failAccounts = false;
  await studentAlert.getByRole("button", { name: "Thử lại", exact: true }).click();
  await expect(page.getByRole("tabpanel").locator("label", { hasText: "verified@example.com" })).toBeVisible();
});

test("SkillPicker Escape inside edit dialog closes only the picker without closing the parent dialog", async ({ page }) => {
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
  await page.getByRole("button", { name: /^Sửa:/ }).click();
  const dialog = page.getByRole("dialog", { name: "Chỉnh sửa bài tập" });
  await expect(dialog).toBeVisible();
  const skillTrigger = dialog.locator("#catalog-author-skill");
  await skillTrigger.click();
  await expect(dialog.getByRole("listbox")).toBeVisible();

  await page.keyboard.press("Escape");
  await expect(dialog.getByRole("listbox")).toHaveCount(0);
  await expect(dialog).toBeVisible();
  await expect(skillTrigger).toBeFocused();
});

test("teacher student inspector uses unified Vietnamese step labels with status icons", async ({ page }) => {
  await installTeacherRoutes(page);
  await page.route("**/api/v1/attempts?owner_id=101", route =>
    route.fulfill({
      json: [
        {
          id: "201",
          exercise_id: "1",
          original_equation: "2*(x+3)=10",
          problem_kind: "equation",
          assume_pos: false,
          statement: null,
          state_version: "2",
          completed: false,
        },
      ],
    }),
  );
  await page.route("**/api/v1/attempts/201?owner_id=101", route =>
    route.fulfill({
      json: {
        id: "201",
        original_equation: "2*(x+3)=10",
        problem_kind: "equation",
        assume_pos: false,
        statement: null,
        state_version: "2",
        completed: false,
        steps: [
          { id: "301", position: 1, revision_number: 1, equation_text: "2*x+3=10" },
          { id: "302", position: 2, revision_number: 1, equation_text: "x^2=4" },
        ],
        checks: [
          { id: "401", step_id: "301", predecessor_step_id: null, outcome: "invalid", feedback: "Chưa tương đương." },
          { id: "402", step_id: "302", predecessor_step_id: "301", outcome: "unsupported", feedback: "Ngoài phạm vi." },
        ],
        current_path: { step_ids: ["301", "302"], check_ids: ["401", "402"] },
      },
    }),
  );

  await page.goto("/teacher");
  await page.getByRole("tab", { name: /Học sinh & bài làm/ }).click();
  await page.getByRole("button", { name: /verified@example\.com/ }).click();
  await page.getByRole("button", { name: "Xem các bước", exact: true }).click();

  const detail = page.locator("#teacher-panel-students");
  const invalidTag = detail.locator(".ui-tag", { hasText: "Chưa tương đương" });
  const unsupportedTag = detail.locator(".ui-tag", { hasText: "Chưa hỗ trợ" });
  await expect(invalidTag).toBeVisible();
  await expect(unsupportedTag).toBeVisible();
  await expect(invalidTag.locator("svg")).toHaveCount(1);
  await expect(unsupportedTag.locator("svg")).toHaveCount(1);
});

test("dark mode maintains WCAG AA contrast on teacher workspace headings, labels, and controls", async ({ page }) => {
  await page.addInitScript(() => {
    window.localStorage.setItem("mathcdt:ui-preferences", JSON.stringify({ theme: "dark", fontScale: "normal", soundEnabled: false }));
  });
  await installTeacherRoutes(page);
  await page.goto("/teacher");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect(page.locator("#author-assign-title")).toBeVisible();
  await expect(page.getByText("verified@example.com")).toBeVisible();

  const issues = await page.evaluate(() => {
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

    const checks: [string, Element | null][] = [
      ["#author-assign-title", document.querySelector("#author-assign-title")],
      ["#select-students-title", document.querySelector("#select-students-title")],
      ["select#teacher-assign-kind", document.querySelector("select#teacher-assign-kind")],
      ["input#teacher-assign-equation", document.querySelector("input#teacher-assign-equation")],
      ["input Tìm email học sinh", document.querySelector("input[aria-label='Tìm theo email học sinh']")],
      ["textarea#teacher-assign-statement", document.querySelector("textarea#teacher-assign-statement")],
      ["button Tạo bài mới", Array.from(document.querySelectorAll("button")).find(b => b.textContent?.trim() === "Tạo bài mới") ?? null],
      ["button Chọn từ ngân hàng", Array.from(document.querySelectorAll("button")).find(b => b.textContent?.includes("Chọn từ ngân hàng")) ?? null],
      ["button Cú pháp", Array.from(document.querySelectorAll("button")).find(b => b.textContent?.trim() === "Cú pháp") ?? null],
      ["button Chọn tất cả", Array.from(document.querySelectorAll("button")).find(b => b.textContent?.trim() === "Chọn tất cả") ?? null],
      ["label Dạng toán", Array.from(document.querySelectorAll("label, span")).find(e => e.textContent?.trim() === "Dạng toán") ?? null],
      ["label Biểu thức / phương trình", Array.from(document.querySelectorAll("label, span")).find(e => e.textContent?.trim() === "Biểu thức / phương trình") ?? null],
      ["student email", Array.from(document.querySelectorAll(".teacher-student-option div")).find(e => e.textContent?.includes("verified@example.com")) ?? null],
    ];

    const failures: string[] = [];
    for (const [label, el] of checks) {
      if (!el) {
        failures.push(`Missing element: ${label}`);
        continue;
      }
      const style = getComputedStyle(el);
      const fg = parseColor(style.color);
      const bg = effectiveBg(el);
      const ratio = contrastRatio(blend(fg, bg), bg);
      if (ratio < 4.5) {
        failures.push(`${label}: contrast ${ratio.toFixed(2)} < 4.5 (fg=${style.color}, bg=rgb(${bg.join(", ")}))`);
      }
      if (style.backgroundColor === "rgb(255, 255, 255)") {
        failures.push(`${label}: background stayed pure white rgb(255, 255, 255)`);
      }
    }

    const checkbox = document.querySelector(".ui-checkbox");
    if (checkbox && getComputedStyle(checkbox).backgroundColor === "rgb(255, 255, 255)") {
      failures.push(".ui-checkbox: background stayed pure white rgb(255, 255, 255)");
    }

    return failures;
  });

  expect(issues).toEqual([]);
});

test("teacher AI assignment plans, generates, refines, and retries one publish for the student", async ({ page }) => {
  const api = await installTeacherRoutes(page);
  const batch = await installTeacherAiRoutes(page, { csrf: api.state.user.csrf_token });
  batch.saved.set("previous", [{
    id: "401", exercise_id: "601", exercise_key: "previous-assignment", equation_text: "x+4=10",
    student_id: "105", student_email: "hoc-sinh-5@example.com", assigned_by: "90",
    note: "Bài giao trước", assigned_at: "2026-12-17T01:00:00Z", has_attempt: false, completed: false,
  }]);
  await page.goto("/teacher");
  const aiTab = page.getByRole("tab", { name: "Giao bài AI" });
  await aiTab.click();
  const panel = page.getByRole("tabpanel", { name: "Giao bài AI" });
  const search = panel.getByRole("searchbox", { name: "Tìm học sinh theo email" });
  await expect(panel.getByRole("checkbox", { name: /Chưa xác thực email/ })).toBeDisabled();
  await panel.getByRole("checkbox", { name: "hoc-sinh-1@example.com", exact: true }).check();
  await panel.getByRole("button", { name: "Trang sau" }).click();
  await expect(panel.getByRole("checkbox", { name: "trang-43@example.com" })).toBeVisible();
  await expect(panel.getByText("Đã chọn 1 học sinh")).toBeVisible();
  await search.fill("hoc-sinh-2");
  await panel.getByRole("checkbox", { name: "hoc-sinh-2@example.com", exact: true }).check();
  await expect(panel.getByRole("checkbox", { name: "hoc-sinh-1@example.com", exact: true })).toHaveCount(0);
  await expect(panel.getByRole("button", { name: "Bỏ chọn hoc-sinh-1@example.com" })).toBeVisible();
  await search.fill("hoc-sinh");
  for (let i = 3; i <= 7; i++) {
    await panel.getByRole("checkbox", { name: `hoc-sinh-${i}@example.com`, exact: true }).check();
  }

  await panel.getByRole("textbox", { name: "Ý định", exact: true }).fill("Ôn phép biến đổi hai vế");
  await panel.getByRole("combobox", { name: "Kỹ năng", exact: true }).selectOption("linear-equation-balance");
  await panel.getByRole("combobox", { name: "Dạng toán", exact: true }).selectOption("equation");
  await panel.getByRole("combobox", { name: "Độ khó mục tiêu", exact: true }).selectOption("2");
  await page.getByRole("tab", { name: /Bài đã giao/ }).click();
  await aiTab.click();
  await expect(panel.getByText("Đã chọn 7 học sinh")).toBeVisible();
  await expect(panel.getByRole("textbox", { name: "Ý định", exact: true })).toHaveValue("Ôn phép biến đổi hai vế");

  const leaveDialog = page.waitForEvent("dialog").then(async dialog => {
    expect(dialog.message()).toContain("Bản nháp giao bài AI");
    await dialog.dismiss();
  });
  await page.getByRole("navigation", { name: "Điều hướng chính" }).getByRole("link", { name: "Bài tập" }).click();
  await leaveDialog;
  await expect(page).toHaveURL(/\/teacher$/);

  await panel.getByRole("button", { name: "Lập kế hoạch" }).click();
  await expect(panel.getByText("Học sinh 7 · Chưa xác thực email")).toBeVisible();
  await expect(panel.getByText("Học sinh 6 · Giỏi")).toBeVisible();
  await panel.getByText("Độ tin cậy vừa", { exact: true }).first().click();
  await expect(panel.getByText("Hoàn thành độc lập · 2 lượt làm").first()).toBeVisible();

  await panel.getByRole("button", { name: "Sinh 6 bài" }).click();
  try {
    await expect(panel.getByText("1/6 ô đã xử lý · 1 sẵn sàng · 0 lỗi")).toBeVisible();
    expect(batch.generateCalls.slice(0, 2).map(rows => rows.length).sort()).toEqual([1, 5]);
  } finally {
    batch.releaseFirstBatch();
  }
  const weak = panel.getByRole("article", { name: "Học sinh 1 · Bài 1", exact: true });
  await expect(weak.getByRole("alert")).toContainText("STACK chưa kiểm tra được ô này");
  await expect(panel.getByText("6/6 ô đã xử lý · 5 sẵn sàng · 1 lỗi")).toBeVisible();
  await weak.getByRole("button", { name: "Thử sinh lại" }).click();
  await expect(weak.getByRole("checkbox", { name: /Chọn giao/ })).toBeChecked();
  await expect(weak.getByText("Chưa có mốc")).toBeVisible();
  expect(batch.generateCalls[2].map(row => row.row_id)).toEqual(["101:1"]);

  const chat = panel.getByRole("region", { name: "Chat điều chỉnh" });
  await weak.getByRole("checkbox", { name: /Chọn giao/ }).uncheck();
  await chat.getByLabel("Phạm vi điều chỉnh").selectOption("row_ids");
  await chat.getByRole("checkbox", { name: "Học sinh 1 · Bài 1", exact: true }).check();
  await chat.getByLabel("Yêu cầu điều chỉnh").fill(LOWER_DIFFICULTY);
  await chat.getByRole("button", { name: "Gửi yêu cầu điều chỉnh" }).click();
  await expect(weak.getByText("Mức 1", { exact: true })).toBeVisible();
  await expect(weak.getByRole("checkbox", { name: /Chọn giao/ })).toBeChecked();
  const other = panel.getByRole("article", { name: "Học sinh 2 · Bài 1", exact: true });
  await expect(other.getByText("Mức 2", { exact: true })).toBeVisible();

  const unchanged = panel.getByRole("checkbox", { name: "Chọn giao Học sinh 4 · Bài 1" });
  await unchanged.uncheck();
  await panel.getByRole("checkbox", { name: "Chọn giao Học sinh 6 · Bài 1" }).uncheck();
  await chat.getByLabel("Phạm vi điều chỉnh").selectOption("all");
  await chat.getByLabel("Yêu cầu điều chỉnh").fill(REPLACE_ADVANCED);
  await chat.getByRole("button", { name: "Gửi yêu cầu điều chỉnh" }).click();
  const advanced = panel.getByRole("article", { name: /^Học sinh 6 · Bài/ });
  await expect(advanced.getByText("Mức 3", { exact: true })).toHaveCount(3);
  await expect(advanced.getByRole("checkbox", { checked: true })).toHaveCount(3);
  await expect(unchanged).not.toBeChecked();
  await expect(chat.getByRole("log")).toContainText(LOWER_DIFFICULTY);
  await expect(chat.getByRole("log")).toContainText(REPLACE_ADVANCED);

  await other.getByRole("button", { name: "Sửa ô" }).click();
  const edit = page.getByRole("dialog", { name: "Sửa ô bài tập" });
  await edit.getByLabel("Biểu thức (cú pháp Maxima)").fill("4*x+102=20");
  await edit.getByRole("button", { name: "Lưu ô" }).click();
  await expect(edit).toBeHidden();
  expect(batch.verifiedEdits()).toBe(1);
  await expect(other.getByText("Chưa có mốc")).toBeVisible();
  await panel.getByRole("article", { name: "Học sinh 3 · Bài 1", exact: true }).getByRole("button", { name: "Xóa ô" }).click();

  await panel.getByRole("button", { name: "Xem lại và giao bài" }).click();
  const confirm = page.getByRole("dialog", { name: "Xác nhận giao bài AI" });
  await expect(confirm.getByText("Giao 6 ô cho 4 học sinh")).toBeVisible();
  await confirm.getByLabel("Hạn hoàn thành", { exact: true }).fill("2027-01-15T10:00");
  await confirm.getByLabel("Ghi chú chung cho học sinh").fill("Nộp trước buổi học sau");
  await confirm.getByRole("button", { name: "Xác nhận giao bài", exact: true }).evaluate(button => {
    (button as HTMLButtonElement).click();
    (button as HTMLButtonElement).click();
  });
  await expect(confirm.getByRole("alert")).toContainText("cùng mã giao bài");
  expect(batch.publishCalls).toHaveLength(1);
  await expect(confirm.getByLabel("Hạn hoàn thành", { exact: true })).toBeDisabled();

  let failReload = false;
  await page.route("**/api/v1/assignments/401", route => {
    expect(route.request().method()).toBe("DELETE");
    expect(batch.saved.delete("previous")).toBe(true);
    failReload = true;
    return route.fulfill({ status: 204 });
  });
  await page.route("**/api/v1/attempts", route => {
    if (!failReload) return route.fallback();
    failReload = false;
    return route.fulfill({ status: 503, json: { detail: "Tạm thời chưa tải được bài làm." } });
  });
  await confirm.getByRole("button", { name: "Quay lại" }).click();
  await page.getByRole("tab", { name: /Bài đã giao/ }).click();
  const previous = page.getByRole("tabpanel").getByRole("article").filter({ hasText: "Bài giao trước" });
  await previous.getByRole("button", { name: "Thu hồi", exact: true }).click();
  await page.getByRole("dialog", { name: "Thu hồi bài đã giao" }).getByRole("button", { name: "Thu hồi", exact: true }).click();
  const reloadError = page.getByRole("alert").filter({ hasText: "Chưa thể tải dữ liệu" });
  await expect(reloadError).toContainText("Tạm thời chưa tải được bài làm.");
  await expect(page.getByRole("tablist", { name: "Chức năng giảng viên" })).toBeHidden();
  await reloadError.getByRole("button", { name: "Thử lại" }).click();
  await expect(page.getByRole("tabpanel").getByRole("heading", { name: "Danh sách bài đã giao" })).toBeVisible();
  await aiTab.click();
  await expect(chat.getByRole("log")).toContainText(REPLACE_ADVANCED);
  await expect(panel.getByRole("button", { name: "Sửa mục tiêu" })).toBeDisabled();
  await panel.getByRole("button", { name: "Xem lại yêu cầu giao bài" }).click();
  await expect(confirm.getByLabel("Hạn hoàn thành", { exact: true })).toBeDisabled();
  await confirm.getByRole("button", { name: "Thử giao lại" }).click();
  await expect(confirm.getByRole("alert")).toContainText("chưa trả đủ thông tin");
  await confirm.getByRole("button", { name: "Thử giao lại" }).click();
  await expect(panel.getByText("Đã giao 6 bài cho 4 học sinh.")).toBeVisible();
  expect(batch.publishCalls).toHaveLength(3);
  expect(batch.saved.size).toBe(1);
  expect(batch.publishCalls[0].rows.map(row => row.row_id)).toEqual(["101:1", "102:1", "105:1", "106:1", "106:2", "106:3"]);
  expect(batch.publishCalls[0].rows[1].equation_text).toBe("4*x+102=20");
  expect(batch.publishCalls[0].due_at).toMatch(/Z$/);
  await page.getByRole("tab", { name: /Bài đã giao/ }).click();
  await expect(page.getByRole("tabpanel").getByRole("button", { name: "Thu hồi", exact: true })).toHaveCount(6);

  batch.switchToStudent();
  const studentAssignments = page.waitForResponse(response =>
    new URL(response.url()).pathname.endsWith("/api/v1/assignments") && response.request().method() === "GET");
  await page.goto("/exercises");
  const studentResponse = await studentAssignments;
  expect(studentResponse.ok()).toBe(true);
  const assignments = await studentResponse.json();
  expect(assignments).toHaveLength(3);
  expect(assignments.every((item: { student_id: string }) => item.student_id === "106")).toBe(true);
  expect(JSON.stringify(assignments)).not.toMatch(/"(?:rationale|evidence|segment)"\s*:|independent_completion|"advanced"/);
  expect(JSON.stringify(assignments)).not.toContain(DRAFT_RATIONALE);
  await expect(page.locator(".catalog-assigned-card")).toHaveCount(3);
  await expect(page.locator(".catalog-assigned-card").first()).toContainText("Nộp trước buổi học sau");
  await expect(page.getByText(DRAFT_RATIONALE, { exact: true })).toHaveCount(0);
  await expect(page.getByText(/Bằng chứng|Hoàn thành độc lập|\bGiỏi\b/)).toHaveCount(0);
});

async function openAiPublish(page: Page, { parallelDuplicates = false } = {}) {
  const api = await installTeacherRoutes(page);
  const batch = await installTeacherAiRoutes(page, { csrf: api.state.user.csrf_token, parallelDuplicates });
  batch.releaseFirstBatch();
  await page.goto("/teacher");
  await page.getByRole("tab", { name: "Giao bài AI" }).click();
  const panel = page.getByRole("tabpanel", { name: "Giao bài AI" });
  for (let i = 1; i <= 7; i++) {
    await panel.getByRole("checkbox", { name: `hoc-sinh-${i}@example.com`, exact: true }).check();
  }
  await panel.getByRole("textbox", { name: "Ý định", exact: true }).fill("Ôn phép biến đổi hai vế");
  await panel.getByRole("combobox", { name: "Kỹ năng", exact: true }).selectOption("linear-equation-balance");
  await panel.getByRole("combobox", { name: "Dạng toán", exact: true }).selectOption("equation");
  await panel.getByRole("combobox", { name: "Độ khó mục tiêu", exact: true }).selectOption("2");
  await panel.getByRole("button", { name: "Lập kế hoạch" }).click();
  await panel.getByRole("button", { name: "Sinh 6 bài" }).click();
  await expect(panel.getByText(/6\/6 ô đã xử lý/)).toBeVisible();
  const publish = panel.getByRole("button", { name: "Xem lại và giao bài" });
  await publish.click();
  const confirm = page.getByRole("dialog", { name: "Xác nhận giao bài AI" });
  const due = confirm.getByLabel("Hạn hoàn thành", { exact: true });
  await due.fill("2030-01-15T10:00");
  return { panel, publish, confirm, due };
}

test("teacher can recover from a publish conflict and explicitly abandon an uncertain publish key", async ({ page }) => {
  const { panel, publish, confirm, due } = await openAiPublish(page);
  const requests: { batch_key: string; note: string | null }[] = [];
  await page.route("**/api/v1/assignments/batch", route => {
    requests.push(route.request().postDataJSON());
    const conflict = requests.length === 1 || requests.length === 4;
    return route.fulfill({ status: conflict ? 409 : 503, json: {
      detail: conflict ? "Mã lô đã được dùng cho nội dung giao bài khác." : "STACK tạm thời không phản hồi.",
    } });
  });
  const submit = confirm.getByRole("button", { name: "Xác nhận giao bài", exact: true });
  const back = confirm.getByRole("button", { name: "Quay lại" });
  await submit.click();
  await expect(confirm.getByRole("alert")).toHaveText("Mã lô đã được dùng cho nội dung giao bài khác.");
  await expect(due).toBeEnabled();
  await back.click();
  await expect(panel.getByRole("button", { name: "Sửa mục tiêu" })).toBeEnabled();

  await publish.click();
  await submit.click();
  await expect(confirm.getByRole("alert")).toContainText("cùng mã giao bài");
  expect(requests[1].batch_key).not.toBe(requests[0].batch_key);
  const retry = confirm.getByRole("button", { name: "Thử giao lại" });
  await retry.click();
  await expect.poll(() => requests.length).toBe(3);
  await expect(retry).toBeEnabled();
  expect(requests[2]).toEqual(requests[1]);

  const cancel = confirm.getByRole("button", { name: "Hủy mã giao bài để chỉnh sửa" });
  const warning = confirm.getByText("Lần giao trước có thể đã thành công. Hãy kiểm tra tab Bài đã giao trước khi giao lại.");
  await cancel.click();
  await expect(warning).toBeVisible();
  await expect(due).toBeDisabled();
  await confirm.getByRole("button", { name: "Giữ mã giao bài" }).click();
  await expect(warning).toBeHidden();
  await cancel.click();
  await confirm.getByRole("button", { name: "Xác nhận hủy mã giao bài" }).click();
  await expect(confirm).toBeHidden();
  await expect(panel.getByRole("button", { name: "Sửa mục tiêu" })).toBeEnabled();
  await expect(panel.getByRole("button", { name: "Sửa ô", exact: true }).first()).toBeEnabled();
  await publish.click();
  await confirm.getByLabel("Ghi chú chung cho học sinh").fill("Ghi chú sau khi hủy mã");
  await submit.click();
  await expect(confirm.getByRole("alert")).toContainText("Mã lô đã được dùng");
  expect(requests[3].batch_key).not.toBe(requests[1].batch_key);
  expect(requests[3].note).toBe("Ghi chú sau khi hủy mã");
});

test("teacher can correct the row rejected as a near duplicate at publish time", async ({ page }) => {
  const { panel, publish, confirm } = await openAiPublish(page, { parallelDuplicates: true });
  const message = "Ô 106:1 trùng hoặc gần trùng ô khác trong lô.";
  await page.route("**/api/v1/assignments/batch", route => {
    const { rows } = route.request().postDataJSON();
    expect(rows[0]).toMatchObject({ row_id: "101:1", equation_text: "x + 17 = 52" });
    expect(rows.at(-1)).toMatchObject({ row_id: "106:1", equation_text: "y + 17 = 52" });
    return route.fulfill({ status: 422, json: { detail: message } });
  });
  await expect(confirm.getByText("Giao 6 ô cho 6 học sinh")).toBeVisible();
  await confirm.getByRole("button", { name: "Xác nhận giao bài", exact: true }).click();
  await expect(confirm.getByRole("alert")).toHaveText(message);
  await confirm.getByRole("button", { name: "Quay lại" }).click();

  const row = panel.getByRole("article", { name: "Học sinh 6 · Bài 1", exact: true });
  await expect(row.getByRole("alert")).toHaveText(message);
  await expect(row.getByRole("checkbox", { name: /Chọn giao/ })).toHaveCount(0);
  await expect(panel.getByText("6/6 ô đã xử lý · 5 sẵn sàng · 1 lỗi")).toBeVisible();
  await publish.click();
  await expect(confirm.getByText("Giao 5 ô cho 5 học sinh")).toBeVisible();
  await confirm.getByRole("button", { name: "Quay lại" }).click();

  await row.getByRole("button", { name: "Sửa ô" }).click();
  const edit = page.getByRole("dialog", { name: "Sửa ô bài tập" });
  const expression = edit.getByLabel("Biểu thức (cú pháp Maxima)");
  await expect(expression).toHaveValue("y + 17 = 52");
  await expression.fill("4*x+102=20");
  await edit.getByRole("button", { name: "Lưu ô" }).click();
  await expect(row.getByRole("checkbox", { name: /Chọn giao/ })).toBeChecked();
  await expect(row.getByRole("alert")).toHaveCount(0);
});
