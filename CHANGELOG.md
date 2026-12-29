# 更新日志（Changelog）

本文件记录 `antigravity-gemini-usage` 自首个提交以来的完整演进历程，按时间倒序组织并保留对应提交哈希以便追溯。

---

## [1.1.11] - 2026-12-29

### Round 8 全栈深度加固（异常耗时排除、分桶加权测速、热轮询去抖与多端一致性）
- **测速与耗时统计修正（`skills/antigravity-local-usage/scripts/gemini_usage.py` / `magpie/scripts/gemini_usage.py`）**：
  - `error_e2e`（`ERROR`/`CANCELED`）请求在「请求明细」保留完整 TTFT/总耗时，但从 `avg_ttft_ms`、`avg_duration_ms` 与耗时曲线中彻底排除，且在 `out == 0`、`dur < 100ms` 及 Drive v2 云同步解码后持续保留 `error_e2e` 标记；
  - 分桶模式（>4,000 请求）的 `series.sp` 由未加权算术均值改为与 KPI 一致的解码时长加权（`sum(decode_out) / sum(decode_ms)`），并统一补齐 `decode_ms >= 100` 守卫；
  - 旧版 v1 云同步行重走 `_reconstruct_speed_fields` 统一应用 `MIN_STEADY_DECODE_TOKENS = 150` 规则；
  - `step_slots` 改用单调递增序号避免同步骤键冲突覆写，并阻止 5 秒内 `ERROR`/`DONE` 重试互相吞并。
- **热路径性能优化与容错加固**：
  - `UsageStore.load()` 新增 `_volatile_recs` 对比，消除 `cacheable=False` 活跃文件在 10 分钟内每次轮询误判 `records_changed=True` 触发的 460–860ms 全管线重建，并将纯 `sig_only_changed` 磁盘缓存写回节流至 60s；
  - `build_reconciliation()` 对大窗口 `cost_curve_raw` 采用步长采样，避免每轮构造 42.5 万个临时元组；
  - 修复 `_parse_file_incremental()` 无换行尾部被截断后残留旧记录及永久缺失 DB 步骤重复查询 SQLite 的问题；
  - `_parse_quota_history_lines()` 增加越界/毫秒时间戳防护；`_load_peer_sync_files()` 在月分片升级日分片未提交期间合并读取防止数据缺口；符号链接 DB 按 `resolve()` 路径检查 WAL；私有追加与进程锁补齐 `O_NOFOLLOW` + `os.fchmod` 及旧缓存报错脱敏。
- **服务层、MCP、构建与前端修正**：
  - MCP `reportMarkdown` 补齐 `speed_error_excluded` 拆解；MCP server 与 MCP App 动态读取 `plugin.json` 版本号；Worker 非 0 退出不再被半截 JSON 解析吞掉 Python stderr traceback；
  - 前端分桶模式速度/耗时胶囊改用精确 `speed_count`/`ttft_count`/`duration_count`，同步更新中英文脚注/悬浮提示/文档；双轴柱状图补齐截断三角标记；`computeClippedCeiling` 防顶线反向抬高；`refresh()` 非明细 Tab 不再发多余分页请求；线性时间轴短突发柱状图按槽堆叠；Logo SVG 补齐唯一前缀 ID 并由 `build_ui.mjs` 同步至 `magpie/page/icon.svg` 与 `magpie/static/icon.svg`（同时转义内联脚本 `<!--`）。

---

## [1.1.10] - 2026-12-29

### 消除短输出稳态测速幸存者偏差
- **稳态测速阈值调整（`skills/antigravity-local-usage/scripts/gemini_usage.py` / `magpie/scripts/gemini_usage.py`）**：
  - 将 `MIN_STEADY_DECODE_TOKENS` 从 `30` 提升至 `150`（并递增 `CACHE_VERSION` 至 `18` 自动重算本地缓存，同步对云端 v2 对端分片回放生效），消除 `< 100` token 短回复在 `≥ 1.0s` 时长门槛下“只有慢样本能幸存、数学上必然 `< 100 tok/s`”的选择偏差；低于 150 有效输出 token 的请求归入 `short_e2e` 仅在「请求明细」展示端到端参考值。
- **口径说明同步（`ui/dashboard.js`）**：同步更新中英文短尾测速悬浮提示与设置页测速说明文案。

---

## [1.1.9] - 2026-12-29

### 视觉更新
- **替换插件与侧栏 Logo 为 Gemini 四色星芒图标**：同步更新 Antigravity 插件 Logo（`assets/logo.svg`）、Magpie 侧栏/页签图标（`magpie/page/icon.svg`）以及面板顶部品牌图标（`ui/dashboard.js`），在浅色与深色主题下均可清晰呈现。

---

## [1.1.8] - 2026-12-29

### 排除异常/中断请求的测速污染（`error_e2e`）
- **解析与聚合修复（`skills/antigravity-local-usage/scripts/gemini_usage.py` / `magpie/scripts/gemini_usage.py`）**：
  - `_extract_compact_candidate()` 读取 `transcript_full.jsonl` 的 `status` 字段，识别 `ERROR`、`CANCELED` 等非 `DONE` 状态；
  - 非 `DONE` 请求的 Token 消耗与估算费用仍照常计入，但测速统一归类为 `error_e2e`（`speed_e2e=True`），仅在「请求明细」保留端到端参考值，不再将 2–9 分钟挂死超时计入均速、模型榜和速度曲线；
  - 新增 `speed_error_excluded` 聚合计数（保持 `tool + short + error == speed_e2e_excluded`），递增 `CACHE_VERSION` 至 `17` 以自动重算本地缓存，并与 Google Drive v2 云同步分片无缝兼容。
- **前端展示更新（`ui/dashboard.js`）**：
  - 速度曲线副标题支持按需展示 `异常 N` 排除计数；「请求明细」为 `error_e2e` 展示专属悬浮提示与展开详情说明。

---

## [1.1.7] - 2026-12-29

### Round 7 全栈审查加固（云同步容错与隐私开关、对端损坏隔离、路径脱敏与分桶柱状图修正）
- **云同步与对端解压容错修复（`skills/antigravity-local-usage/scripts/gemini_usage.py` / `magpie/scripts/gemini_usage.py`）**：
  - 补全缺失的 `import zlib`，修复 `_sync_google_drive_locked()` 捕获 `zlib.error` 时触发 `NameError` 崩溃并遗留临时文件的缺陷；
  - `_load_peer_sync_files()` 两处对端 `.jsonl.gz` 读取补充捕获 `zlib.error`，彻底防止单个 deflate 损坏的对端分片击穿全部查询；
  - 修复 `sync_google_drive(force=True)` 绕过 `drive_sync_enabled=False` 仍执行上传的问题，并在获取跨进程锁后重新加载最新配置；
  - 极端自定义结束日期 `9999-12-31` 安全处理，不再在 `+ timedelta(days=1)` 时抛出 `OverflowError`。
- **服务层与 MCP 加固（`magpie/service.mjs` / `scripts/gemini_usage_mcp.mjs`）**：
  - 统一 `magpie/service.mjs` 的 `sanitizeMsgPaths()` 正则与 MCP/Python 完全一致（覆盖带空格引号路径、`/Library/`、`/Volumes/`、`/opt/`、`/etc/` 与 `C:/...`）；
  - `runDriveSync()` 与 `queryQuota()` 在 `settingsEpoch` 变化后不再复用到期的在途 Promise，且按调用方原 `forced` 标志重跑。
- **前端图表口径修复（`ui/dashboard.js`）**：
  - 修复分桶模式（>4,000 请求）切柱状图且可见桶 `<= 110` 时误绘单次均值而非桶总量的偏差，统一走 `barSlots` 堆叠汇总。

---

## [1.1.6] - 2026-12-27

