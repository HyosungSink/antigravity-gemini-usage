#!/usr/bin/env node
/**
 * Sync built Antigravity plugin files from this repository into the local
 * installed plugin directory (~/.gemini/config/plugins/antigravity-gemini-usage).
 */
import { copyFileSync, existsSync, mkdirSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const DEFAULT_TARGET = path.join(os.homedir(), ".gemini", "config", "plugins", "antigravity-gemini-usage");
const targetDir = process.argv[2] ? path.resolve(process.argv[2]) : DEFAULT_TARGET;
const isDefaultTarget = path.resolve(targetDir) === path.resolve(DEFAULT_TARGET);

const FILES_TO_SYNC = [
  "plugin.json",
  "mcp_config.json",
  "README.md",
  "CHANGELOG.md",
  "LICENSE",
  "docs/architecture.md",
  "docs/multi-device-sync.md",
  "assets/logo.svg",
  "assets/usage-app.html",
  "scripts/gemini_usage_mcp.mjs",
  "skills/antigravity-local-usage/SKILL.md",
  "skills/antigravity-local-usage/scripts/gemini_usage.py",
  "tests/test_gemini_usage.py",
];

if (!existsSync(targetDir)) {
  mkdirSync(targetDir, { recursive: true });
}

for (const rel of FILES_TO_SYNC) {
  const src = path.join(ROOT, rel);
  const dst = path.join(targetDir, rel);
  if (!existsSync(src)) {
    throw new Error(`Missing required source file for plugin sync: ${rel}`);
  }
  mkdirSync(path.dirname(dst), { recursive: true });
  copyFileSync(src, dst);
}

console.log(`Synced ${FILES_TO_SYNC.length} plugin files to ${targetDir}`);

// Best-effort hot reload of Antigravity MCP server ONLY when syncing to the live installed plugin dir
const csrfToken = process.env.ANTIGRAVITY_CSRF_TOKEN;
if (csrfToken && isDefaultTarget) {
  const lsAddr = process.env.ANTIGRAVITY_LS_ADDRESS || "localhost:5387";
  const url = `http://${lsAddr}/exa.language_server_pb.LanguageServerService/RefreshMcpServers`;
  try {
    const resp = await fetch(url, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "x-codeium-csrf-token": csrfToken,
      },
      body: JSON.stringify({ serverName: "antigravity-gemini-usage_gemini-usage" }),
      signal: AbortSignal.timeout(5000),
    });
    if (resp.ok) {
      console.log(`Hot-reloaded Antigravity MCP server via ${lsAddr} (HTTP ${resp.status})`);
    } else {
      console.warn(`MCP hot-reload returned HTTP ${resp.status}`);
    }
  } catch (err) {
    console.warn(`MCP hot-reload skipped (${err?.message || err})`);
  }
}
