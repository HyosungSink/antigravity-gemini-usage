#!/usr/bin/env python3
"""Read-only local Antigravity Gemini usage reporter.

The Antigravity app writes token counters into each conversation's
transcript_full.jsonl. This script intentionally avoids authentication files,
the network, and any credentials. Conversation databases are opened read-only
only to enrich model and timing fields.
"""

from __future__ import annotations

import argparse
from bisect import bisect_left
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any
from urllib.parse import quote


LONG_CONTEXT_THRESHOLD = 200_000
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
        "input_long": 3.0,
        "output_long": 11.25,
        "cache_read_long": 0.15,
        "cache_write_long": 3.0,
    },
    "gemini-4-neon": {
        "input": 3.0,
        "output": 15.0,
        "cache_read": 0.15,
        "cache_write": 3.0,
        "input_long": 6.0,
        "output_long": 22.5,
        "cache_read_long": 0.30,
        "cache_write_long": 6.0,
    },
    "gemini-4-carbon": {
        "input": 4.0,
        "output": 20.0,
        "cache_read": 0.2,
        "cache_write": 4.0,
        "input_long": 8.0,
        "output_long": 30.0,
        "cache_read_long": 0.4,
        "cache_write_long": 8.0,
    },
    "gemini-4-argon": {
        "input": 4.0,
        "output": 20.0,
        "cache_read": 0.2,
        "cache_write": 4.0,
        "input_long": 8.0,
        "output_long": 30.0,
        "cache_read_long": 0.4,
        "cache_write_long": 8.0,
    },
    "gemini-4-argon-trial": {
        "input": 4.0,
        "output": 20.0,
        "cache_read": 0.2,
        "cache_write": 4.0,
        "input_long": 8.0,
        "output_long": 30.0,
        "cache_read_long": 0.4,
        "cache_write_long": 8.0,
    },
}
# Underlying model pricing aliases (preserve served model names while pricing by base model)
PRICES["gemini-flash-worker-agy"] = dict(PRICES["gemini-4-hydrogen"])
PRICES["gemini-pro-orchestrator-g1-pro"] = dict(PRICES["gemini-4-argon"])
EFFORT_SUFFIX = re.compile(
    r"(?:-(?:tiered-)?|\s*\()(minimal|extra-low|low|medium|high|extra-high|xhigh)\)?$",
    re.I,
)
DEPLOYMENT_SUFFIX = re.compile(r"^(gemini-[^-]+-[^-]+)-[a-z]$", re.I)
TRIAL_SUFFIX = re.compile(r"^(gemini-[^-]+-[^-]+)-trial$", re.I)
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
    "gemini-flash-worker-agy": "gemini-4-hydrogen",
    "gemini-pro-orchestrator-g1-pro": "gemini-4-argon",
    "gemini-4-argon-trial": "gemini-4-argon",
}
SIDE_QUESTION_RE = re.compile(r'side_question_cascade_ids:"([^"]+)"')
OLD_CACHE_RE = re.compile(r"^records-cache-v\d+\.json$")
CACHE_VERSION = 10
SQLITE_IN_CHUNK = 500
RECENT_VOLATILE_SEC = 600
SHORT_DECODE_MS = 1000
THINKING_SHORT_DECODE_MS = 1500
TOOL_SHORT_DECODE_MS = 400
MAX_TTFT_RATIO = 0.90
QUOTA_CACHE_VERSION = 1
QUOTA_TTL_SEC = 300
QUOTA_FAIL_TTL_SEC = 300
QUOTA_UNAVAIL_TTL_SEC = 600
QUOTA_TIMEOUT_SEC = 25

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
}
_SETTINGS_CACHE: tuple[tuple[str, int, int] | None, dict[str, Any]] = (None, dict(DEFAULT_UI_SETTINGS))
_QUOTA_MEM_CACHE: tuple[tuple[str, int, int] | None, dict[str, Any] | None] = (None, None)


def extract_effort(raw: Any) -> str:
    text = str(raw or "").strip().lower()
    if not text:
        return ""
    match = EFFORT_SUFFIX.search(text)
    return match.group(1) if match else ""


def normalize_model(raw: Any) -> str:
    text = str(raw or "").strip().lower()
    if not text:
        return "unknown"
    text = EFFORT_SUFFIX.sub("", text).strip()
    model = re.sub(r"\s+", "-", text)
    if model in DISPLAY_MODEL_ALIASES:
        return DISPLAY_MODEL_ALIASES[model]
    trial_match = TRIAL_SUFFIX.match(model)
    if trial_match:
        model = trial_match.group(1)
    match = DEPLOYMENT_SUFFIX.match(model)
    return match.group(1) if match else model


def parse_time(raw: Any) -> datetime | None:
    if not isinstance(raw, str) or not raw:
        return None
    value = raw.strip().replace("Z", "+00:00")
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
    except (TypeError, ValueError):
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

    quoted = quote(str(database))
    ro_uri = f"file:{quoted}?mode=ro"
    immutable_uri = f"file:{quoted}?mode=ro&immutable=1"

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
            if _wal_absent_or_empty(database):
                imm_conn = None
                try:
                    imm_conn = sqlite3.connect(immutable_uri, uri=True, timeout=2.5)
                    imm_data = _query_database_connection(imm_conn, needed_steps)
                    # Re-verify no live WAL appeared mid-read; if it did, return data but don't cache it.
                    return imm_data, _wal_absent_or_empty(database)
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
    home = Path.home()
    return [
        (home / ".gemini" / "antigravity", "Antigravity", "app"),
        (home / ".gemini" / "antigravity-insiders", "Antigravity Insiders", "app"),
        (home / ".gemini" / "antigravity-cli", "Antigravity CLI", "cli"),
        (home / ".gemini" / "antigravity-acp", "Antigravity ACP", "cli"),
    ]


