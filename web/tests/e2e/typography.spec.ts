import { test, expect } from "@playwright/test";
import { installApi } from "../fixtures/api";

test("Vietnamese and Latin glyphs share complete Be Vietnam Pro faces at every UI weight", async ({ page }) => {
  await installApi(page);
  const fontFiles = new Set<string>();
  page.on("response", response => { if (/\.(?:woff2?|ttf)(?:\?|$)/i.test(response.url())) fontFiles.add(response.url()); });
  await page.goto("/practice/11");
  await expect(page.locator("#practice-next-step")).toBeVisible();
  await page.evaluate(async () => {
    const sample = document.createElement("div");
    sample.id = "typography-sample";
    sample.style.padding = "16px";
    for (const weight of [400, 500, 600, 700]) {
      const row = document.createElement("p");
      row.style.fontSize = "16px";
      row.style.fontWeight = String(weight);
      for (const [script, text] of [["latin", "MathCDT: "], ["vietnamese", "Luyện tập toán từng bước, phương trình, gợi ý và kết quả."]]) {
        const span = document.createElement("span");
        span.id = `typography-${weight}-${script}`;
        span.textContent = text;
        row.append(span);
      }
      sample.append(row);
    }
    document.querySelector("main")?.append(sample);
    await document.fonts.ready;
  });
  await page.evaluate(() => document.fonts.ready);
  const session = await page.context().newCDPSession(page);
  await session.send("DOM.enable");
  await session.send("CSS.enable");
  const { root } = await session.send("DOM.getDocument");
  const weightFaces = new Set<string>();
  for (const weight of [400, 500, 600, 700]) {
    const renderedFaces: string[] = [];
    for (const script of ["latin", "vietnamese"]) {
      const selector = `#typography-${weight}-${script}`;
      const { nodeId } = await session.send("DOM.querySelector", { nodeId: root.nodeId, selector });
      const { fonts } = await session.send("CSS.getPlatformFontsForNode", { nodeId });
      expect(fonts, `${script} at weight ${weight} must not fall back to another font`).toHaveLength(1);
      expect(fonts[0].isCustomFont).toBe(true);
      expect(fonts[0].familyName).toMatch(/Be\s*Vietnam\s*Pro/i);
      renderedFaces.push(fonts[0].postScriptName);
    }
    expect(renderedFaces[0], `Latin and Vietnamese must share a face at weight ${weight}`).toBe(renderedFaces[1]);
    weightFaces.add(renderedFaces[0]);
  }
  expect(weightFaces.size, "Each UI weight must use its own complete Be Vietnam Pro face").toBe(4);
  expect(fontFiles.size, "Weights 400, 500, 600 and 700 should load four complete font files").toBe(4);
  for (const fontFile of fontFiles) expect(fontFile, "Be Vietnam Pro weights should load local TTF files").toMatch(/\.ttf(?:\?|$)/i);
  await page.locator("#typography-sample").evaluate(element => element.remove());
  await page.screenshot({ path: "test-results/typography-practice.png", fullPage: true });
});

test("textarea placeholder uses the same typography as entered text", async ({ page }) => {
  await installApi(page);
  await page.goto("/practice/11");
  await expect(page.locator("#practice-next-step")).toBeVisible();
  for (const selector of ["#practice-next-step", "#practice-tutor-question"]) {
    const fonts = await page.locator(selector).evaluate(element => {
      const text = getComputedStyle(element);
      const placeholder = getComputedStyle(element, "::placeholder");
      return { text: { family: text.fontFamily, size: text.fontSize, weight: text.fontWeight }, placeholder: { family: placeholder.fontFamily, size: placeholder.fontSize, weight: placeholder.fontWeight } };
    });
    expect(fonts.placeholder).toEqual(fonts.text);
  }
});
