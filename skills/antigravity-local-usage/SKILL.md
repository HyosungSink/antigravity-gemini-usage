---
name: antigravity-local-usage
description: >-
  Reads local Antigravity session transcripts and reports Gemini request count,
  input/output/cache tokens, cache hit rate, model breakdown, daily usage, exact served model, time to first token, total duration, output speed, and
  a local cost estimate. Use when the user asks about Antigravity, Gemini usage,
  tokens, cache, quota consumption, or the /antigravity-local-usage command.
disable-model-invocation: false
license: MIT
compatibility: Requires Python 3 and local Antigravity session files. No network access or login is required.
---

# Gemini local usage

Run the bundled read-only reporter from this skill directory:

```sh
python3 scripts/gemini_usage.py --period 7d
```

Choose the period from the user's wording:

- `default` to honor the user's persisted `default_period` setting (falls back to `7d`)
- `1h` for the last 60 minutes (rolling)
- `today` for today
- `7d` for the last seven local calendar days
- `30d` for the last thirty local calendar days
- `all` for every readable local transcript
- `--period custom --start YYYY-MM-DD --end YYYY-MM-DD` for an explicit local date range

Optional filters & multi-device commands:

- `--source all|app|cli`, `--device all|local|<device_id>`, `--model <served-model>`, `--q <search-term>`, `--limit <n>`, `--offset <n>`, `--json`, `--no-reconcile`, `--no-traffic`, and `--include-intervals`
- `--quota [--force]` to sample server-side remaining quota via the official `agy usage --json` CLI and append changes to the local quota ledger
- `--sync-drive [--force]` to sync conflict-free per-device metering shards (daily active shards for the current UTC month + frozen monthly archives) & quota history over Google Drive using the official `gdrive` plugin CLI (metering metadata only — never uploads prompt or response text)
- `--sync-status` to inspect cached Google Drive sync state, CLI availability, local traffic analytics (`traffic`), and peer shard status without triggering network I/O
- `--reconcile [--json]` to print multi-device quota reconciliation intervals, per-device attribution, and implied `$/1%` quota calibration (always includes full `intervals` and `episodes`)

Present the command output in the current conversation. The report includes a summary, model totals, daily totals, and recent requests (including context compaction `CHECKPOINT` calls). Keep the report's note that the cost is a local estimate (using flat base rates without >200K API tier surcharges) and that Google server-side remaining quota is not queried unless `--quota` / interactive quota display is used. Decode speed excludes silent pre-TTFT thinking tokens when no thinking summary is streamed; tool-only buffered calls, errored/canceled (`error_e2e`) calls, and short-tail decode calls (<1s decode, <150 decode tokens, >90% TTFT ratio, or <1.5s after a thinking summary) keep end-to-end throughput in request details only and are excluded from aggregate average speed and speed charts (and `error_e2e` calls are also excluded from aggregate TTFT/duration averages and latency charts).

The script reads only `~/.gemini/antigravity/brain`, `~/.gemini/antigravity-insiders/brain`, `~/.gemini/antigravity-cli/brain`, and `~/.gemini/antigravity-acp/brain` transcript files and the matching conversation database files for model/timing fields. Optional interactive server quota display delegates strictly to the official `agy usage --json` CLI, and optional multi-device sync delegates strictly to the official `gdrive` plugin CLI. Never open OAuth files, API keys, settings credentials, or perform a sign-in for this skill.
