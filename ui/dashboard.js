// Shared Antigravity Gemini Usage Dashboard Renderer (Antigravity MCP App + Magpie)

const FIXED_COLORS = {
  "gemini-4-neon": "#d81b60",
  "gemini-4-hydrogen": "#0d9488",
  "gemini-4-helium": "#7c3aed",
  "gemini-4-carbon": "#2563eb",
  "gemini-4-argon": "#ea580c",
  "gemini-4-argon-trial": "#f59e0b",
  "gemini-flash-worker-agy": "#0891b2",
  "gemini-pro-orchestrator-g1-pro": "#6366f1",
  "Antigravity": "#4f46e5",
  "Antigravity Insiders": "#7c3aed",
  "Antigravity CLI": "#0d9488",
  "Antigravity ACP": "#ea580c",
};

const PALETTE = [
  "#d81b60",
  "#0d9488",
  "#7c3aed",
  "#2563eb",
  "#ea580c",
  "#0891b2",
  "#16a34a",
  "#db2777",
  "#d97706",
  "#64748b",
];

const I18N = {
  zh: {
    title: "Antigravity Gemini 本地用量",
    localOnly: "仅本地数据",
    updatedAt: (t, ms) => `更新于 ${t}${ms != null ? ` · ${ms}ms` : ""}`,
    loading: "正在读取本地会话…",
    refresh: "刷新",
    periods: { today: "今天", "7d": "近 7 天", "30d": "近 30 天", all: "全部", custom: "自定义" },
    rangeStart: "起始日期",
    rangeEnd: "结束日期",
    rangeApply: "应用范围",
    rangeToToday: "至今",
    rangeBounds: (minD, maxD) => `本地记录：${minD} ~ ${maxD}`,
    kpi: {
      tokens: "Token",
      requests: "请求",
      cost: "估算费用",
      cacheHit: "缓存命中率",
      speed: "输出速度",
      input: "输入",
      output: "输出",
      cache: "缓存",
      sessions: (n) => `${n} 个会话`,
      activeDays: (n) => `活跃 ${n} 天`,
      unpriced: (n) => `${n} 次调用未计价`,
      allPriced: "按公开价目本地估算",
      cacheDetail: (r, d) => `命中 ${r} / 输入 ${d}`,
      timedCount: (n) => `${n} 次计时`,
      avgTtft: (s) => `首字平均 ${s}`,
      tokPerSec: "token/秒",
    },
    metrics: {
      tokens: "Token",
      cost: "费用",
      requests: "请求",
      speed: "速度",
      ttft_ms: "首字耗时",
    },
    chartBar: "柱状图",
    chartArea: "面积折线图",
    heatmapTitle: "用量热力图",
    heatmapSub: (days) => `最近 8 周的每日用量 · 活跃 ${days} 天`,
    heatmapHint: "点击有记录的日期可筛选下方明细",
    hmTotal: "近 8 周总量",
    hmAvg: "活跃日均",
    hmPeak: "单日峰值",
    hmActive: "活跃天数",
    hmActiveSub: (a, total) => `占比 ${Math.round((a / total) * 100)}%`,
    hmPeakHint: "点击筛选当日",
    less: "少",
    more: "多",
    weekdays: ["周一", "", "周三", "", "周五", "", "周日"],
    months: ["1月", "2月", "3月", "4月", "5月", "6月", "7月", "8月", "9月", "10月", "11月", "12月"],
    searchPlaceholder: "搜索模型、强度或会话 ID…",
    clearFilter: "清除筛选",
    cols: {
      time: "时间",
      agent: "Agent",
      model: "实际模型",
      input: "输入（含缓存）",
      output: "输出",
      cacheHit: "缓存命中率",
      cost: "估算费用",
      ttft: "首字耗时",
      duration: "总耗时",
      speed: "输出速度",
    },
    detail: {
      fullTime: "完整时间",
      conversation: "会话 ID",
      step: "Step 序号",
      rawModel: "请求模型",
      effort: "推理强度",
      uncachedIn: "未缓存输入",
      cacheRead: "缓存读取",
      cacheWrite: "缓存写入",
      decodeTime: "解码耗时",
    },
    loadMore: (rem) => `显示更多（还有 ${rem} 条）`,
    noData: "当前筛选条件下暂无记录",
    noChartData: "该时间范围内暂无数据",
    summaryLine: (reqs, inp, out, cw, cr) =>
      `${reqs} 个请求 · 输入 ${inp} · 输出 ${out} · 缓存写入 ${cw} · 缓存读取 ${cr}`,
    breakdownMeta: (req, cost, speed, ttft, hit, share) =>
      `${req} 个请求${cost ? ` · ${cost}` : ""}${speed ? ` · ${speed}` : ""}${ttft ? ` · 首字 ${ttft}` : ""} · 命中率 ${hit} · ${share}`,
    footerNote: (files) => `只读解析本机 ${files} 个 Antigravity 会话文件 · 费用为本地估算，未查询 Google 服务端剩余额度`,
    dedupNote: (n) => `已去重 ${n} 条 Side question 请求`,
    totalLabel: "合计",
    secUnit: "秒",
    retry: "重试",
    themeToggle: "切换明暗主题",
  },
  en: {
    title: "Antigravity Gemini Usage",
    localOnly: "Local only",
    updatedAt: (t, ms) => `Updated ${t}${ms != null ? ` · ${ms}ms` : ""}`,
    loading: "Reading local sessions…",
    refresh: "Refresh",
    periods: { today: "Today", "7d": "7D", "30d": "30D", all: "All", custom: "Custom" },
    rangeStart: "From",
    rangeEnd: "To",
    rangeApply: "Apply",
    rangeToToday: "To Today",
    rangeBounds: (minD, maxD) => `Local history: ${minD} ~ ${maxD}`,
    kpi: {
      tokens: "Tokens",
      requests: "Requests",
      cost: "Est. Cost",
      cacheHit: "Cache Hit Rate",
      speed: "Output Speed",
      input: "In",
      output: "Out",
      cache: "Cache",
      sessions: (n) => `${n} sessions`,
      activeDays: (n) => `${n} active days`,
      unpriced: (n) => `${n} unpriced calls`,
      allPriced: "Local list-price estimate",
      cacheDetail: (r, d) => `${r} hit / ${d} input`,
      timedCount: (n) => `${n} timed`,
      avgTtft: (s) => `avg TTFT ${s}`,
      tokPerSec: "tok/s",
    },
    metrics: {
      tokens: "Tokens",
      cost: "Cost",
      requests: "Requests",
      speed: "Speed",
      ttft_ms: "TTFT",
    },
    chartBar: "Bar chart",
    chartArea: "Area chart",
    heatmapTitle: "Activity Heatmap",
    heatmapSub: (days) => `Daily usage over the past 8 weeks · ${days} active days`,
    heatmapHint: "Click any active day to filter requests below",
    hmTotal: "8-Week Total",
    hmAvg: "Active Daily Avg",
    hmPeak: "Peak Day",
    hmActive: "Active Days",
    hmActiveSub: (a, total) => `${Math.round((a / total) * 100)}% of days`,
    hmPeakHint: "Click to filter",
    less: "Less",
    more: "More",
    weekdays: ["Mon", "", "Wed", "", "Fri", "", "Sun"],
    months: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
    searchPlaceholder: "Filter model, effort, or session…",
    clearFilter: "Clear",
    cols: {
      time: "Time",
      agent: "Agent",
      model: "Served Model",
      input: "Input (incl. cache)",
      output: "Output",
      cacheHit: "Cache Hit",
      cost: "Est. Cost",
      ttft: "TTFT",
      duration: "Duration",
      speed: "Speed",
    },
    detail: {
      fullTime: "Timestamp",
      conversation: "Conversation ID",
      step: "Step Index",
      rawModel: "Requested Model",
      effort: "Effort",
      uncachedIn: "Uncached Input",
      cacheRead: "Cache Read",
      cacheWrite: "Cache Write",
      decodeTime: "Decode Time",
    },
    loadMore: (rem) => `Load more (${rem} remaining)`,
    noData: "No matching requests",
    noChartData: "No usage data in this period",
    summaryLine: (reqs, inp, out, cw, cr) =>
      `${reqs} requests · In ${inp} · Out ${out} · Cache write ${cw} · Cache read ${cr}`,
    breakdownMeta: (req, cost, speed, ttft, hit, share) =>
      `${req} reqs${cost ? ` · ${cost}` : ""}${speed ? ` · ${speed}` : ""}${ttft ? ` · TTFT ${ttft}` : ""} · Hit ${hit} · ${share}`,
    footerNote: (files) => `Read-only from ${files} local Antigravity transcripts · Cost is estimated; server quota is never queried`,
    dedupNote: (n) => `${n} duplicate Side question calls removed`,
    totalLabel: "Total",
    secUnit: "s",
    retry: "Retry",
    themeToggle: "Toggle light/dark theme",
  },
};

