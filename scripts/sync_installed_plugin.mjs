#!/usr/bin/env node
/**
 * Sync built Antigravity plugin files from this repository into the local
 * installed plugin directory (~/.gemini/config/plugins/antigravity-gemini-usage).
 */
import { copyFileSync, existsSync, mkdirSync, realpathSync, renameSync, unlinkSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const DEFAULT_TARGET = path.join(os.homedir(), ".gemini", "config", "plugins", "antigravity-gemini-usage");
const targetDir = process.argv[2] ? path.resolve(process.argv[2]) : DEFAULT_TARGET;

function resolveReal(p) {
  try {
    return realpathSync(p);
  } catch {
    return path.resolve(p);
  }
}

const resolvedRoot = path.resolve(ROOT);
const realRoot = resolveReal(ROOT);
const resolvedTarget = path.resolve(targetDir);
const realTarget = resolveReal(targetDir);
const isDefaultTarget =
  resolvedTarget === path.resolve(DEFAULT_TARGET) ||
  realTarget === resolveReal(DEFAULT_TARGET);

if (resolvedTarget === resolvedRoot || realTarget === realRoot) {
  throw new Error(`Refusing to sync repository onto itself: ${targetDir}`);
}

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
];

// Validate all required source files up front so we never leave a half-synced installation.
const missingSources = FILES_TO_SYNC.filter((rel) => !existsSync(path.join(ROOT, rel)));
if (missingSources.length > 0) {
  throw new Error(`Missing required source files for plugin sync: ${missingSources.join(", ")}`);
}

if (!existsSync(targetDir)) {
  mkdirSync(targetDir, { recursive: true });
}

function atomicCopyFile(src, dst) {
  const dir = path.dirname(dst);
  mkdirSync(dir, { recursive: true });
  const tmp = path.join(dir, `.sync-${process.pid}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}.tmp`);
  try {
    copyFileSync(src, tmp);
    renameSync(tmp, dst);
  } catch (err) {
    try { unlinkSync(tmp); } catch {}
    throw err;
  }
}

for (const rel of FILES_TO_SYNC) {
  const src = path.join(ROOT, rel);
  const dst = path.join(targetDir, rel);
  atomicCopyFile(src, dst);
}

console.log(`Synced ${FILES_TO_SYNC.length} plugin files to ${targetDir}`);

// Best-effort hot reload of Antigravity MCP server ONLY when syncing to the live installed plugin dir
const csrfToken = process.env.ANTIGRAVITY_CSRF_TOKEN;
if (csrfToken && isDefaultTarget) {
  const envAddr = typeof process.env.ANTIGRAVITY_LS_ADDRESS === "string"
    ? process.env.ANTIGRAVITY_LS_ADDRESS.trim()
    : "";
  const lsAddrRaw = (envAddr || "localhost:5387").replace(/\/+$/, "");
  const lsBase = /^https?:\/\//i.test(lsAddrRaw) ? lsAddrRaw : `http://${lsAddrRaw}`;
  let reloadUrl = null;
  try {
    const parsed = new URL(`${lsBase}/exa.language_server_pb.LanguageServerService/RefreshMcpServers`);
    const host = parsed.hostname.toLowerCase();
    const isLoopback = host === "localhost" || host === "127.0.0.1" || host === "::1" || host === "[::1]";
    if ((parsed.protocol === "http:" || parsed.protocol === "https:") && isLoopback) {
      reloadUrl = parsed.href;
    } else {
      console.warn(`MCP hot-reload skipped (non-loopback address: ${lsAddrRaw})`);
    }
  } catch {
    console.warn(`MCP hot-reload skipped (invalid address: ${lsAddrRaw})`);
  }
  if (reloadUrl) {
    try {
      const resp = await fetch(reloadUrl, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "x-codeium-csrf-token": csrfToken,
        },
        body: JSON.stringify({ serverName: "antigravity-gemini-usage_gemini-usage" }),
        signal: AbortSignal.timeout(5000),
      });
      if (resp.ok) {
        console.log(`Hot-reloaded Antigravity MCP server via ${lsAddrRaw} (HTTP ${resp.status})`);
      } else {
        console.warn(`MCP hot-reload returned HTTP ${resp.status}`);
      }
    } catch (err) {
      console.warn(`MCP hot-reload skipped (${err?.message || err})`);
    }
  }
}