def transcript_files() -> list[tuple[Path, str, str, str]]:
    files: list[tuple[Path, str, str, str]] = []
    for root, agent, kind in _antigravity_roots():
        brain = root / "brain"
        try:
            with os.scandir(brain) as entries:
                for entry in entries:
                    if not entry.is_dir():
                        continue
                    file = Path(entry.path) / ".system_generated" / "logs" / "transcript_full.jsonl"
                    if file.is_file():
                        files.append((file, entry.name, agent, kind))
        except OSError:
            continue
    return files


def record_cost(model: str, inp: int, out: int, cache_read: int, cache_write: int) -> float | None:
    price = PRICES.get(model)
    if not price:
        return None
    is_long = (inp + cache_read + cache_write) > LONG_CONTEXT_THRESHOLD
    in_rate = price["input_long"] if is_long and "input_long" in price else price["input"]
    out_rate = price["output_long"] if is_long and "output_long" in price else price["output"]
    cr_rate = price["cache_read_long"] if is_long and "cache_read_long" in price else price["cache_read"]
    cw_rate = price["cache_write_long"] if is_long and "cache_write_long" in price else price["cache_write"]
    return (
        inp * in_rate
        + out * out_rate
        + cache_read * cr_rate
        + cache_write * cw_rate
    ) / 1_000_000


