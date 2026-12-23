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
const ALLOWED_PERIODS = new Set(["1h", "today", "7d", "30d", "all", "custom", "default"]);
const ALLOWED_SOURCES = new Set(["all", "app", "cli"]);
const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

function cleanDate(value) {
  if (typeof value !== "string") return "";
  const s = value.trim();
  if (!DATE_RE.test(s)) return "";
  const [y, m, d] = s.split("-").map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d));
  if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== m - 1 || dt.getUTCDate() !== d) return "";
  return s;
}

function escHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// --- Persistent async Python worker with coalescing & bounded micro-cache ---
let workerProc = null;
let workerSeq = 0;
let warmupStarted = false;
let shuttingDown = false;
let cacheEpoch = 0;
let quotaProc = null;
let quotaInflight = null;
let quotaInflightForced = false;
let syncProc = null;
let syncInflight = null;
let syncInflightForced = false;
const pending = new Map();
const inflight = new Map();
const microCache = new Map();
const CACHE_TTL_MS = 1200;
const MAX_CACHE_ENTRIES = 24;
const TRAJECTORY_PAYLOAD_LIMIT_BYTES = 750 * 1024;

function invalidateQueryCache() {
  cacheEpoch += 1;
  microCache.clear();
  inflight.clear();
}

function getMicroCache(key) {
  const entry = microCache.get(key);
  if (!entry) return null;
  if (Date.now() - entry.at >= CACHE_TTL_MS) {
    microCache.delete(key);
    return null;
  }
  return entry.data;
}

function setMicroCache(key, data) {
  const now = Date.now();
  for (const [k, v] of microCache) {
    if (now - v.at >= CACHE_TTL_MS) microCache.delete(k);
  }
  if (microCache.has(key)) microCache.delete(key);
  microCache.set(key, { at: now, data });
  while (microCache.size > MAX_CACHE_ENTRIES) {
    const oldestKey = microCache.keys().next().value;
    if (oldestKey === undefined) break;
    microCache.delete(oldestKey);
  }
}

function stopWorker(targetProc = workerProc) {
  if (!targetProc) return;
  if (!targetProc.killed) {
    try { targetProc.kill(); } catch {}
  }
  if (workerProc === targetProc) {
    workerProc = null;
  }
  if (shuttingDown) {
    const err = new Error("usage server is shutting down");
    err.isShutdownError = true;
    rejectPendingFor(targetProc, err);
  }
}

function rejectPendingFor(targetProc, err) {
  for (const [id, entry] of pending) {
    if (!targetProc || entry.proc === targetProc) {
      clearTimeout(entry.timer);
      pending.delete(id);
      entry.reject(err);
    }
  }
}

function ensureWorker() {
  if (shuttingDown) {
    const err = new Error("usage server is shutting down");
    err.isShutdownError = true;
    throw err;
  }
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
    else {
      const appErr = new Error(msg.error || "usage worker error");
      appErr.isWorkerAppError = true;
      entry.reject(appErr);
    }
  });

  let stderrBuf = "";
  proc.stderr.on("data", (chunk) => {
    stderrBuf = (stderrBuf + String(chunk)).slice(-2048);
  });

  proc.stdin.on("error", (err) => {
    err.workerProc = proc;
    if (workerProc === proc) workerProc = null;
    rejectPendingFor(proc, err);
  });

  proc.on("error", (err) => {
    err.workerProc = proc;
    if (workerProc === proc) workerProc = null;
    rejectPendingFor(proc, err);
  });

  proc.on("close", (code) => {
    if (workerProc === proc) workerProc = null;
    rejectPendingFor(proc, new Error((stderrBuf || `usage worker exited (${code})`).trim()));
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
      const err = new Error("usage query timed out");
      err.workerProc = proc;
      err.timedOut = true;
      reject(err);
    }, timeoutMs);
    pending.set(id, { resolve, reject, timer, proc });
    try {
      proc.stdin.write(`${JSON.stringify({ id, ...payload })}\n`);
    } catch (err) {
      pending.delete(id);
      clearTimeout(timer);
      err.workerProc = proc;
      reject(err);
    }
  });
}

