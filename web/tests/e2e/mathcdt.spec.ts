import { test, expect, type Locator, type Page } from "@playwright/test";
import type { MathfieldElement } from "mathlive";
import { installApi, type ApiExchange } from "../fixtures/api";

type ApiFixture = Awaited<ReturnType<typeof installApi>>;

function stepPosts(api: ApiFixture) {
  return api.requests.filter(request => request.method === "POST" && request.path === "/attempts/11/steps");
}
function tutorPosts(api: ApiFixture) {
  return api.requests.filter(request => request.method === "POST" && request.path === "/practice/attempts/11/tutoring/exchanges");
}
function body(request: ApiFixture["requests"][number]) { return request.postData as Record<string, unknown>; }

async function openWorkspace(page: Page) {
  await page.goto("/practice/11");
  await expect(page.locator("math-field#practice-next-step")).toBeVisible();
  await expect(page.locator(".practice-step")).toHaveCount(1);
  await expect(page.locator(".practice-save-state")).toContainText("Đã lưu trên máy chủ");
}
async function enterStep(page: Page, equation: string) {
  const input = page.locator("#practice-next-step");
  await expect(input).toBeEnabled();
  await typeEquation(input, equation);
  await input.press("Enter");
  await expect(input).toHaveJSProperty("value", "");
  await expect(page.locator(".practice-save-state")).toContainText("Đã lưu trên máy chủ");
}
async function typeEquation(field: Locator, equation: string) {
  await field.press("ControlOrMeta+a");
  await field.pressSequentially(equation);
}
async function ask(page: Page, question: string) {
  const input = page.getByRole("textbox", { name: "Câu hỏi cho trợ giảng", exact: true });
  await expect(input).toBeEnabled();
  await input.fill(question);
  await input.press("Enter");
  await expect(input).toBeEmpty();
}

test("catalog explains an adaptive recommendation and lets the learner browse the bank", async ({ page }) => {
  await installApi(page);
  await page.route("**/api/v1/recommendations", route => route.fulfill({
    json: {
      exercise: { id: "1", exercise_key: "linear-distribute", equation_text: "2*(x+3)=10" },
      reason_code: "recognized_error",
      explanation: "Bước biến đổi trong bài gần nhất có lỗi «Sai dấu khi chuyển hạng tử».",
    },
  }));
  await page.goto("/exercises");
  const recommendation = page.locator(".catalog-recommendation");
  await expect(recommendation).toContainText("Sai dấu khi chuyển hạng tử");
  await expect(recommendation.getByRole("button", { name: "Bắt đầu bài này" })).toBeVisible();
  await expect(page.locator("#exercise-list")).toBeVisible();
});

test("support is optional, accepts a level without submitting, and ignores an old version", async ({ page }) => {
  const api = await installApi(page);
  let suggestionVersion = api.state.attempts["11"].state_version;
  await page.route("**/api/v1/practice/attempts/11/tutoring/exchanges", route =>
    route.request().method() === "GET" ? route.fulfill({
      json: {
        attempt_id: "11", has_published_tutoring: false, completed_without_tutoring: false, exchanges: [],
        support_suggestion: {
          help_level: "concept", label: "Bạn có thể xem lại khái niệm.",
          attempt_state_version: suggestionVersion,
        },
      },
    }) : route.fallback()
  );
  await openWorkspace(page);
  const level = page.locator("#practice-help-level");
  const accept = page.getByRole("button", { name: "Chọn mức này" });
  await expect(level).toHaveValue("hint");
  await accept.press("Enter");
  await expect(level).toHaveValue("concept");
  await expect(accept).toHaveCount(0);
  expect(tutorPosts(api)).toHaveLength(0);

  await page.reload();
  const dismiss = page.getByRole("button", { name: "Bỏ qua đề xuất" });
  await dismiss.press("Enter");
  await expect(level).toHaveValue("hint");
  await expect(accept).toHaveCount(0);

  suggestionVersion = "999";
  const history = page.waitForResponse(response => response.url().endsWith("/tutoring/exchanges"));
  await page.reload();
  await history;
  await expect(page.locator("#practice-next-step")).toBeVisible();
  await expect(accept).toHaveCount(0);
});

