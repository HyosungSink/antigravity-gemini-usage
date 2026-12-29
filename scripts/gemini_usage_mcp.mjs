#!/usr/bin/env node

import { spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { readFileSync, statSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { StringDecoder } from "node:string_decoder";

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const REPORTER = path.join(ROOT, "skills", "antigravity-local-usage", "scripts", "gemini_usage.py");
const APP_HTML_PATH = process.env.GEMINI_USAGE_APP_HTML || path.join(ROOT, "assets", "usage-app.html");
const RESOURCE_URI = "ui://antigravity-gemini-usage/usage.html";
const SERVER_NAME = "antigravity-gemini-usage";
const PLUGIN_VERSION = (() => {
  try {
    const parsed = JSON.parse(readFileSync(path.join(ROOT, "plugin.json"), "utf8"));
    return typeof parsed?.version === "string" && parsed.version.trim() ? parsed.version.trim() : "1.1.11";
  } catch {
    return "1.1.11";
  }
})();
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

const ABS_PATH_RE = /(?:'(?:\/(?:Users|home|private|var|tmp|opt|etc|Volumes|mnt|root|srv|Library)\/|[A-Za-z]:[/\\])(?:\\.|[^'\r\n])*'?|"(?:\/(?:Users|home|private|var|tmp|opt|etc|Volumes|mnt|root|srv|Library)\/|[A-Za-z]:[/\\])(?:\\.|[^"\r\n])*"?|(?:\/(?:Users|home|private|var|tmp|opt|etc|Volumes|mnt|root|srv|Library)\/|[A-Za-z]:[/\\])[^\s:'",)]+)/g;

function sanitizeMsgPaths(value) {
  if (typeof value !== "string" || !value) return value;
  return value.replace(ABS_PATH_RE, "<path>");
}

function anonConvId(raw) {
  const s = String(raw || "").trim();
  if (!s) return "";
  return createHash("sha256").update(s).digest("hex").slice(0, 12);
}

/**
 * Minimize and anonymize model-visible `show_gemini_usage` structuredContent written to
 * LLM trajectories (app-only `get_usage_data` still supplies full local details to the UI).
 */
function sanitizeShowStructuredContent(data) {
  if (!data || typeof data !== "object") return data;
  const out = { ...data };
  if (Array.isArray(out.requests)) {
    out.requests = out.requests.map((r) => {
      if (!r || typeof r !== "object") return r;
      const { file: _dropFile, path: _dropPath, ...rest } = r;
      return { ...rest, conversation: anonConvId(rest.conversation) };
    });
  }
  if (Array.isArray(out.devices)) {
    out.devices = out.devices.map((d) => {
      if (!d || typeof d !== "object") return d;
      const { platform: _dropPlatform, ...rest } = d;
      return rest;
    });
  }
  if (out.drive_sync && typeof out.drive_sync === "object") {
    out.drive_sync = {
      ...out.drive_sync,
      folder_id: "",
      message: sanitizeMsgPaths(out.drive_sync.message || ""),
    };
  }
  if (out.quota && typeof out.quota === "object") {
    const cleanQuota = {
      ...out.quota,
      message: sanitizeMsgPaths(out.quota.message || ""),
    };
    if (typeof cleanQuota.local_message === "string") {
      cleanQuota.local_message = sanitizeMsgPaths(cleanQuota.local_message);
    }
    out.quota = cleanQuota;
  }
  return out;
}

// --- Persistent async Python worker with coalescing, bounded micro-cache & idle auto-sleep ---
const MAX_TIMEOUT_MS = 2_147_483_647;
const MAX_WORKER_LINE_BYTES = 16 * 1024 * 1024;
const MAX_MCP_STDIN_LINE_BYTES = 4 * 1024 * 1024;
function parseIdleMs(raw, defaultMs) {
  if (raw === undefined || raw === null) return defaultMs;
  const trimmed = String(raw).trim();
  if (!trimmed) return defaultMs;
  const n = Number(trimmed);
  if (!Number.isFinite(n) || n < 0) return defaultMs;
  if (n === 0) return 0;
  return Math.min(MAX_TIMEOUT_MS, Math.max(100, Math.floor(n)));
}
const WORKER_IDLE_MS = parseIdleMs(process.env.GEMINI_WORKER_IDLE_MS, 3 * 60 * 1000);
let workerProc = null;
let workerSeq = 0;
let workerIdleTimer = null;
let shuttingDown = false;
let cacheEpoch = 0;
let settingsEpoch = 0;
let settingsWritesInFlight = 0;
let settingsWriteChain = Promise.resolve();
const exitingWorkers = new Set();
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
const CACHE_TTL_MS = 1200;
const MAX_CACHE_ENTRIES = 24;
const TRAJECTORY_PAYLOAD_LIMIT_BYTES = 750 * 1024;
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
  if (settingsWritesInFlight > 0) return null;
  const entry = microCache.get(key);
  if (!entry) return null;
  if (Date.now() - entry.at >= CACHE_TTL_MS) {
    microCache.delete(key);
    return null;
  }
  return entry.data;
}

