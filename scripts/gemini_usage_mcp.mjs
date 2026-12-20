#!/usr/bin/env node

import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import path from "node:path";
import readline from "node:readline";

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const REPORTER = path.join(ROOT, "skills", "antigravity-local-usage", "scripts", "gemini_usage.py");
const RESOURCE_URI = "ui://antigravity-gemini-usage/usage.html";
const SERVER_NAME = "antigravity-gemini-usage";

function runReporter(period = "7d") {
  const allowed = new Set(["today", "7d", "30d", "all"]);
  const selected = allowed.has(period) ? period : "7d";
  const result = spawnSync("python3", [REPORTER, "--period", selected, "--json"], {
    cwd: ROOT,
    encoding: "utf8",
    maxBuffer: 8 * 1024 * 1024,
  });
  if (result.error) throw result.error;
  if (result.status !== 0) throw new Error((result.stderr || "usage reporter failed").trim());
  return JSON.parse(result.stdout);
}

function escape(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[char]);
}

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
  const lines = [
    "## Antigravity Gemini 本地用量",
    "",
    `范围：\`${data.period}\` · 更新时间：\`${data.generated_at}\``,
    "",
    "| 请求 | 总 Token | 输入 | 输出 | 缓存命中率 | 估算费用 |",
    "| ---: | ---: | ---: | ---: | ---: | ---: |",
    `| ${total.requests || 0} | ${compact(total.tokens)} | ${compact(total.input)} | ${compact(total.output)} | ${percent(total.cache_hit)} | ${money(total.cost)} |`,
    "",
    "### 按模型",
    "",
    "| 模型 | 请求 | Token | 缓存命中率 | 估算费用 |",
    "| --- | ---: | ---: | ---: | ---: |",
  ];
  for (const item of data.models || []) lines.push(`| ${item.model} | ${item.requests} | ${compact(item.tokens)} | ${percent(item.cache_hit)} | ${money(item.cost)} |`);
  lines.push("", "> 费用是本地估算，Google 服务端剩余额度没有被查询。");
  if (data.side_question_duplicates) lines.push(`> 已移除 ${data.side_question_duplicates} 条与主会话重合的 Side question 请求。`);
  return lines.join("\n");
}

