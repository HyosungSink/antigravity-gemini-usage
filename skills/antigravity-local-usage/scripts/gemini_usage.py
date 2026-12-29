#!/usr/bin/env python3
"""Read-only local Antigravity Gemini usage reporter.

The Antigravity app writes token counters into each conversation's
transcript_full.jsonl. This script intentionally avoids authentication files,
the network, and any credentials. Conversation databases are opened read-only
only to enrich model and timing fields.
"""

from __future__ import annotations

import argparse
from bisect import bisect_left, bisect_right
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
import gzip
import hashlib
import json
import math
from operator import itemgetter
import os
from pathlib import Path
import platform
import re
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any
from urllib.parse import quote
import uuid
import zlib


# Flat base rates across full context window (Antigravity subscription metering does not apply public API >200K 2x surcharge)
PRICES: dict[str, dict[str, float]] = {
    "gemini-4-helium": {
        "input": 1.5,
        "output": 7.5,
        "cache_read": 0.075,
        "cache_write": 1.5,
    },
    "gemini-4-hydrogen": {
        "input": 1.5,
        "output": 7.5,
        "cache_read": 0.075,
        "cache_write": 1.5,
    },
    "gemini-4-neon": {
        "input": 3.0,
        "output": 15.0,
        "cache_read": 0.15,
        "cache_write": 3.0,
    },
    # Calibrated from Antigravity server quota metering (4x gemini-4-neon across input/output/cache_read)
    "gemini-4-carbon": {
        "input": 12.0,
        "output": 60.0,
        "cache_read": 0.6,
        "cache_write": 12.0,
    },
    "gemini-4-argon": {
        "input": 4.0,
        "output": 20.0,
        "cache_read": 0.2,
        "cache_write": 4.0,
    },
    "gemini-4-argon-trial": {
        "input": 4.0,
        "output": 20.0,
        "cache_read": 0.2,
        "cache_write": 4.0,
    },
    # Official Anthropic public API rates (USD / 1M tokens; 5-min cache write = 1.25x input)
    "claude-opus-5-6": {
        "input": 4.0,
        "output": 20.0,
        "cache_read": 0.2,
        "cache_write": 5.0,
    },
    "claude-opus-5-5": {
        "input": 4.0,
        "output": 20.0,
        "cache_read": 0.2,
        "cache_write": 5.0,
    },
    "claude-sonnet-5-6": {
        "input": 2.0,
        "output": 10.0,
        "cache_read": 0.1,
        "cache_write": 2.5,
    },
    "claude-sonnet-5-5": {
        "input": 2.0,
        "output": 10.0,
        "cache_read": 0.1,
        "cache_write": 2.5,
    },
    "claude-haiku-5-5": {
        "input": 0.1,
        "output": 0.5,
        "cache_read": 0.01,
        "cache_write": 0.125,
    },
    "claude-opus-4-6": {
        "input": 5.0,
        "output": 25.0,
        "cache_read": 0.5,
        "cache_write": 6.25,
    },
    "claude-opus-4-5": {
        "input": 5.0,
        "output": 25.0,
        "cache_read": 0.5,
        "cache_write": 6.25,
    },
    "claude-sonnet-4-6": {
        "input": 3.0,
        "output": 15.0,
        "cache_read": 0.3,
        "cache_write": 3.75,
    },
    "claude-sonnet-4-5": {
        "input": 3.0,
        "output": 15.0,
        "cache_read": 0.3,
        "cache_write": 3.75,
    },
    "claude-haiku-4-5": {
        "input": 1.0,
        "output": 5.0,
        "cache_read": 0.1,
        "cache_write": 1.25,
    },
    "claude-opus-4-1": {
        "input": 15.0,
        "output": 75.0,
        "cache_read": 1.5,
        "cache_write": 18.75,
    },
    "claude-opus-4": {
        "input": 15.0,
        "output": 75.0,
        "cache_read": 1.5,
        "cache_write": 18.75,
    },
    "claude-sonnet-4": {
        "input": 3.0,
        "output": 15.0,
        "cache_read": 0.3,
        "cache_write": 3.75,
    },
    "claude-3-7-sonnet": {
        "input": 3.0,
        "output": 15.0,
        "cache_read": 0.3,
        "cache_write": 3.75,
    },
    "claude-3-5-sonnet": {
        "input": 3.0,
        "output": 15.0,
        "cache_read": 0.3,
        "cache_write": 3.75,
    },
    "claude-3-5-haiku": {
        "input": 0.8,
        "output": 4.0,
        "cache_read": 0.08,
        "cache_write": 1.0,
    },
    # Open-weight GPT-OSS public serverless API rates (Together / Fireworks / Groq)
    "gpt-oss-120b": {
        "input": 0.15,
        "output": 0.6,
        "cache_read": 0.075,
        "cache_write": 0.15,
    },
    "gpt-oss-20b": {
        "input": 0.05,
        "output": 0.2,
        "cache_read": 0.025,
        "cache_write": 0.05,
    },
}
# Underlying model pricing aliases (preserve served model names while pricing by base model)
PRICES["gemini-flash-worker-agy"] = dict(PRICES["gemini-4-hydrogen"])
PRICES["gemini-pro-orchestrator-g1-pro"] = dict(PRICES["gemini-4-argon"])
PRICES["claude-opus-4-0"] = dict(PRICES["claude-opus-4"])
PRICES["claude-sonnet-4-0"] = dict(PRICES["claude-sonnet-4"])
PRICES["claude-sonnet-3-7"] = dict(PRICES["claude-3-7-sonnet"])
PRICES["claude-sonnet-3-5"] = dict(PRICES["claude-3-5-sonnet"])
PRICES["claude-haiku-3-5"] = dict(PRICES["claude-3-5-haiku"])
EFFORT_SUFFIX = re.compile(
    r"(?:-(?:tiered-)?|\s*\()(minimal|extra[- ]low|low|medium|high|extra[- ]high|xhigh)\)?$",
    re.I,
)
DEPLOYMENT_SUFFIX = re.compile(r"^(gemini-[^-]+-[^-]+(?:-trial)?)-[a-z]$", re.I)
TRIAL_SUFFIX = re.compile(r"^(gemini-[^-]+-[^-]+(?:-[a-z])?)-trial$", re.I)
ORCHESTRATOR_ELEMENT_RE = re.compile(
    r"^(?:gemini-(?:pro-)?orchestrator|orchestrator)[-\s(]+(neon|carbon|argon|hydrogen|helium|titanium)\)?(?:(?:-[a-z]|-trial)*)$",
    re.I,
)
ORCHESTRATOR_G1_PRO_RE = re.compile(
    r"^gemini-pro-orchestrator-g1-pro(?:(?:-[a-z]|-trial)*)$",
    re.I,
)
WORKER_ELEMENT_RE = re.compile(
    r"^gemini-flash-worker-(agy|neon|carbon|argon|hydrogen|helium|titanium)(?:(?:-[a-z]|-trial)*)$",
    re.I,
)
CLAUDE_VARIANT_SUFFIX = re.compile(r"(?:-(?:thinking|\(thinking\)|202\d{5}|latest)|\s*\(thinking\))$", re.I)
CLAUDE_DOT_VER_RE = re.compile(r"(?<=\d)\.(?=\d)")
CLAUDE_VER_FIRST_RE = re.compile(r"^claude-(\d+(?:-\d+)?)-(opus|sonnet|haiku)$", re.I)
ANTIGRAVITY_BUILTIN_PREFIXES: tuple[str, ...] = ("gemini", "claude", "gpt-oss")
_ISO_FRAC_RE = re.compile(r"(\d{2}:\d{2}:\d{2})\.(\d+)")
DISPLAY_MODEL_ALIASES: dict[str, str] = {
    "gemini-neon": "gemini-4-neon",
    "gemini-hydrogen": "gemini-4-hydrogen",
    "gemini-carbon": "gemini-4-carbon",
    "gemini-argon": "gemini-4-argon",
    "gemini-helium": "gemini-4-helium",
    "gemini-titanium": "gemini-4-titanium",
    "orchestrator-(argon)": "gemini-4-argon",
    "orchestrator-(neon)": "gemini-4-neon",
    "orchestrator-(carbon)": "gemini-4-carbon",
    "orchestrator-(hydrogen)": "gemini-4-hydrogen",
    "orchestrator-(helium)": "gemini-4-helium",
    "orchestrator-(titanium)": "gemini-4-titanium",
    "gemini-pro-orchestrator-neon": "gemini-4-neon",
    "gemini-pro-orchestrator-carbon": "gemini-4-carbon",
    "gemini-pro-orchestrator-argon": "gemini-4-argon",
    "gemini-pro-orchestrator-hydrogen": "gemini-4-hydrogen",
    "gemini-pro-orchestrator-helium": "gemini-4-helium",
    "gemini-pro-orchestrator-titanium": "gemini-4-titanium",
    "gemini-flash-worker-agy": "gemini-4-hydrogen",
    "gemini-pro-orchestrator-g1-pro": "gemini-4-argon",
    "gemini-4-argon-trial": "gemini-4-argon",
}
SIDE_QUESTION_RE = re.compile(r'side_question_cascade_ids:"([^"]+)"')
OLD_CACHE_RE = re.compile(r"^records-cache-v\d+\.json$")
STALE_TMP_RE = re.compile(r"^\.(?:cache|peer|quota|drive-sync|drive-traffic)-.+\.tmp$")
CACHE_VERSION = 19
SQLITE_IN_CHUNK = 500
RECENT_VOLATILE_SEC = 600
SHORT_DECODE_MS = 1000
THINKING_SHORT_DECODE_MS = 1500
BUFFERED_THINKING_DECODE_MS = 2500
BUFFERED_THINKING_TTFT_RATIO = 0.75
MIN_STEADY_DECODE_TOKENS = 150
MAX_DECODE_SPEED_TPS = 2000.0
TOOL_SHORT_DECODE_MS = 400
MAX_TTFT_RATIO = 0.90
QUOTA_CACHE_VERSION = 1
QUOTA_TTL_SEC = 300
QUOTA_FAIL_TTL_SEC = 300
QUOTA_UNAVAIL_TTL_SEC = 600
QUOTA_TIMEOUT_SEC = 25
QUOTA_HISTORY_VERSION = 1
QUOTA_HEARTBEAT_SEC = 1800
QUOTA_SETTLE_CONFIRM_SEC = 180
QUOTA_DELTA_MIN = 0.0005 - 1e-9  # 0.05% with IEEE-754 guard (e.g. 0.8038 - 0.8033 == 0.0004999999999999449)
RECONCILE_SETTLE_DEFAULT_SEC = 600
RECONCILE_SETTLE_ALLOWED = (180, 300, 600, 900, 1800)
DRIVE_SYNC_STATE_VERSION = 1
DRIVE_TRAFFIC_LOG_VERSION = 1
DRIVE_TRAFFIC_RETENTION_DAYS = 35
DRIVE_TRAFFIC_MAX_LINES = 15000
DRIVE_TRAFFIC_TRIM_KEEP = 12000
DRIVE_TRAFFIC_TRIM_MIN_BYTES = 1_200_000
DRIVE_SYNC_TIMEOUT_SEC = 45
DRIVE_SYNC_BACKOFF_MIN_SEC = 300
DRIVE_SYNC_BACKOFF_MAX_SEC = 1800
DRIVE_SYNC_RETRY_DELAYS: tuple[float, ...] = (2.0,)
DRIVE_SYNC_NETWORK_RETRY_DELAYS: tuple[float, ...] = (1.5, 3.0)
DRIVE_SYNC_MANIFEST_HEARTBEAT_SEC = 1800
DRIVE_SYNC_FOLDER_DEFAULT = "AntigravityGeminiUsage"
DRIVE_SYNC_SCHEMA_VERSION = 2
SAFE_SYNC_IDENT_RE = re.compile(r"[^A-Za-z0-9._() /+-]+")
QUOTA_REFRESH_ALLOWED = (300, 600, 900)
DRIVE_SYNC_INTERVAL_ALLOWED = (0, 300, 600, 1800)
DEVICE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{2,48}$")
PEER_USAGE_FILE_RE = re.compile(r"^usage_([a-zA-Z0-9_-]{2,48})_(\d{4}-\d{2}(?:-\d{2})?)\.jsonl\.gz$")
PEER_QUOTA_FILE_RE = re.compile(r"^quota_([a-zA-Z0-9_-]{2,48})\.jsonl\.gz$")
PEER_DEVICE_FILE_RE = re.compile(r"^device_([a-zA-Z0-9_-]{2,48})\.json$")

DEFAULT_UI_SETTINGS: dict[str, Any] = {
    "model_display": "element",
    "lang": "auto",
    "default_period": "7d",
    "rows_per_page": 15,
    "auto_refresh_sec": 10,
    "default_x_scale": "active",
    "default_additive_mode": "cumulative",
    "semantic_colors": True,
    "show_server_quota": True,
    "quota_refresh_sec": 300,
    "reconcile_settle_sec": RECONCILE_SETTLE_DEFAULT_SEC,
    "device_id": "",
    "device_name": "",
    "drive_sync_enabled": True,
    "drive_sync_folder": DRIVE_SYNC_FOLDER_DEFAULT,
    "drive_sync_interval_sec": 600,
}
_SETTINGS_CACHE: tuple[tuple[str, int, int] | None, dict[str, Any]] = (None, dict(DEFAULT_UI_SETTINGS))
_DEVICE_ID_MEM_CACHE: tuple[str, str] | None = None
_QUOTA_MEM_CACHE: tuple[tuple[str, int, int] | None, dict[str, Any] | None] = (None, None)
_QUOTA_HISTORY_LOCK = threading.Lock()
_QUOTA_HISTORY_MEM_CACHE: tuple[tuple[str, int, int] | None, list[dict[str, Any]]] = (None, [])
_DRIVE_SYNC_STATE_CACHE: tuple[tuple[str, int, int] | None, dict[str, Any] | None] = (None, None)
_DRIVE_TRAFFIC_MEM_CACHE: tuple[tuple[str, int, int] | None, list[dict[str, Any]]] = (None, [])
_DRIVE_TRAFFIC_AGG_CACHE: tuple[tuple[Any, ...] | None, dict[str, Any] | None] = (None, None)
_PEER_DISK_STORAGE_CACHE: tuple[tuple[str, tuple[tuple[str, int, int], ...], str] | None, tuple[int, int, list[dict[str, Any]]]] = (None, (0, 0, []))
_GDRIVE_BIN_CACHE: tuple[tuple[str | None, str, str] | None, float, tuple[str | None, str]] = (None, 0.0, (None, "missing"))
_ITEMGET_TS = itemgetter("ts")
_ITEMGET_0 = itemgetter(0)
_LOCAL_TZ_SLOT_CACHE_SIG: tuple[Any, ...] | None = None
_LOCAL_TZ_SLOT_CACHE: dict[int, tuple[Any, str]] = {}
_ACTIVE_CHILDREN_LOCK = threading.RLock()
_ACTIVE_CHILDREN: set[subprocess.Popen[str]] = set()
_SIGNAL_HANDLERS_INSTALLED = False


def _terminate_child_proc(proc: subprocess.Popen[str]) -> None:
    if proc.poll() is not None:
        return
    try:
        if os.name != "nt":
            os.killpg(proc.pid, signal.SIGTERM)
        else:
            proc.terminate()
    except (OSError, ProcessLookupError):
        try:
            proc.terminate()
        except OSError:
            pass
    try:
        proc.wait(timeout=1.5)
    except subprocess.TimeoutExpired:
        try:
            if os.name != "nt":
                os.killpg(proc.pid, signal.SIGKILL)
            else:
                proc.kill()
        except (OSError, ProcessLookupError):
            try:
                proc.kill()
            except OSError:
                pass
        try:
            proc.wait(timeout=1.0)
        except subprocess.TimeoutExpired:
            pass


def _install_cli_signal_handlers() -> None:
    """Ensure SIGTERM/SIGINT on CLI wrapper immediately terminates any active child (agy/gdrive)."""
    global _SIGNAL_HANDLERS_INSTALLED
    if _SIGNAL_HANDLERS_INSTALLED or threading.current_thread() is not threading.main_thread():
        return
    _SIGNAL_HANDLERS_INSTALLED = True

    def _on_signal(signum: int, _frame: Any) -> None:
        with _ACTIVE_CHILDREN_LOCK:
            procs = list(_ACTIVE_CHILDREN)
        for p in procs:
            _terminate_child_proc(p)
        raise SystemExit(128 + signum)

    for sig_name in ("SIGTERM", "SIGINT"):
        sig = getattr(signal, sig_name, None)
        if sig is not None:
            try:
                signal.signal(sig, _on_signal)
            except (OSError, ValueError):
                pass


def _run_subprocess_managed(
    cmd: list[str],
    timeout: int,
    env: dict[str, str] | None = None,
) -> tuple[int, str, str]:
    """Run external CLI in its own process group so timeouts or SIGTERM leave zero orphan children."""
    kwargs: dict[str, Any] = {
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "stdin": subprocess.DEVNULL,
        "text": True,
    }
    if env is not None:
        kwargs["env"] = env
    if os.name != "nt":
        kwargs["start_new_session"] = True
    proc = subprocess.Popen(cmd, **kwargs)
    with _ACTIVE_CHILDREN_LOCK:
        _ACTIVE_CHILDREN.add(proc)
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
        return proc.returncode if proc.returncode is not None else 1, stdout or "", stderr or ""
    except subprocess.TimeoutExpired:
        _terminate_child_proc(proc)
        raise
    finally:
        for pipe in (proc.stdout, proc.stderr):
            if pipe is not None:
                try:
                    pipe.close()
                except OSError:
                    pass
        with _ACTIVE_CHILDREN_LOCK:
            _ACTIVE_CHILDREN.discard(proc)


@lru_cache(maxsize=2048)
def _is_antigravity_builtin_str(low: str) -> bool:
    if not low or "/" in low or "byom" in low:
        return False
    return low.startswith(ANTIGRAVITY_BUILTIN_PREFIXES)


def is_antigravity_builtin_model(model: Any) -> bool:
    """Include official Antigravity built-in models (Gemini, Claude, GPT-OSS) while excluding BYOM (`provider/model`)."""
    if type(model) is str:
        return _is_antigravity_builtin_str(model.strip().lower())
    return _is_antigravity_builtin_str(str(model or "").strip().lower())


@lru_cache(maxsize=4096)
def _extract_effort_str(text: str) -> str:
    if not text:
        return ""
    match = EFFORT_SUFFIX.search(text)
    if not match and text.startswith("claude") and "/" not in text:
        stripped = text
        while True:
            next_s = CLAUDE_VARIANT_SUFFIX.sub("", stripped).strip()
            if next_s == stripped:
                break
            stripped = next_s
        match = EFFORT_SUFFIX.search(stripped)
    return re.sub(r"\s+", "-", match.group(1)) if match else ""


def extract_effort(raw: Any) -> str:
    if type(raw) is str:
        return _extract_effort_str(raw.strip().lower())
    return _extract_effort_str(str(raw or "").strip().lower())


@lru_cache(maxsize=4096)
def _normalize_model_str(text: str) -> str:
    if not text:
        return "unknown"
    text = EFFORT_SUFFIX.sub("", text).strip()
    model = re.sub(r"\s+", "-", text)
    if model.startswith("claude-") and "/" not in model:
        model = CLAUDE_DOT_VER_RE.sub("-", model)
        while True:
            prev_c = model
            model = CLAUDE_VARIANT_SUFFIX.sub("", model)
            model = EFFORT_SUFFIX.sub("", model).strip("-")
            if model == prev_c:
                break
        ver_first = CLAUDE_VER_FIRST_RE.match(model)
        if ver_first:
            model = f"claude-{ver_first.group(2).lower()}-{ver_first.group(1)}"
    if model in DISPLAY_MODEL_ALIASES:
        return DISPLAY_MODEL_ALIASES[model]
    orch_match = ORCHESTRATOR_ELEMENT_RE.match(model)
    if orch_match:
        return f"gemini-4-{orch_match.group(1).lower()}"
    if ORCHESTRATOR_G1_PRO_RE.match(model):
        return "gemini-4-argon"
    worker_match = WORKER_ELEMENT_RE.match(model)
    if worker_match:
        elem = worker_match.group(1).lower()
        return "gemini-4-hydrogen" if elem == "agy" else f"gemini-4-{elem}"
    while True:
        prev_model = model
        trial_match = TRIAL_SUFFIX.match(model)
        if trial_match:
            model = trial_match.group(1)
        dep_match = DEPLOYMENT_SUFFIX.match(model)
        if dep_match:
            model = dep_match.group(1)
        if model == prev_model:
            break
    return DISPLAY_MODEL_ALIASES.get(model, model)


def normalize_model(raw: Any) -> str:
    if type(raw) is str:
        return _normalize_model_str(raw.strip().lower())
    return _normalize_model_str(str(raw or "").strip().lower())


@lru_cache(maxsize=4096)
def _parse_time_ts_cached(raw: str) -> float | None:
    dt = parse_time(raw)
    return dt.timestamp() if dt is not None else None


def parse_time(raw: Any) -> datetime | None:
    if not isinstance(raw, str) or not raw:
        return None
    value = raw.strip()
    if value.endswith(("Z", "z")):
        value = value[:-1] + "+00:00"
    # Python 3.9/3.10 datetime.fromisoformat() only accepts 0/3/6 fractional digits,
    # whereas Go RFC3339Nano / protobuf JSON emits trimmed (`.5Z`, `.12345Z`) or 9-digit nanos.
    value = _ISO_FRAC_RE.sub(lambda m: f"{m.group(1)}.{m.group(2)[:6].ljust(6, '0')}", value, count=1)
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone()


def number(value: Any) -> int:
    try:
        parsed = int(float(value))
    except (TypeError, ValueError, OverflowError):
        return 0
    return max(parsed, 0)


def read_varint(data: bytes, offset: int) -> tuple[int, int] | None:
    value = 0
    n = len(data)
    for index in range(10):
        pos = offset + index
        if pos >= n:
            return None
        byte = data[pos]
        value |= (byte & 0x7F) << (index * 7)
        if byte < 0x80:
            return value, index + 1
    return None


def protobuf_fields(data: bytes):
    offset = 0
    n = len(data)
    while offset < n:
        tag = read_varint(data, offset)
        if tag is None:
            return
        tag_value, tag_size = tag
        offset += tag_size
        field = tag_value >> 3
        wire = tag_value & 7
        if field == 0:
            return
        if wire == 0:
            item = read_varint(data, offset)
            if item is None:
                return
            value, size = item
            offset += size
            yield field, value, None
        elif wire == 1:
            if offset + 8 > n:
                return
            offset += 8
        elif wire == 2:
            item = read_varint(data, offset)
            if item is None:
                return
            length, size = item
            offset += size
            end = offset + length
            if end > n:
                return
            yield field, 0, data[offset:end]
            offset = end
        elif wire == 5:
            if offset + 4 > n:
                return
            offset += 4
        else:
            return


def _read_varint_pos(data: bytes, offset: int, n: int) -> tuple[int, int] | None:
    if offset >= n:
        return None
    b = data[offset]
    if b < 0x80:
        return b, offset + 1
    value = b & 0x7F
    shift = 7
    offset += 1
    while offset < n and shift < 70:
        b = data[offset]
        offset += 1
        value |= (b & 0x7F) << shift
        if b < 0x80:
            return value, offset
        shift += 7
    return None


def protobuf_time(data: bytes) -> datetime | None:
    seconds = 0
    nanos = 0
    offset = 0
    n = len(data)
    while offset < n:
        tag_item = _read_varint_pos(data, offset, n)
        if tag_item is None:
            break
        tag, offset = tag_item
        field = tag >> 3
        wire = tag & 7
        if field == 0:
            break
        if wire == 0:
            val_item = _read_varint_pos(data, offset, n)
            if val_item is None:
                break
            val, offset = val_item
            if field == 1:
                seconds = val
            elif field == 2:
                nanos = val
        elif wire == 1:
            offset += 8
        elif wire == 2:
            len_item = _read_varint_pos(data, offset, n)
            if len_item is None:
                break
            length, offset = len_item
            offset += length
        elif wire == 5:
            offset += 4
        else:
            break
    if not seconds or nanos >= 1_000_000_000:
        return None
    try:
        return datetime.fromtimestamp(seconds + nanos / 1_000_000_000, timezone.utc).astimezone()
    except (OverflowError, OSError, ValueError):
        return None


def protobuf_model(data: bytes) -> str:
    fallback_22 = ""
    fallback_21 = ""
    offset = 0
    n = len(data)
    while offset < n:
        tag_item = _read_varint_pos(data, offset, n)
        if tag_item is None:
            break
        tag, offset = tag_item
        field = tag >> 3
        wire = tag & 7
        if field == 0:
            break
        if wire == 0:
            val_item = _read_varint_pos(data, offset, n)
            if val_item is None:
                break
            _, offset = val_item
        elif wire == 1:
            offset += 8
        elif wire == 2:
            len_item = _read_varint_pos(data, offset, n)
            if len_item is None:
                break
            length, offset = len_item
            end = offset + length
            if end > n:
                break
            if field == 1:
                so = offset
                while so < end:
                    stag_item = _read_varint_pos(data, so, end)
                    if stag_item is None:
                        break
                    stag, so = stag_item
                    sfield = stag >> 3
                    swire = stag & 7
                    if sfield == 0:
                        break
                    if swire == 0:
                        sval_item = _read_varint_pos(data, so, end)
                        if sval_item is None:
                            break
                        _, so = sval_item
                    elif swire == 1:
                        so += 8
                    elif swire == 2:
                        slen_item = _read_varint_pos(data, so, end)
                        if slen_item is None:
                            break
                        slength, so = slen_item
                        send = so + slength
                        if send > end:
                            break
                        if sfield in (19, 21, 22):
                            try:
                                name = data[so:send].decode("utf-8").strip()
                            except UnicodeDecodeError:
                                name = ""
                            if name:
                                if sfield == 19:
                                    return name
                                if sfield == 22 and not fallback_22:
                                    fallback_22 = name
                                elif sfield == 21 and not fallback_21:
                                    fallback_21 = name
                        so = send
                    elif swire == 5:
                        so += 4
                    else:
                        break
            offset = end
        elif wire == 5:
            offset += 4
        else:
            break
    return fallback_22 or fallback_21


def protobuf_step(data: bytes) -> dict[str, Any] | None:
    result: dict[str, Any] = {}
    usage_bounds: tuple[int, int] | None = None
    offset = 0
    n = len(data)
    while offset < n:
        tag_item = _read_varint_pos(data, offset, n)
        if tag_item is None:
            break
        tag, offset = tag_item
        field = tag >> 3
        wire = tag & 7
        if field == 0:
            break
        if wire == 0:
            val_item = _read_varint_pos(data, offset, n)
            if val_item is None:
                break
            _, offset = val_item
        elif wire == 1:
            offset += 8
        elif wire == 2:
            len_item = _read_varint_pos(data, offset, n)
            if len_item is None:
                break
            length, offset = len_item
            end = offset + length
            if end > n:
                break
            if field == 1:
                result["time"] = protobuf_time(data[offset:end])
            elif field == 6:
                result["first"] = protobuf_time(data[offset:end])
            elif field == 7:
                result["end"] = protobuf_time(data[offset:end])
            elif field == 9:
                usage_bounds = (offset, end)
            elif field == 20:
                result["generation"] = 0
                so = offset
                while so < end:
                    stag_item = _read_varint_pos(data, so, end)
                    if stag_item is None:
                        break
                    stag, so = stag_item
                    sfield = stag >> 3
                    swire = stag & 7
                    if sfield == 0:
                        break
                    if swire == 0:
                        sval_item = _read_varint_pos(data, so, end)
                        if sval_item is None:
                            break
                        sval, so = sval_item
                        if sfield == 3:
                            result["generation"] = sval
                    elif swire == 1:
                        so += 8
                    elif swire == 2:
                        slen_item = _read_varint_pos(data, so, end)
                        if slen_item is None:
                            break
                        slength, so = slen_item
                        so += slength
                    elif swire == 5:
                        so += 4
                    else:
                        break
            offset = end
        elif wire == 5:
            offset += 4
        else:
            break

    if usage_bounds is None or result.get("time") is None:
        return None

    uo, uend = usage_bounds
    while uo < uend:
        tag_item = _read_varint_pos(data, uo, uend)
        if tag_item is None:
            break
        tag, uo = tag_item
        field = tag >> 3
        wire = tag & 7
        if field == 0:
            break
        if wire == 0:
            val_item = _read_varint_pos(data, uo, uend)
            if val_item is None:
                break
            val, uo = val_item
            if field == 2:
                result["input"] = val
            elif field == 3:
                result["output"] = val
            elif field == 4:
                result["cache_write"] = val
            elif field == 5:
                result["cache_read"] = val
            elif field == 9:
                result["thinking_tokens"] = val
            elif field == 10:
                result["answer_tokens"] = val
        elif wire == 1:
            uo += 8
        elif wire == 2:
            len_item = _read_varint_pos(data, uo, uend)
            if len_item is None:
                break
            length, uo = len_item
            end = uo + length
            if end > uend:
                break
            if field == 11:
                try:
                    result["response"] = data[uo:end].decode("utf-8")
                except UnicodeDecodeError:
                    pass
            uo = end
        elif wire == 5:
            uo += 4
        else:
            break

    if sum(result.get(key, 0) for key in ("input", "output", "cache_read", "cache_write")) == 0:
        return None
    return result


def _conversation_db_path(file: Path, conversation: str) -> Path | None:
    if len(file.parents) <= 4:
        return None
    return file.parents[4] / "conversations" / f"{conversation}.db"


def _wal_absent_or_empty(database: Path) -> bool:
    """Return True only when a WAL DB has no live -shm and no non-empty -wal file."""
    try:
        if Path(f"{database}-shm").exists():
            return False
        wal = Path(f"{database}-wal")
        if not wal.exists():
            return True
        return wal.stat().st_size == 0
    except OSError:
        return False


def _query_database_connection(
    connection: sqlite3.Connection, needed_steps: set[int] | None
) -> dict[int, dict[str, Any]]:
    connection.execute("PRAGMA query_only=ON")
    connection.execute("PRAGMA busy_timeout=2500")
    output: dict[int, dict[str, Any]] = {}
    needed_gens: set[int] = set()

    if needed_steps is None:
        rows = connection.execute(
            "SELECT idx, metadata FROM steps WHERE step_type IN (15, 23) AND metadata IS NOT NULL ORDER BY idx"
        )
        for index, data in rows:
            if not isinstance(data, bytes):
                continue
            info = protobuf_step(data)
            if not info:
                continue
            if "generation" in info:
                needed_gens.add(int(info["generation"]))
            output[int(index)] = info
    else:
        sorted_steps = sorted(needed_steps)
        for start in range(0, len(sorted_steps), SQLITE_IN_CHUNK):
            chunk = sorted_steps[start : start + SQLITE_IN_CHUNK]
            placeholders = ",".join("?" for _ in chunk)
            rows = connection.execute(
                f"SELECT idx, metadata FROM steps WHERE idx IN ({placeholders}) AND step_type IN (15, 23) AND metadata IS NOT NULL",
                chunk,
            )
            for index, data in rows:
                if not isinstance(data, bytes):
                    continue
                info = protobuf_step(data)
                if not info:
                    continue
                if "generation" in info:
                    needed_gens.add(int(info["generation"]))
                output[int(index)] = info

    if output and needed_gens:
        generations: dict[int, str] = {}
        sorted_gens = sorted(needed_gens)
        for start in range(0, len(sorted_gens), SQLITE_IN_CHUNK):
            chunk = sorted_gens[start : start + SQLITE_IN_CHUNK]
            placeholders = ",".join("?" for _ in chunk)
            rows = connection.execute(
                f"SELECT idx, data FROM gen_metadata WHERE idx IN ({placeholders}) AND data IS NOT NULL",
                chunk,
            )
            for index, data in rows:
                if isinstance(data, bytes):
                    model = protobuf_model(data)
                    if model:
                        generations[int(index)] = model
        for info in output.values():
            if "generation" in info:
                model = generations.get(int(info["generation"]), "")
                if model:
                    info["model"] = normalize_model(model)
    return output


def _database_info_checked(
    file: Path, conversation: str, needed_steps: set[int] | None = None, kind: str = "app"
) -> tuple[dict[int, dict[str, Any]], bool]:
    database = _conversation_db_path(file, conversation)
    if database is None or not database.is_file():
        # If an app conversation was modified very recently, its DB may not have flushed yet;
        # otherwise (older or DB-less transcript) treat as cacheable so we don't thrash cache.
        if kind == "app":
            try:
                if time.time() - file.stat().st_mtime < RECENT_VOLATILE_SEC:
                    return {}, False
            except OSError:
                return {}, False
        return {}, True
    if needed_steps is not None and not needed_steps:
        return {}, True

    try:
        db_resolved = database.resolve()
        base_uri = db_resolved.as_uri()
    except (OSError, ValueError):
        db_resolved = database
        base_uri = f"file:{quote(str(database))}"
    ro_uri = f"{base_uri}?mode=ro"
    immutable_uri = f"{base_uri}?mode=ro&immutable=1"

    for attempt in range(2):
        connection = None
        try:
            connection = sqlite3.connect(ro_uri, uri=True, timeout=2.5)
            return _query_database_connection(connection, needed_steps), True
        except sqlite3.OperationalError:
            # Cleanly checkpointed WAL DBs have no -wal/-shm, so SQLite rejects ?mode=ro
            # because it cannot create -shm read-only. Using immutable=1 ONLY when -wal/-shm
            # are absent/empty performs passive pread() with zero writes and zero file locks,
            # guaranteeing we never touch or disrupt Antigravity's files.
            if _wal_absent_or_empty(db_resolved):
                imm_conn = None
                try:
                    imm_conn = sqlite3.connect(immutable_uri, uri=True, timeout=2.5)
                    imm_data = _query_database_connection(imm_conn, needed_steps)
                    # Re-verify no live WAL appeared mid-read; if it did, return data but don't cache it.
                    return imm_data, _wal_absent_or_empty(db_resolved)
                except (OSError, sqlite3.Error, ValueError):
                    return {}, False
                finally:
                    if imm_conn is not None:
                        try:
                            imm_conn.close()
                        except sqlite3.Error:
                            pass
            if attempt == 0:
                time.sleep(0.05)
                continue
            return {}, False
        except (OSError, sqlite3.Error, ValueError):
            return {}, False
        finally:
            if connection is not None:
                try:
                    connection.close()
                except sqlite3.Error:
                    pass
    return {}, False


def database_info(file: Path, conversation: str, needed_steps: set[int] | None = None) -> dict[int, dict[str, Any]]:
    info, _ = _database_info_checked(file, conversation, needed_steps)
    return info


def _antigravity_roots() -> list[tuple[Path, str, str]]:
    data_root = (os.environ.get("ANTIGRAVITY_DATA_ROOT") or "").strip()
    brain_root = (os.environ.get("ANTIGRAVITY_BRAIN_ROOT") or "").strip()
    if data_root or brain_root:
        root = Path(data_root) if data_root else Path(brain_root).parent
        return [(root, "Antigravity", "app")]
    home = Path.home()
    return [
        (home / ".gemini" / "antigravity", "Antigravity", "app"),
        (home / ".gemini" / "antigravity-insiders", "Antigravity Insiders", "app"),
        (home / ".gemini" / "antigravity-cli", "Antigravity CLI", "cli"),
        (home / ".gemini" / "antigravity-acp", "Antigravity ACP", "cli"),
    ]


def transcript_files() -> list[tuple[Path, str, str, str]]:
    files: list[tuple[Path, str, str, str]] = []
    brain_override = (os.environ.get("ANTIGRAVITY_BRAIN_ROOT") or "").strip()
    if brain_override:
        scan_targets = [(Path(brain_override), "Antigravity", "app")]
    else:
        scan_targets = [(root / "brain", agent, kind) for root, agent, kind in _antigravity_roots()]
    path_join = os.path.join
    is_file = os.path.isfile
    for brain, agent, kind in scan_targets:
        try:
            with os.scandir(brain) as entries:
                for entry in entries:
                    if not entry.is_dir():
                        continue
                    fp = path_join(entry.path, ".system_generated", "logs", "transcript_full.jsonl")
                    if is_file(fp):
                        files.append((Path(fp), entry.name, agent, kind))
        except OSError:
            continue
    return files


def record_cost(model: str, inp: int, out: int, cache_read: int, cache_write: int) -> float | None:
    price = PRICES.get(model) or PRICES.get(normalize_model(model))
    if not price:
        return None
    return (
        inp * price["input"]
        + out * price["output"]
        + cache_read * price["cache_read"]
        + cache_write * price["cache_write"]
    ) / 1_000_000


def _extract_compact_candidate(raw_line: bytes) -> tuple[Any, ...] | None:
    if b'"output_tokens"' not in raw_line:
        return None
    try:
        item = json.loads(raw_line)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    if not isinstance(item, dict):
        return None
    src = item.get("source")
    is_checkpoint = src == "SYSTEM" and item.get("type") == "CHECKPOINT"
    if src != "MODEL" and not is_checkpoint:
        return None
    at = parse_time(item.get("created_at"))
    if at is None:
        return None
    raw_model = item.get("model") if isinstance(item.get("model"), str) else ""
    step = item.get("step_index")
    inp = number(item.get("input_tokens"))
    out = number(item.get("output_tokens"))
    cr = number(item.get("cache_read_tokens", item.get("cache_read", 0)))
    cw = number(item.get("cache_write_tokens", item.get("cache_write", 0)))
    raw_status = item.get("status")
    status_upper = raw_status.strip().upper() if isinstance(raw_status, str) else ""
    is_non_done = bool(status_upper and status_upper not in ("DONE", "COMPLETED", "OK", "SUCCESS"))
    return (
        raw_model,
        inp,
        out,
        cr,
        cw,
        bool(item.get("thinking")),
        bool(item.get("tool_calls")),
        bool(item.get("content")),
        at,
        step,
        is_checkpoint,
        is_non_done,
    )


def _is_byom_raw_model(raw: str) -> bool:
    return bool(raw and ("/" in raw or "byom" in raw.lower()))


def _build_records_from_candidates(
    candidates: list[tuple[Any, ...]],
    database: dict[int, dict[str, Any]],
    conversation: str,
    agent: str,
    kind: str,
) -> list[dict[str, Any]]:
    if not candidates:
        return []
    latest: dict[str, dict[str, Any]] = {}
    step_slots: dict[int, list[str]] = {}
    step_slot_seq: dict[int, int] = {}
    raw_to_served_counts: dict[str, dict[str, int]] = {}
    conv_has_byom = any(
        _is_byom_raw_model(c[0])
        for c in candidates
        if not c[10] and c[0]
    )
    for cand in candidates:
        (
            raw_model_in,
            inp,
            out,
            cache_read,
            cache_write,
            has_thinking_summary,
            has_tool_calls,
            has_content,
            at,
            step,
            is_checkpoint,
        ) = cand[:11]
        is_non_done = bool(cand[11]) if len(cand) > 11 else False
        raw_model = raw_model_in
        if not raw_model and is_checkpoint:
            raw_model = "checkpoint"
        model = normalize_model(raw_model) if raw_model and raw_model != "checkpoint" else "unknown"
        effort = extract_effort(raw_model)
        if inp + out + cache_read + cache_write == 0:
            continue
        candidate_db = database.get(step) if isinstance(step, int) else None
        # Guard against conversation rollback/retry step_index reuse:
        # only enrich from DB when timestamp and token counters match the JSONL entry.
        from_database = None
        if candidate_db and candidate_db.get("time") is not None:
            dt_sec = abs((candidate_db["time"] - at).total_seconds())
            if (
                dt_sec <= 5
                and candidate_db.get("output", 0) == out
                and candidate_db.get("input", 0) == inp
                and candidate_db.get("cache_read", 0) == cache_read
            ):
                from_database = candidate_db
        db_model_applied = False
        if from_database and from_database.get("model"):
            db_model = from_database["model"]
            # Preserve third-party/BYOM provider namespace (e.g. `sevenai/gemini-4-neon` or
            # `MODEL_GOOGLE_GEMINI_INTERNAL_BYOM`), including CHECKPOINT compaction steps inside
            # BYOM conversations, so bare DB `gen_metadata` entries never pull BYOM traffic into Gemini stats.
            block_bare_db = (_is_byom_raw_model(raw_model) or (is_checkpoint and conv_has_byom)) and not _is_byom_raw_model(db_model)
            if not block_bare_db:
                model = db_model
                db_model_applied = True
                if raw_model and raw_model != "checkpoint" and not _is_byom_raw_model(raw_model):
                    base_rm = EFFORT_SUFFIX.sub("", raw_model.strip().lower()).strip()
                    if base_rm:
                        counts = raw_to_served_counts.setdefault(base_rm, {})
                        counts[model] = counts.get(model, 0) + 1
        if from_database and from_database.get("time"):
            at = from_database["time"]

        raw_think = number(from_database.get("thinking_tokens", 0)) if from_database else 0
        raw_ans = number(from_database.get("answer_tokens", 0)) if from_database else 0
        has_token_split = bool(
            from_database
            and out > 0
            and (raw_think > 0 or raw_ans > 0)
            and (raw_think + raw_ans == out)
        )
        thinking_tokens = raw_think if has_token_split else 0
        answer_tokens = raw_ans if has_token_split else 0

        has_tool_no_content = (
            not is_checkpoint
            and has_tool_calls
            and not has_content
        )
        is_pure_tool = has_tool_no_content and not has_thinking_summary
        is_e2e_tool = is_pure_tool
        ttft_ms = 0
        duration_ms = 0
        speed = 0.0
        speed_output = 0
        speed_kind = ""
        if from_database:
            first = from_database.get("first")
            ended = from_database.get("end")
            if ended and ended >= at:
                duration_ms = round((ended - at).total_seconds() * 1000)
            raw_ttft_ms = (
                round((first - at).total_seconds() * 1000)
                if (first and first >= at and (not ended or first <= ended))
                else 0
            )
            raw_decode_ms = (duration_ms - raw_ttft_ms) if (duration_ms > 0 and raw_ttft_ms > 0) else 0
            ttft_ratio = (raw_ttft_ms / duration_ms) if (duration_ms > 0 and raw_ttft_ms > 0) else 0.0
            is_buffered_thinking = bool(
                duration_ms > 0
                and raw_ttft_ms > 0
                and (has_thinking_summary or (has_token_split and thinking_tokens > answer_tokens))
                and raw_decode_ms < BUFFERED_THINKING_DECODE_MS
                and ttft_ratio >= BUFFERED_THINKING_TTFT_RATIO
            )
            if not is_e2e_tool and has_tool_no_content and duration_ms > 0 and raw_ttft_ms > 0:
                if raw_decode_ms < TOOL_SHORT_DECODE_MS or ttft_ratio > MAX_TTFT_RATIO:
                    is_e2e_tool = True
            if is_non_done:
                speed_kind = "error_e2e"
                if duration_ms > 0:
                    ttft_ms = 0 if is_e2e_tool else raw_ttft_ms
                    if duration_ms >= 100 and out > 0:
                        e2e_sp = out / (duration_ms / 1000)
                        if e2e_sp <= MAX_DECODE_SPEED_TPS:
                            speed = e2e_sp
            elif is_e2e_tool:
                if duration_ms >= 100 and out > 0:
                    e2e_sp = out / (duration_ms / 1000)
                    if e2e_sp <= MAX_DECODE_SPEED_TPS:
                        speed = e2e_sp
                        speed_kind = "tool_e2e"
            elif duration_ms > 0:
                ttft_ms = raw_ttft_ms
                if raw_ttft_ms == 0:
                    if duration_ms >= 100 and out > 0:
                        e2e_sp = out / (duration_ms / 1000)
                        if e2e_sp <= MAX_DECODE_SPEED_TPS:
                            speed = e2e_sp
                            speed_kind = "no_ttft_e2e"
                else:
                    silent_thinking_split = bool(
                        has_token_split and not has_thinking_summary and thinking_tokens > 0
                    )
                    decode_num = answer_tokens if silent_thinking_split else out
                    is_short_tail = (
                        raw_decode_ms < SHORT_DECODE_MS
                        or ttft_ratio > MAX_TTFT_RATIO
                        or (has_thinking_summary and raw_decode_ms < THINKING_SHORT_DECODE_MS)
                        or is_buffered_thinking
                        or decode_num < MIN_STEADY_DECODE_TOKENS
                        or (silent_thinking_split and answer_tokens <= 0)
                    )
                    if is_short_tail:
                        if duration_ms >= 100 and out > 0:
                            e2e_sp = out / (duration_ms / 1000)
                            if e2e_sp <= MAX_DECODE_SPEED_TPS:
                                speed = e2e_sp
                                speed_kind = "short_e2e"
                    elif decode_num > 0:
                        cand_sp = decode_num / (raw_decode_ms / 1000)
                        if cand_sp <= MAX_DECODE_SPEED_TPS:
                            speed = cand_sp
                            speed_output = decode_num
                            speed_kind = "decode_answer" if silent_thinking_split else "decode"
                        elif duration_ms >= 100 and out > 0:
                            e2e_sp = out / (duration_ms / 1000)
                            if e2e_sp <= MAX_DECODE_SPEED_TPS:
                                speed = e2e_sp
                                speed_kind = "short_e2e"
        if is_non_done and not speed_kind:
            speed_kind = "error_e2e"
        is_speed_e2e = bool(speed > 0 and speed_kind in ("tool_e2e", "short_e2e", "no_ttft_e2e", "error_e2e"))
        response = from_database.get("response") if from_database else ""
        record = {
            "time": at,
            "ts": at.timestamp(),
            "day": at.date().isoformat(),
            "agent": agent,
            "kind": kind,
            "conversation": conversation,
            "step": step,
            "model": model,
            "raw_model": raw_model,
            "effort": effort,
            "input": inp,
            "output": out,
            "thinking_tokens": thinking_tokens,
            "answer_tokens": answer_tokens,
            "cache_read": cache_read,
            "cache_write": cache_write,
            "cost": record_cost(model, inp, out, cache_read, cache_write),
            "ttft_ms": ttft_ms,
            "duration_ms": duration_ms,
            "speed": speed,
            "speed_output": speed_output,
            "speed_kind": speed_kind,
            "speed_e2e": is_speed_e2e,
            "response": response,
            "_db_model_set": db_model_applied,
            "_is_non_done": is_non_done,
        }

        def _streaming_models_match(prev_rec: dict[str, Any], cur_rec: dict[str, Any]) -> bool:
            prev_rm = prev_rec.get("raw_model") or ""
            cur_rm = cur_rec.get("raw_model") or ""
            if (prev_rm == "checkpoint") != (cur_rm == "checkpoint"):
                return False
            if bool(prev_rec.get("_is_non_done")) != bool(cur_rec.get("_is_non_done")):
                return False
            if (
                prev_rec["model"] == cur_rec["model"]
                or prev_rec["model"] == "unknown"
                or cur_rec["model"] == "unknown"
            ):
                return True
            return bool(prev_rm and cur_rm and prev_rm == cur_rm)

        if response:
            key = f"{conversation}:response:{response}"
            if isinstance(step, int) and step in step_slots:
                remaining_slots = []
                for existing_key in step_slots[step]:
                    if existing_key == key:
                        continue
                    prev = latest.get(existing_key)
                    if (
                        prev is not None
                        and abs(prev["ts"] - record["ts"]) <= 5
                        and _streaming_models_match(prev, record)
                        and record["output"] >= prev["output"]
                    ):
                        latest.pop(existing_key, None)
                    else:
                        remaining_slots.append(existing_key)
                remaining_slots.append(key)
                step_slots[step] = remaining_slots
            elif isinstance(step, int):
                step_slots[step] = [key]
            latest[key] = record
        elif isinstance(step, int):
            matched_key = None
            for existing_key in step_slots.get(step, ()):
                prev = latest.get(existing_key)
                if (
                    prev is not None
                    and abs(prev["ts"] - record["ts"]) <= 5
                    and _streaming_models_match(prev, record)
                    and record["output"] >= prev["output"]
                ):
                    matched_key = existing_key
                    break
            if matched_key is not None:
                latest[matched_key] = record
            else:
                slot_idx = step_slot_seq.get(step, 0)
                step_slot_seq[step] = slot_idx + 1
                key = f"{conversation}:{step}:{slot_idx}"
                step_slots.setdefault(step, []).append(key)
                latest[key] = record
        else:
            key = f"{conversation}:{at.isoformat()}"
            latest[key] = record

    parsed_list = list(latest.values())
    # Reuse the same conversation's observed raw_model -> served_model mapping for calls
    # that missed DB model enrichment (prevents splitting e.g. gemini-4-argon vs gemini-4-argon-trial).
    if raw_to_served_counts:
        raw_to_served = {
            rm: max(counts.items(), key=lambda kv: kv[1])[0]
            for rm, counts in raw_to_served_counts.items()
        }
        for r in parsed_list:
            rm_raw = r.get("raw_model") or ""
            base_rm = EFFORT_SUFFIX.sub("", rm_raw.strip().lower()).strip() if rm_raw and rm_raw != "checkpoint" else ""
            if (
                not r.get("_db_model_set")
                and not _is_byom_raw_model(rm_raw)
                and base_rm in raw_to_served
            ):
                mapped = raw_to_served[base_rm]
                if mapped != r["model"]:
                    r["model"] = mapped
                    r["cost"] = record_cost(r["model"], r["input"], r["output"], r["cache_read"], r["cache_write"])
    for r in parsed_list:
        r.pop("_db_model_set", None)
        r.pop("_is_non_done", None)
    # If any record had empty raw_model (or checkpoint) and missed DB enrichment (e.g. rollback),
    # inherit the model from the nearest chronologically resolved record in the same conversation.
    if any(r["model"] == "unknown" for r in parsed_list):
        resolved = sorted((r for r in parsed_list if r["model"] != "unknown"), key=lambda r: r["ts"])
        if resolved:
            resolved_ts = [r["ts"] for r in resolved]
            for r in parsed_list:
                if r["model"] != "unknown":
                    continue
                pos = bisect_left(resolved_ts, r["ts"])
                if pos == 0:
                    neighbor = resolved[0]
                elif pos >= len(resolved):
                    neighbor = resolved[-1]
                else:
                    before = resolved[pos - 1]
                    after = resolved[pos]
                    neighbor = before if (r["ts"] - before["ts"]) <= (after["ts"] - r["ts"]) else after
                r["model"] = neighbor["model"]
                r["cost"] = record_cost(r["model"], r["input"], r["output"], r["cache_read"], r["cache_write"])
    return parsed_list


def _compute_cacheable(file: Path, conversation: str, kind: str, parsed_list: list[dict[str, Any]], db_ok: bool) -> bool:
    cacheable = db_ok
    now_ts = time.time()
    if cacheable and any(r["duration_ms"] == 0 and (now_ts - r["ts"]) < RECENT_VOLATILE_SEC for r in parsed_list):
        db_path = _conversation_db_path(file, conversation)
        if db_path is not None and (db_path.is_file() or kind == "app"):
            cacheable = False
    return cacheable


def _parse_file_incremental(
    file: Path,
    conversation: str,
    agent: str,
    kind: str,
    prev_tail: tuple[Any, ...] | None,
    db_sig: tuple[int, ...] | None,
) -> tuple[list[dict[str, Any]], bool, bool, tuple[Any, ...] | None]:
    """Read-only incremental byte-offset tail + delta SQLite parser for active transcript_full.jsonl.

    Verifies (st_ino, st_size >= prev_off, 64B tail fingerprint) before resuming; any rotation,
    truncation, or mismatch transparently falls back to a full byte-0 parse.
    Returns (records, cacheable, unchanged_vs_prev_tail, new_tail_state).
    """
    try:
        with file.open("rb") as fh:
            st_fd = os.fstat(fh.fileno())
            file_size = st_fd.st_size
            resumed = False
            start_off = 0
            cands: list[tuple[Any, ...]] = []
            db_map: dict[int, dict[str, Any]] = {}
            prev_db_sig: tuple[int, ...] | None = None
            unmatched_steps: set[int] = set()
            prev_parsed: list[dict[str, Any]] = []
            prev_had_extra_tail = False
            tail64 = b""

            if prev_tail is not None:
                p_ino, p_off, p_tail64, p_cands, p_db, p_db_sig, p_unmatched, p_parsed = prev_tail[:8]
                p_had_extra = bool(prev_tail[8]) if len(prev_tail) > 8 else False
                if st_fd.st_ino == p_ino and file_size >= p_off:
                    if p_off == 0:
                        resumed = True
                    elif p_tail64:
                        fh.seek(max(0, p_off - len(p_tail64)))
                        if fh.read(len(p_tail64)) == p_tail64:
                            resumed = True
                if resumed:
                    start_off = p_off
                    cands = p_cands
                    db_map = p_db
                    prev_db_sig = p_db_sig
                    unmatched_steps = p_unmatched
                    prev_parsed = p_parsed
                    prev_had_extra_tail = p_had_extra
                    tail64 = p_tail64

            new_cands_count = 0
            new_steps: set[int] = set()
            consumed_off = start_off
            has_unparsed_tail = False
            extra_tail_cands: list[tuple[Any, ...]] = []

            if file_size > start_off:
                fh.seek(start_off)
                if resumed:
                    delta = fh.read(file_size - start_off)
                    last_nl = delta.rfind(b"\n")
                    if last_nl >= 0:
                        complete = delta[: last_nl + 1]
                        consumed_off = start_off + len(complete)
                        tail64 = complete[-64:] if len(complete) >= 64 else (tail64 + complete)[-64:]
                        for raw_line in complete.splitlines():
                            cand = _extract_compact_candidate(raw_line)
                            if cand is not None:
                                cands.append(cand)
                                new_cands_count += 1
                                st_idx = cand[9]
                                if isinstance(st_idx, int):
                                    new_steps.add(st_idx)
                    tail_rem = delta[last_nl + 1 :] if last_nl >= 0 else delta
                    stripped_tail = tail_rem.strip()
                    if stripped_tail:
                        try:
                            json.loads(stripped_tail)
                        except (ValueError, UnicodeDecodeError):
                            has_unparsed_tail = True
                        else:
                            cand_tail = _extract_compact_candidate(stripped_tail)
                            if cand_tail is not None:
                                extra_tail_cands.append(cand_tail)
                                new_cands_count += 1
                                st_idx = cand_tail[9]
                                if isinstance(st_idx, int):
                                    new_steps.add(st_idx)
                    else:
                        has_unparsed_tail = False
                else:
                    raw_all_len = 0
                    last_tail = bytearray()
                    last_raw_line = b""
                    for raw_line in fh:
                        raw_all_len += len(raw_line)
                        last_raw_line = raw_line
                        if len(raw_line) >= 64:
                            last_tail[:] = raw_line[-64:]
                        else:
                            last_tail.extend(raw_line)
                            if len(last_tail) > 64:
                                del last_tail[:-64]
                        cand = _extract_compact_candidate(raw_line)
                        if cand is not None:
                            cands.append(cand)
                            new_cands_count += 1
                            st_idx = cand[9]
                            if isinstance(st_idx, int):
                                new_steps.add(st_idx)
                    if raw_all_len > 0 and last_tail and last_tail[-1] == 10:
                        consumed_off = raw_all_len
                        tail64 = bytes(last_tail)
                    else:
                        consumed_off = 0
                        tail64 = b""
                        stripped_last = last_raw_line.strip()
                        if stripped_last:
                            try:
                                json.loads(stripped_last)
                            except (ValueError, UnicodeDecodeError):
                                has_unparsed_tail = True
    except OSError:
        return [], False, False, None

    effective_cands = (cands + extra_tail_cands) if extra_tail_cands else cands
    has_extra_tail = bool(extra_tail_cands)
    tail_dropped = bool(resumed and prev_had_extra_tail and not has_extra_tail and consumed_off == start_off)
    fully_consumed = not has_unparsed_tail
    if not effective_cands:
        new_tail = (st_fd.st_ino, consumed_off, tail64, cands, db_map, db_sig, unmatched_steps, [], False) if consumed_off > 0 else None
        return [], fully_consumed, (resumed and not prev_parsed), new_tail

    steps_to_query: set[int] = set(new_steps)
    if not resumed:
        for c in effective_cands:
            if isinstance(c[9], int):
                steps_to_query.add(c[9])
    elif db_sig != prev_db_sig:
        steps_to_query.update(unmatched_steps)
        recent_tail_steps: list[int] = []
        for c in reversed(effective_cands):
            st_idx = c[9]
            if isinstance(st_idx, int) and st_idx not in recent_tail_steps:
                recent_tail_steps.append(st_idx)
                if len(recent_tail_steps) >= 5:
                    break
        steps_to_query.update(recent_tail_steps)

    db_changed = False
    if steps_to_query:
        delta_db, db_ok = _database_info_checked(file, conversation, steps_to_query, kind=kind)
        if db_ok:
            for st_idx in steps_to_query:
                fresh_info = delta_db.get(st_idx)
                if fresh_info is not None:
                    if db_map.get(st_idx) != fresh_info:
                        db_map[st_idx] = fresh_info
                        db_changed = True
                    if fresh_info.get("end") is not None:
                        unmatched_steps.discard(st_idx)
                    else:
                        unmatched_steps.add(st_idx)
                else:
                    if st_idx in db_map:
                        db_map.pop(st_idx, None)
                        db_changed = True
                    unmatched_steps.add(st_idx)
        else:
            unmatched_steps.update(steps_to_query)
            parsed_fallback = _build_records_from_candidates(effective_cands, db_map, conversation, agent, kind)
            unchanged_fb = resumed and parsed_fallback == prev_parsed
            eff_recs = prev_parsed if unchanged_fb else parsed_fallback
            new_tail = (st_fd.st_ino, consumed_off, tail64, cands, db_map, prev_db_sig, unmatched_steps, eff_recs, has_extra_tail) if consumed_off > 0 else None
            return eff_recs, False, unchanged_fb, new_tail
    else:
        db_ok = True

    if resumed and new_cands_count == 0 and not db_changed and not tail_dropped:
        cacheable = fully_consumed and _compute_cacheable(file, conversation, kind, prev_parsed, db_ok)
        new_tail = (st_fd.st_ino, consumed_off, tail64, cands, db_map, db_sig, unmatched_steps, prev_parsed, has_extra_tail) if consumed_off > 0 else None
        return prev_parsed, cacheable, True, new_tail

    parsed_list = _build_records_from_candidates(effective_cands, db_map, conversation, agent, kind)
    cacheable = fully_consumed and _compute_cacheable(file, conversation, kind, parsed_list, db_ok)
    unchanged = resumed and parsed_list == prev_parsed
    eff_recs = prev_parsed if unchanged else parsed_list
    new_tail = (st_fd.st_ino, consumed_off, tail64, cands, db_map, db_sig, unmatched_steps, eff_recs, has_extra_tail) if consumed_off > 0 else None
    return eff_recs, cacheable, unchanged, new_tail


def _parse_file_checked(file: Path, conversation: str, agent: str, kind: str) -> tuple[list[dict[str, Any]], bool]:
    recs, cacheable, _, _ = _parse_file_incremental(file, conversation, agent, kind, prev_tail=None, db_sig=None)
    return recs, cacheable


_DEFAULT_PARSE_FILE_CHECKED = _parse_file_checked


def parse_file(file: Path, conversation: str, agent: str, kind: str) -> list[dict[str, Any]]:
    records, _ = _parse_file_checked(file, conversation, agent, kind)
    return records


def _stat_pair(path: Path | str | None) -> tuple[int, int]:
    if path is None:
        return (0, 0)
    try:
        st = os.stat(path)
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return (0, 0)


def _file_signature(file: Path, conversation: str, kind: str) -> list[int]:
    f_str = str(file)
    j_mtime, j_size = _stat_pair(f_str)
    # Fast string-based db path avoids 4x pathlib parse_parts / _make_child calls per file on every poll
    parts = f_str.rsplit(os.sep, 5)
    if len(parts) == 6 and parts[0]:
        db_str: str | None = f"{parts[0]}{os.sep}conversations{os.sep}{conversation}.db"
    else:
        db_p = _conversation_db_path(file, conversation)
        db_str = str(db_p) if db_p is not None else None
    d_mtime, d_size = _stat_pair(db_str)
    w_mtime, w_size = _stat_pair(f"{db_str}-wal") if db_str is not None else (0, 0)
    return [j_mtime, j_size, d_mtime, d_size, w_mtime, w_size]


def _usage_cache_dir() -> Path | None:
    override = os.environ.get("ANTIGRAVITY_USAGE_CACHE_DIR")
    if override is not None:
        cleaned = override.strip()
        if not cleaned or cleaned.lower() in ("0", "none", "off", "false"):
            return None
        return Path(cleaned)
    xdg = os.environ.get("XDG_CACHE_HOME")
    base = Path(xdg) if xdg else Path.home() / ".cache"
    return base / "antigravity-gemini-usage"


def _cache_file_path() -> Path | None:
    root = _usage_cache_dir()
    return root / f"records-cache-v{CACHE_VERSION}.json" if root is not None else None


def _settings_file_path() -> Path | None:
    override = os.environ.get("ANTIGRAVITY_USAGE_SETTINGS_PATH")
    if override is not None:
        cleaned = override.strip()
        if not cleaned or cleaned.lower() in ("0", "none", "off", "false"):
            return None
        return Path(cleaned)
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / "antigravity-gemini-usage" / "settings.json"


_ABS_PATH_PREFIX = r"(?:/(?:Users|home|private|var|tmp|opt|etc|Volumes|mnt|root|srv|Library)/|[A-Za-z]:[/\\])"
_RE_ABS_PATH = re.compile(
    rf"""(?:'{_ABS_PATH_PREFIX}(?:\\.|[^'\r\n])*'?|"{_ABS_PATH_PREFIX}(?:\\.|[^"\r\n])*"?|{_ABS_PATH_PREFIX}[^\s:'",)]+)"""
)
MAX_PEER_GZIP_BYTES = 64 * 1024 * 1024


def _safe_error_text(raw: Any, max_len: int = 240) -> str:
    """Strip absolute local filesystem paths before returning or persisting error messages."""
    text = str(raw or "").strip()
    if not text:
        return ""
    text = _RE_ABS_PATH.sub("<path>", text)
    text = re.sub(r"[\x00-\x1f\x7f]+", " ", text).strip()
    return text[:max_len]


def _should_chmod_private_dir(path: Path) -> bool:
    """Only chmod 0700 app-dedicated directories, never $HOME, /tmp, ~/.config, ~/.cache, or system roots."""
    try:
        res = path.resolve()
    except OSError:
        res = path
    if res.parent == res:
        return False
    protected: set[Path] = set()
    try:
        home = Path.home().resolve()
        protected.update({home, home / ".config", home / ".cache", home / ".local"})
    except OSError:
        pass
    try:
        protected.add(Path(tempfile.gettempdir()).resolve())
    except OSError:
        pass
    for env_k in ("XDG_CONFIG_HOME", "XDG_CACHE_HOME"):
        ev = (os.environ.get(env_k) or "").strip()
        if ev:
            try:
                protected.add(Path(ev).resolve())
            except OSError:
                pass
    if res in protected:
        return False
    name_low = res.name.lower()
    if name_low in ("antigravity-gemini-usage", "sync-peers"):
        return True
    try:
        return any(p.name.lower() == "antigravity-gemini-usage" for p in res.parents)
    except OSError:
        return False


def _ensure_private_dir(path: Path) -> None:
    existed = path.exists()
    path.mkdir(parents=True, exist_ok=True)
    if not existed or _should_chmod_private_dir(path):
        try:
            os.chmod(path, 0o700)
        except OSError:
            pass


def _ensure_private_file(path: Path) -> None:
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _append_private_line(path: Path, line: str) -> None:
    _ensure_private_dir(path.parent)
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(str(path), flags, 0o600)
    try:
        if hasattr(os, "fchmod"):
            try:
                os.fchmod(fd, 0o600)
            except OSError:
                pass
        opened_fd = fd
        fd = -1
        with os.fdopen(opened_fd, "w", encoding="utf-8") as handle:
            handle.write(line)
    except Exception:
        if fd >= 0:
            try:
                os.close(fd)
            except OSError:
                pass
        raise


def _read_bounded_gzip_text(path: Path, max_bytes: int = MAX_PEER_GZIP_BYTES, *, strict: bool = False) -> str:
    chunks: list[bytes] = []
    total = 0
    with gzip.open(path, "rb") as gz:
        while True:
            chunk = gz.read(65536)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise ValueError("gzip peer shard exceeds size limit")
            chunks.append(chunk)
    raw = chunks[0] if len(chunks) == 1 else b"".join(chunks)
    return raw.decode("utf-8", errors="strict" if strict else "ignore")


def _relative_transcript_cache_key(file: Path) -> str:
    """Store cache keys without $HOME or OS usernames on disk."""
    try:
        home = Path.home()
        for base, prefix in ((home / ".gemini", "g:"), (home, "h:")):
            try:
                return prefix + file.relative_to(base).as_posix()
            except ValueError:
                pass
    except OSError:
        pass
    return "ext:" + hashlib.sha256(str(file).encode("utf-8", errors="ignore")).hexdigest()[:24]


def _default_device_name() -> str:
    env_name = (os.environ.get("ANTIGRAVITY_DEVICE_NAME") or "").strip()
    if env_name:
        return env_name[:48]
    # Privacy-safe neutral default (never leak real-name computer hostnames by default;
    # users can still set any friendly device_name in Settings or ANTIGRAVITY_DEVICE_NAME).
    sys_name = (platform.system() or "").strip().lower()
    if sys_name == "darwin":
        return "Mac"
    if sys_name == "windows":
        return "Windows"
    if sys_name == "linux":
        return "Linux"
    return "Device"


def _default_device_id() -> str:
    env_id = (os.environ.get("ANTIGRAVITY_DEVICE_ID") or "").strip().lower()
    if env_id and DEVICE_ID_RE.match(env_id):
        return env_id
    # Privacy-safe anonymous stable ID (no hostname slug embedded in Drive sync filenames).
    seed = f"{platform.node()}:{uuid.getnode()}:{Path.home()}"
    suffix = hashlib.sha256(seed.encode("utf-8", errors="ignore")).hexdigest()[:12]
    return f"dev-{suffix}"


def _device_id_file_path() -> Path | None:
    settings_path = _settings_file_path()
    return settings_path.parent / "device-id" if settings_path is not None else None


def _load_or_persist_default_device_id() -> str:
    """Return a stable device_id persisted outside settings.json so hostname/VPN/dock changes never drift."""
    global _DEVICE_ID_MEM_CACHE
    path = _device_id_file_path()
    if path is None:
        return _default_device_id()
    path_key = str(path)
    if _DEVICE_ID_MEM_CACHE is not None and _DEVICE_ID_MEM_CACHE[0] == path_key:
        if path.is_file():
            return _DEVICE_ID_MEM_CACHE[1]
    try:
        if path.is_file():
            stored = path.read_text(encoding="utf-8").strip().lower()
            if stored and DEVICE_ID_RE.match(stored):
                _DEVICE_ID_MEM_CACHE = (path_key, stored)
                return stored
    except OSError:
        pass
    computed = _default_device_id()
    try:
        _ensure_private_dir(path.parent)
        fd, tmp_name = tempfile.mkstemp(prefix=".device-id-", suffix=".tmp", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(computed + "\n")
            _ensure_private_file(Path(tmp_name))
            os.replace(tmp_name, path)
            _ensure_private_file(path)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
        _DEVICE_ID_MEM_CACHE = (path_key, computed)
    except OSError:
        pass
    return computed


def get_device_identity(settings: dict[str, Any] | None = None) -> tuple[str, str]:
    cfg = settings if isinstance(settings, dict) else load_ui_settings()
    env_id = (os.environ.get("ANTIGRAVITY_DEVICE_ID") or "").strip().lower()
    raw_id = str(cfg.get("device_id") or "").strip().lower()
    if env_id and DEVICE_ID_RE.match(env_id):
        dev_id = env_id
    elif raw_id and DEVICE_ID_RE.match(raw_id):
        dev_id = raw_id
    else:
        dev_id = _load_or_persist_default_device_id()
    raw_name = str(cfg.get("device_name") or "").strip()
    dev_name = raw_name[:48] if raw_name else _default_device_name()
    return dev_id, dev_name


def _sanitize_ui_settings(raw: Any, base: dict[str, Any] | None = None) -> dict[str, Any]:
    out = dict(DEFAULT_UI_SETTINGS if base is None else base)
    if not isinstance(raw, dict):
        return out
    if raw.get("model_display") in ("element", "element_name", "text"):
        out["model_display"] = raw["model_display"]
    if raw.get("lang") in ("auto", "zh", "en"):
        out["lang"] = raw["lang"]
    if raw.get("default_period") in ("1h", "today", "7d", "30d", "all"):
        out["default_period"] = raw["default_period"]
    rpp = raw.get("rows_per_page")
    if isinstance(rpp, int) and not isinstance(rpp, bool) and 1 <= rpp <= 500:
        out["rows_per_page"] = rpp
    ar = raw.get("auto_refresh_sec")
    if isinstance(ar, int) and not isinstance(ar, bool) and ar in (0, 5, 10, 30):
        out["auto_refresh_sec"] = ar
    if raw.get("default_x_scale") in ("active", "linear"):
        out["default_x_scale"] = raw["default_x_scale"]
    if raw.get("default_additive_mode") in ("cumulative", "per_call"):
        out["default_additive_mode"] = raw["default_additive_mode"]
    if isinstance(raw.get("semantic_colors"), bool):
        out["semantic_colors"] = raw["semantic_colors"]
    if isinstance(raw.get("show_server_quota"), bool):
        out["show_server_quota"] = raw["show_server_quota"]
    qr = raw.get("quota_refresh_sec")
    if isinstance(qr, int) and not isinstance(qr, bool) and qr in QUOTA_REFRESH_ALLOWED:
        out["quota_refresh_sec"] = qr
    rs = raw.get("reconcile_settle_sec")
    if isinstance(rs, int) and not isinstance(rs, bool) and rs in RECONCILE_SETTLE_ALLOWED:
        out["reconcile_settle_sec"] = rs
    if isinstance(raw.get("device_id"), str):
        did = raw["device_id"].strip().lower()
        if did == "" or DEVICE_ID_RE.match(did):
            out["device_id"] = did
    if isinstance(raw.get("device_name"), str):
        out["device_name"] = raw["device_name"].strip()[:48]
    if isinstance(raw.get("drive_sync_enabled"), bool):
        out["drive_sync_enabled"] = raw["drive_sync_enabled"]
    if isinstance(raw.get("drive_sync_folder"), str):
        folder = re.sub(r"[\\/:\r\n\t]+", "", raw["drive_sync_folder"]).strip()[:64]
        if folder:
            out["drive_sync_folder"] = folder
    dsi = raw.get("drive_sync_interval_sec")
    if isinstance(dsi, int) and not isinstance(dsi, bool) and dsi in DRIVE_SYNC_INTERVAL_ALLOWED:
        out["drive_sync_interval_sec"] = dsi
    return out


def load_ui_settings() -> dict[str, Any]:
    global _SETTINGS_CACHE
    path = _settings_file_path()
    if path is None:
        return dict(DEFAULT_UI_SETTINGS)
    st = _stat_pair(path)
    cache_key = (str(path), st[0], st[1])
    if st == (0, 0):
        _SETTINGS_CACHE = (cache_key, dict(DEFAULT_UI_SETTINGS))
        return dict(DEFAULT_UI_SETTINGS)
    cached_key, cached_val = _SETTINGS_CACHE
    if cached_key == cache_key:
        return dict(cached_val)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError):
        raw = {}
    parsed = _sanitize_ui_settings(raw)
    _SETTINGS_CACHE = (cache_key, parsed)
    return dict(parsed)


def save_ui_settings(patch: Any, reset: bool = False) -> dict[str, Any]:
    global _SETTINGS_CACHE
    current = dict(DEFAULT_UI_SETTINGS) if reset else load_ui_settings()
    updated = _sanitize_ui_settings(patch, base=current)
    path = _settings_file_path()
    if path is not None:
        _ensure_private_dir(path.parent)
        fd, tmp_name = tempfile.mkstemp(prefix=".settings-", suffix=".tmp", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(updated, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
            _ensure_private_file(Path(tmp_name))
            os.replace(tmp_name, path)
            _ensure_private_file(path)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
        st = _stat_pair(path)
        _SETTINGS_CACHE = ((str(path), st[0], st[1]), dict(updated))
    return updated


def _quota_cache_file_path() -> Path | None:
    root = _usage_cache_dir()
    return root / f"quota-cache-v{QUOTA_CACHE_VERSION}.json" if root is not None else None


def _quota_history_file_path() -> Path | None:
    root = _usage_cache_dir()
    return root / "quota-history.jsonl" if root is not None else None


def _drive_sync_state_path() -> Path | None:
    root = _usage_cache_dir()
    return root / "drive-sync-state.json" if root is not None else None


def _drive_traffic_log_path() -> Path | None:
    root = _usage_cache_dir()
    return root / "drive-traffic.jsonl" if root is not None else None


def _sync_peers_dir() -> Path | None:
    root = _usage_cache_dir()
    return root / "sync-peers" if root is not None else None


def _find_native_agy_sibling(agy_path: str) -> str | None:
    """Locate sibling native Antigravity CLI (`agy.native`) placed beside a Magpie wrapper (or its symlink target)."""
    try:
        p = Path(agy_path)
        native_name = "agy.native.exe" if os.name == "nt" else "agy.native"
        candidates: list[Path] = [p]
        try:
            resolved = p.resolve()
            if resolved != p:
                candidates.append(resolved)
        except OSError:
            pass
        for cand in candidates:
            if cand.name.lower() == native_name:
                continue
            sibling = cand.with_name(native_name)
            if sibling.is_file() and os.access(sibling, os.X_OK):
                return str(sibling)
    except OSError:
        return None
    return None


def _is_magpie_agy_wrapper(agy_path: str) -> bool:
    """Detect small shell launcher wrappers installed by Magpie over ~/.local/bin/agy."""
    try:
        p = Path(agy_path)
        st = p.stat()
        if st.st_size <= 0 or st.st_size > 32768:
            return False
        with p.open("rb") as fh:
            head = fh.read(4096)
        if not head.startswith(b"#!"):
            return False
        return b"magpie" in head.lower()
    except OSError:
        return False


def _agy_clean_env() -> dict[str, str]:
    """Strip API-key env vars when invoking native agy CLI so Google account subscription quota is queried."""
    return {
        k: v
        for k, v in os.environ.items()
        if k not in ("GEMINI_API_KEY", "GOOGLE_API_KEY")
    }


def _find_agy_binary() -> str | None:
    env_bin = os.environ.get("ANTIGRAVITY_AGY_BIN")
    if env_bin is not None:
        cleaned = env_bin.strip()
        if not cleaned or cleaned.lower() in ("0", "none", "off", "false"):
            return None
        candidate = Path(cleaned)
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
        found_env = shutil.which(cleaned)
        return found_env if found_env else None
    found = shutil.which("agy")
    if found:
        if _is_magpie_agy_wrapper(found):
            native = _find_native_agy_sibling(found)
            if native:
                return native
        return found
    home = Path.home()
    candidates: list[Path]
    if os.name == "nt":
        local_app = Path(os.environ.get("LOCALAPPDATA", str(home / "AppData" / "Local")))
        candidates = [
            local_app / "Antigravity" / "bin" / "agy.exe",
            home / ".local" / "bin" / "agy.exe",
            home / ".gemini" / "antigravity" / "bin" / "agy.exe",
        ]
    else:
        candidates = [
            home / ".local" / "bin" / "agy",
            home / ".gemini" / "antigravity" / "bin" / "agy",
            home / "Library" / "Application Support" / "Antigravity" / "bin" / "agy",
            Path("/opt/homebrew/bin/agy"),
            Path("/usr/local/bin/agy"),
        ]
    for path in candidates:
        try:
            if path.is_file() and os.access(path, os.X_OK):
                p_str = str(path)
                if _is_magpie_agy_wrapper(p_str):
                    native = _find_native_agy_sibling(p_str)
                    if native:
                        return native
                return p_str
        except OSError:
            continue
    return None


def _short_quota_group_name(name: str) -> str:
    low = name.strip().lower()
    if "gemini" in low:
        return "Gemini"
    if "claude" in low and "gpt" in low:
        return "Claude/GPT"
    if "claude" in low:
        return "Claude"
    if "gpt" in low:
        return "GPT"
    return name.strip()[:14] or "Quota"


def _quota_bucket_order(window: str, bucket_id: str) -> tuple[int, str]:
    w = (window or "").strip().lower()
    bid = (bucket_id or "").strip().lower()
    if w in ("5h", "5-hour", "five_hour") or "5h" in bid:
        return (0, bid)
    if w in ("weekly", "7d", "week") or "weekly" in bid:
        return (1, bid)
    return (2, bid)


def _extract_json_object(raw_text: str) -> dict[str, Any] | None:
    text = (raw_text or "").strip()
    if not text:
        return None
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    for line in reversed(text.splitlines()):
        s = line.strip()
        if s.startswith("{") and s.endswith("}"):
            try:
                parsed = json.loads(s)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                continue
    first_brace = text.find("{")
    last_brace = text.rfind("}")
    if first_brace != -1 and last_brace > first_brace:
        try:
            parsed = json.loads(text[first_brace : last_brace + 1])
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    return None


def _parse_agy_usage_output(stdout: str, stderr: str, returncode: int) -> dict[str, Any]:
    combined = f"{stdout or ''}\n{stderr or ''}"
    low_combined = combined.lower()
    payload = _extract_json_object(stdout)
    if (returncode != 0 or payload is None) and any(
        tok in low_combined
        for tok in ("usage of agy:", "unknown command", "unknown subcommand", "unexpected argument", "unrecognized")
    ):
        return {"status": "unavailable", "reason": "cli_outdated", "groups": []}

    if payload is None:
        if any(tok in low_combined for tok in ("api key", "not signed in", "not logged in", "unauthenticated", "login")):
            return {"status": "unavailable", "reason": "not_supported_auth", "message": _safe_error_text(stderr or stdout), "groups": []}
        return {
            "status": "error",
            "reason": f"invalid_output_rc_{returncode}",
            "message": _safe_error_text(stderr or stdout),
            "groups": [],
        }

    status_str = str(payload.get("status") or "").upper()
    resp_text = str(payload.get("response") or "").strip()
    cmd = payload.get("command") if isinstance(payload.get("command"), dict) else {}
    data = cmd.get("data") if isinstance(cmd.get("data"), dict) else {}

    if status_str and status_str != "SUCCESS":
        err_msg = _safe_error_text(payload.get("error") or resp_text or stderr)
        low_err = err_msg.lower()
        if any(tok in low_err for tok in ("api key", "not signed in", "not logged in", "unauthenticated", "login", "not available")):
            return {"status": "unavailable", "reason": "not_supported_auth", "message": err_msg, "groups": []}
        return {"status": "error", "reason": "command_failed", "message": err_msg, "groups": []}

    raw_groups = data.get("groups") if isinstance(data.get("groups"), list) else []
    groups: list[dict[str, Any]] = []
    for raw_g in raw_groups:
        if not isinstance(raw_g, dict):
            continue
        g_name = str(raw_g.get("name") or "").strip()
        if not g_name:
            continue
        g_desc = str(raw_g.get("description") or "").strip()
        raw_buckets = raw_g.get("buckets") if isinstance(raw_g.get("buckets"), list) else []
        buckets: list[dict[str, Any]] = []
        for raw_b in raw_buckets:
            if not isinstance(raw_b, dict):
                continue
            frac = raw_b.get("remaining_fraction")
            try:
                frac_f = max(0.0, min(1.0, float(frac))) if frac is not None else None
            except (TypeError, ValueError):
                frac_f = None
            if frac_f is None:
                continue
            bid = str(raw_b.get("id") or "").strip()
            bwin = str(raw_b.get("window") or "").strip()
            buckets.append(
                {
                    "id": bid,
                    "name": str(raw_b.get("name") or "").strip(),
                    "window": bwin,
                    "remaining_fraction": round(frac_f, 4),
                    "reset_time": str(raw_b.get("reset_time") or "").strip(),
                    "description": str(raw_b.get("description") or "").strip(),
                }
            )
        buckets.sort(key=lambda b: _quota_bucket_order(b["window"], b["id"]))
        if buckets:
            groups.append(
                {
                    "name": g_name,
                    "short_name": _short_quota_group_name(g_name),
                    "description": g_desc,
                    "buckets": buckets,
                }
            )

    summary_text = str(data.get("summary") or "").strip()
    if not groups and resp_text:
        low_resp = resp_text.lower()
        if any(tok in low_resp for tok in ("api key", "not available", "not signed in", "not logged in")):
            return {"status": "unavailable", "reason": "not_supported_auth", "message": _safe_error_text(resp_text), "groups": []}
        summary_text = _safe_error_text(resp_text)

    if not groups and not summary_text:
        return {"status": "unavailable", "reason": "empty_quota", "groups": []}

    return {
        "status": "ok",
        "description": str(data.get("description") or "").strip(),
        "summary_text": summary_text,
        "groups": groups,
    }


def _read_raw_quota_cache() -> dict[str, Any] | None:
    global _QUOTA_MEM_CACHE
    path = _quota_cache_file_path()
    if path is None:
        return None
    st = _stat_pair(path)
    if st == (0, 0):
        _QUOTA_MEM_CACHE = ((str(path), 0, 0), None)
        return None
    cache_key = (str(path), st[0], st[1])
    prev_key, prev_val = _QUOTA_MEM_CACHE
    if prev_key == cache_key:
        return dict(prev_val) if isinstance(prev_val, dict) else None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError):
        return None
    if not isinstance(raw, dict) or raw.get("version") != QUOTA_CACHE_VERSION:
        return None
    _QUOTA_MEM_CACHE = (cache_key, raw)
    return dict(raw)


def _write_quota_cache(payload: dict[str, Any]) -> None:
    global _QUOTA_MEM_CACHE
    path = _quota_cache_file_path()
    if path is None:
        return
    try:
        _ensure_private_dir(path.parent)
        fd, tmp_name = tempfile.mkstemp(prefix=".quota-", suffix=".tmp", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
            _ensure_private_file(Path(tmp_name))
            os.replace(tmp_name, path)
            _ensure_private_file(path)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
        st = _stat_pair(path)
        _QUOTA_MEM_CACHE = ((str(path), st[0], st[1]), dict(payload))
    except OSError:
        pass


def _quota_group_key(name: str) -> str:
    low = (name or "").strip().lower()
    if "gemini" in low:
        return "gemini"
    if "claude" in low and "gpt" in low:
        return "claude_gpt"
    if "claude" in low:
        return "claude"
    if "gpt" in low:
        return "gpt"
    slug = re.sub(r"[^a-z0-9]+", "_", low).strip("_")
    return slug[:24] or "quota"


def _quota_window_key(window: str, bucket_id: str) -> str:
    w = (window or "").strip().lower()
    bid = (bucket_id or "").strip().lower()
    if w in ("5h", "5-hour", "five_hour") or "5h" in bid:
        return "5h"
    if w in ("weekly", "7d", "week") or "weekly" in bid:
        return "weekly"
    slug = re.sub(r"[^a-z0-9]+", "_", w or bid).strip("_")
    return slug[:16] or "default"


def _extract_quota_buckets(quota_result: dict[str, Any]) -> dict[str, dict[str, Any]]:
    buckets: dict[str, dict[str, Any]] = {}
    for g in quota_result.get("groups") or []:
        if not isinstance(g, dict):
            continue
        g_name = str(g.get("short_name") or _short_quota_group_name(str(g.get("name") or ""))).strip()
        g_key = _quota_group_key(str(g.get("name") or g_name))
        for b in g.get("buckets") or []:
            if not isinstance(b, dict):
                continue
            frac = b.get("remaining_fraction")
            try:
                frac_f = max(0.0, min(1.0, float(frac)))
            except (TypeError, ValueError):
                continue
            w_key = _quota_window_key(str(b.get("window") or ""), str(b.get("id") or ""))
            b_key = f"{g_key}:{w_key}"
            buckets[b_key] = {
                "g": g_name or g_key,
                "w": w_key,
                "r": round(frac_f, 4),
                "rt": str(b.get("reset_time") or "").strip(),
            }
    return buckets


def _parse_quota_history_lines(
    lines: list[str],
    fallback_device_id: str = "",
    *,
    pin_device_id: bool = False,
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    pinned_did = _sanitize_sync_ident(fallback_device_id, 48, "device").lower() if (pin_device_id and fallback_device_id) else ""
    for raw_line in lines:
        s = raw_line.strip()
        if not s:
            continue
        try:
            item = json.loads(s)
        except json.JSONDecodeError:
            continue
        if not isinstance(item, dict):
            continue
        try:
            ts = _safe_float(item.get("ts"), 0.0)
        except (TypeError, ValueError, OverflowError):
            continue
        if ts <= 0 or ts >= 4_102_444_800.0:
            continue
        raw_buckets = item.get("buckets")
        if not isinstance(raw_buckets, dict) or not raw_buckets:
            continue
        clean_buckets: dict[str, dict[str, Any]] = {}
        for bk, bv in raw_buckets.items():
            if not isinstance(bk, str) or not isinstance(bv, dict):
                continue
            r_raw = _safe_float(bv.get("r"), -1.0)
            if r_raw < 0.0:
                continue
            r_val = max(0.0, min(1.0, r_raw))
            clean_buckets[bk] = {
                "g": str(bv.get("g") or bk.split(":")[0]),
                "w": str(bv.get("w") or (bk.split(":")[1] if ":" in bk else "default")),
                "r": round(r_val, 4),
                "rt": str(bv.get("rt") or "").strip(),
            }
        if not clean_buckets:
            continue
        dev_id = pinned_did or str(item.get("device_id") or fallback_device_id or "").strip().lower()
        dev_name = str(item.get("device_name") or dev_id or "device").strip()[:48]
        iso = str(item.get("iso") or "").strip()
        if not iso:
            try:
                iso = datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds")
            except (OverflowError, OSError, ValueError):
                continue
        out.append(
            {
                "v": QUOTA_HISTORY_VERSION,
                "ts": round(ts, 3),
                "iso": iso,
                "device_id": dev_id,
                "device_name": dev_name,
                "buckets": clean_buckets,
            }
        )
    out.sort(key=lambda e: e["ts"])
    return out


def _read_local_quota_history() -> list[dict[str, Any]]:
    global _QUOTA_HISTORY_MEM_CACHE
    path = _quota_history_file_path()
    if path is None:
        return []
    st = _stat_pair(path)
    if st == (0, 0):
        _QUOTA_HISTORY_MEM_CACHE = ((str(path), 0, 0), [])
        return []
    cache_key = (str(path), st[0], st[1])
    prev_key, prev_val = _QUOTA_HISTORY_MEM_CACHE
    if prev_key == cache_key:
        return list(prev_val)
    try:
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return []
    dev_id, _ = get_device_identity()
    parsed = _parse_quota_history_lines(lines, fallback_device_id=dev_id)
    _QUOTA_HISTORY_MEM_CACHE = (cache_key, parsed)
    return list(parsed)


def _reset_time_shifted(rt_a: str, rt_b: str) -> bool:
    if (rt_a or "") == (rt_b or ""):
        return False
    if not rt_a or not rt_b:
        return True
    da = parse_time(rt_a)
    db = parse_time(rt_b)
    if da is None or db is None:
        return rt_a != rt_b
    return abs((db - da).total_seconds()) > 300


def _quota_buckets_differ(buckets_a: dict[str, Any], buckets_b: dict[str, Any]) -> bool:
    if set(buckets_a.keys()) != set(buckets_b.keys()):
        return True
    for bk, bv in buckets_b.items():
        prev_b = buckets_a.get(bk)
        if prev_b is None:
            return True
        r_prev = float(prev_b["r"])
        r_cur = float(bv["r"])
        if abs(r_cur - r_prev) >= QUOTA_DELTA_MIN:
            return True
        # At 100% idle full quota, ignore sliding reset_time drift (30m heartbeats still record periodic anchors)
        if r_prev >= 0.9995 and r_cur >= 0.9995:
            continue
        if _reset_time_shifted(str(prev_b.get("rt") or ""), str(bv.get("rt") or "")):
            return True
    return False


def record_quota_snapshot(
    quota_result: dict[str, Any],
    device_id: str | None = None,
    device_name: str | None = None,
) -> bool:
    """Append a compact quota snapshot to quota-history.jsonl on change, settle-confirm, reset, init, or heartbeat."""
    global _QUOTA_HISTORY_MEM_CACHE
    if not isinstance(quota_result, dict) or quota_result.get("status") != "ok":
        return False
    buckets = _extract_quota_buckets(quota_result)
    if not buckets:
        return False
    path = _quota_history_file_path()
    if path is None:
        return False
    ts = float(quota_result.get("fetched_at") or time.time())
    iso = str(quota_result.get("fetched_at_iso") or "").strip()
    if not iso:
        iso = datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds")
    eff_id, eff_name = get_device_identity()
    if device_id:
        eff_id = device_id.strip().lower()
    if device_name:
        eff_name = device_name.strip()[:48]

    entry = {
        "v": QUOTA_HISTORY_VERSION,
        "ts": round(ts, 3),
        "iso": iso,
        "device_id": eff_id,
        "device_name": eff_name,
        "buckets": buckets,
    }
    with _QUOTA_HISTORY_LOCK:
        existing = _read_local_quota_history()
        should_append = False
        if not existing:
            should_append = True
        else:
            last = existing[-1]
            if ts < float(last["ts"]) - 1.0:
                return False
            last_buckets = last.get("buckets") or {}
            if (ts - float(last["ts"])) >= QUOTA_HEARTBEAT_SEC:
                should_append = True
            elif _quota_buckets_differ(last_buckets, buckets):
                should_append = True
            else:
                # Walk back to the first snapshot of the current flat plateau so we record
                # flat confirmation anchors at BOTH the 3m quick-confirm mark and the user's
                # configured reconcile_settle_sec (+ one poll window for post-drop trailing calls),
                # then stay quiet until QUOTA_HEARTBEAT_SEC to avoid log bloat.
                plateau_start_idx = len(existing) - 1
                while plateau_start_idx > 0 and not _quota_buckets_differ(
                    existing[plateau_start_idx - 1].get("buckets") or {}, last_buckets
                ):
                    plateau_start_idx -= 1
                plateau_start_ts = float(existing[plateau_start_idx]["ts"])
                last_offset = float(last["ts"]) - plateau_start_ts
                curr_offset = ts - plateau_start_ts
                cfg_q = load_ui_settings()
                cfg_settle = int(cfg_q.get("reconcile_settle_sec") or RECONCILE_SETTLE_DEFAULT_SEC)
                if cfg_settle < QUOTA_SETTLE_CONFIRM_SEC:
                    cfg_settle = QUOTA_SETTLE_CONFIRM_SEC
                cfg_poll = int(cfg_q.get("quota_refresh_sec") or QUOTA_TTL_SEC)
                if cfg_poll not in QUOTA_REFRESH_ALLOWED:
                    cfg_poll = QUOTA_TTL_SEC
                if plateau_start_idx > 0:
                    milestones = {
                        QUOTA_SETTLE_CONFIRM_SEC,
                        cfg_settle,
                        cfg_settle + max(QUOTA_SETTLE_CONFIRM_SEC, cfg_poll),
                    }
                else:
                    # On the initial baseline plateau (before any drop), record a single settle-window
                    # confirmation anchor once `cfg_settle` elapses so Episode 1 gets a confirmed left edge.
                    milestones = {cfg_settle}
                if any(last_offset < m <= curr_offset for m in milestones):
                    should_append = True
        if not should_append:
            return False
        try:
            line = json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n"
            _append_private_line(path, line)
            existing.append(entry)
            # Bounded 90-day / 8,000-snapshot retention with 10-day hysteresis so quota-history.jsonl
            # and quota_<dev>.jsonl.gz never grow unboundedly across months/years.
            quota_retention_sec = 90 * 86400
            if (
                len(existing) > 9000
                or (existing and ts - _safe_float(existing[0].get("ts"), ts) > quota_retention_sec + 10 * 86400)
            ):
                q_cutoff = ts - quota_retention_sec
                kept_q = [e for e in existing if _safe_float(e.get("ts"), 0.0) >= q_cutoff]
                if len(kept_q) > 8000:
                    kept_q = kept_q[-7000:]
                if len(kept_q) < len(existing) and kept_q:
                    fd, tmp_q = tempfile.mkstemp(prefix=".quota-history-", suffix=".tmp", dir=str(path.parent))
                    try:
                        with os.fdopen(fd, "w", encoding="utf-8") as tmp_qh:
                            for qe in kept_q:
                                tmp_qh.write(json.dumps(qe, ensure_ascii=False, separators=(",", ":")) + "\n")
                        _ensure_private_file(Path(tmp_q))
                        os.replace(tmp_q, path)
                        _ensure_private_file(path)
                        existing = kept_q
                    except Exception:
                        try:
                            os.unlink(tmp_q)
                        except OSError:
                            pass
            st = _stat_pair(path)
            _QUOTA_HISTORY_MEM_CACHE = ((str(path), st[0], st[1]), existing)
            return True
        except OSError:
            return False


def _decorate_quota_snapshot(raw: dict[str, Any], now_ts: float | None = None) -> dict[str, Any]:
    ts_now = time.time() if now_ts is None else now_ts
    attempt_ts = float(raw.get("last_attempt_at") or raw.get("fetched_at") or 0)
    if raw.get("status") == "ok" and not raw.get("stale"):
        cfg_ttl = int(load_ui_settings().get("quota_refresh_sec") or QUOTA_TTL_SEC)
        ttl = cfg_ttl if cfg_ttl in QUOTA_REFRESH_ALLOWED else QUOTA_TTL_SEC
    else:
        ttl = int(raw.get("ttl_sec") or QUOTA_TTL_SEC)
    age_sec = max(0, round(ts_now - float(raw.get("fetched_at") or attempt_ts))) if (raw.get("fetched_at") or attempt_ts) else 0
    needs_refresh = ((ts_now - attempt_ts) >= ttl if attempt_ts > 0 else True) or _quota_reset_passed(raw, ts_now)
    out = dict(raw)
    if out.get("message"):
        out["message"] = _safe_error_text(out.get("message"))
    if out.get("local_message"):
        out["local_message"] = _safe_error_text(out.get("local_message"))
    out["ttl_sec"] = ttl
    out["age_sec"] = age_sec
    out["needs_refresh"] = needs_refresh
    out["stale"] = bool(raw.get("stale") or needs_refresh)
    return out


def read_cached_quota() -> dict[str, Any] | None:
    """Fast non-blocking read of the disk-cached agy server quota snapshot."""
    raw = _read_raw_quota_cache()
    if raw is None:
        return None
    return _decorate_quota_snapshot(raw)


def _build_peer_quota_fallback(
    peer_quota: list[dict[str, Any]],
    local_cached_quota: dict[str, Any] | None,
    device_names: dict[str, str] | None = None,
    now_ts: float | None = None,
    max_age_sec: int = 86400,
) -> dict[str, Any] | None:
    """Fall back to the latest synced peer quota snapshot (<=24h) when local agy CLI quota is unavailable."""
    if (
        isinstance(local_cached_quota, dict)
        and local_cached_quota.get("status") == "ok"
        and (local_cached_quota.get("groups") or local_cached_quota.get("summary_text"))
    ):
        return local_cached_quota
    if not peer_quota:
        return local_cached_quota
    ts_now = time.time() if now_ts is None else now_ts
    latest = max(peer_quota, key=lambda s: float(s.get("ts") or 0))
    snap_ts = float(latest.get("ts") or 0)
    if snap_ts <= 0 or (ts_now - snap_ts) > max_age_sec:
        return local_cached_quota
    raw_buckets = latest.get("buckets")
    if not isinstance(raw_buckets, dict) or not raw_buckets:
        return local_cached_quota

    grouped: dict[str, dict[str, Any]] = {}
    for bk, bv in raw_buckets.items():
        if not isinstance(bk, str) or not isinstance(bv, dict):
            continue
        g_key, _, w_key = bk.partition(":")
        g_name = str(bv.get("g") or g_key).strip() or g_key
        w_name = str(bv.get("w") or w_key or "default").strip() or "default"
        try:
            frac_f = max(0.0, min(1.0, float(bv.get("r"))))
        except (TypeError, ValueError):
            continue
        entry = grouped.setdefault(
            g_key,
            {
                "name": g_name,
                "short_name": _short_quota_group_name(g_name),
                "description": "",
                "buckets": [],
            },
        )
        entry["buckets"].append(
            {
                "id": bk,
                "name": w_name,
                "window": w_name,
                "remaining_fraction": round(frac_f, 4),
                "reset_time": str(bv.get("rt") or "").strip(),
                "description": "",
            }
        )
    if not grouped:
        return local_cached_quota

    groups: list[dict[str, Any]] = []
    for gk in sorted(grouped.keys(), key=lambda k: _reconcile_series_sort_key(f"{k}:5h")):
        g_obj = grouped[gk]
        g_obj["buckets"].sort(key=lambda b: _quota_bucket_order(b["window"], b["id"]))
        if g_obj["buckets"]:
            groups.append(g_obj)
    if not groups:
        return local_cached_quota

    peer_dev_id = str(latest.get("device_id") or "").strip().lower()
    peer_dev_name = str((device_names or {}).get(peer_dev_id) or latest.get("device_name") or peer_dev_id or "peer").strip()[:48]
    snap_iso = str(latest.get("iso") or "").strip() or datetime.fromtimestamp(snap_ts).astimezone().isoformat(timespec="seconds")
    has_local = isinstance(local_cached_quota, dict)
    local_status = str(local_cached_quota.get("status") or "") if has_local else "missing"
    local_reason = str(local_cached_quota.get("reason") or "") if has_local else ""
    local_message = _safe_error_text(local_cached_quota.get("message") or "") if has_local else ""
    local_needs_refresh = bool(local_cached_quota.get("needs_refresh")) if has_local else True
    return {
        "version": QUOTA_CACHE_VERSION,
        "status": "ok",
        "source": "peer_sync",
        "peer_device_id": peer_dev_id,
        "peer_device_name": peer_dev_name,
        "local_status": local_status,
        "local_reason": local_reason,
        "local_message": local_message,
        "fetched_at": round(snap_ts, 3),
        "fetched_at_iso": snap_iso,
        "last_attempt_at": round(float(local_cached_quota.get("last_attempt_at") or snap_ts), 3) if has_local else round(snap_ts, 3),
        "ttl_sec": int(local_cached_quota.get("ttl_sec") or QUOTA_UNAVAIL_TTL_SEC) if has_local else QUOTA_TTL_SEC,
        "age_sec": max(0, round(ts_now - snap_ts)),
        "needs_refresh": local_needs_refresh,
        "stale": True,
        "groups": groups,
        "summary_text": "",
    }


def _records_activity_sig(records: list[dict[str, Any]]) -> str:
    if not records:
        return "0:0"
    max_ts = 0.0
    for r in records:
        ts = r.get("ts")
        if ts is None and r.get("time") is not None:
            ts = r["time"].timestamp()
        if ts is not None and ts > max_ts:
            max_ts = float(ts)
    return f"{len(records)}:{round(max_ts, 3)}"


@contextmanager
def _cross_process_lock(name: str, non_blocking: bool = True):
    """Best-effort POSIX cross-process lock to prevent Antigravity MCP + Magpie duplicate CLI calls."""
    root = _usage_cache_dir()
    if root is None:
        yield True
        return
    try:
        import fcntl  # type: ignore[import-not-found]
    except ImportError:
        yield True
        return
    lock_path = root / f".{name}.lock"
    handle = None
    acquired = False
    try:
        _ensure_private_dir(root)
        lock_flags = os.O_RDWR | os.O_CREAT | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0)
        lock_fd = os.open(str(lock_path), lock_flags, 0o600)
        if hasattr(os, "fchmod"):
            try:
                os.fchmod(lock_fd, 0o600)
            except OSError:
                pass
        handle = os.fdopen(lock_fd, "a+", encoding="utf-8")
        flags = fcntl.LOCK_EX | (fcntl.LOCK_NB if non_blocking else 0)
        try:
            fcntl.flock(handle.fileno(), flags)
            acquired = True
        except BlockingIOError:
            acquired = False
        yield acquired
    except OSError:
        yield True
    finally:
        if handle is not None:
            if acquired:
                try:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
                except OSError:
                    pass
            try:
                handle.close()
            except OSError:
                pass


def _quota_reset_passed(raw: dict[str, Any], now_ts: float) -> bool:
    if raw.get("status") != "ok":
        return False
    # Use max(fetched_at, last_attempt_at) so a failed attempt after reset_time NEVER bypasses backoff!
    last_check_ts = max(float(raw.get("fetched_at") or 0), float(raw.get("last_attempt_at") or 0))
    for g in raw.get("groups") or []:
        if not isinstance(g, dict):
            continue
        for b in g.get("buckets") or []:
            if not isinstance(b, dict):
                continue
            frac = b.get("remaining_fraction")
            reset_str = b.get("reset_time") or ""
            if frac is not None and float(frac) >= 0.999:
                continue
            if not reset_str:
                continue
            rt = parse_time(reset_str)
            if rt is not None:
                rt_ts = rt.timestamp()
                if rt_ts <= now_ts and last_check_ts < rt_ts:
                    return True
    return False


def fetch_server_quota(force: bool = False, activity_sig: str | None = None) -> dict[str, Any]:
    """Safely query server quota via official `agy usage --json` with multi-device periodic refresh & cross-process lock."""
    global _QUOTA_MEM_CACHE
    now_ts = time.time()
    cached = _read_raw_quota_cache()
    eff_sig = (activity_sig or "").strip()
    cfg = load_ui_settings()
    quota_ttl = int(cfg.get("quota_refresh_sec") or QUOTA_TTL_SEC)
    if quota_ttl not in QUOTA_REFRESH_ALLOWED:
        quota_ttl = QUOTA_TTL_SEC

    # Respect configured cooldown TTL (so we never over-poll), while STILL refreshing after TTL
    # even if THIS device had no local calls — so consumption on other devices is captured!
    if not force and cached is not None:
        decorated = _decorate_quota_snapshot(cached, now_ts)
        if not decorated["needs_refresh"]:
            return decorated

    prev_fetched_before = float(cached.get("fetched_at") or 0) if isinstance(cached, dict) else 0.0
    lock_wait_start = time.time()
    with _cross_process_lock("quota", non_blocking=not force) as locked:
        if not locked:
            # Another local process (e.g. Magpie or MCP) is already querying `agy usage` right now.
            _QUOTA_MEM_CACHE = (None, None)
            latest = _read_raw_quota_cache()
            if latest is not None:
                dec = _decorate_quota_snapshot(latest, time.time())
                dec["needs_refresh"] = False
                return dec
            return {
                "version": QUOTA_CACHE_VERSION,
                "status": "ok",
                "source": "agy_cli",
                "fetched_at": 0,
                "last_attempt_at": round(time.time(), 3),
                "ttl_sec": quota_ttl,
                "groups": [],
                "stale": True,
                "needs_refresh": False,
                "in_progress": True,
            }

        # Re-read disk cache after acquiring lock in case a sibling process just finished!
        _QUOTA_MEM_CACHE = (None, None)
        now_ts = time.time()
        cached = _read_raw_quota_cache()
        if cached is not None:
            if not force:
                decorated = _decorate_quota_snapshot(cached, now_ts)
                if not decorated["needs_refresh"]:
                    return decorated
            elif (
                cached.get("status") == "ok"
                and float(cached.get("fetched_at") or 0) > prev_fetched_before
                and float(cached.get("fetched_at") or 0) >= lock_wait_start - 0.01
            ):
                return _decorate_quota_snapshot(cached, now_ts)

        now_iso = datetime.now().astimezone().isoformat(timespec="seconds")
        agy_bin = _find_agy_binary()
        if not agy_bin:
            result: dict[str, Any] = {
                "version": QUOTA_CACHE_VERSION,
                "status": "unavailable",
                "reason": "cli_missing",
                "source": "agy_cli",
                "fetched_at": round(now_ts, 3),
                "fetched_at_iso": now_iso,
                "last_attempt_at": round(now_ts, 3),
                "ttl_sec": QUOTA_UNAVAIL_TTL_SEC,
                "activity_sig": eff_sig,
                "groups": [],
            }
            _write_quota_cache(result)
            return _decorate_quota_snapshot(result, now_ts)

        t0 = time.perf_counter()
        # `agy usage --json` only works with Google account OAuth (never with GEMINI_API_KEY / GOOGLE_API_KEY),
        # so always strip API-key env vars to query subscription quota cleanly even when keys are exported.
        clean_env = _agy_clean_env()
        try:
            rc, stdout, stderr = _run_subprocess_managed(
                [agy_bin, "usage", "--json"],
                timeout=QUOTA_TIMEOUT_SEC,
                env=clean_env,
            )
            elapsed_ms = round((time.perf_counter() - t0) * 1000)
            parsed = _parse_agy_usage_output(stdout, stderr, rc)
            # If an unrecognized wrapper forwarded in API-key mode, try sibling native CLI once with clean env
            if (
                parsed.get("status") == "unavailable"
                and parsed.get("reason") == "not_supported_auth"
                and "api key" in f"{stdout}\n{stderr}\n{parsed.get('message', '')}".lower()
                and not os.environ.get("ANTIGRAVITY_AGY_BIN")
            ):
                native_bin = _find_native_agy_sibling(agy_bin)
                if native_bin:
                    rc2, stdout2, stderr2 = _run_subprocess_managed(
                        [native_bin, "usage", "--json"],
                        timeout=QUOTA_TIMEOUT_SEC,
                        env=clean_env,
                    )
                    elapsed_ms = round((time.perf_counter() - t0) * 1000)
                    parsed = _parse_agy_usage_output(stdout2, stderr2, rc2)
        except subprocess.TimeoutExpired:
            elapsed_ms = round((time.perf_counter() - t0) * 1000)
            parsed = {"status": "error", "reason": "timeout", "message": "agy usage timed out", "groups": []}
        except OSError as exc:
            elapsed_ms = round((time.perf_counter() - t0) * 1000)
            parsed = {"status": "error", "reason": "exec_error", "message": _safe_error_text(exc), "groups": []}

        done_ts = time.time()
        done_iso = datetime.now().astimezone().isoformat(timespec="seconds")
        if parsed.get("status") == "ok":
            result = {
                "version": QUOTA_CACHE_VERSION,
                "status": "ok",
                "source": "agy_cli",
                "fetched_at": round(done_ts, 3),
                "fetched_at_iso": done_iso,
                "last_attempt_at": round(done_ts, 3),
                "ttl_sec": quota_ttl,
                "elapsed_ms": elapsed_ms,
                "activity_sig": eff_sig,
                "description": parsed.get("description", ""),
                "summary_text": parsed.get("summary_text", ""),
                "groups": parsed.get("groups", []),
                "stale": False,
            }
            _write_quota_cache(result)
            record_quota_snapshot(result)
            return _decorate_quota_snapshot(result, done_ts)

        # On transient failure, keep last good cached quota snapshot intact with a stale flag & retry backoff.
        if parsed.get("status") == "error" and cached and cached.get("status") == "ok" and (cached.get("groups") or cached.get("summary_text")):
            preserved = dict(cached)
            preserved["last_attempt_at"] = round(done_ts, 3)
            preserved["ttl_sec"] = QUOTA_FAIL_TTL_SEC
            preserved["last_error"] = parsed.get("reason", "error")
            preserved["stale"] = True
            _write_quota_cache(preserved)
            return _decorate_quota_snapshot(preserved, done_ts)

        ttl_sec = QUOTA_UNAVAIL_TTL_SEC if parsed.get("status") == "unavailable" else QUOTA_FAIL_TTL_SEC
        result = {
            "version": QUOTA_CACHE_VERSION,
            "status": parsed.get("status", "error"),
            "reason": parsed.get("reason", "error"),
            "message": parsed.get("message", ""),
            "source": "agy_cli",
            "fetched_at": round(done_ts, 3),
            "fetched_at_iso": done_iso,
            "last_attempt_at": round(done_ts, 3),
            "ttl_sec": ttl_sec,
            "elapsed_ms": elapsed_ms,
            "activity_sig": eff_sig,
            "groups": [],
        }
        _write_quota_cache(result)
        return _decorate_quota_snapshot(result, done_ts)


def _is_antigravity_gdrive_shim(path_str: str) -> bool:
    try:
        parts = {p.lower() for p in Path(path_str).parts}
    except (OSError, ValueError):
        return False
    return "plugin_cli_shims" in parts


def _find_gdrive_binary() -> tuple[str | None, str]:
    global _GDRIVE_BIN_CACHE
    env_bin = os.environ.get("ANTIGRAVITY_GDRIVE_BIN")
    home_str = str(Path.home())
    path_str = os.environ.get("PATH") or ""
    cache_key = (env_bin, home_str, path_str)
    prev_key, prev_ts, prev_res = _GDRIVE_BIN_CACHE
    now_m = time.monotonic()
    # Keep negative "missing" lookups short (2s) so newly installed gdrive is picked up promptly,
    # while positive / explicit-disabled hits cache for 30s to eliminate per-poll PATH walks.
    cache_ttl = 2.0 if (prev_res[0] is None and prev_res[1] == "missing") else 30.0
    if prev_key == cache_key and (now_m - prev_ts) < cache_ttl:
        if prev_res[0] is None or (os.path.isfile(prev_res[0]) and os.access(prev_res[0], os.X_OK)):
            return prev_res

    def _ret(res: tuple[str | None, str]) -> tuple[str | None, str]:
        global _GDRIVE_BIN_CACHE
        _GDRIVE_BIN_CACHE = (cache_key, now_m, res)
        return res

    if env_bin is not None:
        cleaned = env_bin.strip()
        if not cleaned or cleaned.lower() in ("0", "none", "off", "false"):
            return _ret((None, "disabled"))
        candidate = Path(cleaned)
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return _ret((str(candidate), "env"))
        found_env = shutil.which(cleaned)
        return _ret((found_env, "env") if found_env else (None, "missing"))
    # Always prefer the standalone gdrive binary (personal GCP OAuth token.json)
    # and skip Antigravity's host-managed shared-project shim (plugin_cli_shims).
    home = Path(home_str)
    exe_name = "gdrive.exe" if os.name == "nt" else "gdrive"
    for candidate in (
        home / ".gemini" / "config" / "plugins" / "gdrive" / "skills" / "gdrive" / "scripts" / exe_name,
        home / ".gemini" / "antigravity" / "plugins" / "gdrive" / "skills" / "gdrive" / "scripts" / exe_name,
    ):
        try:
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return _ret((str(candidate), "plugin_bin"))
        except OSError:
            continue
    for raw_dir in path_str.split(os.pathsep):
        if not raw_dir:
            continue
        candidate = Path(raw_dir) / exe_name
        if _is_antigravity_gdrive_shim(str(candidate)):
            continue
        try:
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return _ret((str(candidate), "path"))
        except OSError:
            continue
    return _ret((None, "missing"))


def _parse_gdrive_json_output(stdout: str) -> Any:
    text = (stdout or "").strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    # Scan `{` and `[` positions in ascending order via raw_decode so warning prefixes
    # like `Warning: ...\n{"id":"1","parents":["root"]}` or `[WARN]\n[{"id":"1"}]`
    # always parse the outermost JSON value rather than a nested array/object.
    dec = json.JSONDecoder()
    pos = 0
    n = len(text)
    while pos < n:
        next_obj = text.find("{", pos)
        next_arr = text.find("[", pos)
        if next_obj == -1 and next_arr == -1:
            break
        if next_obj == -1:
            start = next_arr
        elif next_arr == -1:
            start = next_obj
        else:
            start = min(next_obj, next_arr)
        try:
            val, _end = dec.raw_decode(text, start)
            if isinstance(val, (dict, list)):
                return val
        except json.JSONDecodeError:
            pass
        pos = start + 1
    return None


def _parse_gdrive_file_list(stdout: str) -> tuple[bool, list[dict[str, Any]]]:
    text = (stdout or "").strip()
    if text == "null":
        return True, []
    parsed = _parse_gdrive_json_output(text)
    if isinstance(parsed, list):
        return True, parsed
    if isinstance(parsed, dict) and isinstance(parsed.get("files"), list):
        return True, parsed["files"]
    return False, []


def _classify_gdrive_error(stdout: str, stderr: str, returncode: int) -> tuple[str, str]:
    err_s = (stderr or "").strip()
    out_s = (stdout or "").strip()
    raw_msg = err_s or out_s or f"gdrive exited with code {returncode}"
    low = f"{err_s}\n{out_s}".lower() if (err_s and out_s) else raw_msg.lower()
    if (
        any(
            tok in low
            for tok in (
                "rate_limit_exceeded",
                "ratelimitexceeded",
                "userratelimitexceeded",
                "dailylimitexceeded",
                "user rate limit",
                "quota exceeded",
                "too many requests",
            )
        )
        or re.search(r"(?:http|status|code|error)\s*[:=]?\s*429\b|\b429\s+too\s+many", low) is not None
    ):
        return "rate_limited", raw_msg[:260]
    if (
        any(
            tok in low
            for tok in (
                "not logged in",
                "no credentials",
                "unauthenticated",
                "unauthorized",
                "auth login",
                "invalid_grant",
                "token expired",
                "needs authentication",
                "gcli_access_token",
                "sign in",
                "login required",
            )
        )
        or re.search(r"(?:http|status|code|error)\s*[:=]?\s*401\b|\b401\s+unauth", low) is not None
    ):
        return "auth_required", raw_msg[:260]
    if any(tok in low for tok in ("ask_custom_permission", "gdrive.write", "permission denied", "approval required")):
        return "permission_required", raw_msg[:260]
    if (
        re.search(r"(?:http|status|code|error)\s*[:=]?\s*404\b|\b404\s+not\s+found", low) is not None
        or any(tok in low for tok in ("file not found", "notfound", "folder not found", "has been trashed"))
    ):
        return "not_found", raw_msg[:260]
    if (
        returncode == 124
        or re.search(r"(?:^|[:\s])eof\b", low) is not None
        or re.search(r"(?:http|status|code|error)\s*[:=]?\s*50[0234]\b|\b50[0234]\s+(?:internal|bad|service|gateway)", low) is not None
        or any(
            tok in low
            for tok in (
                "unexpected eof",
                "connection reset",
                "connection refused",
                "broken pipe",
                "tls handshake timeout",
                "i/o timeout",
                "timed out",
                "context deadline exceeded",
                "client.timeout exceeded",
                "dial tcp",
                "network is unreachable",
                "no route to host",
                "temporary failure in name resolution",
                "http2: client connection lost",
                "http2: server sent goaway",
                "stream error",
                "server closed idle connection",
                "no such host",
                "backenderror",
                "internalerror",
                "internal error",
                "service unavailable",
                "bad gateway",
                "gateway timeout",
            )
        )
    ):
        return "network_transient", raw_msg[:260]
    return "error", raw_msg[:260]


def _run_gdrive(
    gdrive_bin: str,
    args: list[str],
    timeout: int = DRIVE_SYNC_TIMEOUT_SEC,
    allow_retry: bool = False,
    call_counter: list[int] | None = None,
) -> tuple[int, str, str]:
    no_retry = os.environ.get("ANTIGRAVITY_GDRIVE_NO_RETRY") == "1"
    rate_delays = () if (not allow_retry or no_retry) else DRIVE_SYNC_RETRY_DELAYS
    net_delays = () if no_retry else DRIVE_SYNC_NETWORK_RETRY_DELAYS
    max_attempts = 1 + max(len(rate_delays), len(net_delays))
    t_start = time.monotonic()
    retry_budget_sec = max(15.0, float(timeout))
    last_res = (127, "", "")
    for idx in range(max_attempts):
        elapsed = time.monotonic() - t_start
        if idx > 0 and elapsed >= retry_budget_sec - 1.0:
            return last_res
        attempt_timeout = timeout if idx == 0 else max(1.0, min(float(timeout), retry_budget_sec - elapsed))
        if call_counter is not None:
            call_counter[0] += 1
        try:
            last_res = _run_subprocess_managed([gdrive_bin, *args], timeout=attempt_timeout)
        except subprocess.TimeoutExpired:
            # A full subprocess timeout already spent the entire timeout budget; return immediately
            # so `_fail()` persists `backoff_until` well before outer MCP/Magpie timeouts kill us.
            return 124, "", "gdrive command timed out"
        except OSError as exc:
            return 127, "", str(exc)
        if last_res[0] == 0:
            return last_res
        elapsed_after = time.monotonic() - t_start
        if last_res[0] == 124 or elapsed_after >= retry_budget_sec:
            return last_res
        err_kind, _ = _classify_gdrive_error(last_res[1], last_res[2], last_res[0])
        if err_kind == "network_transient" and idx < len(net_delays):
            delay = net_delays[idx]
            if elapsed_after + delay >= retry_budget_sec - 1.0:
                return last_res
            time.sleep(delay)
            continue
        if err_kind == "rate_limited" and idx < len(rate_delays):
            delay = rate_delays[idx]
            if elapsed_after + delay >= retry_budget_sec - 1.0:
                return last_res
            time.sleep(delay)
            continue
        return last_res
    return last_res


def _read_raw_drive_sync_state() -> dict[str, Any] | None:
    global _DRIVE_SYNC_STATE_CACHE
    path = _drive_sync_state_path()
    if path is None:
        return None
    st = _stat_pair(path)
    if st == (0, 0):
        _DRIVE_SYNC_STATE_CACHE = ((str(path), 0, 0), None)
        return None
    cache_key = (str(path), st[0], st[1])
    prev_key, prev_val = _DRIVE_SYNC_STATE_CACHE
    if prev_key == cache_key:
        return dict(prev_val) if isinstance(prev_val, dict) else None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError):
        return None
    if not isinstance(raw, dict) or raw.get("version") != DRIVE_SYNC_STATE_VERSION:
        return None
    _DRIVE_SYNC_STATE_CACHE = (cache_key, raw)
    return dict(raw)


def _write_drive_sync_state(payload: dict[str, Any]) -> None:
    global _DRIVE_SYNC_STATE_CACHE
    path = _drive_sync_state_path()
    if path is None:
        return
    try:
        _ensure_private_dir(path.parent)
        fd, tmp_name = tempfile.mkstemp(prefix=".drive-sync-", suffix=".tmp", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
            _ensure_private_file(Path(tmp_name))
            os.replace(tmp_name, path)
            _ensure_private_file(path)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
        st = _stat_pair(path)
        _DRIVE_SYNC_STATE_CACHE = ((str(path), st[0], st[1]), dict(payload))
    except OSError:
        pass


def _safe_float(value: Any, default: float = 0.0) -> float:
    if value is None or isinstance(value, bool):
        return default
    try:
        num = float(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return num if math.isfinite(num) else default


def _safe_int(value: Any, default: int = 0) -> int:
    if value is None or isinstance(value, bool):
        return default
    if isinstance(value, int):
        return value
    try:
        num = float(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return int(num) if math.isfinite(num) else default


def _classify_sync_shard_name(fname: str) -> tuple[str, str, str]:
    m = PEER_USAGE_FILE_RE.match(fname)
    if m:
        return "usage", m.group(1).lower(), m.group(2)
    m = PEER_QUOTA_FILE_RE.match(fname)
    if m:
        return "quota", m.group(1).lower(), ""
    m = PEER_DEVICE_FILE_RE.match(fname)
    if m:
        return "manifest", m.group(1).lower(), ""
    return "other", "", ""


def _read_drive_traffic_events() -> list[dict[str, Any]]:
    global _DRIVE_TRAFFIC_MEM_CACHE
    path = _drive_traffic_log_path()
    if path is None:
        return []
    st = _stat_pair(path)
    if st == (0, 0):
        _DRIVE_TRAFFIC_MEM_CACHE = ((str(path), 0, 0), [])
        return []
    cache_key = (str(path), st[0], st[1])
    prev_key, prev_val = _DRIVE_TRAFFIC_MEM_CACHE
    if prev_key == cache_key:
        return list(prev_val)
    events: list[dict[str, Any]] = []
    try:
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            for raw_line in handle:
                s = raw_line.strip()
                if not s:
                    continue
                try:
                    item = json.loads(s)
                except json.JSONDecodeError:
                    continue
                if isinstance(item, dict) and _safe_float(item.get("ts"), 0.0) > 0:
                    events.append(item)
    except OSError:
        return []
    _DRIVE_TRAFFIC_MEM_CACHE = (cache_key, events)
    return list(events)


def _append_drive_traffic_event(event: dict[str, Any]) -> None:
    global _DRIVE_TRAFFIC_MEM_CACHE
    path = _drive_traffic_log_path()
    if path is None:
        return
    try:
        line = json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n"
        _append_private_line(path, line)
        # Age-based retention (35 days) with 5-day hysteresis via O(1) first-line peek so
        # we rewrite only once every ~5 days instead of re-parsing & rewriting 2-4 MB on every sync.
        try:
            fsize = path.stat().st_size
            if fsize > DRIVE_TRAFFIC_TRIM_MIN_BYTES:
                now_trim = time.time()
                need_trim = fsize > 6_000_000
                if not need_trim:
                    first_ts = 0.0
                    with path.open("r", encoding="utf-8", errors="replace") as peek_h:
                        for raw_first in peek_h:
                            s_first = raw_first.strip()
                            if not s_first:
                                continue
                            try:
                                first_obj = json.loads(s_first)
                                if isinstance(first_obj, dict):
                                    first_ts = _safe_float(first_obj.get("ts"), 0.0)
                            except json.JSONDecodeError:
                                need_trim = True
                            break
                    if first_ts > 0 and first_ts < now_trim - (DRIVE_TRAFFIC_RETENTION_DAYS + 5) * 86400:
                        need_trim = True
                if need_trim:
                    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
                    cutoff_ts = now_trim - DRIVE_TRAFFIC_RETENTION_DAYS * 86400
                    kept: list[str] = []
                    for ln in lines:
                        s = ln.strip()
                        if not s:
                            continue
                        try:
                            obj = json.loads(s)
                        except json.JSONDecodeError:
                            continue
                        if isinstance(obj, dict) and _safe_float(obj.get("ts"), 0.0) >= cutoff_ts:
                            kept.append(s)
                    if len(kept) > DRIVE_TRAFFIC_MAX_LINES:
                        kept = kept[-DRIVE_TRAFFIC_TRIM_KEEP:]
                    if len(kept) < len(lines):
                        trimmed = ("\n".join(kept) + "\n") if kept else ""
                        fd, tmp_name = tempfile.mkstemp(prefix=".drive-traffic-", suffix=".tmp", dir=str(path.parent))
                        try:
                            with os.fdopen(fd, "w", encoding="utf-8") as tmp_h:
                                tmp_h.write(trimmed)
                            _ensure_private_file(Path(tmp_name))
                            os.replace(tmp_name, path)
                            _ensure_private_file(path)
                        except Exception:
                            try:
                                os.unlink(tmp_name)
                            except OSError:
                                pass
                            raise
        except OSError:
            pass
    except OSError:
        pass
    finally:
        _DRIVE_TRAFFIC_MEM_CACHE = (None, [])
        global _DRIVE_TRAFFIC_AGG_CACHE
        _DRIVE_TRAFFIC_AGG_CACHE = (None, None)


def _scan_peer_disk_storage(local_device_id: str = "") -> tuple[int, int, list[dict[str, Any]]]:
    global _PEER_DISK_STORAGE_CACHE
    peers_dir = _sync_peers_dir()
    if peers_dir is None or not peers_dir.is_dir():
        return 0, 0, []
    local_id = (local_device_id or "").strip().lower()
    sig = _sync_peers_signature()
    cache_key = (str(peers_dir), sig, local_id)
    prev_key, prev_val = _PEER_DISK_STORAGE_CACHE
    if prev_key == cache_key:
        return prev_val[0], prev_val[1], [dict(d) for d in prev_val[2]]
    total_bytes = 0
    total_files = 0
    by_dev: dict[str, dict[str, Any]] = {}
    manifest_names: dict[str, str] = {}
    try:
        with os.scandir(peers_dir) as entries:
            for entry in entries:
                if not entry.is_file() or entry.name.startswith("."):
                    continue
                kind, dev_id, _period = _classify_sync_shard_name(entry.name)
                if not dev_id or (local_id and dev_id == local_id):
                    continue
                try:
                    sz = entry.stat().st_size
                except OSError:
                    continue
                total_bytes += sz
                total_files += 1
                slot = by_dev.setdefault(
                    dev_id,
                    {"device_id": dev_id, "device_name": dev_id, "files": 0, "bytes": 0, "usage_bytes": 0, "quota_bytes": 0},
                )
                slot["files"] += 1
                slot["bytes"] += sz
                if kind == "usage":
                    slot["usage_bytes"] += sz
                elif kind == "quota":
                    slot["quota_bytes"] += sz
                elif kind == "manifest":
                    try:
                        raw_m = json.loads(Path(entry.path).read_text(encoding="utf-8"))
                        if isinstance(raw_m, dict) and raw_m.get("device_name"):
                            manifest_names[dev_id] = str(raw_m["device_name"]).strip()[:48]
                    except (OSError, json.JSONDecodeError, ValueError):
                        pass
    except OSError:
        return 0, 0, []
    devices_out: list[dict[str, Any]] = []
    for dev_id, slot in sorted(by_dev.items(), key=lambda kv: (-kv[1]["bytes"], kv[0])):
        if dev_id in manifest_names:
            slot["device_name"] = manifest_names[dev_id]
        devices_out.append(slot)
    _PEER_DISK_STORAGE_CACHE = (cache_key, (total_bytes, total_files, [dict(d) for d in devices_out]))
    return total_bytes, total_files, devices_out


def _seed_totals_from_last_stats(state: dict[str, Any]) -> dict[str, Any]:
    last_stats = state.get("last_stats") if isinstance(state.get("last_stats"), dict) else {}
    last_sync_at = _safe_float(state.get("last_sync_at"), 0.0)
    if last_sync_at <= 0 or not last_stats:
        return {}
    # `last_stats` is written exclusively on a successful sync, so the seeded baseline is always an ok run.
    return {
        "sync_runs": 1,
        "ok_runs": 1,
        "failed_runs": 0,
        "upload_files": max(0, _safe_int(last_stats.get("uploaded"))),
        "skipped_upload_files": max(0, _safe_int(last_stats.get("skipped_upload"))),
        "download_files": max(0, _safe_int(last_stats.get("downloaded"))),
        "skipped_download_files": max(0, _safe_int(last_stats.get("skipped_download"))),
        "bytes_uploaded": max(0, _safe_int(last_stats.get("bytes_uploaded"))),
        "bytes_uploaded_raw": max(0, _safe_int(last_stats.get("bytes_uploaded_raw"))),
        "bytes_skipped_upload": max(0, _safe_int(last_stats.get("bytes_skipped_upload"))),
        "bytes_downloaded": max(0, _safe_int(last_stats.get("bytes_downloaded"))),
        "api_calls": max(0, _safe_int(last_stats.get("api_calls"))),
        "first_ts": round(last_sync_at, 3),
    }


def _reconstruct_totals_from_events(events: list[dict[str, Any]]) -> dict[str, Any]:
    if not events:
        return {}
    totals = {
        "sync_runs": 0,
        "ok_runs": 0,
        "failed_runs": 0,
        "upload_files": 0,
        "skipped_upload_files": 0,
        "download_files": 0,
        "skipped_download_files": 0,
        "bytes_uploaded": 0,
        "bytes_uploaded_raw": 0,
        "bytes_skipped_upload": 0,
        "bytes_downloaded": 0,
        "api_calls": 0,
        "first_ts": 0.0,
    }
    first_ts = 0.0
    for ev in events:
        ev_ts = _safe_float(ev.get("ts"), 0.0)
        if ev_ts > 0 and (first_ts <= 0 or ev_ts < first_ts):
            first_ts = ev_ts
        is_ok = str(ev.get("status") or "") == "ok"
        totals["sync_runs"] += 1
        totals["ok_runs"] += 1 if is_ok else 0
        totals["failed_runs"] += 0 if is_ok else 1
        totals["upload_files"] += max(0, _safe_int(ev.get("up_n")))
        totals["skipped_upload_files"] += max(0, _safe_int(ev.get("up_skip_n")))
        totals["download_files"] += max(0, _safe_int(ev.get("dn_n")))
        totals["skipped_download_files"] += max(0, _safe_int(ev.get("dn_skip_n")))
        totals["bytes_uploaded"] += max(0, _safe_int(ev.get("up_b")))
        totals["bytes_uploaded_raw"] += max(0, _safe_int(ev.get("up_raw_b")))
        totals["bytes_skipped_upload"] += max(0, _safe_int(ev.get("up_skip_b")))
        totals["bytes_downloaded"] += max(0, _safe_int(ev.get("dn_b")))
        totals["api_calls"] += max(0, _safe_int(ev.get("api_calls")))
    totals["first_ts"] = round(first_ts, 3) if first_ts > 0 else 0.0
    return totals


def _read_drive_traffic_brief(raw_state: dict[str, Any] | None = None) -> dict[str, Any]:
    """Lightweight traffic summary for non-Traffic 10s polling (zero-I/O on normal steady state)."""
    state = raw_state if isinstance(raw_state, dict) else (_read_raw_drive_sync_state() or {})
    raw_totals = state.get("traffic_totals") if isinstance(state.get("traffic_totals"), dict) else {}
    seeded = False
    if not raw_totals:
        # Stay consistent with read_drive_traffic_summary() when state file was cleared while log persists
        events = _read_drive_traffic_events()
        if events:
            raw_totals = _reconstruct_totals_from_events(events)
        else:
            raw_totals = _seed_totals_from_last_stats(state)
            seeded = bool(raw_totals)
    return {
        "omitted": True,
        "seeded_from_last_sync": seeded,
        "totals": {
            "sync_runs": max(0, _safe_int(raw_totals.get("sync_runs"))),
            "ok_runs": max(0, _safe_int(raw_totals.get("ok_runs"))),
            "failed_runs": max(0, _safe_int(raw_totals.get("failed_runs"))),
            "bytes_uploaded": max(0, _safe_int(raw_totals.get("bytes_uploaded"))),
            "bytes_downloaded": max(0, _safe_int(raw_totals.get("bytes_downloaded"))),
        },
    }


def _ensure_local_tz_slot_cache() -> dict[int, tuple[Any, str]]:
    """Return 15-minute UTC slot -> (local tzinfo, YYYY-MM-DD) cache, auto-cleared on local TZ change."""
    global _LOCAL_TZ_SLOT_CACHE_SIG
    tz_sig = _current_tz_sig()
    if tz_sig != _LOCAL_TZ_SLOT_CACHE_SIG:
        _LOCAL_TZ_SLOT_CACHE.clear()
        _LOCAL_TZ_SLOT_CACHE_SIG = tz_sig
    return _LOCAL_TZ_SLOT_CACHE


def _resolve_local_tz_slot(slot: int, slot_cache: dict[int, tuple[Any, str]]) -> tuple[Any, str]:
    base_dt = datetime.fromtimestamp(slot * 900, tz=timezone.utc).astimezone()
    ent = (base_dt.tzinfo, sys.intern(base_dt.date().isoformat()))
    if len(slot_cache) >= 32768:
        slot_cache.clear()
    slot_cache[slot] = ent
    return ent


def read_drive_traffic_summary(
    raw_state: dict[str, Any] | None = None,
    now_ts: float | None = None,
    local_device_id: str = "",
) -> dict[str, Any]:
    """Build compact upload/download traffic analytics from local sync state & drive-traffic.jsonl."""
    global _DRIVE_TRAFFIC_AGG_CACHE
    ts_now = time.time() if now_ts is None else now_ts
    state = raw_state if isinstance(raw_state, dict) else (_read_raw_drive_sync_state() or {})
    events = _read_drive_traffic_events()
    traffic_cache_key = _DRIVE_TRAFFIC_MEM_CACHE[0]
    raw_totals = state.get("traffic_totals") if isinstance(state.get("traffic_totals"), dict) else {}
    last_stats = state.get("last_stats") if isinstance(state.get("last_stats"), dict) else {}
    last_sync_at = _safe_float(state.get("last_sync_at"), 0.0)
    shard_traffic = state.get("shard_traffic") if isinstance(state.get("shard_traffic"), dict) else {}
    stored_shards = state.get("local_shards") if isinstance(state.get("local_shards"), list) else []

    seeded = False
    if not raw_totals and events:
        # State file was cleared/reset while drive-traffic.jsonl still holds recorded runs
        raw_totals = _reconstruct_totals_from_events(events)
    elif not raw_totals and not events and last_sync_at > 0 and last_stats:
        seeded = True
        dt_last = datetime.fromtimestamp(last_sync_at).astimezone()
        seeded_ev = {
            "v": DRIVE_TRAFFIC_LOG_VERSION,
            "ts": round(last_sync_at, 3),
            "iso": str(state.get("last_sync_iso") or dt_last.isoformat(timespec="seconds")),
            "day": dt_last.date().isoformat(),
            "status": "ok",
            "trigger": "auto",
            "dur_ms": 0,
            "api_calls": max(0, _safe_int(last_stats.get("api_calls"))),
            "up_n": max(0, _safe_int(last_stats.get("uploaded"))),
            "up_skip_n": max(0, _safe_int(last_stats.get("skipped_upload"))),
            "up_b": max(0, _safe_int(last_stats.get("bytes_uploaded"))),
            "up_raw_b": max(0, _safe_int(last_stats.get("bytes_uploaded_raw"))),
            "up_skip_b": max(0, _safe_int(last_stats.get("bytes_skipped_upload"))),
            "dn_n": max(0, _safe_int(last_stats.get("downloaded"))),
            "dn_skip_n": max(0, _safe_int(last_stats.get("skipped_download"))),
            "dn_b": max(0, _safe_int(last_stats.get("bytes_downloaded"))),
            "local_b": max(0, _safe_int(last_stats.get("bytes_total_local"))),
            "files": [],
        }
        events = [seeded_ev]
        raw_totals = _seed_totals_from_last_stats(state)

    # Windowed & daily aggregation over drive-traffic.jsonl events (derived in current local timezone)
    now_local = datetime.fromtimestamp(ts_now).astimezone()
    today_day = now_local.date()
    today_str = today_day.isoformat()
    d7_start = (today_day - timedelta(days=6)).isoformat()
    d30_start = (today_day - timedelta(days=29)).isoformat()

    agg_key = (traffic_cache_key, today_str, _current_tz_sig()) if (not seeded and traffic_cache_key is not None) else None
    cached_agg_key, cached_agg_val = _DRIVE_TRAFFIC_AGG_CACHE
    if agg_key is not None and cached_agg_key == agg_key and cached_agg_val is not None:
        win_today = dict(cached_agg_val["win_today"])
        win_d7 = dict(cached_agg_val["win_d7"])
        win_d30 = dict(cached_agg_val["win_d30"])
        daily_list = [dict(d) for d in cached_agg_val["daily_list"]]
        oldest_ev_ts = cached_agg_val["oldest_ev_ts"]
        recent_out = [dict(r) for r in cached_agg_val["recent_out"]]
    else:
        def _empty_win() -> dict[str, int]:
            return {"up_b": 0, "up_raw_b": 0, "up_skip_b": 0, "dn_b": 0, "runs": 0, "ok_runs": 0, "up_n": 0, "up_skip_n": 0, "dn_n": 0, "api_calls": 0}

        win_today = _empty_win()
        win_d7 = _empty_win()
        win_d30 = _empty_win()
        daily_map: dict[str, dict[str, Any]] = {}
        oldest_ev_ts = 0.0
        slot_cache = _ensure_local_tz_slot_cache()
        slot_get = slot_cache.get

        for ev in events:
            ev_ts = _safe_float(ev.get("ts"), 0.0)
            if ev_ts > 0:
                if oldest_ev_ts <= 0 or ev_ts < oldest_ev_ts:
                    oldest_ev_ts = ev_ts
                if 0.0 <= ev_ts < 4_102_444_800.0:
                    slot = int(ev_ts) // 900
                    ent = slot_get(slot)
                    if ent is None:
                        ent = _resolve_local_tz_slot(slot, slot_cache)
                    day_s = ent[1]
                else:
                    try:
                        day_s = datetime.fromtimestamp(ev_ts).astimezone().date().isoformat()
                    except (OverflowError, OSError, ValueError):
                        day_s = str(ev.get("day") or "")
            else:
                day_s = str(ev.get("day") or "")
            if not day_s or day_s > today_str:
                continue
            up_b = max(0, _safe_int(ev.get("up_b")))
            up_raw_b = max(0, _safe_int(ev.get("up_raw_b")))
            up_skip_b = max(0, _safe_int(ev.get("up_skip_b")))
            dn_b = max(0, _safe_int(ev.get("dn_b")))
            up_n = max(0, _safe_int(ev.get("up_n")))
            up_skip_n = max(0, _safe_int(ev.get("up_skip_n")))
            dn_n = max(0, _safe_int(ev.get("dn_n")))
            api_c = max(0, _safe_int(ev.get("api_calls")))
            is_ok = 1 if str(ev.get("status") or "") == "ok" else 0

            if day_s == today_str:
                win_today["up_b"] += up_b
                win_today["up_raw_b"] += up_raw_b
                win_today["up_skip_b"] += up_skip_b
                win_today["dn_b"] += dn_b
                win_today["runs"] += 1
                win_today["ok_runs"] += is_ok
                win_today["up_n"] += up_n
                win_today["up_skip_n"] += up_skip_n
                win_today["dn_n"] += dn_n
                win_today["api_calls"] += api_c
            if d7_start <= day_s <= today_str:
                win_d7["up_b"] += up_b
                win_d7["up_raw_b"] += up_raw_b
                win_d7["up_skip_b"] += up_skip_b
                win_d7["dn_b"] += dn_b
                win_d7["runs"] += 1
                win_d7["ok_runs"] += is_ok
                win_d7["up_n"] += up_n
                win_d7["up_skip_n"] += up_skip_n
                win_d7["dn_n"] += dn_n
                win_d7["api_calls"] += api_c
            if d30_start <= day_s <= today_str:
                win_d30["up_b"] += up_b
                win_d30["up_raw_b"] += up_raw_b
                win_d30["up_skip_b"] += up_skip_b
                win_d30["dn_b"] += dn_b
                win_d30["runs"] += 1
                win_d30["ok_runs"] += is_ok
                win_d30["up_n"] += up_n
                win_d30["up_skip_n"] += up_skip_n
                win_d30["dn_n"] += dn_n
                win_d30["api_calls"] += api_c
                slot_d = daily_map.get(day_s)
                if slot_d is None:
                    slot_d = {"day": day_s, **_empty_win()}
                    daily_map[day_s] = slot_d
                slot_d["up_b"] += up_b
                slot_d["up_raw_b"] += up_raw_b
                slot_d["up_skip_b"] += up_skip_b
                slot_d["dn_b"] += dn_b
                slot_d["runs"] += 1
                slot_d["ok_runs"] += is_ok
                slot_d["up_n"] += up_n
                slot_d["up_skip_n"] += up_skip_n
                slot_d["dn_n"] += dn_n
                slot_d["api_calls"] += api_c

        # Dense 30-day calendar series (oldest -> newest) so frontend charts render continuous days cleanly
        daily_list = []
        for offset in range(29, -1, -1):
            d_str = (today_day - timedelta(days=offset)).isoformat()
            daily_list.append(daily_map.get(d_str) or {"day": d_str, **_empty_win()})

        recent_out = []
        for ev in reversed(events[-30:]):
            ev_files = ev.get("files") if isinstance(ev.get("files"), list) else []
            up_n_val = max(0, _safe_int(ev.get("up_n")))
            omitted_files = max(0, _safe_int(ev.get("files_omitted"), max(0, up_n_val - len(ev_files)))) if ev_files else 0
            recent_out.append(
                {
                    "ts": round(_safe_float(ev.get("ts"), 0.0), 3),
                    "iso": str(ev.get("iso") or ""),
                    "day": str(ev.get("day") or ""),
                    "status": str(ev.get("status") or ""),
                    "reason": str(ev.get("reason") or ""),
                    "trigger": str(ev.get("trigger") or "auto"),
                    "dur_ms": max(0, _safe_int(ev.get("dur_ms"))),
                    "api_calls": max(0, _safe_int(ev.get("api_calls"))),
                    "up_n": up_n_val,
                    "up_skip_n": max(0, _safe_int(ev.get("up_skip_n"))),
                    "up_b": max(0, _safe_int(ev.get("up_b"))),
                    "up_raw_b": max(0, _safe_int(ev.get("up_raw_b"))),
                    "up_skip_b": max(0, _safe_int(ev.get("up_skip_b"))),
                    "dn_n": max(0, _safe_int(ev.get("dn_n"))),
                    "dn_b": max(0, _safe_int(ev.get("dn_b"))),
                    "files": ev_files,
                    "files_omitted": omitted_files,
                }
            )
        if agg_key is not None:
            _DRIVE_TRAFFIC_AGG_CACHE = (
                agg_key,
                {
                    "win_today": dict(win_today),
                    "win_d7": dict(win_d7),
                    "win_d30": dict(win_d30),
                    "daily_list": [dict(d) for d in daily_list],
                    "oldest_ev_ts": oldest_ev_ts,
                    "recent_out": [dict(r) for r in recent_out],
                },
            )

    # Local shard breakdown (current snapshot merged with cumulative per-shard upload stats)
    local_shards: list[dict[str, Any]] = []
    by_kind: dict[str, dict[str, int]] = {
        "usage": {"files": 0, "gz_bytes": 0, "raw_bytes": 0, "items": 0, "upload_count": 0, "total_uploaded_bytes": 0},
        "quota": {"files": 0, "gz_bytes": 0, "raw_bytes": 0, "items": 0, "upload_count": 0, "total_uploaded_bytes": 0},
        "manifest": {"files": 0, "gz_bytes": 0, "raw_bytes": 0, "items": 0, "upload_count": 0, "total_uploaded_bytes": 0},
    }

    for sh in stored_shards:
        if not isinstance(sh, dict):
            continue
        fname = str(sh.get("name") or "").strip()
        if not fname:
            continue
        kind = str(sh.get("kind") or _classify_sync_shard_name(fname)[0])
        month = str(sh.get("month") or _classify_sync_shard_name(fname)[2])
        items_n = max(0, _safe_int(sh.get("items")))
        raw_b = max(0, _safe_int(sh.get("raw_bytes")))
        gz_b = max(0, _safe_int(sh.get("gz_bytes")))
        st_rec = shard_traffic.get(fname) if isinstance(shard_traffic.get(fname), dict) else {}
        up_cnt = max(0, _safe_int(st_rec.get("upload_count")))
        tot_up_b = max(0, _safe_int(st_rec.get("total_bytes")))
        last_up = _safe_float(st_rec.get("last_uploaded_at"), 0.0)
        saved_pct = round((1.0 - gz_b / raw_b) * 100.0, 1) if raw_b > 0 and gz_b <= raw_b else 0.0
        bpi = round(gz_b / items_n, 1) if items_n > 0 and gz_b > 0 else None
        local_shards.append(
            {
                "name": fname,
                "kind": kind,
                "month": month,
                "items": items_n,
                "raw_bytes": raw_b,
                "gz_bytes": gz_b,
                "saved_pct": saved_pct,
                "bytes_per_item": bpi,
                "upload_count": up_cnt,
                "total_uploaded_bytes": tot_up_b,
                "last_uploaded_at": round(last_up, 3) if last_up > 0 else 0.0,
            }
        )
        if kind in by_kind:
            bk = by_kind[kind]
            bk["files"] += 1
            bk["gz_bytes"] += gz_b
            bk["raw_bytes"] += raw_b
            bk["items"] += items_n
            bk["upload_count"] += up_cnt
            bk["total_uploaded_bytes"] += tot_up_b

    # Legacy fallback if local_shards was not yet persisted (before next sync after upgrade)
    if not local_shards:
        uploaded_hashes = state.get("uploaded_hashes") if isinstance(state.get("uploaded_hashes"), dict) else {}
        for fname in sorted(uploaded_hashes.keys()):
            kind, _dev, month = _classify_sync_shard_name(str(fname))
            local_shards.append(
                {
                    "name": str(fname),
                    "kind": kind,
                    "month": month,
                    "items": 0,
                    "raw_bytes": 0,
                    "gz_bytes": 0,
                    "saved_pct": 0.0,
                    "bytes_per_item": None,
                    "upload_count": 0,
                    "total_uploaded_bytes": 0,
                    "last_uploaded_at": round(last_sync_at, 3) if last_sync_at > 0 else 0.0,
                }
            )
            if kind in by_kind:
                by_kind[kind]["files"] += 1

    # Sort local shards: usage (newest date/month first) -> quota -> manifest
    kind_order = {"quota": 1, "manifest": 2, "other": 3}
    usage_sh = sorted([s for s in local_shards if s["kind"] == "usage"], key=lambda s: s["month"], reverse=True)
    other_sh = sorted([s for s in local_shards if s["kind"] != "usage"], key=lambda s: (kind_order.get(s["kind"], 9), s["name"]))
    local_shards = usage_sh + other_sh

    eff_local_id = local_device_id or get_device_identity()[0]
    peer_cache_bytes, peer_files_count, peer_devices = _scan_peer_disk_storage(eff_local_id)
    local_cloud_bytes = sum(s["gz_bytes"] for s in local_shards) or max(0, _safe_int(last_stats.get("bytes_total_local")))
    local_raw_bytes = sum(s["raw_bytes"] for s in local_shards)

    tot_up_b = max(0, _safe_int(raw_totals.get("bytes_uploaded")))
    tot_up_raw_b = max(0, _safe_int(raw_totals.get("bytes_uploaded_raw")))
    tot_up_skip_b = max(0, _safe_int(raw_totals.get("bytes_skipped_upload")))
    tot_dn_b = max(0, _safe_int(raw_totals.get("bytes_downloaded")))
    tot_up_files = max(0, _safe_int(raw_totals.get("upload_files")))
    tot_skip_files = max(0, _safe_int(raw_totals.get("skipped_upload_files")))
    tot_dn_files = max(0, _safe_int(raw_totals.get("download_files")))
    tot_dn_skip_files = max(0, _safe_int(raw_totals.get("skipped_download_files")))
    tot_runs = max(0, _safe_int(raw_totals.get("sync_runs")))
    tot_ok = max(0, _safe_int(raw_totals.get("ok_runs")))
    tot_fail = max(0, _safe_int(raw_totals.get("failed_runs")))
    tot_api = max(0, _safe_int(raw_totals.get("api_calls")))
    first_ts = _safe_float(raw_totals.get("first_ts"), 0.0)

    # Prefer cumulative compressed upload ratio when actual compressed shards have been uploaded;
    # fall back to local shard ratio if only uncompressed manifest heartbeats were tracked so far.
    if tot_up_raw_b > tot_up_b and tot_up_raw_b > 0:
        comp_saved_pct: float | None = round((1.0 - tot_up_b / tot_up_raw_b) * 100.0, 1)
    elif local_raw_bytes > local_cloud_bytes and local_raw_bytes > 0:
        comp_saved_pct = round((1.0 - local_cloud_bytes / local_raw_bytes) * 100.0, 1)
    elif tot_up_raw_b > 0 and tot_up_b <= tot_up_raw_b:
        comp_saved_pct = round((1.0 - tot_up_b / tot_up_raw_b) * 100.0, 1)
    else:
        comp_saved_pct = None

    dedup_den = tot_up_files + tot_skip_files
    dedup_skip_pct: float | None = round((tot_skip_files / dedup_den) * 100.0, 1) if dedup_den > 0 else None

    usage_items = by_kind["usage"]["items"]
    usage_gz = by_kind["usage"]["gz_bytes"]
    bytes_per_request: float | None = round(usage_gz / usage_items, 1) if usage_items > 0 and usage_gz > 0 else None

    # Active tracking span in days (clamped to retained log span and [1, 30]) for daily avg & monthly projection
    if oldest_ev_ts > 0 and first_ts > 0:
        earliest_30d_ts = max(first_ts, oldest_ev_ts) if (oldest_ev_ts - first_ts) > 86400 else first_ts
    else:
        earliest_30d_ts = oldest_ev_ts or first_ts
    if earliest_30d_ts > 0 and win_d30["up_b"] > 0:
        raw_span_days = max(0.0, (ts_now - earliest_30d_ts) / 86400.0)
        span_days_cal = max(1.0, min(30.0, raw_span_days))
        avg_daily_up_b = round(win_d30["up_b"] / span_days_cal)
        est_monthly_up_b = round(avg_daily_up_b * 30)
    else:
        span_days_cal = 0.0
        avg_daily_up_b = 0
        est_monthly_up_b = 0

    return {
        "omitted": False,
        "seeded_from_last_sync": seeded,
        "totals": {
            "sync_runs": tot_runs,
            "ok_runs": tot_ok,
            "failed_runs": tot_fail,
            "upload_files": tot_up_files,
            "skipped_upload_files": tot_skip_files,
            "download_files": tot_dn_files,
            "skipped_download_files": tot_dn_skip_files,
            "bytes_uploaded": tot_up_b,
            "bytes_uploaded_raw": tot_up_raw_b,
            "bytes_skipped_upload": tot_up_skip_b,
            "bytes_downloaded": tot_dn_b,
            "api_calls": tot_api,
            "first_ts": round(first_ts, 3) if first_ts > 0 else 0.0,
            "compression_saved_pct": comp_saved_pct,
            "dedup_skip_pct": dedup_skip_pct,
            "bytes_per_request": bytes_per_request,
        },
        "windows": {
            "today": win_today,
            "d7": win_d7,
            "d30": win_d30,
            "tracked_days": span_days_cal,
            "avg_daily_up_b": avg_daily_up_b,
            "est_monthly_up_b": est_monthly_up_b,
        },
        "storage": {
            "local_cloud_bytes": local_cloud_bytes,
            "local_raw_bytes": local_raw_bytes,
            "peer_cache_bytes": peer_cache_bytes,
            "peer_files_count": peer_files_count,
            "peer_devices": peer_devices,
        },
        "by_kind": by_kind,
        "local_shards": local_shards,
        "daily": daily_list,
        "recent": recent_out,
    }


def read_drive_sync_status(
    now_ts: float | None = None,
    include_traffic: bool = True,
    local_device_id: str = "",
) -> dict[str, Any]:
    """Fast non-blocking summary of Google Drive multi-device sync state."""
    ts_now = time.time() if now_ts is None else now_ts
    cfg = load_ui_settings()
    enabled = bool(cfg.get("drive_sync_enabled", True))
    folder_name = str(cfg.get("drive_sync_folder") or DRIVE_SYNC_FOLDER_DEFAULT)
    interval_sec = int(cfg.get("drive_sync_interval_sec", 600))
    gdrive_bin, bin_mode = _find_gdrive_binary()
    raw = _read_raw_drive_sync_state() or {}
    raw_folder = str(raw.get("folder_name") or "")
    folder_changed = bool(raw_folder and raw_folder != folder_name)
    last_sync_at = 0.0 if folder_changed else _safe_float(raw.get("last_sync_at"), 0.0)
    last_attempt_at = _safe_float(raw.get("last_attempt_at"), 0.0)
    backoff_until = _safe_float(raw.get("backoff_until"), 0.0)
    raw_status = str(raw.get("status") or ("idle" if gdrive_bin else "cli_missing"))
    status = "idle" if (folder_changed and raw_status == "ok") else raw_status
    if not enabled:
        status = "disabled"
    elif not gdrive_bin:
        status = "cli_missing"
    age_sec = max(0, round(ts_now - last_sync_at)) if last_sync_at > 0 else None
    backoff_remaining = max(0, round(backoff_until - ts_now)) if backoff_until > ts_now else 0
    needs_sync = False
    if enabled and gdrive_bin and interval_sec > 0 and backoff_remaining <= 0:
        if (
            folder_changed
            or last_attempt_at <= 0
            or raw_status != "ok"
            or (ts_now - last_attempt_at) >= interval_sec
        ):
            needs_sync = True
    traffic_obj = (
        read_drive_traffic_summary(raw, ts_now, local_device_id=local_device_id)
        if include_traffic
        else _read_drive_traffic_brief(raw)
    )
    legacy_peers = raw.get("legacy_peers") if isinstance(raw.get("legacy_peers"), list) else []
    return {
        "enabled": enabled,
        "cli_available": bool(gdrive_bin),
        "cli_mode": bin_mode,
        "status": status,
        "reason": str(raw.get("reason") or ""),
        "message": _safe_error_text(raw.get("message")),
        "folder_name": folder_name,
        "folder_id": "" if folder_changed else str(raw.get("folder_id") or ""),
        "interval_sec": interval_sec,
        "last_sync_at": last_sync_at,
        "last_sync_iso": "" if folder_changed else str(raw.get("last_sync_iso") or ""),
        "last_attempt_at": last_attempt_at,
        "backoff_until": round(backoff_until, 3) if backoff_until > 0 else 0.0,
        "age_sec": age_sec,
        "backoff_remaining_sec": backoff_remaining,
        "needs_sync": needs_sync,
        "legacy_peers": [] if folder_changed else [str(p) for p in legacy_peers if p],
        "stats": {} if folder_changed else (raw.get("last_stats") if isinstance(raw.get("last_stats"), dict) else {}),
        "traffic": traffic_obj,
    }


def _sanitize_sync_ident(value: Any, max_len: int = 64, default: str = "") -> str:
    """Strictly allow only short ASCII metering identifiers (never free-form conversation text)."""
    text = SAFE_SYNC_IDENT_RE.sub("", str(value or "").strip())
    cleaned = re.sub(r"\s+", " ", text).strip()[:max_len]
    return cleaned or default


def _anonymize_sync_conv(conv_id: Any) -> str:
    raw = str(conv_id or "").strip()
    if not raw:
        return ""
    return hashlib.blake2b(raw.encode("utf-8", errors="ignore"), digest_size=6).hexdigest()


def _call_dedup_fingerprint(r: dict[str, Any]) -> tuple[int, str, int, int, int, int]:
    ts_val = r.get("ts")
    if ts_val is None and r.get("time") is not None:
        ts_val = r["time"].timestamp()
    return (
        round(float(ts_val or 0)),
        str(r.get("model") or "unknown"),
        int(r.get("input") or 0),
        int(r.get("output") or 0),
        int(r.get("cache_read") or 0),
        int(r.get("cache_write") or 0),
    )


def _reconstruct_speed_fields(out: int, ttft: int, dur: int, th: int, an: int, spk: str) -> tuple[float, int, bool]:
    if not spk or dur < 100 or out <= 0:
        return 0.0, 0, False
    is_e2e = spk.endswith("_e2e")
    if is_e2e:
        sp = round(out / (dur / 1000.0), 2)
        return (sp, out, True) if sp <= MAX_DECODE_SPEED_TPS else (0.0, 0, False)
    dec = dur - ttft
    ttft_ratio = (ttft / dur) if (dur > 0 and ttft > 0) else 0.0
    decode_num = an if spk == "decode_answer" else out
    is_buffered_thinking = bool(
        ttft > 0
        and th > an
        and dec < BUFFERED_THINKING_DECODE_MS
        and ttft_ratio >= BUFFERED_THINKING_TTFT_RATIO
    )
    is_short_tail = (
        ttft <= 0
        or dec < SHORT_DECODE_MS
        or ttft_ratio > MAX_TTFT_RATIO
        or is_buffered_thinking
        or decode_num < MIN_STEADY_DECODE_TOKENS
        or (spk == "decode_answer" and an <= 0)
    )
    if not is_short_tail:
        sp = round(decode_num / (dec / 1000.0), 2)
        if sp <= MAX_DECODE_SPEED_TPS:
            return sp, decode_num, False
    e2e_sp = round(out / (dur / 1000.0), 2)
    return (e2e_sp, out, True) if e2e_sp <= MAX_DECODE_SPEED_TPS else (0.0, 0, False)


def _record_to_sync_row(r: dict[str, Any], device_id: str, device_name: str) -> dict[str, Any]:
    """Serialize strictly metering metadata (ZERO prompt/response text) for legacy v1 compatibility."""
    ts_val = r.get("ts")
    if ts_val is None and r.get("time") is not None:
        ts_val = r["time"].timestamp()
    return {
        "ts": round(float(ts_val or 0)),
        "dev": _sanitize_sync_ident(device_id, 48, "device").lower(),
        "devn": _sanitize_sync_ident(device_name, 48, "device"),
        "ag": _sanitize_sync_ident(r.get("agent"), 32, "Antigravity"),
        "k": "cli" if str(r.get("kind") or "") == "cli" else "app",
        "c": _anonymize_sync_conv(r.get("conversation")),
        "st": r.get("step") if isinstance(r.get("step"), int) else None,
        "m": _sanitize_sync_ident(r.get("model"), 64, "unknown"),
        "rm": _sanitize_sync_ident(r.get("raw_model"), 64, ""),
        "in": max(0, int(r.get("input") or 0)),
        "out": max(0, int(r.get("output") or 0)),
        "th": max(0, int(r.get("thinking_tokens") or 0)),
        "an": max(0, int(r.get("answer_tokens") or 0)),
        "cr": max(0, int(r.get("cache_read") or 0)),
        "cw": max(0, int(r.get("cache_write") or 0)),
        "ttft": max(0, int(r.get("ttft_ms") or 0)),
        "dur": max(0, int(r.get("duration_ms") or 0)),
        "spk": _sanitize_sync_ident(r.get("speed_kind"), 24, ""),
    }


@lru_cache(maxsize=4096)
def _resolve_synced_model(raw_m: str, raw_model: str) -> str:
    m_clean = raw_m.strip()
    rm_clean = raw_model.strip()
    if _is_byom_raw_model(rm_clean) and not _is_byom_raw_model(m_clean):
        return normalize_model(rm_clean)
    if not m_clean or m_clean.lower() == "unknown":
        return normalize_model(rm_clean) if (rm_clean and rm_clean.lower() != "checkpoint") else "unknown"
    return normalize_model(m_clean)


def _sync_row_to_record(
    row: dict[str, Any],
    fallback_device_id: str,
    fallback_device_name: str = "",
    *,
    pin_device_id: bool = False,
) -> dict[str, Any] | None:
    ts = _safe_float(row.get("ts"), 0.0)
    if ts <= 0:
        return None
    try:
        at = datetime.fromtimestamp(ts).astimezone()
    except (OSError, OverflowError, ValueError):
        return None
    raw_model = _sanitize_sync_ident(row.get("rm"), 64, "")
    model = _resolve_synced_model(_sanitize_sync_ident(row.get("m"), 64, ""), raw_model)
    inp = max(0, _safe_int(row.get("in")))
    out = max(0, _safe_int(row.get("out")))
    th = max(0, _safe_int(row.get("th")))
    an = max(0, _safe_int(row.get("an")))
    cr = max(0, _safe_int(row.get("cr")))
    cw = max(0, _safe_int(row.get("cw")))
    ttft = max(0, _safe_int(row.get("ttft")))
    dur = max(0, _safe_int(row.get("dur")))
    spk = _sanitize_sync_ident(row.get("spk"), 24, "")
    is_err_spk = spk == "error_e2e"
    if dur >= 100 and out > 0:
        sp, spo, is_e2e = _reconstruct_speed_fields(out, ttft, dur, th, an, spk)
        if is_e2e and sp > 0 and not spk.endswith("_e2e"):
            spk = "short_e2e"
        elif sp <= 0:
            spk = "error_e2e" if is_err_spk else ""
    else:
        sp, spo, is_e2e = 0.0, 0, False
        spk = "error_e2e" if is_err_spk else ""
    if pin_device_id and fallback_device_id:
        dev_id = _sanitize_sync_ident(fallback_device_id, 48, "device").lower()
    else:
        dev_id = str(row.get("dev") or fallback_device_id or "").strip().lower()
    dev_name = str(row.get("devn") or fallback_device_name or dev_id or "peer").strip()[:48]
    return {
        "time": at,
        "ts": ts,
        "day": at.date().isoformat(),
        "agent": _sanitize_sync_ident(row.get("ag"), 32, "Antigravity"),
        "kind": "cli" if str(row.get("k") or "") == "cli" else "app",
        "conversation": str(row.get("c") or "")[:64],
        "step": row.get("st") if isinstance(row.get("st"), int) and row.get("st") >= 0 else None,
        "model": model,
        "raw_model": raw_model,
        "effort": str(row.get("ef") or extract_effort(raw_model)),
        "input": inp,
        "output": out,
        "thinking_tokens": th,
        "answer_tokens": an,
        "cache_read": cr,
        "cache_write": cw,
        "cost": record_cost(model, inp, out, cr, cw),
        "ttft_ms": ttft,
        "duration_ms": dur,
        "speed": sp,
        "speed_output": spo,
        "speed_kind": spk,
        "speed_e2e": is_e2e,
        "response": str(row.get("rid") or ""),
        "device_id": dev_id,
        "device_name": dev_name,
    }


def _encode_usage_shard_v2(
    month_recs: list[dict[str, Any]],
    device_id: str,
    device_name: str,
) -> bytes:
    """Encode strictly metering metadata into ultra-compact grouped delta columnar JSON (v2).

    - Zero prompt, reply, thinking, or file-path text; conversation IDs are 12-hex blake2b hashes.
    - Dictionary-interned enums/model IDs, grouped by conversation with delta-encoded timestamps/steps/cache_read.
    - Redundant derived fields (day, effort, answer_tokens, speed, speed_output, speed_e2e, cost) are omitted and
      reconstructed exactly on read, reducing compressed upload traffic by ~75%.
    """
    by_conv: dict[str, list[dict[str, Any]]] = {}
    for rec in month_recs:
        by_conv.setdefault(str(rec.get("conversation") or ""), []).append(rec)

    conv_groups: list[tuple[float, str, list[dict[str, Any]]]] = []
    for cid, crecs in by_conv.items():
        crecs.sort(
            key=lambda r: (
                round(float(r.get("ts") or 0) * 1000),
                r.get("step") if isinstance(r.get("step"), int) else -1,
                int(r.get("input") or 0),
                int(r.get("output") or 0),
            )
        )
        conv_groups.append((float(crecs[0].get("ts") or 0), cid, crecs))
    conv_groups.sort(key=lambda item: (round(item[0] * 1000), item[1]))

    def _interner() -> tuple[list[str], Any]:
        arr: list[str] = []
        idx_map: dict[str, int] = {}

        def _get(val: str) -> int:
            i = idx_map.get(val)
            if i is None:
                i = len(arr)
                arr.append(val)
                idx_map[val] = i
            return i

        return arr, _get

    ags, g_ag = _interner()
    ks, g_k = _interner()
    ms, g_m = _interner()
    rms, g_rm = _interner()
    spks, g_spk = _interner()

    groups_meta: list[list[Any]] = []
    dt_col: list[int] = []
    st_col: list[int] = []
    m_col: list[int] = []
    rm_col: list[int] = []
    in_col: list[int] = []
    out_col: list[int] = []
    th_col: list[int] = []
    cr_col: list[int] = []
    cw_col: list[int] = []
    ttft_col: list[int] = []
    dur_col: list[int] = []
    spk_col: list[int] = []

    for _, cid, crecs in conv_groups:
        first = crecs[0]
        t0 = round(float(first.get("ts") or 0) * 1000)
        groups_meta.append(
            [
                _anonymize_sync_conv(cid),
                g_ag(_sanitize_sync_ident(first.get("agent"), 32, "Antigravity")),
                g_k("cli" if str(first.get("kind") or "") == "cli" else "app"),
                len(crecs),
                t0,
            ]
        )
        prev_t = t0
        prev_st = 0
        prev_cr = 0
        for r in crecs:
            cur_t = round(float(r.get("ts") or 0) * 1000)
            dt_val = max(0, cur_t - prev_t)
            prev_t += dt_val
            dt_col.append(dt_val)

            st_val = r["step"] if isinstance(r.get("step"), int) and r["step"] >= 0 else -1
            st_col.append(st_val - prev_st)
            prev_st = st_val

            m_col.append(g_m(_sanitize_sync_ident(r.get("model"), 64, "unknown")))
            rm_col.append(g_rm(_sanitize_sync_ident(r.get("raw_model"), 64, "")))
            in_col.append(max(0, int(r.get("input") or 0)))
            out_col.append(max(0, int(r.get("output") or 0)))

            th_raw = max(0, int(r.get("thinking_tokens") or 0))
            an_raw = max(0, int(r.get("answer_tokens") or 0))
            # -1 encodes "split unavailable"; >=0 encodes exact thinking_tokens (answer = output - thinking)
            th_col.append(-1 if (th_raw == 0 and an_raw == 0) else th_raw)

            cr_val = max(0, int(r.get("cache_read") or 0))
            cr_col.append(cr_val - prev_cr)
            prev_cr = cr_val

            cw_col.append(max(0, int(r.get("cache_write") or 0)))
            ttft_col.append(max(0, int(r.get("ttft_ms") or 0)))
            dur_col.append(max(0, int(r.get("duration_ms") or 0)))
            spk_col.append(g_spk(_sanitize_sync_ident(r.get("speed_kind"), 24, "")))

    payload = {
        "v": DRIVE_SYNC_SCHEMA_VERSION,
        "u": "ms",
        "dev": _sanitize_sync_ident(device_id, 48, "device").lower(),
        "devn": str(device_name or device_id).strip()[:48],
        "d": {"ag": ags, "k": ks, "m": ms, "rm": rms, "spk": spks},
        "g": groups_meta,
        "c": [dt_col, st_col, m_col, rm_col, in_col, out_col, th_col, cr_col, cw_col, ttft_col, dur_col, spk_col],
    }
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _decode_usage_shard_v2(
    payload: dict[str, Any],
    fallback_device_id: str,
    fallback_device_name: str = "",
    prefer_device_name: str = "",
    *,
    pin_device_id: bool = False,
) -> list[dict[str, Any]]:
    dicts = payload.get("d")
    groups = payload.get("g")
    cols = payload.get("c")
    if not isinstance(dicts, dict) or not isinstance(groups, list) or not isinstance(cols, list) or len(cols) < 12:
        return []
    ags = dicts.get("ag") if isinstance(dicts.get("ag"), list) and dicts.get("ag") else ["Antigravity"]
    ks = dicts.get("k") if isinstance(dicts.get("k"), list) and dicts.get("k") else ["app"]
    ms = dicts.get("m") if isinstance(dicts.get("m"), list) and dicts.get("m") else ["unknown"]
    rms = dicts.get("rm") if isinstance(dicts.get("rm"), list) and dicts.get("rm") else [""]
    spks = dicts.get("spk") if isinstance(dicts.get("spk"), list) and dicts.get("spk") else [""]
    intern = sys.intern
    ts_div = 1000.0 if payload.get("u") == "ms" else 1.0
    if pin_device_id and fallback_device_id:
        raw_dev = _sanitize_sync_ident(fallback_device_id, 48, "device").lower()
    else:
        raw_dev = _sanitize_sync_ident(payload.get("dev") or fallback_device_id, 48, "device").lower()
    dev_id = intern(raw_dev)
    dev_name = intern(str(prefer_device_name or payload.get("devn") or fallback_device_name or dev_id or "peer").strip()[:48])

    dt_col, st_col, m_col, rm_col, in_col, out_col, th_col, cr_col, cw_col, ttft_col, dur_col, spk_col = cols[:12]
    total_n = len(dt_col)
    if any(not isinstance(col, list) or len(col) != total_n for col in cols[:12]):
        return []

    records: list[dict[str, Any]] = []
    append = records.append
    fromtimestamp = datetime.fromtimestamp
    slot_cache = _ensure_local_tz_slot_cache()
    slot_get = slot_cache.get
    last_slot = -1
    last_tz: Any = None
    last_day = ""

    ms_len = len(ms)
    rms_len = len(rms)
    spks_len = len(spks)
    ags_len = len(ags)
    ks_len = len(ks)
    # Sanitize & cap untrusted dictionary identifiers BEFORE interning (skip interning on huge anomalous tables)
    ags_strs = [
        intern(_sanitize_sync_ident(x, 32, "Antigravity")) if ags_len <= 128 else _sanitize_sync_ident(x, 32, "Antigravity")
        for x in ags
    ]
    ms_strs = [
        intern(_sanitize_sync_ident(x, 64, "unknown")) if ms_len <= 512 else _sanitize_sync_ident(x, 64, "unknown")
        for x in ms
    ]
    rms_strs = [
        intern(_sanitize_sync_ident(x, 64, "")) if rms_len <= 512 else _sanitize_sync_ident(x, 64, "")
        for x in rms
    ]
    spks_strs = [
        intern(_sanitize_sync_ident(x, 24, "")) if spks_len <= 128 else _sanitize_sync_ident(x, 24, "")
        for x in spks
    ]
    eff_strs = [
        intern(extract_effort(rm)) if rms_len <= 512 else extract_effort(rm)
        for rm in rms_strs
    ]
    resolved_model_cache: dict[tuple[int, int], tuple[str, tuple[float, float, float, float] | None]] = {}
    prices = PRICES
    safe_int = _safe_int
    reconstruct_speed = _reconstruct_speed_fields

    pos = 0
    for grp in groups:
        if not isinstance(grp, list) or len(grp) < 5:
            continue
        cid = str(grp[0] or "")[:64]
        g1, g2, g3, g4 = grp[1], grp[2], grp[3], grp[4]
        ag_i = g1 if type(g1) is int else safe_int(g1, 0)
        k_i = g2 if type(g2) is int else safe_int(g2, 0)
        count = g3 if type(g3) is int else safe_int(g3, 0)
        t0 = g4 if type(g4) is int else safe_int(g4, 0)
        agent = ags_strs[ag_i] if 0 <= ag_i < ags_len else "Antigravity"
        kind = "cli" if (0 <= k_i < ks_len and ks[k_i] == "cli") else "app"
        cur_t = t0
        cur_st = 0
        cur_cr = 0
        for _ in range(count if count > 0 else 0):
            if pos >= total_n:
                break
            v_dt = dt_col[pos]
            dv = v_dt if type(v_dt) is int else safe_int(v_dt, 0)
            if dv > 0:
                cur_t += dv
            v_st = st_col[pos]
            cur_st += v_st if type(v_st) is int else safe_int(v_st, 0)
            v_cr = cr_col[pos]
            cur_cr += v_cr if type(v_cr) is int else safe_int(v_cr, 0)
            ts = cur_t / ts_div
            if ts <= 0:
                pos += 1
                continue
            if ts < 4_102_444_800.0:
                slot = int(ts) // 900
                if slot == last_slot:
                    at = fromtimestamp(ts, last_tz)
                    day_s = last_day
                else:
                    ent = slot_get(slot)
                    if ent is None:
                        ent = _resolve_local_tz_slot(slot, slot_cache)
                    last_slot = slot
                    last_tz, last_day = ent
                    at = fromtimestamp(ts, last_tz)
                    day_s = last_day
            else:
                try:
                    at = fromtimestamp(ts).astimezone()
                    day_s = at.date().isoformat()
                except (OverflowError, OSError, ValueError):
                    pos += 1
                    continue

            v_mi = m_col[pos]
            mi = v_mi if type(v_mi) is int else safe_int(v_mi, 0)
            v_rmi = rm_col[pos]
            rmi = v_rmi if type(v_rmi) is int else safe_int(v_rmi, 0)
            v_spki = spk_col[pos]
            spki = v_spki if type(v_spki) is int else safe_int(v_spki, 0)

            raw_model = rms_strs[rmi] if 0 <= rmi < rms_len else ""
            effort = eff_strs[rmi] if 0 <= rmi < rms_len else ""
            mk = (mi, rmi)
            mc = resolved_model_cache.get(mk)
            if mc is None:
                m_res = intern(_resolve_synced_model(ms_strs[mi] if 0 <= mi < ms_len else "", raw_model))
                p = prices.get(m_res) or prices.get(normalize_model(m_res))
                pt = (p["input"], p["output"], p["cache_read"], p["cache_write"]) if p else None
                mc = (m_res, pt)
                resolved_model_cache[mk] = mc
            model, pt = mc

            v_in = in_col[pos]
            inp = v_in if type(v_in) is int else safe_int(v_in, 0)
            if inp < 0:
                inp = 0
            v_out = out_col[pos]
            out = v_out if type(v_out) is int else safe_int(v_out, 0)
            if out < 0:
                out = 0
            v_th = th_col[pos]
            th_enc = v_th if type(v_th) is int else safe_int(v_th, -1)
            if th_enc < 0:
                th = 0
                an = 0
            else:
                th = out if th_enc > out else th_enc
                an = out - th if out > th else 0
            cr = cur_cr if cur_cr > 0 else 0
            v_cw = cw_col[pos]
            cw = v_cw if type(v_cw) is int else safe_int(v_cw, 0)
            if cw < 0:
                cw = 0
            v_ttft = ttft_col[pos]
            ttft = v_ttft if type(v_ttft) is int else safe_int(v_ttft, 0)
            if ttft < 0:
                ttft = 0
            v_dur = dur_col[pos]
            dur = v_dur if type(v_dur) is int else safe_int(v_dur, 0)
            if dur < 0:
                dur = 0
            spk = spks_strs[spki] if 0 <= spki < spks_len else ""
            is_err_spk = spk == "error_e2e"
            if spk and out > 0 and dur >= 100:
                sp, spo, is_e2e = reconstruct_speed(out, ttft, dur, th, an, spk)
                if is_e2e and sp > 0 and not spk.endswith("_e2e"):
                    spk = "short_e2e"
                elif sp <= 0:
                    spk = "error_e2e" if is_err_spk else ""
            else:
                sp, spo, is_e2e = 0.0, 0, False
                spk = "error_e2e" if is_err_spk else ""
            cost = (inp * pt[0] + out * pt[1] + cr * pt[2] + cw * pt[3]) * 1e-6 if pt is not None else None
            append(
                {
                    "time": at,
                    "ts": ts,
                    "day": day_s,
                    "agent": agent,
                    "kind": kind,
                    "conversation": cid,
                    "step": cur_st if cur_st >= 0 else None,
                    "model": model,
                    "raw_model": raw_model,
                    "effort": effort,
                    "input": inp,
                    "output": out,
                    "thinking_tokens": th,
                    "answer_tokens": an,
                    "cache_read": cr,
                    "cache_write": cw,
                    "cost": cost,
                    "ttft_ms": ttft,
                    "duration_ms": dur,
                    "speed": sp,
                    "speed_output": spo,
                    "speed_kind": spk,
                    "speed_e2e": is_e2e,
                    "response": "",
                    "device_id": dev_id,
                    "device_name": dev_name,
                }
            )
            pos += 1
    return records


def _gzip_deterministic(raw_bytes: bytes) -> bytes:
    return gzip.compress(raw_bytes, compresslevel=9, mtime=0)


def _build_local_sync_artifacts_detailed(
    records: list[dict[str, Any]],
    quota_history: list[dict[str, Any]],
    device_id: str,
    device_name: str,
    now_ts: float | None = None,
) -> tuple[dict[str, tuple[bytes, str, str]], dict[str, dict[str, Any]]]:
    """Build deterministic, maximally compressed per-device metadata-only sync payloads + size metadata.

    Active current-month usage is sharded by UTC day (`usage_<dev>_YYYY-MM-DD.jsonl.gz`, ~2-6 KB/day)
    so frequent 10m syncs only re-upload today's delta instead of the whole month, while historical
    months automatically compact into frozen monthly archives (`usage_<dev>_YYYY-MM.jsonl.gz`).
    """
    artifacts: dict[str, tuple[bytes, str, str]] = {}
    shard_meta: dict[str, dict[str, Any]] = {}
    ts_ref = time.time() if now_ts is None else now_ts
    cur_utc_month = datetime.fromtimestamp(ts_ref, tz=timezone.utc).strftime("%Y-%m")
    by_bucket: dict[str, list[dict[str, Any]]] = {}
    months_seen: set[str] = set()
    for rec in records:
        ts_val = rec.get("ts")
        if ts_val is None and rec.get("time") is not None:
            ts_val = rec["time"].timestamp()
        if not ts_val or ts_val <= 0:
            continue
        dt_utc = datetime.fromtimestamp(float(ts_val), tz=timezone.utc)
        rec_month = dt_utc.strftime("%Y-%m")
        months_seen.add(rec_month)
        bucket_key = dt_utc.strftime("%Y-%m-%d") if rec_month >= cur_utc_month else rec_month
        by_bucket.setdefault(bucket_key, []).append(rec)

    months = sorted(months_seen)
    shard_keys = sorted(by_bucket.keys())
    for bucket_key in shard_keys:
        raw_bytes = _encode_usage_shard_v2(by_bucket[bucket_key], device_id, device_name)
        gz_bytes = _gzip_deterministic(raw_bytes)
        sha = hashlib.sha256(raw_bytes).hexdigest()
        fname = f"usage_{device_id}_{bucket_key}.jsonl.gz"
        artifacts[fname] = (gz_bytes, sha, "application/gzip")
        shard_meta[fname] = {
            "name": fname,
            "kind": "usage",
            "month": bucket_key,
            "items": len(by_bucket[bucket_key]),
            "raw_bytes": len(raw_bytes),
            "gz_bytes": len(gz_bytes),
        }

    if quota_history:
        q_sorted = sorted(quota_history, key=lambda e: float(e.get("ts") or 0))
        q_lines = [json.dumps(item, ensure_ascii=False, separators=(",", ":"), sort_keys=True) for item in q_sorted]
        q_raw = ("\n".join(q_lines) + "\n").encode("utf-8")
        q_gz = _gzip_deterministic(q_raw)
        q_sha = hashlib.sha256(q_raw).hexdigest()
        q_name = f"quota_{device_id}.jsonl.gz"
        artifacts[q_name] = (q_gz, q_sha, "application/gzip")
        shard_meta[q_name] = {
            "name": q_name,
            "kind": "quota",
            "month": "",
            "items": len(q_sorted),
            "raw_bytes": len(q_raw),
            "gz_bytes": len(q_gz),
        }

    plat = _sanitize_sync_ident(f"{platform.system()}-{platform.machine()}".strip("-"), 48, "unknown")
    # Hash only structural device identity fields (not volatile record/snapshot counts) so
    # `device_<id>.json` is uploaded once per device / rename / new shard bucket, cutting write calls.
    stable_manifest_sig_core = {
        "v": DRIVE_SYNC_SCHEMA_VERSION,
        "device_id": device_id,
        "device_name": device_name,
        "platform": plat,
        "months": months,
        "shards": shard_keys,
    }
    manifest_sig = hashlib.sha256(
        json.dumps(stable_manifest_sig_core, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
    ).hexdigest()
    manifest_body = {
        **stable_manifest_sig_core,
        "records_count": len(records),
        "quota_snapshots": len(quota_history),
        "updated_at": datetime.fromtimestamp(ts_ref).astimezone().isoformat(timespec="seconds"),
        "updated_ts": round(ts_ref, 3),
    }
    manifest_bytes = json.dumps(manifest_body, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
    m_name = f"device_{device_id}.json"
    artifacts[m_name] = (manifest_bytes, manifest_sig, "application/json")
    shard_meta[m_name] = {
        "name": m_name,
        "kind": "manifest",
        "month": "",
        "items": 1,
        "raw_bytes": len(manifest_bytes),
        "gz_bytes": len(manifest_bytes),
    }
    return artifacts, shard_meta


def _build_local_sync_artifacts(
    records: list[dict[str, Any]],
    quota_history: list[dict[str, Any]],
    device_id: str,
    device_name: str,
) -> dict[str, tuple[bytes, str, str]]:
    """Build deterministic, maximally compressed per-device metadata-only sync payloads."""
    artifacts, _ = _build_local_sync_artifacts_detailed(records, quota_history, device_id, device_name)
    return artifacts


def sync_google_drive(force: bool = False, store: UsageStore | None = None) -> dict[str, Any]:
    """Conflict-free per-device sync over official `gdrive` CLI with cross-process lock & backoff."""
    global _DRIVE_SYNC_STATE_CACHE
    now_ts = time.time()
    cfg = load_ui_settings()
    enabled = bool(cfg.get("drive_sync_enabled", True))
    folder_name = str(cfg.get("drive_sync_folder") or DRIVE_SYNC_FOLDER_DEFAULT)
    interval_sec = int(cfg.get("drive_sync_interval_sec", 600))
    prev_state = _read_raw_drive_sync_state() or {
        "version": DRIVE_SYNC_STATE_VERSION,
        "uploaded_hashes": {},
        "remote_files": {},
        "consecutive_failures": 0,
    }

    if not enabled:
        return read_drive_sync_status(now_ts)
    if interval_sec <= 0 and not force:
        return read_drive_sync_status(now_ts)

    gdrive_bin, bin_mode = _find_gdrive_binary()
    if not gdrive_bin:
        folder_changed = prev_state.get("folder_name") != folder_name
        state = {
            **prev_state,
            "version": DRIVE_SYNC_STATE_VERSION,
            "status": "cli_missing",
            "reason": "cli_missing",
            "message": "Official Google Drive CLI (`gdrive`) not found.",
            "folder_name": folder_name,
            "folder_id": "" if folder_changed else str(prev_state.get("folder_id") or ""),
            "uploaded_hashes": {} if folder_changed else dict(prev_state.get("uploaded_hashes") or {}),
            "remote_files": {} if folder_changed else dict(prev_state.get("remote_files") or {}),
            "last_attempt_at": round(now_ts, 3),
        }
        _write_drive_sync_state(state)
        return read_drive_sync_status(now_ts)

    backoff_until = float(prev_state.get("backoff_until") or 0)
    if not force and backoff_until > now_ts:
        return read_drive_sync_status(now_ts)

    last_attempt = float(prev_state.get("last_attempt_at") or 0)
    if (
        not force
        and prev_state.get("status") == "ok"
        and prev_state.get("folder_name") == folder_name
        and interval_sec > 0
        and last_attempt > 0
        and (now_ts - last_attempt) < interval_sec
    ):
        return read_drive_sync_status(now_ts)

    prev_sync_before = float(prev_state.get("last_sync_at") or 0)
    lock_wait_start = time.time()
    with _cross_process_lock("drive-sync", non_blocking=not force) as locked:
        if not locked:
            _DRIVE_SYNC_STATE_CACHE = (None, None)
            st = read_drive_sync_status(time.time())
            st["needs_sync"] = False
            st["in_progress"] = True
            return st

        # Re-read config & disk state after acquiring lock in case a sibling process just synced or disabled sync!
        _DRIVE_SYNC_STATE_CACHE = (None, None)
        now_ts = time.time()
        cfg = load_ui_settings()
        enabled = bool(cfg.get("drive_sync_enabled"))
        folder_name = str(cfg.get("drive_sync_folder") or DRIVE_SYNC_FOLDER_DEFAULT)
        interval_sec = int(cfg.get("drive_sync_interval_sec", 600))
        if not enabled:
            return read_drive_sync_status(now_ts)
        prev_state = _read_raw_drive_sync_state() or {
            "version": DRIVE_SYNC_STATE_VERSION,
            "uploaded_hashes": {},
            "remote_files": {},
            "consecutive_failures": 0,
        }
        if not force and interval_sec <= 0:
            return read_drive_sync_status(now_ts)
        backoff_until = float(prev_state.get("backoff_until") or 0)
        if not force and backoff_until > now_ts:
            return read_drive_sync_status(now_ts)
        last_attempt = float(prev_state.get("last_attempt_at") or 0)
        if (
            not force
            and prev_state.get("status") == "ok"
            and prev_state.get("folder_name") == folder_name
            and interval_sec > 0
            and last_attempt > 0
            and (now_ts - last_attempt) < interval_sec
        ):
            return read_drive_sync_status(now_ts)
        if (
            force
            and prev_state.get("status") == "ok"
            and prev_state.get("folder_name") == folder_name
            and float(prev_state.get("last_sync_at") or 0) > prev_sync_before
            and float(prev_state.get("last_sync_at") or 0) >= lock_wait_start - 0.01
        ):
            return read_drive_sync_status(now_ts)

        return _sync_google_drive_locked(
            gdrive_bin=gdrive_bin,
            bin_mode=bin_mode,
            cfg=cfg,
            folder_name=folder_name,
            prev_state=prev_state,
            allow_retry=force,
            trigger="manual" if force else "auto",
            store=store,
        )


def _sync_google_drive_locked(
    gdrive_bin: str,
    bin_mode: str,
    cfg: dict[str, Any],
    folder_name: str,
    prev_state: dict[str, Any],
    allow_retry: bool,
    trigger: str = "auto",
    store: UsageStore | None = None,
) -> dict[str, Any]:
    sync_t0 = time.perf_counter()
    folder_changed = prev_state.get("folder_name") != folder_name
    folder_id = "" if folder_changed else str(prev_state.get("folder_id") or "")
    uploaded_hashes = {} if folder_changed else dict(prev_state.get("uploaded_hashes") or {})
    remote_files_state = {} if folder_changed else dict(prev_state.get("remote_files") or {})
    manifest_uploaded_at = 0.0 if folder_changed else float(prev_state.get("manifest_uploaded_at") or 0.0)

    # Lifetime traffic counters & per-shard upload counters persist across folder switches.
    # If upgrading from a legacy state without `traffic_totals`, preserve the seeded `last_stats` baseline
    # (or reconstruct from drive-traffic.jsonl if state was reset) so cumulative bytes never drop to 0.
    raw_prev_totals = prev_state.get("traffic_totals") if isinstance(prev_state.get("traffic_totals"), dict) else {}
    if not raw_prev_totals:
        existing_ev = _read_drive_traffic_events()
        raw_prev_totals = _reconstruct_totals_from_events(existing_ev) if existing_ev else _seed_totals_from_last_stats(prev_state)
    prev_shard_traffic = prev_state.get("shard_traffic") if isinstance(prev_state.get("shard_traffic"), dict) else {}
    shard_traffic: dict[str, dict[str, Any]] = {
        str(k): dict(v) for k, v in prev_shard_traffic.items() if isinstance(v, dict)
    }
    local_shards_snapshot: list[dict[str, Any]] = (
        list(prev_state.get("local_shards")) if isinstance(prev_state.get("local_shards"), list) else []
    )
    api_calls = [0]
    uploaded_count = 0
    skipped_upload = 0
    downloaded_count = 0
    skipped_download = 0
    bytes_uploaded = 0
    bytes_uploaded_raw = 0
    bytes_skipped_upload = 0
    bytes_downloaded = 0
    bytes_total_local = 0
    uploaded_files_detail: list[dict[str, Any]] = []

    def _commit_traffic(eff_status: str, eff_reason: str, done_ts: float, done_iso: str) -> dict[str, Any]:
        dur_ms = max(0, round((time.perf_counter() - sync_t0) * 1000))
        prev_first = float(raw_prev_totals.get("first_ts") or 0)
        new_totals = {
            "sync_runs": int(raw_prev_totals.get("sync_runs") or 0) + 1,
            "ok_runs": int(raw_prev_totals.get("ok_runs") or 0) + (1 if eff_status == "ok" else 0),
            "failed_runs": int(raw_prev_totals.get("failed_runs") or 0) + (0 if eff_status == "ok" else 1),
            "upload_files": int(raw_prev_totals.get("upload_files") or 0) + uploaded_count,
            "skipped_upload_files": int(raw_prev_totals.get("skipped_upload_files") or 0) + skipped_upload,
            "download_files": int(raw_prev_totals.get("download_files") or 0) + downloaded_count,
            "skipped_download_files": int(raw_prev_totals.get("skipped_download_files") or 0) + skipped_download,
            "bytes_uploaded": int(raw_prev_totals.get("bytes_uploaded") or 0) + bytes_uploaded,
            "bytes_uploaded_raw": int(raw_prev_totals.get("bytes_uploaded_raw") or 0) + bytes_uploaded_raw,
            "bytes_skipped_upload": int(raw_prev_totals.get("bytes_skipped_upload") or 0) + bytes_skipped_upload,
            "bytes_downloaded": int(raw_prev_totals.get("bytes_downloaded") or 0) + bytes_downloaded,
            "api_calls": int(raw_prev_totals.get("api_calls") or 0) + api_calls[0],
            "first_ts": round(prev_first if prev_first > 0 else done_ts, 3),
        }
        day_str = datetime.fromtimestamp(done_ts).astimezone().date().isoformat()
        ev = {
            "v": DRIVE_TRAFFIC_LOG_VERSION,
            "ts": round(done_ts, 3),
            "iso": done_iso,
            "day": day_str,
            "status": eff_status,
            "reason": eff_reason,
            "trigger": trigger,
            "dur_ms": dur_ms,
            "api_calls": api_calls[0],
            "up_n": uploaded_count,
            "up_skip_n": skipped_upload,
            "up_b": bytes_uploaded,
            "up_raw_b": bytes_uploaded_raw,
            "up_skip_b": bytes_skipped_upload,
            "dn_n": downloaded_count,
            "dn_skip_n": skipped_download,
            "dn_b": bytes_downloaded,
            "local_b": bytes_total_local,
            "files": uploaded_files_detail[:12],
            "files_omitted": max(0, len(uploaded_files_detail) - 12),
        }
        _append_drive_traffic_event(ev)
        return new_totals

    def _persist_checkpoint() -> None:
        """Persist incremental upload/download hashes mid-sync so external SIGTERM never loses completed work."""
        uploaded_shards_only = [s for s in local_shards_snapshot if s.get("name") in uploaded_hashes]
        cp_state = {
            **prev_state,
            "version": DRIVE_SYNC_STATE_VERSION,
            "folder_name": folder_name,
            "folder_id": folder_id,
            "uploaded_hashes": dict(uploaded_hashes),
            "remote_files": dict(remote_files_state),
            "manifest_uploaded_at": round(manifest_uploaded_at, 3) if manifest_uploaded_at > 0 else 0.0,
            "last_attempt_at": 0.0 if folder_changed else prev_state.get("last_attempt_at", 0.0),
            "shard_traffic": shard_traffic,
            "local_shards": uploaded_shards_only if uploaded_shards_only else (prev_state.get("local_shards") if not folder_changed else []),
        }
        if folder_changed:
            cp_state["last_sync_at"] = 0.0
            cp_state["last_sync_iso"] = ""
            cp_state["last_stats"] = {}
            cp_state["legacy_peers"] = []
        _write_drive_sync_state(cp_state)

    def _fail(status_kind: str, reason: str, message: str) -> dict[str, Any]:
        done_ts = time.time()
        done_iso = datetime.now().astimezone().isoformat(timespec="seconds")
        fails = int(prev_state.get("consecutive_failures") or 0) + 1
        eff_status = "error" if status_kind in ("network_transient", "not_found") else status_kind
        eff_reason = "network_error" if status_kind == "network_transient" else reason
        backoff = 0.0
        if eff_status == "rate_limited":
            backoff = done_ts + min(DRIVE_SYNC_BACKOFF_MAX_SEC, DRIVE_SYNC_BACKOFF_MIN_SEC * (2 ** min(3, fails - 1)))
        elif eff_status in ("auth_required", "permission_required"):
            backoff = done_ts + DRIVE_SYNC_BACKOFF_MIN_SEC
        else:
            backoff = done_ts + DRIVE_SYNC_BACKOFF_MIN_SEC
        new_totals = _commit_traffic(eff_status, eff_reason, done_ts, done_iso)
        persisted_shards = [s for s in local_shards_snapshot if s.get("name") in uploaded_hashes]
        if not persisted_shards and not folder_changed and isinstance(prev_state.get("local_shards"), list):
            persisted_shards = prev_state["local_shards"]
        state = {
            **prev_state,
            "version": DRIVE_SYNC_STATE_VERSION,
            "status": eff_status,
            "reason": eff_reason,
            "message": _safe_error_text(message),
            "folder_name": folder_name,
            "folder_id": folder_id,
            "uploaded_hashes": uploaded_hashes,
            "remote_files": remote_files_state,
            "manifest_uploaded_at": round(manifest_uploaded_at, 3) if manifest_uploaded_at > 0 else 0.0,
            "last_attempt_at": round(done_ts, 3),
            "backoff_until": round(backoff, 3),
            "consecutive_failures": fails,
            "traffic_totals": new_totals,
            "shard_traffic": shard_traffic,
            "local_shards": persisted_shards,
        }
        if folder_changed:
            state["last_sync_at"] = 0.0
            state["last_sync_iso"] = ""
            state["last_stats"] = {}
            state["legacy_peers"] = []
        _write_drive_sync_state(state)
        return read_drive_sync_status(done_ts)

    # 1. Resolve or create target Drive folder (prefer cached folder_id to save 1 API call)
    remote_list: list[dict[str, Any]] | None = None

    if folder_id:
        rc, out, err = _run_gdrive(
            gdrive_bin, ["readonly", "ls", folder_id, "--max", "0", "--json"], allow_retry=allow_retry, call_counter=api_calls
        )
        if rc == 0:
            ok_ls, ls_items = _parse_gdrive_file_list(out)
            if not ok_ls:
                return _fail("error", "ls_parse_error", (out or err or "Unable to parse Drive folder listing")[:240])
            remote_list = ls_items
        else:
            err_kind, err_msg = _classify_gdrive_error(out, err, rc)
            if err_kind != "not_found":
                return _fail(err_kind, err_kind, err_msg)
            # Only wipe cached folder_id & hashes when Drive confirms 404/notFound/trashed
            folder_id = ""
            uploaded_hashes = {}
            remote_files_state = {}
            manifest_uploaded_at = 0.0

    if not folder_id:
        rc, out, err = _run_gdrive(
            gdrive_bin,
            ["readonly", "search", "--name-exact", folder_name, "--type", "folder", "--json"],
            allow_retry=allow_retry,
            call_counter=api_calls,
        )
        if rc != 0:
            err_kind, err_msg = _classify_gdrive_error(out, err, rc)
            return _fail(err_kind, err_kind, err_msg)
        ok_search, items = _parse_gdrive_file_list(out)
        if not ok_search:
            return _fail("error", "search_parse_error", (out or err or "Unable to parse Drive folder search output")[:240])
        for entry in items:
            if isinstance(entry, dict) and entry.get("id") and str(entry.get("name") or "") == folder_name:
                folder_id = str(entry["id"])
                break

    if not folder_id:
        rc, out, err = _run_gdrive(
            gdrive_bin, ["mutate", "mkdir", folder_name, "--json"], allow_retry=allow_retry, call_counter=api_calls
        )
        if rc != 0:
            err_kind, err_msg = _classify_gdrive_error(out, err, rc)
            return _fail(err_kind, err_kind, err_msg)
        created = _parse_gdrive_json_output(out)
        if isinstance(created, dict) and created.get("id"):
            folder_id = str(created["id"])
        else:
            id_match = re.search(r"\bID:\s*([A-Za-z0-9_-]{8,})", out or "")
            if id_match:
                folder_id = id_match.group(1)
            else:
                return _fail("error", "mkdir_parse_error", (out or err or "Unable to parse created folder ID")[:240])
        remote_list = []

    if remote_list is None:
        rc, out, err = _run_gdrive(
            gdrive_bin, ["readonly", "ls", folder_id, "--max", "0", "--json"], allow_retry=allow_retry, call_counter=api_calls
        )
        if rc != 0:
            err_kind, err_msg = _classify_gdrive_error(out, err, rc)
            if err_kind == "not_found":
                folder_id = ""
            return _fail(err_kind, err_kind, err_msg)
        ok_ls, ls_items = _parse_gdrive_file_list(out)
        if not ok_ls:
            return _fail("error", "ls_parse_error", (out or err or "Unable to parse Drive folder listing")[:240])
        remote_list = ls_items

    remote_by_name: dict[str, dict[str, Any]] = {}
    for entry in remote_list:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or "").strip()
        fid = str(entry.get("id") or "").strip()
        if not name or not fid:
            continue
        # Keep the newest file if duplicate names exist in the folder
        prev_entry = remote_by_name.get(name)
        if prev_entry is None or str(entry.get("modifiedTime") or "") >= str(prev_entry.get("modifiedTime") or ""):
            remote_by_name[name] = entry

    # 2. Gather local records + local quota history (seed baseline from cached quota if history empty)
    dev_id, dev_name = get_device_identity(cfg)
    active_store = store or _DEFAULT_STORE
    local_records, _, load_errors, _ = active_store.load()
    cached_q = _read_raw_quota_cache()
    if cached_q and cached_q.get("status") == "ok" and not _read_local_quota_history():
        record_quota_snapshot(cached_q, device_id=dev_id, device_name=dev_name)
    local_quota_history = _read_local_quota_history()

    sync_start_ts = time.time()
    artifacts, shard_meta = _build_local_sync_artifacts_detailed(
        local_records, local_quota_history, dev_id, dev_name, now_ts=sync_start_ts
    )
    local_shards_snapshot = list(shard_meta.values())
    if prev_state.get("folder_id") != folder_id:
        uploaded_hashes = {}
        remote_files_state = {}

    bytes_total_local = sum(len(item[0]) for item in artifacts.values())
    sync_budget_sec = 85.0
    budget_exhausted = False
    ops_since_checkpoint = 0

    # 3. Upload/update ONLY changed local shards into our Drive folder
    #    (also refresh device_<id>.json on a 30m heartbeat so peers know an idle device synced recently!)
    manifest_fname = f"device_{dev_id}.json"
    with tempfile.TemporaryDirectory(prefix="agy-usage-sync-") as stage_dir:
        stage_root = Path(stage_dir)
        for fname, (payload_bytes, content_sha, mime_type) in artifacts.items():
            remote_entry = remote_by_name.get(fname)
            meta = shard_meta.get(fname) or {}
            raw_len = int(meta.get("raw_bytes") or len(payload_bytes))
            gz_len = len(payload_bytes)
            manifest_heartbeat_due = (
                fname == manifest_fname
                and manifest_uploaded_at > 0
                and (sync_start_ts - manifest_uploaded_at) >= DRIVE_SYNC_MANIFEST_HEARTBEAT_SEC
            )
            if remote_entry is not None and uploaded_hashes.get(fname) == content_sha and not manifest_heartbeat_due:
                skipped_upload += 1
                bytes_skipped_upload += gz_len
                continue
            if (time.monotonic() - sync_t0) >= sync_budget_sec and uploaded_count > 0:
                budget_exhausted = True
                break
            local_file = stage_root / fname
            local_file.write_bytes(payload_bytes)
            _ensure_private_file(local_file)
            op_kind = "update" if remote_entry is not None else "upload"
            if remote_entry is not None:
                args = ["mutate", "update", str(remote_entry["id"]), str(local_file), "--mime-type", mime_type, "--json"]
            else:
                args = ["mutate", "upload", str(local_file), "--parent", folder_id, "--mime-type", mime_type, "--json"]
            rc, out, err = _run_gdrive(gdrive_bin, args, allow_retry=allow_retry, call_counter=api_calls)
            if rc != 0:
                err_kind, err_msg = _classify_gdrive_error(out, err, rc)
                return _fail(err_kind, err_kind, err_msg)
            now_up = time.time()
            uploaded_hashes[fname] = content_sha
            if fname == manifest_fname:
                manifest_uploaded_at = now_up
            uploaded_count += 1
            ops_since_checkpoint += 1
            bytes_uploaded += gz_len
            bytes_uploaded_raw += raw_len
            uploaded_files_detail.append(
                {
                    "n": fname,
                    "k": str(meta.get("kind") or _classify_sync_shard_name(fname)[0]),
                    "m": str(meta.get("month") or ""),
                    "op": op_kind,
                    "b": gz_len,
                    "raw": raw_len,
                }
            )
            st_slot = shard_traffic.get(fname)
            if not isinstance(st_slot, dict):
                st_slot = {"upload_count": 0, "total_bytes": 0, "total_raw_bytes": 0, "last_uploaded_at": 0.0}
                shard_traffic[fname] = st_slot
            st_slot["upload_count"] = int(st_slot.get("upload_count") or 0) + 1
            st_slot["total_bytes"] = int(st_slot.get("total_bytes") or 0) + gz_len
            st_slot["total_raw_bytes"] = int(st_slot.get("total_raw_bytes") or 0) + raw_len
            st_slot["last_uploaded_at"] = round(now_up, 3)
            if ops_since_checkpoint >= 5:
                _persist_checkpoint()
                ops_since_checkpoint = 0

    # 4. Download ONLY new/changed peer device files into sync-peers/
    #    Order strictly: usage_* -> quota_* -> device_* so a mid-run failure never advances
    #    device/quota watermarks ahead of missing peer usage shards!
    peers_dir = _sync_peers_dir()
    peer_device_ids: set[str] = set()
    active_peer_filenames: set[str] = set()
    if peers_dir is not None and not budget_exhausted:
        _ensure_private_dir(peers_dir)
        peer_items: list[tuple[int, str, str, dict[str, Any]]] = []
        for fname, remote_entry in remote_by_name.items():
            if PEER_USAGE_FILE_RE.match(fname):
                m_rx = PEER_USAGE_FILE_RE.match(fname)
                p_ord = 0
            elif PEER_QUOTA_FILE_RE.match(fname):
                m_rx = PEER_QUOTA_FILE_RE.match(fname)
                p_ord = 1
            elif PEER_DEVICE_FILE_RE.match(fname):
                m_rx = PEER_DEVICE_FILE_RE.match(fname)
                p_ord = 2
            else:
                continue
            assert m_rx is not None
            peer_dev = m_rx.group(1).lower()
            if not peer_dev or peer_dev == dev_id:
                continue
            peer_device_ids.add(peer_dev)
            active_peer_filenames.add(fname)
            peer_items.append((p_ord, fname, peer_dev, remote_entry))
        peer_items.sort(key=lambda t: (t[0], t[1]))

        for _p_ord, fname, _peer_dev, remote_entry in peer_items:
            dest = peers_dir / fname
            rem_id = str(remote_entry["id"])
            rem_mod = str(remote_entry.get("modifiedTime") or "")
            cached_rem = remote_files_state.get(fname)
            if (
                isinstance(cached_rem, dict)
                and cached_rem.get("id") == rem_id
                and rem_mod
                and cached_rem.get("modifiedTime") == rem_mod
                and dest.is_file()
            ):
                skipped_download += 1
                continue
            if (time.monotonic() - sync_t0) >= sync_budget_sec and (uploaded_count + downloaded_count) > 0:
                budget_exhausted = True
                break
            fd, tmp_dl = tempfile.mkstemp(prefix=".peer-", suffix=".tmp", dir=str(peers_dir))
            os.close(fd)
            try:
                rc, out, err = _run_gdrive(
                    gdrive_bin,
                    ["readonly", "download", rem_id, "--out", tmp_dl],
                    allow_retry=allow_retry,
                    call_counter=api_calls,
                )
                if rc != 0:
                    try:
                        os.unlink(tmp_dl)
                    except OSError:
                        pass
                    err_kind, err_msg = _classify_gdrive_error(out, err, rc)
                    return _fail(err_kind, err_kind, err_msg)
                # Validate downloaded peer payload BEFORE atomic swap so corrupt/truncated files never
                # overwrite a good local cache or poison remote_files_state. Isolate bad peer payloads so
                # one corrupt file never aborts healthy sibling peer shards!
                tmp_dl_path = Path(tmp_dl)
                dl_size = tmp_dl_path.stat().st_size
                if dl_size <= 0:
                    raise ValueError(f"downloaded peer file is empty: {fname}")
                if fname.endswith(".json"):
                    if dl_size > 2 * 1024 * 1024:
                        raise ValueError(f"downloaded peer manifest exceeds size limit: {fname}")
                    manifest_obj = json.loads(tmp_dl_path.read_text(encoding="utf-8"))
                    if not isinstance(manifest_obj, dict):
                        raise ValueError(f"invalid peer manifest JSON object: {fname}")
                elif fname.endswith(".jsonl.gz"):
                    gz_text = _read_bounded_gzip_text(tmp_dl_path, strict=True)
                    is_usage_file = bool(PEER_USAGE_FILE_RE.match(fname))
                    is_quota_file = bool(PEER_QUOTA_FILE_RE.match(fname))
                    valid_lines = 0
                    for raw_ln in gz_text.splitlines():
                        ln = raw_ln.strip()
                        if not ln:
                            continue
                        obj_ln = json.loads(ln)
                        if not isinstance(obj_ln, dict):
                            raise ValueError(f"invalid peer JSONL entry: {fname}")
                        if is_usage_file:
                            is_v2 = (
                                obj_ln.get("v") == 2
                                and isinstance(obj_ln.get("d"), dict)
                                and isinstance(obj_ln.get("g"), list)
                                and isinstance(obj_ln.get("c"), list)
                                and len(obj_ln.get("c")) >= 12
                            )
                            is_v1 = _safe_float(obj_ln.get("ts"), 0.0) > 0.0
                            if not (is_v2 or is_v1):
                                raise ValueError(f"invalid peer usage schema: {fname}")
                        elif is_quota_file:
                            if _safe_float(obj_ln.get("ts"), 0.0) <= 0.0 or not isinstance(obj_ln.get("buckets"), dict):
                                raise ValueError(f"invalid peer quota schema: {fname}")
                        valid_lines += 1
                    if valid_lines == 0:
                        raise ValueError(f"empty peer JSONL.gz shard: {fname}")
                os.replace(tmp_dl, dest)
                _ensure_private_file(dest)
                bytes_downloaded += dl_size
                remote_files_state[fname] = {"id": rem_id, "modifiedTime": rem_mod}
                downloaded_count += 1
                ops_since_checkpoint += 1
                if ops_since_checkpoint >= 5:
                    _persist_checkpoint()
                    ops_since_checkpoint = 0
            except (ValueError, UnicodeDecodeError, json.JSONDecodeError, gzip.BadGzipFile, EOFError, zlib.error):
                try:
                    os.unlink(tmp_dl)
                except OSError:
                    pass
                # Isolate corrupt peer file: skip without poisoning remote_files_state or aborting other peers
                continue
            except Exception as exc:
                try:
                    os.unlink(tmp_dl)
                except OSError:
                    pass
                return _fail("error", "download_write_error", str(exc)[:240])

        # Clean up stale peer files removed from Drive folder (only when download scan completed)
        if not budget_exhausted:
            try:
                with os.scandir(peers_dir) as entries:
                    for entry in entries:
                        if not entry.is_file() or entry.name.startswith("."):
                            continue
                        if any(rx.match(entry.name) for rx in (PEER_USAGE_FILE_RE, PEER_QUOTA_FILE_RE, PEER_DEVICE_FILE_RE)):
                            if entry.name not in active_peer_filenames:
                                try:
                                    os.unlink(entry.path)
                                except OSError:
                                    pass
                                remote_files_state.pop(entry.name, None)
            except OSError:
                pass

    # Detect pre-Round-7 peers (lacking `"shards"` in device_<peer>.json or uploading monolithic cur-month shard)
    cur_utc_month = datetime.fromtimestamp(sync_start_ts, tz=timezone.utc).strftime("%Y-%m")
    legacy_peers_map: dict[str, str] = {}
    peer_cur_monthly: set[str] = set()
    peer_cur_daily: set[str] = set()
    for rem_fname in remote_by_name.keys():
        m_p = PEER_USAGE_FILE_RE.match(rem_fname)
        if not m_p:
            continue
        p_did, p_bkt = m_p.group(1).lower(), m_p.group(2)
        if p_did == dev_id:
            continue
        if p_bkt == cur_utc_month:
            peer_cur_monthly.add(p_did)
        elif len(p_bkt) == 10 and p_bkt[:7] == cur_utc_month:
            peer_cur_daily.add(p_did)
    if peers_dir is not None and peers_dir.is_dir():
        for p_did in sorted(peer_device_ids):
            mp = peers_dir / f"device_{p_did}.json"
            if mp.is_file():
                try:
                    m_obj = json.loads(mp.read_text(encoding="utf-8"))
                    if isinstance(m_obj, dict) and not isinstance(m_obj.get("shards"), list):
                        legacy_peers_map[p_did] = str(m_obj.get("device_name") or p_did).strip()[:48]
                except (OSError, json.JSONDecodeError, ValueError):
                    pass
    for p_did in sorted(peer_cur_monthly - peer_cur_daily):
        legacy_peers_map.setdefault(p_did, p_did)
    legacy_peer_names = sorted(set(legacy_peers_map.values()))

    # 3b. Safe, bounded cleanup of STRICTLY SUPERSEDED own-device usage shards on Drive:
    #     - NEVER trash historical archives merely missing from local disk (protects cloud backups
    #       if user pruned old brain/ folders or experienced read errors!).
    #     - NEVER trash own current-month monolithic YYYY-MM while any peer is still on pre-Round-7.
    #     - Bound trashes per run (max 8) and abort loop immediately on auth/rate-limit/network errors.
    active_artifact_names = set(artifacts.keys())
    if load_errors == 0 and not budget_exhausted:
        active_daily_months = {
            str(m.get("month") or "")[:7]
            for m in shard_meta.values()
            if m.get("kind") == "usage" and len(str(m.get("month") or "")) == 10
        }
        active_monthly_archives = {
            str(m.get("month") or "")
            for m in shard_meta.values()
            if m.get("kind") == "usage" and len(str(m.get("month") or "")) == 7
        }
        trashed_this_run = 0
        for rem_fname, rem_entry in sorted(remote_by_name.items()):
            if trashed_this_run >= 8 or (time.monotonic() - sync_t0) >= sync_budget_sec:
                break
            m_own = PEER_USAGE_FILE_RE.match(rem_fname)
            if not m_own or m_own.group(1).lower() != dev_id or rem_fname in active_artifact_names:
                continue
            rem_bucket = m_own.group(2)
            superseded_monolith = len(rem_bucket) == 7 and rem_bucket in active_daily_months and not legacy_peer_names
            superseded_daily = len(rem_bucket) == 10 and rem_bucket[:7] in active_monthly_archives
            if not (superseded_monolith or superseded_daily):
                continue
            rem_fid = str(rem_entry.get("id") or "")
            if not rem_fid:
                continue
            rc_t, out_t, err_t = _run_gdrive(
                gdrive_bin,
                ["mutate", "trash", rem_fid, "--json"],
                allow_retry=False,
                call_counter=api_calls,
            )
            if rc_t == 0:
                trashed_this_run += 1
            else:
                t_kind, t_msg = _classify_gdrive_error(out_t, err_t, rc_t)
                if t_kind in ("rate_limited", "auth_required", "permission_required"):
                    return _fail(t_kind, t_kind, t_msg)
                if t_kind == "network_transient":
                    break

    uploaded_hashes = {k: v for k, v in uploaded_hashes.items() if k in active_artifact_names}
    if len(shard_traffic) > len(active_artifact_names) + 36:
        inactive_keys = sorted(
            (k for k in shard_traffic.keys() if k not in active_artifact_names),
            key=lambda k: _safe_float((shard_traffic.get(k) or {}).get("last_uploaded_at"), 0.0),
            reverse=True,
        )[:36]
        keep_keys = active_artifact_names | set(inactive_keys)
        shard_traffic = {k: v for k, v in shard_traffic.items() if k in keep_keys}

    done_ts = time.time()
    done_iso = datetime.now().astimezone().isoformat(timespec="seconds")
    new_totals = _commit_traffic("ok", "budget_partial" if budget_exhausted else "", done_ts, done_iso)
    final_state = {
        "version": DRIVE_SYNC_STATE_VERSION,
        "status": "ok",
        "reason": "budget_partial" if budget_exhausted else "",
        "message": "",
        "cli_mode": bin_mode,
        "folder_name": folder_name,
        "folder_id": folder_id,
        "last_sync_at": round(done_ts, 3),
        "last_sync_iso": done_iso,
        "last_attempt_at": round(done_ts, 3) if not budget_exhausted else 0.0,
        "backoff_until": 0.0,
        "consecutive_failures": 0,
        "uploaded_hashes": uploaded_hashes,
        "remote_files": remote_files_state,
        "manifest_uploaded_at": round(manifest_uploaded_at, 3) if manifest_uploaded_at > 0 else round(done_ts, 3),
        "legacy_peers": legacy_peer_names,
        "traffic_totals": new_totals,
        "shard_traffic": shard_traffic,
        "local_shards": local_shards_snapshot,
        "last_stats": {
            "uploaded": uploaded_count,
            "skipped_upload": skipped_upload,
            "downloaded": downloaded_count,
            "skipped_download": skipped_download,
            "bytes_uploaded": bytes_uploaded,
            "bytes_uploaded_raw": bytes_uploaded_raw,
            "bytes_skipped_upload": bytes_skipped_upload,
            "bytes_downloaded": bytes_downloaded,
            "bytes_total_local": bytes_total_local,
            "api_calls": api_calls[0],
            "peers": len(peer_device_ids),
        },
    }
    _write_drive_sync_state(final_state)
    return read_drive_sync_status(done_ts)


def _sync_peers_signature() -> tuple[tuple[str, int, int], ...]:
    peers_dir = _sync_peers_dir()
    if peers_dir is None or not peers_dir.is_dir():
        return ()
    items: list[tuple[str, int, int]] = []
    try:
        with os.scandir(peers_dir) as entries:
            for entry in entries:
                if not entry.is_file() or entry.name.startswith("."):
                    continue
                if any(rx.match(entry.name) for rx in (PEER_USAGE_FILE_RE, PEER_QUOTA_FILE_RE, PEER_DEVICE_FILE_RE)):
                    try:
                        st = entry.stat()
                    except OSError:
                        continue
                    items.append((entry.name, st.st_mtime_ns, st.st_size))
    except OSError:
        return ()
    items.sort()
    return tuple(items)


def _load_peer_sync_files(local_device_id: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Read mirrored peer usage shards, quota histories, and manifests from sync-peers/."""
    peers_dir = _sync_peers_dir()
    if peers_dir is None or not peers_dir.is_dir():
        return [], [], {}
    manifests: dict[str, dict[str, Any]] = {}
    usage_files: list[tuple[str, Path]] = []
    quota_files: list[tuple[str, Path]] = []
    try:
        with os.scandir(peers_dir) as entries:
            for entry in entries:
                if not entry.is_file() or entry.name.startswith("."):
                    continue
                m_dev = PEER_DEVICE_FILE_RE.match(entry.name)
                if m_dev:
                    did = m_dev.group(1).lower()
                    if did != local_device_id:
                        try:
                            raw = json.loads(Path(entry.path).read_text(encoding="utf-8"))
                            if isinstance(raw, dict):
                                manifests[did] = raw
                        except (OSError, json.JSONDecodeError, ValueError):
                            pass
                    continue
                m_use = PEER_USAGE_FILE_RE.match(entry.name)
                if m_use:
                    did = m_use.group(1).lower()
                    if did != local_device_id:
                        usage_files.append((did, Path(entry.path)))
                    continue
                m_quo = PEER_QUOTA_FILE_RE.match(entry.name)
                if m_quo:
                    did = m_quo.group(1).lower()
                    if did != local_device_id:
                        quota_files.append((did, Path(entry.path)))
    except OSError:
        return [], [], {}

    # Resolve overlapping YYYY-MM vs YYYY-MM-DD shards for the same peer+month using the peer's
    # authoritative manifest `shards` list (preventing double-counting & stale-timing wins when both coexist).
    cur_utc_month = datetime.now(timezone.utc).strftime("%Y-%m")
    by_peer_month: dict[tuple[str, str], dict[str, list[tuple[str, Path]]]] = {}
    for did, path in usage_files:
        m_u = PEER_USAGE_FILE_RE.match(path.name)
        if not m_u:
            continue
        bkt = m_u.group(2)
        ym = bkt[:7]
        slot = by_peer_month.setdefault((did, ym), {"monthly": [], "daily": []})
        slot["daily" if len(bkt) == 10 else "monthly"].append((did, path))
    resolved_usage_files: list[tuple[str, Path]] = []
    for (did, ym), slot in sorted(by_peer_month.items()):
        m_list = slot["monthly"]
        d_list = slot["daily"]
        if m_list and d_list:
            m_shards = (manifests.get(did) or {}).get("shards")
            if isinstance(m_shards, list) and m_shards:
                s_set = {str(x) for x in m_shards}
                has_m_in_manifest = (ym in s_set) or any(p.name in s_set for _, p in m_list)
                has_d_in_manifest = any(len(x) == 10 and x[:7] == ym for x in s_set) or any(p.name in s_set for _, p in d_list)
                if has_m_in_manifest and not has_d_in_manifest:
                    resolved_usage_files.extend(m_list)
                    continue
                if has_d_in_manifest and not has_m_in_manifest:
                    resolved_usage_files.extend(d_list)
                    continue
            # Fallback when manifest is absent/legacy (mid-upgrade before new manifest commit):
            # union daily + monthly for current UTC month (daily sorts first and _refresh_merged_view
            # deduplicates overlaps, so partial daily uploads never drop the rest of the month);
            # keep monthly archive for past months.
            if ym >= cur_utc_month:
                resolved_usage_files.extend(d_list)
                resolved_usage_files.extend(m_list)
            else:
                resolved_usage_files.extend(m_list)
        else:
            resolved_usage_files.extend(m_list)
            resolved_usage_files.extend(d_list)

    peer_records: list[dict[str, Any]] = []
    for did, path in sorted(resolved_usage_files):
        raw_manifest_name = str((manifests.get(did) or {}).get("device_name") or "").strip()
        manifest_name = raw_manifest_name or did
        try:
            raw_text = _read_bounded_gzip_text(path).strip()
            if not raw_text:
                continue
            # Support both compact v2 columnar JSON (single object) and legacy v1 JSONL seamlessly
            if "\n" not in raw_text:
                try:
                    obj = json.loads(raw_text)
                except json.JSONDecodeError:
                    obj = None
                if isinstance(obj, dict) and obj.get("v") == 2 and "c" in obj and "g" in obj:
                    peer_records.extend(_decode_usage_shard_v2(obj, did, manifest_name, prefer_device_name=raw_manifest_name, pin_device_id=True))
                    continue
                if isinstance(obj, dict):
                    rec = _sync_row_to_record(obj, did, manifest_name, pin_device_id=True)
                    if rec is not None:
                        if raw_manifest_name:
                            rec["device_name"] = raw_manifest_name[:48]
                        peer_records.append(rec)
                    continue
            for line in raw_text.splitlines():
                s = line.strip()
                if not s:
                    continue
                try:
                    row = json.loads(s)
                except json.JSONDecodeError:
                    continue
                if not isinstance(row, dict):
                    continue
                if row.get("v") == 2 and "c" in row and "g" in row:
                    peer_records.extend(_decode_usage_shard_v2(row, did, manifest_name, prefer_device_name=raw_manifest_name, pin_device_id=True))
                    continue
                rec = _sync_row_to_record(row, did, manifest_name, pin_device_id=True)
                if rec is not None:
                    if raw_manifest_name:
                        rec["device_name"] = raw_manifest_name[:48]
                    peer_records.append(rec)
        except (OSError, EOFError, gzip.BadGzipFile, zlib.error, TypeError, ValueError, OverflowError, KeyError, IndexError):
            continue

    peer_quota: list[dict[str, Any]] = []
    for did, path in sorted(quota_files):
        try:
            lines = _read_bounded_gzip_text(path).splitlines()
            peer_quota.extend(_parse_quota_history_lines(lines, fallback_device_id=did, pin_device_id=True))
        except (OSError, EOFError, gzip.BadGzipFile, zlib.error, TypeError, ValueError, OverflowError, KeyError, IndexError):
            continue

    return peer_records, peer_quota, manifests


@lru_cache(maxsize=2048)
def _model_matches_quota_group(model: str, group_key: str) -> bool:
    low = (model or "").strip().lower()
    if not low or "/" in low or "byom" in low:
        return False
    if group_key == "gemini":
        return low.startswith("gemini")
    if group_key == "claude_gpt":
        return low.startswith(("claude", "gpt", "o1", "o3", "o4", "openai", "chatgpt"))
    if group_key == "claude":
        return low.startswith("claude")
    if group_key == "gpt":
        return low.startswith(("gpt", "o1", "o3", "o4", "openai", "chatgpt"))
    return True


def _reconcile_series_sort_key(bucket_key: str) -> tuple[int, int, str]:
    g_key, _, w_key = bucket_key.partition(":")
    g_ord = 0 if g_key == "gemini" else 1 if g_key == "claude_gpt" else 2
    w_ord = 0 if w_key == "5h" else 1 if w_key == "weekly" else 2
    return (g_ord, w_ord, bucket_key)


def _summarize_interval_records(
    recs: list[dict[str, Any]],
    local_device_id: str,
    drop_pct: float,
    device_names: dict[str, str] | None = None,
) -> dict[str, Any]:
    if not recs:
        return {
            "requests": 0,
            "tokens": 0,
            "input": 0,
            "output": 0,
            "cache_read": 0,
            "cache_write": 0,
            "cost": 0.0,
            "cost_known": 0,
            "cost_per_pct": None,
            "tokens_per_pct": None,
            "output_per_pct": None,
            "devices": [],
            "models": [],
            "status": "unaccounted",
        }
    total_tokens = 0
    total_input = 0
    total_output = 0
    total_cache_read = 0
    total_cache_write = 0
    total_cost = 0.0
    cost_known = 0
    # Compact lists: dev -> [did, name, is_local, req, tok, out, cost]; model -> [m, req, tok, out, cost]
    by_dev: dict[str, list[Any]] = {}
    by_model: dict[str, list[Any]] = {}
    by_dev_get = by_dev.get
    by_model_get = by_model.get
    dev_names = device_names or {}
    dev_names_get = dev_names.get
    last_did = ""
    last_de: list[Any] | None = None
    last_m = ""
    last_me: list[Any] | None = None

    for r in recs:
        inp = r["input"] or 0
        out = r["output"] or 0
        cr = r["cache_read"] or 0
        cw = r["cache_write"] or 0
        tok = inp + out + cr + cw
        m = r["model"] or "unknown"
        c = r.get("cost")
        if c is None:
            c = record_cost(m, inp, out, cr, cw)
        if c is not None:
            c_val = float(c)
            cost_known += 1
            total_cost += c_val
        else:
            c_val = 0.0
        total_input += inp
        total_output += out
        total_cache_read += cr
        total_cache_write += cw
        total_tokens += tok

        did = r.get("device_id") or local_device_id
        if did != last_did:
            de = by_dev_get(did)
            if de is None:
                de = [did, str(dev_names_get(did) or r.get("device_name") or did), did == local_device_id, 0, 0, 0, 0.0]
                by_dev[did] = de
            last_did = did
            last_de = de
        assert last_de is not None
        last_de[3] += 1
        last_de[4] += tok
        last_de[5] += out
        last_de[6] += c_val

        if m != last_m:
            me = by_model_get(m)
            if me is None:
                me = [m, 0, 0, 0, 0.0]
                by_model[m] = me
            last_m = m
            last_me = me
        assert last_me is not None
        last_me[1] += 1
        last_me[2] += tok
        last_me[3] += out
        last_me[4] += c_val

    req_count = len(recs)
    dev_list = sorted(
        (
            {
                "device_id": v[0],
                "device_name": v[1],
                "is_local": v[2],
                "requests": v[3],
                "tokens": v[4],
                "output": v[5],
                "cost": round(v[6], 4),
            }
            for v in by_dev.values()
        ),
        key=lambda x: (x["cost"], x["tokens"], x["requests"]),
        reverse=True,
    )
    model_list = sorted(
        (
            {
                "model": v[0],
                "requests": v[1],
                "tokens": v[2],
                "output": v[3],
                "cost": round(v[4], 4),
            }
            for v in by_model.values()
        ),
        key=lambda x: (x["tokens"], x["cost"], x["requests"]),
        reverse=True,
    )
    return {
        "requests": req_count,
        "tokens": total_tokens,
        "input": total_input,
        "output": total_output,
        "cache_read": total_cache_read,
        "cache_write": total_cache_write,
        "cost": round(total_cost, 4),
        "cost_known": cost_known,
        "cost_per_pct": round(total_cost / drop_pct, 4) if (drop_pct > 0 and req_count > 0 and cost_known == req_count) else None,
        "tokens_per_pct": round(total_tokens / drop_pct) if (drop_pct > 0 and req_count > 0) else None,
        "output_per_pct": round(total_output / drop_pct) if (drop_pct > 0 and req_count > 0) else None,
        "devices": dev_list,
        "models": model_list,
        "status": "matched" if req_count > 0 else "unaccounted",
    }


def _record_effective_ts(r: dict[str, Any]) -> float:
    """Completion timestamp for quota billing alignment (falls back to request start when duration unavailable)."""
    ts = float(r.get("ts") or 0)
    dur_ms = int(r.get("duration_ms") or 0)
    return ts + (dur_ms / 1000.0) if dur_ms > 0 else ts


def _downsample_cost_curve(curve: list[list[Any]], max_points: int = 260) -> list[list[Any]]:
    if len(curve) <= max_points:
        return curve
    # Always preserve segment boundaries (reset starts/ends) and endpoints
    keep_idx: set[int] = {0, len(curve) - 1}
    for i in range(1, len(curve)):
        if curve[i][2] != curve[i - 1][2]:
            keep_idx.add(i - 1)
            keep_idx.add(i)
    budget = max(2, max_points - len(keep_idx))
    step = max(1, len(curve) // budget)
    for i in range(0, len(curve), step):
        keep_idx.add(i)
    ordered = sorted(keep_idx)
    if len(ordered) > max_points:
        # Thin interior points while preserving segment edges
        essential = {0, len(curve) - 1}
        for i in range(1, len(curve)):
            if curve[i][2] != curve[i - 1][2]:
                essential.add(i - 1)
                essential.add(i)
        non_ess = [i for i in ordered if i not in essential]
        rem = max(0, max_points - len(essential))
        if rem > 0 and non_ess:
            stride = max(1, (len(non_ess) + rem - 1) // rem)
            picked = non_ess[::stride][:rem]
        else:
            picked = []
        ordered = sorted(essential.union(picked))
    return [curve[i] for i in ordered]


def build_reconciliation(
    all_merged_sorted: list[dict[str, Any]],
    local_quota_history: list[dict[str, Any]],
    peer_quota_history: list[dict[str, Any]],
    current_quota: dict[str, Any] | None,
    local_device_id: str,
    local_device_name: str,
    device_names: dict[str, str] | None = None,
    settle_sec: int = RECONCILE_SETTLE_DEFAULT_SEC,
    peer_watermarks: dict[str, float] | None = None,
    include_intervals: bool = False,
) -> dict[str, Any]:
    """Align merged multi-device usage records against multi-device quota drops and idle-bracketed calibration episodes."""
    try:
        eff_settle_sec = int(settle_sec)
    except (TypeError, ValueError):
        eff_settle_sec = RECONCILE_SETTLE_DEFAULT_SEC
    if eff_settle_sec < 60:
        eff_settle_sec = RECONCILE_SETTLE_DEFAULT_SEC

    dev_name_map = dict(device_names or {})
    dev_name_map[local_device_id] = local_device_name

    # Merge peer sync watermarks with any peer quota snapshots
    eff_peer_watermarks: dict[str, float] = {}
    for pid, wts in (peer_watermarks or {}).items():
        if pid and pid != local_device_id and float(wts or 0) > 0:
            eff_peer_watermarks[pid] = float(wts)
    for snap in peer_quota_history:
        pid = str(snap.get("device_id") or "")
        sts = float(snap.get("ts") or 0)
        if pid and pid != local_device_id and sts > eff_peer_watermarks.get(pid, 0.0):
            eff_peer_watermarks[pid] = sts

    raw_snaps: list[dict[str, Any]] = []
    raw_snaps.extend(local_quota_history)
    raw_snaps.extend(peer_quota_history)

    if isinstance(current_quota, dict) and current_quota.get("status") == "ok":
        live_buckets = _extract_quota_buckets(current_quota)
        if live_buckets:
            live_ts = float(current_quota.get("fetched_at") or time.time())
            live_iso = str(current_quota.get("fetched_at_iso") or "").strip() or datetime.fromtimestamp(live_ts).astimezone().isoformat(timespec="seconds")
            raw_snaps.append(
                {
                    "v": QUOTA_HISTORY_VERSION,
                    "ts": round(live_ts, 3),
                    "iso": live_iso,
                    "device_id": local_device_id,
                    "device_name": local_device_name,
                    "buckets": live_buckets,
                }
            )

    raw_snaps.sort(key=lambda s: float(s.get("ts") or 0))
    # Deduplicate near-identical snapshots across devices/live cache (<= 3s & same bucket fractions + reset_time)
    merged_snaps: list[dict[str, Any]] = []
    for snap in raw_snaps:
        if merged_snaps:
            prev = merged_snaps[-1]
            if abs(float(snap["ts"]) - float(prev["ts"])) <= 3.0:
                prev_b = prev.get("buckets") or {}
                cur_b = snap.get("buckets") or {}
                if set(prev_b.keys()) == set(cur_b.keys()) and all(
                    prev_b[k]["r"] == cur_b[k]["r"]
                    and not _reset_time_shifted(str(prev_b[k].get("rt") or ""), str(cur_b[k].get("rt") or ""))
                    for k in cur_b
                ):
                    continue
        merged_snaps.append(snap)

    # Group timeline per (group_key:window_key)
    by_series: dict[str, list[dict[str, Any]]] = {}
    series_meta: dict[str, dict[str, str]] = {}
    for snap in merged_snaps:
        ts = float(snap["ts"])
        iso = str(snap.get("iso") or "")
        dev_id = str(snap.get("device_id") or local_device_id)
        dev_name = dev_name_map.get(dev_id) or str(snap.get("device_name") or dev_id)
        for bk, bv in (snap.get("buckets") or {}).items():
            g_key, _, w_key = bk.partition(":")
            series_meta.setdefault(
                bk,
                {
                    "key": bk,
                    "group_key": g_key,
                    "group_name": str(bv.get("g") or g_key),
                    "window": str(bv.get("w") or w_key or "default"),
                },
            )
            by_series.setdefault(bk, []).append(
                {
                    "ts": ts,
                    "iso": iso,
                    "r": float(bv["r"]),
                    "rt": str(bv.get("rt") or ""),
                    "device_id": dev_id,
                    "device_name": dev_name,
                }
            )

    # Pre-index merged records per group_key sorted by effective completion timestamp for O(log N) range,
    # quiet, and prefix-sum aggregate queries (eliminates thousands of O(K) interval scans).
    family_recs_cache: dict[
        str,
        tuple[list[dict[str, Any]], list[float], list[float], list[float], list[float], list[int], list[int], list[float], list[int]],
    ] = {}

    def _get_family_index(
        group_key: str,
    ) -> tuple[list[dict[str, Any]], list[float], list[float], list[float], list[float], list[int], list[int], list[float], list[int]]:
        cached = family_recs_cache.get(group_key)
        if cached is not None:
            return cached
        pairs: list[tuple[float, float, dict[str, Any]]] = []
        p_append = pairs.append
        match_fn = _model_matches_quota_group
        for r in all_merged_sorted:
            m_r = r.get("model") or ""
            if match_fn(m_r, group_key):
                ts_r = float(r.get("ts") or 0)
                dur_r = int(r.get("duration_ms") or 0)
                p_append((ts_r + (dur_r / 1000.0) if dur_r > 0 else ts_r, ts_r, r))
        pairs.sort(key=_ITEMGET_0)
        n = len(pairs)
        filtered = [p[2] for p in pairs]
        ts_arr = [p[0] for p in pairs]
        start_ts_arr = [p[1] for p in pairs]
        suffix_min_start = [0.0] * n
        running_min = float("inf")
        for idx_r in range(n - 1, -1, -1):
            st_r = start_ts_arr[idx_r]
            if st_r < running_min:
                running_min = st_r
            suffix_min_start[idx_r] = running_min
        costs_arr = [0.0] * n
        pref_tok = [0] * (n + 1)
        pref_out = [0] * (n + 1)
        pref_cost = [0.0] * (n + 1)
        pref_ck = [0] * (n + 1)
        acc_tok = 0
        acc_out = 0
        acc_cost = 0.0
        acc_ck = 0
        for idx_r, r in enumerate(filtered):
            inp = r["input"] or 0
            out = r["output"] or 0
            cr = r["cache_read"] or 0
            cw = r["cache_write"] or 0
            c = r.get("cost")
            if c is None:
                c = record_cost(r["model"] or "unknown", inp, out, cr, cw)
            if c is not None:
                c_val = float(c)
                costs_arr[idx_r] = c_val
                acc_cost += c_val
                acc_ck += 1
            acc_tok += inp + out + cr + cw
            acc_out += out
            nxt = idx_r + 1
            pref_tok[nxt] = acc_tok
            pref_out[nxt] = acc_out
            pref_cost[nxt] = acc_cost
            pref_ck[nxt] = acc_ck
        res = (filtered, ts_arr, start_ts_arr, suffix_min_start, costs_arr, pref_tok, pref_out, pref_cost, pref_ck)
        family_recs_cache[group_key] = res
        return res

    def _pending_peers_at(ts: float) -> list[str]:
        if not eff_peer_watermarks:
            return []
        out_peers: list[str] = []
        for pid, wts in eff_peer_watermarks.items():
            if wts < ts - 60.0:
                out_peers.append(dev_name_map.get(pid) or pid)
        return out_peers

    series_out: list[dict[str, Any]] = []
    total_unaccounted = 0
    total_unaccounted_episodes = 0

    for bk in sorted(by_series.keys(), key=_reconcile_series_sort_key):
        raw_pts = by_series[bk]
        meta = series_meta[bk]
        g_key = meta["group_key"]

        win_dur_sec = 5 * 3600 if meta["window"] == "5h" else (7 * 86400 if meta["window"] == "weekly" else 0)

        # Sanitize per-series timeline against multi-device clock skew and same-second collisions:
        # 1. Reject slow-clock peer outliers whose `reset_time` sits impossibly far ahead of their
        #    own `ts` (`> win_dur_sec + 1800`) OR jumps >1h ahead of subsequent snapshots from other
        #    devices, so a single slow-clock peer can never poison `max_rt_dt` and wipe accurate peers.
        # 2. Drop stale pre-reset snapshots from a fast clock whose `reset_time` jumps backward >1h
        #    behind a verified newer window.
        # 3. Coalesce simultaneous / <=1.5s multi-device snapshots within the same window (excluding
        #    `rt_passed` / `rt_jumped` / rebound resets) while preserving non-empty `rt`.
        raw_rts = [_parse_time_ts_cached(p["rt"]) if p["rt"] else None for p in raw_pts]
        raw_ts_list = [p["ts"] for p in raw_pts]
        has_multi_dev = len({p["device_id"] for p in raw_pts}) >= 2
        pts: list[dict[str, Any]] = []
        max_rt_ts: float | None = None
        for r_idx, cand in enumerate(raw_pts):
            cand_rt_ts = raw_rts[r_idx]
            cand_ts = raw_ts_list[r_idx]
            if cand_rt_ts is not None and has_multi_dev:
                cand_over_win = win_dur_sec > 0 and (cand_rt_ts - cand_ts) > win_dur_sec + 1800
                later_older = False
                later_older_sustained_valid = False
                other_confirms = False
                other_valid_older_nearby = False
                look_half = win_dur_sec if win_dur_sec > 0 else 18000
                cand_dev = cand["device_id"]
                lo_k = bisect_left(raw_ts_list, cand_ts - look_half)
                hi_k = bisect_right(raw_ts_list, cand_ts + look_half)
                for k_other in range(lo_k, hi_k):
                    if k_other == r_idx:
                        continue
                    oth = raw_pts[k_other]
                    if oth["device_id"] == cand_dev:
                        continue
                    oth_rt_ts = raw_rts[k_other]
                    if oth_rt_ts is None:
                        continue
                    dt_o = raw_ts_list[k_other] - cand_ts
                    if (oth_rt_ts - cand_rt_ts) >= -300.0:
                        other_confirms = True
                        if not cand_over_win:
                            break
                    elif (cand_rt_ts - oth_rt_ts) > 3600.0:
                        oth_valid = win_dur_sec > 0 and (oth_rt_ts - raw_ts_list[k_other]) <= win_dur_sec + 1800
                        if oth_valid:
                            other_valid_older_nearby = True
                        if dt_o > 0:
                            later_older = True
                            if cand_over_win and dt_o > 120.0 and oth_valid:
                                later_older_sustained_valid = True
                                break
                if (
                    (later_older and not other_confirms)
                    or later_older_sustained_valid
                    or (cand_over_win and other_valid_older_nearby and not other_confirms)
                ):
                    continue
            if cand_rt_ts is not None and max_rt_ts is not None:
                if (max_rt_ts - cand_rt_ts) > 3600.0:
                    continue
            if pts:
                prev_p = pts[-1]
                dt_near = cand_ts - prev_p["ts"]
                if dt_near <= 1.5:
                    prev_rt_ts = _parse_time_ts_cached(prev_p["rt"]) if prev_p["rt"] else None
                    near_same_rt_window = bool(
                        prev_rt_ts is not None
                        and cand_rt_ts is not None
                        and abs(cand_rt_ts - prev_rt_ts) <= 300.0
                    )
                    near_rt_jumped = bool(
                        prev_rt_ts is not None
                        and cand_rt_ts is not None
                        and (cand_rt_ts - prev_rt_ts) > 3600.0
                    )
                    near_rt_passed = bool(
                        prev_rt_ts is not None
                        and prev_rt_ts < cand_ts
                        and (
                            cand["r"] >= 0.9995
                            or cand_rt_ts is None
                            or (cand_rt_ts - prev_rt_ts) > 3600.0
                        )
                    )
                    near_diff = cand["r"] - prev_p["r"]
                    near_rebound_reset = (
                        (near_diff >= 0.25 and cand["r"] >= 0.95)
                        if near_same_rt_window
                        else ((near_diff >= 0.05 and cand["r"] >= 0.95) or near_diff >= 0.15)
                    )
                    if not near_rt_jumped and not near_rt_passed and not near_rebound_reset:
                        # Same window, <=1.5s apart: keep the lower remaining_fraction (fresher deduction)
                        # and preserve non-empty `rt` to avoid losing reset metadata.
                        eff_rt = cand["rt"] or prev_p["rt"]
                        if cand["r"] < prev_p["r"] - 1e-9:
                            pts[-1] = {**cand, "ts": max(prev_p["ts"], cand_ts), "rt": eff_rt}
                        elif not prev_p["rt"] and cand["rt"]:
                            pts[-1] = {**prev_p, "rt": cand["rt"]}
                        if cand_rt_ts is not None and (max_rt_ts is None or cand_rt_ts > max_rt_ts):
                            max_rt_ts = cand_rt_ts
                        continue
            pts.append(cand)
            if cand_rt_ts is not None and (max_rt_ts is None or cand_rt_ts > max_rt_ts):
                max_rt_ts = cand_rt_ts
        if not pts:
            continue

        # Hoist family record index ONCE per series instead of looking it up 14k+ times in inner loops
        s_recs, s_ts_arr, s_start_ts, s_suffix_min, s_costs, s_pref_tok, s_pref_out, s_pref_cost, s_pref_ck = _get_family_index(g_key)
        s_has_any = bool(s_recs)
        s_len = len(s_recs)

        def _s_range(start_ts_excl: float, end_ts_incl: float) -> tuple[int, int]:
            if not s_has_any or end_ts_incl <= start_ts_excl:
                return 0, 0
            lo = bisect_left(s_ts_arr, start_ts_excl + 1e-6)
            hi = bisect_left(s_ts_arr, end_ts_incl + 1e-6)
            return (lo, hi) if hi > lo else (0, 0)

        def _s_slice(start_ts_excl: float, end_ts_incl: float) -> list[dict[str, Any]]:
            lo, hi = _s_range(start_ts_excl, end_ts_incl)
            return s_recs[lo:hi] if hi > lo else []

        def _s_has(start_ts_excl: float, end_ts_incl: float) -> bool:
            if not s_has_any or end_ts_incl <= start_ts_excl:
                return False
            lo = bisect_left(s_ts_arr, start_ts_excl + 1e-6)
            hi = bisect_left(s_ts_arr, end_ts_incl + 1e-6)
            return hi > lo

        def _s_fast_totals(start_ts_excl: float, end_ts_incl: float) -> tuple[int, int, int, int, int, float, int]:
            """O(log N) exact (lo, hi, req_count, tokens, output, cost_sum, cost_known) via prefix sums."""
            lo, hi = _s_range(start_ts_excl, end_ts_incl)
            if hi <= lo:
                return 0, 0, 0, 0, 0, 0.0, 0
            return (
                lo,
                hi,
                hi - lo,
                s_pref_tok[hi] - s_pref_tok[lo],
                s_pref_out[hi] - s_pref_out[lo],
                s_pref_cost[hi] - s_pref_cost[lo],
                s_pref_ck[hi] - s_pref_ck[lo],
            )

        def _s_quiet(ts: float) -> tuple[bool, bool, float | None, float | None]:
            if not s_has_any:
                return True, False, None, None
            next_idx = bisect_right(s_ts_arr, ts)
            prev_idx = next_idx - 1
            idle_before = max(0.0, ts - s_ts_arr[prev_idx]) if prev_idx >= 0 else None
            next_start = s_suffix_min[next_idx] if next_idx < s_len else None
            in_flight = bool(next_start is not None and next_start <= ts)
            idle_after = (0.0 if in_flight else (next_start - ts)) if next_start is not None else None
            is_quiet = (not in_flight) and (idle_before is None or idle_before >= eff_settle_sec)
            return is_quiet, in_flight, idle_before, idle_after

        # Partition timeline into reset-delimited windows first so zero-call in-place idle jitter
        # can be denoised consistently across BOTH Pass 1 (intervals) and Pass 2 (episodes & chart).
        windows: list[dict[str, Any]] = [{"pts": [pts[0]], "reset_after": None, "reset_ts_after": None, "post_reset_drop": None}]
        last_change_pt = pts[0]

        for idx in range(1, len(pts)):
            prev = pts[idx - 1]
            curr = pts[idx]
            diff = curr["r"] - prev["r"]
            prev_rt_ts = _parse_time_ts_cached(prev["rt"]) if prev["rt"] else None
            curr_rt_ts = _parse_time_ts_cached(curr["rt"]) if curr["rt"] else None
            same_rt_window = bool(
                prev_rt_ts is not None
                and curr_rt_ts is not None
                and abs(curr_rt_ts - prev_rt_ts) <= 300.0
            )
            rt_jumped = bool(
                prev_rt_ts is not None
                and curr_rt_ts is not None
                and (curr_rt_ts - prev_rt_ts) > 3600.0
            )
            rt_passed = bool(
                prev_rt_ts is not None
                and prev_rt_ts < curr["ts"]
                and (
                    curr["r"] >= 0.9995
                    or curr_rt_ts is None
                    or (curr_rt_ts - prev_rt_ts) > 3600.0
                )
            )
            rebound_is_reset = (
                (diff >= 0.25 and curr["r"] >= 0.95)
                if same_rt_window
                else ((diff >= 0.05 and curr["r"] >= 0.95) or diff >= 0.15)
            )
            # Suppress phantom 100% -> 100% idle resets caused by sliding reset_time when 0 calls occurred
            if prev["r"] >= 0.9995 and curr["r"] >= 0.9995 and not _s_has(prev["ts"], curr["ts"]):
                rt_jumped = False
                rt_passed = False
                rebound_is_reset = False
            # Reject cross-device scale/offset ping-pong resets (e.g. Device A 90.91% vs Device B 100.0%
            # with no reset_time progression while neither device actually reset on its own timeline)
            if rebound_is_reset and not rt_jumped and not rt_passed and prev["device_id"] != curr["device_id"] and diff < 0.25:
                curr_dev = curr["device_id"]
                prev_dev = prev["device_id"]
                curr_dev_already_high = False
                for back_i in range(idx - 1, -1, -1):
                    bp = pts[back_i]
                    if (curr["ts"] - bp["ts"]) > 3600.0:
                        break
                    if bp["device_id"] == curr_dev:
                        if (
                            bp["r"] >= curr["r"] - QUOTA_DELTA_MIN
                            and not _s_has(bp["ts"], curr["ts"])
                            and not (bp["rt"] and curr["rt"] and bp["rt"] != curr["rt"])
                        ):
                            curr_dev_already_high = True
                        break
                prev_dev_still_low = False
                for fwd_i in range(idx + 1, len(pts)):
                    fp = pts[fwd_i]
                    if (fp["ts"] - curr["ts"]) > 1800.0:
                        break
                    if fp["device_id"] == prev_dev:
                        if fp["r"] <= prev["r"] + QUOTA_DELTA_MIN and not _s_has(curr["ts"], fp["ts"]):
                            prev_dev_still_low = True
                        break
                if curr_dev_already_high or prev_dev_still_low:
                    rebound_is_reset = False
            is_reset = rt_jumped or rt_passed or rebound_is_reset
            if is_reset:
                has_mid_rt = bool(
                    prev_rt_ts is not None
                    and prev["ts"] < prev_rt_ts < curr["ts"]
                )
                mid_rt_ts: float | None = None
                mid_rt_iso = ""
                if has_mid_rt and prev_rt_ts is not None:
                    mid_rt_ts = prev_rt_ts
                    if (
                        win_dur_sec > 0
                        and curr_rt_ts is not None
                        and (curr_rt_ts - prev_rt_ts) > win_dur_sec + 300.0
                    ):
                        clamped_start = curr_rt_ts - win_dur_sec
                        if prev["ts"] < clamped_start < curr["ts"]:
                            mid_rt_ts = clamped_start
                            near_before = _s_slice(max(prev["ts"], clamped_start - 120.0), clamped_start)
                            if near_before:
                                earliest_near = min(float(r.get("ts") or clamped_start) for r in near_before)
                                if earliest_near > prev["ts"] + 1.0:
                                    mid_rt_ts = max(prev["ts"] + 0.5, earliest_near - 1.0)
                        elif clamped_start >= curr["ts"] and (clamped_start - curr["ts"]) <= 180.0:
                            near_before = _s_slice(max(prev["ts"], curr["ts"] - 180.0), curr["ts"])
                            if near_before:
                                earliest_near = min(float(r.get("ts") or curr["ts"]) for r in near_before)
                                if prev["ts"] < earliest_near < curr["ts"]:
                                    mid_rt_ts = max(prev["ts"] + 0.5, earliest_near - 1.0)
                                else:
                                    mid_rt_ts = None
                            else:
                                mid_rt_ts = None
                        else:
                            mid_rt_ts = None
                elif not has_mid_rt and win_dur_sec > 0 and curr_rt_ts is not None:
                    # Fallback when `prev["rt"]` was absent (e.g. 100% bucket): derive reset origin from `curr_rt_ts`
                    clamped_start = curr_rt_ts - win_dur_sec
                    if prev["ts"] < clamped_start < curr["ts"]:
                        mid_rt_ts = clamped_start
                if mid_rt_ts is not None:
                    mid_rt_iso = datetime.fromtimestamp(mid_rt_ts).astimezone().isoformat(timespec="seconds")

                if mid_rt_ts is not None and curr["r"] < 0.9995:
                    rt_ts = mid_rt_ts
                    rt_iso = mid_rt_iso
                    reset_ev = {
                        "kind": "reset",
                        "start_ts": round(prev["ts"], 3),
                        "end_ts": round(rt_ts, 3),
                        "start_iso": prev["iso"],
                        "end_iso": rt_iso,
                        "from_pct": round(prev["r"] * 100, 1),
                        "to_pct": 100.0,
                        "drop_pct": 0.0,
                        "status": "reset",
                        "requests": 0,
                        "tokens": 0,
                        "cost": 0.0,
                        "devices": [],
                        "models": [],
                    }
                    windows[-1]["reset_after"] = reset_ev
                    windows[-1]["reset_ts_after"] = rt_ts
                    reset_origin = {
                        "ts": rt_ts,
                        "iso": rt_iso,
                        "r": 1.0,
                        "rt": curr["rt"],
                        "device_id": curr["device_id"],
                        "device_name": curr["device_name"],
                        "is_reset_origin": True,
                    }
                    windows.append({"pts": [reset_origin, curr], "reset_after": None, "reset_ts_after": None, "post_reset_drop": None})
                else:
                    use_mid_origin = bool(mid_rt_ts is not None and _s_has(mid_rt_ts, curr["ts"]))
                    ev_end_ts = mid_rt_ts if use_mid_origin and mid_rt_ts is not None else curr["ts"]
                    ev_end_iso = mid_rt_iso if use_mid_origin and mid_rt_ts is not None else curr["iso"]
                    reset_ev = {
                        "kind": "reset",
                        "start_ts": round(prev["ts"], 3),
                        "end_ts": round(ev_end_ts, 3),
                        "start_iso": prev["iso"],
                        "end_iso": ev_end_iso,
                        "from_pct": round(prev["r"] * 100, 1),
                        "to_pct": round(curr["r"] * 100, 1),
                        "drop_pct": 0.0,
                        "status": "reset",
                        "requests": 0,
                        "tokens": 0,
                        "cost": 0.0,
                        "devices": [],
                        "models": [],
                    }
                    windows[-1]["reset_after"] = reset_ev
                    if use_mid_origin and mid_rt_ts is not None:
                        rt_ts = mid_rt_ts
                        rt_iso = mid_rt_iso
                        windows[-1]["reset_ts_after"] = rt_ts
                        reset_origin = {
                            "ts": rt_ts,
                            "iso": rt_iso,
                            "r": 1.0,
                            "rt": curr["rt"],
                            "device_id": curr["device_id"],
                            "device_name": curr["device_name"],
                            "is_reset_origin": True,
                        }
                        windows.append({"pts": [reset_origin, curr], "reset_after": None, "reset_ts_after": None, "post_reset_drop": None})
                    else:
                        windows[-1]["reset_ts_after"] = curr["ts"]
                        windows.append({"pts": [curr], "reset_after": None, "reset_ts_after": None, "post_reset_drop": None})
                last_change_pt = curr
                continue

            windows[-1]["pts"].append(curr)
            if abs(curr["r"] - prev["r"]) >= QUOTA_DELTA_MIN:
                last_change_pt = curr

        # Tag first snapshot of every post-reset window explicitly so step-right-angle rendering works
        # even when the post-reset snapshot arrived in-flight or <99.95% (without altering anchor/is_clean).
        for w_idx_tag in range(1, len(windows)):
            if windows[w_idx_tag]["pts"]:
                windows[w_idx_tag]["pts"][0]["is_window_start"] = True

        # Identify strictly zero-call in-place idle rebounds (e.g. 80.97% -> 80.39% -> 80.97%
        # or 99.83% -> 99.56% -> 99.83% with 0 intervening calls) and cross-device constant-offset
        # dips BEFORE Pass 1 & Pass 2 so intervals, episodes, sub_intervals, and chart points stay 100% consistent.
        idle_jitter_ids: set[int] = set()
        for win in windows:
            w_pts = win["pts"]
            if len(w_pts) >= 2:
                w_in_flight = [
                    False if wp.get("is_reset_origin") else _s_quiet(wp["ts"])[1]
                    for wp in w_pts
                ]
                seg_lo = 0
                while seg_lo < len(w_pts):
                    if w_pts[seg_lo].get("is_reset_origin") or w_in_flight[seg_lo]:
                        seg_lo += 1
                        continue
                    seg_hi = seg_lo
                    while (
                        seg_hi + 1 < len(w_pts)
                        and not w_pts[seg_hi + 1].get("is_reset_origin")
                        and not w_in_flight[seg_hi + 1]
                        and not _s_has(w_pts[seg_hi]["ts"], w_pts[seg_hi + 1]["ts"])
                    ):
                        seg_hi += 1
                    if seg_hi - seg_lo >= 2:
                        i_j = seg_lo
                        while i_j < seg_hi:
                            r_base = w_pts[i_j]["r"]
                            j_match = -1
                            for cand in range(i_j + 1, seg_hi + 1):
                                if abs(w_pts[cand]["r"] - r_base) < QUOTA_DELTA_MIN:
                                    j_match = cand
                                    break
                            if j_match >= i_j + 2 and all(
                                (r_base - w_pts[k]["r"]) >= QUOTA_DELTA_MIN
                                and (w_pts[j_match]["r"] - w_pts[k]["r"]) >= QUOTA_DELTA_MIN
                                for k in range(i_j + 1, j_match)
                            ):
                                for k in range(i_j + 1, j_match):
                                    idle_jitter_ids.add(id(w_pts[k]))
                                i_j = j_match
                            else:
                                i_j += 1
                    # Also suppress trailing cross-device constant-offset dips at zero-call boundaries
                    # (e.g. Device A stayed at 54.55% across >=2 polls while Device B stayed flat at 50.00%
                    # right before activity), WITHOUT erasing real lower values confirmed uncontested by Device B!
                    if seg_hi > seg_lo:
                        last_kept = w_pts[seg_lo]
                        for k_c in range(seg_lo + 1, seg_hi + 1):
                            cur_c = w_pts[k_c]
                            if id(cur_c) in idle_jitter_ids:
                                continue
                            drop_c = last_kept["r"] - cur_c["r"]
                            if (
                                cur_c["device_id"] != last_kept["device_id"]
                                and QUOTA_DELTA_MIN <= drop_c <= 0.15
                            ):
                                last_dev_confirms = sum(
                                    1
                                    for j_p in range(seg_lo, k_c)
                                    if id(w_pts[j_p]) not in idle_jitter_ids
                                    and w_pts[j_p]["device_id"] == last_kept["device_id"]
                                    and abs(w_pts[j_p]["r"] - last_kept["r"]) < QUOTA_DELTA_MIN
                                )
                                cur_dev_later_confirm = any(
                                    w_pts[j_f]["device_id"] == cur_c["device_id"]
                                    and abs(w_pts[j_f]["r"] - cur_c["r"]) < QUOTA_DELTA_MIN
                                    for j_f in range(k_c + 1, seg_hi + 1)
                                )
                                last_dev_later_reconfirm = any(
                                    w_pts[j_f]["device_id"] == last_kept["device_id"]
                                    and abs(w_pts[j_f]["r"] - last_kept["r"]) < QUOTA_DELTA_MIN
                                    for j_f in range(k_c + 1, seg_hi + 1)
                                )
                                cur_dev_uncontested = cur_dev_later_confirm and not last_dev_later_reconfirm
                                same_dev_flat = False
                                if last_dev_confirms >= 2 and not cur_dev_uncontested:
                                    for back_k in range(k_c - 1, -1, -1):
                                        bp_k = w_pts[back_k]
                                        if bp_k["device_id"] == cur_c["device_id"]:
                                            if abs(bp_k["r"] - cur_c["r"]) < QUOTA_DELTA_MIN:
                                                same_dev_flat = True
                                            break
                                if same_dev_flat:
                                    idle_jitter_ids.add(id(cur_c))
                                    continue
                            last_kept = cur_c
                    seg_lo = seg_hi + 1

        # Compute last_change_pt AFTER idle_jitter_ids denoising so filtered jitter dips never freeze since_last_change
        clean_all_pts = [wp for win in windows for wp in win["pts"] if id(wp) not in idle_jitter_ids]
        if clean_all_pts:
            last_change_pt = clean_all_pts[0]
            for lc_i in range(1, len(clean_all_pts)):
                lc_cur = clean_all_pts[lc_i]
                if lc_cur.get("is_window_start") or abs(lc_cur["r"] - last_change_pt["r"]) >= QUOTA_DELTA_MIN:
                    last_change_pt = lc_cur

        # Pass 1: Build raw snapshot-to-snapshot intervals on denoised windows, lifting `plateau_anchor`
        # back up after genuine upward rebounds so Pass 1 never gets pinned at a transient dip low.
        # When `include_intervals=False` (default), accumulate exact KPI totals via O(log N) prefix sums
        # without calling `_summarize_interval_records` or allocating interval dicts!
        intervals: list[dict[str, Any]] = []
        p1_drop_cnt = 0
        p1_matched_cnt = 0
        p1_unacc_cnt = 0
        p1_reset_cnt = 0
        p1_total_drop_pct = 0.0
        p1_matched_drop_pct = 0.0
        p1_priced_drop_pct = 0.0
        p1_unacc_drop_pct = 0.0
        p1_rec_reqs = 0
        p1_rec_toks = 0
        p1_rec_out = 0
        p1_rec_cost = 0.0
        p1_rec_priced_cost = 0.0

        for win in windows:
            w_clean = [wp for wp in win["pts"] if id(wp) not in idle_jitter_ids]
            if w_clean:
                plateau_anchor = w_clean[0]
                plateau_points = [w_clean[0]]
                for w_i in range(1, len(w_clean)):
                    curr = w_clean[w_i]
                    drop_frac = plateau_anchor["r"] - curr["r"]
                    if drop_frac >= QUOTA_DELTA_MIN and curr["ts"] > plateau_anchor["ts"]:
                        drop_pct = round(drop_frac * 100, 2)
                        if include_intervals:
                            matched_recs = _s_slice(plateau_anchor["ts"], curr["ts"])
                            disp_start = plateau_anchor
                            if matched_recs and len(plateau_points) > 1:
                                first_call_ts = min(float(r.get("ts") or 0) for r in matched_recs)
                                for pp in plateau_points:
                                    if pp["ts"] < first_call_ts:
                                        disp_start = pp
                                    else:
                                        break
                            elif not matched_recs and len(plateau_points) > 1:
                                disp_start = plateau_points[-1]
                            summary = _summarize_interval_records(matched_recs, local_device_id, drop_pct, device_names=dev_name_map)
                            intervals.append(
                                {
                                    "kind": "drop",
                                    "start_ts": round(disp_start["ts"], 3),
                                    "end_ts": round(curr["ts"], 3),
                                    "start_iso": disp_start["iso"],
                                    "end_iso": curr["iso"],
                                    "from_pct": round(plateau_anchor["r"] * 100, 1),
                                    "to_pct": round(curr["r"] * 100, 1),
                                    "from_pct_exact": round(plateau_anchor["r"] * 100, 2),
                                    "to_pct_exact": round(curr["r"] * 100, 2),
                                    "drop_pct": drop_pct,
                                    "sampled_by": curr["device_name"],
                                    **summary,
                                }
                            )
                        else:
                            _lo, _hi, f_req, f_tok, f_out, f_cost, f_ck = _s_fast_totals(plateau_anchor["ts"], curr["ts"])
                            p1_drop_cnt += 1
                            p1_total_drop_pct += drop_pct
                            if f_req > 0:
                                iv_cost_r = round(f_cost, 4)
                                p1_matched_cnt += 1
                                p1_matched_drop_pct += drop_pct
                                p1_rec_reqs += f_req
                                p1_rec_toks += f_tok
                                p1_rec_out += f_out
                                p1_rec_cost += iv_cost_r
                                if f_ck == f_req:
                                    p1_priced_drop_pct += drop_pct
                                    p1_rec_priced_cost += iv_cost_r
                            else:
                                p1_unacc_cnt += 1
                                p1_unacc_drop_pct += drop_pct
                        plateau_anchor = curr
                        plateau_points = [curr]
                    elif (curr["r"] - plateau_anchor["r"]) >= QUOTA_DELTA_MIN:
                        # Server rebound lifted quota above the previous dip anchor: lift anchor up
                        plateau_anchor = curr
                        plateau_points = [curr]
                    else:
                        plateau_points.append(curr)
            if win["reset_after"] is not None:
                if include_intervals:
                    intervals.append(dict(win["reset_after"]))
                else:
                    p1_reset_cnt += 1

        # Pass 2: Annotate anchor states per snapshot & build idle-bracketed calibration episodes
        episodes: list[dict[str, Any]] = []
        pt_anchor_by_id: dict[int, str] = {}
        pt_win_cost_by_id: dict[int, float] = {}
        cost_curve_raw: list[tuple[float, float, int]] = []

        for w_idx, win in enumerate(windows):
            w_pts = [wp for wp in win["pts"] if id(wp) not in idle_jitter_ids]
            if not w_pts:
                if win["reset_after"] is not None:
                    episodes.append(dict(win["reset_after"]))
                continue
            has_following_reset = win["reset_after"] is not None
            ann: list[dict[str, Any]] = []

            for i_pt, wp in enumerate(w_pts):
                if wp.get("is_reset_origin"):
                    a_entry = {
                        "pt": wp,
                        "anchor": "reset",
                        "is_clean": True,
                        "in_flight": False,
                        "idle_before": None,
                        "idle_after": None,
                    }
                else:
                    is_q, in_fl, idle_b, idle_a = _s_quiet(wp["ts"])
                    if i_pt == 0 and w_idx > 0 and wp["r"] >= 0.9995 and not in_fl:
                        anchor_kind = "reset"
                        is_clean = True
                    elif is_q:
                        # Check for double-confirmed flat plateau inside this window with zero calls
                        confirmed = False
                        for k_prev in range(len(ann) - 1, -1, -1):
                            prev_a = ann[k_prev]
                            prev_p = prev_a["pt"]
                            if id(prev_p) in idle_jitter_ids:
                                continue
                            if abs(prev_p["r"] - wp["r"]) >= QUOTA_DELTA_MIN:
                                break
                            if prev_a["in_flight"] or _s_has(prev_p["ts"], wp["ts"]):
                                break
                            if (wp["ts"] - prev_p["ts"]) >= QUOTA_SETTLE_CONFIRM_SEC:
                                confirmed = True
                                break
                        anchor_kind = "confirmed" if confirmed else "quiet"
                        is_clean = True
                    else:
                        anchor_kind = "active"
                        is_clean = False
                    a_entry = {
                        "pt": wp,
                        "anchor": anchor_kind,
                        "is_clean": is_clean,
                        "in_flight": in_fl,
                        "idle_before": round(idle_b) if idle_b is not None else None,
                        "idle_after": round(idle_a) if idle_a is not None else None,
                    }
                ann.append(a_entry)
                pt_anchor_by_id[id(wp)] = a_entry["anchor"]

            # Build window-local cumulative equivalent cost curve (resets to $0 at each quota window!)
            seg_start_ts = w_pts[0]["ts"]
            seg_end_ts = win["reset_ts_after"] if (has_following_reset and win["reset_ts_after"] is not None) else w_pts[-1]["ts"]
            if not has_following_reset and w_idx == len(windows) - 1:
                if s_ts_arr and s_ts_arr[-1] > seg_end_ts:
                    seg_end_ts = s_ts_arr[-1]
            seg_end_ts = max(seg_end_ts, w_pts[-1]["ts"])
            lo_seg, hi_seg = _s_range(seg_start_ts, seg_end_ts)
            base_cost = s_pref_cost[lo_seg] if hi_seg > lo_seg else 0.0
            seg_cum = 0.0
            seg_last_t = seg_start_ts
            cc_append = cost_curve_raw.append
            # Emit bounded cumulative points per window while preserving idle >=120s plateaus and exact endpoints
            win_n_recs = hi_seg - lo_seg
            cc_min_dt = max(5.0, (seg_end_ts - seg_start_ts) / 400.0) if win_n_recs > 400 else 0.0
            cc_last_emitted_t = seg_start_ts
            cc_append((seg_start_ts, 0.0, w_idx))
            for idx_seg in range(lo_seg, hi_seg):
                r_ts = s_start_ts[idx_seg]
                c_start = r_ts if r_ts > seg_start_ts else seg_start_ts
                c_end = s_ts_arr[idx_seg]
                has_gap = (c_start - seg_last_t) >= 120.0
                if has_gap:
                    if seg_last_t > cc_last_emitted_t:
                        cc_append((seg_last_t, seg_cum, w_idx))
                    cc_append((c_start, seg_cum, w_idx))
                    cc_last_emitted_t = c_start
                seg_cum += s_costs[idx_seg]
                if (
                    cc_min_dt <= 0.0
                    or has_gap
                    or idx_seg == lo_seg
                    or idx_seg == hi_seg - 1
                    or (c_end - cc_last_emitted_t) >= cc_min_dt
                ):
                    cc_append((c_end, seg_cum, w_idx))
                    cc_last_emitted_t = c_end
                seg_last_t = c_end
            if seg_end_ts > cc_last_emitted_t + 1.0:
                cc_append((seg_end_ts, seg_cum, w_idx))

            # O(log N) exact window-local cost per snapshot via prefix sums (matches _s_range +1e-6 boundary!)
            for wp in w_pts:
                if wp.get("is_reset_origin") or hi_seg <= lo_seg:
                    pt_win_cost_by_id[id(wp)] = 0.0
                    continue
                pos = bisect_left(s_ts_arr, wp["ts"] + 1e-6, lo_seg, hi_seg)
                pt_win_cost_by_id[id(wp)] = round(s_pref_cost[pos] - base_cost, 4) if pos > lo_seg else 0.0

            def _emit_episode(
                start_idx: int,
                end_idx: int,
                right_anchor_eff: str,
                right_clean_eff: bool,
                is_open_tail: bool,
                confirm_span_sec: int | None = None,
            ) -> bool:
                start_a = ann[start_idx]
                end_a = ann[end_idx]
                sp = start_a["pt"]
                ep = end_a["pt"]
                drop_frac_ep = sp["r"] - ep["r"]
                if drop_frac_ep < QUOTA_DELTA_MIN or ep["ts"] <= sp["ts"]:
                    return False
                drop_pct_ep = round(drop_frac_ep * 100, 2)
                ep_recs = _s_slice(sp["ts"], ep["ts"])
                ep_summary = _summarize_interval_records(ep_recs, local_device_id, drop_pct_ep, device_names=dev_name_map)
                # Walk every raw snapshot transition inside this episode (including transient server rebounds)
                subs: list[dict[str, Any]] = []
                sub_anchor = sp
                sub_plateau = [sp]

                def _append_sub(sub_cur: dict[str, Any], delta_r: float) -> None:
                    sub_lo, sub_hi, sub_req, sub_tok, _sub_out, sub_cost_raw, sub_ck = _s_fast_totals(sub_anchor["ts"], sub_cur["ts"])
                    sub_disp_start = sub_anchor
                    if sub_req > 0 and len(sub_plateau) > 1:
                        first_call_ts = min(s_start_ts[sub_lo:sub_hi])
                        for pp in sub_plateau:
                            if pp["ts"] < first_call_ts:
                                sub_disp_start = pp
                            else:
                                break
                    elif sub_req == 0 and len(sub_plateau) > 1:
                        sub_disp_start = sub_plateau[-1]
                    sub_cost_r = round(sub_cost_raw, 4) if sub_req > 0 else 0.0
                    if delta_r <= 0:
                        sub_drop = round((-delta_r) * 100, 2) + 0.0
                        sub_cpp = round(sub_cost_raw / sub_drop, 4) if (sub_drop > 0 and sub_req > 0 and sub_ck == sub_req) else None
                        subs.append(
                            {
                                "kind": "drop",
                                "start_ts": round(sub_disp_start["ts"], 3),
                                "end_ts": round(sub_cur["ts"], 3),
                                "start_iso": sub_disp_start["iso"],
                                "end_iso": sub_cur["iso"],
                                "from_pct": round(sub_anchor["r"] * 100, 1),
                                "to_pct": round(sub_cur["r"] * 100, 1),
                                "from_pct_exact": round(sub_anchor["r"] * 100, 2),
                                "to_pct_exact": round(sub_cur["r"] * 100, 2),
                                "drop_pct": sub_drop,
                                "requests": sub_req,
                                "tokens": sub_tok,
                                "cost": sub_cost_r,
                                "cost_per_pct": sub_cpp,
                                "status": "matched" if sub_req > 0 else "unaccounted",
                                "sampled_by": sub_cur["device_name"],
                            }
                        )
                    else:
                        sub_gain = round(delta_r * 100, 2) + 0.0
                        subs.append(
                            {
                                "kind": "rebound",
                                "start_ts": round(sub_disp_start["ts"], 3),
                                "end_ts": round(sub_cur["ts"], 3),
                                "start_iso": sub_disp_start["iso"],
                                "end_iso": sub_cur["iso"],
                                "from_pct": round(sub_anchor["r"] * 100, 1),
                                "to_pct": round(sub_cur["r"] * 100, 1),
                                "from_pct_exact": round(sub_anchor["r"] * 100, 2),
                                "to_pct_exact": round(sub_cur["r"] * 100, 2),
                                "drop_pct": (-sub_gain) if sub_gain > 0 else 0.0,
                                "requests": sub_req,
                                "tokens": sub_tok,
                                "cost": sub_cost_r,
                                "cost_per_pct": None,
                                "status": "rebound",
                                "sampled_by": sub_cur["device_name"],
                            }
                        )

                for k_sub in range(start_idx + 1, end_idx + 1):
                    sub_cur = ann[k_sub]["pt"]
                    delta_r = sub_cur["r"] - sub_anchor["r"]
                    if abs(delta_r) < QUOTA_DELTA_MIN:
                        # Do not push `ep` itself onto sub_plateau, preventing 0-second tail rows (start_ts == end_ts)
                        if k_sub < end_idx:
                            sub_plateau.append(sub_cur)
                        continue
                    _append_sub(sub_cur, delta_r)
                    sub_anchor = sub_cur
                    sub_plateau = [sub_cur]

                # Flush any trailing <0.05% residual drop or trailing calls up to `ep`
                # so the expanded sub_intervals always sum cleanly to the parent episode row.
                if sub_anchor["ts"] < ep["ts"]:
                    rem_delta = ep["r"] - sub_anchor["r"]
                    has_tail_recs = _s_has(sub_anchor["ts"], ep["ts"])
                    if rem_delta < 0 and abs(rem_delta) < QUOTA_DELTA_MIN and not has_tail_recs:
                        # Only fold into the IMMEDIATELY preceding drop row (never cross an intervening rebound!)
                        last_drop_sub = subs[-1] if (subs and subs[-1].get("kind") == "drop") else None
                        if last_drop_sub is not None:
                            new_drop = round(last_drop_sub["drop_pct"] + (-rem_delta) * 100, 2) + 0.0
                            last_drop_sub["end_ts"] = round(ep["ts"], 3)
                            last_drop_sub["end_iso"] = ep["iso"]
                            last_drop_sub["to_pct"] = round(ep["r"] * 100, 1)
                            last_drop_sub["to_pct_exact"] = round(ep["r"] * 100, 2)
                            last_drop_sub["drop_pct"] = new_drop
                            if last_drop_sub.get("cost_per_pct") is not None and new_drop > 0 and last_drop_sub.get("cost", 0) > 0:
                                last_drop_sub["cost_per_pct"] = round(last_drop_sub["cost"] / new_drop, 4)
                        elif abs(rem_delta) >= 1e-6:
                            _append_sub(ep, rem_delta)
                            if subs and ep_summary["requests"] > 0 and subs[-1].get("status") == "unaccounted":
                                subs[-1]["status"] = "matched"
                    elif abs(rem_delta) >= 1e-6 or has_tail_recs:
                        _append_sub(ep, rem_delta)

                sub_total = len(subs)
                if len(subs) > 60:
                    subs = subs[-60:]
                left_clean = bool(start_a["is_clean"])
                if ep_summary["requests"] == 0:
                    if left_clean and right_clean_eff:
                        cal_grade = "unaccounted"
                        ep_summary["status"] = "unaccounted"
                    elif is_open_tail and not has_following_reset:
                        cal_grade = "active"
                    elif not left_clean and not right_clean_eff:
                        cal_grade = "partial"
                    else:
                        cal_grade = "unaccounted"
                        ep_summary["status"] = "unaccounted"
                elif is_open_tail:
                    cal_grade = "partial" if has_following_reset else "active"
                elif left_clean and right_clean_eff:
                    if right_anchor_eff == "confirmed" and start_a["anchor"] in ("confirmed", "reset"):
                        cal_grade = "confirmed"
                    else:
                        cal_grade = "calibrated"
                else:
                    cal_grade = "partial"

                episodes.append(
                    {
                        "kind": "drop",
                        "start_ts": round(sp["ts"], 3),
                        "end_ts": round(ep["ts"], 3),
                        "start_iso": sp["iso"],
                        "end_iso": ep["iso"],
                        "from_pct": round(sp["r"] * 100, 1),
                        "to_pct": round(ep["r"] * 100, 1),
                        "from_pct_exact": round(sp["r"] * 100, 2),
                        "to_pct_exact": round(ep["r"] * 100, 2),
                        "drop_pct": drop_pct_ep,
                        "calibration": cal_grade,
                        "left_anchor": start_a["anchor"],
                        "right_anchor": right_anchor_eff,
                        "left_idle_sec": start_a["idle_before"],
                        "right_idle_sec": end_a["idle_before"],
                        "confirm_span_sec": confirm_span_sec,
                        "small_drop": drop_pct_ep < 0.5,
                        "sub_count": sub_total,
                        "sub_intervals": subs,
                        "pending_peers": _pending_peers_at(ep["ts"]),
                        "sampled_by": ep["device_name"],
                        **ep_summary,
                    }
                )
                return True

            # Group snapshots inside window W into bracketed episodes
            ep_start_idx = 0
            i_cur = 1
            while i_cur < len(ann):
                start_a = ann[ep_start_idx]
                cur_a = ann[i_cur]
                drop_frac_w = start_a["pt"]["r"] - cur_a["pt"]["r"]
                if drop_frac_w < QUOTA_DELTA_MIN:
                    # Slide anchor forward across zero-call clean plateaus, OR recover upward if
                    # `ep_start_idx` was pinned at a transient zero-call dip while a later clean
                    # snapshot rebounded strictly higher.
                    if cur_a["is_clean"]:
                        if not _s_has(start_a["pt"]["ts"], cur_a["pt"]["ts"]):
                            ep_start_idx = i_cur
                        elif (
                            (cur_a["pt"]["r"] - start_a["pt"]["r"]) >= QUOTA_DELTA_MIN
                            and episodes
                            and episodes[-1].get("kind") == "drop"
                            and episodes[-1].get("calibration") == "unaccounted"
                            and abs(float(episodes[-1].get("end_ts") or 0) - start_a["pt"]["ts"]) <= 1.0
                        ):
                            ep_start_idx = i_cur
                    i_cur += 1
                    continue

                if cur_a["is_clean"]:
                    # Inspect the contiguous zero-call clean run starting at i_cur to absorb
                    # server-side idle replica jitter / lease refunds while preserving any genuine
                    # later unaccounted drop (including drops that happen after a lease refund raised
                    # the plateau above `r0`).
                    run_end = i_cur
                    j_peek = i_cur + 1
                    while j_peek < len(ann):
                        pk = ann[j_peek]
                        if pk["in_flight"] or not pk["is_clean"] or _s_has(cur_a["pt"]["ts"], pk["pt"]["ts"]):
                            break
                        run_end = j_peek
                        j_peek += 1

                    r0 = cur_a["pt"]["r"]
                    peak_r = r0
                    plateau_last = i_cur
                    for k_run in range(i_cur, run_end + 1):
                        rk = ann[k_run]["pt"]["r"]
                        if rk > peak_r:
                            peak_r = rk
                        if (r0 - rk) >= QUOTA_DELTA_MIN or (peak_r - rk) >= QUOTA_DELTA_MIN:
                            rebounds_to_peak = any(
                                (peak_r - ann[m_run]["pt"]["r"]) < QUOTA_DELTA_MIN
                                for m_run in range(k_run + 1, run_end + 1)
                            )
                            if not rebounds_to_peak:
                                break
                        else:
                            plateau_last = k_run
                    target_r = ann[plateau_last]["pt"]["r"]
                    settle_idx = plateau_last
                    for k_run in range(i_cur, plateau_last + 1):
                        if abs(ann[k_run]["pt"]["r"] - target_r) < QUOTA_DELTA_MIN:
                            settle_idx = k_run
                            break

                    settle_a = ann[settle_idx]
                    right_anchor_eff = settle_a["anchor"]
                    confirm_span: int | None = None
                    for k_run in range(settle_idx + 1, plateau_last + 1):
                        pk = ann[k_run]
                        if abs(pk["pt"]["r"] - target_r) >= QUOTA_DELTA_MIN:
                            continue
                        span_s = round(pk["pt"]["ts"] - settle_a["pt"]["ts"])
                        if pk["anchor"] == "confirmed" or span_s >= QUOTA_SETTLE_CONFIRM_SEC:
                            right_anchor_eff = "confirmed"
                            if confirm_span is None:
                                confirm_span = span_s

                    emitted = _emit_episode(
                        ep_start_idx,
                        settle_idx,
                        right_anchor_eff=right_anchor_eff,
                        right_clean_eff=True,
                        is_open_tail=False,
                        confirm_span_sec=confirm_span,
                    )
                    # If a lease refund pushed `target_r >= start_a.r` so no net drop was emitted,
                    # preserve `ep_start_idx` whenever real calls occurred in `(start_a, plateau_last]`
                    # so those calls carry forward into the next drop instead of being silently erased.
                    if emitted or not _s_has(start_a["pt"]["ts"], ann[plateau_last]["pt"]["ts"]):
                        ep_start_idx = plateau_last
                    i_cur = plateau_last + 1
                else:
                    i_cur += 1

            # Flush any trailing unsettled/open drop in this window
            if ep_start_idx < len(ann) - 1:
                start_a = ann[ep_start_idx]
                last_a = ann[-1]
                if start_a["pt"]["r"] - last_a["pt"]["r"] >= QUOTA_DELTA_MIN:
                    _emit_episode(
                        ep_start_idx,
                        len(ann) - 1,
                        right_anchor_eff=last_a["anchor"],
                        right_clean_eff=bool(last_a["is_clean"]),
                        is_open_tail=not bool(last_a["is_clean"]),
                    )

            if win["reset_after"] is not None:
                episodes.append(dict(win["reset_after"]))

        # Compute global quiet spans (>= settle_sec without any family call) inside denoised [t_min_s, t_max_s]
        quiet_spans: list[list[int]] = []
        t_min_s = clean_all_pts[0]["ts"] if clean_all_pts else pts[0]["ts"]
        t_max_s = clean_all_pts[-1]["ts"] if clean_all_pts else pts[-1]["ts"]
        if t_max_s > t_min_s:
            f_recs, f_eff = s_recs, s_ts_arr
            # Find busy intervals overlapping [t_min_s - eff_settle_sec, t_max_s]
            busy: list[tuple[float, float]] = []
            lo_q = bisect_left(f_eff, t_min_s - eff_settle_sec)
            for idx_q in range(lo_q, len(f_recs)):
                st_q = s_start_ts[idx_q]
                en_q = f_eff[idx_q]
                if st_q > t_max_s:
                    # Keep checking only if earlier start could exist? f_eff is sorted by end, so st_q might dip slightly; check bound
                    if en_q > t_max_s + 3600:
                        break
                    continue
                if en_q < t_min_s - eff_settle_sec:
                    continue
                busy.append((st_q, en_q))
            busy.sort(key=lambda x: x[0])
            merged_busy: list[list[float]] = []
            for bs, be in busy:
                if merged_busy and bs <= merged_busy[-1][1]:
                    if be > merged_busy[-1][1]:
                        merged_busy[-1][1] = be
                else:
                    merged_busy.append([bs, be])
            if not merged_busy:
                prev_idx_0 = bisect_left(f_eff, t_min_s - eff_settle_sec) - 1
                true_gap_start = f_eff[prev_idx_0] if prev_idx_0 >= 0 else (t_min_s - eff_settle_sec)
                if (t_max_s - true_gap_start) >= eff_settle_sec:
                    qs = max(t_min_s, true_gap_start)
                    if t_max_s > qs:
                        quiet_spans.append([round(qs * 1000), round(t_max_s * 1000)])
            else:
                # Leading quiet before first busy call
                first_bs = merged_busy[0][0]
                if first_bs > t_min_s:
                    # Check true idle duration before first_bs using preceding call
                    prev_idx_0 = bisect_left(f_eff, t_min_s - eff_settle_sec) - 1
                    true_gap_start = f_eff[prev_idx_0] if prev_idx_0 >= 0 else (t_min_s - eff_settle_sec)
                    if (first_bs - true_gap_start) >= eff_settle_sec:
                        qs = max(t_min_s, true_gap_start)
                        qe = min(t_max_s, first_bs)
                        if qe > qs:
                            quiet_spans.append([round(qs * 1000), round(qe * 1000)])
                # Interior gaps between busy intervals
                for bi in range(1, len(merged_busy)):
                    gap_s = merged_busy[bi - 1][1]
                    gap_e = merged_busy[bi][0]
                    if (gap_e - gap_s) >= eff_settle_sec:
                        qs = max(t_min_s, gap_s)
                        qe = min(t_max_s, gap_e)
                        if qe > qs:
                            quiet_spans.append([round(qs * 1000), round(qe * 1000)])
                # Trailing quiet after last busy call
                last_be = merged_busy[-1][1]
                if (t_max_s - last_be) >= eff_settle_sec:
                    qs = max(t_min_s, last_be)
                    if t_max_s > qs:
                        quiet_spans.append([round(qs * 1000), round(t_max_s * 1000)])
            if len(quiet_spans) > 80:
                quiet_spans = quiet_spans[-80:]

        # Open tail since last quota change (uses denoised clean_all_pts[-1] so current_pct matches points[-1])
        last_pt = clean_all_pts[-1] if clean_all_pts else pts[-1]
        tail_recs = _s_slice(last_change_pt["ts"], time.time() + 60.0)
        tail_summary = _summarize_interval_records(tail_recs, local_device_id, 0.0, device_names=dev_name_map) if tail_recs else {
            "requests": 0,
            "tokens": 0,
            "cost": 0.0,
            "devices": [],
            "models": [],
        }

        if include_intervals:
            drop_intervals = [iv for iv in intervals if iv["kind"] == "drop"]
            matched_drops = [iv for iv in drop_intervals if iv["status"] == "matched"]
            unaccounted_drops = [iv for iv in drop_intervals if iv["status"] == "unaccounted"]
            reset_events = [iv for iv in intervals if iv["kind"] == "reset"]
            interval_count = len(drop_intervals)
            matched_count = len(matched_drops)
            unaccounted_count = len(unaccounted_drops)
            reset_count = len(reset_events)
            total_drop_pct = round(sum(iv["drop_pct"] for iv in drop_intervals), 2)
            matched_drop_pct = round(sum(iv["drop_pct"] for iv in matched_drops), 2)
            priced_matched_drops = [iv for iv in matched_drops if iv["requests"] > 0 and iv.get("cost_known", 0) == iv["requests"]]
            priced_drop_pct = round(sum(iv["drop_pct"] for iv in priced_matched_drops), 2)
            unaccounted_drop_pct = round(sum(iv["drop_pct"] for iv in unaccounted_drops), 2)
            rec_requests = sum(iv["requests"] for iv in matched_drops)
            rec_tokens = sum(iv["tokens"] for iv in matched_drops)
            rec_output = sum(iv["output"] for iv in matched_drops)
            rec_cost = round(sum(iv["cost"] for iv in matched_drops), 4)
            rec_priced_cost = round(sum(iv["cost"] for iv in priced_matched_drops), 4)
        else:
            interval_count = p1_drop_cnt
            matched_count = p1_matched_cnt
            unaccounted_count = p1_unacc_cnt
            reset_count = p1_reset_cnt
            total_drop_pct = round(p1_total_drop_pct, 2)
            matched_drop_pct = round(p1_matched_drop_pct, 2)
            priced_drop_pct = round(p1_priced_drop_pct, 2)
            unaccounted_drop_pct = round(p1_unacc_drop_pct, 2)
            rec_requests = p1_rec_reqs
            rec_tokens = p1_rec_toks
            rec_output = p1_rec_out
            rec_cost = round(p1_rec_cost, 4)
            rec_priced_cost = round(p1_rec_priced_cost, 4)
        total_unaccounted += unaccounted_count
        avg_cost_per_pct = round(rec_priced_cost / priced_drop_pct, 4) if (priced_drop_pct > 0 and rec_priced_cost > 0) else None
        avg_tokens_per_pct = round(rec_tokens / matched_drop_pct) if (matched_drop_pct > 0 and rec_tokens > 0) else None
        avg_output_per_pct = round(rec_output / matched_drop_pct) if (matched_drop_pct > 0 and rec_output > 0) else None

        # Calibration summary across idle-bracketed episodes (unified source of truth for UI/CLI KPIs)
        ep_drops = [ep for ep in episodes if ep["kind"] == "drop"]
        cal_eps = [ep for ep in ep_drops if ep["calibration"] in ("confirmed", "calibrated")]
        cal_confirmed = [ep for ep in cal_eps if ep["calibration"] == "confirmed"]
        cal_partial = [ep for ep in ep_drops if ep["calibration"] == "partial"]
        cal_active = [ep for ep in ep_drops if ep["calibration"] == "active"]
        cal_unacc = [ep for ep in ep_drops if ep["calibration"] == "unaccounted"]
        total_unaccounted_episodes += len(cal_unacc)

        ep_matched = [ep for ep in ep_drops if ep["calibration"] != "unaccounted" and ep["requests"] > 0]
        ep_priced = [ep for ep in ep_matched if ep.get("cost_known", 0) == ep["requests"]]
        ep_total_drop_pct = round(sum(ep["drop_pct"] for ep in ep_drops), 2)
        ep_matched_drop_pct = round(sum(ep["drop_pct"] for ep in ep_matched), 2)
        ep_priced_drop_pct = round(sum(ep["drop_pct"] for ep in ep_priced), 2)
        ep_unaccounted_drop_pct = round(sum(ep["drop_pct"] for ep in cal_unacc), 2)
        ep_total_reqs = sum(ep["requests"] for ep in ep_matched)
        ep_total_tokens = sum(ep["tokens"] for ep in ep_matched)
        ep_total_output = sum(ep["output"] for ep in ep_matched)
        ep_total_cost = round(sum(ep["cost"] for ep in ep_matched), 4)
        ep_priced_cost = round(sum(ep["cost"] for ep in ep_priced), 4)
        prov_avg_cpp = round(ep_priced_cost / ep_priced_drop_pct, 4) if (ep_priced_drop_pct > 0 and ep_priced_cost > 0) else None
        prov_avg_tpp = round(ep_total_tokens / ep_matched_drop_pct) if (ep_matched_drop_pct > 0 and ep_total_tokens > 0) else None

        cal_priced = [ep for ep in cal_eps if ep["requests"] > 0 and ep.get("cost_known", 0) == ep["requests"]]
        cal_drop_pct = round(sum(ep["drop_pct"] for ep in cal_eps), 2)
        cal_priced_drop_pct = round(sum(ep["drop_pct"] for ep in cal_priced), 2)
        cal_cost = round(sum(ep["cost"] for ep in cal_priced), 4)
        cal_reqs = sum(ep["requests"] for ep in cal_eps)
        cal_tokens = sum(ep["tokens"] for ep in cal_eps)
        cal_avg_cpp = round(cal_cost / cal_priced_drop_pct, 4) if (cal_priced_drop_pct > 0 and cal_cost > 0) else None
        cal_avg_tpp = round(cal_tokens / cal_drop_pct) if (cal_drop_pct > 0 and cal_tokens > 0) else None
        range_vals = [
            float(ep["cost_per_pct"])
            for ep in cal_priced
            if ep["drop_pct"] >= 0.5 and ep.get("cost_per_pct") is not None
        ]
        cal_mode = (
            "calibrated"
            if (cal_avg_cpp is not None or cal_avg_tpp is not None)
            else (
                "provisional"
                if (prov_avg_cpp is not None or avg_cost_per_pct is not None or prov_avg_tpp is not None)
                else "empty"
            )
        )

        # Compact timeline points including synthetic 100% reset origins (excluding zero-call in-place idle jitter dips)
        # Collapse redundant flat interior plateau points (same r, same win_cost, same anchor) so
        # idle series like claude_gpt:5h/weekly don't serialize 370+ identical 100% points.
        raw_chart_pts = [wp for win in windows for wp in win["pts"] if id(wp) not in idle_jitter_ids]
        chart_pts_src: list[dict[str, Any]] = []
        n_raw_cp = len(raw_chart_pts)
        for ci, cp in enumerate(raw_chart_pts):
            if ci == 0 or ci == n_raw_cp - 1 or cp.get("is_reset_origin") or cp.get("is_window_start"):
                chart_pts_src.append(cp)
                continue
            prev_cp = raw_chart_pts[ci - 1]
            next_cp = raw_chart_pts[ci + 1]
            anc_c = pt_anchor_by_id.get(id(cp), "active")
            anc_p = pt_anchor_by_id.get(id(prev_cp), "active")
            anc_n = pt_anchor_by_id.get(id(next_cp), "active")
            cost_c = pt_win_cost_by_id.get(id(cp), 0.0)
            cost_p = pt_win_cost_by_id.get(id(prev_cp), 0.0)
            cost_n = pt_win_cost_by_id.get(id(next_cp), 0.0)
            is_flat_mid = (
                abs(cp["r"] - prev_cp["r"]) < 1e-6
                and abs(next_cp["r"] - cp["r"]) < 1e-6
                and abs(cost_c - cost_p) < 1e-4
                and abs(cost_n - cost_c) < 1e-4
                and anc_c == anc_p == anc_n
                and not next_cp.get("is_reset_origin")
                and not next_cp.get("is_window_start")
            )
            if is_flat_mid:
                continue
            chart_pts_src.append(cp)
        if len(chart_pts_src) > 300:
            step = max(1, len(chart_pts_src) // 260)
            sampled_pts: list[dict[str, Any]] = []
            for i, p in enumerate(chart_pts_src):
                anc = pt_anchor_by_id.get(id(p), "active")
                if (
                    i == 0
                    or i == len(chart_pts_src) - 1
                    or p.get("is_window_start")
                    or abs(p["r"] - chart_pts_src[i - 1]["r"]) >= QUOTA_DELTA_MIN
                    or anc in ("confirmed", "quiet", "reset")
                    or i % step == 0
                ):
                    sampled_pts.append(p)
            chart_pts = sampled_pts[-300:]
        else:
            chart_pts = chart_pts_src

        # Clip cost_curve & quiet_spans to chart_pts's visible start when >300 points truncated older history
        chart_min_ms = round(chart_pts[0]["ts"] * 1000) if chart_pts else 0
        if chart_min_ms > 0 and cost_curve_raw and round(cost_curve_raw[0][0] * 1000) < chart_min_ms:
            clipped_cost_curve: list[Any] = []
            prev_before: Any = None
            chart_min_s = chart_min_ms / 1000.0
            for pt_c in cost_curve_raw:
                if pt_c[0] < chart_min_s and round(pt_c[0] * 1000) < chart_min_ms:
                    prev_before = pt_c
                else:
                    if not clipped_cost_curve and prev_before is not None:
                        pt_ms = round(pt_c[0] * 1000)
                        prev_ms = round(prev_before[0] * 1000)
                        if pt_ms > chart_min_ms and prev_before[2] == pt_c[2]:
                            span_ms = pt_ms - prev_ms
                            ratio = (chart_min_ms - prev_ms) / span_ms if span_ms > 0 else 0.0
                            p_val = round(prev_before[1], 4)
                            c_val_r = round(pt_c[1], 4)
                            interp_val = round(p_val + (c_val_r - p_val) * ratio, 4)
                            clipped_cost_curve.append((chart_min_s, interp_val, pt_c[2]))
                    clipped_cost_curve.append(pt_c)
            if not clipped_cost_curve and prev_before is not None:
                clipped_cost_curve.append((chart_min_s, round(prev_before[1], 4), prev_before[2]))
            # Drop single-point orphan from a previous window when truncation lands exactly on a reset boundary
            while (
                len(clipped_cost_curve) >= 2
                and round(clipped_cost_curve[0][0] * 1000) == round(clipped_cost_curve[1][0] * 1000)
                and clipped_cost_curve[0][2] != clipped_cost_curve[1][2]
            ):
                clipped_cost_curve.pop(0)
        else:
            clipped_cost_curve = cost_curve_raw
        ds_curve = _downsample_cost_curve(clipped_cost_curve, max_points=260)
        cost_curve = [[round(pt[0] * 1000), round(pt[1], 4), pt[2]] for pt in ds_curve]

        if chart_min_ms > 0 and quiet_spans:
            quiet_spans = [
                [max(qs_s, chart_min_ms), qs_e]
                for qs_s, qs_e in quiet_spans
                if qs_e > chart_min_ms
            ]

        # Keep full sub_intervals for the most recent 15 episodes; cap older historical episodes
        # to at most 12 sub_intervals so reconciliation payload stays bounded over weeks of usage.
        recent_eps_rev = list(reversed(episodes[-120:]))
        for ep_i, ep_obj in enumerate(recent_eps_rev):
            subs_e = ep_obj.get("sub_intervals")
            if isinstance(subs_e, list):
                cap = 40 if ep_i < 15 else 12
                if len(subs_e) > cap:
                    ep_obj["sub_intervals"] = subs_e[-cap:]

        series_entry: dict[str, Any] = {
            "key": bk,
            "group_key": g_key,
            "group_name": meta["group_name"],
            "window": meta["window"],
            "settle_sec": eff_settle_sec,
            "snapshot_count": len(pts),
            "current_pct": round(last_pt["r"] * 100, 1),
            "current_reset_time": last_pt["rt"],
            "last_ts": round(last_pt["ts"], 3),
            "last_iso": last_pt["iso"],
            "interval_count": interval_count,
            "matched_count": matched_count,
            "unaccounted_count": unaccounted_count,
            "reset_count": reset_count,
            "total_drop_pct": total_drop_pct,
            "matched_drop_pct": matched_drop_pct,
            "unaccounted_drop_pct": unaccounted_drop_pct,
            "reconciled_requests": rec_requests,
            "reconciled_tokens": rec_tokens,
            "reconciled_output": rec_output,
            "reconciled_cost": rec_cost,
            "avg_cost_per_pct": avg_cost_per_pct,
            "est_full_window_cost": round(avg_cost_per_pct * 100, 2) if avg_cost_per_pct is not None else None,
            "avg_tokens_per_pct": avg_tokens_per_pct,
            "est_full_window_tokens": round(avg_tokens_per_pct * 100) if avg_tokens_per_pct is not None else None,
            "avg_output_per_pct": avg_output_per_pct,
            "calibration_summary": {
                "settle_sec": eff_settle_sec,
                "mode": cal_mode,
                "episode_count": len(ep_drops),
                "calibrated_count": len(cal_eps),
                "confirmed_count": len(cal_confirmed),
                "partial_count": len(cal_partial),
                "active_count": len(cal_active),
                "unaccounted_count": len(cal_unacc),
                "total_drop_pct": ep_total_drop_pct,
                "matched_drop_pct": ep_matched_drop_pct,
                "unaccounted_drop_pct": ep_unaccounted_drop_pct,
                "total_requests": ep_total_reqs,
                "total_tokens": ep_total_tokens,
                "total_output": ep_total_output,
                "total_cost": ep_total_cost,
                "provisional_avg_cost_per_pct": prov_avg_cpp,
                "provisional_est_full_window_cost": round(prov_avg_cpp * 100, 2) if prov_avg_cpp is not None else None,
                "provisional_avg_tokens_per_pct": prov_avg_tpp,
                "calibrated_drop_pct": cal_drop_pct,
                "calibrated_priced_drop_pct": cal_priced_drop_pct,
                "calibrated_cost": cal_cost,
                "calibrated_requests": cal_reqs,
                "calibrated_tokens": cal_tokens,
                "calibrated_avg_cost_per_pct": cal_avg_cpp,
                "calibrated_est_full_window_cost": round(cal_avg_cpp * 100, 2) if cal_avg_cpp is not None else None,
                "calibrated_avg_tokens_per_pct": cal_avg_tpp,
                "cost_per_pct_min": round(min(range_vals), 4) if len(range_vals) >= 2 else None,
                "cost_per_pct_max": round(max(range_vals), 4) if len(range_vals) >= 2 else None,
                "range_sample_count": len(range_vals),
            },
            "since_last_change": {
                "since_ts": round(last_change_pt["ts"], 3),
                "since_iso": last_change_pt["iso"],
                "requests": tail_summary["requests"],
                "tokens": tail_summary["tokens"],
                "cost": tail_summary["cost"],
                "devices": tail_summary["devices"],
            },
            "points": [
                [
                    round(p["ts"] * 1000),
                    round(p["r"] * 100, 2),
                    p["device_name"],
                    pt_anchor_by_id.get(id(p), "active"),
                    pt_win_cost_by_id.get(id(p), 0.0),
                ]
                for p in chart_pts
            ],
            "reset_ts_ms": [round(p["ts"] * 1000) for p in chart_pts if p.get("is_window_start")],
            "cost_curve": cost_curve,
            "window_starts": [round(win["pts"][0]["r"] * 100, 2) for win in windows],
            "quiet_spans": quiet_spans,
            "episodes": recent_eps_rev,
        }
        if include_intervals:
            series_entry["intervals"] = list(reversed(intervals[-120:]))
        series_out.append(series_entry)

    return {
        "settle_sec": eff_settle_sec,
        "snapshots_total": len(merged_snaps),
        "local_snapshots": len(local_quota_history),
        "peer_snapshots": len(peer_quota_history),
        "unaccounted_total": total_unaccounted,
        "unaccounted_episodes_total": total_unaccounted_episodes,
        "series": series_out,
    }


def _serialize_records_compact(
    sig: list[int], agent: str, kind: str, conversation: str, records: list[dict[str, Any]]
) -> dict[str, Any]:
    rows = [
        [
            round(r["ts"], 3),
            r["step"],
            r["model"],
            r["raw_model"],
            r["input"],
            r["output"],
            r["cache_read"],
            r["cache_write"],
            r["ttft_ms"],
            r["duration_ms"],
            round(r["speed"], 2) if r["speed"] else 0,
            r.get("response", ""),
            1 if r.get("speed_e2e") else 0,
            r.get("thinking_tokens", 0),
            r.get("answer_tokens", 0),
            r.get("speed_output", 0),
            r.get("speed_kind", ""),
        ]
        for r in records
    ]
    return {"s": sig, "a": agent, "k": kind, "c": conversation, "r": rows}


def _deserialize_entry_compact(entry: dict[str, Any]) -> tuple[list[int], list[dict[str, Any]]] | None:
    sig = entry.get("s")
    rows = entry.get("r")
    agent = entry.get("a")
    kind = entry.get("k")
    conversation = entry.get("c")
    if not isinstance(sig, list) or len(sig) != 6 or not isinstance(rows, list) or not isinstance(agent, str):
        return None
    intern = sys.intern
    if type(agent) is str:
        agent = intern(agent)
        entry["a"] = agent
    if type(kind) is str:
        kind = intern(kind)
        entry["k"] = kind
    records: list[dict[str, Any]] = []
    append = records.append
    fromtimestamp = datetime.fromtimestamp
    slot_cache = _ensure_local_tz_slot_cache()
    slot_get = slot_cache.get
    last_slot = -1
    last_tz: Any = None
    last_day = ""
    prices = PRICES
    price_cache: dict[str, tuple[float, float, float, float] | None] = {}
    eff_cache: dict[str, str] = {}

    for row in rows:
        ts = float(row[0])
        if 0.0 <= ts < 4_102_444_800.0:
            slot = int(ts) // 900
            if slot == last_slot:
                at = fromtimestamp(ts, last_tz)
                day_s = last_day
            else:
                ent = slot_get(slot)
                if ent is None:
                    ent = _resolve_local_tz_slot(slot, slot_cache)
                last_slot = slot
                last_tz, last_day = ent
                at = fromtimestamp(ts, last_tz)
                day_s = last_day
        else:
            # Use OS historical DST rules for each timestamp rather than a single fixed offset.
            at = fromtimestamp(ts).astimezone()
            day_s = intern(at.date().isoformat())
        raw_m2 = row[2]
        if type(raw_m2) is str:
            norm_m2 = normalize_model(raw_m2) if is_antigravity_builtin_model(raw_m2) else raw_m2
            model = intern(norm_m2) if type(norm_m2) is str else norm_m2
        else:
            model = raw_m2
        raw_model = intern(row[3]) if type(row[3]) is str else row[3]
        if type(row) is list:
            row[2] = model
            row[3] = raw_model
        inp = int(row[4])
        out = int(row[5])
        cache_read = int(row[6])
        cache_write = int(row[7])
        if model not in price_cache:
            p = prices.get(model) or prices.get(normalize_model(model))
            price_cache[model] = (p["input"], p["output"], p["cache_read"], p["cache_write"]) if p else None
        pt = price_cache[model]
        cost = (inp * pt[0] + out * pt[1] + cache_read * pt[2] + cache_write * pt[3]) * 1e-6 if pt is not None else None
        eff = eff_cache.get(raw_model)
        if eff is None:
            eff_raw = extract_effort(raw_model)
            eff = intern(eff_raw) if type(eff_raw) is str else eff_raw
            eff_cache[raw_model] = eff
        rlen = len(row)
        if rlen > 16:
            r16 = row[16]
            spk_val = intern(r16) if type(r16) is str else intern(str(r16))
            if type(row) is list:
                row[16] = spk_val
        else:
            spk_val = ""
        append(
            {
                "time": at,
                "ts": ts,
                "day": day_s,
                "agent": agent,
                "kind": kind,
                "conversation": conversation,
                "step": row[1],
                "model": model,
                "raw_model": raw_model,
                "effort": eff,
                "input": inp,
                "output": out,
                "thinking_tokens": int(row[13]) if rlen > 13 else 0,
                "answer_tokens": int(row[14]) if rlen > 14 else 0,
                "cache_read": cache_read,
                "cache_write": cache_write,
                "cost": cost,
                "ttft_ms": int(row[8]),
                "duration_ms": int(row[9]),
                "speed": float(row[10]),
                "speed_output": int(row[15]) if rlen > 15 else 0,
                "speed_kind": spk_val,
                "speed_e2e": bool(row[12]) if rlen > 12 else False,
                "response": row[11],
            }
        )
    return sig, records


def _current_tz_sig() -> tuple[Any, ...]:
    now = datetime.now().astimezone()
    return (time.tzname, time.timezone, time.altzone, now.utcoffset())


class UsageStore:
    """In-memory + compact disk-backed incremental conversation cache with multi-device peer merging."""

    def __init__(self, async_save: bool = False) -> None:
        self._async_save = async_save
        self._save_lock = threading.Lock()
        self._save_gen = 0
        self._bg_save_thread: threading.Thread | None = None
        self._disk_loaded = False
        self._tz_sig = _current_tz_sig()
        self._entries: dict[str, tuple[list[int], list[dict[str, Any]]]] = {}
        self._volatile_recs: dict[str, list[dict[str, Any]]] = {}
        self._serialized: dict[str, dict[str, Any]] = {}
        self._tail_state: dict[str, tuple[Any, ...]] = {}
        self._links_sig: tuple[tuple[str, int, int], ...] | None = None
        self._links_cache: dict[str, set[str]] = {}
        self._dedup_cache: tuple[list[dict[str, Any]], int, int, int] | None = None
        self._dedup_links_sig: tuple[tuple[str, int, int], ...] | None = None
        self._local_gen: int = 0
        self._peer_sig: tuple[Any, ...] | None = None
        self._peer_records: list[dict[str, Any]] = []
        self._peer_quota: list[dict[str, Any]] = []
        self._peer_manifests: dict[str, dict[str, Any]] = {}
        self._merged_sig: tuple[Any, ...] | None = None
        self._all_merged_sorted: list[dict[str, Any]] = []
        self._gemini_sorted: list[dict[str, Any]] = []
        self._gemini_ts: list[float] = []
        self._devices_summary: list[dict[str, Any]] = []
        self._activity_sig: str = "0:0"
        self._data_bounds: dict[str, str] | None = None
        self._data_bounds_by_source: dict[str, dict[str, str]] = {}
        self._data_bounds_by_key: dict[tuple[str, str], dict[str, str]] = {}
        self._heatmap_cache: dict[tuple[str, str, str], dict[str, Any]] = {}
        self._agg_cache: dict[tuple[Any, ...], dict[str, Any]] = {}
        self._recon_cache: dict[tuple[Any, ...], dict[str, Any]] = {}
        self._last_async_save_mono: float = 0.0
        self._disk_dirty: bool = False
        self._sig_dirty: bool = False

    def _cleanup_old_caches(self, cache_path: Path) -> None:
        cutoff = time.time() - 600.0
        for scan_dir in (cache_path.parent, cache_path.parent / "sync-peers"):
            try:
                with os.scandir(scan_dir) as entries:
                    for entry in entries:
                        if scan_dir == cache_path.parent and entry.name != cache_path.name and OLD_CACHE_RE.match(entry.name):
                            try:
                                os.unlink(entry.path)
                            except OSError:
                                pass
                            continue
                        if STALE_TMP_RE.match(entry.name):
                            try:
                                if entry.stat().st_mtime < cutoff:
                                    os.unlink(entry.path)
                            except OSError:
                                pass
            except OSError:
                pass

    def _load_disk_cache(self) -> None:
        if self._disk_loaded:
            return
        self._disk_loaded = True
        cache_path = _cache_file_path()
        if cache_path is None:
            return
        if cache_path.parent.is_dir():
            self._cleanup_old_caches(cache_path)
        if not cache_path.is_file():
            return
        try:
            payload = json.loads(cache_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, ValueError):
            return
        if not isinstance(payload, dict) or payload.get("version") != CACHE_VERSION:
            return
        files = payload.get("files")
        if not isinstance(files, dict):
            return
        for key, entry in files.items():
            if not isinstance(entry, dict):
                continue
            try:
                parsed = _deserialize_entry_compact(entry)
            except (IndexError, KeyError, TypeError, ValueError, OSError):
                continue
            if parsed is None:
                continue
            self._entries[key] = parsed
            self._serialized[key] = entry

    def _write_cache_bytes(self, cache_path: Path, data: str, gen: int | None = None) -> None:
        with self._save_lock:
            if gen is not None and gen < self._save_gen:
                return
            try:
                _ensure_private_dir(cache_path.parent)
                fd, tmp_name = tempfile.mkstemp(prefix=".cache-", suffix=".tmp", dir=str(cache_path.parent))
                try:
                    with os.fdopen(fd, "w", encoding="utf-8") as handle:
                        handle.write(data)
                    _ensure_private_file(Path(tmp_name))
                    os.replace(tmp_name, cache_path)
                    _ensure_private_file(cache_path)
                    self._cleanup_old_caches(cache_path)
                except Exception:
                    try:
                        os.unlink(tmp_name)
                    except OSError:
                        pass
                    raise
            except OSError:
                pass

    def _save_disk_cache(self, *, force: bool = False) -> None:
        cache_path = _cache_file_path()
        if cache_path is None:
            return
        if self._async_save and not force:
            now_m = time.monotonic()
            if self._last_async_save_mono > 0.0 and (now_m - self._last_async_save_mono) < 10.0:
                self._disk_dirty = True
                return
            self._last_async_save_mono = now_m
        self._disk_dirty = False
        self._sig_dirty = False
        self._save_gen += 1
        gen = self._save_gen
        snapshot = {"version": CACHE_VERSION, "files": dict(self._serialized)}
        if self._async_save and not force:
            def _bg_write() -> None:
                if gen < self._save_gen:
                    return
                try:
                    data = json.dumps(snapshot, separators=(",", ":"), ensure_ascii=False)
                except (TypeError, ValueError):
                    return
                self._write_cache_bytes(cache_path, data, gen=gen)

            t = threading.Thread(target=_bg_write, daemon=True)
            self._bg_save_thread = t
            t.start()
        else:
            try:
                data = json.dumps(snapshot, separators=(",", ":"), ensure_ascii=False)
            except (TypeError, ValueError):
                return
            self._write_cache_bytes(cache_path, data, gen=gen)

    def flush_disk_cache(self) -> None:
        t = self._bg_save_thread
        if t is not None and t.is_alive():
            t.join(timeout=3.0)
        with self._save_lock:
            pass
        if self._disk_dirty or self._sig_dirty:
            self._save_disk_cache(force=True)

    def get_side_question_links(self) -> dict[str, set[str]]:
        sig_items: list[tuple[str, int, int]] = []
        paths: list[Path] = []
        for root, _, _ in _antigravity_roots():
            annotations = root / "annotations"
            try:
                with os.scandir(annotations) as entries:
                    for entry in entries:
                        if not entry.name.endswith(".pbtxt"):
                            continue
                        try:
                            st = entry.stat()
                        except OSError:
                            continue
                        sig_items.append((entry.path, st.st_mtime_ns, st.st_size))
                        paths.append(Path(entry.path))
            except OSError:
                continue
        if not paths:
            self._links_sig = ()
            self._links_cache = {}
            return {}
        sig_items.sort()
        sig = tuple(sig_items)
        if sig == self._links_sig:
            return self._links_cache
        links: dict[str, set[str]] = {}
        for file in paths:
            try:
                text = file.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            children = set(SIDE_QUESTION_RE.findall(text))
            if children:
                links.setdefault(file.stem, set()).update(children)
        self._links_sig = sig
        self._links_cache = links
        return links

    def _refresh_local_days_if_tz_changed(self) -> bool:
        tz_now = _current_tz_sig()
        if tz_now == self._tz_sig:
            return False
        self._tz_sig = tz_now
        fromtimestamp = datetime.fromtimestamp
        slot_cache = _ensure_local_tz_slot_cache()
        slot_get = slot_cache.get
        for _, recs in self._entries.values():
            for r in recs:
                ts = r["ts"]
                if 0.0 <= ts < 4_102_444_800.0:
                    slot = int(ts) // 900
                    ent = slot_get(slot)
                    if ent is None:
                        ent = _resolve_local_tz_slot(slot, slot_cache)
                    r["time"] = fromtimestamp(ts, ent[0])
                    r["day"] = ent[1]
                else:
                    at = fromtimestamp(ts).astimezone()
                    r["time"] = at
                    r["day"] = at.date().isoformat()
        self._tail_state.clear()
        self._dedup_cache = None
        self._peer_sig = None
        self._merged_sig = None
        self._heatmap_cache.clear()
        self._agg_cache.clear()
        self._recon_cache.clear()
        return True

    def load(self) -> tuple[list[dict[str, Any]], int, int, int]:
        self._load_disk_cache()
        tz_changed = self._refresh_local_days_if_tz_changed()
        files = transcript_files()
        seen_keys: set[str] = set()
        dirty: list[tuple[str, list[int], Path, str, str, str]] = []
        records: list[dict[str, Any]] = []
        errors = 0
        cache_changed = False

        for file, conversation, agent, kind in files:
            key = _relative_transcript_cache_key(file)
            seen_keys.add(key)
            sig = _file_signature(file, conversation, kind)
            cached = self._entries.get(key)
            if cached is None:
                # Transparent one-time migration from legacy absolute-path cache keys
                legacy_key = str(file)
                legacy_cached = self._entries.pop(legacy_key, None)
                legacy_ser = self._serialized.pop(legacy_key, None)
                if legacy_cached is not None and legacy_cached[0] == sig:
                    self._entries[key] = legacy_cached
                    if legacy_ser is not None:
                        self._serialized[key] = legacy_ser
                    cached = legacy_cached
                    cache_changed = True
            if cached is not None and cached[0] == sig:
                records.extend(cached[1])
            else:
                dirty.append((key, sig, file, conversation, agent, kind))

        sig_only_changed = False
        records_changed = False
        stale_keys = [key for key in (set(self._entries) | set(self._volatile_recs)) if key not in seen_keys]
        for key in stale_keys:
            had_disk_entry = key in self._entries
            self._entries.pop(key, None)
            self._volatile_recs.pop(key, None)
            self._serialized.pop(key, None)
            self._tail_state.pop(key, None)
            if had_disk_entry:
                cache_changed = True
            records_changed = True

        if dirty:
            use_incremental = _parse_file_checked is _DEFAULT_PARSE_FILE_CHECKED
            if len(dirty) >= 6:
                workers = min(8, len(dirty), (os.cpu_count() or 4))
                # Snapshot _tail_state per job BEFORE spawning worker threads so main-thread LRU eviction cannot race
                dirty_jobs = [
                    (key, sig, fpath, conv, ag, kd, self._tail_state.get(key) if use_incremental else None)
                    for key, sig, fpath, conv, ag, kd in dirty
                ]

                def _parse_job(item: tuple[str, list[int], Path, str, str, str, Any]):
                    key, sig, fpath, conv, ag, kd, prev_tail = item
                    try:
                        if use_incremental:
                            parsed_recs, cacheable, unchanged, new_tail = _parse_file_incremental(
                                fpath, conv, ag, kd, prev_tail, tuple(sig[2:])
                            )
                        else:
                            parsed_recs, cacheable = _parse_file_checked(fpath, conv, ag, kd)
                            unchanged = False
                            new_tail = None
                        return key, sig, conv, ag, kd, parsed_recs, cacheable, unchanged, new_tail, False
                    except Exception:
                        return key, sig, conv, ag, kd, [], False, False, None, True

                with ThreadPoolExecutor(max_workers=workers) as pool:
                    for key, sig, conv, ag, kd, parsed, cacheable, unchanged, new_tail, failed in pool.map(_parse_job, dirty_jobs):
                        if failed:
                            self._tail_state.pop(key, None)
                            errors += 1
                            records_changed = True
                            continue
                        if new_tail is not None:
                            self._tail_state.pop(key, None)
                            self._tail_state[key] = new_tail
                            while len(self._tail_state) > 64:
                                self._tail_state.pop(next(iter(self._tail_state)), None)
                        else:
                            self._tail_state.pop(key, None)
                        records.extend(parsed)
                        prev_entry = self._entries.get(key)
                        prev_live = prev_entry[1] if prev_entry is not None else self._volatile_recs.get(key)
                        live_matches = prev_live is not None and (prev_live is parsed or prev_live == parsed)
                        if not live_matches:
                            records_changed = True
                        if cacheable:
                            self._volatile_recs.pop(key, None)
                            entry_matches = prev_entry is not None and (prev_entry[1] is parsed or prev_entry[1] == parsed)
                            if unchanged and entry_matches and key in self._serialized:
                                self._entries[key] = (sig, prev_entry[1])
                                self._serialized[key] = {**self._serialized[key], "s": sig}
                                sig_only_changed = True
                            else:
                                self._entries[key] = (sig, parsed)
                                self._serialized[key] = _serialize_records_compact(sig, ag, kd, conv, parsed)
                                cache_changed = True
                        else:
                            self._volatile_recs[key] = parsed
            else:
                for key, sig, fpath, conv, ag, kd in dirty:
                    try:
                        if use_incremental:
                            parsed, cacheable, unchanged, new_tail = _parse_file_incremental(
                                fpath, conv, ag, kd, self._tail_state.get(key), tuple(sig[2:])
                            )
                        else:
                            parsed, cacheable = _parse_file_checked(fpath, conv, ag, kd)
                            unchanged = False
                            new_tail = None
                    except Exception:
                        self._tail_state.pop(key, None)
                        errors += 1
                        records_changed = True
                        continue
                    if new_tail is not None:
                        self._tail_state.pop(key, None)
                        self._tail_state[key] = new_tail
                        while len(self._tail_state) > 64:
                            self._tail_state.pop(next(iter(self._tail_state)), None)
                    else:
                        self._tail_state.pop(key, None)
                    records.extend(parsed)
                    prev_entry = self._entries.get(key)
                    prev_live = prev_entry[1] if prev_entry is not None else self._volatile_recs.get(key)
                    live_matches = prev_live is not None and (prev_live is parsed or prev_live == parsed)
                    if not live_matches:
                        records_changed = True
                    if cacheable:
                        self._volatile_recs.pop(key, None)
                        entry_matches = prev_entry is not None and (prev_entry[1] is parsed or prev_entry[1] == parsed)
                        if unchanged and entry_matches and key in self._serialized:
                            self._entries[key] = (sig, prev_entry[1])
                            self._serialized[key] = {**self._serialized[key], "s": sig}
                            sig_only_changed = True
                        else:
                            self._entries[key] = (sig, parsed)
                            self._serialized[key] = _serialize_records_compact(sig, ag, kd, conv, parsed)
                            cache_changed = True
                    else:
                        self._volatile_recs[key] = parsed

        links = self.get_side_question_links()
        if sig_only_changed:
            self._sig_dirty = True
        now_save_m = time.monotonic()
        need_save_now = (
            cache_changed
            or (self._disk_dirty and (not self._async_save or (now_save_m - self._last_async_save_mono) >= 10.0))
            or (self._sig_dirty and (not self._async_save or (now_save_m - self._last_async_save_mono) >= 60.0))
        )
        if (
            not records_changed
            and not stale_keys
            and not tz_changed
            and self._dedup_cache is not None
            and self._dedup_links_sig == self._links_sig
            and self._dedup_cache[1] == len(files)
            and self._dedup_cache[2] == errors
        ):
            if need_save_now:
                self._save_disk_cache()
            return self._dedup_cache

        if need_save_now:
            self._save_disk_cache()

        records, side_duplicates = deduplicate_side_questions(records, links)
        result = (records, len(files), errors, side_duplicates)
        self._dedup_cache = result
        self._dedup_links_sig = self._links_sig
        self._local_gen += 1
        self._activity_sig = _records_activity_sig(records)
        self._merged_sig = None
        return result

    def _refresh_merged_view(self, local_records: list[dict[str, Any]], local_dev_id: str, local_dev_name: str) -> None:
        peer_sig = (_sync_peers_signature(), local_dev_id)
        if peer_sig != self._peer_sig:
            peer_recs, peer_quota, manifests = _load_peer_sync_files(local_dev_id)
            self._peer_records = peer_recs
            self._peer_quota = peer_quota
            self._peer_manifests = manifests
            self._peer_sig = peer_sig

        merged_sig = (self._local_gen, self._peer_sig, local_dev_id, local_dev_name)
        if merged_sig == self._merged_sig:
            return

        # Tag local records with current local identity and merge peer records with
        # cross-device deduplication (both response_id when present AND natural call fingerprint)
        merged_all: list[dict[str, Any]] = []
        m_append = merged_all.append
        seen_resp: set[str] = set()
        seen_fp: set[tuple[int, str, int, int, int, int]] = set()
        resp_add = seen_resp.add
        fp_add = seen_fp.add
        for r in local_records:
            ts_v = r.get("ts")
            if ts_v is None:
                ts_v = r["time"].timestamp()
            # Shallow-copy with local device tags so cached _entries/_tail_state dicts stay immutable for == checks!
            lr = dict(r)
            lr["ts"] = ts_v
            lr["device_id"] = local_dev_id
            lr["device_name"] = local_dev_name
            rid = lr.get("response")
            if rid:
                resp_add(rid)
            fp_add((round(ts_v), lr["model"] or "", lr["input"] or 0, lr["output"] or 0, lr["cache_read"] or 0, lr["cache_write"] or 0))
            m_append(lr)

        for pr in self._peer_records:
            if pr.get("device_id") == local_dev_id:
                continue
            rid = pr.get("response")
            if rid and rid in seen_resp:
                continue
            ts_v = pr.get("ts")
            if ts_v is None:
                ts_v = pr["time"].timestamp()
            fp = (round(ts_v), pr["model"] or "", pr["input"] or 0, pr["output"] or 0, pr["cache_read"] or 0, pr["cache_write"] or 0)
            if fp in seen_fp:
                continue
            if rid:
                resp_add(rid)
            fp_add(fp)
            m_append(pr)

        merged_all.sort(key=_ITEMGET_TS)
        is_builtin = is_antigravity_builtin_model
        builtin_recs = [r for r in merged_all if is_builtin(r["model"])]
        self._all_merged_sorted = merged_all
        self._gemini_sorted = builtin_recs
        self._gemini_ts = [r["ts"] for r in builtin_recs]

        # Build device summary (local device always first, then peers by last activity desc)
        # Defer `.isoformat()` until after the loop (1 call per device instead of 15,000+ calls!)
        dev_stats: dict[str, dict[str, Any]] = {
            local_dev_id: {
                "device_id": local_dev_id,
                "device_name": local_dev_name,
                "is_local": True,
                "platform": f"{platform.system()}-{platform.machine()}".strip("-") or "unknown",
                "records": 0,
                "last_ts": 0.0,
                "last_iso": "",
                "updated_at": "",
            }
        }
        dev_last_time: dict[str, Any] = {}
        for pid, manifest in self._peer_manifests.items():
            if pid == local_dev_id:
                continue
            dev_stats[pid] = {
                "device_id": pid,
                "device_name": str(manifest.get("device_name") or pid)[:48],
                "is_local": False,
                "platform": str(manifest.get("platform") or "")[:48],
                "records": 0,
                "last_ts": _safe_float(manifest.get("updated_ts"), 0.0),
                "last_iso": str(manifest.get("updated_at") or "")[:48],
                "updated_at": str(manifest.get("updated_at") or "")[:48],
            }

        # Single pass over builtin_recs computing BOTH per-device stats AND raw (kind, dev) day bounds
        raw_bounds: dict[tuple[str, str], list[str]] = {}
        rb_get = raw_bounds.get
        ds_get = dev_stats.get
        for r in builtin_recs:
            did = r.get("device_id") or local_dev_id
            entry = ds_get(did)
            if entry is None:
                entry = {
                    "device_id": did,
                    "device_name": str(r.get("device_name") or did)[:48],
                    "is_local": did == local_dev_id,
                    "platform": "",
                    "records": 0,
                    "last_ts": 0.0,
                    "last_iso": "",
                    "updated_at": "",
                }
                dev_stats[did] = entry
            entry["records"] += 1
            r_ts = r["ts"]
            if r_ts >= entry["last_ts"]:
                entry["last_ts"] = r_ts
                dev_last_time[did] = r["time"]
            day = r["day"]
            rk = (r["kind"], did)
            rb = rb_get(rk)
            if rb is None:
                raw_bounds[rk] = [day, day]
            else:
                rb[1] = day

        for did, entry in dev_stats.items():
            lt = dev_last_time.get(did)
            if lt is not None:
                entry["last_ts"] = round(float(entry["last_ts"]), 3)
                entry["last_iso"] = lt.isoformat(timespec="seconds")

        peers_sorted = sorted(
            (v for k, v in dev_stats.items() if k != local_dev_id),
            key=lambda x: (x["last_ts"], x["records"], x["device_name"]),
            reverse=True,
        )
        self._devices_summary = [dev_stats[local_dev_id], *peers_sorted]

        # Roll up ~4-8 (kind, dev) pairs into full (source, device) bounds map in <0.01 ms
        bounds_by_key: dict[tuple[str, str], dict[str, str]] = {}
        for (r_kind, r_dev), (mn_d, mx_d) in raw_bounds.items():
            dev_buckets = ("all", r_dev) if r_dev != local_dev_id else ("all", "local", local_dev_id)
            src_buckets = ("all", r_kind) if r_kind in ("app", "cli") else ("all",)
            for sb in src_buckets:
                for db in dev_buckets:
                    k = (sb, db)
                    cur = bounds_by_key.get(k)
                    if cur is None:
                        bounds_by_key[k] = {"min_day": mn_d, "max_day": mx_d}
                    else:
                        if mn_d < cur["min_day"]:
                            cur["min_day"] = mn_d
                        if mx_d > cur["max_day"]:
                            cur["max_day"] = mx_d
        self._data_bounds_by_key = bounds_by_key
        self._data_bounds_by_source = {
            src: bounds_by_key[(src, "all")]
            for src in ("all", "app", "cli")
            if (src, "all") in bounds_by_key
        }
        self._data_bounds = bounds_by_key.get(("all", "all"))
        self._heatmap_cache.clear()
        self._agg_cache.clear()
        self._recon_cache.clear()
        self._merged_sig = merged_sig

    def query_report(
        self,
        period: str,
        source: str,
        start_date: str | None = None,
        end_date: str | None = None,
        limit: int = 0,
        offset: int = 0,
        req_model: str | None = None,
        req_query: str | None = None,
        device: str = "all",
        include_reconcile: bool = True,
        include_intervals: bool = False,
        include_traffic: bool = True,
    ) -> dict[str, Any]:
        records, files, errors, side_duplicates = self.load()
        ui_settings = load_ui_settings()
        local_dev_id, local_dev_name = get_device_identity(ui_settings)
        self._refresh_merged_view(records, local_dev_id, local_dev_name)

        req_dev = (device or "all").strip()
        known_ids = {d["device_id"] for d in self._devices_summary}
        if req_dev not in ("all", "local") and req_dev not in known_ids:
            req_dev = "all"
        target_dev_id = local_dev_id if req_dev == "local" else ("" if req_dev == "all" else req_dev)

        now = datetime.now().astimezone()
        today = now.replace(hour=0, minute=0, second=0, microsecond=0)
        today_iso = today.date().isoformat()
        hm_key = (today_iso, source, req_dev)
        heatmap = self._heatmap_cache.get(hm_key)
        if heatmap is None:
            heatmap = _build_heatmap_indexed(
                self._gemini_sorted,
                self._gemini_ts,
                now,
                source,
                weeks=12,
                device_id=target_dev_id,
            )
            self._heatmap_cache[hm_key] = heatmap
        agg_key = (
            self._merged_sig,
            today_iso,
            period,
            source,
            req_dev,
            start_date or "",
            end_date or "",
        )
        cached_agg = None if period == "1h" else self._agg_cache.get(agg_key)
        if cached_agg is not None:
            data = {**cached_agg, "generated_at": now.isoformat(timespec="seconds")}
        else:
            data = aggregate_indexed(
                self._gemini_sorted,
                self._gemini_ts,
                self._data_bounds_by_key.get((source, req_dev)),
                heatmap,
                now,
                period,
                source,
                start_date=start_date,
                end_date=end_date,
                device_id=target_dev_id,
            )
            if period != "1h":
                if len(self._agg_cache) >= 12:
                    self._agg_cache.clear()
                self._agg_cache[agg_key] = data
        cached_quota = read_cached_quota() if ui_settings.get("show_server_quota", True) else None
        dev_name_map = {d["device_id"]: d["device_name"] for d in self._devices_summary}
        if include_reconcile:
            peer_wm: dict[str, float] = {
                d["device_id"]: float(d.get("last_ts") or 0.0)
                for d in self._devices_summary
                if not d.get("is_local")
            }
            raw_sync_state = _read_raw_drive_sync_state() or {}
            raw_sync_folder = str(raw_sync_state.get("folder_name") or "")
            cfg_sync_folder = str(ui_settings.get("drive_sync_folder") or DRIVE_SYNC_FOLDER_DEFAULT)
            if not (raw_sync_folder and raw_sync_folder != cfg_sync_folder):
                for rfname, rmeta in (raw_sync_state.get("remote_files") or {}).items():
                    if not isinstance(rmeta, dict):
                        continue
                    mod_ts = _parse_time_ts_cached(str(rmeta.get("modifiedTime") or ""))
                    if mod_ts is None:
                        continue
                    for rx in (PEER_DEVICE_FILE_RE, PEER_USAGE_FILE_RE, PEER_QUOTA_FILE_RE):
                        m = rx.match(str(rfname))
                        if m:
                            pid = m.group(1).lower()
                            if pid != local_dev_id and mod_ts > peer_wm.get(pid, 0.0):
                                peer_wm[pid] = mod_ts
                            break
            qpath = _quota_history_file_path()
            local_q_sig = (str(qpath), _stat_pair(qpath)) if qpath is not None else ("", (0, 0))
            if isinstance(cached_quota, dict):
                cq_buckets = _extract_quota_buckets(cached_quota) if cached_quota.get("status") == "ok" else {}
                cached_q_sig: Any = (
                    cached_quota.get("status"),
                    cached_quota.get("fetched_at"),
                    tuple((k, v.get("r"), v.get("rt")) for k, v in sorted(cq_buckets.items())),
                )
            else:
                cached_q_sig = None
            eff_settle_sec = int(ui_settings.get("reconcile_settle_sec") or RECONCILE_SETTLE_DEFAULT_SEC)
            recon_key = (
                self._merged_sig,
                local_q_sig,
                cached_q_sig,
                tuple(sorted(peer_wm.items())),
                eff_settle_sec,
                bool(include_intervals),
            )
            cached_recon = self._recon_cache.get(recon_key)
            if cached_recon is not None:
                reconciliation = cached_recon
            else:
                local_q_hist = _read_local_quota_history()
                reconciliation = build_reconciliation(
                    self._all_merged_sorted,
                    local_q_hist,
                    self._peer_quota,
                    cached_quota,
                    local_dev_id,
                    local_dev_name,
                    device_names=dev_name_map,
                    settle_sec=eff_settle_sec,
                    peer_watermarks=peer_wm,
                    include_intervals=include_intervals,
                )
                if len(self._recon_cache) >= 4:
                    self._recon_cache.clear()
                self._recon_cache[recon_key] = reconciliation
        else:
            reconciliation = {"omitted": True, "series": []}
        display_quota = (
            _build_peer_quota_fallback(self._peer_quota, cached_quota, device_names=dev_name_map)
            if ui_settings.get("show_server_quota", True)
            else None
        )
        return serialize_report(
            data,
            files,
            errors,
            side_duplicates,
            limit=limit,
            offset=offset,
            req_model=req_model,
            req_query=req_query,
            activity_sig=self._activity_sig,
            device=req_dev,
            local_device_id=local_dev_id,
            local_device_name=local_dev_name,
            devices=self._devices_summary,
            drive_sync=read_drive_sync_status(include_traffic=include_traffic, local_device_id=local_dev_id),
            reconciliation=reconciliation,
            ui_settings=ui_settings,
            cached_quota=display_quota,
        )


_DEFAULT_STORE = UsageStore()


def side_question_links() -> dict[str, set[str]]:
    """Return main conversation id -> Side question conversation ids."""
    return _DEFAULT_STORE.get_side_question_links()


def same_call(a: dict[str, Any], b: dict[str, Any]) -> bool:
    if a.get("model") != b.get("model"):
        return False
    for key in ("input", "output", "cache_read", "cache_write"):
        if a.get(key) != b.get(key):
            return False
    return abs((a["time"] - b["time"]).total_seconds()) <= 2


def deduplicate_side_questions(
    records: list[dict[str, Any]], links: dict[str, set[str]]
) -> tuple[list[dict[str, Any]], int]:
    """Drop Side question / forked conversation copies when another conversation already has the call."""
    removed: set[int] = set()
    if links:
        relevant: set[str] = set(links.keys())
        for children in links.values():
            relevant.update(children)
        by_conversation: dict[str, list[dict[str, Any]]] = {}
        for record in records:
            conv = record["conversation"]
            if conv in relevant:
                by_conversation.setdefault(conv, []).append(record)
        for parent, children in links.items():
            main = by_conversation.get(parent, [])
            if not main:
                continue
            by_response = {record.get("response") for record in main if record.get("response")}
            # O(1) hash index for same_call(): avoids O(len(child) * len(main)) scans
            main_by_tokens: dict[tuple[Any, Any, Any, Any, Any], list[float]] = {}
            for orig in main:
                tk = (orig.get("model"), orig.get("input"), orig.get("output"), orig.get("cache_read"), orig.get("cache_write"))
                ots = orig.get("ts")
                if ots is None:
                    ots = orig["time"].timestamp()
                main_by_tokens.setdefault(tk, []).append(float(ots))
            for child in children:
                for record in by_conversation.get(child, []):
                    resp_val = record.get("response")
                    duplicate = bool(resp_val and resp_val in by_response)
                    if not duplicate:
                        tk = (record.get("model"), record.get("input"), record.get("output"), record.get("cache_read"), record.get("cache_write"))
                        cand_ts_list = main_by_tokens.get(tk)
                        if cand_ts_list:
                            rts = record.get("ts")
                            if rts is None:
                                rts = record["time"].timestamp()
                            rts_f = float(rts)
                            duplicate = any(abs(rts_f - ots) <= 2.0 for ots in cand_ts_list)
                    if duplicate:
                        removed.add(id(record))

    # Deterministic global cross-conversation response_id deduplication (guards unlinked forks/branches too):
    # always prefer non-child conversations, then earliest-started conversation, then lexical conversation id.
    all_children = {child for children in links.values() for child in children} if links else set()
    conv_first_ts: dict[str, float] = {}
    for record in records:
        conv = record["conversation"]
        ts = record.get("ts")
        if ts is None:
            ts = record["time"].timestamp()
        prev_ts = conv_first_ts.get(conv)
        if prev_ts is None or ts < prev_ts:
            conv_first_ts[conv] = ts

    ordered_for_global = sorted(
        (r for r in records if id(r) not in removed and r.get("response")),
        key=lambda r: (
            1 if r["conversation"] in all_children else 0,
            conv_first_ts.get(r["conversation"], float("inf")),
            r["conversation"],
            r.get("ts") if r.get("ts") is not None else r["time"].timestamp(),
        ),
    )
    seen_responses: dict[str, str] = {}
    for record in ordered_for_global:
        resp = record["response"]
        conv = record["conversation"]
        owner = seen_responses.get(resp)
        if owner is None:
            seen_responses[resp] = conv
        elif owner != conv:
            removed.add(id(record))

    if not removed:
        return records, 0
    kept = [record for record in records if id(record) not in removed]
    return kept, len(removed)


def load_records() -> tuple[list[dict[str, Any]], int, int, int]:
    return _DEFAULT_STORE.load()


def _local_midnight(year: int, month: int, day: int) -> datetime:
    """Return local 00:00:00 using the historical/calendar DST offset valid on that date."""
    return datetime(year, month, day).astimezone()


def parse_local_date(raw: Any, tz: Any = None) -> datetime | None:
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return None
    try:
        year, month, day = (int(part) for part in text.split("-"))
        return _local_midnight(year, month, day)
    except ValueError:
        return None


def period_start(period: str, now: datetime) -> datetime:
    if period == "1h":
        return now - timedelta(hours=1)
    today_date = now.date()
    if period == "today":
        return _local_midnight(today_date.year, today_date.month, today_date.day)
    if period == "30d":
        d = today_date - timedelta(days=29)
        return _local_midnight(d.year, d.month, d.day)
    if period == "all":
        return datetime.min.replace(tzinfo=now.tzinfo)
    d = today_date - timedelta(days=6)
    return _local_midnight(d.year, d.month, d.day)


def empty_totals() -> dict[str, Any]:
    return {
        "requests": 0,
        "input": 0,
        "output": 0,
        "cache_read": 0,
        "cache_write": 0,
        "tokens": 0,
        "cost": 0.0,
        "cost_known": 0,
        "_decode_out": 0,
        "_decode_ms": 0,
        "_speed_count": 0,
        "_speed_e2e_excluded": 0,
        "_speed_tool_excluded": 0,
        "_speed_short_excluded": 0,
        "_speed_error_excluded": 0,
        "_ttft_sum": 0.0,
        "_ttft_count": 0,
        "_duration_sum": 0.0,
        "_duration_count": 0,
    }


def add(totals: dict[str, Any], record: dict[str, Any]) -> None:
    totals["requests"] += 1
    inp = record["input"]
    out = record["output"]
    cache_read = record["cache_read"]
    cache_write = record["cache_write"]
    totals["input"] += inp
    totals["output"] += out
    totals["cache_read"] += cache_read
    totals["cache_write"] += cache_write
    totals["tokens"] += inp + out + cache_read + cache_write
    cost = record.get("cost")
    if cost is None:
        cost = record_cost(record["model"], inp, out, cache_read, cache_write)
    if cost is not None:
        totals["cost"] += cost
        totals["cost_known"] += 1
    speed = record.get("speed", 0)
    dur = record.get("duration_ms", 0)
    ttft = record.get("ttft_ms", 0)
    if speed and speed > 0:
        if record.get("speed_e2e"):
            totals["_speed_e2e_excluded"] += 1
            spk = record.get("speed_kind")
            if spk == "error_e2e":
                totals["_speed_error_excluded"] += 1
            elif spk in ("short_e2e", "no_ttft_e2e"):
                totals["_speed_short_excluded"] += 1
            else:
                totals["_speed_tool_excluded"] += 1
        else:
            decode_ms = dur - ttft
            speed_out = record.get("speed_output") or out
            if decode_ms >= 100 and speed_out > 0:
                totals["_decode_out"] += speed_out
                totals["_decode_ms"] += decode_ms
                totals["_speed_count"] += 1
    is_err_call = record.get("speed_kind") == "error_e2e"
    if not is_err_call:
        if ttft and ttft > 0:
            totals["_ttft_sum"] += ttft
            totals["_ttft_count"] += 1
        if dur and dur > 0:
            totals["_duration_sum"] += dur
            totals["_duration_count"] += 1


def finish(totals: dict[str, Any], total_tokens_for_share: int | None = None) -> dict[str, Any]:
    denominator = totals["input"] + totals["cache_read"] + totals.get("cache_write", 0)
    speed_count = totals.get("_speed_count", 0)
    decode_ms = totals.get("_decode_ms", 0)
    ttft_count = totals.get("_ttft_count", 0)
    duration_count = totals.get("_duration_count", 0)
    cleaned = {k: v for k, v in totals.items() if not k.startswith("_")}
    cleaned["cost_unknown"] = max(0, cleaned["requests"] - cleaned["cost_known"])
    cleaned["cache_hit"] = cleaned["cache_read"] / denominator if denominator else 0.0
    cleaned["avg_speed"] = round(totals.get("_decode_out", 0) / (decode_ms / 1000), 1) if decode_ms > 0 else 0.0
    cleaned["speed_count"] = speed_count
    cleaned["speed_e2e_excluded"] = totals.get("_speed_e2e_excluded", 0)
    cleaned["speed_tool_excluded"] = totals.get("_speed_tool_excluded", 0)
    cleaned["speed_short_excluded"] = totals.get("_speed_short_excluded", 0)
    cleaned["speed_error_excluded"] = totals.get("_speed_error_excluded", 0)
    cleaned["avg_ttft_ms"] = round(totals.get("_ttft_sum", 0.0) / ttft_count) if ttft_count else 0
    cleaned["ttft_count"] = ttft_count
    cleaned["avg_duration_ms"] = round(totals.get("_duration_sum", 0.0) / duration_count) if duration_count else 0
    cleaned["duration_count"] = duration_count
    if total_tokens_for_share is not None:
        cleaned["share"] = cleaned["tokens"] / total_tokens_for_share if total_tokens_for_share else 0.0
    return cleaned


SERIES_BUCKET_THRESHOLD = 4000
SERIES_TARGET_TIME_SLOTS = 1200


def _build_series(
    selected_asc: list[dict[str, Any]],
    model_order: list[str],
) -> dict[str, Any]:
    """Build ultra-compact columnar time series sorted ascending by time.

    For <=4,000 requests (1h/today/7d and most custom windows), emits 100% lossless per-request points.
    For >4,000 requests (e.g. multi-week `all` view), buckets per `(time_slot, model)` while preserving
    exact cumulative token/cost/request sums (`rc` array) so JSON payload stays bounded (~100-140 KB)
    permanently below MCP's 750 KiB limit even with hundreds of thousands of calls.
    """
    if not selected_asc:
        return {
            "mode": "per_request",
            "models": model_order,
            "t0": 0,
            "count": 0,
            "dt": [],
            "m": [],
            "tok": [],
            "cost": [],
            "sp": [],
            "tf": [],
            "dur": [],
            "ch": [],
        }

    model_idx = {name: i for i, name in enumerate(model_order)}
    n_raw = len(selected_asc)
    first_ts = selected_asc[0].get("ts")
    if first_ts is None:
        first_ts = selected_asc[0]["time"].timestamp()
    last_ts = selected_asc[-1].get("ts")
    if last_ts is None:
        last_ts = selected_asc[-1]["time"].timestamp()

    if n_raw > SERIES_BUCKET_THRESHOLD and last_ts > first_ts:
        first_ts_f = float(first_ts)
        span_sec = max(60.0, float(last_ts) - first_ts_f)
        bucket_sec = max(60.0, span_sec / float(SERIES_TARGET_TIME_SLOTS))
        # Group by (time_bucket_idx, model_idx) using compact 14-element list slots:
        # [0:ts_last, 1:mi, 2:rc, 3:tok, 4:cost, 5:cost_known, 6:sp_sum, 7:sp_cnt,
        #  8:tf_sum, 9:tf_cnt, 10:dur_sum, 11:dur_cnt, 12:cr_sum, 13:ch_den_sum]
        buckets: dict[tuple[int, int], list[Any]] = {}
        buckets_get = buckets.get
        m_idx_get = model_idx.get
        for rec in selected_asc:
            ts_val = rec.get("ts")
            ts_f = float(ts_val) if ts_val is not None else rec["time"].timestamp()
            b_idx = int((ts_f - first_ts_f) // bucket_sec)
            mi = m_idx_get(rec["model"], 0)
            key = (b_idx, mi)
            slot = buckets_get(key)
            if slot is None:
                slot = [ts_f, mi, 0, 0, 0.0, 0, 0.0, 0, 0.0, 0, 0.0, 0, 0, 0]
                buckets[key] = slot
            elif ts_f > slot[0]:
                slot[0] = ts_f
            slot[2] += 1
            inp = rec["input"]
            out = rec["output"]
            cr = rec["cache_read"]
            cw = rec["cache_write"]
            slot[3] += inp + out + cr + cw
            c = rec.get("cost")
            if c is None:
                c = record_cost(rec["model"], inp, out, cr, cw)
            if c is not None:
                slot[4] += float(c)
                slot[5] += 1
            is_err_call = rec.get("speed_kind") == "error_e2e"
            sp = 0 if rec.get("speed_e2e") else rec.get("speed", 0)
            tf = rec.get("ttft_ms", 0)
            dur = rec.get("duration_ms", 0)
            if sp and sp > 0:
                dec_ms = dur - tf
                sp_out = rec.get("speed_output") or out
                if dec_ms >= 100 and sp_out > 0:
                    slot[6] += float(sp_out)
                    slot[7] += float(dec_ms)
            if not is_err_call:
                if tf and tf > 0:
                    slot[8] += float(tf)
                    slot[9] += 1
                if dur and dur > 0:
                    slot[10] += float(dur)
                    slot[11] += 1
            ch_den = inp + cr + cw
            if ch_den > 0:
                slot[12] += cr
                slot[13] += ch_den

        return _emit_bucketed_series_slots(buckets.values(), model_order, n_raw)

    t0 = round(first_ts * 1000)
    prev_ms = t0

    dt_arr = []
    m_arr = []
    tok_arr = []
    cost_arr = []
    sp_arr = []
    tf_arr = []
    dur_arr = []
    ch_arr = []

    append_dt = dt_arr.append
    append_m = m_arr.append
    append_tok = tok_arr.append
    append_cost = cost_arr.append
    append_sp = sp_arr.append
    append_tf = tf_arr.append
    append_dur = dur_arr.append
    append_ch = ch_arr.append

    for rec in selected_asc:
        ts_val = rec.get("ts")
        if ts_val is None:
            ts_val = rec["time"].timestamp()
        cur_ms = round(ts_val * 1000)
        delta = cur_ms - prev_ms
        if delta < 0:
            delta = 0
        prev_ms += delta
        append_dt(delta)
        append_m(model_idx.get(rec["model"], 0))
        inp = rec["input"]
        out = rec["output"]
        cr = rec["cache_read"]
        cw = rec["cache_write"]
        append_tok(inp + out + cr + cw)
        c = rec.get("cost")
        if c is None:
            c = record_cost(rec["model"], inp, out, cr, cw)
        append_cost(round(c * 100_000) if c is not None else -1)
        is_err_call = rec.get("speed_kind") == "error_e2e"
        tf = rec.get("ttft_ms", 0)
        dur = rec.get("duration_ms", 0)
        sp = 0 if rec.get("speed_e2e") else rec.get("speed", 0)
        if sp and sp > 0:
            dec_ms = dur - tf
            sp_out = rec.get("speed_output") or out
            append_sp(round(sp) if (dec_ms >= 100 and sp_out > 0) else 0)
        else:
            append_sp(0)
        append_tf(int(tf) if (not is_err_call and tf and tf > 0) else 0)
        append_dur(int(dur) if (not is_err_call and dur and dur > 0) else 0)
        ch_den = inp + cr + cw
        append_ch(round(cr * 10_000 / ch_den) if ch_den > 0 else -1)

    return {
        "mode": "per_request",
        "models": model_order,
        "t0": t0,
        "count": len(selected_asc),
        "dt": dt_arr,
        "m": m_arr,
        "tok": tok_arr,
        "cost": cost_arr,
        "sp": sp_arr,
        "tf": tf_arr,
        "dur": dur_arr,
        "ch": ch_arr,
    }


def _build_heatmap_indexed(
    gemini_sorted: list[dict[str, Any]],
    gemini_ts: list[float],
    now: datetime,
    source: str,
    weeks: int = 12,
    device_id: str = "",
) -> dict[str, Any]:
    today_date = now.date()
    end_dow = today_date.weekday()  # Mon=0 .. Sun=6
    end_sunday = today_date + timedelta(days=6 - end_dow)
    start_date = end_sunday - timedelta(days=weeks * 7 - 1)
    start = _local_midnight(start_date.year, start_date.month, start_date.day)
    lo = bisect_left(gemini_ts, start.timestamp())
    buckets: dict[str, list[Any]] = {}
    for rec in gemini_sorted[lo:]:
        if source != "all" and rec["kind"] != source:
            continue
        if device_id and rec.get("device_id") != device_id:
            continue
        day = rec["day"]
        entry = buckets.get(day)
        if entry is None:
            entry = [0, 0, 0.0]
            buckets[day] = entry
        entry[0] += 1
        entry[1] += rec["input"] + rec["output"] + rec["cache_read"] + rec["cache_write"]
        c = rec.get("cost")
        if c is None:
            c = record_cost(rec["model"], rec["input"], rec["output"], rec["cache_read"], rec["cache_write"])
        if c is not None:
            entry[2] += c
    compact_days = {day: [vals[0], vals[1], round(vals[2], 4)] for day, vals in sorted(buckets.items())}
    return {
        "start_day": start_date.isoformat(),
        "end_day": today_date.isoformat(),
        "weeks": weeks,
        "days": compact_days,
    }


def _build_heatmap(records: list[dict[str, Any]], now: datetime, source: str, weeks: int = 12) -> dict[str, Any]:
    today_date = now.date()
    end_dow = today_date.weekday()  # Mon=0 .. Sun=6
    end_sunday = today_date + timedelta(days=6 - end_dow)
    start_date = end_sunday - timedelta(days=weeks * 7 - 1)
    start = _local_midnight(start_date.year, start_date.month, start_date.day)
    buckets: dict[str, list[Any]] = {}
    for rec in records:
        if not is_antigravity_builtin_model(rec["model"]):
            continue
        if source != "all" and rec["kind"] != source:
            continue
        if rec["time"] < start:
            continue
        day = rec["day"]
        entry = buckets.get(day)
        if entry is None:
            entry = [0, 0, 0.0]
            buckets[day] = entry
        entry[0] += 1
        entry[1] += rec["input"] + rec["output"] + rec["cache_read"] + rec["cache_write"]
        c = rec.get("cost")
        if c is None:
            c = record_cost(rec["model"], rec["input"], rec["output"], rec["cache_read"], rec["cache_write"])
        if c is not None:
            entry[2] += c
    compact_days = {day: [vals[0], vals[1], round(vals[2], 4)] for day, vals in sorted(buckets.items())}
    return {
        "start_day": start_date.isoformat(),
        "end_day": today_date.isoformat(),
        "weeks": weeks,
        "days": compact_days,
    }


def _emit_bucketed_series_slots(
    slots: Any,
    model_order: list[str],
    n_raw: int,
) -> dict[str, Any]:
    ordered_slots = sorted(slots, key=lambda s: (s[0], s[1]))
    t0 = round(ordered_slots[0][0] * 1000)
    prev_ms = t0
    dt_arr: list[int] = []
    m_arr: list[int] = []
    tok_arr: list[int] = []
    cost_arr: list[int] = []
    sp_arr: list[int] = []
    tf_arr: list[int] = []
    dur_arr: list[int] = []
    ch_arr: list[int] = []
    rc_arr: list[int] = []
    for s in ordered_slots:
        cur_ms = round(s[0] * 1000)
        delta = cur_ms - prev_ms
        if delta < 0:
            delta = 0
        prev_ms += delta
        dt_arr.append(delta)
        m_arr.append(s[1])
        tok_arr.append(s[3])
        cost_arr.append(round(s[4] * 100_000) if s[5] > 0 else -1)
        sp_arr.append(round(s[6] / (s[7] / 1000.0)) if s[7] > 0 else 0)
        tf_arr.append(round(s[8] / s[9]) if s[9] > 0 else 0)
        dur_arr.append(round(s[10] / s[11]) if s[11] > 0 else 0)
        ch_arr.append(round(s[12] * 10_000 / s[13]) if s[13] > 0 else -1)
        rc_arr.append(s[2])
    return {
        "mode": "per_request",
        "bucketed": True,
        "raw_count": n_raw,
        "models": model_order,
        "t0": t0,
        "count": len(ordered_slots),
        "dt": dt_arr,
        "m": m_arr,
        "rc": rc_arr,
        "tok": tok_arr,
        "cost": cost_arr,
        "sp": sp_arr,
        "tf": tf_arr,
        "dur": dur_arr,
        "ch": ch_arr,
    }


class _AggAcc:
    """Slot-backed accumulator replacing 19-key dict hashing inside _finalize_aggregate hot loop."""
    __slots__ = (
        "requests", "input", "output", "cache_read", "cache_write", "tokens",
        "cost", "cost_known", "decode_out", "decode_ms", "speed_count",
        "speed_e2e_excluded", "speed_tool_excluded", "speed_short_excluded", "speed_error_excluded",
        "ttft_sum", "ttft_count", "duration_sum", "duration_count",
    )

    def __init__(self) -> None:
        self.requests = 0
        self.input = 0
        self.output = 0
        self.cache_read = 0
        self.cache_write = 0
        self.tokens = 0
        self.cost = 0.0
        self.cost_known = 0
        self.decode_out = 0
        self.decode_ms = 0
        self.speed_count = 0
        self.speed_e2e_excluded = 0
        self.speed_tool_excluded = 0
        self.speed_short_excluded = 0
        self.speed_error_excluded = 0
        self.ttft_sum = 0.0
        self.ttft_count = 0
        self.duration_sum = 0.0
        self.duration_count = 0


def _finish_acc(
    acc: _AggAcc,
    extra_key: str | None = None,
    extra_val: str = "",
    total_tokens_for_share: int | None = None,
) -> dict[str, Any]:
    denominator = acc.input + acc.cache_read + acc.cache_write
    out: dict[str, Any] = {}
    if extra_key is not None:
        out[extra_key] = extra_val
    out["requests"] = acc.requests
    out["input"] = acc.input
    out["output"] = acc.output
    out["cache_read"] = acc.cache_read
    out["cache_write"] = acc.cache_write
    out["tokens"] = acc.tokens
    out["cost"] = acc.cost
    out["cost_known"] = acc.cost_known
    out["cost_unknown"] = max(0, acc.requests - acc.cost_known)
    out["cache_hit"] = acc.cache_read / denominator if denominator else 0.0
    out["avg_speed"] = round(acc.decode_out / (acc.decode_ms / 1000), 1) if acc.decode_ms > 0 else 0.0
    out["speed_count"] = acc.speed_count
    out["speed_e2e_excluded"] = acc.speed_e2e_excluded
    out["speed_tool_excluded"] = acc.speed_tool_excluded
    out["speed_short_excluded"] = acc.speed_short_excluded
    out["speed_error_excluded"] = acc.speed_error_excluded
    out["avg_ttft_ms"] = round(acc.ttft_sum / acc.ttft_count) if acc.ttft_count else 0
    out["ttft_count"] = acc.ttft_count
    out["avg_duration_ms"] = round(acc.duration_sum / acc.duration_count) if acc.duration_count else 0
    out["duration_count"] = acc.duration_count
    if total_tokens_for_share is not None:
        out["share"] = acc.tokens / total_tokens_for_share if total_tokens_for_share else 0.0
    return out


def _finalize_aggregate(
    selected_asc: list[dict[str, Any]],
    now: datetime,
    today: datetime,
    start: datetime,
    end_day_dt: datetime,
    effective_period: str,
    source: str,
    data_bounds: dict[str, str],
    heatmap: dict[str, Any],
) -> dict[str, Any]:
    models: dict[str, _AggAcc] = {}
    days: dict[str, _AggAcc] = {}
    conversations: set[str] = set()
    conv_add = conversations.add
    models_get = models.get
    days_get = days.get
    prices = PRICES

    n_sel = len(selected_asc)
    use_fused_series = False
    first_ts_f = 0.0
    bucket_sec = 60.0
    ser_buckets: dict[tuple[int, str], list[Any]] = {}
    ser_get = ser_buckets.get
    if n_sel > SERIES_BUCKET_THRESHOLD:
        t_first = selected_asc[0].get("ts")
        first_ts_f = float(t_first) if t_first is not None else selected_asc[0]["time"].timestamp()
        t_last = selected_asc[-1].get("ts")
        last_ts_f = float(t_last) if t_last is not None else selected_asc[-1]["time"].timestamp()
        if last_ts_f > first_ts_f:
            use_fused_series = True
            bucket_sec = max(60.0, max(60.0, last_ts_f - first_ts_f) / float(SERIES_TARGET_TIME_SLOTS))

    last_m_name = ""
    model: _AggAcc | None = None
    last_d_name = ""
    day: _AggAcc | None = None
    last_conv = ""

    # Single-pass slot-backed accumulation per (model, day) + fused bucketed series for >4000 slices;
    # roll up `total` from the ~8 model buckets (3x fewer updates + zero dict hashing per field!)
    for record in selected_asc:
        conv = record["conversation"]
        if conv != last_conv:
            conv_add(conv)
            last_conv = conv
        m_name = record["model"]
        if m_name != last_m_name:
            model = models_get(m_name)
            if model is None:
                model = _AggAcc()
                models[m_name] = model
            last_m_name = m_name
        d_name = record["day"]
        if d_name != last_d_name:
            day = days_get(d_name)
            if day is None:
                day = _AggAcc()
                days[d_name] = day
            last_d_name = d_name
        assert model is not None and day is not None

        inp = record["input"]
        out = record["output"]
        cr = record["cache_read"]
        cw = record["cache_write"]
        tok = inp + out + cr + cw
        cost = record.get("cost")
        if cost is None:
            p = prices.get(m_name) or prices.get(normalize_model(m_name))
            if p:
                cost = (inp * p["input"] + out * p["output"] + cr * p["cache_read"] + cw * p["cache_write"]) / 1_000_000

        model.requests += 1
        model.input += inp
        model.output += out
        model.cache_read += cr
        model.cache_write += cw
        model.tokens += tok

        day.requests += 1
        day.input += inp
        day.output += out
        day.cache_read += cr
        day.cache_write += cw
        day.tokens += tok

        if cost is not None:
            model.cost += cost
            model.cost_known += 1
            day.cost += cost
            day.cost_known += 1

        speed = record.get("speed", 0)
        dur = record.get("duration_ms", 0)
        ttft = record.get("ttft_ms", 0)
        is_e2e = bool(record.get("speed_e2e")) if speed else False
        if speed and speed > 0:
            if is_e2e:
                model.speed_e2e_excluded += 1
                day.speed_e2e_excluded += 1
                spk = record.get("speed_kind")
                if spk == "error_e2e":
                    model.speed_error_excluded += 1
                    day.speed_error_excluded += 1
                elif spk in ("short_e2e", "no_ttft_e2e"):
                    model.speed_short_excluded += 1
                    day.speed_short_excluded += 1
                else:
                    model.speed_tool_excluded += 1
                    day.speed_tool_excluded += 1
            else:
                decode_ms = dur - ttft
                speed_out = record.get("speed_output") or out
                if decode_ms >= 100 and speed_out > 0:
                    model.decode_out += speed_out
                    model.decode_ms += decode_ms
                    model.speed_count += 1
                    day.decode_out += speed_out
                    day.decode_ms += decode_ms
                    day.speed_count += 1
        is_err_call = record.get("speed_kind") == "error_e2e"
        if not is_err_call:
            if ttft and ttft > 0:
                model.ttft_sum += ttft
                model.ttft_count += 1
                day.ttft_sum += ttft
                day.ttft_count += 1
            if dur and dur > 0:
                model.duration_sum += dur
                model.duration_count += 1
                day.duration_sum += dur
                day.duration_count += 1

        if use_fused_series:
            ts_val = record.get("ts")
            ts_f = float(ts_val) if ts_val is not None else record["time"].timestamp()
            bkey = (int((ts_f - first_ts_f) // bucket_sec), m_name)
            slot = ser_get(bkey)
            if slot is None:
                slot = [ts_f, m_name, 0, 0, 0.0, 0, 0.0, 0.0, 0.0, 0, 0.0, 0, 0, 0]
                ser_buckets[bkey] = slot
            elif ts_f > slot[0]:
                slot[0] = ts_f
            slot[2] += 1
            slot[3] += tok
            if cost is not None:
                slot[4] += float(cost)
                slot[5] += 1
            if speed and speed > 0 and not is_e2e:
                dec_ms = dur - ttft
                sp_out = record.get("speed_output") or out
                if dec_ms >= 100 and sp_out > 0:
                    slot[6] += float(sp_out)
                    slot[7] += float(dec_ms)
            if not is_err_call:
                if ttft and ttft > 0:
                    slot[8] += float(ttft)
                    slot[9] += 1
                if dur and dur > 0:
                    slot[10] += float(dur)
                    slot[11] += 1
            ch_den = inp + cr + cw
            if ch_den > 0:
                slot[12] += cr
                slot[13] += ch_den

    total = _AggAcc()
    for mb in models.values():
        total.requests += mb.requests
        total.input += mb.input
        total.output += mb.output
        total.cache_read += mb.cache_read
        total.cache_write += mb.cache_write
        total.tokens += mb.tokens
        total.cost += mb.cost
        total.cost_known += mb.cost_known
        total.decode_out += mb.decode_out
        total.decode_ms += mb.decode_ms
        total.speed_count += mb.speed_count
        total.speed_e2e_excluded += mb.speed_e2e_excluded
        total.speed_tool_excluded += mb.speed_tool_excluded
        total.speed_short_excluded += mb.speed_short_excluded
        total.speed_error_excluded += mb.speed_error_excluded
        total.ttft_sum += mb.ttft_sum
        total.ttft_count += mb.ttft_count
        total.duration_sum += mb.duration_sum
        total.duration_count += mb.duration_count

    if effective_period == "all":
        day_names = sorted(days)
    elif effective_period == "custom":
        span = max(1, (end_day_dt.date() - start.date()).days + 1)
        if span <= 400:
            day_names = [(start + timedelta(days=i)).date().isoformat() for i in range(span)]
        else:
            day_names = sorted(days)
    elif effective_period == "1h":
        day_names = sorted({start.date().isoformat(), today.date().isoformat()})
    else:
        count = 1 if effective_period == "today" else 30 if effective_period == "30d" else 7
        day_names = [(start + timedelta(days=i)).date().isoformat() for i in range(count)]

    finished_total = _finish_acc(total)
    finished_total["conversations"] = len(conversations)
    finished_total["active_days"] = len(days)

    total_tokens = finished_total["tokens"]
    finished_models = sorted(
        (_finish_acc(acc, "model", m_name, total_tokens) for m_name, acc in models.items()),
        key=lambda value: value["tokens"],
        reverse=True,
    )
    empty_day_acc = _AggAcc()
    finished_days = [
        _finish_acc(days.get(day_k) or empty_day_acc, "day", day_k)
        for day_k in day_names
    ]
    model_order = [m["model"] for m in finished_models]
    if use_fused_series:
        m_idx_map = {name: i for i, name in enumerate(model_order)}
        for sl in ser_buckets.values():
            sl[1] = m_idx_map.get(sl[1], 0)
        series = _emit_bucketed_series_slots(ser_buckets.values(), model_order, n_sel)
    else:
        series = _build_series(selected_asc, model_order)
    sorted_requests = list(reversed(selected_asc))

    range_start_iso = day_names[0] if day_names else (start.date().isoformat() if effective_period != "all" else today.date().isoformat())
    range_end_iso = day_names[-1] if day_names else end_day_dt.date().isoformat()

    return {
        "generated_at": now.isoformat(timespec="seconds"),
        "period": effective_period,
        "start_date": range_start_iso,
        "end_date": range_end_iso,
        "data_bounds": data_bounds,
        "source": source,
        "totals": finished_total,
        "models": finished_models,
        "days": finished_days,
        "series": series,
        "heatmap": heatmap,
        "requests_total": len(sorted_requests),
        "requests": sorted_requests,
    }


def aggregate_indexed(
    gemini_sorted: list[dict[str, Any]],
    gemini_ts: list[float],
    cached_bounds: dict[str, str] | None,
    heatmap: dict[str, Any],
    now: datetime,
    period: str,
    source: str,
    start_date: str | None = None,
    end_date: str | None = None,
    device_id: str = "",
) -> dict[str, Any]:
    today_date = now.date()
    today = _local_midnight(today_date.year, today_date.month, today_date.day)
    parsed_start = parse_local_date(start_date)
    parsed_end = parse_local_date(end_date)
    custom_mode = bool(parsed_start or parsed_end or period == "custom")

    if custom_mode:
        start = parsed_start or period_start("7d", now)
        end_day_dt = parsed_end or today
        if start > end_day_dt:
            start, end_day_dt = end_day_dt, start
        if end_day_dt.date() < date.max:
            next_day = end_day_dt.date() + timedelta(days=1)
            end_exclusive = _local_midnight(next_day.year, next_day.month, next_day.day)
            hi = bisect_left(gemini_ts, end_exclusive.timestamp())
        else:
            hi = len(gemini_sorted)
        lo = bisect_left(gemini_ts, start.timestamp())
        effective_period = "custom"
    elif period == "all":
        start = datetime.min.replace(tzinfo=now.tzinfo)
        end_day_dt = today
        lo = 0
        hi = len(gemini_sorted)
        effective_period = "all"
    else:
        start = period_start(period, now)
        end_day_dt = today
        lo = bisect_left(gemini_ts, start.timestamp())
        hi = len(gemini_sorted)
        effective_period = period

    window = gemini_sorted[lo:hi]
    if source == "all" and not device_id:
        selected_asc = window
    else:
        selected_asc = [
            r
            for r in window
            if (source == "all" or r["kind"] == source)
            and (not device_id or r.get("device_id") == device_id)
        ]
    today_iso = today.date().isoformat()
    bounds = cached_bounds or {"min_day": today_iso, "max_day": today_iso}
    return _finalize_aggregate(
        selected_asc,
        now,
        today,
        start,
        end_day_dt,
        effective_period,
        source,
        bounds,
        heatmap,
    )


def aggregate(
    records: list[dict[str, Any]],
    period: str,
    source: str,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict[str, Any]:
    now = datetime.now().astimezone()
    today_date = now.date()
    today = _local_midnight(today_date.year, today_date.month, today_date.day)
    parsed_start = parse_local_date(start_date)
    parsed_end = parse_local_date(end_date)
    custom_mode = bool(parsed_start or parsed_end or period == "custom")

    if custom_mode:
        start = parsed_start or period_start("7d", now)
        end_day_dt = parsed_end or today
        if start > end_day_dt:
            start, end_day_dt = end_day_dt, start
        if end_day_dt.date() < date.max:
            next_day = end_day_dt.date() + timedelta(days=1)
            end_exclusive = _local_midnight(next_day.year, next_day.month, next_day.day)
        else:
            end_exclusive = None
        effective_period = "custom"
    else:
        start = period_start(period, now)
        end_day_dt = today
        end_exclusive = None
        effective_period = period

    all_gemini_days: list[str] = []
    selected: list[dict[str, Any]] = []
    for record in records:
        if not is_antigravity_builtin_model(record["model"]):
            continue
        if source != "all" and record["kind"] != source:
            continue
        all_gemini_days.append(record["day"])
        if record["time"] < start:
            continue
        if end_exclusive is not None and record["time"] >= end_exclusive:
            continue
        selected.append(record)

    selected.sort(key=lambda r: r.get("ts") if r.get("ts") is not None else r["time"].timestamp())
    today_iso = today.date().isoformat()
    data_bounds = {
        "min_day": min(all_gemini_days) if all_gemini_days else today_iso,
        "max_day": max(all_gemini_days) if all_gemini_days else today_iso,
    }
    heatmap = _build_heatmap(records, now, source, weeks=12)
    return _finalize_aggregate(
        selected,
        now,
        today,
        start,
        end_day_dt,
        effective_period,
        source,
        data_bounds,
        heatmap,
    )


def serialize_report(
    data: dict[str, Any],
    files: int,
    errors: int,
    side_duplicates: int,
    limit: int = 0,
    offset: int = 0,
    req_model: str | None = None,
    req_query: str | None = None,
    activity_sig: str | None = None,
    device: str = "all",
    local_device_id: str | None = None,
    local_device_name: str | None = None,
    devices: list[dict[str, Any]] | None = None,
    drive_sync: dict[str, Any] | None = None,
    reconciliation: dict[str, Any] | None = None,
    ui_settings: dict[str, Any] | None = None,
    cached_quota: dict[str, Any] | None = None,
) -> dict[str, Any]:
    reqs = data["requests"]
    model_filter = (req_model or "").strip()
    query_filter = (req_query or "").strip().lower()
    safe_offset = max(0, int(offset or 0))
    safe_limit = int(limit or 0)
    slice_end = (safe_offset + safe_limit) if safe_limit > 0 else 0

    if model_filter and not query_filter:
        # Fast O(1) matched_summary from pre-aggregated data["models"] + early break once page fills!
        models_list = data.get("models")
        models_in_sync = isinstance(models_list, list) and sum(m.get("requests", 0) for m in models_list) == len(reqs)
        if models_in_sync:
            m_row = next((m for m in models_list if m.get("model") == model_filter), None)
            if m_row is not None:
                matched_count = int(m_row["requests"])
                matched_summary: dict[str, int] | None = {
                    "requests": matched_count,
                    "input": int(m_row["input"]),
                    "output": int(m_row["output"]),
                    "cache_write": int(m_row["cache_write"]),
                    "cache_read": int(m_row["cache_read"]),
                }
            else:
                matched_count = 0
                matched_summary = {"requests": 0, "input": 0, "output": 0, "cache_write": 0, "cache_read": 0}
            page_reqs: list[dict[str, Any]] = []
            if matched_count > safe_offset:
                seen_m = 0
                for r in reqs:
                    if r["model"] != model_filter:
                        continue
                    if seen_m >= safe_offset:
                        page_reqs.append(r)
                        if safe_limit > 0 and len(page_reqs) >= safe_limit:
                            break
                    seen_m += 1
            reqs = page_reqs
        else:
            page_reqs = []
            matched_count = 0
            s_in = s_out = s_cw = s_cr = 0
            for r in reqs:
                if r["model"] != model_filter:
                    continue
                if matched_count >= safe_offset and (safe_limit <= 0 or matched_count < slice_end):
                    page_reqs.append(r)
                matched_count += 1
                s_in += r["input"]
                s_out += r["output"]
                s_cw += r["cache_write"]
                s_cr += r["cache_read"]
            matched_summary = {"requests": matched_count, "input": s_in, "output": s_out, "cache_write": s_cw, "cache_read": s_cr}
            reqs = page_reqs
    elif query_filter:
        # Single-pass low-cardinality tuple-cached search + inline summary + pagination
        page_reqs = []
        matched_count = 0
        s_in = s_out = s_cw = s_cr = 0
        multi_tok = " " in query_filter
        meta_hit: dict[tuple[str, str, str, str, str], bool] = {}
        meta_get = meta_hit.get
        conv_hit: dict[str, bool] = {}
        conv_get = conv_hit.get
        for r in reqs:
            rm = r["model"]
            if model_filter and rm != model_filter:
                continue
            conv_v = str(r.get("conversation") or "")
            if multi_tok:
                # Preserve exact substring semantics across space-joined fields
                hay = f"{rm} {r.get('raw_model') or ''} {r.get('agent') or ''} {r.get('effort') or ''} {conv_v} {r.get('device_name') or ''}".lower()
                is_hit = query_filter in hay
            else:
                mk = (
                    rm,
                    str(r.get("raw_model") or ""),
                    str(r.get("agent") or ""),
                    str(r.get("effort") or ""),
                    str(r.get("device_name") or ""),
                )
                mh = meta_get(mk)
                if mh is None:
                    mh = (
                        query_filter in mk[0].lower()
                        or query_filter in mk[1].lower()
                        or query_filter in mk[2].lower()
                        or query_filter in mk[3].lower()
                        or query_filter in mk[4].lower()
                    )
                    meta_hit[mk] = mh
                if mh:
                    is_hit = True
                else:
                    ch = conv_get(conv_v)
                    if ch is None:
                        ch = query_filter in conv_v.lower()
                        conv_hit[conv_v] = ch
                    is_hit = ch
            if not is_hit:
                continue
            if matched_count >= safe_offset and (safe_limit <= 0 or matched_count < slice_end):
                page_reqs.append(r)
            matched_count += 1
            s_in += r["input"]
            s_out += r["output"]
            s_cw += r["cache_write"]
            s_cr += r["cache_read"]
        matched_summary = {"requests": matched_count, "input": s_in, "output": s_out, "cache_write": s_cw, "cache_read": s_cr}
        reqs = page_reqs
    else:
        matched_count = len(reqs)
        matched_summary = None
        if safe_limit > 0:
            reqs = reqs[safe_offset : safe_offset + safe_limit]
        elif safe_offset > 0:
            reqs = reqs[safe_offset:]
    eff_settings = ui_settings if isinstance(ui_settings, dict) else load_ui_settings()
    if local_device_id is None or local_device_name is None:
        auto_id, auto_name = get_device_identity(eff_settings)
        local_device_id = local_device_id or auto_id
        local_device_name = local_device_name or auto_name
    eff_quota = cached_quota if cached_quota is not None else (
        read_cached_quota() if eff_settings.get("show_server_quota", True) else None
    )
    eff_devices = devices if isinstance(devices, list) else [
        {
            "device_id": local_device_id,
            "device_name": local_device_name,
            "is_local": True,
            "platform": f"{platform.system()}-{platform.machine()}".strip("-") or "unknown",
            "records": data.get("totals", {}).get("requests", 0),
            "last_ts": 0.0,
            "last_iso": "",
            "updated_at": "",
        }
    ]
    eff_sync = drive_sync if isinstance(drive_sync, dict) else read_drive_sync_status()
    eff_recon = reconciliation if isinstance(reconciliation, dict) else {
        "settle_sec": RECONCILE_SETTLE_DEFAULT_SEC,
        "snapshots_total": 0,
        "local_snapshots": 0,
        "peer_snapshots": 0,
        "unaccounted_total": 0,
        "unaccounted_episodes_total": 0,
        "series": [],
    }
    return {
        **data,
        "device": device or "all",
        "local_device_id": local_device_id,
        "local_device_name": local_device_name,
        "devices": eff_devices,
        "drive_sync": eff_sync,
        "reconciliation": eff_recon,
        "requests_matched": matched_count,
        "requests_offset": safe_offset,
        "requests_filter": {"model": model_filter, "q": (req_query or "").strip()},
        "requests_summary": matched_summary,
        "requests": [
            {key: value for key, value in record.items() if key not in ("response", "speed_output")}
            | {
                "time": record["time"].isoformat(),
                "device_id": record.get("device_id") or local_device_id,
                "device_name": record.get("device_name") or local_device_name,
            }
            for record in reqs
        ],
        "files": files,
        "errors": errors,
        "side_question_duplicates": side_duplicates,
        "activity_sig": activity_sig if activity_sig is not None else _records_activity_sig(data["requests"]),
        "settings": eff_settings,
        "quota": eff_quota,
    }


def compact(value: int | float) -> str:
    value = float(value)
    if value >= 1_000_000_000:
        return f"{value / 1_000_000_000:.1f}B"
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}M"
    if value >= 1_000:
        return f"{value / 1_000:.1f}K"
    return str(int(value))


def duration(milliseconds: int) -> str:
    if not milliseconds:
        return "—"
    return f"{milliseconds / 1000:.1f}s"


def markdown(
    data: dict[str, Any],
    files: int,
    errors: int,
    side_duplicates: int,
    *,
    device: str = "all",
    devices: list[dict[str, Any]] | None = None,
    quota: dict[str, Any] | None = None,
) -> str:
    total = data["totals"]
    speed_str = f"{total['avg_speed']:.0f} tok/s" if total.get("avg_speed") else "—"
    ttft_str = duration(total.get("avg_ttft_ms", 0))
    cost_suffix = "+" if total.get("cost_unknown") else ""
    period_label = (
        f"{data['start_date']} ~ {data['end_date']}"
        if data["period"] == "custom" and data.get("start_date")
        else data["period"]
    )
    dev_list = devices if isinstance(devices, list) else []
    is_multi = len(dev_list) > 1 and device == "all"
    title = "## Antigravity Gemini 多设备用量" if is_multi else "## Antigravity Gemini 本地用量"
    scope_part = ""
    if is_multi:
        scope_part = f" · 设备：`全部 {len(dev_list)} 台`"
    elif device not in ("all", ""):
        matched_dev = next((d for d in dev_list if d.get("device_id") == device or (device == "local" and d.get("is_local"))), None)
        dev_label = matched_dev["device_name"] if matched_dev else device
        scope_part = f" · 设备：`{dev_label}`"
    lines = [
        title,
        "",
        f"范围：`{period_label}`{scope_part} · 更新时间：`{data['generated_at']}` · 平均速度：`{speed_str}` · 首字平均：`{ttft_str}`",
        "",
        "| 请求 | 总 Token | 输入 | 输出 | 缓存命中率 | 估算费用 |",
        "| ---: | ---: | ---: | ---: | ---: | ---: |",
        f"| {total['requests']} | {compact(total['tokens'])} | {compact(total['input'])} | {compact(total['output'])} | {total['cache_hit'] * 100:.2f}% | ${total['cost']:.3f}{cost_suffix} |",
        "",
        "### 按模型",
        "",
        "| 模型 | 请求 | Token | 缓存命中率 | 估算费用 |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    if data["models"]:
        def _fmt_model_cost(item: dict[str, Any]) -> str:
            if not item.get("cost_known"):
                return "—"
            suffix = "+" if item.get("cost_unknown") else ""
            return f"${item['cost']:.3f}{suffix}"

        lines.extend(
            f"| {item['model']} | {item['requests']} | {compact(item['tokens'])} | {item['cache_hit'] * 100:.2f}% | {_fmt_model_cost(item)} |"
            for item in data["models"]
        )
    else:
        lines.append("| 没有记录 | 0 | 0 | 0.00% | $0.000 |")
    lines.extend(["", "### 每日用量", "", "| 日期 | 请求 | Token |", "| --- | ---: | ---: |"])
    lines.extend(f"| {item['day']} | {item['requests']} | {compact(item['tokens'])} |" for item in data["days"])
    lines.extend(
        [
            "",
            "### 最近请求",
            "",
            "| 时间 | 模型 | 输入 | 输出 | 缓存命中率 | 首字 | 耗时 | 速度 |",
            "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for item in data["requests"][:12]:
        input_total = item["input"] + item["cache_read"] + item["cache_write"]
        denominator = input_total
        hit = item["cache_read"] / denominator if denominator else 0
        raw_t = item["time"]
        if isinstance(raw_t, datetime):
            local_time = raw_t.strftime("%m-%d %H:%M:%S")
        else:
            parsed_t = parse_time(raw_t)
            local_time = parsed_t.strftime("%m-%d %H:%M:%S") if parsed_t else str(raw_t)[:19]
        speed = f"{item['speed']:.0f} tok/s" if item["speed"] else "—"
        lines.append(
            f"| {local_time} | {item['model']} | {compact(input_total)} | {compact(item['output'])} | {hit * 100:.2f}% | {duration(item['ttft_ms'])} | {duration(item['duration_ms'])} | {speed} |"
        )
    has_live_quota = isinstance(quota, dict) and quota.get("status") == "ok" and bool(quota.get("groups") or quota.get("summary_text"))
    if has_live_quota and quota.get("source") == "peer_sync":
        peer_q_name = str(quota.get("peer_device_name") or "同步设备")
        quota_note = f"服务端剩余额度来自同步设备 {peer_q_name} 的云端快照。"
    elif has_live_quota:
        quota_note = "服务端剩余额度经由官方 agy CLI 异步缓存查询。"
    else:
        quota_note = "Google 服务端剩余额度没有被查询。"
    peer_note = f"（已合并 {len(dev_list)} 台同步设备）" if is_multi else ""
    lines.extend(
        [
            "",
            f"> 读取 {files} 个本地会话文件{peer_note}。费用按 Antigravity 模型价格估算，{quota_note}",
        ]
    )
    if errors:
        lines.append(f"> 有 {errors} 个会话文件读取失败。")
    if side_duplicates:
        lines.append(f"> 已移除 {side_duplicates} 条与主会话重合的 Side question 请求。")
    speed_excluded = total.get("speed_e2e_excluded", 0)
    if speed_excluded:
        tool_ex = total.get("speed_tool_excluded", 0)
        short_ex = total.get("speed_short_excluded", 0)
        error_ex = total.get("speed_error_excluded", 0)
        parts = []
        if tool_ex:
            parts.append(f"纯工具 {tool_ex}")
        if short_ex:
            parts.append(f"短尾解码 {short_ex}")
        if error_ex:
            parts.append(f"异常/中断 {error_ex}")
        detail = f"（{' · '.join(parts)}）" if parts else ""
        lines.append(f"> 速度统计已扣除静默思考 Token，并排除 {speed_excluded} 次端到端/短尾/异常请求{detail}。")
    return "\n".join(lines)


def run_worker() -> int:
    """Long-lived JSONL worker mode for instant (<10ms) queries from Node/Bun."""
    store = UsageStore(async_save=True)
    # Warm in-memory cache immediately on startup if cache exists on disk
    store._load_disk_cache()
    allowed_periods = {"1h", "today", "7d", "30d", "all", "custom"}
    allowed_sources = {"all", "app", "cli"}
    try:
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            req_id = None
            try:
                req = json.loads(line)
                req_id = req.get("id")
                cmd = req.get("cmd", "query")
                if cmd == "warm":
                    store.load()
                    resp: dict[str, Any] = {"id": req_id, "ok": True}
                elif cmd == "get_settings":
                    resp = {"id": req_id, "ok": True, "data": load_ui_settings()}
                elif cmd == "save_settings":
                    updated = save_ui_settings(req.get("settings"), reset=bool(req.get("reset")))
                    resp = {"id": req_id, "ok": True, "data": updated}
                else:
                    period = req.get("period", "7d")
                    if period == "default" or not period:
                        period = load_ui_settings().get("default_period", "7d")
                    if period not in allowed_periods:
                        period = "7d"
                    source = req.get("source", "all")
                    if source not in allowed_sources:
                        source = "all"
                    start_date = req.get("start") or None
                    end_date = req.get("end") or None
                    req_model = req.get("model") or None
                    req_query = req.get("q") or None
                    req_device = str(req.get("device") or "all").strip() or "all"
                    limit = number(req.get("limit", 0))
                    if req.get("ensure_page_fit") and limit > 0:
                        limit = max(limit, int(load_ui_settings().get("rows_per_page", 15)))
                    offset = number(req.get("offset", 0))
                    include_reconcile = bool(req.get("include_reconcile", True))
                    include_intervals = bool(req.get("include_intervals", False))
                    include_traffic = bool(req.get("include_traffic", True))
                    payload = store.query_report(
                        period,
                        source,
                        start_date=start_date,
                        end_date=end_date,
                        limit=limit,
                        offset=offset,
                        req_model=req_model,
                        req_query=req_query,
                        device=req_device,
                        include_reconcile=include_reconcile,
                        include_intervals=include_intervals,
                        include_traffic=include_traffic,
                    )
                    resp = {"id": req_id, "ok": True, "data": payload}
            except Exception as exc:
                resp = {"id": req_id, "ok": False, "error": _safe_error_text(exc)}
            try:
                out_line = json.dumps(resp, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
            except ValueError:
                # Defensive fallback if any unexpected non-finite float entered payload
                def _clean_nan(obj: Any) -> Any:
                    if isinstance(obj, float):
                        return obj if math.isfinite(obj) else 0.0
                    if isinstance(obj, dict):
                        return {k: _clean_nan(v) for k, v in obj.items()}
                    if isinstance(obj, list):
                        return [_clean_nan(v) for v in obj]
                    return obj
                out_line = json.dumps(_clean_nan(resp), ensure_ascii=False, separators=(",", ":"), allow_nan=False)
            out_line = out_line.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
            try:
                sys.stdout.write(out_line + "\n")
                sys.stdout.flush()
            except BrokenPipeError:
                return 0
    finally:
        # Disarm SIGTERM/SIGINT while flushing disk cache so graceful idle sleep never bisects os.replace()
        try:
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
            signal.signal(signal.SIGINT, signal.SIG_IGN)
        except (ValueError, OSError):
            pass
        store.flush_disk_cache()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Report local Antigravity Gemini usage")
    parser.add_argument("--period", choices=("1h", "today", "7d", "30d", "all", "custom", "default"), default="7d")
    parser.add_argument("--start", default=None, help="Custom inclusive start date (YYYY-MM-DD)")
    parser.add_argument("--end", default=None, help="Custom inclusive end date (YYYY-MM-DD)")
    parser.add_argument("--source", choices=("all", "app", "cli"), default="all")
    parser.add_argument("--device", default="all", help="Device filter: all, local, or a specific device_id")
    parser.add_argument("--model", default=None, help="Optional served model filter for requests")
    parser.add_argument("--q", default=None, help="Optional search query filter for requests")
    parser.add_argument("--limit", type=int, default=0, help="Max recent requests in JSON output (0 = all)")
    parser.add_argument("--offset", type=int, default=0, help="Zero-based offset for requests slice in JSON output")
    parser.add_argument("--json", action="store_true", dest="as_json")
    parser.add_argument("--quota", action="store_true", help="Query cached/live server quota via official agy CLI")
    parser.add_argument("--sync-drive", action="store_true", help="Sync per-device usage & quota ledger with Google Drive via official gdrive CLI")
    parser.add_argument("--sync-status", action="store_true", help="Print cached Google Drive sync status JSON")
    parser.add_argument("--reconcile", action="store_true", help="Print multi-device quota reconciliation report")
    parser.add_argument("--no-reconcile", action="store_true", help="Skip multi-device quota reconciliation computation in --json output")
    parser.add_argument("--no-traffic", action="store_true", help="Omit detailed Drive sync traffic history from --json output")
    parser.add_argument("--include-intervals", action="store_true", help="Include legacy raw intervals array alongside episodes in reconciliation JSON")
    parser.add_argument("--force", action="store_true", help="Bypass cache/interval TTL when used with --quota or --sync-drive")
    parser.add_argument("--activity-sig", default=None, help="Optional local session activity signature for quota caching")
    parser.add_argument("--worker", action="store_true", help="Run persistent stdin/stdout JSON worker")
    args = parser.parse_args()
    if args.worker:
        return run_worker()
    if args.quota:
        _install_cli_signal_handlers()
        print(
            json.dumps(
                fetch_server_quota(force=args.force, activity_sig=args.activity_sig),
                ensure_ascii=False,
                separators=(",", ":"),
            )
        )
        return 0
    if args.sync_drive:
        _install_cli_signal_handlers()
        print(
            json.dumps(
                sync_google_drive(force=args.force),
                ensure_ascii=False,
                separators=(",", ":"),
            )
        )
        return 0
    if args.sync_status:
        print(
            json.dumps(
                read_drive_sync_status(include_traffic=not args.no_traffic),
                ensure_ascii=False,
                separators=(",", ":"),
            )
        )
        return 0
    if args.reconcile:
        report = _DEFAULT_STORE.query_report("7d", "all", limit=1, include_reconcile=True, include_intervals=True)
        recon = report.get("reconciliation") or {}
        if args.as_json:
            print(json.dumps(recon, ensure_ascii=False, separators=(",", ":")))
        else:
            settle_sec = int(recon.get("settle_sec") or RECONCILE_SETTLE_DEFAULT_SEC)
            settle_min = max(1, round(settle_sec / 60))
            cal_grade_labels = {
                "confirmed": "已确认",
                "calibrated": "已校准",
                "partial": "估算",
                "active": "进行中",
                "unaccounted": "未同步设备?",
            }
            lines = [
                "## Antigravity 多设备额度对账",
                "",
                f"设备数：`{len(report.get('devices') or [])}` · 额度快照：`{recon.get('snapshots_total', 0)}`（本机 {recon.get('local_snapshots', 0)} / 远端 {recon.get('peer_snapshots', 0)}） · 静默校准门槛：`{settle_min} 分钟`",
                "",
                "> 服务端每 1% 并非严格线性 API 折算，且计费存在延时；以下以静默空白期夹逼校准区间为主参考，仅作区间量级估算。",
                "",
            ]
            for s in recon.get("series") or []:
                cal = s.get("calibration_summary") or {}
                mode = cal.get("mode") or "empty"
                ep_drop = cal.get("total_drop_pct") if cal.get("total_drop_pct") is not None else s.get("total_drop_pct", 0)
                if mode == "calibrated" and cal.get("calibrated_avg_cost_per_pct") is not None:
                    cpp = f"${cal['calibrated_avg_cost_per_pct']:.2f}/1%（已校准 {cal.get('calibrated_count', 0)} 段）"
                    if cal.get("cost_per_pct_min") is not None and cal.get("cost_per_pct_max") is not None:
                        cpp += f" · 区间 ${cal['cost_per_pct_min']:.2f}–${cal['cost_per_pct_max']:.2f}"
                    full_c = f"≈ ${cal['calibrated_est_full_window_cost']:.1f}" if cal.get("calibrated_est_full_window_cost") is not None else "—"
                else:
                    p_cpp = cal.get("provisional_avg_cost_per_pct")
                    if p_cpp is None:
                        p_cpp = s.get("avg_cost_per_pct")
                    p_full = cal.get("provisional_est_full_window_cost")
                    if p_full is None:
                        p_full = s.get("est_full_window_cost")
                    cpp = f"${p_cpp:.2f}/1%（未校准参考）" if p_cpp is not None else "—"
                    full_c = f"≈ ${p_full:.1f}" if p_full is not None else "—"
                lines.append(
                    f"### {s['group_name']} · {s['window']}（剩余 {s['current_pct']}% · 追踪扣减 {ep_drop}% · {cpp} · 满窗参考 {full_c}）"
                )
                unacc_ep = cal.get("unaccounted_count")
                if unacc_ep is None:
                    unacc_ep = s.get("unaccounted_count", 0)
                if unacc_ep:
                    lines.append(f"> 发现 {unacc_ep} 段校准区间缺少匹配记录（疑似未同步设备消耗）。")
                lines.append("")
                rows_ep = s.get("episodes") or s.get("intervals") or []
                if rows_ep:
                    lines.append("| 时间段 | 额度变化 | 请求 | Token | 估算费用 | $/1% | 校准状态 |")
                    lines.append("| --- | --- | ---: | ---: | ---: | ---: | --- |")
                    for iv in rows_ep[:15]:
                        t_span = f"{iv['start_iso'][5:16]} ~ {iv['end_iso'][5:16]}"
                        if iv["kind"] == "reset":
                            lines.append(f"| {t_span} | {iv['from_pct']}% → {iv['to_pct']}% | — | — | — | — | 额度重置 |")
                        else:
                            iv_cpp = f"${iv['cost_per_pct']:.2f}" if iv.get("cost_per_pct") is not None else "—"
                            grade = iv.get("calibration")
                            st = cal_grade_labels.get(grade, "已对账" if iv.get("status") == "matched" else "未同步设备?")
                            sub_c = int(iv.get("sub_count") or 0)
                            if sub_c > 1:
                                st = f"{st}（含 {sub_c} 次跳变）"
                            fp = iv.get("from_pct_exact", iv["from_pct"])
                            tp = iv.get("to_pct_exact", iv["to_pct"])
                            lines.append(
                                f"| {t_span} | {fp:.2f}% → {tp:.2f}% (-{iv['drop_pct']}%) | {iv['requests']} | {compact(iv['tokens'])} | ${iv['cost']:.2f} | {iv_cpp} | {st} |"
                            )
                    lines.append("")
            print("\n".join(lines))
        return 0
    eff_period = load_ui_settings().get("default_period", "7d") if args.period == "default" else args.period
    if args.as_json:
        print(
            json.dumps(
                _DEFAULT_STORE.query_report(
                    eff_period,
                    args.source,
                    start_date=args.start,
                    end_date=args.end,
                    limit=args.limit,
                    offset=args.offset,
                    req_model=args.model,
                    req_query=args.q,
                    device=args.device,
                    include_reconcile=not args.no_reconcile,
                    include_intervals=args.include_intervals,
                    include_traffic=not args.no_traffic,
                ),
                ensure_ascii=False,
                separators=(",", ":"),
            )
        )
    else:
        report = _DEFAULT_STORE.query_report(
            eff_period,
            args.source,
            start_date=args.start,
            end_date=args.end,
            limit=args.limit if args.limit > 0 else 12,
            offset=args.offset,
            req_model=args.model,
            req_query=args.q,
            device=args.device,
            include_reconcile=False,
            include_traffic=False,
        )
        print(
            markdown(
                report,
                report.get("files", 0),
                report.get("errors", 0),
                report.get("side_question_duplicates", 0),
                device=report.get("device", "all"),
                devices=report.get("devices"),
                quota=report.get("quota"),
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
