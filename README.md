# Gemini 用量

这是一个同时支持 **Antigravity 原生插件** 和 **Magpie 页面插件** 的项目。

Antigravity 版本会出现在 Antigravity App 的 Plugins 侧栏，提供一个 Gemini 用量 MCP App，可从 Plugins 侧栏打开全页视图，也可在会话旁打开侧栏视图。它同时包含 `/antigravity-local-usage` Skill 命令，把统计结果直接显示在当前会话里。

它读取以下本地会话目录中的 `transcript_full.jsonl`，并只读打开对应的 `conversations/<id>.db` 补充模型和耗时：

- `~/.gemini/antigravity/brain`
- `~/.gemini/antigravity-insiders/brain`
- `~/.gemini/antigravity-cli/brain`
- `~/.gemini/antigravity-acp/brain`

插件不登录 Google，不访问网络，不读取 OAuth、API Key 或其他凭据，也不写入 Antigravity 数据。统计内容包括请求数、输入/输出 Token、缓存命中率、模型拆分、每日用量、实际模型、首字耗时、总耗时、输出速度和本地费用估算。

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

支持 `today`、`7d`、`30d` 和 `all` 四个时间范围。Google 服务端的实时剩余额度需要在线 Code Assist API，本插件只统计本地会话消耗。
