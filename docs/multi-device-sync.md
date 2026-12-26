# 多设备同步与个人 Google Cloud OAuth 配置指南

本插件支持通过官方 **Google Drive 插件 (`gdrive` CLI)** 在多台机器之间双向同步用量计量元数据与服务端额度台账，自动完成多设备汇总与「额度对账」。

> **隐私保证**：本插件仅通过官方 `gdrive` CLI 同步计量元数据（时间戳、模型、Token 计数、耗时、额度快照与 12 位 `blake2b` 匿名化会话哈希），**绝不上传任何对话正文、提示词、思考内容、文件路径或凭据文件**。

---

## 为什么统一使用个人 Google Cloud OAuth？

本插件的多设备额度对账功能本身依赖你自己的 Google Cloud 项目与 Google Drive 空间，**不依赖、也不回落到 Antigravity 官方默认的共享 OAuth 项目**（`plugin_cli_shims`）。使用个人 Google Cloud 项目配合 `gdrive auth login` 有三个核心优势：

1. **独享 Google Drive API 配额**：彻底告别共享项目 403 限流，读写秒级完成。
2. **发布为生产模式（Production）**：避免测试模式下 Refresh Token 每 7 天失效导致反复重新登录。
3. **最小化权限范围（Minimal Scopes）**：仅申请 `drive.file`（仅可读写本 OAuth 客户端自建的目录与同步分片，无法访问云盘中其他任何私人文件）、`userinfo.email`、`openid` 三个最小权限 scope，零多余权限。

> 整个 Google Cloud 项目配置**只需在第一台机器前操作一次**，后续接入第二台、第三台机器直接复用同一组桌面应用 Client ID / Client Secret 即可。

---

## 第一步：创建个人 Google Cloud 项目与桌面 OAuth 客户端（仅需一次）

