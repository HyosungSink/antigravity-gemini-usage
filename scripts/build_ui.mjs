#!/usr/bin/env node
/**
 * Build self-contained UI assets for both Antigravity MCP App and Magpie plugin,
 * and synchronize the shared Python reporter script.
 */
import { copyFileSync, mkdirSync, readFileSync, renameSync, unlinkSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const UI_DIR = path.join(ROOT, "ui");
const requireFromUi = createRequire(path.join(UI_DIR, "package.json"));
const esbuild = requireFromUi("esbuild");

function atomicWriteFile(dst, content) {
  const dir = path.dirname(dst);
  mkdirSync(dir, { recursive: true });
  const tmp = path.join(dir, `.build-${process.pid}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}.tmp`);
  try {
    writeFileSync(tmp, content, "utf8");
    renameSync(tmp, dst);
  } catch (err) {
    try { unlinkSync(tmp); } catch {}
    throw err;
  }
}

function atomicCopyFile(src, dst) {
  const dir = path.dirname(dst);
  mkdirSync(dir, { recursive: true });
  const tmp = path.join(dir, `.build-${process.pid}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}.tmp`);
  try {
    copyFileSync(src, tmp);
    renameSync(tmp, dst);
  } catch (err) {
    try { unlinkSync(tmp); } catch {}
    throw err;
  }
}

async function build() {
  const css = readFileSync(path.join(UI_DIR, "dashboard.css"), "utf8");
  const pluginMeta = JSON.parse(readFileSync(path.join(ROOT, "plugin.json"), "utf8"));
  const appVersion = typeof pluginMeta?.version === "string" && pluginMeta.version.trim() ? pluginMeta.version.trim() : "1.1.11";

  // 1. Bundle Antigravity MCP App (with @modelcontextprotocol/ext-apps) into a single self-contained HTML
  const mcpBundle = await esbuild.build({
    entryPoints: [path.join(UI_DIR, "mcp-entry.js")],
    bundle: true,
    minify: true,
    format: "iife",
    target: ["es2020"],
    write: false,
    define: { __APP_VERSION__: JSON.stringify(appVersion) },
    nodePaths: [path.join(UI_DIR, "node_modules")],
  });
  const mcpJs = mcpBundle.outputFiles[0].text
    .replace(/<\/script/gi, "<\\/script")
    .replace(/<!--/g, "<\\!--");
  const mcpCss = css.replace(/<\/style/gi, "<\\/style");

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

  atomicWriteFile(path.join(ROOT, "assets", "usage-app.html"), mcpHtml);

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
  atomicWriteFile(path.join(magpieStatic, "style.css"), css);
  atomicWriteFile(path.join(magpieStatic, "app.js"), magpieBundle.outputFiles[0].text);
  atomicWriteFile(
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
`
  );

  // 3. Synchronize shared logo SVG & Python usage reporter
  const srcLogo = path.join(ROOT, "assets", "logo.svg");
  atomicCopyFile(srcLogo, path.join(ROOT, "magpie", "page", "icon.svg"));
  atomicCopyFile(srcLogo, path.join(magpieStatic, "icon.svg"));

  const srcPy = path.join(ROOT, "skills", "antigravity-local-usage", "scripts", "gemini_usage.py");
  const dstPy = path.join(ROOT, "magpie", "scripts", "gemini_usage.py");
  atomicCopyFile(srcPy, dstPy);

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
