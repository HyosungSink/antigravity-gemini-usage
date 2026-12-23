# Antigravity Gemini Usage for Magpie

这是 [antigravity-gemini-usage](https://github.com/HyosungSink/antigravity-gemini-usage) 的 **Magpie 页面插件** 版本，安装后会在 Magpie 侧栏提供独立的 Gemini 用量、测速与多设备额度对账页面（MIT License）。

## 安装

```sh
magpie plugin add /path/to/antigravity-gemini-usage/magpie
```

## 特性与共享机制

- 与 Antigravity 原生插件共用同一份后端解析引擎（`scripts/gemini_usage.py` 由根目录 `npm run build` 自动同步）与同一套前端仪表盘；
- 共用本机配置与缓存目录：
  - `~/.config/antigravity-gemini-usage/settings.json`（UI 偏好）
  - `~/.config/antigravity-gemini-usage/device-id`（持久设备 ID）
  - `~/.cache/antigravity-gemini-usage/`（增量解析缓存、额度历史台账、35 天同步流量日志与云盘对端分片）
- 本地 HTTP 服务仅绑定 `127.0.0.1` 并带 Host 校验与 CSRF 防护；多设备 Google Drive 同步配置请参阅 [多设备同步指南](https://github.com/HyosungSink/antigravity-gemini-usage/blob/main/docs/multi-device-sync.md)。
