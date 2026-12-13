import { build } from "esbuild";
import { createReadStream } from "node:fs";
import { createServer } from "node:http";

const { outputFiles: [bundle] } = await build({
  entryPoints: ["tests/math-symbol/fixture.ts"],
  bundle: true,
  format: "esm",
  conditions: ["production"],
  write: false,
});

createServer(async (request, response) => {
  const path = request.url;
  if (process.env.MATH_SYMBOL_API === "1" &&
      /^\/api\/v1\/(auth\/login|attempts(?:\/\d+(?:\/steps)?)?)$/.test(path)) {
    try {
      const headers = {};
      for (const name of ["content-type", "cookie", "x-csrf-token"]) {
        if (request.headers[name]) headers[name] = request.headers[name];
      }
      const chunks = [];
      for await (const chunk of request) chunks.push(chunk);
      const upstream = await fetch(`http://127.0.0.1:4174${path}`, {
        method: request.method,
        headers,
        body: chunks.length ? Buffer.concat(chunks) : undefined,
      });
      const cookies = upstream.headers.getSetCookie();
      if (cookies.length) response.setHeader("Set-Cookie", cookies);
      const contentType = upstream.headers.get("Content-Type");
      if (contentType) response.setHeader("Content-Type", contentType);
      response.writeHead(upstream.status).end(Buffer.from(await upstream.arrayBuffer()));
    } catch {
      response.writeHead(502).end();
    }
  } else if (path === "/fixture.js") {
    response.setHeader("Content-Type", "text/javascript");
    response.end(bundle.contents);
  } else if (/^\/(fonts|sounds)\/[\w.-]+$/.test(path)) {
    if (path.endsWith(".woff2")) response.setHeader("Content-Type", "font/woff2");
    const asset = createReadStream(`node_modules/mathlive${path}`);
    asset.on("error", () => response.writeHead(404).end());
    asset.pipe(response);
  } else if (path === "/") {
    response.setHeader("Content-Type", "text/html; charset=utf-8");
    response.end(`<!doctype html>
      <title>Math symbol input fixture</title>
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <style>math-field { display: block; width: 100%; margin-block: 8px; }</style>
      <button type="button" id="mount">Mount field</button>
      <form><div id="editor"></div><button>Submit step</button></form>
      <button type="button" id="retry" hidden>Retry submission</button>
      <output aria-live="polite"></output>
      <script type="module" src="/fixture.js"></script>`);
  } else {
    response.writeHead(404).end();
  }
}).listen(4173, "127.0.0.1");