1. **新建项目**
   - 打开 [Google Cloud Console](https://console.cloud.google.com/)，创建一个新项目（例如命名为 `gdrive-personal-sync`）。
2. **启用 Google Drive API**
   - 进入「API 和服务 → 库」（APIs & Services → Library），搜索 **Google Drive API** 并点击「启用」（Enable）。
3. **配置 OAuth 同意屏幕并发布为生产模式**
   - 进入「Google Auth Platform / OAuth 同意屏幕」（Audience / OAuth consent screen）：
     - 用户类型选择 **外部（External）**；
     - 填写应用名称（如 `gdrive-personal-sync`）和联系邮箱；
     - **关键一步**：将发布状态从「测试中（Testing）」点击 **「发布应用（Publish App）」切换为生产模式（In production）**，避免 Refresh Token 每 7 天过期。
     - *(仅自己使用无需提交 Google 审核；登录时如浏览器出现「Google 尚未验证此应用」提示，点「高级 → 转至 <应用名>（不安全）」确认授权本人账号即可。)*
4. **创建桌面应用 OAuth 客户端**
   - 进入「客户端（Clients）→ 创建客户端（Create Client）」：
     - 应用类型选择 **桌面应用（Desktop app）**（例如命名为 `gdrive-cli`）；
     - **不要勾选**「AI 赋能的智能体」（AI-enabled agent）等额外选项；
     - 创建完成后妥善保存生成的 **`<YOUR_CLIENT_ID>`** 和 **`<YOUR_CLIENT_SECRET>`**（切勿提交到任何 Git 仓库）。

---

## 第二步：在第一台机器上安装并授权

### 1. 安装两个插件
- 安装本插件（[README.md](../README.md#快速安装)）；
- 在 Antigravity 插件市场（Plugins Manager）安装官方 **Google Drive** 插件（确保本地存在 `~/.gemini/config/plugins/gdrive/skills/gdrive/scripts/gdrive` 可执行文件）。

### 2. 在本机终端执行个人 OAuth 授权

使用最小化的 `drive.file` 权限（仅限本应用自建文件夹/分片，不接触你云盘中的其他个人文件）运行一次 `gdrive auth login`。**为避免 `client-secret` 以明文写入 `~/.zsh_history` / `~/.bash_history`，建议通过 `read -rs` 交互式读入密钥（或开启 `HISTCONTROL=ignorespace` / `setopt HIST_IGNORE_SPACE` 并在命令前加空格）**：

```sh
# 交互输入（不回显、不进 shell 历史）
printf "Client ID: " && IFS= read -r GDRIVE_CLIENT_ID
printf "Client Secret: " && IFS= read -rs GDRIVE_CLIENT_SECRET && echo

~/.gemini/config/plugins/gdrive/skills/gdrive/scripts/gdrive auth login \
  --client-id "$GDRIVE_CLIENT_ID" \
  --client-secret "$GDRIVE_CLIENT_SECRET" \
  --scopes "https://www.googleapis.com/auth/drive.file,https://www.googleapis.com/auth/userinfo.email,openid"

unset GDRIVE_CLIENT_ID GDRIVE_CLIENT_SECRET
```

> - Windows PowerShell 可使用 `Read-Host -AsSecureString` 读取密钥后传给 `%USERPROFILE%\.gemini\config\plugins\gdrive\skills\gdrive\scripts\gdrive.exe`。
> - 多台设备使用**同一个个人 GCP OAuth Client ID** 时，`drive.file` 会自动共享该应用创建的所有同步目录与分片；如果你此前曾手动在云盘网页端预先建过同名文件夹，请删除该空目录让插件首次同步时自动创建，或在设置中改用新的同步目录名。

浏览器完成授权后，凭据会由官方 `gdrive` CLI 保存在本机的：

```text
~/.gemini/antigravity/plugin_data/gdrive/token.json
```

### 3. 验证独立子进程可用

在普通终端中验证（不依赖宿主环境变量）：

```sh
GDRIVE=~/.gemini/config/plugins/gdrive/skills/gdrive/scripts/gdrive

# 1) 检查登录状态、自动刷新与最小 scope
"$GDRIVE" auth status

# 2) 只读验证 Drive API 配额与根目录列举（应秒级成功、无 403）
"$GDRIVE" readonly quota
"$GDRIVE" readonly ls --max 5
```

预期 `auth status` 显示：
- `Authentication Status: Logged in`
- `Auto-refresh: Enabled (refresh token present)`
- `Scopes` 仅包含 `drive.file`、`userinfo.email`、`openid` 三项。

### 4. 完成首次同步
打开 Antigravity 中的「Gemini 用量」或 Magpie 中的用量页面，切到「额度对账」标签页并点击右上角 **「同步云盘」**（或在终端执行 `python3 skills/antigravity-local-usage/scripts/gemini_usage.py --sync-drive --force`）。

首次同步会在你的 Google Drive 根目录自动创建 `AntigravityGeminiUsage` 文件夹并上传本机分片。

---

## 第三步：接入第二台（或更多）机器

要在另一台电脑上合并用量与服务端额度对账，只需 4 步：

1. **安装插件**
   - 在新机器上安装本插件（Antigravity 插件和/或 Magpie 插件），以及官方 **Google Drive** 插件。
2. **用同一套个人 OAuth 凭据登录同一 Google 账号**
   - 在新机器终端同样通过 `read -rs` 读入第一步保存的 Client ID / Client Secret（避免明文落入 shell 历史）并授权 `drive.file` 最小权限：
     ```sh
     printf "Client ID: " && IFS= read -r GDRIVE_CLIENT_ID
     printf "Client Secret: " && IFS= read -rs GDRIVE_CLIENT_SECRET && echo

     ~/.gemini/config/plugins/gdrive/skills/gdrive/scripts/gdrive auth login \
       --client-id "$GDRIVE_CLIENT_ID" \
       --client-secret "$GDRIVE_CLIENT_SECRET" \
       --scopes "https://www.googleapis.com/auth/drive.file,https://www.googleapis.com/auth/userinfo.email,openid"

     unset GDRIVE_CLIENT_ID GDRIVE_CLIENT_SECRET
     ```
   - 浏览器中登录**同一个 Google 账号**，并用 `gdrive auth status` 确认 `Logged in` 且 `Auto-refresh: Enabled`。
3. **保持同步目录一致（并可选命名设备）**
   - 打开「Gemini 用量 → 设置」：
     - 确认「云盘同步目录」与第一台一致（默认 `AntigravityGeminiUsage`）；
     - 可在「本机设备名称」填写易区分的标签（如 `MacBook-Air`、`Office-Desktop`）。
   - 每台机器会自动生成并持久化独立的稳定设备 ID（保存于 `~/.config/antigravity-gemini-usage/device-id`），不会因为切换 Wi-Fi / VPN / 扩展坞发生身份漂移。
4. **打开插件自动双向合并**
   - 打开插件页面（或点击「同步云盘」），两台机器会自动上传各自专属分片并拉取对端分片到本地缓存 `~/.cache/antigravity-gemini-usage/sync-peers/`；
   - 顶部会出现**多设备选择器**（`全部设备 (N)` / `仅本机` / 单台设备），「额度对账」页会将所有设备的调用记录按时间对齐到每次服务端额度变化区间，展示每台设备的消耗占比与 `$/1%` 折算值。

---

## 云端数据结构、体积与隐私机制

每个设备只写属于自己 `device_id` 的文件，天然零写冲突：

```text
Google Drive / AntigravityGeminiUsage/
├── device_<device_id>.json                   # 设备清单（设备名、平台、已同步分片清单，~280 B）
├── quota_<device_id>.jsonl.gz                # 服务端额度变化台账（gzip-9，含变动/重置/沉降确认/30m 心跳）
├── usage_<device_id>_2026-11.jsonl.gz        # 历史月份冻结归档分片（无新请求时永久跳过上传）
├── usage_<device_id>_2026-12-22.jsonl.gz     # 当月历史日分片（跨天后冻结、永久跳过上传）
└── usage_<device_id>_2026-12-23.jsonl.gz     # 当日活跃分片（仅 ~2–6 KB，SHA-256 未变化时跳过上传）
```

- **当月按日活跃分片 + 历史月归并 + 跨版本安全保护**：当月数据按 UTC 日期分片（`usage_<dev>_YYYY-MM-DD.jsonl.gz`），跨天后昨日分片即冻结永不重传，跨月后自动归并为月分片（`usage_<dev>_YYYY-MM.jsonl.gz`）。回收清理严格限定为**仅回收已被本机新分片取代的旧分片**（绝不删除本地缺失的历史归档分片，且检测到对端尚未升级支持按日分片时自动暂缓清理当月旧按月分片并在界面提示），配合 `85s` 同步时间预算与断点续传，相比整月重传可降低 **10×–30×** 日常上传带宽。
- **高压缩比 & 毫秒无损（v2 格式）**：使用按会话分组 + 枚举字典化 + 毫秒时间戳/Step/Cache 差分列式 JSON + `gzip-9` 压缩，实测约 **17 B / 请求**（7,000 次调用总云端体积约 **120 KB**），且全字段往返零精度损失。
- **按需内置上传流量监控**：可在插件 **「设置 → 流量监控」** 二级页面按需查看累计与今日/近 7 天/近 30 天上传下载流量、压缩前后体积与节约率、SHA-256 跳过免传流量、各分片体积与上传次数、Drive API 调用次数及最近 30 次同步流水（统计日志按 35 天窗口仅保存在本机 `~/.cache/antigravity-gemini-usage/drive-traffic.jsonl`，常规 10 秒轮询不加载完整流水、不额外上传至云盘）。
- **跨设备去重**：即使两台机器间手工复制过会话目录，合并时仍会通过响应 ID 与调用指纹自动去重，不重复计费。
- **绝不常驻后台轮询**：仅在插件页面打开且可见时按设定间隔（默认 10 分钟，设置页可调 `仅手动 / 5 分钟 / 10 分钟 / 30 分钟`）自动检查，配合跨进程文件锁避免 Antigravity 与 Magpie 同时运行时的重复调用。

---

## 运行环境说明与常见问题

### 1. 全入口统一走个人 GCP 项目（不使用官方默认共享 shim）
- 无论从 **Antigravity 插件 UI（MCP App）**、**Magpie 页面**、**本机终端 CLI** 还是 **Antigravity 对话内调用** 触发 `gemini_usage.py --sync-drive`，插件都会直接解析本机独立 `gdrive` 可执行文件（优先 `~/.gemini/config/plugins/gdrive/skills/gdrive/scripts/gdrive`，并显式跳过 Antigravity 的 `plugin_cli_shims` 共享项目代理），统一使用你通过个人 GCP 桌面 OAuth 授权的 `~/.gemini/antigravity/plugin_data/gdrive/token.json`。

### 2. 仍提示「需要授权」或「未检测到凭据」
- 确认已在本机终端用个人 Client ID/Secret 成功跑完 `gdrive auth login`，且 `token.json` 存在；
- 在插件「额度对账」页点击 **「同步云盘」** 或顶部 **「刷新」**，触发一次强制同步刷新状态缓存。

### 3. 修改设备名或云盘目录名
- 在「设置」页修改「本机设备名称」后，下次同步会自动更新 `device_<id>.json` 与分片标签，对账视图会自动以 `device_<id>.json` 的最新名称统一展示（即使旧月份分片未重写也不会残留旧主机名）；
- 修改「云盘同步目录」后，首次同步若因网络异常失败也不会污染旧目录 ID，恢复网络后会自动在新目录初始化并上传全部本机分片；
- 插件每 30 分钟同步心跳会刷新一次 `device_<id>.json` 时间戳，并结合云盘文件 `modifiedTime` 更新对端同步水位，减少空闲设备的「疑似未同步」误报。

### 4. Magpie 包装脚本下的 `agy` 额度查询与跨设备额度回退
- 若某台机器上的 `~/.local/bin/agy` 是 Magpie 的 API Key 包装脚本（运行 `agy usage --json` 会提示 `usage is not available with a Gemini API key`），插件会自动探测同目录的原生二进制 `~/.local/bin/agy.native` 并在隔离 `GEMINI_API_KEY` / `GOOGLE_API_KEY` 环境变量后查询 Google 账号订阅额度；
- 若本机确实只使用 API Key 或未安装新版 `agy`（v1.5.22+），但已开启 Google Drive 多设备同步，概览页面的 4 个额度油箱会自动回退展示最近 24 小时内其他已同步设备的最新云端额度快照（并在刷新按钮与设置页注明来源设备）。

### 5. 网络瞬时中断（如 `EOF` / TLS 断连）
- 若代理抖动或长连接复用断开导致 `gdrive` 出现瞬时 `EOF` / `connection reset` / `TLS handshake timeout`，插件会自动退避重试（`1.5s` / `3s`），并完整保留本地已缓存的对端分片与云盘目录 ID；重试仍失败时界面会展示友好提示，悬停可查看原始报错。
