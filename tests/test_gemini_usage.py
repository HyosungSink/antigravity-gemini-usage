import importlib.util
import json
import os
import subprocess
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path


ROOT = Path(__file__).parents[1]
SCRIPT = ROOT / "skills" / "antigravity-local-usage" / "scripts" / "gemini_usage.py"
MCP_SCRIPT = ROOT / "scripts" / "gemini_usage_mcp.mjs"
spec = importlib.util.spec_from_file_location("gemini_usage", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class UsageTests(unittest.TestCase):
    def test_normalize_model(self):
        self.assertEqual(module.normalize_model("gemini-4-hydrogen-high"), "gemini-4-hydrogen")
        self.assertEqual(module.normalize_model("gemini-4-hydrogen-d"), "gemini-4-hydrogen")
        self.assertEqual(module.extract_effort("gemini-4-neon-xhigh"), "xhigh")
        self.assertEqual(module.extract_effort("gemini-4-hydrogen-tiered-high"), "high")
        self.assertEqual(module.extract_effort("gemini-4-neon"), "")

    def test_parse_file_deduplicates_step(self):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "transcript_full.jsonl"
            entries = [
                {"step_index": 1, "source": "MODEL", "created_at": "2026-12-20T00:00:00Z", "model": "gemini-4-neon-high", "input_tokens": 100, "cache_read_tokens": 900, "output_tokens": 20},
                {"step_index": 1, "source": "MODEL", "created_at": "2026-12-20T00:00:01Z", "model": "gemini-4-neon-high", "input_tokens": 120, "cache_read_tokens": 880, "output_tokens": 22},
            ]
            file.write_text("\n".join(json.dumps(item) for item in entries), encoding="utf-8")
            records = module.parse_file(file, "conversation", "Antigravity", "app")
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]["input"], 120)
            self.assertEqual(records[0]["model"], "gemini-4-neon")
            self.assertEqual(records[0]["effort"], "high")
            self.assertIsNotNone(records[0]["cost"])

    def test_side_question_duplicate_is_removed_but_unique_call_stays(self):
        base = {
            "time": datetime(2026, 12, 20, tzinfo=timezone.utc),
            "model": "gemini-4-neon",
            "input": 100,
            "output": 20,
            "cache_read": 900,
            "cache_write": 0,
            "response": "same-response",
            "conversation": "main",
        }
        duplicate = {**base, "conversation": "side"}
        unique = {**base, "conversation": "side", "time": datetime(2026, 12, 20, 0, 1, tzinfo=timezone.utc), "response": "unique-response", "output": 21}
        records, removed = module.deduplicate_side_questions([base, duplicate, unique], {"main": {"side"}})
        self.assertEqual(removed, 1)
        self.assertEqual([record["conversation"] for record in records], ["main", "side"])

    def test_aggregate_weighted_speed_series_and_heatmap(self):
        now = datetime.now().astimezone()
        day = now.date().isoformat()
        records = [
            {
                "time": now,
                "day": day,
                "agent": "Antigravity",
                "kind": "app",
                "conversation": "c1",
                "step": 1,
                "model": "gemini-4-neon",
                "raw_model": "gemini-4-neon-xhigh",
                "effort": "xhigh",
                "input": 1000,
                "output": 200,
                "cache_read": 9000,
                "cache_write": 0,
                "cost": module.record_cost("gemini-4-neon", 1000, 200, 9000, 0),
                "ttft_ms": 1000,
                "duration_ms": 3000,  # decode = 2s -> 100 tok/s
                "speed": 100.0,
                "response": "r1",
            },
            {
                "time": now,
                "day": day,
                "agent": "Antigravity CLI",
                "kind": "cli",
                "conversation": "c2",
                "step": 1,
                "model": "gemini-4-helium",  # unpriced
                "raw_model": "gemini-4-helium-high",
                "effort": "high",
                "input": 500,
                "output": 600,
                "cache_read": 500,
                "cache_write": 0,
                "cost": None,
                "ttft_ms": 2000,
                "duration_ms": 4000,  # decode = 2s -> 300 tok/s
                "speed": 300.0,
                "response": "r2",
            },
        ]
        agg = module.aggregate(records, "7d", "all")
        self.assertEqual(agg["totals"]["requests"], 2)
        self.assertEqual(agg["totals"]["cost_known"], 1)
        self.assertEqual(agg["totals"]["cost_unknown"], 1)
        # Weighted speed: (200 + 600) / (2s + 2s) = 200.0 tok/s
        self.assertAlmostEqual(agg["totals"]["avg_speed"], 200.0, places=1)
        self.assertEqual(agg["totals"]["avg_ttft_ms"], 1500)
        self.assertEqual(agg["totals"]["conversations"], 2)
        self.assertEqual(agg["series"]["mode"], "per_request")
        self.assertEqual(agg["series"]["count"], 2)
        self.assertIn("gemini-4-neon", agg["series"]["models"])
        self.assertIn(-1, agg["series"]["cost"])
        self.assertEqual(agg["heatmap"]["weeks"], 12)
        self.assertIn(day, agg["heatmap"]["days"])

    def test_custom_date_range_and_per_request_columnar_series(self):
        tz = datetime.now().astimezone().tzinfo
        d1 = datetime(2026, 12, 10, 10, 0, tzinfo=tz)
        d2 = datetime(2026, 12, 12, 15, 0, tzinfo=tz)
        d3 = datetime(2026, 12, 15, 9, 0, tzinfo=tz)
        make = lambda dt, idx, sp=50.0: {
            "time": dt,
            "ts": dt.timestamp(),
            "day": dt.date().isoformat(),
            "agent": "Antigravity",
            "kind": "app",
            "conversation": f"c{idx}",
            "step": 1,
            "model": "gemini-4-neon",
            "raw_model": "gemini-4-neon-high",
            "effort": "high",
            "input": 100,
            "output": 50,
            "cache_read": 900,
            "cache_write": 0,
            "cost": 0.01,
            "ttft_ms": 1000,
            "duration_ms": 2000,
            "speed": sp,
            "response": f"r{idx}",
        }
        records = [make(d3, 3, 90.0), make(d1, 1, 0.0), make(d2, 2, 120.0)]
        ranged = module.aggregate(records, "custom", "all", start_date="2026-12-10", end_date="2026-12-12")
        self.assertEqual(ranged["period"], "custom")
        self.assertEqual(ranged["start_date"], "2026-12-10")
        self.assertEqual(ranged["end_date"], "2026-12-12")
        self.assertEqual(ranged["totals"]["requests"], 2)
        series = ranged["series"]
        self.assertEqual(series["mode"], "per_request")
        self.assertEqual(series["count"], 2)
        self.assertEqual(series["dt"][0], 0)
        self.assertEqual(series["dt"][1], round((d2.timestamp() - d1.timestamp()) * 1000))
        self.assertEqual(series["sp"], [0, 120])
        self.assertEqual(series["tok"], [1050, 1050])

        single = module.aggregate(records, "custom", "all", start_date="2026-12-12", end_date="2026-12-12")
        self.assertEqual(single["totals"]["requests"], 1)
        self.assertEqual(single["series"]["count"], 1)
        self.assertEqual(single["series"]["sp"], [120])

    def test_file_signature_tracks_wal_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            conv_id = "conv-1"
            transcript = root / "brain" / conv_id / ".system_generated" / "logs" / "transcript_full.jsonl"
            transcript.parent.mkdir(parents=True)
            transcript.write_text("{}\n", encoding="utf-8")
            db = root / "conversations" / f"{conv_id}.db"
            db.parent.mkdir(parents=True)
            db.write_bytes(b"db")
            wal = Path(f"{db}-wal")
            wal.write_bytes(b"w1")
            sig1 = module._file_signature(transcript, conv_id, "app")
            wal.write_bytes(b"w1-updated")
            sig2 = module._file_signature(transcript, conv_id, "app")
            self.assertNotEqual(sig1, sig2)

    def test_protobuf_step_rejects_tool_step_and_guards_rollback_mismatch(self):
        import sqlite3

        def varint(n):
            out = bytearray()
            while True:
                b = n & 0x7F
                n >>= 7
                if n:
                    out.append(b | 0x80)
                else:
                    out.append(b)
                    return bytes(out)

        def field_bytes(num, payload):
            return varint((num << 3) | 2) + varint(len(payload)) + payload

        def field_varint(num, val):
            return varint((num << 3) | 0) + varint(val)

        def pb_ts(sec):
            return field_varint(1, sec)

        # 1. Tool step (no field 9 usage) MUST be rejected by protobuf_step
        gen_msg = field_varint(3, 42)
        tool_blob = field_bytes(1, pb_ts(1700000000)) + field_bytes(6, pb_ts(1700000005)) + field_bytes(7, pb_ts(1700000012)) + field_bytes(20, gen_msg)
        self.assertIsNone(module.protobuf_step(tool_blob))

        # 2. Rollback reuse of step_index=10: old JSONL call at t=1700000000 (out=100) must NOT match
        #    new branch DB step at t=1700000300 (out=250), while new JSONL call at t=1700000300 MUST match!
        usage_new = field_varint(2, 500) + field_varint(3, 250) + field_bytes(11, b"resp-new")
        model_blob = (
            field_bytes(1, pb_ts(1700000300))
            + field_bytes(6, pb_ts(1700000302))
            + field_bytes(7, pb_ts(1700000305))
            + field_bytes(9, usage_new)
            + field_bytes(20, gen_msg)
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            conv_id = "rollback-conv"
            jf = root / "brain" / conv_id / ".system_generated" / "logs" / "transcript_full.jsonl"
            jf.parent.mkdir(parents=True)
            entries = [
                {"step_index": 10, "source": "MODEL", "created_at": datetime.fromtimestamp(1700000000, timezone.utc).isoformat(), "model": "gemini-4-neon-high", "input_tokens": 400, "output_tokens": 100},
                {"step_index": 10, "source": "MODEL", "created_at": datetime.fromtimestamp(1700000300, timezone.utc).isoformat(), "model": "gemini-4-neon-high", "input_tokens": 500, "output_tokens": 250},
            ]
            jf.write_text("\n".join(json.dumps(e) for e in entries), encoding="utf-8")
            db = root / "conversations" / f"{conv_id}.db"
            db.parent.mkdir(parents=True)
            con = sqlite3.connect(db)
            con.execute("CREATE TABLE steps (idx integer PRIMARY KEY, step_type integer, metadata blob)")
            con.execute("CREATE TABLE gen_metadata (idx integer PRIMARY KEY, data blob)")
            con.execute("INSERT INTO steps VALUES (10, 15, ?)", (model_blob,))
            con.commit()
            con.close()

            records = sorted(module.parse_file(jf, conv_id, "Antigravity", "app"), key=lambda r: r["ts"])
            self.assertEqual(len(records), 2)
            # Rolled-back call keeps original timestamp and has no stolen DB timing
            self.assertEqual(round(records[0]["ts"]), 1700000000)
            self.assertEqual(records[0]["duration_ms"], 0)
            # New branch call matches DB timing accurately
            self.assertEqual(round(records[1]["ts"]), 1700000300)
            self.assertEqual(records[1]["ttft_ms"], 2000)
            self.assertEqual(records[1]["duration_ms"], 5000)

    def test_worker_and_mcp_server_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmpcache:
            env = {**os.environ, "ANTIGRAVITY_USAGE_CACHE_DIR": tmpcache}
            with subprocess.Popen(
                ["node", str(MCP_SCRIPT)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env=env,
            ) as proc:
                try:
                    def rpc(msg):
                        proc.stdin.write(json.dumps(msg) + "\n")
                        proc.stdin.flush()
                        return json.loads(proc.stdout.readline())

                    init = rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
                    self.assertEqual(init["result"]["serverInfo"]["name"], "antigravity-gemini-usage")

                    tools = rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
                    names = {t["name"] for t in tools["result"]["tools"]}
                    self.assertIn("show_gemini_usage", names)
                    self.assertIn("get_gemini_usage_data", names)

                    t0 = time.perf_counter()
                    res = rpc({
                        "jsonrpc": "2.0",
                        "id": 3,
                        "method": "resources/read",
                        "params": {"uri": "ui://antigravity-gemini-usage/usage.html"},
                    })
                    res_ms = (time.perf_counter() - t0) * 1000
                    html = res["result"]["contents"][0]["text"]
                    self.assertIn("<!doctype html>", html.lower())
                    self.assertLess(res_ms, 200)

                    call = rpc({
                        "jsonrpc": "2.0",
                        "id": 4,
                        "method": "tools/call",
                        "params": {"name": "show_gemini_usage", "arguments": {"period": "7d"}},
                    })
                    self.assertIn("structuredContent", call["result"])
                    self.assertIn("totals", call["result"]["structuredContent"])
                    self.assertEqual(call["result"]["structuredContent"]["heatmap"]["weeks"], 12)
                    self.assertIn("series", call["result"]["structuredContent"])

                    custom_call = rpc({
                        "jsonrpc": "2.0",
                        "id": 5,
                        "method": "tools/call",
                        "params": {
                            "name": "get_gemini_usage_data",
                            "arguments": {"period": "custom", "start": "2026-12-15", "end": "2026-12-20"},
                        },
                    })
                    self.assertEqual(custom_call["result"]["structuredContent"]["period"], "custom")
                    self.assertEqual(custom_call["result"]["structuredContent"]["start_date"], "2026-12-15")
                    self.assertEqual(custom_call["result"]["structuredContent"]["end_date"], "2026-12-20")

                    filtered_call = rpc({
                        "jsonrpc": "2.0",
                        "id": 6,
                        "method": "tools/call",
                        "params": {
                            "name": "get_gemini_usage_data",
                            "arguments": {"period": "all", "model": "gemini-4-argon-trial", "limit": 250},
                        },
                    })
                    fc = filtered_call["result"]["structuredContent"]
                    self.assertEqual(fc["requests_filter"]["model"], "gemini-4-argon-trial")
                    self.assertTrue(all(r["model"] == "gemini-4-argon-trial" for r in fc["requests"]))
                finally:
                    proc.terminate()
                    proc.wait(timeout=5)

    def test_server_side_request_filtering_before_limit(self):
        now = datetime.now().astimezone()
        records = [
            {
                "time": now - timedelta(days=20),
                "ts": (now - timedelta(days=20)).timestamp(),
                "day": (now - timedelta(days=20)).date().isoformat(),
                "hour": "10",
                "agent": "Antigravity",
                "kind": "app",
                "conversation": "conv-old-argon",
                "step": 1,
                "model": "gemini-4-argon-trial",
                "raw_model": "gemini-4-argon-trial",
                "effort": "high",
                "input": 1000,
                "output": 200,
                "cache_read": 5000,
                "cache_write": 0,
                "tokens": 6200,
                "cost": 0.01,
                "ttft_ms": 1000,
                "duration_ms": 2000,
                "speed": 200.0,
                "response": "r1",
            },
            {
                "time": now - timedelta(hours=2),
                "ts": (now - timedelta(hours=2)).timestamp(),
                "day": (now - timedelta(hours=2)).date().isoformat(),
                "hour": "12",
                "agent": "Antigravity",
                "kind": "app",
                "conversation": "conv-new-1",
                "step": 2,
                "model": "gemini-4-neon",
                "raw_model": "gemini-4-neon-xhigh",
                "effort": "xhigh",
                "input": 2000,
                "output": 400,
                "cache_read": 10000,
                "cache_write": 0,
                "tokens": 12400,
                "cost": 0.02,
                "ttft_ms": 1200,
                "duration_ms": 3000,
                "speed": 222.2,
                "response": "r2",
            },
            {
                "time": now - timedelta(hours=1),
                "ts": (now - timedelta(hours=1)).timestamp(),
                "day": (now - timedelta(hours=1)).date().isoformat(),
                "hour": "13",
                "agent": "Antigravity",
                "kind": "app",
                "conversation": "conv-new-2",
                "step": 3,
                "model": "gemini-4-neon",
                "raw_model": "gemini-4-neon-xhigh",
                "effort": "xhigh",
                "input": 3000,
                "output": 500,
                "cache_read": 12000,
                "cache_write": 0,
                "tokens": 15500,
                "cost": 0.03,
                "ttft_ms": 1100,
                "duration_ms": 2600,
                "speed": 333.3,
                "response": "r3",
            },
        ]
        data = module.aggregate(records, "all", "all")
        # Unfiltered with limit=1 only includes the newest neon record
        unfiltered = module.serialize_report(data, 1, 0, 0, limit=1)
        self.assertEqual(unfiltered["requests_total"], 3)
        self.assertEqual(unfiltered["requests_matched"], 3)
        self.assertEqual(len(unfiltered["requests"]), 1)
        self.assertEqual(unfiltered["requests"][0]["model"], "gemini-4-neon")
        self.assertIsNone(unfiltered["requests_summary"])

        # Model filter MUST happen before limit so older argon record is returned
        by_model = module.serialize_report(data, 1, 0, 0, limit=1, req_model="gemini-4-argon-trial")
        self.assertEqual(by_model["requests_total"], 3)
        self.assertEqual(by_model["requests_matched"], 1)
        self.assertEqual(len(by_model["requests"]), 1)
        self.assertEqual(by_model["requests"][0]["conversation"], "conv-old-argon")
        self.assertEqual(by_model["requests_summary"]["requests"], 1)
        self.assertEqual(by_model["requests_summary"]["input"], 1000)

        # Search query filter MUST happen before limit too
        by_query = module.serialize_report(data, 1, 0, 0, limit=1, req_query="conv-old")
        self.assertEqual(by_query["requests_matched"], 1)
        self.assertEqual(len(by_query["requests"]), 1)
        self.assertEqual(by_query["requests"][0]["model"], "gemini-4-argon-trial")


if __name__ == "__main__":
    unittest.main()