function renderHtml(data) {
  const total = data.totals || {};
  const cards = [
    ["请求", total.requests || 0], ["总 Token", compact(total.tokens)], ["输入", compact(total.input)],
    ["输出", compact(total.output)], ["缓存命中率", percent(total.cache_hit)], ["估算费用", money(total.cost)],
  ];
  const models = (data.models || []).map((item) => `<tr><td><b>${escape(item.model)}</b></td><td>${item.requests}</td><td>${escape(compact(item.tokens))}</td><td>${escape(percent(item.cache_hit))}</td><td>${escape(money(item.cost))}</td></tr>`).join("");
  const days = (data.days || []).map((item) => `<tr><td>${escape(item.day)}</td><td>${item.requests}</td><td>${escape(compact(item.tokens))}</td></tr>`).join("");
  const requests = (data.requests || []).slice(0, 100).map((item) => {
    const input = item.input + item.cache_read + item.cache_write;
    const denominator = item.input + item.cache_read;
    const hit = denominator ? item.cache_read / denominator : 0;
    const time = new Date(item.time).toLocaleString("zh-CN", { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit" });
    const duration = item.duration_ms ? `${(item.duration_ms / 1000).toFixed(1)}s` : "—";
    const ttft = item.ttft_ms ? `${(item.ttft_ms / 1000).toFixed(1)}s` : "—";
    const speed = item.speed ? `${Math.round(item.speed)} tok/s` : "—";
    return `<tr><td>${escape(time)}</td><td><b>${escape(item.model)}</b></td><td>${escape(compact(input))}</td><td>${escape(compact(item.output))}</td><td>${escape(percent(hit))}</td><td>${ttft}</td><td>${duration}</td><td>${speed}</td></tr>`;
  }).join("");
  const duplicateNote = data.side_question_duplicates ? `已移除 ${data.side_question_duplicates} 条与主会话重合的 Side question 请求。` : "";
  return `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Antigravity Gemini 用量</title><style>
  :root{color-scheme:light dark;--bg:#f7f8fc;--panel:#fff;--text:#20232d;--muted:#72798a;--line:#e5e8f0;--accent:#4f46e5}*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:13px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC",sans-serif}.wrap{padding:24px;max-width:1100px;margin:auto}.eyebrow{color:var(--accent);font-size:10px;font-weight:700;letter-spacing:.14em}h1{margin:4px 0;font-size:24px}p{color:var(--muted)}.cards{display:grid;grid-template-columns:repeat(6,1fr);gap:10px;margin:18px 0}.card,.panel{background:var(--panel);border:1px solid var(--line);border-radius:12px}.card{padding:12px}.label{color:var(--muted);font-size:11px}.value{font-size:21px;font-weight:700;margin-top:5px}.panel{padding:15px;margin-top:12px}h2{font-size:15px;margin:0 0 10px}.table{overflow:auto}table{border-collapse:collapse;width:100%;min-width:650px}th,td{text-align:right;padding:8px;border-bottom:1px solid var(--line);white-space:nowrap}th:first-child,td:first-child,th:nth-child(2),td:nth-child(2){text-align:left}th{font-size:10px;color:var(--muted)}footer{color:var(--muted);font-size:11px;margin-top:14px}@media(max-width:750px){.cards{grid-template-columns:repeat(3,1fr)}}@media(max-width:450px){.cards{grid-template-columns:repeat(2,1fr)}}
  </style></head><body><main class="wrap"><div class="eyebrow">LOCAL ONLY</div><h1>Antigravity Gemini 本地用量</h1><p>范围：${escape(data.period)} · 更新时间：${escape(data.generated_at)}</p><section class="cards">${cards.map(([label,value]) => `<div class="card"><div class="label">${escape(label)}</div><div class="value">${escape(value)}</div></div>`).join("")}</section><section class="panel"><h2>按模型</h2><div class="table"><table><thead><tr><th>模型</th><th>请求</th><th>Token</th><th>缓存命中率</th><th>估算费用</th></tr></thead><tbody>${models || '<tr><td colspan="5">暂无记录</td></tr>'}</tbody></table></div></section><section class="panel"><h2>每日用量</h2><div class="table"><table><thead><tr><th>日期</th><th>请求</th><th>Token</th></tr></thead><tbody>${days}</tbody></table></div></section><section class="panel"><h2>最近请求</h2><div class="table"><table><thead><tr><th>时间</th><th>模型</th><th>输入（含缓存）</th><th>输出</th><th>缓存命中率</th><th>首字</th><th>耗时</th><th>速度</th></tr></thead><tbody>${requests || '<tr><td colspan="8">暂无记录</td></tr>'}</tbody></table></div></section><footer>数据来自本机 Antigravity 会话文件。Google 服务端剩余额度没有被查询。${duplicateNote ? ` ${escape(duplicateNote)}` : ""}</footer></main></body></html>`;
}

function result(id, value) { return { jsonrpc: "2.0", id, result: value }; }
function error(id, code, message) { return { jsonrpc: "2.0", id, error: { code, message } }; }
function send(message) { process.stdout.write(`${JSON.stringify(message)}\n`); }

const tool = {
  name: "show_gemini_usage",
  description: "Show read-only local Antigravity Gemini usage in text and an interactive side-panel/full-page view.",
  inputSchema: { type: "object", properties: { period: { type: "string", enum: ["today", "7d", "30d", "all"], default: "7d" } } },
  _meta: {
    ui: { resourceUri: RESOURCE_URI },
    "com.google.antigravity/ui": { entrypoints: [{ type: "aux_pane", title: "Gemini 用量" }, { type: "global", title: "Gemini 用量" }] },
  },
};

async function handle(message) {
  if (message.method === "notifications/initialized") return;
  if (message.method === "initialize") {
    send(result(message.id, { protocolVersion: "2025-06-18", capabilities: { tools: {}, resources: {} }, serverInfo: { name: SERVER_NAME, version: "1.0.0" } }));
    return;
  }
  if (message.method === "ping") { send(result(message.id, {})); return; }
  if (message.method === "tools/list") { send(result(message.id, { tools: [tool] })); return; }
  if (message.method === "resources/list") {
    send(result(message.id, { resources: [{ uri: RESOURCE_URI, name: "Gemini usage dashboard", mimeType: "text/html;profile=mcp-app" }] }));
    return;
  }
  if (message.method === "resources/read") {
    const data = runReporter(new URL(message.params?.uri || RESOURCE_URI).searchParams.get("period") || "7d");
    send(result(message.id, { contents: [{ uri: RESOURCE_URI, mimeType: "text/html;profile=mcp-app", text: renderHtml(data) }] }));
    return;
  }
  if (message.method === "tools/call") {
    if (message.params?.name !== tool.name) { send(error(message.id, -32602, "unknown tool")); return; }
    const data = runReporter(message.params?.arguments?.period || "7d");
    send(result(message.id, { content: [{ type: "text", text: reportMarkdown(data) }], structuredContent: data, _meta: { ui: { resourceUri: RESOURCE_URI } } }));
    return;
  }
  if (message.id !== undefined) send(error(message.id, -32601, `method not found: ${message.method}`));
}

const input = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
input.on("line", (line) => {
  if (!line.trim()) return;
  try { void handle(JSON.parse(line)); } catch (e) { process.stderr.write(`${e?.stack || e}\n`); }
});