function shouldRecycleWorker(err) {
  if (!err || err.isWorkerAppError) return false;
  const failedProc = err.workerProc;
  if (!failedProc || workerProc !== failedProc) return false;
  if (err.timedOut || failedProc.exitCode !== null || failedProc.killed) return true;
  return ![...pending.values()].some((entry) => entry.proc === failedProc);
}

async function sendWorkerWithRetry(req) {
  try {
    return await sendWorkerRequest(req);
  } catch (err) {
    if (shuttingDown || err?.isWorkerAppError || err?.isShutdownError) throw err;
    if (shouldRecycleWorker(err)) {
      stopWorker(err.workerProc);
    }
    return await sendWorkerRequest(req);
  }
}

async function queryUsage({ period = "default", start = "", end = "", source = "all", device = "all", limit = 250, offset = 0, model = "", q = "", ensurePageFit = false, includeReconcile = false, includeTraffic = false, bypassCache = false } = {}) {
  const selectedStart = cleanDate(start);
  const selectedEnd = cleanDate(end);
  const selectedPeriod = selectedStart || selectedEnd ? "custom" : (ALLOWED_PERIODS.has(period) ? period : "default");
  const selectedSource = ALLOWED_SOURCES.has(source) ? source : "all";
  const selectedDevice = typeof device === "string" && device.trim() ? device.trim().slice(0, 64) : "all";
  const selectedLimit = Number.isFinite(Number(limit)) && Number(limit) > 0 ? Math.min(2000, Math.floor(Number(limit))) : 250;
  const selectedOffset = Number.isFinite(Number(offset)) && Number(offset) > 0 ? Math.floor(Number(offset)) : 0;
  const selectedModel = typeof model === "string" ? model.trim() : "";
  const selectedQ = typeof q === "string" ? q.trim() : "";
  const fitFlag = ensurePageFit ? 1 : 0;
  const reconFlag = includeReconcile ? 1 : 0;
  const trafficFlag = includeTraffic ? 1 : 0;
  const key = JSON.stringify([
    selectedPeriod,
    selectedStart,
    selectedEnd,
    selectedSource,
    selectedDevice,
    selectedLimit,
    selectedOffset,
    fitFlag,
    reconFlag,
    trafficFlag,
    selectedModel,
    selectedQ,
  ]);

  if (!bypassCache) {
    const cached = getMicroCache(key);
    if (cached) return cached;
    const existing = inflight.get(key);
    if (existing) return existing;
  }

  const reqEpoch = cacheEpoch;
  const run = (async () => {
    const req = {
      cmd: "query",
      period: selectedPeriod,
      start: selectedStart || undefined,
      end: selectedEnd || undefined,
      source: selectedSource,
      device: selectedDevice !== "all" ? selectedDevice : undefined,
      limit: selectedLimit,
      offset: selectedOffset || undefined,
      ensure_page_fit: ensurePageFit || undefined,
      include_reconcile: Boolean(includeReconcile),
      include_traffic: Boolean(includeTraffic),
      model: selectedModel || undefined,
      q: selectedQ || undefined,
    };
    try {
      const data = await sendWorkerWithRetry(req);
      if (reqEpoch === cacheEpoch) {
        setMicroCache(key, data);
      }
      return data;
    } finally {
      if (inflight.get(key) === run) {
        inflight.delete(key);
      }
    }
  })();

  if (!bypassCache) {
    inflight.set(key, run);
  }
  return run;
}

function killProcTree(proc) {
  if (!proc || proc.killed || proc.exitCode !== null || proc.signalCode !== null) return;
  if (process.platform !== "win32" && Number.isInteger(proc.pid) && proc.pid > 0) {
    try {
      process.kill(-proc.pid, "SIGTERM");
      return;
    } catch {}
  }
  try { proc.kill("SIGTERM"); } catch {}
}