### 缓存一致性、多设备对账准确性、同步容错与 MCP 静默注水深度加固
- **后端核心引擎、对账与同步修复（`skills/antigravity-local-usage/scripts/gemini_usage.py`）**
  - 修复 `UsageStore.load()` 增量分支仅依赖 `unchanged` 而未核对 `prev_entry[1]` 导致记录可能静默丢失的隐患，并对 `_serialized[key]` 改为写时复制（copy-on-write）防止与后台异步写盘线程竞态；
  - 收紧多设备对账 Rule B（`same_dev_flat`）：仅当上一设备在当前零调用段内至少连续确认 2 次且当前设备无未受反驳的后续确认时才过滤尾随偏移，避免单次过期副本反杀真实新低；统一 `last_pt` 与 `t_max_s` 取自去噪后的 `clean_all_pts[-1]`，确保 `current_pct` 与 `points[-1]` 100% 一致；
  - 收紧 Rule A（跨设备伪重置过滤）的回看/前瞻时间窗并要求无间隔调用与无 `reset_time` 推进；修复 `last_change_pt` 对比基线与 `ep_unaccounted_drop_pct` 统计口径一致；
  - 修复对端设备清单 `updated_ts` 非法值导致 `_refresh_merged_view()` 崩溃（改用 `_safe_float` 并限制字段长度）；
  - 统一 `markdown()` 输出的请求缓存命中率分母纳入 `cache_write`，同步补全 `_reconstruct_speed_fields` / `_sync_row_to_record` 的测速护栏与物理上限、无斜杠 BYOM 全链路隔离及增量解析器尾随空白/无换行完整 JSON 行一致性（零重复计数）；
  - Google Drive 同步下载隔离单文件损坏（跳过坏对端文件并校验非空、严格 UTF-8 与 v1/v2 schema，不中断其余健康分片），`_persist_checkpoint()` 不再中途改写 `last_attempt_at` 并在切换目录时清空旧状态；对端解码先清洗再按需 `sys.intern()`，并将对端 `device_id` 严格绑定至文件名设备 ID。
- **服务层与 MCP 加固（`magpie/service.mjs` / `scripts/gemini_usage_mcp.mjs`）**
  - `magpie/service.mjs` 新增顶层 `sanitizeMsgPaths()` 对 Worker/额度/同步错误及全部 5 处 HTTP 500 响应脱敏，放行 80 端口无端口回环 `Host`/`Origin`；
  - `magpie/service.mjs` 与 `gemini_usage_mcp.mjs` 的 `queryQuota` / `runDriveSync` 补齐 `while (settingsWritesInFlight > 0)` 写屏障；
  - MCP `queryUsage()` 在 `period="default"` 解析为具体周期后同步写入解析后周期键的微缓存，使 `ontoolresult` 静默注水在 `<1ms` 内命中缓存。
- **前端交互与统计口径修复（`ui/dashboard.js` / `ui/mcp-entry.js` / `ui/magpie-entry.js`）**
  - 修复概览 KPI / 模型列表与请求明细表全部 4 处前端缓存命中率分母遗漏 `cache_write`；
  - MCP `ontoolresult` 等待 `app.connect()` 完成后再发起静默注水，并支持 `retryWhenReady` 在后台/繁忙时自动延后补发（不受 `auto_refresh_sec === 0` 限制）；
  - 静默刷新 `await` 返回后若用户已进入拖拽/编辑/展开菜单，延后至交互结束再通过 `drainDeferredUpdates()` 渲染；开启服务端额度时延后至 `saveSettings` 落盘后再拉取额度；
  - 修复对账悬停重置墙左侧无条件重赋 `nearest = prevPt`、上图锚点纵坐标越界裁切、`[data-recon-jump-dev]` 立即展示加载态并将 `device` 纳入服务端同步校验，以及 `magpie-entry.js` 并发 401 刷新令牌去重返回。

---

## [1.1.5] - 2026-12-27

### 多设备额度对账去噪、缓冲思考测速防护、对端同步校验与全栈审计加固
- **多设备额度对账去噪与阶跃直角全覆盖（`skills/antigravity-local-usage/scripts/gemini_usage.py` / `ui/dashboard.js`）**
  - 修复双端设备在同一账号下报告不同离散刻度（如 `Mac` `90.91%`/`54.55%` vs `Sink-Air` `100.0%`/`50.0%`）且无重置时间推进时交替触发大量伪窗口重置与伪未归因扣减的问题，同时抑制 100% 满额空闲期 `reset_time` 滑动引发的幽灵重置与多余历史快照写入；
  - 对每个重置后新窗口的首个快照独立标记 `is_window_start`（透传至兼容字段 `reset_ts_ms`，保持 `points` 5 元组向后兼容），确保即使重置后首个快照处于 `active` / `<99.95%` 状态仍正确绘制阶跃直角，同时不污染 `is_clean` 校准边界语义；`since_last_change` 改在空闲抖动去噪之后计算；
  - 修复 `drawReconHover` 在悬停位于重置垂直跳变线左侧时误吸附到右侧新窗口、以及 `hoveredEp` 与吸附点 `hoverX` 不同步的问题；移除 `yPct`/`yFull` 对已被 `ctx.clip()` 裁切曲线的额外截断，保证缩放斜率与悬停红点严格重合。
- **缓冲思考测速尖峰防护、缓存迁移与增量解析边界（`gemini_usage.py`）**
  - 新增缓冲思考短尾护栏（`BUFFERED_THINKING_DECODE_MS=2500` / `BUFFERED_THINKING_TTFT_RATIO=0.75`）、最小稳态 Token 门槛（`MIN_STEADY_DECODE_TOKENS=30`）及物理上限（`MAX_DECODE_SPEED_TPS=2000.0`），并升级 `CACHE_VERSION = 16`；
  - 修复旧版绝对路径缓存键迁移时 `cache_changed = True` 在循环后被覆盖重置的问题；要求增量解析 `consumed_off == file_size` 才可落盘缓存，防止未换行半截尾部行被永久跳过；修复 `_append_private_line` 异常分支潜在双关 `fd`；补全 `MODEL_GOOGLE_GEMINI_INTERNAL_BYOM` 隔离、`claude-opus-4-0`/`claude-sonnet-4-0` 定价别名及 `cache_hit` 分母纳入 `cache_write`。
- **对端同步完整性校验、MCP 隐私脱敏与下拉菜单交互修复（`gemini_usage.py` / `scripts/gemini_usage_mcp.mjs` / `magpie/service.mjs` / `ui/mcp-entry.js` / `ui/dashboard.js` / `ui/dashboard.css`）**
  - Google Drive 下载的对端 `.json` / `.jsonl.gz` 文件在原子替换落盘与更新 `remote_files_state` 前严格校验非空、有界解压与 JSON/JSONL 语法，并在替换后收紧至 `0600` 权限；
  - 统一对 Python worker 异常、MCP `tools/call` 报错、`loadAppHtml` 兜底及 `quota.local_message` 执行路径脱敏；MCP `ontoolresult` 首次渲染后静默调用 `get_usage_data`（命中微缓存）即时还原完整本机会话 UUID；MCP 与 Magpie 服务端设置写入屏障统一升级为 `while (settingsWritesInFlight > 0)`（含 `getSettings()`）；
  - 后台静默刷新与局部额度更新不再在 `.recon-dev-dropdown` 展开期间重建 DOM 导致菜单闪烁关闭；支持点击页面任意空白处及按 `Esc`（自动恢复焦点）关闭菜单；修复设备跳转按钮瞬时切换标签并回顶，以及深色模式与窄侧栏下的菜单样式。

---

## [1.1.4] - 2026-12-27

### 额度对账曲线跨重置窗口改为阶跃直角绘制（消除无采样空窗期斜坡爬升错觉）
- **主曲线与底部缩略刷选条同步阶跃直角（`ui/dashboard.js`）**
  - 当剩余额度曲线跨越窗口重置锚点（`anchor === "reset"`）时，不再直接与上一窗口最后一个快照斜线相连（避免休眠或无采样空窗期看起来像额度在缓慢回升），改为在重置点之前水平保持上一真实值，到达重置时刻再垂直跳回 100%；
  - 底部刷选缩略图（`drawBrushCurtain`）的面积填充与折线描边，以及悬停/缩放边界求值 `evalQuotaAt()` 同步按阶跃直角语义处理，确保悬停红点、提示数值与缩放纵轴范围与曲线视觉完全一致。

---

## [1.1.3] - 2026-12-27

