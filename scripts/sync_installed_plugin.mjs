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

const FILES_TO_SYNC = [
  "plugin.json",
  "mcp_config.json",
  "README.md",
  "LICENSE",
  "assets/logo.svg",
  "assets/usage-app.html",
  "scripts/gemini_usage_mcp.mjs",
  "skills/antigravity-local-usage/SKILL.md",
  "skills/antigravity-local-usage/scripts/gemini_usage.py",
];

if (!existsSync(targetDir)) {
  mkdirSync(targetDir, { recursive: true });
}

for (const rel of FILES_TO_SYNC) {
  const src = path.join(ROOT, rel);
  const dst = path.join(targetDir, rel);
  if (!existsSync(src)) continue;
  mkdirSync(path.dirname(dst), { recursive: true });
  copyFileSync(src, dst);
}

console.log(`Synced ${FILES_TO_SYNC.length} plugin files to ${targetDir}`);