def _parse_file_checked(file: Path, conversation: str, agent: str, kind: str) -> tuple[list[dict[str, Any]], bool]:
    candidates: list[tuple[dict[str, Any], datetime, Any, bool]] = []
    needed_steps: set[int] = set()
    try:
        with file.open("rb") as handle:
            for raw_line in handle:
                if b'"output_tokens"' not in raw_line:
                    continue
                try:
                    item = json.loads(raw_line)
                except (json.JSONDecodeError, UnicodeDecodeError):
                    continue
                src = item.get("source")
                is_checkpoint = src == "SYSTEM" and item.get("type") == "CHECKPOINT"
                if src != "MODEL" and not is_checkpoint:
                    continue
                at = parse_time(item.get("created_at"))
                if at is None:
                    continue
                step = item.get("step_index")
                if isinstance(step, int):
                    needed_steps.add(step)
                candidates.append((item, at, step, is_checkpoint))
    except OSError:
        return [], False

    if not candidates:
        return [], True

    if needed_steps:
        database, db_ok = _database_info_checked(file, conversation, needed_steps, kind=kind)
    else:
        database, db_ok = {}, True

    latest: dict[str, dict[str, Any]] = {}
    step_slots: dict[int, list[str]] = {}
    raw_to_served_counts: dict[str, dict[str, int]] = {}
    for item, at, step, is_checkpoint in candidates:
        raw_model = item.get("model") if isinstance(item.get("model"), str) else ""
        if not raw_model and is_checkpoint:
            raw_model = "checkpoint"
        model = normalize_model(raw_model) if raw_model and raw_model != "checkpoint" else "unknown"
        effort = extract_effort(raw_model)
        inp = number(item.get("input_tokens"))
        out = number(item.get("output_tokens"))
        cache_read = number(item.get("cache_read_tokens", item.get("cache_read", 0)))
        cache_write = number(item.get("cache_write_tokens", item.get("cache_write", 0)))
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
        if from_database and from_database.get("model"):
            model = from_database["model"]
            if raw_model and raw_model != "checkpoint":
                counts = raw_to_served_counts.setdefault(raw_model, {})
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

        # Classify decode vs end-to-end speed cleanly:
        # 1. Tool-only turns (no visible content, with tool_calls) buffer function-call JSON
        #    arguments server-side until completion (including turns with only a tiny thinking
        #    summary flushed at the end). Clear distorted TTFT, measure end-to-end throughput,
        #    and exclude from steady-state speed aggregates.
        # 2. Regular replies with silent thinking (no streamed thinking summary) finish all
        #    thinking_tokens before first_token_at (TTFT), so only answer_tokens stream during
        #    decode_ms — use answer_tokens as the decode-speed numerator (billing/output totals
        #    still count full output).
        # 3. Short-tail decode windows (<1s decode, >90% TTFT ratio, or <1.5s post-summary
        #    decode when thinking summary buffers the first ~170-200 tokens) are dominated by
        #    first-chunk / summary buffering. Keep their real TTFT intact, show honest
        #    end-to-end throughput in Requests, and exclude them from steady-state speed stats.
        has_thinking_summary = bool(item.get("thinking"))
        has_tool_no_content = (
            not is_checkpoint
            and bool(item.get("tool_calls"))
            and not item.get("content")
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
            raw_ttft_ms = round((first - at).total_seconds() * 1000) if (first and first >= at) else 0
            raw_decode_ms = (duration_ms - raw_ttft_ms) if (duration_ms > 0 and raw_ttft_ms > 0) else 0
            ttft_ratio = (raw_ttft_ms / duration_ms) if (duration_ms > 0 and raw_ttft_ms > 0) else 0.0
            if not is_e2e_tool and has_tool_no_content and duration_ms > 0 and raw_ttft_ms > 0:
                if raw_decode_ms < TOOL_SHORT_DECODE_MS or ttft_ratio > MAX_TTFT_RATIO:
                    is_e2e_tool = True
            if is_e2e_tool:
                if duration_ms >= 100 and out > 0:
                    speed = out / (duration_ms / 1000)
                    speed_kind = "tool_e2e"
            elif duration_ms > 0:
                ttft_ms = raw_ttft_ms
                if raw_ttft_ms == 0:
                    if duration_ms >= 100 and out > 0:
                        speed = out / (duration_ms / 1000)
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
                        or (silent_thinking_split and answer_tokens <= 0)
                    )
                    if is_short_tail:
                        if duration_ms >= 100 and out > 0:
                            speed = out / (duration_ms / 1000)
                            speed_kind = "short_e2e"
                    elif decode_num > 0:
                        speed = decode_num / (raw_decode_ms / 1000)
                        speed_output = decode_num
                        speed_kind = "decode_answer" if silent_thinking_split else "decode"
        is_speed_e2e = bool(speed > 0 and speed_kind in ("tool_e2e", "short_e2e", "no_ttft_e2e"))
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
        }
        if response:
            if isinstance(step, int) and step in step_slots:
                # Drop any superseded streaming progress line for the same step within <=5s
                remaining_slots = []
                for existing_key in step_slots[step]:
                    prev = latest.get(existing_key)
                    if (
                        prev is not None
                        and abs(prev["ts"] - record["ts"]) <= 5
                        and (
                            prev["model"] == record["model"]
                            or prev["model"] == "unknown"
                            or record["model"] == "unknown"
                        )
                        and record["output"] >= prev["output"]
                    ):
                        latest.pop(existing_key, None)
                    else:
                        remaining_slots.append(existing_key)
                step_slots[step] = remaining_slots
            key = f"{conversation}:response:{response}"
            latest[key] = record
        elif isinstance(step, int):
            # Merge streaming progress updates for the same step (<= 5s apart, compatible model, monotonic output),
            # while keeping distinct rolled-back/retried calls that reuse the same step_index later.
            matched_key = None
            for existing_key in step_slots.get(step, ()):
                prev = latest.get(existing_key)
                if (
                    prev is not None
                    and abs(prev["ts"] - record["ts"]) <= 5
                    and (
                        prev["model"] == record["model"]
                        or prev["model"] == "unknown"
                        or record["model"] == "unknown"
                    )
                    and record["output"] >= prev["output"]
                ):
                    matched_key = existing_key
                    break
            if matched_key is not None:
                latest[matched_key] = record
            else:
                slot_idx = len(step_slots.get(step, ()))
                key = f"{conversation}:{step}:{slot_idx}"
                step_slots.setdefault(step, []).append(key)
                latest[key] = record
        else:
            key = f"{conversation}:{at.isoformat()}"
            latest[key] = record

    parsed_list = list(latest.values())
    # Reuse the same conversation's observed raw_model -> served_model mapping for rolled-back calls
    # that missed DB enrichment (prevents splitting e.g. gemini-4-argon vs gemini-4-argon-trial).
    if raw_to_served_counts:
        raw_to_served = {
            rm: max(counts.items(), key=lambda kv: kv[1])[0]
            for rm, counts in raw_to_served_counts.items()
        }
        for r in parsed_list:
            if not r["response"] and r["duration_ms"] == 0 and r["raw_model"] in raw_to_served:
                mapped = raw_to_served[r["raw_model"]]
                if mapped != r["model"]:
                    r["model"] = mapped
                    r["cost"] = record_cost(r["model"], r["input"], r["output"], r["cache_read"], r["cache_write"])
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

    # If a conversation with a matching DB has a RECENT step (<10m old) without DB timings yet
    # (Antigravity writes transcript_full.jsonl slightly before flushing conversations/<id>.db),
    # mark it non-cacheable so subsequent refreshes automatically pick up flushed timings —
    # without letting old permanently-rolled-back steps prevent caching.
    cacheable = db_ok
    now_ts = time.time()
    if cacheable and any(r["duration_ms"] == 0 and (now_ts - r["ts"]) < RECENT_VOLATILE_SEC for r in parsed_list):
        db_path = _conversation_db_path(file, conversation)
        if db_path is not None and (db_path.is_file() or kind == "app"):
            cacheable = False
    return parsed_list, cacheable


def parse_file(file: Path, conversation: str, agent: str, kind: str) -> list[dict[str, Any]]:
    records, _ = _parse_file_checked(file, conversation, agent, kind)
    return records


def _stat_pair(path: Path | None) -> tuple[int, int]:
    if path is None:
        return (0, 0)
    try:
        st = os.stat(path)
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return (0, 0)


def _file_signature(file: Path, conversation: str, kind: str) -> list[int]:
    j_mtime, j_size = _stat_pair(file)
    db = _conversation_db_path(file, conversation)
    d_mtime, d_size = _stat_pair(db)
    wal = Path(f"{db}-wal") if db is not None else None
    w_mtime, w_size = _stat_pair(wal)
    return [j_mtime, j_size, d_mtime, d_size, w_mtime, w_size]