### 收拢「多设备额度对账」设备列表为紧凑下拉菜单
- 将「多设备额度对账」顶栏原本横向铺开的多个设备徽章收拢为单个紧凑下拉按钮（`已合并 N 台设备 · 总调用次数 ▾`），不再占用多块横向空间，也不会让单个本机徽章看起来像“只选中了单台设备”（`ui/dashboard.js` / `ui/dashboard.css`）；
- 展开下拉菜单可查看全部已同步设备与各自调用次数，并支持一键点击跳转至对应设备的「请求明细」筛选视图（支持点击外部区域或按 `Esc` 收起）。

---

## [1.1.2] - 2026-12-27

### 修复 Magpie 桌面端沙箱 iframe `Load failed`（WKWebView `Origin: null` + `Sec-Fetch-Site: cross-site`）
- **修复回环鉴权误杀合法沙箱 iframe 请求（`magpie/service.mjs`）**
  - 当 Magpie 桌面端通过 `<iframe sandbox="allow-scripts">`（不透明源 `Origin: null`）访问回环 `/api/*` 时，WKWebView 会发送 `Sec-Fetch-Site: cross-site`；仅对同时满足 `Origin: null` 且通过 `X-Page-Token` 校验的合法沙箱页面放行 `Sec-Fetch-Site` 并返回 `Access-Control-Allow-Origin: null`，对无 Token 沙箱页或恶意跨站 Origin 继续严格返回 `403`。

---

## [1.1.1] - 2026-12-27

### 隐私保护与本地服务安全加固
- **Google Drive 多设备同步最小权限与凭据安全（`docs/multi-device-sync.md` / `skills/antigravity-local-usage/scripts/gemini_usage.py`）**
  - 将多设备同步指南中的 Google Drive OAuth 权限从全盘 `https://www.googleapis.com/auth/drive` 收窄为最小权限 `https://www.googleapis.com/auth/drive.file`（仅允许访问本工具自身创建的同步目录与分片文件）；
  - 将终端登录示例中的明文 `--client-secret` 命令行参数替换为 `read -rs` 无回显输入，避免 OAuth 凭据残留在 `~/.zsh_history` / `~/.bash_history` 与进程列表；
  - 新初始化设备不再默认使用真实主机名（`socket.gethostname()`）生成 `device_name` 与 `device_id`，改为中性系统标签（`Mac` / `Linux` / `Windows` / `Device`）与匿名随机标识 `dev-<12hex>`（已有本地 `device-id` / `settings.json` / 环境变量完全保留不变）。
- **MCP 模型上下文数据最小化（`scripts/gemini_usage_mcp.mjs`）**
  - 对暴露给模型的 `show_gemini_usage` 返回体增加 `sanitizeShowStructuredContent()`：将 `requests[].conversation` 匿名化为 12 位 SHA-256 哈希、隐藏 `drive_sync.folder_id`、剔除 `devices[].platform` 并脱敏错误信息中的本机文件系统路径；仅 UI 可见的 `get_usage_data`（`visibility: ["app"]`）保持完整展示能力。
- **本地缓存权限、脱敏键名与 Magpie 回环接口鉴权（`gemini_usage.py` / `magpie/service.mjs` / `ui/magpie-entry.js`）**
  - 所有本地缓存与配置目录/文件（`records-cache-v*.json`、`settings.json`、`device-id`、`quota-history.jsonl`、`drive-traffic.jsonl`、`sync-peers/`）统一收紧为 POSIX `0700` / `0600` 权限；缓存文件键名改为脱敏相对/哈希键（无损兼容迁移历史绝对路径缓存）；所有异常/子进程报错路径统一经 `_safe_error_text()` 脱敏；对端同步 `.gz` 分片增加 64 MiB 有界解压防护；
  - `magpie/service.mjs` 全部 `/api/*`（除 `/api/health`）强制校验每启动随机 192-bit `X-Page-Token`（阻断无 `Origin` 的本机探针与未授权写入），为 HTML 响应启用每请求随机 Nonce `Content-Security-Policy` 与 `Referrer-Policy: no-referrer`，为 `/icon.svg` 启用 `default-src 'none'`，并在服务端重启后通过 `401 reload_required` 引导前端无感重载。

---

## [1.1.0] - 2026-12-20 ~ 2026-12-27

### 2026-12-27（二轮加固）· 智能 iframe 可见暂停、Buffer 逐帧解析与全栈 13 项边界修复
- **嵌入 iframe 智能可见 + 活跃感知暂停策略（`ui/dashboard.js`）**
  - 修复 Antigravity `aux_pane` 边聊边看与 Magpie 侧边栏切回标签时因 `windowFocused=false` 导致看板冻结的问题：切回可见（`mountVisible: false → true`）立即恢复并触发静默刷新，可见但失焦期间有新请求到达或面板交互自动续期 60 秒宽限，静默满 60 秒再停轮询让后端休眠至 `0 MB`；修复右键误锁焦点、恢复瞬间提前清 `pendingBgReload` 导致补刷丢失；
- **单帧 `Buffer.indexOf(0x0a)` 精确分帧与 MCP 生命周期加固（`scripts/gemini_usage_mcp.mjs` / `magpie/service.mjs` / `ui/mcp-entry.js`）**
  - 彻底替换预累加 `StringDecoder` 分帧：修复超长行丢弃后跨块 UTF-8 状态污染下一条合法 JSON-RPC 请求，以及多帧合并 chunk 误判超限强杀健康 Worker 的问题；
  - `saveSettings` / `save_settings` 改为同步拉起 `settingsWritesInFlight` 围栏并在查询入口等待在途写完成；MCP `ui/mcp-entry.js` 透传 `bypassCache -> args.fresh` 并在 `get_usage_data` schema 中声明 `fresh`；`stdin.on("end")` 等待在途异步请求完成后再关闭；重拉等待窗口扩至 `3100ms` 对齐强杀计时，`proc.stdin` 报错主动终止异常子进程；
- **后端增量解析与图表口径修正（`skills/antigravity-local-usage/scripts/gemini_usage.py` / `ui/dashboard.js`）**
  - 瞬态解析异常时主动弹出 `_tail_state[key]` 并在快返守卫校验 `errors` 防止活跃会话永久丢失；`ThreadPoolExecutor` 启动前快照 `_tail_state` 消除与主线程 LRU 淘汰的并发竞态；`_deserialize_entry_compact` 对内置模型名执行归一化统一 `records-cache-v15.json` 老 Claude 名称；`extract_effort` 支持日期后缀前的 Claude 强度提取；分桶模式折线/面积图「单次」模式按 `s.rcs` 取均值并在悬浮窗显示桶内请求数。

### 2026-12-27 · 全栈深度审计 11 项问题修复与失焦 60 秒后台暂停轮询
- **失焦窗口 / CSS 隐藏 iframe 60 秒自动停轮询（`ui/dashboard.js`）**
  - 新增 `window` focus/blur 与 `IntersectionObserver` 可见性追踪：当窗口失焦或宿主 iframe 不可见满 60 秒时自动暂停 10 秒轮询与多设备定时器（且隐藏/暂停期间异步额度与同步完成不再绕过后台态强刷，改为标记 `pendingBgReload`），确保后端 3 分钟空闲休眠真正落地至 `0 MB`；重新聚焦/切回时 0ms 立即恢复并补拉最新数据；
- **Claude 3.5 / 3.7 / 4 与 `(Thinking)` 计价与徽章修复（`skills/antigravity-local-usage/scripts/gemini_usage.py` / `ui/dashboard.js`）**
  - 补齐 `claude-sonnet-3-7` / `claude-sonnet-3-5` / `claude-haiku-3-5` 规范键名映射，扩展 `CLAUDE_VARIANT_SUFFIX` 与 `CLAUDE_VER_FIRST_RE` 以正确归一化 `(Thinking)` 括号后缀与 `claude-4-sonnet/opus`，同步适配前端徽章与固定配色；
