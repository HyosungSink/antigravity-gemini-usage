# 仓库结构与架构说明

本文档说明仓库的目录组织、单源构建链路、只读安全设计与开发者工作流。

---

## 目录结构

```text
antigravity-gemini-usage/
├── docs/
│   ├── multi-device-sync.md              # 多设备 Google Drive 同步与个人 OAuth 配置指南
│   └── architecture.md                   # 本文档：仓库结构、架构与开发规范
├── skills/antigravity-local-usage/
│   ├── SKILL.md                          # Antigravity /antigravity-local-usage Skill 定义
│   └── scripts/gemini_usage.py           # 核心单源引擎：解析、缓存、统计、额度查询、Drive 同步与对账
├── ui/
│   ├── dashboard.js                      # 共享前端仪表盘（Antigravity MCP App 与 Magpie 共用）
│   ├── dashboard.css                     # 共享样式、暗色主题与响应式断点
│   ├── mcp-entry.js                      # Antigravity MCP App 宿主适配入口
│   ├── magpie-entry.js                   # Magpie 页面插件适配入口
│   └── package.json                      # UI 打包依赖（esbuild、@modelcontextprotocol/ext-apps）
├── scripts/
│   ├── gemini_usage_mcp.mjs              # Antigravity MCP stdio 服务（mcp_config.json 入口）
│   ├── build_ui.mjs                      # 单源构建脚本：打包双端 UI 并同步 Magpie Python 副本
│   └── sync_installed_plugin.mjs         # 将仓库构建产物同步到本机已安装的 Antigravity 插件目录
├── assets/
│   ├── logo.svg                          # Antigravity 插件图标
│   └── usage-app.html                    # 预构建单文件 MCP App HTML（终端用户免 npm install）
├── magpie/
│   ├── package.json                      # Magpie 页面插件清单
│   ├── README.md                         # Magpie 插件安装说明
│   ├── index.mjs                         # Magpie 服务注册入口
│   ├── service.mjs                       # 本地 HTTP 服务（SSR 首屏注入 + CSRF 防护）
│   ├── page/                             # Magpie iframe 引导页与图标
│   ├── scripts/gemini_usage.py           # 由 build_ui.mjs 自动同步的后端脚本副本
│   └── static/                           # 由 build_ui.mjs 自动构建的静态前端产物
├── tests/
│   └── test_gemini_usage.py              # Python / MCP / Magpie 端到端单元测试套件
├── plugin.json                           # Antigravity 插件清单
├── mcp_config.json                       # Antigravity MCP 服务配置
├── package.json                          # 根目录开发脚本入口（private）
├── CHANGELOG.md                          # 版本更新记录
├── LICENSE                               # MIT 许可证
└── README.md                             # 项目主页文档
```

---

## 核心架构与数据流

```mermaid
flowchart LR
  subgraph Sources["只读本地数据源"]
    JSONL["transcript_full.jsonl"]
    DB["conversations/*.db (只读 WAL 安全)"]
    AGY["官方 agy usage --json"]
    GDRIVE["官方 gdrive CLI (元数据分片)"]
  end

  subgraph Core["核心引擎（单源）"]
    PY["skills/.../gemini_usage.py\n(CLI / 常驻 --worker / 跨进程文件锁)"]
    CACHE["~/.cache/antigravity-gemini-usage/\nrecords-cache / quota-history / drive-traffic / sync-peers"]
    CFG["~/.config/antigravity-gemini-usage/\nsettings.json & device-id"]
  end

  subgraph Hosts["双端宿主服务"]
    MCP["scripts/gemini_usage_mcp.mjs\n(Antigravity MCP App)"]
    MAG["magpie/service.mjs\n(Magpie 本地 HTTP 服务)"]
  end

  subgraph UI["共享可视化前端 (ui/dashboard.js)"]
    APP1["assets/usage-app.html"]
    APP2["magpie/static/{app.js,style.css}"]
  end

  JSONL --> PY
  DB --> PY
  AGY --> PY
  GDRIVE <--> PY
  PY <--> CACHE
  PY <--> CFG
  PY <--> MCP
  PY <--> MAG
  MCP --> APP1
  MAG --> APP2
```

### 关键工程设计

1. **单源维护（Single Source of Truth）**
   - 后端逻辑只改 `skills/antigravity-local-usage/scripts/gemini_usage.py`；
   - 前端界面只改 `ui/`；
   - 运行 `npm run build`（即 `node scripts/build_ui.mjs`）会自动生成 `assets/usage-app.html`、`magpie/static/*` 并同步 `magpie/scripts/gemini_usage.py`。切勿手改自动生成产物。

2. **Antigravity SQLite WAL 绝对安全只读**
   - 永远先以 `file://...?mode=ro` + `PRAGMA query_only=ON; PRAGMA busy_timeout=2500` 打开会话数据库；
   - 当 Antigravity 干净关闭并截断 WAL（无 `-shm` 且无非空 `-wal`）导致 `?mode=ro` 无法创建 `-shm` 报 `OperationalError` 时，才会经 `_wal_absent_or_empty()` 二次核验后使用 `immutable=1` 纯只读 `pread()`，读完再复核 WAL 未出现变更才允许缓存；
   - 全程不创建、不修改、不锁写任何 Antigravity 数据库文件。

3. **性能与低开销调用控制**
   - **增量会话缓存**：校验 `transcript_full.jsonl`、`.db` 和 `.db-wal` 的 `(mtime_ns, size)`，只重解析活跃会话，内存预排序 + `bisect` 切片实现毫秒级切换；
   - **逐请求列式编码与双层 HiDPI Canvas**：`O(log N)` 二分悬停追踪 + 像素列 Min-Max 峰值压缩；
   - **进程组管理与跨进程锁**：`agy` / `gdrive` 调用受 POSIX `fcntl.flock`（`.quota.lock` / `.drive-sync.lock`）与独立进程组保护，避免 Antigravity 与 Magpie 并行重复调用或终止后遗留孤儿进程。

4. **本地配置与缓存文件**
   - `~/.config/antigravity-gemini-usage/settings.json`：UI 偏好与同步配置（原子写入）；
   - `~/.config/antigravity-gemini-usage/device-id`：本机稳定设备 ID（跨主机名/VPN/重置保持不变）；
   - `~/.cache/antigravity-gemini-usage/`：解析缓存、额度缓存、额度历史台账 `quota-history.jsonl`、同步状态 `drive-sync-state.json`、35 天同步流量日志 `drive-traffic.jsonl` 及远端对端分片 `sync-peers/`。

---

## 开发者工作流

```sh
# 1. 安装前端构建依赖（仅开发时需要；终端用户安装插件无需执行）
npm run ui:install

# 2. 修改 ui/ 或 gemini_usage.py 后一键检查语法、重新构建并跑完所有测试
npm run check

# 3. 单独构建产物 / 单独运行测试
npm run build
npm test

# 4. 将最新构建同步到本机已安装的 Antigravity 插件目录
npm run sync:local
```

每次提交前建议运行 `npm run check`，统一验证：
- 所有 `.mjs` 与 `.js` 源码脚本语法正确；
- `npm run build` 生成的预构建产物与源码保持一致；
- 全部单元测试与 MCP / Magpie 集成测试通过。
