import { expect, test } from "@playwright/test";
import { execFileSync } from "node:child_process";
import type { MathfieldElement } from "mathlive";
import { cases } from "./cases";

test("preserves the editor's notation at the checker boundary", async ({ page }, testInfo) => {
  const font = page.waitForResponse((response) => response.url().endsWith(".woff2"));
  await page.goto("/");
  const field = page.locator('math-field[aria-label="Equation"]');
  await expect(field).toBeVisible();
  expect((await font).ok()).toBe(true);
  await field.focus();
  await expect(field).toBeFocused();
  const exports = [];
  for (const [previous, latex, expected] of cases) {
    const values = await field.evaluate((element: MathfieldElement, latex) => {
      element.value = latex;
      return [element.value, element.getValue("ascii-math")];
    }, latex);
    await page.getByRole("button", { name: "Submit step" }).click();
    const text = (await page.locator("output").textContent())!;
    if (expected === "incomplete") {
      expect(text).toContain("Fill in all parts");
      await expect(field).toBeFocused();
      continue;
    }
    exports.push({ previous, expected, latex: values[0], ascii: values[1], submission: text });
  }
  const results = execFileSync(process.env.PYTHON || "uv", [
    ...(process.env.PYTHON ? [] : ["run", "--locked", "python"]),
    "-c", `
import json, sys
from server.src.modules.mathematics.v1_checker import check_step
for case in json.load(sys.stdin):
    print(json.dumps({**case, **{
        kind + "_status": check_step(case["previous"], case[kind]).status
        for kind in ("latex", "ascii", "submission")
    }}))
`], { cwd: "..", input: JSON.stringify(exports), encoding: "utf8" });
  await testInfo.attach("MathLive exports and checker outcomes", {
    body: results,
    contentType: "application/x-ndjson",
  });
  for (const line of results.trim().split("\n")) {
    const row = JSON.parse(line);
    expect(row.submission_status, line).toBe(row.expected);
  }
});

test("physical entry and undo survive parent updates", async ({ page }) => {
  await page.goto("/");
  const field = page.locator("math-field");
  await expect(field).toBeVisible();
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await expect(field).toBeFocused();
  await page.keyboard.type("x=5");
  await page.getByRole("button", { name: "Submit step" }).click();
  await expect(page.locator("output")).toHaveText("x=5");
  await field.focus();
  await page.keyboard.press("ControlOrMeta+z");
  await expect(field).toHaveJSProperty("value", "x=");
});

test("accepts LaTeX command entry from the physical keyboard", async ({ page }) => {
  await page.goto("/");
  const field = page.locator("math-field");
  for (const [latex, ascii] of [
    [String.raw`\frac{x+1}{2}=3`, "(x+1)/(2)=3"],
    [String.raw`x=\sqrt{4}`, "x=sqrt(4)"],
    [String.raw`x=\pi`, "x=pi"],
    ["x^2=4", "x^2=4"],
  ]) {
    await field.focus();
    await page.keyboard.press("ControlOrMeta+a");
    await page.keyboard.press("Backspace");
    await page.keyboard.press("Escape");
    await page.keyboard.type(latex);
    await page.keyboard.press("Enter");
    const exported = await field.evaluate((element: MathfieldElement) => element.getValue("ascii-math"));
    expect(exported).toBe(ascii);
  }
});

test("keeps the draft and returns focus on local validation errors", async ({ page }) => {
  await page.goto("/");
  const field = page.locator("math-field");
  await expect(field).toBeVisible();
  const submit = page.getByRole("button", { name: "Submit step" });
  await submit.click();
  await expect(page.locator("output")).toHaveText(/Enter an equation/);
  await expect(field).toBeFocused();
  const draft = "x=" + "1".repeat(1023);
  await field.evaluate((element: MathfieldElement, draft) => { element.value = draft; }, draft);
  await submit.click();
  await expect(page.locator("output")).toHaveText(/1,024 characters/);
  await expect(field).toHaveJSProperty("value", draft);
  await expect(field).toBeFocused();
});

test.describe("touch keyboard", () => {
  test.use({ hasTouch: true, isMobile: true, viewport: { width: 390, height: 844 } });

  test("uses the built-in keyboard after remounts and mixes it with physical entry", async ({ page }) => {
    await page.goto("/");
    const field = page.locator("math-field");
    for (let cycle = 0; cycle < 2; cycle++) {
      await page.getByRole("button", { name: "Unmount field" }).click();
      await expect(field).toHaveCount(0);
      await page.getByRole("button", { name: "Mount field" }).click();
      await expect(field).toBeVisible();
    }
    const toggle = field.locator('[part="virtual-keyboard-toggle"]');
    await expect(toggle).toBeVisible();
    // MathLive handles pointerdown inside its shadow root.
    await toggle.tap({ force: true });
    const keyboard = page.locator(".ML__keyboard.is-visible");
    await expect(keyboard).toBeVisible();
    const keycap = (value: string) => keyboard.locator(
      `.MLK__layer.is-visible [data-keycap-value=${JSON.stringify(value)}]`,
    );
    await field.evaluate((element: MathfieldElement) => {
      let editCount = 0;
      element.addEventListener("input", () => {
        element.dataset.edits = String(++editCount);
      });
    });
    await keycap("x").tap();
    await expect(field).toHaveJSProperty("value", "x");
    await expect(field).toHaveAttribute("data-edits", "1");

    await page.keyboard.type("+1");
    await page.keyboard.press("ControlOrMeta+a");
    await keycap(String.raw`\frac{#@}{#?}`).tap();
    const draft = await field.evaluate((element: MathfieldElement) => element.value);
    const submit = page.getByRole("button", { name: "Submit step" });
    await submit.click();
    await expect(page.locator("output")).toHaveText(/Fill in all parts/);
    await expect(field).toHaveJSProperty("value", draft);
    await expect(field).toBeFocused();
    await page.keyboard.type("2");
    await page.keyboard.press("ArrowRight");
    await page.keyboard.type("=3");
    await expect(field).toHaveJSProperty("value", String.raw`\frac{x+1}{2}=3`);
    await submit.click();
    await expect(page.locator("output")).toHaveText("(x+1)/(2)=3");

    for (const [typed, key, suffix, ascii] of [
      ["x=", String.raw`\sqrt{#0}`, "4", "x=sqrt(4)"],
      ["x=", String.raw`\pi`, "", "x=pi"],
      ["x", "#@^2}", "=4", "x^2=4"],
    ]) {
      await field.focus();
      await page.keyboard.press("ControlOrMeta+a");
      await page.keyboard.type(typed);
      if (!await keyboard.isVisible()) await toggle.tap({ force: true });
      await keycap(key).tap();
      if (suffix) await page.keyboard.type(suffix);
      const exported = await field.evaluate((element: MathfieldElement) => element.getValue("ascii-math"));
      expect(exported).toBe(ascii);
    }
  });
});