function stopQuotaProc(targetProc = quotaProc) {
  if (!targetProc) return;
  killProcTree(targetProc);
  if (quotaProc === targetProc) {
    quotaProc = null;
  }
}

function queryQuota({ force = false, activitySig = "" } = {}) {
  if (shuttingDown) {
    return Promise.reject(new Error("usage server is shutting down"));
  }
  const forced = Boolean(force);
  if (quotaInflight) {
    if (!forced || quotaInflightForced) {
      return quotaInflight;
    }
    const prev = quotaInflight;
    return prev.catch(() => null).then((res) => {
      if (shuttingDown) throw new Error("usage server is shutting down");
      const age = res && res.fetched_at ? (Date.now() / 1000 - Number(res.fetched_at)) : Infinity;
      if (res && res.status === "ok" && age >= -5 && age < 15) {
        return res;
      }
      return queryQuota({ force: true, activitySig });
    });
  }
  const args = [REPORTER, "--quota"];
  if (forced) args.push("--force");
  if (activitySig) args.push("--activity-sig", String(activitySig));
  let proc;
  try {
    proc = spawn("python3", args, {
      cwd: ROOT,
      stdio: ["ignore", "pipe", "pipe"],
      detached: process.platform !== "win32",
    });
  } catch (err) {
    return Promise.reject(err);
  }
  quotaProc = proc;
  const run = new Promise((resolve, reject) => {
    const stdoutChunks = [];
    const stderrChunks = [];
    let stderrBytes = 0;
    let settled = false;
    const finish = (err, val) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      if (quotaProc === proc) quotaProc = null;
      if (quotaInflight === run) {
        quotaInflight = null;
        quotaInflightForced = false;
      }
      if (err) reject(err);
      else {
        invalidateQueryCache();
        resolve(val);
      }
    };
    const timer = setTimeout(() => {
      stopQuotaProc(proc);
      finish(new Error("quota query timed out"));
    }, 60000);
    proc.stdout.on("data", (chunk) => { stdoutChunks.push(Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk)); });
    proc.stderr.on("data", (chunk) => {
      const buf = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk);
      if (stderrBytes < 8192) {
        stderrChunks.push(buf);
        stderrBytes += buf.length;
      }
    });
    proc.on("error", (err) => finish(err));
    proc.on("close", (code) => {
      if (settled) return;
      const stdout = Buffer.concat(stdoutChunks).toString("utf8");
      const stderr = Buffer.concat(stderrChunks).toString("utf8").slice(-2048);
      try {
        const parsed = JSON.parse(stdout.trim());
        finish(null, parsed);
      } catch {
        finish(new Error((stderr || `quota helper exited (${code})`).trim()));
      }
    });
  });
  quotaInflight = run;
  quotaInflightForced = forced;
  return run;
}

function stopSyncProc(targetProc = syncProc) {
  if (!targetProc) return;
  killProcTree(targetProc);
  if (syncProc === targetProc) {
    syncProc = null;
  }
}

