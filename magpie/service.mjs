import { randomBytes, timingSafeEqual } from "node:crypto";
import { createServer } from "node:http";
import { readFileSync, statSync } from "node:fs";
import { spawn } from "node:child_process";
import path from "node:path";
import readline from "node:readline";
import { StringDecoder } from "node:string_decoder";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPORTER = path.join(HERE, "scripts", "gemini_usage.py");
const STATIC = path.join(HERE, "static");
const PAGE_ICON = path.join(HERE, "page", "icon.svg");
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

// --- Persistent async Python worker (Node & Bun compatible) ---
function parseIdleMs(raw, defaultMs) {
  if (raw === undefined || raw === null || raw === "") return defaultMs;
  const n = Number(raw);
  if (!Number.isFinite(n) || n < 0) return defaultMs;
  if (n === 0) return 0;
  return Math.max(100, Math.floor(n));
}
const WORKER_IDLE_MS = parseIdleMs(process.env.GEMINI_WORKER_IDLE_MS, 3 * 60 * 1000);
let workerProc = null;
let workerSeq = 0;
let workerIdleTimer = null;
let shuttingDown = false;
let cacheEpoch = 0;
let settingsEpoch = 0;
let activeServerGen = 0;
let quotaProc = null;
let quotaInflight = null;
let quotaInflightForced = false;
let quotaInflightStartedAt = 0;
let quotaInflightEpoch = 0;
let quotaInflightAbort = null;
let syncProc = null;
let syncInflight = null;
let syncInflightForced = false;
let syncInflightStartedAt = 0;
let syncInflightEpoch = 0;
let syncInflightAbort = null;
const pending = new Map();
const inflight = new Map();
const microCache = new Map();
const CACHE_TTL_MS = 1000;
const MAX_CACHE_ENTRIES = 24;
const MAX_SUBPROC_STDOUT_BYTES = 8 * 1024 * 1024;
const MAX_SUBPROC_STDERR_BYTES = 8192;

function pushTailBytes(chunks, state, buf, maxBytes) {
  if (!buf.length) return;
  if (buf.length >= maxBytes) {
    chunks.length = 0;
    chunks.push(buf.subarray(buf.length - maxBytes));
    state.bytes = maxBytes;
    return;
  }
  chunks.push(buf);
  state.bytes += buf.length;
  while (state.bytes > maxBytes && chunks.length > 0) {
    const excess = state.bytes - maxBytes;
    if (chunks[0].length <= excess) {
      state.bytes -= chunks.shift().length;
    } else {
      chunks[0] = chunks[0].subarray(excess);
      state.bytes -= excess;
    }
  }
}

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

function isWorkerAlive(proc) {
  return Boolean(
    proc &&
      proc.pid &&
      !proc.killed &&
      proc.exitCode === null &&
      proc.signalCode === null &&
      proc.stdin &&
      !proc.stdin.destroyed &&
      proc.stdin.writable
  );
}

function clearWorkerIdleTimer() {
  if (workerIdleTimer) {
    clearTimeout(workerIdleTimer);
    workerIdleTimer = null;
  }
}

function scheduleWorkerIdleCheck(delayMs = WORKER_IDLE_MS) {
  clearWorkerIdleTimer();
  if (shuttingDown || WORKER_IDLE_MS <= 0 || !isWorkerAlive(workerProc)) return;
  const waitMs = Math.max(100, Math.floor(delayMs));
  workerIdleTimer = setTimeout(() => {
    workerIdleTimer = null;
    if (shuttingDown || WORKER_IDLE_MS <= 0 || !isWorkerAlive(workerProc)) return;
    if (pending.size > 0 || inflight.size > 0) {
      scheduleWorkerIdleCheck(WORKER_IDLE_MS);
      return;
    }
    microCache.clear();
    stopWorker(workerProc, { graceful: true });
  }, waitMs);
  if (typeof workerIdleTimer.unref === "function") workerIdleTimer.unref();
}