- **磁盘缓存节流自锁、优雅休眠写盘安全与冷唤醒零重复查询（`gemini_usage.py` / `magpie/service.mjs` / `scripts/gemini_usage_mcp.mjs` / `ui/mcp-entry.js`）**
  - 修复 `UsageStore.load()` 在调用 `_save_disk_cache()` 前提前写入 `_last_async_save_mono` 导致的节流自锁，并在 `flush_disk_cache()` 中等待在途后台写线程且在 Worker `finally` 屏蔽 `SIGTERM/SIGINT`；
  - `magpie/service.mjs` 与 `gemini_usage_mcp.mjs` 将优雅休眠宽限提至 1.5s/3.0s、追踪 `exitingWorkers` 并在拉起新 Worker 前等待旧 Worker 落盘退出、补齐 `settingsWritesInFlight` 写围栏与 16 MiB 有界手动行分帧（替换无界 `readline`）、将 MCP Worker 超时提升至 30s；
  - 对齐 Magpie SSR 与 `/api/data` 的 `ensurePageFit` 参数、`HEAD /` 短路不唤醒休眠 Worker，并在 MCP `get_usage_data` 去除无条件 `bypassCache: true` 同时将 `ui/mcp-entry.js` 冷启动回退宽限提至 5s，消除冷唤醒背靠背双查询；
- **内存驻留与图表细节修正（`gemini_usage.py` / `ui/dashboard.js`）**
  - 停止对高基数 `conversation`/`cid` 调用 `sys.intern()`、改用 `type(x) is str` 安全驻留并与 `_serialized` 共享驻留引用，对 `_tail_state` 增加 64 条 LRU 上限；`_refresh_merged_view()` 浅拷贝本地记录避免破坏增量 `==` 判等；
  - 对齐 `pt_win_cost_by_id` 与 `_s_range` 的 `+1e-6s` 边界；MCP `compactSeries()` 透传 `target_slots` 修复 250 槽降采样图在「压缩空闲」下碎裂成散点的问题，并修正分桶柱状图悬浮窗与头部徽章为真实请求数 `rc`。

### 2026-12-26 · 内存治理、按需懒启动与空闲自动休眠（空闲零常驻 Python 内存）
- **取消启动期急切拉起 Python 常驻进程（`magpie/service.mjs` / `scripts/gemini_usage_mcp.mjs`）**
  - 移除 Magpie 服务启动后的 `setImmediate` 后台预热与 MCP Server 启动/握手阶段的 `triggerWarmup()`（保留 `<1 MB` 的轻量 HTML 壳预读），未打开 Gemini 用量页时常驻 Python 内存直降至 **0 MB**；
- **新增 3 分钟空闲优雅休眠与自动唤醒（`GEMINI_WORKER_IDLE_MS`）**
  - 当 Magpie 服务或 Antigravity MCP 在 3 分钟内无活跃查询（可通过 `GEMINI_WORKER_IDLE_MS` 覆盖，`0` 关闭）时，主动关闭 Python Worker 的 `stdin` 发送优雅 EOF（触发 `finally: store.flush_disk_cache()` 安全落盘后干净退出，操作系统 100% 回收全部内存页），下次打开页面时无感自动拉起；
- **解码与反序列化高频字段字符串驻留（`skills/antigravity-local-usage/scripts/gemini_usage.py`）**
  - 在 `_resolve_local_tz_slot()`、`_decode_usage_shard_v2()` 与 `_deserialize_entry_compact()` 中对高频重复字段（`model` / `raw_model` / `effort` / `day` / `device_id` / `device_name` / `agent` / `kind` / `conversation` / `speed_kind`）启用 `sys.intern()`，进一步压缩多设备活跃期内存占用。

### 2026-12-24 · 第二轮全链路深度性能优化（对账提速 5×、稳态轮询 2.7ms、单模型筛选 3.2ms、零精度损失）
- **对账引擎前缀和与零重复计算（`skills/antigravity-local-usage/scripts/gemini_usage.py`）**
  - `build_reconciliation()` 在 `_get_family_index()` 内单遍预计算完成/起始时间戳与 `pref_tok / pref_out / pref_cost / pref_ck` 前缀和数组，新增 `O(log N)` `_s_fast_totals()`；默认 `include_intervals=False` 的 Pass 1 与 Pass 2 全量 `_append_sub()` 直接走前缀和汇总，窗口内每点累计费用 `pt_win_cost_by_id` 改用 `O(log N)` 前缀和查询，且 `cost_curve` 仅对降采样后留存的 `≤260` 点执行 `round()`，配合紧凑列表版 `_summarize_interval_records()` 将 858 快照多设备冷对账从 **677.5 ms 降至 132.0 ms（5.1× 提速）** 且与 `include_intervals=True` 逐比特一致；
- **冷启动、多设备合并与零 `pathlib` 轮询减负**
  - 新增 15 分钟 UTC 槽位本地时区与日期缓存（`_ensure_local_tz_slot_cache` / `_resolve_local_tz_slot`，跨 DST 与全部 IANA 时区精确），结合 `_decode_usage_shard_v2()` 整型快路径与模型/单价预解析，消除 29,600+ 次 `.astimezone()` 与 179,000+ 次 `_safe_int()` 调用；
  - `_refresh_merged_view()` 将 `last_iso` 格式化从 14,770 次/启动降至每台设备 1 次（3 次），内联跨设备去重指纹、使用 C 级 `operator.itemgetter("ts")` 排序并将 `bounds_by_key` 压缩为单键 `(kind, dev)` 后置汇总；
  - 修复 `UsageStore.load()` 增量无变化时误写 `self._serialized[key]["sig"]`（应为 `"s"`）导致冷启动缓存失效的隐蔽问题，并对仅 WAL 签名变动且记录无变化的缓存落盘增加 10 秒节流；`transcript_files()` 与 `_file_signature()` 全面改用纯字符串路径直检与 `os.stat`，`read_drive_traffic_summary()` 按 `(日志 stat, 当日日期, 本地时区)` 缓存 30 日事件聚合——冷启动从 **1,559.8 ms 降至 455.4 ms（3.4× 提速）**，稳态热轮询从 **45.0 ms 降至 2.7 ms（16.7× 提速）**；
- **`__slots__` 融合聚合分桶与 `O(1)` 明细筛选**
  - `_finalize_aggregate()` 引入轻量 `__slots__` 累加器 `_AggAcc` 替代 19 键字典哈希并在记录数 `> 4,000` 时与 14 元素紧凑列表分桶序列单遍融合（同步缓存末日/末模型/末会话），切 `today / 7d / 30d / 单设备` 首帧从 **86.8–210.5 ms 降至 2.8–53.9 ms（3.8×–31× 提速）**；
  - `serialize_report()` 在单模型筛选时直接从 `data["models"]` `O(1)` 读取汇总并填满当前页即刻 `break`（**83.7 ms → 3.2 ms，26× 提速**），关键词搜索升级为单遍低基数元信息 + 会话缓存（**105.3 ms → 20.7 ms，5.1× 提速**）。

### 2026-12-24 · 全链路深度性能优化（常规轮询提速 40×+、对账轮询提速 100×+、零精度损失）
- **活跃会话只读字节偏移增量尾读 + SQLite 增量步查询（`skills/antigravity-local-usage/scripts/gemini_usage.py`）**
  - 新增 `_parse_file_incremental()`，按 `(st_ino, offset, 64B 尾部指纹)` 安全续读活跃 `transcript_full.jsonl` 新增行（遇截断/轮转自动回退 byte-0 全量解析），并在 SQLite WAL 更新时仅增量查询新增/未解析/末尾 5 步元数据；若 WAL 仅写入非用量事件导致记录无实质变化，直接跳过下游去重与合并，常规轮询耗时从 ~950ms 降至 ~20ms（40×+ 提速）；
- **消除两处 `O(N²)` 算法热点 + 报告与对账多级记忆化**
  - 将 `deduplicate_side_questions()` 线性 `same_call` 扫描升级为按 `(model, input, output, cache_read, cache_write)` 哈希分桶的 `O(1)` 查找（236ms → ~3ms）；
  - 将 `build_reconciliation()` 多设备慢时钟外层×内层全量扫描改为 `bisect` 窗口切片，并将 `_get_family_index` 提升至每序列单次计算、对 `rt` 解析与模型/档位归一化函数加装 `@lru_cache`（对账冷算 1,655ms → ~408ms）；
  - `_finalize_aggregate()` 改为单遍 `(model, day)` 聚合后由约 8 个模型桶汇总 `total`（消除 3× 重复字典更新）；在 `UsageStore` 新增聚合结果 `_agg_cache`、对账结果 `_recon_cache` 及 10 秒异步缓存落盘节流（退出必落盘），对账页热轮询降至 ~16ms（100×+ 提速）；
