import { expect, test } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import type { MathfieldElement } from "mathlive";

test.skip(process.env.MATH_SYMBOL_API !== "1", "Requires the dedicated PostgreSQL test database");

test("submits through authenticated practice and keeps drafts on retry and conflict", async ({ page }) => {
  const key = randomUUID();
  const password = randomUUID();
  const fixture = (action: string, input = "") => execFileSync(process.env.PYTHON || "uv", [
    ...(process.env.PYTHON ? [] : ["run", "--locked", "python"]),
    "-m", "web.tests.math-symbol.practice_fixture", action, key,
  ], { cwd: "..", input, encoding: "utf8" });
  const { email, exerciseId } = JSON.parse(fixture("seed", password));

  try {
    await page.goto("/");
    const login = await page.request.post("/api/v1/auth/login", { data: { email, password } });
    expect(login.status()).toBe(200);
    const { csrf_token: csrf } = await login.json();
    const field = page.locator("math-field");
    const submit = page.getByRole("button", { name: "Submit step" });
    const output = page.locator("output");
    const retry = page.getByRole("button", { name: "Retry submission" });
    const useAttempt = (attempt: { id: string; state_version: string }) =>
      page.evaluate(({ attempt, csrf }) => document.dispatchEvent(new CustomEvent("practice-target", {
        detail: { attemptId: attempt.id, position: 1, version: attempt.state_version, csrf },
      })), { attempt, csrf });
    const submissions: string[] = [];
    page.on("request", (request) => {
      if (request.method() === "POST" && request.url().endsWith("/steps")) {
        submissions.push(request.postData()!);
      }
    });

    for (const [latex, outcome] of [
      [String.raw`\frac{x+1}{2}=3`, "valid"],
      ["x=4", "invalid"],
      [String.raw`x=\cancel{5}`, "unsupported"],
    ]) {
      const created = await page.request.post("/api/v1/attempts", {
        headers: { "X-CSRF-Token": csrf },
        data: { exercise_id: exerciseId, client_attempt_key: randomUUID() },
      });
      expect(created.status()).toBe(201);
      const attempt = await created.json();
      await useAttempt(attempt);
      const url = `/api/v1/attempts/${attempt.id}/steps`;
      const before = submissions.length;
      await field.focus();
      await page.keyboard.type("x=9");
      await field.evaluate((element: MathfieldElement, value) => { element.value = value; }, latex);
      expect(submissions).toHaveLength(before);

      // Drop the successful response after the real service has saved the step.
      if (outcome === "valid") {
        await page.route(`**${url}`, async (route) => {
          expect((await route.fetch()).status()).toBe(201);
          await route.abort("failed");
        }, { times: 1 });
        await submit.click();
        await expect(retry).toBeVisible();
        await expect(field).toHaveJSProperty("value", latex);
      }
      const received = page.waitForResponse((response) =>
        response.url().endsWith(url) && response.status() === 201);
      await (outcome === "valid" ? retry : submit).click();
      const state = await (await received).json();
      const check = state.checks.find((check: { id: string }) => check.id === state.current_path.check_ids[0]);
      expect(check.outcome).toBe(outcome);
      expect(state.steps).toHaveLength(1);
      await expect(output).toHaveText(check.feedback);
      await expect(field).toHaveJSProperty("value", latex);

      if (outcome === "valid") {
        expect(submissions.slice(before)).toHaveLength(2);
        expect(submissions[before]).toBe(submissions[before + 1]);
        await useAttempt(attempt);
        const conflict = page.waitForResponse((response) =>
          response.url().endsWith(url) && response.status() === 409);
        const refresh = page.waitForResponse((response) =>
          response.request().method() === "GET" && response.url().endsWith(`/api/v1/attempts/${attempt.id}`));
        await submit.click();
        await conflict;
        expect((await (await refresh).json()).state_version).toBe(state.state_version);
        await expect(output).toHaveText(/Review your draft/);
        await expect(field).toHaveJSProperty("value", latex);
      }
    }
  } finally {
    fixture("cleanup");
  }
});
