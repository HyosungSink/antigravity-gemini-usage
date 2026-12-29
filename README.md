# Antigravity Gemini Usage（Gemini 用量）

一个同时支持 **Antigravity 原生插件（MCP App + Skill）** 与 **Magpie 页面插件** 的 Gemini 用量观测与多设备额度对账工具。

- **默认只读、零凭据接触**：只读解析本机 Antigravity 会话日志与 SQLite 数据库，绝不读取 OAuth/API Key，也不写入 Antigravity 数据；
- **高精度本地指标**：支持逐请求曲线、缓存命中率高区展开、思考/正文 Token 拆分稳态测速、周期表元素图标与语义着色、服务端滑窗分页；
- **可选服务端额度与多设备对账**：严格委托官方 `agy` / `gdrive` CLI 查询 5 小时与周额度油箱，并通过 Google Drive 同步**纯计量元数据**（零对话正文），还原多台设备的消耗占比与每 `1%` 额度的真实折算成本。

> **相关文档**：
> - [多设备同步与个人 Google Cloud OAuth 配置指南](docs/multi-device-sync.md)（含单机授权、接入第二台机器、隐私与排查）
> - [仓库结构与架构说明](docs/architecture.md)（含目录结构、WAL 只读安全与开发者命令）
> - [更新日志](CHANGELOG.md)

---

## 核心功能

- **四标签独立视图**：顶部提供「概览」「请求明细」「额度对账」「设置」四个独立视图，支持 `近 1 小时 / 今天 / 近 7 天 / 近 30 天 / 全部 / 自定义日期` 与多设备筛选。
- **缓存命中率与分模型测速**：概览 Bento 卡片融合分模型缓存命中率与输出速度、Token 构成交互环形图、估算费用与服务端额度油箱、近 12 周热力图。
- **逐请求高精度图表**：支持 Token、费用、请求、缓存命中率（90–100% 高区展开）、输出速度、首字/总耗时双轴对照；支持「累计 / 单次」切换与「压缩空闲 / 真实时间」横轴模式（4,000 条以内逐点无损，超长多周视图自动按槽聚合且 100% 保持累计口径精确）。
- **稳态测速与思考 Token 拆分**：解析本地 protobuf 中的思考 Token 与正文 Token 拆分；无思考摘要的常规回复按正文 Token 计算解码速度以避免静默思考虚高；纯工具调用、异常/中断（`ERROR`/`CANCELED`）与短尾解码（解码 `< 1s`、有效输出 `< 150 token`、首字占比 `> 90%` 或短思考摘要 `< 1.5s`）在明细中保留端到端吞吐，不污染稳态均速、耗时与速度曲线。
- **元素周期表图标与语义着色**：请求明细支持「元素图标 / 图标 + 名称 / 经典圆点」三种风格，并为推理档位（`minimal` / `low` / `medium` / `high` / `xhigh`）、缓存命中率、首字耗时与总耗时提供可开关的语义着色；支持自定义每页条数（`1–500`，默认 `15`）与 `←` / `→` 方向键快速翻页。
- **服务端额度与多设备对账（可选）**：
  - 通过官方 `agy usage --json` 异步查询并展示 Gemini 与 Claude/GPT 模型组的 5 小时/周剩余额度与重置倒计时（若 `~/.local/bin/agy` 为 Magpie API-Key 包装脚本，自动优先探测同目录原生 `agy.native` 并清理 API Key 环境变量；本机不可用时概览油箱可自动回退展示 24 小时内的远端同步设备额度快照），按 `5 / 10 / 15 分钟` 周期在页面打开时记录变化台账（无后台常驻守护进程）；
  - 通过官方 `gdrive` CLI 以毫秒级 v2 列式差分 + gzip-9 分片同步多台机器的**纯计量元数据**（历史月份冻结为月分片、当月活跃数据自动按 UTC 日分片以减少 10×–30× 日常重传，约 `17 B/请求`，零对话正文、零写冲突，内置网络瞬断自动重试），并在「设置 → 流量监控」二级页面按需加载累计/今日/7d/30d 上传下载流量、压缩节约率、SHA-256 增量免重传节约、每日流量趋势、本机分片体积拆解与最近同步流水分析；
  - 采用**空白期夹逼校准**与同步堆叠双面板曲线（上栏「剩余额度 % + 费用反推估算 %」、下栏「反推等价满窗额度 `$`」），配备底部全览**拉窗帘式范围缩放/平移导航条**、模型组/窗口双组切换与「额度曲线 / 空白夹逼校准段」二级导航，自动吸收服务端计费延时、原位零调用反弹与租约回退抖动，还原各设备贡献与每 `1%` 参考折算区间（基于平价基础费率估算，不含 `>200K` 阶梯加价，并显式标注非精准/非线性）。

