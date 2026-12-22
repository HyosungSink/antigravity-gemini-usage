# Gemini 用量

这是一个同时支持 **Antigravity 原生插件** 和 **Magpie 页面插件** 的项目。

Antigravity 版本会出现在 Antigravity App 的 Plugins 侧栏，提供一个 Gemini 用量 MCP App，可从 Plugins 侧栏打开全页视图，也可在会话旁打开侧栏视图。它同时包含 `/antigravity-local-usage` Skill 命令，把统计结果直接显示在当前会话里。

它读取以下本地会话目录中的 `transcript_full.jsonl`，并只读打开对应的 `conversations/<id>.db` 补充模型和耗时：

- `~/.gemini/antigravity/brain`
- `~/.gemini/antigravity-insiders/brain`
- `~/.gemini/antigravity-cli/brain`
- `~/.gemini/antigravity-acp/brain`

默认只读解析本地会话数据，不触碰任何 OAuth、API Key 或凭据文件，也不写入 Antigravity 数据库；可选的服务端剩余额度与多设备对账严格委托给官方 `agy` / `gdrive` CLI（云盘同步仅上传高压缩比计量元数据与匿名会话哈希，绝不上传任何对话正文）。统计内容包括请求数、输入/输出 Token、缓存命中率、加权输出速度、首字耗时、按模型拆分、近 12 周每日用量热力图、分页请求明细（支持周期表元素图标、推理档位着色与 `←` / `→` 方向键快速翻页）、多设备额度对账、独立设置页与本地费用估算。

## 功能与设置

- **四标签独立视图**：顶部导航提供「概览」「请求明细」「额度对账」「设置」四个页面，支持「近 1 小时 / 今天 / 近 7 天 / 近 30 天 / 全部 / 自定义日期」及多设备筛选。
- **稳态测速与思考 Token 拆分**：解析本地 protobuf 中的思考 Token 与正文 Token 拆分；无思考摘要的常规回复按正文 Token 计算解码速度以避免静默思考虚高，纯工具调用与短尾解码（解码 `< 1s`、首字占比 `> 90%` 或短思考摘要 `< 1.5s`）在明细中保留端到端吞吐（保留普通回复的真实首字耗时），不计入稳态均速与速度曲线。
- **周期表元素图标与语义着色**：请求明细支持「元素图标 / 图标 + 名称 / 经典圆点」三种展示风格，并为推理档位（`minimal` / `low` / `medium` / `high` / `xhigh`）、缓存命中率、首字耗时与总耗时提供可开关的语义着色。
- **服务端滑窗分页**：支持自由输入每页显示条数（`1–500`，默认 `15`）、页码快速跳转与 `←` / `→` 方向键翻页。
- **智能静默自动刷新**：默认每 `10 秒`（设置页支持 `关闭 / 5 秒 / 10 秒 / 30 秒`）及切回前台时静默拉取最新数据；数据未变化时不重绘界面，页面隐藏、切至设置页或正在输入时自动暂停。
- **服务端剩余额度显示与多设备对账（可选）**：在概览「估算费用」卡片内通过独立后台进程调用官方 `agy usage --json` 异步查询并展示 Gemini 与 Claude/GPT 模型组的 5 小时/周剩余额度油箱与重置倒计时（页面打开时按 `5 / 10 / 15 分钟` 周期自动检查并记录额度变化台账，无后台常驻任务，零凭据接触；未安装新版 `agy` CLI 时自动静默隐藏）。
- **Google Drive 多设备元数据云同步（可选）**：委托官方 Google Drive 插件的 `gdrive` CLI 将各机器的用量与额度台账按设备与月份分片写入同一云盘目录（默认 `AntigravityGeminiUsage`），采用毫秒级 v2 列式差分 + gzip-9 压缩，仅同步计量元数据、零对话正文、零冲突合并，自动还原每段额度下降的各设备占比与每 `1%` 额度折算消耗。
- **本地设置持久化**：偏好设置原子保存于 `~/.config/antigravity-gemini-usage/settings.json`，稳定设备标识持久化于 `~/.config/antigravity-gemini-usage/device-id`；不依赖 Magpie 即可在 Antigravity 中独立使用，同时安装 Magpie 时自动共用同一份配置与缓存。

## 性能与缓存

- 按会话维护增量解析缓存（默认位于 `~/.cache/antigravity-gemini-usage/`，校验 `transcript_full.jsonl`、`.db` 及 `.db-wal` 的修改时间与大小），结合内存预排序与 `bisect` 二分切片，只重解析发生变化的活跃会话。
- 趋势图支持**逐请求绘点**（区分累加指标的累计/单次走势与瞬时指标的无归零采样），采用列式差分编码、HiDPI 双层 Canvas、像素列 Min-Max 峰值保真压缩与 `O(log N)` 二分悬停追踪，全量数千请求下切换与交互仅需数毫秒。
- Antigravity MCP 服务与 Magpie 本地服务均采用常驻异步 Python Worker、请求合并与后台预热，视图打开与范围切换通常在数十毫秒内完成。

## 开发与构建 UI

`assets/usage-app.html` 与 `magpie/static/*` 已预构建提交在仓库中，终端用户安装无需执行 `npm install`。修改 `ui/` 源码后重新构建：

```sh
npm --prefix ui install
node scripts/build_ui.mjs
```

## 安装

从插件目录运行：

```sh
agy plugin validate --strict /path/to/gemini-antigravity-usage-plugin
agy plugin install /path/to/gemini-antigravity-usage-plugin
agy plugin list
```

也可以把插件目录放进当前工作区的 `.agents/plugins/`，或全局的 `~/.gemini/config/plugins/`。

## Magpie 页面插件

Magpie 版本位于 `magpie/`，共享同一份本地读取和 Side question 去重脚本：

```sh
magpie plugin add /path/to/gemini-antigravity-usage-plugin/magpie
```

安装后会在 Magpie 的插件侧栏提供独立用量页面。

## 使用

在 Antigravity 会话中输入：

```text
/antigravity-local-usage
```

也可以输入“查看最近 7 天的 Antigravity Gemini 用量”“统计今天的 Gemini 缓存命中率”等自然语言请求。Skill 会把 Markdown 统计表显示在当前会话中。

在 Antigravity 的 Plugins 侧栏打开「Gemini 用量」即可进入独立统计页面。MCP App 也会在工具调用后提供会话旁的侧栏视图。

支持 `1h`、`today`、`7d`、`30d`、`all` 以及自主选择起止日期（`--start YYYY-MM-DD` / `--end YYYY-MM-DD`），并支持 `--device all|local|<device_id>`、`--quota`、`--sync-drive` 与 `--reconcile` 多设备对账命令。