function esc(v) {
  return String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function hashColor(name) {
  if (FIXED_COLORS[name]) return FIXED_COLORS[name];
  let h = 0;
  for (let i = 0; i < name.length; i++) h = (h * 31 + name.charCodeAt(i)) >>> 0;
  return PALETTE[h % PALETTE.length];
}

function compact(v) {
  const n = Number(v) || 0;
  if (n >= 1e9) return `${(n / 1e9).toFixed(n >= 1e10 ? 0 : 1).replace(/\.0$/, "")}B`;
  if (n >= 1e6) return `${(n / 1e6).toFixed(n >= 1e8 ? 0 : 1).replace(/\.0$/, "")}M`;
  if (n >= 1e3) return `${(n / 1e3).toFixed(n >= 1e5 ? 0 : 1).replace(/\.0$/, "")}K`;
  return String(Math.round(n));
}

function money(v, compactMode = false) {
  const n = Number(v) || 0;
  if (compactMode) {
    if (n >= 100) return `$${n.toFixed(1)}`;
    if (n >= 1) return `$${n.toFixed(2)}`;
    return `$${n.toFixed(3)}`;
  }
  if (n >= 100) return `$${n.toFixed(2)}`;
  if (n >= 1) return `$${n.toFixed(2)}`;
  return `$${n.toFixed(3)}`;
}

function pct(v, digits = 2) {
  return `${((Number(v) || 0) * 100).toFixed(digits)}%`;
}

function fmtSec(ms, lang) {
  if (!ms || ms <= 0) return "—";
  const s = ms / 1000;
  const val = s >= 10 ? s.toFixed(0) : s.toFixed(1);
  return lang === "zh" ? `${val} 秒` : `${val}s`;
}

function fmtSpeed(sp, lang) {
  if (!sp || sp <= 0) return "—";
  return `${Math.round(sp)} ${lang === "zh" ? "token/秒" : "tok/s"}`;
}

function formatMetricVal(metric, value, lang) {
  const n = Number(value) || 0;
  if (metric === "tokens") return compact(n);
  if (metric === "cost") return money(n, true);
  if (metric === "requests") return String(Math.round(n));
  if (metric === "speed") return n > 0 ? `${Math.round(n)} ${lang === "zh" ? "tok/s" : "tok/s"}` : "0";
  if (metric === "ttft_ms") return n > 0 ? `${(n / 1000).toFixed(1)}s` : "0s";
  return String(n);
}

function niceScaleMax(rawMax) {
  if (!rawMax || rawMax <= 0) return 4;
  const exp = Math.floor(Math.log10(rawMax));
  const base = Math.pow(10, exp);
  const norm = rawMax / base;
  let step;
  if (norm <= 1) step = 1;
  else if (norm <= 2) step = 2;
  else if (norm <= 2.5) step = 2.5;
  else if (norm <= 4) step = 4;
  else if (norm <= 5) step = 5;
  else if (norm <= 8) step = 8;
  else step = 10;
  return step * base;
}

/** Fritsch-Carlson monotone cubic spline SVG path (never overshoots below baseline). */
function monotonePath(pts, baselineY, topY) {
  const n = pts.length;
  if (n === 0) return "";
  if (n === 1) return `M ${pts[0].x.toFixed(1)} ${pts[0].y.toFixed(1)}`;
  const dx = new Array(n - 1);
  const m = new Array(n - 1);
  for (let i = 0; i < n - 1; i++) {
    dx[i] = pts[i + 1].x - pts[i].x || 1;
    m[i] = (pts[i + 1].y - pts[i].y) / dx[i];
  }
  const t = new Array(n);
  t[0] = m[0];
  t[n - 1] = m[n - 2];
  for (let i = 1; i < n - 1; i++) {
    if (m[i - 1] * m[i] <= 0) {
      t[i] = 0;
    } else {
      const w1 = 2 * dx[i] + dx[i - 1];
      const w2 = dx[i] + 2 * dx[i - 1];
      t[i] = (w1 + w2) / (w1 / m[i - 1] + w2 / m[i]);
    }
  }
  for (let i = 0; i < n - 1; i++) {
    if (Math.abs(m[i]) < 1e-9) {
      t[i] = 0;
      t[i + 1] = 0;
    } else {
      const a = t[i] / m[i];
      const b = t[i + 1] / m[i];
      const h = Math.hypot(a, b);
      if (h > 3) {
        const s = 3 / h;
        t[i] = s * a * m[i];
        t[i + 1] = s * b * m[i];
      }
    }
  }
  const clampY = (y) => Math.max(topY, Math.min(baselineY, y));
  let d = `M ${pts[0].x.toFixed(1)} ${pts[0].y.toFixed(1)}`;
  for (let i = 0; i < n - 1; i++) {
    const h = dx[i] / 3;
    const x1 = pts[i].x + h;
    const y1 = clampY(pts[i].y + t[i] * h);
    const x2 = pts[i + 1].x - h;
    const y2 = clampY(pts[i + 1].y - t[i + 1] * h);
    d += ` C ${x1.toFixed(1)} ${y1.toFixed(1)}, ${x2.toFixed(1)} ${y2.toFixed(1)}, ${pts[i + 1].x.toFixed(1)} ${pts[i + 1].y.toFixed(1)}`;
  }
  return d;
}

const ICONS = {
  brand: `<svg width="17" height="17" viewBox="0 0 128 128" fill="none"><path d="M23 90l30-38c10-12 21-18 34-18h18" stroke="currentColor" stroke-width="13" stroke-linecap="round"/><path d="M96 90 65 52" stroke="#f59553" stroke-width="13" stroke-linecap="round"/><circle cx="32" cy="90" r="11" fill="currentColor"/><circle cx="96" cy="90" r="11" fill="#f59553"/></svg>`,
  refresh: `<svg width="13.5" height="13.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><polyline points="21 3 21 9 15 9"/></svg>`,
  bar: `<svg width="14" height="14" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><line x1="5" y1="16" x2="5" y2="10"/><line x1="10" y1="16" x2="10" y2="5"/><line x1="15" y1="16" x2="15" y2="8"/></svg>`,
  area: `<svg width="14" height="14" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 14 7.5 9.5 11.5 12 17 5.5"/></svg>`,
  search: `<svg class="search-icon" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round"><circle cx="11" cy="11" r="7.5"/><line x1="16.65" y1="16.65" x2="21" y2="21"/></svg>`,
  sun: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="4.5"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"/></svg>`,
  moon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>`,
  calendar: `<svg width="12.5" height="12.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="18" rx="3"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>`,
  agyMark: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none"><path d="M4.5 19L11 5.5c.4-.8 1.6-.8 2 0L19.5 19" stroke="#4f6ef7" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/><path d="M8 14.5c2.2-1.8 5.8-1.8 8 0" stroke="#7c3aed" stroke-width="2.2" stroke-linecap="round"/></svg>`,
  cliMark: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#0d9488" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="5 8 10 12 5 16"/><line x1="12" y1="16" x2="19" y2="16"/></svg>`,
};

export function createUsageDashboard(mount, adapter) {
  const initialLang = (adapter.initialLang || (navigator.language || "zh")).toLowerCase().startsWith("zh") ? "zh" : "en";

  const state = {
    lang: initialLang,
    period: adapter.initialPeriod || "7d",
    customStart: adapter.initialStart || "",
    customEnd: adapter.initialEnd || "",
    rangeOpen: adapter.initialPeriod === "custom",
    metric: "tokens",
    chartType: "area",
    heatmapMetric: "tokens",
    selectedSeries: null,
    selectedDay: null,
    search: "",
    visibleLimit: 50,
    fetchLimit: adapter.defaultLimit || 250,
    expandedKey: null,
    data: null,
    loading: false,
    error: null,
    lastLatencyMs: null,
    themeOverride: adapter.initialTheme || null,
  };

  if (state.themeOverride === "dark" || state.themeOverride === "light") {
    document.documentElement.setAttribute("data-theme", state.themeOverride);
  }

  let fetchSeq = 0;
  let tooltipEl = null;
  let chartStageEl = null;
  let resizeObserver = null;
  let chartRenderTimer = null;

  const t = () => I18N[state.lang] || I18N.zh;

  function ensureTooltip() {
    if (!tooltipEl) {
      tooltipEl = document.createElement("div");
      tooltipEl.className = "floating-tip";
      document.body.appendChild(tooltipEl);
    }
    return tooltipEl;
  }

  function showTooltip(html, clientX, clientY) {
    const tip = ensureTooltip();
    tip.innerHTML = html;
    tip.classList.add("visible");
    const rect = tip.getBoundingClientRect();
    const pad = 12;
    let left = clientX + 14;
    let top = clientY - 12;
    if (left + rect.width + pad > window.innerWidth) left = clientX - rect.width - 14;
    if (top + rect.height + pad > window.innerHeight) top = window.innerHeight - rect.height - pad;
    if (left < pad) left = pad;
    if (top < pad) top = pad;
    tip.style.left = `${left}px`;
    tip.style.top = `${top}px`;
  }

  function hideTooltip() {
    if (tooltipEl) tooltipEl.classList.remove("visible");
  }

  function formatUpdatedTime(iso) {
    if (!iso) return "";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    return d.toLocaleTimeString(state.lang === "zh" ? "zh-CN" : "en-US", {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hour12: false,
    });
  }

  function formatReqTime(iso) {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(iso || "");
    const hh = String(d.getHours()).padStart(2, "0");
    const mm = String(d.getMinutes()).padStart(2, "0");
    const ss = String(d.getSeconds()).padStart(2, "0");
    const singleDay = state.period === "today" || (state.period === "custom" && state.data && state.data.start_date === state.data.end_date);
    if (singleDay) return `${hh}:${mm}:${ss}`;
    const mo = String(d.getMonth() + 1).padStart(2, "0");
    const da = String(d.getDate()).padStart(2, "0");
    return `${mo}-${da} ${hh}:${mm}:${ss}`;
  }

  function isDarkActive() {
    const attr = document.documentElement.getAttribute("data-theme");
    if (attr === "dark") return true;
    if (attr === "light") return false;
    return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  }

  function toggleTheme() {
    const next = isDarkActive() ? "light" : "dark";
    state.themeOverride = next;
    document.documentElement.setAttribute("data-theme", next);
    render();
  }

  async function refresh({ keepScroll = true } = {}) {
    const seq = ++fetchSeq;
    state.loading = true;
    state.error = null;
    updateLoadingIndicator();
    const start = performance.now();
    try {
      const data = await adapter.fetchData({
        period: state.period,
        start: state.period === "custom" ? state.customStart : "",
        end: state.period === "custom" ? state.customEnd : "",
        limit: state.fetchLimit,
      });
      if (seq !== fetchSeq) return;
      state.data = data;
      if (data.period === "custom") {
        if (data.start_date) state.customStart = data.start_date;
        if (data.end_date) state.customEnd = data.end_date;
      }
      state.lastLatencyMs = Math.max(1, Math.round(performance.now() - start));
      state.loading = false;
      state.error = null;
      const scrollY = keepScroll ? window.scrollY : 0;
      render();
      if (keepScroll && scrollY > 0) window.scrollTo(0, scrollY);
    } catch (err) {
      if (seq !== fetchSeq) return;
      state.loading = false;
      state.error = err?.message || String(err);
      render();
    }
  }

  function setData(data, latencyMs = null) {
    if (!data) return;
    fetchSeq++;
    state.data = data;
    if (data.period) state.period = data.period;
    if (data.period === "custom") {
      if (data.start_date) state.customStart = data.start_date;
      if (data.end_date) state.customEnd = data.end_date;
      state.rangeOpen = true;
    }
    state.loading = false;
    state.error = null;
    if (latencyMs != null) state.lastLatencyMs = latencyMs;
    render();
  }

  function setLang(lang) {
    const next = String(lang || "").toLowerCase().startsWith("zh") ? "zh" : "en";
    if (next !== state.lang) {
      state.lang = next;
      render();
    }
  }

  function updateLoadingIndicator() {
    const btn = mount.querySelector("[data-action='refresh']");
    if (btn) btn.classList.toggle("spinning", state.loading);
    if (!state.data && state.loading) {
      renderSkeleton();
    }
  }

  function renderSkeleton() {
    const tr = t();
    mount.innerHTML = `
      <div class="shell">
        <header class="topbar">
          <div class="brand">
            <div class="brand-icon" style="color:var(--accent)">${ICONS.brand}</div>
            <div class="brand-meta">
              <div class="brand-title-row">
                <h1 class="brand-title">${esc(tr.title)}</h1>
                <span class="local-badge"><span class="local-dot"></span>${esc(tr.localOnly)}</span>
              </div>
              <div class="brand-sub">${esc(tr.loading)}</div>
            </div>
          </div>
        </header>
        <div class="skeleton-wrap">
          <div class="skel" style="height:106px"></div>
          <div class="skel" style="height:336px"></div>
          <div class="skel" style="height:175px"></div>
          <div class="skel" style="height:240px"></div>
        </div>
      </div>`;
  }

  function getActiveItems(data) {
    return (data.models || []).map((item) => ({
      ...item,
      key: item.model,
    }));
  }

  function getItemMetricValue(item, metric) {
    if (metric === "tokens") return item.tokens || 0;
    if (metric === "cost") return item.cost || 0;
    if (metric === "requests") return item.requests || 0;
    if (metric === "speed") return item.avg_speed || 0;
    if (metric === "ttft_ms") return item.avg_ttft_ms || 0;
    return 0;
  }

  function renderKpiStrip(data) {
    const tr = t();
    const tot = data.totals || {};
    const totalTok = tot.tokens || 0;
    const inp = tot.input || 0;
    const out = tot.output || 0;
    const cr = tot.cache_read || 0;
    const cw = tot.cache_write || 0;
    const cacheAll = cr + cw;

    const pIn = totalTok ? (inp / totalTok) * 100 : 0;
    const pOut = totalTok ? (out / totalTok) * 100 : 0;
    const pCache = totalTok ? (cacheAll / totalTok) * 100 : 0;

    const costUnknown = tot.cost_unknown || 0;
    const costText = `${money(tot.cost || 0)}${costUnknown > 0 ? "+" : ""}`;
    const costSub = costUnknown > 0 ? tr.kpi.unpriced(costUnknown) : tr.kpi.allPriced;

    const hitPct = (tot.cache_hit || 0) * 100;
    const hitDen = inp + cr;

    const speedNum = tot.avg_speed ? Math.round(tot.avg_speed) : 0;
    const speedDisplay = speedNum
      ? `${speedNum}<span class="unit">${esc(tr.kpi.tokPerSec)}</span>`
      : "—";
    const speedSubParts = [];
    if (tot.speed_count) speedSubParts.push(tr.kpi.timedCount(tot.speed_count));
    if (tot.avg_ttft_ms) speedSubParts.push(tr.kpi.avgTtft(fmtSec(tot.avg_ttft_ms, state.lang)));

    const reqSubParts = [];
    if (tot.conversations != null) reqSubParts.push(tr.kpi.sessions(tot.conversations));
    if (tot.active_days != null) reqSubParts.push(tr.kpi.activeDays(tot.active_days));

    return `
      <section class="card kpi-strip">
        <div class="kpi-cell">
          <div class="kpi-label">${esc(tr.kpi.tokens)}</div>
          <div class="kpi-value">${esc(compact(totalTok))}</div>
          <div class="kpi-bar" title="${esc(`${tr.kpi.input} ${compact(inp)} · ${tr.kpi.output} ${compact(out)} · ${tr.kpi.cache} ${compact(cacheAll)}`)}">
            <div class="kpi-bar-seg" style="width:${pIn.toFixed(1)}%;background:#6366f1"></div>
            <div class="kpi-bar-seg" style="width:${pOut.toFixed(1)}%;background:#f59e0b"></div>
            <div class="kpi-bar-seg" style="width:${pCache.toFixed(1)}%;background:#10b981"></div>
          </div>
          <div class="kpi-sub">${esc(tr.kpi.input)} ${esc(compact(inp))} · ${esc(tr.kpi.output)} ${esc(compact(out))} · ${esc(tr.kpi.cache)} ${esc(compact(cacheAll))}</div>
        </div>
        <div class="kpi-cell">
          <div class="kpi-label">${esc(tr.kpi.requests)}</div>
          <div class="kpi-value">${esc(String(tot.requests || 0))}</div>
          <div class="kpi-sub">${esc(reqSubParts.join(" · ") || "—")}</div>
        </div>
        <div class="kpi-cell">
          <div class="kpi-label">${esc(tr.kpi.cost)}</div>
          <div class="kpi-value money">${esc(costText)}</div>
          <div class="kpi-sub">${esc(costSub)}</div>
        </div>
        <div class="kpi-cell">
          <div class="kpi-label">${esc(tr.kpi.cacheHit)}</div>
          <div class="kpi-value">${esc(pct(tot.cache_hit || 0))}</div>
          <div class="kpi-bar">
            <div class="kpi-bar-fill" style="width:${Math.min(100, Math.max(0, hitPct)).toFixed(1)}%;background:linear-gradient(90deg,#10b981,#059669)"></div>
          </div>
          <div class="kpi-sub">${esc(tr.kpi.cacheDetail(compact(cr), compact(hitDen)))}</div>
        </div>
        <div class="kpi-cell">
          <div class="kpi-label">${esc(tr.kpi.speed)}</div>
          <div class="kpi-value">${speedDisplay}</div>
          <div class="kpi-sub">${esc(speedSubParts.join(" · ") || "—")}</div>
        </div>
      </section>`;
  }

  function renderAnalyticsCard(data) {
    const tr = t();
    const items = getActiveItems(data);
    const metric = state.metric;

    const sortedItems = [...items].sort((a, b) => getItemMetricValue(b, metric) - getItemMetricValue(a, metric));
    const maxVal = sortedItems.reduce((acc, it) => Math.max(acc, getItemMetricValue(it, metric)), 0);

    const metricKeys = ["tokens", "cost", "requests", "speed", "ttft_ms"];
    const metricTabsHtml = metricKeys
      .map(
        (k) =>
          `<button class="seg-btn${metric === k ? " active" : ""}" data-metric="${k}">${esc(tr.metrics[k])}</button>`
      )
      .join("");

    const breakdownHtml = sortedItems.length
      ? sortedItems
          .map((item) => {
            const color = hashColor(item.key);
            const val = getItemMetricValue(item, metric);
            const ratio = maxVal > 0 ? Math.max(2, (val / maxVal) * 100) : 0;
            const isSelected = state.selectedSeries === item.key;
            const isDimmed = state.selectedSeries && !isSelected;
            const sharePct = `${Math.round((item.share || 0) * 100)}%`;
            const costPart = item.cost_known > 0 ? `${money(item.cost, true)}${item.cost_unknown ? "+" : ""}` : "";
            const speedPart = item.avg_speed > 0 ? fmtSpeed(item.avg_speed, state.lang) : "";
            const ttftPart = item.avg_ttft_ms > 0 ? fmtSec(item.avg_ttft_ms, state.lang) : "";
            const metaText = tr.breakdownMeta(
              item.requests,
              costPart,
              speedPart,
              ttftPart,
              pct(item.cache_hit, 1),
              sharePct
            );
            return `
              <button class="breakdown-item${isSelected ? " selected" : ""}${isDimmed ? " dimmed" : ""}" data-series="${esc(item.key)}">
                <div class="breakdown-head">
                  <div class="breakdown-name-wrap">
                    <span class="swatch" style="background:${color}"></span>
                    <span class="breakdown-name" title="${esc(item.key)}">${esc(item.key)}</span>
                  </div>
                  <span class="breakdown-val">${esc(formatMetricVal(metric, val, state.lang))}</span>
                </div>
                <div class="breakdown-track">
                  <div class="breakdown-fill" style="width:${ratio.toFixed(1)}%;background:${color}"></div>
                </div>
                <div class="breakdown-meta">${esc(metaText)}</div>
              </button>`;
          })
          .join("")
      : `<div class="chart-empty" style="height:120px">${esc(tr.noChartData)}</div>`;

    return `
      <section class="card analytics-card">
        <div class="card-toolbar">
          <div class="toolbar-group">
            <div class="seg" role="tablist">${metricTabsHtml}</div>
            <div class="seg">
              <button class="seg-btn icon-only${state.chartType === "bar" ? " active" : ""}" data-chart="bar" title="${esc(tr.chartBar)}">${ICONS.bar}</button>
              <button class="seg-btn icon-only${state.chartType === "area" ? " active" : ""}" data-chart="area" title="${esc(tr.chartArea)}">${ICONS.area}</button>
            </div>
          </div>
        </div>
        <div class="analytics-body">
          <div class="chart-stage" id="usage-chart-stage"></div>
          <div class="breakdown-list">${breakdownHtml}</div>
        </div>
      </section>`;
  }

  function renderChartSvg() {
    const stage = mount.querySelector("#usage-chart-stage");
    if (!stage || !state.data) return;
    chartStageEl = stage;
    const tr = t();
    const seriesData = state.data.series;
    if (!seriesData || !seriesData.buckets || !seriesData.buckets.length) {
      stage.innerHTML = `<div class="chart-empty">${esc(tr.noChartData)}</div>`;
      return;
    }

    const metric = state.metric;
    const isAdditive = metric === "tokens" || metric === "cost" || metric === "requests";
    const map = seriesData.by_model || {};
    let keys = Object.keys(map);
    if (state.selectedSeries && map[state.selectedSeries]) {
      keys = [state.selectedSeries];
    } else {
      keys = keys.slice(0, 6);
    }

    const buckets = seriesData.buckets;
    const labels = seriesData.labels || buckets;
    const n = buckets.length;

    const seriesList = keys.map((key) => ({
      key,
      color: hashColor(key),
      values: (map[key] && map[key][metric]) || new Array(n).fill(0),
    }));

    // Compute Y max
    let rawMax = 0;
    if (state.chartType === "bar" && isAdditive) {
      for (let i = 0; i < n; i++) {
        let sum = 0;
        for (const s of seriesList) sum += Number(s.values[i]) || 0;
        if (sum > rawMax) rawMax = sum;
      }
    } else {
      for (const s of seriesList) {
        for (let i = 0; i < n; i++) {
          const v = Number(s.values[i]) || 0;
          if (v > rawMax) rawMax = v;
        }
      }
    }

    if (rawMax <= 0) {
      stage.innerHTML = `<div class="chart-empty">${esc(tr.noChartData)}</div>`;
      return;
    }

    const rect = stage.getBoundingClientRect();
    const W = Math.max(320, Math.round(rect.width || 640));
    const H = Math.max(210, Math.round(rect.height || 274));
    const padL = metric === "cost" ? 50 : 46;
    const padR = 14;
    const padT = 14;
    const padB = 28;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;
    const baseY = padT + plotH;

    const yMax = niceScaleMax(rawMax * 1.08);
    const yTicks = 4;

    const xFor = (i) => {
      if (n === 1) return padL + plotW / 2;
      if (state.chartType === "bar") {
        const slot = plotW / n;
        return padL + slot * (i + 0.5);
      }
      return padL + (i / (n - 1)) * plotW;
    };
    const yFor = (v) => baseY - (Math.max(0, Number(v) || 0) / yMax) * plotH;

    const fmtTickY = (v) => {
      if (v === 0) return "0";
      if (metric === "tokens") return compact(v);
      if (metric === "cost") return v >= 10 ? `$${Math.round(v)}` : `$${v.toFixed(v < 1 ? 2 : 1)}`;
      if (metric === "requests") return compact(v);
      if (metric === "speed") return `${Math.round(v)}`;
      if (metric === "ttft_ms") return `${(v / 1000).toFixed(v >= 10000 ? 0 : 1)}s`;
      return String(v);
    };

    // Gridlines + Y labels
    let gridSvg = "";
    for (let i = 0; i <= yTicks; i++) {
      const val = (yMax / yTicks) * i;
      const y = yFor(val);
      gridSvg += `<line class="chart-grid-line" x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}" ${i > 0 ? 'stroke-dasharray="3 3"' : ""}/>`;
      gridSvg += `<text class="chart-axis-text" x="${padL - 8}" y="${(y + 4).toFixed(1)}" text-anchor="end">${esc(fmtTickY(val))}</text>`;
    }

    // X axis labels (smart density so labels never collide!)
    const maxLabels = Math.max(4, Math.floor(plotW / 66));
    const stepX = n <= maxLabels ? 1 : Math.ceil(n / maxLabels);
    let xAxisSvg = "";
    for (let i = 0; i < n; i++) {
      const show = i === 0 || i === n - 1 || (i % stepX === 0 && n - 1 - i >= Math.floor(stepX / 2));
      if (!show) continue;
      const anchor = i === 0 && state.chartType === "area" ? "start" : i === n - 1 && state.chartType === "area" ? "end" : "middle";
      xAxisSvg += `<text class="chart-axis-text" x="${xFor(i).toFixed(1)}" y="${H - 6}" text-anchor="${anchor}">${esc(labels[i])}</text>`;
    }

    // Series geometry
    let defsSvg = "";
    let bodySvg = "";
    if (state.chartType === "area" && n >= 2) {
      // Draw from smallest total to largest so primary curve sits crisply on top
      const drawOrder = [...seriesList].reverse();
      drawOrder.forEach((s, idx) => {
        const gradId = `cg-${idx}-${metric}`;
        defsSvg += `<linearGradient id="${gradId}" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="${s.color}" stop-opacity="0.24"/><stop offset="100%" stop-color="${s.color}" stop-opacity="0.01"/></linearGradient>`;
        const pts = s.values.map((v, i) => ({ x: xFor(i), y: yFor(v) }));
        const lineD = monotonePath(pts, baseY, padT);
        const areaD = `${lineD} L ${pts[pts.length - 1].x.toFixed(1)} ${baseY.toFixed(1)} L ${pts[0].x.toFixed(1)} ${baseY.toFixed(1)} Z`;
        bodySvg += `<path d="${areaD}" fill="url(#${gradId})"/>`;
        bodySvg += `<path d="${lineD}" fill="none" stroke="${s.color}" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"/>`;
      });
    } else {
      // Bar chart (stacked for additive metrics, grouped for rate/latency metrics)
      const slotW = plotW / n;
      const groupW = Math.min(34, Math.max(4, slotW * 0.66));
      if (isAdditive) {
        const stackBase = new Array(n).fill(0);
        for (const s of [...seriesList].reverse()) {
          for (let i = 0; i < n; i++) {
            const v = Number(s.values[i]) || 0;
            if (v <= 0) continue;
            const yTop = yFor(stackBase[i] + v);
            const yBot = yFor(stackBase[i]);
            const h = Math.max(1.5, yBot - yTop);
            const x = xFor(i) - groupW / 2;
            bodySvg += `<rect x="${x.toFixed(1)}" y="${yTop.toFixed(1)}" width="${groupW.toFixed(1)}" height="${h.toFixed(1)}" rx="2.5" fill="${s.color}" opacity="0.9"/>`;
            stackBase[i] += v;
          }
        }
      } else {
        const kCount = Math.max(1, seriesList.length);
        const subW = Math.max(3, (groupW - (kCount - 1) * 2) / kCount);
        seriesList.forEach((s, si) => {
          for (let i = 0; i < n; i++) {
            const v = Number(s.values[i]) || 0;
            if (v <= 0) continue;
            const yTop = yFor(v);
            const h = Math.max(2, baseY - yTop);
            const x = xFor(i) - groupW / 2 + si * (subW + 2);
            bodySvg += `<rect x="${x.toFixed(1)}" y="${yTop.toFixed(1)}" width="${subW.toFixed(1)}" height="${h.toFixed(1)}" rx="2" fill="${s.color}" opacity="0.9"/>`;
          }
        });
      }
    }

    const dotsSvg = seriesList
      .map(
        (s, si) =>
          `<circle class="hover-dot" data-si="${si}" cx="-20" cy="-20" r="4.2" fill="${s.color}" stroke="var(--surface)" stroke-width="2" style="display:none;pointer-events:none"/>`
      )
      .join("");

    stage.innerHTML = `
      <svg class="chart-svg" viewBox="0 0 ${W} ${H}">
        <defs>${defsSvg}</defs>
        ${gridSvg}
        ${bodySvg}
        ${xAxisSvg}
        <line class="chart-crosshair" x1="-10" y1="${padT}" x2="-10" y2="${baseY}" style="display:none"/>
        ${dotsSvg}
        <rect class="chart-hit" x="${padL}" y="${padT}" width="${plotW}" height="${plotH}" fill="transparent" style="cursor:crosshair"/>
      </svg>`;

    const svg = stage.querySelector("svg");
    const hit = svg.querySelector(".chart-hit");
    const cross = svg.querySelector(".chart-crosshair");
    const dots = Array.from(svg.querySelectorAll(".hover-dot"));

    const onMove = (ev) => {
      const box = svg.getBoundingClientRect();
      const relX = ((ev.clientX - box.left) / (box.width || 1)) * W;
      let best = 0;
      let bestDist = Infinity;
      for (let i = 0; i < n; i++) {
        const d = Math.abs(xFor(i) - relX);
        if (d < bestDist) {
          bestDist = d;
          best = i;
        }
      }
      const cx = xFor(best);
      cross.setAttribute("x1", cx.toFixed(1));
      cross.setAttribute("x2", cx.toFixed(1));
      cross.style.display = "";

      const rows = [];
      let sum = 0;
      seriesList.forEach((s, si) => {
        const val = Number(s.values[best]) || 0;
        sum += val;
        const dot = dots[si];
        if (dot) {
          if (state.chartType === "area" && val >= 0) {
            dot.setAttribute("cx", cx.toFixed(1));
            dot.setAttribute("cy", yFor(val).toFixed(1));
            dot.style.display = val > 0 ? "" : "none";
          } else {
            dot.style.display = "none";
          }
        }
        if (val > 0) rows.push({ key: s.key, color: s.color, val });
      });
      rows.sort((a, b) => b.val - a.val);

      const headerLabel = seriesData.granularity === "hour" ? `${labels[best]}` : buckets[best];
      const totalBadge = isAdditive && rows.length > 1 ? `<span class="tip-val">${esc(formatMetricVal(metric, sum, state.lang))}</span>` : "";
      const rowsHtml = rows.length
        ? rows
            .map(
              (r) =>
                `<div class="tip-row"><span class="tip-name"><span class="swatch" style="background:${r.color}"></span>${esc(r.key)}</span><span class="tip-val">${esc(formatMetricVal(metric, r.val, state.lang))}</span></div>`
            )
            .join("")
        : `<div class="tip-row"><span class="tip-name">${esc(tr.noChartData)}</span></div>`;
      showTooltip(`<div class="tip-title"><span>${esc(headerLabel)}</span>${totalBadge}</div>${rowsHtml}`, ev.clientX, ev.clientY);
    };

    const onLeave = () => {
      cross.style.display = "none";
      dots.forEach((d) => (d.style.display = "none"));
      hideTooltip();
    };

    hit.addEventListener("mousemove", onMove);
    hit.addEventListener("mouseleave", onLeave);
  }

  function renderHeatmapCard(data) {
    const tr = t();
    const hm = data.heatmap || { end_day: new Date().toISOString().slice(0, 10), weeks: 8, days: {} };
    const dayMap = hm.days || {};
    const metric = state.heatmapMetric;
    const mIdx = metric === "requests" ? 0 : metric === "cost" ? 2 : 1;

    const parts = String(hm.end_day).split("-").map(Number);
    const endDate = parts.length === 3 ? new Date(parts[0], parts[1] - 1, parts[2]) : new Date();
    const endDow = (endDate.getDay() + 6) % 7; // Mon=0 .. Sun=6
    const endSunday = new Date(endDate.getFullYear(), endDate.getMonth(), endDate.getDate() + (6 - endDow));
    const weeks = hm.weeks || 8;
    const startMonday = new Date(endSunday.getFullYear(), endSunday.getMonth(), endSunday.getDate() - (weeks * 7 - 1));

    const posValues = [];
    let activeDays = 0;
    let totalMetric = 0;
    let peakVal = 0;
    let peakDay = "";
    let elapsedDays = 0;

    for (let w = 0; w < weeks; w++) {
      for (let d = 0; d < 7; d++) {
        const cur = new Date(startMonday.getFullYear(), startMonday.getMonth(), startMonday.getDate() + w * 7 + d);
        if (cur > endDate) continue;
        elapsedDays++;
        const iso = `${cur.getFullYear()}-${String(cur.getMonth() + 1).padStart(2, "0")}-${String(cur.getDate()).padStart(2, "0")}`;
        const vals = dayMap[iso];
        if (!vals) continue;
        if (vals[0] > 0) activeDays++;
        const v = Number(vals[mIdx]) || 0;
        if (v > 0) {
          posValues.push(v);
          totalMetric += v;
          if (v > peakVal) {
            peakVal = v;
            peakDay = iso;
          }
        }
      }
    }

    posValues.sort((a, b) => a - b);
    const q = (p) => (posValues.length ? posValues[Math.min(posValues.length - 1, Math.floor(posValues.length * p))] : 0);
    const t1 = q(0.25);
    const t2 = q(0.55);
    const t3 = q(0.82);

    const levelOf = (v) => {
      if (!v || v <= 0) return 0;
      if (v <= t1) return 1;
      if (v <= t2) return 2;
      if (v <= t3) return 3;
      return 4;
    };

    const cell = 22;
    const gap = 5;
    const step = cell + gap;
    const leftPad = 34;
    const topPad = 20;
    const svgW = leftPad + weeks * step + 4;
    const svgH = topPad + 7 * step + 2;

    let colLabelsSvg = "";
    let cellsSvg = "";
    const todayIso = `${endDate.getFullYear()}-${String(endDate.getMonth() + 1).padStart(2, "0")}-${String(endDate.getDate()).padStart(2, "0")}`;

    for (let w = 0; w < weeks; w++) {
      const colDate = new Date(startMonday.getFullYear(), startMonday.getMonth(), startMonday.getDate() + w * 7);
      const colX = leftPad + w * step;
      if ((weeks - 1 - w) % 2 === 0) {
        const lbl = `${String(colDate.getMonth() + 1).padStart(2, "0")}/${String(colDate.getDate()).padStart(2, "0")}`;
        colLabelsSvg += `<text class="chart-axis-text" x="${(colX + cell / 2).toFixed(1)}" y="12" text-anchor="middle">${esc(lbl)}</text>`;
      }
      for (let d = 0; d < 7; d++) {
        const cur = new Date(startMonday.getFullYear(), startMonday.getMonth(), startMonday.getDate() + w * 7 + d);
        if (cur > endDate) continue;
        const iso = `${cur.getFullYear()}-${String(cur.getMonth() + 1).padStart(2, "0")}-${String(cur.getDate()).padStart(2, "0")}`;
        const entry = dayMap[iso];
        const val = entry ? Number(entry[mIdx]) || 0 : 0;
        const lvl = levelOf(val);
        const x = colX;
        const y = topPad + d * step;
        const isSel = state.selectedDay === iso;
        const isToday = iso === todayIso;
        cellsSvg += `<rect class="hm-cell${isSel ? " selected" : ""}" data-day="${iso}" x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${cell}" height="${cell}" rx="5" fill="var(--hm-${lvl})"${isToday && !isSel ? ' stroke="var(--accent)" stroke-width="1.3"' : ""}/>`;
      }
    }

    let dowSvg = "";
    tr.weekdays.forEach((label, idx) => {
      if (!label) return;
      const y = topPad + idx * step + cell / 2 + 4;
      dowSvg += `<text class="chart-axis-text" x="0" y="${y.toFixed(1)}">${esc(label)}</text>`;
    });

    const hmTabs = ["tokens", "requests", "cost"]
      .map(
        (m) =>
          `<button class="seg-btn${metric === m ? " active" : ""}" data-hm="${m}">${esc(tr.metrics[m])}</button>`
      )
      .join("");

    const fmtHmVal = (v) => (metric === "cost" ? money(v, true) : metric === "requests" ? String(Math.round(v)) : compact(v));
    const avgPerActive = activeDays > 0 ? totalMetric / activeDays : 0;
    const peakBlock = peakDay
      ? `<button class="hm-stat" data-peak-day="${esc(peakDay)}">
           <div class="hm-stat-label">${esc(tr.hmPeak)}</div>
           <div class="hm-stat-val">${esc(fmtHmVal(peakVal))}</div>
           <div class="hm-stat-sub">${esc(peakDay)} · ${esc(tr.hmPeakHint)}</div>
         </button>`
      : `<div class="hm-stat">
           <div class="hm-stat-label">${esc(tr.hmPeak)}</div>
           <div class="hm-stat-val">—</div>
           <div class="hm-stat-sub">—</div>
         </div>`;

    return `
      <section class="card heatmap-card">
        <div class="heatmap-head">
          <div>
            <h2 class="section-title">${esc(tr.heatmapTitle)}</h2>
            <div class="section-sub">${esc(tr.heatmapSub(activeDays))}</div>
          </div>
          <div class="seg">${hmTabs}</div>
        </div>
        <div class="heatmap-body">
          <div class="heatmap-scroll">
            <div class="heatmap-inner">
              <svg class="heatmap-svg" width="${svgW}" height="${svgH}" viewBox="0 0 ${svgW} ${svgH}">
                ${colLabelsSvg}
                ${dowSvg}
                ${cellsSvg}
              </svg>
            </div>
          </div>
          <div class="hm-stats">
            <div class="hm-stat">
              <div class="hm-stat-label">${esc(tr.hmTotal)}</div>
              <div class="hm-stat-val">${esc(fmtHmVal(totalMetric))}</div>
              <div class="hm-stat-sub">${esc(tr.metrics[metric])}</div>
            </div>
            <div class="hm-stat">
              <div class="hm-stat-label">${esc(tr.hmAvg)}</div>
              <div class="hm-stat-val">${esc(activeDays ? fmtHmVal(avgPerActive) : "—")}</div>
              <div class="hm-stat-sub">${esc(tr.kpi.activeDays(activeDays))}</div>
            </div>
            ${peakBlock}
            <div class="hm-stat">
              <div class="hm-stat-label">${esc(tr.hmActive)}</div>
              <div class="hm-stat-val">${esc(`${activeDays} / ${elapsedDays}`)}</div>
              <div class="hm-stat-sub">${esc(tr.hmActiveSub(activeDays, Math.max(1, elapsedDays)))}</div>
            </div>
          </div>
        </div>
        <div class="heatmap-foot">
          <span>${esc(tr.heatmapHint)}</span>
          <div class="heatmap-legend">
            <span>${esc(tr.less)}</span>
            <span class="hm-swatch" style="background:var(--hm-0)"></span>
            <span class="hm-swatch" style="background:var(--hm-1)"></span>
            <span class="hm-swatch" style="background:var(--hm-2)"></span>
            <span class="hm-swatch" style="background:var(--hm-3)"></span>
            <span class="hm-swatch" style="background:var(--hm-4)"></span>
            <span>${esc(tr.more)}</span>
          </div>
        </div>
      </section>`;
  }

  function renderRequestsSection(data) {
    const tr = t();
    const tot = data.totals || {};

    const allReqs = data.requests || [];
    const q = state.search.trim().toLowerCase();
    const filtered = allReqs.filter((r) => {
      if (state.selectedDay && r.day !== state.selectedDay) return false;
      if (state.selectedSeries && r.model !== state.selectedSeries) return false;
      if (q) {
        const hay = `${r.model} ${r.raw_model || ""} ${r.agent || ""} ${r.effort || ""} ${r.conversation || ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    const shown = filtered.slice(0, state.visibleLimit);
    const serverMore = Math.max(0, (data.requests_total || allReqs.length) - allReqs.length);
    const remaining = Math.max(0, filtered.length - shown.length) + (q || state.selectedDay || state.selectedSeries ? 0 : serverMore);

    const chips = [];
    if (state.selectedSeries) {
      chips.push(
        `<button class="filter-chip" data-clear="series">${esc(state.selectedSeries)} <span>×</span></button>`
      );
    }
    if (state.selectedDay) {
      chips.push(
        `<button class="filter-chip" data-clear="day">${esc(state.selectedDay)} <span>×</span></button>`
      );
    }

    const rowsHtml = shown.length
      ? shown
          .map((r, idx) => {
            const rowKey = `${r.conversation}:${r.step ?? idx}:${r.time}`;
            const isExpanded = state.expandedKey === rowKey;
            const inputAll = (r.input || 0) + (r.cache_read || 0) + (r.cache_write || 0);
            const den = (r.input || 0) + (r.cache_read || 0);
            const hit = den ? (r.cache_read || 0) / den : 0;
            const color = hashColor(r.model);
            const durMs = r.duration_ms || 0;
            const latClass = !durMs ? "muted-cell" : durMs < 10000 ? "lat-fast" : durMs < 25000 ? "lat-med" : "lat-slow";
            const agentIcon = r.kind === "cli" ? ICONS.cliMark : ICONS.agyMark;
            const costCell = r.cost != null ? `<td class="num cost-cell">${esc(money(r.cost))}</td>` : `<td class="num muted-cell">—</td>`;
            const effortBadge = r.effort ? `<span class="effort-pill">${esc(r.effort)}</span>` : "";

            let detailHtml = "";
            if (isExpanded) {
              const decodeMs = durMs > 0 && r.ttft_ms > 0 ? Math.max(0, durMs - r.ttft_ms) : 0;
              detailHtml = `
                <tr class="detail-row">
                  <td colspan="10">
                    <div class="detail-grid">
                      <div><div class="detail-item-label">${esc(tr.detail.fullTime)}</div><div class="detail-item-val">${esc(r.time)}</div></div>
                      <div><div class="detail-item-label">${esc(tr.detail.conversation)}</div><div class="detail-item-val">${esc(r.conversation)}</div></div>
                      <div><div class="detail-item-label">${esc(tr.detail.step)}</div><div class="detail-item-val">${esc(r.step != null ? `#${r.step}` : "—")}</div></div>
                      <div><div class="detail-item-label">${esc(tr.detail.rawModel)}</div><div class="detail-item-val">${esc(r.raw_model || "—")}</div></div>
                      <div><div class="detail-item-label">${esc(tr.detail.effort)}</div><div class="detail-item-val">${esc(r.effort || "—")}</div></div>
                      <div><div class="detail-item-label">${esc(tr.detail.uncachedIn)}</div><div class="detail-item-val">${esc(String(r.input || 0))}</div></div>
                      <div><div class="detail-item-label">${esc(tr.detail.cacheRead)}</div><div class="detail-item-val">${esc(String(r.cache_read || 0))}</div></div>
                      <div><div class="detail-item-label">${esc(tr.detail.cacheWrite)}</div><div class="detail-item-val">${esc(String(r.cache_write || 0))}</div></div>
                      <div><div class="detail-item-label">${esc(tr.detail.decodeTime)}</div><div class="detail-item-val">${esc(decodeMs ? fmtSec(decodeMs, state.lang) : "—")}</div></div>
                    </div>
                  </td>
                </tr>`;
            }

            return `
              <tr class="req-row${isExpanded ? " expanded" : ""}" data-row="${esc(rowKey)}">
                <td class="left num">${esc(formatReqTime(r.time))}</td>
                <td class="left"><span class="agent-cell">${agentIcon}<span>${esc(r.agent || "Antigravity")}</span></span></td>
                <td class="left"><span class="model-cell"><span class="model-dot" style="background:${color}"></span><span>${esc(r.model)}</span>${effortBadge}</span></td>
                <td class="num">${esc(compact(inputAll))}</td>
                <td class="num">${esc(compact(r.output || 0))}</td>
                <td class="num">${esc(pct(hit))}</td>
                ${costCell}
                <td class="num muted-cell">${esc(fmtSec(r.ttft_ms, state.lang))}</td>
                <td class="num ${latClass}">${esc(fmtSec(durMs, state.lang))}</td>
                <td class="num">${esc(fmtSpeed(r.speed, state.lang))}</td>
              </tr>${detailHtml}`;
          })
          .join("")
      : `<tr><td class="empty-row" colspan="10">${esc(tr.noData)}</td></tr>`;

    const moreBar = remaining > 0
      ? `<div class="table-more-bar"><button class="more-btn" data-action="more">${esc(tr.loadMore(remaining))}</button></div>`
      : "";

    return `
      <section class="requests-section">
        <div class="requests-meta-bar">
          <div class="requests-summary-text">
            <span>${esc(tr.summaryLine(tot.requests || 0, compact(tot.input || 0), compact(tot.output || 0), compact(tot.cache_write || 0), compact(tot.cache_read || 0)))}</span>
            ${chips.join("")}
          </div>
          <div class="search-wrap">
            ${ICONS.search}
            <input class="search-input" id="usage-search" type="search" value="${esc(state.search)}" placeholder="${esc(tr.searchPlaceholder)}" />
          </div>
        </div>
        <div class="card table-card">
          <div class="table-scroll">
            <table class="req-table">
              <thead>
                <tr>
                  <th class="left">${esc(tr.cols.time)}</th>
                  <th class="left">${esc(tr.cols.agent)}</th>
                  <th class="left">${esc(tr.cols.model)}</th>
                  <th>${esc(tr.cols.input)}</th>
                  <th>${esc(tr.cols.output)}</th>
                  <th>${esc(tr.cols.cacheHit)}</th>
                  <th>${esc(tr.cols.cost)}</th>
                  <th>${esc(tr.cols.ttft)}</th>
                  <th>${esc(tr.cols.duration)}</th>
                  <th>${esc(tr.cols.speed)}</th>
                </tr>
              </thead>
              <tbody>${rowsHtml}</tbody>
            </table>
          </div>
          ${moreBar}
        </div>
      </section>`;
  }

  function renderCustomRangeBar(data) {
    if (!state.rangeOpen) return "";
    const tr = t();
    const bounds = data.data_bounds || {};
    const todayIso = (data.heatmap && data.heatmap.end_day) || new Date().toISOString().slice(0, 10);
    const startVal = state.customStart || data.start_date || todayIso;
    const endVal = state.customEnd || data.end_date || todayIso;
    const boundsText = bounds.min_day && bounds.max_day ? tr.rangeBounds(bounds.min_day, bounds.max_day) : "";
    return `
      <div class="card custom-range-bar">
        <div class="range-fields">
          <span class="range-label">${esc(tr.rangeStart)}</span>
          <input class="date-input" id="custom-start" type="date" value="${esc(startVal)}" ${bounds.max_day ? `max="${esc(todayIso)}"` : ""}/>
          <span class="range-sep">—</span>
          <span class="range-label">${esc(tr.rangeEnd)}</span>
          <input class="date-input" id="custom-end" type="date" value="${esc(endVal)}" max="${esc(todayIso)}"/>
        </div>
        <div class="range-actions">
          ${boundsText ? `<span class="range-hint">${esc(boundsText)}</span>` : ""}
          <button class="more-btn" data-action="range-to-today">${esc(tr.rangeToToday)}</button>
          <button class="primary-btn" data-action="range-apply">${esc(tr.rangeApply)}</button>
        </div>
      </div>`;
  }

  function render() {
    hideTooltip();
    const tr = t();
    if (!state.data) {
      if (state.error) {
        mount.innerHTML = `
          <div class="shell">
            <div class="error-banner">
              <span>${esc(state.error)}</span>
              <button class="more-btn" data-action="refresh">${esc(tr.retry)}</button>
            </div>
          </div>`;
        bindEvents();
      } else {
        renderSkeleton();
      }
      return;
    }

    const data = state.data;
    const customLabel = state.period === "custom" && data.start_date
      ? (data.start_date === data.end_date
          ? data.start_date.slice(5).replace("-", "/")
          : `${data.start_date.slice(5).replace("-", "/")}~${(data.end_date || data.start_date).slice(5).replace("-", "/")}`)
      : tr.periods.custom;
    const periodTabs = ["today", "7d", "30d", "all"]
      .map(
        (p) =>
          `<button class="seg-btn${state.period === p && !state.rangeOpen ? " active" : ""}" data-period="${p}">${esc(tr.periods[p])}</button>`
      )
      .join("") +
      `<button class="seg-btn${state.period === "custom" || state.rangeOpen ? " active" : ""}" data-action="toggle-custom">${ICONS.calendar}<span>${esc(customLabel)}</span></button>`;

    const themeBtn = adapter.showThemeToggle
      ? `<button class="icon-btn square" data-action="theme" title="${esc(tr.themeToggle)}">${isDarkActive() ? ICONS.sun : ICONS.moon}</button>`
      : "";

    const errorHtml = state.error
      ? `<div class="error-banner"><span>${esc(state.error)}</span><button class="more-btn" data-action="refresh">${esc(tr.retry)}</button></div>`
      : "";

    const dedupHtml = data.side_question_duplicates
      ? `<span>${esc(tr.dedupNote(data.side_question_duplicates))}</span>`
      : "";

    const activeSearchFocused = document.activeElement && document.activeElement.id === "usage-search";
    const searchSelStart = activeSearchFocused ? document.activeElement.selectionStart : null;

    mount.innerHTML = `
      <div class="shell">
        <header class="topbar">
          <div class="brand">
            <div class="brand-icon" style="color:var(--accent)">${ICONS.brand}</div>
            <div class="brand-meta">
              <div class="brand-title-row">
                <h1 class="brand-title">${esc(tr.title)}</h1>
                <span class="local-badge"><span class="local-dot"></span>${esc(tr.localOnly)}</span>
              </div>
              <div class="brand-sub">${esc(tr.updatedAt(formatUpdatedTime(data.generated_at), state.lastLatencyMs))}</div>
            </div>
          </div>
          <div class="topbar-controls">
            <div class="seg" role="tablist">${periodTabs}</div>
            ${themeBtn}
            <button class="icon-btn${state.loading ? " spinning" : ""}" data-action="refresh" title="${esc(tr.refresh)}">
              ${ICONS.refresh}<span>${esc(tr.refresh)}</span>
            </button>
          </div>
        </header>
        ${errorHtml}
        ${renderCustomRangeBar(data)}
        ${renderKpiStrip(data)}
        ${renderAnalyticsCard(data)}
        ${renderHeatmapCard(data)}
        ${renderRequestsSection(data)}
        <footer class="foot">
          <span>${esc(tr.footerNote(data.files ?? 0))}</span>
          ${dedupHtml}
        </footer>
      </div>`;

    if (activeSearchFocused) {
      const input = mount.querySelector("#usage-search");
      if (input) {
        input.focus();
        if (searchSelStart != null) input.setSelectionRange(searchSelStart, searchSelStart);
      }
    }

    renderChartSvg();
    bindEvents();

    // Observe chart container resize for crisp responsive SVG scaling
    if (resizeObserver) resizeObserver.disconnect();
    const stage = mount.querySelector("#usage-chart-stage");
    if (stage && typeof ResizeObserver !== "undefined") {
      resizeObserver = new ResizeObserver(() => {
        clearTimeout(chartRenderTimer);
        chartRenderTimer = setTimeout(renderChartSvg, 40);
      });
      resizeObserver.observe(stage);
    }
  }

  function selectDayFilter(day) {
    if (!day) return;
    const nextDay = state.selectedDay === day ? null : day;
    state.selectedDay = nextDay;
    state.visibleLimit = 50;
    if (nextDay && state.data) {
      const hasDay = (state.data.requests || []).some((r) => r.day === nextDay);
      if (!hasDay) {
        state.period = "custom";
        state.customStart = nextDay;
        state.customEnd = nextDay;
        state.rangeOpen = false;
        state.fetchLimit = Math.max(state.fetchLimit, 500);
        refresh();
        return;
      }
    }
    render();
  }

  function applyCustomRange() {
    const startInput = mount.querySelector("#custom-start");
    const endInput = mount.querySelector("#custom-end");
    const startVal = startInput ? startInput.value.trim() : "";
    const endVal = endInput ? endInput.value.trim() : "";
    if (!startVal && !endVal) return;
    state.period = "custom";
    state.customStart = startVal || endVal;
    state.customEnd = endVal || (state.data && state.data.heatmap && state.data.heatmap.end_day) || new Date().toISOString().slice(0, 10);
    state.selectedDay = null;
    state.visibleLimit = 50;
    state.expandedKey = null;
    refresh();
  }

  function bindEvents() {
    mount.querySelectorAll("[data-period]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const p = btn.getAttribute("data-period");
        if (p) {
          const changed = p !== state.period;
          state.period = p;
          state.rangeOpen = false;
          state.selectedDay = null;
          state.visibleLimit = 50;
          state.expandedKey = null;
          if (changed) refresh();
          else render();
        }
      });
    });

    const toggleCustom = mount.querySelector("[data-action='toggle-custom']");
    if (toggleCustom) {
      toggleCustom.addEventListener("click", () => {
        state.rangeOpen = !state.rangeOpen;
        if (state.rangeOpen && !state.customStart && state.data) {
          state.customStart = state.data.start_date || "";
          state.customEnd = state.data.end_date || (state.data.heatmap && state.data.heatmap.end_day) || "";
        }
        render();
      });
    }

    const applyBtn = mount.querySelector("[data-action='range-apply']");
    if (applyBtn) {
      applyBtn.addEventListener("click", applyCustomRange);
    }

    const toTodayBtn = mount.querySelector("[data-action='range-to-today']");
    if (toTodayBtn) {
      toTodayBtn.addEventListener("click", () => {
        const endInput = mount.querySelector("#custom-end");
        const todayIso = (state.data && state.data.heatmap && state.data.heatmap.end_day) || new Date().toISOString().slice(0, 10);
        if (endInput) endInput.value = todayIso;
        applyCustomRange();
      });
    }

    ["#custom-start", "#custom-end"].forEach((sel) => {
      const el = mount.querySelector(sel);
      if (el) {
        el.addEventListener("keydown", (ev) => {
          if (ev.key === "Enter") applyCustomRange();
        });
      }
    });

    mount.querySelectorAll("[data-metric]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.metric = btn.getAttribute("data-metric");
        render();
      });
    });

    mount.querySelectorAll("[data-chart]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.chartType = btn.getAttribute("data-chart");
        render();
      });
    });

    mount.querySelectorAll("[data-series]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.getAttribute("data-series");
        state.selectedSeries = state.selectedSeries === key ? null : key;
        state.visibleLimit = 50;
        render();
      });
    });

    mount.querySelectorAll("[data-hm]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.heatmapMetric = btn.getAttribute("data-hm");
        render();
      });
    });

    const peakBtn = mount.querySelector("[data-peak-day]");
    if (peakBtn) {
      peakBtn.addEventListener("click", () => selectDayFilter(peakBtn.getAttribute("data-peak-day")));
    }

    const hmDays = (state.data && state.data.heatmap && state.data.heatmap.days) || {};
    mount.querySelectorAll(".hm-cell").forEach((cell) => {
      const day = cell.getAttribute("data-day");
      const showDayTip = (ev) => {
        const entry = hmDays[day] || [0, 0, 0];
        const tr = t();
        showTooltip(
          `<div class="tip-title"><span>${esc(day)}</span></div>
           <div class="tip-row"><span class="tip-name">${esc(tr.metrics.tokens)}</span><span class="tip-val">${esc(compact(entry[1]))}</span></div>
           <div class="tip-row"><span class="tip-name">${esc(tr.metrics.requests)}</span><span class="tip-val">${esc(String(entry[0]))}</span></div>
           <div class="tip-row"><span class="tip-name">${esc(tr.metrics.cost)}</span><span class="tip-val">${esc(money(entry[2]))}</span></div>`,
          ev.clientX,
          ev.clientY
        );
      };
      cell.addEventListener("mouseenter", showDayTip);
      cell.addEventListener("mousemove", (ev) => {
        if (tooltipEl && tooltipEl.classList.contains("visible")) showDayTip(ev);
      });
      cell.addEventListener("mouseleave", hideTooltip);
      cell.addEventListener("click", () => {
        if (!hmDays[day]) return;
        selectDayFilter(day);
      });
    });

    mount.querySelectorAll("[data-clear]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const which = btn.getAttribute("data-clear");
        if (which === "series") state.selectedSeries = null;
        if (which === "day") state.selectedDay = null;
        render();
      });
    });

    mount.querySelectorAll(".req-row").forEach((row) => {
      row.addEventListener("click", () => {
        const key = row.getAttribute("data-row");
        state.expandedKey = state.expandedKey === key ? null : key;
        render();
      });
    });

    const searchEl = mount.querySelector("#usage-search");
    if (searchEl) {
      searchEl.addEventListener("input", () => {
        state.search = searchEl.value;
        state.visibleLimit = 50;
        render();
      });
    }

    const moreBtn = mount.querySelector("[data-action='more']");
    if (moreBtn) {
      moreBtn.addEventListener("click", () => {
        state.visibleLimit += 60;
        if (state.data && state.visibleLimit > (state.data.requests || []).length && (state.data.requests || []).length < (state.data.requests_total || 0)) {
          state.fetchLimit = Math.max(state.fetchLimit + 300, state.visibleLimit);
          refresh();
        } else {
          render();
        }
      });
    }

    mount.querySelectorAll("[data-action='refresh']").forEach((btn) => {
      btn.addEventListener("click", () => refresh());
    });

    const themeBtn = mount.querySelector("[data-action='theme']");
    if (themeBtn) {
      themeBtn.addEventListener("click", toggleTheme);
    }
  }

  return {
    refresh,
    setData,
    setLang,
    renderSkeleton,
    getState: () => state,
  };
}
