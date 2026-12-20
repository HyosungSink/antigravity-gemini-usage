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
import sqlite3
import sys
import tempfile
import threading
import time
from typing import Any
from urllib.parse import quote


PRICES: dict[str, dict[str, float]] = {
    "gemini-4-hydrogen": {"input": 1.5, "output": 7.5, "cache_read": 0.075, "cache_write": 1.5},
    "gemini-4-neon": {"input": 3.0, "output": 15.0, "cache_read": 0.15, "cache_write": 3.0},
    "gemini-4-carbon": {"input": 4.0, "output": 20.0, "cache_read": 0.2, "cache_write": 4.0},
    "gemini-4-argon": {"input": 4.0, "output": 20.0, "cache_read": 0.2, "cache_write": 4.0},
}
EFFORT_SUFFIX = re.compile(r"-(?:tiered-)?(minimal|extra-low|low|medium|high|extra-high|xhigh)$", re.I)
DEPLOYMENT_SUFFIX = re.compile(r"^(gemini-[^-]+-[^-]+)-[a-z]$", re.I)
SIDE_QUESTION_RE = re.compile(r'side_question_cascade_ids:"([^"]+)"')
CACHE_VERSION = 5
SQLITE_IN_CHUNK = 500
RECENT_VOLATILE_SEC = 600


def extract_effort(raw: Any) -> str:
    model = str(raw or "").strip().lower().replace(" ", "-")
    if not model:
        return ""
    match = EFFORT_SUFFIX.search(model)
    return match.group(1) if match else ""


def normalize_model(raw: Any) -> str:
    model = str(raw or "").strip().lower().replace(" ", "-")
    if not model:
        return "unknown"
    model = EFFORT_SUFFIX.sub("", model)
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
    offset = 0
    n = len(data)
    while offset < n:
        tag_item = _read_varint_pos(data, offset, n)
        if tag_item is None:
            return ""
        tag, offset = tag_item
        field = tag >> 3
        wire = tag & 7
        if field == 0:
            return ""
        if wire == 0:
            val_item = _read_varint_pos(data, offset, n)
            if val_item is None:
                return ""
            _, offset = val_item
        elif wire == 1:
            offset += 8
        elif wire == 2:
            len_item = _read_varint_pos(data, offset, n)
            if len_item is None:
                return ""
            length, offset = len_item
            end = offset + length
            if end > n:
                return ""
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
                                return name
                        so = send
                    elif swire == 5:
                        so += 4
                    else:
                        break
            offset = end
        elif wire == 5:
            offset += 4
        else:
            return ""
    return ""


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


def _database_info_checked(
    file: Path, conversation: str, needed_steps: set[int] | None = None
) -> tuple[dict[int, dict[str, Any]], bool]:
    database = _conversation_db_path(file, conversation)
    if database is None or not database.is_file():
        return {}, False
    if needed_steps is not None and not needed_steps:
        return {}, True

    uri = f"file:{quote(str(database))}?mode=ro"
    for attempt in range(2):
        connection = None
        try:
            connection = sqlite3.connect(uri, uri=True, timeout=2.5)
            connection.execute("PRAGMA query_only=ON")
            connection.execute("PRAGMA busy_timeout=2500")
            output: dict[int, dict[str, Any]] = {}
            needed_gens: set[int] = set()

            if needed_steps is None:
                rows = connection.execute(
                    "SELECT idx, metadata FROM steps WHERE step_type = 15 AND metadata IS NOT NULL ORDER BY idx"
                )
                for index, data in rows:
                    if not isinstance(data, bytes):
                        continue
                    info = protobuf_step(data)
                    if not info:
                        continue
                    needed_gens.add(int(info.get("generation", 0)))
                    output[int(index)] = info
            else:
                sorted_steps = sorted(needed_steps)
                for start in range(0, len(sorted_steps), SQLITE_IN_CHUNK):
                    chunk = sorted_steps[start : start + SQLITE_IN_CHUNK]
                    placeholders = ",".join("?" for _ in chunk)
                    rows = connection.execute(
                        f"SELECT idx, metadata FROM steps WHERE idx IN ({placeholders}) AND step_type = 15 AND metadata IS NOT NULL",
                        chunk,
                    )
                    for index, data in rows:
                        if not isinstance(data, bytes):
                            continue
                        info = protobuf_step(data)
                        if not info:
                            continue
                        needed_gens.add(int(info.get("generation", 0)))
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
                    model = generations.get(int(info.get("generation", 0)), "")
                    if model:
                        info["model"] = normalize_model(model)
            return output, True
        except sqlite3.OperationalError:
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