- **前端即时反馈与防重拉（`ui/dashboard.js` / `ui/magpie-entry.js`）**
  - 切周期/切页签/翻页不再强制发送 `fresh=1` 绕过服务端微缓存与并发合流（仅显式点击刷新按钮强刷）；点击周期按钮 0ms 立即高亮；引入 `AbortController` 立刻中止被新操作覆盖的在途请求。

### 2026-12-24 · 修复「压缩空闲」横轴多周分桶右溢裁切与误判空闲断点
- **修复「全部」视图累计曲线右侧被裁切致顶部大面积空白（`ui/dashboard.js`）**
  - 移除 `breakPx` 计算中会撑爆绘图宽度的 `Math.max(2.5, ...)` 强锁下限，改用严格守恒预算 `Math.min(14, maxTotalBreakPx / breakCount)` 与 `activePxBudget = Math.max(0, innerW - totalBreakPx)`，数学保证末点横坐标始终严丝合缝落在绘图区右缘内侧，杜绝高密度后半段曲线被 `ctx.clip()` 裁掉；
  - 将 `idleThresholdMs` 升级为分桶粒度感知：当后端按 `1200` 时间槽分桶（`decoded.bucketed`）时，自动按 `Math.max(baseIdleMs, (rawSpanMs / 1200) * 2.5)` 动态抬高空闲判定阈值，避免多周跨度下连续相邻的时间桶被误判为数百个空闲断点。

### 2026-12-24 · 放开 Antigravity 官方内置 Claude / GPT-OSS 统计与公开 API 计价
- **放开官方内置模型统计（保留 BYOM 隔离）**
  - 新增 `is_antigravity_builtin_model()`，将概览、请求明细、热力图与 CLI 统计范围从仅 `gemini*` 扩展为 Antigravity 全部官方内置模型（`gemini*`、`claude*`、`gpt-oss*`），同时继续严格排除带 `/` 的第三方 BYOM 模型（如 `sevenai/*`、`anthropic/*`）；同步在 `_model_matches_quota_group()` 显式排除含 `/` 的模型防止第三方调用混入官方额度对账；
  - 增强 `normalize_model()` 与 `extract_effort()`，自动归一化 Claude 的版本号点号、`thinking` / 日期后缀与档位（如 `claude-opus-5-5-high`、`claude-opus-5.5-thinking-high`、`claude-sonnet-4-5-20250929`）；
- **补全 Anthropic 官方公开 API 与 GPT-OSS 公开计价（`CACHE_VERSION = 15`）**
  - 补全 `claude-opus-5-6 / 5-5`（`$4 / $20 / $0.20 / $5`）、`claude-sonnet-5-6 / 5-5`（`$2 / $10 / $0.10 / $2.5`）、`claude-haiku-5-5`（`$0.10 / $0.50 / $0.01 / $0.125`）、`claude-opus-4-6 / 4-5`（`$5 / $25 / $0.50 / $6.25`）、`claude-sonnet-4-6 / 4-5`（`$3 / $15 / $0.30 / $3.75`）、`claude-haiku-4-5`、`claude-opus-4` / `3-7` / `3-5` 系列以及 `gpt-oss-120b`（`$0.15 / $0.60 / $0.075`）与 `gpt-oss-20b` 单价；升级 `CACHE_VERSION = 15` 自动回填历史本地缓存费用，并打通「额度对账 → Claude/GPT 窗口」的等价费用与 `每 1% 参考折算`；
- **前端 Claude / GPT-OSS 视觉徽章与专属配色**
  - 在共享前端面板（Antigravity MCP App + Magpie）为 Claude Opus（暖陶土 `Op`）、Sonnet（琥珀金 `So`）、Haiku（青碧 `Ha`）及 GPT-OSS（翡翠绿 `GP`）增加明暗双主题徽章卡片、独立曲线固定色与紧凑短标签，与 Gemini 元素周期表卡片视觉和谐且零撞色。

### 2026-12-23 · 第 8 轮全栈深度审计修复（49 项）、`series`/对账容量收敛与按日分片跨版本保护
- **跨栈容量收敛（防击穿 MCP 750 KiB / 1 MiB 轨迹上限）**
  - `_build_series()` 在请求量 `> 4,000` 条（如多周 `all` 视图）时按 `(时间槽, 模型)` 自动聚合输出带 `rc`（每桶请求数）的列式数组（保留 `mode: "per_request"` 与 100% 精确累计 Token/费用/请求数），将实盘 `all` 负载从 `702.8 KB` 长期收敛至 `~220 KB` 以下；MCP `show_gemini_usage` 超限二阶/三阶压缩升级为真实 `compactSeries()` 降采样；
  - `build_reconciliation()` 对连续平直内部采样点（如 0 消耗的 `claude_gpt` 窗口）进行无损压缩，并对早期校准段收紧展开子行上限，大幅压降多周对账体积；
- **云盘同步数据安全、跨版本兼容与 85s 预算断点续传**
  - Step 3b `mutate trash` 严格限定为**仅回收已被本机新分片取代的旧分片**（绝不删除本地缺失的历史归档分片，且 `load_errors > 0` 时完全跳过回收）；检测到仍有旧版对端（清单无 `"shards"` 字段）时自动暂缓回收当月 `YYYY-MM` 分片并在前端展示温和升级提示；
  - 新增 `85s` 同步时间预算、每 5 次操作中途检查点落盘与 Step 3b 429/401 遇错即停（单次上限 8 片），彻底消除首次迁移/跨月归并超时重传死循环；
  - 补全 Go 传输层瞬时错误（`context deadline exceeded`、`connection refused`、`http2: server sent goaway` 等）识别，仅在明确 `404`/`notFound` 时清理 `folder_id` 与哈希缓存；Step 4 按 `usage_` → `quota_` → `device_` 顺序拉取防止水位倒挂；`_load_peer_sync_files` 按对端清单 `"shards"` 仲裁月/日分片重叠；流量日志裁剪引入 5 天迟滞阈值避免每日全量重写，`span_days_cal` 改用连续跨度消除 24h01m 处 -50% 悬崖，额度历史台账增加 90 天 / 8,000 条留存上限，补齐 `NaN`/`Infinity` 与 `BrokenPipeError` 防护；
- **对账精度与一致性加固**
  - 将零调用原位副本抖动（`idle_jitter_ids`）前置过滤并统一作用于 Pass 1（`intervals`）、Pass 2（`episodes`/`sub_intervals`）与曲线图，修复 Pass 1 `plateau_anchor` 与 Pass 2 `ep_start_idx` 在瞬时抖动回弹后卡死低点的问题；消除 0 秒 `start_ts == end_ts` 尾部子行与 `-0.0`、禁止 `<0.05%` 尾差跨 `rebound` 错误折叠；加强慢时钟对端队尾拦截与跨多窗休眠取整容差；未计价校准段回退暂估 `$/1%`；
- **MCP / Magpie / Boot / 构建与前端 UI 加固**
  - 修复 `magpie/index.mjs` 并发 `stop()` + `plugin.server()` 返回垂死实例的竞态、`queryQuota`/`runDriveSync` 强刷新衔接误吞与超时翻倍、服务关闭时强杀子进程并结算在途 Promise/清理定时器杜绝幽灵复活；修复多字节 UTF-8 `StringDecoder`、尾保留 8 KB `stderr` 环与 8 MB `stdout` 上限；`boot.js` 同步异常隔离与回环主机校验；`service.mjs` 精确 MIME essence 校验与 SSR 转义缓存；`sync_installed_plugin.mjs` 符号链接自拷贝防护与前置源文件校验；
  - 修复前端 `flushPendingBlurCommit` 异步切页劫持/重复查询/双击同步重入、`#usage-search` IME 上屏清空与状态卡死、在途服务端筛选清空卡死、流量页首屏加载失败伪造全 0、`updateSettings` / 2.2s 徽章打断设置页输入、`adoptDriveSyncStatus` 跨午夜与配置重置漏更新、并发保存丢重载、`hexToRgba` 宿主 `rgb()`/`rgba()` 退化、`setData` 忽略活动页签与 `mcp-entry.js` 残留旧参数、对账同步按钮禁用态、按日分片表折叠与 `+N` 溢出标签、多指并发拖拽、`destroy()` 彻底失效、380px 窄栏滚动、输入框聚焦环及云朵图标脉冲动画。

