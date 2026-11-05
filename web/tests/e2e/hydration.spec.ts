import { test, expect, type Page } from "@playwright/test";
import { installApi } from "../fixtures/api";

const hydrationMessage = /hydrat|server.rendered|didn't match|did not match|minified react error #(418|425)/i;

async function simulateExtension(page: Page, target: "html" | "body") {
  await page.addInitScript(elementName => {
    const inject = () => {
      const element = elementName === "html" ? document.documentElement : document.body;
      if (!element) return false;
      element.setAttribute("data-swiftread-extension-automation-bridge-ready", "1");
      return true;
    };
    if (inject()) return;
    const observer = new MutationObserver(() => { if (inject()) observer.disconnect(); });
    observer.observe(document, { childList: true, subtree: true });
  }, target);
}

test.describe("development hydration diagnostics", () => {
  test.skip(process.env.PLAYWRIGHT_DEV !== "1", "Set PLAYWRIGHT_DEV=1 against next dev to verify development warnings.");

  test("a root attribute injected by SwiftRead does not break hydration or interactions", async ({ page }) => {
    await installApi(page);
    const errors: string[] = [];
    page.on("console", message => { if (message.type() === "error" && hydrationMessage.test(message.text())) errors.push(message.text()); });
    page.on("pageerror", error => errors.push(error.message));
    await simulateExtension(page, "html");
    for (const path of ["/practice/11", "/exercises", "/history"]) {
      await page.goto(path);
      await expect(page.locator(".app-main h1")).toBeVisible();
      await expect(page.locator("html")).toHaveAttribute("data-swiftread-extension-automation-bridge-ready", "1");
      await page.getByRole("button", { name: "Hướng dẫn luyện tập", exact: true }).click();
      await expect(page.getByRole("dialog", { name: "Luyện tập cùng MathCDT", exact: true })).toBeVisible();
      await page.keyboard.press("Escape");
      await expect(page.getByRole("dialog", { name: "Luyện tập cùng MathCDT", exact: true })).toBeHidden();
    }
    expect(errors).toEqual([]);
  });

  test("attribute mismatches below the html element still report hydration warnings", async ({ page }) => {
    await installApi(page);
    const warnings: string[] = [];
    page.on("console", message => { if (message.type() === "error" && hydrationMessage.test(message.text())) warnings.push(message.text()); });
    await simulateExtension(page, "body");
    await page.goto("/practice/11");
    await expect(page.locator("#practice-next-step")).toBeVisible();
    await expect.poll(() => warnings.length).toBeGreaterThan(0);
    expect(warnings.some(message => message.includes("data-swiftread-extension-automation-bridge-ready"))).toBe(true);
  });
});