test("workspace saves MathLive input through the API and restores the committed current path", async ({ page }) => {
  const api = await installApi(page);
  await openWorkspace(page);
  await enterStep(page, "2X=4");
  await enterStep(page, "X=2");
  await expect(page.getByRole("heading", { name: "Bạn đã hoàn thành bài này!" })).toBeVisible();
  await expect(page.locator(".practice-step .practice-equation math semantics > :first-child")).toHaveText(["2x+6=10", "2x=4", "x=2"]);
  const submitted = stepPosts(api);
  expect(submitted.map(request => body(request).equation_text)).toEqual(["2*x=4", "x=2"]);
  expect(submitted[0].headers["x-csrf-token"]).toBeTruthy();
  expect(body(submitted[0]).client_submission_key).not.toBe(body(submitted[1]).client_submission_key);
  expect(await page.locator(".practice-step").evaluateAll(rows => rows.map(row => row.getAttribute("data-step-id")))).toEqual(api.state.attempts["11"].current_path.step_ids);
  expect(await page.locator(".practice-step").evaluateAll(rows => rows.map(row => row.getAttribute("data-check-id")))).toEqual(api.state.attempts["11"].current_path.check_ids);
  await page.reload();
  await expect(page.getByRole("heading", { name: "Bạn đã hoàn thành bài này!" })).toBeVisible();
  await expect(page.locator(".practice-step .practice-equation math semantics > :first-child")).toHaveText(["2x+6=10", "2x=4", "x=2"]);
});

test("workspace validates a MathLive fraction and submits its grouping through practice", async ({ page }) => {
  const api = await installApi(page);
  await openWorkspace(page);
  const input = page.locator("math-field#practice-next-step");
  await typeEquation(input, "x+1");
  await input.press("ControlOrMeta+a");
  await input.locator('[part="virtual-keyboard-toggle"]').click();
  const keyboard = page.locator(".ML__keyboard.is-visible");
  await expect(keyboard).toBeVisible();
  const fractionKey = JSON.stringify(String.raw`\frac{#@}{#?}`);
  await keyboard.locator(`.MLK__layer.is-visible [data-keycap-value=${fractionKey}]`).click();
  await input.press("Enter");
  await expect(page.locator(".practice-composer").getByRole("alert")).toContainText("Hãy điền đầy đủ");
  expect(stepPosts(api)).toHaveLength(0);
  await page.keyboard.type("2");
  await page.keyboard.press("ArrowRight");
  await page.keyboard.type("=3");
  await page.getByRole("button", { name: "Gửi bước", exact: true }).click();
  await expect(input).toHaveJSProperty("value", "");
  expect(body(stepPosts(api)[0]).equation_text).toBe("(x+1)/(2)=3");
});