def _cache_file_path() -> Path | None:
    override = os.environ.get("ANTIGRAVITY_USAGE_CACHE_DIR")
    if override is not None:
        cleaned = override.strip()
        if not cleaned or cleaned.lower() in ("0", "none", "off", "false"):
            return None
        return Path(cleaned) / f"records-cache-v{CACHE_VERSION}.json"
    xdg = os.environ.get("XDG_CACHE_HOME")
    base = Path(xdg) if xdg else Path.home() / ".cache"
    return base / "antigravity-gemini-usage" / f"records-cache-v{CACHE_VERSION}.json"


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
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".settings-", suffix=".tmp", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(updated, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
            os.replace(tmp_name, path)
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
    override = os.environ.get("ANTIGRAVITY_USAGE_CACHE_DIR")
    if override is not None:
        cleaned = override.strip()
        if not cleaned or cleaned.lower() in ("0", "none", "off", "false"):
            return None
        return Path(cleaned) / f"quota-cache-v{QUOTA_CACHE_VERSION}.json"
    xdg = os.environ.get("XDG_CACHE_HOME")
    base = Path(xdg) if xdg else Path.home() / ".cache"
    return base / "antigravity-gemini-usage" / f"quota-cache-v{QUOTA_CACHE_VERSION}.json"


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
                return str(path)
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
    return None


def _parse_agy_usage_output(stdout: str, stderr: str, returncode: int) -> dict[str, Any]:
    combined = f"{stdout or ''}\n{stderr or ''}"
    low_combined = combined.lower()
    if "usage of agy:" in low_combined or "unknown command" in low_combined or "unknown subcommand" in low_combined:
        return {"status": "unavailable", "reason": "cli_outdated", "groups": []}

    payload = _extract_json_object(stdout)
    if payload is None:
        if any(tok in low_combined for tok in ("api key", "not signed in", "not logged in", "unauthenticated", "login")):
            return {"status": "unavailable", "reason": "not_supported_auth", "groups": []}
        return {
            "status": "error",
            "reason": f"invalid_output_rc_{returncode}",
            "message": (stderr or stdout or "").strip()[:240],
            "groups": [],
        }

    status_str = str(payload.get("status") or "").upper()
    resp_text = str(payload.get("response") or "").strip()
    cmd = payload.get("command") if isinstance(payload.get("command"), dict) else {}
    data = cmd.get("data") if isinstance(cmd.get("data"), dict) else {}

    if status_str and status_str != "SUCCESS":
        err_msg = str(payload.get("error") or resp_text or stderr or "").strip()
        low_err = err_msg.lower()
        if any(tok in low_err for tok in ("api key", "not signed in", "not logged in", "unauthenticated", "login", "not available")):
            return {"status": "unavailable", "reason": "not_supported_auth", "message": err_msg[:240], "groups": []}
        return {"status": "error", "reason": "command_failed", "message": err_msg[:240], "groups": []}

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
            return {"status": "unavailable", "reason": "not_supported_auth", "message": resp_text[:240], "groups": []}
        summary_text = resp_text[:240]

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
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".quota-", suffix=".tmp", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
            os.replace(tmp_name, path)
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


def _decorate_quota_snapshot(raw: dict[str, Any], now_ts: float | None = None) -> dict[str, Any]:
    ts_now = time.time() if now_ts is None else now_ts
    attempt_ts = float(raw.get("last_attempt_at") or raw.get("fetched_at") or 0)
    ttl = int(raw.get("ttl_sec") or QUOTA_TTL_SEC)
    age_sec = max(0, round(ts_now - float(raw.get("fetched_at") or attempt_ts))) if (raw.get("fetched_at") or attempt_ts) else 0
    needs_refresh = (ts_now - attempt_ts) >= ttl if attempt_ts > 0 else True
    out = dict(raw)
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


def _quota_reset_passed(raw: dict[str, Any], now_ts: float) -> bool:
    if raw.get("status") != "ok":
        return False
    fetched_ts = float(raw.get("fetched_at") or 0)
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
                if rt_ts <= now_ts and fetched_ts < rt_ts:
                    return True
    return False


def fetch_server_quota(force: bool = False, activity_sig: str | None = None) -> dict[str, Any]:
    """Safely query server quota via official `agy usage --json` with disk caching."""
    now_ts = time.time()
    cached = _read_raw_quota_cache()
    eff_sig = (activity_sig or "").strip()
    if not force and cached is not None:
        decorated = _decorate_quota_snapshot(cached, now_ts)
        if not decorated["needs_refresh"]:
            return decorated
        # No new local session records & no reset boundary crossed -> do NOT spin idly.
        if (
            cached.get("status") == "ok"
            and eff_sig
            and cached.get("activity_sig") == eff_sig
            and not _quota_reset_passed(cached, now_ts)
        ):
            decorated["needs_refresh"] = False
            decorated["stale"] = False
            return decorated

    if not eff_sig:
        try:
            all_recs, _, _, _ = _DEFAULT_STORE.load()
            eff_sig = _records_activity_sig(all_recs)
        except Exception:
            eff_sig = ""
        if (
            not force
            and cached is not None
            and cached.get("status") == "ok"
            and eff_sig
            and cached.get("activity_sig") == eff_sig
            and not _quota_reset_passed(cached, now_ts)
        ):
            decorated = _decorate_quota_snapshot(cached, now_ts)
            decorated["needs_refresh"] = False
            decorated["stale"] = False
            return decorated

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
    try:
        proc = subprocess.run(
            [agy_bin, "usage", "--json"],
            capture_output=True,
            text=True,
            timeout=QUOTA_TIMEOUT_SEC,
            stdin=subprocess.DEVNULL,
            check=False,
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000)
        parsed = _parse_agy_usage_output(proc.stdout or "", proc.stderr or "", proc.returncode)
    except subprocess.TimeoutExpired:
        elapsed_ms = round((time.perf_counter() - t0) * 1000)
        parsed = {"status": "error", "reason": "timeout", "message": "agy usage timed out", "groups": []}
    except OSError as exc:
        elapsed_ms = round((time.perf_counter() - t0) * 1000)
        parsed = {"status": "error", "reason": "exec_error", "message": str(exc)[:240], "groups": []}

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
            "ttl_sec": QUOTA_TTL_SEC,
            "elapsed_ms": elapsed_ms,
            "activity_sig": eff_sig,
            "description": parsed.get("description", ""),
            "summary_text": parsed.get("summary_text", ""),
            "groups": parsed.get("groups", []),
            "stale": False,
        }
        _write_quota_cache(result)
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
    records: list[dict[str, Any]] = []
    append = records.append
    fromtimestamp = datetime.fromtimestamp
    for row in rows:
        ts = float(row[0])
        # Use OS historical DST rules for each timestamp rather than a single fixed offset.
        at = fromtimestamp(ts).astimezone()
        model = row[2]
        raw_model = row[3]
        inp = int(row[4])
        out = int(row[5])
        cache_read = int(row[6])
        cache_write = int(row[7])
        append(
            {
                "time": at,
                "ts": ts,
                "day": at.date().isoformat(),
                "agent": agent,
                "kind": kind,
                "conversation": conversation,
                "step": row[1],
                "model": model,
                "raw_model": raw_model,
                "effort": extract_effort(raw_model),
                "input": inp,
                "output": out,
                "thinking_tokens": int(row[13]) if len(row) > 13 else 0,
                "answer_tokens": int(row[14]) if len(row) > 14 else 0,
                "cache_read": cache_read,
                "cache_write": cache_write,
                "cost": record_cost(model, inp, out, cache_read, cache_write),
                "ttft_ms": int(row[8]),
                "duration_ms": int(row[9]),
                "speed": float(row[10]),
                "speed_output": int(row[15]) if len(row) > 15 else 0,
                "speed_kind": str(row[16]) if len(row) > 16 else "",
                "speed_e2e": bool(row[12]) if len(row) > 12 else False,
                "response": row[11],
            }
        )
    return sig, records


