import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "tests/math-symbol",
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: "http://127.0.0.1:4173",
    channel: process.env.MATH_SYMBOL_BROWSER || undefined,
  },
  webServer: [
    {
      command: "node tests/math-symbol/serve.mjs",
      url: "http://127.0.0.1:4173",
    },
    ...(process.env.MATH_SYMBOL_API === "1" ? [{
      command: `${process.env.PYTHON ? `"${process.env.PYTHON}" -m` : "uv run --locked"} uvicorn web.tests.math-symbol.practice_fixture:make_app --factory --host 127.0.0.1 --port 4174`,
      cwd: "..",
      url: "http://127.0.0.1:4174/openapi.json",
    }] : []),
  ],
});