### 2026-12-23 · 第 7 轮全栈审计修复、当月按日活跃分片（上传带宽直降 10×–30×）与按需流量加载
- **当月按日活跃分片 + 历史月归并（`usage_<dev>_YYYY-MM-DD.jsonl.gz`）**
  - 针对实盘遥测中「当月整月分片重复重传占总上传带宽 94.6%」的问题，保留历史月份（上月及更早）冻结为月分片 `usage_<dev>_YYYY-MM.jsonl.gz`，将**当月活跃数据自动按 UTC 日分片**（`usage_<dev>_YYYY-MM-DD.jsonl.gz`，单日仅约 2–6 KB，跨天后昨日分片永久哈希跳过，跨月自动归并），并尽最大努力清理云端已被取代的本机旧分片（`gdrive mutate trash`）与过期状态键，把日常上传流量再压缩 **10×–30×**；
- **按需延迟加载同步流量分析（`include_traffic` / `--no-traffic`）与轮询降载**
  - 概览、明细、对账与非流量设置页的 10 秒轮询默认省略 19+ KB 完整流量流水与分片表（仅保留 `totals` 摘要），切入「设置 → 流量监控」时再按需拉取；为 `gdrive` 可执行路径解析与 `sync-peers/` 磁盘占用扫描增加缓存，并扩展 MCP 二阶压缩裁剪 `drive_sync.traffic.recent`；
- **第 7 轮全栈审计修复（57 项 P1–P3 加固）**
  - **后端引擎、流量统计与对账**：将流量日志裁剪从 2,000 行升级为 **35 天按时留存**并对齐估算月均分母避免 3×–5.8× 低估；全面防护损坏 JSONL/对端分片异常字段；修复升级基线回填清零与删除状态后 `totals`/`windows` 矛盾；按当前本地时区重算 `d7`/`d30` 并加 `<= today` 上界；修复仅心跳上传把压缩节约率冲成 `0.0%`；修复跨多窗长休眠钳位回落、慢时钟设备污染 `max_rt_dt`、BYOM `CHECKPOINT` 误归入 Gemini、`_streaming_models_match()` 误吞回滚记录、初始平台漏记沉降锚点与 15m 轮询拖慢闭合、`<= 1.5s` 合并吞重置、`sub_intervals` `<0.05%` 尾差误标未匹配、`claude_gpt` 校准模式恒为 `empty`、`_classify_gdrive_error` 空行丢 `stdout`、`_parse_gdrive_json_output` 前置警告错解与 `_run_gdrive` 重试超预算；
  - **MCP / Magpie / 构建同步**：为 Magpie 服务增加实例代数与序列化停启保护杜绝重启竞态卡死，允许 IPv6 `[::1]` Origin；`force` 同步/额度改为无损衔接在途子进程而非强杀丢账；MCP 与 Magpie 改用 `Buffer.concat` 防多字节 UTF-8 截断、`JSON.stringify` 防缓存键碰撞、为 `stdout` 增加 `EPIPE` 安全退出、`killProcTree` 增加退出态校验、`boot.js` 增加桥接超时与兜底；`build_ui.mjs` 与 `sync_installed_plugin.mjs` 升级原子临时文件替换并补齐测试隔离；
  - **前端 UI 与交互**：修复 `.traffic-kpi-grid` 窄屏响应式断点失效、右键菜单永久锁死 `isPointerDown`、`pendingBlurCommit` 抢跑同步/翻页/切页、按需对账 4 类缓存竞态、`adoptDriveSyncStatus` 旧轮询覆盖新失败、`#usage-search` 中文 IME 打断与原地局部刷新、堆叠柱图高度溢出、空分片表与重复待定文案、多指拖拽 `pointerId` 过滤、`scheduleAutoRefresh` 隐藏页守卫、`--text-subtle` 主题变量、对账图动态 `--surface` 填充、键盘焦点提示与 ARIA 角色及 `mcp-entry.js` 安全解析。

### 2026-12-23 · 设置二级导航、云同步流量监控分析、第 6 轮全栈审计修复、按需对账加速与基础费率校准
- **设置页二级导航与 Google Drive 上传流量监控统计**
  - **设置页二级导航**：将「设置」页重构为 5 个二级子页面（`展示与界面` / `多设备与同步` / `流量监控` / `图表与偏好` / `关于与说明`），界面结构清晰，切换自动保存待提交的文本配置；
  - **本地同步流量台账与多维统计**：新增纯本地流量日志 `~/.cache/antigravity-gemini-usage/drive-traffic.jsonl`（不上传云盘、超限自动裁剪并保留全周期累计指标），完整记录每次同步（含中途失败已传字节）的上传/下载字节、gzip-9 压缩前原始字节、SHA-256 哈希跳过免传流量、耗时与实际 `gdrive` API 调用次数；
  - **流量监控分析面板**：在「设置 → 流量监控」内提供累计/今日/近 7 天/近 30 天上传下载与估算月均流量 KPI、压缩节约率与单条请求均值（`B/请求`）、近 14/30 天每日同步流量交互柱图、本机分片构成比例条与压缩效率明细表、对端设备本地缓存占用以及最近 30 次同步流水记录，支持快捷一键同步并实时刷新。
- **第 6 轮全栈审计修复（51 项 P1–P3 修复与性能加速）**（`23d9a90`）
  - **按需延迟对账与负载瘦身**：概览、请求明细与设置页首屏及 10 秒轮询默认跳过重型对账计算（`include_reconcile=False`），切入「额度对账」页再按需拉取并复用缓存；UI / MCP / Magpie 与默认 `--json` 响应省略与 `episodes` 重复的 `series[].intervals`（CLI `--reconcile` 与显式 `--include-intervals` 保留兼容），大幅降低常规刷新体积与 CPU 占用；
  - **后端对账、解析与云同步加固**：
    - `record_quota_snapshot()` 改按当前持平平台起点记录多档沉降确认里程碑（3 分钟 + 已配置静默阈值及其缓冲档位），解决静默阈值设为 10/15 分钟时 15–35 分钟空白期漏记确认锚点的问题；
    - 修复 Pass 2 空白吸收在服务端租约退款回弹后漏吞后续未归因扣减或抹除前序调用的缺陷；段尾 `< 0.05%` 残差同步归入 `sub_intervals`，确保父子汇总严丝合缝；
    - 过滤跨设备时钟漂移引发的 `reset_time` 倒退快照（`> 1h`），合并同秒不同余量快照消除 0 秒假未匹配段；从 `$/1%` 与匹配口径中排除 0 请求 `active` 段与含未计价模型的混合段；跨多窗口长休眠钳位重置原点；
    - 兼容 Python 3.9/3.10 解析 Go `RFC3339Nano` 变长小数秒；流式去重同时比对 `raw_model` 修复 DB 别名重映射导致的双倍计数；保护 BYOM 前缀模型（如 `sevenai/*`）不被裸模型名覆盖并在同步解码恢复；支持 `(Extra High)` / `(Extra Low)` 空格档位、`worker` / `orchestrator-g1-pro` 及复合 `-trial-a` 后缀归并（`CACHE_VERSION = 14`）；
    - `agy usage --json` 统一剥离 API Key 环境变量并兼容符号链接 `agy.native`；`drive_sync_interval_sec = 0` 严格仅手动触发；`gdrive` 错误分类采用 HTTP 上下文正则避免文件 ID 误判 401/429，并将 5xx 归为瞬时网络错误保留缓存；超时不再重复重试，阻塞锁放行后复核时间避免重复 CLI 调用；Go `"null"` 视为空列表、损坏 JSON 返回 `ls_parse_error` 防止误清 `sync-peers/`；`ANTIGRAVITY_DATA_ROOT` / `ANTIGRAVITY_BRAIN_ROOT` 完整生效；
  - **MCP / Magpie 服务与工程链路**：增加 `shuttingDown` 保护杜绝关闭竞态复活 Python Worker；修复 `spawn()` 同步异常污染 inflight 锁；Magpie 超过体积上限的请求体完整返回 HTTP `413` JSON 而非 `ECONNRESET`；`EADDRINUSE` 绑定失败不泄漏 `exit` 监听与后台子进程；新增 `cacheEpoch` 防止状态写操作与并发读回写陈旧缓存；放宽 `agy` / `gdrive` 外层超时；`magpie/index.mjs` 支持关闭后干净重启；补全 `lint:syntax`、`build_ui.mjs` 与 `sync_installed_plugin.mjs`；
  - **前端暗色主题、缩放交互与状态稳定性**：全部深色样式统一走系统暗色（`prefers-color-scheme: dark`）与手动切换双链路，提升按钮 WCAG 对比度并移除数百行死样式与冗余文案；拉窗帘缩放改用 Pointer Capture + 失焦收尾与共享满窗估算数据（终点与图例严格对齐、单点也可绘制），修复重置点悬停、窄窗横轴标签重叠、`isConnected` 与 `pendingBlurCommit` 并发竞态、搜索框 IME 中文输入法误触发及隐藏标签页空转轮询。