def transcript_files() -> list[tuple[Path, str, str, str]]:
    home = Path.home()
    roots = [
        (home / ".gemini" / "antigravity", "Antigravity", "app"),
        (home / ".gemini" / "antigravity-insiders", "Antigravity Insiders", "app"),
        (home / ".gemini" / "antigravity-cli", "Antigravity CLI", "cli"),
        (home / ".gemini" / "antigravity-acp", "Antigravity ACP", "cli"),
    ]
    files: list[tuple[Path, str, str, str]] = []
    for root, agent, kind in roots:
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
    return (
        inp * price["input"]
        + out * price["output"]
        + cache_read * price["cache_read"]
        + cache_write * price["cache_write"]
    ) / 1_000_000


def _parse_file_checked(file: Path, conversation: str, agent: str, kind: str) -> tuple[list[dict[str, Any]], bool]:
    candidates: list[tuple[dict[str, Any], datetime, Any]] = []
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
                if item.get("source") != "MODEL":
                    continue
                at = parse_time(item.get("created_at"))
                if at is None:
                    continue
                step = item.get("step_index")
                if isinstance(step, int):
                    needed_steps.add(step)
                candidates.append((item, at, step))
    except OSError:
        return [], False

    if not candidates:
        return [], True

    db_ok = True
    if kind == "app" and needed_steps:
        database, db_ok = _database_info_checked(file, conversation, needed_steps)
    else:
        database = {}
    latest: dict[str, dict[str, Any]] = {}
    for item, at, step in candidates:
        raw_model = item.get("model") if isinstance(item.get("model"), str) else ""
        model = normalize_model(raw_model)
        effort = extract_effort(raw_model)
        inp = number(item.get("input_tokens"))
        out = number(item.get("output_tokens"))
        cache_read = number(item.get("cache_read_tokens", item.get("cache_read", 0)))
        cache_write = number(item.get("cache_write_tokens", item.get("cache_write", 0)))
        if inp + out + cache_read + cache_write == 0:
            continue
        candidate_db = database.get(step) if isinstance(step, int) else None
        # Guard against conversation rollback/retry step_index reuse:
        # only enrich from DB when timestamp and output token count match the JSONL entry.
        from_database = None
        if candidate_db and candidate_db.get("time") is not None:
            dt_sec = abs((candidate_db["time"] - at).total_seconds())
            if dt_sec <= 5 and candidate_db.get("output", 0) == out:
                from_database = candidate_db
        if from_database and from_database.get("model"):
            model = from_database["model"]
        if from_database and from_database.get("time"):
            at = from_database["time"]
        ttft_ms = 0
        duration_ms = 0
        speed = 0.0
        if from_database:
            first = from_database.get("first")
            ended = from_database.get("end")
            if first and first >= at:
                ttft_ms = round((first - at).total_seconds() * 1000)
            if ended and ended >= at:
                duration_ms = round((ended - at).total_seconds() * 1000)
                decode_ms = duration_ms - ttft_ms
                if decode_ms >= 100:
                    speed = out / (decode_ms / 1000)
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
            "cache_read": cache_read,
            "cache_write": cache_write,
            "cost": record_cost(model, inp, out, cache_read, cache_write),
            "ttft_ms": ttft_ms,
            "duration_ms": duration_ms,
            "speed": speed,
            "response": response,
        }
        key = (
            f"{conversation}:response:{response}"
            if response
            else f"{conversation}:{step}"
            if isinstance(step, int)
            else f"{conversation}:{at.isoformat()}"
        )
        latest[key] = record

    parsed_list = list(latest.values())
    # If an app conversation was modified very recently and still has steps without DB timings
    # (Antigravity writes transcript_full.jsonl slightly before flushing conversations/<id>.db),
    # mark it non-cacheable so subsequent refreshes automatically pick up flushed timings.
    cacheable = db_ok
    if cacheable and kind == "app" and any(r["duration_ms"] == 0 for r in parsed_list):
        newest_ts = max(r["ts"] for r in parsed_list)
        if time.time() - newest_ts < RECENT_VOLATILE_SEC:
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
    if kind != "app":
        return [j_mtime, j_size, 0, 0, 0, 0]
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
        ]
        for r in records
    ]
    return {"s": sig, "a": agent, "k": kind, "c": conversation, "r": rows}