function setMicroCache(key, data) {
  if (settingsWritesInFlight > 0) return;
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

function hasPendingFor(targetProc) {
  for (const entry of pending.values()) {
    if (entry.proc === targetProc) return true;
  }
  return false;
}

function trackExitingWorker(proc) {
  if (!proc || !proc.pid || proc.exitCode !== null || proc.signalCode !== null) return;
  if (exitingWorkers.has(proc)) return;
  exitingWorkers.add(proc);
  const cleanup = () => {
    exitingWorkers.delete(proc);
    proc.removeListener("exit", cleanup);
    proc.removeListener("close", cleanup);
    proc.removeListener("error", cleanup);
  };
  proc.once("exit", cleanup);
  proc.once("close", cleanup);
  proc.once("error", cleanup);
}

function waitForProcExit(proc, budgetMs = 2000) {
  if (!proc || !proc.pid || proc.exitCode !== null || proc.signalCode !== null) {
    return Promise.resolve();
  }
  return new Promise((resolve) => {
    let done = false;
    const finish = () => {
      if (done) return;
      done = true;
      clearTimeout(t);
      proc.removeListener("exit", finish);
      proc.removeListener("close", finish);
      proc.removeListener("error", finish);
      resolve();
    };
    const t = setTimeout(finish, budgetMs);
    if (typeof t.unref === "function") t.unref();
    proc.once("exit", finish);
    proc.once("close", finish);
    proc.once("error", finish);
  });
}

function scheduleWorkerIdleCheck(delayMs = WORKER_IDLE_MS) {
  clearWorkerIdleTimer();
  if (shuttingDown || WORKER_IDLE_MS <= 0 || !isWorkerAlive(workerProc)) return;
  const waitMs = Math.max(100, Math.floor(delayMs));
  workerIdleTimer = setTimeout(() => {
    workerIdleTimer = null;
    if (shuttingDown || WORKER_IDLE_MS <= 0 || !isWorkerAlive(workerProc)) return;
    if (hasPendingFor(workerProc) || inflight.size > 0 || settingsWritesInFlight > 0) {
      scheduleWorkerIdleCheck(WORKER_IDLE_MS);
      return;
    }
    microCache.clear();
    stopWorker(workerProc, { graceful: true, reason: "idle worker sleep" });
  }, waitMs);
  if (typeof workerIdleTimer.unref === "function") workerIdleTimer.unref();
}

function terminateWorkerProc(targetProc, { graceful = false, immediate = false } = {}) {
  if (!targetProc) return;
  try {
    if (targetProc.stdin && !targetProc.stdin.destroyed) targetProc.stdin.end();
  } catch {}
  if (!targetProc.pid || targetProc.exitCode !== null || targetProc.signalCode !== null) return;
  if (immediate) {
    try { targetProc.kill("SIGKILL"); } catch {}
    return;
  }
  if (graceful) {
    const termTimer = setTimeout(() => {
      if (targetProc.exitCode === null && targetProc.signalCode === null) {
        try { targetProc.kill("SIGTERM"); } catch {}
      }
    }, 1500);
    const killTimer = setTimeout(() => {
      if (targetProc.exitCode === null && targetProc.signalCode === null) {
        try { targetProc.kill("SIGKILL"); } catch {}
      }
    }, 3000);
    if (typeof termTimer.unref === "function") termTimer.unref();
    if (typeof killTimer.unref === "function") killTimer.unref();
    targetProc.once("exit", () => {
      clearTimeout(termTimer);
      clearTimeout(killTimer);
    });
  } else {
    try { targetProc.kill("SIGTERM"); } catch {}
    const killTimer = setTimeout(() => {
      if (targetProc.exitCode === null && targetProc.signalCode === null) {
        try { targetProc.kill("SIGKILL"); } catch {}
      }
    }, 1200);
    if (typeof killTimer.unref === "function") killTimer.unref();
    targetProc.once("exit", () => clearTimeout(killTimer));
  }
}

function stopWorker(targetProc = workerProc, { graceful = false, immediate = false, reason = "" } = {}) {
  if (!targetProc) return;
  if (workerProc === targetProc) {
    clearWorkerIdleTimer();
    workerProc = null;
  }
  trackExitingWorker(targetProc);
  terminateWorkerProc(targetProc, { graceful, immediate });
  const err = new Error(
    reason || (shuttingDown ? "usage server is shutting down" : "usage worker recycled")
  );
  if (shuttingDown) err.isShutdownError = true;
  else err.isRecycledError = true;
  err.workerProc = targetProc;
  rejectPendingFor(targetProc, err);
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
  if (isWorkerAlive(workerProc)) {
    return workerProc;
  }
  if (workerProc) {
    const stale = workerProc;
    if (stale.pid && stale.exitCode === null && stale.signalCode === null) {
      stopWorker(stale, { reason: "usage worker stdin no longer writable" });
    } else {
      clearWorkerIdleTimer();
      workerProc = null;
    }
  }
  const proc = spawn("python3", [REPORTER, "--worker"], {
    cwd: ROOT,
    stdio: ["pipe", "pipe", "pipe"],
  });
  workerProc = proc;

  // Per-frame bounded Buffer 0x0a scanner (safe UTF-8 across chunks, zero multi-frame chunk false positives)
  let stdoutFrameChunks = [];
  let stdoutFrameBytes = 0;

  const handleStdoutFrame = (line) => {
    const trimmed = line.trim();
    if (!trimmed) return;
    let msg;
    try { msg = JSON.parse(trimmed); } catch {
      stopWorker(proc, { reason: "malformed JSON frame from usage worker" });
      return;
    }
    if (!msg || typeof msg !== "object" || Array.isArray(msg)) {
      stopWorker(proc, { reason: "invalid IPC frame from usage worker" });
      return;
    }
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
  };

  proc.stdout.on("data", (chunk) => {
    if (workerProc !== proc && !hasPendingFor(proc)) return;
    const buf = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk, "utf8");
    let pos = 0;
    while (pos < buf.length) {
      const nl = buf.indexOf(0x0a, pos);
      if (nl === -1) {
        const tail = pos === 0 ? buf : buf.subarray(pos);
        stdoutFrameBytes += tail.length;
        if (stdoutFrameBytes > MAX_WORKER_LINE_BYTES) {
          stdoutFrameChunks = [];
          stdoutFrameBytes = 0;
          stopWorker(proc, { reason: "usage worker response exceeded size limit" });
          return;
        }
        stdoutFrameChunks.push(tail);
        break;
      }
      const segLen = nl - pos;
      if (stdoutFrameBytes + segLen > MAX_WORKER_LINE_BYTES) {
        stdoutFrameChunks = [];
        stdoutFrameBytes = 0;
        stopWorker(proc, { reason: "usage worker response exceeded size limit" });
        return;
      }
      let frameStr;
      if (stdoutFrameChunks.length === 0) {
        frameStr = buf.toString("utf8", pos, nl);
      } else {
        if (segLen > 0) stdoutFrameChunks.push(buf.subarray(pos, nl));
        frameStr = Buffer.concat(stdoutFrameChunks, stdoutFrameBytes + segLen).toString("utf8");
      }
      stdoutFrameChunks = [];
      stdoutFrameBytes = 0;
      pos = nl + 1;
      handleStdoutFrame(frameStr);
      if (workerProc !== proc && !hasPendingFor(proc)) return;
    }
  });

  const stderrDecoder = new StringDecoder("utf8");
  let stderrBuf = "";
  proc.stderr.on("data", (chunk) => {
    stderrBuf = (stderrBuf + stderrDecoder.write(chunk)).slice(-2048);
  });

  proc.stdin.on("error", (err) => {
    err.workerProc = proc;
    if (shuttingDown) return;
    stopWorker(proc, { reason: err?.message || "usage worker stdin error" });
  });

  proc.on("error", (err) => {
    err.workerProc = proc;
    if (workerProc === proc) {
      clearWorkerIdleTimer();
      workerProc = null;
    }
    rejectPendingFor(proc, err);
  });

  proc.on("close", (code) => {
    stderrBuf = (stderrBuf + stderrDecoder.end()).slice(-2048);
    const tailOut = stdoutFrameBytes > 0
      ? Buffer.concat(stdoutFrameChunks, stdoutFrameBytes).toString("utf8")
      : "";
    stdoutFrameChunks = [];
    stdoutFrameBytes = 0;
    if (tailOut.trim() && code === 0) {
      try {
        handleStdoutFrame(tailOut);
      } catch {}
    }
    if (workerProc === proc) {
      clearWorkerIdleTimer();
      workerProc = null;
    }
    rejectPendingFor(proc, new Error(sanitizeMsgPaths((stderrBuf || `usage worker exited (${code})`).trim())));
  });

  return proc;
}