function stopWorker(targetProc = workerProc, { graceful = false } = {}) {
  if (!targetProc) return;
  if (workerProc === targetProc) {
    clearWorkerIdleTimer();
    workerProc = null;
  }
  try {
    if (targetProc.stdin && !targetProc.stdin.destroyed) targetProc.stdin.end();
  } catch {}
  if (targetProc.pid && targetProc.exitCode === null && targetProc.signalCode === null) {
    if (graceful) {
      const termTimer = setTimeout(() => {
        if (targetProc.exitCode === null && targetProc.signalCode === null) {
          try { targetProc.kill("SIGTERM"); } catch {}
        }
      }, 150);
      const killTimer = setTimeout(() => {
        if (targetProc.exitCode === null && targetProc.signalCode === null) {
          try { targetProc.kill("SIGKILL"); } catch {}
        }
      }, 1500);
      if (typeof termTimer.unref === "function") termTimer.unref();
      if (typeof killTimer.unref === "function") killTimer.unref();
      targetProc.once("exit", () => {
        clearTimeout(termTimer);
        clearTimeout(killTimer);
      });
    } else if (!targetProc.killed) {
      try { targetProc.kill(); } catch {}
    }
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
  if (workerProc && !workerProc.killed && workerProc.exitCode === null && workerProc.signalCode === null) {
    return workerProc;
  }
  const proc = spawn("python3", [REPORTER, "--worker"], {
    cwd: HERE,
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

  const stderrDecoder = new StringDecoder("utf8");
  let stderrBuf = "";
  proc.stderr.on("data", (chunk) => {
    stderrBuf = (stderrBuf + stderrDecoder.write(chunk)).slice(-2048);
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
    stderrBuf = (stderrBuf + stderrDecoder.end()).slice(-2048);
    if (workerProc === proc) {
      clearWorkerIdleTimer();
      workerProc = null;
    }
    rejectPendingFor(proc, new Error((stderrBuf || `usage worker exited (${code})`).trim()));
  });

  return proc;
}

function sendWorkerRequest(payload, timeoutMs = 30000) {
  return new Promise((resolve, reject) => {
    let proc;
    try { proc = ensureWorker(); } catch (err) { reject(err); return; }
    clearWorkerIdleTimer();
    const id = ++workerSeq;
    const settleResolve = (val) => {
      if (pending.size === 0) scheduleWorkerIdleCheck();
      resolve(val);
    };
    const settleReject = (err) => {
      if (pending.size === 0) scheduleWorkerIdleCheck();
      reject(err);
    };
    const timer = setTimeout(() => {
      pending.delete(id);
      const err = new Error("usage query timed out");
      err.workerProc = proc;
      err.timedOut = true;
      settleReject(err);
    }, timeoutMs);
    if (typeof timer.unref === "function") timer.unref();
    pending.set(id, { resolve: settleResolve, reject: settleReject, timer, proc });
    try {
      proc.stdin.write(`${JSON.stringify({ id, ...payload })}\n`);
    } catch (err) {
      pending.delete(id);
      clearTimeout(timer);
      err.workerProc = proc;
      settleReject(err);
    }
  });
}

function shouldRecycleWorker(err) {
  if (!err || err.isWorkerAppError) return false;
  const failedProc = err.workerProc;
  if (!failedProc || workerProc !== failedProc) return false;
  if (err.timedOut || failedProc.exitCode !== null || failedProc.signalCode !== null || failedProc.killed) return true;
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

async function queryReport({ period = "default", start = "", end = "", source = "all", device = "all", limit = 400, offset = 0, model = "", q = "", ensurePageFit = false, includeReconcile = false, includeTraffic = false, bypassCache = false } = {}) {
  const selectedStart = cleanDate(start);
  const selectedEnd = cleanDate(end);
  const selectedPeriod = selectedStart || selectedEnd ? "custom" : (ALLOWED_PERIODS.has(period) ? period : "default");
  const selectedSource = ALLOWED_SOURCES.has(source) ? source : "all";
  const selectedDevice = typeof device === "string" && device.trim() ? device.trim().slice(0, 64) : "all";
  const numLimit = Number(limit);
  const selectedLimit = Number.isFinite(numLimit) && numLimit > 0 ? Math.min(5000, Math.floor(numLimit)) : 400;
  const numOffset = Number(offset);
  const selectedOffset = Number.isFinite(numOffset) && numOffset > 0 ? Math.floor(numOffset) : 0;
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

function killProcTree(proc, signal = "SIGTERM") {
  if (!proc || proc.exitCode !== null || proc.signalCode !== null) return;
  if (process.platform !== "win32" && Number.isInteger(proc.pid) && proc.pid > 0) {
    try {
      process.kill(-proc.pid, signal);
      return;
    } catch {}
  }
  try { proc.kill(signal); } catch {}
}

function terminateProcTree(proc) {
  if (!proc || proc.exitCode !== null || proc.signalCode !== null) return;
  killProcTree(proc, "SIGTERM");
  const killTimer = setTimeout(() => {
    killProcTree(proc, "SIGKILL");
  }, 1500);
  if (typeof killTimer.unref === "function") killTimer.unref();
  proc.once("exit", () => clearTimeout(killTimer));
}

function stopQuotaProc(targetProc = quotaProc, reasonErr = null) {
  if (!targetProc) return;
  const abortFn = quotaProc === targetProc ? quotaInflightAbort : null;
  if (quotaProc === targetProc) {
    quotaProc = null;
    quotaInflightAbort = null;
  }
  terminateProcTree(targetProc);
  if (reasonErr && abortFn) {
    abortFn(reasonErr);
  }
}

function queryQuota({ force = false, activitySig = "" } = {}) {
  if (shuttingDown) {
    const err = new Error("usage server is shutting down");
    err.isShutdownError = true;
    return Promise.reject(err);
  }
  const runGen = activeServerGen;
  const forced = Boolean(force);
  if (quotaInflight) {
    if (!forced || quotaInflightForced) {
      return quotaInflight;
    }
    const prev = quotaInflight;
    const prevStartedAt = quotaInflightStartedAt;
    const prevEpoch = quotaInflightEpoch;
    return prev.then(
      (res) => {
        if (shuttingDown || runGen !== activeServerGen) {
          const err = new Error("usage server is shutting down");
          err.isShutdownError = true;
          throw err;
        }
        const fetchedAt = res && res.fetched_at ? Number(res.fetched_at) : 0;
        if (
          res &&
          res.status === "ok" &&
          !res.stale &&
          !res.in_progress &&
          settingsEpoch === prevEpoch &&
          fetchedAt >= prevStartedAt - 2
        ) {
          return res;
        }
        return queryQuota({ force: true, activitySig });
      },
      (err) => {
        if (
          shuttingDown ||
          runGen !== activeServerGen ||
          err?.isShutdownError ||
          err?.timedOut ||
          err?.code === "ENOENT" ||
          err?.code === "EACCES"
        ) {
          throw err;
        }
        return queryQuota({ force: true, activitySig });
      }
    );
  }
  const args = [REPORTER, "--quota"];
  if (forced) args.push("--force");
  if (activitySig) args.push("--activity-sig", String(activitySig));
  let proc;
  try {
    proc = spawn("python3", args, {
      cwd: HERE,
      stdio: ["ignore", "pipe", "pipe"],
      detached: process.platform !== "win32",
    });
  } catch (err) {
    return Promise.reject(err);
  }
  quotaProc = proc;
  const startedAt = Date.now() / 1000;
  const startEpoch = settingsEpoch;
  let abortRun = null;
  const run = new Promise((resolve, reject) => {
    const stdoutChunks = [];
    let stdoutBytes = 0;
    const stderrChunks = [];
    const stderrState = { bytes: 0 };
    let settled = false;
    const finish = (err, val) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      if (quotaProc === proc) quotaProc = null;
      if (quotaInflight === run) {
        quotaInflight = null;
        quotaInflightForced = false;
        quotaInflightStartedAt = 0;
        quotaInflightEpoch = 0;
        quotaInflightAbort = null;
      }
      if (err) reject(err);
      else {
        invalidateQueryCache();
        resolve(val);
      }
    };
    abortRun = (err) => finish(err);
    const timer = setTimeout(() => {
      stopQuotaProc(proc);
      const err = new Error("quota query timed out");
      err.timedOut = true;
      finish(err);
    }, 60000);
    if (typeof timer.unref === "function") timer.unref();
    proc.stdout.on("data", (chunk) => {
      const buf = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk);
      stdoutBytes += buf.length;
      if (stdoutBytes > MAX_SUBPROC_STDOUT_BYTES) {
        stopQuotaProc(proc);
        finish(new Error("quota helper output exceeded limit"));
        return;
      }
      stdoutChunks.push(buf);
    });
    proc.stderr.on("data", (chunk) => {
      const buf = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk);
      pushTailBytes(stderrChunks, stderrState, buf, MAX_SUBPROC_STDERR_BYTES);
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
  quotaInflightStartedAt = startedAt;
  quotaInflightEpoch = startEpoch;
  quotaInflightAbort = abortRun;
  return run;
}

function stopSyncProc(targetProc = syncProc, reasonErr = null) {
  if (!targetProc) return;
  const abortFn = syncProc === targetProc ? syncInflightAbort : null;
  if (syncProc === targetProc) {
    syncProc = null;
    syncInflightAbort = null;
  }
  terminateProcTree(targetProc);
  if (reasonErr && abortFn) {
    abortFn(reasonErr);
  }
}

function runDriveSync({ force = false } = {}) {
  if (shuttingDown) {
    const err = new Error("usage server is shutting down");
    err.isShutdownError = true;
    return Promise.reject(err);
  }
  const runGen = activeServerGen;
  const forced = Boolean(force);
  if (syncInflight) {
    if (!forced || syncInflightForced) {
      return syncInflight;
    }
    const prev = syncInflight;
    const prevStartedAt = syncInflightStartedAt;
    const prevEpoch = syncInflightEpoch;
    return prev.then(
      (res) => {
        if (shuttingDown || runGen !== activeServerGen) {
          const err = new Error("usage server is shutting down");
          err.isShutdownError = true;
          throw err;
        }
        const syncedAt = res && res.last_sync_at ? Number(res.last_sync_at) : 0;
        if (
          res &&
          res.status === "ok" &&
          !res.stale &&
          !res.in_progress &&
          res.reason !== "budget_partial" &&
          settingsEpoch === prevEpoch &&
          syncedAt >= prevStartedAt - 2
        ) {
          return res;
        }
        return runDriveSync({ force: true });
      },
      (err) => {
        if (
          shuttingDown ||
          runGen !== activeServerGen ||
          err?.isShutdownError ||
          err?.timedOut ||
          err?.code === "ENOENT" ||
          err?.code === "EACCES"
        ) {
          throw err;
        }
        return runDriveSync({ force: true });
      }
    );
  }
  const args = [REPORTER, "--sync-drive"];
  if (forced) args.push("--force");
  let proc;
  try {
    proc = spawn("python3", args, {
      cwd: HERE,
      stdio: ["ignore", "pipe", "pipe"],
      detached: process.platform !== "win32",
    });
  } catch (err) {
    return Promise.reject(err);
  }
  syncProc = proc;
  const startedAt = Date.now() / 1000;
  const startEpoch = settingsEpoch;
  let abortRun = null;
  const run = new Promise((resolve, reject) => {
    const stdoutChunks = [];
    let stdoutBytes = 0;
    const stderrChunks = [];
    const stderrState = { bytes: 0 };
    let settled = false;
    const finish = (err, val) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      if (syncProc === proc) syncProc = null;
      if (syncInflight === run) {
        syncInflight = null;
        syncInflightForced = false;
        syncInflightStartedAt = 0;
        syncInflightEpoch = 0;
        syncInflightAbort = null;
      }
      if (err) reject(err);
      else {
        invalidateQueryCache();
        resolve(val);
      }
    };
    abortRun = (err) => finish(err);
    const timer = setTimeout(() => {
      stopSyncProc(proc);
      const err = new Error("drive sync timed out");
      err.timedOut = true;
      finish(err);
    }, 120000);
    if (typeof timer.unref === "function") timer.unref();
    proc.stdout.on("data", (chunk) => {
      const buf = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk);
      stdoutBytes += buf.length;
      if (stdoutBytes > MAX_SUBPROC_STDOUT_BYTES) {
        stopSyncProc(proc);
        finish(new Error("drive sync output exceeded limit"));
        return;
      }
      stdoutChunks.push(buf);
    });
    proc.stderr.on("data", (chunk) => {
      const buf = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk);
      pushTailBytes(stderrChunks, stderrState, buf, MAX_SUBPROC_STDERR_BYTES);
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
  syncInflightStartedAt = startedAt;
  syncInflightEpoch = startEpoch;
  syncInflightAbort = abortRun;
  return run;
}

// --- Static asset memory cache (mtime-checked) ---
const staticCache = new Map();

function readCachedEntry(filePath) {
  const st = statSync(filePath);
  const prev = staticCache.get(filePath);
  if (prev && prev.mtimeMs === st.mtimeMs) return prev;
  const entry = { mtimeMs: st.mtimeMs, body: readFileSync(filePath), inlineCss: null, inlineJs: null };
  staticCache.set(filePath, entry);
  return entry;
}

function readCachedFile(filePath) {
  return readCachedEntry(filePath).body;
}

function readCachedInlineCss(filePath) {
  const entry = readCachedEntry(filePath);
  if (entry.inlineCss === null) {
    entry.inlineCss = entry.body.toString("utf8").replace(/<\/style/gi, "<\\/style");
  }
  return entry.inlineCss;
}

function readCachedInlineJs(filePath) {
  const entry = readCachedEntry(filePath);
  if (entry.inlineJs === null) {
    entry.inlineJs = entry.body.toString("utf8").replace(/<\/script/gi, "<\\/script");
  }
  return entry.inlineJs;
}

function isJsonContentType(headerValue) {
  const essence = String(headerValue || "").split(";")[0].trim().toLowerCase();
  return essence === "application/json";
}

function sendJson(res, status, value, allowedOrigin = "", headOnly = false, extraHeaders = null) {
  const body = JSON.stringify(value);
  const headers = {
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Content-Length": Buffer.byteLength(body),
  };
  if (allowedOrigin) {
    headers["Access-Control-Allow-Origin"] = allowedOrigin;
    headers["Vary"] = "Origin";
  }
  if (extraHeaders) {
    Object.assign(headers, extraHeaders);
  }
  res.writeHead(status, headers);
  res.end(headOnly ? undefined : body);
}

function safeInlineJson(value) {
  return JSON.stringify(value)
    .replace(/<\//g, "<\\/")
    .replace(/<!--/g, "<\\!--")
    .replace(/\u2028/g, "\\u2028")
    .replace(/\u2029/g, "\\u2029");
}

function sendStatic(res, filePath, type, headOnly = false) {
  try {
    const body = readCachedFile(filePath);
    res.writeHead(200, {
      "Content-Type": type,
      "Cache-Control": "no-cache",
      "X-Content-Type-Options": "nosniff",
      "Content-Length": body.length,
    });
    res.end(headOnly ? undefined : body);
  } catch {
    sendJson(res, 404, { error: "not found" }, "", headOnly);
  }
}

async function sendHydratedIndex(res, url, headOnly = false, { pageToken = "" } = {}) {
  try {
    const css = readCachedInlineCss(path.join(STATIC, "style.css"));
    const js = readCachedInlineJs(path.join(STATIC, "app.js"));
    const period = url.searchParams.get("period") || "default";
    const start = url.searchParams.get("start") || "";
    const end = url.searchParams.get("end") || "";
    const source = url.searchParams.get("source") || "all";
    const device = url.searchParams.get("device") || "all";
    const model = url.searchParams.get("model") || "";
    const q = url.searchParams.get("q") || "";
    const limit = url.searchParams.get("limit") || 400;
    const t0 = Date.now();
    // Wait up to 220ms for live worker data so initial render happens in 1 single HTTP roundtrip (0 waterfall!)
    let bootData = null;
    let bootTimer = null;
    try {
      bootData = await Promise.race([
        queryReport({ period, start, end, source, device, model, q, limit, ensurePageFit: true, includeReconcile: false, includeTraffic: false }),
        new Promise((resolve) => {
          bootTimer = setTimeout(() => resolve(null), 220);
        }),
      ]);
    } catch {} finally {
      if (bootTimer) clearTimeout(bootTimer);
    }
    const bootMs = Math.max(1, Date.now() - t0);
    const bootParts = [];
    if (pageToken) bootParts.push(`window.__PAGE_TOKEN__=${safeInlineJson(pageToken)};`);
    if (bootData) bootParts.push(`window.__BOOT_DATA__=${safeInlineJson(bootData)};window.__BOOT_MS__=${bootMs};`);
    const bootScript = bootParts.length ? `<script>${bootParts.join("")}</script>` : "";
    const html = `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Antigravity Gemini 用量</title><link rel="icon" href="icon.svg" type="image/svg+xml"><style>${css}</style></head><body><div id="app"></div>${bootScript}<script>${js}</script></body></html>`;
    const buf = Buffer.from(html, "utf8");
    res.writeHead(200, {
      "Content-Type": "text/html; charset=utf-8",
      "Cache-Control": "no-store",
      "X-Content-Type-Options": "nosniff",
      "Content-Length": buf.length,
    });
    res.end(headOnly ? undefined : buf);
  } catch {
    sendStatic(res, path.join(STATIC, "index.html"), "text/html; charset=utf-8", headOnly);
  }
}

function readJsonBody(req, maxBytes = 8192) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    let total = 0;
    let tooLarge = false;
    let settled = false;
    const fail = (err) => {
      if (settled) return;
      settled = true;
      reject(err);
    };
    req.on("data", (chunk) => {
      if (settled) return;
      total += chunk.length;
      if (total > maxBytes) {
        tooLarge = true;
        chunks.length = 0;
        if (total > maxBytes * 16) {
          fail(new Error("request body too large"));
        }
        return;
      }
      if (!tooLarge) {
        chunks.push(chunk);
      }
    });
    req.on("end", () => {
      if (settled) return;
      if (tooLarge) {
        fail(new Error("request body too large"));
        return;
      }
      settled = true;
      try {
        const text = Buffer.concat(chunks).toString("utf8").trim();
        resolve(text ? JSON.parse(text) : {});
      } catch {
        reject(new Error("invalid json body"));
      }
    });
    req.on("error", fail);
  });
}

async function getSettings() {
  return sendWorkerWithRetry({ cmd: "get_settings" });
}

async function saveSettings(patch, reset = false) {
  const data = await sendWorkerWithRetry({ cmd: "save_settings", settings: patch, reset: Boolean(reset) });
  settingsEpoch += 1;
  invalidateQueryCache();
  return data;
}

export async function startServer({ port = 3498 } = {}) {
  let actualPort = port;
  const pageToken = randomBytes(24).toString("hex");
  const pageTokenBuf = Buffer.from(pageToken, "utf8");
  const hasValidPageToken = (req) => {
    const raw = req.headers["x-page-token"];
    if (typeof raw !== "string" || !raw) return false;
    const cand = Buffer.from(raw, "utf8");
    return cand.length === pageTokenBuf.length && timingSafeEqual(cand, pageTokenBuf);
  };
  const isAllowedOrigin = (origin) =>
    typeof origin === "string" &&
    (origin === `http://127.0.0.1:${actualPort}` ||
      origin === `http://localhost:${actualPort}` ||
      origin === `http://[::1]:${actualPort}`);
  const isAllowedHost = (host) => {
    if (!host) return true;
    const h = String(host).trim().toLowerCase();
    return (
      h === `127.0.0.1:${actualPort}` ||
      h === `localhost:${actualPort}` ||
      h === `[::1]:${actualPort}`
    );
  };

  const server = createServer(async (req, res) => {
    const method = (req.method || "GET").toUpperCase();
    const headOnly = method === "HEAD";
    // DNS rebinding defense: only allow loopback Host headers matching our bound port
    if (!isAllowedHost(req.headers.host)) {
      sendJson(res, 403, { error: "forbidden host" }, "", headOnly);
      return;
    }
    const rawOrigin = typeof req.headers.origin === "string" ? req.headers.origin : "";
    const isLoopbackOrigin = isAllowedOrigin(rawOrigin);
    const isNullOrigin = rawOrigin === "null";
    const tokenOk = hasValidPageToken(req);
    // Magpie desktop & web mount plugin pages in <iframe sandbox="allow-scripts"> (opaque Origin: null).
    // Only grant CORS & mutation access for Origin: null when accompanied by the per-boot X-Page-Token.
    const reqOrigin = isLoopbackOrigin ? rawOrigin : (isNullOrigin && tokenOk ? "null" : "");

    if (method === "OPTIONS") {
      if (rawOrigin && !isLoopbackOrigin && !isNullOrigin) {
        sendJson(res, 403, { error: "forbidden origin" });
        return;
      }
      const headers = {
        "Access-Control-Allow-Methods": "GET, HEAD, POST, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type, X-Page-Token",
        "Access-Control-Max-Age": "600",
        "Vary": "Origin",
        "Content-Length": "0",
      };
      if (rawOrigin) headers["Access-Control-Allow-Origin"] = rawOrigin;
      res.writeHead(204, headers);
      res.end();
      return;
    }

    let url;
    try {
      url = new URL(req.url || "/", `http://${req.headers.host || `127.0.0.1:${actualPort}`}`);
    } catch {
      sendJson(res, 400, { error: "invalid request url" }, reqOrigin, headOnly);
      return;
    }
    if (url.pathname === "/api/settings") {
      if (method === "GET" || method === "HEAD") {
        try {
          const data = await getSettings();
          sendJson(res, 200, data, reqOrigin, headOnly);
        } catch (error) {
          sendJson(res, 500, { error: error?.message || String(error) }, reqOrigin, headOnly);
        }
        return;
      }
      if (method === "POST") {
        // Strict CSRF defense: reject any cross-origin / cross-site browser POST
        const fetchSite = String(req.headers["sec-fetch-site"] || "").toLowerCase();
        if ((rawOrigin && !reqOrigin) || (!reqOrigin && fetchSite === "cross-site")) {
          sendJson(res, 403, { error: "forbidden origin" });
          return;
        }
        if (!isJsonContentType(req.headers["content-type"])) {
          sendJson(res, 415, { error: "content-type must be application/json" }, reqOrigin);
          return;
        }
        let body;
        try {
          body = await readJsonBody(req);
        } catch (error) {
          const status = /too large/i.test(error?.message) ? 413 : 400;
          sendJson(res, status, { error: error?.message || String(error) }, reqOrigin, false, status === 413 ? { Connection: "close" } : null);
          return;
        }
        if (!body || typeof body !== "object" || Array.isArray(body)) {
          sendJson(res, 400, { error: "invalid settings payload" }, reqOrigin);
          return;
        }
        try {
          const saved = await saveSettings(body, Boolean(body.reset));
          sendJson(res, 200, saved, reqOrigin);
        } catch (error) {
          sendJson(res, 500, { error: error?.message || String(error) }, reqOrigin);
        }
        return;
      }
      sendJson(res, 405, { error: "method not allowed" }, reqOrigin, false, { Allow: "GET, HEAD, POST" });
      return;
    }
    if (url.pathname === "/api/sync") {
      if (method === "POST") {
        const fetchSite = String(req.headers["sec-fetch-site"] || "").toLowerCase();
        if ((rawOrigin && !reqOrigin) || (!reqOrigin && fetchSite === "cross-site")) {
          sendJson(res, 403, { error: "forbidden origin" });
          return;
        }
        if (!isJsonContentType(req.headers["content-type"])) {
          sendJson(res, 415, { error: "content-type must be application/json" }, reqOrigin);
          return;
        }
        let body;
        try {
          body = await readJsonBody(req);
        } catch (error) {
          const status = /too large/i.test(error?.message) ? 413 : 400;
          sendJson(res, status, { error: error?.message || String(error) }, reqOrigin, false, status === 413 ? { Connection: "close" } : null);
          return;
        }
        if (!body || typeof body !== "object" || Array.isArray(body)) {
          sendJson(res, 400, { error: "invalid sync payload" }, reqOrigin);
          return;
        }
        try {
          const data = await runDriveSync({ force: Boolean(body.force) });
          sendJson(res, 200, data, reqOrigin);
        } catch (error) {
          sendJson(res, 500, { error: error?.message || String(error) }, reqOrigin);
        }
        return;
      }
      sendJson(res, 405, { error: "method not allowed" }, reqOrigin, false, { Allow: "POST" });
      return;
    }
    if (url.pathname === "/api/quota") {
      if (method === "POST") {
        const fetchSite = String(req.headers["sec-fetch-site"] || "").toLowerCase();
        if ((rawOrigin && !reqOrigin) || (!reqOrigin && fetchSite === "cross-site")) {
          sendJson(res, 403, { error: "forbidden origin" });
          return;
        }
        if (!isJsonContentType(req.headers["content-type"])) {
          sendJson(res, 415, { error: "content-type must be application/json" }, reqOrigin);
          return;
        }
        let body;
        try {
          body = await readJsonBody(req);
        } catch (error) {
          const status = /too large/i.test(error?.message) ? 413 : 400;
          sendJson(res, status, { error: error?.message || String(error) }, reqOrigin, false, status === 413 ? { Connection: "close" } : null);
          return;
        }
        if (!body || typeof body !== "object" || Array.isArray(body)) {
          sendJson(res, 400, { error: "invalid quota payload" }, reqOrigin);
          return;
        }
        try {
          const force = Boolean(body.force);
          const activitySig = typeof body.activity_sig === "string" ? body.activity_sig.trim() : "";
          const data = await queryQuota({ force, activitySig });
          sendJson(res, 200, data, reqOrigin);
        } catch (error) {
          sendJson(res, 500, { error: error?.message || String(error) }, reqOrigin);
        }
        return;
      }
      sendJson(res, 405, { error: "method not allowed" }, reqOrigin, false, { Allow: "POST" });
      return;
    }
    if (method !== "GET" && method !== "HEAD") {
      sendJson(res, 405, { error: "method not allowed" }, reqOrigin, false, { Allow: "GET, HEAD" });
      return;
    }
    if (url.pathname === "/api/data") {
      try {
        const reconParam = url.searchParams.get("reconcile") || url.searchParams.get("include_reconcile") || "";
        const trafficParam = url.searchParams.get("traffic") || url.searchParams.get("include_traffic") || "";
        const freshParam = url.searchParams.get("fresh") || url.searchParams.get("bypass_cache") || "";
        const data = await queryReport({
          period: url.searchParams.get("period") || "default",
          start: url.searchParams.get("start") || "",
          end: url.searchParams.get("end") || "",
          source: url.searchParams.get("source") || "all",
          device: url.searchParams.get("device") || "all",
          model: url.searchParams.get("model") || "",
          q: url.searchParams.get("q") || "",
          limit: url.searchParams.get("limit") || 400,
          offset: url.searchParams.get("offset") || 0,
          includeReconcile: reconParam === "1" || reconParam === "true",
          includeTraffic: trafficParam === "1" || trafficParam === "true",
          bypassCache: freshParam === "1" || freshParam === "true",
        });
        sendJson(res, 200, data, reqOrigin, headOnly);
      } catch (error) {
        sendJson(res, 500, { error: error?.message || String(error) }, reqOrigin, headOnly);
      }
      return;
    }
    if (url.pathname === "/api/health") {
      sendJson(res, 200, { service: "antigravity-gemini-usage-magpie", ok: true, worker_alive: isWorkerAlive(workerProc) }, reqOrigin, headOnly);
      return;
    }
    if (url.pathname === "/" || url.pathname === "/index.html") {
      return sendHydratedIndex(res, url, headOnly, { pageToken });
    }
    if (url.pathname === "/app.js") {
      return sendStatic(res, path.join(STATIC, "app.js"), "text/javascript; charset=utf-8", headOnly);
    }
    if (url.pathname === "/style.css") {
      return sendStatic(res, path.join(STATIC, "style.css"), "text/css; charset=utf-8", headOnly);
    }
    if (url.pathname === "/icon.svg") {
      return sendStatic(res, PAGE_ICON, "image/svg+xml", headOnly);
    }
    sendJson(res, 404, { error: "not found" }, reqOrigin, headOnly);
  });

  server.requestTimeout = 120000;
  server.headersTimeout = 60000;
  server.keepAliveTimeout = 65000;

  await new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(port, "127.0.0.1", () => {
      server.removeListener("error", reject);
      const addr = server.address();
      if (addr && typeof addr === "object" && addr.port) {
        actualPort = addr.port;
      }
      resolve();
    });
  });

  const myGen = ++activeServerGen;
  shuttingDown = false;
  invalidateQueryCache();
  let stopped = false;
  let stopPromise = null;
  const shutdownChildren = () => {
    if (stopped) return;
    stopped = true;
    process.removeListener("exit", onProcessExit);
    if (myGen !== activeServerGen) return;
    shuttingDown = true;
    const shutdownErr = new Error("usage server is shutting down");
    shutdownErr.isShutdownError = true;
    stopWorker();
    stopQuotaProc(quotaProc, shutdownErr);
    stopSyncProc(syncProc, shutdownErr);
    quotaInflight = null;
    quotaInflightForced = false;
    quotaInflightStartedAt = 0;
    quotaInflightEpoch = 0;
    quotaInflightAbort = null;
    syncInflight = null;
    syncInflightForced = false;
    syncInflightStartedAt = 0;
    syncInflightEpoch = 0;
    syncInflightAbort = null;
    invalidateQueryCache();
  };
  const onProcessExit = () => { shutdownChildren(); };
  process.once("exit", onProcessExit);
  server.once("close", () => {
    shutdownChildren();
  });

  const stop = () => {
    if (stopPromise) return stopPromise;
    stopPromise = new Promise((resolve) => {
      shutdownChildren();
      if (!server.listening) {
        resolve();
        return;
      }
      server.close(() => resolve());
      if (typeof server.closeAllConnections === "function") {
        server.closeAllConnections();
      }
    });
    return stopPromise;
  };

  return { port: actualPort, url: `http://127.0.0.1:${actualPort}/`, server, stop };
}
