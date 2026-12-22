#!/usr/bin/env node
/**
 * Build self-contained UI assets for both Antigravity MCP App and Magpie plugin,
 * and synchronize the shared Python reporter script.
 */
import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const UI_DIR = path.join(ROOT, "ui");
const requireFromUi = createRequire(path.join(UI_DIR, "package.json"));
const esbuild = requireFromUi("esbuild");

async function build() {
  const css = readFileSync(path.join(UI_DIR, "dashboard.css"), "utf8");

  // 1. Bundle Antigravity MCP App (with @modelcontextprotocol/ext-apps) into a single self-contained HTML
  const mcpBundle = await esbuild.build({
    entryPoints: [path.join(UI_DIR, "mcp-entry.js")],
    bundle: true,
    minify: true,
    format: "iife",
    target: ["es2020"],
    write: false,
    nodePaths: [path.join(UI_DIR, "node_modules")],
  });
  const mcpJs = mcpBundle.outputFiles[0].text.replace(/<\/script>/gi, "<\\/script>");
  const mcpCss = css.replace(/<\/style>/gi, "<\\/style>");

  const mcpHtml = `<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Antigravity Gemini 用量</title>
<style>${mcpCss}</style>
</head>
<body>
<div id="app"></div>
<script>${mcpJs}</script>
</body>
</html>
`;

  mkdirSync(path.join(ROOT, "assets"), { recursive: true });
  writeFileSync(path.join(ROOT, "assets", "usage-app.html"), mcpHtml, "utf8");

  // 2. Bundle Magpie static assets
  const magpieBundle = await esbuild.build({
    entryPoints: [path.join(UI_DIR, "magpie-entry.js")],
    bundle: true,
    minify: true,
    format: "iife",
    target: ["es2020"],
    write: false,
  });

  const magpieStatic = path.join(ROOT, "magpie", "static");
  mkdirSync(magpieStatic, { recursive: true });
  writeFileSync(path.join(magpieStatic, "style.css"), css, "utf8");
  writeFileSync(path.join(magpieStatic, "app.js"), magpieBundle.outputFiles[0].text, "utf8");
  writeFileSync(
    path.join(magpieStatic, "index.html"),
    `<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Antigravity Gemini 用量</title>
<link rel="icon" href="icon.svg" type="image/svg+xml">
<link rel="stylesheet" href="style.css">
</head>
<body>
<div id="app"></div>
<script src="app.js"></script>
</body>
</html>
`,
    "utf8"
  );

  // 3. Synchronize shared Python usage reporter
  const srcPy = path.join(ROOT, "skills", "antigravity-local-usage", "scripts", "gemini_usage.py");
  const dstPy = path.join(ROOT, "magpie", "scripts", "gemini_usage.py");
  mkdirSync(path.dirname(dstPy), { recursive: true });
  copyFileSync(srcPy, dstPy);

  console.log(
    `Built assets/usage-app.html (${(Buffer.byteLength(mcpHtml) / 1024).toFixed(1)} KB), ` +
    `magpie/static/app.js (${(Buffer.byteLength(magpieBundle.outputFiles[0].text) / 1024).toFixed(1)} KB), ` +
    `and synced magpie/scripts/gemini_usage.py`
  );
}

build().catch((err) => {
  console.error(err);
  process.exit(1);
});
