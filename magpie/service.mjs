import { createServer } from "node:http";
import { readFileSync, statSync } from "node:fs";
import { spawn } from "node:child_process";
import path from "node:path";
import readline from "node:readline";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPORTER = path.join(HERE, "scripts", "gemini_usage.py");
const STATIC = path.join(HERE, "static");
const PAGE_ICON = path.join(HERE, "page", "icon.svg");
const ALLOWED_PERIODS = new Set(["today", "7d", "30d", "all", "custom"]);
const ALLOWED_SOURCES = new Set(["all", "app", "cli"]);
const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

function cleanDate(value) {
  return typeof value === "string" && DATE_RE.test(value.trim()) ? value.trim() : "";
}

// --- Persistent async Python worker (Node & Bun compatible) ---
let workerProc = null;
let workerSeq = 0;
const pending = new Map();
const inflight = new Map();
const microCache = new Map();
const CACHE_TTL_MS = 1000;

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

async function queryReport({ period = "7d", start = "", end = "", source = "all", limit = 400, model = "", q = "" } = {}) {
  const selectedStart = cleanDate(start);
  const selectedEnd = cleanDate(end);
  const selectedPeriod = selectedStart || selectedEnd ? "custom" : (ALLOWED_PERIODS.has(period) ? period : "7d");
  const selectedSource = ALLOWED_SOURCES.has(source) ? source : "all";
  const numLimit = Number(limit);
  const selectedLimit = Number.isFinite(numLimit) && numLimit > 0 ? Math.min(5000, Math.floor(numLimit)) : 400;
  const selectedModel = typeof model === "string" ? model.trim() : "";
  const selectedQ = typeof q === "string" ? q.trim() : "";
  const key = `${selectedPeriod}:${selectedStart}:${selectedEnd}:${selectedSource}:${selectedLimit}:${selectedModel}:${selectedQ}`;

  const cached = microCache.get(key);
  if (cached && Date.now() - cached.at < CACHE_TTL_MS) {
    return cached.data;
  }
  const existing = inflight.get(key);
  if (existing) return existing;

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

// --- Static asset memory cache (mtime-checked) ---
const staticCache = new Map();

function readCachedFile(filePath) {
  const st = statSync(filePath);
  const prev = staticCache.get(filePath);
  if (prev && prev.mtimeMs === st.mtimeMs) return prev.body;
  const body = readFileSync(filePath);
  staticCache.set(filePath, { mtimeMs: st.mtimeMs, body });
  return body;
}

function sendJson(res, status, value) {
  const body = JSON.stringify(value);
  res.writeHead(status, {
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": "no-store",
    "Access-Control-Allow-Origin": "*",
    "Content-Length": Buffer.byteLength(body),
  });
  res.end(body);
}

function sendStatic(res, filePath, type) {
  try {
    const body = readCachedFile(filePath);
    res.writeHead(200, {
      "Content-Type": type,
      "Cache-Control": "no-cache",
      "Content-Length": body.length,
    });
    res.end(body);
  } catch {
    sendJson(res, 404, { error: "not found" });
  }
}

async function sendHydratedIndex(res, url) {
  try {
    const css = readCachedFile(path.join(STATIC, "style.css")).toString("utf8").replace(/<\/style>/gi, "<\\/style>");
    const js = readCachedFile(path.join(STATIC, "app.js")).toString("utf8").replace(/<\/script>/gi, "<\\/script>");
    const period = url.searchParams.get("period") || "7d";
    const start = url.searchParams.get("start") || "";
    const end = url.searchParams.get("end") || "";
    const source = url.searchParams.get("source") || "all";
    const limit = url.searchParams.get("limit") || 400;
    const t0 = Date.now();
    // Wait up to 220ms for live worker data so initial render happens in 1 single HTTP roundtrip (0 waterfall!)
    let bootData = null;
    try {
      bootData = await Promise.race([
        queryReport({ period, start, end, source, limit }),
        new Promise((resolve) => setTimeout(() => resolve(null), 220)),
      ]);
    } catch {}
    const bootMs = Math.max(1, Date.now() - t0);
    const bootScript = bootData
      ? `<script>window.__BOOT_DATA__=${JSON.stringify(bootData).replace(/<\//g, "<\\/")};window.__BOOT_MS__=${bootMs};</script>`
      : "";
    const html = `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Antigravity Gemini 用量</title><link rel="icon" href="icon.svg" type="image/svg+xml"><style>${css}</style></head><body><div id="app"></div>${bootScript}<script>${js}</script></body></html>`;
    const buf = Buffer.from(html, "utf8");
    res.writeHead(200, {
      "Content-Type": "text/html; charset=utf-8",
      "Cache-Control": "no-store",
      "Content-Length": buf.length,
    });
    res.end(buf);
  } catch {
    sendStatic(res, path.join(STATIC, "index.html"), "text/html; charset=utf-8");
  }
}

export async function startServer({ port = 3498 } = {}) {
  // Start warming cache immediately in background while binding HTTP port
  setImmediate(() => {
    void queryReport({ period: "7d", source: "all", limit: 400 }).catch(() => {});
  });

  const server = createServer(async (req, res) => {
    const url = new URL(req.url || "/", `http://${req.headers.host || "127.0.0.1"}`);
    if (url.pathname === "/api/data") {
      try {
        const data = await queryReport({
          period: url.searchParams.get("period") || "7d",
          start: url.searchParams.get("start") || "",
          end: url.searchParams.get("end") || "",
          source: url.searchParams.get("source") || "all",
          model: url.searchParams.get("model") || "",
          q: url.searchParams.get("q") || "",
          limit: url.searchParams.get("limit") || 400,
        });
        sendJson(res, 200, data);
      } catch (error) {
        sendJson(res, 500, { error: error?.message || String(error) });
      }
      return;
    }
    if (url.pathname === "/api/health") {
      sendJson(res, 200, { service: "antigravity-gemini-usage-magpie", ok: true });
      return;
    }
    if (url.pathname === "/" || url.pathname === "/index.html") {
      return sendHydratedIndex(res, url);
    }
    if (url.pathname === "/app.js") {
      return sendStatic(res, path.join(STATIC, "app.js"), "text/javascript; charset=utf-8");
    }
    if (url.pathname === "/style.css") {
      return sendStatic(res, path.join(STATIC, "style.css"), "text/css; charset=utf-8");
    }
    if (url.pathname === "/icon.svg") {
      return sendStatic(res, PAGE_ICON, "image/svg+xml");
    }
    sendJson(res, 404, { error: "not found" });
  });

  server.on("close", () => { stopWorker(); });
  process.once("exit", () => { stopWorker(); });

  await new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(port, "127.0.0.1", () => {
      server.removeListener("error", reject);
      resolve();
    });
  });

  return { port, url: `http://127.0.0.1:${port}/` };
}
