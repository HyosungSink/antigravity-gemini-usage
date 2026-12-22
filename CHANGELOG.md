# Changelog

All notable changes to this project will be documented in this file.

## [1.1.0] - 2026-12-22

### Added
- **Multi-Device Quota Reconciliation (`额度对账`)**: Track server quota snapshots via official `agy usage --json` in a local ledger (`quota-history.jsonl`), align merged multi-device usage intervals against quota drops/resets, and calibrate implied cost & tokens per 1% quota with a dual-axis Canvas chart and expandable ledger.
- **Conflict-Free Google Drive Metadata Sync**: Sync per-device monthly shards (`usage_<dev>_YYYY-MM.jsonl.gz`, `quota_<dev>.jsonl.gz`, `device_<dev>.json`) via official `gdrive` CLI using v2 millisecond-precision delta columnar JSON + gzip-9 (~17 B/req, 12-hex `blake2b` anonymized conversation IDs, zero prompt/content/credentials uploaded).
- **Persistent Device Identity**: Automatically persists a stable machine ID in `~/.config/antigravity-gemini-usage/device-id` to prevent identity drift across macOS hostname/VPN/dock changes or settings resets.
- **1-Hour Rolling Window & Multi-Device Filter**: Added `1h` period preset and topbar device selector (`All devices` / `This device` / individual peers).
- **Periodic Table Model Icons & Settings Page**: Dedicated Settings tab with persistent local preferences (`settings.json`), element tiles with atomic numbers, semantic color-coding (effort, cache hit, TTFT, duration), custom rows-per-page input (`1–500`, default `15`), and keyboard arrow pagination (`←` / `→`).
- **Repository Standardization & Docs**: Added `docs/multi-device-sync.md`, `docs/architecture.md`, `LICENSE`, `package.json`, `.editorconfig`, and `scripts/sync_installed_plugin.mjs`.

### Fixed & Hardened
- **SQLite WAL Read-Only Safety**: Safe fallback to `?mode=ro&immutable=1` strictly when `-shm` is absent and `-wal` is absent/empty, with post-read re-verification and Windows-safe `Path.as_uri()` URIs.
- **Steady-State Speed Telemetry**: Separated protobuf `thinking_tokens` vs `answer_tokens`, excluded pure tool-only and short-tail decode calls from steady-state speed averages/charts while keeping end-to-end speed in Requests.
- **Reconciliation Accuracy**: Fixed cross-window reset detection (including post-reset heavier drops and tiny `99.7% → 100%` resets), aligned calls by completion time, excluded unpriced intervals from `$/1%` denominator, and unified historical snapshot device names.
- **Rate-Limit, Process & Security Guards**: Added POSIX `fcntl.flock` cross-process locks, detached process-group cleanup on `SIGTERM` (zero orphan `agy`/`gdrive` children), fail-fast backoff on Drive 403, `--max 0` full Drive listing, folder-switch state isolation, stale `.cache-*.tmp` orphan cleanup, and strict CSRF / `POST`-only hardening on Magpie `/api/quota` and `/api/sync`.
