// Shared Antigravity Gemini Usage Dashboard Renderer (Antigravity MCP App + Magpie)

const DEFAULT_SETTINGS = {
  model_display: "element",
  lang: "auto",
  default_period: "7d",
  rows_per_page: 15,
  auto_refresh_sec: 10,
  default_x_scale: "active",
  default_additive_mode: "cumulative",
  semantic_colors: true,
  show_server_quota: true,
  quota_refresh_sec: 300,
  reconcile_settle_sec: 600,
  device_id: "",
  device_name: "",
  drive_sync_enabled: true,
  drive_sync_folder: "AntigravityGeminiUsage",
  drive_sync_interval_sec: 600,
};

const LS_SETTINGS_KEY = "antigravity_gemini_usage_settings_v1";

const FEATURED_ELEMENTS = [
  { num: 1, sym: "H", key: "hydrogen", name: "Hydrogen", theme: "el-h" },
  { num: 2, sym: "He", key: "helium", name: "Helium", theme: "el-he" },
  { num: 6, sym: "C", key: "carbon", name: "Carbon", theme: "el-c" },
  { num: 10, sym: "Ne", key: "neon", name: "Neon", theme: "el-ne" },
  { num: 18, sym: "Ar", key: "argon", name: "Argon", theme: "el-ar" },
  { num: 22, sym: "Ti", key: "titanium", name: "Titanium", theme: "el-ti" },
];

const PERIODIC_ELEMENTS = (() => {
  const rows = [
    [1,"H","Hydrogen","el-h"],[2,"He","Helium","el-he"],[3,"Li","Lithium"],[4,"Be","Beryllium"],[5,"B","Boron"],
    [6,"C","Carbon","el-c"],[7,"N","Nitrogen"],[8,"O","Oxygen"],[9,"F","Fluorine"],[10,"Ne","Neon","el-ne"],
    [11,"Na","Sodium"],[12,"Mg","Magnesium"],[13,"Al","Aluminum"],[14,"Si","Silicon"],[15,"P","Phosphorus"],
    [16,"S","Sulfur"],[17,"Cl","Chlorine"],[18,"Ar","Argon","el-ar"],[19,"K","Potassium"],[20,"Ca","Calcium"],
    [21,"Sc","Scandium"],[22,"Ti","Titanium","el-ti"],[23,"V","Vanadium"],[24,"Cr","Chromium"],[25,"Mn","Manganese"],
    [26,"Fe","Iron"],[27,"Co","Cobalt"],[28,"Ni","Nickel"],[29,"Cu","Copper"],[30,"Zn","Zinc"],
    [31,"Ga","Gallium"],[32,"Ge","Germanium"],[33,"As","Arsenic"],[34,"Se","Selenium"],[35,"Br","Bromine"],
    [36,"Kr","Krypton"],[37,"Rb","Rubidium"],[38,"Sr","Strontium"],[39,"Y","Yttrium"],[40,"Zr","Zirconium"],
    [41,"Nb","Niobium"],[42,"Mo","Molybdenum"],[43,"Tc","Technetium"],[44,"Ru","Ruthenium"],[45,"Rh","Rhodium"],
    [46,"Pd","Palladium"],[47,"Ag","Silver"],[48,"Cd","Cadmium"],[49,"In","Indium"],[50,"Sn","Tin"],
    [51,"Sb","Antimony"],[52,"Te","Tellurium"],[53,"I","Iodine"],[54,"Xe","Xenon"],[55,"Cs","Cesium"],
    [56,"Ba","Barium"],[57,"La","Lanthanum"],[58,"Ce","Cerium"],[59,"Pr","Praseodymium"],[60,"Nd","Neodymium"],
    [61,"Pm","Promethium"],[62,"Sm","Samarium"],[63,"Eu","Europium"],[64,"Gd","Gadolinium"],[65,"Tb","Terbium"],
    [66,"Dy","Dysprosium"],[67,"Ho","Holmium"],[68,"Er","Erbium"],[69,"Tm","Thulium"],[70,"Yb","Ytterbium"],
    [71,"Lu","Lutetium"],[72,"Hf","Hafnium"],[73,"Ta","Tantalum"],[74,"W","Tungsten"],[75,"Re","Rhenium"],
    [76,"Os","Osmium"],[77,"Ir","Iridium"],[78,"Pt","Platinum"],[79,"Au","Gold"],[80,"Hg","Mercury"],
    [81,"Tl","Thallium"],[82,"Pb","Lead"],[83,"Bi","Bismuth"],[84,"Po","Polonium"],[85,"At","Astatine"],
    [86,"Rn","Radon"],[87,"Fr","Francium"],[88,"Ra","Radium"],[89,"Ac","Actinium"],[90,"Th","Thorium"],
    [91,"Pa","Protactinium"],[92,"U","Uranium"],[93,"Np","Neptunium"],[94,"Pu","Plutonium"],[95,"Am","Americium"],
    [96,"Cm","Curium"],[97,"Bk","Berkelium"],[98,"Cf","Californium"],[99,"Es","Einsteinium"],[100,"Fm","Fermium"],
    [101,"Md","Mendelevium"],[102,"No","Nobelium"],[103,"Lr","Lawrencium"],[104,"Rf","Rutherfordium"],[105,"Db","Dubnium"],
    [106,"Sg","Seaborgium"],[107,"Bh","Bohrium"],[108,"Hs","Hassium"],[109,"Mt","Meitnerium"],[110,"Ds","Darmstadtium"],
    [111,"Rg","Roentgenium"],[112,"Cn","Copernicium"],[113,"Nh","Nihonium"],[114,"Fl","Flerovium"],[115,"Mc","Moscovium"],
    [116,"Lv","Livermorium"],[117,"Ts","Tennessine"],[118,"Og","Oganesson"],
  ];
  const map = {};
  for (const [num, sym, name, theme] of rows) {
    map[name.toLowerCase()] = { num, sym, name, theme: theme || "el-generic" };
  }
  map.aluminium = map.aluminum;
  map.caesium = map.cesium;
  return map;
})();

function sanitizeSettings(raw, base = DEFAULT_SETTINGS) {
  const out = { ...base };
  if (!raw || typeof raw !== "object") return out;
  if (raw.model_display === "element" || raw.model_display === "element_name" || raw.model_display === "text") {
    out.model_display = raw.model_display;
  }
  if (raw.lang === "auto" || raw.lang === "zh" || raw.lang === "en") {
    out.lang = raw.lang;
  }
  if (raw.default_period === "1h" || raw.default_period === "today" || raw.default_period === "7d" || raw.default_period === "30d" || raw.default_period === "all") {
    out.default_period = raw.default_period;
  }
  if (raw.rows_per_page !== undefined && raw.rows_per_page !== null && typeof raw.rows_per_page !== "boolean") {
    const rpp = Number(raw.rows_per_page);
    if (Number.isInteger(rpp) && rpp >= 1 && rpp <= 500) {
      out.rows_per_page = rpp;
    }
  }
  if (raw.auto_refresh_sec !== undefined && raw.auto_refresh_sec !== null && typeof raw.auto_refresh_sec !== "boolean") {
    const ar = Number(raw.auto_refresh_sec);
    if (ar === 0 || ar === 5 || ar === 10 || ar === 30) {
      out.auto_refresh_sec = ar;
    }
  }
  if (raw.default_x_scale === "active" || raw.default_x_scale === "linear") {
    out.default_x_scale = raw.default_x_scale;
  }
  if (raw.default_additive_mode === "cumulative" || raw.default_additive_mode === "per_call") {
    out.default_additive_mode = raw.default_additive_mode;
  }
  if (typeof raw.semantic_colors === "boolean") {
    out.semantic_colors = raw.semantic_colors;
  }
  if (typeof raw.show_server_quota === "boolean") {
    out.show_server_quota = raw.show_server_quota;
  }
  if (raw.quota_refresh_sec !== undefined && raw.quota_refresh_sec !== null && typeof raw.quota_refresh_sec !== "boolean") {
    const qr = Number(raw.quota_refresh_sec);
    if (qr === 300 || qr === 600 || qr === 900) {
      out.quota_refresh_sec = qr;
    }
  }
  if (raw.reconcile_settle_sec !== undefined && raw.reconcile_settle_sec !== null && typeof raw.reconcile_settle_sec !== "boolean") {
    const rs = Number(raw.reconcile_settle_sec);
    if (rs === 180 || rs === 300 || rs === 600 || rs === 900 || rs === 1800) {
      out.reconcile_settle_sec = rs;
    }
  }
  if (typeof raw.device_id === "string") {
    const did = raw.device_id.trim().toLowerCase();
    if (did === "" || /^[a-z0-9_-]{2,48}$/.test(did)) {
      out.device_id = did;
    }
  }
  if (typeof raw.device_name === "string") {
    out.device_name = raw.device_name.trim().slice(0, 48);
  }
  if (typeof raw.drive_sync_enabled === "boolean") {
    out.drive_sync_enabled = raw.drive_sync_enabled;
  }
  if (typeof raw.drive_sync_folder === "string") {
    const folder = raw.drive_sync_folder.replace(/[\\/:\r\n\t]+/g, "").trim().slice(0, 64);
    if (folder) {
      out.drive_sync_folder = folder;
    }
  }
  if (raw.drive_sync_interval_sec !== undefined && raw.drive_sync_interval_sec !== null && typeof raw.drive_sync_interval_sec !== "boolean") {
    const dsi = Number(raw.drive_sync_interval_sec);
    if (dsi === 0 || dsi === 300 || dsi === 600 || dsi === 1800) {
      out.drive_sync_interval_sec = dsi;
    }
  }
  return out;
}

function readLocalSettings() {
  try {
    const raw = window.localStorage.getItem(LS_SETTINGS_KEY);
    if (!raw) return null;
    return sanitizeSettings(JSON.parse(raw));
  } catch {
    return null;
  }
}

function writeLocalSettings(settings) {
  try {
    window.localStorage.setItem(LS_SETTINGS_KEY, JSON.stringify(settings));
  } catch {}
}

function parseModelElement(modelName) {
  const raw = String(modelName || "").trim().toLowerCase();
  if (!raw) return null;
  const tokens = raw.split(/[-_\s()]+/).filter(Boolean);
  const variantTag = tokens.includes("trial")
    ? "trial"
    : tokens.includes("preview")
      ? "preview"
      : tokens.includes("exp")
        ? "exp"
        : "";
  for (let i = tokens.length - 1; i >= 0; i--) {
    const info = PERIODIC_ELEMENTS[tokens[i]];
    if (info) {
      return {
        ...info,
        isPeriodic: true,
        isTrial: Boolean(variantTag),
        variantTag,
        model: modelName,
      };
    }
  }
  if (!raw.includes("/") && raw.startsWith("claude")) {
    const m =
      raw.match(/^claude-(opus|sonnet|haiku)(?:-(\d+(?:-\d+)?))?/) ||
      (() => {
        const vf = raw.match(/^claude-(\d+(?:-\d+)?)-(opus|sonnet|haiku)\b/);
        return vf ? [vf[0], vf[2], vf[1]] : null;
      })();
    if (m) {
      const tier = m[1];
      const ver = m[2] ? m[2].replace(/-/g, ".") : "";
      const tierMeta = {
        opus: { sym: "Op", label: "Opus", theme: "el-cl-opus" },
        sonnet: { sym: "So", label: "Sonnet", theme: "el-cl-sonnet" },
        haiku: { sym: "Ha", label: "Haiku", theme: "el-cl-haiku" },
      }[tier];
      return {
        key: `claude-${tier}`,
        num: ver || "Cl",
        sym: tierMeta.sym,
        name: ver ? `Claude ${tierMeta.label} ${ver}` : `Claude ${tierMeta.label}`,
        shortLabel: ver ? `${tierMeta.label} ${ver}` : tierMeta.label,
        theme: tierMeta.theme,
        isPeriodic: false,
        isTrial: Boolean(variantTag),
        variantTag,
        model: modelName,
      };
    }
    return {
      key: "claude",
      num: "Cl",
      sym: "Cl",
      name: "Claude",
      shortLabel: "Claude",
      theme: "el-cl-opus",
      isPeriodic: false,
      isTrial: Boolean(variantTag),
      variantTag,
      model: modelName,
    };
  }
  if (!raw.includes("/") && raw.startsWith("gpt-oss")) {
    const gm = raw.match(/^gpt-oss(?:-(\d+)b)?/);
    const params = gm && gm[1] ? gm[1] : "";
    return {
      key: "gpt-oss",
      num: params || "OS",
      sym: "GP",
      name: params ? `GPT-OSS ${params}B` : "GPT-OSS",
      shortLabel: params ? `GPT-OSS ${params}B` : "GPT-OSS",
      theme: "el-gpt",
      isPeriodic: false,
      isTrial: Boolean(variantTag),
      variantTag,
      model: modelName,
    };
  }
  return null;
}

function formatElementMeta(el) {
  if (!el) return "";
  return el.isPeriodic === false ? el.name : `#${el.num} ${el.name}`;
}

function shortModelLabel(modelName) {
  const raw = String(modelName || "").trim();
  if (!raw) return "—";
  const el = parseModelElement(raw);
  if (el) {
    if (el.shortLabel) return el.variantTag ? `${el.shortLabel} ${el.variantTag}` : el.shortLabel;
    return el.variantTag ? `${el.name} ${el.variantTag}` : el.name;
  }
  return raw.replace(/^gemini-(?:4-)?/i, "");
}

function renderElementTile(el, { size = "tile", title = "" } = {}) {
  const tip = title || el.model || formatElementMeta(el);
  const numHtml = `<span class="elem-num">${esc(String(el.num ?? ""))}</span>`;
  const trialDot = el.isTrial ? `<span class="elem-trial-dot" aria-hidden="true"></span>` : "";
  return `<span class="elem-tile elem-tile-${size} ${el.theme}${el.isTrial ? " is-trial" : ""}" title="${esc(tip)}" aria-label="${esc(tip)}">${numHtml}<span class="elem-sym">${esc(el.sym)}</span>${trialDot}</span>`;
}

const FIXED_COLORS = {
  "gemini-4-neon": "#d81b60",
  "gemini-4-hydrogen": "#0d9488",
  "gemini-4-helium": "#7c3aed",
  "gemini-4-carbon": "#2563eb",
  "gemini-4-argon": "#ea580c",
  "gemini-4-titanium": "#475569",
  "claude-opus-5-6": "#c2410c",
  "claude-opus-5-5": "#c2410c",
  "claude-opus-4-6": "#c2410c",
  "claude-opus-4-5": "#c2410c",
  "claude-sonnet-5-6": "#d97706",
  "claude-sonnet-5-5": "#d97706",
  "claude-sonnet-4-6": "#d97706",
  "claude-sonnet-4-5": "#d97706",
  "claude-haiku-5-5": "#0f766e",
  "claude-haiku-4-5": "#0f766e",
  "gpt-oss-120b": "#059669",
  "gpt-oss-20b": "#10b981",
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
    tabOverview: "概览",
    tabRequests: "请求明细",
    tabReconcile: "额度对账",
    tabSettings: "设置",
    allModels: "全部模型",
    allDevices: (n) => `全部设备 (${n})`,
    localDeviceOnly: (name) => `仅本机 · ${name}`,
    multiDeviceBadge: (n) => `多设备 · ${n} 台`,
    localOnly: "仅本地数据",
    updatedAt: (t, ms) => `更新于 ${t}${ms != null ? ` · ${ms}ms` : ""}`,
    autoRefreshTip: (s) => (s > 0 ? `每 ${s} 秒自动静默刷新（切回前台时也会自动同步）` : "自动刷新已关闭（可点击刷新按钮或在设置页开启）"),
    loading: "正在读取本地会话…",
    refresh: "刷新",
    periods: { "1h": "近 1 小时", today: "今天", "7d": "近 7 天", "30d": "近 30 天", all: "全部", custom: "自定义" },
    rangeStart: "起始日期",
    rangeEnd: "结束日期",
    rangeApply: "应用范围",
    rangeToToday: "至今",
    rangeBounds: (minD, maxD) => `本地记录：${minD} ~ ${maxD}`,
    kpi: {
      tokens: "Token",
      tokenBreakdown: "Token 构成",
      cost: "估算费用",
      cacheHit: "缓存命中率",
      input: "输入",
      output: "输出",
      cache: "缓存",
      cacheReadShort: "读取",
      cacheWriteShort: "写入",
      unpriced: (n) => `${n} 次调用未计价`,
      allPriced: "按公开价目本地估算",
      cacheDetail: (r, d) => `命中 ${r} / 输入 ${d}`,
      modelComboTip: (model, hitPct, r, d, speedStr, cnt, ttft) =>
        `${model} · 缓存命中率 ${hitPct}（命中 ${r} / 输入 ${d}）${speedStr ? ` · 输出速度 ${speedStr}（${cnt} 次计时${ttft ? `，首字平均 ${ttft}` : ""}，不含纯工具/短尾/异常）` : ""} · 点击查看曲线`,
      tokenTotalSub: "总计",
      quotaRefreshing: "刷新中…",
      quotaLoadingHint: "正在后台查询服务端额度…",
      quotaCached: "缓存",
      quotaJustNow: "刚刚",
      quotaRefreshTip: (timeStr, stale) =>
        `通过官方 agy usage --json 查询服务端额度${timeStr ? ` · 上次更新 ${timeStr}` : ""}${stale ? "（缓存）" : ""} · 点击立即刷新`,
      quotaPeerRefreshTip: (peer, timeStr) =>
        `服务端额度来自同步设备「${peer}」${timeStr ? ` · 快照时间 ${timeStr}` : ""}（本机未接入 agy 订阅额度）· 点击尝试刷新`,
      quotaWin5h: "5h",
      quotaWinWeekly: "周",
      quotaBucketTip: (group, winName, pctText, resetText) =>
        `${group} · ${winName}剩余 ${pctText}${resetText ? ` · ${resetText}` : ""}`,
      quotaResetAt: (timeText, remText) => `预计 ${timeText} 重置（剩余 ${remText}）`,
      quotaUnused: "当前未消耗",
    },
    metrics: {
      tokens: "Token",
      cost: "费用",
      requests: "请求",
      cache_hit: "缓存命中率",
      speed: "速度",
      ttft_ms: "首字/总耗时",
    },
    chartBar: "柱状图",
    chartArea: "折线图",
    modeCumulative: "累计",
    modePerCall: "单次",
    cacheYZoom: "高区展开",
    cacheYLinear: "等比例",
    latencyDual: "双轴对照",
    latencyTtft: "仅首字",
    latencyDuration: "仅总耗时",
    axisTtftLeft: "首字 (左轴)",
    axisDurRight: "总耗时 (右轴)",
    scaleActive: "压缩空闲",
    scaleLinear: "真实时间",
    badgePoints: (n) => `${n} 个请求点`,
    badgeTimed: (n) => `${n} 个计时点`,
    badgeReqs: (n) => `${n} 次请求`,
    avgRef: (v) => `均值 ${v}`,
    avgRefTtft: (v) => `首字均值 ${v}`,
    avgRefDur: (v) => `总耗时均值 ${v}`,
    tipThisCall: "本次请求",
    tipCallIndex: (i) => `第 ${i} 次请求`,
    tipTokens: "本次 Token",
    tipCalls: "请求数",
    tipTtft: "首字耗时",
    tipDuration: "总耗时",
    tipDecode: "解码耗时",
    heatmapTitle: "近 12 周热力图",
    unpricedTag: "未计价",
    less: "少",
    more: "多",
    weekdays: ["周一", "", "周三", "", "周五", "", "周日"],
    searchPlaceholder: "搜索模型、强度或会话 ID…",
    cols: {
      time: "时间",
      agent: "Agent",
      model: "实际模型",
      input: "输入",
      output: "输出",
      cacheHit: "缓存命中率",
      cost: "估算费用",
      ttft: "首字耗时",
      duration: "总耗时",
      speed: "输出速度",
    },
    detail: {
      fullTime: "完整时间",
      device: "来源设备",
      conversation: "会话 ID",
      step: "Step 序号",
      servedModel: "实际模型",
      rawModel: "请求模型",
      effort: "推理强度",
      uncachedIn: "未缓存输入",
      cacheRead: "缓存读取",
      cacheWrite: "缓存写入",
      outputSplit: "输出拆分",
      outputSplitVal: (think, ans) => `思考 ${think} · 正文 ${ans}`,
      decodeTime: "解码耗时",
    },
    pageRange: (from, to, total) => `第 ${from}–${to} 条 · 共 ${total} 条`,
    pageSizePrefix: "每页",
    pageSizeSuffix: "条",
    pagePrev: "上一页",
    pageNext: "下一页",
    pageJumpHint: "跳转页码",
    pageKbdHint: "翻页",
    loadingPage: (p) => `正在加载第 ${p} 页…`,
    filtering: "正在从全部记录中筛选…",
    loadFailed: "数据加载失败，请点击重试",
    noData: "当前筛选条件下暂无记录",
    noChartData: "该时间范围内暂无数据",
    emptySlot: "该时段无请求",
    summaryLine: (reqs, inp, out, cw, cr) =>
      `${reqs} 个请求 · 输入 ${inp} · 输出 ${out} · 缓存写入 ${cw} · 缓存读取 ${cr}`,
    breakdownMeta: (req, cost, speed, ttft, hit, share) =>
      `${req} 个请求${cost ? ` · ${cost}` : ""}${speed ? ` · ${speed}` : ""}${ttft ? ` · 首字 ${ttft}` : ""} · 命中率 ${hit} · ${share}`,
    e2eSpeedTip: "纯工具调用按端到端吞吐（输出 / 总耗时）计算，仅在此处展示，不计入均速、模型榜与速度图表统计",
    shortSpeedTip: "短尾解码请求（解码 < 1s、有效输出 < 150 token、首字占比 > 90% 或短思考摘要 < 1.5s）按端到端吞吐计算，仅在此处展示，不计入均速、模型榜与速度图表统计",
    noTtftSpeedTip: "未记录首字时间的请求按端到端吞吐计算，仅在此处展示，不计入均速、模型榜与速度图表统计",
    errorSpeedTip: "超时报错或中止的请求按端到端吞吐（输出 / 总耗时）计算，仅在此处展示，不计入均速、模型榜与速度图表统计",
    answerSpeedTip: (ans, think) => `无思考摘要，按正文 ${ans} token / 解码耗时计算（已扣除 ${think} 静默思考 token）`,
    e2eDecodeDetail: "端到端（纯工具调用，不计入均速统计）",
    shortDecodeDetail: (d) => `${d} · 端到端（短尾解码，不计入均速统计）`,
    noTtftDecodeDetail: "端到端（无首字时间，不计入均速统计）",
    errorDecodeDetail: (d) => `${d} · 端到端（异常/中止，不计入均速统计）`,
    answerDecodeDetail: (d, ans) => `${d}（仅正文 ${ans} token 测速）`,
    speedChartNote: (excluded, toolExcl = 0, shortExcl = 0, errorExcl = 0) => {
      let suffix = "";
      if (excluded > 0) {
        const parts = [];
        if (toolExcl > 0) parts.push(`纯工具 ${toolExcl}`);
        if (shortExcl > 0) parts.push(`短尾 ${shortExcl}`);
        if (errorExcl > 0) parts.push(`异常 ${errorExcl}`);
        suffix = parts.length ? `（当前已排除 ${excluded} 次：${parts.join(" · ")}）` : `（当前已排除 ${excluded} 次）`;
      }
      return `说明：无思考摘要时仅按正文 Token 测速；纯工具、短尾解码与异常中断请求仅在「请求明细」保留端到端速度，不计入均速、模型榜与速度曲线${suffix}`;
    },
    footerNote: (files, quotaInfo = false) => {
      const qNote = quotaInfo && typeof quotaInfo === "object" && quotaInfo.source === "peer_sync"
        ? `（服务端额度来自同步设备 ${quotaInfo.peer_device_name || "同步设备"} 的云端快照）`
        : quotaInfo
          ? "（服务端额度经由官方 agy CLI 异步缓存查询）"
          : "（未查询服务端额度）";
      return `只读解析本机 ${files} 个 Antigravity 会话文件 · 费用为本地估算${qNote} · 纯工具、短尾解码与异常中断仅在明细保留端到端速度，不计入速度统计`;
    },
    dedupNote: (n) => `已去重 ${n} 条 Side question 请求`,
    retry: "重试",
    themeToggle: "切换明暗主题",
    settings: {
      title: "插件设置",
      subtitle: "偏好自动保存至本机，再次打开插件时自动生效",
      saved: "已保存",
      saving: "保存中…",
      saveError: "保存失败（仅当前会话生效）",
      reset: "恢复默认",
      secDisplay: "展示与界面",
      secCharts: "图表与明细偏好",
      secAbout: "数据来源与统计说明",
      subTabDisplay: "展示与界面",
      subTabSync: "多设备与同步",
      subTabTraffic: "流量监控",
      subTabCharts: "图表与偏好",
      subTabAbout: "关于与说明",
      modelDisplayLabel: "请求明细模型样式",
      modelDisplayDesc: "控制「请求明细」中实际模型列的展示风格，悬停或展开行可查看完整模型标识",
      modelDisplayElement: "元素图标",
      modelDisplayBoth: "图标 + 名称",
      modelDisplayText: "经典圆点",
      previewRowLabel: "明细列实时预览",
      previewTableLabel: "Gemini 元素周期表",
      langLabel: "界面语言",
      langDesc: "覆盖宿主默认语言，或跟随 Antigravity / 浏览器系统语言",
      langAuto: "跟随系统",
      langZh: "简体中文",
      langEn: "English",
      defaultPeriodLabel: "默认时间范围",
      defaultPeriodDesc: "下次打开插件时自动展示的默认统计区间",
      rowsPerPageLabel: "明细每页显示条数",
      rowsPerPageDesc: "支持输入 1–500 之间的任意整数（默认 15 条，也可在明细页底部分页栏直接修改）",
      rowsSuffix: "条/页",
      autoRefreshLabel: "自动刷新间隔",
      autoRefreshDesc: "按设定周期静默检查本机新请求并自动更新，切回前台时也会自动同步；无变化时不重绘，页面隐藏、正在输入或切至设置页时自动暂停",
      autoRefreshOff: "关闭",
      autoRefreshSec: (n) => `${n} 秒`,
      serverQuotaLabel: "服务端剩余额度显示",
      serverQuotaDesc: "在「估算费用」卡片内后台异步调用官方 agy usage --json 展示 Gemini 与 Claude/GPT 5 小时/周剩余额度；页面打开时按下方周期定期检查并记录额度变化台账（支持多设备消耗感知，零凭据接触、不阻塞首屏）",
      quotaStatusOk: (tStr) => `已连接 agy CLI${tStr ? ` · 上次更新 ${tStr}` : ""}`,
      quotaStatusLoading: "正在后台调用 agy usage 查询…",
      quotaStatusMissing: "未检测到 agy CLI，已自动隐藏",
      quotaStatusOutdated: "当前 agy CLI 版本不支持 usage 子命令，请运行 agy update 升级至 v1.5.22+",
      quotaStatusAuth: "当前登录方式不支持服务端额度查询（如纯 API Key），已自动隐藏",
      quotaStatusError: "上次查询失败，将在下次间隔自动重试",
      quotaStatusPeer: (peer, tStr, localHint) =>
        `本机未直连订阅额度${localHint ? `（${localHint}）` : ""}，概览当前展示来自同步设备「${peer}」的云端快照${tStr ? ` · ${tStr}` : ""}`,
      secSync: "多设备与 Google Drive 同步",
      deviceNameLabel: "本机设备名称",
      deviceNameDesc: "用于在多设备汇总与额度对账中区分不同机器（留空则自动使用主机名）",
      deviceIdTag: (id) => `设备标识：${id}`,
      quotaRefreshLabel: "额度自动检查周期",
      quotaRefreshDesc: "仅在插件页面打开时定时检查服务端额度变化（无后台常驻任务），用于及时捕获其他设备引起的额度下降",
      quotaMin: (m) => `${m} 分钟`,
      reconcileSettleLabel: "空白沉降静默阈值",
      reconcileSettleDesc: "所有已同步设备连续无调用达到该时长后，才将此时额度快照视为已沉降的空白边界，用于夹逼校准并吸收官方计费延时（默认 10 分钟）",
      driveSyncLabel: "Google Drive 多设备云同步",
      driveSyncDesc: "通过官方 gdrive 插件 CLI 仅同步计量元数据（时间戳、模型、Token、估算费用、额度快照），绝不上传任何对话正文或提示词；活跃月份按日分片增量上传、历史月份自动按月归并，零冲突合并",
      driveFolderLabel: "云盘同步目录",
      driveFolderDesc: "所有设备共用同一个 Google Drive 文件夹名（默认 AntigravityGeminiUsage）",
      driveIntervalLabel: "自动同步间隔",
      driveIntervalDesc: "仅在页面打开且可见时触发；未变动分片自动跳过上传，已缓存远端分片跳过下载",
      driveIntervalManual: "仅手动",
      driveSyncNow: "立即同步",
      driveSyncing: "同步中…",
      driveStatusOk: (tStr, peers, sizeStr = "") => `已同步${tStr ? ` · ${tStr}` : ""}${peers > 0 ? ` · ${peers} 台其他设备` : " · 仅本机"}${sizeStr ? ` · 云端 ${sizeStr}` : ""}`,
      driveStatusIdle: "尚未同步，点击「同步云盘」初始化云盘目录",
      driveStatusDisabled: "云盘同步已关闭",
      driveStatusCliMissing: "未检测到官方 gdrive CLI，请先在插件市场添加官方 Google Drive 插件",
      driveStatusAuth: "尚未完成个人 Google Cloud OAuth 授权：请按文档用个人桌面 OAuth 客户端在终端运行一次 gdrive auth login，完成后点击「同步云盘」生效",
      driveStatusPerm: "需要确认 Google Drive 写入权限后再同步",
      driveStatusRate: (sec) => `Google Drive API 暂时触发限流，已保留本地缓存（约 ${Math.max(1, Math.ceil(sec / 60))} 分钟后自动重试，也可稍后手动点「同步云盘」）`,
      driveStatusNetError: "与 Google Drive 的网络连接瞬时中断，已自动重试并保留本地缓存；可稍后重试或点击「同步云盘」",
      driveStatusError: (msg) => `同步失败：${msg || "请稍后重试"}`,
      driveBadgeIdle: "待同步",
      driveBadgeDisabled: "已关闭",
      driveBadgeCliMissing: "未安装 gdrive",
      driveBadgeAuth: "需要授权",
      driveBadgePerm: "需要写入权限",
      driveBadgeRate: "云盘限流中",
      driveBadgeNetError: "网络瞬时中断",
      driveBadgeError: "同步失败",
      defaultXScaleLabel: "默认时间轴模式",
      defaultXScaleDesc: "「压缩空闲」自动折叠长时间无请求的空白区间，聚焦活跃时段波动",
      defaultAdditiveLabel: "累加指标默认曲线",
      defaultAdditiveDesc: "Token 与费用折线图的默认展示方式（可在图表工具栏随时切换）",
      additiveCum: "累计曲线",
      additivePerCall: "单次用量",
      semanticColorsLabel: "明细表语义着色",
      semanticColorsDesc: "按阈值或档位着色：推理档位（minimal 灰 / low 蓝 / medium 绿 / high 橙 / xhigh 红）、缓存命中率（≥90% / 50–90% / <50%）、首字（<6s / 6–15s / ≥15s）与总耗时（<10s / 10–25s / ≥25s）",
      aboutReadTitle: "本地只读与隐私同步",
      aboutReadDesc: "默认只读解析本机 Antigravity 会话日志与 SQLite，不读取 OAuth 或 API Key；服务端额度调用官方 agy CLI，多设备云同步调用官方 gdrive CLI 且只同步不含对话正文的计量元数据。",
      aboutSpeedTitle: "输出速度口径",
      aboutSpeedDesc: "稳态回复按解码阶段计算 tok/s，无思考摘要时仅计正文 Token 避免静默思考虚高；纯工具调用、异常中断与短尾解码（解码 < 1s、有效输出 < 150 token、首字占比 > 90% 或短思考摘要 < 1.5s）在明细保留端到端速度，不计入均速与速度图表。",
      aboutCostTitle: "费用估算口径",
      aboutCostDesc: "按基础单价本地估算（不叠加公开 API 的 >200K 长上下文翻倍阶梯），包含缓存读写与系统压缩调用。",
      aboutConfigTitle: "配置文件位置",
      aboutConfigDesc: "~/.config/antigravity-gemini-usage/settings.json",
    },
    traffic: {
      folderLabel: "同步目录",
      cloudLocal: (sz) => `本机云端 ${sz}`,
      peerCache: (sz, devs) => `对端缓存 ${sz}${devs > 0 ? `（${devs} 台设备）` : ""}`,
      seededNote: "已启用细粒度同步流量日志，当前展示上次同步基线；下一次同步起将自动累计压缩率、分片明细与 API 调用次数。",
      emptyTitle: "尚未产生同步流量记录",
      emptyDesc: "启用 Google Drive 多设备同步并完成首次同步后，此处会自动统计每次上传/下载字节数、gzip-9 压缩率、SHA-256 增量免传节约与 Drive API 调用次数。",
      goSyncConfig: "前往同步设置",
      kpiUploaded: "累计上传流量",
      kpiUploadedSub: (t, d7, d30) => `今日 ${t} · 近 7 天 ${d7} · 近 30 天 ${d30}`,
      kpiUploadedFoot: (mo, files, runs) => `${files} 个分片 · ${runs} 次同步${mo ? ` · 估算月均 ≈ ${mo}` : ""}`,
      kpiDownloaded: "累计下载流量",
      kpiDownloadedSub: (files, skip) => `拉取 ${files} 个分片 · 跳过未变动 ${skip} 次`,
      kpiDownloadedFoot: (sz, devs) => (devs > 0 ? `本地缓存 ${sz}（${devs} 台其他设备）` : "暂无其他设备缓存"),
      kpiEfficiency: "压缩与增量节约",
      kpiEfficiencyRaw: (raw, gz) => `原始 ${raw} → 实传 ${gz}`,
      kpiEfficiencyBpr: (bpr) => `单条均值 ~${bpr} B/请求`,
      kpiEfficiencySkip: (skipB, pct) => `SHA-256 免重传 ${skipB}${pct != null ? `（跳过率 ${pct}%）` : ""}`,
      kpiEfficiencyPending: "下次同步后自动统计压缩比",
      kpiApi: "Drive API 调用",
      kpiApiVal: (n) => `${n} 次`,
      kpiApiSub: (ok, total, fail) => `成功 ${ok} / 共 ${total} 次同步${fail > 0 ? `（失败 ${fail}）` : ""}`,
      kpiApiFoot: (d7, avg) => `近 7 天 ${d7} 次${avg != null ? ` · 平均 ${avg} 次/同步` : ""}`,
      chartTitle: "每日同步流量趋势",
      chartDays: (d) => `近 ${d} 天`,
      chartEmpty: "暂无同步流量趋势数据",
      legendUpload: "上传",
      legendDownload: "下载",
      tipUpload: "上传流量",
      tipDownload: "下载流量",
      tipSkipped: "哈希跳过节约",
      tipRuns: "同步次数",
      tipApi: "API 调用",
      shardsTitle: "本机上传分片与压缩效率",
      shardsMeta: (n, sz) => `${n} 个分片 · 云端合计 ${sz}`,
      shardsEmpty: "尚未生成本机同步分片",
      kindUsage: "用量分片",
      kindQuota: "额度台账",
      kindManifest: "设备清单",
      kindOther: "其他",
      colShard: "分片文件",
      colItems: "条目数",
      colSize: "原始 → 压缩体积",
      colPerItem: "单条体积",
      colCumUpload: "累计上传",
      colLastUpload: "上次上传",
      peerStripLabel: "其他设备本地缓存：",
      peerChipMeta: (files, sz) => `${files} 分片 · ${sz}`,
      logTitle: "最近同步流水",
      logMeta: (n) => `保留最近 ${n} 次同步记录`,
      logEmpty: "暂无同步记录",
      colTime: "时间",
      colTrigger: "方式",
      colStatus: "状态",
      colUp: "上传",
      colDn: "下载",
      colCostApi: "耗时 / API",
      colDetail: "上传内容",
      trigManual: "手动",
      trigAuto: "自动",
      stOk: "成功",
      stFail: "失败",
      stRate: "限流",
      stNet: "网络中断",
      stAuth: "需授权",
      upSkippedAll: (n) => `全部未变动（跳过 ${n}）`,
      upSkipTag: (n) => `跳过 ${n}`,
      fileUsageTag: (m, sz) => `${m || "用量"} ${sz}`,
      fileQuotaTag: (sz) => `额度 ${sz}`,
      fileManifestTag: (sz) => `清单 ${sz}`,
      showAllShards: (n) => `展开全部 ${n} 个分片`,
      collapseShards: "收起分片",
      legacyPeersNote: (peers) => `提示：同伴设备 ${peers.join("、")} 尚未升级至支持按日分片的新版插件；为避免对端数据断档，本机已暂缓清理当月旧按月分片。建议尽快更新该设备插件。`,
      showAllLog: (n) => `展开全部 ${n} 条记录`,
      collapseLog: "收起记录",
    },
    reconcile: {
      title: "多设备额度对账",
      syncNow: "同步云盘",
      syncing: "同步中…",
      sampleQuota: "采样额度",
      sampling: "采样中…",
      localTag: "本机",
      recordsShort: (n) => `${n} 次调用`,
      devicesSummary: (n) => `已合并 ${n} 台设备`,
      devicesMenuNote: "账号额度由全部同步设备共享，对账自动合并统计；点击设备可查看明细",
      viewDeviceRequests: "明细",
      kpiTrackedDrop: "已追踪扣减",
      kpiTrackedSub: (matched, unacc, calDrop = 0, calCount = 0) => {
        if (unacc > 0) return `已对账 ${matched}% · 未匹配 ${unacc}%`;
        if (calCount > 0) return `已空白校准 ${calDrop}%（${calCount} 段）· 共对齐 ${matched}%`;
        return `全部 ${matched}% 已对齐调用记录（待沉降闭合）`;
      },
      kpiReconciled: "对账区间消耗",
      kpiReconciledSub: (reqs, tok) => `${reqs} 次请求 · ${tok} Token`,
      kpiPerPctTip: "不同模型、缓存命中率与服务端计费规则下，每 1% 额度未必等价于固定 API 美元费用；此处仅作参考量级，不代表精准折算。",
      chartTitle: "额度变化与等价满窗额度",
      chartLegendQuota: "剩余额度 %",
      chartLegendEstQuota: (cppStr) => `费用反推估算 %${cppStr ? `（~${cppStr}/1%）` : ""}`,
      chartLegendFullQuota: (win, fullStr = "") => {
        const name = win === "weekly" ? "反推等价周额度" : win === "5h" ? "反推等价 5h 额度" : "反推满窗等价额度";
        return `${name}${fullStr ? `（~${fullStr}）` : ""}`;
      },
      chartSubFullQuota: (win) => (win === "weekly" ? "反推等价周额度（$）" : win === "5h" ? "反推等价 5h 额度（$）" : "反推满窗等价额度（$）"),
      chartLegendCost: "累计等价消耗",
      chartLegendQuiet: "空白沉降期",
      chartLegendUnacc: "未匹配扣减",
      zoomReset: "重置全览",
      brushHint: "左右拖动窗帘手柄缩放时间范围，拖动中间平移，双击重置",
      subTabChart: "额度曲线",
      subTabTable: "空白夹逼校准段",
      tableTitle: "空白夹逼校准段",
      tableMeta: (snaps, settleMin) => `${snaps} 个快照 · 静默阈值 ${settleMin} 分钟 · 点击展开过程快照与明细`,
      colWindow: "时间区间",
      colChange: "额度变化",
      colDevices: "涉及设备",
      colModels: "主要模型",
      colUsage: "请求 / Token",
      colCost: "等价消耗",
      colPerPct: "每 1% 参考",
      colStatus: "校准状态",
      statusConfirmed: "双重沉降校准",
      statusCalibrated: "空白夹逼校准",
      statusPartial: "边界半校准",
      statusActive: "进行中 · 未沉降",
      statusMatched: "已对账",
      statusUnaccounted: "疑似未同步设备",
      statusReset: "额度重置",
      statusTipConfirmed: "起止两端均处于全设备静默空白期，且右端经后续持平快照二次确认已完全沉降，最大限度消除了官方计费延时错位",
      statusTipCalibrated: "起止两端均处于全设备静默空白期，夹逼吸收了中途服务端计费延时与快照抖动",
      statusTipPartial: "仅一端处于静默空白期（如开始采样时正在对话或中途遇到窗口重置），可能残留少量边界延时",
      statusTipActive: (m) => `当前活跃对话段尚未进入静默空白期；全设备暂停满 ${m} 分钟后将自动闭合为校准段`,
      smallDropTip: "本段扣减幅度 < 0.5%，受百分比小数四舍五入影响，每 1% 参考折算波动较大",
      anchorLabel: (a) => (a === "confirmed" ? "双重沉降锚点" : a === "quiet" ? "空白沉降锚点" : a === "reset" ? "窗口重置起点" : "活跃过程点"),
      boundaryLeft: "左端边界",
      boundaryRight: "右端边界",
      boundarySep: "：",
      boundaryDesc: (anchor, idle) => `${anchor}（${idle}）`,
      reboundTag: "服务端回退",
      tipNearestSnap: "最近采样点",
      idleDuration: (s) => (s == null ? "无前置调用" : s < 60 ? `静默 ${Math.round(s)}s` : s < 3600 ? `静默 ${Math.round(s / 60)}m` : `静默 ${(s / 3600).toFixed(1).replace(/\.0$/, "")}h`),
      pendingPeersWarn: (peers) => `注意：同伴设备 ${peers.join("、")} 最近同步早于本段结束时间，若该期间其在离线使用，请在同步后复核`,
      subIntervalsTitle: (n) => `段内折叠的原始过程快照（${n} 段）`,
      subColTime: "快照时段",
      subColDelta: "扣减",
      subColUsage: "请求 / Token",
      subColCost: "费用",
      subColPerPct: "过程比值",
      subColSampler: "采样设备",
      tipCumCost: "窗口累计等价消耗",
      tipFullQuota: (win) => (win === "weekly" ? "反推等价周额度（收敛）" : win === "5h" ? "反推等价 5h 额度（收敛）" : "反推满窗等价额度（收敛）"),
      tipSegFullQuota: (win) => (win === "weekly" ? "本段反推周额度" : win === "5h" ? "本段反推 5h 额度" : "本段反推满窗"),
      tipEstQuota: "费用反推剩余额度",
      tipEstDiff: (d) => `${d >= 0 ? "+" : ""}${d.toFixed(2)}%`,
      tipAnchor: "快照类型",
      unaccountedTip: "该区间内服务端额度发生下降，但所有已同步设备均无对应模型调用记录，通常意味着另一台尚未安装或尚未同步的设备在此期间产生了消耗",
      resetDesc: (fromP, toP) => `窗口额度从 ${fromP}% 恢复至 ${toP}%`,
      emptyNoSnapTitle: "尚无额度快照记录",
      emptyNoSnapDesc: "点击右上角「采样额度」记录首个基准点。页面保持打开时，插件会按设定间隔（默认 5 分钟）自动采样并追踪额度变化。",
      emptyBaselineTitle: "已记录基准额度，等待下一次变化",
      emptyBaselineDesc: "当本机或其他设备消耗额度使百分比下降（或窗口重置）时，这里会自动按空白期夹逼合并校准段并绘制双曲线。",
      winLabel: (w) => (w === "5h" ? "5h 窗口" : w === "weekly" ? "周窗口" : w),
      detailDevices: "按设备拆分",
      detailModels: "按模型拆分",
      detailMeta: (by, outTok, subs) => `采样设备：${by} · 输出 Token：${outTok}${subs > 1 ? ` · 合并 ${subs} 条过程快照` : ""} · 折算值仅供参考，不代表每 1% 恒定等价`,
    },
  },
  en: {
    title: "Antigravity Gemini Usage",
    tabOverview: "Overview",
    tabRequests: "Requests",
    tabReconcile: "Reconcile",
    tabSettings: "Settings",
    allModels: "All models",
    allDevices: (n) => `All devices (${n})`,
    localDeviceOnly: (name) => `This device · ${name}`,
    multiDeviceBadge: (n) => `${n} devices`,
    localOnly: "Local only",
    updatedAt: (t, ms) => `Updated ${t}${ms != null ? ` · ${ms}ms` : ""}`,
    autoRefreshTip: (s) => (s > 0 ? `Auto-refreshes silently every ${s}s (and when returning to foreground)` : "Auto-refresh is off (use Refresh or enable in Settings)"),
    loading: "Reading local sessions…",
    refresh: "Refresh",
    periods: { "1h": "1H", today: "Today", "7d": "7D", "30d": "30D", all: "All", custom: "Custom" },
    rangeStart: "From",
    rangeEnd: "To",
    rangeApply: "Apply",
    rangeToToday: "To Today",
    rangeBounds: (minD, maxD) => `Local history: ${minD} ~ ${maxD}`,
    kpi: {
      tokens: "Tokens",
      tokenBreakdown: "Token Mix",
      cost: "Est. Cost",
      cacheHit: "Cache Hit Rate",
      input: "In",
      output: "Out",
      cache: "Cache",
      cacheReadShort: "Read",
      cacheWriteShort: "Write",
      unpriced: (n) => `${n} unpriced calls`,
      allPriced: "Local list-price estimate",
      cacheDetail: (r, d) => `${r} hit / ${d} input`,
      modelComboTip: (model, hitPct, r, d, speedStr, cnt, ttft) =>
        `${model} · Cache hit ${hitPct} (${r} / ${d})${speedStr ? ` · Speed ${speedStr} (${cnt} timed${ttft ? `, avg TTFT ${ttft}` : ""}, excl. tool/short/error)` : ""} · Click to inspect`,
      tokenTotalSub: "Total",
      quotaRefreshing: "Refreshing…",
      quotaLoadingHint: "Checking server quota via agy CLI in background…",
      quotaCached: "cached",
      quotaJustNow: "now",
      quotaRefreshTip: (timeStr, stale) =>
        `Server quota via official agy usage --json${timeStr ? ` · Updated ${timeStr}` : ""}${stale ? " (cached)" : ""} · Click to refresh`,
      quotaPeerRefreshTip: (peer, timeStr) =>
        `Server quota synced from ${peer}${timeStr ? ` · Snapshot ${timeStr}` : ""} (local agy quota unavailable) · Click to refresh`,
      quotaWin5h: "5h",
      quotaWinWeekly: "7d",
      quotaBucketTip: (group, winName, pctText, resetText) =>
        `${group} · ${winName}: ${pctText} remaining${resetText ? ` · ${resetText}` : ""}`,
      quotaResetAt: (timeText, remText) => `Resets ${timeText} (in ${remText})`,
      quotaUnused: "Unused",
    },
    metrics: {
      tokens: "Tokens",
      cost: "Cost",
      requests: "Requests",
      cache_hit: "Cache Hit",
      speed: "Speed",
      ttft_ms: "TTFT / Dur",
    },
    chartBar: "Bar chart",
    chartArea: "Line chart",
    modeCumulative: "Cumulative",
    modePerCall: "Per call",
    cacheYZoom: "Focus 90%+",
    cacheYLinear: "Linear",
    latencyDual: "Dual axis",
    latencyTtft: "TTFT only",
    latencyDuration: "Duration",
    axisTtftLeft: "TTFT (L)",
    axisDurRight: "Duration (R)",
    scaleActive: "Active time",
    scaleLinear: "Wall clock",
    badgePoints: (n) => `${n} points`,
    badgeTimed: (n) => `${n} timed`,
    badgeReqs: (n) => `${n} reqs`,
    avgRef: (v) => `Avg ${v}`,
    avgRefTtft: (v) => `Avg TTFT ${v}`,
    avgRefDur: (v) => `Avg Dur ${v}`,
    tipThisCall: "This request",
    tipCallIndex: (i) => `Request #${i}`,
    tipTokens: "Request tokens",
    tipCalls: "Requests",
    tipTtft: "TTFT",
    tipDuration: "Duration",
    tipDecode: "Decode",
    heatmapTitle: "12W Activity",
    unpricedTag: "unpriced",
    less: "Less",
    more: "More",
    weekdays: ["Mon", "", "Wed", "", "Fri", "", "Sun"],
    searchPlaceholder: "Filter model, effort, or session…",
    cols: {
      time: "Time",
      agent: "Agent",
      model: "Served Model",
      input: "Input",
      output: "Output",
      cacheHit: "Cache Hit",
      cost: "Est. Cost",
      ttft: "TTFT",
      duration: "Duration",
      speed: "Speed",
    },
    detail: {
      fullTime: "Timestamp",
      device: "Device",
      conversation: "Conversation ID",
      step: "Step Index",
      servedModel: "Served Model",
      rawModel: "Requested Model",
      effort: "Effort",
      uncachedIn: "Uncached Input",
      cacheRead: "Cache Read",
      cacheWrite: "Cache Write",
      outputSplit: "Output Split",
      outputSplitVal: (think, ans) => `Thinking ${think} · Answer ${ans}`,
      decodeTime: "Decode Time",
    },
    pageRange: (from, to, total) => `${from}–${to} of ${total}`,
    pageSizePrefix: "",
    pageSizeSuffix: "/ page",
    pagePrev: "Prev",
    pageNext: "Next",
    pageJumpHint: "Jump to page",
    pageKbdHint: "Pages",
    loadingPage: (p) => `Loading page ${p}…`,
    filtering: "Filtering all matching requests…",
    loadFailed: "Failed to load data — please retry",
    noData: "No matching requests",
    noChartData: "No usage data in this period",
    emptySlot: "No requests in this slot",
    summaryLine: (reqs, inp, out, cw, cr) =>
      `${reqs} requests · In ${inp} · Out ${out} · Cache write ${cw} · Cache read ${cr}`,
    breakdownMeta: (req, cost, speed, ttft, hit, share) =>
      `${req} reqs${cost ? ` · ${cost}` : ""}${speed ? ` · ${speed}` : ""}${ttft ? ` · TTFT ${ttft}` : ""} · Hit ${hit} · ${share}`,
    e2eSpeedTip: "Tool-only call end-to-end throughput (output / duration); shown here for reference only, excluded from averages and charts",
    shortSpeedTip: "Short-tail decode (<1s decode, <150 decode tokens, >90% TTFT, or <1.5s after thinking summary) shown as E2E throughput for reference only, excluded from averages and charts",
    noTtftSpeedTip: "No first-token timestamp recorded; shown as E2E throughput for reference only, excluded from averages and charts",
    errorSpeedTip: "Errored or canceled call end-to-end throughput (output / duration); shown here for reference only, excluded from averages and charts",
    answerSpeedTip: (ans, think) => `No streamed thinking summary; measured from ${ans} answer tokens / decode time (excluding ${think} silent thinking tokens)`,
    e2eDecodeDetail: "End-to-end (tool-only call, excluded from speed stats)",
    shortDecodeDetail: (d) => `${d} · End-to-end (short-tail decode, excluded from speed stats)`,
    noTtftDecodeDetail: "End-to-end (no TTFT recorded, excluded from speed stats)",
    errorDecodeDetail: (d) => `${d} · End-to-end (error/canceled, excluded from speed stats)`,
    answerDecodeDetail: (d, ans) => `${d} (${ans} answer tokens only)`,
    speedChartNote: (excluded, toolExcl = 0, shortExcl = 0, errorExcl = 0) => {
      let suffix = "";
      if (excluded > 0) {
        const parts = [];
        if (toolExcl > 0) parts.push(`tool-only ${toolExcl}`);
        if (shortExcl > 0) parts.push(`short-tail ${shortExcl}`);
        if (errorExcl > 0) parts.push(`error/canceled ${errorExcl}`);
        suffix = parts.length ? ` (${excluded} excluded: ${parts.join(" · ")})` : ` (${excluded} excluded in range)`;
      }
      return `Note: Silent-thinking turns use answer tokens only; tool-only, short-tail, and errored/canceled calls keep E2E speed in Requests only and are excluded from speed stats${suffix}`;
    },
    footerNote: (files, quotaInfo = false) => {
      const qNote = quotaInfo && typeof quotaInfo === "object" && quotaInfo.source === "peer_sync"
        ? ` (server quota from synced device ${quotaInfo.peer_device_name || "peer"})`
        : quotaInfo
          ? " (server quota cached asynchronously via official agy CLI)"
          : " (server quota not queried)";
      return `Read-only from ${files} local transcripts · Cost is estimated${qNote} · Tool-only, short-tail & errored calls keep E2E speed in Requests only`;
    },
    dedupNote: (n) => `${n} duplicate Side question calls removed`,
    retry: "Retry",
    themeToggle: "Toggle light/dark theme",
    settings: {
      title: "Settings",
      subtitle: "Preferences are saved locally and persist across sessions",
      saved: "Saved",
      saving: "Saving…",
      saveError: "Save failed (session only)",
      reset: "Reset defaults",
      secDisplay: "Display & Appearance",
      secCharts: "Charts & Table Preferences",
      secAbout: "Data Source & Methodology",
      subTabDisplay: "Display",
      subTabSync: "Multi-Device & Sync",
      subTabTraffic: "Sync Traffic",
      subTabCharts: "Charts & Table",
      subTabAbout: "About",
      modelDisplayLabel: "Request model display",
      modelDisplayDesc: "Style for the Served Model column in Requests; hover or expand a row for the full model ID",
      modelDisplayElement: "Element tile",
      modelDisplayBoth: "Tile + name",
      modelDisplayText: "Classic dot",
      previewRowLabel: "Live table preview",
      previewTableLabel: "Gemini Periodic Table",
      langLabel: "Interface language",
      langDesc: "Override the host locale or follow Antigravity / browser language",
      langAuto: "System",
      langZh: "简体中文",
      langEn: "English",
      defaultPeriodLabel: "Default time range",
      defaultPeriodDesc: "Initial range loaded the next time the dashboard opens",
      rowsPerPageLabel: "Rows per page",
      rowsPerPageDesc: "Enter any integer from 1 to 500 (default 15; also editable in the pagination bar)",
      rowsSuffix: "/ page",
      autoRefreshLabel: "Auto-refresh interval",
      autoRefreshDesc: "Silently checks for new local requests on an interval and on focus; skips redraws when unchanged and pauses while hidden, typing, or in Settings",
      autoRefreshOff: "Off",
      autoRefreshSec: (n) => `${n}s`,
      serverQuotaLabel: "Server quota display",
      serverQuotaDesc: "Asynchronously runs official `agy usage --json` in the background while the page is open, recording quota changes to track drops across all devices (zero credential access, non-blocking)",
      quotaStatusOk: (tStr) => `Connected via agy CLI${tStr ? ` · Updated ${tStr}` : ""}`,
      quotaStatusLoading: "Querying agy usage in background…",
      quotaStatusMissing: "agy CLI not found — hidden automatically",
      quotaStatusOutdated: "agy CLI is outdated — run `agy update` to v1.5.22+ to enable",
      quotaStatusAuth: "Current sign-in method does not expose quota (e.g. raw API key) — hidden automatically",
      quotaStatusError: "Last quota check failed; will retry automatically",
      quotaStatusPeer: (peer, tStr, localHint) =>
        `Local agy quota unavailable${localHint ? ` (${localHint})` : ""}; Overview shows synced snapshot from "${peer}"${tStr ? ` · ${tStr}` : ""}`,
      secSync: "Multi-Device & Google Drive Sync",
      deviceNameLabel: "This device name",
      deviceNameDesc: "Label shown across multi-device summaries and quota reconciliation (blank = hostname)",
      deviceIdTag: (id) => `Device ID: ${id}`,
      quotaRefreshLabel: "Quota check interval",
      quotaRefreshDesc: "Periodic server quota polling while the dashboard is open (no OS daemon), catching consumption from other devices",
      quotaMin: (m) => `${m}m`,
      reconcileSettleLabel: "Idle calibration window",
      reconcileSettleDesc: "Minimum all-device quiet period before treating a quota snapshot as a settled boundary to absorb server billing lag (default 10m)",
      driveSyncLabel: "Google Drive multi-device sync",
      driveSyncDesc: "Uses the official gdrive CLI to sync strictly metering metadata (timestamps, models, tokens, cost, quota snapshots — zero prompt/response text) in conflict-free per-device daily active shards & monthly archives",
      driveFolderLabel: "Drive folder name",
      driveFolderDesc: "Shared Google Drive folder used by all your machines (default: AntigravityGeminiUsage)",
      driveIntervalLabel: "Auto-sync interval",
      driveIntervalDesc: "Runs only while visible; skips unchanged uploads via SHA-256 and skips unchanged remote downloads",
      driveIntervalManual: "Manual",
      driveSyncNow: "Sync now",
      driveSyncing: "Syncing…",
      driveStatusOk: (tStr, peers, sizeStr = "") => `Synced${tStr ? ` · ${tStr}` : ""}${peers > 0 ? ` · ${peers} peer${peers > 1 ? "s" : ""}` : " · local only"}${sizeStr ? ` · ${sizeStr}` : ""}`,
      driveStatusIdle: "Not synced yet — click Sync Drive to initialize Drive folder",
      driveStatusDisabled: "Drive sync is turned off",
      driveStatusCliMissing: "Official gdrive CLI not found — add the official Google Drive plugin first",
      driveStatusAuth: "Personal Google Cloud OAuth not configured yet: run `gdrive auth login` once in Terminal with your Desktop OAuth client (see docs/multi-device-sync.md), then click Sync Drive",
      driveStatusPerm: "Google Drive write permission is required before syncing",
      driveStatusRate: (sec) => `Google Drive API temporarily rate-limited; cached peers preserved (retrying in ~${Math.max(1, Math.ceil(sec / 60))}m)`,
      driveStatusNetError: "Transient network drop to Google Drive (auto-retried; local cache preserved). Please retry shortly or click Sync Drive.",
      driveStatusError: (msg) => `Sync failed: ${msg || "please retry"}`,
      driveBadgeIdle: "Not synced",
      driveBadgeDisabled: "Disabled",
      driveBadgeCliMissing: "gdrive missing",
      driveBadgeAuth: "Auth required",
      driveBadgePerm: "Permission required",
      driveBadgeRate: "Rate-limited",
      driveBadgeNetError: "Network dropped",
      driveBadgeError: "Sync failed",
      defaultXScaleLabel: "Default X-axis scale",
      defaultXScaleDesc: "Active time folds long idle periods so bursts stay readable",
      defaultAdditiveLabel: "Default additive curve",
      defaultAdditiveDesc: "Initial mode for Token & Cost line charts (switchable anytime on the chart)",
      additiveCum: "Cumulative",
      additivePerCall: "Per call",
      semanticColorsLabel: "Table semantic colors",
      semanticColorsDesc: "Color-code Effort (minimal / low / medium / high / xhigh), Cache Hit (≥90% / 50–90% / <50%), TTFT (<6s / 6–15s / ≥15s), and Duration (<10s / 10–25s / ≥25s)",
      aboutReadTitle: "Local read-only & metadata sync",
      aboutReadDesc: "Reads local Antigravity transcripts and read-only SQLite safely without touching OAuth tokens or API keys; optional quota & multi-device sync delegate strictly to the official agy and gdrive CLIs (metering metadata only, zero conversation text).",
      aboutSpeedTitle: "Speed methodology",
      aboutSpeedDesc: "Steady-state replies measure decode-phase tok/s using answer tokens only when thinking is silent; tool-only, errored/canceled, and short-tail calls (<1s decode, <150 decode tokens, >90% TTFT, or <1.5s after a thinking summary) keep E2E speed in Requests only and are excluded from speed aggregates.",
      aboutCostTitle: "Cost estimation",
      aboutCostDesc: "Estimated locally with flat base rates (no >200K public API tier surcharge), including cache tokens and system compaction calls.",
      aboutConfigTitle: "Settings file",
      aboutConfigDesc: "~/.config/antigravity-gemini-usage/settings.json",
    },
    traffic: {
      folderLabel: "Drive folder",
      cloudLocal: (sz) => `Local cloud ${sz}`,
      peerCache: (sz, devs) => `Peer cache ${sz}${devs > 0 ? ` (${devs} device${devs > 1 ? "s" : ""})` : ""}`,
      seededNote: "Detailed sync traffic logging is now active (bootstrapped from your last sync). Compression ratio, per-shard stats, and API call counts will populate from the next sync onward.",
      emptyTitle: "No sync traffic recorded yet",
      emptyDesc: "Once Google Drive sync runs, this view tracks uploaded/downloaded bytes, v2 + gzip-9 compression savings, SHA-256 skip savings, and Drive API call counts.",
      goSyncConfig: "Open Sync Settings",
      kpiUploaded: "Total Uploaded",
      kpiUploadedSub: (t, d7, d30) => `Today ${t} · 7d ${d7} · 30d ${d30}`,
      kpiUploadedFoot: (mo, files, runs) => `${files} shards · ${runs} syncs${mo ? ` · Est. ~${mo}/mo` : ""}`,
      kpiDownloaded: "Total Downloaded",
      kpiDownloadedSub: (files, skip) => `${files} peer shards fetched · ${skip} skipped`,
      kpiDownloadedFoot: (sz, devs) => (devs > 0 ? `${sz} cached locally (${devs} peer${devs > 1 ? "s" : ""})` : "No peer cache yet"),
      kpiEfficiency: "Compression & Dedup",
      kpiEfficiencyRaw: (raw, gz) => `${raw} raw → ${gz} wire`,
      kpiEfficiencyBpr: (bpr) => `~${bpr} B/req`,
      kpiEfficiencySkip: (skipB, pct) => `${skipB} saved via SHA-256${pct != null ? ` (${pct}% skipped)` : ""}`,
      kpiEfficiencyPending: "Populates on next sync",
      kpiApi: "Drive API Calls",
      kpiApiVal: (n) => `${n}`,
      kpiApiSub: (ok, total, fail) => `${ok}/${total} syncs succeeded${fail > 0 ? ` (${fail} failed)` : ""}`,
      kpiApiFoot: (d7, avg) => `${d7} in last 7d${avg != null ? ` · avg ${avg}/sync` : ""}`,
      chartTitle: "Daily Sync Traffic",
      chartDays: (d) => `${d}d`,
      chartEmpty: "No daily sync traffic yet",
      legendUpload: "Upload",
      legendDownload: "Download",
      tipUpload: "Uploaded",
      tipDownload: "Downloaded",
      tipSkipped: "Saved via hash skip",
      tipRuns: "Sync runs",
      tipApi: "API calls",
      shardsTitle: "Local Shards & Compression Efficiency",
      shardsMeta: (n, sz) => `${n} shards · ${sz} in Drive`,
      shardsEmpty: "No local sync shards generated yet",
      kindUsage: "Usage",
      kindQuota: "Quota",
      kindManifest: "Manifest",
      kindOther: "Other",
      colShard: "Shard file",
      colItems: "Items",
      colSize: "Raw → Compressed",
      colPerItem: "Per item",
      colCumUpload: "Cum. uploaded",
      colLastUpload: "Last uploaded",
      peerStripLabel: "Cached peer devices:",
      peerChipMeta: (files, sz) => `${files} files · ${sz}`,
      logTitle: "Recent Sync Activity",
      logMeta: (n) => `Last ${n} sync runs`,
      logEmpty: "No sync activity yet",
      colTime: "Time",
      colTrigger: "Trigger",
      colStatus: "Status",
      colUp: "Uploaded",
      colDn: "Downloaded",
      colCostApi: "Duration / API",
      colDetail: "Uploaded Shards",
      trigManual: "Manual",
      trigAuto: "Auto",
      stOk: "OK",
      stFail: "Failed",
      stRate: "Rate-limited",
      stNet: "Net error",
      stAuth: "Auth req.",
      upSkippedAll: (n) => `Unchanged (${n} skipped)`,
      upSkipTag: (n) => `${n} skip`,
      fileUsageTag: (m, sz) => `${m || "usage"} ${sz}`,
      fileQuotaTag: (sz) => `quota ${sz}`,
      fileManifestTag: (sz) => `manifest ${sz}`,
      showAllShards: (n) => `Show all ${n} shards`,
      collapseShards: "Show fewer",
      legacyPeersNote: (peers) => `Note: Peer device(s) ${peers.join(", ")} are still on an older plugin version without daily-shard support. Keeping this month's legacy monthly shard until they update.`,
      showAllLog: (n) => `Show all ${n} runs`,
      collapseLog: "Show fewer",
    },
    reconcile: {
      title: "Multi-Device Quota Reconciliation",
      syncNow: "Sync Drive",
      syncing: "Syncing…",
      sampleQuota: "Sample Quota",
      sampling: "Sampling…",
      localTag: "This device",
      recordsShort: (n) => `${n} calls`,
      devicesSummary: (n) => `${n} devices merged`,
      devicesMenuNote: "Account quota is shared across all synced devices; click a device for requests",
      viewDeviceRequests: "Details",
      kpiTrackedDrop: "Tracked Consumption",
      kpiTrackedSub: (matched, unacc, calDrop = 0, calCount = 0) => {
        if (unacc > 0) return `${matched}% matched · ${unacc}% unaccounted`;
        if (calCount > 0) return `${calDrop}% idle-calibrated (${calCount}) · ${matched}% matched`;
        return `All ${matched}% aligned (awaiting quiet settle)`;
      },
      kpiReconciled: "Reconciled Usage",
      kpiReconciledSub: (reqs, tok) => `${reqs} reqs · ${tok} tokens`,
      kpiPerPctTip: "Each 1% of quota is not guaranteed to map linearly to a fixed API dollar amount across models, cache ratios, or server metering rules; treat this as an approximate reference only.",
      chartTitle: "Quota Trajectory & Implied Dollar Budget",
      chartLegendQuota: "Remaining %",
      chartLegendEstQuota: (cppStr) => `Cost-Implied %${cppStr ? ` (~${cppStr}/1%)` : ""}`,
      chartLegendFullQuota: (win, fullStr = "") => {
        const name = win === "weekly" ? "Implied Weekly Quota" : win === "5h" ? "Implied 5h Quota" : "Implied Full Quota";
        return `${name}${fullStr ? ` (~${fullStr})` : ""}`;
      },
      chartSubFullQuota: (win) => (win === "weekly" ? "Implied Weekly Quota ($)" : win === "5h" ? "Implied 5h Quota ($)" : "Implied Full Quota ($)"),
      chartLegendCost: "Cumulative Est. Cost",
      chartLegendQuiet: "Quiet gap",
      chartLegendUnacc: "Unaccounted",
      zoomReset: "Reset zoom",
      brushHint: "Drag curtain handles to zoom, drag window to pan, double-click to reset",
      subTabChart: "Quota Chart",
      subTabTable: "Calibration Segments",
      tableTitle: "Idle-Bracketed Calibration Segments",
      tableMeta: (snaps, settleMin) => `${snaps} snapshots · ${settleMin}m settle window · Click row for raw snapshots & breakdown`,
      colWindow: "Time Window",
      colChange: "Quota Delta",
      colDevices: "Devices",
      colModels: "Top Models",
      colUsage: "Reqs / Tokens",
      colCost: "Equiv. Cost",
      colPerPct: "Ref. / 1%",
      colStatus: "Calibration",
      statusConfirmed: "Double-Settled",
      statusCalibrated: "Idle-Calibrated",
      statusPartial: "Partial Boundary",
      statusActive: "Active · Unsettled",
      statusMatched: "Matched",
      statusUnaccounted: "Unsynced Device?",
      statusReset: "Quota Reset",
      statusTipConfirmed: "Both boundaries sit in all-device quiet gaps and the trailing edge was confirmed flat by a subsequent snapshot, absorbing billing lag",
      statusTipCalibrated: "Both boundaries sit inside all-device quiet periods, absorbing mid-burst server billing delay",
      statusTipPartial: "Only one boundary was quiet (e.g. tracking started mid-burst or hit a window reset); slight boundary lag may remain",
      statusTipActive: (m) => `Ongoing active session not yet settled; closes into a calibrated segment after ${m}m of all-device idle time`,
      smallDropTip: "Delta < 0.5% — rounding quantization makes per-1% ratios noisy",
      anchorLabel: (a) => (a === "confirmed" ? "Double-settled anchor" : a === "quiet" ? "Quiet anchor" : a === "reset" ? "Window reset" : "Active sample"),
      boundaryLeft: "Start boundary",
      boundaryRight: "End boundary",
      boundarySep: ": ",
      boundaryDesc: (anchor, idle) => `${anchor} (${idle})`,
      reboundTag: "Server rebound",
      tipNearestSnap: "Nearest snapshot",
      idleDuration: (s) => (s == null ? "No prior calls" : s < 60 ? `${Math.round(s)}s idle` : s < 3600 ? `${Math.round(s / 60)}m idle` : `${(s / 3600).toFixed(1).replace(/\.0$/, "")}h idle`),
      pendingPeersWarn: (peers) => `Note: peer device(s) ${peers.join(", ")} last synced before this segment ended; sync them to confirm global idle gaps`,
      subIntervalsTitle: (n) => `Folded raw snapshots inside this segment (${n})`,
      subColTime: "Snapshot span",
      subColDelta: "Delta",
      subColUsage: "Reqs / Tokens",
      subColCost: "Cost",
      subColPerPct: "Raw / 1%",
      subColSampler: "Sampled by",
      tipCumCost: "Window cum. equiv. cost",
      tipFullQuota: (win) => (win === "weekly" ? "Implied weekly quota" : win === "5h" ? "Implied 5h quota" : "Implied full quota"),
      tipSegFullQuota: (win) => (win === "weekly" ? "Segment implied weekly" : win === "5h" ? "Segment implied 5h" : "Segment implied full"),
      tipEstQuota: "Cost-implied remaining",
      tipEstDiff: (d) => `${d >= 0 ? "+" : ""}${d.toFixed(2)}%`,
      tipAnchor: "Sample type",
      unaccountedTip: "Server quota dropped during this interval with 0 matching calls from any synced device — another device not yet synced likely consumed quota here",
      resetDesc: (fromP, toP) => `Quota window reset from ${fromP}% to ${toP}%`,
      emptyNoSnapTitle: "No quota snapshots yet",
      emptyNoSnapDesc: "Click Sample Quota above to capture your first baseline. While open, the dashboard periodically checks and logs quota changes across devices.",
      emptyBaselineTitle: "Baseline captured — waiting for next quota change",
      emptyBaselineDesc: "As soon as quota drops (from this or another device) or resets, idle-bracketed calibration segments and dual curves will appear here.",
      winLabel: (w) => (w === "5h" ? "5h Window" : w === "weekly" ? "Weekly Window" : w),
      detailDevices: "By Device",
      detailModels: "By Model",
      detailMeta: (by, outTok, subs) => `Sampled by: ${by} · Output tokens: ${outTok}${subs > 1 ? ` · Folded ${subs} raw snapshots` : ""} · Approximate reference only (1% is non-linear)`,
    },
  },
};

function esc(v) {
  return String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function hashColor(name) {
  if (FIXED_COLORS[name]) return FIXED_COLORS[name];
  const low = String(name || "").toLowerCase();
  if (low.startsWith("claude-opus") || /^claude-\d+(?:-\d+)?-opus\b/.test(low)) return "#c2410c";
  if (low.startsWith("claude-sonnet") || /^claude-\d+(?:-\d+)?-sonnet\b/.test(low)) return "#d97706";
  if (low.startsWith("claude-haiku") || /^claude-\d+(?:-\d+)?-haiku\b/.test(low)) return "#0f766e";
  if (low.startsWith("claude")) return "#c2410c";
  if (low.startsWith("gpt-oss")) return "#059669";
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
  if (metric === "cache_hit") return `${n.toFixed(1)}%`;
  if (metric === "speed") return n > 0 ? `${Math.round(n)} tok/s` : "0";
  if (metric === "ttft_ms") return n > 0 ? `${(n / 1000).toFixed(1)}s` : "0s";
  return String(n);
}

function computeNiceYAxis(rawMax, { integerOnly = false, fixedTicks = null } = {}) {
  const defaultTicks = fixedTicks || 4;
  if (!rawMax || rawMax <= 0) return { yMax: defaultTicks, yTicks: defaultTicks };
  const target = rawMax * 1.04;
  const bases = fixedTicks ? [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8] : [1, 1.5, 2, 2.5, 5];
  const tickPrefs = fixedTicks ? [fixedTicks] : [4, 5, 3];
  const expCenter = Math.floor(Math.log10(Math.max(1e-6, target / defaultTicks)));
  const expMin = integerOnly ? Math.max(0, expCenter - 1) : expCenter - 1;
  const expMax = Math.max(expCenter + 2, integerOnly ? 1 : expCenter + 2);
  let best = null;
  for (let exp = expMin; exp <= expMax; exp++) {
    const pow = Math.pow(10, exp);
    for (const b of bases) {
      const step = b * pow;
      if (integerOnly && Math.abs(step - Math.round(step)) > 1e-6) continue;
      for (const ticks of tickPrefs) {
        const yMax = step * ticks;
        if (yMax < target - 1e-9) continue;
        const waste = (yMax - rawMax) / rawMax;
        const stepPenalty = (b === 1 || b === 2 || b === 2.5 || b === 5) ? 0 : b === 1.5 ? 0.03 : 0.045;
        const tickPenalty = ticks === 3 ? 0.02 : ticks === 5 ? 0.01 : 0;
        const score = waste + stepPenalty + tickPenalty;
        if (!best || score < best.score) {
          best = { yMax, yTicks: ticks, score };
        }
      }
    }
  }
  return best ? { yMax: best.yMax, yTicks: best.yTicks } : { yMax: target, yTicks: defaultTicks };
}

const _colorRgbCache = new Map();
let _colorProbeCtx = null;

function parseCssColorRgb(colorStr) {
  const raw = String(colorStr || "").trim();
  if (!raw) return null;
  if (_colorRgbCache.has(raw)) return _colorRgbCache.get(raw);
  let rgb = null;
  if (raw.startsWith("#")) {
    const clean = raw.slice(1);
    if (clean.length === 3 || clean.length === 4) {
      const r = parseInt(clean[0] + clean[0], 16);
      const g = parseInt(clean[1] + clean[1], 16);
      const b = parseInt(clean[2] + clean[2], 16);
      if (!Number.isNaN(r) && !Number.isNaN(g) && !Number.isNaN(b)) rgb = [r, g, b];
    } else if (clean.length === 6 || clean.length === 8) {
      const r = parseInt(clean.slice(0, 2), 16);
      const g = parseInt(clean.slice(2, 4), 16);
      const b = parseInt(clean.slice(4, 6), 16);
      if (!Number.isNaN(r) && !Number.isNaN(g) && !Number.isNaN(b)) rgb = [r, g, b];
    }
  } else {
    const m = /^rgba?\(\s*([0-9.]+%?)\s*[,\s]\s*([0-9.]+%?)\s*[,\s]\s*([0-9.]+%?)/i.exec(raw);
    if (m) {
      const ch = (tok) => (tok.endsWith("%") ? Math.round((parseFloat(tok) / 100) * 255) : Math.round(parseFloat(tok)));
      const r = ch(m[1]);
      const g = ch(m[2]);
      const b = ch(m[3]);
      if (Number.isFinite(r) && Number.isFinite(g) && Number.isFinite(b)) {
        rgb = [Math.max(0, Math.min(255, r)), Math.max(0, Math.min(255, g)), Math.max(0, Math.min(255, b))];
      }
    } else if (typeof document !== "undefined") {
      try {
        if (!_colorProbeCtx) {
          const c = document.createElement("canvas");
          c.width = 1;
          c.height = 1;
          _colorProbeCtx = c.getContext("2d", { willReadFrequently: true });
        }
        if (_colorProbeCtx) {
          _colorProbeCtx.clearRect(0, 0, 1, 1);
          _colorProbeCtx.fillStyle = "rgba(0,0,0,0)";
          _colorProbeCtx.fillStyle = raw;
          _colorProbeCtx.fillRect(0, 0, 1, 1);
          const px = _colorProbeCtx.getImageData(0, 0, 1, 1).data;
          if (px && px[3] > 0) rgb = [px[0], px[1], px[2]];
        }
      } catch {}
    }
  }
  if (_colorRgbCache.size >= 128) _colorRgbCache.clear();
  _colorRgbCache.set(raw, rgb);
  return rgb;
}

function hexToRgba(hex, alpha) {
  const rgb = parseCssColorRgb(hex || "#4f46e5");
  if (!rgb) return `rgba(79, 70, 229, ${alpha})`;
  return `rgba(${rgb[0]}, ${rgb[1]}, ${rgb[2]}, ${alpha})`;
}

/** Decode compact columnar per-request series into TypedArrays once per payload (~0.2ms for 5k points). */
function decodeSeries(raw) {
  if (!raw || raw.mode !== "per_request" || !raw.count) return null;
  const n = raw.count;
  const dt = raw.dt || [];
  const mRaw = raw.m || [];
  const tokRaw = raw.tok || [];
  const costRaw = raw.cost || [];
  const spRaw = raw.sp || [];
  const tfRaw = raw.tf || [];
  const durRaw = raw.dur || [];
  const chRaw = raw.ch || [];
  const rcRaw = Array.isArray(raw.rc) ? raw.rc : null;
  const ts = new Float64Array(n);
  const m = new Uint16Array(n);
  const tok = new Float64Array(n);
  const cost = new Float64Array(n);
  const sp = new Float64Array(n);
  const tf = new Float64Array(n);
  const dur = new Float64Array(n);
  const ch = new Float64Array(n);
  const rc = rcRaw ? new Uint32Array(n) : null;
  let cur = Number(raw.t0) || 0;
  for (let i = 0; i < n; i++) {
    cur += Number(dt[i]) || 0;
    ts[i] = cur;
    m[i] = Number(mRaw[i]) || 0;
    tok[i] = Number(tokRaw[i]) || 0;
    const c = Number(costRaw[i]);
    cost[i] = c >= 0 ? c / 100000 : NaN;
    const s = Number(spRaw[i]);
    sp[i] = s > 0 ? s : NaN;
    const f = Number(tfRaw[i]);
    tf[i] = f > 0 ? f : NaN;
    const dVal = Number(durRaw[i]);
    dur[i] = dVal > 0 ? dVal : NaN;
    const hRaw = chRaw[i];
    const h = hRaw != null ? Number(hRaw) : NaN;
    ch[i] = Number.isFinite(h) && h >= 0 ? h / 100 : NaN;
    if (rc) rc[i] = Math.max(1, Number(rcRaw[i]) || 1);
  }
  return {
    models: raw.models || [],
    n,
    rawCount: Number(raw.raw_count) || n,
    bucketed: Boolean(raw.bucketed),
    ts,
    m,
    tok,
    cost,
    sp,
    tf,
    dur,
    ch,
    rc,
  };
}

/** Pixel-exact min-max decimation on precomputed pixel X coords: preserves 100% of peaks/valleys. */
function decimatePixelColumns(pxArr, ys, maxCols) {
  const n = pxArr.length;
  if (n <= maxCols * 2) {
    return { px: pxArr, val: ys, len: n, decimated: false };
  }
  const outX = [];
  const outY = [];
  let bucketCol = Math.floor(pxArr[0]);
  let firstIdx = 0;
  let minIdx = 0;
  let maxIdx = 0;
  let lastIdx = 0;

  const flush = () => {
    const chosen = [firstIdx];
    if (minIdx !== firstIdx) chosen.push(minIdx);
    if (maxIdx !== firstIdx && maxIdx !== minIdx) chosen.push(maxIdx);
    if (lastIdx !== firstIdx && lastIdx !== minIdx && lastIdx !== maxIdx) chosen.push(lastIdx);
    chosen.sort((a, b) => a - b);
    for (let k = 0; k < chosen.length; k++) {
      const idx = chosen[k];
      outX.push(pxArr[idx]);
      outY.push(ys[idx]);
    }
  };

  for (let i = 1; i < n; i++) {
    const col = Math.floor(pxArr[i]);
    if (col === bucketCol) {
      if (ys[i] < ys[minIdx]) minIdx = i;
      if (ys[i] > ys[maxIdx]) maxIdx = i;
      lastIdx = i;
    } else {
      flush();
      bucketCol = col;
      firstIdx = minIdx = maxIdx = lastIdx = i;
    }
  }
  flush();
  return { px: Float64Array.from(outX), val: Float64Array.from(outY), len: outX.length, decimated: true };
}

/** O(log N) binary search returning index of element in sorted array closest to target. */
function nearestSortedIndex(arr, target) {
  let lo = 0;
  let hi = arr.length - 1;
  if (hi <= 0) return 0;
  if (target <= arr[0]) return 0;
  if (target >= arr[hi]) return hi;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    const v = arr[mid];
    if (v === target) return mid;
    if (v < target) lo = mid + 1;
    else hi = mid - 1;
  }
  return Math.abs(arr[lo] - target) < Math.abs(arr[hi] - target) ? lo : hi;
}

/** Draw Fritsch-Carlson monotone cubic curve onto Canvas2D path (never overshoots below baseline). */
function traceMonotoneCanvas(ctx, px, py, len, baseY, topY) {
  if (len === 0) return;
  ctx.moveTo(px[0], py[0]);
  if (len === 1) return;
  if (len > 420) {
    for (let i = 1; i < len; i++) ctx.lineTo(px[i], py[i]);
    return;
  }
  const dx = new Float64Array(len - 1);
  const m = new Float64Array(len - 1);
  for (let i = 0; i < len - 1; i++) {
    const d = px[i + 1] - px[i];
    dx[i] = d > 1e-6 ? d : 1e-6;
    m[i] = (py[i + 1] - py[i]) / dx[i];
  }
  const t = new Float64Array(len);
  t[0] = m[0];
  t[len - 1] = m[len - 2];
  for (let i = 1; i < len - 1; i++) {
    if (m[i - 1] * m[i] <= 0) {
      t[i] = 0;
    } else {
      const w1 = 2 * dx[i] + dx[i - 1];
      const w2 = dx[i] + 2 * dx[i - 1];
      t[i] = (w1 + w2) / (w1 / m[i - 1] + w2 / m[i]);
    }
  }
  for (let i = 0; i < len - 1; i++) {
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
  const clampY = (y) => (y < topY ? topY : y > baseY ? baseY : y);
  for (let i = 0; i < len - 1; i++) {
    const h = dx[i] / 3;
    ctx.bezierCurveTo(
      px[i] + h,
      clampY(py[i] + t[i] * h),
      px[i + 1] - h,
      clampY(py[i + 1] - t[i + 1] * h),
      px[i + 1],
      py[i + 1]
    );
  }
}

function formatAxisTime(ms, spanMs) {
  const d = new Date(ms);
  const mo = String(d.getMonth() + 1).padStart(2, "0");
  const da = String(d.getDate()).padStart(2, "0");
  const hh = String(d.getHours()).padStart(2, "0");
  const mm = String(d.getMinutes()).padStart(2, "0");
  const ss = String(d.getSeconds()).padStart(2, "0");
  if (spanMs <= 12 * 60 * 1000) return `${hh}:${mm}:${ss}`;
  if (spanMs <= 26 * 3600 * 1000) return `${hh}:${mm}`;
  if (spanMs <= 4 * 86400 * 1000) return `${mo}/${da} ${hh}:${mm}`;
  return `${mo}/${da}`;
}

function formatAxisTickLabels(tickTimes, spanMs) {
  const fmt = (ms, mode) => {
    const d = new Date(ms);
    const mo = String(d.getMonth() + 1).padStart(2, "0");
    const da = String(d.getDate()).padStart(2, "0");
    const hh = String(d.getHours()).padStart(2, "0");
    const mm = String(d.getMinutes()).padStart(2, "0");
    const ss = String(d.getSeconds()).padStart(2, "0");
    if (mode === "hms") return `${hh}:${mm}:${ss}`;
    if (mode === "mdhm") return `${mo}/${da} ${hh}:${mm}`;
    if (mode === "mdhms") return `${mo}/${da} ${hh}:${mm}:${ss}`;
    return formatAxisTime(ms, spanMs);
  };
  let labels = tickTimes.map((ms) => fmt(ms, "auto"));
  const hasDup = (arr) => arr.some((v, i) => i > 0 && v === arr[i - 1]);
  if (hasDup(labels)) {
    const mode = spanMs <= 26 * 3600 * 1000 ? "hms" : "mdhm";
    labels = tickTimes.map((ms) => fmt(ms, mode));
    if (hasDup(labels)) {
      labels = tickTimes.map((ms) => fmt(ms, "mdhms"));
    }
  }
  return labels;
}

function formatFullTipTime(ms) {
  const d = new Date(ms);
  const mo = String(d.getMonth() + 1).padStart(2, "0");
  const da = String(d.getDate()).padStart(2, "0");
  const hh = String(d.getHours()).padStart(2, "0");
  const mm = String(d.getMinutes()).padStart(2, "0");
  const ss = String(d.getSeconds()).padStart(2, "0");
  return `${mo}-${da} ${hh}:${mm}:${ss}`;
}

const ICONS = {
  brand: `<svg width="19" height="19" viewBox="0 0 128 128" fill="none"><defs><clipPath id="agu-gem-c"><path d="M64 4 C65.4 4 66.6 5 67 6.5 C73.2 34.5 93.5 54.8 121.5 61 C123 61.4 124 62.6 124 64 C124 65.4 123 66.6 121.5 67 C93.5 73.2 73.2 93.5 67 121.5 C66.6 123 65.4 124 64 124 C62.6 124 61.4 123 61 121.5 C54.8 93.5 34.5 73.2 6.5 67 C5 66.6 4 65.4 4 64 C4 62.6 5 61.4 6.5 61 C34.5 54.8 54.8 34.5 61 6.5 C61.4 5 62.6 4 64 4 Z"/></clipPath><linearGradient id="agu-gem-b" x1="15%" y1="15%" x2="92%" y2="85%"><stop offset="0%" stop-color="#4285F4"/><stop offset="55%" stop-color="#3186FF"/><stop offset="100%" stop-color="#1A73E8"/></linearGradient><radialGradient id="agu-gem-r" cx="44%" cy="14%" r="44%"><stop offset="0%" stop-color="#EA4335"/><stop offset="55%" stop-color="#EA4335" stop-opacity="0.96"/><stop offset="100%" stop-color="#EA4335" stop-opacity="0"/></radialGradient><radialGradient id="agu-gem-g" cx="44%" cy="88%" r="45%"><stop offset="0%" stop-color="#34A853"/><stop offset="52%" stop-color="#34A853" stop-opacity="0.96"/><stop offset="100%" stop-color="#34A853" stop-opacity="0"/></radialGradient><radialGradient id="agu-gem-y" cx="14%" cy="50%" r="46%"><stop offset="0%" stop-color="#FBBC04"/><stop offset="52%" stop-color="#FBBC04" stop-opacity="0.98"/><stop offset="100%" stop-color="#FBBC04" stop-opacity="0"/></radialGradient><radialGradient id="agu-gem-bh" cx="84%" cy="50%" r="52%"><stop offset="0%" stop-color="#3186FF"/><stop offset="58%" stop-color="#3186FF" stop-opacity="0.95"/><stop offset="100%" stop-color="#3186FF" stop-opacity="0"/></radialGradient></defs><g clip-path="url(#agu-gem-c)"><rect width="128" height="128" fill="url(#agu-gem-b)"/><rect width="128" height="128" fill="url(#agu-gem-r)"/><rect width="128" height="128" fill="url(#agu-gem-g)"/><rect width="128" height="128" fill="url(#agu-gem-y)"/><rect width="128" height="128" fill="url(#agu-gem-bh)"/></g></svg>`,
  overview: `<svg width="13.5" height="13.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></svg>`,
  list: `<svg width="13.5" height="13.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/><line x1="8" y1="18" x2="21" y2="18"/><circle cx="4" cy="6" r="1"/><circle cx="4" cy="12" r="1"/><circle cx="4" cy="18" r="1"/></svg>`,
  reconcile: `<svg width="13.5" height="13.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v18"/><path d="M5 7h14"/><path d="M3 15l3-8 3 8a3 3 0 0 1-6 0z"/><path d="M15 15l3-8 3 8a3 3 0 0 1-6 0z"/></svg>`,
  cloud: `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 10h-1.26A8 8 0 1 0 9 20h9a5 5 0 0 0 0-10z"/></svg>`,
  device: `<svg width="12.5" height="12.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="4" width="20" height="13" rx="2"/><line x1="8" y1="21" x2="16" y2="21"/><line x1="12" y1="17" x2="12" y2="21"/></svg>`,
  settings: `<svg width="13.5" height="13.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33h.01a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82v.01a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>`,
  check: `<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>`,
  refresh: `<svg width="13.5" height="13.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><polyline points="21 3 21 9 15 9"/></svg>`,
  refreshSm: `<svg width="10.5" height="10.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><polyline points="21 3 21 9 15 9"/></svg>`,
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
  let hostLang = (adapter.initialLang || (navigator.language || "zh")).toLowerCase().startsWith("zh") ? "zh" : "en";
  const initialSettings = readLocalSettings() || { ...DEFAULT_SETTINGS };

  const defaultFetchLimit = adapter.defaultLimit || 250;
  const MAX_CHART_SERIES = 12;

  const state = {
    lang: initialSettings.lang === "auto" ? hostLang : initialSettings.lang,
    activeTab: "overview", // "overview" | "requests" | "reconcile" | "settings"
    settings: initialSettings,
    settingsHydrated: false,
    settingsSaveState: "", // "" | "saving" | "saved" | "error"
    settingsSaveError: "",
    period: adapter.initialPeriod || "default",
    prevPeriod: null,
    prevCustomStart: "",
    prevCustomEnd: "",
    source: adapter.initialSource || "all",
    device: adapter.initialDevice || "all",
    customStart: adapter.initialStart || "",
    customEnd: adapter.initialEnd || "",
    rangeOpen: adapter.initialPeriod === "custom",
    metric: "tokens",
    additiveMode: initialSettings.default_additive_mode, // "cumulative" | "per_call"
    cacheYScale: "zoom", // "zoom" (90-100% expanded) | "linear"
    latencyMode: "dual", // "dual" (TTFT left + Duration right) | "ttft" | "duration"
    xScale: initialSettings.default_x_scale, // "active" | "linear"
    chartType: "area",
    heatmapMetric: "tokens",
    selectedSeries: adapter.initialModel || null,
    selectedDay: null,
    search: adapter.initialSearch || "",
    page: 1,
    fetchOffset: 0,
    fetchLimit: defaultFetchLimit,
    expandedKey: null,
    reconcileSeriesKey: "",
    reconcileSubTab: "chart",
    reconcileZoom: {},
    expandedIntervalKey: null,
    settingsSubTab: "display",
    trafficDays: 14,
    trafficShardsExpanded: false,
    trafficLogExpanded: false,
    data: null,
    quota: null,
    quotaLoading: false,
    driveSync: null,
    driveSyncLoading: false,
    decodedSeries: null,
    decodedRawRef: null,
    loading: false,
    error: null,
    lastLatencyMs: null,
    themeOverride: adapter.initialTheme || null,
  };

  if (state.themeOverride === "dark" || state.themeOverride === "light") {
    document.documentElement.setAttribute("data-theme", state.themeOverride);
  }

  let fetchSeq = 0;
  let navSeq = 0;
  let quotaFetchSeq = 0;
  let quotaBootSynced = false;
  let syncFetchSeq = 0;
  let syncClickPending = false;
  let driveSyncAutoAttempted = false;
  let saveSeq = 0;
  let pendingSettingsReload = false;
  let destroyed = false;
  let savedBadgeTimer = null;
  let pageFetchTimer = null;
  let autoRefreshTimer = null;
  let multiDeviceTimer = null;
  let activeFetchController = null;
  let silentRefreshInFlight = false;
  let pendingForceReload = false;
  let pendingHydration = false;
  let pendingDeferredRender = false;
  let pendingDeferredKeepScroll = true;
  let lastDataFingerprint = "";
  let lastFetchCompletedAt = 0;
  let tooltipEl = null;
  let resizeObserver = null;
  let chartRenderTimer = null;
  let searchTimer = null;
  let hoverRafId = 0;
  let reconHoverRafId = 0;
  let reconBrushRafId = 0;
  let reconActiveDragCleanup = null;
  let reconDragActive = false;
  let pendingQuotaViewUpdate = false;
  let pendingQuotaViewReason = "quota";
  let lastValidReconcile = null;
  let reconcileStale = false;
  let reconcileNeedsRefreshOnVisit = false;
  let inFlightIncludesReconcile = false;
  let lastValidTraffic = null;
  let trafficStale = false;
  let inFlightIncludesTraffic = false;
  let searchComposing = false;
  let pendingSearchRender = false;
  let isPointerDown = false;
  let pendingBlurCommit = null;
  let darkMediaQuery = null;
  let onDarkMediaChange = null;

  function cancelPendingChartWork({ abortDrag = false } = {}) {
    if (abortDrag && reconActiveDragCleanup) {
      const fn = reconActiveDragCleanup;
      reconActiveDragCleanup = null;
      fn(true);
    }
    clearTimeout(chartRenderTimer);
    chartRenderTimer = null;
    if (hoverRafId) {
      cancelAnimationFrame(hoverRafId);
      hoverRafId = 0;
    }
    if (reconHoverRafId) {
      cancelAnimationFrame(reconHoverRafId);
      reconHoverRafId = 0;
    }
    if (reconBrushRafId) {
      cancelAnimationFrame(reconBrushRafId);
      reconBrushRafId = 0;
    }
  }

  const hasOpenDevDropdown = () => Boolean(mount.querySelector(".recon-dev-dropdown[open]"));

  function drainDeferredUpdates() {
    if (destroyed || isPointerDown || reconDragActive || isEditableFocused() || hasOpenDevDropdown()) return;
    if (pendingDeferredRender && state.data) {
      pendingDeferredRender = false;
      const keepScr = pendingDeferredKeepScroll;
      const scrollY = keepScr ? window.scrollY : 0;
      render();
      if (keepScr && scrollY > 0) window.scrollTo(0, scrollY);
    }
    if (pendingForceReload && !state.loading && !silentRefreshInFlight && state.settingsSaveState !== "saving") {
      pendingForceReload = false;
      pendingHydration = false;
      pendingQuotaViewUpdate = false;
      void refresh({ keepScroll: true, silent: true, forceReload: true });
      return;
    }
    if (pendingHydration && !state.loading && !silentRefreshInFlight && state.settingsSaveState !== "saving") {
      pendingHydration = false;
      void refresh({ keepScroll: true, silent: true, ignoreAutoOff: true, retryWhenReady: true });
      return;
    }
    if (pendingQuotaViewUpdate) {
      const reason = pendingQuotaViewReason;
      pendingQuotaViewUpdate = false;
      pendingQuotaViewReason = "quota";
      updateQuotaViewsInPlace(reason);
    }
  }

  function computeDataFingerprint(data) {
    if (!data) return "";
    const tot = data.totals || {};
    const models = (data.models || [])
      .map((m) => `${m.model}:${m.requests}:${m.tokens}:${m.cost ?? ""}:${m.cache_hit ?? 0}:${m.avg_speed ?? 0}:${m.avg_ttft_ms ?? 0}:${m.avg_duration_ms ?? 0}`)
      .join(",");
    const reqs = (data.requests || [])
      .map((r) => `${r.conversation}|${r.step ?? ""}|${r.time}|${r.model}|${r.output ?? 0}|${r.thinking_tokens ?? 0}|${r.answer_tokens ?? 0}|${r.duration_ms ?? 0}|${r.ttft_ms ?? 0}|${r.speed ?? 0}|${r.speed_kind || ""}|${r.cost ?? ""}`)
      .join(";");
    const ser = data.series || {};
    const sCount = ser.count || 0;
    const sTail = sCount > 0
      ? `${ser.t0 || 0}:${ser.dt?.[sCount - 1] ?? 0}:${ser.tok?.[sCount - 1] ?? 0}:${ser.sp?.[sCount - 1] ?? 0}:${ser.tf?.[sCount - 1] ?? 0}:${ser.dur?.[sCount - 1] ?? 0}:${ser.ch?.[sCount - 1] ?? ""}`
      : "0";
    const recon = data.reconciliation || {};
    const reconSig = recon.omitted
      ? "omitted"
      : `${recon.settle_sec ?? 0}:${recon.snapshots_total ?? 0}:${recon.unaccounted_total ?? 0}:${recon.unaccounted_episodes_total ?? 0}:${(recon.series || [])
          .map((s) => {
            const cal = s.calibration_summary || {};
            const topEp = Array.isArray(s.episodes) && s.episodes.length ? s.episodes[0] : null;
            return `${s.key}:${s.last_ts ?? 0}:${s.current_pct}:${s.interval_count}:${s.reconciled_cost}:${(s.episodes || []).length}:${cal.mode || ""}:${cal.calibrated_count ?? 0}:${cal.unaccounted_count ?? 0}:${cal.total_drop_pct ?? 0}:${cal.total_cost ?? 0}:${cal.calibrated_avg_cost_per_pct ?? ""}:${topEp ? `${topEp.start_ts}-${topEp.end_ts}-${topEp.calibration}-${topEp.sub_count}` : ""}`;
          })
          .join(",")}`;
    const ds = data.drive_sync || {};
    const dsSig = `${ds.enabled ? 1 : 0}:${ds.folder_name || ""}:${ds.status || ""}:${ds.last_sync_at || 0}:${ds.last_attempt_at || 0}:${ds.backoff_until || 0}:${ds.traffic?.omitted ? 1 : 0}:${ds.traffic?.totals?.sync_runs || 0}:${ds.traffic?.totals?.bytes_uploaded || 0}:${ds.traffic?.windows?.today?.up_b || 0}:${(ds.legacy_peers || []).join(",")}`;
    const devSig = `${data.device || "all"}:${(data.devices || []).map((d) => `${d.device_id}:${d.device_name}:${d.records}`).join(",")}`;
    return [
      data.period || "",
      data.start_date || "",
      data.end_date || "",
      data.source || "",
      devSig,
      reconSig,
      dsSig,
      data.requests_total ?? 0,
      data.requests_matched ?? 0,
      data.requests_offset ?? 0,
      data.files ?? 0,
      data.errors ?? 0,
      data.side_question_duplicates ?? 0,
      tot.requests ?? 0,
      tot.tokens ?? 0,
      tot.input ?? 0,
      tot.output ?? 0,
      tot.cache_read ?? 0,
      tot.cache_write ?? 0,
      tot.cost ?? 0,
      tot.cost_unknown ?? 0,
      tot.avg_speed ?? 0,
      tot.speed_count ?? 0,
      tot.speed_e2e_excluded ?? 0,
      tot.speed_tool_excluded ?? 0,
      tot.speed_short_excluded ?? 0,
      tot.speed_error_excluded ?? 0,
      tot.avg_ttft_ms ?? 0,
      tot.conversations ?? 0,
      tot.active_days ?? 0,
      sCount,
      sTail,
      models,
      reqs,
      JSON.stringify(data.settings || {}),
    ].join("\x1f");
  }

  function isEditableFocused() {
    if (typeof document === "undefined") return false;
    const el = document.activeElement;
    if (!el) return false;
    const tag = (el.tagName || "").toUpperCase();
    return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || Boolean(el.isContentEditable);
  }

  const BG_POLL_PAUSE_MS = 60 * 1000;
  let windowFocused = typeof document !== "undefined" && typeof document.hasFocus === "function" ? document.hasFocus() : true;
  let mountVisible = true;
  let bgPaused = typeof document !== "undefined" && Boolean(document.hidden);
  let bgPauseTimer = null;
  let bgGraceUntil = (typeof document !== "undefined" && document.hidden) ? 0 : Date.now() + BG_POLL_PAUSE_MS;
  let pendingBgReload = false;
  let pendingPointerResume = false;
  let lastActivityGraceBumpAt = 0;
  let mountVisibilityObserver = null;

  function isForegroundActive() {
    if (typeof document !== "undefined" && document.hidden) return false;
    return mountVisible && (windowFocused || Date.now() < bgGraceUntil);
  }

  function armBgPauseTimer(delayMs = BG_POLL_PAUSE_MS) {
    if (bgPauseTimer) {
      clearTimeout(bgPauseTimer);
      bgPauseTimer = null;
    }
    const waitMs = Math.max(500, Number(delayMs) || BG_POLL_PAUSE_MS);
    bgPauseTimer = setTimeout(() => {
      bgPauseTimer = null;
      if (destroyed) return;
      if (!isForegroundActive()) {
        bgPaused = true;
        clearTimeout(autoRefreshTimer);
        autoRefreshTimer = null;
        clearTimeout(multiDeviceTimer);
        multiDeviceTimer = null;
      } else if (!windowFocused && !(typeof document !== "undefined" && document.hidden)) {
        armBgPauseTimer(Math.max(500, bgGraceUntil - Date.now()));
      }
    }, waitMs);
  }

  function extendVisibleGrace({ allowResume = false } = {}) {
    if (destroyed || (typeof document !== "undefined" && document.hidden) || !mountVisible) return;
    bgGraceUntil = Date.now() + BG_POLL_PAUSE_MS;
    if (allowResume && bgPaused) {
      syncBackgroundPollState({ fromResume: true });
    } else if (!windowFocused && !bgPaused) {
      armBgPauseTimer(BG_POLL_PAUSE_MS);
    }
  }

  function syncBackgroundPollState({ fromResume = false, deferSilentRefresh = false } = {}) {
    if (destroyed) return;
    if (typeof document !== "undefined" && document.hidden) {
      if (bgPauseTimer) {
        clearTimeout(bgPauseTimer);
        bgPauseTimer = null;
      }
      bgGraceUntil = 0;
      bgPaused = true;
      pendingPointerResume = false;
      clearTimeout(autoRefreshTimer);
      autoRefreshTimer = null;
      clearTimeout(multiDeviceTimer);
      multiDeviceTimer = null;
      return;
    }
    if (!mountVisible) {
      bgGraceUntil = 0;
      if (!bgPaused && !bgPauseTimer) {
        armBgPauseTimer(BG_POLL_PAUSE_MS);
      }
      return;
    }
    // Visible panel (!document.hidden && mountVisible):
    // Grant fresh 60s grace whenever resuming (e.g. switching back via Magpie sidebar or Antigravity aux_pane without iframe focus)
    if (fromResume && !windowFocused) {
      bgGraceUntil = Date.now() + BG_POLL_PAUSE_MS;
    }
    if (windowFocused || Date.now() < bgGraceUntil) {
      const wasPaused = bgPaused;
      bgPaused = false;
      if (windowFocused) {
        if (bgPauseTimer) {
          clearTimeout(bgPauseTimer);
          bgPauseTimer = null;
        }
      } else {
        armBgPauseTimer(Math.max(500, bgGraceUntil - Date.now()));
      }
      if (fromResume && (wasPaused || pendingBgReload || pendingHydration) && !deferSilentRefresh && state.data) {
        let started = false;
        if (pendingBgReload) {
          pendingBgReload = false;
          pendingHydration = false;
          // Call refresh() directly so if temporarily blocked (e.g. search input focused), refresh() queues pendingForceReload instead of dropping it
          void refresh({ keepScroll: true, silent: true, forceReload: true });
          started = true;
        } else if (pendingHydration) {
          pendingHydration = false;
          void refresh({ keepScroll: true, silent: true, ignoreAutoOff: true, retryWhenReady: true });
          started = true;
        } else {
          started = triggerForegroundRefresh();
        }
        maybeRefreshQuota();
        maybeAutoSyncDrive();
        if (!started) scheduleAutoRefresh();
        scheduleMultiDeviceTimer();
      } else if (fromResume) {
        if (pendingDeferredRender) drainDeferredUpdates();
        if (!autoRefreshTimer) scheduleAutoRefresh();
        if (!multiDeviceTimer) scheduleMultiDeviceTimer();
      }
      return;
    }
    // Visible but unfocused window/iframe past grace window: pause after 60s of inactivity & zero new requests
    if (!bgPaused && !bgPauseTimer) {
      armBgPauseTimer(BG_POLL_PAUSE_MS);
    }
  }

  function canRunSilentRefresh({ forceReload = false, ignoreAutoOff = false } = {}) {
    if (!state.data) return false;
    if (typeof document !== "undefined" && document.hidden) return false;
    if (bgPaused) return false;
    if (!forceReload && !ignoreAutoOff && (state.settings.auto_refresh_sec || 0) <= 0) return false;
    if (!forceReload && !ignoreAutoOff && state.activeTab === "settings") return false;
    if (state.loading || silentRefreshInFlight || searchTimer || pageFetchTimer) return false;
    if (state.settingsSaveState === "saving") return false;
    if (isPointerDown || reconDragActive || isEditableFocused() || hasOpenDevDropdown()) return false;
    return true;
  }

  function scheduleAutoRefresh() {
    clearTimeout(autoRefreshTimer);
    autoRefreshTimer = null;
    if ((typeof document !== "undefined" && document.hidden) || bgPaused) return;
    const sec = state.settings.auto_refresh_sec || 0;
    if (sec <= 0) return;
    autoRefreshTimer = setTimeout(() => {
      autoRefreshTimer = null;
      if ((typeof document !== "undefined" && document.hidden) || bgPaused) return;
      if (canRunSilentRefresh()) {
        void refresh({ keepScroll: true, silent: true });
      } else {
        scheduleAutoRefresh();
      }
    }, sec * 1000);
  }

  function flushPendingBlurCommit() {
    if (!pendingBlurCommit) return Promise.resolve();
    const item = pendingBlurCommit;
    pendingBlurCommit = null;
    let res;
    if (typeof item === "function") res = item();
    else if (item && typeof item.run === "function") res = item.run();
    return Promise.resolve(res);
  }

  function adoptCachedQuota(quota) {
    if (!quota || typeof quota !== "object") return false;
    const cur = state.quota;
    // Never let a synced peer fallback overwrite an active local agy_cli snapshot
    if (cur && cur.status === "ok" && cur.source !== "peer_sync" && quota.source === "peer_sync") {
      return false;
    }
    const curTs = Number(cur?.last_attempt_at || cur?.fetched_at || 0);
    const nextTs = Number(quota.last_attempt_at || quota.fetched_at || 0);
    if (
      !cur ||
      nextTs > curTs ||
      (nextTs === curTs && (cur.status !== quota.status || cur.source !== quota.source)) ||
      (cur.status !== "ok" && quota.status === "ok")
    ) {
      state.quota = quota;
      return true;
    }
    return false;
  }

  function hasPassedQuotaReset(quota) {
    if (!quota || quota.status !== "ok" || !Array.isArray(quota.groups)) return false;
    // Check max(fetched_at, last_attempt_at) so a failed attempt after reset never bypasses backoff!
    const checkedMs = Math.max(Number(quota.fetched_at || 0), Number(quota.last_attempt_at || 0)) * 1000;
    const nowMs = Date.now();
    for (const g of quota.groups) {
      for (const b of g.buckets || []) {
        const frac = Number(b.remaining_fraction ?? 1);
        if (frac >= 0.999 || !b.reset_time) continue;
        const resetMs = Date.parse(b.reset_time);
        if (Number.isFinite(resetMs) && resetMs <= nowMs && checkedMs < resetMs) {
          return true;
        }
      }
    }
    return false;
  }

  function quotaNeedsRefresh() {
    if (!state.settings.show_server_quota || !adapter.fetchQuota) return false;
    if (state.quotaLoading) return false;
    const q = state.quota;
    if (!q) return true;
    const nowSec = Date.now() / 1000;
    const attemptTs = Number(q.last_attempt_at || q.fetched_at || 0);
    const cfgTtl = Number(state.settings.quota_refresh_sec || 300);
    const isPeerFallback = q.source === "peer_sync";
    const localUnavail = q.status === "unavailable" || (isPeerFallback && q.local_status === "unavailable");
    const ttlSec = q.status === "ok" && !q.stale && !isPeerFallback ? cfgTtl : Number(q.ttl_sec || cfgTtl);
    // Always refresh if a reset boundary has already passed since last fetch (only when local CLI works)
    if (!localUnavail && hasPassedQuotaReset(q) && (attemptTs <= 0 || nowSec - attemptTs >= 30)) {
      return true;
    }
    // Strictly respect configured cooldown (default 5m) so we never over-poll
    if (attemptTs > 0 && nowSec - attemptTs < ttlSec) {
      quotaBootSynced = true;
      return false;
    }
    // Never keep retrying missing/outdated/API-key local CLI while open
    if (localUnavail) {
      return !quotaBootSynced;
    }
    // Multi-device aware: once cooldown elapses while page is open, check again even if
    // THIS device had no new calls — so drops from other devices are detected & logged!
    return true;
  }

  function getEffectiveTraffic(ds) {
    const raw = ds && ds.traffic;
    if (raw && !raw.omitted) return raw;
    if (lastValidTraffic) {
      return raw && raw.totals
        ? { ...lastValidTraffic, totals: { ...(lastValidTraffic.totals || {}), ...raw.totals } }
        : lastValidTraffic;
    }
    return raw || {};
  }

  function adoptDriveSyncStatus(ds) {
    if (!ds || typeof ds !== "object") return false;
    const cur = state.driveSync;
    const curTs = Number(cur?.last_attempt_at || cur?.last_sync_at || 0);
    const nextTs = Number(ds.last_attempt_at || ds.last_sync_at || 0);
    const settingsReset = Boolean(cur) && (cur.enabled !== ds.enabled || cur.folder_name !== ds.folder_name);
    const trafficUpgrade =
      Boolean(cur) &&
      nextTs >= curTs &&
      Boolean(ds.traffic) &&
      !ds.traffic.omitted;
    const sameTsUpgrade =
      Boolean(cur) &&
      nextTs === curTs &&
      (cur.status !== ds.status ||
        cur.enabled !== ds.enabled ||
        cur.folder_name !== ds.folder_name ||
        JSON.stringify(cur.legacy_peers || []) !== JSON.stringify(ds.legacy_peers || []));
    if (!cur || nextTs > curTs || sameTsUpgrade || trafficUpgrade || settingsReset) {
      let nextDs = ds;
      if (ds.traffic && !ds.traffic.omitted) {
        lastValidTraffic = ds.traffic;
        trafficStale = false;
      } else if (ds.traffic && ds.traffic.omitted) {
        if (lastValidTraffic) {
          const prevTot = lastValidTraffic.totals || {};
          const nextTot = ds.traffic.totals || {};
          if (
            Number(nextTot.sync_runs || 0) !== Number(prevTot.sync_runs || 0) ||
            Number(nextTot.bytes_uploaded || 0) !== Number(prevTot.bytes_uploaded || 0)
          ) {
            trafficStale = true;
          }
          nextDs = {
            ...ds,
            traffic: { ...lastValidTraffic, omitted: true, totals: { ...prevTot, ...nextTot } },
          };
        }
      }
      state.driveSync = nextDs;
      return true;
    }
    return false;
  }

  function updateQuotaViewsInPlace(reason = "quota") {
    if (!state.data) return;
    if (state.activeTab === "overview") {
      const oldCell = mount.querySelector("#kpi-cost-cell");
      if (oldCell) {
        const tpl = document.createElement("template");
        tpl.innerHTML = renderCostKpiCell(state.data).trim();
        const nextCell = tpl.content.firstElementChild;
        if (nextCell) {
          oldCell.replaceWith(nextCell);
          bindQuotaEvents();
        }
      }
      const footerSpan = mount.querySelector(".foot > span:first-child");
      if (footerSpan) {
        footerSpan.textContent = t().footerNote(state.data.files ?? 0, hasActiveQuotaDisplay() ? state.quota : false);
      }
    } else if (state.activeTab === "settings") {
      if (state.settingsSubTab === "traffic") {
        if (reason !== "sync") return;
        if (isPointerDown) {
          pendingQuotaViewUpdate = true;
          pendingQuotaViewReason = "sync";
        } else {
          render();
        }
        return;
      }
      const statusEl = mount.querySelector("#settings-quota-status");
      if (statusEl) {
        const tpl = document.createElement("template");
        tpl.innerHTML = renderSettingsQuotaStatus().trim();
        const nextEl = tpl.content.firstElementChild;
        if (nextEl) statusEl.replaceWith(nextEl);
      }
      const syncStatusEl = mount.querySelector("#settings-drive-status");
      if (syncStatusEl) {
        const tpl = document.createElement("template");
        tpl.innerHTML = renderSettingsDriveStatus().trim();
        const nextEl = tpl.content.firstElementChild;
        if (nextEl) syncStatusEl.replaceWith(nextEl);
      }
      const dsCur = state.driveSync || state.data?.drive_sync || {};
      const syncBtnEl = mount.querySelector("[data-action='sync-drive']");
      if (syncBtnEl) {
        const st = t().settings;
        const canSync = Boolean(state.settings.drive_sync_enabled && dsCur.cli_available);
        syncBtnEl.disabled = Boolean(state.driveSyncLoading) || !canSync;
        syncBtnEl.classList.toggle("spinning", Boolean(state.driveSyncLoading));
        syncBtnEl.textContent = state.driveSyncLoading ? st.driveSyncing : st.driveSyncNow;
      }
      const upBytes = Number(dsCur.traffic?.totals?.bytes_uploaded || 0);
      const trafficTab = mount.querySelector("[data-settings-subtab='traffic']");
      if (trafficTab && upBytes > 0) {
        let trafficPill = trafficTab.querySelector(".settings-subtab-pill");
        if (!trafficPill) {
          trafficPill = document.createElement("span");
          trafficPill.className = "settings-subtab-pill num";
          trafficTab.appendChild(trafficPill);
        }
        trafficPill.textContent = formatBytes(upBytes);
      }
    } else if (state.activeTab === "reconcile") {
      if (isPointerDown || reconDragActive || hasOpenDevDropdown()) {
        pendingQuotaViewUpdate = true;
        pendingQuotaViewReason = reason;
      } else {
        render();
      }
    }
  }

  function quotaBucketFingerprint(q) {
    if (!q || q.status !== "ok" || !Array.isArray(q.groups)) return "";
    return q.groups
      .map((g) => `${g.short_name || g.name}:${(g.buckets || []).map((b) => `${b.window || b.id}=${b.remaining_fraction}@${b.reset_time || ""}`).join(",")}`)
      .join("|");
  }

  async function refreshQuota({ force = false } = {}) {
    if (destroyed || !adapter.fetchQuota || !state.settings.show_server_quota) return;
    if (state.quotaLoading && !force) return;
    const seq = ++quotaFetchSeq;
    const prevFp = quotaBucketFingerprint(state.quota);
    quotaBootSynced = true;
    state.quotaLoading = true;
    updateQuotaViewsInPlace();
    const activitySig = state.data?.activity_sig || "";
    let shouldReloadReport = false;
    try {
      const res = await adapter.fetchQuota({ force, activitySig });
      if (seq !== quotaFetchSeq) return;
      if (res && typeof res === "object") {
        // Preserve synced peer fallback gauges in Overview when local agy CLI is unavailable
        if (
          res.status !== "ok" &&
          state.quota &&
          state.quota.status === "ok" &&
          state.quota.source === "peer_sync" &&
          Array.isArray(state.quota.groups) &&
          state.quota.groups.length > 0
        ) {
          state.quota = {
            ...state.quota,
            local_status: res.status || "unavailable",
            local_reason: res.reason || "",
            local_message: res.message || "",
            last_attempt_at: res.last_attempt_at || Date.now() / 1000,
            ttl_sec: res.ttl_sec || state.quota.ttl_sec || 1800,
            needs_refresh: false,
          };
        } else {
          state.quota = res;
        }
        const nextFp = quotaBucketFingerprint(res);
        if (res.status === "ok") {
          reconcileNeedsRefreshOnVisit = true;
          if (force || nextFp !== prevFp) {
            reconcileStale = true;
          }
          if (force || nextFp !== prevFp || state.activeTab === "reconcile") {
            shouldReloadReport = true;
          }
        }
      }
    } catch {
      if (seq !== quotaFetchSeq) return;
      if (!state.quota) {
        state.quota = {
          status: "error",
          reason: "fetch_failed",
          last_attempt_at: Date.now() / 1000,
          ttl_sec: 300,
          activity_sig: activitySig,
          groups: [],
        };
      } else {
        state.quota = {
          ...state.quota,
          stale: true,
          last_attempt_at: Date.now() / 1000,
          ttl_sec: 300,
        };
      }
    } finally {
      if (seq === quotaFetchSeq) {
        state.quotaLoading = false;
        updateQuotaViewsInPlace("quota");
        scheduleMultiDeviceTimer();
        if (shouldReloadReport && state.data) {
          if (!force && ((typeof document !== "undefined" && document.hidden) || bgPaused)) {
            pendingBgReload = true;
          } else {
            void refresh({ keepScroll: true, silent: !force, forceReload: true });
          }
        }
      }
    }
  }

  function maybeRefreshQuota() {
    if ((typeof document !== "undefined" && document.hidden) || bgPaused) return;
    if (!quotaNeedsRefresh()) return;
    void refreshQuota({ force: false });
  }

  function driveSyncNeedsAutoRun() {
    if (!adapter.syncDrive || !state.settings.drive_sync_enabled) return false;
    if (state.driveSyncLoading) return false;
    const intervalSec = Number(state.settings.drive_sync_interval_sec ?? 600);
    if (intervalSec <= 0) return false;
    const ds = state.driveSync || state.data?.drive_sync;
    if (!ds || !ds.cli_available) return false;
    if (ds.status === "cli_missing" || ds.status === "disabled") return false;
    if ((ds.status === "auth_required" || ds.status === "permission_required") && driveSyncAutoAttempted) {
      return false;
    }
    const nowSec = Date.now() / 1000;
    const backoffUntil = Number(ds.backoff_until || 0);
    if (backoffUntil > 0 ? backoffUntil > nowSec : (ds.backoff_remaining_sec || 0) > 0) return false;
    const lastAttempt = Number(ds.last_attempt_at || 0);
    if (lastAttempt > 0 && nowSec - lastAttempt < intervalSec) return false;
    return true;
  }

  async function triggerDriveSync({ force = false } = {}) {
    if (destroyed || !adapter.syncDrive) return;
    if (state.driveSyncLoading && !force) return;
    const seq = ++syncFetchSeq;
    driveSyncAutoAttempted = true;
    state.driveSyncLoading = true;
    updateQuotaViewsInPlace("sync");
    const prevPeerCount = Math.max(0, (state.data?.devices?.length || 1) - 1);
    let shouldReload = false;
    try {
      const res = await adapter.syncDrive({ force });
      if (seq !== syncFetchSeq) return;
      if (res && typeof res === "object") {
        if (res.traffic && !res.traffic.omitted) {
          lastValidTraffic = res.traffic;
          trafficStale = false;
        }
        state.driveSync = res;
        if (state.data) state.data.drive_sync = res;
        const nextPeerCount = Number(res.stats?.peers ?? prevPeerCount);
        if (res.status === "ok") {
          reconcileStale = true;
          if (force || (res.stats && res.stats.downloaded > 0) || nextPeerCount !== prevPeerCount) {
            shouldReload = true;
          }
        }
      }
    } catch (err) {
      if (seq !== syncFetchSeq) return;
      state.driveSync = {
        ...(state.driveSync || state.data?.drive_sync || {}),
        status: "error",
        reason: "exec_error",
        message: err?.message || String(err),
        last_attempt_at: Date.now() / 1000,
      };
    } finally {
      if (seq === syncFetchSeq) {
        state.driveSyncLoading = false;
        updateQuotaViewsInPlace("sync");
        scheduleMultiDeviceTimer();
        if (shouldReload && state.data) {
          if (!force && ((typeof document !== "undefined" && document.hidden) || bgPaused)) {
            pendingBgReload = true;
          } else {
            void refresh({ keepScroll: true, silent: !force, forceReload: true });
          }
        }
      }
    }
  }

  function maybeAutoSyncDrive() {
    if ((typeof document !== "undefined" && document.hidden) || bgPaused) return;
    if (!driveSyncNeedsAutoRun()) return;
    void triggerDriveSync({ force: false });
  }

  function scheduleMultiDeviceTimer() {
    clearTimeout(multiDeviceTimer);
    multiDeviceTimer = null;
    if ((typeof document !== "undefined" && document.hidden) || bgPaused) return;
    const nowSec = Date.now() / 1000;
    let nextDelaySec = Infinity;
    const localQuotaUnavail = state.quota?.status === "unavailable" || (state.quota?.source === "peer_sync" && state.quota?.local_status === "unavailable");
    if (state.settings.show_server_quota && adapter.fetchQuota && !localQuotaUnavail) {
      const qTtl = Number(state.settings.quota_refresh_sec || 300);
      const qAttempt = Number(state.quota?.last_attempt_at || state.quota?.fetched_at || 0);
      const qRem = qAttempt > 0 ? Math.max(15, qTtl - (nowSec - qAttempt) + 2) : 15;
      nextDelaySec = Math.min(nextDelaySec, qRem);
    }
    const dInt = Number(state.settings.drive_sync_interval_sec ?? 600);
    const ds = state.driveSync || state.data?.drive_sync;
    if (
      state.settings.drive_sync_enabled &&
      adapter.syncDrive &&
      dInt > 0 &&
      ds?.cli_available &&
      ds?.status !== "auth_required" &&
      ds?.status !== "permission_required"
    ) {
      const dAttempt = Number(ds.last_attempt_at || 0);
      const backoffRem = ds.backoff_until ? Math.max(0, Number(ds.backoff_until) - nowSec) : Number(ds.backoff_remaining_sec || 0);
      const dRem = Math.max(20, backoffRem, dAttempt > 0 ? dInt - (nowSec - dAttempt) + 2 : 20);
      nextDelaySec = Math.min(nextDelaySec, dRem);
    }
    if (!Number.isFinite(nextDelaySec) || nextDelaySec > 3600) return;
    multiDeviceTimer = setTimeout(() => {
      multiDeviceTimer = null;
      maybeRefreshQuota();
      maybeAutoSyncDrive();
      scheduleMultiDeviceTimer();
    }, Math.round(nextDelaySec * 1000));
  }

  function applySettingsToRuntime(nextSettings, { isHydration = false, deferQuotaRefresh = false } = {}) {
    const prevRefreshSec = state.settings ? state.settings.auto_refresh_sec : null;
    const prevShowQuota = state.settings ? state.settings.show_server_quota : null;
    state.settings = sanitizeSettings(nextSettings);
    writeLocalSettings(state.settings);
    state.lang = state.settings.lang === "auto" ? hostLang : state.settings.lang;
    if (isHydration) {
      state.xScale = state.settings.default_x_scale;
      state.additiveMode = state.settings.default_additive_mode;
    }
    if (prevRefreshSec !== state.settings.auto_refresh_sec) {
      scheduleAutoRefresh();
    }
    if (!deferQuotaRefresh && state.settings.show_server_quota && prevShowQuota === false) {
      maybeRefreshQuota();
    }
    scheduleMultiDeviceTimer();
  }

  function hydrateSettingsFromData(data) {
    if (!data || !data.settings) return;
    if (!state.settingsHydrated) {
      state.settingsHydrated = true;
      applySettingsToRuntime(data.settings, { isHydration: true });
      return;
    }
    // Sync external settings changes on Refresh when no local save is in flight
    if (state.settingsSaveState !== "saving") {
      applySettingsToRuntime(data.settings, { isHydration: false });
    }
  }

  function buildSettingsSaveBadgeInnerHtml() {
    const st = t().settings;
    if (state.settingsSaveState === "saving") {
      return `<span class="saved-badge saving">${esc(st.saving)}</span>`;
    }
    if (state.settingsSaveState === "saved") {
      return `<span class="saved-badge saved">${ICONS.check}<span>${esc(st.saved)}</span></span>`;
    }
    if (state.settingsSaveState === "error") {
      return `<span class="saved-badge error" title="${esc(state.settingsSaveError)}">${esc(st.saveError)}</span>`;
    }
    return "";
  }

  function updateSettingsSaveBadgeInPlace() {
    const slot = mount.querySelector("#settings-save-badge");
    if (!slot) return false;
    slot.innerHTML = buildSettingsSaveBadgeInnerHtml();
    return true;
  }

  async function updateSettings(patch, { reset = false } = {}) {
    if (destroyed) return;
    let effectivePatch = patch || {};
    if (!reset && pendingBlurCommit && pendingBlurCommit.patch) {
      effectivePatch = { ...pendingBlurCommit.patch, ...effectivePatch };
    }
    pendingBlurCommit = null;
    const prev = state.settings;
    const optimistic = reset ? { ...DEFAULT_SETTINGS } : sanitizeSettings(effectivePatch, prev);
    const rowsChanged = optimistic.rows_per_page !== prev.rows_per_page;
    const needsDataReload = Boolean(
      reset ||
      optimistic.device_name !== prev.device_name ||
      optimistic.drive_sync_folder !== prev.drive_sync_folder ||
      optimistic.show_server_quota !== prev.show_server_quota ||
      optimistic.drive_sync_enabled !== prev.drive_sync_enabled ||
      optimistic.reconcile_settle_sec !== prev.reconcile_settle_sec
    );
    if (needsDataReload) {
      pendingSettingsReload = true;
    }
    applySettingsToRuntime(optimistic, { isHydration: false, deferQuotaRefresh: Boolean(adapter.saveSettings) });
    if (rowsChanged) {
      state.page = 1;
      state.expandedKey = null;
    }
    if (reset || effectivePatch.default_x_scale !== undefined) {
      state.xScale = state.settings.default_x_scale;
    }
    if (reset || effectivePatch.default_additive_mode !== undefined) {
      state.additiveMode = state.settings.default_additive_mode;
    }
    if (state.data) {
      state.data.settings = { ...state.settings };
    }
    state.settingsSaveState = adapter.saveSettings ? "saving" : "saved";
    state.settingsSaveError = "";
    clearTimeout(savedBadgeTimer);
    render();

    if (!adapter.saveSettings) {
      savedBadgeTimer = setTimeout(() => {
        if (destroyed) return;
        if (state.settingsSaveState === "saved") {
          state.settingsSaveState = "";
          if (state.activeTab === "settings" && !updateSettingsSaveBadgeInPlace() && !isEditableFocused()) {
            render();
          }
        }
      }, 2000);
      return;
    }

    const seq = ++saveSeq;
    try {
      // Send full optimistic snapshot on non-reset saves (omitting read-only device_id) so concurrent edits never lose earlier fields
      const { device_id: _omitDevId, ...savePayload } = optimistic;
      const saved = await adapter.saveSettings(reset ? { reset: true } : savePayload);
      if (destroyed || seq !== saveSeq) return;
      let changedFromOptimistic = false;
      if (saved && typeof saved === "object") {
        const sanitized = sanitizeSettings(saved);
        changedFromOptimistic = JSON.stringify(sanitized) !== JSON.stringify(state.settings);
        applySettingsToRuntime(sanitized, { isHydration: false });
        if (state.data) state.data.settings = { ...state.settings };
      }
      state.settingsSaveState = "saved";
      if (changedFromOptimistic && !isEditableFocused()) {
        render();
      } else if (state.activeTab === "settings" && !updateSettingsSaveBadgeInPlace() && !isEditableFocused()) {
        render();
      }
      const doReload = pendingSettingsReload;
      pendingSettingsReload = false;
      if (doReload && state.data) {
        reconcileStale = true;
        reconcileNeedsRefreshOnVisit = true;
        trafficStale = true;
        pendingForceReload = false;
        void refresh({ keepScroll: true, silent: true, forceReload: true });
      } else {
        drainDeferredUpdates();
      }
      if (state.settings.show_server_quota && prev.show_server_quota === false) {
        maybeRefreshQuota();
      }
      savedBadgeTimer = setTimeout(() => {
        if (destroyed) return;
        if (seq === saveSeq && state.settingsSaveState === "saved") {
          state.settingsSaveState = "";
          if (state.activeTab === "settings" && !updateSettingsSaveBadgeInPlace() && !isEditableFocused()) {
            render();
          }
        }
      }, 2200);
    } catch (err) {
      if (destroyed || seq !== saveSeq) return;
      pendingSettingsReload = false;
      state.settingsSaveState = "error";
      state.settingsSaveError = err?.message || String(err);
      if (state.activeTab === "settings" && !updateSettingsSaveBadgeInPlace() && !isEditableFocused()) {
        render();
      }
      drainDeferredUpdates();
    }
  }

  if (typeof window !== "undefined" && window.matchMedia) {
    try {
      darkMediaQuery = window.matchMedia("(prefers-color-scheme: dark)");
      onDarkMediaChange = () => {
        if (!state.data) return;
        if (!state.themeOverride) {
          const themeBtn = mount.querySelector("[data-action='theme']");
          if (themeBtn) themeBtn.innerHTML = isDarkActive() ? ICONS.sun : ICONS.moon;
        }
        if (state.activeTab === "overview") renderChartCanvas();
        else if (state.activeTab === "reconcile") renderReconcileChartCanvas();
      };
      if (darkMediaQuery.addEventListener) darkMediaQuery.addEventListener("change", onDarkMediaChange);
    } catch {}
  }

  function getDecodedSeries(data) {
    if (!data || !data.series) return null;
    if (state.decodedRawRef !== data.series) {
      state.decodedRawRef = data.series;
      state.decodedSeries = decodeSeries(data.series);
    }
    return state.decodedSeries;
  }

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
    const singleDay = state.period === "today" || ((state.period === "1h" || state.period === "custom") && state.data && state.data.start_date === state.data.end_date);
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

  function getDesiredRequestFilter() {
    return {
      model: state.selectedSeries || "",
      q: state.search.trim(),
    };
  }

  function isServerFilterSynced(data) {
    if (!data) return false;
    if ((data.device || "all") !== (state.device || "all")) {
      return false;
    }
    if (state.selectedDay) {
      if (data.period !== "custom" || data.start_date !== state.selectedDay || data.end_date !== state.selectedDay) {
        return false;
      }
    }
    const rf = data.requests_filter || { model: "", q: "" };
    const want = getDesiredRequestFilter();
    return (rf.model || "") === want.model && (rf.q || "") === want.q;
  }

  function needsServerRefetch(data) {
    if (!data) return true;
    if ((data.device || "all") !== (state.device || "all")) {
      return true;
    }
    if (state.selectedDay) {
      if (data.period !== "custom" || data.start_date !== state.selectedDay || data.end_date !== state.selectedDay) {
        return true;
      }
    }
    const rf = data.requests_filter || { model: "", q: "" };
    const loadedModel = rf.model || "";
    const loadedQ = rf.q || "";
    const want = getDesiredRequestFilter();
    if (loadedModel === want.model && loadedQ === want.q) return false;

    const winStart = data.requests_offset || 0;
    const loadedCount = (data.requests || []).length;
    const totalCount = data.requests_total ?? loadedCount;
    const matchedCount = data.requests_matched ?? totalCount;

    if (winStart === 0 && !loadedModel && !loadedQ && loadedCount >= totalCount) {
      return false;
    }
    if (winStart === 0 && loadedModel && loadedModel === want.model && !loadedQ && loadedCount >= matchedCount) {
      return false;
    }
    return true;
  }

  /** Compute a page-aligned server window so winSize is ALWAYS an exact multiple of pageSize (<= 2000). */
  function alignedPageWindow(sliceStart, pageSize) {
    const safeSize = Math.max(1, Math.min(500, Math.floor(Number(pageSize) || 15)));
    const maxPagesInCap = Math.max(1, Math.floor(2000 / safeSize));
    const desiredPages = Math.max(5, Math.ceil(defaultFetchLimit / safeSize));
    const pagesPerWin = Math.min(maxPagesInCap, desiredPages);
    const winSize = pagesPerWin * safeSize;
    const offset = Math.floor(Math.max(0, sliceStart) / winSize) * winSize;
    return { offset, limit: winSize };
  }

  function buildPageItems(current, total) {
    if (total <= 7) {
      const arr = [];
      for (let i = 1; i <= total; i++) arr.push(i);
      return arr;
    }
    if (current <= 4) return [1, 2, 3, 4, 5, "…", total];
    if (current >= total - 3) return [1, "…", total - 4, total - 3, total - 2, total - 1, total];
    return [1, "…", current - 1, current, current + 1, "…", total];
  }

  function computeRequestsPagination(data) {
    const pageSize = state.settings.rows_per_page || 15;
    const allReqs = (data && data.requests) || [];
    const winStart = (data && data.requests_offset) || 0;
    const winEnd = winStart + allReqs.length;
    const q = state.search.trim().toLowerCase();
    const synced = isServerFilterSynced(data);
    const refetchFilter = needsServerRefetch(data);

    if (synced) {
      const totalItems = data.requests_matched ?? data.requests_total ?? allReqs.length;
      const totalPages = Math.max(1, Math.ceil(totalItems / pageSize));
      const page = Math.min(Math.max(1, state.page), totalPages);
      const sliceStart = (page - 1) * pageSize;
      const sliceEnd = Math.min(totalItems, sliceStart + pageSize);
      const needsPageFetch = totalItems > 0 && (sliceStart < winStart || sliceEnd > winEnd);
      const shown = needsPageFetch ? [] : allReqs.slice(sliceStart - winStart, sliceEnd - winStart);
      const hasFilter = Boolean(state.selectedSeries || q);
      const summaryTot = hasFilter && data.requests_summary ? data.requests_summary : (data.totals || {});
      return {
        pageSize,
        totalItems,
        totalPages,
        page,
        sliceStart,
        sliceEnd,
        shown,
        summaryTot,
        needsPageFetch,
        pendingFilter: false,
      };
    }

    if (!refetchFilter) {
      const filtered = allReqs.filter((r) => {
        if (state.selectedDay && r.day !== state.selectedDay) return false;
        if (state.selectedSeries && r.model !== state.selectedSeries) return false;
        if (q) {
          const hay = `${r.model} ${r.raw_model || ""} ${r.agent || ""} ${r.effort || ""} ${r.conversation || ""} ${r.device_name || ""}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });
      const totalItems = filtered.length;
      const totalPages = Math.max(1, Math.ceil(totalItems / pageSize));
      const page = Math.min(Math.max(1, state.page), totalPages);
      const sliceStart = (page - 1) * pageSize;
      const sliceEnd = Math.min(totalItems, sliceStart + pageSize);
      let inp = 0;
      let out = 0;
      let cw = 0;
      let cr = 0;
      for (let i = 0; i < filtered.length; i++) {
        const r = filtered[i];
        inp += r.input || 0;
        out += r.output || 0;
        cw += r.cache_write || 0;
        cr += r.cache_read || 0;
      }
      return {
        pageSize,
        totalItems,
        totalPages,
        page,
        sliceStart,
        sliceEnd,
        shown: filtered.slice(sliceStart, sliceEnd),
        summaryTot: { requests: totalItems, input: inp, output: out, cache_write: cw, cache_read: cr },
        needsPageFetch: false,
        pendingFilter: false,
      };
    }

    return {
      pageSize,
      totalItems: 0,
      totalPages: 1,
      page: 1,
      sliceStart: 0,
      sliceEnd: 0,
      shown: [],
      summaryTot: (data && data.totals) || {},
      needsPageFetch: false,
      pendingFilter: true,
    };
  }

  function scrollRequestsTopIfBelow() {
    const sec = mount.querySelector(".requests-section");
    if (!sec) return;
    const rect = sec.getBoundingClientRect();
    if (rect.top < 12) {
      window.scrollTo({ top: Math.max(0, window.scrollY + rect.top - 12), behavior: "instant" });
    }
  }

  function goToPage(targetPage, { scrollToTable = true, debounceFetch = false } = {}) {
    if (!state.data) return;
    const cur = computeRequestsPagination(state.data);
    const next = Math.min(Math.max(1, Math.floor(Number(targetPage) || 1)), cur.totalPages);
    if (next === state.page && !cur.needsPageFetch) return;
    state.page = next;
    state.expandedKey = null;
    clearTimeout(pageFetchTimer);
    pageFetchTimer = null;
    const nextPg = computeRequestsPagination(state.data);
    if (nextPg.needsPageFetch) {
      const win = alignedPageWindow(nextPg.sliceStart, nextPg.pageSize);
      state.fetchOffset = win.offset;
      state.fetchLimit = win.limit;
      state.loading = true;
      render();
      if (scrollToTable) scrollRequestsTopIfBelow();
      if (debounceFetch) {
        pageFetchTimer = setTimeout(() => {
          pageFetchTimer = null;
          void refresh({ keepScroll: true });
        }, 90);
      } else {
        void refresh({ keepScroll: true });
      }
    } else {
      render();
      if (scrollToTable) scrollRequestsTopIfBelow();
    }
  }

  async function refresh({ keepScroll = true, silent = false, forceReload = false, ignoreAutoOff = false, retryWhenReady = false } = {}) {
    if (destroyed) return;
    if (silent) {
      if (!canRunSilentRefresh({ forceReload, ignoreAutoOff })) {
        if (forceReload) {
          pendingForceReload = true;
        } else if (retryWhenReady) {
          pendingHydration = true;
        } else {
          scheduleAutoRefresh();
        }
        return;
      }
      silentRefreshInFlight = true;
    } else {
      clearTimeout(searchTimer);
      searchTimer = null;
      clearTimeout(pageFetchTimer);
      pageFetchTimer = null;
      silentRefreshInFlight = false;
      pendingForceReload = false;
      pendingHydration = false;
      state.loading = true;
      state.error = null;
      updateLoadingIndicator();
    }
    clearTimeout(autoRefreshTimer);
    autoRefreshTimer = null;
    if (activeFetchController) {
      try { activeFetchController.abort(); } catch {}
      activeFetchController = null;
    }
    const fetchCtrl = typeof AbortController !== "undefined" ? new AbortController() : null;
    activeFetchController = fetchCtrl;
    const seq = ++fetchSeq;
    const start = performance.now();
    const wantFilter = getDesiredRequestFilter();
    const wantReconcile = state.activeTab === "reconcile";
    const wantTraffic = state.activeTab === "settings" && state.settingsSubTab === "traffic";
    inFlightIncludesReconcile = wantReconcile;
    inFlightIncludesTraffic = wantTraffic;
    try {
      const data = await adapter.fetchData({
        period: state.period,
        start: state.period === "custom" ? state.customStart : "",
        end: state.period === "custom" ? state.customEnd : "",
        source: state.source,
        device: state.device,
        limit: state.fetchLimit,
        offset: state.fetchOffset,
        model: wantFilter.model,
        q: wantFilter.q,
        includeReconcile: wantReconcile,
        includeTraffic: wantTraffic,
        bypassCache: Boolean(forceReload),
        signal: fetchCtrl ? fetchCtrl.signal : undefined,
      });
      if (destroyed || seq !== fetchSeq) return;
      if (data.reconciliation && !data.reconciliation.omitted) {
        lastValidReconcile = data.reconciliation;
        reconcileStale = false;
        reconcileNeedsRefreshOnVisit = false;
      }
      if (data.drive_sync?.traffic && !data.drive_sync.traffic.omitted) {
        lastValidTraffic = data.drive_sync.traffic;
        trafficStale = false;
      }
      const hadError = Boolean(state.error);
      const nextFp = computeDataFingerprint(data);
      const unchanged = silent && !hadError && Boolean(state.data) && nextFp === lastDataFingerprint;
      state.data = data;
      lastDataFingerprint = nextFp;
      lastFetchCompletedAt = Date.now();
      state.lastLatencyMs = Math.max(1, Math.round(performance.now() - start));
      if (silent) {
        silentRefreshInFlight = false;
      } else {
        state.loading = false;
      }
      state.error = null;
      if (!unchanged && !(typeof document !== "undefined" && document.hidden) && mountVisible && !windowFocused) {
        // Live requests arrived while visible side panel is unfocused -> keep 60s grace window alive!
        extendVisibleGrace();
      }
      if (unchanged) {
        if (data.quota && adoptCachedQuota(data.quota)) {
          updateQuotaViewsInPlace("quota");
        }
        if (data.drive_sync) adoptDriveSyncStatus(data.drive_sync);
        const subEl = mount.querySelector(".brand-sub");
        if (subEl) {
          subEl.textContent = t().updatedAt(formatUpdatedTime(data.generated_at), state.lastLatencyMs);
        }
        maybeRefreshQuota();
        maybeAutoSyncDrive();
        scheduleAutoRefresh();
        scheduleMultiDeviceTimer();
        return;
      }
      hydrateSettingsFromData(data);
      if (data.quota) adoptCachedQuota(data.quota);
      if (data.drive_sync) adoptDriveSyncStatus(data.drive_sync);
      if (data.device) state.device = data.device;
      if (data.period && state.period === "default") {
        state.period = data.period;
      }
      if (data.period === "custom") {
        if (data.start_date) state.customStart = data.start_date;
        if (data.end_date) state.customEnd = data.end_date;
      }
      if (state.selectedSeries && !(data.models || []).some((m) => m.model === state.selectedSeries)) {
        state.selectedSeries = null;
        state.page = 1;
        state.fetchOffset = 0;
        if (data.requests_filter && data.requests_filter.model && (data.requests_total || 0) > 0) {
          void refresh({ keepScroll });
          return;
        }
      }
      const pgCheck = computeRequestsPagination(data);
      if (state.page !== pgCheck.page) {
        state.page = pgCheck.page;
      }
      if (state.activeTab === "requests" && pgCheck.pendingFilter) {
        void refresh({ keepScroll });
        return;
      }
      if (state.activeTab === "requests" && pgCheck.needsPageFetch) {
        const win = alignedPageWindow(pgCheck.sliceStart, pgCheck.pageSize);
        if (win.offset !== state.fetchOffset || win.limit !== state.fetchLimit) {
          state.fetchOffset = win.offset;
          state.fetchLimit = win.limit;
          void refresh({ keepScroll });
          return;
        }
      }
      if (searchComposing && state.activeTab === "requests") {
        pendingSearchRender = true;
      } else if (silent && (isPointerDown || reconDragActive || isEditableFocused() || hasOpenDevDropdown())) {
        pendingDeferredRender = true;
        pendingDeferredKeepScroll = Boolean(keepScroll);
      } else {
        pendingDeferredRender = false;
        const scrollY = keepScroll ? window.scrollY : 0;
        render();
        if (keepScroll && scrollY > 0) window.scrollTo(0, scrollY);
      }
      maybeRefreshQuota();
      maybeAutoSyncDrive();
      scheduleAutoRefresh();
      scheduleMultiDeviceTimer();
    } catch (err) {
      if (destroyed || seq !== fetchSeq || err?.name === "AbortError") return;
      if (silent) {
        silentRefreshInFlight = false;
        scheduleAutoRefresh();
        return;
      }
      state.loading = false;
      state.error = err?.message || String(err);
      render();
      scheduleAutoRefresh();
    } finally {
      if (activeFetchController === fetchCtrl) {
        activeFetchController = null;
      }
      if (seq === fetchSeq) {
        inFlightIncludesReconcile = false;
        inFlightIncludesTraffic = false;
        if (silent) silentRefreshInFlight = false;
      }
      if (!destroyed && pendingForceReload && !state.loading && !silentRefreshInFlight && seq === fetchSeq) {
        pendingForceReload = false;
        pendingHydration = false;
        void refresh({ keepScroll: true, silent: true, forceReload: true });
      } else if (!destroyed && pendingHydration && !state.loading && !silentRefreshInFlight && seq === fetchSeq) {
        drainDeferredUpdates();
      }
    }
  }

  function setData(data, latencyMs = null) {
    if (destroyed || !data) return;
    if (activeFetchController) {
      try { activeFetchController.abort(); } catch {}
      activeFetchController = null;
    }
    fetchSeq++;
    silentRefreshInFlight = false;
    inFlightIncludesReconcile = false;
    inFlightIncludesTraffic = false;
    state.data = data;
    if (data.reconciliation && !data.reconciliation.omitted) {
      lastValidReconcile = data.reconciliation;
      reconcileStale = false;
      reconcileNeedsRefreshOnVisit = false;
    }
    if (data.drive_sync?.traffic && !data.drive_sync.traffic.omitted) {
      lastValidTraffic = data.drive_sync.traffic;
      trafficStale = false;
    }
    lastDataFingerprint = computeDataFingerprint(data);
    lastFetchCompletedAt = Date.now();
    hydrateSettingsFromData(data);
    if (data.quota) adoptCachedQuota(data.quota);
    if (data.drive_sync) adoptDriveSyncStatus(data.drive_sync);
    if (data.device) state.device = data.device;
    if (data.period) state.period = data.period;
    if (data.source) state.source = data.source;
    if (data.period === "custom") {
      if (data.start_date) state.customStart = data.start_date;
      if (data.end_date) state.customEnd = data.end_date;
      state.rangeOpen = true;
    }
    if (state.selectedSeries && !(data.models || []).some((m) => m.model === state.selectedSeries)) {
      state.selectedSeries = null;
    }
    state.error = null;
    if (latencyMs != null) state.lastLatencyMs = latencyMs;
    const pgCheck = computeRequestsPagination(data);
    if (state.page !== pgCheck.page) state.page = pgCheck.page;
    if (state.activeTab === "requests" && pgCheck.needsPageFetch) {
      const win = alignedPageWindow(pgCheck.sliceStart, pgCheck.pageSize);
      state.fetchOffset = win.offset;
      state.fetchLimit = win.limit;
      state.loading = true;
      render();
      void refresh({ keepScroll: true });
      return;
    }
    const needActiveTabFetch =
      (state.activeTab === "requests" && pgCheck.pendingFilter) ||
      (state.activeTab === "reconcile" && Boolean(data.reconciliation?.omitted)) ||
      (state.activeTab === "settings" && state.settingsSubTab === "traffic" && Boolean(data.drive_sync?.traffic?.omitted));
    if (needActiveTabFetch) {
      state.loading = true;
      render();
      void refresh({ keepScroll: true });
      return;
    }
    state.loading = false;
    render();
    maybeRefreshQuota();
    maybeAutoSyncDrive();
    scheduleAutoRefresh();
    scheduleMultiDeviceTimer();
  }

  function setLang(lang) {
    const next = String(lang || "").toLowerCase().startsWith("zh") ? "zh" : "en";
    hostLang = next;
    if (state.settings.lang === "auto" && next !== state.lang) {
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
            <div class="brand-icon">${ICONS.brand}</div>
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
    if (metric === "cache_hit") return (item.cache_hit || 0) * 100;
    if (metric === "speed") return item.avg_speed || 0;
    if (metric === "ttft_ms") {
      return state.latencyMode === "duration"
        ? (item.avg_duration_ms || 0)
        : (item.avg_ttft_ms || item.avg_duration_ms || 0);
    }
    return 0;
  }

  function renderEmbeddedHeatmap(data) {
    const tr = t();
    const hm = data.heatmap || { end_day: new Date().toISOString().slice(0, 10), weeks: 12, days: {} };
    const dayMap = hm.days || {};
    const metric = state.heatmapMetric;
    const mIdx = metric === "requests" ? 0 : metric === "cost" ? 2 : 1;

    const parts = String(hm.end_day).split("-").map(Number);
    const endDate = parts.length === 3 ? new Date(parts[0], parts[1] - 1, parts[2]) : new Date();
    const endDow = (endDate.getDay() + 6) % 7; // Mon=0 .. Sun=6
    const endSunday = new Date(endDate.getFullYear(), endDate.getMonth(), endDate.getDate() + (6 - endDow));
    const weeks = hm.weeks || 12;
    const startMonday = new Date(endSunday.getFullYear(), endSunday.getMonth(), endSunday.getDate() - (weeks * 7 - 1));

    const posValues = [];
    let activeDays = 0;

    for (let w = 0; w < weeks; w++) {
      for (let d = 0; d < 7; d++) {
        const cur = new Date(startMonday.getFullYear(), startMonday.getMonth(), startMonday.getDate() + w * 7 + d);
        if (cur > endDate) continue;
        const iso = `${cur.getFullYear()}-${String(cur.getMonth() + 1).padStart(2, "0")}-${String(cur.getDate()).padStart(2, "0")}`;
        const vals = dayMap[iso];
        if (!vals) continue;
        if (vals[0] > 0) activeDays++;
        const v = Number(vals[mIdx]) || 0;
        if (v > 0) posValues.push(v);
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

    const cell = 11;
    const gap = 2.5;
    const step = cell + gap;
    const leftPad = 24;
    const topPad = 13;
    const svgW = Math.round(leftPad + weeks * step - gap + 2);
    const svgH = Math.round(topPad + 7 * step - gap + 1);

    let colLabelsSvg = "";
    let cellsSvg = "";
    const todayIso = `${endDate.getFullYear()}-${String(endDate.getMonth() + 1).padStart(2, "0")}-${String(endDate.getDate()).padStart(2, "0")}`;
    const labelStride = weeks >= 10 ? 3 : 2;

    for (let w = 0; w < weeks; w++) {
      const colDate = new Date(startMonday.getFullYear(), startMonday.getMonth(), startMonday.getDate() + w * 7);
      const colX = leftPad + w * step;
      if ((weeks - 1 - w) % labelStride === 0) {
        const lbl = `${String(colDate.getMonth() + 1).padStart(2, "0")}/${String(colDate.getDate()).padStart(2, "0")}`;
        const isLastCol = w === weeks - 1;
        const tx = isLastCol ? (colX + cell).toFixed(1) : (colX + cell / 2).toFixed(1);
        const anchor = isLastCol ? "end" : "middle";
        colLabelsSvg += `<text class="chart-axis-text" x="${tx}" y="9" text-anchor="${anchor}" style="font-size:9.5px">${esc(lbl)}</text>`;
      }
      for (let d = 0; d < 7; d++) {
        const cur = new Date(startMonday.getFullYear(), startMonday.getMonth(), startMonday.getDate() + w * 7 + d);
        if (cur > endDate) continue;
        const iso = `${cur.getFullYear()}-${String(cur.getMonth() + 1).padStart(2, "0")}-${String(cur.getDate()).padStart(2, "0")}`;
        const entry = dayMap[iso];
        const val = entry ? Number(entry[mIdx]) || 0 : 0;
        const lvl = levelOf(val);
        const unpricedActive = metric === "cost" && entry && entry[0] > 0 && val <= 0;
        const x = colX;
        const y = topPad + d * step;
        const isSel = state.selectedDay === iso;
        const isToday = iso === todayIso;
        const strokeAttr = isToday && !isSel
          ? ' stroke="var(--accent)" stroke-width="1.2"'
          : unpricedActive && !isSel
            ? ' stroke="var(--hm-2)" stroke-width="1.2" stroke-dasharray="2 1.5"'
            : "";
        cellsSvg += `<rect class="hm-cell${isSel ? " selected" : ""}" data-day="${iso}" x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${cell}" height="${cell}" rx="2.5" fill="var(--hm-${lvl})"${strokeAttr}/>`;
      }
    }

    let dowSvg = "";
    tr.weekdays.forEach((label, idx) => {
      if (!label) return;
      const y = topPad + idx * step + cell / 2 + 3;
      dowSvg += `<text class="chart-axis-text" x="0" y="${y.toFixed(1)}" style="font-size:9.5px">${esc(label)}</text>`;
    });

    const hmTabs = ["tokens", "requests", "cost"]
      .map(
        (m) =>
          `<button class="seg-btn${metric === m ? " active" : ""}" data-hm="${m}">${esc(tr.metrics[m])}</button>`
      )
      .join("");

    return `
      <div class="kpi-heatmap">
        <div class="kpi-hm-head">
          <div class="kpi-hm-title">${esc(tr.heatmapTitle)}</div>
          <div class="seg compact">${hmTabs}</div>
        </div>
        <div class="kpi-hm-body">
          <svg class="heatmap-svg" width="${svgW}" height="${svgH}" viewBox="0 0 ${svgW} ${svgH}">
            ${colLabelsSvg}
            ${dowSvg}
            ${cellsSvg}
          </svg>
        </div>
        <div class="kpi-hm-foot">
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
      </div>`;
  }

  function formatQuotaResetFull(isoStr) {
    if (!isoStr) return "";
    const d = new Date(isoStr);
    if (Number.isNaN(d.getTime())) return "";
    const diffMs = d.getTime() - Date.now();
    const now = new Date();
    const sameDay = d.getFullYear() === now.getFullYear() && d.getMonth() === now.getMonth() && d.getDate() === now.getDate();
    const hh = String(d.getHours()).padStart(2, "0");
    const mm = String(d.getMinutes()).padStart(2, "0");
    const mo = String(d.getMonth() + 1).padStart(2, "0");
    const da = String(d.getDate()).padStart(2, "0");
    const timeText = sameDay
      ? (state.lang === "zh" ? `今日 ${hh}:${mm}` : `today ${hh}:${mm}`)
      : `${mo}-${da} ${hh}:${mm}`;
    if (diffMs <= 0) {
      return state.lang === "zh" ? `${timeText} 已到期` : `Reset passed (${timeText})`;
    }
    if (diffMs <= 60_000) {
      return t().kpi.quotaResetAt(timeText, state.lang === "zh" ? "<1 分钟" : "<1m");
    }
    const totalMins = Math.round(diffMs / 60_000);
    const days = Math.floor(totalMins / 1440);
    const hrs = Math.floor((totalMins % 1440) / 60);
    const mins = totalMins % 60;
    let remText = "";
    if (state.lang === "zh") {
      if (days > 0) remText = `${days} 天${hrs > 0 ? ` ${hrs} 小时` : ""}`;
      else if (hrs > 0) remText = `${hrs} 小时${mins > 0 ? ` ${mins} 分钟` : ""}`;
      else remText = `${mins} 分钟`;
    } else {
      if (days > 0) remText = `${days}d${hrs > 0 ? ` ${hrs}h` : ""}`;
      else if (hrs > 0) remText = `${hrs}h${mins > 0 ? ` ${mins}m` : ""}`;
      else remText = `${mins}m`;
    }
    return t().kpi.quotaResetAt(timeText, remText);
  }

  function formatQuotaAgeShort(quota) {
    if (!quota || !quota.fetched_at) return "";
    const ageSec = Math.max(0, Math.round(Date.now() / 1000 - Number(quota.fetched_at)));
    if (ageSec < 60) return t().kpi.quotaJustNow;
    const mins = Math.round(ageSec / 60);
    if (mins < 60) return `${mins}m`;
    return `${Math.round(mins / 60)}h`;
  }

  function hasActiveQuotaDisplay() {
    if (!state.settings.show_server_quota) return false;
    const q = state.quota;
    return Boolean(q && q.status === "ok" && ((q.groups && q.groups.length > 0) || q.summary_text));
  }

  function renderFuelGaugeSvg(frac) {
    const clamped = Math.max(0, Math.min(1, Number(frac) || 0));
    // Pump body inner cavity: x=4.8..16.7 (w=11.9), y=4.3..23.7 (h=19.4)
    const maxH = 19.4;
    const fillH = Number((clamped * maxH).toFixed(2));
    const fillY = Number((23.7 - fillH).toFixed(2));
    const showSurface = clamped > 0.02 && clamped < 0.985;
    return `<svg class="fuel-svg" viewBox="0 0 28 28" fill="none" aria-hidden="true">
      <rect class="fuel-bg" x="4" y="3.5" width="13.5" height="21" rx="2.2"/>
      ${fillH > 0 ? `<rect class="fuel-liquid" x="4.8" y="${fillY}" width="11.9" height="${fillH}" rx="1.1"/>` : ""}
      ${showSurface ? `<line class="fuel-surface" x1="4.8" y1="${fillY}" x2="16.7" y2="${fillY}" stroke-width="1.6"/>` : ""}
      <rect x="4" y="3.5" width="13.5" height="21" rx="2.2" stroke="currentColor" stroke-width="1.65"/>
      <rect class="fuel-win" x="6.5" y="6.2" width="8.5" height="5.2" rx="1" stroke="currentColor" stroke-width="1.35"/>
      <line x1="2.3" y1="24.5" x2="19.2" y2="24.5" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"/>
      <path d="M17.5 12.2h1.6a1.7 1.7 0 0 1 1.7 1.7v6.3a1.9 1.9 0 0 0 3.8 0v-9.6l-3.1-3.1" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round"/>
      <path d="M22.2 6.8l2.8 2.8a1 1 0 0 1 .3.7v2.3h-1.8v-1.6l-1.9-1.9z" fill="currentColor"/>
    </svg>`;
  }

  function renderCostKpiCell(data) {
    const tr = t();
    const tot = data.totals || {};
    const costUnknown = tot.cost_unknown || 0;
    const costText = `${money(tot.cost || 0)}${costUnknown > 0 ? "+" : ""}`;
    const costSub = costUnknown > 0 ? tr.kpi.unpriced(costUnknown) : tr.kpi.allPriced;

    const showQuotaSetting = Boolean(state.settings.show_server_quota && adapter.fetchQuota);
    const q = state.quota;
    const isUnavailable = Boolean(q && q.status === "unavailable");
    const hasGroups = Boolean(q && q.status === "ok" && q.groups && q.groups.length > 0);
    const hasSummary = Boolean(q && q.status === "ok" && !hasGroups && q.summary_text);
    const showQuotaArea = showQuotaSetting && !isUnavailable && (hasGroups || hasSummary || state.quotaLoading);

    let refreshBtnHtml = "";
    const isPeerQuota = Boolean(q && q.status === "ok" && q.source === "peer_sync");
    if (showQuotaSetting && !isUnavailable && (hasGroups || hasSummary || state.quotaLoading || (q && q.status === "error"))) {
      const updatedStr = q?.fetched_at_iso ? formatUpdatedTime(q.fetched_at_iso) : "";
      const isStale = Boolean(q && q.stale && q.last_error);
      let btnLabel = "";
      if (state.quotaLoading) {
        btnLabel = tr.kpi.quotaRefreshing;
      } else if (isPeerQuota) {
        const peerShort = String(q.peer_device_name || "peer").slice(0, 10);
        const ageShort = formatQuotaAgeShort(q);
        btnLabel = ageShort ? `${peerShort} · ${ageShort}` : peerShort;
      } else if (isStale) {
        btnLabel = tr.kpi.quotaCached;
      } else if (hasGroups || hasSummary) {
        btnLabel = formatQuotaAgeShort(q);
      }
      const btnTip = isPeerQuota
        ? tr.kpi.quotaPeerRefreshTip(q.peer_device_name || "peer", updatedStr)
        : tr.kpi.quotaRefreshTip(updatedStr, isStale);
      refreshBtnHtml = `
        <button class="quota-refresh-btn${state.quotaLoading ? " spinning" : ""}${isStale || isPeerQuota ? " stale" : ""}" type="button" data-action="refresh-quota" aria-label="${esc(btnTip)}" title="${esc(btnTip)}">
          ${btnLabel ? `<span>${esc(btnLabel)}</span>` : ""}
          ${ICONS.refreshSm}
        </button>`;
    }

    let quotaContentHtml = "";
    if (hasGroups) {
      const groupsHtml = q.groups
        .map((g) => {
          const buckets = g.buckets || [];
          const tanksHtml = buckets
            .map((b) => {
              const frac = Math.max(0, Math.min(1, Number(b.remaining_fraction ?? 0)));
              const pctVal = frac * 100;
              const pctInt = Math.round(pctVal);
              const pctPrecise = pctVal >= 99.95 ? "100%" : `${pctVal.toFixed(1)}%`;
              const winLow = String(b.window || b.id || "").toLowerCase();
              const winLabel = winLow.includes("5h")
                ? tr.kpi.quotaWin5h
                : winLow.includes("week") || winLow.includes("7d")
                  ? tr.kpi.quotaWinWeekly
                  : (b.window || b.name || "").slice(0, 6);
              const winFull = winLow.includes("5h")
                ? (state.lang === "zh" ? "5 小时额度" : "5-hour limit")
                : winLow.includes("week") || winLow.includes("7d")
                  ? (state.lang === "zh" ? "周额度" : "Weekly limit")
                  : (b.name || b.window || "");
              const tier = frac >= 0.5 ? "q-ok" : frac >= 0.2 ? "q-warn" : "q-low";
              const resetFull = frac < 0.999 && b.reset_time
                ? formatQuotaResetFull(b.reset_time)
                : (frac >= 0.999 ? tr.kpi.quotaUnused : (b.description || ""));
              const tip = tr.kpi.quotaBucketTip(g.name || g.short_name, winFull, pctPrecise, resetFull);
              return `
                <div class="quota-fuel-item ${tier}" title="${esc(tip)}">
                  ${renderFuelGaugeSvg(frac)}
                  <div class="quota-fuel-meta">
                    <span class="quota-fuel-pct">${pctInt}%</span>
                    <span class="quota-fuel-win">${esc(winLabel)}</span>
                  </div>
                </div>`;
            })
            .join("");
          return `
            <div class="quota-group-col" title="${esc(g.description || g.name)}">
              <span class="quota-group-title">${esc(g.short_name || g.name)}</span>
              <div class="quota-tanks-row">${tanksHtml}</div>
            </div>`;
        })
        .join("");
      quotaContentHtml = `<div class="quota-groups-wrap${q.groups.length <= 1 ? " single" : ""}">${groupsHtml}</div>`;
    } else if (hasSummary) {
      quotaContentHtml = `<div class="quota-summary-text" title="${esc(q.summary_text)}">${esc(q.summary_text)}</div>`;
    } else if (showQuotaArea && state.quotaLoading) {
      quotaContentHtml = `<div class="quota-loading-hint">${esc(tr.kpi.quotaLoadingHint)}</div>`;
    }

    if (showQuotaArea) {
      return `
          <div class="kpi-cell kpi-cell-cost" id="kpi-cost-cell">
            <div class="kpi-cost-top">
              <div class="kpi-label">
                <span>${esc(tr.kpi.cost)}</span>
                ${refreshBtnHtml}
              </div>
              <div class="kpi-value money">${esc(costText)}</div>
              <div class="kpi-sub">${esc(costSub)}</div>
            </div>
            <div class="kpi-quota-bottom${state.quotaLoading ? " is-loading" : ""}">
              ${quotaContentHtml}
            </div>
          </div>`;
    }
    return `
          <div class="kpi-cell kpi-cell-cost is-cost-only" id="kpi-cost-cell">
            <div class="kpi-cost-top">
              <div class="kpi-label">
                <span>${esc(tr.kpi.cost)}</span>
                ${refreshBtnHtml}
              </div>
              <div class="kpi-value money">${esc(costText)}</div>
              <div class="kpi-sub">${esc(costSub)}</div>
            </div>
          </div>`;
  }

  function renderSettingsQuotaStatus() {
    const st = t().settings;
    if (!state.settings.show_server_quota) {
      return `<div id="settings-quota-status"></div>`;
    }
    const q = state.quota;
    if (state.quotaLoading) {
      return `<div id="settings-quota-status"><span class="settings-status-pill">${esc(st.quotaStatusLoading)}</span></div>`;
    }
    if (q && q.status === "ok") {
      const tStr = q.fetched_at_iso ? formatUpdatedTime(q.fetched_at_iso) : "";
      if (q.source === "peer_sync") {
        const localHint = q.local_reason === "cli_missing"
          ? st.quotaStatusMissing
          : q.local_reason === "cli_outdated"
            ? st.quotaStatusOutdated
            : q.local_reason === "not_supported_auth"
              ? (state.lang === "zh" ? "如纯 API Key" : "e.g. API key mode")
              : "";
        return `<div id="settings-quota-status"><span class="settings-status-pill ok">${esc(st.quotaStatusPeer(q.peer_device_name || "peer", tStr, localHint))}</span></div>`;
      }
      return `<div id="settings-quota-status"><span class="settings-status-pill ok">${esc(st.quotaStatusOk(tStr))}</span></div>`;
    }
    if (q && q.status === "unavailable") {
      const msg = q.reason === "cli_missing"
        ? st.quotaStatusMissing
        : q.reason === "cli_outdated"
          ? st.quotaStatusOutdated
          : st.quotaStatusAuth;
      return `<div id="settings-quota-status"><span class="settings-status-pill warn">${esc(msg)}</span></div>`;
    }
    if (q && q.status === "error") {
      return `<div id="settings-quota-status"><span class="settings-status-pill warn">${esc(st.quotaStatusError)}</span></div>`;
    }
    return `<div id="settings-quota-status"></div>`;
  }

  function formatBytes(n) {
    const b = Math.max(0, Number(n) || 0);
    if (b === 0) return "0 B";
    if (b < 1024) return `${Math.round(b)} B`;
    if (b < 1024 * 1024) return `${(b / 1024).toFixed(b >= 100 * 1024 ? 0 : 1)} KB`;
    if (b < 1024 * 1024 * 1024) return `${(b / (1024 * 1024)).toFixed(2)} MB`;
    return `${(b / (1024 * 1024 * 1024)).toFixed(2)} GB`;
  }

  function formatSyncAge(ds) {
    if (!ds || !ds.last_sync_at) return "";
    const ageSec = Math.max(0, Math.round(Date.now() / 1000 - Number(ds.last_sync_at)));
    if (ageSec < 60) return t().kpi.quotaJustNow;
    const mins = Math.round(ageSec / 60);
    if (mins < 60) return state.lang === "zh" ? `${mins} 分钟前` : `${mins}m ago`;
    const hrs = Math.round(mins / 60);
    if (hrs < 24) return state.lang === "zh" ? `${hrs} 小时前` : `${hrs}h ago`;
    return formatUpdatedTime(ds.last_sync_iso);
  }

  function describeDriveSyncStatus() {
    const st = t().settings;
    const ds = state.driveSync || state.data?.drive_sync;
    if (state.driveSyncLoading) {
      return { kind: "info", badge: st.driveSyncing, text: st.driveSyncing };
    }
    if (!state.settings.drive_sync_enabled) {
      return { kind: "muted", badge: st.driveBadgeDisabled, text: st.driveStatusDisabled };
    }
    if (!ds || !ds.cli_available || ds.status === "cli_missing") {
      return { kind: "warn", badge: st.driveBadgeCliMissing, text: st.driveStatusCliMissing };
    }
    if (ds.status === "ok") {
      const peers = Number(ds.stats?.peers ?? Math.max(0, (state.data?.devices?.length || 1) - 1));
      const totalBytes = Number(ds.stats?.bytes_total_local || 0);
      const sizeStr = totalBytes > 0 ? formatBytes(totalBytes) : "";
      const msg = st.driveStatusOk(formatSyncAge(ds), peers, sizeStr);
      return { kind: "ok", badge: msg, text: msg };
    }
    if (ds.status === "auth_required") {
      return { kind: "warn", badge: st.driveBadgeAuth, text: st.driveStatusAuth };
    }
    if (ds.status === "permission_required") {
      return { kind: "warn", badge: st.driveBadgePerm, text: st.driveStatusPerm };
    }
    if (ds.status === "rate_limited") {
      return { kind: "warn", badge: st.driveBadgeRate, text: st.driveStatusRate(ds.backoff_remaining_sec || 300) };
    }
    if (ds.status === "error") {
      if (ds.reason === "network_error") {
        return {
          kind: "warn",
          badge: st.driveBadgeNetError,
          text: st.driveStatusNetError,
          rawMessage: ds.message || "",
        };
      }
      return { kind: "warn", badge: st.driveBadgeError, text: st.driveStatusError(ds.message || ds.reason), rawMessage: ds.message || "" };
    }
    return { kind: "muted", badge: st.driveBadgeIdle, text: st.driveStatusIdle };
  }

  function renderSettingsDriveStatus() {
    const info = describeDriveSyncStatus();
    const cls = info.kind === "ok" ? " ok" : info.kind === "warn" ? " warn" : "";
    const tipAttr = info.rawMessage ? ` title="${esc(info.rawMessage)}"` : "";
    return `<div id="settings-drive-status"><span class="settings-status-pill${cls}"${tipAttr}>${esc(info.text)}</span></div>`;
  }

  function describeDonutSlice(cx, cy, rOuter, rInner, startDeg, endDeg) {
    const rad = (d) => (d * Math.PI) / 180;
    const largeArc = endDeg - startDeg > 180 ? 1 : 0;
    const x1 = cx + rOuter * Math.cos(rad(startDeg));
    const y1 = cy + rOuter * Math.sin(rad(startDeg));
    const x2 = cx + rOuter * Math.cos(rad(endDeg));
    const y2 = cy + rOuter * Math.sin(rad(endDeg));
    const x3 = cx + rInner * Math.cos(rad(endDeg));
    const y3 = cy + rInner * Math.sin(rad(endDeg));
    const x4 = cx + rInner * Math.cos(rad(startDeg));
    const y4 = cy + rInner * Math.sin(rad(startDeg));
    return `M ${x1.toFixed(2)} ${y1.toFixed(2)} A ${rOuter} ${rOuter} 0 ${largeArc} 1 ${x2.toFixed(2)} ${y2.toFixed(2)} L ${x3.toFixed(2)} ${y3.toFixed(2)} A ${rInner} ${rInner} 0 ${largeArc} 0 ${x4.toFixed(2)} ${y4.toFixed(2)} Z`;
  }

  function renderCacheSpeedKpiCell(data) {
    const tr = t();
    const tot = data.totals || {};
    const inp = tot.input || 0;
    const cr = tot.cache_read || 0;
    const cw = tot.cache_write || 0;
    const hitDen = inp + cr + cw;
    const useColors = state.settings.semantic_colors !== false;
    const mode = state.settings.model_display || "element";

    const activeModels = (data.models || [])
      .filter((m) => (m.input || 0) + (m.cache_read || 0) + (m.cache_write || 0) > 0 || (m.speed_count || 0) > 0)
      .sort((a, b) => ((b.input || 0) + (b.cache_read || 0) + (b.cache_write || 0)) - ((a.input || 0) + (a.cache_read || 0) + (a.cache_write || 0)) || (b.tokens || 0) - (a.tokens || 0));

    const renderLead = (m, tileSize = "sm") => {
      const el = parseModelElement(m.model);
      const color = hashColor(m.model);
      if (mode !== "text" && el) {
        const tile = renderElementTile(el, { size: tileSize, title: m.model });
        const extra = mode === "element_name"
          ? `<span class="speed-chip-name">${esc(shortModelLabel(m.model))}</span>`
          : el.variantTag
            ? `<span class="speed-chip-tag">${esc(el.variantTag)}</span>`
            : "";
        return `${tile}${extra}`;
      }
      return `<span class="speed-chip-dot" style="background:${color}"></span><span class="speed-chip-name">${esc(shortModelLabel(m.model))}</span>`;
    };

    const buildModelEntry = (m, tileSize) => {
      const mDen = (m.input || 0) + (m.cache_read || 0) + (m.cache_write || 0);
      const mHit = m.cache_hit ?? (mDen ? (m.cache_read || 0) / mDen : 0);
      const tier = !useColors || !mDen ? "" : mHit >= 0.9 ? " lat-fast" : mHit >= 0.5 ? " lat-med" : " lat-slow";
      const hasSpeed = m.avg_speed > 0 && (m.speed_count || 0) > 0;
      const spInt = hasSpeed ? Math.round(m.avg_speed) : 0;
      const ttftStr = m.avg_ttft_ms ? fmtSec(m.avg_ttft_ms, state.lang) : "";
      const isSel = state.selectedSeries === m.model;
      const tip = tr.kpi.modelComboTip(
        m.model,
        mDen ? pct(mHit) : "—",
        compact(m.cache_read || 0),
        compact(mDen),
        hasSpeed ? `${spInt} tok/s` : "",
        m.speed_count || 0,
        ttftStr
      );
      const hitHtml = mDen
        ? `<span class="mmc-hit${tier}" data-jump-metric="cache_hit">${esc(pct(mHit, 1))}</span>`
        : `<span class="mmc-hit mmc-empty" data-jump-metric="cache_hit">—</span>`;
      const speedHtml = hasSpeed
        ? `<span class="mmc-speed" data-jump-metric="speed"><span class="mmc-speed-num">${spInt}</span><span class="mmc-speed-unit">tok/s</span></span>`
        : `<span class="mmc-speed mmc-empty" data-jump-metric="speed">—</span>`;

      return `
            <button class="model-metric-row${isSel ? " selected" : ""}" type="button" data-model-item="${esc(m.model)}" title="${esc(tip)}">
              <span class="mmc-lead">${renderLead(m, tileSize)}</span>
              ${hitHtml}
              <span class="mmc-sep" aria-hidden="true">·</span>
              ${speedHtml}
            </button>`;
    };

    let modelsHtml = "";
    if (!activeModels.length) {
      modelsHtml = `<div class="kpi-sub">—</div>`;
    } else {
      const tileSize = activeModels.length <= 3 ? "sm" : "xs";
      modelsHtml = `<div class="model-metric-list${activeModels.length > 3 ? " is-dense" : ""}">${activeModels.map((m) => buildModelEntry(m, tileSize)).join("")}</div>`;
    }

    return `
          <div class="kpi-cell kpi-cell-cache-speed" id="kpi-cache-speed-cell">
            <div class="kpi-cs-top">
              <div class="kpi-label">${esc(tr.kpi.cacheHit)}</div>
              <div class="kpi-value">${esc(pct(tot.cache_hit || 0))}</div>
              <div class="kpi-sub">${esc(tr.kpi.cacheDetail(compact(cr), compact(hitDen)))}</div>
            </div>
            <div class="kpi-cs-models">${modelsHtml}</div>
          </div>`;
  }

  function renderTokenPieKpiCell(data) {
    const tr = t();
    const tot = data.totals || {};
    const totalTok = tot.tokens || 0;
    const inp = tot.input || 0;
    const out = tot.output || 0;
    const cr = tot.cache_read || 0;
    const cw = tot.cache_write || 0;
    const cacheAll = cr + cw;

    const slices = [
      {
        key: "cache",
        label: tr.kpi.cache,
        value: cacheAll,
        share: totalTok ? cacheAll / totalTok : 0,
        color: "#10b981",
        extra: cw > 0 ? `${tr.kpi.cacheReadShort} ${compact(cr)} · ${tr.kpi.cacheWriteShort} ${compact(cw)}` : "",
      },
      {
        key: "input",
        label: tr.kpi.input,
        value: inp,
        share: totalTok ? inp / totalTok : 0,
        color: "#6366f1",
        extra: "",
      },
      {
        key: "output",
        label: tr.kpi.output,
        value: out,
        share: totalTok ? out / totalTok : 0,
        color: "#f59e0b",
        extra: "",
      },
    ];

    const activeSlices = slices
      .map((s, idx) => ({ ...s, idx }))
      .filter((s) => s.value > 0);

    let piePathsHtml = "";
    if (!totalTok || !activeSlices.length) {
      piePathsHtml = `<circle cx="50" cy="50" r="36.5" fill="none" stroke="var(--bar-track)" stroke-width="16" />`;
    } else if (activeSlices.length === 1) {
      const only = activeSlices[0];
      const fullRing = "M 50 5.5 A 44.5 44.5 0 1 0 50 94.5 A 44.5 44.5 0 1 0 50 5.5 Z M 50 21.5 A 28.5 28.5 0 1 1 50 78.5 A 28.5 28.5 0 1 1 50 21.5 Z";
      piePathsHtml = `<path class="token-pie-slice is-full" data-pie-idx="${only.idx}" d="${fullRing}" fill="${only.color}" fill-rule="evenodd" />`;
    } else {
      const degs = activeSlices.map((s) => s.share * 360);
      const MIN_DEG = 10;
      for (let pass = 0; pass < 3; pass++) {
        let lockedSum = 0;
        let freeSum = 0;
        const locked = degs.map((d) => {
          if (d < MIN_DEG) {
            lockedSum += MIN_DEG;
            return true;
          }
          freeSum += d;
          return false;
        });
        if (lockedSum === 0 || freeSum <= 0) break;
        const budget = 360 - lockedSum;
        for (let i = 0; i < degs.length; i++) {
          degs[i] = locked[i] ? MIN_DEG : (degs[i] / freeSum) * budget;
        }
      }
      let cursor = -90;
      piePathsHtml = activeSlices
        .map((s, i) => {
          const start = cursor;
          const end = start + degs[i];
          cursor = end;
          const d = describeDonutSlice(50, 50, 44.5, 28.5, start, end);
          return `<path class="token-pie-slice" data-pie-idx="${s.idx}" d="${d}" fill="${s.color}" />`;
        })
        .join("");
    }

    const totalCompact = compact(totalTok);
    const totalSizeClass = totalCompact.length >= 5 ? " is-sm" : "";
    const legendHtml = slices
      .map((s, idx) => {
        const shareStr = totalTok ? pct(s.share, 1) : "0.0%";
        const exactStr = Number(s.value).toLocaleString();
        return `
          <div class="token-pie-leg-row" data-pie-idx="${idx}" data-pie-label="${esc(s.label)}" data-pie-val="${esc(exactStr)}" data-pie-pct="${esc(pct(s.share, 2))}" data-pie-color="${s.color}" data-pie-extra="${esc(s.extra)}">
            <span class="token-pie-leg-name"><span class="token-pie-dot" style="background:${s.color}"></span><span>${esc(s.label)}</span></span>
            <span class="token-pie-leg-vals"><span class="token-pie-leg-num">${esc(compact(s.value))}</span><span class="token-pie-leg-pct">${esc(shareStr)}</span></span>
          </div>`;
      })
      .join("");

    return `
          <div class="kpi-cell kpi-cell-token" id="kpi-token-cell">
            <div class="kpi-label">${esc(tr.kpi.tokenBreakdown)}</div>
            <div class="token-pie-body">
              <div class="token-pie-wrap">
                <svg class="token-pie-svg" viewBox="0 0 100 100" role="img" aria-label="${esc(`${tr.kpi.tokens}: ${totalCompact}`)}">
                  ${piePathsHtml}
                </svg>
                <div class="token-pie-center">
                  <span class="token-pie-total${totalSizeClass}">${esc(totalCompact)}</span>
                  <span class="token-pie-sub">${esc(tr.kpi.tokenTotalSub)}</span>
                </div>
              </div>
              <div class="token-pie-legend">${legendHtml}</div>
            </div>
          </div>`;
  }

  function renderOverviewBento(data) {
    return `
      <section class="card overview-bento">
        <div class="kpi-grid">
          ${renderCacheSpeedKpiCell(data)}
          ${renderTokenPieKpiCell(data)}
          ${renderCostKpiCell(data)}
        </div>
        ${renderEmbeddedHeatmap(data)}
      </section>`;
  }

  function renderAnalyticsCard(data) {
    const tr = t();
    const items = getActiveItems(data);
    const metric = state.metric;

    const sortedItems = [...items].sort((a, b) => getItemMetricValue(b, metric) - getItemMetricValue(a, metric));
    const maxVal = metric === "cache_hit"
      ? 100
      : sortedItems.reduce((acc, it) => Math.max(acc, getItemMetricValue(it, metric)), 0);

    const metricKeys = ["tokens", "cost", "requests", "cache_hit", "speed", "ttft_ms"];
    const metricTabsHtml = metricKeys
      .map(
        (k) =>
          `<button class="seg-btn${metric === k ? " active" : ""}" data-metric="${k}">${esc(tr.metrics[k])}</button>`
      )
      .join("");

    const isInstant = metric === "speed" || metric === "ttft_ms" || metric === "cache_hit";
    const supportsPerCallToggle = (metric === "tokens" || metric === "cost") && state.chartType === "area";
    const additiveToggleHtml = supportsPerCallToggle
      ? `<div class="seg">
           <button class="seg-btn${state.additiveMode === "cumulative" ? " active" : ""}" data-addmode="cumulative">${esc(tr.modeCumulative)}</button>
           <button class="seg-btn${state.additiveMode === "per_call" ? " active" : ""}" data-addmode="per_call">${esc(tr.modePerCall)}</button>
         </div>`
      : metric === "cache_hit"
        ? `<div class="seg">
             <button class="seg-btn${state.cacheYScale === "zoom" ? " active" : ""}" data-cacheyscale="zoom">${esc(tr.cacheYZoom)}</button>
             <button class="seg-btn${state.cacheYScale === "linear" ? " active" : ""}" data-cacheyscale="linear">${esc(tr.cacheYLinear)}</button>
           </div>`
        : metric === "ttft_ms"
          ? `<div class="seg">
               <button class="seg-btn${state.latencyMode === "dual" ? " active" : ""}" data-latmode="dual">${esc(tr.latencyDual)}</button>
               <button class="seg-btn${state.latencyMode === "ttft" ? " active" : ""}" data-latmode="ttft">${esc(tr.latencyTtft)}</button>
               <button class="seg-btn${state.latencyMode === "duration" ? " active" : ""}" data-latmode="duration">${esc(tr.latencyDuration)}</button>
             </div>`
          : "";

    const decoded = getDecodedSeries(data);
    let activePointCount = 0;
    if (decoded) {
      const filterIdx = state.selectedSeries ? decoded.models.indexOf(state.selectedSeries) : -1;
      const allowedSet = new Set();
      if (filterIdx >= 0) {
        allowedSet.add(filterIdx);
      } else {
        for (let mi = 0; mi < Math.min(decoded.models.length, MAX_CHART_SERIES); mi++) allowedSet.add(mi);
      }
      for (let i = 0; i < decoded.n; i++) {
        if (!allowedSet.has(decoded.m[i])) continue;
        if (metric === "speed" && (Number.isNaN(decoded.sp[i]) || decoded.sp[i] <= 0)) continue;
        if (metric === "ttft_ms") {
          const hasTf = Number.isFinite(decoded.tf[i]) && decoded.tf[i] > 0;
          const hasDur = Number.isFinite(decoded.dur[i]) && decoded.dur[i] > 0;
          if (state.latencyMode === "dual" && !hasTf && !hasDur) continue;
          if (state.latencyMode === "ttft" && !hasTf) continue;
          if (state.latencyMode === "duration" && !hasDur) continue;
        }
        if (metric === "cache_hit" && Number.isNaN(decoded.ch[i])) continue;
        if (metric === "cost" && Number.isNaN(decoded.cost[i])) continue;
        activePointCount++;
      }
    }
    const activeModelInfo = state.selectedSeries
      ? (data.models || []).find((m) => m.model === state.selectedSeries)
      : null;
    const exactTimedCount = (srcObj) => {
      if (!srcObj) return 0;
      if (metric === "speed") return srcObj.speed_count || 0;
      if (state.latencyMode === "duration") return srcObj.duration_count || 0;
      if (state.latencyMode === "ttft") return srcObj.ttft_count || 0;
      return Math.max(srcObj.ttft_count || 0, srcObj.duration_count || 0);
    };
    const exactBucketTimed = decoded && decoded.bucketed
      ? exactTimedCount(activeModelInfo || data.totals)
      : 0;
    let badgeText = "";
    if (metric === "speed" || metric === "ttft_ms") badgeText = tr.badgeTimed(decoded && decoded.bucketed ? exactBucketTimed : activePointCount);
    else if (metric === "requests") badgeText = tr.badgeReqs(activePointCount);
    else badgeText = tr.badgePoints(activePointCount);

    const breakdownHtml = sortedItems.length
      ? sortedItems
          .map((item) => {
            const color = hashColor(item.key);
            const val = getItemMetricValue(item, metric);
            const ratio = maxVal > 0 ? Math.max(val > 0 ? 2 : 0, Math.min(100, (val / maxVal) * 100)) : 0;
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
            let valDisplay = formatMetricVal(metric, val, state.lang);
            if (metric === "ttft_ms" && state.latencyMode === "dual") {
              const tTxt = item.avg_ttft_ms > 0 ? formatMetricVal("ttft_ms", item.avg_ttft_ms, state.lang) : "—";
              const dTxt = item.avg_duration_ms > 0 ? formatMetricVal("ttft_ms", item.avg_duration_ms, state.lang) : "—";
              valDisplay = `${tTxt} / ${dTxt}`;
            }
            return `
              <button class="breakdown-item${isSelected ? " selected" : ""}${isDimmed ? " dimmed" : ""}" data-series="${esc(item.key)}">
                <div class="breakdown-head">
                  <div class="breakdown-name-wrap">
                    <span class="swatch" style="background:${color}"></span>
                    <span class="breakdown-name" title="${esc(item.key)}">${esc(item.key)}</span>
                  </div>
                  <span class="breakdown-val">${esc(valDisplay)}</span>
                </div>
                <div class="breakdown-track">
                  <div class="breakdown-fill" style="width:${ratio.toFixed(1)}%;background:${color}"></div>
                </div>
                <div class="breakdown-meta">${esc(metaText)}</div>
              </button>`;
          })
          .join("")
      : `<div class="chart-empty" style="height:120px">${esc(tr.noChartData)}</div>`;

    const speedExcludedCount = activeModelInfo
      ? (activeModelInfo.speed_e2e_excluded || 0)
      : (data.totals?.speed_e2e_excluded || 0);
    const speedToolExcluded = activeModelInfo
      ? (activeModelInfo.speed_tool_excluded || 0)
      : (data.totals?.speed_tool_excluded || 0);
    const speedShortExcluded = activeModelInfo
      ? (activeModelInfo.speed_short_excluded || 0)
      : (data.totals?.speed_short_excluded || 0);
    const speedErrorExcluded = activeModelInfo
      ? (activeModelInfo.speed_error_excluded || 0)
      : (data.totals?.speed_error_excluded || 0);
    const speedNoteHtml = metric === "speed"
      ? `<div class="chart-scope-note">${esc(tr.speedChartNote(speedExcludedCount, speedToolExcluded, speedShortExcluded, speedErrorExcluded))}</div>`
      : "";

    return `
      <section class="card analytics-card">
        <div class="card-toolbar">
          <div class="toolbar-group">
            <div class="seg" role="tablist">${metricTabsHtml}</div>
            ${additiveToggleHtml}
            <div class="seg">
              <button class="seg-btn icon-only${state.chartType === "bar" ? " active" : ""}" data-chart="bar" title="${esc(tr.chartBar)}">${ICONS.bar}</button>
              <button class="seg-btn icon-only${state.chartType === "area" ? " active" : ""}" data-chart="area" title="${esc(tr.chartArea)}">${ICONS.area}</button>
            </div>
            <div class="seg">
              <button class="seg-btn${state.xScale === "active" ? " active" : ""}" data-xscale="active">${esc(tr.scaleActive)}</button>
              <button class="seg-btn${state.xScale === "linear" ? " active" : ""}" data-xscale="linear">${esc(tr.scaleLinear)}</button>
            </div>
          </div>
          <div class="toolbar-group">
            <span class="chart-meta-pill" id="usage-chart-pill"><span class="chart-meta-dot${isInstant ? " inst" : ""}"></span>${esc(badgeText)}</span>
          </div>
        </div>
        ${speedNoteHtml}
        <div class="analytics-body">
          <div class="chart-stage" id="usage-chart-stage"></div>
          <div class="breakdown-list">${breakdownHtml}</div>
        </div>
      </section>`;
  }

  function renderChartCanvas() {
    const stage = mount.querySelector("#usage-chart-stage");
    if (!stage || !state.data) return;
    const tr = t();
    const decoded = getDecodedSeries(state.data);
    if (!decoded || !decoded.n) {
      stage.innerHTML = `<div class="chart-empty">${esc(tr.noChartData)}</div>`;
      return;
    }

    const metric = state.metric;
    const isDualLatency = metric === "ttft_ms" && state.latencyMode === "dual";
    const isDurOnly = metric === "ttft_ms" && state.latencyMode === "duration";
    const isInstant = metric === "speed" || metric === "ttft_ms" || metric === "cache_hit";
    const isCumulative = !isInstant && state.chartType === "area" && (metric === "requests" || state.additiveMode === "cumulative");
    const isActiveScale = state.xScale === "active";
    const modelNames = decoded.models;
    const selectedIdx = state.selectedSeries ? modelNames.indexOf(state.selectedSeries) : -1;

    // Limit visible series to top MAX_CHART_SERIES models (or the solo-selected model)
    const allowedIndices = [];
    if (selectedIdx >= 0) {
      allowedIndices.push(selectedIdx);
    } else {
      for (let i = 0; i < Math.min(modelNames.length, MAX_CHART_SERIES); i++) allowedIndices.push(i);
    }
    const allowedSet = new Set(allowedIndices);

    // Single O(N) pass: collect global visible points (preserving chronological order) & per-model indices
    const globalTsList = [];
    const bucketsByModel = new Map();
    for (const mi of allowedIndices) {
      bucketsByModel.set(mi, { gIdx: [], xs: [], incs: [], incs2: [], toks: [], rcs: [] });
    }

    let visibleReqTotal = 0;
    for (let i = 0; i < decoded.n; i++) {
      const mi = decoded.m[i];
      if (!allowedSet.has(mi)) continue;
      const ptRc = decoded.rc ? decoded.rc[i] : 1;
      let val;
      let val2 = NaN;
      if (metric === "tokens") val = decoded.tok[i];
      else if (metric === "cost") val = decoded.cost[i];
      else if (metric === "requests") val = ptRc;
      else if (metric === "cache_hit") val = decoded.ch[i];
      else if (metric === "speed") val = decoded.sp[i];
      else if (isDualLatency) {
        const tfV = decoded.tf[i];
        const durV = decoded.dur[i];
        val = Number.isFinite(tfV) && tfV > 0 ? tfV : NaN;
        val2 = Number.isFinite(durV) && durV > 0 ? durV : NaN;
        if (Number.isNaN(val) && Number.isNaN(val2)) continue;
      } else if (isDurOnly) {
        val = decoded.dur[i];
      } else {
        val = decoded.tf[i];
      }
      if (!isDualLatency) {
        if (Number.isNaN(val)) continue;
        if ((metric === "speed" || metric === "ttft_ms") && val <= 0) continue;
      }

      visibleReqTotal += ptRc;
      const tMs = decoded.ts[i];
      const gIdx = globalTsList.length;
      globalTsList.push(tMs);
      const b = bucketsByModel.get(mi);
      b.gIdx.push(gIdx);
      b.xs.push(tMs);
      b.incs.push(val);
      if (isDualLatency) b.incs2.push(val2);
      b.toks.push(decoded.tok[i]);
      b.rcs.push(ptRc);
    }

    const M = globalTsList.length;
    if (!M) {
      stage.innerHTML = `<div class="chart-empty">${esc(tr.noChartData)}</div>`;
      return;
    }

    const globalTs = Float64Array.from(globalTsList);
    const minTs = globalTs[0];
    const maxTs = globalTs[M - 1];
    const rawSpanMs = Math.max(0, maxTs - minTs);

    const rect = stage.getBoundingClientRect();
    const W = Math.max(220, Math.round(rect.width || 640));
    const H = Math.max(216, Math.round(rect.height || 278));
    const dpr = Math.min(window.devicePixelRatio || 1, 2);

    const padL = metric === "cost" ? 52 : 48;
    const padR = isDualLatency ? 48 : 16;
    const padT = isDualLatency ? 26 : 16;
    const padB = 28;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;
    const baseY = padT + plotH;

    // Build shared X pixel coordinate array globalPx[0..M-1]
    const globalPx = new Float64Array(M);
    const baseIdleMs = rawSpanMs >= 6 * 3600e3 ? 30 * 60e3 : rawSpanMs >= 60 * 60e3 ? 10 * 60e3 : 3 * 60e3;
    const slotCountHint = Math.max(1, Number(state.data?.series?.target_slots) || 1200);
    const idleThresholdMs = decoded.bucketed
      ? Math.max(baseIdleMs, (rawSpanMs / slotCountHint) * 2.5)
      : baseIdleMs;
    const breaks = [];

    let domainStart = minTs;
    let domainEnd = maxTs;
    let spanMs = rawSpanMs;

    if (isActiveScale && M >= 2) {
      const marginPx = 6;
      const innerW = Math.max(40, plotW - marginPx * 2);
      let breakCount = 0;
      let activeWeightSum = 0;
      for (let g = 1; g < M; g++) {
        const dt = Math.max(0, globalTs[g] - globalTs[g - 1]);
        if (dt > idleThresholdMs) {
          breakCount++;
        } else {
          activeWeightSum += 0.72 + 0.28 * Math.sqrt(dt / idleThresholdMs);
        }
      }
      const maxTotalBreakPx = innerW * 0.18;
      const breakPx = breakCount > 0
        ? (activeWeightSum > 0
            ? Math.min(14, maxTotalBreakPx / breakCount)
            : innerW / breakCount)
        : 0;
      const totalBreakPx = breakCount * breakPx;
      const activePxBudget = Math.max(0, innerW - totalBreakPx);
      const weightScale = activeWeightSum > 0 ? activePxBudget / activeWeightSum : 0;

      let curX = padL + marginPx;
      globalPx[0] = curX;
      for (let g = 1; g < M; g++) {
        const dt = Math.max(0, globalTs[g] - globalTs[g - 1]);
        if (dt > idleThresholdMs) {
          breaks.push({ x0: curX, x1: curX + breakPx, dt, fromTs: globalTs[g - 1], toTs: globalTs[g] });
          curX += breakPx;
        } else {
          curX += (0.72 + 0.28 * Math.sqrt(dt / idleThresholdMs)) * weightScale;
        }
        globalPx[g] = curX;
      }
    } else if (M === 1) {
      globalPx[0] = padL + plotW / 2;
      domainStart = minTs - 60000;
      domainEnd = maxTs + 60000;
      spanMs = domainEnd - domainStart;
    } else {
      // Linear wall-clock scale
      if (spanMs < 1000) {
        domainStart = minTs - 60000;
        domainEnd = maxTs + 60000;
        spanMs = domainEnd - domainStart;
      } else {
        const padMs = spanMs * 0.025;
        domainStart -= padMs;
        domainEnd += padMs;
        spanMs = domainEnd - domainStart;
      }
      for (let g = 0; g < M; g++) {
        globalPx[g] = padL + ((globalTs[g] - domainStart) / spanMs) * plotW;
      }
    }

    // Update meta pill consistently on both active and linear scales
    const pillEl = mount.querySelector("#usage-chart-pill");
    if (pillEl) {
      const dotClass = isInstant ? "chart-meta-dot inst" : "chart-meta-dot";
      let modeLabel;
      if (metric === "speed" || metric === "ttft_ms") {
        let timedCount = M;
        if (decoded.bucketed) {
          const cntSrc = state.selectedSeries
            ? (state.data.models || []).find((m) => m.model === state.selectedSeries)
            : state.data.totals;
          if (cntSrc) {
            if (metric === "speed") timedCount = cntSrc.speed_count || 0;
            else if (isDurOnly) timedCount = cntSrc.duration_count || 0;
            else if (isDualLatency) timedCount = Math.max(cntSrc.ttft_count || 0, cntSrc.duration_count || 0);
            else timedCount = cntSrc.ttft_count || 0;
          } else {
            timedCount = visibleReqTotal;
          }
        }
        modeLabel = tr.badgeTimed(timedCount);
      } else if (metric === "requests") {
        modeLabel = tr.badgeReqs(visibleReqTotal);
      } else {
        modeLabel = tr.badgePoints(decoded.bucketed ? visibleReqTotal : M);
      }
      pillEl.innerHTML = `<span class="${dotClass}"></span>${esc(modeLabel)}`;
    }

    // Build per-model typed series using shared globalPx
    const seriesList = [];
    for (const mi of allowedIndices) {
      const b = bucketsByModel.get(mi);
      const len = b.xs.length;
      if (!len) continue;
      const xs = Float64Array.from(b.xs);
      const px = new Float64Array(len);
      const incs = Float64Array.from(b.incs);
      const toks = Float64Array.from(b.toks);
      const rcs = Float64Array.from(b.rcs);
      const ys = new Float64Array(len);
      const ys2 = isDualLatency ? Float64Array.from(b.incs2) : null;
      for (let j = 0; j < len; j++) px[j] = globalPx[b.gIdx[j]];
      if (isCumulative) {
        let sum = 0;
        for (let j = 0; j < len; j++) {
          sum += incs[j];
          ys[j] = sum;
        }
      } else if (decoded.bucketed && state.chartType !== "bar" && (metric === "tokens" || metric === "cost")) {
        for (let j = 0; j < len; j++) {
          const rc = rcs[j] > 0 ? rcs[j] : 1;
          ys[j] = incs[j] / rc;
        }
      } else {
        for (let j = 0; j < len; j++) ys[j] = incs[j];
      }
      seriesList.push({
        key: modelNames[mi] || "unknown",
        color: hashColor(modelNames[mi] || "unknown"),
        xs,
        px,
        ys,
        ys2,
        incs,
        toks,
        rcs,
        len,
      });
    }

    const isDarkTheme = isDarkActive();
    const rightAccentDefault = isDarkTheme ? "#f59e0b" : "#d97706";
    const getDurColor = (s) => {
      if (seriesList.length === 1) {
        const c = String(s.color || "").toLowerCase();
        if (c === "#ea580c" || c === "#f59e0b" || c === "#d97706") {
          return isDarkTheme ? "#818cf8" : "#4f46e5";
        }
        return rightAccentDefault;
      }
      return s.color;
    };

    const totalVisiblePts = M;

    // Bar-slot aggregation when Bar mode is dense or metric === "requests" (bucketed along pixel X!)
    let barSlots = null;
    let rawMax = 0;
    let rawMaxR = 0;

    if (state.chartType === "bar" && (metric === "requests" || totalVisiblePts > 110 || (decoded.bucketed && !isInstant) || (!isInstant && !isActiveScale && totalVisiblePts > 1))) {
      const slotCount = Math.max(20, Math.min(72, Math.floor(plotW / 10)));
      const slotPx = plotW / slotCount;
      const slots = Array.from({ length: slotCount }, (_, si) => ({
        cx: padL + (si + 0.5) * slotPx,
        tStart: Infinity,
        tEnd: -Infinity,
        perSeries: seriesList.map(() => ({ sum: 0, cnt: 0, reqCnt: 0, sum2: 0, cnt2: 0 })),
      }));
      seriesList.forEach((s, si) => {
        for (let j = 0; j < s.len; j++) {
          let idx = Math.floor(((s.px[j] - padL) / plotW) * slotCount);
          if (idx < 0) idx = 0;
          if (idx >= slotCount) idx = slotCount - 1;
          const slot = slots[idx];
          if (s.xs[j] < slot.tStart) slot.tStart = s.xs[j];
          if (s.xs[j] > slot.tEnd) slot.tEnd = s.xs[j];
          const cell = slot.perSeries[si];
          const wRc = s.rcs ? Math.max(1, s.rcs[j] || 1) : 1;
          const v1 = s.incs[j];
          if (!Number.isNaN(v1)) {
            cell.sum += isInstant ? (v1 * wRc) : v1;
            cell.cnt += wRc;
            cell.reqCnt += wRc;
          }
          if (isDualLatency && s.ys2) {
            const v2 = s.ys2[j];
            if (!Number.isNaN(v2)) {
              cell.sum2 += v2 * wRc;
              cell.cnt2 += wRc;
              if (Number.isNaN(v1)) cell.reqCnt += wRc;
            }
          }
        }
      });
      for (const slot of slots) {
        if (!isInstant) {
          let stackSum = 0;
          for (const c of slot.perSeries) stackSum += c.sum;
          if (stackSum > rawMax) rawMax = stackSum;
        } else {
          for (const c of slot.perSeries) {
            if (c.cnt > 0) {
              const avg = c.sum / c.cnt;
              if (avg > rawMax) rawMax = avg;
            }
            if (isDualLatency && c.cnt2 > 0) {
              const avg2 = c.sum2 / c.cnt2;
              if (avg2 > rawMaxR) rawMaxR = avg2;
            }
          }
        }
      }
      barSlots = { slots, slotCount, slotPx };
    } else {
      for (const s of seriesList) {
        for (let j = 0; j < s.len; j++) {
          const v1 = s.ys[j];
          if (!Number.isNaN(v1) && v1 > rawMax) rawMax = v1;
          if (isDualLatency && s.ys2) {
            const v2 = s.ys2[j];
            if (!Number.isNaN(v2) && v2 > rawMaxR) rawMaxR = v2;
          }
        }
      }
    }

    // Reference averages for instantaneous metrics (Cache Hit / Speed / TTFT / Duration)
    let refAvg = 0;
    let refAvgR = 0;
    if (isInstant) {
      const mInfo = state.selectedSeries
        ? (state.data.models || []).find((m) => m.model === state.selectedSeries)
        : null;
      const refSrc = state.selectedSeries ? mInfo : state.data.totals;
      if (metric === "speed") {
        refAvg = refSrc?.avg_speed || 0;
      } else if (metric === "cache_hit") {
        refAvg = (refSrc?.cache_hit || 0) * 100;
      } else if (isDualLatency) {
        refAvg = refSrc?.avg_ttft_ms || 0;
        refAvgR = refSrc?.avg_duration_ms || 0;
      } else if (isDurOnly) {
        refAvg = refSrc?.avg_duration_ms || 0;
      } else {
        refAvg = refSrc?.avg_ttft_ms || 0;
      }
      if (refAvg > rawMax) rawMax = refAvg;
      if (isDualLatency && refAvgR > rawMaxR) rawMaxR = refAvgR;
    }

    const computeClippedCeiling = (maxVal, refVal, vals) => {
      if (vals.length >= 10 && maxVal > 0) {
        vals.sort((a, b) => a - b);
        const p95 = vals[Math.min(vals.length - 1, Math.floor(vals.length * 0.95))] || maxVal;
        if (maxVal > p95 * 2.2) {
          const ceiling = Math.max(p95 * 1.35, refVal * 1.8);
          if (ceiling < maxVal) {
            return { ceiling, clipped: true };
          }
        }
      }
      return { ceiling: maxVal, clipped: false };
    };

    let yCeilingRaw = rawMax;
    let yClipped = false;
    let yCeilingRawR = rawMaxR;
    let yClippedR = false;
    if (isInstant && metric !== "cache_hit" && totalVisiblePts >= 20) {
      const allVals = [];
      const allValsR = [];
      if (barSlots) {
        for (const slot of barSlots.slots) {
          for (const c of slot.perSeries) {
            if (c.cnt > 0) allVals.push(c.sum / c.cnt);
            if (isDualLatency && c.cnt2 > 0) allValsR.push(c.sum2 / c.cnt2);
          }
        }
      } else {
        for (const s of seriesList) {
          for (let j = 0; j < s.len; j++) {
            if (!Number.isNaN(s.ys[j])) allVals.push(s.ys[j]);
            if (isDualLatency && s.ys2 && !Number.isNaN(s.ys2[j])) allValsR.push(s.ys2[j]);
          }
        }
      }
      const leftRes = computeClippedCeiling(rawMax, refAvg, allVals);
      yCeilingRaw = leftRes.ceiling;
      yClipped = leftRes.clipped;
      if (isDualLatency) {
        const rightRes = computeClippedCeiling(rawMaxR, refAvgR, allValsR);
        yCeilingRawR = rightRes.ceiling;
        yClippedR = rightRes.clipped;
      }
    }

    const isCacheZoom = metric === "cache_hit" && state.cacheYScale === "zoom";
    const CACHE_ZOOM_STOPS = [
      { v: 0, p: 0.0 },
      { v: 90, p: 0.2 },
      { v: 95, p: 0.4 },
      { v: 98, p: 0.6 },
      { v: 99, p: 0.8 },
      { v: 100, p: 1.0 },
    ];
    const primaryCeiling = isDualLatency && yCeilingRaw <= 0 ? yCeilingRawR : yCeilingRaw;
    const { yMax, yTicks } = metric === "cache_hit"
      ? { yMax: 100, yTicks: isCacheZoom ? 5 : 4 }
      : computeNiceYAxis(primaryCeiling, { integerOnly: metric === "requests" });
    const yMaxR = isDualLatency
      ? computeNiceYAxis(yCeilingRawR > 0 ? yCeilingRawR : yMax, { fixedTicks: yTicks }).yMax
      : 0;
    const yTickValues = isCacheZoom
      ? CACHE_ZOOM_STOPS.map((s) => s.v)
      : Array.from({ length: yTicks + 1 }, (_, i) => (yMax / yTicks) * i);
    const yFor = (v) => {
      const clamped = Math.min(yMax, Math.max(0, v));
      if (isCacheZoom) {
        let p = 0;
        for (let k = 1; k < CACHE_ZOOM_STOPS.length; k++) {
          const a = CACHE_ZOOM_STOPS[k - 1];
          const b = CACHE_ZOOM_STOPS[k];
          if (clamped <= b.v) {
            p = a.p + ((clamped - a.v) / (b.v - a.v)) * (b.p - a.p);
            break;
          }
        }
        return baseY - p * plotH;
      }
      return baseY - (clamped / yMax) * plotH;
    };
    const yForR = (v) => {
      const clamped = Math.min(yMaxR, Math.max(0, v));
      return baseY - (clamped / yMaxR) * plotH;
    };

    // Setup dual HiDPI canvases
    let baseCanvas = stage.querySelector("#usage-chart-base");
    let overlayCanvas = stage.querySelector("#usage-chart-overlay");
    if (!baseCanvas || !overlayCanvas) {
      stage.innerHTML = `<canvas class="chart-canvas" id="usage-chart-base"></canvas><canvas class="chart-canvas chart-overlay" id="usage-chart-overlay"></canvas>`;
      baseCanvas = stage.querySelector("#usage-chart-base");
      overlayCanvas = stage.querySelector("#usage-chart-overlay");
    }
    const pxW = Math.round(W * dpr);
    const pxH = Math.round(H * dpr);
    if (baseCanvas.width !== pxW || baseCanvas.height !== pxH) {
      baseCanvas.width = pxW;
      baseCanvas.height = pxH;
      overlayCanvas.width = pxW;
      overlayCanvas.height = pxH;
    }

    const cs = getComputedStyle(document.documentElement);
    const cGrid = cs.getPropertyValue("--grid-line").trim() || "rgba(100,116,139,0.14)";
    const cMuted = cs.getPropertyValue("--text-muted").trim() || "#8992a5";
    const cSurface = cs.getPropertyValue("--surface").trim() || "#ffffff";
    const cFont = cs.getPropertyValue("--font-sans").trim() || "system-ui, sans-serif";

    const ctx = baseCanvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);

    const fmtTickY = (v) => {
      if (metric === "cache_hit") return `${Math.round(v)}%`;
      if (v === 0) return "0";
      if (metric === "tokens") return compact(v);
      if (metric === "cost") {
        if (v >= 100) return `$${Math.round(v)}`;
        if (Math.abs(v - Math.round(v)) < 1e-6) return `$${Math.round(v)}`;
        return `$${v.toFixed(v < 1 ? 2 : 1)}`;
      }
      if (metric === "requests") return compact(v);
      if (metric === "speed") return `${Math.round(v)}`;
      if (metric === "ttft_ms") {
        const sec = v / 1000;
        return Math.abs(sec - Math.round(sec)) < 1e-6 ? `${Math.round(sec)}s` : `${sec.toFixed(1)}s`;
      }
      return String(v);
    };

    // 1. Subtle Idle-Break Seam Bands (only for compressed active-time axis, top <= 8 largest breaks)
    if (isActiveScale && breaks.length > 0) {
      const topBreaks = [...breaks]
        .sort((a, b) => b.dt - a.dt)
        .slice(0, 10)
        .sort((a, b) => a.x0 - b.x0);
      let lastDrawnX = -100;
      for (const br of topBreaks) {
        const midX = (br.x0 + br.x1) / 2;
        if (midX - lastDrawnX < 28) continue;
        lastDrawnX = midX;
        const seamW = Math.max(4, br.x1 - br.x0);
        ctx.save();
        ctx.fillStyle = "rgba(128, 138, 160, 0.065)";
        ctx.fillRect(midX - seamW / 2, padT, seamW, plotH);
        // Subtle break notch on baseline
        ctx.strokeStyle = hexToRgba(cMuted, 0.45);
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(midX - 2.5, baseY + 3);
        ctx.lineTo(midX - 0.5, baseY - 3);
        ctx.moveTo(midX + 0.5, baseY + 3);
        ctx.lineTo(midX + 2.5, baseY - 3);
        ctx.stroke();
        ctx.restore();
      }
    }

    // 2. Horizontal gridlines + Y ticks (with subtle compressed low-zone shading for Cache Hit zoom mode)
    if (isCacheZoom) {
      const y90 = Math.round(yFor(90)) + 0.5;
      ctx.save();
      ctx.fillStyle = "rgba(128, 138, 160, 0.048)";
      ctx.fillRect(padL, y90, plotW, baseY - y90);
      // Subtle Y-axis scale-break notch between 0% and 90%
      const midBreakY = (y90 + baseY) / 2;
      ctx.strokeStyle = hexToRgba(cMuted, 0.5);
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(padL - 5, midBreakY - 0.5);
      ctx.lineTo(padL + 1, midBreakY - 3.5);
      ctx.moveTo(padL - 5, midBreakY + 3.5);
      ctx.lineTo(padL + 1, midBreakY + 0.5);
      ctx.stroke();
      ctx.restore();
    }
    ctx.font = `11px ${cFont}`;
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    const rightHeaderColor = seriesList.length === 1 ? getDurColor(seriesList[0]) : cMuted;
    const leftHeaderColor = seriesList.length === 1 && isDualLatency ? seriesList[0].color : cMuted;
    for (let i = 0; i < yTickValues.length; i++) {
      const val = yTickValues[i];
      const y = Math.round(yFor(val)) + 0.5;
      ctx.save();
      ctx.beginPath();
      ctx.strokeStyle = isCacheZoom && i === 1 ? hexToRgba(cMuted, 0.32) : cGrid;
      ctx.lineWidth = 1;
      if (i > 0) ctx.setLineDash(isCacheZoom && i === 1 ? [4, 3] : [3, 3]);
      ctx.moveTo(padL, y);
      ctx.lineTo(W - padR, y);
      ctx.stroke();
      ctx.restore();
      ctx.fillStyle = cMuted;
      ctx.textAlign = "right";
      ctx.fillText(fmtTickY(val), padL - 8, y);
      if (isDualLatency) {
        const valR = (yMaxR / yTicks) * i;
        ctx.fillStyle = seriesList.length === 1 ? hexToRgba(rightHeaderColor, 0.85) : cMuted;
        ctx.textAlign = "left";
        ctx.fillText(fmtTickY(valR), W - padR + 8, y);
      }
    }
    if (isDualLatency) {
      // Crisp top axis legend headers directly above left (TTFT) & right (Duration) Y-axes
      ctx.save();
      ctx.font = `600 10.5px ${cFont}`;
      ctx.textBaseline = "middle";
      const headerY = 10;
      // Left header: solid swatch + 首字 (左轴)
      ctx.strokeStyle = leftHeaderColor;
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(padL, headerY);
      ctx.lineTo(padL + 12, headerY);
      ctx.stroke();
      ctx.fillStyle = leftHeaderColor;
      ctx.textAlign = "left";
      ctx.fillText(tr.axisTtftLeft, padL + 16, headerY);
      // Right header: 总耗时 (右轴) + dashed swatch
      ctx.fillStyle = rightHeaderColor;
      ctx.textAlign = "right";
      ctx.fillText(tr.axisDurRight, W - padR - 17, headerY);
      ctx.strokeStyle = rightHeaderColor;
      ctx.lineWidth = 1.8;
      ctx.setLineDash([4, 2.5]);
      ctx.beginPath();
      ctx.moveTo(W - padR - 13, headerY);
      ctx.lineTo(W - padR, headerY);
      ctx.stroke();
      ctx.restore();
    }

    // 3. Smart X-Axis Ticks (deduplicated real timestamps at active positions!)
    const xTickCount = Math.max(4, Math.min(7, Math.floor(plotW / 115)));
    ctx.textBaseline = "top";
    ctx.fillStyle = cMuted;
    if (isActiveScale && M >= 2) {
      const tickItems = [];
      for (let i = 0; i <= xTickCount; i++) {
        const targetX = padL + 6 + (i / xTickCount) * (plotW - 12);
        const gIdx = nearestSortedIndex(globalPx, targetX);
        tickItems.push({ i, x: globalPx[gIdx], ts: globalTs[gIdx] });
      }
      // Check if ticks share dates so we include HH:mm whenever multiple ticks fall on the same date
      const dayKeys = tickItems.map((it) => {
        const d = new Date(it.ts);
        return `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
      });
      const uniqueDays = new Set(dayKeys);
      const sameSingleDay = uniqueDays.size === 1;
      const hasRepeatedDay = uniqueDays.size < tickItems.length;

      const fmtCompressedTick = (ms) => {
        const d = new Date(ms);
        const mo = String(d.getMonth() + 1).padStart(2, "0");
        const da = String(d.getDate()).padStart(2, "0");
        const hh = String(d.getHours()).padStart(2, "0");
        const mm = String(d.getMinutes()).padStart(2, "0");
        const ss = String(d.getSeconds()).padStart(2, "0");
        if (sameSingleDay) return rawSpanMs <= 12 * 60e3 ? `${hh}:${mm}:${ss}` : `${hh}:${mm}`;
        if (hasRepeatedDay || rawSpanMs <= 4 * 86400e3) return `${mo}/${da} ${hh}:${mm}`;
        return `${mo}/${da}`;
      };

      let prevLabel = "";
      let prevLabelX = -100;
      for (const it of tickItems) {
        const lbl = fmtCompressedTick(it.ts);
        if (lbl === prevLabel || (it.i > 0 && it.x - prevLabelX < 58)) continue;
        ctx.textAlign = it.i === 0 ? "left" : it.i === xTickCount ? "right" : "center";
        const drawX = it.i === 0 ? padL : it.i === xTickCount ? W - padR : it.x;
        ctx.fillText(lbl, drawX, baseY + 9);
        prevLabel = lbl;
        prevLabelX = drawX;
      }
    } else {
      const linTimes = [];
      for (let i = 0; i <= xTickCount; i++) {
        linTimes.push(domainStart + (i / xTickCount) * spanMs);
      }
      const linLabels = formatAxisTickLabels(linTimes, spanMs);
      for (let i = 0; i <= xTickCount; i++) {
        const ratio = i / xTickCount;
        const x = padL + ratio * plotW;
        ctx.textAlign = i === 0 ? "left" : i === xTickCount ? "right" : "center";
        ctx.fillText(linLabels[i], x, baseY + 9);
      }
    }

    // 4. Series Geometry
    ctx.save();
    ctx.beginPath();
    ctx.rect(padL - 2, padT - 4, plotW + 4, plotH + 6);
    ctx.clip();

    if (state.chartType === "area") {
      const drawOrder = [...seriesList].reverse();
      const gapBreakMs = isActiveScale ? idleThresholdMs : spanMs * 0.22;

      const drawInstantCurve = (xsRaw, pxRaw, ysRaw, rawLen, yFn, yMaxVal, clippedFlag, color, opts = {}) => {
        const { dashed = false, hollowDots = false, areaFill = true, alpha = 1, denseAlpha = 0.78 } = opts;
        // Compact out NaN entries (e.g., pure tool calls with Duration but no TTFT)
        let validCount = 0;
        for (let j = 0; j < rawLen; j++) {
          if (!Number.isNaN(ysRaw[j])) validCount++;
        }
        if (!validCount) return;
        let xs = xsRaw;
        let px = pxRaw;
        let ys = ysRaw;
        let len = rawLen;
        if (validCount < rawLen) {
          xs = new Float64Array(validCount);
          px = new Float64Array(validCount);
          ys = new Float64Array(validCount);
          let w = 0;
          for (let j = 0; j < rawLen; j++) {
            if (!Number.isNaN(ysRaw[j])) {
              xs[w] = xsRaw[j];
              px[w] = pxRaw[j];
              ys[w] = ysRaw[j];
              w++;
            }
          }
          len = validCount;
        }

        const drawDot = (ox, oy, r) => {
          ctx.beginPath();
          ctx.arc(ox, oy, r, 0, Math.PI * 2);
          if (hollowDots) {
            ctx.fillStyle = cSurface;
            ctx.fill();
            ctx.strokeStyle = hexToRgba(color, alpha);
            ctx.lineWidth = Math.max(1.3, r * 0.55);
            ctx.stroke();
          } else {
            ctx.fillStyle = hexToRgba(color, alpha);
            ctx.fill();
            if (r >= 2.4) {
              ctx.strokeStyle = cSurface;
              ctx.lineWidth = 1.2;
              ctx.stroke();
            }
          }
        };

        if (len === 1) {
          drawDot(px[0], yFn(ys[0]), hollowDots ? 3.6 : 4);
          return;
        }

        const maxColsTotal = Math.max(300, Math.round(plotW));
        const overallDec = decimatePixelColumns(px, ys, maxColsTotal);
        const drawClipTriangle = (ox) => {
          const oy = padT + 4;
          ctx.beginPath();
          ctx.moveTo(ox, oy - 3.5);
          ctx.lineTo(ox + 3, oy + 2);
          ctx.lineTo(ox - 3, oy + 2);
          ctx.closePath();
          ctx.fill();
        };

        let segStart = 0;
        const drawSeg = (from, to) => {
          if (to < from) return;
          if (to === from) {
            const ox = px[from];
            const oy = yFn(ys[from]);
            drawDot(ox, oy, hollowDots ? 3 : 3.4);
            if (clippedFlag && ys[from] > yMaxVal) {
              ctx.fillStyle = hexToRgba(color, alpha);
              drawClipTriangle(ox);
            }
            return;
          }
          const segPxRaw = px.subarray(from, to + 1);
          const segYsRaw = ys.subarray(from, to + 1);
          const segWidthCols = Math.max(16, Math.round(segPxRaw[segPxRaw.length - 1] - segPxRaw[0]));
          const segDec = decimatePixelColumns(segPxRaw, segYsRaw, Math.min(maxColsTotal, segWidthCols));
          const spx = segDec.px;
          const spy = new Float64Array(segDec.len);
          for (let k = 0; k < segDec.len; k++) spy[k] = yFn(segDec.val[k]);

          if (!segDec.decimated && !overallDec.decimated) {
            if (areaFill) {
              const grad = ctx.createLinearGradient(0, padT, 0, baseY);
              grad.addColorStop(0, hexToRgba(color, 0.14));
              grad.addColorStop(1, hexToRgba(color, 0.0));
              ctx.beginPath();
              traceMonotoneCanvas(ctx, spx, spy, segDec.len, baseY, padT);
              ctx.lineTo(spx[segDec.len - 1], baseY);
              ctx.lineTo(spx[0], baseY);
              ctx.closePath();
              ctx.fillStyle = grad;
              ctx.fill();
            }

            ctx.save();
            ctx.beginPath();
            traceMonotoneCanvas(ctx, spx, spy, segDec.len, baseY, padT);
            ctx.strokeStyle = hexToRgba(color, alpha);
            ctx.lineWidth = dashed ? 1.65 : 1.8;
            ctx.lineJoin = "round";
            ctx.lineCap = "round";
            if (dashed) ctx.setLineDash([5, 3.5]);
            ctx.stroke();
            ctx.restore();
          } else {
            ctx.save();
            ctx.beginPath();
            ctx.moveTo(spx[0], spy[0]);
            for (let k = 1; k < segDec.len; k++) ctx.lineTo(spx[k], spy[k]);
            ctx.strokeStyle = hexToRgba(color, denseAlpha);
            ctx.lineWidth = dashed ? 1.15 : 1.25;
            ctx.lineJoin = "round";
            if (dashed) ctx.setLineDash([4, 3]);
            ctx.stroke();
            ctx.restore();
          }

          if (clippedFlag) {
            ctx.fillStyle = hexToRgba(color, alpha);
            for (let k = 0; k < segDec.len; k++) {
              if (segDec.val[k] > yMaxVal) drawClipTriangle(spx[k]);
            }
          }
        };

        for (let j = 1; j < len; j++) {
          if (xs[j] - xs[j - 1] > gapBreakMs) {
            drawSeg(segStart, j - 1);
            if (!isActiveScale) {
              ctx.save();
              ctx.beginPath();
              ctx.setLineDash([3, 4]);
              ctx.strokeStyle = hexToRgba(color, 0.28);
              ctx.lineWidth = 1.2;
              ctx.moveTo(px[j - 1], yFn(ys[j - 1]));
              ctx.lineTo(px[j], yFn(ys[j]));
              ctx.stroke();
              ctx.restore();
            }
            segStart = j;
          }
        }
        drawSeg(segStart, len - 1);

        if (len <= 200) {
          const r = len <= 45 ? 3.1 : len <= 110 ? 2.4 : 1.8;
          for (let j = 0; j < len; j++) {
            drawDot(px[j], yFn(ys[j]), hollowDots ? Math.max(1.8, r - 0.3) : r);
          }
        }
      };

      if (isDualLatency) {
        // Pass 1: Right-axis Total Duration curves underneath (dashed + hollow dots)
        for (const s of drawOrder) {
          const durColor = getDurColor(s);
          const isSolo = seriesList.length === 1;
          drawInstantCurve(s.xs, s.px, s.ys2, s.len, yForR, yMaxR, yClippedR, durColor, {
            dashed: true,
            hollowDots: true,
            areaFill: false,
            alpha: isSolo ? 0.92 : 0.62,
            denseAlpha: isSolo ? 0.8 : 0.48,
          });
        }
        // Pass 2: Left-axis TTFT curves on top (solid + filled dots)
        for (const s of drawOrder) {
          drawInstantCurve(s.xs, s.px, s.ys, s.len, yFor, yMax, yClipped, s.color, {
            dashed: false,
            hollowDots: false,
            areaFill: seriesList.length === 1,
            alpha: 1,
            denseAlpha: 0.85,
          });
        }
      } else {
        for (const s of drawOrder) {
          if (isCumulative) {
            const dec = decimatePixelColumns(s.px, s.ys, Math.max(300, Math.round(plotW)));
            const px = dec.px;
            const py = new Float64Array(dec.len);
            for (let j = 0; j < dec.len; j++) py[j] = yFor(dec.val[j]);
            if (dec.len >= 2) {
              const grad = ctx.createLinearGradient(0, padT, 0, baseY);
              grad.addColorStop(0, hexToRgba(s.color, 0.22));
              grad.addColorStop(1, hexToRgba(s.color, 0.01));
              ctx.beginPath();
              traceMonotoneCanvas(ctx, px, py, dec.len, baseY, padT);
              ctx.lineTo(px[dec.len - 1], baseY);
              ctx.lineTo(px[0], baseY);
              ctx.closePath();
              ctx.fillStyle = grad;
              ctx.fill();

              ctx.beginPath();
              traceMonotoneCanvas(ctx, px, py, dec.len, baseY, padT);
              ctx.strokeStyle = s.color;
              ctx.lineWidth = 2;
              ctx.lineJoin = "round";
              ctx.lineCap = "round";
              ctx.stroke();
            } else if (dec.len === 1) {
              ctx.beginPath();
              ctx.arc(px[0], py[0], 3.5, 0, Math.PI * 2);
              ctx.fillStyle = s.color;
              ctx.fill();
            }
            if (s.len <= 90) {
              for (let j = 0; j < s.len; j++) {
                ctx.beginPath();
                ctx.arc(s.px[j], yFor(s.ys[j]), s.len <= 25 ? 3 : 2.1, 0, Math.PI * 2);
                ctx.fillStyle = s.color;
                ctx.fill();
              }
            }
          } else {
            drawInstantCurve(s.xs, s.px, s.ys, s.len, yFor, yMax, yClipped, s.color);
          }
        }
      }
    } else if (barSlots) {
      const { slots, slotCount, slotPx } = barSlots;
      const barW = Math.max(2.5, Math.min(18, slotPx * 0.72));
      for (let i = 0; i < slotCount; i++) {
        const slot = slots[i];
        const cx = slot.cx;
        if (!isInstant) {
          let stack = 0;
          for (let si = seriesList.length - 1; si >= 0; si--) {
            const val = slot.perSeries[si].sum;
            if (val <= 0) continue;
            const yTop = yFor(stack + val);
            const yBot = yFor(stack);
            const h = Math.max(1.5, yBot - yTop);
            ctx.fillStyle = hexToRgba(seriesList[si].color, 0.88);
            ctx.fillRect(cx - barW / 2, yTop, barW, h);
            stack += val;
          }
        } else if (isDualLatency) {
          const active = [];
          for (let si = 0; si < seriesList.length; si++) {
            const c = slot.perSeries[si];
            if (c.cnt > 0 || c.cnt2 > 0) {
              active.push({
                si,
                valL: c.cnt > 0 ? c.sum / c.cnt : NaN,
                valR: c.cnt2 > 0 ? c.sum2 / c.cnt2 : NaN,
              });
            }
          }
          if (active.length) {
            const groupW = Math.max(3, (barW - (active.length - 1)) / active.length);
            const halfW = Math.max(1.5, (groupW - 1) / 2);
            active.forEach((item, ai) => {
              const s = seriesList[item.si];
              const gx = cx - barW / 2 + ai * (groupW + 1);
              if (!Number.isNaN(item.valL)) {
                const yTop = yFor(item.valL);
                const h = Math.max(2, baseY - yTop);
                ctx.fillStyle = hexToRgba(s.color, 0.88);
                ctx.fillRect(gx, baseY - h, halfW, h);
                if (yClipped && item.valL > yMax) {
                  const ox = gx + halfW / 2;
                  const oy = padT + 4;
                  ctx.fillStyle = s.color;
                  ctx.beginPath();
                  ctx.moveTo(ox, oy - 3.5);
                  ctx.lineTo(ox + 3, oy + 2);
                  ctx.lineTo(ox - 3, oy + 2);
                  ctx.closePath();
                  ctx.fill();
                }
              }
              if (!Number.isNaN(item.valR)) {
                const durCol = getDurColor(s);
                const yTopR = yForR(item.valR);
                const hR = Math.max(2, baseY - yTopR);
                ctx.fillStyle = hexToRgba(durCol, 0.34);
                ctx.fillRect(gx + halfW + 1, baseY - hR, halfW, hR);
                ctx.strokeStyle = hexToRgba(durCol, 0.85);
                ctx.lineWidth = 0.8;
                ctx.strokeRect(gx + halfW + 1 + 0.4, baseY - hR + 0.4, Math.max(0.5, halfW - 0.8), Math.max(0.5, hR - 0.8));
                if (yClippedR && item.valR > yMaxR) {
                  const ox = gx + halfW + 1 + halfW / 2;
                  const oy = padT + 4;
                  ctx.fillStyle = durCol;
                  ctx.beginPath();
                  ctx.moveTo(ox, oy - 3.5);
                  ctx.lineTo(ox + 3, oy + 2);
                  ctx.lineTo(ox - 3, oy + 2);
                  ctx.closePath();
                  ctx.fill();
                }
              }
            });
          }
        } else {
          const active = [];
          for (let si = 0; si < seriesList.length; si++) {
            const c = slot.perSeries[si];
            if (c.cnt > 0) active.push({ si, val: c.sum / c.cnt });
          }
          if (active.length) {
            const subW = Math.max(2, (barW - (active.length - 1)) / active.length);
            active.forEach((item, ai) => {
              const yTop = yFor(item.val);
              const h = Math.max(2, baseY - yTop);
              const x = cx - barW / 2 + ai * (subW + 1);
              ctx.fillStyle = hexToRgba(seriesList[item.si].color, 0.88);
              ctx.fillRect(x, baseY - h, subW, h);
              if (yClipped && item.val > yMax) {
                const ox = x + subW / 2;
                const oy = padT + 4;
                ctx.fillStyle = seriesList[item.si].color;
                ctx.beginPath();
                ctx.moveTo(ox, oy - 3.5);
                ctx.lineTo(ox + 3, oy + 2);
                ctx.lineTo(ox - 3, oy + 2);
                ctx.closePath();
                ctx.fill();
              }
            });
          }
        }
      }
    } else {
      const barW = Math.max(3, Math.min(10, (plotW / Math.max(12, totalVisiblePts)) * 0.65));
      for (const s of [...seriesList].reverse()) {
        const durCol = isDualLatency ? getDurColor(s) : s.color;
        for (let j = 0; j < s.len; j++) {
          if (isDualLatency) {
            const hw = Math.max(2, barW / 2);
            if (!Number.isNaN(s.ys[j])) {
              const yTop = yFor(s.ys[j]);
              const h = Math.max(2, baseY - yTop);
              ctx.fillStyle = hexToRgba(s.color, 0.86);
              ctx.fillRect(s.px[j] - hw - 0.5, baseY - h, hw, h);
              if (yClipped && s.ys[j] > yMax) {
                const ox = s.px[j] - hw / 2 - 0.5;
                const oy = padT + 4;
                ctx.fillStyle = s.color;
                ctx.beginPath();
                ctx.moveTo(ox, oy - 3.5);
                ctx.lineTo(ox + 3, oy + 2);
                ctx.lineTo(ox - 3, oy + 2);
                ctx.closePath();
                ctx.fill();
              }
            }
            if (s.ys2 && !Number.isNaN(s.ys2[j])) {
              const yTopR = yForR(s.ys2[j]);
              const hR = Math.max(2, baseY - yTopR);
              ctx.fillStyle = hexToRgba(durCol, 0.34);
              ctx.fillRect(s.px[j] + 0.5, baseY - hR, hw, hR);
              ctx.strokeStyle = hexToRgba(durCol, 0.85);
              ctx.lineWidth = 0.8;
              ctx.strokeRect(s.px[j] + 0.9, baseY - hR + 0.4, Math.max(0.5, hw - 0.8), Math.max(0.5, hR - 0.8));
              if (yClippedR && s.ys2[j] > yMaxR) {
                const ox = s.px[j] + hw / 2 + 0.5;
                const oy = padT + 4;
                ctx.fillStyle = durCol;
                ctx.beginPath();
                ctx.moveTo(ox, oy - 3.5);
                ctx.lineTo(ox + 3, oy + 2);
                ctx.lineTo(ox - 3, oy + 2);
                ctx.closePath();
                ctx.fill();
              }
            }
          } else {
            ctx.fillStyle = hexToRgba(s.color, 0.86);
            const x = s.px[j] - barW / 2;
            const yTop = yFor(s.ys[j]);
            const h = Math.max(2, baseY - yTop);
            ctx.fillRect(x, baseY - h, barW, h);
            if (yClipped && s.ys[j] > yMax) {
              const ox = s.px[j];
              const oy = padT + 4;
              ctx.fillStyle = s.color;
              ctx.beginPath();
              ctx.moveTo(ox, oy - 3.5);
              ctx.lineTo(ox + 3, oy + 2);
              ctx.lineTo(ox - 3, oy + 2);
              ctx.closePath();
              ctx.fill();
            }
          }
        }
      }
    }

    // 5. Average Reference Line(s) for instantaneous metrics (Cache Hit / Speed / TTFT + Duration)
    const drawRefLine = (yPos, label, align, strokeColor, dash) => {
      const refY = Math.round(yPos) + 0.5;
      ctx.save();
      ctx.beginPath();
      ctx.setLineDash(dash);
      ctx.strokeStyle = strokeColor;
      ctx.lineWidth = 1.2;
      ctx.moveTo(padL, refY);
      ctx.lineTo(W - padR, refY);
      ctx.stroke();
      ctx.font = `600 10.5px ${cFont}`;
      const tw = ctx.measureText(label).width;
      const bx = align === "left" ? padL + 6 : W - padR - tw - 12;
      const by = refY - 19 >= padT + 2 ? refY - 19 : Math.min(baseY - 18, refY + 4);
      ctx.fillStyle = hexToRgba(cSurface, 0.9);
      ctx.fillRect(bx, by, tw + 10, 16);
      ctx.fillStyle = strokeColor;
      ctx.textAlign = "left";
      ctx.textBaseline = "middle";
      ctx.fillText(label, bx + 5, by + 8);
      ctx.restore();
    };

    if (isDualLatency) {
      if (refAvg > 0) {
        drawRefLine(
          yFor(refAvg),
          tr.avgRefTtft(fmtSec(refAvg, state.lang)),
          "left",
          seriesList.length === 1 ? hexToRgba(leftHeaderColor, 0.8) : hexToRgba(cMuted, 0.72),
          [5, 4]
        );
      }
      if (refAvgR > 0) {
        drawRefLine(
          yForR(refAvgR),
          tr.avgRefDur(fmtSec(refAvgR, state.lang)),
          "right",
          seriesList.length === 1 ? hexToRgba(rightHeaderColor, 0.85) : hexToRgba(cMuted, 0.65),
          [2, 3]
        );
      }
    } else if (isInstant && (refAvg > 0 || metric === "cache_hit")) {
      const refText = metric === "speed"
        ? fmtSpeed(refAvg, state.lang)
        : metric === "cache_hit"
          ? `${refAvg.toFixed(1)}%`
          : fmtSec(refAvg, state.lang);
      drawRefLine(yFor(refAvg), tr.avgRef(refText), "right", hexToRgba(cMuted, 0.65), [5, 4]);
    }

    ctx.restore();

    // 6. Ultra-fast O(log N) Overlay Hover Layer (searches s.px directly — identical on both scales!)
    const octx = overlayCanvas.getContext("2d");
    octx.setTransform(dpr, 0, 0, dpr, 0, 0);
    octx.clearRect(0, 0, W, H);

    const drawHover = (clientX, clientY) => {
      if (!overlayCanvas.isConnected) return;
      const box = overlayCanvas.getBoundingClientRect();
      const mx = clientX - box.left;
      const my = clientY - box.top;
      if (mx < padL - 6 || mx > W - padR + 6 || my < padT - 6 || my > baseY + 6) {
        octx.clearRect(0, 0, W, H);
        hideTooltip();
        return;
      }

      octx.clearRect(0, 0, W, H);

      if (barSlots) {
        const { slots, slotCount } = barSlots;
        let idx = Math.floor(((mx - padL) / plotW) * slotCount);
        if (idx < 0) idx = 0;
        if (idx >= slotCount) idx = slotCount - 1;
        const slot = slots[idx];
        const cx = slot.cx;
        octx.save();
        octx.beginPath();
        octx.setLineDash([3, 3]);
        octx.strokeStyle = cMuted;
        octx.lineWidth = 1;
        octx.moveTo(cx, padT);
        octx.lineTo(cx, baseY);
        octx.stroke();
        octx.restore();

        const rows = [];
        let sum = 0;
        let totalCnt = 0;
        seriesList.forEach((s, si) => {
          const cell = slot.perSeries[si];
          if (isDualLatency) {
            if (!cell.cnt && !cell.cnt2) return;
            const valL = cell.cnt > 0 ? cell.sum / cell.cnt : 0;
            const valR = cell.cnt2 > 0 ? cell.sum2 / cell.cnt2 : 0;
            const rcSlot = cell.reqCnt || Math.max(cell.cnt, cell.cnt2);
            totalCnt += rcSlot;
            rows.push({ key: s.key, color: s.color, val: valR || valL, valL, valR, cnt: rcSlot });
            return;
          }
          if (!cell.cnt) return;
          const val = isInstant ? cell.sum / cell.cnt : cell.sum;
          sum += val;
          const rcSlot = cell.reqCnt || cell.cnt;
          totalCnt += rcSlot;
          rows.push({ key: s.key, color: s.color, val, cnt: rcSlot });
        });
        rows.sort((a, b) => b.val - a.val);
        let title = "—";
        if (Number.isFinite(slot.tStart)) {
          if (slot.tStart === slot.tEnd) {
            title = formatFullTipTime(slot.tStart);
          } else {
            const tS = formatAxisTime(slot.tStart, rawSpanMs);
            const tE = formatAxisTime(slot.tEnd, rawSpanMs);
            title = tS === tE
              ? `${formatFullTipTime(slot.tStart)} – ${formatFullTipTime(slot.tEnd)}`
              : `${tS} – ${tE}`;
          }
        }
        const totalTag = !isInstant && rows.length > 1 ? `<span class="tip-val">${esc(formatMetricVal(metric, sum, state.lang))}</span>` : (totalCnt ? `<span class="tip-val">${totalCnt} ${esc(tr.tipCalls)}</span>` : "");
        const rowsHtml = rows.length
          ? rows
              .map((r) => {
                if (isDualLatency) {
                  const lTxt = r.valL > 0 ? fmtSec(r.valL, state.lang) : "—";
                  const rTxt = r.valR > 0 ? fmtSec(r.valR, state.lang) : "—";
                  return `<div class="tip-row"><span class="tip-name"><span class="swatch" style="background:${r.color}"></span>${esc(r.key)}</span><span class="tip-val">${esc(`${lTxt} / ${rTxt}`)}</span></div>`;
                }
                return `<div class="tip-row"><span class="tip-name"><span class="swatch" style="background:${r.color}"></span>${esc(r.key)}</span><span class="tip-val">${esc(formatMetricVal(metric, r.val, state.lang))}</span></div>`;
              })
              .join("")
          : `<div class="tip-row"><span class="tip-name">${esc(tr.emptySlot)}</span></div>`;
        showTooltip(`<div class="tip-title"><span>${esc(title)}</span>${totalTag}</div>${rowsHtml}`, clientX, clientY);
        return;
      }

      // Per-request O(log N) binary search directly on pixel X coordinates s.px
      let best = null;
      let bestScore = Infinity;

      for (const s of seriesList) {
        const idx = nearestSortedIndex(s.px, mx);
        const px = s.px[idx];
        const py1 = !Number.isNaN(s.ys[idx]) ? yFor(s.ys[idx]) : NaN;
        const py2 = isDualLatency && s.ys2 && !Number.isNaN(s.ys2[idx]) ? yForR(s.ys2[idx]) : NaN;
        const dxPx = Math.abs(px - mx);
        let dyPx = 0;
        if (!Number.isNaN(py1) && !Number.isNaN(py2)) {
          dyPx = Math.min(Math.abs(py1 - my), Math.abs(py2 - my));
        } else if (!Number.isNaN(py1)) {
          dyPx = Math.abs(py1 - my);
        } else if (!Number.isNaN(py2)) {
          dyPx = Math.abs(py2 - my);
        }
        const score = dxPx * 2.2 + dyPx * 0.45;
        if (score < bestScore) {
          bestScore = score;
          best = { s, idx, px, py1, py2 };
        }
      }

      if (!best) {
        hideTooltip();
        return;
      }

      const { s, idx, px, py1, py2 } = best;

      octx.save();
      octx.beginPath();
      octx.setLineDash([3, 3]);
      octx.strokeStyle = cMuted;
      octx.lineWidth = 1;
      octx.moveTo(Math.round(px) + 0.5, padT);
      octx.lineTo(Math.round(px) + 0.5, baseY);
      octx.stroke();

      if (isDualLatency && !Number.isNaN(py2)) {
        const durCol = getDurColor(s);
        octx.beginPath();
        octx.arc(px, py2, 7.5, 0, Math.PI * 2);
        octx.fillStyle = hexToRgba(durCol, 0.2);
        octx.fill();

        octx.beginPath();
        octx.arc(px, py2, 4.2, 0, Math.PI * 2);
        octx.fillStyle = cSurface;
        octx.fill();
        octx.strokeStyle = durCol;
        octx.lineWidth = 2.2;
        octx.stroke();
      }

      if (!Number.isNaN(py1)) {
        octx.beginPath();
        octx.arc(px, py1, 7.5, 0, Math.PI * 2);
        octx.fillStyle = hexToRgba(s.color, 0.22);
        octx.fill();

        octx.beginPath();
        octx.arc(px, py1, 4.2, 0, Math.PI * 2);
        octx.fillStyle = s.color;
        octx.fill();
        octx.strokeStyle = cSurface;
        octx.lineWidth = 2;
        octx.stroke();
      }
      octx.restore();

      const timeStr = formatFullTipTime(s.xs[idx]);
      const bucketRc = decoded.bucketed ? Math.max(1, Math.round(s.rcs[idx] || 1)) : 1;
      const bucketCallsRow = bucketRc > 1
        ? `<div class="tip-row"><span class="tip-name">${esc(tr.tipCalls)}</span><span class="tip-val">${esc(String(bucketRc))}</span></div>`
        : "";
      let detailRows = "";
      if (isDualLatency) {
        const tfMs = s.ys[idx];
        const durMs = s.ys2 ? s.ys2[idx] : NaN;
        const durCol = getDurColor(s);
        const tfStr = !Number.isNaN(tfMs) && tfMs > 0 ? fmtSec(tfMs, state.lang) : "—";
        const durStr = !Number.isNaN(durMs) && durMs > 0 ? fmtSec(durMs, state.lang) : "—";
        const decMs = !Number.isNaN(tfMs) && !Number.isNaN(durMs) && durMs > tfMs ? durMs - tfMs : 0;
        detailRows =
          `<div class="tip-row"><span class="tip-name"><span class="swatch" style="background:${s.color}"></span>${esc(s.key)}</span></div>` +
          `<div class="tip-row"><span class="tip-name">${esc(tr.tipTtft)}</span><span class="tip-val">${esc(tfStr)}</span></div>` +
          `<div class="tip-row"><span class="tip-name"><span class="swatch" style="background:${durCol};opacity:0.8"></span>${esc(tr.tipDuration)}</span><span class="tip-val">${esc(durStr)}</span></div>` +
          (decMs > 0 ? `<div class="tip-row"><span class="tip-name">${esc(tr.tipDecode)}</span><span class="tip-val">${esc(fmtSec(decMs, state.lang))}</span></div>` : "") +
          bucketCallsRow +
          `<div class="tip-row"><span class="tip-name">${esc(tr.tipTokens)}</span><span class="tip-val">${esc(compact(s.toks[idx]))}</span></div>`;
      } else if (isInstant) {
        const mainVal = metric === "speed"
          ? fmtSpeed(s.ys[idx], state.lang)
          : metric === "cache_hit"
            ? `${s.ys[idx].toFixed(2)}%`
            : fmtSec(s.ys[idx], state.lang);
        detailRows =
          `<div class="tip-row"><span class="tip-name"><span class="swatch" style="background:${s.color}"></span>${esc(s.key)}</span><span class="tip-val">${esc(mainVal)}</span></div>` +
          bucketCallsRow +
          `<div class="tip-row"><span class="tip-name">${esc(tr.tipTokens)}</span><span class="tip-val">${esc(compact(s.toks[idx]))}</span></div>`;
      } else if (metric === "requests") {
        detailRows =
          `<div class="tip-row"><span class="tip-name"><span class="swatch" style="background:${s.color}"></span>${esc(s.key)}</span><span class="tip-val">${esc(tr.tipCallIndex(Math.round(s.ys[idx])))}</span></div>` +
          bucketCallsRow +
          `<div class="tip-row"><span class="tip-name">${esc(tr.tipTokens)}</span><span class="tip-val">${esc(compact(s.toks[idx]))}</span></div>`;
      } else if (isCumulative) {
        const cumText = formatMetricVal(metric, s.ys[idx], state.lang);
        const incText = `+${formatMetricVal(metric, s.incs[idx], state.lang)}`;
        detailRows =
          `<div class="tip-row"><span class="tip-name"><span class="swatch" style="background:${s.color}"></span>${esc(s.key)}</span><span class="tip-val">${esc(cumText)}</span></div>` +
          `<div class="tip-row"><span class="tip-name">${esc(bucketRc > 1 ? tr.tipCalls : tr.tipThisCall)}</span><span class="tip-val">${esc(bucketRc > 1 ? `${bucketRc} · ${incText}` : incText)}</span></div>`;
      } else {
        const singleText = formatMetricVal(metric, s.ys[idx], state.lang);
        detailRows =
          `<div class="tip-row"><span class="tip-name"><span class="swatch" style="background:${s.color}"></span>${esc(s.key)}</span><span class="tip-val">${esc(singleText)}</span></div>` +
          bucketCallsRow;
      }

      showTooltip(`<div class="tip-title"><span>${esc(timeStr)}</span></div>${detailRows}`, clientX, clientY);
    };

    let hoverPendingX = 0;
    let hoverPendingY = 0;
    overlayCanvas.onmousemove = (ev) => {
      hoverPendingX = ev.clientX;
      hoverPendingY = ev.clientY;
      if (hoverRafId) return;
      hoverRafId = requestAnimationFrame(() => {
        hoverRafId = 0;
        drawHover(hoverPendingX, hoverPendingY);
      });
    };
    overlayCanvas.onmouseleave = () => {
      if (hoverRafId) {
        cancelAnimationFrame(hoverRafId);
        hoverRafId = 0;
      }
      octx.clearRect(0, 0, W, H);
      hideTooltip();
    };
  }

  function getEffortClass(effort) {
    if (state.settings.semantic_colors === false) return "";
    const e = String(effort || "").trim().toLowerCase();
    if (!e) return "";
    if (e === "xhigh" || e === "extra-high") return " effort-xhigh";
    if (e === "high") return " effort-high";
    if (e === "medium") return " effort-medium";
    if (e === "low") return " effort-low";
    if (e === "minimal" || e === "extra-low") return " effort-minimal";
    return "";
  }

  function renderRequestModelCell(r, modeOverride = null) {
    const mode = modeOverride || state.settings.model_display || "element";
    const modelName = r.model || "unknown";
    const el = parseModelElement(modelName);
    const color = hashColor(modelName);
    const effortBadge = r.effort ? `<span class="effort-pill${getEffortClass(r.effort)}">${esc(r.effort)}</span>` : "";
    if (mode === "element" && el) {
      const variantBadge = el.variantTag ? `<span class="trial-pill">${esc(el.variantTag)}</span>` : "";
      const tip = `${modelName} · ${formatElementMeta(el)}`;
      return `<span class="model-cell model-cell-tile" title="${esc(tip)}">${renderElementTile(el, { size: "tile", title: tip })}${variantBadge}${effortBadge}</span>`;
    }
    if (mode === "element_name" && el) {
      const tip = formatElementMeta(el);
      return `<span class="model-cell model-cell-both" title="${esc(modelName)}">${renderElementTile(el, { size: "sm", title: tip })}<span>${esc(modelName)}</span>${effortBadge}</span>`;
    }
    return `<span class="model-cell"><span class="model-dot" style="background:${color}"></span><span>${esc(modelName)}</span>${effortBadge}</span>`;
  }

  function renderRequestsSection(data) {
    const tr = t();
    const tot = data.totals || {};
    const pg = computeRequestsPagination(data);
    const shown = pg.shown;
    const summaryTot = pg.summaryTot;
    const pendingFilter = (state.loading || Boolean(searchTimer)) && pg.pendingFilter;
    const pendingPage = state.loading && pg.needsPageFetch;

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

    const useColors = state.settings.semantic_colors !== false;
    const rowsHtml = shown.length
      ? shown
          .map((r, idx) => {
            const rowKey = `${r.conversation}:${r.step ?? (pg.sliceStart + idx)}:${r.time}`;
            const isExpanded = state.expandedKey === rowKey;
            const inputAll = (r.input || 0) + (r.cache_read || 0) + (r.cache_write || 0);
            const den = inputAll;
            const hit = den ? (r.cache_read || 0) / den : 0;
            const hitClass = !den ? "muted-cell" : !useColors ? "" : hit >= 0.9 ? "lat-fast" : hit >= 0.5 ? "lat-med" : "lat-slow";
            const ttftMs = r.ttft_ms || 0;
            const ttftClass = !ttftMs ? "muted-cell" : !useColors ? "" : ttftMs < 6000 ? "lat-fast" : ttftMs < 15000 ? "lat-med" : "lat-slow";
            const durMs = r.duration_ms || 0;
            const latClass = !durMs ? "muted-cell" : !useColors ? "" : durMs < 10000 ? "lat-fast" : durMs < 25000 ? "lat-med" : "lat-slow";
            const agentIcon = r.kind === "cli" ? ICONS.cliMark : ICONS.agyMark;
            const costCell = r.cost != null ? `<td class="num cost-cell">${esc(money(r.cost))}</td>` : `<td class="num muted-cell">—</td>`;

            const speedKind = r.speed_kind || (r.speed_e2e ? "tool_e2e" : "");
            const thinkTok = r.thinking_tokens || 0;
            const ansTok = r.answer_tokens || 0;
            let detailHtml = "";
            if (isExpanded) {
              const decodeMs = durMs > 0 && r.ttft_ms > 0 ? Math.max(0, durMs - r.ttft_ms) : 0;
              const decodeStr = decodeMs ? fmtSec(decodeMs, state.lang) : "—";
              let decodeDisplay = decodeStr;
              if (speedKind === "tool_e2e") decodeDisplay = tr.e2eDecodeDetail;
              else if (speedKind === "short_e2e") decodeDisplay = tr.shortDecodeDetail(decodeStr);
              else if (speedKind === "no_ttft_e2e") decodeDisplay = tr.noTtftDecodeDetail;
              else if (speedKind === "error_e2e") decodeDisplay = tr.errorDecodeDetail(decodeStr);
              else if (speedKind === "decode_answer" && ansTok > 0) decodeDisplay = tr.answerDecodeDetail(decodeStr, ansTok);
              const outputSplitDisplay = thinkTok > 0 || ansTok > 0
                ? tr.detail.outputSplitVal(thinkTok, ansTok)
                : "—";
              const devLabel = r.device_name || data.local_device_name || "";
              detailHtml = `
                <tr class="detail-row">
                  <td colspan="10">
                    <div class="detail-grid">
                      <div><div class="detail-item-label">${esc(tr.detail.fullTime)}</div><div class="detail-item-val">${esc(r.time)}</div></div>
                      ${devLabel ? `<div><div class="detail-item-label">${esc(tr.detail.device)}</div><div class="detail-item-val">${esc(devLabel)}</div></div>` : ""}
                      <div><div class="detail-item-label">${esc(tr.detail.conversation)}</div><div class="detail-item-val">${esc(r.conversation)}</div></div>
                      <div><div class="detail-item-label">${esc(tr.detail.step)}</div><div class="detail-item-val">${esc(r.step != null ? `#${r.step}` : "—")}</div></div>
                      <div><div class="detail-item-label">${esc(tr.detail.servedModel)}</div><div class="detail-item-val">${esc(r.model || "—")}</div></div>
                      <div><div class="detail-item-label">${esc(tr.detail.rawModel)}</div><div class="detail-item-val">${esc(r.raw_model || "—")}</div></div>
                      <div><div class="detail-item-label">${esc(tr.detail.effort)}</div><div class="detail-item-val">${r.effort ? `<span class="effort-pill${getEffortClass(r.effort)}">${esc(r.effort)}</span>` : "—"}</div></div>
                      <div><div class="detail-item-label">${esc(tr.detail.uncachedIn)}</div><div class="detail-item-val">${esc(String(r.input || 0))}</div></div>
                      <div><div class="detail-item-label">${esc(tr.detail.cacheRead)}</div><div class="detail-item-val">${esc(String(r.cache_read || 0))}</div></div>
                      <div><div class="detail-item-label">${esc(tr.detail.cacheWrite)}</div><div class="detail-item-val">${esc(String(r.cache_write || 0))}</div></div>
                      <div><div class="detail-item-label">${esc(tr.detail.outputSplit)}</div><div class="detail-item-val">${esc(outputSplitDisplay)}</div></div>
                      <div><div class="detail-item-label">${esc(tr.detail.decodeTime)}</div><div class="detail-item-val">${esc(decodeDisplay)}</div></div>
                    </div>
                  </td>
                </tr>`;
            }

            let speedCell;
            if (r.speed_e2e && r.speed > 0) {
              const e2eTip = speedKind === "error_e2e"
                ? tr.errorSpeedTip
                : speedKind === "short_e2e"
                  ? tr.shortSpeedTip
                  : speedKind === "no_ttft_e2e"
                    ? tr.noTtftSpeedTip
                    : tr.e2eSpeedTip;
              speedCell = `<td class="num muted-cell" title="${esc(e2eTip)}">${esc(fmtSpeed(r.speed, state.lang))}</td>`;
            } else if (speedKind === "decode_answer" && r.speed > 0 && ansTok > 0) {
              speedCell = `<td class="num" title="${esc(tr.answerSpeedTip(ansTok, thinkTok))}">${esc(fmtSpeed(r.speed, state.lang))}</td>`;
            } else {
              speedCell = `<td class="num">${esc(fmtSpeed(r.speed, state.lang))}</td>`;
            }

            const showPeerTag = (data.devices || []).length > 1 && r.device_id && data.local_device_id && r.device_id !== data.local_device_id;
            const peerTagHtml = showPeerTag ? `<span class="peer-dev-tag" title="${esc(r.device_name || r.device_id)}">${esc(r.device_name || r.device_id)}</span>` : "";
            return `
              <tr class="req-row${isExpanded ? " expanded" : ""}" data-row="${esc(rowKey)}">
                <td class="left num">${esc(formatReqTime(r.time))}</td>
                <td class="left"><span class="agent-cell">${agentIcon}<span>${esc(r.agent || "Antigravity")}</span>${peerTagHtml}</span></td>
                <td class="left">${renderRequestModelCell(r)}</td>
                <td class="num">${esc(compact(inputAll))}</td>
                <td class="num">${esc(compact(r.output || 0))}</td>
                <td class="num ${hitClass}">${esc(pct(hit))}</td>
                ${costCell}
                <td class="num ${ttftClass}">${esc(fmtSec(ttftMs, state.lang))}</td>
                <td class="num ${latClass}">${esc(fmtSec(durMs, state.lang))}</td>
                ${speedCell}
              </tr>${detailHtml}`;
          })
          .join("")
      : `<tr><td class="empty-row" colspan="10">${esc(pendingPage ? tr.loadingPage(pg.page) : pendingFilter ? tr.filtering : state.error ? tr.loadFailed : tr.noData)}</td></tr>`;

    let paginationBar = "";
    if (pg.totalItems > 0) {
      const fromNum = pg.sliceStart + 1;
      const toNum = pg.sliceEnd;
      const pageItems = buildPageItems(pg.page, pg.totalPages);
      const pageButtonsHtml = pageItems
        .map((it) =>
          it === "…"
            ? `<span class="page-ellipsis" aria-hidden="true">…</span>`
            : `<button class="page-btn${it === pg.page ? " active" : ""}" data-page="${it}" ${it === pg.page ? 'aria-current="page"' : ""}>${it}</button>`
        )
        .join("");
      const jumpHtml = pg.totalPages > 7
        ? `<div class="page-jump">
             <input class="page-jump-input" id="page-jump-input" type="number" min="1" max="${pg.totalPages}" placeholder="${pg.page}" aria-label="${esc(tr.pageJumpHint)}" title="${esc(tr.pageJumpHint)}" />
             <span class="page-jump-total">/ ${pg.totalPages}</span>
           </div>`
        : "";
      const kbdHtml = pg.totalPages > 1
        ? `<span class="kbd-hint" aria-hidden="true"><kbd>←</kbd><kbd>→</kbd><span>${esc(tr.pageKbdHint)}</span></span>`
        : "";
      paginationBar = `
        <div class="pagination-bar">
          <div class="pagination-left">
            <span class="pagination-info num">${esc(tr.pageRange(fromNum, toNum, pg.totalItems))}</span>
            <label class="page-size-field" title="${esc(tr.settings.rowsPerPageDesc)}">
              ${tr.pageSizePrefix ? `<span>${esc(tr.pageSizePrefix)}</span>` : ""}
              <input class="page-size-input" id="req-page-size" type="number" min="1" max="500" step="1" value="${pg.pageSize}" aria-label="${esc(tr.settings.rowsPerPageLabel)}" />
              <span>${esc(tr.pageSizeSuffix)}</span>
            </label>
          </div>
          <div class="pagination-controls">
            ${kbdHtml}
            <button class="page-btn page-nav" data-page="${pg.page - 1}" ${pg.page <= 1 ? "disabled" : ""} aria-label="${esc(tr.pagePrev)}">‹ <span>${esc(tr.pagePrev)}</span></button>
            <div class="page-numbers">${pageButtonsHtml}</div>
            <button class="page-btn page-nav" data-page="${pg.page + 1}" ${pg.page >= pg.totalPages ? "disabled" : ""} aria-label="${esc(tr.pageNext)}"><span>${esc(tr.pageNext)}</span> ›</button>
            ${jumpHtml}
          </div>
        </div>`;
    }

    const models = data.models || [];
    const usePillTiles = state.settings.model_display !== "text";
    const modelBarHtml = models.length > 1
      ? `<div class="model-filter-bar">
           <button class="model-pill-btn${!state.selectedSeries ? " active" : ""}" data-req-model="">${esc(tr.allModels)} (${esc(String(tot.requests || 0))})</button>
           ${models.map((m) => {
             const el = usePillTiles ? parseModelElement(m.model) : null;
             const prefix = el
               ? renderElementTile(el, { size: "xs", title: formatElementMeta(el) })
               : `<span class="model-dot" style="background:${hashColor(m.model)}"></span>`;
             return `<button class="model-pill-btn${el ? " has-tile" : ""}${state.selectedSeries === m.model ? " active" : ""}" data-req-model="${esc(m.model)}">${prefix}<span>${esc(m.model)} (${m.requests})</span></button>`;
           }).join("")}
         </div>`
      : "";

    return `
      <section class="requests-section">
        <div class="requests-meta-bar">
          <div class="requests-summary-text">
            <span>${esc(tr.summaryLine(summaryTot.requests || 0, compact(summaryTot.input || 0), compact(summaryTot.output || 0), compact(summaryTot.cache_write || 0), compact(summaryTot.cache_read || 0)))}</span>
            ${chips.join("")}
          </div>
          <div class="search-wrap">
            ${ICONS.search}
            <input class="search-input" id="usage-search" type="search" value="${esc(state.search)}" placeholder="${esc(tr.searchPlaceholder)}" />
          </div>
        </div>
        ${modelBarHtml}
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
          ${paginationBar}
        </div>
      </section>`;
  }

  function formatReconSpan(startIso, endIso) {
    const d1 = new Date(startIso);
    const d2 = new Date(endIso);
    if (Number.isNaN(d1.getTime()) || Number.isNaN(d2.getTime())) {
      return `${String(startIso || "").slice(5, 16)} ~ ${String(endIso || "").slice(5, 16)}`;
    }
    const fmtD = (d) => `${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    const fmtT = (d) => `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
    const sameDay = d1.getFullYear() === d2.getFullYear() && d1.getMonth() === d2.getMonth() && d1.getDate() === d2.getDate();
    if (sameDay) {
      return `${fmtD(d1)} ${fmtT(d1)}–${fmtT(d2)}`;
    }
    return `${fmtD(d1)} ${fmtT(d1)} ~ ${fmtD(d2)} ${fmtT(d2)}`;
  }

  function getEffectiveReconcile(data) {
    const raw = data && data.reconciliation;
    if (raw && !raw.omitted) return raw;
    if (lastValidReconcile) return lastValidReconcile;
    return raw || { snapshots_total: 0, local_snapshots: 0, peer_snapshots: 0, unaccounted_total: 0, series: [] };
  }

  function getActiveReconcileSeries(data) {
    const recon = getEffectiveReconcile(data);
    const series = (recon && recon.series) || [];
    if (!series.length) return null;
    if (state.reconcileSeriesKey) {
      const found = series.find((s) => s.key === state.reconcileSeriesKey);
      if (found) return found;
    }
    state.reconcileSeriesKey = series[0].key;
    return series[0];
  }

  function buildReconcileFullQuotaData(active) {
    const empty = {
      effCpp: null,
      calMode: "empty",
      fullQuotaLineRaw: [],
      fullQuotaSegPtsRaw: [],
      maxFullCoreAll: 0,
      maxFullAxisAll: 0,
      useStackedFullPanel: false,
      finalFullQuota: null,
    };
    if (!active) return empty;
    const episodesAll = Array.isArray(active.episodes) && active.episodes.length ? active.episodes : (active.intervals || []);
    const epDrops = episodesAll.filter((iv) => iv.kind === "drop");
    const cal = active.calibration_summary || {};
    const calMode = cal.mode || (active.avg_cost_per_pct != null ? "provisional" : "empty");
    const effCppRaw = calMode === "calibrated"
      ? (cal.calibrated_avg_cost_per_pct ?? cal.provisional_avg_cost_per_pct ?? active.avg_cost_per_pct)
      : (cal.provisional_avg_cost_per_pct ?? active.avg_cost_per_pct);
    const effCpp = effCppRaw != null && Number(effCppRaw) > 0 ? Number(effCppRaw) : null;

    const pricedEpsAsc = epDrops
      .filter((ep) => ep.requests > 0 && Number(ep.drop_pct || 0) >= 0.05 && ep.cost_per_pct != null && Number(ep.cost_per_pct) > 0 && Number(ep.cost || 0) > 0)
      .sort((a, b) => Number(a.end_ts) - Number(b.end_ts));
    const isCalEp = (ep) => ep.calibration === "calibrated" || ep.calibration === "confirmed";
    const calLineEps = calMode === "calibrated" ? pricedEpsAsc.filter(isCalEp) : [];
    const lineEps = calLineEps.length > 0 ? calLineEps : pricedEpsAsc;

    const fullQuotaLineRaw = [];
    let runCost = 0;
    let runDrop = 0;
    for (let i = 0; i < lineEps.length; i++) {
      const ep = lineEps[i];
      const sMs = Math.round(Number(ep.start_ts) * 1000);
      const eMs = Math.round(Number(ep.end_ts) * 1000);
      const segFull = Number(ep.cost_per_pct) * 100;
      runCost += Number(ep.cost);
      runDrop += Number(ep.drop_pct);
      const cumFull = runDrop > 0 ? (runCost / runDrop) * 100 : segFull;
      if (i === 0 && eMs > sMs) {
        fullQuotaLineRaw.push({ ts: sMs, fullQuota: cumFull });
      }
      fullQuotaLineRaw.push({ ts: eMs, fullQuota: cumFull });
    }

    const fullQuotaSegPtsRaw = [];
    for (const ep of pricedEpsAsc) {
      if (Number(ep.drop_pct || 0) < 0.25) continue;
      const sMs = Math.round(Number(ep.start_ts) * 1000);
      const eMs = Math.round(Number(ep.end_ts) * 1000);
      fullQuotaSegPtsRaw.push({
        ts: Math.round((sMs + eMs) / 2),
        endTs: eMs,
        fullQuota: Number(ep.cost_per_pct) * 100,
        isCal: isCalEp(ep),
        isSmall: Boolean(ep.small_drop),
        ep,
      });
    }

    const pts = active.points || [];
    const costCurveRaw = Array.isArray(active.cost_curve) ? active.cost_curve : [];
    const minTs = pts.length ? Number(pts[0][0]) : 0;
    const maxCurveTs = costCurveRaw.length ? Number(costCurveRaw[costCurveRaw.length - 1][0]) : 0;
    const maxTs = Math.max(pts.length ? Number(pts[pts.length - 1][0]) : 0, maxCurveTs);
    if (fullQuotaLineRaw.length === 1) {
      const only = fullQuotaLineRaw[0];
      if (minTs > 0 && only.ts > minTs + 1000) {
        fullQuotaLineRaw.unshift({ ts: minTs, fullQuota: only.fullQuota });
      }
      if (maxTs > only.ts + 1000) {
        fullQuotaLineRaw.push({ ts: maxTs, fullQuota: only.fullQuota });
      }
    } else if (fullQuotaLineRaw.length > 1) {
      const lastFq = fullQuotaLineRaw[fullQuotaLineRaw.length - 1];
      if (maxTs > lastFq.ts + 1000) {
        fullQuotaLineRaw.push({ ts: maxTs, fullQuota: lastFq.fullQuota });
      }
    }

    let maxFullCoreAll = 0;
    for (const fp of fullQuotaLineRaw) {
      if (fp.fullQuota > maxFullCoreAll) maxFullCoreAll = fp.fullQuota;
    }
    for (const sp of fullQuotaSegPtsRaw) {
      if (!sp.isSmall && sp.fullQuota > maxFullCoreAll) maxFullCoreAll = sp.fullQuota;
    }
    let maxFullAxisAll = maxFullCoreAll;
    for (const sp of fullQuotaSegPtsRaw) {
      if (sp.isSmall && sp.fullQuota > maxFullAxisAll && sp.fullQuota <= maxFullCoreAll * 1.8) {
        maxFullAxisAll = sp.fullQuota;
      }
    }
    const useStackedFullPanel = fullQuotaLineRaw.length > 0 && maxFullAxisAll > 0;
    const finalFullQuota = fullQuotaLineRaw.length
      ? fullQuotaLineRaw[fullQuotaLineRaw.length - 1].fullQuota
      : (effCpp ? effCpp * 100 : null);
    return {
      effCpp,
      calMode,
      fullQuotaLineRaw,
      fullQuotaSegPtsRaw,
      maxFullCoreAll,
      maxFullAxisAll,
      useStackedFullPanel,
      finalFullQuota,
    };
  }

  function formatReconPctPair(iv) {
    const useExact = Math.abs(Number(iv.drop_pct || 0)) < 2.0 || iv.from_pct === iv.to_pct;
    const f = useExact && iv.from_pct_exact != null ? iv.from_pct_exact : iv.from_pct;
    const tVal = useExact && iv.to_pct_exact != null ? iv.to_pct_exact : iv.to_pct;
    const fmt = (v) => (useExact ? Number(v).toFixed(2).replace(/\.00$/, "") : Number(v).toFixed(1));
    return `${fmt(f)}% → ${fmt(tVal)}%`;
  }

  function renderReconcileSection(data) {
    const tr = t();
    const rc = tr.reconcile;
    const rawRecon = data.reconciliation;
    const recon = getEffectiveReconcile(data);
    const waitingFirstRecon = Boolean(rawRecon && rawRecon.omitted && !lastValidReconcile && state.loading);
    const seriesList = recon.series || [];
    const active = getActiveReconcileSeries(data);
    const devices = data.devices || [];
    const syncInfo = describeDriveSyncStatus();
    const syncPillCls = syncInfo.kind === "ok" ? " ok" : syncInfo.kind === "warn" ? " warn" : "";
    const ds = state.driveSync || data.drive_sync || {};
    const showSyncAlert = !state.driveSyncLoading && (ds.status === "auth_required" || ds.status === "permission_required" || ds.status === "rate_limited" || ds.status === "cli_missing" || ds.status === "error");

    const totalDeviceRecords = devices.reduce((acc, d) => acc + (Number(d.records) || 0), 0);
    let devicesControlHtml = "";
    if (devices.length === 1) {
      const d = devices[0];
      const isLocal = Boolean(d.is_local);
      const recTxt = rc.recordsShort(d.records || 0);
      devicesControlHtml = `
        <span class="recon-dev-chip${isLocal ? " is-local" : ""}" title="${esc(`${d.device_name || d.device_id} (${d.device_id})${d.platform ? ` · ${d.platform}` : ""}`)}">
          ${ICONS.device}
          <span class="recon-dev-name">${esc(d.device_name || d.device_id)}</span>
          ${isLocal ? `<span class="recon-local-tag">${esc(rc.localTag)}</span>` : ""}
          <span class="recon-dev-cnt num">${esc(recTxt)}</span>
        </span>`;
    } else if (devices.length > 1) {
      const itemsHtml = devices
        .map((d) => {
          const isLocal = Boolean(d.is_local);
          const targetDev = isLocal ? "local" : (d.device_id || "all");
          const recTxt = rc.recordsShort(d.records || 0);
          const titleTxt = `${d.device_name || d.device_id} (${d.device_id})${d.platform ? ` · ${d.platform}` : ""}`;
          return `
            <button class="recon-dev-item${isLocal ? " is-local" : ""}" type="button" role="menuitem" data-recon-jump-dev="${esc(targetDev)}" title="${esc(titleTxt)}">
              <span class="recon-dev-item-left">
                ${ICONS.device}
                <span class="recon-dev-name">${esc(d.device_name || d.device_id)}</span>
                ${isLocal ? `<span class="recon-local-tag">${esc(rc.localTag)}</span>` : ""}
              </span>
              <span class="recon-dev-item-right">
                <span class="recon-dev-cnt num">${esc(recTxt)}</span>
                <span class="recon-dev-jump" aria-hidden="true">${esc(rc.viewDeviceRequests)} ›</span>
              </span>
            </button>`;
        })
        .join("");
      devicesControlHtml = `
        <details class="recon-dev-dropdown">
          <summary class="recon-dev-trigger">
            ${ICONS.device}
            <span class="recon-dev-name">${esc(rc.devicesSummary(devices.length))}</span>
            <span class="recon-dev-cnt num">${esc(rc.recordsShort(totalDeviceRecords))}</span>
            <svg class="recon-dev-caret" viewBox="0 0 12 12" fill="none" aria-hidden="true"><path d="M3 4.5l3 3 3-3" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
          </summary>
          <div class="recon-dev-menu" role="menu">
            <div class="recon-dev-menu-note">${esc(rc.devicesMenuNote)}</div>
            ${itemsHtml}
          </div>
        </details>`;
    }

    const canSyncNow = Boolean(state.settings.drive_sync_enabled && ds.cli_available);
    const syncBtnHtml = adapter.syncDrive
      ? `<button class="primary-btn recon-action-btn${state.driveSyncLoading ? " spinning" : ""}" type="button" data-action="sync-drive" ${state.driveSyncLoading || !canSyncNow ? "disabled" : ""}>
           ${ICONS.cloud}<span>${esc(state.driveSyncLoading ? rc.syncing : rc.syncNow)}</span>
         </button>`
      : "";
    const sampleBtnHtml = adapter.fetchQuota && state.settings.show_server_quota
      ? `<button class="more-btn recon-action-btn${state.quotaLoading ? " spinning" : ""}" type="button" data-action="refresh-quota" ${state.quotaLoading ? "disabled" : ""}>
           ${ICONS.refreshSm}<span>${esc(state.quotaLoading ? rc.sampling : rc.sampleQuota)}</span>
         </button>`
      : "";

    const legacyPeers = Array.isArray(ds.legacy_peers) ? ds.legacy_peers.filter(Boolean) : [];
    const legacyNoteHtml = legacyPeers.length > 0
      ? `<div class="traffic-hero-note">${esc(tr.traffic.legacyPeersNote(legacyPeers))}</div>`
      : "";
    const alertHtml = (showSyncAlert
      ? `<div class="recon-sync-callout"${syncInfo.rawMessage ? ` title="${esc(syncInfo.rawMessage)}"` : ""}>${esc(syncInfo.text)}</div>`
      : "") + legacyNoteHtml;

    let seriesSegHtml = "";
    let bodyHtml = "";
    if (waitingFirstRecon) {
      bodyHtml = `
        <div class="skeleton-wrap">
          <div class="skel" style="height:36px"></div>
          <div class="skel" style="height:348px"></div>
        </div>`;
    } else if (!active && state.error) {
      bodyHtml = `
        <div class="card recon-empty-card">
          <div class="recon-empty-title">${esc(tr.loadFailed)}</div>
          <div class="recon-empty-desc">${esc(state.error)}</div>
          <div style="margin-top:8px"><button class="more-btn" type="button" data-action="refresh">${esc(tr.retry)}</button></div>
        </div>`;
    } else if (!active) {
      bodyHtml = `
        <div class="card recon-empty-card">
          <div class="recon-empty-title">${esc(rc.emptyNoSnapTitle)}</div>
          <div class="recon-empty-desc">${esc(rc.emptyNoSnapDesc)}</div>
        </div>`;
    } else {
      const groupMap = new Map();
      for (const s of seriesList) {
        const gk = s.group_key || s.group_name;
        if (!groupMap.has(gk)) {
          groupMap.set(gk, { key: gk, name: s.group_name || gk, series: [] });
        }
        groupMap.get(gk).series.push(s);
      }
      const activeGroupKey = active.group_key || active.group_name;
      const activeGroup = groupMap.get(activeGroupKey);
      const groupBtnsHtml = [...groupMap.values()]
        .map((g) => {
          const isAct = g.key === activeGroupKey;
          const target = g.series.find((s) => s.window === active.window) || g.series[0];
          const gUnacc = g.series.some((s) => (s.calibration_summary?.unaccounted_count ?? s.unaccounted_count ?? 0) > 0);
          const unaccDot = gUnacc ? `<span class="recon-unacc-dot" title="${esc(rc.unaccountedTip)}"></span>` : "";
          return `<button class="seg-btn${isAct ? " active" : ""}" type="button" data-recon-series="${esc(target.key)}">${esc(g.name)}${unaccDot}</button>`;
        })
        .join("");
      const windowList = activeGroup ? activeGroup.series : [active];
      const windowBtnsHtml = windowList
        .map((s) => {
          const isAct = s.key === active.key;
          const sUnacc = s.calibration_summary?.unaccounted_count ?? s.unaccounted_count ?? 0;
          const unaccDot = sUnacc > 0 ? `<span class="recon-unacc-dot" title="${esc(rc.unaccountedTip)}"></span>` : "";
          return `<button class="seg-btn${isAct ? " active" : ""}" type="button" data-recon-series="${esc(s.key)}">${esc(rc.winLabel(s.window))}${unaccDot}</button>`;
        })
        .join("");
      seriesSegHtml = `
        <div class="recon-series-controls">
          <div class="seg recon-series-seg" role="tablist">${groupBtnsHtml}</div>
          <div class="seg recon-series-seg" role="tablist">${windowBtnsHtml}</div>
        </div>`;

      const cal = active.calibration_summary || {};
      const settleSec = Number(active.settle_sec || cal.settle_sec || state.settings.reconcile_settle_sec || 600);
      const settleMin = Math.max(1, Math.round(settleSec / 60));
      const calMode = cal.mode || (active.avg_cost_per_pct != null ? "provisional" : "empty");
      const epTotalDrop = cal.total_drop_pct ?? active.total_drop_pct ?? 0;
      const epMatchedDrop = cal.matched_drop_pct ?? active.matched_drop_pct ?? 0;
      const epUnaccDrop = cal.unaccounted_drop_pct ?? active.unaccounted_drop_pct ?? 0;
      const epTotalCost = cal.total_cost ?? active.reconciled_cost ?? 0;
      const epTotalReqs = cal.total_requests ?? active.reconciled_requests ?? 0;
      const epTotalTok = cal.total_tokens ?? active.reconciled_tokens ?? 0;
      const effCpp = calMode === "calibrated"
        ? (cal.calibrated_avg_cost_per_pct ?? cal.provisional_avg_cost_per_pct ?? active.avg_cost_per_pct)
        : (cal.provisional_avg_cost_per_pct ?? active.avg_cost_per_pct);

      const renderCalStatusPill = (ep) => {
        const grade = ep.calibration || (ep.status === "unaccounted" ? "unaccounted" : "matched");
        if (grade === "confirmed") {
          return `<span class="recon-status-pill confirmed" title="${esc(rc.statusTipConfirmed)}">${esc(rc.statusConfirmed)}</span>`;
        }
        if (grade === "calibrated") {
          return `<span class="recon-status-pill ok" title="${esc(rc.statusTipCalibrated)}">${esc(rc.statusCalibrated)}</span>`;
        }
        if (grade === "partial") {
          return `<span class="recon-status-pill partial" title="${esc(rc.statusTipPartial)}">${esc(rc.statusPartial)}</span>`;
        }
        if (grade === "active") {
          return `<span class="recon-status-pill active" title="${esc(rc.statusTipActive(settleMin))}">${esc(rc.statusActive)}</span>`;
        }
        if (grade === "unaccounted") {
          return `<span class="recon-status-pill unacc" title="${esc(rc.unaccountedTip)}">${esc(rc.statusUnaccounted)}</span>`;
        }
        return `<span class="recon-status-pill ok">${esc(rc.statusMatched)}</span>`;
      };

      const episodes = Array.isArray(active.episodes) && active.episodes.length ? active.episodes : (active.intervals || []);
      let tableHtml = "";
      if (!episodes.length) {
        tableHtml = `
          <div class="recon-empty-inline">
            <div class="recon-empty-title">${esc(rc.emptyBaselineTitle)}</div>
            <div class="recon-empty-desc">${esc(rc.emptyBaselineDesc)}</div>
          </div>`;
      } else {
        const rowsHtml = episodes
          .map((iv) => {
            const ivKey = `${active.key}:ep:${iv.kind}:${iv.start_ts}:${iv.end_ts}`;
            const timeTxt = formatReconSpan(iv.start_iso, iv.end_iso);
            if (iv.kind === "reset") {
              return `
                <tr class="recon-row-reset">
                  <td class="left num">${esc(timeTxt)}</td>
                  <td class="left num"><span class="recon-delta-reset">${iv.from_pct}% → ${iv.to_pct}%</span></td>
                  <td class="left" colspan="5"><span class="muted-cell">${esc(rc.resetDesc(iv.from_pct, iv.to_pct))}</span></td>
                  <td class="right"><span class="recon-status-pill reset">${esc(rc.statusReset)}</span></td>
                </tr>`;
            }
            const isExp = state.expandedIntervalKey === ivKey;
            const isUnacc = iv.status === "unaccounted" || iv.calibration === "unaccounted";
            const isActiveEp = iv.calibration === "active";
            const devsSummary = (iv.devices || []).length
              ? (iv.devices || [])
                  .slice(0, 2)
                  .map((d) => `<span class="recon-mini-dev">${esc(d.device_name)}${iv.devices.length > 1 ? ` ${money(d.cost, true)}` : ""}</span>`)
                  .join("") + ((iv.devices || []).length > 2 ? `<span class="muted-cell">+${iv.devices.length - 2}</span>` : "")
              : `<span class="muted-cell">—</span>`;
            const modelsSummary = (iv.models || []).length
              ? (iv.models || [])
                  .slice(0, 3)
                  .map((m) => {
                    const el = parseModelElement(m.model);
                    return el ? renderElementTile(el, { size: "xs", title: `${m.model} (${m.requests} · ${money(m.cost)})` }) : `<span class="recon-mini-model">${esc(shortModelLabel(m.model))}</span>`;
                  })
                  .join("")
              : `<span class="muted-cell">—</span>`;
            const perPctHtml = iv.cost_per_pct != null
              ? `<span class="recon-per-pct${iv.small_drop ? " is-noisy" : ""}" title="${esc(iv.small_drop ? `${rc.smallDropTip} · ${rc.kpiPerPctTip}` : rc.kpiPerPctTip)}">~${esc(money(iv.cost_per_pct))}</span>`
              : `<span class="muted-cell">—</span>`;
            const statusPill = renderCalStatusPill(iv);
            const subBadge = iv.sub_count > 1 ? `<span class="recon-sub-count" title="${esc(rc.subIntervalsTitle(iv.sub_count))}">×${iv.sub_count}</span>` : "";

            let detailRow = "";
            if (isExp) {
              const epCostTotal = Number(iv.cost || 0);
              const devBreakdown = (iv.devices || []).length
                ? (iv.devices || [])
                    .map((d) => {
                      const share = epCostTotal > 0 ? ` · ${Math.round((Number(d.cost || 0) / epCostTotal) * 100)}%` : "";
                      return `<div class="recon-detail-line"><span>${esc(d.device_name)}${d.is_local ? ` (${esc(rc.localTag)})` : ""}</span><span class="num">${d.requests} req · ${esc(compact(d.tokens))} · ${esc(money(d.cost))}${share}</span></div>`;
                    })
                    .join("")
                : `<div class="muted-cell">${esc(rc.unaccountedTip)}</div>`;
              const modelBreakdown = (iv.models || []).length
                ? (iv.models || [])
                    .map((m) => {
                      const share = epCostTotal > 0 ? ` · ${Math.round((Number(m.cost || 0) / epCostTotal) * 100)}%` : "";
                      return `<div class="recon-detail-line"><span>${esc(m.model)}</span><span class="num">${m.requests} req · ${esc(compact(m.tokens))} · ${esc(money(m.cost))}${share}</span></div>`;
                    })
                    .join("")
                : `<div class="muted-cell">—</div>`;

              const boundaryHtml = iv.left_anchor
                ? `<div class="recon-boundary-strip">
                     <span class="recon-boundary-chip"><strong>${esc(rc.boundaryLeft)}</strong>${esc(rc.boundarySep)}${esc(rc.boundaryDesc(rc.anchorLabel(iv.left_anchor), rc.idleDuration(iv.left_idle_sec)))}</span>
                     <span class="recon-boundary-arrow">→</span>
                     <span class="recon-boundary-chip"><strong>${esc(rc.boundaryRight)}</strong>${esc(rc.boundarySep)}${esc(rc.boundaryDesc(rc.anchorLabel(iv.right_anchor), rc.idleDuration(iv.right_idle_sec)))}</span>
                   </div>`
                : "";
              const peerWarnHtml = (iv.pending_peers || []).length
                ? `<div class="recon-peer-warn">${esc(rc.pendingPeersWarn(iv.pending_peers))}</div>`
                : "";

              const subs = iv.sub_intervals || [];
              const subTableHtml = subs.length > 0
                ? `<div class="recon-sub-wrap">
                     <div class="detail-item-label">${esc(rc.subIntervalsTitle(iv.sub_count || subs.length))}</div>
                     <table class="recon-sub-table">
                       <thead>
                         <tr>
                           <th class="left">${esc(rc.subColTime)}</th>
                           <th class="left">${esc(rc.subColDelta)}</th>
                           <th>${esc(rc.subColUsage)}</th>
                           <th>${esc(rc.subColCost)}</th>
                           <th>${esc(rc.subColPerPct)}</th>
                           <th class="right">${esc(rc.subColSampler)}</th>
                         </tr>
                       </thead>
                       <tbody>
                         ${subs
                           .map((sv) => {
                             const isReb = sv.kind === "rebound" || sv.status === "rebound" || Number(sv.drop_pct || 0) < 0;
                             const rowCls = isReb ? ' class="is-rebound"' : sv.status === "unaccounted" ? ' class="is-unacc"' : "";
                             const deltaText = isReb
                               ? `<strong class="recon-delta-rebound">(+${Math.abs(Number(sv.drop_pct || 0)).toFixed(2).replace(/\.?0+$/, "")}%)</strong><span class="recon-rebound-tag">${esc(rc.reboundTag)}</span>`
                               : `<strong>(-${sv.drop_pct}%)</strong>`;
                             return `
                             <tr${rowCls}>
                               <td class="left num">${esc(formatReconSpan(sv.start_iso, sv.end_iso))}</td>
                               <td class="left num">${esc(formatReconPctPair(sv))} ${deltaText}</td>
                               <td class="num">${sv.requests > 0 ? `${sv.requests} · ${esc(compact(sv.tokens))}` : "0"}</td>
                               <td class="num">${sv.cost > 0 ? esc(money(sv.cost)) : "—"}</td>
                               <td class="num muted-cell">${!isReb && sv.cost_per_pct != null ? `~${esc(money(sv.cost_per_pct))}` : "—"}</td>
                               <td class="right muted-cell">${esc(sv.sampled_by || "—")}</td>
                             </tr>`;
                           })
                           .join("")}
                       </tbody>
                     </table>
                   </div>`
                : "";

              detailRow = `
                <tr class="detail-row">
                  <td colspan="8">
                    ${boundaryHtml}
                    ${peerWarnHtml}
                    <div class="recon-detail-grid">
                      <div>
                        <div class="detail-item-label">${esc(rc.detailDevices)}</div>
                        <div class="recon-detail-list">${devBreakdown}</div>
                      </div>
                      <div>
                        <div class="detail-item-label">${esc(rc.detailModels)}</div>
                        <div class="recon-detail-list">${modelBreakdown}</div>
                      </div>
                    </div>
                    ${subTableHtml}
                    <div class="recon-detail-meta">${esc(rc.detailMeta(iv.sampled_by || "—", compact(iv.output || 0), iv.sub_count || 0))}</div>
                  </td>
                </tr>`;
            }

            return `
              <tr class="recon-row${isUnacc ? " is-unacc" : ""}${isActiveEp ? " is-active-ep" : ""}${isExp ? " expanded" : ""}" data-recon-iv="${esc(ivKey)}">
                <td class="left num">${esc(timeTxt)}${subBadge}</td>
                <td class="left num"><span class="recon-delta-drop">${esc(formatReconPctPair(iv))} <strong>(-${iv.drop_pct}%)</strong></span></td>
                <td class="left"><div class="recon-cell-chips">${devsSummary}</div></td>
                <td class="left"><div class="recon-cell-chips">${modelsSummary}</div></td>
                <td class="num">${iv.requests > 0 ? `${iv.requests} · ${esc(compact(iv.tokens))}` : "0"}</td>
                <td class="num cost-cell">${iv.cost > 0 ? esc(money(iv.cost)) : "—"}</td>
                <td class="num">${perPctHtml}</td>
                <td class="right">${statusPill}</td>
              </tr>${detailRow}`;
          })
          .join("");

        tableHtml = `
          <div class="table-scroll">
            <table class="req-table recon-table">
              <thead>
                <tr>
                  <th class="left">${esc(rc.colWindow)}</th>
                  <th class="left">${esc(rc.colChange)}</th>
                  <th class="left">${esc(rc.colDevices)}</th>
                  <th class="left">${esc(rc.colModels)}</th>
                  <th>${esc(rc.colUsage)}</th>
                  <th>${esc(rc.colCost)}</th>
                  <th title="${esc(rc.kpiPerPctTip)}">${esc(rc.colPerPct)}</th>
                  <th class="right">${esc(rc.colStatus)}</th>
                </tr>
              </thead>
              <tbody>${rowsHtml}</tbody>
            </table>
          </div>`;
      }

      const hasQuietSpans = Array.isArray(active.quiet_spans) && active.quiet_spans.length > 0;
      const hasUnaccEp = (cal.unaccounted_count ?? active.unaccounted_count ?? 0) > 0;
      const fqInfo = buildReconcileFullQuotaData(active);
      const hasEstQuotaCurve = Boolean(fqInfo.effCpp && fqInfo.effCpp > 0 && Array.isArray(active.cost_curve) && active.cost_curve.length >= 2);
      const effFullQuotaStr = fqInfo.finalFullQuota && fqInfo.finalFullQuota > 0
        ? (fqInfo.finalFullQuota >= 1000
          ? `$${Math.round(fqInfo.finalFullQuota).toLocaleString("en-US")}`
          : money(fqInfo.finalFullQuota, true))
        : "";
      const hasFullQuotaCurve = fqInfo.useStackedFullPanel;

      const subTab = state.reconcileSubTab === "table" ? "table" : "chart";
      const chartCardHtml = `
        <div class="card recon-chart-card">
          <div class="recon-card-head">
            <div class="recon-head-left">
              <span class="recon-card-title">${esc(rc.chartTitle)}</span>
              <span class="recon-zoom-pill" id="reconcile-zoom-pill" hidden></span>
            </div>
            <div class="recon-chart-legend">
              <span class="recon-leg-item"><span class="recon-leg-line"></span>${esc(rc.chartLegendQuota)}</span>
              ${hasEstQuotaCurve ? `<span class="recon-leg-item" title="${esc(rc.kpiPerPctTip)}"><span class="recon-leg-line est"></span>${esc(rc.chartLegendEstQuota(money(effCpp, true)))}</span>` : ""}
              ${hasFullQuotaCurve
                ? `<span class="recon-leg-item" title="${esc(rc.kpiPerPctTip)}"><span class="recon-leg-line full-q"></span>${esc(rc.chartLegendFullQuota(active.window, effFullQuotaStr))}</span>`
                : `<span class="recon-leg-item"><span class="recon-leg-line cost"></span>${esc(rc.chartLegendCost)}</span>`}
              ${hasQuietSpans ? `<span class="recon-leg-item"><span class="recon-leg-band quiet"></span>${esc(rc.chartLegendQuiet)}</span>` : ""}
              ${hasUnaccEp ? `<span class="recon-leg-item"><span class="recon-leg-bar unacc"></span>${esc(rc.chartLegendUnacc)}</span>` : ""}
            </div>
          </div>
          <div class="recon-chart-stage${hasFullQuotaCurve ? " is-stacked" : ""}" id="reconcile-chart-stage"></div>
          <div class="recon-brush-stage" id="reconcile-brush-stage" title="${esc(rc.brushHint)}"></div>
        </div>`;
      const tableCardHtml = `
        <div class="card table-card">
          <div class="recon-card-head">
            <span class="recon-card-title">${esc(rc.tableTitle)}</span>
            <span class="recon-card-meta num">${esc(rc.tableMeta(active.snapshot_count || 0, settleMin))}</span>
          </div>
          ${tableHtml}
        </div>`;

      bodyHtml = `
        <div class="recon-subnav-row">
          <div class="recon-subnav" role="tablist" aria-label="${esc(rc.title)}">
            <button class="recon-subtab${subTab === "chart" ? " active" : ""}" type="button" role="tab" aria-selected="${subTab === "chart"}" data-recon-subtab="chart">${esc(rc.subTabChart)}</button>
            <button class="recon-subtab${subTab === "table" ? " active" : ""}" type="button" role="tab" aria-selected="${subTab === "table"}" data-recon-subtab="table">${esc(rc.subTabTable)}<span class="recon-subtab-cnt num">${episodes.length}</span></button>
          </div>
          <div class="recon-summary-line">
            <span class="recon-sum-item">
              <span class="recon-sum-label">${esc(rc.kpiTrackedDrop)}</span>
              <strong class="recon-sum-val num">-${epTotalDrop}%</strong>
              <span class="recon-sum-detail${epUnaccDrop > 0 ? " warn-text" : ""}">${esc(rc.kpiTrackedSub(epMatchedDrop, epUnaccDrop, cal.calibrated_drop_pct || 0, cal.calibrated_count || 0))}</span>
            </span>
            <span class="recon-sum-sep" aria-hidden="true">·</span>
            <span class="recon-sum-item">
              <span class="recon-sum-label">${esc(rc.kpiReconciled)}</span>
              <strong class="recon-sum-val num money">${esc(money(epTotalCost))}</strong>
              <span class="recon-sum-detail">${esc(rc.kpiReconciledSub(epTotalReqs, compact(epTotalTok)))}</span>
            </span>
          </div>
        </div>
        ${subTab === "table" ? tableCardHtml : chartCardHtml}`;
    }

    return `
      <section class="reconcile-page">
        <div class="card recon-top-card">
          <div class="recon-top-main">
            <div class="recon-top-text">
              <div class="recon-title-row">
                <h2 class="settings-title">${esc(rc.title)}</h2>
                <span class="settings-status-pill${syncPillCls}">${esc(syncInfo.badge)}</span>
              </div>
            </div>
            <div class="recon-top-actions">
              ${sampleBtnHtml}
              ${syncBtnHtml}
            </div>
          </div>
          <div class="recon-top-foot">
            ${devicesControlHtml ? `<div class="recon-devices-row">${devicesControlHtml}</div>` : ""}
            ${seriesSegHtml}
          </div>
          ${alertHtml}
        </div>
        ${bodyHtml}
      </section>`;
  }

  function computeQuotaYAxis(pts, extraPcts = []) {
    let minP = Infinity;
    let maxP = -Infinity;
    for (const p of pts) {
      const v = Number(p[1]);
      if (v < minP) minP = v;
      if (v > maxP) maxP = v;
    }
    for (const ev of extraPcts) {
      const v = Number(ev);
      if (!Number.isFinite(v)) continue;
      if (v < minP) minP = v;
      if (v > maxP) maxP = v;
    }
    if (!Number.isFinite(minP) || !Number.isFinite(maxP)) {
      return { yMin: 0, yMax: 100, step: 25 };
    }
    if (maxP - minP < 0.05) {
      const step = 0.5;
      let yMax = Math.min(100, Math.ceil((maxP + 1.0) / step) * step);
      let yMin = Number((yMax - 4 * step).toFixed(4));
      if (yMin < 0) {
        yMin = 0;
        yMax = 4 * step;
      }
      return { yMin, yMax, step };
    }
    const span = maxP - minP;
    const pad = Math.max(0.2, span * 0.10);
    const loRaw = Math.max(0, minP - pad);
    const hiRaw = Math.min(100, maxP + pad);
    const steps = [0.5, 1, 1.5, 2, 2.5, 3, 4, 5, 10, 15, 20, 25];
    for (const step of steps) {
      let yMax = Math.min(100, Math.ceil(hiRaw / step) * step);
      let yMin = Number((yMax - 4 * step).toFixed(4));
      if (yMin < 0) {
        yMin = 0;
        yMax = Math.min(100, Number((4 * step).toFixed(4)));
      }
      if (yMin <= loRaw + 1e-6 && yMax >= hiRaw - 1e-6) {
        return { yMin, yMax, step };
      }
    }
    return { yMin: 0, yMax: 100, step: 25 };
  }

  function renderReconcileChartCanvas() {
    cancelPendingChartWork({ abortDrag: true });
    const stage = mount.querySelector("#reconcile-chart-stage");
    const brushStage = mount.querySelector("#reconcile-brush-stage");
    const zoomPill = mount.querySelector("#reconcile-zoom-pill");
    if (!stage || !state.data) return;
    const active = getActiveReconcileSeries(state.data);
    const pts = (active && active.points) || [];
    if (!active || !pts.length) {
      stage.innerHTML = `<div class="chart-empty">${esc(t().noChartData)}</div>`;
      if (brushStage) {
        brushStage.innerHTML = "";
        brushStage.hidden = true;
      }
      if (zoomPill) zoomPill.hidden = true;
      return;
    }

    const episodesAll = Array.isArray(active.episodes) && active.episodes.length ? active.episodes : (active.intervals || []);
    const epDrops = episodesAll.filter((iv) => iv.kind === "drop");
    const resets = episodesAll.filter((iv) => iv.kind === "reset");
    const costCurveRaw = Array.isArray(active.cost_curve) ? active.cost_curve : [];
    const quietSpans = Array.isArray(active.quiet_spans) ? active.quiet_spans : [];
    const windowStarts = Array.isArray(active.window_starts) ? active.window_starts : [];
    const fqData = buildReconcileFullQuotaData(active);
    const effCpp = fqData.effCpp;
    const fullQuotaLineRaw = fqData.fullQuotaLineRaw;
    const fullQuotaSegPtsRaw = fqData.fullQuotaSegPtsRaw;
    const maxFullCoreAll = fqData.maxFullCoreAll;
    const maxFullAxisAll = fqData.maxFullAxisAll;
    const useStackedFullPanel = fqData.useStackedFullPanel;

    let maxCurveCost = 0;
    for (const cp of costCurveRaw) {
      const cv = Number(cp[1] || 0);
      if (cv > maxCurveCost) maxCurveCost = cv;
    }
    if (maxCurveCost <= 0) {
      for (const iv of epDrops) {
        const cv = Number(iv.cost || 0);
        if (cv > maxCurveCost) maxCurveCost = cv;
      }
    }

    // Build cost-implied estimated remaining quota % values per window: est(t) = clamp(0, 100, q0[w] - cost(t) / effCpp)
    const fallbackQ0 = (segId, firstTsMs) => {
      if (segId >= 0 && segId < windowStarts.length && Number.isFinite(Number(windowStarts[segId]))) {
        return Number(windowStarts[segId]);
      }
      if (segId > 0) return 100.0;
      let closest = Number(pts[0][1]);
      let bestDt = Infinity;
      for (const p of pts) {
        const dt = Math.abs(Number(p[0]) - firstTsMs);
        if (dt < bestDt) {
          bestDt = dt;
          closest = Number(p[1]);
        }
      }
      return closest;
    };
    const estRawSegments = [];
    const estAllPcts = [];
    if (effCpp && costCurveRaw.length >= 2) {
      let curSegId = null;
      let curQ0 = 100.0;
      let curArr = [];
      for (const cp of costCurveRaw) {
        const tsMs = Number(cp[0]);
        const cVal = Number(cp[1] || 0);
        const segId = cp[2] ?? 0;
        if (curSegId !== segId) {
          if (curArr.length) estRawSegments.push(curArr);
          curSegId = segId;
          curQ0 = fallbackQ0(segId, tsMs);
          curArr = [];
        }
        const estPct = Math.max(0, Math.min(100, curQ0 - cVal / effCpp));
        curArr.push({ ts: tsMs, pct: estPct, cost: cVal, segId });
        estAllPcts.push(estPct);
      }
      if (curArr.length) estRawSegments.push(curArr);
    }

    const minTs = Number(pts[0][0]);
    const maxCurveTs = costCurveRaw.length ? Number(costCurveRaw[costCurveRaw.length - 1][0]) : 0;
    const maxTs = Math.max(Number(pts[pts.length - 1][0]), maxCurveTs);

    // Pre-group cost curve segments once for O(log N) evaluation & fallback rendering
    const costRawSegments = [];
    if (costCurveRaw.length >= 2) {
      let curSegId = null;
      let curArr = [];
      for (const cp of costCurveRaw) {
        const tsMs = Number(cp[0]);
        const cVal = Number(cp[1] || 0);
        const segId = cp[2] ?? 0;
        if (curSegId !== null && segId !== curSegId) {
          if (curArr.length) costRawSegments.push(curArr);
          curArr = [];
        }
        curSegId = segId;
        curArr.push({ ts: tsMs, cost: cVal, segId });
      }
      if (curArr.length) costRawSegments.push(curArr);
    }

    const fallbackCostAxisBase = !useStackedFullPanel && maxCurveCost > 0 ? computeNiceYAxis(maxCurveCost, { fixedTicks: 4 }) : null;
    const fullQuotaAxisMini = computeQuotaYAxis(pts, []);

    stage.classList.toggle("is-stacked", useStackedFullPanel);
    const rect = stage.getBoundingClientRect();
    const W = Math.max(220, Math.round(rect.width || 640));
    const H = Math.max(useStackedFullPanel ? 296 : 210, Math.round(rect.height || (useStackedFullPanel ? 304 : 226)));
    const dpr = Math.min(window.devicePixelRatio || 1, 2);

    const padL = 52;
    const padR = fallbackCostAxisBase ? 54 : 16;
    const padT = 14;
    const padB = 26;
    const plotW = W - padL - padR;

    // Stacked dual-panel vertical layout: Upper = Quota % (actual + cost-implied), Lower = Implied Full-Window $
    const topY = padT;
    const panelGap = useStackedFullPanel ? 30 : 0;
    const availH = H - padT - padB - panelGap;
    const topH = useStackedFullPanel ? Math.round(availH * 0.59) : availH;
    const topBaseY = topY + topH;
    const botY = useStackedFullPanel ? topBaseY + panelGap : topY;
    const botH = useStackedFullPanel ? Math.max(54, availH - topH) : topH;
    const botBaseY = useStackedFullPanel ? botY + botH : topBaseY;
    const fullPlotBottom = botBaseY;

    const rawSpan = Math.max(0, maxTs - minTs);
    const fullStartMs = rawSpan < 60_000 ? minTs - 180_000 : minTs - rawSpan * 0.02;
    const fullEndMs = rawSpan < 60_000 ? maxTs + 180_000 : maxTs + rawSpan * 0.02;
    const fullSpanMs = Math.max(1, fullEndMs - fullStartMs);
    const canBrush = rawSpan >= 60_000 && pts.length >= 2;
    const minZoomSpanMs = Math.min(fullSpanMs, Math.max(60_000, fullSpanMs * 0.015));

    const fmtDollarTick = (v) => {
      if (v <= 0) return "$0";
      if (v >= 1000) return `$${(v / 1000).toFixed(v % 1000 === 0 ? 0 : 1).replace(/\.0$/, "")}K`;
      if (v >= 100) return `$${Math.round(v)}`;
      return money(v, true);
    };
    const fmtFullDollar = (v) => (v >= 1000 ? `$${Math.round(v).toLocaleString("en-US")}` : money(v, true));
    const fmtZoomSpan = (sMs, eMs) => {
      const d1 = new Date(sMs);
      const d2 = new Date(eMs);
      const p2 = (n) => String(n).padStart(2, "0");
      const sameDay = d1.getFullYear() === d2.getFullYear() && d1.getMonth() === d2.getMonth() && d1.getDate() === d2.getDate();
      const showSec = Math.abs(eMs - sMs) < 120_000;
      const fmtClock = (d) => showSec
        ? `${p2(d.getHours())}:${p2(d.getMinutes())}:${p2(d.getSeconds())}`
        : `${p2(d.getHours())}:${p2(d.getMinutes())}`;
      const t1 = fmtClock(d1);
      const t2 = fmtClock(d2);
      if (sameDay) return `${t1}–${t2}`;
      return `${p2(d1.getMonth() + 1)}-${p2(d1.getDate())} ${t1}–${p2(d2.getMonth() + 1)}-${p2(d2.getDate())} ${t2}`;
    };
    const drawRoundRect = (c2d, x, y, w, h, r) => {
      const rr = Math.min(r, w / 2, h / 2);
      c2d.beginPath();
      c2d.moveTo(x + rr, y);
      c2d.lineTo(x + w - rr, y);
      c2d.quadraticCurveTo(x + w, y, x + w, y + rr);
      c2d.lineTo(x + w, y + h - rr);
      c2d.quadraticCurveTo(x + w, y + h, x + w - rr, y + h);
      c2d.lineTo(x + rr, y + h);
      c2d.quadraticCurveTo(x, y + h, x, y + h - rr);
      c2d.lineTo(x, y + rr);
      c2d.quadraticCurveTo(x, y, x + rr, y);
      c2d.closePath();
    };

    // Pure time-domain evaluators (iterate segments in reverse so a shared reset boundary prefers the NEW post-reset window!)
    const evalCostAt = (tsMs) => {
      if (!costRawSegments.length) return null;
      for (let si = costRawSegments.length - 1; si >= 0; si--) {
        const seg = costRawSegments[si];
        const s0 = seg[0].ts;
        const s1 = seg[seg.length - 1].ts;
        if (tsMs < s0 - 1 || tsMs > s1 + 1) continue;
        let lo = 0;
        let hi = seg.length - 1;
        while (lo < hi) {
          const mid = (lo + hi) >> 1;
          if (seg[mid].ts < tsMs) lo = mid + 1;
          else hi = mid;
        }
        const p1 = seg[lo];
        if (lo === 0 || Math.abs(p1.ts - tsMs) < 1) return p1.cost;
        const p0 = seg[lo - 1];
        const dt = p1.ts - p0.ts;
        if (dt <= 0) return p1.cost;
        const f = Math.max(0, Math.min(1, (tsMs - p0.ts) / dt));
        return p0.cost + (p1.cost - p0.cost) * f;
      }
      return null;
    };

    const evalFullQuotaAt = (tsMs) => {
      if (!useStackedFullPanel || !fullQuotaLineRaw.length) return null;
      if (tsMs < fullQuotaLineRaw[0].ts - 1) return null;
      if (tsMs >= fullQuotaLineRaw[fullQuotaLineRaw.length - 1].ts) {
        return fullQuotaLineRaw[fullQuotaLineRaw.length - 1].fullQuota;
      }
      let lo = 0;
      let hi = fullQuotaLineRaw.length - 1;
      while (lo < hi) {
        const mid = (lo + hi) >> 1;
        if (fullQuotaLineRaw[mid].ts < tsMs) lo = mid + 1;
        else hi = mid;
      }
      const p1 = fullQuotaLineRaw[lo];
      if (lo === 0 || Math.abs(p1.ts - tsMs) < 1) return p1.fullQuota;
      const p0 = fullQuotaLineRaw[lo - 1];
      const dt = p1.ts - p0.ts;
      if (dt <= 0) return p1.fullQuota;
      const f = Math.max(0, Math.min(1, (tsMs - p0.ts) / dt));
      return p0.fullQuota + (p1.fullQuota - p0.fullQuota) * f;
    };

    const evalEstQuotaAt = (tsMs) => {
      if (!estRawSegments.length) return null;
      for (let si = estRawSegments.length - 1; si >= 0; si--) {
        const seg = estRawSegments[si];
        const s0 = seg[0].ts;
        const s1 = seg[seg.length - 1].ts;
        if (tsMs < s0 - 1 || tsMs > s1 + 1) continue;
        let lo = 0;
        let hi = seg.length - 1;
        while (lo < hi) {
          const mid = (lo + hi) >> 1;
          if (seg[mid].ts < tsMs) lo = mid + 1;
          else hi = mid;
        }
        const p1 = seg[lo];
        if (lo === 0 || Math.abs(p1.ts - tsMs) < 1) return p1.pct;
        const p0 = seg[lo - 1];
        const dt = p1.ts - p0.ts;
        if (dt <= 0) return p1.pct;
        const f = Math.max(0, Math.min(1, (tsMs - p0.ts) / dt));
        return p0.pct + (p1.pct - p0.pct) * f;
      }
      return null;
    };

    const resetStepTsSet = new Set(
      (Array.isArray(active.reset_ts_ms) ? active.reset_ts_ms : []).map((v) => Number(v))
    );
    const isResetStepPt = (p) => Boolean(p && ((p[3] || "active") === "reset" || resetStepTsSet.has(Number(p[0]))));

    const evalQuotaAt = (tsMs) => {
      if (!pts.length) return null;
      if (tsMs <= Number(pts[0][0])) return Number(pts[0][1]);
      if (tsMs >= Number(pts[pts.length - 1][0])) return Number(pts[pts.length - 1][1]);
      let lo = 0;
      let hi = pts.length - 1;
      while (lo < hi) {
        const mid = (lo + hi) >> 1;
        if (Number(pts[mid][0]) < tsMs) lo = mid + 1;
        else hi = mid;
      }
      const p1 = pts[lo];
      if (lo === 0 || Math.abs(Number(p1[0]) - tsMs) < 1) return Number(p1[1]);
      const p0 = pts[lo - 1];
      if (isResetStepPt(p1)) return Number(p0[1]);
      const dt = Number(p1[0]) - Number(p0[0]);
      if (dt <= 0) return Number(p1[1]);
      const f = Math.max(0, Math.min(1, (tsMs - Number(p0[0])) / dt));
      return Number(p0[1]) + (Number(p1[1]) - Number(p0[1])) * f;
    };

    const resolveZoomWindow = () => {
      if (!canBrush) return { startMs: fullStartMs, endMs: fullEndMs, isZoomed: false };
      const z = state.reconcileZoom && state.reconcileZoom[active.key];
      if (!z) return { startMs: fullStartMs, endMs: fullEndMs, isZoomed: false };
      let s = z.leftPinned ? fullStartMs : Math.max(fullStartMs, Math.min(fullEndMs - minZoomSpanMs, Number(z.startTs)));
      let e = z.rightPinned ? fullEndMs : Math.min(fullEndMs, Math.max(s + minZoomSpanMs, Number(z.endTs)));
      if (!Number.isFinite(s) || !Number.isFinite(e) || e - s < minZoomSpanMs * 0.9) {
        delete state.reconcileZoom[active.key];
        return { startMs: fullStartMs, endMs: fullEndMs, isZoomed: false };
      }
      const edgeTol = fullSpanMs * 0.002;
      const isZoomed = s > fullStartMs + edgeTol || e < fullEndMs - edgeTol;
      if (!isZoomed) {
        delete state.reconcileZoom[active.key];
        return { startMs: fullStartMs, endMs: fullEndMs, isZoomed: false };
      }
      return { startMs: s, endMs: e, isZoomed: true };
    };

    const setZoomWindow = (rawS, rawE) => {
      if (!canBrush) return;
      let s = Math.min(rawS, rawE);
      let e = Math.max(rawS, rawE);
      s = Math.max(fullStartMs, Math.min(fullEndMs - minZoomSpanMs, s));
      e = Math.min(fullEndMs, Math.max(s + minZoomSpanMs, e));
      if (e - s < minZoomSpanMs) {
        s = Math.max(fullStartMs, e - minZoomSpanMs);
      }
      const edgeTol = fullSpanMs * 0.002;
      const leftPinned = s <= fullStartMs + edgeTol;
      const rightPinned = e >= fullEndMs - edgeTol;
      if (!state.reconcileZoom) state.reconcileZoom = {};
      if (leftPinned && rightPinned) {
        delete state.reconcileZoom[active.key];
      } else {
        state.reconcileZoom[active.key] = {
          startTs: leftPinned ? fullStartMs : s,
          endTs: rightPinned ? fullEndMs : e,
          leftPinned,
          rightPinned,
        };
      }
    };

    const resetZoomWindow = () => {
      if (state.reconcileZoom) delete state.reconcileZoom[active.key];
      scheduleDrawView();
    };

    stage.innerHTML = `<canvas class="chart-canvas" width="${Math.round(W * dpr)}" height="${Math.round(H * dpr)}" style="width:${W}px;height:${H}px"></canvas><canvas class="chart-canvas chart-overlay" width="${Math.round(W * dpr)}" height="${Math.round(H * dpr)}" style="width:${W}px;height:${H}px"></canvas>`;
    const canvas = stage.querySelector(".chart-canvas");
    const overlay = stage.querySelector(".chart-overlay");
    if (!canvas || !overlay) return;
    const ctx = canvas.getContext("2d");
    const octx = overlay.getContext("2d");
    if (!ctx || !octx) return;
    ctx.scale(dpr, dpr);
    octx.scale(dpr, dpr);

    // Setup curtain brush minimap canvas once
    let brushCanvas = null;
    let bctx = null;
    const BH = 38;
    const trackY = 4;
    const trackH = BH - 8;
    if (brushStage) {
      if (canBrush) {
        brushStage.hidden = false;
        brushStage.innerHTML = `<canvas class="recon-brush-canvas" width="${Math.round(W * dpr)}" height="${Math.round(BH * dpr)}" style="width:${W}px;height:${BH}px"></canvas>`;
        brushCanvas = brushStage.querySelector(".recon-brush-canvas");
        bctx = brushCanvas ? brushCanvas.getContext("2d") : null;
        if (bctx) bctx.scale(dpr, dpr);
      } else {
        brushStage.innerHTML = "";
        brushStage.hidden = true;
      }
    }

    const dark = isDarkActive();
    const surfaceColor =
      (typeof getComputedStyle === "function"
        ? (getComputedStyle(document.documentElement).getPropertyValue("--surface") || "").trim()
        : "") || (dark ? "#151822" : "#ffffff");
    const gridColor = dark ? "rgba(148,163,184,0.14)" : "rgba(100,116,139,0.14)";
    const dividerColor = dark ? "rgba(148,163,184,0.24)" : "rgba(100,116,139,0.22)";
    const axisColor = dark ? "#8c96ab" : "#747e94";
    const lineColor = dark ? "#818cf8" : "#4f46e5";
    const estLineColor = dark ? "#fb923c" : "#ea580c";
    const costLineColor = dark ? "#34d399" : "#059669";
    const quietFill = dark ? "rgba(45, 212, 191, 0.085)" : "rgba(13, 148, 136, 0.065)";
    const quietBorder = dark ? "rgba(45, 212, 191, 0.28)" : "rgba(13, 148, 136, 0.24)";
    const unaccBarFill = dark ? "rgba(251,191,36,0.18)" : "rgba(245,158,11,0.15)";
    const unaccBarStroke = dark ? "#fbbf24" : "#d97706";

    // Mutable viewport state updated by drawView() and read by hover / drag handlers
    let view = {
      domainStart: fullStartMs,
      domainEnd: fullEndMs,
      spanMs: fullSpanMs,
      isZoomed: false,
      quotaAxis: fullQuotaAxisMini,
      fullAxis: null,
      fallbackCostAxis: fallbackCostAxisBase,
      xOf: (tsMs) => padL + ((tsMs - fullStartMs) / fullSpanMs) * plotW,
      yPct: () => topBaseY,
      yFull: () => botBaseY,
      yFallbackCost: () => topBaseY,
      pxPts: [],
      epBoxes: [],
      selX0: padL,
      selX1: padL + plotW,
    };
    let brushHoverHandle = "";
    let brushActiveMode = "";
    let mainBrushDragging = false;

    const xOfFull = (tsMs) => padL + ((tsMs - fullStartMs) / fullSpanMs) * plotW;

    const drawBrushCurtain = () => {
      if (!bctx || !canBrush) return;
      bctx.clearRect(0, 0, W, BH);
      const bx = padL;
      const bw = plotW;
      const by = trackY;
      const bh = trackH;
      const selX0 = Math.max(bx, Math.min(bx + bw, xOfFull(view.domainStart)));
      const selX1 = Math.max(selX0 + 4, Math.min(bx + bw, xOfFull(view.domainEnd)));
      view.selX0 = selX0;
      view.selX1 = selX1;

      // Track background & border
      drawRoundRect(bctx, bx, by, bw, bh, 6);
      bctx.fillStyle = dark ? "rgba(30, 41, 59, 0.42)" : "rgba(241, 245, 249, 0.72)";
      bctx.fill();
      bctx.strokeStyle = dark ? "rgba(148, 163, 184, 0.20)" : "rgba(148, 163, 184, 0.30)";
      bctx.lineWidth = 1;
      bctx.stroke();

      // Clipped minimap content (quiet bands, resets, sparkline, left/right curtains)
      bctx.save();
      drawRoundRect(bctx, bx, by, bw, bh, 6);
      bctx.clip();

      for (const qs of quietSpans) {
        const qx1 = Math.max(bx, Math.min(bx + bw, xOfFull(Number(qs[0]))));
        const qx2 = Math.max(bx, Math.min(bx + bw, xOfFull(Number(qs[1]))));
        if (qx2 > qx1) {
          bctx.fillStyle = quietFill;
          bctx.fillRect(qx1, by, Math.max(1.5, qx2 - qx1), bh);
        }
      }

      for (const rv of resets) {
        const rx = xOfFull(Number(rv.end_ts) * 1000);
        if (rx < bx || rx > bx + bw) continue;
        bctx.save();
        bctx.setLineDash([2, 2]);
        bctx.strokeStyle = costLineColor;
        bctx.globalAlpha = 0.55;
        bctx.lineWidth = 1;
        bctx.beginPath();
        bctx.moveTo(rx, by);
        bctx.lineTo(rx, by + bh);
        bctx.stroke();
        bctx.restore();
      }

      // Mini sparkline across full timeline
      const mSpan = Math.max(0.01, fullQuotaAxisMini.yMax - fullQuotaAxisMini.yMin);
      const yMini = (p) => by + bh - 4 - ((Math.max(fullQuotaAxisMini.yMin, Math.min(fullQuotaAxisMini.yMax, p)) - fullQuotaAxisMini.yMin) / mSpan) * (bh - 8);
      if (pts.length >= 2) {
        bctx.beginPath();
        bctx.moveTo(xOfFull(Number(pts[0][0])), by + bh);
        bctx.lineTo(xOfFull(Number(pts[0][0])), yMini(Number(pts[0][1])));
        for (let i = 1; i < pts.length; i++) {
          const mx = xOfFull(Number(pts[i][0]));
          const my = yMini(Number(pts[i][1]));
          if (isResetStepPt(pts[i])) {
            bctx.lineTo(mx, yMini(Number(pts[i - 1][1])));
          }
          bctx.lineTo(mx, my);
        }
        bctx.lineTo(xOfFull(Number(pts[pts.length - 1][0])), by + bh);
        bctx.closePath();
        bctx.fillStyle = hexToRgba(lineColor, dark ? 0.14 : 0.10);
        bctx.fill();

        bctx.beginPath();
        bctx.moveTo(xOfFull(Number(pts[0][0])), yMini(Number(pts[0][1])));
        for (let i = 1; i < pts.length; i++) {
          const mx = xOfFull(Number(pts[i][0]));
          const my = yMini(Number(pts[i][1]));
          if (isResetStepPt(pts[i])) {
            bctx.lineTo(mx, yMini(Number(pts[i - 1][1])));
          }
          bctx.lineTo(mx, my);
        }
        bctx.strokeStyle = hexToRgba(lineColor, 0.78);
        bctx.lineWidth = 1.4;
        bctx.lineJoin = "round";
        bctx.stroke();
      }

      // Left & Right frosted curtains (outside selected range)
      const curtainColor = dark ? "rgba(10, 14, 24, 0.62)" : "rgba(148, 163, 184, 0.30)";
      if (selX0 > bx + 0.5) {
        bctx.fillStyle = curtainColor;
        bctx.fillRect(bx, by, selX0 - bx, bh);
      }
      if (selX1 < bx + bw - 0.5) {
        bctx.fillStyle = curtainColor;
        bctx.fillRect(selX1, by, bx + bw - selX1, bh);
      }

      // Subtle highlight tint inside selected window when zoomed
      if (view.isZoomed) {
        bctx.fillStyle = dark ? "rgba(129, 140, 248, 0.09)" : "rgba(79, 70, 229, 0.055)";
        bctx.fillRect(selX0, by, selX1 - selX0, bh);
      }
      bctx.restore();

      // Selected window top/bottom rails + vertical curtain rods
      bctx.strokeStyle = lineColor;
      bctx.lineWidth = 1.5;
      bctx.beginPath();
      bctx.moveTo(selX0, by + 0.75);
      bctx.lineTo(selX1, by + 0.75);
      bctx.moveTo(selX0, by + bh - 0.75);
      bctx.lineTo(selX1, by + bh - 0.75);
      bctx.stroke();

      bctx.lineWidth = 2;
      bctx.beginPath();
      bctx.moveTo(selX0, by);
      bctx.lineTo(selX0, by + bh);
      bctx.moveTo(selX1, by);
      bctx.lineTo(selX1, by + bh);
      bctx.stroke();

      // Tactile left & right curtain pull handles
      const drawHandle = (hx, side) => {
        const hw = 10;
        const hh = 20;
        const hy = by + (bh - hh) / 2;
        const isLit = brushActiveMode === side || brushHoverHandle === side;
        drawRoundRect(bctx, hx - hw / 2, hy, hw, hh, 4);
        bctx.fillStyle = isLit ? lineColor : (dark ? "#1b2030" : "#ffffff");
        bctx.fill();
        bctx.strokeStyle = lineColor;
        bctx.lineWidth = 1.5;
        bctx.stroke();

        // Two subtle grip bars
        bctx.strokeStyle = isLit ? "#ffffff" : lineColor;
        bctx.lineWidth = 1.1;
        bctx.beginPath();
        bctx.moveTo(hx - 1.5, hy + 5.5);
        bctx.lineTo(hx - 1.5, hy + hh - 5.5);
        bctx.moveTo(hx + 1.5, hy + 5.5);
        bctx.lineTo(hx + 1.5, hy + hh - 5.5);
        bctx.stroke();
      };
      drawHandle(selX0, "left");
      drawHandle(selX1, "right");

      // Show crisp inline edge timestamps while actively dragging
      if (brushActiveMode) {
        const p2 = (n) => String(n).padStart(2, "0");
        const multiDayBrush = fullSpanMs > 24 * 3600 * 1000;
        const subTwoMin = view.spanMs < 120_000;
        const fmtEdge = (ms) => {
          const d = new Date(ms);
          const hm = subTwoMin
            ? `${p2(d.getHours())}:${p2(d.getMinutes())}:${p2(d.getSeconds())}`
            : `${p2(d.getHours())}:${p2(d.getMinutes())}`;
          return multiDayBrush ? `${p2(d.getMonth() + 1)}-${p2(d.getDate())} ${hm}` : hm;
        };
        const lblL = fmtEdge(view.domainStart);
        const lblR = fmtEdge(view.domainEnd);
        bctx.font = "600 9.5px -apple-system, BlinkMacSystemFont, sans-serif";
        bctx.textBaseline = "middle";
        const drawTagAt = (txt, txRaw) => {
          const tw = bctx.measureText(txt).width + 8;
          const tx = Math.max(bx + 2, Math.min(bx + bw - 2 - tw, txRaw));
          drawRoundRect(bctx, tx, by + bh / 2 - 8, tw, 16, 4);
          bctx.fillStyle = dark ? "rgba(15, 23, 42, 0.90)" : "rgba(255, 255, 255, 0.92)";
          bctx.fill();
          bctx.strokeStyle = hexToRgba(lineColor, 0.45);
          bctx.lineWidth = 1;
          bctx.stroke();
          bctx.fillStyle = lineColor;
          bctx.textAlign = "center";
          bctx.fillText(txt, tx + tw / 2, by + bh / 2 + 0.5);
        };
        const twL = bctx.measureText(lblL).width + 8;
        const twR = bctx.measureText(lblR).width + 8;
        if (selX1 - selX0 >= twL + twR + 24) {
          drawTagAt(lblL, selX0 + 8);
          drawTagAt(lblR, selX1 - 8 - twR);
        } else {
          const combined = `${lblL}–${lblR}`;
          const twC = bctx.measureText(combined).width + 8;
          const spaceRight = (bx + bw - 2) - (selX1 + 8);
          const spaceLeft = (selX0 - 8) - (bx + 2);
          if (spaceRight >= twC) {
            drawTagAt(combined, selX1 + 8);
          } else if (spaceLeft >= twC) {
            drawTagAt(combined, selX0 - 8 - twC);
          } else {
            drawTagAt(combined, (selX0 + selX1) / 2 - twC / 2);
          }
        }
      }
    };

    const drawView = () => {
      const zWin = resolveZoomWindow();
      const domainStart = zWin.startMs;
      const domainEnd = zWin.endMs;
      const spanMs = Math.max(1, domainEnd - domainStart);
      const isZoomed = zWin.isZoomed;

      // Dynamic Upper Y-axis fitted strictly to points inside the active zoom viewport
      const visQuotaPts = [];
      for (const p of pts) {
        const tsMs = Number(p[0]);
        if (tsMs >= domainStart && tsMs <= domainEnd) visQuotaPts.push(p);
      }
      if (isZoomed) {
        const edgeL = evalQuotaAt(domainStart);
        const edgeR = evalQuotaAt(domainEnd);
        if (edgeL != null) visQuotaPts.push([domainStart, edgeL]);
        if (edgeR != null) visQuotaPts.push([domainEnd, edgeR]);
      }
      const visEstPcts = [];
      for (const seg of estRawSegments) {
        for (const pt of seg) {
          if (pt.ts >= domainStart && pt.ts <= domainEnd) visEstPcts.push(pt.pct);
        }
      }
      if (isZoomed) {
        const eL = evalEstQuotaAt(domainStart);
        const eR = evalEstQuotaAt(domainEnd);
        if (eL != null) visEstPcts.push(eL);
        if (eR != null) visEstPcts.push(eR);
      }
      const quotaAxis = computeQuotaYAxis(visQuotaPts.length ? visQuotaPts : pts, visEstPcts);

      // Dynamic Lower Y-axis fitted to visible implied full-window values
      let fullAxis = null;
      if (useStackedFullPanel) {
        let visMaxCore = 0;
        for (const fp of fullQuotaLineRaw) {
          if (fp.ts >= domainStart && fp.ts <= domainEnd && fp.fullQuota > visMaxCore) {
            visMaxCore = fp.fullQuota;
          }
        }
        if (isZoomed) {
          const fL = evalFullQuotaAt(domainStart);
          const fR = evalFullQuotaAt(domainEnd);
          if (fL != null && fL > visMaxCore) visMaxCore = fL;
          if (fR != null && fR > visMaxCore) visMaxCore = fR;
        }
        for (const sp of fullQuotaSegPtsRaw) {
          if (sp.ts >= domainStart && sp.ts <= domainEnd && !sp.isSmall && sp.fullQuota > visMaxCore) {
            visMaxCore = sp.fullQuota;
          }
        }
        const baseCore = visMaxCore > 0 ? visMaxCore : maxFullCoreAll;
        let visMaxRaw = baseCore > 0 ? baseCore : maxFullAxisAll;
        for (const sp of fullQuotaSegPtsRaw) {
          if (sp.ts >= domainStart && sp.ts <= domainEnd && sp.isSmall && sp.fullQuota > visMaxRaw && sp.fullQuota <= baseCore * 1.8) {
            visMaxRaw = sp.fullQuota;
          }
        }
        fullAxis = computeNiceYAxis(visMaxRaw > 0 ? visMaxRaw : maxFullAxisAll, { fixedTicks: 3 });
      }
      const fallbackCostAxis = fallbackCostAxisBase;

      const xOf = (tsMs) => padL + ((tsMs - domainStart) / spanMs) * plotW;
      const pctSpan = Math.max(0.01, quotaAxis.yMax - quotaAxis.yMin);
      const yPct = (p) => topBaseY - ((p - quotaAxis.yMin) / pctSpan) * topH;
      const yFull = (v) => (fullAxis ? botBaseY - (v / fullAxis.yMax) * botH : botBaseY);
      const yFallbackCost = (c) => (fallbackCostAxis ? topBaseY - (Math.max(0, c) / fallbackCostAxis.yMax) * topH : topBaseY);

      ctx.clearRect(0, 0, W, H);
      if (!mainBrushDragging) octx.clearRect(0, 0, W, H);

      // 1 & 2. Quiet-gap bands + Episode hit-boxes & unaccounted vertical highlight bands (clipped to plot bounds)
      const epBoxes = [];
      const unaccDraws = [];
      for (const iv of epDrops) {
        const startMs = Number(iv.start_ts) * 1000;
        const endMs = Number(iv.end_ts) * 1000;
        if (endMs < domainStart || startMs > domainEnd) continue;
        const rawX1 = Math.max(padL, Math.min(W - padR, xOf(startMs)));
        const rawX2 = Math.max(padL, Math.min(W - padR, xOf(endMs)));
        const rawW = rawX2 - rawX1;
        const bw = Math.min(plotW, Math.max(6, rawW));
        const cx = (rawX1 + rawX2) / 2;
        const bx0 = Math.max(padL, Math.min(W - padR - bw, cx - bw / 2));
        const bx1 = Math.min(W - padR, bx0 + bw);
        if (iv.status === "unaccounted" || iv.calibration === "unaccounted") {
          unaccDraws.push({ x0: bx0, w: Math.max(2, bx1 - bx0) });
        }
        epBoxes.push({ x0: bx0, x1: bx1, iv });
      }

      const drawPlotBands = (yTopBand, hBand, withTopEdge) => {
        ctx.save();
        ctx.beginPath();
        ctx.rect(padL, yTopBand, plotW, hBand);
        ctx.clip();
        for (const qs of quietSpans) {
          const sMs = Number(qs[0]);
          const eMs = Number(qs[1]);
          if (eMs < domainStart || sMs > domainEnd) continue;
          const x1 = Math.max(padL, Math.min(W - padR, xOf(sMs)));
          const x2 = Math.max(padL, Math.min(W - padR, xOf(eMs)));
          const qw = Math.min(W - padR - x1, Math.max(2, x2 - x1));
          if (qw <= 0) continue;
          ctx.fillStyle = quietFill;
          ctx.fillRect(x1, yTopBand, qw, hBand);
          if (withTopEdge) {
            ctx.fillStyle = quietBorder;
            ctx.fillRect(x1, yTopBand, qw, 2);
          }
        }
        for (const ub of unaccDraws) {
          ctx.fillStyle = unaccBarFill;
          ctx.fillRect(ub.x0, yTopBand, ub.w, hBand);
          if (withTopEdge) {
            ctx.fillStyle = unaccBarStroke;
            ctx.fillRect(ub.x0, yTopBand, ub.w, 2.5);
          }
        }
        ctx.restore();
      };
      drawPlotBands(topY, topH, true);
      if (useStackedFullPanel) {
        drawPlotBands(botY, botH, false);
      }

      // 3. Upper Panel grid & Left Quota % Y ticks
      ctx.font = "10.5px -apple-system, BlinkMacSystemFont, sans-serif";
      ctx.strokeStyle = gridColor;
      ctx.lineWidth = 1;
      const fmtQuotaTick = (v) => {
        if (quotaAxis.step < 1) return `${Number(v.toFixed(1))}%`;
        return `${Math.round(v * 10) / 10}%`;
      };
      for (let i = 0; i <= 4; i++) {
        const pVal = quotaAxis.yMin + quotaAxis.step * i;
        const y = Math.round(yPct(pVal)) + 0.5;
        ctx.beginPath();
        ctx.moveTo(padL, y);
        ctx.lineTo(W - padR, y);
        ctx.stroke();

        ctx.fillStyle = lineColor;
        ctx.textAlign = "right";
        ctx.textBaseline = "middle";
        ctx.fillText(fmtQuotaTick(pVal), padL - 7, y);

        if (fallbackCostAxis) {
          const cVal = (fallbackCostAxis.yMax / 4) * i;
          ctx.fillStyle = costLineColor;
          ctx.textAlign = "left";
          ctx.fillText(fmtDollarTick(cVal), W - padR + 7, y);
        }
      }

      // 3b. Lower Panel divider, sub-label, grid & Left Full-Window $ Y ticks
      if (useStackedFullPanel && fullAxis) {
        const divY = Math.round(topBaseY + panelGap * 0.36) + 0.5;
        ctx.save();
        ctx.strokeStyle = dividerColor;
        ctx.setLineDash([2, 3]);
        ctx.beginPath();
        ctx.moveTo(padL, divY);
        ctx.lineTo(W - padR, divY);
        ctx.stroke();
        ctx.restore();

        ctx.fillStyle = costLineColor;
        ctx.font = "600 10px -apple-system, BlinkMacSystemFont, sans-serif";
        ctx.textAlign = "left";
        ctx.textBaseline = "bottom";
        ctx.fillText(t().reconcile.chartSubFullQuota(active.window), padL + 2, botY - 5);

        ctx.font = "10.5px -apple-system, BlinkMacSystemFont, sans-serif";
        ctx.strokeStyle = gridColor;
        ctx.lineWidth = 1;
        for (let i = 0; i <= 3; i++) {
          const fVal = (fullAxis.yMax / 3) * i;
          const y = Math.round(yFull(fVal)) + 0.5;
          ctx.beginPath();
          ctx.moveTo(padL, y);
          ctx.lineTo(W - padR, y);
          ctx.stroke();

          ctx.fillStyle = costLineColor;
          ctx.textAlign = "right";
          ctx.textBaseline = "middle";
          ctx.fillText(fmtDollarTick(fVal), padL - 7, y);
        }
      }

      // 4. Upper Panel curves: reset lines, fallback cost (if 0 drops), cost-implied % (orange dashed), actual % (indigo solid)
      ctx.save();
      ctx.beginPath();
      ctx.rect(padL, topY, plotW, topH);
      ctx.clip();

      for (const rv of resets) {
        const rx = xOf(Number(rv.end_ts) * 1000);
        if (rx < padL || rx > W - padR) continue;
        ctx.save();
        ctx.setLineDash([3, 3]);
        ctx.strokeStyle = costLineColor;
        ctx.lineWidth = 1.2;
        ctx.beginPath();
        ctx.moveTo(rx, topY);
        ctx.lineTo(rx, topBaseY);
        ctx.stroke();
        ctx.restore();
      }

      if (!useStackedFullPanel && fallbackCostAxis && costRawSegments.length) {
        for (const segRaw of costRawSegments) {
          if (segRaw.length < 2) continue;
          const segPts = segRaw.map((pt) => ({ x: xOf(pt.ts), y: yFallbackCost(pt.cost) }));
          const cGrad = ctx.createLinearGradient(0, topY, 0, topBaseY);
          cGrad.addColorStop(0, hexToRgba(costLineColor, dark ? 0.16 : 0.11));
          cGrad.addColorStop(1, hexToRgba(costLineColor, 0.008));
          ctx.beginPath();
          ctx.moveTo(segPts[0].x, topBaseY);
          for (const sp of segPts) ctx.lineTo(sp.x, sp.y);
          ctx.lineTo(segPts[segPts.length - 1].x, topBaseY);
          ctx.closePath();
          ctx.fillStyle = cGrad;
          ctx.fill();

          ctx.beginPath();
          ctx.moveTo(segPts[0].x, segPts[0].y);
          for (let i = 1; i < segPts.length; i++) ctx.lineTo(segPts[i].x, segPts[i].y);
          ctx.strokeStyle = costLineColor;
          ctx.lineWidth = 1.9;
          ctx.lineJoin = "round";
          ctx.lineCap = "round";
          ctx.stroke();
        }
      }

      if (estRawSegments.length) {
        ctx.save();
        ctx.setLineDash([5.5, 3.5]);
        ctx.strokeStyle = estLineColor;
        ctx.lineWidth = 2;
        ctx.lineJoin = "round";
        ctx.lineCap = "round";
        for (const segRaw of estRawSegments) {
          if (segRaw.length < 2) continue;
          if (segRaw[segRaw.length - 1].ts < domainStart || segRaw[0].ts > domainEnd) continue;
          ctx.beginPath();
          ctx.moveTo(xOf(segRaw[0].ts), yPct(segRaw[0].pct));
          for (let i = 1; i < segRaw.length; i++) ctx.lineTo(xOf(segRaw[i].ts), yPct(segRaw[i].pct));
          ctx.stroke();
        }
        ctx.restore();
      }

      const pxPts = pts.map((p) => ({
        x: xOf(Number(p[0])),
        y: yPct(Number(p[1])),
        ts: Number(p[0]),
        pct: Number(p[1]),
        dev: p[2] || "",
        anchor: p[3] || "active",
        winCost: p[4] != null ? Number(p[4]) : null,
        isResetStep: isResetStepPt(p),
      }));
      if (pxPts.length >= 2) {
        ctx.beginPath();
        ctx.moveTo(pxPts[0].x, pxPts[0].y);
        for (let i = 1; i < pxPts.length; i++) {
          const prev = pxPts[i - 1];
          const curr = pxPts[i];
          if (curr.isResetStep) {
            // Step-right-angle across window reset: hold prior level horizontally until reset point, then step vertically
            ctx.lineTo(curr.x, prev.y);
          }
          ctx.lineTo(curr.x, curr.y);
        }
        ctx.strokeStyle = lineColor;
        ctx.lineWidth = 2.2;
        ctx.lineJoin = "round";
        ctx.lineCap = "round";
        ctx.stroke();
      }
      ctx.restore();

      // Upper Panel anchor dots (only points inside both horizontal and vertical plot bounds)
      let visibleDotCount = 0;
      for (const p of pxPts) {
        if (p.x >= padL - 2 && p.x <= W - padR + 2 && p.y >= topY - 2 && p.y <= topBaseY + 2) visibleDotCount++;
      }
      for (const p of pxPts) {
        if (p.x < padL - 2 || p.x > W - padR + 2 || p.y < topY - 2 || p.y > topBaseY + 2) continue;
        const isCleanAnchor = p.anchor === "confirmed" || p.anchor === "quiet" || p.anchor === "reset";
        if (isCleanAnchor) {
          ctx.beginPath();
          ctx.arc(p.x, p.y, 4.1, 0, Math.PI * 2);
          ctx.fillStyle = surfaceColor;
          ctx.fill();
          ctx.strokeStyle = p.anchor === "confirmed" ? costLineColor : lineColor;
          ctx.lineWidth = 2.1;
          ctx.stroke();
        } else {
          ctx.beginPath();
          ctx.arc(p.x, p.y, visibleDotCount <= 40 ? 2.8 : 1.9, 0, Math.PI * 2);
          ctx.fillStyle = lineColor;
          ctx.fill();
        }
      }

      // 5. Lower Panel: Implied Full-Window Equivalent Dollar Quota curve & per-segment diamonds
      if (useStackedFullPanel && fullAxis) {
        const fullQuotaLine = fullQuotaLineRaw.map((fp) => ({
          ...fp,
          x: xOf(fp.ts),
          y: yFull(fp.fullQuota),
        }));
        const fullQuotaSegPts = fullQuotaSegPtsRaw.map((sp) => ({
          ...sp,
          x: xOf(sp.ts),
          y: yFull(sp.fullQuota),
        }));

        ctx.save();
        ctx.beginPath();
        ctx.rect(padL, botY, plotW, botH);
        ctx.clip();

        for (const rv of resets) {
          const rx = xOf(Number(rv.end_ts) * 1000);
          if (rx < padL || rx > W - padR) continue;
          ctx.save();
          ctx.setLineDash([3, 3]);
          ctx.strokeStyle = costLineColor;
          ctx.lineWidth = 1.1;
          ctx.globalAlpha = 0.7;
          ctx.beginPath();
          ctx.moveTo(rx, botY);
          ctx.lineTo(rx, botBaseY);
          ctx.stroke();
          ctx.restore();
        }

        if (fullQuotaLine.length >= 2) {
          const fGrad = ctx.createLinearGradient(0, botY, 0, botBaseY);
          fGrad.addColorStop(0, hexToRgba(costLineColor, dark ? 0.18 : 0.12));
          fGrad.addColorStop(1, hexToRgba(costLineColor, 0.01));
          ctx.beginPath();
          ctx.moveTo(fullQuotaLine[0].x, botBaseY);
          for (const fp of fullQuotaLine) ctx.lineTo(fp.x, fp.y);
          ctx.lineTo(fullQuotaLine[fullQuotaLine.length - 1].x, botBaseY);
          ctx.closePath();
          ctx.fillStyle = fGrad;
          ctx.fill();

          ctx.beginPath();
          ctx.moveTo(fullQuotaLine[0].x, fullQuotaLine[0].y);
          for (let i = 1; i < fullQuotaLine.length; i++) ctx.lineTo(fullQuotaLine[i].x, fullQuotaLine[i].y);
          ctx.strokeStyle = costLineColor;
          ctx.lineWidth = 2;
          ctx.lineJoin = "round";
          ctx.lineCap = "round";
          ctx.stroke();
        } else if (fullQuotaLine.length === 1) {
          const onlyPt = fullQuotaLine[0];
          ctx.beginPath();
          ctx.arc(onlyPt.x, onlyPt.y, 4, 0, Math.PI * 2);
          ctx.fillStyle = costLineColor;
          ctx.fill();
        }
        ctx.restore();

        for (const sp of fullQuotaSegPts) {
          if (sp.x < padL - 2 || sp.x > W - padR + 2) continue;
          const r = sp.isCal && !sp.isSmall ? 4.4 : 3.4;
          const dy = Math.max(botY + r, Math.min(botBaseY - r, sp.y));
          ctx.save();
          ctx.beginPath();
          ctx.moveTo(sp.x, dy - r);
          ctx.lineTo(sp.x + r, dy);
          ctx.lineTo(sp.x, dy + r);
          ctx.lineTo(sp.x - r, dy);
          ctx.closePath();
          if (sp.isCal && !sp.isSmall) {
            ctx.fillStyle = costLineColor;
            ctx.fill();
            ctx.strokeStyle = surfaceColor;
            ctx.lineWidth = 1.5;
            ctx.stroke();
          } else {
            ctx.globalAlpha = 0.82;
            ctx.fillStyle = surfaceColor;
            ctx.fill();
            ctx.strokeStyle = costLineColor;
            ctx.lineWidth = 1.5;
            ctx.stroke();
          }
          ctx.restore();
        }
      }

      // Shared Bottom X-axis ticks for the active viewport
      const tickCount = Math.min(5, Math.max(2, Math.floor(plotW / 120)));
      const reconTickTimes = [];
      for (let i = 0; i <= tickCount; i++) {
        reconTickTimes.push(domainStart + spanMs * (i / tickCount));
      }
      const reconTickLabels = formatAxisTickLabels(reconTickTimes, spanMs);
      ctx.fillStyle = axisColor;
      ctx.font = "10.5px -apple-system, BlinkMacSystemFont, sans-serif";
      ctx.textBaseline = "top";
      for (let i = 0; i <= tickCount; i++) {
        const frac = i / tickCount;
        const x = padL + plotW * frac;
        ctx.textAlign = i === 0 ? "left" : i === tickCount ? "right" : "center";
        ctx.fillText(reconTickLabels[i], x, fullPlotBottom + 7);
      }

      view = {
        domainStart,
        domainEnd,
        spanMs,
        isZoomed,
        quotaAxis,
        fullAxis,
        fallbackCostAxis,
        xOf,
        yPct,
        yFull,
        yFallbackCost,
        pxPts,
        epBoxes,
        selX0: view.selX0,
        selX1: view.selX1,
      };

      drawBrushCurtain();

      // Update zoom badge pill in chart header
      if (zoomPill) {
        if (isZoomed) {
          zoomPill.hidden = false;
          zoomPill.innerHTML = `<span class="num">${esc(fmtZoomSpan(domainStart, domainEnd))}</span><button type="button" class="recon-zoom-reset">${esc(t().reconcile.zoomReset)}</button>`;
          const resetBtn = zoomPill.querySelector(".recon-zoom-reset");
          if (resetBtn) {
            resetBtn.onclick = (ev) => {
              ev.stopPropagation();
              resetZoomWindow();
            };
          }
        } else {
          zoomPill.hidden = true;
          zoomPill.innerHTML = "";
        }
      }
    };

    const scheduleDrawView = () => {
      if (reconBrushRafId || !canvas.isConnected) return;
      reconBrushRafId = requestAnimationFrame(() => {
        reconBrushRafId = 0;
        if (!canvas.isConnected) return;
        drawView();
      });
    };

    // Initial full paint
    drawView();

    // Curtain Brush interaction (drag left/right handles like curtains, drag center to pan, drag outside to pick new slice, dblclick to reset)
    if (brushCanvas && canBrush) {
      const hitBrushMode = (mx) => {
        const dL = Math.abs(mx - view.selX0);
        const dR = Math.abs(mx - view.selX1);
        const selW = Math.max(0, view.selX1 - view.selX0);
        const hitTol = view.isZoomed ? Math.min(11, Math.max(4, Math.floor(selW / 4))) : 11;
        if (dL <= hitTol && dR <= hitTol) return dL <= dR ? "left" : "right";
        if (dL <= hitTol) return "left";
        if (dR <= hitTol) return "right";
        if (view.isZoomed && mx > view.selX0 + hitTol && mx < view.selX1 - hitTol) return "pan";
        return "new";
      };

      brushCanvas.onmousemove = (ev) => {
        if (brushActiveMode) return;
        const box = brushCanvas.getBoundingClientRect();
        const mx = ev.clientX - box.left;
        if (mx < padL - 12 || mx > W - padR + 12) {
          brushCanvas.style.cursor = "default";
          if (brushHoverHandle) {
            brushHoverHandle = "";
            drawBrushCurtain();
          }
          return;
        }
        const m = hitBrushMode(mx);
        brushCanvas.style.cursor = m === "left" || m === "right" ? "ew-resize" : m === "pan" ? "grab" : "crosshair";
        const nextHover = m === "left" || m === "right" ? m : "";
        if (nextHover !== brushHoverHandle) {
          brushHoverHandle = nextHover;
          drawBrushCurtain();
        }
      };

      brushCanvas.onmouseleave = () => {
        if (!brushActiveMode && brushHoverHandle) {
          brushHoverHandle = "";
          drawBrushCurtain();
        }
      };

      brushCanvas.ondblclick = () => resetZoomWindow();

      brushCanvas.onpointerdown = (ev) => {
        if (ev.button !== 0 || reconDragActive) return;
        const box = brushCanvas.getBoundingClientRect();
        const downX = ev.clientX - box.left;
        if (downX < padL - 12 || downX > W - padR + 12) return;
        ev.preventDefault();
        hideTooltip();
        octx.clearRect(0, 0, W, H);

        const mode = hitBrushMode(downX);
        brushActiveMode = mode;
        reconDragActive = true;
        const pointerId = ev.pointerId;
        try { brushCanvas.setPointerCapture(pointerId); } catch {}
        const origStart = view.domainStart;
        const origEnd = view.domainEnd;
        const origWidth = origEnd - origStart;
        const clampedDownX = Math.max(padL, Math.min(W - padR, downX));
        const anchorMs = fullStartMs + ((clampedDownX - padL) / plotW) * fullSpanMs;
        let moved = false;

        brushCanvas.style.cursor = mode === "pan" ? "grabbing" : mode === "new" ? "crosshair" : "ew-resize";
        drawBrushCurtain();

        const onMove = (me) => {
          if (me.pointerId !== pointerId) return;
          if (me.buttons === 0) {
            cleanup(false);
            return;
          }
          const b = brushCanvas.getBoundingClientRect();
          const curX = Math.max(padL, Math.min(W - padR, me.clientX - b.left));
          if (Math.abs(me.clientX - ev.clientX) >= 3) moved = true;
          const curMs = fullStartMs + ((curX - padL) / plotW) * fullSpanMs;
          if (mode === "left") {
            setZoomWindow(Math.min(curMs, origEnd - minZoomSpanMs), origEnd);
          } else if (mode === "right") {
            setZoomWindow(origStart, Math.max(curMs, origStart + minZoomSpanMs));
          } else if (mode === "pan") {
            const dxMs = ((me.clientX - ev.clientX) / plotW) * fullSpanMs;
            let ns = origStart + dxMs;
            let ne = origEnd + dxMs;
            if (ns < fullStartMs) {
              ns = fullStartMs;
              ne = fullStartMs + origWidth;
            }
            if (ne > fullEndMs) {
              ne = fullEndMs;
              ns = fullEndMs - origWidth;
            }
            setZoomWindow(ns, ne);
          } else if (mode === "new" && moved) {
            if (Math.abs(curMs - anchorMs) >= minZoomSpanMs * 0.5) {
              setZoomWindow(anchorMs, curMs);
            }
          }
          scheduleDrawView();
        };

        const cleanup = (aborted = false) => {
          window.removeEventListener("pointermove", onMove, true);
          window.removeEventListener("pointerup", onUp, true);
          window.removeEventListener("pointercancel", onCancel, true);
          try { brushCanvas.releasePointerCapture(pointerId); } catch {}
          if (reconActiveDragCleanup === cleanup) reconActiveDragCleanup = null;
          brushActiveMode = "";
          reconDragActive = false;
          brushCanvas.style.cursor = "default";
          if (!aborted) {
            if (mode === "new" && !moved && view.isZoomed) {
              // Single click outside window centers current zoomed window on clicked point
              let ns = anchorMs - origWidth / 2;
              let ne = anchorMs + origWidth / 2;
              if (ns < fullStartMs) {
                ns = fullStartMs;
                ne = fullStartMs + origWidth;
              }
              if (ne > fullEndMs) {
                ne = fullEndMs;
                ns = fullEndMs - origWidth;
              }
              setZoomWindow(ns, ne);
            }
            if (canvas.isConnected) scheduleDrawView();
            setTimeout(() => { if (!destroyed) drainDeferredUpdates(); }, 0);
          }
        };
        const onUp = (me) => {
          if (me.pointerId !== pointerId) return;
          cleanup(false);
        };
        const onCancel = (me) => {
          if (me.pointerId !== pointerId) return;
          cleanup(true);
        };

        reconActiveDragCleanup = cleanup;
        window.addEventListener("pointermove", onMove, true);
        window.addEventListener("pointerup", onUp, true);
        window.addEventListener("pointercancel", onCancel, true);
      };
    }

    // Main-chart direct drag-to-zoom (curtain preview on overlay) + Synchronized Hover
    const drawMainDragCurtain = (x0, x1) => {
      const lx = Math.max(padL, Math.min(x0, x1));
      const rx = Math.min(W - padR, Math.max(x0, x1));
      octx.clearRect(0, 0, W, H);
      const curtain = dark ? "rgba(10, 14, 24, 0.48)" : "rgba(148, 163, 184, 0.22)";
      // Left & right dimmed curtains across both panels
      octx.fillStyle = curtain;
      if (lx > padL) {
        octx.fillRect(padL, topY, lx - padL, topH);
        if (useStackedFullPanel) octx.fillRect(padL, botY, lx - padL, botH);
      }
      if (rx < W - padR) {
        octx.fillRect(rx, topY, W - padR - rx, topH);
        if (useStackedFullPanel) octx.fillRect(rx, botY, W - padR - rx, botH);
      }
      // Subtle tint inside selected slice + crisp rails
      octx.fillStyle = dark ? "rgba(129, 140, 248, 0.10)" : "rgba(79, 70, 229, 0.06)";
      octx.fillRect(lx, topY, rx - lx, topH);
      if (useStackedFullPanel) octx.fillRect(lx, botY, rx - lx, botH);
      octx.strokeStyle = lineColor;
      octx.lineWidth = 1.6;
      octx.beginPath();
      octx.moveTo(lx, topY);
      octx.lineTo(lx, topBaseY);
      octx.moveTo(rx, topY);
      octx.lineTo(rx, topBaseY);
      if (useStackedFullPanel) {
        octx.moveTo(lx, botY);
        octx.lineTo(lx, botBaseY);
        octx.moveTo(rx, botY);
        octx.lineTo(rx, botBaseY);
      }
      octx.stroke();

      // Time range pill centered at top of selection
      const tA = view.domainStart + ((lx - padL) / plotW) * view.spanMs;
      const tB = view.domainStart + ((rx - padL) / plotW) * view.spanMs;
      const label = fmtZoomSpan(tA, tB);
      octx.font = "600 10.5px -apple-system, BlinkMacSystemFont, sans-serif";
      const tw = octx.measureText(label).width + 14;
      const midX = Math.max(padL + tw / 2 + 2, Math.min(W - padR - tw / 2 - 2, (lx + rx) / 2));
      drawRoundRect(octx, midX - tw / 2, topY + 6, tw, 20, 999);
      octx.fillStyle = dark ? "rgba(15, 23, 42, 0.92)" : "rgba(255, 255, 255, 0.95)";
      octx.fill();
      octx.strokeStyle = lineColor;
      octx.lineWidth = 1.2;
      octx.stroke();
      octx.fillStyle = lineColor;
      octx.textAlign = "center";
      octx.textBaseline = "middle";
      octx.fillText(label, midX, topY + 16.5);
    };

    overlay.ondblclick = () => {
      if (canBrush && view.isZoomed) resetZoomWindow();
    };

    overlay.onpointerdown = (ev) => {
      if (ev.button !== 0 || !canBrush || reconDragActive) return;
      const box = overlay.getBoundingClientRect();
      const downX = ev.clientX - box.left;
      const downY = ev.clientY - box.top;
      if (downX < padL || downX > W - padR || downY < topY || downY > fullPlotBottom) return;
      ev.preventDefault();
      let curX = downX;
      mainBrushDragging = false;
      reconDragActive = true;
      const pointerId = ev.pointerId;
      try { overlay.setPointerCapture(pointerId); } catch {}

      const onMove = (me) => {
        if (me.pointerId !== pointerId) return;
        if (me.buttons === 0) {
          cleanup(false);
          return;
        }
        const b = overlay.getBoundingClientRect();
        curX = Math.max(padL, Math.min(W - padR, me.clientX - b.left));
        if (!mainBrushDragging && Math.abs(curX - downX) >= 8) {
          mainBrushDragging = true;
          overlay.style.cursor = "ew-resize";
          hideTooltip();
        }
        if (mainBrushDragging) {
          drawMainDragCurtain(downX, curX);
        }
      };

      const cleanup = (aborted = false) => {
        window.removeEventListener("pointermove", onMove, true);
        window.removeEventListener("pointerup", onUp, true);
        window.removeEventListener("pointercancel", onCancel, true);
        try { overlay.releasePointerCapture(pointerId); } catch {}
        if (reconActiveDragCleanup === cleanup) reconActiveDragCleanup = null;
        const wasDrag = mainBrushDragging;
        mainBrushDragging = false;
        reconDragActive = false;
        overlay.style.cursor = "";
        octx.clearRect(0, 0, W, H);
        if (!aborted) {
          if (wasDrag && Math.abs(curX - downX) >= 10) {
            const lx = Math.min(downX, curX);
            const rx = Math.max(downX, curX);
            const tA = view.domainStart + ((lx - padL) / plotW) * view.spanMs;
            const tB = view.domainStart + ((rx - padL) / plotW) * view.spanMs;
            setZoomWindow(tA, tB);
            if (canvas.isConnected) scheduleDrawView();
          }
          setTimeout(() => { if (!destroyed) drainDeferredUpdates(); }, 0);
        }
      };
      const onUp = (me) => {
        if (me.pointerId !== pointerId) return;
        cleanup(false);
      };
      const onCancel = (me) => {
        if (me.pointerId !== pointerId) return;
        cleanup(true);
      };

      reconActiveDragCleanup = cleanup;
      window.addEventListener("pointermove", onMove, true);
      window.addEventListener("pointerup", onUp, true);
      window.addEventListener("pointercancel", onCancel, true);
    };

    // Synchronized Interactive Hover across both Upper & Lower panels (RAF-throttled)
    const drawReconHover = (clientX, clientY) => {
      if (!overlay.isConnected || mainBrushDragging || brushActiveMode) return;
      const box = overlay.getBoundingClientRect();
      const mx = clientX - box.left;
      const my = clientY - box.top;
      if (mx < padL || mx > W - padR || my < topY || my > fullPlotBottom) {
        octx.clearRect(0, 0, W, H);
        hideTooltip();
        return;
      }
      const { domainStart, spanMs, pxPts, epBoxes, yPct, yFull, yFallbackCost, fallbackCostAxis } = view;
      const cursorTs = domainStart + ((mx - padL) / plotW) * spanMs;
      let nearest = null;
      let nearestIdx = -1;
      let bestDist = Infinity;
      for (let i = 0; i < pxPts.length; i++) {
        const p = pxPts[i];
        const d = Math.abs(p.x - mx);
        if (d < bestDist) {
          bestDist = d;
          nearest = p;
          nearestIdx = i;
        }
      }
      const beforeFirstSnap = pxPts.length > 0 && cursorTs < pxPts[0].ts - 1000;
      const pastLastSnap = pxPts.length > 0 && cursorTs > pxPts[pxPts.length - 1].ts + 1000;
      const outsideSnapRange = beforeFirstSnap || pastLastSnap;
      // Never snap across a vertical reset wall when cursor is strictly to the left of the reset timestamp
      if (nearest && nearest.isResetStep && mx < nearest.x - 0.5) {
        const prevPt = nearestIdx > 0 ? pxPts[nearestIdx - 1] : null;
        nearest = prevPt;
        bestDist = (prevPt && prevPt.x >= padL - 2 && prevPt.x <= W - padR + 2) ? Math.abs(prevPt.x - mx) : Infinity;
      }
      const inViewSnap = Boolean(nearest) && nearest.x >= padL - 2 && nearest.x <= W - padR + 2 && bestDist <= 18;
      const snapToPoint = inViewSnap && !outsideSnapRange;
      const hoverX = snapToPoint ? nearest.x : mx;
      const hoverTs = snapToPoint ? nearest.ts : cursorTs;
      const hoverPct = snapToPoint ? nearest.pct : (outsideSnapRange ? null : (evalQuotaAt(cursorTs) ?? (nearest ? nearest.pct : null)));
      const hoverY = hoverPct != null ? (snapToPoint ? nearest.y : yPct(hoverPct)) : null;
      const hoveredEp = epBoxes.find((b) => hoverX >= b.x0 && hoverX <= b.x1);
      const cumCostVal = snapToPoint
        ? (nearest.winCost != null ? nearest.winCost : evalCostAt(nearest.ts))
        : evalCostAt(cursorTs);
      const estQuotaVal = evalEstQuotaAt(hoverTs);
      const fullQuotaVal = evalFullQuotaAt(hoverTs);

      octx.clearRect(0, 0, W, H);
      if (hoveredEp) {
        octx.fillStyle = dark ? "rgba(129,140,248,0.08)" : "rgba(79,70,229,0.055)";
        octx.fillRect(hoveredEp.x0, topY, Math.max(2, hoveredEp.x1 - hoveredEp.x0), topH);
        if (useStackedFullPanel) {
          octx.fillRect(hoveredEp.x0, botY, Math.max(2, hoveredEp.x1 - hoveredEp.x0), botH);
        }
      }
      octx.strokeStyle = dark ? "rgba(148,163,184,0.38)" : "rgba(100,116,139,0.38)";
      octx.lineWidth = 1;
      octx.beginPath();
      octx.moveTo(hoverX, topY);
      octx.lineTo(hoverX, topBaseY);
      if (useStackedFullPanel) {
        octx.moveTo(hoverX, botY);
        octx.lineTo(hoverX, botBaseY);
      }
      octx.stroke();

      // Highlight Lower Panel implied full-window quota dot (or fallback cumulative cost dot)
      if (useStackedFullPanel && fullQuotaVal != null) {
        const fy = yFull(fullQuotaVal);
        if (fy >= botY - 2 && fy <= botBaseY + 2) {
          octx.beginPath();
          octx.arc(hoverX, fy, 4.5, 0, Math.PI * 2);
          octx.fillStyle = costLineColor;
          octx.fill();
          octx.strokeStyle = surfaceColor;
          octx.lineWidth = 1.8;
          octx.stroke();
        }
      } else if (!useStackedFullPanel && fallbackCostAxis && cumCostVal != null) {
        const cy = yFallbackCost(cumCostVal);
        if (cy >= topY - 2 && cy <= topBaseY + 2) {
          octx.beginPath();
          octx.arc(hoverX, cy, 4.2, 0, Math.PI * 2);
          octx.fillStyle = costLineColor;
          octx.fill();
          octx.strokeStyle = surfaceColor;
          octx.lineWidth = 1.8;
          octx.stroke();
        }
      }

      // Highlight Upper Panel cost-implied estimated quota dot
      if (estQuotaVal != null) {
        const ey = yPct(estQuotaVal);
        if (ey >= topY - 2 && ey <= topBaseY + 2) {
          octx.beginPath();
          octx.arc(hoverX, ey, 4.5, 0, Math.PI * 2);
          octx.fillStyle = estLineColor;
          octx.fill();
          octx.strokeStyle = surfaceColor;
          octx.lineWidth = 1.8;
          octx.stroke();
        }
      }

      // Highlight Upper Panel actual quota dot
      if (hoverY != null && hoverY >= topY - 2 && hoverY <= topBaseY + 2) {
        octx.beginPath();
        octx.arc(hoverX, hoverY, snapToPoint ? 5 : 4, 0, Math.PI * 2);
        octx.fillStyle = lineColor;
        octx.fill();
        octx.strokeStyle = surfaceColor;
        octx.lineWidth = 2;
        octx.stroke();
      }

      const rc = t().reconcile;
      const pctTitleStr = hoverPct != null
        ? (snapToPoint ? `${nearest.pct}%` : `${Number(hoverPct.toFixed(2))}%`)
        : (estQuotaVal != null ? `~${Number(estQuotaVal.toFixed(2))}%` : "—");
      let html = `<div class="tip-title"><span>${esc(formatFullTipTime(hoverTs))}</span><span class="tip-val">${pctTitleStr}</span></div>`;
      if (snapToPoint) {
        html += `<div class="tip-row"><span class="tip-name">${esc(rc.tipAnchor)}</span><span class="tip-val">${esc(rc.anchorLabel(nearest.anchor))}</span></div>`;
      } else if (nearest) {
        html += `<div class="tip-row"><span class="tip-name">${esc(rc.tipNearestSnap)}</span><span class="tip-val">${nearest.pct}% (${esc(formatFullTipTime(nearest.ts))})</span></div>`;
      }
      if (estQuotaVal != null) {
        const diffPart = hoverPct != null ? ` (${rc.tipEstDiff(estQuotaVal - hoverPct)})` : "";
        html += `<div class="tip-row"><span class="tip-name">${esc(rc.tipEstQuota)}</span><span class="tip-val">${Number(estQuotaVal.toFixed(2))}%${esc(diffPart)}</span></div>`;
      }
      if (fullQuotaVal != null) {
        html += `<div class="tip-row"><span class="tip-name">${esc(rc.tipFullQuota(active.window))}</span><span class="tip-val">~${esc(fmtFullDollar(fullQuotaVal))}</span></div>`;
      }
      if (cumCostVal != null) {
        html += `<div class="tip-row"><span class="tip-name">${esc(rc.tipCumCost)}</span><span class="tip-val">${esc(money(cumCostVal))}</span></div>`;
      }
      if (snapToPoint && nearest.dev) {
        html += `<div class="tip-row"><span class="tip-name">${esc(t().detail.device)}</span><span class="tip-val">${esc(nearest.dev)}</span></div>`;
      }
      if (hoveredEp) {
        const iv = hoveredEp.iv;
        const grade = iv.calibration || iv.status;
        const gradeLabel = grade === "confirmed" ? rc.statusConfirmed
          : grade === "calibrated" ? rc.statusCalibrated
            : grade === "partial" ? rc.statusPartial
              : grade === "active" ? rc.statusActive
                : grade === "unaccounted" ? rc.statusUnaccounted
                  : rc.statusMatched;
        html += `<div class="tip-sep"></div>`;
        html += `<div class="tip-row"><span class="tip-name">${esc(rc.colStatus)}</span><span class="tip-val">${esc(gradeLabel)}</span></div>`;
        html += `<div class="tip-row"><span class="tip-name">${esc(rc.colChange)}</span><span class="tip-val">-${iv.drop_pct}% (${esc(formatReconPctPair(iv))})</span></div>`;
        if (grade !== "unaccounted") {
          html += `<div class="tip-row"><span class="tip-name">${esc(rc.colUsage)}</span><span class="tip-val">${iv.requests} · ${esc(compact(iv.tokens))}</span></div>`;
          html += `<div class="tip-row"><span class="tip-name">${esc(rc.colCost)}</span><span class="tip-val">${esc(money(iv.cost))}${iv.cost_per_pct != null ? ` (~${esc(money(iv.cost_per_pct))}/1%)` : ""}</span></div>`;
          if (iv.cost_per_pct != null && Number(iv.cost_per_pct) > 0) {
            html += `<div class="tip-row"><span class="tip-name">${esc(rc.tipSegFullQuota(active.window))}</span><span class="tip-val">~${esc(fmtFullDollar(Number(iv.cost_per_pct) * 100))}</span></div>`;
          }
        }
      }
      showTooltip(html, clientX, clientY);
    };
    let reconHoverX = 0;
    let reconHoverY = 0;
    overlay.onmousemove = (ev) => {
      if (mainBrushDragging || brushActiveMode) return;
      reconHoverX = ev.clientX;
      reconHoverY = ev.clientY;
      if (reconHoverRafId) return;
      reconHoverRafId = requestAnimationFrame(() => {
        reconHoverRafId = 0;
        drawReconHover(reconHoverX, reconHoverY);
      });
    };
    overlay.onmouseleave = () => {
      if (reconHoverRafId) {
        cancelAnimationFrame(reconHoverRafId);
        reconHoverRafId = 0;
      }
      if (!mainBrushDragging) {
        octx.clearRect(0, 0, W, H);
        hideTooltip();
      }
    };
  }

  function renderSettingsTrafficSection() {
    const tr = t();
    const st = tr.settings;
    const tf = tr.traffic;
    const ds = state.driveSync || state.data?.drive_sync || {};
    const rawTraffic = ds.traffic || {};
    const waitingFirstTraffic = Boolean(rawTraffic.omitted && !lastValidTraffic && state.loading);
    const traffic = getEffectiveTraffic(ds);
    const totals = traffic.totals || {};
    const windows = traffic.windows || {};
    const storage = traffic.storage || {};
    const byKind = traffic.by_kind || {};
    const localShards = Array.isArray(traffic.local_shards) ? traffic.local_shards : [];
    const dailyAll = Array.isArray(traffic.daily) ? traffic.daily : [];
    const recentAll = Array.isArray(traffic.recent) ? traffic.recent : [];
    const peerDevices = Array.isArray(storage.peer_devices) ? storage.peer_devices : [];

    const syncInfo = describeDriveSyncStatus();
    const syncPillCls = syncInfo.kind === "ok" ? " ok" : syncInfo.kind === "warn" ? " warn" : "";
    const tipAttr = syncInfo.rawMessage ? ` title="${esc(syncInfo.rawMessage)}"` : "";
    const canSyncNow = Boolean(state.settings.drive_sync_enabled && ds.cli_available);
    const syncBtnHtml = adapter.syncDrive
      ? `<button class="primary-btn${state.driveSyncLoading ? " spinning" : ""}" type="button" data-action="sync-drive" ${state.driveSyncLoading || !canSyncNow ? "disabled" : ""}>${esc(state.driveSyncLoading ? st.driveSyncing : st.driveSyncNow)}</button>`
      : "";

    const localCloudBytes = Number(storage.local_cloud_bytes || 0);
    const peerCacheBytes = Number(storage.peer_cache_bytes || 0);
    const colonSep = state.lang === "zh" ? "：" : ": ";
    const legacyPeers = Array.isArray(ds.legacy_peers) ? ds.legacy_peers.filter(Boolean) : [];
    const heroHtml = `
      <div class="card traffic-hero-card">
        <div class="traffic-hero-top">
          <div class="traffic-hero-meta">
            <span class="settings-status-pill${syncPillCls}"${tipAttr}>${esc(syncInfo.badge)}</span>
            <span>${esc(tf.folderLabel)}${colonSep}<strong class="mono">${esc(ds.folder_name || state.settings.drive_sync_folder || "AntigravityGeminiUsage")}</strong></span>
            ${localCloudBytes > 0 ? `<span class="traffic-hero-sep">·</span><span class="num">${esc(tf.cloudLocal(formatBytes(localCloudBytes)))}</span>` : ""}
            ${peerCacheBytes > 0 ? `<span class="traffic-hero-sep">·</span><span class="num">${esc(tf.peerCache(formatBytes(peerCacheBytes), peerDevices.length))}</span>` : ""}
          </div>
          ${syncBtnHtml}
        </div>
        ${traffic.seeded_from_last_sync ? `<div class="traffic-hero-note">${esc(tf.seededNote)}</div>` : ""}
        ${legacyPeers.length > 0 ? `<div class="traffic-hero-note">${esc(tf.legacyPeersNote(legacyPeers))}</div>` : ""}
      </div>`;

    if (waitingFirstTraffic) {
      return `
        <div class="traffic-stack">
          ${heroHtml}
          <div class="skeleton-wrap">
            <div class="skel" style="height:98px"></div>
            <div class="skel" style="height:178px"></div>
          </div>
        </div>`;
    }

    if (rawTraffic.omitted && !lastValidTraffic && state.error) {
      return `
        <div class="traffic-stack">
          ${heroHtml}
          <div class="card traffic-empty-card">
            <div class="traffic-empty-title">${esc(tr.loadFailed)}</div>
            <div class="traffic-empty-desc">${esc(state.error)}</div>
            <div class="traffic-empty-actions">
              <button class="more-btn" type="button" data-action="refresh">${esc(tr.retry)}</button>
            </div>
          </div>
        </div>`;
    }

    const syncRuns = Number(totals.sync_runs || 0);
    if (syncRuns === 0 && localShards.length === 0) {
      return `
        <div class="traffic-stack">
          ${heroHtml}
          <div class="card traffic-empty-card">
            <div class="traffic-empty-title">${esc(tf.emptyTitle)}</div>
            <div class="traffic-empty-desc">${esc(tf.emptyDesc)}</div>
            <div class="traffic-empty-actions">
              <button class="more-btn" type="button" data-action="go-sync-settings">${esc(tf.goSyncConfig)}</button>
            </div>
          </div>
        </div>`;
    }

    // 1. 4-Card KPI Grid
    const wToday = windows.today || {};
    const w7 = windows.d7 || {};
    const w30 = windows.d30 || {};
    const upB = Number(totals.bytes_uploaded || 0);
    const upRawB = Number(totals.bytes_uploaded_raw || 0);
    const upSkipB = Number(totals.bytes_skipped_upload || 0);
    const dnB = Number(totals.bytes_downloaded || 0);
    const estMoB = Number(windows.est_monthly_up_b || 0);
    const compSaved = totals.compression_saved_pct;
    const dedupPct = totals.dedup_skip_pct;
    const bpr = totals.bytes_per_request;
    const apiTotal = Number(totals.api_calls || 0);
    const okRuns = Number(totals.ok_runs || 0);
    const failRuns = Number(totals.failed_runs || 0);
    const avgApiPerRun = syncRuns > 0 && apiTotal > 0 ? (apiTotal / syncRuns).toFixed(1).replace(/\.0$/, "") : null;

    const effMain = compSaved != null
      ? `${compSaved}%`
      : dedupPct != null
        ? `${dedupPct}%`
        : "—";
    const effSubParts = [];
    if (upRawB > 0) effSubParts.push(tf.kpiEfficiencyRaw(formatBytes(upRawB), formatBytes(upB)));
    else if (Number(storage.local_raw_bytes || 0) > 0) effSubParts.push(tf.kpiEfficiencyRaw(formatBytes(storage.local_raw_bytes), formatBytes(localCloudBytes)));
    if (bpr != null) effSubParts.push(tf.kpiEfficiencyBpr(bpr));
    const effSub = effSubParts.length ? effSubParts.join(" · ") : tf.kpiEfficiencyPending;
    const effFoot = (upSkipB > 0 || dedupPct != null)
      ? tf.kpiEfficiencySkip(formatBytes(upSkipB), dedupPct)
      : (effSubParts.length ? tf.kpiEfficiencyPending : "—");

    const kpiGridHtml = `
      <div class="traffic-kpi-grid">
        <div class="card traffic-kpi-card">
          <div class="traffic-kpi-label">${esc(tf.kpiUploaded)}</div>
          <div class="traffic-kpi-val accent num">${esc(formatBytes(upB))}</div>
          <div class="traffic-kpi-sub num">${esc(tf.kpiUploadedSub(formatBytes(wToday.up_b || 0), formatBytes(w7.up_b || 0), formatBytes(w30.up_b || 0)))}</div>
          <div class="traffic-kpi-foot num">${esc(tf.kpiUploadedFoot(estMoB > 0 ? formatBytes(estMoB) : "", Number(totals.upload_files || 0), syncRuns))}</div>
        </div>
        <div class="card traffic-kpi-card">
          <div class="traffic-kpi-label">${esc(tf.kpiDownloaded)}</div>
          <div class="traffic-kpi-val num">${esc(formatBytes(dnB))}</div>
          <div class="traffic-kpi-sub num">${esc(tf.kpiDownloadedSub(Number(totals.download_files || 0), Number(totals.skipped_download_files || 0)))}</div>
          <div class="traffic-kpi-foot num">${esc(tf.kpiDownloadedFoot(formatBytes(peerCacheBytes), peerDevices.length))}</div>
        </div>
        <div class="card traffic-kpi-card">
          <div class="traffic-kpi-label">${esc(tf.kpiEfficiency)}</div>
          <div class="traffic-kpi-val green num">${esc(effMain)}</div>
          <div class="traffic-kpi-sub num">${esc(effSub)}</div>
          <div class="traffic-kpi-foot num">${esc(effFoot)}</div>
        </div>
        <div class="card traffic-kpi-card">
          <div class="traffic-kpi-label">${esc(tf.kpiApi)}</div>
          <div class="traffic-kpi-val num">${esc(tf.kpiApiVal(apiTotal))}</div>
          <div class="traffic-kpi-sub num">${esc(tf.kpiApiSub(okRuns, syncRuns, failRuns))}</div>
          <div class="traffic-kpi-foot num">${esc(tf.kpiApiFoot(Number(w7.api_calls || 0), avgApiPerRun))}</div>
        </div>
      </div>`;

    // 2. Daily Traffic Bar Chart (14d or 30d)
    const daysCount = state.trafficDays === 30 ? 30 : 14;
    const dailySlice = dailyAll.slice(-daysCount);
    const maxDayBytes = dailySlice.reduce((mx, d) => Math.max(mx, Number(d.up_b || 0) + Number(d.dn_b || 0)), 0);
    const barsHtml = dailySlice.map((d, idx) => {
      const up = Number(d.up_b || 0);
      const dn = Number(d.dn_b || 0);
      const tot = up + dn;
      const ariaLbl = `${d.day}: ${tf.legendUpload} ${formatBytes(up)}, ${tf.legendDownload} ${formatBytes(dn)}`;
      if (tot <= 0 || maxDayBytes <= 0) {
        return `<div class="traffic-bar-col" data-traffic-bar="${idx}" tabindex="0" role="button" aria-label="${esc(ariaLbl)}"><div class="traffic-bar-zero"></div></div>`;
      }
      const totalH = Math.max(4, Math.min(98, Math.round((tot / maxDayBytes) * 98)));
      let upH = 0;
      let dnH = 0;
      if (up > 0 && dn > 0) {
        upH = Math.max(2, Math.min(totalH - 2, Math.round((up / tot) * totalH)));
        dnH = Math.max(2, totalH - upH);
      } else if (up > 0) {
        upH = totalH;
      } else {
        dnH = totalH;
      }
      return `
        <div class="traffic-bar-col" data-traffic-bar="${idx}" tabindex="0" role="button" aria-label="${esc(ariaLbl)}">
          <div class="traffic-bar-stack">
            ${dnH > 0 ? `<div class="traffic-bar-seg dn" style="height:${dnH}%"></div>` : ""}
            ${upH > 0 ? `<div class="traffic-bar-seg up" style="height:${upH}%"></div>` : ""}
          </div>
        </div>`;
    }).join("");
    const firstDay = dailySlice[0]?.day?.slice(5) || "";
    const midDay = dailySlice.length >= 3 ? (dailySlice[Math.floor(dailySlice.length / 2)]?.day?.slice(5) || "") : "";
    const lastDay = dailySlice.length >= 2 ? (dailySlice[dailySlice.length - 1]?.day?.slice(5) || "") : "";
    const chartBodyHtml = dailySlice.length === 0
      ? `<div class="traffic-chart-body"><div style="text-align:center;color:var(--text-muted);padding:24px 8px;font-size:12px">${esc(tf.chartEmpty)}</div></div>`
      : `<div class="traffic-chart-body">
          <div class="traffic-bars-wrap">${barsHtml}</div>
          <div class="traffic-axis-row num">
            <span>${esc(firstDay)}</span>
            ${midDay ? `<span>${esc(midDay)}</span>` : ""}
            ${lastDay ? `<span>${esc(lastDay)}</span>` : ""}
          </div>
        </div>`;

    const chartCardHtml = `
      <div class="card settings-card">
        <div class="traffic-section-head">
          <div class="traffic-section-title">
            <span>${esc(tf.chartTitle)}</span>
            ${maxDayBytes > 0 ? `<span class="traffic-section-meta num">Max ${esc(formatBytes(maxDayBytes))}</span>` : ""}
          </div>
          <div class="traffic-section-right">
            <div class="traffic-legend">
              <span class="traffic-legend-item"><span class="traffic-dot up"></span>${esc(tf.legendUpload)}</span>
              <span class="traffic-legend-item"><span class="traffic-dot dn"></span>${esc(tf.legendDownload)}</span>
            </div>
            <div class="seg" role="radiogroup" aria-label="${esc(tf.chartTitle)}">
              <button class="seg-btn${daysCount === 14 ? " active" : ""}" type="button" role="radio" aria-checked="${daysCount === 14}" data-traffic-days="14">${esc(tf.chartDays(14))}</button>
              <button class="seg-btn${daysCount === 30 ? " active" : ""}" type="button" role="radio" aria-checked="${daysCount === 30}" data-traffic-days="30">${esc(tf.chartDays(30))}</button>
            </div>
          </div>
        </div>
        ${chartBodyHtml}
      </div>`;

    // 3. Local Shards & Compression Efficiency Card
    const kindMeta = [
      { key: "usage", label: tf.kindUsage, cls: "usage", dot: "up" },
      { key: "quota", label: tf.kindQuota, cls: "quota", dot: "quota" },
      { key: "manifest", label: tf.kindManifest, cls: "manifest", dot: "manifest" },
    ];
    const compDen = kindMeta.reduce((s, km) => s + Number(byKind[km.key]?.gz_bytes || 0), 0);
    const compSegsHtml = compDen > 0
      ? kindMeta
          .filter((km) => Number(byKind[km.key]?.gz_bytes || 0) > 0)
          .map((km) => {
            const pct = Math.max(1, (Number(byKind[km.key].gz_bytes) / compDen) * 100);
            return `<div class="traffic-comp-seg ${km.cls}" style="width:${pct.toFixed(2)}%"></div>`;
          })
          .join("")
      : "";
    const compLegendHtml = kindMeta
      .filter((km) => Number(byKind[km.key]?.files || 0) > 0)
      .map((km) => {
        const b = byKind[km.key];
        const gz = Number(b.gz_bytes || 0);
        const pct = compDen > 0 ? Math.round((gz / compDen) * 100) : 0;
        return `<span class="traffic-legend-item num"><span class="traffic-dot ${km.dot}"></span>${esc(km.label)} ${gz > 0 ? `${esc(formatBytes(gz))} (${pct}%)` : `${b.files}`}</span>`;
      })
      .join("");

    const fmtTsShort = (tsSec) => {
      if (!tsSec) return "—";
      const d = new Date(tsSec * 1000);
      if (Number.isNaN(d.getTime())) return "—";
      const pad2 = (x) => String(x).padStart(2, "0");
      return `${pad2(d.getMonth() + 1)}-${pad2(d.getDate())} ${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
    };

    const visibleShards = state.trafficShardsExpanded ? localShards : localShards.slice(0, 10);
    const shardRowsHtml = visibleShards.length
      ? visibleShards.map((sh) => {
          const kindLabel = sh.kind === "usage"
            ? `${tf.kindUsage}${sh.month ? ` ${sh.month}` : ""}`
            : sh.kind === "quota"
              ? tf.kindQuota
              : sh.kind === "manifest"
                ? tf.kindManifest
                : tf.kindOther;
          const badgeCls = sh.kind === "usage" || sh.kind === "quota" || sh.kind === "manifest" ? sh.kind : "usage";
          const savedPct = sh.saved_pct ?? 0;
          const sizeHtml = sh.gz_bytes > 0
            ? (sh.raw_bytes > sh.gz_bytes
              ? `<span class="num">${esc(formatBytes(sh.raw_bytes))} → <strong>${esc(formatBytes(sh.gz_bytes))}</strong></span><span class="traffic-save-pill num">-${savedPct}%</span>`
              : `<strong class="num">${esc(formatBytes(sh.gz_bytes))}</strong>`)
            : "—";
          const cumHtml = sh.upload_count > 0
            ? `<span class="num">${esc(formatBytes(sh.total_uploaded_bytes))} (${sh.upload_count}×)</span>`
            : "—";
          return `
            <tr>
              <td><span class="traffic-kind-badge ${badgeCls}">${esc(kindLabel)}</span><span class="mono" style="font-size:11px;color:var(--text-muted)">${esc(sh.name)}</span></td>
              <td class="r num">${sh.items > 0 ? esc(Number(sh.items).toLocaleString()) : "—"}</td>
              <td class="r">${sizeHtml}</td>
              <td class="r num">${sh.bytes_per_item != null ? `${sh.bytes_per_item} B` : "—"}</td>
              <td class="r">${cumHtml}</td>
              <td class="r num" style="color:var(--text-muted)">${esc(fmtTsShort(sh.last_uploaded_at))}</td>
            </tr>`;
        }).join("")
      : `<tr><td colspan="6" style="text-align:center;color:var(--text-muted);padding:16px">${esc(tf.shardsEmpty)}</td></tr>`;

    const peerStripHtml = peerDevices.length > 0
      ? `
        <div class="traffic-peer-strip">
          <span>${esc(tf.peerStripLabel)}</span>
          ${peerDevices.map((pd) => `<span class="traffic-peer-chip"><strong>${esc(pd.device_name || pd.device_id)}</strong><span class="num" style="color:var(--text-muted)">${esc(tf.peerChipMeta(pd.files || 0, formatBytes(pd.bytes || 0)))}</span></span>`).join("")}
        </div>`
      : "";

    const shardsFootHtml = localShards.length > 10
      ? `<div class="traffic-log-foot"><button class="more-btn" type="button" data-action="toggle-traffic-shards">${esc(state.trafficShardsExpanded ? tf.collapseShards : tf.showAllShards(localShards.length))}</button></div>`
      : "";

    const shardsCardHtml = `
      <div class="card settings-card">
        <div class="traffic-section-head">
          <div class="traffic-section-title">
            <span>${esc(tf.shardsTitle)}</span>
            <span class="traffic-section-meta num">${esc(tf.shardsMeta(localShards.length, formatBytes(localCloudBytes)))}</span>
          </div>
        </div>
        ${compSegsHtml ? `<div class="traffic-comp-wrap"><div class="traffic-comp-bar">${compSegsHtml}</div><div class="traffic-comp-legend">${compLegendHtml}</div></div>` : ""}
        <div class="traffic-table-wrap">
          <table class="traffic-table">
            <thead>
              <tr>
                <th>${esc(tf.colShard)}</th>
                <th class="r">${esc(tf.colItems)}</th>
                <th class="r">${esc(tf.colSize)}</th>
                <th class="r">${esc(tf.colPerItem)}</th>
                <th class="r">${esc(tf.colCumUpload)}</th>
                <th class="r">${esc(tf.colLastUpload)}</th>
              </tr>
            </thead>
            <tbody>${shardRowsHtml}</tbody>
          </table>
        </div>
        ${shardsFootHtml}
        ${peerStripHtml}
      </div>`;

    // 4. Recent Sync Activity Log
    const visibleLog = state.trafficLogExpanded ? recentAll : recentAll.slice(0, 10);
    const fmtLogStatus = (ev) => {
      if (ev.status === "ok") return `<span class="traffic-status-pill ok">${esc(tf.stOk)}</span>`;
      const label = ev.status === "rate_limited"
        ? tf.stRate
        : ev.status === "auth_required"
          ? tf.stAuth
          : ev.reason === "network_error"
            ? tf.stNet
            : tf.stFail;
      return `<span class="traffic-status-pill err">${esc(label)}</span>`;
    };
    const fmtLogTime = (ev) => {
      const ts = Number(ev.ts || 0);
      if (!ts) return "—";
      const d = new Date(ts * 1000);
      if (Number.isNaN(d.getTime())) return "—";
      const pad2 = (x) => String(x).padStart(2, "0");
      return `${pad2(d.getMonth() + 1)}-${pad2(d.getDate())} ${pad2(d.getHours())}:${pad2(d.getMinutes())}:${pad2(d.getSeconds())}`;
    };
    const logRowsHtml = visibleLog.length
      ? visibleLog.map((ev) => {
          const files = Array.isArray(ev.files) ? ev.files : [];
          let detailHtml = "";
          if (files.length > 0) {
            const omittedCount = Number(ev.files_omitted || Math.max(0, Number(ev.up_n || 0) - files.length));
            detailHtml = files.map((f) => {
              const sz = formatBytes(f.b || 0);
              const tag = f.k === "usage"
                ? tf.fileUsageTag(f.m, sz)
                : f.k === "quota"
                  ? tf.fileQuotaTag(sz)
                  : f.k === "manifest"
                    ? tf.fileManifestTag(sz)
                    : `${tf.kindOther} ${sz}`;
              return `<span class="traffic-file-tag num">${esc(tag)}</span>`;
            }).join("") + (omittedCount > 0 ? `<span class="traffic-file-tag num">+${omittedCount}</span>` : "");
          } else if (ev.up_n === 0 && ev.up_skip_n > 0) {
            detailHtml = `<span style="color:var(--text-subtle);font-size:11px">${esc(tf.upSkippedAll(ev.up_skip_n))}</span>`;
          } else {
            detailHtml = `<span style="color:var(--text-subtle)">—</span>`;
          }
          const durText = ev.dur_ms > 0
            ? (ev.dur_ms >= 1000 ? `${(ev.dur_ms / 1000).toFixed(1)}s` : `${ev.dur_ms}ms`)
            : "—";
          const apiText = ev.api_calls > 0 ? `${ev.api_calls}` : "—";
          const upCell = ev.up_b > 0
            ? `<strong class="num">${esc(formatBytes(ev.up_b))}</strong>${ev.up_skip_n > 0 ? ` <span style="color:var(--text-subtle);font-size:10.5px">${esc(tf.upSkipTag(ev.up_skip_n))}</span>` : ""}`
            : `<span class="num" style="color:var(--text-muted)">0 B</span>`;
          const dnCell = ev.dn_b > 0
            ? `<span class="num">${esc(formatBytes(ev.dn_b))}</span>`
            : `<span class="num" style="color:var(--text-subtle)">0 B</span>`;
          return `
            <tr>
              <td class="num" style="color:var(--text-muted)">${esc(fmtLogTime(ev))}</td>
              <td>${esc(ev.trigger === "manual" ? tf.trigManual : tf.trigAuto)}</td>
              <td>${fmtLogStatus(ev)}</td>
              <td class="r">${upCell}</td>
              <td class="r">${dnCell}</td>
              <td class="r num" style="color:var(--text-muted)">${esc(durText)} · ${esc(apiText)}</td>
              <td><div class="traffic-files-cell">${detailHtml}</div></td>
            </tr>`;
        }).join("")
      : `<tr><td colspan="7" style="text-align:center;color:var(--text-muted);padding:18px">${esc(tf.logEmpty)}</td></tr>`;

    const logFootHtml = recentAll.length > 10
      ? `<div class="traffic-log-foot"><button class="more-btn" type="button" data-action="toggle-traffic-log">${esc(state.trafficLogExpanded ? tf.collapseLog : tf.showAllLog(recentAll.length))}</button></div>`
      : "";

    const logCardHtml = `
      <div class="card settings-card">
        <div class="traffic-section-head">
          <div class="traffic-section-title">
            <span>${esc(tf.logTitle)}</span>
            <span class="traffic-section-meta num">${esc(tf.logMeta(recentAll.length))}</span>
          </div>
        </div>
        <div class="traffic-table-wrap">
          <table class="traffic-table">
            <thead>
              <tr>
                <th>${esc(tf.colTime)}</th>
                <th>${esc(tf.colTrigger)}</th>
                <th>${esc(tf.colStatus)}</th>
                <th class="r">${esc(tf.colUp)}</th>
                <th class="r">${esc(tf.colDn)}</th>
                <th class="r">${esc(tf.colCostApi)}</th>
                <th>${esc(tf.colDetail)}</th>
              </tr>
            </thead>
            <tbody>${logRowsHtml}</tbody>
          </table>
        </div>
        ${logFootHtml}
      </div>`;

    return `
      <div class="traffic-stack">
        ${heroHtml}
        ${kpiGridHtml}
        ${chartCardHtml}
        ${shardsCardHtml}
        ${logCardHtml}
      </div>`;
  }

  function renderSettingsSection() {
    const tr = t();
    const st = tr.settings;
    const cfg = state.settings;
    const subTab = ["display", "sync", "traffic", "charts", "about"].includes(state.settingsSubTab)
      ? state.settingsSubTab
      : "display";
    const ds = state.driveSync || state.data?.drive_sync || {};
    const cumUpBytes = Number(ds.traffic?.totals?.bytes_uploaded || 0);

    const saveBadgeHtml = `<span id="settings-save-badge">${buildSettingsSaveBadgeInnerHtml()}</span>`;

    const showResetBtn = subTab === "display" || subTab === "sync" || subTab === "charts";
    const subnavHtml = `
      <div class="settings-subnav-row">
        <div class="settings-subnav" role="tablist" aria-label="${esc(st.title)}">
          <button class="settings-subtab${subTab === "display" ? " active" : ""}" type="button" role="tab" aria-selected="${subTab === "display"}" data-settings-subtab="display">${esc(st.subTabDisplay)}</button>
          <button class="settings-subtab${subTab === "sync" ? " active" : ""}" type="button" role="tab" aria-selected="${subTab === "sync"}" data-settings-subtab="sync">${esc(st.subTabSync)}</button>
          <button class="settings-subtab${subTab === "traffic" ? " active" : ""}" type="button" role="tab" aria-selected="${subTab === "traffic"}" data-settings-subtab="traffic">${esc(st.subTabTraffic)}${cumUpBytes > 0 ? `<span class="settings-subtab-pill num">${esc(formatBytes(cumUpBytes))}</span>` : ""}</button>
          <button class="settings-subtab${subTab === "charts" ? " active" : ""}" type="button" role="tab" aria-selected="${subTab === "charts"}" data-settings-subtab="charts">${esc(st.subTabCharts)}</button>
          <button class="settings-subtab${subTab === "about" ? " active" : ""}" type="button" role="tab" aria-selected="${subTab === "about"}" data-settings-subtab="about">${esc(st.subTabAbout)}</button>
        </div>
      </div>`;

    let panelHtml = "";
    if (subTab === "display") {
      const previewSamples = [
        { model: "gemini-4-hydrogen", effort: "xhigh" },
        { model: "gemini-4-neon", effort: "high" },
        { model: "gemini-4-helium", effort: "medium" },
        { model: "gemini-4-argon", effort: "low" },
      ];
      const previewCellsHtml = previewSamples
        .map((sample) => `<div class="preview-sample-row">${renderRequestModelCell(sample)}</div>`)
        .join("");

      const periodicLegendHtml = FEATURED_ELEMENTS
        .map(
          (el) => `
            <div class="periodic-legend-item" title="${esc(`gemini-4-${el.key}`)}">
              ${renderElementTile(el, { size: "md", title: `#${el.num} ${el.name} (gemini-4-${el.key})` })}
              <span class="periodic-legend-name">${esc(el.name)}</span>
            </div>`
        )
        .join("");

      panelHtml = `
        <div class="card settings-card">
          <div class="settings-card-head">${esc(st.secDisplay)}</div>
          <div class="settings-row settings-row-stack">
            <div class="settings-row-top">
              <div class="settings-row-info">
                <div class="settings-row-label">${esc(st.modelDisplayLabel)}</div>
                <div class="settings-row-desc">${esc(st.modelDisplayDesc)}</div>
              </div>
              <div class="seg" role="radiogroup" aria-label="${esc(st.modelDisplayLabel)}">
                <button class="seg-btn${cfg.model_display === "element" ? " active" : ""}" type="button" role="radio" aria-checked="${cfg.model_display === "element"}" data-setting="model_display" data-value="element">${esc(st.modelDisplayElement)}</button>
                <button class="seg-btn${cfg.model_display === "element_name" ? " active" : ""}" type="button" role="radio" aria-checked="${cfg.model_display === "element_name"}" data-setting="model_display" data-value="element_name">${esc(st.modelDisplayBoth)}</button>
                <button class="seg-btn${cfg.model_display === "text" ? " active" : ""}" type="button" role="radio" aria-checked="${cfg.model_display === "text"}" data-setting="model_display" data-value="text">${esc(st.modelDisplayText)}</button>
              </div>
            </div>
            <div class="model-preview-box">
              <div class="preview-col">
                <div class="preview-col-label">${esc(st.previewRowLabel)}</div>
                <div class="preview-sample-list">${previewCellsHtml}</div>
              </div>
              <div class="preview-col">
                <div class="preview-col-label">${esc(st.previewTableLabel)}</div>
                <div class="periodic-legend-grid">${periodicLegendHtml}</div>
              </div>
            </div>
          </div>

          <div class="settings-row">
            <div class="settings-row-info">
              <div class="settings-row-label">${esc(st.langLabel)}</div>
              <div class="settings-row-desc">${esc(st.langDesc)}</div>
            </div>
            <div class="seg" role="radiogroup" aria-label="${esc(st.langLabel)}">
              <button class="seg-btn${cfg.lang === "auto" ? " active" : ""}" type="button" role="radio" aria-checked="${cfg.lang === "auto"}" data-setting="lang" data-value="auto">${esc(st.langAuto)}</button>
              <button class="seg-btn${cfg.lang === "zh" ? " active" : ""}" type="button" role="radio" aria-checked="${cfg.lang === "zh"}" data-setting="lang" data-value="zh">${esc(st.langZh)}</button>
              <button class="seg-btn${cfg.lang === "en" ? " active" : ""}" type="button" role="radio" aria-checked="${cfg.lang === "en"}" data-setting="lang" data-value="en">${esc(st.langEn)}</button>
            </div>
          </div>

          <div class="settings-row">
            <div class="settings-row-info">
              <div class="settings-row-label">${esc(st.defaultPeriodLabel)}</div>
              <div class="settings-row-desc">${esc(st.defaultPeriodDesc)}</div>
            </div>
            <div class="seg" role="radiogroup" aria-label="${esc(st.defaultPeriodLabel)}">
              ${["1h", "today", "7d", "30d", "all"]
                .map((p) => `<button class="seg-btn${cfg.default_period === p ? " active" : ""}" type="button" role="radio" aria-checked="${cfg.default_period === p}" data-setting="default_period" data-value="${p}">${esc(tr.periods[p])}</button>`)
                .join("")}
            </div>
          </div>

          <div class="settings-row">
            <div class="settings-row-info">
              <div class="settings-row-label">${esc(st.rowsPerPageLabel)}</div>
              <div class="settings-row-desc">${esc(st.rowsPerPageDesc)}</div>
            </div>
            <div class="rows-setting-control">
              <div class="seg" role="radiogroup" aria-label="${esc(st.rowsPerPageLabel)}">
                ${[15, 25, 50, 100]
                  .map((n) => `<button class="seg-btn${cfg.rows_per_page === n ? " active" : ""}" type="button" role="radio" aria-checked="${cfg.rows_per_page === n}" data-setting="rows_per_page" data-value="${n}">${n}</button>`)
                  .join("")}
              </div>
              <label class="num-input-wrap">
                <input class="num-setting-input" id="setting-rows-per-page" type="number" min="1" max="500" step="1" value="${cfg.rows_per_page}" aria-label="${esc(st.rowsPerPageLabel)}" />
                <span class="num-input-unit">${esc(st.rowsSuffix)}</span>
              </label>
            </div>
          </div>

          <div class="settings-row">
            <div class="settings-row-info">
              <div class="settings-row-label">${esc(st.autoRefreshLabel)}</div>
              <div class="settings-row-desc">${esc(st.autoRefreshDesc)}</div>
            </div>
            <div class="seg" role="radiogroup" aria-label="${esc(st.autoRefreshLabel)}">
              ${[0, 5, 10, 30]
                .map((s) => `<button class="seg-btn${cfg.auto_refresh_sec === s ? " active" : ""}" type="button" role="radio" aria-checked="${cfg.auto_refresh_sec === s}" data-setting="auto_refresh_sec" data-value="${s}">${esc(s === 0 ? st.autoRefreshOff : st.autoRefreshSec(s))}</button>`)
                .join("")}
            </div>
          </div>

          <div class="settings-row">
            <div class="settings-row-info">
              <div class="settings-row-label">${esc(st.serverQuotaLabel)}</div>
              <div class="settings-row-desc">${esc(st.serverQuotaDesc)}</div>
              ${renderSettingsQuotaStatus()}
            </div>
            <button
              class="toggle-switch${cfg.show_server_quota ? " on" : ""}"
              type="button"
              role="switch"
              aria-checked="${cfg.show_server_quota ? "true" : "false"}"
              aria-label="${esc(st.serverQuotaLabel)}"
              data-setting-toggle="show_server_quota"
            >
              <span class="toggle-knob"></span>
            </button>
          </div>
        </div>`;
    } else if (subTab === "sync") {
      panelHtml = `
        <div class="card settings-card">
          <div class="settings-card-head">${esc(st.secSync)}</div>
          <div class="settings-row">
            <div class="settings-row-info">
              <div class="settings-row-label">${esc(st.deviceNameLabel)}</div>
              <div class="settings-row-desc">${esc(st.deviceNameDesc)}${state.data?.local_device_id ? ` · <span class="mono">${esc(st.deviceIdTag(state.data.local_device_id))}</span>` : ""}</div>
            </div>
            <input
              class="text-setting-input"
              id="setting-device-name"
              type="text"
              maxlength="48"
              value="${esc(cfg.device_name || "")}"
              placeholder="${esc(state.data?.local_device_name || "MacBook")}"
              aria-label="${esc(st.deviceNameLabel)}"
            />
          </div>

          <div class="settings-row">
            <div class="settings-row-info">
              <div class="settings-row-label">${esc(st.quotaRefreshLabel)}</div>
              <div class="settings-row-desc">${esc(st.quotaRefreshDesc)}</div>
            </div>
            <div class="seg" role="radiogroup" aria-label="${esc(st.quotaRefreshLabel)}">
              ${[300, 600, 900]
                .map((s) => `<button class="seg-btn${(cfg.quota_refresh_sec || 300) === s ? " active" : ""}" type="button" role="radio" aria-checked="${(cfg.quota_refresh_sec || 300) === s}" data-setting="quota_refresh_sec" data-value="${s}">${esc(st.quotaMin(s / 60))}</button>`)
                .join("")}
            </div>
          </div>

          <div class="settings-row">
            <div class="settings-row-info">
              <div class="settings-row-label">${esc(st.reconcileSettleLabel)}</div>
              <div class="settings-row-desc">${esc(st.reconcileSettleDesc)}</div>
            </div>
            <div class="seg" role="radiogroup" aria-label="${esc(st.reconcileSettleLabel)}">
              ${[180, 300, 600, 900, 1800]
                .map((s) => `<button class="seg-btn${(cfg.reconcile_settle_sec || 600) === s ? " active" : ""}" type="button" role="radio" aria-checked="${(cfg.reconcile_settle_sec || 600) === s}" data-setting="reconcile_settle_sec" data-value="${s}">${esc(st.quotaMin(s / 60))}</button>`)
                .join("")}
            </div>
          </div>

          <div class="settings-row">
            <div class="settings-row-info">
              <div class="settings-row-label">${esc(st.driveSyncLabel)}</div>
              <div class="settings-row-desc">${esc(st.driveSyncDesc)}</div>
              ${renderSettingsDriveStatus()}
            </div>
            <div class="sync-setting-actions">
              ${adapter.syncDrive ? `<button class="more-btn${state.driveSyncLoading ? " spinning" : ""}" type="button" data-action="sync-drive" ${state.driveSyncLoading || !cfg.drive_sync_enabled || !ds.cli_available ? "disabled" : ""}>${esc(state.driveSyncLoading ? st.driveSyncing : st.driveSyncNow)}</button>` : ""}
              <button
                class="toggle-switch${cfg.drive_sync_enabled ? " on" : ""}"
                type="button"
                role="switch"
                aria-checked="${cfg.drive_sync_enabled ? "true" : "false"}"
                aria-label="${esc(st.driveSyncLabel)}"
                data-setting-toggle="drive_sync_enabled"
              >
                <span class="toggle-knob"></span>
              </button>
            </div>
          </div>

          <div class="settings-row">
            <div class="settings-row-info">
              <div class="settings-row-label">${esc(st.driveFolderLabel)}</div>
              <div class="settings-row-desc">${esc(st.driveFolderDesc)}</div>
            </div>
            <input
              class="text-setting-input"
              id="setting-drive-folder"
              type="text"
              maxlength="64"
              value="${esc(cfg.drive_sync_folder || "AntigravityGeminiUsage")}"
              placeholder="AntigravityGeminiUsage"
              aria-label="${esc(st.driveFolderLabel)}"
            />
          </div>

          <div class="settings-row">
            <div class="settings-row-info">
              <div class="settings-row-label">${esc(st.driveIntervalLabel)}</div>
              <div class="settings-row-desc">${esc(st.driveIntervalDesc)}</div>
            </div>
            <div class="seg" role="radiogroup" aria-label="${esc(st.driveIntervalLabel)}">
              ${[0, 300, 600, 1800]
                .map((s) => `<button class="seg-btn${(cfg.drive_sync_interval_sec ?? 600) === s ? " active" : ""}" type="button" role="radio" aria-checked="${(cfg.drive_sync_interval_sec ?? 600) === s}" data-setting="drive_sync_interval_sec" data-value="${s}">${esc(s === 0 ? st.driveIntervalManual : st.quotaMin(s / 60))}</button>`)
                .join("")}
            </div>
          </div>
        </div>`;
    } else if (subTab === "traffic") {
      panelHtml = renderSettingsTrafficSection();
    } else if (subTab === "charts") {
      panelHtml = `
        <div class="card settings-card">
          <div class="settings-card-head">${esc(st.secCharts)}</div>
          <div class="settings-row">
            <div class="settings-row-info">
              <div class="settings-row-label">${esc(st.defaultXScaleLabel)}</div>
              <div class="settings-row-desc">${esc(st.defaultXScaleDesc)}</div>
            </div>
            <div class="seg" role="radiogroup" aria-label="${esc(st.defaultXScaleLabel)}">
              <button class="seg-btn${cfg.default_x_scale === "active" ? " active" : ""}" type="button" role="radio" aria-checked="${cfg.default_x_scale === "active"}" data-setting="default_x_scale" data-value="active">${esc(tr.scaleActive)}</button>
              <button class="seg-btn${cfg.default_x_scale === "linear" ? " active" : ""}" type="button" role="radio" aria-checked="${cfg.default_x_scale === "linear"}" data-setting="default_x_scale" data-value="linear">${esc(tr.scaleLinear)}</button>
            </div>
          </div>

          <div class="settings-row">
            <div class="settings-row-info">
              <div class="settings-row-label">${esc(st.defaultAdditiveLabel)}</div>
              <div class="settings-row-desc">${esc(st.defaultAdditiveDesc)}</div>
            </div>
            <div class="seg" role="radiogroup" aria-label="${esc(st.defaultAdditiveLabel)}">
              <button class="seg-btn${cfg.default_additive_mode === "cumulative" ? " active" : ""}" type="button" role="radio" aria-checked="${cfg.default_additive_mode === "cumulative"}" data-setting="default_additive_mode" data-value="cumulative">${esc(st.additiveCum)}</button>
              <button class="seg-btn${cfg.default_additive_mode === "per_call" ? " active" : ""}" type="button" role="radio" aria-checked="${cfg.default_additive_mode === "per_call"}" data-setting="default_additive_mode" data-value="per_call">${esc(st.additivePerCall)}</button>
            </div>
          </div>

          <div class="settings-row">
            <div class="settings-row-info">
              <div class="settings-row-label">${esc(st.semanticColorsLabel)}</div>
              <div class="settings-row-desc">${esc(st.semanticColorsDesc)}</div>
            </div>
            <button
              class="toggle-switch${cfg.semantic_colors ? " on" : ""}"
              type="button"
              role="switch"
              aria-checked="${cfg.semantic_colors ? "true" : "false"}"
              aria-label="${esc(st.semanticColorsLabel)}"
              data-setting-toggle="semantic_colors"
            >
              <span class="toggle-knob"></span>
            </button>
          </div>
        </div>`;
    } else {
      panelHtml = `
        <div class="card settings-card">
          <div class="settings-card-head">${esc(st.secAbout)}</div>
          <div class="settings-about-grid">
            <div class="about-item">
              <div class="about-item-title">${esc(st.aboutReadTitle)}</div>
              <div class="about-item-desc">${esc(st.aboutReadDesc)}</div>
            </div>
            <div class="about-item">
              <div class="about-item-title">${esc(st.aboutSpeedTitle)}</div>
              <div class="about-item-desc">${esc(st.aboutSpeedDesc)}</div>
            </div>
            <div class="about-item">
              <div class="about-item-title">${esc(st.aboutCostTitle)}</div>
              <div class="about-item-desc">${esc(st.aboutCostDesc)}</div>
            </div>
            <div class="about-item">
              <div class="about-item-title">${esc(st.aboutConfigTitle)}</div>
              <div class="about-item-desc mono">${esc(st.aboutConfigDesc)}</div>
            </div>
          </div>
        </div>`;
    }

    return `
      <section class="settings-page">
        <div class="settings-header">
          <div class="settings-header-text">
            <h2 class="settings-title">${esc(st.title)}</h2>
            <p class="settings-subtitle">${esc(st.subtitle)}</p>
          </div>
          <div class="settings-header-actions">
            ${saveBadgeHtml}
            ${showResetBtn ? `<button class="more-btn" data-action="reset-settings">${esc(st.reset)}</button>` : ""}
          </div>
        </div>
        ${subnavHtml}
        ${panelHtml}
      </section>`;
  }

  function renderCustomRangeBar(data) {
    if (!state.rangeOpen || state.activeTab === "settings" || state.activeTab === "reconcile") return "";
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
    if (destroyed) return;
    cancelPendingChartWork({ abortDrag: true });
    hideTooltip();
    searchComposing = false;
    pendingSearchRender = false;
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
    const periodTabs = ["1h", "today", "7d", "30d", "all"]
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
    const searchSelEnd = activeSearchFocused ? document.activeElement.selectionEnd : null;
    const prevSubnavEl = mount.querySelector(".settings-subnav-row");
    const prevSubnavScrollLeft = prevSubnavEl ? prevSubnavEl.scrollLeft : 0;
    const reqTotalCount = data.requests_total ?? (data.totals && data.totals.requests) ?? 0;
    const devices = data.devices || [];
    const hasMultiDevices = devices.length > 1;
    const effReconForBadge = getEffectiveReconcile(data);
    const suppressStaleBadge = Boolean(reconcileStale && data.reconciliation && data.reconciliation.omitted);
    const unaccTotal = suppressStaleBadge
      ? 0
      : ((effReconForBadge && (effReconForBadge.unaccounted_episodes_total ?? effReconForBadge.unaccounted_total)) || 0);

    const pageBodyHtml = state.activeTab === "settings"
      ? renderSettingsSection()
      : state.activeTab === "reconcile"
        ? renderReconcileSection(data)
        : state.activeTab === "requests"
          ? renderRequestsSection(data)
          : `${renderOverviewBento(data)}${renderAnalyticsCard(data)}`;

    const showDevicePicker = hasMultiDevices && (state.activeTab === "overview" || state.activeTab === "requests");
    let activeDeviceLabel = tr.allDevices(devices.length);
    if (state.device === "local") {
      activeDeviceLabel = data.local_device_name || tr.reconcile.localTag;
    } else if (state.device && state.device !== "all") {
      const matchedDev = devices.find((d) => d.device_id === state.device);
      activeDeviceLabel = matchedDev ? (matchedDev.device_name || matchedDev.device_id) : state.device;
    }
    const devicePillHtml = showDevicePicker
      ? `<span class="device-pill-wrap${state.device === "local" ? " is-local" : " is-multi"}" title="${esc(`${tr.detail.device}: ${activeDeviceLabel}`)}">
           <span class="local-dot"></span>
           <span class="device-pill-label">${esc(activeDeviceLabel)}</span>
           <svg class="device-pill-caret" viewBox="0 0 12 12" fill="none" aria-hidden="true"><path d="M3 4.5l3 3 3-3" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
           <select class="device-pill-native" id="usage-device-select" aria-label="${esc(tr.detail.device)}">
             <option value="all"${state.device === "all" ? " selected" : ""}>${esc(tr.allDevices(devices.length))}</option>
             <option value="local"${state.device === "local" ? " selected" : ""}>${esc(tr.localDeviceOnly(data.local_device_name || "local"))}</option>
             ${devices.filter((d) => !d.is_local).map((d) => `<option value="${esc(d.device_id)}"${state.device === d.device_id ? " selected" : ""}>${esc(d.device_name || d.device_id)} (${d.records || 0})</option>`).join("")}
           </select>
         </span>`
      : "";

    const updatedText = tr.updatedAt(formatUpdatedTime(data.generated_at), state.lastLatencyMs);
    const refreshTip = `${tr.refresh} · ${updatedText}`;

    const topControlsHtml = state.activeTab === "settings"
      ? `${themeBtn}`
      : state.activeTab === "reconcile"
        ? `${themeBtn}
           <button class="icon-btn${state.loading ? " spinning" : ""}" data-action="refresh" title="${esc(refreshTip)}">
             ${ICONS.refresh}<span>${esc(tr.refresh)}</span>
           </button>`
        : `<div class="seg" role="tablist">${periodTabs}</div>
           ${themeBtn}
           <button class="icon-btn${state.loading ? " spinning" : ""}" data-action="refresh" title="${esc(refreshTip)}">
             ${ICONS.refresh}<span>${esc(tr.refresh)}</span>
           </button>`;

    const statusBadgeHtml = showDevicePicker
      ? devicePillHtml
      : hasMultiDevices
        ? `<button class="local-badge is-multi" type="button" data-tab="reconcile" title="${esc(tr.reconcile.title)}"><span class="local-dot"></span>${esc(tr.multiDeviceBadge(devices.length))}</button>`
        : `<span class="local-badge"><span class="local-dot"></span>${esc(tr.localOnly)}</span>`;

    const reconWarnHtml = unaccTotal > 0 ? `<span class="tab-count warn">${unaccTotal}</span>` : "";

    mount.innerHTML = `
      <div class="shell">
        <header class="topbar">
          <div class="topbar-left">
            <nav class="page-tabs" role="tablist">
              <button class="page-tab${state.activeTab === "overview" ? " active" : ""}" data-tab="overview" role="tab" aria-selected="${state.activeTab === "overview"}">
                ${ICONS.overview}<span>${esc(tr.tabOverview)}</span>
              </button>
              <button class="page-tab${state.activeTab === "requests" ? " active" : ""}" data-tab="requests" role="tab" aria-selected="${state.activeTab === "requests"}">
                ${ICONS.list}<span>${esc(tr.tabRequests)}</span><span class="tab-count">${esc(String(reqTotalCount))}</span>
              </button>
              <button class="page-tab${state.activeTab === "reconcile" ? " active" : ""}" data-tab="reconcile" role="tab" aria-selected="${state.activeTab === "reconcile"}">
                ${ICONS.reconcile}<span>${esc(tr.tabReconcile)}</span>${reconWarnHtml}
              </button>
              <button class="page-tab${state.activeTab === "settings" ? " active" : ""}" data-tab="settings" role="tab" aria-selected="${state.activeTab === "settings"}">
                ${ICONS.settings}<span>${esc(tr.tabSettings)}</span>
              </button>
            </nav>
            <div class="brand-inline">
              ${statusBadgeHtml}
              <span class="brand-sub" title="${esc(tr.autoRefreshTip(state.settings.auto_refresh_sec || 0))}">${esc(updatedText)}</span>
            </div>
          </div>
          <div class="topbar-controls">
            ${topControlsHtml}
          </div>
        </header>
        ${errorHtml}
        ${renderCustomRangeBar(data)}
        ${pageBodyHtml}
        <footer class="foot">
          <span>${esc(tr.footerNote(data.files ?? 0, hasActiveQuotaDisplay() ? state.quota : false))}</span>
          ${dedupHtml}
        </footer>
      </div>`;

    if (activeSearchFocused) {
      const input = mount.querySelector("#usage-search");
      if (input) {
        input.focus();
        if (searchSelStart != null) input.setSelectionRange(searchSelStart, searchSelEnd ?? searchSelStart);
      }
    }
    if (state.activeTab === "settings") {
      const nextSubnavEl = mount.querySelector(".settings-subnav-row");
      if (nextSubnavEl) {
        if (prevSubnavScrollLeft > 0) nextSubnavEl.scrollLeft = prevSubnavScrollLeft;
        const activeSubBtn = nextSubnavEl.querySelector(".settings-subtab.active");
        if (activeSubBtn && typeof activeSubBtn.scrollIntoView === "function") {
          activeSubBtn.scrollIntoView({ block: "nearest", inline: "nearest" });
        }
      }
    }

    if (state.activeTab === "overview") {
      renderChartCanvas();
    } else if (state.activeTab === "reconcile") {
      renderReconcileChartCanvas();
    }
    bindEvents();

    // Observe chart container resize on Overview and Reconcile pages (ignore no-op initial observe callback)
    if (resizeObserver) resizeObserver.disconnect();
    if (state.activeTab === "overview" || state.activeTab === "reconcile") {
      const stageSel = state.activeTab === "overview" ? "#usage-chart-stage" : "#reconcile-chart-stage";
      const drawFn = state.activeTab === "overview" ? renderChartCanvas : renderReconcileChartCanvas;
      const stage = mount.querySelector(stageSel);
      if (stage && typeof ResizeObserver !== "undefined") {
        let lastW = Math.round(stage.getBoundingClientRect().width);
        let lastH = Math.round(stage.getBoundingClientRect().height);
        resizeObserver = new ResizeObserver(() => {
          if (!stage.isConnected) return;
          const r = stage.getBoundingClientRect();
          const nw = Math.round(r.width);
          const nh = Math.round(r.height);
          if (nw <= 0 || (nw === lastW && nh === lastH)) return;
          lastW = nw;
          lastH = nh;
          clearTimeout(chartRenderTimer);
          chartRenderTimer = setTimeout(drawFn, 32);
        });
        resizeObserver.observe(stage);
      }
    }
  }

  function clearDayFilter() {
    const restorePeriod = state.prevPeriod || state.settings.default_period || "7d";
    const wasSingleCustom = state.period === "custom" && state.customStart && state.customStart === state.customEnd;
    state.selectedDay = null;
    state.rangeOpen = false;
    state.page = 1;
    state.fetchOffset = 0;
    state.fetchLimit = defaultFetchLimit;
    if (wasSingleCustom) {
      state.period = restorePeriod;
      state.customStart = restorePeriod === "custom" ? state.prevCustomStart : "";
      state.customEnd = restorePeriod === "custom" ? state.prevCustomEnd : "";
      state.prevPeriod = null;
      state.prevCustomStart = "";
      state.prevCustomEnd = "";
      refresh();
    } else {
      render();
    }
  }

  function selectDayFilter(day) {
    if (!day) return;
    if (state.period === "custom" && state.customStart === day && state.customEnd === day) {
      clearDayFilter();
      return;
    }
    if (!state.selectedDay) {
      state.prevPeriod = state.period;
      state.prevCustomStart = state.customStart;
      state.prevCustomEnd = state.customEnd;
    }
    state.period = "custom";
    state.customStart = day;
    state.customEnd = day;
    state.selectedDay = day;
    state.rangeOpen = false;
    state.page = 1;
    state.fetchOffset = 0;
    state.fetchLimit = defaultFetchLimit;
    refresh();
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
    state.page = 1;
    state.fetchOffset = 0;
    state.fetchLimit = defaultFetchLimit;
    state.expandedKey = null;
    refresh();
  }

  function bindAnalyticsEvents() {
    const card = mount.querySelector(".analytics-card");
    if (!card) return;
    card.querySelectorAll("[data-metric]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const next = btn.getAttribute("data-metric");
        if (next && next !== state.metric) {
          state.metric = next;
          updateAnalyticsOnly();
        }
      });
    });

    card.querySelectorAll("[data-addmode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const next = btn.getAttribute("data-addmode");
        if (next && next !== state.additiveMode) {
          state.additiveMode = next;
          updateAnalyticsOnly();
        }
      });
    });

    card.querySelectorAll("[data-cacheyscale]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const next = btn.getAttribute("data-cacheyscale");
        if (next && next !== state.cacheYScale) {
          state.cacheYScale = next;
          updateAnalyticsOnly();
        }
      });
    });

    card.querySelectorAll("[data-latmode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const next = btn.getAttribute("data-latmode");
        if (next && next !== state.latencyMode) {
          state.latencyMode = next;
          updateAnalyticsOnly();
        }
      });
    });

    card.querySelectorAll("[data-chart]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const next = btn.getAttribute("data-chart");
        if (next && next !== state.chartType) {
          state.chartType = next;
          updateAnalyticsOnly();
        }
      });
    });

    card.querySelectorAll("[data-xscale]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const next = btn.getAttribute("data-xscale");
        if (next && next !== state.xScale) {
          state.xScale = next;
          updateAnalyticsOnly();
        }
      });
    });

    card.querySelectorAll("[data-series]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.getAttribute("data-series");
        state.selectedSeries = state.selectedSeries === key ? null : key;
        state.page = 1;
        state.fetchOffset = 0;
        state.fetchLimit = defaultFetchLimit;
        syncSpeedKpiSelection();
        updateAnalyticsOnly();
      });
    });
  }

  function updateAnalyticsOnly() {
    if (!state.data) return;
    cancelPendingChartWork({ abortDrag: false });
    hideTooltip();
    const oldCard = mount.querySelector(".analytics-card");
    if (!oldCard) {
      render();
      return;
    }
    const tpl = document.createElement("template");
    tpl.innerHTML = renderAnalyticsCard(state.data).trim();
    const nextCard = tpl.content.firstElementChild;
    oldCard.replaceWith(nextCard);
    renderChartCanvas();
    bindAnalyticsEvents();
    if (resizeObserver) resizeObserver.disconnect();
    const stage = mount.querySelector("#usage-chart-stage");
    if (stage && typeof ResizeObserver !== "undefined") {
      let lastW = Math.round(stage.getBoundingClientRect().width);
      let lastH = Math.round(stage.getBoundingClientRect().height);
      resizeObserver = new ResizeObserver(() => {
        if (!stage.isConnected) return;
        const r = stage.getBoundingClientRect();
        const nw = Math.round(r.width);
        const nh = Math.round(r.height);
        if (nw <= 0 || (nw === lastW && nh === lastH)) return;
        lastW = nw;
        lastH = nh;
        clearTimeout(chartRenderTimer);
        chartRenderTimer = setTimeout(renderChartCanvas, 32);
      });
      resizeObserver.observe(stage);
    }
  }

  function syncSpeedKpiSelection() {
    mount.querySelectorAll("[data-model-item]").forEach((btn) => {
      const m = btn.getAttribute("data-model-item");
      btn.classList.toggle("selected", Boolean(m && state.selectedSeries === m));
    });
  }

  function bindQuotaEvents() {
    mount.querySelectorAll("[data-action='refresh-quota']").forEach((btn) => {
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        void refreshQuota({ force: true });
      });
    });
  }

  function bindSpeedKpiEvents() {
    mount.querySelectorAll("[data-model-item]").forEach((btn) => {
      btn.addEventListener("click", (ev) => {
        const model = btn.getAttribute("data-model-item");
        if (!model) return;
        const jumpEl = ev.target && ev.target.closest ? ev.target.closest("[data-jump-metric]") : null;
        const targetMetric = jumpEl ? jumpEl.getAttribute("data-jump-metric") : (state.metric === "speed" ? "speed" : "cache_hit");
        if (state.selectedSeries === model && state.metric === targetMetric) {
          state.selectedSeries = null;
        } else {
          state.selectedSeries = model;
          state.metric = targetMetric;
        }
        state.page = 1;
        state.fetchOffset = 0;
        state.fetchLimit = defaultFetchLimit;
        syncSpeedKpiSelection();
        updateAnalyticsOnly();
      });
    });
  }

  function bindTokenPieEvents() {
    const box = mount.querySelector("#kpi-token-cell");
    if (!box) return;
    const slices = [...box.querySelectorAll(".token-pie-slice")];
    const rows = [...box.querySelectorAll(".token-pie-leg-row")];
    if (!rows.length) return;

    const setActive = (idx) => {
      slices.forEach((el) => {
        const match = idx != null && el.getAttribute("data-pie-idx") === String(idx);
        el.classList.toggle("is-active", match);
        el.classList.toggle("is-dim", idx != null && !match);
      });
      rows.forEach((el) => {
        const match = idx != null && el.getAttribute("data-pie-idx") === String(idx);
        el.classList.toggle("is-active", match);
      });
    };

    const showPieTip = (idx, ev) => {
      const row = rows.find((r) => r.getAttribute("data-pie-idx") === String(idx));
      if (!row) return;
      const label = row.getAttribute("data-pie-label") || "";
      const val = row.getAttribute("data-pie-val") || "";
      const pctText = row.getAttribute("data-pie-pct") || "";
      const color = row.getAttribute("data-pie-color") || "#10b981";
      const extra = row.getAttribute("data-pie-extra") || "";
      const extraHtml = extra ? `<div class="tip-row"><span class="tip-name">${esc(extra)}</span></div>` : "";
      showTooltip(
        `<div class="tip-title"><span><span class="swatch" style="background:${color};margin-right:5px"></span>${esc(label)}</span><span class="tip-val">${esc(pctText)}</span></div>` +
        `<div class="tip-row"><span class="tip-name">${esc(t().kpi.tokens)}</span><span class="tip-val">${esc(val)}</span></div>${extraHtml}`,
        ev.clientX,
        ev.clientY
      );
    };

    [...slices, ...rows].forEach((el) => {
      const idx = el.getAttribute("data-pie-idx");
      el.addEventListener("mouseenter", (ev) => {
        setActive(idx);
        showPieTip(idx, ev);
      });
      el.addEventListener("mousemove", (ev) => {
        showPieTip(idx, ev);
      });
      el.addEventListener("mouseleave", () => {
        setActive(null);
        hideTooltip();
      });
    });
  }

  function bindHeatmapEvents() {
    const hmBox = mount.querySelector(".kpi-heatmap");
    if (!hmBox) return;
    hmBox.querySelectorAll("[data-hm]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const next = btn.getAttribute("data-hm");
        if (next && next !== state.heatmapMetric) {
          state.heatmapMetric = next;
          updateHeatmapOnly();
        }
      });
    });

    const hmDays = (state.data && state.data.heatmap && state.data.heatmap.days) || {};
    hmBox.querySelectorAll(".hm-cell").forEach((cell) => {
      const day = cell.getAttribute("data-day");
      const showDayTip = (ev) => {
        const entry = hmDays[day] || [0, 0, 0];
        const tr = t();
        const costText = entry[0] > 0 && entry[2] <= 0 ? `— (${tr.unpricedTag})` : money(entry[2]);
        showTooltip(
          `<div class="tip-title"><span>${esc(day)}</span></div>
           <div class="tip-row"><span class="tip-name">${esc(tr.metrics.tokens)}</span><span class="tip-val">${esc(compact(entry[1]))}</span></div>
           <div class="tip-row"><span class="tip-name">${esc(tr.metrics.requests)}</span><span class="tip-val">${esc(String(entry[0]))}</span></div>
           <div class="tip-row"><span class="tip-name">${esc(tr.metrics.cost)}</span><span class="tip-val">${esc(costText)}</span></div>`,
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
  }

  function updateHeatmapOnly() {
    if (!state.data) return;
    hideTooltip();
    const oldBox = mount.querySelector(".kpi-heatmap");
    if (!oldBox) {
      render();
      return;
    }
    const tpl = document.createElement("template");
    tpl.innerHTML = renderEmbeddedHeatmap(state.data).trim();
    oldBox.replaceWith(tpl.content.firstElementChild);
    bindHeatmapEvents();
  }

  function commitRowsPerPageValue(rawValue, inputEl, { refetchIfNeeded = false } = {}) {
    const parsed = parseInt(String(rawValue || "").trim(), 10);
    if (!Number.isFinite(parsed) || parsed < 1) {
      if (inputEl && inputEl.isConnected) inputEl.value = String(state.settings.rows_per_page);
      return Promise.resolve();
    }
    const clamped = Math.min(500, Math.max(1, parsed));
    if (inputEl && inputEl.isConnected) inputEl.value = String(clamped);
    if (clamped === state.settings.rows_per_page) return Promise.resolve();
    state.page = 1;
    state.expandedKey = null;
    let needsFetch = false;
    if ((refetchIfNeeded || state.activeTab === "requests") && state.data) {
      const winStart = state.data.requests_offset || 0;
      const winEnd = winStart + (state.data.requests || []).length;
      const totalMatched = isServerFilterSynced(state.data)
        ? (state.data.requests_matched ?? state.data.requests_total ?? 0)
        : 0;
      if (totalMatched > 0 && (winStart > 0 || Math.min(totalMatched, clamped) > winEnd)) {
        const win = alignedPageWindow(0, clamped);
        state.fetchOffset = win.offset;
        state.fetchLimit = win.limit;
        state.loading = true;
        needsFetch = true;
      }
    }
    const p = updateSettings({ rows_per_page: clamped });
    if (needsFetch) {
      void refresh({ keepScroll: false });
    }
    return p;
  }

  function bindRowsInput(inputEl, opts) {
    if (!inputEl) return;
    const scheduleCommit = () => {
      const val = inputEl.value;
      if (isPointerDown) {
        const parsed = parseInt(String(val || "").trim(), 10);
        const patch = Number.isFinite(parsed) && parsed >= 1
          ? { rows_per_page: Math.min(500, Math.max(1, parsed)) }
          : null;
        pendingBlurCommit = {
          patch,
          run: () => commitRowsPerPageValue(val, null, opts),
        };
      } else {
        void commitRowsPerPageValue(val, inputEl, opts);
      }
    };
    inputEl.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") {
        ev.preventDefault();
        pendingBlurCommit = null;
        void commitRowsPerPageValue(inputEl.value, inputEl, opts);
        if (inputEl.isConnected) inputEl.blur();
      } else if (ev.key === "Escape") {
        pendingBlurCommit = null;
        inputEl.value = String(state.settings.rows_per_page);
        inputEl.blur();
      }
    });
    inputEl.addEventListener("change", scheduleCommit);
    inputEl.addEventListener("blur", () => {
      const parsed = parseInt(String(inputEl.value || "").trim(), 10);
      if (!Number.isFinite(parsed) || parsed < 1) {
        inputEl.value = String(state.settings.rows_per_page);
      }
    });
  }

  function cancelObsoleteInflightFetch() {
    if (activeFetchController) {
      try { activeFetchController.abort(); } catch {}
      activeFetchController = null;
    }
    if (state.loading || silentRefreshInFlight) {
      fetchSeq++;
      state.loading = false;
      silentRefreshInFlight = false;
      inFlightIncludesReconcile = false;
      inFlightIncludesTraffic = false;
      updateLoadingIndicator();
    }
  }

  function bindRequestsDynamicEvents(root) {
    if (!root) return;
    root.querySelectorAll("[data-clear]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const which = btn.getAttribute("data-clear");
        if (which === "series") {
          state.selectedSeries = null;
          state.page = 1;
          state.fetchOffset = 0;
          state.fetchLimit = defaultFetchLimit;
          state.expandedKey = null;
          if (needsServerRefetch(state.data)) {
            state.loading = true;
            render();
            void refresh();
            return;
          }
          cancelObsoleteInflightFetch();
        }
        if (which === "day") {
          clearDayFilter();
          return;
        }
        render();
      });
    });

    root.querySelectorAll(".req-row").forEach((row) => {
      row.addEventListener("click", () => {
        const key = row.getAttribute("data-row");
        state.expandedKey = state.expandedKey === key ? null : key;
        render();
      });
    });

    root.querySelectorAll("[data-page]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        if (btn.disabled) return;
        const prevRows = state.settings.rows_per_page;
        await flushPendingBlurCommit();
        if (state.settings.rows_per_page !== prevRows) return;
        const p = Number(btn.getAttribute("data-page"));
        if (Number.isFinite(p) && p >= 1) {
          goToPage(p);
        }
      });
    });

    bindRowsInput(root.querySelector("#req-page-size"), { refetchIfNeeded: true });

    const pageJumpInput = root.querySelector("#page-jump-input");
    if (pageJumpInput) {
      const commitJump = () => {
        const val = parseInt(pageJumpInput.value, 10);
        if (Number.isFinite(val) && val >= 1) {
          goToPage(val);
        } else {
          pageJumpInput.value = "";
        }
      };
      pageJumpInput.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter") {
          ev.preventDefault();
          commitJump();
        } else if (ev.key === "Escape") {
          pageJumpInput.value = "";
          pageJumpInput.blur();
        }
      });
      pageJumpInput.addEventListener("blur", () => {
        const val = parseInt(pageJumpInput.value, 10);
        if (!Number.isFinite(val) || val < 1) pageJumpInput.value = "";
      });
    }
  }

  function updateRequestsTableInPlace() {
    if (!state.data || state.activeTab !== "requests") return;
    const sec = mount.querySelector(".requests-section");
    if (!sec) {
      render();
      return;
    }
    const tpl = document.createElement("template");
    tpl.innerHTML = renderRequestsSection(state.data).trim();
    const nextSec = tpl.content.firstElementChild;
    if (!nextSec) {
      render();
      return;
    }
    const curSummary = sec.querySelector(".requests-summary-text");
    const nextSummary = nextSec.querySelector(".requests-summary-text");
    if (curSummary && nextSummary) curSummary.replaceWith(nextSummary);
    const curCard = sec.querySelector(".table-card");
    const nextCard = nextSec.querySelector(".table-card");
    if (curCard && nextCard) curCard.replaceWith(nextCard);
    bindRequestsDynamicEvents(sec);
  }

  function bindEvents() {
    mount.querySelectorAll("[data-tab]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const next = btn.getAttribute("data-tab");
        if (next && next !== state.activeTab) {
          const myNav = ++navSeq;
          await flushPendingBlurCommit();
          if (destroyed || myNav !== navSeq || next === state.activeTab) return;
          const prevTab = state.activeTab;
          state.activeTab = next;
          if (prevTab === "requests" && next !== "requests") {
            searchComposing = false;
            pendingSearchRender = false;
          }
          if (next === "requests") {
            const pg = state.data ? computeRequestsPagination(state.data) : null;
            if (needsServerRefetch(state.data) || (pg && pg.needsPageFetch)) {
              if (pg && pg.needsPageFetch) {
                const win = alignedPageWindow(pg.sliceStart, pg.pageSize);
                state.fetchOffset = win.offset;
                state.fetchLimit = win.limit;
              } else {
                state.page = 1;
                state.fetchOffset = 0;
                state.fetchLimit = defaultFetchLimit;
              }
              state.loading = true;
              render();
              window.scrollTo(0, 0);
              void refresh({ keepScroll: false });
              return;
            }
          }
          if (next === "reconcile") {
            const needRecon =
              reconcileStale ||
              reconcileNeedsRefreshOnVisit ||
              !state.data?.reconciliation ||
              Boolean(state.data.reconciliation.omitted) ||
              ((state.loading || silentRefreshInFlight) && !inFlightIncludesReconcile);
            if (needRecon && !(state.loading && inFlightIncludesReconcile)) {
              state.loading = true;
              render();
              window.scrollTo(0, 0);
              void refresh({ keepScroll: false });
              return;
            }
          }
          if (next === "settings" && state.settingsSubTab === "traffic") {
            const needTraffic =
              !lastValidTraffic ||
              trafficStale ||
              Boolean((state.driveSync || state.data?.drive_sync)?.traffic?.omitted) ||
              ((state.loading || silentRefreshInFlight) && !inFlightIncludesTraffic);
            if (needTraffic && !(state.loading && inFlightIncludesTraffic)) {
              state.loading = true;
              render();
              window.scrollTo(0, 0);
              void refresh({ keepScroll: false });
              return;
            }
          }
          render();
          window.scrollTo(0, 0);
          if (prevTab === "settings" && next !== "settings") {
            triggerForegroundRefresh();
            scheduleAutoRefresh();
          }
        }
      });
    });

    mount.querySelectorAll("[data-period]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const p = btn.getAttribute("data-period");
        if (p) {
          const changed = p !== state.period;
          state.period = p;
          state.rangeOpen = false;
          state.selectedDay = null;
          state.page = 1;
          state.fetchOffset = 0;
          state.fetchLimit = defaultFetchLimit;
          state.expandedKey = null;
          // Immediate 0ms visual feedback on period pills before network response returns
          mount.querySelectorAll("[data-period]").forEach((el) => {
            el.classList.toggle("active", el.getAttribute("data-period") === p);
          });
          const customBtn = mount.querySelector("[data-action='toggle-custom']");
          if (customBtn) customBtn.classList.remove("active");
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
        el.addEventListener("change", () => {
          if (sel === "#custom-start") state.customStart = el.value.trim();
          else state.customEnd = el.value.trim();
        });
        el.addEventListener("keydown", (ev) => {
          if (ev.key === "Enter") applyCustomRange();
        });
      }
    });

    bindAnalyticsEvents();
    bindHeatmapEvents();
    bindQuotaEvents();
    bindSpeedKpiEvents();
    bindTokenPieEvents();

    mount.querySelectorAll("[data-req-model]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const m = btn.getAttribute("data-req-model") || null;
        if (m === state.selectedSeries && !needsServerRefetch(state.data)) return;
        state.selectedSeries = m;
        state.page = 1;
        state.fetchOffset = 0;
        state.fetchLimit = defaultFetchLimit;
        state.expandedKey = null;
        if (needsServerRefetch(state.data)) {
          state.loading = true;
          render();
          void refresh();
        } else {
          cancelObsoleteInflightFetch();
          render();
        }
      });
    });

    bindRequestsDynamicEvents(mount.querySelector(".requests-section") || mount);

    const searchEl = mount.querySelector("#usage-search");
    if (searchEl) {
      const applySearchInput = () => {
        state.search = searchEl.value;
        state.page = 1;
        state.fetchOffset = 0;
        state.fetchLimit = defaultFetchLimit;
        state.expandedKey = null;
        clearTimeout(searchTimer);
        searchTimer = null;
        if (needsServerRefetch(state.data)) {
          searchTimer = setTimeout(() => {
            searchTimer = null;
            void refresh();
          }, 180);
        } else {
          cancelObsoleteInflightFetch();
        }
        updateRequestsTableInPlace();
      };
      searchEl.addEventListener("compositionstart", () => {
        searchComposing = true;
      });
      searchEl.addEventListener("compositionend", () => {
        searchComposing = false;
        state.search = searchEl.value;
        if (pendingSearchRender) {
          pendingSearchRender = false;
          state.page = 1;
          state.fetchOffset = 0;
          state.fetchLimit = defaultFetchLimit;
          state.expandedKey = null;
          clearTimeout(searchTimer);
          searchTimer = null;
          if (needsServerRefetch(state.data)) {
            searchTimer = setTimeout(() => {
              searchTimer = null;
              void refresh();
            }, 180);
          } else {
            cancelObsoleteInflightFetch();
          }
          render();
          const freshInput = mount.querySelector("#usage-search");
          if (freshInput) {
            freshInput.focus();
            const pos = freshInput.value.length;
            freshInput.setSelectionRange(pos, pos);
          }
          return;
        }
        applySearchInput();
      });
      searchEl.addEventListener("input", (ev) => {
        if (searchComposing || ev.isComposing) return;
        applySearchInput();
      });
      searchEl.addEventListener("keydown", (ev) => {
        if (ev.key === "Escape" && !ev.isComposing && !searchComposing) searchEl.blur();
      });
    }

    bindRowsInput(mount.querySelector("#setting-rows-per-page"), { refetchIfNeeded: false });

    mount.querySelectorAll("[data-setting]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.getAttribute("data-setting");
        const rawVal = btn.getAttribute("data-value");
        if (!key) return;
        const val = (key === "rows_per_page" || key === "auto_refresh_sec" || key === "quota_refresh_sec" || key === "reconcile_settle_sec" || key === "drive_sync_interval_sec")
          ? Number(rawVal)
          : rawVal;
        if (state.settings[key] === val) return;
        void updateSettings({ [key]: val });
      });
    });

    const bindTextSetting = (sel, key, fallback = "") => {
      const el = mount.querySelector(sel);
      if (!el) return;
      const cleanVal = () => (
        key === "drive_sync_folder"
          ? (el.value.replace(/[\\/:\r\n\t]+/g, "").trim().slice(0, 64) || fallback)
          : el.value.trim().slice(0, 48)
      );
      const commit = () => {
        const cleaned = cleanVal();
        if (el.isConnected) el.value = cleaned;
        if (cleaned === (state.settings[key] || "")) return Promise.resolve();
        return updateSettings({ [key]: cleaned });
      };
      el.addEventListener("change", () => {
        if (isPointerDown) {
          const cleaned = cleanVal();
          pendingBlurCommit = {
            patch: cleaned !== (state.settings[key] || "") ? { [key]: cleaned } : null,
            run: commit,
          };
        } else {
          void commit();
        }
      });
      el.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter") {
          ev.preventDefault();
          pendingBlurCommit = null;
          void commit();
          if (el.isConnected) el.blur();
        } else if (ev.key === "Escape") {
          pendingBlurCommit = null;
          el.value = state.settings[key] || "";
          el.blur();
        }
      });
    };
    bindTextSetting("#setting-device-name", "device_name", "");
    bindTextSetting("#setting-drive-folder", "drive_sync_folder", "AntigravityGeminiUsage");

    const devSelect = mount.querySelector("#usage-device-select");
    if (devSelect) {
      devSelect.addEventListener("change", () => {
        const nextDev = devSelect.value || "all";
        if (nextDev === state.device) return;
        state.device = nextDev;
        state.page = 1;
        state.fetchOffset = 0;
        state.fetchLimit = defaultFetchLimit;
        state.expandedKey = null;
        void refresh({ keepScroll: false });
      });
    }

    mount.querySelectorAll("[data-action='sync-drive']").forEach((btn) => {
      btn.addEventListener("click", async (ev) => {
        ev.stopPropagation();
        if (btn.disabled || state.driveSyncLoading || syncClickPending) return;
        syncClickPending = true;
        btn.disabled = true;
        try {
          await flushPendingBlurCommit();
          if (destroyed || state.settingsSaveState === "error") return;
          const dsCur = state.driveSync || state.data?.drive_sync || {};
          if (!state.settings.drive_sync_enabled || !dsCur.cli_available) return;
          void triggerDriveSync({ force: true });
        } finally {
          syncClickPending = false;
          if (!destroyed && btn.isConnected && !state.driveSyncLoading) {
            const dsCur = state.driveSync || state.data?.drive_sync || {};
            btn.disabled = !(state.settings.drive_sync_enabled && dsCur.cli_available);
          }
        }
      });
    });

    mount.querySelectorAll(".recon-dev-dropdown").forEach((dd) => {
      dd.addEventListener("toggle", () => {
        if (!dd.open) {
          setTimeout(() => { if (!destroyed) drainDeferredUpdates(); }, 0);
        }
      });
    });

    mount.querySelectorAll("[data-recon-jump-dev]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const targetDev = btn.getAttribute("data-recon-jump-dev") || "all";
        const dd = btn.closest(".recon-dev-dropdown");
        if (dd) dd.open = false;
        cancelPendingChartWork({ abortDrag: true });
        hideTooltip();
        state.device = targetDev;
        state.activeTab = "requests";
        state.page = 1;
        state.fetchOffset = 0;
        state.fetchLimit = defaultFetchLimit;
        state.expandedKey = null;
        state.loading = true;
        render();
        if (typeof window !== "undefined") window.scrollTo(0, 0);
        void refresh({ keepScroll: false });
      });
    });

    mount.querySelectorAll("[data-recon-series]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.getAttribute("data-recon-series");
        if (key && key !== state.reconcileSeriesKey) {
          state.reconcileSeriesKey = key;
          state.expandedIntervalKey = null;
          render();
        }
      });
    });

    const reconSubTabs = [...mount.querySelectorAll("[data-recon-subtab]")];
    reconSubTabs.forEach((btn, idx) => {
      btn.addEventListener("click", () => {
        const tab = btn.getAttribute("data-recon-subtab");
        if ((tab === "chart" || tab === "table") && tab !== state.reconcileSubTab) {
          cancelPendingChartWork({ abortDrag: true });
          hideTooltip();
          state.reconcileSubTab = tab;
          render();
        }
      });
      btn.addEventListener("keydown", (ev) => {
        if (ev.key !== "ArrowLeft" && ev.key !== "ArrowRight") return;
        ev.preventDefault();
        const nextIdx = (idx + (ev.key === "ArrowRight" ? 1 : -1) + reconSubTabs.length) % reconSubTabs.length;
        const nextTab = reconSubTabs[nextIdx]?.getAttribute("data-recon-subtab");
        if (nextTab && nextTab !== state.reconcileSubTab) {
          cancelPendingChartWork({ abortDrag: true });
          hideTooltip();
          state.reconcileSubTab = nextTab;
          render();
          mount.querySelector(`[data-recon-subtab="${nextTab}"]`)?.focus();
        }
      });
    });

    const switchSettingsSubTab = async (tab, { focusAfter = false } = {}) => {
      if (!["display", "sync", "traffic", "charts", "about"].includes(tab) || tab === state.settingsSubTab) return;
      const myNav = ++navSeq;
      hideTooltip();
      await flushPendingBlurCommit();
      if (destroyed || myNav !== navSeq || state.activeTab !== "settings" || tab === state.settingsSubTab) return;
      state.settingsSubTab = tab;
      if (tab === "traffic") {
        const dsCur = state.driveSync || state.data?.drive_sync;
        const needTraffic =
          !lastValidTraffic ||
          trafficStale ||
          Boolean(dsCur?.traffic?.omitted) ||
          ((state.loading || silentRefreshInFlight) && !inFlightIncludesTraffic);
        if (needTraffic && !(state.loading && inFlightIncludesTraffic)) {
          state.loading = true;
          render();
          if (focusAfter) mount.querySelector(`[data-settings-subtab="${tab}"]`)?.focus();
          void refresh({ keepScroll: true });
          return;
        }
      }
      render();
      if (focusAfter) mount.querySelector(`[data-settings-subtab="${tab}"]`)?.focus();
    };

    const settingsSubTabs = [...mount.querySelectorAll("[data-settings-subtab]")];
    settingsSubTabs.forEach((btn, idx) => {
      btn.addEventListener("click", () => {
        const tab = btn.getAttribute("data-settings-subtab");
        void switchSettingsSubTab(tab);
      });
      btn.addEventListener("keydown", (ev) => {
        if (ev.key !== "ArrowLeft" && ev.key !== "ArrowRight") return;
        ev.preventDefault();
        const nextIdx = (idx + (ev.key === "ArrowRight" ? 1 : -1) + settingsSubTabs.length) % settingsSubTabs.length;
        const nextTab = settingsSubTabs[nextIdx]?.getAttribute("data-settings-subtab");
        if (nextTab) void switchSettingsSubTab(nextTab, { focusAfter: true });
      });
    });

    const goSyncBtn = mount.querySelector("[data-action='go-sync-settings']");
    if (goSyncBtn) {
      goSyncBtn.addEventListener("click", () => {
        hideTooltip();
        state.settingsSubTab = "sync";
        render();
      });
    }

    mount.querySelectorAll("[data-traffic-days]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const d = Number(btn.getAttribute("data-traffic-days"));
        if ((d === 14 || d === 30) && d !== state.trafficDays) {
          hideTooltip();
          state.trafficDays = d;
          render();
        }
      });
    });

    const toggleShardsBtn = mount.querySelector("[data-action='toggle-traffic-shards']");
    if (toggleShardsBtn) {
      toggleShardsBtn.addEventListener("click", () => {
        state.trafficShardsExpanded = !state.trafficShardsExpanded;
        render();
      });
    }

    const toggleLogBtn = mount.querySelector("[data-action='toggle-traffic-log']");
    if (toggleLogBtn) {
      toggleLogBtn.addEventListener("click", () => {
        state.trafficLogExpanded = !state.trafficLogExpanded;
        render();
      });
    }

    const trafficBars = mount.querySelectorAll("[data-traffic-bar]");
    if (trafficBars.length) {
      const ds = state.driveSync || state.data?.drive_sync || {};
      const effTraffic = getEffectiveTraffic(ds);
      const dailyAll = Array.isArray(effTraffic.daily) ? effTraffic.daily : [];
      const daysCount = state.trafficDays === 30 ? 30 : 14;
      const dailySlice = dailyAll.slice(-daysCount);
      const tf = t().traffic;
      trafficBars.forEach((col) => {
        const idx = Number(col.getAttribute("data-traffic-bar"));
        const d = dailySlice[idx];
        if (!d) return;
        const buildTipHtml = () => {
          const rows = [
            `<div class="tip-title"><span>${esc(d.day)}</span></div>`,
            `<div class="tip-row"><span class="tip-name"><span class="swatch" style="background:var(--accent)"></span>${esc(tf.tipUpload)}</span><span class="tip-val num">${esc(formatBytes(d.up_b || 0))}${d.up_n > 0 ? ` (${d.up_n})` : ""}</span></div>`,
            `<div class="tip-row"><span class="tip-name"><span class="swatch" style="background:var(--green)"></span>${esc(tf.tipDownload)}</span><span class="tip-val num">${esc(formatBytes(d.dn_b || 0))}${d.dn_n > 0 ? ` (${d.dn_n})` : ""}</span></div>`,
          ];
          if ((d.up_skip_b || 0) > 0) {
            rows.push(`<div class="tip-row"><span class="tip-name">${esc(tf.tipSkipped)}</span><span class="tip-val num">${esc(formatBytes(d.up_skip_b))}</span></div>`);
          }
          rows.push(`<div class="tip-row"><span class="tip-name">${esc(tf.tipRuns)}</span><span class="tip-val num">${d.ok_runs || 0} / ${d.runs || 0}</span></div>`);
          if ((d.api_calls || 0) > 0) {
            rows.push(`<div class="tip-row"><span class="tip-name">${esc(tf.tipApi)}</span><span class="tip-val num">${d.api_calls}</span></div>`);
          }
          return rows.join("");
        };
        const onMove = (ev) => {
          showTooltip(buildTipHtml(), ev.clientX, ev.clientY);
        };
        const onFocus = () => {
          const r = col.getBoundingClientRect();
          showTooltip(buildTipHtml(), r.left + r.width / 2, r.top + 8);
        };
        col.addEventListener("mouseenter", onMove);
        col.addEventListener("mousemove", onMove);
        col.addEventListener("mouseleave", hideTooltip);
        col.addEventListener("focus", onFocus);
        col.addEventListener("blur", hideTooltip);
      });
    }

    mount.querySelectorAll("[data-recon-iv]").forEach((row) => {
      row.addEventListener("click", () => {
        const key = row.getAttribute("data-recon-iv");
        state.expandedIntervalKey = state.expandedIntervalKey === key ? null : key;
        render();
      });
    });

    mount.querySelectorAll("[data-setting-toggle]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.getAttribute("data-setting-toggle");
        if (!key) return;
        void updateSettings({ [key]: !state.settings[key] });
      });
    });

    const resetSettingsBtn = mount.querySelector("[data-action='reset-settings']");
    if (resetSettingsBtn) {
      resetSettingsBtn.addEventListener("click", () => {
        void updateSettings({}, { reset: true });
      });
    }

    mount.querySelectorAll("[data-action='refresh']").forEach((btn) => {
      btn.addEventListener("click", () => {
        void refresh({ forceReload: true });
        if (state.activeTab === "reconcile" && state.settings.drive_sync_enabled && adapter.syncDrive) {
          const ds = state.driveSync || state.data?.drive_sync;
          if (ds && (ds.status === "auth_required" || ds.status === "permission_required" || ds.status === "error")) {
            void triggerDriveSync({ force: true });
          }
        }
      });
    });

    const themeBtn = mount.querySelector("[data-action='theme']");
    if (themeBtn) {
      themeBtn.addEventListener("click", toggleTheme);
    }
  }

  const onWindowPointerDown = (ev) => {
    const openDevDd = mount.querySelector(".recon-dev-dropdown[open]");
    if (openDevDd && (!ev.target || !openDevDd.contains(ev.target))) {
      openDevDd.open = false;
      setTimeout(() => { if (!destroyed) drainDeferredUpdates(); }, 0);
    }
  };

  // Pointer tracking so input change-on-blur defers past click without swallowing button clicks
  const onMountPointerDown = (ev) => {
    if (ev.pointerType === "mouse" && ev.button !== 0) return;
    isPointerDown = true;
    if (!windowFocused && typeof document !== "undefined" && typeof document.hasFocus === "function" && document.hasFocus()) {
      windowFocused = true;
    }
    if (bgPaused || pendingBgReload) {
      pendingPointerResume = true;
      syncBackgroundPollState({ fromResume: true, deferSilentRefresh: true });
    } else if (!windowFocused) {
      extendVisibleGrace();
    }
  };
  const onMountPassiveActivity = () => {
    if (destroyed || (typeof document !== "undefined" && document.hidden) || !mountVisible) return;
    const now = Date.now();
    if (bgPaused || pendingBgReload) {
      lastActivityGraceBumpAt = now;
      extendVisibleGrace({ allowResume: true });
    } else if (!windowFocused && now - lastActivityGraceBumpAt >= 5000) {
      lastActivityGraceBumpAt = now;
      extendVisibleGrace();
    }
  };
  const onWindowContextMenu = () => {
    isPointerDown = false;
  };
  const onAnyScroll = () => {
    hideTooltip();
  };
  const onWindowPointerUp = () => {
    const hadPointerResume = pendingPointerResume;
    pendingPointerResume = false;
    if (!isPointerDown && !hadPointerResume) return;
    isPointerDown = false;
    if (pendingBlurCommit) {
      setTimeout(() => { if (!destroyed) void flushPendingBlurCommit(); }, 0);
    }
    setTimeout(() => {
      if (destroyed) return;
      drainDeferredUpdates();
      if (hadPointerResume && state.data) {
        if (pendingBgReload) {
          pendingBgReload = false;
          void refresh({ keepScroll: true, silent: true, forceReload: true });
        } else if (!state.loading && !silentRefreshInFlight) {
          triggerForegroundRefresh();
        }
        maybeRefreshQuota();
        maybeAutoSyncDrive();
      }
    }, 0);
  };
  const onWindowBlur = () => {
    const wasDown = isPointerDown;
    isPointerDown = false;
    pendingPointerResume = false;
    if (reconActiveDragCleanup) {
      const fn = reconActiveDragCleanup;
      reconActiveDragCleanup = null;
      fn(true);
    }
    if (wasDown && pendingBlurCommit) {
      setTimeout(() => { if (!destroyed) void flushPendingBlurCommit(); }, 0);
    }
    setTimeout(() => { if (!destroyed) drainDeferredUpdates(); }, 0);
    windowFocused = false;
    bgGraceUntil = (typeof document !== "undefined" && !document.hidden && mountVisible) ? Date.now() + BG_POLL_PAUSE_MS : 0;
    syncBackgroundPollState();
  };
  const onMountFocusOut = () => {
    setTimeout(() => { if (!destroyed) drainDeferredUpdates(); }, 0);
  };
  mount.addEventListener("pointerdown", onMountPointerDown, true);
  mount.addEventListener("focusout", onMountFocusOut, true);
  mount.addEventListener("wheel", onMountPassiveActivity, { passive: true });
  mount.addEventListener("pointermove", onMountPassiveActivity, { passive: true });

  // Global Left/Right arrow-key pagination on the Requests page (registered once)
  const onWindowKeyDown = (ev) => {
    if (ev.key === "Escape") {
      const openDevDd = mount.querySelector(".recon-dev-dropdown[open]");
      if (openDevDd) {
        openDevDd.open = false;
        const summary = openDevDd.querySelector("summary");
        if (summary && typeof summary.focus === "function") summary.focus({ preventScroll: true });
        setTimeout(() => { if (!destroyed) drainDeferredUpdates(); }, 0);
        return;
      }
    }
    if (state.activeTab !== "requests" || !state.data) return;
    if (ev.defaultPrevented || ev.isComposing || ev.keyCode === 229 || ev.metaKey || ev.ctrlKey || ev.altKey || ev.shiftKey) return;
    const target = ev.target;
    if (target) {
      const tag = (target.tagName || "").toUpperCase();
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || target.isContentEditable) return;
    }
    if (ev.key === "ArrowLeft") {
      const pg = computeRequestsPagination(state.data);
      if (pg.page > 1) {
        ev.preventDefault();
        goToPage(pg.page - 1, { debounceFetch: Boolean(ev.repeat) });
      }
    } else if (ev.key === "ArrowRight") {
      const pg = computeRequestsPagination(state.data);
      if (pg.page < pg.totalPages) {
        ev.preventDefault();
        goToPage(pg.page + 1, { debounceFetch: Boolean(ev.repeat) });
      }
    }
  };
  // Trigger an immediate silent sync when returning to the tab/window (throttled to 3s)
  const MIN_FOCUS_REFRESH_MS = 3000;
  const triggerForegroundRefresh = () => {
    if (!canRunSilentRefresh()) return false;
    if (Date.now() - lastFetchCompletedAt < MIN_FOCUS_REFRESH_MS) return false;
    void refresh({ keepScroll: true, silent: true });
    return true;
  };
  const onVisibilityChange = () => {
    syncBackgroundPollState({ fromResume: typeof document !== "undefined" && !document.hidden });
  };
  const onWindowFocus = () => {
    windowFocused = true;
    syncBackgroundPollState({ fromResume: true });
    if (isForegroundActive()) {
      triggerForegroundRefresh();
      maybeRefreshQuota();
      maybeAutoSyncDrive();
    }
  };
  if (typeof IntersectionObserver === "function") {
    try {
      mountVisibilityObserver = new IntersectionObserver((entries) => {
        if (destroyed) return;
        const ent = entries && entries[entries.length - 1];
        if (!ent) return;
        const vis = Boolean(ent.isIntersecting);
        if (vis !== mountVisible) {
          mountVisible = vis;
          syncBackgroundPollState({ fromResume: vis });
        }
      }, { threshold: 0 });
      mountVisibilityObserver.observe(mount);
    } catch {}
  }
  if (!windowFocused || !mountVisible || (typeof document !== "undefined" && document.hidden)) {
    syncBackgroundPollState();
  }
  if (typeof document !== "undefined") {
    document.addEventListener("visibilitychange", onVisibilityChange);
  }
  if (typeof window !== "undefined") {
    window.addEventListener("pointerdown", onWindowPointerDown, true);
    window.addEventListener("pointerup", onWindowPointerUp, true);
    window.addEventListener("pointercancel", onWindowPointerUp, true);
    window.addEventListener("contextmenu", onWindowContextMenu, true);
    window.addEventListener("scroll", onAnyScroll, { capture: true, passive: true });
    window.addEventListener("blur", onWindowBlur);
    window.addEventListener("keydown", onWindowKeyDown);
    window.addEventListener("focus", onWindowFocus);
  }

  function destroy() {
    destroyed = true;
    if (activeFetchController) {
      try { activeFetchController.abort(); } catch {}
      activeFetchController = null;
    }
    fetchSeq++;
    navSeq++;
    quotaFetchSeq++;
    syncFetchSeq++;
    saveSeq++;
    clearTimeout(savedBadgeTimer);
    clearTimeout(pageFetchTimer);
    clearTimeout(autoRefreshTimer);
    clearTimeout(multiDeviceTimer);
    clearTimeout(searchTimer);
    clearTimeout(bgPauseTimer);
    bgPauseTimer = null;
    cancelPendingChartWork({ abortDrag: true });
    if (resizeObserver) resizeObserver.disconnect();
    if (mountVisibilityObserver) {
      mountVisibilityObserver.disconnect();
      mountVisibilityObserver = null;
    }
    if (darkMediaQuery && onDarkMediaChange && darkMediaQuery.removeEventListener) {
      try { darkMediaQuery.removeEventListener("change", onDarkMediaChange); } catch {}
    }
    mount.removeEventListener("pointerdown", onMountPointerDown, true);
    mount.removeEventListener("focusout", onMountFocusOut, true);
    mount.removeEventListener("wheel", onMountPassiveActivity);
    mount.removeEventListener("pointermove", onMountPassiveActivity);
    if (typeof document !== "undefined") {
      document.removeEventListener("visibilitychange", onVisibilityChange);
    }
    if (typeof window !== "undefined") {
      window.removeEventListener("pointerdown", onWindowPointerDown, true);
      window.removeEventListener("pointerup", onWindowPointerUp, true);
      window.removeEventListener("pointercancel", onWindowPointerUp, true);
      window.removeEventListener("contextmenu", onWindowContextMenu, true);
      window.removeEventListener("scroll", onAnyScroll, true);
      window.removeEventListener("blur", onWindowBlur);
      window.removeEventListener("keydown", onWindowKeyDown);
      window.removeEventListener("focus", onWindowFocus);
    }
    if (tooltipEl) {
      tooltipEl.remove();
      tooltipEl = null;
    }
  }

  function redrawActiveChart() {
    if (!state.data) return;
    if (state.activeTab === "reconcile") renderReconcileChartCanvas();
    else if (state.activeTab === "overview") renderChartCanvas();
  }

  return {
    refresh,
    setData,
    setLang,
    redrawChart: redrawActiveChart,
    renderSkeleton,
    destroy,
    getState: () => state,
  };
}