def _deserialize_entry_compact(entry: dict[str, Any], local_tz: Any) -> tuple[list[int], list[dict[str, Any]]] | None:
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
        at = fromtimestamp(ts, timezone.utc).astimezone(local_tz)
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
                "cache_read": cache_read,
                "cache_write": cache_write,
                "cost": record_cost(model, inp, out, cache_read, cache_write),
                "ttft_ms": int(row[8]),
                "duration_ms": int(row[9]),
                "speed": float(row[10]),
                "response": row[11],
            }
        )
    return sig, records


class UsageStore:
    """In-memory + compact disk-backed incremental conversation cache."""

    def __init__(self, async_save: bool = False) -> None:
        self._async_save = async_save
        self._save_lock = threading.Lock()
        self._disk_loaded = False
        self._entries: dict[str, tuple[list[int], list[dict[str, Any]]]] = {}
        self._serialized: dict[str, dict[str, Any]] = {}
        self._links_sig: tuple[tuple[str, int, int], ...] | None = None
        self._links_cache: dict[str, set[str]] = {}
        self._dedup_cache: tuple[list[dict[str, Any]], int, int, int] | None = None
        self._dedup_links_sig: tuple[tuple[str, int, int], ...] | None = None
        self._gemini_sorted: list[dict[str, Any]] = []
        self._gemini_ts: list[float] = []
        self._data_bounds: dict[str, str] | None = None
        self._heatmap_cache: dict[tuple[str, str], dict[str, Any]] = {}

    def _load_disk_cache(self) -> None:
        if self._disk_loaded:
            return
        self._disk_loaded = True
        cache_path = _cache_file_path()
        if cache_path is None or not cache_path.is_file():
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
        local_tz = datetime.now().astimezone().tzinfo
        for key, entry in files.items():
            if not isinstance(entry, dict):
                continue
            try:
                parsed = _deserialize_entry_compact(entry, local_tz)
            except (IndexError, KeyError, TypeError, ValueError, OSError):
                continue
            if parsed is None:
                continue
            self._entries[key] = parsed
            self._serialized[key] = entry

    def _write_cache_bytes(self, cache_path: Path, data: str) -> None:
        with self._save_lock:
            try:
                cache_path.parent.mkdir(parents=True, exist_ok=True)
                fd, tmp_name = tempfile.mkstemp(prefix=".cache-", suffix=".tmp", dir=str(cache_path.parent))
                try:
                    with os.fdopen(fd, "w", encoding="utf-8") as handle:
                        handle.write(data)
                    os.replace(tmp_name, cache_path)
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
        snapshot = {"version": CACHE_VERSION, "files": dict(self._serialized)}
        if self._async_save:
            def _bg_write() -> None:
                try:
                    data = json.dumps(snapshot, separators=(",", ":"), ensure_ascii=False)
                except (TypeError, ValueError):
                    return
                self._write_cache_bytes(cache_path, data)

            threading.Thread(target=_bg_write, daemon=True).start()
        else:
            try:
                data = json.dumps(snapshot, separators=(",", ":"), ensure_ascii=False)
            except (TypeError, ValueError):
                return
            self._write_cache_bytes(cache_path, data)

    def get_side_question_links(self) -> dict[str, set[str]]:
        annotations = Path.home() / ".gemini" / "antigravity" / "annotations"
        sig_items: list[tuple[str, int, int]] = []
        paths: list[Path] = []
        try:
            with os.scandir(annotations) as entries:
                for entry in entries:
                    if not entry.name.endswith(".pbtxt"):
                        continue
                    try:
                        st = entry.stat()
                    except OSError:
                        continue
                    sig_items.append((entry.name, st.st_mtime_ns, st.st_size))
                    paths.append(Path(entry.path))
        except OSError:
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
                links[file.stem] = children
        self._links_sig = sig
        self._links_cache = links
        return links

    def load(self) -> tuple[list[dict[str, Any]], int, int, int]:
        self._load_disk_cache()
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
        gemini_recs = [r for r in records if r["model"].startswith("gemini")]
        for r in gemini_recs:
            if "ts" not in r:
                r["ts"] = r["time"].timestamp()
        gemini_recs.sort(key=lambda r: r["ts"])
        self._gemini_sorted = gemini_recs
        self._gemini_ts = [r["ts"] for r in gemini_recs]
        if gemini_recs:
            self._data_bounds = {
                "min_day": gemini_recs[0]["day"],
                "max_day": gemini_recs[-1]["day"],
            }
        else:
            self._data_bounds = None
        self._heatmap_cache.clear()
        return result

    def query_report(
        self,
        period: str,
        source: str,
        start_date: str | None = None,
        end_date: str | None = None,
        limit: int = 0,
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
            self._data_bounds,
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
            req_model=req_model,
            req_query=req_query,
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
    """Drop a Side question copy when its main conversation has the call."""
    if not links:
        return records, 0
    relevant: set[str] = set(links.keys())
    for children in links.values():
        relevant.update(children)
    by_conversation: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        conv = record["conversation"]
        if conv in relevant:
            by_conversation.setdefault(conv, []).append(record)
    if not by_conversation:
        return records, 0
    removed: set[int] = set()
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
    if not removed:
        return records, 0
    kept = [record for record in records if id(record) not in removed]
    return kept, len(removed)


def load_records() -> tuple[list[dict[str, Any]], int, int, int]:
    return _DEFAULT_STORE.load()


def parse_local_date(raw: Any, tz: Any) -> datetime | None:
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return None
    try:
        year, month, day = (int(part) for part in text.split("-"))
        return datetime(year, month, day, tzinfo=tz)
    except ValueError:
        return None


def period_start(period: str, now: datetime) -> datetime:
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "today":
        return today
    if period == "30d":
        return today - timedelta(days=29)
    if period == "all":
        return datetime.min.replace(tzinfo=now.tzinfo)
    return today - timedelta(days=6)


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
        decode_ms = dur - ttft
        if decode_ms >= 100 and out > 0:
            totals["_decode_out"] += out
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

    append_dt = dt_arr.append
    append_m = m_arr.append
    append_tok = tok_arr.append
    append_cost = cost_arr.append
    append_sp = sp_arr.append
    append_tf = tf_arr.append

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
        sp = rec.get("speed", 0)
        append_sp(round(sp) if sp and sp > 0 else 0)
        tf = rec.get("ttft_ms", 0)
        append_tf(int(tf) if tf and tf > 0 else 0)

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
    }