def _current_tz_sig() -> tuple[Any, ...]:
    now = datetime.now().astimezone()
    return (time.tzname, time.timezone, time.altzone, now.utcoffset())


class UsageStore:
    """In-memory + compact disk-backed incremental conversation cache."""

    def __init__(self, async_save: bool = False) -> None:
        self._async_save = async_save
        self._save_lock = threading.Lock()
        self._save_gen = 0
        self._disk_loaded = False
        self._tz_sig = _current_tz_sig()
        self._entries: dict[str, tuple[list[int], list[dict[str, Any]]]] = {}
        self._serialized: dict[str, dict[str, Any]] = {}
        self._links_sig: tuple[tuple[str, int, int], ...] | None = None
        self._links_cache: dict[str, set[str]] = {}
        self._dedup_cache: tuple[list[dict[str, Any]], int, int, int] | None = None
        self._dedup_links_sig: tuple[tuple[str, int, int], ...] | None = None
        self._gemini_sorted: list[dict[str, Any]] = []
        self._gemini_ts: list[float] = []
        self._activity_sig: str = "0:0"
        self._data_bounds: dict[str, str] | None = None
        self._data_bounds_by_source: dict[str, dict[str, str]] = {}
        self._heatmap_cache: dict[tuple[str, str], dict[str, Any]] = {}

    def _cleanup_old_caches(self, cache_path: Path) -> None:
        try:
            with os.scandir(cache_path.parent) as entries:
                for entry in entries:
                    if entry.name != cache_path.name and OLD_CACHE_RE.match(entry.name):
                        try:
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
        if cache_path.is_file():
            self._cleanup_old_caches(cache_path)
        else:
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
                cache_path.parent.mkdir(parents=True, exist_ok=True)
                fd, tmp_name = tempfile.mkstemp(prefix=".cache-", suffix=".tmp", dir=str(cache_path.parent))
                try:
                    with os.fdopen(fd, "w", encoding="utf-8") as handle:
                        handle.write(data)
                    os.replace(tmp_name, cache_path)
                    self._cleanup_old_caches(cache_path)
                except Exception:
                    try:
                        os.unlink(tmp_name)
                    except OSError:
                        pass
                    raise
            except OSError:
                pass

    def _save_disk_cache(self) -> None:
        cache_path = _cache_file_path()
        if cache_path is None:
            return
        self._save_gen += 1
        gen = self._save_gen
        snapshot = {"version": CACHE_VERSION, "files": dict(self._serialized)}
        if self._async_save:
            def _bg_write() -> None:
                if gen < self._save_gen:
                    return
                try:
                    data = json.dumps(snapshot, separators=(",", ":"), ensure_ascii=False)
                except (TypeError, ValueError):
                    return
                self._write_cache_bytes(cache_path, data, gen=gen)

            threading.Thread(target=_bg_write, daemon=True).start()
        else:
            try:
                data = json.dumps(snapshot, separators=(",", ":"), ensure_ascii=False)
            except (TypeError, ValueError):
                return
            self._write_cache_bytes(cache_path, data, gen=gen)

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
        for _, recs in self._entries.values():
            for r in recs:
                at = fromtimestamp(r["ts"]).astimezone()
                r["time"] = at
                r["day"] = at.date().isoformat()
        self._dedup_cache = None
        self._heatmap_cache.clear()
        return True

    def load(self) -> tuple[list[dict[str, Any]], int, int, int]:
        self._load_disk_cache()
        tz_changed = self._refresh_local_days_if_tz_changed()
        files = transcript_files()
        seen_keys: set[str] = set()
        dirty: list[tuple[str, list[int], Path, str, str, str]] = []
        records: list[dict[str, Any]] = []
        errors = 0

        for file, conversation, agent, kind in files:
            key = str(file)
            seen_keys.add(key)
            sig = _file_signature(file, conversation, kind)
            cached = self._entries.get(key)
            if cached is not None and cached[0] == sig:
                records.extend(cached[1])
            else:
                dirty.append((key, sig, file, conversation, agent, kind))

        cache_changed = False
        stale_keys = [key for key in self._entries if key not in seen_keys]
        for key in stale_keys:
            self._entries.pop(key, None)
            self._serialized.pop(key, None)
            cache_changed = True

        if dirty:
            if len(dirty) >= 6:
                workers = min(8, len(dirty), (os.cpu_count() or 4))

                def _parse_job(item: tuple[str, list[int], Path, str, str, str]):
                    key, sig, fpath, conv, ag, kd = item
                    try:
                        parsed_recs, cacheable = _parse_file_checked(fpath, conv, ag, kd)
                        return key, sig, conv, ag, kd, parsed_recs, cacheable, False
                    except Exception:
                        return key, sig, conv, ag, kd, [], False, True

                with ThreadPoolExecutor(max_workers=workers) as pool:
                    for key, sig, conv, ag, kd, parsed, cacheable, failed in pool.map(_parse_job, dirty):
                        if failed:
                            errors += 1
                            continue
                        records.extend(parsed)
                        if cacheable:
                            self._entries[key] = (sig, parsed)
                            self._serialized[key] = _serialize_records_compact(sig, ag, kd, conv, parsed)
                            cache_changed = True
            else:
                for key, sig, fpath, conv, ag, kd in dirty:
                    try:
                        parsed, cacheable = _parse_file_checked(fpath, conv, ag, kd)
                    except Exception:
                        errors += 1
                        continue
                    records.extend(parsed)
                    if cacheable:
                        self._entries[key] = (sig, parsed)
                        self._serialized[key] = _serialize_records_compact(sig, ag, kd, conv, parsed)
                        cache_changed = True

        links = self.get_side_question_links()
        if (
            not dirty
            and not stale_keys
            and not tz_changed
            and self._dedup_cache is not None
            and self._dedup_links_sig == self._links_sig
            and self._dedup_cache[1] == len(files)
        ):
            return self._dedup_cache

        if cache_changed:
            self._save_disk_cache()

        records, side_duplicates = deduplicate_side_questions(records, links)
        result = (records, len(files), errors, side_duplicates)
        self._dedup_cache = result
        self._dedup_links_sig = self._links_sig
        self._activity_sig = _records_activity_sig(records)
        gemini_recs = [r for r in records if r["model"].startswith("gemini")]
        for r in gemini_recs:
            if "ts" not in r:
                r["ts"] = r["time"].timestamp()
        gemini_recs.sort(key=lambda r: r["ts"])
        self._gemini_sorted = gemini_recs
        self._gemini_ts = [r["ts"] for r in gemini_recs]
        bounds_by_source: dict[str, dict[str, str]] = {}
        if gemini_recs:
            bounds_by_source["all"] = {
                "min_day": gemini_recs[0]["day"],
                "max_day": gemini_recs[-1]["day"],
            }
            for kind_key in ("app", "cli"):
                first_day = None
                last_day = None
                for r in gemini_recs:
                    if r["kind"] == kind_key:
                        if first_day is None:
                            first_day = r["day"]
                        last_day = r["day"]
                if first_day is not None and last_day is not None:
                    bounds_by_source[kind_key] = {"min_day": first_day, "max_day": last_day}
        self._data_bounds_by_source = bounds_by_source
        self._data_bounds = bounds_by_source.get("all")
        self._heatmap_cache.clear()
        return result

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
    ) -> dict[str, Any]:
        records, files, errors, side_duplicates = self.load()
        now = datetime.now().astimezone()
        today = now.replace(hour=0, minute=0, second=0, microsecond=0)
        today_iso = today.date().isoformat()
        hm_key = (today_iso, source)
        heatmap = self._heatmap_cache.get(hm_key)
        if heatmap is None:
            heatmap = _build_heatmap_indexed(self._gemini_sorted, self._gemini_ts, now, source, weeks=12)
            self._heatmap_cache[hm_key] = heatmap
        data = aggregate_indexed(
            self._gemini_sorted,
            self._gemini_ts,
            self._data_bounds_by_source.get(source),
            heatmap,
            now,
            period,
            source,
            start_date=start_date,
            end_date=end_date,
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
            for child in children:
                for record in by_conversation.get(child, []):
                    duplicate = bool(record.get("response") and record["response"] in by_response)
                    if not duplicate:
                        duplicate = any(same_call(record, original) for original in main)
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
    if cost is None and record["model"] in PRICES:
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
            if record.get("speed_kind") in ("short_e2e", "no_ttft_e2e"):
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
    if ttft and ttft > 0:
        totals["_ttft_sum"] += ttft
        totals["_ttft_count"] += 1
    if dur and dur > 0:
        totals["_duration_sum"] += dur
        totals["_duration_count"] += 1


def finish(totals: dict[str, Any], total_tokens_for_share: int | None = None) -> dict[str, Any]:
    denominator = totals["input"] + totals["cache_read"]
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
    cleaned["avg_ttft_ms"] = round(totals.get("_ttft_sum", 0.0) / ttft_count) if ttft_count else 0
    cleaned["ttft_count"] = ttft_count
    cleaned["avg_duration_ms"] = round(totals.get("_duration_sum", 0.0) / duration_count) if duration_count else 0
    cleaned["duration_count"] = duration_count
    if total_tokens_for_share is not None:
        cleaned["share"] = cleaned["tokens"] / total_tokens_for_share if total_tokens_for_share else 0.0
    return cleaned


def _build_series(
    selected_asc: list[dict[str, Any]],
    model_order: list[str],
) -> dict[str, Any]:
    """Build ultra-compact columnar per-request time series sorted ascending by time."""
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
    first_ts = selected_asc[0].get("ts")
    if first_ts is None:
        first_ts = selected_asc[0]["time"].timestamp()
    t0 = round(first_ts * 1000)
    prev_ms = t0

    dt_arr: list[int] = []
    m_arr: list[int] = []
    tok_arr: list[int] = []
    cost_arr: list[int] = []
    sp_arr: list[int] = []
    tf_arr: list[int] = []
    dur_arr: list[int] = []
    ch_arr: list[int] = []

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
        if c is None and rec["model"] in PRICES:
            c = record_cost(rec["model"], inp, out, cr, cw)
        append_cost(round(c * 100_000) if c is not None else -1)
        sp = 0 if rec.get("speed_e2e") else rec.get("speed", 0)
        append_sp(round(sp) if sp and sp > 0 else 0)
        tf = rec.get("ttft_ms", 0)
        append_tf(int(tf) if tf and tf > 0 else 0)
        dur = rec.get("duration_ms", 0)
        append_dur(int(dur) if dur and dur > 0 else 0)
        ch_den = inp + cr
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
        day = rec["day"]
        entry = buckets.get(day)
        if entry is None:
            entry = [0, 0, 0.0]
            buckets[day] = entry
        entry[0] += 1
        entry[1] += rec["input"] + rec["output"] + rec["cache_read"] + rec["cache_write"]
        c = rec.get("cost")
        if c is None and rec["model"] in PRICES:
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
        if not rec["model"].startswith("gemini"):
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
        if c is None and rec["model"] in PRICES:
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
    total = empty_totals()
    models: dict[str, dict[str, Any]] = {}
    days: dict[str, dict[str, Any]] = {}
    conversations: set[str] = set()

    for record in selected_asc:
        add(total, record)
        conversations.add(record["conversation"])
        model = models.setdefault(record["model"], {"model": record["model"], **empty_totals()})
        add(model, record)
        day = days.setdefault(record["day"], {"day": record["day"], **empty_totals()})
        add(day, record)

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

    finished_total = finish(total)
    finished_total["conversations"] = len(conversations)
    finished_total["active_days"] = len(days)

    total_tokens = finished_total["tokens"]
    finished_models = sorted(
        (finish(value, total_tokens) for value in models.values()),
        key=lambda value: value["tokens"],
        reverse=True,
    )
    finished_days = [finish(days.get(day, {"day": day, **empty_totals()})) for day in day_names]
    series = _build_series(selected_asc, [m["model"] for m in finished_models])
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
        next_day = end_day_dt.date() + timedelta(days=1)
        end_exclusive = _local_midnight(next_day.year, next_day.month, next_day.day)
        lo = bisect_left(gemini_ts, start.timestamp())
        hi = bisect_left(gemini_ts, end_exclusive.timestamp())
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
    selected_asc = window if source == "all" else [r for r in window if r["kind"] == source]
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
        next_day = end_day_dt.date() + timedelta(days=1)
        end_exclusive = _local_midnight(next_day.year, next_day.month, next_day.day)
        effective_period = "custom"
    else:
        start = period_start(period, now)
        end_day_dt = today
        end_exclusive = None
        effective_period = period

    all_gemini_days: list[str] = []
    selected: list[dict[str, Any]] = []
    for record in records:
        if not record["model"].startswith("gemini"):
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
) -> dict[str, Any]:
    reqs = data["requests"]
    model_filter = (req_model or "").strip()
    query_filter = (req_query or "").strip().lower()
    if model_filter:
        reqs = [r for r in reqs if r["model"] == model_filter]
    if query_filter:
        reqs = [
            r
            for r in reqs
            if query_filter in (
                f"{r['model']} {r.get('raw_model', '')} {r.get('agent', '')} {r.get('effort', '')} {r.get('conversation', '')}"
            ).lower()
        ]
    matched_count = len(reqs)
    matched_summary = (
        {
            "requests": matched_count,
            "input": sum(r["input"] for r in reqs),
            "output": sum(r["output"] for r in reqs),
            "cache_write": sum(r["cache_write"] for r in reqs),
            "cache_read": sum(r["cache_read"] for r in reqs),
        }
        if (model_filter or query_filter)
        else None
    )
    safe_offset = max(0, int(offset or 0))
    if limit and limit > 0:
        reqs = reqs[safe_offset : safe_offset + limit]
    elif safe_offset > 0:
        reqs = reqs[safe_offset:]
    ui_settings = load_ui_settings()
    cached_quota = read_cached_quota() if ui_settings.get("show_server_quota", True) else None
    return {
        **data,
        "requests_matched": matched_count,
        "requests_offset": safe_offset,
        "requests_filter": {"model": model_filter, "q": (req_query or "").strip()},
        "requests_summary": matched_summary,
        "requests": [
            {key: value for key, value in record.items() if key not in ("response", "speed_output")}
            | {"time": record["time"].isoformat()}
            for record in reqs
        ],
        "files": files,
        "errors": errors,
        "side_question_duplicates": side_duplicates,
        "activity_sig": activity_sig if activity_sig is not None else _records_activity_sig(data["requests"]),
        "settings": ui_settings,
        "quota": cached_quota,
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


def markdown(data: dict[str, Any], files: int, errors: int, side_duplicates: int) -> str:
    total = data["totals"]
    speed_str = f"{total['avg_speed']:.0f} tok/s" if total.get("avg_speed") else "—"
    ttft_str = duration(total.get("avg_ttft_ms", 0))
    cost_suffix = "+" if total.get("cost_unknown") else ""
    period_label = (
        f"{data['start_date']} ~ {data['end_date']}"
        if data["period"] == "custom" and data.get("start_date")
        else data["period"]
    )
    lines = [
        "## Antigravity Gemini 本地用量",
        "",
        f"范围：`{period_label}` · 更新时间：`{data['generated_at']}` · 平均速度：`{speed_str}` · 首字平均：`{ttft_str}`",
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
        denominator = item["input"] + item["cache_read"]
        hit = item["cache_read"] / denominator if denominator else 0
        local_time = item["time"].strftime("%m-%d %H:%M:%S")
        speed = f"{item['speed']:.0f} tok/s" if item["speed"] else "—"
        lines.append(
            f"| {local_time} | {item['model']} | {compact(input_total)} | {compact(item['output'])} | {hit * 100:.2f}% | {duration(item['ttft_ms'])} | {duration(item['duration_ms'])} | {speed} |"
        )
    lines.extend(
        [
            "",
            f"> 读取 {files} 个本地会话文件。费用按 Antigravity 模型价格估算，Google 服务端剩余额度没有被查询。",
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
        parts = []
        if tool_ex:
            parts.append(f"纯工具 {tool_ex}")
        if short_ex:
            parts.append(f"短尾解码 {short_ex}")
        detail = f"（{' · '.join(parts)}）" if parts else ""
        lines.append(f"> 速度统计已扣除静默思考 Token，并排除 {speed_excluded} 次端到端/短尾请求{detail}。")
    return "\n".join(lines)


def run_worker() -> int:
    """Long-lived JSONL worker mode for instant (<10ms) queries from Node/Bun."""
    store = UsageStore(async_save=True)
    # Warm in-memory cache immediately on startup if cache exists on disk
    store._load_disk_cache()
    allowed_periods = {"1h", "today", "7d", "30d", "all", "custom"}
    allowed_sources = {"all", "app", "cli"}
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
                limit = number(req.get("limit", 0))
                if req.get("ensure_page_fit") and limit > 0:
                    limit = max(limit, int(load_ui_settings().get("rows_per_page", 15)))
                offset = number(req.get("offset", 0))
                payload = store.query_report(
                    period,
                    source,
                    start_date=start_date,
                    end_date=end_date,
                    limit=limit,
                    offset=offset,
                    req_model=req_model,
                    req_query=req_query,
                )
                resp = {"id": req_id, "ok": True, "data": payload}
        except Exception as exc:
            resp = {"id": req_id, "ok": False, "error": str(exc)}
        sys.stdout.write(json.dumps(resp, ensure_ascii=False, separators=(",", ":")) + "\n")
        sys.stdout.flush()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Report local Antigravity Gemini usage")
    parser.add_argument("--period", choices=("1h", "today", "7d", "30d", "all", "custom", "default"), default="7d")
    parser.add_argument("--start", default=None, help="Custom inclusive start date (YYYY-MM-DD)")
    parser.add_argument("--end", default=None, help="Custom inclusive end date (YYYY-MM-DD)")
    parser.add_argument("--source", choices=("all", "app", "cli"), default="all")
    parser.add_argument("--model", default=None, help="Optional served model filter for requests")
    parser.add_argument("--q", default=None, help="Optional search query filter for requests")
    parser.add_argument("--limit", type=int, default=0, help="Max recent requests in JSON output (0 = all)")
    parser.add_argument("--offset", type=int, default=0, help="Zero-based offset for requests slice in JSON output")
    parser.add_argument("--json", action="store_true", dest="as_json")
    parser.add_argument("--quota", action="store_true", help="Query cached/live server quota via official agy CLI")
    parser.add_argument("--force", action="store_true", help="Bypass quota cache TTL when used with --quota")
    parser.add_argument("--activity-sig", default=None, help="Optional local session activity signature for quota caching")
    parser.add_argument("--worker", action="store_true", help="Run persistent stdin/stdout JSON worker")
    args = parser.parse_args()
    if args.worker:
        return run_worker()
    if args.quota:
        print(
            json.dumps(
                fetch_server_quota(force=args.force, activity_sig=args.activity_sig),
                ensure_ascii=False,
                separators=(",", ":"),
            )
        )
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
                ),
                ensure_ascii=False,
                separators=(",", ":"),
            )
        )
    else:
        records, files, errors, side_duplicates = load_records()
        data = aggregate(records, eff_period, args.source, start_date=args.start, end_date=args.end)
        if args.model or args.q:
            mf = (args.model or "").strip()
            qf = (args.q or "").strip().lower()
            reqs = data["requests"]
            if mf:
                reqs = [r for r in reqs if r["model"] == mf]
            if qf:
                reqs = [
                    r
                    for r in reqs
                    if qf in f"{r['model']} {r.get('raw_model', '')} {r.get('agent', '')} {r.get('effort', '')} {r.get('conversation', '')}".lower()
                ]
            data = {**data, "requests": reqs}
        print(markdown(data, files, errors, side_duplicates))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