function runDriveSync({ force = false } = {}) {
  if (shuttingDown) {
    return Promise.reject(new Error("usage server is shutting down"));
  }
  const forced = Boolean(force);
  if (syncInflight) {
    if (!forced || syncInflightForced) {
      return syncInflight;
    }
    const prev = syncInflight;
    return prev.catch(() => null).then((res) => {
      if (shuttingDown) throw new Error("usage server is shutting down");
      const age = res && res.last_sync_at ? (Date.now() / 1000 - Number(res.last_sync_at)) : Infinity;
      if (res && res.status === "ok" && age >= -5 && age < 15) {
        return res;
      }
      return runDriveSync({ force: true });
    });
  }
  const args = [REPORTER, "--sync-drive"];
  if (forced) args.push("--force");
  let proc;
  try {
    proc = spawn("python3", args, {
      cwd: ROOT,
      stdio: ["ignore", "pipe", "pipe"],
      detached: process.platform !== "win32",
    });
  } catch (err) {
    return Promise.reject(err);
  }
  syncProc = proc;
  const run = new Promise((resolve, reject) => {
    const stdoutChunks = [];
    const stderrChunks = [];
    let stderrBytes = 0;
    let settled = false;
    const finish = (err, val) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      if (syncProc === proc) syncProc = null;
      if (syncInflight === run) {
        syncInflight = null;
        syncInflightForced = false;
      }
      if (err) reject(err);
      else {
        invalidateQueryCache();
        resolve(val);
      }
    };
    const timer = setTimeout(() => {
      stopSyncProc(proc);
      finish(new Error("drive sync timed out"));
    }, 120000);
    proc.stdout.on("data", (chunk) => { stdoutChunks.push(Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk)); });
    proc.stderr.on("data", (chunk) => {
      const buf = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk);
      if (stderrBytes < 8192) {
        stderrChunks.push(buf);
        stderrBytes += buf.length;
      }
    });
    proc.on("error", (err) => finish(err));
    proc.on("close", (code) => {
      if (settled) return;
      const stdout = Buffer.concat(stdoutChunks).toString("utf8");
      const stderr = Buffer.concat(stderrChunks).toString("utf8").slice(-2048);
      try {
        const parsed = JSON.parse(stdout.trim());
        finish(null, parsed);
      } catch {
        finish(new Error((stderr || `drive sync helper exited (${code})`).trim()));
      }
    });
  });
  syncInflight = run;
  syncInflightForced = forced;
  return run;
}