def _build_heatmap_indexed(
    gemini_sorted: list[dict[str, Any]],
    gemini_ts: list[float],
    now: datetime,
    source: str,
    weeks: int = 12,
) -> dict[str, Any]:
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end_dow = today.weekday()  # Mon=0 .. Sun=6
    end_sunday = today + timedelta(days=6 - end_dow)
    start = end_sunday - timedelta(days=weeks * 7 - 1)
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
        "start_day": start.date().isoformat(),
        "end_day": today.date().isoformat(),
        "weeks": weeks,
        "days": compact_days,
    }


def _build_heatmap(records: list[dict[str, Any]], now: datetime, source: str, weeks: int = 12) -> dict[str, Any]:
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end_dow = today.weekday()  # Mon=0 .. Sun=6
    end_sunday = today + timedelta(days=6 - end_dow)
    start = end_sunday - timedelta(days=weeks * 7 - 1)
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
        "start_day": start.date().isoformat(),
        "end_day": today.date().isoformat(),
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
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    parsed_start = parse_local_date(start_date, now.tzinfo)
    parsed_end = parse_local_date(end_date, now.tzinfo)
    custom_mode = bool(parsed_start or parsed_end or period == "custom")

    if custom_mode:
        start = parsed_start or period_start("7d", now)
        end_day_dt = parsed_end or today
        if start > end_day_dt:
            start, end_day_dt = end_day_dt, start
        lo = bisect_left(gemini_ts, start.timestamp())
        hi = bisect_left(gemini_ts, (end_day_dt + timedelta(days=1)).timestamp())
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
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    parsed_start = parse_local_date(start_date, now.tzinfo)
    parsed_end = parse_local_date(end_date, now.tzinfo)
    custom_mode = bool(parsed_start or parsed_end or period == "custom")

    if custom_mode:
        start = parsed_start or period_start("7d", now)
        end_day_dt = parsed_end or today
        if start > end_day_dt:
            start, end_day_dt = end_day_dt, start
        end_exclusive = end_day_dt + timedelta(days=1)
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
    req_model: str | None = None,
    req_query: str | None = None,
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
    if limit and limit > 0:
        reqs = reqs[:limit]
    return {
        **data,
        "requests_matched": matched_count,
        "requests_filter": {"model": model_filter, "q": (req_query or "").strip()},
        "requests_summary": matched_summary,
        "requests": [
            {key: value for key, value in record.items() if key != "response"} | {"time": record["time"].isoformat()}
            for record in reqs
        ],
        "files": files,
        "errors": errors,
        "side_question_duplicates": side_duplicates,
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
        lines.extend(
            f"| {item['model']} | {item['requests']} | {compact(item['tokens'])} | {item['cache_hit'] * 100:.2f}% | ${item['cost']:.3f} |"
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
            "| 时间 | 模型 | 输入（含缓存） | 输出 | 缓存命中率 | 首字 | 耗时 | 速度 |",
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
    return "\n".join(lines)


def run_worker() -> int:
    """Long-lived JSONL worker mode for instant (<10ms) queries from Node/Bun."""
    store = UsageStore(async_save=True)
    # Warm in-memory cache immediately on startup if cache exists on disk
    store._load_disk_cache()
    allowed_periods = {"today", "7d", "30d", "all", "custom"}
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
            else:
                period = req.get("period", "7d")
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
                payload = store.query_report(
                    period,
                    source,
                    start_date=start_date,
                    end_date=end_date,
                    limit=limit,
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
    parser.add_argument("--period", choices=("today", "7d", "30d", "all", "custom"), default="7d")
    parser.add_argument("--start", default=None, help="Custom inclusive start date (YYYY-MM-DD)")
    parser.add_argument("--end", default=None, help="Custom inclusive end date (YYYY-MM-DD)")
    parser.add_argument("--source", choices=("all", "app", "cli"), default="all")
    parser.add_argument("--limit", type=int, default=0, help="Max recent requests in JSON output (0 = all)")
    parser.add_argument("--json", action="store_true", dest="as_json")
    parser.add_argument("--worker", action="store_true", help="Run persistent stdin/stdout JSON worker")
    args = parser.parse_args()
    if args.worker:
        return run_worker()
    if args.as_json:
        print(
            json.dumps(
                _DEFAULT_STORE.query_report(
                    args.period,
                    args.source,
                    start_date=args.start,
                    end_date=args.end,
                    limit=args.limit,
                ),
                ensure_ascii=False,
                separators=(",", ":"),
            )
        )
    else:
        records, files, errors, side_duplicates = load_records()
        data = aggregate(records, args.period, args.source, start_date=args.start, end_date=args.end)
        print(markdown(data, files, errors, side_duplicates))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