- **对账双面板重构、拉窗帘缩放、二级导航与定价校准**（`6cbe02b` ~ `931e30b`）
  - **堆叠双面板曲线与拉窗帘范围缩放**：上栏同轴对比「剩余额度 %」与「费用反推估算 %」，下栏同步呈现「反推等价满窗额度（`$`）」与独立校准点（自动隐藏 `< 0.25%` 噪声点），底部新增全览缩略图拉窗帘式左右拖拽/平移/滚轮缩放，平直区间 Y 轴自动紧缩；仅对严格零调用原位空闲反弹去噪，修复悬停叠加层遮挡；
  - **精简界面与二级导航**：合并顶栏多设备徽章与筛选器；去除对账 4 张 KPI 卡片与「距上次变化后」尾注，仅保留已追踪扣减与区间消耗单行摘要；4 选 1 按钮收进顶卡并拆分为「模型组」与「窗口周期」双组切换（移除冗余余量）；通过二级导航在「额度曲线」与「空白夹逼校准段」之间切换；
  - **基础平价模型与别名合并**：取消公开 API `>200K` 长上下文阶梯加价，按实测额度遥测将 `gemini-4-carbon` 校准为 4× Neon 基准价（`$12 / $60 / $0.60 / $12`），并合并 `gemini-pro-orchestrator-<element>` 至对应 `gemini-4-*` 基础模型。

### 2026-12-22 · 第 5 轮全面审计修复、空白期夹逼校准、双曲线对账图与多设备云盘同步
- **第 5 轮全面审计修复（15 项 P1–P3 稳定性与一致性加固）**（`f08a0cd`、`17c666f`）
  - **对账统一口径 & 瞬时回退完整追踪**：对账 KPI 卡（已追踪扣减、对账区间消耗、暂估每 1%）、导航/系列未匹配告警徽章与展开过程表全部统一到「空白夹逼校准段」口径，杜绝中途计费延时引发的假橙点与数字矛盾；新增 `last_change_pt` 修复瞬时额度回退后尾部待反映统计冻结，展开段内过程快照完整呈现正向服务端回退（`+Δ%`）与后续跳变；空白期锚点新增服务端多副本抖动去噪与 IEEE-754 浮点精度容差（`QUOTA_DELTA_MIN`），确保 5h 与周窗口时间边界与未匹配段精准对齐；
  - **多设备水位与设备名一致性**：云同步每 30 分钟心跳刷新 `device_<id>.json` 并将 Drive `modifiedTime` 纳入对端同步水位，消除空闲同伴设备误报；合并对账与分片解码统一以最新设备清单名覆盖旧月份分片里的历史主机名；
  - **Magpie `agy.native` 自动识别与跨设备额度回退**：检测到 `~/.local/bin/agy` 为 Magpie API-Key 包装脚本时自动改调同目录原生 `agy.native`（清理 API Key 环境变量），旧版 CLI 精准识别为 `cli_outdated`；本机不可用时概览油箱自动回退展示 24 小时内同步同伴的最新云端额度快照；
  - **Google Drive 网络瞬断自动重试**：`EOF` / `connection reset` / `TLS timeout` 等瞬时网络错误自动退避重试且绝不清空已缓存的 `folder_id` / 哈希，前端展示本地化友好提示并保留原始错误悬停详情；
  - **图表与交互细节打磨**：对账双曲线图补齐 `100%` 重置起点、超 300 点裁剪 `cost_curve` / `quiet_spans` 与 Canvas `ctx.clip()` 防越界；悬停支持在采样点间沿累计等价消耗曲线平滑滑动；MCP `save_settings` 补齐 `reconcile_settle_sec` Schema 并剔除只读 `device_id`；MCP 大负载增加剥离 `sub_intervals` 中间压缩台阶；`computeDataFingerprint` 补全校准指纹并修复并发静默刷新丢失 `forceReload`；CLI `--reconcile` 同步升级为空白夹逼校准段输出；修复短空白段漏算前置静默、3 秒去重保留重置时间跳变、英文边界标点、`matchMedia` 监听释放。
- **额度对账升级为「空白期夹逼校准」与双曲线可视化**（`1f99459`、`dfd7afd`）
  - 新增全设备空白沉降锚点识别（默认静默阈值 `10 分钟`，设置页支持 `3 / 5 / 10 / 15 / 30 分钟` 自由调节），将两次空白锚点之间的中途波动与官方计费延时完整夹逼吸收为校准段，区分「双重沉降校准 / 空白夹逼校准 / 边界半校准 / 进行中·未沉降 / 疑似未同步设备」；
  - `record_quota_snapshot()` 补充「扣减后的首次持平确认快照（≥ 3 分钟）」落盘机制，不增加任何 `agy` CLI 调用即可捕获双重沉降确认点；
  - 收紧重置判定逻辑：同一 `reset_time` 窗口内出现的谷歌服务端瞬时额度回退/抖动（如 `81.92% → 82.43%`）不再误判为窗口重置，由空白夹逼校准段直接吸收为净扣减；
  - 保留「每 1% 参考折算」与「满窗估算」，优先基于空白闭合校准段计算，并显式标注「非精准/非线性等价」及实测参考区间；
  - 对账图表升级为**双曲线自适应双轴图**（左轴自适应「剩余额度 %」曲线 + 右轴窗口「累计等价消耗（`$`）」曲线 + 空白沉降期背景带与锚点高亮）；
  - 对账明细默认按空白夹逼校准段展示，点击单段可展开边界静默时长、设备/模型占比及段内折叠的原始 5 分钟过程快照；
  - `scripts/sync_installed_plugin.mjs` 同步本地插件后自动尝试调用 `RefreshMcpServers` 热重载 Antigravity MCP 服务。
- **多设备额度台账与「额度对账」视图**（`0f7fb33`、`8237415`、`fedc31c`、`2ecc7e6`）
  - 新增本地额度历史台账 `quota-history.jsonl` 与顶部「额度对账」独立标签页，提供双轴 Canvas 曲线（剩余额度 % + 区间估算费用）、逐区间展开明细、疑似未同步设备告警及每 `1%` 额度折算校准；
  - 新增顶部多设备筛选器（全部设备 / 仅本机 / 单台设备），优化导航栏响应式单行布局，去除重复告警文案与对账头部冗余副标题。
- **Google Drive 毫秒无损元数据分片同步与个人 GCP 统一路径**（`0f7fb33`、`a1943d6`、`074d6d9`、`99ef7be`、`22b86c6`）
  - 通过官方 `gdrive` CLI 按设备与月份分片双向同步计量元数据（零对话正文、零写冲突）；
  - 升级至 v2 毫秒级列式差分 JSON + `gzip-9` 压缩（12 位 `blake2b` 匿名化会话哈希，云端体积缩减约 75%，约 `17 B/请求` 且全字段零精度损失）；
  - 全入口统一优先解析独立 `gdrive` 二进制并显式跳过 Antigravity 宿主共享项目代理（`plugin_cli_shims`），确保 Antigravity UI、Magpie 与 CLI 均走个人 GCP 项目配额；
  - 加固频控与并发保护：修复跨重置后失败反复调用 `agy`、新增 POSIX `fcntl.flock` 跨进程文件锁、自动同步遇 403 快速退避、去除设备清单易变计数以减少写请求。
