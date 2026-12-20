import { createServer } from "node:http";
import { readFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPORTER = path.join(HERE, "scripts", "gemini_usage.py");
const STATIC = path.join(HERE, "static");

function report(period) {
  const allowed = new Set(["today", "7d", "30d", "all"]);
  const selected = allowed.has(period) ? period : "7d";
  const result = spawnSync("python3", [REPORTER, "--period", selected, "--json"], { encoding: "utf8", maxBuffer: 8 * 1024 * 1024 });
  if (result.error) throw result.error;
  if (result.status !== 0) throw new Error(result.stderr || "usage reporter failed");
  return JSON.parse(result.stdout);
}

function sendJson(res, status, value) {
  const body = JSON.stringify(value);
  res.writeHead(status, { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store", "Access-Control-Allow-Origin": "*", "Content-Length": Buffer.byteLength(body) });
  res.end(body);
}

function sendStatic(res, file, type) {
  try {
    const body = readFileSync(path.join(STATIC, file));
    res.writeHead(200, { "Content-Type": type, "Cache-Control": "no-store", "Content-Length": body.length });
    res.end(body);
  } catch { sendJson(res, 404, { error: "not found" }); }
}

export async function startServer({ port = 3498 } = {}) {
  const server = createServer((req, res) => {
    const url = new URL(req.url || "/", `http://${req.headers.host || "127.0.0.1"}`);
    if (url.pathname === "/api/data") {
      try { sendJson(res, 200, report(url.searchParams.get("period") || "7d")); }
      catch (error) { sendJson(res, 500, { error: error?.message || String(error) }); }
      return;
    }
    if (url.pathname === "/api/health") { sendJson(res, 200, { service: "antigravity-gemini-usage-magpie", ok: true }); return; }
    if (url.pathname === "/" || url.pathname === "/index.html") return sendStatic(res, "index.html", "text/html; charset=utf-8");
    if (url.pathname === "/app.js") return sendStatic(res, "app.js", "text/javascript; charset=utf-8");
    if (url.pathname === "/style.css") return sendStatic(res, "style.css", "text/css; charset=utf-8");
    if (url.pathname === "/icon.svg") return sendStatic(res, "icon.svg", "image/svg+xml");
    sendJson(res, 404, { error: "not found" });
  });
  await new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(port, "127.0.0.1", () => { server.removeListener("error", reject); resolve(); });
  });
  return { port, url: `http://127.0.0.1:${port}/` };
}