test("workspace removes only the last step, keeps the MathLive draft, and excludes removed revisions from history", async ({ page }) => {
  const api = await installApi(page);
  await openWorkspace(page);
  await enterStep(page, "2X=4");
  const draft = page.locator("#practice-next-step");
  await typeEquation(draft, "2X=4");
  await expect(page.getByRole("button", { name: "Xóa bước 1", exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Xóa bước 2", exact: true }).click();
  await expect(page.locator(".practice-step .practice-equation math semantics > :first-child")).toHaveText(["2x+6=10"]);
  await expect(page.locator(".practice-save-state")).toContainText("Đã lưu trên máy chủ");
  const removals = api.requests.filter(request => request.method === "POST" && request.path === "/attempts/11/steps/remove-last");
  expect(removals).toHaveLength(1);
  expect(removals[0].headers["x-csrf-token"]).toBeTruthy();
  expect(body(removals[0]).expected_state_version).toBe("2");
  expect(api.state.attempts["11"].steps.filter(step => step.removed)).toHaveLength(1);
  await expect(page.getByRole("button", { name: "Xóa bước 1", exact: true })).toBeVisible();
  await expect(draft).toHaveJSProperty("value", "2X=4");
  await draft.press("Enter");
  await expect(draft).toHaveJSProperty("value", "");
  await expect(page.locator(".practice-step").last()).toContainText("Phiên bản 3");
  await page.getByRole("button", { name: "Lịch sử bước 2", exact: true }).click();
  await expect(page.locator(".practice-history-revision")).toHaveCount(2);
});

test("workspace preserves a failed draft and retries the identical submission key", async ({ page }) => {
  const api = await installApi(page);
  await openWorkspace(page);
  api.failNext("POST", "/attempts/11/steps", 503, { detail: "Practice storage is temporarily unavailable" }, { delayMs: 250 });
  const input = page.locator("#practice-next-step");
  await typeEquation(input, "2X=4");
  await input.press("Enter");
  await expect(page.locator(".practice-save-state")).toContainText("Đang gửi và kiểm tra");
  await expect(page.locator(".practice-error")).toContainText("tạm thời");
  await expect(input).toHaveJSProperty("value", "2X=4");
  await expect(page.locator(".practice-step")).toHaveCount(1);
  await expect(page.locator(".practice-save-state")).not.toContainText("Đã lưu");
  await input.press("Enter");
  await expect(input).toHaveJSProperty("value", "");
  await expect(page.locator(".practice-step")).toHaveCount(2);
  const submitted = stepPosts(api);
  expect(submitted).toHaveLength(2);
  expect(body(submitted[0]).client_submission_key).toBe(body(submitted[1]).client_submission_key);
  expect(body(submitted[0]).expected_state_version).toBe(body(submitted[1]).expected_state_version);
});

test("workspace conflict reload keeps the draft and sends against the new server version", async ({ page }) => {
  const api = await installApi(page);
  await openWorkspace(page);
  const initialVersion = api.state.attempts["11"].state_version;
  api.state.attempts["11"].state_version = "9";
  api.failNext("POST", "/attempts/11/steps", 409, { detail: { code: "state_conflict", message: "Bài làm đã thay đổi trên máy chủ." } });
  const input = page.locator("#practice-next-step");
  await typeEquation(input, "2X=4");
  await input.press("Enter");
  await expect(page.locator(".practice-conflict")).toContainText("Bản nháp của bạn vẫn được giữ");
  await expect(input).toHaveJSProperty("value", "2X=4");
  await expect(page.getByRole("button", { name: "Gửi bước", exact: true })).toBeDisabled();
  await page.getByRole("button", { name: "Tải bản mới nhất", exact: true }).click();
  await expect(page.locator(".practice-conflict")).toBeHidden();
  await expect(input).toHaveJSProperty("value", "2X=4");
  await input.press("Enter");
  await expect(input).toHaveJSProperty("value", "");
  const submitted = stepPosts(api);
  expect(submitted).toHaveLength(2);
  expect(body(submitted[0]).expected_state_version).toBe(initialVersion);
  expect(body(submitted[1]).expected_state_version).toBe("9");
  expect(body(submitted[1]).client_submission_key).not.toBe(body(submitted[0]).client_submission_key);
});

test("workspace revision keeps prior feedback and updates exact current path checks", async ({ page }) => {
  const api = await installApi(page);
  await openWorkspace(page);
  await enterStep(page, "2X=4");
  await enterStep(page, "X=2");
  await expect(page.getByRole("heading", { name: "Bạn đã hoàn thành bài này!" })).toBeVisible();
  const previousIds = [...api.state.attempts["11"].current_path.step_ids];
  const previousFeedback = await page.locator(".practice-step-feedback").first().textContent();
  await page.getByRole("button", { name: "Sửa bước 1", exact: true }).click();
  const editor = page.locator("#practice-edit-1");
  await expect(editor).toHaveJSProperty("value", "2x+6=10");
  await typeEquation(editor, "2X+3=10");
  await expect(page.locator(".practice-step-feedback").first()).toHaveText(previousFeedback ?? "");
  await expect(page.locator(".practice-step .practice-equation math semantics > :first-child").first()).toHaveText("2x+6=10");
  await expect(page.locator(".practice-draft-note")).toContainText("phiên bản đã gửi");
  await editor.press("Enter");
  await expect(editor).toBeHidden();
  await expect(page.locator(".practice-step").first()).toHaveAttribute("data-status", "invalid");
  await expect(page.getByRole("heading", { name: "Bạn đã hoàn thành bài này!" })).toBeHidden();
  const current = api.state.attempts["11"].current_path;
  expect(current.step_ids[0]).not.toBe(previousIds[0]);
  expect(current.step_ids.slice(1)).toEqual(previousIds.slice(1));
  expect(await page.locator(".practice-step").evaluateAll(rows => rows.map(row => row.getAttribute("data-check-id")))).toEqual(current.check_ids);
  const currentCheck = api.state.attempts["11"].checks.find(check => check.id === current.check_ids[0]);
  await expect(page.locator(".practice-step-feedback").first()).toHaveText(currentCheck?.feedback ?? "");
  const historyButton = page.getByRole("button", { name: "Lịch sử bước 1", exact: true });
  await historyButton.click();
  const dialog = page.getByRole("dialog", { name: "Lịch sử bước 1", exact: true });
  await expect(dialog.locator(".practice-history-revision")).toHaveCount(2);
  await expect(dialog.locator(".practice-history-revision .practice-equation math semantics > :first-child")).toHaveText(["2x+6=10", "2x+3=10"]);
  expect(await dialog.locator(".practice-history-check").count()).toBeGreaterThanOrEqual(2);
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(historyButton).toBeFocused();
});

test("workspace opens legacy multiline division and submits the current edit immediately", async ({ page }) => {
  const api = await installApi(page);
  api.state.attempts["11"].steps[0].equation_text = "x/(2)\n/(3)=2";
  await openWorkspace(page);
  await page.getByRole("button", { name: "Sửa bước 1", exact: true }).click();
  const editor = page.locator("#practice-edit-1");
  await expect.poll(() => editor.evaluate(element => (element as MathfieldElement).getValue("ascii-math"))).toContain("=2");
  await editor.evaluate(element => {
    const field = element as MathfieldElement;
    field.setValue("x/(2)/(3)=4", { format: "ascii-math", silenceNotifications: true });
    field.executeCommand("commit");
  });
  await expect(editor).toBeHidden();
  expect(body(stepPosts(api)[0]).equation_text).toBe("x/(2)/(3)=4");
});

test("workspace distinguishes checker failure and unsupported input without fabricating feedback", async ({ page }) => {
  const api = await installApi(page);
  await openWorkspace(page);
  api.state.nextCheckOutcome = "check_failed";
  await enterStep(page, "2X=4");
  const failed = page.locator('.practice-step[data-status="check_failed"]');
  await expect(failed).toHaveCount(1);
  await expect(failed).toContainText("Chưa kiểm tra được");
  const checkId = api.state.attempts["11"].current_path.check_ids[1];
  const rawFeedback = api.state.attempts["11"].checks.find(check => check.id === checkId)?.feedback;
  await expect(failed.locator(".practice-step-feedback")).toHaveText(rawFeedback ?? "");
  await page.getByRole("button", { name: "Thử kiểm tra lại", exact: true }).click();
  await expect(failed).toHaveCount(0);
  await expect(page.locator(".practice-step")).toHaveCount(2);
  await enterStep(page, "X^2=4");
  const unsupported = page.locator('.practice-step[data-status="unsupported"]');
  await expect(unsupported).toHaveCount(1);
  await expect(unsupported).toContainText("Chưa hỗ trợ");
  await expect(unsupported.getByRole("button", { name: "Sửa bước 3", exact: true })).toBeEnabled();
  await expect(page.getByRole("heading", { name: "Bạn đã hoàn thành bài này!" })).toBeHidden();
});

test("workspace tutoring sends explicit permissions presentation reasoning and published followups", async ({ page }) => {
  const api = await installApi(page);
  await openWorkspace(page);
  await page.getByRole("button", { name: "Chọn bước 1: 2x+6=10", exact: true }).click();
  const level = page.getByRole("combobox", { name: /Mức trợ giúp/ });
  const presentation = page.getByRole("combobox", { name: "Cách giải thích", exact: true });
  for (const help of ["concept", "hint", "worked_step", "full_solution"]) {
    await level.selectOption(help);
    const exampleOption = presentation.locator('option[value="example"]');
    if (help === "worked_step" || help === "full_solution") await expect(exampleOption).toBeDisabled();
    else await expect(exampleOption).toBeEnabled();
    await ask(page, `Giải thích bước đang chọn ở mức ${help}.`);
  }
  const requests = tutorPosts(api);
  expect(requests.map(request => body(request).help_level)).toEqual(["concept", "hint", "worked_step", "full_solution"]);
  for (const request of requests) {
    expect(body(request).selected_step_id).toBe(api.state.attempts["11"].current_path.step_ids[0]);
    expect(body(request).parent_exchange_id).toBeNull();
  }
  const parentId = api.state.exchanges["11"].at(-1)?.exchange_id;
  await page.getByRole("button", { name: "Hỏi tiếp về phản hồi này", exact: true }).last().click();
  await level.selectOption("hint");
  await presentation.selectOption("example");
  await page.getByText("Thêm suy nghĩ của bạn (không bắt buộc)", { exact: true }).click();
  await page.getByRole("textbox", { name: "Suy nghĩ hoặc cách làm của bạn", exact: true }).fill("Mình muốn hiểu quy tắc bằng một bài khác.");
  await ask(page, "Cho mình một ví dụ tương tự, chưa cho lời giải bài này.");
  const last = body(tutorPosts(api).at(-1)!);
  expect(last.help_level).toBe("hint");
  expect(last.presentation).toBe("example");
  expect(last.reasoning).toBe("Mình muốn hiểu quy tắc bằng một bài khác.");
  expect(last.parent_exchange_id).toBe(parentId);
  await expect(page.locator(".practice-chat-sequence-label").last()).toHaveText("Ví dụ tương tự");
  await page.reload();
  await expect(page.locator(".practice-exchange")).toHaveCount(5);
  await expect(page.locator(".practice-chat")).toContainText("Mình muốn hiểu quy tắc bằng một bài khác.");
});

test("workspace pending tutoring never displays an unpublished response or allows it as a parent", async ({ page }) => {
  const api = await installApi(page);
  api.state.publishPending = false;
  await openWorkspace(page);
  await page.route("**/api/v1/practice/attempts/11/tutoring/exchanges", async route => {
    if (route.request().method() !== "POST") return route.fallback();
    const request = route.request().postDataJSON() as Record<string, string | null>;
    const exchange: ApiExchange = {
      exchange_id: "701", attempt_id: "11", client_request_key: request.client_request_key!,
      selected_step_id: request.selected_step_id, check_id: null, parent_exchange_id: null,
      attempt_state_version: api.state.attempts["11"].state_version,
      question: request.question!, reasoning: null, help_level: "hint", presentation: "standard",
      status: "pending", historical: false, published_assistance: null, failure_code: null,
      created_at: "2026-11-06T00:00:00Z", expires_at: "2099-11-06T00:00:00Z", finished_at: null, published_at: null,
      published_response: { kind: "answer", assistance_type: "hint", message: "KHÔNG HIỂN THỊ PHẢN HỒI CHƯA XUẤT BẢN", worked_sequences: [] },
    };
    api.state.exchanges["11"] = [...(api.state.exchanges["11"] ?? []), exchange];
    await route.fulfill({ status: 202, contentType: "application/json", body: JSON.stringify(exchange) });
  });
  await ask(page, "Mình cần một gợi ý cho bước này.");
  await expect(page.locator(".practice-chat")).toContainText("đang chờ phản hồi");
  await expect(page.locator(".practice-chat")).not.toContainText("KHÔNG HIỂN THỊ");
  await expect(page.locator('#practice-parent-exchange option[value="701"]')).toHaveCount(0);
  const saved = api.state.exchanges["11"].find(exchange => exchange.exchange_id === "701")!;
  saved.status = "published";
  saved.published_assistance = "hint";
  saved.published_response = { kind: "answer", assistance_type: "hint", message: "Phản hồi đã được xuất bản và lưu cùng bài làm.", worked_sequences: [] };
  saved.finished_at = "2026-11-06T00:00:02Z";
  saved.published_at = saved.finished_at;
  await expect(page.locator(".practice-chat")).toContainText("Phản hồi đã được xuất bản", { timeout: 10_000 });
  await expect(page.locator('#practice-parent-exchange option[value="701"]')).toHaveCount(1);
  await page.reload();
  await expect(page.locator(".practice-chat")).toContainText("Phản hồi đã được xuất bản");
});

test("workspace tutor unavailability keeps the question and does not block mathematical practice", async ({ page }) => {
  const api = await installApi(page);
  await openWorkspace(page);
  api.failNext("POST", "/practice/attempts/11/tutoring/exchanges", 503, { detail: { code: "provider_configuration", message: "Trợ giảng hiện chưa sẵn sàng." } });
  const question = page.getByRole("textbox", { name: "Câu hỏi cho trợ giảng", exact: true });
  await question.fill("Giải thích giúp mình bước này.");
  await question.press("Enter");
  await expect(page.locator(".practice-tutor-error")).toContainText("Trợ giảng hiện chưa sẵn sàng");
  await expect(question).toHaveValue("Giải thích giúp mình bước này.");
  await expect(page.locator("#practice-next-step")).toBeEnabled();
  await enterStep(page, "2X=4");
  await expect(page.locator(".practice-step")).toHaveCount(2);
  await expect(question).toHaveValue("Giải thích giúp mình bước này.");
});

test("workspace cannot open an inaccessible attempt", async ({ page }) => {
  await installApi(page);
  await page.goto("/practice/999999");
  await expect(page.getByRole("heading", { name: "Bài làm không khả dụng", exact: true })).toBeVisible();
  await expect(page.locator("#practice-next-step")).toHaveCount(0);
  await expect(page.locator(".practice-chat")).toHaveCount(0);
});

test("workspace supports undo after step removal, restores MathStepInput focus, and offers quick tutor action on invalid step", async ({ page }) => {
  await installApi(page);
  await openWorkspace(page);
  await enterStep(page, "2X=4");
  const draft = page.locator("#practice-next-step");
  // Focus stays on MathLive after submitting a step.
  await expect(draft).toBeFocused();

  await typeEquation(draft, "2X+3=10");
  await page.getByRole("button", { name: "Xóa bước 2", exact: true }).click();
  const undoBanner = page.locator(".practice-undo-banner");
  await expect(undoBanner).toBeVisible();
  await expect(undoBanner).toContainText("Đã xóa bước 2");
  await undoBanner.getByRole("button", { name: "Hoàn tác", exact: true }).click();
  await expect(undoBanner).toBeHidden();
  await expect(page.locator(".practice-step")).toHaveCount(2);
  // Draft remains preserved after undo.
  await expect(draft).toHaveJSProperty("value", "2X+3=10");

  // Submitting an invalid step shows quick tutor button that selects the step and focuses the question box.
  await draft.press("Enter");
  await expect(page.locator(".practice-step").last()).toHaveAttribute("data-status", "invalid");
  const quickTutorBtn = page.getByRole("button", { name: "Hỏi trợ giảng về bước này", exact: true });
  await expect(quickTutorBtn).toBeVisible();
  await quickTutorBtn.click();
  await expect(page.locator(".practice-tutor-context").first()).toContainText("BƯỚC 3");
  await expect(page.locator("#practice-tutor-question")).toBeFocused();
});

test("workspace exposes 2-tab virtual keyboard, renders inline KaTeX in tutor chat without uppercasing x, and hides raw step syntax in history", async ({ page }) => {
  const api = await installApi(page);
  await openWorkspace(page);

  const keyboardMeta = await page.evaluate(() => {
    const vk = window.mathVirtualKeyboard as unknown as { layouts?: readonly { label?: string; rows?: unknown[][] }[] } | undefined;
    const layouts = vk?.layouts ?? [];
    const basicRow4 = layouts[0]?.rows?.[3] ?? [];
    return {
      count: layouts.length,
      labels: layouts.map(l => l.label),
      basicRow4HasDuplicateMinus: basicRow4.filter(k => k === "-").length > 0,
    };
  });
  expect(keyboardMeta.count).toBe(2);
  expect(keyboardMeta.labels).toEqual(["Cơ bản", "Hàm & Ký hiệu"]);
  expect(keyboardMeta.basicRow4HasDuplicateMinus).toBe(false);

  // Input guide mentions 2-tab virtual keyboard.
  await expect(page.locator(".practice-input-instructions summary")).toContainText("Cách nhập phương trình & ký hiệu được hỗ trợ");

  // Step history modal renders KaTeX without leaking "Biểu thức gốc:".
  await page.getByRole("button", { name: "Lịch sử bước 1", exact: true }).click();
  const historyDialog = page.getByRole("dialog", { name: "Lịch sử bước 1" });
  await expect(historyDialog).toBeVisible();
  await expect(historyDialog.locator(".practice-equation .katex")).toBeVisible();
  await expect(historyDialog).not.toContainText("Biểu thức gốc:");
  await page.keyboard.press("Escape");

  // Tutor message renders inline KaTeX for `2*x+6=10` and preserves lowercase `x` in Vietnamese prose.
  await page.route("**/api/v1/practice/attempts/11/tutoring/exchanges", async route => {
    if (route.request().method() !== "POST") return route.fallback();
    const request = route.request().postDataJSON() as Record<string, string | null>;
    const exchange: ApiExchange = {
      exchange_id: "702", attempt_id: "11", client_request_key: request.client_request_key!,
      selected_step_id: request.selected_step_id, check_id: null, parent_exchange_id: null,
      attempt_state_version: api.state.attempts["11"].state_version,
      question: request.question!, reasoning: null, help_level: "hint", presentation: "standard",
      status: "published", historical: false, published_assistance: "hint", failure_code: null,
      created_at: "2026-11-06T00:00:00Z", expires_at: "2099-11-06T00:00:00Z",
      finished_at: "2026-11-06T00:00:01Z", published_at: "2026-11-06T00:00:01Z",
      published_response: {
        kind: "answer",
        assistance_type: "hint",
        message: "Hãy kiểm tra phép biến đổi `2*x+6=10` và biến x ở bước này.",
        worked_sequences: [],
      },
    };
    api.state.exchanges["11"] = [...(api.state.exchanges["11"] ?? []), exchange];
    await route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify(exchange) });
  });
  await ask(page, "Kiểm tra giúp mình biến x trong 2*x+6=10.");
  const tutorBubble = page.locator(".practice-exchange .practice-chat-bubble").last();
  await expect(tutorBubble.locator(".katex")).toBeVisible();
  await expect(tutorBubble).toContainText("và biến x ở bước này.");
});

test("workspace supports HCAI calibrated trust disclaimer, cancelling AI wait, rating AI response, and / shortcut", async ({ page }) => {
  const api = await installApi(page);
  await openWorkspace(page);

  await expect(page.locator(".practice-tutor-disclaimer")).toContainText("mang tính tham khảo");

  // Pressing `/` outside inputs focuses the tutor question box.
  await page.locator(".practice-page-heading h1").click();
  await page.keyboard.press("/");
  await expect(page.locator("#practice-tutor-question")).toBeFocused();

  // Slow AI request can be cancelled without losing the question or showing an error box.
  await page.route("**/api/v1/practice/attempts/11/tutoring/exchanges", async route => {
    if (route.request().method() !== "POST") return route.fallback();
    await new Promise(resolve => setTimeout(resolve, 4000));
    await route.fulfill({ status: 201, json: {} });
  });
  const question = page.locator("#practice-tutor-question");
  await question.fill("Giải thích bước này giúp mình.");
  await page.getByRole("button", { name: "Gửi câu hỏi cho trợ giảng", exact: true }).click();
  const cancelBtn = page.getByRole("button", { name: "Hủy chờ", exact: true });
  await expect(cancelBtn).toBeVisible();
  await cancelBtn.click();
  await expect(page.locator(".practice-tutor-cancelled")).toContainText("Đã hủy chờ phản hồi");
  await expect(page.locator(".practice-tutor-error")).toHaveCount(0);
  await expect(question).toHaveValue("Giải thích bước này giúp mình.");

  // Restore default tutor route, send question, rate "Chưa rõ", and click "Yêu cầu giải thích dễ hiểu hơn".
  await page.unroute("**/api/v1/practice/attempts/11/tutoring/exchanges");
  await page.getByRole("button", { name: "Gửi câu hỏi cho trợ giảng", exact: true }).click();
  const unclearBtn = page.getByRole("button", { name: "Chưa rõ", exact: true }).last();
  await expect(unclearBtn).toBeVisible();
  await unclearBtn.click();
  await expect(unclearBtn).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Yêu cầu giải thích dễ hiểu hơn", exact: true }).click();
  await expect(page.locator("#practice-presentation")).toHaveValue("simpler");
  await expect(question).toBeFocused();
  expect(api.state.exchanges["11"].length).toBeGreaterThanOrEqual(1);
});