async function sendWorkerRequest(payload, timeoutMs = 30000) {
  if (!isWorkerAlive(workerProc) && exitingWorkers.size > 0 && !shuttingDown) {
    await Promise.all([...exitingWorkers].map((p) => waitForProcExit(p, 3100)));
  }
  return new Promise((resolve, reject) => {
    let proc;
    try { proc = ensureWorker(); } catch (err) { reject(err); return; }
    clearWorkerIdleTimer();
    const id = ++workerSeq;
    const settleResolve = (val) => {
      if (isWorkerAlive(workerProc) && !hasPendingFor(workerProc)) scheduleWorkerIdleCheck();
      resolve(val);
    };
    const settleReject = (err) => {
      if (isWorkerAlive(workerProc) && !hasPendingFor(workerProc)) scheduleWorkerIdleCheck();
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
  if (!err || err.isWorkerAppError || err.isShutdownError) return false;
  const failedProc = err.workerProc;
  if (!failedProc || workerProc !== failedProc) return false;
  if (
    err.timedOut ||
    failedProc.exitCode !== null ||
    failedProc.signalCode !== null ||
    failedProc.killed ||
    !failedProc.stdin ||
    failedProc.stdin.destroyed ||
    !failedProc.stdin.writable
  ) {
    return true;
  }
  return !hasPendingFor(failedProc);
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
  while (settingsWritesInFlight > 0) {
    await settingsWriteChain.catch(() => {});
  }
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
        // When period="default" resolves to a concrete period (e.g. "7d"), also cache under the resolved key
        // so immediate MCP post-hydration get_usage_data({ period: "7d", ... }) hits micro-cache in <1ms!
        if (selectedPeriod === "default" && data && typeof data.period === "string" && data.period !== "default" && ALLOWED_PERIODS.has(data.period)) {
          const resolvedStart = data.period === "custom" ? cleanDate(data.start_date || selectedStart) : selectedStart;
          const resolvedEnd = data.period === "custom" ? cleanDate(data.end_date || selectedEnd) : selectedEnd;
          const resolvedKey = JSON.stringify([
            data.period,
            resolvedStart,
            resolvedEnd,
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
          setMicroCache(resolvedKey, data);
        }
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

async function queryQuota({ force = false, activitySig = "" } = {}) {
  while (settingsWritesInFlight > 0) {
    await settingsWriteChain.catch(() => {});
  }
  if (shuttingDown) {
    const err = new Error("usage server is shutting down");
    err.isShutdownError = true;
    throw err;
  }
  const forced = Boolean(force);
  if (quotaInflight) {
    if ((!forced || quotaInflightForced) && quotaInflightEpoch === settingsEpoch) {
      return quotaInflight;
    }
    const prev = quotaInflight;
    const prevStartedAt = quotaInflightStartedAt;
    const prevEpoch = quotaInflightEpoch;
    return prev.then(
      (res) => {
        if (shuttingDown) {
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
        return queryQuota({ force: forced, activitySig });
      },
      (err) => {
        if (
          shuttingDown ||
          err?.isShutdownError ||
          err?.timedOut ||
          err?.code === "ENOENT" ||
          err?.code === "EACCES"
        ) {
          throw err;
        }
        return queryQuota({ force: forced, activitySig });
      }
    );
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

async function runDriveSync({ force = false } = {}) {
  while (settingsWritesInFlight > 0) {
    await settingsWriteChain.catch(() => {});
  }
  if (shuttingDown) {
    const err = new Error("usage server is shutting down");
    err.isShutdownError = true;
    throw err;
  }
  const forced = Boolean(force);
  if (syncInflight) {
    if ((!forced || syncInflightForced) && syncInflightEpoch === settingsEpoch) {
      return syncInflight;
    }
    const prev = syncInflight;
    const prevStartedAt = syncInflightStartedAt;
    const prevEpoch = syncInflightEpoch;
    return prev.then(
      (res) => {
        if (shuttingDown) {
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
        return runDriveSync({ force: forced });
      },
      (err) => {
        if (
          shuttingDown ||
          err?.isShutdownError ||
          err?.timedOut ||
          err?.code === "ENOENT" ||
          err?.code === "EACCES"
        ) {
          throw err;
        }
        return runDriveSync({ force: forced });
      }
    );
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
    return `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>Antigravity Gemini 用量</title></head><body style="font-family:system-ui;padding:24px">UI asset missing: ${escHtml(sanitizeMsgPaths(String(err?.message || err)))}</body></html>`;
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
    if (total.speed_error_excluded) parts.push(`异常/中断 ${total.speed_error_excluded}`);
    const detail = parts.length ? `（${parts.join(" · ")}）` : "";
    lines.push(`> 速度统计已扣除静默思考 Token，并排除 ${total.speed_e2e_excluded} 次端到端/短尾/异常请求${detail}。`);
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
      fresh: { type: "boolean", default: false, description: "Bypass short-lived microCache and force a fresh read" },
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

function compactSeries(series, targetSlots = 600) {
  if (!series || typeof series !== "object" || series.mode !== "per_request" || !Array.isArray(series.dt)) {
    return series;
  }
  const n = Number(series.count) || series.dt.length;
  if (n <= targetSlots) return series;
  const dtRaw = series.dt;
  const mRaw = Array.isArray(series.m) ? series.m : [];
  const tokRaw = Array.isArray(series.tok) ? series.tok : [];
  const costRaw = Array.isArray(series.cost) ? series.cost : [];
  const spRaw = Array.isArray(series.sp) ? series.sp : [];
  const tfRaw = Array.isArray(series.tf) ? series.tf : [];
  const durRaw = Array.isArray(series.dur) ? series.dur : [];
  const chRaw = Array.isArray(series.ch) ? series.ch : [];
  const rcRaw = Array.isArray(series.rc) ? series.rc : null;

  const tsArr = new Float64Array(n);
  let curMs = Number(series.t0) || 0;
  for (let i = 0; i < n; i += 1) {
    curMs += Number(dtRaw[i]) || 0;
    tsArr[i] = curMs;
  }
  const tMin = tsArr[0];
  const tMax = tsArr[n - 1];
  const spanMs = Math.max(1, tMax - tMin);
  const slotMs = spanMs / Math.max(1, targetSlots);

  const buckets = new Map();
  let rawCountTotal = 0;
  for (let i = 0; i < n; i += 1) {
    const ts = tsArr[i];
    const mi = Number(mRaw[i]) || 0;
    const rc = rcRaw ? Math.max(1, Number(rcRaw[i]) || 1) : 1;
    rawCountTotal += rc;
    const slot = Math.min(targetSlots - 1, Math.max(0, Math.floor((ts - tMin) / slotMs)));
    const key = `${slot}:${mi}`;
    let b = buckets.get(key);
    if (!b) {
      b = {
        ts, m: mi, rc: 0, tok: 0,
        cost: 0, costKnown: 0,
        spSum: 0, spW: 0,
        tfSum: 0, tfW: 0,
        durSum: 0, durW: 0,
        chSum: 0, chW: 0,
      };
      buckets.set(key, b);
    }
    if (ts > b.ts) b.ts = ts;
    b.rc += rc;
    const tokV = Number(tokRaw[i]) || 0;
    b.tok += tokV;
    const cV = Number(costRaw[i]);
    if (Number.isFinite(cV) && cV >= 0) {
      b.cost += cV;
      b.costKnown += rc;
    }
    const spV = Number(spRaw[i]);
    if (Number.isFinite(spV) && spV > 0) { b.spSum += spV * rc; b.spW += rc; }
    const tfV = Number(tfRaw[i]);
    if (Number.isFinite(tfV) && tfV > 0) { b.tfSum += tfV * rc; b.tfW += rc; }
    const durV = Number(durRaw[i]);
    if (Number.isFinite(durV) && durV > 0) { b.durSum += durV * rc; b.durW += rc; }
    const chV = Number(chRaw[i]);
    if (Number.isFinite(chV) && chV >= 0) {
      const w = Math.max(1, tokV);
      b.chSum += chV * w;
      b.chW += w;
    }
  }

  const ordered = [...buckets.values()].sort((a, b) => (a.ts - b.ts) || (a.m - b.m));
  const outT0 = ordered.length ? Math.round(ordered[0].ts) : 0;
  let prevMs = outT0;
  const out = {
    mode: "per_request",
    bucketed: true,
    target_slots: targetSlots,
    raw_count: Number(series.raw_count) || rawCountTotal,
    models: Array.isArray(series.models) ? series.models : [],
    t0: outT0,
    count: ordered.length,
    dt: [], m: [], tok: [], cost: [], sp: [], tf: [], dur: [], ch: [], rc: [],
  };
  for (const b of ordered) {
    const ms = Math.round(b.ts);
    const delta = Math.max(0, ms - prevMs);
    prevMs += delta;
    out.dt.push(delta);
    out.m.push(b.m);
    out.tok.push(Math.round(b.tok));
    out.cost.push(b.costKnown > 0 ? Math.round(b.cost) : -1);
    out.sp.push(b.spW > 0 ? Math.round(b.spSum / b.spW) : 0);
    out.tf.push(b.tfW > 0 ? Math.round(b.tfSum / b.tfW) : 0);
    out.dur.push(b.durW > 0 ? Math.round(b.durSum / b.durW) : 0);
    out.ch.push(b.chW > 0 ? Math.round(b.chSum / b.chW) : -1);
    out.rc.push(b.rc);
  }
  return out;
}

const uiResource = {
  uri: RESOURCE_URI,
  name: "Gemini usage dashboard",
  mimeType: "text/html;profile=mcp-app",
  _meta: { ui: { prefersBorder: false } },
};

async function handle(message) {
  if (!message || typeof message !== "object") return;
  if (message.method === "notifications/initialized") {
    return;
  }
  if (message.method === "initialize") {
    // Also preload HTML into memory right away
    loadAppHtml();
    send(result(message.id, {
      protocolVersion: "2025-06-18",
      capabilities: { tools: {}, resources: {} },
      serverInfo: { name: SERVER_NAME, version: PLUGIN_VERSION },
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
        const safeData = sanitizeShowStructuredContent(data);
        let structured = safeData;
        let payload = {
          content: [{ type: "text", text: mdText }],
          structuredContent: structured,
          _meta: { ui: { resourceUri: RESOURCE_URI } },
        };
        let encoded = `${JSON.stringify(result(message.id, payload))}\n`;
        if (Buffer.byteLength(encoded, "utf8") > TRAJECTORY_PAYLOAD_LIMIT_BYTES) {
          structured = { ...safeData, requests: (safeData.requests || []).slice(0, 50) };
          payload.structuredContent = structured;
          encoded = `${JSON.stringify(result(message.id, payload))}\n`;
          if (Buffer.byteLength(encoded, "utf8") > TRAJECTORY_PAYLOAD_LIMIT_BYTES) {
            const compactRecon = safeData.reconciliation && !safeData.reconciliation.omitted && Array.isArray(safeData.reconciliation.series)
              ? {
                  ...safeData.reconciliation,
                  series: safeData.reconciliation.series.map(({ intervals: _dropIv, ...s }) => ({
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
              : safeData.reconciliation;
            const compactDriveSync = safeData.drive_sync && safeData.drive_sync.traffic && !safeData.drive_sync.traffic.omitted
              ? {
                  ...safeData.drive_sync,
                  traffic: {
                    ...safeData.drive_sync.traffic,
                    recent: Array.isArray(safeData.drive_sync.traffic.recent)
                      ? safeData.drive_sync.traffic.recent.slice(0, 5).map(({ files: _dropF, ...ev }) => ev)
                      : [],
                  },
                }
              : safeData.drive_sync;
            structured = {
              ...safeData,
              series: compactSeries(safeData.series, 600),
              requests: (safeData.requests || []).slice(0, 15),
              reconciliation: compactRecon,
              drive_sync: compactDriveSync,
            };
            payload.structuredContent = structured;
            encoded = `${JSON.stringify(result(message.id, payload))}\n`;
          }
          if (Buffer.byteLength(encoded, "utf8") > TRAJECTORY_PAYLOAD_LIMIT_BYTES) {
            structured = {
              ...structured,
              series: compactSeries(structured.series, 250),
              requests: [],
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
        const reqOffset = Number(args.offset || 0) || 0;
        const reqModel = args.model || "";
        const reqQ = args.q || "";
        const data = await queryUsage({
          period: args.period || "default",
          start: args.start || "",
          end: args.end || "",
          source: args.source || "all",
          device: args.device || "all",
          model: reqModel,
          q: reqQ,
          limit: args.limit || 250,
          offset: reqOffset,
          ensurePageFit: reqOffset === 0 && !reqModel && !reqQ,
          includeReconcile: Boolean(args.include_reconcile),
          includeTraffic: Boolean(args.include_traffic),
          bypassCache: Boolean(args.fresh),
        });
        send(result(message.id, {
          content: [{ type: "text", text: JSON.stringify({ ok: true, requests: data.totals?.requests || 0 }) }],
          structuredContent: data,
        }));
        return;
      }
      if (name === appSettingsTool.name) {
        // Increment fence synchronously BEFORE microtask queue so same-chunk reads cannot hit stale cache or overtake write
        settingsWritesInFlight += 1;
        settingsEpoch += 1;
        invalidateQueryCache();
        const runSave = settingsWriteChain
          .catch(() => {})
          .then(async () => {
            try {
              return await sendWorkerWithRetry({
                cmd: "save_settings",
                settings: args,
                reset: Boolean(args.reset),
              });
            } finally {
              settingsWritesInFlight = Math.max(0, settingsWritesInFlight - 1);
              settingsEpoch += 1;
              invalidateQueryCache();
            }
          });
        settingsWriteChain = runSave.catch(() => {});
        const saved = await runSave;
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
        content: [{ type: "text", text: sanitizeMsgPaths(String(err?.message || err)) }],
      }));
    }
    return;
  }
  if (message.id !== undefined) {
    send(error(message.id, -32601, `method not found: ${message.method}`));
  }
}

// Per-frame bounded Buffer 0x0a stdin framing (zero UTF-8 corruption on drop, zero multi-frame chunk false positives)
let stdinFrameChunks = [];
let stdinFrameBytes = 0;
let stdinSkippingLine = false;
const activeHandlers = new Set();

const dispatchMcpLine = (line) => {
  const trimmed = line.trim();
  if (!trimmed) return;
  let parsed;
  try {
    parsed = JSON.parse(trimmed);
  } catch (e) {
    process.stderr.write(`${e?.stack || e}\n`);
    return;
  }
  const p = Promise.resolve()
    .then(() => handle(parsed))
    .catch((e) => {
      process.stderr.write(`${e?.stack || e}\n`);
    })
    .finally(() => {
      activeHandlers.delete(p);
    });
  activeHandlers.add(p);
};

process.stdin.on("data", (chunk) => {
  const buf = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk, "utf8");
  let pos = 0;
  while (pos < buf.length) {
    if (stdinSkippingLine) {
      const nlIdx = buf.indexOf(0x0a, pos);
      if (nlIdx === -1) return;
      stdinSkippingLine = false;
      stdinFrameChunks = [];
      stdinFrameBytes = 0;
      pos = nlIdx + 1;
      continue;
    }
    const nl = buf.indexOf(0x0a, pos);
    if (nl === -1) {
      const tail = pos === 0 ? buf : buf.subarray(pos);
      stdinFrameBytes += tail.length;
      if (stdinFrameBytes > MAX_MCP_STDIN_LINE_BYTES) {
        stdinFrameChunks = [];
        stdinFrameBytes = 0;
        stdinSkippingLine = true;
        process.stderr.write("MCP stdin line exceeded size limit; dropped\n");
        break;
      }
      stdinFrameChunks.push(tail);
      break;
    }
    const segLen = nl - pos;
    if (stdinFrameBytes + segLen > MAX_MCP_STDIN_LINE_BYTES) {
      stdinFrameChunks = [];
      stdinFrameBytes = 0;
      process.stderr.write("MCP stdin line exceeded size limit; dropped\n");
      pos = nl + 1;
      continue;
    }
    let frameStr;
    if (stdinFrameChunks.length === 0) {
      frameStr = buf.toString("utf8", pos, nl);
    } else {
      if (segLen > 0) stdinFrameChunks.push(buf.subarray(pos, nl));
      frameStr = Buffer.concat(stdinFrameChunks, stdinFrameBytes + segLen).toString("utf8");
    }
    stdinFrameChunks = [];
    stdinFrameBytes = 0;
    pos = nl + 1;
    dispatchMcpLine(frameStr);
  }
});

function shutdownAll({ immediate = false } = {}) {
  shuttingDown = true;
  const shutdownErr = new Error("usage server is shutting down");
  shutdownErr.isShutdownError = true;
  stopWorker(workerProc, { immediate });
  for (const p of [...exitingWorkers]) {
    terminateWorkerProc(p, { immediate });
  }
  stopQuotaProc(quotaProc, shutdownErr);
  stopSyncProc(syncProc, shutdownErr);
}

let stdinEnded = false;
process.stdin.on("end", () => {
  stdinEnded = true;
  const tail = !stdinSkippingLine && stdinFrameBytes > 0
    ? Buffer.concat(stdinFrameChunks, stdinFrameBytes).toString("utf8")
    : "";
  stdinFrameChunks = [];
  stdinFrameBytes = 0;
  if (tail.trim()) dispatchMcpLine(tail);
  if (activeHandlers.size > 0) {
    let drainTimer = null;
    Promise.race([
      Promise.allSettled([...activeHandlers]),
      new Promise((resolve) => {
        drainTimer = setTimeout(resolve, 5000);
        if (typeof drainTimer.unref === "function") drainTimer.unref();
      }),
    ]).finally(() => {
      if (drainTimer) clearTimeout(drainTimer);
      shutdownAll();
    });
  } else {
    shutdownAll();
  }
});
process.stdin.on("close", () => {
  if (!stdinEnded) shutdownAll();
});
process.stdout.on("error", (err) => {
  if (err && (err.code === "EPIPE" || err.code === "ERR_STREAM_DESTROYED")) {
    shutdownAll();
    process.exit(0);
  }
});
process.on("SIGTERM", () => { shutdownAll(); process.exit(0); });
process.on("SIGINT", () => { shutdownAll(); process.exit(0); });
process.on("exit", () => shutdownAll({ immediate: true }));

// Preload lightweight HTML shell only; spawn Python worker lazily on first tool call
loadAppHtml();
