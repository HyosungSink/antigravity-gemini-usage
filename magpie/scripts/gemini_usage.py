#!/usr/bin/env python3
"""Read-only local Antigravity Gemini usage reporter.

The Antigravity app writes token counters into each conversation's
transcript_full.jsonl. This script intentionally avoids authentication files,
the network, and any credentials. Conversation databases are opened read-only only to enrich model and timing fields.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote


PRICES = {
    "gemini-4-hydrogen": {"input": 1.5, "output": 7.5, "cache_read": 0.075, "cache_write": 1.5},
    "gemini-4-neon": {"input": 3.0, "output": 15.0, "cache_read": 0.15, "cache_write": 3.0},
    "gemini-4-carbon": {"input": 4.0, "output": 20.0, "cache_read": 0.2, "cache_write": 4.0},
    "gemini-4-argon": {"input": 4.0, "output": 20.0, "cache_read": 0.2, "cache_write": 4.0},
}
EFFORT_SUFFIX = re.compile(r"-(?:tiered-)?(?:minimal|extra-low|low|medium|high|extra-high|xhigh)$", re.I)
DEPLOYMENT_SUFFIX = re.compile(r"^(gemini-[^-]+-[^-]+)-[a-z]$", re.I)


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
    for index in range(10):
        if offset + index >= len(data):
            return None
        byte = data[offset + index]
        value |= (byte & 0x7F) << (index * 7)
        if byte < 0x80:
            return value, index + 1
    return None


def protobuf_fields(data: bytes):
    offset = 0
    while offset < len(data):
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
            if offset + 8 > len(data):
                return
            offset += 8
        elif wire == 2:
            item = read_varint(data, offset)
            if item is None:
                return
            length, size = item
            offset += size
            end = offset + length
            if end > len(data):
                return
            yield field, 0, data[offset:end]
            offset = end
        elif wire == 5:
            if offset + 4 > len(data):
                return
            offset += 4
        else:
            return


def protobuf_time(data: bytes) -> datetime | None:
    seconds = 0
    nanos = 0
    for field, value, nested in protobuf_fields(data) or ():
        if nested is None and field == 1:
            seconds = value
        elif nested is None and field == 2:
            nanos = value
    if not seconds or nanos >= 1_000_000_000:
        return None
    try:
        return datetime.fromtimestamp(seconds + nanos / 1_000_000_000, timezone.utc).astimezone()
    except (OverflowError, OSError, ValueError):
        return None


def protobuf_model(data: bytes) -> str:
    names: list[str] = []
    for field, _, nested in protobuf_fields(data) or ():
        if field != 1 or nested is None:
            continue
        for child, _, value in protobuf_fields(nested) or ():
            if child in (19, 21, 22) and value is not None:
                try:
                    name = value.decode("utf-8").strip()
                except UnicodeDecodeError:
                    continue
                if name:
                    names.append(name)
    return names[0] if names else ""


def protobuf_step(data: bytes) -> dict[str, Any] | None:
    result: dict[str, Any] = {}
    usage: bytes | None = None
    for field, value, nested in protobuf_fields(data) or ():
        if field == 1 and nested is not None:
            result["time"] = protobuf_time(nested)
        elif field == 6 and nested is not None:
            result["first"] = protobuf_time(nested)
        elif field == 7 and nested is not None:
            result["end"] = protobuf_time(nested)
        elif field == 9 and nested is not None:
            usage = nested
        elif field == 20 and nested is not None:
            for child, child_value, child_nested in protobuf_fields(nested) or ():
                if child == 3 and child_nested is None:
                    result["generation"] = child_value
    if usage is None or result.get("time") is None:
        return None
    for field, value, nested in protobuf_fields(usage) or ():
        if nested is not None:
            if field == 11:
                try:
                    result["response"] = nested.decode("utf-8")
                except UnicodeDecodeError:
                    pass
            continue
        if field == 2:
            result["input"] = value
        elif field == 3:
            result["output"] = value
        elif field == 4:
            result["cache_write"] = value
        elif field == 5:
            result["cache_read"] = value
    if sum(result.get(key, 0) for key in ("input", "output", "cache_read", "cache_write")) == 0:
        return None
    return result


def database_info(file: Path, conversation: str) -> dict[int, dict[str, Any]]:
    root = file.parents[4]
    database = root / "conversations" / f"{conversation}.db"
    if not database.is_file():
        return {}
    try:
        uri = f"file:{quote(str(database))}?mode=ro"
        connection = sqlite3.connect(uri, uri=True, timeout=1)
        connection.execute("PRAGMA query_only=ON")
        generations: dict[int, str] = {}
        for index, data in connection.execute("SELECT idx, data FROM gen_metadata WHERE data IS NOT NULL"):
            if isinstance(data, bytes):
                model = protobuf_model(data)
                if model:
                    generations[int(index)] = model
        output: dict[int, dict[str, Any]] = {}
        for index, data in connection.execute("SELECT idx, metadata FROM steps WHERE metadata IS NOT NULL ORDER BY idx"):
            if not isinstance(data, bytes):
                continue
            info = protobuf_step(data)
            if not info:
                continue
            model = generations.get(int(info.get("generation", 0)), "")
            if model:
                info["model"] = normalize_model(model)
            output[int(index)] = info
        connection.close()
        return output
    except (OSError, sqlite3.Error, ValueError):
        return {}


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
            conversations = list(brain.iterdir())
        except OSError:
            continue
        for conversation in conversations:
            if not conversation.is_dir():
                continue
            file = conversation / ".system_generated" / "logs" / "transcript_full.jsonl"
            if file.is_file():
                files.append((file, conversation.name, agent, kind))
    return files


def parse_file(file: Path, conversation: str, agent: str, kind: str) -> list[dict[str, Any]]:
    latest: dict[str, dict[str, Any]] = {}
    database = database_info(file, conversation) if kind == "app" else {}
    try:
        lines = file.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        return []
    for line in lines:
        if '"output_tokens"' not in line:
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if item.get("source") != "MODEL":
            continue
        at = parse_time(item.get("created_at"))
        if at is None:
            continue
        step = item.get("step_index")
        raw_model = item.get("model") if isinstance(item.get("model"), str) else ""
        model = normalize_model(raw_model)
        from_database = database.get(step) if isinstance(step, int) else None
        if from_database and from_database.get("model"):
            model = from_database["model"]
        if from_database and from_database.get("time"):
            at = from_database["time"]
        record = {
            "time": at,
            "day": at.date().isoformat(),
            "agent": agent,
            "kind": kind,
            "conversation": conversation,
            "step": step,
            "model": model,
            "raw_model": raw_model,
            "input": number(item.get("input_tokens")),
            "output": number(item.get("output_tokens")),
            "cache_read": number(item.get("cache_read_tokens", item.get("cache_read", 0))),
            "cache_write": number(item.get("cache_write_tokens", item.get("cache_write", 0))),
            "ttft_ms": 0,
            "duration_ms": 0,
            "speed": 0,
        }
        if from_database:
            first = from_database.get("first")
            ended = from_database.get("end")
            if first and first >= at:
                record["ttft_ms"] = round((first - at).total_seconds() * 1000)
            if ended and ended >= at:
                record["duration_ms"] = round((ended - at).total_seconds() * 1000)
                decode_ms = record["duration_ms"] - record["ttft_ms"]
                if decode_ms >= 100:
                    record["speed"] = record["output"] / (decode_ms / 1000)
        if sum(record[key] for key in ("input", "output", "cache_read", "cache_write")) == 0:
            continue
        response = from_database.get("response") if from_database else ""
        record["response"] = response
        key = f"{conversation}:response:{response}" if response else f"{conversation}:{step}" if isinstance(step, int) else f"{conversation}:{at.isoformat()}"
        latest[key] = record
    return list(latest.values())


def side_question_links() -> dict[str, set[str]]:
    """Return main conversation id -> Side question conversation ids."""
    links: dict[str, set[str]] = {}
    annotations = Path.home() / ".gemini" / "antigravity" / "annotations"
    try:
        files = annotations.glob("*.pbtxt")
    except OSError:
        return links
    for file in files:
        try:
            text = file.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        children = set(re.findall(r'side_question_cascade_ids:\"([^\"]+)\"', text))
        if children:
            links[file.stem] = children
    return links


def same_call(a: dict[str, Any], b: dict[str, Any]) -> bool:
    if a.get("model") != b.get("model"):
        return False
    for key in ("input", "output", "cache_read", "cache_write"):
        if a.get(key) != b.get(key):
            return False
    return abs((a["time"] - b["time"]).total_seconds()) <= 2


def deduplicate_side_questions(records: list[dict[str, Any]], links: dict[str, set[str]]) -> tuple[list[dict[str, Any]], int]:
    """Drop a Side question copy when its main conversation has the call."""
    by_conversation: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        by_conversation.setdefault(record["conversation"], []).append(record)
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
    kept = [record for record in records if id(record) not in removed]
    return kept, len(removed)


def load_records() -> tuple[list[dict[str, Any]], int, int, int]:
    records: list[dict[str, Any]] = []
    errors = 0
    files = transcript_files()
    for file, conversation, agent, kind in files:
        try:
            records.extend(parse_file(file, conversation, agent, kind))
        except Exception:
            errors += 1
    records, side_duplicates = deduplicate_side_questions(records, side_question_links())
    return records, len(files), errors, side_duplicates


def period_start(period: str, now: datetime) -> datetime:
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "today":
        return today
    if period == "30d":
        return today - timedelta(days=29)
    if period == "all":
        return datetime.min.replace(tzinfo=now.tzinfo)
    return today - timedelta(days=6)


def empty_totals() -> dict[str, float | int]:
    return {"requests": 0, "input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "tokens": 0, "cost": 0.0, "cost_known": 0}


def add(totals: dict[str, float | int], record: dict[str, Any]) -> None:
    totals["requests"] += 1
    for key in ("input", "output", "cache_read", "cache_write"):
        totals[key] += record[key]
    totals["tokens"] += record["input"] + record["output"] + record["cache_read"] + record["cache_write"]
    price = PRICES.get(record["model"])
    if price:
        totals["cost"] += sum(record[key] * price[key] for key in ("input", "output", "cache_read", "cache_write")) / 1_000_000
        totals["cost_known"] += 1


def finish(totals: dict[str, float | int]) -> dict[str, float | int]:
    denominator = totals["input"] + totals["cache_read"]
    return {**totals, "cache_hit": totals["cache_read"] / denominator if denominator else 0.0}


def aggregate(records: list[dict[str, Any]], period: str, source: str) -> dict[str, Any]:
    now = datetime.now().astimezone()
    start = period_start(period, now)
    selected = [
        record for record in records
        if record["time"] >= start
        and record["model"].startswith("gemini")
        and (source == "all" or record["kind"] == source)
    ]
    total = empty_totals()
    models: dict[str, dict[str, float | int]] = {}
    days: dict[str, dict[str, float | int]] = {}
    for record in selected:
        add(total, record)
        model = models.setdefault(record["model"], {"model": record["model"], **empty_totals()})
        add(model, record)
        day = days.setdefault(record["day"], {"day": record["day"], **empty_totals()})
        add(day, record)
    if period == "all":
        day_names = sorted(days)
    else:
        count = 1 if period == "today" else 30 if period == "30d" else 7
        day_names = [(start + timedelta(days=i)).date().isoformat() for i in range(count)]
    return {
        "generated_at": now.isoformat(timespec="seconds"),
        "period": period,
        "source": source,
        "totals": finish(total),
        "models": sorted((finish(value) for value in models.values()), key=lambda value: value["tokens"], reverse=True),
        "days": [finish(days.get(day, {"day": day, **empty_totals()})) for day in day_names],
        "requests": sorted(selected, key=lambda value: value["time"], reverse=True),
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
    lines = [
        "## Antigravity Gemini 本地用量",
        "",
        f"范围：`{data['period']}` · 更新时间：`{data['generated_at']}`",
        "",
        "| 请求 | 总 Token | 输入 | 输出 | 缓存命中率 | 估算费用 |",
        "| ---: | ---: | ---: | ---: | ---: | ---: |",
        f"| {total['requests']} | {compact(total['tokens'])} | {compact(total['input'])} | {compact(total['output'])} | {total['cache_hit'] * 100:.2f}% | ${total['cost']:.3f} |",
        "",
        "### 按模型",
        "",
        "| 模型 | 请求 | Token | 缓存命中率 | 估算费用 |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    if data["models"]:
        lines.extend(f"| {item['model']} | {item['requests']} | {compact(item['tokens'])} | {item['cache_hit'] * 100:.2f}% | ${item['cost']:.3f} |" for item in data["models"])
    else:
        lines.append("| 没有记录 | 0 | 0 | 0.00% | $0.000 |")
    lines.extend(["", "### 每日用量", "", "| 日期 | 请求 | Token |", "| --- | ---: | ---: |"])
    lines.extend(f"| {item['day']} | {item['requests']} | {compact(item['tokens'])} |" for item in data["days"])
    lines.extend(["", "### 最近请求", "", "| 时间 | 模型 | 输入（含缓存） | 输出 | 缓存命中率 | 首字 | 耗时 | 速度 |", "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |"])
    for item in data["requests"][:12]:
        input_total = item["input"] + item["cache_read"] + item["cache_write"]
        denominator = item["input"] + item["cache_read"]
        hit = item["cache_read"] / denominator if denominator else 0
        local_time = item["time"].strftime("%m-%d %H:%M:%S")
        speed = f"{item['speed']:.0f} tok/s" if item["speed"] else "—"
        lines.append(f"| {local_time} | {item['model']} | {compact(input_total)} | {compact(item['output'])} | {hit * 100:.2f}% | {duration(item['ttft_ms'])} | {duration(item['duration_ms'])} | {speed} |")
    lines.extend([
        "",
        f"> 读取 {files} 个本地会话文件。费用按 Antigravity 模型价格估算，Google 服务端剩余额度没有被查询。",
    ])
    if errors:
        lines.append(f"> 有 {errors} 个会话文件读取失败。")
    if side_duplicates:
        lines.append(f"> 已移除 {side_duplicates} 条与主会话重合的 Side question 请求。")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Report local Antigravity Gemini usage")
    parser.add_argument("--period", choices=("today", "7d", "30d", "all"), default="7d")
    parser.add_argument("--source", choices=("all", "app", "cli"), default="all")
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args()
    records, files, errors, side_duplicates = load_records()
    data = aggregate(records, args.period, args.source)
    if args.as_json:
        serializable = {
            **data,
            "requests": [
                {key: value for key, value in record.items() if key != "response"} | {"time": record["time"].isoformat()}
                for record in data["requests"]
            ],
        }
        print(json.dumps({**serializable, "files": files, "errors": errors, "side_question_duplicates": side_duplicates}, ensure_ascii=False))
    else:
        print(markdown(data, files, errors, side_duplicates))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