---

## 快速安装

仓库已预构建 `assets/usage-app.html` 与 `magpie/static/*`，终端用户安装**无需执行 `npm install`**。

### 1. 安装为 Antigravity 插件

```sh
git clone https://github.com/HyosungSink/antigravity-gemini-usage.git
agy plugin install ./antigravity-gemini-usage
agy plugin list
```

也可直接放到工作区的 `.agents/plugins/` 或全局的 `~/.gemini/config/plugins/`。安装后：
- 可从 Antigravity Plugins 侧栏打开全页视图，或在对话右上角侧栏查看；
- 可在对话中输入 `/antigravity-local-usage` 或自然语言（如「查看最近 7 天的 Antigravity Gemini 用量」）输出 Markdown 统计表。

### 2. 安装为 Magpie 页面插件

```sh
magpie plugin add ./antigravity-gemini-usage/magpie
```

安装后会在 Magpie 侧栏提供独立的 Gemini 用量页面，与 Antigravity 共用同一份本地设置、设备 ID 与同步缓存（不安装 Magpie 亦可完全独立在 Antigravity 中使用）。

---

## 多设备同步与额度对账（简明步骤）

1. 在 Antigravity 插件市场安装官方 **Google Drive** 插件（用于提供 `gdrive` 可执行文件）；
2. 创建一次个人 Google Cloud 桌面 OAuth 客户端（启用 Google Drive API、将 OAuth 应用发布为**生产模式**避免 7 天过期），在终端用个人 Client ID/Secret 运行一次 `gdrive auth login`（仅申请最小 3 个 scope：`drive`、`userinfo.email`、`openid`）。插件全入口统一走你的个人 GCP 项目，不使用官方默认共享 OAuth 项目；
3. 接入第二台机器时，安装本插件与官方 Google Drive 插件，用**同一套个人桌面 OAuth Client ID/Secret** 跑一次 `gdrive auth login` 登录同一 Google 账号，保持云盘目录名为默认 `AntigravityGeminiUsage`，打开插件即可自动双向合并与对账。

完整图文级操作步骤、验证命令与排查指南见：**[docs/multi-device-sync.md](docs/multi-device-sync.md)**。

---

## 读取范围与命令行用法

本插件默认只读扫描以下本机 Antigravity 目录的 `transcript_full.jsonl` 与对应 `conversations/<id>.db`：

- `~/.gemini/antigravity/brain`
- `~/.gemini/antigravity-insiders/brain`
- `~/.gemini/antigravity-cli/brain`
- `~/.gemini/antigravity-acp/brain`

命令行常用示例：

```sh
# 查看最近 7 天汇总（支持 1h / today / 7d / 30d / all / custom）
python3 skills/antigravity-local-usage/scripts/gemini_usage.py --period 7d

# 按自定义日期或设备筛选（all / local / <device_id>）
python3 skills/antigravity-local-usage/scripts/gemini_usage.py --period custom --start 2026-12-01 --end 2026-12-22 --device all

# 采样服务端额度 / 触发云盘同步 / 输出多设备额度对账表
python3 skills/antigravity-local-usage/scripts/gemini_usage.py --quota
python3 skills/antigravity-local-usage/scripts/gemini_usage.py --sync-drive --force
python3 skills/antigravity-local-usage/scripts/gemini_usage.py --reconcile
```

---

## 项目结构与本地开发

```text
├── plugin.json / mcp_config.json         # Antigravity 插件与 MCP 清单
├── skills/antigravity-local-usage/       # Skill 定义与核心单源 Python 引擎
├── scripts/                              # MCP stdio 服务、UI 构建与本地同步脚本
├── ui/                                   # 共享前端源码（dashboard.js / dashboard.css）
├── assets/                               # 预构建单文件 MCP App HTML 与图标
├── magpie/                               # Magpie 页面插件（service.mjs + 预构建产物）
├── docs/                                 # 多设备同步指南与架构文档
└── tests/                                # 单元测试与端到端集成测试
```

本地开发与验证命令（详见 [docs/architecture.md](docs/architecture.md)）：

```sh
npm run ui:install   # 首次安装 esbuild 等构建依赖
npm run check        # 语法检查 + 重建双端产物 + 跑完全部单元测试与集成测试
npm run sync:local   # 同步最新产物到本地 Antigravity 插件并自动热重载 MCP 服务
```

## License

[MIT](LICENSE)
