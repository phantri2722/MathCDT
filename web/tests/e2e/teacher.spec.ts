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
  await expect(page.getByRole("tab", { name: /Bài đã giao/ })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("tabpanel")).toHaveAttribute("id", "teacher-panel-list");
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
  const studentAlert = page.locator(".teacher-student-list").getByRole("alert");
  await expect(studentAlert).toBeVisible();
  failAccounts = false;
  await studentAlert.getByRole("button", { name: "Thử lại", exact: true }).click();
  await expect(page.locator("label", { hasText: "verified@example.com" })).toBeVisible();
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
