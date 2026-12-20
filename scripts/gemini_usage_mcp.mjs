#!/usr/bin/env node

import { spawn } from "node:child_process";
import { readFileSync, statSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";
import readline from "node:readline";

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const REPORTER = path.join(ROOT, "skills", "antigravity-local-usage", "scripts", "gemini_usage.py");
const APP_HTML_PATH = process.env.GEMINI_USAGE_APP_HTML || path.join(ROOT, "assets", "usage-app.html");
const RESOURCE_URI = "ui://antigravity-gemini-usage/usage.html";
const SERVER_NAME = "antigravity-gemini-usage";
const ALLOWED_PERIODS = new Set(["today", "7d", "30d", "all", "custom"]);
const ALLOWED_SOURCES = new Set(["all", "app", "cli"]);
const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

function cleanDate(value) {
  return typeof value === "string" && DATE_RE.test(value.trim()) ? value.trim() : "";
}

// --- Persistent async Python worker with coalescing & micro-cache ---
let workerProc = null;
let workerSeq = 0;
const pending = new Map();
const inflight = new Map();
const microCache = new Map();
const CACHE_TTL_MS = 1200;

function stopWorker() {
  if (workerProc && !workerProc.killed) {
    try { workerProc.kill(); } catch {}
  }
  workerProc = null;
}

function rejectAllPending(err) {
  for (const [, entry] of pending) {
    clearTimeout(entry.timer);
    entry.reject(err);
  }
  pending.clear();
}

function ensureWorker() {
  if (workerProc && !workerProc.killed && workerProc.exitCode === null) {
    return workerProc;
  }
  const proc = spawn("python3", [REPORTER, "--worker"], {
    cwd: ROOT,
    stdio: ["pipe", "pipe", "pipe"],
  });
  workerProc = proc;

  const rl = readline.createInterface({ input: proc.stdout, crlfDelay: Infinity });
  rl.on("line", (line) => {
    if (!line.trim()) return;
    let msg;
    try { msg = JSON.parse(line); } catch { return; }
    const entry = pending.get(msg.id);
    if (!entry) return;
    pending.delete(msg.id);
    clearTimeout(entry.timer);
    if (msg.ok) entry.resolve(msg.data);
    else entry.reject(new Error(msg.error || "usage worker error"));
  });

  let stderrBuf = "";
  proc.stderr.on("data", (chunk) => {
    stderrBuf = (stderrBuf + String(chunk)).slice(-2048);
  });

  proc.on("error", (err) => {
    if (workerProc === proc) workerProc = null;
    rejectAllPending(err);
  });

  proc.on("exit", (code) => {
    if (workerProc === proc) workerProc = null;
    if (pending.size > 0) {
      rejectAllPending(new Error((stderrBuf || `usage worker exited (${code})`).trim()));
    }
  });

  return proc;
}

function sendWorkerRequest(payload, timeoutMs = 15000) {
  return new Promise((resolve, reject) => {
    let proc;
    try { proc = ensureWorker(); } catch (err) { reject(err); return; }
    const id = ++workerSeq;
    const timer = setTimeout(() => {
      pending.delete(id);
      reject(new Error("usage query timed out"));
    }, timeoutMs);
    pending.set(id, { resolve, reject, timer });
    try {
      proc.stdin.write(`${JSON.stringify({ id, ...payload })}\n`);
    } catch (err) {
      pending.delete(id);
      clearTimeout(timer);
      reject(err);
    }
  });
}

async function queryUsage({ period = "7d", start = "", end = "", source = "all", limit = 250, model = "", q = "", bypassCache = false } = {}) {
  const selectedStart = cleanDate(start);
  const selectedEnd = cleanDate(end);
  const selectedPeriod = selectedStart || selectedEnd ? "custom" : (ALLOWED_PERIODS.has(period) ? period : "7d");
  const selectedSource = ALLOWED_SOURCES.has(source) ? source : "all";
  const selectedLimit = Number.isFinite(Number(limit)) && Number(limit) > 0 ? Math.min(2000, Math.floor(Number(limit))) : 250;
  const selectedModel = typeof model === "string" ? model.trim() : "";
  const selectedQ = typeof q === "string" ? q.trim() : "";
  const key = `${selectedPeriod}:${selectedStart}:${selectedEnd}:${selectedSource}:${selectedLimit}:${selectedModel}:${selectedQ}`;

  if (!bypassCache) {
    const cached = microCache.get(key);
    if (cached && Date.now() - cached.at < CACHE_TTL_MS) {
      return cached.data;
    }
    const existing = inflight.get(key);
    if (existing) return existing;
  }

  const run = (async () => {
    const req = {
      cmd: "query",
      period: selectedPeriod,
      start: selectedStart || undefined,
      end: selectedEnd || undefined,
      source: selectedSource,
      limit: selectedLimit,
      model: selectedModel || undefined,
      q: selectedQ || undefined,
    };
    try {
      const data = await sendWorkerRequest(req);
      microCache.set(key, { at: Date.now(), data });
      return data;
    } catch {
      stopWorker();
      const data = await sendWorkerRequest(req);
      microCache.set(key, { at: Date.now(), data });
      return data;
    } finally {
      inflight.delete(key);
    }
  })();

  inflight.set(key, run);
  return run;
}

// --- Cached self-contained HTML loader (<1ms on resources/read) ---
let cachedHtml = "";
let cachedHtmlMtime = -1;

function loadAppHtml() {
  try {
    const st = statSync(APP_HTML_PATH);
    if (cachedHtml && st.mtimeMs === cachedHtmlMtime) return cachedHtml;
    cachedHtml = readFileSync(APP_HTML_PATH, "utf8");
    cachedHtmlMtime = st.mtimeMs;
    return cachedHtml;
  } catch (err) {
    return `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>Antigravity Gemini 用量</title></head><body style="font-family:system-ui;padding:24px">UI asset missing: ${String(err?.message || err)}</body></html>`;
  }
}

// --- Markdown formatter for model tool text output ---
function compact(value) {
  const number = Number(value) || 0;
  if (number >= 1e9) return `${(number / 1e9).toFixed(1)}B`;
  if (number >= 1e6) return `${(number / 1e6).toFixed(1)}M`;
  if (number >= 1e3) return `${(number / 1e3).toFixed(1)}K`;
  return String(Math.round(number));
}

function money(value) { return `$${Number(value || 0).toFixed(3)}`; }
function percent(value) { return `${(Number(value || 0) * 100).toFixed(2)}%`; }

function reportMarkdown(data) {
  const total = data.totals || {};
  const costSuffix = total.cost_unknown ? "+" : "";
  const speedText = total.avg_speed ? `${Math.round(total.avg_speed)} tok/s` : "—";
  const ttftText = total.avg_ttft_ms ? `${(total.avg_ttft_ms / 1000).toFixed(1)}s` : "—";
  const periodLabel = data.period === "custom" && data.start_date
    ? `${data.start_date} ~ ${data.end_date || data.start_date}`
    : data.period;
  const lines = [
    "## Antigravity Gemini 本地用量",
    "",
    `范围：\`${periodLabel}\` · 更新时间：\`${data.generated_at}\` · 输出速度：\`${speedText}\` · 首字平均：\`${ttftText}\``,
    "",
    "| 请求 | 总 Token | 输入 | 输出 | 缓存命中率 | 估算费用 |",
    "| ---: | ---: | ---: | ---: | ---: | ---: |",
    `| ${total.requests || 0} | ${compact(total.tokens)} | ${compact(total.input)} | ${compact(total.output)} | ${percent(total.cache_hit)} | ${money(total.cost)}${costSuffix} |`,
    "",
    "### 按模型",
    "",
    "| 模型 | 请求 | Token | 缓存命中率 | 估算费用 |",
    "| --- | ---: | ---: | ---: | ---: |",
  ];
  for (const item of data.models || []) {
    lines.push(`| ${item.model} | ${item.requests} | ${compact(item.tokens)} | ${percent(item.cache_hit)} | ${money(item.cost)} |`);
  }
  lines.push("", "> 费用是本地估算，Google 服务端剩余额度没有被查询。");
  if (data.side_question_duplicates) {
    lines.push(`> 已移除 ${data.side_question_duplicates} 条与主会话重合的 Side question 请求。`);
  }
  return lines.join("\n");
}

// --- JSON-RPC MCP Protocol ---
function result(id, value) { return { jsonrpc: "2.0", id, result: value }; }
function error(id, code, message) { return { jsonrpc: "2.0", id, error: { code, message } }; }
function send(message) { process.stdout.write(`${JSON.stringify(message)}\n`); }

const showTool = {
  name: "show_gemini_usage",
  description: "Show read-only local Antigravity Gemini usage in text and an interactive side-panel/full-page view.",
  inputSchema: {
    type: "object",
    properties: {
      period: { type: "string", enum: ["today", "7d", "30d", "all", "custom"], default: "7d" },
      start: { type: "string", description: "Optional inclusive start date (YYYY-MM-DD)" },
      end: { type: "string", description: "Optional inclusive end date (YYYY-MM-DD)" },
      source: { type: "string", enum: ["all", "app", "cli"], default: "all" },
    },
  },
  _meta: {
    ui: { resourceUri: RESOURCE_URI },
    "com.google.antigravity/ui": {
      entrypoints: [
        { type: "aux_pane", title: "Gemini 用量" },
        { type: "global", title: "Gemini 用量" },
      ],
    },
  },
};

const appDataTool = {
  name: "get_gemini_usage_data",
  description: "App-only tool to fetch refreshed local Antigravity Gemini usage data for the interactive UI.",
  inputSchema: {
    type: "object",
    properties: {
      period: { type: "string", enum: ["today", "7d", "30d", "all", "custom"], default: "7d" },
      start: { type: "string", description: "Optional inclusive start date (YYYY-MM-DD)" },
      end: { type: "string", description: "Optional inclusive end date (YYYY-MM-DD)" },
      source: { type: "string", enum: ["all", "app", "cli"], default: "all" },
      model: { type: "string", description: "Optional served model filter for the requests table" },
      q: { type: "string", description: "Optional search query for the requests table" },
      limit: { type: "integer", minimum: 10, maximum: 2000, default: 250 },
    },
  },
  _meta: {
    ui: { visibility: ["app"] },
  },
};

const uiResource = {
  uri: RESOURCE_URI,
  name: "Gemini usage dashboard",
  mimeType: "text/html;profile=mcp-app",
  _meta: { ui: { prefersBorder: false } },
};

async function handle(message) {
  if (!message || typeof message !== "object") return;
  if (message.method === "notifications/initialized") {
    // Warm up Python worker asynchronously in background so first view open is instant
    setImmediate(() => { void queryUsage({ period: "7d", source: "all", limit: 250 }).catch(() => {}); });
    return;
  }
  if (message.method === "initialize") {
    // Also preload HTML into memory right away
    loadAppHtml();
    send(result(message.id, {
      protocolVersion: "2025-06-18",
      capabilities: { tools: {}, resources: {} },
      serverInfo: { name: SERVER_NAME, version: "1.1.0" },
    }));
    return;
  }
  if (message.method === "ping") {
    send(result(message.id, {}));
    return;
  }
  if (message.method === "tools/list") {
    send(result(message.id, { tools: [showTool, appDataTool] }));
    return;
  }
  if (message.method === "resources/list") {
    send(result(message.id, { resources: [uiResource] }));
    return;
  }
  if (message.method === "resources/read") {
    const uri = message.params?.uri || RESOURCE_URI;
    if (!String(uri).startsWith(RESOURCE_URI)) {
      send(error(message.id, -32602, `unknown resource: ${uri}`));
      return;
    }
    send(result(message.id, {
      contents: [{
        uri: RESOURCE_URI,
        mimeType: "text/html;profile=mcp-app",
        text: loadAppHtml(),
        _meta: { ui: { prefersBorder: false } },
      }],
    }));
    return;
  }
  if (message.method === "tools/call") {
    const name = message.params?.name;
    const args = message.params?.arguments || {};
    try {
      if (name === showTool.name) {
        const data = await queryUsage({
          period: args.period || "7d",
          start: args.start || "",
          end: args.end || "",
          source: args.source || "all",
          limit: 250,
        });
        send(result(message.id, {
          content: [{ type: "text", text: reportMarkdown(data) }],
          structuredContent: data,
          _meta: { ui: { resourceUri: RESOURCE_URI } },
        }));
        return;
      }
      if (name === appDataTool.name) {
        const data = await queryUsage({
          period: args.period || "7d",
          start: args.start || "",
          end: args.end || "",
          source: args.source || "all",
          model: args.model || "",
          q: args.q || "",
          limit: args.limit || 250,
          bypassCache: true,
        });
        send(result(message.id, {
          content: [{ type: "text", text: JSON.stringify(data) }],
          structuredContent: data,
        }));
        return;
      }
      send(error(message.id, -32602, `unknown tool: ${name}`));
    } catch (err) {
      send(result(message.id, {
        isError: true,
        content: [{ type: "text", text: String(err?.message || err) }],
      }));
    }
    return;
  }
  if (message.id !== undefined) {
    send(error(message.id, -32601, `method not found: ${message.method}`));
  }
}

const input = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
input.on("line", (line) => {
  if (!line.trim()) return;
  try {
    void handle(JSON.parse(line));
  } catch (e) {
    process.stderr.write(`${e?.stack || e}\n`);
  }
});
input.on("close", () => { stopWorker(); });
process.on("SIGTERM", () => { stopWorker(); process.exit(0); });
process.on("SIGINT", () => { stopWorker(); process.exit(0); });
process.on("exit", () => { stopWorker(); });

// Eagerly preload HTML and warm Python worker right at process start (parallel with MCP handshake)
loadAppHtml();
setImmediate(() => { void queryUsage({ period: "7d", source: "all", limit: 250 }).catch(() => {}); });