- **第 4 轮全面审计修复**（`b204e5f`）
  - 修复跨窗口重置漏判（含重置后消耗更大及 `99.7% → 100%` 微小重置），对账改按完成时间对齐并从 `$/1%` 分母排除未计价区间；
  - 本机 `device-id` 独立持久化至 `~/.config/antigravity-gemini-usage/device-id`，跨主机名/VPN/扩展坞变动及重置设置不漂移；
  - 修复切换 Drive 目录失败时复用旧 `folder_id`、升级 `gdrive readonly ls --max 0` 全量列举；
  - 为 `agy` / `gdrive` 子进程启用独立进程组与 `SIGTERM` 联动终止，杜绝孤儿进程；
  - 加固 Magpie `/api/quota` 与 `/api/sync` 为 `POST` + JSON + CSRF 校验；修复关闭自动刷新后同步结果未重载、非 JSON CLI 忽略 `--device`、前端搜索漏 `device_name`、过期 `.cache-*.tmp` 孤儿清理与 Windows SQLite URI 兼容性。
- **仓库结构规范化与完整文档体系**（`2e22afb`）
  - 新增 [多设备同步与个人 GCP OAuth 配置指南](docs/multi-device-sync.md)、[仓库结构与架构说明](docs/architecture.md)、`LICENSE`、根目录 `package.json`、`.editorconfig` 与 `scripts/sync_installed_plugin.mjs`；更新 `README.md`、`magpie/README.md` 与 `magpie/package.json`。

### 2026-12-21 · 服务端额度油箱、概览 Bento 视觉重构与近 1 小时窗口
- **服务端剩余额度异步展示**（`a78df04`、`c418f4d`、`08f3f0e`、`6aa81a5`、`fd3ccbc`）
  - 通过独立后台进程调用官方 `agy usage --json` 异步查询并展示 Gemini 与 Claude/GPT 5 小时/周剩余额度与重置倒计时（5 分钟冷却、零凭据接触、不阻塞本地首屏）；
  - 迭代为汽车仪表盘油箱图标（按剩余比例着色）并整合进「估算费用」卡片下方。
- **概览 Bento 卡片重构与图表能力扩展**（`7a40e52`、`cddf86f`、`d0d6c79`、`1ef4827`、`b2cba8e`、`740e84d`、`3052f5c`、`2e7082e`、`523464f`、`1d5eb5e`、`b3552ed`、`1e634f6`、`a410bab`、`78f5e5d`、`6e8571b`、`450f299`、`b11f67c`）
  - 概览左卡整合分模型缓存命中率与输出速度并支持点击筛选，中卡升级为自适应放大的 Token 构成交互环形图，右卡紧缩 12 周热力图消除留白与日期裁剪；
  - 分析图表新增「缓存命中率」（支持 90–100% 分段高区展开）与「首字/总耗时」双轴对照模式；
  - 新增「近 1 小时（`1h`）」滚动时间范围（覆盖 CLI、MCP、Magpie 与 UI）；
  - 全尺寸元素图标统一展示原子序数，并合并 `worker` / `orchestrator` / `trial` 别名至基础 Hydrogen / Argon 模型。

### 2026-12-21 · 智能静默自动刷新与思考 Token 拆分稳态测速
- **智能静默自动刷新**（`3d6a935`）
  - 默认每 10 秒（支持关闭 / 5s / 10s / 30s）及切回前台时静默同步，数据未变跳过 DOM 重绘，页面隐藏、正在输入或停留在设置页时自动暂停。
- **稳态测速与图表纵轴优化**（`4e44d78`、`edc016f`）
  - 解析本地 protobuf 中的 `thinking_tokens` / `answer_tokens` 拆分，无思考摘要时仅用正文 Token 计算稳态解码速度，并加入短尾解码（`<1s`、TTFT 占比 `>90%` 或思考摘要后 `<1.5s`）保护；
  - 收紧图表 Y 轴自动刻度步长，消除顶部过度留白。

### 2026-12-21 · 元素周期表图标、独立设置页、服务端分页与第 3 轮审计
- **元素图标、独立设置页与推理档位着色**（`d428362`、`6700977`、`86aa258`、`2fe2133`、`6b0ca2e`）
  - 请求明细新增周期表元素图标（支持元素图标 / 图标+名称 / 经典圆点三种样式）与 5 级推理档位语义着色；
  - 新增独立「设置」页并将配置持久化至 `~/.config/antigravity-gemini-usage/settings.json`（不依赖 Magpie 亦可独立运行）；
  - 将 MCP 设置工具精简命名为 `save_settings` 以满足 Antigravity 64 字符工具名上限；映射 `flash-worker` / `orchestrator` 底层模型与计价。
- **请求明细服务端分页**（`e9b4a63`、`23c1206`）
  - 改为服务端滑窗分页，支持 `←` / `→` 方向键快速翻页、页码跳转与自由输入每页显示条数（`1–500`，默认 `15`）。
- **第 3 轮审计修复**（`c12c55f`）
  - 修复分页窗口对齐、MCP Schema、本地服务 Host/CSRF 安全校验，并按官方文档补入 `gemini-4-helium` 1M 全上下文统一定价。

### 2026-12-21 · 第 1–2 轮深度审计、WAL 只读安全与明细语义着色
- **第 1 轮审计修复**（`a57cf3d`）
  - 加固 Antigravity SQLite WAL 只读安全性：干净关闭无 `-wal/-shm` 时经安全检查再回退 `immutable=1` 只读 `pread()`，绝不破坏宿主数据库与缓存；
  - 纳入 `SYSTEM / CHECKPOINT` 上下文压缩调用计费，补齐 `>200K` 长上下文阶梯计价；修复前后端多处解析与边界缺陷。
- **视觉紧凑化、语义着色与纯工具测速口径**（`537bb7a`、`718bb87`、`4517858`、`68755a3`、`7793d6f`、`834f75c`）
  - 压缩概览卡片纵向高度、简化输入列标题、为首字耗时与缓存命中率增加语义着色；
  - 纯工具调用保留明细端到端吞吐同时排除于均速与速度图表外，附界面口径说明并修复展开行排版重叠。
- **第 2 轮审计修复**（`03334d7`）
  - 带短思考摘要的工具调用归为端到端测速、增强跨会话确定性去重、自动清理旧版磁盘缓存、切换周期后自动清除无数据选中模型。

### 2026-12-20 ~ 2026-12-21 · 仪表盘重构、逐请求 Canvas 曲线与毫秒级缓存
- **视觉重构、自定义日期与启动加速**（`074dcd8`）
  - 全面重构 Antigravity 与 Magpie 仪表盘 UI，移除 Agent 拆分维度，支持自定义起止日期；引入常驻异步 Python Worker、请求合并与磁盘增量缓存大幅提升启动速度。
- **逐请求高精度 Canvas 曲线与空闲压缩**（`5f3f706`、`bc82416`）
  - 升级为逐请求绘点（区分累加指标累计/单次走势与瞬时指标）、列式差分编码、HiDPI 双层 Canvas 与 `O(log N)` 悬停追踪；支持「压缩空闲」折叠无请求长空白区间。
- **多页拆分、12 周热力图与解析加速**（`d01d45d`、`746ec92`、`f3f5335`、`62bfd62`、`c798153`、`3a94207`）
  - 以嵌入式 12 周热力图替代请求数卡片，将「概览」与「请求明细」拆分为独立标签页；
  - 修复活跃 WAL 耗时丢失、回滚 `step_index` 复用冲突、缓存自失效（热查询降至 `<5ms`）及筛选历史模型时明细表为空的问题（改为服务端预筛选）。

---

## [1.0.0] - 2026-12-20

### 初始发布（`4c6f130`）
- 首次发布同时支持 **Antigravity 原生插件（MCP App + `/antigravity-local-usage` Skill）** 与 **Magpie 页面插件** 的本地 Gemini 用量统计工具；
- 支持只读解析本地 `transcript_full.jsonl` 与 `conversations/<id>.db`，提供 Side question 去重、Token/缓存命中率/输出速度/首字耗时统计、按模型与每日拆分及本地公开价目费用估算。
