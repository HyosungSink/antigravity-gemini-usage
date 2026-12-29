import {
  App,
  applyDocumentTheme,
  applyHostStyleVariables,
} from "@modelcontextprotocol/ext-apps";
import { createUsageDashboard } from "./dashboard.js";

const mount = document.getElementById("app");
const inIframe = typeof window !== "undefined" && window.parent && window.parent !== window;

function applyHostContext(ctx, dashboard) {
  if (!ctx) return;
  if (ctx.theme) {
    applyDocumentTheme(ctx.theme);
    document.documentElement.setAttribute("data-theme", ctx.theme === "dark" ? "dark" : "light");
  }
  if (ctx.styles && ctx.styles.variables) {
    applyHostStyleVariables(ctx.styles.variables);
  }
  if (ctx.locale && dashboard) {
    dashboard.setLang(ctx.locale);
  }
  if (dashboard && dashboard.redrawChart) {
    requestAnimationFrame(() => dashboard.redrawChart());
  }
}

async function boot() {
  if (!inIframe && window.__INITIAL_DATA__) {
    const dashboard = createUsageDashboard(mount, {
      initialLang: window.__INITIAL_LANG__ || "zh",
      initialTheme: window.__INITIAL_THEME__ || null,
      showThemeToggle: true,
      fetchData: async () => window.__INITIAL_DATA__,
      saveSettings: async (patch) => patch,
    });
    dashboard.setData(window.__INITIAL_DATA__, 4);
    return;
  }

  const appVersion = typeof __APP_VERSION__ === "string" ? __APP_VERSION__ : "1.1.11";
  const app = new App({ name: "antigravity-gemini-usage", version: appVersion }, {});
  let receivedInput = false;
  let receivedResult = false;
  let isConnected = false;
  let connectPromise = null;
  const bootStart = performance.now();

  const dashboard = createUsageDashboard(mount, {
    initialLang: navigator.language || "zh",
    initialPeriod: "default",
    defaultLimit: 250,
    showThemeToggle: false,
    fetchData: async ({ period, start, end, source, device, limit, offset, model, q, includeReconcile = false, includeTraffic = false, bypassCache = false }) => {
      const args = { period, limit };
      if (offset && offset > 0) args.offset = offset;
      if (start) args.start = start;
      if (end) args.end = end;
      if (source && source !== "all") args.source = source;
      if (device && device !== "all") args.device = device;
      if (model) args.model = model;
      if (q) args.q = q;
      if (includeReconcile) args.include_reconcile = true;
      if (includeTraffic) args.include_traffic = true;
      if (bypassCache) args.fresh = true;
      const res = await app.callServerTool({
        name: "get_usage_data",
        arguments: args,
      });
      if (res && res.isError) {
        const msg = (res.content && res.content[0] && res.content[0].text) || "Failed to load usage data";
        throw new Error(msg);
      }
      if (res && res.structuredContent && res.structuredContent.totals && Array.isArray(res.structuredContent.requests)) {
        return res.structuredContent;
      }
      if (res && res.content && res.content[0] && res.content[0].text) {
        let parsed = null;
        try { parsed = JSON.parse(res.content[0].text); } catch {}
        if (parsed && typeof parsed === "object" && parsed.totals && Array.isArray(parsed.requests)) {
          return parsed;
        }
      }
      throw new Error("Incomplete response from usage server");
    },
    saveSettings: async (patch) => {
      const res = await app.callServerTool({
        name: "save_settings",
        arguments: patch,
      });
      if (res && res.isError) {
        const msg = (res.content && res.content[0] && res.content[0].text) || "Failed to save settings";
        throw new Error(msg);
      }
      if (res && res.structuredContent) {
        return res.structuredContent;
      }
      if (res && res.content && res.content[0] && res.content[0].text) {
        try {
          const parsed = JSON.parse(res.content[0].text);
          if (parsed && typeof parsed === "object") return parsed;
        } catch {}
      }
      return patch;
    },
    fetchQuota: async ({ force = false, activitySig = "" } = {}) => {
      const args = {};
      if (force) args.force = true;
      if (activitySig) args.activity_sig = activitySig;
      const res = await app.callServerTool({
        name: "get_quota",
        arguments: args,
      });
      if (res && res.isError) {
        const msg = (res.content && res.content[0] && res.content[0].text) || "Failed to load server quota";
        throw new Error(msg);
      }
      if (res && res.structuredContent) {
        return res.structuredContent;
      }
      if (res && res.content && res.content[0] && res.content[0].text) {
        try {
          const parsed = JSON.parse(res.content[0].text);
          if (parsed && typeof parsed === "object") return parsed;
        } catch {}
      }
      return null;
    },
    syncDrive: async ({ force = false } = {}) => {
      const args = {};
      if (force) args.force = true;
      const res = await app.callServerTool({
        name: "sync_drive",
        arguments: args,
      });
      if (res && res.isError) {
        const msg = (res.content && res.content[0] && res.content[0].text) || "Failed to sync Google Drive";
        throw new Error(msg);
      }
      if (res && res.structuredContent) {
        return res.structuredContent;
      }
      if (res && res.content && res.content[0] && res.content[0].text) {
        try {
          const parsed = JSON.parse(res.content[0].text);
          if (parsed && typeof parsed === "object") return parsed;
        } catch {}
      }
      return null;
    },
  });

  // Register ALL handlers BEFORE connect() so no host notification is missed.
  app.ontoolinput = (payload) => {
    receivedInput = true;
    const args = payload && typeof payload === "object" ? payload.arguments : null;
    if (args && typeof args === "object") {
      const st = dashboard.getState();
      st.period = "default";
      st.source = "all";
      st.device = "all";
      st.customStart = "";
      st.customEnd = "";
      st.rangeOpen = false;
      st.selectedSeries = null;
      st.selectedDay = null;
      st.search = "";
      st.page = 1;
      st.fetchOffset = 0;
      st.expandedKey = null;
      if (args.period) st.period = args.period;
      if (args.source) st.source = args.source;
      if (args.device) st.device = args.device;
      if (args.start) st.customStart = args.start;
      if (args.end) st.customEnd = args.end;
      if (args.start || args.end) {
        st.period = "custom";
        st.rangeOpen = true;
      }
    }
    if (!dashboard.getState().data) {
      dashboard.renderSkeleton();
    }
  };

  const runAfterConnect = (fn) => {
    if (isConnected) {
      fn();
      return;
    }
    if (connectPromise) {
      connectPromise.then(() => { if (isConnected) fn(); }, () => {});
    }
  };

  app.ontoolresult = (result) => {
    receivedResult = true;
    const elapsed = Math.max(1, Math.round(performance.now() - bootStart));
    if (result && result.structuredContent && result.structuredContent.totals) {
      dashboard.setData(result.structuredContent, elapsed);
      // Wait for connect() before calling app-only `get_usage_data` so silent hydration never rejects pre-connect,
      // and pass retryWhenReady so hydration auto-fires once visible/idle even if auto_refresh_sec === 0.
      runAfterConnect(() => {
        void dashboard.refresh({ silent: true, keepScroll: true, ignoreAutoOff: true, retryWhenReady: true });
      });
      return;
    }
    // Fallback if trajectory result omitted structuredContent (e.g. >1 MiB)
    runAfterConnect(() => { void dashboard.refresh(); });
  };

  app.ontoolcancelled = () => {
    if (!dashboard.getState().data) {
      runAfterConnect(() => { void dashboard.refresh(); });
    }
  };

  app.onhostcontextchanged = (ctx) => {
    applyHostContext(ctx, dashboard);
  };

  dashboard.renderSkeleton();

  try {
    connectPromise = app.connect();
    await connectPromise;
    isConnected = true;
    applyHostContext(app.getHostContext(), dashboard);

    // If opened directly without an incoming tool call, fetch immediately after a tiny grace window;
    // when a tool call is already in flight, wait 5s before fallback so cold worker wakes don't duplicate work.
    setTimeout(() => {
      if (!receivedResult && !receivedInput) {
        void dashboard.refresh();
      } else if (!receivedResult) {
        setTimeout(() => {
          if (!receivedResult) void dashboard.refresh();
        }, 5000);
      }
    }, 160);
  } catch (err) {
    // Non-host fallback for local preview
    if (window.__INITIAL_DATA__) {
      dashboard.setData(window.__INITIAL_DATA__, 1);
    } else {
      mount.textContent = "";
      const shell = document.createElement("div");
      shell.className = "shell";
      const banner = document.createElement("div");
      banner.className = "error-banner";
      const msg = document.createElement("span");
      msg.textContent = String(err?.message || err);
      banner.appendChild(msg);
      shell.appendChild(banner);
      mount.appendChild(shell);
    }
  }
}

void boot();
