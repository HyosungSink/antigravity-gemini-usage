import gzip
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock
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
                "model": "gemini-4-unpriced-test",  # unpriced
                "raw_model": "gemini-4-unpriced-test-high",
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
        self.assertEqual(series["tf"], [1000, 1000])
        self.assertEqual(series["dur"], [2000, 2000])
        self.assertEqual(series["ch"], [9000, 9000])

        # Verify 0% cold miss encodes as 0 (not omitted) and 0-denominator encodes as -1
        cold = make(d1, 10, 60.0)
        cold["input"] = 1000
        cold["cache_read"] = 0
        empty_in = make(d2, 11, 60.0)
        empty_in["input"] = 0
        empty_in["cache_read"] = 0
        ch_agg = module.aggregate([cold, empty_in], "custom", "all", start_date="2026-12-10", end_date="2026-12-12")
        self.assertEqual(ch_agg["series"]["ch"], [0, -1])

        empty_agg = module.aggregate([], "7d", "all")
        self.assertEqual(empty_agg["series"]["ch"], [])
        self.assertEqual(empty_agg["series"]["dur"], [])

        # Verify 1h rolling window keeps records within last 60m and excludes older same-day records
        now_dt = datetime.now().astimezone()
        recent_rec = make(now_dt - timedelta(minutes=20), 20, 88.0)
        old_rec = make(now_dt - timedelta(minutes=90), 21, 77.0)
        h1_agg = module.aggregate([old_rec, recent_rec], "1h", "all")
        self.assertEqual(h1_agg["period"], "1h")
        self.assertEqual(h1_agg["totals"]["requests"], 1)
        self.assertEqual(h1_agg["series"]["sp"], [88])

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
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tmpcache = root / "cache"
            fake_home = root / "home"
            brain_root = root / "data" / "brain"
            settings_path = root / "settings.json"
            logs_dir = brain_root / "conv-e2e" / ".system_generated" / "logs"
            logs_dir.mkdir(parents=True)
            fake_home.mkdir()
            now_dt = datetime.now().astimezone()
            synth_lines = [
                json.dumps({
                    "step_index": 1,
                    "source": "MODEL",
                    "created_at": (now_dt - timedelta(minutes=10)).isoformat(timespec="seconds"),
                    "completed_at": (now_dt - timedelta(minutes=10) + timedelta(seconds=2)).isoformat(timespec="seconds"),
                    "model": "gemini-4-neon-high",
                    "input_tokens": 1200,
                    "output_tokens": 300,
                    "cache_read_tokens": 20000,
                }),
                json.dumps({
                    "step_index": 2,
                    "source": "MODEL",
                    "created_at": (now_dt - timedelta(minutes=5)).isoformat(timespec="seconds"),
                    "completed_at": (now_dt - timedelta(minutes=5) + timedelta(seconds=1)).isoformat(timespec="seconds"),
                    "model": "gemini-4-argon-low",
                    "input_tokens": 800,
                    "output_tokens": 180,
                    "cache_read_tokens": 12000,
                }),
            ]
            (logs_dir / "transcript_full.jsonl").write_text("\n".join(synth_lines), encoding="utf-8")
            env = {
                **os.environ,
                "HOME": str(fake_home),
                "ANTIGRAVITY_DATA_ROOT": str(root / "data"),
                "ANTIGRAVITY_BRAIN_ROOT": str(brain_root),
                "ANTIGRAVITY_USAGE_CACHE_DIR": str(tmpcache),
                "ANTIGRAVITY_USAGE_SETTINGS_PATH": str(settings_path),
            }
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
                    tool_map = {t["name"]: t for t in tools["result"]["tools"]}
                    names = set(tool_map)
                    self.assertIn("show_gemini_usage", names)
                    self.assertIn("get_usage_data", names)
                    self.assertIn("save_settings", names)
                    self.assertIn("include_traffic", tool_map["get_usage_data"]["inputSchema"]["properties"])
                    # aux_pane must hide floating composer so bottom pagination bar is never obscured
                    aux_eps = [
                        ep for ep in tool_map["show_gemini_usage"]["_meta"]["com.google.antigravity/ui"]["entrypoints"]
                        if ep.get("type") == "aux_pane"
                    ]
                    self.assertTrue(aux_eps and aux_eps[0].get("hideFloatingComposer") is True)
                    # get_usage_data schema allows "default" period
                    self.assertIn("default", tool_map["get_usage_data"]["inputSchema"]["properties"]["period"]["enum"])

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
                    sc = call["result"]["structuredContent"]
                    self.assertIn("totals", sc)
                    self.assertEqual(sc["totals"]["requests"], 2)
                    self.assertEqual(sc["heatmap"]["weeks"], 12)
                    self.assertIn("series", sc)
                    self.assertTrue(sc["drive_sync"]["traffic"]["omitted"])

                    traffic_call = rpc({
                        "jsonrpc": "2.0",
                        "id": 41,
                        "method": "tools/call",
                        "params": {"name": "get_usage_data", "arguments": {"period": "7d", "include_traffic": True}},
                    })
                    self.assertFalse(traffic_call["result"]["structuredContent"]["drive_sync"]["traffic"]["omitted"])
                    self.assertIn("daily", traffic_call["result"]["structuredContent"]["drive_sync"]["traffic"])

                    custom_call = rpc({
                        "jsonrpc": "2.0",
                        "id": 5,
                        "method": "tools/call",
                        "params": {
                            "name": "get_usage_data",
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
                            "arguments": {"period": "all", "model": "gemini-4-argon", "limit": 250},
                        },
                    })
                    fc = filtered_call["result"]["structuredContent"]
                    self.assertEqual(fc["requests_filter"]["model"], "gemini-4-argon")
                    self.assertEqual(len(fc["requests"]), 1)
                    self.assertTrue(all(r["model"] == "gemini-4-argon" for r in fc["requests"]))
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
        self.assertEqual(unfiltered["requests_offset"], 0)
        self.assertEqual(len(unfiltered["requests"]), 1)
        self.assertEqual(unfiltered["requests"][0]["conversation"], "conv-new-2")
        self.assertIsNone(unfiltered["requests_summary"])

        # Server-side offset pagination slices cleanly without losing totals
        page2 = module.serialize_report(data, 1, 0, 0, limit=1, offset=1)
        self.assertEqual(page2["requests_total"], 3)
        self.assertEqual(page2["requests_matched"], 3)
        self.assertEqual(page2["requests_offset"], 1)
        self.assertEqual(len(page2["requests"]), 1)
        self.assertEqual(page2["requests"][0]["conversation"], "conv-new-1")

        page3 = module.serialize_report(data, 1, 0, 0, limit=1, offset=2)
        self.assertEqual(page3["requests_offset"], 2)
        self.assertEqual(len(page3["requests"]), 1)
        self.assertEqual(page3["requests"][0]["conversation"], "conv-old-argon")

        beyond = module.serialize_report(data, 1, 0, 0, limit=1, offset=10)
        self.assertEqual(beyond["requests_offset"], 10)
        self.assertEqual(beyond["requests"], [])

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

    def test_checkpointed_wal_readonly_safety_and_step23_and_pure_tool_speed(self):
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

        def f_bytes(num, payload):
            return varint((num << 3) | 2) + varint(len(payload)) + payload

        def f_varint(num, val):
            return varint((num << 3) | 0) + varint(val)

        def pb_ts(sec):
            return f_varint(1, sec)

        def make_step_blob(t_start, t_first, t_end, inp, out, cr, resp, gen_idx):
            usage = f_varint(2, inp) + f_varint(3, out) + f_varint(5, cr) + f_bytes(11, resp.encode("utf-8"))
            gen_msg = f_varint(3, gen_idx)
            return (
                f_bytes(1, pb_ts(t_start))
                + f_bytes(6, pb_ts(t_first))
                + f_bytes(7, pb_ts(t_end))
                + f_bytes(9, usage)
                + f_bytes(20, gen_msg)
            )

        # gen_metadata with field 21 BEFORE field 19 (must prefer 19!) and another with only field 21
        gm0 = f_bytes(1, f_bytes(21, b"Gemini Neon (XHigh)") + f_bytes(19, b"gemini-4-neon"))
        gm1 = f_bytes(1, f_bytes(21, b"Gemini 4 Neon (High)"))
        self.assertEqual(module.protobuf_model(gm0), "gemini-4-neon")
        self.assertEqual(module.protobuf_model(gm1), "Gemini 4 Neon (High)")
        self.assertEqual(module.normalize_model("Gemini 4 Neon (High)"), "gemini-4-neon")
        self.assertEqual(module.normalize_model("Gemini Neon (XHigh)"), "gemini-4-neon")
        self.assertEqual(module.normalize_model("Orchestrator (Argon)"), "gemini-4-argon")
        self.assertEqual(module.extract_effort("Gemini 4 Neon (High)"), "high")

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            conv_id = "wal-audit-conv"
            jf = root / "brain" / conv_id / ".system_generated" / "logs" / "transcript_full.jsonl"
            jf.parent.mkdir(parents=True)
            entries = [
                # Pure tool_calls step: ttft=69s, dur=70s, out=7000 -> e2e speed=100 tok/s, ttft_ms=0
                {
                    "step_index": 10,
                    "source": "MODEL",
                    "created_at": datetime.fromtimestamp(1700000100, timezone.utc).isoformat(),
                    "model": "gemini-4-neon-xhigh",
                    "input_tokens": 1000,
                    "cache_read_tokens": 10000,
                    "output_tokens": 7000,
                    "tool_calls": [{"name": "write_file"}],
                },
                # SYSTEM CHECKPOINT (step_type=23) with no JSONL model -> enriched from gm1 ("Gemini 4 Neon (High)")
                {
                    "step_index": 20,
                    "source": "SYSTEM",
                    "type": "CHECKPOINT",
                    "created_at": datetime.fromtimestamp(1700000500, timezone.utc).isoformat(),
                    "input_tokens": 5000,
                    "cache_read_tokens": 250000,
                    "output_tokens": 3000,
                },
                # Rolled-back calls reusing step_index=30 minutes apart, with empty raw_model -> BOTH kept & inherited!
                {
                    "step_index": 30,
                    "source": "MODEL",
                    "created_at": datetime.fromtimestamp(1700000800, timezone.utc).isoformat(),
                    "input_tokens": 2000,
                    "cache_read_tokens": 0,
                    "output_tokens": 300,
                },
                {
                    "step_index": 30,
                    "source": "MODEL",
                    "created_at": datetime.fromtimestamp(1700001400, timezone.utc).isoformat(),
                    "input_tokens": 2100,
                    "cache_read_tokens": 0,
                    "output_tokens": 350,
                },
            ]
            jf.write_text("\n".join(json.dumps(e) for e in entries), encoding="utf-8")

            db = root / "conversations" / f"{conv_id}.db"
            db.parent.mkdir(parents=True)
            con = sqlite3.connect(db)
            con.execute("PRAGMA journal_mode=WAL")
            con.execute("CREATE TABLE steps (idx integer PRIMARY KEY, step_type integer, metadata blob)")
            con.execute("CREATE TABLE gen_metadata (idx integer PRIMARY KEY, data blob)")
            con.execute("INSERT INTO gen_metadata VALUES (0, ?)", (gm0,))
            con.execute("INSERT INTO gen_metadata VALUES (1, ?)", (gm1,))
            con.execute("INSERT INTO steps VALUES (10, 15, ?)", (make_step_blob(1700000100, 1700000169, 1700000170, 1000, 7000, 10000, "resp-tool", 0),))
            con.execute("INSERT INTO steps VALUES (20, 23, ?)", (make_step_blob(1700000500, 1700000505, 1700000520, 5000, 3000, 250000, "resp-ck", 1),))
            con.commit()
            # Cleanly checkpoint and close so -wal and -shm are absent (exact Antigravity idle WAL state!)
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            con.close()
            for suf in ("-wal", "-shm"):
                p = Path(f"{db}{suf}")
                if p.exists():
                    p.unlink()

            before_files = sorted(p.name for p in db.parent.iterdir())
            before_stat = (db.stat().st_mtime_ns, db.stat().st_size)

            recs, cacheable = module._parse_file_checked(jf, conv_id, "Antigravity", "app")
            after_files = sorted(p.name for p in db.parent.iterdir())
            after_stat = (db.stat().st_mtime_ns, db.stat().st_size)

            # ZERO side effects on Antigravity DB directory!
            self.assertEqual(before_files, after_files)
            self.assertEqual(before_stat, after_stat)
            self.assertTrue(cacheable)

            recs.sort(key=lambda r: r["ts"])
            self.assertEqual(len(recs), 4)

            # 1. Pure tool_calls: keeps e2e speed = 7000 / 70s = 100 tok/s & speed_e2e=True, ttft_ms = 0
            r_tool = recs[0]
            self.assertEqual(r_tool["step"], 10)
            self.assertEqual(r_tool["ttft_ms"], 0)
            self.assertEqual(r_tool["duration_ms"], 70000)
            self.assertAlmostEqual(r_tool["speed"], 100.0, places=1)
            self.assertTrue(r_tool["speed_e2e"])

            # 2. CHECKPOINT (step_type=23): model normalized from sfield 21 -> gemini-4-neon, flat base cost (no >200K surcharge)
            r_ck = recs[1]
            self.assertEqual(r_ck["step"], 20)
            self.assertEqual(r_ck["model"], "gemini-4-neon")
            self.assertEqual(r_ck["raw_model"], "checkpoint")
            self.assertEqual(r_ck["ttft_ms"], 5000)
            self.assertAlmostEqual(r_ck["speed"], 200.0, places=1)
            self.assertFalse(r_ck["speed_e2e"])
            # Flat base rates for gemini-4-neon: in=3.0, out=15.0, cr=0.15
            expected_ck_cost = (5000 * 3.0 + 3000 * 15.0 + 250000 * 0.15) / 1_000_000
            self.assertAlmostEqual(r_ck["cost"], expected_ck_cost, places=6)

            # 3. Both rolled-back step=30 calls preserved AND inherited gemini-4-neon from neighbor
            self.assertEqual(recs[2]["output"], 300)
            self.assertEqual(recs[3]["output"], 350)
            self.assertEqual(recs[2]["model"], "gemini-4-neon")
            self.assertEqual(recs[3]["model"], "gemini-4-neon")

            # 4. Pure tool_calls speed is EXCLUDED from avg_speed, speed_count, and speed chart series
            agg = module.aggregate(recs, "all", "all")
            self.assertEqual(agg["totals"]["requests"], 4)
            self.assertAlmostEqual(agg["totals"]["avg_speed"], 200.0, places=1)
            self.assertEqual(agg["totals"]["speed_count"], 1)
            self.assertEqual(agg["totals"]["speed_e2e_excluded"], 1)
            self.assertEqual(agg["totals"]["avg_ttft_ms"], 5000)
            self.assertEqual(agg["series"]["sp"], [0, 200, 0, 0])

    def test_tiered_pricing_argon_trial_markdown_unpriced_and_global_fork_dedup(self):
        # Flat base pricing across both <=200K and >200K context (no >200K public API surcharge)
        std_cost = module.record_cost("gemini-4-argon-trial", 100_000, 10_000, 100_000, 0)
        long_cost = module.record_cost("gemini-4-argon-trial", 100_001, 10_000, 100_000, 0)
        self.assertIsNotNone(std_cost)
        self.assertAlmostEqual(std_cost, (100_000 * 4.0 + 10_000 * 20.0 + 100_000 * 0.2) / 1_000_000, places=6)
        self.assertAlmostEqual(long_cost, (100_001 * 4.0 + 10_000 * 20.0 + 100_000 * 0.2) / 1_000_000, places=6)

        # Global cross-conversation response_id dedup even with empty annotation links
        now = datetime.now().astimezone()
        r1 = {"time": now, "ts": now.timestamp(), "day": now.date().isoformat(), "agent": "Antigravity", "kind": "app", "conversation": "main-a", "step": 1, "model": "gemini-4-unpriced-test", "raw_model": "", "effort": "", "input": 100, "output": 50, "cache_read": 0, "cache_write": 0, "cost": None, "ttft_ms": 0, "duration_ms": 0, "speed": 0.0, "response": "shared-resp-id"}
        r2 = {**r1, "conversation": "fork-b"}
        kept, removed = module.deduplicate_side_questions([r1, r2], {})
        self.assertEqual(removed, 1)
        self.assertEqual(len(kept), 1)

        # Markdown renders "—" instead of "$0.000" for unpriced models
        agg = module.aggregate(kept, "all", "all")
        md = module.markdown(agg, 1, 0, 0)
        self.assertIn("| gemini-4-unpriced-test | 1 | 150 | 0.00% | — |", md)

    def test_round2_buffered_thinking_tool_streaming_merge_served_alias_and_cache_cleanup(self):
        import sqlite3

        def varint(n):
            out = bytearray()
            while True:
                b = n & 0x7F
                n >>= 7
                out.append(b | 0x80 if n else b)
                if not n:
                    return bytes(out)

        fb = lambda num, payload: varint((num << 3) | 2) + varint(len(payload)) + payload
        fv = lambda num, val: varint((num << 3) | 0) + varint(val)
        ts_pb = lambda sec, nanos=0: fv(1, sec) + (fv(2, nanos) if nanos else b"")

        def step_blob(t0, t1, t2, inp, out, cr, resp, gen_idx):
            usage = fv(2, inp) + fv(3, out) + fv(5, cr) + fb(11, resp.encode("utf-8"))
            return fb(1, ts_pb(*t0)) + fb(6, ts_pb(*t1)) + fb(7, ts_pb(*t2)) + fb(9, usage) + fb(20, fv(3, gen_idx))

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            conv_id = "round2-conv"
            jf = root / "brain" / conv_id / ".system_generated" / "logs" / "transcript_full.jsonl"
            jf.parent.mkdir(parents=True)
            t_base = 1700010000
            entries = [
                # 1. Tool call with short buffered thinking (dec=200ms < 400ms) -> speed_e2e=True
                {
                    "step_index": 1,
                    "source": "MODEL",
                    "created_at": datetime.fromtimestamp(t_base, timezone.utc).isoformat(),
                    "model": "gemini-4-argon-medium",
                    "input_tokens": 1000,
                    "cache_read_tokens": 5000,
                    "output_tokens": 500,
                    "thinking": "brief plan",
                    "tool_calls": [{"name": "read_file"}],
                },
                # 2. Rolled-back call with same raw_model -> inherits served model gemini-4-argon-exp (no model split!)
                {
                    "step_index": 2,
                    "source": "MODEL",
                    "created_at": datetime.fromtimestamp(t_base + 120, timezone.utc).isoformat(),
                    "model": "gemini-4-argon-medium",
                    "input_tokens": 1100,
                    "cache_read_tokens": 5000,
                    "output_tokens": 400,
                },
                # 3. Streaming partial update with empty raw_model followed 1s later by DB-matched final line -> merged to 1!
                {
                    "step_index": 3,
                    "source": "MODEL",
                    "created_at": datetime.fromtimestamp(t_base + 300, timezone.utc).isoformat(),
                    "input_tokens": 1200,
                    "cache_read_tokens": 5000,
                    "output_tokens": 200,
                    "content": "partial",
                },
                {
                    "step_index": 3,
                    "source": "MODEL",
                    "created_at": datetime.fromtimestamp(t_base + 301, timezone.utc).isoformat(),
                    "input_tokens": 1200,
                    "cache_read_tokens": 5000,
                    "output_tokens": 400,
                    "content": "final answer",
                },
            ]
            jf.write_text("\n".join(json.dumps(e) for e in entries), encoding="utf-8")

            db = root / "conversations" / f"{conv_id}.db"
            db.parent.mkdir(parents=True)
            con = sqlite3.connect(db)
            con.execute("PRAGMA journal_mode=WAL")
            con.execute("CREATE TABLE steps (idx integer PRIMARY KEY, step_type integer, metadata blob)")
            con.execute("CREATE TABLE gen_metadata (idx integer PRIMARY KEY, data blob)")
            con.execute("INSERT INTO gen_metadata VALUES (0, ?)", (fb(1, fb(19, b"gemini-4-argon-exp")),))
            # Step 1: ttft=9.8s, dur=10.0s (dec=200ms)
            con.execute("INSERT INTO steps VALUES (1, 15, ?)", (step_blob((t_base, 0), (t_base + 9, 800_000_000), (t_base + 10, 0), 1000, 500, 5000, "r-tool-think", 0),))
            # Step 3: normal streamed call (ttft=2s, dur=4s -> dec=2s -> 200 tok/s)
            con.execute("INSERT INTO steps VALUES (3, 15, ?)", (step_blob((t_base + 301, 0), (t_base + 303, 0), (t_base + 305, 0), 1200, 400, 5000, "r-stream", 0),))
            con.commit()

            # Test A: LIVE WAL DB (con still open, -wal/-shm present) reads cleanly via mode=ro!
            recs_live, ok_live = module._parse_file_checked(jf, conv_id, "Antigravity", "app")
            self.assertTrue(ok_live)
            self.assertEqual(len(recs_live), 3)

            # Test B: CLEANLY CLOSED/CHECKPOINTED WAL DB (-wal/-shm absent) reads cleanly via immutable=1 with ZERO files created!
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            con.close()
            for suf in ("-wal", "-shm"):
                p = Path(f"{db}{suf}")
                if p.exists():
                    p.unlink()
            before_names = sorted(p.name for p in db.parent.iterdir())
            recs, ok = module._parse_file_checked(jf, conv_id, "Antigravity", "app")
            after_names = sorted(p.name for p in db.parent.iterdir())
            self.assertTrue(ok)
            self.assertEqual(before_names, after_names)

            recs.sort(key=lambda r: r["ts"])
            # Expect exactly 3 records (step 3 streaming partial was cleanly deduplicated!)
            self.assertEqual(len(recs), 3)
            # Step 1 (short thinking + tool_calls + dec=200ms) classified as speed_e2e
            self.assertTrue(recs[0]["speed_e2e"])
            self.assertEqual(recs[0]["ttft_ms"], 0)
            self.assertAlmostEqual(recs[0]["speed"], 50.0, places=1)
            # Step 2 (rolled-back gemini-4-argon-medium) reused same-conversation served model gemini-4-argon-exp!
            self.assertEqual(recs[1]["model"], "gemini-4-argon-exp")
            # Step 3 (normal streamed) kept 200 tok/s and speed_e2e=False
            self.assertFalse(recs[2]["speed_e2e"])
            self.assertAlmostEqual(recs[2]["speed"], 200.0, places=1)
            self.assertEqual(recs[2]["model"], "gemini-4-argon-exp")

            # Deterministic global dedup keeps earliest-started conversation regardless of list order!
            t1 = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)
            t2 = datetime(2026, 12, 20, 11, 0, tzinfo=timezone.utc)
            later_fork = {"time": t2, "ts": t2.timestamp(), "conversation": "z-fork", "response": "shared-x", "model": "gemini-4-neon", "input": 10, "output": 5, "cache_read": 0, "cache_write": 0}
            earlier_main = {"time": t1, "ts": t1.timestamp(), "conversation": "a-main", "response": "shared-x", "model": "gemini-4-neon", "input": 10, "output": 5, "cache_read": 0, "cache_write": 0}
            kept, removed = module.deduplicate_side_questions([later_fork, earlier_main], {})
            self.assertEqual(removed, 1)
            self.assertEqual(kept[0]["conversation"], "a-main")

            # Stale cache version cleanup
            cache_dir = root / "cache"
            cache_dir.mkdir()
            old_v2 = cache_dir / "records-cache-v2.json"
            old_v5 = cache_dir / "records-cache-v5.json"
            cur_cache = cache_dir / f"records-cache-v{module.CACHE_VERSION}.json"
            old_v2.write_text("{}", encoding="utf-8")
            old_v5.write_text("{}", encoding="utf-8")
            store = module.UsageStore(async_save=False)
            store._write_cache_bytes(cur_cache, json.dumps({"version": module.CACHE_VERSION, "files": {}}))
            self.assertTrue(cur_cache.exists())
            self.assertFalse(old_v2.exists())
            self.assertFalse(old_v5.exists())

    def test_ui_settings_persistence_sanitization_and_worker(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings_file = Path(tmp) / "settings.json"
            old_env = os.environ.get("ANTIGRAVITY_USAGE_SETTINGS_PATH")
            os.environ["ANTIGRAVITY_USAGE_SETTINGS_PATH"] = str(settings_file)
            try:
                # Defaults when file does not exist
                defaults = module.load_ui_settings()
                self.assertEqual(defaults["model_display"], "element")
                self.assertEqual(defaults["lang"], "auto")
                self.assertEqual(defaults["default_period"], "7d")
                self.assertEqual(defaults["rows_per_page"], 15)
                self.assertEqual(defaults["auto_refresh_sec"], 10)
                self.assertEqual(defaults["default_x_scale"], "active")
                self.assertEqual(defaults["default_additive_mode"], "cumulative")
                self.assertTrue(defaults["semantic_colors"])

                # Partial save + custom rows_per_page + auto_refresh_sec + sanitization of invalid values
                saved = module.save_ui_settings({
                    "model_display": "element_name",
                    "default_period": "30d",
                    "rows_per_page": 37,
                    "auto_refresh_sec": 30,
                    "semantic_colors": False,
                    "lang": "invalid-lang",
                    "default_x_scale": "bogus",
                    "extra_key": "ignored",
                })
                self.assertEqual(saved["model_display"], "element_name")
                self.assertEqual(saved["default_period"], "30d")
                self.assertEqual(saved["rows_per_page"], 37)
                self.assertEqual(saved["auto_refresh_sec"], 30)
                self.assertFalse(saved["semantic_colors"])
                self.assertEqual(saved["lang"], "auto")
                self.assertEqual(saved["default_x_scale"], "active")
                self.assertNotIn("extra_key", saved)
                self.assertTrue(settings_file.is_file())

                # Reload from disk reflects persisted values
                reloaded = module.load_ui_settings()
                self.assertEqual(reloaded, saved)

                # Bool / out-of-range rows_per_page & invalid auto_refresh_sec ignored
                self.assertEqual(module.save_ui_settings({"rows_per_page": True})["rows_per_page"], 37)
                self.assertEqual(module.save_ui_settings({"rows_per_page": 0})["rows_per_page"], 37)
                self.assertEqual(module.save_ui_settings({"rows_per_page": 999})["rows_per_page"], 37)
                self.assertEqual(module.save_ui_settings({"auto_refresh_sec": 12})["auto_refresh_sec"], 30)
                self.assertEqual(module.save_ui_settings({"auto_refresh_sec": True})["auto_refresh_sec"], 30)
                self.assertEqual(module.save_ui_settings({"auto_refresh_sec": 0})["auto_refresh_sec"], 0)

                # Reset restores defaults
                reset_val = module.save_ui_settings({}, reset=True)
                self.assertEqual(reset_val, module.DEFAULT_UI_SETTINGS)
                self.assertEqual(module.load_ui_settings(), module.DEFAULT_UI_SETTINGS)

                # Unwritable settings path raises OSError instead of faking success
                blocker = Path(tmp) / "not-a-dir"
                blocker.write_text("x", encoding="utf-8")
                os.environ["ANTIGRAVITY_USAGE_SETTINGS_PATH"] = str(blocker / "settings.json")
                with self.assertRaises(OSError):
                    module.save_ui_settings({"rows_per_page": 25})
                os.environ["ANTIGRAVITY_USAGE_SETTINGS_PATH"] = str(settings_file)

                # gemini-4-helium flat pricing ($1.50/$7.50/$0.075 across 1M context) & aliases
                self.assertEqual(module.normalize_model("gemini-titanium-high"), "gemini-4-titanium")
                self.assertEqual(module.normalize_model("Orchestrator (Helium)"), "gemini-4-helium")
                self.assertAlmostEqual(module.record_cost("gemini-4-helium", 100_000, 10_000, 50_000, 0), 0.22875, places=6)
                self.assertAlmostEqual(module.record_cost("gemini-4-helium", 250_000, 10_000, 50_000, 0), 0.45375, places=6)

                # Underlying model aliases merge cleanly into canonical base models
                self.assertEqual(module.normalize_model("gemini-flash-worker-agy"), "gemini-4-hydrogen")
                self.assertEqual(module.normalize_model("gemini-pro-orchestrator-g1-pro"), "gemini-4-argon")
                self.assertEqual(module.normalize_model("gemini-pro-orchestrator-neon"), "gemini-4-neon")
                self.assertEqual(module.normalize_model("gemini-pro-orchestrator-neon-high"), "gemini-4-neon")
                self.assertEqual(module.normalize_model("gemini-pro-orchestrator-carbon"), "gemini-4-carbon")
                self.assertEqual(module.normalize_model("gemini-orchestrator-neon-trial"), "gemini-4-neon")
                self.assertEqual(module.normalize_model("gemini-4-argon-trial"), "gemini-4-argon")
                self.assertEqual(module.normalize_model("gemini-4-neon-trial"), "gemini-4-neon")
                self.assertEqual(
                    module.record_cost("gemini-pro-orchestrator-neon", 100_000, 10_000, 50_000, 0),
                    module.record_cost("gemini-4-neon", 100_000, 10_000, 50_000, 0),
                )
                self.assertEqual(
                    module.record_cost("gemini-pro-orchestrator-carbon", 250_000, 10_000, 50_000, 0),
                    module.record_cost("gemini-4-carbon", 250_000, 10_000, 50_000, 0),
                )
                self.assertAlmostEqual(
                    module.record_cost("gemini-4-carbon", 100_000, 10_000, 50_000, 0),
                    4.0 * module.record_cost("gemini-4-neon", 100_000, 10_000, 50_000, 0),
                    places=6,
                )
                self.assertEqual(
                    module.record_cost("gemini-flash-worker-agy", 100_000, 10_000, 50_000, 0),
                    module.record_cost("gemini-4-hydrogen", 100_000, 10_000, 50_000, 0),
                )
                self.assertEqual(
                    module.record_cost("gemini-flash-worker-agy", 250_000, 10_000, 50_000, 0),
                    module.record_cost("gemini-4-hydrogen", 250_000, 10_000, 50_000, 0),
                )
                self.assertEqual(
                    module.record_cost("gemini-pro-orchestrator-g1-pro", 100_000, 10_000, 50_000, 0),
                    module.record_cost("gemini-4-argon", 100_000, 10_000, 50_000, 0),
                )
                self.assertEqual(
                    module.record_cost("gemini-pro-orchestrator-g1-pro", 250_000, 10_000, 50_000, 0),
                    module.record_cost("gemini-4-argon", 250_000, 10_000, 50_000, 0),
                )

                # Worker mode: save_settings, get_settings, period="default", and ensure_page_fit
                worker_env = dict(os.environ)
                worker_env["ANTIGRAVITY_USAGE_SETTINGS_PATH"] = str(settings_file)
                worker_env["ANTIGRAVITY_USAGE_CACHE_DIR"] = "off"
                worker_env["ANTIGRAVITY_BRAIN_ROOT"] = str(Path(tmp) / "empty_brain")
                worker_env["ANTIGRAVITY_DATA_ROOT"] = str(Path(tmp) / "empty_data")
                with subprocess.Popen(
                    [sys.executable, str(SCRIPT), "--worker"],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    env=worker_env,
                ) as proc:
                    try:
                        assert proc.stdin and proc.stdout
                        proc.stdin.write(json.dumps({"id": 1, "cmd": "save_settings", "settings": {"model_display": "text", "default_period": "30d"}}) + "\n")
                        proc.stdin.write(json.dumps({"id": 2, "cmd": "get_settings"}) + "\n")
                        proc.stdin.write(json.dumps({"id": 3, "cmd": "query", "period": "default", "limit": 250, "ensure_page_fit": True}) + "\n")
                        proc.stdin.flush()
                        r1 = json.loads(proc.stdout.readline())
                        r2 = json.loads(proc.stdout.readline())
                        r3 = json.loads(proc.stdout.readline())
                        self.assertTrue(r1["ok"])
                        self.assertEqual(r1["data"]["model_display"], "text")
                        self.assertEqual(r1["data"]["default_period"], "30d")
                        self.assertTrue(r2["ok"])
                        self.assertEqual(r2["data"]["model_display"], "text")
                        self.assertTrue(r3["ok"])
                        self.assertEqual(r3["data"]["period"], "30d")
                        self.assertEqual(r3["data"]["settings"]["model_display"], "text")
                    finally:
                        proc.terminate()
                        proc.wait(timeout=5)

                # MCP end-to-end: save_settings, get_usage_data(period="default"), and 64-char limit
                with subprocess.Popen(
                    ["node", str(MCP_SCRIPT)],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    env=worker_env,
                ) as mcp_proc:
                    try:
                        def mcp_rpc(msg):
                            mcp_proc.stdin.write(json.dumps(msg) + "\n")
                            mcp_proc.stdin.flush()
                            return json.loads(mcp_proc.stdout.readline())

                        tools = mcp_rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
                        tool_names = {t["name"] for t in tools["result"]["tools"]}
                        self.assertIn("save_settings", tool_names)
                        self.assertIn("get_usage_data", tool_names)
                        # Antigravity prefixes plugin MCP tools as mcp_<plugin>_<server>_<tool> (<= 64 chars)
                        for tname in tool_names:
                            full = f"mcp_antigravity-gemini-usage_gemini-usage_{tname}"
                            self.assertLessEqual(len(full), 60, f"tool name too close to 64-char cap: {full}")

                        saved_res = mcp_rpc({
                            "jsonrpc": "2.0",
                            "id": 2,
                            "method": "tools/call",
                            "params": {
                                "name": "save_settings",
                                "arguments": {"model_display": "element", "default_period": "all", "rows_per_page": 10, "semantic_colors": False},
                            },
                        })
                        sc = saved_res["result"]["structuredContent"]
                        self.assertEqual(sc["model_display"], "element")
                        self.assertEqual(sc["default_period"], "all")
                        self.assertEqual(sc["rows_per_page"], 10)
                        self.assertFalse(sc["semantic_colors"])

                        show_res = mcp_rpc({
                            "jsonrpc": "2.0",
                            "id": 3,
                            "method": "tools/call",
                            "params": {"name": "show_gemini_usage", "arguments": {}},
                        })
                        self.assertEqual(show_res["result"]["structuredContent"]["period"], "all")
                        self.assertEqual(show_res["result"]["structuredContent"]["settings"]["model_display"], "element")
                        self.assertFalse(show_res["result"]["structuredContent"]["settings"]["semantic_colors"])

                        data_res = mcp_rpc({
                            "jsonrpc": "2.0",
                            "id": 4,
                            "method": "tools/call",
                            "params": {"name": "get_usage_data", "arguments": {"period": "default"}},
                        })
                        self.assertEqual(data_res["result"]["structuredContent"]["period"], "all")
                    finally:
                        mcp_proc.terminate()
                        mcp_proc.wait(timeout=5)
            finally:
                if old_env is None:
                    os.environ.pop("ANTIGRAVITY_USAGE_SETTINGS_PATH", None)
                else:
                    os.environ["ANTIGRAVITY_USAGE_SETTINGS_PATH"] = old_env

    def test_thinking_token_split_and_short_tail_speed_guards(self) -> None:
        import sqlite3

        def varint(n):
            out = bytearray()
            while True:
                b = n & 0x7F
                n >>= 7
                out.append(b | 0x80 if n else b)
                if not n:
                    return bytes(out)

        fb = lambda num, payload: varint((num << 3) | 2) + varint(len(payload)) + payload
        fv = lambda num, val: varint((num << 3) | 0) + varint(val)
        ts_pb = lambda sec, nanos=0: fv(1, sec) + (fv(2, nanos) if nanos else b"")

        def step_blob(t0, t1, t2, inp, out, cr, resp, gen_idx, think_tok=0, ans_tok=0):
            usage = fv(2, inp) + fv(3, out) + fv(5, cr)
            if think_tok or ans_tok:
                usage += fv(9, think_tok) + fv(10, ans_tok)
            usage += fb(11, resp.encode("utf-8"))
            parts = fb(1, ts_pb(*t0))
            if t1 is not None:
                parts += fb(6, ts_pb(*t1))
            parts += fb(7, ts_pb(*t2)) + fb(9, usage) + fb(20, fv(3, gen_idx))
            return parts

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            conv_id = "speed-split-conv"
            jf = root / "brain" / conv_id / ".system_generated" / "logs" / "transcript_full.jsonl"
            jf.parent.mkdir(parents=True)
            t0 = 1700020000
            entries = [
                # 1. Silent thinking (no thinking summary) + 4s decode -> answer-only speed (800 / 4s = 200 tok/s)
                {
                    "step_index": 1,
                    "source": "MODEL",
                    "created_at": datetime.fromtimestamp(t0, timezone.utc).isoformat(),
                    "model": "gemini-4-neon-xhigh",
                    "input_tokens": 1000,
                    "cache_read_tokens": 5000,
                    "output_tokens": 1000,
                    "content": "steady reply after silent thinking",
                },
                # 2. Streamed thinking summary + 4s decode -> full output speed (1000 / 4s = 250 tok/s)
                {
                    "step_index": 2,
                    "source": "MODEL",
                    "created_at": datetime.fromtimestamp(t0 + 60, timezone.utc).isoformat(),
                    "model": "gemini-4-neon-xhigh",
                    "input_tokens": 1000,
                    "cache_read_tokens": 5000,
                    "output_tokens": 1000,
                    "thinking": "detailed streamed thinking summary",
                    "content": "steady reply with thinking summary",
                },
                # 3. Short-tail text reply (dec=200ms < 1000ms) -> short_e2e, real TTFT=10000ms preserved!
                {
                    "step_index": 3,
                    "source": "MODEL",
                    "created_at": datetime.fromtimestamp(t0 + 120, timezone.utc).isoformat(),
                    "model": "gemini-4-neon-xhigh",
                    "input_tokens": 1000,
                    "cache_read_tokens": 5000,
                    "output_tokens": 145,
                    "content": "short status update",
                },
                # 4. Short thinking summary tail (dec=1200ms < 1500ms) -> short_e2e, real TTFT=4000ms preserved!
                {
                    "step_index": 4,
                    "source": "MODEL",
                    "created_at": datetime.fromtimestamp(t0 + 180, timezone.utc).isoformat(),
                    "model": "gemini-4-neon-xhigh",
                    "input_tokens": 1000,
                    "cache_read_tokens": 5000,
                    "output_tokens": 600,
                    "thinking": "brief summary block",
                    "tool_calls": [{"name": "read_file"}],
                },
                # 5. High TTFT ratio (ttft=19s, dur=20.5s -> 92.7% > 90%) -> short_e2e, real TTFT=19000ms preserved!
                {
                    "step_index": 5,
                    "source": "MODEL",
                    "created_at": datetime.fromtimestamp(t0 + 240, timezone.utc).isoformat(),
                    "model": "gemini-4-neon-xhigh",
                    "input_tokens": 1000,
                    "cache_read_tokens": 5000,
                    "output_tokens": 500,
                    "content": "reply after very long prefill",
                },
                # 6. Pure tool call -> tool_e2e, ttft_ms=0
                {
                    "step_index": 6,
                    "source": "MODEL",
                    "created_at": datetime.fromtimestamp(t0 + 300, timezone.utc).isoformat(),
                    "model": "gemini-4-neon-xhigh",
                    "input_tokens": 1000,
                    "cache_read_tokens": 5000,
                    "output_tokens": 200,
                    "tool_calls": [{"name": "run_command"}],
                },
                # 7. Missing TTFT timestamp in DB -> no_ttft_e2e, ttft_ms=0
                {
                    "step_index": 7,
                    "source": "MODEL",
                    "created_at": datetime.fromtimestamp(t0 + 360, timezone.utc).isoformat(),
                    "model": "gemini-4-neon-xhigh",
                    "input_tokens": 1000,
                    "cache_read_tokens": 5000,
                    "output_tokens": 250,
                    "content": "unstreamed reply",
                },
            ]
            jf.write_text("\n".join(json.dumps(e) for e in entries), encoding="utf-8")

            db = root / "conversations" / f"{conv_id}.db"
            db.parent.mkdir(parents=True)
            con = sqlite3.connect(db)
            con.execute("PRAGMA journal_mode=WAL")
            con.execute("CREATE TABLE steps (idx integer PRIMARY KEY, step_type integer, metadata blob)")
            con.execute("CREATE TABLE gen_metadata (idx integer PRIMARY KEY, data blob)")
            con.execute("INSERT INTO gen_metadata VALUES (0, ?)", (fb(1, fb(19, b"gemini-4-neon")),))
            con.execute("INSERT INTO steps VALUES (1, 15, ?)", (step_blob((t0, 0), (t0 + 4, 0), (t0 + 8, 0), 1000, 1000, 5000, "sp-1", 0, 200, 800),))
            con.execute("INSERT INTO steps VALUES (2, 15, ?)", (step_blob((t0 + 60, 0), (t0 + 62, 0), (t0 + 66, 0), 1000, 1000, 5000, "sp-2", 0, 600, 400),))
            con.execute("INSERT INTO steps VALUES (3, 15, ?)", (step_blob((t0 + 120, 0), (t0 + 130, 0), (t0 + 130, 200_000_000), 1000, 145, 5000, "sp-3", 0, 120, 25),))
            con.execute("INSERT INTO steps VALUES (4, 15, ?)", (step_blob((t0 + 180, 0), (t0 + 184, 0), (t0 + 185, 200_000_000), 1000, 600, 5000, "sp-4", 0, 400, 200),))
            con.execute("INSERT INTO steps VALUES (5, 15, ?)", (step_blob((t0 + 240, 0), (t0 + 259, 0), (t0 + 260, 500_000_000), 1000, 500, 5000, "sp-5", 0, 100, 400),))
            con.execute("INSERT INTO steps VALUES (6, 15, ?)", (step_blob((t0 + 300, 0), (t0 + 309, 900_000_000), (t0 + 310, 0), 1000, 200, 5000, "sp-6", 0, 150, 50),))
            con.execute("INSERT INTO steps VALUES (7, 15, ?)", (step_blob((t0 + 360, 0), None, (t0 + 365, 0), 1000, 250, 5000, "sp-7", 0, 50, 200),))
            con.commit()
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            con.close()
            for suf in ("-wal", "-shm"):
                p = Path(f"{db}{suf}")
                if p.exists():
                    p.unlink()

            before_files = sorted(p.name for p in db.parent.iterdir())
            recs, cacheable = module._parse_file_checked(jf, conv_id, "Antigravity", "app")
            after_files = sorted(p.name for p in db.parent.iterdir())
            self.assertTrue(cacheable)
            self.assertEqual(before_files, after_files)

            recs.sort(key=lambda r: r["step"])
            self.assertEqual(len(recs), 7)

            # 1. Silent thinking -> answer_tokens only (800 / 4s = 200), billing still uses full 1000 output
            self.assertEqual(recs[0]["thinking_tokens"], 200)
            self.assertEqual(recs[0]["answer_tokens"], 800)
            self.assertEqual(recs[0]["speed_kind"], "decode_answer")
            self.assertFalse(recs[0]["speed_e2e"])
            self.assertAlmostEqual(recs[0]["speed"], 200.0, places=1)
            self.assertEqual(recs[0]["output"], 1000)

            # 2. Streamed thinking summary -> full output (1000 / 4s = 250)
            self.assertEqual(recs[1]["speed_kind"], "decode")
            self.assertFalse(recs[1]["speed_e2e"])
            self.assertAlmostEqual(recs[1]["speed"], 250.0, places=1)

            # 3. Short-tail text reply -> short_e2e, real TTFT preserved, honest e2e speed (~14.2)
            self.assertEqual(recs[2]["speed_kind"], "short_e2e")
            self.assertTrue(recs[2]["speed_e2e"])
            self.assertEqual(recs[2]["ttft_ms"], 10000)
            self.assertAlmostEqual(recs[2]["speed"], 145 / 10.2, places=1)

            # 4. Short thinking summary tail (<1.5s) -> short_e2e, real TTFT preserved
            self.assertEqual(recs[3]["speed_kind"], "short_e2e")
            self.assertTrue(recs[3]["speed_e2e"])
            self.assertEqual(recs[3]["ttft_ms"], 4000)

            # 5. High TTFT ratio (>90%) -> short_e2e, real TTFT preserved
            self.assertEqual(recs[4]["speed_kind"], "short_e2e")
            self.assertTrue(recs[4]["speed_e2e"])
            self.assertEqual(recs[4]["ttft_ms"], 19000)

            # 6. Pure tool call -> tool_e2e, ttft_ms cleared to 0
            self.assertEqual(recs[5]["speed_kind"], "tool_e2e")
            self.assertTrue(recs[5]["speed_e2e"])
            self.assertEqual(recs[5]["ttft_ms"], 0)
            self.assertAlmostEqual(recs[5]["speed"], 20.0, places=1)

            # 7. Missing TTFT -> no_ttft_e2e, ttft_ms=0
            self.assertEqual(recs[6]["speed_kind"], "no_ttft_e2e")
            self.assertTrue(recs[6]["speed_e2e"])
            self.assertEqual(recs[6]["ttft_ms"], 0)
            self.assertAlmostEqual(recs[6]["speed"], 50.0, places=1)

            # Aggregate: weighted avg_speed = (800 + 1000) / (4s + 4s) = 225.0 (NOT 250.0!)
            agg = module.aggregate(recs, "all", "all")
            self.assertAlmostEqual(agg["totals"]["avg_speed"], 225.0, places=1)
            self.assertEqual(agg["totals"]["speed_count"], 2)
            self.assertEqual(agg["totals"]["speed_e2e_excluded"], 5)
            self.assertEqual(agg["totals"]["speed_tool_excluded"], 1)
            self.assertEqual(agg["totals"]["speed_short_excluded"], 4)
            # Real TTFTs from steps 1..5 preserved in avg_ttft_ms: (4+2+10+4+19)/5 = 7.8s
            self.assertEqual(agg["totals"]["avg_ttft_ms"], 7800)
            self.assertEqual(agg["series"]["sp"], [200, 250, 0, 0, 0, 0, 0])

            # Compact disk cache v9 roundtrip preserves split & speed_output exactly
            packed = module._serialize_records_compact([1, 2, 3, 4, 5, 6], "Antigravity", "app", conv_id, recs)
            _, unpacked = module._deserialize_entry_compact(packed)
            agg_cached = module.aggregate(unpacked, "all", "all")
            self.assertAlmostEqual(agg_cached["totals"]["avg_speed"], 225.0, places=1)
            self.assertEqual(agg_cached["totals"]["speed_tool_excluded"], 1)
            self.assertEqual(agg_cached["totals"]["speed_short_excluded"], 4)
            self.assertEqual(unpacked[0]["thinking_tokens"], 200)
            self.assertEqual(unpacked[0]["answer_tokens"], 800)
            self.assertEqual(unpacked[0]["speed_kind"], "decode_answer")

            # Serialized report strips internal speed_output, keeps thinking_tokens/answer_tokens/speed_kind
            rep = module.serialize_report(agg, 1, 0, 0)
            self.assertNotIn("speed_output", rep["requests"][0])
            self.assertIn("speed_kind", rep["requests"][0])
            self.assertIn("thinking_tokens", rep["requests"][0])
            self.assertIn("answer_tokens", rep["requests"][0])

            # Markdown includes speed exclusion footnote
            md = module.markdown(agg, 1, 0, 0)
            self.assertIn("纯工具 1", md)
            self.assertIn("短尾解码 4", md)

    def test_server_quota_parsing_caching_degradation_and_mcp_endpoint(self) -> None:
        sample_stdout = json.dumps({
            "status": "SUCCESS",
            "command": {
                "name": "usage",
                "data": {
                    "description": "Shared per-group limits",
                    "groups": [
                        {
                            "name": "Gemini Models",
                            "description": "Gemini Neon, Hydrogen",
                            "buckets": [
                                {"id": "gemini-weekly", "name": "Weekly Limit Remaining", "window": "weekly", "remaining_fraction": 0.861, "reset_time": "2026-12-26T11:40:19Z"},
                                {"id": "gemini-5h", "name": "Five Hour Limit Remaining", "window": "5h", "remaining_fraction": 0.901, "reset_time": "2026-12-21T11:00:17Z"},
                            ],
                        },
                        {
                            "name": "Claude and GPT models",
                            "description": "Claude Opus 5.5, Sonnet 5.5",
                            "buckets": [
                                {"id": "3p-weekly", "name": "Weekly Limit Remaining", "window": "weekly", "remaining_fraction": 1},
                                {"id": "3p-5h", "name": "Five Hour Limit Remaining", "window": "5h", "remaining_fraction": 1},
                            ],
                        },
                    ],
                },
            },
        })

        # 1. Parser sorts 5h before weekly & computes clean short names
        parsed = module._parse_agy_usage_output(sample_stdout, "", 0)
        self.assertEqual(parsed["status"], "ok")
        self.assertEqual([g["short_name"] for g in parsed["groups"]], ["Gemini", "Claude/GPT"])
        self.assertEqual([b["window"] for b in parsed["groups"][0]["buckets"]], ["5h", "weekly"])
        self.assertAlmostEqual(parsed["groups"][0]["buckets"][0]["remaining_fraction"], 0.901, places=3)

        # 2. Outdated CLI and unsupported auth degrade cleanly
        outdated = module._parse_agy_usage_output("Usage of agy:\n  --help\n", "", 2)
        self.assertEqual(outdated["status"], "unavailable")
        self.assertEqual(outdated["reason"], "cli_outdated")
        byok = module._parse_agy_usage_output(json.dumps({"status": "ERROR", "error": "Not available when signed in with API key"}), "", 1)
        self.assertEqual(byok["status"], "unavailable")
        self.assertEqual(byok["reason"], "not_supported_auth")

        # 3. Disk cache, hit-without-exec, transient failure preservation, and MCP get_quota tool
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cache_dir = tmp_path / "cache"
            settings_file = tmp_path / "settings.json"
            count_file = tmp_path / "calls.txt"
            mode_file = tmp_path / "mode.txt"
            mode_file.write_text("ok", encoding="utf-8")

            fake_agy = tmp_path / "fake_agy.py"
            fake_agy.write_text(
                f"#!{sys.executable}\n"
                "import sys\n"
                "from pathlib import Path\n"
                f"cf = Path({str(count_file)!r})\n"
                f"mf = Path({str(mode_file)!r})\n"
                "n = int(cf.read_text()) if cf.exists() else 0\n"
                "cf.write_text(str(n + 1))\n"
                "mode = mf.read_text().strip()\n"
                "if mode == 'ok':\n"
                f"    sys.stdout.write({sample_stdout!r})\n"
                "    sys.exit(0)\n"
                "sys.stderr.write('temporary network error\\n')\n"
                "sys.exit(1)\n",
                encoding="utf-8",
            )
            fake_agy.chmod(0o755)

            fake_home = tmp_path / "home"
            fake_home.mkdir(exist_ok=True)
            fake_data = tmp_path / "data"
            (fake_data / "brain").mkdir(parents=True, exist_ok=True)

            old_home_env = os.environ.get("HOME")
            old_data_env = os.environ.get("ANTIGRAVITY_DATA_ROOT")
            old_brain_env = os.environ.get("ANTIGRAVITY_BRAIN_ROOT")
            old_cache_env = os.environ.get("ANTIGRAVITY_USAGE_CACHE_DIR")
            old_agy_env = os.environ.get("ANTIGRAVITY_AGY_BIN")
            old_set_env = os.environ.get("ANTIGRAVITY_USAGE_SETTINGS_PATH")
            try:
                os.environ["HOME"] = str(fake_home)
                os.environ["ANTIGRAVITY_DATA_ROOT"] = str(fake_data)
                os.environ["ANTIGRAVITY_BRAIN_ROOT"] = str(fake_data / "brain")
                os.environ["ANTIGRAVITY_USAGE_CACHE_DIR"] = str(cache_dir)
                os.environ["ANTIGRAVITY_USAGE_SETTINGS_PATH"] = str(settings_file)
                os.environ["ANTIGRAVITY_AGY_BIN"] = "none"
                module._QUOTA_MEM_CACHE = (None, None)

                # Missing binary -> cli_missing
                miss = module.fetch_server_quota(force=True)
                self.assertEqual(miss["status"], "unavailable")
                self.assertEqual(miss["reason"], "cli_missing")

                # Valid fake agy -> fetches once with 5-min TTL, writes cache, second non-forced call hits cache (calls == 1)
                os.environ["ANTIGRAVITY_AGY_BIN"] = str(fake_agy)
                first = module.fetch_server_quota(force=True, activity_sig="10:1700000000.0")
                self.assertEqual(first["status"], "ok")
                self.assertEqual(first["ttl_sec"], 300)
                self.assertEqual(first["activity_sig"], "10:1700000000.0")
                self.assertEqual(len(first["groups"]), 2)
                self.assertFalse(first["stale"])
                self.assertEqual(int(count_file.read_text()), 1)

                second = module.fetch_server_quota(force=False, activity_sig="10:1700000000.0")
                self.assertEqual(second["status"], "ok")
                self.assertEqual(int(count_file.read_text()), 1)

                # AFTER configured 5-min TTL expires, refresh even when local activity_sig is unchanged
                # so quota drops caused by OTHER devices on the same account are detected & logged!
                qpath = module._quota_cache_file_path()
                raw_q = json.loads(qpath.read_text(encoding="utf-8"))
                raw_q["fetched_at"] -= 600
                raw_q["last_attempt_at"] -= 600
                for g in raw_q["groups"]:
                    for b in g["buckets"]:
                        if b.get("reset_time"):
                            b["reset_time"] = "2099-01-01T00:00:00Z"
                qpath.write_text(json.dumps(raw_q), encoding="utf-8")
                module._QUOTA_MEM_CACHE = (None, None)

                refreshed_after_ttl = module.fetch_server_quota(force=False, activity_sig="10:1700000000.0")
                self.assertEqual(refreshed_after_ttl["status"], "ok")
                self.assertEqual(int(count_file.read_text()), 2)

                # Immediately after refresh, cooldown TTL still prevents re-polling (calls stays 2)
                cooldown_hit = module.fetch_server_quota(force=False, activity_sig="11:1700000600.0")
                self.assertEqual(cooldown_hit["status"], "ok")
                self.assertEqual(int(count_file.read_text()), 2)

                # First successful fetch also recorded a baseline snapshot into quota-history.jsonl
                hist = module._read_local_quota_history()
                self.assertEqual(len(hist), 1)
                self.assertIn("gemini:5h", hist[0]["buckets"])
                self.assertAlmostEqual(hist[0]["buckets"]["gemini:5h"]["r"], 0.901, places=3)

                # Non-blocking read_cached_quota returns snapshot immediately
                cached = module.read_cached_quota()
                self.assertIsNotNone(cached)
                self.assertEqual(len(cached["groups"]), 2)

                # Transient failure on forced refresh preserves last good groups with stale=True and 5-min backoff
                mode_file.write_text("fail", encoding="utf-8")
                failed = module.fetch_server_quota(force=True, activity_sig="11:1700000600.0")
                self.assertEqual(failed["status"], "ok")
                self.assertEqual(len(failed["groups"]), 2)
                self.assertTrue(failed["stale"])
                self.assertFalse(failed["needs_refresh"])
                self.assertEqual(int(count_file.read_text()), 3)

                # Non-forced call during backoff does NOT re-invoke agy — even when reset_time is in the past!
                qpath = module._quota_cache_file_path()
                raw_past = json.loads(qpath.read_text(encoding="utf-8"))
                for g in raw_past["groups"]:
                    for b in g["buckets"]:
                        if b.get("reset_time"):
                            b["reset_time"] = "2020-01-01T00:00:00Z"
                raw_past["fetched_at"] = 1577800000.0  # older than reset_time, while last_attempt_at is NOW!
                qpath.write_text(json.dumps(raw_past), encoding="utf-8")
                module._QUOTA_MEM_CACHE = (None, None)

                backoff = module.fetch_server_quota(force=False, activity_sig="12:1700000700.0")
                self.assertEqual(int(count_file.read_text()), 3)
                self.assertTrue(backoff["stale"])
                self.assertFalse(backoff["needs_refresh"])

                # Cross-process file lock prevents sibling process from double-invoking agy
                with module._cross_process_lock("quota", non_blocking=True) as got_lock:
                    self.assertTrue(got_lock)
                    raw_expired = json.loads(qpath.read_text(encoding="utf-8"))
                    raw_expired["last_attempt_at"] -= 600
                    qpath.write_text(json.dumps(raw_expired), encoding="utf-8")
                    module._QUOTA_MEM_CACHE = (None, None)
                    # Simulate sibling process attempting non-forced fetch while lock is held
                    proc_res = subprocess.run(
                        [sys.executable, str(SCRIPT), "--quota"],
                        capture_output=True,
                        text=True,
                        env={
                            **os.environ,
                            "ANTIGRAVITY_USAGE_CACHE_DIR": str(cache_dir),
                            "ANTIGRAVITY_USAGE_SETTINGS_PATH": str(settings_file),
                            "ANTIGRAVITY_AGY_BIN": str(fake_agy),
                        },
                        check=True,
                    )
                    locked_payload = json.loads(proc_res.stdout)
                    self.assertFalse(locked_payload["needs_refresh"])
                    self.assertEqual(int(count_file.read_text()), 3)

                # MCP server exposes get_quota (<=60 chars), save_settings supports show_server_quota
                mode_file.write_text("ok", encoding="utf-8")
                mcp_env = {
                    **os.environ,
                    "HOME": str(fake_home),
                    "ANTIGRAVITY_DATA_ROOT": str(fake_data),
                    "ANTIGRAVITY_BRAIN_ROOT": str(fake_data / "brain"),
                    "ANTIGRAVITY_USAGE_CACHE_DIR": str(cache_dir),
                    "ANTIGRAVITY_USAGE_SETTINGS_PATH": str(settings_file),
                    "ANTIGRAVITY_AGY_BIN": str(fake_agy),
                }
                with subprocess.Popen(
                    ["node", str(MCP_SCRIPT)],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    env=mcp_env,
                ) as mcp_proc:
                    try:
                        def mcp_rpc(msg):
                            mcp_proc.stdin.write(json.dumps(msg) + "\n")
                            mcp_proc.stdin.flush()
                            return json.loads(mcp_proc.stdout.readline())

                        tools = mcp_rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
                        tool_names = {t["name"] for t in tools["result"]["tools"]}
                        self.assertIn("get_quota", tool_names)
                        for tname in tool_names:
                            full = f"mcp_antigravity-gemini-usage_gemini-usage_{tname}"
                            self.assertLessEqual(len(full), 60)

                        qres = mcp_rpc({
                            "jsonrpc": "2.0",
                            "id": 2,
                            "method": "tools/call",
                            "params": {"name": "get_quota", "arguments": {"force": True}},
                        })
                        qsc = qres["result"]["structuredContent"]
                        self.assertEqual(qsc["status"], "ok")
                        self.assertFalse(qsc["stale"])
                        self.assertEqual(len(qsc["groups"]), 2)

                        sres = mcp_rpc({
                            "jsonrpc": "2.0",
                            "id": 3,
                            "method": "tools/call",
                            "params": {"name": "save_settings", "arguments": {"show_server_quota": False}},
                        })
                        self.assertFalse(sres["result"]["structuredContent"]["show_server_quota"])
                    finally:
                        mcp_proc.terminate()
                        mcp_proc.wait(timeout=5)
            finally:
                module._QUOTA_MEM_CACHE = (None, None)
                module._QUOTA_HISTORY_MEM_CACHE = (None, [])
                for key, old in (
                    ("HOME", old_home_env),
                    ("ANTIGRAVITY_DATA_ROOT", old_data_env),
                    ("ANTIGRAVITY_BRAIN_ROOT", old_brain_env),
                    ("ANTIGRAVITY_USAGE_CACHE_DIR", old_cache_env),
                    ("ANTIGRAVITY_AGY_BIN", old_agy_env),
                    ("ANTIGRAVITY_USAGE_SETTINGS_PATH", old_set_env),
                ):
                    if old is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = old

    def test_quota_history_ledger_and_multi_device_reconciliation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cache_dir = Path(tmp) / "cache"
            settings_file = Path(tmp) / "settings.json"
            env_backup = {
                k: os.environ.get(k)
                for k in ("ANTIGRAVITY_USAGE_CACHE_DIR", "ANTIGRAVITY_USAGE_SETTINGS_PATH", "ANTIGRAVITY_DEVICE_ID")
            }
            try:
                os.environ["ANTIGRAVITY_USAGE_CACHE_DIR"] = str(cache_dir)
                os.environ["ANTIGRAVITY_USAGE_SETTINGS_PATH"] = str(settings_file)
                os.environ["ANTIGRAVITY_DEVICE_ID"] = "mac-local"
                module._QUOTA_HISTORY_MEM_CACHE = (None, [])

                t0 = 1766300000.0
                make_q = lambda ts, g5h, rt="2026-12-22T18:00:00Z": {
                    "status": "ok",
                    "fetched_at": ts,
                    "fetched_at_iso": datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds"),
                    "groups": [
                        {
                            "name": "Gemini Models",
                            "short_name": "Gemini",
                            "buckets": [
                                {"id": "gemini-5h", "window": "5h", "remaining_fraction": g5h, "reset_time": rt},
                            ],
                        }
                    ],
                }
                # 1. Baseline recorded; unchanged 5m later skipped; unchanged 35m later recorded as heartbeat; drop recorded
                self.assertTrue(module.record_quota_snapshot(make_q(t0, 0.90), "mac-local", "MacBook"))
                self.assertFalse(module.record_quota_snapshot(make_q(t0 + 300, 0.90), "mac-local", "MacBook"))
                self.assertTrue(module.record_quota_snapshot(make_q(t0 + 2100, 0.90), "mac-local", "MacBook"))
                self.assertTrue(module.record_quota_snapshot(make_q(t0 + 2700, 0.85), "mac-local", "MacBook"))
                # Peer snapshot 10m later shows another 3% drop with NO calls (unaccounted!)
                peer_hist = [
                    {
                        "v": 1,
                        "ts": t0 + 3300,
                        "iso": datetime.fromtimestamp(t0 + 3300, timezone.utc).isoformat(timespec="seconds"),
                        "device_id": "win-peer",
                        "device_name": "WindowsPC",
                        "buckets": {"gemini:5h": {"g": "Gemini", "w": "5h", "r": 0.82, "rt": "2026-12-22T18:00:00Z"}},
                    },
                    # Reset back to 100%
                    {
                        "v": 1,
                        "ts": t0 + 7200,
                        "iso": datetime.fromtimestamp(t0 + 7200, timezone.utc).isoformat(timespec="seconds"),
                        "device_id": "win-peer",
                        "device_name": "WindowsPC",
                        "buckets": {"gemini:5h": {"g": "Gemini", "w": "5h", "r": 1.0, "rt": "2026-12-22T23:00:00Z"}},
                    },
                ]
                local_hist = module._read_local_quota_history()
                self.assertEqual(len(local_hist), 3)

                # Multi-device records:
                # - 1 call at t0 + 1800 (BEFORE heartbeat at t0+2100!) on mac-local ($2.00) -> MUST be captured in 90%->85% drop!
                # - 1 call at t0 + 2400 on win-peer ($3.00) -> ALSO in 90%->85% drop! Total = $5.00 / 5% = $1.00/1%!
                make_rec = lambda ts, did, dname, cost, rid: {
                    "time": datetime.fromtimestamp(ts, timezone.utc),
                    "ts": ts,
                    "day": datetime.fromtimestamp(ts, timezone.utc).date().isoformat(),
                    "agent": "Antigravity",
                    "kind": "app",
                    "conversation": f"c-{rid}",
                    "step": 1,
                    "model": "gemini-4-neon",
                    "raw_model": "gemini-4-neon-high",
                    "effort": "high",
                    "input": 100_000,
                    "output": 10_000,
                    "cache_read": 500_000,
                    "cache_write": 0,
                    "cost": cost,
                    "ttft_ms": 1000,
                    "duration_ms": 3000,
                    "speed": 100.0,
                    "response": rid,
                    "device_id": did,
                    "device_name": dname,
                }
                recs = [
                    make_rec(t0 + 1800, "mac-local", "MacBook", 2.0, "r-local-1"),
                    make_rec(t0 + 2400, "win-peer", "WindowsPC", 3.0, "r-peer-1"),
                ]
                recon_default = module.build_reconciliation(recs, local_hist, peer_hist, None, "mac-local", "MacBook")
                self.assertNotIn("intervals", recon_default["series"][0])
                recon = module.build_reconciliation(
                    recs, local_hist, peer_hist, None, "mac-local", "MacBook", include_intervals=True
                )
                self.assertEqual(recon["snapshots_total"], 5)
                self.assertEqual(recon["unaccounted_total"], 1)
                self.assertEqual(len(recon["series"]), 1)
                s = recon["series"][0]
                self.assertEqual(s["key"], "gemini:5h")
                self.assertEqual(s["current_pct"], 100.0)
                self.assertEqual(s["matched_count"], 1)
                self.assertEqual(s["unaccounted_count"], 1)
                self.assertEqual(s["reset_count"], 1)
                self.assertAlmostEqual(s["matched_drop_pct"], 5.0, places=2)
                self.assertAlmostEqual(s["unaccounted_drop_pct"], 3.0, places=2)
                self.assertAlmostEqual(s["reconciled_cost"], 5.0, places=3)
                self.assertAlmostEqual(s["avg_cost_per_pct"], 1.0, places=3)
                self.assertAlmostEqual(s["est_full_window_cost"], 100.0, places=2)

                # Intervals are newest-first: [reset, unaccounted drop, matched drop]
                self.assertEqual([iv["kind"] for iv in s["intervals"]], ["reset", "drop", "drop"])
                self.assertEqual(s["intervals"][1]["status"], "unaccounted")
                matched_iv = s["intervals"][2]
                self.assertEqual(matched_iv["status"], "matched")
                self.assertEqual(matched_iv["requests"], 2)
                self.assertEqual({d["device_id"] for d in matched_iv["devices"]}, {"mac-local", "win-peer"})
            finally:
                module._QUOTA_HISTORY_MEM_CACHE = (None, [])
                for k, v in env_backup.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v

    def test_google_drive_cli_sync_privacy_dedup_backoff_and_mcp(self) -> None:
        import gzip

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache_dir = root / "cache"
            settings_file = root / "settings.json"
            brain_root = root / "brain"
            data_root = root / "data"
            drive_store = root / "fake_drive"
            drive_store.mkdir()
            drive_mode = root / "drive_mode.txt"
            drive_mode.write_text("ok", encoding="utf-8")
            drive_log = root / "drive_calls.log"

            # Create 1 local transcript with sensitive prompt/content text to verify ZERO text leaks into sync upload
            conv_id = "local-conv-1"
            fake_home = root / "home"
            jf = fake_home / ".gemini" / "antigravity" / "brain" / conv_id / ".system_generated" / "logs" / "transcript_full.jsonl"
            jf.parent.mkdir(parents=True)
            utc_now_gd = datetime.now(timezone.utc)
            utc_day_start_gd = utc_now_gd.replace(hour=0, minute=0, second=0, microsecond=0)
            t_local = max(utc_day_start_gd, utc_now_gd - timedelta(minutes=25)).astimezone()
            secret_prompt = "TOP_SECRET_USER_PROMPT_DO_NOT_UPLOAD"
            secret_reply = "TOP_SECRET_MODEL_REPLY_DO_NOT_UPLOAD"
            jf.write_text(
                json.dumps({
                    "step_index": 1,
                    "source": "MODEL",
                    "created_at": t_local.isoformat(),
                    "model": "gemini-4-neon-high",
                    "input_tokens": 2000,
                    "cache_read_tokens": 18000,
                    "output_tokens": 500,
                    "prompt": secret_prompt,
                    "content": secret_reply,
                    "thinking": "TOP_SECRET_THINKING",
                }) + "\n",
                encoding="utf-8",
            )

            # Build a realistic fake `gdrive` CLI storing files in drive_store/meta.json + drive_store/blobs/
            fake_gdrive = root / "fake_gdrive.py"
            fake_gdrive.write_text(
                f"#!{sys.executable}\n"
                "import json, shutil, sys, time\n"
                "from pathlib import Path\n"
                f"store = Path({str(drive_store)!r})\n"
                f"mode_f = Path({str(drive_mode)!r})\n"
                f"log_f = Path({str(drive_log)!r})\n"
                "meta_f = store / 'meta.json'\n"
                "blobs = store / 'blobs'\n"
                "blobs.mkdir(exist_ok=True)\n"
                "args = sys.argv[1:]\n"
                "with log_f.open('a', encoding='utf-8') as lf:\n"
                "    lf.write(' '.join(args) + '\\n')\n"
                "mode = mode_f.read_text(encoding='utf-8').strip()\n"
                "if mode == 'rate_limit':\n"
                "    sys.stderr.write('Error: googleapi: Error 403: Quota exceeded, RATE_LIMIT_EXCEEDED\\n')\n"
                "    sys.exit(1)\n"
                "if mode == 'auth_error':\n"
                "    sys.stderr.write('Error: Not logged in. Run gdrive auth login.\\n')\n"
                "    sys.exit(1)\n"
                "meta = json.loads(meta_f.read_text(encoding='utf-8')) if meta_f.exists() else {'seq': 0, 'items': {}}\n"
                "def save(): meta_f.write_text(json.dumps(meta), encoding='utf-8')\n"
                "def next_id(): meta['seq'] += 1; return f'fid_{meta[\"seq\"]}'\n"
                "def now_iso(): return f'2026-12-22T12:00:{meta[\"seq\"]:02d}Z'\n"
                "if args[:2] == ['readonly', 'search']:\n"
                "    name = args[args.index('--name-exact') + 1]\n"
                "    res = [v for v in meta['items'].values() if v['name'] == name and v['mimeType'] == 'application/vnd.google-apps.folder']\n"
                "    print(json.dumps(res)); sys.exit(0)\n"
                "if args[:2] == ['mutate', 'mkdir']:\n"
                "    name = args[2]\n"
                "    fid = next_id()\n"
                "    item = {'id': fid, 'name': name, 'mimeType': 'application/vnd.google-apps.folder', 'parent': '', 'modifiedTime': now_iso()}\n"
                "    meta['items'][fid] = item; save()\n"
                "    print(json.dumps(item)); sys.exit(0)\n"
                "if args[:2] == ['readonly', 'ls']:\n"
                "    parent = args[2]\n"
                "    res = [v for v in meta['items'].values() if v.get('parent') == parent]\n"
                "    print(json.dumps(res)); sys.exit(0)\n"
                "if args[:2] == ['mutate', 'upload']:\n"
                "    src = Path(args[2]); parent = args[args.index('--parent') + 1]\n"
                "    fid = next_id()\n"
                "    shutil.copyfile(src, blobs / fid)\n"
                "    item = {'id': fid, 'name': src.name, 'mimeType': 'application/octet-stream', 'parent': parent, 'modifiedTime': now_iso()}\n"
                "    meta['items'][fid] = item; save()\n"
                "    print(json.dumps(item)); sys.exit(0)\n"
                "if args[:2] == ['mutate', 'update']:\n"
                "    fid = args[2]; src = Path(args[3])\n"
                "    shutil.copyfile(src, blobs / fid)\n"
                "    meta['items'][fid]['modifiedTime'] = f'2026-12-22T12:05:{int(time.time()) % 60:02d}Z'\n"
                "    save(); print(json.dumps(meta['items'][fid])); sys.exit(0)\n"
                "if args[:2] == ['readonly', 'download']:\n"
                "    fid = args[2]; out = Path(args[args.index('--out') + 1])\n"
                "    shutil.copyfile(blobs / fid, out)\n"
                "    sys.exit(0)\n"
                "sys.stderr.write(f'unknown args: {args}\\n'); sys.exit(2)\n",
                encoding="utf-8",
            )
            fake_gdrive.chmod(0o755)

            env_keys = (
                "HOME",
                "ANTIGRAVITY_USAGE_CACHE_DIR",
                "ANTIGRAVITY_USAGE_SETTINGS_PATH",
                "ANTIGRAVITY_GDRIVE_BIN",
                "ANTIGRAVITY_GDRIVE_NO_RETRY",
                "ANTIGRAVITY_DEVICE_ID",
                "ANTIGRAVITY_DEVICE_NAME",
            )
            old_env = {k: os.environ.get(k) for k in env_keys}
            try:
                os.environ["HOME"] = str(fake_home)
                os.environ["ANTIGRAVITY_USAGE_CACHE_DIR"] = str(cache_dir)
                os.environ["ANTIGRAVITY_USAGE_SETTINGS_PATH"] = str(settings_file)
                os.environ["ANTIGRAVITY_GDRIVE_BIN"] = str(fake_gdrive)
                os.environ["ANTIGRAVITY_GDRIVE_NO_RETRY"] = "1"
                os.environ["ANTIGRAVITY_DEVICE_ID"] = "mac-main"
                os.environ["ANTIGRAVITY_DEVICE_NAME"] = "MacBook-Main"
                module._DRIVE_SYNC_STATE_CACHE = (None, None)
                module._QUOTA_HISTORY_MEM_CACHE = (None, [])

                store = module.UsageStore(async_save=False)
                # 1. First sync creates folder & uploads local usage shard + manifest
                st1 = module.sync_google_drive(force=True, store=store)
                self.assertEqual(st1["status"], "ok")
                self.assertEqual(st1["stats"]["uploaded"], 2)
                self.assertEqual(st1["stats"]["peers"], 0)
                folder_id = st1["folder_id"]
                self.assertTrue(folder_id)

                # Verify strict privacy & v2 columnar compression:
                # NO prompt/reply/thinking/raw-conv-uuid strings in ANY uploaded blob!
                meta = json.loads((drive_store / "meta.json").read_text(encoding="utf-8"))
                self.assertGreater(st1["stats"]["bytes_total_local"], 0)
                self.assertEqual(st1["stats"]["bytes_uploaded"], st1["stats"]["bytes_total_local"])
                for fid, item in meta["items"].items():
                    if item["mimeType"] == "application/vnd.google-apps.folder":
                        continue
                    raw_blob = (drive_store / "blobs" / fid).read_bytes()
                    decoded_text = gzip.decompress(raw_blob).decode("utf-8") if item["name"].endswith(".gz") else raw_blob.decode("utf-8")
                    self.assertNotIn(secret_prompt, decoded_text)
                    self.assertNotIn(secret_reply, decoded_text)
                    self.assertNotIn("TOP_SECRET_THINKING", decoded_text)
                    self.assertNotIn(conv_id, decoded_text)
                    if item["name"].startswith("usage_"):
                        parsed_v2 = json.loads(decoded_text)
                        self.assertEqual(parsed_v2["v"], 2)
                        self.assertEqual(parsed_v2["u"], "ms")
                        self.assertEqual(set(parsed_v2.keys()), {"v", "u", "dev", "devn", "d", "g", "c"})
                        roundtripped = module._decode_usage_shard_v2(parsed_v2, "mac-main", "MacBook-Main")
                        self.assertEqual(len(roundtripped), 1)
                        self.assertAlmostEqual(roundtripped[0]["ts"], t_local.timestamp(), places=3)
                        self.assertEqual(roundtripped[0]["input"], 2000)
                        self.assertEqual(roundtripped[0]["output"], 500)
                        self.assertEqual(roundtripped[0]["cache_read"], 18000)
                        self.assertEqual(roundtripped[0]["model"], "gemini-4-neon")
                        self.assertEqual(roundtripped[0]["effort"], "high")
                        self.assertNotEqual(roundtripped[0]["conversation"], conv_id)

                # 2. Second forced sync with no local changes uploads 0 files!
                st2 = module.sync_google_drive(force=True, store=store)
                self.assertEqual(st2["status"], "ok")
                self.assertEqual(st2["stats"]["uploaded"], 0)
                self.assertEqual(st2["stats"]["skipped_upload"], 2)

                # 3. Seed a peer device's v2 shards on Drive (1 unique call + 1 cross-device duplicate of local call + 1 quota drop)
                t_peer = datetime.now().astimezone() - timedelta(minutes=10)
                peer_month = t_peer.astimezone(timezone.utc).strftime("%Y-%m")
                peer_recs_src = [
                    {
                        "ts": t_local.timestamp(),
                        "agent": "Antigravity",
                        "kind": "app",
                        "conversation": "copied-local-conv",
                        "step": 1,
                        "model": "gemini-4-neon",
                        "raw_model": "gemini-4-neon-high",
                        "input": 2000,
                        "output": 500,
                        "thinking_tokens": 0,
                        "answer_tokens": 0,
                        "cache_read": 18000,
                        "cache_write": 0,
                        "ttft_ms": 0,
                        "duration_ms": 0,
                        "speed_kind": "",
                    },
                    {
                        "ts": t_peer.timestamp(),
                        "agent": "Antigravity",
                        "kind": "app",
                        "conversation": "peer-conv-1",
                        "step": 1,
                        "model": "gemini-4-hydrogen",
                        "raw_model": "gemini-4-hydrogen-medium",
                        "input": 4000,
                        "output": 800,
                        "thinking_tokens": 200,
                        "answer_tokens": 600,
                        "cache_read": 36000,
                        "cache_write": 0,
                        "ttft_ms": 1200,
                        "duration_ms": 3200,
                        "speed_kind": "decode",
                    },
                ]
                peer_usage_gz = module._gzip_deterministic(module._encode_usage_shard_v2(peer_recs_src, "linux-work", "Linux-Workstation"))
                peer_q_lines = [
                    json.dumps({
                        "v": 1,
                        "ts": round((t_peer - timedelta(minutes=5)).timestamp(), 3),
                        "iso": (t_peer - timedelta(minutes=5)).isoformat(timespec="seconds"),
                        "device_id": "linux-work",
                        "device_name": "Linux-Workstation",
                        "buckets": {"gemini:5h": {"g": "Gemini", "w": "5h", "r": 0.92, "rt": ""}},
                    }),
                    json.dumps({
                        "v": 1,
                        "ts": round((t_peer + timedelta(minutes=2)).timestamp(), 3),
                        "iso": (t_peer + timedelta(minutes=2)).isoformat(timespec="seconds"),
                        "device_id": "linux-work",
                        "device_name": "Linux-Workstation",
                        "buckets": {"gemini:5h": {"g": "Gemini", "w": "5h", "r": 0.90, "rt": ""}},
                    }),
                ]
                peer_quota_gz = module._gzip_deterministic(("\n".join(peer_q_lines) + "\n").encode("utf-8"))
                peer_manifest = json.dumps({
                    "v": 1,
                    "device_id": "linux-work",
                    "device_name": "Linux-Workstation",
                    "platform": "Linux-x86_64",
                    "records_count": 1,
                    "quota_snapshots": 2,
                    "months": [peer_month],
                    "updated_at": t_peer.isoformat(timespec="seconds"),
                    "updated_ts": round(t_peer.timestamp(), 3),
                }).encode("utf-8")

                meta = json.loads((drive_store / "meta.json").read_text(encoding="utf-8"))
                for fname, payload in (
                    (f"usage_linux-work_{peer_month}.jsonl.gz", peer_usage_gz),
                    ("quota_linux-work.jsonl.gz", peer_quota_gz),
                    ("device_linux-work.json", peer_manifest),
                ):
                    meta["seq"] += 1
                    fid = f"fid_{meta['seq']}"
                    (drive_store / "blobs" / fid).write_bytes(payload)
                    meta["items"][fid] = {
                        "id": fid,
                        "name": fname,
                        "mimeType": "application/octet-stream",
                        "parent": folder_id,
                        "modifiedTime": "2026-12-22T12:10:00Z",
                    }
                (drive_store / "meta.json").write_text(json.dumps(meta), encoding="utf-8")

                st3 = module.sync_google_drive(force=True, store=store)
                self.assertEqual(st3["status"], "ok")
                self.assertEqual(st3["stats"]["downloaded"], 3)
                self.assertEqual(st3["stats"]["peers"], 1)

                # Fourth sync skips all 3 unchanged peer files!
                st4 = module.sync_google_drive(force=True, store=store)
                self.assertEqual(st4["stats"]["downloaded"], 0)
                self.assertEqual(st4["stats"]["skipped_download"], 3)

                # Query merged multi-device report & device filters
                rep_all = store.query_report("7d", "all", device="all")
                self.assertEqual(rep_all["totals"]["requests"], 2)
                self.assertEqual(len(rep_all["devices"]), 2)
                self.assertEqual(rep_all["devices"][0]["device_id"], "mac-main")
                self.assertTrue(rep_all["devices"][0]["is_local"])
                self.assertEqual(rep_all["devices"][1]["device_id"], "linux-work")
                # Reconciliation aligns the 92% -> 90% drop with peer's call!
                self.assertEqual(rep_all["reconciliation"]["peer_snapshots"], 2)
                self.assertEqual(rep_all["reconciliation"]["series"][0]["matched_count"], 1)
                self.assertEqual(rep_all["reconciliation"]["series"][0]["reconciled_requests"], 1)

                rep_local = store.query_report("7d", "all", device="local")
                self.assertEqual(rep_local["totals"]["requests"], 1)
                self.assertEqual(rep_local["requests"][0]["device_id"], "mac-main")

                rep_peer = store.query_report("7d", "all", device="linux-work")
                self.assertEqual(rep_peer["totals"]["requests"], 1)
                self.assertEqual(rep_peer["requests"][0]["device_id"], "linux-work")

                # 4. Adding a new local call updates ONLY the monthly shard, NOT device_<id>.json manifest!
                with jf.open("a", encoding="utf-8") as fh:
                    fh.write(
                        json.dumps({
                            "step_index": 2,
                            "source": "MODEL",
                            "created_at": (t_local + timedelta(minutes=2)).isoformat(),
                            "model": "gemini-4-neon-high",
                            "input_tokens": 1000,
                            "cache_read_tokens": 9000,
                            "output_tokens": 200,
                        }) + "\n"
                    )
                st_inc = module.sync_google_drive(force=True, store=store)
                self.assertEqual(st_inc["status"], "ok")
                self.assertEqual(st_inc["stats"]["uploaded"], 1)  # Only monthly shard; device manifest skipped!
                self.assertEqual(st_inc["stats"]["skipped_upload"], 1)

                # 5. Rate-limit on auto sync (force=False) fails fast with 0 internal retries & preserves cached peers
                drive_mode.write_text("rate_limit", encoding="utf-8")
                os.environ.pop("ANTIGRAVITY_GDRIVE_NO_RETRY", None)
                before_lines = len(drive_log.read_text(encoding="utf-8").splitlines())
                # Reset last_attempt_at so non-forced auto sync actually runs
                sstate_path = module._drive_sync_state_path()
                raw_ss = json.loads(sstate_path.read_text(encoding="utf-8"))
                raw_ss["last_attempt_at"] -= 1200
                sstate_path.write_text(json.dumps(raw_ss), encoding="utf-8")
                module._DRIVE_SYNC_STATE_CACHE = (None, None)

                st_rl = module.sync_google_drive(force=False, store=store)
                after_lines = len(drive_log.read_text(encoding="utf-8").splitlines())
                self.assertEqual(after_lines - before_lines, 1)  # Strictly 1 gdrive call, 0 retries on auto sync!
                self.assertEqual(st_rl["status"], "rate_limited")
                self.assertGreater(st_rl["backoff_remaining_sec"], 0)
                self.assertGreater(st_rl["backoff_until"], time.time())
                self.assertEqual(store.query_report("7d", "all", device="all")["totals"]["requests"], 3)

                os.environ["ANTIGRAVITY_GDRIVE_NO_RETRY"] = "1"
                drive_mode.write_text("auth_error", encoding="utf-8")
                st_auth = module.sync_google_drive(force=True, store=store)
                self.assertEqual(st_auth["status"], "auth_required")
                self.assertEqual(store.query_report("7d", "all", device="all")["totals"]["requests"], 3)

                # 6. MCP server exposes sync_drive (<=60 chars) & persists new settings
                drive_mode.write_text("ok", encoding="utf-8")
                mcp_env = dict(os.environ)
                with subprocess.Popen(
                    ["node", str(MCP_SCRIPT)],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    env=mcp_env,
                ) as mcp_proc:
                    try:
                        def mcp_rpc(msg):
                            mcp_proc.stdin.write(json.dumps(msg) + "\n")
                            mcp_proc.stdin.flush()
                            return json.loads(mcp_proc.stdout.readline())

                        tools = mcp_rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
                        tool_names = {t["name"] for t in tools["result"]["tools"]}
                        self.assertIn("sync_drive", tool_names)
                        for tname in tool_names:
                            full = f"mcp_antigravity-gemini-usage_gemini-usage_{tname}"
                            self.assertLessEqual(len(full), 60)

                        s_save = mcp_rpc({
                            "jsonrpc": "2.0",
                            "id": 2,
                            "method": "tools/call",
                            "params": {
                                "name": "save_settings",
                                "arguments": {
                                    "device_name": "Studio-Mac",
                                    "quota_refresh_sec": 600,
                                    "drive_sync_folder": "AntigravityGeminiUsage",
                                    "drive_sync_interval_sec": 300,
                                },
                            },
                        })
                        sc = s_save["result"]["structuredContent"]
                        self.assertEqual(sc["device_name"], "Studio-Mac")
                        self.assertEqual(sc["quota_refresh_sec"], 600)
                        self.assertEqual(sc["drive_sync_interval_sec"], 300)

                        s_sync = mcp_rpc({
                            "jsonrpc": "2.0",
                            "id": 3,
                            "method": "tools/call",
                            "params": {"name": "sync_drive", "arguments": {"force": True}},
                        })
                        self.assertEqual(s_sync["result"]["structuredContent"]["status"], "ok")

                        s_data = mcp_rpc({
                            "jsonrpc": "2.0",
                            "id": 4,
                            "method": "tools/call",
                            "params": {"name": "get_usage_data", "arguments": {"period": "7d", "device": "linux-work"}},
                        })
                        dsc = s_data["result"]["structuredContent"]
                        self.assertEqual(dsc["device"], "linux-work")
                        self.assertEqual(dsc["totals"]["requests"], 1)
                        self.assertIn("reconciliation", dsc)
                        self.assertIn("drive_sync", dsc)
                    finally:
                        mcp_proc.terminate()
                        mcp_proc.wait(timeout=5)
            finally:
                module._DRIVE_SYNC_STATE_CACHE = (None, None)
                module._QUOTA_HISTORY_MEM_CACHE = (None, [])
                for k, old in old_env.items():
                    if old is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = old

    def test_round4_audit_reconciliation_resets_device_id_folder_switch_cli_and_cleanup(self) -> None:
        import signal as _signal

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache_dir = root / "cache"
            settings_file = root / "cfg" / "settings.json"
            fake_home = root / "home"
            drive_store = root / "fake_drive"
            drive_store.mkdir()
            drive_mode = root / "drive_mode.txt"
            drive_mode.write_text("ok", encoding="utf-8")
            drive_log = root / "drive_calls.log"

            env_keys = (
                "HOME",
                "ANTIGRAVITY_USAGE_CACHE_DIR",
                "ANTIGRAVITY_USAGE_SETTINGS_PATH",
                "ANTIGRAVITY_GDRIVE_BIN",
                "ANTIGRAVITY_GDRIVE_NO_RETRY",
                "ANTIGRAVITY_AGY_BIN",
                "ANTIGRAVITY_DEVICE_ID",
                "ANTIGRAVITY_DEVICE_NAME",
            )
            old_env = {k: os.environ.get(k) for k in env_keys}
            try:
                os.environ["HOME"] = str(fake_home)
                os.environ["ANTIGRAVITY_USAGE_CACHE_DIR"] = str(cache_dir)
                os.environ["ANTIGRAVITY_USAGE_SETTINGS_PATH"] = str(settings_file)
                os.environ.pop("ANTIGRAVITY_DEVICE_ID", None)
                os.environ["ANTIGRAVITY_DEVICE_NAME"] = "Host-Alpha"
                module._DEVICE_ID_MEM_CACHE = None
                module._DRIVE_SYNC_STATE_CACHE = (None, None)
                module._QUOTA_HISTORY_MEM_CACHE = (None, [])

                # 1. P1-2: Persistent device_id survives hostname drift AND settings reset
                dev_id_1, _ = module.get_device_identity()
                self.assertTrue((settings_file.parent / "device-id").is_file())
                os.environ["ANTIGRAVITY_DEVICE_NAME"] = "Host-Beta-VPN-2"
                module._DEVICE_ID_MEM_CACHE = None
                dev_id_2, _ = module.get_device_identity()
                self.assertEqual(dev_id_1, dev_id_2)
                module.save_ui_settings({"device_name": "Custom-Mac"})
                module.save_ui_settings({}, reset=True)
                dev_id_3, _ = module.get_device_identity()
                self.assertEqual(dev_id_1, dev_id_3)

                # 2. P1-1 & P2-4 & P3-6: Reconciliation reset across larger post-reset drop,
                #    tiny 99.7% -> 100% reset, completion-time alignment, priced-only $/1%, and unified device_name
                t0 = 1766300000.0
                rt1_ts = t0 + 3600.0
                rt1_iso = datetime.fromtimestamp(rt1_ts, timezone.utc).isoformat(timespec="seconds")
                rt2_iso = datetime.fromtimestamp(t0 + 25200.0, timezone.utc).isoformat(timespec="seconds")
                rt3_iso = datetime.fromtimestamp(t0 + 46800.0, timezone.utc).isoformat(timespec="seconds")
                mk_snap = lambda ts, r, rt, dname="Old-Name": {
                    "v": 1,
                    "ts": ts,
                    "iso": datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds"),
                    "device_id": "mac-local",
                    "device_name": dname,
                    "buckets": {"gemini:5h": {"g": "Gemini", "w": "5h", "r": r, "rt": rt}},
                }
                snaps = [
                    mk_snap(t0, 0.85, rt1_iso, "Old-Mac"),
                    # After reset at t0+3600, user burned 20% down to 80% (< 85%!) with new rt2!
                    mk_snap(t0 + 5400.0, 0.80, rt2_iso, "Old-Mac"),
                    # Next drop 80% -> 75% (-5%) caused by a 45s call that STARTED before t0+5400 and FINISHED after!
                    mk_snap(t0 + 6000.0, 0.75, rt2_iso, "Old-Mac"),
                    # Tiny drop 75% -> 74% with an UNPRICED model (should not dilute priced avg_cost_per_pct!)
                    mk_snap(t0 + 6600.0, 0.74, rt2_iso, "Old-Mac"),
                    # Reset to 100% then tiny usage 99.7%, then reset across rt3 back to 100% (diff=+0.3% < 0.5%, rt="")
                    mk_snap(t0 + 25800.0, 0.997, rt3_iso, "Old-Mac"),
                    mk_snap(t0 + 47400.0, 1.0, "", "Old-Mac"),
                    mk_snap(t0 + 48000.0, 0.99, "", "Old-Mac"),
                ]
                mk_rec = lambda ts, dur_ms, model, cost, rid: {
                    "time": datetime.fromtimestamp(ts, timezone.utc),
                    "ts": ts,
                    "day": datetime.fromtimestamp(ts, timezone.utc).date().isoformat(),
                    "agent": "Antigravity",
                    "kind": "app",
                    "conversation": f"c-{rid}",
                    "step": 1,
                    "model": model,
                    "raw_model": model,
                    "effort": "",
                    "input": 100_000,
                    "output": 5_000,
                    "cache_read": 0,
                    "cache_write": 0,
                    "cost": cost,
                    "ttft_ms": 1000,
                    "duration_ms": dur_ms,
                    "speed": 100.0,
                    "response": rid,
                    "device_id": "mac-local",
                    "device_name": "New-Mac",
                }
                recs = [
                    # Pre-reset call (should NOT leak into post-reset 100% -> 80% drop!)
                    mk_rec(t0 + 1800.0, 3000, "gemini-4-neon", 10.0, "pre-reset"),
                    # Post-reset call in (t0+3600, t0+5400] -> $40 / 20% = $2.00/1%
                    mk_rec(t0 + 4200.0, 3000, "gemini-4-neon", 40.0, "post-reset"),
                    # Long 45s call starting at t0+5385 (15s BEFORE t0+5400 snapshot!) and finishing at t0+5430 (AFTER!)
                    # -> Completion time aligns it cleanly to the 80% -> 75% (-5%) interval ($10 / 5% = $2.00/1%)!
                    mk_rec(t0 + 5385.0, 45_000, "gemini-4-neon", 10.0, "straddle-call"),
                    # Unpriced model call in 75% -> 74% (-1%) interval (cost=None -> must NOT dilute $/1%!)
                    mk_rec(t0 + 6300.0, 2000, "gemini-4-unpriced-mock", None, "unpriced-call"),
                    # Small post-reset call in (t0+25200, t0+25800] causing 100% -> 99.7% (-0.3%) -> $0.60 / 0.3% = $2.00/1%
                    mk_rec(t0 + 25500.0, 2000, "gemini-4-neon", 0.6, "tiny-drop-call"),
                    # Post tiny-reset drop 100% -> 99% (-1%) with $2.00 -> confirms plateau_anchor reset to 100.0%!
                    mk_rec(t0 + 47700.0, 2000, "gemini-4-neon", 2.0, "after-tiny-reset"),
                ]
                recon = module.build_reconciliation(
                    recs,
                    snaps,
                    [],
                    None,
                    "mac-local",
                    "New-Mac",
                    device_names={"mac-local": "New-Mac"},
                    include_intervals=True,
                )
                s = recon["series"][0]
                self.assertEqual(s["reset_count"], 3)  # rt1 reset, 74->99.7 reset, tiny 99.7->100 reset
                self.assertEqual(s["unaccounted_count"], 0)
                # Verify unified device_name on points (P3-6)
                self.assertTrue(all(p[2] == "New-Mac" for p in s["points"]))
                # Verify priced-only $/1%: ($40 + $10 + $2) / (20% + 5% + 1%) = $52 / 26% = $2.00/1% (NOT $52/27%!)
                self.assertAlmostEqual(s["avg_cost_per_pct"], 2.0, places=3)
                # Verify newest interval (after tiny 99.7->100 reset) is exact 100.0% -> 99.0% (-1.0%)
                newest_iv = s["intervals"][0]
                self.assertEqual(newest_iv["kind"], "drop")
                self.assertAlmostEqual(newest_iv["from_pct"], 100.0, places=1)
                self.assertAlmostEqual(newest_iv["drop_pct"], 1.0, places=2)
                # Verify straddling 45s call matched the 80% -> 75% drop!
                drop_80_75 = next(iv for iv in s["intervals"] if iv["kind"] == "drop" and iv["from_pct"] == 80.0)
                self.assertEqual(drop_80_75["status"], "matched")
                self.assertEqual(drop_80_75["requests"], 1)
                self.assertAlmostEqual(drop_80_75["cost"], 10.0, places=2)

                # 3. P2-6: Stale orphan .cache-*.tmp cleanup (old removed, fresh kept)
                cache_dir.mkdir(parents=True, exist_ok=True)
                old_tmp = cache_dir / ".cache-orphan1.tmp"
                fresh_tmp = cache_dir / ".cache-active1.tmp"
                old_tmp.write_text("stale", encoding="utf-8")
                fresh_tmp.write_text("fresh", encoding="utf-8")
                stale_ts = time.time() - 1200
                os.utime(old_tmp, (stale_ts, stale_ts))
                store_clean = module.UsageStore(async_save=False)
                store_clean._load_disk_cache()
                self.assertFalse(old_tmp.exists())
                self.assertTrue(fresh_tmp.exists())

                # 4. P1-3 & P2-3 & P2-5: Folder switch failure does NOT reuse old folder_id,
                #    gdrive ls uses --max 0, and non-JSON CLI honors --device & peer records
                conv_dir = fake_home / ".gemini" / "antigravity" / "brain" / "c1" / ".system_generated" / "logs"
                conv_dir.mkdir(parents=True)
                t_now = datetime.now().astimezone() - timedelta(minutes=5)
                (conv_dir / "transcript_full.jsonl").write_text(
                    json.dumps({
                        "step_index": 1,
                        "source": "MODEL",
                        "created_at": t_now.isoformat(),
                        "model": "gemini-4-neon-high",
                        "input_tokens": 1000,
                        "cache_read_tokens": 4000,
                        "output_tokens": 200,
                    }) + "\n",
                    encoding="utf-8",
                )
                fake_gdrive = root / "fake_gdrive.py"
                fake_gdrive.write_text(
                    f"#!{sys.executable}\n"
                    "import json, shutil, sys\n"
                    "from pathlib import Path\n"
                    f"store = Path({str(drive_store)!r})\n"
                    f"mode_f = Path({str(drive_mode)!r})\n"
                    f"log_f = Path({str(drive_log)!r})\n"
                    "meta_f = store / 'meta.json'\n"
                    "blobs = store / 'blobs'; blobs.mkdir(exist_ok=True)\n"
                    "args = sys.argv[1:]\n"
                    "with log_f.open('a', encoding='utf-8') as lf: lf.write(' '.join(args) + '\\n')\n"
                    "if mode_f.read_text(encoding='utf-8').strip() == 'rate_limit':\n"
                    "    sys.stderr.write('Error 403: RATE_LIMIT_EXCEEDED\\n'); sys.exit(1)\n"
                    "meta = json.loads(meta_f.read_text(encoding='utf-8')) if meta_f.exists() else {'seq': 0, 'items': {}}\n"
                    "def save(): meta_f.write_text(json.dumps(meta), encoding='utf-8')\n"
                    "def nid(): meta['seq'] += 1; return f'fid_{meta[\"seq\"]}'\n"
                    "if args[:2] == ['readonly', 'search']:\n"
                    "    name = args[args.index('--name-exact') + 1]\n"
                    "    print(json.dumps([v for v in meta['items'].values() if v['name'] == name and v['mimeType'] == 'application/vnd.google-apps.folder'])); sys.exit(0)\n"
                    "if args[:2] == ['mutate', 'mkdir']:\n"
                    "    fid = nid(); it = {'id': fid, 'name': args[2], 'mimeType': 'application/vnd.google-apps.folder', 'parent': '', 'modifiedTime': '2026-12-22T12:00:00Z'}\n"
                    "    meta['items'][fid] = it; save(); print(json.dumps(it)); sys.exit(0)\n"
                    "if args[:2] == ['readonly', 'ls']:\n"
                    "    parent = args[2]; print(json.dumps([v for v in meta['items'].values() if v.get('parent') == parent])); sys.exit(0)\n"
                    "if args[:2] == ['mutate', 'upload']:\n"
                    "    src = Path(args[2]); parent = args[args.index('--parent') + 1]; fid = nid()\n"
                    "    shutil.copyfile(src, blobs / fid)\n"
                    "    it = {'id': fid, 'name': src.name, 'mimeType': 'application/octet-stream', 'parent': parent, 'modifiedTime': '2026-12-22T12:00:01Z'}\n"
                    "    meta['items'][fid] = it; save(); print(json.dumps(it)); sys.exit(0)\n"
                    "if args[:2] == ['mutate', 'update']:\n"
                    "    fid = args[2]; shutil.copyfile(Path(args[3]), blobs / fid); print(json.dumps(meta['items'][fid])); sys.exit(0)\n"
                    "if args[:2] == ['readonly', 'download']:\n"
                    "    shutil.copyfile(blobs / args[2], Path(args[args.index('--out') + 1])); sys.exit(0)\n"
                    "sys.exit(2)\n",
                    encoding="utf-8",
                )
                fake_gdrive.chmod(0o755)
                os.environ["ANTIGRAVITY_GDRIVE_BIN"] = str(fake_gdrive)
                os.environ["ANTIGRAVITY_GDRIVE_NO_RETRY"] = "1"
                os.environ["ANTIGRAVITY_DEVICE_ID"] = "mac-a"
                os.environ["ANTIGRAVITY_DEVICE_NAME"] = "Mac-A"
                module.save_ui_settings({"drive_sync_folder": "FolderA"})
                s_a = module.sync_google_drive(force=True, store=module.UsageStore(async_save=False))
                self.assertEqual(s_a["status"], "ok")
                fid_a = s_a["folder_id"]
                self.assertTrue(fid_a)

                # Verify --max 0 was passed on second ls
                module.sync_google_drive(force=True, store=module.UsageStore(async_save=False))
                self.assertIn(f"readonly ls {fid_a} --max 0 --json", drive_log.read_text(encoding="utf-8"))

                # Switch folder to FolderB while Drive fails -> must NOT carry over fid_a!
                module.save_ui_settings({"drive_sync_folder": "FolderB"})
                drive_mode.write_text("rate_limit", encoding="utf-8")
                s_fail = module.sync_google_drive(force=True, store=module.UsageStore(async_save=False))
                self.assertEqual(s_fail["status"], "rate_limited")
                self.assertEqual(s_fail["folder_name"], "FolderB")
                self.assertEqual(s_fail["folder_id"], "")

                # When Drive recovers, FolderB gets its OWN new folder_id & uploads cleanly!
                drive_mode.write_text("ok", encoding="utf-8")
                s_b = module.sync_google_drive(force=True, store=module.UsageStore(async_save=False))
                self.assertEqual(s_b["status"], "ok")
                self.assertEqual(s_b["folder_name"], "FolderB")
                self.assertNotEqual(s_b["folder_id"], fid_a)
                self.assertEqual(s_b["stats"]["uploaded"], 2)

                # Seed a peer file directly in sync-peers and verify non-JSON CLI honors --device!
                peers_dir = cache_dir / "sync-peers"
                peers_dir.mkdir(parents=True, exist_ok=True)
                p_month = t_now.astimezone(timezone.utc).strftime("%Y-%m")
                peer_shard = module._gzip_deterministic(
                    module._encode_usage_shard_v2(
                        [{
                            "ts": (t_now + timedelta(seconds=30)).timestamp(),
                            "agent": "Antigravity",
                            "kind": "app",
                            "conversation": "peer-only-conv",
                            "step": 1,
                            "model": "gemini-4-hydrogen",
                            "raw_model": "gemini-4-hydrogen-medium",
                            "input": 3000,
                            "output": 400,
                            "thinking_tokens": 0,
                            "answer_tokens": 0,
                            "cache_read": 9000,
                            "cache_write": 0,
                            "ttft_ms": 0,
                            "duration_ms": 0,
                            "speed_kind": "",
                        }],
                        "peer-box",
                        "Peer-Box",
                    )
                )
                (peers_dir / f"usage_peer-box_{p_month}.jsonl.gz").write_bytes(peer_shard)
                (peers_dir / "device_peer-box.json").write_text(
                    json.dumps({"v": 2, "device_id": "peer-box", "device_name": "Peer-Box", "platform": "Linux", "months": [p_month]}),
                    encoding="utf-8",
                )
                cli_peer = subprocess.run(
                    [sys.executable, str(SCRIPT), "--period", "7d", "--device", "peer-box"],
                    capture_output=True,
                    text=True,
                    env=dict(os.environ),
                    check=True,
                )
                self.assertIn("Peer-Box", cli_peer.stdout)
                self.assertIn("gemini-4-hydrogen", cli_peer.stdout)
                self.assertNotIn("gemini-4-neon", cli_peer.stdout)

                cli_all = subprocess.run(
                    [sys.executable, str(SCRIPT), "--period", "7d"],
                    capture_output=True,
                    text=True,
                    env=dict(os.environ),
                    check=True,
                )
                self.assertIn("多设备用量", cli_all.stdout)
                self.assertIn("gemini-4-neon", cli_all.stdout)
                self.assertIn("gemini-4-hydrogen", cli_all.stdout)

                # 5. P1-4: SIGTERM to --quota wrapper terminates child agy process (zero orphan!)
                child_pid_file = root / "agy_child.pid"
                slow_agy = root / "slow_agy.py"
                slow_agy.write_text(
                    f"#!{sys.executable}\n"
                    "import os, time\n"
                    "from pathlib import Path\n"
                    f"Path({str(child_pid_file)!r}).write_text(str(os.getpid()), encoding='utf-8')\n"
                    "time.sleep(30)\n",
                    encoding="utf-8",
                )
                slow_agy.chmod(0o755)
                q_env = {**os.environ, "ANTIGRAVITY_AGY_BIN": str(slow_agy)}
                with subprocess.Popen(
                    [sys.executable, str(SCRIPT), "--quota", "--force"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    env=q_env,
                ) as wrapper:
                    try:
                        deadline = time.time() + 5.0
                        while not child_pid_file.is_file() and time.time() < deadline:
                            time.sleep(0.05)
                        self.assertTrue(child_pid_file.is_file())
                        child_pid = int(child_pid_file.read_text(encoding="utf-8").strip())
                        wrapper.send_signal(_signal.SIGTERM)
                        wrapper.wait(timeout=5)
                        # Wait briefly for OS to reap the terminated child
                        alive = True
                        for _ in range(30):
                            try:
                                os.kill(child_pid, 0)
                                time.sleep(0.05)
                            except ProcessLookupError:
                                alive = False
                                break
                        self.assertFalse(alive, f"Orphan agy child process {child_pid} survived SIGTERM!")
                    finally:
                        if wrapper.poll() is None:
                            wrapper.kill()
                            wrapper.wait(timeout=5)

                # 6. P2-2: Magpie /api/quota & /api/sync CSRF and HTTP method hardening
                magpie_check = subprocess.run(
                    [
                        "node",
                        "-e",
                        (
                            "import { startServer } from './magpie/service.mjs';"
                            "const srv = await startServer({ port: 0 });"
                            "try {"
                            "  const tok = { 'X-Page-Token': srv.pageToken };"
                            "  const rGet = await fetch(`${srv.url}api/quota?force=1`, { headers: tok });"
                            "  if (rGet.status !== 405) throw new Error(`GET quota expected 405, got ${rGet.status}`);"
                            "  const rHead = await fetch(`${srv.url}api/quota?force=1`, { method: 'HEAD', headers: tok });"
                            "  if (rHead.status !== 405) throw new Error(`HEAD quota expected 405, got ${rHead.status}`);"
                            "  const rCsrf = await fetch(`${srv.url}api/quota`, { method: 'POST', headers: { ...tok, 'Content-Type': 'application/json', 'Sec-Fetch-Site': 'cross-site' }, body: '{}' });"
                            "  if (rCsrf.status !== 403) throw new Error(`CSRF quota expected 403, got ${rCsrf.status}`);"
                            "  const rCt = await fetch(`${srv.url}api/quota`, { method: 'POST', headers: { ...tok, 'Content-Type': 'text/plain' }, body: '{}' });"
                            "  if (rCt.status !== 415) throw new Error(`non-JSON quota expected 415, got ${rCt.status}`);"
                            "  const rSyncCt = await fetch(`${srv.url}api/sync`, { method: 'POST', headers: { ...tok, 'Content-Type': 'text/plain' }, body: '{}' });"
                            "  if (rSyncCt.status !== 415) throw new Error(`non-JSON sync expected 415, got ${rSyncCt.status}`);"
                            "  const rOk = await fetch(`${srv.url}api/quota`, { method: 'POST', headers: { ...tok, 'Content-Type': 'application/json' }, body: JSON.stringify({ force: false }) });"
                            "  if (rOk.status !== 200) throw new Error(`POST quota expected 200, got ${rOk.status}`);"
                            "} finally { await srv.stop(); }"
                        ),
                    ],
                    cwd=str(ROOT),
                    capture_output=True,
                    text=True,
                    env={**os.environ, "ANTIGRAVITY_AGY_BIN": "none"},
                    check=True,
                )
                self.assertEqual(magpie_check.returncode, 0)

                # 7. _find_gdrive_binary() always prefers standalone plugin_bin and skips Antigravity's plugin_cli_shims
                shim_dir = root / "home" / ".gemini" / "antigravity" / "plugin_cli_shims" / "agy-plugin-cli-123"
                shim_dir.mkdir(parents=True)
                shim_bin = shim_dir / "gdrive"
                shim_bin.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
                shim_bin.chmod(0o755)
                user_bin_dir = root / "user_bin"
                user_bin_dir.mkdir()
                user_bin = user_bin_dir / "gdrive"
                user_bin.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
                user_bin.chmod(0o755)
                plugin_bin = fake_home / ".gemini" / "config" / "plugins" / "gdrive" / "skills" / "gdrive" / "scripts" / "gdrive"
                plugin_bin.parent.mkdir(parents=True, exist_ok=True)
                plugin_bin.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
                plugin_bin.chmod(0o755)

                old_path = os.environ.get("PATH")
                os.environ.pop("ANTIGRAVITY_GDRIVE_BIN", None)
                try:
                    # With shim first in PATH AND plugin_bin installed -> chooses plugin_bin!
                    os.environ["PATH"] = f"{shim_dir}{os.pathsep}{user_bin_dir}"
                    found_bin, mode = module._find_gdrive_binary()
                    self.assertEqual(found_bin, str(plugin_bin))
                    self.assertEqual(mode, "plugin_bin")

                    # Without plugin_bin, skips shim and falls back to real user PATH binary
                    plugin_bin.unlink()
                    found_bin2, mode2 = module._find_gdrive_binary()
                    self.assertEqual(found_bin2, str(user_bin))
                    self.assertEqual(mode2, "path")

                    # With ONLY Antigravity shim on PATH -> returns missing (never uses shared-project shim!)
                    os.environ["PATH"] = str(shim_dir)
                    found_bin3, mode3 = module._find_gdrive_binary()
                    self.assertIsNone(found_bin3)
                    self.assertEqual(mode3, "missing")
                finally:
                    if old_path is None:
                        os.environ.pop("PATH", None)
                    else:
                        os.environ["PATH"] = old_path
            finally:
                module._DEVICE_ID_MEM_CACHE = None
                module._DRIVE_SYNC_STATE_CACHE = (None, None)
                module._QUOTA_HISTORY_MEM_CACHE = (None, [])
                for k, old in old_env.items():
                    if old is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = old

    def test_idle_bracketed_calibration_settle_confirm_and_dual_curve(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache_dir = root / "cache"
            settings_file = root / "settings.json"
            old_env = {
                k: os.environ.get(k)
                for k in ("ANTIGRAVITY_USAGE_CACHE_DIR", "ANTIGRAVITY_USAGE_SETTINGS_PATH", "ANTIGRAVITY_DEVICE_ID")
            }
            try:
                os.environ["ANTIGRAVITY_USAGE_CACHE_DIR"] = str(cache_dir)
                os.environ["ANTIGRAVITY_USAGE_SETTINGS_PATH"] = str(settings_file)
                os.environ["ANTIGRAVITY_DEVICE_ID"] = "mac-local"
                module._QUOTA_HISTORY_MEM_CACHE = (None, [])
                module._SETTINGS_CACHE = (None, dict(module.DEFAULT_UI_SETTINGS))

                # 1. Settings validation for reconcile_settle_sec (default 600s = 10 min)
                self.assertEqual(module.DEFAULT_UI_SETTINGS["reconcile_settle_sec"], 600)
                self.assertEqual(module._sanitize_ui_settings({})["reconcile_settle_sec"], 600)
                self.assertEqual(module._sanitize_ui_settings({"reconcile_settle_sec": 300})["reconcile_settle_sec"], 300)
                self.assertEqual(module._sanitize_ui_settings({"reconcile_settle_sec": 1800})["reconcile_settle_sec"], 1800)
                self.assertEqual(module._sanitize_ui_settings({"reconcile_settle_sec": 45})["reconcile_settle_sec"], 600)
                self.assertEqual(module._sanitize_ui_settings({"reconcile_settle_sec": True})["reconcile_settle_sec"], 600)

                # 2. record_quota_snapshot: first flat confirmation after a real drop is recorded ONCE
                t0 = 1797950000.0
                mk_q = lambda ts, g5h: {
                    "status": "ok",
                    "fetched_at": ts,
                    "fetched_at_iso": datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds"),
                    "groups": [{
                        "name": "Gemini Models",
                        "short_name": "Gemini",
                        "buckets": [{"id": "gemini-5h", "window": "5h", "remaining_fraction": g5h, "reset_time": "2026-12-23T06:00:00Z"}],
                    }],
                }
                self.assertTrue(module.record_quota_snapshot(mk_q(t0, 1.0), "mac-local", "MacBook"))
                # Unchanged after initial baseline (no drop yet) -> skipped
                self.assertFalse(module.record_quota_snapshot(mk_q(t0 + 300, 1.0), "mac-local", "MacBook"))
                # Real drop -> recorded
                self.assertTrue(module.record_quota_snapshot(mk_q(t0 + 600, 0.96), "mac-local", "MacBook"))
                # Flat confirmation milestones after drop (default settle=600s, poll=300s -> milestones {180, 600, 900})
                self.assertTrue(module.record_quota_snapshot(mk_q(t0 + 900, 0.96), "mac-local", "MacBook"))
                self.assertTrue(module.record_quota_snapshot(mk_q(t0 + 1200, 0.96), "mac-local", "MacBook"))
                self.assertTrue(module.record_quota_snapshot(mk_q(t0 + 1500, 0.96), "mac-local", "MacBook"))
                # Subsequent flat poll after all settle milestones (< 1800s heartbeat) -> skipped (no log bloat)
                self.assertFalse(module.record_quota_snapshot(mk_q(t0 + 1800, 0.96), "mac-local", "MacBook"))

                # 3. Idle-bracketed calibration absorbs mid-burst billing lag into one clean episode
                mk_snap = lambda ts, r: {
                    "v": 1,
                    "ts": ts,
                    "iso": datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds"),
                    "device_id": "mac-local",
                    "device_name": "MacBook",
                    "buckets": {"gemini:5h": {"g": "Gemini", "w": "5h", "r": r, "rt": "2026-12-23T06:00:00Z"}},
                }
                mk_rec = lambda ts, dur_ms, model, cost, rid: {
                    "time": datetime.fromtimestamp(ts, timezone.utc),
                    "ts": ts,
                    "day": datetime.fromtimestamp(ts, timezone.utc).date().isoformat(),
                    "agent": "Antigravity",
                    "kind": "app",
                    "conversation": f"c-{rid}",
                    "step": 1,
                    "model": model,
                    "raw_model": f"{model}-high",
                    "effort": "high",
                    "input": 100_000,
                    "output": 10_000,
                    "cache_read": 500_000,
                    "cache_write": 0,
                    "cost": cost,
                    "ttft_ms": 1000,
                    "duration_ms": dur_ms,
                    "speed": 100.0,
                    "response": rid,
                    "device_id": "mac-local",
                    "device_name": "MacBook",
                }
                # Timeline:
                # - t0       : 100.0% (clean start, no prior calls -> quiet)
                # - t0+60    : call $25 (ends t0+65)
                # - t0+295   : call $15 (ends t0+298, just 2s before snapshot t0+300 -> billing lags!)
                # - t0+300   : 98.0%  (mid-burst, only $25 reflected so far -> raw $/1% = $20!)
                # - t0+600   : 96.0%  (idle_before=302s < 600s -> still unsettled under 10m settle_sec!)
                # - t0+920   : 96.0%  (idle_before=622s >= 600s AND flat 320s after t0+600 -> confirmed!)
                # - t0+1500  : 96.0%  (end of quiet gap -> slides next start snug to t0+1500!)
                # - t0+1560  : call $20 (ends t0+1565)
                # - t0+1580  : 94.0%  (idle_before=15s < 600s -> active ongoing episode!)
                snaps = [
                    mk_snap(t0, 1.00),
                    mk_snap(t0 + 300, 0.98),
                    mk_snap(t0 + 600, 0.96),
                    mk_snap(t0 + 920, 0.96),
                    mk_snap(t0 + 1500, 0.96),
                    mk_snap(t0 + 1580, 0.94),
                ]
                recs = [
                    mk_rec(t0 + 60, 5000, "gemini-4-neon", 25.0, "r1"),
                    mk_rec(t0 + 295, 3000, "gemini-4-hydrogen", 15.0, "r2"),
                    mk_rec(t0 + 1560, 5000, "gemini-4-neon", 20.0, "r3"),
                ]
                recon = module.build_reconciliation(
                    recs,
                    snaps,
                    [],
                    None,
                    "mac-local",
                    "MacBook",
                    device_names={"mac-local": "MacBook", "win-peer": "WindowsPC"},
                    settle_sec=600,
                    peer_watermarks={"win-peer": t0 + 500},
                )
                self.assertEqual(recon["settle_sec"], 600)
                s = recon["series"][0]
                cal = s["calibration_summary"]
                # Episode 1 (100% -> 96%, $40, -4.0% = $10/1%) absorbed the noisy mid-burst lag cleanly!
                # Episode 2 (96% -> 94%, $20, -2.0%) is still active/unsettled!
                self.assertEqual(cal["mode"], "calibrated")
                self.assertEqual(cal["calibrated_count"], 1)
                self.assertEqual(cal["active_count"], 1)
                self.assertAlmostEqual(cal["calibrated_drop_pct"], 4.0, places=2)
                self.assertAlmostEqual(cal["calibrated_cost"], 40.0, places=3)
                self.assertAlmostEqual(cal["calibrated_avg_cost_per_pct"], 10.0, places=3)
                self.assertAlmostEqual(cal["calibrated_est_full_window_cost"], 1000.0, places=2)

                # Episodes are newest-first: [active (96->94), calibrated (100->96)]
                self.assertEqual(len(s["episodes"]), 2)
                ep_active, ep_cal = s["episodes"][0], s["episodes"][1]
                self.assertEqual(ep_active["calibration"], "active")
                self.assertEqual(ep_active["start_ts"], round(t0 + 1500, 3))  # slid snug past flat quiet plateau!
                self.assertEqual(ep_cal["calibration"], "calibrated")
                self.assertEqual(ep_cal["right_anchor"], "confirmed")
                self.assertEqual(ep_cal["sub_count"], 2)  # folded both raw drops (100->98 & 98->96)!
                self.assertEqual(ep_cal["pending_peers"], ["WindowsPC"])
                self.assertEqual(len(ep_cal["models"]), 2)
                # Dual curve & quiet spans populated
                self.assertGreaterEqual(len(s["cost_curve"]), 4)
                self.assertAlmostEqual(s["cost_curve"][-1][1], 60.0, places=2)
                self.assertGreaterEqual(len(s["quiet_spans"]), 1)
                # Points carry anchor_kind & window cumulative cost (backwards-compatible indices 0..2)
                self.assertEqual(len(s["points"][0]), 5)
                self.assertEqual(s["points"][3][3], "confirmed")

                # With settle_sec=180, t0+600 (idle_before=302s >= 180s) already closes the first episode
                recon_fast = module.build_reconciliation(recs, snaps, [], None, "mac-local", "MacBook", settle_sec=180)
                ep_cal_fast = recon_fast["series"][0]["episodes"][1]
                self.assertEqual(ep_cal_fast["end_ts"], round(t0 + 600, 3))
                self.assertEqual(ep_cal_fast["right_anchor"], "confirmed")  # peeked ahead to t0+920 flat confirmation!

                # 4. Transient server-side quota rebound within same reset_time window (e.g. 82.98% -> 81.92% -> 82.43% -> 82.28%)
                #    MUST NOT be misclassified as a quota reset; idle-bracketed episode absorbs the dip cleanly!
                rebound_snaps = [
                    mk_snap(t0, 0.8298),
                    mk_snap(t0 + 300, 0.8278),
                    mk_snap(t0 + 600, 0.8192),  # transient dip
                    mk_snap(t0 + 900, 0.8243),  # +0.51% server-side rebound inside same reset_time window!
                    mk_snap(t0 + 1200, 0.8228),
                    mk_snap(t0 + 1900, 0.8228),  # quiet settled anchor (>= 600s after last call at t0+1100)
                ]
                rebound_recs = [
                    mk_rec(t0 + 100, 3000, "gemini-4-neon", 10.0, "rb1"),
                    mk_rec(t0 + 500, 3000, "gemini-4-neon", 10.0, "rb2"),
                    mk_rec(t0 + 1100, 3000, "gemini-4-neon", 8.0, "rb3"),
                ]
                recon_rb = module.build_reconciliation(
                    rebound_recs, rebound_snaps, [], None, "mac-local", "MacBook", settle_sec=600
                )
                s_rb = recon_rb["series"][0]
                self.assertEqual(s_rb["reset_count"], 0)
                self.assertEqual(len(s_rb["episodes"]), 1)
                ep_rb = s_rb["episodes"][0]
                self.assertEqual(ep_rb["calibration"], "calibrated")
                self.assertAlmostEqual(ep_rb["drop_pct"], 0.70, places=2)  # exact 82.98% - 82.28%!
                self.assertAlmostEqual(ep_rb["cost"], 28.0, places=2)
                self.assertAlmostEqual(ep_rb["cost_per_pct"], 40.0, places=2)
            finally:
                module._QUOTA_HISTORY_MEM_CACHE = (None, [])
                module._SETTINGS_CACHE = (None, dict(module.DEFAULT_UI_SETTINGS))
                for k, old in old_env.items():
                    if old is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = old

    def test_round5_audit_rebound_calibration_agy_native_peer_quota_and_eof_retry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache_dir = root / "cache"
            settings_file = root / "settings.json"
            fake_home = root / "home"
            local_bin = fake_home / ".local" / "bin"
            local_bin.mkdir(parents=True)

            old_env = {
                k: os.environ.get(k)
                for k in (
                    "HOME",
                    "PATH",
                    "GEMINI_API_KEY",
                    "GOOGLE_API_KEY",
                    "ANTIGRAVITY_USAGE_CACHE_DIR",
                    "ANTIGRAVITY_USAGE_SETTINGS_PATH",
                    "ANTIGRAVITY_AGY_BIN",
                    "ANTIGRAVITY_GDRIVE_BIN",
                    "ANTIGRAVITY_GDRIVE_NO_RETRY",
                    "ANTIGRAVITY_DEVICE_ID",
                    "ANTIGRAVITY_DEVICE_NAME",
                )
            }
            orig_retry_delays = module.DRIVE_SYNC_NETWORK_RETRY_DELAYS
            try:
                os.environ["HOME"] = str(fake_home)
                os.environ["ANTIGRAVITY_USAGE_CACHE_DIR"] = str(cache_dir)
                os.environ["ANTIGRAVITY_USAGE_SETTINGS_PATH"] = str(settings_file)
                os.environ["ANTIGRAVITY_DEVICE_ID"] = "mac-r5"
                os.environ["ANTIGRAVITY_DEVICE_NAME"] = "Mac-R5"
                os.environ.pop("ANTIGRAVITY_AGY_BIN", None)
                module._QUOTA_MEM_CACHE = (None, None)
                module._QUOTA_HISTORY_MEM_CACHE = (None, [])
                module._DRIVE_SYNC_STATE_CACHE = (None, None)
                module._SETTINGS_CACHE = (None, dict(module.DEFAULT_UI_SETTINGS))

                # 1. [P1-5] Magpie wrapper `agy` auto-prefers sibling `agy.native` with clean env;
                #    and outdated `agy` ("unexpected argument usage") maps to unavailable/cli_outdated.
                parsed_old = module._parse_agy_usage_output("", 'Error: unexpected argument "usage".', 1)
                self.assertEqual(parsed_old["status"], "unavailable")
                self.assertEqual(parsed_old["reason"], "cli_outdated")

                wrapper_agy = local_bin / "agy"
                wrapper_agy.write_text(
                    "#!/bin/sh\n# Magpie wrapper\nexec magpie agy run \"$@\"\n",
                    encoding="utf-8",
                )
                wrapper_agy.chmod(0o755)
                native_agy = local_bin / "agy.native"
                native_agy.write_text(
                    f"#!{sys.executable}\n"
                    "import json, os, sys\n"
                    "if os.environ.get('GEMINI_API_KEY') or os.environ.get('GOOGLE_API_KEY'):\n"
                    "    sys.stderr.write('error: usage is not available with a Gemini API key\\n')\n"
                    "    sys.exit(1)\n"
                    "print(json.dumps({'status': 'SUCCESS', 'command': {'data': {'groups': [{'name': 'Gemini', 'buckets': [{'id': 'g5h', 'window': '5h', 'remaining_fraction': 0.91, 'reset_time': '2026-12-23T05:00:00Z'}]}]}}}))\n",
                    encoding="utf-8",
                )
                native_agy.chmod(0o755)
                os.environ["PATH"] = f"{local_bin}{os.pathsep}{old_env.get('PATH') or ''}"
                os.environ["GEMINI_API_KEY"] = "fake-api-key-should-be-stripped"
                os.environ["GOOGLE_API_KEY"] = "fake-google-key-should-be-stripped"

                found_agy = module._find_agy_binary()
                self.assertEqual(found_agy, str(native_agy))
                q_res = module.fetch_server_quota(force=True)
                self.assertEqual(q_res["status"], "ok")
                self.assertAlmostEqual(q_res["groups"][0]["buckets"][0]["remaining_fraction"], 0.91, places=3)

                # 2. [P1-5] Overview peer quota fallback when local agy is unavailable (<=24h peer snapshot)
                now_ts = time.time()
                peer_q_snaps = [
                    {
                        "v": 1,
                        "ts": round(now_ts - 180, 3),
                        "iso": datetime.fromtimestamp(now_ts - 180, timezone.utc).isoformat(timespec="seconds"),
                        "device_id": "peer-mac",
                        "device_name": "OldPeerName",
                        "buckets": {
                            "gemini:5h": {"g": "Gemini", "w": "5h", "r": 0.88, "rt": "2026-12-23T06:00:00Z"},
                            "gemini:weekly": {"g": "Gemini", "w": "weekly", "r": 0.77, "rt": "2026-12-28T06:00:00Z"},
                        },
                    }
                ]
                unavail_local = {"status": "unavailable", "reason": "not_supported_auth", "last_attempt_at": now_ts, "ttl_sec": 1800, "needs_refresh": False}
                fb_q = module._build_peer_quota_fallback(
                    peer_q_snaps,
                    unavail_local,
                    device_names={"peer-mac": "Mac-Pro-Renamed"},
                    now_ts=now_ts,
                )
                self.assertIsNotNone(fb_q)
                assert fb_q is not None
                self.assertEqual(fb_q["status"], "ok")
                self.assertEqual(fb_q["source"], "peer_sync")
                self.assertEqual(fb_q["peer_device_name"], "Mac-Pro-Renamed")
                self.assertEqual(fb_q["local_status"], "unavailable")
                self.assertEqual(fb_q["local_reason"], "not_supported_auth")
                self.assertEqual(len(fb_q["groups"][0]["buckets"]), 2)
                # Local ok quota MUST NOT be overridden by peer fallback
                self.assertEqual(module._build_peer_quota_fallback(peer_q_snaps, q_res, now_ts=now_ts)["source"], "agy_cli")
                # Peer snapshot > 24h old MUST NOT be used as fallback
                stale_peer = [{**peer_q_snaps[0], "ts": now_ts - 90000}]
                self.assertEqual(module._build_peer_quota_fallback(stale_peer, unavail_local, now_ts=now_ts)["status"], "unavailable")

                # 3. [P1-1] + [P1-4] + [P2-1] + [P3-1] + [P3-3] + [P3-4]
                #    Rebound sub_intervals, last_change_pt tail, episode-level KPIs & unaccounted_episodes_total,
                #    synthetic 100% reset origin in points, quiet_spans preceding idle check, 3s dedup preserving rt shift,
                #    and manifest device_names override.
                t0 = now_ts - 7200
                mk_snap = lambda ts, r, rt="2026-12-23T06:00:00Z", dev="mac-r5", devn="Mac-R5": {
                    "v": 1,
                    "ts": ts,
                    "iso": datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds"),
                    "device_id": dev,
                    "device_name": devn,
                    "buckets": {"gemini:weekly": {"g": "Gemini", "w": "weekly", "r": r, "rt": rt}},
                }
                mk_rec = lambda ts, dur_ms, cost, rid, dev="mac-r5", devn="StaleDevName": {
                    "time": datetime.fromtimestamp(ts, timezone.utc),
                    "ts": ts,
                    "day": datetime.fromtimestamp(ts, timezone.utc).date().isoformat(),
                    "agent": "Antigravity",
                    "kind": "app",
                    "conversation": f"c-{rid}",
                    "step": 1,
                    "model": "gemini-4-neon",
                    "raw_model": "gemini-4-neon-high",
                    "effort": "high",
                    "input": 50_000,
                    "output": 5_000,
                    "cache_read": 200_000,
                    "cache_write": 0,
                    "cost": cost,
                    "ttft_ms": 500,
                    "duration_ms": dur_ms,
                    "speed": 100.0,
                    "response": rid,
                    "device_id": dev,
                    "device_name": devn,
                }
                rb_snaps = [
                    mk_snap(t0, 0.8278),
                    mk_snap(t0 + 300, 0.8192),  # dip (has call)
                    mk_snap(t0 + 600, 0.8243),  # +0.51% server rebound
                    mk_snap(t0 + 900, 0.8228),  # drop with 0 calls mid-burst (billing lag!)
                    mk_snap(t0 + 1200, 0.8211), # further drop (has call)
                    mk_snap(t0 + 1900, 0.8211), # quiet settle anchor
                ]
                rb_recs = [
                    mk_rec(t0 + 100, 3000, 12.0, "a1", dev="peer-mac", devn="StalePeerName"),
                    mk_rec(t0 + 450, 3000, 5.0, "a1b", dev="mac-r5", devn="Mac-R5"),  # keeps t0+900 within settle_sec (<600s) while t0+600..t0+900 has 0 calls!
                    mk_rec(t0 + 1000, 3000, 8.0, "a2", dev="mac-r5", devn="Mac-R5"),
                    mk_rec(t0 + 2100, 3000, 3.5, "a3", dev="mac-r5", devn="Mac-R5"),  # call AFTER last_change_pt (t0+1200)
                ]
                recon_r5 = module.build_reconciliation(
                    rb_recs,
                    rb_snaps,
                    [],
                    None,
                    "mac-r5",
                    "Mac-R5",
                    device_names={"mac-r5": "Mac-R5", "peer-mac": "Mac-Pro-Renamed"},
                    settle_sec=600,
                )
                s_w = recon_r5["series"][0]
                cal_w = s_w["calibration_summary"]
                self.assertEqual(recon_r5["unaccounted_episodes_total"], 0)
                self.assertEqual(cal_w["unaccounted_count"], 0)
                self.assertAlmostEqual(cal_w["total_drop_pct"], 0.67, places=2)  # 82.78 - 82.11
                self.assertAlmostEqual(cal_w["total_cost"], 25.0, places=2)
                self.assertEqual(cal_w["total_requests"], 3)
                # since_last_change tracks t0+1200 (82.11%), NOT frozen t0+300 (81.92%)!
                self.assertEqual(s_w["since_last_change"]["since_ts"], round(t0 + 1200, 3))
                self.assertEqual(s_w["since_last_change"]["requests"], 1)
                self.assertAlmostEqual(s_w["since_last_change"]["cost"], 3.5, places=2)
                # Expanded sub_intervals contains ALL 4 transitions including the +0.51% rebound!
                ep_main = s_w["episodes"][0]
                self.assertEqual(ep_main["sub_count"], 4)
                self.assertEqual([sv["kind"] for sv in ep_main["sub_intervals"]], ["drop", "rebound", "drop", "drop"])
                self.assertAlmostEqual(ep_main["sub_intervals"][1]["drop_pct"], -0.51, places=2)
                self.assertEqual(ep_main["sub_intervals"][1]["status"], "rebound")
                # Manifest device_names overrides stale shard device name!
                dev_names_in_ep = {d["device_name"] for d in ep_main["devices"]}
                self.assertIn("Mac-Pro-Renamed", dev_names_in_ep)
                self.assertNotIn("StalePeerName", dev_names_in_ep)

                # Test _decode_usage_shard_v2 prefer_device_name override
                v2_raw = module._encode_usage_shard_v2([rb_recs[0]], "peer-mac", "StalePeerName")
                v2_dec = module._decode_usage_shard_v2(json.loads(v2_raw.decode("utf-8")), "peer-mac", "Fallback", prefer_device_name="Mac-Pro-Renamed")
                self.assertEqual(v2_dec[0]["device_name"], "Mac-Pro-Renamed")

                # Test synthetic 100% reset_origin in points & 3s dedup preserving shifted rt
                rt_mid_ts = t0 + 1000
                rt_mid_iso = datetime.fromtimestamp(rt_mid_ts, timezone.utc).isoformat(timespec="seconds")
                rt_next_iso = datetime.fromtimestamp(rt_mid_ts + 18000, timezone.utc).isoformat(timespec="seconds")
                reset_snaps = [
                    mk_snap(t0 + 500, 0.90, rt=rt_mid_iso),
                    mk_snap(t0 + 1500, 0.96, rt=rt_next_iso),  # reset happened at t0+1000, then dropped 4%
                    mk_snap(t0 + 1502, 0.96, rt=datetime.fromtimestamp(rt_mid_ts + 36000, timezone.utc).isoformat(timespec="seconds")),  # <=3s apart, same r, shifted rt -> MUST NOT dedup!
                ]
                recon_rst = module.build_reconciliation([], reset_snaps, [], None, "mac-r5", "Mac-R5", settle_sec=600)
                self.assertEqual(recon_rst["snapshots_total"], 3)
                pts_rst = recon_rst["series"][0]["points"]
                self.assertTrue(any(p[1] == 100.0 and p[3] == "reset" and p[4] == 0.0 for p in pts_rst))

                # Test quiet_spans short-span preceding-idle check (no calls during 300s span, prior call >600s ago -> quiet!)
                short_snaps = [mk_snap(t0 + 2000, 0.95), mk_snap(t0 + 2300, 0.95)]
                prior_rec = [mk_rec(t0 + 500, 1000, 1.0, "p1")]
                recon_qs = module.build_reconciliation(prior_rec, short_snaps, [], None, "mac-r5", "Mac-R5", settle_sec=600)
                self.assertEqual(len(recon_qs["series"][0]["quiet_spans"]), 1)

                # Test >300 points clips cost_curve and quiet_spans to chart_pts[0].ts
                many_snaps = [mk_snap(t0 + i * 60, round(max(0.1, 1.0 - i * 0.001), 4)) for i in range(340)]
                many_recs = [mk_rec(t0 + i * 60 + 10, 1000, 0.5, f"m{i}") for i in range(340)]
                recon_clip = module.build_reconciliation(many_recs, many_snaps, [], None, "mac-r5", "Mac-R5", settle_sec=600)
                s_clip = recon_clip["series"][0]
                self.assertLessEqual(len(s_clip["points"]), 300)
                first_pt_ms = s_clip["points"][0][0]
                self.assertTrue(all(cp[0] >= first_pt_ms for cp in s_clip["cost_curve"]))
                self.assertTrue(all(qs[0] >= first_pt_ms for qs in s_clip["quiet_spans"]))

                # 4. [P2-6] + [P1-2] Drive EOF classification, automatic retry, error preservation, and 30m manifest heartbeat
                self.assertEqual(
                    module._classify_gdrive_error("", 'downloading: Get "https://www.googleapis.com/drive/v3/files/abc": EOF', 1)[0],
                    "network_transient",
                )
                drive_store = root / "drive_r5"
                drive_store.mkdir()
                eof_counter = root / "eof_count.txt"
                eof_counter.write_text("0", encoding="utf-8")
                fake_gdrive = root / "fake_gdrive_r5.py"
                fake_gdrive.write_text(
                    f"#!{sys.executable}\n"
                    "import json, shutil, sys\n"
                    "from pathlib import Path\n"
                    f"store = Path({str(drive_store)!r})\n"
                    f"cnt_f = Path({str(eof_counter)!r})\n"
                    "meta_f = store / 'meta.json'\n"
                    "blobs = store / 'blobs'; blobs.mkdir(exist_ok=True)\n"
                    "args = sys.argv[1:]\n"
                    "rem = int(cnt_f.read_text(encoding='utf-8').strip())\n"
                    "if rem > 0 and args[:2] == ['readonly', 'ls']:\n"
                    "    cnt_f.write_text(str(rem - 1), encoding='utf-8')\n"
                    "    sys.stderr.write('Error: Get \"https://www.googleapis.com/drive/v3/files\": EOF\\n')\n"
                    "    sys.exit(1)\n"
                    "meta = json.loads(meta_f.read_text(encoding='utf-8')) if meta_f.exists() else {'seq': 0, 'items': {}}\n"
                    "def save(): meta_f.write_text(json.dumps(meta), encoding='utf-8')\n"
                    "def nid(): meta['seq'] += 1; return f'f_{meta[\"seq\"]}'\n"
                    "if args[:2] == ['readonly', 'search']:\n"
                    "    name = args[args.index('--name-exact') + 1]\n"
                    "    print(json.dumps([v for v in meta['items'].values() if v['name'] == name and v['mimeType'] == 'application/vnd.google-apps.folder'])); sys.exit(0)\n"
                    "if args[:2] == ['mutate', 'mkdir']:\n"
                    "    fid = nid(); it = {'id': fid, 'name': args[2], 'mimeType': 'application/vnd.google-apps.folder', 'parent': '', 'modifiedTime': '2026-12-22T10:00:00Z'}\n"
                    "    meta['items'][fid] = it; save(); print(json.dumps(it)); sys.exit(0)\n"
                    "if args[:2] == ['readonly', 'ls']:\n"
                    "    print(json.dumps([v for v in meta['items'].values() if v.get('parent') == args[2]])); sys.exit(0)\n"
                    "if args[:2] == ['mutate', 'upload']:\n"
                    "    src = Path(args[2]); fid = nid(); shutil.copyfile(src, blobs / fid)\n"
                    "    it = {'id': fid, 'name': src.name, 'mimeType': 'application/octet-stream', 'parent': args[args.index('--parent') + 1], 'modifiedTime': '2026-12-22T10:01:00Z'}\n"
                    "    meta['items'][fid] = it; save(); print(json.dumps(it)); sys.exit(0)\n"
                    "if args[:2] == ['mutate', 'update']:\n"
                    "    fid = args[2]; shutil.copyfile(Path(args[3]), blobs / fid)\n"
                    "    meta['items'][fid]['modifiedTime'] = '2026-12-22T10:35:00Z'\n"
                    "    save(); print(json.dumps(meta['items'][fid])); sys.exit(0)\n"
                    "sys.exit(2)\n",
                    encoding="utf-8",
                )
                fake_gdrive.chmod(0o755)
                os.environ["ANTIGRAVITY_GDRIVE_BIN"] = str(fake_gdrive)
                os.environ.pop("ANTIGRAVITY_GDRIVE_NO_RETRY", None)
                module.DRIVE_SYNC_NETWORK_RETRY_DELAYS = (0.01, 0.01)

                store = module.UsageStore(async_save=False)
                # Initial sync creates folder (skips ls on brand-new empty folder)
                st_init = module.sync_google_drive(force=True, store=store)
                self.assertEqual(st_init["status"], "ok")
                saved_folder_id = st_init["folder_id"]

                # Next sync hits 1 transient EOF on cached-folder ls -> auto-retries and succeeds!
                eof_counter.write_text("1", encoding="utf-8")
                st_ok = module.sync_google_drive(force=True, store=store)
                self.assertEqual(st_ok["status"], "ok")
                self.assertEqual(eof_counter.read_text(encoding="utf-8").strip(), "0")
                self.assertEqual(st_ok["folder_id"], saved_folder_id)

                # Persistent EOF exhausts retries -> returns status="error", reason="network_error" AND preserves folder_id!
                eof_counter.write_text("10", encoding="utf-8")
                st_net_err = module.sync_google_drive(force=True, store=store)
                self.assertEqual(st_net_err["status"], "error")
                self.assertEqual(st_net_err["reason"], "network_error")
                self.assertEqual(st_net_err["folder_id"], saved_folder_id)

                # Reset EOF counter -> immediate sync skips manifest, aged manifest (>30m) refreshes heartbeat!
                eof_counter.write_text("0", encoding="utf-8")
                st_skip = module.sync_google_drive(force=True, store=store)
                self.assertEqual(st_skip["status"], "ok")
                self.assertEqual(st_skip["stats"]["uploaded"], 0)
                raw_st = module._read_raw_drive_sync_state()
                assert raw_st is not None
                raw_st["manifest_uploaded_at"] = time.time() - (module.DRIVE_SYNC_MANIFEST_HEARTBEAT_SEC + 60)
                module._write_drive_sync_state(raw_st)
                st_hb = module.sync_google_drive(force=True, store=store)
                self.assertEqual(st_hb["status"], "ok")
                self.assertEqual(st_hb["stats"]["uploaded"], 1)  # device_<id>.json refreshed!

                # 5. [P1-3] MCP save_settings schema includes reconcile_settle_sec
                mcp_script = Path(__file__).resolve().parent.parent / "scripts" / "gemini_usage_mcp.mjs"
                with subprocess.Popen(
                    ["node", str(mcp_script)],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                ) as proc:
                    try:
                        assert proc.stdin and proc.stdout
                        proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}) + "\n")
                        proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}) + "\n")
                        proc.stdin.flush()
                        _ = proc.stdout.readline()
                        tools_resp = json.loads(proc.stdout.readline())
                        save_tool = next(t for t in tools_resp["result"]["tools"] if t["name"] == "save_settings")
                        self.assertIn("reconcile_settle_sec", save_tool["inputSchema"]["properties"])
                        self.assertEqual(save_tool["inputSchema"]["properties"]["reconcile_settle_sec"]["enum"], [180, 300, 600, 900, 1800])
                    finally:
                        proc.terminate()
                        proc.wait(timeout=5)

                # 6. Idle replica oscillation (80.97% <-> 80.39% with 0 calls) & IEEE-754 exact 0.05% drop (0.8038 -> 0.8033)
                #    MUST keep 5h and weekly time boundaries 100% aligned with zero false drops!
                mk_dual = lambda ts, r5, rw: {
                    "v": 1,
                    "ts": ts,
                    "iso": datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds"),
                    "device_id": "mac-r5",
                    "device_name": "Mac-R5",
                    "buckets": {
                        "gemini:5h": {"g": "Gemini", "w": "5h", "r": r5, "rt": "2026-12-23T06:00:00Z"},
                        "gemini:weekly": {"g": "Gemini", "w": "weekly", "r": rw, "rt": "2026-12-28T06:00:00Z"},
                    },
                }
                osc_snaps = [
                    mk_dual(t0, 0.9900, 0.8200),
                    mk_dual(t0 + 900, 0.9759, 0.8039),   # first clean snap after burst 1 (jittered low!)
                    mk_dual(t0 + 1200, 0.9763, 0.8097),  # settles up to true baseline
                    mk_dual(t0 + 1500, 0.9763, 0.8097),  # confirmed flat
                    mk_dual(t0 + 2100, 0.9759, 0.8039),  # transient idle replica dip (0 calls)
                    mk_dual(t0 + 2400, 0.9763, 0.8097),  # returns to true baseline
                    mk_dual(t0 + 3600, 0.9763, 0.8097),  # last clean snap right before burst 2
                    mk_dual(t0 + 5400, 0.9525, 0.8038),  # first clean snap after burst 2
                    mk_dual(t0 + 5700, 0.9506, 0.8033),  # 0-call drop: 0.8038 - 0.8033 = exact 0.05% (IEEE-754 0.0004999999999999449)!
                ]
                osc_recs = [
                    mk_rec(t0 + 100, 2000, 30.0, "o1"),   # burst 1
                    mk_rec(t0 + 3800, 2000, 10.0, "o2"),  # burst 2
                ]
                recon_osc = module.build_reconciliation(
                    osc_recs, osc_snaps, [], None, "mac-r5", "Mac-R5", settle_sec=600
                )
                s5 = next(s for s in recon_osc["series"] if s["key"] == "gemini:5h")
                sw = next(s for s in recon_osc["series"] if s["key"] == "gemini:weekly")
                self.assertEqual(len(s5["episodes"]), 3)
                self.assertEqual(len(sw["episodes"]), 3)
                # Burst 2 and trailing unaccounted drop share exact matching time boundaries & grades between 5h and weekly!
                self.assertEqual(
                    [(ep["start_ts"], ep["end_ts"], ep["calibration"]) for ep in s5["episodes"][:2]],
                    [(ep["start_ts"], ep["end_ts"], ep["calibration"]) for ep in sw["episodes"][:2]],
                )
                # Burst 1 on weekly settled at t0+1200 (80.97%, absorbing the 80.39% jitter at t0+900)
                ep_b1_w = sw["episodes"][2]
                self.assertEqual(ep_b1_w["end_ts"], round(t0 + 1200, 3))
                self.assertAlmostEqual(ep_b1_w["to_pct_exact"], 80.97, places=2)
                self.assertAlmostEqual(ep_b1_w["drop_pct"], 1.03, places=2)
                # Burst 2 on weekly is 80.97% -> 80.38% (-0.59%, ~$16.95/1%), NOT stuck at 80.39%!
                ep_b2_w = sw["episodes"][1]
                self.assertAlmostEqual(ep_b2_w["from_pct_exact"], 80.97, places=2)
                self.assertAlmostEqual(ep_b2_w["to_pct_exact"], 80.38, places=2)
                self.assertAlmostEqual(ep_b2_w["drop_pct"], 0.59, places=2)
                # Trailing 0.8038 -> 0.8033 (-0.05%) unaccounted drop is preserved identically!
                ep_unacc_w = sw["episodes"][0]
                self.assertEqual(ep_unacc_w["calibration"], "unaccounted")
                self.assertAlmostEqual(ep_unacc_w["drop_pct"], 0.05, places=2)

                # Chart points denoise ONLY zero-call in-place idle rebounds (80.97 -> 80.39 -> 80.97 at t0+2100),
                # while keeping active / non-in-place rebounds (e.g. 82.78 -> 81.92 -> 82.43) intact!
                sw_chart_pcts = [p[1] for p in sw["points"]]
                # t0+2100 (80.39% sandwiched between 80.97% at t0+1500 and 80.97% at t0+2400 with 0 calls) is denoised!
                self.assertNotIn(round((t0 + 2100) * 1000), [p[0] for p in sw["points"]])
                # Active non-in-place rebound in recon_r5 (82.78 -> 81.92 -> 82.43 with calls) MUST remain in chart points!
                self.assertIn(81.92, [p[1] for p in s_w["points"]])
                self.assertIn(82.43, [p[1] for p in s_w["points"]])
                # Trailing genuine 0-call drop (80.38 -> 80.33, does NOT rebound) MUST remain in chart points!
                self.assertIn(80.33, sw_chart_pcts)
                # window_starts exposes each quota window's baseline % for the cost-implied quota curve!
                self.assertEqual(sw["window_starts"], [82.0])
                self.assertEqual(recon_rst["series"][0]["window_starts"], [90.0, 100.0, 96.0])
            finally:
                module.DRIVE_SYNC_NETWORK_RETRY_DELAYS = orig_retry_delays
                module._QUOTA_MEM_CACHE = (None, None)
                module._QUOTA_HISTORY_MEM_CACHE = (None, [])
                module._DRIVE_SYNC_STATE_CACHE = (None, None)
                module._SETTINGS_CACHE = (None, dict(module.DEFAULT_UI_SETTINGS))
                for k, old in old_env.items():
                    if old is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = old

    def test_round6_backend_reconcile_parse_sync_and_pricing_fixes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache_dir = root / "cache"
            settings_file = root / "settings.json"
            fake_home = root / "home"
            fake_home.mkdir()
            old_env = {
                k: os.environ.get(k)
                for k in (
                    "HOME",
                    "ANTIGRAVITY_USAGE_CACHE_DIR",
                    "ANTIGRAVITY_USAGE_SETTINGS_PATH",
                    "ANTIGRAVITY_DATA_ROOT",
                    "ANTIGRAVITY_BRAIN_ROOT",
                    "ANTIGRAVITY_AGY_BIN",
                    "ANTIGRAVITY_GDRIVE_BIN",
                    "GEMINI_API_KEY",
                    "GOOGLE_API_KEY",
                )
            }
            orig_retry_delays = module.DRIVE_SYNC_NETWORK_RETRY_DELAYS
            try:
                os.environ["HOME"] = str(fake_home)
                os.environ["ANTIGRAVITY_USAGE_CACHE_DIR"] = str(cache_dir)
                os.environ["ANTIGRAVITY_USAGE_SETTINGS_PATH"] = str(settings_file)
                module.DRIVE_SYNC_NETWORK_RETRY_DELAYS = (0.01,)
                module._QUOTA_MEM_CACHE = (None, None)
                module._QUOTA_HISTORY_MEM_CACHE = (None, [])
                module._DRIVE_SYNC_STATE_CACHE = (None, None)
                module._SETTINGS_CACHE = (None, dict(module.DEFAULT_UI_SETTINGS))

                # 1. [P1-B3] parse_time variable-length fractional seconds (Go RFC3339Nano compatibility)
                for raw_ts, exp_us in (
                    ("2026-12-22T10:00:01.5Z", 500000),
                    ("2026-12-22T10:00:01.12345Z", 123450),
                    ("2026-12-22T10:00:01.123456789Z", 123456),
                    ("2026-12-22T18:00:01.12345+08:00", 123450),
                ):
                    dt = module.parse_time(raw_ts)
                    self.assertIsNotNone(dt, raw_ts)
                    self.assertEqual(dt.microsecond, exp_us, raw_ts)

                # 2. [P2-B3] Model normalization & effort extraction (Extra High/Low, worker, orchestrator-g1-pro, compound trial)
                self.assertEqual(module.normalize_model("Orchestrator (Carbon) (Extra High)"), "gemini-4-carbon")
                self.assertEqual(module.extract_effort("Orchestrator (Carbon) (Extra High)"), "extra-high")
                self.assertEqual(module.normalize_model("Orchestrator (Neon) (Extra Low)"), "gemini-4-neon")
                self.assertEqual(module.extract_effort("Orchestrator (Neon) (Extra Low)"), "extra-low")
                self.assertEqual(module.normalize_model("gemini-flash-worker-helium-trial"), "gemini-4-helium")
                self.assertEqual(module.normalize_model("gemini-pro-orchestrator-g1-pro-trial"), "gemini-4-argon")
                self.assertEqual(module.normalize_model("gemini-4-argon-trial-a"), "gemini-4-argon")
                self.assertEqual(module.normalize_model("gemini-4-argon-a-trial"), "gemini-4-argon")

                # 3. [P1-B4, P1-B5, P3-B2] Streaming dedup across DB alias remap, BYOM prefix preservation & first>ended guard
                conv_dir = root / "custom_data" / "brain" / "conv-r6" / ".system_generated" / "logs"
                conv_dir.mkdir(parents=True)
                jf = conv_dir / "transcript_full.jsonl"
                jf.write_text(
                    "\n".join([
                        # Step 1: streaming partial + final where DB remaps final to canonical alias
                        json.dumps({
                            "step_index": 1, "source": "MODEL",
                            "created_at": "2026-12-22T10:00:00Z", "completed_at": "2026-12-22T10:00:01Z",
                            "model": "gemini-4-neon-high", "input_tokens": 100, "output_tokens": 5, "cache_read_tokens": 900,
                        }),
                        json.dumps({
                            "step_index": 1, "source": "MODEL",
                            "created_at": "2026-12-22T10:00:00Z", "completed_at": "2026-12-22T10:00:05Z",
                            "model": "gemini-4-neon-high", "input_tokens": 100, "output_tokens": 50, "cache_read_tokens": 900,
                        }),
                        # Step 2: BYOM provider-prefixed model; DB has bare gemini-4-neon + inverted first > end
                        json.dumps({
                            "step_index": 2, "source": "MODEL",
                            "created_at": "2026-12-22T10:01:00Z", "completed_at": "2026-12-22T10:01:03Z",
                            "model": "sevenai/gemini-4-neon", "input_tokens": 200, "output_tokens": 30, "cache_read_tokens": 0,
                        }),
                    ]),
                    encoding="utf-8",
                )
                orig_db_checked = module._database_info_checked
                t_s1 = module.parse_time("2026-12-22T10:00:00Z")
                t_s2 = module.parse_time("2026-12-22T10:01:00Z")
                try:
                    module._database_info_checked = lambda _jf, _cid, _steps, kind="app": (
                        {
                            1: {
                                "model": "gemini-4-carbon",
                                "time": t_s1,
                                "first": t_s1 + timedelta(milliseconds=500),
                                "end": t_s1 + timedelta(seconds=5),
                                "input": 100,
                                "output": 50,
                                "cache_read": 900,
                            },
                            2: {
                                "model": "gemini-4-neon",
                                "time": t_s2,
                                # Corrupt timestamp where first > end -> raw_ttft_ms must clamp to 0!
                                "first": t_s2 + timedelta(seconds=6),
                                "end": t_s2 + timedelta(seconds=3),
                                "input": 200,
                                "output": 30,
                                "cache_read": 0,
                            },
                        },
                        True,
                    )
                    recs_parsed = module.parse_file(jf, "conv-r6", "Antigravity", "app")
                finally:
                    module._database_info_checked = orig_db_checked
                self.assertEqual(len(recs_parsed), 2)
                self.assertEqual(recs_parsed[0]["output"], 50)
                self.assertEqual(recs_parsed[0]["model"], "gemini-4-carbon")
                self.assertEqual(recs_parsed[1]["model"], "sevenai/gemini-4-neon")
                self.assertEqual(recs_parsed[1]["ttft_ms"], 0)
                self.assertFalse(module._model_matches_quota_group(recs_parsed[1]["model"], "gemini"))

                # Sync row & v2 shard decode preserve BYOM prefix and recover from m="unknown"
                rec_byom = module._sync_row_to_record(
                    {"ts": 1797950000, "m": "gemini-4-neon", "rm": "sevenai/gemini-4-neon", "in": 100, "out": 20},
                    "peer-1", "Peer",
                )
                self.assertEqual(rec_byom["model"], "sevenai/gemini-4-neon")
                rec_unknown = module._sync_row_to_record(
                    {"ts": 1797950000, "m": "unknown", "rm": "gemini-4-neon-high", "in": 100, "out": 20},
                    "peer-1", "Peer",
                )
                self.assertEqual(rec_unknown["model"], "gemini-4-neon")

                # 4. [P3-T1] ANTIGRAVITY_DATA_ROOT / ANTIGRAVITY_BRAIN_ROOT overrides honored
                os.environ["ANTIGRAVITY_DATA_ROOT"] = str(root / "custom_data")
                os.environ["ANTIGRAVITY_BRAIN_ROOT"] = str(root / "custom_data" / "brain")
                roots = module._antigravity_roots()
                self.assertIn((root / "custom_data").resolve(), [p[0].resolve() for p in roots])
                found_files = module.transcript_files()
                self.assertEqual(len(found_files), 1)
                self.assertEqual(found_files[0][0].resolve(), jf.resolve())

                # 5. [P1-B1] record_quota_snapshot records settle milestones for 15-minute settle window
                module.save_ui_settings({"reconcile_settle_sec": 900, "quota_refresh_sec": 300})
                t0 = datetime(2026, 12, 23, 2, 0, 0, tzinfo=timezone.utc).timestamp()
                mk_q = lambda ts, g5h: {
                    "status": "ok",
                    "fetched_at": ts,
                    "fetched_at_iso": datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds"),
                    "groups": [{
                        "name": "Gemini Models",
                        "short_name": "Gemini",
                        "buckets": [{"id": "gemini-5h", "window": "5h", "remaining_fraction": g5h, "reset_time": "2026-12-23T06:00:00Z"}],
                    }],
                }
                self.assertTrue(module.record_quota_snapshot(mk_q(t0, 0.90), "mac-local", "MacBook"))
                self.assertTrue(module.record_quota_snapshot(mk_q(t0 + 300, 0.88), "mac-local", "MacBook"))
                # Milestones from plateau start t0+300 with settle=900, poll=300: {180, 900, 1200}
                self.assertTrue(module.record_quota_snapshot(mk_q(t0 + 600, 0.88), "mac-local", "MacBook"))   # +300 >= 180
                self.assertFalse(module.record_quota_snapshot(mk_q(t0 + 900, 0.88), "mac-local", "MacBook"))  # +600 < 900
                self.assertTrue(module.record_quota_snapshot(mk_q(t0 + 1200, 0.88), "mac-local", "MacBook"))  # +900 >= 900!
                self.assertTrue(module.record_quota_snapshot(mk_q(t0 + 1500, 0.88), "mac-local", "MacBook"))  # +1200 >= 1200!
                self.assertFalse(module.record_quota_snapshot(mk_q(t0 + 1800, 0.88), "mac-local", "MacBook")) # +1500 < 1800

                # 6. [P1-B2, P1-B6, P2-B2, P2-B9, P3-B1] build_reconciliation edge cases
                mk_snap = lambda ts, r, rt="2026-12-23T06:00:00Z", dev="mac-local", dname="MacBook": {
                    "v": 1, "ts": ts,
                    "iso": datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds"),
                    "device_id": dev, "device_name": dname,
                    "buckets": {"gemini:5h": {"g": "Gemini", "w": "5h", "r": r, "rt": rt}},
                }
                mk_rec = lambda ts, dur_ms, model, cost, rid: {
                    "time": datetime.fromtimestamp(ts, timezone.utc), "ts": ts,
                    "day": datetime.fromtimestamp(ts, timezone.utc).date().isoformat(),
                    "agent": "Antigravity", "kind": "app", "conversation": f"c-{rid}", "step": 1,
                    "model": model, "raw_model": f"{model}-high", "effort": "high",
                    "input": 100_000, "output": 10_000, "cache_read": 500_000, "cache_write": 0,
                    "cost": cost, "ttft_ms": 1000, "duration_ms": dur_ms, "speed": 100.0,
                    "device_id": "mac-local", "device_name": "MacBook",
                }

                # 6a. [P1-B2 Case A] Clean run [88%, 89%, 88.1%] -> must NOT swallow the -0.9% unaccounted drop!
                snaps_ref_a = [mk_snap(t0, 0.88), mk_snap(t0 + 600, 0.89), mk_snap(t0 + 1200, 0.881)]
                r_ref_a = module.build_reconciliation([], snaps_ref_a, [], None, "mac-local", "MacBook", settle_sec=300)
                eps_a = r_ref_a["series"][0]["episodes"]
                self.assertEqual(len(eps_a), 1)
                self.assertEqual(eps_a[0]["calibration"], "unaccounted")
                self.assertAlmostEqual(eps_a[0]["from_pct_exact"], 89.0, places=2)
                self.assertAlmostEqual(eps_a[0]["to_pct_exact"], 88.1, places=2)
                self.assertAlmostEqual(eps_a[0]["drop_pct"], 0.9, places=2)

                # 6b. [P1-B2 Case B] Lease refund raising plateau above start_a after Burst 1 preserves Burst 1 cost!
                snaps_ref_b = [
                    mk_snap(t0, 0.88),
                    mk_snap(t0 + 600, 0.88),   # confirmed anchor at 88%
                    mk_snap(t0 + 900, 0.87),   # Burst 1 drops to 87%
                    mk_snap(t0 + 1500, 0.885), # Lease refund raises plateau above 88%
                    mk_snap(t0 + 2100, 0.885), # flat plateau at 88.5%
                    mk_snap(t0 + 2400, 0.86),  # Burst 2 drops to 86%
                    mk_snap(t0 + 3000, 0.86),  # confirmed settle at 86%
                ]
                recs_ref_b = [
                    mk_rec(t0 + 700, 2000, "gemini-4-neon", 20.0, "b1"),
                    mk_rec(t0 + 2200, 2000, "gemini-4-neon", 30.0, "b2"),
                ]
                r_ref_b = module.build_reconciliation(recs_ref_b, snaps_ref_b, [], None, "mac-local", "MacBook", settle_sec=300)
                eps_b = r_ref_b["series"][0]["episodes"]
                self.assertEqual(len(eps_b), 1)
                self.assertAlmostEqual(eps_b[0]["cost"], 50.0, places=2)
                self.assertEqual(eps_b[0]["requests"], 2)

                # 6c. [P1-B6] Clock skew backward reset_time > 1h ignored & simultaneous same-ts coalesced
                snaps_skew = [
                    mk_snap(t0, 0.85, rt="2026-12-23T06:00:00Z", dev="mac-local", dname="MacBook"),
                    mk_snap(t0 + 300, 1.0, rt="2026-12-23T11:00:00Z", dev="mac-local", dname="MacBook"),
                    # Skewed peer snapshot arrives 10s later still carrying OLD reset_time (5h behind!)
                    mk_snap(t0 + 310, 0.80, rt="2026-12-23T06:00:00Z", dev="win-peer", dname="WinPC"),
                    # Simultaneous snapshots 0.5s apart with differing r (0.98 vs 0.97) -> coalesce to 0.97!
                    mk_snap(t0 + 900.0, 0.98, rt="2026-12-23T11:00:00Z", dev="mac-local", dname="MacBook"),
                    mk_snap(t0 + 900.5, 0.97, rt="2026-12-23T11:00:00Z", dev="win-peer", dname="WinPC"),
                ]
                recs_skew = [mk_rec(t0 + 600, 2000, "gemini-4-neon", 15.0, "post-rst")]
                r_skew = module.build_reconciliation(recs_skew, snaps_skew, [], None, "mac-local", "MacBook", settle_sec=300)
                s_skew = r_skew["series"][0]
                self.assertEqual(s_skew["reset_count"], 1)
                self.assertEqual(s_skew["unaccounted_count"], 0)

                # 6d. [P2-B2] Trailing < 0.05% residual drop & calls flushed into sub_intervals
                snaps_sub = [
                    mk_snap(t0, 0.90),
                    mk_snap(t0 + 600, 0.90),     # confirmed anchor
                    mk_snap(t0 + 700, 0.89),     # -1.00%
                    mk_snap(t0 + 800, 0.8896),   # -0.04% residual (< QUOTA_DELTA_MIN 0.05%)
                    mk_snap(t0 + 1400, 0.8896),  # confirmed settle
                ]
                recs_sub = [
                    mk_rec(t0 + 650, 2000, "gemini-4-neon", 10.0, "s1"),
                    mk_rec(t0 + 750, 2000, "gemini-4-neon", 1.0, "s2"),
                ]
                r_sub = module.build_reconciliation(recs_sub, snaps_sub, [], None, "mac-local", "MacBook", settle_sec=300)
                ep_sub = r_sub["series"][0]["episodes"][0]
                self.assertEqual(sum(si["requests"] for si in ep_sub["sub_intervals"]), ep_sub["requests"])
                self.assertAlmostEqual(sum(si["drop_pct"] for si in ep_sub["sub_intervals"]), ep_sub["drop_pct"], places=2)

                # 6e. [P2-B9] Mixed priced+unpriced excluded from $/1%; multi-window sleep gap (>5h) clamps reset origin
                # t0 is 2026-12-23T02:00:00Z (window 01:00Z..06:00Z).
                # Sleep 12h -> wake at 14:00:00Z (inside window 11:00Z..16:00Z, reset_time 16:00:00Z).
                # Reset origin must clamp to curr_rt - 5h = 11:00:00Z (NOT stale 06:00:00Z)!
                snaps_cal = [
                    mk_snap(t0, 0.90, rt="2026-12-23T06:00:00Z"),
                    mk_snap(t0 + 600, 0.90, rt="2026-12-23T06:00:00Z"),
                    # Mixed priced + unpriced drop (90% -> 88%, -2%)
                    mk_snap(t0 + 700, 0.88, rt="2026-12-23T06:00:00Z"),
                    mk_snap(t0 + 1300, 0.88, rt="2026-12-23T06:00:00Z"),
                    # Clean priced drop (88% -> 86%, -2%, $20 -> $10/1%)
                    mk_snap(t0 + 1400, 0.86, rt="2026-12-23T06:00:00Z"),
                    mk_snap(t0 + 2000, 0.86, rt="2026-12-23T06:00:00Z"),
                    # 12-hour sleep crossing TWO 5h windows -> wake at 14:00:00Z with reset_time 16:00:00Z
                    mk_snap(t0 + 43200, 0.98, rt="2026-12-23T16:00:00Z"),
                ]
                recs_cal = [
                    mk_rec(t0 + 650, 2000, "gemini-4-neon", 2.0, "mix-priced"),
                    mk_rec(t0 + 660, 2000, "gemini-4-unpriced-mock", None, "mix-unpriced"),
                    mk_rec(t0 + 1350, 2000, "gemini-4-neon", 20.0, "clean-priced"),
                ]
                r_cal = module.build_reconciliation(recs_cal, snaps_cal, [], None, "mac-local", "MacBook", settle_sec=300)
                s_cal = r_cal["series"][0]
                # avg_cost_per_pct MUST be $10.0/1% (NOT diluted by the mixed unpriced episode!)
                self.assertAlmostEqual(s_cal["avg_cost_per_pct"], 10.0, places=2)
                mixed_ep = next(ep for ep in s_cal["episodes"] if ep["requests"] == 2)
                self.assertIsNone(mixed_ep["cost_per_pct"])
                rst_ep = next(ep for ep in s_cal["episodes"] if ep["kind"] == "reset")
                expected_win_start = datetime(2026, 12, 23, 11, 0, 0, tzinfo=timezone.utc).timestamp()
                self.assertAlmostEqual(rst_ep["end_ts"], expected_win_start, places=1)

                # 7. [P2-B1] query_report(include_reconcile=False) omits reconcile while keeping devices/drive_sync/quota
                store = module.UsageStore(async_save=False)
                rep_no_rec = store.query_report("7d", "all", include_reconcile=False)
                self.assertTrue(rep_no_rec["reconciliation"].get("omitted"))
                self.assertEqual(rep_no_rec["reconciliation"]["series"], [])
                self.assertIn("devices", rep_no_rec)
                self.assertIn("drive_sync", rep_no_rec)
                self.assertIn("quota", rep_no_rec)

                # 8. [P2-B4] fetch_server_quota always strips GEMINI_API_KEY + symlinked agy.native
                os.environ["GEMINI_API_KEY"] = "secret-test-key"
                bin_dir = root / "bin"
                bin_dir.mkdir()
                fake_agy = bin_dir / "agy"
                fake_agy.write_text(
                    "#!/bin/sh\n"
                    'if [ -n "$GEMINI_API_KEY" ]; then echo "error: usage is not available with a Gemini API key" >&2; exit 1; fi\n'
                    'echo \'{"status":"SUCCESS","command":{"data":{"groups":[{"name":"Gemini Models","buckets":[{"id":"g5h","window":"5h","remaining_fraction":0.95,"reset_time":"2026-12-23T06:00:00Z"}]}]}}}\'\n',
                    encoding="utf-8",
                )
                fake_agy.chmod(0o755)
                os.environ["ANTIGRAVITY_AGY_BIN"] = str(fake_agy)
                q_res = module.fetch_server_quota(force=True)
                self.assertEqual(q_res["status"], "ok")

                # Symlinked agy -> wrapper next to real agy.native
                real_dir = root / "real_bin"
                real_dir.mkdir()
                (real_dir / "agy.native").write_text("#!/bin/sh\necho ok\n", encoding="utf-8")
                (real_dir / "agy.native").chmod(0o755)
                real_wrap = real_dir / "agy"
                real_wrap.write_text("#!/bin/sh\necho wrap\n", encoding="utf-8")
                real_wrap.chmod(0o755)
                link_agy = bin_dir / "agy_link"
                link_agy.symlink_to(real_wrap)
                sib = module._find_native_agy_sibling(str(link_agy))
                self.assertIsNotNone(sib)
                self.assertEqual(Path(sib).resolve(), (real_dir / "agy.native").resolve())

                # 9. [P2-B5, P2-B6, P2-B7, P2-B8] Drive sync interval=0, error classification, no timeout retry, Go null & corrupt JSON
                gdrive_log = root / "gd_calls.log"
                gdrive_mode = root / "gd_mode.txt"
                fake_gd = bin_dir / "gdrive"
                fake_gd.write_text(
                    "#!/usr/bin/env python3\n"
                    "import os, sys, time\n"
                    f"with open({str(gdrive_log)!r}, 'a') as f: f.write(' '.join(sys.argv[1:]) + '\\n')\n"
                    f"mode = open({str(gdrive_mode)!r}).read().strip()\n"
                    "if mode == 'sleep':\n"
                    "  time.sleep(5)\n"
                    "elif mode == 'null_ls':\n"
                    "  if 'search' in sys.argv: print('[{\"id\":\"fid-1\",\"name\":\"AntigravityGeminiUsage\"}]')\n"
                    "  elif 'ls' in sys.argv: print('null')\n"
                    "  elif 'upload' in sys.argv or 'update' in sys.argv: print('{\"id\":\"u1\"}')\n"
                    "  else: print('{}')\n"
                    "elif mode == 'corrupt_ls':\n"
                    "  if 'search' in sys.argv: print('[{\"id\":\"fid-1\",\"name\":\"AntigravityGeminiUsage\"}]')\n"
                    "  elif 'ls' in sys.argv: print('{not-valid-json')\n"
                    "  else: print('{}')\n",
                    encoding="utf-8",
                )
                fake_gd.chmod(0o755)
                os.environ["ANTIGRAVITY_GDRIVE_BIN"] = str(fake_gd)

                # 9a. [P2-B5] drive_sync_interval_sec=0 skips non-forced sync without invoking gdrive
                module.save_ui_settings({"drive_sync_enabled": True, "drive_sync_interval_sec": 0})
                gdrive_mode.write_text("null_ls", encoding="utf-8")
                module.sync_google_drive(force=False)
                self.assertFalse(gdrive_log.exists())

                # 9b. [P2-B6] _classify_gdrive_error regex context + 5xx -> network_transient
                self.assertEqual(
                    module._classify_gdrive_error("", 'Get "https://www.googleapis.com/drive/v3/files/1Z429abc401def": EOF', 1)[0],
                    "network_transient",
                )
                self.assertEqual(
                    module._classify_gdrive_error("", "googleapi: Error 503: Service Unavailable, backendError", 1)[0],
                    "network_transient",
                )
                self.assertEqual(
                    module._classify_gdrive_error("", "googleapi: Error 429: Rate Limit Exceeded", 1)[0],
                    "rate_limited",
                )
                self.assertEqual(
                    module._classify_gdrive_error("", "Error 401: invalid_grant", 1)[0],
                    "auth_required",
                )

                # 9c. [P2-B7] _run_gdrive does NOT retry TimeoutExpired (only 1 call)
                sleep_gd = bin_dir / "gdrive_sleep"
                sleep_log = root / "gd_sleep.log"
                sleep_gd.write_text(
                    f"#!/bin/sh\nprintf '%s\\n' \"$*\" >> {str(sleep_log)!r}\nsleep 5\n",
                    encoding="utf-8",
                )
                sleep_gd.chmod(0o755)
                sleep_calls = [0]
                rc_to, _out, _err_to = module._run_gdrive(str(sleep_gd), ["readonly", "ls"], timeout=2, call_counter=sleep_calls)
                self.assertEqual(rc_to, 124)
                self.assertEqual(sleep_calls[0], 1)
                self.assertEqual(len(sleep_log.read_text(encoding="utf-8").splitlines()), 1)

                # 9d. [P2-B8] Go "null" ls succeeds in 1 ls call; corrupt rc=0 JSON preserves sync-peers/!
                gdrive_mode.write_text("null_ls", encoding="utf-8")
                res_null = module.sync_google_drive(force=True)
                self.assertEqual(res_null["status"], "ok")
                ls_calls = [ln for ln in gdrive_log.read_text(encoding="utf-8").splitlines() if " ls " in f" {ln} "]
                self.assertEqual(len(ls_calls), 1)

                # Seed a peer file, then simulate corrupt ls -> must NOT wipe peer file!
                peers_dir = cache_dir / "sync-peers"
                peers_dir.mkdir(parents=True, exist_ok=True)
                sentinel_peer = peers_dir / "device_peer99.json"
                sentinel_peer.write_text('{"device_id":"peer99"}', encoding="utf-8")
                gdrive_mode.write_text("corrupt_ls", encoding="utf-8")
                res_corrupt = module.sync_google_drive(force=True)
                self.assertEqual(res_corrupt["status"], "error")
                self.assertEqual(res_corrupt["reason"], "ls_parse_error")
                self.assertTrue(sentinel_peer.exists())

                # 10. [P3-B1..B3] Misc backend utilities & >300-pt cost_curve orphan pruning at reset
                self.assertEqual(module.number(float("inf")), 0)
                self.assertEqual(module.number(float("nan")), 0)
                self.assertEqual(
                    module._extract_json_object('Warning: old client\n{\n  "ok": true\n}\n'),
                    {"ok": True},
                )
                # Build >300 points so cost_curve clips old window while leaving 0-point or >=2-point segments only
                many_snaps = [mk_snap(t0 + i * 30, max(0.5, 0.99 - i * 0.001), rt="2026-12-23T06:00:00Z") for i in range(305)]
                many_snaps.append(mk_snap(t0 + 305 * 30, 1.0, rt="2026-12-23T11:00:00Z"))
                many_snaps.append(mk_snap(t0 + 306 * 30, 0.99, rt="2026-12-23T11:00:00Z"))
                many_recs = [mk_rec(t0 + i * 30 + 10, 1000, "gemini-4-neon", 0.5, f"cc-{i}") for i in range(306)]
                r_many = module.build_reconciliation(many_recs, many_snaps, [], None, "mac-local", "MacBook", settle_sec=300)
                cc = r_many["series"][0]["cost_curve"]
                self.assertTrue(all(len(seg) >= 2 for seg in cc), f"Orphan 1-pt segment found in cost_curve: {[len(s) for s in cc]}")
            finally:
                module.DRIVE_SYNC_NETWORK_RETRY_DELAYS = orig_retry_delays
                module._QUOTA_MEM_CACHE = (None, None)
                module._QUOTA_HISTORY_MEM_CACHE = (None, [])
                module._DRIVE_SYNC_STATE_CACHE = (None, None)
                module._SETTINGS_CACHE = (None, dict(module.DEFAULT_UI_SETTINGS))
                for k, old in old_env.items():
                    if old is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = old

    def test_round6_mcp_magpie_and_ui_integrity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env = dict(os.environ)
            env["HOME"] = str(root / "home")
            env["ANTIGRAVITY_USAGE_CACHE_DIR"] = str(root / "cache")
            env["ANTIGRAVITY_USAGE_SETTINGS_PATH"] = str(root / "settings.json")
            env["ANTIGRAVITY_DATA_ROOT"] = str(root / "data")
            env["ANTIGRAVITY_BRAIN_ROOT"] = str(root / "data" / "brain")
            (root / "data" / "brain").mkdir(parents=True)

            # 1. [P1-M1] MCP server exits cleanly when stdin closes immediately during warmup
            proc = subprocess.Popen(
                ["node", str(MCP_SCRIPT)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=env,
            )
            proc.stdin.close()
            try:
                rc = proc.wait(timeout=8)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
                if proc.stdout is not None:
                    proc.stdout.close()
                if proc.stderr is not None:
                    proc.stderr.close()
            self.assertEqual(rc, 0)

            # 2. [P1-M3, P1-M4, P2-M1, P2-M3] Magpie HTTP 413, EADDRINUSE zero-leak, lazy reconcile, restartability
            magpie_check_js = """
import assert from "node:assert/strict";
import http from "node:http";
import { startServer } from "./magpie/service.mjs";
import plugin from "./magpie/index.mjs";

const blocker = http.createServer((_req, res) => res.end("busy"));
await new Promise((resolve) => blocker.listen(0, "127.0.0.1", resolve));
const busyPort = blocker.address().port;

const exitBefore = process.listenerCount("exit");
let bindErr = null;
try {
  await startServer({ host: "127.0.0.1", port: busyPort });
} catch (err) {
  bindErr = err;
}
assert.ok(bindErr && bindErr.code === "EADDRINUSE", "Expected EADDRINUSE");
assert.equal(process.listenerCount("exit"), exitBefore, "Must not leak process exit listeners on EADDRINUSE");
await new Promise((resolve) => blocker.close(resolve));

// Start live server and verify lazy reconcile, cache invalidation, and clean HTTP 413 JSON
const srv = await startServer({ host: "127.0.0.1", port: 0 });
try {
  const port = srv.port;
  const tok = { "X-Page-Token": srv.pageToken };
  const rDefault = await fetch(`http://127.0.0.1:${port}/api/data?period=7d`, { headers: tok });
  assert.equal(rDefault.status, 200);
  const dDefault = await rDefault.json();
  assert.equal(dDefault.reconciliation?.omitted, true, "Default /api/data must omit heavy reconciliation");

  const rRecon = await fetch(`http://127.0.0.1:${port}/api/data?period=7d&reconcile=1`, { headers: tok });
  assert.equal(rRecon.status, 200);
  const dRecon = await rRecon.json();
  assert.ok(!dRecon.reconciliation?.omitted, "/api/data?reconcile=1 must include reconciliation");

  // Oversized POST body (> 8 KB) MUST return clean HTTP 413 JSON without ECONNRESET
  const hugePayload = JSON.stringify({ device_name: "A".repeat(12000) });
  const r413 = await fetch(`http://127.0.0.1:${port}/api/settings`, {
    method: "POST",
    headers: { ...tok, "Content-Type": "application/json", "X-Magpie-Plugin": "antigravity-gemini-usage" },
    body: hugePayload,
  });
  assert.equal(r413.status, 413);
  const b413 = await r413.json();
  assert.match(String(b413.error || ""), /too large/i);
} finally {
  await srv.stop();
}

// [P2-M3] magpie/index.mjs plugin.server() supports stop() followed by clean restart on a new port
const getFreePort = async () => {
  const s = http.createServer();
  await new Promise((resolve) => s.listen(0, "127.0.0.1", resolve));
  const p = s.address().port;
  await new Promise((resolve) => s.close(resolve));
  return p;
};
const p1 = await getFreePort();
const first = await plugin.server({}, { port: p1 });
assert.equal(first.port, p1);
await first.stop();
const p2 = await getFreePort();
const second = await plugin.server({}, { port: p2 });
assert.equal(second.port, p2);
assert.notEqual(second, first);
await second.stop();
console.log("MAGPIE_R6_OK");
"""
            res = subprocess.run(
                ["node", "--input-type=module", "-e", magpie_check_js],
                cwd=str(ROOT),
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(res.returncode, 0, f"Magpie R6 checks failed:\\nSTDOUT:\\n{res.stdout}\\nSTDERR:\\n{res.stderr}")
            self.assertIn("MAGPIE_R6_OK", res.stdout)

            # 3. [P1-F1, P3-F1] Static guard on ui/dashboard.css & ui/dashboard.js
            css_text = (ROOT / "ui" / "dashboard.css").read_text(encoding="utf-8")
            for line in css_text.splitlines():
                if 'data-theme="dark"' in line:
                    self.assertIn(':root[data-theme="dark"]', line, f"Non-root dark theme override found: {line}")
            js_text = (ROOT / "ui" / "dashboard.js").read_text(encoding="utf-8")
            self.assertNotIn("MODEL_ELEMENT_OVERRIDES", js_text)
            self.assertNotIn("formatQuotaResetShort", js_text)
            self.assertIn("setPointerCapture", js_text)
            self.assertIn("isDarkActive", js_text)
            for sub in ("display", "sync", "traffic", "charts", "about"):
                self.assertIn(f'data-settings-subtab="{sub}"', js_text)

    def test_drive_sync_traffic_analytics_and_legacy_bootstrap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache_dir = root / "cache"
            settings_file = root / "settings.json"
            fake_home = root / "home"
            brain_dir = root / "data" / "brain" / "conv-tf" / ".system_generated" / "logs"
            brain_dir.mkdir(parents=True)
            fake_home.mkdir()
            drive_store = root / "fake_drive"
            drive_store.mkdir()
            drive_mode = root / "drive_mode.txt"
            drive_mode.write_text("ok", encoding="utf-8")

            old_env = {
                k: os.environ.get(k)
                for k in (
                    "HOME",
                    "ANTIGRAVITY_USAGE_CACHE_DIR",
                    "ANTIGRAVITY_USAGE_SETTINGS_PATH",
                    "ANTIGRAVITY_DATA_ROOT",
                    "ANTIGRAVITY_BRAIN_ROOT",
                    "ANTIGRAVITY_GDRIVE_BIN",
                    "ANTIGRAVITY_GDRIVE_NO_RETRY",
                    "ANTIGRAVITY_DEVICE_ID",
                    "ANTIGRAVITY_DEVICE_NAME",
                )
            }
            try:
                os.environ["HOME"] = str(fake_home)
                os.environ["ANTIGRAVITY_USAGE_CACHE_DIR"] = str(cache_dir)
                os.environ["ANTIGRAVITY_USAGE_SETTINGS_PATH"] = str(settings_file)
                os.environ["ANTIGRAVITY_DATA_ROOT"] = str(root / "data")
                os.environ["ANTIGRAVITY_BRAIN_ROOT"] = str(root / "data" / "brain")
                os.environ["ANTIGRAVITY_GDRIVE_NO_RETRY"] = "1"
                os.environ["ANTIGRAVITY_DEVICE_ID"] = "mac-tf"
                os.environ["ANTIGRAVITY_DEVICE_NAME"] = "Mac-TF"
                module._DRIVE_SYNC_STATE_CACHE = (None, None)
                module._DRIVE_TRAFFIC_MEM_CACHE = (None, [])
                module._QUOTA_HISTORY_MEM_CACHE = (None, [])
                module._SETTINGS_CACHE = (None, dict(module.DEFAULT_UI_SETTINGS))

                # Seed 10 local calls across 1 conversation anchored inside current UTC day (safe at UTC midnight!)
                now_utc_tf = datetime.now(timezone.utc)
                utc_day_start_tf = now_utc_tf.replace(hour=0, minute=0, second=0, microsecond=0)
                span_sec_tf = min(1200.0, max(10.0, (now_utc_tf - utc_day_start_tf).total_seconds() - 2.0))
                now_dt = now_utc_tf.astimezone()
                lines = []
                for idx in range(10):
                    offset_s = span_sec_tf * (10 - idx) / 10.0
                    t_call = max(utc_day_start_tf, now_utc_tf - timedelta(seconds=offset_s)).astimezone()
                    lines.append(json.dumps({
                        "step_index": idx + 1,
                        "source": "MODEL",
                        "created_at": t_call.isoformat(timespec="seconds"),
                        "completed_at": (t_call + timedelta(seconds=1)).isoformat(timespec="seconds"),
                        "model": "gemini-4-neon-high",
                        "input_tokens": 1200 + idx * 50,
                        "output_tokens": 300 + idx * 10,
                        "cache_read_tokens": 50000 + idx * 1000,
                    }))
                (brain_dir / "transcript_full.jsonl").write_text("\n".join(lines), encoding="utf-8")

                # Seed 1 quota snapshot so quota shard is also generated
                module.record_quota_snapshot(
                    {
                        "status": "ok",
                        "fetched_at": time.time() - 60,
                        "fetched_at_iso": (now_dt - timedelta(minutes=1)).isoformat(timespec="seconds"),
                        "groups": [{
                            "name": "Gemini Models",
                            "short_name": "Gemini",
                            "buckets": [{"id": "g5h", "window": "5h", "remaining_fraction": 0.92, "reset_time": "2026-12-23T12:00:00Z"}],
                        }],
                    },
                    device_id="mac-tf",
                    device_name="Mac-TF",
                )

                # Stateful fake gdrive CLI with peer seeding & partial-failure mode
                fake_gd = root / "fake_gdrive.py"
                fake_gd.write_text(
                    "#!/usr/bin/env python3\n"
                    "import json, shutil, sys\n"
                    "from pathlib import Path\n"
                    f"store = Path({str(drive_store)!r})\n"
                    f"mode = Path({str(drive_mode)!r}).read_text().strip()\n"
                    "meta_p = store / 'meta.json'; blobs = store / 'blobs'; blobs.mkdir(exist_ok=True)\n"
                    "meta = json.loads(meta_p.read_text()) if meta_p.exists() else {'seq': 0, 'items': {}, 'up_seen': 0}\n"
                    "def save(): meta_p.write_text(json.dumps(meta))\n"
                    "def nid(): meta['seq'] += 1; return f'fid_{meta[\"seq\"]}'\n"
                    "args = sys.argv[1:]\n"
                    "if args[:2] == ['readonly', 'search']:\n"
                    "  name = args[args.index('--name-exact') + 1]\n"
                    "  res = [it for it in meta['items'].values() if it['name'] == name and it['mimeType'] == 'application/vnd.google-apps.folder']\n"
                    "  print(json.dumps(res)); sys.exit(0)\n"
                    "if args[:2] == ['mutate', 'mkdir']:\n"
                    "  fid = nid(); it = {'id': fid, 'name': args[2], 'mimeType': 'application/vnd.google-apps.folder', 'modifiedTime': '2026-12-23T00:00:00Z'}\n"
                    "  meta['items'][fid] = it; save(); print(json.dumps(it)); sys.exit(0)\n"
                    "if args[:2] == ['readonly', 'ls']:\n"
                    "  parent = args[2]\n"
                    "  res = [it for it in meta['items'].values() if it.get('parent') == parent]\n"
                    "  print(json.dumps(res)); sys.exit(0)\n"
                    "if args[:2] in (['mutate', 'upload'], ['mutate', 'update']):\n"
                    "  if mode == 'fail_second_upload':\n"
                    "    meta['up_seen'] = meta.get('up_seen', 0) + 1; save()\n"
                    "    if meta['up_seen'] >= 2:\n"
                    "      sys.stderr.write('googleapi: Error 503: Service Unavailable'); sys.exit(1)\n"
                    "  if args[1] == 'upload':\n"
                    "    src = Path(args[2]); parent = args[args.index('--parent') + 1]; fid = nid()\n"
                    "    shutil.copyfile(src, blobs / fid)\n"
                    "    it = {'id': fid, 'name': src.name, 'mimeType': 'application/octet-stream', 'parent': parent, 'modifiedTime': '2026-12-23T00:01:00Z'}\n"
                    "    meta['items'][fid] = it; save(); print(json.dumps(it)); sys.exit(0)\n"
                    "  else:\n"
                    "    fid = args[2]; shutil.copyfile(Path(args[3]), blobs / fid)\n"
                    "    meta['items'][fid]['modifiedTime'] = '2026-12-23T00:02:00Z'; save()\n"
                    "    print(json.dumps(meta['items'][fid])); sys.exit(0)\n"
                    "if args[:2] == ['readonly', 'download']:\n"
                    "  shutil.copyfile(blobs / args[2], Path(args[args.index('--out') + 1])); sys.exit(0)\n"
                    "sys.exit(2)\n",
                    encoding="utf-8",
                )
                fake_gd.chmod(0o755)
                os.environ["ANTIGRAVITY_GDRIVE_BIN"] = str(fake_gd)

                # 1. First sync: uploads usage + quota + manifest
                st1 = module.sync_google_drive(force=True, store=module.UsageStore(async_save=False))
                self.assertEqual(st1["status"], "ok")
                tf1 = st1["traffic"]
                self.assertFalse(tf1["seeded_from_last_sync"])
                self.assertEqual(tf1["totals"]["sync_runs"], 1)
                self.assertEqual(tf1["totals"]["ok_runs"], 1)
                self.assertEqual(tf1["totals"]["upload_files"], 3)
                self.assertGreater(tf1["totals"]["bytes_uploaded"], 0)
                self.assertGreater(tf1["totals"]["bytes_uploaded_raw"], tf1["totals"]["bytes_uploaded"])
                self.assertGreater(tf1["totals"]["compression_saved_pct"], 0)
                self.assertIsNotNone(tf1["totals"]["bytes_per_request"])
                self.assertGreater(tf1["totals"]["api_calls"], 0)
                self.assertEqual(len(tf1["local_shards"]), 3)
                self.assertEqual(len(tf1["daily"]), 30)
                self.assertEqual(tf1["windows"]["today"]["up_b"], tf1["totals"]["bytes_uploaded"])
                self.assertEqual(len(tf1["recent"]), 1)
                self.assertEqual(tf1["recent"][0]["trigger"], "manual")
                self.assertEqual(len(tf1["recent"][0]["files"]), 3)

                # Seed a peer device manifest in fake_drive before sync 2
                meta = json.loads((drive_store / "meta.json").read_text(encoding="utf-8"))
                peer_manifest = json.dumps({"device_id": "peer-win", "device_name": "Office-Win", "months": []}).encode("utf-8")
                (drive_store / "blobs" / "fid_peer_m").write_bytes(peer_manifest)
                meta["items"]["fid_peer_m"] = {
                    "id": "fid_peer_m",
                    "name": "device_peer-win.json",
                    "mimeType": "application/json",
                    "parent": st1["folder_id"],
                    "modifiedTime": "2026-12-23T00:05:00Z",
                }
                (drive_store / "meta.json").write_text(json.dumps(meta), encoding="utf-8")

                # 2. Second sync: 0 uploads (all 3 skipped via SHA-256!), 1 peer downloaded
                st2 = module.sync_google_drive(force=True, store=module.UsageStore(async_save=False))
                self.assertEqual(st2["status"], "ok")
                tf2 = st2["traffic"]
                self.assertEqual(tf2["totals"]["sync_runs"], 2)
                self.assertEqual(tf2["totals"]["skipped_upload_files"], 3)
                self.assertGreater(tf2["totals"]["bytes_skipped_upload"], 0)
                self.assertAlmostEqual(tf2["totals"]["dedup_skip_pct"], 50.0, places=1)
                self.assertEqual(tf2["totals"]["download_files"], 1)
                self.assertEqual(tf2["totals"]["bytes_downloaded"], len(peer_manifest))
                self.assertEqual(tf2["storage"]["peer_files_count"], 1)
                self.assertEqual(tf2["storage"]["peer_devices"][0]["device_name"], "Office-Win")

                # 3. Third sync: modify local transcript + quota AND fail on 2nd upload -> partial uploaded bytes MUST still be tracked!
                lines.append(json.dumps({
                    "step_index": 11,
                    "source": "MODEL",
                    "created_at": now_dt.isoformat(timespec="seconds"),
                    "completed_at": (now_dt + timedelta(seconds=2)).isoformat(timespec="seconds"),
                    "model": "gemini-4-neon-high",
                    "input_tokens": 2000,
                    "output_tokens": 500,
                    "cache_read_tokens": 60000,
                }))
                (brain_dir / "transcript_full.jsonl").write_text("\n".join(lines), encoding="utf-8")
                module.record_quota_snapshot(
                    {
                        "status": "ok",
                        "fetched_at": time.time(),
                        "fetched_at_iso": now_dt.isoformat(timespec="seconds"),
                        "groups": [{
                            "name": "Gemini Models",
                            "short_name": "Gemini",
                            "buckets": [{"id": "g5h", "window": "5h", "remaining_fraction": 0.90, "reset_time": "2026-12-23T12:00:00Z"}],
                        }],
                    },
                    device_id="mac-tf",
                    device_name="Mac-TF",
                )
                drive_mode.write_text("fail_second_upload", encoding="utf-8")
                prev_up_b = tf2["totals"]["bytes_uploaded"]
                st3 = module.sync_google_drive(force=True, store=module.UsageStore(async_save=False))
                self.assertEqual(st3["status"], "error")
                tf3 = st3["traffic"]
                self.assertEqual(tf3["totals"]["sync_runs"], 3)
                self.assertEqual(tf3["totals"]["failed_runs"], 1)
                self.assertGreater(tf3["totals"]["bytes_uploaded"], prev_up_b)
                self.assertEqual(tf3["recent"][0]["status"], "error")
                self.assertEqual(tf3["recent"][0]["up_n"], 1)

                # 4. Legacy bootstrap when drive-traffic.jsonl & traffic_totals are absent
                legacy_state = {
                    "version": 1,
                    "status": "ok",
                    "last_sync_at": time.time() - 120,
                    "last_sync_iso": now_dt.isoformat(timespec="seconds"),
                    "uploaded_hashes": {"usage_mac-tf_2026-12.jsonl.gz": "abc"},
                    "last_stats": {
                        "uploaded": 1,
                        "skipped_upload": 2,
                        "downloaded": 0,
                        "skipped_download": 1,
                        "bytes_uploaded": 51200,
                        "bytes_downloaded": 0,
                        "bytes_total_local": 81920,
                        "peers": 0,
                    },
                }
                (cache_dir / "drive-traffic.jsonl").unlink()
                module._DRIVE_TRAFFIC_MEM_CACHE = (None, [])
                tf_legacy = module.read_drive_traffic_summary(legacy_state)
                self.assertTrue(tf_legacy["seeded_from_last_sync"])
                self.assertEqual(tf_legacy["totals"]["bytes_uploaded"], 51200)
                self.assertEqual(tf_legacy["storage"]["local_cloud_bytes"], 81920)
                self.assertEqual(len(tf_legacy["local_shards"]), 1)
            finally:
                module._DRIVE_SYNC_STATE_CACHE = (None, None)
                module._DRIVE_TRAFFIC_MEM_CACHE = (None, [])
                module._QUOTA_HISTORY_MEM_CACHE = (None, [])
                module._SETTINGS_CACHE = (None, dict(module.DEFAULT_UI_SETTINGS))
                for k, old in old_env.items():
                    if old is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = old

    def test_round7_backend_daily_shards_traffic_and_reconcile_fixes(self) -> None:
        # 1. [P1-B8, P1-B9] gdrive error classification with whitespace stderr + JSON warning prefixes
        self.assertEqual(
            module._classify_gdrive_error("googleapi: Error 401: Invalid Credentials", "\n", 1)[0],
            "auth_required",
        )
        self.assertEqual(
            module._parse_gdrive_json_output('Warning: token refreshed\n{"id":"folder123","parents":["root"]}'),
            {"id": "folder123", "parents": ["root"]},
        )
        self.assertEqual(
            module._parse_gdrive_json_output('[WARN] notice\n[{"id":"f1"}]'),
            [{"id": "f1"}],
        )

        # 2. [P1-B6] CHECKPOINT and MODEL reusing step_index within 5s must NOT be merged as streaming duplicates
        with tempfile.TemporaryDirectory() as tmp_sm:
            sm_jf = Path(tmp_sm) / "sm.jsonl"
            sm_jf.write_text(
                "\n".join([
                    json.dumps({
                        "step_index": 5,
                        "source": "SYSTEM",
                        "type": "CHECKPOINT",
                        "created_at": "2026-12-23T02:00:00Z",
                        "input_tokens": 5000,
                        "output_tokens": 300,
                    }),
                    json.dumps({
                        "step_index": 5,
                        "source": "MODEL",
                        "created_at": "2026-12-23T02:00:02Z",
                        "model": "gemini-4-neon-high",
                        "input_tokens": 2000,
                        "output_tokens": 400,
                    }),
                ]),
                encoding="utf-8",
            )
            sm_recs, _ = module._parse_file_checked(sm_jf, "conv-sm", "Antigravity", "app")
            self.assertEqual(len(sm_recs), 2)

        # 3. [P3-B1] STALE_TMP_RE matches .drive-traffic-*.tmp
        self.assertIsNotNone(module.STALE_TMP_RE.match(".drive-traffic-1234.tmp"))

        # 4. [P2-A1, P2-A2, P1-B1, P1-B2, P1-B5, P1-B7, P2-B2, P2-B3, P2-B4, P2-B9, P3-B2, P3-B3]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache_dir = root / "cache"
            settings_file = root / "settings.json"
            fake_home = root / "home"
            brain_dir = root / "data" / "brain" / "conv-r7" / ".system_generated" / "logs"
            brain_dir.mkdir(parents=True)
            fake_home.mkdir()
            drive_store = root / "fake_drive"
            drive_store.mkdir()

            old_env = {
                k: os.environ.get(k)
                for k in (
                    "HOME",
                    "ANTIGRAVITY_USAGE_CACHE_DIR",
                    "ANTIGRAVITY_USAGE_SETTINGS_PATH",
                    "ANTIGRAVITY_DATA_ROOT",
                    "ANTIGRAVITY_BRAIN_ROOT",
                    "ANTIGRAVITY_GDRIVE_BIN",
                    "ANTIGRAVITY_GDRIVE_NO_RETRY",
                    "ANTIGRAVITY_DEVICE_ID",
                    "ANTIGRAVITY_DEVICE_NAME",
                )
            }
            try:
                os.environ["HOME"] = str(fake_home)
                os.environ["ANTIGRAVITY_USAGE_CACHE_DIR"] = str(cache_dir)
                os.environ["ANTIGRAVITY_USAGE_SETTINGS_PATH"] = str(settings_file)
                os.environ["ANTIGRAVITY_DATA_ROOT"] = str(root / "data")
                os.environ["ANTIGRAVITY_BRAIN_ROOT"] = str(root / "data" / "brain")
                os.environ["ANTIGRAVITY_GDRIVE_NO_RETRY"] = "1"
                os.environ["ANTIGRAVITY_DEVICE_ID"] = "mac-r7"
                os.environ["ANTIGRAVITY_DEVICE_NAME"] = "Mac-R7"
                module._DRIVE_SYNC_STATE_CACHE = (None, None)
                module._DRIVE_TRAFFIC_MEM_CACHE = (None, [])
                module._QUOTA_HISTORY_MEM_CACHE = (None, [])
                module._SETTINGS_CACHE = (None, dict(module.DEFAULT_UI_SETTINGS))
                module._GDRIVE_BIN_CACHE = (None, 0.0, (None, "missing"))
                module._PEER_DISK_STORAGE_CACHE = (None, (0, 0, []))

                # [P1-B5] BYOM CHECKPOINT must inherit sevenai/* instead of bare DB gemini-4-neon
                byom_jf = root / "byom_transcript.jsonl"
                byom_jf.write_text(
                    "\n".join([
                        json.dumps({
                            "step_index": 1,
                            "source": "MODEL",
                            "created_at": "2026-12-23T01:00:00Z",
                            "model": "sevenai/gemini-4-neon-high",
                            "input_tokens": 500,
                            "output_tokens": 100,
                        }),
                        json.dumps({
                            "step_index": 2,
                            "source": "SYSTEM",
                            "type": "CHECKPOINT",
                            "created_at": "2026-12-23T01:01:00Z",
                            "input_tokens": 4000,
                            "output_tokens": 400,
                        }),
                    ]),
                    encoding="utf-8",
                )
                with unittest.mock.patch.object(
                    module,
                    "_database_info_checked",
                    return_value=(
                        {
                            2: {
                                "time": module.parse_time("2026-12-23T01:01:00Z"),
                                "input": 4000,
                                "output": 400,
                                "cache_read": 0,
                                "model": "gemini-4-neon",
                                "duration_ms": 2000,
                                "ttft_ms": 500,
                            }
                        },
                        True,
                    ),
                ):
                    byom_recs, _ = module._parse_file_checked(byom_jf, "conv-byom", "Antigravity", "app")
                self.assertEqual(len(byom_recs), 2)
                self.assertTrue(byom_recs[1]["model"].startswith("sevenai/"), f"Unexpected BYOM checkpoint model: {byom_recs[1]['model']}")

                # [P2-A1] Active current UTC month shards by day (YYYY-MM-DD); historical month stays monthly (YYYY-MM)
                now_utc = datetime.now(timezone.utc)
                utc_day_start_r7 = now_utc.replace(hour=0, minute=0, second=0, microsecond=0)
                t_today_r7 = max(utc_day_start_r7, now_utc - timedelta(seconds=120))
                cur_ym = now_utc.strftime("%Y-%m")
                cur_day = now_utc.strftime("%Y-%m-%d")
                prev_month_dt = (now_utc.replace(day=1) - timedelta(days=5))
                prev_ym = prev_month_dt.strftime("%Y-%m")
                recs = [
                    {
                        "conversation": "c1", "step": 1, "ts": prev_month_dt.timestamp(),
                        "time": prev_month_dt.isoformat(), "day": prev_month_dt.strftime("%Y-%m-%d"),
                        "agent": "Antigravity", "kind": "app", "model": "gemini-4-neon", "raw_model": "gemini-4-neon-high",
                        "effort": "high", "input": 1000, "output": 200, "cache_read": 5000, "cache_write": 0,
                        "thinking_tokens": 0, "answer_tokens": 200, "ttft_ms": 1000, "duration_ms": 3000,
                        "speed": 100.0, "speed_e2e": False, "speed_kind": "decode", "cost": 0.01,
                    },
                    {
                        "conversation": "c2", "step": 1, "ts": t_today_r7.timestamp(),
                        "time": t_today_r7.isoformat(), "day": cur_day,
                        "agent": "Antigravity", "kind": "app", "model": "gemini-4-neon", "raw_model": "gemini-4-neon-high",
                        "effort": "high", "input": 1200, "output": 250, "cache_read": 6000, "cache_write": 0,
                        "thinking_tokens": 0, "answer_tokens": 250, "ttft_ms": 900, "duration_ms": 2800,
                        "speed": 130.0, "speed_e2e": False, "speed_kind": "decode", "cost": 0.012,
                    },
                ]
                arts, art_meta = module._build_local_sync_artifacts_detailed(recs, [], "mac-r7", "Mac-R7")
                self.assertIn(f"usage_mac-r7_{prev_ym}.jsonl.gz", arts)
                self.assertIn(f"usage_mac-r7_{cur_day}.jsonl.gz", arts)
                self.assertNotIn(f"usage_mac-r7_{cur_ym}.jsonl.gz", arts)
                self.assertIsNotNone(module.PEER_USAGE_FILE_RE.match(f"usage_mac-r7_{cur_day}.jsonl.gz"))
                self.assertIsNotNone(module.PEER_USAGE_FILE_RE.match(f"usage_mac-r7_{prev_ym}.jsonl.gz"))

                # Seed transcript + fake gdrive with a superseded monthly shard for cur_ym to verify trash cleanup
                (brain_dir / "transcript_full.jsonl").write_text(
                    json.dumps({
                        "step_index": 1,
                        "source": "MODEL",
                        "created_at": t_today_r7.isoformat(timespec="seconds"),
                        "completed_at": (t_today_r7 + timedelta(seconds=1)).isoformat(timespec="seconds"),
                        "model": "gemini-4-neon-high",
                        "input_tokens": 1200,
                        "output_tokens": 250,
                        "cache_read_tokens": 6000,
                    }),
                    encoding="utf-8",
                )
                fake_gd = root / "fake_gdrive_r7.py"
                fake_gd.write_text(
                    "#!/usr/bin/env python3\n"
                    "import json, shutil, sys\n"
                    "from pathlib import Path\n"
                    f"store = Path({str(drive_store)!r})\n"
                    "meta_p = store / 'meta.json'; blobs = store / 'blobs'; blobs.mkdir(exist_ok=True)\n"
                    "meta = json.loads(meta_p.read_text()) if meta_p.exists() else {'seq': 0, 'items': {}, 'trashed': []}\n"
                    "def save(): meta_p.write_text(json.dumps(meta))\n"
                    "def nid(): meta['seq'] += 1; return f'fid_{meta[\"seq\"]}'\n"
                    "args = sys.argv[1:]\n"
                    "if args[:2] == ['readonly', 'search']:\n"
                    "  name = args[args.index('--name-exact') + 1]\n"
                    "  res = [it for it in meta['items'].values() if it['name'] == name and it['mimeType'] == 'application/vnd.google-apps.folder']\n"
                    "  print(json.dumps(res)); sys.exit(0)\n"
                    "if args[:2] == ['mutate', 'mkdir']:\n"
                    "  fid = nid(); it = {'id': fid, 'name': args[2], 'mimeType': 'application/vnd.google-apps.folder', 'modifiedTime': '2026-12-23T00:00:00Z'}\n"
                    "  meta['items'][fid] = it; save(); print(json.dumps(it)); sys.exit(0)\n"
                    "if args[:2] == ['readonly', 'ls']:\n"
                    "  parent = args[2]\n"
                    "  res = [it for it in meta['items'].values() if it.get('parent') == parent]\n"
                    "  print(json.dumps(res)); sys.exit(0)\n"
                    "if args[:2] == ['mutate', 'trash']:\n"
                    "  fid = args[2]; meta.setdefault('trashed', []).append(fid); meta['items'].pop(fid, None); save()\n"
                    "  print(json.dumps({'id': fid, 'trashed': True})); sys.exit(0)\n"
                    "if args[:2] == ['mutate', 'upload']:\n"
                    "  src = Path(args[2]); parent = args[args.index('--parent') + 1]; fid = nid()\n"
                    "  shutil.copyfile(src, blobs / fid)\n"
                    "  it = {'id': fid, 'name': src.name, 'mimeType': 'application/octet-stream', 'parent': parent, 'modifiedTime': '2026-12-23T00:01:00Z'}\n"
                    "  meta['items'][fid] = it; save(); print(json.dumps(it)); sys.exit(0)\n"
                    "if args[:2] == ['mutate', 'update']:\n"
                    "  fid = args[2]; shutil.copyfile(Path(args[3]), blobs / fid)\n"
                    "  meta['items'][fid]['modifiedTime'] = '2026-12-23T00:02:00Z'; save()\n"
                    "  print(json.dumps(meta['items'][fid])); sys.exit(0)\n"
                    "if args[:2] == ['readonly', 'download']:\n"
                    "  shutil.copyfile(blobs / args[2], Path(args[args.index('--out') + 1])); sys.exit(0)\n"
                    "sys.exit(2)\n",
                    encoding="utf-8",
                )
                fake_gd.chmod(0o755)
                os.environ["ANTIGRAVITY_GDRIVE_BIN"] = str(fake_gd)

                # Pre-populate drive folder with old superseded monthly shard usage_mac-r7_<cur_ym>.jsonl.gz
                (drive_store / "blobs").mkdir(exist_ok=True)
                (drive_store / "blobs" / "fid_old_mo").write_bytes(b"old")
                (drive_store / "meta.json").write_text(json.dumps({
                    "seq": 10,
                    "trashed": [],
                    "items": {
                        "fid_dir": {"id": "fid_dir", "name": "AntigravityGeminiUsage", "mimeType": "application/vnd.google-apps.folder", "modifiedTime": "2026-12-23T00:00:00Z"},
                        "fid_old_mo": {"id": "fid_old_mo", "name": f"usage_mac-r7_{cur_ym}.jsonl.gz", "mimeType": "application/octet-stream", "parent": "fid_dir", "modifiedTime": "2026-12-23T00:00:01Z"},
                    },
                }), encoding="utf-8")

                # Pre-seed a legacy state WITHOUT traffic_totals to verify P1-B7 baseline survival
                cache_dir.mkdir(parents=True, exist_ok=True)
                module._write_drive_sync_state({
                    "version": 1,
                    "status": "error",
                    "folder_name": "AntigravityGeminiUsage",
                    "folder_id": "fid_dir",
                    "last_sync_at": time.time() - 600,
                    "uploaded_hashes": {f"usage_mac-r7_{cur_ym}.jsonl.gz": "stalehash", "usage_other_2025-01.jsonl.gz": "dead"},
                    "last_stats": {"uploaded": 1, "skipped_upload": 0, "bytes_uploaded": 40960, "bytes_total_local": 40960},
                })
                st_after = module.sync_google_drive(force=True, store=module.UsageStore(async_save=False))
                self.assertEqual(st_after["status"], "ok")
                # Superseded monthly shard trashed & stale uploaded_hashes pruned
                meta_after = json.loads((drive_store / "meta.json").read_text(encoding="utf-8"))
                self.assertIn("fid_old_mo", meta_after["trashed"])
                raw_st = module._read_raw_drive_sync_state() or {}
                self.assertNotIn("usage_other_2025-01.jsonl.gz", raw_st.get("uploaded_hashes", {}))
                # [P1-B7] Legacy 40960 baseline survived into traffic_totals (never regressed to 0!)
                self.assertGreaterEqual(st_after["traffic"]["totals"]["bytes_uploaded"], 40960)
                self.assertEqual(st_after["traffic"]["totals"]["failed_runs"], 0)

                # [P2-A2] Lazy traffic status omits daily/recent/local_shards while preserving totals
                brief_st = module.read_drive_sync_status(include_traffic=False)
                self.assertTrue(brief_st["traffic"]["omitted"])
                self.assertGreaterEqual(brief_st["traffic"]["totals"]["bytes_uploaded"], 40960)
                self.assertNotIn("daily", brief_st["traffic"])
                full_st = module.read_drive_sync_status(include_traffic=True)
                self.assertFalse(full_st["traffic"]["omitted"])
                self.assertIn("daily", full_st["traffic"])

                # [P1-B2] Corrupt line in drive-traffic.jsonl & corrupt peer v2 shard do not crash
                tf_path = module._drive_traffic_log_path()
                with tf_path.open("a", encoding="utf-8") as fh:
                    fh.write('{"ts":"not-a-number","up_b":"oops"}\n')
                    fh.write('{"ts":' + str(time.time() + 86400 * 5) + ',"day":"2099-01-01","up_b":999999,"dn_b":0,"status":"ok"}\n')
                module._DRIVE_TRAFFIC_MEM_CACHE = (None, [])
                tf_clean = module.read_drive_traffic_summary(raw_st)
                # [P2-B2] Future-dated event excluded from d7/d30
                self.assertLess(tf_clean["windows"]["d30"]["up_b"], 999999)
                # [P1-B7] Deleted state file reconstructs totals from drive-traffic.jsonl
                tf_recon = module.read_drive_traffic_summary({})
                self.assertGreater(tf_recon["totals"]["sync_runs"], 0)
                self.assertGreater(tf_recon["totals"]["bytes_uploaded"], 0)

                # Corrupt peer shard + own device_id in sync-peers/ excluded from peer storage ([P1-B2, P3-B3])
                pdir = module._sync_peers_dir()
                pdir.mkdir(parents=True, exist_ok=True)
                with gzip.open(pdir / "usage_peerbad_2026-12.jsonl.gz", "wb") as gz:
                    gz.write(json.dumps({"v": 2, "models": [], "convs": [{"t0": "bad"}]}).encode("utf-8"))
                (pdir / "device_mac-r7.json").write_text('{"device_id":"mac-r7","device_name":"Self"}', encoding="utf-8")
                module._PEER_DISK_STORAGE_CACHE = (None, (0, 0, []))
                peer_recs, _peer_snaps, _peer_devs = module._load_peer_sync_files("mac-r7")
                self.assertIsInstance(peer_recs, list)
                _pb, _pf, pdevs = module._scan_peer_disk_storage("mac-r7")
                self.assertFalse(any(d["device_id"] == "mac-r7" for d in pdevs))

                # [P2-B9] Manifest-only upload (raw == gz) falls back to local shard compression ratio
                tf_manifest_only = module.read_drive_traffic_summary(
                    {
                        "traffic_totals": {
                            "sync_runs": 1, "ok_runs": 1, "failed_runs": 0,
                            "bytes_uploaded": 260, "bytes_uploaded_raw": 260,
                            "upload_files": 1,
                        },
                        "local_shards": [
                            {"name": "usage_mac-r7_2026-12.jsonl.gz", "kind": "usage", "month": "2026-12", "gz_bytes": 1000, "raw_bytes": 5000, "items": 50},
                            {"name": "device_mac-r7.json", "kind": "manifest", "month": "", "gz_bytes": 260, "raw_bytes": 260, "items": 0},
                        ],
                    },
                    now_ts=time.time(),
                )
                self.assertGreater(tf_manifest_only["totals"]["compression_saved_pct"], 50.0)

                # [P2-B3] Folder rename & expired backoff force needs_sync=True
                module.save_ui_settings({"drive_sync_enabled": True, "drive_sync_folder": "RenamedFolder"})
                st_renamed = module.read_drive_sync_status(include_traffic=False)
                self.assertTrue(st_renamed["needs_sync"])
                self.assertEqual(st_renamed["folder_id"], "")

                # [P2-B4] Initial plateau records settle milestone & 900s poll + 300s settle does not stall
                module._QUOTA_HISTORY_MEM_CACHE = (None, [])
                if (cache_dir / "quota-history.jsonl").exists():
                    (cache_dir / "quota-history.jsonl").unlink()
                t0 = 1766400000.0
                q_snap = lambda ts_v: {
                    "status": "ok",
                    "fetched_at": ts_v,
                    "fetched_at_iso": datetime.fromtimestamp(ts_v, tz=timezone.utc).isoformat(),
                    "groups": [{"name": "Gemini Models", "short_name": "Gemini", "buckets": [{"id": "g5h", "window": "5h", "remaining_fraction": 0.90, "reset_time": "2026-12-23T12:00:00Z"}]}],
                }
                module.save_ui_settings({"quota_refresh_sec": 900, "reconcile_settle_sec": 300})
                self.assertTrue(module.record_quota_snapshot(q_snap(t0), device_id="mac-r7", device_name="Mac-R7"))
                self.assertTrue(module.record_quota_snapshot(q_snap(t0 + 900), device_id="mac-r7", device_name="Mac-R7"))

                # [P1-B3, P1-B4, P2-B5, P2-B6, P2-B7] Reconciliation edge cases
                # Slow-clock peer B (local ts 2h behind real time) must not wipe accurate peer A snapshots
                base_t = 1766440000.0
                mk_hsnap = lambda ts_v, did, dname, bk, gname, w, r, rt: {
                    "v": 1,
                    "ts": ts_v,
                    "iso": datetime.fromtimestamp(ts_v, tz=timezone.utc).isoformat(timespec="seconds"),
                    "device_id": did,
                    "device_name": dname,
                    "buckets": {bk: {"g": gname, "w": w, "r": r, "rt": rt}},
                }
                rt_a = datetime.fromtimestamp(base_t + 10800, tz=timezone.utc).isoformat(timespec="seconds")
                rt_b = datetime.fromtimestamp(base_t + 28800, tz=timezone.utc).isoformat(timespec="seconds")
                snaps_clock = [
                    mk_hsnap(base_t + 60, "slow-b", "SlowB", "gemini:5h", "Gemini", "5h", 0.95, rt_b),
                    mk_hsnap(base_t + 300, "fast-a", "FastA", "gemini:5h", "Gemini", "5h", 0.90, rt_a),
                    mk_hsnap(base_t + 900, "fast-a", "FastA", "gemini:5h", "Gemini", "5h", 0.85, rt_a),
                    # Even when FastA eventually enters the next window (rt_b), SlowB's premature stamp must be dropped!
                    mk_hsnap(base_t + 11100, "fast-a", "FastA", "gemini:5h", "Gemini", "5h", 0.99, rt_b),
                ]
                rec_clock = module.build_reconciliation([], snaps_clock, [], None, "fast-a", "FastA", settle_sec=300)
                self.assertTrue(rec_clock["series"])
                self.assertEqual(rec_clock["series"][0]["snapshot_count"], 3)

                # Multi-window sleep with clamped_start >= curr["ts"] must not attribute expired-window calls
                rt_old = datetime.fromtimestamp(base_t + 3600, tz=timezone.utc).isoformat(timespec="seconds")
                rt_new = datetime.fromtimestamp(base_t + 3600 + 36000, tz=timezone.utc).isoformat(timespec="seconds")  # 2 windows later
                snaps_sleep = [
                    mk_hsnap(base_t, "mac-r7", "Mac-R7", "gemini:5h", "Gemini", "5h", 0.90, rt_old),
                    mk_hsnap(base_t + 3600 + 36000 - 18000 - 10, "mac-r7", "Mac-R7", "gemini:5h", "Gemini", "5h", 0.95, rt_new),
                ]
                expired_call = [{
                    "conversation": "exp", "step": 1, "ts": base_t + 5000, "duration_ms": 1000,
                    "time": datetime.fromtimestamp(base_t + 5000, tz=timezone.utc),
                    "day": "2026-12-23", "model": "gemini-4-neon", "raw_model": "gemini-4-neon",
                    "input": 50000, "output": 5000, "cache_read": 0, "cache_write": 0, "cost": 50.0,
                    "device_id": "mac-r7", "device_name": "Mac-R7",
                }]
                rec_sleep = module.build_reconciliation(expired_call, snaps_sleep, [], None, "mac-r7", "Mac-R7", settle_sec=300)
                drops_sleep = [ep for ep in rec_sleep["series"][0]["episodes"] if ep["kind"] == "drop"]
                self.assertEqual(sum(ep["cost"] for ep in drops_sleep), 0.0)

                # [P2-B7] claude_gpt unpriced calibrated segment sets mode == "calibrated"
                rt_cg = datetime.fromtimestamp(base_t + 18000, tz=timezone.utc).isoformat(timespec="seconds")
                snaps_cg = [
                    mk_hsnap(base_t, "mac-r7", "Mac-R7", "claude_gpt:5h", "Claude / GPT", "5h", 0.95, rt_cg),
                    mk_hsnap(base_t + 1200, "mac-r7", "Mac-R7", "claude_gpt:5h", "Claude / GPT", "5h", 0.90, rt_cg),
                    mk_hsnap(base_t + 1600, "mac-r7", "Mac-R7", "claude_gpt:5h", "Claude / GPT", "5h", 0.90, rt_cg),
                ]
                calls_cg = [{
                    "conversation": "cg1", "step": 1, "ts": base_t + 400, "duration_ms": 1000,
                    "time": datetime.fromtimestamp(base_t + 400, tz=timezone.utc),
                    "day": "2026-12-23", "model": "claude-experimental-unpriced", "raw_model": "claude-experimental-unpriced",
                    "input": 10000, "output": 2000, "cache_read": 0, "cache_write": 0, "cost": None,
                    "device_id": "mac-r7", "device_name": "Mac-R7",
                }]
                rec_cg = module.build_reconciliation(calls_cg, snaps_cg, [], None, "mac-r7", "Mac-R7", settle_sec=300)
                self.assertEqual(rec_cg["series"][0]["calibration_summary"]["mode"], "calibrated")
            finally:
                module._DRIVE_SYNC_STATE_CACHE = (None, None)
                module._DRIVE_TRAFFIC_MEM_CACHE = (None, [])
                module._QUOTA_HISTORY_MEM_CACHE = (None, [])
                module._SETTINGS_CACHE = (None, dict(module.DEFAULT_UI_SETTINGS))
                module._GDRIVE_BIN_CACHE = (None, 0.0, (None, "missing"))
                module._PEER_DISK_STORAGE_CACHE = (None, (0, 0, []))
                for k, old in old_env.items():
                    if old is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = old

    def test_round7_mcp_magpie_and_ui_integrity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env = {
                **os.environ,
                "HOME": str(root / "home"),
                "ANTIGRAVITY_DATA_ROOT": str(root / "data"),
                "ANTIGRAVITY_BRAIN_ROOT": str(root / "data" / "brain"),
                "ANTIGRAVITY_USAGE_CACHE_DIR": str(root / "cache"),
                "ANTIGRAVITY_USAGE_SETTINGS_PATH": str(root / "settings.json"),
            }
            (root / "home").mkdir()
            (root / "data" / "brain").mkdir(parents=True)

            # 1. [P1-M1, P2-A2, P3-M1, P3-M5] Magpie restart race, stale stop(), IPv6 Origin, Host/Origin 403, lazy traffic, SSR escaping
            magpie_r7_js = r"""
import assert from "node:assert/strict";
import http from "node:http";
import { startServer } from "./magpie/service.mjs";

const getFreePort = async () => {
  const s = http.createServer();
  await new Promise((resolve) => s.listen(0, "127.0.0.1", resolve));
  const p = s.address().port;
  await new Promise((resolve) => s.close(resolve));
  return p;
};

const p1 = await getFreePort();
const s1 = await startServer({ port: p1 });
await s1.stop();
const p2 = await getFreePort();
const s2 = await startServer({ port: p2 });
// Calling stale s1.stop() twice AFTER s2 started must NOT kill s2!
await s1.stop();
await s1.stop();
try {
  const tok = { "X-Page-Token": s2.pageToken };
  // Default /api/data omits full traffic payload; ?traffic=1 includes it
  const d0 = await (await fetch(`http://127.0.0.1:${p2}/api/data?period=7d`, { headers: tok })).json();
  assert.equal(d0.drive_sync.traffic.omitted, true);
  const d1 = await (await fetch(`http://127.0.0.1:${p2}/api/data?period=7d&traffic=1`, { headers: tok })).json();
  assert.equal(d1.drive_sync.traffic.omitted, false);
  assert.ok(Array.isArray(d1.drive_sync.traffic.daily));

  // [P3-M1] IPv6 loopback Origin allowed on POST
  const okV6 = await fetch(`http://127.0.0.1:${p2}/api/settings`, {
    method: "POST",
    headers: {
      ...tok,
      "Content-Type": "application/json",
      "Origin": `http://[::1]:${p2}`,
      "X-Magpie-Plugin": "antigravity-gemini-usage",
    },
    body: JSON.stringify({ device_name: "</script>\u2028TestDev" }),
  });
  assert.equal(okV6.status, 200);

  // [P3-M5] SSR HTML escapes </script> and \u2028 inside __BOOT_DATA__
  // Prime the exact SSR cache key (ensurePageFit=1) so inline injection completes within 220ms budget
  await fetch(`http://127.0.0.1:${p2}/?period=7d`);
  const ssrHtml = await (await fetch(`http://127.0.0.1:${p2}/?period=7d`)).text();
  assert.ok(ssrHtml.includes("window.__BOOT_DATA__="), "Expected SSR __BOOT_DATA__ script");
  assert.ok(ssrHtml.includes("\\u003c/script\\u003e"), "Expected escaped </script> in SSR HTML");
  assert.ok(ssrHtml.includes("\\u2028TestDev"), "Expected escaped U+2028 line separator in SSR HTML");
  assert.ok(!ssrHtml.includes("</script>\u2028TestDev"), "Raw </script> leaked into SSR HTML");

  // [P3-M5] Evil Origin rejected with 403
  const badOrigin = await fetch(`http://127.0.0.1:${p2}/api/settings`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "Origin": "https://evil.example",
      "X-Magpie-Plugin": "antigravity-gemini-usage",
    },
    body: JSON.stringify({ lang: "en" }),
  });
  assert.equal(badOrigin.status, 403);

  // Evil Host rejected with 403 via raw http.request
  const badHostStatus = await new Promise((resolve, reject) => {
    const req = http.request({ host: "127.0.0.1", port: p2, path: "/api/health", headers: { Host: "evil.example", Connection: "close" } }, (res) => {
      res.resume();
      res.on("end", () => resolve(res.statusCode));
    });
    req.on("error", reject);
    req.end();
  });
  assert.equal(badHostStatus, 403);
} finally {
  await s2.stop();
}
console.log("MAGPIE_R7_OK");
"""
            res = subprocess.run(
                ["node", "--input-type=module", "-e", magpie_r7_js],
                cwd=str(ROOT),
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(res.returncode, 0, f"Magpie R7 check failed:\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}")
            self.assertIn("MAGPIE_R7_OK", res.stdout)

            # 2. [P1-M3] MCP process.stdout EPIPE exits cleanly (RC == 0, no uncaught exception)
            epipe_js = r"""
import { spawn } from "node:child_process";
const child = spawn("node", ["./scripts/gemini_usage_mcp.mjs"], { stdio: ["pipe", "pipe", "pipe"] });
let stderr = "";
child.stderr.on("data", (d) => { stderr += d.toString(); });
child.stdout.destroy();
child.stdin.write(JSON.stringify({ jsonrpc: "2.0", id: 1, method: "initialize", params: {} }) + "\n");
child.stdin.end();
const code = await new Promise((resolve) => child.on("close", resolve));
if (code !== 0 || /EPIPE|Unhandled/i.test(stderr)) {
  console.error("EPIPE_FAIL", code, stderr);
  process.exit(1);
}
console.log("MCP_EPIPE_OK");
"""
            res_ep = subprocess.run(
                ["node", "--input-type=module", "-e", epipe_js],
                cwd=str(ROOT),
                env=env,
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(res_ep.returncode, 0, f"MCP EPIPE test failed:\nSTDOUT:\n{res_ep.stdout}\nSTDERR:\n{res_ep.stderr}")
            self.assertIn("MCP_EPIPE_OK", res_ep.stdout)

            # 3. [P3-M5] Build artifact parity + [P1-F1, P2-F1] CSS/UI static invariants
            self.assertEqual(
                (ROOT / "skills" / "antigravity-local-usage" / "scripts" / "gemini_usage.py").read_bytes(),
                (ROOT / "magpie" / "scripts" / "gemini_usage.py").read_bytes(),
            )
            self.assertEqual(
                (ROOT / "ui" / "dashboard.css").read_bytes(),
                (ROOT / "magpie" / "static" / "style.css").read_bytes(),
            )
            css_text = (ROOT / "ui" / "dashboard.css").read_text(encoding="utf-8")
            self.assertIn("--text-subtle:", css_text)
            base_idx = css_text.index(".traffic-kpi-grid {\n  display: grid;")
            media_820_idx = css_text.index("grid-template-columns: repeat(2, minmax(0, 1fr));", base_idx)
            media_560_idx = css_text.index("grid-template-columns: 1fr;", media_820_idx)
            self.assertGreater(media_820_idx, base_idx)
            self.assertGreater(media_560_idx, media_820_idx)

    def test_round8_backend_sync_safety_reconcile_and_payload_convergence(self) -> None:
        import gzip

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_home = root / "home"
            cache_dir = root / "cache"
            settings_file = root / "settings.json"
            brain_dir = root / "data" / "brain" / "conv-r8" / ".system_generated" / "logs"
            brain_dir.mkdir(parents=True)
            fake_home.mkdir()
            drive_store = root / "fake_drive"
            drive_store.mkdir()
            mode_file = root / "drive_mode.txt"
            mode_file.write_text("ok", encoding="utf-8")

            env_keys = (
                "HOME",
                "ANTIGRAVITY_USAGE_CACHE_DIR",
                "ANTIGRAVITY_USAGE_SETTINGS_PATH",
                "ANTIGRAVITY_DATA_ROOT",
                "ANTIGRAVITY_BRAIN_ROOT",
                "ANTIGRAVITY_GDRIVE_BIN",
                "ANTIGRAVITY_GDRIVE_NO_RETRY",
                "ANTIGRAVITY_DEVICE_ID",
                "ANTIGRAVITY_DEVICE_NAME",
            )
            old_env = {k: os.environ.get(k) for k in env_keys}
            try:
                os.environ["HOME"] = str(fake_home)
                os.environ["ANTIGRAVITY_USAGE_CACHE_DIR"] = str(cache_dir)
                os.environ["ANTIGRAVITY_USAGE_SETTINGS_PATH"] = str(settings_file)
                os.environ["ANTIGRAVITY_DATA_ROOT"] = str(root / "data")
                os.environ["ANTIGRAVITY_BRAIN_ROOT"] = str(root / "data" / "brain")
                os.environ["ANTIGRAVITY_GDRIVE_NO_RETRY"] = "1"
                os.environ["ANTIGRAVITY_DEVICE_ID"] = "mac-r8"
                os.environ["ANTIGRAVITY_DEVICE_NAME"] = "Mac-R8"
                module._DRIVE_SYNC_STATE_CACHE = (None, None)
                module._DRIVE_TRAFFIC_MEM_CACHE = (None, [])
                module._QUOTA_HISTORY_MEM_CACHE = (None, [])
                module._SETTINGS_CACHE = (None, dict(module.DEFAULT_UI_SETTINGS))
                module._GDRIVE_BIN_CACHE = (None, 0.0, (None, "missing"))
                module._PEER_DISK_STORAGE_CACHE = (None, (0, 0, []))

                now_utc = datetime.now(timezone.utc)
                utc_day_start = now_utc.replace(hour=0, minute=0, second=0, microsecond=0)
                t_today = max(utc_day_start, now_utc - timedelta(seconds=90))
                cur_ym = now_utc.strftime("%Y-%m")
                (brain_dir / "transcript_full.jsonl").write_text(
                    json.dumps({
                        "step_index": 1,
                        "source": "MODEL",
                        "created_at": t_today.isoformat(timespec="seconds"),
                        "completed_at": (t_today + timedelta(seconds=1)).isoformat(timespec="seconds"),
                        "model": "gemini-4-neon-high",
                        "input_tokens": 1500,
                        "output_tokens": 300,
                        "cache_read_tokens": 8000,
                    }),
                    encoding="utf-8",
                )

                fake_gd = root / "fake_gdrive_r8.py"
                fake_gd.write_text(
                    "#!/usr/bin/env python3\n"
                    "import json, shutil, sys\n"
                    "from pathlib import Path\n"
                    f"store = Path({str(drive_store)!r})\n"
                    f"mode = Path({str(mode_file)!r}).read_text().strip()\n"
                    "meta_p = store / 'meta.json'; blobs = store / 'blobs'; blobs.mkdir(exist_ok=True)\n"
                    "meta = json.loads(meta_p.read_text()) if meta_p.exists() else {'seq': 0, 'items': {}, 'trashed': [], 'trash_calls': 0}\n"
                    "def save(): meta_p.write_text(json.dumps(meta))\n"
                    "def nid(): meta['seq'] += 1; return f'fid_{meta[\"seq\"]}'\n"
                    "args = sys.argv[1:]\n"
                    "if args[:2] == ['readonly', 'search']:\n"
                    "  name = args[args.index('--name-exact') + 1]\n"
                    "  res = [it for it in meta['items'].values() if it['name'] == name and it['mimeType'] == 'application/vnd.google-apps.folder']\n"
                    "  print(json.dumps(res)); sys.exit(0)\n"
                    "if args[:2] == ['readonly', 'ls']:\n"
                    "  if mode == 'ls_deadline':\n"
                    "    sys.stderr.write('Post \"https://www.googleapis.com\": context deadline exceeded\\n'); sys.exit(1)\n"
                    "  if mode == 'ls_404':\n"
                    "    sys.stderr.write('googleapi: Error 404: File not found: fid_dir, notFound\\n'); sys.exit(1)\n"
                    "  parent = args[2]\n"
                    "  res = [it for it in meta['items'].values() if it.get('parent') == parent]\n"
                    "  print(json.dumps(res)); sys.exit(0)\n"
                    "if args[:2] == ['mutate', 'trash']:\n"
                    "  meta['trash_calls'] = meta.get('trash_calls', 0) + 1; save()\n"
                    "  if mode == 'trash_429':\n"
                    "    sys.stderr.write('googleapi: Error 429: rateLimitExceeded\\n'); sys.exit(1)\n"
                    "  fid = args[2]; meta.setdefault('trashed', []).append(fid); meta['items'].pop(fid, None); save()\n"
                    "  print(json.dumps({'id': fid, 'trashed': True})); sys.exit(0)\n"
                    "if args[:2] == ['mutate', 'upload']:\n"
                    "  src = Path(args[2]); parent = args[args.index('--parent') + 1]; fid = nid()\n"
                    "  shutil.copyfile(src, blobs / fid)\n"
                    "  it = {'id': fid, 'name': src.name, 'mimeType': 'application/octet-stream', 'parent': parent, 'modifiedTime': '2026-12-23T00:01:00Z'}\n"
                    "  meta['items'][fid] = it; save(); print(json.dumps(it)); sys.exit(0)\n"
                    "if args[:2] == ['mutate', 'update']:\n"
                    "  fid = args[2]; shutil.copyfile(Path(args[3]), blobs / fid)\n"
                    "  meta['items'][fid]['modifiedTime'] = '2026-12-23T00:02:00Z'; save()\n"
                    "  print(json.dumps(meta['items'][fid])); sys.exit(0)\n"
                    "if args[:2] == ['readonly', 'download']:\n"
                    "  shutil.copyfile(blobs / args[2], Path(args[args.index('--out') + 1])); sys.exit(0)\n"
                    "sys.exit(2)\n",
                    encoding="utf-8",
                )
                fake_gd.chmod(0o755)
                os.environ["ANTIGRAVITY_GDRIVE_BIN"] = str(fake_gd)

                # [P1-B1, P1-B2] Seed historical archive NOT on local disk + superseded cur_ym + legacy peer without "shards"
                (drive_store / "blobs").mkdir(exist_ok=True)
                (drive_store / "blobs" / "fid_hist").write_bytes(b"hist")
                (drive_store / "blobs" / "fid_cur_mo").write_bytes(b"curmo")
                legacy_peer_bytes = json.dumps({"device_id": "peer-old", "device_name": "OldPeer", "months": [cur_ym]}).encode("utf-8")
                (drive_store / "blobs" / "fid_peer_old").write_bytes(legacy_peer_bytes)
                (drive_store / "meta.json").write_text(json.dumps({
                    "seq": 20, "trashed": [], "trash_calls": 0,
                    "items": {
                        "fid_dir": {"id": "fid_dir", "name": "AntigravityGeminiUsage", "mimeType": "application/vnd.google-apps.folder", "modifiedTime": "2026-12-23T00:00:00Z"},
                        "fid_hist": {"id": "fid_hist", "name": "usage_mac-r8_2025-10.jsonl.gz", "mimeType": "application/octet-stream", "parent": "fid_dir", "modifiedTime": "2025-11-01T00:00:00Z"},
                        "fid_cur_mo": {"id": "fid_cur_mo", "name": f"usage_mac-r8_{cur_ym}.jsonl.gz", "mimeType": "application/octet-stream", "parent": "fid_dir", "modifiedTime": "2026-12-23T00:00:01Z"},
                        "fid_peer_old": {"id": "fid_peer_old", "name": "device_peer-old.json", "mimeType": "application/json", "parent": "fid_dir", "modifiedTime": "2026-12-23T00:00:02Z"},
                    },
                }), encoding="utf-8")

                # Sync 1: downloads legacy peer manifest (detected after sync), keeps historical archive untouched
                st1 = module.sync_google_drive(force=True, store=module.UsageStore(async_save=False))
                self.assertEqual(st1["status"], "ok")
                meta1 = json.loads((drive_store / "meta.json").read_text(encoding="utf-8"))
                self.assertNotIn("fid_hist", meta1["trashed"], "Historical cloud archive missing locally must NEVER be trashed!")
                # Now peer-old is cached locally without "shards": re-seed fid_cur_mo and verify P1-B2 defers trashing it!
                meta1["items"]["fid_cur_mo"] = {"id": "fid_cur_mo", "name": f"usage_mac-r8_{cur_ym}.jsonl.gz", "mimeType": "application/octet-stream", "parent": "fid_dir", "modifiedTime": "2026-12-23T00:00:01Z"}
                meta1["trashed"] = []
                (drive_store / "meta.json").write_text(json.dumps(meta1), encoding="utf-8")
                st2 = module.sync_google_drive(force=True, store=module.UsageStore(async_save=False))
                self.assertEqual(st2["status"], "ok")
                meta2 = json.loads((drive_store / "meta.json").read_text(encoding="utf-8"))
                self.assertNotIn("fid_cur_mo", meta2["trashed"], "Current-month legacy shard must NOT be trashed while legacy peer exists!")
                self.assertIn("OldPeer", st2.get("legacy_peers", []))

                # Upgrade peer-old manifest to include "shards" -> now Step 3b attempts trash; test P1-B3 429 abort!
                upgraded_peer = json.dumps({"device_id": "peer-old", "device_name": "OldPeer", "shards": []}).encode("utf-8")
                (drive_store / "blobs" / "fid_peer_old").write_bytes(upgraded_peer)
                (module._sync_peers_dir() / "device_peer-old.json").write_bytes(upgraded_peer)
                mode_file.write_text("trash_429", encoding="utf-8")
                st_429 = module.sync_google_drive(force=True, store=module.UsageStore(async_save=False))
                self.assertEqual(st_429["status"], "rate_limited")
                self.assertGreater(st_429["backoff_until"], time.time())
                meta_429 = json.loads((drive_store / "meta.json").read_text(encoding="utf-8"))
                self.assertEqual(meta_429["trash_calls"], 1)

                # [P1-B4] Go `context deadline exceeded` on readonly ls preserves folder_id & uploaded_hashes!
                mode_file.write_text("ls_deadline", encoding="utf-8")
                st_net = module.sync_google_drive(force=True, store=module.UsageStore(async_save=False))
                self.assertEqual(st_net["status"], "error")
                self.assertEqual(st_net["reason"], "network_error")
                raw_after_net = module._read_raw_drive_sync_state() or {}
                self.assertEqual(raw_after_net.get("folder_id"), "fid_dir")
                self.assertTrue(raw_after_net.get("uploaded_hashes"))

                # Only explicit 404 clears cached folder_id!
                mode_file.write_text("ls_404", encoding="utf-8")
                st_404 = module.sync_google_drive(force=True, store=module.UsageStore(async_save=False))
                self.assertEqual(st_404["status"], "error")
                raw_after_404 = module._read_raw_drive_sync_state() or {}
                self.assertEqual(raw_after_404.get("folder_id"), "")

                # [P1-A1] _build_series bucketing > 4000 records preserves exact totals & rc sum
                base_s = 1766000000.0
                big_recs = []
                raw_tok_sum = 0
                raw_cost_sum = 0.0
                for idx in range(5000):
                    ts_v = base_s + idx * 60.0
                    m_name = "gemini-4-neon" if idx % 3 else "gemini-4-carbon"
                    inp_v = 1000 + (idx % 17) * 10
                    out_v = 200 + (idx % 11) * 5
                    cr_v = 5000
                    c_v = 0.012 if m_name == "gemini-4-neon" else 0.048
                    raw_tok_sum += inp_v + out_v + cr_v
                    raw_cost_sum += c_v
                    big_recs.append({
                        "ts": ts_v, "model": m_name, "input": inp_v, "output": out_v,
                        "cache_read": cr_v, "cache_write": 0, "cost": c_v,
                        "speed": 100.0, "speed_e2e": False, "ttft_ms": 800, "duration_ms": 2000,
                    })
                ser = module._build_series(big_recs, ["gemini-4-neon", "gemini-4-carbon"])
                self.assertTrue(ser.get("bucketed"))
                self.assertEqual(ser.get("raw_count"), 5000)
                self.assertLess(ser["count"], 3000)
                self.assertEqual(sum(ser["rc"]), 5000)
                self.assertEqual(sum(ser["tok"]), raw_tok_sum)
                self.assertAlmostEqual(sum(ser["cost"]) / 100_000.0, raw_cost_sum, places=2)

                # [P1-A1, P2-B1, P2-B2, P2-B3, P2-B4, P2-B5] Reconcile fixes
                b0 = 1766500000.0
                mk_s = lambda ts_v, did, dname, bk, gn, w, r, rt: {
                    "v": 1, "ts": ts_v,
                    "iso": datetime.fromtimestamp(ts_v, tz=timezone.utc).isoformat(timespec="seconds"),
                    "device_id": did, "device_name": dname,
                    "buckets": {bk: {"g": gn, "w": w, "r": r, "rt": rt}},
                }
                rt1 = datetime.fromtimestamp(b0 + 18000, tz=timezone.utc).isoformat(timespec="seconds")
                # Flat 100% claude_gpt series with 40 identical snapshots collapses interior points
                flat_snaps = [mk_s(b0 + i * 300, "mac-r8", "Mac-R8", "claude_gpt:5h", "Claude / GPT", "5h", 1.0, rt1) for i in range(40)]
                rec_flat = module.build_reconciliation([], flat_snaps, [], None, "mac-r8", "Mac-R8", settle_sec=300)
                self.assertLessEqual(len(rec_flat["series"][0]["points"]), 10)

                # Zero-call replica jitter blip (0.9983 -> 0.9956 -> 0.9983) followed by real drop (0.9983 -> 0.9970)
                snaps_jit = [
                    mk_s(b0, "mac-r8", "Mac-R8", "gemini:5h", "Gemini", "5h", 0.9983, rt1),
                    mk_s(b0 + 300, "mac-r8", "Mac-R8", "gemini:5h", "Gemini", "5h", 0.9956, rt1),
                    mk_s(b0 + 600, "mac-r8", "Mac-R8", "gemini:5h", "Gemini", "5h", 0.9983, rt1),
                    mk_s(b0 + 1500, "mac-r8", "Mac-R8", "gemini:5h", "Gemini", "5h", 0.9970, rt1),
                    mk_s(b0 + 2100, "mac-r8", "Mac-R8", "gemini:5h", "Gemini", "5h", 0.9970, rt1),
                ]
                calls_jit = [{
                    "conversation": "cj1", "step": 1, "ts": b0 + 900, "duration_ms": 1000,
                    "time": datetime.fromtimestamp(b0 + 900, tz=timezone.utc),
                    "day": "2026-12-23", "model": "gemini-4-neon", "raw_model": "gemini-4-neon",
                    "input": 20000, "output": 2000, "cache_read": 0, "cache_write": 0, "cost": 1.2,
                    "device_id": "mac-r8", "device_name": "Mac-R8",
                }]
                rec_jit = module.build_reconciliation(calls_jit, snaps_jit, [], None, "mac-r8", "Mac-R8", settle_sec=300, include_intervals=True)
                s_jit = rec_jit["series"][0]
                self.assertEqual(s_jit["unaccounted_count"], 0)
                self.assertEqual(s_jit["calibration_summary"]["unaccounted_count"], 0)
                drops_p1 = [iv for iv in s_jit["intervals"] if iv["kind"] == "drop"]
                self.assertEqual(len(drops_p1), 1)
                self.assertAlmostEqual(drops_p1[0]["drop_pct"], 0.13, places=2)
                for ep in s_jit["episodes"]:
                    for sub in ep.get("sub_intervals", []):
                        self.assertGreater(sub["end_ts"], sub["start_ts"], "0-second sub_interval must not be emitted!")
                        self.assertNotEqual(sub.get("status"), "unaccounted")

                # [P2-B4] Slow-clock peer outlier at the TAIL of raw_pts is dropped
                rt_bad = datetime.fromtimestamp(b0 + 36000, tz=timezone.utc).isoformat(timespec="seconds")
                snaps_tail_bad = [
                    mk_s(b0, "fast-a", "FastA", "gemini:5h", "Gemini", "5h", 0.95, rt1),
                    mk_s(b0 + 600, "fast-a", "FastA", "gemini:5h", "Gemini", "5h", 0.90, rt1),
                    mk_s(b0 + 700, "slow-b", "SlowB", "gemini:5h", "Gemini", "5h", 0.98, rt_bad),
                ]
                rec_tail = module.build_reconciliation([], snaps_tail_bad, [], None, "fast-a", "FastA", settle_sec=300)
                self.assertEqual(rec_tail["series"][0]["snapshot_count"], 2)

                # [P2-B5] Multi-window sleep rounding tolerance captures call 45s before (curr_rt - 5h)
                rt_w0 = datetime.fromtimestamp(b0 + 3600, tz=timezone.utc).isoformat(timespec="seconds")
                rt_w2 = datetime.fromtimestamp(b0 + 3600 + 36000, tz=timezone.utc).isoformat(timespec="seconds")
                snaps_slp = [
                    mk_s(b0, "mac-r8", "Mac-R8", "gemini:5h", "Gemini", "5h", 0.85, rt_w0),
                    mk_s(b0 + 3600 + 18000 + 300, "mac-r8", "Mac-R8", "gemini:5h", "Gemini", "5h", 0.96, rt_w2),
                ]
                # Call finished 45s before nominal (rt_w2 - 18000 = b0 + 21600) due to server reset_time ceiling rounding
                slp_call_ts = (b0 + 3600 + 18000) - 45.0
                calls_slp = [{
                    "conversation": "slp1", "step": 1, "ts": slp_call_ts - 1.0, "duration_ms": 1000,
                    "time": datetime.fromtimestamp(slp_call_ts - 1.0, tz=timezone.utc),
                    "day": "2026-12-23", "model": "gemini-4-neon", "raw_model": "gemini-4-neon",
                    "input": 20000, "output": 2000, "cache_read": 0, "cache_write": 0, "cost": 2.0,
                    "device_id": "mac-r8", "device_name": "Mac-R8",
                }]
                rec_slp = module.build_reconciliation(calls_slp, snaps_slp, [], None, "mac-r8", "Mac-R8", settle_sec=300)
                self.assertEqual(rec_slp["series"][0]["calibration_summary"]["unaccounted_count"], 0)

                # [P2-B7] Manifest "shards" arbitrates overlapping YYYY-MM vs YYYY-MM-DD peer files
                pdir = module._sync_peers_dir()
                pdir.mkdir(parents=True, exist_ok=True)
                for f in list(pdir.iterdir()):
                    f.unlink()
                rec_old_mo = [{
                    "conversation": "p-conv", "step": 1, "ts": b0, "time": datetime.fromtimestamp(b0, tz=timezone.utc).isoformat(),
                    "day": "2026-12-23", "agent": "Antigravity", "kind": "app", "model": "gemini-4-neon", "raw_model": "gemini-4-neon",
                    "effort": "high", "input": 100, "output": 10, "cache_read": 0, "cache_write": 0,
                    "thinking_tokens": 0, "answer_tokens": 10, "ttft_ms": 100, "duration_ms": 200, "speed": 50.0, "speed_e2e": False, "cost": 0.001,
                }]
                rec_new_day = [{
                    **rec_old_mo[0], "ts": b0 + 2.0, "input": 5000, "cost": 0.05,
                }]
                (pdir / "usage_peer-x_2026-12.jsonl.gz").write_bytes(gzip.compress(module._encode_usage_shard_v2(rec_old_mo, "peer-x", "PeerX")))
                (pdir / "usage_peer-x_2026-12-23.jsonl.gz").write_bytes(gzip.compress(module._encode_usage_shard_v2(rec_new_day, "peer-x", "PeerX")))
                (pdir / "device_peer-x.json").write_text(json.dumps({"device_id": "peer-x", "device_name": "PeerX", "shards": ["usage_peer-x_2026-12-23.jsonl.gz"]}), encoding="utf-8")
                peer_recs, _, _ = module._load_peer_sync_files("mac-r8")
                self.assertEqual(len(peer_recs), 1)
                self.assertEqual(peer_recs[0]["input"], 5000)

                # [P2-B9] Continuous span_days_cal avoids -50% cliff at 24h01m
                t_ref = 1766600000.0
                tf_path = module._drive_traffic_log_path()
                tf_path.write_text(
                    json.dumps({"ts": t_ref - 86300, "day": datetime.fromtimestamp(t_ref - 86300).strftime("%Y-%m-%d"), "up_b": 10000, "dn_b": 0, "status": "ok"}) + "\n",
                    encoding="utf-8",
                )
                module._DRIVE_TRAFFIC_MEM_CACHE = (None, [])
                s_before = module.read_drive_traffic_summary({}, now_ts=t_ref)
                tf_path.write_text(
                    json.dumps({"ts": t_ref - 86500, "day": datetime.fromtimestamp(t_ref - 86500).strftime("%Y-%m-%d"), "up_b": 10000, "dn_b": 0, "status": "ok"}) + "\n",
                    encoding="utf-8",
                )
                module._DRIVE_TRAFFIC_MEM_CACHE = (None, [])
                s_after = module.read_drive_traffic_summary({}, now_ts=t_ref)
                ratio = s_after["windows"]["est_monthly_up_b"] / max(1, s_before["windows"]["est_monthly_up_b"])
                self.assertGreater(ratio, 0.95, f"Expected continuous monthly estimate across 24h boundary, got ratio={ratio}")

                # [P2-B10] _read_drive_traffic_brief reconstructs totals when state lacks traffic_totals
                brief = module._read_drive_traffic_brief({})
                self.assertEqual(brief["totals"]["bytes_uploaded"], 10000)

                # [P3-B3] NaN / Infinity in quota-history lines are rejected cleanly
                parsed_bad = module._parse_quota_history_lines([
                    '{"v":1,"ts":1766500000,"buckets":{"gemini:5h":{"g":"Gemini","w":"5h","r":NaN}}}',
                    '{"v":1,"ts":1766500000,"buckets":{"gemini:5h":{"g":"Gemini","w":"5h","r":Infinity}}}',
                ])
                self.assertEqual(parsed_bad, [])
            finally:
                module._DRIVE_SYNC_STATE_CACHE = (None, None)
                module._DRIVE_TRAFFIC_MEM_CACHE = (None, [])
                module._QUOTA_HISTORY_MEM_CACHE = (None, [])
                module._SETTINGS_CACHE = (None, dict(module.DEFAULT_UI_SETTINGS))
                module._GDRIVE_BIN_CACHE = (None, 0.0, (None, "missing"))
                module._PEER_DISK_STORAGE_CACHE = (None, (0, 0, []))
                for k, old in old_env.items():
                    if old is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = old

    def test_round8_mcp_magpie_boot_and_sync_hardening(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env = {
                **os.environ,
                "HOME": str(root / "home"),
                "ANTIGRAVITY_DATA_ROOT": str(root / "data"),
                "ANTIGRAVITY_BRAIN_ROOT": str(root / "data" / "brain"),
                "ANTIGRAVITY_USAGE_CACHE_DIR": str(root / "cache"),
                "ANTIGRAVITY_USAGE_SETTINGS_PATH": str(root / "settings.json"),
            }
            (root / "home").mkdir()
            (root / "data" / "brain").mkdir(parents=True)

            # 1. [P1-M1, P3-M1] magpie/index.mjs concurrent stop() + plugin.server() returns fresh healthy s2,
            #    and service.mjs enforces exact application/json MIME essence
            magpie_r8_js = r"""
import assert from "node:assert/strict";
import http from "node:http";
import plugin from "./magpie/index.mjs";

const getFreePort = async () => {
  const s = http.createServer();
  await new Promise((resolve) => s.listen(0, "127.0.0.1", resolve));
  const p = s.address().port;
  await new Promise((resolve) => s.close(resolve));
  return p;
};

const p1 = await getFreePort();
const s1 = await plugin.server(null, { port: p1 });
// Call s1.stop() WITHOUT awaiting and immediately request plugin.server()!
const stopP = s1.stop();
const p2 = await getFreePort();
const s2 = await plugin.server(null, { port: p2 });
await stopP;
assert.notEqual(s1, s2, "Concurrent stop() + server() must return a fresh server instance!");
try {
  const tok = { "X-Page-Token": s2.pageToken };
  const health = await fetch(`http://127.0.0.1:${s2.port}/api/health`);
  assert.equal(health.status, 200);
  // [P3-M1] Strict MIME essence check rejects text/plain; x=application/json with 415
  const badMime = await fetch(`http://127.0.0.1:${s2.port}/api/settings`, {
    method: "POST",
    headers: { ...tok, "Content-Type": "text/plain; x=application/json" },
    body: JSON.stringify({ lang: "en" }),
  });
  assert.equal(badMime.status, 415);
  const okMime = await fetch(`http://127.0.0.1:${s2.port}/api/settings`, {
    method: "POST",
    headers: { ...tok, "Content-Type": "application/json; charset=utf-8" },
    body: JSON.stringify({ lang: "en" }),
  });
  assert.equal(okMime.status, 200);
} finally {
  await s2.stop();
}
console.log("MAGPIE_R8_OK");
"""
            res = subprocess.run(
                ["node", "--input-type=module", "-e", magpie_r8_js],
                cwd=str(ROOT),
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(res.returncode, 0, f"Magpie R8 check failed:\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}")
            self.assertIn("MAGPIE_R8_OK", res.stdout)

            # 2. [P2-M2, P3-M5] boot.js handles sync throw in options.get() & rejects non-loopback service URL
            boot_js_test = r"""
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";

const src = fs.readFileSync("./magpie/page/boot.js", "utf8");
const runBoot = (magpieObj) => new Promise((resolve) => {
  const ctx = vm.createContext({
    URL,
    Promise,
    Number,
    String,
    setTimeout,
    navigator: { language: "en-US" },
    location: { href: "http://127.0.0.1:3498/boot.html", replace: (u) => resolve(u) },
    window: { magpie: magpieObj },
  });
  vm.runInContext(src, ctx);
});

const u1 = await runBoot({
  ready: Promise.resolve({ lang: "zh-CN", theme: "dark" }),
  options: { get() { throw new Error("sync boom"); } },
  service: "https://evil.example.com/phish",
});
assert.equal(u1, "http://127.0.0.1:3498/?lang=zh&theme=dark");

const u2 = await runBoot({
  ready: Promise.resolve({ lang: "en", theme: "light" }),
  options: { get: () => Promise.resolve({ port: 4567 }) },
  service: "http://localhost:4567/app/",
});
assert.equal(u2, "http://localhost:4567/app/?lang=en&theme=light");
console.log("BOOT_R8_OK");
"""
            res_boot = subprocess.run(
                ["node", "--input-type=module", "-e", boot_js_test],
                cwd=str(ROOT),
                env=env,
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(res_boot.returncode, 0, f"boot.js check failed:\nSTDOUT:\n{res_boot.stdout}\nSTDERR:\n{res_boot.stderr}")
            self.assertIn("BOOT_R8_OK", res_boot.stdout)

            # 3. [P3-M2] sync_installed_plugin.mjs refuses symlink pointing to repo ROOT
            sym_target = root / "self_symlink"
            os.symlink(str(ROOT), str(sym_target))
            res_sym = subprocess.run(
                ["node", str(ROOT / "scripts" / "sync_installed_plugin.mjs"), str(sym_target)],
                cwd=str(ROOT),
                env=env,
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertNotEqual(res_sym.returncode, 0)
            self.assertIn("Refusing to sync repository onto itself", res_sym.stderr)

    def test_builtin_claude_and_gpt_oss_inclusion_pricing_and_byom_exclusion(self) -> None:
        # 1. Built-in inclusion & BYOM exclusion predicate
        for allowed in (
            "gemini-4-neon",
            "claude-opus-5-5",
            "claude-sonnet-5-5",
            "claude-haiku-4-5",
            "gpt-oss-120b",
        ):
            self.assertTrue(module.is_antigravity_builtin_model(allowed), allowed)
        for blocked in (
            "",
            "unknown",
            "checkpoint",
            "sevenai/gemini-4-neon",
            "anthropic/claude-opus-5-5",
            "openrouter/claude-sonnet-5-5",
            "openai/gpt-5",
        ):
            self.assertFalse(module.is_antigravity_builtin_model(blocked), blocked)

        # 2. Claude normalization & effort extraction
        self.assertEqual(module.normalize_model("claude-opus-5-5-high"), "claude-opus-5-5")
        self.assertEqual(module.extract_effort("claude-opus-5-5-high"), "high")
        self.assertEqual(module.normalize_model("claude-opus-5.5-thinking-high"), "claude-opus-5-5")
        self.assertEqual(module.extract_effort("claude-opus-5.5-thinking-high"), "high")
        self.assertEqual(module.normalize_model("claude-opus-5-5-high-thinking"), "claude-opus-5-5")
        self.assertEqual(module.extract_effort("claude-opus-5-5-high-thinking"), "high")
        self.assertEqual(module.normalize_model("claude-sonnet-4-5-20250929"), "claude-sonnet-4-5")
        self.assertEqual(module.normalize_model("claude-5-5-opus"), "claude-opus-5-5")
        self.assertEqual(module.normalize_model("gpt-oss-120b-medium"), "gpt-oss-120b")
        self.assertEqual(module.extract_effort("gpt-oss-120b-medium"), "medium")

        # 3. Public Anthropic & GPT-OSS API pricing verification
        self.assertAlmostEqual(module.record_cost("claude-opus-5-5", 1_000_000, 100_000, 500_000, 0), 4.0 + 2.0 + 0.1, places=6)
        self.assertAlmostEqual(module.record_cost("claude-sonnet-5-5", 1_000_000, 100_000, 500_000, 0), 2.0 + 1.0 + 0.05, places=6)
        self.assertAlmostEqual(module.record_cost("claude-opus-4-6", 1_000_000, 100_000, 500_000, 0), 5.0 + 2.5 + 0.25, places=6)
        self.assertAlmostEqual(module.record_cost("claude-sonnet-4-5", 1_000_000, 100_000, 500_000, 0), 3.0 + 1.5 + 0.15, places=6)
        self.assertAlmostEqual(module.record_cost("gpt-oss-120b", 1_000_000, 1_000_000, 0, 0), 0.75, places=6)

        # 4. End-to-end UsageStore + aggregate include Claude/GPT-OSS & exclude BYOM
        now = datetime.now().astimezone().replace(microsecond=0)
        t1 = (now - timedelta(minutes=12)).isoformat()
        t2 = (now - timedelta(minutes=10)).isoformat()
        t3 = (now - timedelta(minutes=8)).isoformat()
        t4 = (now - timedelta(minutes=6)).isoformat()
        t5 = (now - timedelta(minutes=4)).isoformat()

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            brain = root / "brain"
            c_dir = brain / "conv-mixed" / ".system_generated" / "logs"
            c_dir.mkdir(parents=True)
            lines = [
                {"step_index": 1, "source": "MODEL", "type": "PLANNER_RESPONSE", "created_at": t1,
                 "model": "gemini-4-neon-xhigh", "input_tokens": 100_000, "output_tokens": 10_000, "cache_read_tokens": 0},
                {"step_index": 2, "source": "MODEL", "type": "PLANNER_RESPONSE", "created_at": t2,
                 "model": "claude-opus-5-5-high", "input_tokens": 100_000, "output_tokens": 10_000, "cache_read_tokens": 500_000},
                {"step_index": 3, "source": "MODEL", "type": "PLANNER_RESPONSE", "created_at": t3,
                 "model": "gpt-oss-120b-medium", "input_tokens": 100_000, "output_tokens": 10_000, "cache_read_tokens": 0},
                {"step_index": 4, "source": "MODEL", "type": "PLANNER_RESPONSE", "created_at": t4,
                 "model": "sevenai/gemini-4-neon-high", "input_tokens": 500_000, "output_tokens": 50_000, "cache_read_tokens": 0},
                {"step_index": 5, "source": "MODEL", "type": "PLANNER_RESPONSE", "created_at": t5,
                 "model": "anthropic/claude-opus-5-5-high", "input_tokens": 500_000, "output_tokens": 50_000, "cache_read_tokens": 0},
            ]
            (c_dir / "transcript_full.jsonl").write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")

            old_env = {k: os.environ.get(k) for k in ("ANTIGRAVITY_BRAIN_ROOT", "ANTIGRAVITY_USAGE_CACHE_DIR", "ANTIGRAVITY_USAGE_SETTINGS_PATH")}
            try:
                os.environ["ANTIGRAVITY_BRAIN_ROOT"] = str(brain)
                os.environ["ANTIGRAVITY_USAGE_CACHE_DIR"] = str(root / "cache")
                os.environ["ANTIGRAVITY_USAGE_SETTINGS_PATH"] = str(root / "settings.json")
                module._SETTINGS_CACHE = (None, dict(module.DEFAULT_UI_SETTINGS))
                store = module.UsageStore()
                rep = store.query_report("7d", "all", include_reconcile=False, include_traffic=False)
                model_names = {m["model"] for m in rep["models"]}
                self.assertEqual(model_names, {"gemini-4-neon", "claude-opus-5-5", "gpt-oss-120b"})
                self.assertEqual(rep["totals"]["requests"], 3)
                self.assertEqual(rep["totals"]["cost_unknown"], 0)
                claude_row = next(r for r in rep["requests"] if r["model"] == "claude-opus-5-5")
                self.assertEqual(claude_row["effort"], "high")
                self.assertAlmostEqual(claude_row["cost"], 0.4 + 0.2 + 0.1, places=6)

                # Also verify legacy aggregate() matches
                raw_recs, _, _, _ = store.load()
                agg = module.aggregate(raw_recs, "7d", "all")
                self.assertEqual({m["model"] for m in agg["models"]}, {"gemini-4-neon", "claude-opus-5-5", "gpt-oss-120b"})
                self.assertEqual(agg["totals"]["requests"], 3)

                # 5. Reconciliation isolates Claude/GPT to claude_gpt:* with real cost & excludes BYOM
                base_t = 1798090000.0
                rt_str = datetime.fromtimestamp(base_t + 18000, tz=timezone.utc).isoformat(timespec="seconds")
                snaps = [
                    {
                        "v": 1, "ts": base_t, "iso": datetime.fromtimestamp(base_t, tz=timezone.utc).isoformat(timespec="seconds"),
                        "device_id": "dev-a", "device_name": "Dev-A",
                        "buckets": {
                            "gemini:5h": {"g": "Gemini", "w": "5h", "r": 1.0, "rt": rt_str},
                            "claude_gpt:5h": {"g": "Claude / GPT", "w": "5h", "r": 1.0, "rt": rt_str},
                        },
                    },
                    {
                        "v": 1, "ts": base_t + 1200, "iso": datetime.fromtimestamp(base_t + 1200, tz=timezone.utc).isoformat(timespec="seconds"),
                        "device_id": "dev-a", "device_name": "Dev-A",
                        "buckets": {
                            "gemini:5h": {"g": "Gemini", "w": "5h", "r": 1.0, "rt": rt_str},
                            "claude_gpt:5h": {"g": "Claude / GPT", "w": "5h", "r": 0.90, "rt": rt_str},
                        },
                    },
                    {
                        "v": 1, "ts": base_t + 1800, "iso": datetime.fromtimestamp(base_t + 1800, tz=timezone.utc).isoformat(timespec="seconds"),
                        "device_id": "dev-a", "device_name": "Dev-A",
                        "buckets": {
                            "gemini:5h": {"g": "Gemini", "w": "5h", "r": 1.0, "rt": rt_str},
                            "claude_gpt:5h": {"g": "Claude / GPT", "w": "5h", "r": 0.90, "rt": rt_str},
                        },
                    },
                ]
                calls = [
                    {
                        "conversation": "c1", "step": 1, "ts": base_t + 300, "duration_ms": 2000,
                        "time": datetime.fromtimestamp(base_t + 300, tz=timezone.utc), "day": "2026-12-24",
                        "model": "claude-opus-5-5", "raw_model": "claude-opus-5-5-high",
                        "input": 250_000, "output": 50_000, "cache_read": 0, "cache_write": 0, "cost": None,
                        "device_id": "dev-a", "device_name": "Dev-A",
                    },
                    {
                        "conversation": "c2", "step": 1, "ts": base_t + 350, "duration_ms": 2000,
                        "time": datetime.fromtimestamp(base_t + 350, tz=timezone.utc), "day": "2026-12-24",
                        "model": "anthropic/claude-opus-5-5", "raw_model": "anthropic/claude-opus-5-5-high",
                        "input": 900_000, "output": 100_000, "cache_read": 0, "cache_write": 0, "cost": 99.0,
                        "device_id": "dev-a", "device_name": "Dev-A",
                    },
                ]
                recon = module.build_reconciliation(calls, snaps, [], None, "dev-a", "Dev-A", settle_sec=300)
                cg_series = next(s for s in recon["series"] if s["key"] == "claude_gpt:5h")
                cg_drops = [ep for ep in cg_series["episodes"] if ep["kind"] == "drop"]
                self.assertEqual(len(cg_drops), 1)
                self.assertEqual(cg_drops[0]["requests"], 1)
                # 0.25M * $4 + 0.05M * $20 = $1.0 + $1.0 = $2.0; 10% drop -> $0.20 / 1%
                self.assertAlmostEqual(cg_drops[0]["cost"], 2.0, places=4)
                self.assertAlmostEqual(cg_drops[0]["cost_per_pct"], 0.2, places=4)
            finally:
                module._SETTINGS_CACHE = (None, dict(module.DEFAULT_UI_SETTINGS))
                for k, old in old_env.items():
                    if old is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = old

    def test_active_scale_bucketed_no_horizontal_overflow(self) -> None:
        """Regression: multi-week bucketed active-scale chart must never overflow innerW or misclassify continuous buckets as idle breaks."""
        dash_path = Path(__file__).resolve().parents[1] / "ui" / "dashboard.js"
        dash_src = dash_path.read_text(encoding="utf-8")
        self.assertNotIn("Math.max(2.5, maxTotalBreakPx / breakCount)", dash_src)
        self.assertIn("decoded.bucketed", dash_src)
        self.assertIn("(rawSpanMs / slotCountHint) * 2.5", dash_src)
        self.assertIn("state.data?.series?.target_slots", dash_src)
        # Verify the extracted active-scale pixel layout math directly on a 36-day 540-bucket series
        check_js = r"""
import assert from "node:assert/strict";
import fs from "node:fs";
const src = fs.readFileSync("ui/dashboard.js", "utf8");
assert.ok(!src.includes("Math.max(2.5, maxTotalBreakPx / breakCount)"));
const M = 540;
const plotW = 640;
const padL = 48;
const marginPx = 6;
const innerW = Math.max(40, plotW - marginPx * 2);
const globalTs = new Float64Array(M);
const t0 = 1794995132000;
const bucketMs = 43.4 * 60e3;
let cur = t0;
for (let i = 0; i < M; i++) {
  if (i > 0) cur += (i % 9 === 0) ? 4 * 3600e3 : bucketMs;
  globalTs[i] = cur;
}
const rawSpanMs = globalTs[M - 1] - globalTs[0];
const baseIdleMs = 30 * 60e3;
const idleThresholdMs = Math.max(baseIdleMs, (rawSpanMs / 1200) * 2.5);
let breakCount = 0;
let activeWeightSum = 0;
for (let g = 1; g < M; g++) {
  const dt = Math.max(0, globalTs[g] - globalTs[g - 1]);
  if (dt > idleThresholdMs) breakCount++;
  else activeWeightSum += 0.72 + 0.28 * Math.sqrt(dt / idleThresholdMs);
}
assert.ok(breakCount < 100, `Continuous 43m buckets must not trigger hundreds of idle breaks, got ${breakCount}`);
const maxTotalBreakPx = innerW * 0.18;
const breakPx = breakCount > 0 ? (activeWeightSum > 0 ? Math.min(14, maxTotalBreakPx / breakCount) : innerW / breakCount) : 0;
const totalBreakPx = breakCount * breakPx;
const activePxBudget = Math.max(0, innerW - totalBreakPx);
const weightScale = activeWeightSum > 0 ? activePxBudget / activeWeightSum : 0;
let curX = padL + marginPx;
for (let g = 1; g < M; g++) {
  const dt = Math.max(0, globalTs[g] - globalTs[g - 1]);
  curX += dt > idleThresholdMs ? breakPx : (0.72 + 0.28 * Math.sqrt(dt / idleThresholdMs)) * weightScale;
}
assert.ok(Math.abs(curX - (padL + plotW - marginPx)) < 1e-6, `Expected curX=${padL + plotW - marginPx}, got ${curX}`);
console.log("ACTIVE_SCALE_OK");
"""
        import shutil
        node_bin = shutil.which("node") or "node"
        res = subprocess.run(
            [node_bin, "--input-type=module", "-e", check_js],
            cwd=str(Path(__file__).resolve().parents[1]),
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(res.returncode, 0, f"Active-scale JS check failed:\n{res.stdout}\n{res.stderr}")
        self.assertIn("ACTIVE_SCALE_OK", res.stdout)

    def test_incremental_tail_parser_and_hash_dedup_exact_parity(self) -> None:
        """Verify incremental transcript tail parser, O(1) side-question dedup, and report/reconcile memoization."""
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            tf = tmp / "transcript_full.jsonl"
            t1 = "2026-12-24T10:00:00Z"
            t2 = "2026-12-24T10:00:10Z"
            l1 = json.dumps({"source": "MODEL", "step_index": 1, "created_at": t1, "model": "gemini-4-neon-high", "input_tokens": 1000, "output_tokens": 200, "cache_read_tokens": 500})
            l2 = json.dumps({"source": "MODEL", "step_index": 2, "created_at": t2, "model": "gemini-4-neon-high", "input_tokens": 1500, "output_tokens": 300, "cache_read_tokens": 800})
            tf.write_text(l1 + "\n", encoding="utf-8")
            r1, ok1, unch1, tail1 = module._parse_file_incremental(tf, "conv-inc", "Antigravity", "cli", None, (0, 0, 0, 0))
            self.assertTrue(ok1)
            self.assertFalse(unch1)
            self.assertEqual(len(r1), 1)
            self.assertIsNotNone(tail1)

            # Re-check without new bytes -> unchanged fast-path!
            r1b, ok1b, unch1b, tail1b = module._parse_file_incremental(tf, "conv-inc", "Antigravity", "cli", tail1, (0, 0, 0, 0))
            self.assertTrue(unch1b)
            self.assertEqual(r1b, r1)

            # Append half line (no newline yet) -> holds cursor cleanly
            with tf.open("ab") as fh:
                fh.write(l2[:30].encode("utf-8"))
            r_mid, _, unch_mid, tail_mid = module._parse_file_incremental(tf, "conv-inc", "Antigravity", "cli", tail1b, (0, 0, 0, 0))
            self.assertTrue(unch_mid)
            self.assertEqual(len(r_mid), 1)

            # Finish line + '\n' -> matches full byte-0 parse identically!
            with tf.open("ab") as fh:
                fh.write((l2[30:] + "\n").encode("utf-8"))
            r2, _, unch2, tail2 = module._parse_file_incremental(tf, "conv-inc", "Antigravity", "cli", tail_mid, (0, 0, 0, 0))
            self.assertFalse(unch2)
            r_full, _ = module._parse_file_checked(tf, "conv-inc", "Antigravity", "cli")
            self.assertEqual(r2, r_full)
            self.assertEqual(len(r2), 2)

            # Verify O(1) hash-bucketed deduplicate_side_questions matches exact 2s window
            dt_base = datetime(2026, 12, 24, 10, 0, 0, tzinfo=timezone.utc)
            parent_rec = {"conversation": "p1", "model": "gemini-4-neon", "input": 100, "output": 50, "cache_read": 20, "cache_write": 0, "time": dt_base, "ts": dt_base.timestamp(), "response": ""}
            child_dup = {**parent_rec, "conversation": "c1", "time": dt_base + timedelta(seconds=1.5), "ts": (dt_base + timedelta(seconds=1.5)).timestamp()}
            child_far = {**parent_rec, "conversation": "c1", "time": dt_base + timedelta(seconds=5.0), "ts": (dt_base + timedelta(seconds=5.0)).timestamp()}
            kept, removed_cnt = module.deduplicate_side_questions([parent_rec, child_dup, child_far], {"p1": {"c1"}})
            self.assertEqual(removed_cnt, 1)
            self.assertEqual(len(kept), 2)

    def test_wave2_prefix_sum_reconcile_fused_series_and_fast_report_filters_exact_parity(self) -> None:
        """Verify Wave-2 prefix-sum reconciliation, fused >4000 series, O(1) model/search filter, and TZ slot cache."""
        base_ts = 1_795_000_000.0
        slot_cache = module._ensure_local_tz_slot_cache()
        recs: list[dict[str, object]] = []
        models = ("gemini-4-neon", "gemini-4-hydrogen", "gemini-4-carbon")
        for i in range(4200):
            ts_i = base_ts + i * 20.0
            dt_ref = datetime.fromtimestamp(ts_i).astimezone()
            slot = int(ts_i) // 900
            ent = slot_cache.get(slot) or module._resolve_local_tz_slot(slot, slot_cache)
            dt_fast = datetime.fromtimestamp(ts_i, ent[0])
            self.assertEqual(dt_fast, dt_ref)
            self.assertEqual(ent[1], dt_ref.date().isoformat())
            m_name = models[i % 3]
            inp = 1000 + (i % 500)
            out = 100 + (i % 80)
            cr = 4000 + (i % 900)
            recs.append({
                "time": dt_fast,
                "ts": ts_i,
                "day": ent[1],
                "agent": "Antigravity",
                "kind": "app" if i % 4 else "cli",
                "conversation": f"conv-{i // 10}",
                "step": i % 10,
                "model": m_name,
                "raw_model": f"{m_name}-high",
                "effort": "high",
                "input": inp,
                "output": out,
                "thinking_tokens": 20,
                "answer_tokens": out - 20,
                "cache_read": cr,
                "cache_write": 0,
                "cost": module.record_cost(m_name, inp, out, cr, 0),
                "ttft_ms": 500,
                "duration_ms": 2000,
                "speed": 60.0,
                "speed_output": out,
                "speed_kind": "decode",
                "speed_e2e": False,
                "response": f"resp-{i}",
                "device_id": "dev-a" if i % 2 == 0 else "dev-b",
                "device_name": "Mac-A" if i % 2 == 0 else "Mac-B",
            })

        now = datetime.fromtimestamp(base_ts + 4200 * 20.0 + 60.0).astimezone()
        today = now.replace(hour=0, minute=0, second=0, microsecond=0)
        hm = {"start_day": recs[0]["day"], "end_day": recs[-1]["day"], "weeks": 12, "days": {}}
        agg = module._finalize_aggregate(
            recs,
            now,
            today,
            datetime.min.replace(tzinfo=now.tzinfo),
            today,
            "all",
            "all",
            {"min_day": str(recs[0]["day"]), "max_day": str(recs[-1]["day"])},
            hm,
        )
        ref_series = module._build_series(recs, [m["model"] for m in agg["models"]])
        self.assertEqual(agg["series"], ref_series)

        # Verify O(1) model_filter + single-pass query_filter exact parity
        rep_m = module.serialize_report(agg, 10, 0, 0, limit=15, offset=10, req_model="gemini-4-neon", ui_settings=dict(module.DEFAULT_UI_SETTINGS), cached_quota={}, drive_sync={}, reconciliation={})
        neon_all = [r for r in agg["requests"] if r["model"] == "gemini-4-neon"]
        self.assertEqual(rep_m["requests_matched"], len(neon_all))
        self.assertEqual(rep_m["requests_summary"]["input"], sum(int(r["input"]) for r in neon_all))
        self.assertEqual(len(rep_m["requests"]), 15)
        self.assertEqual([r["ts"] for r in rep_m["requests"]], [r["ts"] for r in neon_all[10:25]])

        rep_q = module.serialize_report(agg, 10, 0, 0, limit=10, offset=5, req_query="Mac-B", ui_settings=dict(module.DEFAULT_UI_SETTINGS), cached_quota={}, drive_sync={}, reconciliation={})
        macb_all = [r for r in agg["requests"] if r["device_name"] == "Mac-B"]
        self.assertEqual(rep_q["requests_matched"], len(macb_all))
        self.assertEqual(rep_q["requests_summary"]["output"], sum(int(r["output"]) for r in macb_all))
        self.assertEqual([r["ts"] for r in rep_q["requests"]], [r["ts"] for r in macb_all[5:15]])

        rep_mq = module.serialize_report(agg, 10, 0, 0, limit=10, offset=0, req_query="conv-12 Mac-A", ui_settings=dict(module.DEFAULT_UI_SETTINGS), cached_quota={}, drive_sync={}, reconciliation={})
        exp_mq = [r for r in agg["requests"] if str(r["conversation"]) == "conv-12" and r["device_name"] == "Mac-A"]
        self.assertEqual(rep_mq["requests_matched"], len(exp_mq))

        # Verify prefix-sum build_reconciliation(include_intervals=False) matches include_intervals=True bit-for-bit!
        q_hist = [
            {"v": 1, "ts": base_ts - 600.0, "iso": "2026-11-18T00:00:00Z", "device_id": "dev-a", "device_name": "Mac-A", "buckets": {"gemini:weekly": {"g": "Gemini", "w": "weekly", "r": 1.0, "rt": ""}}},
            {"v": 1, "ts": base_ts + 2000.0, "iso": "2026-11-18T00:40:00Z", "device_id": "dev-a", "device_name": "Mac-A", "buckets": {"gemini:weekly": {"g": "Gemini", "w": "weekly", "r": 0.96, "rt": ""}}},
            {"v": 1, "ts": base_ts + 5000.0, "iso": "2026-11-18T01:30:00Z", "device_id": "dev-a", "device_name": "Mac-A", "buckets": {"gemini:weekly": {"g": "Gemini", "w": "weekly", "r": 0.965, "rt": ""}}},
            {"v": 1, "ts": base_ts + 12000.0, "iso": "2026-11-18T03:20:00Z", "device_id": "dev-a", "device_name": "Mac-A", "buckets": {"gemini:weekly": {"g": "Gemini", "w": "weekly", "r": 0.91, "rt": ""}}},
            {"v": 1, "ts": base_ts + 90000.0, "iso": "2026-11-19T01:00:00Z", "device_id": "dev-a", "device_name": "Mac-A", "buckets": {"gemini:weekly": {"g": "Gemini", "w": "weekly", "r": 0.80, "rt": ""}}},
        ]
        rec_fast = module.build_reconciliation(recs[:1200], q_hist, [], None, "dev-a", "Mac-A", include_intervals=False)
        rec_full = module.build_reconciliation(recs[:1200], q_hist, [], None, "dev-a", "Mac-A", include_intervals=True)
        for s_fast, s_full in zip(rec_fast["series"], rec_full["series"]):
            full_no_iv = {k: v for k, v in s_full.items() if k != "intervals"}
            self.assertEqual(s_fast, full_no_iv)
        self.assertEqual(rec_fast["unaccounted_total"], rec_full["unaccounted_total"])
        self.assertEqual(rec_fast["unaccounted_episodes_total"], rec_full["unaccounted_episodes_total"])

    def test_idle_worker_auto_sleep_and_lazy_boot_no_eager_spawn(self) -> None:
        """Verify Magpie service & MCP server skip eager boot worker spawn, sleep idle workers to 0 RAM, and respawn transparently."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env = dict(os.environ)
            env["HOME"] = str(root / "home")
            env["ANTIGRAVITY_USAGE_CACHE_DIR"] = str(root / "cache")
            env["ANTIGRAVITY_USAGE_SETTINGS_PATH"] = str(root / "settings.json")
            env["ANTIGRAVITY_DATA_ROOT"] = str(root / "data")
            env["ANTIGRAVITY_BRAIN_ROOT"] = str(root / "data" / "brain")
            env["GEMINI_WORKER_IDLE_MS"] = "250"
            (root / "data" / "brain").mkdir(parents=True)

            # 1) Magpie service: lazy boot (no eager worker spawn) + idle auto-sleep + transparent wake
            magpie_idle_js = """
import assert from "node:assert/strict";
import { startServer } from "./magpie/service.mjs";

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const srv = await startServer({ port: 0 });
try {
  await sleep(250);
  const h0 = await (await fetch(`http://127.0.0.1:${srv.port}/api/health`)).json();
  assert.equal(h0.ok, true);
  assert.equal(h0.worker_alive, false, "Magpie service must NOT eagerly spawn Python worker at boot");

  const tok = { "X-Page-Token": srv.pageToken };
  const r1 = await fetch(`http://127.0.0.1:${srv.port}/api/data?period=7d`, { headers: tok });
  assert.equal(r1.status, 200);
  const h1 = await (await fetch(`http://127.0.0.1:${srv.port}/api/health`)).json();
  assert.equal(h1.worker_alive, true, "Worker should be alive after first /api/data query");

  let slept = false;
  for (let i = 0; i < 20; i++) {
    await sleep(100);
    const h = await (await fetch(`http://127.0.0.1:${srv.port}/api/health`)).json();
    if (h.worker_alive === false) {
      slept = true;
      break;
    }
  }
  assert.equal(slept, true, "Magpie Gemini worker did not auto-sleep after idle timeout");

  const r2 = await fetch(`http://127.0.0.1:${srv.port}/api/data?period=7d`, { headers: tok });
  assert.equal(r2.status, 200);
  const h2 = await (await fetch(`http://127.0.0.1:${srv.port}/api/health`)).json();
  assert.equal(h2.worker_alive, true, "Worker should transparently respawn after sleep");
  console.log("GEMINI_MAGPIE_IDLE_OK");
} finally {
  await srv.stop();
}
"""
            res_magpie = subprocess.run(
                ["node", "--input-type=module", "-e", magpie_idle_js],
                cwd=str(ROOT),
                env=env,
                capture_output=True,
                text=True,
                timeout=20,
            )
            self.assertEqual(
                res_magpie.returncode,
                0,
                f"Gemini Magpie idle test failed:\nSTDOUT:\n{res_magpie.stdout}\nSTDERR:\n{res_magpie.stderr}",
            )
            self.assertIn("GEMINI_MAGPIE_IDLE_OK", res_magpie.stdout)

            # 2) MCP server: initialize + query -> idle sleep -> second query still succeeds cleanly
            mcp_proc = subprocess.Popen(
                ["node", str(MCP_SCRIPT)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=env,
                text=True,
            )
            try:
                assert mcp_proc.stdin is not None and mcp_proc.stdout is not None
                mcp_proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}) + "\n")
                mcp_proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}) + "\n")
                mcp_proc.stdin.flush()
                init_resp = json.loads(mcp_proc.stdout.readline())
                self.assertEqual(init_resp.get("id"), 1)

                mcp_proc.stdin.write(json.dumps({
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {"name": "get_usage_data", "arguments": {"period": "7d"}},
                }) + "\n")
                mcp_proc.stdin.flush()
                call1 = json.loads(mcp_proc.stdout.readline())
                self.assertEqual(call1.get("id"), 2)
                self.assertFalse(call1.get("result", {}).get("isError", False))

                # Sleep past GEMINI_WORKER_IDLE_MS (250ms) so Python worker exits cleanly
                time.sleep(0.55)

                # Second call transparently respawns worker and returns valid result
                mcp_proc.stdin.write(json.dumps({
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {"name": "get_usage_data", "arguments": {"period": "7d"}},
                }) + "\n")
                mcp_proc.stdin.flush()
                call2 = json.loads(mcp_proc.stdout.readline())
                self.assertEqual(call2.get("id"), 3)
                self.assertFalse(call2.get("result", {}).get("isError", False))
            finally:
                if mcp_proc.stdin is not None:
                    mcp_proc.stdin.close()
                try:
                    rc = mcp_proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    mcp_proc.kill()
                    rc = mcp_proc.wait(timeout=3)
                if mcp_proc.stdout is not None:
                    mcp_proc.stdout.close()
                if mcp_proc.stderr is not None:
                    mcp_proc.stderr.close()
            self.assertEqual(rc, 0)

    def test_v20261227_full_audit_regressions(self) -> None:
        """Regression suite for 2026-12-27 audit fixes: Claude 3.5/3.7/4/(Thinking) pricing, disk cache throttle, _refresh_merged_view immutability, HEAD / no-wake."""
        # 1) G-P1-1: Claude 3.5 / 3.7 / 4 / (Thinking) normalization & pricing
        for raw_m, exp_m in (
            ("claude-3-5-sonnet", "claude-sonnet-3-5"),
            ("claude-3-7-sonnet-thinking", "claude-sonnet-3-7"),
            ("claude-3-5-haiku-20241022", "claude-haiku-3-5"),
            ("Claude Sonnet 4.6 (Thinking)", "claude-sonnet-4-6"),
            ("claude-4-sonnet", "claude-sonnet-4"),
            ("claude-4-opus", "claude-opus-4"),
        ):
            norm = module.normalize_model(raw_m)
            self.assertEqual(norm, exp_m, f"Unexpected normalization for {raw_m}")
            c = module.record_cost(norm, 100_000, 10_000, 50_000, 0)
            self.assertIsNotNone(c, f"Model {raw_m} ({norm}) must be priced")
            self.assertGreater(c, 0.0)

        # 2) G-P2-3: _deserialize_entry_compact handles str subclass without TypeError & does not crash on interning
        class SubStr(str):
            pass
        sample_entry = {
            "s": [1, 2, 0, 0, 0, 0],
            "a": SubStr("Antigravity"),
            "k": SubStr("app"),
            "c": SubStr("conv-uuid-sub-001"),
            "r": [[1_760_000_000.0, 1, SubStr("gemini-4-neon"), SubStr("gemini-4-neon-high"), 100, 20, 50, 0, 400, 1200, 50.0, "resp1", False, 5, 15, 15, SubStr("decode")]],
        }
        res_dec = module._deserialize_entry_compact(sample_entry)
        self.assertIsNotNone(res_dec)
        assert res_dec is not None
        self.assertEqual(len(res_dec[1]), 1)
        self.assertEqual(res_dec[1][0]["model"], "gemini-4-neon")

        # 3) G-P1-2 & G-P2-4: UsageStore async save does not self-throttle, and _refresh_merged_view does not mutate _entries in place
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data_root = root / "data"
            brain = data_root / "brain"
            conv_dir = brain / "conv-audit-1" / ".system_generated" / "logs"
            conv_dir.mkdir(parents=True)
            tfile = conv_dir / "transcript_full.jsonl"
            now_iso = (datetime.now().astimezone().replace(microsecond=0) - timedelta(minutes=5)).isoformat()
            line1 = json.dumps({
                "step_index": 1,
                "source": "MODEL",
                "type": "PLANNER_RESPONSE",
                "created_at": now_iso,
                "model": "gemini-4-neon-xhigh",
                "input_tokens": 1000,
                "output_tokens": 50,
                "cache_read_tokens": 200,
            }) + "\n"
            tfile.write_text(line1, encoding="utf-8")

            old_env = {k: os.environ.get(k) for k in ("HOME", "ANTIGRAVITY_USAGE_CACHE_DIR", "ANTIGRAVITY_USAGE_SETTINGS_PATH", "ANTIGRAVITY_DATA_ROOT", "ANTIGRAVITY_BRAIN_ROOT")}
            try:
                os.environ["HOME"] = str(root / "home")
                os.environ["ANTIGRAVITY_USAGE_CACHE_DIR"] = str(root / "cache")
                os.environ["ANTIGRAVITY_USAGE_SETTINGS_PATH"] = str(root / "settings.json")
                os.environ["ANTIGRAVITY_DATA_ROOT"] = str(data_root)
                os.environ["ANTIGRAVITY_BRAIN_ROOT"] = str(brain)
                module._SETTINGS_CACHE = (None, dict(module.DEFAULT_UI_SETTINGS))

                store = module.UsageStore(async_save=True)
                r1 = store.query_report("7d", "all", limit=50, include_reconcile=False, include_traffic=False)
                self.assertEqual(r1["totals"]["requests"], 1)
                # Verify _entries dicts were NOT mutated with device_id by _refresh_merged_view (G-P2-4)
                for _sig, recs in store._entries.values():
                    for r in recs:
                        self.assertNotIn("device_id", r, "_refresh_merged_view must not mutate cached _entries dicts in place")

                # Simulate throttled dirty save > 10s ago -> next load() must actually persist (G-P1-2)
                store._last_async_save_mono = time.monotonic() - 20.0
                store._disk_dirty = True
                prev_gen = store._save_gen
                store.load()
                self.assertGreater(store._save_gen, prev_gen, "Throttled dirty cache must flush after 10s instead of self-throttling")
                store.flush_disk_cache()
                self.assertFalse(store._disk_dirty)
            finally:
                try:
                    store.flush_disk_cache()
                except Exception:
                    pass
                for k, v in old_env.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v
                module._SETTINGS_CACHE = (None, dict(module.DEFAULT_UI_SETTINGS))
                module._DEVICE_ID_MEM_CACHE = (None, "")
                module._QUOTA_MEM_CACHE = (None, None)
                module._DRIVE_SYNC_STATE_CACHE = (None, None)
                module._DRIVE_TRAFFIC_MEM_CACHE = (None, None)
                module._PEER_DISK_STORAGE_CACHE = (None, None)

        # 4) G-P1-4: HEAD / on magpie/service.mjs must NOT wake a sleeping Python worker
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env = dict(os.environ)
            env["HOME"] = str(root / "home")
            env["ANTIGRAVITY_USAGE_CACHE_DIR"] = str(root / "cache")
            env["ANTIGRAVITY_USAGE_SETTINGS_PATH"] = str(root / "settings.json")
            env["ANTIGRAVITY_DATA_ROOT"] = str(root / "data")
            env["ANTIGRAVITY_BRAIN_ROOT"] = str(root / "data" / "brain")
            (root / "data" / "brain").mkdir(parents=True)
            head_js = """
import assert from "node:assert/strict";
import { startServer } from "./magpie/service.mjs";

const srv = await startServer({ port: 0 });
try {
  const rHead = await fetch(`http://127.0.0.1:${srv.port}/`, { method: "HEAD" });
  assert.equal(rHead.status, 200);
  const h = await (await fetch(`http://127.0.0.1:${srv.port}/api/health`)).json();
  assert.equal(h.worker_alive, false, "HEAD / must not wake a sleeping Gemini Python worker");
  console.log("GEMINI_HEAD_NO_WAKE_OK");
} finally {
  await srv.stop();
}
"""
            res_head = subprocess.run(
                ["node", "--input-type=module", "-e", head_js],
                cwd=str(ROOT),
                env=env,
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(res_head.returncode, 0, f"HEAD no-wake test failed:\n{res_head.stdout}\n{res_head.stderr}")
            self.assertIn("GEMINI_HEAD_NO_WAKE_OK", res_head.stdout)

    def test_v20261227_round2_audit_regressions(self) -> None:
        """Regression suite for 2026-12-27 round-2 audit: UTF-8/multi-frame stdin framing, settings fence, volatile error recovery, legacy Claude cache normalization, extract_effort date suffix, mcp fresh/bypassCache, iframe grace."""
        # 1) G-P3-5: extract_effort handles effort token before Claude date/latest suffix
        self.assertEqual(module.extract_effort("claude-sonnet-4-5-high-20250929"), "high")
        self.assertEqual(module.extract_effort("claude-opus-4-6-xhigh-latest"), "xhigh")

        # 2) G-P2-5: _deserialize_entry_compact re-normalizes legacy cached Claude model names
        legacy_ent = {
            "s": [1, 2, 0, 0, 0, 0],
            "a": "Antigravity",
            "k": "app",
            "c": "conv-legacy-claude",
            "r": [
                [1_760_000_000.0, 1, "claude-sonnet-4-6-(thinking)", "Claude Sonnet 4.6 (Thinking)", 1000, 100, 0, 0, 500, 1200, 50.0, "r1", False, 10, 90, 90, "decode"],
                [1_760_000_010.0, 2, "claude-4-sonnet", "claude-4-sonnet-high", 1000, 100, 0, 0, 500, 1200, 50.0, "r2", False, 10, 90, 90, "decode"],
            ],
        }
        dec = module._deserialize_entry_compact(legacy_ent)
        self.assertIsNotNone(dec)
        assert dec is not None
        self.assertEqual([r["model"] for r in dec[1]], ["claude-sonnet-4-6", "claude-sonnet-4"])

        # 3) G-P2-4: Transient parse exception on volatile file must NOT permanently drop records on next unchanged poll
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            brain = root / "brain"
            cdir = brain / "conv-vol-err" / ".system_generated" / "logs"
            cdir.mkdir(parents=True)
            tfile = cdir / "transcript_full.jsonl"
            now_iso = (datetime.now().astimezone().replace(microsecond=0) - timedelta(seconds=30)).isoformat()
            tfile.write_text(json.dumps({
                "step_index": 1,
                "source": "MODEL",
                "type": "PLANNER_RESPONSE",
                "created_at": now_iso,
                "model": "gemini-4-neon-xhigh",
                "input_tokens": 500,
                "output_tokens": 25,
                "cache_read_tokens": 100,
            }) + "\n", encoding="utf-8")

            old_env = {k: os.environ.get(k) for k in ("HOME", "ANTIGRAVITY_USAGE_CACHE_DIR", "ANTIGRAVITY_USAGE_SETTINGS_PATH", "ANTIGRAVITY_BRAIN_ROOT")}
            orig_inc = module._parse_file_incremental
            try:
                os.environ["HOME"] = str(root / "home")
                os.environ["ANTIGRAVITY_USAGE_CACHE_DIR"] = str(root / "cache")
                os.environ["ANTIGRAVITY_USAGE_SETTINGS_PATH"] = str(root / "settings.json")
                os.environ["ANTIGRAVITY_BRAIN_ROOT"] = str(brain)
                module._SETTINGS_CACHE = (None, dict(module.DEFAULT_UI_SETTINGS))

                store = module.UsageStore(async_save=False)
                # Poll 1: volatile file parsed cleanly
                recs1, _, err1, _ = store.load()
                self.assertEqual((len(recs1), err1), (1, 0))
                # Poll 2: transient exception during incremental parse
                def fail_inc(*a, **kw):
                    raise OSError("transient read fault")
                module._parse_file_incremental = fail_inc  # type: ignore[assignment]
                recs2, _, err2, _ = store.load()
                self.assertEqual((len(recs2), err2), (0, 1))
                # Poll 3: fault clears with file unchanged on disk -> MUST recover full record and err=0
                module._parse_file_incremental = orig_inc  # type: ignore[assignment]
                recs3, _, err3, _ = store.load()
                self.assertEqual((len(recs3), err3), (1, 0), "Volatile file must recover cleanly after transient parse error")
            finally:
                module._parse_file_incremental = orig_inc  # type: ignore[assignment]
                for k, v in old_env.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v
                module._SETTINGS_CACHE = (None, dict(module.DEFAULT_UI_SETTINGS))

        # 4) BOTH-P1-2, G-P2-2, G-P2-3, G-P3-1: MCP stdin UTF-8 drop recovery, multi-frame chunk, fresh schema, EOF drain
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env = dict(os.environ)
            env["HOME"] = str(root / "home")
            env["ANTIGRAVITY_USAGE_CACHE_DIR"] = str(root / "cache")
            env["ANTIGRAVITY_USAGE_SETTINGS_PATH"] = str(root / "settings.json")
            env["ANTIGRAVITY_DATA_ROOT"] = str(root / "data")
            env["ANTIGRAVITY_BRAIN_ROOT"] = str(root / "data" / "brain")
            (root / "data" / "brain").mkdir(parents=True)

            mcp_test_js = r"""
import assert from "node:assert/strict";
import fs from "node:fs";
import { spawn } from "node:child_process";

// Verify ui/mcp-entry.js forwards bypassCache -> args.fresh & ui/dashboard.js has smart iframe grace + bucketed per_call average
const entrySrc = fs.readFileSync("./ui/mcp-entry.js", "utf8");
assert.ok(entrySrc.includes("bypassCache = false") && entrySrc.includes("if (bypassCache) args.fresh = true"), "mcp-entry.js must forward bypassCache as fresh");
const dashSrc = fs.readFileSync("./ui/dashboard.js", "utf8");
assert.ok(dashSrc.includes("extendVisibleGrace") && dashSrc.includes("bgGraceUntil") && dashSrc.includes("pendingPointerResume"), "dashboard.js missing smart iframe grace");
assert.ok(dashSrc.includes("ys[j] = incs[j] / rc"), "dashboard.js bucketed per_call must divide by rc");

const child = spawn(process.execPath, ["./scripts/gemini_usage_mcp.mjs"], {
  stdio: ["pipe", "pipe", "pipe"],
  env: process.env,
});

const outLines = [];
let outBuf = "";
child.stdout.on("data", (d) => {
  outBuf += d.toString("utf8");
  let idx;
  while ((idx = outBuf.indexOf("\n")) !== -1) {
    const line = outBuf.slice(0, idx).trim();
    outBuf = outBuf.slice(idx + 1);
    if (line) outLines.push(JSON.parse(line));
  }
});

// Send oversized (>4 MiB) frame ending mid-UTF-8 multibyte sequence in chunk 1, then rest + newline + valid JSON-RPC initialize + tools/list + trailing ping on EOF!
const zhChar = Buffer.from("中", "utf8"); // 3 bytes: e4 b8 ad
const chunk1 = Buffer.concat([Buffer.from('{"bad":"'), Buffer.alloc(4 * 1024 * 1024 - 10, 0x61), zhChar.subarray(0, 2)]);
const validInit = Buffer.from(JSON.stringify({ jsonrpc: "2.0", id: 101, method: "initialize", params: { protocolVersion: "2024-11-05", capabilities: {}, clientInfo: { name: "t", version: "1" } } }) + "\n", "utf8");
const validList = Buffer.from(JSON.stringify({ jsonrpc: "2.0", id: 102, method: "tools/list", params: {} }) + "\n", "utf8");
const validData = Buffer.from(JSON.stringify({ jsonrpc: "2.0", id: 103, method: "tools/call", params: { name: "get_usage_data", arguments: { period: "7d", fresh: true } } }), "utf8"); // no trailing newline -> tests EOF drain!
const chunk2 = Buffer.concat([zhChar.subarray(2), Buffer.from('xxxxxxxxxxxxxxxxxxxxxxxx"}\n'), validInit, validList, validData]);

child.stdin.write(chunk1);
setTimeout(() => {
  child.stdin.write(chunk2);
  child.stdin.end();
}, 40);

await new Promise((resolve, reject) => {
  const t = setTimeout(() => reject(new Error("MCP stdin test timed out")), 15000);
  child.once("close", () => { clearTimeout(t); resolve(); });
});

const byId = new Map(outLines.map((m) => [m.id, m]));
assert.ok(byId.has(101), `initialize after oversized UTF-8 drop must parse cleanly, got ids=${[...byId.keys()]}`);
assert.ok(byId.has(102), "tools/list in same coalesced chunk must succeed");
const tools = byId.get(102)?.result?.tools || [];
const dataTool = tools.find((t) => t.name === "get_usage_data");
assert.ok(dataTool?.inputSchema?.properties?.fresh, "get_usage_data inputSchema must declare fresh");
assert.ok(byId.has(103), "trailing tools/call without newline before stdin EOF must finish before shutdownAll()");
assert.equal(byId.get(103)?.result?.isError, undefined);
console.log("GEMINI_R2_MCP_OK");
"""
            res_mcp = subprocess.run(
                ["node", "--input-type=module", "-e", mcp_test_js],
                cwd=str(ROOT),
                env=env,
                capture_output=True,
                text=True,
                timeout=20,
            )
            self.assertEqual(res_mcp.returncode, 0, f"Gemini R2 MCP test failed:\n{res_mcp.stdout}\n{res_mcp.stderr}")
            self.assertIn("GEMINI_R2_MCP_OK", res_mcp.stdout)

    def test_v111_privacy_and_security_hardening(self) -> None:
        """Regression suite for v1.1.1 privacy & security hardening: 0700/0600 perms, relative cache keys, anonymous default device id/name, error path scrubbing, bounded gzip, drive.file doc, MCP minimization, and CSP + X-Page-Token."""
        # 1) Multi-device sync doc uses minimal drive.file scope and safe read -rs (no plaintext secret CLI arg)
        sync_doc = (ROOT / "docs" / "multi-device-sync.md").read_text(encoding="utf-8")
        self.assertIn("https://www.googleapis.com/auth/drive.file", sync_doc)
        self.assertNotIn('--scopes "https://www.googleapis.com/auth/drive"', sync_doc)
        self.assertNotIn('--client-secret "<YOUR_CLIENT_SECRET>"', sync_doc)
        self.assertIn("read -rs", sync_doc)

        # 2) Error path scrubbing strips user home directory prefixes
        self.assertNotIn("/Users/alice", module._safe_error_text("failed reading /Users/alice/.gemini/antigravity/secret.json"))
        self.assertIn("<path>", module._safe_error_text("failed reading /Users/alice/.gemini/antigravity/secret.json"))
        self.assertNotIn("/home/bob", module._safe_error_text("permission denied: /home/bob/data.db"))

        # 3) Bounded gzip reader rejects oversized decompressed payload + 4) Neutral default device name / anonymous device ID + 0700/0600 permissions + relative cache keys
        import gzip as _gzip
        import stat as _stat
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            gz_path = root / "sample.jsonl.gz"
            raw_big = b"A" * (64 * 1024)
            gz_path.write_bytes(_gzip.compress(raw_big))
            self.assertEqual(len(module._read_bounded_gzip_text(gz_path, max_bytes=128 * 1024)), len(raw_big))
            with self.assertRaises(ValueError):
                module._read_bounded_gzip_text(gz_path, max_bytes=1024)

            home_dir = root / "alice_home"
            brain = home_dir / ".gemini" / "antigravity" / "brain"
            cdir = brain / "conv-privacy-1" / ".system_generated" / "logs"
            cdir.mkdir(parents=True)
            tfile = cdir / "transcript_full.jsonl"
            now_iso = (datetime.now().astimezone().replace(microsecond=0) - timedelta(hours=2)).isoformat()
            tfile.write_text(json.dumps({
                "step_index": 1,
                "source": "MODEL",
                "type": "PLANNER_RESPONSE",
                "created_at": now_iso,
                "model": "gemini-4-neon-xhigh",
                "input_tokens": 1200,
                "output_tokens": 80,
                "cache_read_tokens": 400,
            }) + "\n", encoding="utf-8")
            old_mtime = time.time() - 900
            os.utime(tfile, (old_mtime, old_mtime))

            cache_dir = root / "cache"
            settings_path = root / "cfg" / "settings.json"
            old_env = {
                k: os.environ.get(k)
                for k in (
                    "HOME",
                    "ANTIGRAVITY_USAGE_CACHE_DIR",
                    "ANTIGRAVITY_USAGE_SETTINGS_PATH",
                    "ANTIGRAVITY_DATA_ROOT",
                    "ANTIGRAVITY_BRAIN_ROOT",
                    "ANTIGRAVITY_USAGE_DEVICE_ID",
                    "ANTIGRAVITY_USAGE_DEVICE_NAME",
                )
            }
            try:
                os.environ["HOME"] = str(home_dir)
                os.environ["ANTIGRAVITY_USAGE_CACHE_DIR"] = str(cache_dir)
                os.environ["ANTIGRAVITY_USAGE_SETTINGS_PATH"] = str(settings_path)
                os.environ["ANTIGRAVITY_DATA_ROOT"] = str(home_dir / ".gemini" / "antigravity")
                os.environ["ANTIGRAVITY_BRAIN_ROOT"] = str(brain)
                os.environ.pop("ANTIGRAVITY_USAGE_DEVICE_ID", None)
                os.environ.pop("ANTIGRAVITY_USAGE_DEVICE_NAME", None)
                module._SETTINGS_CACHE = (None, dict(module.DEFAULT_UI_SETTINGS))

                # Default device name & ID are neutral/anonymous (no raw hostname)
                dname = module._default_device_name()
                self.assertIn(dname, {"Mac", "Linux", "Windows", "Device"})
                did = module._default_device_id()
                self.assertRegex(did, r"^dev-[0-9a-f]{12}$")
                self.assertEqual(module._default_device_id(), did, "Persisted device-id must stay stable")

                # Persist settings + cache + traffic + quota history and verify 0700/0600 permissions
                module.save_ui_settings({"device_name": "Workstation"})
                module._append_drive_traffic_event({
                    "ts": round(time.time(), 3),
                    "op": "sync",
                    "status": "ok",
                    "up_bytes": 123,
                    "down_bytes": 0,
                    "raw_bytes": 456,
                    "saved_bytes": 0,
                    "api_calls": 1,
                    "dur_ms": 10,
                })
                ok_snap = module.record_quota_snapshot({
                    "status": "ok",
                    "fetched_at": time.time(),
                    "groups": [{
                        "name": "Gemini",
                        "short_name": "Gemini",
                        "buckets": [{
                            "id": "gemini_5h",
                            "window": "5h",
                            "remaining_fraction": 0.9,
                            "reset_time": "2026-12-27T00:00:00Z",
                        }],
                    }],
                })
                self.assertTrue(ok_snap)
                store = module.UsageStore(async_save=False)
                recs, _, errs, _ = store.load()
                self.assertEqual((len(recs), errs), (1, 0))
                store.flush_disk_cache()

                if os.name == "posix":
                    self.assertEqual(_stat.S_IMODE(cache_dir.stat().st_mode), 0o700)
                    self.assertEqual(_stat.S_IMODE(settings_path.parent.stat().st_mode), 0o700)
                    for fname in (
                        settings_path,
                        settings_path.parent / "device-id",
                        cache_dir / "drive-traffic.jsonl",
                        cache_dir / "quota-history.jsonl",
                        cache_dir / f"records-cache-v{module.CACHE_VERSION}.json",
                    ):
                        self.assertTrue(fname.exists(), f"Expected private file {fname}")
                        self.assertEqual(_stat.S_IMODE(fname.stat().st_mode), 0o600, f"Expected 0600 on {fname.name}")

                # Cache keys must NOT contain user home / absolute path strings
                cache_raw = (cache_dir / f"records-cache-v{module.CACHE_VERSION}.json").read_text(encoding="utf-8")
                self.assertNotIn("alice_home", cache_raw, "records-cache must not store raw user home path")
                self.assertNotIn(str(brain), cache_raw, "records-cache must not store raw brain absolute path")

                # 5) MCP show_gemini_usage sanitizes model-visible structuredContent while get_usage_data stays full
                env = dict(os.environ)
                mcp_priv_js = r"""
import assert from "node:assert/strict";
import { spawn } from "node:child_process";

const child = spawn(process.execPath, ["./scripts/gemini_usage_mcp.mjs"], {
  stdio: ["pipe", "pipe", "pipe"],
  env: process.env,
});
const out = [];
let buf = "";
child.stdout.on("data", (d) => {
  buf += d.toString("utf8");
  let idx;
  while ((idx = buf.indexOf("\n")) !== -1) {
    const line = buf.slice(0, idx).trim();
    buf = buf.slice(idx + 1);
    if (line) out.push(JSON.parse(line));
  }
});

const msgs = [
  { jsonrpc: "2.0", id: 1, method: "initialize", params: { protocolVersion: "2024-11-05", capabilities: {}, clientInfo: { name: "t", version: "1" } } },
  { jsonrpc: "2.0", id: 2, method: "tools/call", params: { name: "show_gemini_usage", arguments: { period: "7d" } } },
  { jsonrpc: "2.0", id: 3, method: "tools/call", params: { name: "get_usage_data", arguments: { period: "7d" } } },
];
child.stdin.write(msgs.map((m) => JSON.stringify(m)).join("\n") + "\n");
child.stdin.end();

await new Promise((resolve, reject) => {
  const t = setTimeout(() => reject(new Error("MCP privacy test timed out")), 15000);
  child.once("close", () => { clearTimeout(t); resolve(); });
});

const byId = new Map(out.map((m) => [m.id, m]));
const showData = byId.get(2)?.result?.structuredContent;
const appData = byId.get(3)?.result?.structuredContent;
assert.ok(showData && Array.isArray(showData.requests) && showData.requests.length === 1);
assert.ok(appData && Array.isArray(appData.requests) && appData.requests.length === 1);
assert.notEqual(showData.requests[0].conversation, "conv-privacy-1", "show_gemini_usage must hash conversation IDs");
assert.match(showData.requests[0].conversation, /^[0-9a-f]{12}$/);
assert.equal(appData.requests[0].conversation, "conv-privacy-1", "get_usage_data keeps full conversation ID for UI");
assert.equal(showData.drive_sync?.folder_id || "", "", "show_gemini_usage must blank drive_sync.folder_id");
for (const d of showData.devices || []) {
  assert.equal("platform" in d, false, "show_gemini_usage must strip devices[].platform");
}
console.log("MCP_PRIVACY_OK");
"""
                res_mcp_priv = subprocess.run(
                    ["node", "--input-type=module", "-e", mcp_priv_js],
                    cwd=str(ROOT),
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=20,
                )
                self.assertEqual(res_mcp_priv.returncode, 0, f"MCP privacy test failed:\n{res_mcp_priv.stdout}\n{res_mcp_priv.stderr}")
                self.assertIn("MCP_PRIVACY_OK", res_mcp_priv.stdout)

                # 6) Magpie service enforces X-Page-Token on all /api/* except /api/health, emits CSP nonce + Referrer-Policy, and handles stale tokens with 401
                magpie_priv_js = r"""
import assert from "node:assert/strict";
import { startServer } from "./magpie/service.mjs";

const srv = await startServer({ port: 0 });
try {
  const base = `http://127.0.0.1:${srv.port}`;
  const rRoot = await fetch(`${base}/`);
  assert.equal(rRoot.status, 200);
  const csp = rRoot.headers.get("content-security-policy") || "";
  assert.ok(csp.includes("nonce-") && csp.includes("object-src 'none'"), `Missing strict CSP: ${csp}`);
  assert.equal(rRoot.headers.get("referrer-policy"), "no-referrer");
  const rIcon = await fetch(`${base}/icon.svg`);
  assert.equal(rIcon.status, 200);
  assert.equal(rIcon.headers.get("content-security-policy"), "default-src 'none'");

  // /api/health stays accessible without X-Page-Token
  const rHealth = await fetch(`${base}/api/health`);
  assert.equal(rHealth.status, 200);

  // Origin-less unauthenticated requests to /api/data, /api/settings (GET/POST), /api/sync, /api/quota MUST fail with 403
  assert.equal((await fetch(`${base}/api/data?period=7d`)).status, 403);
  assert.equal((await fetch(`${base}/api/settings`)).status, 403);
  assert.equal((await fetch(`${base}/api/settings`, { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" })).status, 403);
  assert.equal((await fetch(`${base}/api/sync`, { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" })).status, 403);
  assert.equal((await fetch(`${base}/api/quota`, { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" })).status, 403);

  // Stale 48-hex token returns 401 reload_required
  const staleTok = "0".repeat(48);
  const rStale = await fetch(`${base}/api/data?period=7d`, { headers: { "X-Page-Token": staleTok } });
  assert.equal(rStale.status, 401);
  const bStale = await rStale.json();
  assert.equal(bStale.reload_required, true);

  // Valid token + WKWebView sandbox iframe (Origin: null + Sec-Fetch-Site: cross-site) MUST succeed with ACAO: null
  const rSandboxGet = await fetch(`${base}/api/data?period=7d`, {
    headers: { "Origin": "null", "Sec-Fetch-Site": "cross-site", "X-Page-Token": srv.pageToken },
  });
  assert.equal(rSandboxGet.status, 200);
  assert.equal(rSandboxGet.headers.get("access-control-allow-origin"), "null");
  const rSandboxPost = await fetch(`${base}/api/settings`, {
    method: "POST",
    headers: { "Origin": "null", "Sec-Fetch-Site": "cross-site", "Content-Type": "application/json", "X-Page-Token": srv.pageToken },
    body: JSON.stringify({ lang: "zh" }),
  });
  assert.equal(rSandboxPost.status, 200);
  assert.equal(rSandboxPost.headers.get("access-control-allow-origin"), "null");

  // Sandbox iframe WITHOUT token or cross-site non-null Origin WITH token MUST still fail with 403
  assert.equal((await fetch(`${base}/api/data?period=7d`, { headers: { "Origin": "null", "Sec-Fetch-Site": "cross-site" } })).status, 403);
  assert.equal((await fetch(`${base}/api/data?period=7d`, { headers: { "Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site", "X-Page-Token": srv.pageToken } })).status, 403);

  // Valid token succeeds
  const rOk = await fetch(`${base}/api/data?period=7d`, { headers: { "X-Page-Token": srv.pageToken } });
  assert.equal(rOk.status, 200);
  const rSettingsOk = await fetch(`${base}/api/settings`, { headers: { "X-Page-Token": srv.pageToken } });
  assert.equal(rSettingsOk.status, 200);
  console.log("MAGPIE_PRIVACY_OK");
} finally {
  await srv.stop();
}
"""
                res_magpie_priv = subprocess.run(
                    ["node", "--input-type=module", "-e", magpie_priv_js],
                    cwd=str(ROOT),
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=20,
                )
                self.assertEqual(res_magpie_priv.returncode, 0, f"Magpie privacy test failed:\n{res_magpie_priv.stdout}\n{res_magpie_priv.stderr}")
                self.assertIn("MAGPIE_PRIVACY_OK", res_magpie_priv.stdout)
            finally:
                for k, v in old_env.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v
                module._SETTINGS_CACHE = (None, dict(module.DEFAULT_UI_SETTINGS))

    def test_v115_audit_regressions(self) -> None:
        """Regressions for v1.1.5 audit: multi-device quota denoising, step-reset flag, buffered-thinking guard, legacy cache migration, partial-line cacheable, BYOM, cache_hit, peer download validation, MCP/UI guards."""
        base_ts = 1_798_100_000.0

        def _snap(off_s: float, dev: str, devn: str, bk: str, r: float, rt: str = "") -> dict[str, object]:
            ts = base_ts + off_s
            g, _, w = bk.partition(":")
            return {
                "v": 1,
                "ts": ts,
                "iso": datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds"),
                "device_id": dev,
                "device_name": devn,
                "buckets": {bk: {"g": g, "w": w, "r": r, "rt": rt}},
            }

        # 1) Multi-device ping-pong (Mac 90.91% vs Sink-Air 100%, rt="") must produce 0 resets & 0 unaccounted drops
        ping_local = [
            _snap(0, "dev-mac", "Mac", "claude_gpt:5h", 1.0, ""),
            _snap(300, "dev-mac", "Mac", "claude_gpt:5h", 0.9091, ""),
            _snap(600, "dev-mac", "Mac", "claude_gpt:5h", 0.9091, ""),
            _snap(900, "dev-mac", "Mac", "claude_gpt:5h", 0.9091, ""),
            _snap(1500, "dev-mac", "Mac", "claude_gpt:5h", 1.0, ""),
        ]
        ping_peer = [
            _snap(60, "dev-air", "Sink-Air", "claude_gpt:5h", 1.0, ""),
            _snap(360, "dev-air", "Sink-Air", "claude_gpt:5h", 1.0, ""),
            _snap(660, "dev-air", "Sink-Air", "claude_gpt:5h", 1.0, ""),
            _snap(960, "dev-air", "Sink-Air", "claude_gpt:5h", 1.0, ""),
        ]
        rec_ping = module.build_reconciliation(
            [],
            ping_local,
            ping_peer,
            None,
            "dev-mac",
            "Mac",
            settle_sec=300,
        )
        s_ping = rec_ping["series"][0]
        self.assertEqual(s_ping["reset_count"], 0, f"Cross-device ping-pong must not emit resets: {s_ping['episodes']}")
        self.assertEqual(s_ping["unaccounted_count"], 0, f"Cross-device ping-pong must not emit unaccounted drops: {s_ping['episodes']}")
        # since_last_change must remain anchored at base_ts (not shifted to filtered jitter dip)
        self.assertAlmostEqual(s_ping["since_last_change"]["since_ts"], base_ts, places=1)

        # 2) Trailing cross-device constant-offset dip right before real calls is denoised, while genuine same-device drop survives
        t_act = base_ts + 2000.0
        off_local = [
            _snap(0, "dev-mac", "Mac", "claude_gpt:weekly", 0.5455, "2026-12-31T05:28:00Z"),
            _snap(300, "dev-mac", "Mac", "claude_gpt:weekly", 0.5455, "2026-12-31T05:28:00Z"),
            _snap(1900, "dev-mac", "Mac", "claude_gpt:weekly", 0.5455, "2026-12-31T05:28:00Z"),
            _snap(2500, "dev-mac", "Mac", "claude_gpt:weekly", 0.3000, "2026-12-31T05:28:00Z"),
            _snap(4000, "dev-mac", "Mac", "claude_gpt:weekly", 0.2000, "2026-12-31T05:28:00Z"),  # Genuine same-device unaccounted drop (-10%)
        ]
        off_peer = [
            _snap(60, "dev-air", "Sink-Air", "claude_gpt:weekly", 0.5000, "2026-12-31T05:28:00Z"),
            _snap(360, "dev-air", "Sink-Air", "claude_gpt:weekly", 0.5000, "2026-12-31T05:28:00Z"),
            _snap(1904, "dev-air", "Sink-Air", "claude_gpt:weekly", 0.5000, "2026-12-31T05:28:00Z"),
        ]
        call_rec = {
            "ts": t_act,
            "time": datetime.fromtimestamp(t_act).astimezone(),
            "day": "2026-12-25",
            "model": "claude-opus-5-5",
            "input": 1000,
            "output": 500,
            "cache_read": 0,
            "cache_write": 0,
            "cost": 0.05,
            "duration_ms": 2000,
            "device_id": "dev-mac",
            "device_name": "Mac",
        }
        rec_off = module.build_reconciliation(
            [call_rec],
            off_local,
            off_peer,
            None,
            "dev-mac",
            "Mac",
            settle_sec=300,
        )
        s_off = rec_off["series"][0]
        unacc_eps = [e for e in s_off["episodes"] if e.get("calibration") == "unaccounted"]
        self.assertEqual(len(unacc_eps), 1, f"Only the genuine same-device drop should remain unaccounted: {s_off['episodes']}")
        self.assertAlmostEqual(unacc_eps[0]["drop_pct"], 10.0, places=1)

        # 3) Sliding reset_time at 100% idle ignored in _quota_buckets_differ & emits 0 phantom resets
        b_full_a = {"gemini:5h": {"g": "Gemini", "w": "5h", "r": 1.0, "rt": "2026-12-25T10:00:00Z"}}
        b_full_b = {"gemini:5h": {"g": "Gemini", "w": "5h", "r": 1.0, "rt": "2026-12-25T12:30:00Z"}}
        self.assertFalse(module._quota_buckets_differ(b_full_a, b_full_b))
        rec_full = module.build_reconciliation(
            [],
            [
                _snap(0, "dev-mac", "Mac", "gemini:5h", 1.0, "2026-12-25T10:00:00Z"),
                _snap(1800, "dev-mac", "Mac", "gemini:5h", 1.0, "2026-12-25T12:30:00Z"),
            ],
            [],
            None,
            "dev-mac",
            "Mac",
        )
        self.assertEqual(rec_full["series"][0]["reset_count"], 0)

        # 4) Step-right-angle reset_ts_ms includes post-reset first snapshot even when r<99.95% (anchor != "reset")
        rec_step = module.build_reconciliation(
            [],
            [
                _snap(0, "dev-mac", "Mac", "gemini:5h", 0.30, ""),
                _snap(60, "dev-mac", "Mac", "gemini:5h", 0.9990, ""),
            ],
            [],
            None,
            "dev-mac",
            "Mac",
        )
        s_step = rec_step["series"][0]
        pts_step = s_step["points"]
        self.assertEqual(len(pts_step), 2)
        self.assertEqual(len(pts_step[0]), 5)
        self.assertIn(pts_step[1][0], s_step["reset_ts_ms"], "Post-reset window start must appear in reset_ts_ms even when r<0.9995")
        self.assertNotEqual(pts_step[1][3], "reset", "Calibration anchor must stay decoupled from visual reset-step flag")

        # 5) Buffered-thinking spikes & short output (<150 tok) excluded from steady decode speed; normal Gemini stays decode
        at0 = datetime.fromtimestamp(base_ts, tz=timezone.utc)
        cands = [
            # Buffered thinking spike (Hydrogen: 1864 out, 1454 th, 410 an, ttft=11485, dur=13206 -> dec=1721, ratio=0.87)
            ("gemini-4-hydrogen-tiered-high", 2000, 1864, 50000, 0, True, False, True, at0, 1, False),
            # Short output (<150 tok, e.g. 90 answer tok over 2.5s -> 36 tok/s survivorship bias) downgraded to short_e2e
            ("gemini-4-hydrogen-tiered-high", 2000, 90, 50000, 0, False, False, True, at0 + timedelta(seconds=30), 2, False),
            # Normal steady-state Gemini decode (800 out, ttft=2000, dur=5000 -> dec=3000, 266.7 tok/s)
            ("gemini-4-hydrogen-tiered-high", 2000, 800, 50000, 0, True, False, True, at0 + timedelta(seconds=60), 3, False),
            # BYOM internal model (must preserve BYOM and block bare DB model override)
            ("MODEL_GOOGLE_GEMINI_INTERNAL_BYOM", 1000, 200, 0, 0, False, False, True, at0 + timedelta(seconds=90), 4, False),
        ]
        db_info = {
            1: {"time": at0, "input": 2000, "output": 1864, "cache_read": 50000, "thinking_tokens": 1454, "answer_tokens": 410,
                "first": at0 + timedelta(milliseconds=11485), "end": at0 + timedelta(milliseconds=13206), "model": "gemini-4-hydrogen"},
            2: {"time": at0 + timedelta(seconds=30), "input": 2000, "output": 90, "cache_read": 50000, "thinking_tokens": 0, "answer_tokens": 90,
                "first": at0 + timedelta(seconds=31), "end": at0 + timedelta(seconds=33, milliseconds=500), "model": "gemini-4-hydrogen"},
            3: {"time": at0 + timedelta(seconds=60), "input": 2000, "output": 800, "cache_read": 50000, "thinking_tokens": 200, "answer_tokens": 600,
                "first": at0 + timedelta(seconds=62), "end": at0 + timedelta(seconds=65), "model": "gemini-4-hydrogen"},
            4: {"time": at0 + timedelta(seconds=90), "input": 1000, "output": 200, "cache_read": 0, "thinking_tokens": 0, "answer_tokens": 200,
                "first": at0 + timedelta(seconds=91), "end": at0 + timedelta(seconds=93), "model": "gemini-4-neon"},
        }
        built = module._build_records_from_candidates(cands, db_info, "conv-v115", "Antigravity", "app")
        by_step = {r["step"]: r for r in built}
        self.assertEqual(by_step[1]["speed_kind"], "short_e2e")
        self.assertTrue(by_step[1]["speed_e2e"])
        self.assertEqual(by_step[2]["speed_kind"], "short_e2e")
        self.assertTrue(by_step[2]["speed_e2e"])
        self.assertEqual(by_step[3]["speed_kind"], "decode")
        self.assertAlmostEqual(by_step[3]["speed"], 800 / 3.0, places=1)
        self.assertIn("byom", by_step[4]["model"].lower(), "BYOM model must not be overwritten by bare DB model")
        self.assertIn("byom", module._resolve_synced_model("gemini-4-neon", "MODEL_GOOGLE_GEMINI_INTERNAL_BYOM").lower())

        # 6) cache_hit denominator includes cache_write & claude-4-0 pricing aliases exist
        self.assertIn("claude-opus-4-0", module.PRICES)
        self.assertIn("claude-sonnet-4-0", module.PRICES)
        fin = module.finish({
            "requests": 1, "input": 100, "output": 50, "cache_read": 300, "cache_write": 600,
            "tokens": 1050, "cost": 0.01, "cost_known": 1,
        })
        self.assertAlmostEqual(fin["cache_hit"], 0.3, places=4)
        agg_ch = module.aggregate([{
            "time": at0, "ts": at0.timestamp(), "day": at0.date().isoformat(),
            "agent": "Antigravity", "kind": "app", "conversation": "c-ch", "step": 1,
            "model": "claude-opus-4-0", "raw_model": "claude-opus-4-0", "effort": "",
            "input": 100, "output": 50, "thinking_tokens": 0, "answer_tokens": 50,
            "cache_read": 300, "cache_write": 600, "cost": 0.01,
            "ttft_ms": 0, "duration_ms": 0, "speed": 0.0, "speed_output": 0, "speed_kind": "", "speed_e2e": False,
        }], "all", "all")
        self.assertAlmostEqual(agg_ch["totals"]["cache_hit"], 0.3, places=4)
        self.assertEqual(agg_ch["series"]["ch"][0], 3000)

        # 7) Incremental parser marks unparsed trailing partial line as cacheable=False & legacy cache-key migration persists
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            partial_file = root / "transcript_full.jsonl"
            line1 = json.dumps({
                "timestamp": "2026-12-25T10:00:00Z",
                "stepIndex": 1,
                "model": "gemini-4-neon",
                "usage": {"inputTokens": 100, "outputTokens": 50},
            })
            partial_file.write_text(line1 + '\n{"timestamp":"2026-12-25T10:00:05Z","partial":true', encoding="utf-8")
            _recs_p, cacheable_p, _, _ = module._parse_file_incremental(partial_file, "conv-part", "Antigravity", "app", None, None)
            self.assertFalse(cacheable_p, "File with unparsed trailing partial line must return cacheable=False")

            # Legacy absolute-path cache-key migration must set cache_changed=True and persist relative key
            old_env = {k: os.environ.get(k) for k in ("ANTIGRAVITY_USAGE_CACHE_DIR", "ANTIGRAVITY_BRAIN_ROOT")}
            try:
                cache_dir = root / "cache"
                brain_dir = root / "brain"
                conv_dir = brain_dir / "conv-mig" / ".system_generated" / "logs"
                conv_dir.mkdir(parents=True, exist_ok=True)
                tf = conv_dir / "transcript_full.jsonl"
                tf.write_text(line1 + "\n", encoding="utf-8")
                os.environ["ANTIGRAVITY_USAGE_CACHE_DIR"] = str(cache_dir)
                os.environ["ANTIGRAVITY_BRAIN_ROOT"] = str(brain_dir)
                sig_tf = module._file_signature(tf, "conv-mig", "app")
                cache_dir.mkdir(parents=True, exist_ok=True)
                cpath = cache_dir / f"records-cache-v{module.CACHE_VERSION}.json"
                cpath.write_text(json.dumps({
                    "version": module.CACHE_VERSION,
                    "files": {str(tf): {"s": sig_tf, "a": "Antigravity", "k": "app", "c": "conv-mig", "r": []}},
                }), encoding="utf-8")
                st_mig = module.UsageStore(async_save=False)
                orig_tf_fn = module.transcript_files
                module.transcript_files = lambda: [(tf, "conv-mig", "Antigravity", "app")]  # type: ignore[assignment]
                try:
                    st_mig.load()
                    st_mig.flush_disk_cache()
                finally:
                    module.transcript_files = orig_tf_fn  # type: ignore[assignment]
                persisted = json.loads(cpath.read_text(encoding="utf-8"))
                self.assertNotIn(str(tf), persisted["files"])
                self.assertIn(module._relative_transcript_cache_key(tf), persisted["files"])
            finally:
                for k, v in old_env.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v

        # 8) MCP, Magpie service, and UI v1.1.5 structural invariants
        mcp_src = (ROOT / "scripts" / "gemini_usage_mcp.mjs").read_text(encoding="utf-8")
        svc_src = (ROOT / "magpie" / "service.mjs").read_text(encoding="utf-8")
        entry_src = (ROOT / "ui" / "mcp-entry.js").read_text(encoding="utf-8")
        dash_src = (ROOT / "ui" / "dashboard.js").read_text(encoding="utf-8")
        css_src = (ROOT / "ui" / "dashboard.css").read_text(encoding="utf-8")
        self.assertIn("cleanQuota.local_message", mcp_src)
        self.assertIn("while (settingsWritesInFlight > 0)", mcp_src)
        self.assertIn("PLUGIN_VERSION", mcp_src)
        self.assertIn("while (settingsWritesInFlight > 0)", svc_src)
        self.assertIn("__APP_VERSION__", entry_src)
        self.assertIn("ignoreAutoOff: true", entry_src)
        self.assertIn("isResetStepPt", dash_src)
        self.assertIn("hasOpenDevDropdown", dash_src)
        self.assertIn("onWindowPointerDown", dash_src)
        self.assertIn("epBoxes.find((b) => hoverX >= b.x0 && hoverX <= b.x1)", dash_src)
        self.assertIn("min-width: min(280px, calc(100vw - 36px))", css_src)
        self.assertIn("box-shadow: var(--shadow-pop)", css_src)

    def test_v116_audit_regressions(self) -> None:
        """Verify all v1.1.6 P1/P2/P3 fixes across UsageStore, Rule A/B, manifest resilience, speed/BYOM/cache_hit parity, peer isolation, MCP/Magpie services, and UI."""
        base_ts = 1766650000.0

        def _snap(off_s: float, did: str, dname: str, bk: str, r: float, rt: str = "") -> dict:
            ts = base_ts + off_s
            return {
                "ts": ts,
                "iso": datetime.fromtimestamp(ts, tz=timezone.utc).isoformat(timespec="seconds"),
                "device_id": did,
                "device_name": dname,
                "buckets": {bk: {"g": bk.split(":")[0], "w": bk.split(":")[1], "r": r, "rt": rt}},
            }

        # 1) Rule B must NOT erase uncontested newer lower values when stale replica only appeared once,
        # and current_pct / last_ts must strictly match denoised points[-1]!
        local_snaps = [
            _snap(0, "dev-a", "Mac-A", "claude_gpt:5h", 0.90, "2026-12-25T15:00:00Z"),
            _snap(60, "dev-a", "Mac-A", "claude_gpt:5h", 0.85, "2026-12-25T15:00:00Z"),
        ]
        peer_snaps = [
            _snap(30, "dev-b", "Mac-B", "claude_gpt:5h", 0.78, "2026-12-25T15:00:00Z"),
            _snap(120, "dev-b", "Mac-B", "claude_gpt:5h", 0.78, "2026-12-25T15:00:00Z"),
            _snap(240, "dev-b", "Mac-B", "claude_gpt:5h", 0.78, "2026-12-25T15:00:00Z"),
        ]
        rec_rb = module.build_reconciliation([], local_snaps, peer_snaps, None, "dev-a", "Mac-A", settle_sec=300)
        s_rb = rec_rb["series"][0]
        self.assertAlmostEqual(s_rb["current_pct"], 78.0, places=1)
        self.assertAlmostEqual(s_rb["points"][-1][1], s_rb["current_pct"], places=1)

        # 2) Rule A tightening: a real reset 2h later with intervening calls must NOT be suppressed!
        call_mid = {
            "ts": base_ts + 3600.0,
            "time": datetime.fromtimestamp(base_ts + 3600.0, tz=timezone.utc),
            "day": "2026-12-25",
            "model": "claude-opus-5-5",
            "input": 1000, "output": 500, "cache_read": 0, "cache_write": 0,
            "cost": 0.05, "duration_ms": 2000, "device_id": "dev-a", "device_name": "Mac-A",
        }
        rec_ra = module.build_reconciliation(
            [call_mid],
            [_snap(3700, "dev-a", "Mac-A", "claude_gpt:5h", 0.82, "")],
            [
                _snap(0, "dev-b", "Mac-B", "claude_gpt:5h", 1.0, ""),
                _snap(7200, "dev-b", "Mac-B", "claude_gpt:5h", 1.0, ""),  # real reset 2h later
            ],
            None, "dev-a", "Mac-A", settle_sec=300,
        )
        self.assertEqual(rec_ra["series"][0]["reset_count"], 1, "Genuine reset after intervening call and >1h must survive Rule A")

        # 3) UsageStore.load() must NOT drop parsed records when unchanged=True disagrees with prev_entry[1],
        # and peer manifest with malformed updated_ts must not crash _refresh_merged_view
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old_env = {k: os.environ.get(k) for k in ("ANTIGRAVITY_USAGE_CACHE_DIR", "ANTIGRAVITY_BRAIN_ROOT")}
            try:
                cache_dir = root / "cache"
                brain_dir = root / "brain"
                conv_dir = brain_dir / "conv-v116" / ".system_generated" / "logs"
                conv_dir.mkdir(parents=True, exist_ok=True)
                tf = conv_dir / "transcript_full.jsonl"
                l1 = json.dumps({
                    "source": "MODEL", "created_at": "2026-12-01T10:00:00Z", "step_index": 1, "model": "gemini-4-neon",
                    "input_tokens": 100, "output_tokens": 50, "cache_read_tokens": 300, "cache_write_tokens": 600,
                })
                tf.write_text(l1 + "\n", encoding="utf-8")
                os.environ["ANTIGRAVITY_USAGE_CACHE_DIR"] = str(cache_dir)
                os.environ["ANTIGRAVITY_BRAIN_ROOT"] = str(brain_dir)

                # Malformed peer manifest updated_ts + peer device_id pinning test
                peers_dir = cache_dir / "sync-peers"
                peers_dir.mkdir(parents=True, exist_ok=True)
                (peers_dir / "device_peer01.json").write_text(json.dumps({
                    "device_id": "peer01",
                    "device_name": "PeerMac",
                    "platform": "Darwin-" + "x" * 100,
                    "updated_ts": "not-a-number",
                    "updated_at": "2026-12-25T10:00:00Z" + "z" * 100,
                }), encoding="utf-8")
                spoof_v2 = {
                    "v": 2, "u": "ms", "dev": "spoofed_other_dev", "devn": "Spoof",
                    "d": {"ag": ["Antigravity"], "k": ["app"], "m": ["gemini-4-neon"], "rm": ["gemini-4-neon"], "spk": ["decode", ""]},
                    "g": [["c1", 0, 0, 2, int(base_ts * 1000)]],
                    "c": [
                        [0, 10000], [1, 1], [0, 0], [0, 0], [100, 100], [1864, 500],
                        [1454, 0], [0, 0], [0, 0], [11485, 1000], [13206, 4000], [0, 1],
                    ],
                }
                (peers_dir / "usage_peer01_2026-12.jsonl.gz").write_bytes(gzip.compress(json.dumps(spoof_v2).encode("utf-8")))

                st = module.UsageStore(async_save=False)
                orig_tf = module.transcript_files
                module.transcript_files = lambda: [(tf, "conv-v116", "Antigravity", "cli")]  # type: ignore[assignment]
                try:
                    recs1, _, _, _ = st.load()
                    self.assertEqual(len(recs1), 1)
                    # Copy-on-write check on sig_only_changed
                    k_rel = module._relative_transcript_cache_key(tf)
                    orig_ser = st._serialized[k_rel]
                    with tf.open("a", encoding="utf-8") as fh_a:
                        fh_a.write(" ")
                    recs1b, _, _, _ = st.load()
                    self.assertEqual(len(recs1b), 1)
                    self.assertIsNot(st._serialized[k_rel], orig_ser, "_serialized[key] must use copy-on-write on sig_only_changed")
                    # Simulate stale _entries[key] (empty) while _tail_state already holds 1 record
                    old_sig = st._entries[k_rel][0]
                    st._entries[k_rel] = (old_sig, [])
                    st._dedup_cache = ([], 1, 0, 0)
                    # Append trailing whitespace so file signature changes while _parse_file_incremental returns unchanged=True
                    with tf.open("a", encoding="utf-8") as fh_a:
                        fh_a.write("   ")
                    recs2, _, _, _ = st.load()
                    self.assertEqual(len(recs2), 1, "UsageStore.load() must detect entry_matches mismatch and NOT silently drop records")
                    self.assertEqual(len(st._entries[k_rel][1]), 1)

                    # Complete JSON appended without trailing newline must be parsed with cacheable=True & zero dup after \n
                    l2 = json.dumps({
                        "source": "MODEL", "created_at": "2026-12-01T10:01:00Z", "step_index": 2, "model": "gemini-4-neon",
                        "input_tokens": 200, "output_tokens": 80,
                    })
                    tf.write_text(l1 + "\n", encoding="utf-8")
                    _, _, _, tail_a = module._parse_file_incremental(tf, "conv-v116", "Antigravity", "cli", None, None)
                    with tf.open("a", encoding="utf-8") as fh_a:
                        fh_a.write(l2)  # no trailing newline
                    recs_nonl, cacheable_nonl, _, tail_b = module._parse_file_incremental(tf, "conv-v116", "Antigravity", "cli", tail_a, None)
                    self.assertTrue(cacheable_nonl)
                    self.assertEqual(len(recs_nonl), 2)
                    with tf.open("a", encoding="utf-8") as fh_a:
                        fh_a.write("\n")
                    recs_after_nl, _, _, _ = module._parse_file_incremental(tf, "conv-v116", "Antigravity", "cli", tail_b, None)
                    self.assertEqual(len(recs_after_nl), 2, "Appending newline after previously parsed tail line must NOT duplicate record")

                    # Merged view must handle malformed peer updated_ts, pin peer device_id, enforce buffered-thinking & empty-spk speed guards
                    st._refresh_merged_view(recs2, "local01", "LocalMac")
                    peer_recs = [r for r in st._all_merged_sorted if r["device_id"] == "peer01"]
                    self.assertEqual(len(peer_recs), 2, "Peer records must be pinned to filename device_id peer01")
                    self.assertEqual(peer_recs[0]["speed_kind"], "short_e2e", "Buffered thinking spike in v2 shard must downgrade to short_e2e")
                    self.assertEqual(peer_recs[1]["speed"], 0.0, "Empty speed_kind in v2 shard must NOT invent decode speed")
                    peer_dev_stat = next(d for d in st._devices_summary if d["device_id"] == "peer01")
                    self.assertLessEqual(len(peer_dev_stat["platform"]), 48)
                finally:
                    module.transcript_files = orig_tf  # type: ignore[assignment]
            finally:
                for k, v in old_env.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v

        # 4) Legacy v1 speed cap, slashless BYOM isolation, and markdown() cache_hit denominator with cache_write
        v1_bad_sp = module._sync_row_to_record(
            {"ts": base_ts, "m": "gemini-4-neon", "in": 100, "out": 500, "sp": 9999.0, "spo": 500, "spk": "decode"},
            "peer02", "Peer2", pin_device_id=True,
        )
        assert v1_bad_sp is not None
        self.assertEqual(v1_bad_sp["speed"], 0.0)
        self.assertEqual(v1_bad_sp["device_id"], "peer02")
        self.assertFalse(module.is_antigravity_builtin_model("MODEL_GOOGLE_GEMINI_INTERNAL_BYOM"))
        self.assertFalse(module._model_matches_quota_group("MODEL_GOOGLE_GEMINI_INTERNAL_BYOM", "gemini"))

        at_md = datetime.fromtimestamp(base_ts, tz=timezone.utc)
        agg_md = module.aggregate([{
            "time": at_md, "ts": at_md.timestamp(), "day": at_md.date().isoformat(),
            "agent": "Antigravity", "kind": "app", "conversation": "c-md", "step": 1,
            "model": "claude-opus-4-0", "raw_model": "claude-opus-4-0", "effort": "",
            "input": 100, "output": 50, "thinking_tokens": 0, "answer_tokens": 50,
            "cache_read": 300, "cache_write": 600, "cost": 0.01,
            "ttft_ms": 0, "duration_ms": 0, "speed": 0.0, "speed_output": 0, "speed_kind": "", "speed_e2e": False,
        }], "all", "all")
        md_out = module.markdown(agg_md, 1, 0, 0)
        self.assertIn("30.00%", md_out)
        self.assertNotIn("75.00%", md_out)

        # 5) Service, MCP, and UI v1.1.6 structural invariants
        mcp_src = (ROOT / "scripts" / "gemini_usage_mcp.mjs").read_text(encoding="utf-8")
        svc_src = (ROOT / "magpie" / "service.mjs").read_text(encoding="utf-8")
        entry_src = (ROOT / "ui" / "mcp-entry.js").read_text(encoding="utf-8")
        magpie_entry_src = (ROOT / "ui" / "magpie-entry.js").read_text(encoding="utf-8")
        dash_src = (ROOT / "ui" / "dashboard.js").read_text(encoding="utf-8")
        self.assertIn("setMicroCache(resolvedKey, data)", mcp_src)
        self.assertIn("async function queryQuota(", mcp_src)
        self.assertIn("async function runDriveSync(", mcp_src)
        self.assertIn("function sanitizeMsgPaths(", svc_src)
        self.assertIn("actualPort === 80", svc_src)
        self.assertIn("async function queryQuota(", svc_src)
        self.assertIn("async function runDriveSync(", svc_src)
        self.assertIn("runAfterConnect", entry_src)
        self.assertIn("retryWhenReady: true", entry_src)
        self.assertIn("if (!reloadingForToken)", magpie_entry_src)
        self.assertIn("pendingDeferredRender", dash_src)
        self.assertIn("pendingHydration", dash_src)
        self.assertIn("deferQuotaRefresh", dash_src)
        self.assertIn('(data.device || "all") !== (state.device || "all")', dash_src)
        self.assertIn("p.y < topY - 2 || p.y > topBaseY + 2", dash_src)
        self.assertIn("const den = inputAll;", dash_src)
        self.assertIn("const hitDen = inp + cr + cw;", dash_src)

    def test_v117_round7_audit_regressions(self) -> None:
        """Verify all v1.1.7 Round 7 fixes: zlib import & deflate-corrupt peer isolation, disabled-sync force guard, 9999-12-31 custom date, path redaction, epoch coalescing, and bucketed bar totals."""
        # 1) zlib imported + deflate-corrupt peer .jsonl.gz isolated cleanly in _load_peer_sync_files & _sync_google_drive_locked
        self.assertTrue(hasattr(module, "zlib"))
        # Valid 10-byte gzip header + garbage deflate bytes -> raises zlib.error!
        corrupt_deflate_gz = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\xff\xff\xff\xff\x00\x00\x00\x00\x00\x00\x00"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old_env = {
                k: os.environ.get(k)
                for k in ("ANTIGRAVITY_USAGE_CACHE_DIR", "ANTIGRAVITY_BRAIN_ROOT", "ANTIGRAVITY_GDRIVE_BIN")
            }
            orig_retry_delays = module.DRIVE_SYNC_NETWORK_RETRY_DELAYS
            try:
                module.DRIVE_SYNC_NETWORK_RETRY_DELAYS = ()
                module._DRIVE_SYNC_STATE_CACHE = (None, None)
                module._SETTINGS_CACHE = (None, dict(module.DEFAULT_UI_SETTINGS))
                cache_dir = root / "cache"
                peers_dir = cache_dir / "sync-peers"
                peers_dir.mkdir(parents=True, exist_ok=True)
                os.environ["ANTIGRAVITY_USAGE_CACHE_DIR"] = str(cache_dir)
                os.environ["ANTIGRAVITY_BRAIN_ROOT"] = str(root / "brain")

                (peers_dir / "usage_badpeer_2026-12.jsonl.gz").write_bytes(corrupt_deflate_gz)
                (peers_dir / "quota_badpeer_2026-12.jsonl.gz").write_bytes(corrupt_deflate_gz)
                precs, pquota, _mans = module._load_peer_sync_files("local-self")
                self.assertEqual(precs, [])
                self.assertEqual(pquota, [])

                # 2) sync_google_drive(force=True) must NOT invoke gdrive when drive_sync_enabled=False
                gd_log = root / "gd_calls.log"
                fake_gd = root / "gdrive"
                fake_gd.write_text(
                    "#!/usr/bin/env python3\n"
                    "import json, sys\n"
                    f"with open({str(gd_log)!r}, 'a') as f: f.write(' '.join(sys.argv[1:]) + '\\n')\n"
                    "if 'search' in sys.argv: print(json.dumps([{'id':'fid-r7','name':'AntigravityGeminiUsage'}]))\n"
                    "elif 'ls' in sys.argv: print(json.dumps([{'id':'f-bad','name':'usage_bad02_2026-12.jsonl.gz','modifiedTime':'2026-12-28T00:00:00Z'}]))\n"
                    "elif 'download' in sys.argv:\n"
                    "  out = sys.argv[sys.argv.index('--output') + 1] if '--output' in sys.argv else sys.argv[-1]\n"
                    f"  open(out, 'wb').write({corrupt_deflate_gz!r})\n"
                    "else: print(json.dumps({'id':'u-r7'}))\n",
                    encoding="utf-8",
                )
                fake_gd.chmod(0o755)
                os.environ["ANTIGRAVITY_GDRIVE_BIN"] = str(fake_gd)

                module.save_ui_settings({"drive_sync_enabled": False, "drive_sync_interval_sec": 600})
                res_disabled = module.sync_google_drive(force=True)
                self.assertEqual(res_disabled["status"], "disabled")
                self.assertFalse(gd_log.exists(), "force=True must NOT invoke gdrive while drive_sync_enabled=False")

                # 3) Enable sync and verify corrupt downloaded peer .jsonl.gz is isolated cleanly (no NameError, no .tmp leak)
                module.save_ui_settings({"drive_sync_enabled": True, "drive_sync_interval_sec": 0})
                res_ok = module.sync_google_drive(force=True)
                self.assertEqual(res_ok["status"], "ok")
                leaked_tmps = list(peers_dir.glob(".peer-*.tmp"))
                self.assertEqual(leaked_tmps, [], "Corrupt peer download must clean up temp file without NameError")

                # 4) Extreme custom end_date=9999-12-31 must not raise OverflowError in aggregate() or aggregate_indexed()
                now_dt = datetime(2026, 12, 28, 12, 0, 0, tzinfo=timezone.utc).astimezone()
                rec_one = {
                    "time": now_dt, "ts": now_dt.timestamp(), "day": now_dt.date().isoformat(),
                    "agent": "Antigravity", "kind": "app", "conversation": "c-max", "step": 1,
                    "model": "gemini-4-neon", "raw_model": "gemini-4-neon", "effort": "",
                    "input": 100, "output": 50, "thinking_tokens": 0, "answer_tokens": 50,
                    "cache_read": 0, "cache_write": 0, "cost": 0.01,
                    "ttft_ms": 0, "duration_ms": 0, "speed": 0.0, "speed_output": 0, "speed_kind": "", "speed_e2e": False,
                }
                agg_max = module.aggregate([rec_one], "custom", "all", start_date="2026-01-01", end_date="9999-12-31")
                self.assertEqual(agg_max["totals"]["requests"], 1)
                agg_idx = module.aggregate_indexed(
                    [rec_one], [rec_one["ts"]], None, {}, now_dt, "custom", "all",
                    start_date="2026-01-01", end_date="9999-12-31",
                )
                self.assertEqual(agg_idx["totals"]["requests"], 1)
            finally:
                module.DRIVE_SYNC_NETWORK_RETRY_DELAYS = orig_retry_delays
                module._DRIVE_SYNC_STATE_CACHE = (None, None)
                module._SETTINGS_CACHE = (None, dict(module.DEFAULT_UI_SETTINGS))
                for k, v in old_env.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v

        # 5) Service path redaction (spaces + /Library/ + /Volumes/ + C:/), epoch coalescing, and bucketed bar totals
        svc_src = (ROOT / "magpie" / "service.mjs").read_text(encoding="utf-8")
        mcp_src = (ROOT / "scripts" / "gemini_usage_mcp.mjs").read_text(encoding="utf-8")
        dash_src = (ROOT / "ui" / "dashboard.js").read_text(encoding="utf-8")
        self.assertIn("const ABS_PATH_RE =", svc_src)
        self.assertIn("quotaInflightEpoch === settingsEpoch", svc_src)
        self.assertIn("syncInflightEpoch === settingsEpoch", svc_src)
        self.assertIn("quotaInflightEpoch === settingsEpoch", mcp_src)
        self.assertIn("syncInflightEpoch === settingsEpoch", mcp_src)
        self.assertIn('state.chartType !== "bar" && (metric === "tokens" || metric === "cost")', dash_src)
        self.assertIn("(decoded.bucketed && !isInstant)", dash_src)
        # Verify sanitizeMsgPaths actually redacts quoted spaces, /Volumes/, /Library/, and C:/ in Node
        res_san = subprocess.run(
            [
                "node", "-e",
                "const fs = require('fs'); const s = fs.readFileSync(process.argv[1], 'utf8');"
                "const m = s.match(/const ABS_PATH_RE = [^;]+;\\s*function sanitizeMsgPaths[\\s\\S]*?\\n\\}/);"
                "const fn = new Function(m[0] + '; return sanitizeMsgPaths;')();"
                "const out = fn('File \"/Users/Jane Doe/Library/Application Support/a.db\" and /Volumes/Disk/x and C:/Program Files/a.txt');"
                "if (out.includes('Jane') || out.includes('Volumes') || out.includes('Program')) { console.error(out); process.exit(1); }"
                "console.log('SAN_OK:', out);",
                str(ROOT / "magpie" / "service.mjs"),
            ],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(res_san.returncode, 0, res_san.stderr or res_san.stdout)

    def test_v118_non_done_error_canceled_speed_excluded(self) -> None:
        """Non-DONE (ERROR/CANCELED) calls must count tokens & cost normally but tag speed as error_e2e and exclude it from steady speed stats."""
        import sqlite3
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / ".gemini" / "antigravity"
            conv_id = "v118-error-speed"
            jf = root / "brain" / conv_id / ".system_generated" / "logs" / "transcript_full.jsonl"
            jf.parent.mkdir(parents=True)
            t0 = 1_798_300_000

            def vi(val: int) -> bytes:
                out = bytearray()
                while True:
                    b = val & 0x7F
                    val >>= 7
                    if val:
                        out.append(b | 0x80)
                    else:
                        out.append(b)
                        return bytes(out)

            def fb(field: int, payload: bytes) -> bytes:
                return vi((field << 3) | 2) + vi(len(payload)) + payload

            def fv(field: int, val: int) -> bytes:
                return vi(field << 3) + vi(val)

            def ts_msg(sec: int, ns: int = 0) -> bytes:
                return fv(1, sec) + (fv(2, ns) if ns else b"")

            def step_blob(created, first, ended, inp, out, cr, resp_id, gen_idx, think_tok, ans_tok):
                usage = (
                    fv(2, inp)
                    + fv(3, out)
                    + fv(5, cr)
                    + fv(9, think_tok)
                    + fv(10, ans_tok)
                    + fb(11, resp_id.encode("utf-8"))
                )
                return (
                    fb(1, ts_msg(*created))
                    + (fb(6, ts_msg(*first)) if first else b"")
                    + (fb(7, ts_msg(*ended)) if ended else b"")
                    + fb(9, usage)
                    + fb(20, fv(3, gen_idx))
                )

            entries = [
                # 1. Normal DONE request: 1200 out / 4s decode = 300 tok/s
                {
                    "step_index": 1,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "status": "DONE",
                    "created_at": datetime.fromtimestamp(t0, timezone.utc).isoformat(),
                    "model": "gemini-4-helium-xhigh",
                    "input_tokens": 1000,
                    "cache_read_tokens": 10000,
                    "output_tokens": 1200,
                    "thinking": "streamed summary",
                    "content": "clean answer",
                },
                # 2. ERROR hung timeout: 248 thinking tok, ttft=20s, dur=220s -> would be 1.24 tok/s if included!
                {
                    "step_index": 2,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "status": "ERROR",
                    "error_code": 2,
                    "created_at": datetime.fromtimestamp(t0 + 60, timezone.utc).isoformat(),
                    "model": "gemini-4-helium-xhigh",
                    "input_tokens": 2000,
                    "cache_read_tokens": 20000,
                    "output_tokens": 248,
                    "thinking": "hung thinking before stream drop",
                },
                # 3. CANCELED mid-stream: 800 out, ttft=10s, dur=60s -> excluded as error_e2e
                {
                    "step_index": 3,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "status": "CANCELED",
                    "created_at": datetime.fromtimestamp(t0 + 360, timezone.utc).isoformat(),
                    "model": "gemini-4-helium-xhigh",
                    "input_tokens": 1500,
                    "cache_read_tokens": 15000,
                    "output_tokens": 800,
                    "thinking": "partial summary",
                    "content": "partial reply",
                },
                # 4. Omitted status (legacy/compat): 600 out / 2s decode = 300 tok/s -> still counted normally
                {
                    "step_index": 4,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "created_at": datetime.fromtimestamp(t0 + 480, timezone.utc).isoformat(),
                    "model": "gemini-4-helium-xhigh",
                    "input_tokens": 500,
                    "cache_read_tokens": 5000,
                    "output_tokens": 600,
                    "thinking": "legacy summary",
                    "content": "legacy reply",
                },
                # 5. ERROR on pure tool call: still error_e2e, ttft_ms=0
                {
                    "step_index": 5,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "status": "ERROR",
                    "error_code": 4,
                    "created_at": datetime.fromtimestamp(t0 + 600, timezone.utc).isoformat(),
                    "model": "gemini-4-helium-xhigh",
                    "input_tokens": 500,
                    "cache_read_tokens": 5000,
                    "output_tokens": 100,
                    "tool_calls": [{"name": "read_file"}],
                },
            ]
            jf.write_text("\n".join(json.dumps(e) for e in entries), encoding="utf-8")

            db = root / "conversations" / f"{conv_id}.db"
            db.parent.mkdir(parents=True)
            con = sqlite3.connect(db)
            con.execute("PRAGMA journal_mode=WAL")
            con.execute("CREATE TABLE steps (idx integer PRIMARY KEY, step_type integer, metadata blob)")
            con.execute("CREATE TABLE gen_metadata (idx integer PRIMARY KEY, data blob)")
            con.execute("INSERT INTO gen_metadata VALUES (0, ?)", (fb(1, fb(19, b"gemini-4-helium")),))
            con.execute("INSERT INTO steps VALUES (1, 15, ?)", (step_blob((t0, 0), (t0 + 5, 0), (t0 + 9, 0), 1000, 1200, 10000, "e-1", 0, 400, 800),))
            con.execute("INSERT INTO steps VALUES (2, 15, ?)", (step_blob((t0 + 60, 0), (t0 + 80, 0), (t0 + 280, 0), 2000, 248, 20000, "e-2", 0, 248, 0),))
            con.execute("INSERT INTO steps VALUES (3, 15, ?)", (step_blob((t0 + 360, 0), (t0 + 370, 0), (t0 + 420, 0), 1500, 800, 15000, "e-3", 0, 200, 600),))
            con.execute("INSERT INTO steps VALUES (4, 15, ?)", (step_blob((t0 + 480, 0), (t0 + 483, 0), (t0 + 485, 0), 500, 600, 5000, "e-4", 0, 200, 400),))
            con.execute("INSERT INTO steps VALUES (5, 15, ?)", (step_blob((t0 + 600, 0), (t0 + 610, 0), (t0 + 700, 0), 500, 100, 5000, "e-5", 0, 0, 100),))
            con.commit()
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            con.close()
            for suf in ("-wal", "-shm"):
                p = Path(f"{db}{suf}")
                if p.exists():
                    p.unlink()

            recs, cacheable = module._parse_file_checked(jf, conv_id, "Antigravity", "app")
            self.assertTrue(cacheable)
            recs.sort(key=lambda r: r["step"])
            self.assertEqual(len(recs), 5)

            # Step 1 (DONE) & Step 4 (omitted status) remain steady decode @ 300 tok/s
            self.assertEqual(recs[0]["speed_kind"], "decode")
            self.assertFalse(recs[0]["speed_e2e"])
            self.assertAlmostEqual(recs[0]["speed"], 300.0, places=1)
            self.assertEqual(recs[3]["speed_kind"], "decode")
            self.assertFalse(recs[3]["speed_e2e"])
            self.assertAlmostEqual(recs[3]["speed"], 300.0, places=1)

            # Steps 2, 3, 5 (ERROR / CANCELED) are error_e2e, speed_e2e=True, tokens & cost preserved
            for idx, exp_ttft, exp_sp in [(1, 20000, 248 / 220.0), (2, 10000, 800 / 60.0), (4, 0, 100 / 100.0)]:
                r = recs[idx]
                self.assertEqual(r["speed_kind"], "error_e2e")
                self.assertTrue(r["speed_e2e"])
                self.assertEqual(r["ttft_ms"], exp_ttft)
                self.assertAlmostEqual(r["speed"], exp_sp, places=2)
                self.assertGreater(r["cost"], 0.0)

            # Aggregate & aggregate_indexed both exclude all 3 error_e2e calls from avg_speed & series, keep all tokens/cost
            agg = module.aggregate(recs, "all", "all")
            self.assertEqual(agg["totals"]["requests"], 5)
            self.assertEqual(agg["totals"]["output"], 1200 + 248 + 800 + 600 + 100)
            self.assertAlmostEqual(agg["totals"]["avg_speed"], 300.0, places=1)
            self.assertEqual(agg["totals"]["speed_count"], 2)
            self.assertEqual(agg["totals"]["speed_e2e_excluded"], 3)
            self.assertEqual(agg["totals"]["speed_error_excluded"], 3)
            self.assertEqual(agg["totals"]["speed_tool_excluded"], 0)
            self.assertEqual(agg["totals"]["speed_short_excluded"], 0)
            self.assertEqual(agg["series"]["sp"], [300, 0, 0, 300, 0])

            now_dt = datetime.fromtimestamp(t0 + 900, timezone.utc).astimezone()
            agg_idx = module.aggregate_indexed(recs, [r["ts"] for r in recs], None, {}, now_dt, "all", "all")
            self.assertAlmostEqual(agg_idx["totals"]["avg_speed"], 300.0, places=1)
            self.assertEqual(agg_idx["totals"]["speed_error_excluded"], 3)
            self.assertEqual(agg_idx["totals"]["speed_e2e_excluded"], 3)
            self.assertEqual(agg_idx["models"][0]["speed_error_excluded"], 3)
            self.assertAlmostEqual(agg_idx["models"][0]["avg_speed"], 300.0, places=1)

            # Disk cache roundtrip preserves error_e2e identically
            packed = module._serialize_records_compact([1, 2, 3, 4, 5, 6], "Antigravity", "app", conv_id, recs)
            _, unpacked = module._deserialize_entry_compact(packed)
            agg_cached = module.aggregate(unpacked, "all", "all")
            self.assertAlmostEqual(agg_cached["totals"]["avg_speed"], 300.0, places=1)
            self.assertEqual(agg_cached["totals"]["speed_error_excluded"], 3)

            # Drive sync v2 columnar shard roundtrip preserves error_e2e identically
            raw_v2 = module._encode_usage_shard_v2(recs, "dev-a", "Dev A")
            decoded_v2 = module._decode_usage_shard_v2(json.loads(raw_v2.decode("utf-8")), "dev-a", "Dev A")
            decoded_v2.sort(key=lambda r: r["step"])
            self.assertEqual([r["speed_kind"] for r in decoded_v2], ["decode", "error_e2e", "error_e2e", "decode", "error_e2e"])
            self.assertEqual([r["speed_e2e"] for r in decoded_v2], [False, True, True, False, True])
            agg_sync = module.aggregate(decoded_v2, "all", "all")
            self.assertAlmostEqual(agg_sync["totals"]["avg_speed"], 300.0, places=1)
            self.assertEqual(agg_sync["totals"]["speed_error_excluded"], 3)

            # Markdown footnote & dashboard UI wiring
            md = module.markdown(agg, 1, 0, 0)
            self.assertIn("异常/中断 3", md)
            dash_src = (ROOT / "ui" / "dashboard.js").read_text(encoding="utf-8")
            self.assertIn('speedKind === "error_e2e"', dash_src)
            self.assertIn("speed_error_excluded", dash_src)

            # Survivorship-bias guard (v1.1.10): decode_answer with <150 answer tokens downgrades to short_e2e both locally and on v2 sync decode
            sp_short, spo_short, e2e_short = module._reconstruct_speed_fields(181, 7890, 10515, 91, 90, "decode_answer")
            self.assertTrue(e2e_short)
            self.assertAlmostEqual(sp_short, 181 / 10.515, places=1)
            sp_ok, spo_ok, e2e_ok = module._reconstruct_speed_fields(240, 7000, 9000, 60, 180, "decode_answer")
            self.assertFalse(e2e_ok)
            self.assertEqual(spo_ok, 180)
            self.assertAlmostEqual(sp_ok, 90.0, places=1)

    def test_v1111_round8_audit_regressions(self) -> None:
        """Verify all v1.1.11 Round 8 fixes across error_e2e duration/TTFT exclusion, weighted bucket series, step_slots monotonic keys, quota ts bounds, v1 sync revalidation, volatile cache dedup, MCP/UI invariants, and logo IDs."""
        import sqlite3
        base_ts = 1_798_350_000.0
        at0 = datetime.fromtimestamp(base_ts, tz=timezone.utc).astimezone()

        # 1) error_e2e excludes ttft_ms & duration_ms from avg_ttft_ms, avg_duration_ms, and series.tf/dur (even when out==0), while preserving them on requests
        r_ok = {
            "time": at0, "ts": base_ts, "day": at0.date().isoformat(),
            "agent": "Antigravity", "kind": "app", "conversation": "c-r8", "step": 1,
            "model": "gemini-4-helium", "raw_model": "gemini-4-helium", "effort": "",
            "input": 1000, "output": 800, "thinking_tokens": 200, "answer_tokens": 600,
            "cache_read": 5000, "cache_write": 0, "cost": 0.01,
            "ttft_ms": 5000, "duration_ms": 9000, "speed": 200.0, "speed_output": 800,
            "speed_kind": "decode", "speed_e2e": False,
        }
        r_err_hung = {
            **r_ok, "time": at0 + timedelta(seconds=60), "ts": base_ts + 60, "step": 2,
            "output": 248, "thinking_tokens": 248, "answer_tokens": 0,
            "ttft_ms": 22000, "duration_ms": 220000, "speed": 248 / 220.0, "speed_output": 0,
            "speed_kind": "error_e2e", "speed_e2e": True,
        }
        r_err_zero = {
            **r_ok, "time": at0 + timedelta(seconds=120), "ts": base_ts + 120, "step": 3,
            "output": 0, "thinking_tokens": 0, "answer_tokens": 0,
            "ttft_ms": 11000, "duration_ms": 11000, "speed": 0.0, "speed_output": 0,
            "speed_kind": "error_e2e", "speed_e2e": False,
        }
        agg = module.aggregate([r_ok, r_err_hung, r_err_zero], "all", "all")
        self.assertEqual(agg["totals"]["avg_ttft_ms"], 5000)
        self.assertEqual(agg["totals"]["ttft_count"], 1)
        self.assertEqual(agg["totals"]["avg_duration_ms"], 9000)
        self.assertEqual(agg["totals"]["duration_count"], 1)
        self.assertEqual(agg["series"]["tf"], [5000, 0, 0])
        self.assertEqual(agg["series"]["dur"], [9000, 0, 0])
        self.assertEqual(agg["requests"][0]["duration_ms"], 11000)  # preserved in Requests table!

        now_dt = datetime.fromtimestamp(base_ts + 300, tz=timezone.utc).astimezone()
        agg_idx = module.aggregate_indexed([r_ok, r_err_hung, r_err_zero], [r_ok["ts"], r_err_hung["ts"], r_err_zero["ts"]], None, {}, now_dt, "all", "all")
        self.assertEqual(agg_idx["totals"]["avg_ttft_ms"], 5000)
        self.assertEqual(agg_idx["totals"]["avg_duration_ms"], 9000)

        # Drive v2 roundtrip preserves error_e2e even when output==0
        raw_v2 = module._encode_usage_shard_v2([r_ok, r_err_hung, r_err_zero], "dev-r8", "Dev R8")
        dec_v2 = module._decode_usage_shard_v2(json.loads(raw_v2.decode("utf-8")), "dev-r8", "Dev R8")
        dec_v2.sort(key=lambda r: r["step"])
        self.assertEqual([r["speed_kind"] for r in dec_v2], ["decode", "error_e2e", "error_e2e"])
        agg_v2 = module.aggregate(dec_v2, "all", "all")
        self.assertEqual(agg_v2["totals"]["avg_duration_ms"], 9000)

        # 2) Bucketed series.sp uses decode-duration weighted speed, NOT unweighted arithmetic mean
        # Build > SERIES_BUCKET_THRESHOLD records in one bucket: 4000 fast short (300 tok / 1s = 300 tok/s) + 10 slow long (2000 tok / 40s = 50 tok/s)
        # Unweighted mean ~299 tok/s; decode-duration weighted = (4000*300 + 10*2000)/(4000*1 + 10*40) = 1220000/4400 = 277.3 -> 277!
        # Even sharper: 4001 records where 2000 are 300 tok / 1s (300 tok/s) and 2001 are 4000 tok / 40s (100 tok/s)
        # Unweighted = 200, weighted = (600000 + 8004000) / (2000 + 80040) = 8604000 / 82040 = 104.9 -> 105!
        b_recs = []
        for i in range(4001):
            is_fast = i < 2000
            out_v = 300 if is_fast else 4000
            dec_v = 1000 if is_fast else 40000
            ts_i = base_ts + (i % 30)  # all inside first 60s bucket, plus 1 tail at +120s
            if i == 4000:
                ts_i = base_ts + 120
            b_recs.append({
                "time": datetime.fromtimestamp(ts_i, tz=timezone.utc).astimezone(),
                "ts": ts_i, "day": at0.date().isoformat(), "agent": "Antigravity", "kind": "app",
                "conversation": "c-bkt", "step": i, "model": "gemini-4-neon", "raw_model": "gemini-4-neon", "effort": "",
                "input": 100, "output": out_v, "thinking_tokens": 0, "answer_tokens": out_v,
                "cache_read": 0, "cache_write": 0, "cost": 0.001,
                "ttft_ms": 1000, "duration_ms": 1000 + dec_v,
                "speed": out_v / (dec_v / 1000.0), "speed_output": out_v, "speed_kind": "decode", "speed_e2e": False,
            })
        ser_b = module._build_series(b_recs, ["gemini-4-neon"])
        self.assertTrue(ser_b["bucketed"])
        self.assertLess(ser_b["sp"][0], 115, f"Bucket speed must be duration-weighted (~105), got unweighted {ser_b['sp'][0]}")

        # 3) step_slots monotonic keys never overwrite distinct calls on same step_index, and ERROR/DONE within 5s don't evict each other
        cands_slot = [
            ("gemini-4-neon", 100, 50, 0, 0, False, False, True, at0, 10, False, False),
            ("gemini-4-neon", 100, 80, 0, 0, False, False, True, at0 + timedelta(seconds=20), 10, False, False),
            ("gemini-4-neon", 100, 50, 0, 0, False, False, True, at0, 10, False, False),  # DB-matched for t0
            ("gemini-4-neon", 100, 90, 0, 0, False, False, True, at0 + timedelta(seconds=40), 10, False, False),
            # ERROR then DONE within 2s on step 11 -> both kept!
            ("gemini-4-neon", 100, 60, 0, 0, False, False, True, at0 + timedelta(seconds=60), 11, False, True),
            ("gemini-4-neon", 100, 200, 0, 0, False, False, True, at0 + timedelta(seconds=62), 11, False, False),
        ]
        db_slot = {
            10: {"time": at0, "input": 100, "output": 50, "cache_read": 0, "response": "resp-t0", "model": "gemini-4-neon"},
        }
        built_slot = module._build_records_from_candidates(cands_slot, db_slot, "conv-slot", "Antigravity", "app")
        s10_outs = sorted(r["output"] for r in built_slot if r["step"] == 10)
        self.assertEqual(s10_outs, [50, 80, 90], "Monotonic step_slots must preserve all 3 distinct calls")
        s11_recs = sorted([r for r in built_slot if r["step"] == 11], key=lambda r: r["output"])
        self.assertEqual([(r["output"], r["speed_kind"]) for r in s11_recs], [(60, "error_e2e"), (200, "")])

        # 4) _parse_quota_history_lines survives out-of-range ms timestamp without crashing
        q_parsed = module._parse_quota_history_lines([
            json.dumps({"ts": 1_798_556_800_000, "buckets": {"gemini:5h": {"r": 0.9}}}),  # invalid ms ts
            json.dumps({"ts": base_ts, "buckets": {"gemini:5h": {"r": 0.85}}}),
        ], fallback_device_id="dev-a")
        self.assertEqual(len(q_parsed), 1)
        self.assertAlmostEqual(q_parsed[0]["ts"], base_ts, places=1)

        # 5) Legacy v1 peer row with sp=420 on short 40-tok output revalidates to short_e2e (<150 tok)
        v1_rec = module._sync_row_to_record({
            "ts": base_ts, "m": "gemini-4-neon", "in": 100, "out": 40, "th": 0, "an": 40,
            "ttft": 2000, "dur": 3100, "sp": 420.0, "e2e": False, "spk": "decode",
        }, "peer-1", "Peer 1")
        self.assertIsNotNone(v1_rec)
        self.assertEqual(v1_rec["speed_kind"], "short_e2e")
        self.assertTrue(v1_rec["speed_e2e"])

        # 6) _parse_file_incremental detects truncation of newline-less trailing record
        with tempfile.TemporaryDirectory() as tmp:
            jf = Path(tmp) / "transcript_full.jsonl"
            line1 = json.dumps({"source": "MODEL", "step_index": 1, "created_at": at0.isoformat(), "model": "gemini-4-neon", "input_tokens": 10, "output_tokens": 200}) + "\n"
            line2 = json.dumps({"source": "MODEL", "step_index": 2, "created_at": (at0 + timedelta(seconds=10)).isoformat(), "model": "gemini-4-neon", "input_tokens": 10, "output_tokens": 300})
            jf.write_text(line1, encoding="utf-8")
            r1, _, _, tail1 = module._parse_file_incremental(jf, "c-tr", "Antigravity", "app", None, (0, 0, 0, 0))
            self.assertEqual(len(r1), 1)
            jf.write_text(line1 + line2, encoding="utf-8")
            r2, _, _, tail2 = module._parse_file_incremental(jf, "c-tr", "Antigravity", "app", tail1, (0, 0, 0, 0))
            self.assertEqual(len(r2), 2)
            # Truncate back to line1 (removing newline-less line2)
            with jf.open("r+b") as fh:
                fh.truncate(len(line1.encode("utf-8")))
            r3, _, _, _ = module._parse_file_incremental(jf, "c-tr", "Antigravity", "app", tail2, (0, 0, 0, 0))
            self.assertEqual(len(r3), 1, "Truncating newline-less tail must drop deleted record")

        # 7) MCP, Service, Build, Logo, and UI structural checks
        mcp_src = (ROOT / "scripts" / "gemini_usage_mcp.mjs").read_text(encoding="utf-8")
        svc_src = (ROOT / "magpie" / "service.mjs").read_text(encoding="utf-8")
        bld_src = (ROOT / "scripts" / "build_ui.mjs").read_text(encoding="utf-8")
        dash_src = (ROOT / "ui" / "dashboard.js").read_text(encoding="utf-8")
        logo_src = (ROOT / "assets" / "logo.svg").read_text(encoding="utf-8")
        self.assertIn("speed_error_excluded", mcp_src)
        self.assertIn("if (tailOut.trim() && code === 0)", mcp_src)
        self.assertIn("if (tailOut.trim() && code === 0)", svc_src)
        self.assertIn("<!--", bld_src)
        self.assertIn('path.join(magpieStatic, "icon.svg")', bld_src)
        self.assertIn("agu-logo-star", logo_src)
        self.assertNotIn('id="gemini-star"', logo_src)
        self.assertIn('state.activeTab === "requests" && pgCheck.needsPageFetch', dash_src)
        self.assertIn("if (ceiling < maxVal)", dash_src)
        self.assertIn("yClippedR && item.valR > yMaxR", dash_src)


if __name__ == "__main__":
    unittest.main()