function triggerWarmup() {
  if (warmupStarted || shuttingDown) return;
  warmupStarted = true;
  setImmediate(() => {
    if (shuttingDown) return;
    void queryUsage({ period: "default", source: "all", limit: 250, ensurePageFit: true, includeReconcile: false, includeTraffic: false }).catch(() => {});
  });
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
    return `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>Antigravity Gemini 用量</title></head><body style="font-family:system-ui;padding:24px">UI asset missing: ${escHtml(err?.message || err)}</body></html>`;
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
  const devices = Array.isArray(data.devices) ? data.devices : [];
  const devFilter = data.device || "all";
  const isMulti = devices.length > 1 && devFilter === "all";
  const title = isMulti ? "## Antigravity Gemini 多设备用量" : "## Antigravity Gemini 本地用量";
  let devPart = "";
  if (isMulti) {
    devPart = ` · 设备：\`全部 ${devices.length} 台\``;
  } else if (devFilter && devFilter !== "all") {
    const matched = devices.find((d) => d.device_id === devFilter || (devFilter === "local" && d.is_local));
    devPart = ` · 设备：\`${matched ? matched.device_name : devFilter}\``;
  }
  const lines = [
    title,
    "",
    `范围：\`${periodLabel}\`${devPart} · 更新时间：\`${data.generated_at}\` · 输出速度：\`${speedText}\` · 首字平均：\`${ttftText}\``,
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
  const models = Array.isArray(data.models) ? data.models : [];
  if (models.length) {
    for (const item of models) {
      const costStr = item.cost_known > 0
        ? `${money(item.cost)}${item.cost_unknown ? "+" : ""}`
        : "—";
      lines.push(`| ${item.model} | ${item.requests} | ${compact(item.tokens)} | ${percent(item.cache_hit)} | ${costStr} |`);
    }
  } else {
    lines.push("| 没有记录 | 0 | 0 | 0.00% | $0.000 |");
  }
  const hasLiveQuota = Boolean(
    data.quota &&
    data.quota.status === "ok" &&
    ((Array.isArray(data.quota.groups) && data.quota.groups.length > 0) || data.quota.summary_text)
  );
  const quotaNote = hasLiveQuota && data.quota.source === "peer_sync"
    ? `服务端剩余额度来自同步设备 ${data.quota.peer_device_name || "同步设备"} 的云端快照。`
    : (hasLiveQuota
      ? "服务端剩余额度经由官方 agy CLI 异步缓存查询。"
      : "Google 服务端剩余额度没有被查询。");
  const multiNote = isMulti ? `（已合并 ${devices.length} 台同步设备）` : "";
  lines.push("", `> 费用是本地估算${multiNote}，${quotaNote}`);
  if (data.side_question_duplicates) {
    lines.push(`> 已移除 ${data.side_question_duplicates} 条与主会话重合的 Side question 请求。`);
  }
  if (total.speed_e2e_excluded) {
    const parts = [];
    if (total.speed_tool_excluded) parts.push(`纯工具 ${total.speed_tool_excluded}`);
    if (total.speed_short_excluded) parts.push(`短尾解码 ${total.speed_short_excluded}`);
    const detail = parts.length ? `（${parts.join(" · ")}）` : "";
    lines.push(`> 速度统计已扣除静默思考 Token，并排除 ${total.speed_e2e_excluded} 次端到端/短尾请求${detail}。`);
  }
  return lines.join("\n");
}

// --- JSON-RPC MCP Protocol ---
function result(id, value) { return { jsonrpc: "2.0", id, result: value }; }
function error(id, code, message) { return { jsonrpc: "2.0", id, error: { code, message } }; }
function send(message) {
  if (shuttingDown || process.stdout.destroyed || !process.stdout.writable) return;
  try {
    process.stdout.write(`${JSON.stringify(message)}\n`);
  } catch {}
}

const showTool = {
  name: "show_gemini_usage",
  description: "Show read-only local Antigravity Gemini usage in text and an interactive side-panel/full-page view.",
  inputSchema: {
    type: "object",
    properties: {
      period: { type: "string", enum: ["1h", "today", "7d", "30d", "all", "custom"], description: "Optional period override; omits to use the user's saved default period" },
      start: { type: "string", description: "Optional inclusive start date (YYYY-MM-DD)" },
      end: { type: "string", description: "Optional inclusive end date (YYYY-MM-DD)" },
      source: { type: "string", enum: ["all", "app", "cli"], default: "all" },
      device: { type: "string", description: "Optional device filter: all, local, or a specific device_id" },
    },
  },
  _meta: {
    ui: { resourceUri: RESOURCE_URI },
    "com.google.antigravity/ui": {
      entrypoints: [
        { type: "aux_pane", title: "Gemini 用量", hideFloatingComposer: true },
        { type: "global", title: "Gemini 用量" },
      ],
    },
  },
};

const appDataTool = {
  name: "get_usage_data",
  description: "App-only tool to fetch refreshed local Antigravity Gemini usage data for the interactive UI.",
  inputSchema: {
    type: "object",
    properties: {
      period: { type: "string", enum: ["1h", "today", "7d", "30d", "all", "custom", "default"], default: "default" },
      start: { type: "string", description: "Optional inclusive start date (YYYY-MM-DD)" },
      end: { type: "string", description: "Optional inclusive end date (YYYY-MM-DD)" },
      source: { type: "string", enum: ["all", "app", "cli"], default: "all" },
      device: { type: "string", description: "Optional device filter: all, local, or a specific device_id" },
      model: { type: "string", description: "Optional served model filter for the requests table" },
      q: { type: "string", description: "Optional search query for the requests table" },
      limit: { type: "integer", minimum: 1, maximum: 2000, default: 250 },
      offset: { type: "integer", minimum: 0, default: 0 },
      include_reconcile: { type: "boolean", default: false, description: "Include multi-device quota reconciliation payload (needed only on the Reconcile tab)" },
      include_traffic: { type: "boolean", default: false, description: "Include full Google Drive sync traffic history (needed only on Settings -> Sync Traffic)" },
    },
  },
  _meta: {
    ui: { visibility: ["app"] },
  },
};

const appSettingsTool = {
  name: "save_settings",
  description: "App-only tool to persist UI display preferences locally for the interactive dashboard.",
  inputSchema: {
    type: "object",
    properties: {
      model_display: { type: "string", enum: ["element", "element_name", "text"] },
      lang: { type: "string", enum: ["auto", "zh", "en"] },
      default_period: { type: "string", enum: ["1h", "today", "7d", "30d", "all"] },
      rows_per_page: { type: "integer", minimum: 1, maximum: 500 },
      auto_refresh_sec: { type: "integer", enum: [0, 5, 10, 30] },
      default_x_scale: { type: "string", enum: ["active", "linear"] },
      default_additive_mode: { type: "string", enum: ["cumulative", "per_call"] },
      semantic_colors: { type: "boolean" },
      show_server_quota: { type: "boolean" },
      quota_refresh_sec: { type: "integer", enum: [300, 600, 900] },
      device_name: { type: "string", maxLength: 48 },
      drive_sync_enabled: { type: "boolean" },
      drive_sync_folder: { type: "string", maxLength: 64 },
      drive_sync_interval_sec: { type: "integer", enum: [0, 300, 600, 1800] },
      reconcile_settle_sec: { type: "integer", enum: [180, 300, 600, 900, 1800] },
      reset: { type: "boolean" },
    },
  },
  _meta: {
    ui: { visibility: ["app"] },
  },
};

const appQuotaTool = {
  name: "get_quota",
  description: "App-only tool to fetch cached or refreshed server quota asynchronously via the official agy CLI.",
  inputSchema: {
    type: "object",
    properties: {
      force: { type: "boolean", description: "Bypass the cache TTL and refresh immediately" },
      activity_sig: { type: "string", description: "Optional local session activity signature" },
    },
  },
  _meta: {
    ui: { visibility: ["app"] },
  },
};

const appSyncTool = {
  name: "sync_drive",
  description: "App-only tool to sync multi-device usage metadata and quota ledger via the official gdrive CLI.",
  inputSchema: {
    type: "object",
    properties: {
      force: { type: "boolean", description: "Bypass interval cooldown and sync immediately" },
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
    triggerWarmup();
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
    send(result(message.id, { tools: [showTool, appDataTool, appSettingsTool, appQuotaTool, appSyncTool] }));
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
          period: args.period || "default",
          start: args.start || "",
          end: args.end || "",
          source: args.source || "all",
          device: args.device || "all",
          limit: 250,
          ensurePageFit: true,
          includeReconcile: false,
          includeTraffic: false,
        });
        const mdText = reportMarkdown(data);
        const mdBytes = Buffer.byteLength(mdText, "utf8");
        let structured = data;
        let payload = {
          content: [{ type: "text", text: mdText }],
          structuredContent: structured,
          _meta: { ui: { resourceUri: RESOURCE_URI } },
        };
        let encoded = `${JSON.stringify(result(message.id, payload))}\n`;
        if (Buffer.byteLength(encoded, "utf8") > TRAJECTORY_PAYLOAD_LIMIT_BYTES) {
          structured = { ...data, requests: (data.requests || []).slice(0, 50) };
          payload.structuredContent = structured;
          encoded = `${JSON.stringify(result(message.id, payload))}\n`;
          if (Buffer.byteLength(encoded, "utf8") > TRAJECTORY_PAYLOAD_LIMIT_BYTES) {
            const compactRecon = data.reconciliation && Array.isArray(data.reconciliation.series)
              ? {
                  ...data.reconciliation,
                  series: data.reconciliation.series.map(({ intervals: _dropIv, ...s }) => ({
                    ...s,
                    episodes: Array.isArray(s.episodes)
                      ? s.episodes.slice(0, 40).map(({ sub_intervals: _dropSubs, ...rest }) => ({
                          ...rest,
                          sub_count: 0,
                          sub_intervals: [],
                        }))
                      : s.episodes,
                  })),
                }
              : data.reconciliation;
            const compactDriveSync = data.drive_sync && data.drive_sync.traffic && !data.drive_sync.traffic.omitted
              ? {
                  ...data.drive_sync,
                  traffic: {
                    ...data.drive_sync.traffic,
                    recent: Array.isArray(data.drive_sync.traffic.recent)
                      ? data.drive_sync.traffic.recent.slice(0, 5).map(({ files: _dropF, ...ev }) => ev)
                      : [],
                  },
                }
              : data.drive_sync;
            structured = {
              ...data,
              requests: (data.requests || []).slice(0, 15),
              reconciliation: compactRecon,
              drive_sync: compactDriveSync,
            };
            payload.structuredContent = structured;
            encoded = `${JSON.stringify(result(message.id, payload))}\n`;
          }
          if (Buffer.byteLength(encoded, "utf8") > TRAJECTORY_PAYLOAD_LIMIT_BYTES || mdBytes > TRAJECTORY_PAYLOAD_LIMIT_BYTES) {
            delete payload.structuredContent;
            encoded = `${JSON.stringify(result(message.id, payload))}\n`;
          }
        }
        if (!shuttingDown && !process.stdout.destroyed && process.stdout.writable) {
          try { process.stdout.write(encoded); } catch {}
        }
        return;
      }
      if (name === appDataTool.name || name === "get_gemini_usage_data") {
        const data = await queryUsage({
          period: args.period || "default",
          start: args.start || "",
          end: args.end || "",
          source: args.source || "all",
          device: args.device || "all",
          model: args.model || "",
          q: args.q || "",
          limit: args.limit || 250,
          offset: args.offset || 0,
          includeReconcile: Boolean(args.include_reconcile),
          includeTraffic: Boolean(args.include_traffic),
          bypassCache: true,
        });
        send(result(message.id, {
          content: [{ type: "text", text: JSON.stringify({ ok: true, requests: data.totals?.requests || 0 }) }],
          structuredContent: data,
        }));
        return;
      }
      if (name === appSettingsTool.name) {
        const saved = await sendWorkerWithRetry({
          cmd: "save_settings",
          settings: args,
          reset: Boolean(args.reset),
        });
        invalidateQueryCache();
        send(result(message.id, {
          content: [{ type: "text", text: JSON.stringify(saved) }],
          structuredContent: saved,
        }));
        return;
      }
      if (name === appQuotaTool.name) {
        const quota = await queryQuota({
          force: Boolean(args.force),
          activitySig: typeof args.activity_sig === "string" ? args.activity_sig.trim() : "",
        });
        send(result(message.id, {
          content: [{ type: "text", text: JSON.stringify(quota) }],
          structuredContent: quota,
        }));
        return;
      }
      if (name === appSyncTool.name) {
        const syncRes = await runDriveSync({ force: Boolean(args.force) });
        const syncTextBrief = syncRes && typeof syncRes === "object"
          ? {
              ...syncRes,
              traffic: syncRes.traffic && typeof syncRes.traffic === "object"
                ? { omitted: true, totals: syncRes.traffic.totals || {} }
                : syncRes.traffic,
            }
          : syncRes;
        send(result(message.id, {
          content: [{ type: "text", text: JSON.stringify(syncTextBrief) }],
          structuredContent: syncRes,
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
function shutdownAll() {
  shuttingDown = true;
  stopWorker();
  stopQuotaProc();
  stopSyncProc();
}

input.on("close", shutdownAll);
process.stdout.on("error", (err) => {
  if (err && (err.code === "EPIPE" || err.code === "ERR_STREAM_DESTROYED")) {
    shutdownAll();
    process.exit(0);
  }
});
process.on("SIGTERM", () => { shutdownAll(); process.exit(0); });
process.on("SIGINT", () => { shutdownAll(); process.exit(0); });
process.on("exit", shutdownAll);

// Eagerly preload HTML and warm Python worker right at process start (parallel with MCP handshake)
loadAppHtml();
triggerWarmup();
