import { createUsageDashboard } from "./dashboard.js";

const pageToken = typeof window.__PAGE_TOKEN__ === "string" ? window.__PAGE_TOKEN__ : "";
if ("__PAGE_TOKEN__" in window) {
  try { delete window.__PAGE_TOKEN__; } catch {}
}
const authHeaders = (extra = {}) => (pageToken ? { ...extra, "X-Page-Token": pageToken } : extra);
let reloadingForToken = false;
function maybeReloadForStaleToken(res, body) {
  if (res.status === 401 && body && body.reload_required) {
    if (!reloadingForToken) {
      reloadingForToken = true;
      try { location.reload(); } catch {}
    }
    return true;
  }
  return false;
}

const params = new URLSearchParams(location.search);
const lang = params.get("lang") || navigator.language || "zh";
const themeParam = params.get("theme");
const periodParam = params.get("period") || "";
const sourceParam = params.get("source") || "all";
const deviceParam = params.get("device") || "all";
const startParam = params.get("start") || "";
const endParam = params.get("end") || "";
const modelParam = params.get("model") || "";
const qParam = params.get("q") || "";

const mount = document.getElementById("app");
const dashboard = createUsageDashboard(mount, {
  initialLang: lang,
  initialTheme: themeParam === "dark" || themeParam === "light" ? themeParam : null,
  initialPeriod: startParam || endParam ? "custom" : (["1h", "today", "7d", "30d", "all", "custom"].includes(periodParam) ? periodParam : "default"),
  initialSource: ["all", "app", "cli"].includes(sourceParam) ? sourceParam : "all",
  initialDevice: deviceParam || "all",
  initialStart: startParam,
  initialEnd: endParam,
  initialModel: modelParam,
  initialSearch: qParam,
  defaultLimit: 400,
  showThemeToggle: true,
  fetchData: async ({ period, start, end, source, device, limit, offset, model, q, includeReconcile = false, includeTraffic = false, bypassCache = false, signal = undefined }) => {
    const qs = new URLSearchParams({
      period: period || "default",
      limit: String(limit || 400),
    });
    if (offset && offset > 0) qs.set("offset", String(offset));
    if (start) qs.set("start", start);
    if (end) qs.set("end", end);
    if (source && source !== "all") qs.set("source", source);
    if (device && device !== "all") qs.set("device", device);
    if (model) qs.set("model", model);
    if (q) qs.set("q", q);
    if (includeReconcile) qs.set("reconcile", "1");
    if (includeTraffic) qs.set("traffic", "1");
    if (bypassCache) qs.set("fresh", "1");
    const reqUrl = `api/data?${qs.toString()}`;
    const reqInit = { cache: "no-store", headers: authHeaders() };
    if (signal) reqInit.signal = signal;
    let res;
    try {
      res = await fetch(reqUrl, reqInit);
    } catch (netErr) {
      if (signal?.aborted || netErr?.name === "AbortError") throw netErr;
      const msg = String(netErr && netErr.message ? netErr.message : netErr);
      if (/load failed|failed to fetch|networkerror|fetch failed/i.test(msg)) {
        await new Promise((r) => setTimeout(r, 600));
        if (signal?.aborted) throw netErr;
        res = await fetch(reqUrl, reqInit);
      } else {
        throw netErr;
      }
    }
    if (!res.ok) {
      let detail = `HTTP ${res.status}`;
      try {
        const body = await res.json();
        if (maybeReloadForStaleToken(res, body)) return new Promise(() => {});
        if (body && body.error) detail = body.error;
      } catch {}
      throw new Error(detail);
    }
    return res.json();
  },
  saveSettings: async (patch) => {
    const res = await fetch("api/settings", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify(patch),
    });
    if (!res.ok) {
      let detail = `HTTP ${res.status}`;
      try {
        const body = await res.json();
        if (maybeReloadForStaleToken(res, body)) return new Promise(() => {});
        if (body && body.error) detail = body.error;
      } catch {}
      throw new Error(detail);
    }
    return res.json();
  },
  fetchQuota: async ({ force = false, activitySig = "" } = {}) => {
    const res = await fetch("api/quota", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ force: Boolean(force), activity_sig: activitySig || "" }),
    });
    if (!res.ok) {
      let detail = `HTTP ${res.status}`;
      try {
        const body = await res.json();
        if (maybeReloadForStaleToken(res, body)) return new Promise(() => {});
        if (body && body.error) detail = body.error;
      } catch {}
      throw new Error(detail);
    }
    return res.json();
  },
  syncDrive: async ({ force = false } = {}) => {
    const res = await fetch("api/sync", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ force: Boolean(force) }),
    });
    if (!res.ok) {
      let detail = `HTTP ${res.status}`;
      try {
        const body = await res.json();
        if (maybeReloadForStaleToken(res, body)) return new Promise(() => {});
        if (body && body.error) detail = body.error;
      } catch {}
      throw new Error(detail);
    }
    return res.json();
  },
});

if (window.__BOOT_DATA__ && window.__BOOT_DATA__.totals) {
  dashboard.setData(window.__BOOT_DATA__, window.__BOOT_MS__ || 1);
  delete window.__BOOT_DATA__;
} else {
  void dashboard.refresh({ keepScroll: false });
}
